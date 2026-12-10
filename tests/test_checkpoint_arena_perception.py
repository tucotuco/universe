import ast
from dataclasses import replace
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "src"))

from arena_browser_session import GeneratedArenaSession
from arena_hex_map import HexAddress
from checkpoint_adapters import NativeInventory
from checkpoint_arena_perception import (
    ArenaPerceptionCheckpointRejected, decode_arena_perception_ledger,
    encode_arena_perception_ledger, encode_detached_arena_perception_ledger,
)
from checkpoint_inventory import (CheckpointRejected, capture_checkpoint_candidate,
                                  validate_checkpoint_candidate)
from test_arena_ground_pickup import fixture as ground_fixture, move_player_to


def _bindings(candidate, observer):
    encounter = candidate.encounter
    return (tuple(sorted(encounter.entity_ids())),
            tuple(sorted(encounter.awareness[observer.id])))


def _decode(candidate, observer, data):
    entity_ids, visible_ids = _bindings(candidate, observer)
    return decode_arena_perception_ledger(data, observer_id=observer.id,
        entity_ids=entity_ids, visible_entity_ids=visible_ids,
        boundary=candidate.encounter.last_processed_boundary,
        time=candidate.encounter.time)


def _native_encoding(candidate, observer):
    return encode_arena_perception_ledger(observer._arena_perception_ledger,
        observer=observer, encounter=candidate.encounter,
        registry=candidate.universe.object_registry.object_instances)


class ArenaPerceptionCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.global_rng = random.getstate()

    def tearDown(self):
        self.assertEqual(random.getstate(), self.global_rng)

    def test_initial_ledgers_round_trip_across_fresh_process_and_native_adapter(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261120)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        encounter = candidate.encounter
        before = (encounter.time, encounter.last_processed_boundary,
                  session._rng_cursor.state,
                  tuple((participant.native.being._arena_perception_ledger.observer_id,
                         dict(participant.native.being._arena_perception_ledger._current),
                         list(participant.native.being._arena_perception_ledger._history))
                        for participant in candidate.participants))

        for participant in candidate.participants:
            observer = participant.native.being
            data = _native_encoding(candidate, observer)
            self.assertEqual(data[0], "universe.arena-perception-ledger/2")
            self.assertEqual(len(data[3]), 1)
            decoded = _decode(candidate, observer, data)
            self.assertIsNot(decoded, observer._arena_perception_ledger)
            self.assertEqual(encode_arena_perception_ledger(decoded,
                observer=observer, encounter=encounter,
                registry=candidate.universe.object_registry.object_instances), data)
            self.assertEqual(encode_detached_arena_perception_ledger(decoded,
                observer_id=observer.id, entity_ids=_bindings(candidate, observer)[0],
                visible_entity_ids=_bindings(candidate, observer)[1],
                boundary=encounter.last_processed_boundary, time=encounter.time), data)

            inventory = NativeInventory(candidate.universe, encounter, ())
            inventory.known[id(observer)] = ("object", observer.id)
            inventory._objects_by_identity = {id(observer): observer}
            projected = inventory.field("being.BeingInstance", "_arena_perception_ledger",
                observer._arena_perception_ledger, ("object", observer.id), (), 0)
            self.assertEqual(projected, ("arena-perception-ledger", data))
            self.assertTrue(_pointer_free(projected))
            with self.assertRaisesRegex(CheckpointRejected,
                                        "Arena-enabled Being has no observer-owned perception ledger"):
                inventory.field("being.BeingInstance", "_arena_perception_ledger",
                    None, ("object", observer.id), (), 0)

        observer = candidate.participants[0].native.being
        data = _native_encoding(candidate, observer)
        entity_ids, visible_ids = _bindings(candidate, observer)
        script = """import ast,sys
from checkpoint_arena_perception import decode_arena_perception_ledger, encode_detached_arena_perception_ledger
data,observer,entities,visible,boundary,time=map(ast.literal_eval,sys.argv[1:])
ledger=decode_arena_perception_ledger(data,observer_id=observer,entity_ids=entities,visible_entity_ids=visible,boundary=boundary,time=time)
roundtrip=encode_detached_arena_perception_ledger(ledger,observer_id=observer,entity_ids=entities,visible_entity_ids=visible,boundary=boundary,time=time)
print(repr(roundtrip))
"""
        result = subprocess.run([sys.executable, "-c", script, repr(data),
            repr(observer.id), repr(entity_ids), repr(visible_ids),
            repr(encounter.last_processed_boundary), repr(encounter.time)],
            cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                           "PYTHONPATH": str(ROOT / "src") + os.pathsep
                           + os.environ.get("PYTHONPATH", "")},
            capture_output=True, text=True, check=True)
        self.assertEqual(ast.literal_eval(result.stdout.strip()), data)
        after = (encounter.time, encounter.last_processed_boundary,
                 session._rng_cursor.state,
                 tuple((participant.native.being._arena_perception_ledger.observer_id,
                        dict(participant.native.being._arena_perception_ledger._current),
                        list(participant.native.being._arena_perception_ledger._history))
                       for participant in candidate.participants))
        self.assertEqual(after, before)

    def test_motion_evidence_has_strict_versioned_checkpoint_encoding(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261115)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        player = candidate.participants[0].native.being
        observer = candidate.participants[1].native.being
        origin = candidate.arena_map.layout.cell_at_position(player.get_position())
        destination = next(cell for cell in candidate.arena_map.layout.addresses()
                           if cell != origin)
        session.choose_destination({"column": destination.column, "row": destination.row,
                                    "rate": "sprint", "facing_policy": "turn"})
        session.advance_one_second()
        data = _native_encoding(candidate, observer)
        row = next(value for key, value in data[3] if key == player.id)
        self.assertEqual(row[0], "universe.arena-perception-evidence/5")
        decoded = _decode(candidate, observer, data)
        self.assertEqual(decoded.current[0].motion_interval,
                         observer._arena_perception_ledger.current[0].motion_interval)
        self.assertEqual(encode_arena_perception_ledger(decoded, observer=observer,
            encounter=candidate.encounter,
            registry=candidate.universe.object_registry.object_instances), data)

    def test_last_known_evidence_has_strict_visibility_transition_encoding(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261116)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        observer = candidate.participants[0].native.being
        target = candidate.participants[1].native.being
        ledger = observer._arena_perception_ledger
        prior = ledger._current[target.id]
        stale = replace(prior, currently_observable=False, visibility_boundary=1)
        ledger._current[target.id] = stale
        ledger._history.append(stale)
        entity_ids, visible_ids = _bindings(candidate, observer)
        data = encode_detached_arena_perception_ledger(ledger,
            observer_id=observer.id, entity_ids=entity_ids,
            visible_entity_ids=visible_ids, boundary=1, time=1.0)
        row = next(value for key, value in data[3] if key == target.id)
        self.assertEqual(row[0], "universe.arena-perception-evidence/5")
        decoded = decode_arena_perception_ledger(data, observer_id=observer.id,
            entity_ids=entity_ids, visible_entity_ids=visible_ids,
            boundary=1, time=1.0)
        self.assertNotIn(target.id, {item.entity_id for item in decoded.current})
        observed = next(item for item in decoded.known if item.entity_id == target.id)
        self.assertFalse(observed.currently_observable)
        self.assertEqual(observed.position, prior.position)
        self.assertEqual(observed.time, prior.time)
        self.assertEqual(encode_detached_arena_perception_ledger(decoded,
            observer_id=observer.id, entity_ids=entity_ids,
            visible_entity_ids=visible_ids, boundary=1, time=1.0), data)

    def test_current_position_and_ground_to_carried_history_are_preserved(self):
        session, _, candidate, player, placement, item = ground_fixture(seed=20261107)
        address = HexAddress(placement.column, placement.row)
        move_player_to(session, candidate, player, address)
        opponent = candidate.participants[1].native.being
        opponent_data = _native_encoding(candidate, opponent)
        player_history = [row for row in opponent_data[4]
                          if row[2] == player.id]
        self.assertGreaterEqual(len(player_history), 2)
        self.assertEqual(player_history[-1][6],
                         ("universe.cartesian-position-binary64/1",
                          *(value.hex() for value in player.get_position().as_tuple())))

        visible = next(row for row in session.public_view()["entities"]
                       if row["handle"] == session._view_handles[item.id])
        session.choose_pickup({"handle": visible["handle"]})
        session.advance_one_second()
        for participant in candidate.participants:
            observer = participant.native.being
            data = _native_encoding(candidate, observer)
            item_evidence = [row for row in data[4]
                             if row[2] == item.id]
            states = [row[7] for row in item_evidence]
            self.assertEqual((states[0], states[-1]), ("ground", "carried"))
            self.assertTrue(all(state in ("ground", "carried") for state in states))
            self.assertEqual(item_evidence[-1][12], "held in left hand")
            decoded = _decode(candidate, observer, data)
            self.assertEqual(encode_arena_perception_ledger(decoded,
                observer=observer, encounter=candidate.encounter,
                registry=candidate.universe.object_registry.object_instances), data)
            self.assertEqual(encode_detached_arena_perception_ledger(decoded,
                observer_id=observer.id, entity_ids=_bindings(candidate, observer)[0],
                visible_entity_ids=_bindings(candidate, observer)[1],
                boundary=candidate.encounter.last_processed_boundary,
                time=candidate.encounter.time), data)

    def test_tampered_or_misbound_ledgers_refuse(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261120)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        observer = candidate.participants[0].native.being
        data = _native_encoding(candidate, observer)
        entity_ids, visible_ids = _bindings(candidate, observer)
        args = dict(observer_id=observer.id, entity_ids=entity_ids,
                    visible_entity_ids=visible_ids, boundary=0, time=0.0)

        current_id = data[3][0][0]
        ledger = observer._arena_perception_ledger
        original = ledger._current[current_id]
        ledger._current[current_id] = replace(original, name=original.name + " stale")
        try:
            with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected,
                                "current Arena evidence disagrees with committed Entity facts"):
                _native_encoding(candidate, observer)
        finally:
            ledger._current[current_id] = original

        with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected,
                                    "belongs to another observer"):
            decode_arena_perception_ledger(data, observer_id="foreign", **{
                key: value for key, value in args.items() if key != "observer_id"})

        duplicate_current = (data[3][0], data[3][0])
        with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected, "canonical Entity order|duplicate"):
            decode_arena_perception_ledger((data[0], data[1], data[2], duplicate_current,
                                            data[4]), **args)

        dangling_row = ("missing-entity",
                        (data[3][0][1][0], data[3][0][1][1], "missing-entity",
                         *data[3][0][1][3:]))
        with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected, "absent or self Entity"):
            decode_arena_perception_ledger((data[0], data[1], data[2],
                (dangling_row,), data[4]), **args)

        history = list(data[4])
        row = history[0]
        history[0] = (*row[:8], 1, *row[9:])
        with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected,
                                    "beyond the committed boundary"):
            decode_arena_perception_ledger((data[0], data[1], data[2], data[3],
                                            tuple(history)), **args)

        history[0] = (*row[:9], ("binary64", "nan"), row[10])
        with self.assertRaises(ArenaPerceptionCheckpointRejected):
            decode_arena_perception_ledger((data[0], data[1], data[2], data[3],
                                            tuple(history)), **args)

        ledger.unexpected = True
        try:
            with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected,
                                        "unknown or missing fields"):
                _native_encoding(candidate, observer)
        finally:
            del ledger.unexpected
        evidence = ledger.history[0]
        object.__setattr__(evidence, "unexpected", True)
        try:
            with self.assertRaisesRegex(ArenaPerceptionCheckpointRejected,
                                        "unknown or missing fields"):
                _native_encoding(candidate, observer)
        finally:
            object.__delattr__(evidence, "unexpected")

    def test_generated_active_movement_uses_full_native_save_and_deterministic_resume(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261120)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        encounter = candidate.encounter
        player = candidate.participants[0].native.being
        action_activation = encounter.arena_activation
        self.assertIsNotNone(action_activation)
        self.assertIsNone(encounter.arena_movement_activation)
        origin = candidate.arena_map.layout.cell_at_position(player.get_position())
        destination = max(
            (address for address in candidate.arena_map.layout.addresses()
             if address != origin),
            key=lambda address: math.dist(
                candidate.arena_map.layout.center_position(
                    address, z=player.get_position().z).as_tuple(),
                player.get_position().as_tuple()))
        session.choose_destination({"column": destination.column, "row": destination.row,
                                    "rate": "sprint", "facing_policy": "turn"})
        session.advance_one_second()
        self.assertIs(encounter.arena_activation, action_activation)
        self.assertIsNone(encounter.arena_movement_activation)
        saved = session.save_native_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 20261121)
        restored.load_encounter_bytes(saved)
        restored_candidate = restored.active_candidate
        restored_player = restored_candidate.participants[0].native.being
        self.assertEqual(restored_candidate.encounter.time, 1)
        self.assertEqual(restored_player.get_position().as_tuple(),
                         player.get_position().as_tuple())
        self.assertEqual(restored._movement_plan, session._movement_plan)
        resumed_before = (session._rng_cursor.state,
            tuple(p.native.being.get_position().as_tuple() for p in candidate.participants))
        restored_before = (restored._rng_cursor.state,
            tuple(p.native.being.get_position().as_tuple()
                  for p in restored_candidate.participants))
        self.assertEqual(resumed_before, restored_before)
        session.advance_one_second()
        restored.advance_one_second()
        self.assertEqual(session._rng_cursor.state, restored._rng_cursor.state)
        self.assertEqual(tuple(p.native.being.get_position().as_tuple()
                               for p in candidate.participants),
                         tuple(p.native.being.get_position().as_tuple()
                               for p in restored_candidate.participants))

    def test_bounded_run_spot_checkpoint_refuses_active_arena_without_mutation(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261120)
        session.generate({"starting_experience": "10000",
                          "width_cells": "5", "height_cells": "5"})
        candidate = session.active_candidate
        encounter = candidate.encounter
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        template = next(definition for definition in candidate.universe.library.being_dictionary.objects.values()
                        if definition.obj_type == player.original.obj_type)
        self.assertEqual(opponent.original.obj_type, player.original.obj_type)
        self.assertIsNot(player.original, template)
        self.assertIsNot(opponent.original, template)
        self.assertIsNot(player.original, opponent.original)
        self.assertEqual(player.current.hit_points, player.original.hit_points)
        self.assertEqual(opponent.current.hit_points, opponent.original.hit_points)
        self.assertEqual(player.current.experience, player.original.experience)
        self.assertEqual(opponent.current.experience, opponent.original.experience)
        self.assertEqual(player.current.length, player.original.length)
        self.assertEqual(opponent.current.length, opponent.original.length)
        self.assertEqual(player.current.weight, player.original.weight)
        self.assertEqual(opponent.current.weight, opponent.original.weight)
        self.assertEqual(player.current.body_parts, {"left hand": None, "right hand": None})
        self.assertEqual(opponent.current.body_parts, {"left hand": None, "right hand": None})
        template_snapshot = dict(template.__dict__)
        start = player.get_position()
        origin = candidate.arena_map.layout.cell_at_position(start)
        destination = next(a for a in candidate.arena_map.layout.addresses() if a != origin)
        session.choose_destination({"column": destination.column,
                                    "row": destination.row,
                                    "rate": "sprint", "facing_policy": "turn"})
        session.advance_one_second()
        before = (encounter.time, encounter.last_processed_boundary,
            encounter.arena_activation, encounter.arena_movement_activation,
            tuple(p.native.being.get_position().as_tuple()
                  for p in candidate.participants), session._rng_cursor.state)
        with self.assertRaisesRegex(CheckpointRejected,
                "activated Arena Encounter cannot be resumed by the bounded Run/Spot checkpoint"):
            capture_checkpoint_candidate(candidate.universe, encounter,
                quiescent=True, rng_scope="exclusive_encounter", native_adapters=True)
        after = (encounter.time, encounter.last_processed_boundary,
            encounter.arena_activation, encounter.arena_movement_activation,
            tuple(p.native.being.get_position().as_tuple()
                  for p in candidate.participants), session._rng_cursor.state)
        self.assertEqual(after, before)


def _pointer_free(value):
    if value is None or type(value) in (str, int, float, bool):
        return True
    return type(value) is tuple and all(_pointer_free(item) for item in value)


if __name__ == "__main__":
    unittest.main()
