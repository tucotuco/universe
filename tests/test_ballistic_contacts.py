"""Native-history-certified, pure ballistic Object-contact evidence."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'examples')]

from activities import ThrowAction
from native_persistence import export_save
from native_throw_arena import build_native_scene, build_projection
from object import ObjectDefinition, ObjectInstance
from spatial.ballistic_contacts import (
    BallisticObjectPlacement,
    BallisticSegmentPlacement,
    _CapsuleGeometry,
    _polynomial_roots_in,
    certify_native_stationary_placements,
    query_ballistic_contacts,
    query_ballistic_segment_contacts,
)
from spatial.geometry import AxisAlignedBox, OrientedPanel, Sphere
from spatial.state import CartesianPosition
from throwing import ProjectileFlight


def _contact_scene(*, include_panel=False, coverage_cases=False,
                   include_sphere=False, move_box=False):
    world, encounter, actor, projectile, rng, original = build_native_scene(seed=211)
    encounter._choice_book.undo(encounter._choice_book.for_action(original.id).id)
    encounter.step(10)
    _speed, projection = build_projection()
    contact_point = projection.position_at(.3)

    box = ObjectInstance(ObjectDefinition('explicit box', 1, 1, 1, 1, 0, 0, 1),
        'Explicit stationary contact box', id='contact/box')
    box.set_position(contact_point)
    box.set_geometry(AxisAlignedBox(.2, .2, .2))
    world.add_object(box)
    encounter.add_object(box.id)
    miss = ObjectInstance(ObjectDefinition('miss box', 1, 1, 1, 1, 0, 0, 1),
        'Explicit stationary miss box', id='contact/miss')
    miss.set_position(CartesianPosition(contact_point.x, contact_point.y + 100,
                                        contact_point.z))
    miss.set_geometry(AxisAlignedBox(1, 1, 1))
    world.add_object(miss)
    encounter.add_object(miss.id)
    objects = [miss, box]
    if include_panel:
        for panel_id in ('contact/panel-a', 'contact/panel-z'):
            panel = ObjectInstance(ObjectDefinition('explicit panel', 1, 1, 1, 1, 0, 0, 1),
                'Explicit vertical panel', id=panel_id)
            panel.set_position(CartesianPosition(contact_point.x, contact_point.y, 0))
            panel.set_geometry(OrientedPanel(2, 10, 0))
            world.add_object(panel)
            encounter.add_object(panel.id)
            objects.append(panel)
    if coverage_cases:
        cases = (
            ('contact/begin-inside', projection.release_position),
            ('contact/later', projection.position_at(.7)),
            ('contact/tie', contact_point),
            ('contact/grazing', CartesianPosition(
                projection.position_at(.5).x, .1, projection.position_at(.5).z)),
        )
        for object_id, point in cases:
            shape = ObjectInstance(ObjectDefinition(object_id, 1, 1, 1, 1, 0, 0, 1),
                object_id, id=object_id)
            shape.set_position(point)
            shape.set_geometry(AxisAlignedBox(.2, .2, .2))
            world.add_object(shape)
            encounter.add_object(shape.id)
            objects.append(shape)
    if include_sphere:
        sphere = ObjectInstance(ObjectDefinition('sphere', 1, 1, 1, 1, 0, 0, 1),
            'Explicit stationary sphere', id='contact/sphere')
        sphere.set_position(contact_point)
        sphere.set_geometry(Sphere(1))
        world.add_object(sphere)
        encounter.add_object(sphere.id)
        objects.append(sphere)

    action = ThrowAction(world, actor.id, projectile.id, encounter.time,
        heavy_load_reference_lb=100.0, elevation_degrees=45,
        azimuth_degrees=0, landing_elevation_m=0,
        id='throw-demo/nonzero-release-contact')
    encounter.schedule_choice((action,))
    encounter.step(4)
    flight = projectile.__dict__['_projectile_flight']
    assert flight.release_time == 14
    if move_box:
        encounter.step(1, velocities={box.id: (1.0, 0.0, 0.0)})
        encounter.step(2)
        placements = None
    else:
        encounter.step(3)  # commit the complete flight interval through boundary 17
        placements = certify_native_stationary_placements(
            encounter, flight, tuple(objects))
    return world, encounter, actor, projectile, rng, action, flight, tuple(objects), placements


def _wire_contacts(contacts):
    return [{
        'projectile_id': row.projectile_id,
        'source_action_id': row.source_action_id,
        'object_id': row.object_id,
        'entry_time': row.entry_time,
        'exit_time': row.exit_time,
        'entry_position': row.entry_position.as_tuple(),
        'exit_position': row.exit_position.as_tuple(),
    } for row in contacts]


class BallisticContactTests(unittest.TestCase):
    def test_segment_query_intersects_posture_sensitive_being_capsule(self):
        flight = ProjectileFlight('segment/source', 0.0, 2.0,
            CartesianPosition(0, 0, 1), CartesianPosition(20, 0, 1),
            (10.0, 0.0, 4.0), 0.0,
            ('enc', 1, 'segment/source', 'effect', 0),
            target_id='target', is_missile=True)
        capsule = _CapsuleGeometry(CartesianPosition(0, 0, .4),
                                   CartesianPosition(0, 0, 1.6), .3)
        target = BallisticSegmentPlacement('being', capsule,
            CartesianPosition(5, 0, 0))
        contacts = query_ballistic_segment_contacts(flight, (target,),
            projectile_id='segment/arrow', start_time=.1, end_time=.9)
        self.assertEqual(tuple(row.object_id for row in contacts), ('being',))
        self.assertLess(contacts[0].entry_time, .5)
        self.assertGreater(contacts[0].exit_time, .5)
        self.assertAlmostEqual(contacts[0].entry_position.x,
                               10*contacts[0].entry_time)

    def test_segment_query_orders_contacts_with_linear_object_motion(self):
        flight = ProjectileFlight('segment/source', 0.0, 2.0,
            CartesianPosition(0, 0, 1), CartesianPosition(20, 0, 1),
            (10.0, 0.0, 4.0), 0.0, ('enc', 1, 'segment/source', 'effect', 0),
            target_id='target', is_missile=True)
        stationary = BallisticSegmentPlacement('far', Sphere(.2),
            CartesianPosition(8, 0, 1), (0.0, 0.0, 0.0))
        moving = BallisticSegmentPlacement('crossing', Sphere(.2),
            CartesianPosition(7, 0, 1.75), (-4.0, 0.0, 0.0))
        contacts = query_ballistic_segment_contacts(flight,
            (stationary, moving), projectile_id='segment/arrow',
            start_time=.1, end_time=.8)
        self.assertEqual(tuple(row.object_id for row in contacts),
                         ('crossing', 'far'))
        self.assertLess(contacts[0].entry_time, contacts[1].entry_time)
        self.assertAlmostEqual(contacts[0].entry_position.x,
                               10*contacts[0].entry_time)
        self.assertAlmostEqual(contacts[0].entry_position.z,
                               1+4*contacts[0].entry_time-5*contacts[0].entry_time**2)

    def test_segment_query_finds_moving_box_and_panel(self):
        flight = ProjectileFlight('segment/source', 0.0, 2.0,
            CartesianPosition(0, 0, 1), CartesianPosition(20, 0, 1),
            (10.0, 0.0, 4.0), 0.0, ('enc', 1, 'segment/source', 'effect', 0),
            target_id='target', is_missile=True)
        box = BallisticSegmentPlacement('box', AxisAlignedBox(.2, .4, .4),
            CartesianPosition(6, 0, 1.75), (-2.0, 0.0, 0.0))
        panel = BallisticSegmentPlacement('panel', OrientedPanel(1, 3, 0),
            CartesianPosition(5, 0, 0), (1.0, 0.0, 0.0))
        contacts = query_ballistic_segment_contacts(flight, (box, panel),
            projectile_id='segment/arrow', start_time=.1, end_time=.9)
        self.assertEqual({row.object_id for row in contacts}, {'box', 'panel'})
        self.assertTrue(all(.1 <= row.entry_time <= .9 for row in contacts))

    def test_nonzero_time_native_throw_query_is_pure_and_fresh_process_save_load_equivalent(self):
        world, enc, _actor, projectile, rng, action, flight, objects, placements = _contact_scene()
        self.assertEqual(flight.release_time, 14)
        self.assertEqual(flight.source_action_id, action.id)
        self.assertIsNone(flight.impact_outcome)
        self.assertEqual(action.resolution.outcome, 'released')
        before = (enc.time, projectile.get_position(), flight, rng.state,
                  len(enc.__dict__['_atomic_interval_history']),
                  tuple(obj.current for obj in objects))
        contacts = query_ballistic_contacts(flight, placements,
                                            projectile_id=projectile.id)
        self.assertEqual(len(contacts), 1)
        contact = contacts[0]
        self.assertEqual((contact.projectile_id, contact.source_action_id,
                          contact.object_id),
                         (projectile.id, action.id, 'contact/box'))
        self.assertLess(contact.entry_time, 14.3)
        self.assertGreater(contact.exit_time, 14.3)
        for timestamp, point in ((contact.entry_time, contact.entry_position),
                                 (contact.exit_time, contact.exit_position)):
            self.assertEqual(point, flight.position_at(timestamp))
            relative = point.relative_to(objects[1].get_position())
            self.assertTrue(all(abs(value) <= .1 + 1e-9 for value in relative))
        self.assertEqual(contacts, query_ballistic_contacts(
            flight, placements, projectile_id=projectile.id))
        self.assertEqual(before, (enc.time, projectile.get_position(), flight, rng.state,
            len(enc.__dict__['_atomic_interval_history']),
            tuple(obj.current for obj in objects)))

        with tempfile.TemporaryDirectory(prefix='contact-validation-') as directory:
            save_path = Path(directory) / 'native-save.json'
            save_path.write_bytes(export_save(enc))
            child = r'''import json,sys
from pathlib import Path
from native_persistence import load_save
from spatial.ballistic_contacts import certify_native_stationary_placements,query_ballistic_contacts
world,enc,_rng=load_save(Path(sys.argv[1]).read_bytes())
pid,bid,mid=sys.argv[2:5]
p=world.get_object_by_id(pid); b=world.get_object_by_id(bid); m=world.get_object_by_id(mid)
placements=certify_native_stationary_placements(enc,p.__dict__['_projectile_flight'],(m,b))
contacts=query_ballistic_contacts(p.__dict__['_projectile_flight'],placements,projectile_id=pid)
print(json.dumps([{'projectile_id':c.projectile_id,'source_action_id':c.source_action_id,
 'object_id':c.object_id,'entry_time':c.entry_time,'exit_time':c.exit_time,
 'entry_position':c.entry_position.as_tuple(),'exit_position':c.exit_position.as_tuple()}
 for c in contacts],sort_keys=True))'''
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                       PYTHONPATH=str(ROOT / 'src'))
            restored = subprocess.run([sys.executable, '-B', '-c', child,
                str(save_path), projectile.id, objects[1].id, objects[0].id],
                cwd=ROOT, env=env, check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        expected_wire = json.loads(json.dumps(_wire_contacts(contacts), sort_keys=True))
        self.assertEqual(json.loads(restored.stdout), expected_wire)
        # The query records evidence only; it never settles an Object attack/collision.
        self.assertIsNone(flight.impact_outcome)
        self.assertEqual(tuple(obj.current for obj in objects), before[-1])

    def test_history_adapter_refuses_uncertified_and_incomplete_intervals(self):
        world, enc, _actor, projectile, _rng, _action, flight, objects, placements = _contact_scene()
        with self.assertRaises(ValueError):
            BallisticObjectPlacement('forged', Sphere(1), CartesianPosition(0, 0, 0),
                                     (14, 15, 16, 17), 1, object())
        with self.assertRaises(ValueError):
            certify_native_stationary_placements(enc,
                replace(flight, impact_time=18.0), (objects[0],))
        # A same-ID decoy instance cannot stand in for the Encounter-owned Object.
        decoy = ObjectInstance(ObjectDefinition('decoy', 1, 1, 1, 1, 0, 0, 1),
            'Decoy', id=objects[0].id)
        decoy.set_position(objects[0].get_position())
        decoy.set_geometry(objects[0].geometry)
        with self.assertRaises(ValueError):
            certify_native_stationary_placements(enc, flight, (decoy,))
        _world, _enc2, _actor2, projectile2, _rng2, _action2, flight2, _objs2, place2 = \
            _contact_scene(include_sphere=True)
        sphere_contacts = query_ballistic_contacts(
            flight2, place2, projectile_id=projectile2.id)
        sphere = next(row for row in sphere_contacts if row.object_id == 'contact/sphere')
        self.assertLess(sphere.entry_time, 14.3)
        self.assertGreater(sphere.exit_time, 14.3)
        sphere_center = next(obj.get_position() for obj in _objs2
                             if obj.id == 'contact/sphere')
        for point in (sphere.entry_position, sphere.exit_position):
            self.assertAlmostEqual(math.dist(
                point.as_tuple(), sphere_center.as_tuple()), 1.0, places=7)

    def test_quartic_root_isolation_preserves_a_tangent_root(self):
        self.assertEqual(_polynomial_roots_in((1.0, -2.0, 1.0), 0.0, 2.0),
                         (1.0,))

    def test_native_position_history_refuses_moving_object(self):
        _world, enc, _actor, _projectile, _rng, _action, flight, objects, _ = \
            _contact_scene(move_box=True)
        with self.assertRaisesRegex(ValueError, 'not stationary'):
            certify_native_stationary_placements(enc, flight, (objects[1],))

    def test_contact_intervals_cover_inside_grazing_misses_later_paths_and_ties(self):
        _world, _enc, _actor, projectile, _rng, _action, flight, _objects, placements = \
            _contact_scene(coverage_cases=True)
        contacts = query_ballistic_contacts(flight, placements, projectile_id=projectile.id)
        grouped = {}
        for row in contacts:
            grouped.setdefault(row.object_id, []).append(row)
        self.assertNotIn('contact/miss', grouped)
        self.assertTrue(grouped['contact/begin-inside'][0].entry_time <= flight.release_time)
        self.assertIn('contact/grazing', grouped)
        self.assertIn('contact/later', grouped)
        self.assertIn('contact/box', grouped)
        self.assertIn('contact/tie', grouped)
        self.assertLess(grouped['contact/box'][0].entry_time,
                        grouped['contact/later'][0].entry_time)

    def test_panel_contact_matches_existing_exact_panel_trajectory(self):
        _world, _enc, _actor, projectile, _rng, _action, flight, objects, placements = \
            _contact_scene(include_panel=True)
        contacts = query_ballistic_contacts(flight, placements, projectile_id=projectile.id)
        panel = next(obj for obj in objects if obj.id == 'contact/panel-a')
        panel_rows = [row for row in contacts if row.object_id in
                      ('contact/panel-a', 'contact/panel-z')]
        panel_contact = next(row for row in panel_rows if row.object_id == panel.id)
        expected = panel.geometry.ballistic_intersection_time(
            flight.release_position, flight.velocity_m_s,
            flight.impact_time-flight.release_time, panel.get_position(), 10.0)
        self.assertTrue(contacts)
        self.assertAlmostEqual(panel_contact.entry_time, flight.release_time + expected)
        self.assertEqual(panel_contact.entry_position,
                         flight.position_at(panel_contact.entry_time))
        self.assertEqual([row.object_id for row in panel_rows],
                         ['contact/panel-a', 'contact/panel-z'])
        self.assertEqual(panel_rows[0].entry_time, panel_rows[1].entry_time)


if __name__ == '__main__':
    unittest.main()
