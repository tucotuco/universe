"""Focused tests for owner-authorized PT-058–PT-068 behavior."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "examples")]


class TestArenaTacticalInteractionFeedback(unittest.TestCase):
    def test_designation_timeline_preserves_old_evidence_and_supports_reset(self):
        from arena_browser_session import GeneratedArenaSession
        session = GeneratedArenaSession()
        session._display_name_history = {
            "being-1": [(0.0, "Known original"), (5.000000000000001, "My designation"),
                        (9.000000000000002, None)]}
        self.assertEqual(session._display_name_at("being-1", 5.0, "Native name"),
                         "Known original")
        self.assertEqual(session._display_name_at("being-1", 8.0, "Native name"),
                         "My designation")
        self.assertEqual(session._display_name_at("being-1", 10.0, "Native name"),
                         "Native name")
        self.assertEqual(session._display_name_at("observer-2", 10.0, "Other observer"),
                         "Other observer")

    def test_arena_save_format_is_strict_current_schema(self):
        from arena_persistence import SCHEMA
        self.assertEqual(SCHEMA, "universe.generated-arena-save/14")

    def test_native_timing_metadata_uses_strategy_rule_and_duration_floor(self):
        from arena_browser_session import _strategy_preview_limits
        from strategy import Strategy
        limits = {"pool": 12, "attack": 12, "defense": 12, "timing": 12,
                  "extra_damage": 12, "attack_base_level": 1,
                  "defense_base_level": 0}
        preview = _strategy_preview_limits(limits, 3)
        for option in preview["timing_options"]:
            expected = max(1, 3 - Strategy(timing=option["points"]).timing_adjustment())
            self.assertEqual(option["duration_seconds"], expected)
            self.assertEqual(option["seconds_saved"], 3 - expected)
        self.assertEqual(preview["timing_options"][-1]["duration_seconds"], 1)

    def test_initial_equipment_materializer_excludes_surplus_unworn_armor(self):
        # Exercise the production Universe-owned kit against a current API
        # Being; the previous fixture injected a Generator-owned surplus row
        # into an input format which strictly permits exactly two kit units.
        from arena_browser_session import GeneratedArenaSession
        from arena_initial_equipment import build_arena_ready_inputs, _equipment_objects
        session = GeneratedArenaSession(root_seed_factory=lambda: 841122)
        session.generate({"starting_experience": "10000", "width_cells": "5",
                          "height_cells": "5", "opponent_strategy": "none"})
        candidate = session.active_candidate
        for participant in candidate.participants:
            native = participant.native
            ready = build_arena_ready_inputs(native, candidate.universe,
                                             equipment_seed=native.generator_run["request"]["seed"])
            self.assertEqual(len(ready["specification"]["equipment"]["units"]), 2)
            self.assertEqual(sum(row["category"] == "armor" and
                                 row["placement"]["kind"] == "worn"
                                 for row in ready["specification"]["equipment"]["units"]), 1)
            objects, identities = _equipment_objects(native, candidate.universe, ready)
            self.assertEqual(len(objects), 2)
            self.assertEqual(len(identities), 2)
            self.assertFalse(any(row["category"] == "armor" and
                                 row["placement"]["kind"] != "worn"
                                 for row, _ in objects))

    def test_map_information_control_is_accessible_and_outside_hex_surface(self):
        from examples.arena_web import _GENERATED_PAGE
        map_start = _GENERATED_PAGE.index('<div class="map-wrap">')
        canvas_start = _GENERATED_PAGE.index('<canvas id="map"', map_start)
        canvas_end = _GENERATED_PAGE.index('</canvas>', canvas_start) + len('</canvas>')
        info_start = _GENERATED_PAGE.index('<details id="mapInfo">', canvas_end)
        self.assertLess(canvas_start, canvas_end)
        self.assertIn('aria-label="Map information and legend"',
                      _GENERATED_PAGE[info_start:info_start + 220])
        self.assertIn('<summary aria-label="Map information and legend"',
                      _GENERATED_PAGE[info_start:info_start + 220])
        self.assertIn("mapInfo.addEventListener('pointerenter'", _GENERATED_PAGE)
        self.assertIn("mapInfo.addEventListener('pointerleave'", _GENERATED_PAGE)
        self.assertIn("mapInfo.addEventListener('focusin'", _GENERATED_PAGE)
        self.assertIn("mapInfo.addEventListener('focusout'", _GENERATED_PAGE)

    def test_unnamed_designation_editor_starts_empty_without_changing_object_name(self):
        from examples.arena_web import _GENERATED_PAGE
        self.assertIn("input.value=e.designation_state==='unnamed'?'':e.name",
                      _GENERATED_PAGE)


if __name__ == "__main__":
    unittest.main()
