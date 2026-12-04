"""Bounded experimental energy-derived bow release through native Encounter.

Run: PYTHONDONTWRITEBYTECODE=1 python examples/experimental_archery_native.py
EXPERIMENTAL / NOT ADOPTED: 2 s preparation, explicit launch height/aim, and
z=0 scene endpoint. The native Longbow's between-shot T=6 is retained.
"""
from pathlib import Path
import random
import json
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'src') not in sys.path:
    sys.path.insert(0, str(ROOT / 'src'))

from abilities import Abilities
from action import Action
from activities import ShieldEquipmentAction
from archery_physics import ARCHERY_PROFILE_TAG, launch_speed_m_s, projectile_mass_kg
from atomic_publication import RNGCursor
from being import BeingInstance
from encounter import Encounter
from library import Library
from object import ObjectInstance
from spatial.state import CartesianPosition
from universe import Universe
from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG, WeaponInstance


def build_scene(seed=19):
    world = Universe('Experimental physical archery',
                     library=Library(config_dir=str(ROOT / 'src/config')))
    definition = world.library.being_dictionary.get_object_definition('Human')
    definition.height = 69
    archer = BeingInstance(definition, 'Archer', id='archery/archer')
    cover_bearer = BeingInstance(definition, 'Cover bearer', id='archery/cover-bearer')
    for being, point in ((archer, (0., 0., 0.)), (cover_bearer, (1., 0., 0.))):
        being.current.height = 69
        being.set_position(CartesianPosition(*point))
        world.add_object(being)

    bow = WeaponInstance(world.library.get_weapon_definition('Longbow'), 'Longbow')
    bow.id = 'archery/bow'
    world.add_object(bow)
    archer.add_possession(bow.id)
    bow.parent_container_id = archer.id
    profile = {
        'version': 1, 'effective_energy_j': 100.0,
        'ammunition_type': 'Arrow (ea.)', 'preparation_seconds': 2,
        'between_release_seconds': 6, 'strength_compatible': True,
        'release_height_m': 1.2,
        'elevation_degrees': 0.0, 'azimuth_degrees': 0.0,
        'landing_elevation_m': 0.0,
    }
    bow.current.tags[ARCHERY_PROFILE_TAG] = profile

    arrow = ObjectInstance(world.library.object_dictionary.get_object_definition('Arrow (ea.)'),
                           'Arrow', id='archery/arrow')
    arrow.set_position(CartesianPosition(0., 0., 0.))
    world.add_object(arrow)
    archer.add_possession(arrow.id)
    arrow.parent_container_id = archer.id

    tower = WeaponInstance(world.library.get_weapon_definition('Tower shield'), 'Tower shield')
    tower.id = 'archery/tower'
    world.add_object(tower)
    cover_bearer.add_possession(tower.id)
    tower.parent_container_id = cover_bearer.id
    # Preserve the authored physical heading: old heading 0 pointed east;
    # under R81, east is heading 3.
    cover_bearer.set_hex_facing(3)

    encounter = Encounter(world, 15, 0, initiated=True,
        name='Experimental archery and tower intercept', id='archery/encounter')
    world.add_event(encounter)
    for being in (archer, cover_bearer):
        encounter.add_being(being.id)
    for obj in (bow, arrow, tower):
        encounter.add_object(obj.id)
    rng = RNGCursor(random.Random(seed).getstate())
    encounter.enable_transactional_progression(quiescent=True, rng_owner=rng)

    plant = ShieldEquipmentAction(encounter, cover_bearer.id, tower.id, None,
                                  'plant', 0, facing=3, id='archery/plant')
    encounter.schedule_choice((plant,))
    return world, encounter, archer, bow, arrow, tower, rng, None


def schedule_shot(world, encounter, archer, bow, arrow):
    shot = Action(world, encounter.time, encounter.time + 2,
        'experimental bow shot', archer.id, bow.id, arrow.id,
        parent_event_id=encounter.id, id='archery/release')
    shot.end_time = encounter.time + 2
    encounter.schedule_choice((shot,))
    return shot


def run():
    world, encounter, archer, bow, arrow, tower, rng, shot = build_scene()
    mass = projectile_mass_kg(arrow.current.weight)
    speed = launch_speed_m_s(effective_energy_j=100.0,
                             projectile_mass_kg_value=mass)
    print('EXPERIMENTAL / NOT ADOPTED — native energy-derived archery vertical slice')
    print(f'Bow {bow.id}; Arrow {arrow.id}; configured Arrow mass={mass:.6f} kg; '
          f'effective energy=100 J; derived launch speed={speed:.6f} m/s.')
    print('Scene assumptions: 2 s preparation; release height 1.2 m; horizontal '
          'direction; z=0 endpoint; g=10 m/s²; T=6 between releases.')
    encounter.step(2)
    print(f'boundary=2 arrow={arrow.id} state=carried '
          f'position_m={arrow.get_position().as_tuple()}')
    shot = schedule_shot(world, encounter, archer, bow, arrow)
    for duration in (2, 1):
        encounter.step(duration)
        flight = arrow.__dict__.get('_projectile_flight')
        history = arrow.__dict__.get('_atomic_projectile_history', ())
        state = history[-1] if history else None
        print(f'boundary={encounter.last_processed_boundary} arrow={arrow.id} '
              f'state={"carried" if state is None else state.status} '
              f'position_m={arrow.get_position().as_tuple() if state is None else state.position.as_tuple()} '
              f'flight_outcome={None if flight is None else flight.impact_outcome} '
              f'action={None if shot.resolution is None else shot.resolution.outcome}')
    flight = arrow.__dict__['_projectile_flight']
    assert shot.resolution.outcome == 'released'
    assert flight.impact_outcome == 'shield_blocked'
    assert tower.current.hit_points < tower.original.hit_points
    assert world.get_object_by_id(arrow.id) is arrow
    assert rng.state != random.Random(19).getstate()
    print(f'Native tower {tower.id} durability={tower.current.hit_points}; '
          f'arrow identity preserved; release metadata={shot.resolution.metadata}.')
    return world, encounter, archer, bow, arrow, tower, rng, shot


def run_fresh_process_demo():
    """Continue once from pre-release and once in-flight in clean interpreters."""
    from native_persistence import export_save
    world, encounter, archer, bow, arrow, tower, _rng, _shot = build_scene()
    encounter.step(2)
    with tempfile.TemporaryDirectory() as directory:
        before_release = Path(directory) / 'before-release.json'
        in_flight = Path(directory) / 'in-flight.json'
        before_release.write_bytes(export_save(encounter))
        child = r'''import json,sys
from native_persistence import load_save,export_save
from experimental_archery_native import schedule_shot
world,enc,rng=load_save(open(sys.argv[1],'rb').read())
archer=world.get_object_by_id('archery/archer')
bow=world.get_object_by_id('archery/bow')
arrow=world.get_object_by_id('archery/arrow')
shot=schedule_shot(world,enc,archer,bow,arrow)
enc.step(2)
flight=arrow.__dict__['_projectile_flight']
assert shot.resolution.outcome=='released' and flight.status=='in_flight'
open(sys.argv[2],'wb').write(export_save(enc))
print(json.dumps({'phase':'release','time':enc.time,'arrow':arrow.id,
 'source_action':flight.source_action_id,'speed':sum(v*v for v in flight.velocity_m_s)**.5,
 'position':arrow.get_position().as_tuple(),'rng':repr(rng.state)},sort_keys=True))'''
        result = subprocess.run([sys.executable, '-B', '-c', child,
            str(before_release), str(in_flight)], cwd=directory,
            env={**os.environ, 'PYTHONPATH': f'{ROOT / "src"}:{ROOT / "examples"}'},
            text=True, capture_output=True, check=False, timeout=60)
        if result.returncode:
            raise RuntimeError(f'fresh-process pre-release continuation failed: {result.stderr}')
        release_row = json.loads(result.stdout.strip().splitlines()[-1])
        child_flight = r'''import json,sys,hashlib
from native_persistence import load_save,export_save
import native_history
wire=open(sys.argv[1],'rb').read();world,enc,rng=load_save(wire)
assert export_save(enc)==wire
arrow=world.get_object_by_id('archery/arrow');tower=world.get_object_by_id('archery/tower')
flight=arrow.__dict__['_projectile_flight'];assert flight.status=='in_flight'
assert flight.source_action_id=='archery/release'
assert world.get_event_by_id('archery/release').resolution.outcome=='released'
before_rng=repr(rng.state)
before_receipts=tuple((row.boundary,row.action_ids,row.effect_ids)
 for row in enc.__dict__['_atomic_interval_history'])
before_position=arrow.get_position().as_tuple()
enc.step(1);flight=arrow.__dict__['_projectile_flight']
assert flight.impact_outcome=='shield_blocked' and tower.current.hit_points<tower.original.hit_points
history=arrow.__dict__['_atomic_projectile_history']
assert history[-1].status=='landed' and history[-1].source_action_id=='archery/release'
after_receipts=tuple((row.boundary,row.action_ids,row.effect_ids)
 for row in enc.__dict__['_atomic_interval_history'])
assert after_receipts[:len(before_receipts)]==before_receipts
assert after_receipts[-1][0]==5
history_hash=hashlib.sha256(native_history.encode(native_history.capture(enc))).hexdigest()
print(json.dumps({'phase':'tower-intercept','time':enc.time,'arrow':arrow.id,
 'source_action':flight.source_action_id,'outcome':flight.impact_outcome,
 'position':arrow.get_position().as_tuple(),'tower_hp':tower.current.hit_points,
 'collision_time':flight.collision_time,
 'boundaries':[row.boundary for row in history],
 'receipts_before':len(before_receipts),'receipts_after':len(after_receipts),
 'native_history_sha256':history_hash,
 'last_receipt_actions':after_receipts[-1][1],
 'last_receipt_effects':[str(identity) for identity in after_receipts[-1][2]],
 'position_before':before_position,'rng_before':before_rng,'rng_after':repr(rng.state),
 'receipt_history_prefix_preserved':after_receipts[:len(before_receipts)]==before_receipts},sort_keys=True))'''
        result = subprocess.run([sys.executable, '-B', '-c', child_flight,
            str(in_flight)], cwd=directory,
            env={**os.environ, 'PYTHONPATH': f'{ROOT / "src"}:{ROOT / "examples"}'},
            text=True, capture_output=True, check=False, timeout=60)
        if result.returncode:
            raise RuntimeError(f'fresh-process in-flight continuation failed: {result.stderr}')
        impact_row = json.loads(result.stdout.strip().splitlines()[-1])
    print('Fresh-process Save/Load: pre-release preparation continued to release; '
          'in-flight Save/Load continued to planted-tower interception.')
    print(f'boundary=2 arrow={arrow.id} state=carried')
    print(f'boundary={release_row["time"]} arrow={release_row["arrow"]} '
          f'state=in_flight speed_m_s={release_row["speed"]:.6f} '
          f'position_m={release_row["position"]}')
    print(f'boundary={impact_row["time"]} arrow={impact_row["arrow"]} '
          f'state=landed outcome={impact_row["outcome"]} '
          f'position_m={impact_row["position"]} tower_hp={impact_row["tower_hp"]}')
    assert release_row['arrow'] == impact_row['arrow'] == arrow.id
    assert release_row['source_action'] == impact_row['source_action'] == 'archery/release'
    assert release_row['speed'] == launch_speed_m_s(effective_energy_j=100.0,
        projectile_mass_kg_value=projectile_mass_kg(arrow.current.weight))


def _resume_cli(argv):
    from native_persistence import load_save, export_save
    world, encounter, rng = load_save(Path(argv[2]).read_bytes())
    arrow = world.get_object_by_id('archery/arrow')
    tower = world.get_object_by_id('archery/tower')
    if argv[1] == 'release':
        actor = world.get_object_by_id('archery/archer')
        bow = world.get_object_by_id('archery/bow')
        schedule_shot(world, encounter, actor, bow, arrow)
        encounter.step(2)
        Path(argv[3]).write_bytes(export_save(encounter))
    else:
        encounter.step(1)
        if arrow.__dict__['_projectile_flight'].impact_outcome != 'shield_blocked':
            raise AssertionError('tower obstacle did not stop the represented missile')
        print(f'continued {arrow.id} against {tower.id} at t={encounter.time}')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--resume':
        _resume_cli(sys.argv)
    else:
        run_fresh_process_demo()
