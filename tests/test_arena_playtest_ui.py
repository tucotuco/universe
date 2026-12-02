"""Focused shipped-JavaScript and production-route checks for PT-002–PT-005."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "examples"), str(ROOT / "tests")]


class TestArenaPlaytestUI(unittest.TestCase):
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
                            "reason": ("Wait for one second. strategy pool not defined; defense allocation 0."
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
                                  "duplicateSuppressed": True, "implicitReplacementSet": True, "fetchCalls": 6})

    @unittest.skipUnless(shutil.which("node"), "Node.js is available for the shipped-interface/native-route integration")
    def test_scenario00_shipped_set_undo_commit_against_live_production_routes(self):
        from arena_web import make_handler
        from test_generated_arena_browser import TestGeneratedArenaBrowser
        helper = TestGeneratedArenaBrowser()
        helper.setUp()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(helper.session))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            _, page = helper.request("/")
            with tempfile.TemporaryDirectory(prefix="arena-live-workflow-") as directory:
                page_path = Path(directory) / "arena.html"
                page_path.write_text(page, encoding="utf-8")
                run = subprocess.run(
                    [shutil.which("node"), str(ROOT / "tests/arena_action_draft_node_harness.js"),
                     str(page_path), f"http://127.0.0.1:{server.server_port}/",
                     str(ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena")],
                    check=False, capture_output=True, text=True, timeout=45)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["liveScenario00"], {
            "loaded": True, "perceivedTarget": "Tobe (Arena)", "targetPreview": True,
            "destinationRetained": True, "undoPreservedOldAction": True,
            "setUsedNativeReplacement": True, "titleBoundary": "in 4s (t=4)",
            "timeAfterSet": 0, "movementAndMeleeResolvedAt": 4,
            "observedMeleeOutcome": "not_facing", "commitSubmitted": True,
            "explicitAwayDestinationRetained": True, "explicitAwayOutcome": "out_of_reach"})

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
                "handle": target["handle"], "strategy": {"attack": 0}}]})
        self.assertEqual(status, 200, accepted)
        plan = helper.session._movement_plan
        self.assertEqual(plan.target_id, target_native.id)
        self.assertIsNotNone(plan.associated_action_id)
        action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members if member.action.id == plan.associated_action_id)
        self.assertEqual(plan.rate, "walk")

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
        self.assertEqual(player.get_position(), first_position)

        for client in (helper, restored_helper):
            self.assertEqual(client.request("/api/generated/advance", {"seconds": 1})[0], 200)
            self.assertEqual(client.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertIn(action.id, candidate.encounter.finished_action_list)
        self.assertIsNone(helper.session._movement_plan)
        self.assertIsNone(restored._movement_plan)
        self.assertEqual(player.get_position(), restored_player.get_position())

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
            "components": [{"kind": "delay", "strategy": {"defense": 0}}],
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
                         ["swing-at-being"]["status"], "unavailable")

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


    def test_delay_rejects_unsupported_positive_pool_without_native_changes(self):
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
        status, refused = helper.request("/api/generated/delay", {"defense": 1})
        self.assertGreaterEqual(status, 400)
        self.assertIn("strategy pool", refused["error"].lower())
        self.assertEqual((encounter.time, helper.session._rng_cursor.state,
                          tuple(encounter.pending_action_list), len(encounter._choice_book._choices)), before)
        status, accepted = helper.request("/api/generated/delay", {"defense": 0})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(encounter.time, 0)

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
                          "change-facing", "change-posture"})
        initial_catalog = {a["action_id"]: a for a in view["action_catalog"]["entries"]}
        for action_id in ("swing-at-being", "thrust-at-being"):
            self.assertEqual(initial_catalog[action_id]["status"], "unavailable")
            self.assertTrue(initial_catalog[action_id]["selection_available"])
            self.assertIn("perceived", initial_catalog[action_id]["reason"].lower())
        target = next(e for e in view["entities"] if e["category"] == "being")
        status, view = helper.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200, view)
        initial = {a["action_id"]: a for a in view["action_catalog"]["entries"]}
        self.assertEqual(sum(row["status"] == "available" for row in initial.values()), 16)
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
        self.assertIn("not currently held", active["swing-at-being"]["reason"].lower())
        self.assertNotIn("HIDDEN-OBJECTIVE-SENTINEL", json.dumps(view))



if __name__ == "__main__":
    unittest.main()
