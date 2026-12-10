"""End-to-end native Dagger strike coverage for the generated Arena."""

import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "examples")]

from arena_browser_session import GeneratedArenaSession
from action import Action
from action_calculations import melee_hex_path_status
from arena_hex_map import ArenaHexLayout, HexAddress
from arena_web import make_handler
from melee_combat import MeleeStrike, effective_melee_reach_meters
from spatial.state import CartesianPosition
from spatial.visibility import PhysicalPathResult


class TestArenaMeleeAttack(unittest.TestCase):
    def setUp(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)

    def request(self, path, payload=None):
        handler = object.__new__(make_handler(self.session))
        handler.path = path
        handler.server = type("Server", (), {"server_port": 8000})()
        handler.wfile = io.BytesIO()
        body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        handler.rfile = io.BytesIO(body)
        handler.headers = {"Content-Length": str(len(body)),
                           "Content-Type": "application/json"}
        result = {}
        handler._send = lambda status, value, content_type="application/json; charset=utf-8": result.update(
            status=status, body=value, content_type=content_type)
        (handler.do_GET if payload is None else handler.do_POST)()
        value = result["body"]
        if result["content_type"].startswith("application/json"):
            value = json.loads(json.dumps(value) if type(value) is not str else value)
        return result["status"], value

    def generate(self, *, equipment_mode="equipped", size_categories=None,
                 opponent_strategy=None):
        payload = {
            "starting_experience": "10000", "width_cells": "10",
            "height_cells": "5", "equipment_mode": equipment_mode}
        if size_categories is not None:
            payload["size_categories"] = size_categories
        if opponent_strategy is not None:
            payload["opponent_strategy"] = opponent_strategy
        status, view = self.request("/api/generated/generate", payload)
        self.assertEqual(status, 200, view)
        return view

    def test_scenario00_attack_dc_is_native_configurable_and_persisted(self):
        view = self.generate(opponent_strategy="none")
        self.assertEqual(view["attack_dc"], 15)
        status, changed = self.request("/api/generated/attack-dc", {"value": 0})
        self.assertEqual(status, 200, changed)
        self.assertEqual(changed["attack_dc"], 0)
        saved = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 20261108)
        restored.load_encounter_bytes(saved)
        self.assertEqual(restored.public_view()["attack_dc"], 0)
        for payload in ({"value": True}, {"value": -1}, {"value": 31}, {"value": 1.5}):
            status, refusal = self.request("/api/generated/attack-dc", payload)
            self.assertEqual(status, 409, refusal)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, _view = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        status, refusal = self.request("/api/generated/attack-dc", {"value": 15})
        self.assertEqual(status, 409, refusal)
        self.assertEqual(self.session.public_view()["attack_dc"], 0)

    def move_to_target_neighbor(self, view):
        candidate = self.session.active_candidate
        player, target = (p.native.being for p in candidate.participants)
        player_cell = candidate.arena_map.layout.cell_at_position(player.get_position())
        target_cell = candidate.arena_map.layout.cell_at_position(target.get_position())
        footprint = set(candidate.arena_map.layout.addresses())
        destination = min(
            (cell for cell in candidate.arena_map.layout.neighbors(target_cell)
             if cell != player_cell and cell in footprint),
            key=lambda cell: math.dist(
                candidate.arena_map.layout.center_position(cell, z=player.get_position().z).as_tuple(),
                player.get_position().as_tuple()))
        status, view = self.request("/api/generated/destination", {
            "column": destination.column, "row": destination.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        for _ in range(100):
            if view["movement_plan"] is None:
                break
            status, view = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, view)
        self.assertIsNone(view["movement_plan"])
        distance = candidate.encounter.distance_between_beings(player.id, target.id)
        provenance = candidate.initial_equipment_provenance[0]
        unit = next(row for row in provenance["specification"]["equipment"]["units"]
                    if row.get("category") == "weapon")
        weapon_id = provenance["object_ids"][unit["equipment_id"]]
        weapon = candidate.universe.get_object_by_id(weapon_id)
        reach = effective_melee_reach_meters(player.current, weapon.current)
        self.assertLessEqual(distance, reach)
        target_row = next(row for row in view["entities"]
                          if row["category"] == "being"
                          and row["name"] != view["player"]["name"])
        return view, target_row, weapon_id, distance, reach

    def schedule_thrust(self):
        view = self.generate()
        view, target, weapon_id, distance, reach = self.move_to_target_neighbor(view)
        status, view = self.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200)
        entry = next(row for row in view["action_catalog"]["entries"]
                     if row["name"] == "thrust at being")
        self.assertEqual(entry["status"], "available", entry["reason"])
        self.assertEqual(entry["duration_seconds"], 4)
        self.assertIn("held weapon", entry["reason"])
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": target["handle"], "motion": "thrust"})
        self.assertEqual(status, 200, accepted)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        action = self.session._player_melee_action(candidate, player)
        self.assertIs(type(action), MeleeStrike)
        self.assertEqual((action.actor_id, action.target_id, action.instrument_id),
                         (player.id, candidate.participants[1].native.being.id, weapon_id))
        return accepted, target, action, weapon_id, distance, reach

    def test_generated_charge_selector_schedules_native_charge_without_exposing_ids(self):
        view = self.generate(opponent_strategy="none")
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        view = self.session.public_view()
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        target_id = candidate.participants[1].native.being.id
        provenance = candidate.initial_equipment_provenance[0]
        unit = next(row for row in provenance["specification"]["equipment"]["units"]
                    if row.get("category") == "weapon")
        weapon_id = provenance["object_ids"][unit["equipment_id"]]
        target = next(row for row in view["entities"]
                      if row["category"] == "being" and row["name"] != view["player"]["name"])
        status, inspected = self.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200, inspected)
        charge = next(row for row in inspected["action_catalog"]["entries"]
                      if row["name"] == "Charge")
        self.assertEqual(charge["status"], "available", charge["reason"])
        self.assertTrue(charge["charge"])
        self.assertEqual(charge["motion"], "thrust")
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": target["handle"], "motion": "thrust", "charge": True})
        self.assertEqual(status, 200, accepted)
        action = self.session._player_melee_action(candidate, player)
        self.assertIs(type(action), MeleeStrike)
        self.assertTrue(action.charge)
        self.assertEqual((action.actor_id, action.target_id, action.instrument_id),
                         (player.id, target_id, weapon_id))
        restored = GeneratedArenaSession()
        loaded_view = restored.load_encounter_bytes(self.session.save_encounter_bytes())
        loaded_action = restored._player_melee_action(
            restored.active_candidate,
            restored.active_candidate.participants[0].native.being)
        self.assertTrue(loaded_action.charge)
        self.assertEqual(loaded_action.id, action.id)
        self.assertEqual(loaded_view["melee_action"]["status"], "executing")
        self.assertEqual(accepted["melee_action"]["status"], "executing")
        self.assertNotIn(player.id, json.dumps(charge))
        self.assertNotIn(target_id, json.dumps(charge))
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('action.name===\'Charge\'', page)
        self.assertIn("action.name==='Charge'", page)
        self.assertIn('a.name==="Charge"', page)
        self.assertIn("b.charge?'charge':'melee'", page)

    def test_generated_arena_charge_that_stops_at_its_boundary_fails_for_insufficient_speed(self):
        import json
        empty_profile = json.loads((ROOT / "tests/fixtures/arena/empty.json").read_text())
        # Under the current public Generator, this authored path reaches the
        # target cell at the same boundary as the Charge. The legal movement
        # Action stops there; it does not leave a moving Charge at impact.
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 14,
            ground_loadout_profile=empty_profile)
        status, view = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200, view)
        candidate = self.session.active_candidate
        player, target = (part.native.being for part in candidate.participants)
        target_cell = candidate.arena_map.layout.cell_at_position(target.get_position())
        player_cell = candidate.arena_map.layout.cell_at_position(player.get_position())
        legal_neighbors = [cell for cell in candidate.arena_map.layout.neighbors(target_cell)
                           if cell != player_cell and candidate.arena_map.layout.contains(cell)]
        approach = min(legal_neighbors, key=lambda cell: math.dist(
            candidate.arena_map.layout.center_position(cell, z=player.get_position().z).as_tuple(),
            player.get_position().as_tuple()))
        target_row = next(row for row in view["entities"]
                          if row["category"] == "being" and row["name"] != view["player"]["name"])
        status, inspected = self.request("/api/generated/inspect", {
            "handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        charge = next(row for row in inspected["action_catalog"]["entries"]
                      if row["name"] == "Charge")
        self.assertEqual(charge["status"], "available", charge["reason"])
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": target_row["handle"], "motion": "thrust", "charge": True})
        self.assertEqual(status, 200, accepted)
        action = self.session._player_melee_action(candidate, player)
        self.assertTrue(action.charge)
        status, view = self.request("/api/generated/destination", {
            "column": approach.column, "row": approach.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200, view)
        for _ in range(4):
            status, result = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, result)
        self.assertEqual(result["melee_action"]["status"], "completed")
        facts = candidate.encounter.inspect_committed(4).action(action.id).facts
        self.assertEqual(result["melee_action"]["outcome"], "insufficient_charge_speed")
        self.assertNotIn("relative_charge_speed_yd_s", dict(facts.metadata),
            "a movement plan that has stopped at the impact boundary cannot supply Charge speed")

    def test_generated_charge_overrun_continuation_restores_position_effect_in_fresh_processes(self):
        import json
        empty_profile = json.loads((ROOT / "tests/fixtures/arena/empty.json").read_text())
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 12,
            ground_loadout_profile=empty_profile)
        status, view = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "100", "height_cells": "100",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200, view)
        candidate = self.session.active_candidate
        player, target = (part.native.being for part in candidate.participants)
        from arena_hex_map import HexAddress
        # The prior generated-coordinate fixture selected movement plans that
        # ended before impact or crossed the target between boundaries. Use
        # authored, in-bounds cells on a single hex lane and keep the target
        # just within Reach when the four-second Charge resolves.
        start_cell = HexAddress(50, 20)
        target_cell = HexAddress(50, 48)
        approach = HexAddress(50, 99)
        start_position = candidate.arena_map.layout.center_position(start_cell)
        target_position = candidate.arena_map.layout.center_position(target_cell)
        player.set_position(start_position)
        target.set_position(target_position)
        player.set_hex_facing(0)
        # The authored charge fixture needs a native sprint speed above the
        # adopted 4 yd/s minimum; this ordinary Run skill is explicit test data.
        player.set_skill_level(
            candidate.universe.get_skill_dictionary(), "run", 4)
        player.set_ability("FIT", 12)
        player_position = player.get_position().as_tuple()
        destination_position = candidate.arena_map.layout.center_position(approach)
        target_row = next(row for row in view["entities"]
                          if row["category"] == "being" and row["name"] != view["player"]["name"])
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": target_row["handle"], "motion": "thrust", "charge": True})
        self.assertEqual(status, 200, accepted)
        action = self.session._player_melee_action(candidate, player)
        self.assertTrue(action.charge)
        self.request("/api/generated/destination", {
            "column": approach.column, "row": approach.row,
            "rate": "sprint", "facing_policy": "turn"})
        movement_positions = []
        for _ in range(4):
            status, result = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, result)
            movement_positions.append((player.get_position().as_tuple(),
                                       math.dist(player.get_position().as_tuple(),
                                                 target.get_position().as_tuple())))
        self.assertEqual(result["melee_action"]["outcome"], "normal",
            (result["melee_action"], action, player.get_skill_level("run"),
             candidate.encounter.inspect_committed(candidate.encounter.time)
             .action(action.id).facts.metadata, start_position.as_tuple(),
             destination_position.as_tuple(), movement_positions))
        from action_evaluation import capture_snapshot, _charge_overrun_destination
        probe = Action(candidate.universe, candidate.encounter.time,
            candidate.encounter.time + 4, "overrun", player.id, target.id, None)
        probe.charge_continuation_source_id = action.id
        probe_snapshot = capture_snapshot(candidate.encounter,
            candidate.encounter.last_processed_boundary + 1, _decision_preflight=True)
        from arena_hex_map import layout_from_encounter_map
        probe_layout = layout_from_encounter_map(probe_snapshot.encounter_map)
        target_cell = probe_layout.cell_at_position(target.get_position())
        self.assertIsNotNone(_charge_overrun_destination(probe_snapshot, probe),
            (player.get_position(), target.get_position(),
             player.__dict__.get("hex_facing"), probe_snapshot.moving_ids,
             target_cell, probe_layout.neighbors(target_cell)))
        status, inspected = self.request("/api/generated/inspect", {
            "handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        overrun = next(row for row in inspected["action_catalog"]["entries"]
                       if row.get("event_type") == "overrun")
        self.assertEqual(overrun["status"], "available", overrun["reason"])
        self.assertEqual(overrun["duration_seconds"], 6)
        start_cell = candidate.arena_map.layout.cell_at_position(target.get_position())
        before_position = target.get_position()
        status, accepted = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "overrun"})
        self.assertEqual(status, 200, accepted)
        overrun_choice = next(choice
            for choice in candidate.encounter._choice_book._choices.values()
            for member in choice.members
            if member.action.event_type == "overrun"
            and member.action.actor_id == player.id
            and member.action.target_id == target.id)
        self.assertEqual(overrun_choice.prepared[0].end_time-
                         overrun_choice.prepared[0].start_time, 6)
        self.assertEqual(accepted["grappling_action"]["seconds_remaining"], 6)
        with tempfile.TemporaryDirectory() as directory:
            pending_path = Path(directory) / "charge-overrun-pending.json"
            completed_path = Path(directory) / "charge-overrun-completed.json"
            pending_path.write_bytes(self.session.save_encounter_bytes())
            code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 19); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "from action_evaluation import _ProvisionalRandom; "
                "values=iter((6,6,6,1,1,1)); "
                "_ProvisionalRandom.roll=lambda self,dice: next(values); "
                "[s.advance_one_second() for _ in range(6)]; "
                "c=s.active_candidate; t=c.participants[1].native.being; v=s.public_view(); "
                "print(json.dumps({'time':v['time_seconds'],'status':v['grappling_action']['status'], "
                "'outcome':v['grappling_action']['outcome'],'posture':t.get_posture(), "
                "'position':t.get_position().as_tuple()})); "
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes())"
            )
            env = dict(os.environ, PYTHONPATH=os.pathsep.join((
                str(ROOT / "src"), str(ROOT / "examples"),
                os.environ.get("PYTHONPATH", ""))))
            completed = subprocess.run([sys.executable, "-B", "-c", code,
                str(pending_path), str(completed_path)], cwd=ROOT, env=env,
                check=False, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            restored_result = json.loads(completed.stdout)
            self.assertEqual((restored_result["status"], restored_result["outcome"],
                              restored_result["posture"]), ("completed", "success", "lying"))
            self.assertNotEqual(candidate.arena_map.layout.cell_at_position(before_position),
                                candidate.arena_map.layout.cell_at_position(
                                    type(before_position)(*restored_result["position"])))
            final_restore = GeneratedArenaSession()
            final_view = final_restore.load_encounter_bytes(completed_path.read_bytes())
            self.assertEqual(final_view["grappling_action"]["outcome"], "success")
            self.assertEqual(final_restore.active_candidate.participants[1].native.being.get_posture(),
                             "lying")

    def test_native_strike_browser_route_and_pending_completed_save_load(self):
        accepted, target, action, weapon_id, distance, reach = self.schedule_thrust()
        self.assertEqual(accepted["melee_action"]["status"], "executing")
        self.assertEqual(accepted["melee_action"]["duration_seconds"], 4)
        source = self.session
        saved_pending = source.save_encounter_bytes()
        restored = GeneratedArenaSession()
        with mock.patch("npcgen.api.generate",
                        side_effect=AssertionError("Load must not regenerate")):
            loaded = restored.load_encounter_bytes(saved_pending)
        self.assertEqual(loaded["melee_action"]["status"], "executing")
        self.assertEqual(loaded["melee_action"]["seconds_remaining"], 4)
        loaded_candidate = restored.active_candidate
        loaded_action = restored._player_melee_action(
            loaded_candidate, loaded_candidate.participants[0].native.being)
        self.assertEqual(loaded_action.id, action.id)
        self.assertEqual(loaded_action.instrument_id, weapon_id)
        self.assertTrue(loaded["advance_available"])
        for index in range(4):
            source_view = source.advance_one_second()
            loaded_view = restored.advance_one_second()
            self.assertEqual(source_view["time_seconds"], loaded_view["time_seconds"])
            if index < 3:
                self.assertEqual(loaded_view["melee_action"]["status"], "executing")
                self.assertEqual(loaded_view["melee_action"]["seconds_remaining"], 3 - index)
        source_result = source.public_view()["melee_action"]
        loaded_result = restored.public_view()["melee_action"]
        self.assertEqual(source_result["status"], "completed")
        self.assertEqual(loaded_result, source_result)
        self.assertAlmostEqual(source_result["impact_distance_meters"], distance)
        self.assertEqual(source._rng_cursor.state, restored._rng_cursor.state)
        self.assertEqual(source.active_candidate.participants[0].native.being.get_hit_points(),
                         restored.active_candidate.participants[0].native.being.get_hit_points())
        loaded_player = loaded_candidate.participants[0].native.being
        loaded_weapon = loaded_candidate.universe.get_object_by_id(weapon_id)
        self.assertIn(weapon_id, loaded_player.armed_with(loaded_candidate.universe).values())
        self.assertEqual(loaded_weapon.parent_container_id, loaded_player.id)
        completed_wire = restored.save_encounter_bytes()
        completed_restore = GeneratedArenaSession()
        completed = completed_restore.load_encounter_bytes(completed_wire)
        self.assertEqual(completed["melee_action"], source_result)
        self.assertNotIn(loaded_player.id, json.dumps(completed["character"]))
        self.assertNotIn(weapon_id, json.dumps(completed))

    @unittest.skipUnless(sys.platform == "darwin" and __import__("shutil").which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_shipped_javascript_action_selector_submits_visible_native_target(self):
        import shutil
        import subprocess
        import tempfile

        view = self.generate(opponent_strategy="none")
        view, target, _, _, _ = self.move_to_target_neighbor(view)
        status, view = self.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200)
        _, page = self.request("/")
        with tempfile.TemporaryDirectory(prefix="arena-melee-js-") as temp:
            temp = Path(temp)
            page_path, state_path = temp / "page.html", temp / "view.json"
            cell_path, refusal_path = temp / "cell.json", temp / "refusal.json"
            page_path.write_text(page, encoding="utf-8")
            state_path.write_text(json.dumps(view), encoding="utf-8")
            cell_path.write_text("{}", encoding="utf-8")
            refusal_path.write_text("null", encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            run = subprocess.run([
                shutil.which("swift"), "-module-cache-path", str(module_cache),
                str(ROOT / "tests" / "arena_browser_js_harness.swift"),
                str(page_path), str(state_path), str(cell_path), str(state_path),
                str(refusal_path), "false", "melee-only"],
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        strike = next(call for call in result["calls"]
                      if call["path"] == "/api/generated/action-program")
        thrust = next(row for row in view["action_catalog"]["entries"]
                      if row["name"] == "thrust at being")
        component = strike["body"]["components"][0]
        self.assertEqual((component["kind"], component["handle"], component["motion"],
                          component["weapon_handle"]),
                         ("melee", target["handle"], "thrust",
                          thrust["weapon_options"][0]["handle"]))
        self.assertNotIn("native_id", component)
        self.assertEqual(result["time"], view["time_seconds"] + 4)
        self.assertEqual(result["melee_action"]["status"], "completed")
        self.assertEqual(result["melee_action"]["outcome"], "normal")
        self.assertIn("normal after 4 seconds.", result["actionResult"])

    def test_single_hex_melee_reach_remains_center_to_center(self):
        layout = ArenaHexLayout.rectangle(5, 5)
        target = layout.center_position(HexAddress(2, 2))
        rightmost = max(point[0] for point in layout.vertex_offsets_meters)
        attacker = CartesianPosition(target.x + 0.1, target.y, target.z)
        path = PhysicalPathResult(attacker, target, (), ())
        status, distance = melee_hex_path_status(attacker, target, 0.2, path, layout, 9)
        self.assertEqual(status, "in_reach")
        self.assertAlmostEqual(distance, 0.1)
        self.assertEqual(melee_hex_path_status(attacker, target, 0.2,
            PhysicalPathResult(attacker, target, (object(),), ()), layout, 9)[0], "blocked")
        self.assertEqual(melee_hex_path_status(attacker, target, 0.2,
            PhysicalPathResult(attacker, target, (), ("unmodeled-ground-object",)),
            layout, 9)[0], "uncertain_path")

        outside = CartesianPosition(target.x + rightmost + 0.1, target.y, target.z)
        status, distance = melee_hex_path_status(outside, target, 0.2,
            PhysicalPathResult(outside, target, (), ()), layout, 9)
        self.assertEqual(status, "out_of_reach")
        self.assertAlmostEqual(distance, rightmost + 0.1)

        tangent = CartesianPosition(target.x + 0.2, target.y, target.z)
        tangent_path = PhysicalPathResult(tangent, target, (), ())
        # Use the representable measured distance as the equality threshold;
        # adding 0.2 to a large world coordinate does not encode exactly 0.2.
        tangent_reach = math.dist(tangent.as_tuple(), target.as_tuple())
        status, _ = melee_hex_path_status(tangent, target, tangent_reach, tangent_path, layout, 9)
        self.assertEqual(status, "in_reach")  # Adopted center-distance equality is reachable.
        inward = CartesianPosition(math.nextafter(tangent.x, target.x),
                                   target.y, target.z)
        inward_path = PhysicalPathResult(inward, target, (), ())
        status, _ = melee_hex_path_status(inward, target, tangent_reach, inward_path, layout, 9)
        self.assertEqual(status, "in_reach")
        self.assertEqual(melee_hex_path_status(attacker, target, 0.2, path,
                                                layout, 3)[0], "not_facing")

        same_cell = CartesianPosition(target.x + 0.1, target.y, target.z)
        same_cell_path = PhysicalPathResult(same_cell, target, (), ())
        self.assertEqual(melee_hex_path_status(same_cell, target, 0.01,
                                                same_cell_path, layout, 9)[0], "out_of_reach")

        address = HexAddress(2, 2)
        neighbor = next(row for row in layout.neighbors(address) if layout.contains(row))
        a, b = layout.center_position(address), layout.center_position(neighbor)
        edge = CartesianPosition((a.x + b.x) / 2, (a.y + b.y) / 2, 0)
        expected = min(address, neighbor)
        self.assertEqual(layout.cell_at_position(edge), expected)
        self.assertEqual(layout.cell_at_position(edge), layout.cell_at_position(edge))

    def test_generated_geometryless_target_resolves_and_unobserved_target_is_refused(self):
        view = self.generate()
        candidate = self.session.active_candidate
        player, target = (p.native.being for p in candidate.participants)
        self.assertIsNone(target.geometry)
        row = next(row for row in view["entities"] if row["category"] == "being"
                   and row["name"] != view["player"]["name"])
        self.request("/api/generated/run", {})
        self.request("/api/generated/advance", {"seconds": 1})
        candidate.encounter.awareness[player.id].discard(target.id)
        status, refusal = self.request("/api/generated/melee-strike", {
            "handle": row["handle"], "motion": "thrust"})
        self.assertEqual(status, 409)
        self.assertNotIn(target.id, json.dumps(refusal))
        self.assertIn("aware participating Being", refusal["error"])

    def test_distant_strike_uses_post_movement_hex_at_impact(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261100)
        view = self.session.generate({"starting_experience": "10000",
            "width_cells": "5", "height_cells": "5", "root_seed": "20261100",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        candidate = self.session.active_candidate
        player, target = (p.native.being for p in candidate.participants)
        target_hp_before = target.get_hit_points()
        weapon_id = self.session._initial_ready_dagger_id(candidate, player)
        weapon = candidate.universe.get_object_by_id(weapon_id)
        reach = effective_melee_reach_meters(player.current, weapon.current)
        initial_distance = candidate.encounter.distance_between_beings(player.id, target.id)
        self.assertGreater(initial_distance, reach + candidate.arena_map.layout.side_length_meters)

        self.request("/api/generated/run", {})
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        view = self.session.public_view()
        row = next(row for row in view["entities"] if row["category"] == "being"
                   and row["name"] != view["player"]["name"])
        self.request("/api/generated/inspect", {"handle": row["handle"]})
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": row["handle"], "motion": "thrust"})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["melee_action"]["status"], "executing")

        layout = candidate.arena_map.layout
        target_cell = layout.cell_at_position(target.get_position())
        destination = min((cell for cell in layout.neighbors(target_cell)
                           if layout.contains(cell)),
                          key=lambda cell: math.dist(
                              layout.center_position(cell).as_tuple(), player.get_position().as_tuple()))
        status, movement = self.request("/api/generated/destination", {
            "column": destination.column, "row": destination.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200, movement)
        from hex_facing import nearest_facing
        target_to_destination = (layout.center_position(destination).x - target.get_position().x,
                                 layout.center_position(destination).y - target.get_position().y,
                                 layout.center_position(destination).z - target.get_position().z)
        target.hex_facing = (nearest_facing(target_to_destination) + 6) % 12
        target.strategy.defense = 100
        original_position = player.get_position()
        for index in range(4):
            status, movement = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, movement)
            if index < 3:
                self.assertEqual(movement["melee_action"]["status"], "executing")
        self.assertNotEqual(player.get_position(), original_position)
        self.assertEqual(movement["melee_action"]["outcome"], "normal",
            f"post-movement strike fixture missed: {movement['melee_action']!r}; "
            f"player={player.get_position()} target={target.get_position()} "
            f"distance={candidate.encounter.distance_between_beings(player.id, target.id)} reach={reach}")
        self.assertLess(target.get_hit_points(), target_hp_before)
        self.assertEqual(movement["time_seconds"], 5)

    def test_attack_from_behind_uses_adopted_zero_target_defense(self):
        _, _, action, _, _, _ = self.schedule_thrust()
        actor, target = action.get_actor(), action.get_target()
        source, destination = actor.get_position(), target.get_position()
        target_to_actor = (source.x - destination.x, source.y - destination.y,
                           source.z - destination.z)
        from hex_facing import nearest_facing
        target_facing_actor = nearest_facing(target_to_actor)
        target.strategy.defense = 3
        # Pick a roll exactly at the unopposed threshold: it fails with the
        # ordinary defense allocation and succeeds when the attacker is behind.
        fatigue = actor.exertion.fatigue_levels[actor.get_fatigue_level()]['ability_adjustment']
        # Weapon skill contributes to the Strategy pool at declaration and
        # must not be counted again on the ordinary Attack Roll.
        attack = action.strategy.attack
        roll = 10 - fatigue - attack
        target.hex_facing = target_facing_actor
        self.assertFalse(action.roll_hits(roll, 10))
        target.hex_facing = (target_facing_actor + 6) % 12
        self.assertTrue(action.roll_hits(roll, 10))

    def test_native_out_of_reach_resolves_at_impact_and_unready_is_refused(self):
        view = self.generate()
        status, view = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        status, view = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (p.native.being for p in candidate.participants)
        row = next(row for row in view["entities"] if row["category"] == "being"
                   and row["name"] != player.name)
        status, view = self.request("/api/generated/inspect", {"handle": row["handle"]})
        self.assertEqual(status, 200)
        initial_distance = candidate.encounter.distance_between_beings(player.id, target.id)
        target_hp = target.get_hit_points()
        status, accepted = self.request("/api/generated/melee-strike", {
            "handle": row["handle"], "motion": "thrust"})
        self.assertEqual(status, 200, accepted)
        for _ in range(4):
            status, accepted = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["melee_action"]["outcome"], "normal")
        self.assertGreater(initial_distance, 1.0)
        self.assertLessEqual(target.get_hit_points(), target_hp)

        unequipped = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        self.session = unequipped
        view = self.generate(equipment_mode="unequipped")
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        view = unequipped.public_view()
        player = unequipped.active_candidate.participants[0].native.being
        row = next(row for row in view["entities"] if row["category"] == "being"
                   and row["name"] != player.name)
        status, view = self.request("/api/generated/inspect", {"handle": row["handle"]})
        self.assertEqual(status, 200)
        entry = next(row for row in view["action_catalog"]["entries"]
                     if row["name"] == "thrust at being")
        self.assertEqual(entry["status"], "unavailable")
        before = (unequipped.active_candidate.encounter.time,
                  dict(unequipped.active_candidate.universe.event_history),
                  dict(unequipped.active_candidate.encounter._choice_book._choices),
                  unequipped._rng_cursor.state)
        status, refused = self.request("/api/generated/melee-strike", {
            "handle": row["handle"], "motion": "thrust"})
        self.assertEqual(status, 409)
        self.assertEqual(before, (unequipped.active_candidate.encounter.time,
            dict(unequipped.active_candidate.universe.event_history),
            dict(unequipped.active_candidate.encounter._choice_book._choices),
            unequipped._rng_cursor.state))
        self.assertNotIn(unequipped.active_candidate.participants[1].native.being.id,
                         json.dumps(refused))
        self.assertIn("not currently held", refused["error"])

        unreadied = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        self.session = unreadied
        view = self.generate()
        candidate = unreadied.active_candidate
        player = candidate.participants[0].native.being
        dagger_id = unreadied._initial_ready_dagger_id(candidate, player)
        # Model a valid pre-Encounter equipment state before the first
        # transactional receipt; post-boundary direct mutation is unlawful.
        player.current.body_parts["right hand"] = None
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        target = candidate.participants[1].native.being
        row = next(row for row in unreadied.public_view()["entities"]
                   if row["category"] == "being" and row["name"] != unreadied.public_view()["player"]["name"])
        status, inspected = self.request("/api/generated/inspect", {"handle": row["handle"]})
        self.assertEqual(status, 200)
        thrust = next(entry for entry in inspected["action_catalog"]["entries"]
                      if entry["name"] == "thrust at being")
        self.assertEqual(thrust["status"], "unavailable")
        self.assertIn("held weapon configuration", thrust["reason"])
        before = (candidate.encounter.time, dict(candidate.universe.event_history),
                  dict(candidate.encounter._choice_book._choices), unreadied._rng_cursor.state)
        status, refused = self.request("/api/generated/melee-strike", {
            "handle": row["handle"], "motion": "thrust"})
        self.assertEqual(status, 409)
        self.assertIn("not currently held", refused["error"])
        self.assertEqual(before, (candidate.encounter.time, dict(candidate.universe.event_history),
                  dict(candidate.encounter._choice_book._choices), unreadied._rng_cursor.state))
        self.assertIn(dagger_id, player.possessions)
        self.assertEqual(target.get_hit_points(), candidate.participants[1].native.being.get_hit_points())

    def test_generated_end_run_passage_and_fresh_process_continuation(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 9)
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"},
                             opponent_strategy="none")
        view, target_row, _weapon_id, _distance, _reach = self.move_to_target_neighbor(view)
        status, inspected = self.request("/api/generated/inspect", {"handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        entry = next(row for row in inspected["action_catalog"]["entries"]
                     if row.get("event_type") == "end-run")
        self.assertEqual(entry["status"], "available", entry["reason"])
        self.assertTrue(entry["exit_cells"])
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("End Run exit hex", page)
        self.assertIn("action.event_type", page)
        self.assertIn("exit_cell", page)
        destination = entry["exit_cells"][0]
        status, accepted = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "end-run",
            "exit_cell": {"column": destination["column"], "row": destination["row"]}})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["grappling_action"]["status"], "executing")
        self.assertEqual(accepted["grappling_action"]["seconds_remaining"], 3)
        with tempfile.TemporaryDirectory() as directory:
            pending_path = Path(directory) / "end-run-pending.json"
            committed_path = Path(directory) / "end-run-committed.json"
            pending_path.write_bytes(self.session.save_encounter_bytes())
            env = dict(os.environ, PYTHONPATH=f"{ROOT.parent / 'npc-generator'}:{ROOT / 'src'}:{ROOT / 'examples'}")
            code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 13); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "assert s.public_view()['grappling_action']['status']=='executing'; "
                "[s.advance_one_second() for _ in range(3)]; v=s.public_view(); "
                "player=s.active_candidate.participants[0].native.being; "
                "target=s.active_candidate.participants[1].native.being; "
                "print(json.dumps({'time':v['time_seconds'],'status':v['grappling_action']['status'],"
                "'outcome':v['grappling_action']['outcome'],'player':player.get_position().as_tuple(),"
                "'target':target.get_position().as_tuple()})); "
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes())"
            )
            resolved = subprocess.run([sys.executable, "-B", "-c", code,
                str(pending_path), str(committed_path)], cwd=ROOT, env=env,
                check=False, capture_output=True, text=True)
            self.assertEqual(resolved.returncode, 0, resolved.stderr)
            result = json.loads(resolved.stdout)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["outcome"], "success")
            origin = self.session.active_candidate.participants[0].native.being.get_position()
            self.assertNotEqual(result["player"], origin.as_tuple())
            verify = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 17); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); v=s.public_view(); "
                "print(json.dumps({'time':v['time_seconds'],'status':v['grappling_action']['status'],"
                "'outcome':v['grappling_action']['outcome'],"
                "'player':s.active_candidate.participants[0].native.being.get_position().as_tuple()}))"
            )
            restored = subprocess.run([sys.executable, "-B", "-c", verify,
                str(committed_path)], cwd=ROOT, env=env, check=True,
                capture_output=True, text=True)
            self.assertEqual(json.loads(restored.stdout), {
                "time": result["time"], "status": "completed",
                "outcome": "success", "player": result["player"]})

    def test_generated_overrun_refuses_when_required_size_facts_are_absent(self):
        view = self.generate()
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        target_row = next(row for row in self.session.public_view()["entities"]
                          if row["category"] == "being" and row["name"] != player.name)
        status, inspected = self.request("/api/generated/inspect", {"handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        entry = next(row for row in inspected["action_catalog"]["entries"]
                     if row.get("event_type") == "overrun")
        self.assertEqual(entry["status"], "unavailable")
        self.assertIn("size categories", entry["reason"])
        before = (candidate.encounter.time, dict(candidate.universe.event_history),
                  dict(candidate.encounter._choice_book._choices), self.session._rng_cursor.state)
        status, refusal = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "overrun"})
        self.assertEqual(status, 409)
        self.assertIn("size categories", refusal["error"])
        self.assertEqual(before, (candidate.encounter.time, dict(candidate.universe.event_history),
            dict(candidate.encounter._choice_book._choices), self.session._rng_cursor.state))
        self.assertNotIn(player.id, json.dumps(refusal))
        self.assertNotIn(candidate.participants[1].native.being.id, json.dumps(refusal))

    def test_generated_overrun_uses_explicit_size_and_native_prone_resolution(self):
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"})
        view, target_row, _weapon_id, _distance, _reach = self.move_to_target_neighbor(view)
        status, inspected = self.request("/api/generated/inspect", {"handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        entry = next(row for row in inspected["action_catalog"]["entries"]
                     if row.get("event_type") == "overrun")
        self.assertEqual(entry["status"], "available", entry["reason"])
        candidate = self.session.active_candidate
        player, target = (part.native.being for part in candidate.participants)
        before = (player.get_position(), target.get_position())
        status, accepted = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "overrun"})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["grappling_action"]["status"], "executing")
        for _ in range(4):
            status, accepted = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["grappling_action"]["status"], "completed")
        self.assertEqual(target.get_posture(), "lying")
        self.assertEqual((player.get_position(), target.get_position()), before)

    def test_generated_overrun_pending_and_committed_state_restore_in_fresh_processes(self):
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"})
        view, target_row, _weapon_id, _distance, _reach = self.move_to_target_neighbor(view)
        status, accepted = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "overrun"})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["grappling_action"]["status"], "executing")
        with tempfile.TemporaryDirectory() as directory:
            pending_path = Path(directory) / "pending.json"
            committed_path = Path(directory) / "committed.json"
            pending_path.write_bytes(self.session.save_encounter_bytes())
            env = dict(os.environ, PYTHONPATH=f"{ROOT.parent / 'npc-generator'}:{ROOT / 'src'}:{ROOT / 'examples'}")
            code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 9); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=s.public_view(); assert v['grappling_action']['status']=='executing'; "
                "target=s.active_candidate.participants[1].native.being; "
                "[s.advance_one_second() for _ in range(4)]; "
                "v=s.public_view(); print(json.dumps({'time':v['time_seconds'], "
                "'status':v['grappling_action']['status'], "
                "'outcome':v['grappling_action']['outcome'], 'posture':target.get_posture()})); "
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes())"
            )
            first = subprocess.run([sys.executable, "-B", "-c", code,
                str(pending_path), str(committed_path)], cwd=ROOT, env=env,
                check=True, capture_output=True, text=True)
            result = json.loads(first.stdout)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["outcome"], "success")
            self.assertEqual(result["posture"], "lying")
            verify = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 11); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=s.public_view(); print(json.dumps({'time':v['time_seconds'], "
                "'status':v['grappling_action']['status'], 'outcome':v['grappling_action']['outcome'], "
                "'posture':s.active_candidate.participants[1].native.being.get_posture()}))"
            )
            second = subprocess.run([sys.executable, "-B", "-c", verify,
                str(committed_path)], cwd=ROOT, env=env,
                check=True, capture_output=True, text=True)
            restored = json.loads(second.stdout)
            self.assertEqual(restored, {"time": result["time"],
                "status": "completed", "outcome": "success", "posture": "lying"})

    def test_generated_occupied_route_advances_lawfully_and_restores_in_fresh_process(self):
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"})
        status, view = self.request("/api/generated/run", {})
        self.assertEqual(status, 200, view)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        target_cell = candidate.arena_map.layout.cell_at_position(target.get_position())
        before = {"time": candidate.encounter.time,
                  "player": player.get_position().as_tuple(),
                  "target": target.get_position().as_tuple(),
                  "rng": self.session._rng_cursor.state}
        status, selected = self.request("/api/generated/destination", {
            "column": target_cell.column, "row": target_cell.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200, selected)
        self.assertIsNotNone(selected["movement_plan"])
        status, progressed = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, progressed)
        self.assertEqual(candidate.encounter.time, before["time"] + 1)
        self.assertEqual(progressed["movement_outcome"], "blocked_occupied_hex")
        player_after = player.get_position().as_tuple()
        self.assertNotEqual(player_after, before["player"])
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "occupied-route-refusal.json"
            saved.write_bytes(self.session.save_encounter_bytes())
            code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 29); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); v=s.public_view(); "
                "print(json.dumps({'time':v['time_seconds'], 'plan':v['movement_plan'], "
                "'player':s.active_candidate.participants[0].native.being.get_position().as_tuple(), "
                "'target':s.active_candidate.participants[1].native.being.get_position().as_tuple(), "
                "'rng':s._rng_cursor.state}))"
            )
            env = dict(os.environ, PYTHONPATH=f"{ROOT.parent / 'npc-generator'}:{ROOT / 'src'}:{ROOT / 'examples'}")
            restored = subprocess.run([sys.executable, "-B", "-c", code, str(saved)],
                cwd=ROOT, env=env, check=True, capture_output=True, text=True)
        expected = json.loads(json.dumps({"time": before["time"] + 1,
            "plan": progressed["movement_plan"], "player": player_after,
            "target": before["target"], "rng": self.session._rng_cursor.state}))
        restored_value = json.loads(restored.stdout)
        self.assertEqual(restored_value["time"], expected["time"])
        self.assertEqual(restored_value["player"], expected["player"])
        self.assertEqual(restored_value["target"], expected["target"])
        self.assertEqual(restored_value["plan"], expected["plan"])
        self.assertEqual(restored_value["rng"], json.loads(json.dumps(self.session._rng_cursor.state)))

    def test_generated_withdrawal_moves_before_scheduled_opponent_strike_reach_check(self):
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"})
        view, target_row, _weapon_id, _distance, _reach = self.move_to_target_neighbor(view)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        from hex_facing import nearest_facing
        target.set_hex_facing(nearest_facing((
            player.get_position().x - target.get_position().x,
            player.get_position().y - target.get_position().y,
            player.get_position().z - target.get_position().z)))
        from melee_combat import MeleeStrike
        weapon_id = next(iter(target.armed_with(candidate.universe).values()))
        strike = MeleeStrike(candidate.encounter, target.id, player.id, weapon_id,
                             motion="thrust", reach=1.2)
        candidate.encounter.schedule_action(strike)
        layout = candidate.arena_map.layout
        target_position = target.get_position()
        away = (player.get_position().x - target_position.x,
                player.get_position().y - target_position.y)
        destinations = [cell for cell in layout.addresses()
            if math.dist(layout.center_position(cell).as_tuple(), target_position.as_tuple()) > 3.0
            and ((layout.center_position(cell).x - target_position.x) * away[0]
                 + (layout.center_position(cell).y - target_position.y) * away[1]) > 0]
        self.assertTrue(destinations)
        destination = max(destinations, key=lambda cell: math.dist(
            layout.center_position(cell).as_tuple(), player.get_position().as_tuple()))
        status, view = self.request("/api/generated/destination", {
            "column": destination.column, "row": destination.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200, view)
        for _ in range(100):
            if view["movement_plan"] is None:
                break
            status, view = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, view)
        self.assertIsNone(view["movement_plan"])
        self.assertGreater(math.dist(player.get_position().as_tuple(),
                                     target.get_position().as_tuple()), 1.2)
        while candidate.encounter.time < math.ceil(strike.end_time):
            status, view = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, view)
        result = candidate.encounter.inspect_committed(math.ceil(strike.end_time)).action(strike.id)
        self.assertEqual(result.facts.outcome, "out_of_reach")

    def test_generated_bull_rush_uses_native_strength_contest_and_pending_boundary(self):
        view = self.generate(size_categories={"player": "medium", "opponent": "medium"})
        view, target_row, _weapon_id, _distance, _reach = self.move_to_target_neighbor(view)
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('"bull rush","overrun"', page)
        status, inspected = self.request("/api/generated/inspect", {"handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        entry = next(row for row in inspected["action_catalog"]["entries"]
                     if row.get("event_type") == "bull rush")
        self.assertEqual(entry["status"], "available", entry["reason"])
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        before = (player.get_position(), target.get_position())
        status, accepted = self.request("/api/generated/grappling", {
            "handle": target_row["handle"], "action": "bull rush"})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(accepted["grappling_action"]["status"], "executing")
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "pending-bull-rush.json"
            saved.write_bytes(self.session.save_encounter_bytes())
            code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda: 19); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "assert s.public_view()['grappling_action']['status']=='executing'; "
                "s.advance_one_second(); v=s.public_view(); "
                "print(json.dumps({'status':v['grappling_action']['status'], "
                "'outcome':v['grappling_action']['outcome']}))"
            )
            env = dict(os.environ, PYTHONPATH=f"{ROOT.parent / 'npc-generator'}:{ROOT / 'src'}:{ROOT / 'examples'}")
            restored = subprocess.run([sys.executable, "-B", "-c", code, str(saved)],
                cwd=ROOT, env=env, check=True, capture_output=True, text=True)
        outcome = json.loads(restored.stdout)
        self.assertEqual(outcome["status"], "completed")
        self.assertIn(outcome["outcome"],
                      ("failed", "success_pending_displacement"))
        self.assertEqual((player.get_position(), target.get_position()), before)


if __name__ == "__main__":
    unittest.main()
