"""Trusted-LAN coordination for two controllers of one native Arena."""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager
import copy
import json
import secrets
import socket
import threading
import time

from arena_browser_session import (ArenaBrowserRequestError, _RATES,
                                   _REPEATABLE_ARENA_ACTION_ROUTES,
                                   action_program_refusal_reason)


_ROLE_FIELDS = (
    "_player_action_id", "_player_action_outcome", "_pickup_action_id",
    "_pickup_action_outcome", "_ready_weapon_action_id",
    "_ready_weapon_action_outcome", "_ready_weapon_end_time",
    "_movement_plan", "_last_movement_rate", "_movement_sequence",
    "_movement_outcome", "_action_target_entity_id", "_selected_entity_handle",
    "_view_handles", "_shield_attack_handles", "_display_names",
    "_last_action_program_payload",
    "_last_action_program_action_ids",
    "_last_action_program_choice_id",
    "_repeat_action_path", "_repeat_action_payload",
    "_repeat_action_terminal_status",
    "_repeat_action_witness", "_repeat_action_peers", "_repeat_action_ambiguous",
    "_display_name_history", "_action_history_cache_identity",
    "_action_history_cache_boundary", "_action_history_cache",
    "_observer_history_projection_cache", "_player_name", "_cheat_mode",
)

# These are ordinary native Arena request routes. Their JSON payloads stay in
# this coordination layer until both players are ready for the same boundary.
_PROPOSAL_ROUTES = frozenset({
    "/api/generated/destination", "/api/generated/follow", "/api/generated/stop",
    "/api/generated/run", "/api/generated/pickup", "/api/generated/drop",
    "/api/generated/regrip", "/api/generated/ready-weapon",
    "/api/generated/shield-equipment", "/api/generated/ready-preparation",
    "/api/generated/delay", "/api/generated/spot", "/api/generated/search",
    "/api/generated/listen", "/api/generated/pause", "/api/generated/resume",
    "/api/generated/melee-strike", "/api/generated/touch",
    "/api/generated/multiple-touch", "/api/generated/multiple-contact",
    "/api/generated/action-program", "/api/generated/repeat",
    "/api/generated/multiple-actions/abort",
    "/api/generated/grappling", "/api/generated/cancel-contact",
    "/api/generated/feint", "/api/generated/object-strike",
    "/api/generated/disarm", "/api/generated/disarm-landing",
    "/api/generated/break-weapon", "/api/generated/break-weapon-unarmed",
    "/api/generated/coup-de-grace", "/api/generated/dodge",
    "/api/generated/parry", "/api/generated/in-situ-position",
    "/api/generated/block", "/api/generated/shield-allocation",
    "/api/generated/yield",
})
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_MAX_PROPOSAL_BYTES = 16_384
_MAX_CHAT_CHARS = 500
_MAX_CHAT_ROWS = 100
_MAX_BOUNDARY_ATTEMPTS = 32
_PRIVATE_CHOICE_REFUSALS = {
    "Select a currently perceived Being or Object first.": "target_not_current",
    "Follow requires a currently perceived Being or Object.": "target_not_current",
    "Selection contains stale or unobserved Arena evidence": "shield_evidence_stale",
    "Visible Object evidence is stale against current native position; inspect it again.":
        "object_evidence_stale",
}
_PRIVATE_CHOICE_MESSAGES = {
    "target_not_current": (
        "Your selected target is not currently perceived. Choose a currently perceived "
        "Being or Object, then replace the choice and ready again."),
    "shield_evidence_stale": (
        "Your selected shield or attack evidence is stale. Refresh the available "
        "coverage options, replace the choice, and ready again."),
    "object_evidence_stale": (
        "Your selected Object evidence is stale. Inspect the Object again, "
        "replace the choice, and ready again."),
    "choice_refused": (
        "Check the target and current eligibility, then replace the choice and ready again."),
}
_STATE_HISTORY_STREAMS = (
    ("observation_history", "observation_history_delta", "history_cursor"),
    ("calculation_ledger", "calculation_ledger_delta", "calculation_cursor"),
    ("audiovisual_events", "audiovisual_events_delta", "feedback_cursor"),
)


def _snapshot_role_states(states):
    """Copy session-owned containers without traversing native immutable projections."""
    result = {}
    for role, values in states.items():
        result[role] = {}
        for name, value in values.items():
            if type(value) is dict:
                result[role][name] = dict(value)
            elif type(value) is list:
                result[role][name] = list(value)
            elif type(value) is set:
                result[role][name] = set(value)
            elif type(value) is tuple:
                result[role][name] = tuple(value)
            else:
                result[role][name] = value
    return result


def _token():
    return secrets.token_urlsafe(32)


def _invitation():
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))


class ArenaLANCoordinator:
    """Serializes invitations, private proposals and joint native boundaries."""

    def __init__(self, session):
        self.session = session
        self.lock = threading.RLock()
        self.enabled = False
        self.generation = 0
        self.created_at = 0.0
        self.codes = {}
        self.code_expiry = 0.0
        self.claimed = set()
        self.tokens = {}
        self.join_attempts = deque()
        self.last_chat = {}
        self.chat = deque(maxlen=_MAX_CHAT_ROWS)
        self.chat_id = 0
        self.last_seen = {}
        self.revisions = {"host": 0, "guest": 0}
        self.proposals = {"host": [], "guest": []}
        self.readiness = {"host": None, "guest": None}
        self.role_being_ids = {}
        self.being_names = {}
        self.shared_object_names = {}
        self.shared_object_applied = {"host": {}, "guest": {}}
        self.resolution_message = None
        self.private_errors = {"host": None, "guest": None}
        self._message_revisions = {}
        self._status_revision = 0
        self._boundary_attempts = deque(maxlen=_MAX_BOUNDARY_ATTEMPTS)
        self._resolution_stage = None
        self._resolving_role = None
        self._state_projection_cache = {}

    def _invalidate_state_projection_cache(self, role=None):
        if role is None:
            self._state_projection_cache.clear()
        else:
            self._state_projection_cache.pop(role, None)

    @staticmethod
    def _reset_role_fields(session):
        session._lan_role_states = None
        session._lan_current_role = None

    def start(self, remote_address):
        if remote_address not in ("127.0.0.1", "::1"):
            raise ArenaBrowserRequestError("Start LAN mode from the host computer using its loopback URL")
        with self.lock:
            self._invalidate_state_projection_cache()
            if self.enabled:
                raise ArenaBrowserRequestError("A two-player LAN Encounter is already active")
            if self.session.active_candidate is not None:
                raise ArenaBrowserRequestError(
                    "End the current single-player Encounter before hosting scenario 00")
            try:
                view = self.session.generate({
                    "starting_experience": "10000", "width_cells": "12",
                    "height_cells": "10", "root_seed": "14",
                    "equipment_mode": "equipped", "opponent_strategy": "attack_only",
                    "encounter_mode": "player_vs_arena"})
            except (ValueError, ArenaBrowserRequestError) as exc:
                raise ArenaBrowserRequestError(
                    "The scenario-00 setup could not be generated") from exc
            if (view.get("state") != "active" or view.get("time_seconds") != 0
                    or view.get("map", {}).get("width_cells") != 12
                    or view.get("map", {}).get("height_cells") != 10):
                raise ArenaBrowserRequestError(
                    "Scenario 00 must start at time zero on its 12 × 10 Arena map")
            candidate = self.session.active_candidate
            if len(candidate.participants) != 2:
                raise ArenaBrowserRequestError("Scenario 00 does not contain exactly two Beings")
            self.role_being_ids = {
                "host": candidate.participants[0].native.being.id,
                "guest": candidate.participants[1].native.being.id,
            }
            host_being = candidate.participants[0].native.being
            guest_being = candidate.participants[1].native.being
            self.being_names = {
                "host": self.session._player_name or host_being.name or "Host Being",
                "guest": self.session._display_names.get(guest_being.id)
                    or guest_being.name or "Guest Being",
            }
            self.shared_object_names.clear()
            self.shared_object_applied = {"host": {}, "guest": {}}
            self.session._encounter_mode = "player_vs_player"
            self.session._opponent_strategy = "none"
            self.session._arena_strategies = ["none", "none"]
            self.session._opponent_attack_refusal = "human_controller"
            self.session._cheat_mode = False
            from arena_audio_configuration import default_configuration
            self.session._audio_configuration = default_configuration()
            guest_fields = self._fresh_role_fields()
            # Every player-facing renderer and designation sheet receives the
            # authenticated controller's real Being designation from the first
            # projection. A null here used to claim the guest invite, then
            # crash generated-page rendering at player.name.trim().
            guest_fields["_player_name"] = self.being_names["guest"]
            self.session._lan_role_states = {
                "host": {name: getattr(self.session, name) for name in _ROLE_FIELDS},
                "guest": guest_fields,
            }
            self.session._lan_current_role = None
            self.enabled = True
            self.generation += 1
            self.created_at = time.monotonic()
            host_code, guest_code = _invitation(), _invitation()
            while guest_code == host_code:
                guest_code = _invitation()
            self.codes = {"host": host_code, "guest": guest_code}
            self.code_expiry = self.created_at + 900
            self.claimed = set()
            self.tokens = {"host": _token(), "guest": _token()}
            self.join_attempts.clear()
            self.last_chat.clear()
            self.chat.clear()
            self.chat_id = 0
            self.last_seen = {}
            self.revisions = {"host": 0, "guest": 0}
            self.proposals = {"host": [], "guest": []}
            self.readiness = {"host": None, "guest": None}
            self.resolution_message = None
            self.private_errors = {"host": None, "guest": None}
            self._message_revisions = {}
            self._status_revision = 0
            self._boundary_attempts.clear()
            return {"generation": self.generation, "time_seconds": 0,
                    "host_code": host_code, "guest_code": guest_code}

    @staticmethod
    def _fresh_role_fields():
        return {
            "_player_action_id": None, "_player_action_outcome": None,
            "_pickup_action_id": None, "_pickup_action_outcome": None,
            "_ready_weapon_action_id": None, "_ready_weapon_action_outcome": None,
            "_ready_weapon_end_time": None, "_movement_plan": None,
            "_last_movement_rate": "walk", "_movement_sequence": 0,
            "_movement_outcome": None, "_action_target_entity_id": None,
            "_selected_entity_handle": None, "_view_handles": {},
            "_shield_attack_handles": {}, "_display_names": {},
            "_last_action_program_payload": None,
            "_last_action_program_action_ids": (),
            "_last_action_program_choice_id": None,
            "_repeat_action_path": None,
            "_repeat_action_payload": None,
            "_repeat_action_terminal_status": None,
            "_repeat_action_witness": None, "_repeat_action_peers": (),
            "_repeat_action_ambiguous": False,
            "_display_name_history": {}, "_action_history_cache_identity": None,
            "_action_history_cache_boundary": None, "_action_history_cache": {},
            "_observer_history_projection_cache": None, "_player_name": None,
            "_cheat_mode": False,
        }

    @contextmanager
    def as_role(self, role):
        if role not in ("host", "guest"):
            raise ArenaBrowserRequestError("Unknown LAN player role")
        with self.lock, self.session._lock:
            if not self.enabled or self.session.active_candidate is None:
                raise ArenaBrowserRequestError("Two-player LAN mode is not active")
            previous = self.session._lan_current_role
            if previous is not None:
                raise RuntimeError("nested LAN role context")
            states = self.session._lan_role_states
            candidate = self.session.active_candidate
            original_participants = candidate.participants
            if previous is not None:
                states[previous] = {name: getattr(self.session, name) for name in _ROLE_FIELDS}
            participants = {p.native.being.id: p for p in original_participants}
            being_id = self.role_being_ids[role]
            other_id = next(identity for identity in self.role_being_ids.values()
                            if identity != being_id)
            object.__setattr__(candidate, "participants",
                [participants[being_id], participants[other_id]])
            for name, value in states[role].items():
                setattr(self.session, name, value)
            self.session._lan_current_role = role
            try:
                yield
            finally:
                states[role] = {name: getattr(self.session, name) for name in _ROLE_FIELDS}
                self.session._lan_current_role = None
                object.__setattr__(candidate, "participants", original_participants)
                # The no-role session state is never used for a player response.
                for name, value in states["host"].items():
                    setattr(self.session, name, value)

    def join(self, code, remote_address):
        if type(code) is not str or not code.isascii():
            raise ArenaBrowserRequestError("Invitation code is invalid or expired")
        with self.lock:
            if not self.enabled or time.monotonic() > self.code_expiry:
                raise ArenaBrowserRequestError("Invitation code is invalid or expired")
            now = time.monotonic()
            while self.join_attempts and now - self.join_attempts[0] > 60:
                self.join_attempts.popleft()
            if len(self.join_attempts) >= 20:
                raise ArenaBrowserRequestError("Too many join attempts; try again in a minute")
            match = next((role for role, expected in self.codes.items()
                          if secrets.compare_digest(code.strip().upper(), expected)), None)
            if match is None:
                self.join_attempts.append(now)
                raise ArenaBrowserRequestError("Invitation code is invalid or expired")
            if match in self.claimed:
                raise ArenaBrowserRequestError("That invitation has already been used")
            self.claimed.add(match)
            self.last_seen[match] = now
            return {"role": match, "token": self.tokens[match],
                    "generation": self.generation}

    def authenticate(self, authorization, remote_address):
        if type(authorization) is not str or not authorization.startswith("Bearer "):
            return None
        supplied = authorization[7:]
        with self.lock:
            if not self.enabled:
                return None
            for role, token in self.tokens.items():
                if secrets.compare_digest(supplied, token):
                    self.last_seen[role] = time.monotonic()
                    return role
        return None

    def host_info(self, role, remote_address):
        with self.lock:
            if role != "host" or remote_address not in ("127.0.0.1", "::1"):
                raise ArenaBrowserRequestError("Host invitation details are available only on the host computer")
            guest_code = None
            if "guest" not in self.claimed and time.monotonic() <= self.code_expiry:
                guest_code = self.codes.get("guest")
            addresses = []
            try:
                for row in socket.getaddrinfo(socket.gethostname(), None,
                                              family=socket.AF_INET):
                    address = row[4][0]
                    if (address.startswith("10.") or address.startswith("192.168.")
                            or any(address.startswith(f"172.{block}.")
                                   for block in range(16, 32))):
                        if address not in addresses:
                            addresses.append(address)
            except OSError:
                pass
            return {"guest_code": guest_code,
                    "host_address": addresses[0] if addresses else None,
                    "expires_in_seconds": max(
                0, int(self.code_expiry - time.monotonic()))}

    @staticmethod
    def _last_action_index(proposals):
        non_action_paths = {"/api/generated/destination", "/api/generated/follow",
            "/api/generated/stop", "/api/generated/pause", "/api/generated/resume",
            "/api/generated/cancel-contact", "/api/generated/multiple-actions/abort"}
        return max((index for index, item in enumerate(proposals)
            if item["path"] not in non_action_paths
            and (item["path"] != "/api/generated/action-program"
                 or item["payload"].get("components"))), default=-1)

    def _pending_action_projection(self, role, view):
        """Describe this controller's own private choices without leaking the other role."""
        entities = {row.get("handle"): row for row in view.get("entities", ())
                    if row.get("handle") and row.get("currently_observable") is True}
        entries = {row.get("action_id"): row
                   for row in (view.get("action_catalog") or {}).get("entries", ())}
        pending = []
        proposals = self.proposals[role]
        movement_paths = {"/api/generated/destination", "/api/generated/follow", "/api/generated/stop"}
        last_action = self._last_action_index(proposals)
        for index, proposal in enumerate(proposals):
            # Keep the earlier Move available for rollback until joint
            # validation succeeds, while displaying the newer private Action.
            if (proposal["path"] in movement_paths and index < last_action
                    and not self.private_errors[role]):
                continue
            if proposal["path"] == "/api/generated/repeat":
                proposal = view.get("repeat_action_configuration") or proposal
            body = proposal.get("payload") or {}
            components = (body.get("components", ())
                          if proposal["path"] == "/api/generated/action-program" else ())
            if not components:
                route = proposal.get("path", "").removeprefix("/api/generated/")
                kind = {"melee-strike": "melee", "object-strike": "object-strike",
                        "destination": "move", "follow": "move", "stop": "move",
                        "pickup": "pick-up", "ready-weapon": "draw",
                        "dodge": "dodge", "parry": "parry",
                        "ready-preparation": body.get("motion")}.get(route, route)
                components = ({**body, "kind": kind},)
            for component in components:
                if type(component) is not dict:
                    continue
                kind = component.get("kind")
                target_handle = component.get("handle")
                target = entities.get(target_handle)
                action_id = None
                if kind == "melee" and target is not None:
                    prefix = "two-handed-" if component.get("two_handed") else ""
                    action_id = f"{prefix}{component.get('motion')}-at-{target.get('category')}"
                elif kind == "object-strike":
                    prefix = "two-handed-" if component.get("two_handed") else ""
                    action_id = f"{prefix}{component.get('motion')}-at-object"
                elif kind == "contact":
                    action_id = str(component.get("action", "")).replace(" ", "-")
                elif kind == "in-situ-position":
                    action_id = component.get("action")
                elif kind in ("dodge-prepare", "dodge"):
                    action_id = "dodge"
                elif kind in ("feint", "disarm", "break-weapon"):
                    suffix = "unarmed" if component.get("unarmed") else "armed"
                    action_id = f"{kind}-{suffix}"
                else:
                    action_id = {"pickup": "pick-up", "ready-weapon": "draw",
                                 "ready-preparation": component.get("motion"),
                                 "charge": "charge"}.get(kind, kind)
                if action_id not in entries:
                    action_id = None
                entry = entries.get(action_id, {})
                name = entry.get("name")
                if not name:
                    if kind == "melee":
                        motion = str(component.get("motion") or "Melee").capitalize()
                        category = "Being" if target is None or target.get("category") == "being" else "Object"
                        name = f"{motion} at {category}"
                    else:
                        name = str(kind or "Action").replace("-", " ").title()
                pending.append({
                    "action_id": action_id,
                    "name": name,
                    "target_handle": target_handle if target is not None else None,
                    "target_name": target.get("name") if target is not None else None,
                    "strategy": copy.deepcopy(component.get("strategy"))
                        if type(component.get("strategy")) is dict else {},
                    **({"movement": {
                        "mode": {"/api/generated/destination": "fixed",
                                 "/api/generated/follow": "follow",
                                 "/api/generated/stop": "stop"}[proposal["path"]],
                        "rate": body.get("rate"), "facing_policy": body.get("facing_policy"),
                        "cell": ({"column": body.get("column"), "row": body.get("row")}
                                 if proposal["path"] == "/api/generated/destination" else None),
                        "target_handle": (body.get("handle") if body.get("handle") in entities else None),
                    }} if proposal["path"] in movement_paths else {}),
                })
        return pending

    def _status(self, role, view=None):
        candidate = self.session.active_candidate
        boundary = int(candidate.encounter.time)
        own_ready = self.readiness[role]
        other = "guest" if role == "host" else "host"
        recovery_failed = self._boundary_recovery_failed()
        message = None
        if recovery_failed or (own_ready is None
                               and self.revisions[role] == self._message_revisions.get(role)):
            message = self.private_errors[role] or self.resolution_message
        last_action_index = self._last_action_index(self.proposals[role])
        last_action_proposal = (self.proposals[role][last_action_index]
            if last_action_index >= 0 and self.private_errors[role] is None else None)
        if (last_action_proposal is not None
                and last_action_proposal["path"] == "/api/generated/repeat"
                and view is not None and view.get("repeat_action_configuration")):
            last_action_proposal = copy.deepcopy(
                view["repeat_action_configuration"])
        return {
            "enabled": True, "role": role,
            "generation": self.generation, "boundary": boundary,
            "revision": self.revisions[role],
            "status_revision": self._status_revision,
            "ready_available": not recovery_failed,
            "own_proposed": bool(self.proposals[role]),
            "own_pending_actions": (self._pending_action_projection(role, view)
                                    if view is not None else []),
            "own_last_action_proposal": (None if last_action_proposal is None else {
                "path": last_action_proposal["path"],
                "payload": copy.deepcopy(last_action_proposal["payload"])}),
            "own_ready": bool(own_ready and own_ready["boundary"] == boundary
                               and own_ready["revision"] == self.revisions[role]),
            "host_ready": bool(self.readiness["host"]
                and self.readiness["host"]["boundary"] == boundary
                and self.readiness["host"]["revision"] == self.revisions["host"]),
            "guest_ready": bool(self.readiness["guest"]
                and self.readiness["guest"]["boundary"] == boundary
                and self.readiness["guest"]["revision"] == self.revisions["guest"]),
            "opponent_online": time.monotonic() - self.last_seen.get(other, -1e9) < 8,
            "chat": list(self.chat),
            "message": message,
        }

    @staticmethod
    def _redact_player_view(view, *, allow_objective_diagnostics=False):
        result = dict(view)
        if allow_objective_diagnostics:
            result["cheat_mode"] = bool(result.get("cheat_mode"))
        else:
            result["cheat_mode"] = False
            result.pop("diagnostic", None)
            result["calculation_ledger"] = []
            result["calculation_ledger_delta"] = []
            result["calculation_ledger_cursor"] = 0
        result["save_available"] = False
        result["load_available"] = False
        result["advance_available"] = True
        return result

    @staticmethod
    def _project_state_cursors(view, *, history_cursor=None,
                               calculation_cursor=None, feedback_cursor=None):
        cursors = (history_cursor, calculation_cursor, feedback_cursor)
        if any(value is not None and (type(value) is not int or value < 0)
               for value in cursors):
            raise ArenaBrowserRequestError("LAN history cursors must be nonnegative integers")
        if all(value is None for value in cursors):
            return copy.deepcopy(view)
        if any(source not in view for source, _delta, _cursor in _STATE_HISTORY_STREAMS):
            # Already projected response; applying a second cursor would risk
            # dropping rows when a response is retried or deferred in the UI.
            return view
        cursor_values = dict(zip((row[2] for row in _STATE_HISTORY_STREAMS), cursors))
        streams = {row[0] for row in _STATE_HISTORY_STREAMS}
        result = copy.deepcopy({key: value for key, value in view.items()
                                if key not in streams})
        for source, delta, cursor_name in _STATE_HISTORY_STREAMS:
            rows = view[source]
            cursor = cursor_values[cursor_name]
            if cursor is None:
                result[source] = copy.deepcopy(rows)
            else:
                if cursor > len(rows):
                    raise ArenaBrowserRequestError(
                        f"{source} cursor is outside the current observer-owned stream")
                result[delta] = copy.deepcopy(rows[cursor:])
        return result

    def state(self, role, *, history_cursor=None, calculation_cursor=None,
              feedback_cursor=None):
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before requesting state")
            with self.as_role(role):
                own_id = self.role_being_ids[role]
                other_role = "guest" if role == "host" else "host"
                other_id = self.role_being_ids[other_role]
                candidate = self.session.active_candidate
                participants = {row.native.being.id: row
                                for row in candidate.participants}
                player = participants[own_id].native.being
                ledger = object.__getattribute__(player, "__dict__").get(
                    "_arena_perception_ledger")
                # Player chosen names are shared presentation identity. Apply
                # the opponent's name only after that Being is currently in
                # this observer's evidence; hidden Beings remain undisclosed.
                self.session._player_name = self.being_names[role]
                self.session._display_names[own_id] = self.being_names[role]
                if ledger is not None and any(
                        row.entity_id == other_id and row.currently_observable
                        for row in ledger.current):
                    self.session._display_names[other_id] = self.being_names[other_role]
                if ledger is not None:
                    import math
                    for row in ledger.current:
                        identity = row.entity_id
                        shared = self.shared_object_names.get(identity)
                        applied = self.shared_object_applied[role].get(identity)
                        if (shared and row.currently_observable
                                and (identity not in self.session._display_names
                                     or self.session._display_names[identity] == applied)):
                            if self.session._display_names.get(identity) != shared:
                                self.session._display_names[identity] = shared
                                self.session._display_name_history.setdefault(identity, []).append((
                                    math.nextafter(float(candidate.encounter.time), math.inf), shared))
                            self.shared_object_applied[role][identity] = shared
                encounter = candidate.encounter
                history = getattr(encounter, "_atomic_interval_history", ())
                signature = (id(encounter), encounter.time,
                             len(candidate.universe.event_history),
                             len(history),
                             None if not history else history[-1].boundary,
                             self.session._diagnostic_revision)
                cached = self._state_projection_cache.get(role)
                if cached is not None and cached[0] == signature:
                    projected = cached[1]
                else:
                    projected = self._redact_player_view(
                        self.session.public_view(), allow_objective_diagnostics=(
                            role == "host" and self.session._cheat_mode))
                    self._state_projection_cache[role] = (
                        signature, copy.deepcopy(projected))
            view = self._project_state_cursors(projected,
                history_cursor=history_cursor,
                calculation_cursor=calculation_cursor,
                feedback_cursor=feedback_cursor)
            # The host operation already materializes an active Encounter at
            # t=0. The standalone target-free Run control is not a multiplayer
            # startup step; both players advance only through mutual readiness.
            view["run_available"] = False
            # Both authenticated LAN controllers own native movement controls.
            # The single-player-vs-Arena projection otherwise hides them for
            # the player-vs-player Encounter mode.
            view["manual_controls_available"] = True
            own_last_index = self._last_action_index(self.proposals[role])
            own_program_proposal = (self.proposals[role][own_last_index]
                if own_last_index >= 0 and self.private_errors[role] is None
                and self.proposals[role][own_last_index]["path"]
                == "/api/generated/action-program" and
                self.proposals[role][own_last_index]["payload"].get("components")
                else None)
            if own_program_proposal is not None:
                view["action_program_editor_base"] = {
                    "components": copy.deepcopy(
                        own_program_proposal["payload"]["components"])}
            view["lan"] = self._status(role, view)
            if view["lan"]["own_proposed"] or view["lan"]["own_ready"]:
                view.update(repeat_available=False, repeat_version=None,
                            repeat_reason="Withdraw your current private proposal or Ready before repeating.")
            pending = view["lan"]["own_pending_actions"]
            if pending:
                activity = copy.deepcopy(view.get("player_apparent_activity") or {})
                actions = list(activity.get("actions") or ())
                actions.extend(
                    f"{item['name']} → {item['target_name']} (pending Ready)"
                    if item.get("target_name") else f"{item['name']} (pending Ready)"
                    for item in pending)
                activity["actions"] = actions
                view["player_apparent_activity"] = activity
            return view

    def rename_player(self, role, payload):
        """Rename only the authenticated player's Being, immediately and globally."""
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before renaming your Being")
            with self.as_role(role):
                view = self.session.rename_player(payload)
                self.being_names[role] = view["player"]["name"]
                self._invalidate_state_projection_cache(role)
            return self.state(role)

    def rename_world_object(self, role, payload):
        with self.lock:
            if role != "host" or role not in self.claimed:
                raise ArenaBrowserRequestError("Only the authenticated host may rename shared Objects")
            with self.as_role(role):
                self.session.rename_world_object(payload)
                identity = next(key for key, value in self.session._view_handles.items()
                                if value == payload["handle"])
                self.shared_object_names[identity] = payload["name"].strip()
                self.shared_object_applied[role][identity] = payload["name"].strip()
                self._invalidate_state_projection_cache()
            return self.state(role)

    def rename_entity(self, role, operation, payload):
        """Keep opponent designations observer-local; share only own Being names."""
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before renaming an Entity")
            with self.as_role(role):
                handle = payload.get("handle") if type(payload) is dict else None
                entity_id = next((identity for identity, value
                                  in self.session._view_handles.items()
                                  if value == handle), None)
                if entity_id == self.role_being_ids[role]:
                    if type(payload) is not dict or set(payload) != {"handle", "name"}:
                        raise ArenaBrowserRequestError(
                            "entity rename requires exactly handle and name")
                    raw_name = payload["name"]
                    name = ("" if type(raw_name) is str and not raw_name.strip()
                            else self.session._validate_name(raw_name))
                    candidate = self.session.active_candidate
                    player = next(row.native.being for row in candidate.participants
                                  if row.native.being.id == entity_id)
                    ledger = object.__getattribute__(player, "__dict__").get(
                        "_arena_perception_ledger")
                    # The coordinator's authenticated role handle identifies
                    # its own Being even though own Beings are intentionally
                    # absent from the opponent-observation ledger.
                    self.session._apply_observer_designation_unlocked(
                        player, entity_id, name, ledger)
                    view = self.session.public_view()
                    self.being_names[role] = view["player"]["name"]
                    self._invalidate_state_projection_cache(role)
                else:
                    view = operation(payload)
                    self._invalidate_state_projection_cache()
            return self.state(role)

    def configure_host(self, role, operation, payload):
        """Serialize host global presentation/config edits against readiness."""
        with self.lock:
            if role != "host":
                raise ArenaBrowserRequestError("Only the host may change Encounter settings")
            if not self.enabled or self.session.active_candidate is None:
                raise ArenaBrowserRequestError("The LAN Encounter is no longer active")
            with self.as_role("host"):
                view = self._redact_player_view(operation(payload),
                    allow_objective_diagnostics=self.session._cheat_mode)
            self._invalidate_state_projection_cache()
            view["lan"] = self._status(role, view)
            return view

    def propose(self, role, path, payload, *, replace_private=False,
                history_cursor=None, calculation_cursor=None,
                feedback_cursor=None):
        if path not in _PROPOSAL_ROUTES:
            raise ArenaBrowserRequestError("This Arena operation is not available as a LAN Action")
        if type(payload) is not dict:
            raise ArenaBrowserRequestError("LAN Action payload must be an object")
        if path == "/api/generated/run" and payload:
            raise ArenaBrowserRequestError("Run accepts an empty request")
        try:
            wire = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ArenaBrowserRequestError("LAN Action payload is invalid") from exc
        if len(wire) > _MAX_PROPOSAL_BYTES:
            raise ArenaBrowserRequestError("LAN Action payload exceeds 16 KiB")
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before choosing an Action")
            entries = self.proposals[role]
            if path == "/api/generated/repeat":
                fields = {"generation", "boundary", "revision"}
                if set(payload) != fields | {"version"} or replace_private:
                    raise ArenaBrowserRequestError("Repeat requires the current declaration and LAN proposal versions.")
                self._validate_proposal_version(role, {key: payload[key] for key in fields})
                if entries or self.readiness[role] is not None:
                    raise ArenaBrowserRequestError("Withdraw your current private proposal or Ready before repeating.")
                payload = {"version": payload["version"]}
                with self.as_role(role):
                    self.session.validate_repeat_request(payload)
            elif path == "/api/generated/action-program" and "lan_version" in payload:
                self._validate_proposal_version(role, payload["lan_version"])
                payload = {key: value for key, value in payload.items() if key != "lan_version"}
                with self.as_role(role):
                    try:
                        self.session.choose_action_program(payload, preview=True)
                    except (ValueError, TypeError, RuntimeError) as exc:
                        raise ArenaBrowserRequestError(
                            "The complete Action set was refused. " + action_program_refusal_reason(exc)
                        ) from exc
            if replace_private:
                # Keep the preceding Move as a rate preference until joint
                # validation. It is superseded by the new Action before time
                # advances, and remains available if validation fails.
                prior_move = next((entry for entry in reversed(entries)
                    if entry["path"] in ("/api/generated/destination", "/api/generated/follow")), None)
                entries.clear()
                if (prior_move is not None and path not in (
                        "/api/generated/destination", "/api/generated/follow", "/api/generated/stop",
                        "/api/generated/pause", "/api/generated/resume")):
                    entries.append(prior_move)
            # Fixed destinations, following and stopping edit one movement plan.
            movement_routes = {"/api/generated/destination", "/api/generated/follow",
                               "/api/generated/stop"}
            entries[:] = [entry for entry in entries if entry["path"] != path
                          and not (path in movement_routes and entry["path"] in movement_routes)]
            entries.append({"path": path, "payload": copy.deepcopy(payload)})
            self.revisions[role] += 1
            if self.readiness[role] is not None:
                self._status_revision += 1
            self.readiness[role] = None
            self.private_errors[role] = None
        return self.state(role, history_cursor=history_cursor,
            calculation_cursor=calculation_cursor, feedback_cursor=feedback_cursor)

    def _validate_proposal_version(self, role, version):
        current = {"generation": self.generation, "revision": self.revisions[role],
                   "boundary": int(self.session.active_candidate.encounter.time)}
        if (type(version) is not dict or version.keys() != current.keys()
                or any(type(value) is not int or value != current[key]
                       for key, value in version.items())):
            raise ArenaBrowserRequestError("Stale LAN proposal. Refresh the current Encounter.")

    def withdraw_or_ready(self, role, payload, ready, *, history_cursor=None,
                          calculation_cursor=None, feedback_cursor=None):
        def current_state():
            return self.state(role, history_cursor=history_cursor,
                calculation_cursor=calculation_cursor,
                feedback_cursor=feedback_cursor)

        required = {"generation", "boundary", "revision"}
        if ready:
            if type(payload) is not dict or set(payload) != required:
                raise ArenaBrowserRequestError("Readiness requires the current generation, boundary and revision")
        else:
            if type(payload) is not dict or set(payload) != required:
                raise ArenaBrowserRequestError("Readiness withdrawal requires the current generation, boundary and revision")
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before declaring readiness")
            current_boundary = int(self.session.active_candidate.encounter.time)
            if (payload["generation"] != self.generation
                    or payload["boundary"] != current_boundary
                    or payload["revision"] != self.revisions[role]
                    or any(type(payload[k]) is not int for k in required)):
                raise ArenaBrowserRequestError("Stale LAN readiness; refresh the current Encounter state")
            if not ready:
                if self.readiness[role] is not None:
                    self._status_revision += 1
                self.readiness[role] = None
                return current_state()
            if self._boundary_recovery_failed():
                raise ArenaBrowserRequestError(self.resolution_message)
            existing = self.readiness[role]
            marker = {"generation": self.generation, "boundary": current_boundary,
                      "revision": self.revisions[role]}
            if existing == marker:
                return current_state()
            self.readiness[role] = marker
            self._status_revision += 1
            self.last_seen[role] = time.monotonic()
            both_ready = all(
                self.readiness[name] is not None
                and self.readiness[name]["generation"] == self.generation
                and self.readiness[name]["boundary"] == current_boundary
                and self.readiness[name]["revision"] == self.revisions[name]
                for name in ("host", "guest"))
            if both_ready:
                self._resolution_stage = "joint_validation"
                self.private_errors = {"host": None, "guest": None}
                try:
                    self._resolve_boundary()
                except Exception as exc:
                    self._refuse_boundary(current_boundary, exc)
                finally:
                    self._resolving_role = None
                    self._resolution_stage = None
            return current_state()

    def withdraw_proposals(self, role, payload, *, history_cursor=None,
                            calculation_cursor=None, feedback_cursor=None):
        required = {"generation", "boundary", "revision"}
        if type(payload) is not dict or set(payload) != required:
            raise ArenaBrowserRequestError(
                "Private proposal withdrawal requires the current generation, boundary and revision")
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError(
                    "Join this LAN Encounter before withdrawing proposals")
            current_boundary = int(self.session.active_candidate.encounter.time)
            if (any(type(payload[key]) is not int for key in required)
                    or payload["generation"] != self.generation
                    or payload["boundary"] != current_boundary
                    or payload["revision"] != self.revisions[role]):
                raise ArenaBrowserRequestError(
                    "Stale LAN proposal withdrawal; refresh the current Encounter state")
            if not self.proposals[role]:
                raise ArenaBrowserRequestError(
                    "There is no private proposal set to withdraw")
            self.proposals[role].clear()
            self.revisions[role] += 1
            self.readiness[role] = None
            self.private_errors[role] = None
            self._status_revision += 1
            self._invalidate_state_projection_cache(role)
        return self.state(role, history_cursor=history_cursor,
            calculation_cursor=calculation_cursor,
            feedback_cursor=feedback_cursor)

    def _record_boundary_attempt(self, boundary, reason, publication):
        role = self._resolving_role
        self._boundary_attempts.append({
            "generation": self.generation, "boundary": int(boundary),
            "stage": self._resolution_stage, "role": role,
            "revision": self.revisions.get(role), "reason": reason,
            "publication": publication,
        })

    def _boundary_recovery_failed(self):
        return bool(self._boundary_attempts
                    and self._boundary_attempts[-1]["reason"] == "rollback_failed")

    def _refuse_boundary(self, boundary, exc):
        self.readiness = {"host": None, "guest": None}
        self._message_revisions = dict(self.revisions)
        stage, role = self._resolution_stage, self._resolving_role
        publication = "not_published"
        if stage == "rollback":
            reason, publication = "rollback_failed", "unconfirmed"
            message = "Joint boundary recovery failed. Ready is unavailable until the Encounter is recovered."
        elif stage == "choice_admission" and type(exc) is ArenaBrowserRequestError:
            reason = _PRIVATE_CHOICE_REFUSALS.get(str(exc), "choice_refused")
            self.private_errors[role] = (
                "Your staged Action was refused during choice admission. "
                + _PRIVATE_CHOICE_MESSAGES[reason])
            message = "Joint boundary was not accepted during choice admission. Wait for the correction, then ready again."
        else:
            reason, next_step = {
                "joint_validation": ("invalid_boundary", "Refresh and review the staged choices."),
                "choice_admission": ("admission_failed", "Both choices remain staged. Refresh and retry."),
                "native_publication": ("publication_failed", "Both choices remain staged. Refresh and retry."),
            }[stage]
            message = f"Joint boundary was not accepted during {stage.replace('_', ' ')}. {next_step}"
        self.resolution_message = message
        self._record_boundary_attempt(boundary, reason, publication)

    def _resolve_boundary(self):
        old_role_states = _snapshot_role_states(self.session._lan_role_states)
        old_revisions = dict(self.revisions)
        encounter = self.session.active_candidate.encounter
        start_time = encounter.time
        bounded = self._can_use_bounded_boundary_transaction()
        if not bounded:
            raise ArenaBrowserRequestError(
                "This LAN boundary contains an unsupported or malformed proposal.")
        book = encounter._choice_book
        advances_boundary = self._requires_boundary_advance()
        journal = {"counter": book._counter, "revision": book.revision,
                   "entries": []}
        if getattr(book, "_arena_boundary_journal", None) is not None:
            raise ArenaBrowserRequestError("A LAN boundary transaction is already active")
        book._arena_boundary_journal = journal
        # Being ids are random persistent identities, not deterministic tie-breakers.
        # Roles follow their stable scenario participant order: host, then guest.
        ordered = ("host", "guest")
        reporting_failed = False
        try:
            self._resolution_stage = "choice_admission"
            for role in ordered:
                self._resolving_role = role
                with self.as_role(role):
                    proposals = self.proposals[role]
                    last_action = self._last_action_index(proposals)
                    for index, proposal in enumerate(proposals):
                        if (index < last_action and proposal["path"] in
                                ("/api/generated/destination", "/api/generated/follow")):
                            # Only the rate survives a superseded Move. Do not
                            # schedule or validate its obsolete destination.
                            rate = proposal["payload"].get("rate")
                            if type(rate) is str and rate in _RATES:
                                self.session._last_movement_rate = rate
                            continue
                        operation = self._operation(proposal["path"])
                        operation(copy.deepcopy(proposal["payload"]))
            if advances_boundary:
                self._resolving_role = None
                self._resolution_stage = "native_publication"
                with self.as_role("host"):
                    self.session.advance_one_second()
        except Exception:
            committed = (encounter.time == start_time + 1
                         and encounter.last_processed_boundary == start_time + 1)
            if committed:
                # Publication is authoritative. A later history/reporting
                # error must never make the coordinator invite a duplicate
                # Ready for the already committed second.
                reporting_failed = True
            else:
                refusing_stage = self._resolution_stage
                self._resolution_stage = "rollback"
                fault = encounter.boundary_fault
                if fault is not None:
                    if fault.get("rollback") != "restored":
                        raise
                    from transactional_progression import recover_transactional_progression
                    recover_transactional_progression(
                        encounter, fault.get("recovery_token"))
                self._rollback_bounded_boundary(book, journal)
                self.session._lan_role_states = old_role_states
                # Restore published, role-owned bindings with their pending
                # proposals. Native preflight still checks current evidence.
                for role_state in self.session._lan_role_states.values():
                    role_state["_action_history_cache_identity"] = None
                    role_state["_action_history_cache_boundary"] = None
                    role_state["_action_history_cache"] = {}
                    role_state["_observer_history_projection_cache"] = None
                self.session._lan_current_role = None
                self.session._base_action_lookup_identity = None
                self.session._base_action_lookup_signature = None
                self.session._base_action_lookup_cache = {}
                for name, value in self.session._lan_role_states["host"].items():
                    setattr(self.session, name, value)
                self._invalidate_state_projection_cache()
                self.revisions = old_revisions
                self._resolution_stage = refusing_stage
                raise
        finally:
            if journal is not None and getattr(book, "_arena_boundary_journal", None) is journal:
                del book._arena_boundary_journal
        self.proposals = {"host": [], "guest": []}
        self._invalidate_state_projection_cache()
        self.readiness = {"host": None, "guest": None}
        self.revisions = {role: revision + 1 for role, revision in old_revisions.items()}
        self._message_revisions = dict(self.revisions)
        self._resolving_role = None
        self._resolution_stage = ("reporting" if reporting_failed else
                                  "native_publication" if advances_boundary else "choice_commit")
        self._record_boundary_attempt(start_time,
                                      "reporting_failed" if reporting_failed else "accepted",
                                      "committed")
        self.resolution_message = (
            ("Both players were ready; one native Encounter second resolved."
             if advances_boundary else
             "Both players were ready; non-advancing choices committed at the current time.")
            if not reporting_failed else
            "The native Encounter second committed, but a later reporting step failed. "
            "Refresh the current state before continuing.")

    def _requires_boundary_advance(self):
        """Keep phase, cancellation and designation-only commits at current time."""
        proposals = tuple(proposal for role in ("host", "guest")
                          for proposal in self.proposals[role])
        if not proposals:
            return True
        non_advancing = {
            "/api/generated/pause", "/api/generated/resume",
            "/api/generated/cancel-contact",
            "/api/generated/multiple-actions/abort",
        }
        for proposal in proposals:
            path = proposal["path"]
            payload = proposal["payload"]
            if path in non_advancing:
                continue
            if (path == "/api/generated/action-program"
                    and payload.get("components") == []
                    and "designation" in payload
                    and not payload.get("replace_pending", False)):
                continue
            return True
        return False

    def _can_use_bounded_boundary_transaction(self):
        """Fail closed for proposal families outside the shared write journal."""
        from transactional_progression import mode_of
        candidate = self.session.active_candidate
        if candidate is None or mode_of(candidate.encounter) != "transactional":
            return False
        # All registered proposals share the same bounded in-memory journal.
        # Route-specific writers contribute inverses at their mutation boundary;
        # the selector refuses only an unknown path or malformed envelope.
        for entries in self.proposals.values():
            last_action = self._last_action_index(entries)
            for index, proposal in enumerate(entries):
                path = proposal["path"]
                if (path not in _PROPOSAL_ROUTES
                        or type(proposal.get('payload')) is not dict):
                    return False
                if (index < last_action and proposal["path"] in
                        ("/api/generated/destination", "/api/generated/follow")):
                    continue
        return True

    @staticmethod
    def _rollback_bounded_boundary(book, journal):
        book._restoring_arena_boundary_journal = True
        try:
            for kind, value in reversed(journal["entries"]):
                if kind == "schedule":
                    book._restore_schedule(value)
                elif kind == "deferred":
                    book.restore_deferred(value)
                elif kind == "pause":
                    book._restore_lan_pause(value)
                elif kind == "cancel":
                    book._restore_lan_cancel(value)
                elif kind == "undo":
                    book._restore_lan_undo(value)
                elif kind == "accepted-replacement":
                    book._restore_lan_accepted_replacement(value)
                elif kind == "search-ledger":
                    being, present, prior = value
                    data = object.__getattribute__(being, '__dict__')
                    if present:
                        data['_arena_search_object_ledger'] = prior
                    else:
                        data.pop('_arena_search_object_ledger', None)
                elif kind == "shield-allocation":
                    encounter, prior_choices = value
                    encounter._shield_allocation_choices = prior_choices
                elif kind == "disarm-landing":
                    from atomic_publication import _restore_lan_disarm_landing
                    _restore_lan_disarm_landing(*value)
                elif kind == "disarm-history":
                    from native_history import _restore_lan_disarm_history
                    _restore_lan_disarm_history(*value)
                elif kind == "designation":
                    (session, display_names, history, entity_id, name_present,
                     prior_name, timeline_present, timeline,
                     timeline_length, player_name, selected_handle) = value
                    if name_present:
                        display_names[entity_id] = prior_name
                    else:
                        display_names.pop(entity_id, None)
                    if timeline_present:
                        del timeline[timeline_length:]
                        history[entity_id] = timeline
                    else:
                        history.pop(entity_id, None)
                    session._player_name = player_name
                    session._selected_entity_handle = selected_handle
                else:
                    raise RuntimeError("unknown LAN boundary rollback journal entry")
            book._counter = journal["counter"]
            book.revision = journal["revision"]
        finally:
            object.__getattribute__(book, '__dict__').pop(
                '_restoring_arena_boundary_journal', None)

    def _operation(self, path):
        routes = {
            "/api/generated/destination": self.session.choose_destination,
            "/api/generated/follow": self.session.choose_follow,
            "/api/generated/stop": self.session.stop_movement,
            "/api/generated/run": lambda payload: self.session.choose_run(),
            "/api/generated/pickup": self.session.choose_pickup,
            "/api/generated/drop": self.session.choose_drop,
            "/api/generated/regrip": self.session.choose_regrip,
            "/api/generated/ready-weapon": self.session.choose_ready_weapon,
            "/api/generated/shield-equipment": self.session.choose_shield_equipment,
            "/api/generated/ready-preparation": self.session.choose_ready_preparation,
            "/api/generated/delay": self.session.choose_delay,
            "/api/generated/spot": self.session.choose_spot,
            "/api/generated/search": lambda payload: self.session.choose_discovery({**payload, "sense": "search"}),
            "/api/generated/listen": lambda payload: self.session.choose_discovery({**payload, "sense": "listen"}),
            "/api/generated/pause": self.session.choose_pause_action,
            "/api/generated/resume": self.session.choose_resume_action,
            "/api/generated/melee-strike": self.session.choose_melee_strike,
            "/api/generated/touch": self.session.choose_touch,
            "/api/generated/multiple-touch": self.session.choose_multiple_touch,
            "/api/generated/multiple-contact": self.session.choose_multiple_grapple_break,
            "/api/generated/action-program": self.session.choose_action_program,
            "/api/generated/repeat": self.session.repeat_last_action,
            "/api/generated/multiple-actions/abort": self.session.cancel_multiple_action,
            "/api/generated/grappling": self.session.choose_grappling,
            "/api/generated/cancel-contact": self.session.cancel_pending_contact,
            "/api/generated/feint": self.session.choose_feint,
            "/api/generated/object-strike": self.session.choose_object_strike,
            "/api/generated/disarm": self.session.choose_disarm,
            "/api/generated/disarm-landing": self.session.choose_disarm_landing,
            "/api/generated/break-weapon": self.session.choose_break_weapon,
            "/api/generated/break-weapon-unarmed": self.session.choose_unarmed_break_weapon,
            "/api/generated/coup-de-grace": self.session.choose_coup_de_grace,
            "/api/generated/dodge": self.session.choose_dodge,
            "/api/generated/parry": self.session.choose_parry,
            "/api/generated/in-situ-position": self.session.choose_in_situ_position,
            "/api/generated/block": self.session.choose_block,
            "/api/generated/shield-allocation": self.session.choose_shield_allocation,
            "/api/generated/yield": self.session.choose_yield,
        }
        operation = routes.get(path)
        if operation is None:
            raise ArenaBrowserRequestError("LAN Action route is unavailable")
        if path not in ("/api/generated/action-program", "/api/generated/repeat"):
            original = operation
            def operation(payload):
                previous_choice_id = (self.session._latest_native_choice_id()
                    if path in _REPEATABLE_ARENA_ACTION_ROUTES else None)
                result = original(payload)
                self.session._invalidate_action_program_editor_base()
                self.session._capture_repeat_action_choice(
                    path, payload, previous_choice_id)
                return result
        return operation

    @staticmethod
    def can_propose(path):
        return path in _PROPOSAL_ROUTES

    def send_chat(self, role, payload):
        if type(payload) is not dict or set(payload) != {"message"}:
            raise ArenaBrowserRequestError("Chat requires one message")
        message = payload["message"]
        if (type(message) is not str or not message.strip()
                or len(message.strip()) > _MAX_CHAT_CHARS):
            raise ArenaBrowserRequestError("Chat messages must contain 1–500 characters")
        try:
            message.encode("utf-8")
        except UnicodeError as exc:
            raise ArenaBrowserRequestError("Chat message is invalid") from exc
        with self.lock:
            if role not in self.claimed:
                raise ArenaBrowserRequestError("Join this LAN Encounter before chatting")
            now = time.monotonic()
            if now - self.last_chat.get(role, -1e9) < 0.5:
                raise ArenaBrowserRequestError("Chat is sending too quickly")
            self.last_chat[role] = now
            self.chat_id += 1
            self.chat.append({"id": self.chat_id, "player": role,
                              "message": message.strip()})
        return self.state(role)

    def end(self, role):
        with self.lock:
            if role != "host":
                raise ArenaBrowserRequestError("Only the host can end LAN mode")
            self.enabled = False
            self.generation += 1
            self._invalidate_state_projection_cache()
            self.session.__init__()
            self.codes.clear()
            self.tokens.clear()
            self.claimed.clear()
            self.proposals = {"host": [], "guest": []}
            self.readiness = {"host": None, "guest": None}
            self.role_being_ids.clear()
            self.being_names.clear()
            self.chat.clear()
            self.resolution_message = None
            self.private_errors = {"host": None, "guest": None}
            self._message_revisions = {}
            self._status_revision = 0
            self._boundary_attempts.clear()
            return {"state": "ended", "generation": self.generation}
