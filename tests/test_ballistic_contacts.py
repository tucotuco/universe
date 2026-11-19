"""Exact, pure ballistic Object-contact geometry evidence."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'examples')]

from native_throw_arena import build_native_scene
from native_persistence import export_save, load_save
from object import ObjectDefinition, ObjectInstance
from spatial.ballistic_contacts import (BallisticObjectPlacement,
                                        query_ballistic_contacts)
from spatial.geometry import AxisAlignedBox, OrientedPanel, Sphere
from spatial.state import CartesianPosition


class BallisticContactTests(unittest.TestCase):
    def test_real_native_throw_contacts_are_pure_and_deterministically_ordered(self):
        world, encounter, actor, projectile, rng, action = build_native_scene()
        before_rng = rng.state
        for duration in (4, 1, 1, 1):
            encounter.step(duration)
        flight = projectile.__dict__['_projectile_flight']
        t = (flight.release_time + flight.impact_time) / 2
        point = flight.position_at(t)
        near = ObjectInstance(ObjectDefinition('near', 1, 1, 1, 1, 0, 0, 1),
            'Explicit box', id='contact/box')
        near.set_position(point)
        near.set_geometry(AxisAlignedBox(.4, .4, .4))
        world.add_object(near)
        far = ObjectInstance(ObjectDefinition('far', 1, 1, 1, 1, 0, 0, 1),
            'Miss box', id='contact/miss')
        far.set_position(CartesianPosition(point.x, point.y + 100, point.z))
        far.set_geometry(AxisAlignedBox(1, 1, 1))
        world.add_object(far)
        placements = tuple(BallisticObjectPlacement(o.id, o.geometry, o.get_position())
                           for o in (far, near))
        before = (encounter.time, projectile.get_position(), flight,
                  len(encounter.__dict__['_atomic_interval_history']), rng.state)
        result = query_ballistic_contacts(flight, placements)
        self.assertTrue(result)
        self.assertEqual({c.object_id for c in result}, {'contact/box'})
        self.assertEqual(result, query_ballistic_contacts(flight, placements))
        self.assertTrue(all(c.entry_time <= c.exit_time for c in result))
        self.assertEqual(before, (encounter.time, projectile.get_position(), flight,
                                  len(encounter.__dict__['_atomic_interval_history']), rng.state))
        self.assertEqual(rng.state, before_rng)
        restored_world, restored_encounter, _restored_rng = load_save(export_save(encounter))
        restored_flight = restored_world.get_object_by_id(projectile.id).__dict__['_projectile_flight']
        restored_placements = tuple(BallisticObjectPlacement(
            oid, restored_world.get_object_by_id(oid).geometry,
            restored_world.get_object_by_id(oid).get_position())
            for oid in ('contact/miss', 'contact/box'))
        self.assertEqual(result, query_ballistic_contacts(restored_flight, restored_placements))

    def test_panel_exact_contact_and_simultaneous_ties_are_nonphysical_sorted(self):
        # Construct an explicit immutable flight record through the ordinary native release.
        _world, enc, _actor, projectile, _rng, _action = build_native_scene()
        enc.step(4); enc.step(1); enc.step(1); enc.step(1)
        flight = projectile.__dict__['_projectile_flight']
        t = (flight.release_time + flight.impact_time) / 2
        p = flight.position_at(t)
        panel = OrientedPanel(2, 20, 0)
        anchor = CartesianPosition(p.x, p.y, p.z-10)
        placements = (
            BallisticObjectPlacement('z-panel', panel, anchor),
            BallisticObjectPlacement('a-panel', panel, anchor),
        )
        contacts = query_ballistic_contacts(flight, placements)
        self.assertEqual([c.object_id for c in contacts], ['a-panel', 'z-panel'])
        self.assertAlmostEqual(contacts[0].entry_time, t)
        with self.assertRaises(NotImplementedError):
            query_ballistic_contacts(flight, (BallisticObjectPlacement(
                'sphere', Sphere(1), p),))


if __name__ == '__main__':
    unittest.main()
