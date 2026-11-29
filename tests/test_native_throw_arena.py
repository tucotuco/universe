"""U-THROW-004 exact native release and per-boundary projectile state."""
import math
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'examples'))

import atomic_publication
from action import Action
from activities import ThrowAction
from atomic_publication import PublicationFailure
from being import BeingInstance
from encounter import Encounter
from interval_staging import StaleInterval, validate_interval_candidate
from native_throw_arena import (build_native_scene, build_projection,
                                PROJECTILE_WEIGHT_LB, RELEASE_BOUNDARY)
from spatial.state import CartesianPosition
from throwing import ProjectileFlight, ProjectileBoundaryState


class NativeThrowTests(unittest.TestCase):
    def test_initial_passive_perception_seeds_every_native_participant(self):
        from arena_perception import initialize_arena_perception
        world, encounter, first, _projectile, _rng, _action = build_native_scene(seed=141)
        definition = world.library.being_dictionary.get_object_definition('Human')
        additional = []
        for index, x in ((2, 10.0), (3, 20.0)):
            being = BeingInstance(definition, f'Observer {index}',
                id=f'throw-demo/observer-{index}')
            being.set_position(CartesianPosition(x, 0.0, 0.0))
            world.add_object(being)
            encounter.add_being(being.id)
            additional.append(being)

        ledgers = initialize_arena_perception(encounter)
        identities = {first.id, *(being.id for being in additional)}
        self.assertEqual({ledger.observer_id for ledger in ledgers}, identities)
        for being in (first, *additional):
            ledger = object.__getattribute__(being, '__dict__')[
                '_arena_perception_ledger']
            visible_beings = {row.entity_id for row in ledger.current
                if row.category == 'being'}
            self.assertEqual(visible_beings, identities - {being.id})
            self.assertNotIn(being.id, {row.entity_id for row in ledger.current})

    def test_three_simultaneous_throws_combine_observed_deflect_block_and_movement(self):
        from arena_perception import initialize_arena_perception
        from activities import DelayAction
        from melee_defense import MeleeDefense
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG

        world, encounter, first_thrower, _stone, _rng, initial = build_native_scene(seed=141)
        encounter._choice_book.undo(encounter._choice_book.for_action(initial.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        throwers = []
        for index, y in ((1, 0.0), (2, 10.0), (3, 20.0)):
            thrower = BeingInstance(definition, f'Chronology thrower {index}',
                id=f'throw-demo/chronology-thrower-{index}')
            world.add_object(thrower)
            encounter.add_being(thrower.id)
            throwers.append(thrower)
        for thrower, y in zip(throwers, (0.0, 10.0, 20.0)):
            thrower.current.height = 69.0
            thrower.current.weight = 150.0
            thrower.current.abilities.set_ability('STR', 10)
            thrower.set_skill_level(world.library.skill_dictionary, 'throw', 1)
            thrower.set_position(CartesianPosition(0.0, y, 0.0))

        defenders = []
        for index, y in enumerate((0.0, 10.0, 20.0), 1):
            defender = BeingInstance(definition, f'Chronology defender {index}',
                id=f'throw-demo/chronology-defender-{index}')
            defender.current.height = 69.0
            defender.current.weight = 150.0
            defender.current.abilities.set_ability('DEX', 25)
            defender.set_position(CartesianPosition(16.0, y, 0.0))
            world.add_object(defender)
            encounter.add_being(defender.id)
            defenders.append(defender)

        arrows = []
        for index, (thrower, defender) in enumerate(zip(throwers, defenders), 1):
            arrow = ObjectInstance(ObjectDefinition('Arrow (war)', 1.0,
                .05, .05, 1.0, 0.0, 0.0, 4.0), f'Chronology arrow {index}',
                id=f'throw-demo/chronology-arrow-{index}')
            world.add_object(arrow)
            encounter.add_object(arrow.id)
            thrower.add_possession(arrow.id)
            arrow.parent_container_id = thrower.id
            thrower.set_body_part_holds_object('right hand', arrow.id)
            arrows.append(arrow)

        deflectors = (defenders[0], defenders[1])
        # The lying defender's lower represented center makes the first
        # deterministic lane enter their hand envelope before body contact.
        deflectors[0].set_hex_facing(0)
        deflectors[0].set_posture('lying')
        for deflector in deflectors:
            deflector.set_skill_level(world.library.skill_dictionary,
                'unarmed combat', 1)
        shield_id = world.make_weapon_for_being(defenders[2].id, 'Buckler',
            'Chronology Block buckler')
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_leather_limewood_9mm')
        world.arm_being(defenders[2].id, shield_id, 'shield hand')
        encounter.add_object(shield_id)
        armor_id = world.make_armor_for_being(defenders[2].id, 'Leather armor',
            'Chronology Block armor')
        encounter.add_object(armor_id)

        ledgers = initialize_arena_perception(encounter)
        encounter.initiated = False
        encounter.arena_activation_enabled = True
        encounter.activate_arena_for_player_action(first_thrower.id,
            DelayAction(encounter, first_thrower.id, defense=0,
                start_time=encounter.time), rng_owner=_rng)
        ready_actions = tuple(MeleeDefense(encounter, deflector.id,
            kind='deflect', deflect_polar_degrees=90.0,
            deflect_azimuth_degrees=90.0,
            id=f'throw-demo/chronology-deflect-{index}')
            for index, deflector in enumerate(deflectors, 1))
        for ready in ready_actions:
            encounter.schedule_choice((ready,))
        encounter.step(1)
        self.assertEqual([ready.resolution.outcome for ready in ready_actions],
            ['ready', 'ready'])

        throws = []
        for index, (thrower, defender, arrow) in enumerate(
                zip(throwers, defenders, arrows), 1):
            throw = ThrowAction(world, thrower.id, arrow.id, encounter.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45.0,
                target_id=defender.id, id=f'throw-demo/chronology-throw-{index}')
            encounter.schedule_choice((throw,))
            throws.append(throw)
        encounter.step(4)
        self.assertEqual(encounter.time, 5)
        for defender, arrow in zip(defenders, arrows):
            ledger = object.__getattribute__(defender, '__dict__')[
                '_arena_perception_ledger']
            self.assertTrue(any(row.entity_id == arrow.id and row.boundary == 5
                and row.present_state == 'in_flight' and row.currently_observable
                for row in ledger.history))

        block_flight = arrows[2].__dict__['_projectile_flight']
        block_preparation = max(1, int(
            world.get_object_by_id(shield_id).get_weapon_size()))
        block_arrival = math.ceil(block_flight.impact_time)
        block_start = block_arrival - block_preparation
        self.assertGreaterEqual(block_start, encounter.time)
        if block_start > encounter.time:
            encounter.step(block_start - encounter.time)
        block = MeleeDefense(encounter, defenders[2].id, throwers[2].id,
            kind='block', target_action_id=arrows[2].id, weapon_id=shield_id,
            id='throw-demo/chronology-block')
        encounter.schedule_choice((block,))
        from dataclasses import asdict
        from native_persistence import export_save
        wire = export_save(encounter)
        with tempfile.TemporaryDirectory(prefix='three-projectile-resume-') as temp:
            save_path = Path(temp) / 'three-projectile.native.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
w,e,rng=load_save(Path(sys.argv[1]).read_bytes())
prep=int(sys.argv[2]); block_id=sys.argv[3]
arrows=sys.argv[4:7]; shield=sys.argv[7]; defenders=sys.argv[8:11]
observers=sys.argv[8:]
if prep>1:e.step(prep-1)
e.step(1,velocities={key:(0.,.05,0.) for key in defenders})
flights=[asdict(w.get_object_by_id(key).__dict__['_projectile_flight']) for key in arrows]
observations={key:sorted([(row.observer_id,row.entity_id,row.category,row.name,
 row.type_key,None if row.position is None else row.position.as_tuple(),
 row.present_state,row.boundary,row.time,row.owner_id,row.equipment_status,
 row.motion_interval,row.currently_observable,row.visibility_boundary)
 for row in w.get_object_by_id(key).__dict__['_arena_perception_ledger'].history],
 key=lambda row:(row[7],row[1],row[8],row[6]))
 for key in observers}
print(json.dumps({'time':e.time,'block':w.get_event_by_id(block_id).resolution.outcome,
 'flights':flights,'positions':[w.get_object_by_id(key).get_position().as_tuple() for key in defenders],
 'shield_hp':w.get_object_by_id(shield).hit_points(),'rng':rng.state,
 'observations':observations},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            resumed = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), str(block_preparation), block.id,
                *(arrow.id for arrow in arrows), shield_id,
                *(defender.id for defender in defenders),
                *(thrower.id for thrower in throwers)], cwd=Path(__file__).resolve().parents[1],
                env=env, check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        resumed_state = json.loads(resumed.stdout)
        if block_preparation > 1:
            encounter.step(block_preparation - 1)
        before_positions = tuple(defender.get_position() for defender in defenders)
        encounter.step(1, velocities={row.id: (0.0, 0.05, 0.0)
            for row in defenders})

        self.assertEqual(block.resolution.outcome, 'blocked')
        deflect_receipts = [receipt for arrow in arrows
            for receipt in arrow.__dict__['_projectile_flight'].collision_receipts
            if receipt[0] == 'deflect' and receipt[1] == 'deflected']
        self.assertEqual(len(deflect_receipts), 2)
        self.assertEqual({receipt[2] for receipt in deflect_receipts},
            {ready.id for ready in ready_actions})
        self.assertEqual({receipt[3] for receipt in deflect_receipts},
            {deflector.id for deflector in deflectors})
        self.assertEqual(arrows[2].__dict__['_projectile_flight']
            .collision_receipts[-1][0], 'arrow_leather_limewood_9mm')
        self.assertEqual(arrows[2].__dict__['_projectile_flight']
            .embedded_in_target_id, shield_id)
        self.assertNotEqual(tuple(defender.get_position() for defender in defenders),
            before_positions)
        self.assertEqual(len(ledgers), 7)
        expected_state = json.loads(json.dumps({
            'time': encounter.time,
            'block': block.resolution.outcome,
            'flights': [asdict(arrow.__dict__['_projectile_flight']) for arrow in arrows],
            'positions': [defender.get_position().as_tuple() for defender in defenders],
            'shield_hp': world.get_object_by_id(shield_id).hit_points(),
            'observations': {being.id: sorted([(row.observer_id, row.entity_id,
                row.category, row.name, row.type_key,
                None if row.position is None else row.position.as_tuple(),
                row.present_state, row.boundary, row.time, row.owner_id,
                row.equipment_status, row.motion_interval,
                row.currently_observable, row.visibility_boundary) for row in
                being.__dict__['_arena_perception_ledger'].history],
                key=lambda row:(row[7],row[1],row[8],row[6]))
                for being in (*throwers, *defenders)},
            'rng': _rng.state}, sort_keys=True))
        for identity in expected_state['observations']:
            restored_rows = resumed_state['observations'][identity]
            current_rows = expected_state['observations'][identity]
            self.assertEqual(len(restored_rows), len(current_rows), identity)
            for index, (restored_row, current_row) in enumerate(
                    zip(restored_rows, current_rows)):
                self.assertEqual(restored_row, current_row,
                    f'{identity} observation row {index}')
        self.assertEqual(resumed_state, expected_state)

    def test_single_readied_deflect_intercepts_only_one_of_two_native_throws(self):
        from arena_perception import initialize_arena_perception
        from activities import DelayAction
        from melee_defense import MeleeDefense
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG

        world, encounter, first_thrower, stone, rng, initial = build_native_scene(
            seed=141)
        encounter._choice_book.undo(encounter._choice_book.for_action(initial.id).id)
        first_thrower.possessions.remove(stone.id)
        stone.parent_container_id = None

        definition = world.library.being_dictionary.get_object_definition('Human')
        second_thrower = BeingInstance(definition, 'Second native thrower',
            id='throw-demo/single-deflect-second-thrower')
        second_thrower.current.height = 69.0
        second_thrower.current.weight = 150.0
        second_thrower.current.abilities.set_ability('STR', 10)
        second_thrower.set_skill_level(world.library.skill_dictionary, 'throw', 1)
        second_thrower.set_position(CartesianPosition(0.0, 3.0, 0.0))
        world.add_object(second_thrower)
        encounter.add_being(second_thrower.id)

        throwers = (first_thrower, second_thrower)
        for thrower in throwers:
            thrower.current.height = 69.0
            thrower.current.weight = 150.0
            thrower.current.abilities.set_ability('STR', 10)
            thrower.set_skill_level(world.library.skill_dictionary, 'throw', 1)
        first_thrower.set_position(CartesianPosition(0.0, 0.0, 0.0))

        defender = BeingInstance(definition, 'Single native Deflector',
            id='throw-demo/single-native-deflector')
        defender.current.height = 69.0
        defender.current.weight = 150.0
        defender.current.abilities.set_ability('DEX', 100)
        defender.current.tags[COLLISION_PROFILE_TAG] = 'arrow_soft_tissue_030m'
        defender.set_skill_level(world.library.skill_dictionary,
            'unarmed combat', 1)
        defender.set_position(CartesianPosition(16.0, 1.5, 0.0))
        defender.set_hex_facing(0)
        defender.set_posture('lying')
        world.add_object(defender)
        encounter.add_being(defender.id)

        arrows = []
        for index, thrower in enumerate(throwers, 1):
            arrow = ObjectInstance(ObjectDefinition('Arrow (war)', .25,
                .05, .05, 1.0, 0.0, 0.0, 4.0), f'Single-deflect arrow {index}',
                id=f'throw-demo/single-deflect-arrow-{index}')
            world.add_object(arrow)
            encounter.add_object(arrow.id)
            thrower.add_possession(arrow.id)
            arrow.parent_container_id = thrower.id
            thrower.set_body_part_holds_object('right hand', arrow.id)
            arrows.append(arrow)

        initialize_arena_perception(encounter)
        encounter.initiated = False
        encounter.arena_activation_enabled = True
        encounter.activate_arena_for_player_action(first_thrower.id,
            DelayAction(encounter, first_thrower.id, defense=0,
                start_time=encounter.time), rng_owner=rng)
        ready = MeleeDefense(encounter, defender.id, kind='deflect',
            deflect_polar_degrees=90.0, deflect_azimuth_degrees=90.0,
            id='throw-demo/single-native-deflect-ready')
        encounter.schedule_choice((ready,))
        encounter.step(1)
        self.assertEqual(ready.resolution.outcome, 'ready')

        for index, (thrower, arrow) in enumerate(zip(throwers, arrows), 1):
            action = ThrowAction(world, thrower.id, arrow.id, encounter.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45.0,
                target_id=defender.id,
                id=f'throw-demo/single-deflect-action-{index}')
            encounter.schedule_choice((action,))
        encounter.step(4)
        self.assertEqual(encounter.time, 5)
        flights = [arrow.__dict__['_projectile_flight'] for arrow in arrows]
        self.assertEqual(math.ceil(flights[0].impact_time),
            math.ceil(flights[1].impact_time))

        # Both incoming paths are valid in the same native boundary. The
        # earlier actual reach-entry event consumes the one-shot Deflect, and
        # it cannot be spent twice. Save at this pre-impact boundary and
        # compare the combined result in a fresh interpreter.
        from dataclasses import asdict
        from native_persistence import export_save
        steps_to_impact = math.ceil(flights[0].impact_time) - encounter.time
        save_wire = export_save(encounter)
        with tempfile.TemporaryDirectory(prefix='single-deflect-resume-') as folder:
            save_path = Path(folder) / 'single-deflect-pre-impact.json'
            save_path.write_bytes(save_wire)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
enc.step(int(sys.argv[2]))
print(json.dumps({'time':enc.time,
 'flights':[asdict(world.get_object_by_id(identity).__dict__['_projectile_flight'])
            for identity in sys.argv[3:5]],
 'target_hp':world.get_object_by_id(sys.argv[5]).get_hit_points(),
 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                PYTHONNOUSERSITE='1', PYTHONPATH=str(
                    Path(__file__).resolve().parents[1] / 'src'))
            resumed = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), str(steps_to_impact),
                *(arrow.id for arrow in arrows), defender.id],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)

        encounter.step(steps_to_impact)
        resolved = [arrow.__dict__['_projectile_flight'] for arrow in arrows]
        deflected = [flight for flight in resolved if any(
            row[0] == 'deflect' and row[1] == 'deflected'
            for row in flight.collision_receipts)]
        self.assertEqual(len(deflected), 1, repr(resolved))
        self.assertEqual(deflected[0].collision_receipts[-1][2], ready.id)
        landed_contact = [flight for flight in resolved
            if flight.collision_object_id == defender.id]
        self.assertEqual(len(landed_contact), 1, repr(resolved))
        self.assertEqual(landed_contact[0].collision_receipts[-1][0],
            'arrow_soft_tissue_030m')
        expected = json.loads(json.dumps({'time': encounter.time,
            'flights': [asdict(flight) for flight in resolved],
            'target_hp': defender.get_hit_points(), 'rng': rng.state},
            sort_keys=True))
        self.assertEqual(json.loads(resumed.stdout), expected)

    def test_explicit_unsupported_collision_profile_refuses_instead_of_falling_through(self):
        from types import SimpleNamespace
        from action_evaluation import UnsupportedEvaluation
        from interval_staging import _profile_supported_collision
        from spatial.state import CartesianPosition

        target = SimpleNamespace(id='profile-target', category='object',
            data={'collision_profile_id': 'unregistered-calibration-profile'})
        projectile = SimpleNamespace(id='profile-arrow', obj_type='Arrow (war)',
            data={'weight': .18})
        snapshot = SimpleNamespace(entities={target.id: target,
                                               projectile.id: projectile})
        flight = SimpleNamespace()
        contact = SimpleNamespace(object_id=target.id, entry_time=.25,
            entry_position=CartesianPosition(1.0, 0.0, 1.0))

        with self.assertRaisesRegex(UnsupportedEvaluation,
                "explicit collision profile 'unregistered-calibration-profile' is not registered"):
            _profile_supported_collision(snapshot, flight, projectile.id,
                contact, ())

        target.data['collision_profile_id'] = 'wood_wood'
        projectile.obj_type = 'Dagger'
        with self.assertRaisesRegex(UnsupportedEvaluation,
                "collision profile 'wood_wood' does not support projectile 'Dagger'"):
            _profile_supported_collision(snapshot, flight, projectile.id,
                contact, ())

        world, enc, actor, _stone, rng, original = build_native_scene(seed=615)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        from spatial.geometry import AxisAlignedBox
        from throwing import project_drag_free_trajectory, release_velocity_yd_s
        arrow = ObjectInstance(ObjectDefinition('Arrow (war)', 1.0, .05,
            .05, 1.0, 0.0, 0.0, 4.0), 'Unsupported-profile arrow',
            id='throw-demo/unsupported-profile-arrow')
        arrow.set_position(CartesianPosition(0.0, 0.0, 0.0))
        world.add_object(arrow); enc.add_object(arrow.id)
        actor.add_possession(arrow.id); arrow.parent_container_id = actor.id
        speed = release_velocity_yd_s(strength=actor.STR(), throw_skill_level=1,
            projectile_weight_lb=1.0, heavy_load_reference_lb=100.0,
            height_inches=69.0)
        release = CartesianPosition(0.0, 0.0, 69.0 * .0254)
        nominal = project_drag_free_trajectory(release_velocity_yd_s=speed,
            release_position=release, landing_elevation_m=0.0,
            elevation_degrees=45.0, azimuth_degrees=0.0)
        contact_time = .45
        contact = CartesianPosition(
            nominal.velocity_m_s[0] * contact_time, 0.0,
            release.z + nominal.velocity_m_s[2] * contact_time
                - 5.0 * contact_time * contact_time)
        board_definition = ObjectDefinition('Unregistered profile target',
            .1, .1, .1, 20.0, 0.0, 2.0, 100.0)
        board_definition.tags[COLLISION_PROFILE_TAG] = 'wood_wood'
        board = ObjectInstance(board_definition, 'Unsupported-profile board',
            id='throw-demo/unsupported-profile-board')
        board.set_position(contact); board.set_geometry(AxisAlignedBox(.5, 5, 5))
        world.add_object(board); enc.add_object(board.id)
        action = ThrowAction(world, actor.id, arrow.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45.0,
            azimuth_degrees=0.0, landing_elevation_m=0.0,
            id='throw-demo/unsupported-profile-action')
        enc.schedule_choice((action,)); enc.step(action.end_time - enc.time)
        before = (enc.time, rng.state, arrow.id, arrow.get_position(),
                  board.current.hit_points,
                  tuple(sorted(world.object_registry.object_instances)))
        with self.assertRaisesRegex(UnsupportedEvaluation,
                r"collision profile 'wood_wood' does not support projectile 'Arrow \(war\)'"):
            enc.step(1)
        after = (enc.time, rng.state, arrow.id, arrow.get_position(),
                 board.current.hit_points,
                 tuple(sorted(world.object_registry.object_instances)))
        self.assertEqual(after, before)

    def test_target_beyond_ballistic_range_still_releases_max_range_throw(self):
        world, enc, actor, projectile, _rng, original = build_native_scene(seed=20262249)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Out of range target', id='throw-demo/out-of-range')
        target.set_position(CartesianPosition(actor.get_position().x + 100.0,
            actor.get_position().y, 0.0))
        world.add_object(target); enc.add_being(target.id)
        enc.mark_aware(actor.id, target.id)
        projectile.current.weight = 1.0
        action = ThrowAction(world, actor.id, projectile.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/max-range-release')
        enc.schedule_choice((action,))

        enc.step(action.end_time - enc.time)

        flight = projectile.__dict__['_projectile_flight']
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertGreater(flight.impact_time, flight.release_time)
        self.assertLess(math.dist(flight.landing_position.as_tuple(),
            target.get_position().as_tuple()), 100.0)
        self.assertEqual(flight.target_id, target.id)
        self.assertEqual(projectile.id, 'throw-demo/projectile')

    def test_native_projectile_block_uses_interception_bonus_without_extra_durability(self):
        from action_evaluation import DamageEffect, ProtectionEffect
        from arena_perception import initialize_arena_perception
        from activities import DelayAction
        from melee_defense import MeleeDefense
        from object import ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        world, enc, actor, _projectile, rng, original = build_native_scene(seed=113)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        defender = BeingInstance(definition, 'Projectile blocker',
            id='throw-demo/projectile-blocker')
        defender.set_position(CartesianPosition(16.0, 0.0, 0.0))
        world.add_object(defender); enc.add_being(defender.id)
        shield_id = world.make_weapon_for_being(defender.id, 'Buckler',
            'Projectile Block buckler')
        # This Arena fixture explicitly authors a leather-faced 9 mm wood
        # shield surface matching the provisional profile geometry.
        world.get_object_by_id(shield_id).current.tags[COLLISION_PROFILE_TAG] = (
            'arrow_leather_limewood_9mm')
        world.arm_being(defender.id, shield_id, 'shield hand')
        enc.add_object(shield_id)
        armor_id = world.make_armor_for_being(defender.id, 'Leather armor',
            'Projectile Block armor')
        enc.add_object(armor_id)
        arrow = ObjectInstance(world.library.object_dictionary
            .get_object_definition('Arrow (war)'), 'Projectile Block incoming Arrow',
            id='throw-demo/projectile-block-arrow')
        arrow.current.weight = 1.0
        world.add_object(arrow); enc.add_object(arrow.id)
        actor.add_possession(arrow.id); arrow.parent_container_id = actor.id
        actor.set_body_part_holds_object('right hand', arrow.id)
        initialize_arena_perception(enc)
        enc.initiated = False
        enc.arena_activation_enabled = True
        enc.activate_arena_for_player_action(defender.id,
            DelayAction(enc, defender.id, defense=0, start_time=enc.time),
            rng_owner=rng)
        throw = ThrowAction(world, actor.id, arrow.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=defender.id, id='throw-demo/projectile-block-throw')
        enc.schedule_choice((throw,))
        enc.step(4)
        enc.step(1)
        flight = world.get_object_by_id(arrow.id).__dict__['_projectile_flight']
        self.assertEqual(enc.time, 5)
        self.assertLessEqual(math.ceil(flight.impact_time), 6)
        self.assertTrue(any(row.entity_id == arrow.id and row.time == 5
            and row.currently_observable for row in defender._arena_perception_ledger.history))

        block = MeleeDefense(enc, defender.id, actor.id, kind='block',
            target_action_id=arrow.id, weapon_id=shield_id,
            id='throw-demo/projectile-block')
        enc.schedule_choice((block,))

        from dataclasses import asdict
        from native_persistence import export_save
        wire = export_save(enc)
        with tempfile.TemporaryDirectory(prefix='projectile-block-resume-') as temp:
            save_path = Path(temp) / 'pending-projectile-block.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
projectile_id,shield_id,armor_id,block_id,defender_id=sys.argv[2:]
enc.step(1)
enc.step(1,velocities={defender_id:(.25,0.,0.)})
projectile=world.get_object_by_id(projectile_id)
print(json.dumps({'time':enc.time,'block':world.get_event_by_id(block_id).resolution.outcome,
 'flight':asdict(projectile.__dict__['_projectile_flight']),
 'shield_hp':world.get_object_by_id(shield_id).hit_points(),
 'armor_hp':world.get_object_by_id(armor_id).hit_points(),
 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), arrow.id, shield_id, armor_id, block.id,
                defender.id],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh_process_result = json.loads(restored.stdout)

        # Reproduce the pending impact in the live process with a fault after
        # the supported carried-shield consequence has staged, then compare
        # recovery/retry against the already-running fresh-process branch.
        preimpact_flight = arrow.__dict__['_projectile_flight']
        preimpact_rng = rng.state
        preimpact_hp = defender.get_hit_points()
        preimpact_shield_hp = world.get_object_by_id(shield_id).hit_points()
        preimpact_armor_hp = world.get_object_by_id(armor_id).hit_points()
        publish = atomic_publication.publish_interval_candidate

        def fail_after_leather_impact(candidate_encounter, candidate, **kwargs):
            if any(any(row[0] == 'arrow_leather_limewood_9mm'
                       and row[2] == shield_id
                       for row in update.next_flight.collision_receipts)
                   for update in candidate.projectile_updates):
                kwargs['_fail_after'] = 'targets'
            return publish(candidate_encounter, candidate, **kwargs)

        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_leather_impact):
            with self.assertRaises(atomic_publication.PublicationFailure) as failed:
                enc.step(1)
        self.assertIs(arrow.__dict__['_projectile_flight'], preimpact_flight)
        self.assertEqual(rng.state, preimpact_rng)
        self.assertEqual(defender.get_hit_points(), preimpact_hp)
        self.assertEqual(world.get_object_by_id(shield_id).hit_points(),
                         preimpact_shield_hp)
        self.assertEqual(world.get_object_by_id(armor_id).hit_points(),
                         preimpact_armor_hp)
        self.assertIsNone(block.resolution)
        enc.recover_transactional_progression(failed.exception.recovery_token)
        enc.step(1)
        enc.step(1, velocities={defender.id: (.25, 0.0, 0.0)})

        self.assertEqual(block.resolution.outcome, 'blocked')
        flight = world.get_object_by_id(arrow.id).__dict__['_projectile_flight']
        self.assertEqual(fresh_process_result['time'], enc.time)
        self.assertEqual(fresh_process_result['block'], block.resolution.outcome)
        self.assertEqual(fresh_process_result['flight'], json.loads(json.dumps(asdict(flight))))
        self.assertEqual(fresh_process_result['shield_hp'],
                         world.get_object_by_id(shield_id).hit_points())
        self.assertEqual(fresh_process_result['armor_hp'],
                         world.get_object_by_id(armor_id).hit_points())
        self.assertEqual(fresh_process_result['rng'], json.loads(json.dumps(rng.state)))
        self.assertEqual(world.get_object_by_id(arrow.id).get_position(),
                         defender.get_position())
        protections = [row.effect for row in atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), throw.id)
            if isinstance(row.effect, ProtectionEffect) and row.effect.layer == 'shield']
        self.assertEqual(len(protections), 1, repr(flight))
        protection = protections[0]
        self.assertTrue(protection.intercepted)
        if protection.intercepted:
            self.assertEqual(protection.passed,
                max(0, protection.incoming - int(world.get_object_by_id(shield_id).get_weapon_size()) - 1 - 2))
            shield_losses = [row.effect.amount for row in
                atomic_publication.target_effects_from(world.get_object_by_id(shield_id), throw.id)
                if isinstance(row.effect, DamageEffect) and row.effect.component == 'shield']
            self.assertEqual(shield_losses, [max(0, protection.incoming -
                int(world.get_object_by_id(shield_id).get_weapon_size()))]
                if protection.incoming > int(world.get_object_by_id(shield_id).get_weapon_size())
                else [])
        armor_protections = [row.effect for row in atomic_publication.target_effects_from(
            world.get_object_by_id(armor_id), throw.id)
            if isinstance(row.effect, ProtectionEffect) and row.effect.layer == 'armor']
        self.assertEqual(len(armor_protections), 1)
        self.assertEqual(flight.impact_outcome, 'hit')
        self.assertEqual(flight.collision_receipts[-1][0],
            'arrow_leather_limewood_9mm')
        self.assertEqual(flight.collision_receipts[-1][2], shield_id)
        self.assertEqual(flight.collision_receipts[-1][1], 'embedded')
        self.assertEqual(flight.embedded_in_target_id, shield_id)

    def test_native_throw_embeds_same_arrow_in_profiled_object_contact(self):
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        from spatial.geometry import AxisAlignedBox
        from throwing import project_drag_free_trajectory, release_velocity_yd_s

        world, enc, actor, _stone, rng, original = build_native_scene(seed=141)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        arrow = ObjectInstance(ObjectDefinition('Arrow (war)', 1.0, .05, .05,
            1.0, 0.0, 0.0, 4.0), 'Thrown war arrow', id='throw-demo/profile-arrow')
        arrow.set_position(CartesianPosition(0.0, 0.0, 0.0))
        world.add_object(arrow); enc.add_object(arrow.id)
        actor.add_possession(arrow.id); arrow.parent_container_id = actor.id

        speed = release_velocity_yd_s(strength=actor.STR(), throw_skill_level=1,
            projectile_weight_lb=1.0, heavy_load_reference_lb=100.0,
            height_inches=69.0)
        release = CartesianPosition(0.0, 0.0, 69.0 * .0254)
        nominal = project_drag_free_trajectory(release_velocity_yd_s=speed,
            release_position=release, landing_elevation_m=0.0,
            elevation_degrees=45.0, azimuth_degrees=0.0)
        contact_time = .45
        contact = CartesianPosition(
            release.x + nominal.velocity_m_s[0] * contact_time,
            release.y + nominal.velocity_m_s[1] * contact_time,
            release.z + nominal.velocity_m_s[2] * contact_time
                - 5.0 * contact_time * contact_time)
        board_definition = ObjectDefinition('9mm bare limewood', .1, .1, .1,
            20.0, 0.0, 2.0, 100.0, tags={COLLISION_PROFILE_TAG:
                'arrow_bare_limewood_9mm'})
        board = ObjectInstance(board_definition, 'Profiled wood board',
            id='throw-demo/profile-board')
        board.set_position(contact)
        board.set_geometry(AxisAlignedBox(.5, 5.0, 5.0))
        world.add_object(board); enc.add_object(board.id)

        action = ThrowAction(world, actor.id, arrow.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45.0,
            azimuth_degrees=0.0, landing_elevation_m=0.0,
            id='throw-demo/profile-arrow-throw')
        enc.schedule_choice((action,)); enc.step(4)
        flight = arrow.__dict__['_projectile_flight']
        self.assertTrue(flight.is_missile)
        self.assertEqual(flight.accuracy_model, 'estimated-throw-rayleigh-d100-v1')
        self.assertEqual(flight.status, 'in_flight')
        prior = (rng.state, flight, arrow.get_position(), board.current.hit_points,
            tuple(arrow.__dict__['_atomic_projectile_history']),
            tuple(enc.__dict__['_atomic_interval_history']))
        publish = atomic_publication.publish_interval_candidate
        def fail_after_impact_targets(encounter, candidate, **kwargs):
            if candidate.boundary == 5:
                kwargs['_fail_after'] = 'targets'
            return publish(encounter, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_impact_targets):
            with self.assertRaises(PublicationFailure) as failed:
                enc.step(1)
        self.assertEqual(enc.time, 4)
        self.assertEqual(rng.state, prior[0])
        self.assertIs(arrow.__dict__['_projectile_flight'], prior[1])
        self.assertEqual(arrow.get_position(), prior[2])
        self.assertEqual(board.current.hit_points, prior[3])
        self.assertEqual(tuple(arrow.__dict__['_atomic_projectile_history']), prior[4])
        self.assertEqual(tuple(enc.__dict__['_atomic_interval_history']), prior[5])
        self.assertFalse(failed.exception.rollback_errors)
        enc.recover_transactional_progression(failed.exception.recovery_token)
        enc.step(1)

        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.impact_outcome, 'object_contact')
        self.assertEqual(flight.collision_object_id, board.id)
        self.assertEqual(flight.embedded_in_target_id, board.id)
        self.assertEqual(flight.collision_receipts[-1][0], 'arrow_bare_limewood_9mm')
        self.assertEqual(flight.collision_receipts[-1][1], 'embedded')
        self.assertEqual(flight.collision_receipts[-1][2], board.id)
        self.assertEqual(arrow.id, 'throw-demo/profile-arrow')
        from dataclasses import asdict
        from native_persistence import export_save
        wire = export_save(enc)
        with tempfile.TemporaryDirectory(prefix='throw-embedded-resume-') as temp:
            save_path = Path(temp) / 'throw-embedded.native.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
arrow_id,board_id=sys.argv[2:]
enc.step(1,velocities={board_id:(.5,0.,0.)})
arrow=world.get_object_by_id(arrow_id);board=world.get_object_by_id(board_id)
print(json.dumps({'flight':asdict(arrow.__dict__['_projectile_flight']),
 'arrow':arrow.get_position().as_tuple(),'board':board.get_position().as_tuple(),
 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), arrow.id, board.id],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh_process_result = json.loads(restored.stdout)
        enc.step(1, velocities={board.id: (.5, 0.0, 0.0)})
        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(fresh_process_result['flight'], json.loads(json.dumps(asdict(flight))))
        self.assertEqual(fresh_process_result['arrow'],
                         list(arrow.get_position().as_tuple()))
        self.assertEqual(fresh_process_result['board'],
                         list(board.get_position().as_tuple()))
        self.assertEqual(fresh_process_result['rng'], json.loads(json.dumps(rng.state)))

    def test_native_throw_resolves_explicit_nonpenetrating_stone_profiles(self):
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        from spatial.geometry import AxisAlignedBox
        from throwing import project_drag_free_trajectory, release_velocity_yd_s
        from native_persistence import export_save, load_save

        for index, profile_id in enumerate((
                'blunt_stone_wood_no_penetration',
                'blunt_stone_stone_no_penetration')):
            with self.subTest(profile=profile_id):
                world, enc, actor, stone, rng, _original = build_native_scene(
                    seed=614+index)
                speed = release_velocity_yd_s(strength=actor.STR(),
                    throw_skill_level=1, projectile_weight_lb=1.0,
                    heavy_load_reference_lb=100.0, height_inches=69.0)
                release = CartesianPosition(0.0, 0.0, 69.0 * .0254)
                nominal = project_drag_free_trajectory(
                    release_velocity_yd_s=speed, release_position=release,
                    landing_elevation_m=0.0, elevation_degrees=45.0,
                    azimuth_degrees=0.0)
                contact_time = .45
                contact = CartesianPosition(
                    release.x + nominal.velocity_m_s[0] * contact_time,
                    release.y + nominal.velocity_m_s[1] * contact_time,
                    release.z + nominal.velocity_m_s[2] * contact_time
                        - 5.0 * contact_time * contact_time)
                board_definition = ObjectDefinition(
                    'Explicitly profiled material body', .1, .1, .1,
                    100.0, 0.0, 2.0, 100.0,
                    tags={COLLISION_PROFILE_TAG: profile_id})
                board = ObjectInstance(board_definition,
                    'Profiled material body',
                    id=f'throw-demo/stone-profile-board-{index}')
                board.set_position(contact)
                board.set_geometry(AxisAlignedBox(.5, 5.0, 5.0))
                world.add_object(board); enc.add_object(board.id)

                enc.step(5)
                flight = stone.__dict__['_projectile_flight']
                self.assertEqual(stone.id, 'throw-demo/projectile')
                self.assertEqual(flight.collision_receipts[-1][0], profile_id)
                self.assertEqual(flight.collision_receipts[-1][1], 'rebound')
                self.assertEqual(flight.collision_receipts[-1][2], board.id)
                self.assertEqual(flight.status, 'in_flight')

                restored_world, restored_enc, restored_rng = load_save(
                    export_save(enc))
                restored_stone = restored_world.get_object_by_id(stone.id)
                self.assertEqual(restored_stone.id, stone.id)
                self.assertEqual(
                    restored_stone.__dict__['_projectile_flight'], flight)
                self.assertEqual(restored_stone.get_position(),
                                 stone.get_position())
                self.assertEqual(restored_enc.time, enc.time)
                enc.step(1)
                restored_enc.step(1)
                restored_stone = restored_world.get_object_by_id(stone.id)
                self.assertEqual(
                    restored_stone.__dict__['_projectile_flight'],
                    stone.__dict__['_projectile_flight'])
                self.assertEqual(restored_stone.get_position(),
                                 stone.get_position())
                self.assertEqual(restored_rng.state, rng.state)

    def test_native_throw_routes_registered_material_profile_pairs(self):
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        from spatial.geometry import AxisAlignedBox
        from throwing import project_drag_free_trajectory, release_velocity_yd_s

        pairs = (('wood_wood', 'wooden ball'),
                 ('metal_metal', 'metal ball'),
                 ('stone_stone', 'stone'),
                 ('elastic_ball_rigid', 'elastic ball'))
        for index, (profile_id, projectile_type) in enumerate(pairs):
            with self.subTest(profile=profile_id):
                world, enc, actor, _fixture_stone, _rng, original = (
                    build_native_scene(seed=720+index))
                enc._choice_book.undo(enc._choice_book.for_action(
                    original.id).id)
                projectile = ObjectInstance(ObjectDefinition(projectile_type,
                    1.0, .05, .05, 1.0, 0.0, 2.0, 100.0),
                    'Profiled test projectile', id=f'throw-demo/cal-{index}')
                projectile.set_position(CartesianPosition(0.0, 0.0, 0.0))
                world.add_object(projectile); enc.add_object(projectile.id)
                actor.add_possession(projectile.id)
                projectile.parent_container_id = actor.id
                actor.set_body_part_holds_object('right hand', projectile.id)
                speed = release_velocity_yd_s(strength=actor.STR(),
                    throw_skill_level=1, projectile_weight_lb=1.0,
                    heavy_load_reference_lb=100.0, height_inches=69.0)
                release = CartesianPosition(0.0, 0.0, 69.0 * .0254)
                nominal = project_drag_free_trajectory(
                    release_velocity_yd_s=speed, release_position=release,
                    landing_elevation_m=0.0, elevation_degrees=45.0,
                    azimuth_degrees=0.0)
                contact_time = .45
                contact = CartesianPosition(
                    nominal.velocity_m_s[0] * contact_time,
                    nominal.velocity_m_s[1] * contact_time,
                    release.z + nominal.velocity_m_s[2] * contact_time
                        - 5.0 * contact_time * contact_time)
                target = ObjectInstance(ObjectDefinition(
                    'Explicit profile target', .1, .1, .1, 100.0,
                    0.0, 2.0, 100.0,
                    tags={COLLISION_PROFILE_TAG: profile_id}),
                    'Explicit target', id=f'throw-demo/cal-target-{index}')
                target.set_position(contact)
                target.set_geometry(AxisAlignedBox(.5, 5.0, 5.0))
                world.add_object(target); enc.add_object(target.id)
                action = ThrowAction(world, actor.id, projectile.id,
                    enc.time, heavy_load_reference_lb=100.0,
                    elevation_degrees=45.0, azimuth_degrees=0.0,
                    landing_elevation_m=0.0,
                    id=f'throw-demo/cal-action-{index}')
                enc.schedule_choice((action,))
                enc.step(5)
                flight = projectile.__dict__['_projectile_flight']
                self.assertEqual(flight.collision_receipts[-1][0], profile_id)
                self.assertEqual(flight.collision_receipts[-1][1], 'rebound')
                self.assertEqual(flight.collision_receipts[-1][2], target.id)
                self.assertEqual(flight.status, 'in_flight')

    def test_native_throw_uses_explicit_soft_tissue_profile_on_being_contact(self):
        from object import ObjectDefinition, ObjectInstance
        from projectile_physics import COLLISION_PROFILE_TAG
        from throwing import (project_drag_free_trajectory,
            release_velocity_yd_s)

        world, enc, actor, _stone, _rng, original = build_native_scene(seed=152)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        arrow = ObjectInstance(ObjectDefinition('Arrow (war)', 1.0, .05,
            .05, 1.0, 0.0, 0.0, 4.0), 'Thrown war arrow',
            id='throw-demo/profile-being-arrow')
        arrow.set_position(CartesianPosition(0.0, 0.0, 0.0))
        world.add_object(arrow); enc.add_object(arrow.id)
        actor.add_possession(arrow.id); arrow.parent_container_id = actor.id
        speed = release_velocity_yd_s(strength=actor.STR(), throw_skill_level=1,
            projectile_weight_lb=1.0, heavy_load_reference_lb=100.0,
            height_inches=69.0)
        release = CartesianPosition(0.0, 0.0, 69.0 * .0254)
        nominal = project_drag_free_trajectory(release_velocity_yd_s=speed,
            release_position=release, landing_elevation_m=0.0,
            elevation_degrees=45.0, azimuth_degrees=0.0)
        contact_time = .45
        contact_x = nominal.velocity_m_s[0] * contact_time
        contact_z = (release.z + nominal.velocity_m_s[2] * contact_time
                     - 5.0 * contact_time * contact_time)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Profiled tissue target',
            id='throw-demo/profile-being')
        target.current.height = 69
        target.current.weight = 150
        target.current.tags[COLLISION_PROFILE_TAG] = 'arrow_soft_tissue_030m'
        target.set_position(CartesianPosition(contact_x, 0.0,
            max(0.0, contact_z - 1.0)))
        world.add_object(target); enc.add_being(target.id)
        original_target_hp = target.current.hit_points
        action = ThrowAction(world, actor.id, arrow.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45.0,
            azimuth_degrees=0.0, landing_elevation_m=0.0,
            id='throw-demo/profile-being-throw')
        enc.schedule_choice((action,)); enc.step(4)
        target_before_contact = target.get_position()
        enc.step(1, velocities={target.id: (.5, 0.0, 0.0)})
        flight = arrow.__dict__['_projectile_flight']
        self.assertEqual(flight.collision_object_id, target.id, repr(flight))
        self.assertEqual(flight.collision_receipts[-1][0],
            'arrow_soft_tissue_030m')
        self.assertEqual(flight.collision_receipts[-1][1], 'embedded')
        self.assertEqual(flight.embedded_in_target_id, target.id)
        self.assertAlmostEqual(flight.collision_receipts[-1][13],
                               flight.collision_receipts[-1][14], places=9)
        from measured_values import truncate_position
        self.assertEqual(arrow.get_position(),
                         truncate_position(flight.collision_position))
        self.assertLess(target.current.hit_points, original_target_hp)
        self.assertEqual(arrow.id, 'throw-demo/profile-being-arrow')
        unimpeded_target_x = target_before_contact.x + .5
        self.assertGreater(target.get_position().x, unimpeded_target_x,
            'moving tissue target must receive the represented arrow impulse after contact')
        enc.step(1, velocities={target.id: (.5, 0.0, 0.0)})
        self.assertEqual(arrow.get_position(), target.get_position())
        from native_persistence import export_save
        with tempfile.TemporaryDirectory(prefix='throw-being-embed-resume-') as temp:
            save_path = Path(temp) / 'throw-being-embedded.native.json'
            save_path.write_bytes(export_save(enc))
            child = r'''import json,sys
from native_persistence import load_save
world,enc,rng=load_save(open(sys.argv[1],'rb').read())
arrow_id,target_id=sys.argv[2:]
arrow=world.get_object_by_id(arrow_id);target=world.get_object_by_id(target_id)
enc.step(1,velocities={target_id:(.25,0.,0.)})
arrow=world.get_object_by_id(arrow_id);target=world.get_object_by_id(target_id)
print(json.dumps({'id':arrow.id,'embed':arrow.__dict__['_projectile_flight'].embedded_in_target_id,
 'arrow':arrow.get_position().as_tuple(),'target':target.get_position().as_tuple(),
 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), arrow.id, target.id],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        restored_state = json.loads(restored.stdout)
        enc.step(1, velocities={target.id: (.25, 0.0, 0.0)})
        self.assertEqual(restored_state['id'], arrow.id)
        self.assertEqual(restored_state['embed'], target.id)
        self.assertEqual(restored_state['arrow'], list(arrow.get_position().as_tuple()))
        self.assertEqual(restored_state['target'], list(target.get_position().as_tuple()))
        self.assertEqual(restored_state['rng'], json.loads(json.dumps(_rng.state)))

    def test_five_second_generic_throw_releases_on_adopted_weight_boundary(self):
        world, enc, actor, projectile, _rng, original = build_native_scene(seed=916)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        projectile.current.weight = 5.0
        action = ThrowAction(world, actor.id, projectile.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            id='throw-demo/five-second-object')
        self.assertEqual(action.end_time - action.start_time, 5)
        enc.schedule_choice((action,))
        enc.step(4)
        self.assertIsNone(action.resolution)
        self.assertNotIn('_projectile_flight', projectile.__dict__)
        enc.step(1)
        flight = projectile.__dict__['_projectile_flight']
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertEqual(flight.release_time, 5)
        self.assertEqual(flight.source_action_id, action.id)

    def test_six_and_seven_second_generic_throw_boundaries(self):
        for weight, duration in ((7.0, 6), (20.0, 7)):
            with self.subTest(weight=weight, duration=duration):
                world, enc, actor, projectile, _rng, original = build_native_scene(seed=917)
                enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
                projectile.current.weight = weight
                action = ThrowAction(world, actor.id, projectile.id, enc.time,
                    heavy_load_reference_lb=100.0, elevation_degrees=45,
                    id=f'throw-demo/{duration}-second-object')
                self.assertEqual(action.end_time-action.start_time, duration)
                enc.schedule_choice((action,))
                enc.step(duration - 1)
                self.assertIsNone(action.resolution)
                self.assertNotIn('_projectile_flight', projectile.__dict__)
                enc.step(1)
                flight = projectile.__dict__['_projectile_flight']
                self.assertEqual(action.resolution.outcome, 'released')
                self.assertEqual(flight.release_time, duration)
                self.assertEqual(flight.source_action_id, action.id)

    def test_buckler_penalizes_only_a_throw_from_the_attached_forearm_hand(self):
        from action_evaluation import ProjectileReleaseEffect
        from weapon import author_forearm_buckler_attachment

        def release_bonus(arm=None):
            world, enc, actor, _projectile, _rng, original = build_native_scene(seed=1221)
            enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
            weapon_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Held Throw weapon')
            actor.set_body_part_holds_object('right hand', weapon_id)
            if arm is not None:
                buckler_id = world.make_weapon_for_being(actor.id, 'Buckler', 'Throw test buckler')
                buckler = world.get_object_by_id(buckler_id)
                actor.possessions.append(buckler_id)
                buckler.parent_container_id = actor.id
                author_forearm_buckler_attachment(buckler, actor.id, arm)
            action = ThrowAction(world, actor.id, weapon_id, enc.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45,
                id='throw-demo/buckler-penalty')
            enc.schedule_choice((action,))
            enc.step(4)
            facts = enc.inspect_committed(4).action(action.id).facts
            effect = next(row for row in facts.effects
                          if type(row) is ProjectileReleaseEffect)
            return effect.attack_bonus, facts

        control_bonus, control = release_bonus()
        same_hand_bonus, same_hand = release_bonus('right')
        other_hand_bonus, other_hand = release_bonus('left')
        self.assertEqual(same_hand_bonus, control_bonus - 4)
        self.assertEqual(other_hand_bonus, control_bonus)

    def test_inspection_accepts_committed_weapon_projectile_release_transition(self):
        world, enc, actor, _projectile, _rng, original = build_native_scene(seed=816)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Helpless Target', id='throw-demo/fatal-target')
        target.current.hit_points = 0
        target.set_position(CartesianPosition(0.5, 0.0, 0.0))
        world.add_object(target);enc.add_being(target.id)
        enc.mark_aware(actor.id, target.id)
        weapon_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Coup Dagger')
        actor.set_body_part_holds_object('right hand', weapon_id)
        enc.add_object(weapon_id)
        action = ThrowAction(world, actor.id, weapon_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, coup_de_grace=True,
            id='throw-demo/fatal-release-inspection')
        enc.schedule_choice((action,))
        enc.step(RELEASE_BOUNDARY)

        committed = enc.inspect_committed(RELEASE_BOUNDARY)
        self.assertEqual(committed.action(action.id).facts.outcome, 'released')
        projectile_state = committed.target(weapon_id).projectile_state
        self.assertEqual(projectile_state.status, 'in_flight')
        self.assertEqual(projectile_state.source_action_id, action.id)
        self.assertEqual(projectile_state.source_effect_identity[2], action.id)

    def test_held_four_second_dagger_throw_uses_native_range_damage_profile(self):
        world, enc, actor, _projectile, rng, original = build_native_scene()
        book = enc.__dict__['_choice_book']
        book.undo(book.for_action(original.id).id)
        target_definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(target_definition, 'Target', id='throw-demo/dagger-target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        world.add_object(target);enc.add_being(target.id)
        weapon_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Thrown Dagger')
        enc.add_object(weapon_id)
        actor.set_body_part_holds_object('right hand', weapon_id)
        dagger = world.get_object_by_id(weapon_id)
        action = ThrowAction(world, actor.id, weapon_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/dagger-action')
        enc.schedule_choice((action,));enc.step(4)
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertNotIn(weapon_id, actor.weapons)
        self.assertNotIn(weapon_id, actor.possessions)
        self.assertNotIn(weapon_id, actor.current.body_parts.values())
        self.assertEqual(dagger.__dict__['_projectile_flight'].damage_potential,
                         dagger.current.attacks['R']['d'])
        initial_target_hp = target.current.hit_points
        for _ in range(4):
            if dagger.__dict__['_projectile_flight'].impact_outcome is not None:
                break
            enc.step(1)
        flight = dagger.__dict__['_projectile_flight']
        self.assertIn(flight.impact_outcome,
            ('hit','fatal','target_moved','accurate_no_contact'))
        if flight.impact_outcome == 'hit':
            self.assertLess(target.current.hit_points, initial_target_hp)

    def test_thrown_coup_de_grace_auto_criticals_helpless_target_with_fortitude_consequence(self):
        world, enc, actor, _projectile, rng, original = build_native_scene(seed=816)
        book = enc.__dict__['_choice_book']
        book.undo(book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Helpless Target', id='throw-demo/helpless-target')
        target.set_position(CartesianPosition(0.5, 0.0, 0.0))
        target.current.hit_points = 0
        world.add_object(target);enc.add_being(target.id)
        enc.mark_aware(actor.id, target.id)
        weapon_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Coup Dagger')
        actor.set_body_part_holds_object('right hand', weapon_id)
        enc.add_object(weapon_id)
        weapon = world.get_object_by_id(weapon_id)
        target.set_position(CartesianPosition(2.0, 0.0, 0.0))
        out_of_range = ThrowAction(world, actor.id, weapon_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, coup_de_grace=True,
            id='throw-demo/ranged-coup-too-far')
        with self.assertRaisesRegex(ValueError, 'within one yard'):
            out_of_range.prepare_schedule(enc)
        target.set_position(CartesianPosition(0.5, 0.0, 0.0))
        action = ThrowAction(world, actor.id, weapon_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, coup_de_grace=True,
            id='throw-demo/ranged-coup')
        enc.schedule_choice((action,))
        enc.step(4)
        flight = weapon.__dict__['_projectile_flight']
        self.assertTrue(flight.coup_de_grace)
        self.assertLessEqual(math.hypot(actor.get_position().x-target.get_position().x,
                                        actor.get_position().y-target.get_position().y), 0.9144)
        for _ in range(4):
            if weapon.__dict__['_projectile_flight'].impact_outcome is not None:
                break
            enc.step(1)
        flight = weapon.__dict__['_projectile_flight']
        self.assertIn(flight.impact_outcome, ('hit', 'fatal', 'accurate_no_contact'))
        effects = atomic_publication.target_effects_from(target, action.id)
        critical_damage = [row.effect.amount for row in effects
            if row.effect.__class__.__name__ == 'DamageEffect'
            and row.effect.target_id == target.id
            and row.effect.component == 'critical_bypass']
        self.assertEqual(len(critical_damage),
            1 if flight.impact_outcome in ('hit', 'fatal') else 0)

    def test_thrown_weapon_hit_applies_common_snapshot_shield_and_armor_effects(self):
        world, enc, actor, _projectile, rng, original = build_native_scene(seed=116)
        book = enc.__dict__['_choice_book']
        book.undo(book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Armored Target', id='throw-demo/armored-target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        world.add_object(target);enc.add_being(target.id)
        armor_id = world.make_armor_for_being(target.id, 'Leather armor', 'Target Armor')
        shield_id = world.make_weapon_for_being(target.id, 'Small shield', 'Target Shield')
        world.arm_being(target.id, shield_id, 'shield hand')
        enc.add_object(armor_id);enc.add_object(shield_id)
        dagger_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Thrown Dagger')
        actor.set_body_part_holds_object('right hand', dagger_id)
        enc.add_object(dagger_id)
        action = ThrowAction(world, actor.id, dagger_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/protected-hit')
        enc.schedule_choice((action,))
        rng.state = random.Random(116).getstate()
        enc.step(4)
        for _ in range(4):
            if world.get_object_by_id(dagger_id).__dict__['_projectile_flight'].impact_outcome is not None:
                break
            enc.step(1)
        flight = world.get_object_by_id(dagger_id).__dict__['_projectile_flight']
        self.assertIn(flight.impact_outcome, ('hit', 'accurate_no_contact'))
        shield_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(shield_id), action.id)
        armor_effects = atomic_publication.target_effects_from(
            world.get_object_by_id(armor_id), action.id)
        shield_protection = [row.effect for row in shield_effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'shield']
        if flight.impact_outcome == 'accurate_no_contact':
            self.assertEqual(shield_protection, [])
            self.assertEqual(armor_effects, ())
            return
        self.assertEqual(len(shield_protection), 1)
        protection = shield_protection[0]
        self.assertTrue(protection.intercepted)
        shield = world.get_object_by_id(shield_id)
        shield_size = int(shield.get_weapon_size())
        self.assertEqual(protection.passed,
                         protection.incoming - shield_size)
        self.assertTrue(any(row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'armor' for row in armor_effects))
        durability = [row.effect.amount for row in shield_effects
            if row.effect.__class__.__name__ == 'DamageEffect'
            and row.effect.component == 'shield']
        self.assertEqual((protection.incoming, protection.passed, durability),
                         (3, 1, [1]))
        armor_protection = next(row.effect for row in armor_effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'armor')
        self.assertEqual((armor_protection.incoming, armor_protection.passed), (1, 0))
        self.assertEqual(durability,
            [max(0, protection.incoming - shield_size)])

    def test_thrown_path_intersection_uses_planted_tower_as_one_shield(self):
        from spatial.geometry import OrientedPanel
        from spatial.occlusion import VisualOcclusion
        from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG
        world, enc, actor, _projectile, rng, original = build_native_scene(seed=116)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Tower-cover Target', id='throw-demo/tower-cover-target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        target.current.hit_points = 100
        world.add_object(target); enc.add_being(target.id)
        tower_id = world.make_weapon('Tower shield', 'Planted tower shield')
        tower = world.get_object_by_id(tower_id)
        tower.set_position(CartesianPosition(7.99, 0.0, 0.0))
        tower.set_geometry(OrientedPanel(.76, 1.52, 0))
        tower.set_visual_occlusion(VisualOcclusion(1.0))
        tower.current.tags[NATIVE_TOWER_SHIELD_PLANT_TAG] = {
            'version': 1, 'owner_id': actor.id, 'facing': 0}
        enc.add_object(tower_id)
        dagger_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Thrown Dagger')
        actor.set_body_part_holds_object('right hand', dagger_id)
        enc.add_object(dagger_id)
        action = ThrowAction(world, actor.id, dagger_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/planted-tower-intersection')
        enc.schedule_choice((action,))
        rng.state = random.Random(116).getstate()
        enc.step(4)
        flight = world.get_object_by_id(dagger_id).__dict__['_projectile_flight']
        tower_snapshot = None
        while flight.impact_outcome is None:
            if enc.time + 1 >= math.ceil(flight.impact_time):
                from action_evaluation import capture_snapshot
                tower_snapshot = capture_snapshot(enc, int(enc.time) + 1,
                                                   _decision_preflight=True)
            enc.step(1)
            flight = world.get_object_by_id(dagger_id).__dict__['_projectile_flight']
        from action_evaluation import _first_tower_shield_path_intersection
        panel_intersection = _first_tower_shield_path_intersection(tower_snapshot, flight)
        if panel_intersection is None:
            self.assertEqual(flight.impact_outcome, 'accurate_no_contact')
            return
        self.assertEqual(panel_intersection, tower_id)
        self.assertEqual(flight.impact_outcome, 'shield_blocked')
        effects = atomic_publication.target_effects_from(tower, action.id)
        protections = [row.effect for row in effects
            if row.effect.__class__.__name__ == 'ProtectionEffect'
            and row.effect.layer == 'shield']
        if flight.impact_outcome == 'hit':
            self.assertEqual(len(protections), 1)
            self.assertTrue(protections[0].intercepted)
            self.assertEqual(protections[0].target_id, tower_id)
        from spatial.ballistic_contacts import (
            certify_native_stationary_placements, query_ballistic_contacts)
        self.assertEqual(_first_tower_shield_path_intersection(
            tower_snapshot, flight), tower_id)
        placements = certify_native_stationary_placements(enc, flight, (tower,))
        geometry_contacts = query_ballistic_contacts(
            flight, placements, projectile_id=dagger_id)
        tower_contact = next(row for row in geometry_contacts
                             if row.object_id == tower_id)
        expected_elapsed = tower.geometry.ballistic_intersection_time(
            flight.release_position, flight.velocity_m_s,
            flight.impact_time-flight.release_time, tower.get_position(), 10.0)
        self.assertAlmostEqual(tower_contact.entry_time,
                               flight.release_time + expected_elapsed)

    def test_represented_missiles_stop_at_first_tower_and_persist_damage(self):
        """Explicit projectile facts exercise shield collision, not native Shoot."""
        from dataclasses import replace
        import json
        import os
        import subprocess
        import tempfile
        from unittest.mock import patch
        from action_evaluation import ProjectileReleaseEffect, bind_evaluation_result
        from action_evaluation import (_ProvisionalRandom, UnsupportedEvaluation,
                                       capture_snapshot, resolve_targeted_throw_arrival)
        from activities import ThrowAction
        from being import BeingInstance
        from native_persistence import export_save
        from spatial.geometry import OrientedPanel, Sphere
        from spatial.occlusion import VisualOcclusion
        from strategy import Strategy
        from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG

        world, enc, actor, _stone, rng, original = build_native_scene(seed=116)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Missile obstacle target', id='throw-demo/missile-target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        target.current.hit_points = 100
        world.add_object(target); enc.add_being(target.id)

        # Two independent Actions share the exact represented lane and panel.
        # This deliberately supplied projectile classification/damage profile
        # is an integration fixture, not a native ranged-combat Action.
        second_actor = BeingInstance(definition, 'Second missile producer',
                                     id='throw-demo/second-missile-producer')
        second_actor.set_position(CartesianPosition(0.0, 0.0, 0.0))
        second_actor.set_geometry(Sphere(.25))
        second_actor.set_skill_level(world.library.skill_dictionary, 'throw', 1)
        world.add_object(second_actor); enc.add_being(second_actor.id)

        panels = []
        for index, x in enumerate((7.98, 7.99), start=1):
            tower_id = world.make_weapon('Tower shield', f'Missile panel {index}')
            tower = world.get_object_by_id(tower_id)
            tower.set_position(CartesianPosition(x, 0.0, 0.0))
            tower.set_geometry(OrientedPanel(.76, 1.52, 0))
            tower.set_visual_occlusion(VisualOcclusion(1.0))
            tower.current.tags[NATIVE_TOWER_SHIELD_PLANT_TAG] = {
                'version': 1, 'owner_id': actor.id, 'facing': 0}
            enc.add_object(tower_id)
            panels.append(tower)

        daggers = []
        actions = []
        for owner, suffix in ((actor, 'one'), (second_actor, 'two')):
            weapon_id = world.make_weapon_for_being(owner.id, 'Dagger', f'Missile fixture {suffix}')
            world.get_object_by_id(weapon_id).current.attacks['R']['d'] = 10
            owner.set_body_part_holds_object('right hand', weapon_id)
            enc.add_object(weapon_id)
            daggers.append(world.get_object_by_id(weapon_id))
            action = ThrowAction(world, owner.id, weapon_id, enc.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45,
                target_id=target.id, id=f'throw-demo/missile-{suffix}')
            action.strategy = Strategy(extra_damage=10)
            actions.append(action)

        # A future ranged producer can supply these facts through the same
        # persisted release record. Current Throw itself remains non-missile.
        import observer_proposals
        evaluate = observer_proposals.evaluate_snapshot
        def explicit_missile_facts(snapshot, action_ids=None):
            result = evaluate(snapshot, action_ids)
            proposals = tuple(replace(proposal, effects=tuple(
                replace(effect, is_missile=True)
                if type(effect) is ProjectileReleaseEffect else effect
                for effect in proposal.effects)) for proposal in result.proposals)
            return bind_evaluation_result(snapshot, proposals, result.trace,
                                          result.provisional_rng_state)
        with patch.object(observer_proposals, 'evaluate_snapshot', explicit_missile_facts):
            enc.schedule_choice(tuple(actions))
            enc.step(4)

        # The represented path is already in flight. Moving the intended
        # Being does not erase an obstacle collision earlier on that path.
        enc.step(1, velocities={target.id: (0.1, 0.0, 0.0)})
        flights = [projectile.__dict__['_projectile_flight'] for projectile in daggers]
        self.assertTrue(all(flight.is_missile and flight.damage_potential == 10
                            for flight in flights))
        impact_boundary = max(math.ceil(flight.impact_time) for flight in flights)
        refusal_snapshot = capture_snapshot(enc, int(enc.time) + 1,
                                            _decision_preflight=True)
        refusal_rng = _ProvisionalRandom(rng.state)
        refusal_before = (refusal_rng.rng.getstate(), tuple(refusal_rng.trace))
        from action_evaluation import _first_tower_shield_path_intersection
        if _first_tower_shield_path_intersection(refusal_snapshot, flights[0]) is not None:
            with self.assertRaisesRegex(UnsupportedEvaluation, 'explicitly represented damage potential'):
                resolve_targeted_throw_arrival(refusal_snapshot,
                    replace(flights[0], damage_potential=None), daggers[0].id, refusal_rng)
            self.assertEqual((refusal_rng.rng.getstate(), tuple(refusal_rng.trace)), refusal_before)
        before_panel_hp = tuple(panel.hit_points() for panel in panels)
        wire = export_save(enc)
        with tempfile.TemporaryDirectory(prefix='shield-missile-') as directory:
            save_path = Path(directory) / 'represented-missile-obstacle.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
world,enc,_rng=load_save(Path(sys.argv[1]).read_bytes())
target_id,first_panel,second_panel=sys.argv[2:5]
projectiles=sys.argv[5:-1]
enc.step(int(sys.argv[-1]))
print(json.dumps({'time':enc.time,
 'outcomes':[world.get_object_by_id(i).__dict__['_projectile_flight'].impact_outcome for i in projectiles],
 'missile_flags':[world.get_object_by_id(i).__dict__['_projectile_flight'].is_missile for i in projectiles],
 'target_hp':world.get_object_by_id(target_id).hit_points(),
 'panel_hp':[world.get_object_by_id(i).hit_points() for i in (first_panel,second_panel)]},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                       PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), target.id, panels[0].id, panels[1].id,
                *(projectile.id for projectile in daggers),
                str(impact_boundary - enc.time)], cwd=Path(__file__).resolve().parents[1],
                env=env, check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh = json.loads(restored.stdout)
        while enc.time + 1 < impact_boundary:
            enc.step(1)
        before_impact = (rng.state, tuple(panel.current for panel in panels),
            tuple(panel.hit_points() for panel in panels), target.current.hit_points,
            tuple(projectile.__dict__['_projectile_flight'] for projectile in daggers),
            tuple(enc.__dict__['_atomic_interval_history']))
        publish = atomic_publication.publish_interval_candidate
        def fail_after_target_effects(encounter, candidate, **kwargs):
            if candidate.boundary == impact_boundary:
                kwargs['_fail_after'] = 'targets'
            return publish(encounter, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate', fail_after_target_effects):
            with self.assertRaises(PublicationFailure) as failed:
                enc.step(1)
        self.assertEqual(enc.time, impact_boundary - 1)
        self.assertEqual(rng.state, before_impact[0])
        self.assertEqual(tuple(panel.current for panel in panels), before_impact[1])
        self.assertEqual(tuple(panel.hit_points() for panel in panels), before_impact[2])
        self.assertEqual(target.current.hit_points, before_impact[3])
        self.assertTrue(all(projectile.__dict__['_projectile_flight'] is prior
            for projectile, prior in zip(daggers, before_impact[4])))
        self.assertEqual(tuple(enc.__dict__['_atomic_interval_history']), before_impact[5])
        enc.recover_transactional_progression(failed.exception.recovery_token)
        enc.step(1)
        outcomes = [flight.impact_outcome for flight in
                    [p.__dict__['_projectile_flight'] for p in daggers]]
        self.assertEqual(outcomes, fresh['outcomes'])
        for projectile in daggers:
            flight = projectile.__dict__['_projectile_flight']
            contact = projectile.__dict__['_atomic_projectile_history'][-1]
            if flight.collision_object_id is not None:
                self.assertIsNotNone(flight.collision_time)
                from measured_values import truncate_position
                self.assertEqual(truncate_position(flight.collision_position),
                                 projectile.get_position())
                self.assertEqual(truncate_position(flight.collision_position),
                                 contact.position)
                self.assertLess(flight.collision_time, flight.impact_time)
        self.assertEqual(target.current.hit_points, fresh['target_hp'])
        first_panel_losses = [sum(row.effect.amount for row in
            atomic_publication.target_effects_from(panels[0], action.id)
            if type(row.effect).__name__ == 'DamageEffect'
            and row.effect.component == 'shield') for action in actions]
        self.assertTrue(all(loss >= 0 for loss in first_panel_losses))
        self.assertEqual(fresh, {
            'time': enc.time,
            'outcomes': outcomes,
            'missile_flags': [True, True],
            'target_hp': target.current.hit_points,
            'panel_hp': [panels[0].hit_points(), panels[1].hit_points()],
        })

    def test_multi_shield_projectile_arrival_uses_prior_visible_flight_allocation(self):
        from action_evaluation import UnsupportedEvaluation
        from arena_perception import initialize_arena_perception
        from activities import DelayAction
        world, enc, actor, _projectile, rng, original = build_native_scene(seed=116)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Two-shield target', id='throw-demo/two-shield-target')
        # Keep the launched Dagger in flight across a committed observer
        # boundary so this test can allocate a shield from prior evidence.
        target.set_position(CartesianPosition(16.0, 0.0, 0.0))
        target.current.hit_points = 100
        world.add_object(target);enc.add_being(target.id)
        shield_ids = []
        for hand, name in (('left hand', 'Left shield'), ('right hand', 'Right shield')):
            shield_id = world.make_weapon_for_being(target.id, 'Small shield', name)
            world.arm_being(target.id, shield_id, hand)
            enc.add_object(shield_id)
            shield_ids.append(shield_id)
        dagger_id = world.make_weapon_for_being(actor.id, 'Dagger', 'Thrown Dagger')
        actor.set_body_part_holds_object('right hand', dagger_id)
        enc.add_object(dagger_id)
        initialize_arena_perception(enc)
        # Recast the fixture as a fresh generated Arena so Save exercises the
        # same activated native checkpoint contract as the browser session.
        enc.initiated = False
        enc.arena_activation_enabled = True
        enc.activate_arena_for_player_action(target.id,
            DelayAction(enc, target.id, defense=0, start_time=enc.time),
            rng_owner=rng)
        action = ThrowAction(world, actor.id, dagger_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/two-shield-arrival')
        enc.schedule_choice((action,))
        rng.state = random.Random(116).getstate()
        enc.step(4)
        dagger = world.get_object_by_id(dagger_id)
        flight = dagger.__dict__['_projectile_flight']
        impact_boundary = math.ceil(flight.impact_time)
        while enc.time + 1 < impact_boundary:
            enc.step(1)
        if flight.impact_time <= enc.time:
            self.fail('fixture must leave at least one allocation boundary after projectile release')
        ledger = target.__dict__['_arena_perception_ledger']
        self.assertTrue(any(row.entity_id == dagger_id
            and row.present_state == 'in_flight'
            and row.motion_interval is not None
            and flight.release_time <= row.time < enc.time for row in ledger.history))
        before = (enc.time, rng.state, target.current.hit_points,
                  tuple(world.get_object_by_id(key).hit_points() for key in shield_ids),
                  dagger.__dict__['_projectile_flight'])
        self.assertEqual(enc.time, before[0])
        shield_hp_before = tuple(world.get_object_by_id(key).hit_points()
                                 for key in shield_ids)
        enc.allocate_passive_shield_coverage(target.id, shield_ids[0], (dagger_id,))
        row = enc._shield_allocation_choices[-1]
        self.assertEqual(row[3], (dagger_id,))

        from native_persistence import export_save
        wire = export_save(enc)
        with tempfile.TemporaryDirectory(prefix='shield-projectile-restore-') as temp:
            save_path = Path(temp) / 'pending-visible-shield-allocation.json'
            save_path.write_bytes(wire)
            child = '''import json,sys
from pathlib import Path
from native_persistence import load_save
world,enc,_rng=load_save(Path(sys.argv[1]).read_bytes())
did,sid,pid=sys.argv[2:5];steps=int(sys.argv[5])
assert any(row[1]==did and row[2]==sid and row[3]==(pid,)
           for row in enc._shield_allocation_choices)
enc.step(steps);d=world.get_object_by_id(pid)
print(json.dumps({'time':enc.time,'outcome':d.__dict__['_projectile_flight'].impact_outcome,
 'target_hp':world.get_object_by_id(did).current.hit_points,
 'shield_hp':world.get_object_by_id(sid).hit_points()}))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                       PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), target.id, shield_ids[0], dagger_id, '1'],
                cwd=Path(__file__).resolve().parents[1], env=env, check=False,
                capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh_process_result = json.loads(restored.stdout)

        enc.step(1)
        resolved = dagger.__dict__['_projectile_flight']
        self.assertEqual(fresh_process_result['time'], enc.time)
        self.assertEqual(fresh_process_result['outcome'], resolved.impact_outcome)
        self.assertEqual(fresh_process_result['target_hp'], target.current.hit_points)
        self.assertEqual(fresh_process_result['shield_hp'],
                         world.get_object_by_id(shield_ids[0]).hit_points())
        self.assertIn(resolved.impact_outcome,
            ('hit', 'miss', 'fatal', 'target_moved', 'accurate_no_contact'))
        if resolved.impact_outcome == 'hit':
            shield_hp_after = tuple(world.get_object_by_id(key).hit_points()
                                    for key in shield_ids)
            self.assertLessEqual(shield_hp_after[0], shield_hp_before[0])
            self.assertEqual(shield_hp_after[1], shield_hp_before[1])
        self.assertNotEqual(rng.state, random.Random(116).getstate())

    def test_two_simultaneous_projectiles_allocate_distinct_carried_shields(self):
        from arena_perception import initialize_arena_perception
        from activities import DelayAction

        world, enc, first_thrower, _stone, rng, original = build_native_scene(
            seed=116)
        enc._choice_book.undo(enc._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Two-shield simultaneous target',
            id='throw-demo/two-shield-simultaneous-target')
        target.set_position(CartesianPosition(16.0, 0.0, 0.0))
        from spatial.geometry import Sphere
        target.set_geometry(Sphere(1.0))
        target.current.hit_points = 100
        world.add_object(target)
        enc.add_being(target.id)
        shield_ids = []
        shield_rows = []
        for hand, shield_type, name, magic_bonus, size_points in (
                ('left hand', 'Small shield', 'First simultaneous shield', 0, 0),
                ('right hand', 'Large shield', 'Second simultaneous shield', 5, 5)):
            shield_id = world.make_weapon_for_being(target.id, shield_type, name)
            shield = world.get_object_by_id(shield_id)
            shield.current.is_magical = magic_bonus > 0
            shield.current.magic_bonus = (magic_bonus if magic_bonus > 0 else None)
            world.arm_being(target.id, shield_id, hand)
            enc.add_object(shield_id)
            shield_ids.append(shield_id)
            shield_rows.append((shield_id, size_points))

        second_thrower = BeingInstance(definition, 'Second simultaneous thrower',
            id='throw-demo/second-simultaneous-thrower')
        second_thrower.set_position(CartesianPosition(0.0, 2.0, 0.0))
        second_thrower.set_skill_level(world.library.skill_dictionary, 'throw', 1)
        world.add_object(second_thrower)
        enc.add_being(second_thrower.id)
        throwers = (first_thrower, second_thrower)
        projectile_ids = []
        for index, thrower in enumerate(throwers, 1):
            dagger_id = world.make_weapon_for_being(thrower.id, 'Dagger',
                f'Simultaneous projectile {index}')
            thrower.set_body_part_holds_object('right hand', dagger_id)
            enc.add_object(dagger_id)
            projectile_ids.append(dagger_id)
        projectile_ids = tuple(projectile_ids)

        initialize_arena_perception(enc)
        enc.initiated = False
        enc.arena_activation_enabled = True
        enc.activate_arena_for_player_action(target.id,
            DelayAction(enc, target.id, defense=0, start_time=enc.time),
            rng_owner=rng)
        actions = tuple(ThrowAction(world, thrower.id, projectile_id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45.0,
            target_id=target.id, id=f'throw-demo/simultaneous-action-{index}')
            for index, (thrower, projectile_id) in enumerate(
                zip(throwers, projectile_ids), 1))
        enc.schedule_choice(actions)
        rng.state = random.Random(116).getstate()
        enc.step(4)
        flights = tuple(world.get_object_by_id(projectile_id)
            .__dict__['_projectile_flight'] for projectile_id in projectile_ids)
        arrival_boundaries = tuple(math.ceil(flight.impact_time) for flight in flights)
        self.assertEqual(arrival_boundaries[0], arrival_boundaries[1])
        while enc.time + 1 < arrival_boundaries[0]:
            enc.step(1)
        for projectile_id in projectile_ids:
            self.assertTrue(any(row.entity_id == projectile_id
                and row.present_state == 'in_flight'
                and row.motion_interval is not None
                and row.time < enc.time for row in target._arena_perception_ledger.history))
        for (shield_id, size_points), projectile_id in zip(
                shield_rows, projectile_ids):
            if projectile_id == projectile_ids[0]:
                enc.allocate_passive_shield_coverage(target.id, shield_id,
                    (projectile_id,), size_points=size_points)
        from melee_defense import MeleeDefense
        block = MeleeDefense(enc, target.id, throwers[1].id, kind='block',
            target_action_id=projectile_ids[1], weapon_id=shield_ids[1],
            shield_size_points=5, shield_timing_points=0,
            id='throw-demo/two-shield-simultaneous-block')
        enc.schedule_choice((block,))
        allocations = [row for row in enc._shield_allocation_choices
            if row[2] in shield_ids]
        self.assertEqual([(row[2], row[3]) for row in allocations],
            [(shield_ids[0], (projectile_ids[0],))])
        from dataclasses import asdict
        from native_persistence import export_save
        with tempfile.TemporaryDirectory(prefix='simultaneous-shield-save-') as folder:
            save_path = Path(folder) / 'two-allocated-projectiles.json'
            save_path.write_bytes(export_save(enc))
            child = r'''import json,sys
from pathlib import Path
from dataclasses import asdict
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
print(json.dumps({'allocations':enc._shield_allocation_choices,
 'flights':[asdict(world.get_object_by_id(identity).__dict__['_projectile_flight'])
            for identity in sys.argv[2:]], 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                PYTHONNOUSERSITE='1', PYTHONPATH=str(
                    Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), *projectile_ids],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh_state = json.loads(restored.stdout)
        self.assertEqual(fresh_state['allocations'], json.loads(json.dumps(
            enc._shield_allocation_choices)))
        self.assertEqual(fresh_state['flights'], json.loads(json.dumps(
            [asdict(world.get_object_by_id(identity).__dict__['_projectile_flight'])
             for identity in projectile_ids])))
        self.assertEqual(fresh_state['rng'], json.loads(json.dumps(rng.state)))

        # Resolve both arrivals in the same native boundary. The committed
        # allocation ledger must route each missile through its distinct held
        # shield while the target and both shield identities remain stable.
        shield_hp_before = tuple(world.get_object_by_id(identity).hit_points()
                                 for identity in shield_ids)
        enc.step(1)
        resolved_flights = tuple(world.get_object_by_id(identity)
            .__dict__['_projectile_flight'] for identity in projectile_ids)
        self.assertEqual(block.resolution.outcome, 'blocked')
        for flight, shield_id, action in zip(
                resolved_flights, shield_ids, actions):
            self.assertEqual(flight.impact_outcome, 'hit', repr(flight))
            protections = [row.effect for row in
                atomic_publication.target_effects_from(
                    world.get_object_by_id(shield_id), action.id)
                if row.effect.__class__.__name__ == 'ProtectionEffect'
                and row.effect.layer == 'shield']
            self.assertEqual(len(protections), 1,
                f"{flight!r} effects={atomic_publication.target_effects_from(
                    world.get_object_by_id(shield_id), action.id)!r}")
            self.assertEqual(protections[0].target_id, shield_id)
            self.assertNotEqual(flight.status, 'in_flight')
        shield_hp_after = tuple(world.get_object_by_id(identity).hit_points()
                                for identity in shield_ids)
        self.assertEqual(block.instrument_id, shield_ids[1])
        self.assertLessEqual(shield_hp_after[1], shield_hp_before[1])
        post_impact = export_save(enc)
        with tempfile.TemporaryDirectory(prefix='simultaneous-shield-impact-') as folder:
            save_path = Path(folder) / 'two-impacts.json'
            save_path.write_bytes(post_impact)
            child = r'''import json,sys
from pathlib import Path
from dataclasses import asdict
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
print(json.dumps({'time':enc.time,'flights':[asdict(world.get_object_by_id(identity).__dict__['_projectile_flight'])
 for identity in sys.argv[2:4]],'shield_hp':[world.get_object_by_id(identity).hit_points()
 for identity in sys.argv[4:]],'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                PYTHONNOUSERSITE='1', PYTHONPATH=str(
                    Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), *projectile_ids, *shield_ids],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        impact_state = json.loads(restored.stdout)
        self.assertEqual(impact_state['time'], enc.time)
        self.assertEqual(impact_state['flights'], json.loads(json.dumps(
            [asdict(flight) for flight in resolved_flights])))
        self.assertEqual(impact_state['shield_hp'], list(shield_hp_after))
        self.assertEqual(impact_state['rng'], json.loads(json.dumps(rng.state)))

    def test_targeted_throw_aims_at_explicit_being_point_without_body_geometry(self):
        world, enc, actor, projectile, _rng, original = build_native_scene()
        book = object.__getattribute__(enc, '__dict__')['_choice_book']
        book.undo(book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Target', id='throw-demo/target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        self.assertIsNone(target.geometry)
        world.add_object(target)
        enc.add_being(target.id)
        action = ThrowAction(world, actor.id, projectile.id, enc.time,
            heavy_load_reference_lb=100.0,
            elevation_degrees=45, target_id=target.id,
            landing_elevation_m=0.0, id='throw-demo/targeted-action')
        enc.schedule_choice((action,))
        enc.step(RELEASE_BOUNDARY)
        flight = projectile.__dict__['_projectile_flight']
        self.assertEqual(flight.target_id, target.id)
        self.assertNotEqual(flight.landing_position.x, target.get_position().x)
        self.assertEqual(flight.accuracy_model, 'estimated-throw-rayleigh-d100-v1')
        self.assertGreater(flight.dispersion_angle_degrees, 0)
        self.assertEqual(action.resolution.outcome, 'released')

    def test_target_movement_before_arrival_prevents_a_retroactive_attack_roll(self):
        world, enc, actor, projectile, rng, original = build_native_scene()
        book = object.__getattribute__(enc, '__dict__')['_choice_book']
        book.undo(book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(definition, 'Target', id='throw-demo/moving-target')
        target.set_position(CartesianPosition(8.0, 0.0, 0.0))
        world.add_object(target)
        enc.add_being(target.id)
        action = ThrowAction(world, actor.id, projectile.id, enc.time,
            heavy_load_reference_lb=100.0, elevation_degrees=45,
            target_id=target.id, id='throw-demo/moving-target-action')
        enc.schedule_choice((action,))
        enc.step(RELEASE_BOUNDARY)
        flight = projectile.__dict__['_projectile_flight']
        target.set_position(CartesianPosition(9.0, 0.0, 0.0))
        target_hp = target.current.hit_points
        rng_before = rng.state
        enc.step(4)
        resolved = projectile.__dict__['_projectile_flight']
        state = projectile.__dict__['_atomic_projectile_history'][-1]
        self.assertIn(resolved.impact_outcome, ('target_moved', 'accurate_no_contact'))
        self.assertIn(resolved.status, ('landed', 'in_flight'))
        if resolved.status == 'landed':
            self.assertEqual(state.position, flight.landing_position)
        self.assertEqual(target.current.hit_points, target_hp)
        self.assertEqual(state.impact_damage, 0)
        self.assertEqual(rng.state, rng_before)

    def test_simultaneous_targeted_arrivals_are_order_independent_and_stack_damage(self):
        results = []
        for reverse in (False, True):
            world, enc, actor, _initial_projectile, rng, original = build_native_scene(seed=422)
            book = object.__getattribute__(enc, '__dict__')['_choice_book']
            book.undo(book.for_action(original.id).id)
            definition = world.library.being_dictionary.get_object_definition('Human')
            target = BeingInstance(definition, 'Target', id='throw-demo/shared-target')
            target.set_position(CartesianPosition(8.0, 0.0, 0.0))
            second_actor = BeingInstance(definition, 'Second Thrower',
                id='throw-demo/second-thrower')
            second_actor.set_position(CartesianPosition(16.0, 0.0, 0.0))
            world.add_object(target);world.add_object(second_actor)
            enc.add_being(target.id);enc.add_being(second_actor.id)
            first_id = world.make_object_for_being(actor.id, 'Rock', 'First Rock')
            second_id = world.make_object_for_being(second_actor.id, 'Rock', 'Second Rock')
            enc.add_object(first_id);enc.add_object(second_id)
            first = ThrowAction(world, actor.id, first_id, enc.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45,
                target_id=target.id, id='throw-demo/first')
            second = ThrowAction(world, second_actor.id, second_id, enc.time,
                heavy_load_reference_lb=100.0, elevation_degrees=45,
                target_id=target.id, id='throw-demo/second')
            actions = (second, first) if reverse else (first, second)
            enc.schedule_choice(actions)
            # Give the first impact a natural 20 in both declaration orders.
            # This exercises a real hit while still leaving the second
            # projectile's result to common-snapshot simultaneous resolution.
            rng.state = random.Random(116).getstate()
            enc.step(4)
            hp_before_impact = target.current.hit_points
            enc.step(4)
            flights = [world.get_object_by_id(key).__dict__['_projectile_flight']
                       for key in (first_id, second_id)]
            damages = [world.get_object_by_id(key).__dict__[
                '_atomic_projectile_history'][-1].impact_damage
                for key in (first_id, second_id)]
            self.assertTrue(all(flight.impact_outcome in ('hit', 'miss', 'fatal', 'accurate_no_contact')
                                for flight in flights))
            self.assertEqual(hp_before_impact-target.current.hit_points, sum(damages))
            results.append((tuple(flight.impact_outcome for flight in flights),
                tuple(damages), target.current.hit_points, rng.state))
        self.assertEqual(results[0], results[1])

    def test_native_release_and_each_integer_flight_boundary(self):
        from measured_values import truncate_position
        world, enc, actor, projectile, rng, action = build_native_scene()
        initial_rng = rng.state
        authored_position = projectile.get_position()
        self.assertEqual(enc.active_reservations[0].object_id, projectile.id)
        self.assertIsNone(projectile.__dict__.get('_projectile_flight'))
        enc.step(3)
        self.assertEqual(projectile.get_position(), authored_position)
        self.assertIsNone(action.resolution)
        enc.step(1)
        speed, projection = build_projection()
        flight = projectile.__dict__['_projectile_flight']
        self.assertIs(type(flight), ProjectileFlight)
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertEqual(projectile.get_position(), projection.release_position)
        self.assertAlmostEqual(math.dist(flight.velocity_m_s, (0, 0, 0)), speed * 0.9144)
        from throwing import project_trajectory_from_velocity
        physical_projection = project_trajectory_from_velocity(
            velocity_m_s=flight.velocity_m_s,
            release_position=projection.release_position,
            landing_elevation_m=0.0)
        self.assertAlmostEqual(flight.impact_time,
            4 + physical_projection.flight_time_s)
        self.assertNotIn(projectile.id, actor.possessions)
        self.assertEqual(projectile.current.hit_points, 1)
        self.assertEqual(projectile.current.weight, PROJECTILE_WEIGHT_LB)
        self.assertEqual(actor.skill_use_history, [])
        self.assertNotEqual(rng.state, initial_rng)
        release_receipt = enc.__dict__['_atomic_interval_history'][-1]
        self.assertEqual(release_receipt.boundary, 4)
        release_rows = atomic_publication.target_effects_from(projectile, action.id)
        self.assertEqual(len([row for row in release_rows if row.effect.__class__.__name__ == 'ProjectileReleaseEffect']), 1)
        release_identity = next(row.identity for row in release_rows
            if row.effect.__class__.__name__ == 'ProjectileReleaseEffect')
        committed = atomic_publication._COMMITTED_RECEIPTS[id(release_receipt)]
        self.assertIs(committed[0](), release_receipt)
        self.assertIs(committed[1](), enc)
        self.assertTrue(release_receipt.committed)
        positions = [projectile.get_position()]
        previous_states = list(projectile.__dict__['_atomic_projectile_history'])
        for boundary in (5, 6, 7):
            enc.step(1)
            receipt = enc.__dict__['_atomic_interval_history'][-1]
            self.assertEqual(receipt.boundary, boundary)
            state = projectile.__dict__['_atomic_projectile_history'][-1]
            self.assertIs(type(state), ProjectileBoundaryState)
            self.assertEqual(state.source_effect_identity,
                             (release_identity.encounter_id, release_identity.boundary,
                              release_identity.source_action_id, release_identity.channel,
                              release_identity.slot))
            committed_flight = projectile.__dict__['_projectile_flight']
            self.assertEqual(state.status, 'in_flight')
            self.assertEqual(committed_flight.status, 'in_flight')
            self.assertEqual(state.impact_time, committed_flight.impact_time)
            expected = committed_flight.position_at(boundary)
            self.assertEqual(projectile.get_position(),
                             truncate_position(expected))
            positions.append(projectile.get_position())
            previous_states.append(state)
        self.assertEqual(projectile.__dict__['_projectile_flight'].status, 'in_flight')
        self.assertEqual(enc.time, 7)
        self.assertEqual(len(enc.__dict__['_atomic_interval_history']), 7)
        inspection = enc.inspect_committed(7)
        for boundary, expected_status in ((4,'in_flight'),(5,'in_flight'),
                                          (6,'in_flight'),(7,'in_flight')):
            inspected = enc.inspect_committed(boundary).target(projectile.id)
            self.assertEqual(inspected.projectile_state.status, expected_status)
            self.assertEqual(inspected.position, previous_states[boundary-4].position)
        self.assertNotEqual(rng.state, initial_rng)
        self.assertEqual(tuple(projectile.__dict__['_atomic_projectile_history']), tuple(previous_states))
        for prior, expected in zip(positions, previous_states):
            self.assertEqual(prior, expected.position)
        prior_position = projectile.get_position()
        committed_flight_history = tuple(projectile.__dict__['_atomic_projectile_history'])
        enc.step(1)
        self.assertNotEqual(projectile.get_position(), prior_position)
        self.assertGreater(len(projectile.__dict__['_atomic_projectile_history']),
                           len(committed_flight_history))

    def test_repeat_scene_has_identical_boundaries_effects_positions_and_rng(self):
        outputs = []
        for _ in range(2):
            _, enc, _, projectile, rng, action = build_native_scene(seed=913)
            before = rng.state
            for _ in range(7): enc.step(1)
            outputs.append((action.resolution.outcome,
                tuple((s.boundary, s.position.as_tuple(), s.status, s.impact_time,
                       s.source_effect_identity)
                      for s in projectile.__dict__['_atomic_projectile_history']),
                tuple(enc.__dict__['_atomic_interval_history'][-1].effect_ids), rng.state))
            self.assertNotEqual(rng.state, before)
        self.assertEqual(outputs[0], outputs[1])

    def test_overlapping_reservation_invalid_parameters_and_generic_base_refusal(self):
        world, enc, actor, projectile, rng, action = build_native_scene()
        competing = ThrowAction(world, actor.id, projectile.id, 0,
            heavy_load_reference_lb=100, elevation_degrees=45,
            id='throw-demo/competing')
        validation = enc.validate_choice(enc.propose_choice((competing,)))
        self.assertFalse(validation.valid)
        self.assertTrue(any('actively reserved' in d.reason for d in validation.diagnostics))
        self.assertNotIn(competing.id, world.event_history)
        projectile.current.weight = 51.0  # Above Strength 10's adopted 50 lb absolute limit.
        with self.assertRaisesRegex(ValueError, 'weight bracket'):
            action.prepare_schedule(enc)
        projectile.current.weight = PROJECTILE_WEIGHT_LB
        with self.assertRaises(ValueError):
            ThrowAction(world, actor.id, projectile.id, 0,
                heavy_load_reference_lb=100, elevation_degrees=float('nan'))
        generic = Action(world, 0, 4, 'throw', actor.id, None, projectile.id,
                         id='throw-demo/generic')
        rejected = enc.validate_choice(enc.propose_choice((generic,)))
        self.assertFalse(rejected.valid)
        self.assertTrue(any('unsupported transactional base Action activity' in d.reason
                            for d in rejected.diagnostics))

    def test_release_failure_rolls_back_and_deterministic_retry_commits(self):
        world, enc, actor, projectile, rng, action = build_native_scene()
        before_rng = rng.state
        original = atomic_publication.publish_interval_candidate
        def fail_after_target(encounter, candidate, **kwargs):
            if candidate.boundary == 4: kwargs['_fail_after'] = 'targets'
            return original(encounter, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate', fail_after_target):
            with self.assertRaises(PublicationFailure) as caught:
                enc.step(4)
        self.assertFalse(caught.exception.rollback_errors)
        self.assertEqual(enc.time, 3)
        self.assertEqual(projectile.get_position(), CartesianPosition(0, 0, 0))
        self.assertIn(projectile.id, actor.possessions)
        self.assertNotIn('_projectile_flight', projectile.__dict__)
        self.assertIsNone(action.resolution)
        self.assertEqual(enc.__dict__['_atomic_interval_history'][-1].boundary, 3)
        self.assertEqual(rng.state, before_rng)
        enc.recover_transactional_progression(caught.exception.recovery_token)
        enc.step(1)
        self.assertEqual(action.resolution.outcome, 'released')
        self.assertEqual(enc.last_processed_boundary, 4)

    def test_flight_boundary_failure_preserves_last_committed_state_and_retry(self):
        _, enc, _, projectile, rng, action = build_native_scene()
        enc.step(4)
        before_position = projectile.get_position()
        before_flight = projectile.__dict__['_projectile_flight']
        before_history = tuple(projectile.__dict__['_atomic_projectile_history'])
        before_receipts = tuple(enc.__dict__['_atomic_interval_history'])
        before_receipt_ids = set(atomic_publication._COMMITTED_RECEIPTS)
        original = atomic_publication.publish_interval_candidate
        def fail_after_movement(encounter, candidate, **kwargs):
            if candidate.boundary == 5: kwargs['_fail_after'] = 'movement'
            return original(encounter, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate', fail_after_movement):
            with self.assertRaises(PublicationFailure) as caught: enc.step(1)
        self.assertEqual(enc.time, 4)
        self.assertEqual(projectile.get_position(), before_position)
        self.assertIs(projectile.__dict__['_projectile_flight'], before_flight)
        self.assertEqual(tuple(projectile.__dict__['_atomic_projectile_history']), before_history)
        self.assertEqual(tuple(enc.__dict__['_atomic_interval_history']), before_receipts)
        self.assertEqual(set(atomic_publication._COMMITTED_RECEIPTS), before_receipt_ids)
        enc.recover_transactional_progression(caught.exception.recovery_token)
        enc.step(1)
        self.assertGreater(projectile.get_position().x, before_position.x)
        self.assertEqual(enc.last_processed_boundary, 5)

    def test_release_uses_the_common_post_movement_boundary_position(self):
        _, enc, actor, projectile, _, action = build_native_scene()
        enc.step(4, velocities={actor.id: (1.0, 0.0, 0.0)})
        self.assertEqual(actor.get_position(), CartesianPosition(4.0, 0.0, 0.0))
        self.assertEqual(projectile.get_position(),
                         CartesianPosition(4.0, 0.0, 69.0 * 0.0254))
        self.assertEqual(action.resolution.outcome, 'released')

    def test_in_flight_candidate_refuses_stale_object_position(self):
        _, enc, _, projectile, rng, _ = build_native_scene()
        enc.step(4)
        candidate=enc.prepare_interval_candidate(5,rng_owner=rng)
        # Keep the original native position object so restoring it doesn't
        # create a second identity change in the interval read fence.
        before=projectile.spatial_state.position
        projectile.spatial_state.position=CartesianPosition(before.x+0.25,before.y,before.z)
        with self.assertRaises(StaleInterval):
            validate_interval_candidate(enc,candidate,rng_owner=rng)
        projectile.spatial_state.position=before
        # A candidate stays stale once an authoritative dependency was
        # replaced, even if an equal position is later restored.
        with self.assertRaises(StaleInterval):
            validate_interval_candidate(enc,candidate,rng_owner=rng)


if __name__ == '__main__':
    unittest.main()
