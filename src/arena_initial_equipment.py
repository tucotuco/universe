"""Universe-owned deterministic Arena starting-kit realization.

NPC Generator possession strings remain in the immutable source record. This
module realizes the Arena's separate ordinary kit from local native Object
definitions and records that origin explicitly.
"""
from __future__ import annotations

import copy
import hashlib
import json

from armor import ArmorDefinition, ArmorInstance
from being import BeingInstance
from weapon import WeaponDefinition, WeaponInstance


POLICY_ID = "universe-arena-initial-kit/1"
CATALOG_ID = "universe-native-arena-equipment/1"
ANATOMY_ID = "universe-native-arena-anatomy/1"
ARMOR_POLICY_TIERS = ("Leather armor", "Studded leather armor", "Ring mail")
_EQUIPMENT_FIELDS = {"policy", "being_id", "equipment_seed", "catalog", "anatomy",
                     "policy_snapshot", "specification", "object_ids"}


class ArenaInitialEquipmentRefusal(ValueError):
    """The bounded ordinary Arena kit cannot be represented natively."""


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _typed_armor_preference(native, universe):
    profile = native.being._arena_initial_profile
    allocations = profile["class_allocations"]
    highest = max((row["level"] for row in allocations), default=0)
    strength = native.being.current.STR()
    # This is the Universe Arena kit policy, not a Generator equipment fact.
    tier = min(2, int(highest >= 2) + int(strength >= 16))
    key = ARMOR_POLICY_TIERS[tier]
    definition = universe.library.armor_dictionary.get_object_definition(key)
    if (not isinstance(definition, ArmorDefinition) or definition.obj_type != key
            or definition.is_magical is not False or type(definition.weight) is not int
            or definition.weight <= 0):
        raise ArenaInitialEquipmentRefusal(
            f"Universe Arena kit armor {key!r} has no supported ordinary native definition")
    return key


def build_arena_ready_inputs(native, universe, api=None, equipment_seed=None):
    """Build Universe-authored inputs for the small deterministic Arena kit."""
    being = native.being
    if type(being) is not BeingInstance or type(being.current.body_parts) is not dict:
        raise ArenaInitialEquipmentRefusal("Arena kit requires a native Being with represented anatomy")
    hands = [name for name in ("right hand", "left hand")
             if name in being.current.body_parts and being.current.body_parts[name] is None]
    if not hands:
        raise ArenaInitialEquipmentRefusal("generated Being has no represented free native hand")
    if being.current.armor_id is not None:
        raise ArenaInitialEquipmentRefusal("generated Being has no free native armor slot")
    weapon_key = "Dagger"
    weapon = universe.library.weapon_dictionary.get_object_definition(weapon_key)
    if (not isinstance(weapon, WeaponDefinition) or weapon.obj_type != weapon_key
            or weapon.is_magical is not False or type(weapon.weight) is not int or weapon.weight <= 0):
        raise ArenaInitialEquipmentRefusal("Universe Arena kit Dagger has no supported native definition")
    armor_key = _typed_armor_preference(native, universe)
    if type(equipment_seed) is not int or equipment_seed < 0:
        raise ArenaInitialEquipmentRefusal("Universe Arena kit seed must be a nonnegative integer")
    catalog = {
        "format": "universe-arena-equipment-catalog", "schema_version": 1,
        "catalog_id": CATALOG_ID, "catalog_version": "1",
        "items": [
            {"native_type_key": weapon_key, "category": "weapon", "hands_required": 1},
            {"native_type_key": armor_key, "category": "armor"},
        ],
    }
    anatomy = {
        "format": "universe-arena-anatomy", "schema_version": 1,
        "anatomy_id": ANATOMY_ID, "anatomy_version": "1",
        "hands": hands, "worn_slots": ["armor_id"], "carry_locations": [],
    }
    policy = {
        "format": "universe-arena-initial-kit-policy", "schema_version": 1,
        "policy_id": POLICY_ID, "policy_version": "1",
        "weapon": weapon_key,
        "armor_selection": "bounded class-level and Strength tier from initial generated facts",
        "unworn_surplus_armor": "not materialized",
    }
    profile = being._arena_initial_profile
    specification = {
        "format": "universe-arena-initial-equipment", "schema_version": 1,
        "origin": "universe-arena-policy",
        "being": {"being_id": being.id, "source_record_sha256": native.source_sha256,
                  "starting_experience": profile["initial_total_experience"]},
        "equipment": {
            "equipment_seed": equipment_seed,
            "policy": {"policy_id": POLICY_ID, "policy_version": "1",
                        "sha256": _digest(policy)},
            "catalog": {"catalog_id": CATALOG_ID, "catalog_version": "1",
                        "sha256": _digest(catalog)},
            "anatomy": {**anatomy, "sha256": _digest(anatomy)},
            "units": [
                {"equipment_id": "arena-primary-dagger", "native_type_key": weapon_key,
                 "category": "weapon", "quantity": 1, "mechanics": None,
                 "ordinary": True, "magical": False,
                 "owner": {"being_id": being.id}, "possession": "owned",
                 "placement": {"kind": "held", "hands": [hands[0]]}, "readied": True},
                {"equipment_id": "arena-worn-armor", "native_type_key": armor_key,
                 "category": "armor", "quantity": 1, "mechanics": None,
                 "ordinary": True, "magical": False,
                 "owner": {"being_id": being.id}, "possession": "owned",
                 "placement": {"kind": "worn", "slot": "armor_id"}, "readied": False},
            ],
        },
    }
    return {"equipment_seed": equipment_seed, "catalog": catalog, "anatomy": anatomy,
            "policy_snapshot": policy, "specification": specification}


def _equipment_objects(native, universe, ready):
    being = native.being
    spec = ready["specification"]
    if (type(spec) is not dict or spec.get("format") != "universe-arena-initial-equipment"
            or spec.get("schema_version") != 1 or spec.get("origin") != "universe-arena-policy"
            or spec.get("being") != {"being_id": being.id,
                "source_record_sha256": native.source_sha256,
                "starting_experience": being._arena_initial_profile["initial_total_experience"]}):
        raise ArenaInitialEquipmentRefusal("Universe Arena kit source identity is invalid")
    units = spec["equipment"].get("units")
    if type(units) is not list or len(units) != 2:
        raise ArenaInitialEquipmentRefusal("Universe Arena kit must contain its bounded weapon and worn armor")
    catalog = {row["native_type_key"]: row for row in ready["catalog"]["items"]}
    objects, object_ids = [], {}
    for unit in units:
        key, category, placement = unit["native_type_key"], unit["category"], unit["placement"]
        if (unit["quantity"] != 1 or unit["mechanics"] is not None
                or unit["ordinary"] is not True or unit["magical"] is not False
                or unit["owner"] != {"being_id": being.id} or unit["possession"] != "owned"):
            raise ArenaInitialEquipmentRefusal("Universe Arena kit unit has malformed ownership or traits")
        if category == "weapon":
            definition = universe.library.weapon_dictionary.get_object_definition(key)
            if (not isinstance(definition, WeaponDefinition) or definition.is_magical is not False
                    or unit["readied"] is not True or placement.get("kind") != "held"
                    or type(placement.get("hands")) is not list or len(placement["hands"]) != 1
                    or placement["hands"][0] not in being.current.body_parts
                    or being.current.body_parts[placement["hands"][0]] is not None
                    or catalog.get(key, {}).get("hands_required") != 1):
                raise ArenaInitialEquipmentRefusal("Universe Arena kit weapon has no lawful free-hand mapping")
            obj = WeaponInstance(definition, key)
        elif category == "armor":
            definition = universe.library.armor_dictionary.get_object_definition(key)
            if (not isinstance(definition, ArmorDefinition) or definition.is_magical is not False
                    or unit["readied"] is not False or placement.get("kind") != "worn"
                    or placement.get("slot") != "armor_id" or being.current.armor_id is not None):
                raise ArenaInitialEquipmentRefusal("Universe Arena kit armor has no lawful worn-slot mapping")
            obj = ArmorInstance(definition, key)
        else:
            raise ArenaInitialEquipmentRefusal(f"Universe Arena kit category {category!r} is unsupported")
        objects.append((unit, obj))
        object_ids[unit["equipment_id"]] = obj.id
    if len(set(object_ids.values())) != len(objects) or any(
            universe.get_object_by_id(identity) is not None for identity in object_ids.values()):
        raise ArenaInitialEquipmentRefusal("Universe Arena kit Object identities collided")
    return objects, object_ids


def equip_generated_being(native, universe, encounter):
    """Apply the Arena-specific ordinary kit without mutating Generator facts."""
    being = native.being
    seed = native.generator_run["request"]["seed"]
    ready = build_arena_ready_inputs(native, universe, equipment_seed=seed)
    objects, object_ids = _equipment_objects(native, universe, ready)
    for unit, obj in objects:
        obj.parent_container_id = being.id
        universe.add_object(obj)
        encounter.add_object(obj.id)
        being.add_possession(obj.id)
        placement = unit["placement"]
        if placement["kind"] == "held":
            being.weapons.append(obj.id)
            being.set_body_part_holds_object(placement["hands"][0], obj.id)
        else:
            being.set_armor_id(obj.id)
    return {
        "policy": POLICY_ID, "being_id": being.id,
        "equipment_seed": seed,
        "catalog": copy.deepcopy(ready["catalog"]),
        "anatomy": copy.deepcopy(ready["anatomy"]),
        "policy_snapshot": copy.deepcopy(ready["policy_snapshot"]),
        "specification": copy.deepcopy(ready["specification"]),
        "object_ids": object_ids,
    }


def validate_saved_equipment_row(row, being, source_record_bytes, universe, encounter=None):
    """Validate Arena-owned initial equipment, identity and receipt-backed custody."""
    if type(row) is not dict or set(row) != _EQUIPMENT_FIELDS:
        raise ValueError("initial Universe Arena kit has an unsupported field set")
    if row["policy"] != POLICY_ID or row["being_id"] != being.id:
        raise ValueError("initial Universe Arena kit identity/policy mismatch")
    seed = row["equipment_seed"]
    if type(seed) is not int or seed < 0:
        raise ValueError("initial Universe Arena kit seed is malformed")
    from npcgen_arena_adapter import validate_arena_initial_profile, validate_npcgen_source_record
    validate_npcgen_source_record(source_record_bytes)
    profile = object.__getattribute__(being, "__dict__").get("_arena_initial_profile")
    validate_arena_initial_profile(profile, source_record_bytes)
    spec = row["specification"]
    if (type(spec) is not dict or spec.get("format") != "universe-arena-initial-equipment"
            or spec.get("schema_version") != 1 or spec.get("origin") != "universe-arena-policy"
            or spec.get("being") != {"being_id": being.id,
                "source_record_sha256": hashlib.sha256(source_record_bytes).hexdigest(),
                "starting_experience": profile["initial_total_experience"]}):
        raise ValueError("saved Arena kit does not preserve its Universe/source distinction")
    try:
        equipment = spec["equipment"]
        catalog, anatomy = row["catalog"], row["anatomy"]
        policy = row["policy_snapshot"]
        if (type(equipment) is not dict or equipment["equipment_seed"] != seed
                or equipment["policy"] != {"policy_id": POLICY_ID, "policy_version": "1",
                                            "sha256": _digest(policy)}
                or equipment["catalog"] != {"catalog_id": CATALOG_ID, "catalog_version": "1",
                                             "sha256": _digest(catalog)}
                or {key: equipment["anatomy"].get(key) for key in anatomy} != anatomy
                or equipment["anatomy"].get("sha256") != _digest(anatomy)
                or policy.get("policy_id") != POLICY_ID):
            raise ValueError("Universe Arena kit policy/catalog/anatomy snapshots do not match")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("saved Universe Arena kit snapshots are malformed") from exc
    units, mappings = equipment.get("units"), row["object_ids"]
    if (type(units) is not list or len(units) != 2 or type(mappings) is not dict
            or set(mappings) != {unit.get("equipment_id") for unit in units}
            or len(set(mappings.values())) != len(mappings)):
        raise ValueError("saved Universe Arena kit identity map is malformed")
    for unit in units:
        obj = universe.get_object_by_id(mappings[unit["equipment_id"]])
        placement = unit["placement"]
        if obj is None or obj.current.obj_type != unit["native_type_key"]:
            raise ValueError("saved Universe Arena kit source disagrees with native Object identity")
        if unit["category"] == "armor":
            if (type(obj) is not ArmorInstance or placement != {"kind": "worn", "slot": "armor_id"}
                    or being.current.armor_id != obj.id):
                raise ValueError("saved Arena armor differs from native worn custody")
            continue
        if type(obj) is not WeaponInstance or placement.get("kind") != "held":
            raise ValueError("saved Arena weapon differs from its typed kit declaration")
        if obj.parent_container_id == being.id:
            if (obj.get_position() is not None or obj.id not in being.possessions
                    or obj.id not in being.weapons
                    or any(being.current.body_parts.get(hand) != obj.id for hand in placement["hands"])):
                raise ValueError("saved Arena weapon differs from native hand custody")
            continue
        if encounter is None:
            raise ValueError("transferred Arena weapon needs its controlling Encounter receipt")
        from action_evaluation import ObjectGripEffect, DisarmTakeEffect
        inspection = encounter.inspect_committed()
        landing = next((receipt for receipt in inspection.disarm_landings
            if receipt.target_id == obj.id and receipt.owner_id == being.id), None)
        if (landing is not None and obj.parent_container_id is None and obj.get_position() is not None
                and obj.get_position().as_tuple() == landing.position):
            continue
        from action_evaluation import DropObjectEffect
        drop = next((identified.effect for receipt in inspection.actions.values()
            for identified in receipt.effects
            if type(identified.effect) is DropObjectEffect
            and identified.effect.target_id == obj.id
            and identified.effect.owner_id == being.id), None)
        drop_action = (None if drop is None else universe.get_event_by_id(
            drop.source_action_id))
        if (drop is not None and drop_action is not None
                and drop_action.event_type == "drop object"
                and drop_action.resolution is not None
                and drop_action.resolution.outcome == "success"
                and drop_action.actor_id == being.id
                and drop_action.target_id == obj.id
                and obj.parent_container_id is None
                and obj.get_position() is not None
                and obj.get_position().as_tuple() == drop.position
                and obj.id not in being.possessions
                and all(being.current.body_parts.get(hand) != obj.id
                        for hand in ("left hand", "right hand"))):
            continue
        take = next((effect.effect for receipt in inspection.actions.values() for effect in receipt.effects
            if type(effect.effect) is DisarmTakeEffect and effect.effect.target_id == obj.id
            and effect.effect.owner_id == being.id), None)
        owner = universe.get_object_by_id(obj.parent_container_id)
        if (take is not None and owner is not None and owner.id == take.actor_id
                and obj.id in owner.possessions and obj.id in owner.weapons
                and owner.current.body_parts.get(take.hand) == obj.id):
            continue
        transfers = []
        for history in object.__getattribute__(obj, "__dict__").get("_atomic_target_history", []):
            for identified in getattr(getattr(history, "state", None), "incoming", ()):
                effect = getattr(identified, "effect", None)
                if (type(effect) is ObjectGripEffect and effect.target_id == obj.id
                        and effect.operation == "transfer"):
                    action = universe.get_event_by_id(effect.source_action_id)
                    if (action is None or action.event_type != "wrest" or action.resolution is None
                            or action.resolution.outcome != "success" or action.actor_id != effect.actor_id
                            or action.target_id != obj.id):
                        raise ValueError("saved Object transfer lacks its committed native Wrest Action")
                    transfers.append((history.boundary, effect))
        transfers.sort(key=lambda item: item[0])
        if not transfers or transfers[0][1].holder_id != being.id:
            raise ValueError("initial Arena weapon custody changed without a receipt-backed Wrest")
        latest = transfers[-1][1]
        receiver = universe.get_object_by_id(obj.parent_container_id)
        if (receiver is None or receiver.id not in encounter.being_list
                or receiver.id != latest.actor_id or obj.get_position() is not None
                or obj.id not in receiver.possessions or obj.id not in receiver.weapons
                or receiver.current.body_parts.get(latest.actor_hand) != obj.id):
            raise ValueError("saved Wrest destination disagrees with native weapon custody")
    return True
