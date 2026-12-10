"""HTTP and native-boundary tests for the generated Arena browser shell."""

import json
import io
import http.client
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "src"))

from arena_browser_session import (ArenaBrowserRequestError, GeneratedArenaSession,
                                   _arena_action_inventory,
                                   _native_action_catalog,
                                   _has_native_transactional_action_contract)
from action import Action
from activities import DelayAction, ThrowAction
from melee_defense import MeleeDefense
from arena_web import ArenaSession, make_handler
from atomic_publication import RNGCursor
from attention_intent import accept_spot_attention
from arena_hex_map import HexAddress
from spatial.state import CartesianPosition
from hex_facing import nearest_facing


class TestGeneratedArenaBrowser(unittest.TestCase):
    def setUp(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_shipped_action_filter_counts_refreshes_and_restores_session_preference(self):
        _, page = self.request("/")
        with tempfile.TemporaryDirectory(prefix="arena-action-filter-") as directory:
            page_path = Path(directory) / "page.html"
            page_path.write_text(page, encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            harness = ROOT / "tests" / "arena_action_filter_js_harness.swift"
            run = subprocess.run(
                [shutil.which("swift"), "-module-cache-path", str(module_cache),
                 str(harness), str(page_path)],
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        try:
            result = json.loads(run.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"Swift harness stdout was not JSON: {run.stdout!r}; stderr={run.stderr!r}; {exc}")
        self.assertTrue(result["session_restore"])
        self.assertEqual(result["catalog_refresh"]["defaultChecked"], True)
        self.assertEqual(result["catalog_refresh"]["initialCount"], "1 / 4 actionable")
        self.assertEqual(result["catalog_refresh"]["unfilteredRows"], 4)
        self.assertEqual(result["catalog_refresh"]["refreshedCount"], "3 / 5 actionable")
        self.assertEqual(result["catalog_refresh"]["refreshedVisible"], 3)
        self.assertEqual(result["catalog_refresh"]["nockSubmission"],
            ["bow-1", "nock", "arrow-1", 1, 1])
        self.assertEqual(result["catalog_refresh"]["storedPreference"], "true")

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_shipped_page_initialization_generate_and_obsolete_load_rejection(self):
        _, page = self.request("/")
        initial = self.session.generate({"starting_experience": "10000",
            "width_cells": "12", "height_cells": "10", "root_seed": "14",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only"})
        with tempfile.TemporaryDirectory(prefix="arena-controls-js-") as directory:
            page_path = Path(directory) / "page.html"
            state_path = Path(directory) / "initial-state.json"
            cell_path = Path(directory) / "target-cell.json"
            pickup_path = Path(directory) / "pickup-view.json"
            page_path.write_text(page, encoding="utf-8")
            state_path.write_text(json.dumps(initial), encoding="utf-8")
            cell_path.write_text(json.dumps({"column": 0, "row": 0}), encoding="utf-8")
            pickup_path.write_text(json.dumps(initial), encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            harness = ROOT / "tests" / "arena_browser_js_harness.swift"
            run = subprocess.run(
                [shutil.which("swift"), "-module-cache-path", str(module_cache),
                 str(harness), str(page_path), str(state_path), str(cell_path),
                 str(pickup_path), "null", "controls-only"],
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["defaults"], {"xp": "10000", "width": "12", "height": "10"})
        self.assertTrue(result["generateEnabled"])
        self.assertEqual((result["generateBody"]["starting_experience"],
                          result["generateBody"]["width_cells"],
                          result["generateBody"]["height_cells"]),
                         ("10000", "12", "10"))
        self.assertEqual(result["destination"], {
                         "column": (initial["player"]["cell"]["column"] + 1) % initial["map"]["width_cells"],
                         "row": (initial["player"]["cell"]["row"] + 1) % initial["map"]["height_cells"],
                         "rate": "jog", "facing_policy": "maintain"})
        self.assertEqual(result["follow"], {"handle": next(row["handle"] for row in initial["entities"]
                         if row["category"] == "being"), "rate": "jog",
                         "facing_policy": "maintain"})
        self.assertTrue(result["loadPickerActivated"])
        self.assertEqual(result["loadContentType"], "application/octet-stream")
        self.assertEqual(result["loadBody"]["size"], 123)

        _, fresh = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "12",
            "height_cells": "10", "equipment_mode": "equipped",
            "opponent_strategy": "attack_only", "encounter_mode": "player_vs_arena"})
        self.assertEqual(fresh["time_seconds"], 0)
        self.assertEqual(fresh["map"]["width_cells"], 12)
        self.assertEqual(fresh["map"]["height_cells"], 10)
        archive = (ROOT / "workspace/projectile-playtest/01-shortbow-fixed-shoot.uarena").read_bytes()
        status, loaded = self.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 409)
        self.assertIn("Saved Arena file was refused", loaded["error"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_scenario00_shipped_load_button_click_cancel_and_successful_selection(self):
        """Exercise the shipped event registration and chooser-to-Load UI path."""
        _, page = self.request("/")
        archive = (ROOT / "workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena").read_bytes()
        status, loaded_view = self.request("/api/generated/load", raw_body=archive)
        self.assertEqual(status, 200, loaded_view)
        with tempfile.TemporaryDirectory(prefix="arena-load-button-js-") as directory:
            page_path = Path(directory) / "page.html"
            state_path = Path(directory) / "scenario00-view.json"
            cell_path = Path(directory) / "target-cell.json"
            pickup_path = Path(directory) / "pickup-view.json"
            page_path.write_text(page, encoding="utf-8")
            state_path.write_text(json.dumps(loaded_view), encoding="utf-8")
            cell_path.write_text(json.dumps({"column": 0, "row": 0}), encoding="utf-8")
            pickup_path.write_text(json.dumps(loaded_view), encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            harness = ROOT / "tests" / "arena_browser_js_harness.swift"
            run = subprocess.run(
                [shutil.which("swift"), "-module-cache-path", str(module_cache),
                 str(harness), str(page_path), str(state_path), str(cell_path),
                 str(pickup_path), "null", "load-only"],
                check=False, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["loadRequest"], "/api/generated/load")
        self.assertEqual(result["loadMethod"], "POST")
        self.assertEqual(result["contentType"], "application/octet-stream")
        self.assertTrue(result["cancelPreservedState"])
        self.assertTrue(result["active"])
        for diagnostic in ("javascriptErrorVisible", "pickerErrorVisible",
                           "nativeErrorVisible", "fileReadErrorVisible"):
            self.assertTrue(result[diagnostic], diagnostic)
        self.assertTrue(result["error"].startswith(
            "Encounter Load failed: file read failed:"))

    def test_generate_defaults_and_obsolete_archive_rejection_on_production_http_server(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.session))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=90)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            page = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn('id="xp" type="text" inputmode="numeric" autocomplete="off" value="10000"', page)
            self.assertIn('id="width" type="text" inputmode="numeric" autocomplete="off" value="12"', page)
            self.assertIn('id="height" type="text" inputmode="numeric" autocomplete="off" value="10"', page)
            self.assertIn("function openEncounterFilePicker()", page)
            self.assertIn("$('loadFile').addEventListener('click',openEncounterFilePicker)", page)

            payload = json.dumps({
                "starting_experience": "10000", "width_cells": "12",
                "height_cells": "10", "equipment_mode": "equipped",
                "opponent_strategy": "attack_only", "encounter_mode": "player_vs_arena",
            })
            connection.request("POST", "/api/generated/generate", payload,
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            generated = json.loads(response.read())
            self.assertEqual(response.status, 200, generated)
            self.assertEqual(generated["time_seconds"], 0)
            self.assertEqual((generated["map"]["width_cells"], generated["map"]["height_cells"]),
                             (12, 10))

            archive = (ROOT / "workspace/projectile-playtest/01-shortbow-fixed-shoot.uarena").read_bytes()
            connection.request("POST", "/api/generated/load", archive,
                               {"Content-Type": "application/octet-stream"})
            response = connection.getresponse()
            loaded = json.loads(response.read())
            self.assertEqual(response.status, 409, loaded)
            self.assertIn("Saved Arena file was refused", loaded["error"])
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)

    def test_action_catalog_reconciles_native_controls_without_duplicate_rows(self):
        _, page = self.request("/")
        self.assertIn(".action-row[hidden],.action-list h4[hidden]{display:none}", page)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5", "root_seed": "20261130",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "authored_scenario": "physical-archery-shortbow"})
        entries = self.session.public_view()["action_catalog"]["entries"]
        names = [row["name"].casefold() for row in entries]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertEqual(len(entries), 65)
        self.assertEqual(len({row["action_id"] for row in entries}), 65)
        rows = {row["name"].casefold(): row for row in entries}
        for name in ("block", "charge", "dodge", "stun", "subdue", "yield"):
            self.assertNotEqual(rows[name]["status"], "not_implemented", rows[name])
        self.assertEqual(rows["dodge"]["status"], "available")
        self.assertEqual(rows["block"]["status"], "unavailable")
        self.assertIn("equipped", rows["block"]["reason"])
        self.assertNotEqual(rows["break weapon (unarmed)"]["status"],
                            "not_implemented")
        self.assertNotIn("undefended attack", rows)  # defense condition, not an Action
        self.assertNotIn("multiple action", rows)  # composition/resource label, not an Action
        self.assertEqual((rows["draw"]["action_id"], rows["nock"]["action_id"],
                          rows["drop"]["action_id"], rows["regrip"]["action_id"],
                          rows["pull"]["action_id"]),
                         ("draw", "nock", "drop", "regrip", "pull"))
        self.assertEqual(rows["pull"]["status"], "unavailable")
        self.assertIn("physical Grip", rows["pull"]["reason"])

    def test_complete_inventory_reconciles_config_and_adopted_appendix_actions(self):
        aliases = {"deflect (unarmed)": "deflect", "ready weapon": "draw",
                   "shoot being": "shoot at object", "shoot object": "shoot at object",
                   "shoot fixed location": "shoot at location",
                   "touch being": "touch", "touch object": "touch"}
        retired = {"disengage", "dismount rider", "escape", "hold being",
                   "hold object", "launch at being", "launch at object"}
        non_actions = {"multiple action", "undefended attack"}
        configured = {aliases.get(row["name"].casefold(), row["name"].casefold())
                      for row in _native_action_catalog()
                      if row["name"].casefold() not in non_actions | retired}
        arena_only = {"run", "search", "listen", "spot", "pick up", "shield bash",
                      "plant tower shield", "orient tower shield"}
        adopted_rule_actions = {"pull", "nock", "drop", "regrip", "move",
            "change facing", "change posture", "span crossbow", "load crossbow"}
        inventory = _arena_action_inventory()
        self.assertEqual({row["name"].casefold() for row in inventory},
                         configured | arena_only | adopted_rule_actions)
        self.assertEqual(len(inventory), 65)
        names_by_id = {row["action_id"]: row["name"] for row in inventory}
        self.assertEqual(names_by_id["shoot-object"], "Shoot at Object")
        self.assertEqual(names_by_id["shoot-fixed-location"], "Shoot at Location")
        self.assertEqual(names_by_id["touch"], "Touch")
        self.assertEqual(names_by_id["parry"], "Parry (armed)")
        self.assertEqual(names_by_id["parry-unarmed"], "Parry (unarmed)")
        self.assertFalse(retired & {row["name"].casefold() for row in inventory})
        self.assertEqual({"multiple action", "undefended attack"} &
                         {row["name"].casefold() for row in inventory}, set())
        rules = (ROOT / "docs/encounters/operative-encounter-rules-r73.md").read_text(
            encoding="utf-8")
        for heading in ("Shoot", "Touch", "Parry", "Pull", "Movement", "Facing"):
            self.assertIn(f"### {heading}", rules)

    def test_action_inventory_is_invariant_across_beings_targets_time_and_save_load(self):
        from activities import (RunAction, SpotAction, PickUpAction,
            ReadyWeaponAction, ShieldEquipmentAction, ReadyPreparationAction,
            DelayAction, ThrowAction, ShootAction)
        from melee_combat import MeleeStrike
        from melee_defense import MeleeDefense
        action_types = (Action, RunAction, SpotAction, PickUpAction,
            ReadyWeaponAction, ShieldEquipmentAction, ReadyPreparationAction,
            DelayAction, ThrowAction, ShootAction, MeleeStrike, MeleeDefense)
        expected = tuple(row["action_id"] for row in _arena_action_inventory())
        self.assertEqual(len(expected), 65)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5", "root_seed": "20261130",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "authored_scenario": "physical-archery-shortbow"})
        candidate = self.session.active_candidate

        def ids(view):
            result = tuple(row["action_id"] for row in view["action_catalog"]["entries"])
            self.assertEqual(result, expected)
            return result

        view = self.session.public_view()
        ids(view)
        # Observer-visible Being and Object selection changes eligibility data,
        # but never changes the per-Being catalog membership.
        for entity in view["entities"]:
            try:
                ids(self.session.inspect_entity({"handle": entity["handle"]}))
            except ArenaBrowserRequestError:
                continue
        second_being = candidate.participants[1].native.being
        second_catalog = self.session._action_catalog_unlocked(candidate,
            second_being, None, {kind: _has_native_transactional_action_contract(kind)
                                 for kind in action_types})
        self.assertEqual(tuple(row["action_id"] for row in second_catalog["entries"]), expected)

        self.session.choose_run()
        ids(self.session.advance_one_second())
        wire = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 17)
        ids(restored.load_encounter_bytes(wire))
        self.assertEqual(restored._rng_cursor.state, self.session._rng_cursor.state)

    def request(self, path, payload=None, headers=None, raw_body=None):
        handler_type = make_handler(self.session)
        handler = object.__new__(handler_type)
        handler.path = path
        handler.server = type("FakeServer", (), {"server_port": 8000})()
        handler.wfile = io.BytesIO()
        handler.headers = dict(headers or {})
        if payload is not None or raw_body is not None:
            body = raw_body if raw_body is not None else json.dumps(payload).encode("utf-8")
            handler.rfile = io.BytesIO(body)
            handler.headers["Content-Length"] = str(len(body))
            handler.headers.setdefault("Content-Type", "application/octet-stream" if raw_body is not None else "application/json")
        result = {}
        handler._send = lambda status, body, content_type="application/json; charset=utf-8", response_headers=None: result.update(
            status=status, body=body, content_type=content_type,
            response_headers=dict(response_headers or {}))
        (handler.do_GET if payload is None and raw_body is None else handler.do_POST)()
        body = result["body"]
        if result["content_type"].startswith("application/json"):
            body = json.loads(json.dumps(body) if type(body) is not str else body)
        return result["status"], body

    def test_r74_siege_shoot_is_exposed_with_lawful_full_crew_route(self):
        from arena_perception import initialize_arena_perception
        from archery_catalog import siege_engine_profile_for
        from object import ObjectDefinition, ObjectInstance
        from spatial.geometry import AxisAlignedBox
        status, generated = self.request('/api/generated/generate', {
            'starting_experience': '10000', 'width_cells': '10',
            'height_cells': '5', 'root_seed': '74003',
            'equipment_mode': 'unequipped', 'opponent_strategy': 'none',
            'authored_scenario': 'physical-archery-shortbow'})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        helper = candidate.participants[1].native.being
        engine_id = candidate.universe.make_weapon('Light catapult', 'Test light catapult')
        engine = candidate.universe.get_object_by_id(engine_id)
        engine.set_position(player.get_position())
        engine.set_geometry(AxisAlignedBox(.5, .5, 1))
        candidate.universe.add_object(engine)
        candidate.encounter.add_object(engine.id)
        payload = ObjectInstance(ObjectDefinition('Test siege stone', .2, .2, .2,
            1.5 / .45359237, 1, 1, 10), name='Test siege stone')
        payload.parent_container_id = engine.id
        candidate.universe.add_object(payload)
        candidate.encounter.add_object(payload.id)
        helper.set_position(player.get_position())
        candidate.encounter.mark_aware(player.id, helper.id)
        initialize_arena_perception(candidate.encounter)
        status, waiting = self.request('/api/generated/delay', {})
        self.assertEqual(status, 200, waiting)
        status, advanced = self.request('/api/generated/advance', {'seconds': 1})
        self.assertEqual(status, 200, advanced)
        catalog = self.session.public_view()['action_catalog']['entries']
        shoot = next(row for row in catalog if row['name'] == 'Shoot at Location')
        self.assertEqual(shoot['status'], 'available', shoot['reason'])
        profile = siege_engine_profile_for('Light catapult')
        engine_options = [row for row in shoot['shoot_options']
            if row['launcher_name'].casefold() == 'test light catapult']
        self.assertTrue(engine_options)
        self.assertIn(profile.full_crew,
            {row['crew_count'] for row in engine_options})
        option = next(row for row in shoot['shoot_options']
            if row['launcher_name'].casefold() == 'test light catapult')
        self.assertEqual(option['crew_count'], 2)
        status, accepted = self.request('/api/generated/action-program', {
            'components': [{'kind': 'shoot', 'aim_mode': 'fixed',
                'aim_position': [100, 0, 0], 'aim_radius_m': .5,
                'launcher_handle': option['launcher_handle'],
                'ammunition_handle': option['ammunition_handle'],
                'crew_handles': option['crew_handles']}]})
        self.assertEqual(status, 200, accepted)
        action = next(member.action for record in candidate.encounter._choice_book._choices.values()
            for member in record.members if type(member.action).__name__ == 'ShootAction')
        self.assertIsNone(action.target_id)
        self.assertEqual(action.crew_ids, (player.id, helper.id))
        self.assertEqual(action.end_time-action.start_time, 135)
        wire = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 74004)
        restored.load_encounter_bytes(wire)
        restored_candidate = restored.active_candidate
        restored_action = next(member.action
            for record in restored_candidate.encounter._choice_book._choices.values()
            for member in record.members if type(member.action).__name__ == 'ShootAction')
        self.assertEqual(restored_action.crew_ids, action.crew_ids)
        self.assertEqual(restored_action.aim_position, action.aim_position)
        self.assertEqual(restored_action.end_time, action.end_time)
        original_tick = self.session.advance_one_second()
        restored_tick = restored.advance_one_second()
        self.assertEqual(original_tick['time_seconds'], restored_tick['time_seconds'])
        self.assertEqual(self.session._rng_cursor.state, restored._rng_cursor.state)

    def test_r74_generated_heavy_catapult_and_trebuchet_full_crew_save_load(self):
        from archery_catalog import siege_engine_profile_for
        original_session = self.session
        try:
            for scenario_id, engine_type, seed in (
                    ('physical-siege-heavy-catapult', 'Heavy catapult', '74031'),
                    ('physical-siege-trebuchet', 'Trebuchet', '74032')):
                self.session = GeneratedArenaSession(root_seed_factory=lambda: 74030)
                status, generated = self.request('/api/generated/generate', {
                    'starting_experience': '10000', 'width_cells': '10',
                    'height_cells': '10', 'root_seed': seed,
                    'equipment_mode': 'unequipped', 'opponent_strategy': 'none',
                    'encounter_mode': 'player_vs_arena',
                    'authored_scenario': scenario_id})
                self.assertEqual(status, 200, generated)
                candidate = self.session.active_candidate
                profile = siege_engine_profile_for(engine_type)
                self.assertEqual(len(candidate.encounter.being_list), 5)
                self.assertEqual(len(candidate.participants), 5)
                status, waiting = self.request('/api/generated/delay', {})
                self.assertEqual(status, 200, waiting)
                status, started = self.request('/api/generated/advance', {'seconds': 1})
                self.assertEqual(status, 200, started)
                catalog = self.session.public_view()['action_catalog']['entries']
                shoot = next(row for row in catalog
                    if row['name'] == 'Shoot at Location')
                self.assertEqual(len({row['ammunition_handle']
                    for row in shoot['shoot_options']}), 2)
                options = [row for row in shoot['shoot_options']
                    if row['launcher_name'] == f'{engine_type} emplacement']
                self.assertTrue(options, (engine_type, shoot['status'],
                    shoot['reason'], shoot['shoot_options'],
                    [(row.native.being.id,
                      candidate.encounter.is_aware(candidate.participants[0].native.being.id,
                          row.native.being.id),
                      row.native.being.get_position().as_tuple())
                     for row in candidate.participants]))
                option = next(row for row in options
                    if row['crew_count'] == profile.full_crew)
                self.assertEqual(len(set(option['crew_handles'])), profile.full_crew)
                self.assertEqual(len(option['crew_names']), profile.full_crew)
                status, accepted = self.request('/api/generated/action-program', {
                    'components': [{'kind': 'shoot', 'aim_mode': 'fixed',
                        'aim_position': [100, 0, 0], 'aim_radius_m': .5,
                        'launcher_handle': option['launcher_handle'],
                        'ammunition_handle': option['ammunition_handle'],
                        'crew_handles': option['crew_handles']}]})
                self.assertEqual(status, 200, accepted)
                action = next(member.action
                    for record in candidate.encounter._choice_book._choices.values()
                    for member in record.members
                    if type(member.action).__name__ == 'ShootAction')
                self.assertEqual(len(action.crew_ids), profile.full_crew)
                self.assertEqual(action.end_time-action.start_time,
                    profile.initial_aim_seconds + profile.full_crew_cycle_seconds)
                wire = self.session.save_encounter_bytes()
                restored = GeneratedArenaSession(root_seed_factory=lambda: 74033)
                restored.load_encounter_bytes(wire)
                restored_candidate = restored.active_candidate
                restored_action = next(member.action
                    for record in restored_candidate.encounter._choice_book._choices.values()
                    for member in record.members
                    if type(member.action).__name__ == 'ShootAction')
                self.assertEqual(restored_action.crew_ids, action.crew_ids)
                self.assertEqual(restored_action.aim_position, action.aim_position)
                self.assertEqual(restored_action.end_time, action.end_time)
                self.assertEqual(restored._rng_cursor.state,
                                 self.session._rng_cursor.state)
        finally:
            self.session = original_session

    def test_r78_authored_bull_rush_obstruction_scenario_has_visible_lawful_axial_roster(self):
        status, generated = self.request('/api/generated/generate', {
            'starting_experience': '10000', 'width_cells': '10',
            'height_cells': '10', 'root_seed': '74033',
            'equipment_mode': 'unequipped', 'opponent_strategy': 'none',
            'encounter_mode': 'player_vs_arena',
            'authored_scenario': 'physical-siege-heavy-catapult-bull-rush'})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        self.assertEqual(len(candidate.participants), 5)
        player = candidate.participants[0].native.being
        target = candidate.participants[1].native.being
        obstruction = candidate.participants[2].native.being
        self.assertEqual((player.name, target.name, obstruction.name),
            ('Rush attacker', 'Designated target', 'Being obstruction'))
        self.assertEqual({row.native.being.size_category
            for row in candidate.participants}, {'medium'})
        self.assertEqual(candidate.arena_map.layout.distance(
            candidate.arena_map.layout.cell_at_position(player.get_position()),
            candidate.arena_map.layout.cell_at_position(target.get_position())), 1)
        self.assertEqual(candidate.arena_map.layout.distance(
            candidate.arena_map.layout.cell_at_position(target.get_position()),
            candidate.arena_map.layout.cell_at_position(obstruction.get_position())), 1)
        view = self.session.public_view()
        visible = {row['name'] for row in view['entities']
            if row['category'] == 'being'}
        visible.add(view['player']['name'])
        self.assertTrue({'Rush attacker', 'Designated target',
            'Being obstruction'} <= visible, visible)
        for being in (target, obstruction):
            self.assertTrue(candidate.encounter.is_aware(player.id, being.id))
        self.assertEqual(len(view['action_catalog']['entries']), 65)
        wire = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 74034)
        restored_view = restored.load_encounter_bytes(wire)
        self.assertEqual(len(restored.active_candidate.participants), 5)
        self.assertEqual(restored_view['time_seconds'], 0)
        self.assertEqual({row.native.being.id for row in restored.active_candidate.participants},
            {row.native.being.id for row in candidate.participants})
        status, waiting = self.request('/api/generated/delay', {})
        self.assertEqual(status, 200, waiting)
        status, active = self.request('/api/generated/advance', {'seconds': 1})
        self.assertEqual(status, 200, active)
        target_handle = next(row['handle'] for row in active['entities']
            if row['name'] == 'Designated target')
        inspected = self.session.inspect_entity({'handle': target_handle})
        bull_rush = next(row for row in inspected['action_catalog']['entries']
            if row['action_id'] == 'bull-rush')
        self.assertEqual(bull_rush['status'], 'available', bull_rush)

    def test_r74_pull_native_http_composer_accepts_established_grip(self):
        from action import Action
        from action_evaluation import _ProvisionalRandom
        from arena_perception import initialize_arena_perception
        from physical_contact import active_pull_object_grip_state
        from physical_contact import active_contact_state
        from spatial.geometry import Sphere
        from spatial.state import CartesianPosition
        status, generated = self.request('/api/generated/generate', {
            'starting_experience': '10000', 'width_cells': '20',
            'height_cells': '20', 'root_seed': '74005',
            'equipment_mode': 'unequipped', 'opponent_strategy': 'none'})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        target = candidate.participants[1].native.being
        player.set_position(CartesianPosition(6.5, 5, 0))
        # Keep the gripped Beings in arm's reach without beginning in
        # overlapping collision geometry; the lateral Pull can then proceed
        # without the target's path intersecting the puller's body.
        target.set_position(CartesianPosition(7.2, 5, 0))
        player.set_geometry(Sphere(.25))
        target.set_geometry(Sphere(.25))
        player.set_hex_facing(3)
        player.current.body_parts['left hand'] = None
        player.current.body_parts['right hand'] = None
        candidate.encounter.mark_aware(player.id, target.id)
        candidate.encounter.mark_aware(target.id, player.id)
        initialize_arena_perception(candidate.encounter)
        self.assertEqual(self.request('/api/generated/delay', {})[0], 200)
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)

        touch = Action(candidate.universe, candidate.encounter.time,
            candidate.encounter.time + 1, 'touch', player.id, target.id, None)
        touch.touch_willing = True
        candidate.encounter.schedule_action(touch)
        self.session.advance_one_second()
        grab = Action(candidate.universe, candidate.encounter.time,
            candidate.encounter.time + 1, 'grab', player.id, target.id, None)
        grab.touch_action_id = touch.id
        grab.grab_hand = 'left hand'
        candidate.encounter.schedule_action(grab)
        with patch.object(_ProvisionalRandom, 'roll',
                          side_effect=[6, 6, 6, 1, 1, 1]):
            self.session.advance_one_second()
        self.assertEqual(grab.resolution.outcome, 'success')
        handle = self.session._view_handles[target.id]
        self.assertEqual(self.request('/api/generated/inspect',
            {'handle': handle})[0], 200)
        catalog = self.session.public_view()['action_catalog']['entries']
        pull = next(row for row in catalog if row['name'] == 'Pull')
        self.assertEqual(pull['status'], 'available', pull['reason'])
        payload = {'components': [{'kind': 'pull',
            'handle': pull['target']['handle'], 'direction': 0, 'willing': True}]}
        status, accepted = self.request('/api/generated/action-program', payload)
        self.assertEqual(status, 200, accepted)
        action = next(member.action for record in
            candidate.encounter._choice_book._choices.values()
            for member in record.members
            if getattr(member.action, 'event_type', None) == 'pull')
        self.assertEqual(action.target_id, target.id)
        self.assertAlmostEqual(action.pull_direction[0], 0.0)
        self.assertAlmostEqual(action.pull_direction[1], 1.0)
        self.assertEqual(action.pull_direction[2], 0.0)
        wire = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 74006)
        restored.load_encounter_bytes(wire)
        restored_candidate = restored.active_candidate
        restored_target = restored_candidate.universe.get_object_by_id(target.id)
        start_position = target.get_position().as_tuple()
        current_tick = self.session.advance_one_second()
        restored_tick = restored.advance_one_second()
        self.assertEqual(current_tick['time_seconds'], restored_tick['time_seconds'])
        restored_action = restored_candidate.universe.get_event_by_id(action.id)
        self.assertEqual(action.resolution.outcome, 'success',
            {"resolution": action.resolution.__dict__, "grips": active_contact_state(candidate.encounter),
             "object_grip": active_pull_object_grip_state(candidate.encounter),
             "player": player.get_position().as_tuple(), "target": target.get_position().as_tuple(),
             "facing": player.hex_facing, "reach": getattr(action, "pull_direction", None)})
        self.assertEqual(restored_action.resolution.outcome, 'success')
        self.assertEqual(self.session._rng_cursor.state, restored._rng_cursor.state)
        self.session.advance_one_second()
        restored.advance_one_second()
        self.assertNotEqual(target.get_position().as_tuple(), start_position)
        self.assertEqual(target.get_position(), restored_target.get_position())
        self.assertEqual(target.spatial_state.velocity_m_s,
                         restored_target.spatial_state.velocity_m_s)
        self.assertEqual(self.session._rng_cursor.state, restored._rng_cursor.state)

    def test_r75_authored_object_pull_arena_path_and_http_save_load_continuation(self):
        from arena_browser_session import GeneratedArenaSession

        status, initial = self.request('/api/generated/generate', {
            'starting_experience': '1000', 'width_cells': '10',
            'height_cells': '5', 'root_seed': '74005',
            'equipment_mode': 'unequipped', 'opponent_strategy': 'none',
            'encounter_mode': 'player_vs_arena',
            'authored_scenario': 'physical-pull-object-demo'})
        self.assertEqual(status, 200, initial)
        self.assertEqual(len(initial['action_catalog']['entries']), 65)
        rock_row = next(row for row in initial['entities']
                        if row['category'] == 'object')
        handle = rock_row['handle']
        before = self.session.active_candidate
        rock_id = next(identity for identity in before.encounter.non_being_object_list
            if before.universe.get_object_by_id(identity).current.obj_type
                == 'Heavy test stone')

        status, waiting = self.request('/api/generated/inspect', {'handle': handle})
        self.assertEqual(status, 200, waiting)
        grab = next(row for row in waiting['action_catalog']['entries']
                    if row['action_id'] == 'grab-object')
        self.assertEqual(grab['status'], 'available', grab['reason'])
        self.assertEqual(self.request('/api/generated/run', {})[0], 200)
        status, selected = self.request('/api/generated/inspect', {'handle': handle})
        self.assertEqual(status, 200, selected)
        grab = next(row for row in selected['action_catalog']['entries']
                    if row['action_id'] == 'grab-object')
        self.assertEqual(grab['status'], 'available', grab['reason'])
        import native_history
        self.assertEqual(self.request('/api/generated/grappling', {
            'action': 'grab object', 'handle': handle, 'hand': 'left hand'})[0], 200)
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)

        status, selected = self.request('/api/generated/inspect', {'handle': handle})
        self.assertEqual(status, 200, selected)
        pull = next(row for row in selected['action_catalog']['entries']
                    if row['action_id'] == 'pull')
        self.assertEqual(pull['status'], 'available', pull['reason'])
        self.assertEqual(self.request('/api/generated/action-program', {
            'components': [{'kind': 'pull', 'handle': handle,
                'direction': 6, 'willing': False}]})[0], 200)
        target = before.universe.get_object_by_id(rock_id)
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)
        blocked = next(member.action for record in
            before.encounter._choice_book._choices.values()
            for member in record.members
            if getattr(member.action, 'event_type', None) == 'pull')
        self.assertEqual(blocked.resolution.outcome, 'success')
        self.assertGreater(math.dist(target.spatial_state.velocity_m_s, (0.0, 0.0, 0.0)), 0.0)

        status, selected = self.request('/api/generated/inspect', {'handle': handle})
        self.assertEqual(status, 200, selected)
        pull = next(row for row in selected['action_catalog']['entries']
                    if row['action_id'] == 'pull')
        self.assertEqual(pull['status'], 'available', pull['reason'])
        self.assertEqual(self.request('/api/generated/action-program', {
            'components': [{'kind': 'pull', 'handle': handle,
                'direction': 3, 'willing': False}]})[0], 200)
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)
        self.assertEqual(self.session.active_candidate.encounter.time, 3)
        wire = self.session.save_native_encounter_bytes()
        self.assertTrue(native_history.has_recorder(before.encounter),
            'accepted portable Save must establish the incremental compact factual history anchor')
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(wire)
        restored_client = TestGeneratedArenaBrowser()
        restored_client.setUp()
        restored_client.session = restored
        origin = target.get_position()
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)
        self.assertEqual(restored_client.request('/api/generated/advance',
                         {'seconds': 1})[0], 200)
        restored_target = restored.active_candidate.universe.get_object_by_id(rock_id)
        self.assertNotEqual(target.get_position(), origin)
        self.assertEqual(target.get_position(), restored_target.get_position())
        self.assertEqual(target.spatial_state.velocity_m_s,
                         restored_target.spatial_state.velocity_m_s)
        self.assertEqual(self.session._rng_cursor.state, restored._rng_cursor.state)

    def test_r76_two_participant_rope_tug_arena_http_save_load_continuation(self):
        from arena_browser_session import GeneratedArenaSession
        from physical_contact import active_pull_object_grip_state

        status, initial = self.request('/api/generated/generate', {
            'starting_experience': '1000', 'width_cells': '10',
            'height_cells': '10', 'root_seed': '74081',
            'equipment_mode': 'unequipped', 'opponent_strategy': 'none',
            'encounter_mode': 'player_vs_arena',
            'authored_scenario': 'physical-rope-tug-demo'})
        self.assertEqual(status, 200, initial)
        candidate = self.session.active_candidate
        rope_id = next(identity for identity in candidate.encounter.non_being_object_list
            if candidate.universe.get_object_by_id(identity).current.obj_type == 'Rope tug line')
        rope_handle = self.session._view_handles[rope_id]
        actors = [(row.native.being.id,
                   self.session._view_handles[row.native.being.id])
                  for row in candidate.participants]
        self.assertEqual(self.request('/api/generated/run', {})[0], 200)
        self.assertEqual(self.request('/api/generated/advance', {'seconds': 1})[0], 200)

        for _identity, actor_handle in actors:
            status, response = self.request('/api/generated/action-program', {
                'components': [{'kind': 'object-contact',
                    'action': 'grab object', 'handle': rope_handle,
                    'actor_handle': actor_handle, 'hand': 'left hand'}]})
            self.assertEqual(status, 200, response)
            self.assertTrue(response['action_programs'])
            self.assertEqual(self.request('/api/generated/advance',
                {'seconds': 1})[0], 200)
        self.assertEqual({row[2] for row in active_pull_object_grip_state(
            candidate.encounter, (rope_id,))}, {row[0] for row in actors})

        status, selected = self.request('/api/generated/inspect', {
            'handle': rope_handle})
        self.assertEqual(status, 200, selected)
        pull = next(row for row in selected['action_catalog']['entries']
                    if row['action_id'] == 'pull')
        self.assertEqual(pull['status'], 'available')
        self.assertEqual({row['handle'] for row in pull['actor_options']},
                         {row[1] for row in actors})
        before_pull_positions = {
            identity: candidate.universe.get_object_by_id(identity).get_position()
            for identity, _handle in actors + [(rope_id, rope_handle)]}
        status, accepted = self.request('/api/generated/action-program', {
            'components': [
                {'kind': 'pull', 'handle': rope_handle,
                 'actor_handle': actors[0][1], 'direction': 9, 'willing': True},
                {'kind': 'pull', 'handle': rope_handle,
                 'actor_handle': actors[1][1], 'direction': 3, 'willing': True},
            ]})
        self.assertEqual(status, 200, accepted)
        wire = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 74082)
        restored.load_encounter_bytes(wire)
        self.assertEqual(self.request('/api/generated/advance',
            {'seconds': 1})[0], 200)
        restored.advance_one_second()
        self.assertEqual(self.request('/api/generated/advance',
            {'seconds': 1})[0], 200)
        restored.advance_one_second()

        continued = restored.active_candidate
        original_pulls = [event for event in candidate.universe.event_history.values()
            if getattr(event, 'event_type', None) == 'pull'
            and event.start_time == 3]
        restored_pulls = [event for event in continued.universe.event_history.values()
            if getattr(event, 'event_type', None) == 'pull'
            and event.start_time == 3]
        self.assertEqual([event.resolution.outcome for event in original_pulls],
                         [event.resolution.outcome for event in restored_pulls])
        self.assertEqual(len(original_pulls), 2)
        post_pull_state = {identity: (candidate.universe.get_object_by_id(identity).get_position(),
            candidate.universe.get_object_by_id(identity).spatial_state.velocity_m_s)
            for identity, _handle in actors + [(rope_id, rope_handle)]}
        self.assertTrue(any(position != before_pull_positions[identity]
            for identity, (position, _velocity) in post_pull_state.items()),
            f'the coupled Rope Pull must publish actual participant or Rope displacement: '
            f'{[event.resolution.outcome for event in original_pulls]} / {post_pull_state}')
        self.assertEqual([candidate.universe.get_object_by_id(row[0]).get_position()
                          for row in actors],
                         [continued.universe.get_object_by_id(row[0]).get_position()
                          for row in actors])
        self.assertEqual(self.session._rng_cursor.state, restored._rng_cursor.state)
        status, selected = self.request('/api/generated/inspect', {
            'handle': rope_handle})
        self.assertEqual(status, 200, selected)
        release = next(row for row in selected['action_catalog']['entries']
                       if row['action_id'] == 'release-grip')
        self.assertEqual(release['status'], 'available')
        self.assertEqual(self.request('/api/generated/action-program', {
            'components': [{'kind': 'object-contact',
                'action': 'release grip', 'handle': rope_handle,
                'actor_handle': actors[0][1], 'hand': 'left hand'}]})[0], 200)
        self.assertEqual(self.request('/api/generated/advance',
            {'seconds': 1})[0], 200)
        remaining_grips = active_pull_object_grip_state(candidate.encounter,
            (rope_id,))
        self.assertEqual({row[2] for row in remaining_grips}, {actors[1][0]})

    def test_arena_serves_direction_selector_and_accepts_native_deflect_readiness(self):
        from melee_defense import MeleeDefense
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Deflect polar direction degrees", page)
        self.assertIn("Deflect azimuth direction degrees", page)
        self.assertIn("Three-dimensional direction preview", page)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        player.set_skill_level(candidate.universe.library.skill_dictionary,
            "unarmed combat", 1)
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "delay"}]})
        self.assertEqual(status, 200, result)
        self.session.advance_one_second()
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "deflect", "handle": None,
                "deflect_polar_degrees": 65,
                "deflect_azimuth_degrees": 210}]})
        self.assertEqual(status, 200, result)
        action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action) is MeleeDefense and member.action.kind == "deflect")
        self.assertEqual((action.deflect_polar_degrees,
                          action.deflect_azimuth_degrees), (65.0, 210.0))
        self.session.advance_one_second()
        self.assertEqual(action.resolution.outcome, "ready")

    def test_object_inspector_connects_native_nock_action_catalog(self):
        _, page = self.request("/")
        self.assertIn("renderActionSelector(s.action_catalog,`Your Actions using ${e.name}`)",
            page)
        self.assertIn("delete item.timing_strategy_pool", page)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5",
            "root_seed": "20261126", "equipment_mode": "unequipped",
            "opponent_strategy": "none",
            "authored_scenario": "physical-archery-shortbow"})
        candidate = self.session.active_candidate
        player = next(row.native.being for row in candidate.participants
            if row.role == "player_controlled")
        launcher = candidate.universe.get_object_by_id(player.weapons[0])
        self.assertEqual(launcher.current.obj_type, "Shortbow")
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.session.advance_one_second()
        handle = self.session._view_handles[launcher.id]
        status, inspected = self.request("/api/generated/inspect",
            {"handle": handle})
        self.assertEqual(status, 200, inspected)
        entries = inspected["action_catalog"]["entries"]
        ready = next(row for row in entries if row["name"] == "ready object")
        nock = next(row for row in entries if row["name"] == "Nock")
        self.assertEqual(nock["status"], "available", nock["reason"])
        self.assertEqual(ready["status"], "unavailable", ready["reason"])
        self.assertEqual(nock["nock_options"][0]["duration_seconds"], 2)
        self.assertEqual(nock["nock_options"][0]["ammunition_name"], "Arena archery · Arrow (war) 1")
        nock_limits = nock["nock_options"][0]["strategy_limits"]
        self.assertIsNotNone(nock_limits["pool"])
        self.assertEqual(nock_limits["attack"], 0)
        self.assertEqual(nock_limits["defense"], 0)
        self.assertLessEqual(nock_limits["timing"], nock_limits["pool"])
        self.assertEqual(sum(row["status"] == "available" for row in entries),
            sum(row["status"] == "available" for row in inspected["action_catalog"]["entries"]))

    def test_authored_deflect_practice_scenario_is_lawful_and_uses_native_readiness(self):
        from melee_defense import MeleeDefense
        from arena_authored_deflect_scenario import scenario_source
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('physical-projectile-deflect-demo', page)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5",
            "root_seed": "20262004", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "authored_scenario": "physical-projectile-deflect-demo"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        from arena_authored_deflect_scenario import weapon_source
        from weapon import WeaponInstance
        practice_weapon = next(candidate.universe.get_object_by_id(identity)
            for identity in opponent.weapons
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        self.assertIs(type(practice_weapon), WeaponInstance)
        self.assertEqual(practice_weapon.current.obj_type, "Dagger")
        self.assertEqual(practice_weapon.parent_container_id, opponent.id)
        self.assertIn(practice_weapon.id, opponent.current.body_parts.values())
        from spatial.geometry import Sphere
        from projectile_physics import COLLISION_PROFILE_TAG
        self.assertEqual(opponent.geometry, Sphere(.5))
        self.assertEqual(opponent.current.tags[COLLISION_PROFILE_TAG],
            "arrow_soft_tissue_030m")
        self.assertEqual(player.current.skills.get_skill_level("unarmed combat"), 1)
        self.assertEqual(player.posture, "kneeling")
        self.assertTrue(any(player.current.body_parts.get(hand) is None
            for hand in ("left hand", "right hand")))
        self.assertIsNotNone(scenario_source(player))
        self.assertIn('id="startEncounter"', page)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.session.advance_one_second()
        self.assertTrue(candidate.encounter.initiated)
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "deflect", "handle": None,
                "deflect_polar_degrees": 65,
                "deflect_azimuth_degrees": 210}]})
        self.assertEqual(status, 200, result)
        action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action) is MeleeDefense and member.action.kind == "deflect")
        self.assertEqual((action.deflect_polar_degrees,
                          action.deflect_azimuth_degrees), (65.0, 210.0))
        self.session.advance_one_second()
        self.assertEqual(action.resolution.outcome, "ready")
        # The authored Deflect scene uses a supported kneeling posture. Save
        # the native ready state and restore it before any projectile contact.
        ready_save = self.session.save_encounter_bytes()
        ready_restored = GeneratedArenaSession(root_seed_factory=lambda: 9)
        ready_restored.load_encounter_bytes(ready_save)
        ready_candidate = ready_restored.active_candidate
        self.assertEqual(ready_candidate.encounter.time, 2)
        self.assertEqual(ready_candidate.participants[0].native.being.posture,
            "kneeling")
        for _ in range(3):
            self.session.advance_one_second()
        flight = practice_weapon.__dict__["_projectile_flight"]
        self.assertEqual(flight.status, "landed")
        self.assertEqual(flight.attacker_id, opponent.id)
        self.assertEqual(flight.release_time, 4)
        # This seed deliberately produces the failed native roll. Its
        # unchanged incoming trajectory then reaches the player's Being;
        # the successful branch is exercised by the native continuation test.
        receipt = next(row for row in flight.collision_receipts
                       if row[0] == "deflect")
        self.assertEqual(receipt[1], "deflect_failed")
        self.assertEqual(flight.impact_outcome, "hit")
        self.assertEqual(flight.collision_object_id, player.id)
        player_ledger = object.__getattribute__(player, "__dict__")[
            "_arena_perception_ledger"]
        self.assertTrue(any(row.entity_id == practice_weapon.id
            and row.category == "object" and row.time == 4
            and row.present_state == "in_flight"
            for row in player_ledger.history))
        self.assertTrue(any(row.entity_id == practice_weapon.id
            and row.boundary == 4 and row.present_state == "in_flight"
            and row.currently_observable for row in player_ledger.history))
        observed_terminal = next(row for row in reversed(player_ledger.history)
            if row.entity_id == practice_weapon.id and row.boundary == 5)
        self.assertEqual(observed_terminal.present_state, "ground")
        self.assertEqual(observed_terminal.position, flight.collision_position)
        practice_view = self.session.public_view()
        observed_projectile = next(row for row in practice_view["entities"]
            if row["handle"] == self.session._view_handles[practice_weapon.id])
        self.assertEqual(observed_projectile["projectile"]["status"],
                         observed_projectile["present_state"])
        self.assertEqual(observed_projectile["projectile"]["status"], "ground")
        self.assertEqual(observed_projectile["projectile"]["outcome"], "hit")
        if observed_projectile["currently_observable"]:
            self.assertIn(observed_projectile["projectile"]["outcome"],
                          (None, "deflected", "deflect_failed", "hit",
                           "accurate_no_contact", "miss"))
        saved = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession()
        restored_view = restored.load_encounter_bytes(saved)
        self.assertEqual(restored_view["authored_scenario_id"],
            "physical-projectile-deflect-demo")
        restored_player = restored.active_candidate.participants[0].native.being
        self.assertIsNotNone(scenario_source(restored_player))

    def test_deflect_scenario_projectile_can_be_recovered_after_terminal_hit(self):
        from arena_authored_deflect_scenario import weapon_source

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 1)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "30", "height_cells": "5",
            "root_seed": "20261129", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "authored_scenario": "physical-projectile-deflect-demo"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        practice_weapon = next(candidate.universe.get_object_by_id(identity)
            for identity in opponent.weapons
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        object_id = practice_weapon.id

        self.session.choose_run()
        for _ in range(5):
            view = self.session.advance_one_second()
        flight = practice_weapon.__dict__["_projectile_flight"]
        self.assertEqual(flight.status, "landed")
        self.assertEqual(flight.impact_outcome, "hit")
        self.assertEqual(flight.collision_object_id, player.id)
        evidence = next(row for row in view["entities"]
            if row["category"] == "object" and row["present_state"] == "ground")
        self.assertEqual(evidence["handle"], self.session._view_handles[object_id])

        accepted = self.session.choose_pickup({"handle": evidence["handle"]})
        self.assertTrue(accepted["advance_available"])
        picked_up = self.session.advance_one_second()
        restored = self.session.active_candidate.universe.get_object_by_id(object_id)
        self.assertIs(restored, practice_weapon)
        self.assertEqual(restored.parent_container_id, player.id)
        self.assertIn(object_id, player.possessions)
        self.assertEqual(restored.__dict__["_projectile_flight"], flight)
        ledger = player.__dict__["_arena_perception_ledger"]
        current = next(row for row in ledger.current if row.entity_id == object_id)
        self.assertEqual(current.present_state, "carried")
        self.assertEqual(current.owner_id, player.id)
        self.assertIsNone(current.position)
        self.assertEqual(picked_up["time_seconds"], 6)

        save = self.session.save_encounter_bytes()
        fresh = GeneratedArenaSession(root_seed_factory=lambda: 2)
        fresh.load_encounter_bytes(save)
        fresh_world = fresh.active_candidate.universe
        fresh_player = fresh.active_candidate.participants[0].native.being
        fresh_weapon = fresh_world.get_object_by_id(object_id)
        self.assertEqual(fresh_weapon.parent_container_id, fresh_player.id)
        self.assertIn(object_id, fresh_player.possessions)
        self.assertEqual(fresh_weapon.__dict__["_projectile_flight"], flight)
        fresh_evidence = next(row for row in
            fresh_player.__dict__["_arena_perception_ledger"].current
            if row.entity_id == object_id)
        self.assertEqual(fresh_evidence.present_state, "carried")
        self.assertIsNone(fresh_evidence.position)
        with tempfile.NamedTemporaryFile() as stream:
            stream.write(save)
            stream.flush()
            child = r'''import json,sys
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession(root_seed_factory=lambda:3)
s.load_encounter_bytes(open(sys.argv[1],'rb').read())
c=s.active_candidate
p=c.participants[0].native.being
a=c.universe.get_object_by_id(sys.argv[2])
e=next(row for row in p.__dict__['_arena_perception_ledger'].current
 if row.entity_id==a.id)
f=a.__dict__['_projectile_flight']
print(json.dumps({'time':c.encounter.time,'object_id':a.id,
 'owner':a.parent_container_id,'possessed':a.id in p.possessions,
 'flight_status':f.status,'collision':f.collision_object_id,
 'perceived_state':e.present_state,'perceived_owner':e.owner_id}))'''
            environment = dict(os.environ)
            environment["PYTHONPATH"] = os.pathsep.join(
                str(path) for path in (ROOT / "src", ROOT / "examples",
                                       ROOT / "tests", ROOT.parent / "npc-generator"))
            result = subprocess.run([sys.executable, "-B", "-c", child,
                stream.name, object_id], cwd=ROOT, env=environment,
                check=False, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        facts = json.loads(result.stdout)
        self.assertEqual(facts, {"time": 6, "object_id": object_id,
            "owner": player.id, "possessed": True, "flight_status": "landed",
            "collision": player.id, "perceived_state": "carried",
            "perceived_owner": player.id})

    def test_wide_authored_deflect_scenario_succeeds_and_persists_target_clear(self):
        from arena_authored_deflect_scenario import weapon_source
        self.session.generate({"starting_experience": "10000",
            "width_cells": "30", "height_cells": "5",
            "root_seed": "20262005", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "authored_scenario": "physical-projectile-deflect-demo"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        layout = candidate.arena_map.layout
        self.assertIsNotNone(layout.cell_at_position(player.get_position()))
        self.assertIsNotNone(layout.cell_at_position(opponent.get_position()))
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.session.advance_one_second()
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "deflect", "handle": None,
                "deflect_polar_degrees": 90,
                "deflect_azimuth_degrees": 90}]})
        self.assertEqual(status, 200, result)
        from melee_defense import MeleeDefense
        action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action) is MeleeDefense and member.action.kind == "deflect")
        self.session.advance_one_second()
        self.assertEqual(action.resolution.outcome, "ready")
        for _ in range(3):
            advanced = self.session.advance_one_second()
            if candidate.encounter.time == 4:
                incoming = next(row for row in advanced["entities"]
                    if row["category"] == "object"
                    and row["present_state"] == "in_flight")
                self.assertTrue(incoming["currently_observable"])
                self.assertTrue(advanced["advance_available"])
        # The authored trajectory reaches its defender at t=5.006..., so the
        # collision and Deflect receipt commit in the next interval. Keep the
        # fixture's dexterity check deterministic despite generated abilities.
        from action_evaluation import _ProvisionalRandom, RandomDraw
        defense = self.session._retained_defense(candidate, player, "deflect")
        self.assertIsNotNone(defense)
        native_roll = _ProvisionalRandom.roll
        def successful_deflect_roll(provisional, dice):
            if provisional.action_id == defense.id and dice == "1d6":
                provisional.trace.append(RandomDraw(provisional.action_id, dice, 6, 1))
                return 1
            return native_roll(provisional, dice)
        with patch.object(_ProvisionalRandom, "roll", successful_deflect_roll):
            advanced = self.session.advance_one_second()
        practice_weapon = next(candidate.universe.get_object_by_id(identity)
            for identity in candidate.encounter.non_being_object_list
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        flight = practice_weapon.__dict__["_projectile_flight"]
        receipt = next((row for row in flight.collision_receipts if row[0] == "deflect"), None)
        self.assertIsNotNone(receipt, {"flight": flight.__dict__, "time": candidate.encounter.time})
        self.assertEqual(receipt[1], "deflected")
        self.assertEqual(receipt[3], player.id)
        self.assertIsNone(flight.target_id)
        self.assertEqual(flight.status, "landed")
        self.assertEqual(flight.release_time, 4)
        self.assertIsNone(flight.collision_object_id)
        self.assertEqual(candidate.encounter.time, 6)
        self.assertLessEqual(flight.impact_time, candidate.encounter.time)
        self.assertEqual(advanced["defense_action"]["status"], "completed")
        self.assertEqual(advanced["defense_action"]["outcome"], "deflected")
        self.assertIsNone(self.session._retained_defense(candidate, player, "deflect"))
        ledger = object.__getattribute__(player, "__dict__")[
            "_arena_perception_ledger"]
        boundary_rows = {row.boundary: row for row in ledger.history
            if row.entity_id == practice_weapon.id and row.boundary in (4, 5, 6)}
        self.assertEqual(boundary_rows[4].present_state, "in_flight")
        self.assertTrue(boundary_rows[4].currently_observable)
        self.assertEqual(boundary_rows[6].present_state, "ground")
        self.assertTrue(boundary_rows[6].currently_observable)
        self.assertEqual(boundary_rows[6].position, flight.landing_position)
        saved = self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deflected.arena"
            path.write_bytes(saved)
            code = ("import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "from arena_authored_deflect_scenario import weapon_source; "
                "s=GeneratedArenaSession(); s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "c=s.active_candidate; o=next(c.universe.get_object_by_id(i) for i in c.encounter.non_being_object_list "
                "if weapon_source(c.universe.get_object_by_id(i)) is not None); f=o.__dict__['_projectile_flight']; "
                "defense=s.public_view()['defense_action']; "
                "print(json.dumps({'time':c.encounter.time,'status':f.status,'target':f.target_id,"
                "'outcome':f.impact_outcome,'object_id':o.id,'receipt':next(r[1] for r in f.collision_receipts if r[0]=='deflect'),"
                "'defense_status':defense['status'],'defense_outcome':defense['outcome']}))")
            process = subprocess.run([sys.executable, "-B", "-c", code, str(path)],
                cwd=ROOT, env=dict(os.environ, PYTHONPATH=os.pathsep.join((
                    str(ROOT.parent / "npc-generator"), str(ROOT / "src"),
                    str(ROOT / "examples"), os.environ.get("PYTHONPATH", "")))),
                capture_output=True, text=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        resumed = json.loads(process.stdout)
        landed = practice_weapon.__dict__["_projectile_flight"]
        self.assertEqual(landed.status, "landed")
        self.assertEqual(landed.impact_outcome, "deflected")
        self.assertEqual(resumed, {"time": 6, "status": "landed",
            "target": None, "outcome": "deflected",
            "object_id": practice_weapon.id, "receipt": "deflected",
            "defense_status": "completed", "defense_outcome": "deflected"})

    def test_deflect_can_extend_flight_past_prior_impact_boundary(self):
        from arena_authored_deflect_scenario import weapon_source
        self.session.generate({"starting_experience": "10000",
            "width_cells": "30", "height_cells": "5",
            "root_seed": "20262005", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "authored_scenario": "physical-projectile-deflect-demo"})
        candidate = self.session.active_candidate
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.session.advance_one_second()
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "deflect", "handle": None,
                "deflect_polar_degrees": 180,
                "deflect_azimuth_degrees": 0}]})
        self.assertEqual(status, 200, result)
        for expected_time in range(2, 6):
            self.session.advance_one_second()
            self.assertEqual(candidate.encounter.time, expected_time)
        from action_evaluation import _ProvisionalRandom, RandomDraw
        player = candidate.participants[0].native.being
        defense = self.session._retained_defense(candidate, player, "deflect")
        self.assertIsNotNone(defense)
        native_roll = _ProvisionalRandom.roll
        def successful_deflect_roll(provisional, dice):
            if provisional.action_id == defense.id and dice == "1d6":
                provisional.trace.append(RandomDraw(provisional.action_id, dice, 6, 1))
                return 1
            return native_roll(provisional, dice)
        with patch.object(_ProvisionalRandom, "roll", successful_deflect_roll):
            self.session.advance_one_second()
        projectile = next(candidate.universe.get_object_by_id(identity)
            for identity in candidate.encounter.non_being_object_list
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        flight = projectile.__dict__["_projectile_flight"]
        self.assertEqual(flight.status, "in_flight")
        self.assertGreater(flight.impact_time, candidate.encounter.time)
        receipt = next((row for row in flight.collision_receipts if row[0] == "deflect"), None)
        self.assertIsNotNone(receipt, {"flight": flight.__dict__, "time": candidate.encounter.time})
        self.assertEqual(receipt[1], "deflected")

    def test_served_action_program_readies_native_block_against_observed_throw(self):
        from melee_defense import MeleeDefense
        from arena_authored_deflect_scenario import weapon_source
        from arena_perception import initialize_arena_perception
        from activities import ThrowAction
        from spatial.state import CartesianPosition
        from throwing import heavy_load_throw_reference_lb
        self.session.generate({"starting_experience": "10000",
            "width_cells": "30", "height_cells": "5",
            "root_seed": "20262009", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "encounter_mode": "player_vs_arena",
            "authored_scenario": "physical-projectile-deflect-demo",
            "size_categories": {"player": "colossal", "opponent": "medium"}})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        # The adopted trajectory reaches the ground at roughly 28 m for this
        # generated throw profile; author the large target there so the Block
        # demonstration tests a real interception rather than a lucky hit.
        player.set_position(CartesianPosition(28.1, 1.37, 0.0))
        from spatial.geometry import Sphere
        player.set_geometry(Sphere(2.0))
        opponent.set_position(CartesianPosition(0.0, 1.37, 0.0))
        shield_id = candidate.universe.make_weapon_for_being(player.id,
            "Buckler", "Arena projectile Block buckler")
        candidate.universe.arm_being(player.id, shield_id, "shield hand")
        initialize_arena_perception(candidate.encounter)
        projectile = next(candidate.universe.get_object_by_id(identity)
            for identity in opponent.weapons
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        throw = ThrowAction(candidate.universe, opponent.id, projectile.id,
            candidate.encounter.time,
            heavy_load_reference_lb=heavy_load_throw_reference_lb(opponent.STR()),
            elevation_degrees=45, target_id=player.id,
            id="arena-projectile-block-throw")
        self.session.public_view()

        candidate.encounter.schedule_choice((throw,))
        # The Encounter is already active at t=0. Leave the designated target
        # stationary so this fixture tests Block against the actual aimed
        # trajectory rather than an unrelated Run moving it away.
        for _ in range(5):
            self.session.advance_one_second()
        projectile = next(candidate.universe.get_object_by_id(identity)
            for identity in candidate.encounter.non_being_object_list
            if weapon_source(candidate.universe.get_object_by_id(identity)) is not None)
        flight = projectile.__dict__["_projectile_flight"]
        self.assertEqual(flight.status, "in_flight", repr(flight))
        self.assertEqual(candidate.encounter.time, 5)
        opponent_handle = self.session._view_handles[opponent.id]
        inspect_status, inspected = self.request("/api/generated/inspect", {
            "handle": opponent_handle})
        self.assertEqual(inspect_status, 200, inspected)
        block_row = next(row for row in inspected["action_catalog"]["entries"]
                         if row["name"] == "Block")
        self.assertEqual(block_row["status"], "available", block_row["reason"])
        self.assertIn("projectile boundary", block_row["reason"])
        status, result = self.request("/api/generated/action-program", {
            "components": [{"kind": "block",
                "handle": opponent_handle,
                "shield_handle": self.session._view_handles[shield_id]}]})
        self.assertEqual(status, 200, result)
        block = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action) is MeleeDefense and member.action.kind == "block")
        self.assertEqual(block.target_action_id, projectile.id)
        self.session.advance_one_second()
        self.assertEqual(block.resolution.outcome, "blocked")
        self.assertEqual(projectile.__dict__["_projectile_flight"].impact_outcome,
                         "hit", projectile.__dict__["_projectile_flight"].__dict__)
        from action_evaluation import ProtectionEffect
        protection = next(row.effect for row in
            __import__("atomic_publication").target_effects_from(
                candidate.universe.get_object_by_id(shield_id), throw.id)
            if isinstance(row.effect, ProtectionEffect) and row.effect.layer == "shield")
        self.assertTrue(protection.intercepted)

    def test_hex_inspector_and_consistent_accessible_equipment_icon_contract(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        for contract in ("function renderHexPopup", "function openHexPopup",
                "renderHexPopup(s)", "category-icon", "const d={being:",
                "breastplate armor", 'armor:"M-7,-6 -3,-8 0,-5 3,-8 7,-6 6,5 0,8 -6,5Z"',
                "e.custody_label", "Move to this hex", "submitDrop(e.handle)",
                "/held in (left|right) hand|readied|held shield/"):
            self.assertIn(contract, page)
        self.assertIn("canvas_hex_selected", page)
        self.assertIn("await inspectEntity(hit.handle,$('map'))", page)
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5"})
        view = self.session.public_view()
        player = self.session.active_candidate.participants[0].native.being
        public_ids = {identity for identity, handle in self.session._view_handles.items()
            if any(row["handle"] == handle for row in view["entities"])}
        self.assertTrue(set(player.current.body_parts.values()) - {None} <= public_ids)
        opponent = self.session.active_candidate.participants[1].native.being
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        observable = {row.entity_id for row in ledger.current if row.owner_id == opponent.id}
        hidden = set(opponent.possessions) - observable
        self.assertTrue(hidden.isdisjoint(public_ids))

    def test_observer_equipment_recognition_uses_group_skill_before_exact_weapon_type(self):
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        weapon = candidate.encounter.make_weapon("Longsword", "Observed test weapon")
        sword = candidate.universe.get_object_by_id(weapon)
        categories = candidate.universe.library.weapon_dictionary.object_categories
        group = next(name for name, members in categories.items()
                     if "Longsword" in members)
        skills = player.current.skills.weapon_skills
        saved = dict(skills)
        try:
            skills[group] = 0
            self.assertEqual(self.session._visible_equipment_type(candidate, player,
                sword, "Longsword"), group + " weapon")
            skills[group] = 1
            self.assertEqual(self.session._visible_equipment_type(candidate, player,
                sword, "Longsword"), "Longsword")
        finally:
            skills.clear(); skills.update(saved)
        opponent = candidate.participants[1].native.being
        self.assertIn(self.session._visible_being_family(opponent),
                      {"Human", "Elf", "Dwarf", "Orc", "Halfling", "Gnome", "Being"})

    def test_authored_movement_http_route_triggers_incidental_visual_discovery(self):
        """Committed movement to clear sight updates both native observers."""
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 73111,
                                             default_equipment_mode="equipped")
        self.assertEqual(self.request("/api/generated/profile", {"profile_id": "none"})[0], 200)
        status, initial = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "5", "height_cells": "5",
            "root_seed": "73111", "opponent_strategy": "none",
            "authored_scenario": "arena-spot-demo"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, hidden = (row.native.being for row in candidate.participants)
        player.set_hit_points(100)
        from arena_hex_map import HexAddress
        layout = candidate.arena_map.layout
        # Reconstruct a clear fixture route from current map coordinates; the
        # old fixed destination crossed a Being obstruction under the adopted
        # occupied-hex rule and could not reach its asserted point in one tick.
        player.set_position(layout.center_position(HexAddress(0, 0)))
        hidden.set_position(layout.center_position(HexAddress(4, 4)))
        screen = next(candidate.universe.get_object_by_id(identity)
            for identity in candidate.encounter.non_being_object_list
            if candidate.universe.get_object_by_id(identity).current.tags.get(
                "arena_searchable_area"))
        screen.set_position(layout.center_position(HexAddress(2, 2)))
        from arena_perception import initialize_arena_perception
        initialize_arena_perception(candidate.encounter)
        initial = self.session.public_view()
        self.assertNotIn(hidden.name, json.dumps(initial))

        status, planned = self.request("/api/generated/destination", {
            "column": 0, "row": 4, "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        self.assertNotIn(hidden.id, json.dumps(planned))
        for _ in range(4):
            status, progressed = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, progressed)
            if progressed["movement_plan"] is None:
                break
        self.assertIsNone(self.session.public_view()["movement_plan"])
        path = candidate.encounter.line_of_sight(player.id, hidden.id)
        self.assertEqual(path.status, "clear", path.unmodeled_entity_ids)
        revealed = self.session.public_view()
        self.assertIn(hidden.name, json.dumps(revealed["entities"]))
        self.assertIn(hidden.id, candidate.encounter.aware_beings(player.id))
        self.assertIn(player.id, candidate.encounter.aware_beings(hidden.id))
        self.assertEqual(self.request("/api/generated/stop", {})[0], 200)
        self.assertFalse(revealed["spot_available"])
        self.assertFalse(any(getattr(event, "event_type", None) in ("spot", "search", "listen")
            for event in candidate.universe.event_history.values()))

    def test_authored_search_and_listen_http_controls_preserve_target_privacy(self):
        for sense, authored_fact in (('search', 'arena_search_accessible'),
                                     ('listen', 'arena_audible')):
            with self.subTest(sense=sense):
                self.session = GeneratedArenaSession(root_seed_factory=lambda: 73111,
                    default_equipment_mode='equipped')
                self.request('/api/generated/profile', {'profile_id': 'none'})
                status, initial = self.request('/api/generated/generate', {
                    'starting_experience': '10000', 'width_cells': '5', 'height_cells': '5',
                    'root_seed': '73111', 'opponent_strategy': 'none',
                    'authored_scenario': 'arena-spot-demo'})
                self.assertEqual(status, 200)
                candidate = self.session.active_candidate
                actor, target = (row.native.being for row in candidate.participants)
                self.assertTrue(target.current.tags[authored_fact])
                self.assertNotIn(target.id, json.dumps(initial))
                self.assertNotIn(target.name, json.dumps(initial))
                self.request('/api/generated/run', {})
                self.request('/api/generated/advance', {'seconds': 1})
                before = json.dumps(self.session.public_view())
                self.assertNotIn(target.id, before)
                self.assertNotIn(target.name, before)
                status, accepted = self.request('/api/generated/' + sense, {'sense': sense})
                self.assertEqual(status, 200)
                self.assertEqual(accepted['discovery_actions'][sense]['status'], 'executing')
                self.assertNotIn(target.id, json.dumps(accepted))
                self.assertNotIn(target.name, json.dumps(accepted))
                for _ in range(6):
                    status, result = self.request('/api/generated/advance', {'seconds': 1})
                    self.assertEqual(status, 200, result)
                self.assertEqual(result['discovery_actions'][sense]['outcome'], 'success')
                if sense == 'search':
                    # Search is target-free: the native resolver may select
                    # either eligible Being or the authored searchable area.
                    selected=target.id in candidate.encounter.aware_beings(actor.id)
                    self.assertEqual(target.name in json.dumps(result['entities']),selected)
                    if selected:
                        self.assertFalse(result['spot_available'])
                        self.assertTrue(result['listen_available'])
                    else:
                        self.assertTrue(result['spot_available'])
                        self.assertTrue(result['listen_available'])
                    self.assertTrue(result['search_available'])
                else:
                    self.assertIn(target.name,json.dumps(result['entities']))
                    learned=next(row for row in result['entities'] if row['name']==target.name)
                    self.assertIsNone(learned['position_meters'])
                    self.assertTrue(learned['currently_observable'])
                    self.assertIn(target.id,candidate.encounter.aware_beings(actor.id))
                    self.assertNotIn(actor.id,candidate.encounter.aware_beings(target.id))
                    self.assertFalse(result['spot_available'])
                    self.assertTrue(result['listen_available'])
                    self.assertTrue(result['search_available'])
                from examples.arena_web import _GENERATED_PAGE
                self.assertIn("currently evidenced", _GENERATED_PAGE)
                self.assertIn("last known", _GENERATED_PAGE)
                self.assertNotIn("visible now", _GENERATED_PAGE)

    def test_search_and_listen_require_authored_source_facts_without_identity_leaks(self):
        for sense, premise in (('search', 'arena_search_accessible'),
                               ('listen', 'arena_audible')):
            with self.subTest(sense=sense):
                self.session = GeneratedArenaSession(root_seed_factory=lambda: 73111,
                    default_equipment_mode='equipped')
                self.request('/api/generated/profile', {'profile_id': 'none'})
                status, initial = self.request('/api/generated/generate', {
                    'starting_experience': '10000', 'width_cells': '5', 'height_cells': '5',
                    'root_seed': '73111', 'opponent_strategy': 'none',
                    'authored_scenario': 'arena-spot-demo'})
                self.assertEqual(status, 200)
                candidate = self.session.active_candidate
                actor, target = (row.native.being for row in candidate.participants)
                target.current.tags[premise] = False
                if sense == 'search':
                    # Isolate the Being premise check from the separate R77
                    # searchable Brick area in this authored scenario.
                    area = next(candidate.universe.get_object_by_id(identity)
                        for identity in candidate.encounter.non_being_object_list
                        if getattr(candidate.universe.get_object_by_id(identity).current,
                            'obj_type',None)=='Brick')
                    area.current.tags['arena_searchable_area'] = False
                    area.current.tags['arena_search_accessible'] = False
                self.request('/api/generated/run', {})
                self.request('/api/generated/advance', {'seconds': 1})
                before = (candidate.encounter.time, set(candidate.universe.event_history),
                          self.session._rng_cursor.state)
                status, accepted = self.request('/api/generated/' + sense, {'sense': sense})
                self.assertEqual(status, 200)
                self.assertEqual(accepted['discovery_actions'][sense]['status'], 'executing')
                self.assertNotIn(target.id, json.dumps(accepted))
                self.assertNotIn(target.name, json.dumps(accepted))
                self.assertEqual(before[0], candidate.encounter.time)
                self.assertEqual(before[1], set(candidate.universe.event_history))
                self.assertEqual(before[2], self.session._rng_cursor.state)
                pending_wire = self.session.save_encounter_bytes()
                resumed = GeneratedArenaSession(root_seed_factory=lambda: 91)
                resumed_view = resumed.load_encounter_bytes(pending_wire)
                self.assertEqual(resumed_view['time_seconds'], before[0])
                self.assertNotIn(target.id, json.dumps(resumed_view))
                self.assertNotIn(target.name, json.dumps(resumed_view))
                self.assertEqual(resumed._rng_cursor.state, before[2])
                repeated = GeneratedArenaSession(root_seed_factory=lambda: 92)
                repeated.load_encounter_bytes(pending_wire)
                result = None
                for _ in range(6):
                    status, result = self.request('/api/generated/advance', {'seconds': 1})
                    self.assertEqual(status, 200, result)
                    resumed_view = resumed.advance_one_second()
                    repeated_view = repeated.advance_one_second()
                    self.assertEqual(resumed_view['time_seconds'], repeated_view['time_seconds'])
                self.assertEqual(result['discovery_actions'][sense]['outcome'],
                                 'no_discoverable_entity')
                self.assertEqual(resumed_view['discovery_actions'][sense]['outcome'],
                                 'no_discoverable_entity')
                self.assertEqual(repeated_view['discovery_actions'][sense]['outcome'],
                                 'no_discoverable_entity')
                self.assertEqual(resumed._rng_cursor.state, repeated._rng_cursor.state)
                self.assertEqual(resumed._rng_cursor.state, before[2])
                self.assertNotIn(target.id, json.dumps(result))
                self.assertNotIn(target.name, json.dumps(result))
                self.assertEqual(before[2], self.session._rng_cursor.state)
                self.assertNotIn(target.id, candidate.encounter.aware_beings(actor.id))

    def raw_request(self, path, raw, content_type="application/octet-stream"):
        handler_type = make_handler(self.session)
        handler = object.__new__(handler_type)
        handler.path = path
        handler.server = type("FakeServer", (), {"server_port": 8000})()
        handler.wfile = io.BytesIO()
        handler.headers = {"Content-Length": str(len(raw)), "Content-Type": content_type}
        handler.rfile = io.BytesIO(raw)
        result = {}
        handler._send = lambda status, body, content_type="application/json; charset=utf-8": result.update(
            status=status, body=body, content_type=content_type)
        handler.do_POST()
        body = result["body"]
        if result["content_type"].startswith("application/json"):
            body = json.loads(json.dumps(body) if type(body) is not str else body)
        return result["status"], body

    def test_generated_arena_action_program_declares_targeted_throw_by_opaque_handles(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 5051)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        encounter, universe = candidate.encounter, candidate.universe
        player.current.abilities.set_ability("STR", 14)
        player.current.abilities.set_ability("DEX", 14)
        player.set_skill_level(universe.library.skill_dictionary, "throw", 1)
        projectile_id = universe.make_object_for_being(player.id, "Rock", "Scenario Rock")
        encounter.add_object(projectile_id)
        universe.get_object_by_id(projectile_id).current.weight = 5.0
        # Generate has already activated a time-zero Arena. The player may
        # choose this Throw immediately; Run/Delay is not initialization.
        view = self.session.public_view()
        target_row = next(row for row in view["entities"]
                          if row["category"] == "being" and row["name"].startswith(target.name))
        projectile_row = next(row for row in view["character"]["inventory"]["items"]
                              if row["name"] == "Scenario Rock")
        inspected = self.session.inspect_entity({"handle": target_row["handle"]})
        throw_row = next(row for row in inspected["action_catalog"]["entries"]
                         if row["name"] == "throw")
        self.assertEqual(throw_row["status"], "available")
        self.assertEqual(throw_row["target"]["handle"], target_row["handle"])
        self.assertEqual(throw_row["projectiles"][0]["handle"], projectile_row["handle"])
        self.assertEqual(throw_row["projectiles"][0]["preparation_seconds"], 4)
        limits = throw_row["projectiles"][0]["strategy_limits"]
        self.assertGreaterEqual(limits["pool"], 2)
        self.assertGreaterEqual(limits["timing"], 1)
        self.assertEqual(limits["attack_base_level"], 1)
        self.assertEqual(limits["base_duration_seconds"], 4)
        self.assertEqual(limits["adjusted_duration_by_timing"]["1"], 3)
        self.assertEqual(throw_row["duration_seconds"], 4)
        self.assertEqual(throw_row["display_name"], "Throw (4 s)")
        _, page = self.request("/")
        self.assertIn("delete item.projectile_name", page)
        self.assertIn("delete item.weapon_name", page)
        self.assertIn("delete item.ammunition_name", page)
        self.assertIn("strategy_limits:projectile.strategy_limits", page)
        self.assertIn("c.strategy_limits.pool", page)
        self.assertIn("Attack level ${c.strategy_limits.attack_base_level+values.attack}", page)
        self.assertIn("Duration ${duration}s", page)
        state_before = encounter.time, tuple(encounter.pending_action_list)
        status, refused = self.request("/api/generated/action-program", {"components": [{
            "kind": "throw", "handle": target_row["handle"],
            "projectile_handle": projectile_row["handle"],
            "strategy": {"attack": limits["pool"] + 1}}]})
        self.assertIn(status, (400, 409), refused)
        self.assertIn("pool", json.dumps(refused).casefold(), refused)
        self.assertEqual((encounter.time, tuple(encounter.pending_action_list)), state_before)
        status, result = self.request("/api/generated/action-program", {"components": [{
            "kind": "throw", "handle": target_row["handle"],
            "projectile_handle": projectile_row["handle"],
            "strategy": {"attack": 1, "timing": 1}}]})
        self.assertEqual(status, 200, result)
        action = next(member.action for record in encounter._choice_book._choices.values()
                      for member in record.members if type(member.action) is ThrowAction)
        self.assertIs(type(action), ThrowAction)
        self.assertEqual(action.target_id, target.id)
        self.assertEqual(action.instrument_id, projectile_id)
        self.assertNotIn(target.id, json.dumps(result))
        self.assertNotIn(projectile_id, json.dumps(result))
        self.assertEqual(action.end_time - action.start_time, 3)
        self.assertEqual(action.strategy.attack, 1)
        self.assertEqual(action.strategy.timing, 1)
        encounter.step(2)
        self.assertIsNone(action.resolution)
        encounter.step(1)
        flight = universe.get_object_by_id(projectile_id).__dict__["_projectile_flight"]
        self.assertEqual(flight.release_time, 3)
        self.assertEqual(action.resolution.outcome, "released")
        self.assertEqual(flight.target_id, target.id)
        self.assertGreater(math.dist(flight.landing_position.as_tuple(),
                                     target.get_position().as_tuple()), 0)
        self.assertEqual(flight.accuracy_model, "estimated-throw-rayleigh-d100-v1")
        release_view = self.session.public_view()
        self.assertFalse(any(row["handle"] == projectile_row["handle"]
            for row in release_view["entities"]))
        hp_before_impact = target.current.hit_points
        encounter.step(1)
        flight = universe.get_object_by_id(projectile_id).__dict__["_projectile_flight"]
        self.assertIn(flight.impact_outcome, ("hit", "accurate_no_contact"))
        if flight.impact_outcome == "hit":
            self.assertLess(target.current.hit_points, hp_before_impact)
        else:
            self.assertEqual(target.current.hit_points, hp_before_impact)
            state = universe.get_object_by_id(projectile_id).__dict__["_atomic_projectile_history"][-1]
            if flight.impact_outcome == "miss":
                self.assertIn(state.miss_direction, range(1, 9))
            else:
                self.assertEqual(flight.impact_outcome, "accurate_no_contact")
                self.assertIsNone(state.miss_direction)
        impact_view = self.session.public_view()
        observed_projectile = next(row for row in impact_view["projectiles"]
            if row["handle"] == projectile_row["handle"])
        self.assertEqual(observed_projectile["outcome"],
                         flight.impact_outcome)
        visible_projectile = next((row for row in impact_view["entities"]
            if row["handle"] == projectile_row["handle"]), None)
        if visible_projectile is not None:
            self.assertEqual(visible_projectile["projectile"]["status"],
                             visible_projectile["present_state"])
            if visible_projectile["currently_observable"]:
                self.assertEqual(visible_projectile["projectile"]["outcome"],
                                 flight.impact_outcome)
        from examples.arena_web import _GENERATED_PAGE
        self.assertIn("Observed projectile outcome", _GENERATED_PAGE)

    def test_generated_arena_targeted_throw_miss_records_direction_without_destination(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 5051)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        encounter, universe = candidate.encounter, candidate.universe
        projectile_id = universe.make_object_for_being(player.id, "Rock", "Scenario Rock")
        encounter.add_object(projectile_id)
        # Exercise the same immediately playable time-zero state as the Arena.
        self.session._rng_cursor.state = random.Random(168).getstate()
        view = self.session.public_view()
        target_row = next(row for row in view["entities"]
            if row["category"] == "being" and row["name"].startswith(target.name))
        projectile_row = next(row for row in view["character"]["inventory"]["items"]
            if row["name"] == "Scenario Rock")
        status, _ = self.request("/api/generated/action-program", {"components": [{
            "kind": "throw", "handle": target_row["handle"],
            "projectile_handle": projectile_row["handle"]}]})
        self.assertEqual(status, 200)
        encounter.step(6)
        object_data = universe.get_object_by_id(projectile_id).__dict__
        flight = object_data["_projectile_flight"]
        state = object_data["_atomic_projectile_history"][-1]
        self.assertEqual(flight.impact_outcome, "accurate_no_contact")
        self.assertIsNone(flight.miss_direction)
        self.assertIsNone(state.miss_direction)
        self.assertEqual(state.impact_damage, 0)
        self.assertEqual(state.position.as_tuple(),
            flight.position_at(encounter.time).as_tuple())
        player_projectile = next(row for row in self.session.public_view()["projectiles"]
            if row["handle"] == projectile_row["handle"])
        self.assertIn(player_projectile["status"], ("landed", "in_flight"))
        self.assertIsNone(player_projectile["miss_direction"])

    def test_generated_arena_declares_a_held_dagger_throw_by_opaque_handles(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 5051)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        encounter, universe = candidate.encounter, candidate.universe
        weapon_id = universe.make_weapon_for_being(player.id, "Dagger", "Scenario Dagger")
        player.set_body_part_holds_object("right hand", weapon_id)
        encounter.add_object(weapon_id)
        # The loaded/generated Arena is active at time zero; no Delay is
        # required before selecting a native Throw.
        view = self.session.public_view()
        target_row = next(row for row in view["entities"]
            if row["category"] == "being" and row["name"].startswith(target.name))
        weapon_row = next(row for row in view["character"]["inventory"]["items"]
            if row["name"] == "Scenario Dagger")
        self.assertIn("readied in right hand", weapon_row["status"])
        status, result = self.request("/api/generated/action-program", {"components": [{
            "kind": "throw", "handle": target_row["handle"],
            "projectile_handle": weapon_row["handle"]}]})
        self.assertEqual(status, 200, result)
        action = next(member.action for record in encounter._choice_book._choices.values()
            for member in record.members if type(member.action) is ThrowAction)
        self.assertEqual(action.instrument_id, weapon_id)
        self.assertNotIn(weapon_id, json.dumps(result))

    def test_generated_arena_offers_thrown_coup_de_grace_for_eligible_aware_target(self):
        from dataclasses import replace
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 5051)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        encounter, universe = candidate.encounter, candidate.universe
        player.set_position(CartesianPosition(1.0, 1.0, 0.0))
        target.set_position(CartesianPosition(1.5, 1.0, 0.0))
        target.current.hit_points = 0
        ledger = player._arena_perception_ledger
        evidence = replace(ledger._current[target.id], position=target.get_position())
        ledger._current[target.id] = evidence
        ledger._history = [evidence if row.entity_id == target.id else row
                           for row in ledger._history]
        weapon_id = universe.make_weapon_for_being(player.id, "Dagger", "Coup Dagger")
        player.set_body_part_holds_object("right hand", weapon_id)
        encounter.add_object(weapon_id)
        # Native Coup de grace Throw can be selected as the first Action.
        view = self.session.public_view()
        target_row = next(row for row in view["entities"]
            if row["category"] == "being" and row["name"].startswith(target.name))
        weapon_row = next(row for row in view["character"]["inventory"]["items"]
            if row["name"] == "Coup Dagger")
        inspected = self.session.inspect_entity({"handle": target_row["handle"]})
        throw_row = next(row for row in inspected["action_catalog"]["entries"]
            if row["name"] == "throw")
        deflect_row = next(row for row in inspected["action_catalog"]["entries"]
            if row["name"].casefold().startswith("deflect"))
        shoot_row = next(row for row in inspected["action_catalog"]["entries"]
            if row["name"].casefold().startswith("shoot"))
        player.set_skill_level(universe.library.skill_dictionary,
            "unarmed combat", 1)
        inspected = self.session.inspect_entity({"handle": target_row["handle"]})
        deflect_row = next(row for row in inspected["action_catalog"]["entries"]
            if row["name"] == "Deflect")
        self.assertIn("One-second preparation", deflect_row["reason"])
        self.assertIn("No held launcher and compatible carried ammunition",
                      shoot_row["reason"])
        time_before_deflect = encounter.time
        rng_before_deflect = self.session._rng_cursor.state
        pending_before_deflect = tuple(encounter.pending_action_list)
        status, refusal = self.request("/api/generated/action-program", {"components": [{
            "kind": "deflect", "handle": target_row["handle"]}]})
        self.assertEqual(status, 409)
        self.assertIn("malformed selectors", refusal["error"])
        self.assertEqual(encounter.time, time_before_deflect)
        self.assertEqual(tuple(encounter.pending_action_list), pending_before_deflect)
        self.assertEqual(self.session._rng_cursor.state, rng_before_deflect)
        status, refusal = self.request("/api/generated/action-program", {"components": [{
            "kind": "shoot", "handle": target_row["handle"]}]})
        self.assertEqual(status, 409)
        self.assertIn("held launcher", refusal["error"])
        self.assertEqual(encounter.time, time_before_deflect)
        self.assertEqual(tuple(encounter.pending_action_list), pending_before_deflect)
        self.assertEqual(self.session._rng_cursor.state, rng_before_deflect)
        dagger_option = next(row for row in throw_row["projectiles"]
            if row["handle"] == weapon_row["handle"])
        self.assertTrue(dagger_option["coup_de_grace"])
        status, result = self.request("/api/generated/action-program", {"components": [{
            "kind": "throw", "handle": target_row["handle"],
            "projectile_handle": weapon_row["handle"], "coup_de_grace": True}]})
        self.assertEqual(status, 200, result)
        action = next(member.action for record in encounter._choice_book._choices.values()
            for member in record.members if type(member.action) is ThrowAction)
        self.assertTrue(action.coup_de_grace)


    def test_general_action_program_http_accepts_sequential_and_validated_overlap(self):
        from dataclasses import replace
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261116,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Native ordered program added to the draft", page)
        self.assertIn("Fixed Shoot aim ${axis} in meters", page)
        self.assertIn("Fixed Shoot aim radius in meters", page)
        self.assertNotIn('window.prompt("Fixed world-space aim point', page)
        self.assertIn("/api/generated/action-program", page)
        self.assertIn("action.name==='Cancel Action program'", page)
        self.assertIn("button.addEventListener('click',abortMultipleAction)", page)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        player.set_position(CartesianPosition(1.0, 1.0, 0))
        target.set_position(CartesianPosition(1.1, 1.0, 0))
        target.set_hex_facing(nearest_facing((player.get_position().x-target.get_position().x,
            player.get_position().y-target.get_position().y,0)))
        evidence = replace(player._arena_perception_ledger._current[target.id],
                           position=target.get_position())
        player._arena_perception_ledger._current[target.id] = evidence
        player._arena_perception_ledger._history = [evidence if row.entity_id == target.id else row
            for row in player._arena_perception_ledger._history]
        encounter.mark_aware(player.id, target.id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        handle = self.session._view_handles[target.id]
        before_rng = self.session._rng_cursor.state
        overlapping = {"components": [
            {"kind": "touch", "handle": handle, "priority_penalty": 0},
            {"kind": "touch", "handle": handle, "priority_penalty": 3}]}
        status, refusal = self.request("/api/generated/action-program", overlapping)
        self.assertEqual(status, 409)
        self.assertIn("Multi-action skill", refusal["error"])
        self.assertEqual(self.session._rng_cursor.state, before_rng)
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "multi-action", 1)
        sequential = {"components": [
            {"kind": "touch", "handle": handle, "start_offset_seconds": 0,
             "strategy": {"attack": 0, "defense": 0, "timing": 0, "extra_damage": 0}},
            {"kind": "touch", "handle": handle, "start_offset_seconds": 1}]}
        status, accepted = self.request("/api/generated/action-program", sequential)
        self.assertEqual(status, 200, accepted)
        record = next(row for row in encounter._choice_book._choices.values()
                      if len(row.members) == 2 and all(m.action.event_type == "touch" for m in row.members))
        self.assertEqual(tuple((m.action.start_time, m.action.end_time, m.priority_penalty)
                               for m in record.members), ((0, 1, None), (1, 2, None)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ordered-program.json"
            path.write_bytes(self.session.save_encounter_bytes())
            code = ("import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:3); s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "e=s.active_candidate.encounter; r=next(r for r in e._choice_book._choices.values() if len(r.members)==2); "
                "print(json.dumps({'state':r.view.state,'members':[(m.action.start_time,m.action.end_time,m.priority_penalty) for m in r.members]}))")
            env = dict(os.environ, PYTHONPATH=os.pathsep.join((
                str(ROOT.parent / "npc-generator"), str(ROOT / "src"),
                str(ROOT / "examples"))))
            restored = subprocess.run([sys.executable, "-B", "-c", code, str(path)],
                cwd=ROOT, env=env, check=True, capture_output=True, text=True)
        restored_program = json.loads(restored.stdout)
        self.assertEqual(restored_program, {"state": "accepted",
            "members": [[0, 1, None], [1, 2, None]]})
        self.assertEqual(self.request("/api/generated/multiple-actions/abort", {})[0], 200)
        self.assertFalse(any(row.view.id == record.view.id
            for row in encounter._choice_book._choices.values()))

    def test_general_action_program_cancels_running_sequential_members(self):
        from dataclasses import replace
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261118,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        self.assertEqual(self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})[0], 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        player.set_position(CartesianPosition(1.0, 1.0, 0))
        target.set_position(CartesianPosition(1.1, 1.0, 0))
        target.set_hex_facing(nearest_facing((player.get_position().x-target.get_position().x,
            player.get_position().y-target.get_position().y,0)))
        evidence = replace(player._arena_perception_ledger._current[target.id],
                           position=target.get_position())
        player._arena_perception_ledger._current[target.id] = evidence
        player._arena_perception_ledger._history = [evidence if row.entity_id == target.id else row
            for row in player._arena_perception_ledger._history]
        encounter.mark_aware(player.id, target.id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        handle = self.session._view_handles[target.id]
        status, _ = self.request("/api/generated/action-program", {"components": [
            {"kind": "touch", "handle": handle},
            {"kind": "touch", "handle": handle, "start_offset_seconds": 1}]})
        self.assertEqual(status, 200)
        record = next(row for row in encounter._choice_book._choices.values()
                      if len(row.members) == 2 and all(m.action.event_type == "touch" for m in row.members))
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        record = encounter._choice_book._choices[record.view.id]
        self.assertEqual(record.view.state, "executing")
        remaining = [aid for aid in record.view.action_ids if aid in encounter.pending_action_list]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(self.request("/api/generated/multiple-actions/abort", {})[0], 200)
        self.assertFalse(any(aid in encounter.pending_action_list for aid in record.view.action_ids))
        self.assertIn(remaining[0], encounter.cancelled_action_list)

    def test_general_action_program_composes_mixed_duration_touch_and_melee(self):
        from dataclasses import replace
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261117,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "multi-action", 1)
        player.set_ability("dexterity", 12)
        target.set_position(CartesianPosition(player.get_position().x + 0.1,
            player.get_position().y, player.get_position().z))
        target.set_hex_facing(nearest_facing((player.get_position().x-target.get_position().x,
            player.get_position().y-target.get_position().y,0)))
        ledger = player._arena_perception_ledger
        evidence = replace(ledger._current[target.id], position=target.get_position())
        ledger._current[target.id] = evidence
        ledger._history = [evidence if row.entity_id == target.id else row for row in ledger._history]
        encounter.mark_aware(player.id, target.id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        handle = self.session._view_handles[target.id]
        status, accepted = self.request("/api/generated/action-program", {"components": [
            {"kind": "touch", "handle": handle, "priority_penalty": 0},
            {"kind": "melee", "handle": handle, "motion": "thrust",
             "priority_penalty": 3,
             "strategy": {"attack": 0, "defense": 0, "timing": 1, "extra_damage": 0}}]})
        self.assertEqual(status, 200, accepted)
        record = next(row for row in encounter._choice_book._choices.values()
            if len(row.members) == 2 and any(member.priority_penalty is not None for member in row.members))
        touch, strike = (member.action for member in record.members)
        self.assertEqual((touch.event_type, strike.event_type), ("touch", "thrust"))
        self.assertEqual(touch.start_time, strike.start_time)
        self.assertEqual(touch.end_time-touch.start_time, 1)
        self.assertGreater(strike.end_time-strike.start_time, 1)
        self.assertEqual(strike.strategy.timing, 1)
        self.assertEqual(record.view.state, "accepted")
        projected = self.session._view_unlocked()["action_programs"]
        mixed_program = next(program for program in projected
            if [component["name"] for component in program["components"]]
                == ["Touch", "Thrust"])
        self.assertEqual(mixed_program["status"], "accepted")
        self.assertEqual([component["name"] for component in mixed_program["components"]],
                         ["Touch", "Thrust"])
        self.assertEqual([component["priority_penalty"] for component in mixed_program["components"]],
                         [0, 3])
        # PT-061 requires a stable committed identity rather than label-based
        # reconstruction when simultaneous Actions share display labels.
        projected_members = next(program for program in projected
            if [component["name"] for component in program["components"]]
                == ["Touch", "Thrust"])["components"]
        self.assertEqual([component["commitment_id"] for component in projected_members],
                         [touch.id, strike.id])
        with tempfile.TemporaryDirectory() as directory:
            accepted_path=Path(directory)/"accepted-program.json"
            running_path=Path(directory)/"running-mixed-program.json"
            aborted_path=Path(directory)/"aborted-program.json"
            accepted_path.write_bytes(self.session.save_encounter_bytes())
            env=dict(os.environ,PYTHONPATH=os.pathsep.join((str(ROOT.parent/'npc-generator'),
                str(ROOT/'src'),str(ROOT/'examples'),os.environ.get('PYTHONPATH',''))))
            advance_code=("import sys;from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession();s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
                "e=s.active_candidate.encounter;b=e._choice_book;"
                "r=next(r for r in b._choices.values() if len(r.members)==2);"
                "assert r.view.state=='accepted';s.advance_one_second();"
                "r=next(r for r in b._choices.values() if len(r.members)==2);"
                "assert r.view.state=='executing' and len([a for a in r.view.action_ids if a in e.pending_action_list])==1;"
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes());print('fresh-running-mixed')")
            first=subprocess.run([sys.executable,'-B','-c',advance_code,str(accepted_path),str(running_path)],
                cwd=ROOT,env=env,capture_output=True,text=True,check=False,timeout=60)
            self.assertEqual(first.returncode,0,first.stderr);self.assertEqual(first.stdout.strip(),'fresh-running-mixed')
            cancel_code=("import sys;from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession();s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
                "e=s.active_candidate.encounter;r=next(r for r in e._choice_book._choices.values() if len(r.members)==2);"
                "assert r.view.state=='executing';s.cancel_multiple_action({});"
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes());print('fresh-aborted')")
            second=subprocess.run([sys.executable,'-B','-c',cancel_code,str(running_path),str(aborted_path)],
                cwd=ROOT,env=env,capture_output=True,text=True,check=False,timeout=60)
            self.assertEqual(second.returncode,0,second.stderr);self.assertEqual(second.stdout.strip(),'fresh-aborted')
            verify_code=("import json,sys;from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession();s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
                "e=s.active_candidate.encounter;r=next(r for r in e._choice_book._choices.values() if len(r.members)==2);"
                "print(json.dumps({'pending':sorted(e.pending_action_list),'cancelled':sorted(e.cancelled_action_list),"
                "'states':[e._choice_book._states[a] for a in r.view.action_ids]}))")
            final=subprocess.run([sys.executable,'-B','-c',verify_code,str(aborted_path)],
                cwd=ROOT,env=env,capture_output=True,text=True,check=False,timeout=60)
            self.assertEqual(final.returncode,0,final.stderr)
            restored_abort=json.loads(final.stdout)
            self.assertFalse(set(record.view.action_ids).intersection(restored_abort['pending']))
            self.assertEqual(restored_abort['states'],['finished','cancelled'])
        for _ in range(3):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        cycles = [row for row in encounter._choice_book._choices.values()
                  if row.origin == "multiple-action-cycle"]
        self.assertEqual(len(cycles), 1, [(row.view.state, row.origin,
            [(member.action.event_type, member.action.start_time, member.action.end_time)
             for member in row.members]) for row in encounter._choice_book._choices.values()])
        self.assertEqual(cycles[0].view.first_start, 3)
        self.assertTrue(all(member.action.id not in record.view.action_ids
                            for member in cycles[0].members))
        self.assertIsNotNone(touch.resolution)
        self.assertIsNotNone(strike.resolution)
        self.assertEqual(self.request("/api/generated/multiple-actions/abort", {})[0], 200)
        self.assertTrue(all(action_id not in encounter.pending_action_list
                            for action_id in cycles[0].view.action_ids))

    def test_generate_page_exposes_profile_chooser_upload_and_native_equipment_mode(self):
        status, html = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('id="encounterMode"', html)
        self.assertIn('value="arena_vs_arena">Arena vs Arena (spectator)', html)
        self.assertIn('id="strategyA"', html)
        self.assertIn('id="strategyB"', html)
        self.assertIn("Run up to 10 seconds", html)
        self.assertIn("Pause run", html)
        self.assertIn("hideControlLabel('rate',!manual)", html)
        self.assertIn("hideControlLabel('facingPolicy',!manual)", html)
        self.assertIn("$('encounterMode').value=s.encounter_mode", html)
        self.assertIn('id="groundProfile"', html)
        self.assertIn('id="groundProfileFile"', html)
        self.assertIn('id="equipmentMode"', html)
        self.assertIn("/api/generated/profile-upload", html)
        status, catalog = self.request("/api/generated/profiles")
        self.assertEqual(status, 200)
        self.assertEqual({row["profile_id"] for row in catalog["profiles"]}, {
            "none", "empty", "universe-arena-starter-ground-equipment",
            "universe-arena-physical-archery", "all_swords",
            "one_random_per_weapon_group"})
        archery_profile = next(row for row in catalog["profiles"]
            if row["profile_id"] == "universe-arena-physical-archery")
        self.assertEqual(archery_profile["count_per_encounter"], 11)
        self.assertEqual(archery_profile["type_counts"]["Shortbow"], 1)
        self.assertEqual(archery_profile["type_counts"]["Repeating crossbow"], 1)
        self.assertEqual(archery_profile["type_counts"]["Bolt, repeating crossbow"], 6)
        self.assertEqual(self.request("/api/generated/profile", {
            "profile_id": "universe-arena-physical-archery"})[0], 200)
        profile = (ROOT / "tests" / "fixtures" / "arena" / "empty.json").read_bytes()
        status, uploaded = self.raw_request("/api/generated/profile-upload", profile)
        self.assertEqual(status, 200)
        self.assertTrue(uploaded["selected_profile_id"].startswith("uploaded:"))
        self.assertEqual(uploaded["preview"]["count_per_encounter"], 0)
        self.assertEqual(self.raw_request("/api/generated/profile-upload", profile,
            "text/plain")[0], 409)
        invalid = b'{"format":"wrong","schema_version":1}'
        self.assertEqual(self.raw_request("/api/generated/profile-upload", invalid)[0], 409)
        self.assertEqual(self.request("/api/generated/profile", {
            "profile_id": "universe-arena-physical-archery"})[0], 200)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "8", "height_cells": "8",
            "ground_equipment": "starter", "equipment_mode": "unequipped",
            "root_seed": "20261120"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        self.assertEqual(len(candidate.ground_objects), 11)
        realized = [candidate.universe.get_object_by_id(row.native_object_id)
                    for row in candidate.ground_objects]
        self.assertEqual(sum(obj.current.obj_type == "Repeating crossbow"
                             for obj in realized), 1)
        self.assertEqual(sum(obj.current.obj_type == "Bolt, repeating crossbow"
                             for obj in realized), 6)
        self.assertEqual(generated["state"], "active")

    def test_generate_accepts_reproducible_seed_and_explicit_optional_size_facts(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('id="rootSeed"', page)
        self.assertIn('id="playerSize"', page)
        self.assertIn('id="opponentSize"', page)
        status, view = self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "5", "height_cells": "5",
            "root_seed": "20261107", "size_categories": {"player":"medium","opponent":"medium"}})
        self.assertEqual(status, 200)
        candidate=self.session.active_candidate
        self.assertEqual(candidate.root_seed,20261107)
        self.assertEqual(candidate.participants[0].native.being.size_category,"medium")
        self.assertEqual(candidate.participants[1].native.being.size_category,"medium")
        wire=self.session.save_encounter_bytes()
        restored=GeneratedArenaSession(root_seed_factory=lambda:99)
        restored.load_encounter_bytes(wire)
        self.assertEqual(restored.active_candidate.participants[0].native.being.size_category,"medium")
        self.assertEqual(restored.active_candidate.participants[1].native.being.size_category,"medium")
        bad=self.request("/api/generated/generate", {
            "starting_experience":"1000","width_cells":"5","height_cells":"5",
            "size_categories":{"player":"medium","opponent":"invalid"}})
        self.assertEqual(bad[0],409)

    def test_target_free_dodge_preparation_http_route_and_shipped_browser_controls(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('value="defense_only"', page)
        self.assertIn('Defense only (native Dodge)', page)
        self.assertIn("function submitDodge(handle)", page)
        self.assertIn("/api/generated/dodge", page)
        self.assertIn("actionDodge", page)
        self.assertIn("Retained native Dodge assigned", page)
        self.assertIn("Native Dodge preparation accepted", page)
        self.assertIn("function submitBlock(handle,shieldHandle,size_points=0,timing_points=0)", page)
        self.assertIn("/api/generated/block", page)
        self.assertIn("actionBlock", page)
        self.assertIn("function submitYield(handle)", page)
        self.assertIn("/api/generated/parry", page)
        self.assertIn("/api/generated/yield", page)
        self.assertIn("actionYield", page)

        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261107,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        self.assertEqual(generated["opponent_strategy"], "none")
        status, activated = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        self.assertTrue(activated["advance_available"])
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        active = activated
        handle = next(row["handle"] for row in active["entities"]
                      if row["category"] == "being")
        status, selected = self.request("/api/generated/inspect", {"handle": handle})
        self.assertEqual(status, 200)
        dodge = next(row for row in selected["action_catalog"]["entries"]
                     if row["name"] == "Dodge")
        self.assertEqual(dodge["status"], "available")
        self.assertNotIn("target_action_id", json.dumps(dodge))
        self.assertEqual(dodge["strategy_limits"]["pool"], dodge["strategy_pool"])
        self.assertEqual(dodge["strategy_limits"]["attack"], 0)
        self.assertEqual(dodge["strategy_limits"]["defense_base_level"], 0)
        self.assertEqual(dodge["strategy_limits"]["adjusted_duration_by_timing"]["0"], 2)
        block = next(row for row in selected["action_catalog"]["entries"]
                     if row["name"] == "Block")
        self.assertEqual(block["status"], "unavailable")
        self.assertIn("No native shield is equipped", block["reason"])
        self.assertEqual(block["shields"], [])
        block_status, refusal = self.request("/api/generated/block", {
            "handle": handle, "shield_handle": "not-an-equipped-shield"})
        self.assertEqual(block_status, 409)
        self.assertIn("actually equipped native shield", refusal["error"])
        yielding = next(row for row in selected["action_catalog"]["entries"]
                        if row["name"] == "Yield")
        self.assertEqual(yielding["status"], "unavailable")
        self.assertIn("destination away from the attacker", yielding["reason"])
        yield_status, refusal = self.request("/api/generated/yield", {"handle": handle})
        self.assertEqual(yield_status, 409)
        self.assertIn("Choose a native destination away", refusal["error"])
        pool = MeleeDefense.dodge_strategy_pool(
            self.session.active_candidate.participants[0].native.being,
            self.session.active_candidate.universe)
        status, accepted = self.request("/api/generated/dodge", {"defense": pool, "timing": 0})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["defense_action"]["status"], "accepted")
        self.assertNotIn("target_action_id", json.dumps(accepted))
        self.assertNotIn("arena-opponent-dodge", json.dumps(accepted))
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        status, ready = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(ready["defense_action"]["status"], "ready")

    def test_target_free_parry_preparation_uses_native_http_session_route(self):
        status, view = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        weapon_id = next(iter(player.armed_with(candidate.universe).values()))
        weapon = candidate.universe.get_object_by_id(weapon_id)
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                      weapon.original.obj_type, 2)
        weapon_handle = self.session._view_handles[weapon_id]
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        status, accepted = self.request("/api/generated/parry", {
            "weapon_handle": weapon_handle, "motion": "thrust"})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["defense_action"]["status"], "accepted")
        defense = self.session._latest_melee_defense(candidate, player)
        self.assertIsNone(defense.target_action_id)
        self.assertEqual(defense.parry_motion, "thrust")
        self.assertEqual(accepted["defense_action"]["duration_seconds"], max(1, weapon.Tt() - 1))

    def test_r74_unarmed_parry_is_exposed_and_prepared_through_native_http_route(self):
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261127,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        page_status, page = self.request("/")
        self.assertEqual(page_status, 200)
        self.assertIn("actionParryUnarmed", page)
        self.assertIn("submitParry({hand:choice.value})", page)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "unarmed combat", 2)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        catalog = self.session._view_unlocked()["action_catalog"]
        unarmed = next(row for row in catalog["entries"]
            if row["action_id"] == "parry-unarmed")
        self.assertEqual(unarmed["status"], "available")
        status, accepted = self.request("/api/generated/parry", {"hand": "left hand"})
        self.assertEqual(status, 200, accepted)
        defense = self.session._latest_melee_defense(candidate, player)
        self.assertEqual(defense.parry_hand, "left hand")
        self.assertEqual(accepted["defense_action"]["duration_seconds"], 3)

    def test_r74_in_situ_facing_and_posture_are_selectable_native_http_actions(self):
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261128,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        player = self.session.active_candidate.participants[0].native.being
        player.set_posture("lying")
        player.set_skill_level(self.session.active_candidate.universe.get_skill_dictionary(), "tumble", 1)
        player.set_skill_level(self.session.active_candidate.universe.get_skill_dictionary(),
            "multi-action", 1)
        start = player.get_position()
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        catalog = self.session._view_unlocked()["action_catalog"]["entries"]
        facing = next(row for row in catalog if row["name"] == "Change facing")
        posture = next(row for row in catalog if row["name"] == "Change posture")
        self.assertEqual(facing["status"], "available")
        self.assertEqual(posture["status"], "available")
        status, composed = self.request("/api/generated/action-program", {"components": [
            {"kind": "in-situ-position", "action": "change facing", "value": 6}]})
        self.assertEqual(status, 200, composed)
        pending = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 7)
        restored.load_encounter_bytes(pending)
        self.session = restored
        player = restored.active_candidate.participants[0].native.being
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(player.hex_facing, 6)
        self.assertEqual(player.get_position(), start)
        # The UI-facing selector must preserve the legitimate zero value and
        # a noncardinal heading across successive native boundaries as well.
        for heading in (3, 0):
            status, composed = self.request("/api/generated/action-program", {"components": [
                {"kind": "in-situ-position", "action": "change facing", "value": heading}]})
            self.assertEqual(status, 200, composed)
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
            self.assertEqual(player.hex_facing, heading)
            self.assertEqual(player.get_position(), start)
        self.assertEqual(self.request("/api/generated/in-situ-position", {
            "action": "change posture", "value": "standing"})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(player.get_posture(), "standing")
        self.assertEqual(player.get_position(), start)
        page_status, page = self.request("/")
        self.assertEqual(page_status, 200)
        self.assertIn('kind="in-situ-position"', page)

    def test_generated_multiple_grapple_break_program_uses_native_choice_and_abort(self):
        from action import Action
        from action_evaluation import RandomDraw, _ProvisionalRandom
        from dataclasses import replace
        from physical_contact import active_contact_state

        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261115,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("submitMultipleGrappleBreak", page)
        self.assertIn("/api/generated/multiple-contact", page)
        self.assertIn("Multiple contact action order", page)
        self.assertIn("Multiple contact priority allocation", page)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        for being in (player, target):
            being.current.body_parts["left hand"] = None
            being.current.body_parts["right hand"] = None
            being.current.skills.skills["improved grapple"] = 3
            being.set_ability("strength", 10)
            being.size_category = "medium"
            being.set_posture("standing")
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "multi-action", 1)
        player.set_position(CartesianPosition(1.0, 1.0, 0))
        target.set_position(CartesianPosition(1.1, 1.0, 0))
        target.set_hex_facing(nearest_facing((player.get_position().x - target.get_position().x,
            player.get_position().y - target.get_position().y, 0)))
        ledger = player._arena_perception_ledger
        evidence = replace(ledger._current[target.id], position=target.get_position())
        ledger._current[target.id] = evidence
        ledger._history = [evidence if row.entity_id == target.id else row
                           for row in ledger._history]
        encounter.mark_aware(target.id, player.id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        # Run is a normal one-second Action, not an Encounter activation
        # shortcut. Resolve it before declaring the Touch Actions below.
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        target_handle = self.session._view_handles[target.id]
        self.assertEqual(self.request("/api/generated/touch", {"handle": target_handle})[0], 200)
        touch_player = self.session._player_touch_action(candidate, player)
        touch_target = Action(candidate.universe, encounter.time, encounter.time + 1,
                              "touch", target.id, player.id, None)
        encounter.schedule_action(touch_target)

        touch_values = {touch_player.id: iter((20, 1)), touch_target.id: iter((20, 1))}
        def touch_roll(context, dice):
            value = next(touch_values[context.action_id])
            context.trace.append(RandomDraw(context.action_id, dice,
                int(dice[2:].split("+")[0]), value))
            return value
        with patch.object(_ProvisionalRandom, "roll", touch_roll):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(touch_player.resolution.outcome, "touched")
        self.assertEqual(touch_target.resolution.outcome, "touched")

        self.assertEqual(self.request("/api/generated/grappling", {
            "action": "grab", "handle": target_handle, "hand": "left hand"})[0], 200)
        grab_target = Action(candidate.universe, encounter.time, encounter.time + 1,
                             "grab", target.id, player.id, None)
        grab_target.touch_action_id = touch_target.id
        grab_target.grab_hand = "left hand"
        encounter.schedule_action(grab_target)
        grab_player = next(member.action for record in encounter._choice_book._choices.values()
                           for member in record.members if member.action.event_type == "grab"
                           and member.action.actor_id == player.id)
        grab_values = {grab_player.id: iter((6, 6, 6, 1, 1, 1)),
                       grab_target.id: iter((6, 6, 6, 1, 1, 1))}
        def grab_roll(context, dice):
            value = next(grab_values[context.action_id])
            context.trace.append(RandomDraw(context.action_id, dice,
                int(dice[2:].split("+")[0]), value))
            return value
        with patch.object(_ProvisionalRandom, "roll", grab_roll):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(grab_player.resolution.outcome, "success")
        self.assertEqual(grab_target.resolution.outcome, "success")
        self.assertEqual(len(active_contact_state(encounter)[0]), 2)

        status, selected = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(status, 200)
        program_row = next(row for row in selected["action_catalog"]["controls"]
                           if row["name"] == "Multiple Grapple + Break hold")
        self.assertEqual(program_row["status"], "available", program_row["reason"])
        choices_before = encounter.choice_state
        rng_before = self.session._rng_cursor.state
        invalid_status, refusal = self.request("/api/generated/multiple-contact", {
            "handle": target_handle, "actions": ["grapple", "break hold"],
            "priorities": [0, 4]})
        self.assertEqual(invalid_status, 409)
        self.assertIn("adopted priorities", refusal["error"])
        self.assertEqual(encounter.choice_state, choices_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)

        status, accepted = self.request("/api/generated/multiple-contact", {
            "handle": target_handle, "actions": ["grapple", "break hold"],
            "priorities": [0, 3]})
        self.assertEqual(status, 200, accepted)
        record = next(row for row in encounter._choice_book._choices.values()
                      if any(member.priority_penalty is not None and
                             member.action.actor_id == player.id for member in row.members))
        self.assertEqual(tuple(member.action.event_type for member in record.members),
                         ("grapple", "break hold"))
        self.assertEqual(tuple(member.priority_penalty for member in record.members), (0, 3))
        grapple, break_hold = (member.action for member in record.members)
        self.assertEqual((grapple.end_time - grapple.start_time,
                          break_hold.end_time - break_hold.start_time), (6, 1))
        program_wire = self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            program_path = Path(directory) / "multiple-grapple-break.json"
            program_path.write_bytes(program_wire)
            restore_code = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:1); "
                "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "e=s.active_candidate.encounter; "
                "r=next(r for r in e._choice_book._choices.values() "
                "if any(m.priority_penalty is not None for m in r.members)); "
                "print(json.dumps({'time':v['time_seconds'],'state':r.view.state,"
                "'members':[(m.action.event_type,m.priority_penalty) for m in r.members],"
                "'action_ids':list(r.view.action_ids),'pending':sorted(e.pending_action_list)}))")
            restored = subprocess.run([sys.executable, "-B", "-c", restore_code,
                str(program_path)], cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT.parent / "npc-generator") + os.pathsep
                     + str(ROOT / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")},
                check=True, capture_output=True, text=True)
        restored_program = json.loads(restored.stdout)
        self.assertEqual(restored_program["time"], 3)
        self.assertEqual(restored_program["state"], "accepted")
        self.assertEqual(restored_program["members"], [["grapple", 0], ["break hold", 3]])
        self.assertEqual(set(restored_program["action_ids"]), {grapple.id, break_hold.id})
        self.assertEqual(restored_program["pending"], [])
        break_values = iter((6, 6, 6, 1, 1, 1))
        def break_roll(context, dice):
            value = next(break_values)
            context.trace.append(RandomDraw(context.action_id, dice,
                int(dice[2:].split("+")[0]), value))
            return value
        with patch.object(_ProvisionalRandom, "roll", break_roll):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(break_hold.resolution.outcome, "success")
        self.assertIn(grapple.id, encounter.pending_action_list)
        self.assertEqual(self.request("/api/generated/multiple-actions/abort", {})[0], 200)
        self.assertNotIn(grapple.id, encounter.pending_action_list)
        self.assertIn(grapple.id, encounter.cancelled_action_list)
        self.assertEqual(encounter.get_choice(record.view.id).state, "finished")

    def test_player_defender_assigns_block_to_observed_attack(self):
        from dataclasses import replace
        from melee_combat import MeleeStrike, effective_melee_reach_meters

        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261113,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        defender = candidate.participants[0].native.being
        attacker = candidate.participants[1].native.being
        shield_id = candidate.encounter.make_weapon_for_being(
            defender.id, "Medium shield", "Test defender shield")
        shield = candidate.universe.get_object_by_id(shield_id)
        shield.current.is_magical = True; shield.current.magic_bonus = 2
        candidate.encounter.arm_being(defender.id, shield_id, "shield hand")
        candidate.universe.get_object_by_id(shield_id).parent_container_id = defender.id
        shield_handle = "test-only-opaque-shield-handle"
        self.session._view_handles[shield_id] = shield_handle
        attacker_weapon_id = attacker.current.body_parts["right hand"]
        attacker_weapon = candidate.universe.get_object_by_id(attacker_weapon_id)
        attacker_weapon.current.is_magical = True; attacker_weapon.current.magic_bonus = 2
        attacker.set_position(CartesianPosition(defender.get_position().x + 0.1,
            defender.get_position().y, defender.get_position().z))
        attacker.set_hex_facing(nearest_facing((defender.get_position().x - attacker.get_position().x,
            defender.get_position().y - attacker.get_position().y, 0)))
        ledger = defender._arena_perception_ledger
        evidence = replace(ledger._current[attacker.id], position=attacker.get_position())
        ledger._current[attacker.id] = evidence
        ledger._history = [evidence if row.entity_id == attacker.id else row
                           for row in ledger._history]
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        attacker.strategy.attack = 0
        strike = MeleeStrike(candidate.encounter, attacker.id, defender.id, attacker_weapon_id,
            motion="thrust", reach=effective_melee_reach_meters(attacker.current,
                                                                 attacker_weapon.current))
        candidate.encounter.schedule_action(strike)
        self.assertEqual(strike._status(candidate.encounter)[0], "in_reach")
        for _ in range(2):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(strike._status(candidate.encounter)[0], "in_reach")
        attacker_handle = self.session._view_handles[attacker.id]
        self.assertEqual(self.request("/api/generated/inspect", {"handle": attacker_handle})[0], 200)
        selected = self.request("/api/generated/inspect", {"handle": attacker_handle})[1]
        block_row = next(row for row in selected["action_catalog"]["entries"]
                         if row["name"] == "Block")
        self.assertEqual(block_row["status"], "available", block_row["reason"])
        self.assertIn(shield_handle, json.dumps(block_row))
        status, accepted = self.request("/api/generated/block", {
            "handle": attacker_handle, "shield_handle": shield_handle,
            "size_points": 0, "timing_points": 1})
        self.assertEqual(status, 200, accepted)
        defense = self.session._latest_melee_defense(candidate, defender)
        self.assertEqual(defense.kind, "block")
        self.assertEqual(defense.target_action_id, strike.id)
        self.assertEqual((defense.shield_size_points, defense.shield_timing_points), (0, 1))
        while candidate.encounter.time < math.ceil(strike.end_time):
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(defense.resolution.outcome, "blocked")
        self.assertIsNotNone(strike.resolution)

    def test_player_defender_assigns_yield_to_observed_attack(self):
        from dataclasses import replace
        from melee_combat import MeleeStrike, effective_melee_reach_meters
        from strategy import Strategy

        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261114,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        defender = candidate.participants[0].native.being
        attacker = candidate.participants[1].native.being
        attacker_weapon_id = candidate.encounter.make_weapon("Spear", "Yield test Spear")
        attacker_weapon = candidate.universe.get_object_by_id(attacker_weapon_id)
        attacker.add_possession(attacker_weapon_id)
        attacker.weapons.append(attacker_weapon_id)
        attacker.set_body_part_holds_object("right hand", attacker_weapon_id)
        attacker_weapon.parent_container_id = attacker.id
        attacker.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                        attacker_weapon.current.obj_type, 2)
        attacker.set_position(CartesianPosition(defender.get_position().x + 0.1,
            defender.get_position().y, defender.get_position().z))
        attacker.set_hex_facing(nearest_facing((defender.get_position().x - attacker.get_position().x,
            defender.get_position().y - attacker.get_position().y, 0)))
        ledger = defender._arena_perception_ledger
        evidence = replace(ledger._current[attacker.id], position=attacker.get_position())
        ledger._current[attacker.id] = evidence
        ledger._history = [evidence if row.entity_id == attacker.id else row
                           for row in ledger._history]
        attacker.strategy.attack = 0
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        strike = MeleeStrike(candidate.encounter, attacker.id, defender.id, attacker_weapon_id,
            motion="thrust", reach=effective_melee_reach_meters(attacker.current,
                attacker_weapon.current), strategy=Strategy(timing=3))
        candidate.encounter.schedule_action(strike)
        self.assertEqual(strike.end_time, 2)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(strike._status(candidate.encounter)[0], "in_reach")
        # Choose the retreat destination for the boundary where Yield is
        # declared. An earlier one-second movement plan is consumed when the
        # preceding boundary advances and cannot authorize a later Yield.
        layout = candidate.arena_map.layout
        start_cell = layout.cell_at_position(defender.get_position())
        destinations = [layout.center_position(address, z=defender.get_position().z)
                        for address in layout.addresses() if address != start_cell]
        current_distance = math.dist(defender.get_position().as_tuple(),
                                     attacker.get_position().as_tuple())
        attacker_position = attacker.get_position()
        attacker_facing = attacker.hex_facing
        destination = min((point for point in destinations
                           if math.dist(point.as_tuple(), attacker_position.as_tuple())
                           > current_distance),
                          key=lambda point: (abs(((nearest_facing(tuple(
                              value - origin for value, origin in zip(
                                  point.as_tuple(), attacker_position.as_tuple())))
                              - ((attacker_facing + 6) % 12) + 6) % 12) - 6),
                              math.dist(point.as_tuple(), defender.get_position().as_tuple())))
        destination_cell = layout.cell_at_position(destination)
        attacker.set_hex_facing(nearest_facing(tuple(
            value - origin for value, origin in zip(
                destination.as_tuple(), attacker.get_position().as_tuple()))))
        status, movement = self.request("/api/generated/destination", {
            "column": destination_cell.column, "row": destination_cell.row,
            "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, movement)
        attacker_handle = self.session._view_handles[attacker.id]
        status, accepted = self.request("/api/generated/yield", {"handle": attacker_handle})
        self.assertEqual(status, 200, accepted)
        defense = self.session._latest_melee_defense(candidate, defender)
        self.assertEqual(defense.kind, "yield")
        self.assertEqual(defense.target_action_id, strike.id)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(defense.resolution.outcome, "yielded", {
            "defense": defense.resolution.__dict__, "strike": strike.resolution.__dict__,
            "strike_status": strike._status(candidate.encounter),
            "distance": math.dist(attacker.get_position().as_tuple(),
                                  defender.get_position().as_tuple()),
            "reach": strike.reach, "movement": self.session.public_view().get("movement_outcome")})
        self.assertIsNotNone(strike.resolution)

    def test_player_defender_assigns_retained_dodge_to_observed_attack(self):
        from action_evaluation import _ProvisionalRandom, RandomDraw
        from melee_combat import MeleeStrike, effective_melee_reach_meters
        from hex_facing import nearest_facing
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261107,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience":"10000", "width_cells":"10", "height_cells":"5",
            "equipment_mode":"equipped", "opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        attacker=candidate.participants[1].native.being
        attacker_weapon_id=attacker.current.body_parts['right hand']
        attacker_weapon=candidate.universe.get_object_by_id(attacker_weapon_id)
        from dataclasses import replace
        attacker.set_position(CartesianPosition(player.get_position().x+.1,
            player.get_position().y,player.get_position().z))
        attacker.set_hex_facing(nearest_facing((player.get_position().x-attacker.get_position().x,
            player.get_position().y-attacker.get_position().y,0)))
        ledger=player._arena_perception_ledger
        evidence=replace(ledger._current[attacker.id],position=attacker.get_position())
        ledger._current[attacker.id]=evidence
        ledger._history=[evidence if row.entity_id==attacker.id else row for row in ledger._history]
        self.assertEqual(self.request('/api/generated/run',{})[0],200)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        pool=MeleeDefense.dodge_strategy_pool(player,candidate.universe)
        self.assertEqual(self.request('/api/generated/dodge',{'defense':pool,'timing':0})[0],200)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        retained=self.session._retained_defense(candidate,player,'dodge')
        self.assertIsNotNone(retained)
        attacker.strategy.attack=0
        strike=MeleeStrike(candidate.encounter,attacker.id,player.id,attacker_weapon_id,
            motion='thrust',reach=effective_melee_reach_meters(attacker.current,attacker_weapon.current))
        candidate.encounter.schedule_action(strike)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        self.assertLessEqual(retained.ready_at,strike.end_time,
            f'ready_at={retained.ready_at}, strike_end={strike.end_time}, now={candidate.encounter.time}')
        handle=self.session._view_handles[attacker.id]
        status, response=self.request('/api/generated/dodge',{'handle':handle})
        self.assertEqual(status,200,response)
        defense=next(member.action for choice in candidate.encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is MeleeDefense
            and member.action.target_action_id==strike.id)
        self.assertEqual(strike._status(candidate.encounter)[0],'in_reach')
        attack_roll=1
        player_hp=player.get_hit_points()
        def scripted(context,dice):
            sides=int(dice.split('d',1)[1].split('+',1)[0])
            value=(20 if context.action_id==defense.id else attack_roll) if dice=='1d20' else sides
            context.trace.append(RandomDraw(context.action_id,dice,
                int(dice[2:].split('+')[0]),value))
            return value
        with patch.object(_ProvisionalRandom,'roll',scripted):
            while candidate.encounter.time < math.ceil(strike.end_time):
                candidate.encounter.step(1)
        self.assertEqual(defense.resolution.outcome,'evaded')
        self.assertEqual(strike.resolution.outcome,'hit self')
        self.assertEqual(player.get_hit_points(),player_hp)

    def test_player_defender_assigns_retained_parry_to_observed_attack(self):
        from action_evaluation import _ProvisionalRandom, RandomDraw
        from melee_combat import MeleeStrike, effective_melee_reach_meters
        from dataclasses import replace
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261108,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience":"10000", "width_cells":"10", "height_cells":"5",
            "equipment_mode":"equipped", "opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        defender=candidate.participants[0].native.being
        attacker=candidate.participants[1].native.being
        defender_weapon_id=defender.current.body_parts['right hand']
        attacker_weapon_id=attacker.current.body_parts['right hand']
        defender_weapon=candidate.universe.get_object_by_id(defender_weapon_id)
        attacker_weapon=candidate.universe.get_object_by_id(attacker_weapon_id)
        defender.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
            defender_weapon.current.obj_type, 10)
        attacker.set_position(CartesianPosition(defender.get_position().x+.1,
            defender.get_position().y,defender.get_position().z))
        from hex_facing import nearest_facing
        attacker.set_hex_facing(nearest_facing((defender.get_position().x-attacker.get_position().x,
            defender.get_position().y-attacker.get_position().y,0)))
        ledger=defender._arena_perception_ledger
        evidence=replace(ledger._current[attacker.id],position=attacker.get_position())
        ledger._current[attacker.id]=evidence
        ledger._history=[evidence if row.entity_id==attacker.id else row for row in ledger._history]
        self.assertEqual(self.request('/api/generated/run',{})[0],200)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        weapon_handle=self.session._view_handles[defender_weapon_id]
        self.assertEqual(self.request('/api/generated/parry',{
            'weapon_handle':weapon_handle,'motion':'swing'})[0],200)
        preparation=self.session._latest_melee_defense(candidate,defender)
        self.assertIsNone(preparation.target_action_id)
        preparation_seconds=max(1,defender_weapon.St()-1)
        for _ in range(preparation_seconds):
            self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        self.assertIs(self.session._retained_defense(candidate,defender,'parry',
            defender_weapon_id),preparation)
        attacker.strategy.attack=0
        strike=MeleeStrike(candidate.encounter,attacker.id,defender.id,attacker_weapon_id,
            motion='thrust',reach=effective_melee_reach_meters(attacker.current,attacker_weapon.current))
        candidate.encounter.schedule_action(strike)
        self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        attacker_handle=self.session._view_handles[attacker.id]
        status,response=self.request('/api/generated/parry',{
            'handle':attacker_handle,'weapon_handle':weapon_handle})
        self.assertEqual(status,200,response)
        defense=next(member.action for choice in candidate.encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is MeleeDefense
            and member.action.target_action_id==strike.id)
        self.assertEqual(defense.prepared_defense_action_id,preparation.id)
        self.assertEqual(defense.parry_motion,'swing')
        def scripted(context,dice):
            value=(1 if context.action_id==strike.id else 20) if dice=='1d20' else int(dice.split('d',1)[1])
            context.trace.append(RandomDraw(context.action_id,dice,
                int(dice[2:].split('+')[0]),value))
            return value
        with patch.object(_ProvisionalRandom,'roll',scripted):
            while candidate.encounter.time < math.ceil(strike.end_time):
                self.assertEqual(self.request('/api/generated/advance',{'seconds':1})[0],200)
        self.assertIn(defense.resolution.outcome,('deflected','failed'))
        self.assertEqual(defense.resolution.defenses[0].kind,'parry')
        self.assertIsNotNone(strike.resolution)

    def test_touch_uses_native_choice_http_route_and_survives_pending_save_load(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("function submitTouch(handle)", page)
        self.assertIn("/api/generated/touch", page)
        self.assertIn("actionTouch", page)
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261107,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, activated = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        target_id = self.session.active_candidate.participants[1].native.being.id
        target = next(row for row in activated["entities"]
                      if row["category"] == "being"
                      and self.session._view_handles[target_id] == row["handle"])
        status, selected = self.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200)
        touch = next(row for row in selected["action_catalog"]["entries"]
                     if row["name"] == "Touch")
        self.assertEqual(touch["status"], "available")
        self.assertNotIn("Multiple Touch", {row["name"]
            for row in selected["action_catalog"]["entries"]})
        choices_before = self.session.active_candidate.encounter.choice_state
        rng_before = self.session._rng_cursor.state
        multiple_status, multiple_refusal = self.request("/api/generated/multiple-touch", {
            "handle": target["handle"], "priorities": [0, 3]})
        self.assertEqual(multiple_status, 409)
        self.assertIn("acquired Multi-action skill", multiple_refusal["error"])
        self.assertEqual(self.session.active_candidate.encounter.choice_state, choices_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        rejected_status, rejected = self.request("/api/generated/touch", {
            "handle": "not-a-currently-perceived-being"})
        self.assertEqual(rejected_status, 409)
        self.assertIn("currently perceived", rejected["error"])
        self.assertEqual(self.session.active_candidate.encounter.choice_state, choices_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        status, accepted = self.request("/api/generated/touch", {"handle": target["handle"]})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["touch_action"]["status"], "executing")
        native_touch = self.session._player_touch_action(
            self.session.active_candidate,
            self.session.active_candidate.participants[0].native.being)
        # Current native commitment identity is intentionally present under
        # the PT-061 projection contract; objective target IDs remain private.
        committed_touch = next(component for program in accepted["action_programs"]
            for component in program["components"]
            if component["commitment_id"] == native_touch.id)
        self.assertEqual(committed_touch["canonical_action_id"], "touch")
        self.assertNotIn(target_id, json.dumps(accepted))
        rng_before_resolution = self.session._rng_cursor.state
        pending_wire = self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            save_path = Path(directory) / "pending-arena.json"
            save_path.write_bytes(pending_wire)
            script = (
                "import base64,json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:2); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=s.advance_one_second(); "
                "print(json.dumps({'time_seconds':v['time_seconds'],"
                "'touch_action':v['touch_action'],'position':v['player']['position_meters'],"
                "'rng_state':s._rng_cursor.state,'completed_save':"
                "base64.b64encode(s.save_encounter_bytes()).decode('ascii')}))")
            process = subprocess.run([sys.executable, "-c", script, str(save_path)],
                cwd=ROOT, check=True, capture_output=True, text=True)
            cross_process = json.loads(process.stdout)
        completed = self.session.advance_one_second()
        self.assertEqual(cross_process["time_seconds"], 2)
        self.assertEqual(cross_process["touch_action"], completed["touch_action"])
        self.assertEqual(cross_process["position"], completed["player"]["position_meters"])
        self.assertEqual(cross_process["rng_state"], json.loads(json.dumps(self.session._rng_cursor.state)))
        self.assertEqual(completed["time_seconds"], 2)
        self.assertEqual(completed["touch_action"]["status"], "completed")
        self.assertEqual(completed["touch_action"]["outcome"], "out_of_reach")
        self.assertEqual(self.session._rng_cursor.state, rng_before_resolution)
        completed_wire = __import__("base64").b64decode(cross_process["completed_save"])
        with tempfile.TemporaryDirectory() as directory:
            completed_path = Path(directory) / "completed-arena.json"
            completed_path.write_bytes(completed_wire)
            restore_code = (
                "import base64,json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:3); "
                "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "print(json.dumps({'time_seconds':v['time_seconds'],"
                "'touch_action':v['touch_action'],'position':v['player']['position_meters'],"
                "'rng_state':s._rng_cursor.state}))")
            completed_restore = subprocess.run([sys.executable, "-c", restore_code,
                str(completed_path)], cwd=ROOT, check=True, capture_output=True, text=True)
        restored_result = json.loads(completed_restore.stdout)
        self.assertEqual(restored_result["time_seconds"], 2)
        self.assertEqual(restored_result["touch_action"], completed["touch_action"])
        self.assertEqual(restored_result["position"], completed["player"]["position_meters"])
        self.assertEqual(restored_result["rng_state"], json.loads(json.dumps(self.session._rng_cursor.state)))
        restored = GeneratedArenaSession(root_seed_factory=lambda: 3)
        after_load = restored.load_encounter_bytes(completed_wire)
        self.assertEqual(after_load["touch_action"], completed["touch_action"])
        self.assertEqual(after_load["time_seconds"], 2)

    def test_native_multiple_touch_cycle_survives_live_and_recurring_fresh_process_saves(self):
        """Generated Arena declares, saves, restores, repeats and aborts Multiple actions."""
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("submitMultipleTouch(handle,priorityText)", page)
        self.assertIn("/api/generated/multiple-touch", page)
        self.assertIn("abortMultipleAction()", page)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "5", "height_cells": "5",
            "root_seed": "20261107", "equipment_mode": "unequipped",
            "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        from dataclasses import replace
        player_start = player.get_position()
        target.set_position(CartesianPosition(player_start.x + .1,
            player_start.y, player_start.z))
        target.set_hex_facing(nearest_facing((player_start.x - target.get_position().x,
            player_start.y - target.get_position().y, 0)))
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        target_evidence = replace(next(row for row in ledger.current
            if row.entity_id == target.id), position=target.get_position())
        ledger._current[target.id] = target_evidence
        ledger._history = [target_evidence if row.entity_id == target.id else row
                           for row in ledger.history]
        # An explicit native test-world skill input, established before the
        # first committed boundary so the receipt remains closed and portable.
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "multi-action", 1)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, activated = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        target_handle = self.session._view_handles[target.id]
        status, inspected = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(status, 200)
        target_row = next(row for row in inspected["action_catalog"]["controls"]
                          if row["name"] == "Multiple Touch")
        self.assertEqual(target_row["status"], "available")
        choices_before = encounter.choice_state
        rng_before = self.session._rng_cursor.state
        invalid_status, invalid = self.request("/api/generated/multiple-touch", {
            "handle": target_handle, "priorities": [0, 4]})
        self.assertEqual(invalid_status, 409)
        self.assertIn("adopted priorities", invalid["error"])
        self.assertEqual(encounter.choice_state, choices_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        status, accepted_view = self.request("/api/generated/multiple-touch", {
            "handle": target_handle, "priorities": [1, 2]})
        self.assertEqual(status, 200)
        self.assertEqual(next(row for row in accepted_view["action_catalog"]["controls"]
                          if row["name"] == "Cancel Action program")["status"], "available")
        accepted = next(record for record in encounter._choice_book._choices.values()
                        if record.view.state == "accepted")
        self.assertEqual(tuple(member.priority_penalty for member in accepted.members), (1, 2))
        first_ids = tuple(accepted.view.action_ids)
        with tempfile.TemporaryDirectory() as directory:
            pending_path = Path(directory) / "live-multiple-touch.json"
            repeated_path = Path(directory) / "repeated-multiple-touch.json"
            pending_path.write_bytes(self.session.save_encounter_bytes())
            env = dict(__import__("os").environ)
            env["PYTHONPATH"] = __import__("os").pathsep.join(
                (str(ROOT / "tests"), str(ROOT.parent / "npc-generator"), str(ROOT / "src"), str(ROOT / "examples")))
            advance = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:1); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); s.advance_one_second(); "
                "e=s.active_candidate.encounter; b=e._choice_book; "
                "rows=[r for r in b._choices.values() if r.origin=='multiple-action-cycle']; "
                "assert len(rows)==1; r=rows[0]; "
                "assert tuple(m.priority_penalty for m in r.members)==(1,2); "
                "assert not set(r.view.action_ids).intersection(json.loads(sys.argv[2])); "
                "open(sys.argv[3],'wb').write(s.save_encounter_bytes()); "
                "print(json.dumps({'time':e.time,'state':r.view.state,'ids':r.view.action_ids,"
                "'penalties':[m.priority_penalty for m in r.members],"
                "'rng':s._rng_cursor.state}))")
            child = subprocess.run([sys.executable, "-B", "-c", advance,
                str(pending_path), json.dumps(first_ids), str(repeated_path)],
                cwd=ROOT, env=env, check=False, capture_output=True, text=True, timeout=90)
            self.assertEqual(child.returncode, 0, child.stderr)
            continued = json.loads(child.stdout)
            self.assertEqual(continued["time"], 2)
            self.assertEqual(continued["state"], "accepted")
            self.assertEqual(continued["penalties"], [1, 2])

            # Resolve one real program cycle, then abort its queued successor
            # through the shipped actor-scoped HTTP control. No private Choice
            # or Action identity is sent by the browser.
            status, cycled = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200)
            self.assertEqual(cycled["time_seconds"], 2)
            self.assertTrue(any(record.origin == "multiple-action-cycle"
                                for record in encounter._choice_book._choices.values()))
            status, _ = self.request("/api/generated/multiple-actions/abort", {})
            self.assertEqual(status, 200)
            self.assertFalse(any(record.origin == "multiple-action-cycle"
                                 and record.view.state in ("accepted", "executing")
                                 for record in encounter._choice_book._choices.values()))

            verify = (
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:2); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "e=s.active_candidate.encounter; b=e._choice_book; "
                "r=next(r for r in b._choices.values() if r.origin=='multiple-action-cycle'); "
                "print(json.dumps({'time':e.time,'state':r.view.state,"
                "'penalties':[m.priority_penalty for m in r.members],"
                "'rng':s._rng_cursor.state}))")
            restored = subprocess.run([sys.executable, "-B", "-c", verify,
                str(repeated_path)], cwd=ROOT, env=env, check=False,
                capture_output=True, text=True, timeout=90)
            self.assertEqual(restored.returncode, 0, restored.stderr)
            self.assertEqual(json.loads(restored.stdout), {
                "time": 2, "state": "accepted", "penalties": [1, 2],
                "rng": json.loads(json.dumps(continued["rng"]))})
    def test_grab_selector_http_receipt_and_fresh_process_hold_continuation(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("function submitGrappling(action,handle,hand=null", page)
        self.assertIn("/api/generated/grappling", page)
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 7)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience":"10000","width_cells":"5","height_cells":"5",
            "opponent_strategy":"none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        # Test-authored contact geometry: two explicitly generated Beings stand
        # 10 cm apart within one Arena hex; this does not define production anatomy.
        from spatial.state import CartesianPosition
        player.current.skills.skills["improved grapple"] = 100
        opponent.current.skills.skills["escape artist"] = 1000
        p = player.get_position()
        opponent.set_position(CartesianPosition(p.x + .1, p.y, p.z))
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, state = self.request("/api/generated/advance", {"seconds":1})
        self.assertEqual(status, 200)
        handle = next(row["handle"] for row in state["entities"]
                      if row["category"] == "being")
        status, selected = self.request("/api/generated/inspect", {"handle":handle})
        self.assertEqual(status, 200)
        status, accepted_touch = self.request("/api/generated/touch", {"handle":handle})
        self.assertEqual(status, 200)
        status, touched = self.request("/api/generated/advance", {"seconds":1})
        self.assertEqual(status, 200)
        self.assertEqual(touched["touch_action"]["outcome"], "touched")
        row = next(item for item in touched["action_catalog"]["entries"]
                   if item["name"] == "grab being")
        self.assertEqual(row["status"], "available")
        status, accepted = self.request("/api/generated/grappling", {
            "action":"grab","handle":handle,"hand":"left hand"})
        self.assertEqual(status, 200)
        grab_action = next(member.action for choice in candidate.encounter._choice_book._choices.values()
                           for member in choice.members
                           if type(member.action) is Action and member.action.event_type == "grab")
        committed_grab = next(component for program in accepted["action_programs"]
            for component in program["components"]
            if component["commitment_id"] == grab_action.id)
        self.assertEqual(committed_grab["canonical_action_id"], "grab")
        self.assertNotIn(opponent.id, json.dumps(accepted))
        status, grabbed = self.request("/api/generated/advance", {"seconds":1})
        self.assertEqual(status, 200)
        self.assertEqual(grabbed["grappling_action"]["outcome"], "success")
        from physical_contact import active_contact_state
        grip_before = active_contact_state(candidate.encounter)[0]
        self.assertEqual(len(grip_before), 1)
        self.assertEqual(grip_before[0][3], "left hand")
        wire = self.session.save_encounter_bytes()
        # Exercise the shipped browser's explicit, selected-hand Release grip
        # route in an isolated restored copy so the Hold/Grapple continuation
        # below still starts from the original generated Encounter.
        release_session = GeneratedArenaSession(root_seed_factory=lambda: 8)
        release_session.load_encounter_bytes(wire)
        release_session._view_unlocked()
        release_handle = release_session._view_handles[opponent.id]
        release_session.inspect_entity({"handle": release_handle})
        release_entries = release_session._view_unlocked()["action_catalog"]["entries"]
        release_entry = next(item for item in release_entries if item["name"] == "release grip")
        self.assertEqual(release_entry["status"], "available")
        self.assertIn("left hand", release_entry["hands"])
        self.session = release_session
        status, release_response = self.request("/api/generated/grappling", {"action":"release grip",
            "handle":release_handle,"hand":"left hand"})
        self.assertEqual(status, 200)
        self.assertEqual(release_response["grappling_action"]["status"], "executing")
        status, release_result = self.request("/api/generated/advance", {"seconds":1})
        self.assertEqual(status, 200)
        self.assertEqual(release_result["grappling_action"]["outcome"], "success")
        self.assertEqual(active_contact_state(release_session.active_candidate.encounter)[0], ())
        release_wire = release_session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as release_directory:
            release_path = Path(release_directory) / "arena-released.json"
            release_path.write_bytes(release_wire)
            restore_release = (
                "import base64,json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "from physical_contact import active_contact_state; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:10); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "print(json.dumps({'time':s.active_candidate.encounter.time,"
                "'grips':active_contact_state(s.active_candidate.encounter)[0]}))")
            restored_release = subprocess.run([sys.executable,"-c",restore_release,str(release_path)],
                cwd=ROOT,check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(restored_release.stdout), {"time":4,"grips":[]})
        with tempfile.TemporaryDirectory() as directory:
            saved_path = Path(directory) / "arena-grip.json"
            saved_path.write_bytes(wire)
            continuation = (
                "import base64,json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "from physical_contact import active_contact_state; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:99); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=None; [ (v:=s.advance_one_second()) for _ in range(6) ]; "
                "print(json.dumps({'time':v['time_seconds'],'action':v['grappling_action'],"
                "'grips':active_contact_state(s.active_candidate.encounter)[0],"
                "'rng':s._rng_cursor.state,'save':base64.b64encode(s.save_encounter_bytes()).decode()}))")
            child = subprocess.run([sys.executable,"-c",continuation,str(saved_path)],
                cwd=ROOT,check=True,capture_output=True,text=True)
        continued = json.loads(child.stdout)
        self.assertEqual(continued["time"], 9)
        self.assertEqual(continued["action"]["outcome"], "success")
        self.assertEqual(continued["grips"][0][0], grip_before[0][0])
        self.assertEqual(continued["grips"][0][5], 15)
        continuation_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, continuation_dir)
        hold_path = continuation_dir / "arena-held.json"
        hold_path.write_bytes(__import__("base64").b64decode(continued["save"]))
        prepare_grapple = (
            "import base64,json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:101); "
            "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
            "v=s._view_unlocked(); e=next(x for x in v['entities'] if x['category']=='being'); "
            "s.inspect_entity({'handle':e['handle']}); "
            "r=next(x for x in s._view_unlocked()['action_catalog']['entries'] if x['name']=='grapple'); "
            "assert r['status']=='available',r; "
            "s.choose_grappling({'action':'grapple','handle':e['handle']}); "
            "print(base64.b64encode(s.save_encounter_bytes()).decode())")
        pending_grapple = subprocess.run([sys.executable,"-c",prepare_grapple,str(hold_path)],
            cwd=ROOT,check=True,capture_output=True,text=True)
        pending_path = continuation_dir / "arena-grapple-preparation.json"
        pending_path.write_bytes(__import__("base64").b64decode(pending_grapple.stdout))
        resolve_grapple = (
            "import base64,json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; "
            "from physical_contact import active_contact_state; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:102); "
            "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
            "[ (v:=s.advance_one_second()) for _ in range(6) ]; "
            "print(json.dumps({'time':v['time_seconds'],'action':v['grappling_action'],"
            "'contact':active_contact_state(s.active_candidate.encounter),"
            "'save':base64.b64encode(s.save_encounter_bytes()).decode()}))")
        resolved_grapple = subprocess.run([sys.executable,"-c",resolve_grapple,str(pending_path)],
            cwd=ROOT,check=False,capture_output=True,text=True)
        self.assertEqual(resolved_grapple.returncode, 0, resolved_grapple.stderr)
        grapple_result = json.loads(resolved_grapple.stdout)
        self.assertEqual(grapple_result["time"],15)
        self.assertEqual(grapple_result["action"]["name"],"Grapple")
        self.assertEqual(grapple_result["action"]["outcome"],"success")
        self.assertEqual(len(grapple_result["contact"][0]),1)
        self.assertEqual(len(grapple_result["contact"][1]),1)
        grapple_path = continuation_dir / "arena-grapple-established.json"
        grapple_path.write_bytes(__import__("base64").b64decode(grapple_result["save"]))
        restored_control = subprocess.run([sys.executable,"-c",
            "import json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; "
            "from physical_contact import active_contact_state; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:103);s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
            "g,c=active_contact_state(s.active_candidate.encounter); "
            "print(json.dumps({'time':s.active_candidate.encounter.time,'grips':g,'controls':c}))",
            str(grapple_path)],cwd=ROOT,check=True,capture_output=True,text=True)
        control_result=json.loads(restored_control.stdout)
        self.assertEqual(control_result["time"],15)
        self.assertEqual(control_result["grips"][0][0],continued["grips"][0][0])
        self.assertEqual(len(control_result["controls"]),1)
        continue_to_escape = (
            "import base64,json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; from action import Action; "
            "from physical_contact import active_contact_state; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:104); "
            "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
            "c=active_contact_state(s.active_candidate.encounter)[1][0]; "
            "p=s.active_candidate.participants[0].native.being; o=s.active_candidate.participants[1].native.being; "
            "e=Action(s.active_candidate.universe,15,21,'grapple escape',o.id,p.id,None);e.grapple_id=c[0];e.end_time=21; "
            "s.active_candidate.encounter.schedule_action(e); "
            "v=None; [(v:=s.advance_one_second()) for _ in range(5)]; "
            "assert not any(x['name']=='hold being' for x in s._view_unlocked()['action_catalog']['entries']); "
            "print(base64.b64encode(s.save_encounter_bytes()).decode())")
        escape_pending = subprocess.run([sys.executable,"-c",continue_to_escape,str(grapple_path)],
            cwd=ROOT,check=False,capture_output=True,text=True)
        self.assertEqual(escape_pending.returncode,0,escape_pending.stderr)
        escape_path = continuation_dir / "arena-escape-and-hold-pending.json"
        escape_path.write_bytes(__import__("base64").b64decode(escape_pending.stdout))
        settle_escape = (
            "import base64,json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; from action import Action; "
            "from physical_contact import active_contact_state; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:105); "
            "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read()); v=s.advance_one_second(); "
            "c=active_contact_state(s.active_candidate.encounter); "
            "e=next(s.active_candidate.universe.get_event_by_id(i) for i in s.active_candidate.encounter.finished_action_list "
            "if type(s.active_candidate.universe.get_event_by_id(i)) is Action and s.active_candidate.universe.get_event_by_id(i).event_type=='grapple escape'); "
            "f=s.active_candidate.encounter.inspect_committed(21).action(e.id); "
            "print(json.dumps({'time':v['time_seconds'],'player_action':v['grappling_action'],"
            "'escape':f.facts.outcome,'grips':c[0],'controls':c[1],"
            "'save':base64.b64encode(s.save_encounter_bytes()).decode()}))")
        settled = subprocess.run([sys.executable,"-c",settle_escape,str(escape_path)],
            cwd=ROOT,check=True,capture_output=True,text=True)
        escaped = json.loads(settled.stdout)
        self.assertEqual(escaped["time"],21)
        self.assertEqual(escaped["player_action"]["name"],"Grapple")
        self.assertEqual(escaped["player_action"]["outcome"],"success")
        self.assertEqual(escaped["escape"],"success")
        self.assertEqual(len(escaped["grips"]),1)
        self.assertEqual(escaped["grips"][0][5],27)
        self.assertEqual(escaped["controls"],[])
        escaped_path=continuation_dir/"arena-after-escape.json"
        escaped_path.write_bytes(__import__("base64").b64decode(escaped["save"]))
        restored_escape=subprocess.run([sys.executable,"-c",
            "import json,sys; import tests.test_generated_arena_browser; "
            "from arena_browser_session import GeneratedArenaSession; from physical_contact import active_contact_state; "
            "s=GeneratedArenaSession(root_seed_factory=lambda:106);s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
            "g,c=active_contact_state(s.active_candidate.encounter);print(json.dumps({'time':s.active_candidate.encounter.time,'grips':g,'controls':c}))",
            str(escaped_path)],cwd=ROOT,check=True,capture_output=True,text=True)
        restored_after_escape=json.loads(restored_escape.stdout)
        self.assertEqual(restored_after_escape["time"],21)
        self.assertEqual(restored_after_escape["grips"][0][0],escaped["grips"][0][0])
        self.assertEqual(restored_after_escape["controls"],[])

    def test_generated_http_contact_grapple_takedown_save_load_without_fixture_mutations(self):
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261100)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"5","height_cells":"5",
            "root_seed":"20261100","equipment_mode":"unequipped",
            "opponent_strategy":"none",
            "size_categories":{"player":"medium","opponent":"medium"}})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        opponent=candidate.participants[1].native.being
        self.assertIn("left hand",player.current.body_parts)
        self.assertIsNone(player.current.body_parts["left hand"])

        # Current Generator placement is stochastic in the public API. Author
        # only the supported native spatial premise before the first progress
        # boundary so this route regression tests Contact, not a lucky seed.
        from spatial.geometry import Sphere
        from arena_perception import initialize_arena_perception
        layout = candidate.arena_map.layout
        player.set_geometry(Sphere(.25))
        opponent.set_geometry(Sphere(.25))
        player.set_position(layout.center_position(HexAddress(0, 0)))
        opponent.set_position(layout.center_position(HexAddress(1, 1)))
        initialize_arena_perception(candidate.encounter)

        # These are ordinary shipped session routes and an explicit Generate
        # size choice; no skill, position, RNG, or contact state is injected.
        status,_=self.request("/api/generated/destination",{
            "column":0,"row":1,"rate":"walk","facing_policy":"turn"})
        self.assertEqual(status,200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        target=self.session._view_handles[opponent.id]
        self.assertEqual(self.request("/api/generated/inspect",{"handle":target})[0],200)
        self.assertEqual(self.request("/api/generated/touch",{"handle":target})[0],200)
        status,touched=self.request("/api/generated/advance",{"seconds":1})
        self.assertEqual(status,200)
        self.assertEqual(touched["touch_action"]["outcome"],"touched")
        grab_row=next(row for row in touched["action_catalog"]["entries"]
                      if row["name"]=="grab being")
        self.assertEqual(grab_row["status"],"available")
        self.assertEqual(self.request("/api/generated/grappling",{
            "action":"grab","handle":target,"hand":"left hand"})[0],200)
        status,grabbed=self.request("/api/generated/advance",{"seconds":1})
        self.assertEqual(status,200)
        self.assertEqual(grabbed["grappling_action"]["outcome"],"success")
        self.assertTrue(any("left hand" in text and "next maintenance check in 6 s" in text
                            for text in grabbed["contact_status"]))
        self.assertEqual(self.request("/api/generated/grappling",{
            "action":"grapple","handle":target})[0],200)

        with tempfile.TemporaryDirectory() as directory:
            pending=Path(directory)/"generated-pending-grapple.json"
            continued=Path(directory)/"generated-takedown.json"
            pending.write_bytes(self.session.save_encounter_bytes())
            env=dict(__import__("os").environ)
            env["PYTHONPATH"]=__import__("os").pathsep.join(
                (str(ROOT.parent/"npc-generator"),str(ROOT/"tests"),
                 str(ROOT/"src"),str(ROOT/"examples")))
            continue_native=(
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "from physical_contact import active_contact_state; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:1); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); v=None; "
                "[(v:=s.advance_one_second()) for _ in range(6)]; "
                "g=v['grappling_action']; c=s.active_candidate; "
                "h=s._view_handles[c.participants[1].native.being.id]; "
                "s.inspect_entity({'handle':h}); "
                "s.choose_grappling({'action':'takedown','handle':h,'position':'prone'}); "
                "[(v:=s.advance_one_second()) for _ in range(6)]; "
                "open(sys.argv[2],'wb').write(s.save_encounter_bytes()); "
                "print(json.dumps({'time':v['time_seconds'],'grapple':g,'action':v['grappling_action'],"
                "'position':active_contact_state(c.encounter)[1][0][6],"
                "'posture':c.participants[1].native.being.get_posture()}))")
            child=subprocess.run([sys.executable,"-B","-c",continue_native,str(pending),str(continued)],
                cwd=ROOT,env=env,check=False,capture_output=True,text=True,timeout=90)
            self.assertEqual(child.returncode,0,child.stderr)
            result=json.loads(child.stdout)
            self.assertEqual(result["time"],15)
            self.assertEqual((result["grapple"]["name"],result["grapple"]["outcome"]),
                             ("Grapple","success"))
            self.assertEqual((result["action"]["name"],result["action"]["outcome"]),
                             ("Takedown","success"))
            self.assertEqual(result["position"],"advantaged_takedown_top")
            self.assertEqual(result["posture"],"lying")
            verify=(
                "import json,sys; from arena_browser_session import GeneratedArenaSession; "
                "from physical_contact import active_contact_state; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:2); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); c=s.active_candidate; "
                "g,p=active_contact_state(c.encounter); "
                "print(json.dumps({'time':c.encounter.time,'grips':len(g),'controls':p[0][6],"
                "'posture':c.participants[1].native.being.get_posture()}))")
            restored=subprocess.run([sys.executable,"-B","-c",verify,str(continued)],
                cwd=ROOT,env=env,check=False,capture_output=True,text=True,timeout=90)
            self.assertEqual(restored.returncode,0,restored.stderr)
            self.assertEqual(json.loads(restored.stdout),{
                "time":15,"grips":1,"controls":"advantaged_takedown_top","posture":"lying"})

    def test_object_strike_has_shipped_selector_and_native_http_choice(self):
        from action import Action
        status,page=self.request("/")
        self.assertEqual(status,200)
        self.assertIn("function submitObjectStrike(handle,motion,weaponHandle=null,twoHanded=false,strategy=null)",page)
        self.assertIn("Combat Strategy allocation",page)
        self.assertIn("allocation.values())",page)
        self.assertIn("/api/generated/object-strike",page)
        self.assertIn("function submitCoupDeGrace(handle,motion,strategy=null)",page)
        self.assertIn("/api/generated/coup-de-grace",page)
        self.assertIn("function submitBreakWeapon(handle,unarmed=false)",page)
        self.assertIn("/api/generated/break-weapon",page)
        profile=json.loads((ROOT/"tests/fixtures/arena/starter.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261107,
            ground_loadout_profile=profile)
        status,generated=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        break_row=next(item for item in generated['action_catalog']['entries']
                       if item['name'].casefold()=='break weapon (armed)')
        self.assertEqual(break_row['status'],'unavailable')
        self.assertIn('opposing Being',break_row['reason'])
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        encounter=candidate.encounter
        weapon_id=next(iter(player.armed_with(candidate.universe).values()))
        weapon_obj=candidate.universe.get_object_by_id(weapon_id)
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                      weapon_obj.current.obj_type, 1)
        player.size_category = "medium"
        player.current.body_parts.setdefault("left hand", None)
        free_hand=next(hand for hand in ("left hand","right hand")
                       if player.current.body_parts.get(hand)!=weapon_id)
        player.set_body_part_holds_object(free_hand,None)
        from dataclasses import replace
        ground_id=next(key for key in encounter.non_being_object_list
            if candidate.universe.get_object_by_id(key).parent_container_id is None)
        ground=candidate.universe.get_object_by_id(ground_id)
        origin=player.get_position()
        from spatial.state import CartesianPosition
        from spatial.geometry import Sphere
        player.set_geometry(Sphere(.25))
        for participant in candidate.participants[1:]:
            participant.native.being.set_geometry(Sphere(.25))
            participant.native.being.set_position(
                CartesianPosition(origin.x,origin.y+20,origin.z))
        ground.set_position(CartesianPosition(origin.x+0.1,origin.y,origin.z))
        ledger=player._arena_perception_ledger
        row=ledger._current[ground_id]
        updated=replace(row,position=ground.get_position())
        ledger._current[ground_id]=updated
        ledger._history=[updated if evidence.entity_id==ground_id else evidence
                         for evidence in ledger._history]
        handle=self.session._view_handles[ground_id]
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected[1])
        touch=next(row for row in inspected[1]["action_catalog"]["entries"]
                   if row["name"]=="Touch")
        self.assertEqual(touch["status"],"available",touch["reason"])
        status,touch_accepted=self.request("/api/generated/touch",{"handle":handle})
        self.assertEqual(status,200,touch_accepted)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        touch_action=next(member.action for choice in candidate.encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is Action
            and member.action.event_type=="touch")
        self.assertEqual(touch_action.resolution.outcome,"uncertain_path")
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected[1])
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected[1])
        strike=next(row for row in inspected[1]["action_catalog"]["entries"]
                    if row["name"]=="two-handed swing at object")
        self.assertEqual(strike["status"],"available",strike["reason"])
        self.assertIsNotNone(strike["weapon_options"][0]["strategy_limits"]["pool"])
        status,accepted=self.request("/api/generated/object-strike",{
            "handle":handle,"motion":"swing","weapon_handle":self.session._view_handles[weapon_id],
            "two_handed":True,"strategy":{"attack":0}})
        self.assertEqual(status,200,accepted)
        hp_before = ground.hit_points()
        rng_before = self.session._rng_cursor.state
        action=next(member.action for choice in candidate.encounter._choice_book._choices.values()
                    for member in choice.members if type(member.action) is Action
                    and member.action.event_type=="strike object")
        self.assertEqual(action.event_type,"strike object")
        self.assertEqual(action.target_id,ground_id)
        self.assertTrue(action.two_handed)
        self.assertEqual((action.strategy.attack,action.strategy.timing),(0,0))
        # The other generated Being has no modeled physical geometry. The
        # server accepts the native declaration, then conservatively resolves
        # the path as uncertain without consuming combat RNG or damaging the
        # Object. This protects the boundary from a fixture-only success claim.
        while action.resolution is None:
            status, advanced = self.request("/api/generated/advance",{"seconds":1})
            self.assertEqual(status,200,advanced)
        self.assertEqual(action.resolution.outcome,"uncertain_path")
        self.assertEqual(ground.hit_points(),hp_before)
        self.assertEqual(self.session._rng_cursor.state,rng_before)

    def test_all_four_object_strike_actions_select_and_resolve_a_worn_object(self):
        profile=json.loads((ROOT/"examples/arena_profiles/action-playtest-ground-kit.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261130,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        player.size_category="medium"
        target_id=player.current.armor_id
        target=candidate.universe.get_object_by_id(target_id)
        handle=self.session._view_handles[target_id]
        status,view=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(status,200,view)
        entries={row["name"]:row for row in view["action_catalog"]["entries"]}
        names=("swing at object","thrust at object",
               "two-handed swing at object","two-handed thrust at object")
        for name in names:
            self.assertEqual(entries[name]["status"],"available",entries[name]["reason"])
            self.assertEqual(entries[name]["target"]["handle"],handle)
            self.assertTrue(entries[name]["weapon_options"])
            self.assertIsNotNone(entries[name]["weapon_options"][0]["strategy_limits"]["pool"])
        weapon_handle=entries[names[0]]["weapon_options"][0]["handle"]
        for name,motion,two_handed in ((names[0],"swing",False),(names[1],"thrust",False),
                                       (names[2],"swing",True),(names[3],"thrust",True)):
            status,accepted=self.request("/api/generated/object-strike",{
                "handle":handle,"motion":motion,"weapon_handle":weapon_handle,
                "two_handed":two_handed})
            self.assertEqual(status,200,accepted)
            action=next(member.action for record in candidate.encounter._choice_book._choices.values()
                for member in record.members if member.action.event_type=="strike object"
                and member.action.target_id==target_id
                and member.action.start_time==candidate.encounter.time)
            self.assertEqual(action.two_handed,two_handed)
            while action.resolution is None:
                status,result=self.request("/api/generated/advance",{"seconds":1})
                self.assertEqual(status,200,result)
            self.assertNotIn(action.resolution.outcome,
                ("unsupported_object","unplaced","uncertain_path","out_of_reach"),
                f"{name}: {action.resolution.outcome}")
            self.assertEqual(target.parent_container_id,player.id)
            self.assertEqual(target.id,player.current.armor_id)

    def test_two_handed_object_strike_catalog_does_not_precheck_reach(self):
        profile=json.loads((ROOT/"examples/arena_profiles/action-playtest-ground-kit.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261131,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        player.size_category="medium"
        target=candidate.participants[1].native.being
        from dataclasses import replace
        from spatial.state import CartesianPosition
        origin=player.get_position()
        target.set_position(CartesianPosition(origin.x+20.0,origin.y,origin.z))
        ledger=player._arena_perception_ledger
        row=ledger._current[target.id]
        updated=replace(row,position=target.get_position())
        ledger._current[target.id]=updated
        ledger._history=[updated if evidence.entity_id==target.id else evidence
                         for evidence in ledger._history]
        status,view=self.request("/api/generated/inspect",{
            "handle":self.session._view_handles[target.id]})
        self.assertEqual(status,200,view)
        rows={row["name"]:row for row in view["action_catalog"]["entries"]}
        for name in ("two-handed swing at object","two-handed thrust at object"):
            self.assertEqual(rows[name]["status"],"available",rows[name]["reason"])
            self.assertIn("reach",rows[name]["reason"])
            self.assertIn("at resolution",rows[name]["reason"])
            self.assertTrue(rows[name]["weapon_options"])

    def test_cheat_mode_is_opt_in_read_only_and_hidden_again_when_disabled(self):
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261107)
        normal=self.session.generate({"starting_experience":"10000","width_cells":"10",
            "height_cells":"5","equipment_mode":"equipped","opponent_strategy":"none",
            "encounter_mode":"player_vs_arena","root_seed":"20261107",
            "size_categories":{"player":None,"opponent":None}})
        before_time=self.session.active_candidate.encounter.time
        before_rng=self.session._rng_cursor.state
        self.assertNotIn("diagnostic",normal)
        self.assertNotIn("diagnostic",self.session.public_view())
        status,enabled=self.request("/api/generated/cheat-mode",{"enabled":True})
        self.assertEqual(status,200,enabled)
        self.assertTrue(enabled["cheat_mode"])
        self.assertIn("diagnostic",enabled)
        self.assertGreater(len(enabled["diagnostic"]["inventory"]),0)
        inventory=enabled["diagnostic"]["inventory"]
        self.assertTrue(all("custody" in row and "observer_evidence" in row
                            for row in inventory))
        self.assertTrue(any(item["kind"] == "held"
                            for row in inventory for item in row["custody"]))
        self.assertTrue(all(item["kind"] != "ground"
                            for row in inventory if row["type"] == "BeingInstance"
                            for item in row["custody"]))
        self.assertEqual(self.session.active_candidate.encounter.time,before_time)
        self.assertEqual(self.session._rng_cursor.state,before_rng)
        status,disabled=self.request("/api/generated/cheat-mode",{"enabled":False})
        self.assertEqual(status,200,disabled)
        self.assertFalse(disabled["cheat_mode"])
        self.assertNotIn("diagnostic",disabled)

    def test_coup_de_grace_uses_browser_choice_and_pending_native_save_load(self):
        page=self.request("/")[1]
        self.assertIn("function submitCoupDeGrace(handle,motion,strategy=null)",page)
        profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261108,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        target=candidate.participants[1].native.being
        player=candidate.participants[0].native.being
        encounter, universe = candidate.encounter, candidate.universe
        player.set_skill_level(universe.get_skill_dictionary(), "armed combat", 1)
        player.set_weapon_skill_level(universe.get_weapon_dictionary(), "Dagger", 1)
        from dataclasses import replace
        from spatial.state import CartesianPosition
        origin=player.get_position()
        target.set_position(CartesianPosition(origin.x+0.1,origin.y,origin.z))
        player.set_hex_facing(nearest_facing((target.get_position().x-origin.x,
            target.get_position().y-origin.y,target.get_position().z-origin.z)))
        for observer in (player,target):
            ledger=observer._arena_perception_ledger
            if target.id not in ledger._current:continue
            row=ledger._current[target.id]
            updated=replace(row,position=target.get_position())
            ledger._current[target.id]=updated
            ledger._history=[updated if item.entity_id==target.id else item for item in ledger._history]
        from states import StatesList
        states=StatesList();states.load_states(str(ROOT/"src/config/states.tsv"));target.stun(states)
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        handle=self.session._view_handles[target.id]
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected)
        row=next(item for item in inspected[1]["action_catalog"]["entries"]
                 if item["name"]=="coup de grace")
        self.assertEqual(row["status"],"available",row["reason"])
        base_swing = next(item["duration_seconds"] for item in row["motions"]
                          if item["motion"] == "swing")
        self.assertEqual(self.request("/api/generated/coup-de-grace",{
            "handle":handle,"motion":"swing","strategy":{"timing":1,
                "attack":0,"defense":0,"extra_damage":0}})[0],200)
        action = next(member.action for record in encounter._choice_book._choices.values()
                      for member in record.members if member.action.event_type == "coup de grace")
        self.assertEqual(action.end_time-action.start_time, max(1,base_swing-1))
        self.assertEqual(action.strategy.timing,1)
        self.assertIn("function createCombatStrategyEditor", page)
        self.assertIn("const selectedMotion=()=>action.motions?.find", page)
        accepted=self.session.public_view()
        self.assertEqual(accepted["coup_de_grace_action"]["status"],"executing")
        save=self.session.save_encounter_bytes()
        restored=GeneratedArenaSession(root_seed_factory=lambda:2)
        view=restored.load_encounter_bytes(save)
        self.assertEqual(view["coup_de_grace_action"]["status"],"executing")
        while view["coup_de_grace_action"]["status"]=="executing":
            view=restored.advance_one_second()
        self.assertEqual(view["coup_de_grace_action"]["status"],"completed")
        self.assertIn(view["coup_de_grace_action"]["outcome"],("critical","fatal"))

    def test_disarm_http_pending_save_load_commits_exact_weapon_to_ground(self):
        page=self.request("/")[1]
        self.assertIn("function submitDisarm(handle,motion,unarmed=false,hand=null)",page)
        self.assertIn("function submitDisarmLanding(handle,column,row)",page)
        profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261108,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate;encounter=candidate.encounter
        player=candidate.participants[0].native.being;defender=candidate.participants[1].native.being
        self.assertTrue(defender.weapons)
        target_weapon=candidate.universe.get_object_by_id(defender.weapons[0])
        self.assertTrue(player.weapons)
        attacking=candidate.universe.get_object_by_id(player.weapons[0])
        player.current.skills.weapon_skills[attacking.original.obj_type]=2
        origin=player.get_position()
        layout=candidate.arena_map.layout
        player_cell=layout.cell_at_position(origin)
        defender_cell=next(cell for cell in layout.neighbors(player_cell) if layout.contains(cell))
        defender_position=layout.center_position(defender_cell,z=origin.z)
        defender.set_position(defender_position)
        player.set_hex_facing(nearest_facing((defender_position.x-origin.x,
                                               defender_position.y-origin.y,0.0)))
        from dataclasses import replace
        for observer in (player,defender):
            ledger=observer._arena_perception_ledger
            row=ledger._current.get(defender.id)
            if row is not None:
                updated=replace(row,position=defender.get_position())
                ledger._current[defender.id]=updated
                ledger._history=[updated if item.entity_id==defender.id else item for item in ledger._history]
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        handle=self.session._view_handles[target_weapon.id]
        accepted_status,accepted=self.request("/api/generated/disarm",{
            "handle":handle,"motion":"thrust"})
        self.assertEqual(accepted_status,200,accepted)
        self.assertEqual(accepted['disarm_action']['status'],'executing')
        wire=self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            saved=Path(directory)/'pending-disarm.arena'
            saved.write_bytes(wire)
            continuation=(
                "import json,sys;import tests.test_generated_arena_browser;"
                "from unittest.mock import patch;"
                "from action_evaluation import _ProvisionalRandom,RandomDraw;"
                "from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession(root_seed_factory=lambda:3);"
                "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
                "it=iter((20,1));"
                "defroll=None;"
                "exec('def roll(ctx,dice):\\n value=next(it);ctx.trace.append(RandomDraw(ctx.action_id,dice,int(dice[2:].split(\"+\")[0]),value));return value');"
                "cm=patch.object(_ProvisionalRandom,'roll',roll);cm.start();"
                "exec('while v[\"disarm_action\"][\"status\"]==\"executing\":\\n v=s.advance_one_second()');cm.stop();"
                "w=v['disarm_landing_choice'];c=w['cells'][0];v=s.choose_disarm_landing({'handle':w['handle'],'column':c['column'],'row':c['row']});"
                "o=s.active_candidate.universe.get_object_by_id(sys.argv[2]);"
                "print(json.dumps({'action':v['disarm_action'],'owner':o.parent_container_id,"
                "'position':None if o.get_position() is None else o.get_position().as_tuple(),"
                "'inspection':s.active_candidate.encounter.inspect_committed().target(o.id).position.as_tuple()}))")
            child=subprocess.run([sys.executable,'-c',continuation,str(saved),target_weapon.id],
                cwd=ROOT,check=True,capture_output=True,text=True)
        foreign=json.loads(child.stdout)
        self.assertEqual(foreign['action']['outcome'],'landing_choice_pending')
        self.assertIsNone(foreign['owner'])
        self.assertEqual(foreign['position'],foreign['inspection'])
        restored=GeneratedArenaSession(root_seed_factory=lambda:3)
        view=restored.load_encounter_bytes(wire)
        self.assertEqual(view['disarm_action']['status'],'executing')
        from action_evaluation import _ProvisionalRandom,RandomDraw
        draws=iter((20,1))
        def roll(ctx,dice):
            value=next(draws);ctx.trace.append(RandomDraw(ctx.action_id,dice,
                int(dice[2:].split('+')[0]),value));return value
        with patch.object(_ProvisionalRandom,'roll',roll):
            while view['disarm_action']['status']=='executing':
                view=restored.advance_one_second()
        self.assertEqual(view['disarm_action']['status'],'completed')
        self.assertEqual(view['disarm_action']['outcome'],'landing_choice_pending')
        self.assertGreaterEqual(view['disarm_action']['maximum_landing_hexes'],0)
        self.assertTrue(view['disarm_landing_choice']['cells'])
        cell=view['disarm_landing_choice']['cells'][0]
        weapon_handle=view['disarm_landing_choice']['handle']
        self.session=restored
        status,view=self.request("/api/generated/disarm-landing",{
            'handle':weapon_handle,
            'column':cell['column'],'row':cell['row']})
        self.assertEqual(status,200,view)
        observed=next(row for row in view['entities']
                      if row['handle']==weapon_handle)
        self.assertEqual(observed['present_state'],'ground')
        self.assertEqual(observed['cell'],cell)
        weapon=restored.active_candidate.universe.get_object_by_id(target_weapon.id)
        self.assertIsNone(weapon.parent_container_id)
        self.assertEqual(weapon.get_position(),restored.active_candidate.encounter.inspect_committed().target(weapon.id).position)
        resolved_wire=restored.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            saved=Path(directory)/'resolved-disarm.arena';saved.write_bytes(resolved_wire)
            code=("import json,sys;import tests.test_generated_arena_browser;"
                "from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession(root_seed_factory=lambda:4);s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
                "o=s.active_candidate.universe.get_object_by_id(sys.argv[2]);"
                "print(json.dumps({'position':o.get_position().as_tuple(),'inspection':"
                "s.active_candidate.encounter.inspect_committed().target(o.id).position.as_tuple()}))")
            child=subprocess.run([sys.executable,'-c',code,str(saved),target_weapon.id],
                cwd=ROOT,check=True,capture_output=True,text=True)
        resolved=json.loads(child.stdout)
        self.assertEqual(resolved['position'],resolved['inspection'])

    def test_generated_zero_range_disarm_lands_in_defender_hex_and_restores(self):
        profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261108,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate;encounter=candidate.encounter
        player=candidate.participants[0].native.being;defender=candidate.participants[1].native.being
        weapon=candidate.universe.get_object_by_id(defender.weapons[0])
        attacking=candidate.universe.get_object_by_id(player.weapons[0])
        player.current.skills.weapon_skills[attacking.original.obj_type]=2
        origin=player.get_position()
        layout=candidate.arena_map.layout
        player_cell=layout.cell_at_position(origin)
        defender_cell=next(cell for cell in layout.neighbors(player_cell) if layout.contains(cell))
        defender_position=layout.center_position(defender_cell,z=origin.z)
        defender.set_position(defender_position)
        player.set_hex_facing(nearest_facing((defender_position.x-origin.x,
                                               defender_position.y-origin.y,0.0)))
        from dataclasses import replace
        for observer in (player,defender):
            ledger=observer._arena_perception_ledger
            row=ledger._current.get(defender.id)
            if row is not None:
                updated=replace(row,position=defender.get_position())
                ledger._current[defender.id]=updated
                ledger._history=[updated if item.entity_id==defender.id else item
                                 for item in ledger._history]
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        handle=self.session._view_handles[weapon.id]
        status,view=self.request("/api/generated/disarm",{"handle":handle,"motion":"thrust"})
        self.assertEqual(status,200,view)
        wire=self.session.save_encounter_bytes()
        restored=GeneratedArenaSession(root_seed_factory=lambda:5)
        view=restored.load_encounter_bytes(wire)
        from action_evaluation import _ProvisionalRandom,RandomDraw
        draws=iter((14,10))
        def roll(ctx,dice):
            value=next(draws);ctx.trace.append(RandomDraw(ctx.action_id,dice,
                int(dice[2:].split('+')[0]),value));return value
        with patch.object(_ProvisionalRandom,'roll',roll):
            while view['disarm_action']['status']=='executing':
                view=restored.advance_one_second()
        self.assertEqual(view['disarm_landing_choice']['maximum_landing_hexes'],0)
        self.assertEqual(len(view['disarm_landing_choice']['cells']),1)
        cell=view['disarm_landing_choice']['cells'][0]
        defender_cell=restored.active_candidate.arena_map.layout.cell_at_position(
            restored.active_candidate.participants[1].native.being.get_position())
        self.assertEqual((cell['column'],cell['row']),
                         (defender_cell.column,defender_cell.row))
        landing_handle=view['disarm_landing_choice']['handle']
        self.session=restored
        status,view=self.request('/api/generated/disarm-landing',{
            'handle':landing_handle,'column':cell['column'],'row':cell['row']})
        self.assertEqual(status,200,view)
        observed=next(row for row in view['entities'] if row['handle']==landing_handle)
        self.assertEqual(observed['present_state'],'ground')
        self.assertEqual(observed['cell'],cell)
        dropped=restored.active_candidate.universe.get_object_by_id(weapon.id)
        self.assertEqual(dropped.get_position(),
            restored.active_candidate.participants[1].native.being.get_position())
        resolved=restored.save_encounter_bytes()
        code=("import json,sys;import tests.test_generated_arena_browser;"
            "from arena_browser_session import GeneratedArenaSession;"
            "s=GeneratedArenaSession(root_seed_factory=lambda:6);"
            "s.load_encounter_bytes(open(sys.argv[1],'rb').read());"
            "o=s.active_candidate.universe.get_object_by_id(sys.argv[2]);"
            "p=s.active_candidate.participants[0].native.being._arena_perception_ledger.current;"
            "e=next(r for r in p if r.entity_id==sys.argv[2]);"
            "a=s.active_candidate.arena_map.layout.cell_at_position(e.position);"
            "print(json.dumps({'cell':{'column':a.column,'row':a.row},"
            "'position':o.get_position().as_tuple(),'owner':o.parent_container_id}))")
        with tempfile.TemporaryDirectory() as directory:
            saved=Path(directory)/'zero-range-disarm.arena';saved.write_bytes(resolved)
            child=subprocess.run([sys.executable,'-c',code,str(saved),weapon.id],
                cwd=ROOT,check=True,capture_output=True,text=True)
        final=json.loads(child.stdout)
        self.assertEqual(final['cell'],cell)
        self.assertIsNone(final['owner'])

    def test_generated_arena_exposes_and_accepts_unarmed_disarm(self):
        status,page=self.request("/")
        self.assertEqual(status,200)
        self.assertIn("Disarm custody result",page)
        self.assertIn("Take in ${value}",page)
        profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text())
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261108,
            ground_loadout_profile=profile)
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"10000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being;defender=candidate.participants[1].native.being
        player.current.skills.skills['unarmed combat']=1
        player.strategy.attack=100
        defender.strategy.defense=0
        free_hand=next((hand for hand in ('left hand','right hand')
                        if player.current.body_parts.get(hand) is None),None)
        if free_hand is None:
            free_hand='left hand';player.current.body_parts[free_hand]=None
        target_weapon=candidate.universe.get_object_by_id(defender.weapons[0])
        origin=player.get_position()
        defender.set_position(CartesianPosition(origin.x+.1,origin.y,origin.z))
        player.set_hex_facing(nearest_facing((.1,0,0)))
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        handle=self.session._view_handles[target_weapon.id]
        inspected=self.request("/api/generated/inspect",{"handle":handle})[1]
        row=next(item for item in inspected["action_catalog"]["entries"]
                 if item["name"]=="disarm (unarmed)")
        self.assertEqual(row["status"],"available",row["reason"])
        self.assertEqual({item["motion"] for item in row["motions"]},{"swing","thrust"})
        self.assertIn(free_hand,row["take_hands"])
        status,accepted=self.request("/api/generated/disarm",{
            "handle":handle,"motion":"thrust","unarmed":True,"hand":free_hand})
        self.assertEqual(status,200,accepted)
        self.assertEqual(accepted["disarm_action"]["status"],"executing")
        wire=self.session.save_encounter_bytes()
        restored=GeneratedArenaSession(root_seed_factory=lambda:3)
        view=restored.load_encounter_bytes(wire)
        from action_evaluation import _ProvisionalRandom,RandomDraw
        rolls=iter((20,1))
        def roll(ctx,dice):
            value=next(rolls)
            ctx.trace.append(RandomDraw(ctx.action_id,dice,int(dice[2:].split('+')[0]),value))
            return value
        with patch.object(_ProvisionalRandom,'roll',roll):
            while view['disarm_action']['status']=='executing':
                view=restored.advance_one_second()
        self.assertEqual(view['disarm_action']['outcome'],'disarmed_taken')
        taken=restored.active_candidate.universe.get_object_by_id(target_weapon.id)
        restored_defender=restored.active_candidate.encounter.get_being(defender.id)
        restored_player=restored.active_candidate.encounter.get_being(player.id)
        self.assertEqual(taken.parent_container_id,restored_player.id)
        self.assertEqual(restored_player.current.body_parts[free_hand],target_weapon.id)
        self.assertIsNone(restored_defender.current.body_parts.get('right hand'))

        with tempfile.TemporaryDirectory() as directory:
            saved=Path(directory)/'pending-unarmed-disarm-take.arena'
            saved.write_bytes(wire)
            child_code=(
                "import json,sys;import tests.test_generated_arena_browser;"
                "from unittest.mock import patch;"
                "from action_evaluation import _ProvisionalRandom,RandomDraw;"
                "from arena_browser_session import GeneratedArenaSession;"
                "s=GeneratedArenaSession(root_seed_factory=lambda:8);"
                "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read());it=iter((20,1));"
                "exec('def roll(ctx,dice):\\n value=next(it);ctx.trace.append(RandomDraw(ctx.action_id,dice,int(dice[2:].split(\"+\")[0]),value));return value');"
                "cm=patch.object(_ProvisionalRandom,'roll',roll);cm.start();"
                "exec('while v[\"disarm_action\"][\"status\"]==\"executing\":\\n v=s.advance_one_second()');cm.stop();"
                "e=s.active_candidate.encounter;w=s.active_candidate.universe.get_object_by_id(sys.argv[2]);"
                "a=e.get_being(sys.argv[3]);d=e.get_being(sys.argv[4]);"
                "print(json.dumps({'outcome':v['disarm_action']['outcome'],'object':w.id,'owner':w.parent_container_id,'hand':a.current.body_parts[sys.argv[5]],'defender_hand':d.current.body_parts.get('right hand')}))")
            child=subprocess.run([sys.executable,'-c',child_code,str(saved),target_weapon.id,
                player.id,defender.id,free_hand],cwd=ROOT,check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(child.stdout),{
            'outcome':'disarmed_taken','object':target_weapon.id,'owner':player.id,
            'hand':target_weapon.id,'defender_hand':None})

    def test_break_weapon_http_choice_restores_pending_actual_weapon_action(self):
        status,page=self.request("/")
        self.assertEqual(status,200)
        self.assertIn("function submitBreakWeapon(handle,unarmed=false)",page)
        self.assertIn("/api/generated/break-weapon",page)
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261109,
            ground_loadout_profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text()))
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"5000000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        encounter=candidate.encounter
        player=candidate.participants[0].native.being
        opponent=candidate.participants[1].native.being
        # This test-authored native Arena starts with represented close positions
        # and an actual opposing weapon; the browser receives only its opaque
        # perceived Being handle.
        from spatial.state import CartesianPosition
        origin=player.get_position()
        opponent.set_position(CartesianPosition(origin.x+.1,origin.y,origin.z))
        player.set_hex_facing(nearest_facing((.1,0,0)))
        from melee_combat import MeleeStrike
        opponent_weapon=next(iter(opponent.armed_with(candidate.universe).values()))
        opponent_weapon_obj=candidate.universe.get_object_by_id(opponent_weapon)
        opponent.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                        opponent_weapon_obj.current.obj_type, 3)
        player_weapon_id = next(iter(player.armed_with(candidate.universe).values()))
        player_weapon = candidate.universe.get_object_by_id(player_weapon_id)
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(),
                                      player_weapon.current.obj_type, 2)
        opponent_weapon_obj.current.hit_points=1
        opponent_weapon_obj.current.hardness=0
        from arena_perception import initialize_arena_perception
        initialize_arena_perception(encounter)
        from action import Action
        attack=MeleeStrike(encounter,opponent.id,player.id,opponent_weapon,
            motion='thrust',reach=2)
        attack.end_time=7
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        attack.start_time=encounter.time
        attack.end_time=encounter.time+6
        encounter.schedule_action(attack)
        status,view=self.request("/api/generated/advance",{"seconds":1})
        self.assertEqual(status,200,view)
        handle=self.session._view_handles[opponent.id]
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected[1])
        row=next(item for item in inspected[1]["action_catalog"]["entries"]
                 if item["name"].casefold()=="break weapon (armed)")
        self.assertEqual(row["status"],"available",row["reason"])
        status,accepted=self.request("/api/generated/break-weapon",{"handle":handle})
        self.assertEqual(status,200,accepted)
        action=next(member.action for choice in encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is Action
            and member.action.event_type=="break weapon")
        self.assertEqual(action.break_weapon_id,opponent_weapon)
        saved=self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"pending-break.json";path.write_bytes(saved)
            script="\n".join((
                "import json,sys",
                "from unittest.mock import patch",
                "from action_evaluation import _ProvisionalRandom,RandomDraw",
                "from arena_browser_session import GeneratedArenaSession",
                "s=GeneratedArenaSession(root_seed_factory=lambda:1)",
                "v=s.load_encounter_bytes(open(sys.argv[1],'rb').read())",
                "c=s.active_candidate",
                "pair=next((r,m) for r in c.encounter._choice_book._choices.values() for m in r.members if getattr(m.action,'event_type',None)=='break weapon')",
                "r,m=pair; a=m.action",
                "target=next(m.action for r in c.encounter._choice_book._choices.values() for m in r.members if getattr(m.action,'id',None)==sys.argv[2])",
                "assert a.break_weapon_id==sys.argv[3] and c.encounter.time==2 and r.view.state=='accepted'",
                "values=iter((20,20,4,4,4)); original=_ProvisionalRandom.roll",
                "def roll(ctx,dice):",
                "    if ctx.action_id==a.id:",
                "        value=next(values); ctx.trace.append(RandomDraw(ctx.action_id,dice,int(dice[2:].split('+')[0]),value)); return value",
                "    return original(ctx,dice)",
                "patcher=patch.object(_ProvisionalRandom,'roll',roll); patcher.start()",
                "while a.id not in c.encounter.finished_action_list and c.encounter.time<7: v=s.advance_one_second()",
                "break_outcome=c.encounter.inspect_committed(6).action(a.id).facts.outcome; hp=c.universe.get_object_by_id(a.break_weapon_id).hit_points()",
                "while target.id not in c.encounter.finished_action_list and c.encounter.time<7: v=s.advance_one_second()",
                "patcher.stop(); attack_outcome=c.encounter.inspect_committed(7).action(target.id).facts.outcome",
                "print(json.dumps({'time':c.encounter.time,'weapon':a.break_weapon_id,'action':a.id,'finished':a.id in c.encounter.finished_action_list,'break':break_outcome,'hp':hp,'attack':attack_outcome}))"))
            env=dict(os.environ);env['PYTHONPATH']=os.pathsep.join((str(ROOT.parent/'npc-generator'),str(ROOT/'tests'),str(ROOT/'src'),str(ROOT/'examples')))
            restored=subprocess.run([sys.executable,"-B","-c",script,str(path),attack.id,opponent_weapon],cwd=ROOT,env=env,
                check=False,capture_output=True,text=True,timeout=90)
            self.assertEqual(restored.returncode,0,restored.stderr)
            evidence=json.loads(restored.stdout)
            self.assertEqual({key:evidence[key] for key in ('time','weapon','action','finished')},
                {"time":7,"weapon":opponent_weapon,"action":action.id,"finished":True})
            self.assertEqual(evidence['break'],'broken')
            self.assertEqual(evidence['hp'],0)
            self.assertEqual(evidence['attack'],'weapon_unavailable')

    def test_r74_unarmed_break_weapon_is_exposed_and_accepted_through_native_http(self):
        page_status,page=self.request("/")
        self.assertEqual(page_status,200)
        self.assertIn("/api/generated/break-weapon-unarmed",page)
        self.assertIn("actionBreakWeaponUnarmed",page)
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261128,
            ground_loadout_profile=json.loads((ROOT/"tests/fixtures/arena/empty.json").read_text()))
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"5000000","width_cells":"10","height_cells":"5",
            "equipment_mode":"equipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate;encounter=candidate.encounter
        player=candidate.participants[0].native.being
        opponent=candidate.participants[1].native.being
        from spatial.state import CartesianPosition
        origin=player.get_position()
        opponent.set_position(CartesianPosition(origin.x+.1,origin.y,origin.z))
        player.set_hex_facing(nearest_facing((.1,0,0)))
        player.set_skill_level(candidate.universe.get_skill_dictionary(),"unarmed combat",1)
        from melee_combat import MeleeStrike
        opponent_weapon=next(iter(opponent.armed_with(candidate.universe).values()))
        weapon=candidate.universe.get_object_by_id(opponent_weapon)
        weapon.current.hit_points=1;weapon.current.hardness=0
        attack=MeleeStrike(encounter,opponent.id,player.id,opponent_weapon,
            motion='thrust',reach=2)
        self.assertEqual(self.request("/api/generated/run",{})[0],200)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        attack.start_time=encounter.time;attack.end_time=encounter.time+6
        encounter.schedule_action(attack)
        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
        handle=self.session._view_handles[opponent.id]
        inspected=self.request("/api/generated/inspect",{"handle":handle})
        self.assertEqual(inspected[0],200,inspected[1])
        row=next(item for item in inspected[1]["action_catalog"]["entries"]
            if item["name"].casefold()=="break weapon (unarmed)")
        self.assertEqual(row["status"],"available",row["reason"])
        status,accepted=self.request("/api/generated/break-weapon-unarmed",{"handle":handle})
        self.assertEqual(status,200,accepted)
        action=next(member.action for choice in encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is Action
            and member.action.event_type=="break weapon" and member.action.instrument_id is None)
        self.assertEqual(action.break_unarmed,True)
        self.assertEqual(action.break_weapon_id,opponent_weapon)
        wire=self.session.save_encounter_bytes()
        restored_a=GeneratedArenaSession(root_seed_factory=lambda:11)
        restored_b=GeneratedArenaSession(root_seed_factory=lambda:12)
        restored_a.load_encounter_bytes(wire);restored_b.load_encounter_bytes(wire)
        for restored in (restored_a,restored_b):
            restored_action=next(member.action for choice in restored.active_candidate.encounter._choice_book._choices.values()
                for member in choice.members if type(member.action) is Action
                and member.action.event_type=="break weapon" and member.action.instrument_id is None)
            self.assertTrue(restored_action.break_unarmed)
            while restored.active_candidate.encounter.time<6:
                restored.advance_one_second()
        receipt_a=restored_a.active_candidate.encounter.inspect_committed(6).action(action.id)
        receipt_b=restored_b.active_candidate.encounter.inspect_committed(6).action(action.id)
        self.assertEqual(receipt_a.facts,receipt_b.facts)
        self.assertNotEqual(receipt_a.facts.outcome,'unsupported_object')
        self.assertEqual(restored_a.active_candidate.universe.get_object_by_id(opponent_weapon).hit_points(),
            restored_b.active_candidate.universe.get_object_by_id(opponent_weapon).hit_points())
        self.assertEqual(restored_a._rng_cursor.state,restored_b._rng_cursor.state)

    def test_armed_feint_uses_browser_route_and_pending_save_load(self):
        import base64
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("function submitFeint(handle,motion,unarmed=false", page)
        self.assertIn("/api/generated/feint", page)
        self.assertIn("actionFeint", page)
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261107,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "5000000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        player = self.session.active_candidate.participants[0].native.being
        # The current Generator record may leave skills unresolved. This
        # route regression authors the advanced-skill premise it needs.
        player.set_weapon_skill_level(
            self.session.active_candidate.universe.get_weapon_dictionary(), "Dagger", 2)
        self.assertGreater(player.get_weapon_skill_level("Dagger"), 1)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, activated = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        target_id = self.session.active_candidate.participants[1].native.being.id
        target = next(row for row in activated["entities"]
                      if row["category"] == "being"
                      and self.session._view_handles[target_id] == row["handle"])
        status, selected = self.request("/api/generated/inspect", {"handle": target["handle"]})
        self.assertEqual(status, 200)
        feint = next(row for row in selected["action_catalog"]["entries"]
                     if row["name"] == "feint (armed)")
        self.assertEqual(feint["status"], "available", feint["reason"])
        status, accepted = self.request("/api/generated/feint", {
            "handle": target["handle"], "motion": "thrust"})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["feint_action"]["status"], "executing")
        pending = self.session.save_encounter_bytes()
        with tempfile.TemporaryDirectory() as directory:
            save_path = Path(directory) / "pending-feint.json"
            save_path.write_bytes(pending)
            script = (
                "import base64,json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:8); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=s._view_unlocked();\n"
                "while v['feint_action']['status']=='executing':\n v=s.advance_one_second()\n"
                "print(json.dumps({'view':v,'save':base64.b64encode(s.save_encounter_bytes()).decode('ascii')}))")
            process = subprocess.run([sys.executable, "-c", script, str(save_path)],
                cwd=ROOT, check=False, capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            restored = json.loads(process.stdout)
        completed = self.session._view_unlocked()
        while completed["feint_action"]["status"] == "executing":
            completed = self.session.advance_one_second()
        self.assertEqual(restored["view"]["time_seconds"], completed["time_seconds"])
        self.assertEqual(restored["view"]["feint_action"], completed["feint_action"])
        self.assertEqual(completed["feint_action"]["status"], "completed")
        native = self.session.active_candidate.encounter.inspect_committed(
            int(completed["time_seconds"]))
        receipt = native.action(self.session._player_feint_action(
            self.session.active_candidate, player).id)
        self.assertIn(receipt.facts.outcome, ("success", "failure", "out_of_reach"))
        self.assertFalse(receipt.facts.effects)
        for key in ("name", "hex_facing", "posture", "cell", "position_meters"):
            self.assertEqual(restored["view"]["player"][key], completed["player"][key])
        completed_restore = GeneratedArenaSession(root_seed_factory=lambda: 9)
        restored_completed = completed_restore.load_encounter_bytes(
            base64.b64decode(restored["save"], validate=True))
        self.assertEqual(restored_completed["time_seconds"], completed["time_seconds"])
        self.assertEqual(restored_completed["feint_action"], completed["feint_action"])

    def test_unarmed_feint_is_composed_by_shipped_ui_and_survives_fresh_load(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Unarmed Feint body profile and motion", page)
        self.assertIn("body_region:item.body_region", page)
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261108,
            ground_loadout_profile=json.loads(
                (ROOT / "tests/fixtures/arena/empty.json").read_text()))
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "5000000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player, target = (row.native.being for row in candidate.participants)
        player.current.skills.skills['unarmed combat'] = 2
        player.current.skills.weapon_skills['Dagger'] = 2
        initial_position = player.get_position()
        target.set_position(CartesianPosition(initial_position.x + 0.2,
            initial_position.y, initial_position.z))
        player.set_hex_facing(nearest_facing((1.0, 0.0, 0.0)))
        candidate.encounter.difficulty_class = 1
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, activated = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        target_handle = self.session._view_handles[target.id]
        target_row = next(row for row in activated["entities"]
            if row["category"] == "being" and row["handle"] == target_handle)
        status, selected = self.request("/api/generated/inspect", {"handle": target_row["handle"]})
        self.assertEqual(status, 200)
        feint = next(row for row in selected["action_catalog"]["entries"]
                     if row["name"] == "feint (unarmed)")
        self.assertEqual(feint["status"], "available", feint["reason"])
        self.assertTrue(any(row.get("motion") == "thrust"
            and row.get("body_region") == "Arm"
            and row.get("duration_seconds") == 2
            and row.get("strategy_limits", {}).get("pool") is not None
            for row in feint["motions"]))
        status, accepted = self.request("/api/generated/action-program", {
            "components": [{"kind": "feint", "handle": target_row["handle"],
                "motion": "thrust", "unarmed": True, "body_region": "Arm",
                "strategy": {"attack": 1}}]})
        self.assertEqual(status, 200, accepted)
        feint_action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members if member.action.event_type == "feint")
        self.assertEqual(feint_action.feint_motion, "thrust")
        self.assertEqual(feint_action.body_region, "Arm")
        self.assertEqual(feint_action.strategy.attack, 1)
        self.assertEqual(feint_action.end_time, 3)
        with tempfile.TemporaryDirectory() as directory:
            save_path = Path(directory) / "pending-unarmed-feint.arena"
            save_path.write_bytes(self.session.save_encounter_bytes())
            script = (
                "import json,sys; import tests.test_generated_arena_browser; "
                "from arena_browser_session import GeneratedArenaSession; "
                "s=GeneratedArenaSession(root_seed_factory=lambda:91); "
                "s.load_encounter_bytes(open(sys.argv[1],'rb').read()); "
                "v=s._view_unlocked();\n"
                "while v['feint_action']['status']=='executing':\n v=s.advance_one_second()\n"
                "c=s.active_candidate; a=c.participants[0].native.being; "
                "f=s._player_feint_action(c,a); "
                "r=c.encounter.inspect_committed(int(v['time_seconds'])).action(f.id); "
                "handle=s._view_handles[f.target_id]; s.choose_melee_strike({'handle':handle,'motion':'thrust'}); "
                "strike=next(m.action for rec in c.encounter._choice_book._choices.values() for m in rec.members "
                "if type(m.action).__name__=='MeleeStrike' and m.action.actor_id==a.id); "
                "print(json.dumps({'view':v,'outcome':r.facts.outcome,'effects':list(r.facts.effects),"
                "'region':f.body_region,'instrument':f.instrument_id,'action_id':f.id,"
                "'followup_feint_source':strike.feint_source_action_id}))")
            child_env = dict(os.environ)
            child_env['PYTHONPATH'] = os.pathsep.join((str(ROOT.parent / 'npc-generator'), str(ROOT / 'tests'),
                str(ROOT / 'src'), str(ROOT / 'examples')))
            process = subprocess.run([sys.executable, "-c", script, str(save_path)],
                cwd=ROOT, env=child_env, check=False, capture_output=True,
                text=True, timeout=60)
            self.assertEqual(process.returncode, 0, process.stderr)
            restored = json.loads(process.stdout)
        self.assertEqual(restored['outcome'], 'success')
        self.assertEqual(restored['effects'], [])
        self.assertEqual(restored['region'], 'Arm')
        self.assertIsNone(restored['instrument'])
        self.assertEqual(restored['view']['feint_action']['status'], 'completed')
        self.assertEqual(restored['followup_feint_source'], restored['action_id'])

    def test_attack_only_browser_requests_drive_native_approach_and_thrust(self):
        profile = json.loads((ROOT / "tests/fixtures/arena/empty.json").read_text())
        self.session = GeneratedArenaSession(
            root_seed_factory=lambda: 20261123, ground_loadout_profile=profile)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only"})
        self.assertEqual(status, 200)
        # A generated Encounter is already active at time zero; autonomous
        # movement can therefore be the current controller state before the
        # first explicit player Advance.
        self.assertEqual(generated["opponent_activity"], "approaching")
        candidate = self.session.active_candidate
        opponent = candidate.participants[1].native.being
        initial_opponent_position = opponent.get_position()
        status, accepted = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        self.assertTrue(accepted["advance_available"])
        status, approached = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(approached["time_seconds"], 1)
        self.assertEqual(approached["opponent_activity"], "approaching")
        first_position = opponent.get_position()
        self.assertNotEqual(first_position, initial_opponent_position)
        self.assertEqual(self.session._opponent_decision(candidate)["kind"], "move")
        status, attack_ready = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        attack_position = opponent.get_position()
        self.assertNotEqual(attack_position, first_position)
        self.assertEqual(attack_ready["opponent_activity"], "attack opportunity")
        status, pending = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(opponent.get_position(), attack_position)
        self.assertEqual(pending["opponent_melee_action"]["status"], "executing")
        self.assertEqual(pending["opponent_melee_action"]["seconds_remaining"], 3)
        self.assertNotIn(opponent.id, json.dumps(pending))
        encoded_pending = json.dumps(pending).lower()
        self.assertNotIn('"destination_cell"', encoded_pending)
        self.assertNotIn('"destination_position_meters"', encoded_pending)
        page_status, page = self.request("/")
        self.assertEqual(page_status, 200)
        self.assertIn("Opponent is approaching.", page)
        self.assertIn("s.opponent_activity==='attack opportunity'", page)

    def test_attack_only_pursuit_resumes_after_ground_object_enters_native_custody(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 14,
            ground_item_descriptions=[{"source_item_id": "pursuit-ground-shield",
                "category": "shield", "native_type_key": "Small shield", "quantity": 1,
                "ordinary": True, "magical": False, "mechanics": None,
                "origin": "uact-full-002-pursuit-test.v1"}])
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only", "root_seed": "14"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        player, opponent = (row.native.being for row in candidate.participants)
        placement = candidate.ground_objects[0]
        shield = candidate.universe.get_object_by_id(placement.native_object_id)
        # The controller correctly waits while a ground Object is present.
        # Move to it and resolve custody through the native Pick up Action.
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(self.session._opponent_decision(candidate)["reason"],
                         "unmodeled_ground_objects")
        placement = candidate.ground_objects[0]
        status, placed = self.request("/api/generated/destination", {
            "column": placement.column, "row": placement.row,
            "rate": "jog", "facing_policy": "turn"})
        self.assertEqual(status, 200, placed)
        for _ in range(3):
            if candidate.arena_map.layout.cell_at_position(player.get_position()) == \
                    candidate.arena_map.layout.cell_at_position(shield.get_position()):
                break
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        self.assertEqual(candidate.arena_map.layout.cell_at_position(player.get_position()),
                         candidate.arena_map.layout.cell_at_position(shield.get_position()))
        handle = self.session._view_handles[shield.id]
        status, accepted = self.request("/api/generated/pickup", {"handle": handle})
        self.assertEqual(status, 200, accepted)
        status, resolved = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, resolved)
        self.assertIsNone(shield.get_position())
        self.assertEqual(shield.parent_container_id, player.id)
        decision = self.session._opponent_decision(candidate)
        self.assertEqual(decision["kind"], "move", decision)
        self.assertNotEqual(decision.get("reason"), "unmodeled_ground_objects")
        self.assertNotIn(shield.id, json.dumps(self.session.public_view()))

    def test_seeded_two_sided_browser_combat_hit_and_fresh_process_continuation(self):
        from action_evaluation import DamageEffect
        from melee_combat import MeleeStrike

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 14)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only",
            "root_seed": "14"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, opponent = (row.native.being for row in candidate.participants)
        player_hp_before, opponent_hp_before = player.get_hit_points(), opponent.get_hit_points()
        self.assertEqual([candidate.universe.get_object_by_id(value).current.obj_type
                          for value in player.weapons], ["Dagger"])
        self.assertEqual([candidate.universe.get_object_by_id(value).current.obj_type
                          for value in opponent.weapons], ["Dagger"])
        # This combat regression authors a close native contact premise. The
        # movement/approach route is verified separately; using an arbitrary
        # far-side hex here made this attack legitimately resolve out of reach.
        from arena_perception import initialize_arena_perception
        player.set_position(CartesianPosition(1.0, 1.0, 0.0))
        opponent.set_position(CartesianPosition(2.1, 1.0, 0.0))
        player.set_hex_facing(nearest_facing((1.1, 0.0, 0.0)))
        opponent.set_hex_facing(nearest_facing((-1.1, 0.0, 0.0)))
        initialize_arena_perception(encounter)
        self.session.public_view()
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, ready = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual((status, ready["time_seconds"]), (200, 1))
        target_handle = self.session._view_handles[opponent.id]
        target_view = self.session.inspect_entity({"handle": target_handle})
        self.assertIsNone(target_view["selected_being"]["condition"]["hit_points_current"])
        self.assertIn("Unknown", target_view["selected_being"]["condition"]["status"])
        status, accepted = self.request("/api/generated/action-program", {"components": [{
            "kind": "melee", "handle": target_handle, "motion": "thrust"}]})
        self.assertEqual(status, 200, accepted)
        strike = next(member.action for record in encounter._choice_book._choices.values()
                      for member in record.members
                      if type(member.action) is MeleeStrike and member.action.actor_id == player.id)
        self.assertEqual(strike.instrument_id, next(iter(player.weapons)))
        for _ in range(4):
            status, state = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, state)
        self.assertEqual(state["time_seconds"], 5)
        player_record = encounter.inspect_committed(5).action(strike.id)
        self.assertEqual(player_record.facts.outcome, "normal")
        self.assertTrue(any(type(effect) is DamageEffect and effect.amount > 0
                            for effect in player_record.facts.effects))
        self.assertLess(opponent.get_hit_points(), opponent_hp_before)
        player_melee_view = state["melee_action"]
        self.assertEqual(player_melee_view["result_label"], "hit")
        self.assertTrue(player_melee_view["damage_committed"])
        self.assertEqual(player_melee_view["weapon_name"], "Dagger")
        self.assertEqual(player_melee_view["impact_distance_meters"],
                         dict(player_record.facts.metadata)["distance"])
        status, state = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual((status, state["time_seconds"]), (200, 6))
        opponent_strikes = [action for action in self.session._all_melee_actions(candidate)
                            if action.actor_id == opponent.id]
        self.assertTrue(opponent_strikes)
        self.assertTrue(any(action.id in encounter.finished_action_list
                            and encounter.inspect_committed(5).action(action.id).facts.outcome
                            == "normal" for action in opponent_strikes))
        self.assertLess(player.get_hit_points(), player_hp_before)
        observer = json.dumps(state)
        self.assertNotIn(opponent.id, observer)

        with tempfile.TemporaryDirectory(prefix="arena-two-sided-fresh-process-") as temp:
            save_path = Path(temp) / "chrome-equivalent-save.json"
            saved_hp = (player.get_hit_points(), opponent.get_hit_points())
            save_path.write_bytes(self.session.save_encounter_bytes())
            child_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
                             PYTHONPATH=os.pathsep.join((str(ROOT / "tests"),
                                 str(ROOT.parent / "npc-generator"), str(ROOT / "src"), str(ROOT / "examples"))))
            child_code = """import json,sys; from pathlib import Path; from arena_browser_session import GeneratedArenaSession; from melee_combat import MeleeStrike; from action_evaluation import DamageEffect; s=GeneratedArenaSession(); v=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes()); c=s.active_candidate; p,o=(r.native.being for r in c.participants); assert c.encounter.time==6 and c.root_seed==14 and v['opponent_strategy']=='attack_only'; actions=s._all_melee_actions(c); ps=next(a for a in actions if a.actor_id==p.id); pf=c.encounter.inspect_committed(5).action(ps.id).facts; assert pf.outcome=='normal' and any(type(e) is DamageEffect and e.amount>0 for e in pf.effects); os=[a for a in actions if a.actor_id==o.id]; assert any(a.id in c.encounter.finished_action_list and c.encounter.inspect_committed(5).action(a.id).facts.outcome=='normal' for a in os); [s.advance_one_second() for _ in range(3)]; assert c.encounter.time==9; print(json.dumps({'restored':6,'continued':9,'player_hp':p.get_hit_points(),'opponent_hp':o.get_hit_points(),'player_hit':'normal','player_damage':sum(e.amount for e in pf.effects if type(e) is DamageEffect and e.amount>0),'opponent_action_count':len(s._all_melee_actions(c))}))"""
            process = subprocess.run([sys.executable, "-B", "-c", child_code, str(save_path)],
                cwd=ROOT, env=child_env, check=False, capture_output=True,
                text=True, timeout=60)
            self.assertEqual(process.returncode, 0, process.stderr)
            restored = json.loads(process.stdout)
        self.assertEqual((restored["restored"], restored["continued"]), (6, 9))
        self.assertEqual((restored["player_hp"], restored["opponent_hp"]), saved_hp)
        self.assertGreater(restored["player_damage"], 0)
        self.assertGreaterEqual(restored["opponent_action_count"], 2)

    def test_pending_multi_shield_allocation_restores_and_commits_in_fresh_process(self):
        """A multi-shield allocation keeps both shield identities across OS processes."""
        from action_evaluation import DamageEffect, ProtectionEffect
        from melee_combat import MeleeStrike

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 14)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "attack_only", "root_seed": "14"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, defender = (row.native.being for row in candidate.participants)
        player.set_weapon_skill_level(candidate.universe.get_weapon_dictionary(), "Dagger", 2)
        from weapon import author_forearm_buckler_attachment
        shield_id = candidate.universe.make_weapon_for_being(
            defender.id, "Small shield", "Authored passive shield")
        candidate.universe.arm_being(defender.id, shield_id, "shield hand")
        magic_shield = candidate.universe.get_object_by_id(shield_id)
        magic_shield.current.is_magical = True
        magic_shield.current.magic_bonus = 2
        buckler_id = candidate.universe.make_weapon_for_being(
            defender.id, "Buckler", "Authored attached buckler")
        buckler = candidate.universe.get_object_by_id(buckler_id)
        defender.possessions.append(buckler_id)
        buckler.parent_container_id = defender.id
        author_forearm_buckler_attachment(buckler, defender.id, "right")
        shield_ids = [shield_id, buckler_id]
        player.set_position(CartesianPosition(1.0, 1.0, 0.0))
        defender.set_position(CartesianPosition(2.1, 1.0, 0.0))
        player.set_hex_facing(nearest_facing((1.1, 0.0, 0.0)))
        defender.set_hex_facing(nearest_facing((-1.1, 0.0, 0.0)))
        from arena_perception import initialize_arena_perception
        initialize_arena_perception(encounter)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, moved = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, moved)
        handle = self.session._view_handles[defender.id]
        status, accepted = self.request("/api/generated/action-program", {
            "components": [{"kind": "melee", "handle": handle, "motion": "thrust"}]})
        self.assertEqual(status, 200, accepted)
        strike = next(member.action for record in encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action) is MeleeStrike and member.action.actor_id == player.id)
        strike_weapon = candidate.universe.get_object_by_id(strike.instrument_id)
        strike_weapon.current.is_magical = True
        strike_weapon.current.magic_bonus = 2
        self.session.advance_one_second()
        encounter.allocate_passive_shield_coverage(defender.id, shield_id, (strike.id,),
            per_attack_allocations={strike.id: (1, 0)})
        try:
            self.session.save_native_encounter_bytes()
        except ArenaBrowserRequestError as exc:
            self.fail(str(exc))
        save_handler = object.__new__(make_handler(self.session))
        save_handler.path = "/api/generated/save"
        save_handler.server = type("FakeServer", (), {"server_port": 8000})()
        save_handler.wfile = io.BytesIO()
        saved = {}
        save_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: saved.update(
            status=status, body=body, content_type=content_type, headers=extra_headers)
        save_handler.do_GET()
        self.assertEqual(saved["status"], 200, saved)
        self.assertEqual(saved["content_type"], "application/octet-stream")
        pending = saved["body"]
        self.assertIsInstance(pending, bytes)
        restored_session = GeneratedArenaSession()
        load_handler_type = make_handler(restored_session)
        load_handler = object.__new__(load_handler_type)
        load_handler.path = "/api/generated/load"
        load_handler.server = type("FakeServer", (), {"server_port": 8000})()
        load_handler.wfile = io.BytesIO()
        load_handler.rfile = io.BytesIO(pending)
        load_handler.headers = {"Content-Length": str(len(pending)),
                                "Content-Type": "application/octet-stream"}
        load_result = {}
        load_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: load_result.update(
            status=status, body=body, content_type=content_type)
        load_handler.do_POST()
        self.assertEqual(load_result["status"], 200)
        loaded_encounter = restored_session.active_candidate.encounter
        self.assertEqual(loaded_encounter._shield_allocation_choices,
                         encounter._shield_allocation_choices)
        shield_hp_before = candidate.universe.get_object_by_id(shield_id).hit_points()
        with tempfile.TemporaryDirectory(prefix="arena-passive-shield-fresh-process-") as temp:
            pending_path = Path(temp) / "pending-shield-strike.json"
            pending_path.write_bytes(pending)
            child_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
                PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"), str(ROOT / "tests"),
                                            str(ROOT / "src"), str(ROOT / "examples"))))
            code = """import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
from action_evaluation import DamageEffect,ProtectionEffect
s=GeneratedArenaSession();s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
c=s.active_candidate; strike_id,shield_id,other_shield_id,defender_id=sys.argv[2:6]
assert c.encounter.time==2 and c.universe.get_object_by_id(shield_id).hit_points()>0
assert {shield_id,other_shield_id}.issubset(set(c.universe.get_object_by_id(defender_id).shielded_with(c.universe).values())), (other_shield_id, c.universe.get_object_by_id(defender_id).shielded_with(c.universe), c.universe.get_object_by_id(other_shield_id).current.obj_type, c.universe.get_object_by_id(other_shield_id).current.tags, c.universe.get_object_by_id(other_shield_id).parent_container_id, c.universe.get_object_by_id(defender_id).possessions, c.universe.get_object_by_id(defender_id).weapons)
assert any(row==(5,defender_id,shield_id,((strike_id,1,0),))
           for row in c.encounter._shield_allocation_choices), c.encounter._shield_allocation_choices
assert any(a.id==strike_id and a.end_time==5 for a in s._all_melee_actions(c))
for _ in range(3): s.advance_one_second()
facts=c.encounter.inspect_committed(5).action(strike_id).facts
assert facts.outcome=='normal', (facts.outcome, facts.effects)
protection=next(x for x in facts.effects if type(x) is ProtectionEffect
                and x.layer=='shield' and x.target_id==shield_id)
damage=sum(x.amount for x in facts.effects if type(x) is DamageEffect
           and x.target_id==shield_id and x.component=='shield')
shield=c.universe.get_object_by_id(shield_id)
weapon=c.universe.get_object_by_id(next(a.instrument_id for a in s._all_melee_actions(c)
    if a.id==strike_id))
assert (weapon.current.is_magical,weapon.current.magic_bonus)==(True,2)
assert (shield.current.is_magical,shield.current.magic_bonus)==(True,2)
effective_size=max(1,int(shield.get_weapon_size())-1)
assert damage==(max(0,protection.incoming-effective_size)
                if protection.intercepted else 0)
assert shield.hit_points()==int(sys.argv[6])-damage
print(json.dumps({'time':c.encounter.time,'outcome':facts.outcome,'shield_id':shield.id,
                  'damage':damage,'shield_hp':shield.hit_points(),'intercepted':protection.intercepted,
                  'incoming':protection.incoming,'passed':protection.passed}))"""
            process = subprocess.run([sys.executable, "-B", "-c", code,
                str(pending_path), strike.id, shield_id, shield_ids[1], defender.id,
                str(shield_hp_before)], cwd=ROOT,
                env=child_env, capture_output=True, text=True, timeout=60)
            self.assertEqual(process.returncode, 0, process.stderr)
            restored = json.loads(process.stdout)
        self.assertEqual(restored["time"], 5)
        self.assertEqual(restored["outcome"], "normal")
        self.assertEqual(restored["shield_id"], shield_id)
        self.assertTrue(restored["intercepted"])
        self.assertGreaterEqual(restored["incoming"], 1)
        self.assertLessEqual(restored["passed"], restored["incoming"])
        self.assertGreaterEqual(restored["damage"], 0)
        self.assertEqual(restored["shield_hp"], shield_hp_before - restored["damage"])

    def test_observer_safe_zero_cost_shield_allocation_control(self):
        from dataclasses import replace
        from arena_perception import ArenaPerceptionEvidence
        from melee_combat import MeleeStrike
        from spatial.state import CartesianPosition
        from spatial.geometry import Sphere
        from strategy import Strategy
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 14)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none", "root_seed": "14"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, opponent = (row.native.being for row in candidate.participants)
        opponent.set_position(CartesianPosition(player.get_position().x + .1,
            player.get_position().y, player.get_position().z))
        opponent.set_hex_facing(nearest_facing((player.get_position().x - opponent.get_position().x,
            player.get_position().y - opponent.get_position().y, 0)))
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        evidence = replace(next(row for row in ledger.current if row.entity_id == opponent.id),
                           position=opponent.get_position(), time=0.0)
        ledger._current[opponent.id] = evidence
        ledger._history = [evidence if row.entity_id == opponent.id else row
                           for row in ledger.history]
        for hand, item_id in tuple(player.current.body_parts.items()):
            if hand in ("left hand", "right hand") and item_id is not None:
                player.current.body_parts[hand] = None
                if item_id in player.weapons:
                    player.weapons.remove(item_id)
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        shield_ids = []
        for hand, name in (("left hand", "Player left allocation shield"),
                           ("right hand", "Player right allocation shield")):
            shield_id = encounter.make_weapon_for_being(player.id, "Small shield", name)
            encounter.arm_being(player.id, shield_id, hand)
            shield = candidate.universe.get_object_by_id(shield_id)
            shield.parent_container_id = player.id
            evidence = ArenaPerceptionEvidence(player.id, shield_id, "object", shield.name,
                "Small shield", None, "carried", 0, 0.0, owner_id=player.id,
                equipment_status=f"held in {hand}")
            ledger._current[shield_id] = evidence
            ledger._history.append(evidence)
            shield_ids.append(shield_id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        weapon_id = next(iter(opponent.armed_with(candidate.universe).values()))
        strike = MeleeStrike(encounter, opponent.id, player.id, weapon_id,
                             motion="swing", reach=20, strategy=Strategy(timing=3))
        encounter.schedule_action(strike)
        hidden = candidate.universe.get_object_by_id(
            candidate.universe.make_being("Human", "Unobserved attacker"))
        hidden.set_position(opponent.get_position())
        hidden.set_geometry(Sphere(.25))
        hidden.set_hit_points(100)
        encounter.add_being(hidden.id)
        from arena_perception import ArenaPerceptionLedger
        hidden._arena_perception_ledger = ArenaPerceptionLedger(hidden.id)
        encounter.mark_aware(hidden.id, player.id)
        hidden_weapon = candidate.universe.make_weapon_for_being(
            hidden.id, "Dagger", "Unobserved attack weapon")
        candidate.universe.arm_being(hidden.id, hidden_weapon, "right hand")
        hidden_strike = MeleeStrike(encounter, hidden.id, player.id, hidden_weapon,
                                    motion="swing", reach=20, strategy=Strategy(timing=3))
        encounter.schedule_action(hidden_strike)
        self.session.advance_one_second()
        state = self.session._view_unlocked()
        entries = [row for row in state["action_catalog"]["controls"]
                   if row["name"] == "Allocate passive shield coverage"]
        self.assertEqual(len(entries), 2)
        self.assertEqual({row["shield_handle"] for row in entries},
                         {self.session._view_handles[key] for key in shield_ids})
        self.assertTrue(all(len(row["attack_options"]) == 1 for row in entries))
        self.assertEqual(self.session._view_handles.get(hidden.id), None)
        allocated_shield_id = next(key for key in shield_ids
            if self.session._view_handles[key] == entries[0]["shield_handle"])
        allocated_shield = candidate.universe.get_object_by_id(allocated_shield_id)
        allocated_shield.current.is_magical = True
        allocated_shield.current.magic_bonus = 2
        attacker_weapon = candidate.universe.get_object_by_id(weapon_id)
        attacker_weapon.current.is_magical = True
        attacker_weapon.current.magic_bonus = 2
        before_time = encounter.time
        before_reservations = encounter.active_reservations
        status, accepted = self.request("/api/generated/shield-allocation", {
            "shield_handle": entries[0]["shield_handle"],
            "attack_handles": [entries[0]["attack_options"][0]["handle"]],
            "attack_allocations": [{
                "handle": entries[0]["attack_options"][0]["handle"],
                "size_points": 1}]})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(encounter.time, before_time)
        self.assertEqual(encounter.active_reservations, before_reservations)
        self.assertEqual(encounter._shield_allocation_choices[-1],
            (strike.end_time, player.id, allocated_shield_id, ((strike.id, 1, 0),)))
        before_choices = tuple(encounter._shield_allocation_choices)
        refreshed_entries = [row for row in accepted["action_catalog"]["controls"]
                             if row["name"] == "Allocate passive shield coverage"]
        self.assertEqual(len(refreshed_entries), 2)
        status, refused = self.request("/api/generated/shield-allocation", {
            "shield_handle": refreshed_entries[1]["shield_handle"],
            "attack_handles": [refreshed_entries[1]["attack_options"][0]["handle"]]})
        self.assertEqual(status, 409, refused)
        self.assertIn("one incoming attack cannot be assigned to multiple passive shields",
                      refused["error"])
        self.assertEqual(tuple(encounter._shield_allocation_choices), before_choices)
        self.assertEqual(encounter.time, before_time)

    def test_tower_shield_plant_uses_http_route_and_shipped_facing_control(self):
        from arena_perception import ArenaPerceptionEvidence
        from activities import ShieldEquipmentAction
        from examples.arena_web import _GENERATED_PAGE
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261163)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none", "root_seed": "20261163"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        player.set_hex_facing(0)
        shield_id = candidate.encounter.make_weapon("Tower shield", "HTTP tower shield")
        shield = candidate.universe.get_object_by_id(shield_id)
        player.possessions.append(shield_id)
        shield.parent_container_id = player.id
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        evidence = ArenaPerceptionEvidence(player.id, shield.id, "object", shield.name,
            "Tower shield", None, "carried", 0, 0.0)
        ledger._current[shield.id] = evidence
        ledger._history.append(evidence)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        state = self.request("/api/generated/state")[1]
        row = next(item for item in state["entities"]
                   if item["handle"] == self.session._view_handles[shield.id])
        status, inspected = self.request("/api/generated/inspect", {"handle": row["handle"]})
        self.assertEqual(status, 200, inspected)
        plant = next(item for item in inspected["action_catalog"]["entries"]
                     if item["name"] == "Plant Tower Shield")
        self.assertEqual(plant["duration_seconds"], 2)
        self.assertEqual({item["facing"] for item in plant["facings"]}, {11, 0, 1})
        status, accepted = self.request("/api/generated/shield-equipment", {
            "handle": row["handle"], "hand": None, "operation": "plant", "facing": 0})
        self.assertEqual(status, 200, accepted)
        action = next(member.action for choice in candidate.encounter._choice_book._choices.values()
                      for member in choice.members if type(member.action) is ShieldEquipmentAction)
        self.assertEqual(action.operation, "plant")
        self.assertEqual(action.end_time - action.start_time, 2)
        self.assertIn("Tower shield facing", _GENERATED_PAGE)
        self.assertIn("submitShieldEquipment", _GENERATED_PAGE)

    def test_visible_projectile_flight_has_private_opaque_shield_allocation_handle(self):
        from arena_perception import ArenaPerceptionEvidence
        from spatial.state import CartesianPosition
        from throwing import ProjectileFlight

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 15)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "equipped", "opponent_strategy": "none", "root_seed": "15"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, opponent = (row.native.being for row in candidate.participants)
        # The fixture's native hand state is established before the first
        # receipt so checkpoint inspection remains authoritative.
        for hand, item_id in tuple(player.current.body_parts.items()):
            if hand in ("left hand", "right hand") and item_id is not None:
                player.current.body_parts[hand] = None
                if item_id in player.weapons:
                    player.weapons.remove(item_id)
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        shield_ids = []
        for hand, name in (("left hand", "Observed-flight left shield"),
                           ("right hand", "Observed-flight right shield")):
            shield_id = encounter.make_weapon_for_being(player.id, "Small shield", name)
            encounter.arm_being(player.id, shield_id, hand)
            shield = candidate.universe.get_object_by_id(shield_id)
            shield.parent_container_id = player.id
            evidence = ArenaPerceptionEvidence(player.id, shield_id, "object", shield.name,
                "Small shield", None, "carried", encounter.time, encounter.time,
                owner_id=player.id, equipment_status=f"held in {hand}")
            ledger._current[shield_id] = evidence
            ledger._history.append(evidence)
            shield_ids.append(shield_id)
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        status, _ = self.request("/api/generated/destination", {
            "column": 8, "row": 1, "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        status, _ = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        visible_id = candidate.universe.make_object_for_being(opponent.id, "Rock", "Observed rock")
        hidden_id = candidate.universe.make_object_for_being(opponent.id, "Rock", "Unseen rock")
        player_position = player.get_position()
        flight = ProjectileFlight("observed-flight/source", .5, 2.0,
            CartesianPosition(1, 0, 1), player_position, (1.0, 0.0, 0.0),
            player_position.z, (encounter.id, 1, "observed-flight/source", "effect", 0),
            target_id=player.id, attacker_id=opponent.id, damage_potential=3)
        candidate.universe.get_object_by_id(visible_id).__dict__["_projectile_flight"] = flight
        candidate.universe.get_object_by_id(hidden_id).__dict__["_projectile_flight"] = flight
        encounter.add_object(visible_id)
        encounter.add_object(hidden_id)
        evidence = ArenaPerceptionEvidence(player.id, visible_id, "object", "Observed rock",
            "Rock", flight.position_at(.75), "present", 1, .75)
        ledger._current[visible_id] = evidence
        ledger._history.append(evidence)

        before_time = encounter.time
        state = self.session._view_unlocked()
        entries = [row for row in state["action_catalog"]["controls"]
                   if row["name"] == "Allocate passive shield coverage"]
        self.assertEqual(len(entries), 2)
        self.assertTrue(all([option["kind"] for option in row["attack_options"]
                             if option["kind"] == "visible projectile flight"]
                            for row in entries))
        visible_handles = [option["handle"] for row in entries for option in row["attack_options"]]
        self.assertEqual(len(visible_handles), 2)
        self.assertNotIn(hidden_id, self.session._shield_attack_handles.values())
        status, accepted = self.request("/api/generated/shield-allocation", {
            "shield_handle": entries[0]["shield_handle"],
            "attack_handles": [entries[0]["attack_options"][0]["handle"]]})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(encounter.time, before_time)
        self.assertEqual(encounter._shield_allocation_choices[-1][3], (visible_id,))

    def enable_trace(self):
        import io
        stream = io.StringIO()
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107,
                                             trace_ui=True, trace_stream=stream)
        return stream

    def test_fixed_generated_candidates_classify_hp_refusal_and_native_race_import(self):
        import copy
        from movement_intent import MovementIntentRefusal
        from arena_browser_session import _safe_movement_refusal

        # This fixed root reproduces the observed cases in installed npcgen:
        # Human/0 XP is born at 0 HP, while Human/10,000 XP is mobile but the
        # checked-in native Human template has an empty race field.
        import io
        trace = io.StringIO()
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261108,
                                             trace_ui=True, trace_stream=trace)
        zero_status, zero_view = self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        self.assertEqual(zero_status, 200)
        zero_candidate = self.session.active_candidate
        zero_player = zero_candidate.participants[0].native.being
        zero_target = zero_candidate.participants[1].native.being
        from hex_facing import nearest_facing
        expected_facing = nearest_facing(tuple(b - a for a, b in zip(
            zero_player.get_position().as_tuple(), zero_target.get_position().as_tuple())))
        self.assertEqual((zero_player.current.obj_type, zero_player.current.race,
                          zero_player.get_hit_points()), ("Human", "Human", 0))
        self.assertTrue(0 <= zero_player.hex_facing < 12)
        zero_start = zero_player.get_position()
        zero_address = max(zero_candidate.arena_map.layout.addresses(), key=lambda cell: math.dist(
            zero_candidate.arena_map.layout.center_position(cell, z=zero_start.z).as_tuple(),
            zero_start.as_tuple()))
        selected = self.request("/api/generated/destination", {
            "column": zero_address.column, "row": zero_address.row,
            "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(selected[0], 200)

        ledger = object.__getattribute__(zero_player, "__dict__")["_arena_perception_ledger"]
        opponent = zero_candidate.participants[1].native.being
        before = {
            "time": zero_candidate.encounter.time,
            "position": zero_player.get_position(),
            "facing": zero_player.hex_facing,
            "plan": self.session._movement_plan,
            "rng": self.session._rng_cursor.state,
            "global_rng": random.getstate(),
            "history": copy.copy(zero_candidate.universe.event_history),
            "pending": list(zero_candidate.encounter.pending_action_list),
            "choices": zero_candidate.encounter.choice_state,
            "awareness": (tuple(zero_candidate.encounter.aware_beings(zero_player.id)),
                          tuple(zero_candidate.encounter.aware_beings(opponent.id))),
            "evidence": tuple(ledger.current),
        }
        status, refusal = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 409)
        self.assertEqual(refusal["movement_refusal"], {
            "category": "actor_unable_to_move",
            "message": ("Your Being is at 0 HP or below and cannot take voluntary movement under "
                        "the adopted rules. No Encounter time or position changed; your destination "
                        "plan remains selected."),
        })
        self.assertEqual(zero_candidate.encounter.time, before["time"])
        self.assertEqual(zero_player.get_position(), before["position"])
        self.assertEqual(zero_player.hex_facing, before["facing"])
        self.assertIs(self.session._movement_plan, before["plan"])
        self.assertEqual(self.session._rng_cursor.state, before["rng"])
        self.assertEqual(random.getstate(), before["global_rng"])
        self.assertEqual(zero_candidate.universe.event_history, before["history"])
        self.assertEqual(list(zero_candidate.encounter.pending_action_list), before["pending"])
        self.assertEqual(zero_candidate.encounter.choice_state, before["choices"])
        self.assertEqual((tuple(zero_candidate.encounter.aware_beings(zero_player.id)),
                          tuple(zero_candidate.encounter.aware_beings(opponent.id))),
                         before["awareness"])
        self.assertEqual(tuple(ledger.current), before["evidence"])
        self.assertEqual(self.session.public_view()["movement_plan"], selected[1]["movement_plan"])
        self.assertNotIn(opponent.id, json.dumps(refusal))
        self.assertNotIn("seed", json.dumps(refusal).lower())
        self.assertNotIn("MovementIntentRefusal", json.dumps(refusal))
        self.assertIn("reason=actor_unable_to_move", trace.getvalue())
        self.assertNotIn("ineligible_actor", trace.getvalue())
        self.assertNotIn(opponent.id, trace.getvalue())
        self.assertTrue(zero_candidate.generator_context["rules_sha256"])

        # Privileged integration diagnostics retain the exact native code and
        # message behind the browser-safe refusal category.
        with self.assertRaises(ArenaBrowserRequestError) as native_error:
            self.session.advance_one_second()
        cause = native_error.exception.__cause__
        while cause is not None and not hasattr(cause, "code"):
            cause = cause.__cause__
        self.assertEqual((cause.code, str(cause)),
                         ("ineligible_actor", "a Being at 0 HP or below cannot choose voluntary movement"))
        self.assertEqual(_safe_movement_refusal(MovementIntentRefusal(
            "no_movement_rate", "privileged detail"))["category"], "rate_unavailable")
        self.assertEqual(_safe_movement_refusal(MovementIntentRefusal(
            "unknown_movement_limit", "privileged detail"))["category"],
            "native_prerequisite_unavailable")
        self.assertEqual(_safe_movement_refusal(MovementIntentRefusal(
            "unsupported_race", "private race value"))["category"],
            "unsupported_movement_profile")

        # The same documented root seed at positive XP proves the template
        # race omission was a data-import defect, not a valid race refusal.
        for rate in ("walk", "sprint"):
            self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261108)
            status, generated = self.request("/api/generated/generate", {
                "starting_experience": "10000", "width_cells": "5", "height_cells": "5"})
            self.assertEqual(status, 200)
            candidate = self.session.active_candidate
            player = candidate.participants[0].native.being
            self.assertEqual(player.current.race, "Human")
            self.assertGreater(player.get_hit_points(), 0)
            self.assertTrue(0 <= player.hex_facing < 12)
            start = player.get_position()
            layout = candidate.arena_map.layout
            origin = layout.cell_at_position(start)
            occupied = {layout.cell_at_position(row.native.being.get_position())
                for row in candidate.participants[1:]}
            occupied.update(HexAddress(row.column, row.row)
                            for row in candidate.ground_objects)
            from movement_intent import MovementIntentRefusal, _movement_hexes
            valid_routes = []
            for cell in layout.addresses():
                if cell == origin or cell in occupied:
                    continue
                destination = layout.center_position(cell, z=start.z)
                try:
                    route = _movement_hexes(start, destination, layout) - {origin}
                except MovementIntentRefusal:
                    continue
                if not route & occupied:
                    valid_routes.append((math.dist(start.as_tuple(),
                        destination.as_tuple()), cell))
            self.assertTrue(valid_routes, "native race fixture needs a legal clear route")
            target = max(valid_routes)[1]
            status, plan = self.request("/api/generated/destination", {
                "column": target.column, "row": target.row,
                "rate": rate, "facing_policy": "turn"})
            self.assertEqual(status, 200)
            self.assertEqual(plan["movement_plan"]["rate"], rate)
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200)
            self.assertEqual(advanced["time_seconds"], 1)
            self.assertNotEqual(player.get_position(), start)

        # A distinct generated race/template alias and initial heading remain
        # mobile at zero XP when HP is positive.
        for rate in ("walk", "sprint"):
            self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261109)
            status, _ = self.request("/api/generated/generate", {
                "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
            self.assertEqual(status, 200)
            candidate = self.session.active_candidate
            player = candidate.participants[0].native.being
            self.assertEqual(player.current.race, player._arena_initial_profile["race"])
            self.assertGreater(player.get_hit_points(), 0)
            self.assertTrue(0 <= player.hex_facing < 12)
            start = player.get_position()
            layout = candidate.arena_map.layout
            origin = layout.cell_at_position(start)
            occupied = {layout.cell_at_position(row.native.being.get_position())
                for row in candidate.participants[1:]}
            occupied.update(HexAddress(row.column, row.row)
                            for row in candidate.ground_objects)
            from movement_intent import MovementIntentRefusal, _movement_hexes
            valid_routes = []
            for cell in layout.addresses():
                if cell == origin or cell in occupied:
                    continue
                destination = layout.center_position(cell, z=start.z)
                try:
                    route = _movement_hexes(start, destination, layout) - {origin}
                except MovementIntentRefusal:
                    continue
                if not route & occupied:
                    valid_routes.append((math.dist(start.as_tuple(),
                        destination.as_tuple()), cell))
            self.assertTrue(valid_routes, "low-HP race fixture needs a clear legal route")
            target = max(valid_routes)[1]
            self.assertEqual(self.request("/api/generated/destination", {
                "column": target.column, "row": target.row,
                "rate": rate, "facing_policy": "turn"})[0], 200)
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
            self.assertNotEqual(player.get_position(), start)

    def test_legacy_handler_still_selects_its_original_fixed_scenario_page(self):
        legacy_handler = object.__new__(make_handler(ArenaSession(die_roll=20)))
        legacy_handler.path = "/"
        legacy_handler.wfile = io.BytesIO()
        result = {}
        legacy_handler._send = lambda status, body, content_type="application/json; charset=utf-8": result.update(
            status=status, body=body, content_type=content_type)
        legacy_handler.do_GET()
        self.assertEqual(result["status"], 200)
        self.assertIn("GM / developer Reality view", result["body"])

    def test_empty_page_and_state_offer_native_load_without_an_active_encounter(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('id="saveFile" disabled', page)
        self.assertIn('id="loadFile"', page)
        self.assertIn('id="saveFileInput"', page)
        self.assertIn('accept=".uarena,.zip,application/zip,.json,application/json"', page)
        self.assertIn('/api/generated/save', page)
        self.assertIn('/api/generated/load', page)
        self.assertIn('id="generate"', page)
        self.assertIn('id="spot" disabled', page)
        self.assertIn('id="rate"', page)
        self.assertIn('id="facingPolicy"', page)
        self.assertIn('id="stop"', page)
        self.assertIn("/api/generated/destination", page)
        self.assertIn("/api/generated/stop", page)
        self.assertIn('hex_vertex_offsets_meters', page)
        self.assertIn('ctx.closePath()', page)
        self.assertNotIn("p.column+.5", page)
        status, state = self.request("/api/generated/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["state"], "empty")
        self.assertFalse(state["save_available"])
        self.assertTrue(state["load_available"])
        self.assertFalse(state["spot_available"])
        self.assertIsNone(self.session.active_candidate)
        self.assertEqual(self.request("/api/gm")[0], 404)

    def test_pristine_arena_portable_save_load_and_native_activation(self):
        generated = self.session.generate({"starting_experience": "10000",
            "width_cells": "5", "height_cells": "5"})
        source = self.session.active_candidate
        source_player = source.participants[0].native.being
        source_opponent = source.participants[1].native.being
        self.assertTrue(source.encounter.initiated)
        self.assertEqual(source.encounter.time, 0)
        self.assertFalse(source.encounter.pending_action_list)
        self.assertEqual(self.session._rng_cursor.state,
                         random.Random(source.root_seed).getstate())
        wire = self.session.save_encounter_bytes()
        from arena_browser_session import GeneratedArenaSession
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored_view = restored.load_encounter_bytes(wire)
        target = restored.active_candidate
        target_player = target.participants[0].native.being
        target_opponent = target.participants[1].native.being
        self.assertEqual(restored_view["time_seconds"], 0)
        self.assertTrue(target.encounter.initiated)
        self.assertEqual(target.encounter.progression_mode, "transactional")
        self.assertFalse(target.encounter.pending_action_list)
        self.assertFalse(target.encounter.finished_action_list)
        self.assertFalse(target.encounter.cancelled_action_list)
        self.assertTrue(restored_view["run_available"])
        self.assertEqual((target_player.id, target_opponent.id),
                         (source_player.id, source_opponent.id))
        from checkpoint_reconstruction import _projection
        self.assertEqual(_projection(target_player.current), _projection(source_player.current))
        self.assertEqual(_projection(target_player.original), _projection(source_player.original))
        self.assertEqual(target_player.get_position(), source_player.get_position())
        self.assertEqual(target.encounter.awareness, source.encounter.awareness)
        self.assertEqual(target_player._arena_perception_ledger.history,
                         source_player._arena_perception_ledger.history)
        self.assertEqual(restored._rng_cursor.state, self.session._rng_cursor.state)
        self.assertEqual(restored_view["entities"][0]["name"], generated["entities"][0]["name"])

        start = target_player.get_position()
        from movement_intent import MovementIntentRefusal, _movement_hexes
        layout = target.arena_map.layout
        origin = layout.cell_at_position(start)
        occupied = {layout.cell_at_position(row.native.being.get_position())
            for row in target.participants[1:]}
        occupied.update(HexAddress(row.column, row.row) for row in target.ground_objects)
        clear_routes = []
        for cell in layout.addresses():
            if cell == origin or cell in occupied:
                continue
            destination_position = layout.center_position(cell, z=start.z)
            try:
                route = _movement_hexes(start, destination_position, layout) - {origin}
            except MovementIntentRefusal:
                continue
            if not route & occupied:
                clear_routes.append((math.dist(start.as_tuple(),
                    destination_position.as_tuple()), cell))
        self.assertTrue(clear_routes, "pristine save fixture needs a legal movement route")
        destination = max(clear_routes)[1]
        restored.choose_destination({"column": destination.column, "row": destination.row,
                                     "rate": "walk", "facing_policy": "turn"})
        self.assertTrue(target.encounter.initiated)
        self.assertEqual(target.encounter.progression_mode, "transactional")
        activation_wire = restored.save_encounter_bytes()
        resumed = GeneratedArenaSession(root_seed_factory=lambda: 2)
        resumed.load_encounter_bytes(activation_wire)
        resumed_view = resumed.advance_one_second()
        self.session.choose_destination({"column": destination.column, "row": destination.row,
                                         "rate": "walk", "facing_policy": "turn"})
        uninterrupted_view = self.session.advance_one_second()
        resumed_player = resumed.active_candidate.participants[0].native.being
        uninterrupted_player = self.session.active_candidate.participants[0].native.being
        self.assertEqual(resumed_view["time_seconds"], uninterrupted_view["time_seconds"])
        self.assertEqual(resumed_player.get_position(), uninterrupted_player.get_position())
        self.assertEqual(resumed_player.hex_facing, uninterrupted_player.hex_facing)
        self.assertEqual(resumed._rng_cursor.state, self.session._rng_cursor.state)
        self.assertGreater(len(resumed.save_encounter_bytes()), 0)

    def test_http_save_and_load_use_binary_portable_file_and_atomic_replacement(self):
        import base64
        import hashlib
        self.session.generate({"starting_experience": "10000",
            "width_cells": "5", "height_cells": "5"})
        self.session.choose_run()
        handler_type = make_handler(self.session)
        save_handler = object.__new__(handler_type)
        save_handler.path = "/api/generated/save"
        save_handler.server = type("FakeServer", (), {"server_port": 8000})()
        save_handler.wfile = io.BytesIO()
        saved = {}
        save_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: saved.update(
            status=status, body=body, content_type=content_type, headers=extra_headers)
        save_handler.do_GET()
        self.assertEqual(saved["status"], 200)
        self.assertEqual(saved["content_type"], "application/octet-stream")
        wire = saved["body"]
        from arena_persistence import _NATIVE_SESSION_SCHEMA
        from arena_persistence import ArenaSaveRejected, _canonical as save_canonical
        native_envelope = json.loads(wire)
        self.assertEqual(native_envelope["schema"], _NATIVE_SESSION_SCHEMA)
        self.assertIn("native_state_zlib_base64", native_envelope)
        from native_persistence import load_save
        import zlib
        native_inner = zlib.decompress(base64.b64decode(
            native_envelope["native_state_zlib_base64"], validate=True))
        self.assertGreater(len(native_inner), len(wire))
        native_roots = load_save(native_inner)
        self.assertEqual(native_roots[1].id,
                         self.session.active_candidate.encounter.id)
        with patch("arena_native_snapshot.capture",
                   side_effect=AssertionError(
                       "native Arena Load must not expand compact history")):
            from arena_persistence import decode as decode_arena_save
            decoded_native_session = decode_arena_save(wire)
        self.assertIsNone(decoded_native_session["decoded_native"])
        self.assertEqual(decoded_native_session["native_roots"][1].id,
                         self.session.active_candidate.encounter.id)
        malformed_metadata = dict(native_envelope)
        malformed_metadata["session"] = dict(native_envelope["session"])
        malformed_metadata["session"]["player_id"] = ""
        unsigned_metadata = {key: value for key, value in malformed_metadata.items()
                             if key != "sha256"}
        malformed_metadata["sha256"] = hashlib.sha256(
            save_canonical(unsigned_metadata)).hexdigest()
        with patch("native_persistence.load_save",
                   side_effect=AssertionError("invalid session loaded native Save")):
            with self.assertRaisesRegex(ArenaSaveRejected, "player_id is malformed"):
                __import__("arena_persistence").decode(
                    save_canonical(malformed_metadata))
        with patch("arena_persistence.MAX_NATIVE_STATE_BYTES", len(native_inner) - 1):
            with patch("native_persistence.load_save",
                       side_effect=AssertionError("oversized inner Save was loaded")):
                with self.assertRaisesRegex(ArenaSaveRejected,
                                            "exceeds bounds or has trailing data"):
                    __import__("arena_persistence").decode(wire)
        trailing = dict(native_envelope)
        compressed = base64.b64decode(
            trailing["native_state_zlib_base64"], validate=True) + b"trailing"
        trailing["native_state_zlib_base64"] = base64.b64encode(compressed).decode("ascii")
        unsigned_trailing = {key: value for key, value in trailing.items()
                             if key != "sha256"}
        trailing["sha256"] = hashlib.sha256(save_canonical(unsigned_trailing)).hexdigest()
        with self.assertRaisesRegex(ArenaSaveRejected,
                                    "exceeds bounds or has trailing data"):
            __import__("arena_persistence").decode(save_canonical(trailing))

        replacement = GeneratedArenaSession(root_seed_factory=lambda: 1)
        replacement.generate({"starting_experience": "10000",
            "width_cells": "5", "height_cells": "5"})
        original_candidate = replacement.active_candidate
        load_handler = object.__new__(make_handler(replacement))
        load_handler.path = "/api/generated/load"
        load_handler.server = type("FakeServer", (), {"server_port": 8000})()
        load_handler.wfile = io.BytesIO()
        load_handler.rfile = io.BytesIO(wire)
        load_handler.headers = {"Content-Length": str(len(wire)),
                                "Content-Type": "application/octet-stream"}
        result = {}
        load_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: result.update(
            status=status, body=body, content_type=content_type)
        load_handler.do_POST()
        self.assertEqual(result["status"], 200)
        self.assertIsNot(replacement.active_candidate, original_candidate)
        self.assertEqual(result["body"]["time_seconds"], 0)

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "arena-native-save.uarena"
            source.write_bytes(wire)
            child = subprocess.run([sys.executable, "-B", "-c", """
import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
p=Path(sys.argv[1]); raw=p.read_bytes(); s=GeneratedArenaSession()
view=s.load_encounter_bytes(raw)
assert view['time_seconds']==0
assert s.save_native_encounter_bytes()==raw
print(json.dumps({'encounter_id':s.active_candidate.encounter.id,
 'beings':list(s.active_candidate.encounter.being_list),
 'boundary':s.active_candidate.encounter.last_processed_boundary}))
""", str(source)], cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT / "src") + os.pathsep
                     + str(ROOT / "examples") + os.pathsep
                     + str(ROOT.parent / "npc-generator"),
                     "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True, text=True, timeout=60)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout)["encounter_id"],
                         self.session.active_candidate.encounter.id)

        # Exercise the same normal HTTP Save route after a native boundary has
        # committed real Action/history facts, not only at a pending Choice cut.
        committed_view = self.session.advance_one_second()
        self.assertEqual(committed_view["time_seconds"], 1)
        completed_handler = object.__new__(make_handler(self.session))
        completed_handler.path = "/api/generated/save"
        completed_handler.server = type("FakeServer", (), {"server_port": 8000})()
        completed_handler.wfile = io.BytesIO()
        completed_saved = {}
        completed_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: completed_saved.update(
            status=status, body=body, content_type=content_type, headers=extra_headers)
        completed_handler.do_GET()
        self.assertEqual(completed_saved["status"], 200)
        completed_wire = completed_saved["body"]
        completed_outer = json.loads(completed_wire)
        self.assertEqual(completed_outer["schema"], _NATIVE_SESSION_SCHEMA)
        completed_native = zlib.decompress(base64.b64decode(
            completed_outer["native_state_zlib_base64"], validate=True))
        from native_history import NativeHistoryQuery, _plain, current_recording
        committed_roots = load_save(completed_native)
        committed_history = NativeHistoryQuery(current_recording(committed_roots[1]))
        self.assertEqual(committed_history.inspect_committed_at(1),
            _plain(self.session.active_candidate.encounter.inspect_committed(1)))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "arena-native-committed.uarena"
            source.write_bytes(completed_wire)
            child = subprocess.run([sys.executable, "-B", "-c", """
import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
from native_history import NativeHistoryQuery, _plain, current_recording
raw=Path(sys.argv[1]).read_bytes(); s=GeneratedArenaSession()
view=s.load_encounter_bytes(raw); e=s.active_candidate.encounter
assert view['time_seconds']==1
assert s.save_native_encounter_bytes()==raw
q=NativeHistoryQuery(current_recording(e))
assert q.inspect_committed_at(1)==_plain(e.inspect_committed(1))
print(json.dumps({'encounter_id':e.id,
 'finished':len(e.finished_action_list),
 'boundary':e.last_processed_boundary}))
""", str(source)], cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT / "src") + os.pathsep
                     + str(ROOT / "examples") + os.pathsep
                     + str(ROOT.parent / "npc-generator"),
                     "PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True, text=True, timeout=60)
        self.assertEqual(child.returncode, 0, child.stderr)
        committed_child = json.loads(child.stdout)
        self.assertEqual(committed_child["encounter_id"],
                         self.session.active_candidate.encounter.id)
        self.assertGreater(committed_child["finished"], 0)
        self.assertEqual(committed_child["boundary"], 1)
        committed_replacement = GeneratedArenaSession(root_seed_factory=lambda: 2)
        committed_replacement.generate({"starting_experience": "10000",
            "width_cells": "5", "height_cells": "5"})
        committed_load = object.__new__(make_handler(committed_replacement))
        committed_load.path = "/api/generated/load"
        committed_load.server = type("FakeServer", (), {"server_port": 8000})()
        committed_load.wfile = io.BytesIO()
        committed_load.rfile = io.BytesIO(completed_wire)
        committed_load.headers = {"Content-Length": str(len(completed_wire)),
                                  "Content-Type": "application/octet-stream"}
        committed_result = {}
        committed_load._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: committed_result.update(
            status=status, body=body, content_type=content_type)
        committed_load.do_POST()
        self.assertEqual(committed_result["status"], 200)
        self.assertEqual(committed_result["body"]["time_seconds"], 1)

        pristine = GeneratedArenaSession(root_seed_factory=lambda: 19)
        pristine.generate({"starting_experience": "10000",
                           "width_cells": "5", "height_cells": "5"})
        initial_wire = pristine.save_native_encounter_bytes()
        from arena_persistence import _NATIVE_SESSION_SCHEMA
        initial_envelope = json.loads(initial_wire)
        self.assertEqual(initial_envelope["schema"], _NATIVE_SESSION_SCHEMA)
        self.assertIn("native_state_zlib_base64", initial_envelope)
        initial_restore = GeneratedArenaSession()
        initial_restore.load_encounter_bytes(initial_wire)
        self.assertEqual(initial_restore.active_candidate.encounter.id,
                         pristine.active_candidate.encounter.id)
        legacy_v10 = GeneratedArenaSession()
        with self.assertRaisesRegex(ArenaBrowserRequestError,
                                    "unsupported legacy Arena save schema"):
            legacy_v10.load_encounter_bytes(
                (ROOT / "tests/fixtures/arena/legacy-per-scale-010-v10.uarena").read_bytes())

        spectator = GeneratedArenaSession(root_seed_factory=lambda: 29)
        spectator.generate({"starting_experience": "10000", "width_cells": "5",
            "height_cells": "5", "equipment_mode": "equipped",
            "encounter_mode": "arena_vs_arena",
            "strategy_a": "attack_only", "strategy_b": "defense_only"})
        spectator.advance_one_second()
        spectator_wire = spectator.save_native_encounter_bytes()
        spectator_restore = GeneratedArenaSession()
        spectator_restore.load_encounter_bytes(spectator_wire)
        self.assertEqual(spectator_restore._encounter_mode, "arena_vs_arena")
        self.assertEqual(spectator_restore._arena_strategies,
                         ["attack_only", "defense_only"])

        bad_handler = object.__new__(make_handler(replacement))
        bad_handler.path = "/api/generated/load"
        bad_handler.server = type("FakeServer", (), {"server_port": 8000})()
        bad_handler.wfile = io.BytesIO()
        bad_handler.rfile = io.BytesIO(b"not a save")
        bad_handler.headers = {"Content-Length": "10",
                               "Content-Type": "application/octet-stream"}
        rejected = {}
        bad_handler._send = lambda status, body, content_type="application/json; charset=utf-8", extra_headers=None: rejected.update(
            status=status, body=body)
        candidate_before_bad_load = replacement.active_candidate
        bad_handler.do_POST()
        self.assertEqual(rejected["status"], 409)
        self.assertIs(replacement.active_candidate, candidate_before_bad_load)

    def test_generated_page_is_marked_and_not_reused_from_browser_cache(self):
        handler_type = make_handler(self.session)
        handler = object.__new__(handler_type)
        handler.path = "/"
        handler.server = type("FakeServer", (), {"server_port": 8000})()
        handler.wfile = io.BytesIO()
        response_headers = {}
        handler.send_response = lambda status: response_headers.update(status=status)
        handler.send_header = lambda name, value: response_headers.update({name.lower(): value})
        handler.end_headers = lambda: None
        handler.do_GET()
        self.assertEqual(response_headers["cache-control"], "no-store")
        self.assertEqual(response_headers["x-arena-ui-generation"], "011")
        page = handler.wfile.getvalue().decode("utf-8")
        self.assertIn('<meta name="arena-ui-generation" content="011">', page)

    def test_trace_off_is_quiet_and_diagnostic_route_is_unavailable(self):
        import io
        stream = io.StringIO()
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107,
                                             trace_stream=stream)
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("const traceEnabled=false", page)
        self.assertEqual(self.request("/api/generated/trace", {
            "seq": 1, "event": "advance_clicked"})[0], 404)
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        self.assertEqual(stream.getvalue(), "")

    def test_trace_events_and_native_advance_report_authoritative_transitions(self):
        from concurrent.futures import ThreadPoolExecutor

        stream = self.enable_trace()
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn('<meta name="arena-ui-generation" content="011">', page)
        self.assertIn("Close any open dialog to return to the map.", page)
        self.assertIn("const traceEnabled=true", page)
        # This source-level contract verifies that shipped handlers correlate a
        # fire-and-forget client event with the destination/advance request.
        self.assertIn("traceUI('canvas_hex_selected',cell)", page)
        self.assertIn("traceUI('canvas_click_received')", page)
        self.assertIn("traceUI('destination_request_queued'", page)
        self.assertIn("traceUI('destination_request_accepted',cell)", page)
        self.assertIn("traceUI('page_script_ready')", page)
        self.assertIn("traceUI('page_script_error')", page)
        self.assertNotIn("$('renameEntity').onclick", page)
        self.assertNotIn("$('pickup').onclick", page)
        self.assertIn("Close any open dialog to return to the map.", page)
        self.assertIn("req('/api/generated/destination'", page)
        self.assertIn("traceUI('advance_clicked')", page)
        self.assertIn("req('/api/generated/advance',{seconds:1},sequence)", page)
        self.assertIn("/api/generated/rename-entity", page)
        self.assertIn("const sequence=traceUI('rename_entity_clicked')", page)
        self.assertIn("const editor=document.createElement('div')", page)
        self.assertIn("input.value=e.designation_state==='unnamed'?'':e.name", page)
        self.assertNotIn("innerHTML", page)
        self.assertIn("Already at that hex center", page)

        trace_empty = self.session.public_view()
        self.request("/api/generated/trace", {"seq": 1, "event": "generate_clicked"})
        self.request("/api/generated/trace", {
            "seq": 2, "event": "rate_selected", "rate": "walk"})
        self.request("/api/generated/trace", {
            "seq": 3, "event": "facing_policy_selected", "facing_policy": "turn"})
        self.assertEqual(self.session.public_view(), trace_empty)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"},
            headers={"X-Arena-Client-Seq": "4"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        hidden = candidate.participants[1].native.being
        player.set_hit_points(100)
        start = player.get_position()
        rng_state = self.session._rng_cursor.state
        self.assertNotIn(hidden.id, json.dumps(generated))
        self.assertNotIn("client_seq", json.dumps(generated))
        self.assertNotIn("source_record", json.dumps(generated))

        # Clicking the occupied center is a real accepted no-op, not an active
        # plan; the browser now says so and keeps Advance disabled.
        current_cell = generated["player"]["cell"]
        self.request("/api/generated/trace", {
            "seq": 5, "event": "canvas_hex_selected", **current_cell})
        status, no_op = self.request("/api/generated/destination", {
            **current_cell, "rate": "walk", "facing_policy": "turn"},
            headers={"X-Arena-Client-Seq": "5"})
        self.assertEqual(status, 200)
        self.assertEqual(no_op["movement_outcome"], "already_at_destination")
        self.assertFalse(no_op["advance_available"])
        self.request("/api/generated/trace", {"seq": 6, "event": "advance_clicked"})
        status, refused = self.request("/api/generated/advance", {"seconds": 1},
                                       headers={"X-Arena-Client-Seq": "6"})
        self.assertEqual(status, 409)
        self.assertEqual(candidate.encounter.time, 0)

        for payload in (
            {"column": 99, "row": 0, "rate": "walk", "facing_policy": "turn"},
            {"column": "1", "row": 0, "rate": "walk", "facing_policy": "turn"},
        ):
            status, _ = self.request("/api/generated/destination", payload)
            self.assertEqual(status, 409)
        self.assertEqual(candidate.encounter.time, 0)
        self.assertIsNone(self.session.public_view()["movement_plan"])
        self.assertEqual(self.session._rng_cursor.state, rng_state)

        # Concurrent repeated clicks serialize under the session lock. Each
        # accepted destination is a plan replacement, not an interval commit.
        current = current_cell
        alternatives = [(column, row) for column in range(5) for row in range(5)
                        if (column, row) != (current["column"], current["row"])][:8]
        with ThreadPoolExecutor(max_workers=8) as workers:
            results = list(workers.map(lambda cell: self.request(
                "/api/generated/destination", {"column": cell[0], "row": cell[1],
                 "rate": "walk", "facing_policy": "turn"}), alternatives))
        self.assertTrue(all(status == 200 for status, _ in results))
        self.assertEqual(candidate.encounter.time, 0)
        plan = self.session.public_view()["movement_plan"]
        self.assertIsNotNone(plan)
        destination_cell = plan["destination_cell"]
        target = candidate.arena_map.layout.center_position(
            HexAddress(destination_cell["column"], destination_cell["row"]), z=start.z)

        # Injected native failure must log a rollback and leave time/position,
        # plan, ChoiceBook, and RNG untouched.
        from unittest.mock import patch
        before_view = self.session.public_view()
        before_choices = dict(candidate.encounter._choice_book._choices)
        self.request("/api/generated/trace", {"seq": 15, "event": "advance_clicked"})
        with patch.object(candidate.encounter, "step", side_effect=RuntimeError("injected step fault")):
            status, _ = self.request("/api/generated/advance", {"seconds": 1},
                                     headers={"X-Arena-Client-Seq": "15"})
        self.assertEqual(status, 409)
        self.assertEqual(candidate.encounter.time, 0)
        self.assertEqual(player.get_position(), start)
        self.assertEqual(self.session.public_view(), before_view)
        self.assertEqual(candidate.encounter._choice_book._choices, before_choices)
        self.assertEqual(self.session._rng_cursor.state, rng_state)

        self.request("/api/generated/trace", {"seq": 16, "event": "advance_clicked"})
        status, moving = self.request("/api/generated/advance", {"seconds": 1},
                                      headers={"X-Arena-Client-Seq": "16"})
        self.assertEqual(status, 200)
        self.assertEqual(moving["time_seconds"], 1)
        self.assertNotEqual(player.get_position(), start)
        self.assertNotIn(hidden.id, json.dumps(moving))
        while self.session.public_view()["movement_plan"] is not None:
            status, view = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200)
            self.assertNotIn(hidden.id, json.dumps(view))
        self.assertEqual(player.get_position(), target)
        self.assertIn("event=canvas_hex_selected", stream.getvalue())
        self.assertIn("event=rate_selected rate=walk", stream.getvalue())
        self.assertIn("action=generate status=accepted http=200 xp=0 map=5x5", stream.getvalue())
        self.assertIn("plan=already_at_destination", stream.getvalue())
        self.assertIn("movement=no_plan", stream.getvalue())
        self.assertIn("status=rolled_back", stream.getvalue())
        self.assertIn("reason=RuntimeError", stream.getvalue())
        self.assertIn("action=advance status=accepted http=200", stream.getvalue())
        self.assertIn("movement=arrival", stream.getvalue())
        self.assertEqual(self.session._rng_cursor.state, rng_state)
        for forbidden in (hidden.id, hidden.name, "source_record", "root_seed"):
            self.assertNotIn(forbidden, stream.getvalue())

    def test_map_click_trace_is_fixed_schema_and_contains_no_entity_identity(self):
        stream = self.enable_trace()
        self.assertIn('<meta name="arena-ui-generation" content="011">',
                      self.request("/")[1])
        events = [
            {"event": "page_script_ready"},
            {"event": "canvas_click_received"},
            {"event": "canvas_modal_blocked"},
            {"event": "canvas_entity_marker_hit", "entity_category": "object"},
            {"event": "canvas_marker_missed"},
            {"event": "canvas_hex_selected", "column": 3, "row": 2},
            {"event": "melee_strike_clicked"},
            {"event": "destination_request_queued", "column": 3, "row": 2,
             "rate": "walk", "facing_policy": "turn"},
            {"event": "destination_request_accepted", "column": 3, "row": 2},
            {"event": "page_script_error"},
        ]
        for sequence, details in enumerate(events, start=1):
            self.assertEqual(self.request("/api/generated/trace", {
                "seq": sequence, **details})[0], 200)
        self.assertEqual(self.request("/api/generated/trace", {
            "seq": len(events) + 1, "event": "canvas_entity_marker_hit",
            "entity_category": "object", "handle": "private-handle"})[0], 409)
        output = stream.getvalue()
        for event in ("page_script_ready", "canvas_click_received", "canvas_modal_blocked",
                      "canvas_entity_marker_hit entity_category=object", "canvas_marker_missed",
                      "melee_strike_clicked",
                      "canvas_hex_selected cell=(3,2)",
                      "destination_request_queued cell=(3,2) rate=walk policy=turn",
                      "destination_request_accepted cell=(3,2)", "page_script_error"):
            self.assertIn(event, output)
        self.assertNotIn("private-handle", output)

    def test_shipped_option_handlers_replace_active_plan_and_serialize_advance(self):
        _, page = self.request("/")
        self.assertIn("function serializeMutation(operation)", page)
        self.assertIn("function optionChanged(event,detail)", page)
        self.assertIn("updatePlanFromSelection(sequence,rate,policy)", page)
        self.assertIn("server accepted ${plan.rate}/${plan.facing_policy}", page)
        self.assertIn("selected ${selectedRate}/${selectedPolicy}", page)
        self.assertIn("Movement plan accepted: ${state.movement_plan.rate}/${state.movement_plan.facing_policy}", page)
        self.assertIn("serializeMutation(async()=>{", page)
        self.assertIn("req('/api/generated/destination'", page)
        self.assertIn("serializeMutation(async()=>{if(planUpdateFailure)", page)
        self.assertIn("req('/api/generated/advance',{seconds:1},sequence)", page)

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_actual_shipped_javascript_handlers_order_sprint_update_before_immediate_advance(self):
        stream = self.enable_trace()
        loadout_profile = json.loads((ROOT / "tests/fixtures/arena/test_ground_loadout_profile.json").read_text())
        # This JS handler exercise needs one reachable ground weapon pickup.
        # Multiple ground weapons create legitimate uncertain route cells
        # unrelated to the handler's option-change ordering.
        loadout_profile["categories"]["weapon"]["count"] = 2
        loadout_profile["categories"]["shield"]["count"] = 1
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 1,
            trace_ui=True, trace_stream=stream, ground_loadout_profile=loadout_profile)
        _, page = self.request("/")
        self.assertNotIn('id="characterPanel"', page)
        self.assertIn('id="entityDialog"', page)
        self.assertNotIn('id="characterButton"', page)
        self.assertIn('function openCharacterPopup(trigger)', page)
        state = self.session.generate({
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "opponent_strategy": "none"})
        player = self.session.active_candidate.participants[0].native.being
        player.current.body_parts["right hand"] = None
        state = self.session.public_view()
        object_views = [row for row in state["entities"]
                        if row["category"] == "object" and row["present_state"] == "ground"
                        and row.get("icon_family") == "weapon"]
        selected = None
        route_refusals = []
        for candidate_object in object_views:
            candidate_target = HexAddress(candidate_object["cell"]["column"],
                                          candidate_object["cell"]["row"])
            try:
                self.session.choose_destination({"column": candidate_target.column,
                    "row": candidate_target.row, "rate": "sprint", "facing_policy": "turn"})
                for _ in range(100):
                    if self.session.public_view()["movement_plan"] is None:
                        break
                    self.session.advance_one_second()
            except ArenaBrowserRequestError as exc:
                route_refusals.append(str(exc))
                continue
            if self.session.public_view()["movement_plan"] is None:
                selected = candidate_object, candidate_target
                break
        self.assertIsNotNone(selected, route_refusals)
        object_view, _native_target = selected
        browser_object = next(row for row in state["entities"]
            if row["handle"] == object_view["handle"])
        renamed_name = f"Renamed {object_view['type']}"
        target = HexAddress(browser_object["cell"]["column"], browser_object["cell"]["row"])
        self.session.rename_entity({"handle": object_view["handle"], "name": renamed_name})
        self.assertIsNone(self.session.public_view()["movement_plan"])
        self.session.inspect_entity({"handle": object_view["handle"]})
        self.session.choose_pickup({"handle": object_view["handle"]})
        self.session.advance_one_second()
        picked_up_view = self.session.public_view()
        self.assertEqual(picked_up_view["character"]["inventory"]["items"][0]["name"],
                         renamed_name)

        with tempfile.TemporaryDirectory(prefix="arena-browser-js-") as temp:
            page_path = Path(temp) / "page.html"
            state_path = Path(temp) / "initial-state.json"
            cell_path = Path(temp) / "target-cell.json"
            picked_up_path = Path(temp) / "picked-up-view.json"
            refusal_path = Path(temp) / "movement-refusal.json"
            page_path.write_text(page, encoding="utf-8")
            state_path.write_text(json.dumps(state), encoding="utf-8")
            cell_path.write_text(json.dumps(browser_object["cell"]),
                                 encoding="utf-8")
            picked_up_path.write_text(json.dumps(picked_up_view), encoding="utf-8")
            refusal_path.write_text(json.dumps({"error": "Your Being is at 0 HP or below and cannot take voluntary movement under the adopted rules. No Encounter time or position changed; your destination plan remains selected.",
                "movement_refusal": {"category": "actor_unable_to_move", "message": "Your Being is at 0 HP or below and cannot take voluntary movement under the adopted rules. No Encounter time or position changed; your destination plan remains selected."}}), encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            harness = ROOT / "tests" / "arena_browser_js_harness.swift"
            run = subprocess.run(
                [shutil.which("swift"), "-module-cache-path", str(module_cache), str(harness),
                 str(page_path), str(state_path), str(cell_path), str(picked_up_path),
                 str(refusal_path)],
                check=False, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        movement_requests = [call for call in result["calls"]
                             if call["path"] in ("/api/generated/destination", "/api/generated/advance")]
        self.assertEqual([call["path"] for call in movement_requests], [
            "/api/generated/advance",
            "/api/generated/destination", "/api/generated/destination",
            "/api/generated/destination", "/api/generated/advance",
            "/api/generated/advance",
            "/api/generated/advance", "/api/generated/advance",
            "/api/generated/destination",
            "/api/generated/destination", "/api/generated/destination",
            "/api/generated/destination",
            "/api/generated/advance", "/api/generated/destination",
            "/api/generated/advance"])
        destination_requests = [call for call in movement_requests
                                if call["path"] == "/api/generated/destination"]
        self.assertEqual([call["body"]["rate"] for call in destination_requests],
                         ["sprint", "walk", "sprint", "walk", "walk", "walk", "sprint", "sprint"])
        self.assertIn(object_view["type"], result["entityDetails"])
        self.assertIn("Pick up", result["pickupStatus"])
        self.assertIn("/api/generated/inspect", [call["path"] for call in result["calls"]])
        programs = [call["body"]["components"][0] for call in result["calls"]
                    if call["path"] == "/api/generated/action-program"]
        self.assertIn("run", [component["kind"] for component in programs])
        self.assertIn("pickup", [component["kind"] for component in programs])
        draw_calls = [component for component in programs
                      if component["kind"] == "ready-weapon"]
        self.assertEqual(len(draw_calls), 1)
        self.assertEqual(draw_calls[0]["hand"], "right hand")
        self.assertNotIn("native_id", json.dumps(draw_calls[0]))
        self.assertIn("/api/generated/rename-entity", [call["path"] for call in result["calls"]])
        rename_call = next(call for call in result["calls"]
            if call["path"] == "/api/generated/rename-entity"
            and call["body"].get("handle") == object_view["handle"])
        self.assertEqual(rename_call["body"]["name"], renamed_name)
        self.assertNotIn("native_id", json.dumps(rename_call["body"]))
        self.assertEqual(result["finalEntity"]["name"], renamed_name)
        self.assertEqual(result["finalEntity"]["present_state"], "carried")
        self.assertIn(renamed_name, result["entityDetails"])
        self.assertIn("carried", result["entityDetails"])
        self.assertIn("readied in left hand", " ".join(result["characterInventory"]))
        self.assertEqual(result["refusalCategory"], "actor_unable_to_move")
        self.assertIn("cannot take voluntary movement", result["error"])
        inventory_output = " ".join(result["characterInventory"])
        self.assertIn(renamed_name, inventory_output)
        self.assertIn("readied in left hand", inventory_output)
        character_text = json.dumps(result["characterSummary"])
        for label in ("Fitness", "Current total native XP", "Hit points", "Earned practice XP",
                      "Position and movement", "Age:", "Class XP"):
            self.assertIn(label, character_text)
        self.assertIn("Represented carried weight", character_text)
        self.assertEqual([call["body"]["facing_policy"] for call in destination_requests],
                         ["turn", "turn", "turn", "turn", "maintain", "turn", "turn", "turn"])
        for call in destination_requests[:-1]:
            self.assertEqual(call["body"]["column"], target.column)
            self.assertEqual(call["body"]["row"], target.row)
        self.assertGreater(int(movement_requests[4]["headers"]["X-Arena-Client-Seq"]),
                           int(destination_requests[2]["headers"]["X-Arena-Client-Seq"]))
        self.assertLess(result["calls"].index(destination_requests[2]),
                        result["calls"].index(movement_requests[4]))
        self.assertEqual(result["plan"]["rate"], "sprint")
        self.assertIn("server accepted sprint/turn", result["status"])
        self.assertEqual(result["time"], 1)
        self.assertEqual(result["freshMovement"]["time"], 1)
        self.assertIsNone(result["freshMovement"]["playerAction"])
        self.assertNotEqual(result["freshMovement"]["position"], result["freshMovement"]["start"])
        self.assertEqual(result["freshMovement"]["runCount"],
                         result["freshMovement"]["runCountBefore"])
        trace_events = [call["body"]["event"] for call in result["calls"]
                        if call["path"] == "/api/generated/trace"]
        for event in ("page_script_ready", "canvas_click_received", "canvas_player_marker_hit",
                      "canvas_entity_marker_hit", "destination_request_queued",
                      "destination_request_accepted"):
            self.assertIn(event, trace_events)
        self.assertIn("cannot take voluntary movement", result["error"])
        self.assertTrue(any(label.lower().strip().startswith("shield · ground")
                            for label in result["entityLabels"]), result["entityLabels"])
        self.assertFalse(any("shield · shield" in label.lower()
                             for label in result["entityLabels"]))

    def test_destination_then_sprint_updates_accepted_plan_before_native_step(self):
        stream = self.enable_trace()
        self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, hidden = candidate.participants
        being = player.native.being
        being.set_hit_points(100)
        self.assertTrue(encounter.initiated)
        initial_activation = encounter.arena_activation
        self.assertEqual(initial_activation.activation_kind, "generated_session_state")
        start = being.get_position()
        layout = candidate.arena_map.layout
        from movement_intent import _movement_hexes
        origin = layout.cell_at_position(start)
        occupied = {layout.cell_at_position(part.native.being.get_position())
                    for part in candidate.participants if part.native.being.id != being.id}
        occupied.update(layout.cell_at_position(row.position)
                        for row in candidate.ground_objects)
        valid_destinations = []
        for cell in layout.addresses():
            destination = layout.center_position(cell, z=start.z)
            try:
                route = _movement_hexes(start, destination, layout) - {origin}
            except Exception:
                continue
            if not route.intersection(occupied):
                valid_destinations.append(cell)
        address = max(valid_destinations,
            key=lambda cell: math.dist(start.as_tuple(),
                layout.center_position(cell, z=start.z).as_tuple()))
        before_history = dict(candidate.universe.event_history)
        before_choices = dict(encounter._choice_book._choices)
        before_awareness = (encounter.aware_beings(being.id),
                            encounter.aware_beings(hidden.native.being.id))
        before_rng = self.session._rng_cursor.state

        self.request("/api/generated/trace", {"seq": 1, "event": "canvas_hex_selected",
                     "column": address.column, "row": address.row})
        status, walk = self.request("/api/generated/destination", {
            "column": address.column, "row": address.row,
            "rate": "walk", "facing_policy": "turn"},
            headers={"X-Arena-Client-Seq": "1"})
        self.assertEqual(status, 200)
        self.assertEqual(walk["movement_plan"]["rate"], "walk")
        self.request("/api/generated/trace", {"seq": 2, "event": "rate_selected", "rate": "sprint"})
        status, sprint = self.request("/api/generated/destination", {
            **walk["movement_plan"]["destination_cell"],
            "rate": "sprint", "facing_policy": "turn"},
            headers={"X-Arena-Client-Seq": "2"})
        self.assertEqual(status, 200)
        self.assertEqual(sprint["movement_plan"]["rate"], "sprint")
        self.assertEqual(sprint["movement_plan"]["destination_cell"],
                         {"column": address.column, "row": address.row})
        self.assertEqual(sprint["time_seconds"], 0)
        self.assertEqual(being.get_position(), start)
        self.assertEqual(candidate.universe.event_history, before_history)
        self.assertEqual(encounter._choice_book._choices, before_choices)
        self.assertEqual(before_awareness, (encounter.aware_beings(being.id),
                                           encounter.aware_beings(hidden.native.being.id)))
        self.assertEqual(self.session._rng_cursor.state, before_rng)
        self.assertNotIn(hidden.native.being.id, json.dumps(sprint))

        self.request("/api/generated/trace", {"seq": 3, "event": "advance_clicked"})
        status, advanced = self.request("/api/generated/advance", {"seconds": 1},
                                        headers={"X-Arena-Client-Seq": "3"})
        self.assertEqual(status, 200)
        self.assertEqual(advanced["time_seconds"], 1)
        self.assertGreater(math.dist(start.as_tuple(), being.get_position().as_tuple()), 0.9144)
        self.assertIn("event=rate_selected rate=sprint", stream.getvalue())
        self.assertIn("client_seq=2 action=destination status=accepted http=200", stream.getvalue())
        self.assertIn("rate=sprint policy=turn plan=accepted", stream.getvalue())
        self.assertIn("status=committed time=0->1", stream.getvalue())
        self.assertIn("rate=sprint,policy=turn", stream.getvalue())
        self.assertNotIn(hidden.native.being.id, stream.getvalue())
        self.assertNotIn("seed=", stream.getvalue())

    def test_geometryless_rock_intermediate_passage_is_lawful_and_persistent(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 1,
            ground_item_descriptions=[
                {"source_item_id": "path-test-rock", "category": "object",
                 "native_type_key": "Rock", "quantity": 1,
                 "ordinary": True, "magical": False, "mechanics": None,
                 "origin": "movement-test.v1"},
                {"source_item_id": "path-test-shield", "category": "shield",
                 "native_type_key": "Small shield", "quantity": 1,
                 "ordinary": True, "magical": False, "mechanics": None,
                 "origin": "movement-test.v1"},
                {"source_item_id": "path-test-dagger", "category": "weapon",
                 "native_type_key": "Dagger", "quantity": 1,
                 "ordinary": True, "magical": False, "mechanics": None,
                 "origin": "movement-test.v1"}])
        state = self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        self.assertNotEqual(candidate.arena_map.layout.cell_at_position(player.get_position()),
                            HexAddress(0, 0))
        before = (player.get_position(), candidate.encounter.time)
        destination = HexAddress(4, 2)
        from movement_intent import _movement_hexes
        route = _movement_hexes(player.get_position(),
            candidate.arena_map.layout.center_position(destination,
                z=player.get_position().z), candidate.arena_map.layout)
        origin_cell = candidate.arena_map.layout.cell_at_position(player.get_position())
        intermediate = next(cell for cell in route
                            if cell not in (origin_cell, destination))
        object_rows = [candidate.universe.get_object_by_id(row.native_object_id)
                       for row in candidate.ground_objects]
        self.assertEqual({row.native_type_key for row in candidate.ground_objects},
                         {"Rock", "Small shield", "Dagger"})
        for obj in object_rows:
            obj.set_position(candidate.arena_map.layout.center_position(
                intermediate, z=player.get_position().z))
            self.assertIsNone(obj.geometry)
        self.assertIn(intermediate, route)
        plan = self.session.choose_destination({"column": destination.column,
            "row": destination.row, "rate": "sprint", "facing_policy": "turn"})
        self.assertIsNotNone(plan["movement_plan"])
        saved = self.session.save_encounter_bytes()
        state = self.session.advance_one_second()
        self.assertEqual(state["time_seconds"], before[1] + 1)
        self.assertNotEqual(player.get_position(), before[0])
        restored = GeneratedArenaSession(root_seed_factory=lambda: 18)
        restored.load_encounter_bytes(saved)
        resumed = restored.advance_one_second()
        self.assertEqual(resumed["time_seconds"], state["time_seconds"])
        self.assertEqual(restored.active_candidate.participants[0].native.being.get_position(),
                         player.get_position())
        self.assertEqual(restored._rng_cursor.state, self.session._rng_cursor.state)
        self.assertTrue(all(obj.parent_container_id is None for obj in object_rows))

    def test_geometryless_dagger_reference_cell_does_not_block_intermediate_passage(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 1,
            ground_item_descriptions=[{"source_item_id": "path-test-dagger",
                "category": "weapon", "native_type_key": "Dagger", "quantity": 1,
                "ordinary": True, "magical": False, "mechanics": None,
                "origin": "movement-test.v1"}])
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        placement = next(row for row in candidate.ground_objects
                         if row.native_type_key == "Dagger")
        origin = player.get_position()
        destination = HexAddress(4, 2)
        from movement_intent import _movement_hexes
        route = _movement_hexes(origin,
            candidate.arena_map.layout.center_position(destination, z=origin.z),
            candidate.arena_map.layout)
        origin_cell = candidate.arena_map.layout.cell_at_position(origin)
        intermediate = next(cell for cell in route
                            if cell not in (origin_cell, destination))
        # The randomized item placement is not guaranteed to intersect this
        # test's route. Author its reference cell on the lawful intermediate
        # route to test only the adopted geometryless-Object passability rule.
        obj = candidate.universe.get_object_by_id(placement.native_object_id)
        obj.set_position(candidate.arena_map.layout.center_position(
            intermediate, z=origin.z))
        self.assertIn(intermediate, route)
        self.session.choose_destination({"column": destination.column,
            "row": destination.row, "rate": "sprint", "facing_policy": "turn"})
        state = self.session.advance_one_second()
        self.assertEqual(state["time_seconds"], 1)
        self.assertNotEqual(player.get_position(), origin)
        obj = candidate.universe.get_object_by_id(placement.native_object_id)
        self.assertIsNone(obj.parent_container_id)

    def test_sprint_before_destination_and_rapid_policy_rate_edits_use_latest_plan(self):
        stream = self.enable_trace()
        self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        being = candidate.participants[0].native.being
        being.set_hit_points(100)
        start = being.get_position()
        layout = candidate.arena_map.layout
        address = max(
            (HexAddress(column, row)
             for column in range(candidate.arena_map.width_cells)
             for row in range(candidate.arena_map.height_cells)),
            key=lambda cell: math.dist(start.as_tuple(), layout.center_position(cell, z=start.z).as_tuple()))
        self.request("/api/generated/trace", {"seq": 1, "event": "rate_selected", "rate": "sprint"})
        self.request("/api/generated/trace", {"seq": 2, "event": "facing_policy_selected",
                     "facing_policy": "turn"})
        status, selected = self.request("/api/generated/destination", {
            "column": address.column, "row": address.row,
            "rate": "sprint", "facing_policy": "turn"},
            headers={"X-Arena-Client-Seq": "3"})
        self.assertEqual(status, 200)
        self.assertEqual(selected["movement_plan"]["rate"], "sprint")

        # Serialized selector edits followed immediately by Advance represent
        # the browser queue's required causal order.
        self.request("/api/generated/trace", {"seq": 4, "event": "facing_policy_selected",
                     "facing_policy": "maintain"})
        status, maintained = self.request("/api/generated/destination", {
            **selected["movement_plan"]["destination_cell"],
            "rate": "sprint", "facing_policy": "maintain"},
            headers={"X-Arena-Client-Seq": "4"})
        self.assertEqual(status, 200)
        self.assertEqual(maintained["movement_plan"]["facing_policy"], "maintain")
        self.request("/api/generated/trace", {"seq": 5, "event": "rate_selected", "rate": "jog"})
        status, jog = self.request("/api/generated/destination", {
            **maintained["movement_plan"]["destination_cell"],
            "rate": "jog", "facing_policy": "maintain"},
            headers={"X-Arena-Client-Seq": "5"})
        self.assertEqual(status, 200)
        self.assertEqual(jog["movement_plan"]["rate"], "jog")
        self.request("/api/generated/trace", {"seq": 6, "event": "rate_selected", "rate": "sprint"})
        status, sprint = self.request("/api/generated/destination", {
            **jog["movement_plan"]["destination_cell"],
            "rate": "sprint", "facing_policy": "maintain"},
            headers={"X-Arena-Client-Seq": "6"})
        self.assertEqual(status, 200)
        self.assertEqual(sprint["movement_plan"]["rate"], "sprint")
        self.assertEqual(sprint["movement_plan"]["facing_policy"], "maintain")
        self.request("/api/generated/trace", {"seq": 7, "event": "advance_clicked"})
        status, advanced = self.request("/api/generated/advance", {"seconds": 1},
                                        headers={"X-Arena-Client-Seq": "7"})
        self.assertEqual(status, 200)
        self.assertEqual(advanced["time_seconds"], 1)
        self.assertIn("rate=sprint,policy=maintain", stream.getvalue())

    def test_invalid_rate_update_keeps_previous_server_plan(self):
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        start_cell = candidate.arena_map.layout.cell_at_position(
            candidate.participants[0].native.being.get_position())
        destination = next(HexAddress(column, row)
            for column in range(candidate.arena_map.width_cells)
            for row in range(candidate.arena_map.height_cells)
            if HexAddress(column, row) != start_cell)
        _, accepted = self.request("/api/generated/destination", {
            "column": destination.column, "row": destination.row,
            "rate": "walk", "facing_policy": "turn"})
        before = self.session.public_view()
        status, _ = self.request("/api/generated/destination", {
            "column": destination.column, "row": destination.row,
            "rate": "sprint-invalid", "facing_policy": "maintain"})
        self.assertEqual(status, 409)
        after = self.session.public_view()
        self.assertEqual(after, before)
        self.assertEqual(after["movement_plan"]["rate"], accepted["movement_plan"]["rate"])
        self.assertEqual(after["movement_plan"]["facing_policy"],
                         accepted["movement_plan"]["facing_policy"])

    def test_trace_schema_rejects_arbitrary_fields_and_client_sequence_is_bounded(self):
        stream = self.enable_trace()
        before = self.session.public_view()
        for payload in (
            {"seq": 1, "event": "rate_selected", "rate": "walk", "name": "private"},
            {"seq": 2**40, "event": "advance_clicked"},
            {"seq": 2, "event": "rate_selected", "rate": "private-value"},
        ):
            status, _ = self.request("/api/generated/trace", payload)
            self.assertEqual(status, 409)
        self.assertEqual(self.session.public_view(), before)
        self.assertEqual(stream.getvalue(), "")

    def test_trace_diagnostic_route_refuses_nonlocal_origin(self):
        stream = self.enable_trace()
        status, _ = self.request("/api/generated/trace", {
            "seq": 1, "event": "advance_clicked"},
            headers={"Origin": "https://example.invalid"})
        self.assertEqual(status, 404)
        self.assertEqual(stream.getvalue(), "")

    def test_client_trace_has_a_per_second_rate_limit(self):
        import io
        from arena_ui_trace import ArenaUITerminalTrace
        now = [0.0]
        trace = ArenaUITerminalTrace(True, stream=io.StringIO(), clock=lambda: now[0])
        for seq in range(1, 31):
            trace.client_event({"seq": seq, "event": "advance_clicked"})
        with self.assertRaisesRegex(ValueError, "rate limit"):
            trace.client_event({"seq": 31, "event": "advance_clicked"})
        now[0] = 1.0
        self.assertEqual(trace.client_event({"seq": 32, "event": "advance_clicked"}),
                         {"accepted": True})

    def test_character_sheet_trace_event_contains_no_private_details(self):
        stream = self.enable_trace()
        status, result = self.request("/api/generated/trace", {
            "seq": 1, "event": "character_sheet_opened"})
        self.assertEqual(status, 200)
        self.assertEqual(result, {"accepted": True})
        self.assertIn("event=character_sheet_opened", stream.getvalue())
        self.assertNotIn("name", stream.getvalue())

    def test_generate_returns_only_player_allowlist_and_rename_preserves_native_identity(self):
        status, state = self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        self.assertEqual(status, 200)
        self.assertEqual(state["state"], "active")
        self.assertEqual(state["time_seconds"], 0)
        self.assertEqual(state["map"]["width_cells"], 5)
        self.assertEqual(state["map"]["height_cells"], 5)
        self.assertEqual(state["map"]["orientation"], "flat_top_odd_column_north_offset")
        self.assertEqual(state["map"]["cell_size_meters"], 0.9144)
        self.assertEqual(state["map"]["column_row_ranges"], None)
        self.assertEqual(state["map"]["world_premise"], {
            "terrain": "Plains", "route": "Road", "terrain_multiplier": 1.0,
            "hampered_multiplier": 1.0, "unobstructed": True,
            "collision_adjudicated": False})
        self.assertTrue(state["movement_available"])
        self.assertFalse(state["spot_available"])
        candidate = self.session.active_candidate
        self.assertEqual(candidate.encounter.time, 0)
        self.assertEqual(len(candidate.participants), 2)
        self.assertNotEqual(candidate.participants[0].native.being.id,
                            candidate.participants[1].native.being.id)
        player_participant, other_participant = candidate.participants
        self.assertEqual(state["player"]["hex_facing"], player_participant.native.being.hex_facing)
        self.assertEqual(state["player"]["posture"], "standing")
        self.assertEqual(state["player"]["posture_source"],
                         "arena.initial-posture.v1/scenario")
        self.assertEqual(player_participant.native.being.posture, "standing")
        self.assertEqual(other_participant.native.being.posture, "standing")
        self.assertTrue(0 <= state["player"]["hex_facing"] < 12)
        self.assertEqual(state["player"]["cell"], {
            "column": player_participant.placement.column,
            "row": player_participant.placement.row})
        self.assertEqual(state["player"]["position_meters"], {
            "x": player_participant.native.being.get_position().x,
            "y": player_participant.native.being.get_position().y,
            "z": player_participant.native.being.get_position().z})
        self.assertEqual([p.native.being.get_experience() for p in candidate.participants], [0, 0])
        def exposed_keys(value):
            if isinstance(value, dict):
                for key, child in value.items():
                    yield str(key).casefold()
                    yield from exposed_keys(child)
            elif isinstance(value, (tuple, list)):
                for child in value:
                    yield from exposed_keys(child)
        encoded = json.dumps(state).lower()
        for forbidden in ("source_sha256", "source_record", "native_id", "awareness",
                          "target_id", "participants"):
            self.assertNotIn(forbidden, set(exposed_keys(state)))
        self.assertTrue(all(type(row.get("action_id")) is str
                            for row in state["action_catalog"]["entries"]))
        self.assertEqual(state["character"]["identity"]["class_levels"],
                         state["character"]["experience"]["class_allocation"])
        self.assertTrue(state["character"]["experience"]["class_allocation"])
        self.assertEqual(state["character"]["experience"]["total"], 0)
        self.assertNotIn(other_participant.native.being.id, encoded)
        self.assertEqual(len(state["entities"]), 1)
        self.assertEqual(state["entities"][0]["category"], "being")
        self.assertIn(state["entities"][0]["type"],
                      {"Human", "Elf", "Dwarf", "Orc", "Halfling", "Gnome", "Goblinoid", "Being"})
        # npcgen can produce duplicate names for the independently generated pair.
        # The Arena distinguishes the opponent in its player-facing projection only.
        self.assertEqual(state["entities"][0]["name"],
                         f"{other_participant.native.being.name} (Arena)")
        hidden_position = other_participant.native.being.get_position()
        self.assertEqual(state["entities"][0]["position_meters"], {
            "x": hidden_position.x, "y": hidden_position.y, "z": hidden_position.z})
        ledgers = [participant.native.being._arena_perception_ledger
                   for participant in candidate.participants]
        self.assertIsNot(ledgers[0], ledgers[1])
        self.assertIsNot(ledgers[0]._current, ledgers[1]._current)
        self.assertIsNot(ledgers[0].history[0], ledgers[1].history[0])
        self.assertEqual(candidate.encounter.time, 0)
        self.assertEqual(candidate.encounter._choice_book._choices, {})
        self.assertEqual(set(state["player"]),
                         {"handle", "name", "size_category", "hex_facing", "posture", "posture_source",
                          "cell", "position_meters"})
        hidden_position_payload = json.dumps({"x": hidden_position.x,
                                              "y": hidden_position.y,
                                              "z": hidden_position.z})
        self.assertIn(hidden_position_payload, encoded)
        _, generated_page = self.request("/")
        self.assertIn("movementStatus", generated_page)
        self.assertIn("s.player.hex_facing*Math.PI/6", generated_page)
        player = candidate.participants[0].native.being
        native_id, source_bytes = player.id, candidate.participants[0].native.source_record_bytes

        status, renamed = self.request("/api/generated/player-name", {"name": "Mira"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["player"]["name"], "Mira")
        self.assertEqual(player.id, native_id)
        self.assertNotEqual(player.name, "Mira")
        self.assertEqual(candidate.participants[0].native.source_record_bytes, source_bytes)
        status, named = self.request("/api/generated/encounter-name", {"name": "Trial"})
        self.assertEqual(status, 200)
        self.assertEqual(named["encounter_name"], "Trial")
        self.assertEqual(candidate.encounter.name, "Trial")

    def test_http_visible_object_selection_pickup_and_custody_use_native_action(self):
        trace_stream = io.StringIO()
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107,
            trace_ui=True, trace_stream=trace_stream,
            ground_item_descriptions=[{"source_item_id": "http-dagger", "category": "weapon",
                "native_type_key": "Dagger", "quantity": 1, "ordinary": True,
                "magical": False, "mechanics": None, "origin": "http-test.v1"}])
        status, state = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        catalog = state["action_catalog"]
        action_entries = {row["name"]: row for row in catalog["entries"]}
        with (ROOT / "src/config/actions.tsv").open(encoding="utf-8") as source:
            source_names = {line.split("\t", 1)[0].casefold()
                            for line in source.read().splitlines()[1:]}
        source_aliases = {"ready weapon": "draw",
            "shoot fixed location": "shoot at location",
            "shoot being": "shoot at object", "shoot object": "shoot at object",
            "touch being": "touch", "touch object": "touch"}
        retired_or_composite = {"multiple action", "undefended attack", "disengage",
            "dismount rider", "escape", "hold being", "hold object",
            "launch at being", "launch at object"}
        source_names = {source_aliases.get(name, name)
            for name in source_names
            if name not in retired_or_composite | {"parry (armed)", "parry (unarmed)",
                                                    "deflect (unarmed)"}}
        self.assertTrue(source_names.issubset({name.casefold() for name in action_entries}))
        self.assertEqual(action_entries["Deflect"]["status"], "unavailable")
        self.assertIn("Parry (armed)", action_entries)
        self.assertEqual(action_entries["Run"]["status"], "available")
        self.assertEqual(action_entries["Spot"]["status"], "unavailable")
        self.assertEqual(action_entries["Pick up"]["status"], "unavailable")
        self.assertIn("perceived ground Object", action_entries["Pick up"]["reason"])
        self.assertEqual(action_entries["Draw"]["status"], "unavailable")
        self.assertIn("carried Weapon", action_entries["Draw"]["reason"])
        self.assertEqual(action_entries["grab object"]["status"], "unavailable")
        self.assertIn("Select a currently perceived weapon held by an opposing Being",
                      action_entries["grab object"]["reason"])
        candidate = self.session.active_candidate
        placement = next(row for row in candidate.ground_objects if row.native_type_key == "Dagger")
        target = next(row for row in state["entities"]
                      if row["handle"] == self.session._view_handles[placement.native_object_id])
        native = candidate.universe.get_object_by_id(placement.native_object_id)
        player = candidate.participants[0].native.being
        # Explicit test-world native hand state; generated race templates do
        # not currently define hands and Arena initialization does not add them.
        player.current.body_parts["right hand"] = None
        character = state["character"]
        self.assertEqual(character["identity"]["display_name"], state["player"]["name"])
        self.assertEqual(character["identity"]["native_type"], player.current.obj_type)
        self.assertEqual(character["identity"]["race"], player.current.race)
        self.assertIsInstance(character["identity"]["age"], float)
        self.assertTrue(character["identity"]["class_levels"])
        self.assertEqual(character["identity"]["stature_inches"], player.current.length)
        self.assertEqual(character["identity"]["body_weight_pounds"], player.current.weight)
        self.assertEqual(character["experience"]["total"], player.get_experience())
        self.assertEqual(character["condition"]["hit_points_current"], player.get_hit_points())
        self.assertEqual(character["condition"]["hit_points_maximum"],
                         player.original.hit_points)
        self.assertEqual(character["movement"]["position_meters"], state["player"]["position_meters"])
        self.assertEqual(character["inventory"]["status"], "available")
        self.assertEqual(character["inventory"]["items"], [])
        self.assertEqual(character["inventory"]["carried_weight_pounds"], 0.0)
        ledgers = tuple(participant.native.being._arena_perception_ledger
                        for participant in candidate.participants)
        evidence_before = tuple((dict(ledger._current), tuple(ledger.history)) for ledger in ledgers)
        rng_before, time_before = self.session._rng_cursor.state, candidate.encounter.time
        before_choices = dict(candidate.encounter._choice_book._choices)
        native_name, native_id = native.name, native.id
        self.assertNotIn(native.id, json.dumps(state))
        self.assertEqual(json.loads(json.dumps(self.session.public_view())), state)
        self.assertEqual((candidate.encounter.time, self.session._rng_cursor.state),
                         (time_before, rng_before))
        self.assertEqual(candidate.encounter._choice_book._choices, before_choices)
        self.assertEqual(self.request("/api/generated/action", {"action": "ready weapon"})[0], 404)
        self.assertEqual(json.loads(json.dumps(self.session.public_view())), state)
        self.assertEqual(self.request("/api/generated/pickup", {"handle": target["handle"]})[0], 409)
        self.assertEqual(json.loads(json.dumps(self.session.public_view())), state)
        self.request("/api/generated/trace", {"seq": 1, "event": "entity_selected"})
        status, inspected = self.request("/api/generated/inspect", {"handle": target["handle"]},
                                         {"X-Arena-Client-Seq": "1"})
        self.assertEqual(status, 200)
        self.assertEqual(inspected["selected_entity"]["name"], "Hand Weapons weapon")
        self.assertEqual(next(row for row in inspected["action_catalog"]["entries"]
                              if row["name"] == "Pick up")["status"], "unavailable")
        self.request("/api/generated/trace", {"seq": 2, "event": "rename_entity_clicked"})
        status, renamed = self.request("/api/generated/rename-entity",
            {"handle": target["handle"], "name": "My Dagger"}, {"X-Arena-Client-Seq": "2"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["selected_entity"]["name"], "My Dagger")
        self.assertEqual(renamed["character"]["inventory"]["items"], [])
        self.assertEqual(native.id, native_id)
        self.assertEqual(native.name, native_name)
        self.assertEqual(candidate.encounter.time, time_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        for ledger, before in zip(ledgers, evidence_before):
            self.assertEqual(ledger._current, before[0])
            self.assertEqual(tuple(ledger.history), before[1])
        self.assertEqual(candidate.encounter._choice_book._choices, {})
        cell = target["cell"]
        if player.get_position() != self.session.active_candidate.arena_map.layout.center_position(
                HexAddress(cell["column"], cell["row"])):
            status, moving = self.request("/api/generated/destination", {
                **cell, "rate": "sprint", "facing_policy": "turn"})
            self.assertEqual(status, 200)
            for _ in range(100):
                if self.session.public_view()["movement_plan"] is None:
                    break
                status, moving = self.request("/api/generated/advance", {"seconds": 1})
                self.assertEqual(status, 200)
                self.assertEqual(moving["character"]["movement"]["position_meters"],
                                 moving["player"]["position_meters"])
        expected_destination = self.session.active_candidate.arena_map.layout.center_position(
            HexAddress(cell["column"], cell["row"]))
        self.assertEqual(player.get_position(), expected_destination)
        if not self.session.active_candidate.encounter.initiated:
            self.assertEqual(self.request("/api/generated/run", {})[0], 200)
            self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        available_pickup = self.session.public_view()["action_catalog"]["entries"]
        self.assertEqual(next(row for row in available_pickup if row["name"] == "Pick up")["status"],
                         "available")
        self.assertTrue(next(row for row in self.session.public_view()["entities"]
                             if row["handle"] == target["handle"])["pickup_available"])
        self.request("/api/generated/trace", {"seq": 3, "event": "pickup_clicked"})
        status, pickup = self.request("/api/generated/pickup", {"handle": target["handle"]},
                                      {"X-Arena-Client-Seq": "3"})
        self.assertEqual(status, 200)
        self.assertEqual(pickup["pickup_action"]["status"], "executing")
        pending_catalog = pickup["action_catalog"]["entries"]
        self.assertEqual(next(row for row in pending_catalog if row["name"] == "Pick up")["status"],
                         "unavailable")
        self.assertIn("already resolving", next(row for row in pending_catalog
                                                 if row["name"] == "Pick up")["reason"])
        status, settled = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(settled["pickup_action"]["outcome"], "success")
        self.assertEqual(native.parent_container_id, player.id)
        inventory = settled["character"]["inventory"]
        self.assertEqual(inventory["status"], "available")
        self.assertEqual(len(inventory["items"]), 1)
        self.assertEqual(inventory["items"][0]["name"], "My Dagger")
        self.assertEqual(inventory["items"][0]["status"], "readied in left hand")
        self.assertEqual(player.current.body_parts["left hand"], native.id)
        self.assertEqual(inventory["items"][0]["kind"], "weapon")
        self.assertEqual(inventory["items"][0]["weight_pounds"], native.current.weight)
        self.assertEqual(inventory["carried_weight_pounds"], native.current.weight)
        self.assertNotIn(native.id, json.dumps(inventory))
        self.assertIsNone(player.current.armor_id)
        ready_entry = next(row for row in settled["action_catalog"]["entries"]
                           if row["name"] == "Draw")
        self.assertEqual(ready_entry["status"], "unavailable")
        self.assertEqual(ready_entry["hands"], [])
        self.assertIn("already held/readied", ready_entry["reason"])
        self.assertEqual(ready_entry["target"]["handle"], target["handle"])
        time_before_ready_attempt = self.session.active_candidate.encounter.time
        status, refused_ready = self.request("/api/generated/ready-weapon",
            {"handle": target["handle"], "hand": "right hand"})
        self.assertEqual(status, 409)
        self.assertIn("already held/readied", refused_ready["error"])
        self.assertEqual(self.session.active_candidate.encounter.time, time_before_ready_attempt)
        inventory = self.session.public_view()["character"]["inventory"]
        self.assertEqual(len(inventory["items"]), 1)
        self.assertEqual(inventory["items"][0]["status"], "readied in left hand")
        self.assertEqual(inventory["carried_weight_pounds"], native.current.weight)
        self.assertEqual(player.current.body_parts["left hand"], native.id)
        self.assertIsNone(player.current.body_parts["right hand"])
        hand_state = settled["character"]["anatomy"]
        self.assertEqual(hand_state["status"], "available")
        self.assertEqual({row["name"] for row in hand_state["hands"]},
                         set(player.current.body_parts) & {"left hand", "right hand"})
        self.assertEqual(next(row for row in hand_state["hands"]
            if row["name"] == "left hand")["occupancy"], "occupied")
        self.assertEqual(player.weapons, [native.id])
        self.assertEqual(player.possessions, [native.id])
        carried = next(row for row in self.session.public_view()["entities"]
                       if row["handle"] == target["handle"])
        self.assertEqual(carried["present_state"], "carried")
        self.assertIsNone(carried["position_meters"])
        self.assertNotIn(native.id, json.dumps(settled))
        self.assertEqual(carried["name"], "My Dagger")
        settled_pickup = next(row for row in settled["action_catalog"]["entries"]
                              if row["name"] == "Pick up")
        self.assertEqual(settled_pickup["status"], "unavailable")
        self.assertIn("free ground Object", settled_pickup["reason"])
        status, renamed_carried = self.request("/api/generated/rename-entity",
            {"handle": target["handle"], "name": "Carried Dagger"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed_carried["selected_entity"]["present_state"], "carried")
        self.assertEqual(renamed_carried["selected_entity"]["name"], "Carried Dagger")
        self.assertEqual(renamed_carried["character"]["inventory"]["items"][0]["name"],
                         "Carried Dagger")
        self.assertEqual(native.name, "Dagger")
        self.assertIsNone(native.spatial_state)
        self.assertEqual(native.parent_container_id, self.session.active_candidate.participants[0].native.being.id)
        next_cell = next(cell for cell in candidate.arena_map.layout.neighbors(
            HexAddress(target["cell"]["column"], target["cell"]["row"]))
                         if candidate.arena_map.layout.contains(cell))
        status, moving = self.request("/api/generated/destination", {
            "column": next_cell.column, "row": next_cell.row,
            "rate": "sprint", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        status, moving = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(moving["character"]["movement"]["position_meters"],
                         moving["player"]["position_meters"])
        self.assertEqual(len(moving["character"]["inventory"]["items"]), 1)
        self.assertEqual(moving["character"]["inventory"]["items"][0]["name"], "Carried Dagger")
        valid_weight = native.current.weight
        object.__setattr__(native.current, "weight", math.nan)
        invalid_inventory = self.session.public_view()["character"]["inventory"]
        self.assertEqual(invalid_inventory["status"], "unavailable")
        self.assertEqual(invalid_inventory["items"], [])
        self.assertIsNone(invalid_inventory["carried_weight_pounds"])
        native.current.weight = valid_weight
        trace = trace_stream.getvalue()
        self.assertIn("action=inspect status=accepted", trace)
        self.assertIn("action=pickup status=accepted", trace)
        self.assertIn("reason=arena_request_refused", trace)
        self.assertIn("action=rename_entity status=accepted", trace)
        self.assertIn("entity_type=object type=Hand Weapons weapon", trace)
        self.assertNotIn(native.id, trace)
        self.assertNotIn("http-dagger", trace)
        self.assertNotIn("My Dagger", trace)
        self.assertNotIn("Carried Dagger", trace)

    def test_authored_native_draw_http_choice_and_two_one_second_boundaries(self):
        from arena_perception import ArenaPerceptionEvidence
        from weapon import WeaponInstance, author_worn_sheath_draw_location

        _, page = self.request("/")
        self.assertIn("button.textContent=canonicalActionLabel(action.action_id==='delay'?'Delay':(action.name||action.display_name))", page)
        self.assertIn("action.display_name", page)
        state = self.session.generate({
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        weapon_id = candidate.encounter.make_weapon("Dagger", "Test Drawer")
        weapon = candidate.universe.get_object_by_id(weapon_id)
        self.assertIs(type(weapon), WeaponInstance)
        player.possessions.append(weapon.id)
        weapon.parent_container_id = player.id
        player.current.body_parts["right hand"] = None
        author_worn_sheath_draw_location(weapon, player.id)
        ledger = object.__getattribute__(player, "__dict__")["_arena_perception_ledger"]
        evidence = ArenaPerceptionEvidence(player.id, weapon.id, "object", weapon.name,
            "Dagger", None, "carried", 0, 0.0)
        ledger._current[weapon.id] = evidence
        ledger._history.append(evidence)

        status, activated = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        status, activated = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        handle = next(row["handle"] for row in activated["entities"]
                      if row["handle"] == self.session._view_handles[weapon.id])
        status, inspected = self.request("/api/generated/inspect", {"handle": handle})
        self.assertEqual(status, 200)
        draw = next(row for row in inspected["action_catalog"]["entries"]
                    if row["name"] == "Draw")
        self.assertEqual((draw["status"], draw["display_name"], draw["hands"]),
                         ("available", "Draw (2 s)", ["left hand", "right hand"]))
        status, accepted = self.request("/api/generated/ready-weapon",
            {"handle": handle, "hand": "right hand"})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["ready_weapon_action"]["seconds_remaining"], 2)
        self.assertEqual(accepted["character"]["inventory"]["items"][0]["status"],
                         "carried; not readied")
        status, first = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(first["ready_weapon_action"]["status"], "executing")
        self.assertEqual(first["ready_weapon_action"]["seconds_remaining"], 1)
        self.assertEqual(first["character"]["inventory"]["items"][0]["status"],
                         "carried; not readied")
        self.assertEqual(player.current.body_parts["right hand"], None)
        status, second = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(second["ready_weapon_action"]["status"], "completed")
        self.assertEqual(second["ready_weapon_action"]["outcome"], "success")
        self.assertEqual(second["character"]["inventory"]["items"][0]["status"],
                         "readied in right hand")
        self.assertEqual(player.current.body_parts["right hand"], weapon.id)
        self.assertEqual(player.weapons, [weapon.id])
        self.assertEqual(player.possessions, [weapon.id])
        self.assertEqual(weapon.parent_container_id, player.id)
        self.assertNotIn(weapon.id, json.dumps(second))

    def test_generated_ready_delay_http_controls_and_visible_motion_timing(self):
        from weapon import native_ready_preparation
        scenario = json.loads((ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
                              .read_text(encoding="utf-8"))
        self.session = GeneratedArenaSession(authored_draw_scenario=scenario,
            root_seed_factory=lambda: 20261130)
        status, state = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        weapon = next(obj for obj in self.session.active_candidate.universe.object_registry.object_instances.values()
                      if getattr(obj, "name", None) == "Drawable Dagger")
        handle = next(row["handle"] for row in state["entities"]
                      if row["handle"] == self.session._view_handles[weapon.id])
        status, draw = self.request("/api/generated/ready-weapon",
            {"handle": handle, "hand": "right hand"})
        self.assertEqual(status, 200)
        self.request("/api/generated/advance", {"seconds": 1})
        status, drawn = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        status, inspected = self.request("/api/generated/inspect", {"handle": handle})
        self.assertEqual(status, 200)
        ready_row = next(row for row in inspected["action_catalog"]["entries"]
                         if row["name"] == "ready object")
        self.assertEqual(ready_row["motions"], [
            {"motion": "swing", "duration_seconds": 1},
            {"motion": "thrust", "duration_seconds": 1}])
        status, ready = self.request("/api/generated/ready-preparation",
            {"handle": handle, "motion": "swing"})
        self.assertEqual((status, ready["ready_preparation_action"]["duration_seconds"]),
                         (200, 1))
        status, committed = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual((status, committed["ready_preparation_action"]["outcome"]),
                         (200, "success"))
        self.assertEqual(native_ready_preparation(weapon)["motion"], "swing")
        status, waiting = self.request("/api/generated/delay", {})
        self.assertEqual((status, waiting["delay_action"]["status"]), (200, "executing"))
        status, waited = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual((status, waited["delay_action"]["outcome"]), (200, "success"))
        self.assertEqual(native_ready_preparation(weapon)["motion"], "swing")
        _, page = self.request("/")
        self.assertIn("/api/generated/ready-preparation", page)
        self.assertIn("Nock timing points", page)
        self.assertNotIn("Timing points for this Nock", page)
        self.assertIn("/api/generated/delay", page)

    def test_generated_configured_object_ready_uses_native_http_action(self):
        from object import ObjectInstance
        self.session=GeneratedArenaSession(root_seed_factory=lambda:20261129)
        status,state=self.request('/api/generated/generate',{
            'starting_experience':'10000','width_cells':'10','height_cells':'5',
            'equipment_mode':'unequipped','opponent_strategy':'none'})
        self.assertEqual(status,200)
        candidate=self.session.active_candidate
        player=candidate.participants[0].native.being
        definition=candidate.universe.library.object_dictionary.objects['Rock']
        definition.ready_profiles={'use':1}
        object_id=candidate.universe.make_object('Rock','Configured Ready Rock')
        obj=candidate.universe.get_object_by_id(object_id)
        self.assertIs(type(obj),ObjectInstance)
        candidate.encounter.add_object(object_id)
        player.possessions.append(object_id)
        obj.parent_container_id=player.id
        player.current.body_parts['right hand']=object_id
        self.request('/api/generated/run',{})
        status,state=self.request('/api/generated/advance',{'seconds':1})
        self.assertEqual(status,200)
        handle=next(row['handle'] for row in state['entities']
            if row['name']=='Configured Ready Rock')
        status,inspected=self.request('/api/generated/inspect',{'handle':handle})
        self.assertEqual(status,200)
        ready=next(row for row in inspected['action_catalog']['entries']
            if row['name']=='ready object')
        self.assertEqual(ready['motions'],[{'motion':'use','duration_seconds':1}])
        status,accepted=self.request('/api/generated/ready-preparation',
            {'handle':handle,'motion':'use'})
        self.assertEqual((status,accepted['ready_preparation_action']['duration_seconds']),
            (200,1))
        status,completed=self.request('/api/generated/advance',{'seconds':1})
        self.assertEqual((status,completed['ready_preparation_action']['outcome']),
            (200,'success'))
        from weapon import native_ready_preparation
        self.assertEqual(native_ready_preparation(obj)['motion'],'use')

    def test_pause_resume_http_controls_keep_action_identity_and_remaining_time(self):
        from activities import SpotAction
        status,_=self.request("/api/generated/generate",{
            "starting_experience":"1000","width_cells":"5","height_cells":"5",
            "equipment_mode":"unequipped","opponent_strategy":"none"})
        self.assertEqual(status,200)
        self.session.choose_run();self.session.advance_one_second()
        candidate=self.session.active_candidate;player,target=(r.native.being for r in candidate.participants)
        spot=SpotAction(candidate.universe,player.id,target.id,candidate.encounter.time)
        candidate.encounter.schedule_action(spot);candidate.encounter.step(2)
        status,paused=self.request('/api/generated/pause',{})
        self.assertEqual((status,paused['paused_action']['name'],paused['paused_action']['seconds_remaining']),
                         (200,'Spot',4))
        candidate.encounter.step(2)
        status,resumed=self.request('/api/generated/resume',{})
        self.assertEqual((status,resumed['paused_action'],candidate.encounter._choice_book.effective_end(spot)),
                         (200,None,9))
        _,page=self.request('/')
        self.assertIn('/api/generated/pause',page)
        self.assertIn('/api/generated/resume',page)

    def test_opt_in_scenario_selection_and_exact_fresh_process_continuation(self):
        scenario = json.loads((ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
                              .read_text(encoding="utf-8"))
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261126,
                                             authored_draw_scenario=scenario)
        self.assertTrue(self.session.public_view()["playable_scenario_available"])
        _, page = self.request("/")
        self.assertIn("Playable scenario", page)
        self.assertIn("Ordinary Dagger Draw · authored carried Dagger", page)
        self.assertIn("authored_scenario:$('playableScenario').value||null", page)
        status, ordinary = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "authored_scenario": None, "root_seed": "20261126"})
        self.assertEqual(status, 200)
        self.assertIsNone(ordinary["authored_scenario_id"])
        self.assertFalse(any(item["name"] == "Drawable Dagger"
                             for item in ordinary["character"]["inventory"]["items"]))
        status, state = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "authored_scenario": "ordinary-dagger-draw", "root_seed": "20261126"})
        self.assertEqual(status, 200)
        self.assertEqual(state["authored_scenario_id"], "ordinary-dagger-draw")
        self.assertEqual(state["player"]["position_meters"]["z"], 0)
        weapon = next(item for item in state["character"]["inventory"]["items"]
                      if item["name"] == "Drawable Dagger")
        self.assertEqual(weapon["status"], "carried; not readied")
        status, pending = self.request("/api/generated/ready-weapon", {
            "handle": weapon["handle"], "hand": "right hand"})
        self.assertEqual((status, pending["ready_weapon_action"]["status"]), (200, "executing"))
        with tempfile.TemporaryDirectory(prefix="arena-scenario-fresh-process-") as temp:
            pending_path = Path(temp) / "pending.json"
            completed_path = Path(temp) / "completed.json"
            pending_path.write_bytes(self.session.save_encounter_bytes())
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1",
                       PYTHONPATH=f"{ROOT.parent / 'npc-generator'}:{ROOT / 'src'}:{ROOT / 'examples'}:{ROOT / 'tests'}")
            pending_code = """import json,sys; from pathlib import Path; from arena_browser_session import GeneratedArenaSession; s=GeneratedArenaSession(); v=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes()); assert s._authored_scenario_id=='ordinary-dagger-draw'; assert v['ready_weapon_action']['status']=='executing'; assert v['ready_weapon_action']['seconds_remaining']==2; s.advance_one_second(); s.advance_one_second(); v=s.public_view(); assert v['ready_weapon_action']['status']=='completed'; assert v['authored_scenario_id']=='ordinary-dagger-draw'; Path(sys.argv[2]).write_bytes(s.save_encounter_bytes()); print(json.dumps({'scenario':v['authored_scenario_id'],'time':v['time_seconds'],'draw':v['ready_weapon_action']['status'],'held':v['character']['anatomy']['hands'][1]['occupancy']}))"""
            first = subprocess.run([sys.executable, "-B", "-c", pending_code,
                                    str(pending_path), str(completed_path)],
                                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads(first.stdout), {
                "scenario": "ordinary-dagger-draw", "time": 2, "draw": "completed", "held": "occupied"})
            restore_code = """import json,sys; from pathlib import Path; from arena_browser_session import GeneratedArenaSession; s=GeneratedArenaSession(); v=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes()); assert s._authored_scenario_id=='ordinary-dagger-draw'; assert v['ready_weapon_action']['outcome']=='success'; assert v['character']['inventory']['items'][0]['status']=='readied in right hand'; print(json.dumps({'scenario':v['authored_scenario_id'],'time':v['time_seconds'],'draw':v['ready_weapon_action']['outcome'],'item':v['character']['inventory']['items'][0]['status']}))"""
            second = subprocess.run([sys.executable, "-B", "-c", restore_code,
                                     str(completed_path)], cwd=ROOT, env=env,
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(json.loads(second.stdout), {
                "scenario": "ordinary-dagger-draw", "time": 2, "draw": "success",
                "item": "readied in right hand"})

    def test_thrown_authored_dagger_saves_and_reloads_after_leaving_player_custody(self):
        scenario = json.loads((ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
                              .read_text(encoding="utf-8"))
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261131,
                                             authored_draw_scenario=scenario)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "authored_scenario": "ordinary-dagger-draw", "root_seed": "20261131"})
        self.assertEqual(status, 200, generated)
        status, _ = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        self.request("/api/generated/advance", {"seconds": 1})
        view = self.session.public_view()
        dagger = next(row for row in view["character"]["inventory"]["items"]
                      if row["name"] == "Drawable Dagger")
        target = next(row for row in view["entities"] if row["category"] == "being")
        status, drawn = self.request("/api/generated/ready-weapon", {
            "handle": dagger["handle"], "hand": "left hand"})
        self.assertEqual(status, 200, drawn)
        for _ in range(2):
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        view = self.session.public_view()
        target = next(row for row in view["entities"] if row["category"] == "being")
        dagger = next(row for row in view["character"]["inventory"]["items"]
                      if row["name"] == "Drawable Dagger")
        status, accepted = self.request("/api/generated/action-program", {
            "components": [{"kind": "throw", "handle": target["handle"],
                "projectile_handle": dagger["handle"]}]})
        self.assertEqual(status, 200, accepted)
        for _ in range(4):
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)

        candidate = self.session.active_candidate
        player, opponent = (row.native.being for row in candidate.participants)
        projectile = next(item for item in candidate.universe.object_registry.object_instances.values()
                          if item.name == "Drawable Dagger")
        flight = projectile.__dict__["_projectile_flight"]
        self.assertEqual(flight.status, "in_flight")
        self.assertEqual(flight.attacker_id, player.id)
        self.assertEqual(projectile.parent_container_id, None)

        saved = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession()
        restored_view = restored.load_encounter_bytes(saved)
        self.assertEqual(restored_view["authored_scenario_id"], "ordinary-dagger-draw")
        self.assertEqual(restored_view["time_seconds"], 7)
        restored_projectile = restored.active_candidate.universe.get_object_by_id(projectile.id)
        self.assertEqual(restored_projectile.__dict__["_projectile_flight"], flight)

        source_next = self.request("/api/generated/advance", {"seconds": 1})[1]
        restored_next = restored.advance_one_second()
        self.assertEqual(restored_next["time_seconds"], source_next["time_seconds"])
        source_flight = projectile.__dict__["_projectile_flight"]
        restored_flight = restored_projectile.__dict__["_projectile_flight"]
        self.assertEqual(restored_flight, source_flight)
        self.assertEqual(source_flight.status, "landed")
        self.assertEqual(source_flight.impact_outcome, "hit")
        restored_opponent = restored.active_candidate.universe.get_object_by_id(opponent.id)
        self.assertEqual(restored_opponent.get_hit_points(), opponent.get_hit_points())
        self.assertEqual(restored._rng_cursor.state, self.session._rng_cursor.state)

        post_impact_saved = self.session.save_encounter_bytes()
        post_impact_restored = GeneratedArenaSession()
        post_impact_view = post_impact_restored.load_encounter_bytes(post_impact_saved)
        self.assertEqual(post_impact_view["time_seconds"], 8)
        post_impact_projectile = post_impact_restored.active_candidate.universe.get_object_by_id(
            projectile.id)
        self.assertEqual(post_impact_projectile.__dict__["_projectile_flight"], source_flight)
        post_impact_opponent = post_impact_restored.active_candidate.universe.get_object_by_id(
            opponent.id)
        self.assertEqual(post_impact_opponent.get_hit_points(), opponent.get_hit_points())
        self.assertEqual(post_impact_restored._rng_cursor.state, self.session._rng_cursor.state)

    def test_fixed_shoot_catalog_follows_the_native_bow_nock_state(self):
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5",
            "root_seed": "20261129", "equipment_mode": "unequipped",
            "opponent_strategy": "none",
            "authored_scenario": "physical-archery-shortbow"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        launcher = candidate.universe.get_object_by_id(player.weapons[0])
        ammunition_id = player.current.body_parts["left hand"]
        launcher_handle = self.session._view_handles[launcher.id]
        ammunition_handle = self.session._view_handles[ammunition_id]

        initial_entries = self.session.public_view()["action_catalog"]["entries"]
        nock = next(row for row in initial_entries if row["name"] == "Nock")
        self.assertEqual(nock["status"], "available", nock["reason"])
        fixed = next(row for row in initial_entries if row["name"] == "Shoot at Location")
        self.assertEqual(nock["status"], "available", nock["reason"])
        self.assertEqual(fixed["status"], "unavailable")
        self.assertIn("nocked", fixed["reason"])

        status, accepted = self.request("/api/generated/ready-preparation", {
            "handle": launcher_handle, "motion": "nock",
            "ammunition_handle": ammunition_handle})
        self.assertEqual(status, 200, accepted)
        pending_nock = next(row for row in accepted["action_catalog"]["entries"]
                            if row["name"] == "Nock")
        self.assertEqual(pending_nock["status"], "unavailable", pending_nock["reason"])
        for _ in range(2):
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        fixed = next(row for row in self.session.public_view()["action_catalog"]["entries"]
            if row["name"] == "Shoot at Location")
        self.assertEqual(fixed["status"], "available", fixed["reason"])
        completed_nock = next(row for row in self.session.public_view()["action_catalog"]["entries"]
                              if row["name"] == "Nock")
        self.assertEqual(completed_nock["status"], "unavailable", completed_nock["reason"])
        self.assertEqual(fixed["shoot_options"][0]["ammunition_handle"], ammunition_handle)

    def test_bow_coup_de_grace_is_offered_only_for_helpless_target_and_restores(self):
        from states import StatesList
        self.session.generate({"starting_experience": "10000",
            "width_cells": "10", "height_cells": "5",
            "root_seed": "20261130", "equipment_mode": "unequipped",
            "opponent_strategy": "none",
            "authored_scenario": "physical-archery-shortbow"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        target = candidate.participants[1].native.being
        launcher = candidate.universe.get_object_by_id(player.weapons[0])
        ammunition_id = player.current.body_parts["left hand"]
        launcher_handle = self.session._view_handles[launcher.id]
        ammunition_handle = self.session._view_handles[ammunition_id]
        target_handle = self.session._view_handles[target.id]
        states = StatesList()
        states.load_states(str(ROOT / "src/config/states.tsv"))
        target.stun(states)
        status, accepted = self.request("/api/generated/ready-preparation", {
            "handle": launcher_handle, "motion": "nock",
            "ammunition_handle": ammunition_handle})
        self.assertEqual(status, 200, accepted)
        for _ in range(2):
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        inspected = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(inspected[0], 200, inspected[1])
        shoot = next(row for row in inspected[1]["action_catalog"]["entries"]
            if row["name"] == "Shoot at Object")
        option = next(row for row in shoot["shoot_options"]
            if row["launcher_handle"] == launcher_handle
            and row["ammunition_handle"] == ammunition_handle)
        self.assertTrue(option["coup_de_grace"])
        status, accepted = self.request("/api/generated/action-program", {
            "components": [{"kind": "shoot", "handle": target_handle,
                "launcher_handle": launcher_handle,
                "ammunition_handle": ammunition_handle,
                "aim_mode": "tracked", "coup_de_grace": True}]})
        self.assertEqual(status, 200, accepted)
        action = next(member.action
            for choice in candidate.encounter._choice_book._choices.values()
            for member in choice.members
            if type(member.action).__name__ == "ShootAction")
        self.assertTrue(action.coup_de_grace)
        restored = GeneratedArenaSession(root_seed_factory=lambda: 20261131)
        restored.load_encounter_bytes(self.session.save_encounter_bytes())
        restored_action = next(member.action
            for choice in restored.active_candidate.encounter._choice_book._choices.values()
            for member in choice.members
            if type(member.action).__name__ == "ShootAction")
        self.assertTrue(restored_action.coup_de_grace)
        restored_candidate = restored.active_candidate
        restored_target = restored_candidate.universe.get_object_by_id(target.id)
        for _ in range(restored_action.end_time - restored_candidate.encounter.time):
            restored.advance_one_second()
        projectile = restored_candidate.universe.get_object_by_id(ammunition_id)
        flight = projectile.__dict__["_projectile_flight"]
        for _ in range(12):
            if flight.status != "in_flight":
                break
            restored.advance_one_second()
            flight = projectile.__dict__["_projectile_flight"]
        self.assertEqual(flight.collision_object_id, restored_target.id, flight)
        from atomic_publication import target_effects_from
        effects = target_effects_from(restored_target, restored_action.id)
        self.assertTrue(any(type(row.effect).__name__ == "DamageEffect"
            and row.effect.component == "critical_bypass" for row in effects), effects)

    def test_action_catalog_exposes_draw_drop_and_regrip_from_native_choices(self):
        scenario = json.loads((ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
                              .read_text(encoding="utf-8"))
        self.session = GeneratedArenaSession(authored_draw_scenario=scenario,
            root_seed_factory=lambda: 20261130)
        status, state = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "root_seed": "20261130", "equipment_mode": "unequipped",
            "opponent_strategy": "none", "authored_scenario": "ordinary-dagger-draw"})
        self.assertEqual(status, 200, state)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        weapon = next(candidate.universe.get_object_by_id(identity)
                      for identity in player.possessions
                      if getattr(candidate.universe.get_object_by_id(identity), "current", None)
                      and candidate.universe.get_object_by_id(identity).current.obj_type == "Dagger")
        handle = self.session._view_handles[weapon.id]
        state = self.request("/api/generated/inspect", {"handle": handle})[1]
        entries = state["action_catalog"]["entries"]
        draw = next(row for row in entries if row["name"] == "Draw")
        self.assertEqual(draw["status"], "available", draw["reason"])
        status, accepted = self.request("/api/generated/ready-weapon", {
            "handle": handle, "hand": "right hand"})
        self.assertEqual(status, 200, accepted)
        for _ in range(2):
            status, advanced = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, advanced)
        inspected = self.request("/api/generated/inspect", {"handle": handle})[1]
        rows = {row["name"]: row for row in inspected["action_catalog"]["entries"]}
        self.assertEqual(rows["Draw"]["status"], "unavailable")
        self.assertEqual(rows["Drop"]["status"], "available", rows["Drop"]["reason"])
        self.assertEqual(rows["Regrip"]["status"], "available", rows["Regrip"]["reason"])
        status, accepted = self.request("/api/generated/regrip", {
            "handle": handle, "hand": "left hand"})
        self.assertEqual(status, 200, accepted)
        self.assertEqual(len(accepted["action_catalog"]["entries"]), 65)
        status, advanced = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertEqual(player.current.body_parts["left hand"], weapon.id)
        status, accepted = self.request("/api/generated/drop", {"handle": handle})
        self.assertEqual(status, 200, accepted)
        status, advanced = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, advanced)
        self.assertIsNone(weapon.parent_container_id)
        self.assertEqual(weapon.get_position(), player.get_position())
        final_rows = {row["name"]: row for row in advanced["action_catalog"]["entries"]}
        self.assertEqual(final_rows["Drop"]["status"], "unavailable")
        self.assertEqual(final_rows["Regrip"]["status"], "unavailable")

    def test_authored_archery_loadouts_expose_real_native_shoot_and_crossbow_ready(self):
        from weapon import WeaponInstance

        _, page = self.request("/")
        self.assertEqual(self.request("/api/generated/profile", {"profile_id": "none"})[0], 200)
        self.assertIn("Physical archery · held Shortbow and six war arrows", page)
        self.assertIn("Physical archery · held Light crossbow and six bolts", page)
        self.assertIn("loaded repeating crossbow", page)
        self.assertIn("Track feature ·", page)
        for scenario_id, launcher_type in (
                ("physical-archery-shortbow", "Shortbow"),
                ("physical-archery-light-crossbow", "Light crossbow"),
                ("physical-archery-repeating-crossbow", "Repeating crossbow")):
            with self.subTest(scenario=scenario_id):
                status, state = self.request("/api/generated/generate", {
                    "starting_experience": "10000", "width_cells": "10",
                    "height_cells": "5", "root_seed": "20261129",
                    "equipment_mode": "unequipped", "opponent_strategy": "none",
                    "authored_scenario": scenario_id})
                self.assertEqual(status, 200, state)
                self.assertEqual(state["authored_scenario_id"], scenario_id)
                candidate = self.session.active_candidate
                player = candidate.participants[0].native.being
                target = candidate.participants[1].native.being
                from arena_hex_map import terminal_surfaces_from_encounter_map
                terminal_surfaces = terminal_surfaces_from_encounter_map(
                    candidate.encounter.map)
                self.assertEqual(len(terminal_surfaces), 1)
                surface_id, surface_center, surface_size = terminal_surfaces[0]
                self.assertEqual(surface_id, "terminal-surface/arena-floor")
                self.assertAlmostEqual(surface_center[2] + surface_size[2] / 2, 0.0)
                from archery_features import FEATURE_REGIONS_TAG
                practice_marker = target.current.tags[FEATURE_REGIONS_TAG]["practice_marker"]
                self.assertEqual(practice_marker["offset_m"], (0.0, 0.0, 1.0))
                self.assertEqual(practice_marker["observer_ids"], (player.id,))
                launchers = [candidate.universe.get_object_by_id(identity)
                    for identity in player.weapons]
                self.assertEqual(len(launchers), 1)
                launcher = launchers[0]
                self.assertIs(type(launcher), WeaponInstance)
                self.assertEqual(launcher.current.obj_type, launcher_type)
                self.assertIn(launcher.id, player.current.body_parts.values())
                from arena_authored_archery_scenario import scenario_source
                missiles = [item for item in candidate.universe.object_registry.object_instances.values()
                    if scenario_source(item) is not None
                    and scenario_source(item).get("role") == "ammunition"]
                self.assertEqual(len(missiles), 12 if launcher_type == "Repeating crossbow" else 6)
                self.assertEqual(missiles[0].parent_container_id,
                    launcher.id if launcher_type == "Repeating crossbow" else player.id)
                if launcher_type != "Repeating crossbow":
                    self.assertEqual(player.current.body_parts["left hand"], missiles[0].id)
                self.assertEqual(sum(item.get_position() is not None for item in missiles),
                    6 if launcher_type == "Repeating crossbow" else 5)
                from arena_authored_archery_scenario import SCENARIO_IDS
                self.assertEqual({item.current.obj_type for item in missiles},
                    {SCENARIO_IDS[scenario_id][1]})
                launcher_handle = self.session._view_handles[launcher.id]
                if launcher_type == "Shortbow":
                    weapon_view = self.request("/api/generated/inspect",
                        {"handle":launcher_handle})[1]
                    nock = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Nock")
                    self.assertEqual(nock["status"], "available", nock["reason"])
                    status, accepted = self.request("/api/generated/ready-preparation", {
                        "handle":launcher_handle,"motion":"nock",
                        "ammunition_handle":self.session._view_handles[missiles[0].id]})
                    self.assertEqual(status,200,accepted)
                    for _ in range(2):
                        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
                elif launcher_type == "Light crossbow":
                    weapon_view = self.request("/api/generated/inspect",
                        {"handle":launcher_handle})[1]
                    span = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Span crossbow")
                    load = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Load crossbow")
                    self.assertEqual(span["status"], "available", span["reason"])
                    self.assertEqual(span["display_name"], "Span crossbow (4 s)")
                    self.assertIsNotNone(span["span_options"][0]["strategy_limits"]["pool"])
                    self.assertEqual(load["status"], "unavailable", load["reason"])
                    status, accepted = self.request("/api/generated/ready-preparation", {
                        "handle":launcher_handle,"motion":"span"})
                    self.assertEqual(status,200,accepted)
                    for _ in range(4):
                        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
                    weapon_view = self.request("/api/generated/inspect",
                        {"handle":launcher_handle})[1]
                    load = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Load crossbow")
                    self.assertEqual(load["status"], "available", load["reason"])
                    self.assertEqual(load["display_name"], "Load crossbow (2 s)")
                    self.assertIsNotNone(load["load_options"][0]["strategy_limits"]["pool"])
                    status, accepted = self.request("/api/generated/ready-preparation", {
                        "handle":launcher_handle,"motion":"load",
                        "ammunition_handle":self.session._view_handles[missiles[0].id]})
                    self.assertEqual(status,200,accepted)
                    for _ in range(2):
                        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
                elif launcher_type == "Repeating crossbow":
                    self.assertEqual(self.request("/api/generated/run",{})[0],200)
                    status, advanced = self.request("/api/generated/advance",{"seconds":1})
                    self.assertEqual(status,200,advanced)
                    weapon_view = self.request("/api/generated/inspect",
                        {"handle":launcher_handle})[1]
                    span = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Span crossbow")
                    load = next(row for row in weapon_view["action_catalog"]["entries"]
                        if row["name"] == "Load crossbow")
                    self.assertEqual(span["status"], "available", span["reason"])
                    self.assertEqual(span["display_name"], "Span crossbow (2 s)")
                    self.assertEqual(load["status"], "unavailable", load["reason"])
                    status, accepted = self.request("/api/generated/ready-preparation", {
                        "handle":launcher_handle,"motion":"span"})
                    self.assertEqual(status,200,accepted)
                    for _ in range(2):
                        self.assertEqual(self.request("/api/generated/advance",{"seconds":1})[0],200)
                target_handle = self.session._view_handles[target.id]
                inspected_status, inspected = self.request("/api/generated/inspect",
                    {"handle":target_handle})
                self.assertEqual(inspected_status,200,inspected)
                shoot = next(row for row in inspected["action_catalog"]["entries"]
                    if row["name"] == "Shoot at Object")
                self.assertNotIn(launcher.id,json.dumps(inspected))
                for item in missiles:
                    self.assertNotIn(item.id,json.dumps(inspected))
                self.assertEqual(shoot["status"],"available",shoot["reason"])
                self.assertTrue(shoot["shoot_options"])
                feature_option = next((row for row in shoot["shoot_options"]
                    if row.get("aim_feature_id") == "practice_marker"), None)
                self.assertIsNotNone(feature_option, repr(shoot))
                self.assertEqual(feature_option["aim_feature_name"], "practice marker")
                option = (feature_option if launcher_type == "Shortbow"
                    else shoot["shoot_options"][0])
                missile_id = next(identity for identity, handle in self.session._view_handles.items()
                    if handle == option["ammunition_handle"])
                component = {"kind": "shoot", "handle":
                    self.session._view_handles[target.id],
                    "launcher_handle": option["launcher_handle"],
                    "ammunition_handle": option["ammunition_handle"]}
                if option.get("aim_feature_id"):
                    component.update(aim_mode="tracked",
                        aim_feature_id=option["aim_feature_id"])
                action_status, accepted = self.request("/api/generated/action-program", {
                    "components": [component]})
                self.assertEqual(action_status, 200, accepted)
                if launcher_type == "Shortbow":
                    shoot_action = next(member.action
                        for record in candidate.encounter._choice_book._choices.values()
                        for member in record.members
                        if type(member.action).__name__ == "ShootAction")
                    with tempfile.TemporaryDirectory(prefix="arena-pending-shoot-") as temp:
                        pending_path = Path(temp) / "pending-shoot.arena"
                        pending_path.write_bytes(self.session.save_encounter_bytes())
                        child = r'''import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession();s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
c=s.active_candidate;view=c.encounter.choice_for_action(sys.argv[2])
assert view is not None and sys.argv[2] in view.action_ids
record=c.encounter._choice_book._choices[view.id]
action=next(m.action for m in record.members if m.action.id==sys.argv[2])
assert type(action).__name__=='ShootAction' and action.resolution is None
print(json.dumps({'action_id':action.id,'state':view.state,'time':c.encounter.time,
 'missile_id':action.instrument_id}))'''
                        fresh = subprocess.run([sys.executable, "-B", "-c", child,
                            str(pending_path), shoot_action.id], cwd=ROOT,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                                PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"), str(ROOT / "src"),
                                    str(ROOT / "examples")))), capture_output=True,
                            text=True, timeout=45, check=False)
                    self.assertEqual(fresh.returncode, 0, fresh.stderr)
                    pending_restored = json.loads(fresh.stdout)
                    self.assertEqual(pending_restored["action_id"], shoot_action.id)
                    self.assertEqual(pending_restored["missile_id"], missile_id)
                shoot_action = next(member.action
                    for record in candidate.encounter._choice_book._choices.values()
                    for member in record.members
                    if type(member.action).__name__ == "ShootAction"
                    and member.action.instrument_id == missile_id)
                shoot_seconds = shoot_action.end_time - candidate.encounter.time
                for _ in range(shoot_seconds):
                    advance_status, advanced = self.request(
                        "/api/generated/advance", {"seconds": 1})
                    self.assertEqual(advance_status, 200, advanced)
                    if candidate.encounter.time < shoot_seconds + (4 if launcher_type == "Light crossbow" else 0):
                        self.assertTrue(advanced["advance_available"])
                missile = candidate.universe.get_object_by_id(missile_id)
                flight = missile.__dict__.get("_projectile_flight")
                self.assertIsNotNone(flight,
                    f"{launcher_type} Shoot has not released at t={candidate.encounter.time}; "
                    f"Action end={shoot_action.end_time}, resolution={shoot_action.resolution!r}")
                self.assertEqual(flight.aim_mode, "tracked")
                if option.get("aim_feature_id"):
                    self.assertEqual(flight.aim_feature_id, "practice_marker")
                if launcher_type == "Repeating crossbow":
                    from weapon import native_repeating_crossbow_magazine
                    self.assertEqual(len(native_repeating_crossbow_magazine(launcher)['ammunition_ids']), 5)
                self.assertEqual(accepted["action_programs"][-1]["components"][0]["name"],
                                 "Shoot")
                with tempfile.TemporaryDirectory(prefix="arena-archery-shoot-replay-") as temp:
                    path = Path(temp) / "released.json"
                    path.write_bytes(self.session.save_native_encounter_bytes())
                    child = r'''import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession()
view=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
candidate=s.active_candidate
missile=candidate.universe.get_object_by_id(sys.argv[2])
flight=missile.__dict__['_projectile_flight']
before=flight.position_at(candidate.encounter.time).as_tuple()
samples_before=len(flight.prediction_samples)
s.advance_one_second()
flight=missile.__dict__['_projectile_flight']
after=flight.position_at(candidate.encounter.time).as_tuple()
print(json.dumps({'scenario':s._authored_scenario_id,'time':candidate.encounter.time,
 'missile_id':missile.id,'aim_mode':flight.aim_mode,'status':flight.status,
 'aim_feature_id':flight.aim_feature_id,
 'impact':flight.impact_outcome,'before':before,'after':after,
 'samples_before':samples_before,'samples_after':len(flight.prediction_samples)}))'''
                    replay = subprocess.run([sys.executable, "-B", "-c", child,
                        str(path), missile_id], cwd=ROOT,
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                            PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"),
                                str(ROOT / "src"), str(ROOT / "examples")))), capture_output=True,
                        text=True, timeout=45, check=False)
                self.assertEqual(replay.returncode, 0, replay.stderr)
                replayed = json.loads(replay.stdout)
                self.assertEqual(replayed["scenario"], scenario_id)
                self.assertEqual(replayed["missile_id"], missile_id)
                self.assertEqual(replayed["aim_mode"], "tracked")
                self.assertEqual(replayed["aim_feature_id"],
                    option.get("aim_feature_id"))
                self.assertEqual(replayed["samples_before"],
                    len(flight.prediction_samples))
                self.assertGreaterEqual(replayed["samples_after"],
                    replayed["samples_before"])
                self.assertNotEqual(replayed["before"], replayed["after"])
                with tempfile.TemporaryDirectory(prefix="arena-authored-archery-") as temp:
                    path = Path(temp) / "loadout.json"
                    path.write_bytes(self.session.save_encounter_bytes())
                    child = r'''import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession()
view=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
candidate=s.active_candidate
player=candidate.participants[0].native.being
from arena_authored_archery_scenario import scenario_source
items=[candidate.universe.get_object_by_id(identity) for identity in player.possessions]
rows=[scenario_source(item) for item in candidate.universe.object_registry.object_instances.values()]
rows=[row for row in rows if row is not None]
expected=12 if s._authored_scenario_id=='physical-archery-repeating-crossbow' else 6
assert len([row for row in rows if row['role']=='ammunition'])==expected
launcher=candidate.universe.get_object_by_id(player.current.body_parts['right hand'])
print(json.dumps({'scenario':s._authored_scenario_id,'items':len(items),
 'scenario_objects':len(rows),'launcher':launcher.current.obj_type}))'''
                    result = subprocess.run([sys.executable, "-B", "-c", child,
                        str(path)], cwd=ROOT,
                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                            PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"),
                                str(ROOT / "src"), str(ROOT / "examples")))), capture_output=True,
                        text=True, timeout=45, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                restored = json.loads(result.stdout)
                self.assertEqual(restored["scenario"], scenario_id)
                self.assertEqual(restored["scenario_objects"],
                    13 if launcher_type == "Repeating crossbow" else 7)
                if launcher_type == "Shortbow":
                    from activities import ShootAction
                    from archery_catalog import profile_for
                    from strategy import Strategy
                    from test_arena_ground_pickup import move_player_to
                    ground_missile = next(row for row in candidate.ground_objects
                        if row.source_item_id.startswith(scenario_id + ":ammunition:"))
                    move_player_to(self.session,candidate,player,
                        HexAddress(ground_missile.column,ground_missile.row))
                    terminal_handle = self.session._view_handles[ground_missile.native_object_id]
                    self.session.choose_pickup({"handle":terminal_handle})
                    self.session.advance_one_second()
                    self.session.choose_ready_preparation({"handle":launcher_handle,
                        "motion":"nock","ammunition_handle":terminal_handle})
                    self.session.advance_one_second()
                    self.session.advance_one_second()
                    position = player.get_position()
                    layout = candidate.arena_map.layout
                    occupied_ground = {HexAddress(row.column, row.row)
                                       for row in candidate.ground_objects}
                    direction = (4.0, .01)
                    def distance_from_aim_ray(point):
                        px, py = point.x - position.x, point.y - position.y
                        dx, dy = direction
                        scale = max(0.0, min(1.0, (px * dx + py * dy) /
                            (dx * dx + dy * dy)))
                        return math.hypot(px - scale * dx, py - scale * dy)
                    clear_cell = max((address for address in layout.addresses()
                        if address != layout.cell_at_position(position)
                        and address not in occupied_ground),
                        key=lambda address: distance_from_aim_ray(
                            layout.center_position(address, z=position.z)))
                    for participant in candidate.participants:
                        if participant.native.being.id != player.id:
                            participant.native.being.set_position(
                                layout.center_position(clear_cell, z=position.z))
                    terminal_missile = candidate.universe.get_object_by_id(
                        ground_missile.native_object_id)
                    # Move the other Being off the near-vertical path before
                    # using the authored in-map floor as the terminal target.
                    terminal_shot = ShootAction(candidate.universe, player.id, None,
                        launcher.id, terminal_missile.id, candidate.encounter.time
                            + profile_for("Shortbow").between_release_seconds,
                        aim_mode="fixed", aim_position=(position.x + .01,
                            position.y + .01, position.z - 1.0), aim_radius_m=10.0,
                        strategy=Strategy(attack=1), id="arena/terminal-surface-demo")
                    candidate.encounter.schedule_choice((terminal_shot,))
                    candidate.encounter.step(terminal_shot.end_time - candidate.encounter.time)
                    for _ in range(30):
                        if terminal_missile.__dict__["_projectile_flight"].status != "in_flight":
                            break
                        candidate.encounter.step(1)
                    missile = terminal_missile
                    terminal_flight = missile.__dict__["_projectile_flight"]
                    self.assertEqual(terminal_flight.status, "landed",
                                     terminal_flight.__dict__)
                    self.assertEqual(terminal_flight.impact_outcome, "terminal_surface_contact",
                        {"flight": terminal_flight.__dict__,
                         "collision": terminal_flight.collision_object_id,
                         "collision_being": candidate.encounter.get_being(
                             terminal_flight.collision_object_id)})
                    self.assertEqual(terminal_flight.collision_object_id,
                                     "terminal-surface/arena-floor")
                    with tempfile.TemporaryDirectory(prefix="arena-archery-terminal-") as temp:
                        terminal_path = Path(temp) / "terminal.arena"
                        terminal_path.write_bytes(self.session.save_encounter_bytes())
                        child = r'''import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession();s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
c=s.active_candidate;missile=c.universe.get_object_by_id(sys.argv[2])
flight=missile.__dict__['_projectile_flight']
print(json.dumps({'missile_id':missile.id,'status':flight.status,
 'impact':flight.impact_outcome,'collision_id':flight.collision_object_id,
 'position':missile.get_position().as_tuple(),
 'map_surface_ids':[r['surface_id'] for r in c.encounter.map['terminal_surfaces']]}))'''
                        fresh = subprocess.run([sys.executable, "-B", "-c", child,
                            str(terminal_path), terminal_missile.id], cwd=ROOT,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                                PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"), str(ROOT / "src"),
                                    str(ROOT / "examples")))), capture_output=True,
                            text=True, timeout=45, check=False)
                    self.assertEqual(fresh.returncode, 0, fresh.stderr)
                    restored_terminal = json.loads(fresh.stdout)
                    self.assertEqual(restored_terminal["missile_id"], terminal_missile.id)
                    self.assertEqual(restored_terminal["status"], "landed")
                    self.assertEqual(restored_terminal["impact"], "terminal_surface_contact")
                    self.assertEqual(tuple(restored_terminal["position"]),
                        terminal_missile.get_position().as_tuple())
                    self.assertEqual(restored_terminal["collision_id"],
                                     "terminal-surface/arena-floor")
                    self.assertEqual(restored_terminal["map_surface_ids"],
                        ["terminal-surface/arena-floor"])
                    self.assertIsNotNone(terminal_flight.collision_position)

    def test_opt_in_draw_scenario_http_first_choice_and_forged_stale_refusal(self):
        from arena_authored_draw_scenario import validate_scenario

        scenario = validate_scenario(json.loads(
            (ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
            .read_text(encoding="utf-8")))
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261125,
                                             authored_draw_scenario=scenario)
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("button.textContent=canonicalActionLabel(action.action_id==='delay'?'Delay':(action.name||action.display_name))", page)
        self.assertIn("action.display_name", page)
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 200)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        opponent = candidate.participants[1].native.being
        weapon = candidate.universe.get_object_by_id(player.possessions[0])
        original_awareness = {key: set(value) for key, value in candidate.encounter.awareness.items()}
        time_before = candidate.encounter.time
        choices_before = dict(candidate.encounter._choice_book._choices)
        status, refused = self.request("/api/generated/ready-weapon",
                                       {"handle": "forged-handle", "hand": "right hand"})
        self.assertEqual(status, 409)
        self.assertEqual(candidate.encounter.time, time_before)
        self.assertEqual(candidate.encounter._choice_book._choices, choices_before)
        self.assertTrue(candidate.encounter.initiated)
        self.assertIn("carried Weapon", refused["error"])

        row = next(item for item in generated["entities"]
                   if item["handle"] == self.session._view_handles[weapon.id])
        status, inspected = self.request("/api/generated/inspect", {"handle": row["handle"]})
        self.assertEqual(status, 200)
        action = next(item for item in inspected["action_catalog"]["entries"]
                      if item["name"] == "Draw")
        self.assertEqual((action["status"], action["display_name"], action["hands"]),
                         ("available", "Draw (2 s)", ["left hand", "right hand"]))
        self.assertEqual(inspected["character"]["inventory"]["items"][0]["status"],
                         "carried; not readied")
        weight = weapon.current.weight
        status, accepted = self.request("/api/generated/ready-weapon",
                                        {"handle": row["handle"], "hand": "right hand"})
        self.assertEqual(status, 200)
        self.assertEqual(candidate.encounter.arena_activation.activation_kind,
                         "generated_session_state")
        self.assertIsNone(candidate.encounter.initiation)
        self.assertEqual(candidate.encounter.awareness, original_awareness)
        self.assertEqual(accepted["ready_weapon_action"]["seconds_remaining"], 2)
        status, one = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual((one["time_seconds"], one["ready_weapon_action"]["status"],
                          one["ready_weapon_action"]["seconds_remaining"]), (1, "executing", 1))
        self.assertEqual(one["character"]["inventory"]["items"][0]["status"],
                         "carried; not readied")
        self.assertIsNone(player.current.body_parts["right hand"])
        status, two = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual((two["time_seconds"], two["ready_weapon_action"]["status"],
                          two["ready_weapon_action"]["outcome"]), (2, "completed", "success"))
        inventory = two["character"]["inventory"]
        self.assertEqual(inventory["items"][0]["status"], "readied in right hand")
        self.assertEqual(inventory["items"][0]["weight_pounds"], weight)
        self.assertEqual(inventory["carried_weight_pounds"], weight)
        self.assertEqual(player.current.body_parts["right hand"], weapon.id)
        self.assertEqual(player.possessions, [weapon.id])
        self.assertEqual(player.weapons, [weapon.id])
        self.assertEqual(weapon.parent_container_id, player.id)
        self.assertNotIn(opponent.id, json.dumps(two["character"]))
        self.assertNotIn(weapon.id, json.dumps(two))
        stale_handle = row["handle"]

        status, invalid_generate = self.request("/api/generated/generate", {
            "starting_experience": "not-an-integer", "width_cells": "10", "height_cells": "5"})
        self.assertEqual(status, 409)
        self.assertIs(self.session.active_candidate, candidate)
        self.assertEqual(json.loads(json.dumps(self.session.public_view())), two)
        self.session.generate({"starting_experience": "10000", "width_cells": "10",
                               "height_cells": "5"})
        status, stale = self.request("/api/generated/ready-weapon",
                                     {"handle": stale_handle, "hand": "right hand"})
        self.assertEqual(status, 409)
        self.assertIn("carried Weapon", stale["error"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("swift"),
                         "JavaScriptCore via Swift is available on macOS only")
    def test_actual_shipped_javascript_runs_fresh_authored_draw_scenario(self):
        import tempfile

        scenario = json.loads((ROOT / "examples/arena_scenarios/ordinary-dagger-draw.json")
                              .read_text(encoding="utf-8"))
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261126,
                                             authored_draw_scenario=scenario)
        state = self.session.generate({
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        _, page = self.request("/")
        with tempfile.TemporaryDirectory(prefix="arena-authored-draw-js-") as temp:
            page_path = Path(temp) / "page.html"
            state_path = Path(temp) / "initial-state.json"
            cell_path = Path(temp) / "target-cell.json"
            pickup_path = Path(temp) / "pickup-view.json"
            page_path.write_text(page, encoding="utf-8")
            state_path.write_text(json.dumps(state), encoding="utf-8")
            cell_path.write_text(json.dumps({"column": 0, "row": 0}), encoding="utf-8")
            pickup_path.write_text(json.dumps(state), encoding="utf-8")
            module_cache = Path(tempfile.gettempdir()) / "universe-arena-jsc-module-cache"
            module_cache.mkdir(parents=True, exist_ok=True)
            harness = ROOT / "tests" / "arena_browser_js_harness.swift"
            run = subprocess.run([shutil.which("swift"), "-module-cache-path", str(module_cache),
                str(harness), str(page_path), str(state_path), str(cell_path), str(pickup_path),
                "null", "draw-only"], check=False, capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["time"], 2)
        self.assertEqual(result["activationRunCalls"], 0)
        self.assertEqual(result["inventory"][0]["status"], "readied in right hand")
        self.assertEqual(result["drawCall"]["body"]["components"][0]["hand"], "right hand")
        self.assertIn("left hand: empty", result["characterText"])
        self.assertIn("Drawable Dagger", result["characterText"])
        self.assertNotIn("native_id", json.dumps(result["drawCall"]["body"]))
        self.assertEqual([call["path"] for call in result["calls"] if call["path"] in (
            "/api/generated/action-program", "/api/generated/advance")], [
            "/api/generated/action-program", "/api/generated/advance", "/api/generated/advance"])

    def test_display_name_overlay_is_safe_observer_scoped_and_replacement_atomic(self):
        original_history = None
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        initial = self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        candidate_identity = candidate
        self.assertEqual(candidate.ground_objects, ())
        self.assertEqual(initial["character"]["inventory"]["status"], "available")
        self.assertEqual(initial["character"]["inventory"]["items"], [])
        self.assertEqual(initial["character"]["inventory"]["carried_weight_pounds"], 0.0)
        player, opponent = (row.native.being for row in candidate.participants)
        opponent_view = next(row for row in initial["entities"] if row["category"] == "being")
        native_name, native_id = opponent.name, opponent.id
        ledger = player._arena_perception_ledger
        original_history = tuple(ledger.history)
        original_current = dict(ledger._current)
        awareness = candidate.encounter.aware_beings(player.id)
        choices = dict(candidate.encounter._choice_book._choices)
        time_before = candidate.encounter.time
        rng_before = self.session._rng_cursor.state
        status, renamed = self.request("/api/generated/rename-entity", {
            "handle": opponent_view["handle"], "name": "Mira <b>"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["selected_entity"]["name"], "Mira <b>")
        self.assertEqual(opponent.id, native_id)
        self.assertEqual(opponent.name, native_name)
        self.assertEqual(tuple(ledger.history), original_history)
        self.assertEqual(ledger._current, original_current)
        self.assertEqual(candidate.encounter.aware_beings(player.id), awareness)
        self.assertEqual(candidate.encounter._choice_book._choices, choices)
        self.assertEqual(candidate.encounter.time, time_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        self.assertNotIn(native_id, json.dumps(renamed))
        self.assertNotIn("source_record", json.dumps(renamed))
        before_refusal = self.session.public_view()
        for invalid_name in ("x" * 41,):
            status, _ = self.request("/api/generated/rename-entity", {
                "handle": opponent_view["handle"], "name": invalid_name})
            self.assertEqual(status, 409)
            self.assertEqual(self.session.public_view(), before_refusal)
        for reset_name in ("", " " * 2):
            status, reset = self.request("/api/generated/rename-entity", {
                "handle": opponent_view["handle"], "name": reset_name})
            self.assertEqual(status, 200)
            self.assertEqual(reset["selected_entity"]["name"], native_name)
        status, _ = self.request("/api/generated/rename-entity", {
            "handle": "forged-handle", "name": "Nope"})
        self.assertEqual(status, 409)
        status, _ = self.request("/api/generated/rename-entity", {
            "handle": opponent_view["handle"], "name": "Nope", "extra": 1})
        self.assertEqual(status, 409)
        status, _ = self.request("/api/generated/generate", {
            "starting_experience": "not-an-integer", "width_cells": "5", "height_cells": "5"})
        self.assertEqual(status, 409)
        self.assertEqual(next(row for row in self.session.public_view()["entities"]
                              if row["handle"] == opponent_view["handle"])["name"], native_name)
        self.assertIs(self.session.active_candidate, candidate_identity)
        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        fresh = self.session.public_view()
        self.assertTrue(all(row["name"] != "Mira <b>" for row in fresh["entities"]))
        status, _ = self.request("/api/generated/rename-entity", {
            "handle": opponent_view["handle"], "name": "Stale"})
        self.assertEqual(status, 409)
        self.assertEqual(self.session.active_candidate.encounter.time, 0)

    def test_character_sheet_reads_native_state_without_history_or_opponent_disclosure(self):
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261107)
        initial = self.session.generate({"starting_experience": "10000",
                                         "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player, opponent = (row.native.being for row in candidate.participants)
        rng_before, time_before = self.session._rng_cursor.state, candidate.encounter.time
        event_history_before = dict(candidate.universe.event_history)
        player_ledger = player._arena_perception_ledger
        history_before = tuple(player_ledger.history)
        character_a = self.session.public_view()["character"]
        character_b = self.session.public_view()["character"]
        self.assertEqual(character_a, character_b)
        self.assertEqual(character_a["experience"]["total"], player.get_experience())
        self.assertEqual({row["name"]: row["score"] for row in character_a["abilities"]},
                         player.current.get_abilities())
        self.assertEqual(character_a["condition"]["physical_fatigue_reserves"], {
            "q": player.physical_fatigue.q, "b": player.physical_fatigue.b,
            "profile_status": "unresolved"})
        opponent_view = next(row for row in initial["entities"]
                             if row["category"] == "being" and row["handle"] != initial["player"].get("handle"))
        inspected = self.session.inspect_entity({"handle": opponent_view["handle"]})
        self.assertEqual(inspected["selected_entity"]["category"], "being")
        for private_key in ("abilities", "skills", "experience", "condition", "possessions", "source_record"):
            self.assertNotIn(private_key, inspected["selected_entity"])
        self.assertEqual(inspected["character"]["identity"]["display_name"], initial["player"]["name"])
        self.assertEqual(candidate.encounter.time, time_before)
        self.assertEqual(self.session._rng_cursor.state, rng_before)
        self.assertEqual(candidate.universe.event_history, event_history_before)
        self.assertEqual(tuple(player_ledger.history), history_before)

        player.possessions.append("missing-native-object-reference")
        unavailable = self.session.public_view()["character"]["inventory"]
        self.assertEqual(unavailable["status"], "unavailable")
        self.assertEqual(unavailable["items"], [])
        self.assertIn("validation failed", unavailable["encumbrance_status"])
        self.assertNotIn("missing-native-object-reference", json.dumps(unavailable))
        player.possessions.clear()

    def test_strict_server_inputs_and_failed_regeneration_leave_active_session_unchanged(self):
        for payload in (
            {"starting_experience": 0, "width_cells": "5", "height_cells": "5"},
            {"starting_experience": "0.0", "width_cells": "5", "height_cells": "5"},
            {"starting_experience": "0", "width_cells": "4", "height_cells": "5"},
            {"starting_experience": "0", "width_cells": "1001", "height_cells": "1000"},
        ):
            status, body = self.request("/api/generated/generate", payload)
            self.assertEqual(status, 409)
            self.assertIn("error", body)
        status, original = self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        self.assertEqual(status, 200)
        self.request("/api/generated/player-name", {"name": "Keep me"})
        active = self.session.active_candidate
        previous = self.session.public_view()
        status, body = self.request("/api/generated/generate", {
            "starting_experience": str(2**53), "width_cells": "5", "height_cells": "5"})
        self.assertEqual(status, 409)
        self.assertIn("npcgen", body["error"].lower())
        self.assertIs(self.session.active_candidate, active)
        self.assertEqual(self.session.public_view(), previous)
        self.assertEqual(active.encounter.time, original["time_seconds"])
        self.assertEqual(self.request("/api/load", {})[0], 404)

    def test_name_refusals_and_unavailable_routes_do_not_change_active_world(self):
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        before = self.session.public_view()
        for path, body in (("/api/generated/player-name", {"name": "  "}),
                            ("/api/generated/player-name", {"name": "x" * 41}),
                            ("/api/generated/encounter-name", {"name": "ok", "extra": 1}),
                            ("/api/generated/spot", {"operation": "spot"}),
                            ("/api/generated/advance", {"seconds": 1}),
                            ("/api/spot", {"operation": "ari_spots_bex"}),
                            ("/api/advance", {"seconds": 1})):
            status, _ = self.request(path, body)
            self.assertNotEqual(status, 200)
            self.assertEqual(self.session.public_view(), before)

    def test_generated_arena_is_active_and_legacy_activation_is_rejected_without_mutation(self):
        from activities import RunAction

        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player = candidate.participants[0].native.being
        before_history = dict(candidate.universe.event_history)
        before_view = self.session.public_view()
        before_revision = encounter._choice_book.revision
        before_counter = encounter._choice_book._counter
        rng_state = self.session._rng_cursor.state
        self.assertTrue(encounter.initiated)
        self.assertEqual(encounter.arena_activation.activation_kind, "generated_session_state")
        action = RunAction(candidate.universe, player.id, 0, 1, 0.1,
                          experience=0, id=encounter.id)
        with self.assertRaisesRegex(RuntimeError, "already activated"):
            encounter.activate_arena_for_player_action(
                player.id, action, rng_owner=self.session._rng_cursor)
        self.assertEqual(encounter.time, 0)
        self.assertEqual(candidate.universe.event_history, before_history)
        self.assertEqual(encounter.pending_action_list, [])
        self.assertEqual(encounter._choice_book._choices, {})
        self.assertEqual(encounter._choice_book._counter, before_counter)
        self.assertEqual(encounter._choice_book.revision, before_revision)
        self.assertEqual(self.session._rng_cursor.state, rng_state)
        self.assertEqual(self.session.public_view(), before_view)

    def test_generated_movement_plan_does_not_reactivate_or_schedule_an_action(self):
        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        before_choices = dict(encounter._choice_book._choices)
        rng_state = self.session._rng_cursor.state
        response = self.session.choose_destination({"column": 4, "row": 4,
            "rate": "walk", "facing_policy": "turn"})
        self.assertTrue(encounter.initiated)
        self.assertEqual(encounter.arena_activation.activation_kind, "generated_session_state")
        self.assertIsNone(encounter.arena_movement_activation)
        self.assertIsNone(encounter.initiation)
        self.assertEqual(encounter.time, 0)
        self.assertEqual(encounter.pending_action_list, [])
        self.assertEqual(encounter._choice_book._choices, before_choices)
        self.assertEqual(self.session._rng_cursor.state, rng_state)
        self.assertEqual(response["time_seconds"], 0)
        self.assertEqual(response["movement_plan"]["destination_cell"], {"column": 4, "row": 4})

    def test_generated_run_is_an_ordinary_action_after_time_zero_activation(self):
        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, hidden = candidate.participants
        start = player.native.being.get_position()
        activation = encounter.arena_activation
        self.assertEqual(activation.activation_kind, "generated_session_state")
        self.assertEqual(encounter.time, 0)
        self.assertEqual(encounter.pending_action_list, [])

        status, accepted = self.request("/api/generated/run", {})
        self.assertEqual(status, 200)
        self.assertEqual(accepted["time_seconds"], 0)
        self.assertTrue(accepted["advance_available"])
        self.assertEqual(encounter.progression_mode, "transactional")
        self.assertTrue(encounter.initiated)
        self.assertIs(encounter.arena_activation, activation)
        self.assertEqual(activation.activation_kind, "generated_session_state")
        self.assertIsNone(encounter.initiation)
        self.assertEqual(encounter.aware_beings(player.native.being.id), [hidden.native.being.id])
        encoded = json.dumps(accepted).lower()
        for forbidden in (hidden.native.being.id.lower(), "target_id", "source_record"):
            self.assertNotIn(forbidden, encoded)

        status, advanced = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200)
        self.assertEqual(advanced["time_seconds"], 1)
        self.assertEqual(advanced["player"]["position_meters"],
                         {"x": start.x, "y": start.y, "z": start.z})
        self.assertEqual(advanced["player_action"],
                         {"name": "Run", "status": "completed", "outcome": "no_movement",
                          "seconds_remaining": 0, "end_time": 1})
        self.assertEqual(encounter.time, 1)
        self.assertEqual(encounter.aware_beings(player.native.being.id), [hidden.native.being.id])
        self.assertNotIn(hidden.native.being.id, json.dumps(advanced))
        before = self.session.public_view()
        self.assertNotEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(self.session.public_view(), before)

    def test_destination_movement_activates_without_action_and_arrives_from_native_commits(self):
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, hidden = candidate.participants
        being = player.native.being
        being.set_hit_points(100)
        self.assertTrue(encounter.initiated)
        initial_activation = encounter.arena_activation
        self.assertEqual(initial_activation.activation_kind, "generated_session_state")
        start = being.get_position()
        layout = candidate.arena_map.layout
        addresses = [HexAddress(column, row)
                     for column in range(candidate.arena_map.width_cells)
                     for row in range(candidate.arena_map.height_cells)]
        from movement_intent import _movement_hexes
        origin = layout.cell_at_position(start)
        occupied = {layout.cell_at_position(part.native.being.get_position())
                    for part in candidate.participants if part.native.being.id != being.id}
        legal_destinations = []
        for address in addresses:
            if address == origin:
                continue
            target_position = layout.center_position(address, z=start.z)
            try:
                traversed = _movement_hexes(start, target_position, layout) - {origin}
            except ValueError:
                continue
            if not traversed.intersection(occupied):
                legal_destinations.append(address)
        target_address = max(legal_destinations, key=lambda address: math.dist(
            start.as_tuple(), layout.center_position(address, z=start.z).as_tuple()))
        target = layout.center_position(target_address, z=start.z)
        self.assertGreater(math.dist(start.as_tuple(), target.as_tuple()), 0)
        expected_facing = nearest_facing((target.x - start.x, target.y - start.y,
                                           target.z - start.z))
        before_history = dict(candidate.universe.event_history)
        before_choices = dict(encounter._choice_book._choices)
        before_awareness = (encounter.aware_beings(being.id),
                            encounter.aware_beings(hidden.native.being.id))
        before_rng = self.session._rng_cursor.state
        before_global_rng = random.getstate()

        status, selected = self.request("/api/generated/destination", {
            "column": target_address.column, "row": target_address.row,
            "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        self.assertEqual(encounter.time, 0)
        self.assertTrue(encounter.initiated)
        self.assertEqual(encounter.progression_mode, "transactional")
        self.assertIs(encounter.arena_activation, initial_activation)
        self.assertIsNone(encounter.arena_movement_activation)
        self.assertIsNone(encounter.initiation)
        self.assertEqual(candidate.universe.event_history, before_history)
        self.assertEqual(encounter._choice_book._choices, before_choices)
        self.assertEqual(before_awareness, (encounter.aware_beings(being.id),
                                           encounter.aware_beings(hidden.native.being.id)))
        self.assertTrue(selected["advance_available"])
        self.assertEqual(selected["movement_plan"]["rate"], "walk")
        self.assertNotIn(hidden.native.being.id, json.dumps(selected))

        committed = []
        while self.session.public_view()["movement_plan"] is not None:
            before = being.get_position()
            status, view = self.request("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200)
            after = being.get_position()
            committed.append(after)
            self.assertEqual(view["player"]["position_meters"],
                             {"x": after.x, "y": after.y, "z": after.z})
            self.assertGreater((after.x - before.x) ** 2 + (after.y - before.y) ** 2, 0)
            self.assertEqual(view["time_seconds"], encounter.time)
            self.assertNotIn(hidden.native.being.id, json.dumps(view))
            perceived_opponent = next(row for row in view["entities"]
                                      if row["category"] == "being")
            opponent_position = hidden.native.being.get_position()
            self.assertEqual(perceived_opponent["position_meters"], {
                "x": opponent_position.x, "y": opponent_position.y, "z": opponent_position.z})
            if len(committed) == 1:
                self.assertEqual(being.hex_facing, expected_facing)
        final = self.session.public_view()
        self.assertGreater(len(committed), 1)
        self.assertEqual(being.get_position(), target)
        committed_target = target
        self.assertEqual(final["player"]["position_meters"],
                         {"x": committed_target.x, "y": committed_target.y,
                          "z": committed_target.z})
        self.assertEqual(final["player"]["cell"], {
            "column": target_address.column, "row": target_address.row})
        self.assertEqual(final["movement_outcome"], "arrived")
        self.assertIsNone(final["movement_plan"])
        self.assertEqual(encounter.aware_beings(being.id), [hidden.native.being.id])
        self.assertEqual(encounter.aware_beings(hidden.native.being.id), [being.id])
        self.assertEqual(encounter._choice_book._choices, {})
        self.assertEqual(self.session._rng_cursor.state, before_rng)
        self.assertEqual(random.getstate(), before_global_rng)

    def test_destination_can_be_changed_or_stopped_at_a_committed_boundary(self):
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        being = candidate.participants[0].native.being
        being.set_hit_points(100)
        start = candidate.arena_map.layout.center_position(HexAddress(0, 0))
        being.set_position(start)
        being.set_hex_facing(0)
        self.request("/api/generated/destination", {
            "column": 4, "row": 4, "rate": "walk", "facing_policy": "maintain"})
        self.request("/api/generated/advance", {"seconds": 1})
        committed = being.get_position()
        status, changed = self.request("/api/generated/destination", {
            "column": 0, "row": 4, "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200)
        self.assertEqual(being.get_position(), committed)
        self.assertEqual(changed["movement_plan"]["destination_cell"], {"column": 0, "row": 4})
        self.assertEqual(changed["movement_plan"]["facing_policy"], "turn")
        self.assertEqual(changed["time_seconds"], 1)
        status, stopped = self.request("/api/generated/stop", {})
        self.assertEqual(status, 200)
        self.assertEqual(being.get_position(), committed)
        self.assertIsNone(stopped["movement_plan"])
        self.assertEqual(stopped["movement_outcome"], "stopped")
        before = self.session.public_view()
        self.assertNotEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.assertEqual(self.session.public_view(), before)

    def test_unknown_posture_movement_intent_is_refused_without_side_effects(self):
        self.request("/api/generated/generate", {
            "starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        being = candidate.participants[0].native.being
        being.set_posture(None)
        before_time = encounter.time
        before_rng = self.session._rng_cursor.state
        before_choices = dict(encounter._choice_book._choices)
        with self.assertRaises(ArenaBrowserRequestError):
            self.session.choose_destination({"column": 4, "row": 4,
                "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(encounter.time, before_time)
        self.assertEqual(self.session._rng_cursor.state, before_rng)
        self.assertEqual(encounter._choice_book._choices, before_choices)
        self.assertIsNone(encounter.arena_movement_activation)
        self.assertEqual(encounter.time, before_time)
        self.assertEqual(encounter._choice_book._choices, before_choices)
        self.assertEqual(self.session._rng_cursor.state, before_rng)

    def test_initial_passive_awareness_makes_spot_intent_unnecessary_without_geometry(self):
        self.session.generate({"starting_experience": "0", "width_cells": "5", "height_cells": "5"})
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, hidden = candidate.participants
        self.assertIsNone(player.native.being.geometry)
        self.assertIsNone(hidden.native.being.geometry)
        # Generated Arenas now begin natively active at time zero.
        self.assertTrue(encounter.initiated)
        self.assertEqual(encounter.progression_mode, "transactional")
        intent = accept_spot_attention(encounter, player.native.being.id)
        self.assertFalse(intent.accepted)
        self.assertEqual(intent.status, "not_accepted")
        self.assertEqual(encounter.aware_beings(player.native.being.id), [hidden.native.being.id])

    def test_generated_stun_program_survives_fresh_load_and_interrupts_later_action(self):
        from dataclasses import replace
        from action_evaluation import RandomDraw, _ProvisionalRandom
        from melee_combat import MeleeStrike
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261119,
            ground_loadout_profile=json.loads((ROOT / "tests/fixtures/arena/empty.json").read_text()))
        page = self.request("/")[1]
        self.assertIn('kind==="stun"&&a.motions?.length', page)
        self.assertIn('kind==="subdue"&&a.weapon_options?.length', page)
        self.assertEqual(self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})[0], 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        player.set_position(CartesianPosition(1.0, 1.0, 0))
        target.set_position(CartesianPosition(1.1, 1.0, 0))
        player.set_hex_facing(nearest_facing((target.get_position().x-player.get_position().x,
            target.get_position().y-player.get_position().y,0)))
        target.set_hex_facing(nearest_facing((player.get_position().x-target.get_position().x,
            player.get_position().y-target.get_position().y,0)))
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "unarmed combat", 5)
        player.set_skill_level(candidate.universe.get_skill_dictionary(), "stun", 1)
        player.current.tags["universe.stun_categories"] = {"humanoid": 2}
        target.current.tags["universe.stun_category"] = "humanoid"
        weapon_id = candidate.universe.make_weapon_for_being(target.id, "Dagger", "Scenario Dagger")
        candidate.universe.arm_being(target.id, weapon_id, "right hand")
        target.set_weapon_skill_level(candidate.universe.get_skill_dictionary(), "Dagger", 3)
        encounter.mark_aware(player.id, target.id)
        encounter.mark_aware(target.id, player.id)
        evidence = replace(player._arena_perception_ledger._current[target.id],
                           position=target.get_position())
        player._arena_perception_ledger._current[target.id] = evidence
        player._arena_perception_ledger._history = [evidence if row.entity_id == target.id else row
            for row in player._arena_perception_ledger._history]
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        incoming = MeleeStrike(encounter, target.id, player.id, weapon_id,
                               motion="swing", reach=2)
        encounter.schedule_action(incoming)
        target_handle = self.session._view_handles[target.id]
        inspected = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(inspected[0], 200)
        stun_row = next(row for row in inspected[1]["action_catalog"]["entries"]
                        if row["name"] == "Stun")
        self.assertEqual(stun_row["status"], "available", stun_row["reason"])
        status, accepted = self.request("/api/generated/action-program", {"components": [{
            "kind": "stun", "handle": target_handle, "body_region": "Arm",
            "motion": "thrust"}]})
        self.assertEqual(status, 200, accepted)
        stun_action_id = next(member.action.id
            for record in encounter._choice_book._choices.values()
            for member in record.members if member.action.event_type == "stun")
        pending = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 99)
        loaded = restored.load_encounter_bytes(pending)
        restored_encounter = restored.active_candidate.encounter
        stun_record = next(record for record in restored_encounter._choice_book._choices.values()
            if any(member.action.id == stun_action_id for member in record.members))
        self.assertEqual(stun_record.view.state, "accepted")
        self.assertTrue(any(component["name"] == "Stun"
                            for program in loaded["action_programs"]
                            for component in program["components"]))
        stun_action = next(member.action for member in stun_record.members
                           if member.action.id == stun_action_id)
        values = iter((19, 1, 1, 1))
        def roll(context, dice):
            value = next(values)
            context.trace.append(RandomDraw(context.action_id, dice,
                int(dice[2:].split("+")[0]), value))
            return value
        with patch.object(_ProvisionalRandom, "roll", roll):
            for _ in range(5):
                loaded = restored.advance_one_second()
                if incoming.id in restored.active_candidate.encounter.cancelled_action_list:
                    break
        restored_encounter = restored.active_candidate.encounter
        restored_world = restored.active_candidate.universe
        result_target = restored_world.get_object_by_id(target.id)
        self.assertEqual(stun_action.resolution.outcome, "stunned")
        self.assertIn(incoming.id, restored_encounter.cancelled_action_list)
        self.assertGreater(result_target.current.states.states["stunned_until"],
                           restored_encounter.time)
        committed = restored.save_encounter_bytes()
        second_process = GeneratedArenaSession(root_seed_factory=lambda: 100)
        second_process.load_encounter_bytes(committed)
        self.assertEqual(second_process.active_candidate.encounter.id, encounter.id)

    def test_generated_subdue_http_fresh_load_and_independent_condition(self):
        from dataclasses import replace
        from action_evaluation import RandomDraw, SubdualEffect, DamageEffect, _ProvisionalRandom
        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261120,
            ground_loadout_profile=json.loads((ROOT / "tests/fixtures/arena/empty.json").read_text()))
        self.assertEqual(self.request("/api/generated/generate", {
            "starting_experience": "1000", "width_cells": "5", "height_cells": "5",
            "equipment_mode": "unequipped", "opponent_strategy": "none",
            "size_categories": {"player": "medium", "opponent": "medium"}})[0], 200)
        candidate = self.session.active_candidate
        encounter = candidate.encounter
        player, target = (row.native.being for row in candidate.participants)
        player.set_position(CartesianPosition(1.0, 1.0, 0))
        target.set_position(CartesianPosition(1.1, 1.0, 0))
        player.set_hex_facing(nearest_facing((target.get_position().x-player.get_position().x,
            target.get_position().y-player.get_position().y,0)))
        target.set_hex_facing(nearest_facing((player.get_position().x-target.get_position().x,
            player.get_position().y-target.get_position().y,0)))
        target.current.hit_points = 1
        encounter.difficulty_class = 1
        player.set_weapon_skill_level(candidate.universe.get_skill_dictionary(), "Club", 3)
        club_id = candidate.universe.make_weapon_for_being(player.id, "Club", "Scenario Club")
        candidate.universe.arm_being(player.id, club_id, "right hand")
        encounter.mark_aware(player.id, target.id)
        encounter.mark_aware(target.id, player.id)
        evidence = replace(player._arena_perception_ledger._current[target.id],
                           position=target.get_position())
        player._arena_perception_ledger._current[target.id] = evidence
        player._arena_perception_ledger._history = [evidence if row.entity_id == target.id else row
            for row in player._arena_perception_ledger._history]
        self.assertEqual(self.request("/api/generated/run", {})[0], 200)
        self.assertEqual(self.request("/api/generated/advance", {"seconds": 1})[0], 200)
        self.session.public_view()
        target_handle = self.session._view_handles[target.id]
        weapon_handle = self.session._view_handles[club_id]
        inspected = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(inspected[0], 200)
        subdue_row = next(row for row in inspected[1]["action_catalog"]["entries"]
                          if row["name"] == "Subdue")
        self.assertEqual(subdue_row["status"], "available", subdue_row["reason"])
        self.assertIsNotNone(subdue_row["weapon_options"][0]["strategy_limits"]["pool"])
        status, accepted = self.request("/api/generated/action-program", {"components": [{
            "kind": "subdue", "handle": target_handle, "weapon_handle": weapon_handle,
            "motion": "swing", "strategy": {"attack": 1}}]})
        self.assertEqual(status, 200, accepted)
        action_id = next(member.action.id
            for record in encounter._choice_book._choices.values()
            for member in record.members if member.action.event_type == "subdue")
        pending = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 101)
        restored.load_encounter_bytes(pending)
        restored_encounter = restored.active_candidate.encounter
        record = next(record for record in restored_encounter._choice_book._choices.values()
            if any(member.action.id == action_id for member in record.members))
        self.assertEqual(record.view.state, "accepted")
        subdue = next(member.action for member in record.members if member.action.id == action_id)
        self.assertEqual(subdue.strategy.attack, 1)
        values = iter((10, 1))
        def roll(context, dice):
            value = next(values) if dice == "1d20" or dice.startswith("1d") else 1
            context.trace.append(RandomDraw(context.action_id, dice,
                int(dice[2:].split("+")[0]), value))
            return value
        with patch.object(_ProvisionalRandom, "roll", roll):
            for _ in range(8):
                view = restored.advance_one_second()
                if subdue.id in restored_encounter.finished_action_list:
                    break
        restored_world = restored.active_candidate.universe
        restored_target = restored_world.get_object_by_id(target.id)
        self.assertEqual(subdue.resolution.outcome, "normal")
        burden = next(effect.amount for effect in subdue.resolution.effects
                      if type(effect) is SubdualEffect)
        hp_damage = sum(effect.amount for effect in subdue.resolution.effects
            if type(effect) is DamageEffect and effect.component in ("body", "critical_bypass"))
        self.assertEqual(burden, 1)
        self.assertEqual(hp_damage, 0)
        self.assertEqual(restored_target.current.hit_points, 1)
        self.assertTrue(restored_target.current.states.states["subdual_unconscious"])
        restored_encounter.inspect_committed()
        saved_condition = restored.save_encounter_bytes()
        another = GeneratedArenaSession(root_seed_factory=lambda: 102)
        another.load_encounter_bytes(saved_condition)
        again = another.active_candidate.universe.get_object_by_id(target.id)
        self.assertEqual(again.current.hit_points, 1)
        self.assertEqual(again.current.states.states["subdual_damage"], 1)
        self.assertTrue(again.current.states.states["subdual_unconscious"])
        self.assertTrue(again.is_helpless())
        from action_evaluation import subdual_recovery_state
        recovery_anchor = again.current.states.states["subdual_recovery_anchor"]
        self.assertEqual(subdual_recovery_state(1, recovery_anchor,
                         recovery_anchor+3599), (1, recovery_anchor))
        self.assertEqual(subdual_recovery_state(1, recovery_anchor,
                         recovery_anchor+3600), (0, recovery_anchor+3600))

    def test_passive_refresh_accepts_supported_spherical_geometry(self):
        from spatial.geometry import Sphere
        self.session.generate({"starting_experience": "10000", "width_cells": "10", "height_cells": "5"})
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        other = candidate.participants[1].native.being
        initial_time = candidate.encounter.time
        initial_history = len(player._arena_perception_ledger._history)
        other.set_geometry(Sphere(.25))
        target = next(cell for cell in candidate.arena_map.layout.addresses()
                      if candidate.arena_map.layout.center_position(cell) != player.get_position())
        self.session.choose_destination({"column": target.column, "row": target.row,
                                         "rate": "walk", "facing_policy": "turn"})
        view = self.session.advance_one_second()
        self.assertEqual(candidate.encounter.time, initial_time + 1)
        self.assertEqual(view["time_seconds"], initial_time + 1)
        self.assertEqual(other.geometry, Sphere(.25))
        self.assertGreaterEqual(len(player._arena_perception_ledger._history), initial_history)

    def test_generated_arena_http_shoot_selector_uses_opaque_equipment_handles(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261120,
            default_equipment_mode="equipped")
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.session))
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def served(path, payload):
            request = Request(f"http://127.0.0.1:{server.server_port}{path}",
                data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
                method="POST")
            try:
                with urlopen(request, timeout=10) as response:
                    return response.status, json.loads(response.read())
            except HTTPError as response:
                return response.code, json.loads(response.read())

        status, view = served("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "5", "height_cells": "5",
            "root_seed": "20261120", "opponent_strategy": "none",
            "equipment_mode": "unequipped",
            "authored_scenario": "physical-archery-shortbow"})
        self.assertEqual(status, 200, view)
        candidate = self.session.active_candidate
        player = candidate.participants[0].native.being
        target = candidate.participants[1].native.being
        launcher_id = player.current.body_parts["right hand"]
        launcher = candidate.universe.get_object_by_id(launcher_id)
        ammunition_id = player.current.body_parts["left hand"]
        ammunition = candidate.universe.get_object_by_id(ammunition_id)

        self.session.public_view()
        status, readied = served("/api/generated/ready-preparation", {
            "handle": self.session._view_handles[launcher.id], "motion": "nock",
            "ammunition_handle": self.session._view_handles[ammunition_id]})
        self.assertEqual(status, 200, readied)
        for _ in range(2):
            advanced_nock = served("/api/generated/advance", {"seconds": 1})
            self.assertEqual(advanced_nock[0], 200, advanced_nock[1])
        # Accumulate legitimate target observations across committed rounds;
        # the later tracked action must consume only these actor-owned samples.
        for velocity in ((.5, 0.0, 0.0), (.25, 0.0, 0.0)):
            candidate.encounter.step(1, velocities={target.id: velocity})

        self.session.choose_delay({})
        observed_advance = served("/api/generated/advance", {"seconds": 1})
        self.assertEqual(observed_advance[0], 200, observed_advance[1])

        view = self.session.public_view()
        target_row = next(row for row in view["entities"]
            if row["category"] == "being" and row["present_state"] == "present")
        status, inspected = served("/api/generated/inspect",
            {"handle": target_row["handle"]})
        self.assertEqual(status, 200, inspected)
        shoot = next(row for row in inspected["action_catalog"]["entries"]
            if row["name"] == "Shoot at Object")
        self.assertEqual(shoot["status"], "available", shoot["reason"])
        option = shoot["shoot_options"][0]
        self.assertNotIn(launcher_id, json.dumps(inspected))
        self.assertNotIn(ammunition_id, json.dumps(inspected))

        status, accepted = served("/api/generated/action-program", {
            "components": [{"kind": "shoot", "handle": target_row["handle"],
                "launcher_handle": option["launcher_handle"],
                "ammunition_handle": option["ammunition_handle"]}]})
        self.assertEqual(status, 200, accepted)
        shoot_action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action).__name__ == "ShootAction"
            and member.action.instrument_id == ammunition_id)
        released = None
        for _ in range(shoot_action.end_time-candidate.encounter.time):
            released = served("/api/generated/advance", {"seconds": 1})
            self.assertEqual(released[0], 200, released[1])
        flight_rows = released[1]["projectiles"]
        self.assertEqual(len(flight_rows), 1)
        self.assertIsNotNone(flight_rows[0]["position_meters"])
        self.assertNotIn(ammunition_id, json.dumps(released[1]))
        self.assertEqual(flight_rows[0]["status"], "in_flight")
        tracked_flight = ammunition.__dict__["_projectile_flight"]
        self.assertEqual(tracked_flight.aim_mode, "tracked")
        self.assertEqual(len(tracked_flight.prediction_samples), 3)
        self.assertTrue(all(row[0] <= tracked_flight.release_time
                            for row in tracked_flight.prediction_samples))
        self.assertIsNone(tracked_flight.accuracy_total)
        self.assertIsNone(tracked_flight.accuracy_success)
        self.assertEqual(tracked_flight.accuracy_model, "rayleigh-d100-v1")
        arena_save = self.session.save_encounter_bytes()
        child = r'''import json,sys
from pathlib import Path
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession(root_seed_factory=lambda:9001)
view=s.load_encounter_bytes(Path(sys.argv[1]).read_bytes())
candidate=s.active_candidate
projectile=candidate.universe.get_object_by_id(sys.argv[2])
flight=projectile.__dict__['_projectile_flight']
before=flight.position_at(candidate.encounter.time).as_tuple()
view=s.advance_one_second()
flight=projectile.__dict__['_projectile_flight']
print(json.dumps({'time':candidate.encounter.time,'aim_mode':flight.aim_mode,
 'samples':len(flight.prediction_samples),'before':before,
 'after':flight.position_at(candidate.encounter.time).as_tuple(),
 'status':view['projectiles'][0]['status']}))'''
        with tempfile.TemporaryDirectory(prefix="arena-shoot-fresh-process-") as directory:
            save_path = Path(directory) / "tracked-shoot.native.json"
            save_path.write_bytes(arena_save)
            process = subprocess.run([sys.executable, "-B", "-c", child,
                str(save_path), ammunition_id], cwd=ROOT,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                    PYTHONPATH=os.pathsep.join((str(ROOT.parent / "npc-generator"), str(ROOT / "src"),
                                                str(ROOT / "examples")))),
                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(process.returncode, 0, process.stderr)
        fresh = json.loads(process.stdout)
        self.assertEqual(fresh["aim_mode"], "tracked")
        self.assertEqual(fresh["samples"], 3)
        self.assertNotEqual(fresh["before"], fresh["after"])
        restored = GeneratedArenaSession(root_seed_factory=lambda: 7)
        loaded = restored.load_encounter_bytes(arena_save)
        self.assertEqual(len(loaded["projectiles"]), 1)
        self.assertEqual(loaded["projectiles"][0]["status"], flight_rows[0]["status"])
        self.assertEqual(loaded["projectiles"][0]["position_meters"],
                         flight_rows[0]["position_meters"])
        restored_missile = restored.active_candidate.universe.get_object_by_id(ammunition_id)
        restored_tracked_flight = restored_missile.__dict__["_projectile_flight"]
        self.assertEqual(restored_tracked_flight.prediction_samples,
                         tracked_flight.prediction_samples)
        self.assertEqual(restored_tracked_flight.aim_position,
                         tracked_flight.aim_position)
        continued, restored_continued = released[1], loaded
        for _ in range(20):
            if continued["projectiles"][0]["status"] != "in_flight":
                break
            continued = self.session.advance_one_second()
            restored_continued = restored.advance_one_second()
            self.assertEqual(continued["projectiles"][0]["status"],
                             restored_continued["projectiles"][0]["status"])
            self.assertEqual(continued["projectiles"][0]["outcome"],
                             restored_continued["projectiles"][0]["outcome"])
        terminal_status = continued["projectiles"][0]["status"]
        terminal_outcome = continued["projectiles"][0]["outcome"]
        # An accurately simulated tracked miss remains a physical in-flight
        # projectile when this ordinary generated Arena has no authored floor
        # geometry; it is not rewritten to an abstract landed hit.
        self.assertIn((terminal_status, terminal_outcome), (
            ("landed", "hit"), ("in_flight", "accurate_no_contact"),
            ("in_flight", "location_reached")))
        self.assertEqual(continued["projectiles"][0]["position_meters"],
                         restored_continued["projectiles"][0]["position_meters"])
        terminal_restore = GeneratedArenaSession(root_seed_factory=lambda: 8)
        terminal_view = terminal_restore.load_encounter_bytes(
            self.session.save_encounter_bytes())
        self.assertEqual(terminal_view["projectiles"][0]["status"], terminal_status)
        self.assertEqual(terminal_view["projectiles"][0]["outcome"], terminal_outcome)
        from examples.arena_web import _GENERATED_PAGE
        self.assertIn("Shoot at Object", _GENERATED_PAGE)
        self.assertIn("shoot_options?.length", _GENERATED_PAGE)
        self.assertIn("Fixed location", _GENERATED_PAGE)
        fresh_view = self.session.public_view()
        fixed_ammunition_id = next(row.native_object_id for row in candidate.ground_objects
            if candidate.universe.get_object_by_id(row.native_object_id).current.obj_type == "Arrow (war)")
        fixed_handle = self.session._view_handles[fixed_ammunition_id]
        fixed_row = next(item for item in fresh_view["entities"]
                         if item["handle"] == fixed_handle)
        status, moving_to_ammunition = served("/api/generated/destination", {
            "column": fixed_row["cell"]["column"], "row": fixed_row["cell"]["row"],
            "rate": "walk", "facing_policy": "turn"})
        self.assertEqual(status, 200, moving_to_ammunition)
        for _ in range(20):
            if moving_to_ammunition["movement_plan"] is None:
                break
            status, moving_to_ammunition = served("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, moving_to_ammunition)
        self.assertIsNone(moving_to_ammunition["movement_plan"])
        status, selected_arrow = served("/api/generated/inspect", {"handle": fixed_row["handle"]})
        self.assertEqual(status, 200, selected_arrow)
        status, pickup_arrow = served("/api/generated/pickup", {"handle": fixed_row["handle"]})
        self.assertEqual(status, 200, pickup_arrow)
        status, picked_arrow = served("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, picked_arrow)
        fixed_inventory_row = next(item for item in picked_arrow["character"]["inventory"]["items"]
            if item["type"] == "Arrow (war)")
        fixed_ammunition_id = next(identity for identity, handle
            in self.session._view_handles.items() if handle == fixed_inventory_row["handle"])
        fixed_ammunition = candidate.universe.get_object_by_id(fixed_ammunition_id)
        status, fixed_nock = served("/api/generated/ready-preparation", {
            "handle": option["launcher_handle"], "motion": "nock",
            "ammunition_handle": fixed_inventory_row["handle"]})
        self.assertEqual(status, 200, fixed_nock)
        for _ in range(2):
            status, nock_advanced = served("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, nock_advanced)
        player_position = player.get_position()
        status, fixed_action = served("/api/generated/action-program", {
            "components": [{"kind": "shoot", "handle": None,
                "aim_mode": "fixed",
                "aim_position": [player_position.x + 10, player_position.y,
                                 player_position.z + 1],
                "aim_radius_m": .5,
                "launcher_handle": option["launcher_handle"],
                "ammunition_handle": fixed_inventory_row["handle"]}]})
        self.assertEqual(status, 200, fixed_action)
        fixed_shoot_action = next(member.action
            for record in candidate.encounter._choice_book._choices.values()
            for member in record.members
            if type(member.action).__name__ == "ShootAction"
            and member.action.instrument_id == fixed_ammunition_id)
        for _ in range(fixed_shoot_action.end_time-candidate.encounter.time):
            status, fixed_advanced = served("/api/generated/advance", {"seconds": 1})
            self.assertEqual(status, 200, fixed_advanced)
        fixed_flight = fixed_ammunition.__dict__["_projectile_flight"]
        self.assertEqual(fixed_flight.aim_mode, "fixed")
        self.assertIsNone(fixed_flight.target_id)

    def test_additional_carried_weapon_draw_use_drop_and_pending_save_load(self):
        """An explicitly authored second sheath uses ordinary Draw and keeps identity."""
        from arena_browser_session import GeneratedArenaSession
        from arena_perception import ArenaPerceptionEvidence, initialize_arena_perception
        from weapon import WeaponInstance, author_worn_sheath_draw_location
        from melee_combat import MeleeStrike
        from spatial.geometry import Sphere

        self.session = GeneratedArenaSession(root_seed_factory=lambda: 20261205,
            default_equipment_mode="equipped")
        status, generated = self.request("/api/generated/generate", {
            "starting_experience": "10000", "width_cells": "10", "height_cells": "5",
            "opponent_strategy": "none"})
        self.assertEqual(status, 200, generated)
        candidate = self.session.active_candidate
        player, opponent = (row.native.being for row in candidate.participants)
        original_weapon_id = player.current.body_parts["right hand"]
        self.assertIsNotNone(original_weapon_id)
        self.assertIsNone(player.current.body_parts["left hand"])

        # This separately identified Arena test fixture is not NPC Generator
        # output. Its only added facts are a native second Dagger, player-owned
        # custody, and explicit worn-sheath provenance for the adopted Draw.
        secondary_id = candidate.encounter.make_weapon("Dagger", "Secondary Dagger")
        secondary = candidate.universe.get_object_by_id(secondary_id)
        self.assertIs(type(secondary), WeaponInstance)
        player.possessions.append(secondary_id)
        secondary.parent_container_id = player.id
        author_worn_sheath_draw_location(secondary, player.id)
        secondary.current.tags["universe.arena_test_fixture"] = {
            "fixture": "two-carried-weapons-draw.v1", "owner_id": player.id}
        layout = candidate.arena_map.layout
        from arena_hex_map import HexAddress
        player.set_geometry(Sphere(.25))
        opponent.set_geometry(Sphere(.25))
        player.set_position(layout.center_position(HexAddress(2, 2)))
        opponent.set_position(layout.center_position(HexAddress(3, 2)))
        initialize_arena_perception(candidate.encounter)
        ledger = player._arena_perception_ledger
        evidence = ArenaPerceptionEvidence(player.id, secondary_id, "object",
            secondary.name, "Dagger", None, "carried", 0, 0.0,
            owner_id=player.id, equipment_status="carried")
        ledger._current[secondary_id] = evidence
        ledger._history.append(evidence)
        candidate.encounter.awareness[player.id].add(secondary_id)
        self.session.public_view()
        secondary_handle = self.session._view_handles[secondary_id]
        target_handle = self.session._view_handles[opponent.id]

        status, inspected = self.request("/api/generated/inspect", {"handle": secondary_handle})
        self.assertEqual(status, 200, inspected)
        draw = next(row for row in inspected["action_catalog"]["entries"]
                    if row["name"] == "Draw")
        self.assertEqual(draw["status"], "available", draw["reason"])
        self.assertEqual(draw["hands"], ["left hand"])
        status, selected = self.request("/api/generated/ready-weapon", {
            "handle": secondary_handle, "hand": "left hand"})
        self.assertEqual(status, 200, selected)
        status, pending = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, pending)
        self.assertEqual(player.current.body_parts["left hand"], None)
        pending_bytes = self.session.save_encounter_bytes()
        restored = GeneratedArenaSession(root_seed_factory=lambda: 1)
        restored.load_encounter_bytes(pending_bytes)
        restored_player = restored.active_candidate.participants[0].native.being
        self.assertIn(secondary_id, restored_player.possessions)
        self.assertEqual(restored.active_candidate.universe.get_object_by_id(
            secondary_id).parent_container_id, player.id)
        original_done = self.request("/api/generated/advance", {"seconds": 1})
        restored_done = restored.advance_one_second()
        self.assertEqual(original_done[0], 200)
        self.assertEqual(original_done[1]["time_seconds"], restored_done["time_seconds"])
        self.assertEqual(player.current.body_parts["left hand"], secondary_id)
        self.assertEqual(restored_player.current.body_parts["left hand"], secondary_id)
        self.assertEqual(player.current.body_parts["right hand"], original_weapon_id)

        status, target_view = self.request("/api/generated/inspect", {"handle": target_handle})
        self.assertEqual(status, 200, target_view)
        swing = next(row for row in target_view["action_catalog"]["entries"]
                     if row["action_id"] == "swing-at-being")
        selected_weapon = next(row for row in swing["weapon_options"]
                               if row["handle"] == secondary_handle)
        self.assertEqual(selected_weapon["type"], "Dagger")
        status, accepted = self.request("/api/generated/action-program", {
            "components": [{"kind": "melee", "handle": target_handle,
                            "motion": "swing", "weapon_handle": secondary_handle}]})
        self.assertEqual(status, 200, accepted)
        strike = next(member.action for record in candidate.encounter._choice_book._choices.values()
                      for member in record.members if type(member.action) is MeleeStrike)
        self.assertEqual(strike.instrument_id, secondary_id)
        before_use_save = self.session.save_encounter_bytes()
        restored_use = GeneratedArenaSession(root_seed_factory=lambda: 2)
        restored_use.load_encounter_bytes(before_use_save)
        restored_strike = next(member.action
            for choice in restored_use.active_candidate.encounter._choice_book._choices.values()
            for member in choice.members if type(member.action) is MeleeStrike
            and member.action.id == strike.id)
        self.assertEqual(restored_strike.instrument_id, secondary_id)
        while candidate.encounter.time < strike.end_time:
            live = self.request("/api/generated/advance", {"seconds": 1})
            resumed = restored_use.advance_one_second()
            self.assertEqual(live[0], 200, live[1])
            self.assertEqual(live[1]["time_seconds"], resumed["time_seconds"])
        self.assertEqual(strike.resolution.outcome, restored_strike.resolution.outcome)

        # Release the original Dagger to make one native hand available, then
        # transfer the same secondary identity by the ordinary one-second
        # Regrip Action and restore it while pending.
        original_handle = self.session._view_handles[original_weapon_id]
        status, released_original = self.request("/api/generated/drop",
            {"handle": original_handle})
        self.assertEqual(status, 200, released_original)
        status, released = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, released)
        self.assertNotIn(original_weapon_id, player.possessions)
        status, inspected_secondary = self.request("/api/generated/inspect",
            {"handle": secondary_handle})
        self.assertEqual(status, 200, inspected_secondary)
        regrip = next(row for row in inspected_secondary["action_catalog"]["entries"]
                      if row["name"] == "Regrip")
        self.assertEqual(regrip["status"], "available", regrip["reason"])
        self.assertEqual(regrip["hands"], ["right hand"])
        status, selected_regrip = self.request("/api/generated/regrip", {
            "handle": secondary_handle, "hand": "right hand"})
        self.assertEqual(status, 200, selected_regrip)
        pending_regrip = self.session.save_encounter_bytes()
        restored_regrip = GeneratedArenaSession(root_seed_factory=lambda: 3)
        restored_regrip.load_encounter_bytes(pending_regrip)
        restored_regrip_action = next(member.action
            for choice in restored_regrip.active_candidate.encounter._choice_book._choices.values()
            for member in choice.members
            if getattr(member.action, "event_type", None) == "regrip object")
        self.assertEqual(restored_regrip_action.target_id, secondary_id)
        live_regrip = self.request("/api/generated/advance", {"seconds": 1})
        restored_regrip_tick = restored_regrip.advance_one_second()
        self.assertEqual(live_regrip[0], 200, live_regrip[1])
        self.assertEqual(live_regrip[1]["time_seconds"],
                         restored_regrip_tick["time_seconds"])
        restored_regrip_player = restored_regrip.active_candidate.participants[0].native.being
        self.assertEqual(player.current.body_parts["right hand"], secondary_id)
        self.assertEqual(restored_regrip_player.current.body_parts["right hand"], secondary_id)

        status, dropped = self.request("/api/generated/drop", {"handle": secondary_handle})
        self.assertEqual(status, 200, dropped)
        status, settled = self.request("/api/generated/advance", {"seconds": 1})
        self.assertEqual(status, 200, settled)
        self.assertNotIn(secondary_id, player.possessions)
        self.assertIsNone(secondary.parent_container_id)
        self.assertEqual(secondary.get_position(), player.get_position())
        self.assertEqual(candidate.universe.get_object_by_id(secondary_id).id, secondary_id)


if __name__ == "__main__":
    unittest.main()
