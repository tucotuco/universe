"""Focused shipped-JavaScript and production-route checks for PT-002–PT-005."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
NPCGEN_ROOT = Path(os.environ.get("NPCGEN_PATH", ROOT.parent / "npc-generator"))
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "examples"),
                str(ROOT / "tests"), str(NPCGEN_ROOT)]


class TestArenaPlaytestUI(unittest.TestCase):
    def test_progression_diagnostic_is_specific_and_excludes_native_identity(self):
        from arena_browser_session import _safe_native_progression_diagnostic
        failure = RuntimeError("candidate rejected")
        failure.__cause__ = ValueError(
            "lifecycle Action registry/owner mismatch "
            "(registry_key_matches=True, parent_matches=False; action=secret-id)")
        diagnostic = _safe_native_progression_diagnostic(failure)
        self.assertEqual(diagnostic,
            "lifecycle_action_owner_mismatch registry_key_matches=true parent_matches=false")
        self.assertNotIn("secret-id", diagnostic)

    def test_resolution_history_uses_native_receipt_and_exact_hp_only_in_cheat_mode(self):
        from arena_browser_session import GeneratedArenaSession
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261208)
        view = session.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": "equipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "root_seed": "20261208", "size_categories": {"player": None,
            "opponent": None}})
        candidate = session.active_candidate
        player = candidate.participants[0].native.being
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
            "Dagger", 1)
        view = session.public_view()
        entry = next(row for row in view["action_catalog"]["entries"]
            if row["action_id"] == "swing-at-being")
        target = entry["target_options"][0]
        weapon = next(row for row in target["weapon_options"]
            if row["type"] == "Dagger")
        session.choose_melee_strike({"handle": target["handle"], "motion": "swing",
            "weapon_handle": weapon["handle"], "strategy": {"attack": 1}})
        while candidate.encounter.time < 20:
            view = session.advance_one_second()
            if view["melee_action"] and view["melee_action"]["status"] == "completed":
                break
        self.assertEqual(view["melee_action"]["status"], "completed")
        ordinary = next(row for row in view["observation_history"]
            if row.get("kind") == "action_outcome"
            and row.get("action") == "Swing")
        self.assertEqual(ordinary["calculation"]["status"], "available")
        self.assertNotIn("diagnostic_targets", ordinary["calculation"])
        self.assertNotIn("declaration_inputs", ordinary["calculation"])
        self.assertNotIn("diagnostic_action_id", ordinary)
        facts = dict((item["name"], item["value"])
            for item in ordinary["calculation"]["native_facts"])
        self.assertIn("resolution_parameters", facts)
        parameters = dict(facts["resolution_parameters"])
        self.assertFalse(any(key.startswith("defender_") for key in parameters))
        self.assertIn("defender_base_strategy",
            ordinary["calculation"]["unavailable_facts"])
        self.assertNotIn("defender_base_strategy", parameters)
        before_time = candidate.encounter.time
        before_rng = session._rng_cursor.state
        diagnostic = session.choose_cheat_mode({"enabled": True})
        detailed = next(row for row in diagnostic["observation_history"]
            if row.get("kind") == "action_outcome" and row.get("action") == "Swing")
        self.assertTrue(diagnostic["cheat_mode"])
        self.assertTrue(detailed["diagnostic_action_id"])
        self.assertTrue(detailed["calculation"]["diagnostic_targets"])
        self.assertTrue(detailed["calculation"]["diagnostic_context"])
        self.assertIsNotNone(detailed["calculation"]["declaration_inputs"])
        self.assertEqual(detailed["calculation"]["unavailable_facts"], [])
        self.assertEqual(candidate.encounter.time, before_time)
        self.assertEqual(session._rng_cursor.state, before_rng)

    def test_player_designation_commits_with_or_without_action_atomically(self):
        from arena_browser_session import ArenaBrowserRequestError, GeneratedArenaSession
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261208)
        view = session.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": "equipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "root_seed": "20261208", "size_categories": {"player": None,
            "opponent": None}})
        candidate = session.active_candidate
        player = candidate.participants[0].native.being
        handle = view["player"]["handle"]
        start_time, start_rng = candidate.encounter.time, session._rng_cursor.state
        base_actions = len(candidate.universe.event_history)

        name_only = session.choose_action_program({"components": [],
            "designation": {"handle": handle, "name": "Tobe owner label"}})
        self.assertEqual(name_only["player"]["name"], "Tobe owner label")
        self.assertEqual(name_only["action_programs"], [])
        self.assertEqual((candidate.encounter.time, session._rng_cursor.state,
                          len(candidate.universe.event_history)),
                         (start_time, start_rng, base_actions))

        # A native refusal must not partially publish a designation edit.
        with self.assertRaises(ArenaBrowserRequestError):
            session.choose_action_program({"components": [{"kind": "delay",
                "handle": "invalid"}], "designation": {"handle": handle,
                "name": "Must not commit"}})
        self.assertEqual(session.public_view()["player"]["name"], "Tobe owner label")
        self.assertEqual(len(candidate.encounter._choice_book._choices), 0)

        combined = session.choose_action_program({"components": [{"kind": "delay"}],
            "designation": {"handle": handle, "name": "Tobe committed label"}})
        self.assertEqual(combined["player"]["name"], "Tobe committed label")
        self.assertEqual(len(combined["action_programs"]), 1)
        self.assertEqual(combined["action_programs"][0]["components"][0]["name"], "Delay")
        self.assertEqual(candidate.encounter.time, start_time)
        self.assertEqual(session._rng_cursor.state, start_rng)

        wire = session.save_encounter_bytes()
        restored = GeneratedArenaSession()
        loaded = restored.load_encounter_bytes(wire)
        self.assertEqual(loaded["player"]["name"], "Tobe committed label")
        self.assertEqual(restored.save_encounter_bytes(), wire)

        cleared = session.choose_action_program({"components": [],
            "designation": {"handle": handle, "name": "  "}})
        self.assertEqual(cleared["player"]["name"], player.name)
        self.assertEqual(candidate.encounter.time, start_time)

    def test_incremental_action_receipt_projection_matches_full_inspection(self):
        from arena_browser_session import GeneratedArenaSession
        from encounter_inspection import (inspect_committed_boundary_actions,
            inspect_encounter)
        session = GeneratedArenaSession(root_seed_factory=lambda: 314159)
        view = session.generate({"starting_experience": "10000", "width_cells": "12",
            "height_cells": "10", "equipment_mode": "equipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "root_seed": "314159", "size_categories": {"player": None, "opponent": None}})
        target = next(row for row in view["entities"] if row["category"] == "being")
        session.choose_melee_strike({"handle": target["handle"], "motion": "swing",
            "strategy": {"attack": 0, "defense": 0, "timing": 0, "extra_damage": 0}})
        for _ in range(4):
            view = session.advance_one_second()
        encounter = session.active_candidate.encounter
        full = inspect_encounter(encounter)
        delta = inspect_committed_boundary_actions(encounter)
        expected = {key: value for key, value in full.actions.items()
                    if value.resolved_boundary == encounter.last_processed_boundary}
        self.assertEqual(dict(delta), expected)
        self.assertEqual(session._action_history_cache_boundary, encounter.last_processed_boundary)
        self.assertEqual(set(session._action_history_cache), set(full.actions))

    def test_encounter_heading_consolidates_name_apply_and_advance(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        _, page = helper.request("/")
        heading_start = page.index('<div class="encounter-heading">')
        heading_end = page.index('</div>', heading_start)
        heading = page[heading_start:heading_end]
        self.assertLess(heading.index('id="encounterName"'), heading.index('id="saveEncounterName"'))
        self.assertLess(heading.index('id="saveEncounterName"'), heading.index('id="advance"'))
        self.assertIn('.encounter-heading{display:flex', page)
        self.assertNotIn('id="encounterTitle"', page)
        self.assertNotIn('id="playerName"', page)
        self.assertNotIn('id="savePlayerName"', page)
        for control in ('id="rate"', 'id="facingPolicy"', 'id="destinationColumn"',
                        'id="destinationRow"', 'id="followTarget"', 'id="spot"',
                        'id="search"', 'id="listen"', 'id="movementStatus"',
                        'id="feedbackMute"', 'id="eventFeedback"', 'id="spectatorStatus"'):
            self.assertIn(control, page)
        self.assertIn('id="observationHistorySection"', page)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for shipped JavaScript checks")
    def test_shipped_audiovisual_feedback_live_load_replay_and_audio_failure(self):
        from examples.arena_web import _GENERATED_PAGE
        harness = ROOT / "tests" / "arena_feedback_node_harness.js"
        with tempfile.TemporaryDirectory(prefix="arena-feedback-js-") as directory:
            page = Path(directory) / "arena.html"
            page.write_text(_GENERATED_PAGE, encoding="utf-8")
            result = subprocess.run([shutil.which("node"), str(harness), str(page)],
                check=False, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertTrue(evidence["renderSilent"])
        self.assertTrue(evidence["liveOnce"])
        self.assertTrue(evidence["replaySeparate"])
        self.assertTrue(evidence["distinctTargets"])
        self.assertTrue(evidence["simulationUnchanged"])
        self.assertTrue(evidence["audioFailureContained"])
        self.assertTrue(evidence["muteWorks"])

    def test_unchanged_boundaries_do_not_create_observation_history_rows(self):
        from arena_browser_session import GeneratedArenaSession
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261202)
        session.generate({"starting_experience": "10000", "width_cells": "10",
                          "height_cells": "5", "opponent_strategy": "none"})
        candidate = session.active_candidate
        ledgers = [participant.native.being._arena_perception_ledger
                   for participant in candidate.participants]
        before = [tuple(ledger.history) for ledger in ledgers]
        session.choose_run()
        view = session.advance_one_second()
        self.assertEqual([tuple(ledger.history) for ledger in ledgers], before)
        projected = [row for row in view["observation_history"]
                     if row.get("kind") != "action_outcome"]
        self.assertEqual(len(projected), len(before[0]))

    def test_attack_only_controller_faces_in_reach_with_a_native_action(self):
        from hex_facing import nearest_facing
        from test_arena_opponent_attack import create_session
        session, candidate, player, opponent, _ = create_session()
        session.advance_one_second()
        position = opponent.get_position()
        target = player.get_position()
        desired = nearest_facing((target.x-position.x, target.y-position.y,
                                  target.z-position.z))
        opponent.set_hex_facing((desired + 6) % 12)
        decision = session._opponent_decision(candidate)
        self.assertEqual(decision["kind"], "face")
        before_position = opponent.get_position()
        facing_action = session._schedule_opponent_facing(candidate, 1, decision)
        self.assertEqual(facing_action.event_type, "change facing")
        from arena_browser_session import GeneratedArenaSession
        restored = GeneratedArenaSession(root_seed_factory=lambda: 909)
        loaded = restored.load_encounter_bytes(session.save_encounter_bytes())
        self.assertEqual(loaded["time_seconds"], 1)
        self.assertEqual(loaded["opponent_melee_action"], session.public_view()["opponent_melee_action"])
        view = restored.advance_one_second()
        source_view = session.advance_one_second()
        self.assertEqual(opponent.get_position(), before_position)
        self.assertEqual(opponent.hex_facing, desired)
        self.assertEqual(view["time_seconds"], 2)
        self.assertEqual(view["opponent_activity"], "attack opportunity")
        self.assertEqual(view["opponent_melee_action"], source_view["opponent_melee_action"])
        restored_opponent = restored.active_candidate.participants[1].native.being
        self.assertEqual(restored_opponent.get_position(), opponent.get_position())
        self.assertEqual(restored_opponent.hex_facing, opponent.hex_facing)

    def test_ordinary_melee_combat_strategy_is_shown_and_native_validated(self):
        from test_arena_opponent_attack import create_session
        session, candidate, player, _opponent, _ = create_session()
        # Allocation validation is independent of random initial proficiency.
        # Author a bounded positive skill premise for this targeted UI test.
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                      "Dagger", 1)
        view = session.public_view()
        entry = next(row for row in view["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        target = entry["target_options"][0]
        weapon = target["weapon_options"][0]
        limits = weapon["strategy_limits"]
        self.assertGreaterEqual(limits["pool"], 1)
        self.assertIsInstance(limits["attack_base_level"], int)
        self.assertIn("0", limits["adjusted_duration_by_timing"])
        self.assertEqual(limits["adjusted_duration_by_timing"]["0"],
                         limits["base_duration_seconds"])
        handle, weapon_handle = target["handle"], weapon["handle"]
        base = {"handle": handle, "motion": "swing", "weapon_handle": weapon_handle}
        with self.assertRaisesRegex(ValueError, "current pool"):
            session.choose_melee_strike({**base, "strategy": {
                "attack": limits["pool"] + 1}})
        self.assertEqual(candidate.encounter.time, 0)
        accepted = session.choose_melee_strike({**base, "strategy": {
            "attack": 1, "defense": limits["pool"] - 1}})
        action = session._player_melee_action(candidate,
            candidate.participants[0].native.being)
        self.assertEqual(action.strategy.attack, 1)
        self.assertEqual(action.strategy.defense, limits["pool"] - 1)
        self.assertEqual(accepted["time_seconds"], 0)

    def test_r79_delay_is_non_demanding_for_selected_native_movement(self):
        from arena_browser_session import GeneratedArenaSession
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261205)
        session.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": "equipped",
            "opponent_strategy": "none"})
        session.choose_delay({})
        candidate = session.active_candidate
        conditions = session._movement_conditions(candidate)
        self.assertFalse(conditions.concurrent_demanding_action)

    def test_missing_melee_strategy_ability_is_an_unknown_preview_not_a_catalog_error(self):
        from types import SimpleNamespace
        from arena_browser_session import _armed_combat_strategy_limits
        actor = SimpleNamespace(get_skill_level=lambda _name: 1,
            get_weapon_skill_level=lambda _name: 1,
            STR=lambda: None, DEX=lambda: 12)
        weapon = SimpleNamespace(original=SimpleNamespace(obj_type="Dagger"),
            current=SimpleNamespace(magic_bonus=0, is_magical=False))
        self.assertEqual(_armed_combat_strategy_limits(actor, weapon), {
            "pool": None, "attack": None, "defense": None,
            "timing": None, "extra_damage": None,
            "attack_base_level": None, "defense_base_level": None})

    def test_adopted_injury_categories_use_unrounded_boundaries_and_positive_maximum(self):
        from types import SimpleNamespace
        from arena_perception import _injury_category
        being = SimpleNamespace(original=SimpleNamespace(hit_points=100))
        for hp, category in ((100, "essentially unaffected"), (96, "essentially unaffected"),
            (95, "slightly wounded"), (81, "slightly wounded"), (80, "wounded"),
            (31, "wounded"), (30, "heavily wounded"), (0, "heavily wounded"),
            (-10, "heavily wounded")):
            with self.subTest(hit_points=hp):
                self.assertEqual(_injury_category(being, hp), category)
        self.assertIsNone(_injury_category(
            SimpleNamespace(original=SimpleNamespace(hit_points=0)), -1))

    def test_native_observer_projection_tracks_hands_and_committed_melee_history(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        from arena_perception import initialize_arena_perception
        from spatial.state import CartesianPosition
        from hex_facing import nearest_facing

        helper = TestGeneratedArenaBrowser(); helper.setUp()
        helper.session.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": "equipped", "opponent_strategy": "none"})
        session = helper.session; candidate = session.active_candidate
        player, opponent = (row.native.being for row in candidate.participants)
        player.set_position(CartesianPosition(1.0, 1.0, 0.0))
        opponent.set_position(CartesianPosition(2.1, 1.0, 0.0))
        player.set_hex_facing(nearest_facing((1.1, 0.0, 0.0)))
        opponent.set_hex_facing(nearest_facing((-1.1, 0.0, 0.0)))
        initialize_arena_perception(candidate.encounter)

        initial = session.public_view()
        observed = next(row for row in initial["entities"] if row["category"] == "being")
        self.assertEqual(observed["hex_facing"], opponent.hex_facing)
        self.assertEqual(observed["posture"], opponent.posture)
        inspected = session.inspect_entity({"handle": observed["handle"]})
        sheet = inspected["selected_being"]
        right = next(row for row in sheet["anatomy"]["hands"] if row["name"] == "right hand")
        self.assertEqual(right["occupancy"], "occupied")
        self.assertEqual(right["object"]["name"], "Dagger")
        self.assertEqual(sheet["condition"]["hit_points_current"], None)
        self.assertEqual(sheet["committed_actions_targeting"], [])

        status, accepted = helper.request("/api/generated/melee-strike", {
            "handle": observed["handle"], "motion": "thrust"})
        self.assertEqual(status, 200, accepted)
        target_inspection = session.inspect_entity({"handle": observed["handle"]})["selected_being"]
        self.assertTrue(target_inspection["committed_actions_targeting"])
        self.assertIn("Tobe", target_inspection["committed_actions_targeting"][0])
        for _ in range(4):
            result = session.advance_one_second()
        self.assertEqual(result["melee_action"]["result_label"], "hit")
        history = [row for row in result["observation_history"]
                   if row.get("kind") == "action_outcome"]
        from encounter_inspection import inspect_encounter
        committed = inspect_encounter(candidate.encounter)
        self.assertEqual(len(history), 1, f"no committed observed outcome: {result.get('melee_action')!r}; actions={list(committed.actions)}; player_action={session._player_action_id}; observer_rows={[ (row.entity_id, row.visibility_boundary, row.currently_observable) for row in player._arena_perception_ledger.history[-8:] ]}")
        self.assertEqual(history[0]["action"], "Thrust")
        self.assertEqual(history[0]["target"], "Tobe (Arena)")
        self.assertEqual(history[0]["instrument"], "Dagger")
        self.assertEqual(history[0]["outcome"], "hit")
        self.assertTrue(history[0]["damage"])
        feedback = [row for row in result["audiovisual_events"]
                    if row["outcome"] == "hit"]
        self.assertEqual(len(feedback), 1)
        self.assertIn("impact", feedback[0]["cues"])
        self.assertIn("vocal", feedback[0]["cues"])
        self.assertIn(observed["handle"],
                      [row["handle"] for row in feedback[0]["targets"]])
        target_after = next(row for row in result["entities"]
                            if row["handle"] == observed["handle"])
        self.assertEqual(history[0]["injury_category"], target_after["injury_category"])
        self.assertEqual(session.public_view()["observation_history"].count(history[0]), 1)
        wire = session.save_encounter_bytes()
        from arena_browser_session import GeneratedArenaSession
        restored = GeneratedArenaSession(root_seed_factory=lambda: 909)
        restored_view = restored.load_encounter_bytes(wire)
        self.assertEqual(restored_view["time_seconds"], result["time_seconds"])
        self.assertEqual(restored_view["observation_history"].count(history[0]), 1)
        self.assertEqual([row for row in restored_view["observation_history"]
                          if row.get("kind") == "action_outcome"], history)
        def stable_feedback(rows):
            return [{key: value for key, value in row.items() if key != "targets"}
                    | {"targets": [{key: value for key, value in target.items()
                                    if key != "handle"}
                                   for target in row["targets"]]}
                    for row in rows]
        self.assertEqual(stable_feedback(restored_view["audiovisual_events"]),
                         stable_feedback(result["audiovisual_events"]))
        current_handles = {row["handle"] for row in restored_view["entities"]}
        self.assertTrue(all(target["handle"] in current_handles
                            for event in restored_view["audiovisual_events"]
                            for target in event["targets"] if target["handle"]))

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_shipped_being_dialog_sections_hover_precision_and_catalog_groups(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        _, page = helper.request("/")
        inventory = ROOT / "src/config/arena_action_inventory.tsv"
        entries = []
        for line in inventory.read_text(encoding="utf-8").splitlines()[1:]:
            action_id, name, group = line.split("\t")
            available = action_id in {"delay", "run", "move", "swing-at-being", "thrust-at-being"}
            target_type = "being" if action_id.endswith("being") else "object" if action_id.endswith("object") else None
            entries.append({"action_id": action_id, "name": name,
                            "display_name": name, "group": group,
                            "status": "available" if available else "unavailable",
                            "reason": ("Defer completion of the current Action or initiation of a new Action by one second."
                                if action_id == "delay" else "fixture reason"),
                            "target_type": target_type,
                            **({"target": {"handle": "being-1", "name": "Tobe (Arena)",
                                            "type": "Human", "category": "being"}}
                               if available and target_type == "being" else {})})
        self.assertEqual(len(entries), 65)
        catalog_path = None
        with tempfile.TemporaryDirectory(prefix="arena-being-ui-") as directory:
            page_path = Path(directory) / "page.html"
            catalog_path = Path(directory) / "catalog.json"
            page_path.write_text(page, encoding="utf-8")
            catalog_path.write_text(json.dumps({"entries": entries, "controls": [
                {"name": "Multiple Touch", "group": "Physical contact", "status": "unavailable", "reason": "fixture reason"},
                {"name": "Multiple Grapple + Break hold", "group": "Physical contact", "status": "unavailable", "reason": "fixture reason"}]}),
                                    encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            run = subprocess.run(
                [shutil.which("swift"), "-module-cache-path", str(module_cache),
                 str(ROOT / "tests/arena_being_dialog_js_harness.swift"),
                 str(page_path), str(catalog_path)],
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue(run.stdout.startswith("{"), f"Swift stdout={run.stdout!r}; stderr={run.stderr!r}")
        result = json.loads(run.stdout)
        self.assertEqual(result["categoryCount"], 9)
        self.assertEqual(result["canonicalRows"], 65)
        self.assertTrue(result["tooltipRemoved"])
        self.assertTrue(result["clickPreserved"])
        self.assertTrue(result["dropStaged"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is available for shipped map-hover checks")
    def test_shipped_map_hex_hover_lists_current_observer_evidence_and_associations(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        _, page = helper.request("/")
        self.assertNotIn('id="entities"', page)
        self.assertNotIn('id="entitiesHeading"', page)
        self.assertNotIn("Visible entities", page)
        self.assertIn("Hover a hex to list currently perceived Beings and Objects", page)
        self.assertIn("drawFacingMarker(ctx,ex,ey,e.hex_facing,e.currently_observable!==true)", page)
        self.assertIn("drawFacingMarker(ctx,px,py,s.player.hex_facing,false)", page)
        self.assertIn("Heading 0 points north", page)
        self.assertIn("drawFacingMarker(ctx,ex,ey,e.hex_facing,e.currently_observable!==true)", page)
        self.assertIn("drawFacingMarker(ctx,px,py,s.player.hex_facing,false)", page)
        self.assertIn("Heading 0 points north", page)
        with tempfile.TemporaryDirectory(prefix="arena-hex-hover-") as directory:
            page_path = Path(directory) / "arena.html"
            page_path.write_text(page, encoding="utf-8")
            run = subprocess.run(
                [shutil.which("node"), str(ROOT / "tests/arena_hex_hover_node_harness.js"),
                 str(page_path)], check=False, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {
            "visibleEntities": 4, "knownAssociation": True,
            "hiddenEvidenceWithheld": True, "sameHexRefresh": True,
            "pointerMove": True, "pointerLeave": True,
            "strictDomParenting": True, "validDestinationColumns": True,
            "validDestinationRows": True, "nonredundantObjectLabels": True,
        })

    @unittest.skipUnless(shutil.which("node"), "Node.js is available for shipped map rendering checks")
    def test_shipped_map_redraw_omits_noncurrent_object_locations(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        _, page = helper.request("/")
        with tempfile.TemporaryDirectory(prefix="arena-map-visibility-") as directory:
            page_path = Path(directory) / "arena.html"
            page_path.write_text(page, encoding="utf-8")
            run = subprocess.run(
                [shutil.which("node"), str(ROOT / "tests/arena_map_visibility_node_harness.js"),
                 str(page_path)], check=False, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {
            "currentObjectDrawn": True, "hiddenObjectWithheld": True,
            "lastKnownBeingPreserved": True,
        })

    def test_scenario00_object_map_projection_is_stable_across_save_load(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, loaded = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, loaded)
        visible_map_objects = {row["handle"] for row in loaded["entities"]
            if row["category"] == "object" and row.get("position_meters") is not None
            and row.get("currently_observable") is True}
        positioned_objects = {row["handle"] for row in loaded["entities"]
            if row["category"] == "object" and row.get("position_meters") is not None}
        self.assertEqual(visible_map_objects, positioned_objects)
        time_before = loaded["time_seconds"]
        status, saved = helper.request("/api/generated/save")
        self.assertEqual(status, 200)
        status, restored = helper.request("/api/generated/load", raw_body=saved)
        self.assertEqual(status, 200, restored)
        restored_map_objects = {row["handle"] for row in restored["entities"]
            if row["category"] == "object" and row.get("position_meters") is not None
            and row.get("currently_observable") is True}
        self.assertEqual(restored_map_objects, visible_map_objects)
        self.assertEqual(restored["time_seconds"], time_before)

    @unittest.skipUnless(shutil.which("node"), "Node.js is available for shipped draft lifecycle checks")
    def test_shipped_popup_draft_undo_commit_refusal_discard_and_duplicate_guard(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        _, page = helper.request("/")
        with tempfile.TemporaryDirectory(prefix="arena-draft-js-") as directory:
            page_path = Path(directory) / "arena.html"
            page_path.write_text(page, encoding="utf-8")
            run = subprocess.run(
                [shutil.which("node"), str(ROOT / "tests/arena_action_draft_node_harness.js"), str(page_path)],
                check=False, capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result, {"draftNoSend": True, "undo": True,
                                  "commitSuccess": True, "refusalRetainsDraft": True,
                                  "discardNoSend": True, "escapeDiscards": True,
                                  "backdropDiscards": True, "replacementDiscards": True,
                                  "emptyCommitNoAction": True,
                                  "setKeepOpen": True, "setUndoBaseline": True,
                                  "failedSetRetainsDraft": True,
                                  "duplicateSuppressed": True, "implicitReplacementSet": True,
                                  "fetchCalls": 6, "strategyRerenderRetention": True,
                                  "sharedStrategyBudget": True, "changedContextFailClosed": True, "zeroStrategyReplacement": True})

    @unittest.skipUnless(shutil.which("node"), "Node.js is available for the shipped-interface/native-route integration")
    def test_scenario00_shipped_set_undo_commit_against_live_production_routes(self):
        from arena_web import make_handler
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        # A separate, lawful current-format fixture makes the actual Coup row
        # selectable without changing the delivered scenario or forcing an
        # outcome. Helplessness is established by the existing native state
        # transition, and the archive is then loaded over the same production
        # HTTP route as the owner's supplied scenario.
        from states import StatesList
        coup_fixture = GeneratedArenaSession(root_seed_factory=lambda: 20261208)
        coup_fixture.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": "equipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "root_seed": "20261208", "size_categories": {"player": None,
            "opponent": None}})
        coup_target = coup_fixture.active_candidate.participants[1].native.being
        states = StatesList()
        states.load_states(str(ROOT / "src/config/states.tsv"))
        coup_target.stun(states)
        coup_archive = coup_fixture.save_encounter_bytes()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(helper.session))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            _, page = helper.request("/")
            with tempfile.TemporaryDirectory(prefix="arena-live-workflow-") as directory:
                page_path = Path(directory) / "arena.html"
                page_path.write_text(page, encoding="utf-8")
                coup_path = Path(directory) / "helpless-coup-fixture.uarena"
                coup_path.write_bytes(coup_archive)
                run = subprocess.run(
                    [shutil.which("node"), str(ROOT / "tests/arena_action_draft_node_harness.js"),
                     str(page_path), f"http://127.0.0.1:{server.server_port}/",
                     str(ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena"),
                     str(coup_path)],
                    check=False, capture_output=True, text=True, timeout=45)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        live = result["liveScenario00"]
        print("SCENARIO00_INTERFACE_EVIDENCE " + json.dumps(live, sort_keys=True))
        self.assertEqual(live["loaded"], True)
        self.assertEqual(live["perceivedTarget"], "Tobe (Arena)")
        self.assertEqual(live["incompleteDraftRejected"], True)
        self.assertEqual(live["targetPreview"], True)
        self.assertEqual(live["destinationRetained"], True)
        self.assertEqual(live["undoPreservedOldAction"], True)
        self.assertEqual(live["invalidReplacementRetainedOldAction"], True)
        self.assertEqual(live["setUsedNativeReplacement"], True)
        self.assertEqual(live["titleBoundary"], "in 4s (t=4)")
        self.assertEqual(live["timeAfterSet"], 0)
        self.assertNotEqual(live["fixedRouteOutcome"], "uncertain_path")
        self.assertEqual(live["explicitAwayDestinationRetained"], True)
        self.assertEqual(live["explicitAwayTime"], 4)
        self.assertEqual(live["attackApproachTrackedTarget"], True)
        self.assertEqual(live["approachFacingLawful"], True)
        self.assertNotEqual(live["attackOutcome"], "uncertain_path")
        self.assertIsInstance(live["damageCommitted"], bool)
        self.assertEqual(live["attackResolutionTime"], 4)
        self.assertEqual(live["observerHistoryPublished"], True)
        self.assertEqual(live["injuryCategoryUnchangedWithoutThresholdEvidence"], True)
        coup = result["coupThroughShippedPopup"]
        self.assertEqual(coup["priorAction"], "Swing replaced atomically")
        self.assertEqual(coup["actionProgramComponents"], 1)
        self.assertEqual(coup["canonicalActionId"], "coup-de-grace")
        self.assertEqual(coup["timingAllocation"], 1)
        self.assertEqual(coup["repeatedSetAndCommitDuplicated"], False)
        self.assertEqual(coup["currentFormatSaveLoad"], True)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_delivered_scenario00_public_state_renders_in_the_shipped_action_controls(self):
        import http.client
        from arena_browser_session import GeneratedArenaSession
        from arena_web import make_handler
        from http.server import ThreadingHTTPServer
        import threading
        session = GeneratedArenaSession()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(session))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=120)
            archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
            connection.request("POST", "/api/generated/load", archive,
                               {"Content-Type": "application/octet-stream"})
            loaded = connection.getresponse(); load_body = loaded.read()
            self.assertEqual(loaded.status, 200, load_body[:800])
            connection.request("GET", "/api/generated/state")
            state_response = connection.getresponse(); view = json.loads(state_response.read())
            self.assertEqual(state_response.status, 200)
            connection.request("GET", "/")
            page_response = connection.getresponse(); page = page_response.read().decode("utf-8")
            self.assertEqual(page_response.status, 200)
            actual_target = next(row for row in view["entities"]
                                 if row["category"] == "being"
                                 and row["handle"] != view["player"]["handle"])
            connection.request("POST", "/api/generated/action-target-preview",
                               json.dumps({"handle": actual_target["handle"]}),
                               {"Content-Type": "application/json"})
            target_preview_response = connection.getresponse()
            target_preview_view = json.loads(target_preview_response.read())
            self.assertEqual(target_preview_response.status, 200)
            target_available = [row["action_id"] for row in
                target_preview_view["action_catalog"]["entries"]
                if row["status"] == "available"]
            self.assertEqual(len(target_available), 17,
                             {"available": target_available})
            self.assertIn("throw", target_available)

            # A second-target UI case is synthetic and separate from the
            # delivered scenario evidence. Do not generate or insert a new
            # native Being just to exercise selector rendering.
            import copy
            multi_view = copy.deepcopy(view)
            second_handle = "synthetic-second-being-handle"
            second = copy.deepcopy(actual_target)
            second.update(handle=second_handle, name="Second visible Being",
                          cell={"column": 5, "row": 4})
            multi_view["entities"].append(second)
            for entry in multi_view["action_catalog"]["entries"]:
                if entry.get("action_id") not in ("swing-at-being", "thrust-at-being"):
                    continue
                option = copy.deepcopy(entry["target_options"][0])
                option.update(handle=second_handle, name="Second visible Being")
                entry["target_options"].append(option)
                entry["target"] = None
            multi_entries = {entry["action_id"]: entry for entry in multi_view["action_catalog"]["entries"]}
            self.assertEqual([(action_id, multi_entries[action_id]["status"],
                               len(multi_entries[action_id].get("target_options", [])),
                               multi_entries[action_id].get("target"))
                              for action_id in ("swing-at-being", "thrust-at-being")],
                             [("swing-at-being", "available", 2, None),
                              ("thrust-at-being", "available", 2, None)])

            # Remove observer-owned current evidence while preserving objective
            # Beings, then verify the public Action projection reveals neither.
            candidate = session.active_candidate
            player_native = candidate.participants[0].native.being
            ledger = object.__getattribute__(player_native, "__dict__")["_arena_perception_ledger"]
            ledger._current.clear()
            connection.request("GET", "/api/generated/state")
            no_target_response = connection.getresponse(); no_target_view = json.loads(no_target_response.read())
            self.assertEqual(no_target_response.status, 200)
            connection.close()
        finally:
            server.shutdown(); server.server_close(); worker.join(timeout=5)

        # The harness runs separate popup mechanics after the delivered-scene
        # assertion. Keep that secondary synthetic fixture distinct from the
        # production scenario_view rendered above.
        inventory = ROOT / "src/config/arena_action_inventory.tsv"
        secondary_entries = []
        for line in inventory.read_text(encoding="utf-8").splitlines()[1:]:
            action_id, name, group = line.split("\t")
            available = action_id in {"delay", "run", "move", "swing-at-being", "thrust-at-being"}
            target_type = "being" if action_id.endswith("being") else "object" if action_id.endswith("object") else None
            secondary_entries.append({"action_id": action_id, "name": name,
                "display_name": name, "group": group,
                "status": "available" if available else "unavailable",
                "reason": ("Defer completion of the current Action or initiation of a new Action by one second."
                           if action_id == "delay" else "fixture reason"),
                "target_type": target_type,
                **({"target": {"handle": "being-1", "name": "Tobe (Arena)",
                                "type": "Human", "category": "being"}}
                   if available and target_type == "being" else {})})

        with tempfile.TemporaryDirectory(prefix="arena-scenario00-rendered-") as directory:
            page_path = Path(directory) / "page.html"
            catalog_path = Path(directory) / "catalog.json"
            page_path.write_text(page, encoding="utf-8")
            # scenario_view carries the actual production Action catalog and
            # is the first rendered case. Top-level entries are reserved for
            # unrelated popup rendering mechanics later in the harness.
            catalog_path.write_text(json.dumps({"entries": secondary_entries,
                "controls": [
                    {"name": "Multiple Touch", "group": "Physical contact", "status": "unavailable", "reason": "fixture reason"},
                    {"name": "Multiple Grapple + Break hold", "group": "Physical contact", "status": "unavailable", "reason": "fixture reason"}],
                "scenario_view": view, "scenario_target_preview": target_preview_view,
                "multiple_target_view": multi_view, "no_target_view": no_target_view}), encoding="utf-8")
            cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            cache.mkdir(parents=True, exist_ok=True)
            run = subprocess.run([shutil.which("swift"), "-module-cache-path", str(cache),
                str(ROOT / "tests/arena_being_dialog_js_harness.swift"),
                str(page_path), str(catalog_path)], check=False,
                capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        scenario = result["scenario00"]
        expected_target_label = (f"{actual_target['name']} · {actual_target['type']} · "
            f"{actual_target['present_state']} · hex ({actual_target['cell']['column']}, "
            f"{actual_target['cell']['row']})")
        self.assertEqual(scenario["time"], 0)
        self.assertEqual(scenario["actionableCount"], 11)
        self.assertEqual(scenario["buttonStates"], {"swing": "enabled", "thrust": "enabled"})
        self.assertEqual(scenario["buttonClasses"], {"swing": "available", "thrust": "available"})
        self.assertEqual(scenario["sectionOrder"][0], "I. Actions")
        self.assertEqual(scenario["labels"], {"swing": "Swing at being", "thrust": "Thrust at being",
            "target": expected_target_label, "weapon": "Dagger · one-handed · 4s"})
        self.assertEqual(scenario["defaultFilter"], "checked; 11 visible of 65")
        self.assertEqual(scenario["uncheckedFilter"], "65 visible")
        self.assertEqual(scenario["targetPreviewCount"], "17 / 65 actionable")
        self.assertEqual(scenario["targetPreviewVisible"], 17)
        self.assertEqual(set(scenario["targetPreviewAvailableIds"]), {
            "delay", "run", "dodge", "charge", "swing-at-being", "throw",
            "thrust-at-being", "touch", "listen", "search", "drop",
            "swing-at-object", "thrust-at-object", "end-run", "move", "change-facing",
            "change-posture"})
        self.assertEqual(scenario["delayButton"], "Delay")
        self.assertEqual(scenario["actionRowCount"], 65)
        self.assertEqual(scenario["catalogEntryRows"], 62)
        self.assertTrue(scenario["allVisibleRowsAvailable"])
        self.assertTrue(scenario["noStatusTargetOrTimingLabels"])
        self.assertEqual(scenario["delayCaption"],
            "Defer completion of the current Action or initiation of a new Action by one second.")
        self.assertFalse(scenario["delayHasAllocationOrModeControl"])
        self.assertEqual(result["multipleTargets"], {"count": 2, "available": True,
            "defaultTarget": "", "independentDrafts": True})
        self.assertEqual(result["noTarget"], {"status": "unavailable",
            "button": "disabled", "selectorOptions": 1})

    def test_player_apparent_action_projection_contains_only_current_action_labels(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261130",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        status, scheduled = helper.request("/api/generated/run", {})
        self.assertEqual(status, 200, scheduled)
        run_activity = scheduled["player_apparent_activity"]["actions"]
        self.assertEqual(len(run_activity), 1)
        self.assertRegex(run_activity[0], r"^Run in 1s \(t=1\)$")
        self.assertNotIn("target", scheduled["player_apparent_activity"])
        self.assertNotIn("seconds_remaining", scheduled["player_apparent_activity"])
        self.assertNotIn("movement_category", scheduled["player_apparent_activity"])

    def test_observer_follow_plan_round_trips_and_retains_native_target_identity(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261201",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        target = next(row for row in view["entities"]
                      if row["category"] == "being" and row["handle"] != view["player"]["handle"])
        status, followed = helper.request("/api/generated/follow", {
            "handle": target["handle"], "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, followed)
        target_id = helper.session._movement_plan.target_id
        self.assertEqual(helper.session._view_handles[target_id], target["handle"])
        self.assertEqual(followed["movement_plan"]["target_handle"], target["handle"])

        status, archive = helper.request("/api/generated/save")
        self.assertEqual(status, 200)
        original = helper.session
        restored = GeneratedArenaSession(root_seed_factory=lambda: 999)
        helper.session = restored
        status, loaded = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, loaded)
        self.assertEqual(restored._movement_plan.target_id, target_id)
        self.assertEqual(loaded["time_seconds"], 0)
        self.assertEqual(loaded["movement_plan"]["target_handle"],
                         restored._view_handles[target_id])
        self.assertEqual(restored._movement_plan.accepted_at, 0)
        original_client = TestGeneratedArenaBrowser()
        original_client.setUp()
        original_client.session = original
        for client in (original_client, helper):
            status, advanced = client.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        original_player = original.active_candidate.participants[0].native.being
        restored_player = restored.active_candidate.participants[0].native.being
        self.assertEqual(original_player.get_position(), restored_player.get_position())
        self.assertEqual(original._rng_cursor.state, restored._rng_cursor.state)

    def test_follow_nonbeing_object_uses_persistent_observed_identity(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/01-ground-kit-melee-shields-objects.uarena").read_bytes()
        status, initial = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, initial)
        obj = next(row for row in initial["entities"]
                   if row["category"] == "object" and row["currently_observable"]
                   and row.get("position_meters") is not None)
        candidate = helper.session.active_candidate
        identity = next(identity for identity, handle in helper.session._view_handles.items()
                        if handle == obj["handle"])
        status, followed = helper.request("/api/generated/follow", {
            "handle": obj["handle"], "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, followed)
        self.assertEqual(helper.session._movement_plan.target_id, identity)
        self.assertEqual(followed["movement_plan"]["target_handle"], obj["handle"])

        status, archive = helper.request("/api/generated/save")
        self.assertEqual(status, 200)
        from arena_browser_session import GeneratedArenaSession
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1202)
        loaded = restored.load_encounter_bytes(archive)
        self.assertEqual(restored._movement_plan.target_id, identity)
        self.assertEqual(loaded["movement_plan"]["target_handle"],
                         restored._view_handles[identity])

    def test_generic_follow_uses_following_beings_touch_reach(self):
        from spatial.state import CartesianPosition
        from arena_perception import initialize_arena_perception
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261203",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        candidate = helper.session.active_candidate
        player, target_native = (row.native.being for row in candidate.participants)
        player.current.height = player.current.length = 36.0
        target_native.current.height = target_native.current.length = 120.0
        player.set_position(CartesianPosition(1.0, 1.0, 0.0))
        target_native.set_position(CartesianPosition(2.1, 1.0, 0.0))
        initialize_arena_perception(candidate.encounter)
        view = helper.session.public_view()
        target = next(row for row in view["entities"]
                      if row["category"] == "being"
                      and row["handle"] != view["player"]["handle"])
        start = player.get_position()

        status, accepted = helper.request("/api/generated/follow", {
            "handle": target["handle"], "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, accepted)
        status, advanced = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertNotEqual(player.get_position(), start)
        self.assertEqual(advanced["movement_plan"]["target_handle"], target["handle"])

    def test_follow_retargets_from_committed_moving_being_evidence(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, initial = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261201",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, initial)
        candidate = helper.session.active_candidate
        player, target_native = (row.native.being for row in candidate.participants)
        target = next(row for row in initial["entities"]
                      if row["category"] == "being"
                      and row["handle"] != initial["player"]["handle"])
        status, followed = helper.request("/api/generated/follow", {
            "handle": target["handle"], "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, followed)
        old_target_position = target_native.get_position()

        # A committed native motion interval refreshes this observer's evidence.
        player_position = player.get_position()
        target_position_before = target_native.get_position()
        dx = target_position_before.x - player_position.x
        dy = target_position_before.y - player_position.y
        distance = math.hypot(dx, dy)
        self.assertGreater(distance, 0)
        candidate.encounter.step(1, velocities={target_native.id:
            (dx / distance, dy / distance, 0.0)})
        target_position = target_native.get_position()
        self.assertNotEqual(target_position, old_target_position)
        projected = helper.session.public_view()
        observed_target = next(row for row in projected["entities"]
                               if row["handle"] == target["handle"])
        plan = projected["movement_plan"]
        self.assertEqual(observed_target["position_meters"], {
            "x": target_position.x, "y": target_position.y, "z": target_position.z})
        self.assertEqual(plan["destination_position_meters"], observed_target["position_meters"])
        self.assertEqual(plan["target_handle"], target["handle"])
        before_player = player.get_position()

        status, advanced = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertNotEqual(player.get_position(), before_player)
        self.assertEqual(advanced["movement_plan"]["target_handle"], target["handle"])
        self.assertEqual(advanced["movement_plan"]["destination_position_meters"],
                         advanced["entities"][next(i for i, row in enumerate(advanced["entities"])
                             if row["handle"] == target["handle"])]["position_meters"])

    def test_follow_lost_current_evidence_uses_last_observed_location_for_interval(self):
        from dataclasses import replace
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261202",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        candidate = helper.session.active_candidate
        observer, target_native = (row.native.being for row in candidate.participants)
        target = next(row for row in view["entities"]
                      if row["category"] == "being"
                      and row["handle"] != view["player"]["handle"])
        status, followed = helper.request("/api/generated/follow", {
            "handle": target["handle"], "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, followed)
        last_observed = target_native.get_position()

        # Advance the target through native committed movement, then make the
        # observer's last evidence deliberately stale for the next interval.
        velocity = (-0.5 if last_observed.x > 4.5 else 0.5, 0.0, 0.0)
        for _ in range(4):
            candidate.encounter.step(1, velocities={target_native.id: velocity})
        self.assertNotEqual(target_native.get_position(), last_observed)
        ledger = object.__getattribute__(observer, "__dict__")["_arena_perception_ledger"]
        current = ledger._current[target_native.id]
        stale = replace(current, position=last_observed, currently_observable=False)
        ledger._current[target_native.id] = stale
        ledger._history = [stale if row.entity_id == target_native.id else row
                           for row in ledger._history]

        status, advanced = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertTrue(advanced["movement_plan"]["tracking_lost"])
        self.assertEqual(advanced["movement_outcome"], "tracking_lost")
        self.assertNotEqual(target_native.get_position(), last_observed)

    def test_committed_melee_approach_stops_at_reach_resolves_and_clears(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261201",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        candidate = helper.session.active_candidate
        player, target_native = (row.native.being for row in candidate.participants)
        target = next(row for row in generated["entities"]
                      if row["category"] == "being")
        status, accepted = helper.request("/api/generated/action-program", {
            "components": [{"kind": "melee", "motion": "thrust",
                "handle": target["handle"], "strategy": {"attack": 1}}]})
        self.assertEqual(status, 200, accepted)
        plan = helper.session._movement_plan
        self.assertEqual(plan.target_id, target_native.id)
        self.assertIsNotNone(plan.associated_action_id)
        action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members if member.action.id == plan.associated_action_id)
        self.assertEqual(plan.rate, "walk")
        self.assertEqual(action.strategy.attack, 1)

        status, first = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, first)
        first_position = player.get_position()
        self.assertEqual(first["time_seconds"], 1)
        self.assertEqual(first["movement_plan"]["target_handle"], target["handle"])
        wire = helper.session.save_native_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(wire)
        restored_helper = TestGeneratedArenaBrowser()
        restored_helper.setUp()
        restored_helper.session = restored
        for client in (helper, restored_helper):
            status, state = client.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, state)
            self.assertEqual(state["movement_outcome"], "within_reach")
        restored_player = restored.active_candidate.participants[0].native.being
        self.assertEqual(player.get_position(), restored_player.get_position())
        self.assertEqual(helper.session._rng_cursor.state, restored._rng_cursor.state)
        within_reach_position = player.get_position()

        for client in (helper, restored_helper):
            self.assertEqual(client.request("/api/generated/advance", {"seconds": 1})[0], 200)
            self.assertEqual(client.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertIn(action.id, candidate.encounter.finished_action_list)
        self.assertIsNone(helper.session._movement_plan)
        self.assertIsNone(restored._movement_plan)
        self.assertEqual(player.get_position(), within_reach_position)
        self.assertEqual(player.get_position(), restored_player.get_position())
        for client in (helper, restored_helper):
            resolved = client.session.public_view()["melee_action"]
            self.assertEqual(resolved["status"], "completed")
            self.assertEqual(resolved["outcome"], "normal")
            self.assertTrue(resolved["damage_committed"])

    def test_replacing_melee_cancels_associated_approach_and_restores_history(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "20261201",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        target = next(row for row in generated["entities"]
                      if row["category"] == "being")
        status, attack = helper.request("/api/generated/action-program", {
            "components": [{"kind": "melee", "motion": "thrust",
                "handle": target["handle"], "strategy": {"attack": 0}}]})
        self.assertEqual(status, 200, attack)
        encounter = helper.session.active_candidate.encounter
        replaced_id = helper.session._movement_plan.associated_action_id

        status, replacement = helper.request("/api/generated/action-program", {
            "components": [{"kind": "delay"}],
            "replace_pending": True})
        self.assertEqual(status, 200, replacement)
        self.assertIsNone(helper.session._movement_plan)
        self.assertIn(replaced_id, encounter.cancelled_action_list)
        replaced = helper.session.active_candidate.universe.get_event_by_id(replaced_id)
        self.assertEqual(replaced.cancellation_reason, "replaced")

        original = helper.session
        wire = original.save_native_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(wire)
        restored_helper = TestGeneratedArenaBrowser()
        restored_helper.setUp()
        restored_helper.session = restored
        restored_encounter = restored.active_candidate.encounter
        restored_action = restored.active_candidate.universe.get_event_by_id(replaced_id)
        self.assertIn(replaced_id, restored_encounter.cancelled_action_list)
        self.assertEqual(restored_action.cancellation_reason, "replaced")
        for client in (helper, restored_helper):
            status, view = client.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, view)
        self.assertEqual(encounter.time, restored_encounter.time)
        self.assertEqual(encounter.cancelled_action_list,
                         restored_encounter.cancelled_action_list)
        self.assertEqual(encounter.finished_action_list,
                         restored_encounter.finished_action_list)
        self.assertEqual(original._rng_cursor.state, restored._rng_cursor.state)

    def test_other_being_movement_category_uses_only_current_observer_motion_evidence(self):
        from dataclasses import replace
        from action_evaluation import capture_snapshot
        from movement_intent import MovementRateConditions, evaluate_movement_rate
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        candidate = helper.session.active_candidate
        observer, target = (row.native.being for row in candidate.participants)
        snapshot = capture_snapshot(candidate.encounter,
            candidate.encounter.last_processed_boundary + 1,
            _decision_preflight=True)
        expected = evaluate_movement_rate(target, "jog",
            MovementRateConditions(candidate.world_premise.terrain_multiplier,
                candidate.world_premise.hampered_multiplier, None,
                "forward", False), universe=candidate.universe,
            pre_action_snapshot=snapshot)
        ledger = observer.__dict__["_arena_perception_ledger"]
        prior = ledger._current[target.id]
        represented = replace(prior, motion_interval=(0.0, 1.0,
            expected.meters_per_second, 0.0, 0.0))
        ledger._current[target.id] = represented
        ledger._history = [represented if row.entity_id == target.id else row
                           for row in ledger._history]

        projected = helper.session.public_view()
        target_handle = helper.session._view_handles[target.id]
        observed = next(row for row in projected["entities"]
            if row["handle"] == target_handle)
        self.assertTrue(observed["currently_observable"])
        self.assertEqual(observed["apparent_activity"]["movement_category"], "Jog")
        self.assertNotIn("destination", observed["apparent_activity"])
        self.assertNotIn("target_id", observed["apparent_activity"])

    def test_action_target_preview_is_read_only_and_preserves_selection(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, initial = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "16",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, initial)
        target = next(row for row in initial["entities"] if row["category"] == "being")
        time_before = helper.session.active_candidate.encounter.time
        rng_before = helper.session._rng_cursor.state
        pending_before = tuple(helper.session.active_candidate.encounter.pending_action_list)
        selected_before = helper.session._action_target_entity_id
        status, projected = helper.request("/api/generated/action-target-preview",
                                           {"handle": target["handle"]})
        self.assertEqual(status, 200, projected)
        self.assertEqual(projected["action_target_handle"], target["handle"])
        self.assertIsNone(helper.session._action_target_entity_id)
        self.assertEqual(helper.session.active_candidate.encounter.time, time_before)
        self.assertEqual(helper.session._rng_cursor.state, rng_before)
        self.assertEqual(tuple(helper.session.active_candidate.encounter.pending_action_list),
                         pending_before)
        self.assertEqual(helper.session._action_target_entity_id, selected_before)

    def test_action_target_selection_and_observer_object_designation_round_trip(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        target = next(row for row in view["entities"] if row["category"] == "being")
        time_before = view["time_seconds"]
        rng_before = helper.session._rng_cursor.state
        inspected_before = view["selected_entity"]
        status, targeted = helper.request("/api/generated/action-target",
                                          {"handle": target["handle"]})
        self.assertEqual(status, 200, targeted)
        self.assertEqual(targeted["time_seconds"], time_before)
        self.assertEqual(helper.session._rng_cursor.state, rng_before)
        self.assertEqual(targeted["action_target_handle"], target["handle"])
        self.assertEqual(targeted["selected_entity"], inspected_before)
        entries = {row["action_id"]: row for row in targeted["action_catalog"]["entries"]}
        self.assertEqual(entries["swing-at-being"]["status"], "available")
        status, untargeted = helper.request("/api/generated/action-target", {"handle": None})
        self.assertEqual(status, 200, untargeted)
        self.assertIsNone(untargeted["action_target_handle"])
        self.assertEqual(untargeted["time_seconds"], time_before)
        self.assertEqual(helper.session._rng_cursor.state, rng_before)
        self.assertEqual({row["action_id"]: row for row in untargeted["action_catalog"]["entries"]}
                         ["swing-at-being"]["status"], "available")

        object_row = next(row for row in untargeted["entities"]
                          if row["category"] == "object" and row["currently_observable"])
        original_name = object_row["name"]
        designated = "Owner's sample item"
        status, renamed = helper.request("/api/generated/rename-entity",
            {"handle": object_row["handle"], "name": designated})
        self.assertEqual(status, 200, renamed)
        self.assertEqual(next(row for row in renamed["entities"]
                              if row["handle"] == object_row["handle"])["name"], designated)
        wire = helper.session.save_encounter_bytes()
        restored = GeneratedArenaSession()
        loaded = restored.load_encounter_bytes(wire)
        self.assertEqual(next(row for row in loaded["entities"]
                              if row["name"] == designated)["name"], designated)
        loaded_object = next(row for row in loaded["entities"] if row["name"] == designated)
        reset = restored.rename_entity({"handle": loaded_object["handle"], "name": ""})
        self.assertEqual(next(row for row in reset["entities"]
                              if row["category"] == "object" and row["name"] == original_name)["name"], original_name)
        restored_wire = restored.save_encounter_bytes()
        fresh = GeneratedArenaSession()
        reloaded = fresh.load_encounter_bytes(restored_wire)
        self.assertEqual(next(row for row in reloaded["entities"]
                              if row["category"] == "object" and row["name"] == original_name)["name"], original_name)


    def test_delay_rejects_stale_allocation_without_native_changes(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        encounter = helper.session.active_candidate.encounter
        before = (encounter.time, helper.session._rng_cursor.state,
                  tuple(encounter.pending_action_list), len(encounter._choice_book._choices))
        for stale in ({"defense": 0}, {"defense": 1}, {"mode": "defensive"}):
            status, refused = helper.request("/api/generated/delay", stale)
            self.assertGreaterEqual(status, 400)
            self.assertIn("delay", refused["error"].lower())
            self.assertEqual((encounter.time, helper.session._rng_cursor.state,
                              tuple(encounter.pending_action_list), len(encounter._choice_book._choices)), before)
        actor = helper.session.active_candidate.participants[0].native.being
        strategy_before = actor.strategy
        status, accepted = helper.request("/api/generated/delay", {})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(encounter.time, 0)
        delay_actions = [member.action for record in encounter._choice_book._choices.values()
                         for member in record.members if member.action.event_type == "delay"]
        self.assertEqual(len(delay_actions), 1)
        delay_strategy = delay_actions[0].strategy
        self.assertEqual((delay_strategy.attack, delay_strategy.defense,
                          delay_strategy.timing, delay_strategy.extra_damage), (0, 0, 0, 0))
        self.assertIs(actor.strategy, strategy_before)

    def test_delay_defers_accepted_start_and_preserves_running_action_state_through_save_load(self):
        from activities import RunAction
        from strategy import Strategy
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, _ = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200)
        session = helper.session
        encounter = session.active_candidate.encounter
        actor = session.active_candidate.participants[0].native.being

        accepted = RunAction(session.active_candidate.universe, actor.id,
            encounter.time, duration=4, minimum_distance=0.1, experience=0)
        encounter.schedule_action(accepted)
        delay_before = helper.request("/api/generated/delay", {})
        self.assertEqual(delay_before[0], 200, delay_before[1])
        self.assertEqual((accepted.start_time, accepted.end_time), (1, 5))
        status, _ = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(encounter.time, 1)
        self.assertIn(accepted.id, encounter.pending_action_list)
        self.assertEqual(encounter._choice_book._states[accepted.id], "executing")
        status, _ = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(encounter.time, 2)

        actor.strategy = Strategy(attack=0, defense=3, timing=0, extra_damage=0)
        original_id = accepted.id
        status, _ = helper.request("/api/generated/pause", {})
        self.assertEqual(status, 200)
        before_delay_end = encounter._choice_book.effective_end(accepted)
        status, delayed = helper.request("/api/generated/delay", {})
        self.assertEqual(status, 200, delayed)
        self.assertTrue(encounter._choice_book.is_paused(accepted.id))
        saved = session.save_native_encounter_bytes()

        restored = GeneratedArenaSession()
        restored.load_encounter_bytes(saved)
        for current in (session, restored):
            state = current.advance_one_second()
            live = current.active_candidate
            actor_after = live.participants[0].native.being
            resumed = live.universe.get_event_by_id(original_id)
            self.assertEqual(actor_after.strategy.defense, 3)
            self.assertEqual(resumed.id, original_id)
            self.assertFalse(live.encounter._choice_book.is_paused(original_id))
            self.assertEqual(live.encounter._choice_book.effective_end(resumed),
                             before_delay_end + 1)
            self.assertEqual(live.encounter.time, 3)
        self.assertEqual(session.active_candidate.encounter.finished_action_list,
                         restored.active_candidate.encounter.finished_action_list)
        self.assertEqual(session._rng_cursor.state, restored._rng_cursor.state)

    def test_delay_refuses_momentum_dependent_action_without_mutation(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser

        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, view = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, view)
        target = next(row for row in view["entities"] if row["category"] == "being")
        target_id = next(identity for identity, handle in helper.session._view_handles.items()
                         if handle == target["handle"])
        session = helper.session
        candidate = session.active_candidate
        actor = candidate.participants[0].native.being
        strike, *_ = session._melee_strike_preflight(candidate, actor, target_id,
            next(row for row in object.__getattribute__(actor, "__dict__")
                 .get("_arena_perception_ledger").current if row.entity_id == target_id),
            "thrust")
        candidate.encounter.schedule_action(strike)
        status, _ = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        before = (tuple(candidate.encounter.pending_action_list),
                  session._rng_cursor.state,
                  tuple(candidate.encounter._choice_book._paused.items()))
        status, refused = helper.request("/api/generated/delay", {})
        self.assertGreaterEqual(status, 400)
        self.assertIn("cannot be deferred", refused["error"].lower())
        self.assertEqual((tuple(candidate.encounter.pending_action_list),
                          session._rng_cursor.state,
                          tuple(candidate.encounter._choice_book._paused.items())), before)

    def test_observer_equipment_recognition_uses_weapon_group_skill_and_exact_visible_armor_type(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        candidate = helper.session.active_candidate
        observer = candidate.participants[0].native.being
        dictionary = candidate.universe.library.weapon_dictionary
        group = next(name for name, members in dictionary.object_categories.items() if "Dagger" in members)
        weapon_id = candidate.universe.make_weapon("Dagger", "test visible Dagger")
        weapon = candidate.universe.get_object_by_id(weapon_id)
        skills = observer.current.skills.weapon_skills
        before = dict(skills)
        skills.clear()
        self.assertEqual(GeneratedArenaSession._visible_equipment_type(candidate, observer, weapon, "Dagger"), group + " weapon")
        skills[group] = 1
        self.assertEqual(GeneratedArenaSession._visible_equipment_type(candidate, observer, weapon, "Dagger"), "Dagger")
        armor_id = candidate.universe.make_armor("Leather armor", "test visible armor")
        armor = candidate.universe.get_object_by_id(armor_id)
        self.assertEqual(GeneratedArenaSession._visible_equipment_type(candidate, observer, armor, "Leather armor"), "Leather armor")
        skills.clear(); skills.update(before)

    def test_scenario00_attack_selection_and_explicit_movement_coexist(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        status, generated = helper.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "12",
            "height_cells": "10", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "encounter_mode": "player_vs_arena"})
        self.assertEqual(status, 200, generated)
        catalog = {row["action_id"]: row for row in generated["action_catalog"]["entries"]}
        self.assertTrue(catalog["swing-at-being"]["selection_available"])
        target = next(row for row in generated["entities"]
                      if row["category"] == "being" and row["handle"] != generated["player"]["handle"])
        self.assertNotEqual(generated["player"]["position_meters"], target["position_meters"])
        before = (generated["time_seconds"], helper.session._rng_cursor.state,
                  tuple(helper.session.active_candidate.encounter.pending_action_list))
        status, preview = helper.request("/api/generated/action-target-preview",
                                         {"handle": target["handle"]})
        self.assertEqual(status, 200, preview)
        swing = next(row for row in preview["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        self.assertEqual(swing["status"], "available", swing)
        dagger = next(row for row in swing["weapon_options"] if row["type"] == "Dagger")
        self.assertEqual((helper.session.active_candidate.encounter.time,
                          helper.session._rng_cursor.state,
                          tuple(helper.session.active_candidate.encounter.pending_action_list)), before)
        player_cell = generated["player"]["cell"]
        status, moved = helper.request("/api/generated/destination", {
            "column": player_cell["column"] + 1, "row": player_cell["row"],
            "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, moved)
        explicit_plan = helper.session._movement_plan
        self.assertIsNone(explicit_plan.associated_action_id)
        status, scheduled = helper.request("/api/generated/action-program", {
            "components": [{"kind": "melee", "motion": "swing",
                "handle": target["handle"], "weapon_handle": dagger["handle"]}]})
        self.assertEqual(status, 200, scheduled)
        self.assertIs(helper.session._movement_plan, explicit_plan)
        self.assertIsNone(helper.session._movement_plan.associated_action_id)
        self.assertIsNotNone(scheduled.get("melee_action"))
        self.assertEqual(scheduled["melee_action"]["end_time"], 4)
        self.assertIn(f"Swing → {target['name']} in 4s (t=4)",
                      scheduled["player_apparent_activity"]["actions"])
        self.assertEqual(scheduled["time_seconds"], 0)
        self.assertEqual(helper.session._rng_cursor.state, before[1])
        status, advanced = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        status, advanced = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertEqual(advanced["time_seconds"], 2)
        self.assertIn(f"Swing → {target['name']} in 2s (t=4)",
                      advanced["player_apparent_activity"]["actions"])

    def test_scenario00_geometryless_ground_objects_do_not_block_tracked_melee(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, view = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, view)
        target = next(row for row in view["entities"]
                      if row["category"] == "being" and row["handle"] != view["player"]["handle"])
        candidate = helper.session.active_candidate
        from object import ObjectInstance
        player_native = candidate.participants[0].native.being
        opponent_native = next(row.native.being for row in candidate.participants
                               if row.native.being.id != player_native.id)
        rock_definition = candidate.universe.library.object_dictionary.get_object_definition("Rock")
        midpoint = type(player_native.get_position())(*(
            (left + right) / 2 for left, right in zip(
                player_native.get_position().as_tuple(), opponent_native.get_position().as_tuple())))
        geometryless_rocks = [ObjectInstance(rock_definition, f"PT-069 ground Rock {index}")
                              for index in range(3)]
        for rock in geometryless_rocks:
            candidate.universe.add_object(rock)
            candidate.encounter.add_object(rock.id)
        geometryless_rocks[0].set_position(player_native.get_position())
        geometryless_rocks[1].set_position(player_native.get_position())
        geometryless_rocks[2].set_position(midpoint)
        self.assertTrue(all(rock.geometry is None for rock in geometryless_rocks))
        layout = candidate.arena_map.layout
        self.assertEqual(layout.cell_at_position(geometryless_rocks[0].get_position()),
                         layout.cell_at_position(player_native.get_position()))
        self.assertEqual(geometryless_rocks[0].get_position(), geometryless_rocks[1].get_position())
        status, preview = helper.request("/api/generated/action-target-preview", {"handle": target["handle"]})
        self.assertEqual(status, 200, preview)
        swing = next(row for row in preview["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        dagger = next(row for row in swing["weapon_options"] if row["type"] == "Dagger")
        rng_before_acceptance = helper.session._rng_cursor.state
        status, accepted = helper.request("/api/generated/melee-strike", {
            "handle": target["handle"], "motion": "swing", "weapon_handle": dagger["handle"]})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(helper.session._rng_cursor.state, rng_before_acceptance)
        helper.session.choose_destination({"column": target["cell"]["column"],
            "row": target["cell"]["row"] + 1, "rate": "sprint", "facing_policy": "turn"})
        for _ in range(3):
            self.assertEqual(helper.request("/api/generated/advance", {"seconds": 1})[0], 200)
        current = helper.session.public_view()
        observed_target = next(row for row in current["entities"]
            if row["category"] == "being" and row["handle"] == target["handle"])
        helper.session.choose_destination({"column": observed_target["cell"]["column"] - 1,
            "row": observed_target["cell"]["row"], "rate": "sprint", "facing_policy": "turn"})
        status, current = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, current)
        self.assertEqual(current["time_seconds"], 4)
        self.assertNotEqual(current["melee_action"]["outcome"], "uncertain_path")
        self.assertEqual(current["melee_action"]["status"], "completed")
        # Native combat remains authoritative: this test permits a hit, miss,
        # defense, or other adopted outcome and only rejects unsupported path
        # uncertainty from geometryless non-Being Objects.
        actor = candidate.participants[0].native.being
        target_native = next(row.native.being for row in candidate.participants
                             if row.native.being.id != actor.id)
        melee_path = candidate.encounter.melee_physical_path(actor.id, target_native.id)
        self.assertFalse(melee_path.intersections)
        self.assertFalse(melee_path.unmodeled_entity_ids)
        ordinary_path = candidate.encounter.physical_path(actor.id, target_native.id)
        self.assertIn(geometryless_rocks[2].id, ordinary_path.unmodeled_entity_ids)
        # The shared projectile/contact trace remains separately available;
        # this fixture has no explicit ground-loadout Objects to place on the
        # line, and the full projectile regression covers its collision path.
        self.assertTrue(callable(candidate.encounter.physical_path))

    def test_committed_melee_projection_keeps_stable_identity_resources_and_instrument(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, loaded = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, loaded)
        target = next(row for row in loaded["entities"]
                      if row["category"] == "being" and row["handle"] != loaded["player"]["handle"])
        status, preview = helper.request("/api/generated/action-target-preview", {"handle": target["handle"]})
        self.assertEqual(status, 200, preview)
        swing = next(row for row in preview["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        dagger = next(row for row in swing["weapon_options"] if row["type"] == "Dagger")
        status, scheduled = helper.request("/api/generated/action-program", {"components": [{
            "kind": "melee", "motion": "swing", "handle": target["handle"],
            "weapon_handle": dagger["handle"], "strategy": {"attack": 1, "timing": 1}}]})
        self.assertEqual(status, 200, scheduled)
        component = scheduled["action_programs"][0]["components"][0]
        self.assertEqual(component["canonical_action_id"], "swing-at-being")
        self.assertTrue(component["commitment_id"])
        self.assertEqual(component["target_handle"], target["handle"])
        self.assertEqual(component["instrument_handle"], dagger["handle"])
        self.assertEqual(component["instrument_name"], "Dagger")
        self.assertEqual(component["resources"], {"attack": 1, "defense": 0,
            "timing": 1, "extra_damage": 0})
        wire = helper.session.save_native_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(wire)
        restored_component = restored.public_view()["action_programs"][0]["components"][0]
        self.assertEqual(restored_component["commitment_id"], component["commitment_id"])
        self.assertEqual(restored_component["resources"], component["resources"])

    def test_scenario00_strategy_replacement_updates_native_projection_and_approach(self):
        from arena_browser_session import GeneratedArenaSession
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, loaded = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, loaded)
        target = next(row for row in loaded["entities"]
                      if row["category"] == "being" and row["handle"] != loaded["player"]["handle"])
        status, preview = helper.request("/api/generated/action-target-preview", {"handle": target["handle"]})
        self.assertEqual(status, 200, preview)
        swing = next(row for row in preview["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        dagger = next(row for row in swing["weapon_options"] if row["type"] == "Dagger")
        initial_rng = helper.session._rng_cursor.state
        original_time = helper.session.active_candidate.encounter.time
        initial_body = {"components": [{"kind": "melee", "motion": "swing",
            "handle": target["handle"], "weapon_handle": dagger["handle"],
            "strategy": {"attack": 1, "timing": 1}}]}
        status, committed = helper.request("/api/generated/action-program", initial_body)
        self.assertEqual(status, 200, committed)
        first = committed["action_programs"][0]["components"][0]
        self.assertEqual(first["resources"], {"attack": 1, "defense": 0,
            "timing": 1, "extra_damage": 0})
        self.assertEqual(committed["time_seconds"], 0)
        initial_projection = helper.session.public_view()["action_programs"][0]["components"][0]
        self.assertEqual(initial_projection["commitment_id"], first["commitment_id"])
        self.assertEqual(initial_projection["resources"], first["resources"])
        initial_plan = helper.session._movement_plan
        initial_movement_id = initial_plan.associated_action_id if initial_plan else None

        replacement_body = {"components": [{"kind": "melee", "motion": "swing",
            "handle": target["handle"], "weapon_handle": dagger["handle"],
            "strategy": {"attack": 0, "defense": 0, "timing": 0, "extra_damage": 0}}],
            "replace_pending": True}
        status, replacement = helper.request("/api/generated/action-program", replacement_body)
        self.assertEqual(status, 200, replacement)
        second = replacement["action_programs"][0]["components"][0]
        self.assertNotEqual(first["commitment_id"], second["commitment_id"])
        self.assertEqual(second["resources"], {"attack": 0, "defense": 0,
            "timing": 0, "extra_damage": 0})
        self.assertEqual(replacement["time_seconds"], 0)
        self.assertEqual(helper.session.active_candidate.encounter.time, original_time)
        self.assertEqual(helper.session._rng_cursor.state, initial_rng)
        encounter = helper.session.active_candidate.encounter
        self.assertIn(first["commitment_id"], encounter.cancelled_action_list)
        cancelled = helper.session.active_candidate.universe.get_event_by_id(first["commitment_id"])
        self.assertEqual(cancelled.cancellation_reason, "replaced")
        current_plan = helper.session._movement_plan
        self.assertIsNotNone(current_plan)
        self.assertEqual(current_plan.associated_action_id, second["commitment_id"])
        self.assertEqual(initial_movement_id, first["commitment_id"])
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(helper.session.save_native_encounter_bytes())
        restored_program = restored.public_view()["action_programs"][0]["components"][0]
        self.assertEqual(restored_program["commitment_id"], second["commitment_id"])
        self.assertEqual(restored_program["resources"], second["resources"])
        self.assertEqual(restored._movement_plan.associated_action_id, second["commitment_id"])

    def test_scenario00_production_http_routes_load_inspect_and_run_catalog(self):
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, view = helper.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, view)
        self.assertEqual(view["time_seconds"], 0)
        self.assertEqual(len(view["action_catalog"]["entries"]), 65)
        self.assertTrue(view["run_available"])
        self.assertTrue(view["search_available"])
        self.assertTrue(view["listen_available"])
        posture = next(a for a in view["action_catalog"]["entries"]
                       if a["action_id"] == "change-posture")
        self.assertEqual([(choice["value"], choice["label"])
                          for choice in posture["choices"]],
                         [("kneeling", "Kneel"), ("crouching", "Crouch"),
                          ("lying", "Lie down")])
        self.assertEqual({a["action_id"] for a in view["action_catalog"]["entries"]
                          if a["status"] == "available"},
                         {"delay", "run", "dodge", "listen", "search", "drop", "move",
                          "change-facing", "change-posture", "swing-at-being", "thrust-at-being"})
        initial_catalog = {a["action_id"]: a for a in view["action_catalog"]["entries"]}
        for action_id in ("swing-at-being", "thrust-at-being"):
            self.assertEqual(initial_catalog[action_id]["status"], "available")
            self.assertEqual(len(initial_catalog[action_id]["target_options"]), 1)
            self.assertEqual(len(initial_catalog[action_id]["weapon_options"]), 1)
            self.assertIn("currently observed opposing being",
                          initial_catalog[action_id]["reason"].lower())
        target = next(e for e in view["entities"] if e["category"] == "being"
                      and e["handle"] != view["player"]["handle"])
        status, view = helper.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200, view)
        initial = {a["action_id"]: a for a in view["action_catalog"]["entries"]}
        self.assertGreaterEqual(sum(row["status"] == "available" for row in initial.values()), 16)
        self.assertEqual(initial["swing-at-being"]["status"], "available")
        self.assertNotIn("d8", initial["throw"]["reason"].lower())
        self.assertNotIn("represented point", initial["throw"]["reason"].lower())
        self.assertIn("physical flight", initial["throw"]["reason"].lower())
        self.assertTrue(helper.session.active_candidate.encounter.initiated)
        self.assertEqual(helper.session.active_candidate.encounter.time, 0)
        self.assertEqual(initial["drop"]["drop_options"][0]["name"], "Dagger")
        dagger_handle = initial["drop"]["drop_options"][0]["handle"]
        dagger_id = next(key for key, handle in helper.session._view_handles.items()
                         if handle == dagger_handle)
        status, accepted_drop = helper.request("/api/generated/drop", {"handle": dagger_handle})
        self.assertEqual(status, 200, accepted_drop)
        self.assertEqual(helper.session.active_candidate.encounter.time, 0)
        status, after_drop = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, after_drop)
        dagger = helper.session.active_candidate.universe.get_object_by_id(dagger_id)
        self.assertIsNone(dagger.parent_container_id)
        self.assertNotIn(dagger_id, helper.session.active_candidate.participants[0].native.being.possessions)
        status, view = helper.request("/api/generated/run", {})
        self.assertEqual(status, 200, view)
        from activities import RunAction
        actor_id = helper.session.active_candidate.participants[0].native.being.id
        self.assertTrue(any(type(member.action) is RunAction and member.action.actor_id == actor_id
            for record in helper.session.active_candidate.encounter._choice_book._choices.values()
            for member in record.members))
        status, view = helper.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, view)
        status, view = helper.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200, view)
        active = {a["action_id"]: a for a in view["action_catalog"]["entries"]}
        self.assertEqual(active["swing-at-being"]["status"], "unavailable")
        self.assertEqual(active["thrust-at-being"]["status"], "unavailable")
        self.assertIn("held weapon configuration",
                      active["swing-at-being"]["reason"].lower())
        self.assertNotIn("HIDDEN-OBJECTIVE-SENTINEL", json.dumps(view))



if __name__ == "__main__":
    unittest.main()
