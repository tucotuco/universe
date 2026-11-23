"""Native one-second voluntary Drop integration through generated Arena."""
import sys
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
sys.path.insert(0, str(ROOT / "src"))

from arena_browser_session import GeneratedArenaSession, ArenaBrowserRequestError
from arena_hex_map import HexAddress

CHILD_ENV = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (
    str(ROOT / "src"), str(ROOT / "examples"), os.environ.get("PYTHONPATH")))))

GENERATE = {"starting_experience": "10000", "width_cells": "10", "height_cells": "5"}
DAGGER = [{"source_item_id": "arena-test-drop:dagger", "category": "weapon",
           "native_type_key": "Dagger", "quantity": 1, "ordinary": True,
           "magical": False, "mechanics": None, "origin": "drop-test.v1"}]


class TestArenaVoluntaryDrop(unittest.TestCase):
    def test_held_weapon_drops_same_identity_to_committed_position(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261123,
                                        ground_item_descriptions=DAGGER)
        session.generate(GENERATE)
        candidate = session.active_candidate
        player = candidate.participants[0].native.being
        placement = candidate.ground_objects[0]
        item = candidate.universe.get_object_by_id(placement.native_object_id)
        player.current.body_parts["right hand"] = None
        target = HexAddress(placement.column, placement.row)
        if candidate.arena_map.layout.cell_at_position(player.get_position()) != target:
            session.choose_destination({"column": target.column, "row": target.row,
                "rate": "sprint", "facing_policy": "turn"})
            while session.public_view()["movement_plan"] is not None:
                session.advance_one_second()
        visible = next(row for row in session.public_view()["entities"]
            if row["handle"] == session._view_handles[item.id])
        session.choose_pickup({"handle": visible["handle"]})
        session.advance_one_second()
        self.assertEqual(player.weapons.count(item.id), 1)
        held = next(row for row in session.public_view()["entities"] if row["handle"] == visible["handle"])
        session.choose_drop({"handle": held["handle"]})
        pending = session.save_encounter_bytes()
        action = next(member.action for choice in candidate.encounter._choice_book._choices.values()
                      for member in choice.members
                      if getattr(member.action, "event_type", None) == "drop object"
                      and getattr(member.action, "target_id", None) == item.id)
        self.assertIn(item.id, player.current.body_parts.values())
        script = """import sys
from arena_browser_session import GeneratedArenaSession
s=GeneratedArenaSession();s.load_encounter_bytes(sys.stdin.buffer.read())
c=s.active_candidate;p=c.participants[0].native.being;o=c.universe.get_object_by_id(sys.argv[1])
hand=next(k for k,v in p.current.body_parts.items() if v==o.id)
assert any(m.action.id==sys.argv[2] for r in c.encounter._choice_book._choices.values() for m in r.members)
s.advance_one_second();c=s.active_candidate;p=c.participants[0].native.being;o=c.universe.get_object_by_id(sys.argv[1])
assert o.id not in p.current.body_parts.values() and o.id not in p.weapons and o.id not in p.possessions
assert o.parent_container_id is None and o.get_position()==p.get_position()
assert any(row['present_state']=='ground' and row['handle']==s._view_handles[o.id]
    for row in s.public_view()['entities'])
print('restored-pending-drop-committed')"""
        restored = subprocess.run([sys.executable, "-B", "-c", script, item.id, action.id,
            visible["handle"]],
            input=pending, cwd=ROOT, capture_output=True, env=CHILD_ENV,
            check=False, timeout=60)
        self.assertEqual(restored.returncode, 0, restored.stderr.decode("utf-8", "replace"))
        self.assertEqual(restored.stdout.decode().strip(), "restored-pending-drop-committed")
        self.assertTrue(pending)

    def test_drop_refuses_an_observer_valid_but_unheld_object(self):
        session = GeneratedArenaSession(root_seed_factory=lambda: 20261124,
                                        ground_item_descriptions=DAGGER)
        session.generate(GENERATE)
        visible = next(row for row in session.public_view()["entities"]
            if row["category"] == "object" and row["present_state"] == "ground")
        with self.assertRaises(ArenaBrowserRequestError):
            session.choose_drop({"handle": visible["handle"]})


if __name__ == "__main__":
    unittest.main()
