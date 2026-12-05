"""Ingest current public NPC Generator records into Universe Beings.

The Generator owns generated facts and its canonical ``npcgen-npc`` record.
Universe owns Arena invocation receipts, native template mapping and initial
equipment realization.  Arena metadata is never written into the Generator
record or presented as if the Generator had produced it.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import tempfile
from pathlib import Path

from abilities import Abilities
from being import BeingDefinition, BeingInstance
from skill import Skills
from universe import Universe


_ABILITY_ORDER = ("Str", "Int", "Wis", "Dex", "Con", "Cha")
_MOVEMENT_RACE_CATEGORIES = frozenset((
    "human", "elf", "half-elf", "half-orc", "dwarf", "gnome", "halfling"))
_ABILITY_KEYWORDS = {
    "Str": "strength", "Int": "intelligence", "Wis": "wisdom",
    "Dex": "dexterity", "Con": "constitution", "Cha": "charisma",
}
_AGE_MINUTES_PER_YEAR = 365 * 24 * 60


class ArenaNPCRefusal(ValueError):
    """Structured, fail-closed refusal before a candidate Being is registered."""

    def __init__(self, code: str, message: str, *, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(f"{code}: {message}")

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "details": dict(self.details)}


@dataclass(frozen=True)
class ArenaNativeBeing:
    """Native Being plus immutable Generator facts and Universe call receipt."""

    being: BeingInstance
    source_record_bytes: bytes
    source_sha256: str
    generator_context: dict
    generator_run: dict


def _refuse(code: str, message: str, **details):
    raise ArenaNPCRefusal(code, message, details=details)


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _rules_json_value(value):
    if type(value) is dict:
        return {key: _rules_json_value(row) for key, row in sorted(value.items())}
    if type(value) in (list, tuple):
        return [_rules_json_value(row) for row in value]
    if type(value) in (set, frozenset):
        rows = [_rules_json_value(row) for row in value]
        return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, separators=(",", ":")))
    return value


def npcgen_runtime_context(api=None) -> tuple[object, dict]:
    """Return current public API and a Universe-observed runtime description.

    This is not an ``engine_identity`` claimed by npcgen. It records the public
    package version and configuration that Universe observed before calling it.
    """
    try:
        import npcgen
        from npcgen import api as public_api
    except ImportError as exc:
        _refuse("npcgen_unavailable", "install the npcgen package before Arena initialization",
                error=str(exc))
    api = public_api if api is None else api
    if (not callable(getattr(api, "generate", None))
            or not callable(getattr(api, "export_record", None))
            or not callable(getattr(api, "export_json", None))
            or not callable(getattr(api, "default_rules", None))):
        _refuse("npcgen_public_api_unavailable",
                "installed npcgen package lacks its current public generation and record APIs")
    package_version = getattr(npcgen, "__version__", None)
    if type(package_version) is not str or not package_version.strip():
        _refuse("npcgen_version_unavailable", "npcgen package does not publish its source version")
    try:
        rules = api.default_rules()
        raw_rules = rules.raw
        rules_digest = "sha256:" + hashlib.sha256(_canonical(_rules_json_value(raw_rules))).hexdigest()
    except Exception as exc:
        _refuse("npcgen_rules_unavailable", "could not inspect current public npcgen rules",
                error=type(exc).__name__, reason=str(exc)[:256])
    return api, {
        "format": "universe-observed-npcgen-runtime",
        "schema_version": 1,
        "package": "npcgen",
        "package_version": package_version,
        "rules_sha256": rules_digest,
    }


def _rank_entries(value, field):
    if type(value) is not dict:
        _refuse("invalid_generator_record", f"{field} must be an object")
    result = []
    for name, level in sorted(value.items()):
        if (type(name) is not str or not name.strip()
                or type(level) not in (int, float) or not math.isfinite(level) or level < 0):
            _refuse("invalid_generator_record", f"{field} contains an invalid skill rank", skill=name)
        result.append((name, level))
    return tuple(result)


def _current_source_record(api, npc) -> tuple[dict, bytes]:
    try:
        record = api.export_record(npc)
        record_bytes = api.export_json(npc).encode("utf-8")
        parsed = json.loads(record_bytes, parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError(f"non-finite value {value}")))
    except Exception as exc:
        _refuse("generator_export_refused", "current npcgen public export failed",
                error=type(exc).__name__, reason=str(exc)[:256])
    if type(record) is not dict or parsed != record:
        _refuse("generator_export_mismatch",
                "npcgen export_record and export_json disagree on the generated facts")
    if record.get("format") != "npcgen-npc" or record.get("schema_version") != 6:
        _refuse("unsupported_record", "expected the current canonical npcgen-npc schema v6")
    return record, record_bytes


def _prepare_profile(record, requested_xp):
    identity = record["identity"]
    physical = record["physical"]
    classes = record["classes"]
    total_xp = sum(row["experience"] for row in classes)
    if not math.isclose(total_xp, requested_xp, rel_tol=0.0, abs_tol=1e-8):
        _refuse("experience_mismatch", "Generator class experience does not equal the requested Arena total",
                requested=requested_xp, actual=total_xp)
    skills = record["skills"]
    if skills is None:
        initial_skills = {"status": "unresolved", "ordinary": (), "weapons": ()}
    else:
        if type(skills) is not dict or set(skills) != {"skills", "weapon_skills"}:
            _refuse("invalid_generator_record", "resolved npcgen skills do not have their canonical shape")
        initial_skills = {
            "status": "resolved",
            "ordinary": _rank_entries(skills["skills"], "skills.skills"),
            "weapons": _rank_entries(skills["weapon_skills"], "skills.weapon_skills"),
        }
    return {
        "schema_version": 2,
        "source_format": record["format"],
        "source_schema_version": record["schema_version"],
        "age_minutes": record["age_minutes"],
        "age_years": record["age_minutes"] / _AGE_MINUTES_PER_YEAR,
        "age_category": None,
        "birthday": None,
        "class_allocations": tuple({
            "name": row["name"], "level": row["level"], "experience": row["experience"]
        } for row in classes),
        "initial_total_experience": requested_xp,
        "initial_skills": initial_skills,
        # The record is preserved whole, including generated but not natively
        # realizable possession descriptions and unknown skill status.
        "generated_possessions": record["possessions"],
        "race": identity["race"],
        "subrace": identity["subrace"],
        "height_inches": physical["height_inches"],
        "weight_pounds": physical["weight_pounds"],
    }


def prepare_npcgen_arena_being(universe: Universe, *, seed: int,
                               starting_experience: int, class_index: int | None = None,
                               api=None, runtime_context: dict | None = None) -> ArenaNativeBeing:
    """Call current ``npcgen.api.generate`` and map its canonical v6 facts.

    Arena-specific equipment is realized by Universe after Being creation.
    """
    if not isinstance(universe, Universe):
        raise TypeError("universe must be a native Universe")
    if type(seed) is not int or seed < 0:
        _refuse("invalid_request", "seed must be a nonnegative integer")
    if type(starting_experience) is not int or starting_experience < 0:
        _refuse("invalid_request", "starting_experience must be a nonnegative integer")
    api, observed_context = npcgen_runtime_context(api)
    if runtime_context is not None and runtime_context != observed_context:
        _refuse("npcgen_runtime_context_mismatch",
                "supplied runtime description differs from the currently loaded public npcgen API")
    try:
        npc = api.generate(seed=seed, class_index=class_index,
                           starting_experience=starting_experience)
        record, record_bytes = _current_source_record(api, npc)
    except ArenaNPCRefusal:
        raise
    except (TypeError, ValueError, IndexError) as exc:
        _refuse("generator_refusal", "npcgen rejected the Arena generation request", error=str(exc))

    identity = record["identity"]
    state = record["abilities"]
    classes = record["classes"]
    race_name = identity["race"]
    native_names = [name for name in universe.library.being_dictionary.objects
                    if name.casefold() == race_name.casefold()]
    if len(native_names) != 1:
        _refuse("unsupported_native_race", "generated race has no unique native Being definition",
                source_race=race_name, matches=native_names)
    template = universe.library.being_dictionary.get_object_definition(native_names[0])
    if not isinstance(template, BeingDefinition):
        _refuse("unsupported_native_race", "matched native definition is not a BeingDefinition",
                source_race=race_name)
    if (template.armor_id is not None or type(template.body_parts) is not dict
            or any(value is not None for value in template.body_parts.values())):
        _refuse("unsupported_native_template", "native race template has occupied or malformed anatomy")
    definition = template.copy()
    if (definition.race is None and type(definition.obj_type) is str
            and definition.obj_type.strip().casefold() in _MOVEMENT_RACE_CATEGORIES):
        definition.race = definition.obj_type

    scores = state["scores"]
    if type(scores) is not dict or set(scores) != set(_ABILITY_ORDER):
        _refuse("invalid_abilities", "npcgen canonical record must contain all six named ability scores")
    ability_values = {_ABILITY_KEYWORDS[key]: scores[key] for key in _ABILITY_ORDER}
    # Native Abilities supports the six ordinary scores only. Preserve any
    # exceptional-strength fact verbatim in the canonical Generator record;
    # do not silently feed it into an unrelated constructor field.
    definition.length = record["physical"]["height_inches"]
    definition.weight = record["physical"]["weight_pounds"]
    definition.hit_points = record["hit_points"]
    definition.experience = sum(row["experience"] for row in classes)
    definition.abilities = Abilities(**ability_values)

    source_skills = record["skills"]
    native_skills = Skills()
    if source_skills is not None:
        for skill_name, level in _rank_entries(source_skills["skills"], "skills.skills"):
            if universe.library.skill_dictionary.get_skill_definition(skill_name) is None:
                _refuse("unsupported_skill", "generated skill has no native definition", skill=skill_name)
            native_skills.set_skill_level(universe.library.skill_dictionary, skill_name, level)
        for weapon_name, level in _rank_entries(source_skills["weapon_skills"], "skills.weapon_skills"):
            if (universe.library.weapon_dictionary.get_object_definition(weapon_name) is None
                    or universe.library.skill_dictionary.get_skill_definition(weapon_name) is None):
                _refuse("unsupported_weapon_skill", "generated weapon skill has no native mapping",
                        skill=weapon_name)
            native_skills.set_weapon_skill_level(universe.library.weapon_dictionary, weapon_name, level)
    definition.skills = native_skills

    being = BeingInstance(definition, name=identity["name"])
    initial_profile = _prepare_profile(record, starting_experience)
    being._arena_initial_profile = initial_profile
    digest = hashlib.sha256(record_bytes).hexdigest()
    runtime_context = dict(observed_context)
    run = {
        "format": "universe-observed-npcgen-invocation",
        "schema_version": 1,
        "api": "npcgen.api.generate",
        "request": {"seed": seed, "class_index": class_index,
                    "starting_experience": starting_experience},
        # These two values are copied from the public runtime NPC result; they
        # are not inserted into npcgen's canonical schema-v6 record.
        "result_seed": getattr(npc, "seed", None),
        "result_generation": dict(getattr(npc, "generation", {})),
        "source_record_sha256": digest,
    }
    if run["result_seed"] != seed:
        _refuse("generation_mismatch", "public NPC result seed differs from the seed passed by Universe")
    if (run["result_generation"].get("starting_experience") != starting_experience
            or run["result_generation"].get("starting_experience_meaning") != "arena-starting-total"):
        _refuse("experience_mismatch", "public NPC result does not attest the requested starting XP semantics")
    try:
        validate_npcgen_invocation(runtime_context, run, record_bytes, starting_experience)
    except ValueError as exc:
        _refuse("invalid_generator_invocation", "public NPC result does not match its observed API invocation",
                reason=str(exc))

    return ArenaNativeBeing(being, record_bytes, digest, runtime_context, run)


def generate_npcgen_arena_being(universe: Universe, *, seed: int,
                                starting_experience: int, class_index: int | None = None) -> ArenaNativeBeing:
    """Generate and register a native Being from the current public NPC API."""
    result = prepare_npcgen_arena_being(universe, seed=seed,
        starting_experience=starting_experience, class_index=class_index)
    if universe.get_object_by_id(result.being.id) is not None:
        _refuse("native_identity_collision", "generated native Being identity already exists")
    universe.add_object(result.being)
    if universe.get_object_by_id(result.being.id) is not result.being:
        _refuse("native_registration_failed", "Universe did not register the constructed Being")
    return result


def validate_npcgen_source_record(source_record_bytes):
    """Validate a retained current record through npcgen's documented public loader."""
    if type(source_record_bytes) is not bytes or not source_record_bytes:
        raise ValueError("npcgen source record must be nonempty UTF-8 bytes")
    try:
        record = json.loads(source_record_bytes.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(
                f"non-finite NPC Generator value {value}")))
        if type(record) is not dict or record.get("format") != "npcgen-npc" or record.get("schema_version") != 6:
            raise ValueError("expected current npcgen-npc schema v6")
        from npcgen import api
        with tempfile.TemporaryDirectory(prefix="universe-npcgen-record-") as directory:
            path = Path(directory) / "source-being.json"
            api.save_being(record, path)
            validated = api.load_being(path)
        if validated != record:
            raise ValueError("npcgen public load changed the canonical record")
        return record
    except Exception as exc:
        raise ValueError(f"current npcgen source record is invalid: {type(exc).__name__}: {exc}") from exc


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate NPC Generator field {key!r}")
        result[key] = value
    return result


def validate_npcgen_invocation(runtime_context, run, source_record_bytes, expected_xp=None):
    """Validate Universe's observation of the current public API invocation.

    These values are not embedded in or attributed to the Generator record.
    """
    record = validate_npcgen_source_record(source_record_bytes)
    if (type(runtime_context) is not dict or set(runtime_context) != {
            "format", "schema_version", "package", "package_version", "rules_sha256"}
            or runtime_context.get("format") != "universe-observed-npcgen-runtime"
            or runtime_context.get("schema_version") != 1
            or runtime_context.get("package") != "npcgen"
            or type(runtime_context.get("package_version")) is not str
            or not runtime_context["package_version"].strip()
            or type(runtime_context.get("rules_sha256")) is not str
            or len(runtime_context["rules_sha256"]) != 71
            or not runtime_context["rules_sha256"].startswith("sha256:")
            or any(ch not in "0123456789abcdef" for ch in runtime_context["rules_sha256"][7:])):
        raise ValueError("observed npcgen runtime context is malformed")
    if (type(run) is not dict or set(run) != {
            "format", "schema_version", "api", "request", "result_seed",
            "result_generation", "source_record_sha256"}
            or run.get("format") != "universe-observed-npcgen-invocation"
            or run.get("schema_version") != 1 or run.get("api") != "npcgen.api.generate"
            or run.get("source_record_sha256") != hashlib.sha256(source_record_bytes).hexdigest()):
        raise ValueError("observed npcgen invocation record is malformed")
    request = run["request"]
    if (type(request) is not dict or set(request) != {"seed", "class_index", "starting_experience"}
            or type(request["seed"]) is not int or request["seed"] < 0
            or request["class_index"] is not None and type(request["class_index"]) is not int
            or type(request["starting_experience"]) is not int or request["starting_experience"] < 0
            or expected_xp is not None and request["starting_experience"] != expected_xp
            or run["result_seed"] != request["seed"]):
        raise ValueError("observed npcgen request does not match its returned seed or Arena XP")
    generation = run["result_generation"]
    if (type(generation) is not dict
            or generation.get("mode") not in ("random", "class")
            or generation.get("starting_experience") != request["starting_experience"]
            or generation.get("starting_experience_meaning") != "arena-starting-total"
            or (request["class_index"] is None) != (generation["mode"] == "random")):
        raise ValueError("NPC result generation facts disagree with Universe's public API call")
    total_xp = sum(row["experience"] for row in record["classes"])
    if not math.isclose(total_xp, request["starting_experience"], rel_tol=0.0, abs_tol=1e-8):
        raise ValueError("canonical npcgen class experience does not equal the observed request")
    return True


def validate_arena_initial_profile(profile, source_record_bytes):
    """Validate Universe's derived profile against the immutable current record."""
    record = validate_npcgen_source_record(source_record_bytes)
    validate_arena_initial_profile_record(profile)
    expected = json.loads(json.dumps(_prepare_profile(record, profile["initial_total_experience"]),
                                    ensure_ascii=False, allow_nan=False))
    try:
        actual = json.loads(json.dumps(profile, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ValueError("Arena initial profile is not JSON-representable") from exc
    if actual != expected:
        raise ValueError("Arena initial profile disagrees with the canonical Generator facts")
    return True


def validate_arena_initial_profile_record(profile):
    if type(profile) is not dict or set(profile) != {
            "schema_version", "source_format", "source_schema_version", "age_minutes", "age_years",
            "age_category", "birthday", "class_allocations", "initial_total_experience",
            "initial_skills", "generated_possessions", "race", "subrace", "height_inches", "weight_pounds"}:
        raise ValueError("Arena initial profile has an unsupported field set")
    if (profile["schema_version"] != 2 or profile["source_format"] != "npcgen-npc"
            or profile["source_schema_version"] != 6
            or type(profile["age_minutes"]) is not int or profile["age_minutes"] < 0
            or type(profile["age_years"]) not in (float, int)
            or not math.isfinite(profile["age_years"])
            or profile["age_years"] != profile["age_minutes"] / _AGE_MINUTES_PER_YEAR
            or profile["age_category"] is not None or profile["birthday"] is not None
            or type(profile["initial_total_experience"]) is not int
            or profile["initial_total_experience"] < 0
            or type(profile["race"]) is not str or not profile["race"].strip()
            or profile["subrace"] is not None and type(profile["subrace"]) is not str
            or type(profile["height_inches"]) not in (int, float)
            or not math.isfinite(profile["height_inches"])
            or type(profile["weight_pounds"]) not in (int, float)
            or not math.isfinite(profile["weight_pounds"])):
        raise ValueError("Arena initial generated-fact projection is malformed")
    allocations = profile["class_allocations"]
    if type(allocations) not in (tuple, list) or not allocations:
        raise ValueError("Arena class allocation projection is malformed")
    for row in allocations:
        if (type(row) is not dict or set(row) != {"name", "level", "experience"}
                or type(row["name"]) is not str or not row["name"].strip()
                or type(row["level"]) is not int or row["level"] < 0
                or type(row["experience"]) not in (int, float)
                or not math.isfinite(row["experience"]) or row["experience"] < 0):
            raise ValueError("Arena class allocation projection is malformed")
    skills = profile["initial_skills"]
    if (type(skills) is not dict or set(skills) != {"status", "ordinary", "weapons"}
            or skills["status"] not in ("unresolved", "resolved")):
        raise ValueError("Arena initial skill status is malformed")
    for key in ("ordinary", "weapons"):
        rows = skills[key]
        if type(rows) not in (tuple, list):
            raise ValueError("Arena initial skill projection is malformed")
        for row in rows:
            if (type(row) not in (tuple, list) or len(row) != 2
                    or type(row[0]) is not str or not row[0].strip()
                    or type(row[1]) not in (int, float)
                    or not math.isfinite(row[1]) or row[1] < 0):
                raise ValueError("Arena initial skill rank is malformed")
    if skills["status"] == "unresolved" and (skills["ordinary"] or skills["weapons"]):
        raise ValueError("unresolved Generator skills cannot claim acquired rank projections")
    return True
