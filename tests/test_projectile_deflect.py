"""Native prepared Deflect and chronological projectile redirection coverage."""
import math
import random
from dataclasses import replace
from types import SimpleNamespace
import unittest

from action_evaluation import _ProvisionalRandom
from interval_staging import (MovementSegment, _first_deflect_interception,
    _first_geometry_contact, _order_projectile_updates_by_deflect_event,
    ProjectileMotionUpdate)
from spatial.state import CartesianPosition
from throwing import ProjectileFlight, ProjectileBoundaryState


class ProjectileDeflectTests(unittest.TestCase):
    def scene(self, *, dexterity=25, armor_penalty=None, aware=True,
              defender_position=None, free_hands=True, projectile_weight=.25):
        armor_id = None if armor_penalty is None else 'armor'
        hands = {'left hand': None, 'right hand': None}
        if not free_hands:
            hands = {'left hand': 'held/left', 'right hand': 'held/right'}
        entities = {
            'defender': SimpleNamespace(id='defender', category='being',
                position=defender_position or CartesianPosition(0, 0, 0),
                geometry=None, data={
                    'skills': {'unarmed combat': 1}, 'height': 68,
                    'length': 72, 'weight': 150, 'posture': 'standing',
                    'armor_id': armor_id,
                    'armor_check_penalty': 0 if armor_penalty is None
                        else armor_penalty,
                'abilities': {'DEX': dexterity, 'STR': 10},
                    'body_parts': hands,
                    'states': {},
                    'target_awareness_history': ((1, ('projectile',)),)}),
        }
        if armor_id:
            entities[armor_id] = SimpleNamespace(id=armor_id,
                category='armor', position=None,
                data={'weight': 0})
        entities['projectile'] = SimpleNamespace(id='projectile',
            category='weapon', position=CartesianPosition(0, 0, .5),
            geometry=None,
            obj_type='Arrow (war)',
            data={'weight': projectile_weight, 'parent_container_id': None})
        action = SimpleNamespace(id='deflect/ready', family='defense',
            lifecycle='finished', actor_id='defender', order=0,
            data={'kind': 'deflect', 'ready_at': 1,
                  'deflect_polar_degrees': 0.0,
                  'deflect_azimuth_degrees': 0.0})
        snapshot = SimpleNamespace(boundary=2,
            awareness={'defender': ('projectile',) if aware else ()},
            actions={action.id: action}, entities=entities, encounter_map=None)
        flight = ProjectileFlight('shoot/release', 1, 5,
            CartesianPosition(-1, 0, .5), CartesianPosition(39, 0, -100),
            (10, 0, 0), -100,
            source_effect_identity=('test', 'projectile',
                'shoot/release', 0, 1), attacker_id='shooter',
            target_id='intended-target', is_missile=False)
        movement = (MovementSegment(1, 2, {}, {}, {}),)
        return snapshot, flight, movement

    def resolve(self, *, dexterity=25, armor_penalty=None):
        snapshot, flight, movement = self.scene(
            dexterity=dexterity, armor_penalty=armor_penalty)
        result = _first_deflect_interception(snapshot, flight, 'projectile',
            movement, _ProvisionalRandom(random.Random(3).getstate()), set())
        return flight, result

    def test_ready_deflect_physically_redirects_same_projectile_at_reach(self):
        snapshot, original, movement = self.scene()
        result = _first_deflect_interception(snapshot, original, 'projectile',
            movement, _ProvisionalRandom(random.Random(3).getstate()), set())
        redirected, action_id = result
        receipt = redirected.collision_receipts[-1]
        self.assertEqual(action_id, 'deflect/ready')
        self.assertEqual(receipt[:2], ('deflect', 'deflected'))
        self.assertEqual(receipt[2], action_id)
        self.assertEqual(len(redirected.trajectory_segments), 1)
        self.assertAlmostEqual(sum(v*v for v in redirected.trajectory_segments[-1][4:]),
            receipt[18] ** 2, places=8)
        self.assertGreater(redirected.impact_time, 1)
        self.assertIsNone(redirected.collision_object_id)
        self.assertTrue(redirected.is_missile)
        self.assertIsNone(redirected.target_id)
        self.assertIsNone(redirected.aim_feature_id)
        # A Throw redirected away from its original target must remain eligible
        # for actual later geometry contacts under its existing Object ID.
        from spatial.geometry import Sphere
        contact_time = receipt[4] + .4
        target_position = redirected.position_at(contact_time)
        for entity in snapshot.entities.values():
            if not hasattr(entity, 'geometry'):
                entity.geometry = None
        snapshot.entities['defender'].data.update({'height': 68,
            'weight': 150, 'posture': 'standing'})
        snapshot.encounter_map = None
        snapshot.entities['later-target'] = SimpleNamespace(
            id='later-target', category='object', position=target_position,
            geometry=Sphere(.15), data={})
        segment = MovementSegment(receipt[4], 2, {},
            {'later-target': target_position},
            {'later-target': target_position})
        contact = _first_geometry_contact(snapshot, redirected,
            'projectile', (segment,))
        self.assertIsNotNone(contact)
        self.assertEqual(contact[0].object_id, 'later-target')

    def test_native_deflect_one_check_covers_margin_zero_through_five(self):
        for margin in range(6):
            seed = 31 + margin
            probe = random.Random(seed)
            expected_roll = sum(probe.randint(1, 6) for _ in range(3))
            # The fixture reaches at 0.045 s: its adopted short-flight and
            # speed penalties total 13, so this Dexterity selects the exact
            # requested native success margin for the same seeded 3d6 roll.
            snapshot, flight, movement = self.scene(
                dexterity=expected_roll + 13 + margin)
            rng = _ProvisionalRandom(random.Random(seed).getstate())
            continued, action_id = _first_deflect_interception(snapshot,
                flight, 'projectile', movement, rng, set())
            receipt = continued.collision_receipts[-1]
            self.assertEqual(action_id, 'deflect/ready')
            self.assertEqual(receipt[1], 'deflected')
            self.assertEqual(receipt[9], expected_roll)
            self.assertEqual(receipt[11], margin)
            self.assertEqual([draw.purpose for draw in rng.trace],
                ['1d6', '1d6', '1d6', '1d100', '1d100'])
            self.assertAlmostEqual(receipt[18], receipt[19], places=8)

    def test_native_contact_applies_short_flight_penalty_once(self):
        # The incoming projectile follows a level arc at each desired contact
        # time. The extra 0.67 m places the actual reach entry at the target
        # time after accounting for the reference arm sphere.
        expected = ((.95, 1), (.80, 2), (.55, 5), (.30, 7))
        for elapsed, penalty in expected:
            with self.subTest(elapsed=elapsed):
                snapshot, flight, movement = self.scene(dexterity=100)
                flight = replace(flight,
                    release_position=CartesianPosition(
                        -(10*elapsed+.67), 0, .5),
                    velocity_m_s=(10, 0, 5*elapsed))
                rng = _ProvisionalRandom(random.Random(3).getstate())
                continued, action_id = _first_deflect_interception(
                    snapshot, flight, 'projectile', movement, rng, set())

                self.assertIsNotNone(continued)
                receipt = continued.collision_receipts[-1]
                self.assertEqual(action_id, 'deflect/ready')
                self.assertEqual(receipt[1], 'deflected')
                self.assertAlmostEqual(receipt[4] - flight.release_time,
                    elapsed, delta=.01)
                self.assertEqual(receipt[12], penalty)
                self.assertEqual([draw.purpose for draw in rng.trace],
                    ['1d6', '1d6', '1d6', '1d100', '1d100'])

    def test_chosen_deflect_direction_changes_heading_not_the_single_check(self):
        outcomes = []
        for polar, azimuth in ((0.0, 0.0), (90.0, 90.0)):
            snapshot, flight, movement = self.scene(dexterity=40)
            action = snapshot.actions['deflect/ready']
            action.data['deflect_polar_degrees'] = polar
            action.data['deflect_azimuth_degrees'] = azimuth
            rng = _ProvisionalRandom(random.Random(37).getstate())
            redirected, action_id = _first_deflect_interception(snapshot,
                flight, 'projectile', movement, rng, set())
            receipt = redirected.collision_receipts[-1]
            self.assertEqual(action_id, action.id)
            self.assertEqual(receipt[1], 'deflected')
            self.assertEqual(receipt[14:16], (polar, azimuth))
            outcomes.append((receipt,
                redirected.trajectory_segments[-1][4:7], tuple(rng.trace)))

        first, second = outcomes
        self.assertEqual(first[0][9:12], second[0][9:12],
            'the same single 3d6 check and margin must ignore direction input')
        self.assertEqual(first[0][16:18], second[0][16:18],
            'direction changes reuse the same cap-area samples')
        self.assertEqual(first[2], second[2])
        self.assertAlmostEqual(first[0][18], second[0][18], places=8)
        self.assertAlmostEqual(first[0][19], second[0][19], places=8)
        cosine = sum(a*b for a, b in zip(first[1], second[1])) / (
            first[0][19] * second[0][19])
        self.assertLess(cosine, .2,
            'selected polar/azimuth must steer the actual outgoing trajectory')

    def test_multiple_projectiles_prioritize_earliest_deflect_over_identity(self):
        snapshot, earlier, movement = self.scene()
        later_id = 'later-projectile'
        later = replace(earlier,
            source_action_id='a-later-release',
            source_effect_identity=('test', later_id, 'a-later-release', 0, 1),
            release_position=CartesianPosition(-2, 0, .5))
        earlier = replace(earlier,
            source_action_id='z-earlier-release',
            source_effect_identity=('test', 'projectile', 'z-earlier-release', 0, 1))
        actor = snapshot.entities['defender']
        actor.data['target_awareness_history'] = ((1,
            ('projectile', later_id)),)
        snapshot.awareness['defender'] = ('projectile', later_id)
        snapshot.entities[later_id] = SimpleNamespace(id=later_id,
            category='weapon', position=later.release_position,
            geometry=None,
            data={'weight': .25})

        def update(identity, flight):
            state = ProjectileBoundaryState(flight.source_action_id, 2,
                flight.position_at(2), 'in_flight', flight.impact_time,
                flight.source_effect_identity)
            return ProjectileMotionUpdate(identity, flight, flight, state)

        rows = (update(later_id, later), update('projectile', earlier))
        ordered = _order_projectile_updates_by_deflect_event(
            snapshot, rows, movement, set())
        self.assertEqual([row.object_id for row in ordered],
            ['projectile', later_id])

    def test_equal_time_deflect_events_use_stable_projectile_identity(self):
        snapshot, first, movement = self.scene()
        second_id = 'second-projectile'
        first = replace(first, source_action_id='z-release',
            source_effect_identity=('test', 'projectile', 'z-release', 0, 1))
        second = replace(first, source_action_id='a-release',
            source_effect_identity=('test', second_id, 'a-release', 0, 1))
        actor = snapshot.entities['defender']
        actor.data['target_awareness_history'] = ((1,
            ('projectile', second_id)),)
        snapshot.awareness['defender'] = ('projectile', second_id)
        snapshot.entities[second_id] = SimpleNamespace(id=second_id,
            category='weapon', position=second.release_position,
            geometry=None, data={'weight': .25})

        def update(identity, flight):
            state = ProjectileBoundaryState(flight.source_action_id, 2,
                flight.position_at(2), 'in_flight', flight.impact_time,
                flight.source_effect_identity)
            return ProjectileMotionUpdate(identity, flight, flight, state)

        rows = (update('projectile', first), update(second_id, second))
        forward = _order_projectile_updates_by_deflect_event(
            snapshot, rows, movement, set())
        reverse = _order_projectile_updates_by_deflect_event(
            snapshot, tuple(reversed(rows)), movement, set())
        self.assertEqual([row.object_id for row in forward],
                         ['projectile', second_id])
        self.assertEqual([row.object_id for row in reverse],
                         ['projectile', second_id])

    def test_one_readied_deflect_is_allocated_once_for_same_boundary_missiles(self):
        snapshot, first, movement = self.scene()
        second_id = 'second-projectile'
        first = replace(first, source_action_id='z-release',
            source_effect_identity=('test', 'projectile', 'z-release', 0, 1))
        second = replace(first, source_action_id='a-release',
            source_effect_identity=('test', second_id, 'a-release', 0, 1))
        actor = snapshot.entities['defender']
        actor.data['target_awareness_history'] = ((1,
            ('projectile', second_id)),)
        snapshot.awareness['defender'] = ('projectile', second_id)
        snapshot.entities[second_id] = SimpleNamespace(id=second_id,
            category='weapon', position=second.release_position,
            geometry=None, data={'weight': .25})

        def update(identity, flight):
            state = ProjectileBoundaryState(flight.source_action_id, 2,
                flight.position_at(2), 'in_flight', flight.impact_time,
                flight.source_effect_identity)
            return ProjectileMotionUpdate(identity, flight, flight, state)

        incoming = (update(second_id, second), update('projectile', first))
        ordered = _order_projectile_updates_by_deflect_event(
            snapshot, incoming, movement, set())
        rng = _ProvisionalRandom(random.Random(3).getstate())
        spent = set()
        redirected = []
        for row in ordered:
            result = _first_deflect_interception(snapshot, row.next_flight,
                row.object_id, movement, rng, spent)
            if result is not None:
                flight, action_id = result
                redirected.append((row.object_id, flight, action_id))
                spent.add(action_id)

        self.assertEqual([row[0] for row in redirected], ['projectile'])
        self.assertEqual(redirected[0][2], 'deflect/ready')
        self.assertEqual(redirected[0][1].collision_receipts[-1][1],
                         'deflected')
        self.assertEqual([draw.purpose for draw in rng.trace],
            ['1d6', '1d6', '1d6', '1d100', '1d100'])

    def test_real_native_encounter_redirects_at_margins_zero_through_five(self):
        from being import BeingInstance
        from melee_defense import MeleeDefense
        from native_throw_arena import build_native_scene

        def resolve(dexterity):
            world, encounter, _thrower, projectile, _rng, _throw = (
                build_native_scene(seed=141))
            definition = world.library.being_dictionary.get_object_definition('Human')
            defender = BeingInstance(definition, 'Margin Deflector',
                id='throw-demo/margin-deflector')
            defender.current.abilities.set_ability('DEX', dexterity)
            defender.set_skill_level(world.library.skill_dictionary,
                'unarmed combat', 1)
            defender.set_position(CartesianPosition(0, 0, 0))
            world.add_object(defender); encounter.add_being(defender.id)
            encounter.mark_aware(defender.id, projectile.id)
            ready = MeleeDefense(encounter, defender.id, kind='deflect',
                deflect_polar_degrees=90, deflect_azimuth_degrees=90,
                id='throw-demo/margin-deflect-ready')
            encounter.schedule_choice((ready,)); encounter.step(1); encounter.step(3)
            flight = projectile.__dict__['_projectile_flight']
            predicted = flight.position_at(min(4.25, flight.impact_time-.01))
            defender.set_position(CartesianPosition(predicted.x, predicted.y,
                predicted.z-68*.0254/2))
            encounter.step(1)
            updated = projectile.__dict__['_projectile_flight']
            receipt = next(row for row in updated.collision_receipts
                           if row[0] == 'deflect')
            return receipt, updated

        reference, _ = resolve(100)
        self.assertEqual(reference[1], 'deflected')
        unmodified_dexterity = 100 - reference[11]
        for margin in range(6):
            with self.subTest(margin=margin):
                receipt, updated = resolve(unmodified_dexterity + margin)
                self.assertEqual(receipt[1], 'deflected')
                self.assertEqual(receipt[11], margin)
                self.assertAlmostEqual(receipt[18], receipt[19], places=8)
                self.assertEqual(updated.status,
                    'landed' if updated.impact_time <= 5 else 'in_flight')
                self.assertEqual(len(updated.trajectory_segments), 1)

    def test_deflected_miss_commits_its_own_landing_endpoint(self):
        """A redirected miss lands on its projected plane, not an endless horizon."""
        from being import BeingInstance
        from melee_defense import MeleeDefense
        from native_throw_arena import build_native_scene

        world, encounter, _thrower, projectile, _rng, _throw = (
            build_native_scene(seed=141))
        definition = world.library.being_dictionary.get_object_definition('Human')
        defender = BeingInstance(definition, 'Endpoint Deflector',
            id='throw-demo/endpoint-deflector')
        defender.current.abilities.set_ability('DEX', 100)
        defender.set_skill_level(world.library.skill_dictionary,
            'unarmed combat', 1)
        defender.set_position(CartesianPosition(0, 0, 0))
        world.add_object(defender); encounter.add_being(defender.id)
        encounter.mark_aware(defender.id, projectile.id)
        ready = MeleeDefense(encounter, defender.id, kind='deflect',
            deflect_polar_degrees=65, deflect_azimuth_degrees=210,
            id='throw-demo/endpoint-deflect-ready')
        encounter.schedule_choice((ready,)); encounter.step(1); encounter.step(3)
        incoming = projectile.__dict__['_projectile_flight']
        contact_time = min(4.25, incoming.impact_time-.01)
        predicted = incoming.position_at(contact_time)
        defender.set_position(CartesianPosition(predicted.x, predicted.y,
            predicted.z-68*.0254/2))
        encounter.step(1)

        redirected = projectile.__dict__['_projectile_flight']
        self.assertEqual(redirected.impact_outcome, 'deflected',
            (redirected.status, redirected.impact_time,
             redirected.collision_receipts[-1]))
        self.assertEqual(redirected.status, 'in_flight')
        endpoint_boundary = math.ceil(redirected.impact_time)
        self.assertGreater(endpoint_boundary, encounter.time)
        self.assertEqual(redirected.collision_object_id, None)
        self.assertEqual(redirected.collision_receipts[-1][1], 'deflected')
        encounter.step(endpoint_boundary-encounter.time)

        settled = projectile.__dict__['_projectile_flight']
        self.assertEqual(settled.status, 'landed')
        self.assertEqual(settled.impact_time, redirected.impact_time)
        self.assertEqual(settled.landing_position.z,
            settled.landing_elevation_m)
        self.assertEqual(settled.collision_object_id, None)
        state = projectile.__dict__['_atomic_projectile_history'][-1]
        self.assertEqual(state.status, 'landed')
        self.assertEqual(state.impact_time, settled.impact_time,
            'redirect landing time must not be replaced by a stale miss horizon')

    def test_pending_deflect_readiness_restores_and_resolves_in_fresh_process(self):
        import json, os, subprocess, sys, tempfile
        from pathlib import Path
        from being import BeingInstance
        from melee_defense import MeleeDefense
        from native_persistence import export_save
        from native_throw_arena import build_native_scene

        world, encounter, _thrower, _projectile, rng, original = (
            build_native_scene(seed=141))
        encounter._choice_book.undo(encounter._choice_book.for_action(original.id).id)
        definition = world.library.being_dictionary.get_object_definition('Human')
        defender = BeingInstance(definition, 'Restored Deflector',
            id='throw-demo/restored-deflector')
        defender.set_skill_level(world.library.skill_dictionary,
            'unarmed combat', 1)
        defender.set_position(CartesianPosition(0.0, 0.0, 0.0))
        world.add_object(defender); encounter.add_being(defender.id)
        ready = MeleeDefense(encounter, defender.id, kind='deflect',
            deflect_polar_degrees=65, deflect_azimuth_degrees=210,
            id='throw-demo/restored-deflect-ready')
        encounter.schedule_choice((ready,))
        wire = export_save(encounter)

        with tempfile.TemporaryDirectory(prefix='pending-deflect-resume-') as temp:
            save_path = Path(temp) / 'pending-deflect.native.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
action=next(member.action for record in enc._choice_book._choices.values()
 for member in record.members if member.action.id==sys.argv[2]);enc.step(1)
print(json.dumps({'time':enc.time,'outcome':action.resolution.outcome,
 'polar':action.deflect_polar_degrees,'azimuth':action.deflect_azimuth_degrees,
 'rng':rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), ready.id], cwd=Path(__file__).resolve().parents[1],
                env=env, check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        fresh_process_result = json.loads(restored.stdout)

        encounter.step(1)
        self.assertEqual(ready.resolution.outcome, 'ready')
        self.assertEqual(fresh_process_result['time'], encounter.time)
        self.assertEqual(fresh_process_result['outcome'], ready.resolution.outcome)
        self.assertEqual(fresh_process_result['polar'], ready.deflect_polar_degrees)
        self.assertEqual(fresh_process_result['azimuth'], ready.deflect_azimuth_degrees)
        self.assertEqual(fresh_process_result['rng'], json.loads(json.dumps(rng.state)))

    def test_failed_roll_records_attempt_without_changing_physical_flight(self):
        original, (failed, action_id) = self.resolve(
            dexterity=10, armor_penalty=20)
        self.assertEqual(action_id, 'deflect/ready')
        self.assertEqual(failed.collision_receipts[-1][1], 'deflect_failed')
        self.assertEqual(failed.trajectory_segments, original.trajectory_segments)
        self.assertEqual(failed.velocity_m_s, original.velocity_m_s)
        self.assertEqual(failed.impact_time, original.impact_time)

    def test_out_of_reach_does_not_attempt_or_consume_rng(self):
        snapshot, flight, movement = self.scene(
            defender_position=CartesianPosition(0, 3, 0))
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_unaware_or_occupied_handed_deflector_has_no_attempt(self):
        for options in ({'aware': False}, {'free_hands': False}):
            with self.subTest(options=options):
                snapshot, flight, movement = self.scene(**options)
                rng = _ProvisionalRandom(random.Random(3).getstate())
                before = (rng.rng.getstate(), tuple(rng.trace))
                self.assertIsNone(_first_deflect_interception(snapshot, flight,
                    'projectile', movement, rng, set()))
                self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_deflect_requires_uninterrupted_boundary_awareness_of_full_flight(self):
        snapshot, flight, movement = self.scene()
        snapshot.boundary = 4
        actor = snapshot.entities['defender']
        actor.data['target_awareness_history'] = (
            (1, ('projectile',)), (2, ('projectile',)),
            (3, ()))  # cleared, then reacquired currently
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

        actor.data['target_awareness_history'] = (
            (1, ('projectile',)), (2, ('projectile',)),
            (3, ('projectile',)))
        result = _first_deflect_interception(snapshot, flight, 'projectile',
            movement, rng, set())
        self.assertIsNotNone(result)

    def test_arena_deflect_requires_observer_owned_flight_evidence_each_boundary(self):
        snapshot, flight, movement = self.scene()
        snapshot.boundary = 4
        actor = snapshot.entities['defender']
        actor.data['arena_projectile_observations'] = (
            ('projectile', 1, 'in_flight', True),
            ('projectile', 2, 'in_flight', True),
            ('projectile', 3, 'in_flight', True),
        )
        # The Arena ledger is this observer's evidence authority, even when
        # retained Encounter Awareness has not imported a newly seen Object.
        snapshot.awareness = {'defender': ()}
        result = _first_deflect_interception(snapshot, flight, 'projectile',
            movement, _ProvisionalRandom(random.Random(3).getstate()), set())
        self.assertIsNotNone(result)

        for evidence in (
                (('projectile', 1, 'in_flight', True),
                 ('projectile', 3, 'in_flight', True)),
                (('projectile', 1, 'in_flight', True),
                 ('projectile', 2, 'in_flight', False),
                 ('projectile', 3, 'in_flight', True))):
            actor.data['arena_projectile_observations'] = evidence
            rng = _ProvisionalRandom(random.Random(3).getstate())
            before = (rng.rng.getstate(), tuple(rng.trace))
            self.assertIsNone(_first_deflect_interception(snapshot, flight,
                'projectile', movement, rng, set()))
            self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_within_interval_opaque_sightline_gap_prevents_deflect(self):
        from spatial.geometry import Sphere
        from spatial.occlusion import VisualOcclusion

        snapshot, flight, movement = self.scene()
        probe = _first_deflect_interception(snapshot, flight, 'projectile',
            movement, _ProvisionalRandom(random.Random(3).getstate()), set())
        contact_time = probe[0].collision_receipts[-1][4]
        target = flight.position_at(contact_time)
        eye = CartesianPosition(0, 0, 68*.0254*.85)
        midpoint = CartesianPosition((eye.x+target.x)/2,
            (eye.y+target.y)/2, (eye.z+target.z)/2)
        snapshot.entities['opaque-divider'] = SimpleNamespace(
            id='opaque-divider', category='object', position=midpoint,
            geometry=Sphere(.2), visual_occlusion=VisualOcclusion(1.0),
            data={})
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_sub_20ms_opaque_sightline_gap_is_rejected_without_rng_use(self):
        from spatial.geometry import Sphere
        from spatial.occlusion import VisualOcclusion

        snapshot, flight, movement = self.scene()
        probe = _first_deflect_interception(snapshot, flight, 'projectile',
            movement, _ProvisionalRandom(random.Random(3).getstate()), set())
        contact_time = probe[0].collision_receipts[-1][4]
        at = flight.release_time + (contact_time-flight.release_time)*.371
        actor = snapshot.entities['defender']
        eye = CartesianPosition(actor.position.x, actor.position.y,
            actor.position.z + 68*.0254*.85)
        projectile_position = flight.position_at(at)
        center = CartesianPosition((eye.x+projectile_position.x)/2,
            (eye.y+projectile_position.y)/2,
            (eye.z+projectile_position.z)/2)
        snapshot.entities['sub-20ms-opaque-divider'] = SimpleNamespace(
            id='sub-20ms-opaque-divider', category='object', position=center,
            geometry=Sphere(.01), visual_occlusion=VisualOcclusion(1.0),
            data={})
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_being_contact_before_reach_prevents_retroactive_deflect_without_rng(self):
        from spatial.geometry import Sphere
        snapshot, flight, movement = self.scene()
        snapshot.entities['earlier-being'] = SimpleNamespace(
            id='earlier-being', category='being',
            position=CartesianPosition(-.9, 0, .5), geometry=Sphere(.02),
            data={'collision_profile_id': 'arrow_soft_tissue_030m',
                  'weight': 150, 'armor_id': None})
        physical_contact = _first_geometry_contact(snapshot, flight,
            'projectile', movement)
        self.assertIsNotNone(physical_contact)
        self.assertEqual(physical_contact[0].object_id, 'earlier-being')
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_exact_profiled_being_contact_tie_prevents_retroactive_deflect_without_rng(self):
        from spatial.geometry import Sphere
        snapshot, flight, movement = self.scene()
        reach_time, _action_id = _first_deflect_interception(snapshot, flight,
            'projectile', movement, None, set(), preview=True)
        position = flight.position_at(reach_time)
        velocity = flight.active_motion_at(reach_time)[2]
        speed = math.sqrt(sum(value*value for value in velocity))
        radius = .01
        center = CartesianPosition(*(coordinate + component/speed*radius
            for coordinate, component in zip(position.as_tuple(), velocity)))
        snapshot.entities['equal-time-contact'] = SimpleNamespace(
            id='equal-time-contact', category='being', position=center,
            geometry=Sphere(radius), data={
                'collision_profile_id': 'arrow_soft_tissue_030m',
                'weight': 150, 'armor_id': None})

        contact = _first_geometry_contact(snapshot, flight, 'projectile', movement)
        self.assertIsNotNone(contact)
        self.assertAlmostEqual(contact[0].entry_time, reach_time, places=12)
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_overweight_projectile_is_ineligible_without_rng_use(self):
        snapshot, flight, movement = self.scene(projectile_weight=34)
        rng = _ProvisionalRandom(random.Random(3).getstate())
        before = (rng.rng.getstate(), tuple(rng.trace))
        self.assertIsNone(_first_deflect_interception(snapshot, flight,
            'projectile', movement, rng, set()))
        self.assertEqual((rng.rng.getstate(), tuple(rng.trace)), before)

    def test_native_throw_is_intercepted_by_prepared_deflect_and_keeps_object_id(self):
        from being import BeingInstance
        from melee_defense import MeleeDefense
        from native_throw_arena import build_native_scene
        from spatial.geometry import Sphere

        world, encounter, thrower, stone, _rng, initial_throw = build_native_scene(seed=141)
        encounter._choice_book.undo(
            encounter._choice_book.for_action(initial_throw.id).id)
        from object import ObjectDefinition, ObjectInstance
        projectile = ObjectInstance(ObjectDefinition('Arrow (war)', 1.0,
            .05, .05, 1.0, 0.0, 0.0, 4.0), 'Deflected native Throw arrow',
            id='throw-demo/projectile-arrow')
        projectile.set_position(CartesianPosition(0.0, 0.0, 0.0))
        world.add_object(projectile)
        encounter.add_object(projectile.id)
        thrower.possessions.remove(stone.id)
        stone.parent_container_id = None
        thrower.add_possession(projectile.id)
        projectile.parent_container_id = thrower.id
        from activities import ThrowAction
        throw_action = ThrowAction(world, thrower.id, projectile.id,
            encounter.time, heavy_load_reference_lb=100.0,
            elevation_degrees=45.0, landing_elevation_m=0.0,
            id='throw-demo/profiled-arrow-throw')
        encounter.schedule_choice((throw_action,))
        definition = world.library.being_dictionary.get_object_definition('Human')
        defender = BeingInstance(definition, 'Deflector', id='throw-demo/deflector')
        defender.current.abilities.set_ability('DEX', 25)
        defender.set_skill_level(world.library.skill_dictionary,
            'unarmed combat', 1)
        defender.set_position(CartesianPosition(0, 0, 0))
        defender.set_geometry(Sphere(.25))
        world.add_object(defender)
        encounter.add_being(defender.id)
        encounter.mark_aware(defender.id, projectile.id)
        ready = MeleeDefense(encounter, defender.id, kind='deflect',
            deflect_polar_degrees=90, deflect_azimuth_degrees=90,
            id='throw-demo/deflect-ready')
        encounter.schedule_choice((ready,))
        encounter.step(1)
        self.assertEqual(ready.resolution.outcome, 'ready')
        encounter.step(3)
        flight = projectile.__dict__['_projectile_flight']
        self.assertEqual(flight.release_time, 4)
        contact_time = min(4.25, flight.impact_time-.01)
        predicted_interception = flight.position_at(contact_time)
        defender.set_position(CartesianPosition(predicted_interception.x,
            predicted_interception.y, predicted_interception.z-68*.0254/2))
        # Fault after a staged Deflect result is applied. Rollback must restore
        # the prior Object flight and deterministic RNG before retry.
        import atomic_publication
        from unittest.mock import patch
        from atomic_publication import PublicationFailure
        prior_flight = flight
        prior_rng = _rng.state
        publish = atomic_publication.publish_interval_candidate
        def fail_after_deflect_result(enc, candidate, **kwargs):
            has_deflect = any(
                any(row[0] == 'deflect' for row in update.next_flight.collision_receipts)
                for update in candidate.projectile_updates)
            if has_deflect:
                kwargs['_fail_after'] = 'targets'
            return publish(enc, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_deflect_result):
            with self.assertRaises(PublicationFailure) as failed:
                encounter.step(1)
        self.assertEqual(encounter.time, 4)
        self.assertEqual(_rng.state, prior_rng)
        self.assertIs(projectile.__dict__['_projectile_flight'], prior_flight)
        encounter.recover_transactional_progression(
            failed.exception.recovery_token)
        encounter.step(1)
        updated = projectile.__dict__['_projectile_flight']
        self.assertTrue(any(row[0] == 'deflect' and row[1] == 'deflected'
                            for row in updated.collision_receipts))
        self.assertEqual(projectile.id, 'throw-demo/projectile-arrow')
        self.assertTrue(updated.trajectory_segments)
        self.assertEqual(updated.status, 'in_flight')

        # Place a represented Being on the committed outgoing trajectory.
        # The next real Encounter boundary must discover the profiled contact
        # after Deflect while retaining the projectile Object identity.
        later = BeingInstance(definition, 'Later contact',
            id='throw-demo/later-contact')
        later.current.abilities.set_ability('DEX', 10)
        later.current.height = 69.0
        later.current.weight = 150.0
        from projectile_physics import COLLISION_PROFILE_TAG
        later.current.tags[COLLISION_PROFILE_TAG] = 'arrow_soft_tissue_030m'
        contact_time = 5.5
        projectile_contact = updated.position_at(contact_time)
        # Native standing Being envelopes start at the ground plane and extend
        # upward. Place the represented Being so its torso encloses the
        # predicted outgoing projectile point.
        later.set_position(CartesianPosition(projectile_contact.x-.125,
            projectile_contact.y, projectile_contact.z-.75))
        world.add_object(later)
        encounter.add_being(later.id)
        later_hp_before = later.get_hit_points()
        later_position_before = later.get_position()

        # Save the committed redirect and pending real contact, restore them in
        # a fresh interpreter, and compare next-boundary collision + RNG state.
        import json, os, subprocess, sys, tempfile
        from dataclasses import asdict
        from pathlib import Path
        from native_persistence import export_save
        wire = export_save(encounter)
        with tempfile.TemporaryDirectory(prefix='native-deflect-save-') as folder:
            save_path = Path(folder) / 'deflected.json'
            save_path.write_bytes(wire)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,_rng=load_save(Path(sys.argv[1]).read_bytes())
enc.step(1,velocities={sys.argv[3]:(.25,0.,0.)})
obj=world.get_object_by_id(sys.argv[2])
projectile=obj.__dict__['_projectile_flight']
print(json.dumps({'flight':asdict(obj.__dict__['_projectile_flight']),
 'position':obj.get_position().as_tuple(),
 'later_position':world.get_object_by_id(sys.argv[3]).get_position().as_tuple(),
 'target_hp':world.get_object_by_id(sys.argv[3]).get_hit_points(),
 'rng':_rng.state},sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                PYTHONNOUSERSITE='1', PYTHONPATH=str(
                    Path(__file__).resolve().parents[1] / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), projectile.id, later.id], cwd=Path(__file__).resolve().parents[1],
                env=env, check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        precontact_flight = projectile.__dict__['_projectile_flight']
        precontact_rng = _rng.state
        precontact_hp = later.get_hit_points()
        precontact_positions = (projectile.get_position(), later.get_position())

        def fail_after_profiled_being_contact(enc, candidate, **kwargs):
            has_tissue_contact = any(
                any(row[0] == 'arrow_soft_tissue_030m'
                    for row in update.next_flight.collision_receipts)
                for update in candidate.projectile_updates)
            if has_tissue_contact:
                kwargs['_fail_after'] = 'targets'
            return publish(enc, candidate, **kwargs)
        with patch('atomic_publication.publish_interval_candidate',
                   fail_after_profiled_being_contact):
            with self.assertRaises(PublicationFailure) as contact_failure:
                encounter.step(1, velocities={later.id: (.25, 0.0, 0.0)})
        self.assertEqual(encounter.time, 5)
        self.assertEqual(_rng.state, precontact_rng)
        self.assertIs(projectile.__dict__['_projectile_flight'], precontact_flight)
        self.assertEqual(later.get_hit_points(), precontact_hp)
        self.assertEqual((projectile.get_position(), later.get_position()),
                         precontact_positions)
        encounter.recover_transactional_progression(
            contact_failure.exception.recovery_token)
        encounter.step(1, velocities={later.id: (.25, 0.0, 0.0)})
        continued = projectile.__dict__['_projectile_flight']
        self.assertEqual(continued.status, 'landed')
        self.assertEqual(continued.collision_object_id, later.id)
        self.assertEqual(continued.collision_receipts[-1][0],
            'arrow_soft_tissue_030m')
        self.assertTrue(any(row[0] == 'deflect' and row[1] == 'deflected'
            for row in continued.collision_receipts))
        self.assertEqual(continued.impact_outcome, 'hit')
        self.assertLess(later.get_hit_points(), later_hp_before)
        self.assertNotAlmostEqual(later.get_position().x,
            later_position_before.x + .25, places=7,
            msg='physical projectile impulse must affect the moving Being')
        expected = json.loads(json.dumps({
            'flight': asdict(projectile.__dict__['_projectile_flight']),
            'position': projectile.get_position().as_tuple(),
            'later_position': later.get_position().as_tuple(),
            'target_hp': later.get_hit_points(),
            'rng': _rng.state}))
        self.assertEqual(json.loads(restored.stdout), expected)

        # Also restore a checkpoint taken after the later physical contact has
        # committed. This closes the post-contact state, rather than only
        # proving that a pre-contact redirect can continue into that state.
        contact_save = export_save(encounter)
        with tempfile.TemporaryDirectory(prefix='native-deflect-contact-save-') as folder:
            save_path = Path(folder) / 'contact.json'
            save_path.write_bytes(contact_save)
            child = r'''import json,sys
from dataclasses import asdict
from pathlib import Path
from native_persistence import load_save
world,enc,rng=load_save(Path(sys.argv[1]).read_bytes())
obj=world.get_object_by_id(sys.argv[2])
target=world.get_object_by_id(sys.argv[3])
print(json.dumps({'time':enc.time,'object_ids':sorted(world.object_registry.object_instances),
 'flight':asdict(obj.__dict__['_projectile_flight']),
 'position':obj.get_position().as_tuple(),
 'target_position':target.get_position().as_tuple(),
 'target_hp':target.get_hit_points(),'rng':rng.state},sort_keys=True))'''
            restored_contact = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), projectile.id, later.id],
                cwd=Path(__file__).resolve().parents[1], env=env,
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored_contact.returncode, 0, restored_contact.stderr)
        contact_expected = json.loads(json.dumps({
            'time': encounter.time,
            'object_ids': sorted(world.object_registry.object_instances),
            'flight': asdict(projectile.__dict__['_projectile_flight']),
            'position': projectile.get_position().as_tuple(),
            'target_position': later.get_position().as_tuple(),
            'target_hp': later.get_hit_points(),
            'rng': _rng.state}))
        self.assertEqual(json.loads(restored_contact.stdout), contact_expected)


if __name__ == '__main__':
    unittest.main()
