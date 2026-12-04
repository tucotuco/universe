"""Fresh shipped-server regression for the delivered owner playtest starts."""
import http.client
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TestPlaytestScenarioDelivery(unittest.TestCase):
    def test_all_delivered_starts_load_and_round_trip_on_fresh_production_server(self):
        manifest_path = ROOT / "docs/reports/U-ACT-FULL-003-phase3-scenario-manifest.json"
        scenario_dir = ROOT / "workspace/encounter-playtest/scenarios"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest), 17)

        command = [sys.executable, "examples/generated_arena_browser.py", "--port", "0",
                   "--ground-loadout-profile",
                   "examples/arena_profiles/action-playtest-ground-kit.json"]
        environment = dict(os.environ)
        environment["PYTHONPATH"] = "../npc-generator"
        server = subprocess.Popen(command, cwd=ROOT, env=environment,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, bufsize=1)
        port = None
        startup = []
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline and server.poll() is None:
                readable, _, _ = select.select([server.stdout], [], [], 0.25)
                if not readable:
                    continue
                line = server.stdout.readline()
                startup.append(line)
                match = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
                if match:
                    port = int(match.group(1))
                    break
            self.assertIsNotNone(port, "production server did not start: " + "".join(startup))

            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
            for row in manifest:
                path = scenario_dir / row["file"]
                self.assertTrue(path.is_file(), f"missing delivered scenario: {row['file']}")
                self.assertEqual(path.stat().st_size, row["archive_bytes"], row["file"])
                self.assertEqual(row["http_generate_save_load"], "PASS", row["file"])
                archive = path.read_bytes()
                connection.request("POST", "/api/generated/load", archive,
                                   {"Content-Type": "application/octet-stream"})
                response = connection.getresponse()
                body = response.read()
                self.assertEqual(response.status, 200,
                                 f"{row['file']} production Load refused: {body[:800]!r}")
                view = json.loads(body)
                self.assertEqual(view.get("time_seconds"), 0, row["file"])
                self.assertEqual(len(view["action_catalog"]["entries"]), 65,
                                 row["file"])
                self.assertTrue(view.get("run_available"), row["file"])
                self.assertTrue(view.get("search_available"), row["file"])
                self.assertTrue(view.get("listen_available"), row["file"])
                self.assertEqual(view.get("action_programs", []), [], row["file"])

                connection.request("GET", "/api/generated/save")
                saved = connection.getresponse()
                roundtrip = saved.read()
                self.assertEqual(saved.status, 200,
                                 f"{row['file']} production Save failed: {roundtrip[:800]!r}")
                self.assertEqual(roundtrip, archive,
                                 f"{row['file']} immediate current-format Save changed the loaded time-zero state, including RNG or pending Actions")
                connection.request("POST", "/api/generated/load", roundtrip,
                                   {"Content-Type": "application/octet-stream"})
                restored = connection.getresponse()
                restored_body = restored.read()
                self.assertEqual(restored.status, 200,
                                 f"{row['file']} current-format round trip failed: "
                                 f"{restored_body[:800]!r}")
                self.assertEqual(json.loads(restored_body).get("time_seconds"), 0,
                                 row["file"])
                self.assertEqual(len(json.loads(restored_body)["action_catalog"]["entries"]),
                                 65, row["file"])
                self.assertTrue(json.loads(restored_body).get("run_available"), row["file"])
                connection.request("GET", "/api/generated/save")
                saved_again = connection.getresponse()
                self.assertEqual(saved_again.status, 200, row["file"])
                self.assertEqual(saved_again.read(), roundtrip,
                                 f"{row['file']} second current-format Save changed state without simulation advancement")
            connection.close()
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
            if server.stdout is not None:
                server.stdout.close()


if __name__ == "__main__":
    unittest.main()
