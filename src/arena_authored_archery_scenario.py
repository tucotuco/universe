"""Authored, user-accessible starting equipment for physical-archery Arena.

These scenarios supply native, owned equipment identities before the Arena is
published. They do not change launcher profiles or imply adopted archery rules.
"""

from __future__ import annotations

from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger


SCENARIO_IDS = {
    "physical-archery-shortbow": ("Shortbow", "Arrow (war)"),
    "physical-archery-light-crossbow": ("Light crossbow", "Bolt, light crossbow"),
    "physical-archery-repeating-crossbow": ("Repeating crossbow", "Bolt, repeating crossbow"),
}
SCENARIO_SOURCE_TAG = "universe.arena_authored_archery_source"
AMMUNITION_COUNT = 6


class ArenaArcheryScenarioRefusal(ValueError):
    """Invalid or inapplicable physical-archery Arena loadout."""


def author_scenario(candidate, scenario_id):
    """Equip one held native launcher and six distinct compatible missiles."""
    from being import BeingInstance
    from weapon import WeaponInstance
    from arena_ground_objects import ArenaGroundObject
    from arena_hex_map import (encounter_map_descriptor,
        layout_from_encounter_map, terminal_surfaces_from_encounter_map)
    from spatial.state import SpatialState
    from measured_values import truncate_position

    if scenario_id not in SCENARIO_IDS:
        raise ArenaArcheryScenarioRefusal("unsupported authored archery loadout")
    layout = layout_from_encounter_map(candidate.encounter.map)
    if layout is None:
        raise ArenaArcheryScenarioRefusal("archery scenario requires an authored Encounter footprint")
    prior_surfaces = terminal_surfaces_from_encounter_map(candidate.encounter.map)
    surface_id = "terminal-surface/arena-floor"
    if any(identity == surface_id for identity, _center, _size in prior_surfaces):
        raise ArenaArcheryScenarioRefusal("archery terminal surface identity is already authored")
    points = []
    for address in layout.addresses():
        center = layout.center_position(address)
        points.extend((center.x + dx, center.y + dy)
            for dx, dy in layout.vertex_offsets_meters)
    min_x, max_x = min(point[0] for point in points), max(point[0] for point in points)
    min_y, max_y = min(point[1] for point in points), max(point[1] for point in points)
    # The scenario explicitly contributes a finite box slab whose top is at
    # z=0. The display hexes alone never imply physical ground geometry.
    surface = {"surface_id": surface_id, "shape": "box",
        "center_m": ((min_x + max_x) / 2, (min_y + max_y) / 2, -0.05),
        "size_m": (max_x - min_x, max_y - min_y, 0.1)}
    candidate.encounter.map = encounter_map_descriptor(layout,
        terminal_surfaces=tuple({"surface_id": identity, "shape": "box",
            "center_m": center, "size_m": size}
            for identity, center, size in prior_surfaces) + (surface,))
    players = [row.native.being for row in candidate.participants
               if row.role == "player_controlled"]
    if len(players) != 1 or type(players[0]) is not BeingInstance:
        raise ArenaArcheryScenarioRefusal("archery loadout requires one player-controlled Being")
    player = players[0]
    targets = [row.native.being for row in candidate.participants
               if row.role != "player_controlled"]
    if len(targets) == 1 and type(targets[0]) is BeingInstance:
        from archery_features import define_archery_feature
        target = targets[0]
        # This is an authored practice target, not inferred anatomy. Use a
        # stable world-space placement so the selectable feature exists even
        # when the generated Being has no represented stature.
        define_archery_feature(target, "practice_marker",
            offset_m=(0.0, 0.0, 1.0), radius_m=.25,
            observer_ids=(player.id,))
    body = player.current.body_parts
    if (player.current.hit_points <= 0 or player.is_helpless()
            or player.possessions or player.weapons or player.current.armor_id
            or type(body) is not dict or body.get("right hand") is not None):
        raise ArenaArcheryScenarioRefusal(
            "authored archery loadout requires an able unequipped player and a free right hand")
    ledger = object.__getattribute__(player, "__dict__").get("_arena_perception_ledger")
    if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
        raise ArenaArcheryScenarioRefusal("player-owned observer ledger is unavailable")

    launcher_type, ammunition_type = SCENARIO_IDS[scenario_id]
    ammunition_count = 12 if scenario_id == "physical-archery-repeating-crossbow" else AMMUNITION_COUNT
    launcher_id = candidate.encounter.make_weapon(launcher_type,
        f"Arena archery · {launcher_type}")
    launcher = candidate.universe.get_object_by_id(launcher_id)
    if type(launcher) is not WeaponInstance or launcher.current.obj_type != launcher_type:
        raise ArenaArcheryScenarioRefusal("native launcher construction returned an unexpected type")
    if launcher.parent_container_id is not None or launcher.get_position() is not None:
        raise ArenaArcheryScenarioRefusal("native launcher already has conflicting custody")
    launcher.current.tags[SCENARIO_SOURCE_TAG] = {
        "scenario_id": scenario_id, "owner_id": player.id, "role": "launcher"}
    player.add_possession(launcher_id)
    launcher.parent_container_id = player.id
    player.weapons.append(launcher_id)
    player.set_body_part_holds_object("right hand", launcher_id)

    evidence = [ArenaPerceptionEvidence(player.id, launcher_id, "object",
        launcher.name, launcher_type, None, "carried", 0,
        float(candidate.encounter.time), owner_id=player.id,
        equipment_status="held in right hand")]
    ammunition_ids = []
    for index in range(ammunition_count):
        ammunition_id = candidate.encounter.make_object(ammunition_type,
            f"Arena archery · {ammunition_type} {index + 1}")
        ammunition = candidate.universe.get_object_by_id(ammunition_id)
        if ammunition is None or ammunition.current.obj_type != ammunition_type:
            raise ArenaArcheryScenarioRefusal("native ammunition construction returned an unexpected type")
        if ammunition.parent_container_id is not None or ammunition.get_position() is not None:
            raise ArenaArcheryScenarioRefusal("native ammunition already has conflicting custody")
        ammunition.current.tags[SCENARIO_SOURCE_TAG] = {
            "scenario_id": scenario_id, "owner_id": player.id,
            "role": "ammunition", "ordinal": index}
        ammunition_ids.append(ammunition_id)

    ground_objects = []
    occupied_cells = {layout.cell_at_position(row.native.being.get_position())
        for row in candidate.participants}
    player_cell = layout.cell_at_position(player.get_position())
    spare_cell = next((cell for cell in layout.neighbors(player_cell)
        if layout.contains(cell) and cell not in occupied_cells), None)
    if spare_cell is None:
        raise ArenaArcheryScenarioRefusal("Arena footprint has no adjacent cell for spare ammunition")
    for index, ammunition_id in enumerate(ammunition_ids):
        ammunition = candidate.universe.get_object_by_id(ammunition_id)
        magazine_owned = (scenario_id == "physical-archery-repeating-crossbow" and index < 6)
        in_hand = index == 0 and not magazine_owned
        if in_hand:
            player.add_possession(ammunition_id)
            ammunition.parent_container_id = player.id
            player.set_body_part_holds_object("left hand", ammunition_id)
            owner_id, equipment_status = player.id, "held in left hand"
            present_state, position = "carried", None
        elif magazine_owned:
            ammunition.parent_container_id = launcher.id
            owner_id, equipment_status = player.id, "loaded"
            present_state, position = "carried", None
        else:
            address = spare_cell
            position = truncate_position(layout.center_position(address, z=0.0))
            ammunition.set_spatial_state(SpatialState(position))
            owner_id, equipment_status, present_state = None, None, "ground"
            ground_objects.append(ArenaGroundObject(
                f"{scenario_id}:ammunition:{index}", ammunition_id, "object",
                ammunition_type, "arena-authored-archery.v1", address.column,
                address.row, position))
        evidence.append(ArenaPerceptionEvidence(player.id, ammunition_id,
            "object", ammunition.name, ammunition_type, position, present_state, 0,
            float(candidate.encounter.time), owner_id=owner_id,
            equipment_status=equipment_status))

    for row in evidence:
        ledger._current[row.entity_id] = row
        ledger._history.append(row)
        candidate.encounter.awareness[player.id].add(row.entity_id)
    candidate.encounter.add_object(launcher_id)
    for ammunition_id in ammunition_ids:
        candidate.encounter.add_object(ammunition_id)

    if scenario_id == "physical-archery-repeating-crossbow":
        from weapon import NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG
        launcher.current.tags[NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG] = {
            "owner_id": player.id, "ammunition_ids": tuple(ammunition_ids[:6]),
            "loaded_at": int(candidate.encounter.time), "reload_action_id": None}
    if (launcher_id not in player.possessions or launcher_id not in player.weapons
            or body.get("right hand") != launcher_id
            or body.get("left hand") != (None if scenario_id == "physical-archery-repeating-crossbow"
                                          else ammunition_ids[0])
            or len(set(ammunition_ids)) != ammunition_count
            or any(candidate.universe.get_object_by_id(identity).parent_container_id not in
                   (player.id, launcher.id, None) for identity in ammunition_ids)
            or any(candidate.universe.get_object_by_id(identity).parent_container_id is None
                   and candidate.universe.get_object_by_id(identity).get_position() is None
                   for identity in ammunition_ids)):
        raise ArenaArcheryScenarioRefusal("archery loadout identity or custody validation failed")
    return {"launcher_id": launcher_id,
            "ammunition_ids": tuple(ammunition_ids),
            "launcher_type": launcher_type,
            "ammunition_type": ammunition_type,
            "ground_objects": tuple(ground_objects)}


def scenario_source(item):
    """Validate and return authored loadout provenance attached to one native Object."""
    from object import ObjectInstance
    from weapon import WeaponInstance
    if type(item) not in (ObjectInstance, WeaponInstance) or type(item.current.tags) is not dict:
        return None
    row = item.current.tags.get(SCENARIO_SOURCE_TAG)
    if row is None:
        return None
    if (type(row) is not dict
            or set(row) not in ({"scenario_id", "owner_id", "role"},
                                {"scenario_id", "owner_id", "role", "ordinal"})
            or row.get("scenario_id") not in SCENARIO_IDS
            or type(row.get("owner_id")) is not str or not row["owner_id"]
            or row.get("role") not in ("launcher", "ammunition")
            or (row["role"] == "launcher" and "ordinal" in row)
            or (row["role"] == "ammunition" and
                (type(row.get("ordinal")) is not int
                 or not 0 <= row["ordinal"] <
                    (12 if row.get("scenario_id") == "physical-archery-repeating-crossbow"
                     else AMMUNITION_COUNT)))):
        raise ArenaArcheryScenarioRefusal("archery scenario source tag is malformed")
    launcher_type, ammunition_type = SCENARIO_IDS[row["scenario_id"]]
    expected = launcher_type if row["role"] == "launcher" else ammunition_type
    if item.current.obj_type != expected:
        raise ArenaArcheryScenarioRefusal("archery scenario provenance disagrees with native item type")
    return dict(row)
