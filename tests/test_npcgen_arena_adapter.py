"""Universe ingestion of the current public NPC Generator record API."""

import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from library import Library
from npcgen import api
from npcgen_arena_adapter import (
    ArenaNPCRefusal, generate_npcgen_arena_being, validate_npcgen_invocation,
    validate_npcgen_source_record,
)
from universe import Universe


def _world():
    return Universe("current npcgen adapter test", library=Library(config_dir=str(ROOT / "src/config")))


class TestNpcgenArenaAdapter(unittest.TestCase):
    def test_current_canonical_record_and_separate_universe_invocation(self):
        world = _world()
        result = generate_npcgen_arena_being(world, seed=1, starting_experience=0)
        record = json.loads(result.source_record_bytes)
        self.assertEqual(record["format"], "npcgen-npc")
        self.assertEqual(record["schema_version"], 6)
        self.assertNotIn("seed", record)
        self.assertNotIn("generation", record)
        self.assertEqual(api.export_record(api.generate(seed=1, starting_experience=0)), record)
        self.assertEqual(result.source_sha256,
                         hashlib.sha256(result.source_record_bytes).hexdigest())
        self.assertEqual(result.generator_run["api"], "npcgen.api.generate")
        self.assertEqual(result.generator_run["request"], {
            "seed": 1, "class_index": None, "starting_experience": 0})
        self.assertEqual(result.generator_run["result_seed"], 1)
        self.assertNotIn("generation", record)
        self.assertEqual(result.generator_context["format"], "universe-observed-npcgen-runtime")
        self.assertEqual(result.generator_run["source_record_sha256"], result.source_sha256)
        self.assertTrue(validate_npcgen_invocation(
            result.generator_context, result.generator_run, result.source_record_bytes, 0))
        self.assertEqual(validate_npcgen_source_record(result.source_record_bytes), record)
        self.assertIs(world.get_object_by_id(result.being.id), result.being)

    def test_generated_facts_are_preserved_and_unknown_skills_are_not_called_empty(self):
        result = generate_npcgen_arena_being(_world(), seed=1, starting_experience=12000)
        record = json.loads(result.source_record_bytes)
        profile = result.being._arena_initial_profile
        self.assertEqual(profile["age_minutes"], record["age_minutes"])
        self.assertEqual(profile["race"], record["identity"]["race"])
        self.assertEqual(profile["subrace"], record["identity"]["subrace"])
        self.assertEqual(profile["height_inches"], record["physical"]["height_inches"])
        self.assertEqual(profile["weight_pounds"], record["physical"]["weight_pounds"])
        self.assertEqual(profile["generated_possessions"], record["possessions"])
        self.assertEqual(sum(row["experience"] for row in record["classes"]), 12000)
        self.assertEqual(profile["initial_skills"]["status"],
                         "unresolved" if record["skills"] is None else "resolved")
        if record["skills"] is None:
            self.assertEqual(profile["initial_skills"]["ordinary"], ())
            self.assertEqual(profile["initial_skills"]["weapons"], ())

    def test_same_generator_inputs_reproduce_source_record_but_native_ids_remain_distinct(self):
        world = _world()
        first = generate_npcgen_arena_being(world, seed=25, starting_experience=1000)
        second = generate_npcgen_arena_being(world, seed=25, starting_experience=1000)
        self.assertEqual(first.source_record_bytes, second.source_record_bytes)
        self.assertEqual(first.generator_run, second.generator_run)
        self.assertNotEqual(first.being.id, second.being.id)
        self.assertIsNot(first.being.original, second.being.original)

    def test_record_schema_and_universe_skill_mapping_fail_closed(self):
        world = _world()
        before = set(world.object_registry.object_instances)
        original = api.export_record

        def unsupported_skill(npc):
            record = original(npc)
            record["skills"] = {"skills": {"not a native skill": 2}, "weapon_skills": {}}
            return record

        with patch("npcgen.api.export_record", side_effect=unsupported_skill):
            with self.assertRaises(ArenaNPCRefusal) as raised:
                generate_npcgen_arena_being(world, seed=1, starting_experience=0)
        self.assertEqual(raised.exception.code, "generator_export_mismatch")
        self.assertEqual(set(world.object_registry.object_instances), before)

        with patch("npcgen.api.export_record", return_value={"format": "npcgen-npc", "schema_version": 5}):
            with self.assertRaises(ArenaNPCRefusal) as raised:
                generate_npcgen_arena_being(world, seed=1, starting_experience=0)
        self.assertEqual(raised.exception.code, "generator_export_mismatch")

    def test_invalid_request_and_runtime_context_refuse_without_registration(self):
        world = _world()
        before = set(world.object_registry.object_instances)
        for kwargs in ({"seed": True, "starting_experience": 0},
                       {"seed": 1, "starting_experience": 1.0},
                       {"seed": -1, "starting_experience": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ArenaNPCRefusal) as raised:
                generate_npcgen_arena_being(world, **kwargs)
            self.assertEqual(raised.exception.code, "invalid_request")
        with self.assertRaises(ArenaNPCRefusal) as raised:
            from npcgen_arena_adapter import prepare_npcgen_arena_being, npcgen_runtime_context
            _, context = npcgen_runtime_context()
            prepare_npcgen_arena_being(world, seed=1, starting_experience=0,
                                       runtime_context={**context, "package_version": "retired"})
        self.assertEqual(raised.exception.code, "npcgen_runtime_context_mismatch")
        self.assertEqual(set(world.object_registry.object_instances), before)


if __name__ == "__main__":
    unittest.main()
