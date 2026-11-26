"""Authored starting profile for a lawful native projectile/Deflect scenario.

The scenario supplies a generated, able, kneeling player with the adopted
nonzero Unarmed prerequisite and an opponent with one native, held Dagger. The
ordinary Arena controller schedules an actual Throw Action; it does not author
a flight or outcome.
"""

SCENARIO_ID = "physical-projectile-deflect-demo"
SOURCE_TAG = "universe.arena_authored_deflect_source"
WEAPON_SOURCE_TAG = "universe.arena_authored_deflect_weapon_source"


class ArenaDeflectScenarioRefusal(ValueError):
    """The generated Arena candidate cannot support the authored profile."""


def author_scenario(candidate):
    from being import BeingInstance
    from arena_perception import initialize_arena_perception

    players = [row.native.being for row in candidate.participants
               if row.role == "player_controlled"]
    if len(players) != 1 or type(players[0]) is not BeingInstance:
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice requires one generated player Being")
    player = players[0]
    body = player.current.body_parts
    if (player.current.hit_points <= 0 or player.is_helpless()
            or player.possessions or player.weapons or player.current.armor_id
            or type(body) is not dict
            or not any(body.get(hand) is None
                       for hand in ("left hand", "right hand"))):
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice requires an able, unequipped player with a free hand")
    skills = player.current.skills
    skill_dictionary = candidate.universe.library.skill_dictionary
    current = skills.get_skill_level("unarmed combat") or 0
    if current < 1:
        skills.set_skill_level(skill_dictionary, "unarmed combat", 1)
    if skills.get_skill_level("unarmed combat") < 1:
        raise ArenaDeflectScenarioRefusal(
            "native skill dictionary cannot author the Unarmed prerequisite")
    player.set_posture("kneeling")
    player.current.tags[SOURCE_TAG] = {
        "scenario_id": SCENARIO_ID,
        "being_id": player.id,
        "skill_name": "unarmed combat",
        "skill_level": skills.get_skill_level("unarmed combat"),
        "posture": "kneeling",
    }
    opponents = [row.native.being for row in candidate.participants
                 if row.role != "player_controlled"]
    if len(opponents) != 1 or type(opponents[0]) is not BeingInstance:
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice requires one generated opposing Being")
    opponent = opponents[0]
    if (opponent.get_hit_points() <= 0 or opponent.is_helpless()
            or opponent.current.armor_id is not None):
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice opponent must be able to throw without armor")
    # The Dagger thrower is also an explicit, supported possible second
    # collision after a successful return Deflect. These fixture facts are
    # authored here; they are not inferred from generated anatomy.
    from spatial.geometry import Sphere
    from projectile_physics import COLLISION_PROFILE_TAG
    opponent.set_geometry(Sphere(.5))
    opponent.current.tags[COLLISION_PROFILE_TAG] = "arrow_soft_tissue_030m"
    # Wide maps provide a deliberately reproducible incoming flight. The
    # generated participants and weapon remain native; only their lawful
    # starting positions are authored, then observer evidence is refreshed.
    if candidate.arena_map.width_cells >= 30:
        layout = candidate.arena_map.layout
        from arena_hex_map import HexAddress
        player_position = layout.center_position(HexAddress(27, 1))
        opponent_position = layout.center_position(HexAddress(1, 1))
        if (layout.cell_at_position(player_position) is None
                or layout.cell_at_position(opponent_position) is None):
            raise ArenaDeflectScenarioRefusal(
                "wide-map Deflect practice positions fall outside the Arena")
        player.set_position(player_position)
        opponent.set_position(opponent_position)
    dagger_id = candidate.encounter.make_weapon(
        "Dagger", "Arena Deflect practice · native Dagger")
    from weapon import WeaponInstance
    dagger = candidate.universe.get_object_by_id(dagger_id)
    if type(dagger) is not WeaponInstance or dagger.current.obj_type != "Dagger":
        raise ArenaDeflectScenarioRefusal(
            "native practice Dagger construction returned an unexpected type")
    dagger.current.tags[WEAPON_SOURCE_TAG] = {
        "scenario_id": SCENARIO_ID, "owner_id": opponent.id}
    opponent.add_possession(dagger_id)
    opponent.weapons.append(dagger_id)
    opponent.set_body_part_holds_object("right hand", dagger_id)
    dagger.parent_container_id = opponent.id
    candidate.encounter.add_object(dagger_id)
    ledger = object.__getattribute__(player, "__dict__").get(
        "_arena_perception_ledger")
    from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger
    if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != player.id:
        raise ArenaDeflectScenarioRefusal(
            "player-owned observation ledger is unavailable")
    evidence = ArenaPerceptionEvidence(player.id, dagger_id, "object",
        dagger.name, "Dagger", None, "carried", 0,
        float(candidate.encounter.time), owner_id=opponent.id,
        equipment_status="held in right hand")
    ledger._current[dagger_id] = evidence
    ledger._history.append(evidence)
    candidate.encounter.awareness[player.id].add(dagger_id)
    if candidate.arena_map.width_cells >= 30:
        initialize_arena_perception(candidate.encounter)
    return {"player_id": player.id, "unarmed_skill": 1,
            "opponent_id": opponent.id, "opponent_weapon_id": dagger_id,
            "free_hands": tuple(hand for hand in ("left hand", "right hand")
                                 if body.get(hand) is None)}


def weapon_source(item):
    from weapon import WeaponInstance
    if type(item) is not WeaponInstance or type(item.current.tags) is not dict:
        return None
    row = item.current.tags.get(WEAPON_SOURCE_TAG)
    if row is None:
        return None
    if (type(row) is not dict
            or set(row) != {"scenario_id", "owner_id"}
            or row.get("scenario_id") != SCENARIO_ID
            or type(row.get("owner_id")) is not str or not row["owner_id"]
            or item.current.obj_type != "Dagger"):
        raise ArenaDeflectScenarioRefusal(
            "authored Deflect practice weapon provenance is malformed")
    return dict(row)


def scenario_source(being):
    from being import BeingInstance
    if type(being) is not BeingInstance or type(being.current.tags) is not dict:
        return None
    row = being.current.tags.get(SOURCE_TAG)
    if row is None:
        return None
    if (type(row) is not dict
            or set(row) != {"scenario_id", "being_id", "skill_name", "skill_level", "posture"}
            or row.get("scenario_id") != SCENARIO_ID
            or row.get("being_id") != being.id
            or row.get("skill_name") != "unarmed combat"
            or type(row.get("skill_level")) is not int or row["skill_level"] < 1
            or row.get("posture") != "kneeling" or being.posture != "kneeling"
            or (being.current.skills.get_skill_level("unarmed combat") or 0)
                < row["skill_level"]):
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice provenance disagrees with native skill state")
    return dict(row)
