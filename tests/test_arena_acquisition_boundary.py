"""Bare generic Object Actions lack the typed declaration required by their resolvers."""

import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from action import Action
from arena_browser_session import GeneratedArenaSession
from arena_hex_map import HexAddress
from action_evaluation import UnsupportedEvaluation
from transactional_progression import TransactionalProgressionError


def one_dagger_fixture():
    return [{"source_item_id": "arena-test-acquisition:v1:dagger-1",
             "category": "weapon", "native_type_key": "Dagger", "quantity": 1,
             "ordinary": True, "magical": False, "mechanics": None,
             "origin": "universe-authored-acquisition-test.v1"}]


class TestArenaAcquisitionBoundary(unittest.TestCase):
    def test_bare_generic_grab_and_ready_declarations_refuse_without_side_effects(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261107,
                                        ground_item_descriptions=one_dagger_fixture())
        initial = session.generate({"starting_experience": "10000",
                                   "width_cells": "10", "height_cells": "5"})
        candidate = session.active_candidate
        player = candidate.participants[0].native.being
        ground = candidate.ground_objects[0]
        ground_object = candidate.universe.get_object_by_id(ground.native_object_id)
        self.assertEqual(ground.native_type_key, "Dagger")
        self.assertIsNotNone(ground_object)
        self.assertIsNone(ground_object.parent_container_id)
        self.assertEqual(player.possessions, [])
        self.assertEqual(player.weapons, [])
        self.assertIsNone(player.current.armor_id)

        # Revision 65 makes this ordinary ground Object perceptible; the private
        # test-known native/source IDs are not part of the player projection.
        visible = json.dumps(initial, sort_keys=True)
        self.assertTrue(any(row["category"] == "object" and row["icon_family"] == "weapon"
                            for row in initial["entities"]))
        self.assertNotIn(ground.native_object_id, visible)
        self.assertNotIn(ground.source_item_id, visible)

        start = player.get_position()
        layout = candidate.arena_map.layout
        origin = layout.cell_at_position(start)
        blocked = {layout.cell_at_position(part.native.being.get_position())
                   for part in candidate.participants[1:]}
        blocked.update(HexAddress(row.column, row.row) for row in candidate.ground_objects)
        from movement_intent import MovementIntentRefusal, _movement_hexes
        lawful = []
        for address in layout.addresses():
            if address == origin or address in blocked:
                continue
            destination = layout.center_position(address, z=start.z)
            try:
                route = _movement_hexes(start, destination, layout) - {origin}
            except MovementIntentRefusal:
                continue
            if not route & blocked:
                lawful.append((math.dist(start.as_tuple(), destination.as_tuple()), address))
        destination_address = max(lawful, default=(None, None))[1]
        self.assertIsNotNone(destination_address, "fixture needs a lawful unoccupied route")
        session.choose_destination({"column": destination_address.column,
                                    "row": destination_address.row,
                                    "rate": "walk", "facing_policy": "turn"})
        accepted = session.choose_destination({"column": destination_address.column,
                                               "row": destination_address.row,
                                               "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(accepted["movement_plan"]["rate"], "sprint")
        self.assertEqual(candidate.encounter.progression_mode, "transactional")

        event_history_before = dict(candidate.universe.event_history)
        pending_before = tuple(candidate.encounter.pending_action_list)
        choice_before = candidate.encounter.choice_state
        cursor_before = session._rng_cursor.state
        time_before = candidate.encounter.time
        position_before = player.get_position()
        object_position_before = ground_object.get_position()
        object_weight_before = ground_object.current.weight
        projection_before = session.public_view()

        # The canonical Actions have adopted, typed resolver contracts. A bare
        # generic Action carrying only a catalog label is incomplete and must
        # fail closed before Choice publication; production declarations supply
        # the exact Object, owner/hand and timing facts.
        for label in ("grab object", "ready weapon", "ready object"):
            attempt = Action(candidate.universe, time_before, None, label,
                             player.id, ground.native_object_id, None)
            with self.assertRaises((UnsupportedEvaluation, TransactionalProgressionError)):
                candidate.encounter.schedule_action(attempt)
            self.assertEqual(candidate.universe.event_history, event_history_before)
            self.assertEqual(tuple(candidate.encounter.pending_action_list), pending_before)
            self.assertEqual(candidate.encounter.choice_state, choice_before)
            self.assertEqual(session._rng_cursor.state, cursor_before)
            self.assertEqual(candidate.encounter.time, time_before)
            self.assertEqual(player.get_position(), position_before)
            self.assertEqual(ground_object.get_position(), object_position_before)
            self.assertEqual(ground_object.current.weight, object_weight_before)
            self.assertEqual(player.possessions, [])
            self.assertEqual(player.weapons, [])
            self.assertIsNone(player.current.armor_id)
            self.assertEqual(session.public_view(), projection_before)

        # Rejection has not consumed movement, exposed the test-known item, or
        # changed the committed ground Object identity/state.
        steps = 0
        while session.public_view()["movement_plan"] is not None:
            view = session.advance_one_second()
            steps += 1
            self.assertNotIn(ground.native_object_id, json.dumps(view))
            self.assertNotIn(ground.source_item_id, json.dumps(view))
            self.assertLessEqual(steps, 100)
        self.assertEqual(player.get_position(),
                         candidate.arena_map.layout.center_position(destination_address,
                                                                    z=start.z))
        self.assertEqual(ground_object.get_position(), object_position_before)
        self.assertEqual(ground_object.id, ground.native_object_id)
        self.assertEqual(player.possessions, [])
        self.assertEqual(player.weapons, [])
        self.assertIsNone(player.current.armor_id)
        self.assertNotIn(ground.native_object_id, json.dumps(session.public_view()))


if __name__ == "__main__":
    unittest.main()
