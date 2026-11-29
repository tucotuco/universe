"""Deterministic lawful setup for an ordinary two-person Rope tug exercise."""

from dataclasses import replace

from arena_ground_objects import ArenaGroundObject
from arena_hex_map import HexAddress
from object import ObjectDefinition, ObjectInstance
from spatial.geometry import AxisAlignedBox
from spatial.state import CartesianPosition


SCENARIO_ID = 'physical-rope-tug-demo'
OBJECT_NAME = 'Rope tug line'
ROPE_LENGTH_M = 1.2


def author_scenario(candidate):
    """Position two ordinary generated Beings at opposite ends of a ground Rope."""
    universe, encounter, layout = (candidate.universe, candidate.encounter,
                                   candidate.arena_map.layout)
    if len(candidate.participants) != 2:
        raise ValueError('Rope tug scenario requires exactly two generated Beings')
    center = HexAddress(candidate.arena_map.width_cells // 2,
                        candidate.arena_map.height_cells // 2)
    player, opponent = candidate.participants
    base = layout.center_position(center)
    positions = (CartesianPosition(base.x - .6, base.y, base.z),
                 CartesianPosition(base.x + .6, base.y, base.z))
    participants = []
    for role, participant, position, facing in zip(('player', 'opponent'),
                                            (player, opponent), positions, (0, 6)):
        cell = layout.cell_at_position(position)
        if cell is None:
            raise ValueError('Rope tug participant lies outside the Arena map')
        being = participant.native.being
        being.set_position(position)
        being.set_geometry(AxisAlignedBox(.4, .4, 1.7))
        being.hex_facing = facing
        being.current.tags['universe.arena.rope_tug'] = {
            'scenario_id': SCENARIO_ID, 'role': role}
        participants.append(replace(participant, placement=replace(
            participant.placement, column=cell.column, row=cell.row,
            position=position)))

    rope_position = base
    cell = layout.cell_at_position(rope_position)
    if cell is None:
        raise ValueError('authored Rope lies outside the Arena map')
    rope = ObjectInstance(ObjectDefinition(
        OBJECT_NAME, ROPE_LENGTH_M / .0254, .4, .4, .05, 1, 1, 100,
        tags={
            'universe.arena.rope_tug': {
                'scenario_id': SCENARIO_ID, 'role': 'rope'},
            'rope_length_m': ROPE_LENGTH_M,
            'rope_tensile_strength_n': 1000.0,
            'pull_profile': {
                'gravity_m_s2': 10.0,
                'static_friction': .05,
                'kinetic_friction': .03,
                'rolling_resistance': .05,
                'rolling': False,
            },
        }), name=OBJECT_NAME)
    rope.set_position(rope_position)
    rope.set_geometry(AxisAlignedBox(ROPE_LENGTH_M, .02, .02))
    universe.add_object(rope)
    encounter.add_object(rope.id)
    ground = ArenaGroundObject(SCENARIO_ID + ':rope', rope.id, 'object',
        OBJECT_NAME, 'authored-r76-rope-tug', cell.column, cell.row,
        rope_position)
    return replace(candidate, participants=tuple(participants),
        ground_objects=tuple(candidate.ground_objects) + (ground,),
        ground_item_bindings=tuple(candidate.ground_item_bindings)
            + ((ground.source_item_id, ground.native_object_id),))


def validate_scenario(universe, encounter):
    from being import BeingInstance
    from object import ObjectInstance

    beings = []
    ropes = []
    for obj in universe.object_registry.object_instances.values():
        if type(obj) is BeingInstance:
            tag = obj.current.tags.get('universe.arena.rope_tug')
            if type(tag) is dict and tag.get('scenario_id') == SCENARIO_ID:
                beings.append((obj, tag))
        elif type(obj) is ObjectInstance:
            tag = obj.current.tags.get('universe.arena.rope_tug')
            if type(tag) is dict and tag.get('scenario_id') == SCENARIO_ID:
                ropes.append((obj, tag))
    roles = {tag.get('role'): obj for obj, tag in beings}
    if (len(beings) != 2 or set(roles) != {'player', 'opponent'}
            or any(obj.id not in encounter.being_list
                   or type(obj.geometry) is not AxisAlignedBox for obj in roles.values())
            or len(ropes) != 1):
        return False
    rope, tag = ropes[0]
    return (tag.get('role') == 'rope' and rope.id in encounter.non_being_object_list
        and rope.parent_container_id is None and rope.get_position() is not None
        and type(rope.geometry) is AxisAlignedBox
        and abs(float(rope.current.weight) - .05) < 1e-9
        and rope.current.tags.get('rope_length_m') == ROPE_LENGTH_M
        and rope.current.tags.get('rope_tensile_strength_n') == 1000.0)
