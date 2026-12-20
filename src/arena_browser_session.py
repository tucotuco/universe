"""Server-owned empty/generated Arena browser session and safe projection."""

from __future__ import annotations

import copy
import csv
import hashlib
import inspect
import json
import logging
import re
import random
import secrets
import threading
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from action import Action
from arena_equipment_labels import weapon_group_display_label
from arena_initialization import ArenaInitializationRefusal, initialize_two_being_arena
from activities import RunAction, ReadyWeaponAction, ShieldEquipmentAction, ThrowAction, ShootAction
from melee_combat import MeleeStrike, effective_melee_reach_meters
from atomic_publication import RNGCursor
from arena_hex_map import HexAddress
from movement_intent import MovementIntent, MovementRateConditions
from arena_ui_trace import ArenaUITerminalTrace
from melee_defense import MeleeDefense
from measured_values import truncate_measurement


_DECIMAL = re.compile(r"[0-9]+\Z")
_SPOT_DISABLED = (
    "Spot is unavailable for generated Beings: the native Spot resolver requires target geometry; "
    "the generated candidate has none and resolves as unmodeled_target."
)
_MOVEMENT_DISABLED = (
    "Destination movement is unavailable because the player's native posture or facing is unknown."
)
_RATES = frozenset(("walk", "hustle", "jog", "run", "sprint"))
_CLIENT_SEQUENCE = re.compile(r"[1-9][0-9]{0,9}\Z")
_REPEATABLE_ARENA_ACTION_ROUTES = frozenset({
    "/api/generated/run", "/api/generated/pickup", "/api/generated/drop", "/api/generated/regrip",
    "/api/generated/ready-weapon", "/api/generated/shield-equipment",
    "/api/generated/ready-preparation", "/api/generated/delay",
    "/api/generated/spot", "/api/generated/search", "/api/generated/listen",
    "/api/generated/melee-strike", "/api/generated/touch",
    "/api/generated/grappling", "/api/generated/feint",
    "/api/generated/object-strike", "/api/generated/disarm",
    "/api/generated/break-weapon", "/api/generated/break-weapon-unarmed",
    "/api/generated/coup-de-grace", "/api/generated/dodge",
    "/api/generated/parry", "/api/generated/in-situ-position",
    "/api/generated/block", "/api/generated/yield",
})
_NONREPEATABLE_ARENA_ACTION_ROUTES = frozenset({
    "/api/generated/multiple-touch", "/api/generated/multiple-contact",
})
_RECORDED_ARENA_ACTION_ROUTES = (
    _REPEATABLE_ARENA_ACTION_ROUTES | _NONREPEATABLE_ARENA_ACTION_ROUTES)


@lru_cache(maxsize=1)
def _native_action_catalog():
    """Read the checked-in native Action catalog; labels are not support claims."""
    path = Path(__file__).resolve().parent / "config" / "actions.tsv"
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            expected = ("name", "target_type", "required_skill", "is_melee")
            if tuple(reader.fieldnames or ()) != expected:
                raise ValueError("native Action catalog schema is not supported")
            rows = []
            names = set()
            for row in reader:
                name = row["name"]
                if (type(name) is not str or not name or name in names
                        or row["target_type"] not in ("none", "being", "object", "weapon", "attack")
                        or type(row["required_skill"]) is not str
                        or row["is_melee"] not in ("True", "False")):
                    raise ValueError("native Action catalog row is malformed")
                names.add(name)
                rows.append({"name": name, "target_type": row["target_type"],
                             "required_skill": row["required_skill"],
                             "is_melee": row["is_melee"] == "True"})
            if not rows:
                raise ValueError("native Action catalog is empty")
            return tuple(rows)
    except (OSError, csv.Error, KeyError, ValueError) as exc:
        raise ArenaBrowserRequestError("native Action catalog is unavailable") from exc


@lru_cache(maxsize=1)
def _arena_action_inventory():
    """Return the complete stable set of selectable Arena Action variants."""
    path = Path(__file__).resolve().parent / "config" / "arena_action_inventory.tsv"
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            if tuple(reader.fieldnames or ()) != ("action_id", "name", "group"):
                raise ValueError("Arena Action inventory schema is not supported")
            rows = []
            names = set()
            identifiers = set()
            for row in reader:
                action_id, name, group = (row["action_id"], row["name"], row["group"])
                if (not action_id or not name or not group
                        or action_id in identifiers or name.casefold() in names):
                    raise ValueError("Arena Action inventory row is malformed or duplicated")
                identifiers.add(action_id)
                names.add(name.casefold())
                rows.append({"action_id": action_id, "name": name, "group": group})
            if len(rows) != 65:
                raise ValueError("Arena Action inventory does not match its reviewed R73 65 variants")
            arena_only = {"run", "search", "listen", "spot", "pick up",
                "shield bash", "plant tower shield", "orient tower shield"}
            aliases = {"deflect (unarmed)": "deflect", "ready weapon": "draw",
                       "shoot being": "shoot at object", "shoot object": "shoot at object",
                       "shoot fixed location": "shoot at location",
                       "touch being": "touch", "touch object": "touch"}
            retired = {"disengage", "dismount rider", "escape", "hold being",
                       "hold object", "launch at being", "launch at object"}
            non_actions = {"multiple action", "undefended attack"}
            adopted_rule_actions = {"pull", "nock", "drop", "regrip", "move",
                "change facing", "change posture", "span crossbow", "load crossbow"}
            configured = set()
            for source in _native_action_catalog():
                source_name = source["name"].casefold()
                if source_name in non_actions or source_name in retired:
                    continue
                configured.add(aliases.get(source_name, source_name))
            inventory_names = {row["name"].casefold() for row in rows}
            if configured != inventory_names - arena_only - adopted_rule_actions:
                raise ValueError("Arena Action inventory does not reconcile with native Action configuration")
            return tuple(rows)
    except (OSError, csv.Error, KeyError, ValueError) as exc:
        raise ArenaBrowserRequestError("Arena Action inventory is unavailable") from exc


@lru_cache(maxsize=None)
def _has_native_transactional_action_contract(action_type):
    """Confirm exact scheduler-preparer and resolver registrations read-only."""
    try:
        from scheduling import native_preparer
        from observer_proposals import _NATIVE_RESOLVERS
        resolver = inspect.getattr_static(action_type, "resolve", None)
        preparer = inspect.getattr_static(action_type, "prepare_schedule", None)
        return (_NATIVE_RESOLVERS.get(action_type) is resolver
                and native_preparer(object.__new__(action_type)) is preparer)
    except (AttributeError, TypeError, ValueError):
        return False


def _native_spot_actions(candidate, actor_id, sense=None):
    """Return exact native discovery Actions, including accepted Choice members."""
    from activities import SpotAction
    actions = {item.id: item for item in candidate.universe.event_history.values()
               if type(item) is SpotAction and item.actor_id == actor_id
               and (sense is None or item.event_type == sense)}
    for record in candidate.encounter._choice_book._choices.values():
        for member in record.members:
            item = member.action
            if (type(item) is SpotAction and item.actor_id == actor_id
                    and (sense is None or item.event_type == sense)):
                actions[item.id] = item
    return tuple(actions[key] for key in sorted(actions))


def _native_spot_action_pending(candidate, actor_id, sense):
    """Check scheduling state, not historical discovery outcomes."""
    pending = set(candidate.encounter.pending_action_list)
    pending.update(member.action.id
        for record in candidate.encounter._choice_book._choices.values()
        if record.view.state == 'accepted'
        for member in record.members)
    return any(action.id in pending
        for action in _native_spot_actions(candidate, actor_id, sense))


def _ability_modifier(score):
    if type(score) is not int or not 1 <= score <= 25:
        return None
    return -5 if score == 1 else (score - 10) // 2


def _armed_combat_strategy_limits(actor, weapon):
    """Derive the adopted R61 pool and caps for one armed melee Action."""
    combat = actor.get_skill_level("armed combat") or 0
    weapon_skill = actor.get_weapon_skill_level(weapon.original.obj_type) or 0
    if any(type(value) is not int or value < 0 for value in (combat, weapon_skill)):
        return {key: None for key in ("pool", "attack", "defense", "timing",
            "extra_damage", "attack_base_level", "defense_base_level")}
    strength = _ability_modifier(actor.STR())
    dexterity = _ability_modifier(actor.DEX())
    if strength is None or dexterity is None:
        return {key: None for key in ("pool", "attack", "defense", "timing",
            "extra_damage", "attack_base_level", "defense_base_level")}
    magic_bonus = weapon.current.magic_bonus
    if type(magic_bonus) is not int or magic_bonus < 0:
        if weapon.current.is_magical:
            return {"pool": None, "attack": None, "defense": None,
                    "timing": None, "extra_damage": None,
                    "attack_base_level": None, "defense_base_level": None}
        magic_bonus = 0
    pool = max(0, combat + weapon_skill + magic_bonus + strength + dexterity)
    return {"pool": pool, "attack": pool, "defense": pool,
            "timing": max(0, combat + dexterity),
            "extra_damage": max(0, combat + strength),
            "extra_damage_basis": {
                "skill_name": "Armed combat", "skill_level": combat,
                "strength_modifier": strength,
                "maximum": max(0, combat + strength)},
            "attack_base_level": max(0, weapon_skill),
            "defense_base_level": 0}


def _unarmed_combat_strategy_limits(actor, armor_check_penalty=0):
    """R61 pool and caps for an Action that uses the Being's body as weapon."""
    skill = actor.get_skill_level("unarmed combat") or 0
    strength = _ability_modifier(actor.STR())
    dexterity = _ability_modifier(actor.DEX())
    if (type(skill) is not int or skill < 0 or type(strength) is not int
            or type(dexterity) is not int or type(armor_check_penalty) is not int):
        return {key: None for key in ("pool", "attack", "defense", "timing",
            "extra_damage", "attack_base_level", "defense_base_level")}
    pool = max(0, 2 * skill + strength + dexterity - armor_check_penalty)
    return {"pool": pool, "attack": pool, "defense": pool,
        "timing": max(0, skill + dexterity),
        "extra_damage": max(0, skill + strength),
        "extra_damage_basis": {
            "skill_name": "Unarmed combat", "skill_level": skill,
            "strength_modifier": strength,
            "maximum": max(0, skill + strength)},
        "attack_base_level": skill, "defense_base_level": 0}


def _unarmed_armor_check_penalty(actor, universe):
    armor_id = actor.current.armor_id
    if armor_id is None:
        return 0
    armor = universe.get_object_by_id(armor_id)
    penalty = None if armor is None else armor.current.armor_check_penalty
    if type(penalty) is not int:
        raise ArenaBrowserRequestError(
            "The current armor check penalty is not represented; unarmed Strategy cannot be verified.")
    return penalty


def _strategy_preview_limits(limits, base_duration_seconds):
    """Attach preview values derived with the native Strategy timing rule."""
    if (type(limits) is not dict or type(limits.get("pool")) is not int
            or type(base_duration_seconds) is not int or base_duration_seconds < 1):
        return limits
    from strategy import Strategy
    timing_cap = limits.get("timing")
    if type(timing_cap) is not int or timing_cap < 0:
        return limits
    return {**limits,
        "base_duration_seconds": base_duration_seconds,
        "adjusted_duration_by_timing": {
            str(points): max(1, base_duration_seconds -
                Strategy(timing=points).timing_adjustment())
            for points in range(timing_cap + 1)},
        "timing_options": [{
            "points": points,
            "duration_seconds": max(1, base_duration_seconds -
                Strategy(timing=points).timing_adjustment()),
            "seconds_saved": base_duration_seconds - max(1, base_duration_seconds -
                Strategy(timing=points).timing_adjustment()),
        } for points in range(timing_cap + 1)]}


def _action_strategy_limits(actor, universe, action, *, unarmed=False):
    if unarmed:
        return _unarmed_combat_strategy_limits(
            actor, _unarmed_armor_check_penalty(actor, universe))
    weapon = universe.get_object_by_id(action.instrument_id)
    if weapon is None:
        return {key: None for key in ("pool", "attack", "defense", "timing",
            "extra_damage", "attack_base_level", "defense_base_level")}
    return _armed_combat_strategy_limits(actor, weapon)


def _melee_damage_die_sides(weapon, motion):
    key = {"swing": "S", "thrust": "T"}.get(motion)
    attacks = getattr(getattr(weapon, "current", None), "attacks", None)
    row = attacks.get(key) if key is not None and type(attacks) is dict else None
    sides = row.get("d") if type(row) is dict else None
    return sides if type(sides) is int and sides > 0 else None


def _validated_armed_combat_strategy(actor, weapon, values):
    from strategy import Strategy
    if (type(values) is not dict
            or set(values) - {"attack", "defense", "timing", "extra_damage"}
            or any(type(value) is not int or value < 0 for value in values.values())):
        raise ArenaBrowserRequestError("Combat Strategy allocations must be nonnegative whole numbers.")
    limits = _armed_combat_strategy_limits(actor, weapon)
    if limits["pool"] is None:
        raise ArenaBrowserRequestError(
            "The magical weapon's adopted Strategy bonus is unknown; allocation cannot be verified.")
    allocation = {key: values.get(key, 0)
                  for key in ("attack", "defense", "timing", "extra_damage")}
    if sum(allocation.values()) > limits["pool"]:
        raise ArenaBrowserRequestError(
            f"Combat Strategy spends {sum(allocation.values())} points but the current pool is {limits['pool']}.")
    for key, value in allocation.items():
        if value > limits[key]:
            raise ArenaBrowserRequestError(
                f"Combat Strategy {key.replace('_', ' ')} allocation exceeds its current limit of {limits[key]}.")
    return Strategy(**allocation)


def _validated_unarmed_combat_strategy(actor, universe, values):
    from strategy import Strategy
    if (type(values) is not dict
            or set(values) - {"attack", "defense", "timing", "extra_damage"}
            or any(type(value) is not int or value < 0 for value in values.values())):
        raise ArenaBrowserRequestError("Combat Strategy allocations must be nonnegative whole numbers.")
    limits = _unarmed_combat_strategy_limits(
        actor, _unarmed_armor_check_penalty(actor, universe))
    if limits["pool"] is None:
        raise ArenaBrowserRequestError("The current unarmed Strategy pool cannot be established from native skills and abilities.")
    allocation = {key: values.get(key, 0)
                  for key in ("attack", "defense", "timing", "extra_damage")}
    if sum(allocation.values()) > limits["pool"]:
        raise ArenaBrowserRequestError(
            f"Combat Strategy spends {sum(allocation.values())} points but the current pool is {limits['pool']}.")
    for key, value in allocation.items():
        if value > limits[key]:
            raise ArenaBrowserRequestError(
                f"Combat Strategy {key.replace('_', ' ')} allocation exceeds its current limit of {limits[key]}.")
    return Strategy(**allocation)


def _validated_throw_strategy(actor, projectile, values):
    from strategy import Strategy
    if (type(values) is not dict
            or set(values) - {"attack", "defense", "timing", "extra_damage"}
            or any(type(value) is not int or value < 0 for value in values.values())):
        raise ArenaBrowserRequestError("Throw Strategy allocations must be nonnegative whole numbers.")
    from activities import throw_strategy_limits
    limits = throw_strategy_limits(actor, projectile)
    if limits["pool"] is None:
        raise ArenaBrowserRequestError("The current Throw Strategy pool cannot be established from native skills and abilities.")
    allocation = {key: values.get(key, 0)
                  for key in ("attack", "defense", "timing", "extra_damage")}
    if sum(allocation.values()) > limits["pool"]:
        raise ArenaBrowserRequestError(
            f"Throw Strategy spends {sum(allocation.values())} points but the current pool is {limits['pool']}.")
    for key, value in allocation.items():
        if value > limits[key]:
            raise ArenaBrowserRequestError(
                f"Throw Strategy {key.replace('_', ' ')} exceeds its current limit of {limits[key]}.")
    return Strategy(**allocation)


def _native_arena_action_by_id(universe, encounter, action_id):
    """Resolve a declared Action from committed history or an accepted Choice.

    Accepted Actions live in the native ChoiceBook until their first committed
    boundary, so Universe.event_history alone cannot validate a pending Action
    associated with a tracked movement plan after Save/Load.
    """
    action = universe.get_event_by_id(action_id)
    if action is not None:
        return action
    book = getattr(encounter, "_choice_book", None)
    choices = getattr(book, "_choices", {})
    for choice in choices.values():
        if getattr(getattr(choice, "view", None), "state", None) != "accepted":
            continue
        for member in getattr(choice, "members", ()):
            candidate = getattr(member, "action", None)
            if getattr(candidate, "id", None) == action_id:
                return candidate
    return None


@dataclass(frozen=True)
class _MovementPlan:
    decision_id: str
    destination: object
    address: HexAddress
    rate: str
    facing_policy: str
    target_id: str | None = None
    associated_action_id: str | None = None
    tracking_lost: bool = False
    accepted_at: float = 0


class ArenaBrowserRequestError(ValueError):
    """A malformed or unavailable generated-Arena browser request."""

    def __init__(self, message, *, movement_refusal=None):
        super().__init__(message)
        self.movement_refusal = movement_refusal


def action_program_refusal_reason(error):
    """Report public composition diagnostics without native resource identities."""
    from action_choice import ChoiceRejected
    if isinstance(error, ChoiceRejected):
        public_codes = {"multiple_action_priority", "orphaned_priority",
                        "multiple_action_skill", "multiple_action_shared_defense"}
        diagnostic = error.diagnostics[0]
        if diagnostic.code in public_codes:
            return diagnostic.reason
    return "Review current targets, equipment, start offsets and resource allocations."


def _safe_native_progression_diagnostic(exc):
    """Return a bounded, privacy-safe reason code for server diagnostics."""
    chain = []
    current = exc
    while current is not None and len(chain) < 8:
        chain.append(current)
        current = getattr(current, "__cause__", None)
    for item in chain:
        message = str(item)
        if message.startswith("lifecycle Action registry/owner mismatch"):
            values = {}
            for field in ("registry_key_matches", "parent_matches"):
                match = re.search(rf"{field}=(True|False)", message)
                values[field] = "unknown" if match is None else match.group(1).lower()
            return ("lifecycle_action_owner_mismatch "
                    f"registry_key_matches={values['registry_key_matches']} "
                    f"parent_matches={values['parent_matches']}")
    names = {type(item).__name__ for item in chain}
    if "EvaluationIntegrityError" in names:
        return "native_evaluation_integrity"
    if "SettlementIntegrityError" in names:
        return "native_settlement_integrity"
    if "IntervalIntegrityError" in names:
        return "native_interval_integrity"
    return "native_progression_failure"


def _safe_movement_refusal(refusal):
    """Map privileged native refusal details to an allowlisted player reason."""
    from movement_intent import MovementIntentRefusal

    current = refusal
    while current is not None and not isinstance(current, MovementIntentRefusal):
        current = current.__cause__
    if current is None:
        return None
    if current.code == "ineligible_actor":
        category = "actor_unable_to_move"
        message = ("Your Being is at 0 HP or below and cannot take voluntary movement under "
                   "the adopted rules.")
    elif current.code in ("no_movement_rate", "incapacitated"):
        category = "rate_unavailable"
        message = ("Your current native condition and the selected movement rate permit no "
                   "positive movement this second.")
    elif current.code == "unsupported_race":
        category = "unsupported_movement_profile"
        message = "Your Being's native movement profile is not supported, so this rate cannot be evaluated."
    elif current.code == "invalid_rate":
        category = "unsupported_rate"
        message = "The selected movement rate is not supported by the native movement rules."
    elif current.code.startswith(("unknown_", "missing_", "invalid_native", "stale_native")):
        category = "native_prerequisite_unavailable"
        message = "A required authoritative movement condition is unavailable; movement was not committed."
    else:
        category = "movement_prerequisite_not_met"
        message = "The native movement prerequisites were not met; movement was not committed."
    message += " No Encounter time or position changed; your destination plan remains selected."
    return {"category": category, "message": message}


def _parse_decimal(payload, key, minimum):
    value = payload.get(key)
    if type(value) is not str or _DECIMAL.fullmatch(value) is None:
        raise ArenaBrowserRequestError(f"{key} must be a decimal integer string")
    try:
        number = int(value, 10)
    except ValueError as exc:
        raise ArenaBrowserRequestError(f"{key} is too large to parse exactly") from exc
    if number < minimum:
        raise ArenaBrowserRequestError(f"{key} must be at least {minimum}")
    return number


class GeneratedArenaSession:
    """A replace-on-success generated Arena session with no initial Encounter."""

    def __init__(self, *, root_seed_factory=None, trace_ui=False, trace_stream=None,
                 ground_item_descriptions=None, ground_loadout_profile=None,
                 authored_draw_scenario=None, default_equipment_mode="unequipped"):
        self._root_seed_factory = root_seed_factory or (lambda: secrets.randbits(256))
        self._lock = threading.RLock()
        self._active = None
        from arena_audio_configuration import default_configuration
        self._audio_configuration = default_configuration()
        self._attack_dc_events = []
        self._authored_scenario_id = None
        self._encounter_name = None
        self._player_name = None
        self._rng_cursor = None
        self._player_action_id = None
        self._player_action_outcome = None
        self._pickup_action_id = None
        self._pickup_action_outcome = None
        self._ready_weapon_action_id = None
        self._ready_weapon_action_outcome = None
        self._ready_weapon_end_time = None
        self._opponent_strategy = "none"
        self._encounter_mode = "player_vs_arena"
        self._arena_strategies = ["none", "none"]
        self._opponent_attack_refusal = "strategy_disabled"
        self._cheat_mode = False
        self._diagnostic_revision = 0
        self._diagnostic_cache = None
        self._movement_plan = None
        self._last_movement_rate = "walk"
        self._movement_sequence = 0
        self._movement_outcome = None
        self._previous_self_positions = {}
        self._trace = ArenaUITerminalTrace(trace_ui, stream=trace_stream)
        # Optional caller-owned initial conditions; the browser still exposes
        # only its existing three Generate fields and has no gear distribution.
        self._ground_item_descriptions = copy.deepcopy(ground_item_descriptions)
        self._ground_loadout_profile = copy.deepcopy(ground_loadout_profile)
        from arena_loadout_profiles import bundled_profiles
        self._bundled_ground_profiles = bundled_profiles()
        self._uploaded_ground_profiles = {}
        self._selected_ground_profile_id = (
            None if self._ground_loadout_profile is None else
            self._ground_loadout_profile.get("profile_id", "caller-profile"))
        if authored_draw_scenario is not None and (
                ground_item_descriptions is not None or ground_loadout_profile is not None):
            raise ArenaBrowserRequestError(
                "authored Draw scenario cannot be combined with another initial equipment source")
        if authored_draw_scenario is not None:
            from arena_authored_draw_scenario import validate_scenario
            try:
                authored_draw_scenario = validate_scenario(authored_draw_scenario)
            except ValueError as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
        self._authored_draw_scenario = copy.deepcopy(authored_draw_scenario)
        if default_equipment_mode not in ("equipped", "unequipped"):
            raise ArenaBrowserRequestError("default equipment mode must be equipped or unequipped")
        self._default_equipment_mode = (
            "unequipped" if authored_draw_scenario is not None else default_equipment_mode)
        self._view_handles = {}
        self._shield_attack_handles = {}
        self._selected_entity_handle = None
        # Action target is a player-owned parameter selection, independent of
        # which Being/Object inspector is currently open.
        self._action_target_entity_id = None
        # Bounded exact declaration snapshot for the player's most recently
        # accepted complete Action Program. The native ChoiceBook remains the
        # authority for whether it is pending; this copy only lets the editor
        # reopen the member parameters when constructing a complete replacement.
        self._last_action_program_payload = None
        self._last_action_program_action_ids = ()
        self._last_action_program_choice_id = None
        self._repeat_version_key = secrets.token_bytes(32)
        self._repeat_action_witness = None
        self._repeat_action_peers = ()
        self._repeat_action_ambiguous = False
        self._repeat_action_path = None
        self._repeat_action_payload = None
        self._repeat_action_terminal_status = None
        self._display_names = {}
        # Observer designations are current presentation state. This separate
        # timeline preserves wording attached to evidence already seen; later
        # evidence uses the designation in effect when it was observed.
        self._display_name_history = {}
        self._action_history_cache_identity = None
        self._action_history_cache_boundary = None
        self._action_history_cache = {}
        self._base_action_lookup_identity = None
        self._base_action_lookup_signature = None
        self._base_action_lookup_cache = {}
        # Append-only presentation cache for observer evidence and committed
        # outcomes. Live progression consumes authoritative current state and
        # appends only newly committed presentation rows.
        self._observer_history_projection_cache = None

    @property
    def trace_ui_enabled(self):
        return self._trace.enabled

    def begin_trace_request(self, action, client_sequence_header=None):
        client_sequence = None
        if (type(client_sequence_header) is str
                and _CLIENT_SEQUENCE.fullmatch(client_sequence_header)):
            client_sequence = int(client_sequence_header)
        return self._trace.begin_request(action, client_sequence)

    def finish_trace_request(self, request_id, client_sequence, action, status,
                             http_status, *, classification=None, detail=None):
        self._trace.http_result(request_id, client_sequence, action, status,
                                http_status, classification=classification, detail=detail)

    def accept_client_trace(self, payload):
        return self._trace.client_event(payload)

    @staticmethod
    def _trace_position(position):
        if position is None:
            return "none"
        return "(" + ",".join(f"{value:.6g}" for value in position.as_tuple()) + ")"

    @staticmethod
    def _trace_cell(candidate, position):
        if position is None:
            return "none"
        address = candidate.arena_map.layout.cell_at_position(position)
        return "none" if address is None else f"({address.column},{address.row})"

    def _trace_advance_state(self, candidate, request_id, client_sequence,
                             before_time, before_position, before_cell, plan,
                             status, *, reason=None):
        if not self._trace.enabled:
            return
        after_time = candidate.encounter.time
        after_position = candidate.participants[0].native.being.get_position()
        after_cell = self._trace_cell(candidate, after_position)
        displacement = (None if before_position is None or after_position is None else
                        math.dist(before_position.as_tuple(), after_position.as_tuple()))
        plan_text = "none"
        remaining = "none"
        if plan is not None:
            plan_text = (f"cell=({plan.address.column},{plan.address.row}),"
                         f"rate={plan.rate},policy={plan.facing_policy}")
            remaining = ("unknown" if after_position is None else
                         f"{math.dist(after_position.as_tuple(), plan.destination.as_tuple()):.6g}")
        movement = "no_plan" if plan is None else (
            "arrival" if after_position == plan.destination else
            "zero_displacement" if displacement == 0 else
            "movement_unknown" if displacement is None else "moving")
        parts = [f"action=advance status={status}",
                 f"time={before_time}->{after_time}",
                 f"position={self._trace_position(before_position)}->{self._trace_position(after_position)}",
                 f"cell={before_cell}->{after_cell}",
                 f"displacement_m={'unknown' if displacement is None else format(displacement, '.6g')}",
                 f"movement={movement}", f"plan={plan_text}", f"remaining_m={remaining}"]
        if reason:
            parts.append(f"reason={reason}")
        self._trace.native_advance(request_id, client_sequence, " ".join(parts))

    @property
    def active_candidate(self):
        """Internal authoritative candidate accessor for tests and host integration."""
        with self._lock:
            return self._active

    def _display_name_at(self, identity, observed_at, fallback):
        """Return this observer's designation as of an evidence timestamp."""
        name = fallback
        timeline = self._display_name_history.get(identity, ())
        for effective_at, designation in timeline:
            if effective_at > observed_at:
                break
            name = fallback if designation is None else designation
        return name

    def save_encounter_bytes(self):
        """Capture the native graph and its Arena session sidecar atomically."""
        from arena_native_snapshot import capture
        from arena_persistence import encode
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before saving")
            try:
                self._validate_initial_equipment_provenance(self._active)
                inventory=capture(self._active.universe,self._active.encounter,self._rng_cursor)
                return encode(self,inventory)
            except (TypeError,ValueError,RuntimeError) as exc:
                detail = str(exc)
                raise ArenaBrowserRequestError(
                    "This Arena state cannot be saved yet; native checkpoint validation refused it: "
                    +detail) from exc

    def save_native_encounter_bytes(self):
        """Export the Arena consumer envelope around the native persistence API."""
        from arena_persistence import encode_native_session
        from native_persistence import export_save
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before saving")
            try:
                self._validate_initial_equipment_provenance(self._active)
                from transactional_progression import mode_of
                encounter = self._active.encounter
                if mode_of(encounter) == 'legacy':
                    # Preserve the complete established `/12` writer for any
                    # live legacy-mode session, including old loaded files.
                    # Native transactional progression is the only path that
                    # switches the normal browser Save to native persistence.
                    return self.save_encounter_bytes()
                # Target-free Search can attach an observer-owned Object
                # evidence ledger to the actor and its accepted SpotAction.
                # Bind that exact ledger by stable observer identity so the
                # native graph can preserve and rebind it across Save/Load.
                from checkpoint_adapters import RecipientBinding
                candidate = self._active
                recipient_bindings = []
                for participant in candidate.participants:
                    being = participant.native.being
                    ledger = being.__dict__.get('_arena_search_object_ledger')
                    if ledger is None:
                        continue
                    recipient_bindings.append(RecipientBinding(
                        candidate.universe, candidate.encounter.id,
                        f'arena-search-object-evidence:{being.id}',
                        'observer_object_evidence', (being.id,), ledger))
                native_wire = export_save(self._active.encounter,
                    recipient_bindings=tuple(recipient_bindings))
                return encode_native_session(self, native_wire)
            except (TypeError, ValueError, RuntimeError) as exc:
                detail = str(exc)
                raise ArenaBrowserRequestError(
                    "This Arena state cannot be saved yet; native persistence refused it: "
                    + detail) from exc

    def save_calculation_ledger_bytes(self):
        """Export receipt-backed calculations as a separate human-readable text file."""
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate or load an Encounter before exporting its calculation ledger")
            if not self._objective_diagnostics_authorized_unlocked():
                raise ArenaBrowserRequestError(
                    "Enable objective diagnostics with explicit Cheat mode before exporting the Calculation Ledger.")
            view = self._view_unlocked()
            lines = ["Universe Arena Calculation Ledger",
                f"Encounter: {self._encounter_name}",
                f"Exported at t={int(view['time_seconds'])} s",
                "Receipt-backed native calculations; unavailable facts are not reconstructed.", ""]
            parameter_labels = {
                "base_attack_dc": "Base attack DC",
                "circumstantial_attack_dc_adjustment": "Circumstantial attack DC adjustment",
                "effective_attack_dc": "Effective attack DC",
                "final_modified_attack_roll": "Final modified attack roll",
                "attack_roll_succeeds": "Attack roll meets DC",
                "attack_roll_after_block_and_yield": "Attack roll after Block/Yield",
                "attacker_skill_rank": "Attacker skill bonus",
                "attack_strategy": "Attack Strategy",
                "attack_effective_total": "Attack modifiers total (Strategy allocation plus applicable modifiers)",
                "multiple_action_priority_penalty": "Multiple Action penalty",
                "offhand_penalty": "Off-hand penalty",
                "armor_check_penalty": "Armor check penalty",
                "buckler_penalty": "Buckler penalty",
                "feint_bonus": "Feint bonus", "pin_bonus": "Pin bonus",
                "charge_bonus": "Charge bonus",
                "pole_set_charge_bonus": "Set charge bonus",
                "defender_base_strategy": "Defender base Strategy",
                "parry_bonus": "Parry bonus",
                "defender_effective_total": "Defender modifiers total",
                "fatigue_ability_adjustment": "Fatigue adjustment",
                "effective_difficulty": "Effective difficulty",
                "attack_defense_margin": "Attack margin",
                "weapon_damage_die_sides": "Weapon damage die",
                "weapon_damage_penetration": "Weapon penetration",
                "armor_selected_penetration": "Armor-selected penetration type",
                "armor_selected_hardness": "Selected armor hardness",
                "armor_selected_stopping_power": "Selected armor stopping power",
                "armor_penetration_comparison": "Penetration consequence comparison",
                "armor_penetration_selection_reason": "Penetration selection reason",
                "extra_damage_added": "Extra damage added",
                "ordinary_damage_dice": "Ordinary damage dice",
                "weapon_damage_multiplier": "Damage multiplier",
                "critical_damage_uses_second_die": "Critical extra die",
                "damage_recipient_is_declared_target": "Damage recipient is declared target",
            }
            def scalar(value):
                if type(value) is float:
                    return f"{value:.6g}"
                if value is None:
                    return "unavailable"
                if type(value) in (str, int, bool):
                    return str(value)
                if type(value) in (tuple, list):
                    return ", ".join(scalar(item) for item in value)
                return "unavailable"
            for index, row in enumerate(view.get("calculation_ledger", ()), start=1):
                calculation = row.get("calculation", {})
                if type(calculation) is not dict:
                    calculation = {}
                time_seconds = row.get("time_seconds")
                timestamp = (f"t={int(time_seconds)} s" if type(time_seconds) in (int, float)
                             else "time unavailable")
                parts = [f"{index}. [{timestamp}] {row.get('actor') or 'Unknown actor'} — {row.get('action') or 'Action'}"]
                if row.get("target"):
                    parts.append(f"Target: {row['target']}")
                if row.get("instrument"):
                    parts.append(f"using {row['instrument']}")
                parts.append(f"Outcome: {row.get('outcome') or 'unavailable'}")
                if calculation.get("status") != "available":
                    parts.append("Calculation unavailable: " + str(
                        calculation.get("reason", "not exposed by observer evidence")))
                    lines.append(" | ".join(parts))
                    continue
                allocations = calculation.get("strategy", {})
                if allocations:
                    parts.append("Strategy: " + ", ".join(
                        f"{name.replace('_', ' ')} {value}" for name, value in allocations.items()))
                    timing = calculation.get("timing", {})
                    saved = timing.get("seconds_saved") if type(timing) is dict else None
                    if type(saved) in (int, float):
                        parts.append(f"Timing cost {timing.get('points')} point(s); "
                            f"saved {saved:g} s from {timing.get('base_seconds'):g} s base")
                if type(calculation.get("duration_seconds")) in (int, float):
                    parts.append(f"Duration: {calculation['duration_seconds']:g} s")
                if row.get("outcome") in ("miss", "out_of_reach", "not_facing", "spectacular miss", "drop weapon"):
                    parts.append("Damage: not applicable; no damage roll was drawn")
                draws = calculation.get("draws", ())
                if draws:
                    parts.append("Rolls: " + "; ".join(
                        f"{draw.get('purpose', 'roll')} = {draw.get('value', 'unavailable')}"
                        for draw in draws))
                for fact in calculation.get("native_facts", ()):
                    name = fact.get("name", "Native fact")
                    value = fact.get("value")
                    if name == "distance" and type(value) in (int, float):
                        parts.append(f"Distance to target: {value:.2f} m")
                    elif name == "resolution_parameters" and type(value) in (tuple, list):
                        labelled = [f"{parameter_labels.get(key, key.replace('_', ' '))} {scalar(item)}"
                                    for key, item in value]
                        if labelled:
                            parts.append("Resolution: " + "; ".join(labelled))
                    else:
                        fact_labels = {"distance": "Measured distance",
                            "relative_charge_speed_yd_s": "Relative charge speed"}
                        parts.append(f"{fact_labels.get(name, name.replace('_', ' '))}: {scalar(value)}")
                effects = calculation.get("native_effects", ())
                if effects:
                    effect_text = []
                    for effect in effects:
                        target = effect.get("target") or "observed target"
                        if effect.get("kind") == "protection":
                            armor_terms = ("; hardness " + scalar(effect["hardness"])
                                + "; stopping power " + scalar(effect["stopping_power"])
                                if effect.get("layer") == "armor" else "")
                            if effect.get("layer") == "armor":
                                armor_terms += "; penetration type " + scalar(
                                    effect.get("penetration_type"))
                                comparison = effect.get("penetration_comparison")
                                reason = effect.get("penetration_selection_reason")
                                if comparison:
                                    armor_terms += "; candidate consequences " + scalar(comparison)
                                if reason:
                                    armor_terms += "; selection reason " + scalar(reason)
                            effect_text.append(
                                f"{target} {effect.get('layer')} protection "
                                f"incoming {scalar(effect.get('incoming'))}, "
                                f"passed {scalar(effect.get('passed'))}{armor_terms}")
                        else:
                            effect_text.append(
                                f"{target} {effect.get('component')} damage "
                                f"{scalar(effect.get('amount'))}")
                    parts.append("Native effects: " + "; ".join(effect_text))
                if calculation.get("diagnostic_targets") is not None:
                    for target in calculation["diagnostic_targets"]:
                        before, after = target.get("hp_before"), target.get("hp_after")
                        if before is not None and after is not None:
                            parts.append(f"Objective HP for {target.get('name', 'Being')}: {before} → {after} ({target.get('hp_basis', 'native receipt')})")
                for name in calculation.get("unavailable_facts", ()):
                    parts.append(f"{name.replace('_', ' ')} unavailable to ordinary observer")
                lines.append(" | ".join(parts))
            return ("\n".join(lines).rstrip() + "\n").encode("utf-8")

    @staticmethod
    def _validate_initial_equipment_provenance(candidate):
        from arena_initial_equipment import validate_saved_equipment_row
        mode = candidate.equipment_mode
        rows = candidate.initial_equipment_provenance
        if mode == "unequipped":
            if rows:
                raise ArenaBrowserRequestError("unequipped Arena has an unexpected initial kit claim")
            return True
        if mode != "equipped" or type(rows) not in (tuple, list) or len(rows) != 2:
            raise ArenaBrowserRequestError("equipped Arena does not record both participants' initial kits")
        by_being = {row.get("being_id"): row for row in rows if type(row) is dict}
        if len(by_being) != 2 or set(by_being) != set(candidate.encounter.being_list):
            raise ArenaBrowserRequestError("initial kit identities do not match native Encounter participants")
        source_by_being = {participant.native.being.id: participant.native.source_record_bytes
                           for participant in candidate.participants}
        for being_id in candidate.encounter.being_list:
            being = candidate.universe.get_object_by_id(being_id)
            try:
                validate_saved_equipment_row(
                    by_being[being_id], being, source_by_being[being_id], candidate.universe,
                    candidate.encounter)
            except (TypeError, ValueError, KeyError) as exc:
                raise ArenaBrowserRequestError(
                    "initial equipment commitment disagrees with its source profile or native state: "
                    + str(exc)) from exc
        return True

    def load_encounter_bytes(self, wire):
        """Validate and atomically replace this session from a portable native file."""
        import base64
        import hashlib
        from arena_persistence import decode
        from arena_native_snapshot import restore as restore_native
        from arena_initialization import (ArenaInitializationCandidate,ArenaMap,
            ArenaWorldPremise,ArenaParticipant,ArenaPlacement)
        from arena_hex_map import ArenaHexLayout
        from arena_ground_objects import ArenaGroundObject
        from npcgen_arena_adapter import ArenaNativeBeing
        from spatial.state import CartesianPosition
        from arena_movement_plan_checkpoint import decode as decode_plan

        try:
            data=decode(wire)
            meta=data['session']
            roots = data.get('native_roots')
            if roots is None:
                universe,encounter,rng_owner=restore_native(data['decoded_native'])
            else:
                universe,encounter,rng_owner=roots
            attack_dc_events = meta.get('attack_dc_events')
            if (type(attack_dc_events) is not list
                    or (attack_dc_events and
                        (attack_dc_events[-1]['value'] != encounter.attack_dc
                         or any(row['time_seconds'] > encounter.time
                                for row in attack_dc_events)))
                    or (not attack_dc_events and encounter.attack_dc != 15)):
                raise ArenaBrowserRequestError(
                    "Saved Attack DC events disagree with the current native Encounter value")
            from arena_audio_configuration import validate_configuration_manifest
            try:
                audio_configuration = validate_configuration_manifest(
                    meta.get('audio_configuration'), data.get('audio_assets'))
            except (TypeError, ValueError) as exc:
                raise ArenaBrowserRequestError(
                    f"Saved sound configuration was refused: {exc}") from exc
            siege_scenario = meta.get('authored_scenario_id') in (
                'physical-siege-light-catapult',
                'physical-siege-heavy-catapult', 'physical-siege-trebuchet',
                'physical-siege-heavy-catapult-bull-rush')
            expected_participants = (2 if not siege_scenario else
                (2 if meta['authored_scenario_id'] == 'physical-siege-light-catapult'
                 else 5))
            if (len(encounter.being_list)!=expected_participants
                    or meta['player_id']!=encounter.being_list[0]
                    or meta['opponent_id']!=encounter.being_list[1]
                    or meta['starting_experience']!=universe.get_object_by_id(meta['player_id']).original.experience):
                raise ArenaBrowserRequestError(
                    "Saved Arena participant order or starting experience disagrees with native state")
            width,height=meta['map']
            layout=ArenaHexLayout.rectangle(width,height)
            premise_data=meta['world_premise']
            if (type(premise_data) is not list or len(premise_data)!=6
                    or premise_data[:2]!=['Plains','Road']
                    or premise_data[2:4]!=[float(1.0).hex(),float(1.0).hex()]
                    or premise_data[4:]!=[True,False]):
                raise ArenaBrowserRequestError("Saved Arena movement premise is unsupported")
            premise=ArenaWorldPremise(premise_data[0],premise_data[1],
                float.fromhex(premise_data[2]),float.fromhex(premise_data[3]),
                premise_data[4],premise_data[5])
            participants=[]
            source_rows={row[1]:row for row in meta['source_beings']}
            for index,being_id in enumerate(encounter.being_list):
                row=source_rows.get(being_id)
                expected_role = ('player_controlled' if index == 0 else
                    'arena_controlled' if index == 1 else 'siege_crew')
                if (type(row) is not list or len(row)!=6
                        or row[0] != expected_role
                        or index > 1 and not siege_scenario):
                    raise ArenaBrowserRequestError("Saved Arena source provenance is incomplete")
                source=base64.b64decode(row[2],validate=True)
                if hashlib.sha256(source).hexdigest()!=row[3]:
                    raise ArenaBrowserRequestError("Saved Arena source record digest is invalid")
                being=universe.get_object_by_id(being_id)
                from npcgen_arena_adapter import validate_arena_initial_profile
                profile=object.__getattribute__(being, "__dict__").get("_arena_initial_profile")
                if not validate_arena_initial_profile(profile, source):
                    raise ArenaBrowserRequestError(
                        "Saved Arena initial Age/Class/skill provenance is inconsistent")
                position=being.get_position()
                address=layout.cell_at_position(position)
                if address is None:
                    raise ArenaBrowserRequestError("Saved Being position lies outside its recorded Arena map")
                from npcgen_arena_adapter import validate_npcgen_invocation
                validate_npcgen_invocation(row[4], row[5], source, meta['starting_experience'])
                native=ArenaNativeBeing(being,source,row[3],row[4],row[5])
                placement=ArenaPlacement(row[0],being_id,address.column,address.row,position)
                participants.append(ArenaParticipant(row[0],native,placement,0,0,
                    "restored from native checkpoint", "restored from native checkpoint"))
            ground=[]
            for row in meta['ground_objects']:
                if type(row) is not list or len(row)!=8 or row[1] not in encounter.non_being_object_list:
                    raise ArenaBrowserRequestError("Saved ground Object source mapping is malformed")
                point=CartesianPosition(*(float.fromhex(value) for value in row[7]))
                ground.append(ArenaGroundObject(row[0],row[1],row[2],row[3],row[4],
                    row[5],row[6],point))
            candidate=ArenaInitializationCandidate(universe,encounter,
                ArenaMap(width,height,layout),premise,meta['starting_experience'],
                meta['root_seed'],meta['placement_seed'],
                participants[0].native.generator_context,tuple(participants),(),tuple(ground),
                tuple((row.source_item_id,row.native_object_id) for row in ground),
                layout,0,tuple(meta['ground_loadout_provenance']),
                tuple(meta['initial_equipment_provenance']),meta['equipment_mode'])
            self._validate_initial_equipment_provenance(candidate)
            if siege_scenario:
                from arena_authored_siege_scenario import validate_scenario
                if (meta['equipment_mode'] != 'unequipped'
                        or not validate_scenario(universe, encounter,
                            meta['authored_scenario_id'])):
                    raise ArenaBrowserRequestError(
                        'Saved siege scenario engine, payload, or crew provenance is inconsistent')
            elif meta.get('authored_scenario_id') == 'physical-projectile-deflect-demo':
                from being import BeingInstance
                from arena_authored_deflect_scenario import (scenario_source,
                    weapon_source)
                player = universe.get_object_by_id(meta['player_id'])
                opponent = universe.get_object_by_id(meta['opponent_id'])
                practice_weapons = [(item, weapon_source(item)) for item in
                    universe.object_registry.object_instances.values()]
                practice_weapons = [(item, row) for item, row in practice_weapons
                    if row is not None]
                practice_weapon = practice_weapons[0][0] if len(practice_weapons) == 1 else None
                practice_flight = (None if practice_weapon is None else
                    object.__getattribute__(practice_weapon, "__dict__").get(
                        "_projectile_flight"))
                weapon_custody_valid = (practice_weapon is not None
                    and ((practice_weapon.parent_container_id == opponent.id
                            and practice_weapon.id in opponent.weapons)
                        or (practice_flight is not None
                            and practice_flight.attacker_id == opponent.id
                            and practice_flight.status in ("in_flight", "landed")
                            and practice_weapon.parent_container_id in
                                (None, opponent.id, player.id))))
                recovered_practice_weapon = (practice_weapon is not None
                    and practice_weapon.parent_container_id == player.id
                    and practice_weapon.id in player.possessions
                    and set(player.possessions) == {practice_weapon.id}
                    and set(player.weapons).issubset({practice_weapon.id}))
                player_loadout_valid = ((not player.possessions and not player.weapons)
                    or recovered_practice_weapon)
                valid = (scenario_source(player) is not None
                    and any(player.current.body_parts.get(hand) is None
                            for hand in ('left hand', 'right hand'))
                    and player_loadout_valid
                    and player.current.armor_id is None
                    and type(opponent) is BeingInstance
                    and len(practice_weapons) == 1
                    and practice_weapons[0][1].get('owner_id') == opponent.id
                    and weapon_custody_valid)
                if not valid:
                    raise ArenaBrowserRequestError(
                        "Saved Deflect practice provenance is inconsistent")
            elif meta.get('authored_scenario_id') == 'physical-pull-object-demo':
                from arena_authored_pull_scenario import validate_scenario
                if (meta['equipment_mode'] != 'unequipped'
                        or not validate_scenario(universe, encounter)):
                    raise ArenaBrowserRequestError(
                        'Saved Object Pull scenario provenance is inconsistent')
            elif meta.get('authored_scenario_id') == 'physical-rope-tug-demo':
                from arena_authored_rope_tug_scenario import validate_scenario
                if (meta['equipment_mode'] != 'unequipped'
                        or not validate_scenario(universe, encounter)):
                    raise ArenaBrowserRequestError(
                        'Saved Rope tug scenario provenance is inconsistent')
            elif meta.get('authored_scenario_id') in (
                    'ordinary-dagger-draw', 'physical-archery-shortbow',
                    'physical-archery-light-crossbow',
                    'physical-archery-repeating-crossbow'):
                from weapon import WeaponInstance
                player = universe.get_object_by_id(meta['player_id'])
                if meta.get('authored_scenario_id') == 'ordinary-dagger-draw':
                    from arena_authored_draw_scenario import native_scenario_source
                    registry_items = tuple(universe.object_registry.object_instances.values())
                    tagged = [(item, native_scenario_source(item)) for item in registry_items
                        if type(item) is WeaponInstance and item.current.obj_type == 'Dagger']
                    tagged = [(item, row) for item, row in tagged if row is not None]
                    authored = [(item, row) for item, row in tagged
                        if row == {'scenario_id': 'ordinary-dagger-draw',
                                   'owner_id': player.id}]
                    item = authored[0][0] if len(authored) == 1 else None
                    flight = (None if item is None else
                        object.__getattribute__(item, '__dict__').get('_projectile_flight'))
                    carried = (item is not None
                        and item.parent_container_id == player.id
                        and item.id in player.possessions)
                    thrown = (item is not None
                        and item.parent_container_id is None
                        and item.id in encounter.non_being_object_list
                        and item.get_position() is not None
                        and flight is not None and flight.attacker_id == player.id
                        and flight.status in ('in_flight', 'landed'))
                    valid = (len(tagged) == 1 and len(authored) == 1
                        and (carried or thrown))
                else:
                    from arena_authored_archery_scenario import scenario_source
                    registry_items = tuple(universe.object_registry.object_instances.values())
                    tagged = [(item, scenario_source(item)) for item in registry_items]
                    tagged = [(item, row) for item, row in tagged if row is not None]
                    launchers = [(item, row) for item, row in tagged
                        if row.get('role') == 'launcher']
                    ammunition = [(item, row) for item, row in tagged
                        if row.get('role') == 'ammunition']
                    expected_ammunition = (12 if meta['authored_scenario_id'] ==
                        'physical-archery-repeating-crossbow' else 6)
                    valid = (len(launchers) == 1 and len(ammunition) == expected_ammunition
                        and launchers[0][1].get('scenario_id') == meta['authored_scenario_id']
                        and launchers[0][1].get('owner_id') == player.id
                        and launchers[0][0].id in player.possessions
                        and launchers[0][0].id in player.current.body_parts.values()
                        and {row.get('ordinal') for _item, row in ammunition} == set(range(expected_ammunition))
                        and all(row.get('owner_id') == player.id
                            and row.get('scenario_id') == meta['authored_scenario_id']
                            for _item, row in tagged))
                if not valid:
                    raise ArenaBrowserRequestError("Saved authored scenario provenance is inconsistent")
            plan_wire=(None if meta['movement_plan_base64'] is None else
                base64.b64decode(meta['movement_plan_base64'],validate=True))
            plan_data=None if plan_wire is None else decode_plan(plan_wire)
            plan=(None if plan_data is None else _MovementPlan(
                plan_data.decision_id, CartesianPosition(*plan_data.destination),
                HexAddress(*plan_data.cell), plan_data.rate, plan_data.facing_policy,
                target_id=plan_data.target_id,
                associated_action_id=plan_data.associated_action_id,
                accepted_at=plan_data.accepted_at))
            if plan_data is not None:
                if (plan_data.universe_id!=universe.id or plan_data.encounter_id!=encounter.id
                        or plan_data.actor_id!=meta['player_id'] or plan_data.checkpoint_boundary!=encounter.time
                        or (encounter.arena_movement_activation is not None
                            and (encounter.arena_movement_activation.actor_id!=plan_data.actor_id
                                 or encounter.arena_movement_activation.time!=0))):
                    raise ArenaBrowserRequestError("Saved movement plan disagrees with native activation state")
                if plan_data.target_id is not None:
                    from arena_perception import ArenaPerceptionLedger
                    target = universe.get_object_by_id(plan_data.target_id)
                    target_ledger = object.__getattribute__(
                        universe.get_object_by_id(meta['player_id']), "__dict__").get("_arena_perception_ledger")
                    if (target is None or type(target_ledger) is not ArenaPerceptionLedger
                            or target_ledger.observer_id != meta['player_id']
                            or not any(row.entity_id == plan_data.target_id
                                       for row in target_ledger.history)):
                        raise ArenaBrowserRequestError(
                            "Saved tracked movement target lacks the player's own retained observation evidence")
                if plan_data.associated_action_id is not None:
                    associated = _native_arena_action_by_id(
                        universe, encounter, plan_data.associated_action_id)
                    if (associated is None or associated.actor_id != meta['player_id']
                            or associated.target_id != plan_data.target_id):
                        raise ArenaBrowserRequestError(
                            "Saved attack-associated movement disagrees with its native Action identity")
            # A saved time-zero Arena becomes playable on successful Load. This
            # records native activation only; it does not schedule an Action,
            # advance time, or draw from the restored RNG owner.
            encounter.activate_arena_from_pristine_state(meta['player_id'], rng_owner=rng_owner)
            # This is optional presentation evidence, not a committed
            # Encounter history. A supported native Action can advance the
            # Encounter without updating this browser-only movement hint; its
            # consumer already ignores stale entries unless they are exactly
            # from the immediately preceding second. Reject only future hints.
            if any(row[1] >= encounter.time
                   for row in meta.get('previous_self_positions', [])):
                boundaries=[row[1] for row in meta.get('previous_self_positions', [])]
                raise ArenaBrowserRequestError(
                    "Saved previous self-position boundary is inconsistent "
                    f"(encounter_time={encounter.time}, saved_boundaries={boundaries!r}).")
        except ArenaBrowserRequestError:
            raise
        except (TypeError,ValueError,RuntimeError,KeyError,IndexError) as exc:
            raise ArenaBrowserRequestError(f"Saved Arena file was refused: {exc}") from exc

        with self._lock:
            old=(self._active,self._authored_scenario_id,self._encounter_name,self._player_name,self._rng_cursor,
                 self._movement_plan,self._movement_sequence,self._display_names,
                 self._display_name_history,
                 self._view_handles,self._selected_entity_handle,self._movement_outcome,
                self._opponent_strategy,self._encounter_mode,self._arena_strategies,self._opponent_attack_refusal,
                 self._player_action_id,self._player_action_outcome,self._pickup_action_id,
                 self._pickup_action_outcome,self._ready_weapon_action_id,
                 self._ready_weapon_action_outcome,self._ready_weapon_end_time,
                 self._attack_dc_events,self._audio_configuration,self._previous_self_positions,
                 self._cheat_mode,self._diagnostic_revision,self._diagnostic_cache,
                 self._last_action_program_payload,self._last_action_program_action_ids,
                 self._last_action_program_choice_id,self._repeat_action_path,
                 self._repeat_action_payload,self._repeat_action_terminal_status,
                 self._repeat_action_witness,self._repeat_action_peers,
                 self._repeat_action_ambiguous,self._repeat_version_key)
            try:
                self._active=candidate;self._authored_scenario_id=meta.get('authored_scenario_id');self._encounter_name=meta['encounter_name']
                self._diagnostic_revision += 1
                self._player_name=meta['player_name'];self._rng_cursor=rng_owner
                self._attack_dc_events=[dict(row) for row in attack_dc_events]
                self._audio_configuration=audio_configuration
                self._opponent_strategy=meta['opponent_strategy']
                self._encounter_mode=meta.get('encounter_mode', 'player_vs_arena')
                self._arena_strategies=list(meta.get('arena_strategies', ['none', meta['opponent_strategy']]))
                self._opponent_attack_refusal="restored"
                self._movement_plan=plan;self._movement_sequence=meta['movement_sequence']
                self._previous_self_positions = {
                    identity: (boundary, CartesianPosition(*(float.fromhex(v) for v in coordinates)))
                    for identity, boundary, coordinates in meta.get('previous_self_positions', [])
                }
                self._display_names=dict(meta['display_names']);self._view_handles={}
                editor_state = meta.get('action_program_editor_state')
                if editor_state is None:
                    self._last_action_program_payload = None
                else:
                    self._last_action_program_payload = copy.deepcopy(
                        editor_state['payload'])
                repeat_state = meta.get('repeat_candidate_state')
                self._last_action_program_action_ids = ()
                self._last_action_program_choice_id = None
                self._repeat_action_path = None
                self._repeat_action_payload = None
                self._repeat_action_terminal_status = None
                self._repeat_action_witness = None
                self._repeat_action_peers = ()
                self._repeat_action_ambiguous = False
                self._repeat_version_key = secrets.token_bytes(32)
                binding_map = {}
                if editor_state is not None:
                    binding_map.update((row[0], row[1])
                        for row in editor_state['handle_bindings'])
                if repeat_state is not None:
                    action_id = repeat_state['action_ids'][0]
                    action = universe.get_event_by_id(action_id)
                    if action is None:
                        action = next((member.action
                            for record in encounter._choice_book._choices.values()
                            for member in record.members
                            if member.action.id == action_id), None)
                    saved_choice = encounter._choice_book._choices.get(
                        repeat_state['choice_id'])
                    if (action is None or action.actor_id != meta['player_id']
                            or saved_choice is None
                            or action_id not in saved_choice.view.action_ids):
                        raise ArenaBrowserRequestError(
                            "Saved Repeat Action identity does not belong to this player and Encounter.")
                    repeat_bindings = repeat_state['handle_bindings']
                    if any(universe.get_object_by_id(identity) is None
                           for _handle, identity in repeat_bindings):
                        raise ArenaBrowserRequestError(
                            "Saved Repeat Action refers to an Entity outside this Encounter.")
                    for handle, identity in repeat_bindings:
                        if handle in binding_map and binding_map[handle] != identity:
                            raise ArenaBrowserRequestError(
                                "Saved Action configurations contain conflicting Entity handles.")
                        binding_map[handle] = identity
                    self._last_action_program_action_ids = (action_id,)
                    self._last_action_program_choice_id = repeat_state['choice_id']
                    self._repeat_action_path = repeat_state['path']
                    self._repeat_action_payload = copy.deepcopy(repeat_state['payload'])
                    self._remember_repeat_witness(action)
                    terminal = self._repeat_termination(action_id)
                    if terminal is not None:
                        self._repeat_action_ambiguous = any(
                            member.action.id != action_id
                            and member.action.actor_id == action.actor_id
                            and self._repeat_termination(member.action.id) == terminal
                            for record in encounter._choice_book._choices.values()
                            for member in record.members)
                self._view_handles = {identity: handle
                    for handle, identity in binding_map.items()}
                self._display_name_history={key:[(when,name) for when,name in rows]
                    for key,rows in meta['display_name_history']}
                self._selected_entity_handle=None;self._movement_outcome=None
                self._cheat_mode=False;self._diagnostic_cache=None
                self._player_action_id=None;self._player_action_outcome=None
                self._pickup_action_id=None;self._pickup_action_outcome=None
                self._ready_weapon_action_id=None;self._ready_weapon_action_outcome=None
                self._ready_weapon_end_time=None
                self._observer_history_projection_cache=None
                self._action_history_cache_identity=None
                self._action_history_cache_boundary=None
                self._action_history_cache={}
                from activities import RunAction, PickUpAction, ReadyWeaponAction, ShieldEquipmentAction
                from encounter_inspection import inspect_encounter
                by_id={event_id:event for event_id,event in universe.event_history.items()}
                # A newly accepted Choice is not necessarily in event_history:
                # PickUpAction is held by ChoiceBook until its scheduled
                # boundary. Include those accepted native members so pending
                # Actions survive a server restart with their original timing.
                for accepted in encounter._choice_book._choices.values():
                    for member in accepted.members:
                        action=member.action
                        if type(action) in (RunAction,PickUpAction,ReadyWeaponAction,ShieldEquipmentAction):
                            by_id[action.id]=action
                native_actions=[event for event in by_id.values()
                    if type(event) in (RunAction,PickUpAction,ReadyWeaponAction,ShieldEquipmentAction)
                    and event.actor_id==meta['player_id']]
                completed={}
                if encounter._atomic_interval_history:
                    completed=inspect_encounter(encounter).actions
                for event in sorted(native_actions,key=lambda row:(row.start_time,row.id)):
                    outcome=(completed[event.id].facts.outcome if event.id in completed else None)
                    if type(event) is RunAction:
                        self._player_action_id=event.id;self._player_action_outcome=outcome
                    elif type(event) is PickUpAction:
                        self._pickup_action_id=event.id;self._pickup_action_outcome=outcome
                    elif type(event) in (ReadyWeaponAction, ShieldEquipmentAction):
                        self._ready_weapon_action_id=event.id;self._ready_weapon_action_outcome=outcome
                        self._ready_weapon_end_time=event.end_time
                result=self._view_unlocked()
                selected_id=meta['selected_entity_id']
                if selected_id is not None:
                    self._selected_entity_handle=self._view_handles.get(selected_id)
                    if self._selected_entity_handle is None:
                        raise ArenaBrowserRequestError("Saved selected Entity is not in current observer evidence")
                    result=self._view_unlocked()
                return result
            except BaseException:
                (self._active,self._authored_scenario_id,self._encounter_name,self._player_name,self._rng_cursor,
                 self._movement_plan,self._movement_sequence,self._display_names,
                 self._display_name_history,
                 self._view_handles,self._selected_entity_handle,self._movement_outcome,
                 self._opponent_strategy,self._encounter_mode,self._arena_strategies,self._opponent_attack_refusal,
                 self._player_action_id,self._player_action_outcome,self._pickup_action_id,
                 self._pickup_action_outcome,self._ready_weapon_action_id,
                 self._ready_weapon_action_outcome,self._ready_weapon_end_time,
                 self._attack_dc_events,self._audio_configuration,self._previous_self_positions,
                 self._cheat_mode,self._diagnostic_revision,self._diagnostic_cache,
                 self._last_action_program_payload,self._last_action_program_action_ids,
                 self._last_action_program_choice_id,self._repeat_action_path,
                 self._repeat_action_payload,self._repeat_action_terminal_status,
                 self._repeat_action_witness,self._repeat_action_peers,
                 self._repeat_action_ambiguous,self._repeat_version_key)=old
                raise

    def _action_program_views(self, candidate, player, ledger):
        """Project live declared program members without exposing native IDs."""
        result = []
        now = candidate.encounter.time
        visible_actor_ids = {player.id}
        if self._authored_scenario_id == "physical-rope-tug-demo":
            visible_actor_ids.update(row.native.being.id for row in candidate.participants)
        for record in candidate.encounter._choice_book._choices.values():
            if (record.view.state not in ("accepted", "executing")
                    or not any(member.action.actor_id in visible_actor_ids for member in record.members)):
                continue
            components = []
            for index, (member, packet) in enumerate(zip(record.members, record.prepared), 1):
                action = member.action
                if action.actor_id not in visible_actor_ids:
                    continue
                actor = candidate.encounter.get_being(action.actor_id)
                actor_ledger = (None if actor is None else
                    object.__getattribute__(actor, "__dict__").get("_arena_perception_ledger"))
                target_evidence = (None if action.target_id is None else next(
                    (row for row in (actor_ledger.current if actor_ledger is not None else ())
                     if row.entity_id == action.target_id), None))
                instrument_id = getattr(action, "instrument_id", None)
                instrument = (None if instrument_id is None else
                    candidate.universe.get_object_by_id(instrument_id))
                event_type = action.event_type.replace("_", " ")
                motion = (getattr(action, "motion", None)
                    or getattr(action, "object_motion", None)
                    or getattr(action, "disarm_motion", None)
                    or getattr(action, "coup_motion", None))
                if event_type in ("swing", "thrust") and action.target_id is not None:
                    target_kind = ("being" if action.target_id in candidate.encounter.being_list
                        else "object")
                    prefix = "two-handed-" if getattr(action, "two_handed", False) else ""
                    canonical_action_id = ("shield-bash" if getattr(action, "shield_bash", False)
                        else f"{prefix}{event_type}-at-{target_kind}")
                elif event_type == "strike object" and motion in ("swing", "thrust"):
                    canonical_action_id = ("two-handed-" if getattr(action, "two_handed", False) else "") + f"{motion}-at-object"
                elif event_type == "pin" and getattr(action, "grapple_position", None) in (
                        "pin_top", "pin_bottom"):
                    canonical_action_id = ("pin-from-above" if action.grapple_position == "pin_top"
                                           else "pin-from-below")
                else:
                    canonical_action_id = event_type.replace(" ", "-")
                components.append({
                    "commitment_id": action.id,
                    "canonical_action_id": canonical_action_id,
                    "order": index,
                    "name": ("Pin from above" if event_type == "pin"
                             and getattr(action, "grapple_position", None) == "pin_top"
                             else "Pin from below" if event_type == "pin"
                             and getattr(action, "grapple_position", None) == "pin_bottom"
                             else action.event_type.replace("_", " ").title()),
                    "status": ("paused" if candidate.encounter._choice_book.is_paused(action.id)
                        else "executing" if action.id in candidate.encounter.pending_action_list
                        else "accepted"),
                    "start_seconds": packet.start_time,
                    "end_seconds": packet.end_time,
                    "duration_seconds": packet.end_time - packet.start_time,
                    "seconds_remaining": max(0, math.ceil(
                        candidate.encounter._choice_book.effective_end(action) - now)),
                    "priority_penalty": member.priority_penalty,
                    "target_handle": self._view_handles.get(action.target_id),
                    "target_name": (self._display_names.get(action.target_id) or
                        (None if target_evidence is None else target_evidence.name)),
                    "instrument_handle": self._view_handles.get(instrument_id),
                    "instrument_name": (None if instrument is None else
                        self._display_names.get(instrument_id, instrument.name)),
                    "resources": {name: getattr(action.strategy, name, 0)
                        for name in ("attack", "defense", "timing", "extra_damage")},
                })
            result.append({"status": record.view.state,
                           "first_start_seconds": record.view.first_start,
                           "components": components})
        return result

    def _observed_running_actions(self, candidate, observer, actor_id, ledger,
                                  *, excluded_action_ids=()):
        """Actions still executing at t, after at least one observed second.

        A newly accepted declaration at t describes the next interval. It is
        never evidence of activity in the interval already processed.
        """
        encounter = candidate.encounter
        now = encounter.time
        evidence = next((row for row in ledger.current if row.entity_id == actor_id
                         and row.category == "being"), None)
        if actor_id != observer.id and (evidence is None
                or not encounter.is_aware(observer.id, actor_id)):
            return []
        book = encounter._choice_book
        actions = {identity: candidate.universe.get_event_by_id(identity)
                   for identity in encounter.pending_action_list}
        for record in book._choices.values():
            for member in record.members:
                if book._states.get(member.action.id) == "executing":
                    actions[member.action.id] = member.action
        labels = []
        for identity, action in actions.items():
            if (action is None or identity in excluded_action_ids
                    or action.actor_id != actor_id or book.is_paused(identity)
                    or not action.start_time < now < book.effective_end(action)
                    or (actor_id != observer.id and evidence.time < action.start_time + 1)):
                continue
            labels.append(action.event_type.replace("_", " ").title())
        return labels

    def _previous_observed_cell(self, candidate, observer, ledger, entity_id):
        now = candidate.encounter.time
        if now < 1:
            return None
        if entity_id == observer.id:
            record = self._previous_self_positions.get(entity_id)
            position = None if record is None or record[0] != now - 1 else record[1]
        else:
            # The ledger records changes. The last entry at or before the
            # preceding boundary applies until a visibility or position change.
            evidence = next((row for row in reversed(ledger.history)
                if row.entity_id == entity_id and row.visibility_boundary <= now - 1), None)
            position = (None if evidence is None or not evidence.currently_observable
                        else evidence.position)
        address = (None if position is None else
                   candidate.arena_map.layout.cell_at_position(position))
        return None if address is None else {"column": address.column, "row": address.row}

    @staticmethod
    def _visible_being_family(being):
        """Project only a bounded broad physical kind for unobstructed Arena sight."""
        race = getattr(getattr(being, 'current', None), 'race', None)
        if type(race) is not str:
            return 'Being'
        folded = race.casefold().strip()
        families = {
            'human': ('human',), 'elf': ('elf',), 'dwarf': ('dwarf',),
            'orc': ('orc',), 'halfling': ('halfling', 'hobbit'),
            'gnome': ('gnome',), 'goblin': ('goblin',), 'troll': ('troll',),
            'ogre': ('ogre',), 'giant': ('giant',),
        }
        return next((label.title() for label, tokens in families.items()
                     if any(folded == token or folded.startswith(token + ' ')
                            for token in tokens)), 'Being')

    @staticmethod
    def _visible_equipment_type(candidate, observer, native_object, type_key):
        """Map visible gear to observer-supported broad or skill-backed recognition."""
        from armor import ArmorInstance
        from weapon import WeaponInstance, native_repeating_crossbow_magazine
        from being import BeingInstance
        if type(native_object) is ArmorInstance:
            return type_key
        if type(native_object) is not WeaponInstance:
            folded = str(type_key).casefold()
            if any(token in folded for token in ('arrow', 'bolt', 'pellet')):
                return 'Ammunition'
            return type_key
        dictionary = candidate.universe.library.weapon_dictionary
        shields = set(dictionary.get_objects_in_category('Shields'))
        if type_key in shields:
            return weapon_group_display_label('Shields')
        categories = dictionary.object_categories
        groups = [name for name, weapons in categories.items() if type_key in weapons]
        if not groups:
            return 'Weapon'
        skills = {}
        if type(observer) is BeingInstance:
            skills = getattr(getattr(observer.current, 'skills', None),
                              'weapon_skills', {})
        for group in groups:
            members = categories.get(group, ())
            if (type(skills) is dict and
                    (skills.get(group, 0) > 0 or any(skills.get(member, 0) > 0
                                                     for member in members))):
                return type_key
        return weapon_group_display_label(groups[0])

    def _estimate_visible_movement_category(self, candidate, being, motion_interval):
        """Report a rate only when current visual speed uniquely matches R61."""
        from being import BeingInstance
        if (type(motion_interval) is not tuple or len(motion_interval) != 5
                or type(being) is not BeingInstance):
            return None
        speed = math.sqrt(sum(float(value) ** 2 for value in motion_interval[2:]))
        if not math.isfinite(speed) or speed <= 1e-9:
            return None
        try:
            from action_evaluation import capture_snapshot
            from movement_intent import (MovementRateConditions,
                MovementIntentRefusal, evaluate_movement_rate)
            snapshot = capture_snapshot(candidate.encounter,
                int(candidate.encounter.last_processed_boundary) + 1,
                _decision_preflight=True)
            terrain = candidate.world_premise.terrain_multiplier
            hampered = candidate.world_premise.hampered_multiplier
            if (type(terrain) not in (int, float)
                    or type(hampered) not in (int, float)):
                return None
            matches = set()
            for rate in ('sprint', 'run', 'jog', 'hustle', 'walk'):
                for concurrent in (False, True):
                    conditions = MovementRateConditions(float(terrain),
                        float(hampered), None, 'forward', concurrent)
                    try:
                        result = evaluate_movement_rate(being, rate,
                            conditions, universe=candidate.universe,
                            pre_action_snapshot=snapshot)
                    except (MovementIntentRefusal, TypeError, ValueError):
                        continue
                    if math.isclose(speed, result.meters_per_second,
                            rel_tol=1e-6, abs_tol=1e-6):
                        matches.add(rate)
            return next(iter(matches)).title() if len(matches) == 1 else None
        except (TypeError, ValueError, RuntimeError, KeyError, AttributeError):
            return None

    def _view_unlocked(self, *, history_cursor=None, calculation_cursor=None,
                       feedback_cursor=None):
        if self._active is None:
            return {
                "state": "empty",
                "encounter_mode": "player_vs_arena",
                "arena_strategies": ["none", "none"],
                "save_available": False,
                "load_available": True,
                "spot_available": False,
                "spot_reason": _SPOT_DISABLED,
                "run_available": False,
                "advance_available": False,
                "movement_available": False,
                "movement_reason": _MOVEMENT_DISABLED,
                "starter_ground_equipment_available": self._ground_loadout_profile is not None,
                "default_equipment_mode": self._default_equipment_mode,
                "playable_scenario_available": True,
            }
        candidate = self._active
        self._refresh_action_history_cache_unlocked(candidate)
        from activities import PickUpAction, RunAction, SpotAction, ReadyWeaponAction, ReadyPreparationAction, DelayAction
        player = candidate.participants[0]
        self._view_handles.setdefault(player.native.being.id,
            secrets.token_urlsafe(18))
        from arena_perception import ArenaPerceptionLedger
        ledger = object.__getattribute__(player.native.being, "__dict__").get("_arena_perception_ledger")
        if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.native.being.id:
            raise ArenaBrowserRequestError("player perception evidence is unavailable")
        # Objective calculation rows are a separate diagnostic channel.  Toggling
        # Cheat must neither regenerate nor duplicate observer-owned history.
        cache_key = (id(candidate.encounter), id(ledger))
        history_cache = self._observer_history_projection_cache
        if (not isinstance(history_cache, dict)
                or history_cache.get("key") != cache_key
                or history_cache.get("evidence_cursor", 0) > len(ledger.history)):
            history_cache = {
                "key": cache_key, "evidence_cursor": 0,
                "prior_evidence_by_id": {}, "evidence_index": {},
                "observable_times_by_entity": {},
                "object_identity_labels": {},
                "observation_history": [],
                "observer_processed_action_ids": set(),
                "calculation_processed_action_ids": set(),
                "feedback_processed_action_ids": set(),
                "calculation_ledger": [], "feedback_events": [],
            }
            self._observer_history_projection_cache = history_cache
        position = player.native.being.get_position()
        address = candidate.arena_map.layout.cell_at_position(position)
        cell = None if address is None else {"column": address.column, "row": address.row}
        action = None
        if self._player_action_id is not None:
            run_event = candidate.universe.get_event_by_id(self._player_action_id)
            if run_event is None:
                run_event = next((member.action
                    for record in candidate.encounter._choice_book._choices.values()
                    for member in record.members
                    if member.action.id == self._player_action_id), None)
            run_end = (None if run_event is None else
                candidate.encounter._choice_book.effective_end(run_event))
            action = {"name": "Run", "status": "completed" if self._player_action_outcome else "executing",
                      "outcome": self._player_action_outcome,
                      "seconds_remaining": (0 if run_end is None else max(0, math.ceil(
                          run_end-candidate.encounter.time))),
                      "end_time": run_end}
        spot_action = None
        discovery_actions = {}
        for sense in ('spot', 'search', 'listen'):
            if sense != 'spot' or self._authored_scenario_id == "arena-spot-demo":
                spot_candidates = _native_spot_actions(candidate, player.native.being.id, sense)
                native_spot = (max(spot_candidates, key=lambda item: (item.start_time, item.end_time, item.id))
                               if spot_candidates else None)
                if native_spot is None:
                    discovery_actions[sense] = {"name": sense.title(),
                                                "status": "available" if candidate.encounter.initiated else "unavailable",
                                                "outcome": None, "duration_seconds": 6,
                                                "seconds_remaining": 0}
                    continue
                accepted_choice = any(native_spot.id in record.view.action_ids
                    and record.view.state in ("accepted", "executing")
                    for record in candidate.encounter._choice_book._choices.values())
                if native_spot.id in candidate.encounter.cancelled_action_list:
                    spot_status, spot_outcome = "cancelled", None
                elif native_spot.id in candidate.encounter.finished_action_list:
                    spot_status = "completed"
                    spot_outcome = (None if native_spot.resolution is None
                                    else native_spot.resolution.outcome)
                else:
                    spot_status, spot_outcome = ("executing" if accepted_choice
                                                  or native_spot.id in candidate.encounter.pending_action_list
                                                  else "accepted"), None
                discovery_actions[sense] = {"name": sense.title(), "status": spot_status,
                    "outcome": spot_outcome, "duration_seconds": 6,
                    "seconds_remaining": max(0, math.ceil(native_spot.end_time-candidate.encounter.time))}
        spot_action = discovery_actions.get('spot')
        pickup_action = None
        if self._pickup_action_id is not None:
            native_pickup = candidate.universe.get_event_by_id(self._pickup_action_id)
            pickup_action = {"name": "Pick up", "status": "completed" if self._pickup_action_outcome else "executing",
                             "outcome": self._pickup_action_outcome,
                             "duration_seconds": (native_pickup.duration_seconds
                                 if native_pickup is not None else None),
                             "seconds_remaining": (0 if native_pickup is None else max(0,
                                 math.ceil(native_pickup.end_time-candidate.encounter.time)))}
        ready_weapon_action = None
        if self._ready_weapon_action_id is not None:
            native_event = candidate.universe.get_event_by_id(self._ready_weapon_action_id)
            is_shield_equipment = type(native_event) is ShieldEquipmentAction
            duration = (native_event.end_time-native_event.start_time if is_shield_equipment
                        else ReadyWeaponAction.DRAW_DURATION_SECONDS)
            remaining = (None if self._ready_weapon_end_time is None else
                         max(0, int(self._ready_weapon_end_time - candidate.encounter.time)))
            equipment_names = {"don": "Don Shield", "remove": "Remove Shield",
                               "plant": "Plant Tower Shield", "orient": "Orient Tower Shield"}
            ready_weapon_action = {"name": (equipment_names[native_event.operation]
                if is_shield_equipment else "Draw"),
                "status": "completed" if self._ready_weapon_action_outcome is not None else "executing",
                "outcome": self._ready_weapon_action_outcome,
                "duration_seconds": duration, "seconds_remaining": remaining}
        ready_preparation_action = None
        ready_action = self._player_base_action(candidate, player.native.being, "ready object")
        if ready_action is not None:
            active_choice = any(ready_action.id in row.view.action_ids
                and row.view.state in ("accepted", "executing")
                for row in candidate.encounter._choice_book._choices.values())
            if ready_action.id in candidate.encounter.pending_action_list or active_choice:
                ready_preparation_action = {"name": "Ready",
                    "status": "executing", "outcome": None,
                    "motion": ready_action.ready_motion,
                    "duration_seconds": ready_action.readying_seconds,
                    "seconds_remaining": max(0, math.ceil(ready_action.end_time-candidate.encounter.time))}
            elif ready_action.id in candidate.encounter.cancelled_action_list:
                ready_preparation_action = {"name": "Ready", "status": "cancelled",
                    "outcome": None, "motion": ready_action.ready_motion,
                    "duration_seconds": ready_action.readying_seconds, "seconds_remaining": 0}
            else:
                record = candidate.encounter.inspect_committed(int(ready_action.end_time)).action(ready_action.id)
                ready_preparation_action = {"name": "Ready", "status": "completed",
                    "outcome": record.facts.outcome, "motion": ready_action.ready_motion,
                    "duration_seconds": ready_action.readying_seconds, "seconds_remaining": 0}
        delay_action = self._named_base_action_view(candidate, player.native.being,
                                                    "delay", "Delay")
        book=candidate.encounter._choice_book
        pending_owned=[candidate.universe.get_event_by_id(aid)
            for aid in candidate.encounter.pending_action_list
            if candidate.universe.get_event_by_id(aid) is not None
            and candidate.universe.get_event_by_id(aid).actor_id==player.native.being.id]
        paused_action=next((action for action in pending_owned if book.is_paused(action.id)),None)
        pause_candidates=[action for action in pending_owned if not book.is_paused(action.id)
            and action.start_time<candidate.encounter.time
            and action.event_type not in ('swing','thrust','charge','spell','cast','spellcasting')
            and book._states.get(action.id)=='executing']
        pause_resume={"paused_action":(None if paused_action is None else {
                "name":paused_action.event_type.replace('_',' ').title(),
                "seconds_remaining":book._paused[paused_action.id]['remaining']}),
            "pause_available":bool(pause_candidates),"resume_available":paused_action is not None}
        melee_action = self._melee_action_view(candidate, player.native.being)
        melee_pending = (melee_action is not None and melee_action["status"] == "executing")
        touch_action = self._touch_action_view(candidate, player.native.being)
        touch_pending = touch_action is not None and touch_action["status"] == "executing"
        grappling_action = self._grappling_action_view(candidate, player.native.being)
        grappling_pending = grappling_action is not None and grappling_action["status"] == "executing"
        from physical_contact import active_contact_state
        active_grips, active_controls = active_contact_state(candidate.encounter)
        contact_check_boundaries = tuple(row[5] for row in (*active_grips, *active_controls))
        contact_wait_available = any(boundary >= candidate.encounter.time + 1
                                     for boundary in contact_check_boundaries)
        contact_status = []
        now = candidate.encounter.time
        for row in active_grips:
            _, holder_id, held_id, hand, _, next_check = row
            check_text=f"; next maintenance check in {max(0,next_check-now)} s"
            if holder_id == player.native.being.id:
                other = candidate.encounter.get_being(held_id)
                contact_status.append(f"You hold {self._display_names.get(held_id, other.name)} with {hand}{check_text}")
            elif held_id == player.native.being.id:
                other = candidate.encounter.get_being(holder_id)
                contact_status.append(f"{self._display_names.get(holder_id, other.name)} holds you{check_text}")
        for row in active_controls:
            _, controller_id, controlled_id, _, _, next_check, *position_detail = row
            position_label = position_detail[0] if position_detail else "standing"
            check_text=f"; next Grapple check in {max(0,next_check-now)} s"
            if controller_id == player.native.being.id:
                other = candidate.encounter.get_being(controlled_id)
                contact_status.append(f"You have Grapple control of {self._display_names.get(controlled_id, other.name)} ({position_label}){check_text}")
            elif controlled_id == player.native.being.id:
                other = candidate.encounter.get_being(controller_id)
                contact_status.append(f"{self._display_names.get(controller_id, other.name)} has Grapple control of you ({position_label}){check_text}")
        from physical_contact import active_object_grip_state
        for row in active_object_grip_state(candidate.encounter):
            object_id,_,actor_id,holder_id,actor_hand,holder_hand,_=row
            if actor_id!=player.native.being.id:continue
            obj=candidate.universe.get_object_by_id(object_id)
            holder=candidate.encounter.get_being(holder_id)
            evidence=next((item for item in ledger.current if item.entity_id==object_id),None)
            if obj is None or holder is None or evidence is None or evidence.present_state!='carried':
                continue
            object_name=self._display_names.get(object_id,evidence.name)
            holder_name=self._display_names.get(holder_id,holder.name)
            contact_status.append(f"You grip {object_name} with {actor_hand}; {holder_name} holds it in {holder_hand}")
        from physical_contact import shared_object_holders
        for object_id, obj in candidate.universe.object_registry.object_instances.items():
            holders=shared_object_holders(candidate.encounter,object_id)
            own_hand=next((hand for being_id,hand in holders
                           if being_id==player.native.being.id),None)
            if own_hand is None:
                continue
            evidence=next((item for item in ledger.current if item.entity_id==object_id),None)
            if evidence is not None and evidence.present_state=='carried':
                object_name=self._display_names.get(object_id,evidence.name)
                contact_status.append(f"You jointly hold {object_name} in {own_hand}")
        feint_action = self._feint_action_view(candidate, player.native.being)
        feint_pending = feint_action is not None and feint_action["status"] == "executing"
        coup_de_grace_action = self._named_base_action_view(candidate, player.native.being, "coup de grace", "Coup de grace")
        coup_de_grace_pending = coup_de_grace_action is not None and coup_de_grace_action["status"] == "executing"
        object_strike_action = self._named_base_action_view(candidate, player.native.being, "strike object", "Strike an object")
        object_strike_pending = object_strike_action is not None and object_strike_action["status"] == "executing"
        disarm_action = self._named_base_action_view(candidate, player.native.being, "disarm", "Disarm")
        disarm_pending = disarm_action is not None and disarm_action["status"] == "executing"
        opponent = candidate.participants[1].native.being
        opponent_melee_action = self._opponent_melee_action_view(
            candidate, opponent, player.native.being)
        opponent_melee_pending = self._opponent_melee_pending(candidate, opponent)
        defense_action = self._defense_action_view(candidate, player.native.being)
        opponent_defense_action = self._opponent_defense_action_view(
            candidate, opponent, player.native.being)
        opponent_decision = self._opponent_decision(candidate)
        opponent_facing_pending = any(
            (pending_facing_action := candidate.universe.get_event_by_id(action_id)) is not None
            and pending_facing_action.actor_id == opponent.id
            and pending_facing_action.event_type == "change facing"
            for action_id in candidate.encounter.pending_action_list) or any(
            record.view.state in ("accepted", "executing")
            and any(member.action.actor_id == opponent.id
                    and member.action.event_type == "change facing"
                    for member in record.members)
            for record in candidate.encounter._choice_book._choices.values())
        opponent_can_act = (opponent_decision["kind"] in ("attack", "move", "defend", "prepare", "face")
            or opponent_facing_pending
            or (self._authored_scenario_id == "physical-projectile-deflect-demo"
                and opponent_decision["reason"] == "opponent_action_already_pending"))
        self._opponent_attack_refusal = opponent_decision["reason"]
        movement_plan = None
        movement_available = player.native.being.posture in ("standing", "crouching", "lying")
        movement_available = movement_available and player.native.being.hex_facing is not None
        if self._movement_plan is not None:
            target_evidence = (None if self._movement_plan.target_id is None else next(
                (row for row in ledger.current
                 if row.entity_id == self._movement_plan.target_id
                 and row.currently_observable), None))
            target_handle = None
            if target_evidence is not None:
                target_handle = self._view_handles.setdefault(
                    target_evidence.entity_id, secrets.token_urlsafe(18))
            target = (target_evidence.position if target_evidence is not None
                      and target_evidence.position is not None
                      else self._movement_plan.destination)
            target_cell = (candidate.arena_map.layout.cell_at_position(target)
                           if target_evidence is not None and target_evidence.position is not None
                           else self._movement_plan.address)
            remaining = math.dist(position.as_tuple(), target.as_tuple())
            movement_plan = {
                "destination_cell": {"column": target_cell.column,
                                     "row": target_cell.row},
                "destination_position_meters": {"x": target.x, "y": target.y, "z": target.z},
                "rate": self._movement_plan.rate,
                "facing_policy": self._movement_plan.facing_policy,
                "remaining_distance_meters": remaining,
                "target_handle": target_handle,
                "tracking_lost": self._movement_plan.tracking_lost,
                "target_name": (None if target_evidence is None else
                    self._display_names.get(target_evidence.entity_id, target_evidence.name)),
                "destination_kind": "target" if self._movement_plan.target_id is not None else "location",
            }
        supported_actions = {
            action_type: _has_native_transactional_action_contract(action_type)
            for action_type in (Action, RunAction, SpotAction, PickUpAction, ReadyWeaponAction,
                                ShieldEquipmentAction,
                                ReadyPreparationAction, DelayAction, ThrowAction, ShootAction,
                                MeleeStrike, MeleeDefense)
        }
        perceived = []
        evidence_by_id = {row.entity_id: row for row in ledger.current}
        for evidence in ledger.current:
            self._view_handles.setdefault(evidence.entity_id, secrets.token_urlsafe(18))
        for evidence in ledger.current:
            handle = self._view_handles.get(evidence.entity_id)
            if handle is None:
                handle = secrets.token_urlsafe(18)
                self._view_handles[evidence.entity_id] = handle
            p = evidence.position
            address = None if p is None else candidate.arena_map.layout.cell_at_position(p)
            owner_evidence = (None if evidence.owner_id is None else
                              evidence_by_id.get(evidence.owner_id))
            owner_address = (None if owner_evidence is None or owner_evidence.position is None
                             or not owner_evidence.currently_observable else
                             candidate.arena_map.layout.cell_at_position(owner_evidence.position))
            icon_family = 'being' if evidence.category == 'being' else 'misc'
            native_object = candidate.universe.get_object_by_id(evidence.entity_id)
            visible_type = evidence.type_key
            visible_name = self._display_names.get(evidence.entity_id, evidence.name)
            if evidence.category == 'being':
                visible_type = self._visible_being_family(native_object)
            elif owner_evidence is None or owner_evidence.entity_id != player.native.being.id:
                visible_type = self._visible_equipment_type(candidate, player.native.being,
                    native_object, evidence.type_key)
                if evidence.entity_id not in self._display_names:
                    visible_name = visible_type
            if evidence.category == 'object':
                from armor import ArmorInstance
                from weapon import WeaponInstance
                if type(native_object) is ArmorInstance:
                    icon_family = 'armor'
                elif type(native_object) is WeaponInstance:
                    shield_types = set(candidate.universe.library.weapon_dictionary
                                       .get_objects_in_category('Shields'))
                    from archery_catalog import PROFILES
                    ammunition_types = {name for profile in PROFILES.values()
                                        for name in profile.ammunition}
                    icon_family = ('shield' if evidence.type_key in shield_types else
                        'ammunition' if evidence.type_key in ammunition_types
                        or any(token in evidence.type_key.casefold()
                               for token in ('arrow', 'bolt', 'dart')) else 'weapon')
                elif any(child.parent_container_id == evidence.entity_id
                         for child in candidate.universe.object_registry.object_instances.values()):
                    icon_family = 'container'
                elif any(token in evidence.type_key.casefold()
                         for token in ('ration', 'food', 'bread', 'meat')):
                    icon_family = 'food'
                elif any(token in evidence.type_key.casefold()
                         for token in ('ore', 'wood', 'material', 'stone')):
                    icon_family = 'material'
            pickup_available, pickup_unavailable_reason = self._pickup_status_unlocked(
                candidate, player.native.being, evidence.entity_id, evidence)
            projectile_evidence = None
            if evidence.category == 'object':
                observed = candidate.universe.get_object_by_id(evidence.entity_id)
                from throwing import ProjectileFlight
                flight = (None if observed is None else object.__getattribute__(
                    observed, '__dict__').get('_projectile_flight'))
                if type(flight) is ProjectileFlight:
                    observed_outcome = None
                    if evidence.currently_observable:
                        if (flight.status == "landed"
                                and flight.impact_time <= evidence.time):
                            observed_outcome = flight.impact_outcome
                        else:
                            observed_receipts = []
                            for receipt in flight.collision_receipts:
                                if type(receipt) is not tuple or len(receipt) < 5:
                                    continue
                                event_time = (receipt[4] if receipt[0] == "deflect"
                                              else receipt[3])
                                if (type(event_time) in (int, float)
                                        and event_time <= evidence.time):
                                    observed_receipts.append(receipt)
                            if observed_receipts:
                                observed_outcome = observed_receipts[-1][1]
                    projectile_evidence = {
                        "status": evidence.present_state,
                        "outcome": observed_outcome,
                    }
            perceived.append({
                "handle": handle, "category": evidence.category,
                "name": visible_name,
                "type": visible_type,
                "can_rename_object": (evidence.category == "object"
                    and evidence.currently_observable and native_object is not None),
                "designation_state": ("designated" if evidence.entity_id in self._display_names
                    else "named" if native_object is not None
                    and getattr(native_object, "name", None) else "unnamed")
                    if evidence.category == "object" else "known_name",
                "present_state": evidence.present_state,
                "equipment_status": evidence.equipment_status,
                "icon_family": icon_family,
                "owner_handle": (None if owner_evidence is None or not owner_evidence.currently_observable
                                 else self._view_handles.get(owner_evidence.entity_id)),
                "owner_cell": (None if owner_address is None else
                    {"column": owner_address.column, "row": owner_address.row}),
                "custody_label": (None if owner_evidence is None or not owner_evidence.currently_observable
                    else f"{evidence.equipment_status or 'carried'} by {self._display_names.get(owner_evidence.entity_id, owner_evidence.name)}"),
                "position_meters": None if p is None else {"x": p.x, "y": p.y, "z": p.z},
                "observed_motion_interval": (None if evidence.motion_interval is None
                    else list(evidence.motion_interval)),
                "currently_observable": evidence.currently_observable,
                "visibility_boundary": evidence.visibility_boundary,
                "hex_facing": evidence.hex_facing if evidence.category == "being" else None,
                "posture": evidence.posture if evidence.category == "being" else None,
                "injury_category": evidence.injury_category if evidence.category == "being" else None,
                "observed_state": (("Dead" if native_object.is_dead() else
                    "Unconscious due to injury" if native_object.get_hit_points() <= 0 else None)
                    if evidence.category == "being" and evidence.currently_observable
                    and type(native_object).__name__ == "BeingInstance" else None),
                "evidence_time_seconds": evidence.time,
                "cell": None if address is None else {"column": address.column, "row": address.row},
                "previous_cell": (self._previous_observed_cell(candidate, player.native.being,
                    ledger, evidence.entity_id) if evidence.category == "being" else None),
                "pickup_available": pickup_available,
                "pickup_unavailable_reason": pickup_unavailable_reason,
                "projectile": projectile_evidence,
            })
        # Keep observer history inspectable separately from the current
        # projection. The records come only from this Being's native ledger;
        # native Entity IDs are replaced with the session's opaque handles.
        observation_history = history_cache["observation_history"]
        calculation_ledger = history_cache["calculation_ledger"]
        diagnostics_authorized = self._objective_diagnostics_authorized_unlocked()
        if not diagnostics_authorized and calculation_ledger:
            calculation_ledger.clear()
        feedback_events = history_cache["feedback_events"]
        prior_evidence_by_id = history_cache["prior_evidence_by_id"]
        evidence_index = history_cache["evidence_index"]
        # The observer always knows their own identity, even when the current
        # perception ledger contains only external Being observations.
        currently_known_being_ids = {player.native.being.id} | {
            row.entity_id for row in ledger.current
            if row.category == "being" and row.currently_observable}
        for evidence in ledger.history[history_cache["evidence_cursor"]:]:
            indexed = evidence_index.setdefault(evidence.entity_id, ([], []))
            indexed[0].append(evidence.visibility_boundary)
            indexed[1].append(evidence)
            if evidence.currently_observable:
                history_cache["observable_times_by_entity"].setdefault(
                    evidence.entity_id, []).append(evidence.time)
            prior_evidence = prior_evidence_by_id.get(evidence.entity_id)
            changes = []
            if prior_evidence is None:
                changes.append("first_observed")
            else:
                if evidence.present_state != prior_evidence.present_state:
                    changes.append("presence")
                if evidence.position != prior_evidence.position:
                    changes.append("position")
                if (evidence.owner_id, evidence.equipment_status) != (
                        prior_evidence.owner_id, prior_evidence.equipment_status):
                    changes.append("custody")
                if evidence.motion_interval != prior_evidence.motion_interval:
                    changes.append("movement")
                if evidence.hex_facing != prior_evidence.hex_facing:
                    changes.append("facing")
                if evidence.posture != prior_evidence.posture:
                    changes.append("posture")
                if evidence.injury_category != prior_evidence.injury_category:
                    changes.append("condition")
                if evidence.currently_observable != prior_evidence.currently_observable:
                    changes.append("visibility")
                if (evidence.name, evidence.type_key) != (
                        prior_evidence.name, prior_evidence.type_key):
                    changes.append("identification")
                if not changes:
                    # A restored older ledger can contain redundant snapshots.
                    # Keep the immutable evidence intact and suppress only its
                    # no-change presentation row.
                    prior_evidence_by_id[evidence.entity_id] = evidence
                    continue
            handle = self._view_handles.get(evidence.entity_id)
            if handle is None:
                handle = secrets.token_urlsafe(18)
                self._view_handles[evidence.entity_id] = handle
            p = evidence.position
            identity_label = None
            possessor_name = None
            if evidence.category == "object":
                identity_label = history_cache["object_identity_labels"].get(
                    evidence.entity_id)
                if identity_label is None:
                    identity_label = f"Object {len(history_cache['object_identity_labels']) + 1}"
                    history_cache["object_identity_labels"][evidence.entity_id] = identity_label
                if (evidence.owner_id is not None
                        and evidence.owner_id in currently_known_being_ids):
                    possessor = candidate.universe.get_object_by_id(evidence.owner_id)
                    if possessor is not None and type(possessor).__name__ == "BeingInstance":
                        possessor_name = self._display_name_at(evidence.owner_id,
                            evidence.time, getattr(possessor, "name", "Being"))
            observation_history.append({
                "handle": handle,
                "category": evidence.category,
                "identity_label": identity_label,
                "equipment_status": evidence.equipment_status,
                "possessor_name": possessor_name,
                "name": self._display_name_at(evidence.entity_id,
                    evidence.time, evidence.name),
                "type": (self._visible_being_family(candidate.universe.get_object_by_id(
                    evidence.entity_id)) if evidence.category == 'being' else
                    self._visible_equipment_type(candidate, player.native.being,
                        candidate.universe.get_object_by_id(evidence.entity_id), evidence.type_key)),
                "present_state": evidence.present_state,
                "position_meters": None if p is None else
                    {"x": p.x, "y": p.y, "z": p.z},
                "observed_motion_interval": (None if evidence.motion_interval is None
                    else list(evidence.motion_interval)),
                "currently_observable": evidence.currently_observable,
                "visibility_boundary": evidence.visibility_boundary,
                "hex_facing": evidence.hex_facing if evidence.category == "being" else None,
                "posture": evidence.posture if evidence.category == "being" else None,
                "injury_category": evidence.injury_category if evidence.category == "being" else None,
                "evidence_time_seconds": evidence.time,
                "boundary": evidence.boundary,
                "time_seconds": evidence.time,
                "changes": changes,
            })
            prior_evidence_by_id[evidence.entity_id] = evidence
        history_cache["evidence_cursor"] = len(ledger.history)
        # Derive the readable Action record from the shared native receipt
        # cache. The same receipts already feed committed-action projection;
        # do not re-inspect the full Encounter independently for each view.
        if getattr(candidate.encounter, "_atomic_interval_history", ()):
            native_actions = self._action_history_cache
            from bisect import bisect_right
            observer_id = player.native.being.id
            def evidence_at(identity, boundary):
                # The observer's own Being is intentionally omitted from the
                # perception ledger. It is nevertheless directly observable
                # to itself and can be the target of a committed opponent
                # Action. Supply only this stable, self-owned identity here;
                # never project its objective hit points or hidden equipment.
                if identity == observer_id:
                    return {"entity_id": identity,
                        "name": self._display_names.get(observer_id,
                            player.native.being.name or "You"),
                        "category": "being", "present_state": "present",
                        "currently_observable": True,
                        "injury_category": None}
                entry = evidence_index.get(identity)
                if entry is None:
                    return None
                index = bisect_right(entry[0], boundary) - 1
                return None if index < 0 else entry[1][index]
            for action_id, receipt in native_actions.items():
                observer_done = action_id in history_cache["observer_processed_action_ids"]
                diagnostics_done = action_id in history_cache["calculation_processed_action_ids"]
                feedback_done = action_id in history_cache["feedback_processed_action_ids"]
                if observer_done and (not diagnostics_authorized or diagnostics_done) and feedback_done:
                    continue
                committed_action = candidate.universe.get_event_by_id(action_id)
                if committed_action is None or committed_action.end_time > candidate.encounter.time:
                    continue
                actor_evidence = evidence_at(committed_action.actor_id, receipt.resolved_boundary)
                target_ids = tuple(receipt.facts.target_ids)
                target_id = committed_action.target_id or (target_ids[0] if target_ids else None)
                target_evidence = None if target_id is None else evidence_at(
                    target_id, receipt.resolved_boundary)
                def evidence_value(row, field):
                    return row.get(field) if isinstance(row, dict) else getattr(row, field, None)
                def evidence_name(row, identity, boundary):
                    if identity == observer_id:
                        return self._display_names.get(observer_id,
                            player.native.being.name or "You")
                    name = evidence_value(row, "name")
                    return self._display_name_at(identity, boundary, name)
                actor_is_observer = committed_action.actor_id == observer_id
                visible_action = ((actor_is_observer or (actor_evidence is not None
                        and evidence_value(actor_evidence, "currently_observable")))
                    and (target_id is None or (target_evidence is not None
                        and evidence_value(target_evidence, "currently_observable"))))
                instrument_evidence = (None if committed_action.instrument_id is None else
                    evidence_at(committed_action.instrument_id, receipt.resolved_boundary))
                instrument_object = (None if not diagnostics_authorized
                    or committed_action.instrument_id is None else
                    candidate.universe.get_object_by_id(committed_action.instrument_id))
                objective_instrument_name = getattr(instrument_object, "name", None)
                instrument_name = (None if instrument_evidence is None or not evidence_value(
                    instrument_evidence, "currently_observable") else evidence_name(
                        instrument_evidence, committed_action.instrument_id,
                        receipt.resolved_boundary))
                if actor_is_observer:
                    actor_name = self._display_names.get(observer_id,
                        player.native.being.name or "You")
                elif actor_evidence is None or not evidence_value(actor_evidence, "currently_observable"):
                    actor_name = "Unknown Being"
                else:
                    actor_name = evidence_name(actor_evidence, committed_action.actor_id,
                        receipt.resolved_boundary)
                diagnostic_actor_name = actor_name
                if (diagnostics_authorized and not actor_is_observer
                        and (actor_evidence is None or not evidence_value(
                            actor_evidence, "currently_observable"))):
                    objective_actor = candidate.universe.get_object_by_id(
                        committed_action.actor_id)
                    diagnostic_actor_name = getattr(objective_actor, "name", "Unknown Being")
                if target_id is None:
                    target_name = None
                elif target_evidence is None or not evidence_value(target_evidence, "currently_observable"):
                    target_name = "Unknown target"
                else:
                    target_name = evidence_name(target_evidence, target_id,
                        receipt.resolved_boundary)
                diagnostic_target_name = target_name
                if (diagnostics_authorized and target_id is not None
                        and (target_evidence is None or not evidence_value(
                            target_evidence, "currently_observable"))):
                    objective_target = candidate.universe.get_object_by_id(target_id)
                    diagnostic_target_name = getattr(objective_target, "name", "Unknown target")
                damage_rows = []
                feedback_targets = []
                for damaged_id, components in receipt.damage_by_target.items():
                    damaged_evidence = evidence_at(damaged_id, receipt.resolved_boundary)
                    if (not visible_action or damaged_evidence is None
                            or not evidence_value(damaged_evidence, "currently_observable")):
                        continue
                    damaged_name = evidence_name(damaged_evidence, damaged_id,
                        receipt.resolved_boundary)
                    damaged_category = evidence_value(damaged_evidence, "category")
                    damage_rows.append({"target": damaged_name, "category": damaged_category,
                        "components": dict(components)})
                    amount = sum(value for value in components.values()
                                 if type(value) in (int, float) and value > 0)
                    if amount > 0:
                        feedback_target = {"handle": self._view_handles.get(damaged_id),
                            "name": damaged_name,
                            "category": damaged_category}
                        if damaged_category == "being":
                            current_row = evidence_at(damaged_id,
                                receipt.resolved_boundary)
                            prior_row = evidence_at(damaged_id,
                                receipt.resolved_boundary - 1)
                            before, after = evidence_value(prior_row,
                                "injury_category"), evidence_value(current_row,
                                "injury_category")
                            injury_rank = {"essentially unaffected": 0,
                                "slightly wounded": 1, "wounded": 2,
                                "heavily wounded": 3}
                            if (before in injury_rank and after in injury_rank
                                    and injury_rank[after] > injury_rank[before]):
                                feedback_target["injury_worsened"] = True
                        feedback_targets.append(feedback_target)
                injury = evidence_value(target_evidence, "injury_category")
                outcome = ("hit" if receipt.facts.outcome in ("normal", "critical", "fatal")
                           else receipt.facts.outcome)
                calculation = None
                if diagnostics_authorized and not diagnostics_done:
                    facts = receipt.facts
                    native_metadata = dict(getattr(facts, "metadata", ()))
                    draw_rows = list(native_metadata.pop("random_draws", ()))
                    unavailable_facts = []
                    calculation = ({
                        "status": "available",
                        "draws": [{"purpose": purpose, "sides": sides, "value": value}
                                  for purpose, sides, value in draw_rows],
                        "native_facts": [{"name": key, "value": value}
                            for key, value in sorted(native_metadata.items())],
                        "unavailable_facts": unavailable_facts,
                        "strategy": {key: getattr(committed_action.strategy, key, 0)
                            for key in ("attack", "defense", "timing", "extra_damage")},
                        "duration_seconds": (committed_action.end_time
                            - committed_action.start_time),
                    })
                if calculation is not None and committed_action.event_type in ("swing", "thrust"):
                    timing_weapon = candidate.universe.get_object_by_id(
                        committed_action.instrument_id)
                    timing_motion = ("S" if committed_action.event_type == "swing"
                                     else "T")
                    base_timing = (None if timing_weapon is None else
                        timing_weapon.current.attacks[timing_motion]["t"])
                    strategy_timing = committed_action.strategy.timing
                    adjustment = committed_action.strategy.timing_adjustment()
                    if (type(base_timing) in (int, float)
                            and type(strategy_timing) is int
                            and type(adjustment) is int):
                        calculated_duration = max(1, base_timing - adjustment)
                        actual_duration = (committed_action.end_time
                            - committed_action.start_time)
                        calculation["timing"] = {
                            "points": strategy_timing,
                            "seconds_saved": (base_timing - calculated_duration
                                if actual_duration == calculated_duration else None),
                            "base_seconds": base_timing,
                            "actual_seconds": actual_duration,
                        }
                if calculation is not None:
                    calculation["diagnostic_instrument"] = objective_instrument_name
                history_row = {"kind": "action_outcome",
                    "time_seconds": float(receipt.resolved_boundary),
                    "actor": actor_name,
                    "action": committed_action.event_type.replace("_", " ").title(),
                    "target": target_name, "instrument": instrument_name,
                    "outcome": outcome,
                    "damage": damage_rows, "injury_category": injury}
                if calculation is not None:
                    receipt_row = self._diagnostic_action_row_unlocked(
                        candidate, committed_action.id)
                    if receipt_row is None:
                        diagnostic = self._diagnostic_projection_unlocked(candidate)
                        receipt_row = next((row for row in diagnostic["actions"]
                            if row["event_id"] == committed_action.id), None)
                    if receipt_row is not None:
                        calculation["diagnostic_targets"] = receipt_row["targets"]
                        calculation["diagnostic_context"] = receipt_row[
                            "calculation_context"]
                        calculation["declaration_inputs"] = receipt_row[
                            "declaration_inputs"]
                    calculation_row = {
                        "time_seconds": float(receipt.resolved_boundary),
                        "actor": diagnostic_actor_name, "action": committed_action.event_type.replace("_", " ").title(),
                        "target": diagnostic_target_name, "instrument": objective_instrument_name,
                        "outcome": outcome, "calculation": calculation,
                    }
                # Damage and protection effects are already the authoritative
                # immutable result of native resolution. Keep their readable
                # projection in the optional ledger; do not append explanatory
                # details to structural Encounter history or re-run damage.
                receipt_effects = tuple(getattr(item, "effect", item)
                    for item in getattr(receipt, "effects", ()))
                raw_parameters = dict(dict(getattr(receipt.facts,
                    "metadata", ())).get("resolution_parameters", ()))
                from action_evaluation import DamageEffect, ProtectionEffect
                impact_rows = []
                for effect in (receipt_effects if calculation is not None else ()):
                    if type(effect) not in (DamageEffect, ProtectionEffect):
                        continue
                    effect_evidence = evidence_at(effect.target_id,
                        receipt.resolved_boundary)
                    effect_object = candidate.universe.get_object_by_id(effect.target_id)
                    effect_name = (evidence_name(effect_evidence, effect.target_id,
                        receipt.resolved_boundary) if effect_evidence is not None else
                        getattr(effect_object, "name", "Unknown recipient"))
                    if type(effect) is ProtectionEffect:
                        armor_hardness = armor_stopping = None
                        armor_comparison = ()
                        if effect.layer == "armor":
                            armor_hardness = raw_parameters.get(
                                "armor_selected_hardness")
                            armor_stopping = raw_parameters.get(
                                "armor_selected_stopping_power")
                            armor_comparison = raw_parameters.get(
                                "armor_penetration_comparison", ())
                        impact_rows.append({"kind": "protection",
                            "target": effect_name, "layer": effect.layer,
                            "incoming": effect.incoming, "passed": effect.passed,
                            "intercepted": effect.intercepted,
                            "hardness": armor_hardness,
                            "stopping_power": armor_stopping,
                            "penetration_type": raw_parameters.get(
                                "armor_selected_penetration"),
                            "penetration_comparison": armor_comparison,
                            "penetration_selection_reason": raw_parameters.get(
                                "armor_penetration_selection_reason")})
                    elif type(effect) is DamageEffect:
                        impact_rows.append({"kind": "damage",
                            "target": effect_name,
                            "component": effect.component,
                            "amount": effect.amount})
                if impact_rows:
                    calculation["native_effects"] = impact_rows
                if calculation is not None:
                    calculation_ledger.append(calculation_row)
                    history_cache["calculation_processed_action_ids"].add(action_id)
                if visible_action and not observer_done:
                    observation_history.append(history_row)
                history_cache["observer_processed_action_ids"].add(action_id)
                cues = []
                target_role_cue = None
                participant_ids = tuple(row.native.being.id for row in candidate.participants)
                if target_id == participant_ids[0]:
                    target_role_cue = "player_hit"
                elif len(participant_ids) > 1 and target_id == participant_ids[1]:
                    target_role_cue = "arena_hit"
                if visible_action and outcome == "hit" and not feedback_done:
                    if target_role_cue is not None:
                        cues.append(target_role_cue)
                    # The adopted below-zero sound is ordinary audiovisual
                    # feedback, not a Calculation Ledger delivery. Resolve
                    # just this newly committed Action's target threshold and
                    # discard the objective row before building the client view.
                    if (target_role_cue is not None and calculation is None
                            and target_id is not None):
                        if self._observer_below_zero_feedback_unlocked(
                                candidate, action_id, target_id):
                            cues.append("player_below_zero" if target_role_cue == "player_hit"
                                        else "arena_below_zero")
                    target_handle = self._view_handles.get(target_id)
                    if target_handle and not any(row.get("handle") == target_handle
                            for row in feedback_targets):
                        feedback_targets.append({"handle": target_handle,
                            "name": target_name, "category": evidence_value(
                                target_evidence, "category")})
                effects = tuple(getattr(row, "effect", row)
                    for row in getattr(receipt, "effects", ()))
                visible_fall_target = None
                for effect in effects:
                    effect_target_id = getattr(effect, "target_id", None)
                    effect_target = (None if effect_target_id is None else
                        evidence_at(effect_target_id, receipt.resolved_boundary))
                    if (effect_target is None or not evidence_value(
                            effect_target, "currently_observable")):
                        continue
                    effect_name = type(effect).__name__.casefold()
                    explicit_fall = "fall" in effect_name or "collapse" in effect_name
                    explicit_prone = getattr(effect, "position", None) in ("prone", "lying")
                    if explicit_fall or explicit_prone:
                        visible_fall_target = (effect_target_id, effect_target)
                        break
                if visible_fall_target is not None and not feedback_done:
                    fall_id, fall_evidence = visible_fall_target
                    fall_handle = self._view_handles.get(fall_id)
                    if (fall_handle and not any(row.get("handle") == fall_handle
                            for row in feedback_targets)):
                        feedback_targets.append({"handle": fall_handle,
                            "name": evidence_name(fall_evidence, fall_id,
                                receipt.resolved_boundary),
                            "category": evidence_value(fall_evidence, "category")})
                if (cues or feedback_targets) and not feedback_done:
                    event_key = hashlib.sha256(
                        (player.native.being.id + "\0" + action_id).encode("utf-8")
                    ).hexdigest()[:24]
                    feedback_events.append({"event_id": event_key,
                        "time_seconds": float(receipt.resolved_boundary),
                        "action": committed_action.event_type.replace("_", " ").title(),
                        "outcome": outcome, "targets": feedback_targets,
                        "cues": list(dict.fromkeys(cues))})
                history_cache["feedback_processed_action_ids"].add(action_id)
        search_ledger = player.native.being.__dict__.get('_arena_search_object_ledger')
        if search_ledger is not None:
            for observation in search_ledger.observations:
                object_id = observation.object_id
                obj = candidate.universe.get_object_by_id(object_id)
                if obj is None:
                    continue
                handle = self._view_handles.setdefault(object_id, secrets.token_urlsafe(18))
                if any(row.get('handle') == handle for row in perceived):
                    continue
                type_key = getattr(obj.current, 'obj_type', type(obj).__name__)
                p = observation.position
                address = candidate.arena_map.layout.cell_at_position(p)
                perceived.append({
                    'handle': handle, 'category': 'object',
                    'name': obj.name or type_key, 'type': type_key,
                    'designation_state': 'named' if obj.name else 'unnamed',
                    'present_state': 'observed_by_search',
                    'position_meters': {'x': p.x, 'y': p.y, 'z': p.z},
                    'observed_motion_interval': None, 'currently_observable': False,
                    'visibility_boundary': observation.boundary,
                    'boundary': observation.boundary, 'time_seconds': observation.time,
                    'cell': (None if address is None else
                        {'column': address.column, 'row': address.row}),
                    'pickup_available': False,
                    'pickup_unavailable_reason': 'Reobserve or reach this Object before acting on it.'})
        # The player may address directly held inventory through the same
        # opaque session handle contract as perceived entities. This is
        # player-owned inventory evidence, never a handle to another Being's
        # private Object graph.
        visible_inventory_ids = tuple(dict.fromkeys(tuple(player.native.being.possessions)
            + tuple(player.native.being.weapons)
            + tuple(value for value in player.native.being.current.body_parts.values()
                    if value is not None)))
        for object_id in visible_inventory_ids:
            obj = candidate.universe.get_object_by_id(object_id)
            if (obj is not None and obj.parent_container_id in (None, player.native.being.id)
                    and object_id not in self._view_handles):
                self._view_handles[object_id] = secrets.token_urlsafe(18)
        from armor import ArmorInstance
        from weapon import WeaponInstance
        own_known_ids = {key for key, value in self._view_handles.items()
                         if any(row.get("handle") == value for row in perceived)}
        player_cell = candidate.arena_map.layout.cell_at_position(position)
        for object_id in visible_inventory_ids:
            obj = candidate.universe.get_object_by_id(object_id)
            if obj is None or object_id in own_known_ids:
                continue
            hands = [hand for hand, held_id in player.native.being.current.body_parts.items()
                     if held_id == object_id]
            worn = player.native.being.current.armor_id == object_id
            if not hands and not worn:
                continue
            type_key = getattr(obj.current, 'obj_type', type(obj).__name__)
            if type(obj) is ArmorInstance:
                icon_family, kind = 'armor', 'worn'
            elif type(obj) is WeaponInstance:
                shield_types = set(candidate.universe.library.weapon_dictionary
                                   .get_objects_in_category('Shields'))
                icon_family = 'shield' if type_key in shield_types else 'weapon'
                kind = f"held in {hands[0]}" if hands else 'worn'
            else:
                icon_family, kind = 'misc', f"held in {hands[0]}"
            owner_cell = (None if player_cell is None else
                {"column": player_cell.column, "row": player_cell.row})
            perceived.append({
                "handle": self._view_handles[object_id], "category": "object",
                "name": self._display_names.get(object_id, obj.name or type_key),
                "type": type_key, "designation_state": "named" if obj.name else "unnamed",
                "present_state": "carried", "equipment_status": kind,
                "icon_family": icon_family, "owner_handle": None,
                "owner_cell": owner_cell, "custody_label": f"{kind} by {self._player_name}",
                "position_meters": None, "observed_motion_interval": None,
                "currently_observable": True, "visibility_boundary": int(candidate.encounter.time),
                "cell": None, "pickup_available": False,
                "pickup_unavailable_reason": "This Object is already held by you.",
                "projectile": None})
        disarm_landing_choice = None
        from weapon import WeaponInstance, native_pending_disarm_landing
        from atomic_publication import disarm_landing_options
        for object_id,obj in candidate.universe.object_registry.object_instances.items():
            if type(obj) is not WeaponInstance:continue
            pending=native_pending_disarm_landing(obj)
            if pending is None or pending['actor_id']!=player.native.being.id:continue
            evidence=next((row for row in ledger.current if row.entity_id==object_id),None)
            handle=self._view_handles.get(object_id)
            if evidence is None or handle is None or evidence.category!='object':continue
            options=disarm_landing_options(candidate.encounter,object_id)
            disarm_landing_choice={"handle":handle,"weapon_name":self._display_names.get(object_id,evidence.name),
                "maximum_landing_hexes":pending['max_landing_hexes'],
                "cells":[{"column":row.column,"row":row.row} for row in options]}
            break
        movement_available = movement_available and disarm_landing_choice is None
        selected = next((row for row in perceived
                         if row["handle"] == self._selected_entity_handle), None)
        selected_being = (self._observer_being_sheet_unlocked(candidate, selected)
                          if selected is not None and selected["category"] == "being" else None)
        character = self._player_character_sheet_unlocked(
            candidate, player, position, cell, movement_plan)
        from attention_intent import eligible_discovery_targets
        discovery_candidate_available = {
            sense: (bool(eligible_discovery_targets(candidate.encounter,
                player.native.being.id, sense)) if sense == 'search' else
                len(eligible_discovery_targets(candidate.encounter,
                player.native.being.id, sense)) == 1)
            for sense in ('search', 'spot', 'listen')}
        action_catalog = self._action_catalog_unlocked(
            candidate, player.native.being,
            (None if self._action_target_entity_id is None else next((
                row for row in perceived
                if row.get("handle") == self._view_handles.get(
                    self._action_target_entity_id)), None)), supported_actions,
            movement_available=movement_available)
        action_programs = self._action_program_views(
            candidate, player.native.being, ledger)
        # Publish only currently occurring, observer-authorized activity. The
        # committed-program projection retains future starts and countdowns;
        # this activity list contains only Actions already in progress.
        def apparent_action_label(row):
            name = row.get("name")
            if type(name) is not str or not name:
                return None
            target_name = row.get("target_name")
            target = row.get("target")
            if (target_name is None and type(target) is dict
                    and type(target.get("name")) is str):
                target_name = target["name"]
            label = name + (" → " + target_name if target_name else "")
            instrument_name = row.get("instrument_name") or row.get("weapon_name")
            if instrument_name:
                label += " using " + instrument_name
            return label
        player_actions = []
        represented_running_action_ids = set()
        for program in action_programs:
            for component in program.get("components", ()):
                if (component.get("status") == "executing"
                        and component.get("start_seconds", candidate.encounter.time)
                            < candidate.encounter.time
                        < component.get("end_seconds", candidate.encounter.time)):
                    commitment_id = component.get("commitment_id")
                    if type(commitment_id) is str:
                        represented_running_action_ids.add(commitment_id)
                    label = apparent_action_label(component)
                    if label is not None and label not in player_actions:
                        player_actions.append(label)
        player_activity = {"actions": list(dict.fromkeys((
            *player_actions,
            *self._observed_running_actions(
                candidate, player.native.being, player.native.being.id, ledger,
                excluded_action_ids=represented_running_action_ids))))}
        previous_self = self._previous_self_positions.get(player.native.being.id)
        if (previous_self is not None and previous_self[0] == candidate.encounter.time - 1
                and previous_self[1] != position):
            player_activity["movement_category"] = "Moving"
        character["apparent_activity"] = player_activity
        character["movement"]["previous_cell"] = self._previous_observed_cell(
            candidate, player.native.being, ledger, player.native.being.id)
        if selected_being is not None and selected is not None:
            # Inspection summarizes this observer's committed targeting state,
            # which has a different lifecycle from current apparent activity.
            # In particular, an accepted Action at its start fence is committed
            # but is not yet an Action in progress. Match projected component
            # IDs against the active native choice book to keep the summary
            # actor- and target-specific, including authored scenarios with
            # multiple visible actors. Native Choice members, rather than the
            # Universe Event registry, own these committed identities. Staged
            # LAN proposals are not native commitments and do not enter this
            # choice book.
            targeted = []
            inspected_target_id = self._action_target_entity_id
            own_target_commitment_ids = {
                member.action.id
                for record in candidate.encounter._choice_book._choices.values()
                if record.view.state in ("accepted", "executing")
                for member in record.members
                if (member.action.actor_id == player.native.being.id
                        and member.action.target_id == inspected_target_id)
            }
            for program in action_programs:
                for component in program.get("components", ()):
                    if component.get("status") not in ("accepted", "executing", "paused"):
                        continue
                    commitment_id = component.get("commitment_id")
                    if commitment_id not in own_target_commitment_ids:
                        continue
                    label = apparent_action_label(component)
                    if label is not None and label not in targeted:
                        targeted.append(label)
            selected_being["committed_actions_targeting"] = [
                f"{self._player_name}: {label}" for label in targeted]
        if ("movement_category" in player_activity and self._movement_plan is not None
                and movement_plan is not None):
            player_activity["movement_target"] = (movement_plan.get("target_name")
                or f"hex ({movement_plan['destination_cell']['column']}, {movement_plan['destination_cell']['row']})")
        opponent_actions = []
        if (opponent_melee_action is not None
                and opponent_melee_action.get("status") == "executing"
                and opponent_melee_action.get("seconds_remaining", 1) > 0):
            label = opponent_melee_action["name"]
            if opponent_melee_action.get("target_name"):
                label += " → " + opponent_melee_action["target_name"]
            if type(opponent_melee_action.get("seconds_remaining")) is int:
                label += f" in ≈{opponent_melee_action['seconds_remaining']}s (t≈{candidate.encounter.time + opponent_melee_action['seconds_remaining']})"
            opponent_actions.append(label)
        if (opponent_defense_action is not None
                and opponent_defense_action.get("status") in ("preparing", "committed", "executing")
                and opponent_defense_action.get("seconds_remaining", 1) > 0):
            label = opponent_defense_action["name"]
            if opponent_defense_action.get("target_name"):
                label += " → " + opponent_defense_action["target_name"]
            if type(opponent_defense_action.get("seconds_remaining")) is int:
                label += f" in ≈{opponent_defense_action['seconds_remaining']}s (t≈{candidate.encounter.time + opponent_defense_action['seconds_remaining']})"
            opponent_actions.append(label)
        opponent_activity_view = {"actions": opponent_actions}
        # A player's own movement plan is visible as an actual current rate;
        # a different Being's rate stays absent unless the represented visual
        # evidence supports a current category.
        opponent_handle = self._view_handles.get(opponent.id)
        for observed in perceived:
            if observed.get("currently_observable") is not True:
                continue
            activity = {"actions": []}
            if observed.get("category") == "being":
                identity = next((key for key, value in self._view_handles.items()
                                 if value == observed.get("handle")), None)
                # Passive sight does not establish private declarations such as
                # Search or Listen. Retain only activity already disclosed by
                # the existing opponent activity projection.
                if observed.get("handle") == opponent_handle:
                    disclosed = tuple(label.casefold() for label in opponent_actions)
                    activity["actions"] = [label for label in self._observed_running_actions(
                        candidate, player.native.being, identity, ledger)
                        if any(text.startswith(label.casefold()) for text in disclosed)]
                native_being = candidate.universe.get_object_by_id(
                    identity or "")
                motion = observed.get("observed_motion_interval")
                if motion is not None:
                    category = self._estimate_visible_movement_category(
                        candidate, native_being, tuple(motion))
                    activity["movement_category"] = category or "Moving"
            if activity["actions"] or activity.get("movement_category"):
                observed["apparent_activity"] = activity
                if (selected_being is not None
                        and selected is not None
                        and selected.get("handle") == observed.get("handle")):
                    selected_being["apparent_activity"] = activity
        discovery_action_pending = any(row.get('status') in ('accepted', 'executing')
                                       for row in discovery_actions.values())
        owned_projectiles = []
        from object import ObjectInstance
        from throwing import ProjectileFlight
        for object_id in candidate.encounter.non_being_object_list:
            obj = candidate.universe.get_object_by_id(object_id)
            flight = (None if obj is None else object.__getattribute__(
                obj, '__dict__').get('_projectile_flight'))
            if (type(obj) is not ObjectInstance or type(flight) is not ProjectileFlight
                    or flight.attacker_id != player.native.being.id):
                continue
            handle = self._view_handles.get(object_id)
            if handle is None:
                handle = secrets.token_urlsafe(18)
                self._view_handles[object_id] = handle
            p = obj.get_position()
            owned_projectiles.append({
                "handle": handle,
                "status": flight.status,
                "outcome": flight.impact_outcome,
                "miss_direction": flight.miss_direction,
                "position_meters": None if p is None else
                    {"x": p.x, "y": p.y, "z": p.z},
            })
        active_owned_projectile = any(row["status"] == "in_flight"
                                       for row in owned_projectiles)
        active_observed_projectile = any(
            row["category"] == "object"
            and row["present_state"] == "in_flight"
            and row["currently_observable"] is True
            for row in perceived)
        action_program_pending = any(
            program["status"] in ("accepted", "executing")
            and any(component["seconds_remaining"] > 0
                    for component in program["components"])
            for program in action_programs)
        repeat_reason, repeat_version = self._repeat_status()
        spectator_projection = None
        if self._encounter_mode == "arena_vs_arena":
            chronology = []
            # A pristine t=0 Encounter has no completed interval receipt yet.
            # Its public spectator chronology is correctly empty until the
            # first boundary commits; do not ask the receipt-backed inspector
            # to manufacture a historical record for the active start state.
            if (candidate.encounter.progression_mode == "transactional"
                    and candidate.encounter.__dict__.get("_atomic_interval_history")):
                from encounter_inspection import inspect_encounter
                from action_evaluation import DamageEffect
                inspection = inspect_encounter(candidate.encounter)
                actions = (*self._all_melee_actions(candidate),
                           *self._all_melee_defenses(candidate))
                for spectator_action in sorted(actions, key=lambda row: (row.start_time, row.id)):
                    result = inspection.actions.get(spectator_action.id)
                    if result is None:
                        continue
                    actor_index = candidate.encounter.being_list.index(spectator_action.actor_id)
                    target_index = (1-candidate.encounter.being_list.index(spectator_action.target_id)
                                    if spectator_action.target_id in candidate.encounter.being_list else None)
                    chronology.append({
                        "actor": f"Being {'A' if actor_index == 0 else 'B'}",
                        "target": (None if target_index is None else
                                   f"Being {'A' if target_index == 0 else 'B'}"),
                        "action": spectator_action.event_type.replace("_", " ").title(),
                        "start_seconds": spectator_action.start_time,
                        "end_seconds": spectator_action.end_time,
                        "outcome": result.facts.outcome,
                        "damage": sum(effect.amount for effect in result.facts.effects
                                       if type(effect) is DamageEffect and effect.amount > 0),
                    })
            spectator_projection = {
                "label": "Spectator / referee projection; separate from Being observations and never used by strategies",
                "strategies": {"Being A": self._arena_strategies[0],
                               "Being B": self._arena_strategies[1]},
                "chronology": chronology,
            }
        view = {
            "state": "active",
            "encounter_mode": self._encounter_mode,
            "arena_strategies": list(self._arena_strategies),
            "manual_controls_available": self._encounter_mode == "player_vs_arena",
            "spectator_projection": spectator_projection,
            "authored_scenario_id": self._authored_scenario_id,
            "starter_ground_equipment_available": self._ground_loadout_profile is not None,
            "default_equipment_mode": candidate.equipment_mode,
            "save_available": True,
            "load_available": True,
            "encounter_name": self._encounter_name,
            "attack_dc": candidate.encounter.attack_dc,
            "attack_dc_events": [dict(row) for row in self._attack_dc_events],
            "audio_configuration": self.audio_configuration_view(),
            "time_seconds": candidate.encounter.time,
            "map": {"width_cells": candidate.arena_map.width_cells,
                    "height_cells": candidate.arena_map.height_cells,
                    "origin": candidate.arena_map.origin,
                    "world_premise": candidate.world_premise.public_view(),
                    **candidate.arena_map.public_geometry()},
            "player_apparent_activity": player_activity,
            "audiovisual_events": feedback_events,
            "action_target_handle": next((row["handle"] for row in perceived
                if row.get("currently_observable") is True
                and row["handle"] == self._view_handles.get(
                    self._action_target_entity_id)), None),
            "player": {"name": self._player_name,
                       "handle": self._view_handles.get(player.native.being.id),
                       "size_category": player.native.being.size_category,
                       "hex_facing": player.native.being.hex_facing,
                       "hp_current": player.native.being.get_hit_points(),
                       "hp_maximum": player.native.being.original.hit_points,
                       "posture": player.native.being.posture,
                       "posture_source": player.posture_provenance,
                       "cell": cell,
                       "position_meters": {"x": position.x, "y": position.y, "z": position.z}},
            "character": character,
            "selected_being": selected_being,
            "player_action": action,
            "spot_action": spot_action,
            "discovery_actions": discovery_actions,
            "pickup_action": pickup_action,
            "ready_weapon_action": ready_weapon_action,
            "ready_preparation_action": ready_preparation_action,
            "delay_action": delay_action,
            **pause_resume,
            "melee_action": melee_action,
            "touch_action": touch_action,
            "grappling_action": grappling_action,
            "contact_wait_available": contact_wait_available,
            "contact_status": contact_status,
            "contact_check_seconds": (None if not contact_check_boundaries else
                max(0, min(contact_check_boundaries)-candidate.encounter.time)),
            "feint_action": feint_action,
            "coup_de_grace_action": coup_de_grace_action,
            "object_strike_action": object_strike_action,
            "disarm_action": disarm_action,
            "disarm_landing_choice": disarm_landing_choice,
            "opponent_melee_action": opponent_melee_action,
            "defense_action": defense_action,
            "opponent_defense_action": opponent_defense_action,
            "opponent_strategy": self._opponent_strategy,
            "opponent_activity": ("Dodge resolving" if opponent_defense_action is not None
                                  and opponent_defense_action["status"] in ("preparing", "committed") else
                                  "Thrust resolving" if opponent_melee_pending else
                                  "turning to face" if opponent_decision["kind"] == "face"
                                  or opponent_facing_pending else
                                  "approaching" if opponent_decision["kind"] == "move" else
                                  "attack opportunity" if opponent_decision["kind"] == "attack" else
                                  "waiting" if self._opponent_strategy in ("attack_only", "defense_only") else "inactive"),
            "entities": perceived,
            "observation_history": observation_history,
            "calculation_ledger": calculation_ledger,
            "observation_history_cursor": len(observation_history),
            "calculation_ledger_cursor": len(calculation_ledger),
            "audiovisual_events_cursor": len(feedback_events),
            "projectiles": owned_projectiles,
            "selected_entity": selected,
            "action_catalog": action_catalog,
            "action_programs": action_programs,
            "action_program_editor_base": copy.deepcopy(
                self._last_action_program_payload),
            "repeat_action_configuration": (None if self._repeat_action_path is None
                else {"path": self._repeat_action_path,
                      "payload": copy.deepcopy(self._repeat_action_payload)}),
            "repeat_available": repeat_version is not None,
            "repeat_reason": repeat_reason,
            "repeat_version": repeat_version,
            "run_available": (candidate.encounter.initiated and not any(
                type(action) is RunAction and action.actor_id == player.native.being.id
                and action.id in candidate.encounter.pending_action_list
                for action in candidate.universe.event_history.values())),
            "advance_available": (self._encounter_mode == "arena_vs_arena" or
                                   (disarm_landing_choice is None and ((self._player_action_id is not None
                                    and self._player_action_outcome is None)
                                   or action_program_pending
                                   or (self._pickup_action_id is not None
                                       and self._pickup_action_outcome is None)
                                   or (self._ready_weapon_action_id is not None
                                       and self._ready_weapon_action_outcome is None)
                                   or (ready_preparation_action is not None
                                       and ready_preparation_action["status"] == "executing")
                                   or (delay_action is not None
                                       and delay_action["status"] == "executing")
                                   or discovery_action_pending
                                   or melee_pending
                                   or touch_pending
                                   or grappling_pending
                                   or contact_wait_available
                                   or feint_pending
                                   or coup_de_grace_pending
                                   or object_strike_pending
                                   or disarm_pending
                                   or opponent_melee_pending
                                   or (defense_action is not None
                                       and defense_action["status"] in ("accepted", "preparing", "committed"))
                                   or (opponent_defense_action is not None
                                       and opponent_defense_action["status"] in ("accepted", "preparing", "committed"))
                                   or opponent_can_act
                                   or active_owned_projectile
                                   or active_observed_projectile
                                   or movement_plan is not None))),
            "movement_available": movement_available,
            "movement_reason": None if movement_available else _MOVEMENT_DISABLED,
            "movement_plan": movement_plan,
            "movement_outcome": self._movement_outcome,
            "spot_available": (self._authored_scenario_id == "arena-spot-demo"
                and candidate.encounter.initiated
                and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                and discovery_candidate_available['spot'] and not discovery_action_pending),
            "spot_reason": ("Native target-free Spot is a six-second Action; it does not disclose a target identity."
                if self._authored_scenario_id == "arena-spot-demo" and candidate.encounter.initiated
                   and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                else _SPOT_DISABLED),
            "search_available": (candidate.encounter.initiated
                and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                and supported_actions.get(SpotAction, False)
                and not _native_spot_action_pending(candidate, player.native.being.id, 'search')),
            "listen_available": (candidate.encounter.initiated
                and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                and supported_actions.get(SpotAction, False)
                and not _native_spot_action_pending(candidate, player.native.being.id, 'listen')),
        }
        view["cheat_mode"] = diagnostics_authorized
        view["diagnostic_revision"] = self._diagnostic_revision
        if diagnostics_authorized:
            view["diagnostic"] = self._diagnostic_projection_unlocked(candidate)
        cursors = (history_cursor, calculation_cursor, feedback_cursor)
        if any(value is not None for value in cursors):
            streams = (
                ("observation_history", "observation_history_delta", history_cursor),
                ("calculation_ledger", "calculation_ledger_delta", calculation_cursor),
                ("audiovisual_events", "audiovisual_events_delta", feedback_cursor),
            )
            for source, delta, cursor in streams:
                if cursor is None:
                    view.pop(source, None)
                    continue
                rows = view[source]
                if type(cursor) is not int or cursor < 0 or cursor > len(rows):
                    raise ArenaBrowserRequestError(
                        f"{source} cursor is outside the current observer-owned stream")
                view[delta] = rows[cursor:]
                view.pop(source, None)
        return view

    def _refresh_action_history_cache_unlocked(self, candidate):
        """Authenticate committed Action receipts once per view boundary.

        Observation History and current-Action presentation share this cache.
        A contiguous new boundary uses the existing incremental native receipt
        inspector; a fresh Encounter or a skipped boundary uses full chain
        inspection exactly as before.
        """
        history = getattr(candidate.encounter, "_atomic_interval_history", ())
        if not history:
            return self._action_history_cache
        latest_boundary = history[-1].boundary
        if self._action_history_cache_identity != id(candidate.encounter):
            from encounter_inspection import inspect_encounter
            inspected = inspect_encounter(candidate.encounter)
            self._action_history_cache_identity = id(candidate.encounter)
            self._action_history_cache_boundary = latest_boundary
            self._action_history_cache = dict(inspected.actions)
        elif latest_boundary == self._action_history_cache_boundary + 1:
            from encounter_inspection import inspect_committed_boundary_actions
            self._action_history_cache.update(
                inspect_committed_boundary_actions(candidate.encounter))
            self._action_history_cache_boundary = latest_boundary
        elif latest_boundary != self._action_history_cache_boundary:
            # A skipped/replaced boundary invalidates the incremental
            # display cursor; re-authenticate the complete committed chain.
            from encounter_inspection import inspect_encounter
            inspected = inspect_encounter(candidate.encounter)
            self._action_history_cache_boundary = latest_boundary
            self._action_history_cache = dict(inspected.actions)
        return self._action_history_cache

    def _observer_saw_entity_between_unlocked(self, entity_id, start_time,
                                               end_time, *, end_inclusive=True):
        """Answer a retained observer-evidence query without rescanning history."""
        cache = self._observer_history_projection_cache
        times = (cache.get("observable_times_by_entity", {}).get(entity_id, ())
                 if isinstance(cache, dict) else ())
        from bisect import bisect_left
        index = bisect_left(times, start_time)
        if index >= len(times):
            return False
        return times[index] <= end_time if end_inclusive else times[index] < end_time

    def choose_cheat_mode(self, payload):
        if type(payload) is not dict or set(payload) != {"enabled"} or type(payload["enabled"]) is not bool:
            raise ArenaBrowserRequestError("Cheat mode requires an explicit enabled boolean.")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate or load an Encounter before enabling diagnostic mode.")
            if (isinstance(getattr(self, "_lan_role_states", None), dict)
                    and getattr(self, "_lan_current_role", None) != "host"):
                raise ArenaBrowserRequestError(
                    "Only the authenticated LAN host may enable objective diagnostics.")
            prior = self._cheat_mode
            self._cheat_mode = payload["enabled"]
            if prior != self._cheat_mode:
                self._diagnostic_revision += 1
                cache = self._observer_history_projection_cache
                if isinstance(cache, dict):
                    cache["calculation_ledger"] = []
                    cache["calculation_processed_action_ids"] = set()
            try:
                return self._view_unlocked()
            except Exception:
                self._cheat_mode = prior
                if prior != payload["enabled"]:
                    self._diagnostic_revision += 1
                raise

    def _objective_diagnostics_authorized_unlocked(self):
        """Return whether this response's authenticated operator opted in."""
        if not self._cheat_mode:
            return False
        role_states = getattr(self, "_lan_role_states", None)
        if isinstance(role_states, dict):
            return getattr(self, "_lan_current_role", None) == "host"
        return True

    def _observer_below_zero_feedback_unlocked(self, candidate, action_id, target_id):
        """Resolve one authorized audiovisual threshold cue without a ledger row."""
        history = getattr(candidate.encounter, "_atomic_interval_history", ())
        if not history or action_id not in history[-1].action_ids:
            return False
        published = history[-1]
        meta = published.inspection
        row = meta.actions.get(action_id)
        if row is None or target_id not in getattr(row[1], "target_ids", ()):
            return False
        target = candidate.universe.get_object_by_id(target_id)
        anchor = meta.target_anchors.get(target_id)
        if target is None or anchor is None:
            raise ArenaBrowserRequestError(
                "committed feedback target is missing its native boundary anchor")
        storage = object.__getattribute__(target, "__dict__").get(
            "_atomic_target_history")
        from atomic_publication import TargetIntervalRecord
        from encounter_inspection import fingerprint
        from native_live_history import AppendOnlyHistory
        owned = (storage[-1] if type(storage) in (list, AppendOnlyHistory)
                 and storage else None)
        if (type(owned) is not TargetIntervalRecord
                or owned.encounter_id != candidate.encounter.id
                or owned.boundary != published.boundary
                or (type(storage) is list and id(storage) != anchor[3])
                or id(owned) != anchor[4]
                or fingerprint(owned) != anchor[5]):
            raise ArenaBrowserRequestError(
                "committed feedback target failed its native receipt anchor")
        before, after = owned.state.starting_hp, owned.state.projected_hp
        return (type(before) in (int, float) and type(after) in (int, float)
                and before >= 0 and after < 0)

    def _diagnostic_action_row_unlocked(self, candidate, action_id):
        """Project one latest committed Action from its issued receipt only."""
        history = getattr(candidate.encounter, "_atomic_interval_history", ())
        if not history:
            return None
        published = history[-1]
        if action_id not in published.action_ids:
            return None
        from atomic_publication import TargetIntervalRecord
        from dataclasses import fields as dataclass_fields, is_dataclass
        from encounter_inspection import fingerprint
        encounter = candidate.encounter
        world = candidate.universe
        meta = published.inspection
        action = world.get_event_by_id(action_id)
        row = meta.actions.get(action_id)
        if row is None or action is None:
            raise ArenaBrowserRequestError(
                "committed Action is missing its native diagnostic receipt")
        _declaration, facts = row

        targets = []
        for target_id in getattr(facts, "target_ids", ()):
            target = world.get_object_by_id(target_id)
            entity = meta.entities.get(target_id)
            anchor = meta.target_anchors.get(target_id)
            if target is None or entity is None or anchor is None:
                raise ArenaBrowserRequestError(
                    "committed Action target is missing its boundary inspection")
            storage = object.__getattribute__(target, "__dict__").get(
                "_atomic_target_history")
            from native_live_history import AppendOnlyHistory
            owned = (storage[-1]
                     if type(storage) in (list, AppendOnlyHistory) and storage
                     else None)
            if (type(owned) is not TargetIntervalRecord
                    or owned.encounter_id != encounter.id
                    or owned.boundary != published.boundary
                    or (type(storage) is list and id(storage) != anchor[3])
                    or id(owned) != anchor[4]
                    or fingerprint(owned) != anchor[5]):
                raise ArenaBrowserRequestError(
                    "committed Action target history failed its receipt anchor")
            targets.append({"id": target_id,
                "name": getattr(target, "name", "Unknown target"),
                "category": type(target).__name__,
                "hp_before": owned.state.starting_hp,
                "hp_after": owned.state.projected_hp,
                "pre_action": self._diagnostic_value_unlocked(entity.pre_action),
                "hp_basis": "common pre-action snapshot to simultaneous committed boundary"})

        context_ids = tuple(dict.fromkeys((facts.actor_id,
            *getattr(facts, "target_ids", ()))))
        calculation_context = []
        for identity in context_ids:
            entity = meta.entities.get(identity)
            if entity is not None:
                calculation_context.append({"identity": identity,
                    "category": entity.category,
                    "position": self._diagnostic_value_unlocked(entity.position),
                    "pre_action": self._diagnostic_value_unlocked(entity.pre_action)})

        metadata = dict(getattr(facts, "metadata", ()))
        draws = metadata.pop("random_draws", ())
        effect_rows = []
        for item in meta.effects.values():
            if item.identity.source_action_id != action_id:
                continue
            effect = item.effect
            values = ({field.name: getattr(effect, field.name)
                for field in dataclass_fields(effect)} if is_dataclass(effect) else {})
            effect_rows.append({"kind": type(effect).__name__, "values": values})
        return {"event_id": action_id,
            "time_seconds": published.boundary,
            "actor_id": facts.actor_id,
            "action": action.event_type,
            "target_ids": list(getattr(facts, "target_ids", ())),
            "instrument_id": action.instrument_id,
            "outcome": facts.outcome,
            "declaration_inputs": self._diagnostic_value_unlocked(row[0]),
            "strategy": {key: getattr(action.strategy, key, 0)
                for key in ("attack", "defense", "timing", "extra_damage")},
            "native_facts": metadata,
            "random_draws": [{"purpose": purpose, "sides": sides, "value": value}
                for purpose, sides, value in draws],
            "targets": targets,
            "calculation_context": calculation_context,
            "effects": effect_rows}

    @staticmethod
    def _diagnostic_value_unlocked(value):
        """Convert the closed native inspection value vocabulary."""
        from dataclasses import fields as dataclass_fields, is_dataclass
        from types import MappingProxyType
        if value is None or type(value) in (str, bool, int, float):
            return value
        if type(value) in (dict, MappingProxyType):
            return {str(key): GeneratedArenaSession._diagnostic_value_unlocked(item)
                    for key, item in value.items()}
        if type(value) in (tuple, list):
            return [GeneratedArenaSession._diagnostic_value_unlocked(item)
                    for item in value]
        if type(value) in (set, frozenset):
            return [GeneratedArenaSession._diagnostic_value_unlocked(item)
                    for item in sorted(value, key=str)]
        if is_dataclass(value):
            return {field.name: GeneratedArenaSession._diagnostic_value_unlocked(
                        getattr(value, field.name)) for field in dataclass_fields(value)}
        raise ArenaBrowserRequestError(
            "native diagnostic contains an unsupported value; no partial view returned")

    def _diagnostic_projection_unlocked(self, candidate):
        """Explicit opt-in read-only objective diagnostic, separate from Observer evidence."""
        from encounter_inspection import inspect_encounter
        from dataclasses import fields as dataclass_fields, is_dataclass
        from types import MappingProxyType
        boundary = candidate.encounter.last_processed_boundary
        cached = self._diagnostic_cache
        if (cached is None or cached[0] != id(candidate.encounter)
                or cached[1] != boundary):
            inspection = (inspect_encounter(candidate.encounter)
                if getattr(candidate.encounter, "_atomic_interval_history", ()) else None)
            objects = []

            def diagnostic_value(value):
                """Convert only the closed native inspection value vocabulary."""
                if value is None or type(value) in (str, bool, int, float):
                    return value
                if type(value) in (dict, MappingProxyType):
                    return {str(key): diagnostic_value(item)
                        for key, item in value.items()}
                if type(value) in (tuple, list):
                    return [diagnostic_value(item) for item in value]
                if type(value) in (set, frozenset):
                    return [diagnostic_value(item) for item in sorted(value, key=str)]
                if is_dataclass(value):
                    return {field.name: diagnostic_value(getattr(value, field.name))
                        for field in dataclass_fields(value)}
                raise ArenaBrowserRequestError(
                    "native diagnostic contains an unsupported value; no partial view returned")

            registry = candidate.universe.object_registry.object_instances
            observer = candidate.participants[0].native.being
            ledger = object.__getattribute__(observer, "__dict__").get(
                "_arena_perception_ledger")
            known_evidence = ({} if ledger is None else
                {row.entity_id: row for row in ledger.known})
            current_evidence = (set() if ledger is None else
                {row.entity_id for row in ledger.current})
            custody_by_object = {}
            for owner in (value for value in registry.values()
                          if type(value).__name__ == "BeingInstance"):
                current = getattr(owner, "current", None)
                parts = {} if current is None else dict(
                    getattr(current, "body_parts", {}))
                held_ids = {identity for part, identity in parts.items()
                    if part in ("left hand", "right hand") and identity}
                worn_ids = {identity for part, identity in parts.items()
                    if part not in ("left hand", "right hand") and identity}
                for identity in getattr(owner, "possessions", ()):
                    categories = custody_by_object.setdefault(identity, [])
                    if identity in held_ids:
                        categories.append({"kind": "held", "owner_id": owner.id})
                    elif identity in worn_ids:
                        categories.append({"kind": "worn", "owner_id": owner.id})
                    else:
                        categories.append({"kind": "carried", "owner_id": owner.id})
            for identity, obj in sorted(registry.items()):
                position = obj.get_position() if hasattr(obj, "get_position") else None
                parent = getattr(obj, "parent_container_id", None)
                custody = list(custody_by_object.get(identity, ()))
                if parent is not None:
                    custody.append({"kind": "contained", "container_id": parent})
                elif type(obj).__name__ == "BeingInstance":
                    custody.append({"kind": "being"})
                elif position is not None and not custody:
                    custody.append({"kind": "ground"})
                elif position is None and not custody:
                    custody.append({"kind": "unplaced"})
                row = {"id": identity, "type": type(obj).__name__,
                    "name": getattr(obj, "name", None),
                    "parent_container_id": parent, "custody": custody,
                    "observer_evidence": {
                        "known": identity in known_evidence,
                        "currently_observable": identity in current_evidence,
                        "last_known_boundary": (None if identity not in known_evidence
                            else known_evidence[identity].boundary)},
                    "position_meters": (None if position is None else {
                        "x": position.x, "y": position.y, "z": position.z}),
                    "hit_points": getattr(getattr(obj, "current", None), "hit_points", None)}
                if type(obj).__name__ == "BeingInstance":
                    row["possessions"] = list(getattr(obj, "possessions", ()))
                    row["weapons"] = list(getattr(obj, "weapons", ()))
                    current = getattr(obj, "current", None)
                    row["body_parts"] = (None if current is None else
                        dict(getattr(current, "body_parts", {})))
                objects.append(row)
            events = []
            for action_id, receipt in sorted(({} if inspection is None else inspection.actions).items(),
                    key=lambda pair: (pair[1].resolved_boundary, pair[0])):
                action = candidate.universe.get_event_by_id(action_id)
                facts = receipt.facts
                metadata = dict(getattr(facts, "metadata", ()))
                draws = metadata.pop("random_draws", ())
                targets = []
                for target_id in getattr(facts, "target_ids", ()):
                    rows = () if inspection is None else inspection.histories.get(target_id, ())
                    state = next((row.state for row in reversed(rows)
                        if row.boundary == receipt.resolved_boundary), None)
                    target_row = next((row for row in reversed(rows)
                        if row.boundary == receipt.resolved_boundary), None)
                    target_object = candidate.universe.get_object_by_id(target_id)
                    targets.append({"id": target_id,
                        "name": getattr(target_object, "name", "Unknown target"),
                        "category": type(target_object).__name__ if target_object is not None else "unknown",
                        "hp_before": None if state is None else state.starting_hp,
                        "hp_after": None if state is None else state.projected_hp,
                        "pre_action": (None if target_row is None else
                            diagnostic_value(target_row.properties.pre_action)),
                        "hp_basis": "common pre-action snapshot to simultaneous committed boundary"})
                context_ids = tuple(dict.fromkeys((facts.actor_id,
                    *getattr(facts, "target_ids", ()))) )
                calculation_context = []
                for identity in context_ids:
                    rows = () if inspection is None else inspection.histories.get(identity, ())
                    state_row = next((row for row in reversed(rows)
                        if row.boundary == receipt.resolved_boundary), None)
                    if state_row is not None:
                        calculation_context.append({"identity": identity,
                            "category": state_row.state.category,
                            "position": diagnostic_value(state_row.position),
                            "pre_action": diagnostic_value(
                                state_row.properties.pre_action)})
                effect_rows = []
                for item in receipt.effects:
                    effect = getattr(item, "effect", item)
                    values = ({field.name: getattr(effect, field.name)
                        for field in dataclass_fields(effect)} if is_dataclass(effect) else {})
                    effect_rows.append({"kind": type(effect).__name__, "values": values})
                events.append({"event_id": action_id,
                    "time_seconds": receipt.resolved_boundary,
                    "actor_id": facts.actor_id,
                    "action": None if action is None else action.event_type,
                    "target_ids": list(getattr(facts, "target_ids", ())),
                    "instrument_id": None if action is None else action.instrument_id,
                    "outcome": facts.outcome,
                    "declaration_inputs": diagnostic_value(
                        getattr(receipt, "declaration", None)),
                    "strategy": (None if action is None else {
                        key: getattr(action.strategy, key, 0)
                        for key in ("attack", "defense", "timing", "extra_damage")}),
                    "native_facts": metadata,
                    "random_draws": [{"purpose": p, "sides": n, "value": value}
                        for p, n, value in draws],
                    "targets": targets, "calculation_context": calculation_context,
                    "effects": effect_rows})
            self._diagnostic_cache = (id(candidate.encounter), boundary,
                {"boundary": boundary, "inventory": objects, "actions": events})
        return copy.deepcopy(self._diagnostic_cache[2])

    @staticmethod
    def _pickup_target_unlocked(candidate, player, entity_id, evidence):
        """Share the exact read-only Pick up preflight between UI projection and submit."""
        if evidence is None or evidence.category != "object":
            raise ArenaBrowserRequestError("Select a currently perceived ground Object first.")
        if evidence.present_state != "ground":
            raise ArenaBrowserRequestError("Pick up is available only for a free ground Object.")
        obj = candidate.universe.get_object_by_id(entity_id)
        tower_panel = False
        if obj is not None:
            from weapon import WeaponInstance, native_tower_shield_plant
            from spatial.geometry import OrientedPanel
            from spatial.occlusion import VisualOcclusion
            try:
                tower_panel = (type(obj) is WeaponInstance
                    and native_tower_shield_plant(obj) is not None
                    and type(obj.geometry) is OrientedPanel
                    and obj.visual_occlusion == VisualOcclusion(1.0))
            except (TypeError, ValueError):
                tower_panel = False
        if (obj is None or obj.parent_container_id is not None or obj.get_position() is None
                or ((obj.geometry is not None or obj.visual_occlusion is not None)
                    and not tower_panel)):
            raise ArenaBrowserRequestError(
                "This Object is not a supported free ground target for generated-Arena Pick up.")
        if obj.get_position() != evidence.position:
            raise ArenaBrowserRequestError(
                "Visible Object evidence is stale against current native position; inspect it again.")
        layout = candidate.arena_map.layout
        player_cell = layout.cell_at_position(player.get_position())
        object_cell = layout.cell_at_position(obj.get_position())
        if player_cell is None or player_cell != object_cell:
            raise ArenaBrowserRequestError(
                "Move into the same hex as this Object before choosing Pick up.")
        encounter = candidate.encounter
        if not encounter.initiated:
            raise ArenaBrowserRequestError(
                "Activate the native Encounter with Run or movement before choosing Pick up.")
        if encounter.progression_mode != "transactional" or not encounter.arena_activation_enabled:
            raise ArenaBrowserRequestError("The native Arena Action pathway is unavailable.")
        return obj

    def _pickup_status_unlocked(self, candidate, player, entity_id, evidence):
        from activities import PickUpAction
        if not _has_native_transactional_action_contract(PickUpAction):
            return False, "The native Pick up scheduler or resolver contract is unavailable."
        if self._pickup_action_id is not None and self._pickup_action_outcome is None:
            return False, "A native Pick up Action is already resolving."
        try:
            target = self._pickup_target_unlocked(candidate, player, entity_id, evidence)
        except ArenaBrowserRequestError as exc:
            return False, str(exc)
        from movement_intent import effective_lift_limit_lb, pickup_duration_seconds
        strength = player.current.abilities.STR()
        fatigue = player.get_fatigue_level()
        adjustment = player.exertion.fatigue_levels.get(fatigue, {}).get('ability_adjustment')
        lift_limit = (effective_lift_limit_lb(strength + adjustment)
                      if type(adjustment) is int else None)
        duration = pickup_duration_seconds(target.current.weight, lift_limit)
        if duration is None:
            return False, "This Object exceeds known effective lifting capacity or its weight/capacity is unsupported."
        from activities import PickUpAction
        try:
            action = PickUpAction(candidate.encounter, player.id, target.id,
                candidate.encounter.time, map_width_cells=candidate.arena_map.width_cells,
                map_height_cells=candidate.arena_map.height_cells)
            if not action.hands:
                return False, "Pick up requires suitable functional, available hands."
            candidate.encounter.prepare_action(action)
        except (ValueError, TypeError, RuntimeError) as exc:
            return False, f"Native Pick up preflight refused: {exc}"
        return True, f"Native Pick up is available; this Object requires {duration} second{'s' if duration != 1 else ''}."

    def _ready_weapon_target_unlocked(self, candidate, player, entity_id, evidence):
        from weapon import WeaponInstance, native_weapon_draw_location
        if evidence is None or evidence.category != "object" or evidence.present_state != "carried":
            return None, (), "Select a currently perceived, carried Weapon first."
        obj = candidate.universe.get_object_by_id(entity_id)
        if type(obj) is not WeaponInstance or obj.id != entity_id:
            return None, (), "Initial readying requires a native Weapon Object."
        if (entity_id not in player.possessions or player.possessions.count(entity_id) != 1
                or obj.parent_container_id != player.id or obj.get_position() is not None):
            return None, (), "The selected Weapon is not in the player's native carried custody."
        if entity_id in player.weapons or entity_id in player.current.body_parts.values():
            return None, (), "This Weapon is already held/readied."
        if player.current.hit_points <= 0 or player.is_helpless():
            return None, (), "The player Being cannot perform a voluntary Action in its current native condition."
        if (not candidate.encounter.arena_activation_enabled
                or (candidate.encounter.initiated
                    and candidate.encounter.progression_mode != "transactional")
                or (not candidate.encounter.initiated
                    and candidate.encounter.progression_mode != "legacy")):
            return None, (), "The native Arena Action pathway is unavailable."
        if self._ready_weapon_action_id is not None and self._ready_weapon_action_outcome is None:
            return None, (), "A native Ready weapon Action is already resolving."
        try:
            location = native_weapon_draw_location(obj)
        except (TypeError, ValueError):
            return None, (), "The native Weapon draw-location record is malformed."
        if location is None:
            return None, (), (
                "The carried Weapon has no authored drawable source location. Ground Pick up does "
                "not designate a sheath or hand; retrieval time is undetermined."
            )
        if location["owner_id"] != player.id:
            return None, (), "The Weapon's drawable sheath is not assigned to the player Being."
        body_parts = player.current.body_parts
        hands = tuple(sorted(slot for slot, held in body_parts.items()
                             if slot in ReadyWeaponAction.HANDS and held is None))
        if not hands:
            return None, (), (
                "No explicitly modeled, free native left or right hand is available for this "
                "otherwise drawable Weapon."
            )
        return obj, hands, (
            "Native Draw from the explicitly authored worn sheath takes 2 seconds. "
            "Post-strike re-ready timing is separate."
        )

    def _ready_preparation_options_unlocked(self, candidate, player, entity_id, evidence):
        from weapon import (WeaponInstance, native_ready_preparation,
                            weapon_readying_time)
        from object import ObjectInstance, ready_preparation_requirement
        held_object = (entity_id is not None
            and entity_id in player.possessions
            and (entity_id in tuple(player.current.body_parts.values())
                 or player.current.armor_id == entity_id))
        if ((evidence is None and not held_object)
                or (evidence is not None and evidence.category != "object")):
            return (), "Select a currently perceived Weapon first."
        weapon = candidate.universe.get_object_by_id(entity_id)
        if type(weapon) is ObjectInstance:
            if (entity_id not in player.possessions
                    or entity_id not in player.current.body_parts.values()
                    or weapon.parent_container_id != player.id):
                return (), "Hold the carried Object in a represented hand before Ready."
            if player.current.hit_points <= 0 or player.is_helpless():
                return (), "The player Being cannot perform a voluntary Action in its current native condition."
            try:
                preparation = native_ready_preparation(weapon)
            except (TypeError, ValueError):
                return (), "The native Object Ready-preparation record is malformed."
            if preparation is not None:
                return (), "This Object already has completed preparation; use it or wait without re-readying."
            profiles = weapon.current.ready_profiles
            if profiles is None:
                return (), "Ready timing is unknown in this Object's configuration."
            options = []
            for motion, seconds in profiles.items():
                if type(seconds) is int and seconds > 0:
                    options.append({"motion": motion, "duration_seconds": seconds})
            return tuple(options), ("Ready uses the selected Object's configured use-specific timing.")
        if type(weapon) is not WeaponInstance:
            return (), "Ready requires a native Weapon Object."
        if (entity_id not in player.weapons
                or entity_id not in player.armed_with(candidate.universe).values()
                or entity_id not in player.current.body_parts.values()):
            return (), "Draw the Weapon and hold it in an explicitly represented hand before Ready."
        if player.current.hit_points <= 0 or player.is_helpless():
            return (), "The player Being cannot perform a voluntary Action in its current native condition."
        try:
            preparation = native_ready_preparation(weapon)
        except (TypeError, ValueError):
            return (), "The native Weapon Ready-preparation record is malformed."
        if preparation is not None:
            if preparation.get('motion') == 'span':
                from archery_catalog import profile_for, validate_pairing
                from object import ObjectInstance
                from weapon import native_crossbow_load
                profile = profile_for(weapon.current.obj_type)
                if (profile is not None and profile.mechanism in
                        ('manual-spanning', 'mechanical-spanning')
                        and native_crossbow_load(weapon) is None):
                    held_ammunition = []
                    for object_id in player.current.body_parts.values():
                        ammunition = candidate.universe.get_object_by_id(object_id)
                        ammo_handle = self._view_handles.get(object_id)
                        if (type(ammunition) is ObjectInstance and ammo_handle is not None
                                and ammunition.parent_container_id == player.id
                                and ammunition.current.obj_type in profile.ammunition):
                            try:
                                validate_pairing(weapon.current.obj_type,
                                    ammunition.current.obj_type,
                                    ammunition.current.weight * 0.45359237)
                            except (TypeError, ValueError):
                                continue
                            held_ammunition.append({"handle": ammo_handle,
                                "name": ammunition.name or ammunition.current.obj_type})
                    if held_ammunition:
                        from archery_catalog import archery_strategy_limits
                        limits = archery_strategy_limits(player, weapon)
                        prep_limits = {"pool": limits["pool"], "attack": 0,
                            "defense": 0, "timing": limits["timing"],
                            "extra_damage": 0}
                        return (({"motion": "load", "duration_seconds": 2,
                                  "strategy_limits": _strategy_preview_limits(prep_limits, 2),
                                  "ammunition": held_ammunition},),
                            "Load the spanned crossbow with one compatible bolt; the native Action preserves bolt identity.")
            return (), "This Weapon already has completed preparation; use it or wait without re-readying."
        options = []
        reasons = []
        for motion in weapon.get_melee_types():
            try:
                seconds = weapon_readying_time(weapon, motion)
            except ValueError as exc:
                reasons.append(f"{motion}: {exc}")
                continue
            options.append({"motion": motion, "duration_seconds": seconds})
        categories = candidate.universe.library.weapon_dictionary.object_categories
        pole_names = set(categories.get('Spears', ())) | set(categories.get('Lances', ()))
        if weapon.current.obj_type in pole_names and 'thrust' in weapon.get_melee_types():
            set_pole_seconds = (weapon.current.ready_profiles or {}).get('set pole')
            if type(set_pole_seconds) is int and set_pole_seconds > 0:
                options.append({"motion": "set pole", "duration_seconds": set_pole_seconds})
        from archery_catalog import profile_for
        archery = profile_for(weapon.current.obj_type)
        if archery is not None and archery.mechanism == 'hand-drawn':
            from object import ObjectInstance
            from archery_catalog import archery_strategy_limits
            strategy_limits = archery_strategy_limits(player, weapon)
            timing_pool = strategy_limits["pool"]
            held_ammunition = []
            for object_id in player.current.body_parts.values():
                ammunition = candidate.universe.get_object_by_id(object_id)
                handle = self._view_handles.get(object_id)
                if (type(ammunition) is ObjectInstance and handle is not None
                        and ammunition.parent_container_id == player.id
                        and ammunition.current.obj_type in archery.ammunition):
                    try:
                        from archery_catalog import validate_pairing
                        validate_pairing(weapon.current.obj_type, ammunition.current.obj_type,
                            ammunition.current.weight * 0.45359237)
                    except (TypeError, ValueError):
                        continue
                    held_ammunition.append({"handle": handle,
                        "name": ammunition.name or ammunition.current.obj_type})
            if held_ammunition:
                options.append({"motion": "nock", "duration_seconds": 2,
                                "timing_strategy_pool": max(0, timing_pool or 0),
                                "strategy_limits": _strategy_preview_limits({
                                    "pool": strategy_limits["pool"], "attack": 0,
                                    "defense": 0, "timing": strategy_limits["timing"],
                                    "extra_damage": 0}, 2),
                                "ammunition": held_ammunition})
        if archery is not None and archery.mechanism in (
                'manual-spanning', 'mechanical-spanning', 'six-bolt-magazine'):
            from hand_resources import functional_hands
            hands = functional_hands(player.current.body_parts,
                getattr(getattr(player.current, 'states', None), 'states', {}))
            repeating_can_span = True
            if archery.mechanism == 'six-bolt-magazine':
                from weapon import native_repeating_crossbow_magazine
                magazine = native_repeating_crossbow_magazine(weapon)
                repeating_can_span = (magazine is not None
                    and bool(magazine['ammunition_ids']))
            if len(hands) >= 2 and repeating_can_span:
                span_seconds = (weapon.current.ready_profiles or {}).get('span')
                if span_seconds is not None:
                    option = {"motion": "span", "duration_seconds": span_seconds,
                        "timing_fixed": archery.mechanism == 'six-bolt-magazine'}
                    if not option["timing_fixed"]:
                        from archery_catalog import archery_strategy_limits
                        limits = archery_strategy_limits(player, weapon)
                        option["strategy_limits"] = _strategy_preview_limits({
                            "pool": limits["pool"], "attack": 0, "defense": 0,
                            "timing": limits["timing"], "extra_damage": 0}, span_seconds)
                    options.append(option)
        if archery is not None and archery.mechanism == 'six-bolt-magazine':
            from object import ObjectInstance
            from weapon import native_repeating_crossbow_magazine
            magazine = native_repeating_crossbow_magazine(weapon)
            compatible = [identity for identity in player.possessions
                if type(candidate.universe.get_object_by_id(identity)) is ObjectInstance
                and candidate.universe.get_object_by_id(identity).current.obj_type in archery.ammunition]
            if (not (magazine is not None and magazine['ammunition_ids'])
                    and len(compatible) >= 6):
                options.append({"motion": "reload", "duration_seconds": 20})
        if not options:
            return (), ("No supported weapon motion can be readied as a positive-duration native Action. "
                        + "; ".join(reasons))
        return tuple(options), "Ready prepares only the selected motion; the benefit remains until this Weapon is used."

    @staticmethod
    def _initial_ready_weapon_id(candidate, player):
        """Return the actual primary Weapon Object committed by initial Arena-ready state."""
        for row in candidate.initial_equipment_provenance:
            if type(row) is not dict or row.get("being_id") != player.id:
                continue
            # Current Universe-authored initial kit commitment.
            specification = row.get("specification")
            object_ids = row.get("object_ids")
            if type(specification) is dict and type(object_ids) is dict:
                for unit in specification.get("equipment", {}).get("units", ()):
                    if ((unit.get("equipment_id") == "arena-primary-dagger"
                            or unit.get("role") == "primary_weapon")
                            and unit.get("category") == "weapon"
                            and type(unit.get("native_type_key")) is str):
                        return object_ids.get(unit.get("equipment_id"))
        return None

    # Kept as a private compatibility alias for adjacent Arena controls which
    # still use the historical name. The returned identity is no longer
    # restricted to a Dagger.
    _initial_ready_dagger_id = _initial_ready_weapon_id

    def _melee_weapon_options(self, candidate, player, target_id, evidence, motion,
                             *, charge=False, refusal_reasons=None):
        """Project only currently held, observer-addressable weapon/grip choices."""
        from weapon import WeaponInstance
        shield_names = set(candidate.universe.library.weapon_dictionary
                           .get_objects_in_category('Shields'))
        options = []
        for hand, object_id in sorted(player.current.body_parts.items()):
            if hand not in ('left hand', 'right hand') or object_id is None:
                continue
            weapon = candidate.universe.get_object_by_id(object_id)
            handle = self._view_handles.get(object_id)
            if (type(weapon) is not WeaponInstance or handle is None
                    or weapon.current.obj_type in shield_names):
                continue
            for two_handed in (False, True):
                try:
                    _action, _weapon, prepared, _distance, _reach = self._melee_strike_preflight(
                        candidate, player, target_id, evidence, motion,
                        charge=charge, weapon_id=object_id, two_handed=two_handed)
                except (ArenaBrowserRequestError, TypeError, ValueError) as exc:
                    if refusal_reasons is not None:
                        refusal_reasons.append(str(exc))
                    continue
                options.append({"handle": handle, "name": weapon.name or weapon.current.obj_type,
                    "type": weapon.current.obj_type, "hand": hand,
                    "grip": "two-handed" if two_handed else "one-handed",
                    **({"motion": motion, "two_handed": two_handed}
                       if charge else {}),
                    "damage_die_sides": _melee_damage_die_sides(weapon, motion),
                    "duration_seconds": prepared.end_time - prepared.start_time,
                    "strategy_limits": _strategy_preview_limits(
                        _armed_combat_strategy_limits(player, weapon),
                        prepared.end_time - prepared.start_time)})
        return options

    def _shield_bash_options(self, candidate, player, target_id, evidence):
        options = []
        for hand, shield_id in sorted(player.shielded_with(candidate.universe).items()):
            shield = candidate.universe.get_object_by_id(shield_id)
            handle = self._view_handles.get(shield_id)
            if handle is None or shield is None:
                continue
            for motion in shield.get_melee_types():
                try:
                    _action, _weapon, prepared, _distance, _reach = self._melee_strike_preflight(
                        candidate, player, target_id, evidence, motion,
                        weapon_id=shield_id, shield_bash=True)
                except (ArenaBrowserRequestError, TypeError, ValueError):
                    continue
                options.append({"handle": handle, "name": shield.name or shield.current.obj_type,
                    "type": shield.current.obj_type, "hand": hand, "motion": motion,
                    "damage_die_sides": _melee_damage_die_sides(shield, motion),
                    "duration_seconds": prepared.end_time - prepared.start_time,
                    "strategy_limits": _strategy_preview_limits(
                        _armed_combat_strategy_limits(player, shield),
                        prepared.end_time - prepared.start_time)})
        return options

    def _object_strike_weapon_options(self, candidate, player, object_id, evidence, motion,
                                      two_handed=False):
        from weapon import WeaponInstance
        shield_names = set(candidate.universe.library.weapon_dictionary
                           .get_objects_in_category('Shields'))
        options = []
        for hand, weapon_id in sorted(player.current.body_parts.items()):
            if hand not in ('left hand','right hand') or weapon_id is None:
                continue
            weapon = candidate.universe.get_object_by_id(weapon_id)
            handle = self._view_handles.get(weapon_id)
            if (type(weapon) is not WeaponInstance or handle is None
                    or weapon.current.obj_type in shield_names):
                continue
            try:
                _action, prepared, _distance, _reach = self._object_strike_preflight(
                    candidate, player, object_id, evidence, motion, weapon_id=weapon_id,
                    two_handed=two_handed)
            except (ArenaBrowserRequestError, TypeError, ValueError):
                continue
            options.append({"handle": handle, "name": weapon.name or weapon.current.obj_type,
                "type": weapon.current.obj_type, "hand": hand,
                "damage_die_sides": _melee_damage_die_sides(weapon, motion),
                "duration_seconds": prepared.end_time - prepared.start_time,
                "strategy_limits": _strategy_preview_limits(
                    _armed_combat_strategy_limits(player, weapon),
                    prepared.end_time - prepared.start_time)})
        return options

    @staticmethod
    def _player_melee_action(candidate, player):
        """Find the latest accepted native player MeleeStrike from Encounter state."""
        event_by_id = dict(candidate.universe.event_history)
        committed_ids = set(candidate.encounter.pending_action_list)
        committed_ids.update(candidate.encounter.finished_action_list)
        committed_ids.update(candidate.encounter.cancelled_action_list)
        choice_action_ids = set()
        for accepted in candidate.encounter._choice_book._choices.values():
            if accepted.view.state not in ("accepted", "executing", "finished"):
                continue
            choice_action_ids.update(accepted.view.action_ids)
            for member in accepted.members:
                if type(member.action) is MeleeStrike:
                    event_by_id[member.action.id] = member.action
        actions = [action for action in event_by_id.values()
                   if type(action) is MeleeStrike and action.actor_id == player.id
                   and action.id in committed_ids | choice_action_ids]
        return max(actions, key=lambda action: (action.start_time, action.id), default=None)

    @staticmethod
    def _melee_action_pending(candidate, action):
        if action is None:
            return False
        if action.id in candidate.encounter.pending_action_list:
            return True
        return (action.end_time > candidate.encounter.time and any(
            action.id in choice.view.action_ids
            and choice.view.state in ("accepted", "executing")
            for choice in candidate.encounter._choice_book._choices.values()))

    def _melee_action_view(self, candidate, player):
        action = self._player_melee_action(candidate, player)
        if action is None:
            return None
        target_name = None
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        if ledger is not None:
            evidence = next((row for row in ledger.current
                             if row.entity_id == action.target_id), None)
            if evidence is not None:
                target_name = self._display_names.get(evidence.entity_id, evidence.name)
        if self._melee_action_pending(candidate, action):
            duration = action.end_time - action.start_time
            return {"name": action.event_type.title(), "status": "executing",
                    "outcome": None, "duration_seconds": duration,
                    "seconds_remaining": max(0, math.ceil(action.end_time - candidate.encounter.time)),
                    "end_time": action.end_time, "target_name": target_name,
                    "reach_meters": action.reach}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name": action.event_type.title(), "status": "cancelled",
                    "outcome": None, "duration_seconds": action.end_time - action.start_time,
                    "seconds_remaining": 0, "end_time": action.end_time,
                    "target_name": target_name, "reach_meters": action.reach}
        try:
            record = candidate.encounter.inspect_committed(
                int(math.ceil(action.end_time))).action(action.id)
        except (ValueError, KeyError, AttributeError):
            return {"name": action.event_type.title(), "status": "completed",
                    "outcome": "unavailable", "duration_seconds": action.end_time - action.start_time,
                    "seconds_remaining": 0, "target_name": target_name}
        distance = dict(record.facts.metadata).get("distance")
        from action_evaluation import DamageEffect
        outcome = record.facts.outcome
        hit = outcome in ("normal", "critical", "fatal")
        damage_committed = any(type(effect) is DamageEffect and effect.amount > 0
                               for effect in record.facts.effects)
        weapon = candidate.universe.get_object_by_id(action.instrument_id)
        return {"name": action.event_type.title(), "status": "completed",
                "outcome": outcome,
                "result_label": ("hit" if hit else outcome),
                "damage_committed": damage_committed,
                "weapon_name": None if weapon is None else weapon.name,
                "duration_seconds": action.end_time - action.start_time,
                "seconds_remaining": 0, "target_name": target_name,
                "reach_meters": action.reach,
                "impact_distance_meters": distance}

    @staticmethod
    def _player_touch_action(candidate, player):
        from native_live_history import encounter_index
        encounter = candidate.encounter
        sources = encounter_index(encounter, 'arena_action_sources')
        if sources is not None:
            latest = sources.get(('touch', player.id))
            prior = None if latest is None else candidate.universe.get_event_by_id(latest[1])
            active = (member.action for record in encounter._choice_book._live_choices.values()
                      for member in record.members
                      if type(member.action) is Action and member.action.actor_id == player.id
                      and member.action.event_type == "touch")
            return max((action for action in (prior, *active) if action is not None),
                       key=lambda action: (action.start_time, action.id), default=None)
        event_by_id = dict(candidate.universe.event_history)
        committed_ids = (set(candidate.encounter.pending_action_list)
                         | set(candidate.encounter.finished_action_list)
                         | set(candidate.encounter.cancelled_action_list))
        for choice in candidate.encounter._choice_book._choices.values():
            if choice.view.state not in ("accepted", "executing", "finished"):
                continue
            committed_ids.update(choice.view.action_ids)
            for member in choice.members:
                if type(member.action) is Action and member.action.event_type == "touch":
                    event_by_id[member.action.id] = member.action
        actions = [event for event in event_by_id.values()
                   if type(event) is Action and event.event_type == "touch"
                   and event.actor_id == player.id and event.id in committed_ids]
        return max(actions, key=lambda action: (action.start_time, action.id), default=None)

    @staticmethod
    def _player_trip_contact_action(candidate, player, target):
        from physical_contact import trip_contact_kind
        from native_live_history import encounter_index
        sources = encounter_index(candidate.encounter, 'arena_action_sources')
        if sources is not None:
            prior = sources.get(('trip', player.id, target.id))
            return (None if prior is None
                    else candidate.universe.get_event_by_id(prior[1]))
        actions = [event for event in candidate.universe.event_history.values()
                   if type(event) in (Action, MeleeStrike) and event.actor_id == player.id
                   and event.target_id == target.id
                   and trip_contact_kind(candidate.encounter,event.id,player.id,target.id) is not None]
        return max(actions,key=lambda action:(action.end_time,action.id),default=None)

    def _touch_action_view(self, candidate, player):
        action = self._player_touch_action(candidate, player)
        if action is None:
            return None
        if self._melee_action_pending(candidate, action):
            return {"name": "Touch", "status": "executing", "outcome": None,
                    "seconds_remaining": max(0, math.ceil(action.end_time-candidate.encounter.time)),
                    "end_time": action.end_time}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name": "Touch", "status": "cancelled", "outcome": None,
                    "seconds_remaining": 0, "end_time": action.end_time}
        try:
            record = candidate.encounter.inspect_committed(
                int(math.ceil(action.end_time))).action(action.id)
        except (ValueError, KeyError, AttributeError):
            return {"name": "Touch", "status": "completed", "outcome": "unavailable",
                    "seconds_remaining": 0, "end_time": action.end_time}
        return {"name": "Touch", "status": "completed", "outcome": record.facts.outcome,
                "seconds_remaining": 0, "end_time": action.end_time}

    @staticmethod
    def _grappling_action_view(candidate, player):
        event_by_id = dict(candidate.universe.event_history)
        accepted = (set(candidate.encounter.pending_action_list)
                    | set(candidate.encounter.finished_action_list)
                    | set(candidate.encounter.cancelled_action_list))
        active_choices = set()
        prepared_ends = {}
        for choice in candidate.encounter._choice_book._choices.values():
            if choice.view.state not in ("accepted", "executing", "finished"):
                continue
            for member, packet in zip(choice.members, choice.prepared):
                if type(member.action) is Action:
                    event_by_id[member.action.id] = member.action
                    accepted.add(member.action.id)
                    prepared_ends[member.action.id] = packet.end_time
                    if choice.view.state in ("accepted", "executing"):
                        active_choices.add(member.action.id)
        actions = [event_by_id.get(action_id) for action_id in accepted]
        actions = [action for action in actions if type(action) is Action
                   and action.actor_id == player.id and action.event_type in
                   ("grab", "grab object", "wrest", "break hold", "release grip", "grapple", "grapple escape", "takedown", "reverse", "pin", "trip", "bull rush", "overrun", "end-run")]
        action = max(actions, key=lambda row: (row.start_time, row.end_time, row.id), default=None)
        if action is None:
            return None
        label = {"grab":"Grab", "grab object":"Grab held Object", "wrest":"Wrest", "hold":"Hold", "break hold":"Break hold", "release grip":"Release grip",
                 "grapple":"Grapple", "grapple escape":"Grapple Escape",
                 "takedown":"Takedown", "reverse":"Reverse", "pin":"Pin", "trip":"Trip", "bull rush":"Bull Rush", "overrun":"Overrun", "end-run":"End Run"}[action.event_type]
        if action.id in candidate.encounter.pending_action_list or action.id in active_choices:
            action_end = prepared_ends.get(action.id, action.end_time)
            return {"name":label,"status":"executing","outcome":None,
                    "seconds_remaining":max(0,math.ceil(action_end-candidate.encounter.time)),
                    "end_time":action_end}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name":label,"status":"cancelled","outcome":None,
                    "seconds_remaining":0,"end_time":action.end_time}
        try:
            record = candidate.encounter.inspect_committed(int(action.end_time)).action(action.id)
        except (ValueError, KeyError, AttributeError):
            return {"name":label,"status":"completed","outcome":"unavailable","seconds_remaining":0,
                    "end_time":action.end_time}
        return {"name":label,"status":"completed","outcome":record.facts.outcome,
                "seconds_remaining":0,"end_time":action.end_time}

    @staticmethod
    def _player_feint_action(candidate, player):
        event_by_id = dict(candidate.universe.event_history)
        committed_ids = (set(candidate.encounter.pending_action_list)
                         | set(candidate.encounter.finished_action_list)
                         | set(candidate.encounter.cancelled_action_list))
        for choice in candidate.encounter._choice_book._choices.values():
            if choice.view.state not in ("accepted", "executing", "finished"):
                continue
            committed_ids.update(choice.view.action_ids)
            for member in choice.members:
                if type(member.action) is Action and member.action.event_type == "feint":
                    event_by_id[member.action.id] = member.action
        actions = [event for event in event_by_id.values()
                   if type(event) is Action and event.event_type == "feint"
                   and event.actor_id == player.id and event.id in committed_ids]
        return max(actions, key=lambda action: (action.start_time, action.id), default=None)

    def _player_base_action(self, candidate, player, event_type):
        encounter = candidate.encounter
        signature = (id(encounter), player.id, encounter.time,
                     len(candidate.universe.event_history),
                     len(encounter._choice_book._choices),
                     len(encounter.pending_action_list),
                     len(encounter.finished_action_list),
                     len(encounter.cancelled_action_list))
        if (self._base_action_lookup_identity != id(encounter)
                or self._base_action_lookup_signature != signature):
            self._base_action_lookup_identity = id(encounter)
            self._base_action_lookup_signature = signature
            self._base_action_lookup_cache = {}
        if event_type in self._base_action_lookup_cache:
            return self._base_action_lookup_cache[event_type]
        result = self._lookup_player_base_action(candidate, player, event_type)
        self._base_action_lookup_cache[event_type] = result
        return result

    @staticmethod
    def _lookup_player_base_action(candidate, player, event_type):
        from activities import ReadyPreparationAction, DelayAction
        encounter = candidate.encounter
        event_by_id=dict(candidate.universe.event_history)
        ids=(set(encounter.pending_action_list)|set(encounter.finished_action_list)
             |set(encounter.cancelled_action_list))
        for choice in encounter._choice_book._choices.values():
            if choice.view.state not in ("accepted","executing","finished"):continue
            ids.update(choice.view.action_ids)
            for member in choice.members:
                if type(member.action) in (Action,ReadyPreparationAction,DelayAction) and member.action.event_type==event_type:
                    event_by_id[member.action.id]=member.action
        rows=[event for event in event_by_id.values() if type(event) in (Action,ReadyPreparationAction,DelayAction)
            and event.actor_id==player.id and event.event_type==event_type and event.id in ids]
        return max(rows,key=lambda action:(action.start_time,action.id),default=None)

    def _named_base_action_view(self, candidate, player, event_type, label):
        from action_evaluation import ActionProposal
        action=self._player_base_action(candidate,player,event_type)
        if action is None:return None
        if GeneratedArenaSession._melee_action_pending(candidate,action):
            return {"name":label,"status":"executing","outcome":None,
                "seconds_remaining":max(0,math.ceil(action.end_time-candidate.encounter.time))}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name":label,"status":"cancelled","outcome":None,"seconds_remaining":0}
        receipt_row = self._diagnostic_action_row_unlocked(candidate, action.id)
        if receipt_row is not None:
            outcome = receipt_row["outcome"]
            metadata = dict(receipt_row["native_facts"])
        else:
            try:
                receipt=candidate.encounter.inspect_committed(
                    int(math.ceil(action.end_time))).action(action.id)
            except (ValueError,KeyError,AttributeError):
                return {"name":label,"status":"completed","outcome":"unavailable","seconds_remaining":0}
            outcome = receipt.facts.outcome
            metadata = dict(receipt.facts.metadata)
        result={"name":label,"status":"completed","outcome":outcome,"seconds_remaining":0}
        if event_type=='disarm':
            result.update({"margin":metadata.get('margin'),
                "maximum_landing_hexes":metadata.get('maximum_landing_hexes')})
        return result

    def _feint_action_view(self, candidate, player):
        action = self._player_feint_action(candidate, player)
        if action is None:
            return None
        if self._melee_action_pending(candidate, action):
            return {"name": "Feint", "status": "executing", "outcome": None,
                    "seconds_remaining": max(0, math.ceil(action.end_time-candidate.encounter.time))}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name": "Feint", "status": "cancelled", "outcome": None,
                    "seconds_remaining": 0}
        try:
            record = candidate.encounter.inspect_committed(
                int(math.ceil(action.end_time))).action(action.id)
        except (ValueError, KeyError, AttributeError):
            return {"name": "Feint", "status": "completed", "outcome": "unavailable",
                    "seconds_remaining": 0}
        return {"name": "Feint", "status": "completed", "outcome": record.facts.outcome,
                "seconds_remaining": 0}

    @staticmethod
    def _available_feint_source(candidate, player, target_id):
        from action_evaluation import ActionProposal
        from native_live_history import encounter_index
        sources = encounter_index(candidate.encounter, 'arena_action_sources')
        if sources is not None:
            prior = sources.get(('feint', player.id, target_id))
            if prior is None:
                return None
            end, identity, outcome = prior
            latest = sources.get(('choice_start', player.id))
            if latest is not None and latest[0] >= end:
                return None
            if any(member.action.actor_id == player.id and member.action.id != identity
                   and member.action.start_time >= end
                   for record in candidate.encounter._choice_book._live_choices.values()
                   for member in record.members):
                return None
            source = candidate.universe.get_event_by_id(identity)
            return (identity if source is not None
                    and type(source.resolution) is ActionProposal
                    and source.resolution.outcome == outcome else None)
        rows = []
        for event in candidate.universe.event_history.values():
            if (type(event) is not Action or event.event_type != "feint"
                    or event.actor_id != player.id or event.target_id != target_id
                    or event.id not in candidate.encounter.finished_action_list
                    or type(event.resolution) is not ActionProposal
                    or event.resolution.outcome != "success"):
                continue
            rows.append(event)
        if not rows:
            return None
        source = max(rows, key=lambda action: (action.end_time, action.id))
        for choice in candidate.encounter._choice_book._choices.values():
            if choice.view.state not in ("accepted", "executing", "finished"):
                continue
            for member in choice.members:
                action = member.action
                if (action.actor_id == player.id and action.id != source.id
                        and action.start_time >= source.end_time):
                    return None
        return source.id

    @staticmethod
    def _opponent_melee_action(candidate, opponent):
        return GeneratedArenaSession._latest_melee_action(candidate, opponent)

    @staticmethod
    def _all_melee_actions(candidate):
        event_by_id = dict(candidate.universe.event_history)
        committed_ids = set(candidate.encounter.pending_action_list)
        committed_ids.update(candidate.encounter.finished_action_list)
        committed_ids.update(candidate.encounter.cancelled_action_list)
        choice_ids = set()
        for accepted in candidate.encounter._choice_book._choices.values():
            choice_ids.update(accepted.view.action_ids)
            for member in accepted.members:
                if type(member.action) is MeleeStrike:
                    event_by_id[member.action.id] = member.action
        for action_id in committed_ids:
            action = candidate.universe.get_event_by_id(action_id)
            if type(action) is MeleeStrike:
                event_by_id[action.id] = action
        return [action for action in event_by_id.values()
                if type(action) is MeleeStrike
                and action.id in committed_ids | choice_ids]

    @staticmethod
    def _latest_melee_action(candidate, actor):
        actions = [action for action in GeneratedArenaSession._all_melee_actions(candidate)
                   if action.actor_id == actor.id]
        return max(actions, key=lambda action: (action.start_time, action.id), default=None)

    def _opponent_melee_pending(self, candidate, opponent):
        return self._melee_action_pending(
            candidate, self._opponent_melee_action(candidate, opponent))

    @staticmethod
    def _all_melee_defenses(candidate):
        event_by_id = dict(candidate.universe.event_history)
        committed = (set(candidate.encounter.pending_action_list)
                     | set(candidate.encounter.finished_action_list)
                     | set(candidate.encounter.cancelled_action_list))
        choice_ids = set()
        for record in candidate.encounter._choice_book._choices.values():
            if record.view.state not in ("accepted", "executing", "finished"):
                continue
            choice_ids.update(record.view.action_ids)
            for member in record.members:
                if type(member.action) is MeleeDefense:
                    event_by_id[member.action.id] = member.action
        for action_id in committed:
            action = candidate.universe.get_event_by_id(action_id)
            if type(action) is MeleeDefense:
                event_by_id[action.id] = action
        return [action for action in event_by_id.values()
                if type(action) is MeleeDefense and action.id in committed | choice_ids]

    @staticmethod
    def _latest_melee_defense(candidate, actor):
        actions = [action for action in GeneratedArenaSession._all_melee_defenses(candidate)
                   if action.actor_id == actor.id]
        return max(actions, key=lambda action: (action.start_time, action.id), default=None)

    @staticmethod
    def _retained_defense(candidate, actor, kind, instrument_id=None,
                          require_unarmed=False, parry_hand=None):
        encounter = candidate.encounter
        from native_live_history import encounter_index, retained_defense_users
        sources = encounter_index(encounter, 'arena_action_sources')
        if sources is not None and kind != "deflect":
            booked = {member.action.prepared_defense_action_id
                      for record in encounter._choice_book._live_choices.values()
                      for member in record.members if type(member.action) is MeleeDefense}
            ready = []
            for identity in sources.get(('ready_defense', actor.id, kind), ()):
                action = candidate.universe.get_event_by_id(identity)
                if (type(action) is MeleeDefense and action.ready_at is not None
                        and action.ready_at <= encounter.time and identity not in booked
                        and not retained_defense_users(candidate.universe, identity)
                        and (instrument_id is None or action.instrument_id == instrument_id)
                        and (not require_unarmed or action.instrument_id is None)
                        and (parry_hand is None or action.parry_hand == parry_hand)):
                    ready.append(action)
            return max(ready, key=lambda action: (action.ready_at, action.start_time, action.id),
                       default=None)
        used = {action.prepared_defense_action_id
                for action in GeneratedArenaSession._all_melee_defenses(candidate)
                if action.prepared_defense_action_id is not None}
        if kind == "deflect":
            used.update(GeneratedArenaSession._spent_deflect_sources(candidate))
        ready = []
        for action in GeneratedArenaSession._all_melee_defenses(candidate):
            if (action.actor_id != actor.id or action.kind != kind
                    or action.target_action_id is not None
                    or (instrument_id is not None and action.instrument_id != instrument_id)
                    or (require_unarmed and action.instrument_id is not None)
                    or (parry_hand is not None and getattr(action, "parry_hand", None) != parry_hand)
                    or action.id in used or action.id not in encounter.finished_action_list
                    or action.ready_at is None or action.ready_at > encounter.time):
                continue
            try:
                result = encounter.inspect_committed(math.ceil(action.end_time)).action(action.id)
            except (ValueError, KeyError, AttributeError):
                continue
            if result.facts.outcome == "ready":
                ready.append(action)
        return max(ready, key=lambda action: (action.ready_at, action.start_time, action.id),
                   default=None)

    @staticmethod
    def _spent_deflect_sources(candidate):
        spent = set()
        registry = candidate.universe.object_registry
        for obj in registry.object_instances.values():
            flight = object.__getattribute__(obj, "__dict__").get("_projectile_flight")
            for receipt in getattr(flight, "collision_receipts", ()):
                if (type(receipt) is tuple and len(receipt) >= 3
                        and receipt[0] == "deflect" and type(receipt[2]) is str):
                    spent.add(receipt[2])
        return spent

    @staticmethod
    def _visible_incoming_strike(candidate, defender, attacker, ledger):
        """Resolve one currently observed, still-pending native strike."""
        encounter = candidate.encounter
        evidence = None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == attacker.id), None)
        if (ledger is None or ledger.observer_id != defender.id
                or evidence is None or evidence.category != "being"
                or evidence.present_state != "present" or evidence.time != encounter.time
                or evidence.position is None or not encounter.is_aware(defender.id, attacker.id)):
            return None
        visible_after = [action for identity in encounter.pending_action_list
                         if type(action := candidate.universe.get_event_by_id(identity)) is MeleeStrike
                         and action.actor_id == attacker.id and action.target_id == defender.id
                         and action.start_time < encounter.time
                         and evidence.time >= action.start_time + 1]
        return min(visible_after, key=lambda action: (action.end_time, action.start_time, action.id),
                   default=None)

    @staticmethod
    def _melee_defense_pending(candidate, action):
        return GeneratedArenaSession._melee_action_pending(candidate, action)

    def _defense_action_view(self, candidate, actor):
        action = self._latest_melee_defense(candidate, actor)
        if action is None:
            return None
        name = action.kind.title()
        encounter = candidate.encounter
        pending = self._melee_defense_pending(candidate, action)
        accepted = None
        for record in encounter._choice_book._choices.values():
            if action.id in record.view.action_ids and record.view.state == "accepted":
                accepted = next((packet for member, packet in
                                 zip(record.members, record.prepared)
                                 if member.action.id == action.id), None)
                break
        if accepted is not None:
            end_time = accepted.end_time
            ready_at = dict(accepted.initialization).get("ready_at")
            status = "accepted"
        else:
            end_time = action.end_time
            ready_at = action.ready_at
            status = ("preparing" if ready_at is not None and encounter.time < ready_at else
                      "committed") if pending else "completed"
        remaining = max(0, math.ceil(end_time - encounter.time))
        if pending or accepted is not None:
            return {"name": name, "status": status, "outcome": None,
                    "duration_seconds": end_time - action.start_time,
                    "seconds_remaining": remaining,
                    "preparation_ready_at": ready_at}
        if action.id in encounter.cancelled_action_list:
            return {"name": name, "status": "cancelled", "outcome": None,
                    "duration_seconds": end_time - action.start_time,
                    "seconds_remaining": 0, "preparation_ready_at": ready_at}
        if action.kind == "deflect":
            spent_receipt = next((receipt for obj in
                candidate.universe.object_registry.object_instances.values()
                for receipt in getattr(object.__getattribute__(obj, "__dict__")
                    .get("_projectile_flight"), "collision_receipts", ())
                if type(receipt) is tuple and len(receipt) >= 3
                and receipt[0] == "deflect" and receipt[2] == action.id), None)
            if spent_receipt is not None:
                return {"name": name, "status": "completed",
                        "outcome": spent_receipt[1],
                        "duration_seconds": end_time - action.start_time,
                        "seconds_remaining": 0,
                        "preparation_ready_at": ready_at}
        try:
            result = encounter.inspect_committed(int(math.ceil(end_time))).action(action.id)
        except (ValueError, KeyError, AttributeError):
            return {"name": name, "status": "completed", "outcome": "unavailable",
                    "duration_seconds": end_time - action.start_time,
                    "seconds_remaining": 0, "preparation_ready_at": ready_at}
        if result.facts.outcome == "ready" and self._retained_defense(candidate, actor, action.kind) is action:
            return {"name": name, "status": "ready", "outcome": None,
                    "duration_seconds": end_time - action.start_time,
                    "seconds_remaining": 0, "preparation_ready_at": ready_at}
        return {"name": name, "status": "completed", "outcome": result.facts.outcome,
                "duration_seconds": end_time - action.start_time,
                "seconds_remaining": 0, "preparation_ready_at": ready_at}

    def _strategy_for_participant(self, index):
        if type(index) is not int or index not in (0, 1):
            raise ValueError("Arena participant index must be 0 or 1")
        return self._arena_strategies[index]

    def _autonomous_participant_indices(self):
        if self._encounter_mode == "arena_vs_arena":
            return (0, 1)
        if self._authored_scenario_id == "physical-projectile-deflect-demo":
            return (1,)
        return (1,) if self._opponent_strategy != "none" else ()

    def _opponent_defense_action_view(self, candidate, opponent, player):
        action = self._latest_melee_defense(candidate, opponent)
        # A target-free retained defense is the opponent's private plan; the
        # Arena player projection never exposes that decision or its source ID.
        if action is None or action.target_id != player.id:
            return None
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        evidence = None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == opponent.id), None)
        if (evidence is None or evidence.category != "being"
                or evidence.present_state != "present"
                or evidence.time < action.start_time + 1
                or not candidate.encounter.is_aware(player.id, opponent.id)):
            return None
        view = self._defense_action_view(candidate, opponent)
        if action.target_id == player.id:
            view["target_name"] = self._display_names.get(player.id, player.name)
        return view

    def _opponent_defense_decision(self, candidate, actor_index=1):
        actor = candidate.participants[actor_index].native.being
        target = candidate.participants[1-actor_index].native.being
        if self._strategy_for_participant(actor_index) != "defense_only":
            return {"kind": "none", "reason": "strategy_disabled"}
        encounter = candidate.encounter
        if (not encounter.initiated or encounter.progression_mode != "transactional"
                or not encounter.arena_activation_enabled):
            return {"kind": "none", "reason": "encounter_not_activated"}
        opponent = actor
        player = target
        ledger = object.__getattribute__(opponent, "__dict__").get("_arena_perception_ledger")
        evidence = None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == player.id), None)
        if (evidence is None or evidence.category != "being"
                or evidence.present_state != "present" or evidence.time != encounter.time
                or evidence.position is None or not encounter.is_aware(opponent.id, player.id)):
            return {"kind": "none", "reason": "opponent_has_no_current_awareness_evidence"}
        if opponent.get_hit_points() <= 0 or opponent.is_helpless():
            return {"kind": "none", "reason": "opponent_unable_to_defend"}
        if encounter._choice_book.actor_planned_now(opponent.id):
            return {"kind": "none", "reason": "opponent_action_already_pending"}
        current_defense = self._latest_melee_defense(candidate, opponent)
        if self._melee_defense_pending(candidate, current_defense):
            return {"kind": "none", "reason": "opponent_defense_already_pending"}
        strike = self._visible_incoming_strike(candidate, opponent, player, ledger)
        retained = self._retained_defense(candidate, opponent, "dodge")
        # Prefer a legal shield Block only when the opponent's actual native
        # equipment supplies one and its adopted timing reaches this strike.
        if strike is not None:
            for shield_id in sorted(opponent.shielded_with(candidate.universe).values()):
                defense = MeleeDefense(encounter, opponent.id, player.id,
                                       kind="block", target_action_id=strike.id,
                                       weapon_id=shield_id)
                try:
                    prepared = encounter.prepare_action(defense)
                except (TypeError, ValueError, RuntimeError):
                    continue
                return {"kind": "defend", "reason": "observed_strike_native_block",
                        "strike": strike, "action": defense, "prepared": prepared}
        if retained is not None:
            if strike is None:
                return {"kind": "none", "reason": "retaining_ready_native_dodge"}
            defense = MeleeDefense(encounter, opponent.id, player.id,
                kind="dodge", target_action_id=strike.id,
                prepared_defense_action_id=retained.id)
            try:
                prepared = encounter.prepare_action(defense)
            except (TypeError, ValueError, RuntimeError) as exc:
                return {"kind": "none", "reason": "retained_dodge_not_eligible:" + str(exc)}
            return {"kind": "defend", "reason": "observed_strike_retained_native_dodge",
                    "strike": strike, "action": defense, "prepared": prepared}
        from strategy import Strategy
        try:
            pool = MeleeDefense.dodge_strategy_pool(opponent, candidate.universe)
            defense = MeleeDefense(encounter, opponent.id, kind="dodge",
                                   strategy=Strategy(defense=pool, timing=0))
            prepared = encounter.prepare_action(defense)
        except (TypeError, ValueError, RuntimeError) as exc:
            return {"kind": "none", "reason": "native_dodge_preparation_unavailable:" + str(exc)}
        if strike is not None and prepared.end_time > strike.end_time:
            return {"kind": "none", "reason": "native_dodge_not_ready_before_impact"}
        return {"kind": "prepare", "reason": "target_free_native_dodge_preparation",
                "strike": strike, "action": defense, "prepared": prepared}


    def _schedule_opponent_defense(self, candidate, decision):
        if decision["kind"] not in ("defend", "prepare"):
            return None
        action = decision["action"]
        encounter = candidate.encounter
        sequence = 1 + sum(row.actor_id == action.actor_id
                           for row in self._all_melee_defenses(candidate))
        action.id = f"{encounter.id}/arena-opponent-{action.kind}/{sequence}"
        try:
            prepared = encounter.prepare_action(action)
            encounter.schedule_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(
                "native opponent Dodge was not accepted; Arena state is unchanged") from exc
        self._trace.native_advance(None, None,
            f"action=opponent_defense kind={action.kind} preparation="
            f"{dict(prepared.initialization)['ready_at']-prepared.start_time:g}s")
        return action

    def _opponent_attack_preflight(self, candidate, actor_index=1):
        """Read-only attack-only eligibility from opponent-owned current state."""
        if self._strategy_for_participant(actor_index) != "attack_only":
            return False, "strategy_disabled"
        encounter = candidate.encounter
        if (not encounter.initiated or encounter.progression_mode != "transactional"
                or not encounter.arena_activation_enabled):
            return False, "encounter_not_activated"
        opponent = candidate.participants[actor_index].native.being
        player = candidate.participants[1-actor_index].native.being
        if self._opponent_melee_pending(candidate, opponent):
            return False, "opponent_melee_already_pending"
        if any(action.actor_id == opponent.id
               for action in (candidate.universe.event_history.get(action_id)
                              for action_id in encounter.pending_action_list)
               if action is not None and action.event_type != "hold"):
            return False, "opponent_action_already_pending"
        ledger = object.__getattribute__(opponent, "__dict__").get("_arena_perception_ledger")
        evidence = (None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == player.id), None))
        if (evidence is None or evidence.category != "being"
                or evidence.present_state != "present"
                or evidence.time != encounter.time or evidence.position is None
                or not encounter.is_aware(opponent.id, player.id)):
            return False, "opponent_has_no_current_awareness_evidence"
        if opponent.get_hit_points() <= 0 or opponent.is_helpless():
            return False, "opponent_unable_to_act"
        if opponent.get_fatigue_level() >= 5:
            return False, "opponent_unable_to_attack_at_current_fatigue"
        weapon_id = self._initial_ready_dagger_id(candidate, opponent)
        from weapon import WeaponInstance
        weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
        if (type(weapon) is not WeaponInstance or weapon.id not in opponent.weapons
                or weapon.id not in opponent.armed_with(candidate.universe).values()
                or weapon.parent_container_id != opponent.id or weapon.get_position() is not None
                or weapon.current.obj_type != "Dagger"
                or "thrust" not in weapon.get_melee_types()):
            return False, "opponent_has_no_ready_native_thrust_dagger"
        if encounter._choice_book.actor_planned_now(opponent.id):
            return False, "opponent_action_already_pending"
        if not _has_native_transactional_action_contract(MeleeStrike):
            return False, "native_melee_contract_unavailable"
        return True, "eligible"


    def _opponent_decision(self, candidate, actor_index=1):
        """Derive one attack-only choice from the opponent's current evidence."""
        if (actor_index == 1
                and self._authored_scenario_id == "physical-projectile-deflect-demo"):
            encounter = candidate.encounter
            if (not encounter.initiated or encounter.progression_mode != "transactional"
                    or not encounter.arena_activation_enabled):
                return {"kind": "none", "reason": "encounter_not_activated"}
            opponent = candidate.participants[1].native.being
            player = candidate.participants[0].native.being
            pending_opponent_choice = any(
                record.view.state in ("accepted", "executing")
                and any(member.action.actor_id == opponent.id
                        for member in record.members)
                for record in encounter._choice_book._choices.values())
            if pending_opponent_choice:
                return {"kind": "none", "reason": "opponent_action_already_pending"}
            from arena_authored_deflect_scenario import weapon_source
            from weapon import WeaponInstance
            dagger = next((candidate.universe.get_object_by_id(identity)
                for identity in opponent.weapons
                if weapon_source(candidate.universe.get_object_by_id(identity)) is not None), None)
            if (type(dagger) is not WeaponInstance or dagger.current.obj_type != "Dagger"
                    or dagger.parent_container_id != opponent.id
                    or dagger.id not in opponent.possessions
                    or dagger.id not in opponent.current.body_parts.values()):
                return {"kind": "none", "reason": "practice_throw_already_launched"}
            ledger = object.__getattribute__(opponent, "__dict__").get(
                "_arena_perception_ledger")
            evidence = None if ledger is None else next((row for row in ledger.current
                if row.entity_id == player.id and row.category == "being"
                and row.present_state == "present" and row.time == encounter.time
                and row.position is not None), None)
            if evidence is None or not encounter.is_aware(opponent.id, player.id):
                return {"kind": "none", "reason": "opponent_has_no_current_awareness_evidence"}
            from activities import ThrowAction
            from throwing import heavy_load_throw_reference_lb
            strength = opponent.current.abilities.STR()
            try:
                action = ThrowAction(candidate.universe, opponent.id, dagger.id,
                    encounter.time,
                    heavy_load_reference_lb=heavy_load_throw_reference_lb(strength),
                    elevation_degrees=45.0, target_id=player.id)
            except (TypeError, ValueError, RuntimeError) as exc:
                return {"kind": "none", "reason": "native_practice_throw_unavailable:" + str(exc)}
            return {"kind": "attack", "reason": "native_practice_throw",
                    "action": action, "projectile": True}
        if self._strategy_for_participant(actor_index) == "defense_only":
            return self._opponent_defense_decision(candidate, actor_index)
        eligible, reason = self._opponent_attack_preflight(candidate, actor_index)
        if not eligible:
            return {"kind": "none", "reason": reason}
        encounter = candidate.encounter
        opponent = candidate.participants[actor_index].native.being
        player = candidate.participants[1-actor_index].native.being
        weapon_id = self._initial_ready_dagger_id(candidate, opponent)
        weapon = candidate.universe.get_object_by_id(weapon_id)
        reach = effective_melee_reach_meters(opponent.current, weapon.current)
        ledger = object.__getattribute__(opponent, "__dict__").get("_arena_perception_ledger")
        evidence = None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == player.id), None)
        if (evidence is None or evidence.time != encounter.time
                or evidence.present_state != "present" or evidence.position is None):
            return {"kind": "none", "reason": "opponent_has_no_current_awareness_evidence"}
        strike = MeleeStrike(encounter, opponent.id, player.id, weapon.id,
                             motion="thrust", reach=reach)
        status, _ = strike._status(encounter)
        if status == "in_reach":
            return {"kind": "attack", "reason": "native_thrust_in_reach"}
        if status == "not_facing":
            from hex_facing import nearest_facing
            origin = opponent.get_position()
            target_position = evidence.position
            heading = nearest_facing((target_position.x - origin.x,
                                      target_position.y - origin.y,
                                      target_position.z - origin.z))
            return {"kind": "face", "reason": "native_change_facing_to_observed_target",
                    "facing": heading}
        if status != "out_of_reach":
            return {"kind": "none", "reason": "native_thrust_" + str(status)}
        # Controller intent uses only the target's current observer evidence.
        # Do not let unrelated, unseen or geometryless ground Objects veto an
        # otherwise lawful approach here. Native movement validation receives
        # the complete modeled physical snapshot and remains authoritative for
        # Being occupancy, terrain and represented Object geometry.
        layout = candidate.arena_map.layout
        observed_cell = layout.cell_at_position(evidence.position)
        start = opponent.get_position()
        if observed_cell is None or start is None or layout.cell_at_position(start) is None:
            return {"kind": "none", "reason": "unplaced_participant"}
        start_cell = layout.cell_at_position(start)
        from hex_facing import nearest_facing
        recent_cells = set()
        if type(encounter.time) is int:
            for prior_boundary in range(max(1, encounter.time - 3), encounter.time):
                try:
                    prior_position = encounter.inspect_committed(prior_boundary).target(
                        opponent.id).position
                    prior_cell = layout.cell_at_position(prior_position)
                    if prior_cell is not None:
                        recent_cells.add(prior_cell)
                except (ValueError, KeyError, AttributeError):
                    continue
        options = []
        for address in layout.neighbors(observed_cell):
            if not layout.contains(address) or address in (observed_cell, start_cell):
                continue
            destination = layout.center_position(address, z=start.z)
            delta = (destination.x - start.x, destination.y - start.y,
                     destination.z - start.z)
            if not any(delta):
                continue
            heading = nearest_facing(delta)
            target_heading = nearest_facing((evidence.position.x - destination.x,
                                             evidence.position.y - destination.y,
                                             evidence.position.z - destination.z))
            heading_delta = abs(heading - target_heading)
            heading_delta = min(heading_delta, 12 - heading_delta)
            options.append((heading_delta > 1, heading_delta,
                            address in recent_cells,
                            math.dist(start.as_tuple(), destination.as_tuple()),
                            address.column, address.row, address, destination))
        if not options:
            return {"kind": "none", "reason": "no_lawful_in_map_approach_destination"}
        # Native position history supplies a short anti-reversal tie-break so
        # a one-boundary destination is not alternated endlessly. It adds no
        # controller state and makes no collision or pathfinding claim.
        _, _, _, _, _, _, address, destination = min(options)
        return {"kind": "move", "reason": "native_turn_and_move_approach",
                "address": address, "destination": destination,
                "alternatives": tuple(options)}

    @staticmethod
    def _resolve_shared_movement_destinations(decisions):
        """Resolve duplicate AI destinations from the common pre-movement snapshot."""
        movers = [(index, row) for index, row in sorted(decisions.items())
                  if row.get("kind") == "move"]
        if len(movers) != 2 or movers[0][1]["address"] != movers[1][1]["address"]:
            return
        import itertools
        options = [tuple(row.get("alternatives", ())) for _, row in movers]
        compatible = [(left, right) for left, right in itertools.product(*options)
                      if left[-2] != right[-2]]
        if not compatible:
            for _, row in movers:
                row["kind"] = "none"
                row["reason"] = "no_noncontending_common_snapshot_destination"
            return
        left, right = min(compatible, key=lambda pair: (
            tuple(sum(item[position] for item in pair) for position in range(6)),
            tuple(sorted((item[-2].column, item[-2].row) for item in pair)),
            tuple((item[-2].column, item[-2].row) for item in pair)))
        for (_, row), option in zip(movers, (left, right)):
            row["address"], row["destination"] = option[-2], option[-1]


    def _schedule_opponent_attack(self, candidate, actor_index=1, decision=None):
        decision = self._opponent_decision(candidate, actor_index) if decision is None else decision
        self._opponent_attack_refusal = decision["reason"]
        if decision["kind"] != "attack":
            return None
        encounter = candidate.encounter
        opponent = candidate.participants[actor_index].native.being
        player = candidate.participants[1-actor_index].native.being
        from activities import ThrowAction
        if type(decision.get("action")) is ThrowAction:
            action = decision["action"]
            sequence = 1 + sum(type(event) is ThrowAction
                and event.actor_id == opponent.id
                and event.id.startswith(f"{encounter.id}/arena-deflect-practice-throw/")
                for event in candidate.universe.event_history.values())
            action.id = (f"{encounter.id}/arena-deflect-practice-throw/"
                         f"{sequence}")
            try:
                encounter.prepare_action(action)
                encounter.schedule_action(action)
            except Exception as exc:
                self._opponent_attack_refusal = "native_scheduler_refused"
                raise ArenaBrowserRequestError(
                    "native Deflect practice Throw was not accepted; Arena state is unchanged") from exc
            self._opponent_attack_refusal = "scheduled"
            self._trace.native_advance(None, None,
                f"action=opponent_throw kind=dagger duration={action.end_time-action.start_time:g}s")
            return action
        weapon_id = self._initial_ready_dagger_id(candidate, opponent)
        weapon = candidate.universe.get_object_by_id(weapon_id)
        reach = effective_melee_reach_meters(opponent.current, weapon.current)
        action = MeleeStrike(encounter, opponent.id, player.id, weapon.id,
                             motion="thrust", reach=reach)
        # Event IDs are part of native Choice history. A stable encounter-local
        # name keeps a future AI declaration reproducible after save/restore.
        sequence = 1 + sum(action.actor_id == opponent.id
                           for action in self._all_melee_actions(candidate))
        action.id = f"{encounter.id}/arena-controller-{actor_index}-thrust/{sequence}"
        try:
            encounter.prepare_action(action)
            encounter.schedule_action(action)
        except ValueError as exc:
            # Arena control is best-effort. A combatant that can no longer
            # participate is a native refusal, not a failed Encounter
            # interval or a reason to roll back previously committed history.
            if str(exc) == 'combatants must be able to participate':
                self._opponent_attack_refusal = "native_combatant_unavailable"
                return None
            self._opponent_attack_refusal = "native_scheduler_refused"
            raise ArenaBrowserRequestError(
                "native opponent Dagger strike was not accepted; Arena state is unchanged") from exc
        except Exception as exc:
            self._opponent_attack_refusal = "native_scheduler_refused"
            raise ArenaBrowserRequestError(
                "native opponent Dagger strike was not accepted; Arena state is unchanged") from exc
        self._opponent_attack_refusal = "scheduled"
        self._trace.native_advance(None, None,
            f"action=opponent_melee_strike motion=thrust duration={action.end_time-action.start_time:g}s")
        return action

    def _schedule_opponent_facing(self, candidate, actor_index, decision):
        """Use the native in-situ Action to turn toward currently observed prey."""
        if decision.get("kind") != "face":
            return None
        encounter = candidate.encounter
        actor = candidate.participants[actor_index].native.being
        action = Action(candidate.universe, encounter.time, encounter.time + 1,
                        "change facing", actor.id, None, None)
        action.new_facing = decision["facing"]
        sequence = 1 + sum(getattr(event, "actor_id", None) == actor.id
            and getattr(event, "event_type", None) == "change facing"
            and type(getattr(event, "id", None)) is str
            and event.id.startswith(f"{encounter.id}/arena-controller-{actor_index}-face/")
            for event in candidate.universe.event_history.values())
        action.id = f"{encounter.id}/arena-controller-{actor_index}-face/{sequence}"
        try:
            encounter.prepare_action(action)
            encounter.schedule_action(action)
        except Exception as exc:
            self._opponent_attack_refusal = "native_facing_action_refused"
            raise ArenaBrowserRequestError(
                "native autonomous Change facing was not accepted; Arena state is unchanged") from exc
        self._trace.native_advance(None, None,
            f"action=opponent_change_facing heading={decision['facing']} duration=1s")
        self._opponent_attack_refusal = "facing"
        return action


    def _opponent_melee_action_view(self, candidate, opponent, player):
        action = self._opponent_melee_action(candidate, opponent)
        if action is None:
            return None
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        actor_evidence = (None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == opponent.id), None))
        # Revision 61 timing: an Action declaration is not knowable in its
        # declaration second. Revision 65's current observer evidence supports
        # presentation beginning at the next native second.
        if (actor_evidence is None or actor_evidence.category != "being"
                or actor_evidence.present_state != "present"
                or actor_evidence.time < action.start_time + 1
                or not candidate.encounter.is_aware(player.id, opponent.id)):
            return None
        if self._melee_action_pending(candidate, action):
            return {"name": action.event_type.title(), "status": "executing",
                    "target_name": (self._display_names.get(player.id, player.name)
                        if action.target_id == player.id else None),
                    "outcome": None,
                    "duration_seconds": action.end_time-action.start_time,
                    "seconds_remaining": max(0, math.ceil(action.end_time-candidate.encounter.time))}
        if action.id in candidate.encounter.cancelled_action_list:
            return {"name": action.event_type.title(), "status": "cancelled",
                    "target_name": (self._display_names.get(player.id, player.name)
                        if action.target_id == player.id else None),
                    "outcome": None,
                    "duration_seconds": action.end_time-action.start_time,
                    "seconds_remaining": 0}
        result = self._action_history_cache.get(action.id)
        if result is None:
            return {"name": action.event_type.title(), "status": "completed",
                    "target_name": (self._display_names.get(player.id, player.name)
                        if action.target_id == player.id else None),
                    "outcome": "unavailable",
                    "duration_seconds": action.end_time-action.start_time,
                    "seconds_remaining": 0}
        return {"name": action.event_type.title(), "status": "completed",
                "target_name": (self._display_names.get(player.id, player.name)
                    if action.target_id == player.id else None),
                "outcome": result.facts.outcome,
                "duration_seconds": action.end_time-action.start_time,
                "seconds_remaining": 0}

    def _touch_preflight(self, candidate, player, entity_id, evidence, supported=True,
                         allow_composition=False):
        if not supported or not _has_native_transactional_action_contract(Action):
            raise ArenaBrowserRequestError("The native one-second Touch Action contract is unavailable.")
        if evidence is None or evidence.present_state not in ("present", "ground", "carried"):
            raise ArenaBrowserRequestError("Select a currently perceived Being or Object first.")
        encounter = candidate.encounter
        target = encounter.get_being(entity_id) if type(entity_id) is str else None
        if target is not None:
            if (entity_id not in encounter.being_list or target.id == player.id
                    or evidence.category != "being"):
                raise ArenaBrowserRequestError("Touch requires an aware opposing Being.")
        else:
            target = candidate.universe.get_object_by_id(entity_id) if type(entity_id) is str else None
            from object import ObjectInstance
            if (not isinstance(target, ObjectInstance) or entity_id not in encounter.non_being_object_list
                    or evidence.category not in ("object", "weapon", "armor")):
                raise ArenaBrowserRequestError("Touch requires a perceived native Object.")
        if not encounter.is_aware(player.id, target.id):
            raise ArenaBrowserRequestError("Touch requires current observer awareness of its target.")
        if not encounter.initiated or encounter.progression_mode != "transactional":
            raise ArenaBrowserRequestError("Activate the native Encounter before choosing Touch.")
        if (not allow_composition and (encounter._choice_book.actor_planned_now(player.id)
                or self._melee_action_pending(candidate, self._player_melee_action(candidate, player))
                or self._melee_action_pending(candidate, self._player_touch_action(candidate, player)))):
            raise ArenaBrowserRequestError("The player already has an accepted Action resolving.")
        action = Action(candidate.universe, encounter.time, encounter.time + 1,
                        "touch", player.id, target.id, None)
        action.end_time = encounter.time + 1
        try:
            prepared = encounter.prepare_action(action)
        except (ValueError, TypeError, KeyError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared

    def choose_touch(self, payload, *, preview=False):
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Touch requires one currently perceived Being or Object handle")
        handle = payload["handle"]
        if type(handle) is not str:
            raise ArenaBrowserRequestError("Touch target handle must be text")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Touch")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            action, prepared = self._touch_preflight(
                candidate, player, entity_id, evidence, supported=True)
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Touch Choice was not accepted; Arena state is unchanged") from exc
            self._supersede_explicit_move_unlocked()
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=touch opposed=true duration={prepared.end_time-prepared.start_time:g}s")
            return self._view_unlocked()

    def choose_multiple_touch(self, payload):
        """Declare an ordered, recurring two-Touch program from visible target handles."""
        from action_choice import ChoiceMember
        if (type(payload) is not dict or set(payload) != {"handle", "priorities"}
                or type(payload["handle"]) is not str or type(payload["priorities"]) is not list
                or len(payload["priorities"]) != 2
                or any(type(value) is not int for value in payload["priorities"])):
            raise ArenaBrowserRequestError("Multiple Touch requires a perceived Being handle and two priority values")
        if tuple(sorted(payload["priorities"])) not in ((0, 3), (1, 2)):
            raise ArenaBrowserRequestError("Two overlapping Actions need adopted priorities (0, 3) or (1, 2)")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before declaring Multiple actions")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            if (player.get_skill_level("multi-action") or 0) <= 0:
                raise ArenaBrowserRequestError("Overlapping Actions require the player's acquired Multi-action skill")
            handle = payload["handle"]
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("Player-owned perception evidence is unavailable.")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            actions = []
            for _ in range(2):
                action, _prepared = self._touch_preflight(
                    candidate, player, entity_id, evidence, supported=True)
                actions.append(action)
            members = tuple(ChoiceMember(f"touch-{index + 1}", action,
                priority_penalty=payload["priorities"][index])
                for index, action in enumerate(actions))
            try:
                view = encounter.schedule_choice(members)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "Native Multiple Touch Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=multiple_touch components=2 choice={view.state}")
            return self._view_unlocked()

    def choose_multiple_grapple_break(self, payload):
        """Declare the adopted initial Grapple + Break-hold combination."""
        from action_choice import ChoiceMember
        if (type(payload) is not dict or set(payload) != {"handle", "actions", "priorities"}
                or type(payload["handle"]) is not str
                or type(payload["actions"]) is not list
                or type(payload["priorities"]) is not list
                or len(payload["actions"]) != 2 or len(payload["priorities"]) != 2
                or any(type(value) is not str for value in payload["actions"])
                or tuple(sorted(payload["actions"])) != ("break hold", "grapple")
                or any(type(value) is not int for value in payload["priorities"])):
            raise ArenaBrowserRequestError(
                "Multiple Grapple + Break hold requires the observed target, both ordered Actions, and two priorities.")
        if tuple(sorted(payload["priorities"])) not in ((0, 3), (1, 2)):
            raise ArenaBrowserRequestError(
                "Two overlapping Actions need adopted priorities (0, 3) or (1, 2).")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before declaring Multiple actions.")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            if (player.get_skill_level("multi-action") or 0) <= 0:
                raise ArenaBrowserRequestError("Overlapping Actions require the player's acquired Multi-action skill.")
            handle = payload["handle"]
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("Player-owned perception evidence is unavailable.")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            members = []
            for index, event_type in enumerate(payload["actions"]):
                action, _prepared = self._grappling_preflight(
                    candidate, player, entity_id, evidence, event_type)
                members.append(ChoiceMember(event_type, action,
                    priority_penalty=payload["priorities"][index]))
            try:
                view = encounter.schedule_choice(tuple(members))
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "Native Grapple + Break-hold Choice was not accepted; Arena state is unchanged.") from exc
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=multiple_grapple_break order={','.join(payload['actions'])} choice={view.state}")
            return self._view_unlocked()

    def choose_action_program(self, payload, *, preview=False):
        """Submit an ordered, one-to-four member program using native Choice validation.

        Component selectors are intentionally limited to actions with complete Arena
        preflight contracts. The browser supplies observer-owned handles, never native
        entity identifiers. Start offsets and resource allocations remain explicit.
        """
        from action_choice import ChoiceMember
        from strategy import Strategy
        if (type(payload) is not dict or set(payload) - {"components", "replace_pending", "designation"}
                or "components" not in payload
                or type(payload["components"]) is not list
                or not (1 <= len(payload["components"]) <= 4
                    or (len(payload["components"]) == 0
                        and "designation" in payload))):
            raise ArenaBrowserRequestError(
                "An Action program needs one to four ordered components, or a designation-only commit.")
        replace_pending = payload.get("replace_pending", False)
        if type(replace_pending) is not bool:
            raise ArenaBrowserRequestError("replace_pending must be a boolean.")
        allowed = {"kind", "handle", "action", "motion", "hand", "position", "unarmed",
                   "two_handed", "shield_bash", "grip_location_m", "size_points", "timing_points",
                   "value",
                   "shield_handle",
                   "weapon_handle",
                   "launcher_handle", "ammunition_handle",
                   "crew_handles",
                   "aim_mode", "aim_position", "aim_radius_m", "aim_feature_id",
                   "body_region",
                   "projectile_handle",
                   "actor_handle",
                   "coup_de_grace", "direction", "willing",
                   "deflect_polar_degrees", "deflect_azimuth_degrees",
                   "start_offset_seconds", "priority_penalty", "strategy"}
        normalized = []
        for component in payload["components"]:
            targetless = (type(component) is dict and (
                component.get("kind") in ("dodge-prepare", "delay", "run")
                or component.get("kind") == "in-situ-position"
                or component.get("kind") == "deflect"
                or component.get("kind") == "shoot"
                   and component.get("aim_mode") == "fixed"))
            if (type(component) is not dict or set(component) - allowed
                    or not {"kind"}.issubset(component)
                    or (not targetless and "handle" not in component)
                    or (targetless and component.get("handle") is not None)
                    or type(component["kind"]) is not str
                    or (not targetless and type(component["handle"]) is not str)
                    or type(component.get("start_offset_seconds", 0)) is not int
                    or component.get("start_offset_seconds", 0) < 0
                    or ("priority_penalty" in component
                        and type(component["priority_penalty"]) is not int)):
                raise ArenaBrowserRequestError("An Action program component has malformed selectors or timing.")
            strategy = component.get("strategy", {})
            if (type(strategy) is not dict
                    or set(strategy) - {"attack", "defense", "timing", "extra_damage"}
                    or any(type(value) is not int or value < 0 for value in strategy.values())):
                raise ArenaBrowserRequestError("Each component strategy uses nonnegative integer allocations.")
            if any(key in component and type(component[key]) is not bool
                   for key in ("unarmed", "two_handed", "shield_bash")):
                raise ArenaBrowserRequestError("The selected Action mode and grip selectors must be boolean.")
            if any(type(component.get(key, 0)) is not int or component.get(key, 0) < 0
                   for key in ("size_points", "timing_points")):
                raise ArenaBrowserRequestError("Shield allocations require nonnegative integers.")
            if ("coup_de_grace" in component
                    and type(component["coup_de_grace"]) is not bool):
                raise ArenaBrowserRequestError("The thrown Coup de grace selector must be boolean.")
            if (component.get("kind") == "deflect" and
                    (type(component.get("deflect_polar_degrees", 0.0)) not in (int, float)
                     or not math.isfinite(component.get("deflect_polar_degrees", 0.0))
                     or not 0 <= component.get("deflect_polar_degrees", 0.0) <= 180
                     or type(component.get("deflect_azimuth_degrees", 0.0)) not in (int, float)
                     or not math.isfinite(component.get("deflect_azimuth_degrees", 0.0))
                     or not 0 <= component.get("deflect_azimuth_degrees", 0.0) < 360)):
                raise ArenaBrowserRequestError("Deflect direction must use polar 0–180° and azimuth 0–359°.")
            normalized.append(dict(component))
        offsets = [component.get("start_offset_seconds", 0) for component in normalized]
        if offsets != sorted(offsets):
            raise ArenaBrowserRequestError("Component order must follow nondecreasing start offsets.")
        designation_request = payload.get("designation")
        if ("designation" in payload and
                (type(designation_request) is not dict
                 or set(designation_request) != {"handle", "name"}
                 or type(designation_request.get("handle")) is not str
                 or type(designation_request.get("name")) is not str)):
            raise ArenaBrowserRequestError(
                "A popup designation requires its observer handle and text value.")
        designation_value = None
        if designation_request is not None:
            raw_designation = designation_request["name"]
            designation_value = ("" if not raw_designation.strip()
                else self._validate_name(raw_designation))
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before declaring an Action program.")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("Player-owned perception evidence is unavailable.")
            designation_entity_id = None
            if designation_request is not None:
                designation_entity_id = next((key for key, value in self._view_handles.items()
                    if value == designation_request["handle"]), None)
                if designation_entity_id != player.id:
                    raise ArenaBrowserRequestError(
                        "Popup Set/Commit can change only the player's observer designation.")
            start = encounter.time
            members = []
            selected_handles = []
            for index, component in enumerate(normalized):
                actor = player
                actor_handle = component.get("actor_handle")
                if actor_handle is not None:
                    actor_id = next((key for key, value in self._view_handles.items()
                                     if value == actor_handle), None)
                    actor = next((row.native.being for row in candidate.participants
                                  if row.native.being.id == actor_id), None)
                    if (self._authored_scenario_id != "physical-rope-tug-demo"
                            or actor is None or actor.id not in encounter.being_list):
                        raise ArenaBrowserRequestError(
                            "This Action actor selector is only available to the authored Rope tug participants.")
                actor_ledger = object.__getattribute__(actor, "__dict__").get(
                    "_arena_perception_ledger")
                if actor_ledger is None or actor_ledger.observer_id != actor.id:
                    raise ArenaBrowserRequestError("Selected Action actor has no observer-owned evidence.")
                fixed_shoot = component["kind"] == "shoot" and component.get("aim_mode") == "fixed"
                entity_id = (None if component["kind"] in ("dodge-prepare", "delay", "run", "deflect", "in-situ-position") or fixed_shoot else
                    next((key for key, value in self._view_handles.items()
                          if value == component["handle"]), None))
                evidence = None if entity_id is None else next(
                    (row for row in actor_ledger.current if row.entity_id == entity_id), None)
                kind = component["kind"]
                if actor_handle is not None and kind not in ("pull", "object-contact"):
                    raise ArenaBrowserRequestError(
                        "The authored two-participant selector is limited to ordinary Object Grip and Pull Actions.")
                motion = component.get("motion")
                if kind == "stun" or kind == "subdue":
                    from activities import declare_stun, declare_subdue
                    if evidence is None or evidence.category != "being" or evidence.present_state != "present":
                        raise ArenaBrowserRequestError("Stun/Subdue requires a currently perceived present Being target.")
                    if kind == "stun":
                        action = declare_stun(candidate.universe, encounter, player.id,
                            entity_id, region=component.get("body_region"),
                            motion=motion, strategy=Strategy(**component.get("strategy", {})))
                    else:
                        weapon_id = next((key for key,value in self._view_handles.items()
                                          if value == component.get("weapon_handle")), None)
                        action = declare_subdue(candidate.universe, encounter, player.id,
                            entity_id, weapon_id, motion=motion,
                            strategy=Strategy(**component.get("strategy", {})))
                elif kind == "pull":
                    from pull_physics import unit_horizontal
                    heading = component.get("direction")
                    if type(heading) is not int or not 0 <= heading < 12:
                        raise ArenaBrowserRequestError("Pull direction must be one of the twelve represented horizontal headings.")
                    if type(component.get("willing")) is not bool:
                        raise ArenaBrowserRequestError("Pull requires the selected Being's represented willingness to be stated.")
                    angle = math.radians(heading * 30.0)
                    if actor.id != player.id and self._authored_scenario_id != "physical-rope-tug-demo":
                        raise ArenaBrowserRequestError("Only an authored two-participant Rope tug permits a second Puller.")
                    action = Action(candidate.universe, start, start + 1, "pull",
                        actor.id, entity_id, None, strategy=strategy)
                    # Pull's selector uses the native Arena heading convention:
                    # zero is north and headings advance clockwise.
                    action.pull_direction = unit_horizontal((math.sin(angle), math.cos(angle), 0.0))
                    action.pull_target_willing = component["willing"]
                    action.end_time = start + 1
                elif kind == "touch":
                    action, _ = self._touch_preflight(candidate, player, entity_id,
                        evidence, allow_composition=True)
                elif kind in ("melee", "charge") and motion in ("swing", "thrust"):
                    weapon_id = None
                    if "weapon_handle" in component:
                        if type(component["weapon_handle"]) is not str:
                            raise ArenaBrowserRequestError(
                                "Selected melee Weapon handle must be text.")
                        weapon_id = next((key for key, value in self._view_handles.items()
                                          if value == component["weapon_handle"]), None)
                        if weapon_id is None:
                            raise ArenaBrowserRequestError(
                                "Selected melee Weapon handle is not in current observer evidence.")
                    action, _, _, _, _ = self._melee_strike_preflight(
                        candidate, player, entity_id, evidence, motion,
                        charge=kind == "charge", weapon_id=weapon_id,
                        two_handed=component.get("two_handed", False),
                        shield_bash=component.get("shield_bash", False))
                elif kind == "feint" and motion in ("swing", "thrust"):
                    action, _ = self._feint_preflight(
                        candidate, player, entity_id, evidence, motion,
                        unarmed=component.get("unarmed", False),
                        body_region=component.get("body_region"))
                elif kind == "disarm" and motion in ("swing", "thrust"):
                    action, _, _ = self._disarm_preflight(candidate, player,
                        entity_id, evidence, motion, component.get("unarmed", False),
                        take_hand=component.get("hand"))
                elif kind == "object-strike" and motion in ("swing", "thrust"):
                    weapon_id = next((key for key, value in self._view_handles.items()
                                      if value == component.get("weapon_handle")), None)
                    if "weapon_handle" in component and weapon_id is None:
                        raise ArenaBrowserRequestError("Choose a currently held Weapon for this Object strike.")
                    action, _, _, _ = self._object_strike_preflight(
                        candidate, player, entity_id, evidence, motion, weapon_id=weapon_id,
                        two_handed=component.get("two_handed", False))
                elif kind == "coup-de-grace" and motion in ("swing", "thrust"):
                    action, _ = self._coup_de_grace_preflight(
                        candidate, player, entity_id, evidence, motion,
                        component.get("strategy", {}))
                elif kind == "break-weapon":
                    preflight=(self._unarmed_break_weapon_preflight if component.get("unarmed") is True
                               else self._break_weapon_preflight)
                    action, _, _ = preflight(candidate, player, entity_id, evidence)
                elif kind == "pickup":
                    from activities import PickUpAction
                    self._pickup_target_unlocked(candidate, player, entity_id, evidence)
                    action = PickUpAction(encounter, player.id, entity_id,
                        encounter.time, map_width_cells=candidate.arena_map.width_cells,
                        map_height_cells=candidate.arena_map.height_cells)
                elif kind == "throw" and type(component.get("projectile_handle")) is str:
                    action, _prepared, _projectile_id = self._throw_preflight(
                        candidate, player, entity_id, evidence,
                        component["projectile_handle"],
                        coup_de_grace=component.get("coup_de_grace", False),
                        strategy_values=component.get("strategy", {}))
                elif kind == "deflect":
                    from melee_defense import MeleeDefense
                    action = MeleeDefense(encounter, player.id, kind="deflect",
                        deflect_polar_degrees=component.get("deflect_polar_degrees", 0.0),
                        deflect_azimuth_degrees=component.get("deflect_azimuth_degrees", 0.0))
                elif kind == "shoot":
                    action, _prepared = self._shoot_preflight(candidate, player,
                        entity_id, evidence, component.get("launcher_handle"),
                        component.get("ammunition_handle"),
                        aim_mode=component.get("aim_mode", "tracked"),
                        aim_position=component.get("aim_position"),
                        aim_radius_m=component.get("aim_radius_m", .05),
                        aim_feature_id=component.get("aim_feature_id"),
                        crew_handles=component.get("crew_handles", ()),
                        coup_de_grace=component.get("coup_de_grace", False))
                elif kind == "ready-weapon":
                    from activities import ReadyWeaponAction
                    if evidence is None or evidence.category not in ("object", "weapon"):
                        raise ArenaBrowserRequestError("Ready weapon needs a currently perceived carried Weapon.")
                    hand = component.get("hand")
                    action = ReadyWeaponAction(encounter, player.id, entity_id,
                        hand, encounter.time)
                elif kind == "ready-preparation" and type(motion) is str and motion:
                    from activities import ReadyPreparationAction
                    options, reason = self._ready_preparation_options_unlocked(
                        candidate, player, entity_id, evidence)
                    if not any(row["motion"] == motion for row in options):
                        raise ArenaBrowserRequestError(reason)
                    action = ReadyPreparationAction(encounter, player.id,
                        entity_id, motion, encounter.time,
                        strategy=Strategy(**component.get("strategy", {})),
                        ammunition_id=(next((key for key, value in self._view_handles.items()
                            if value == component.get("ammunition_handle")), None)
                            if motion in ("nock", "load") else None))
                elif kind == "in-situ-position":
                    if component.get("action") not in ("change facing", "change posture"):
                        raise ArenaBrowserRequestError("In-situ position component needs Change facing or Change posture.")
                    if component.get("action") == "change facing":
                        if type(component.get("value")) is not int:
                            raise ArenaBrowserRequestError("Change facing requires a native heading number.")
                    elif component.get("value") not in ("standing", "kneeling", "crouching", "lying"):
                        raise ArenaBrowserRequestError("Change posture requires a represented posture.")
                    action = Action(candidate.universe, encounter.time, encounter.time + 1,
                        component["action"], player.id, None, None)
                    if component["action"] == "change facing":
                        action.new_facing = component["value"]
                    else:
                        action.new_posture = component["value"]
                elif kind == "run":
                    from activities import RunAction
                    action = RunAction(candidate.universe, player.id, encounter.time,
                        duration=1, minimum_distance=0.1, experience=0)
                elif kind == "delay":
                    from activities import DelayAction
                    if set(component) != {"kind"}:
                        raise ArenaBrowserRequestError(
                            "Delay takes no target, mode, or allocation parameters.")
                    action = DelayAction(encounter, player.id, encounter.time)
                elif kind == "dodge":
                    action, _, _ = self._player_dodge_preflight(candidate, player,
                        entity_id, evidence, allow_composition=True)
                elif kind == "dodge-prepare":
                    strategy = component.get("strategy", {})
                    pool = MeleeDefense.dodge_strategy_pool(player, candidate.universe)
                    if strategy.get("defense", 0) + strategy.get("timing", 0) != pool:
                        raise ArenaBrowserRequestError(
                            f"Dodge preparation must allocate its current {pool}-point pool between defense and timing.")
                    action = MeleeDefense(encounter, player.id, kind="dodge",
                        strategy=Strategy(defense=strategy.get("defense", 0),
                                           timing=strategy.get("timing", 0)))
                elif kind == "block":
                    shield_id = next((key for key, value in self._view_handles.items()
                                      if value == component.get("shield_handle")), None)
                    action, _, _ = self._player_block_preflight(candidate, player,
                        entity_id, evidence, shield_id, component.get("size_points", 0),
                        component.get("timing_points", 0))
                elif kind == "parry":
                    attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
                    weapon_id = next((key for key, value in self._view_handles.items()
                                      if value == component.get("weapon_handle")), None)
                    source = (None if weapon_id is None else
                              self._retained_defense(candidate, player, "parry", weapon_id))
                    strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
                    if attacker is None or source is None or strike is None:
                        raise ArenaBrowserRequestError("Parry needs a retained weapon preparation and observed incoming strike.")
                    action = MeleeDefense(encounter, player.id, attacker.id,
                        kind="parry", target_action_id=strike.id,
                        prepared_defense_action_id=source.id, weapon_id=weapon_id,
                        parry_motion=component.get("motion"))
                    encounter.prepare_action(action)
                elif kind == "yield":
                    action, _, _ = self._player_yield_preflight(candidate, player,
                        entity_id, evidence)
                elif kind == "contact" and component.get("action") in (
                        "break hold", "release grip", "grapple", "grapple escape",
                        "takedown", "reverse", "pin", "trip", "grab", "bull rush", "overrun"):
                    action, _ = self._grappling_preflight(candidate, player,
                        entity_id, evidence, component["action"],
                        component.get("hand"), component.get("position"),
                        allow_composition=True)
                elif kind == "object-contact" and component.get("action") in ("grab object", "wrest", "release grip"):
                    action, _ = self._object_grappling_preflight(candidate, actor,
                        entity_id, evidence, component["action"], component.get("hand"),
                        component.get("grip_location_m"))
                else:
                    raise ArenaBrowserRequestError(
                        f"Component {index + 1} is not a supported native Arena Action selector.")
                if kind in ("melee", "charge", "object-strike"):
                    weapon_handle = self._view_handles.get(action.instrument_id)
                    if weapon_handle is not None:
                        component["weapon_handle"] = weapon_handle
                offset = component.get("start_offset_seconds", 0)
                action.start_time += offset
                action.end_time += offset
                effort = component.get("strategy", {})
                if type(action) is MeleeStrike:
                    weapon = candidate.universe.get_object_by_id(action.instrument_id)
                    action.strategy = _validated_armed_combat_strategy(
                        player, weapon, effort)
                elif action.event_type in ("stun", "subdue", "feint", "disarm",
                        "coup de grace", "strike object", "break weapon"):
                    unarmed_strategy = (action.event_type == "stun"
                        or action.event_type in ("feint", "disarm")
                            and action.instrument_id is None
                        or action.event_type == "break weapon"
                            and getattr(action, "break_unarmed", False))
                    if unarmed_strategy:
                        action.strategy = _validated_unarmed_combat_strategy(
                            player, candidate.universe, effort)
                    else:
                        weapon = candidate.universe.get_object_by_id(action.instrument_id)
                        action.strategy = _validated_armed_combat_strategy(
                            player, weapon, effort)
                else:
                    action.strategy = Strategy(*(effort.get(key, 0) for key in
                        ("attack", "defense", "timing", "extra_damage")))
                if type(action) is ShootAction:
                    from archery_catalog import (profile_for,
                        validate_archery_strategy)
                    launcher = candidate.universe.get_object_by_id(action.launcher_id)
                    profile = profile_for(launcher.current.obj_type)
                    if profile is not None and profile.mechanism == "hand-drawn":
                        try:
                            validate_archery_strategy(player, launcher, action.strategy)
                        except (TypeError, ValueError) as exc:
                            raise ArenaBrowserRequestError(str(exc)) from exc
                if effort.get("timing", 0) and action.event_type not in ("ready object", "delay"):
                    # Apply the same native timing reduction as the corresponding
                    # single Action preflight, with a one-second floor.
                    adjustment = action.strategy.timing_adjustment()
                    event_type = action.event_type
                    if event_type == "touch":
                        pass  # Touch's adopted duration is fixed at one second.
                    elif event_type == "feint":
                        from weapon import WeaponInstance
                        weapon = candidate.universe.get_object_by_id(action.instrument_id)
                        native = weapon.St() if action.feint_motion == "swing" else weapon.Tt()
                        action.end_time = action.start_time + max(1, math.ceil(native / 2) - adjustment)
                    elif event_type in ("swing", "thrust", "strike object", "disarm",
                                        "coup de grace", "break weapon", "subdue", "stun"):
                        instrument = candidate.universe.get_object_by_id(action.instrument_id)
                        if event_type == "disarm" and action.instrument_id is None:
                            base = 4 if action.disarm_motion == "swing" else 3
                        elif event_type == "stun":
                            body = candidate.universe.library.weapon_dictionary.objects[
                                action.body_region]
                            base = body.St() if action.motion == "swing" else body.Tt()
                        else:
                            motion_name = (getattr(action, "object_motion", None)
                                or getattr(action, "disarm_motion", None)
                                or getattr(action, "coup_motion", None)
                                or getattr(action, "break_motion", None)
                                or motion)
                            base = instrument.St() if motion_name == "swing" else instrument.Tt()
                        action.end_time = action.start_time + max(1, base - adjustment)
                    elif event_type == "shoot":
                        from archery_catalog import profile_for, shoot_duration_seconds
                        launcher = candidate.universe.get_object_by_id(action.launcher_id)
                        profile = None if launcher is None else profile_for(launcher.current.obj_type)
                        if profile is None:
                            raise ArenaBrowserRequestError("Shoot lost its profiled launcher during declaration.")
                        action.end_time = action.start_time + shoot_duration_seconds(
                            profile, launcher, player.id, action.strategy)
                key = f"component-{index + 1}"
                members.append(ChoiceMember(key, action,
                    priority_penalty=component.get("priority_penalty")))
                selected_handles.append(component.get("handle"))
            pending_ids = ()
            if replace_pending:
                pending = {identity for identity in encounter.pending_action_list
                    if (event := candidate.universe.get_event_by_id(identity)) is not None
                    and event.actor_id == player.id and event.end_time > encounter.time}
                for record in encounter._choice_book._live_choices.values():
                    if record.view.state not in ("accepted", "executing"):
                        continue
                    pending.update(member.action.id for member in record.members
                        if member.action.actor_id == player.id
                        and member.action.end_time > encounter.time)
                pending_ids = tuple(sorted(pending))
                if not pending_ids:
                    raise ArenaBrowserRequestError(
                        "There are no unfinished Actions of yours available to replace.")
            approach_actions = [member.action for member in members
                if ((isinstance(member.action, MeleeStrike)
                     and member.action.event_type in ("swing", "thrust"))
                    or member.action.event_type == "coup de grace")
                and member.action.target_id in encounter.being_list]
            approach_targets = {action.target_id for action in approach_actions}
            if len(approach_targets) > 1:
                raise ArenaBrowserRequestError(
                    "This program has reach-dependent attacks against different targets; no single approach can be selected.")
            approach_plan = (None if not approach_actions else
                self._melee_approach_plan(candidate, player, approach_actions[0], pending_ids))
            if preview:
                if members:
                    encounter._choice_book.check_declaration(members, replacing=pending_ids)
                return tuple(member.action for member in members)
            if members:
                try:
                    if replace_pending:
                        view = encounter.schedule_replacement(tuple(members), pending_ids)
                    else:
                        view = encounter.schedule_choice(tuple(members))
                except Exception as exc:
                    raise ArenaBrowserRequestError(
                        "Native Action program rejected the complete declaration. " + action_program_refusal_reason(exc)) from exc
            else:
                if replace_pending:
                    raise ArenaBrowserRequestError(
                        "A designation-only update cannot replace a committed Action.")
                view = None
            # All designation syntax, identity and evidence checks precede native
            # scheduling. The observer-only commit below is a closed sequence of
            # in-memory assignments and cannot fail after a valid Action program.
            if designation_request is not None:
                self._apply_observer_designation_unlocked(
                    player, designation_entity_id, designation_value, ledger)
            if (replace_pending and self._movement_plan is not None
                    and self._movement_plan.associated_action_id in pending_ids):
                self._movement_plan = None
            elif members and not approach_actions:
                # Ordinary accepted Actions replace the actor's independent
                # Move intention, matching the standalone Action routes. A
                # lawful explicit destination may coexist with its separately
                # represented melee Action; refusals leave the prior plan intact.
                self._supersede_explicit_move_unlocked()
            # PT-031–PT-037: a separately committed destination owns the
            # single movement trajectory. An implicit melee approach may
            # supply movement only when no explicit destination is active.
            if (approach_plan is not None
                    and (self._movement_plan is None
                         or self._movement_plan.associated_action_id is not None)):
                self._movement_sequence += 1
                self._movement_plan = approach_plan
            if selected_handles and selected_handles[0] is not None:
                self._selected_entity_handle = selected_handles[0]
            if members:
                self._trace.native_advance(None, None,
                    f"action=general_program components={len(members)} state={view.state}")
                # Store one bounded copy only after native complete-set
                # admission succeeds. Rejected edits cannot replace the base.
                self._last_action_program_payload = copy.deepcopy({
                    "components": normalized,
                })
                self._last_action_program_action_ids = (
                    tuple(member.action.id for member in members)
                    if len(members) == 1 else ())
                self._last_action_program_choice_id = (
                    view.id if len(members) == 1 else None)
                if len(members) == 1:
                    self._repeat_action_path = "/api/generated/action-program"
                    self._repeat_action_payload = copy.deepcopy({
                        "components": normalized,
                    })
                    self._repeat_action_terminal_status = None
                    self._remember_repeat_witness(members[0].action)
                else:
                    self._repeat_action_path = None
                    self._repeat_action_payload = None
                    self._repeat_action_terminal_status = None
                    self._repeat_action_ambiguous = False
            elif designation_request is not None:
                self._trace.native_advance(None, None,
                    "action=observer_designation committed_without_simulation_change")
            return self._view_unlocked()

    def _repeat_operation(self, route):
        operations = {
            "/api/generated/run": lambda _value, **options: self.choose_run(**options),
            "/api/generated/pickup": self.choose_pickup,
            "/api/generated/drop": self.choose_drop,
            "/api/generated/regrip": self.choose_regrip,
            "/api/generated/ready-weapon": self.choose_ready_weapon,
            "/api/generated/shield-equipment": self.choose_shield_equipment,
            "/api/generated/ready-preparation": self.choose_ready_preparation,
            "/api/generated/delay": self.choose_delay,
            "/api/generated/spot": self.choose_spot,
            "/api/generated/search": lambda value, **options: self.choose_discovery(
                {**value, "sense": "search"}, **options),
            "/api/generated/listen": lambda value, **options: self.choose_discovery(
                {**value, "sense": "listen"}, **options),
            "/api/generated/melee-strike": self.choose_melee_strike,
            "/api/generated/touch": self.choose_touch,
            "/api/generated/grappling": self.choose_grappling,
            "/api/generated/feint": self.choose_feint,
            "/api/generated/object-strike": self.choose_object_strike,
            "/api/generated/disarm": self.choose_disarm,
            "/api/generated/break-weapon": self.choose_break_weapon,
            "/api/generated/break-weapon-unarmed": self.choose_unarmed_break_weapon,
            "/api/generated/coup-de-grace": self.choose_coup_de_grace,
            "/api/generated/dodge": self.choose_dodge,
            "/api/generated/parry": self.choose_parry,
            "/api/generated/in-situ-position": self.choose_in_situ_position,
            "/api/generated/block": self.choose_block,
            "/api/generated/yield": self.choose_yield,
        }
        if route == "/api/generated/action-program":
            return self.choose_action_program
        return operations.get(route)

    def _preview_single_action(self, action):
        self._active.encounter._choice_book.check_declaration((action,))
        return (action,)

    def _remember_repeat_witness(self, action):
        self._repeat_action_witness = self._repeat_action_identity(action)
        self._repeat_action_ambiguous = False
        self._repeat_action_peers = tuple(
            member.action.id
            for record in self._active.encounter._choice_book._live_choices.values()
            for member in record.members
            if member.action.actor_id == action.actor_id and member.action.id != action.id)

    @staticmethod
    def _repeat_action_identity(action):
        # Discovery is declared without a public target. Its private native
        # binding is chosen by the same discovery preflight each time.
        if action.event_type in ("search", "spot", "listen"):
            return type(action), action.event_type, None, None
        strategy = tuple(getattr(action.strategy, name, 0)
                         for name in ("attack", "defense", "timing", "extra_damage"))
        selectors = tuple(getattr(action, name, None) for name in (
            "two_handed", "shield_bash", "launcher_id", "ammunition_id",
            "parry_motion", "parry_hand", "new_posture", "new_facing"))
        return type(action), action.event_type, action.target_id, action.instrument_id, strategy, selectors

    def _repeat_termination(self, action_id):
        candidate = self._active
        encounter = candidate.encounter
        action = candidate.universe.get_event_by_id(action_id)
        if action is None:
            return None
        if action_id in encounter.cancelled_action_list:
            return getattr(action, "canceled_at", None)
        if action_id in encounter.finished_action_list:
            return action.end_time
        return None

    def _note_repeat_terminations(self):
        """Latch simultaneous own terminal work from only the new interval."""
        candidate = self._active
        encounter = candidate.encounter
        history = encounter._atomic_interval_history
        if not history or history[-1].boundary != encounter.time:
            return
        endings = {}
        for identity in history[-1].action_ids:
            action = candidate.universe.get_event_by_id(identity)
            terminal = self._repeat_termination(identity)
            if action is not None and terminal is not None and math.ceil(terminal) == encounter.time:
                key = (action.actor_id, terminal)
                endings[key] = endings.get(key, 0) + 1
        ambiguous = {actor_id for (actor_id, _), count in endings.items() if count > 1}
        if candidate.participants[0].native.being.id in ambiguous:
            self._repeat_action_ambiguous = True
        role = getattr(self, "_lan_current_role", None)
        if role is not None and candidate.participants[1].native.being.id in ambiguous:
            other_role = "guest" if role == "host" else "host"
            self._lan_role_states[other_role]["_repeat_action_ambiguous"] = True

    def _repeat_current_references(self, payload):
        """Require current observer evidence or custody for explicit selectors."""
        candidate = self._active
        player = candidate.participants[0].native.being
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        owned = set(player.possessions) | {player.id}
        available = owned | {row.entity_id for row in (() if ledger is None else ledger.current)
                             if row.currently_observable}
        handles = set()
        # Traverse the bounded configuration, not the historical observer ledger.
        def collect(value, key=None):
            if type(value) is dict:
                for field, child in value.items():
                    collect(child, field)
            elif type(value) is list:
                for child in value:
                    collect(child, key)
            elif value is not None and key and (
                    key == "handle" or key.endswith("_handle") or key == "crew_handles"):
                handles.add(value)
        collect(payload)
        return handles.issubset({self._view_handles.get(identity) for identity in available})

    def _repeat_status(self):
        """Project the same bounded, non-declaring preflight used at Commit."""
        candidate = self._active
        if candidate is None or self._encounter_mode not in ("player_vs_arena", "player_vs_player"):
            return "Repeat requires a player-controlled Encounter.", None
        if self._repeat_action_ambiguous:
            return "Several of your Actions terminated together. Choose a new Action before Repeat.", None
        saved = self._repeat_action_payload
        action_ids = self._last_action_program_action_ids
        choice_id = self._last_action_program_choice_id
        operation = self._repeat_operation(self._repeat_action_path)
        if operation is None or type(saved) is not dict or len(action_ids) != 1:
            return "No unambiguous single Action has been chosen. Choose an Action first.", None
        encounter = candidate.encounter
        book = encounter._choice_book
        player = candidate.participants[0].native.being
        action_id = action_ids[0]
        record = book._choices.get(choice_id)
        state = book._states.get(action_id)
        if state in ("registered", "executing") or (
                record is not None and record.view.state in ("accepted", "executing")):
            return "The last chosen Action is still executing.", None
        if any(member.action.actor_id == player.id
               and (active.view.state == "accepted"
                    or member.action.id in book._live_states
                    or member.action.id in encounter.pending_action_list)
               for active in book._live_choices.values() for member in active.members):
            return "Repeat is unavailable while one of your Actions is pending.", None
        terminal = self._repeat_termination(action_id)
        cancelled = self._repeat_action_terminal_status == "cancelled"
        if terminal is None and not cancelled:
            return "The last chosen Action has no authoritative terminal record.", None
        if terminal is not None and any(
                self._repeat_termination(peer) == terminal for peer in self._repeat_action_peers):
            return "Several of your Actions terminated together. Choose a new Action before Repeat.", None
        if not self._repeat_current_references(saved):
            return "A previous target or required Object is no longer currently perceived or held.", None
        try:
            previewed, = operation(copy.deepcopy(saved), preview=True)
        except ArenaBrowserRequestError as exc:
            if "awareness" in str(exc).lower():
                return "The last Action requires current awareness of its target.", None
            return "The last Action no longer meets its current native requirements. Review its configuration and resources.", None
        except (ValueError, TypeError, RuntimeError):
            return "The last Action no longer meets its current native requirements. Review its configuration and resources.", None
        if (self._repeat_action_witness is not None
                and self._repeat_action_identity(previewed) != self._repeat_action_witness):
            return "The last Action's original target or instrument is unavailable.", None
        key = f"{encounter.id}:{player.id}:{encounter.time}:{action_id}"
        version = hashlib.blake2b(key.encode(), key=self._repeat_version_key, digest_size=18)
        return None, version.hexdigest()

    def validate_repeat_request(self, payload):
        if type(payload) is not dict or set(payload) != {"version"} or type(payload["version"]) is not str:
            raise ArenaBrowserRequestError("Repeat requires the current declaration version.")
        reason, version = self._repeat_status()
        if reason:
            raise ArenaBrowserRequestError(reason)
        if payload["version"] != version:
            raise ArenaBrowserRequestError("Stale Repeat request. Refresh the current Encounter.")

    def repeat_last_action(self, payload):
        """Make one fresh declaration with no time progression."""
        with self._lock:
            self.validate_repeat_request(payload)
            route, replay = self._repeat_action_path, copy.deepcopy(self._repeat_action_payload)
            previous_choice_id = self._latest_native_choice_id()
            result = self._repeat_operation(route)(replay)
            if route != "/api/generated/action-program":
                self._invalidate_action_program_editor_base()
                self._capture_repeat_action_choice(route, replay, previous_choice_id)
                self._update_repeat_projection(result)
            return result

    def _update_repeat_projection(self, view):
        reason, version = self._repeat_status()
        view.update(repeat_available=version is not None, repeat_reason=reason,
                    repeat_version=version, action_program_editor_base=copy.deepcopy(
                        self._last_action_program_payload),
                    repeat_action_configuration=(None if self._repeat_action_path is None else {
                        "path": self._repeat_action_path,
                        "payload": copy.deepcopy(self._repeat_action_payload),
                    }))

    def _invalidate_action_program_editor_base(self):
        """Drop the bounded program snapshot after a different Action choice."""
        with self._lock:
            self._last_action_program_payload = None

    def _latest_native_choice_id(self):
        if self._active is None:
            return None
        choices = self._active.encounter._choice_book._choices
        return next(reversed(choices), None) if choices else None

    def _capture_repeat_action_choice(self, path, payload, previous_choice_id):
        """Index one newly accepted direct Action without retaining history."""
        if path in _NONREPEATABLE_ARENA_ACTION_ROUTES:
            with self._lock:
                self._repeat_action_path = None
                self._repeat_action_payload = None
                self._repeat_action_terminal_status = None
                self._repeat_action_ambiguous = False
                self._last_action_program_action_ids = ()
                self._last_action_program_choice_id = None
            return
        if path not in _REPEATABLE_ARENA_ACTION_ROUTES:
            return
        with self._lock:
            if self._active is None:
                return
            candidate = self._active
            player_id = candidate.participants[0].native.being.id
            book = candidate.encounter._choice_book
            choice_id = self._latest_native_choice_id()
            if choice_id is None or choice_id == previous_choice_id:
                self._repeat_action_path = None
                self._repeat_action_payload = None
                self._repeat_action_terminal_status = None
                self._last_action_program_action_ids = ()
                self._last_action_program_choice_id = None
                return
            record = book._choices[choice_id]
            if (record.view.state not in ("accepted", "executing")
                    or len(record.members) != 1
                    or record.members[0].action.actor_id != player_id):
                self._repeat_action_path = None
                self._repeat_action_payload = None
                self._last_action_program_action_ids = ()
                self._last_action_program_choice_id = None
                return
            self._repeat_action_path = path
            self._repeat_action_payload = copy.deepcopy(payload)
            self._repeat_action_terminal_status = None
            self._last_action_program_action_ids = (record.members[0].action.id,)
            self._last_action_program_choice_id = choice_id
            self._remember_repeat_witness(record.members[0].action)
            if path in ("/api/generated/melee-strike", "/api/generated/object-strike"):
                weapon_handle = self._view_handles.get(record.members[0].action.instrument_id)
                if weapon_handle is not None:
                    self._repeat_action_payload["weapon_handle"] = weapon_handle

    def cancel_multiple_action(self, payload):
        """Stop the player's own declared Multiple-action program without exposing IDs."""
        if payload not in ({}, {"clear_set": True}) or (
                payload and type(payload.get("clear_set")) is not bool):
            raise ArenaBrowserRequestError("Cancel the Multiple-action program or explicitly clear the pending set.")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before cancelling Multiple actions.")
            candidate = self._active
            encounter = candidate.encounter
            player_id = candidate.participants[0].native.being.id
            book = encounter._choice_book
            records = [record for record in book._live_choices.values()
                if record.view.state in ("accepted", "executing")
                and (len(record.members) > 1 or payload and
                     record.view.id == self._last_action_program_choice_id)
                and any(member.action.actor_id == player_id
                        for member in record.members)]
            if len(records) != 1:
                raise ArenaBrowserRequestError("There is no single active player Action program to cancel.")
            record = records[0]
            try:
                if record.view.state == "accepted":
                    book.undo(record.view.id)
                elif any(member.priority_penalty is not None for member in record.members):
                    book.abort_multiple_action(record.view.id)
                else:
                    for action_id in tuple(record.view.action_ids):
                        if action_id in encounter.pending_action_list:
                            encounter._cancel_action(action_id, reason="program_cancelled",
                                _abort_program=False)
            except (ValueError, RuntimeError) as exc:
                raise ArenaBrowserRequestError("Native Action-program cancellation was refused.") from exc
            if len(record.members) == 1:
                self._repeat_action_terminal_status = "cancelled"
            if (self._movement_plan is not None and
                    self._movement_plan.associated_action_id in record.view.action_ids):
                self._movement_plan = None
                self._movement_outcome = "attack_cancelled"
            self._last_action_program_payload = None
            return self._view_unlocked()

    def _grappling_preflight(self, candidate, player, entity_id, evidence,
                             event_type, hand=None, position=None, exit_cell=None,
                             allow_composition=False):
        """Prepare one supported physical-contact Action from player evidence."""
        from physical_contact import active_contact_state, successful_touch
        encounter = candidate.encounter
        target = encounter.get_being(entity_id) if type(entity_id) is str else None
        if (evidence is None or evidence.category != "being"
                or evidence.present_state != "present" or target is None
                or target.id == player.id or not encounter.is_aware(player.id, target.id)):
            raise ArenaBrowserRequestError("Select a currently perceived opposing Being.")
        if not encounter.initiated or encounter.progression_mode != "transactional":
            raise ArenaBrowserRequestError("Activate the native Encounter before physical-contact Actions.")
        if not _has_native_transactional_action_contract(Action):
            raise ArenaBrowserRequestError("The native transactional Action contract is unavailable.")
        if event_type == "end-run":
            from activities import end_run_action
            from arena_hex_map import HexAddress
            layout = candidate.arena_map.layout
            if (type(exit_cell) is not tuple or len(exit_cell) != 2
                    or any(type(value) is not int or value < 0 for value in exit_cell)):
                raise ArenaBrowserRequestError("Choose a represented exit hex beyond the selected Being.")
            try:
                destination = layout.center_position(HexAddress(*exit_cell))
            except (TypeError, ValueError) as exc:
                raise ArenaBrowserRequestError("End Run exit hex is outside the Arena map.") from exc
            if encounter._choice_book.actor_planned_now(player.id):
                raise ArenaBrowserRequestError("The player already has an accepted Action resolving.")
            premise = candidate.world_premise
            action = end_run_action(encounter, player.id, target.id, destination,
                terrain_multiplier=premise.terrain_multiplier,
                hampered_multiplier=premise.hampered_multiplier,
                direction="forward", rate="run", occupant_willing=False)
            try:
                prepared = encounter.prepare_action(action)
                from movement_intent import (MovementIntent, MovementRateConditions,
                    prepare_movement_intent, validate_end_run_path, _movement_hexes)
                from action_evaluation import capture_snapshot
                snapshot = capture_snapshot(encounter,
                    encounter.last_processed_boundary+1,_decision_preflight=True)
                row = prepare_movement_intent(encounter,
                    MovementIntent(player.id,destination,"run",action.id,
                        encounter.last_processed_boundary+1,"turn",None),
                    MovementRateConditions(premise.terrain_multiplier,
                        premise.hampered_multiplier,None,"forward",False),
                    pre_action_snapshot=snapshot)
                if row.arrival_time_seconds is None or row.arrival_time_seconds > 1:
                    raise ArenaBrowserRequestError("Selected exit is farther than one second of the chosen ordinary movement rate.")
                target_cell = candidate.arena_map.layout.cell_at_position(target.get_position())
                route_cells = _movement_hexes(row.start_position,destination,
                                               candidate.arena_map.layout)
                if target_cell not in route_cells:
                    raise ArenaBrowserRequestError("Selected route does not pass through the occupied Being hex.")
                validate_end_run_path(player.id,target.id,row.start_position,
                    destination,snapshot)
            except ArenaBrowserRequestError:
                raise
            except (ValueError,TypeError,KeyError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            return action,prepared
        grips, controls = active_contact_state(encounter)
        action_data = {}
        duration = 3 if event_type == "end-run" else 4 if event_type == "overrun" else 1
        if event_type in ("overrun", "bull rush"):
            # Native preparation validates positions, sizes, timing and facing
            # without the browser choosing contest outcomes.
            if event_type in ("bull rush", "overrun"):
                from melee_combat import MeleeStrike
                from action_evaluation import ActionProposal
                source = None
                history = encounter._atomic_interval_history
                recent = (history[-1].action_ids if history and history[-1].boundary == encounter.time
                          else ())
                for action_id in reversed(recent):
                    prior = candidate.universe.get_event_by_id(action_id)
                    if (prior is None or prior.actor_id != player.id
                            or prior.target_id != target.id or prior.end_time != encounter.time
                            or type(prior.resolution) is not ActionProposal):
                        continue
                    if (type(prior) is MeleeStrike and prior.charge
                            and prior.resolution.outcome in ("normal", "critical")):
                        source = prior
                        break
                    if (event_type == "overrun" and type(prior) is Action
                            and prior.event_type == "bull rush"
                            and prior.resolution.outcome in ("success", "success_pending_displacement")):
                        source = prior
                        break
                if source is not None:
                    action_data["charge_continuation_source_id"] = source.id
        elif event_type == "grab":
            touch = self._player_touch_action(candidate, player)
            if (touch is None or touch.target_id != target.id
                    or not successful_touch(encounter, touch.id, player.id, target.id)):
                raise ArenaBrowserRequestError("Grab requires this player's committed successful Touch of the selected Being.")
            slots = object.__getattribute__(player, "__dict__").get("current")
            body_parts = getattr(slots, "body_parts", {}) if slots is not None else {}
            occupied = {row[3] for row in grips if row[1] == player.id}
            from physical_contact import active_object_grip_state
            occupied.update(row[4] for row in active_object_grip_state(encounter)
                            if row[2] == player.id)
            free_hands = [name for name in ("left hand", "right hand")
                          if name in body_parts and not body_parts[name] and name not in occupied]
            if hand not in free_hands:
                raise ArenaBrowserRequestError("Choose an explicitly represented free native hand.")
            action_data.update(grab_hand=hand, touch_action_id=touch.id)
        elif event_type == "hold":
            raise ArenaBrowserRequestError(
                "This Grip's six-second maintenance check resolves automatically; it is not a declared Action.")
        elif event_type == "break hold":
            matching = [row for row in grips if row[1] == target.id and row[2] == player.id]
            if len(matching) != 1:
                raise ArenaBrowserRequestError("Break hold requires exactly one identified physical grip on the player from this Being.")
            action_data["grip_id"] = matching[0][0]
        elif event_type == "release grip":
            matching = [row for row in grips if row[1] == player.id
                        and row[2] == target.id and (hand is None or row[3] == hand)]
            if len(matching) != 1:
                raise ArenaBrowserRequestError("Choose exactly one of your identified physical Grips on this Being.")
            action_data["grip_id"] = matching[0][0]
        elif event_type == "grapple":
            matching = [row for row in grips if row[1] == player.id and row[2] == target.id]
            if len(matching) != 1:
                raise ArenaBrowserRequestError("Grapple requires one established physical Grip on the selected Being.")
            if any(row[2] == target.id for row in controls):
                raise ArenaBrowserRequestError("This Being is already under an established Grapple control.")
            if matching[0][5] != encounter.time + 6:
                raise ArenaBrowserRequestError("Initial Grapple resolves at the prerequisite Grip's next six-second check.")
            action_data["grip_id"] = matching[0][0]
            duration = 6
        elif event_type == "grapple escape":
            matching = [row for row in controls if row[1] == target.id and row[2] == player.id]
            if len(matching) != 1:
                raise ArenaBrowserRequestError("Grapple Escape requires one established Grapple control by this Being.")
            if matching[0][5] != encounter.time + 6:
                raise ArenaBrowserRequestError("Grapple Escape resolves at the established control's next six-second check.")
            action_data["grapple_id"] = matching[0][0]
            duration = 6
        elif event_type in ("takedown", "reverse", "pin"):
            matching = [row for row in controls if row[1] == player.id
                        and row[2] == target.id and row[5] == encounter.time + 6]
            if len(matching) != 1:
                raise ArenaBrowserRequestError("A position transition requires your established Grapple at its next native check.")
            action_data["grapple_id"] = matching[0][0]
            if event_type in ("takedown", "pin"):
                allowed = ("kneeling", "prone") if event_type == "takedown" else ("pin_top", "pin_bottom")
                if position not in allowed:
                    raise ArenaBrowserRequestError("Choose one adopted Takedown or Pin position.")
                action_data["grapple_position"] = position
            duration = 6
        elif event_type == "trip":
            order = ("diminutive", "tiny", "small", "medium", "large", "huge", "gargantuan", "colossal")
            if (getattr(player, "size_category", None) not in order
                    or getattr(target, "size_category", None) not in order):
                raise ArenaBrowserRequestError(
                    "Trip requires explicitly represented size categories for both Beings.")
            source = self._player_trip_contact_action(candidate,player,target)
            if source is None:
                raise ArenaBrowserRequestError("Trip requires your committed successful Touch, Grab, or Swing/Thrust Strike against this Being.")
            if position not in ("STR", "DEX"):
                raise ArenaBrowserRequestError("Choose the defender's Strength or Dexterity Trip defense.")
            action_data.update(trip_source_action_id=source.id, trip_defender_ability=position)
            duration = 2
        else:
            raise ArenaBrowserRequestError("Unsupported native physical-contact Action.")
        if (not allow_composition and (encounter._choice_book.actor_planned_now(player.id)
                or any(getattr(candidate.universe.get_event_by_id(action_id), "actor_id", None) == player.id
                       and getattr(candidate.universe.get_event_by_id(action_id), "event_type", None) != "hold"
                       for action_id in encounter.pending_action_list)
                or self._melee_action_pending(candidate, self._player_melee_action(candidate, player))
                or self._melee_action_pending(candidate, self._player_touch_action(candidate, player)))):
            raise ArenaBrowserRequestError("The player already has an accepted Action resolving.")
        action = Action(candidate.universe, encounter.time, encounter.time + duration,
                        event_type, player.id, target.id, None)
        for name, value in action_data.items():
            setattr(action, name, value)
        action.end_time = encounter.time + duration
        try:
            prepared = encounter.prepare_action(action)
        except (ValueError, TypeError, KeyError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared

    def _object_grappling_preflight(self,candidate,player,object_id,evidence,event_type,hand=None,grip_location_m=None):
        from weapon import WeaponInstance
        from object import ObjectInstance
        from physical_contact import active_object_grip_state
        encounter=candidate.encounter
        obj=candidate.universe.get_object_by_id(object_id) if type(object_id) is str else None
        if event_type == 'release grip' and obj is not None:
            from physical_contact import active_pull_object_grip_state
            grip = next((row for row in active_pull_object_grip_state(encounter,
                (object_id,)) if row[2] == player.id), None)
            if grip is None:
                raise ArenaBrowserRequestError('Release grip requires your receipt-backed physical Grip on this Object.')
            action = Action(candidate.universe, encounter.time, encounter.time + 1,
                'release grip', player.id, obj.id, None)
            action.grip_id = grip[1]
            try:
                prepared = encounter.prepare_action(action)
            except (ValueError, TypeError, KeyError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            return action, prepared
        free_anchor = (event_type=='grab object' and evidence is not None
            and evidence.category=='object' and evidence.present_state=='ground'
            and type(obj) in (ObjectInstance,WeaponInstance)
            and obj.parent_container_id is None and obj.get_position() is not None
            and getattr(obj.current,'tags',{}).get('fixed') is not True)
        if free_anchor:
            hand=hand or next((name for name in ('left hand','right hand')
                if name in player.current.body_parts and player.current.body_parts[name] is None),None)
            if hand not in ('left hand','right hand') or player.current.body_parts.get(hand,'missing') is not None:
                raise ArenaBrowserRequestError('Choose an explicitly represented free hand for the physical Grip.')
            if player.get_position() is None:
                raise ArenaBrowserRequestError('Object Grip requires a positioned player.')
            from melee_combat import reference_arm_length_inches
            from action_calculations import melee_hex_occupancy_path_status
            reach=reference_arm_length_inches(height_inches=player.current.height,
                length_inches=player.current.length,size_category=getattr(player,'size_category',None))*.0254
            status,_=melee_hex_occupancy_path_status(player.get_position(),obj.get_position(),reach,
                encounter.physical_path(player.id,obj.id),candidate.arena_map.layout)
            if status!='in_reach':
                raise ArenaBrowserRequestError('The Object is outside native arm reach or its physical path is blocked/uncertain.')
            action=Action(candidate.universe,encounter.time,encounter.time+1,event_type,player.id,obj.id,None)
            action.pull_object_anchor=True; action.grab_hand=hand
            if (grip_location_m is None
                    and getattr(obj.current,'tags',{}).get('rope_tensile_strength_n') is not None):
                length_m=float(obj.current.length)*.0254
                grip_location_m=(0.0 if player.get_position().x <= obj.get_position().x
                    else length_m)
            if grip_location_m is not None: action.grip_location_m=grip_location_m
            try: prepared=encounter.prepare_action(action)
            except (ValueError,TypeError,KeyError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            return action,prepared
        if (evidence is None or evidence.category!='object' or evidence.present_state!='carried'
                or evidence.owner_id is None or evidence.equipment_status not in
                ('held in left hand','held in right hand') or type(obj) is not WeaponInstance):
            raise ArenaBrowserRequestError('Select a currently perceived free Object or weapon held by an opposing Being.')
        holder=encounter.get_being(evidence.owner_id)
        holder_hand=evidence.equipment_status.removeprefix('held in ')
        if (holder is None or holder.id==player.id or not encounter.is_aware(player.id,holder.id)
                or obj.parent_container_id!=holder.id
                or holder.current.body_parts.get(holder_hand)!=obj.id):
            raise ArenaBrowserRequestError('The selected Object is no longer held by the perceived opponent.')
        if event_type=='grab object':
            hand=hand or next((name for name in ('left hand','right hand')
                if name in player.current.body_parts and player.current.body_parts[name] is None),None)
            if hand not in ('left hand','right hand') or player.current.body_parts.get(hand,'missing') is not None:
                raise ArenaBrowserRequestError('Choose an explicitly represented free receiving hand.')
            if any(row[0]==obj.id for row in active_object_grip_state(encounter)):
                raise ArenaBrowserRequestError('This Object already has an established Object Grip.')
        else:
            grip=next((row for row in active_object_grip_state(encounter)
                if row[0]==obj.id and row[2]==player.id and row[3]==holder.id),None)
            if grip is None:
                raise ArenaBrowserRequestError('Wrest requires your current receipt-backed Object Grip.')
            hand=grip[4]
        if encounter._choice_book.actor_planned_now(player.id):
            raise ArenaBrowserRequestError('The player already has an accepted Action resolving.')
        if player.get_position() is None or holder.get_position() is None:
            raise ArenaBrowserRequestError('Object Grip requires positioned participants.')
        from melee_combat import reference_arm_length_inches
        reach=reference_arm_length_inches(height_inches=player.current.height,
            length_inches=player.current.length,size_category=getattr(player,'size_category',None))*0.0254
        from action_calculations import melee_hex_occupancy_path_status
        status,_=melee_hex_occupancy_path_status(player.get_position(),holder.get_position(),reach,
            encounter.physical_path(player.id,holder.id),candidate.arena_map.layout)
        if status!='in_reach':raise ArenaBrowserRequestError('The holder is outside your native arm reach or the physical path is blocked/uncertain.')
        action=Action(candidate.universe,encounter.time,encounter.time+1,event_type,
            player.id,obj.id,None)
        action.holder_id=holder.id;action.holder_hand=holder_hand;action.grab_hand=hand
        if event_type=='wrest':action.object_grip_id=grip[1]
        try:prepared=encounter.prepare_action(action)
        except (ValueError,TypeError,KeyError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action,prepared

    def choose_grappling(self, payload, *, preview=False):
        if (type(payload) is not dict or set(payload) - {"handle", "action", "hand", "position", "exit_cell", "grip_location_m", "actor_handle"}
                or not {"handle", "action"}.issubset(payload)
                or type(payload.get("handle")) is not str
                or payload.get("action") not in ("grab", "grab object", "wrest", "hold", "break hold", "release grip", "grapple", "grapple escape", "takedown", "reverse", "pin", "trip", "bull rush", "overrun", "end-run")
                or ("position" in payload and payload["position"] not in ("kneeling","prone","pin_top","pin_bottom","STR","DEX"))
                or ("hand" in payload and payload["hand"] not in ("left hand", "right hand"))
                or ("grip_location_m" in payload and (type(payload["grip_location_m"]) not in (int,float)
                    or not math.isfinite(payload["grip_location_m"]) or payload["grip_location_m"] < 0))
                or ("exit_cell" in payload and (type(payload["exit_cell"]) is not dict
                    or set(payload["exit_cell"]) != {"column","row"}
                    or any(type(payload["exit_cell"][key]) is not int or payload["exit_cell"][key] < 0
                           for key in ("column","row"))))
                or (payload.get("action") == "end-run") != ("exit_cell" in payload)):
            raise ArenaBrowserRequestError("Physical-contact Action request is malformed.")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing a physical-contact Action.")
            candidate = self._active
            player = candidate.participants[0].native.being
            actor = player
            if payload.get('actor_handle') is not None:
                actor_id = next((key for key, value in self._view_handles.items()
                                 if value == payload['actor_handle']), None)
                actor = next((row.native.being for row in candidate.participants
                              if row.native.being.id == actor_id), None)
                if self._authored_scenario_id != 'physical-rope-tug-demo' or actor is None:
                    raise ArenaBrowserRequestError('The selected contact actor is unavailable.')
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == payload["handle"]), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("Player-owned perception evidence is unavailable.")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            if payload['action'] in ('grab object','wrest'):
                action,prepared=self._object_grappling_preflight(candidate,player,entity_id,evidence,
                    payload['action'],payload.get('hand'),payload.get('grip_location_m'))
            else:
                action, prepared = self._grappling_preflight(
                    candidate, actor, entity_id, evidence, payload["action"], payload.get("hand"), payload.get("position"),
                    None if "exit_cell" not in payload else
                        (payload["exit_cell"]["column"],payload["exit_cell"]["row"]))
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "Native physical-contact Choice refused; Arena state is unchanged.") from exc
            self._selected_entity_handle = payload["handle"]
            self._trace.native_advance(None, None,
                f"action={payload['action']} duration={prepared.end_time-prepared.start_time:g}s")
            return self._view_unlocked()

    def cancel_pending_contact(self, payload):
        """Let the player withdraw their own one-member contact Action."""
        if payload != {}:
            raise ArenaBrowserRequestError("Contact cancellation accepts an empty request.")
        contact_types = {"touch", "grab", "grab object", "wrest", "break hold",
                         "release grip", "grapple", "grapple escape", "takedown",
                         "reverse", "pin", "trip", "bull rush", "overrun", "end-run"}
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before cancelling an Action.")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            choices = encounter._choice_book._choices
            rows = []
            for choice in choices.values():
                if choice.view.state not in ("accepted", "executing"):
                    continue
                for member in choice.members:
                    action = member.action
                    if (type(action) is Action and action.actor_id == player.id
                            and action.event_type in contact_types):
                        rows.append((action, choice))
            action, choice = max(rows, key=lambda row: (row[0].start_time,
                              row[0].end_time, row[0].id), default=(None, None))
            if action is None:
                raise ArenaBrowserRequestError("You have no pending contact Action to cancel.")
            if len(choice.members) != 1:
                raise ArenaBrowserRequestError(
                    "This contact Action belongs to a multi-Action Choice and cannot be cancelled alone.")
            try:
                if action.id in encounter.pending_action_list:
                    encounter.cancel_action(action.id, reason="player_withdrawal")
                elif choice.view.state == "accepted":
                    encounter._choice_book.undo(choice.view.id)
                else:
                    raise ArenaBrowserRequestError(
                        "The contact Action has already started resolving and cannot be withdrawn.")
            except (ValueError, RuntimeError) as exc:
                if isinstance(exc, ArenaBrowserRequestError):
                    raise
                raise ArenaBrowserRequestError(
                    "The contact Action could not be withdrawn; Encounter state is unchanged.") from exc
            if action.id in self._last_action_program_action_ids:
                self._repeat_action_terminal_status = "cancelled"
            self._trace.native_advance(None, None,
                f"action={action.event_type} player_withdrawal=true")
            return self._view_unlocked()

    def _melee_strike_preflight(self, candidate, player, entity_id, evidence, motion,
                                supported=True, charge=False, weapon_id=None,
                                two_handed=False, shield_bash=False,
                                strategy_values=None):
        if motion not in ("swing", "thrust"):
            raise ArenaBrowserRequestError("Choose the native weapon Swing or Thrust motion.")
        if not supported or not _has_native_transactional_action_contract(MeleeStrike):
            raise ArenaBrowserRequestError("The native melee scheduler or resolver contract is unavailable.")
        if evidence is None or evidence.category != "being" or evidence.present_state != "present":
            raise ArenaBrowserRequestError("Select a currently perceived opposing Being first.")
        encounter = candidate.encounter
        target = encounter.get_being(entity_id) if type(entity_id) is str else None
        if (target is None or entity_id not in encounter.being_list
                or target.id == player.id or not encounter.is_aware(player.id, target.id)):
            raise ArenaBrowserRequestError("The selected target is not an aware participating Being.")
        if not encounter.initiated:
            raise ArenaBrowserRequestError("Move or choose Run to activate the native Encounter before attacking.")
        if encounter.progression_mode != "transactional":
            raise ArenaBrowserRequestError("The native transactional Arena Action pathway is unavailable.")
        # Pending Actions are left intact during declaration preflight. The
        # native ChoiceBook decides whether the new complete choice composes
        # with them; explicit replacement preflights against their cancellation.
        if player.get_hit_points() <= 0 or target.get_hit_points() <= 0:
            raise ArenaBrowserRequestError("Both Beings must have positive native hit points to schedule a strike.")
        weapon_id = (self._initial_ready_weapon_id(candidate, player)
                     if weapon_id is None else weapon_id)
        from weapon import WeaponInstance
        weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
        shield_names = set(candidate.universe.library.weapon_dictionary
                           .get_objects_in_category("Shields"))
        equipped_shield_ids = set(player.shielded_with(candidate.universe).values())
        if (type(weapon) is not WeaponInstance or weapon.id not in player.weapons
                or (weapon.id not in equipped_shield_ids if shield_bash else
                    weapon.id not in player.armed_with(candidate.universe).values())
                or weapon.parent_container_id != player.id or weapon.get_position() is not None
                or (weapon.current.obj_type in shield_names) != shield_bash):
            raise ArenaBrowserRequestError(
                "The selected native weapon or shield is not currently held for the requested attack.")
        if motion not in weapon.get_melee_types():
            raise ArenaBrowserRequestError(f"The native {weapon.current.obj_type} does not support {motion}.")
        reach = effective_melee_reach_meters(player.current, weapon.current)
        feint_source = self._available_feint_source(candidate, player, target.id)
        strategy = (None if strategy_values is None else
                    _validated_armed_combat_strategy(player, weapon, strategy_values))
        action = MeleeStrike(encounter, player.id, target.id, weapon.id,
                             motion=motion, reach=reach,
                             feint_source_action_id=feint_source, charge=charge,
                             two_handed=two_handed, shield_bash=shield_bash,
                             strategy=strategy)
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(
                f"Native {motion} Choice is unavailable under the current Encounter state.") from exc
        distance = encounter.distance_between_beings(player.id, target.id)
        return action, weapon, prepared, distance, reach

    def _object_strike_preflight(self, candidate, player, entity_id, evidence, motion,
                                 supported=True, weapon_id=None, two_handed=False,
                                 strategy_values=None):
        if motion not in ('swing', 'thrust'):
            raise ArenaBrowserRequestError('Choose the native Swing or Thrust motion.')
        if not supported or not _has_native_transactional_action_contract(Action):
            raise ArenaBrowserRequestError('The native Object-strike scheduler or resolver is unavailable.')
        if type(two_handed) is not bool:
            raise ArenaBrowserRequestError('Two-handed Object-strike grip must be an explicit Boolean.')
        if evidence is None or evidence.category not in ('being','object','weapon','armor'):
            raise ArenaBrowserRequestError('Select a currently perceived Object first.')
        encounter = candidate.encounter
        target = candidate.universe.get_object_by_id(entity_id) if type(entity_id) is str else None
        from being import BeingInstance
        from object import ObjectInstance
        from weapon import WeaponInstance
        from armor import ArmorInstance
        if type(target) not in (BeingInstance, ObjectInstance, WeaponInstance, ArmorInstance) or not encounter.is_aware(player.id, target.id):
            raise ArenaBrowserRequestError('The selected target is not an observer-authorized native Object.')
        if type(target) is not BeingInstance and (type(target.current.hardness) not in (int,float)
                or target.current.hardness < 0 or target.current.hit_points <= 0):
            raise ArenaBrowserRequestError('The Object has no supported material hardness and positive hit points.')
        holder = None
        parent_id = target.parent_container_id
        seen_containers = set()
        while parent_id is not None and parent_id not in seen_containers:
            seen_containers.add(parent_id)
            parent = candidate.universe.get_object_by_id(parent_id)
            if parent is None:
                break
            if isinstance(parent, BeingInstance):
                holder = parent
                break
            parent_id = parent.parent_container_id
        if holder is not None:
            size_category = (None if type(target) is BeingInstance
                             else target.current.size_category())
            size_category = {'D':'diminutive','T':'tiny','S':'small','M':'medium',
                'L':'large','H':'huge','G':'gargantuan','C':'colossal'}.get(
                    size_category,size_category)
            if (type(target) is not BeingInstance
                    and (type(size_category) is not str
                         or type(holder.strategy.defense) is not int)):
                raise ArenaBrowserRequestError('Attended Object strike requires the adopted object-size and holder-defense facts.')
        if not encounter.initiated or encounter.progression_mode != 'transactional':
            raise ArenaBrowserRequestError('Activate the native Encounter before striking an Object.')
        weapon_id = (self._initial_ready_weapon_id(candidate, player)
                     if weapon_id is None else weapon_id)
        weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
        from weapon import WeaponInstance
        if (type(weapon) is not WeaponInstance or weapon.current.hit_points <= 0
                or weapon.id not in player.armed_with(candidate.universe).values()
                or weapon.parent_container_id != player.id or weapon.get_position() is not None):
            raise ArenaBrowserRequestError('Strike an Object requires a usable, actually held Weapon.')
        if motion not in weapon.get_melee_types():
            raise ArenaBrowserRequestError(f'The native {weapon.current.obj_type} does not support {motion}.')
        from hand_resources import functional_hands
        hands = functional_hands(player.current.body_parts,
            getattr(getattr(player.current, 'states', None), 'states', {}))
        weapon_hand = next((hand for hand in ('left hand', 'right hand')
                            if player.current.body_parts.get(hand) == weapon.id), None)
        if weapon_hand is None:
            raise ArenaBrowserRequestError('Object strike requires the Weapon in a represented hand.')
        actor_size = {None: None, 'diminutive': 'D', 'tiny': 'T', 'small': 'S',
            'medium': 'M', 'large': 'L', 'huge': 'H', 'gargantuan': 'G',
            'colossal': 'C'}.get(player.size_category)
        size_order = 'DTSMLHGC'
        weapon_size = weapon.get_weapon_size()
        if two_handed:
            other_hand = 'left hand' if weapon_hand == 'right hand' else 'right hand'
            other_object_id = player.current.body_parts.get(other_hand)
            other_object = (None if other_object_id is None else
                candidate.universe.get_object_by_id(other_object_id))
            shield_names = set(candidate.universe.library.weapon_dictionary
                               .get_objects_in_category('Shields'))
            size_delta = (None if actor_size not in tuple(size_order) or weapon_size not in tuple(size_order)
                          else size_order.index(weapon_size) - size_order.index(actor_size))
            if (weapon_hand not in hands or other_hand not in hands
                    or size_delta is None or size_delta > 1
                    or (other_object_id is not None and
                        (other_object is None or other_object.current.obj_type not in shield_names
                         or 'buckler' not in other_object.current.obj_type.casefold()))):
                raise ArenaBrowserRequestError(
                    'Two-handed Object strike requires two functional hands, known Being and Weapon sizes, and a free other hand or buckler.')
        elif actor_size in tuple(size_order) and weapon_size in tuple(size_order):
            size_delta = size_order.index(weapon_size) - size_order.index(actor_size)
            if size_delta > 1:
                raise ArenaBrowserRequestError('The Weapon is more than one size category larger than the Being.')
            if size_delta == 1:
                raise ArenaBrowserRequestError('A Weapon one size larger than the Being requires two hands.')
        from melee_combat import effective_melee_reach_meters
        reach = effective_melee_reach_meters(player.current, weapon.current)
        action = Action(candidate.universe, encounter.time, encounter.time + 1,
                        'strike object', player.id, target.id, weapon.id,
                        strategy=(None if strategy_values is None else
                            _validated_armed_combat_strategy(player, weapon, strategy_values)))
        action.object_motion = motion
        action.reach = reach
        action.two_handed = two_handed
        native_timing = weapon.St() if motion == 'swing' else weapon.Tt()
        action.end_time = encounter.time + max(1, native_timing - action.strategy.timing_adjustment())
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError('Native Strike an object Choice is unavailable.') from exc
        target_position = target.get_position()
        if target_position is None and holder is not None:
            target_position = holder.get_position()
        distance = (None if player.get_position() is None or target_position is None
                    else math.dist(player.get_position().as_tuple(), target_position.as_tuple()))
        return action, prepared, distance, reach

    def choose_object_strike(self, payload, *, preview=False):
        if (type(payload) is not dict or set(payload) not in
                (frozenset({'handle','motion'}), frozenset({'handle','motion','weapon_handle'}),
                 frozenset({'handle','motion','two_handed'}),
                 frozenset({'handle','motion','weapon_handle','two_handed'}),
                 frozenset({'handle','motion','strategy'}),
                 frozenset({'handle','motion','weapon_handle','strategy'}),
                 frozenset({'handle','motion','two_handed','strategy'}),
                 frozenset({'handle','motion','weapon_handle','two_handed','strategy'}))
                or ('two_handed' in payload and type(payload['two_handed']) is not bool)
                or ('strategy' in payload and type(payload['strategy']) is not dict)):
            raise ArenaBrowserRequestError('Strike an object requires a perceived target handle, motion, and optional held Weapon handle.')
        handle, motion = payload['handle'], payload['motion']
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError('Generate an Encounter before striking an Object.')
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key,value in self._view_handles.items() if value == handle), None)
            ledger = object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError('Player perception evidence is unavailable.')
            evidence = None if entity_id is None else next((row for row in ledger.current if row.entity_id == entity_id),None)
            weapon_id = (None if 'weapon_handle' not in payload else next(
                (key for key, value in self._view_handles.items()
                 if value == payload['weapon_handle']), None))
            if 'weapon_handle' in payload and weapon_id is None:
                raise ArenaBrowserRequestError('Selected Weapon handle is not in current observer evidence.')
            action, prepared, distance, reach = self._object_strike_preflight(
                candidate,player,entity_id,evidence,motion,weapon_id=weapon_id,
                two_handed=payload.get('two_handed', False),
                strategy_values=payload.get('strategy'))
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError('Native Strike an object Choice was refused; Arena state is unchanged.') from exc
            self._selected_entity_handle = handle
            self._trace.native_advance(None,None,
                f'action=strike_object motion={motion} duration={prepared.end_time-prepared.start_time:g}s')
            return self._view_unlocked()

    def _disarm_preflight(self,candidate,player,entity_id,evidence,motion,unarmed=False,take_hand=None):
        if motion not in ('swing','thrust') or evidence is None or evidence.category!='object' or evidence.present_state!='carried':
            raise ArenaBrowserRequestError('Select a perceived weapon held by the opposing Being.')
        owner_id=evidence.owner_id
        encounter=candidate.encounter
        defender=encounter.get_being(owner_id) if type(owner_id) is str else None
        weapon=candidate.universe.get_object_by_id(entity_id) if type(entity_id) is str else None
        from weapon import WeaponInstance
        if (defender is None or defender is player or type(weapon) is not WeaponInstance
                or weapon.id not in defender.armed_with(candidate.universe).values()):
            raise ArenaBrowserRequestError('The selected Object is not an opposing Being\'s currently held weapon.')
        if not encounter.initiated or encounter.progression_mode!='transactional':
            raise ArenaBrowserRequestError('Activate the native Encounter before Disarm.')
        if unarmed:
            if (player.current.skills.get_skill_level('unarmed combat') or 0)<=0:
                raise ArenaBrowserRequestError('Unarmed Disarm requires Unarmed combat skill.')
            if not any(hand in ('left hand','right hand') and value is None
                       for hand,value in player.current.body_parts.items()):
                raise ArenaBrowserRequestError('Unarmed Disarm requires an available arm.')
            if (take_hand is not None and (take_hand not in ('left hand','right hand')
                    or player.current.body_parts.get(take_hand) is not None)):
                raise ArenaBrowserRequestError('Selected Disarm take hand is not currently available.')
            from melee_combat import reference_arm_length_inches,INCHES_TO_METERS
            reach=reference_arm_length_inches(height_inches=player.current.height,
                length_inches=player.current.length,size_category=getattr(player,'size_category',None))*INCHES_TO_METERS
            timing={'swing':4,'thrust':3}[motion]
            instrument_id=None
        else:
            attacking_id=self._initial_ready_dagger_id(candidate,player)
            attacking=candidate.universe.get_object_by_id(attacking_id) if type(attacking_id) is str else None
            if (type(attacking) is not WeaponInstance or attacking.current.hit_points<=0
                    or attacking.id not in player.armed_with(candidate.universe).values()):
                raise ArenaBrowserRequestError('Disarm requires a usable weapon actually held by the player.')
            if (player.current.skills.weapon_skills.get(attacking.original.obj_type,0)<=1
                    or motion not in attacking.get_melee_types()):
                raise ArenaBrowserRequestError('Armed Disarm requires advanced native skill and a supported motion.')
            from melee_combat import effective_melee_reach_meters
            reach=effective_melee_reach_meters(player.current,attacking.current)
            timing=attacking.St() if motion=='swing' else attacking.Tt()
            instrument_id=attacking.id
        action=Action(candidate.universe,encounter.time,encounter.time+1,'disarm',player.id,defender.id,instrument_id)
        action.disarm_weapon_id=weapon.id;action.disarm_motion=motion
        if unarmed and take_hand is not None: action.disarm_hand=take_hand
        action.reach=reach
        action.end_time=encounter.time+max(1,timing-action.strategy.timing_adjustment())
        try:prepared=encounter.prepare_action(action)
        except Exception as exc:raise ArenaBrowserRequestError('Native Disarm prerequisites are not satisfied.') from exc
        return action,prepared,defender

    def choose_disarm(self,payload, *, preview=False):
        if (type(payload) is not dict or not {'handle','motion'}<=set(payload)
                or set(payload)-{'handle','motion','unarmed','hand'}
                or ('unarmed' in payload and type(payload['unarmed']) is not bool)):
            raise ArenaBrowserRequestError('Disarm requires a perceived held-weapon handle and attack motion.')
        handle,motion=payload['handle'],payload['motion'];unarmed=payload.get('unarmed',False)
        take_hand=payload.get('hand')
        if take_hand is not None and (not unarmed or take_hand not in ('left hand','right hand')):
            raise ArenaBrowserRequestError('A Disarm take hand is available only for unarmed Disarm.')
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError('Generate an Encounter first.')
            candidate=self._active;player=candidate.participants[0].native.being
            entity_id=next((key for key,value in self._view_handles.items() if value==handle),None)
            ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            if ledger is None or ledger.observer_id!=player.id:raise ArenaBrowserRequestError('Player perception evidence is unavailable.')
            evidence=None if entity_id is None else next((row for row in ledger.current if row.entity_id==entity_id),None)
            action,prepared,_=self._disarm_preflight(candidate,player,entity_id,evidence,motion,unarmed,take_hand)
            if preview:
                return self._preview_single_action(action)
            try:candidate.encounter.schedule_action(action)
            except Exception as exc:raise ArenaBrowserRequestError('Native Disarm Choice refused; Arena state is unchanged.') from exc
            self._selected_entity_handle=handle
            self._trace.native_advance(None,None,f'action=disarm mode={"unarmed" if unarmed else "armed"} motion={motion} duration={prepared.end_time-prepared.start_time:g}s')
            return self._view_unlocked()

    def choose_disarm_landing(self,payload):
        if (type(payload) is not dict or set(payload)!={'handle','column','row'}
                or type(payload.get('handle')) is not str
                or type(payload.get('column')) is not int or type(payload.get('row')) is not int):
            raise ArenaBrowserRequestError('Choose a clear represented hex for the pending Disarm landing.')
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError('Generate an Encounter first.')
            candidate=self._active;player=candidate.participants[0].native.being
            entity_id=next((key for key,value in self._view_handles.items() if value==payload['handle']),None)
            from arena_perception import ArenaPerceptionLedger
            ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            evidence=None if type(ledger) is not ArenaPerceptionLedger else next(
                (row for row in ledger.current if row.entity_id==entity_id),None)
            if evidence is None or evidence.category!='object' or evidence.present_state!='carried':
                raise ArenaBrowserRequestError('Disarm landing requires your current observed Weapon handle.')
            try:
                from atomic_publication import choose_disarm_landing
                choose_disarm_landing(candidate.encounter,entity_id,payload['column'],payload['row'])
            except Exception as exc:
                raise ArenaBrowserRequestError('Native Disarm landing choice refused; Arena state is unchanged.') from exc
            self._trace.native_advance(None,None,
                f'action=disarm_landing cell=({payload["column"]},{payload["row"]})')
            return self._view_unlocked()

    def _break_weapon_preflight(self,candidate,player,entity_id,evidence):
        if evidence is None or evidence.category!='being' or evidence.present_state!='present':
            raise ArenaBrowserRequestError('Select a perceived opposing Being first.')
        encounter=candidate.encounter
        defender=encounter.get_being(entity_id) if type(entity_id) is str else None
        if defender is None or defender is player or not encounter.is_aware(player.id,defender.id):
            raise ArenaBrowserRequestError('Break weapon requires an aware opposing Being.')
        ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
        strike=self._visible_incoming_strike(candidate,player,defender,ledger)
        if strike is None:
            raise ArenaBrowserRequestError('No currently perceived pending attack by this Being targets the player.')
        weapon_evidence=None if ledger is None else next(
            (row for row in ledger.current if row.entity_id==strike.instrument_id),None)
        if (weapon_evidence is None or weapon_evidence.category not in ('object','weapon')
                or weapon_evidence.present_state!='carried'
                or weapon_evidence.owner_id!=defender.id):
            raise ArenaBrowserRequestError('The attacking weapon is not currently identified in player-owned perception.')
        attacking_id=self._initial_ready_dagger_id(candidate,player)
        attacking=candidate.universe.get_object_by_id(attacking_id) if type(attacking_id) is str else None
        from weapon import WeaponInstance
        if (type(attacking) is not WeaponInstance or attacking.current.hit_points<=0
                or attacking.id not in player.armed_with(candidate.universe).values()
                or player.current.skills.weapon_skills.get(attacking.original.obj_type,0)<=1):
            raise ArenaBrowserRequestError('Break weapon requires an actually held, usable weapon with advanced skill.')
        if 'swing' not in attacking.get_melee_types():
            raise ArenaBrowserRequestError('The held weapon does not support the adopted Break weapon swing.')
        from melee_combat import effective_melee_reach_meters
        action=Action(candidate.universe,encounter.time,encounter.time+1,'break weapon',
                      player.id,defender.id,attacking.id)
        action.break_weapon_id=strike.instrument_id;action.break_motion='swing'
        action.reach=effective_melee_reach_meters(player.current,attacking.current)
        action.end_time=encounter.time+max(1,attacking.St()-action.strategy.timing_adjustment())
        try:prepared=encounter.prepare_action(action)
        except Exception as exc:raise ArenaBrowserRequestError(str(exc)) from exc
        return action,prepared,strike

    def _unarmed_break_weapon_preflight(self,candidate,player,entity_id,evidence):
        if evidence is None or evidence.category!='being' or evidence.present_state!='present':
            raise ArenaBrowserRequestError('Select a perceived opposing Being first.')
        encounter=candidate.encounter
        defender=encounter.get_being(entity_id) if type(entity_id) is str else None
        if defender is None or defender is player or not encounter.is_aware(player.id,defender.id):
            raise ArenaBrowserRequestError('Unarmed Break weapon requires an aware opposing Being.')
        if (player.get_skill_level('unarmed combat') or 0) <= 0:
            raise ArenaBrowserRequestError('Unarmed Break weapon requires positive Unarmed combat skill.')
        from hand_resources import functional_hands
        hands=functional_hands(player.current.body_parts,
            getattr(getattr(player.current,'states',None),'states',{}))
        free=[hand for hand in ('left hand','right hand')
              if hand in hands and player.current.body_parts.get(hand) is None]
        if not free:
            raise ArenaBrowserRequestError('Unarmed Break weapon requires a free functional arm.')
        ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
        strike=self._visible_incoming_strike(candidate,player,defender,ledger)
        if strike is None:
            raise ArenaBrowserRequestError('No currently perceived pending attack by this Being targets the player.')
        weapon_evidence=None if ledger is None else next(
            (row for row in ledger.current if row.entity_id==strike.instrument_id),None)
        if (weapon_evidence is None or weapon_evidence.category not in ('object','weapon')
                or weapon_evidence.present_state!='carried' or weapon_evidence.owner_id!=defender.id):
            raise ArenaBrowserRequestError('The attacking weapon is not currently identified in player-owned perception.')
        arm=candidate.universe.library.weapon_dictionary.get_object_definition('Arm')
        if arm is None:
            raise ArenaBrowserRequestError('The native Arm Swing profile is unavailable.')
        from melee_combat import effective_melee_reach_meters
        action=Action(candidate.universe,encounter.time,encounter.time+1,'break weapon',
            player.id,defender.id,None)
        action.break_weapon_id=strike.instrument_id
        action.break_motion='swing'
        action.break_unarmed=True
        action.break_arm_hand=free[0]
        action.reach=effective_melee_reach_meters(player.current,arm)
        action.end_time=encounter.time+max(1,arm.St()-action.strategy.timing_adjustment())
        try:prepared=encounter.prepare_action(action)
        except Exception as exc:raise ArenaBrowserRequestError(str(exc)) from exc
        return action,prepared,strike

    def choose_unarmed_break_weapon(self,payload, *, preview=False):
        if type(payload) is not dict or set(payload)!={'handle'} or type(payload['handle']) is not str:
            raise ArenaBrowserRequestError('Unarmed Break weapon accepts one currently perceived opponent handle.')
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError('Generate an Encounter first.')
            candidate=self._active;player=candidate.participants[0].native.being
            entity_id=next((key for key,value in self._view_handles.items() if value==payload['handle']),None)
            ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            evidence=None if ledger is None else next((row for row in ledger.current if row.entity_id==entity_id),None)
            action,prepared,strike=self._unarmed_break_weapon_preflight(candidate,player,entity_id,evidence)
            if preview:
                return self._preview_single_action(action)
            try:candidate.encounter.schedule_action(action)
            except Exception as exc:raise ArenaBrowserRequestError('Native Unarmed Break weapon Choice refused; Arena state is unchanged.') from exc
            self._selected_entity_handle=payload['handle']
            self._trace.native_advance(None,None,
                f'action=break_weapon_unarmed target_weapon={strike.instrument_id} duration={prepared.end_time-prepared.start_time:g}s')
            return self._view_unlocked()

    def choose_break_weapon(self,payload, *, preview=False):
        if type(payload) is not dict or set(payload)!={'handle'} or type(payload['handle']) is not str:
            raise ArenaBrowserRequestError('Break weapon accepts one currently perceived opponent handle.')
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError('Generate an Encounter first.')
            candidate=self._active;player=candidate.participants[0].native.being
            entity_id=next((key for key,value in self._view_handles.items() if value==payload['handle']),None)
            ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            if ledger is None or ledger.observer_id!=player.id:raise ArenaBrowserRequestError('Player perception evidence is unavailable.')
            evidence=None if entity_id is None else next((row for row in ledger.current if row.entity_id==entity_id),None)
            action,prepared,strike=self._break_weapon_preflight(candidate,player,entity_id,evidence)
            if preview:
                return self._preview_single_action(action)
            try:candidate.encounter.schedule_action(action)
            except Exception as exc:raise ArenaBrowserRequestError('Native Break weapon Choice refused; Arena state is unchanged.') from exc
            self._selected_entity_handle=payload['handle']
            self._trace.native_advance(None,None,
                f'action=break_weapon weapon={strike.instrument_id} duration={prepared.end_time-prepared.start_time:g}s')
            return self._view_unlocked()

    def choose_in_situ_position(self, payload, *, preview=False):
        if (type(payload) is not dict or set(payload) != {"action", "value"}
                or payload["action"] not in ("change facing", "change posture")):
            raise ArenaBrowserRequestError("In-situ position change requires an Action and its selected value")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before changing facing or posture")
            candidate=self._active
            encounter=candidate.encounter
            player=candidate.participants[0].native.being
            if not encounter.initiated or encounter.progression_mode!="transactional":
                raise ArenaBrowserRequestError("Activate the native Encounter before changing facing or posture")
            if encounter._choice_book.actor_planned_now(player.id):
                raise ArenaBrowserRequestError("Use the native Multiple-action composer to combine this with another Action")
            action=Action(candidate.universe,encounter.time,encounter.time+1,
                payload["action"],player.id,None,None)
            if payload["action"]=="change facing":
                if type(payload["value"]) is not int:
                    raise ArenaBrowserRequestError("Change facing requires a native heading number")
                action.new_facing=payload["value"]
            else:
                if type(payload["value"]) is not str:
                    raise ArenaBrowserRequestError("Change posture requires a native posture name")
                action.new_posture=payload["value"]
            if preview:
                return self._preview_single_action(action)
            try:
                prepared=encounter.prepare_action(action)
                encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            self._trace.native_advance(None,None,
                f"action={payload['action'].replace(' ','_')} value={payload['value']} duration={prepared.end_time-prepared.start_time:g}s")
            return self._view_unlocked()

    def _feint_preflight(self, candidate, player, entity_id, evidence, motion,
                         supported=True, unarmed=False, body_region=None):
        if motion not in ("swing", "thrust"):
            raise ArenaBrowserRequestError("Choose a represented Swing or Thrust motion.")
        if not supported or not _has_native_transactional_action_contract(Action):
            raise ArenaBrowserRequestError("The native Feint scheduler or resolver contract is unavailable.")
        if evidence is None or evidence.category != "being" or evidence.present_state != "present":
            raise ArenaBrowserRequestError("Select an aware opposing Being first.")
        encounter = candidate.encounter
        target = encounter.get_being(entity_id) if type(entity_id) is str else None
        if (target is None or target.id == player.id or entity_id not in encounter.being_list
                or not encounter.is_aware(player.id, target.id)):
            raise ArenaBrowserRequestError("Feint requires an aware participating opposing Being.")
        if not encounter.initiated or encounter.progression_mode != "transactional":
            raise ArenaBrowserRequestError("Activate the native Encounter before choosing Feint.")
        latest_feint = self._player_feint_action(candidate, player)
        if latest_feint is not None and self._melee_action_pending(candidate, latest_feint):
            raise ArenaBrowserRequestError("A native Feint is already resolving for the player.")
        if encounter._choice_book.actor_planned_now(player.id):
            raise ArenaBrowserRequestError("The player already has a native Action accepted or resolving.")
        if player.get_hit_points() <= 0 or target.get_hit_points() <= 0:
            raise ArenaBrowserRequestError("Both Beings must have positive native hit points to schedule Feint.")
        instrument_id = None
        if unarmed:
            if ((player.current.skills.get_skill_level('unarmed combat') or 0) <= 0
                    or body_region not in ('Arm', 'Leg')):
                raise ArenaBrowserRequestError(
                    "Unarmed Feint requires Unarmed combat skill and a represented Arm or Leg profile.")
            weapon = candidate.universe.library.weapon_dictionary.objects.get(body_region)
            if weapon is None or weapon.attacks.get('S' if motion == 'swing' else 'T', {}).get('t') is None:
                raise ArenaBrowserRequestError("The selected body profile does not support that motion.")
        else:
            weapon_id = self._initial_ready_dagger_id(candidate, player)
            from weapon import WeaponInstance
            weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
            if (type(weapon) is not WeaponInstance or weapon.id not in player.weapons
                    or weapon.id not in player.armed_with(candidate.universe).values()
                    or weapon.parent_container_id != player.id or weapon.get_position() is not None
                    or weapon.current.obj_type != "Dagger"):
                raise ArenaBrowserRequestError("Armed Feint requires the API-created Dagger to be held and readied.")
            if motion not in weapon.get_melee_types():
                raise ArenaBrowserRequestError(f"The native Dagger does not support {motion}.")
            if (player.current.skills.weapon_skills.get(weapon.original.obj_type, 0) or 0) <= 1:
                raise ArenaBrowserRequestError("Armed Feint requires advanced skill with the selected weapon.")
            instrument_id = weapon.id
        native_timing = weapon.St() if motion == "swing" else weapon.Tt()
        if type(native_timing) not in (int, float) or not math.isfinite(native_timing) or native_timing <= 0:
            raise ArenaBrowserRequestError("The selected Feint motion has no supported timing.")
        action = Action(candidate.universe, encounter.time, encounter.time + 1,
                        "feint", player.id, target.id, instrument_id)
        action.feint_motion = motion
        if unarmed:
            action.body_region = body_region
        action.reach = effective_melee_reach_meters(
            player.current, weapon if unarmed else weapon.current)
        duration = max(1, math.ceil(native_timing / 2) - action.strategy.timing_adjustment())
        action.end_time = encounter.time + duration
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(
                "Native Feint Choice is unavailable under the current Encounter state.") from exc
        return action, prepared

    def choose_feint(self, payload, *, preview=False):
        if (type(payload) is not dict or not {"handle", "motion"} <= set(payload)
                or set(payload) - {"handle", "motion", "unarmed", "body_region"}
                or ("unarmed" in payload and type(payload["unarmed"]) is not bool)):
            raise ArenaBrowserRequestError("Feint requires one perceived Being handle and a supported motion")
        handle, motion = payload["handle"], payload["motion"]
        unarmed = payload.get("unarmed", False)
        body_region = payload.get("body_region")
        if unarmed != (body_region is not None):
            raise ArenaBrowserRequestError("Unarmed Feint must identify its represented Arm or Leg profile")
        if type(handle) is not str or type(motion) is not str:
            raise ArenaBrowserRequestError("Feint target and motion must be text")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Feint")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            action, prepared = self._feint_preflight(
                candidate, player, entity_id, evidence, motion,
                unarmed=unarmed, body_region=body_region)
            if preview:
                return self._preview_single_action(action)
            # Action IDs are durable Encounter identity, so a legal post-load
            # choice must not receive a fresh uuid4.  The count derives only
            # from already registered native Feints and is identical after a
            # strict restore; the Encounter ID supplies the stable namespace.
            from native_live_history import feint_actor, feint_count_store
            counts = feint_count_store(candidate.universe)
            sequence = 1 + (counts.get(player.id, 0) if counts is not None else sum(
                feint_actor(event) == player.id
                for event in candidate.universe.event_history.values()))
            action.id = f"{candidate.encounter.id}/arena-player-feint/{sequence}"
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Feint Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=feint mode={'unarmed' if unarmed else 'armed'} motion={motion} duration={prepared.end_time-prepared.start_time:g}s")
            return self._view_unlocked()

    def _coup_de_grace_preflight(self, candidate, player, entity_id, evidence, motion,
                                 strategy_values=None):
        if motion not in ('swing','thrust') or evidence is None or evidence.category != 'being' or evidence.present_state != 'present':
            raise ArenaBrowserRequestError('Choose a perceived helpless Being and a supported weapon motion.')
        encounter = candidate.encounter
        target = encounter.get_being(entity_id) if type(entity_id) is str else None
        if target is None or target is player or not encounter.is_aware(player.id,target.id):
            raise ArenaBrowserRequestError('Coup de grace requires an aware opposing Being.')
        if not encounter.initiated or encounter.progression_mode != 'transactional':
            raise ArenaBrowserRequestError('Activate the native Encounter before choosing Coup de grace.')
        if not target.is_helpless() or player.is_helpless():
            raise ArenaBrowserRequestError('Coup de grace requires a helpless target and an able Actor.')
        weapon_id = self._initial_ready_dagger_id(candidate,player)
        from weapon import WeaponInstance
        weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
        if (type(weapon) is not WeaponInstance or weapon.current.hit_points <= 0
                or weapon.id not in player.armed_with(candidate.universe).values()):
            raise ArenaBrowserRequestError('Coup de grace requires a usable, actually held Dagger.')
        if motion not in weapon.get_melee_types():
            raise ArenaBrowserRequestError(f'The native Dagger does not support {motion}.')
        from melee_combat import effective_melee_reach_meters
        action = Action(candidate.universe, encounter.time, encounter.time+1,
                        'coup de grace',player.id,target.id,weapon.id)
        strategy_values = {} if strategy_values is None else strategy_values
        limits = _armed_combat_strategy_limits(player, weapon)
        # Coup is an automatic critical: an Attack allocation cannot improve
        # its hit, and a helpless target has no defensive allocation. Timing
        # and weapon damage remain native Strategy inputs.
        coup_limits = {**limits, "attack": 0, "defense": 0}
        action.strategy = _validated_armed_combat_strategy(player, weapon,
            strategy_values)
        if action.strategy.attack or action.strategy.defense:
            raise ArenaBrowserRequestError(
                'Coup de grace is an automatic critical against a helpless target; Attack and Defense allocations do not apply.')
        if action.strategy.extra_damage > coup_limits["extra_damage"]:
            raise ArenaBrowserRequestError('Coup de grace extra damage exceeds its native limit.')
        action.coup_motion = motion
        action.reach = effective_melee_reach_meters(player.current,weapon.current)
        timing = weapon.St() if motion == 'swing' else weapon.Tt()
        action.end_time = encounter.time + max(1,timing-action.strategy.timing_adjustment())
        try: prepared = encounter.prepare_action(action)
        except Exception as exc: raise ArenaBrowserRequestError('Native Coup de grace prerequisites are not satisfied.') from exc
        return action,prepared

    def choose_coup_de_grace(self,payload, *, preview=False):
        if (type(payload) is not dict or not {'handle','motion'} <= set(payload)
                or set(payload) - {'handle','motion','strategy'}
                or ('strategy' in payload and type(payload['strategy']) is not dict)):
            raise ArenaBrowserRequestError('Coup de grace requires a perceived target handle and motion.')
        handle,motion=payload['handle'],payload['motion']
        with self._lock:
            if self._active is None: raise ArenaBrowserRequestError('Generate an Encounter first.')
            candidate=self._active;player=candidate.participants[0].native.being
            entity_id=next((key for key,value in self._view_handles.items() if value==handle),None)
            ledger=object.__getattribute__(player,'__dict__').get('_arena_perception_ledger')
            evidence=None if ledger is None else next((row for row in ledger.current if row.entity_id==entity_id),None)
            action,prepared=self._coup_de_grace_preflight(candidate,player,entity_id,evidence,motion,
                payload.get('strategy',{}))
            approach_plan=self._melee_approach_plan(candidate,player,action)
            if preview:
                return self._preview_single_action(action)
            try:candidate.encounter.schedule_action(action)
            except Exception as exc:raise ArenaBrowserRequestError('Native Coup de grace Choice refused; state unchanged.') from exc
            if approach_plan is not None:
                self._movement_sequence+=1
                self._movement_plan=approach_plan
            self._selected_entity_handle=handle
            self._trace.native_advance(None,None,f'action=coup_de_grace motion={motion} duration={prepared.end_time-prepared.start_time:g}s')
            return self._view_unlocked()

    def choose_melee_strike(self, payload, *, preview=False):
        allowed = {"handle", "motion", "charge", "weapon_handle", "two_handed",
                   "shield_bash", "strategy"}
        if (type(payload) is not dict or not {"handle", "motion"} <= set(payload)
                or set(payload) - allowed
                or ("charge" in payload and type(payload["charge"]) is not bool)
                or ("two_handed" in payload and type(payload["two_handed"]) is not bool)
                or ("shield_bash" in payload and type(payload["shield_bash"]) is not bool)
                or ("strategy" in payload and type(payload["strategy"]) is not dict)):
            raise ArenaBrowserRequestError("melee attack requires a perceived target, motion, and supported weapon/grip options")
        handle, motion = payload["handle"], payload["motion"]
        if type(handle) is not str or type(motion) is not str:
            raise ArenaBrowserRequestError("melee target and motion must be text")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing a melee attack")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            weapon_id = (None if "weapon_handle" not in payload else next(
                (key for key, value in self._view_handles.items()
                 if value == payload["weapon_handle"]), None))
            if "weapon_handle" in payload and weapon_id is None:
                raise ArenaBrowserRequestError("Selected Weapon handle is not in current observer evidence.")
            action, _, prepared, _, _ = self._melee_strike_preflight(
                candidate, player, entity_id, evidence, motion,
                charge=payload.get("charge", False), weapon_id=weapon_id,
                two_handed=payload.get("two_handed", False),
                shield_bash=payload.get("shield_bash", False),
                strategy_values=payload.get("strategy"))
            approach_plan = (None if payload.get("charge", False) else
                self._melee_approach_plan(candidate, player, action))
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native melee Choice was not accepted; Arena state is unchanged") from exc
            if approach_plan is not None:
                self._movement_sequence += 1
                self._movement_plan = approach_plan
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=melee_strike motion={motion} duration={prepared.end_time-prepared.start_time:g}s")
            return self._view_unlocked()

    def _player_dodge_preflight(self, candidate, player, entity_id, evidence,
                                supported=True, allow_composition=False):
        if not supported or not _has_native_transactional_action_contract(MeleeDefense):
            raise ArenaBrowserRequestError("The native MeleeDefense scheduler or resolver contract is unavailable.")
        if evidence is None or evidence.category != "being" or evidence.present_state != "present":
            raise ArenaBrowserRequestError("Select the currently perceived attacker first.")
        encounter = candidate.encounter
        attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
        if (attacker is None or attacker.id == player.id
                or not encounter.is_aware(player.id, attacker.id)):
            raise ArenaBrowserRequestError("The selected Entity is not an aware participating attacker.")
        if not encounter.initiated or encounter.progression_mode != "transactional":
            raise ArenaBrowserRequestError("Activate the native Encounter before choosing Dodge.")
        if not allow_composition and encounter._choice_book.actor_planned_now(player.id):
            raise ArenaBrowserRequestError("The player already has a native Action accepted or resolving.")
        current_defense = self._latest_melee_defense(candidate, player)
        if self._melee_defense_pending(candidate, current_defense):
            raise ArenaBrowserRequestError("A player Dodge is already preparing or committed.")
        prepared = self._retained_defense(candidate, player, "dodge")
        if prepared is None:
            raise ArenaBrowserRequestError("Prepare a native Dodge first; an unprepared Dodge cannot be assigned to a strike.")
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
        if strike is None:
            raise ArenaBrowserRequestError(
                "No currently perceived, pending native strike from this Being can be designated for Dodge.")
        action = MeleeDefense(encounter, player.id, attacker.id, kind="dodge",
                              target_action_id=strike.id,
                              prepared_defense_action_id=prepared.id)
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(
                "The native two-second Dodge cannot be ready before this strike's impact.") from exc
        return action, prepared, strike

    def choose_dodge(self, payload, *, preview=False):
        if (type(payload) is dict and set(payload) == {"defense", "timing"}):
            return self.prepare_dodge(payload)
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Dodge preparation requires defense/timing allocation; use requires one perceived attacker handle")
        handle = payload["handle"]
        if type(handle) is not str:
            raise ArenaBrowserRequestError("Dodge attacker handle must be text")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Dodge")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            action, prepared, _strike = self._player_dodge_preflight(
                candidate, player, entity_id, evidence)
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Dodge Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = handle
            self._trace.native_advance(None, None,
                f"action=player_defense kind=dodge preparation="
                f"{dict(prepared.initialization)['ready_at']-prepared.start_time:g}s")
            return self._view_unlocked()

    def choose_parry(self, payload, *, preview=False):
        if type(payload) is not dict:
            raise ArenaBrowserRequestError("Parry request must be an object")
        if set(payload) == {"weapon_handle", "motion"}:
            weapon_handle, motion = payload["weapon_handle"], payload["motion"]
            if type(weapon_handle) is not str or motion not in ("swing", "thrust"):
                raise ArenaBrowserRequestError("Parry preparation requires an equipped weapon and selected swing/thrust timing")
            with self._lock:
                if self._active is None:
                    raise ArenaBrowserRequestError("Generate an Encounter before preparing Parry")
                candidate = self._active
                encounter = candidate.encounter
                player = candidate.participants[0].native.being
                weapon_id = next((key for key, value in self._view_handles.items()
                                  if value == weapon_handle), None)
                from weapon import WeaponInstance
                weapon = candidate.universe.get_object_by_id(weapon_id) if type(weapon_id) is str else None
                if (type(weapon) is not WeaponInstance or weapon.id not in player.armed_with(candidate.universe).values()
                        or player.get_weapon_skill_level(weapon.original.obj_type) <= 1):
                    raise ArenaBrowserRequestError("Parry requires an actually held weapon with advanced native skill")
                if not encounter.initiated or encounter.progression_mode != "transactional":
                    raise ArenaBrowserRequestError("Activate the native Encounter before preparing Parry")
                if encounter._choice_book.actor_planned_now(player.id):
                    raise ArenaBrowserRequestError("The player already has an accepted native Action")
                if self._retained_defense(candidate, player, "parry", weapon.id) is not None:
                    raise ArenaBrowserRequestError("This native weapon already has a retained Parry")
                action = MeleeDefense(encounter, player.id, kind="parry",
                                      weapon_id=weapon.id, parry_motion=motion)
                if preview:
                    return self._preview_single_action(action)
                try:
                    prepared = encounter.prepare_action(action)
                    encounter.schedule_action(action)
                except Exception as exc:
                    raise ArenaBrowserRequestError("Native Parry preparation was refused without publishing the Choice") from exc
                self._trace.native_advance(None, None,
                    f"action=player_defense kind=parry motion={motion} preparation="
                    f"{prepared.end_time-prepared.start_time:g}s")
                return self._view_unlocked()
        if set(payload) == {"hand"}:
            hand = payload["hand"]
            with self._lock:
                if self._active is None:
                    raise ArenaBrowserRequestError("Generate an Encounter before preparing Parry")
                candidate = self._active
                encounter = candidate.encounter
                player = candidate.participants[0].native.being
                from hand_resources import functional_hands
                if (hand not in ("left hand", "right hand")
                        or hand not in functional_hands(player.current.body_parts,
                            getattr(getattr(player.current, "states", None), "states", {}))
                        or (player.get_skill_level("unarmed combat") or 0) <= 0):
                    raise ArenaBrowserRequestError("Unarmed Parry requires a designated functional arm and positive Unarmed skill")
                if not encounter.initiated or encounter.progression_mode != "transactional":
                    raise ArenaBrowserRequestError("Activate the native Encounter before preparing Parry")
                if encounter._choice_book.actor_planned_now(player.id):
                    raise ArenaBrowserRequestError("The player already has an accepted native Action")
                if self._retained_defense(candidate, player, "parry", require_unarmed=True) is not None:
                    raise ArenaBrowserRequestError("An unarmed Parry is already retained")
                action = MeleeDefense(encounter, player.id, kind="parry", parry_hand=hand)
                if preview:
                    return self._preview_single_action(action)
                try:
                    prepared = encounter.prepare_action(action)
                    encounter.schedule_action(action)
                except Exception as exc:
                    raise ArenaBrowserRequestError("Native Unarmed Parry preparation was refused without publishing the Choice") from exc
                self._trace.native_advance(None, None,
                    f"action=player_defense kind=parry hand={hand} preparation={prepared.end_time-prepared.start_time:g}s")
                return self._view_unlocked()
        if set(payload) == {"handle", "hand"}:
            handle, hand = payload["handle"], payload["hand"]
            with self._lock:
                if self._active is None:
                    raise ArenaBrowserRequestError("Generate an Encounter before using Parry")
                candidate = self._active
                encounter = candidate.encounter
                player = candidate.participants[0].native.being
                entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
                ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
                evidence = None if ledger is None or entity_id is None else next(
                    (row for row in ledger.current if row.entity_id == entity_id), None)
                attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
                source = self._retained_defense(candidate, player, "parry",
                    require_unarmed=True, parry_hand=hand)
                if (attacker is None or attacker.id == player.id or evidence is None
                        or evidence.category != "being" or evidence.present_state != "present"
                        or not encounter.is_aware(player.id, attacker.id)):
                    raise ArenaBrowserRequestError("Parry requires a currently perceived attacker")
                if source is None:
                    raise ArenaBrowserRequestError("Prepare Unarmed Parry with this hand before assigning it to an attack")
                if encounter._choice_book.actor_planned_now(player.id):
                    raise ArenaBrowserRequestError("The player already has an accepted native Action")
                strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
                if strike is None:
                    raise ArenaBrowserRequestError("No currently perceived pending native strike can be parried")
                action = MeleeDefense(encounter, player.id, attacker.id, kind="parry",
                    target_action_id=strike.id, prepared_defense_action_id=source.id)
                if preview:
                    return self._preview_single_action(action)
                try:
                    encounter.prepare_action(action)
                    encounter.schedule_action(action)
                except Exception as exc:
                    raise ArenaBrowserRequestError(str(exc)) from exc
                self._trace.native_advance(None, None,
                    f"action=player_defense kind=parry assigned_hand={hand}")
                self._selected_entity_handle = handle
                return self._view_unlocked()
        if set(payload) != {"handle", "weapon_handle"}:
            raise ArenaBrowserRequestError("Parry use requires a perceived attacker and retained weapon handle")
        handle, weapon_handle = payload["handle"], payload["weapon_handle"]
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before using Parry")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            weapon_id = next((key for key, value in self._view_handles.items() if value == weapon_handle), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            evidence = None if ledger is None or entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
            source = self._retained_defense(candidate, player, "parry", weapon_id)
            if (attacker is None or attacker.id == player.id or evidence is None
                    or evidence.category != "being" or evidence.present_state != "present"
                    or not encounter.is_aware(player.id, attacker.id)):
                raise ArenaBrowserRequestError("Parry requires a currently perceived attacker")
            if source is None:
                raise ArenaBrowserRequestError("Prepare Parry with this weapon before assigning it to an attack")
            if encounter._choice_book.actor_planned_now(player.id):
                raise ArenaBrowserRequestError("The player already has an accepted native Action")
            strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
            if strike is None:
                raise ArenaBrowserRequestError("No currently perceived pending native strike can be parried")
            action = MeleeDefense(encounter, player.id, attacker.id, kind="parry",
                                  target_action_id=strike.id,
                                  prepared_defense_action_id=source.id)
            if preview:
                return self._preview_single_action(action)
            try:
                prepared = encounter.prepare_action(action)
                encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            self._trace.native_advance(None, None,
                f"action=player_defense kind=parry assigned_motion={source.parry_motion}")
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def prepare_dodge(self, payload):
        from strategy import Strategy
        if type(payload) is not dict or set(payload) != {"defense", "timing"}:
            raise ArenaBrowserRequestError("Dodge requires exactly the adopted defense and timing allocations")
        defense, timing = payload["defense"], payload["timing"]
        if type(defense) is not int or type(timing) is not int or min(defense, timing) < 0:
            raise ArenaBrowserRequestError("Dodge allocations must be nonnegative integer strategy points")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before preparing Dodge")
            candidate = self._active
            encounter = candidate.encounter
            player = candidate.participants[0].native.being
            if not encounter.initiated or encounter.progression_mode != "transactional":
                raise ArenaBrowserRequestError("Activate the native Encounter before preparing Dodge")
            if encounter._choice_book.actor_planned_now(player.id):
                raise ArenaBrowserRequestError("The player already has a native Action accepted or resolving")
            if self._retained_defense(candidate, player, "dodge") is not None:
                raise ArenaBrowserRequestError("A native Dodge is already ready; retain it or commit it before preparing another")
            try:
                pool = MeleeDefense.dodge_strategy_pool(player, candidate.universe)
            except (TypeError, ValueError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            if defense + timing != pool:
                raise ArenaBrowserRequestError(f"Allocate exactly the current {pool} Dodge strategy points between defense and timing")
            action = MeleeDefense(encounter, player.id, kind="dodge",
                                  strategy=Strategy(defense=defense, timing=timing))
            try:
                prepared = encounter.prepare_action(action)
                encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError("Native Dodge preparation was refused without publishing the Choice") from exc
            self._trace.native_advance(None, None,
                f"action=player_defense kind=dodge preparation="
                f"{prepared.end_time-prepared.start_time:g}s strategy_pool={pool}")
            return self._view_unlocked()

    def _player_block_preflight(self, candidate, player, entity_id, evidence, shield_id,
                                size_points=0, timing_points=0):
        if not _has_native_transactional_action_contract(MeleeDefense):
            raise ArenaBrowserRequestError("The native MeleeDefense scheduler or resolver contract is unavailable.")
        if evidence is None or evidence.category != "being" or evidence.present_state != "present":
            raise ArenaBrowserRequestError("Select a currently perceived attacking Being first.")
        encounter = candidate.encounter
        attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
        if attacker is None or attacker.id == player.id or not encounter.is_aware(player.id, attacker.id):
            raise ArenaBrowserRequestError("The selected Entity is not an aware participating attacker.")
        shields = player.shielded_with(candidate.universe)
        if type(shield_id) is not str or shield_id not in shields.values():
            raise ArenaBrowserRequestError("Block requires an actually equipped native shield.")
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
        if strike is None and ledger is not None and ledger.observer_id == player.id:
            from throwing import ProjectileFlight
            shield = candidate.universe.get_object_by_id(shield_id)
            raw_size = int(shield.get_weapon_size())
            effective_size = max(1, raw_size - size_points)
            preparation = max(1, effective_size - timing_points)
            incoming = []
            for projectile_id in candidate.encounter.non_being_object_list:
                projectile = candidate.universe.get_object_by_id(projectile_id)
                flight = (None if projectile is None else object.__getattribute__(
                    projectile, "__dict__").get("_projectile_flight"))
                observed = (flight is not None and
                    self._observer_saw_entity_between_unlocked(
                        projectile_id, flight.release_time, encounter.time))
                if (type(flight) is ProjectileFlight
                        and flight.attacker_id == attacker.id
                        and flight.target_id == player.id
                        and flight.status == "in_flight"
                        and flight.impact_time > encounter.time
                        and math.ceil(flight.impact_time) == encounter.time + preparation
                        and observed):
                    incoming.append((projectile_id, flight))
            if len(incoming) == 1:
                projectile_id, flight = incoming[0]
                action = MeleeDefense(encounter, player.id, attacker.id,
                    kind="block", target_action_id=projectile_id,
                    weapon_id=shield_id, shield_size_points=size_points,
                    shield_timing_points=timing_points)
                try:
                    prepared = encounter.prepare_action(action)
                except Exception as exc:
                    raise ArenaBrowserRequestError(str(exc)) from exc
                return action, prepared, flight
        if strike is None:
            raise ArenaBrowserRequestError("No currently perceived native strike or incoming projectile is available to Block.")
        action = MeleeDefense(encounter, player.id, attacker.id, kind="block",
                              target_action_id=strike.id, weapon_id=shield_id,
                              shield_size_points=size_points,
                              shield_timing_points=timing_points)
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared, strike

    def choose_block(self, payload, *, preview=False):
        if (type(payload) is not dict
                or not {"handle", "shield_handle"}.issubset(payload)
                or set(payload) - {"handle", "shield_handle", "size_points", "timing_points"}):
            raise ArenaBrowserRequestError("Block requires a perceived attacker, equipped shield, and optional magic split")
        size_points = payload.get("size_points", 0)
        timing_points = payload.get("timing_points", 0)
        if (type(size_points) is not int or size_points < 0
                or type(timing_points) is not int or timing_points < 0):
            raise ArenaBrowserRequestError("Block magic size/timing allocations must be nonnegative integers")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Block")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == payload["handle"]), None)
            shield_id = next((key for key, value in self._view_handles.items()
                              if value == payload["shield_handle"]), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            action, prepared, strike = self._player_block_preflight(
                candidate, player, entity_id, evidence, shield_id,
                size_points, timing_points)
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Block Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = payload["handle"]
            impact_boundary = getattr(strike, "end_time", prepared.end_time)
            self._trace.native_advance(None, None,
                f"action=player_defense kind=block shield_size={action.get_instrument().get_weapon_size()} "
                f"impact={impact_boundary:g}s")
            return self._view_unlocked()

    def choose_shield_allocation(self, payload):
        """Accept only the player's opaque, prior-round-observed attack handles."""
        if (type(payload) is not dict
                or not {"shield_handle", "attack_handles"}.issubset(payload)
                or set(payload) - {"shield_handle", "attack_handles", "size_points", "attack_allocations"}
                or type(payload.get("shield_handle")) is not str
                or type(payload.get("attack_handles")) is not list
                or any(type(value) is not str for value in payload["attack_handles"])
                or type(payload.get("size_points", 0)) is not int
                or payload.get("size_points", 0) < 0):
            raise ArenaBrowserRequestError("Passive shield allocation requires a shield and observed attack selections")
        with self._lock:
            candidate = self._active
            if candidate is None:
                raise ArenaBrowserRequestError("Generate an Encounter before allocating shield coverage")
            player = candidate.participants[0].native.being
            shield_id = next((key for key, value in self._view_handles.items()
                              if value == payload["shield_handle"]), None)
            attack_ids = tuple(self._shield_attack_handles.get(value)
                               for value in payload["attack_handles"])
            if shield_id is None or not attack_ids or any(value is None for value in attack_ids):
                raise ArenaBrowserRequestError("Selection contains stale or unobserved Arena evidence")
            per_attack_allocations = None
            if "attack_allocations" in payload:
                entries = payload["attack_allocations"]
                if (type(entries) is not list or len(entries) != len(payload["attack_handles"])
                        or any(type(item) is not dict or set(item) != {"handle", "size_points"}
                               or type(item.get("handle")) is not str
                               or type(item.get("size_points")) is not int
                               or item["size_points"] < 0 for item in entries)
                        or {item["handle"] for item in entries} != set(payload["attack_handles"])):
                    raise ArenaBrowserRequestError("Per-Action magic allocations must match the selected attack handles")
                per_attack_allocations = {
                    self._shield_attack_handles[item["handle"]]: (item["size_points"], 0)
                    for item in entries}
            try:
                candidate.encounter.allocate_passive_shield_coverage(
                    player.id, shield_id, attack_ids,
                    size_points=payload.get("size_points", 0),
                    per_attack_allocations=per_attack_allocations)
            except (ValueError, TypeError, RuntimeError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            self._trace.native_advance(None, None,
                f"passive_shield_allocation count={len(attack_ids)}")
            return self._view_unlocked()

    def _player_yield_preflight(self, candidate, player, entity_id, evidence):
        if evidence is None or evidence.category != "being" or evidence.present_state != "present":
            raise ArenaBrowserRequestError("Select a currently perceived attacking Being first.")
        encounter = candidate.encounter
        attacker = encounter.get_being(entity_id) if type(entity_id) is str else None
        if attacker is None or attacker.id == player.id or not encounter.is_aware(player.id, attacker.id):
            raise ArenaBrowserRequestError("The selected Entity is not an aware participating attacker.")
        if self._movement_plan is None:
            raise ArenaBrowserRequestError("Choose a native destination away from the attacker before Yield.")
        start, destination, attacker_position = (
            player.get_position(), self._movement_plan.destination, attacker.get_position())
        if start is None or attacker_position is None or math.dist(destination.as_tuple(), attacker_position.as_tuple()) <= math.dist(start.as_tuple(), attacker_position.as_tuple()):
            raise ArenaBrowserRequestError("Yield requires an accepted destination that moves away from the attacker.")
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        strike = self._visible_incoming_strike(candidate, player, attacker, ledger)
        if strike is None:
            raise ArenaBrowserRequestError("No currently perceived, pending native strike is available to Yield against.")
        if strike.end_time != encounter.time + 1:
            raise ArenaBrowserRequestError("Yield lasts one second and must complete at the incoming strike boundary.")
        action = MeleeDefense(encounter, player.id, attacker.id, kind="yield",
                              target_action_id=strike.id)
        try:
            prepared = encounter.prepare_action(action)
        except Exception as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared, strike

    def choose_yield(self, payload, *, preview=False):
        if type(payload) is not dict or set(payload) != {"handle"} or type(payload["handle"]) is not str:
            raise ArenaBrowserRequestError("Yield accepts exactly one currently perceived attacker handle")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Yield")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == payload["handle"]), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if ledger is None or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            action, prepared, _strike = self._player_yield_preflight(
                candidate, player, entity_id, evidence)
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Yield Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = payload["handle"]
            self._trace.native_advance(None, None,
                f"action=player_defense kind=yield duration="
                f"{prepared.end_time-prepared.start_time:g}s movement=destination-away")
            return self._view_unlocked()

    def _action_catalog_unlocked(self, candidate, player, selected, supported_actions,
                                 movement_available=None):
        from activities import PickUpAction, RunAction, SpotAction, ReadyPreparationAction, DelayAction
        from archery_catalog import PROFILES
        from weapon import WeaponInstance
        from attention_intent import eligible_discovery_targets

        handle = None if selected is None else selected.get("handle")
        entity_id = (None if type(handle) is not str else
                     next((key for key, value in self._view_handles.items() if value == handle), None))
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        evidence = None if entity_id is None else next(
            (row for row in ledger.current if row.entity_id == entity_id), None)
        ready_target, ready_hands, ready_reason = self._ready_weapon_target_unlocked(
            candidate, player, entity_id, evidence)
        ready_available = ready_target is not None and supported_actions.get(ReadyWeaponAction, False)
        catalog_rows = []
        retired_rule_actions = {"disengage", "dismount rider", "escape", "hold being",
                                "hold object", "launch at being", "launch at object",
                                "multiple action", "undefended attack"}
        normalized_names = {
            "ready weapon": "Draw",
            "shoot fixed location": "Shoot at Location",
            "shoot being": "Shoot at Object",
            "shoot object": "Shoot at Object",
            "touch being": "Touch",
            "touch object": "Touch",
            "parry (armed)": "Parry (armed)",
            "parry (unarmed)": "Parry (unarmed)",
            "deflect (unarmed)": "Deflect",
        }
        emitted_normalized = set()
        for source_row in _native_action_catalog():
            source_name = source_row["name"].casefold()
            if source_name in retired_rule_actions:
                continue
            name = normalized_names.get(source_name, source_row["name"])
            canonical = name.casefold()
            if canonical in emitted_normalized:
                continue
            emitted_normalized.add(canonical)
            if canonical == "touch":
                if selected is not None and selected.get("category") == "object":
                    object_status, object_reason, object_duration = "unavailable", "Select an accessible perceived Object.", None
                    if supported_actions.get(Action, False):
                        try:
                            _, object_prepared = self._touch_preflight(
                                candidate, player, entity_id, evidence)
                            object_status = "available"
                            object_duration = object_prepared.end_time-object_prepared.start_time
                            object_reason = ("One-second native Object Touch. An unprotected Object uses the adopted willing-recipient Dexterity case; a carried Object uses its represented protecting Being's Defense Level.")
                        except ArenaBrowserRequestError as exc:
                            object_reason = str(exc)
                    catalog_rows.append({"name": name, "group": "Physical contact",
                        "target_type": "object", "required_skill": source_row["required_skill"],
                        "is_melee": False, "status": object_status,
                        "display_name": f"Touch ({object_duration:g} s)" if object_duration is not None else "Touch", "target": {"handle": handle,
                            "name": selected["name"], "type": selected["type"],
                            "present_state": selected["present_state"]},
                        "reason": object_reason})
                    continue
                status, reason, duration = "unavailable", "Select a perceived opposing Being first.", None
                target_view = (None if selected is None else {"handle": handle,
                    "name": selected["name"], "type": selected["type"],
                    "present_state": selected["present_state"]})
                if supported_actions.get(Action, False):
                    try:
                        _, prepared = self._touch_preflight(
                            candidate, player, entity_id, evidence)
                        status = "available"
                        duration = prepared.end_time - prepared.start_time
                        reason = ("One-second opposed Touch. Personal reach and both native d20 totals "
                                  "resolve at the boundary; an out-of-reach attempt makes no contact and "
                                  "Touch deals no damage.")
                    except ArenaBrowserRequestError as exc:
                        reason = str(exc)
                else:
                    reason = "The native Action scheduler or Touch resolver contract is unavailable."
                catalog_rows.append({
                    "name": name, "group": "Physical contact", "target_type": "being",
                    "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "display_name": f"Touch ({duration:g} s)" if duration is not None else "Touch",
                    "reason": reason, "target": target_view,
                    "duration_seconds": duration,
                })
                has_multiple_skill = (player.get_skill_level("multi-action") or 0) > 0
                multiple_status = "available" if status == "available" and has_multiple_skill else "unavailable"
                multiple_reason = (
                    "Declares two ordered native Touch components at this perceived Being. Choose one of "
                    "the adopted priority rows (0, 3) or (1, 2); the complete program repeats with fresh "
                    "Action identities until cancelled." if multiple_status == "available" else
                    "Overlapping Touches require the player's acquired Multi-action skill and the same "
                    "currently available perceived target." if not has_multiple_skill else reason)
                catalog_rows.append({
                    "name": "Multiple Touch", "group": "Physical contact",
                    "target_type": "being", "required_skill": "multi-action",
                    "is_melee": False, "status": multiple_status,
                    "display_name": "Two simultaneous Touches (1 s)",
                    "reason": multiple_reason, "target": target_view,
                    "event_type": "multiple-touch", "duration_seconds": duration,
                })
                continue
            if name.casefold() == "coup de grace":
                status,reason="unavailable","Select a perceived helpless opponent; use a native held weapon."
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                motions=[]
                if supported_actions.get(Action,False):
                    for motion in ('swing','thrust'):
                        try:
                            action,prepared=self._coup_de_grace_preflight(candidate,player,entity_id,evidence,motion)
                            duration=prepared.end_time-prepared.start_time
                            weapon=candidate.universe.get_object_by_id(action.instrument_id)
                            motions.append({"motion":motion,"duration_seconds":duration,
                                "damage_die_sides":_melee_damage_die_sides(weapon,motion),
                                "strategy_limits":_strategy_preview_limits(
                                    {**_action_strategy_limits(player,candidate.universe,action),
                                     "attack":0,"defense":0},duration)})
                        except ArenaBrowserRequestError as exc:reason=str(exc)
                    if motions:status="available";reason="Native helpless-target Coup de grace; automatic critical, ordinary weapon timing and damage, then Fortitude save at DC 10 + damage."
                catalog_rows.append({"name":name,"group":"Being targets","target_type":"being",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":"Coup de grace","reason":reason,
                    "target":target_view,"motions":motions,"duration_seconds":None if not motions else motions[0]["duration_seconds"]})
                continue
            if name.casefold() in ("feint (armed)", "feint (unarmed)"):
                unarmed = name.casefold() == "feint (unarmed)"
                reason = ("Select a perceived opposing Being; unarmed Feint requires Unarmed combat skill."
                    if unarmed else
                    "Select a perceived opposing Being; armed Feint requires advanced skill with a held weapon.")
                status, duration = "unavailable", None
                motions = []
                target_view = (None if selected is None else {"handle": handle,
                    "name": selected["name"], "type": selected["type"],
                    "present_state": selected["present_state"]})
                if supported_actions.get(Action, False):
                    profiles = (('Arm', 'Leg') if unarmed else (None,))
                    for region in profiles:
                        for motion in ("swing", "thrust"):
                            try:
                                action, prepared = self._feint_preflight(
                                    candidate, player, entity_id, evidence, motion,
                                    unarmed=unarmed, body_region=region)
                                motion_duration = prepared.end_time - prepared.start_time
                                row = {"motion": motion, "duration_seconds": motion_duration,
                                    "strategy_limits": _strategy_preview_limits(
                                        _action_strategy_limits(player,candidate.universe,
                                            action,unarmed=unarmed),motion_duration)}
                                if region is not None:
                                    row["body_region"] = region
                                motions.append(row)
                            except ArenaBrowserRequestError as exc:
                                reason = str(exc)
                    if motions:
                        status = "available"
                        duration = motions[0]["duration_seconds"]
                        reason = (("Native unarmed Feint uses the selected body profile and Unarmed combat skill; "
                                  if unarmed else "Native armed Feint uses a false Dagger attack with no damage; ")
                                  + "the Feint deals no damage; "
                                  "base timing is half the selected attack timing, rounded up. "
                                  "A success grants +2 to the next chosen attack against this Being only.")
                else:
                    reason = "The native Action scheduler or Feint resolver contract is unavailable."
                catalog_rows.append({
                    "name": name, "group": "Being targets",
                    "target_type": "being", "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "display_name": (f"Unarmed Feint ({duration:g} s)" if unarmed else
                        f"Feint with Dagger ({duration:g} s)") if duration is not None else
                        ("Unarmed Feint" if unarmed else "Feint with Dagger"),
                    "reason": reason, "target": target_view,
                    "motion": "thrust", "motions": motions, "unarmed": unarmed,
                    "duration_seconds": duration,
                })
                continue
            if name.casefold() in ("swing at being", "thrust at being"):
                motion = "swing" if name.casefold().startswith("swing") else "thrust"
                reason = "Choose a currently observed opposing Being and a held weapon. Native reach and path are checked at impact."
                status = "unavailable"
                display_name = "Dagger " + motion.title()
                duration = None
                target_options = []
                for target_evidence in (() if ledger is None else ledger.current):
                    if (target_evidence.category != "being"
                            or target_evidence.entity_id == player.id
                            or not target_evidence.currently_observable
                            or target_evidence.present_state != "present"):
                        continue
                    eligible_weapons = self._melee_weapon_options(candidate, player,
                        target_evidence.entity_id, target_evidence, motion)
                    if eligible_weapons:
                        target_handle = self._view_handles.get(target_evidence.entity_id)
                        if target_handle is not None:
                            target_options.append({"handle": target_handle,
                                "name": self._display_names.get(
                                    target_evidence.entity_id, target_evidence.name),
                                "type": target_evidence.type_key,
                                "present_state": "present",
                                "weapon_options": eligible_weapons})
                actionable_options = target_options if supported_actions.get(MeleeStrike, False) else []
                if actionable_options:
                    status = "available"
                    target_options = actionable_options
                    reason = ("A currently observed opposing Being and held weapon form a lawful "
                              "declaration. Select its parameters; reach and path resolve at impact.")
                else:
                    reason = ("No currently observed opposing Being has a held weapon configuration "
                              "accepted by native Action preflight." if supported_actions.get(MeleeStrike, False)
                              else "The native MeleeStrike scheduler or resolver contract is unavailable.")
                target_view = target_options[0] if len(target_options) == 1 else None
                weapon_options = (target_options[0]["weapon_options"]
                                  if len(target_options) == 1 else [])
                if weapon_options:
                    duration = weapon_options[0]["duration_seconds"]
                    display_name = f"{weapon_options[0]['type']} {motion.title()}"
                catalog_rows.append({
                    "name": name, "group": "Being targets", "target_type": "being",
                    "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "selection_available": status == "available",
                    "display_name": display_name, "reason": reason,
                    "target": target_view, "motion": motion,
                    "duration_seconds": duration, "weapon_options": weapon_options,
                    "target_options": target_options,
                })
                continue
            if name.casefold() in (
                    "two-handed swing at being", "two-handed thrust at being"):
                motion = "swing" if "swing" in name.casefold() else "thrust"
                target_view = (None if selected is None or selected.get("category") != "being"
                    else {"handle": handle, "name": selected["name"],
                          "type": selected["type"], "present_state": selected["present_state"]})
                options = ([option for option in self._melee_weapon_options(
                    candidate, player, entity_id, evidence, motion)
                    if option["grip"] == "two-handed"] if target_view is not None else [])
                status = "available" if options else "unavailable"
                reason = ("Choose a native weapon with both functional hands, no incompatible shield, "
                    "and the adopted two-handed damage rule." if status == "available" else
                    "Select an aware opposing Being and a held weapon that passes the native two-handed hand, shield, timing, reach and skill checks.")
                catalog_rows.append({"name": name, "group": "Being targets",
                    "target_type": "being", "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "display_name": (f"{options[0]['type']} two-handed {motion.title()} ({options[0]['duration_seconds']:g} s)"
                        if options else name), "reason": reason, "target": target_view,
                    "motion": motion, "two_handed": True, "weapon_options": options})
                continue
            if name.casefold() in (
                    "two-handed swing at object", "two-handed thrust at object"):
                motion = "swing" if "swing" in name.casefold() else "thrust"
                target_view = (None if selected is None or selected.get("category") not in ("object", "being")
                    else {"handle": handle, "name": selected["name"],
                          "type": selected["type"], "present_state": selected["present_state"]})
                weapon_options = (self._object_strike_weapon_options(candidate, player,
                    entity_id, evidence, motion, two_handed=True)
                    if target_view is not None and supported_actions.get(Action, False) else [])
                status = "available" if weapon_options else "unavailable"
                reason = ("Choose a held Weapon, both functional hands, and an available second hand (or a buckler); the native resolver applies reach, path, and the adopted damage rule at resolution." if status == "available" else
                    "Select a perceived Object target and a held Weapon that satisfies native two-handed timing, size, and hand requirements.")
                catalog_rows.append({"name": name, "group": "Object targets",
                    "target_type": "object", "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "display_name": ("{} two-handed {} at Object ({} s)".format(weapon_options[0]['type'], motion.title(), weapon_options[0]['duration_seconds'])
                        if weapon_options else name), "reason": reason,
                    "target": target_view, "motion": motion, "two_handed": True,
                    "weapon_options": weapon_options})
                continue
            if name.casefold() in ("swing at object", "thrust at object"):
                motion = "swing" if name.casefold().startswith("swing") else "thrust"
                status, reason, duration = "unavailable", "Select a perceived Object target with supported hardness and hit points first.", None
                object_view = (None if selected is None or selected.get("category") not in ("object", "being") else {"handle": handle,
                    "name": selected["name"], "type": selected["type"],
                    "present_state": selected["present_state"]})
                weapon_options = (self._object_strike_weapon_options(candidate, player,
                    entity_id, evidence, motion) if evidence is not None else [])
                if supported_actions.get(Action, False):
                    try:
                        _, prepared, distance, reach = self._object_strike_preflight(
                            candidate, player, entity_id, evidence, motion)
                        status = "available"
                        duration = prepared.end_time - prepared.start_time
                        reason = (f"Native Strike an object; center distance {distance:.2f} m, "
                                  f"weapon reach {reach:.2f} m. The authored hardness and hit points "
                                  "resolve in the common Action batch.")
                    except ArenaBrowserRequestError as exc:
                        reason = str(exc)
                if weapon_options:
                    status = "available"
                    duration = weapon_options[0]["duration_seconds"]
                    reason = ("Choose a currently held native weapon. Its motion timing, reach, "
                              "hardness and hit-point effects resolve in the shared Action snapshot.")
                elif not supported_actions.get(Action, False):
                    status = "not_implemented"
                    reason = "The native Object-strike resolver is unavailable."
                catalog_rows.append({"name":name,"group":"Object targets","target_type":"object",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":f"{weapon_options[0]['type'] if weapon_options else 'Weapon'} {motion.title()} at Object"+
                        (f" ({duration:g} s)" if duration is not None else ""),
                    "reason":reason,"target":object_view,"motion":motion,
                    "duration_seconds":duration,"weapon_options":weapon_options})
                continue
            elif name.casefold()=="disarm (armed)":
                status,reason="unavailable","Select a perceived opponent-held weapon; an advanced skill with your attacking weapon is required."
                motions=[]
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                if supported_actions.get(Action,False):
                    for motion in ('swing','thrust'):
                        try:
                            action,prepared,_=self._disarm_preflight(candidate,player,entity_id,evidence,motion)
                            duration=prepared.end_time-prepared.start_time
                            motions.append({"motion":motion,"duration_seconds":duration,
                                "strategy_limits":_strategy_preview_limits(
                                    _action_strategy_limits(player,candidate.universe,action),duration)})
                        except ArenaBrowserRequestError as exc:reason=str(exc)
                    if motions:
                        status="available"
                        reason="Native opposed Disarm; success releases this exact weapon in the defender's occupied hex."
                catalog_rows.append({"name":name,"group":"Held Object actions","target_type":"weapon",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":"Disarm held weapon","reason":reason,
                    "target":target_view,"motions":motions,
                    "duration_seconds":None if not motions else motions[0]["duration_seconds"]})
                continue
            elif name.casefold()=="disarm (unarmed)":
                status,reason="unavailable","Select an opposing Being's perceived held weapon; Unarmed combat skill and a free arm are required."
                motions=[]
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                if supported_actions.get(Action,False):
                    for motion in ('swing','thrust'):
                        try:
                            action,prepared,_=self._disarm_preflight(candidate,player,entity_id,evidence,motion,True)
                            duration=prepared.end_time-prepared.start_time
                            motions.append({"motion":motion,"duration_seconds":duration,
                                "strategy_limits":_strategy_preview_limits(
                                    _action_strategy_limits(player,candidate.universe,action,unarmed=True),duration)})
                        except ArenaBrowserRequestError as exc:reason=str(exc)
                    if motions:
                        status="available"
                        reason="Native unarmed opposed Disarm; success releases this exact weapon in the defender's occupied hex."
                catalog_rows.append({"name":name,"group":"Held Object actions","target_type":"weapon",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":"Unarmed Disarm held weapon","reason":reason,
                    "target":target_view,"motions":motions,"unarmed":True,
                    "take_hands":[hand for hand in ('left hand','right hand')
                        if player.current.body_parts.get(hand) is None],
                    "duration_seconds":None if not motions else motions[0]["duration_seconds"]})
                continue
            elif name.casefold()=="break weapon (armed)":
                status,reason,duration='unavailable',(
                    'Select an aware opponent with a currently perceived pending attack that resolves one second after your native weapon Swing.'),None
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                if supported_actions.get(Action,False):
                    try:
                        action,prepared,_=self._break_weapon_preflight(candidate,player,entity_id,evidence)
                        status='available';duration=prepared.end_time-prepared.start_time
                        strategy_limits=_strategy_preview_limits(
                            _action_strategy_limits(player,candidate.universe,action),duration)
                        reason=('Native Break weapon Swing is evaluated before the already scheduled attack; '
                                'a broken weapon is unavailable only to later-boundary Actions.')
                    except ArenaBrowserRequestError as exc:reason=str(exc);strategy_limits=None
                else: strategy_limits=None
                catalog_rows.append({"name":name,"group":"Held Object actions","target_type":"being",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":"Break weapon"+
                    (f" ({duration:g} s)" if duration is not None else ""),"reason":reason,
                    "target":target_view,"duration_seconds":duration,
                    "strategy_limits":strategy_limits})
                continue
            elif name.casefold()=="break weapon (unarmed)":
                status,reason,duration='unavailable','Select an aware opponent with a currently perceived pending attack; a free functional arm and positive Unarmed combat skill are required.',None
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                if supported_actions.get(Action,False):
                    try:
                        action,prepared,_=self._unarmed_break_weapon_preflight(candidate,player,entity_id,evidence)
                        status='available';duration=prepared.end_time-prepared.start_time
                        strategy_limits=_strategy_preview_limits(
                            _action_strategy_limits(player,candidate.universe,action,unarmed=True),duration)
                        reason=('Native unarmed Arm Swing Break uses the designated free functional arm; '
                                'the pending attack remains scheduled and later-boundary weapon use observes destruction.')
                    except ArenaBrowserRequestError as exc:reason=str(exc);strategy_limits=None
                else: strategy_limits=None
                catalog_rows.append({"name":name,"group":"Held Object actions","target_type":"being",
                    "required_skill":source_row["required_skill"],"is_melee":source_row["is_melee"],
                    "status":status,"display_name":"Break weapon unarmed"+
                    (f" ({duration:g} s)" if duration is not None else ""),"reason":reason,
                    "target":target_view,"duration_seconds":duration,
                    "strategy_limits":strategy_limits})
                continue
            elif name.casefold() == "pull":
                status, reason = "unavailable", "Select a perceived Being you currently hold by an established physical Grip."
                if selected is not None and selected.get("category") == "being":
                    from physical_contact import active_contact_state
                    active_grips, _controls = active_contact_state(candidate.encounter)
                    if any(row[1] == player.id and row[2] == entity_id for row in active_grips):
                        status, reason = "available", "One-second physical Pull; choose one of twelve horizontal headings."
                    else:
                        reason = "Pull requires an established physical Grip on the selected Being."
                catalog_rows.append({"name": name, "group": "Physical contact",
                    "target_type": "being", "status": status,
                    "display_name": "Pull (one second)", "reason": reason,
                    "target": (None if selected is None else {"handle": handle,
                        "name": selected["name"], "type": selected["type"],
                        "present_state": selected["present_state"]}),
                    "direction_options": tuple(index for index in range(12)
                        if player.hex_facing is not None and
                        __import__('hex_facing').classify_vector(player.hex_facing,
                            (math.sin(math.radians(index * 30)),
                             math.cos(math.radians(index * 30)), 0.0)).value == 'non_forward'),
                    "requires_willingness": True, "duration_seconds": 1})
                continue
            elif name.casefold() in ("grab being", "hold being", "break hold", "release grip", "grapple", "grapple escape", "takedown", "reverse", "pin from above", "pin from below", "trip", "bull rush", "overrun", "end-run") and not (name.casefold() == "release grip" and selected is not None and selected.get("category") == "object"):
                event_type = {"grab being":"grab", "hold being":"hold",
                              "break hold":"break hold", "release grip":"release grip", "grapple":"grapple",
                              "grapple escape":"grapple escape", "takedown":"takedown",
                              "reverse":"reverse", "pin from above":"pin", "pin from below":"pin", "trip":"trip", "bull rush":"bull rush", "overrun":"overrun", "end-run":"end-run"}[name.casefold()]
                display = {"grab":"Grab", "hold":"Hold", "break hold":"Break hold", "release grip":"Release grip",
                           "grapple":"Grapple", "grapple escape":"Grapple Escape",
                           "takedown":"Takedown","reverse":"Reverse","pin":"Pin","trip":"Trip","bull rush":"Bull Rush","overrun":"Overrun","end-run":"End Run"}[event_type]
                duration = 6 if event_type in ("grapple", "grapple escape","takedown","reverse","pin") else 4 if event_type=="overrun" else 3 if event_type=="end-run" else 2 if event_type=="trip" else 1
                if event_type == "hold":
                    display = "Automatic Hold check"
                    duration = None
                target_view = (None if selected is None else {"handle":handle,
                    "name":selected["name"],"type":selected["type"],
                    "present_state":selected["present_state"]})
                status, reason = "unavailable", "Select a currently perceived opposing Being."
                hands = []
                exit_cells = []
                default_position = None
                if selected is not None and selected.get("category") == "being":
                    try:
                        if event_type == "grab":
                            slots = object.__getattribute__(player, "__dict__").get("current")
                            body_parts = getattr(slots, "body_parts", {}) if slots is not None else {}
                            from physical_contact import active_contact_state
                            active_grips, _ = active_contact_state(candidate.encounter)
                            occupied = {row[3] for row in active_grips if row[1] == player.id}
                            from physical_contact import active_object_grip_state
                            occupied.update(row[4] for row in active_object_grip_state(candidate.encounter)
                                            if row[2] == player.id)
                            hands = [part for part in ("left hand", "right hand")
                                     if part in body_parts and not body_parts[part] and part not in occupied]
                            if not hands:
                                raise ArenaBrowserRequestError("No explicitly represented free native hand is available.")
                            _, prepared = self._grappling_preflight(
                                candidate, player, entity_id, evidence, event_type, hands[0])
                        elif event_type == "release grip":
                            from physical_contact import active_contact_state
                            active_grips, _ = active_contact_state(candidate.encounter)
                            hands = [row[3] for row in active_grips
                                     if row[1] == player.id and row[2] == entity_id]
                            if not hands:
                                raise ArenaBrowserRequestError("You do not maintain a physical Grip on this Being.")
                            _, prepared = self._grappling_preflight(
                                candidate, player, entity_id, evidence, event_type, hands[0])
                        elif event_type == "trip":
                            _, prepared = self._grappling_preflight(candidate,player,entity_id,evidence,event_type,position="STR")
                        elif event_type in ("overrun", "bull rush"):
                            _, prepared = self._grappling_preflight(candidate,player,entity_id,evidence,event_type)
                        elif event_type == "end-run":
                            from arena_hex_map import HexAddress
                            for address in candidate.arena_map.layout.addresses():
                                try:
                                    _, prepared = self._grappling_preflight(candidate,player,
                                        entity_id,evidence,event_type,
                                        exit_cell=(address.column,address.row))
                                    exit_cells.append({"column":address.column,"row":address.row,
                                        "duration_seconds":prepared.end_time-prepared.start_time})
                                except ArenaBrowserRequestError:
                                    continue
                            if not exit_cells:
                                raise ArenaBrowserRequestError("No currently clear exit hex is reachable through this Being at the selected ordinary movement rate.")
                        elif event_type in ("takedown","pin"):
                            default_position = ("prone" if event_type == "takedown" else
                                "pin_top" if name.casefold() == "pin from above" else "pin_bottom")
                            _, prepared = self._grappling_preflight(candidate,player,entity_id,evidence,event_type,position=default_position)
                        else:
                            _, prepared = self._grappling_preflight(
                                candidate, player, entity_id, evidence, event_type)
                        status = "available"
                        duration = prepared.end_time - prepared.start_time
                        reason = {
                            "grab":"One-second opposed native Grab after this player's committed successful Touch; the selected free hand becomes one distinct Grip.",
                            "hold":"Automatic opposed Grab check at this Grip's six-second maintenance boundary; no Action is spent.",
                            "break hold":"One-second opposed 3d6 + Strength contest against this Being's Grip on you.",
                            "release grip":"One-second declared voluntary release of the selected Grip you maintain; no contest is rolled.",
                            "grapple":"Six-second initial Grapple check at the prerequisite Grip's next maintenance boundary.",
                            "grapple escape":"Six-second opposed Escape check at the existing Grapple control boundary; Escape Artist adds to your check.",
                            "takedown":"One opposed Grapple check at the next control boundary. Requires explicit size categories and standing control.",
                            "reverse":"One opposed Grapple check at the next control boundary from a disadvantaged position; requires explicit size categories.",
                            "pin":"One opposed Grapple check at the next control boundary; target becomes prone and immobilized.",
                            "trip":"Two-second Strength versus defender-chosen Strength/Dexterity contest after this player's successful Touch; size category is required.",
                            "bull rush":"One-second native Strength contest within one yard and ahead, including +2 for an explicitly represented side with more than two named legs; success records pending displacement without inventing a distance.",
                            "overrun":"Four-second native Strength + Dexterity contest against a standing Being within one yard and ahead, including +2 for an explicitly represented side with more than two named legs; success leaves the target prone without invented displacement.",
                            "end-run":"Three-second preparation, then a one-second ordinary-rate passage through this occupied hex. The movement-phase contest uses native Dexterity, explicit size facts and Multiple-action priority; changing occupancy or an unknown route refuses safely.",
                        }[event_type]
                        if event_type == "overrun" and duration > 4:
                            reason = ("Six-second continuation after a successful Charge or Bull Rush, with the adopted +1 contest bonus. "
                                "A Charge continuation lands the prone target one hex in the charging direction; a Bull Rush continuation "
                                "leaves it prone in its current hex because no force-to-motion distance is adopted.")
                    except ArenaBrowserRequestError as exc:
                        reason = str(exc)
                catalog_rows.append({"name":name,"group":"Physical contact",
                    "target_type":"being","required_skill":source_row["required_skill"],
                    "is_melee":source_row["is_melee"],"status":status,
                    "display_name":(("Pin from above" if default_position == "pin_top" else
                                     "Pin from below") if event_type == "pin" else
                                    f"{display} ({duration:g} s)" if duration is not None else display),"reason":reason,
                    "target":target_view,"hands":hands,"exit_cells":exit_cells,"duration_seconds":duration,
                    "event_type":event_type,
                    **({"position": default_position} if event_type == "pin" else {})})
                continue
            elif name.casefold() in ("grab object","wrest") or (name.casefold() == "release grip" and selected is not None and selected.get("category") == "object"):
                event_type=name.casefold()
                target_view=(None if selected is None else {"handle":handle,"name":selected["name"],
                    "type":selected["type"],"present_state":selected["present_state"]})
                status,reason='unavailable','Select a currently perceived weapon held by an opposing Being.'
                hands=[];duration=1;grip_locations=[]
                if selected is not None and selected.get('category')=='object':
                    try:
                        if not candidate.encounter.initiated:
                            raise ArenaBrowserRequestError(
                                'Start the Encounter before selecting this Object Grip Action.')
                        native_object=candidate.universe.get_object_by_id(entity_id)
                        free_ground=(event_type=='grab object' and evidence is not None
                            and evidence.present_state=='ground'
                            and native_object is not None
                            and native_object.parent_container_id is None)
                        if event_type=='grab object':
                            hands=[part for part in ('left hand','right hand')
                                if part in player.current.body_parts and player.current.body_parts[part] is None]
                            if not hands:raise ArenaBrowserRequestError('No explicitly represented free receiving hand is available.')
                            if free_ground and getattr(native_object.current,'tags',{}).get('rope_tensile_strength_n') is not None:
                                grip_locations=[0.0,float(native_object.current.length)*.0254]
                        elif event_type == 'release grip':
                            from physical_contact import active_pull_object_grip_state
                            grips = [row for row in active_pull_object_grip_state(
                                candidate.encounter, (entity_id,)) if row[2] == player.id]
                            if not grips and self._authored_scenario_id == "physical-rope-tug-demo":
                                grips = [row for row in active_pull_object_grip_state(
                                    candidate.encounter, (entity_id,))]
                            if not grips:
                                raise ArenaBrowserRequestError('Release grip requires a receipt-backed physical Grip on this Object.')
                            hands = [grips[0][3]]
                        if event_type == 'release grip' and grips:
                            status='available';duration=1
                            reason='One-second Release grip terminates only the selected participant’s receipt-backed Rope connection.'
                        else:
                            _,prepared=self._object_grappling_preflight(candidate,player,entity_id,evidence,event_type,
                                hands[0] if hands else None,
                                grip_locations[0] if grip_locations else None)
                            status='available';duration=prepared.end_time-prepared.start_time
                            reason=(('One-second non-custodial native physical Grip on this free Object; possession and custody are unchanged.'
                                if free_ground else 'One-second native held-Object Grab using the holder’s Defense, Object-size DC modifier, and +5 DC.')
                                if event_type=='grab object' else
                                'One-second native Wrest: 3d6 plus Strength bonus against the holder; a strict win transfers the same Object ID atomically.')
                    except ArenaBrowserRequestError as exc:reason=str(exc)
                actor_options = ([{"handle": self._view_handles.get(row.native.being.id),
                    "name": row.native.being.name or ("Player" if index == 0 else "Other participant"),
                    "direction_options": tuple(direction for direction in range(12)
                        if row.native.being.hex_facing is not None
                        and __import__('hex_facing').classify_vector(
                            row.native.being.hex_facing,
                            (math.sin(math.radians(direction * 30)),
                             math.cos(math.radians(direction * 30)), 0.0)).value == 'non_forward')}
                    for index, row in enumerate(candidate.participants)
                    if self._authored_scenario_id == "physical-rope-tug-demo"
                    and self._view_handles.get(row.native.being.id) is not None]
                    if event_type == 'grab object' else
                    [{"handle": self._view_handles.get(row.native.being.id),
                        "name": row.native.being.name or ("Player" if index == 0 else "Other participant")}
                        for index, row in enumerate(candidate.participants)
                        if self._authored_scenario_id == "physical-rope-tug-demo"
                        and any(grip[2] == row.native.being.id
                            for grip in __import__('physical_contact').active_pull_object_grip_state(
                                candidate.encounter, (entity_id,)))
                        and self._view_handles.get(row.native.being.id) is not None]
                    if event_type == 'release grip' else [])
                catalog_rows.append({'name':name,'group':'Physical contact','target_type':'object',
                    'required_skill':source_row['required_skill'],'is_melee':source_row['is_melee'],
                    'status':status,'display_name':(('Grab Object' if evidence is not None and evidence.present_state=='ground' else 'Grab held Object') if event_type=='grab object' else ('Release grip' if event_type=='release grip' else 'Wrest'))+
                        f' ({duration:g} s)','reason':reason,'target':target_view,'hands':hands,
                    'grip_locations':grip_locations,'actor_options':actor_options,
                    'duration_seconds':duration,'event_type':event_type})
                continue
            elif name.casefold() == "draw":
                reason = (ready_reason if supported_actions.get(ReadyWeaponAction, False)
                          else "The native Ready weapon scheduler or resolver contract is unavailable.")
                catalog_rows.append({
                    "name": name, "group": "Equipment",
                    "display_name": "Draw (2 s)",
                    "target_type": target_type, "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"],
                    "status": "available" if ready_available else "unavailable",
                    "reason": reason,
                    "target": (None if selected is None else {"handle": handle,
                        "name": selected["name"], "type": selected["type"],
                        "present_state": selected["present_state"]}),
                    "hands": list(ready_hands),
                })
                continue
            elif name.casefold() in ("don shield", "remove shield"):
                operation = "don" if name.casefold() == "don shield" else "remove"
                hands = []
                duration = None
                status = "unavailable"
                reason = "Select a currently perceived carried Shield."
                target_view = (None if selected is None else {"handle": handle,
                    "name": selected["name"], "type": selected["type"],
                    "present_state": selected["present_state"]})
                if (evidence is not None and evidence.category == "object"
                        and evidence.present_state == "carried"):
                    try:
                        shield = candidate.universe.get_object_by_id(entity_id)
                        category = set(candidate.universe.library.weapon_dictionary
                            .get_objects_in_category("Shields"))
                        if type(shield) is not WeaponInstance or shield.current.obj_type not in category:
                            raise ArenaBrowserRequestError("The selected carried Object is not an adopted native Shield.")
                        if (operation == "don" and "tower" in shield.current.obj_type.casefold()):
                            raise ArenaBrowserRequestError(
                                "Revision 61 does not allow a Tower shield to be wielded as an ordinary shield; its ground-cover placement is not modeled.")
                        if (entity_id not in player.possessions or player.possessions.count(entity_id) != 1
                                or shield.parent_container_id != player.id or shield.get_position() is not None):
                            raise ArenaBrowserRequestError("The selected Shield is not in exclusive native carried custody.")
                        if operation == "don":
                            if entity_id in player.weapons or entity_id in player.current.body_parts.values():
                                raise ArenaBrowserRequestError("This Shield is already borne.")
                            hands = [part for part in ShieldEquipmentAction.HANDS
                                     if part in player.current.body_parts and player.current.body_parts[part] is None]
                        else:
                            hands = [part for part in ShieldEquipmentAction.HANDS
                                     if player.current.body_parts.get(part) == entity_id
                                     and entity_id in player.weapons]
                        if not hands:
                            raise ArenaBrowserRequestError("No eligible represented hand is available for this Shield transition.")
                        duration = shield.St() * (5 if operation == "don" else 2)
                        if duration <= 0:
                            raise ArenaBrowserRequestError("The Shield has no adopted positive swing timing.")
                        if not _has_native_transactional_action_contract(ShieldEquipmentAction):
                            raise ArenaBrowserRequestError("The native Shield Don/Remove resolver contract is unavailable.")
                        status = "available"
                        reason = (f"Native {operation.title()} Shield; resolves after {duration} seconds "
                                  "using the adopted shield swing-timing multiple and one selected hand.")
                    except (ArenaBrowserRequestError, TypeError, ValueError) as exc:
                        reason = str(exc)
                catalog_rows.append({"name": name, "group": "Equipment",
                    "target_type": "weapon", "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"], "status": status,
                    "display_name": ("Don Shield" if operation == "don" else "Remove Shield")
                        + (f" ({duration:g} s)" if duration is not None else ""),
                    "reason": reason, "target": target_view, "hands": hands,
                    "duration_seconds": duration, "operation": operation})
                continue
            elif name.casefold() == "ready object":
                options, reason = self._ready_preparation_options_unlocked(
                    candidate, player, entity_id, evidence)
                if not supported_actions.get(ReadyPreparationAction, False):
                    options = ()
                    reason = "The native Ready-preparation Action contract is unavailable."
                catalog_rows.append({"name": name, "group": "Arena Actions",
                    "display_name": "Ready Object", "target_type": "object",
                    "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"],
                    "status": "available" if options else "unavailable",
                    "reason": reason,
                    "target": (None if selected is None else {"handle": handle,
                        "name": selected["name"], "type": selected["type"],
                        "present_state": selected["present_state"]}),
                    "motions": list(options)})
                continue
            elif name.casefold() == "throw":
                target_view = (None if selected is None or selected.get("category") != "being"
                    else {"handle": handle, "name": selected["name"],
                          "type": selected["type"],
                          "present_state": selected["present_state"]})
                projectiles, reason = self._throw_projectile_options(candidate, player, entity_id)
                status = "unavailable"
                durations = {row["preparation_seconds"] for row in projectiles}
                duration = next(iter(durations)) if len(durations) == 1 else None
                if target_view is None:
                    reason = "Select a currently perceived opposing Being."
                elif not projectiles:
                    reason = "No supported held Object has an observer-authorized inventory handle."
                elif supported_actions.get(ThrowAction, False):
                    try:
                        _action, prepared, _object_id = self._throw_preflight(
                            candidate, player, entity_id, evidence,
                            projectiles[0]["handle"])
                        status = "available"
                        reason = ("Each listed Object shows its required preparation time. Throw preparation "
                                  "and release are included in this Action; no separate Ready is required. "
                                  "The adopted physical launch profile determines flight and contact. A Being "
                                  "target uses its currently observed position; physical flight and supported "
                                  "contact consequences resolve natively without promising a miss landing point.")
                    except ArenaBrowserRequestError as exc:
                        reason = str(exc)
                catalog_rows.append({"name": name, "group": "Being targets",
                    "target_type": "being", "required_skill": source_row["required_skill"],
                    "is_melee": False, "status": status,
                    "display_name": f"Throw ({duration:g} s)" if duration is not None else "Throw",
                    "reason": reason, "target": target_view,
                    "projectiles": list(projectiles), "duration_seconds": duration})
                continue
            elif name.casefold() == "shoot at location":
                from archery_catalog import (PROFILES, SIEGE_ENGINE_PROFILES,
                    archery_strategy_limits, archery_strategy_pool, siege_prior_aim_position)
                from itertools import combinations
                launchers, ammunition = self._shoot_equipment_options(candidate, player)
                shoot_options = []
                reason = "No held launcher and compatible carried ammunition are available."
                for launcher in launchers:
                    if launcher.get('siege'):
                        engine_id = next((key for key, value in self._view_handles.items()
                            if value == launcher['handle']), None)
                        engine = candidate.universe.get_object_by_id(engine_id)
                        profile = SIEGE_ENGINE_PROFILES[launcher['type']]
                        payloads = [row for row in ammunition if row.get('siege_payload')
                            and next((key for key, value in self._view_handles.items()
                                if value == row['handle']), None) is not None
                            and candidate.universe.get_object_by_id(next((key for key, value
                                in self._view_handles.items() if value == row['handle']), None)
                                ).parent_container_id == engine_id]
                        crew_candidates = [being_id for being_id in candidate.encounter.being_list
                            if self._view_handles.get(being_id) is not None
                            and (being_id == player.id
                                or candidate.encounter.is_aware(player.id, being_id))
                            and candidate.encounter.get_being(being_id).get_position() is not None
                            and not candidate.encounter.get_being(being_id).is_helpless()
                            and math.dist(candidate.encounter.get_being(being_id).get_position().as_tuple(),
                                engine.get_position().as_tuple()) <= 1.5]
                        crew_sizes = (profile.full_crew, profile.minimum_crew)
                        for ammo in payloads:
                            for size in crew_sizes:
                                for identities in combinations(crew_candidates, size):
                                    if player.id not in identities:
                                        continue
                                    handles = tuple(self._view_handles[item] for item in identities)
                                    # A finite point along the engine's current
                                    # horizontal axis is only a preview; the
                                    # player chooses the actual world point.
                                    engine_pos = engine.get_position()
                                    preview = siege_prior_aim_position(
                                        candidate.universe, engine)
                                    if preview is None:
                                        preview = (engine_pos.x + 100.0,
                                                   engine_pos.y, engine_pos.z)
                                    try:
                                        _action, prepared = self._shoot_preflight(
                                            candidate, player, None, None,
                                            launcher['handle'], ammo['handle'],
                                            aim_mode='fixed', aim_position=preview,
                                            aim_radius_m=.5, crew_handles=handles)
                                    except ArenaBrowserRequestError as exc:
                                        reason = str(exc)
                                        continue
                                    shoot_options.append({
                                        'launcher_handle': launcher['handle'],
                                        'launcher_name': launcher['name'],
                                        'ammunition_handle': ammo['handle'],
                                        'ammunition_name': ammo['name'],
                                        'crew_handles': list(handles),
                                        'crew_names': [candidate.encounter.get_being(identity).name
                                            for identity in identities],
                                        'crew_count': size,
                                        'duration_seconds': prepared.end_time-prepared.start_time})
                        continue
                    profile = PROFILES[launcher["type"]]
                    for ammo in ammunition:
                        if ammo["type"] in profile.ammunition:
                            try:
                                _action, prepared = self._shoot_preflight(candidate,
                                    player, None, None, launcher["handle"],
                                    ammo["handle"], aim_mode="fixed",
                                    aim_position=(0.0, 0.0, 0.0), aim_radius_m=.5)
                            except ArenaBrowserRequestError as exc:
                                reason = str(exc)
                                continue
                            shoot_options.append({"launcher_handle": launcher["handle"],
                                "launcher_name": launcher["name"],
                                "ammunition_handle": ammo["handle"],
                                "ammunition_name": ammo["name"],
                                "duration_seconds": prepared.end_time-prepared.start_time,
                                "strategy_limits": _strategy_preview_limits(
                                    archery_strategy_limits(player,
                                        candidate.universe.get_object_by_id(_action.launcher_id)),
                                    prepared.end_time - prepared.start_time),
                                "timing_strategy_pool": archery_strategy_pool(player,
                                    candidate.universe.get_object_by_id(_action.launcher_id))})
                available = bool(shoot_options and supported_actions.get(ShootAction, False))
                catalog_rows.append({"name": name, "group": "Arena Actions",
                    "target_type": "none", "required_skill": source_row["required_skill"],
                    "is_melee": False, "status": "available" if available else "unavailable",
                    "display_name": "Shoot at Location",
                    "reason": ("Choose a fixed world-space point and region; the declared point is not a physical surface."
                        if available else reason),
                    "target": None, "shoot_options": shoot_options})
                continue
            elif name.casefold() == "shoot at object":
                from archery_catalog import archery_strategy_limits
                target_view = (None if selected is None or selected.get("category") not in ("being", "object")
                    else {"handle": handle, "name": selected["name"],
                          "type": selected["type"], "present_state": selected["present_state"]})
                launchers, ammunition = self._shoot_equipment_options(candidate, player)
                status, reason, duration = "unavailable", "Select an observed Being or non-Being Object.", None
                shoot_options = []
                if (target_view is not None and launchers and ammunition
                        and supported_actions.get(ShootAction, False)):
                    matching = [(launcher, ammo) for launcher in launchers if not launcher.get('siege')
                        for ammo in ammunition
                        if ammo["type"] in PROFILES[launcher["type"]].ammunition]
                    authored_features = {}
                    if evidence.category == "being":
                        from archery_features import validate_feature_regions, FEATURE_REGIONS_TAG
                        from being import BeingInstance
                        selected_object = candidate.universe.get_object_by_id(entity_id)
                        authored_features = (validate_feature_regions(
                            selected_object.current.tags.get(FEATURE_REGIONS_TAG, {}))
                            if type(selected_object) is BeingInstance else {})
                        authored_features = {feature_id: region
                            for feature_id, region in authored_features.items()
                            if player.id in region['observer_ids']}
                    for launcher, ammo in matching:
                        for feature_id in (None, *authored_features.keys()):
                            try:
                                _action, prepared = self._shoot_preflight(candidate, player,
                                    entity_id, evidence, launcher["handle"], ammo["handle"],
                                    aim_feature_id=feature_id)
                                duration = prepared.end_time-prepared.start_time
                                coup_available = False
                                if (evidence.category == 'being'
                                        and selected_object.is_helpless()):
                                    try:
                                        self._shoot_preflight(candidate, player,
                                            entity_id, evidence, launcher["handle"],
                                            ammo["handle"], coup_de_grace=True)
                                        coup_available = True
                                    except ArenaBrowserRequestError:
                                        pass

                                row = {"launcher_handle": launcher["handle"],
                                    "launcher_name": launcher["name"],
                                    "ammunition_handle": ammo["handle"],
                                    "ammunition_name": ammo["name"],
                                    "duration_seconds": duration,
                                    "strategy_limits": _strategy_preview_limits(
                                        archery_strategy_limits(player,
                                            candidate.universe.get_object_by_id(_action.launcher_id)),
                                        duration),
                                    "coup_de_grace": coup_available}
                                if feature_id is not None:
                                    row["aim_feature_id"] = feature_id
                                    row["aim_feature_name"] = feature_id.replace('_', ' ')
                                shoot_options.append(row)
                            except ArenaBrowserRequestError as exc:
                                reason = str(exc)
                    if shoot_options:
                        status = "available"
                        duration = shoot_options[0]["duration_seconds"]
                        reason = "Select a held launcher and compatible carried ammunition. Range is physical; range increments add attack difficulty. An eligible helpless Being also permits Bow Coup de grace."
                    elif matching:
                        reason = "No compatible launcher and ammunition pair is currently usable. " + reason
                    else:
                        reason = "No held launcher has compatible carried ammunition."
                elif target_view is not None and not launchers:
                    reason = "No held bow or crossbow and compatible ammunition are currently available."
                catalog_rows.append({"name": name, "group": "Ranged Actions",
                    "target_type": "object", "required_skill": source_row["required_skill"],
                    "is_melee": False, "status": status,
                    "display_name": f"Shoot at Object ({duration:g} s)" if duration is not None else "Shoot at Object",
                    "reason": reason, "target": target_view,
                    "launchers": list(launchers), "ammunition": list(ammunition),
                    "shoot_options": shoot_options,
                    "duration_seconds": duration})
                continue
            elif name.casefold() == "delay":
                available = supported_actions.get(DelayAction, False)
                catalog_rows.append({"name": name, "group": "Arena Actions",
                    "display_name": "Delay", "target_type": "none",
                    "required_skill": source_row["required_skill"],
                    "is_melee": source_row["is_melee"],
                    "status": "available" if available else "unavailable",
                    "reason": "Defer completion of the current Action or initiation of a new Action by one second.",
                    "target": None})
                continue
            elif name.casefold().startswith("parry"):
                continue
            elif name.casefold() == "throw":
                reason = ("Native Throw supports represented Object weight/timing brackets and the authored "
                          "four-second held-weapon profile; other projectile facts remain unsupported.")
            elif name.casefold().startswith("deflect"):
                from melee_defense import MeleeDefense
                from hand_resources import functional_hands
                hands = functional_hands(player.current.body_parts,
                    getattr(getattr(player.current, 'states', None), 'states', {}))
                skilled = (player.get_skill_level('unarmed combat') or 0) > 0
                available = (supported_actions.get(MeleeDefense, False)
                    and skilled and any(hand in ('left hand', 'right hand') for hand in hands))
                reason = ("One-second preparation. At the projectile's actual reach event, one Dexterity roll either fails or redirects its physical flight; observer-owned awareness is required." if available else
                    "Deflect requires a free functional hand and nonzero Unarmed combat skill.")
                catalog_rows.append({"name": "Deflect", "display_name": "Deflect · prepare (1 s)",
                    "group": "Arena Actions", "target_type": "none",
                    "required_skill": "unarmed combat", "is_melee": False,
                    "status": "available" if available else "unavailable",
                    "reason": reason, "target": None,
                    "duration_seconds": 1})
                continue
            elif name.casefold().startswith("shoot"):
                reason = ("Unavailable: adopted bow data provide timing, range, and damage but no arrow "
                          "velocity/flight-time or native ammunition release profile.")
            elif name.casefold() == "multiple action":
                reason = ("The Arena supports ordered multi-Action programs through the composer and "
                          "specific native program routes; there is no standalone Multiple Action Choice.")
            elif name.casefold().startswith("two-handed "):
                reason = ("The specific two-handed native route is not available in this context.")
            else:
                reason = ("No reviewed native generated-Arena submission and resolution contract is "
                          "connected to this catalog Action.")
            target_type = source_row["target_type"]
            group = {"being": "Being targets", "object": "Object targets",
                     "weapon": "Weapon targets", "attack": "Attack responses",
                     "none": "Other Actions"}[target_type]
            catalog_rows.append({
                "name": name, "group": group, "target_type": target_type,
                "required_skill": source_row["required_skill"],
                "is_melee": source_row["is_melee"],
                "status": "not_implemented", "reason": reason,
            })

        target_view = (None if selected is None or entity_id is None
            or evidence is None or evidence.category != "being" else {
                "handle": handle, "name": selected["name"], "type": selected["type"],
                "present_state": selected["present_state"]})
        stun_options = []
        stun_reason = "Select a currently perceived Being and acquire extraordinary Stun skill."
        if target_view is not None and (player.get_skill_level("stun") or 0) >= 1:
            from activities import declare_stun
            for region,motion in (("Arm","thrust"),("Arm","swing"),("Leg","swing")):
                try:
                    action = declare_stun(candidate.universe,candidate.encounter,player.id,
                        entity_id,region=region,motion=motion)
                    prepared = candidate.encounter.prepare_action(action)
                    duration=prepared.end_time-prepared.start_time
                    stun_options.append({"body_region":region,"motion":motion,
                        "duration_seconds":duration,
                        "strategy_limits":_strategy_preview_limits(
                            _action_strategy_limits(player,candidate.universe,action,unarmed=True),duration)})
                except (ArenaBrowserRequestError,TypeError,ValueError,RuntimeError) as exc:
                    stun_reason = str(exc)
        catalog_rows.append({"name":"Stun","group":"Being targets","target_type":"being",
            "required_skill":"stun","is_melee":True,
            "status":"available" if stun_options else "unavailable",
            "display_name":"Stun","reason":("Declared unarmed Stun; an eligible threat triggers Fortitude DC 20, duration uses represented Stun ranks, and only later-second Actions are interrupted." if stun_options else stun_reason),
            "target":target_view,"motions":stun_options})

        subdue_options = []
        subdue_reason = "Select a present Being and hold a represented bludgeon weapon."
        if target_view is not None:
            from activities import declare_subdue
            from weapon import WeaponInstance
            for weapon_id in sorted(player.armed_with(candidate.universe).values()):
                weapon = candidate.universe.get_object_by_id(weapon_id)
                weapon_handle = self._view_handles.get(weapon_id)
                if type(weapon) is not WeaponInstance or weapon_handle is None:
                    continue
                for motion in ("swing","thrust"):
                    profile=weapon.current.attacks.get("S" if motion=="swing" else "T",{})
                    if profile.get("p") != "B":
                        continue
                    try:
                        action=declare_subdue(candidate.universe,candidate.encounter,
                            player.id,entity_id,weapon_id,motion=motion)
                        prepared=candidate.encounter.prepare_action(action)
                        duration=prepared.end_time-prepared.start_time
                        subdue_options.append({"weapon_handle":weapon_handle,
                            "weapon_name":weapon.name or weapon.current.obj_type,
                            "motion":motion,"duration_seconds":duration,
                            "strategy_limits":_strategy_preview_limits(
                                _action_strategy_limits(player,candidate.universe,action),duration)})
                    except (ArenaBrowserRequestError,TypeError,ValueError,RuntimeError) as exc:
                        subdue_reason=str(exc)
        catalog_rows.append({"name":"Subdue","group":"Being targets","target_type":"being",
            "required_skill":"none","is_melee":True,
            "status":"available" if subdue_options else "unavailable",
            "display_name":"Subdue","reason":("Declared melee bludgeon Subdue; records separate subdual and ordinary damage, with one-point-per-hour recovery." if subdue_options else subdue_reason),
            "target":target_view,"weapon_options":subdue_options})

        charge_targets = []
        selected_charge_reasons = []
        if supported_actions.get(MeleeStrike, False):
            for observed in ledger.current:
                target_handle = self._view_handles.get(observed.entity_id)
                if (not target_handle or not observed.currently_observable
                        or observed.entity_id == player.id
                        or observed.category != "being"
                        or observed.present_state != "present"):
                    continue
                options = []
                reasons = []
                for motion in ("swing", "thrust"):
                    options.extend(self._melee_weapon_options(
                        candidate, player, observed.entity_id, observed, motion,
                        charge=True, refusal_reasons=reasons))
                if observed.entity_id == entity_id:
                    selected_charge_reasons = reasons
                charge_targets.append({
                    "handle": target_handle,
                    "name": self._display_names.get(observed.entity_id, observed.name),
                    "type": observed.type_key,
                    "present_state": observed.present_state,
                    "weapon_options": options})
        selected_charge = next((row for row in charge_targets
            if row["handle"] == handle), None)
        charge_target = (None if selected_charge is None else
            {key: selected_charge[key] for key in ("handle", "name", "type", "present_state")})
        charge_options = ([] if selected_charge is None else
                          selected_charge["weapon_options"])
        charge_target_options = [{key: row[key] for key in
            ("handle", "name", "type", "present_state")} for row in charge_targets]
        if not supported_actions.get(MeleeStrike, False):
            charge_status = "not_implemented"
            charge_reason = "The native Charge scheduler or resolver contract is unavailable."
        elif charge_options:
            charge_status = "available"
            charge_reason = ("Native Charge declaration is available for the listed held Weapon, motion, "
                "and grip choices. At resolution, actual relative movement must reach at least 4 yd/s "
                "and the target must be within that Weapon's native reach; the ordinary resolver still "
                "determines the outcome. No movement or hit is guaranteed.")
        elif any(row["weapon_options"] for row in charge_targets):
            charge_status = "available"
            charge_reason = ("Choose a currently perceived opposing Being, then select a held Weapon, "
                "supported motion, and grip that pass native Charge preflight. Speed and reach are "
                "evaluated at resolution; success is not guaranteed." if selected_charge is None else
                "No held Weapon, motion, or grip currently passes native Charge declaration checks for "
                "this target. Choose another eligible perceived Being or correct the listed prerequisites.")
            if selected_charge is not None and not charge_options:
                charge_status = "unavailable"
                specific = next(iter(dict.fromkeys(selected_charge_reasons)), None)
                if specific:
                    charge_reason += " " + specific
        elif charge_targets:
            charge_status = "unavailable"
            specific = next(iter(dict.fromkeys(selected_charge_reasons)), None)
            charge_reason = ("No currently perceived opposing Being has a held Weapon, motion, and grip "
                "that pass native Charge declaration checks." + (f" {specific}" if specific else ""))
        else:
            charge_status = "unavailable"
            specific = next(iter(dict.fromkeys(selected_charge_reasons)), None)
            charge_reason = ("No held Weapon, motion, or grip currently passes the native Charge "
                "declaration checks for this target." + (f" {specific}" if specific else
                    " Select a currently perceived opposing Being." if not charge_targets else ""))
        first_charge = charge_options[0] if charge_options else None
        charge_duration = (None if first_charge is None
                           else first_charge["duration_seconds"])
        catalog_rows.append({"name": "Charge", "group": "Being targets",
            "target_type": "being", "required_skill": "none", "is_melee": True,
            "status": charge_status, "display_name":
                f"Charge · {first_charge['type']} {first_charge['motion']} · {first_charge['grip']} ({charge_duration:g} s)"
                if first_charge is not None else "Charge",
            "reason": charge_reason, "target": charge_target,
            "target_options": charge_target_options,
            "weapon_options": charge_options, "charge": True,
            "duration_seconds": charge_duration})

        if supported_actions.get(RunAction):
            run_available = (candidate.encounter.initiated and not any(
                type(action) is RunAction and action.actor_id == player.id
                and action.id in candidate.encounter.pending_action_list
                for action in candidate.universe.event_history.values()))
            run_reason = ("Ordinary target-free Run is available at the current Encounter time."
                          if run_available else
                          "Run requires an active Encounter and no pending Run Action.")
            run_status = "available" if run_available else "unavailable"
        else:
            run_status = "not_implemented"
            run_reason = "The native Run scheduler or resolver contract is unavailable."
        arena_rows = [{"name": "Run", "group": "Arena Actions", "status": run_status,
                       "reason": run_reason}]
        movement_ready = (movement_available if movement_available is not None else
            (player.posture in ("standing", "crouching", "lying")
             and player.hex_facing is not None and player.get_position() is not None))
        arena_rows.append({"name": "Move", "group": "Movement",
            "status": "available" if movement_ready else "unavailable",
            "reason": ("Choose a destination hex and lawful rate in the Move dialog; "
                "ordinary translational movement is independent of the Run skill Action."
                if movement_ready else _MOVEMENT_DISABLED)})
        in_situ_available = (supported_actions.get(Action, False)
            and candidate.encounter.initiated and player.get_position() is not None
            and player.get_hit_points() > 0 and not player.is_helpless()
            and not candidate.encounter._choice_book.actor_planned_now(player.id))
        current_facing = player.hex_facing
        facing_choices = [{"value": facing, "label": f"Heading {facing}"}
            for facing in range(12) if facing != current_facing]
        current_posture = player.get_posture()
        posture_choices = []
        if current_posture in ("standing", "kneeling", "crouching", "lying"):
            posture_labels = {"standing": "Stand", "kneeling": "Kneel",
                              "crouching": "Crouch", "lying": "Lie down"}
            posture_choices = [{"value": posture, "label": posture_labels[posture]}
                for posture in ("standing", "kneeling", "crouching", "lying")
                if posture != current_posture
                and not (current_posture == "lying" and posture == "standing"
                         and (player.get_skill_level("tumble") or 0) <= 0)]
        for action_name, choices in (("Change facing", facing_choices),
                                     ("Change posture", posture_choices)):
            enabled = in_situ_available and bool(choices)
            arena_rows.append({"name": action_name, "group": "Movement",
                "status": "available" if enabled else "unavailable",
                "reason": ("One-second in-situ native transaction; no translational movement."
                    if enabled else "Requires an active Encounter, positioned able Being, no existing player plan, and a represented eligible change."),
                "choices": choices if enabled else []})
        for sense in ('search', 'listen'):
            enabled = (candidate.encounter.initiated
                       and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                       and supported_actions.get(SpotAction, False)
                       and not _native_spot_actions(candidate, player.id, sense))
            arena_rows.append({"name": sense.title(), "group": "Discovery Actions",
                "status": "available" if enabled else "unavailable",
                "reason": (f"Native six-second target-free {sense.title()}; no candidate or identity is required. "
                    + ("Authored reachable/examinable premises determine whether discovery can occur." if sense == 'search' else
                       "Authored audibility premises determine whether discovery can occur.")
                    if enabled else "Activate the native Encounter before choosing this six-second Action.")})
        if evidence is not None and evidence.category == "being":
            bash_options = self._shield_bash_options(candidate, player, entity_id, evidence)
            catalog_rows.append({
                "name": "Shield bash", "group": "Being targets", "target_type": "being",
                "required_skill": "armed combat", "is_melee": True,
                "status": "available" if bash_options else "unavailable",
                "display_name": "Shield bash",
                "reason": ("Choose an equipped non-tower shield and native attack motion. "
                    "Off-hand status uses explicit dominant-hand evidence; the adopted penalty "
                    "applies unless Ambidexterity is present." if bash_options else
                    "Shield bash requires an eligible equipped shield, known dominant hand, and supported attack motion."),
                "target": {"handle": handle, "name": selected["name"],
                           "type": selected["type"], "present_state": selected["present_state"]},
                "weapon_options": bash_options,
            })

        if not supported_actions.get(SpotAction):
            spot_status = "not_implemented"
            spot_reason = "The native Spot scheduler or resolver contract is unavailable."
        elif (self._authored_scenario_id == "arena-spot-demo"
                and candidate.encounter.initiated
                and self._encounter_mode in ("player_vs_arena", "player_vs_player")
                and len(eligible_discovery_targets(candidate.encounter,
                    player.id, 'spot')) == 1
                and not any(item.id in candidate.encounter.pending_action_list
                    or any(item.id in record.view.action_ids
                           and record.view.state in ("accepted", "executing")
                           for record in candidate.encounter._choice_book._choices.values())
                    for item in _native_spot_actions(candidate, player.id))):
            spot_status = "available"
            spot_reason = "Native target-free Spot is a six-second Action; it does not disclose a target identity."
        else:
            spot_status, spot_reason = "unavailable", (
                "No unfamiliar participant is eligible for target-free Spot." if
                self._authored_scenario_id == "arena-spot-demo" and candidate.encounter.initiated
                else _SPOT_DISABLED)
        arena_rows.append({"name": "Spot", "group": "Arena Actions",
                           "status": spot_status, "reason": spot_reason})

        if supported_actions.get(PickUpAction):
            pickup_available, pickup_reason = self._pickup_status_unlocked(
                candidate, player, entity_id, evidence)
            pickup_status = "available" if pickup_available else "unavailable"
        else:
            pickup_status = "not_implemented"
            pickup_reason = "The native Pick up scheduler or resolver contract is unavailable."
        arena_rows.append({
            "name": "Pick up", "group": "Arena Actions", "status": pickup_status,
            "reason": pickup_reason,
            "target": (None if selected is None else {
                "handle": handle, "name": selected["name"], "type": selected["type"],
                "present_state": selected["present_state"],
            }),
        })
        dodge_reason = "Prepare a native two-second Dodge, then assign it to an observed strike before its outcome."
        dodge_status = "unavailable"
        dodge_target = None
        dodge_mode = "prepare"
        dodge_timing = []
        dodge_strategy_limits = None
        if selected is not None:
            dodge_target = {"handle": handle, "name": selected["name"],
                            "type": selected["type"],
                            "present_state": selected["present_state"]}
        if not supported_actions.get(MeleeDefense, False):
            dodge_status = "not_implemented"
            dodge_reason = "The native MeleeDefense scheduler or resolver contract is unavailable."
        else:
            retained = self._retained_defense(candidate, player, "dodge")
            pending_defense = self._latest_melee_defense(candidate, player)
            if retained is not None:
                dodge_mode = "use"
                try:
                    _, prepared, strike = self._player_dodge_preflight(
                        candidate, player, entity_id, evidence)
                    dodge_status = "available"
                    dodge_reason = (f"Native Dodge is ready. Assign it to the observed strike resolving at "
                                    f"second {strike.end_time:g}; its ordinary attack roll decides whether it succeeds.")
                except ArenaBrowserRequestError as exc:
                    dodge_reason = str(exc)
            elif self._melee_defense_pending(candidate, pending_defense):
                dodge_reason = "A native Dodge preparation or assignment is already resolving."
            elif candidate.encounter._choice_book.actor_planned_now(player.id):
                dodge_reason = "The player already has an accepted native Action."
            else:
                try:
                    pool = MeleeDefense.dodge_strategy_pool(player, candidate.universe)
                    dodge_timing = list(range(pool + 1))
                    dodge_strategy_limits = _strategy_preview_limits({
                        "pool": pool, "attack": 0, "defense": pool,
                        "timing": pool, "extra_damage": 0,
                        "defense_base_level": 0}, 2)
                    dodge_status = "available"
                    dodge_reason = (f"Native Dodge: {pool} strategy points from Dexterity, Tumble ranks, and armor; "
                                    "allocate them between defense and timing before preparation.")
                except (TypeError, ValueError) as exc:
                    dodge_reason = str(exc)
        arena_rows.append({"name": "Dodge", "group": "Attack responses",
                           "status": dodge_status, "reason": dodge_reason,
                           "target": dodge_target if dodge_mode == "use" else None,
                           "dodge_mode": dodge_mode, "dodge_timing": dodge_timing,
                           "strategy_pool": (len(dodge_timing) - 1 if dodge_timing else None),
                           "strategy_limits": dodge_strategy_limits})
        parry_status, parry_reason = "unavailable", "Parry requires an actually held weapon with advanced weapon skill."
        parry_mode = "prepare"
        parry_options = []
        parry_target = None
        if selected is not None:
            parry_target = {"handle": handle, "name": selected["name"],
                            "type": selected["type"], "present_state": selected["present_state"]}
        if not supported_actions.get(MeleeDefense, False):
            parry_status, parry_reason = "not_implemented", "The native MeleeDefense scheduler or resolver contract is unavailable."
        elif candidate.encounter._choice_book.actor_planned_now(player.id):
            parry_reason = "The player already has an accepted native Action."
        else:
            armed = player.armed_with(candidate.universe)
            ready_sources = [self._retained_defense(candidate, player, "parry", weapon_id)
                             for weapon_id in sorted(armed.values())]
            ready_sources = [source for source in ready_sources if source is not None]
            if ready_sources:
                parry_mode = "use"
                attacker = candidate.encounter.get_being(entity_id) if type(entity_id) is str else None
                ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
                strike = (None if attacker is None else
                          self._visible_incoming_strike(candidate, player, attacker, ledger))
                for source in ready_sources:
                    obj_handle = self._view_handles.get(source.instrument_id)
                    if obj_handle is None:
                        continue
                    parry_options.append({"weapon_handle": obj_handle,
                                          "motion": source.parry_motion or "swing",
                                          "name": candidate.universe.get_object_by_id(source.instrument_id).name})
                    if strike is not None and attacker is not None:
                        try:
                            probe = MeleeDefense(candidate.encounter, player.id, attacker.id,
                                kind="parry", target_action_id=strike.id,
                                prepared_defense_action_id=source.id)
                            candidate.encounter.prepare_action(probe)
                            parry_status = "available"
                            parry_reason = "Retained native Parry can be assigned before this observed strike's outcome."
                        except (TypeError, ValueError, RuntimeError) as exc:
                            parry_reason = str(exc)
            else:
                current = self._latest_melee_defense(candidate, player)
                if self._melee_defense_pending(candidate, current):
                    parry_reason = "A native defense Action is already preparing or resolving."
                else:
                    from weapon import WeaponInstance
                    for weapon_id in sorted(armed.values()):
                        weapon = candidate.universe.get_object_by_id(weapon_id)
                        if (type(weapon) is not WeaponInstance
                                or player.get_weapon_skill_level(weapon.original.obj_type) <= 1):
                            continue
                        weapon_handle = self._view_handles.get(weapon_id)
                        if weapon_handle is None:
                            continue
                        for motion, timing in (("swing", weapon.St()), ("thrust", weapon.Tt())):
                            parry_options.append({"weapon_handle": weapon_handle,
                                "motion": motion, "timing_seconds": timing,
                                "name": weapon.name})
                    if parry_options:
                        parry_status = "available"
                        parry_reason = "Prepare Parry target-free with an actually held, advanced-skill weapon; choose its swing or thrust timing."
        arena_rows.append({"name": "Parry (armed)", "group": "Attack responses",
                           "status": parry_status, "reason": parry_reason,
                           "target": parry_target if parry_mode == "use" else None,
                           "parry_mode": parry_mode, "parry_options": parry_options})
        unarmed_parry_status, unarmed_parry_reason = "unavailable", "Unarmed Parry requires a functional arm and positive Unarmed skill."
        unarmed_parry_mode = "prepare"
        unarmed_parry_options = []
        if not supported_actions.get(MeleeDefense, False):
            unarmed_parry_status, unarmed_parry_reason = "not_implemented", "The native MeleeDefense scheduler or resolver contract is unavailable."
        elif candidate.encounter._choice_book.actor_planned_now(player.id):
            unarmed_parry_reason = "The player already has an accepted native Action."
        else:
            from hand_resources import functional_hands
            hands = functional_hands(player.current.body_parts,
                getattr(getattr(player.current, "states", None), "states", {}))
            skilled = (player.get_skill_level("unarmed combat") or 0) > 0
            ready_unarmed = self._retained_defense(candidate, player, "parry", require_unarmed=True)
            if ready_unarmed is not None:
                unarmed_parry_mode = "use"
                unarmed_parry_options = [{"hand": ready_unarmed.parry_hand,
                    "name": ready_unarmed.parry_hand}]
                attacker = candidate.encounter.get_being(entity_id) if type(entity_id) is str else None
                ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
                strike = None if attacker is None else self._visible_incoming_strike(candidate, player, attacker, ledger)
                if strike is not None:
                    try:
                        probe = MeleeDefense(candidate.encounter, player.id, attacker.id,
                            kind="parry", target_action_id=strike.id,
                            prepared_defense_action_id=ready_unarmed.id)
                        candidate.encounter.prepare_action(probe)
                        unarmed_parry_status = "available"
                        unarmed_parry_reason = "Retained Unarmed Parry can be assigned before this observed strike's outcome."
                    except (TypeError, ValueError, RuntimeError) as exc:
                        unarmed_parry_reason = str(exc)
            else:
                pending = self._latest_melee_defense(candidate, player)
                if self._melee_defense_pending(candidate, pending):
                    unarmed_parry_reason = "A native defense Action is already preparing or resolving."
                elif skilled:
                    unarmed_parry_options = [{"hand": hand, "name": hand}
                        for hand in ("left hand", "right hand") if hand in hands]
                    if unarmed_parry_options:
                        unarmed_parry_status = "available"
                        unarmed_parry_reason = "Prepare with a designated functional arm; adopted readiness is normally three seconds after Swing timing adjustment."
        arena_rows.append({"name": "Parry (unarmed)", "group": "Attack responses",
            "status": unarmed_parry_status, "reason": unarmed_parry_reason,
            "target": parry_target if unarmed_parry_mode == "use" else None,
            "parry_mode": unarmed_parry_mode, "parry_options": unarmed_parry_options})
        shield_options = []
        block_status, block_reason = "unavailable", "No native shield is equipped in a functioning arm."
        shields = player.shielded_with(candidate.universe)
        # A role can refresh or retry within the same observed attack window.
        # Reuse only handles that still appear in this eligible projection.
        prior_attack_handles = {attack_id: handle
                                for handle, attack_id in self._shield_attack_handles.items()}
        self._shield_attack_handles = {}
        known_incoming = {}
        if ledger is not None and ledger.observer_id == player.id:
            for incoming in self._all_melee_actions(candidate):
                if (type(incoming) is not MeleeStrike
                        or incoming.id not in candidate.encounter.pending_action_list
                        or incoming.target_id != player.id
                        or incoming.start_time >= candidate.encounter.time
                        or incoming.start_time + 1 > candidate.encounter.time
                        or incoming.end_time <= candidate.encounter.time
                        or not candidate.encounter.is_aware(player.id, incoming.actor_id)):
                    continue
                observed = next((row for row in ledger.current
                                 if row.entity_id == incoming.actor_id
                                 and row.category == "being"
                                 and row.present_state == "present"
                                 and row.time == candidate.encounter.time), None)
                if observed is not None:
                    known_incoming.setdefault(incoming.end_time, []).append(incoming)
            from throwing import ProjectileFlight
            for object_id in candidate.encounter.non_being_object_list:
                projectile = candidate.universe.get_object_by_id(object_id)
                flight = (None if projectile is None else object.__getattribute__(
                    projectile, '__dict__').get('_projectile_flight'))
                if (type(flight) is not ProjectileFlight or flight.target_id != player.id
                        or flight.status != 'in_flight'
                        or not candidate.encounter.time < flight.impact_time
                        or flight.impact_time > candidate.encounter.time + 1):
                    continue
                prior_view = self._observer_saw_entity_between_unlocked(
                    object_id, flight.release_time, candidate.encounter.time,
                    end_inclusive=False)
                if prior_view:
                    known_incoming.setdefault(candidate.encounter.time + 1, []).append(
                        (projectile, flight))
        for _slot, shield_id in sorted(shields.items()):
            shield_handle = self._view_handles.get(shield_id)
            shield = candidate.universe.get_object_by_id(shield_id)
            if shield_handle is not None and shield is not None:
                shield_options.append({"handle": shield_handle, "name": shield.name,
                                       "size": shield.get_weapon_size(),
                                       "magic_bonus": shield.current.magic_bonus})
                for boundary, attacks in sorted(known_incoming.items()):
                    attack_options = []
                    for attack in attacks:
                        attack_id = attack[0].id if isinstance(attack, tuple) else attack.id
                        opaque = prior_attack_handles.get(attack_id)
                        if opaque is None:
                            opaque = prior_attack_handles[attack_id] = secrets.token_urlsafe(18)
                        self._shield_attack_handles[opaque] = attack_id
                        if isinstance(attack, tuple):
                            projectile, flight = attack
                            attack_options.append({"handle": opaque,
                                "attacker_handle": self._view_handles.get(flight.attacker_id),
                                "name": projectile.name or projectile.current.obj_type,
                                "kind": "visible projectile flight",
                                "boundary": boundary})
                        else:
                            attack_options.append({"handle": opaque,
                                "attacker_handle": self._view_handles.get(attack.actor_id),
                                "name": attack.event_type.title(),
                                "kind": "melee attack",
                                "boundary": boundary})
                    arena_rows.append({"name": "Allocate passive shield coverage",
                        "group": "Attack responses", "status": "available",
                        "reason": (f"Choose up to {int(shield.get_weapon_size())} already observed attacks resolving at second {boundary:g}. This zero-time choice uses no Action capacity; same-second hidden attacks are not shown."),
                        "shield_handle": shield_handle, "shield_name": shield.name,
                        "shield_size": int(shield.get_weapon_size()),
                        "magic_bonus": shield.current.magic_bonus,
                        "attack_options": attack_options})
                if entity_id is not None and evidence is not None:
                    bonus = shield.current.magic_bonus
                    splits = [(0, 0)]
                    if type(bonus) is int and bonus > 0:
                        splits.extend((size_points, timing_points)
                            for size_points in range(bonus + 1)
                            for timing_points in range(bonus - size_points + 1)
                            if size_points or timing_points)
                    for size_points, timing_points in splits:
                        try:
                            self._player_block_preflight(candidate, player, entity_id,
                                evidence, shield_id, size_points, timing_points)
                            block_status = "available"
                            block_reason = (f"Native Block with {shield.name}; choose a legal magic split whose "
                                "shield-size timing completes at the observed attack or projectile boundary.")
                            break
                        except ArenaBrowserRequestError as exc:
                            block_reason = str(exc)
                    if block_status == "available":
                        break
        arena_rows.append({"name": "Block", "group": "Attack responses",
                           "status": block_status, "reason": block_reason,
                           "target": dodge_target, "shields": shield_options})
        yield_status, yield_reason = "unavailable", "Choose an accepted destination away from the attacker first."
        if supported_actions.get(MeleeDefense, False):
            try:
                self._player_yield_preflight(candidate, player, entity_id, evidence)
                yield_status = "available"
                yield_reason = "Native Yield: one second of committed movement away from the attacker, completing with its currently perceived strike."
            except ArenaBrowserRequestError as exc:
                yield_reason = str(exc)
        arena_rows.append({"name": "Yield", "group": "Attack responses",
                           "status": yield_status, "reason": yield_reason,
                           "target": dodge_target})
        contact_program_status, contact_program_reason = (
            "unavailable", "Requires one reciprocal physical Grip and an acquired Multi-action skill.")
        if (supported_actions.get(Action, False)
                and (player.get_skill_level("multi-action") or 0) > 0
                and entity_id is not None and evidence is not None):
            try:
                self._grappling_preflight(candidate, player, entity_id, evidence, "grapple")
                self._grappling_preflight(candidate, player, entity_id, evidence, "break hold")
                contact_program_status = "available"
                contact_program_reason = (
                    "Declare initial Grapple and Break hold together using their native six-second and one-second timings.")
            except ArenaBrowserRequestError as exc:
                contact_program_reason = str(exc)
        arena_rows.append({"name": "Multiple Grapple + Break hold", "group": "Physical contact",
                           "status": contact_program_status, "reason": contact_program_reason,
                           "target": dodge_target, "event_type": "multiple-contact"})
        # Tower placement is an equipment operation on the observed shield
        # Object, not a general attack-catalog Action. Offer only the native
        # two-second transitions supported by the current observer evidence.
        if (evidence is not None and evidence.category == "object"
                and selected is not None):
            from weapon import WeaponInstance, native_tower_shield_plant
            tower = candidate.universe.get_object_by_id(entity_id)
            if (type(tower) is WeaponInstance
                    and "tower" in tower.current.obj_type.casefold()):
                plant = native_tower_shield_plant(tower)
                operation = None
                if evidence.present_state == "carried" and plant is None:
                    operation = "plant"
                    reason = "Plant this carried tower shield at your post-movement location; it leaves your carried protection."
                    if (entity_id not in player.possessions
                            or tower.parent_container_id != player.id
                            or tower.get_position() is not None
                            or entity_id in player.weapons
                            or entity_id in player.current.body_parts.values()
                            or tower.geometry is not None or tower.visual_occlusion is not None):
                        operation = None
                        reason = "Planting requires the unborne tower shield in your exclusive carried custody."
                elif (evidence.present_state == "ground" and plant is not None
                      and plant["owner_id"] == player.id):
                    operation = "orient"
                    reason = "Reorient the planted tower shield; its facing does not follow you."
                facings = ([] if player.hex_facing is None else [
                    {"facing": (player.hex_facing + offset) % 12,
                     "label": ("ahead" if offset == 0 else
                               "ahead-left" if offset == 1 else "ahead-right")}
                    for offset in (0, 1, -1)])
                supported = _has_native_transactional_action_contract(ShieldEquipmentAction)
                if operation is None:
                    status = "unavailable"
                elif not supported:
                    status = "unavailable"
                    reason = "The native tower-shield Action contract is unavailable."
                elif player.hex_facing is None or player.get_position() is None:
                    status = "unavailable"
                    reason = "Tower placement requires known continuous position and forward facing."
                else:
                    status = "available"
                catalog_rows.append({"name": ("Plant Tower Shield" if operation == "plant"
                    else "Orient Tower Shield"), "group": "Equipment",
                    "target_type": "weapon", "required_skill": "", "is_melee": False,
                    "status": status,
                    "display_name": ("Plant Tower Shield (2 s)" if operation == "plant"
                                     else "Orient Tower Shield (2 s)"),
                    "reason": reason, "target": {"handle": handle,
                        "name": selected["name"], "type": selected["type"],
                        "present_state": selected["present_state"]},
                    "duration_seconds": 2, "operation": operation or
                        ("plant" if evidence.present_state == "carried" else "orient"),
                    "hands": [], "facings": facings})
        book = candidate.encounter._choice_book
        player_id = player.id
        has_active_program = any(record.view.state in ("accepted", "executing")
            and len(record.members) > 1
            and any(member.action.actor_id == player_id for member in record.members)
            for record in book._choices.values())
        if has_active_program:
            arena_rows.append({"name": "Cancel Action program", "group": "Active actions",
                "status": "available", "reason": "Cancel an accepted ordered program or stop its unresolved members and future cycles."})
        skill_ranks = sorted((str(name), rank) for name, rank in
            player.current.skills.get_skills().items()
            if type(name) is str and type(rank) is int and rank >= 0)
        weapon_ranks = sorted((str(name), rank) for name, rank in
            player.current.skills.weapon_skills.items()
            if type(name) is str and type(rank) is int and rank >= 0)
        from multiple_action_rules import priority_allocations
        resources = {"multi_action_skill": player.get_skill_level("multi-action") or 0,
            "priority_allocations": priority_allocations(),
            "strength_points": max(0, (player.STR() - 10) // 2),
            "dexterity_points": max(0, (player.DEX() - 10) // 2),
            "skill_ranks": [{"name": name, "rank": rank} for name, rank in skill_ranks],
            "weapon_ranks": [{"name": name, "rank": rank} for name, rank in weapon_ranks]}
        # These native Actions were also emitted as Arena supplements. Keep one
        # catalog entry per selectable Action and let the native preflight row
        # supply its eligibility, details, and composer name.
        native_supplements = {
            "block": "Block", "charge": "Charge", "dodge": "Dodge",
            "stun": "Stun", "subdue": "Subdue", "yield": "Yield",
        }
        for source_name, canonical_name in native_supplements.items():
            source = next(row for row in catalog_rows
                          if row["name"].casefold() == source_name)
            supplements = ((row, rows) for rows in (catalog_rows, arena_rows)
                           for row in rows
                           if row is not source and row["name"] == canonical_name)
            supplement_match = next(supplements, None)
            if supplement_match is not None:
                supplement, supplement_rows = supplement_match
                source.clear()
                source.update(supplement)
                supplement_rows.remove(supplement)
            else:
                source.update({"name": canonical_name,
                    "group": "Being targets" if source_name == "charge" else
                             "Attack responses" if source_name in ("block", "dodge", "yield") else
                             "Being targets",
                    "display_name": canonical_name, "status": "unavailable",
                    "reason": "Select a currently perceived opposing Being first."})
        ready_object = next((row for row in catalog_rows
                             if row.get("name", "").casefold() == "ready object"), None)
        nock_options = []
        nock_reason = ("Nock requires a held ordinary Bow and compatible carried Arrow; "
                       "it is distinct from the Ready Action and uses its own adopted timing.")
        from weapon import WeaponInstance
        if supported_actions.get(ReadyPreparationAction, False):
            for held_weapon_id in dict.fromkeys(player.current.body_parts.values()):
                if held_weapon_id is None:
                    continue
                held_weapon = candidate.universe.get_object_by_id(held_weapon_id)
                held_handle = self._view_handles.get(held_weapon_id)
                if type(held_weapon) is not WeaponInstance or held_handle is None:
                    continue
                held_evidence = next((row for row in ledger.current
                    if row.entity_id == held_weapon_id), None)
                options, option_reason = self._ready_preparation_options_unlocked(
                    candidate, player, held_weapon_id, held_evidence)
                for option in options:
                    if option.get("motion") != "nock":
                        continue
                    for ammunition in option.get("ammunition", ()):
                        nock_options.append({
                            "launcher_handle": held_handle,
                            "launcher_name": held_weapon.name or held_weapon.current.obj_type,
                            "ammunition_handle": ammunition["handle"],
                            "ammunition_name": ammunition["name"],
                            "duration_seconds": option["duration_seconds"],
                            "timing_strategy_pool": option.get("timing_strategy_pool", 0),
                            "strategy_limits": option.get("strategy_limits"),
                        })
        if ready_object is not None:
            ready_motions = list(ready_object.get("motions", ()))
            ready_object["motions"] = [option for option in ready_motions
                if option.get("motion") not in ("nock", "span", "load", "reload")]
            reload_options = [{**option, "launcher_handle": handle,
                "launcher_name": ready_object.get("target", {}).get("name", "Repeating crossbow")}
                for option in ready_motions if option.get("motion") == "reload"]
            if not ready_object["motions"]:
                ready_object["status"] = "unavailable"
                ready_object["reason"] = "No other native Ready Object motion is currently available."
            else:
                ready_object["status"] = "available"
                ready_object["reason"] = "Ready prepares the selected motion; Nock/Span/Load are separate Actions."
        pending_nock = any(
            action_id in candidate.encounter.pending_action_list
            and type(candidate.universe.event_history.get(action_id)) is ReadyPreparationAction
            and candidate.universe.event_history[action_id].actor_id == player.id
            and candidate.universe.event_history[action_id].ready_motion == "nock"
            for action_id in candidate.universe.event_history)
        nock_available = (bool(nock_options) and not pending_nock
                          and supported_actions.get(ReadyPreparationAction, False)
                          and not candidate.encounter._choice_book.actor_planned_now(player.id))
        if nock_available:
            nock_reason = ("Native Bow Nock uses the selected compatible held Arrow and its own legal "
                           "timing allocation; the same missile remains identified through Shoot.")
        elif pending_nock:
            nock_reason = "A native Nock Action is already pending for this Being."
        catalog_rows.append({
            "name": "Nock", "group": "Preparation", "target_type": "object",
            "required_skill": "bow", "is_melee": False,
            "status": "available" if nock_available else "unavailable",
            "display_name": (f"Nock ({nock_options[0]['duration_seconds']:g} s)"
                             if nock_available else "Nock"),
            "reason": nock_reason,
            "target": (None if not nock_options else {
                "handle": nock_options[0]["launcher_handle"],
                "name": nock_options[0]["launcher_name"],
                "type": candidate.universe.get_object_by_id(next(
                    key for key, value in self._view_handles.items()
                    if value == nock_options[0]["launcher_handle"])).current.obj_type,
                "present_state": "carried"}),
            "nock_options": nock_options,
        })
        selected_preparations = ()
        preparation_reason = "Select a held crossbow with two functional hands."
        if selected is not None and selected.get("category") == "object":
            selected_preparations, preparation_reason = self._ready_preparation_options_unlocked(
                candidate, player, entity_id, evidence)
        span_options = [option for option in selected_preparations
                        if option.get("motion") == "span"]
        catalog_rows.append({"name": "Span crossbow", "group": "Preparation",
            "status": "available" if span_options and not candidate.encounter._choice_book.actor_planned_now(player.id)
                     and supported_actions.get(ReadyPreparationAction, False) else "unavailable",
            "display_name": (f"Span crossbow ({span_options[0]['duration_seconds']:g} s)"
                if span_options else "Span crossbow"),
            "reason": ("Select a compatible held crossbow; its adopted span duration and two-hand requirement are native-validated."
                if span_options else preparation_reason),
            "target": (None if selected is None else {"handle": handle,
                "name": selected["name"], "type": selected["type"],
                "present_state": selected["present_state"]}),
            "span_options": span_options})
        reload_options = []
        reload_options = [option for option in selected_preparations
                          if option.get("motion") in ("reload", "load")]
        load_status = "unavailable"
        load_reason = preparation_reason
        if (reload_options and supported_actions.get(ReadyPreparationAction, False)
                and not candidate.encounter._choice_book.actor_planned_now(player.id)):
            load_status = "available"
            load_reason = ("Load uses the adopted crossbow duration, two functional hands, compatible carried ammunition, and persistent native custody.")
        catalog_rows.append({"name": "Load crossbow", "group": "Preparation",
            "status": load_status, "reason": load_reason,
            "display_name": (f"Load crossbow ({reload_options[0]['duration_seconds']:g} s)"
                if reload_options else "Load crossbow"),
            "target": (None if selected is None else {"handle": handle,
                "name": selected["name"], "type": selected["type"],
                "present_state": selected["present_state"]}),
            "load_options": reload_options})

        # Drop and Regrip use the exact same native state predicates as their
        # existing HTTP Choices. Ask the native scheduler to prepare each
        # candidate before advertising it as selectable.
        drop_options = []
        drop_reason = "No held Object is eligible for a native one-second Drop."
        regrip_status, regrip_reason, regrip_hands = (
            "unavailable", "Select a held Object and an empty functional hand.", [])
        held_object_ids = tuple(dict.fromkeys(identity for slot, identity
            in player.current.body_parts.items()
            if slot in ("left hand", "right hand") and identity is not None))
        for held_id in held_object_ids:
            held_evidence = next((row for row in ledger.current
                if row.entity_id == held_id and row.category == "object"
                and row.present_state == "carried"), None)
            held = candidate.universe.get_object_by_id(held_id)
            held_handle = self._view_handles.get(held_id)
            if (held is None or held_handle is None or held_evidence is None
                    or held_id not in player.possessions or held.parent_container_id != player.id):
                continue
            try:
                drop_action = Action(candidate.universe, candidate.encounter.time,
                    candidate.encounter.time + 1, "drop object", player.id, held_id, None)
                candidate.encounter.prepare_action(drop_action)
            except (TypeError, ValueError, RuntimeError) as exc:
                drop_reason = str(exc)
                continue
            drop_options.append({"handle": held_handle,
                "name": held.name or held.current.obj_type,
                "type": held.current.obj_type,
                "hand": next((slot for slot, identity in player.current.body_parts.items()
                    if identity == held_id), None)})
        drop_status = "available" if drop_options else "unavailable"
        if drop_options:
            drop_reason = "Choose an eligible Object held by this Being; Drop uses the native one-second custody Action."
        selected_view = (None if selected is None else {"handle": handle,
            "name": selected["name"], "type": selected["type"],
            "present_state": selected["present_state"]})
        held_object = (entity_id is not None
            and entity_id in player.possessions
            and entity_id in tuple(player.current.body_parts.values()))
        if held_object and evidence is not None and evidence.category == "object":
            from hand_resources import functional_hands
            obj = candidate.universe.get_object_by_id(entity_id)
            if obj is not None and obj.parent_container_id == player.id:
                source_hand = next((slot for slot, identity in player.current.body_parts.items()
                                    if slot in ("left hand", "right hand")
                                    and identity == entity_id), None)
                states = getattr(getattr(player.current, "states", None), "states", {})
                regrip_hands = [hand for hand in ("left hand", "right hand")
                    if source_hand is not None and hand != source_hand
                    and hand in functional_hands(player.current.body_parts, states)
                    and player.current.body_parts.get(hand) is None]
                if source_hand is not None and entity_id in player.possessions:
                    for destination in regrip_hands:
                        try:
                            regrip_action = Action(candidate.universe,
                                candidate.encounter.time, candidate.encounter.time + 1,
                                "regrip object", player.id, entity_id, None)
                            regrip_action.holder_hand = source_hand
                            regrip_action.grab_hand = destination
                            candidate.encounter.prepare_action(regrip_action)
                            regrip_status = "available"
                            regrip_reason = ("Regrip this Object to the selected empty functional hand "
                                             "as a native one-second Action.")
                            break
                        except (TypeError, ValueError, RuntimeError) as exc:
                            regrip_reason = str(exc)
        pull_status, pull_reason = "unavailable", "Select a perceived Being or Object you currently hold by an established physical Grip."
        pull_directions = ()
        if selected is not None and selected.get("category") in ("being", "object"):
            from physical_contact import active_contact_state
            from hex_facing import classify_vector
            from physical_contact import active_pull_object_grip_state
            active_grips, _controls = active_contact_state(candidate.encounter)
            pull_directions = tuple(index for index in range(12)
                if player.hex_facing is not None and classify_vector(
                    player.hex_facing, (math.sin(math.radians(index * 30)),
                        math.cos(math.radians(index * 30)), 0.0)).value == 'non_forward')
            has_grip = (any(row[1] == player.id and row[2] == entity_id
                            for row in active_grips) if selected.get("category") == "being"
                else any(row[0] == entity_id and row[2] == player.id
                         for row in active_pull_object_grip_state(candidate.encounter)))
            actor_options = []
            if self._authored_scenario_id == "physical-rope-tug-demo":
                from physical_contact import active_pull_object_grip_state
                rope_grips = active_pull_object_grip_state(candidate.encounter,
                    (entity_id,) if selected.get("category") == "object" else ())
                for participant in candidate.participants:
                    being = participant.native.being
                    if selected.get("category") == "object":
                        held = any(row[0] == entity_id and row[2] == being.id
                                   for row in rope_grips)
                    else:
                        held = any(row[1] == being.id and row[2] == entity_id
                                   for row in active_grips)
                    actor_handle = self._view_handles.get(being.id)
                    if held and actor_handle is not None:
                        actor_options.append({"handle": actor_handle,
                            "name": being.name or ("Player" if being.id == player.id else "Other participant"),
                            "direction_options": tuple(index for index in range(12)
                                if being.hex_facing is not None and
                                __import__('hex_facing').classify_vector(being.hex_facing,
                                    (math.sin(math.radians(index * 30)),
                                     math.cos(math.radians(index * 30)), 0.0)).value == 'non_forward')})
            else:
                actor_options = []
            if has_grip or actor_options:
                pull_status, pull_reason = "available", ("One-second Pull; state willingness and choose a non-forward heading."
                    if selected.get("category") == "being" else
                    "One-second physical Pull on the receipt-gripped free Object; choose a non-forward heading.")
            else:
                pull_reason = "Pull requires an established physical Grip on the selected Being."
        arena_rows.extend((
            {"name": "Drop", "group": "Equipment", "status": drop_status,
             "reason": drop_reason, "target": selected_view,
             "drop_options": drop_options},
            {"name": "Regrip", "group": "Equipment", "status": regrip_status,
             "reason": regrip_reason, "target": selected_view, "hands": regrip_hands},
            {"name": "Pull", "action_id": "pull", "event_type": "pull",
             "group": "Physical contact", "status": pull_status,
             "reason": pull_reason, "direction_options": pull_directions,
             "actor_options": actor_options,
             "requires_willingness": bool(selected is not None and selected.get("category") == "being"), "duration_seconds": 1,
             "target": selected_view},
        ))
        # The display catalog is an invariant inventory. Contextual rows above
        # remain the sole source of eligibility and explanations; this final
        # projection supplies unavailable placeholders for recognized Actions
        # whose route-specific row is absent in the current context.
        contextual = {}
        for row in (*catalog_rows, *arena_rows):
            name = row.get("name")
            if type(name) is str and name.casefold() not in contextual:
                contextual[name.casefold()] = row
        # Touch and Pick up must be discoverable without first inspecting an
        # Object. Project each currently observed target through the same
        # preflight used by submission, including after movement boundaries.
        contact_options = {"touch": [], "pick-up": []}
        contact_reasons = {"touch": [], "pick-up": []}
        for observed in ledger.current:
            observed_handle = self._view_handles.get(observed.entity_id)
            if (not observed_handle or not observed.currently_observable
                    or observed.entity_id == player.id
                    or observed.category not in ("being", "object", "weapon", "armor")):
                continue
            target_info = {"handle": observed_handle,
                "name": self._display_names.get(observed.entity_id, observed.name),
                "type": observed.type_key, "present_state": observed.present_state}
            try:
                self._touch_preflight(candidate, player, observed.entity_id, observed,
                                      supported=supported_actions.get(Action, False), allow_composition=True)
                contact_options["touch"].append(target_info)
            except ArenaBrowserRequestError as exc:
                contact_reasons["touch"].append(str(exc))
            if observed.category != "being" and observed.present_state == "ground":
                ok, reason = self._pickup_status_unlocked(
                    candidate, player, observed.entity_id, observed)
                if ok:
                    contact_options["pick-up"].append(target_info)
                else:
                    contact_reasons["pick-up"].append(reason)
        inventory_rows = []
        inventory_names = {definition["name"].casefold()
            for definition in _arena_action_inventory()}
        inventory_source_aliases = {"ready weapon", "shoot fixed location",
            "shoot being", "shoot object", "touch being", "touch object",
            "deflect (unarmed)"}
        contextual_aliases = {"draw": "ready weapon"}
        for definition in _arena_action_inventory():
            lookup_name = definition["name"].casefold()
            row = contextual.get(lookup_name)
            if row is None and definition["action_id"] in contextual_aliases:
                row = contextual.get(contextual_aliases[definition["action_id"]])
            if row is None:
                reason = "This Action is currently unavailable in the selected context."
                if definition["action_id"] == "shield-bash":
                    reason = "Select a perceived Being; Shield Bash requires a supported equipped shield and native attack motion."
                elif definition["action_id"] == "plant-tower-shield":
                    reason = "Select a carried, unborne Tower shield to plant it at the current location."
                elif definition["action_id"] == "orient-tower-shield":
                    reason = "Select an owned planted Tower shield to choose its facing."
                row = {"name": definition["name"], "group": definition["group"],
                       "status": "unavailable", "reason": reason}
            else:
                row = dict(row)
            row["action_id"] = definition["action_id"]
            row["name"] = definition["name"]
            row["group"] = definition["group"]
            if definition["action_id"] in contact_options:
                action_id = definition["action_id"]
                options = contact_options[action_id]
                selected_option = next((option for option in options
                    if option["handle"] == handle), None)
                row.update(status="available" if options else "unavailable",
                    target_type="entity" if action_id == "touch" else "object",
                    target_options=options, target=selected_option,
                    reason=("Choose a currently perceived target. Physical Touch access is "
                        "resolved at the native boundary." if action_id == "touch" and options
                        else "Choose a free ground Object in your hex." if options
                        else next(iter(contact_reasons[action_id]),
                            "No currently perceived eligible target is available.")))
            inventory_rows.append(row)
        controls = {}
        for row in (*catalog_rows, *arena_rows):
            name = row.get("name")
            if (type(name) is str and name.casefold() not in inventory_names
                    and name.casefold() not in inventory_source_aliases):
                target_handle = (row.get("target") or {}).get("handle")
                key = (name.casefold(), row.get("shield_handle"), target_handle,
                       row.get("event_type"))
                controls.setdefault(key, row)
        return {"catalog_source": "native Action catalog",
                "entries": inventory_rows,
                "controls": list(controls.values()),
                "program_resources": resources,
                "replacement_available": any(
                    member.action.actor_id == player.id
                    and member.action.end_time > candidate.encounter.time
                    for record in candidate.encounter._choice_book._live_choices.values()
                    if record.view.state in ("accepted", "executing")
                    for member in record.members)}

    def _throw_projectile_options(self, candidate, player, target_id):
        """Return only direct player possessions with observer-owned opaque handles."""
        from object import ObjectInstance
        from weapon import WeaponInstance
        from being import BeingInstance
        from spatial.geometry import AxisAlignedBox
        from throwing import (maximum_throwable_weight_lb,
                              object_throw_preparation_seconds)
        target = candidate.encounter.get_being(target_id) if type(target_id) is str else None
        coup_eligible = bool(target is not None and target is not player
            and candidate.encounter.is_aware(player.id, target.id)
            and target.is_helpless() and not player.is_helpless()
            and target.get_position() is not None and player.get_position() is not None
            and math.hypot(player.get_position().x-target.get_position().x,
                           player.get_position().y-target.get_position().y) <= 0.9144)
        rows = []
        direct_ids = tuple(dict.fromkeys(tuple(player.possessions)
            + tuple(player.weapons) + tuple(value for value in player.current.body_parts.values()
                if value is not None)))
        for object_id in direct_ids:
            obj = candidate.universe.get_object_by_id(object_id)
            handle = self._view_handles.get(object_id)
            if (type(obj) not in (ObjectInstance, WeaponInstance) or isinstance(obj, BeingInstance)
                    or handle is None or obj.parent_container_id not in (None, player.id)
                    or obj.get_position() is not None):
                continue
            weight = obj.current.weight
            is_eligible_weapon = (type(obj) is WeaponInstance
                and object_id in player.weapons
                and object_id in player.current.body_parts.values()
                and obj.current.attacks.get('R', {}).get('t') == 4
                and type(obj.current.attacks.get('R', {}).get('d')) is int
                and type(obj.current.attacks.get('R', {}).get('p')) is str)
            duration = None
            strength = player.current.abilities.STR()
            try:
                if type(obj) is WeaponInstance and is_eligible_weapon:
                    if weight <= maximum_throwable_weight_lb(strength):
                        duration = 4
                elif type(obj) is ObjectInstance and object_id in player.possessions:
                    duration = object_throw_preparation_seconds(strength, weight)
            except (TypeError, ValueError):
                duration = None
            if duration is not None:
                from activities import throw_strategy_limits
                rows.append({"handle": handle, "name": obj.name or obj.current.obj_type,
                    "type": obj.current.obj_type, "weight_pounds": float(weight),
                    "weapon": is_eligible_weapon,
                    "preparation_seconds": duration,
                    "strategy_limits": _strategy_preview_limits(
                        throw_strategy_limits(player, obj), duration),
                    "coup_de_grace": bool(is_eligible_weapon and coup_eligible)})
        return tuple(rows), ("Select an eligible held Object with a native weight and a currently authorized handle."
            if not rows else "")

    def _throw_preflight(self, candidate, player, target_id, evidence,
                         projectile_handle, *, coup_de_grace=False,
                         strategy_values=None):
        from object import ObjectInstance
        from weapon import WeaponInstance
        from being import BeingInstance
        from movement_intent import _HEAVY_LOAD_UPPER_LB
        from throwing import (maximum_throwable_weight_lb,
                              object_throw_preparation_seconds)
        if (type(target_id) is not str or target_id == player.id
                or evidence is None or evidence.entity_id != target_id
                or evidence.category != "being" or evidence.present_state != "present"
                or target_id not in candidate.encounter.being_list):
            raise ArenaBrowserRequestError("Targeted Throw needs a currently perceived opposing Being.")
        projectile_id = next((key for key, value in self._view_handles.items()
                              if value == projectile_handle), None)
        obj = (None if projectile_id is None else
               candidate.universe.get_object_by_id(projectile_id))
        if (type(obj) not in (ObjectInstance,WeaponInstance) or isinstance(obj, BeingInstance)
                or (projectile_id not in player.possessions
                    and not (type(obj) is WeaponInstance and projectile_id in player.weapons
                        and projectile_id in player.current.body_parts.values()))
                or obj.parent_container_id not in (None, player.id)
                or obj.get_position() is not None
                or type(obj.current.weight) not in (int, float)
                or not math.isfinite(obj.current.weight)
                or not 0 < obj.current.weight):
            raise ArenaBrowserRequestError("Throw requires an authorized handle for an eligible Object in the player's custody.")
        strength = player.current.abilities.STR()
        try:
            maximum_weight = maximum_throwable_weight_lb(strength)
            if obj.current.weight > maximum_weight:
                raise ValueError('Object exceeds the adopted maximum throwable weight')
            if type(obj) is WeaponInstance:
                if obj.current.attacks.get('R', {}).get('t') != 4:
                    raise ValueError('native Throw supports held weapons with the authored four-second ranged profile')
            else:
                object_throw_preparation_seconds(strength, obj.current.weight)
        except (TypeError, ValueError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        if type(coup_de_grace) is not bool:
            raise ArenaBrowserRequestError("The thrown Coup de grace selector must be Boolean.")
        if coup_de_grace and (type(obj) is not WeaponInstance
                or not candidate.encounter.is_aware(player.id, target_id)
                or player.is_helpless()):
            raise ArenaBrowserRequestError("Thrown Coup de grace requires an aware helpless target and an able Actor.")
        reference = _HEAVY_LOAD_UPPER_LB.get(strength)
        if type(reference) not in (int, float) or not math.isfinite(reference) or reference <= 0:
            raise ArenaBrowserRequestError("The adopted heavy-load reference for this Strength is unavailable.")
        allocation = (None if strategy_values is None else
                      _validated_throw_strategy(player, obj, strategy_values))
        action = ThrowAction(candidate.universe, player.id, projectile_id,
            candidate.encounter.time, heavy_load_reference_lb=reference,
            elevation_degrees=45.0, target_id=target_id,
            landing_elevation_m=0.0, coup_de_grace=coup_de_grace,
            strategy=allocation)
        try:
            prepared = action.prepare_schedule(candidate.encounter)
        except (TypeError, ValueError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared, projectile_id

    def _shoot_equipment_options(self, candidate, player):
        from archery_catalog import PROFILES, SIEGE_ENGINE_PROFILES
        from object import ObjectInstance
        from weapon import (WeaponInstance, native_repeating_crossbow_magazine,
                            native_crossbow_load)
        loaded_repeating_ids = set()
        for identity in player.weapons:
            held = candidate.universe.get_object_by_id(identity)
            if type(held) is WeaponInstance and held.current.obj_type == 'Repeating crossbow':
                magazine = native_repeating_crossbow_magazine(held)
                if magazine is not None:
                    if magazine['ammunition_ids']:
                        loaded_repeating_ids.add(magazine['ammunition_ids'][0])
        launchers, ammunition = [], []
        for object_id in sorted(player.possessions):
            obj = candidate.universe.get_object_by_id(object_id)
            handle = self._view_handles.get(object_id)
            if handle is None or obj is None or obj.parent_container_id != player.id:
                continue
            if type(obj) is WeaponInstance and obj.current.obj_type in PROFILES:
                if object_id in player.current.body_parts.values():
                    launchers.append({"handle": handle, "name": obj.name or obj.current.obj_type,
                        "type": obj.current.obj_type})
            elif type(obj) is ObjectInstance:
                if (obj.current.obj_type == 'Bolt, repeating crossbow'
                        and object_id not in loaded_repeating_ids):
                    continue
                ammunition.append({"handle": handle, "name": obj.name or obj.current.obj_type,
                    "type": obj.current.obj_type, "weight_pounds": float(obj.current.weight)})
        # Ground siege engines and their contained payloads are offered only
        # through identities already present in this player's Arena handle map.
        for object_id in sorted(candidate.encounter.non_being_object_list):
            engine = candidate.universe.get_object_by_id(object_id)
            engine_handle = self._view_handles.get(object_id)
            if (type(engine) is not WeaponInstance or engine.current.obj_type
                    not in SIEGE_ENGINE_PROFILES or engine_handle is None
                    or engine.parent_container_id is not None
                    or engine.get_position() is None):
                continue
            launchers.append({"handle": engine_handle,
                "name": engine.name or engine.current.obj_type,
                "type": engine.current.obj_type, "siege": True})
            for payload_id in sorted(candidate.encounter.non_being_object_list):
                payload = candidate.universe.get_object_by_id(payload_id)
                payload_handle = self._view_handles.get(payload_id)
                if (type(payload) is ObjectInstance and payload_handle is not None
                        and payload.parent_container_id == object_id
                        and payload.get_position() is None):
                    ammunition.append({"handle": payload_handle,
                        "name": payload.name or payload.current.obj_type,
                        "type": payload.current.obj_type,
                        "weight_pounds": float(payload.current.weight),
                        "siege_payload": True})
        represented_ammunition = {row['handle'] for row in ammunition}
        for weapon_id in player.weapons:
            launcher = candidate.universe.get_object_by_id(weapon_id)
            if type(launcher) is not WeaponInstance:
                continue
            if launcher.current.obj_type == 'Repeating crossbow':
                magazine = native_repeating_crossbow_magazine(launcher)
                identity = (None if magazine is None or not magazine['ammunition_ids']
                            else magazine['ammunition_ids'][0])
                ammo = (None if identity is None else candidate.universe.get_object_by_id(identity))
                handle = None if ammo is None else self._view_handles.get(ammo.id)
                if (handle is not None and ammo.parent_container_id == launcher.id
                        and handle not in represented_ammunition):
                    ammunition.append({"handle":handle,"name":ammo.name or ammo.current.obj_type,
                        "type":ammo.current.obj_type,"weight_pounds":float(ammo.current.weight)})
                    represented_ammunition.add(handle)
            loaded = native_crossbow_load(launcher)
            ammo = (None if loaded is None else
                candidate.universe.get_object_by_id(loaded['ammunition_id']))
            handle = None if ammo is None else self._view_handles.get(ammo.id)
            if (handle is not None and ammo.parent_container_id == launcher.id
                    and handle not in represented_ammunition):
                ammunition.append({"handle": handle, "name": ammo.name or ammo.current.obj_type,
                    "type": ammo.current.obj_type, "weight_pounds": float(ammo.current.weight)})
        return tuple(launchers), tuple(ammunition)

    def _shoot_preflight(self, candidate, player, target_id, evidence,
                         launcher_handle, ammunition_handle, *, aim_mode='tracked',
                         aim_position=None, aim_radius_m=.05, aim_feature_id=None,
                         crew_handles=(), coup_de_grace=False):
        from archery_catalog import (ENERGY_TAG, profile_for, validate_pairing,
            siege_engine_profile_for, siege_shoot_plan)
        from archery_physics import POUNDS_TO_KILOGRAMS
        from object import ObjectInstance
        from weapon import WeaponInstance, native_repeating_crossbow_magazine
        from being import BeingInstance
        from spatial.geometry import AxisAlignedBox, Sphere
        fixed_aim = aim_mode == 'fixed'
        if type(coup_de_grace) is not bool:
            raise ArenaBrowserRequestError("Shoot Coup de grace mode must be Boolean.")
        if aim_mode not in ('fixed', 'tracked'):
            raise ArenaBrowserRequestError("Shoot aim mode must be fixed or tracked.")
        if fixed_aim:
            if (target_id is not None or evidence is not None
                    or type(aim_position) not in (tuple, list) or len(aim_position) != 3
                    or any(type(value) not in (int, float) or not math.isfinite(value)
                           for value in aim_position)
                    or type(aim_radius_m) not in (int, float)
                    or not math.isfinite(aim_radius_m) or aim_radius_m <= 0):
                raise ArenaBrowserRequestError("Fixed aim needs a finite world-space point and positive region radius.")
        target_is_being = (not fixed_aim and type(target_id) is str and target_id in candidate.encounter.being_list
            and evidence is not None and evidence.category == "being"
            and evidence.present_state == "present")
        target_is_object = (not fixed_aim and type(target_id) is str and target_id in candidate.encounter.non_being_object_list
            and evidence is not None and evidence.category == "object"
            and evidence.present_state in ("present", "ground"))
        if (aim_feature_id is not None and
                (aim_mode != 'tracked' or not target_is_being)):
            raise ArenaBrowserRequestError("A precise feature must be a tracked feature of an observed Being.")
        if aim_feature_id is not None:
            from archery_features import feature_region_for
            feature = feature_region_for(candidate.universe.get_object_by_id(target_id),
                aim_feature_id)
            if feature is None or player.id not in feature['observer_ids']:
                raise ArenaBrowserRequestError("The selected Being has no authored region with that feature ID.")
        if (not fixed_aim and (type(target_id) is not str or target_id == player.id
                or evidence is None or evidence.entity_id != target_id
                or not (target_is_being or target_is_object))):
            raise ArenaBrowserRequestError("Shoot needs a currently observed eligible target.")
        launcher_id = next((key for key, value in self._view_handles.items()
                            if value == launcher_handle), None)
        ammunition_id = next((key for key, value in self._view_handles.items()
                            if value == ammunition_handle), None)
        launcher = None if launcher_id is None else candidate.universe.get_object_by_id(launcher_id)
        missile = None if ammunition_id is None else candidate.universe.get_object_by_id(ammunition_id)
        target = None if fixed_aim else candidate.universe.get_object_by_id(target_id)
        if coup_de_grace and (fixed_aim or not target_is_being
                or player.is_helpless() or target is None
                or not target.is_helpless()
                or not candidate.encounter.is_aware(player.id, target_id)):
            raise ArenaBrowserRequestError(
                "Bow Coup de grace requires an aware, helpless Being target and an able Actor.")
        if fixed_aim:
            target_geometry_ok = True
        elif target_is_being:
            target_geometry_ok = type(target) is BeingInstance
        else:
            target_geometry_ok = (type(target) in (ObjectInstance, WeaponInstance)
                and type(target.geometry) in (AxisAlignedBox, Sphere))
        profile = (None if type(launcher) is not WeaponInstance
                   else profile_for(launcher.current.obj_type))
        siege_profile = (None if type(launcher) is not WeaponInstance else
            siege_engine_profile_for(launcher.current.obj_type))
        if profile is not None and profile.mechanism == 'hand-drawn':
            from weapon import native_bow_handedness
            handedness = native_bow_handedness(launcher)
            dominant = (player.current.tags.get('universe.native_dominant_hand')
                if type(player.current.tags) is dict else None)
            if handedness is None or dominant not in ('left hand','right hand'):
                raise ArenaBrowserRequestError(
                    "Bow orientation or your hand preference is unknown; this legacy bow cannot safely resolve the off-hand modifier.")
        loaded_crossbow = False
        loaded_repeater = False
        if profile is not None and profile.mechanism == 'six-bolt-magazine':
            magazine = native_repeating_crossbow_magazine(launcher)
            loaded_repeater = (magazine is not None and bool(magazine['ammunition_ids'])
                and magazine['ammunition_ids'][0] == ammunition_id
                and missile is not None and missile.parent_container_id == launcher_id)
        if profile is not None and profile.mechanism in (
                'manual-spanning', 'mechanical-spanning'):
            from weapon import native_crossbow_load
            load = native_crossbow_load(launcher)
            loaded_crossbow = (load is not None
                and load.get('ammunition_id') == ammunition_id
                and missile is not None and missile.parent_container_id == launcher_id)
        siege = siege_profile is not None
        if (type(launcher) is not WeaponInstance or type(missile) is not ObjectInstance
                or not target_geometry_ok
                or (not siege and (launcher_id not in player.possessions
                    or launcher_id not in player.current.body_parts.values()
                    or (ammunition_id not in player.possessions
                        and not loaded_crossbow and not loaded_repeater)
                    or (missile.parent_container_id != player.id
                        and not loaded_crossbow and not loaded_repeater)
                    or launcher.get_position() is not None or missile.get_position() is not None))
                or (siege and (not fixed_aim or target_id is not None
                    or launcher_id not in candidate.encounter.non_being_object_list
                    or launcher.parent_container_id is not None
                    or launcher.get_position() is None
                    or ammunition_id not in candidate.encounter.non_being_object_list
                    or missile.parent_container_id != launcher_id
                    or missile.get_position() is not None))):
            raise ArenaBrowserRequestError("Shoot requires an eligible held launcher or represented ground siege engine and its payload.")
        crew_ids = ()
        if siege:
            if type(crew_handles) not in (tuple, list):
                raise ArenaBrowserRequestError("Siege Shoot crew must use known Being handles.")
            crew_ids = tuple(next((key for key, value in self._view_handles.items()
                if value == handle), None) for handle in crew_handles)
            try:
                plan = siege_shoot_plan(candidate.universe, launcher,
                    aim_position, len(crew_ids))
            except (TypeError, ValueError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
            if len(set(crew_ids)) != len(crew_ids) or player.id not in crew_ids:
                raise ArenaBrowserRequestError("Siege Shoot requires distinct selected crew including the lead engineer.")
            for identity in crew_ids:
                member = candidate.encounter.get_being(identity)
                if (member is None or (identity != player.id
                        and not candidate.encounter.is_aware(player.id, identity))
                        or member.get_position() is None or member.is_helpless()
                        or math.dist(member.get_position().as_tuple(),
                            launcher.get_position().as_tuple()) > 1.5):
                    raise ArenaBrowserRequestError("Every siege crew member must be an aware, able Being at the engine.")
        elif crew_handles:
            raise ArenaBrowserRequestError("Crew handles are only valid for siege Shoot.")
        if profile is not None and profile.mechanism == 'hand-drawn':
            from weapon import native_ready_preparation
            preparation = native_ready_preparation(launcher)
            if (preparation is None or preparation.get('owner_id') != player.id
                    or preparation.get('motion') != 'nock'
                    or preparation.get('nocked_ammunition_id') != ammunition_id):
                raise ArenaBrowserRequestError(
                    "Ordinary bow Shoot requires the same arrow to be nocked and visibly held in the other functional hand.")
        if profile is not None and profile.mechanism in ('manual-spanning', 'mechanical-spanning'):
            from weapon import native_crossbow_load, native_ready_preparation
            loaded = native_crossbow_load(launcher)
            preparation = native_ready_preparation(launcher)
            if (loaded is None or loaded.get('ammunition_id') != ammunition_id
                    or preparation is None
                    or (preparation.get('owner_id') != player.id and not loaded_crossbow)
                    or preparation.get('motion') != 'span'):
                raise ArenaBrowserRequestError(
                    "Crossbow Shoot requires a spanned launcher loaded with this exact held bolt.")
        if not siege:
            try:
                validate_pairing(launcher.current.obj_type, missile.current.obj_type,
                    missile.current.weight * POUNDS_TO_KILOGRAMS)
            except (TypeError, ValueError) as exc:
                raise ArenaBrowserRequestError(str(exc)) from exc
        if (profile is not None and profile.minimum_strength is not None
                and player.current.abilities.STR() < profile.minimum_strength):
            raise ArenaBrowserRequestError("Being does not meet this bow profile minimum Strength.")
        energy = launcher.current.tags.get(ENERGY_TAG)
        if energy is not None and (type(energy) not in (int, float)
                or not math.isfinite(energy) or energy <= 0):
            raise ArenaBrowserRequestError("Launcher has an invalid realized archery energy.")
        action = ShootAction(candidate.universe, player.id, target_id,
            launcher_id, ammunition_id, candidate.encounter.time,
            aim_mode=aim_mode,
            aim_position=None if aim_position is None else tuple(aim_position),
            aim_radius_m=aim_radius_m, aim_feature_id=aim_feature_id,
            crew_ids=crew_ids, coup_de_grace=coup_de_grace)
        try:
            prepared = action.prepare_schedule(candidate.encounter)
        except (TypeError, ValueError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        return action, prepared

    def _player_character_sheet_unlocked(self, candidate, participant, position, cell,
                                         movement_plan):
        """Build an allowlisted, live projection from the player's native state.

        This intentionally does not read NPC Generator source records, the
        opponent's Being state, or the historical perception ledger for the
        inventory. Native values are read under the Universe's coordinated
        access boundary while the session lock is already held.
        """
        from atomic_publication import coordinated_access
        from being import BeingInstance

        being = participant.native.being
        if type(being) is not BeingInstance:
            raise ArenaBrowserRequestError("player character sheet requires the native player Being")

        with coordinated_access(candidate.universe):
            current = being.current
            position = being.get_position()
            if position is None:
                raise ArenaBrowserRequestError("native player position is unavailable")
            address = candidate.arena_map.layout.cell_at_position(position)
            cell = None if address is None else {"column": address.column, "row": address.row}
            abilities = current.get_abilities()
            if (type(abilities) is not dict or not abilities
                    or any(type(key) is not str or type(value) not in (int, float)
                           or not math.isfinite(value) for key, value in abilities.items())):
                raise ArenaBrowserRequestError("native player abilities cannot be projected safely")
            initial_profile = object.__getattribute__(being, "__dict__").get(
                "_arena_initial_profile")
            if type(initial_profile) is not dict or initial_profile.get("schema_version") != 2:
                raise ArenaBrowserRequestError("native initial Age/Class/skill provenance is unavailable")
            initial_skills = initial_profile.get("initial_skills")
            if type(initial_skills) is not dict:
                raise ArenaBrowserRequestError("native initial skill provenance is malformed")
            skill_experience = being.skill_experience
            if type(skill_experience) is not dict:
                raise ArenaBrowserRequestError("native skill-practice state cannot be projected safely")
            ordinary_explicit = initial_skills.get("ordinary")
            weapons_explicit = initial_skills.get("weapons")
            if (type(ordinary_explicit) not in (tuple, list)
                    or type(weapons_explicit) not in (tuple, list)):
                raise ArenaBrowserRequestError("explicit initial skill ranks are malformed")
            ordinary_initial = dict(ordinary_explicit)
            weapon_initial = dict(weapons_explicit)
            current_ordinary = current.skills.skills
            current_weapons = current.skills.weapon_skills
            if type(current_ordinary) is not dict or type(current_weapons) is not dict:
                raise ArenaBrowserRequestError("native effective skill ranks are malformed")
            for name, practice in skill_experience.items():
                if type(name) is not str or not name or type(practice) is not int or practice < 0:
                    raise ArenaBrowserRequestError("native skill-practice state cannot be projected safely")

            def validated_rank_map(rank_map):
                for name, rank in rank_map.items():
                    if (type(name) is not str or not name
                            or type(rank) not in (int, float) or not math.isfinite(rank) or rank < 0):
                        raise ArenaBrowserRequestError("native skill ranks cannot be projected safely")
                return {name: rank for name, rank in rank_map.items() if rank > 0}

            current_ordinary = validated_rank_map(current_ordinary)
            current_weapons = validated_rank_map(current_weapons)
            ordinary_initial = validated_rank_map(ordinary_initial)
            weapon_initial = validated_rank_map(weapon_initial)

            # The native dictionaries classify acquired ordinary Skills and
            # weapon Skills, but do not expose a broad combat taxonomy. These
            # four names have explicit combat/defense roles in native resolvers;
            # weapon rows use their configured WeaponDictionary categories.
            combat_skill_names = {"armed combat", "unarmed combat", "multi-action", "tumble"}
            skill_definitions = candidate.universe.library.skill_dictionary.skills
            weapon_categories = candidate.universe.library.weapon_dictionary.object_categories
            weapon_category_by_name = {}
            for category, names in weapon_categories.items():
                for name in names:
                    weapon_category_by_name.setdefault(name, []).append(category)

            def rank_rows(rank_map, *, weapon=False, acquired_names=None):
                rows = []
                for name, rank in sorted(rank_map.items()):
                    definition = skill_definitions.get(name)
                    if type(definition) is not dict:
                        raise ArenaBrowserRequestError("native Skill classification is unavailable")
                    if weapon:
                        classification = "weapon skill"
                        categories = sorted(weapon_category_by_name.get(name, ()))
                    else:
                        ordinary = definition.get("is_ordinary")
                        progressive = definition.get("is_progressive")
                        if type(ordinary) is not bool or type(progressive) is not bool:
                            raise ArenaBrowserRequestError("native Skill classification is malformed")
                        classification = ("ordinary" if ordinary else "extraordinary") + ", " + (
                            "progressive" if progressive else "non-progressive")
                        categories = []
                    rows.append({"name": name, "rank": rank,
                                 "practice_experience": skill_experience.get(name, 0),
                                 "individually_acquired": (acquired_names is None
                                     or name in acquired_names),
                                 "classification": classification,
                                 "native_categories": categories})
                return rows

            # Native current ordinary ranks are the acquired values. A weapon
            # row is individually acquired when present in the initial native
            # profile or subsequently practiced; other positive native weapon
            # ranks are the current category-derived effective value.
            individually_acquired_weapons = set(weapon_initial) | {
                name for name, practice in skill_experience.items() if practice > 0}
            direct_weapons = {name: rank for name, rank in current_weapons.items()
                              if name in individually_acquired_weapons}
            derived_weapons = {name: rank for name, rank in current_weapons.items()
                               if name not in individually_acquired_weapons}
            ordinary_rows = rank_rows(current_ordinary)
            weapon_rows = rank_rows(direct_weapons, weapon=True)
            combat_rows = [row for row in ordinary_rows
                           if row["name"].casefold() in combat_skill_names]
            other_rows = [row for row in ordinary_rows
                          if row["name"].casefold() not in combat_skill_names]
            combat_rows.extend(weapon_rows)
            combat_rows.sort(key=lambda row: (row["name"].casefold(), row["name"]))
            other_rows.sort(key=lambda row: (row["name"].casefold(), row["name"]))
            effective_weapon_rows = rank_rows(derived_weapons, weapon=True,
                                               acquired_names=set())

            practice_names = (set(ordinary_initial) | set(weapon_initial)
                              | set(current_ordinary) | set(current_weapons)
                              | set(skill_experience))
            practice_rows = []
            for name in sorted(practice_names):
                practice = skill_experience.get(name, 0)
                if type(name) is not str or not name or type(practice) is not int or practice < 0:
                    raise ArenaBrowserRequestError("native skill-practice state cannot be projected safely")
                practice_rows.append({"name": name, "experience": practice})

            skill_groups = [
                {"kind": "combat", "skills": combat_rows},
                {"kind": "other_acquired", "skills": other_rows},
                {"kind": "effective_category_weapon", "skills": effective_weapon_rows},
                {"kind": "earned_practice", "skills": practice_rows},
            ]

            experience = being.get_experience()
            hit_points = being.get_hit_points()
            stature_inches, body_weight_pounds = current.length, current.weight
            if (type(current.obj_type) is not str or not current.obj_type.strip()
                    or current.race is not None and type(current.race) is not str
                    or type(experience) not in (int, float) or not math.isfinite(experience)
                    or experience < 0 or type(hit_points) not in (int, float)
                    or not math.isfinite(hit_points)
                    or type(stature_inches) not in (int, float) or not math.isfinite(stature_inches)
                    or stature_inches <= 0
                    or type(body_weight_pounds) not in (int, float)
                    or not math.isfinite(body_weight_pounds) or body_weight_pounds <= 0):
                raise ArenaBrowserRequestError("native player measurements or condition cannot be projected safely")
            states = current.get_states()
            managed = {'stunned_until','subdual_damage','subdual_recovery_anchor',
                       'subdual_unconscious','subdual_damage_current'}
            if type(states) is not dict or any(type(key) is not str or
                    (key == 'unavailable_body_parts'
                     and (type(value) not in (tuple, list)
                          or any(hand not in ('left hand','right hand') for hand in value)))
                    or (key != 'unavailable_body_parts'
                        and type(value) is not bool and key not in managed)
                    for key, value in states.items()):
                raise ArenaBrowserRequestError("native player condition states cannot be projected safely")
            visible_states = {key:value for key,value in states.items() if type(value) is bool}
            stun_until = states.get('stunned_until')
            from action_evaluation import stun_active_at
            stun_remaining = (max(0, math.ceil(stun_until-candidate.encounter.time))
                if type(stun_until) in (int,float) else 0)
            subdual = states.get('subdual_damage',0)
            recovery_anchor = states.get('subdual_recovery_anchor')
            if type(subdual) is int and type(recovery_anchor) in (int,float):
                from action_evaluation import subdual_recovery_state
                subdual, _ = subdual_recovery_state(subdual, recovery_anchor,
                    candidate.encounter.time)
            if type(subdual) is not int or subdual < 0:
                raise ArenaBrowserRequestError("native subdual burden cannot be projected safely")
            visible_states['stunned'] = stun_active_at(stun_until,
                candidate.encounter.time)
            visible_states['subdual_unconscious'] = subdual >= hit_points if subdual else False
            fatigue = being.get_physical_fatigue()
            if (not all(type(value) in (int, float) and math.isfinite(value)
                        and 0 <= value <= 1 for value in (fatigue.q, fatigue.b))
                    or type(being.get_fatigue_level()) is not int
                    or not 0 <= being.get_fatigue_level() <= 5):
                raise ArenaBrowserRequestError("native player fatigue cannot be projected safely")

            inventory = self._native_inventory_projection(candidate, being)
            inventory["carried_weight_pounds"] = truncate_measurement(
                inventory["carried_weight_pounds"])
            anatomy = self._native_hand_projection(being, inventory)
            from arena_perception import _injury_category
            movement = {
                "position_meters": {"x": position.x, "y": position.y, "z": position.z},
                "cell": cell,
                "hex_facing": being.hex_facing,
                "posture": being.posture,
                "selected_plan": None,
                "speed": None,
                "speed_status": "Native rate is evaluated at each committed movement boundary; no ETA is projected.",
            }
            if movement_plan is not None:
                movement["selected_plan"] = {
                    "mode": "follow" if movement_plan.get("destination_kind") == "target" else "fixed",
                    "state": self._movement_outcome or "committed",
                    "action_associated": self._movement_plan.associated_action_id is not None,
                    "rate": movement_plan["rate"],
                    "facing_policy": movement_plan["facing_policy"],
                    "target_name": movement_plan.get("target_name"),
                    "destination_cell": dict(movement_plan["destination_cell"]),
                    "remaining_distance_meters": movement_plan["remaining_distance_meters"],
                }

            class_allocations = [dict(row) for row in initial_profile["class_allocations"]]
            try:
                npcgen_specification = json.loads(participant.native.source_record_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ArenaBrowserRequestError("complete NPC Generator source specification is malformed") from exc
            return {
                "identity": {
                    "display_name": self._player_name,
                    "native_type": current.obj_type,
                    "race": current.race,
                    "age": initial_profile["age_years"],
                    "age_category": initial_profile["age_category"],
                    "age_status": None,
                    "class_levels": class_allocations,
                    "class_levels_status": None,
                    "stature_inches": float(stature_inches),
                    "body_weight_pounds": float(body_weight_pounds),
                },
                "experience": {
                    "total": experience,
                    "initial_total": initial_profile["initial_total_experience"],
                    "class_allocation": class_allocations,
                    "class_allocation_status": None,
                },
                "abilities": [{"name": name, "score": score}
                              for name, score in sorted(abilities.items())],
                "skills": skill_groups,
                "condition": {
                    "hit_points_current": hit_points,
                    "hit_points_maximum": being.original.hit_points,
                    "hit_points_maximum_status": None,
                    "observed_injury": _injury_category(being, hit_points),
                    "legacy_fatigue_level": being.get_fatigue_level(),
                    "physical_fatigue_reserves": {"q": fatigue.q, "b": fatigue.b,
                                                  "profile_status": "resolved" if being.physiology_id else "unresolved"},
                    "posture": being.posture,
                    "conditions": self._condition_labels(visible_states),
                    "stun_remaining_seconds": stun_remaining,
                    "subdual_damage": subdual,
                },
                "anatomy": anatomy,
                "movement": movement,
                "inventory": inventory,
                "npcgen_specification": npcgen_specification,
            }

    @staticmethod
    def _condition_labels(states):
        labels = {
            "prone": "Prone", "unconscious": "Unconscious", "helpless": "Helpless",
            "sleeping": "Sleeping", "stunned": "Stunned", "paralyzed": "Paralyzed",
            "blinded": "Blinded", "deafened": "Deafened", "grappled": "Grappled",
            "restrained": "Restrained", "exhausted": "Exhausted", "dead": "Dead",
        }
        active = []
        for name, value in sorted(states.items()):
            if type(value) is bool and value:
                label = labels.get(name.casefold(), name.replace("_", " ").strip().capitalize())
                active.append(label)
        return active

    def _observer_being_sheet_unlocked(self, candidate, evidence):
        """Same character-sheet schema, populated only from player evidence."""
        unknown = "Unknown from player-authorized evidence."
        position = evidence.get("position_meters")
        target_id = next((entity_id for entity_id, handle in self._view_handles.items()
                          if handle == evidence.get("handle")), None)
        from arena_perception import ArenaPerceptionLedger
        player = candidate.participants[0].native.being
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
            raise ArenaBrowserRequestError("player equipment observation evidence is unavailable")
        visible_inventory = []
        for item_evidence in ledger.current:
            if (item_evidence.category != "object" or item_evidence.owner_id != target_id):
                continue
            handle = self._view_handles.get(item_evidence.entity_id)
            if handle is None:
                raise ArenaBrowserRequestError("visible equipment Object has no player-authorized handle")
            visible_inventory.append({
                "handle": handle,
                "name": self._display_names.get(item_evidence.entity_id, item_evidence.name),
                "type": self._visible_equipment_type(candidate, player,
                    candidate.universe.get_object_by_id(item_evidence.entity_id),
                    item_evidence.type_key),
                "status": ("carried; equipment state not represented"
                           if item_evidence.equipment_status == "carried"
                           else item_evidence.equipment_status),
            })
        hands = []
        for hand in ("left hand", "right hand"):
            item = next((row for row in visible_inventory
                         if row["status"] == f"held in {hand}"), None)
            hands.append({"name": hand, "functional": None,
                "occupancy": "occupied" if item else "unknown",
                "object": None if item is None else {
                    "name": item["name"], "type": item["type"]}})
        return {
            "identity": {"display_name": evidence["name"],
                "native_type": evidence["type"], "race": None,
                "age": None, "age_category": None, "age_status": unknown,
                "class_levels": None, "class_levels_status": unknown,
                "stature_inches": None, "body_weight_pounds": None},
            "experience": {"total": None, "initial_total": None,
                "class_allocation": None, "class_allocation_status": unknown},
            "abilities": [{"name": name, "score": None} for name in (
                "Strength", "Constitution", "Dexterity", "Fitness",
                "Intelligence", "Wisdom", "Charisma")],
            "skills": [{"kind": kind, "skills": [], "status": "unknown"} for kind in (
                "initial_ordinary", "initial_weapon", "effective_category_weapon", "earned_practice")],
            "condition": {"hit_points_current": None, "hit_points_maximum": None,
                "hit_points_maximum_status": unknown, "legacy_fatigue_level": None,
                "physical_fatigue_reserves": None, "posture": None,
                "observed_injury": evidence.get("injury_category"),
                "observed_state": evidence.get("observed_state"),
                "conditions": None, "status": unknown},
            "anatomy": {"status": "available", "hands": hands},
            "movement": {"position_meters": position, "cell": evidence.get("cell"),
                "previous_cell": evidence.get("previous_cell"),
                "hex_facing": evidence.get("hex_facing"),
                "posture": evidence.get("posture"), "selected_plan": None,
                "observed_motion_interval": evidence.get("observed_motion_interval"),
                "observation_status": ("current" if evidence.get("currently_observable")
                                       else "last known"),
                "observation_time_seconds": evidence.get("evidence_time_seconds"),
                "speed": None, "speed_status": unknown},
            "inventory": {"status": "available", "items": visible_inventory,
                "carried_weight_pounds": None,
                "encumbrance_status": "Weight and unobserved custody details are unavailable from player evidence."},
        }

    @staticmethod
    def _native_hand_projection(being, inventory):
        """Project represented native hand locations without exposing IDs."""
        body_parts = being.current.body_parts
        if type(body_parts) is not dict or any(
                type(key) is not str or not key
                or value is not None and type(value) is not str
                for key, value in body_parts.items()):
            return {"status": "unavailable", "hands": []}
        represented = [name for name in ("left hand", "right hand") if name in body_parts]
        if not represented:
            return {"status": "unrepresented", "hands": []}
        from hand_resources import unavailable_hands
        states = getattr(getattr(being.current, 'states', None), 'states', {})
        disabled = unavailable_hands(states)
        if inventory.get("status") != "available":
            if any(body_parts[name] is not None for name in represented):
                return {"status": "unavailable", "hands": []}
            return {"status": "available", "hands": [
                {"name": name, "occupancy": "empty", "functional": name not in disabled}
                for name in represented]}

        hands = []
        for name in represented:
            object_id = body_parts[name]
            hand_view = {"name": name, "functional": name not in disabled}
            if object_id is None:
                hand_view["occupancy"] = "empty"
                hands.append(hand_view)
                continue
            item = next((row for row in inventory["items"]
                         if row.get("body_part") == name), None)
            if item is None:
                return {"status": "unavailable", "hands": []}
            object_view = {"handle": item["handle"], "name": item["name"],
                           "type": item["type"]}
            if item.get("status") is not None:
                object_view["status"] = item["status"]
            if item.get("readiness") is not None:
                object_view["readiness"] = item["readiness"]
            hand_view.update({"occupancy": "occupied", "object": object_view})
            hands.append(hand_view)
        return {"status": "available", "hands": hands}

    def _native_inventory_projection(self, candidate, being):
        """Resolve every native ownership/equipment reference or expose failure."""
        from armor import ArmorInstance
        from being import BeingInstance
        from object import ObjectInstance
        from weapon import WeaponInstance, native_forearm_buckler_attachment

        registry = candidate.universe.get_object_registry().object_instances
        from physical_contact import shared_object_holders
        inventory = {"status": "available", "items": [], "carried_weight_pounds": 0.0,
                     "encumbrance_status": "No standalone native encumbrance category is stored."}
        try:
            if type(registry) is not dict:
                raise ValueError("native Object registry is unavailable")
            if (type(being.possessions) is not list or type(being.weapons) is not list
                    or type(being.current.body_parts) is not dict):
                raise ValueError("native custody references are malformed")
            if any(type(key) is not str or not key for key in being.current.body_parts):
                raise ValueError("native body-part references are malformed")
            possession_ids = list(being.possessions)
            weapon_ids = list(being.weapons)
            body_refs = [(slot, object_id) for slot, object_id in being.current.body_parts.items()
                         if object_id is not None]
            armor_id = being.current.armor_id
            references = possession_ids + weapon_ids + [object_id for _, object_id in body_refs]
            if armor_id is not None:
                references.append(armor_id)
            if any(type(key) is not str or not key for key in references):
                raise ValueError("native custody references are malformed")
            if len(possession_ids) != len(set(possession_ids)) or len(weapon_ids) != len(set(weapon_ids)):
                raise ValueError("native inventory contains duplicate custody references")

            body_slots = {}
            for slot, object_id in body_refs:
                if object_id in body_slots:
                    raise ValueError("one native Object is assigned to multiple body parts")
                body_slots[object_id] = slot
            reference_ids = list(dict.fromkeys(references))
            jointly_held = {object_id for object_id in reference_ids
                if any(holder_id == being.id for holder_id, _hand
                       in shared_object_holders(candidate.encounter, object_id))}
            root_order = []
            for object_id in reference_ids:
                item = registry.get(object_id)
                if item is not None and getattr(item, "parent_container_id", None) in (None, being.id):
                    root_order.append(object_id)
                elif object_id in jointly_held:
                    root_order.append(object_id)
                elif object_id in weapon_ids or object_id in body_slots or object_id == armor_id:
                    raise ValueError("equipped Object has conflicting container custody")
            root_order.extend(sorted(key for key, item in registry.items()
                                     if getattr(item, "parent_container_id", None) == being.id
                                     and key not in root_order))

            shield_types = set(candidate.universe.library.weapon_dictionary
                               .get_objects_in_category("Shields"))
            rows = []
            visited = set()
            active = set()
            total_weight = 0.0

            def visit(object_id, expected_parent_id=None, parent_name=None):
                nonlocal total_weight
                if object_id in active:
                    raise ValueError("native inventory contains a custody cycle")
                if object_id in visited:
                    return
                item = registry.get(object_id)
                if (not isinstance(item, ObjectInstance) or isinstance(item, BeingInstance)
                        or item.id != object_id):
                    raise ValueError("native inventory references a missing or unsupported Object")
                parent_id = item.parent_container_id
                if expected_parent_id is None:
                    if object_id not in root_order:
                        raise ValueError("native inventory reference has no directly owned root")
                    if parent_id not in (None, being.id) and object_id not in jointly_held:
                        raise ValueError("native inventory Object has conflicting custody")
                    if item.get_position() is not None:
                        raise ValueError("native inventory Object is still spatially placed")
                elif parent_id != expected_parent_id or item.get_position() is not None:
                    raise ValueError("nested native Object has conflicting custody or spatial state")
                current = item.current
                type_key, native_name, weight = current.obj_type, item.name, current.weight
                if (type(type_key) is not str or not type_key.strip()
                        or native_name is not None and type(native_name) is not str
                        or type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0):
                    raise ValueError("native inventory Object has an invalid name, type, or pound weight")
                if type(item) is ArmorInstance:
                    kind = "armor"
                elif type(item) is WeaponInstance:
                    kind = "shield" if type_key in shield_types else "weapon"
                elif type(item) is ObjectInstance:
                    kind = "object"
                else:
                    raise ValueError("native inventory Object subtype is unsupported")
                attachment = (native_forearm_buckler_attachment(item)
                              if type(item) is WeaponInstance and kind == "shield" else None)
                if object_id == armor_id:
                    if type(item) is not ArmorInstance:
                        raise ValueError("native armor slot does not reference an Armor Object")
                    status = "equipped armor"
                elif object_id in body_slots:
                    status = (f"held shield at {body_slots[object_id]} (native shield reference)"
                              if kind == "shield" else f"readied in {body_slots[object_id]}")
                elif (attachment is not None and attachment["owner_id"] == being.id
                      and object_id in being.possessions and parent_id == being.id):
                    status = f"attached to {attachment['arm']} forearm"
                elif parent_name is not None:
                    status = f"contained in {parent_name}"
                else:
                    status = ("carried; not readied" if kind in ("weapon", "shield")
                              else "carried")
                if kind == "object":
                    from weapon import native_repeating_crossbow_magazine, native_crossbow_load
                    if parent_name is not None:
                        parent = registry.get(parent_id)
                        if type(parent) is WeaponInstance:
                            loaded = native_crossbow_load(parent)
                            if loaded is not None and loaded["ammunition_id"] == object_id:
                                status = f"loaded in {parent.name or parent.current.obj_type}"
                    for launcher_id in weapon_ids:
                        launcher = registry.get(launcher_id)
                        if (type(launcher) is WeaponInstance
                                and launcher.current.obj_type == "Repeating crossbow"):
                            magazine = native_repeating_crossbow_magazine(launcher)
                            if (magazine is not None
                                    and object_id in magazine["ammunition_ids"]):
                                status = f"loaded in {launcher.name or 'Repeating crossbow'} magazine"
                                break
                display_name = self._display_names.get(object_id, native_name or type_key)
                handle = self._view_handles.get(object_id)
                if handle is None:
                    raise ValueError("native inventory Object has no observer-authorized handle")
                row = {"handle": handle, "name": display_name, "type": type_key,
                       "kind": kind, "weight_pounds": float(weight), "status": status}
                if type(item) is WeaponInstance:
                    from weapon import native_ready_preparation, native_crossbow_load
                    preparation = native_ready_preparation(item)
                    loaded = native_crossbow_load(item)
                    if preparation is not None and preparation.get("owner_id") == being.id:
                        if preparation.get("motion") == "nock":
                            arrow = registry.get(preparation.get("nocked_ammunition_id"))
                            row["readiness"] = ("nocked " + (arrow.name or arrow.current.obj_type)
                                if type(arrow) is ObjectInstance else "nocked ammunition identity unavailable")
                        elif preparation.get("motion") == "span" and loaded is not None:
                            bolt = registry.get(loaded["ammunition_id"])
                            row["readiness"] = ("spanned and loaded " +
                                (bolt.name or bolt.current.obj_type)
                                if type(bolt) is ObjectInstance else "spanned; loaded bolt identity unavailable")
                        else:
                            row["readiness"] = "ready for " + preparation["motion"]
                if object_id in body_slots:
                    row["body_part"] = body_slots[object_id]
                rows.append(row)
                total_weight += float(weight)
                if not math.isfinite(total_weight):
                    raise ValueError("native carried weight is not finite")
                visited.add(object_id)
                active.add(object_id)
                for child_id, child in sorted(registry.items()):
                    if getattr(child, "parent_container_id", None) == object_id:
                        visit(child_id, object_id, display_name)
                active.remove(object_id)

            for object_id in root_order:
                visit(object_id)
            if not set(reference_ids).issubset(visited):
                raise ValueError("native inventory reference is outside player custody")
            inventory["items"] = rows
            inventory["carried_weight_pounds"] = total_weight
            return inventory
        except (TypeError, ValueError, AttributeError, OverflowError):
            return {"status": "unavailable", "items": [], "carried_weight_pounds": None,
                    "encumbrance_status": "Unavailable: native custody, Object identity, type, or weight validation failed."}

    def public_view(self, *, history_cursor=None, calculation_cursor=None,
                    feedback_cursor=None):
        """Return an allowlisted player-facing projection, never Reality/source data."""
        with self._lock:
            return self._view_unlocked(history_cursor=history_cursor,
                calculation_cursor=calculation_cursor,
                feedback_cursor=feedback_cursor)

    @staticmethod
    @lru_cache(maxsize=1)
    def _profile_validation_library():
        from library import Library
        return Library(config_dir=str(Path(__file__).resolve().parent / "config"))

    def ground_profile_catalog(self):
        from arena_loadout_profiles import preview
        library = self._profile_validation_library()
        with self._lock:
            rows = [{"profile_id": "none", "title": "No ground Objects",
                     "count_per_encounter": 0, "type_counts": {}}]
            for profile in self._bundled_ground_profiles.values():
                summary = preview(profile, library)
                rows.append({**summary, "profile_id": profile["profile_id"]})
            for profile_id, profile in self._uploaded_ground_profiles.items():
                summary = preview(profile, library)
                rows.append({**summary, "profile_id": profile_id})
            if (self._ground_loadout_profile is not None
                    and self._selected_ground_profile_id not in {row["profile_id"] for row in rows}):
                summary = preview(self._ground_loadout_profile, library)
                rows.append({**summary, "profile_id": self._selected_ground_profile_id,
                             "title": "Server supplied: " + summary["title"]})
            return {"profiles": rows, "selected_profile_id": self._selected_ground_profile_id}

    def select_ground_profile(self, payload):
        if type(payload) is not dict or set(payload) != {"profile_id"}:
            raise ArenaBrowserRequestError("profile selection requires exactly profile_id")
        profile_id = payload["profile_id"]
        if type(profile_id) is not str:
            raise ArenaBrowserRequestError("profile_id must be text")
        with self._lock:
            if self._active is not None:
                raise ArenaBrowserRequestError("start a New Encounter before changing its ground profile")
            if profile_id == "none":
                self._selected_ground_profile_id = None
                self._ground_loadout_profile = None
                self._ground_item_descriptions = None
            else:
                profile = (self._bundled_ground_profiles.get(profile_id)
                           or self._uploaded_ground_profiles.get(profile_id))
                if (profile is None and type(self._ground_loadout_profile) is dict
                        and profile_id == self._ground_loadout_profile.get("profile_id")):
                    profile = self._ground_loadout_profile
                if profile is None:
                    raise ArenaBrowserRequestError("selected ground profile is unavailable")
                from arena_loadout_profiles import validate_profile
                try:
                    self._ground_loadout_profile = validate_profile(
                        profile, self._profile_validation_library())
                except ValueError as exc:
                    raise ArenaBrowserRequestError(f"ground profile was refused: {exc}") from exc
                self._ground_item_descriptions = None
                self._selected_ground_profile_id = profile_id
            return self.ground_profile_catalog()

    def upload_ground_profile(self, raw):
        from arena_loadout_profiles import parse_upload, preview
        try:
            profile = parse_upload(raw, self._profile_validation_library())
            digest = hashlib.sha256(raw).hexdigest()[:16]
            profile_id = "uploaded:" + digest
            with self._lock:
                if self._active is not None:
                    raise ArenaBrowserRequestError("start a New Encounter before uploading a profile")
                self._uploaded_ground_profiles[profile_id] = profile
                self._selected_ground_profile_id = profile_id
                self._ground_loadout_profile = profile
                self._ground_item_descriptions = None
                return {"selected_profile_id": profile_id,
                        "preview": {**preview(profile, self._profile_validation_library()),
                                    "profile_id": profile_id},
                        **self.ground_profile_catalog()}
        except ValueError as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc

    def generate(self, payload):
        expected = {"starting_experience", "width_cells", "height_cells"}
        allowed_keys = expected | {"ground_equipment", "equipment_mode", "opponent_strategy",
                                  "encounter_mode", "strategy_a", "strategy_b",
                                  "root_seed", "size_categories", "authored_scenario"}
        if (type(payload) is not dict or not expected <= set(payload)
                or set(payload) - allowed_keys):
            raise ArenaBrowserRequestError("Generate requires XP, dimensions, and supported Arena options")
        opponent_strategy = payload.get("opponent_strategy", "none")
        if opponent_strategy not in ("none", "attack_only", "defense_only"):
            raise ArenaBrowserRequestError("opponent_strategy must be none, attack_only, or defense_only")
        encounter_mode = payload.get("encounter_mode", "player_vs_arena")
        if encounter_mode not in ("player_vs_arena", "arena_vs_arena"):
            raise ArenaBrowserRequestError("encounter_mode must be player_vs_arena or arena_vs_arena")
        strategies = ["none", opponent_strategy]
        if encounter_mode == "arena_vs_arena":
            strategies = [payload.get("strategy_a"), payload.get("strategy_b")]
            if any(value not in ("attack_only", "defense_only") for value in strategies):
                raise ArenaBrowserRequestError("Arena vs Arena requires two supported independent strategies")
            # The legacy one-sided selector has no assignment in spectator mode.
            opponent_strategy = "none"
        starting_experience = _parse_decimal(payload, "starting_experience", 0)
        width_cells = _parse_decimal(payload, "width_cells", 5)
        height_cells = _parse_decimal(payload, "height_cells", 5)
        size_categories = payload.get("size_categories", {"player": None, "opponent": None})
        categories = ("diminutive","tiny","small","medium","large","huge","gargantuan","colossal")
        if (type(size_categories) is not dict or set(size_categories) != {"player","opponent"}
                or any(value is not None and value not in categories for value in size_categories.values())):
            raise ArenaBrowserRequestError("size_categories must explicitly name supported categories or null for both participants")
        requested_seed = payload.get("root_seed")
        if requested_seed is not None and (type(requested_seed) is not str or _DECIMAL.fullmatch(requested_seed) is None):
            raise ArenaBrowserRequestError("root_seed must be a nonnegative decimal integer string")
        equipment_choice = payload.get("ground_equipment")
        if equipment_choice not in (None, "starter", "none"):
            raise ArenaBrowserRequestError("ground_equipment must be starter or none")
        loadout_profile = self._ground_loadout_profile
        item_descriptions = self._ground_item_descriptions
        if equipment_choice == "starter":
            if loadout_profile is None:
                raise ArenaBrowserRequestError("the checked-in starter equipment profile is unavailable")
            item_descriptions = None
        elif equipment_choice == "none":
            loadout_profile = None
            item_descriptions = None
        equipment_mode = payload.get("equipment_mode", self._default_equipment_mode)
        if equipment_mode not in ("equipped", "unequipped"):
            raise ArenaBrowserRequestError("equipment_mode must be equipped or unequipped")
        scenario_id = payload.get("authored_scenario", self._authored_draw_scenario.get("scenario_id")
                                  if self._authored_draw_scenario is not None else None)
        if scenario_id not in (None, "ordinary-dagger-draw", "arena-spot-demo",
                "physical-archery-shortbow", "physical-archery-light-crossbow",
                "physical-archery-repeating-crossbow",
                "physical-projectile-deflect-demo",
                "physical-pull-object-demo",
                "physical-rope-tug-demo",
                "physical-siege-light-catapult",
                "physical-siege-heavy-catapult", "physical-siege-trebuchet",
                "physical-siege-heavy-catapult-bull-rush"):
            raise ArenaBrowserRequestError("authored_scenario is not an available opt-in scenario")
        if scenario_id == "ordinary-dagger-draw" and self._authored_draw_scenario is None:
            raise ArenaBrowserRequestError("the selected authored scenario is unavailable in this Arena server")
        if scenario_id == "ordinary-dagger-draw" and equipment_mode != "unequipped":
            raise ArenaBrowserRequestError("the authored Dagger Draw scenario requires unequipped protagonists")
        if scenario_id == "ordinary-dagger-draw" and opponent_strategy != "none":
            raise ArenaBrowserRequestError("the authored Dagger Draw scenario requires no autonomous opponent strategy")
        if scenario_id == "ordinary-dagger-draw" and encounter_mode != "player_vs_arena":
            raise ArenaBrowserRequestError("the authored Dagger Draw scenario is available in Player vs Arena mode")
        if scenario_id in ("physical-archery-shortbow", "physical-archery-light-crossbow",
                "physical-archery-repeating-crossbow"):
            if (equipment_mode != "unequipped" or opponent_strategy != "none"
                    or encounter_mode != "player_vs_arena"):
                raise ArenaBrowserRequestError(
                    "authored archery loadouts require an unequipped player in Player vs Arena with no autonomous opponent")
        if scenario_id == "physical-projectile-deflect-demo" and (
                equipment_mode != "unequipped" or opponent_strategy != "none"
                or encounter_mode != "player_vs_arena"):
            raise ArenaBrowserRequestError(
                "Deflect practice requires an unequipped player in Player vs Arena with no autonomous opponent")
        if scenario_id == "physical-pull-object-demo" and (
                equipment_mode != "unequipped" or opponent_strategy != "none"
                or encounter_mode != "player_vs_arena"):
            raise ArenaBrowserRequestError(
                "Object Pull practice requires unequipped Beings in Player vs Arena with no autonomous opponent strategy")
        if scenario_id == "physical-rope-tug-demo" and (
                equipment_mode != "unequipped" or opponent_strategy != "none"
                or encounter_mode != "player_vs_arena"):
            raise ArenaBrowserRequestError(
                "Rope tug practice requires unequipped Beings in Player vs Arena with no autonomous opponent strategy")
        if (scenario_id is not None and scenario_id.startswith('physical-siege-')
                and (equipment_mode != 'unequipped' or opponent_strategy != 'none'
                    or encounter_mode != 'player_vs_arena')):
            raise ArenaBrowserRequestError(
                "Siege practice requires unequipped Beings in Player vs Arena with no autonomous opponent")
        if scenario_id == "arena-spot-demo" and (opponent_strategy != "none"
                or encounter_mode != "player_vs_arena"):
            raise ArenaBrowserRequestError(
                "The authored Spot exercise requires Player vs Arena mode with no autonomous opponent strategy")
        if "attack_only" in strategies and equipment_mode != "equipped":
            raise ArenaBrowserRequestError(
                "Attack only requires the Arena's native equipped Being kit; choose equipped protagonists.")

        # Serialize generation with all session edits/reads. The prior candidate
        # stays active until a complete new candidate and native RNG owner exist.
        with self._lock:
            root_seed = self._root_seed_factory() if requested_seed is None else int(requested_seed, 10)
            if type(root_seed) is not int or root_seed < 0:
                raise ArenaBrowserRequestError("host root seed source must return a nonnegative integer")
            try:
                candidate = initialize_two_being_arena(
                    starting_experience, width_cells, height_cells, root_seed,
                    ground_item_descriptions=item_descriptions,
                    ground_loadout_profile=loadout_profile,
                    equipment_mode=equipment_mode)
                candidate.participants[0].native.being.size_category=size_categories["player"]
                candidate.participants[1].native.being.size_category=size_categories["opponent"]
                for participant in candidate.participants:
                    being = participant.native.being
                    if type(being.current.tags) is dict:
                        being.current.tags.setdefault("universe.native_dominant_hand", "right hand")
                self._validate_initial_equipment_provenance(candidate)
                if scenario_id is not None:
                    if scenario_id == "ordinary-dagger-draw":
                        from arena_authored_draw_scenario import author_scenario
                        author_scenario(candidate, self._authored_draw_scenario)
                    elif scenario_id in ("physical-archery-shortbow",
                                         "physical-archery-light-crossbow",
                                         "physical-archery-repeating-crossbow"):
                        from arena_authored_archery_scenario import author_scenario
                        scenario = author_scenario(candidate, scenario_id)
                        additions = tuple(scenario.get("ground_objects", ()))
                        if additions:
                            candidate = replace(candidate,
                                ground_objects=tuple(candidate.ground_objects) + additions,
                                ground_item_bindings=tuple(candidate.ground_item_bindings) +
                                    tuple((row.source_item_id, row.native_object_id)
                                          for row in additions))
                    elif scenario_id == "physical-projectile-deflect-demo":
                        from arena_authored_deflect_scenario import author_scenario
                        author_scenario(candidate)
                    elif scenario_id == "physical-pull-object-demo":
                        from arena_authored_pull_scenario import author_scenario
                        candidate = author_scenario(candidate)
                        from arena_perception import initialize_arena_perception
                        initialize_arena_perception(candidate.encounter)
                    elif scenario_id == "physical-rope-tug-demo":
                        from arena_authored_rope_tug_scenario import author_scenario
                        candidate = author_scenario(candidate)
                        from arena_perception import initialize_arena_perception
                        initialize_arena_perception(candidate.encounter)
                    elif scenario_id.startswith('physical-siege-'):
                        from arena_authored_siege_scenario import author_scenario
                        candidate = author_scenario(candidate, scenario_id)
                        from arena_perception import initialize_arena_perception
                        initialize_arena_perception(candidate.encounter)
                    else:
                        from arena_authored_spot_scenario import author_scenario
                        author_scenario(candidate)
                        # Apply authored optics before this candidate is
                        # published to the browser or its player projection.
                        from arena_perception import initialize_arena_perception
                        initialize_arena_perception(candidate.encounter)
                encounter = candidate.encounter
                encounter.set_name("Encounter")
                candidate.participants[0].native.being.set_name(
                    candidate.participants[0].native.being.name or "Player")
                from arena_perception import refresh_candidate_names
                refresh_candidate_names(encounter)
                rng_cursor = RNGCursor(random.Random(candidate.root_seed).getstate())
                encounter.activate_arena_from_pristine_state(
                    candidate.participants[0].native.being.id,
                    rng_owner=rng_cursor, activation_kind='generated_session_state')
            except ArenaInitializationRefusal as exc:
                refusal = exc.details.get("refusal", {})
                message = refusal.get("message", exc.message) if type(refusal) is dict else exc.message
                raise ArenaBrowserRequestError(message) from exc
            except (TypeError, ValueError, RuntimeError) as exc:
                raise ArenaBrowserRequestError(f"Arena candidate could not be activated: {exc}") from exc
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "Arena generation failed; the previous active session was preserved.") from exc

            self._active = candidate
            self._diagnostic_revision += 1
            self._previous_self_positions = {}
            from arena_audio_configuration import default_configuration
            self._audio_configuration = default_configuration()
            self._attack_dc_events = []
            self._cheat_mode = False
            self._diagnostic_cache = None
            self._authored_scenario_id = scenario_id
            self._encounter_name = encounter.name
            self._player_name = candidate.participants[0].native.being.name
            self._rng_cursor = rng_cursor
            self._player_action_id = None
            self._player_action_outcome = None
            self._pickup_action_id = None
            self._pickup_action_outcome = None
            self._ready_weapon_action_id = None
            self._ready_weapon_action_outcome = None
            self._ready_weapon_end_time = None
            self._opponent_strategy = opponent_strategy
            self._encounter_mode = encounter_mode
            self._arena_strategies = strategies
            self._opponent_attack_refusal = "strategy_disabled" if opponent_strategy == "none" else "not_yet_activated"
            self._movement_plan = None
            self._movement_sequence = 0
            self._movement_outcome = None
            self._view_handles = {}
            self._selected_entity_handle = None
            self._action_target_entity_id = None
            self._last_action_program_payload = None
            self._last_action_program_action_ids = ()
            self._last_action_program_choice_id = None
            self._repeat_action_path = None
            self._repeat_action_payload = None
            self._repeat_action_terminal_status = None
            self._display_names = {}
            self._repeat_action_ambiguous = False
            self._display_name_history = {}
            opponent = candidate.participants[1].native.being
            if opponent.name == self._player_name:
                # NPC Generator can give both independently generated Beings
                # the same display name. Preserve both native names and
                # identities while making map and popup selection unambiguous.
                self._display_names[opponent.id] = f"{opponent.name} (Arena)"
                self._display_name_history[opponent.id] = [(0.0,
                    self._display_names[opponent.id])]
            return self._view_unlocked()

    def new_encounter(self, payload):
        if type(payload) is not dict or payload:
            raise ArenaBrowserRequestError("New Encounter accepts an empty request")
        with self._lock:
            self._active = None
            self._previous_self_positions = {}
            self._authored_scenario_id = None
            self._encounter_name = self._player_name = None
            self._rng_cursor = None
            self._opponent_strategy = "none"
            self._encounter_mode = "player_vs_arena"
            self._arena_strategies = ["none", "none"]
            self._opponent_attack_refusal = "strategy_disabled"
            self._player_action_id = self._player_action_outcome = None
            self._last_action_program_payload = None
            self._last_action_program_action_ids = ()
            self._last_action_program_choice_id = None
            self._repeat_action_path = None
            self._repeat_action_payload = None
            self._pickup_action_id = self._pickup_action_outcome = None
            self._repeat_action_ambiguous = False
            self._ready_weapon_action_id = self._ready_weapon_action_outcome = None
            self._ready_weapon_end_time = None
            self._movement_plan = None
            self._movement_sequence = 0
            self._movement_outcome = None
            self._display_names = {}
            self._display_name_history = {}
            self._view_handles = {}
            self._selected_entity_handle = None
            self._action_target_entity_id = None
            return self._view_unlocked()

    def _melee_approach_plan(self, candidate, player, action, replacing_ids=()):
        """Build, without publishing, the one unambiguous Being approach plan."""
        tracked_attack=(isinstance(action,MeleeStrike) and action.event_type in ("swing","thrust"))
        tracked_coup=(action.event_type=="coup de grace")
        if (not (tracked_attack or tracked_coup)
                or action.target_id not in candidate.encounter.being_list):
            return None
        if (self._movement_plan is not None
                and self._movement_plan.associated_action_id not in set(replacing_ids)):
            if self._movement_plan.associated_action_id is None:
                # An independently chosen destination owns the single physical
                # trajectory. The attack remains scheduled and resolves at its
                # ordinary boundary, including an out-of-reach result.
                return None
            raise ArenaBrowserRequestError(
                "The existing attack-associated approach belongs to another unfinished Action.")
        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
        evidence = None if ledger is None else next(
            (row for row in ledger.current if row.entity_id == action.target_id
             and row.currently_observable and row.position is not None), None)
        if evidence is None:
            raise ArenaBrowserRequestError(
                "Melee approach requires a currently perceived target position; no movement was committed.")
        position = evidence.position
        address = candidate.arena_map.layout.cell_at_position(position)
        if address is None:
            raise ArenaBrowserRequestError("Perceived melee target lies outside the modeled Arena map.")
        sequence = self._movement_sequence + 1
        rate = self._last_movement_rate
        return _MovementPlan(f"arena-melee-approach-{sequence}", position, address,
            rate, "turn", target_id=action.target_id, associated_action_id=action.id,
            accepted_at=candidate.encounter.time)

    def choose_follow(self, payload):
        """Follow an observer-perceived Being/Object by stable native identity."""
        if (type(payload) is not dict or set(payload) != {"handle", "rate", "facing_policy"}
                or type(payload["handle"]) is not str):
            raise ArenaBrowserRequestError("Follow requires a perceived target handle, rate, and facing policy.")
        rate, facing_policy = payload["rate"], payload["facing_policy"]
        if rate not in _RATES or facing_policy not in ("turn", "maintain"):
            raise ArenaBrowserRequestError("Follow rate or facing policy is unsupported.")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before following a target.")
            candidate = self._active
            player = candidate.participants[0].native.being
            entity_id = next((identity for identity, handle in self._view_handles.items()
                              if handle == payload["handle"]), None)
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            evidence = None if ledger is None else next(
                (row for row in ledger.current if row.entity_id == entity_id
                 and row.currently_observable and row.position is not None), None)
            if evidence is None or evidence.category not in ("being", "object", "weapon", "armor"):
                raise ArenaBrowserRequestError("Follow requires a currently perceived Being or Object.")
            if entity_id == player.id:
                raise ArenaBrowserRequestError("A Being cannot follow itself.")
            if self._movement_plan is not None and self._movement_plan.associated_action_id is not None:
                raise ArenaBrowserRequestError("Stop or replace the current attack-associated approach first.")
            address = candidate.arena_map.layout.cell_at_position(evidence.position)
            if address is None:
                raise ArenaBrowserRequestError("Perceived target lies outside the modeled Arena map.")
            decision_id = f"arena-follow-{self._movement_sequence + 1}"
            if not candidate.encounter.initiated:
                try:
                    candidate.encounter.activate_arena_for_player_movement(
                        player.id, decision_id, rng_owner=self._rng_cursor)
                except Exception as exc:
                    raise ArenaBrowserRequestError("Native Encounter activation failed; state is unchanged.") from exc
            self._movement_sequence += 1
            self._last_movement_rate = rate
            self._movement_plan = _MovementPlan(decision_id, evidence.position, address,
                rate, facing_policy, target_id=entity_id,
                accepted_at=candidate.encounter.time)
            self._movement_outcome = "tracking"
            return self._view_unlocked()

    def _supersede_explicit_move_unlocked(self):
        """Retire only a player-selected Move after native Action acceptance."""
        if (self._movement_plan is not None
                and self._movement_plan.associated_action_id is None):
            self._movement_plan = None
            self._movement_outcome = "superseded"

    def choose_destination(self, payload):
        if type(payload) is not dict or set(payload) != {"column", "row", "rate", "facing_policy"}:
            raise ArenaBrowserRequestError(
                "destination requires exactly column, row, rate, and facing_policy")
        column, row = payload["column"], payload["row"]
        if type(column) is not int or type(row) is not int:
            raise ArenaBrowserRequestError("destination cell coordinates must be native integers")
        rate, facing_policy = payload["rate"], payload["facing_policy"]
        if type(rate) is not str or rate not in _RATES:
            raise ArenaBrowserRequestError("rate must be Walk, Hustle, Jog, Run, or Sprint")
        if type(facing_policy) is not str or facing_policy not in ("turn", "maintain"):
            raise ArenaBrowserRequestError("facing_policy must be turn or maintain")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing a destination")
            candidate = self._active
            if (self._movement_plan is not None
                    and self._movement_plan.associated_action_id is not None):
                raise ArenaBrowserRequestError(
                    "Movement belongs to an unfinished Action and cannot be replaced by Move.")
            layout = candidate.arena_map.layout
            address = HexAddress(column, row)
            if not layout.contains(address):
                raise ArenaBrowserRequestError("destination cell is outside the generated hex footprint")
            player = candidate.participants[0].native.being
            if not self._view_unlocked()["movement_available"]:
                raise ArenaBrowserRequestError(_MOVEMENT_DISABLED)
            current = player.get_position()
            destination = layout.center_position(address, z=current.z)
            if destination == current:
                self._last_movement_rate = rate
                self._movement_plan = None
                self._movement_outcome = "already_at_destination"
                return self._view_unlocked()
            decision_id = f"arena-movement-{self._movement_sequence + 1}"
            if not candidate.encounter.initiated:
                try:
                    candidate.encounter.activate_arena_for_player_movement(
                        player.id, decision_id, rng_owner=self._rng_cursor)
                except Exception as exc:
                    raise ArenaBrowserRequestError(
                        "native movement Choice was not accepted; Arena state is unchanged") from exc
            self._movement_sequence += 1
            self._last_movement_rate = rate
            self._movement_plan = _MovementPlan(decision_id, destination, address,
                                                rate, facing_policy,
                                                accepted_at=candidate.encounter.time)
            self._movement_outcome = "destination_selected"
            return self._view_unlocked()

    def stop_movement(self, payload):
        if type(payload) is not dict or payload:
            raise ArenaBrowserRequestError("Stop accepts an empty request")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before stopping movement")
            self._movement_plan = None
            self._movement_outcome = "stopped"
            return self._view_unlocked()

    def choose_run(self, *, preview=False):
        """Schedule the player's ordinary native target-free Run Action."""
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Run")
            candidate = self._active
            if not candidate.encounter.initiated:
                raise ArenaBrowserRequestError("Load or activate the Encounter before choosing Run")
            player = candidate.participants[0].native.being
            action = RunAction(candidate.universe, player.id, candidate.encounter.time,
                               duration=1, minimum_distance=0.1, experience=0)
            if preview:
                return self._preview_single_action(action)
            try:
                candidate.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError("native Run Action was not accepted; the Arena remains unchanged") from exc
            self._supersede_explicit_move_unlocked()
            self._player_action_id = action.id
            return self._view_unlocked()

    def inspect_entity(self, payload):
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("inspection requires one visible entity handle")
        handle = payload["handle"]
        with self._lock:
            if self._active is None or type(handle) is not str:
                raise ArenaBrowserRequestError("visible entity handle is unavailable")
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            ledger = object.__getattribute__(self._active.participants[0].native.being,
                                             "__dict__").get("_arena_perception_ledger")
            player = self._active.participants[0].native.being
            own_object = (entity_id is not None
                and entity_id in player.possessions
                and (entity_id in tuple(player.current.body_parts.values())
                     or player.current.armor_id == entity_id))
            if (type(ledger) is not ArenaPerceptionLedger
                    or ledger.observer_id != player.id
                    or entity_id is None
                    or (entity_id not in {row.entity_id for row in ledger.current}
                        and not own_object)):
                raise ArenaBrowserRequestError("entity is not supported by current observer evidence")
            self._selected_entity_handle = handle
            self._action_target_entity_id = entity_id
            return self._view_unlocked()

    def select_action_target(self, payload):
        """Select a currently perceived Action target without opening its inspector."""
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Action target selection requires one handle or no target")
        handle = payload["handle"]
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before selecting an Action target")
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("current observer evidence is unavailable")
            if handle is None:
                self._action_target_entity_id = None
            elif type(handle) is str:
                entity_id = next((key for key, value in self._view_handles.items()
                                  if value == handle), None)
                if entity_id is None or entity_id not in {row.entity_id for row in ledger.current}:
                    raise ArenaBrowserRequestError("Action target is not currently perceived")
                self._action_target_entity_id = entity_id
            else:
                raise ArenaBrowserRequestError("Action target must be a visible handle or null")
            return self._view_unlocked()

    def preview_action_target(self, payload):
        """Return a target-specific Action projection without changing selection state."""
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Action target preview requires one handle or no target")
        handle = payload["handle"]
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before previewing an Action target")
            previous_target = self._action_target_entity_id
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("current observer evidence is unavailable")
            if handle is None:
                self._action_target_entity_id = None
            elif type(handle) is str:
                entity_id = next((key for key, value in self._view_handles.items()
                                  if value == handle), None)
                if entity_id is None or entity_id not in {row.entity_id for row in ledger.current}:
                    raise ArenaBrowserRequestError("Action target is not currently perceived")
                self._action_target_entity_id = entity_id
            else:
                raise ArenaBrowserRequestError("Action target must be a visible handle or null")
            try:
                return self._view_unlocked()
            finally:
                self._action_target_entity_id = previous_target

    def _apply_observer_designation_unlocked(self, player, entity_id, name, ledger):
        """Apply a validated observer-only display-name timeline change."""
        if entity_id != player.id or ledger.observer_id != player.id:
            raise ArenaBrowserRequestError(
                "Player designation updates require the player's own observer evidence.")
        evidence = next((row for row in ledger.current
            if row.entity_id == entity_id), None)
        book = self._active.encounter._choice_book
        if getattr(book, '_arena_boundary_journal', None) is not None:
            timeline_present = entity_id in self._display_name_history
            timeline = self._display_name_history.get(entity_id)
            book._lan_record('designation', (
                self, self._display_names, self._display_name_history, entity_id,
                entity_id in self._display_names,
                self._display_names.get(entity_id), timeline_present, timeline,
                len(timeline) if timeline_present else 0,
                self._player_name, self._selected_entity_handle))
        if name:
            self._display_names[entity_id] = name
        else:
            self._display_names.pop(entity_id, None)
        timeline = self._display_name_history.setdefault(entity_id, [])
        effective_at = math.nextafter(float(self._active.encounter.time), math.inf)
        timeline.append((effective_at, name or None))
        self._player_name = self._display_names.get(entity_id,
            evidence.name if evidence is not None else player.name)
        self._selected_entity_handle = self._view_handles.get(entity_id)

    def rename_entity(self, payload):
        """Edit only the player's session-local display name for a perceived Entity."""
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle", "name"}:
            raise ArenaBrowserRequestError("entity rename requires exactly handle and name")
        handle = payload["handle"]
        raw_name = payload["name"]
        name = "" if type(raw_name) is str and not raw_name.strip() else self._validate_name(raw_name)
        with self._lock:
            if self._active is None or type(handle) is not str:
                raise ArenaBrowserRequestError("visible entity handle is unavailable")
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if (type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id
                    or entity_id is None):
                raise ArenaBrowserRequestError("entity is not supported by current observer evidence")
            evidence = next((row for row in ledger.current if row.entity_id == entity_id), None)
            if evidence is None:
                raise ArenaBrowserRequestError("entity is no longer perceived by this observer")
            if entity_id == player.id:
                self._apply_observer_designation_unlocked(player, entity_id, name, ledger)
            else:
                if name:
                    self._display_names[entity_id] = name
                else:
                    # A designation belongs to this observer. Clearing restores
                    # only the name already established by observer evidence.
                    self._display_names.pop(entity_id, None)
                timeline = self._display_name_history.setdefault(entity_id, [])
                effective_at = math.nextafter(float(self._active.encounter.time), math.inf)
                timeline.append((effective_at, name or None))
                self._selected_entity_handle = handle
            return self._view_unlocked()

    def rename_world_object(self, payload):
        """Rename a currently perceived non-Being Object through its native identity.

        LAN callers must additionally pass the coordinator's host authorization.
        Observer-local designations remain independent of this shared name.
        """
        from arena_perception import ArenaPerceptionLedger
        from being import BeingInstance
        from object import ObjectInstance
        if type(payload) is not dict or set(payload) != {"handle", "name"}:
            raise ArenaBrowserRequestError("Object rename requires exactly handle and name")
        name = self._validate_name(payload["name"])
        with self._lock:
            if self._active is None or type(payload["handle"]) is not str:
                raise ArenaBrowserRequestError("A currently perceived Object is required")
            identity = next((key for key, value in self._view_handles.items()
                             if value == payload["handle"]), None)
            player = self._active.participants[0].native.being
            ledger = player.__dict__.get("_arena_perception_ledger")
            evidence = (next((row for row in ledger.current if row.entity_id == identity
                         and row.currently_observable), None)
                        if type(ledger) is ArenaPerceptionLedger and ledger.observer_id == player.id
                        else None)
            obj = self._active.universe.get_object_by_id(identity) if identity else None
            if (evidence is None or evidence.category != "object"
                    or not isinstance(obj, ObjectInstance) or isinstance(obj, BeingInstance)):
                raise ArenaBrowserRequestError("Only a currently perceived non-Being Object can be renamed")
            obj.set_name(name)
            self._display_names[identity] = name
            self._display_name_history.setdefault(identity, []).append((
                math.nextafter(float(self._active.encounter.time), math.inf), name))
            self._selected_entity_handle = payload["handle"]
            return self._view_unlocked()

    def choose_pickup(self, payload, *, preview=False):
        from activities import PickUpAction
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Pick up requires one visible entity handle")
        handle = payload["handle"]
        with self._lock:
            if self._active is None or type(handle) is not str:
                raise ArenaBrowserRequestError("visible ground Object handle is unavailable")
            if self._pickup_action_id is not None and self._pickup_action_outcome is None:
                raise ArenaBrowserRequestError("A native Pick up Action is already resolving.")
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if (type(ledger) is not ArenaPerceptionLedger
                    or ledger.observer_id != player.id):
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            obj = self._pickup_target_unlocked(self._active, player, entity_id, evidence)
            action = PickUpAction(self._active.encounter, player.id, entity_id,
                self._active.encounter.time, map_width_cells=self._active.arena_map.width_cells,
                map_height_cells=self._active.arena_map.height_cells)
            if preview:
                return self._preview_single_action(action)
            try:
                self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError("native Pick up Choice was not accepted; Arena state is unchanged") from exc
            self._supersede_explicit_move_unlocked()
            self._pickup_action_id = action.id
            self._pickup_action_outcome = None
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def choose_drop(self, payload, *, preview=False):
        """Declare the provisional one-second native voluntary Drop Action."""
        from action import Action
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle"}:
            raise ArenaBrowserRequestError("Drop requires one visible held Object handle")
        with self._lock:
            if self._active is None or type(payload["handle"]) is not str:
                raise ArenaBrowserRequestError("visible Object handle is unavailable")
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == payload["handle"]), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            evidence = (None if type(ledger) is not ArenaPerceptionLedger else
                next((row for row in ledger.current if row.entity_id == entity_id), None))
            obj = self._active.universe.get_object_by_id(entity_id) if entity_id else None
            own_held = (entity_id is not None and entity_id in player.possessions
                        and entity_id in tuple(player.current.body_parts.values())
                        and obj is not None and obj.parent_container_id == player.id)
            if (type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id
                    or (evidence is None and not own_held) or obj is None
                    or entity_id not in tuple(player.current.body_parts.values())
                    or entity_id not in player.possessions):
                raise ArenaBrowserRequestError("Drop requires a currently perceived Object held in your functional equipment state")
            action = Action(self._active.universe, self._active.encounter.time,
                self._active.encounter.time + 1, "drop object", player.id, entity_id, None)
            action.end_time = self._active.encounter.time + 1
            if preview:
                return self._preview_single_action(action)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError("native Drop Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = payload["handle"]
            return self._view_unlocked()

    def choose_regrip(self, payload, *, preview=False):
        """Declare the provisional one-second same-Being hand transfer."""
        from action import Action
        if type(payload) is not dict or set(payload) != {"handle", "hand"}:
            raise ArenaBrowserRequestError("Regrip requires a visible held Object and destination hand.")
        handle, destination = payload["handle"], payload["hand"]
        with self._lock:
            if self._active is None or type(handle) is not str or destination not in ("left hand", "right hand"):
                raise ArenaBrowserRequestError("Regrip Object or destination hand is unavailable.")
            object_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            player = self._active.participants[0].native.being
            obj = self._active.universe.get_object_by_id(object_id) if object_id else None
            source = next((slot for slot, identity in player.current.body_parts.items()
                           if slot in ("left hand", "right hand") and identity == object_id), None)
            from hand_resources import functional_hands
            states = getattr(getattr(player.current, "states", None), "states", {})
            if (obj is None or source is None or source == destination
                    or object_id not in player.possessions or obj.parent_container_id != player.id
                    or destination not in functional_hands(player.current.body_parts, states)
                    or player.current.body_parts.get(destination) is not None):
                raise ArenaBrowserRequestError("Regrip requires a held Object, an empty functional destination hand, and a different source hand.")
            action = Action(self._active.universe, self._active.encounter.time,
                self._active.encounter.time + 1, "regrip object", player.id, object_id, None)
            action.end_time = self._active.encounter.time + 1
            action.holder_hand = source
            action.grab_hand = destination
            if preview:
                return self._preview_single_action(action)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError("Native Regrip Choice was not accepted; Arena state is unchanged.") from exc
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def choose_ready_weapon(self, payload, *, preview=False):
        from activities import ReadyWeaponAction
        from arena_perception import ArenaPerceptionLedger
        if type(payload) is not dict or set(payload) != {"handle", "hand"}:
            raise ArenaBrowserRequestError("Ready weapon requires a visible Object handle and selected hand")
        handle, hand = payload["handle"], payload["hand"]
        with self._lock:
            if self._active is None or type(handle) is not str or type(hand) is not str:
                raise ArenaBrowserRequestError("Ready weapon target or hand is unavailable")
            if not _has_native_transactional_action_contract(ReadyWeaponAction):
                raise ArenaBrowserRequestError("The native Ready weapon Choice contract is unavailable")
            if self._ready_weapon_action_id is not None and self._ready_weapon_action_outcome is None:
                raise ArenaBrowserRequestError("A native Ready weapon Action is already resolving.")
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            obj, hands, reason = self._ready_weapon_target_unlocked(
                self._active, player, entity_id, evidence)
            if obj is None:
                raise ArenaBrowserRequestError(reason)
            if hand not in hands:
                raise ArenaBrowserRequestError("Choose one of the currently free native hands shown by the Action selector.")
            action = ReadyWeaponAction(self._active.encounter, player.id, entity_id,
                hand, self._active.encounter.time)
            if preview:
                return self._preview_single_action(action)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Ready weapon Choice was not accepted; Arena state is unchanged") from exc
            self._ready_weapon_action_id = action.id
            self._ready_weapon_action_outcome = None
            self._ready_weapon_end_time = action.end_time
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def choose_shield_equipment(self, payload, *, preview=False):
        from activities import ShieldEquipmentAction
        from arena_perception import ArenaPerceptionLedger
        from weapon import WeaponInstance
        if (type(payload) is not dict
                or set(payload) not in ({"handle", "hand", "operation"},
                                       {"handle", "hand", "operation", "facing"})
                or payload.get("operation") not in ("don", "remove", "plant", "orient")):
            raise ArenaBrowserRequestError("Shield equipment requires a visible Shield and a supported operation")
        handle, hand, operation = payload["handle"], payload["hand"], payload["operation"]
        facing = payload.get("facing")
        tower_operation = operation in ("plant", "orient")
        if tower_operation:
            if hand is not None or type(facing) is not int or not 0 <= facing < 12:
                raise ArenaBrowserRequestError("Tower shield plant/orient requires a forward facing and no hand allocation.")
        elif type(hand) is not str or hand not in ShieldEquipmentAction.HANDS or facing is not None:
            raise ArenaBrowserRequestError("Don/Remove requires a selected hand and no tower facing.")
        with self._lock:
            if self._active is None or type(handle) is not str:
                raise ArenaBrowserRequestError("Shield target is unavailable")
            if not _has_native_transactional_action_contract(ShieldEquipmentAction):
                raise ArenaBrowserRequestError("The native Shield Don/Remove Choice contract is unavailable")
            if self._ready_weapon_action_id is not None and self._ready_weapon_action_outcome is None:
                raise ArenaBrowserRequestError("A native equipment Action is already resolving.")
            entity_id = next((key for key, value in self._view_handles.items() if value == handle), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            expected_state = ("ground" if operation == "orient" else "carried")
            if evidence is None or evidence.category != "object" or evidence.present_state != expected_state:
                raise ArenaBrowserRequestError(
                    "Choose a currently perceived ground tower shield to orient or carried shield for Don/Remove/Plant.")
            obj = self._active.universe.get_object_by_id(entity_id)
            category = set(self._active.universe.library.weapon_dictionary.get_objects_in_category("Shields"))
            if type(obj) is not WeaponInstance or obj.current.obj_type not in category:
                raise ArenaBrowserRequestError("The selected carried Object is not an adopted native Shield.")
            if tower_operation:
                if "tower" not in obj.current.obj_type.casefold():
                    raise ArenaBrowserRequestError("Plant/Orient is available only for an adopted Tower shield.")
                from weapon import native_tower_shield_plant
                plant = native_tower_shield_plant(obj)
                if operation == "plant" and plant is not None:
                    raise ArenaBrowserRequestError("This Tower shield is already planted.")
                if operation == "orient" and (plant is None or plant["owner_id"] != player.id):
                    raise ArenaBrowserRequestError("Only the planter can reorient this Tower shield.")
                if player.hex_facing is None or (facing-player.hex_facing) % 12 not in (0, 1, 11):
                    raise ArenaBrowserRequestError("Choose one of the three currently forward shield facings.")
            action = ShieldEquipmentAction(self._active.encounter, player.id, entity_id,
                hand, operation, self._active.encounter.time,
                facing=facing if tower_operation else None)
            if preview:
                return self._preview_single_action(action)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Shield Don/Remove Choice was not accepted; Arena state is unchanged") from exc
            self._ready_weapon_action_id = action.id
            self._ready_weapon_action_outcome = None
            self._ready_weapon_end_time = action.end_time
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def choose_ready_preparation(self, payload, *, preview=False):
        from activities import ReadyPreparationAction
        from arena_perception import ArenaPerceptionLedger
        from strategy import Strategy
        if (type(payload) is not dict or set(payload) not in
                ({"handle", "motion"}, {"handle", "motion", "ammunition_handle"},
                 {"handle", "motion", "strategy"},
                 {"handle", "motion", "ammunition_handle", "strategy"})):
            raise ArenaBrowserRequestError("Ready requires a visible Weapon handle and selected motion")
        handle, motion = payload["handle"], payload["motion"]
        ammunition_handle = payload.get("ammunition_handle")
        strategy_data = payload.get("strategy", {})
        if (type(strategy_data) is not dict or set(strategy_data) - {"timing"}
                or any(type(value) is not int or value < 0 for value in strategy_data.values())):
            raise ArenaBrowserRequestError("Ready timing allocation must be a nonnegative integer")
        with self._lock:
            if self._active is None or type(handle) is not str or type(motion) is not str:
                raise ArenaBrowserRequestError("Ready target or attack motion is unavailable")
            if not _has_native_transactional_action_contract(ReadyPreparationAction):
                raise ArenaBrowserRequestError("The native Ready-preparation Choice contract is unavailable")
            entity_id = next((key for key, value in self._view_handles.items()
                              if value == handle), None)
            player = self._active.participants[0].native.being
            ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
                raise ArenaBrowserRequestError("player perception evidence is unavailable")
            evidence = None if entity_id is None else next(
                (row for row in ledger.current if row.entity_id == entity_id), None)
            options, reason = self._ready_preparation_options_unlocked(
                self._active, player, entity_id, evidence)
            option = next((row for row in options if row["motion"] == motion), None)
            if option is None:
                raise ArenaBrowserRequestError(reason)
            ammunition_id = None
            if motion in ('nock', 'load'):
                ammunition_id = next((key for key, value in self._view_handles.items()
                    if value == ammunition_handle), None)
                if (ammunition_id is None or not any(row['handle'] == ammunition_handle
                        for row in option.get('ammunition', ()) )):
                    raise ArenaBrowserRequestError('Nock/Load requires a currently visible compatible missile held in a functional hand.')
            action = ReadyPreparationAction(self._active.encounter, player.id,
                entity_id, motion, self._active.encounter.time,
                ammunition_id=ammunition_id,
                strategy=Strategy(timing=strategy_data.get("timing", 0)))
            if preview:
                return self._preview_single_action(action)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    "native Ready Choice was not accepted; Arena state is unchanged") from exc
            self._selected_entity_handle = handle
            return self._view_unlocked()

    def choose_delay(self, payload, *, preview=False):
        from activities import DelayAction
        if type(payload) is not dict or payload:
            raise ArenaBrowserRequestError("Delay takes no target, mode, or allocation parameters")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before choosing Delay")
            if not _has_native_transactional_action_contract(DelayAction):
                raise ArenaBrowserRequestError("The native Delay Action contract is unavailable")
            player = self._active.participants[0].native.being
            encounter = self._active.encounter
            book = encounter._choice_book
            if preview:
                return self._preview_single_action(DelayAction(encounter, player.id, encounter.time))
            try:
                deferral = (book.defer_actor_one_second(player.id)
                            if encounter.initiated else ('none', ()))
            except Exception as exc:
                raise ArenaBrowserRequestError(
                    f"The current Action cannot be deferred: {exc}") from exc
            action = DelayAction(encounter, player.id, encounter.time)
            journal = getattr(book, "_arena_boundary_journal", None)
            journal_entry = ("deferred", deferral)
            if journal is not None:
                journal.setdefault("entries", []).append(journal_entry)
            try:
                if not self._active.encounter.initiated:
                    self._active.encounter.activate_arena_for_player_action(
                        player.id, action, rng_owner=self._rng_cursor)
                else:
                    self._active.encounter.schedule_action(action)
            except Exception as exc:
                if (journal is not None and journal.get("entries")
                        and journal["entries"][-1] == journal_entry):
                    journal["entries"].pop()
                try:
                    book.restore_deferred(deferral)
                except Exception as rollback_error:
                    raise ArenaBrowserRequestError(
                        "Delay was refused and deferred Action restoration failed; native recovery is required") from rollback_error
                raise ArenaBrowserRequestError(
                    "native Delay Choice was not accepted; Arena state is unchanged") from exc
            self._supersede_explicit_move_unlocked()
            return self._view_unlocked()

    def choose_spot(self, payload, *, preview=False):
        """Accept a native target-free Spot without returning hidden target IDs."""
        if type(payload) is not dict or payload:
            raise ArenaBrowserRequestError("Spot accepts an empty request")
        return self.choose_discovery({'sense': 'spot'}, preview=preview)

    def choose_discovery(self, payload, *, preview=False):
        """Accept one native target-free discovery Action."""
        if type(payload) is not dict or set(payload) != {'sense'}:
            raise ArenaBrowserRequestError("Discovery accepts only a Search, Spot, or Listen choice")
        sense = payload['sense']
        if sense not in ('search', 'spot', 'listen'):
            raise ArenaBrowserRequestError("Unsupported discovery Action")
        from activities import SpotAction
        with self._lock:
            candidate = self._active
            if (candidate is None
                    or self._encounter_mode not in ("player_vs_arena", "player_vs_player")
                    or not candidate.encounter.initiated
                    or sense == 'spot' and self._authored_scenario_id != "arena-spot-demo"
                    or not _has_native_transactional_action_contract(SpotAction)):
                raise ArenaBrowserRequestError("Native target-free discovery is unavailable in this scenario state.")
            player = candidate.participants[0].native.being
            if any(type(member.action) is SpotAction and member.action.actor_id == player.id
                   and member.action.event_type == sense
                   and member.action.end_time > candidate.encounter.time
                   for record in candidate.encounter._choice_book._live_choices.values()
                   for member in record.members):
                raise ArenaBrowserRequestError(f"A native {sense.title()} Action is already underway.")
            try:
                from attention_intent import accept_discovery_attention
                result = accept_discovery_attention(candidate.encounter, player.id, sense,
                                                    preview=preview)
            except (TypeError, ValueError, RuntimeError) as exc:
                raise ArenaBrowserRequestError(
                    "Native discovery Choice was not accepted; hidden target details are unavailable.") from exc
            if preview and type(result) is SpotAction:
                return (result,)
            if not result.accepted or preview:
                raise ArenaBrowserRequestError(
                    "Native discovery Choice was not accepted; hidden target details are unavailable.")
            self._supersede_explicit_move_unlocked()
            return self._view_unlocked()

    def choose_pause_action(self, payload):
        if payload!={}:raise ArenaBrowserRequestError("Pause accepts an empty request")
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError("Generate an Encounter before pausing")
            candidate=self._active; player=candidate.participants[0].native.being
            book=candidate.encounter._choice_book
            action=next((candidate.universe.get_event_by_id(aid)
                for aid in candidate.encounter.pending_action_list
                if candidate.universe.get_event_by_id(aid) is not None
                and candidate.universe.get_event_by_id(aid).actor_id==player.id
                and book._states.get(aid)=='executing' and not book.is_paused(aid)),None)
            if action is None:raise ArenaBrowserRequestError("No eligible started player Action can be paused")
            try:book.pause_action(action.id)
            except Exception as exc:raise ArenaBrowserRequestError(str(exc)) from exc
            return self._view_unlocked()

    def choose_resume_action(self, payload):
        if payload!={}:raise ArenaBrowserRequestError("Resume accepts an empty request")
        with self._lock:
            if self._active is None:raise ArenaBrowserRequestError("Generate an Encounter before resuming")
            candidate=self._active; player=candidate.participants[0].native.being
            book=candidate.encounter._choice_book
            action=next((candidate.universe.get_event_by_id(aid)
                for aid in candidate.encounter.pending_action_list
                if candidate.universe.get_event_by_id(aid) is not None
                and candidate.universe.get_event_by_id(aid).actor_id==player.id
                and book.is_paused(aid)),None)
            if action is None:raise ArenaBrowserRequestError("No paused player Action is available to resume")
            try:book.resume_action(action.id)
            except Exception as exc:raise ArenaBrowserRequestError(str(exc)) from exc
            return self._view_unlocked()

    def advance_one_second(self, *, trace_request_id=None, trace_client_sequence=None,
                           history_cursor=None, calculation_cursor=None,
                           feedback_cursor=None):
        """Commit exactly the native next boundary for the accepted player decision."""
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before advancing")
            candidate = self._active
            before_participant_positions = {
                row.native.being.id: row.native.being.get_position()
                for row in candidate.participants
            }
            from throwing import ProjectileFlight
            active_owned_projectile = any(
                type(object.__getattribute__(obj, "__dict__").get("_projectile_flight"))
                    is ProjectileFlight
                and object.__getattribute__(obj, "__dict__")["_projectile_flight"].status == "in_flight"
                and (object.__getattribute__(obj, "__dict__")["_projectile_flight"].attacker_id
                        == candidate.participants[0].native.being.id
                    or (self._authored_scenario_id == "physical-projectile-deflect-demo"
                        and object.__getattribute__(obj, "__dict__")["_projectile_flight"].attacker_id
                            == candidate.participants[1].native.being.id))
                for obj in candidate.universe.object_registry.object_instances.values())
            active_physical_motion = False
            for identity in candidate.encounter.entity_ids():
                moving = candidate.encounter.get_entity(identity)
                state = None if moving is None else getattr(moving, "spatial_state", None)
                velocity = None if state is None else getattr(state, "velocity_m_s", None)
                if (type(velocity) in (tuple, list) and len(velocity) == 3
                        and all(type(value) in (int, float) and math.isfinite(value)
                                for value in velocity)
                        and math.sqrt(sum(value * value for value in velocity)) > 1e-9):
                    active_physical_motion = True
                    break
            if self._encounter_mode == "arena_vs_arena" and not candidate.encounter.initiated:
                from activities import RunAction
                actor = candidate.participants[0].native.being
                action = RunAction(candidate.universe, actor.id, candidate.encounter.time,
                                   duration=1, minimum_distance=0.1, experience=0)
                try:
                    candidate.encounter.activate_arena_for_player_action(
                        actor.id, action, rng_owner=self._rng_cursor)
                    self._player_action_id = action.id
                except Exception as exc:
                    raise ArenaBrowserRequestError(
                        "Arena controller could not activate the native Encounter; state is unchanged") from exc
            player = candidate.participants[0].native.being
            before_time = candidate.encounter.time
            before_position = player.get_position()
            before_cell = self._trace_cell(candidate, before_position)
            accepted_plan = self._movement_plan
            ready_preparation_action = self._player_base_action(candidate, player, "ready object")
            ready_preparation_pending = self._melee_action_pending(candidate, ready_preparation_action)
            delay_pending = self._melee_action_pending(candidate,
                self._player_base_action(candidate, player, "delay"))
            melee_action = self._player_melee_action(candidate, player)
            melee_pending = self._melee_action_pending(candidate, melee_action)
            touch_action = self._player_touch_action(candidate, player)
            touch_pending = self._melee_action_pending(candidate, touch_action)
            grappling_action = self._grappling_action_view(candidate, player)
            grappling_pending = (grappling_action is not None
                                  and grappling_action["status"] == "executing")
            from physical_contact import active_contact_state
            active_grips, active_controls = active_contact_state(candidate.encounter)
            contact_wait_pending = any(row[5] >= before_time + 1
                                       for row in (*active_grips, *active_controls))
            feint_action = self._player_feint_action(candidate, player)
            feint_pending = self._melee_action_pending(candidate, feint_action)
            coup_pending = self._melee_action_pending(candidate,
                self._player_base_action(candidate,player,"coup de grace"))
            object_strike_pending = self._melee_action_pending(candidate,
                self._player_base_action(candidate,player,"strike object"))
            disarm_pending = self._melee_action_pending(candidate,
                self._player_base_action(candidate,player,"disarm"))
            player_defense = self._latest_melee_defense(candidate, player)
            player_defense_view = self._defense_action_view(candidate, player)
            player_defense_pending = (self._melee_defense_pending(candidate, player_defense)
                or (player_defense_view is not None and player_defense_view["status"]
                    in ("accepted", "preparing", "committed")))
            action_program_pending = any(
                record.view.state in ("accepted", "executing")
                and any(member.action.actor_id in ({player.id} | (
                            {row.native.being.id for row in candidate.participants}
                            if self._authored_scenario_id == "physical-rope-tug-demo" else set()))
                        and type(member.action.end_time) in (int, float)
                        and member.action.end_time > before_time
                        for member in record.members)
                for record in candidate.encounter._choice_book._choices.values())
            opponent = candidate.participants[1].native.being
            opponent_melee_pending = self._opponent_melee_pending(candidate, opponent)
            controller_decisions = {
                index: self._opponent_decision(candidate, index)
                for index in self._autonomous_participant_indices()
                if candidate.encounter.initiated
            }
            if self._encounter_mode == "arena_vs_arena":
                self._resolve_shared_movement_destinations(controller_decisions)
            opponent_decision = controller_decisions.get(1, {"kind": "none", "reason": "strategy_disabled"})
            if self._encounter_mode == "arena_vs_arena":
                opponent_decision = controller_decisions.get(1, {"kind": "none", "reason": "strategy_disabled"})
            opponent_facing_pending = any(
                (pending_facing_action := candidate.universe.get_event_by_id(action_id)) is not None
                and pending_facing_action.actor_id == opponent.id
                and pending_facing_action.event_type == "change facing"
                for action_id in candidate.encounter.pending_action_list)
            opponent_facing_pending = opponent_facing_pending or any(
                record.view.state in ("accepted", "executing")
                and any(member.action.actor_id == opponent.id
                        and member.action.event_type == "change facing"
                        for member in record.members)
                for record in candidate.encounter._choice_book._choices.values())
            opponent_can_act = any(row["kind"] in ("attack", "move", "defend", "prepare", "face")
                or (self._authored_scenario_id == "physical-projectile-deflect-demo"
                    and row["reason"] == "opponent_action_already_pending")
                for row in controller_decisions.values()) or opponent_facing_pending
            self._opponent_attack_refusal = opponent_decision["reason"]
            if (self._encounter_mode != "player_vs_player"
                    and self._player_action_id is None and self._pickup_action_id is None
                    and self._ready_weapon_action_id is None and not melee_pending
                    and not ready_preparation_pending
                    and not delay_pending
                    and not touch_pending
                    and not grappling_pending
                    and not contact_wait_pending
                    and not feint_pending
                    and not coup_pending and not object_strike_pending
                    and not disarm_pending
                    and not action_program_pending
                    and not player_defense_pending
                    and not opponent_melee_pending and not opponent_can_act
                    and not active_owned_projectile
                    and not active_physical_motion
                    and self._movement_plan is None):
                self._trace_advance_state(candidate, trace_request_id, trace_client_sequence,
                                          before_time, before_position, before_cell, None,
                                          "refused", reason="no_movement_plan")
                raise ArenaBrowserRequestError("choose a destination or an explicit Run Choice before advancing")
            if (self._encounter_mode != "player_vs_player"
                    and self._movement_plan is None and self._player_action_id is not None
                    and self._player_action_outcome is not None
                    and not (self._ready_weapon_action_id is not None
                             and self._ready_weapon_action_outcome is None)
                    and not ready_preparation_pending
                    and not delay_pending
                    and not melee_pending and not player_defense_pending
                    and not touch_pending
                    and not grappling_pending
                    and not contact_wait_pending
                    and not feint_pending
                    and not coup_pending and not object_strike_pending
                    and not disarm_pending
                    and not action_program_pending
                    and not opponent_melee_pending and not opponent_can_act
                    and not active_owned_projectile
                    and not active_physical_motion):
                self._trace_advance_state(candidate, trace_request_id, trace_client_sequence,
                                          before_time, before_position, before_cell, None,
                                          "refused", reason="run_choice_resolved")
                raise ArenaBrowserRequestError("the accepted Run Choice has already resolved")
            if (self._encounter_mode != "player_vs_player"
                    and self._movement_plan is None and self._pickup_action_id is not None
                    and self._pickup_action_outcome is not None
                    and not (self._ready_weapon_action_id is not None
                             and self._ready_weapon_action_outcome is None)
                    and not ready_preparation_pending
                    and not delay_pending
                    and not melee_pending and not player_defense_pending
                    and not touch_pending
                    and not grappling_pending
                    and not contact_wait_pending
                    and not feint_pending
                    and not coup_pending and not object_strike_pending
                    and not disarm_pending
                    and not action_program_pending
                    and not opponent_melee_pending and not opponent_can_act
                    and not active_owned_projectile
                    and not active_physical_motion):
                raise ArenaBrowserRequestError("the accepted Pick up Choice has already resolved")
            if (self._encounter_mode != "player_vs_player"
                    and self._movement_plan is None and self._ready_weapon_action_id is not None
                    and self._ready_weapon_action_outcome is not None and not melee_pending
                    and not ready_preparation_pending
                    and not delay_pending
                    and not melee_pending and not player_defense_pending
                    and not touch_pending
                    and not grappling_pending
                    and not contact_wait_pending
                    and not feint_pending
                    and not coup_pending and not object_strike_pending
                    and not disarm_pending
                    and not action_program_pending
                    and not opponent_melee_pending and not opponent_can_act
                    and not active_owned_projectile
                    and not active_physical_motion):
                raise ArenaBrowserRequestError("the accepted Ready weapon Choice has already resolved")
            try:
                for actor_index, decision in controller_decisions.items():
                    if decision["kind"] == "attack":
                        self._schedule_opponent_attack(candidate, actor_index, decision)
                    elif decision["kind"] == "face":
                        self._schedule_opponent_facing(candidate, actor_index, decision)
                    elif decision["kind"] in ("defend", "prepare"):
                        self._schedule_opponent_defense(candidate, decision)
                    elif decision["kind"] == "move":
                        self._trace.native_advance(
                            trace_request_id, trace_client_sequence,
                            f"arena_controller={actor_index} decision=approach rate=sprint facing_policy=turn boundary={candidate.encounter.last_processed_boundary + 1}")
                next_boundary = candidate.encounter.last_processed_boundary + 1
                deferred_delay_ids = tuple(dict.fromkeys(
                    [aid for aid in candidate.encounter.pending_action_list
                        if (candidate.universe.get_event_by_id(aid) is not None
                            and candidate.universe.get_event_by_id(aid).actor_id == player.id
                            and candidate.universe.get_event_by_id(aid).event_type == "delay"
                            and math.ceil(candidate.universe.get_event_by_id(aid).end_time)
                                == next_boundary)]
                    + [member.action.id for record in candidate.encounter._choice_book._choices.values()
                        if record.view.state in ("accepted", "executing")
                        for member in record.members
                        if member.action.actor_id == player.id
                        and member.action.event_type == "delay"
                        and math.ceil(member.action.end_time) == next_boundary]))
                movement_intents = []
                movement_conditions = {}
                plan = self._movement_plan
                movement_destination = None if plan is None else plan.destination
                plan_should_move = plan is not None
                plan_tracking_lost = False
                plan_within_reach = False
                plan_contact_reach_unknown = False
                if plan is not None and plan.target_id is not None:
                    if (plan.associated_action_id is not None
                            and (plan.associated_action_id in candidate.encounter.cancelled_action_list
                                 or plan.associated_action_id in candidate.encounter.finished_action_list)):
                        self._movement_plan = None
                        plan = None
                        plan_should_move = False
                    else:
                        ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
                        evidence = None if ledger is None else next(
                            (row for row in ledger.current if row.entity_id == plan.target_id
                             and row.currently_observable and row.position is not None), None)
                        if evidence is not None:
                            address = candidate.arena_map.layout.cell_at_position(evidence.position)
                            if address is not None:
                                plan = replace(plan, destination=evidence.position, address=address,
                                               tracking_lost=False)
                                self._movement_plan = plan
                        else:
                            plan_tracking_lost = True
                            plan = replace(plan, tracking_lost=True)
                            self._movement_plan = plan
                        if plan.associated_action_id is not None:
                            associated = _native_arena_action_by_id(
                                candidate.universe, candidate.encounter,
                                plan.associated_action_id)
                            reach = None if associated is None else getattr(associated, "reach", None)
                        else:
                            reach = None
                        distance = math.dist(player.get_position().as_tuple(),
                                             plan.destination.as_tuple())
                        if reach is None and plan.associated_action_id is None:
                            # Generic Follow uses the same unarmed Touch reach
                            # and hex/path semantics as native Touch resolution.
                            try:
                                from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
                                from action_calculations import melee_hex_occupancy_path_status
                                reach = reference_arm_length_inches(
                                    height_inches=player.current.height,
                                    length_inches=player.current.length) * INCHES_TO_METERS
                                path_status, _ = melee_hex_occupancy_path_status(
                                    player.get_position(), plan.destination, reach,
                                    candidate.encounter.physical_path(player.id, plan.target_id),
                                    candidate.arena_map.layout)
                            except (TypeError, ValueError, AttributeError) as exc:
                                raise ArenaBrowserRequestError(
                                    "Native Touch reach inputs are unavailable; Follow was not advanced.") from exc
                            plan_within_reach = (not plan_tracking_lost
                                and path_status == "in_reach")
                        elif reach is None:
                            plan_within_reach = False
                        else:
                            if (type(reach) not in (int, float) or not math.isfinite(reach)
                                    or reach < 0):
                                raise ArenaBrowserRequestError(
                                    "Native attack reach is malformed; movement was not advanced.")
                            plan_within_reach = not plan_tracking_lost and distance <= reach
                            if (plan.associated_action_id is not None
                                    and not plan_tracking_lost and distance > reach):
                                # Stop the approach at the adopted center-to-center
                                # reach boundary instead of aiming through the
                                # target's exclusive occupied hex. Movement then
                                # remains subject to all ordinary occupancy and
                                # physical-path checks; only the subsequent melee
                                # strike may reach into its declared target's hex.
                                from spatial.state import CartesianPosition
                                origin = player.get_position()
                                target_position = plan.destination
                                safe_reach = max(0.0, float(reach) - max(1e-9, float(reach) * 1e-9))
                                fraction = max(0.0, (distance - safe_reach) / distance)
                                movement_destination = CartesianPosition(
                                    origin.x + (target_position.x - origin.x) * fraction,
                                    origin.y + (target_position.y - origin.y) * fraction,
                                    origin.z + (target_position.z - origin.z) * fraction)
                        plan_should_move = not plan_within_reach
                if plan is not None and plan_should_move:
                    player_id = candidate.participants[0].native.being.id
                    movement_intents.append(MovementIntent(
                        player_id, movement_destination or plan.destination, plan.rate,
                        f"{plan.decision_id}:boundary:{next_boundary}", next_boundary,
                        facing_policy=plan.facing_policy))
                    movement_conditions[player_id] = self._movement_conditions(
                        candidate, player_id)
                for actor_index, decision in controller_decisions.items():
                    if decision["kind"] != "move":
                        continue
                    opponent_id = candidate.participants[actor_index].native.being.id
                    movement_intents.append(MovementIntent(
                        opponent_id, decision["destination"], "sprint",
                        f"{candidate.encounter.id}/arena-controller-{actor_index}-approach/boundary:{next_boundary}",
                        next_boundary, facing_policy="turn"))
                    movement_conditions[opponent_id] = self._movement_conditions(
                        candidate, opponent_id)
                lan_guest_plan = None
                if self._encounter_mode == "player_vs_player":
                    guest_state = getattr(self, "_lan_role_states", {}).get("guest", {})
                    guest_plan = guest_state.get("_movement_plan")
                    if guest_plan is not None:
                        if (guest_plan.associated_action_id is not None
                                and (guest_plan.associated_action_id in candidate.encounter.cancelled_action_list
                                     or guest_plan.associated_action_id in candidate.encounter.finished_action_list)):
                            guest_state["_movement_plan"] = None
                            guest_state["_movement_outcome"] = (
                                "attack_cancelled" if guest_plan.associated_action_id
                                in candidate.encounter.cancelled_action_list else "attack_resolved")
                            guest_plan = None
                    if guest_plan is not None:
                        guest = candidate.participants[1].native.being
                        guest_destination = guest_plan.destination
                        guest_tracking_lost = False
                        guest_within_reach = False
                        if guest_plan.target_id is not None:
                            ledger = object.__getattribute__(guest, "__dict__").get(
                                "_arena_perception_ledger")
                            evidence = None if ledger is None else next(
                                (row for row in ledger.current
                                 if row.entity_id == guest_plan.target_id
                                 and row.currently_observable and row.position is not None), None)
                            if evidence is None:
                                guest_tracking_lost = True
                            else:
                                guest_destination = evidence.position
                                if guest_plan.associated_action_id is not None:
                                    associated = _native_arena_action_by_id(candidate.universe,
                                        candidate.encounter, guest_plan.associated_action_id)
                                    reach = None if associated is None else getattr(associated, "reach", None)
                                else:
                                    from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
                                    reach = reference_arm_length_inches(
                                        height_inches=guest.current.height,
                                        length_inches=guest.current.length) * INCHES_TO_METERS
                                guest_distance = math.dist(guest.get_position().as_tuple(),
                                    guest_destination.as_tuple())
                                guest_within_reach = (type(reach) in (int, float)
                                    and math.isfinite(reach) and guest_distance <= reach)
                                if (guest_plan.associated_action_id is not None
                                        and type(reach) in (int, float)
                                        and math.isfinite(reach) and guest_distance > reach
                                        and guest_distance > 0):
                                    from spatial.state import CartesianPosition
                                    stop_distance = max(0.0, float(reach)
                                        - max(1e-9, float(reach) * 1e-9))
                                    fraction = (guest_distance - stop_distance) / guest_distance
                                    origin = guest.get_position()
                                    guest_destination = CartesianPosition(
                                        origin.x + (guest_destination.x-origin.x)*fraction,
                                        origin.y + (guest_destination.y-origin.y)*fraction,
                                        origin.z + (guest_destination.z-origin.z)*fraction)
                        if guest_tracking_lost:
                            guest_state["_movement_outcome"] = "tracking_lost"
                            guest_state["_movement_plan"] = replace(
                                guest_plan, tracking_lost=True)
                            guest_plan = None
                        elif guest_within_reach:
                            guest_state["_movement_outcome"] = "within_reach"
                            if guest_plan.associated_action_id is None:
                                guest_state["_movement_plan"] = None
                            guest_plan = None
                        if guest_plan is not None:
                            movement_intents.append(MovementIntent(
                                guest.id, guest_destination, guest_plan.rate,
                                f"{guest_plan.decision_id}:boundary:{next_boundary}",
                                next_boundary, facing_policy=guest_plan.facing_policy))
                            movement_conditions[guest.id] = self._movement_conditions(
                                candidate, guest.id)
                            lan_guest_plan = (guest_plan, guest_destination)
                if movement_intents:
                    step_result = candidate.encounter.step(1, movement_intents=tuple(movement_intents),
                                             movement_conditions=movement_conditions)
                elif plan is not None:
                    step_result = candidate.encounter.step(1)
                else:
                    step_result = candidate.encounter.step(1)
                self._note_repeat_terminations()
                if lan_guest_plan is not None:
                    guest_plan, guest_destination = lan_guest_plan
                    guest_state = self._lan_role_states["guest"]
                    guest = candidate.participants[1].native.being
                    if (guest_plan.associated_action_id is not None
                            and (guest_plan.associated_action_id in candidate.encounter.cancelled_action_list
                                 or guest_plan.associated_action_id in candidate.encounter.finished_action_list)):
                        guest_state["_movement_plan"] = None
                        guest_state["_movement_outcome"] = (
                            "attack_cancelled" if guest_plan.associated_action_id
                            in candidate.encounter.cancelled_action_list else "attack_resolved")
                    elif guest_plan.target_id is None and guest.get_position() == guest_destination:
                        guest_state["_movement_plan"] = None
                        guest_state["_movement_outcome"] = "arrived"
                    elif any(actor_id == guest.id and reason == "occupied_next_hex"
                             for actor_id, reason in getattr(step_result, "movement_outcomes", ())):
                        guest_state["_movement_outcome"] = "blocked_occupied_hex"
                    else:
                        guest_state["_movement_outcome"] = "progressed"
                if any(aid in candidate.encounter.finished_action_list
                       for aid in deferred_delay_ids):
                    book = candidate.encounter._choice_book
                    paused_ids = tuple(aid for aid, receipt in book._paused.items()
                        if receipt.get("paused_at") is not None
                        and (event := candidate.universe.get_event_by_id(aid)) is not None
                        and event.actor_id == player.id)
                    for aid in paused_ids:
                        book.resume_action(aid)
                if plan is not None:
                    if plan is self._movement_plan:
                        if (plan.associated_action_id is not None
                                and (plan.associated_action_id in candidate.encounter.cancelled_action_list
                                     or plan.associated_action_id in candidate.encounter.finished_action_list)):
                            self._movement_plan = None
                            self._movement_outcome = (
                                "attack_cancelled" if plan.associated_action_id
                                in candidate.encounter.cancelled_action_list else "attack_resolved")
                            plan = None
                    if plan is not None and plan is self._movement_plan:
                        position = candidate.participants[0].native.being.get_position()
                        post_movement_within_reach = False
                        if plan.target_id is not None and not plan_tracking_lost:
                            ledger = object.__getattribute__(player, "__dict__").get(
                                "_arena_perception_ledger")
                            evidence = None if ledger is None else next(
                                (row for row in ledger.current
                                 if row.entity_id == plan.target_id
                                 and row.currently_observable and row.position is not None), None)
                            if evidence is not None:
                                if plan.associated_action_id is not None:
                                    associated = _native_arena_action_by_id(
                                        candidate.universe, candidate.encounter,
                                        plan.associated_action_id)
                                    reach = None if associated is None else getattr(
                                        associated, "reach", None)
                                else:
                                    from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
                                    reach = reference_arm_length_inches(
                                        height_inches=player.current.height,
                                        length_inches=player.current.length) * INCHES_TO_METERS
                                post_movement_within_reach = (
                                    type(reach) in (int, float)
                                    and math.isfinite(reach) and reach >= 0
                                    and math.dist(position.as_tuple(),
                                                  evidence.position.as_tuple()) <= reach)
                        if plan.target_id is None and position == plan.destination:
                            self._movement_plan = None
                            self._movement_outcome = "arrived"
                        elif post_movement_within_reach:
                            self._movement_outcome = "within_reach"
                        elif any(actor_id == player.id and reason == "occupied_next_hex"
                                 for actor_id, reason in getattr(step_result, "movement_outcomes", ())):
                            self._movement_outcome = "blocked_occupied_hex"
                        elif plan_tracking_lost:
                            self._movement_outcome = "tracking_lost"
                        elif plan_within_reach:
                            self._movement_outcome = "within_reach"
                        elif plan_contact_reach_unknown:
                            self._movement_outcome = "contact_reach_not_defined"
                        else:
                            self._movement_outcome = "progressed"
                player_action_event = (None if self._player_action_id is None else
                    candidate.universe.get_event_by_id(self._player_action_id))
                if (player_action_event is not None
                        and math.ceil(player_action_event.end_time) <= candidate.encounter.time
                        and self._player_action_outcome is None):
                    result = candidate.encounter.inspect_committed(
                        int(candidate.encounter.time)).action(self._player_action_id)
                    self._player_action_outcome = result.facts.outcome
                pickup_event = (None if self._pickup_action_id is None else
                    candidate.universe.get_event_by_id(self._pickup_action_id))
                if (pickup_event is not None
                        and math.ceil(pickup_event.end_time) <= candidate.encounter.time
                        and self._pickup_action_outcome is None):
                    result = candidate.encounter.inspect_committed(
                        int(candidate.encounter.time)).action(self._pickup_action_id)
                    self._pickup_action_outcome = result.facts.outcome
                if (self._ready_weapon_action_id is not None
                        and self._ready_weapon_action_outcome is None):
                    ready_event = candidate.universe.get_event_by_id(self._ready_weapon_action_id)
                    if (ready_event is not None
                            and candidate.encounter.time >= ready_event.end_time):
                        result = candidate.encounter.inspect_committed(
                            int(candidate.encounter.time)).action(self._ready_weapon_action_id)
                        self._ready_weapon_action_outcome = result.facts.outcome
                        ready_action_name = (ready_event.name if ready_event is not None
                            else 'Draw')
                        self._trace.native_advance(trace_request_id, trace_client_sequence,
                            f"action={ready_action_name} outcome={self._ready_weapon_action_outcome}")
                if touch_action is not None and touch_action.end_time <= candidate.encounter.time:
                    touch_result = candidate.encounter.inspect_committed(
                        int(candidate.encounter.time)).action(touch_action.id)
                    self._trace.native_advance(trace_request_id, trace_client_sequence,
                        f"action=touch outcome={touch_result.facts.outcome}")
            except Exception as exc:
                after_time = candidate.encounter.time
                after_position = player.get_position()
                rolled_back = (after_time == before_time and after_position == before_position)
                committed = (after_time == before_time + 1
                             and candidate.encounter.last_processed_boundary == before_time + 1)
                movement_refusal = _safe_movement_refusal(exc)
                diagnostic = _safe_native_progression_diagnostic(exc)
                logging.getLogger(__name__).error(
                    "Arena advancement %s at native time %s; diagnostic=%s",
                    "committed before a post-commit failure" if committed else "rolled back",
                    before_time, diagnostic)
                self._trace_advance_state(
                    candidate, trace_request_id, trace_client_sequence,
                    before_time, before_position, before_cell, accepted_plan,
                    "committed_postprocessing_failed" if committed else
                    ("rolled_back" if rolled_back else "failed_after_state_change"),
                    reason=(movement_refusal["category"] if movement_refusal
                            else (type(exc.__cause__).__name__
                                  if exc.__cause__ is not None else type(exc).__name__)))
                if committed:
                    self._note_repeat_terminations()
                    raise ArenaBrowserRequestError(
                        "Native one-second advancement committed before a later processing step failed. "
                        f"The Encounter is at time {after_time}; refresh before submitting another choice. "
                        f"Server diagnostic: {diagnostic}.") from exc
                if movement_refusal is not None:
                    raise ArenaBrowserRequestError(
                        movement_refusal["message"],
                        movement_refusal=movement_refusal) from exc
                raise ArenaBrowserRequestError(
                    "Native one-second advancement failed; committed Arena state is unchanged. "
                    f"Server diagnostic: {diagnostic}.") from exc
            self._trace_advance_state(candidate, trace_request_id, trace_client_sequence,
                                      before_time, before_position, before_cell, accepted_plan,
                                      "committed")
            self._previous_self_positions = {
                identity: (before_time, position)
                for identity, position in before_participant_positions.items()
            }
            return self._view_unlocked(history_cursor=history_cursor,
                calculation_cursor=calculation_cursor,
                feedback_cursor=feedback_cursor)

    @staticmethod
    def _movement_conditions(candidate, actor_id=None):
        from activities import DelayAction, RunAction
        from melee_combat import MeleeStrike
        from movement_intent import MovementIntentRefusal
        player_id = candidate.participants[0].native.being.id
        actor_id = player_id if actor_id is None else actor_id
        demanding = False
        for action_id in candidate.encounter.pending_action_list:
            action = candidate.universe.event_history.get(action_id)
            if (action is None or getattr(action, "actor_id", None) != actor_id
                    or getattr(action, "event_type", None) == "hold"):
                continue
            if type(action) is DelayAction:
                # R79 Delay only defers Action initiation by one second. It
                # neither performs physical work nor adds movement demand.
                continue
            if type(action) is MeleeStrike:
                # Charge's attack is the culmination of its movement; treating
                # that same Action as an additional demanding task halves the
                # very run-in speed the adopted Charge test requires.
                if action.charge:
                    continue
                demanding = True
            elif type(action) is RunAction:
                continue
            elif type(action) is Action and action.event_type == "overrun":
                # Overrun remains an active physical Action during its
                # continuation. Count it as demanding while the previously
                # committed movement plan continues between boundaries.
                demanding = True
            else:
                raise MovementIntentRefusal(
                    "unknown_action_demand", "movement cannot classify another active Action's demand")
        premise = candidate.world_premise
        return MovementRateConditions(
            terrain_multiplier=premise.terrain_multiplier,
            hampered_multiplier=premise.hampered_multiplier,
            direction=None,
            concurrent_demanding_action=demanding)

    def rename_encounter(self, payload):
        if type(payload) is not dict or set(payload) != {"name"}:
            raise ArenaBrowserRequestError("Encounter name request requires exactly one name")
        name = self._validate_name(payload["name"])
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before renaming it")
            self._active.encounter.set_name(name)
            self._encounter_name = name
            return self._view_unlocked()

    def set_attack_dc(self, payload):
        """Apply an ordered native Attack DC change at the current boundary."""
        if type(payload) is not dict or set(payload) != {"value"}:
            raise ArenaBrowserRequestError("Attack DC requires exactly one integer value")
        value = payload["value"]
        if type(value) is str and value.isdecimal():
            value = int(value)
        if type(value) is not int or not 0 <= value <= 30:
            raise ArenaBrowserRequestError("Attack DC must be an integer from 0 through 30")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate or load an Encounter before setting its attack DC")
            encounter = self._active.encounter
            previous = encounter.attack_dc
            event = {"sequence": len(self._attack_dc_events) + 1,
                     "time_seconds": int(encounter.time),
                     "previous_value": previous, "value": value}
            encounter.attack_dc = value
            try:
                self._attack_dc_events.append(event)
                view = self._view_unlocked()
                view["attack_dc_change"] = dict(event)
                return view
            except Exception:
                encounter.attack_dc = previous
                if self._attack_dc_events and self._attack_dc_events[-1] is event:
                    self._attack_dc_events.pop()
                raise

    def audio_configuration_view(self):
        from arena_audio_configuration import configuration_manifest
        with self._lock:
            return configuration_manifest(self._audio_configuration)

    def audio_asset(self, slot):
        with self._lock:
            row = self._audio_configuration.get(slot)
            if row is None:
                raise ArenaBrowserRequestError("Unknown Arena sound slot")
            return row["data"]

    def configure_audio_asset(self, slot, filename, data):
        from arena_audio_configuration import SLOT_IDS, validate_filename, validate_wav
        if slot not in SLOT_IDS:
            raise ArenaBrowserRequestError("Unknown Arena sound slot")
        try:
            filename = validate_filename(filename)
            data = validate_wav(data)
        except (TypeError, ValueError) as exc:
            raise ArenaBrowserRequestError(str(exc)) from exc
        import hashlib
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate or Load an Encounter before configuring its sounds")
            self._audio_configuration[slot] = {
                "filename": filename,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data), "is_default": False, "data": data,
            }
            return self.audio_configuration_view()

    def reset_audio_asset(self, slot):
        from arena_audio_configuration import SLOT_IDS, default_configuration
        if slot not in SLOT_IDS:
            raise ArenaBrowserRequestError("Unknown Arena sound slot")
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate or Load an Encounter before configuring its sounds")
            self._audio_configuration[slot] = default_configuration()[slot]
            return self.audio_configuration_view()

    def rename_player(self, payload):
        if type(payload) is not dict or set(payload) != {"name"}:
            raise ArenaBrowserRequestError("Player name request requires exactly one name")
        name = self._validate_name(payload["name"])
        with self._lock:
            if self._active is None:
                raise ArenaBrowserRequestError("Generate an Encounter before renaming the player")
            being = self._active.participants[0].native.being
            # This legacy toolbar route is retained as a convenience alias for
            # the same observer-owned designation used by the Being inspector.
            # It must never rename the native Being in Reality.
            self._display_names[being.id] = name
            self._display_name_history.setdefault(being.id, []).append((
                math.nextafter(float(self._active.encounter.time), math.inf), name))
            self._player_name = name
            return self._view_unlocked()

    @staticmethod
    def _validate_name(value):
        if type(value) is not str or not value.strip() or len(value.strip()) > 40:
            raise ArenaBrowserRequestError("name must contain 1 to 40 characters")
        return value.strip()
