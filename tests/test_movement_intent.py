"""Native movement-rate and one-boundary intent foundation tests."""

import random
import math
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "src"))

from arena_browser_session import GeneratedArenaSession
from arena_hex_map import ArenaHexLayout, HexAddress
from action_evaluation import capture_snapshot
from movement_intent import (MovementIntent, MovementIntentRefusal,
                             MovementRateConditions, evaluate_movement_rate)
from hex_facing import FacingSector, classify_vector, facing_vector, nearest_facing
from melee_combat import MeleeStrike
from melee_defense import MeleeDefense
from skill import SkillDictionary
from spatial.state import CartesianPosition


class TestNativeMovementIntent(unittest.TestCase):
    def setUp(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        # Movement-only unit tests must not acquire an unrelated autonomous
        # opponent Action from the Arena browser default.
        self.session._opponent_strategy = "none"
        self.candidate = self.session.active_candidate
        self.encounter = self.candidate.encounter
        self.player = self.candidate.participants[0].native.being
        self.opponent = self.candidate.participants[1].native.being
        # Keep authored test routes inside the represented Arena footprint;
        # the native movement validator rejects unknown/out-of-map passages.
        self.layout = ArenaHexLayout.rectangle(5, 5)
        self.player.set_position(self.layout.center_position(HexAddress(0, 0)))
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        # These unit tests assert movement rules against a fixed able adult
        # baseline. Current Generator output is preserved by production
        # initialization, but generated HP/STR are not premises of these tests.
        self.player.set_hit_points(100)
        self.opponent.set_hit_points(100)
        self.player.set_ability("STR", 13)
        self.player.set_ability("FIT", 14)
        self.rng = self.session._rng_cursor
        self.assertEqual(self.rng.state, random.Random(self.candidate.root_seed).getstate())
        self.global_rng = random.getstate()

    def test_movement_stops_before_known_occupied_hex_and_commits_time(self):
        self.activate_run_observer()
        origin = HexAddress(1, 2)
        occupied = HexAddress(2, 2)
        destination = HexAddress(3, 2)
        self.player.set_position(self.layout.center_position(origin))
        self.opponent.set_position(self.layout.center_position(occupied))
        self.player.set_hex_facing(3)
        intent = MovementIntent(self.player.id,
            self.layout.center_position(destination), "sprint", "occupied-route", 1)
        before = self.player.get_position()
        result = self.encounter.step(1, movement_intent=intent,
            movement_conditions=MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="forward", concurrent_demanding_action=False))
        self.assertEqual(self.encounter.time, 1)
        self.assertEqual(result.movement_outcomes, ((self.player.id, "occupied_next_hex"),))
        self.assertNotEqual(self.player.get_position(), before)
        self.assertNotEqual(self.player.get_position(), intent.destination)
        self.assertEqual(self.layout.cell_at_position(self.player.get_position()), origin)
        self.assertEqual(self.layout.cell_at_position(self.opponent.get_position()), occupied)

    def test_direct_native_velocity_cannot_bypass_occupied_hex_clearance(self):
        self.activate_run_observer()
        self.player.set_position(self.layout.center_position(HexAddress(1, 2)))
        origin = self.player.get_position()
        occupied = self.layout.center_position(HexAddress(2, 2))
        destination = self.layout.center_position(HexAddress(3, 2))
        self.opponent.set_position(occupied)
        velocity = tuple((b-a) for a, b in zip(origin.as_tuple(), destination.as_tuple()))
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, velocities={self.player.id: velocity})
        self.assertEqual(refused.exception.code, "occupied_path")
        self.assertEqual(self.encounter.time, 0)
        self.assertEqual(self.player.get_position(), origin)

    def test_movement_refuses_unmodeled_route_outside_arena_footprint(self):
        self.activate_run_observer()
        start = self.player.get_position()
        intent = MovementIntent(self.player.id,
            CartesianPosition(start.x - 100.0, start.y, start.z), "sprint", "unknown-route", 1)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, movement_intent=intent,
                movement_conditions=MovementRateConditions(
                    terrain_multiplier=1.0, hampered_multiplier=1.0,
                    direction="forward", concurrent_demanding_action=False))
        self.assertEqual(refused.exception.code, "unknown_path")
        self.assertEqual(self.encounter.time, 0)

    def test_movement_passes_through_geometryless_ground_object_cell_under_pt030(self):
        self.encounter.activate_arena_from_pristine_state(
            self.player.id, rng_owner=self.session._rng_cursor,
            activation_kind="generated_session_state")
        origin, obstruction, destination = (HexAddress(1, 2), HexAddress(2, 2),
                                            HexAddress(3, 2))
        self.player.set_position(self.layout.center_position(origin))
        self.player.set_hex_facing(3)
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        object_id = self.candidate.universe.make_object("Rock", "unmodeled route rock")
        rock = self.candidate.universe.get_object_by_id(object_id)
        rock.set_position(self.layout.center_position(obstruction))
        self.encounter.add_object(object_id)
        intent = MovementIntent(self.player.id, self.layout.center_position(destination),
                                "sprint", "unknown-object-route", 1)
        self.encounter.step(1, movement_intent=intent,
            movement_conditions=MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="forward", concurrent_demanding_action=False))
        self.assertEqual(self.encounter.time, 1)
        self.assertEqual(self.player.get_position(), self.layout.center_position(destination))
        self.assertEqual(rock.get_position(), self.layout.center_position(obstruction))
        self.assertIsNone(rock.parent_container_id)

    def test_explicit_movement_can_end_in_geometryless_ground_object_cell(self):
        self.activate_run_observer()
        origin, item_cell = HexAddress(1, 2), HexAddress(2, 2)
        self.player.set_position(self.layout.center_position(origin))
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        self.player.set_hex_facing(0)
        object_id = self.candidate.universe.make_object("Rock", "terminal contact rock")
        rock = self.candidate.universe.get_object_by_id(object_id)
        rock.set_position(self.layout.center_position(item_cell))
        self.encounter.add_object(object_id)
        intent = MovementIntent(self.player.id, self.layout.center_position(item_cell),
                                "walk", "terminal-object-contact", 1,
                                facing_policy="turn")
        self.encounter.step(1, movement_intent=intent,
            movement_conditions=MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="forward", concurrent_demanding_action=False))
        self.assertEqual(self.player.get_position(),
                         self.layout.center_position(item_cell))
        self.assertEqual(self.encounter.time, 1)

    def test_ground_dagger_reference_hex_does_not_block_walking_without_geometry(self):
        self.activate_run_observer()
        origin, obstruction, destination = (HexAddress(1, 2), HexAddress(2, 2),
                                            HexAddress(3, 2))
        self.player.set_position(self.layout.center_position(origin))
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        dagger_id = self.candidate.universe.make_weapon("Dagger", "ground Dagger")
        dagger = self.candidate.universe.get_object_by_id(dagger_id)
        dagger.set_position(self.layout.center_position(obstruction))
        self.encounter.add_object(dagger_id)
        intent = MovementIntent(self.player.id, self.layout.center_position(destination),
                                "walk", "ground-dagger-route", 1)
        self.encounter.step(1, movement_intent=intent,
            movement_conditions=MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="forward", concurrent_demanding_action=False))
        self.assertEqual(self.encounter.time, 1)
        self.assertNotEqual(self.player.get_position(), self.layout.center_position(origin))

    def test_movement_refuses_intersection_with_modeled_ground_object(self):
        from spatial.geometry import Sphere
        self.activate_run_observer()
        origin, obstruction, destination = (HexAddress(1, 2), HexAddress(2, 2),
                                            HexAddress(3, 2))
        self.player.set_position(self.layout.center_position(origin))
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        object_id = self.candidate.universe.make_object("Rock", "modeled route rock")
        rock = self.candidate.universe.get_object_by_id(object_id)
        rock.set_position(self.layout.center_position(obstruction))
        rock.set_geometry(Sphere(0.5))
        self.encounter.add_object(object_id)
        intent = MovementIntent(self.player.id, self.layout.center_position(destination),
                                "sprint", "blocked-object-route", 1)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, movement_intent=intent,
                movement_conditions=MovementRateConditions(
                    terrain_multiplier=1.0, hampered_multiplier=1.0,
                    direction="forward", concurrent_demanding_action=False))
        self.assertEqual(refused.exception.code, "blocked_path")
        self.assertEqual(self.encounter.time, 0)

    def test_simultaneous_movers_stop_before_one_shared_destination_hex_and_commit_time(self):
        self.activate_run_observer()
        common = HexAddress(2, 2)
        starts = (HexAddress(1, 2), HexAddress(3, 1))
        actors = (self.player, self.opponent)
        for actor, cell in zip(actors, starts):
            actor.set_position(self.layout.center_position(cell))
            actor.set_hit_points(10)
        destination = self.layout.center_position(common)
        intents = tuple(MovementIntent(actor.id, destination, "sprint",
            f"contested:{actor.id}", 1) for actor in actors)
        conditions = {actor.id: MovementRateConditions(
            terrain_multiplier=1.0, hampered_multiplier=1.0,
            direction="forward", concurrent_demanding_action=False) for actor in actors}
        before = (self.encounter.time, tuple(actor.get_position() for actor in actors),
                  self.rng.state)
        result = self.encounter.step(1, movement_intents=intents,
                                     movement_conditions=conditions)
        self.assertEqual(self.encounter.time, 1)
        self.assertEqual(result.movement_outcomes, tuple(
            (actor.id, "occupied_next_hex") for actor in sorted(actors, key=lambda row: row.id)))
        self.assertTrue(all(actor.get_position() != destination for actor in actors))
        cells = [self.layout.cell_at_position(actor.get_position()) for actor in actors]
        self.assertEqual(len(cells), len(set(cells)))
        self.assertEqual(self.rng.state, before[2])

    def test_three_simultaneous_movers_stop_before_one_shared_hex_and_commit_time(self):
        self.activate_run_observer()
        third_id = self.candidate.universe.make_being("Human", "Third movement contender")
        third = self.candidate.universe.get_object_by_id(third_id)
        third.current.race = "human"
        self.encounter.add_being(third_id)
        actors = (self.player, self.opponent, third)
        starts = (HexAddress(1, 2), HexAddress(2, 1), HexAddress(3, 2))
        destination = self.layout.center_position(HexAddress(2, 2))
        for actor, cell in zip(actors, starts):
            actor.set_position(self.layout.center_position(cell))
            actor.set_hit_points(100)
            actor.set_hex_facing(0)
            actor.set_posture("standing")
        from arena_perception import initialize_arena_perception
        initialize_arena_perception(self.encounter)
        intents = tuple(MovementIntent(actor.id, destination, "sprint",
            f"three-way-contest:{actor.id}", 1) for actor in actors)
        conditions = {actor.id: MovementRateConditions(
            terrain_multiplier=1.0, hampered_multiplier=1.0,
            direction="forward", concurrent_demanding_action=False) for actor in actors}
        before = (self.encounter.time, tuple(actor.get_position() for actor in actors),
                  self.rng.state, random.getstate())
        result = self.encounter.step(1, movement_intents=intents,
                                     movement_conditions=conditions)
        self.assertEqual(self.encounter.time, 1)
        self.assertEqual(result.movement_outcomes, tuple(
            (actor.id, "occupied_next_hex") for actor in sorted(actors, key=lambda row: row.id)))
        self.assertTrue(all(actor.get_position() != destination for actor in actors))
        cells = [self.layout.cell_at_position(actor.get_position()) for actor in actors]
        self.assertEqual(len(cells), len(set(cells)))
        self.assertEqual((self.rng.state, random.getstate()), before[2:])

    def conditions(self, *, demanding=False):
        # Explicit test-only rate premises. ``demanding`` is an authored
        # context fact and is never inferred from a co-resolving RunAction.
        self.assertEqual(self.player.possessions, [])
        self.assertEqual(self.player.weapons, [])
        return MovementRateConditions(
            terrain_multiplier=1.0,
            hampered_multiplier=1.0,
            direction="forward",
            concurrent_demanding_action=demanding)

    def snapshot(self):
        # Rate-only unit cases freeze the native Being at a test boundary while
        # returning the Encounter cursor to its unchanged setup state.
        old_time = self.encounter.time
        self.encounter.time = 1
        try:
            return capture_snapshot(self.encounter, 1)
        finally:
            self.encounter.time = old_time

    def evaluate(self, being, rate, conditions, **kwargs):
        kwargs.setdefault("pre_action_snapshot", self.snapshot())
        return evaluate_movement_rate(being, rate, conditions,
                                      universe=self.candidate.universe, **kwargs)

    def test_another_demanding_action_cap_is_one_yard_per_second(self):
        # The action classification is a premise for this arithmetic test;
        # no native action-wide demanding flag exists to infer it.
        capped = self.evaluate(self.player, "walk", self.conditions(demanding=True))
        self.assertEqual(capped.yards_per_second, 1.0)
        self.assertAlmostEqual(capped.meters_per_second, 0.9144)
        self.assertNotEqual(capped.meters_per_second, 1.0)

        backward = self.evaluate(
            self.player, "sprint", MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="backward",
                concurrent_demanding_action=False),
        )
        self.assertEqual(backward.yards_per_second, 1.0)
        self.assertAlmostEqual(backward.meters_per_second, 0.9144)

        self.player.set_posture("lying")
        stricter = self.evaluate(
            self.player, "sprint", MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0,
                direction="forward",
                concurrent_demanding_action=True),
        )
        self.player.set_posture("standing")
        self.assertEqual(stricter.yards_per_second, 0.5)
        self.assertAlmostEqual(stricter.meters_per_second, 0.4572)

        lateral = MovementRateConditions(
            terrain_multiplier=1.0, hampered_multiplier=1.0,
            direction="sideways",
            concurrent_demanding_action=False)
        sideways = self.evaluate(self.player, "sprint", lateral)
        self.assertEqual(sideways.yards_per_second, 1.0)
        self.assertAlmostEqual(sideways.meters_per_second, 0.9144)

    def test_posture_is_native_snapshot_state_and_legacy_prone_is_compatible(self):
        conditions = self.conditions()
        self.assertEqual(self.player.posture, "standing")
        for invalid in (True, "prone", [], 1):
            with self.assertRaises(ValueError):
                self.player.set_posture(invalid)
        self.player.set_posture("crouching")
        crouching = self.evaluate(self.player, "sprint", conditions)
        self.assertEqual(crouching.yards_per_second, 1.0)
        self.player.set_posture("lying")
        lying = self.evaluate(self.player, "sprint", conditions)
        self.assertEqual(lying.yards_per_second, 0.5)

        self.player.current.states.states["prone"] = True
        self.assertEqual(self.player.posture, "lying")
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.player.set_posture("standing")
        self.player.set_posture(None)
        self.assertEqual(self.player.posture, "lying")
        self.player.current.states.states["prone"] = False
        self.assertIsNone(self.player.posture)
        self.player.set_posture("standing")

    def test_rate_uses_posture_from_the_common_snapshot(self):
        self.player.set_posture("lying")
        snapshot = self.snapshot()
        self.player.set_posture("standing")
        result = self.evaluate(self.player, "sprint", self.conditions(),
                               pre_action_snapshot=snapshot)
        self.assertEqual(snapshot.entity(self.player.id).data["posture"], "lying")
        self.assertEqual(result.yards_per_second, 0.5)

    def test_unknown_posture_and_caller_posture_override_fail_closed(self):
        conditions = self.conditions()
        self.player.set_posture(None)
        before = (self.encounter.time, self.player.get_position(), self.rng.state,
                  random.getstate())
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", conditions)
        self.assertEqual(refused.exception.code, "unknown_posture")
        self.player.set_posture("standing")
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", MovementRateConditions(
                terrain_multiplier=1.0, hampered_multiplier=1.0, posture="standing",
                direction="forward", concurrent_demanding_action=False))
        self.assertEqual(refused.exception.code, "caller_posture_forbidden")
        self.assertEqual((self.encounter.time, self.player.get_position(), self.rng.state,
                          random.getstate()), before)

    def test_native_facing_fields_do_not_supply_a_twelve_orientation_snapshot(self):
        self.assertEqual((self.player.front_facing, self.player.top_facing), (1, 0))
        self.player.set_hex_facing(None)
        self.encounter.time = 1
        snapshot = capture_snapshot(self.encounter, 1)
        data = snapshot.entity(self.player.id).data
        self.assertIsNone(data["hex_facing"])

    def test_twelve_facings_front_endpoints_are_inclusive_and_other_headings_nonforward(self):
        for facing in range(12):
            for offset in (-1, 0, 1):
                vector = facing_vector((facing + offset) % 12)
                self.assertIs(classify_vector(facing, (*vector, 0)),
                              FacingSector.FRONT)
            for offset in (-2, 2, 3, 4, 5, 6):
                vector = facing_vector((facing + offset) % 12)
                self.assertIs(classify_vector(facing, (*vector, 0)),
                              FacingSector.NON_FORWARD)
            self.assertEqual(classify_vector(facing, (*facing_vector(facing), 0)), FacingSector.FRONT)
            self.assertEqual(nearest_facing((*facing_vector(facing), 0)), facing)
        for lower in range(12):
            theta = math.radians((lower + .5) * 30.0)
            self.assertEqual(nearest_facing((math.sin(theta), math.cos(theta), 0)),
                             min(lower, (lower + 1) % 12))
        with self.assertRaises(ValueError):
            self.player.set_hex_facing(12)

    def test_unknown_facing_refuses_and_explicit_maintained_nonforward_caps_at_one_yard(self):
        self.player.set_hex_facing(None)
        start = self.player.get_position()
        conditions = self.conditions()
        intent = MovementIntent(self.player.id,
            CartesianPosition(start.x, start.y + 1.2, start.z), "sprint", "north", 1)
        self.activate_run_observer()
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, movement_intent=intent, movement_conditions=conditions)
        self.assertEqual(refused.exception.code, "unknown_facing")
        self.player.set_hex_facing(3)
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        self.encounter.step(1, movement_intent=intent, movement_conditions=conditions)
        end = self.player.get_position()
        self.assertGreaterEqual(math.dist(start.as_tuple(), end.as_tuple()), 0.90)
        self.assertLessEqual(math.dist(start.as_tuple(), end.as_tuple()), 0.92)

    def activate_run_observer(self):
        self.session.choose_run()
        # Scheduled Choices are the native owner of not-yet-resolved Actions;
        # event_history records only completed chronology.
        return next(member.action
            for record in self.encounter._choice_book._choices.values()
            for member in record.members
            if member.action.id == self.session._player_action_id)

    def declare_end_run(self, *, willing=False, exit_cell=HexAddress(3, 2), rate='run'):
        from activities import end_run_action
        self.player.set_position(self.layout.center_position(HexAddress(1, 2)))
        self.opponent.set_position(self.layout.center_position(HexAddress(2, 2)))
        self.player.set_hex_facing(3)
        self.opponent.set_hex_facing(9)
        self.player.size_category = 'medium'
        self.opponent.size_category = 'medium'
        self.player.set_ability('DEX',10)
        self.opponent.set_ability('DEX',10)
        self.activate_run_observer()
        action = end_run_action(self.encounter,self.player.id,self.opponent.id,
            self.layout.center_position(exit_cell),terrain_multiplier=1.0,
            hampered_multiplier=1.0,direction='forward',rate=rate,
            occupant_willing=willing)
        self.encounter.schedule_action(action)
        return action

    def test_end_run_is_prepared_for_three_seconds_then_moves_through_willing_occupant(self):
        action = self.declare_end_run(willing=True)
        origin = self.player.get_position()
        initial_rng = self.rng.state
        self.assertEqual(action.end_time-action.start_time,3)
        self.encounter.step(1)
        self.assertEqual(self.player.get_position(),origin)
        self.encounter.step(1)
        self.assertEqual(self.player.get_position(),origin)
        self.assertEqual(self.encounter.time,2)
        self.encounter.step(1)
        self.assertEqual(self.encounter.time,3)
        self.assertEqual(self.player.get_position(),
                         self.layout.center_position(HexAddress(3,2)))
        receipt=self.encounter.inspect_committed(3).action(action.id)
        self.assertEqual(receipt.facts.outcome,'success')
        self.assertEqual(self.rng.state,initial_rng)

    def test_end_run_refuses_target_that_changes_hex_during_preparation(self):
        action = self.declare_end_run(willing=False)
        origin = self.player.get_position()
        self.encounter.step(1)
        self.encounter.step(1)
        self.opponent.set_position(self.layout.center_position(HexAddress(2,3)))
        rng_before = self.rng.state
        self.encounter.step(1)
        self.assertEqual(self.player.get_position(),origin)
        self.assertEqual(self.rng.state,rng_before)
        self.assertEqual(self.encounter.inspect_committed(3).action(action.id).facts.outcome,
                         'target_moved')

    def test_end_run_tie_fails_without_moving_initiator(self):
        action = self.declare_end_run(willing=False)
        origin = self.player.get_position()
        self.rng.state = random.Random(1).getstate()
        for _ in range(3): self.encounter.step(1)
        receipt = self.encounter.inspect_committed(3).action(action.id)
        self.assertEqual(receipt.facts.outcome,'failed')
        self.assertEqual(self.player.get_position(),origin)

    def test_end_run_size_modifier_can_turn_same_tie_into_success(self):
        action = self.declare_end_run(willing=False)
        origin = self.player.get_position()
        self.player.size_category = 'small'
        self.opponent.size_category = 'medium'
        self.rng.state = random.Random(1).getstate()
        for _ in range(3): self.encounter.step(1)
        receipt = self.encounter.inspect_committed(3).action(action.id)
        self.assertEqual(receipt.facts.outcome,'success')
        self.assertNotEqual(self.player.get_position(),origin)

    def test_end_run_behind_occupant_uses_dexterity_check(self):
        action = self.declare_end_run(willing=False)
        self.opponent.set_hex_facing(3)
        self.rng.state = random.Random(1).getstate()
        for _ in range(3): self.encounter.step(1)
        receipt = self.encounter.inspect_committed(3).action(action.id)
        self.assertEqual(receipt.facts.outcome, 'success')
        self.assertEqual(dict(receipt.facts.metadata)['reason'], 'behind_or_immobilized')

    def test_end_run_is_interrupted_by_explicit_action_cancellation(self):
        action = self.declare_end_run(willing=True)
        origin = self.player.get_position()
        self.encounter.step(1)
        self.encounter.cancel_action(action.id, reason='test_interruption')
        for _ in range(2): self.encounter.step(1)
        self.assertEqual(self.player.get_position(), origin)
        self.assertIn(action.id, self.encounter.cancelled_action_list)

    def test_simultaneous_end_runs_contending_for_one_occupant_are_refused_together(self):
        from activities import end_run_action
        third_id = self.candidate.universe.make_being('Human', 'Second End Run challenger')
        third = self.candidate.universe.get_object_by_id(third_id)
        third.current.race = 'human'
        self.encounter.add_being(third_id)
        first, target = self.player, self.opponent
        first.set_position(self.layout.center_position(HexAddress(1, 1)))
        target.set_position(self.layout.center_position(HexAddress(2, 2)))
        third.set_position(self.layout.center_position(HexAddress(1, 2)))
        for being in (first, target, third):
            being.set_hit_points(100)
            being.set_hex_facing(6 if being is target else 0)
            being.size_category = 'medium'
            being.set_ability('DEX', 10)
            being.set_posture('standing')
        self.encounter.mark_aware(third.id, target.id)
        self.encounter.mark_aware(self.player.id, target.id)
        self.activate_run_observer()
        # This native three-Being contention fixture exercises the transactional
        # core outside the generated Arena's intentionally two-observer shell.
        self.encounter.arena_activation_enabled = False
        a = end_run_action(self.encounter, first.id, target.id,
            self.layout.center_position(HexAddress(3, 2)), terrain_multiplier=1.0,
            hampered_multiplier=1.0, direction='forward', rate='run', occupant_willing=False)
        b = end_run_action(self.encounter, third.id, target.id,
            self.layout.center_position(HexAddress(3, 1)), terrain_multiplier=1.0,
            hampered_multiplier=1.0, direction='forward', rate='run', occupant_willing=False)
        a.start_time = b.start_time = 1
        a.end_time = b.end_time = 4
        self.encounter.schedule_action(a)
        self.encounter.schedule_action(b)
        positions = tuple(row.get_position() for row in (first, target, third))
        rng_before = self.rng.state
        for _ in range(4): self.encounter.step(1)
        receipts = self.encounter.inspect_committed(4)
        self.assertEqual(receipts.action(a.id).facts.outcome, 'contested')
        self.assertEqual(receipts.action(b.id).facts.outcome, 'contested')
        self.assertEqual(tuple(row.get_position() for row in (first, target, third)), positions)
        self.assertEqual(self.rng.state, rng_before)

    def resolve_postmovement_withdrawal(self, destination, reach):
        self.player.set_position(self.layout.center_position(HexAddress(1, 2)))
        self.opponent.set_position(self.layout.center_position(HexAddress(2, 2)))
        self.player.set_hit_points(100)
        self.opponent.set_hit_points(100)
        weapon_id = self.candidate.universe.make_weapon_for_being(
            self.opponent.id, "Dagger", "Withdrawal regression Dagger")
        self.candidate.universe.arm_being(self.opponent.id, weapon_id, "right hand")
        self.activate_run_observer()
        from melee_combat import MeleeStrike
        strike = MeleeStrike(self.encounter, self.opponent.id, self.player.id,
                             weapon_id, motion="thrust", reach=reach)
        self.encounter.schedule_action(strike)
        intent = MovementIntent(self.player.id, self.layout.center_position(destination),
                                "sprint", "disengage-withdrawal", 1,
                                facing_policy="turn")
        self.encounter.step(1, movement_intent=intent, movement_conditions=self.conditions())
        self.assertEqual(self.player.get_position(),
                         self.layout.center_position(destination))
        remaining = math.ceil(strike.end_time) - self.encounter.time
        if remaining:
            self.encounter.step(remaining)
        return self.encounter.inspect_committed(math.ceil(strike.end_time)).action(strike.id)

    def test_ordinary_withdrawal_movement_leaves_scheduled_strike_out_of_reach(self):
        result = self.resolve_postmovement_withdrawal(HexAddress(0, 1), reach=1.2)
        self.assertEqual(result.facts.outcome, "out_of_reach")

    def test_ordinary_withdrawal_movement_can_remain_in_scheduled_strike_reach(self):
        result = self.resolve_postmovement_withdrawal(HexAddress(1, 3), reach=1.7)
        self.assertNotEqual(result.facts.outcome, "out_of_reach")

    def test_pinned_being_cannot_use_ordinary_movement_intent(self):
        from types import SimpleNamespace
        from movement_intent import validate_grip_relative_movement
        snapshot = SimpleNamespace(grapple_controls=(("pin", self.opponent.id,
            self.player.id, 1, "prone", "immobilized", "pin_top"),),
            physical_grips=())
        intent = SimpleNamespace(actor_id=self.player.id,
            destination=self.layout.center_position(HexAddress(1, 1)))
        prepared = SimpleNamespace(intent=intent)
        with self.assertRaises(MovementIntentRefusal) as refused:
            validate_grip_relative_movement((prepared,), snapshot)
        self.assertEqual(refused.exception.code, "pinned")

    def validate_physical_grip_movement(self, holder_destination=None,
                                        held_destination=None):
        from types import SimpleNamespace
        from movement_intent import validate_grip_relative_movement
        holder_start = CartesianPosition(0, 0, 0)
        held_start = CartesianPosition(1, 0, 0)
        positions = {
            self.player.id: holder_start,
            self.opponent.id: held_start,
        }
        snapshot = SimpleNamespace(
            grapple_controls=(),
            physical_grips=(("grip", self.player.id, self.opponent.id),),
            entity=lambda actor_id: SimpleNamespace(position=positions[actor_id]))
        prepared = []
        for actor, start, destination in (
                (self.player, holder_start, holder_destination),
                (self.opponent, held_start, held_destination)):
            if destination is None:
                continue
            intent = SimpleNamespace(actor_id=actor.id, destination=destination)
            prepared.append(SimpleNamespace(
                intent=intent, start_position=start,
                velocity_meters_per_second=(0, 0, 0),
                arrival_time_seconds=1))
        validate_grip_relative_movement(tuple(prepared), snapshot)

    def test_held_beings_can_move_together_without_increasing_separation(self):
        self.validate_physical_grip_movement(
            CartesianPosition(2, 0, 0), CartesianPosition(3, 0, 0))

    def test_held_being_can_move_toward_stationary_holder(self):
        self.validate_physical_grip_movement(
            held_destination=CartesianPosition(0.5, 0, 0))

    def test_held_being_cannot_move_away_from_stationary_holder(self):
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.validate_physical_grip_movement(
                held_destination=CartesianPosition(2, 0, 0))
        self.assertEqual(refused.exception.code, "grip_limit")

    def test_rate_categories_and_run_skill_increment_follow_adopted_units(self):
        conditions = self.conditions()
        self.assertEqual(self.player.get_fatigue_level(), 0)
        skills = self.candidate.universe.get_skill_dictionary()
        self.assertEqual(skills.get_skill_definition("run"),
                         {"is_ordinary": True, "is_progressive": True})
        self.assertIsNone(skills.get_skill_definition("Run"))
        self.assertIsNone(self.player.get_skill_level("run"))
        original_experience = dict(self.player.skill_experience)
        original_history = list(self.player.skill_use_history)
        expected = {"sprint": 7.0, "run": 14.0 / 3.0, "jog": 3.5,
                    "hustle": 7.0 / 3.0, "walk": 1.75}
        for category, yards_per_second in expected.items():
            result = self.evaluate(self.player, category, conditions)
            self.assertEqual(result.run_level, 0)
            self.assertEqual(result.encumbrance_lb, 0.0)
            self.assertAlmostEqual(result.sprint_yards_per_second, 7.0)
            self.assertAlmostEqual(result.yards_per_second, yards_per_second)
            self.assertAlmostEqual(result.meters_per_second, yards_per_second * 0.9144)

        self.player.set_skill_level(skills, "run", 3)
        for category, ratio in {"sprint": 1.0, "run": 2.0 / 3.0,
                                "jog": 0.5, "hustle": 1.0 / 3.0,
                                "walk": 0.25}.items():
            skilled = self.evaluate(self.player, category, conditions)
            self.assertEqual(skilled.run_level, 3)
            self.assertAlmostEqual(skilled.sprint_yards_per_second, 8.0)
            self.assertAlmostEqual(skilled.yards_per_second, 8.0 * ratio)
            self.assertAlmostEqual(skilled.meters_per_second, 8.0 * ratio * 0.9144)
        self.assertEqual(self.player.skill_experience, original_experience)
        self.assertEqual(self.player.skill_use_history, original_history)

    def test_nonexistent_run_definition_refuses_instead_of_defaulting_missing_rank(self):
        conditions = self.conditions()
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", conditions,
                          skill_dictionary=SkillDictionary())
        self.assertEqual(refused.exception.code, "unknown_run_skill")

    def test_native_object_weights_derive_carried_mass(self):
        conditions = self.conditions()
        brick_id = self.candidate.universe.make_object_for_being(
            self.player.id, "Brick", "Test carried brick")
        self.assertIsNotNone(brick_id)
        result = self.evaluate(self.player, "sprint", conditions)
        self.assertEqual(result.encumbrance_lb, 1.5)
        self.assertAlmostEqual(result.maximum_yards_per_second, 7.0 * (1 - 1.5 / 300.0))

    def test_movement_load_uses_common_pre_action_inventory_snapshot(self):
        conditions = self.conditions()
        brick_id = self.candidate.universe.make_object_for_being(
            self.player.id, "Brick", "Test carried brick")
        self.encounter.time = 1
        snapshot = capture_snapshot(self.encounter, 1)
        brick = self.candidate.universe.get_object_by_id(brick_id)
        brick.current.weight = 100.0
        result = self.evaluate(self.player, "sprint", conditions,
                               pre_action_snapshot=snapshot)
        self.assertEqual(snapshot.entity(brick_id).data["weight"], 1.5)
        self.assertEqual(result.encumbrance_lb, 1.5)

    def test_native_physical_fatigue_adjusts_fitness_strength_and_category_cap(self):
        self.player.set_fatigue_level(2)
        result = self.evaluate(self.player, "sprint", self.conditions())
        self.assertEqual(result.physical_fatigue_level, 2)
        self.assertAlmostEqual(result.sprint_yards_per_second, 6.5)
        self.assertAlmostEqual(result.yards_per_second, 3.25)

    def test_incapacitating_native_fatigue_refuses_movement(self):
        self.player.set_fatigue_level(5)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", self.conditions())
        self.assertEqual(refused.exception.code, "incapacitated")

    def test_missing_rate_cap_input_refuses_instead_of_assuming_neutral(self):
        missing_terrain = MovementRateConditions(
            hampered_multiplier=1.0,
            direction="forward",
            concurrent_demanding_action=False)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", missing_terrain)
        self.assertEqual(refused.exception.code, "unknown_movement_limit")
        self.assertIn("terrain_multiplier", str(refused.exception))

    def test_strength_table_boundary_is_used_and_out_of_table_values_refuse(self):
        conditions = self.conditions()
        self.player.set_ability("STR", 23)
        self.assertAlmostEqual(
            self.evaluate(self.player, "walk", conditions).yards_per_second,
            1.75)
        self.player.set_ability("STR", 24)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.evaluate(self.player, "walk", conditions)
        self.assertEqual(refused.exception.code, "unsupported_strength")

    def test_intent_moves_before_co_resolving_run_observer_at_native_boundary(self):
        action = self.activate_run_observer()
        layout = self.candidate.arena_map.layout
        start = layout.center_position(HexAddress(0, 0))
        self.player.set_position(start)
        self.player.set_hex_facing(1)  # Explicit test-world facing at the included +30° boundary.
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        public_before = self.session.public_view()
        self.assertEqual(public_before["player"]["cell"], {"column": 0, "row": 0})
        # Test-only authored clear corridor points toward the adjacent hex
        # center. No production geometry or clearance is inferred.
        direction = (3**0.5 / 2, 0.5)
        destination = CartesianPosition(start.x + direction[0] * 20.0,
                                        start.y + direction[1] * 20.0, start.z)
        intent = MovementIntent(self.player.id, destination, "walk", "arena-move-1", 1)
        # RunAction records the movement's displacement; it is not classified
        # as another demanding Action and must not impose the 1 yd/s cap.
        conditions = self.conditions(demanding=False)
        facing_fields = (self.player.front_facing, self.player.top_facing)

        step = self.encounter.step(1, movement_intent=intent,
                                   movement_conditions=conditions)
        end = self.player.get_position()
        self.assertEqual(step.movement_decision_ids, ("arena-move-1",))
        self.assertIn(self.player.id, step.moved_entity_ids)
        self.assertEqual((step.start_time, step.end_time), (0, 1))
        expected_end = CartesianPosition(
            start.x + direction[0] * 1.75 * 0.9144,
            start.y + direction[1] * 1.75 * 0.9144, start.z)
        self.assertLessEqual(math.dist(end.as_tuple(), expected_end.as_tuple()), 1e-12)
        self.assertEqual(end.z, start.z)
        self.assertEqual(layout.cell_at_position(end), HexAddress(2, 1))
        self.assertEqual((self.player.front_facing, self.player.top_facing), facing_fields)
        self.assertEqual(self.encounter.time, 1)
        result = self.encounter.inspect_committed(1).action(action.id)
        self.assertEqual(result.facts.outcome, "success")
        self.session._player_action_outcome = result.facts.outcome
        public_after = self.session.public_view()
        public_keys = {"state", "starter_ground_equipment_available", "save_available",
                       "load_available", "encounter_name", "time_seconds", "map",
                       "player", "character", "player_action", "pickup_action", "entities", "selected_entity",
                       "selected_being", "action_catalog",
                       "run_available", "advance_available",
                       "movement_available", "movement_reason", "movement_plan", "movement_outcome",
                       "ready_weapon_action", "spot_available", "spot_reason",
                       "default_equipment_mode", "opponent_strategy", "opponent_melee_action",
                       "opponent_activity", "melee_action", "defense_action",
                       "opponent_defense_action", "touch_action", "grappling_action",
                       "contact_wait_available", "contact_status", "contact_check_seconds",
                       "feint_action", "coup_de_grace_action", "object_strike_action",
                       "disarm_action", "paused_action", "action_programs",
                       "pause_available", "resume_available", "delay_action",
                       "ready_preparation_action", "projectiles", "spot_action",
                       "action_target_handle", "player_apparent_activity",
                       "search_available", "arena_strategies", "listen_available",
                       "observation_history", "authored_scenario_id", "encounter_mode",
                       "discovery_actions", "spectator_projection",
                       "cheat_mode",
                       "manual_controls_available", "disarm_landing_choice",
                       "audiovisual_events"}
        for projection in (public_before, public_after):
            encoded = repr(projection)
            self.assertEqual(set(projection), public_keys)
            self.assertNotIn(self.opponent.id, encoded)
            self.assertNotIn("opponent", projection)
        self.assertEqual(public_after["time_seconds"], 1)
        self.assertAlmostEqual(public_after["player"]["position_meters"]["x"], end.x)
        self.assertAlmostEqual(public_after["player"]["position_meters"]["y"], end.y)
        self.assertEqual(public_after["player"]["cell"], {"column": 2, "row": 1})
        self.assertEqual(self.encounter.aware_beings(self.player.id), [self.opponent.id])
        self.assertEqual(self.encounter.aware_beings(self.opponent.id), [self.player.id])

    def test_two_distinct_movement_intents_settle_from_one_common_native_boundary(self):
        self.activate_run_observer()
        self.player.set_position(self.layout.center_position(HexAddress(1, 2)))
        self.opponent.set_position(self.layout.center_position(HexAddress(3, 2)))
        self.player.set_hit_points(10)
        self.opponent.set_hit_points(10)
        self.player.set_hex_facing(0)
        self.opponent.set_hex_facing(0)
        intents = (
            MovementIntent(self.player.id, CartesianPosition(self.player.get_position().x + 0.5,
                               self.player.get_position().y, 0.0),
                           "walk", "player-boundary-1", 1, facing_policy="turn"),
            MovementIntent(self.opponent.id, CartesianPosition(self.opponent.get_position().x,
                               self.opponent.get_position().y + 0.5, 0.0),
                           "walk", "opponent-boundary-1", 1, facing_policy="turn"),
        )
        conditions = {self.player.id: self.conditions(),
                      self.opponent.id: MovementRateConditions(
                          terrain_multiplier=1.0, hampered_multiplier=1.0,
                          concurrent_demanding_action=False)}
        before = (self.player.get_position(), self.opponent.get_position())
        step = self.encounter.step(1, movement_intents=intents,
                                   movement_conditions=conditions)
        after = (self.player.get_position(), self.opponent.get_position())
        self.assertEqual(step.movement_decision_ids,
                         tuple(intent.decision_id for intent in sorted(intents, key=lambda row: row.actor_id)))
        self.assertEqual(self.encounter.time, 1)
        self.assertNotEqual(after[0], before[0])
        self.assertNotEqual(after[1], before[1])
        record = self.encounter.inspect_committed(1)
        self.assertEqual(record.target(self.player.id).position, after[0])
        self.assertEqual(record.target(self.opponent.id).position, after[1])
        self.assertEqual(self.player.hex_facing, 3)
        self.assertEqual(self.opponent.hex_facing, 0)
        self.assertEqual(self.rng.state, random.Random(self.candidate.root_seed).getstate())
        self.assertEqual(random.getstate(), self.global_rng)

    def test_simultaneous_attempt_to_pass_through_each_others_occupied_cell_stops_and_commits_time(self):
        self.activate_run_observer()
        first, second = HexAddress(1, 2), HexAddress(2, 2)
        first_position, second_position = (self.layout.center_position(first),
                                           self.layout.center_position(second))
        self.player.set_position(first_position)
        self.opponent.set_position(second_position)
        self.player.set_hit_points(10)
        self.opponent.set_hit_points(10)
        self.player.set_hex_facing(0)
        self.opponent.set_hex_facing(3)
        intents = (
            MovementIntent(self.player.id, second_position, "walk", "swap-player", 1,
                           facing_policy="turn"),
            MovementIntent(self.opponent.id, first_position, "walk", "swap-opponent", 1,
                           facing_policy="turn"),
        )
        conditions = {self.player.id: self.conditions(),
                      self.opponent.id: self.conditions()}
        before = (self.player.get_position(), self.player.hex_facing,
                  self.opponent.get_position(), self.opponent.hex_facing,
                  self.rng.state, random.getstate(), self.encounter.time)
        result = self.encounter.step(1, movement_intents=intents,
                                     movement_conditions=conditions)
        self.assertEqual(self.encounter.time, 1)
        self.assertEqual(result.movement_outcomes, tuple(
            (actor_id, "occupied_next_hex")
            for actor_id in sorted((self.player.id, self.opponent.id))))
        self.assertNotEqual(self.player.get_position(), second_position)
        self.assertNotEqual(self.opponent.get_position(), first_position)
        self.assertEqual((self.rng.state, random.getstate()), before[4:6])

    def test_two_actor_movement_rolls_back_as_one_publication(self):
        action = self.activate_run_observer()
        self.player.set_position(self.layout.center_position(HexAddress(1, 2)))
        self.opponent.set_position(self.layout.center_position(HexAddress(3, 2)))
        self.player.set_hit_points(10)
        self.opponent.set_hit_points(10)
        self.player.set_hex_facing(0)
        self.opponent.set_hex_facing(0)
        intents = (
            MovementIntent(self.player.id, CartesianPosition(self.player.get_position().x + 0.5,
                               self.player.get_position().y, 0.0),
                           "walk", "player-rollback", 1, facing_policy="turn"),
            MovementIntent(self.opponent.id, CartesianPosition(self.opponent.get_position().x,
                               self.opponent.get_position().y + 0.5, 0.0),
                           "walk", "opponent-rollback", 1, facing_policy="turn"),
        )
        conditions = {self.player.id: self.conditions(),
                      self.opponent.id: MovementRateConditions(
                          terrain_multiplier=1.0, hampered_multiplier=1.0,
                          concurrent_demanding_action=False)}
        before = (self.player.get_position(), self.player.hex_facing,
                  self.opponent.get_position(), self.opponent.hex_facing,
                  self.rng.state, self.encounter.choice_state)
        import atomic_publication
        original = atomic_publication.publish_interval_candidate

        def fail_after_motion(encounter, candidate, **kwargs):
            kwargs["_fail_after"] = "movement"
            return original(encounter, candidate, **kwargs)

        with patch.object(atomic_publication, "publish_interval_candidate", fail_after_motion):
            from atomic_publication import PublicationFailure
            with self.assertRaises(PublicationFailure) as failure:
                self.encounter.step(1, movement_intents=intents,
                                    movement_conditions=conditions)
        self.assertFalse(failure.exception.rollback_errors)
        self.assertEqual((self.player.get_position(), self.player.hex_facing,
                          self.opponent.get_position(), self.opponent.hex_facing,
                          self.rng.state, self.encounter.choice_state), before)
        self.assertEqual(self.encounter.time, 0)
        self.assertIsNone(action.resolution)
        self.encounter.recover_transactional_progression(failure.exception.recovery_token)

    def test_explicit_turn_commits_with_movement_and_is_in_same_second_snapshot(self):
        action = self.activate_run_observer()
        start = self.player.get_position()
        self.player.set_hex_facing(0)
        self.opponent.set_position(self.layout.center_position(HexAddress(4, 4)))
        destination = CartesianPosition(start.x, start.y + 20.0, start.z)
        intent = MovementIntent(self.player.id, destination, "walk", "turn-north", 1,
                                facing_policy="turn", target_facing=0)
        seen = []
        import interval_staging
        original = interval_staging.capture_observer_context
        def capture(*args, **kwargs):
            context = original(*args, **kwargs)
            seen.append(context.snapshot.entity(self.player.id).data["hex_facing"])
            return context
        with patch.object(interval_staging, "capture_observer_context", capture):
            self.encounter.step(1, movement_intent=intent,
                                movement_conditions=self.conditions(demanding=False))
        self.assertEqual(self.player.hex_facing, 0)
        self.assertEqual(seen, [0])
        self.assertGreater(self.player.get_position().y, start.y)
        self.assertEqual(self.encounter.inspect_committed(1).action(action.id).facts.outcome, "success")

    def test_movement_and_turn_rollback_together_after_injected_publication_failure(self):
        action = self.activate_run_observer()
        start = self.player.get_position()
        self.player.set_hex_facing(0)
        pending_before = tuple(self.encounter.pending_action_list)
        rng_before = self.rng.state
        awareness_before = (tuple(self.encounter.aware_beings(self.player.id)),
                            tuple(self.encounter.aware_beings(self.opponent.id)))
        destination = CartesianPosition(start.x, start.y + 0.5, start.z)
        intent = MovementIntent(self.player.id, destination, "walk", "rollback-turn", 1,
                                facing_policy="turn", target_facing=0)
        import atomic_publication
        import transactional_progression
        original = atomic_publication.publish_interval_candidate
        def fail_after_movement(encounter, candidate, **kwargs):
            kwargs["_fail_after"] = "movement"
            return original(encounter, candidate, **kwargs)
        with patch.object(atomic_publication, "publish_interval_candidate", fail_after_movement):
            from atomic_publication import PublicationFailure
            with self.assertRaises(PublicationFailure) as failure:
                self.encounter.step(1, movement_intent=intent,
                                    movement_conditions=self.conditions(demanding=False))
        self.assertFalse(failure.exception.rollback_errors)
        self.assertEqual(self.player.get_position(), start)
        self.assertEqual(self.player.hex_facing, 0)
        self.assertEqual(self.encounter.time, 0)
        self.assertEqual(tuple(self.encounter.pending_action_list), pending_before)
        self.assertIsNone(action.resolution)
        self.assertEqual(self.rng.state, rng_before)
        self.assertEqual((tuple(self.encounter.aware_beings(self.player.id)),
                          tuple(self.encounter.aware_beings(self.opponent.id))), awareness_before)
        self.encounter.recover_transactional_progression(failure.exception.recovery_token)

    def test_invalid_unknown_stale_intents_change_no_state_and_arrival_is_exact(self):
        self.activate_run_observer()
        self.player.set_hex_facing(1)
        conditions = self.conditions(demanding=False)
        start = self.player.get_position()
        before_history = dict(self.candidate.universe.event_history)
        before_pending = list(self.encounter.pending_action_list)
        before_choices = self.encounter.choice_state
        before_public_view = self.session.public_view()
        before_time = self.encounter.time
        before_rng = self.rng.state
        before_global_rng = random.getstate()

        zero_distance = MovementIntent(self.player.id, start, "walk", "zero-distance", 1,
                                       facing_policy="turn")
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, movement_intent=zero_distance,
                                movement_conditions=conditions)
        self.assertEqual(refused.exception.code, "zero_distance")

        far = CartesianPosition(start.x + 20.0, start.y, start.z)
        valid_shape = MovementIntent(self.player.id, far, "walk", "bad-context", 1)
        with self.assertRaises(MovementIntentRefusal):
            self.encounter.step(1, movement_intent=valid_shape,
                                movement_conditions=MovementRateConditions())

        stale = MovementIntent(self.player.id, far, "walk", "stale", 2)
        with self.assertRaises(MovementIntentRefusal) as refused:
            self.encounter.step(1, movement_intent=stale,
                                movement_conditions=conditions)
        self.assertEqual(refused.exception.code, "stale_boundary")

        self.assertEqual(self.encounter.time, before_time)
        self.assertEqual(self.player.get_position(), start)
        self.assertEqual(self.candidate.universe.event_history, before_history)
        self.assertEqual(self.encounter.pending_action_list, before_pending)
        self.assertEqual(self.encounter.choice_state, before_choices)
        self.assertEqual(self.session.public_view(), before_public_view)
        self.assertEqual(self.rng.state, before_rng)
        self.assertEqual(random.getstate(), before_global_rng)
        self.assertEqual(self.encounter.aware_beings(self.player.id), [self.opponent.id])

        exact = CartesianPosition(start.x + 0.5, start.y, start.z)
        arrival = MovementIntent(self.player.id, exact, "walk", "arrival", 1,
                                 facing_policy="turn")
        self.encounter.step(1, movement_intent=arrival, movement_conditions=conditions)
        self.assertEqual(self.player.get_position(), exact)
        self.assertEqual(self.encounter.time, 1)
        result = self.encounter.inspect_committed(1).action(self.session._player_action_id)
        self.assertEqual(result.facts.outcome, "success")

    def test_native_yield_uses_one_second_committed_movement_before_melee_resolution(self):
        # Explicitly authored test-world premise: an unobstructed, un-mapped
        # corridor, no route geometry, and enough melee reach to keep the
        # incoming dagger strike eligible after the player's one-second step.
        self.encounter.map = None
        self.session._opponent_strategy = "none"
        self.player.set_position(CartesianPosition(2.0, 0.0, 0.0))
        self.opponent.set_position(CartesianPosition(0.0, 0.0, 0.0))
        self.player.set_hit_points(100)
        self.opponent.set_hit_points(100)
        self.player.set_hex_facing(3)       # forward is away from the attacker
        self.opponent.set_hex_facing(9)     # attacker faces the player
        self.session.choose_run()
        activation = MovementIntent(self.player.id,
            CartesianPosition(3.0, 0.0, 0.0), "walk", "yield-activation", 1,
            facing_policy="turn")
        self.encounter.step(1, movement_intent=activation,
                            movement_conditions=self.conditions(demanding=False))

        weapon_id = self.candidate.universe.make_weapon_for_being(
            self.opponent.id, "Dagger", "Yield test dagger")
        self.candidate.universe.arm_being(self.opponent.id, weapon_id, "right hand")
        strike = MeleeStrike(self.encounter, self.opponent.id, self.player.id,
                             weapon_id, motion="thrust", reach=10.0)
        self.encounter.schedule_action(strike)
        self.encounter.step(3)  # reach second 4; Dagger thrust resolves at second 5

        defense = MeleeDefense(self.encounter, self.player.id, self.opponent.id,
                               kind="yield", target_action_id=strike.id)
        self.encounter.schedule_action(defense)
        start = self.player.get_position()
        destination = CartesianPosition(10.0, 0.0, 0.0)
        intent = MovementIntent(self.player.id, destination, "walk", "yield-step", 5,
                                facing_policy="maintain")
        self.encounter.step(1, movement_intent=intent,
                            movement_conditions=self.conditions(demanding=False))

        self.assertGreater(self.player.get_position().x, start.x)
        published = self.encounter.inspect_committed(5)
        self.assertEqual(defense.start_position, start)
        self.assertEqual(defense.target_position, CartesianPosition(0.0, 0.0, 0.0))
        self.assertGreater(math.dist(self.player.get_position().as_tuple(),
                                     self.opponent.get_position().as_tuple()),
                           math.dist(start.as_tuple(), defense.target_position.as_tuple()))
        self.assertEqual(published.action(defense.id).facts.outcome, "yielded")
        strike_result = published.action(strike.id)
        self.assertIsNotNone(strike_result)
        self.assertEqual(self.encounter.time, 5)

    def test_generated_facing_stream_is_reproducible_and_does_not_consume_other_rng(self):
        another = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        global_before_generation = random.getstate()
        second_view = another.generate({"starting_experience": "0", "width_cells": "5",
                                        "height_cells": "5"})
        self.assertEqual(random.getstate(), global_before_generation)
        left, right = self.candidate.participants, another.active_candidate.participants
        self.assertEqual(self.candidate.placement_seed, another.active_candidate.placement_seed)
        self.assertEqual([row.native.being.hex_facing for row in left],
                         [row.native.being.hex_facing for row in right])
        self.assertEqual(second_view["player"]["hex_facing"], left[0].native.being.hex_facing)
        self.assertEqual([row.facing_seed for row in left], [row.facing_seed for row in right])
        self.assertEqual([row.selected_seed for row in left], [row.selected_seed for row in right])
        self.assertEqual([row.native.source_sha256 for row in left],
                         [row.native.source_sha256 for row in right])
        self.assertEqual([(row.placement.column, row.placement.row, row.placement.position)
                          for row in left],
                         [(row.placement.column, row.placement.row, row.placement.position)
                          for row in right])
        self.assertEqual(len({row.facing_seed for row in left}), 2)
        self.assertTrue(all(0 <= row.native.being.hex_facing < 12 for row in left))
        self.assertTrue(all(row.facing_provenance == "arena.initial-facing.v1/private-seed"
                            for row in left))
        self.assertNotEqual(self.candidate.placement_seed, left[0].facing_seed)
        self.assertEqual(self.session._rng_cursor.state,
                         random.Random(self.candidate.root_seed).getstate())
        self.assertEqual(random.getstate(), self.global_rng)


if __name__ == "__main__":
    unittest.main()
