"""Deterministic authored facts for the R75 free-Object Pull Arena exercise.

The explicit fixture geometry belongs to this Encounter only. It is not inferred
from generated Being dimensions and does not define general character anatomy.
"""

from dataclasses import replace

from arena_ground_objects import ArenaGroundObject
from arena_hex_map import HexAddress
from object import ObjectDefinition, ObjectInstance
from spatial.geometry import AxisAlignedBox, Sphere
from spatial.state import CartesianPosition


SCENARIO_ID = 'physical-pull-object-demo'
OBJECT_NAME = 'Heavy ground test stone'


def author_scenario(candidate):
    """Add a heavy, explicitly profiled ground Object near the player."""
    universe, encounter, layout = (candidate.universe, candidate.encounter,
                                   candidate.arena_map.layout)
    center = HexAddress(candidate.arena_map.width_cells // 2,
                        candidate.arena_map.height_cells // 2)
    player, opponent = candidate.participants[:2]
    player_being = player.native.being
    opponent_being = opponent.native.being
    origin = layout.center_position(center)
    player_being.set_position(origin)
    player_being.set_geometry(AxisAlignedBox(.4, .4, 1.7))
    player_being.current.tags['universe.arena.pull_scenario'] = {
        'scenario_id': SCENARIO_ID, 'role': 'player'}

    # Keep the second Being away from the player's explicit Object-contact
    # lane, while retaining its own encounter-authored path geometry.
    opponent_address = HexAddress(max(0, center.column - 2), center.row)
    opponent_position = layout.center_position(opponent_address)
    opponent_being.set_position(opponent_position)
    opponent_being.set_geometry(AxisAlignedBox(.4, .4, 1.7))
    opponent_being.current.tags['universe.arena.pull_scenario'] = {
        'scenario_id': SCENARIO_ID, 'role': 'opponent'}
    participants = list(candidate.participants)
    participants[0] = replace(player, placement=replace(player.placement,
        column=center.column, row=center.row, position=origin))
    participants[1] = replace(opponent, placement=replace(opponent.placement,
        column=opponent_address.column, row=opponent_address.row,
        position=opponent_position))

    object_position = CartesianPosition(origin.x + .60, origin.y, origin.z)
    object_cell = layout.cell_at_position(object_position)
    if object_cell is None:
        raise ValueError('authored heavy Object lies outside the Arena map')
    rock = ObjectInstance(ObjectDefinition(
        'Heavy test stone', .2, .2, .2, 500, 1, 1, 100,
        tags={
            'universe.arena.pull_scenario': {
                'scenario_id': SCENARIO_ID, 'role': 'free-object'},
            'pull_profile': {
                'gravity_m_s2': 10.0,
                'static_friction': .05,
                'kinetic_friction': .03,
                'rolling_resistance': .05,
                'rolling': False,
            },
        }), name=OBJECT_NAME)
    rock.set_position(object_position)
    rock.set_geometry(Sphere(.12))
    universe.add_object(rock)
    encounter.add_object(rock.id)
    ground = ArenaGroundObject(SCENARIO_ID + ':stone', rock.id, 'object',
        'Heavy test stone', 'authored-r75-pull-object', object_cell.column,
        object_cell.row, object_position)
    return replace(candidate, participants=tuple(participants),
        ground_objects=tuple(candidate.ground_objects) + (ground,),
        ground_item_bindings=tuple(candidate.ground_item_bindings)
            + ((ground.source_item_id, ground.native_object_id),))


def validate_scenario(universe, encounter):
    """Validate authored identity, ground location, explicit shapes and profile."""
    from being import BeingInstance
    from object import ObjectInstance

    objects = universe.object_registry.object_instances
    tagged_beings = [(row, row.current.tags.get('universe.arena.pull_scenario'))
        for row in objects.values() if type(row) is BeingInstance]
    tagged_beings = [(row, tag) for row, tag in tagged_beings
        if type(tag) is dict and tag.get('scenario_id') == SCENARIO_ID]
    tagged_rocks = [(row, row.current.tags.get('universe.arena.pull_scenario'))
        for row in objects.values() if type(row) is ObjectInstance]
    tagged_rocks = [(row, tag) for row, tag in tagged_rocks
        if type(tag) is dict and tag.get('scenario_id') == SCENARIO_ID]
    roles = {tag.get('role'): row for row, tag in tagged_beings}
    if (len(tagged_beings) != 2 or set(roles) != {'player', 'opponent'}
            or any(type(row.geometry) is not AxisAlignedBox
                   or row.id not in encounter.being_list
                   for row in roles.values())
            or len(tagged_rocks) != 1):
        return False
    rock, rock_tag = tagged_rocks[0]
    profile = rock.current.tags.get('pull_profile')
    return (rock_tag.get('role') == 'free-object'
        and rock.id in encounter.non_being_object_list
        and rock.parent_container_id is None and rock.get_position() is not None
        and type(rock.geometry) is Sphere
        and rock.current.weight == 500
        and type(profile) is dict
        and profile == {'gravity_m_s2': 10.0, 'static_friction': .05,
            'kinetic_friction': .03, 'rolling_resistance': .05, 'rolling': False})
