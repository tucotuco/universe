"""Closed portable representation for revision-65 Arena perception evidence.

This adapter captures observer-owned facts only. It does not perform an
observation, draw RNG, advance time, or authorize restoration of an Encounter.
"""
from __future__ import annotations

import math

from arena_perception import (
    BASIS, ENVIRONMENT, ArenaPerceptionEvidence, ArenaPerceptionLedger,
)


LEDGER_SCHEMA = "universe.arena-perception-ledger/2"
EVIDENCE_SCHEMA = "universe.arena-perception-evidence/2"
MOTION_EVIDENCE_SCHEMA = "universe.arena-perception-evidence/3"
VISIBILITY_EVIDENCE_SCHEMA = "universe.arena-perception-evidence/4"
OBSERVED_BEING_EVIDENCE_SCHEMA = "universe.arena-perception-evidence/5"
POSITION_SCHEMA = "universe.cartesian-position-binary64/1"
MAX_LEDGER_ENTITIES = 3002  # Two Beings plus the adopted 3,000-object Arena ceiling.
MAX_HISTORY_ROWS = 16_384
MAX_TEXT_CHARS = 4096
_LEDGER_FIELDS = frozenset(("_current", "_history", "environment", "observer_id"))
_EVIDENCE_FIELDS = frozenset((
    "basis", "boundary", "category", "entity_id", "name", "observer_id",
    "position", "present_state", "time", "type_key", "owner_id", "equipment_status",
    "motion_interval", "currently_observable", "visibility_boundary",
    "hex_facing", "posture", "injury_category",
))


class ArenaPerceptionCheckpointRejected(ValueError):
    """Arena observer evidence is outside the reviewed versioned subset."""


def _has_nonpositional_discovery_receipt(encounter, observer_id, entity_id, boundary):
    """Prove a current no-location Being record came from Search or Listen."""
    from activities import SpotAction
    for event in encounter.universe.event_history.values():
        if type(event) is not SpotAction:
            continue
        if (event.actor_id != observer_id or event.target_id != entity_id
                or event.event_type not in ('search', 'listen')
                or event.end_time > boundary or event.id not in encounter.finished_action_list):
            continue
        resolution = event.resolution
        if resolution is not None and resolution.outcome == 'success':
            return True
    return False


def _need(value, message):
    if not value:
        raise ArenaPerceptionCheckpointRejected(message)


def _position_data(position):
    if position is None:
        return None
    from spatial.state import CartesianPosition
    _need(type(position) is CartesianPosition, "perception position must be native CartesianPosition")
    coordinates = tuple(position.as_tuple())
    _need(len(coordinates) == 3 and all(type(value) is float and math.isfinite(value)
                                        for value in coordinates),
          "perception position must contain three finite binary64 coordinates")
    return (POSITION_SCHEMA, *(value.hex() for value in coordinates))


def _decode_position(data):
    if data is None:
        return None
    _need(type(data) is tuple and len(data) == 4
          and type(data[0]) is str and data[0] == POSITION_SCHEMA,
          "malformed Arena perception position")
    coordinates = []
    for text in data[1:]:
        _need(type(text) is str, "position coordinate must be canonical hexadecimal text")
        try:
            value = float.fromhex(text)
        except ValueError as exc:
            raise ArenaPerceptionCheckpointRejected("position coordinate is not hexadecimal") from exc
        _need(math.isfinite(value) and value.hex() == text,
              "position coordinate is not canonical finite binary64")
        coordinates.append(value)
    from spatial.state import CartesianPosition
    return CartesianPosition(*coordinates)


def _time_data(value):
    if type(value) is int:
        return ("integer", str(value))
    _need(type(value) is float and math.isfinite(value), "evidence time must be finite int or float")
    return ("binary64", value.hex())


def _decode_time(data):
    _need(type(data) is tuple and len(data) == 2, "malformed Arena evidence time")
    _need(type(data[0]) is str, "unsupported Arena evidence time representation")
    if data[0] == "integer":
        _need(type(data[1]) is str, "integer evidence time must be text")
        try:
            value = int(data[1], 10)
        except ValueError as exc:
            raise ArenaPerceptionCheckpointRejected("evidence time is not integer text") from exc
        _need(str(value) == data[1], "evidence time integer is not canonical")
        return value
    _need(data[0] == "binary64" and type(data[1]) is str,
          "unsupported Arena evidence time representation")
    try:
        value = float.fromhex(data[1])
    except ValueError as exc:
        raise ArenaPerceptionCheckpointRejected("evidence time is not hexadecimal") from exc
    _need(math.isfinite(value) and value.hex() == data[1],
          "evidence time is not canonical finite binary64")
    return value


def _evidence_data(row):
    _need(type(row) is ArenaPerceptionEvidence, "unsupported Arena perception evidence type")
    fields = object.__getattribute__(row, "__dict__")
    _need(type(fields) is dict and set(fields) == _EVIDENCE_FIELDS,
          "Arena perception evidence has unknown or missing fields")
    _need(all(type(fields[key]) is str and fields[key] for key in
              ("observer_id", "entity_id", "category", "name", "type_key",
               "present_state", "basis")),
          "Arena perception identity and label fields must be nonempty text")
    _need(all(len(fields[key]) <= MAX_TEXT_CHARS for key in
              ("observer_id", "entity_id", "category", "name", "type_key",
               "present_state", "basis")),
          "Arena perception identity or label exceeds the bounded text size")
    _need(fields["category"] in ("being", "object"), "unsupported evidence category")
    _need(fields["basis"] == BASIS, "unsupported Arena perception evidence basis")
    _need(type(fields["boundary"]) is int and fields["boundary"] >= 0,
          "evidence boundary must be a nonnegative integer")
    _need(type(fields["time"]) in (int, float) and math.isfinite(fields["time"])
          and fields["time"] >= 0, "evidence time must be finite and nonnegative")
    state = fields["present_state"]
    _need(state in ("present", "ground", "carried", "unplaced", "in_flight"),
          "unsupported Arena evidence state")
    position = _position_data(fields["position"])
    _need(state != "ground" or position is not None,
          "ground Object evidence requires a position")
    _need(state != "carried" or position is None,
          "carried Object evidence cannot expose a ground position")
    _need(state != "in_flight" or fields["category"] == "object"
          and position is not None and fields["motion_interval"] is not None,
          "in-flight Object evidence requires a position and motion interval")
    _need(fields["category"] != "being" or state == "present",
          "Being evidence must use the present state")
    _need(fields["category"] != "object" or state != "present",
          "Object evidence cannot use the Being present state")
    owner_id, equipment_status = fields["owner_id"], fields["equipment_status"]
    _need(owner_id is None or type(owner_id) is str and owner_id,
          "visible Object owner must be a native Being identity or None")
    _need(equipment_status is None or equipment_status in (
          "carried", "worn", "held in left hand", "held in right hand", "loaded"),
          "unsupported visible Object equipment status")
    _need((owner_id is None) == (equipment_status is None),
          "visible Object equipment status requires its owner identity")
    _need(fields["category"] == "object" or owner_id is None,
          "Being evidence cannot contain an Object owner")
    _need(fields["hex_facing"] is None or type(fields["hex_facing"]) is int
          and 0 <= fields["hex_facing"] < 12,
          "observed Being facing is malformed")
    _need(fields["posture"] is None or type(fields["posture"]) is str
          and bool(fields["posture"]), "observed Being posture is malformed")
    _need(fields["injury_category"] in (None, "essentially unaffected",
          "slightly wounded", "wounded", "heavily wounded"),
          "observed injury category is malformed")
    _need(fields["category"] == "being" or all(fields[name] is None
          for name in ("hex_facing", "posture", "injury_category")),
          "Object evidence contains Being-only state")
    motion = fields["motion_interval"]
    _need(type(fields["currently_observable"]) is bool
          and type(fields["visibility_boundary"]) is int
          and fields["visibility_boundary"] >= fields["boundary"],
          "Arena visibility state has invalid boundary or Boolean")
    if motion is None:
        motion_data = None
    else:
        _need(type(motion) is tuple and len(motion) == 5
              and all(type(value) is float and math.isfinite(value) for value in motion)
              and motion[1] > motion[0],
              "observed motion interval must contain finite canonical binary64 values")
        motion_data = tuple(value.hex() for value in motion)
    base = (fields["observer_id"], fields["entity_id"],
            fields["category"], fields["name"], fields["type_key"], position,
            state, fields["boundary"], _time_data(fields["time"]), fields["basis"],
            owner_id, equipment_status)
    return (OBSERVED_BEING_EVIDENCE_SCHEMA, *base, motion_data,
            fields["currently_observable"], fields["visibility_boundary"],
            fields["hex_facing"], fields["posture"], fields["injury_category"])


def _evidence_from_data(data):
    _need(type(data) is tuple and type(data[0]) is str
          and ((data[0] == EVIDENCE_SCHEMA and len(data) == 13)
               or (data[0] == MOTION_EVIDENCE_SCHEMA and len(data) == 14)
               or (data[0] == VISIBILITY_EVIDENCE_SCHEMA and len(data) == 16)
               or (data[0] == OBSERVED_BEING_EVIDENCE_SCHEMA and len(data) == 19)),
          "malformed Arena perception evidence record")
    currently_observable, visibility_boundary = True, None
    hex_facing, posture, injury_category = None, None, None
    if data[0] == EVIDENCE_SCHEMA:
        (_, observer_id, entity_id, category, name, type_key, position, state,
         boundary, time_data, basis, owner_id, equipment_status) = data
        motion_interval = None
    elif data[0] == MOTION_EVIDENCE_SCHEMA:
        (_, observer_id, entity_id, category, name, type_key, position, state,
         boundary, time_data, basis, owner_id, equipment_status, motion_data) = data
        _need(type(motion_data) is tuple and len(motion_data) == 5
              and all(type(value) is str for value in motion_data),
              "malformed observed motion interval")
        values = []
        for text in motion_data:
            try:
                value = float.fromhex(text)
            except ValueError as exc:
                raise ArenaPerceptionCheckpointRejected(
                    "observed motion is not hexadecimal") from exc
            _need(math.isfinite(value) and value.hex() == text,
                  "observed motion is not canonical finite binary64")
            values.append(value)
        motion_interval = tuple(values)
    elif data[0] == VISIBILITY_EVIDENCE_SCHEMA:
        (_, observer_id, entity_id, category, name, type_key, position, state,
         boundary, time_data, basis, owner_id, equipment_status, motion_data,
         currently_observable, visibility_boundary) = data
        _need(type(currently_observable) is bool
              and type(visibility_boundary) is int,
              "malformed Arena visibility evidence state")
        if motion_data is None:
            motion_interval = None
        else:
            _need(type(motion_data) is tuple and len(motion_data) == 5
                  and all(type(value) is str for value in motion_data),
                  "malformed observed motion interval")
            values = []
            for text in motion_data:
                try:
                    value = float.fromhex(text)
                except ValueError as exc:
                    raise ArenaPerceptionCheckpointRejected(
                        "observed motion is not hexadecimal") from exc
                _need(math.isfinite(value) and value.hex() == text,
                      "observed motion is not canonical finite binary64")
                values.append(value)
            motion_interval = tuple(values)
        hex_facing, posture, injury_category = None, None, None
    else:
        (_, observer_id, entity_id, category, name, type_key, position, state,
         boundary, time_data, basis, owner_id, equipment_status, motion_data,
         currently_observable, visibility_boundary, hex_facing, posture,
         injury_category) = data
        _need(type(currently_observable) is bool and type(visibility_boundary) is int,
              "malformed Arena visibility evidence state")
        _need(motion_data is None or type(motion_data) is tuple and len(motion_data) == 5
              and all(type(value) is str for value in motion_data),
              "malformed observed motion interval")
        if motion_data is None:
            motion_interval = None
        else:
            values = []
            for text in motion_data:
                try:
                    value = float.fromhex(text)
                except ValueError as exc:
                    raise ArenaPerceptionCheckpointRejected(
                        "observed motion is not hexadecimal") from exc
                _need(math.isfinite(value) and value.hex() == text,
                      "observed motion is not canonical finite binary64")
                values.append(value)
            motion_interval = tuple(values)
    values = (observer_id, entity_id, category, name, type_key, state, basis)
    _need(all(type(value) is str and value for value in values),
          "Arena evidence identity and label values must be nonempty text")
    _need(all(len(value) <= MAX_TEXT_CHARS for value in values),
          "Arena evidence identity or label exceeds the bounded text size")
    _need(type(boundary) is int and boundary >= 0, "invalid evidence boundary")
    try:
        return ArenaPerceptionEvidence(observer_id, entity_id, category, name, type_key,
            _decode_position(position), state, boundary, _decode_time(time_data), basis,
            owner_id, equipment_status, motion_interval, currently_observable,
            visibility_boundary, hex_facing, posture, injury_category)
    except (TypeError, ValueError) as exc:
        if "visibility boundary must not precede its evidence" in str(exc):
            raise ArenaPerceptionCheckpointRejected(
                "Arena visibility boundary is beyond the committed boundary or precedes its evidence") from exc
        raise ArenaPerceptionCheckpointRejected(
            f"malformed Arena perception evidence value: {exc}") from exc


def _registry_category(entity):
    from being import BeingInstance
    from object import ObjectInstance
    from weapon import WeaponInstance
    from armor import ArmorInstance
    if type(entity) is BeingInstance:
        return "being", "Being"
    if type(entity) in (ObjectInstance, WeaponInstance, ArmorInstance):
        return "object", entity.current.obj_type
    raise ArenaPerceptionCheckpointRejected("evidence references an unsupported native Entity type")


def _validate_wire(data, *, observer_id, entity_ids, visible_entity_ids, boundary, time):
    _need(type(data) is tuple and len(data) == 5
          and type(data[0]) is str and data[0] == LEDGER_SCHEMA,
          "unsupported Arena perception ledger schema")
    _, encoded_observer, environment, current, history = data
    _need(type(observer_id) is str and observer_id and type(encoded_observer) is str
          and encoded_observer == observer_id,
          "Arena perception ledger belongs to another observer")
    _need(type(environment) is str and environment == ENVIRONMENT,
          "unsupported Arena perception environment")
    _need(type(entity_ids) is tuple and all(type(key) is str and key for key in entity_ids)
          and len(entity_ids) <= MAX_LEDGER_ENTITIES
          and all(len(key) <= MAX_TEXT_CHARS for key in entity_ids)
          and len(set(entity_ids)) == len(entity_ids)
          and entity_ids == tuple(sorted(entity_ids)),
          "invalid durable Entity binding set")
    _need(observer_id in entity_ids, "observer identity is absent from the bound Entity set")
    allowed = set(entity_ids) - {observer_id}
    _need(type(visible_entity_ids) is tuple
          and all(type(key) is str and key for key in visible_entity_ids)
          and len(set(visible_entity_ids)) == len(visible_entity_ids)
          and visible_entity_ids == tuple(sorted(visible_entity_ids))
          and set(visible_entity_ids) <= allowed,
          "invalid observer-owned visible Entity binding set")
    _need(type(current) is tuple and type(history) is tuple,
          "Arena ledger current/history must be immutable ordered tuples")
    _need(len(current) <= MAX_LEDGER_ENTITIES - 1 and len(history) <= MAX_HISTORY_ROWS,
          "Arena perception ledger exceeds its bounded Entity/history size")
    current_by_id = {}
    for entry in current:
        _need(type(entry) is tuple and len(entry) == 2,
              "malformed current Arena evidence entry")
        key, row_data = entry
        _need(type(key) is str and key in allowed,
              "current evidence references an absent or self Entity")
        _need(key not in current_by_id, "duplicate current Arena evidence Entity")
        row = _evidence_from_data(row_data)
        _need(row.entity_id == key and row.observer_id == observer_id,
              "current evidence key or observer identity mismatch")
        current_by_id[key] = row
    _need(tuple(key for key, _ in current) == tuple(sorted(current_by_id)),
          "current Arena evidence is not in canonical Entity order")
    _need(set(current_by_id) == set(visible_entity_ids),
          "current Arena evidence differs from the observer-owned visible Entity set")
    _need(type(boundary) is int and boundary >= 0 and type(time) in (int, float)
          and math.isfinite(time) and time >= 0, "invalid committed Arena evidence boundary")
    for row in current_by_id.values():
        _need(row.visibility_boundary == boundary
              and (not row.currently_observable
                   or row.boundary == boundary and row.time == time),
              "current Arena evidence visibility state is stale relative to the committed boundary")
        _need(row.owner_id is None or row.owner_id in entity_ids,
              "current visible Object owner is outside the native Entity binding set")

    last_boundary = -1
    seen_entity_boundaries = set()
    per_entity = {}
    rows = []
    for row_data in history:
        row = _evidence_from_data(row_data)
        _need(row.observer_id == observer_id and row.entity_id in allowed,
              "history evidence has a foreign observer or dangling Entity")
        _need(row.owner_id is None or row.owner_id in entity_ids,
              "history Object owner is outside the native Entity binding set")
        _need(row.boundary <= boundary and row.time <= time,
              "history evidence lies beyond the committed boundary")
        _need(row.visibility_boundary >= last_boundary,
              "Arena evidence history chronology regressed")
        marker = (row.entity_id, row.visibility_boundary)
        _need(marker not in seen_entity_boundaries,
              "duplicate Entity evidence at one committed boundary")
        seen_entity_boundaries.add(marker)
        prior = per_entity.get(row.entity_id)
        _need(prior is None or (row.visibility_boundary > prior.visibility_boundary
                                and row.time >= prior.time),
              "per-Entity Arena evidence history is not strictly chronological")
        per_entity[row.entity_id] = row
        last_boundary = row.visibility_boundary
        rows.append(row)
    _need(set(per_entity) == set(visible_entity_ids),
          "Arena evidence history differs from the observer-owned visible Entity set")
    return current_by_id, tuple(rows)


def encode_detached_arena_perception_ledger(ledger, *, observer_id, entity_ids,
                                            visible_entity_ids, boundary, time):
    """Encode a reconstructed ledger after checking its explicit stable bindings."""
    _need(type(ledger) is ArenaPerceptionLedger,
          "unsupported detached Arena perception ledger type")
    fields = object.__getattribute__(ledger, "__dict__")
    _need(type(fields) is dict and set(fields) == _LEDGER_FIELDS,
          "Arena perception ledger has unknown or missing fields")
    _need(ledger.observer_id == observer_id and ledger.environment == ENVIRONMENT,
          "detached Arena ledger observer/environment mismatch")
    from native_live_history import AppendOnlyHistory
    _need(type(ledger._current) is dict
          and type(ledger._history) in (list, AppendOnlyHistory),
          "Arena perception ledger storage has unsupported shape")
    _need(len(ledger._current) <= MAX_LEDGER_ENTITIES - 1
          and len(ledger._history) <= MAX_HISTORY_ROWS,
          "Arena perception ledger exceeds its bounded Entity/history size")
    current = tuple((key, _evidence_data(ledger._current[key]))
                    for key in sorted(ledger._current))
    history = tuple(_evidence_data(row) for row in ledger._history)
    result = (LEDGER_SCHEMA, observer_id, ENVIRONMENT, current, history)
    _validate_wire(result, observer_id=observer_id, entity_ids=entity_ids,
        visible_entity_ids=visible_entity_ids, boundary=boundary, time=time)
    return result


def encode_arena_perception_ledger(ledger, *, observer, encounter, registry):
    """Validate live native evidence and return a versioned pointer-free tuple."""
    from being import BeingInstance
    _need(type(observer) is BeingInstance and observer.id in encounter.being_list,
          "Arena ledger owner must be an Encounter Being")
    _need(type(ledger) is ArenaPerceptionLedger,
          "Arena Being has no supported observer-owned perception ledger")
    fields = object.__getattribute__(ledger, "__dict__")
    _need(type(fields) is dict and set(fields) == _LEDGER_FIELDS,
          "Arena perception ledger has unknown or missing fields")
    _need(ledger.observer_id == observer.id, "Arena perception ledger owner mismatch")
    _need(ledger.environment == ENVIRONMENT, "unsupported Arena perception environment")
    from native_live_history import AppendOnlyHistory
    _need(type(ledger._current) is dict
          and type(ledger._history) in (list, AppendOnlyHistory),
          "Arena perception ledger storage has unsupported shape")
    _need(len(ledger._current) <= MAX_LEDGER_ENTITIES - 1
          and len(ledger._history) <= MAX_HISTORY_ROWS,
          "Arena perception ledger exceeds its bounded Entity/history size")
    entity_ids = tuple(sorted(encounter.entity_ids()))
    _need(len(entity_ids) <= MAX_LEDGER_ENTITIES
          and len(entity_ids) == len(set(entity_ids)) and observer.id in entity_ids
          and type(registry) is dict and all(registry.get(key) is encounter.universe.get_object_by_id(key)
                                            for key in entity_ids),
          "Encounter Entity registry is not closed over native Universe identities")
    boundary = encounter.last_processed_boundary
    _need(observer.id in encounter.awareness,
          "Arena observer has no native Awareness binding")
    visible_entity_ids = tuple(sorted(encounter.awareness[observer.id]))
    expected_current = set(visible_entity_ids)
    _need(set(ledger._current) == expected_current,
          "Arena current evidence differs from native observer Awareness")

    for entity_id in sorted(expected_current):
        row = ledger._current[entity_id]
        _evidence_data(row)
        entity = registry[entity_id]
        category, type_key = _registry_category(entity)
        _need((row.observer_id, row.entity_id, row.category, row.type_key)
              == (observer.id, entity_id, category, type_key),
              "current Arena evidence disagrees with its bound Entity identity/type")
        expected_name = entity.name or type_key
        parent = entity.parent_container_id
        position = entity.get_position()
        expected_state = ("present" if category == "being" else
                          "carried" if parent is not None else
                          "ground" if position is not None else "unplaced")
        from throwing import ProjectileFlight
        flight = object.__getattribute__(entity, "__dict__").get("_projectile_flight")
        if type(flight) is ProjectileFlight and flight.status == "in_flight":
            expected_state = "in_flight"
        expected_position = None if expected_state == "carried" else position
        expected_owner = parent if category == "object" and parent is not None else None
        expected_equipment = None
        if expected_owner is not None:
            from being import BeingInstance
            owner = registry.get(expected_owner)
            if type(owner) is not BeingInstance:
                from weapon import (WeaponInstance, native_crossbow_load,
                                    native_repeating_crossbow_magazine)
                from archery_catalog import siege_engine_profile_for
                siege_container = (type(owner) is WeaponInstance
                    and siege_engine_profile_for(owner.current.obj_type) is not None
                    and owner.id in encounter.non_being_object_list
                    and owner.parent_container_id is None
                    and owner.get_position() is not None
                    and entity.get_position() is None)
                if siege_container:
                    # Arena's strict observer ledger records only Being-owned
                    # custody. A known loaded payload is visible as carried,
                    # while its parent Object identity remains native-only.
                    expected_owner = None
                    expected_equipment = None
                    owner = None
                else:
                    loaded = (False if type(owner) is not WeaponInstance else
                        (native_crossbow_load(owner) is not None
                         and native_crossbow_load(owner).get("ammunition_id") == entity_id))
                    if (not loaded and type(owner) is WeaponInstance
                            and owner.current.obj_type == "Repeating crossbow"):
                        magazine = native_repeating_crossbow_magazine(owner)
                        loaded = magazine is not None and entity_id in magazine["ammunition_ids"]
                    _need(loaded, "visible carried Object owner is not a participating native Being")
                    expected_owner = owner.parent_container_id
                    owner = registry.get(expected_owner)
                    _need(type(owner) is BeingInstance,
                          "loaded ammunition launcher is not carried by a participating Being")
                    expected_equipment = "loaded"
            else:
                if owner.current.armor_id == entity_id:
                    expected_equipment = "worn"
                else:
                    slots = [slot for slot, held in owner.current.body_parts.items() if held == entity_id]
                    expected_equipment = f"held in {slots[0]}" if slots else "carried"
            _need(owner is None or owner.id in encounter.being_list,
                  "visible carried Object owner is not a participating native Being")
        if row.currently_observable:
            position_matches = row.position == expected_position
            if (category == 'being' and row.position is None and position is not None):
                position_matches = _has_nonpositional_discovery_receipt(
                    encounter, observer.id, entity_id, row.boundary)
            _need(row.name == expected_name and row.present_state == expected_state
                  and position_matches and row.owner_id == expected_owner
                  and row.equipment_status == expected_equipment,
                  ("current Arena evidence disagrees with committed Entity facts: "
                   f"entity={entity_id!r}, boundary={row.boundary}, "
                   f"name={row.name!r}/{expected_name!r}, "
                   f"state={row.present_state!r}/{expected_state!r}, "
                   f"position={row.position!r}/{expected_position!r}, "
                   f"owner={row.owner_id!r}/{expected_owner!r}, "
                   f"equipment={row.equipment_status!r}/{expected_equipment!r}"))
    for row in ledger._history:
        _evidence_data(row)
        entity = registry.get(row.entity_id)
        _need(entity is not None, "Arena history evidence references a dangling Entity")
        category, type_key = _registry_category(entity)
        _need((row.observer_id, row.category, row.type_key)
              == (observer.id, category, type_key),
              "Arena history evidence disagrees with its durable observer/Entity binding")
        if row.owner_id is not None:
            owner = registry.get(row.owner_id)
            _need(type(owner) is BeingInstance and owner.id in encounter.being_list,
                  "Arena history equipment evidence has a non-Being owner")
    return encode_detached_arena_perception_ledger(ledger,
        observer_id=observer.id, entity_ids=entity_ids,
        visible_entity_ids=visible_entity_ids, boundary=boundary,
        time=encounter.time)


def decode_arena_perception_ledger(data, *, observer_id, entity_ids,
                                   visible_entity_ids, boundary, time):
    """Rebuild a detached native ledger using explicit stable Entity bindings."""
    current, history = _validate_wire(data, observer_id=observer_id,
        entity_ids=entity_ids, visible_entity_ids=visible_entity_ids,
        boundary=boundary, time=time)
    ledger = ArenaPerceptionLedger(observer_id)
    ledger._current = dict(current)
    ledger._history = list(history)
    return ledger


def arena_perception_history_order(ledger):
    """Return the minimal ordered identity index for history-backed restore."""
    from native_live_history import AppendOnlyHistory
    _need(type(ledger) is ArenaPerceptionLedger
          and type(ledger._history) in (list, AppendOnlyHistory),
          "Arena perception ledger history has unsupported storage")
    rows = []
    previous = -1
    seen = set()
    for evidence in ledger._history:
        _need(type(evidence) is ArenaPerceptionEvidence,
              "Arena perception history has an unreviewed evidence type")
        boundary = evidence.visibility_boundary
        marker = (evidence.entity_id, boundary)
        _need(type(boundary) is int and boundary >= previous and marker not in seen,
              "Arena perception history order is invalid")
        previous = boundary
        seen.add(marker)
        rows.append(marker)
    return tuple(rows)


def restore_arena_perception_ledger_from_history(
        current_data, order, history, *, observer_id, entity_ids,
        visible_entity_ids, boundary, time):
    """Rebuild ordered evidence from history and current state from the Save."""
    from native_history import NativeHistoryQuery, _materialize_plain

    _need(type(order) is tuple and len(order) <= MAX_HISTORY_ROWS,
          "Arena perception history order is malformed or oversized")
    query = NativeHistoryQuery(history)
    _need(history.get("schema") and history.get("observer_knowledge", {}).get(
        "available") is True,
        "native history does not contain Arena observer evidence")
    _need(history.get("latest_boundary") == boundary,
          "native Arena evidence history is not at the current boundary")
    evidence_history = []
    prior_boundary = -1
    seen = set()
    for row in order:
        _need(type(row) is tuple and len(row) == 2
              and type(row[0]) is str and row[0] in entity_ids
              and type(row[1]) is int and 0 <= row[1] <= boundary
              and row[1] >= prior_boundary
              and row not in seen,
              "native observer history order has a malformed or duplicate reference")
        entity_id, evidence_boundary = row
        at_boundary = query.observer_knowledge_at(evidence_boundary, observer_id)
        encoded = at_boundary.get(entity_id) if type(at_boundary) is dict else None
        _need(type(encoded) is dict,
              "native observer history order references missing evidence")
        evidence = _materialize_plain(encoded)
        _need(type(evidence) is ArenaPerceptionEvidence
              and (evidence.observer_id, evidence.entity_id,
                   evidence.visibility_boundary)
                 == (observer_id, entity_id, evidence_boundary),
              "native observer history order differs from its evidence row")
        evidence_history.append(evidence)
        prior_boundary = evidence_boundary
        seen.add(row)

    ledger = ArenaPerceptionLedger(observer_id)
    _need(type(current_data) is tuple,
          "saved current Arena evidence projection is malformed")
    current = {}
    for row in current_data:
        _need(type(row) is tuple and len(row) == 2
              and type(row[0]) is str and row[0] not in current,
              "saved current Arena evidence row is malformed or duplicated")
        evidence = _evidence_from_data(row[1])
        _need(type(evidence) is ArenaPerceptionEvidence
              and evidence.observer_id == observer_id
              and evidence.entity_id == row[0],
              "saved current Arena evidence identity differs")
        current[row[0]] = evidence
    ledger._current = current
    ledger._history = evidence_history
    encode_detached_arena_perception_ledger(
        ledger, observer_id=observer_id, entity_ids=entity_ids,
        visible_entity_ids=visible_entity_ids, boundary=boundary, time=time)
    return ledger
