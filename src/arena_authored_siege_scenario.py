"""Deterministic generated-Arena siege scenarios using R74 profiles."""

from dataclasses import replace
import math

from arena_initialization import (ArenaParticipant, ArenaPlacement,
    MAX_ATTEMPTS_PER_ROLE, _RETRYABLE_CODES, _seed)
from arena_ground_objects import ArenaGroundObject
from arena_hex_map import HexAddress
from object import ObjectDefinition, ObjectInstance
from spatial.geometry import AxisAlignedBox
from spatial.state import CartesianPosition
from weapon import WeaponInstance


SCENARIOS = {
    'physical-siege-light-catapult': 'Light catapult',
    'physical-siege-heavy-catapult': 'Heavy catapult',
    'physical-siege-trebuchet': 'Trebuchet',
    'physical-siege-heavy-catapult-bull-rush': 'Heavy catapult',
}


def author_scenario(candidate, scenario_id):
    """Add a real profiled engine, contained stone and lawful distinct crew."""
    from archery_catalog import siege_engine_profile_for
    from npcgen_arena_adapter import prepare_npcgen_arena_being

    engine_type = SCENARIOS.get(scenario_id)
    profile = siege_engine_profile_for(engine_type)
    if profile is None or candidate.equipment_mode != 'unequipped':
        raise ValueError('authored siege scenarios require an adopted engine and unequipped Beings')
    universe, encounter, layout = (candidate.universe, candidate.encounter,
                                   candidate.arena_map.layout)
    center = HexAddress(candidate.arena_map.width_cells // 2,
                        candidate.arena_map.height_cells // 2)
    engine_position = layout.center_position(center)
    engine_id = universe.make_weapon(engine_type, f'{engine_type} emplacement')
    engine = universe.get_object_by_id(engine_id)
    engine.set_position(engine_position)
    engine.set_geometry(AxisAlignedBox(.5, .5, 1))
    engine.current.tags['universe.arena.siege_scenario'] = scenario_id
    universe.add_object(engine)
    encounter.add_object(engine.id)

    payloads = []
    # Two separately identified stones let the lawful full-crew first shot
    # establish mechanical aim and leave a second payload for the adopted
    # same-direction minimum-crew repeat path.
    for payload_index in range(2):
        payload = ObjectInstance(ObjectDefinition(
            f'{engine_type} stone', .2, .2, .2,
            profile.reference_mass_kg / .45359237, 1, 1, 10,
            tags={'universe.arena.siege_scenario': scenario_id,
                  'universe.arena.siege_role': 'payload'}),
            name=f'{engine_type} stone {payload_index + 1}')
        payload.parent_container_id = engine.id
        universe.add_object(payload)
        encounter.add_object(payload.id)
        payloads.append(payload)
    engine.current.tags['universe.arena.siege_payload_id'] = payloads[0].id
    engine.current.tags['universe.arena.siege_payload_ids'] = tuple(
        payload.id for payload in payloads)

    participants = list(candidate.participants)
    player = participants[0]
    opponent = participants[1]
    if profile.full_crew == 2:
        opponent_position = CartesianPosition(
            engine_position.x, engine_position.y - 1.35, engine_position.z)
        opponent_address = layout.cell_at_position(opponent_position)
        if opponent_address is None:
            raise ValueError('authored Light Catapult crew lies outside the Arena map')
        opponent_column, opponent_row = opponent_address.column, opponent_address.row
    else:
        opponent_address = HexAddress(0, 0)
        opponent_position = layout.center_position(opponent_address)
        opponent_column, opponent_row = opponent_address.column, opponent_address.row
    opponent.native.being.set_position(opponent_position)
    participants[1] = replace(opponent, placement=ArenaPlacement(
        opponent.role, opponent.native.being.id, opponent_column, opponent_row,
        opponent_position))

    # The selected crew is positioned around the engine, behind or abeam of
    # the +x firing line. The existing Arena opponent is one crew member, so
    # the scenario represents exactly the five Beings required for the
    # adopted Heavy/Trebuchet full crew rather than adding an idle sixth one.
    # The engine's 1.5 m crew constraint remains native authority.
    radius = 1.35
    crew_count = profile.full_crew
    for crew_index in range(crew_count):
        angle_degrees = 90.0 + 45.0 * crew_index
        angle = math.radians(angle_degrees)
        position = CartesianPosition(
            engine_position.x + radius * math.cos(angle),
            engine_position.y + radius * math.sin(angle),
            engine_position.z)
        if crew_index == 0:
            member = player.native.being
            member.set_position(position)
            participants[0] = replace(player, placement=ArenaPlacement(
                player.role, member.id, center.column, center.row, position))
            continue
        if crew_index == 1:
            member = opponent.native.being
            member.set_position(position)
            address = layout.cell_at_position(position)
            if address is None:
                raise ValueError('authored siege crew lies outside the Arena map')
            participants[1] = replace(opponent, placement=ArenaPlacement(
                opponent.role, member.id, address.column, address.row, position))
            continue
        if profile.full_crew == 2:
            continue
        role_index = crew_index - 2
        identity = universe.get_object_by_id(player.native.being.id)
        engine_identity = player.native.engine_identity
        native = None
        from npcgen_arena_adapter import ArenaNPCRefusal
        for attempt in range(MAX_ATTEMPTS_PER_ROLE):
            seed = _seed(candidate.root_seed, engine_identity,
                'r74-siege-crew-v1', role_index, attempt)
            try:
                native = prepare_npcgen_arena_being(universe, seed=seed,
                    starting_experience=candidate.starting_experience,
                    cost_modifiers='character', arena_ready_equipment=False)
                break
            except ArenaNPCRefusal as exc:
                if exc.code not in _RETRYABLE_CODES:
                    raise
        if native is None:
            raise ValueError('bounded NPC Generator retries exhausted for siege crew')
        if native.being.id == identity.id or universe.get_object_by_id(native.being.id) is not None:
            raise ValueError('generated siege crew identity is not unique')
        native.being.set_position(position)
        # Preserve the former authored east-facing crew orientation under R81.
        native.being.set_hex_facing(3)
        native.being.set_posture('standing')
        universe.add_object(native.being)
        encounter.add_being(native.being.id)
        address = layout.cell_at_position(position)
        if address is None:
            raise ValueError('generated siege crew position lies outside the Arena map')
        placement = ArenaPlacement('siege_crew', native.being.id,
            address.column, address.row, position)
        participants.append(ArenaParticipant('siege_crew', native, placement,
            seed, 0, 'deterministic R74 siege placement', 'authored standing'))

    expected_participants = profile.full_crew
    if len(participants) != expected_participants:
        raise ValueError('authored siege crew count differs from the adopted full crew')
    engine_row = ArenaGroundObject(
        f'{scenario_id}:engine', engine.id, 'weapon', engine_type,
        'authored-r74-siege-engine', center.column, center.row, engine_position)
    if scenario_id == 'physical-siege-heavy-catapult-bull-rush':
        # This owner scenario uses the existing five-Being Heavy Catapult
        # roster, placed before observer evidence is initialized. Three
        # distinct lawful hexes put one declared target and one subsequent
        # Being obstruction on the same axial lane; the emplacement stays
        # adjacent and the complete crew remains within its 1.5 m station.
        labels = ('Rush attacker', 'Designated target', 'Being obstruction',
                  'Heavy crew 4', 'Heavy crew 5')
        addresses = (HexAddress(4, 4), HexAddress(4, 5), HexAddress(4, 6),
                     HexAddress(5, 5), HexAddress(6, 5))
        for index, (participant, label, address) in enumerate(
                zip(participants, labels, addresses)):
            being = participant.native.being
            center_position = layout.center_position(address)
            # Keep the authored axial gaps strictly below the native 0.9144 m
            # one-yard gate despite binary64 representation at exact centers.
            offset = (2 - index) * 0.00001 if index < 3 else 0.0
            position = CartesianPosition(center_position.x,
                center_position.y + offset, center_position.z)
            being.set_position(position)
            being.set_name(label)
            being.size_category = 'medium'
            if index == 0:
                # The former heading 3 pointed north; R81 maps it to heading 0.
                being.set_hex_facing(0)
            placement = replace(participant.placement,
                column=address.column, row=address.row, position=position)
            participants[index] = replace(participant, placement=placement)
        lane_origin = layout.center_position(HexAddress(4, 4))
        lane_middle = layout.center_position(HexAddress(4, 5))
        engine_position = CartesianPosition(
            lane_origin.x + 1.0, lane_middle.y, lane_middle.z)
        engine.set_position(engine_position)
        engine_address = layout.cell_at_position(engine_position)
        if engine_address is None:
            raise ValueError('authored Bull Rush emplacement lies outside the Arena map')
        engine_row = replace(engine_row, column=engine_address.column,
            row=engine_address.row, position=engine_position)
    return replace(candidate,
        participants=tuple(participants),
        ground_objects=tuple(candidate.ground_objects) + (engine_row,),
        ground_item_bindings=tuple(candidate.ground_item_bindings)
            + ((engine_row.source_item_id, engine.id),))


def validate_scenario(universe, encounter, scenario_id):
    """Validate exact engine/payload provenance without regenerating identities."""
    engine_type = SCENARIOS.get(scenario_id)
    if engine_type is None:
        return False
    from archery_catalog import siege_engine_profile_for
    profile = siege_engine_profile_for(engine_type)
    objects = universe.object_registry.object_instances
    engines = [obj for obj in objects.values()
        if type(obj) is WeaponInstance
        and obj.current.tags.get('universe.arena.siege_scenario') == scenario_id]
    if len(engines) != 1:
        return False
    engine = engines[0]
    payload_ids = engine.current.tags.get('universe.arena.siege_payload_ids')
    payloads = ([objects.get(identity) for identity in payload_ids]
        if type(payload_ids) is tuple and len(payload_ids) == 2
            and len(set(payload_ids)) == 2 else [])
    if (engine.current.obj_type != engine_type
            or engine.id not in encounter.non_being_object_list
            or engine.get_position() is None
            or len(payloads) != 2
            or any(payload is None for payload in payloads)
            or engine.current.tags.get('universe.arena.siege_payload_id')
                != (payloads[0].id if payloads and payloads[0] is not None else None)):
        return False
    from throwing import ProjectileFlight
    for payload in payloads:
        flight = (None if type(payload) is not ObjectInstance else
            object.__getattribute__(payload, '__dict__').get('_projectile_flight'))
        contained = (payload.parent_container_id == engine.id
                     and payload.get_position() is None)
        launched = (payload.parent_container_id is None
                    and type(flight) is ProjectileFlight
                    and flight.status in ('in_flight', 'landed', 'embedded', 'rebounded'))
        if (type(payload) is not ObjectInstance
                or payload.current.tags.get('universe.arena.siege_scenario') != scenario_id
                or payload.current.tags.get('universe.arena.siege_role') != 'payload'
                or payload.current.obj_type != f'{engine_type} stone'
                or not (contained or launched)
                or abs(payload.current.weight * .45359237 - profile.reference_mass_kg) > .01
                or payload.id not in encounter.non_being_object_list):
            return False
    full_ids = [identity for identity in encounter.being_list
        if identity in objects and objects[identity].get_position() is not None
        and math.dist(objects[identity].get_position().as_tuple(),
            engine.get_position().as_tuple()) <= 1.5]
    return (len(full_ids) >= profile.full_crew
        and len([obj for obj in objects.values()
                 if type(obj) is ObjectInstance
                 and obj.current.tags.get('universe.arena.siege_scenario') == scenario_id
                 and obj.current.tags.get('universe.arena.siege_role') == 'payload']) == 2)
