"""Focused scenario-00 layout and observer naming checks."""
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "examples"), str(ROOT.parent / "npc-generator")]
from arena_browser_session import GeneratedArenaSession, ArenaBrowserRequestError
from arena_web import make_handler

ROCK = [{"source_item_id": "uni006:rock", "category": "object",
         "native_type_key": "Rock", "quantity": 1, "ordinary": True,
         "magical": False, "mechanics": None, "origin": "uni006-fixture.v1"}]


def session():
    return GeneratedArenaSession(root_seed_factory=lambda: 20261107,
                                 ground_item_descriptions=ROCK)


class TestArenaLayoutNames(unittest.TestCase):
    def test_reviewed_scenario00_archives_remain_loadable(self):
        paths = (
            ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena",
            ROOT / "workspace/encounter-playtest/archive/00-free-play-baseline-pre-lan.uarena",
        )
        for path in paths:
            with self.subTest(path=path.name):
                arena = GeneratedArenaSession()
                view = arena.load_encounter_bytes(path.read_bytes())
                self.assertEqual((view["map"]["width_cells"], view["map"]["height_cells"]),
                                 (10, 5))
                restored = GeneratedArenaSession()
                result = restored.load_encounter_bytes(arena.save_encounter_bytes())
                self.assertEqual(result["time_seconds"], view["time_seconds"])
                self.assertEqual(restored._rng_cursor.state, arena._rng_cursor.state)

    def test_native_object_name_and_save(self):
        arena = session()
        view = arena.generate({"starting_experience": "10000", "width_cells": "10",
                               "height_cells": "5", "opponent_strategy": "none"})
        entity = next(e for e in view["entities"] if e["present_state"] == "ground")
        candidate = arena.active_candidate
        obj = candidate.universe.get_object_by_id(candidate.ground_objects[0].native_object_id)
        identity, position, boundary = obj.id, obj.get_position(), candidate.encounter.time
        result = arena.rename_world_object({"handle": entity["handle"], "name": "River stone"})
        self.assertEqual((obj.id, obj.name, obj.get_position(), candidate.encounter.time),
                         (identity, "River stone", position, boundary))
        self.assertEqual(result["time_seconds"], boundary)
        restored = GeneratedArenaSession()
        restored.load_encounter_bytes(arena.save_encounter_bytes())
        self.assertEqual(restored.active_candidate.universe.get_object_by_id(identity).name,
                         "River stone")
        with self.assertRaises(ArenaBrowserRequestError):
            arena.rename_world_object({"handle": "missing", "name": "Invalid"})
        with self.assertRaises(ArenaBrowserRequestError):
            arena.rename_world_object({"handle": entity["handle"], "name": " "})

    @unittest.skipUnless(shutil.which("node") and (os.environ.get("CHROME_BINARY") or
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome").is_file()),
        "Chrome and Node required")
    def test_generated_browser_layout_names_and_lan(self):
        single = session()
        single.generate({"starting_experience": "10000", "width_cells": "10",
                         "height_cells": "5", "opponent_strategy": "none"})
        servers = [ThreadingHTTPServer(("127.0.0.1", 0), make_handler(s))
                   for s in (single, session())]
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in servers]
        for thread in threads:
            thread.start()
        try:
            urls = [f"http://127.0.0.1:{s.server_port}/" for s in servers]
            env = dict(os.environ, ARENA_TEST_URL=urls[0], ARENA_LAN_URL=urls[1])
            run = subprocess.run([shutil.which("node"), str(ROOT / "tests/arena_layout_names_browser.mjs")],
                                 cwd=ROOT, env=env, capture_output=True, text=True, timeout=90)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        finally:
            for server in servers:
                server.shutdown()
                server.server_close()
            for thread in threads:
                thread.join(timeout=5)
