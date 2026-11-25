"""Authored starting profile for testing a lawful native Deflect Action.

The scenario does not create an attack, projectile, awareness fact, or result.
It supplies a generated, able player with the adopted nonzero Unarmed
prerequisite and leaves the Being unequipped so the native hand check decides
eligibility in the ordinary Arena route.
"""

SCENARIO_ID = "physical-projectile-deflect-demo"
SOURCE_TAG = "universe.arena_authored_deflect_source"


class ArenaDeflectScenarioRefusal(ValueError):
    """The generated Arena candidate cannot support the authored profile."""


def author_scenario(candidate):
    from being import BeingInstance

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
    player.current.tags[SOURCE_TAG] = {
        "scenario_id": SCENARIO_ID,
        "being_id": player.id,
        "skill_name": "unarmed combat",
        "skill_level": skills.get_skill_level("unarmed combat"),
    }
    return {"player_id": player.id, "unarmed_skill": 1,
            "free_hands": tuple(hand for hand in ("left hand", "right hand")
                                 if body.get(hand) is None)}


def scenario_source(being):
    from being import BeingInstance
    if type(being) is not BeingInstance or type(being.current.tags) is not dict:
        return None
    row = being.current.tags.get(SOURCE_TAG)
    if row is None:
        return None
    if (type(row) is not dict
            or set(row) != {"scenario_id", "being_id", "skill_name", "skill_level"}
            or row.get("scenario_id") != SCENARIO_ID
            or row.get("being_id") != being.id
            or row.get("skill_name") != "unarmed combat"
            or type(row.get("skill_level")) is not int or row["skill_level"] < 1
            or (being.current.skills.get_skill_level("unarmed combat") or 0)
                < row["skill_level"]):
        raise ArenaDeflectScenarioRefusal(
            "Deflect practice provenance disagrees with native skill state")
    return dict(row)
