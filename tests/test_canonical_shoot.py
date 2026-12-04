"""Native Shoot smoke and versioned bow/ammunition catalogue checks."""
import math
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'examples')]

from archery_catalog import PROFILES, validate_pairing
from archery_physics import POUNDS_TO_KILOGRAMS, launch_speed_m_s
from activities import ReadyPreparationAction, ShootAction
from being import BeingInstance
from native_persistence import export_save, load_save
from object import ObjectInstance
from spatial.state import CartesianPosition
from strategy import Strategy
from weapon import WeaponInstance
from experimental_archery_native import build_scene


class CanonicalShootTests(unittest.TestCase):
    def _fund_bow_strategy(self, encounter, action):
        """Give deterministic fixtures the weapon skill their declared pool spends."""
        if not isinstance(action, ShootAction):
            return
        from archery_catalog import profile_for
        launcher = encounter.universe.get_object_by_id(action.launcher_id)
        profile = None if launcher is None else profile_for(launcher.current.obj_type)
        if profile is None or profile.mechanism != 'hand-drawn':
            return
        actor = encounter.get_being(action.actor_id)
        strategy = action.strategy
        needed = sum((strategy.attack, strategy.defense, strategy.timing,
                      strategy.extra_damage))
        from archery_catalog import archery_strategy_pool
        self.assertGreaterEqual(archery_strategy_pool(actor, launcher) or 0, needed)

    def _nock_bow(self, encounter, archer, bow, arrow, strategy=None):
        from activities import ReadyPreparationAction
        from weapon import NATIVE_READY_PREPARATION_TAG
        archer.current.tags.setdefault('universe.native_dominant_hand', 'right hand')
        if bow.id not in archer.weapons:
            archer.weapons.append(bow.id)
        if bow.id not in archer.possessions:
            archer.possessions.append(bow.id)
        bow.parent_container_id = archer.id
        archer.current.body_parts['right hand'] = bow.id
        if arrow.id not in archer.possessions:
            archer.possessions.append(arrow.id)
        arrow.parent_container_id = archer.id
        archer.current.body_parts['left hand'] = arrow.id
        bow.current.tags.pop(NATIVE_READY_PREPARATION_TAG, None)
        action = ReadyPreparationAction(encounter, archer.id, bow.id, 'nock',
            encounter.time, ammunition_id=arrow.id, strategy=strategy)
        self._fund_bow_strategy(encounter, action); encounter.schedule_choice((action,))
        encounter.step(action.end_time-encounter.time)
        return action

    def test_ballista_is_a_mounted_six_second_three_person_crew_operation(self):
        from spatial.geometry import AxisAlignedBox
        from activities import DelayAction
        from action_choice import ChoiceRejected
        world, encounter, operator, _old_bow, _old_arrow, _tower, _rng, _ = build_scene(77)
        target = world.get_object_by_id('archery/cover-bearer')
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        human = world.library.being_dictionary.get_object_definition('Human')
        helper = BeingInstance(human, 'Ballista loader', id='ballista/loader')
        loader = BeingInstance(human, 'Ballista crew', id='ballista/crew')
        for member in (helper,loader):
            encounter.universe.add_object(member); encounter.add_being(member.id)
        operator.set_position(CartesianPosition(0, 0, 0))
        helper.set_position(CartesianPosition(0, 1, 0))
        loader.set_position(CartesianPosition(1, 0, 0))
        launcher_id = world.make_weapon_for_being(operator.id, 'Ballista', 'Mounted Ballista')
        launcher = world.get_object_by_id(launcher_id)
        for hand, identity in tuple(operator.current.body_parts.items()):
            if identity == launcher_id:
                operator.current.body_parts[hand] = None
        if launcher_id in operator.possessions:
            operator.possessions.remove(launcher_id)
        if launcher_id in operator.weapons:
            operator.weapons.remove(launcher_id)
        launcher.parent_container_id = None
        launcher.set_position(CartesianPosition(0, 0, .5))
        launcher.set_geometry(AxisAlignedBox(.5, .5, .5))
        encounter.add_object(launcher_id)
        bolt = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Bolt, ballista'), 'Ballista bolt', id='ballista/bolt')
        world.add_object(bolt); encounter.add_object(bolt.id)
        operator.add_possession(bolt.id); bolt.parent_container_id = operator.id
        second_bolt = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Dart, ballista'), 'Ballista follow-up dart', id='ballista/dart')
        world.add_object(second_bolt); encounter.add_object(second_bolt.id)
        operator.add_possession(second_bolt.id); second_bolt.parent_container_id = operator.id
        shot = ShootAction(world, operator.id, None, launcher_id, bolt.id,
            encounter.time, aim_mode='fixed', aim_position=(5, 0, 3),
            aim_radius_m=.5, crew_ids=(operator.id, helper.id, loader.id),
            id='ballista/shot')
        self.assertEqual(shot.end_time-shot.start_time, 6)
        competing = DelayAction(encounter, helper.id, encounter.time)
        with self.assertRaises(ChoiceRejected):
            encounter.schedule_choice((shot, competing))
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(6)
        self.assertEqual(shot.resolution.outcome, 'released')
        self.assertIsNotNone(bolt.__dict__.get('_projectile_flight'))
        self.assertIsNone(launcher.parent_container_id)
        self.assertIsNotNone(launcher.get_position())
        second = ShootAction(world, operator.id, None, launcher_id, second_bolt.id,
            shot.end_time + 12, aim_mode='fixed', aim_position=(5, 0, 3),
            aim_radius_m=.5, crew_ids=(operator.id, helper.id, loader.id),
            id='ballista/second-shot')
        self.assertEqual(second.end_time-shot.end_time, 18)
        encounter.schedule_choice((second,))
        encounter.step(second.end_time-encounter.time)
        self.assertEqual(second.resolution.outcome, 'released')
        wire = export_save(encounter)
        first_arrow, second_arrow = bolt, second_bolt
        child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
w,e,rng=load_save(Path(sys.argv[1]).read_bytes())
e.step(1)
rows=[]
for identity in sys.argv[2:4]:
 f=w.get_object_by_id(identity).__dict__['_projectile_flight']
 rows.append((f.source_action_id,f.collision_object_id,f.impact_outcome,
              f.status,f.position_at(e.time).as_tuple()))
print(json.dumps({'rows':rows,'hp':w.get_object_by_id(sys.argv[4]).current.hit_points,
 'rng':rng.state},sort_keys=True))'''
        with tempfile.TemporaryDirectory(prefix='shoot-simultaneous-save-') as folder:
            save_path = Path(folder) / 'simultaneous.json'
            save_path.write_bytes(wire)
            result = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), first_arrow.id, second_arrow.id, target.id],
                cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                    PYTHONPATH=str(ROOT / 'src')), capture_output=True,
                text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        fresh_process = json.loads(result.stdout)
        restored_world, restored_encounter, restored_rng = load_save(wire)
        restored_encounter.step(1)
        local_rows = []
        for arrow in (first_arrow, second_arrow):
            restored_arrow = restored_world.get_object_by_id(arrow.id)
            current = restored_arrow.__dict__['_projectile_flight']
            local_rows.append((current.source_action_id,
                current.collision_object_id, current.impact_outcome,
                current.status, list(current.position_at(restored_encounter.time).as_tuple())))
        self.assertEqual(fresh_process['rows'], [list(row) for row in local_rows])
        self.assertEqual(fresh_process['hp'],
            restored_world.get_object_by_id(target.id).current.hit_points)
        self.assertEqual(fresh_process['rng'], json.loads(json.dumps(restored_rng.state)))
        restored_shot = restored_world.get_event_by_id(shot.id)
        self.assertEqual(restored_shot.crew_ids, (operator.id, helper.id, loader.id))
        self.assertEqual(restored_world.get_object_by_id(launcher_id).get_position(),
            launcher.get_position())
        self.assertIsNotNone(restored_world.get_object_by_id(second_bolt.id)
            .__dict__.get('_projectile_flight'))
        child = r'''import json,sys
from native_persistence import load_save
world,enc,_=load_save(open(sys.argv[1],'rb').read())
action=world.get_event_by_id(sys.argv[2])
launcher=world.get_object_by_id(sys.argv[3])
missile=world.get_object_by_id(sys.argv[4])
assert len(action.crew_ids)==3 and launcher.parent_container_id is None
assert missile.__dict__.get('_projectile_flight') is not None
print(json.dumps({'crew_ids':action.crew_ids,'launcher_position':launcher.get_position().as_tuple(),
 'missile_id':missile.id,'time':enc.time}))'''
        with tempfile.TemporaryDirectory(prefix='ballista-crew-fresh-process-') as directory:
            save_path=Path(directory)/'ballista.native.json'
            save_path.write_bytes(export_save(encounter))
            process=subprocess.run([sys.executable,'-B','-c',child,str(save_path),
                second.id,launcher_id,second_bolt.id],cwd=ROOT,
                env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',
                    PYTHONPATH=os.pathsep.join((str(ROOT/'src'),str(ROOT/'examples')))),
                capture_output=True,text=True,timeout=30,check=False)
        self.assertEqual(process.returncode,0,process.stderr)
        self.assertEqual(json.loads(process.stdout)['crew_ids'],
            [operator.id,helper.id,loader.id])

    def test_repeating_crossbow_uses_two_second_span_and_twenty_second_reload(self):
        from archery_catalog import profile_for
        from activities import ReadyPreparationAction
        from weapon import (NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG,
                            native_repeating_crossbow_magazine)
        world, encounter, archer, _old_bow, _old_arrow, _tower, _rng, _ = build_scene(88)
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        weapon_id = world.make_weapon_for_being(archer.id, 'Repeating crossbow', 'Six-shot repeater')
        launcher = world.get_object_by_id(weapon_id)
        encounter.add_object(weapon_id)
        archer.add_possession(weapon_id); launcher.parent_container_id = archer.id
        archer.set_body_part_holds_object('right hand', weapon_id)
        bolts = []
        for index in range(12):
            bolt = ObjectInstance(world.library.object_dictionary
                .get_object_definition('Bolt, repeating crossbow'), f'Repeater bolt {index}',
                id=f'repeater/bolt/{index}')
            world.add_object(bolt); encounter.add_object(bolt.id)
            archer.add_possession(bolt.id); bolt.parent_container_id = archer.id
            bolts.append(bolt)
        launcher.current.tags[NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG] = {
            'owner_id': archer.id, 'ammunition_ids': tuple(b.id for b in bolts[:6]),
            'loaded_at': int(encounter.time), 'reload_action_id': None}
        profile = profile_for('Repeating crossbow')
        previous = None
        for index, bolt in enumerate(bolts[:6]):
            span = ReadyPreparationAction(encounter, archer.id, weapon_id, 'span',
                encounter.time, id=f'repeater/span/{index}')
            self.assertEqual(span.readying_seconds, 2)
            encounter.schedule_choice((span,)); encounter.step(2)
            start = encounter.time
            shot = ShootAction(world, archer.id, None, weapon_id, bolt.id, start,
                aim_mode='fixed', aim_position=(10.0, 0.0, 1.2), aim_radius_m=1.0,
                id=f'repeater/shot/{index}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
            encounter.step(shot.end_time-encounter.time)
            self.assertEqual(shot.resolution.outcome, 'released')
            self.assertEqual(len(native_repeating_crossbow_magazine(launcher)['ammunition_ids']), 5-index)
            self.assertEqual(shot.end_time - shot.start_time, 2)
            if previous is not None:
                self.assertEqual(shot.end_time - previous.end_time, 4)
            previous = shot
        with self.assertRaisesRegex(ValueError, 'span and fire the next bolt'):
            ShootAction(world, archer.id, None, weapon_id, bolts[6].id, encounter.time,
                aim_mode='fixed', aim_position=(10.0, 0.0, 1.2), aim_radius_m=1.0,
                id='repeater/empty-refusal').prepare_schedule(encounter)
        reload = ReadyPreparationAction(encounter, archer.id, weapon_id, 'reload',
            encounter.time, id='repeater/reload/1')
        self.assertEqual(reload.readying_seconds, 20)
        self.assertEqual(reload.ammunition_ids, tuple(b.id for b in bolts[6:]))
        encounter.schedule_choice((reload,)); encounter.step(20)
        self.assertEqual(reload.resolution.outcome, 'success')
        record = native_repeating_crossbow_magazine(launcher)
        self.assertEqual(record['ammunition_ids'], tuple(b.id for b in bolts[6:]))
        self.assertEqual(record['loaded_at'], reload.end_time)
        restored_world, restored_encounter, _ = load_save(export_save(encounter))
        restored_launcher = restored_world.get_object_by_id(weapon_id)
        self.assertEqual(native_repeating_crossbow_magazine(restored_launcher)['ammunition_ids'],
            tuple(b.id for b in bolts[6:]))
        child = r'''import json,sys
from native_persistence import load_save
from weapon import native_repeating_crossbow_magazine
world,enc,_=load_save(open(sys.argv[1],'rb').read())
row=native_repeating_crossbow_magazine(world.get_object_by_id(sys.argv[2]))
assert len(row['ammunition_ids'])==6
print(json.dumps({'ids':row['ammunition_ids'],'time':enc.time,
 'loaded_at':row['loaded_at'],'reload_action_id':row['reload_action_id']}))'''
        with tempfile.TemporaryDirectory(prefix='repeater-reload-fresh-process-') as directory:
            save_path = Path(directory) / 'loaded.native.json'
            save_path.write_bytes(export_save(encounter))
            process = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), weapon_id], cwd=ROOT,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                    PYTHONPATH=os.pathsep.join((str(ROOT/'src'), str(ROOT/'examples')))),
                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(process.returncode, 0, process.stderr)
        fresh = json.loads(process.stdout)
        self.assertEqual(fresh['ids'], list(b.id for b in bolts[6:]))
        self.assertEqual(fresh['loaded_at'], reload.end_time)
        self.assertEqual(fresh['reload_action_id'], reload.id)
        post_load = ShootAction(restored_world, archer.id, None, weapon_id, bolts[6].id,
            restored_encounter.time, aim_mode='fixed', aim_position=(10.0, 0.0, 1.2),
            aim_radius_m=1.0, id='repeater/post-reload-shot')
        with self.assertRaisesRegex(ValueError, 'span and fire the next bolt'):
            post_load.prepare_schedule(restored_encounter)
        restored_span = ReadyPreparationAction(restored_encounter, archer.id,
            weapon_id, 'span', restored_encounter.time, id='repeater/post-reload-span')
        restored_encounter.schedule_choice((restored_span,)); restored_encounter.step(2)
        post_load = ShootAction(restored_world, archer.id, None, weapon_id, bolts[6].id,
            restored_encounter.time, aim_mode='fixed', aim_position=(10.0, 0.0, 1.2),
            aim_radius_m=1.0, id='repeater/post-reload-shot')
        self.assertEqual(post_load.prepare_schedule(restored_encounter).end_time,
            restored_encounter.time + profile.first_shot_seconds)

    def test_reproducible_native_end_to_end_demo(self):
        result = subprocess.run([sys.executable, '-B',
            str(ROOT / 'examples/physical_archery_end_to_end.py')], cwd=ROOT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'),
            capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in ('outcome=hit',
                'outcome=shield_blocked', 'outcome=object_contact',
                'outcome=location_reached status=in_flight', 'profile comparison:',
                'miss continues physically'):
            self.assertIn(expected, result.stdout)

    def test_all_r61_launcher_rows_have_executable_ammunition_definitions(self):
        world, _encounter, *_ = build_scene()
        weapons = world.library.weapon_dictionary.objects
        objects = world.library.object_dictionary.objects
        self.assertEqual(len(PROFILES), 10)
        for name, profile in PROFILES.items():
            with self.subTest(weapon=name):
                self.assertIn(name, weapons)
                for ammunition in profile.ammunition:
                    self.assertIn(ammunition, objects)
                    definition = objects[ammunition]
                    mass = definition.weight * POUNDS_TO_KILOGRAMS
                    self.assertTrue(profile.min_mass_kg <= mass <= profile.max_mass_kg)
                    self.assertGreater(launch_speed_m_s(
                        effective_energy_j=profile.energy_j,
                        projectile_mass_kg_value=mass), 0)

    def test_all_ten_launcher_variants_release_their_compatible_object(self):
        for index, (weapon_type, profile) in enumerate(PROFILES.items()):
            with self.subTest(weapon=weapon_type):
                if profile.mechanism == 'mounted-crew-operated':
                    # Ballista has a separate full mounted crew/cadence/fresh-save route below.
                    continue
                world, encounter, archer, _old_bow, old_arrow, _tower, _rng, _ = build_scene(index + 1)
                encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
                definition = world.library.being_dictionary.get_object_definition('Human')
                target = BeingInstance(definition, 'Catalogue target', id=f'catalogue/target/{index}')
                target.current.height = 69
                target.set_position(CartesianPosition(2.0, 0.0, 0.0))
                world.add_object(target); encounter.add_being(target.id)
                encounter.mark_aware(archer.id, target.id)
                launcher_id = world.make_weapon_for_being(archer.id, weapon_type,
                    f'Catalogue {weapon_type}')
                launcher = world.get_object_by_id(launcher_id)
                encounter.add_object(launcher_id)
                archer.add_possession(launcher_id); launcher.parent_container_id = archer.id
                archer.set_body_part_holds_object('right hand', launcher_id)
                repeating_ammunition = []
                if profile.mechanism == 'six-bolt-magazine':
                    from weapon import NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG
                    for bolt_index in range(6):
                        bolt = ObjectInstance(world.library.object_dictionary
                            .get_object_definition(profile.ammunition[0]),
                            f'{weapon_type} magazine bolt {bolt_index + 1}',
                            id=f'catalogue/repeater/{index}/{bolt_index}')
                        world.add_object(bolt); encounter.add_object(bolt.id)
                        archer.add_possession(bolt.id); bolt.parent_container_id = archer.id
                        repeating_ammunition.append(bolt)
                    launcher.current.tags[NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG] = {
                        'owner_id': archer.id,
                        'ammunition_ids': tuple(bolt.id for bolt in repeating_ammunition),
                        'loaded_at': int(encounter.time), 'reload_action_id': None}
                if profile.mechanism in ('manual-spanning', 'mechanical-spanning'):
                    unopened = ShootAction(world, archer.id, None,
                        launcher.id, old_arrow.id, encounter.time,
                        aim_mode='fixed', aim_position=(2.0, 0.0, 1.2), aim_radius_m=1.0,
                        id=f'catalogue/unspanned/{index}')
                    with self.assertRaisesRegex(ValueError, 'span Action'):
                        unopened.prepare_schedule(encounter)
                    span_seconds = {'Hand crossbow': 3, 'Light crossbow': 4,
                    'Heavy crossbow': 5}[weapon_type]
                    span = ReadyPreparationAction(encounter, archer.id, launcher.id,
                        'span', encounter.time, id=f'catalogue/span/{index}')
                    encounter.schedule_choice((span,)); encounter.step(span_seconds)
                    self.assertEqual(span.resolution.outcome, 'success')
                    wire = export_save(encounter)
                    child = r'''import json,sys
from native_persistence import load_save
from weapon import native_ready_preparation
world,enc,rng=load_save(open(sys.argv[1],'rb').read())
weapon=world.get_object_by_id(sys.argv[2])
record=native_ready_preparation(weapon)
assert record is not None and record['motion']=='span'
print(json.dumps({'weapon_id':weapon.id,'owner_id':record['owner_id'],
 'motion':record['motion'],'ready_action_id':record['ready_action_id'],
 'completed_at':record['completed_at'],'time':enc.time}))'''
                    with tempfile.TemporaryDirectory(prefix='crossbow-span-fresh-process-') as directory:
                        save_path=Path(directory)/'spanned.native.json'
                        save_path.write_bytes(wire)
                        process=subprocess.run([sys.executable,'-B','-c',child,
                            str(save_path),launcher.id],cwd=ROOT,
                            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',
                                PYTHONPATH=os.pathsep.join((str(ROOT/'src'),
                                    str(ROOT/'examples')))),capture_output=True,
                            text=True,timeout=30,check=False)
                    self.assertEqual(process.returncode,0,process.stderr)
                    restored_span=json.loads(process.stdout)
                    self.assertEqual(restored_span['weapon_id'],launcher.id)
                    self.assertEqual(restored_span['owner_id'],archer.id)
                    self.assertEqual(restored_span['ready_action_id'],span.id)
                    self.assertEqual(restored_span['completed_at'],span.end_time)
                    world, encounter, _rng = load_save(wire)
                    archer = world.get_object_by_id(archer.id)
                    target = world.get_object_by_id(target.id)
                    launcher = world.get_object_by_id(launcher.id)
                    from weapon import native_ready_preparation
                    self.assertEqual(native_ready_preparation(launcher)['motion'], 'span')
                ammo_type = profile.ammunition[0]
                if repeating_ammunition:
                    missile = repeating_ammunition[0]
                else:
                    missile = ObjectInstance(world.library.object_dictionary.get_object_definition(ammo_type),
                        f'{weapon_type} test ammunition', id=f'catalogue/ammo/{index}')
                    world.add_object(missile); encounter.add_object(missile.id)
                    archer.add_possession(missile.id); missile.parent_container_id = archer.id
                if profile.mechanism == 'hand-drawn':
                    self._nock_bow(encounter, archer, launcher, missile)
                elif profile.mechanism in ('manual-spanning', 'mechanical-spanning'):
                    archer.current.body_parts['left hand'] = missile.id
                    load = ReadyPreparationAction(encounter, archer.id, launcher.id,
                        'load', encounter.time, ammunition_id=missile.id)
                    encounter.schedule_choice((load,)); encounter.step(load.end_time-encounter.time)
                elif profile.mechanism == 'six-bolt-magazine':
                    span = ReadyPreparationAction(encounter, archer.id, launcher.id,
                        'span', encounter.time, id=f'catalogue/repeater-span/{index}')
                    encounter.schedule_choice((span,)); encounter.step(2)
                action = ShootAction(world, archer.id, None, launcher_id,
                    missile.id, encounter.time, aim_mode='fixed',
                    aim_position=(2.0, 0.0, 1.2), aim_radius_m=1.0,
                    id=f'catalogue/shoot/{index}')
                if repeating_ammunition:
                    from weapon import native_repeating_crossbow_magazine
                    self.assertEqual(native_repeating_crossbow_magazine(launcher)['ammunition_ids'],
                        tuple(bolt.id for bolt in repeating_ammunition))
                self._fund_bow_strategy(encounter, action); encounter.schedule_choice((action,)); encounter.step(action.end_time-encounter.time)
                self.assertEqual(action.resolution.outcome, 'released')
                self.assertIs(missile.__dict__.get('_projectile_flight') is not None, True)
                if profile.mechanism in ('manual-spanning', 'mechanical-spanning'):
                    from weapon import native_ready_preparation
                    self.assertIsNone(native_ready_preparation(launcher))
                    followup = ObjectInstance(world.library.object_dictionary
                        .get_object_definition(ammo_type),
                        f'{weapon_type} follow-up ammunition',
                        id=f'catalogue/followup/{index}')
                    world.add_object(followup); encounter.add_object(followup.id)
                    archer.add_possession(followup.id); followup.parent_container_id = archer.id
                    archer.current.body_parts['left hand'] = followup.id
                    second = ShootAction(world, archer.id, None, launcher_id,
                        followup.id, encounter.time + profile.between_release_seconds,
                        aim_mode='fixed', aim_position=(2.0, 0.0, 1.2), aim_radius_m=1.0,
                        id=f'catalogue/unspanned-followup/{index}')
                    with self.assertRaisesRegex(ValueError, 'span Action'):
                        second.prepare_schedule(encounter)
                    respan = ReadyPreparationAction(encounter, archer.id, launcher_id,
                        'span', encounter.time, id=f'catalogue/respan/{index}')
                    encounter.schedule_choice((respan,)); encounter.step(span_seconds)
                    self.assertEqual(respan.resolution.outcome, 'success')
                    load_again = ReadyPreparationAction(encounter, archer.id, launcher.id,
                        'load', encounter.time, ammunition_id=followup.id)
                    encounter.schedule_choice((load_again,)); encounter.step(load_again.end_time-encounter.time)
                    ready_release = encounter.time + profile.first_shot_seconds
                    required_release = action.end_time + profile.between_release_seconds
                    if ready_release < required_release:
                        encounter.step(required_release-ready_release)
                    second_start = encounter.time
                    legal = ShootAction(world, archer.id, None, launcher_id,
                        followup.id, second_start, aim_mode='fixed',
                        aim_position=(2.0, 0.0, 1.2), aim_radius_m=1.0,
                        id=f'catalogue/legal-respanned/{index}')
                    encounter.schedule_choice((legal,))
                    encounter.step(legal.end_time-encounter.time)
                    self.assertEqual(legal.resolution.outcome, 'released')
                    self.assertIsNone(native_ready_preparation(launcher))

    def test_r71_bow_actions_are_independently_timed_with_two_second_repeat_floor(self):
        from strategy import Strategy
        world, encounter, archer, target, bow, first = self._scene(strategy_pool=6)
        initial_nock = next(event for event in encounter.universe.event_history.values()
            if isinstance(event, ReadyPreparationAction) and event.ready_motion == 'nock')
        self.assertEqual(initial_nock.end_time-initial_nock.start_time, 2)
        first_shot = ShootAction(world, archer.id, None, bow.id, first.id,
            encounter.time, strategy=Strategy(timing=1), aim_mode='fixed',
            aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, id='shoot/cadence-first')
        self.assertEqual(first_shot.end_time-first_shot.start_time, 3)
        self._fund_bow_strategy(encounter, first_shot)
        encounter.schedule_choice((first_shot,))
        encounter.step(first_shot.end_time-encounter.time)
        self.assertEqual(first_shot.resolution.outcome, 'released')
        second = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Second war arrow', id='shoot/second-arrow')
        world.add_object(second); encounter.add_object(second.id)
        archer.add_possession(second.id); second.parent_container_id = archer.id
        nock = self._nock_bow(encounter, archer, bow, second,
                              strategy=Strategy(timing=1))
        self.assertEqual(nock.end_time-nock.start_time, 1)
        timed = ShootAction(world, archer.id, None, bow.id, second.id,
            encounter.time, strategy=Strategy(timing=6),
            aim_mode='fixed', aim_position=(20.0, 0.0, 1.2), aim_radius_m=1.0,
            id='shoot/cadence-timed')
        self.assertEqual(timed.end_time-timed.start_time, 1)
        timed.prepare_schedule(encounter)
        self.assertEqual(timed.end_time, first_shot.end_time+2)
        encounter.schedule_choice((timed,)); encounter.step(1)
        self.assertEqual(timed.resolution.outcome, 'released')

    def test_offhand_bow_applies_r61_penalty_and_ambidexterity_removes_it(self):
        from weapon import NATIVE_BOW_HANDEDNESS_TAG
        bonuses = {}
        for ambidextrous in (False, True):
            world, encounter, archer, _target, bow, missile = self._scene(seed=19)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            bow.current.tags[NATIVE_BOW_HANDEDNESS_TAG] = 'left'
            if ambidextrous:
                archer.current.tags['universe.native_ambidexterity_advantage'] = True
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed', aim_position=(5.0, 0.0, 1.2),
                aim_radius_m=1.0, id=f'shoot/offhand-{ambidextrous}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
            encounter.step(shot.end_time-encounter.time)
            bonuses[ambidextrous] = missile.__dict__['_projectile_flight'].attack_bonus
        self.assertEqual(bonuses[False] - bonuses[True], -3)

    def _scene(self, seed=5, strategy_pool=0, include_rng=False):
        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(seed)
        plant = encounter._choice_book.for_action('archery/plant')
        encounter._choice_book.undo(plant.id)
        target_definition = world.library.being_dictionary.get_object_definition('Human')
        target_definition.height = 69
        target = BeingInstance(target_definition, 'Shoot target', id='shoot/target')
        target.current.height = 69
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        world.add_object(target)
        encounter.add_being(target.id)
        encounter.mark_aware(archer.id, target.id)
        if strategy_pool:
            archer.current.skills.weapon_skills['Longbow'] = strategy_pool
        archer.weapons.append(bow.id)
        archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(
            world.library.object_dictionary.get_object_definition('Arrow (war)'),
            'War arrow', id='shoot/arrow')
        world.add_object(missile)
        encounter.add_object(missile.id)
        archer.add_possession(missile.id)
        missile.parent_container_id = archer.id
        self._nock_bow(encounter, archer, bow, missile)
        result = world, encounter, archer, target, bow, missile
        return result + (_rng,) if include_rng else result

    def test_one_native_shot_releases_same_arrow_and_resumes_after_save(self):
        world, encounter, archer, target, bow, missile = self._scene()
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, id='shoot/action')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time)
        self.assertEqual(shot.resolution.outcome, 'released')
        self.assertNotIn(missile.id, archer.possessions)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.source_action_id, shot.id)
        self.assertEqual(flight.attacker_id, archer.id)
        self.assertEqual(archer.get_weapon_skill_level('Longbow'), 0)
        self.assertGreater(flight.underdraw_fraction, 0.0)
        self.assertLessEqual(flight.underdraw_fraction, .10)
        from projectile_physics import half_normal_underdraw_fraction
        self.assertIn(flight.underdraw_quantile_d100, range(1, 101))
        self.assertEqual(flight.underdraw_fraction,
            half_normal_underdraw_fraction(
                quantile_d100=flight.underdraw_quantile_d100))
        from dataclasses import replace
        legacy_flight = replace(flight, underdraw_quantile_d100=None)
        self.assertEqual(legacy_flight.underdraw_fraction,
            flight.underdraw_fraction)
        mass = missile.current.weight * POUNDS_TO_KILOGRAMS
        self.assertAlmostEqual(math.sqrt(sum(v*v for v in flight.velocity_m_s)),
            launch_speed_m_s(effective_energy_j=PROFILES['Longbow'].energy_j,
                             projectile_mass_kg_value=mass)
            * (1.0-flight.underdraw_fraction))
        wire = export_save(encounter)
        restored_world, restored_encounter, _rng = load_save(wire)
        restored_missile = restored_world.get_object_by_id(missile.id)
        restored_target = restored_world.get_object_by_id(target.id)
        restored_encounter.step(1)
        restored_flight = restored_missile.__dict__['_projectile_flight']
        self.assertEqual(restored_flight.source_action_id, shot.id)
        self.assertEqual(restored_flight.underdraw_quantile_d100,
            flight.underdraw_quantile_d100)
        self.assertIn(restored_flight.impact_outcome,
                      ('hit', 'feature_miss_incidental', 'object_contact',
                       'terminal_surface_contact', 'location_reached',
                       'accurate_no_contact'))
        self.assertEqual(restored_flight.status,
            'landed' if (restored_flight.impact_outcome == 'hit'
                or restored_flight.collision_object_id is not None) else 'in_flight')
        if restored_flight.status == 'in_flight':
            before = restored_flight.position_at(restored_encounter.time)
            restored_encounter.step(1)
            continued_flight = restored_missile.__dict__['_projectile_flight']
            self.assertEqual(continued_flight.status, 'in_flight')
            self.assertNotEqual(before, continued_flight.position_at(restored_encounter.time))
        self.assertIsNone(world.get_object_by_id(missile.id).__dict__.get('_duplicate_projectile'))
        child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
w,e,_=load_save(Path(sys.argv[1]).read_bytes())
a=w.get_object_by_id(sys.argv[2]);t=w.get_object_by_id(sys.argv[3])
e.step(1);f=a.__dict__['_projectile_flight']
print(json.dumps({'action':f.source_action_id,'status':f.status,
 'outcome':f.impact_outcome,'target_hp':t.current.hit_points,
 'underdraw_quantile_d100':f.underdraw_quantile_d100,
 'arrow_id':a.id},sort_keys=True))'''
        with tempfile.TemporaryDirectory(prefix='shoot-flight-') as directory:
            save_path = Path(directory) / 'shoot.native.json'
            save_path.write_bytes(wire)
            result = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), missile.id, target.id], cwd=ROOT,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                         PYTHONPATH=str(ROOT / 'src')),
                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        continued = json.loads(result.stdout)
        self.assertEqual(continued['action'], shot.id)
        self.assertEqual(continued['arrow_id'], missile.id)
        self.assertEqual(continued['underdraw_quantile_d100'],
            flight.underdraw_quantile_d100)
        self.assertEqual(continued['outcome'], restored_flight.impact_outcome)
        self.assertEqual(continued['target_hp'], restored_target.current.hit_points)

    def test_shoot_release_publication_rolls_back_and_retries_identically(self):
        from unittest.mock import patch
        import atomic_publication
        world, encounter, archer, bow, _old_arrow, _tower, rng, _ = build_scene(seed=13)
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        target_definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(target_definition, 'Rollback target', id='shoot/rollback-target')
        target.current.height = 69
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        world.add_object(target); encounter.add_being(target.id)
        archer.weapons.append(bow.id); archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Rollback arrow', id='shoot/rollback-arrow')
        world.add_object(missile); encounter.add_object(missile.id)
        archer.add_possession(missile.id); missile.parent_container_id = archer.id
        self._nock_bow(encounter, archer, bow, missile)
        action = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=.5, id='shoot/rollback-release')
        self._fund_bow_strategy(encounter, action); encounter.schedule_choice((action,))
        encounter.step(action.end_time-encounter.time-1)
        before = (encounter.time, tuple(archer.possessions),
            tuple(encounter.pending_action_list), tuple(encounter.finished_action_list),
            action.resolution, missile.__dict__.get('_projectile_flight'), rng.state,
            tuple(encounter.__dict__.get('_atomic_interval_history', ())))
        publisher = atomic_publication.publish_interval_candidate
        def inject(owner, candidate, **kwargs):
            if candidate.boundary == action.end_time:
                kwargs['_fail_after'] = 'targets'
            return publisher(owner, candidate, **kwargs)
        with patch.object(atomic_publication, 'publish_interval_candidate', inject):
            with self.assertRaises(atomic_publication.PublicationFailure) as caught:
                encounter.step(1)
        self.assertEqual(caught.exception.phase, 'targets')
        self.assertFalse(caught.exception.rollback_errors)
        after = (encounter.time, tuple(archer.possessions),
            tuple(encounter.pending_action_list), tuple(encounter.finished_action_list),
            action.resolution, missile.__dict__.get('_projectile_flight'), rng.state,
            tuple(encounter.__dict__.get('_atomic_interval_history', ())))
        self.assertEqual(after, before)
        encounter.recover_transactional_progression(caught.exception.recovery_token)
        encounter.step(1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertEqual(flight.source_action_id, action.id)
        self.assertNotIn(missile.id, archer.possessions)

    def test_shoot_impact_publication_rolls_back_and_retries_identically(self):
        from unittest.mock import patch
        import atomic_publication
        from spatial.geometry import AxisAlignedBox

        def setup():
            world, encounter, archer, bow, _old_arrow, _tower, rng, _ = build_scene(seed=29)
            archer.current.skills.weapon_skills['Longbow'] = 20
            encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
            archer.weapons.append(bow.id)
            archer.set_body_part_holds_object('right hand', bow.id)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            blocker = ObjectInstance(world.library.object_dictionary
                .get_object_definition('Rock'), 'Rollback impact blocker',
                id='shoot/impact-blocker')
            blocker.set_position(CartesianPosition(10.0, 0.0, 1.0))
            blocker.set_geometry(AxisAlignedBox(1.0, 3.0, 2.0))
            from projectile_physics import COLLISION_PROFILE_TAG
            blocker.current.tags[COLLISION_PROFILE_TAG] = (
                'arrow_masonry_no_penetration')
            world.add_object(blocker); encounter.add_object(blocker.id)
            missile = ObjectInstance(world.library.object_dictionary
                .get_object_definition('Arrow (war)'), 'Rollback impact arrow',
                id='shoot/impact-arrow')
            world.add_object(missile); encounter.add_object(missile.id)
            archer.add_possession(missile.id); missile.parent_container_id = archer.id
            self._nock_bow(encounter, archer, bow, missile)
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
                aim_radius_m=1.0, strategy=Strategy(attack=20),
                id='shoot/rollback-impact')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time)
            return world, encounter, archer, missile, blocker, rng, shot

        world, encounter, archer, missile, blocker, rng, shot = setup()
        flight = missile.__dict__['_projectile_flight']
        before = (encounter.time, missile.get_position(), flight, blocker.current.hit_points,
            tuple(missile.__dict__['_atomic_projectile_history']), rng.state,
            tuple(encounter._atomic_interval_history))
        publisher = atomic_publication.publish_interval_candidate
        def inject(owner, candidate, **kwargs):
            if candidate.boundary == shot.end_time + 1:
                kwargs['_fail_after'] = 'targets'
            return publisher(owner, candidate, **kwargs)
        with patch.object(atomic_publication, 'publish_interval_candidate', inject):
            with self.assertRaises(atomic_publication.PublicationFailure) as caught:
                encounter.step(1)
        self.assertEqual(caught.exception.phase, 'targets')
        self.assertFalse(caught.exception.rollback_errors)
        after = (encounter.time, missile.get_position(),
            missile.__dict__['_projectile_flight'], blocker.current.hit_points,
            tuple(missile.__dict__['_atomic_projectile_history']), rng.state,
            tuple(encounter._atomic_interval_history))
        self.assertEqual(after, before)
        encounter.recover_transactional_progression(caught.exception.recovery_token)
        encounter.step(1)
        retried = (missile.__dict__['_projectile_flight'], blocker.current.hit_points,
                   rng.state)

        _base_world, baseline, _base_archer, base_missile, base_blocker, base_rng, _base_shot = setup()
        baseline.step(1)
        expected = (base_missile.__dict__['_projectile_flight'],
                    base_blocker.current.hit_points, base_rng.state)
        self.assertEqual(retried, expected)
        self.assertEqual(retried[0].impact_outcome, 'object_contact')
        self.assertIsNone(retried[0].collision_object_id)
        self.assertTrue(any(row[2] == blocker.id and row[1] == 'rebound'
            for row in retried[0].collision_receipts))

    def test_pending_and_post_impact_shoot_restore_in_fresh_processes(self):
        from spatial.geometry import AxisAlignedBox

        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(seed=307)
        archer.current.skills.weapon_skills['Longbow'] = 20
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        archer.weapons.append(bow.id)
        archer.set_body_part_holds_object('right hand', bow.id)
        blocker = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Rock'), 'Fresh process Shoot blocker',
            id='shoot/fresh-process-blocker')
        blocker.set_position(CartesianPosition(10.0, 0.0, 1.2))
        blocker.set_geometry(AxisAlignedBox(1.0, 2.0, 2.0))
        from projectile_physics import COLLISION_PROFILE_TAG
        blocker.current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_masonry_no_penetration')
        world.add_object(blocker); encounter.add_object(blocker.id)
        missile = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Fresh process arrow',
            id='shoot/fresh-process-arrow')
        world.add_object(missile); encounter.add_object(missile.id)
        archer.add_possession(missile.id); missile.parent_container_id = archer.id
        self._nock_bow(encounter, archer, bow, missile)
        action = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, strategy=Strategy(attack=20), aim_mode='fixed',
            aim_position=(20.0, 0.0, 1.2), aim_radius_m=1.0,
            id='shoot/fresh-process-action')
        self._fund_bow_strategy(encounter, action); encounter.schedule_choice((action,))
        pending_wire = export_save(encounter)
        child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save,export_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
action_id,missile_id,blocker_id,out_path=sys.argv[2:]
pending=enc.choice_for_action(action_id)
assert pending is not None and pending.state in ('accepted','executing')
enc.step(5)
action=world.get_event_by_id(action_id)
assert action is not None and action.resolution is not None
missile=world.get_object_by_id(missile_id)
flight=missile.__dict__['_projectile_flight']
assert flight.impact_outcome=='object_contact' and any(row[2]==blocker_id and row[1]=='rebound' for row in flight.collision_receipts)
Path(out_path).write_bytes(export_save(enc))
print(json.dumps({'time':enc.time,'action_outcome':action.resolution.outcome,
 'missile_id':missile.id,'status':flight.status,'impact':flight.impact_outcome,
 'blocker_id':flight.collision_receipts[-1][2],'collision_time':flight.collision_receipts[-1][3],
 'collision_position':flight.collision_receipts[-1][5:8]}))'''
        restore_child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
missile=world.get_object_by_id(sys.argv[2])
flight=missile.__dict__['_projectile_flight']
assert flight.status=='landed' and flight.impact_outcome=='object_contact' and any(row[2]==sys.argv[3] and row[1]=='rebound' for row in flight.collision_receipts)
print(json.dumps({'time':enc.time,'missile_id':missile.id,'status':flight.status,
 'impact':flight.impact_outcome,'blocker_id':flight.collision_receipts[-1][2],
 'collision_time':flight.collision_receipts[-1][3],
 'collision_position':flight.collision_receipts[-1][5:8]}))'''
        with tempfile.TemporaryDirectory(prefix='native-shoot-persistence-') as directory:
            pending_path=Path(directory)/'pending.native.json'
            terminal_path=Path(directory)/'terminal.native.json'
            pending_path.write_bytes(pending_wire)
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',
                PYTHONPATH=os.pathsep.join((str(ROOT/'src'),str(ROOT/'examples'))))
            continued=subprocess.run([sys.executable,'-B','-c',child,
                str(pending_path),action.id,missile.id,blocker.id,str(terminal_path)],
                cwd=ROOT,env=env,capture_output=True,text=True,timeout=45,check=False)
            self.assertEqual(continued.returncode,0,continued.stderr)
            first=json.loads(continued.stdout)
            restored=subprocess.run([sys.executable,'-B','-c',restore_child,
                str(terminal_path),missile.id,blocker.id],cwd=ROOT,env=env,
                capture_output=True,text=True,timeout=45,check=False)
        self.assertEqual(restored.returncode,0,restored.stderr)
        terminal=json.loads(restored.stdout)
        self.assertEqual(first['missile_id'],missile.id)
        self.assertEqual(first['status'],'landed')
        self.assertEqual(first['blocker_id'],blocker.id)
        self.assertEqual(terminal, {key:first[key] for key in terminal})

    def test_fixed_location_shot_has_no_target_identity_and_persists_aim_receipt(self):
        world, encounter, archer, _target, bow, missile = self._scene(seed=8)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(10.0, 0.0, 1.2),
            aim_radius_m=.5, id='shoot/fixed-location')
        shot.prepare_schedule(encounter)
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time)
        self.assertEqual(shot.resolution.outcome, 'released')
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.aim_mode, 'fixed')
        self.assertIsNone(flight.target_id)
        self.assertEqual(flight.aim_position, (10.0, 0.0, 1.2))
        self.assertIsNone(flight.accuracy_total)
        self.assertIsNone(flight.accuracy_dc)
        self.assertEqual(flight.accuracy_model, 'rayleigh-d100-v1')
        self.assertIn(flight.dispersion_quantile_d100, range(1, 101))
        wire = export_save(encounter)
        restored_world, restored_encounter, _rng = load_save(wire)
        restored_flight = restored_world.get_object_by_id(missile.id).__dict__[
            '_projectile_flight']
        self.assertEqual(restored_flight.aim_mode, 'fixed')
        self.assertEqual(restored_flight.aim_position, flight.aim_position)
        self.assertEqual(restored_flight.release_aim_position, flight.release_aim_position)
        restored_encounter.step(1)
        continued = restored_world.get_object_by_id(missile.id).__dict__[
            '_projectile_flight']
        self.assertIn(continued.impact_outcome,
            ('location_reached', 'accurate_no_contact', 'hit',
             'object_contact', 'terminal_surface_contact'))

    def test_tracked_shot_refuses_awareness_without_observer_position_evidence(self):
        world, encounter, archer, target, bow, missile = self._scene(seed=9)
        archer.__dict__.pop('_arena_perception_ledger', None)
        shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, id='shoot/no-observer-evidence')
        with self.assertRaisesRegex(ValueError, 'perceived target'):
            shot.prepare_schedule(encounter)

    def test_authored_feature_contact_and_incidental_body_contact_are_distinct(self):
        from archery_features import define_archery_feature
        world, encounter, archer, target, bow, missile = self._scene(seed=5)
        define_archery_feature(target, 'private_eye', offset_m=(-1.2, 0.0, 1.5),
            radius_m=.5, observer_ids=('different-observer',))
        hidden_aim = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, aim_feature_id='private_eye', id='shoot/private-feature')
        with self.assertRaisesRegex(ValueError, 'perceived target'):
            hidden_aim.prepare_schedule(encounter)
        outcomes = []
        for label, radius in (('contact', .6), ('incidental', .05)):
            world, encounter, archer, target, bow, missile = self._scene(seed=5, strategy_pool=50)
            target.set_position(CartesianPosition(5.0, 0.0, 0.0))
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger
            ledger = ArenaPerceptionLedger(archer.id)
            archer._arena_perception_ledger = ledger
            evidence = ArenaPerceptionEvidence(archer.id, target.id, 'being',
                target.name, target.current.obj_type, target.get_position(),
                'present', encounter.time, time=encounter.time)
            ledger._current[target.id] = evidence
            ledger._history.append(evidence)
            define_archery_feature(target, 'right_eye', offset_m=(-1.2, 0.0, 1.5),
                                   radius_m=radius, observer_ids=(archer.id,))
            shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
                encounter.time, aim_feature_id='right_eye',
                strategy=Strategy(attack=50), id=f'shoot/feature-{label}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
            if '_projectile_flight' not in missile.__dict__:
                self.fail(f'feature shot did not release: {shot.resolution!r}')
            flight = missile.__dict__['_projectile_flight']
            self.assertEqual(flight.collision_object_id, target.id, repr(flight))
            self.assertLess(target.current.hit_points, 10)
            outcomes.append(flight.impact_outcome)
        self.assertEqual(outcomes, ['feature_miss_incidental', 'feature_miss_incidental'])

    def test_tracked_shot_physically_contacts_an_authored_tiny_being_feature(self):
        from archery_features import define_archery_feature
        from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger

        world, encounter, archer, target, bow, missile = self._scene(
            seed=5, strategy_pool=50)
        target.current.height = 6.0
        target.size_category = 'tiny'
        target.set_position(CartesianPosition(5.0, 0.0, 0.0))
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        ledger = ArenaPerceptionLedger(archer.id)
        archer._arena_perception_ledger = ledger
        evidence = ArenaPerceptionEvidence(archer.id, target.id, 'being',
            target.name, target.current.obj_type, target.get_position(),
            'present', encounter.time, time=encounter.time)
        ledger._current[target.id] = evidence
        ledger._history.append(evidence)
        define_archery_feature(target, 'tiny_center',
            offset_m=(-.27, 0.0, .14), radius_m=.08,
            observer_ids=(archer.id,))
        shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, aim_feature_id='tiny_center',
            strategy=Strategy(attack=50), id='shoot/tiny-being-feature')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time + 1)

        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.aim_feature_id, 'tiny_center')
        self.assertEqual(flight.impact_outcome, 'hit')
        self.assertEqual(flight.collision_object_id, target.id)
        self.assertLess(target.current.hit_points, 10)

    def test_fixed_location_aim_is_motion_independent_but_contact_is_physical(self):
        outcomes = []
        for label, start_y in (('arrives', 1.0), ('late', 10.0)):
            world, encounter, archer, target, bow, missile = self._scene(seed=23, strategy_pool=10)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            target.set_position(CartesianPosition(10.0, start_y, 0.0))
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed', aim_position=(10.0, 0.0, 1.2),
                aim_radius_m=10.0, strategy=Strategy(attack=10),
                id=f'shoot/fixed-{label}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time)
            encounter.step(1, velocities={target.id: (0.0, -5.0, 0.0)})
            flight = missile.__dict__['_projectile_flight']
            outcomes.append(flight)
        early, late = outcomes
        self.assertEqual(early.accuracy_total, late.accuracy_total)
        self.assertEqual(early.accuracy_dc, late.accuracy_dc)
        self.assertEqual(early.release_aim_position, late.release_aim_position)
        self.assertEqual(early.dispersion_quantile_d100,
                         late.dispersion_quantile_d100)
        self.assertEqual(early.velocity_m_s, late.velocity_m_s)
        self.assertEqual(early.collision_object_id, 'shoot/target')
        self.assertIsNone(late.collision_object_id)
        self.assertIn(late.impact_outcome, ('location_reached', 'accurate_no_contact'))

    def test_distinct_accuracy_margins_produce_distinct_seeded_dispersion(self):
        results = []
        for seed, allocation in ((5, 0), (6, 4)):
            world, encounter, archer, target, bow, missile = self._scene(seed=seed)
            target.set_position(CartesianPosition(10.0, 10.0, 0.0))
            archer.current.skills.weapon_skills['Longbow'] = 10
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 20.0, 0.0))
            declared = (10.0, 0.0, 1.2)
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed', aim_position=declared,
                aim_radius_m=.05, strategy=Strategy(attack=allocation),
                id=f'shoot/dispersion-{seed}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time)
            flight = missile.__dict__['_projectile_flight']
            self.assertIsNone(flight.accuracy_success)
            results.append((flight.dispersion_sigma_degrees,
                            flight.dispersion_angle_degrees))
        self.assertGreater(results[0][0], results[1][0])

    def test_native_accuracy_allocation_sweep_covers_zero_through_twenty(self):
        observed = []
        for allocation in range(21):
            with self.subTest(accuracy_points=allocation):
                world, encounter, archer, _target, bow, missile = self._scene(
                    seed=800+allocation, strategy_pool=50)
                archer.current.skills.weapon_skills['Longbow'] = 20
                world.get_object_by_id('archery/cover-bearer').set_position(
                    CartesianPosition(0.0, 20.0, 0.0))
                shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                    encounter.time, aim_mode='fixed',
                    aim_position=(10.0, 0.0, 1.2), aim_radius_m=.05,
                    strategy=Strategy(attack=allocation),
                    id=f'shoot/accuracy-sweep-{allocation}')
                self._fund_bow_strategy(encounter, shot)
                encounter.schedule_choice((shot,))
                encounter.step(shot.end_time-encounter.time)
                flight = missile.__dict__['_projectile_flight']
                expected_sigma = .43 * 2.0 ** (-allocation/4.0)
                self.assertEqual(flight.dispersion_sigma_degrees,
                                 expected_sigma)
                self.assertIn(flight.dispersion_quantile_d100, range(1, 101))
                from projectile_physics import rayleigh_deviation_degrees
                expected_angle = rayleigh_deviation_degrees(
                    quantile_d100=flight.dispersion_quantile_d100,
                    accuracy_points=allocation)
                self.assertEqual(flight.dispersion_angle_degrees,
                                 expected_angle)
                self.assertGreaterEqual(flight.dispersion_angle_degrees, 0)
                self.assertIsNone(flight.accuracy_success)
                observed.append(flight.dispersion_sigma_degrees)
        self.assertEqual(observed, sorted(observed, reverse=True))

    def test_untrained_underdraw_keeps_nominal_aim_but_changes_physical_impact(self):
        flights = {}
        for label, weapon_skill in (('untrained', 0), ('trained', 1)):
            world, encounter, archer, _target, bow, missile = self._scene(
                seed=920, strategy_pool=0)
            if weapon_skill:
                archer.current.skills.weapon_skills['Longbow'] = weapon_skill
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed',
                aim_position=(20.0, 0.0, 1.2), aim_radius_m=1.0,
                strategy=Strategy(), id=f'shoot/underdraw-{label}')
            self._fund_bow_strategy(encounter, shot)
            encounter.schedule_choice((shot,))
            encounter.step(shot.end_time-encounter.time)
            flights[label] = missile.__dict__['_projectile_flight']

        untrained, trained = flights['untrained'], flights['trained']
        self.assertEqual(untrained.release_aim_position,
                         trained.release_aim_position)
        self.assertEqual(untrained.dispersion_quantile_d100,
                         trained.dispersion_quantile_d100)
        self.assertEqual(untrained.dispersion_angle_degrees,
                         trained.dispersion_angle_degrees)
        self.assertEqual(untrained.dispersion_heading_degrees,
                         trained.dispersion_heading_degrees)
        self.assertGreater(untrained.underdraw_fraction, 0)
        self.assertEqual(trained.underdraw_fraction, 0)
        untrained_speed = math.dist((0, 0, 0), untrained.velocity_m_s)
        trained_speed = math.dist((0, 0, 0), trained.velocity_m_s)
        self.assertAlmostEqual(untrained_speed,
            trained_speed*(1-untrained.underdraw_fraction))
        self.assertNotEqual(untrained.impact_time, trained.impact_time)
        self.assertNotEqual(untrained.landing_position,
                            trained.landing_position)

    def test_native_zero_pool_shoot_handles_extreme_d100_without_hit_roll(self):
        import random
        from strategy import Strategy
        from projectile_physics import rayleigh_deviation_degrees

        for quantile, seed in ((1, 139), (100, 23)):
            with self.subTest(quantile=quantile):
                world, encounter, archer, _target, bow, missile, rng = self._scene(
                    seed=1000+quantile, strategy_pool=0, include_rng=True)
                rng.state = random.Random(seed).getstate()
                world.get_object_by_id('archery/cover-bearer').set_position(
                    CartesianPosition(0.0, 10.0, 0.0))
                shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                    encounter.time, aim_mode='fixed',
                    aim_position=(20.0, 0.0, 1.2), aim_radius_m=1.0,
                    strategy=Strategy(), id=f'shoot/endpoint-{quantile}')
                self.assertEqual((shot.strategy.attack, shot.strategy.defense,
                    shot.strategy.timing, shot.strategy.extra_damage), (0, 0, 0, 0))
                encounter.schedule_choice((shot,))
                encounter.step(shot.end_time-encounter.time)
                flight = missile.__dict__['_projectile_flight']
                self.assertEqual(flight.dispersion_quantile_d100, quantile)
                self.assertEqual(flight.dispersion_angle_degrees,
                    rayleigh_deviation_degrees(quantile_d100=quantile,
                                                accuracy_points=0))
                self.assertIsNone(flight.accuracy_success)
                self.assertIsNone(flight.accuracy_total)
                self.assertIsNone(flight.accuracy_dc)
                self.assertIsNone(flight.impact_outcome)
                for _ in range(12):
                    if flight.impact_outcome is not None:
                        break
                    encounter.step(1)
                    flight = missile.__dict__['_projectile_flight']
                self.assertIsNotNone(flight.impact_outcome)
                self.assertIsNone(flight.accuracy_success)
                self.assertNotIn(flight.impact_outcome,
                    ('critical_hit', 'fatal_hit', 'fumble'))

    def test_tracked_aim_predicts_only_from_observed_position_history(self):
        from action_evaluation import _tracked_observation_prediction
        accelerating = ((0.0, 20.0, 0.0, 0.0), (1.0, 21.0, 0.0, 0.0),
                        (2.0, 23.0, 0.0, 0.0))
        decelerating = ((0.0, 20.0, 0.0, 0.0), (1.0, 22.0, 0.0, 0.0),
                        (2.0, 23.0, 0.0, 0.0))
        fast = _tracked_observation_prediction(accelerating, 3.0)
        slow = _tracked_observation_prediction(decelerating, 3.0)
        self.assertEqual(fast[0][0], 25.5)
        self.assertEqual(slow[0][0], 23.5)
        self.assertNotEqual(fast, slow)

    def test_tracked_shot_lead_uses_only_its_three_observed_positions(self):
        from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger
        results = []
        for label, positions in (
                ('steady', (19.0, 19.5, 20.0)),
                ('changing', (18.0, 19.0, 20.0))):
            world, encounter, archer, target, bow, missile = self._scene(seed=41, strategy_pool=50)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            target.set_position(CartesianPosition(20.0, 0.0, 0.0))
            encounter.step(2)
            ledger = ArenaPerceptionLedger(archer.id)
            archer._arena_perception_ledger = ledger
            samples = []
            # Encounter setup has already advanced to t=5. Keep these samples
            # recent so the native t=5 observation does not correctly evict
            # the oldest fixture row before release.
            first_observation_time = encounter.time - len(positions)
            for boundary, x in enumerate(positions):
                evidence = ArenaPerceptionEvidence(archer.id, target.id,
                    'being', target.name, target.current.obj_type,
                    CartesianPosition(x, 0.0, 0.0), 'present', boundary,
                    time=float(first_observation_time + boundary))
                samples.append(evidence)
                ledger._history.append(evidence)
            ledger._current[target.id] = samples[-1]
            shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
                encounter.time, strategy=Strategy(attack=50), id=f'shoot/lead-{label}')
            self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
            flight = missile.__dict__['_projectile_flight']
            results.append(flight)
        self.assertNotEqual(results[0].prediction_acceleration,
                            results[1].prediction_acceleration)
        self.assertNotEqual(results[0].release_aim_position,
                            results[1].release_aim_position)
        self.assertEqual(len(results[0].prediction_samples), 3)
        self.assertEqual(len(results[1].prediction_samples), 3)

    def test_tracked_shot_uses_observed_motion_for_later_physical_contact(self):
        from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger

        world, encounter, archer, target, bow, missile = self._scene(
            seed=41, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 20.0, 0.0))
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        encounter.step(2)
        ledger = ArenaPerceptionLedger(archer.id)
        archer._arena_perception_ledger = ledger
        samples = []
        for boundary, x in enumerate((17.0, 18.0, 19.0)):
            evidence = ArenaPerceptionEvidence(archer.id, target.id,
                'being', target.name, target.current.obj_type,
                CartesianPosition(x, 0.0, 0.0), 'present', boundary,
                time=float(boundary))
            samples.append(evidence)
            ledger._history.append(evidence)
        ledger._current[target.id] = samples[-1]
        shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, strategy=Strategy(attack=50),
            id='shoot/tracked-moving-contact')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time,
            velocities={target.id: (1.0, 0.0, 0.0)})
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.aim_mode, 'tracked')
        self.assertEqual(flight.prediction_samples,
            ((5.0, 21.0, 0.0, 0.0), (6.0, 22.0, 0.0, 0.0),
             (7.0, 23.0, 0.0, 0.0)))
        self.assertGreater(flight.release_aim_position[0],
                           target.get_position().x)

        encounter.step(1, velocities={target.id: (1.0, 0.0, 0.0)})
        resolved = missile.__dict__['_projectile_flight']
        self.assertEqual(resolved.impact_outcome, 'hit')
        self.assertEqual(resolved.collision_object_id, target.id)
        self.assertLess(target.current.hit_points, 10)

    def test_continuous_being_capsule_contact_stops_shoot(self):
        world, encounter, archer, target, bow, missile = self._scene(seed=5, strategy_pool=10)
        from strategy import Strategy
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=10), id='shoot/moving-target')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time)
        encounter.step(1, velocities={target.id: (1.0, 0.0, 0.0)})
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'hit')
        self.assertIsNotNone(world.get_object_by_id(flight.collision_object_id))
        self.assertNotEqual(flight.collision_object_id, target.id)
        self.assertLess(flight.collision_time, flight.impact_time)
        self.assertEqual(target.current.hit_points, 10)

    def test_stationary_projectile_contact_is_defense_level_independent(self):
        contacts = []
        for label, dexterity, armor_class in (
                ('low-defense', 1, 2), ('high-defense', 100, 99)):
            world, encounter, archer, target, bow, missile = self._scene(
                seed=23, strategy_pool=10)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 20.0, 0.0))
            target.current.abilities.set_ability('DEX', dexterity)
            target.current.armor_class = armor_class
            shot = ShootAction(world, archer.id, None, bow.id, missile.id,
                encounter.time, aim_mode='fixed',
                aim_position=(20.0, 0.0, 1.2), aim_radius_m=1.0,
                strategy=Strategy(attack=10), id=f'shoot/defense-level-{label}')
            self._fund_bow_strategy(encounter, shot)
            encounter.schedule_choice((shot,))
            encounter.step(shot.end_time - encounter.time)
            while missile.__dict__['_projectile_flight'].impact_outcome is None:
                encounter.step(1)
            flight = missile.__dict__['_projectile_flight']
            contacts.append((flight.impact_outcome, flight.collision_object_id,
                flight.collision_time, flight.collision_position,
                target.current.hit_points))
        self.assertEqual(contacts[0], contacts[1])
        self.assertEqual(contacts[0][0], 'hit')
        self.assertEqual(contacts[0][1], 'shoot/target')

    def test_planted_tower_intercepts_before_shot_target(self):
        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(seed=5)
        target_definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(target_definition, 'Behind cover', id='shoot/behind-cover')
        target.current.height = 69
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        world.add_object(target); encounter.add_being(target.id)
        encounter.mark_aware(archer.id, target.id)
        archer.weapons.append(bow.id); archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(world.library.object_dictionary.get_object_definition('Arrow (war)'),
            'Intercepted arrow', id='shoot/intercepted-arrow')
        world.add_object(missile); encounter.add_object(missile.id)
        archer.add_possession(missile.id); missile.parent_container_id = archer.id
        self._nock_bow(encounter, archer, bow, missile)
        encounter.step(2)  # Commit the separate plant Action before the shot.
        bearer = world.get_object_by_id('archery/cover-bearer')
        encounter.step(1, velocities={bearer.id: (0.0, 10.0, 0.0)})
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, id='shoot/tower-intercept')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'shield_blocked')
        self.assertIsNotNone(flight.collision_time)
        self.assertEqual(target.current.hit_points, 10)

    def test_shoot_contact_applies_ordinary_shield_durability_and_armor(self):
        from archery_physics import (ARCHERY_PROFILE_TAG, POUNDS_TO_KILOGRAMS,
                                     launch_speed_m_s)
        import atomic_publication
        world, encounter, archer, target, bow, missile = self._scene(seed=116, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        missile.current.weight = .18  # nearest native 0.01 lb mass resolution to 80 g
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        shield_id = world.make_weapon_for_being(target.id, 'Small shield', 'Shoot Target Shield')
        from projectile_physics import COLLISION_PROFILE_TAG
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_leather_limewood_9mm')
        world.arm_being(target.id, shield_id, 'shield hand')
        armor_id = world.make_armor_for_being(target.id, 'Leather armor', 'Shoot Target Armor')
        encounter.add_object(shield_id)
        encounter.add_object(armor_id)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50), id='shoot/protected-target')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time + 2)
        flight = missile.__dict__['_projectile_flight']
        expected_speed = launch_speed_m_s(effective_energy_j=115.0,
            projectile_mass_kg_value=missile.current.weight*POUNDS_TO_KILOGRAMS)
        self.assertAlmostEqual(math.sqrt(sum(value*value
            for value in flight.velocity_m_s)), expected_speed, places=8)
        self.assertEqual(flight.impact_outcome, 'hit')
        shield_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), shot.id)
        armor_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(armor_id), shot.id)
        protections = [row.effect for row in shield_effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'shield']
        self.assertEqual(len(protections), 1)
        durability = [row.effect.amount for row in shield_effects
            if row.effect.__class__.__name__ == 'DamageEffect'
            and row.effect.component == 'shield']
        self.assertEqual(durability, [])
        self.assertTrue(any(row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'armor' for row in armor_effects))
        self.assertEqual(flight.collision_receipts[-1][0],
            'arrow_leather_limewood_9mm')
        self.assertEqual(flight.embedded_in_target_id, shield_id)
        encounter.step(1, velocities={target.id: (.25, 0.0, 0.0)})
        self.assertEqual(missile.get_position(), target.get_position())
        restored_world, _restored_encounter, _restored_rng = load_save(
            export_save(encounter))
        restored_arrow = restored_world.get_object_by_id(missile.id)
        restored_target = restored_world.get_object_by_id(target.id)
        self.assertEqual(restored_arrow.__dict__['_projectile_flight'],
            missile.__dict__['_projectile_flight'])
        self.assertEqual(restored_arrow.get_position(),
            restored_target.get_position())

    def test_80g_115j_shoot_rebounds_from_profiled_carried_steel_shield(self):
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG

        world, encounter, archer, target, bow, missile = self._scene(
            seed=116, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        missile.current.weight = .18
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        shield_id = world.make_weapon_for_being(target.id, 'Small shield',
            'Shoot Target Steel Shield')
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_supported_steel_1mm')
        world.arm_being(target.id, shield_id, 'shield hand')
        armor_id = world.make_armor_for_being(target.id, 'Leather armor',
            'Shoot Target Steel Shield Armor')
        encounter.add_object(shield_id)
        encounter.add_object(armor_id)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50),
            id='shoot/protected-steel-shield')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time+2)

        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_id, None)
        self.assertEqual(flight.collision_receipts[-1][0],
            'arrow_supported_steel_1mm')
        self.assertEqual(flight.collision_receipts[-1][2], shield_id)
        self.assertEqual(flight.collision_receipts[-1][1], 'rebound')
        self.assertTrue(flight.trajectory_segments)
        self.assertIsNone(flight.embedded_in_target_id)
        self.assertEqual(missile.id, 'shoot/arrow')
        self.assertEqual(flight.status, 'landed')
        restored_world, _restored_encounter, _restored_rng = load_save(
            export_save(encounter))
        restored_missile = restored_world.get_object_by_id(missile.id)
        self.assertEqual(restored_missile.id, missile.id)
        self.assertEqual(restored_missile.__dict__['_projectile_flight'], flight)

    def test_native_shoot_can_be_blocked_from_same_boundary_observation(self):
        from archery_physics import (ARCHERY_PROFILE_TAG, POUNDS_TO_KILOGRAMS,
                                     launch_speed_m_s)
        import atomic_publication
        from arena_perception import initialize_arena_perception
        from melee_defense import MeleeDefense
        from unittest.mock import patch
        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(seed=116)
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        target = encounter.get_being('archery/cover-bearer')
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        target.current.height = 69
        shield_id = world.make_weapon_for_being(target.id, 'Buckler', 'Shoot Block buckler')
        from projectile_physics import COLLISION_PROFILE_TAG
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_leather_limewood_9mm')
        world.arm_being(target.id, shield_id, 'shield hand')
        armor_id = world.make_armor_for_being(target.id, 'Leather armor', 'Shoot Block armor')
        encounter.add_object(shield_id); encounter.add_object(armor_id)
        archer.current.skills.weapon_skills['Longbow'] = 50
        archer.weapons.append(bow.id)
        archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Block test arrow', id='shoot/block-arrow')
        world.add_object(missile); encounter.add_object(missile.id)
        archer.add_possession(missile.id); missile.parent_container_id = archer.id
        initialize_arena_perception(encounter)
        self._nock_bow(encounter, archer, bow, missile)
        missile.current.weight = .18
        archery_profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        archery_profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = archery_profile

        shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, aim_mode='tracked', strategy=Strategy(attack=50),
            id='shoot/block-arrow-action')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.status, 'in_flight')
        self.assertEqual(flight.release_time, encounter.time)
        self.assertTrue(any(row.entity_id == missile.id and row.time == encounter.time
            and row.currently_observable for row in target._arena_perception_ledger.history))

        block = MeleeDefense(encounter, target.id, archer.id, kind='block',
            target_action_id=missile.id, weapon_id=shield_id,
            id='shoot/block-arrow-action-response')
        encounter.schedule_choice((block,))
        preimpact_flight = missile.__dict__['_projectile_flight']
        preimpact_rng = _rng.state
        preimpact_hp = target.get_hit_points()
        preimpact_shield_hp = world.get_object_by_id(shield_id).hit_points()
        publish = atomic_publication.publish_interval_candidate

        def fail_after_block_impact(enc, candidate, **kwargs):
            if any(any(row[0] == 'arrow_leather_limewood_9mm'
                       and row[2] == shield_id
                       for row in update.next_flight.collision_receipts)
                   for update in candidate.projectile_updates):
                kwargs['_fail_after'] = 'targets'
            return publish(enc, candidate, **kwargs)

        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_block_impact):
            with self.assertRaises(atomic_publication.PublicationFailure) as failed:
                encounter.step(1)
        self.assertEqual(encounter.time, shot.end_time)
        self.assertIs(missile.__dict__['_projectile_flight'], preimpact_flight)
        self.assertEqual(_rng.state, preimpact_rng)
        self.assertEqual(target.get_hit_points(), preimpact_hp)
        self.assertEqual(world.get_object_by_id(shield_id).hit_points(),
                         preimpact_shield_hp)
        self.assertIsNone(block.resolution)
        encounter.recover_transactional_progression(
            failed.exception.recovery_token)
        encounter.step(1)

        self.assertEqual(block.resolution.outcome, 'blocked')
        self.assertEqual(missile.__dict__['_projectile_flight'].impact_outcome, 'hit')
        shield_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), shot.id)
        armor_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(armor_id), shot.id)
        protections = [row.effect for row in shield_effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'shield']
        self.assertEqual(len(protections), 1)
        self.assertTrue(protections[0].intercepted)
        physical_flight = missile.__dict__['_projectile_flight']
        expected_speed = launch_speed_m_s(effective_energy_j=115.0,
            projectile_mass_kg_value=missile.current.weight*POUNDS_TO_KILOGRAMS)
        self.assertAlmostEqual(math.sqrt(sum(value*value
            for value in physical_flight.velocity_m_s)), expected_speed, places=8)
        self.assertEqual(physical_flight.collision_receipts[-1][0],
            'arrow_leather_limewood_9mm')
        self.assertEqual(physical_flight.collision_receipts[-1][2], shield_id)
        self.assertEqual(physical_flight.embedded_in_target_id, shield_id)
        self.assertTrue(any(row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'armor' for row in armor_effects))

    def test_native_shoot_block_rebounds_from_supported_steel_shield(self):
        from archery_physics import ARCHERY_PROFILE_TAG
        from arena_perception import initialize_arena_perception
        from activities import DelayAction
        from melee_defense import MeleeDefense
        from dataclasses import asdict
        import atomic_publication
        from unittest.mock import patch

        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(
            seed=116)
        encounter._choice_book.undo(encounter._choice_book.for_action(
            'archery/plant').id)
        target = encounter.get_being('archery/cover-bearer')
        target.set_position(CartesianPosition(20.0, 0.0, 0.0))
        target.current.height = 69
        shield_id = world.make_weapon_for_being(target.id, 'Buckler',
            'Shoot Block steel buckler')
        from projectile_physics import COLLISION_PROFILE_TAG
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_supported_steel_1mm')
        world.get_object_by_id(shield_id).current.is_magical = True
        world.get_object_by_id(shield_id).current.magic_bonus = 3
        world.arm_being(target.id, shield_id, 'shield hand')
        armor_id = world.make_armor_for_being(target.id, 'Leather armor',
            'Shoot Block steel armor')
        encounter.add_object(shield_id)
        encounter.add_object(armor_id)
        archer.current.skills.weapon_skills['Longbow'] = 50
        archer.weapons.append(bow.id)
        archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Block steel test arrow',
            id='shoot/block-steel-arrow')
        world.add_object(missile)
        encounter.add_object(missile.id)
        archer.add_possession(missile.id)
        missile.parent_container_id = archer.id
        initialize_arena_perception(encounter)
        encounter.initiated = False
        encounter.arena_activation_enabled = True
        encounter.activate_arena_for_player_action(target.id,
            DelayAction(encounter, target.id, start_time=encounter.time), rng_owner=_rng)
        self._nock_bow(encounter, archer, bow, missile)
        missile.current.weight = .18
        archery_profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        archery_profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = archery_profile
        bow.current.is_magical = True
        bow.current.magic_bonus = 3

        shot = ShootAction(world, archer.id, target.id, bow.id, missile.id,
            encounter.time, aim_mode='tracked', strategy=Strategy(attack=50),
            id='shoot/block-steel-arrow-action')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time)
        block = MeleeDefense(encounter, target.id, archer.id, kind='block',
            target_action_id=missile.id, weapon_id=shield_id,
            shield_size_points=1, shield_timing_points=2,
            id='shoot/block-steel-arrow-response')
        encounter.schedule_choice((block,))
        preimpact_flight = missile.__dict__['_projectile_flight']
        preimpact_rng = _rng.state
        preimpact_hp = target.get_hit_points()
        preimpact_shield_hp = world.get_object_by_id(shield_id).hit_points()
        preimpact_armor_hp = world.get_object_by_id(armor_id).hit_points()
        publish = atomic_publication.publish_interval_candidate

        def fail_after_steel_impact(enc, candidate, **kwargs):
            if any(any(row[0] == 'arrow_supported_steel_1mm'
                       and row[2] == shield_id
                       for row in update.next_flight.collision_receipts)
                   for update in candidate.projectile_updates):
                kwargs['_fail_after'] = 'targets'
            return publish(enc, candidate, **kwargs)

        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_steel_impact):
            with self.assertRaises(atomic_publication.PublicationFailure) as failed:
                encounter.step(1)
        self.assertEqual(encounter.time, shot.end_time)
        self.assertIs(missile.__dict__['_projectile_flight'], preimpact_flight)
        self.assertEqual(_rng.state, preimpact_rng)
        self.assertEqual(target.get_hit_points(), preimpact_hp)
        self.assertEqual(world.get_object_by_id(shield_id).hit_points(),
                         preimpact_shield_hp)
        self.assertEqual(world.get_object_by_id(armor_id).hit_points(),
                         preimpact_armor_hp)
        self.assertIsNone(block.resolution)
        encounter.recover_transactional_progression(
            failed.exception.recovery_token)
        encounter.step(1)

        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(block.resolution.outcome, 'blocked')
        self.assertEqual((block.shield_size_points, block.shield_timing_points),
            (1, 2))
        self.assertEqual(flight.collision_receipts[-1][0],
            'arrow_supported_steel_1mm')
        self.assertEqual(flight.collision_receipts[-1][1], 'rebound')
        self.assertEqual(flight.collision_receipts[-1][2], shield_id)
        self.assertIsNone(flight.embedded_in_target_id)
        shield_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), shot.id)
        shield_losses = [row.effect.amount for row in shield_effects
            if row.effect.__class__.__name__ == 'DamageEffect'
            and row.effect.component == 'shield']
        self.assertEqual(shield_losses, [])
        self.assertEqual(missile.id, 'shoot/block-steel-arrow')
        self.assertTrue(flight.trajectory_segments)

        # Save after rebound and compare a fresh-process continuation of the
        # same physical Arrow position/trajectory and RNG against live play.
        invalid_carried_evidence = []
        for being_id in encounter.being_list:
            being = encounter.get_being(being_id)
            ledger = object.__getattribute__(being, '__dict__').get(
                '_arena_perception_ledger')
            for row in (() if ledger is None else ledger.history):
                if row.present_state == 'carried' and row.position is not None:
                    invalid_carried_evidence.append((being_id, row))
        self.assertEqual(invalid_carried_evidence, [])
        post_rebound = export_save(encounter)
        with tempfile.NamedTemporaryFile() as stream:
            stream.write(post_rebound); stream.flush()
            child = r'''import json,sys
from dataclasses import asdict
from native_persistence import load_save
world,enc,rng=load_save(open(sys.argv[1],'rb').read())
arrow=world.get_object_by_id(sys.argv[2])
enc.step(1)
print(json.dumps({'time':enc.time,'flight':asdict(arrow.__dict__['_projectile_flight']),
 'position':arrow.get_position().as_tuple(),'rng':rng.state},sort_keys=True))'''
            environment = dict(os.environ, PYTHONNOUSERSITE='1',
                PYTHONDONTWRITEBYTECODE='1',
                PYTHONPATH=str(ROOT/'src')+os.pathsep+str(ROOT/'examples'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                stream.name, missile.id], cwd=ROOT, env=environment,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        encounter.step(1)
        restored_arrow = world.get_object_by_id(missile.id)
        self.assertEqual(json.loads(restored.stdout), {
            'time': encounter.time,
            'flight': json.loads(json.dumps(asdict(
                restored_arrow.__dict__['_projectile_flight']))),
            'position': list(restored_arrow.get_position().as_tuple()),
            'rng': json.loads(json.dumps(_rng.state)),
        })

    def test_authored_object_box_contact_applies_hardness_damage(self):
        from spatial.geometry import AxisAlignedBox
        world, encounter, archer, bow, _old_arrow, _tower, _rng, _ = build_scene(seed=5)
        archer.current.skills.weapon_skills['Longbow'] = 20
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(1.0, 10.0, 0.0))
        target = ObjectInstance(world.library.object_dictionary.get_object_definition('Rock'),
            'Box target', id='shoot/object-target')
        target.set_position(CartesianPosition(20.0, 0.0, 1.0))
        target.set_geometry(AxisAlignedBox(1.0, 1.0, 1.0))
        world.add_object(target); encounter.add_object(target.id)
        encounter.mark_aware(archer.id, target.id)
        archer.weapons.append(bow.id); archer.set_body_part_holds_object('right hand', bow.id)
        missile = ObjectInstance(world.library.object_dictionary.get_object_definition('Arrow (war)'),
            'Object-target arrow', id='shoot/object-arrow')
        world.add_object(missile); encounter.add_object(missile.id)
        archer.add_possession(missile.id); missile.parent_container_id = archer.id
        self._nock_bow(encounter, archer, bow, missile)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.0),
            aim_radius_m=1.0, strategy=Strategy(attack=20),
            id='shoot/object-contact')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'object_contact')
        self.assertEqual(flight.status, 'landed')
        self.assertEqual(target.current.hit_points, 4)

    def test_incidental_unprofiled_object_contact_refuses_atomically(self):
        from action_evaluation import UnsupportedEvaluation
        from spatial.geometry import AxisAlignedBox

        world, encounter, archer, _target, bow, missile, rng = self._scene(
            seed=23, strategy_pool=50, include_rng=True)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 20.0, 0.0))
        obstacle = ObjectInstance(
            world.library.object_dictionary.get_object_definition('Rock'),
            'Unprofiled incidental obstacle', id='shoot/unprofiled-obstacle')
        obstacle.set_position(CartesianPosition(10.0, 0.0, 1.0))
        obstacle.set_geometry(AxisAlignedBox(2.0, 5.0, 5.0))
        world.add_object(obstacle)
        encounter.add_object(obstacle.id)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.0),
            aim_radius_m=1.0, strategy=Strategy(attack=50),
            id='shoot/unprofiled-incidental-object')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time)

        prior_flight = missile.__dict__['_projectile_flight']
        prior = (encounter.time, rng.state, missile.get_position(),
                 obstacle.current.hit_points, prior_flight)
        with self.assertRaisesRegex(UnsupportedEvaluation,
                'incidental Object contact before the declared projectile endpoint'):
            encounter.step(1)
        self.assertEqual(encounter.time, prior[0])
        self.assertEqual(rng.state, prior[1])
        self.assertEqual(missile.get_position(), prior[2])
        self.assertEqual(obstacle.current.hit_points, prior[3])
        self.assertIs(missile.__dict__['_projectile_flight'], prior[4])

    def test_destroyed_object_contact_retains_identity_without_fragments(self):
        from spatial.geometry import AxisAlignedBox
        from object import ObjectDefinition, ObjectInstance
        world, encounter, archer, target, bow, missile = self._scene(
            seed=307, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        target.set_position(CartesianPosition(20.0, 10.0, 1.0))
        definition = ObjectDefinition('Low-hardness test board',
            1.0, .009, 2.0, 20.0, 1.0, 0.0, 1)
        board = ObjectInstance(definition, 'Destroyed test board',
            id='shoot/destroyed-board')
        board.set_position(CartesianPosition(20.0, 0.0, 1.0))
        board.set_geometry(AxisAlignedBox(1.0, 1.0, 1.0))
        board.current.hit_points = 1
        world.add_object(board); encounter.add_object(board.id)
        target_id = board.id
        object_ids_before = set(world.object_registry.object_instances)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.0),
            aim_radius_m=1.0, strategy=Strategy(attack=20),
            id='shoot/destroy-object-contact')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time+1)

        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_id, target_id)
        self.assertEqual(flight.impact_outcome, 'object_contact')
        self.assertLessEqual(board.current.hit_points, 0, repr(flight))
        self.assertIs(world.get_object_by_id(target_id), board)
        self.assertEqual(set(world.object_registry.object_instances), object_ids_before)
        self.assertEqual(missile.id, 'shoot/arrow')
        restored_world, _restored_encounter, _rng = load_save(
            export_save(encounter))
        restored_target = restored_world.get_object_by_id(target_id)
        restored_arrow = restored_world.get_object_by_id(missile.id)
        self.assertLessEqual(restored_target.current.hit_points, 0)
        self.assertEqual(restored_arrow.__dict__['_projectile_flight']
            .collision_object_id, target_id)
        self.assertEqual(set(restored_world.object_registry.object_instances),
            object_ids_before)
        with tempfile.NamedTemporaryFile() as stream:
            stream.write(export_save(encounter)); stream.flush()
            child = r'''import json,sys
from native_persistence import load_save
w,e,_=load_save(open(sys.argv[1],'rb').read())
o=w.get_object_by_id(sys.argv[2]);a=w.get_object_by_id(sys.argv[3])
f=a.__dict__['_projectile_flight']
print(json.dumps({'ids':sorted(w.object_registry.object_instances),
 'hp':o.current.hit_points,'arrow':a.id,'target':f.collision_object_id,
 'status':f.status},sort_keys=True))'''
            environment = dict(os.environ)
            environment['PYTHONPATH'] = str(ROOT / 'src') + os.pathsep + str(ROOT / 'examples')
            result = subprocess.run([sys.executable, '-B', '-c', child,
                stream.name, target_id, missile.id], cwd=ROOT,
                env=environment, check=False, text=True, capture_output=True,
                timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        facts = json.loads(result.stdout)
        self.assertEqual(facts['ids'], sorted(object_ids_before))
        self.assertLessEqual(facts['hp'], 0)
        self.assertEqual((facts['arrow'], facts['target']),
            (missile.id, target_id))
        self.assertEqual(facts['status'], 'landed')

    def test_profile_supported_native_contact_continues_same_arrow_through_board(self):
        from object import ObjectDefinition
        from spatial.geometry import AxisAlignedBox
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG
        world, encounter, archer, bow, arrow, _tower, _rng, _ = build_scene(seed=59)
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=200.0, elevation_degrees=60.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        board_definition = ObjectDefinition('9 mm bare limewood board',
            1.0, .009, 2.0, 20.0, 1.0, 0.0, 10)
        board_definition.tags[COLLISION_PROFILE_TAG] = 'arrow_bare_limewood_9mm'
        board = ObjectInstance(board_definition, 'Limewood test board',
            id='shoot/profile-board')
        board.set_position(CartesianPosition(2.0, 0.0, 4.6))
        # Spatial geometry stores hundredth-meter dimensions; the explicit
        # profile remains the nominal 9 mm calibration pair.
        board.set_geometry(AxisAlignedBox(.01, 1.0, 2.0))
        world.add_object(board); encounter.add_object(board.id)
        from projectile_physics import (COLLISION_PROFILES,
            projectile_mass_kg, resolve_collision_1d)
        projectile_mass = projectile_mass_kg(arrow.current.weight)
        launch_speed = launch_speed_m_s(effective_energy_j=200.0,
            projectile_mass_kg_value=projectile_mass)
        vx = launch_speed*math.cos(math.radians(60.0))
        vz = launch_speed*math.sin(math.radians(60.0))
        first_contact_time = (2.0-.005)/vx
        first_contact_z = 1.2+vz*first_contact_time-5*first_contact_time**2
        first_contact_vz = vz-10*first_contact_time
        contact_speed = math.hypot(vx, first_contact_vz)
        response = resolve_collision_1d(projectile_mass=projectile_mass,
            target_mass=None, projectile_velocity=contact_speed,
            target_velocity=0.0,
            profile=COLLISION_PROFILES['arrow_bare_limewood_9mm'])
        outgoing = (response.projectile_velocity_after_m_s*vx/contact_speed,
                    response.projectile_velocity_after_m_s*first_contact_vz/contact_speed)
        second_contact_dt = (9.995-1.995)/outgoing[0]
        second_contact_z = (first_contact_z+outgoing[1]*second_contact_dt
                            -5*second_contact_dt**2)
        second_definition = ObjectDefinition('9 mm bare limewood board',
            1.0, .009, 2.0, 20.0, 1.0, 0.0, 10)
        second_definition.tags[COLLISION_PROFILE_TAG] = 'arrow_bare_limewood_9mm'
        second_board = ObjectInstance(second_definition, 'Later board',
            id='shoot/later-profile-board')
        second_board.set_position(CartesianPosition(10.0, 0.0, second_contact_z))
        second_board.set_geometry(AxisAlignedBox(.01, 1.0, 2.0))
        world.add_object(second_board); encounter.add_object(second_board.id)
        from experimental_archery_native import schedule_shot
        shot = schedule_shot(world, encounter, archer, bow, arrow)
        encounter.step(shot.end_time-encounter.time)
        encounter.step(1)
        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.status, 'landed', repr(flight))
        self.assertEqual(len(flight.collision_receipts), 2)
        receipt = flight.collision_receipts[0]
        self.assertEqual(receipt[0:3],
            ('arrow_bare_limewood_9mm', 'pass_through', board.id))
        self.assertGreater(receipt[8], 0)
        self.assertGreater(receipt[10], receipt[11])
        self.assertEqual(len(flight.trajectory_segments), 1)
        self.assertLess(flight.collision_receipts[1][3], encounter.time)
        self.assertIs(world.get_object_by_id(arrow.id), arrow)
        restored_world, restored_encounter, _ = load_save(export_save(encounter))
        restored = restored_world.get_object_by_id(arrow.id).__dict__['_projectile_flight']
        self.assertEqual(restored.collision_receipts, flight.collision_receipts)
        self.assertEqual(restored.trajectory_segments, flight.trajectory_segments)
        self.assertEqual(restored.position_at(encounter.time),
            flight.position_at(encounter.time))
        with tempfile.NamedTemporaryFile() as stream:
            stream.write(export_save(encounter)); stream.flush()
            child = r'''import json,sys
from native_persistence import load_save
world,enc,_=load_save(open(sys.argv[1],'rb').read())
obj=next(o for o in world.object_registry.object_instances.values() if o.id=='archery/arrow')
flight=obj.__dict__['_projectile_flight']
print(json.dumps({'receipt':flight.collision_receipts,'segments':flight.trajectory_segments,
 'position':obj.get_position().as_tuple()}))'''
            environment = dict(os.environ)
            environment['PYTHONPATH'] = str(ROOT / 'src') + os.pathsep + str(ROOT / 'examples')
            result = subprocess.run([sys.executable, '-B', '-c', child, stream.name],
                cwd=ROOT, env=environment, check=True, text=True, capture_output=True)
            restored_facts = json.loads(result.stdout)
        self.assertEqual(tuple(tuple(row) for row in restored_facts['receipt']),
                         flight.collision_receipts)
        self.assertEqual(tuple(tuple(row) for row in restored_facts['segments']),
                         flight.trajectory_segments)
        self.assertEqual(tuple(restored_facts['position']),
                         arrow.get_position().as_tuple())
        self.assertEqual(flight.collision_receipts[1][2], second_board.id)
        self.assertEqual(flight.embedded_in_target_id, second_board.id)
        self.assertLess(board.current.hit_points, board.original.hit_points)
        self.assertLess(second_board.current.hit_points,
                        second_board.original.hit_points)

    def test_profile_supported_embedding_follows_parent_position(self):
        from object import ObjectDefinition
        from spatial.geometry import AxisAlignedBox
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG
        world, encounter, archer, bow, arrow, _tower, _rng, _ = build_scene(seed=60)
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=50.0, elevation_degrees=60.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        board_definition = ObjectDefinition('9 mm bare limewood board',
            1.0, .009, 2.0, 20.0, 1.0, 0.0, 10)
        board_definition.tags[COLLISION_PROFILE_TAG] = 'arrow_bare_limewood_9mm'
        board = ObjectInstance(board_definition, 'Embedding board',
            id='shoot/embedding-board')
        speed = launch_speed_m_s(effective_energy_j=50.0,
            projectile_mass_kg_value=arrow.current.weight*POUNDS_TO_KILOGRAMS)
        contact_time = 2.0/(speed*math.cos(math.radians(60.0)))
        contact_height = (1.2+speed*math.sin(math.radians(60.0))*contact_time
                          - 5*contact_time*contact_time)
        board.set_position(CartesianPosition(2.0, 0.0, contact_height))
        board.set_geometry(AxisAlignedBox(.01, 1.0, 2.0))
        world.add_object(board); encounter.add_object(board.id)
        from experimental_archery_native import schedule_shot
        shot = schedule_shot(world, encounter, archer, bow, arrow)
        encounter.step(shot.end_time-encounter.time)
        encounter.step(1)
        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_receipts[0][1], 'embedded')
        self.assertEqual(flight.embedded_in_target_id, board.id)
        self.assertEqual(arrow.get_position(), flight.collision_position)
        encounter.step(1, velocities={board.id: (1.0, 0.0, 0.0)})
        self.assertEqual(arrow.get_position(), board.get_position())
        restored_world, restored_encounter, _ = load_save(export_save(encounter))
        restored_arrow = restored_world.get_object_by_id(arrow.id)
        self.assertEqual(restored_arrow.__dict__['_projectile_flight']
            .embedded_in_target_id, board.id)
        self.assertEqual(restored_arrow.get_position(),
            restored_world.get_object_by_id(board.id).get_position())

    def test_115_j_native_impacts_cover_wood_leather_and_metal_profiles(self):
        from object import ObjectDefinition
        from spatial.geometry import AxisAlignedBox
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG
        expected = {
            'arrow_bare_limewood_9mm': 'pass_through',
            'arrow_leather_limewood_9mm': 'embedded',
            'arrow_wood_nonpenetrating': 'rebound',
            'arrow_metal_nonpenetrating': 'rebound',
            'arrow_supported_steel_1mm': 'rebound',
            'arrow_masonry_no_penetration': 'rebound',
        }
        outcomes = {}
        for index, (profile_id, mode) in enumerate(expected.items()):
            world, encounter, archer, bow, arrow, _tower, _rng, _ = build_scene(
                seed=70+index)
            encounter._choice_book.undo(
                encounter._choice_book.for_action('archery/plant').id)
            world.get_object_by_id('archery/cover-bearer').set_position(
                CartesianPosition(0.0, 10.0, 0.0))
            profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
            profile.update(effective_energy_j=115.0, elevation_degrees=60.0)
            bow.current.tags[ARCHERY_PROFILE_TAG] = profile
            arrow.current.weight = .18  # nearest native 0.01 lb mass resolution to 80 g
            projectile_mass = arrow.current.weight*POUNDS_TO_KILOGRAMS
            speed = launch_speed_m_s(effective_energy_j=115.0,
                projectile_mass_kg_value=projectile_mass)
            board_x = 8.0 if profile_id == 'arrow_supported_steel_1mm' else 2.0
            contact_x = board_x-.005
            contact_time = contact_x/(speed*math.cos(math.radians(60.0)))
            contact_height = (1.2+speed*math.sin(math.radians(60.0))*contact_time
                              -5*contact_time*contact_time)
            board_definition = ObjectDefinition('Explicit calibration target',
                1.0, .009, 2.0, 20.0, 1.0, 0.0, 10)
            board_definition.tags[COLLISION_PROFILE_TAG] = profile_id
            board = ObjectInstance(board_definition, 'Calibration target',
                id=f'shoot/calibration-{index}')
            board.set_position(CartesianPosition(board_x, 0.0, contact_height))
            board.set_geometry(AxisAlignedBox(.01, 1.0, 2.0))
            world.add_object(board); encounter.add_object(board.id)
            from experimental_archery_native import schedule_shot
            shot = schedule_shot(world, encounter, archer, bow, arrow)
            encounter.step(shot.end_time-encounter.time)
            encounter.step(1)
            flight = arrow.__dict__['_projectile_flight']
            self.assertEqual(flight.collision_receipts[0][0], profile_id)
            self.assertEqual(flight.collision_receipts[0][1], mode)
            outcomes[profile_id] = flight.collision_receipts[0]
            if profile_id == 'arrow_supported_steel_1mm':
                from dataclasses import asdict
                self.assertEqual(flight.status, 'in_flight')
                self.assertEqual(flight.collision_object_id, None)
                with tempfile.NamedTemporaryFile() as stream:
                    stream.write(export_save(encounter)); stream.flush()
                    child = r'''import json,sys
from dataclasses import asdict
from native_persistence import load_save
world,enc,rng=load_save(open(sys.argv[1],'rb').read())
enc.step(1)
arrow=world.get_object_by_id('archery/arrow')
print(json.dumps({'flight':asdict(arrow.__dict__['_projectile_flight']),
 'position':arrow.get_position().as_tuple(),'time':enc.time,
 'rng':repr(rng.state)},sort_keys=True))'''
                    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                        PYTHONNOUSERSITE='1',
                        PYTHONPATH=str(ROOT/'src')+os.pathsep+str(ROOT/'examples'))
                    restored = subprocess.run([sys.executable, '-B', '-c',
                        child, stream.name], cwd=ROOT, env=environment,
                        check=False, capture_output=True, text=True, timeout=60)
                self.assertEqual(restored.returncode, 0, restored.stderr)
                encounter.step(1)
                expected_continuation = {'flight': asdict(arrow.__dict__['_projectile_flight']),
                    'position': arrow.get_position().as_tuple(),
                    'time': encounter.time, 'rng': repr(_rng.state)}
                self.assertEqual(json.loads(restored.stdout),
                    json.loads(json.dumps(expected_continuation, sort_keys=True)))
        self.assertEqual(set(outcomes), set(expected))

    def test_80g_115j_canonical_shoot_uses_supported_unarmored_being_profile(self):
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG
        world, encounter, archer, target, bow, arrow = self._scene(
            seed=116, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        target.current.hit_points = 100
        target.current.tags[COLLISION_PROFILE_TAG] = 'arrow_soft_tissue_030m'
        arrow.current.weight = .18  # nearest native 0.01 lb mass resolution to 80 g
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        shot = ShootAction(world, archer.id, None, bow.id, arrow.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50),
            id='shoot/115j-profiled-being')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        hp_before = target.current.hit_points
        encounter.step(shot.end_time-encounter.time+1)

        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_receipts[0][2], target.id,
                         repr(flight))
        self.assertEqual(flight.collision_receipts[0][0],
                         'arrow_soft_tissue_030m')
        self.assertEqual(flight.collision_receipts[0][1], 'pass_through')
        self.assertEqual(arrow.id, 'shoot/arrow')
        self.assertEqual(flight.impact_outcome, 'hit')
        self.assertGreater(len(flight.trajectory_segments), 0)
        self.assertLess(target.current.hit_points, hp_before)

    def test_80g_115j_canonical_shoot_resolves_moving_profiled_being_response(self):
        from archery_physics import ARCHERY_PROFILE_TAG
        from projectile_physics import COLLISION_PROFILE_TAG
        world, encounter, archer, target, bow, arrow = self._scene(
            seed=116, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        target.set_position(CartesianPosition(20.25, 0.0, 0.0))
        target.current.hit_points = 100
        target.current.tags[COLLISION_PROFILE_TAG] = 'arrow_soft_tissue_030m'
        arrow.current.weight = .18
        profile = dict(bow.current.tags[ARCHERY_PROFILE_TAG])
        profile.update(effective_energy_j=115.0, elevation_degrees=10.0)
        bow.current.tags[ARCHERY_PROFILE_TAG] = profile
        shot = ShootAction(world, archer.id, None, bow.id, arrow.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50),
            id='shoot/115j-moving-profiled-being')
        self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice((shot,))
        hp_before = target.current.hit_points
        encounter.step(shot.end_time-encounter.time)
        target_before_contact_interval = target.get_position()
        encounter.step(1, velocities={target.id: (-.5, 0.0, 0.0)})

        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_receipts[0][2], target.id,
                         repr(flight))
        self.assertEqual(flight.collision_receipts[0][0],
                         'arrow_soft_tissue_030m')
        self.assertEqual(flight.collision_receipts[0][1], 'pass_through')
        self.assertEqual(flight.impact_outcome, 'hit')
        self.assertEqual(arrow.id, 'shoot/arrow')
        self.assertLess(target.current.hit_points, hp_before)
        self.assertNotAlmostEqual(target.get_position().x,
            target_before_contact_interval.x-.5, places=7,
            msg='the Being receives the projectile impulse during movement')
        self.assertGreater(len(flight.trajectory_segments), 0)
        from measured_values import is_truncated_measurement
        uncanonical_positions = [(obj.id, obj.spatial_state.position.as_tuple())
            for obj in world.object_registry.object_instances.values()
            if (obj.spatial_state is not None
                and obj.__dict__.get('_projectile_flight') is None
                and any(not is_truncated_measurement(value)
                for value in obj.spatial_state.position.as_tuple()))]
        self.assertIn(target.id, {identity for identity, _position in uncanonical_positions},
                      "R63 authoritative Being position must retain native precision")
        child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,_rng=load_save(Path(sys.argv[1]).read_bytes())
arrow=world.get_object_by_id(sys.argv[2]);target=world.get_object_by_id(sys.argv[3])
enc.step(1,velocities={target.id:(-.25,0.,0.)})
print(json.dumps({'flight':asdict(arrow.__dict__['_projectile_flight']),
 'arrow':arrow.get_position().as_tuple(),'target':target.get_position().as_tuple(),
 'hp':target.get_hit_points()},sort_keys=True))'''
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
            PYTHONPATH=os.pathsep.join((str(ROOT / 'src'), str(ROOT / 'examples'))))
        with tempfile.TemporaryDirectory(prefix='moving-shoot-being-') as temp:
            save_path = Path(temp) / 'state.json'
            save_path.write_bytes(export_save(encounter))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), arrow.id, target.id], cwd=ROOT, env=env,
                check=False, capture_output=True, text=True, timeout=60)
            self.assertEqual(restored.returncode, 0, restored.stderr)
            encounter.step(1, velocities={target.id: (-.25, 0.0, 0.0)})
            from dataclasses import asdict
            expected = json.loads(json.dumps({
                'flight': asdict(arrow.__dict__['_projectile_flight']),
                'arrow': arrow.get_position().as_tuple(),
                'target': target.get_position().as_tuple(),
                'hp': target.get_hit_points()}))
            self.assertEqual(json.loads(restored.stdout), expected)

    def test_simultaneous_object_contacts_resolve_against_one_snapshot(self):
        from spatial.geometry import Sphere
        world, encounter, archer, target, bow, missile = self._scene(seed=5, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        blockers = []
        for identity in ('shoot/tie-a', 'shoot/tie-b'):
            blocker = ObjectInstance(world.library.object_dictionary
                .get_object_definition('Rock'), identity, id=identity)
            blocker.current.hardness = 0
            blocker.set_position(CartesianPosition(10.0, 0.0, 1.2))
            blocker.set_geometry(Sphere(.5))
            world.add_object(blocker); encounter.add_object(blocker.id)
            blockers.append(blocker)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50), id='shoot/tied-objects')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_ids, ('shoot/tie-a', 'shoot/tie-b'))
        self.assertEqual(flight.collision_object_id, 'shoot/tie-a')
        self.assertEqual(flight.impact_outcome, 'simultaneous_contact')
        self.assertTrue(all(blocker.current.hit_points < 10 for blocker in blockers))

    def test_two_canonical_shots_contact_one_being_in_the_same_boundary(self):
        import atomic_publication
        from archery_physics import ARCHERY_PROFILE_TAG
        world, encounter, archer, target, bow, first_arrow = self._scene(
            seed=116, strategy_pool=50)
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        target.current.hit_points = 100
        shield_id = world.make_weapon_for_being(target.id, 'Small shield',
            'Same-boundary Shoot shield')
        world.arm_being(target.id, shield_id, 'shield hand')
        shield_hp_before = world.get_object_by_id(shield_id).hit_points()
        armor_id = world.make_armor_for_being(target.id, 'Leather armor',
            'Same-boundary Shoot armor')
        encounter.add_object(shield_id); encounter.add_object(armor_id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        archer.current.skills.weapon_skills['Longbow'] = 20

        definition = world.library.being_dictionary.get_object_definition('Human')
        second_archer = BeingInstance(definition, 'Second archer',
            id='shoot/same-boundary-second-archer')
        second_archer.current.height = 69
        second_archer.current.weight = 150
        second_archer.set_position(CartesianPosition(0.0, 4.0, 0.0))
        second_archer.current.skills.weapon_skills['Longbow'] = 20
        world.add_object(second_archer); encounter.add_being(second_archer.id)
        second_bow = WeaponInstance(world.library.get_weapon_definition('Longbow'),
            'Second Longbow')
        second_bow.id = 'shoot/same-boundary-second-bow'
        second_bow.current.tags[ARCHERY_PROFILE_TAG] = dict(
            bow.current.tags[ARCHERY_PROFILE_TAG])
        world.add_object(second_bow); encounter.add_object(second_bow.id)
        second_archer.weapons.append(second_bow.id)
        second_arrow = ObjectInstance(world.library.object_dictionary
            .get_object_definition(first_arrow.current.obj_type), 'Second same-boundary Arrow',
            id='shoot/same-boundary-second-arrow')
        world.add_object(second_arrow); encounter.add_object(second_arrow.id)

        self._nock_bow(encounter, archer, bow, first_arrow)
        self._nock_bow(encounter, second_archer, second_bow, second_arrow)
        shots = tuple(ShootAction(world, owner.id, None, launcher.id,
            arrow.id, encounter.time, aim_mode='fixed', aim_position=(8.0, 0.0, 1.2),
            aim_radius_m=0.5, strategy=Strategy(),
            id=f'shoot/same-boundary-{index}')
            for index, (owner, launcher, arrow) in enumerate((
                (archer, bow, first_arrow),
                (second_archer, second_bow, second_arrow)), start=1))
        interceptions = []
        durability_losses = []
        for shot in shots:
            self._fund_bow_strategy(encounter, shot)
        encounter.schedule_choice(shots)
        hp_before = target.current.hit_points
        encounter.step(shots[0].end_time-encounter.time+1)
        flights = tuple(arrow.__dict__['_projectile_flight']
            for arrow in (first_arrow, second_arrow))

        self.assertEqual(len({flight.source_action_id for flight in flights}), 2)
        self.assertEqual(len({math.ceil(flight.impact_time) for flight in flights}), 1)
        self.assertTrue(all(flight.collision_object_id == target.id for flight in flights),
            repr(flights))
        self.assertTrue(all(flight.impact_outcome == 'hit' for flight in flights),
            repr(flights))
        self.assertLess(target.current.hit_points, hp_before)
        for shot in shots:
            shield_effects = atomic_publication.target_effects_from(
                world.get_object_by_id(shield_id), shot.id)
            armor_effects = atomic_publication.target_effects_from(
                world.get_object_by_id(armor_id), shot.id)
            protections = [row.effect for row in shield_effects
                if row.effect.__class__.__name__ == 'ProtectionEffect'
                and row.effect.layer == 'shield']
            self.assertEqual(len(protections), 1, repr((shot.id, shield_effects)))
            interceptions.append(protections[0].intercepted)
            durability_losses.extend(row.effect.amount for row in shield_effects
                if row.effect.__class__.__name__ == 'DamageEffect'
                and row.effect.component == 'shield')
            self.assertTrue(any(row.effect.__class__.__name__ == 'ProtectionEffect'
                and row.effect.layer == 'armor' for row in armor_effects))
        self.assertTrue(any(interceptions), repr(interceptions))
        self.assertEqual(shield_hp_before -
            world.get_object_by_id(shield_id).hit_points(), sum(durability_losses))
        self.assertEqual(first_arrow.id, 'shoot/arrow')
        self.assertEqual(second_arrow.id, 'shoot/same-boundary-second-arrow')
        restored_world, restored_encounter, _ = load_save(export_save(encounter))
        restored_target = restored_world.get_object_by_id(target.id)
        self.assertEqual(restored_world.get_object_by_id(shield_id).hit_points(),
            world.get_object_by_id(shield_id).hit_points())
        self.assertEqual(restored_world.get_object_by_id(armor_id).hit_points(),
            world.get_object_by_id(armor_id).hit_points())
        for arrow, expected in zip((first_arrow, second_arrow), flights):
            restored = restored_world.get_object_by_id(arrow.id).__dict__['_projectile_flight']
            self.assertEqual(restored.source_action_id, expected.source_action_id)
            self.assertEqual(restored.collision_object_id, target.id)
            self.assertEqual(restored.impact_outcome, 'hit')
        self.assertEqual(restored_target.current.hit_points, target.current.hit_points)

    def test_simultaneous_being_and_object_contacts_publish_both_consequences(self):
        from spatial.geometry import Sphere
        world, encounter, archer, target, bow, missile = self._scene(seed=5, strategy_pool=50)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        target.set_position(CartesianPosition(20.0, 0.0, 1.2))
        target.set_geometry(Sphere(.5))
        shield_id = world.make_weapon_for_being(target.id, 'Small shield',
            'Tied-contact shield')
        world.arm_being(target.id, shield_id, 'shield hand')
        encounter.add_object(shield_id)
        blocker = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Rock'), 'Tied with Being contact',
            id='shoot/tied-being-object')
        blocker.set_position(CartesianPosition(20.0, 0.0, 1.2))
        blocker.set_geometry(Sphere(.5))
        world.add_object(blocker); encounter.add_object(blocker.id)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=50),
            id='shoot/tied-being-object')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time+1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_ids,
            tuple(sorted((target.id, blocker.id))))
        self.assertEqual(flight.impact_outcome, 'simultaneous_contact')
        self.assertLess(target.current.hit_points, 10)
        self.assertLess(blocker.current.hit_points, 10)
        import atomic_publication
        shield_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), shot.id)
        protections = [row.effect for row in shield_effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'shield']
        self.assertEqual(len(protections), 1)
        restored_world, _restored_encounter, _ = load_save(export_save(encounter))
        restored = restored_world.get_object_by_id(missile.id).__dict__['_projectile_flight']
        self.assertEqual(restored.collision_object_ids, flight.collision_object_ids)
        self.assertEqual(restored.impact_outcome, flight.impact_outcome)
        self.assertEqual(restored_world.get_object_by_id(shield_id).hit_points(),
            world.get_object_by_id(shield_id).hit_points())

    def test_authored_terminal_surface_stops_and_persists_the_same_missile(self):
        from arena_hex_map import ArenaHexLayout, encounter_map_descriptor
        world, encounter, archer, target, bow, missile = self._scene(seed=31, strategy_pool=50)
        target.set_position(CartesianPosition(20.0, 10.0, 0.0))
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        surface_id = 'terminal-surface/authored-test-floor'
        encounter.map = encounter_map_descriptor(ArenaHexLayout.rectangle(6, 5),
            terminal_surfaces=({"surface_id": surface_id, "shape": "box",
                "center_m": (20.0, 0.0, -0.05), "size_m": (40.0, 20.0, 0.1)},))
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 0.0),
            aim_radius_m=.1, strategy=Strategy(attack=50),
            id='shoot/terminal-surface-shot')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time - encounter.time + 12)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'terminal_surface_contact')
        self.assertEqual(flight.status, 'landed')
        self.assertEqual(flight.collision_object_id, surface_id)
        self.assertEqual(flight.collision_object_ids, (surface_id,))
        self.assertIsNone(missile.parent_container_id)
        self.assertEqual(missile.get_position(), flight.collision_position)
        self.assertIs(world.get_object_by_id(missile.id), missile)
        restored_world, restored_encounter, _ = load_save(export_save(encounter))
        restored = restored_world.get_object_by_id(missile.id)
        restored_flight = restored.__dict__['_projectile_flight']
        self.assertEqual(restored_flight.status, 'landed')
        self.assertEqual(restored_flight.collision_object_id, surface_id)
        self.assertEqual(restored_flight.collision_object_ids, (surface_id,))
        self.assertEqual(restored_flight.collision_position, flight.collision_position)
        self.assertEqual(restored.get_position(), flight.collision_position)
        self.assertEqual(restored_encounter.map["terminal_surfaces"][0]["surface_id"],
            surface_id)

    def test_earlier_profiled_object_rebounds_shoot_before_nominal_target(self):
        from spatial.geometry import AxisAlignedBox
        world, encounter, archer, target, bow, missile = self._scene(seed=5, strategy_pool=10)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(1.0, 10.0, 0.0))
        blocker = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Rock'), 'Unobserved path obstruction',
            id='shoot/path-obstruction')
        blocker.set_position(CartesianPosition(10.0, 0.0, 1.0))
        blocker.set_geometry(AxisAlignedBox(1.0, 4.0, 2.0))
        from projectile_physics import COLLISION_PROFILE_TAG
        blocker.current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_masonry_no_penetration')
        world.add_object(blocker); encounter.add_object(blocker.id)
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.2),
            aim_radius_m=1.0, strategy=Strategy(attack=10),
            id='shoot/early-object-contact')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,))
        encounter.step(shot.end_time-encounter.time+1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'object_contact')
        receipt = next(row for row in flight.collision_receipts
                       if row[2] == blocker.id)
        self.assertEqual(receipt[1], 'rebound')
        self.assertLess(receipt[3], flight.impact_time)
        self.assertIsNone(flight.collision_object_id)
        actual_position = missile.get_position().as_tuple()
        expected_position = flight.position_at(encounter.time).as_tuple()
        for actual, expected in zip(actual_position, expected_position):
            self.assertAlmostEqual(actual, expected, delta=1e-12)
        self.assertEqual(target.current.hit_points, 10)
        restored_world, restored_encounter, _rng = load_save(export_save(encounter))
        restored_flight = restored_world.get_object_by_id(missile.id).__dict__['_projectile_flight']
        self.assertEqual(restored_flight.collision_receipts, flight.collision_receipts)
        restored_encounter.step(1)
        restored_position = restored_world.get_object_by_id(missile.id).get_position().as_tuple()
        continued_position = flight.position_at(restored_encounter.time).as_tuple()
        for actual, expected in zip(restored_position, continued_position):
            self.assertAlmostEqual(actual, expected, delta=1e-12)

    def test_fixed_small_region_reaches_spherical_object_through_real_contact(self):
        from spatial.geometry import Sphere
        world, encounter, archer, being_target, bow, missile = self._scene(seed=11, strategy_pool=10)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(0.0, 10.0, 0.0))
        being_target.set_position(CartesianPosition(20.0, 1.0, 0.0))
        apple = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Rock'), 'Apple feature proxy', id='shoot/apple-feature')
        apple.set_position(CartesianPosition(20.0, 0.0, 1.0))
        apple.set_geometry(Sphere(.25))
        world.add_object(apple); encounter.add_object(apple.id)
        encounter.mark_aware(archer.id, apple.id)
        from strategy import Strategy
        shot = ShootAction(world, archer.id, None, bow.id, missile.id,
            encounter.time, aim_mode='fixed', aim_position=(20.0, 0.0, 1.0),
            aim_radius_m=.25, strategy=Strategy(attack=10), id='shoot/apple-feature-aim')
        self._fund_bow_strategy(encounter, shot); encounter.schedule_choice((shot,)); encounter.step(shot.end_time-encounter.time)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.aim_mode, 'fixed')
        self.assertIsNone(flight.target_id)
        self.assertEqual(flight.accuracy_model, 'rayleigh-d100-v1')
        encounter.step(1)
        flight = missile.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_id, apple.id)
        self.assertEqual(flight.impact_outcome, 'object_contact')

    def test_pairing_rejects_wrong_family_and_mass(self):
        self.assertEqual(validate_pairing('Longbow', 'Arrow (war)', .08).weapon_type,
                         'Longbow')
        for weapon, ammo, mass in (
                ('Pelletbow', 'Arrow (war)', .08),
                ('Heavy crossbow', 'Bolt, hand crossbow', .03),
                ('Longbow', 'Arrow (war)', .5)):
            with self.subTest(weapon=weapon, ammo=ammo):
                with self.assertRaises(ValueError):
                    validate_pairing(weapon, ammo, mass)


if __name__ == '__main__':
    unittest.main()
