"""Focused shipped-JavaScript and production-route checks for PT-002–PT-005."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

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
            entries.append({"action_id": action_id, "name": name,
                            "display_name": name, "group": group,
                            "status": "available" if action_id in {"delay", "run", "move", "swing-at-being", "thrust-at-being"} else "unavailable", "reason": "fixture reason",
                            "target_type": "being" if action_id.endswith("being") else None})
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
        self.assertEqual(result["categoryCount"], 10)
        self.assertEqual(result["canonicalRows"], 65)
        self.assertTrue(result["tooltipRemoved"])
        self.assertTrue(result["clickPreserved"])
        self.assertEqual(result["dropTarget"], "held-rock")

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
        self.assertEqual(scheduled["player_apparent_activity"]["actions"], ["Run"])
        self.assertNotIn("target", scheduled["player_apparent_activity"])
        self.assertNotIn("seconds_remaining", scheduled["player_apparent_activity"])
        self.assertNotIn("movement_category", scheduled["player_apparent_activity"])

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
