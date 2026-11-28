#!/usr/bin/env python3
"""Reproducible native 265-second five-Being Heavy Catapult Save/Load probe.

This deliberately measures the native Encounter graph, not the generated-NPC
Arena route. It holds five Human Beings, a profiled incidental wooden target,
one full-crew 264-second initial Shoot, and one pending minimum-crew Shoot at
t=265. No archive is written to disk.
"""
import json
import hashlib
import math
import random
import sys
import time

from activities import ShootAction
from atomic_publication import RNGCursor
from encounter import Encounter
from library import Library
from native_history import NativeHistoryRecorder, current_recording
from native_persistence import export_save, load_save
from object import ObjectDefinition, ObjectInstance
from projectile_physics import COLLISION_PROFILE_TAG
from spatial.geometry import AxisAlignedBox
from spatial.state import CartesianPosition
from universe import Universe


def install_legacy_recorder_workload():
    """Reproduce the removed redundant history scans for a matched baseline.

    This adds the former complete serialized-prefix hash before and after each
    committed boundary plus complete-chain validation at every Action boundary
    and each 32nd quiet boundary. It leaves Encounter facts and RNG unchanged.
    """
    import native_history
    original = native_history.record_committed_boundary

    def recording(encounter):
        with native_history._RECORDER_LOCK:
            recorder = native_history._RECORDERS.get(encounter)
        return None if recorder is None else recorder._log

    def legacy_record(encounter, *, initial_schedule=None,
                      initial_entities=None):
        before = recording(encounter)
        if before is not None:
            hashlib.sha256(native_history._canonical(before)).digest()
        original(encounter, initial_schedule=initial_schedule,
                 initial_entities=initial_entities)
        after = recording(encounter)
        if after is not None:
            hashlib.sha256(native_history._canonical(after)).digest()
            action_boundary = bool(
                encounter.__dict__["_atomic_interval_history"][-1].action_ids)
            if action_boundary or encounter.last_processed_boundary % 32 == 0:
                native_history.validate(after)

    native_history.record_committed_boundary = legacy_record


def run(*, legacy_recorder_workload=False):
    if legacy_recorder_workload:
        install_legacy_recorder_workload()
    world = Universe('R75 siege history benchmark',
                     library=Library(config_dir='src/config'))
    encounter = Encounter(world, 10, 0, initiated=True,
        name='Five-Being Heavy Catapult', id='r75-perf-265')
    world.add_event(encounter)
    engine_id = world.make_weapon('Heavy catapult', 'Heavy Catapult')
    engine = world.get_object_by_id(engine_id)
    engine.set_position(CartesianPosition(0, 0, 0))
    engine.set_geometry(AxisAlignedBox(.5, .5, 1))
    encounter.add_object(engine.id)

    crew = []
    for index in range(5):
        identity = world.make_being('Human', f'Crew {index + 1}')
        being = world.get_object_by_id(identity)
        angle = math.radians(90 + index * 45)
        being.set_position(CartesianPosition(1.4 * math.cos(angle),
            1.4 * math.sin(angle), 0))
        being.set_geometry(AxisAlignedBox(.4, .4, 1.7))
        being.set_hit_points(100)
        encounter.add_being(identity)
        crew.append(being)

    payloads = []
    for index in range(2):
        payload = ObjectInstance(ObjectDefinition('Heavy catapult stone',
            .2, .2, .2, 8 / .45359237, 1, 1, 10), name=f'Stone {index + 1}')
        payload.parent_container_id = engine.id
        world.add_object(payload)
        encounter.add_object(payload.id)
        payloads.append(payload)

    target = ObjectInstance(ObjectDefinition('Target', 20, 40, 60, 100,
        0, 1, 100, tags={COLLISION_PROFILE_TAG: 'blunt_stone_wood'}),
        name='Target')
    target.set_position(CartesianPosition(50, 0, 25))
    target.set_geometry(AxisAlignedBox(20, 40, 60))
    world.add_object(target)
    encounter.add_object(target.id)

    encounter.enable_transactional_progression(quiescent=True,
        rng_owner=RNGCursor(random.Random(74004).getstate()))
    NativeHistoryRecorder.ensure_pending_attached(encounter)

    full = ShootAction(world, crew[0].id, None, engine.id, payloads[0].id,
        0, aim_mode='fixed', aim_position=(100, 0, 0), aim_radius_m=.5,
        crew_ids=tuple(member.id for member in crew))
    encounter.schedule_action(full)
    started = time.perf_counter()
    encounter.step(full.end_time - int(encounter.time))
    full_seconds = time.perf_counter() - started
    if full.resolution is None or full.resolution.outcome != 'released':
        raise RuntimeError('full-crew initial Shoot did not release')

    minimum = ShootAction(world, crew[0].id, None, engine.id, payloads[1].id,
        int(encounter.time), aim_mode='fixed', aim_position=(100, 0, 0),
        aim_radius_m=.5, crew_ids=tuple(member.id for member in crew[:2]))
    encounter.schedule_action(minimum)
    started = time.perf_counter()
    encounter.step(1)
    first_minimum_second = time.perf_counter() - started
    if encounter.time != 265 or minimum.id not in encounter.pending_action_list:
        raise RuntimeError('minimum-crew Shoot is not pending at t=265')

    history = current_recording(encounter)
    from native_history import encode
    started = time.perf_counter()
    history_bytes = len(encode(history))
    history_encode_seconds = time.perf_counter() - started

    started = time.perf_counter()
    archive = export_save(encounter)
    save_seconds = time.perf_counter() - started
    started = time.perf_counter()
    restored_world, restored_encounter, _rng = load_save(archive)
    load_seconds = time.perf_counter() - started
    if (restored_encounter.time != 265
            or len(restored_encounter.pending_action_list) != 1
            or restored_world.get_object_by_id(payloads[1].id) is None):
        raise RuntimeError('Load did not restore t=265 and the pending Shoot')

    print(json.dumps({
        'seed': 74004,
        'full_crew_end_boundary': full.end_time,
        't265_pending_seconds': minimum.end_time - encounter.time,
        'full_crew_progression_seconds': round(full_seconds, 3),
        't265_progression_seconds': round(first_minimum_second, 3),
        'encoded_native_history_bytes': history_bytes,
        'native_history_encode_seconds': round(history_encode_seconds, 3),
        'native_archive_bytes': len(archive),
        'save_seconds': round(save_seconds, 3),
        'load_seconds': round(load_seconds, 3),
        'loaded_time': restored_encounter.time,
        'loaded_pending_actions': len(restored_encounter.pending_action_list),
        'route': 'native direct Encounter; not generated-Arena HTTP',
        'recorder_workload': ('legacy full-prefix scans' if legacy_recorder_workload
                              else 'incremental append'),
    }, sort_keys=True))


if __name__ == '__main__':
    run(legacy_recorder_workload='--legacy-recorder-workload' in sys.argv[1:])
