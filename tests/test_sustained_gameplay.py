"""Regression gate for sustained production-route progression and t=63 recovery."""
import http.client
import json
from pathlib import Path
import statistics
import threading
import time
import unittest

from http.server import ThreadingHTTPServer
from arena_browser_session import GeneratedArenaSession
from arena_web import make_handler

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena"


class SustainedProductionProgression(unittest.TestCase):
    def _server(self):
        session = GeneratedArenaSession()
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(session))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        return server, worker, http.client.HTTPConnection(
            "127.0.0.1", server.server_port, timeout=120), session

    @staticmethod
    def _request(connection, method, path, body=None):
        headers = {}
        if isinstance(body, bytes):
            headers["Content-Type"] = "application/octet-stream"
        elif body is not None:
            body = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        payload = response.read()
        if response.status >= 400:
            raise AssertionError(f"{method} {path} returned {response.status}: {payload[:700]!r}")
        return payload if path.endswith("/save") else json.loads(payload)

    def test_each_new_view_boundary_uses_shared_incremental_receipt_inspection(self):
        from unittest.mock import patch
        import encounter_inspection

        session = GeneratedArenaSession(root_seed_factory=lambda: 14)
        session.generate({"starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "root_seed": "14", "equipment_mode": "equipped",
            "opponent_strategy": "attack_only", "encounter_mode": "player_vs_arena",
            "size_categories": {"player": None, "opponent": None}})
        for expected in range(1, 5):
            session.choose_run()
            view = session.advance_one_second()
            self.assertEqual(view["time_seconds"], expected)
        # A known cache boundary must extend with the already adopted
        # incremental receipt inspector. Current opponent Action projection
        # and Observation History then share those authenticated receipts.
        session.choose_run()
        with patch.object(encounter_inspection, "inspect_encounter",
                          wraps=encounter_inspection.inspect_encounter) as full, \
             patch.object(encounter_inspection, "inspect_committed_boundary_actions",
                          wraps=encounter_inspection.inspect_committed_boundary_actions) as boundary:
            view = session.advance_one_second()
        self.assertEqual(view["time_seconds"], 5)
        self.assertEqual(full.call_count, 0)
        self.assertEqual(boundary.call_count, 1)

    def test_scenario00_advances_through_120_seconds_and_branches_deterministically(self):
        started = time.perf_counter()
        server_a, worker_a, a, session_a = self._server()
        server_b = worker_b = b = session_b = None
        try:
            generated = self._request(a, "POST", "/api/generated/generate", {
                "starting_experience": "10000", "width_cells": "10",
                "height_cells": "5", "root_seed": "14",
                "equipment_mode": "equipped", "opponent_strategy": "attack_only",
                "encounter_mode": "player_vs_arena",
                "size_categories": {"player": None, "opponent": None}})
            self.assertEqual(generated["time_seconds"], 0)
            archive = self._request(a, "GET", "/api/generated/save")
            view = self._request(a, "POST", "/api/generated/load", archive)
            self.assertEqual(view["time_seconds"], 0)
            self.assertEqual(len(view["action_catalog"]["entries"]), 65)
            self.assertIsNotNone(view.get("player"))
            step_seconds = []
            step_boundaries = []
            step_payload_bytes = []
            step_history_rows = []

            def record_step(boundary, result, elapsed):
                step_seconds.append(elapsed)
                step_boundaries.append(boundary)
                step_payload_bytes.append(len(json.dumps(result).encode("utf-8")))
                step_history_rows.append(len(result.get("observation_history", [])))

            def run_and_advance(connection, boundary):
                self._request(connection, "POST", "/api/generated/run", {})
                before = time.perf_counter()
                result = self._request(connection, "POST", "/api/generated/advance", {"seconds": 1})
                record_step(boundary, result, time.perf_counter() - before)
                return result

            for expected in range(1, 64):
                view = run_and_advance(a, expected)
                self.assertEqual(view["time_seconds"], expected,
                    f"progression stopped at boundary {expected - 1}")
                if expected == 62:
                    checkpoint62 = self._request(a, "GET", "/api/generated/save")
                    restored62 = self._request(a, "POST", "/api/generated/load", checkpoint62)
                    self.assertEqual(restored62["time_seconds"], 62)
                    self.assertEqual(self._request(a, "GET", "/api/generated/save"), checkpoint62)

            # Keep one exact accepted Action identity pending across the branch.
            # Two independently restored sessions then settle the same receipt.
            self._request(a, "POST", "/api/generated/run", {})
            checkpoint63 = self._request(a, "GET", "/api/generated/save")
            view63 = self._request(a, "POST", "/api/generated/load", checkpoint63)
            self.assertEqual(view63["time_seconds"], 63)
            server_b, worker_b, b, session_b = self._server()
            branch = self._request(b, "POST", "/api/generated/load", checkpoint63)
            self.assertEqual(branch["time_seconds"], 63)
            before64 = time.perf_counter()
            left64 = self._request(a, "POST", "/api/generated/advance", {"seconds": 1})
            elapsed64 = time.perf_counter() - before64
            record_step(64, left64, elapsed64)
            right64 = self._request(b, "POST", "/api/generated/advance", {"seconds": 1})
            self.assertEqual((left64["time_seconds"], right64["time_seconds"]), (64, 64))
            left_save = self._request(a, "GET", "/api/generated/save")
            right_save = self._request(b, "GET", "/api/generated/save")
            self.assertEqual(left_save, right_save,
                "deterministic continuation after restoring pending Action at t=63 diverged")
            self.assertEqual(self._request(a, "POST", "/api/generated/load", left_save)["time_seconds"], 64)

            for expected in range(65, 121):
                view = run_and_advance(a, expected)
                self.assertEqual(view["time_seconds"], expected,
                    f"progression stopped at boundary {expected - 1}")

            final_a = self._request(a, "GET", "/api/generated/state")
            self.assertEqual(final_a["time_seconds"], 120)
            self.assertGreater(len(final_a.get("observation_history", [])), 0)
            outcome_rows = [row for row in final_a["observation_history"]
                            if row.get("kind") == "action_outcome"]
            self.assertTrue(outcome_rows,
                "sustained fixture must retain resolved native Action evidence")
            from encounter_inspection import inspect_encounter
            inspection = inspect_encounter(session_a.active_candidate.encounter)
            combat_receipts = []
            for action_id, receipt in inspection.actions.items():
                action = session_a.active_candidate.universe.get_event_by_id(action_id)
                if (action is not None and action.actor_id != session_a.active_candidate
                        .participants[0].native.being.id
                        and action.event_type in ("swing", "thrust", "coup de grace")):
                    combat_receipts.append((receipt.resolved_boundary,
                        action.event_type, receipt.facts.outcome))
            self.assertGreaterEqual(len(combat_receipts), 3,
                "the 120-second fixture must resolve repeated native opponent combat")
            self.assertLessEqual(len(step_seconds), 180)
            windows = {}
            for name, low, high in (("early_1_10", 1, 10),
                                    ("boundary_62_65", 62, 65),
                                    ("late_110_120", 110, 120)):
                indices = [index for index, second in enumerate(step_boundaries)
                           if low <= second <= high]
                windows[name] = {
                    "steps": len(indices),
                    "median_seconds": statistics.median(
                        step_seconds[index] for index in indices),
                    "max_seconds": max(step_seconds[index] for index in indices),
                    "max_response_bytes": max(
                        step_payload_bytes[index] for index in indices),
                    "max_history_rows": max(
                        step_history_rows[index] for index in indices),
                }
            self.test_metrics = {
                "steps": len(step_seconds) + 1, "elapsed_seconds": time.perf_counter() - started,
                "median_step_seconds": statistics.median(step_seconds),
                "max_step_seconds": max(step_seconds), "final_time": final_a["time_seconds"],
                "outcome_rows": len(outcome_rows), "history_rows": len(final_a["observation_history"]),
                "response_bytes": max(step_payload_bytes), "windows": windows,
                "native_opponent_combat_receipts": combat_receipts}
            print("SUSTAINED_METRICS " + json.dumps(self.test_metrics, sort_keys=True))
        finally:
            for connection in (a, b):
                if connection is not None:
                    connection.close()
            for server, worker in ((server_a, worker_a), (server_b, worker_b)):
                if server is not None:
                    server.shutdown()
                    server.server_close()
                    worker.join(timeout=5)
