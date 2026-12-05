#!/usr/bin/env python3
"""Fast structural checks for U-ACT-FULL-003 durable closeout materials."""

from __future__ import annotations

import csv
from datetime import datetime
import hashlib
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT_CANDIDATES = (
    ROOT / "docs/reports/U-ACT-FULL-003-phase3-playtest-delivery-report.md",
    ROOT / "docs/reports/archive/U-ACT-FULL-003-phase2-reassessment-report.md",
    ROOT / "docs/reports/U-ACT-FULL-003-action-reconciliation-report.md",
    ROOT / "docs/reports/archive/U-ACT-FULL-003-action-reconciliation-r77-report.md",
)
MATRIX = ROOT / "docs/encounters/action-implementation-coverage.md"
TASKS = ROOT / "TASKS.md"
INVENTORY = ROOT / "src/config/arena_action_inventory.tsv"

ARCHIVE_HASHES = {
    "01-shortbow-fixed-shoot.uarena": "d865029a9edd3a0d6cce0964896cffe767d50506c43f2a92c9b4373d4c75bcf9",
    "02-shortbow-tracked-shoot.uarena": "097ff17fb6403384859553229b8c7a2a6c57f9a77322dd12757975a5b0e57b95",
    "03-dagger-throw.uarena": "240f0d2877b4a684be59da7c6fbf0f0ca713b7f67afc786965b239709a2333dd",
    "04-deflect-success.uarena": "f335a2450ed92ebf65a40fbfe6e1e247497be0cabc0b4de0afb1c539b3b97e19",
    "05-deflect-failure.uarena": "33365e079ee3ab359f70836a25fcb025d3970cf6ad3d39a93460e4027870b1fd",
    "06-shield-block.uarena": "cd2652c3e4c38cca71ffb121d7d286619b8b04cd2295e90bdc3a805f182c0038",
    "07-projectile-avoidance.uarena": "f335a2450ed92ebf65a40fbfe6e1e247497be0cabc0b4de0afb1c539b3b97e19",
}

ACCEPTED_SCOPE_SENTINELS = (
    ("parry-unarmed", "DONE (bounded)"),
    ("touch", "DONE (bounded)"),
    ("two-handed-swing-at-being", "DONE (bounded)"),
    ("two-handed-thrust-at-being", "DONE (bounded)"),
    ("two-handed-swing-at-object", "DONE (bounded)"),
    ("two-handed-thrust-at-object", "DONE (bounded)"),
    ("swing-at-object", "DONE (bounded)"),
    ("thrust-at-object", "DONE (bounded)"),
    ("shoot-fixed-location", "DONE (bounded)"),
    ("shoot-object", "DONE (bounded)"),
    ("coup-de-grace", "DONE (bounded)"),
    ("overrun", "DONE (bounded)"),
    ("plant-tower-shield", "DONE (bounded)"),
    ("orient-tower-shield", "DONE (bounded)"),
    ("break-weapon-unarmed", "DONE (bounded)"),
    ("change-facing", "DONE (bounded)"),
    ("change-posture", "DONE (bounded)"),
    ("span-crossbow", "DONE (bounded)"),
    ("load-crossbow", "DONE (bounded)"),
)

R77_CLOSURE_SENTINELS = (
    ("ready-object", "Object-intrinsic use timing"),
    ("search", "observer-owned evidence only on success"),
    ("bull-rush", "perfectly inelastic axial momentum transfer"),
)


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] not in ("--report",):
        fail("usage: python tools/check_uact_delivery.py [--report]")

    with INVENTORY.open(encoding="utf-8", newline="") as stream:
        inventory = list(csv.DictReader(stream, delimiter="\t"))
    ids = [row["action_id"] for row in inventory]
    names = [row["name"] for row in inventory]
    if len(ids) != 65 or len(set(ids)) != 65 or len({name.casefold() for name in names}) != 65:
        fail("native Arena Action catalog must have 65 unique stable IDs and names")

    matrix = MATRIX.read_text(encoding="utf-8")
    section = matrix.split("## Current canonical inventory and per-entry status", 1)
    if len(section) != 2:
        fail("current canonical 65-entry status section is missing")
    rows = [line for line in section[1].splitlines() if line.startswith("| `")]
    records = {}
    for line in rows:
        fields = [value.strip() for value in line.strip().strip("|").split("|")]
        if len(fields) != 5:
            fail(f"malformed 65-entry status row: {line[:100]}")
        action_id = fields[0].strip("`")
        if action_id in records:
            fail(f"duplicate Action status row: {action_id}")
        records[action_id] = (fields[1], fields[-1])
    if set(records) != set(ids):
        fail("65-entry Action status IDs do not exactly match the authoritative inventory")

    grapple_detail = records.get("grapple", (None, ""))[1]
    if not grapple_detail.startswith("**DONE (bounded)**"):
        fail("Grapple matrix must reflect the verified current bounded closure")

    counts = {key: 0 for key in ("DONE", "PARTIAL", "OPEN", "BLOCKED")}
    for action_id, (_name, detail) in records.items():
        upper = detail.upper()
        disposition = re.match(r"\*{0,2}(DONE|PARTIAL|OPEN|BLOCKED)\b", upper)
        if disposition is None:
            fail(f"Action status is not explicit for {action_id}")
        status = disposition.group(1)
        if status == "DONE" and not re.match(r"\*{0,2}DONE\s*\(BOUNDED\)", upper):
            fail(f"DONE Action lacks a bounded disposition: {action_id}")
        counts[status] += 1
    if sum(counts.values()) != 65:
        fail("Action status accounting does not total 65")
    if counts != {"DONE": 65, "PARTIAL": 0, "OPEN": 0, "BLOCKED": 0}:
        fail("R77 Phase 1 closeout requires all 65 bounded Actions DONE")
    for action_id, sentinel in ACCEPTED_SCOPE_SENTINELS:
        detail = records.get(action_id, (None, ""))[1]
        if sentinel not in detail:
            fail(f"accepted bounded scope {action_id} lost its DONE evidence")
    for action_id, sentinel in R77_CLOSURE_SENTINELS:
        detail = records.get(action_id, (None, ""))[1]
        if sentinel not in detail:
            fail(f"R77 closure evidence for {action_id} is missing")
    for action_id in ("grapple", "grapple-escape", "overrun", "pin-from-above",
            "pin-from-below", "reverse", "takedown", "trip", "bull-rush"):
        if action_id not in records:
            fail(f"priority maneuver Action is missing from the matrix: {action_id}")

    report_path = next((path for path in REPORT_CANDIDATES if path.is_file()), None)
    if report_path is None:
        fail("accepted Phase 1 report is missing from its live or archived path")
    report = report_path.read_text(encoding="utf-8")
    required_sections = (
        "## Assignment and current state",
        "## Action closures and adopted decisions",
        "## Consolidated owner playtest delivery",
        "## Verification record",
        "## Execution record",
    )
    for heading in required_sections:
        if heading not in report:
            fail(f"report section is missing: {heading}")
    if "OWNER VERIFY" not in report or "NOT YET ACCEPTED" not in report:
        fail("owner verification and overall program acceptance must be distinct")
    if "mean-corrected lognormal" not in report:
        fail("report must record the accepted siege energy distribution")
    stale_dispositions = (
        "11 DONE", "54 PARTIAL", "two-Grip progression regression",
        "do not resume Action-completeness", "Action-completeness work was not resumed",
        "owner review blocks engineering", "Git write authorization blocks work",
    )
    if any(value.casefold() in report.casefold() for value in stale_dispositions):
        fail("current report contains a superseded status or disposition")

    report_counts = re.search(
        r"\*\*(\d+) DONE \(bounded\), (\d+) PARTIAL, (\d+) OPEN, (\d+) BLOCKED\*\*",
        report,
    )
    if not report_counts or tuple(map(int, report_counts.groups())) != tuple(counts[k] for k in ("DONE", "PARTIAL", "OPEN", "BLOCKED")):
        fail("report status counts do not match the canonical 65-entry matrix")
    tasks_text = TASKS.read_text(encoding="utf-8")
    tasks_counts = re.search(
        r"matrix currently records\s+\*{0,2}(\d+) DONE \(bounded\), (\d+) PARTIAL, (\d+) OPEN, (\d+) BLOCKED\*{0,2}",
        tasks_text,
    )
    if not tasks_counts or tuple(map(int, tasks_counts.groups())) != tuple(counts[k] for k in ("DONE", "PARTIAL", "OPEN", "BLOCKED")):
        fail("TASKS.md status counts do not match the canonical 65-entry matrix")
    intervals = re.findall(
        r"Start: `([^`]+)`\s*\|\s*End: `([^`]+)`\s*\|\s*Elapsed: `([^`]+)`",
        report,
    )
    if not intervals:
        fail("at least one Start, End and elapsed execution record is required")
    for start_stamp, end_stamp, elapsed_value in intervals:
        try:
            started = datetime.fromisoformat(start_stamp.replace("Z", "+00:00"))
            ended = datetime.fromisoformat(end_stamp.replace("Z", "+00:00"))
        except ValueError:
            fail("execution timestamps must be valid ISO-8601 values")
        if started.utcoffset() is None or ended.utcoffset() is None or ended < started:
            fail("execution timestamps require explicit offsets and ordered times")
        elapsed = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", elapsed_value)
        if not elapsed:
            fail("elapsed duration must use ISO 8601 duration format")
        hours, minutes, seconds = elapsed.groups()
        elapsed_seconds = int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)
        if abs((ended - started).total_seconds() - elapsed_seconds) > 1:
            fail("elapsed duration does not match its recorded timestamps")

    checkpoint = re.search(r"Code checkpoint at task entry: `([0-9a-f]{40})`", report)
    closeout_commits = re.search(r"Engineering closeout commits: (.+)", report)
    if not checkpoint or not closeout_commits:
        fail("task-entry checkpoint or engineering closeout commits are missing")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    engineering = re.findall(r"`([0-9a-f]{40})`", closeout_commits.group(1))
    if not engineering or closeout_commits.group(1).strip() != ", ".join(f"`{commit}`" for commit in engineering):
        fail("engineering closeout commits must be a comma-separated ordered hash list")
    tail = subprocess.run(["git", "rev-list", "--first-parent", f"{engineering[-1]}..{head}"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
    closeout_paths = {
        "AGENTS.md",
        "TASKS.md",
        "docs/assignments/U-ACT-FULL-003-phase2-comprehensive-reassessment.md",
        "docs/assignments/archive/U-ACT-FULL-003-phase2-comprehensive-reassessment.md",
        "docs/assignments/U-ACT-FULL-003-phase3-owner-playtesting.md",
        "docs/assignments/U-ACT-FULL-003-phase3-tactical-controls-and-observation.md",
        "docs/design/persistence-capability-matrix.md",
        "docs/encounters/README.md",
        "docs/encounters/action-implementation-coverage.md",
        "docs/encounters/action-reassessment-r77.md",
        "docs/encounters/encounters-consistency-decisions-r78.md",
        "docs/encounters/encounters-consistency-decisions-r79.md",
        "docs/encounters/encounters-consistency-decisions-r80.md",
        "docs/encounters/operative-encounter-rules-r78.md",
        "docs/encounters/tools/build_operative_rules.py",
        "docs/encounters/adoptions/2026-11-30-arena-playtest-corrections-pt004.md",
        "docs/encounters/adoptions/2026-12-01-arena-playtest-corrections-pt022-030.md",
        "docs/encounters/adoptions/2026-12-01-arena-gameplay-integration-pt031-037.md",
        "docs/encounters/adoptions/2026-12-02-arena-observation-and-movement-pt038-048.md",
        "docs/encounters/adoptions/2026-12-02-arena-tactical-controls-and-observation.md",
        "docs/process/DEVELOPMENT-PROCESS.md",
        "docs/reports/U-ACT-FULL-003-phase2-reassessment-report.md",
        "docs/reports/archive/U-ACT-FULL-003-phase2-reassessment-report.md",
        "docs/reports/U-ACT-FULL-003-phase3-playtest-delivery-report.md",
        "docs/reports/U-ACT-FULL-003-phase3-requirements-closure-matrix.md",
        "docs/reports/U-ACT-FULL-003-phase3-scenario-manifest.json",
        "docs/reports/scenario-00-action-availability-current.json",
        "docs/assignments/U-ACT-FULL-003-phase3-tactical-interaction-and-feedback.md",
        "docs/encounters/adoptions/2026-12-05-npc-generator-arena-integration-direction.md",
        "docs/assignments/U-ACT-FULL-003-phase3-requirements-closure.md",
        "docs/reports/U-ACT-FULL-003-phase3-scenario-manifest.json",
        "docs/reports/PT-004-scenario-00-action-availability.json",
        "examples/arena_profiles/action-playtest-ground-kit.json",
        "examples/arena_web.py",
        "examples/arena_profiles/starter-ground-equipment.json",
        "docs/reports/U-ACT-FULL-003-phase2-regression-disposition-20261130.md",
        "src/action_evaluation.py",
        "src/action_settlement.py",
        "src/activities.py",
        "src/arena_persistence.py",
        "src/arena_authored_siege_scenario.py",
        "src/arena_browser_session.py",
        "src/arena_initial_equipment.py",
        "src/arena_initialization.py",
        "src/arena_loadout_profiles.py",
        "src/npcgen_arena_adapter.py",
        "src/arena_movement_plan_checkpoint.py",
        "src/arena_persistence.py",
        "src/checkpoint_inventory.py",
        "src/encounter.py",
        "src/atomic_publication.py",
        "src/interval_staging.py",
        "src/attention_intent.py",
        "src/checkpoint_adapters.py",
        "src/checkpoint_choices.py",
        "src/checkpoint_receipts.py",
        "src/checkpoint_reconstruction.py",
        "src/native_persistence.py",
        "src/native_graph_snapshot.py",
        "tests/test_action_evaluation.py",
        "tests/test_action_settlement.py",
        "tests/test_arena_persistence.py",
        "tests/test_generated_arena_browser.py",
        "tests/arena_action_draft_node_harness.js",
        "tests/arena_browser_js_harness.swift",
        "tests/fixtures/arena/starter.json",
        "tests/fixtures/arena/test_ground_loadout_profile.json",
        "tests/test_action_choices.py",
        "tests/test_actiondictionary.py",
        "tests/test_arena_acquisition_boundary.py",
        "tests/test_arena_complete_profiles_and_kits.py",
        "tests/test_arena_ground_objects.py",
        "tests/test_arena_melee_attack.py",
        "tests/test_generated_arena_spot_readiness.py",
        "tests/test_npcgen_arena_adapter.py",
        "tests/test_arena_initialization.py",
        "tests/test_arena_initial_equipment.py",
        "tests/test_arena_tactical_interaction_feedback.py",
        "tests/test_arena_playtest_ui.py",
        "tests/test_arena_persistence.py",
        "tests/test_arena_ready_weapon.py",
        "tests/test_arena_ground_pickup.py",
        "tests/test_exertion.py",
        "tests/test_checkpoint_reconstruction.py",
        "tests/arena_action_filter_js_harness.swift",
        "tests/arena_being_dialog_js_harness.swift",
        "tests/arena_hex_hover_node_harness.js",
        "tests/test_arena_playtest_ui.py",
        "tests/test_arena_opponent_attack.py",
        "tests/test_native_persistence.py",
        "tests/test_native_compatibility_diagnostics.py",
        "tests/test_playtest_scenario_delivery.py",
        "tools/check_uact_delivery.py",
        "TASKS.md",
        "docs/encounters/README.md",
        "docs/encounters/action-implementation-coverage.md",
        "docs/encounters/encounters-consistency-decisions-r77.md",
        "docs/encounters/object-readiness-inventory-r77.md",
        "docs/encounters/operative-encounter-rules-r77.md",
        "docs/encounters/tools/build_operative_rules.py",
        "docs/encounters/encounters-consistency-decisions-r74.md",
        "docs/encounters/operative-encounter-rules-r76.md",
        "docs/reports/U-ACT-FULL-003-action-reconciliation-report.md",
        "docs/reports/archive/U-ACT-FULL-003-action-reconciliation-r77-report.md",
        "docs/assignments/U-ACT-FULL-003-R76-action-closure.md",
        "docs/assignments/archive/U-ACT-FULL-003-R76-action-closure.md",
        "docs/encounters/action-reassessment-r77.md",
        "docs/design/persistence-capability-matrix.md",
        "tests/test_persistence_capability_matrix.py",
        "docs/reports/archive/U-ACT-FULL-003-phase2-reassessment-report.md",
        "docs/reports/U-ACT-FULL-003-phase3-playtest-delivery-report.md",
        "docs/reports/U-ACT-FULL-003-phase3-scenario-manifest.json",
        "examples/arena_profiles/action-playtest-ground-kit.json",
        "docs/reports/U-ACT-FULL-003-phase2-regression-disposition-20261130.md",
        "docs/process/DEVELOPMENT-PROCESS.md",
        "AGENTS.md",
        "tools/check_uact_delivery.py",
        "workspace/projectile-playtest/README.md",
        "docs/assignments/archive/README.md",
        "docs/assignments/archive/U-ACT-FULL-003-ARCHERY-COMPLETION.md",
        "docs/assignments/archive/U-ACT-FULL-003-COMPLETE-PHYSICAL-ARCHERY.md",
        "docs/assignments/archive/U-ACT-FULL-003-CONTACT-VALIDATION.md",
        "docs/assignments/archive/U-ACT-FULL-003-CONTINUE.md",
        "docs/assignments/archive/U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md",
        "docs/assignments/archive/U-ACT-FULL-003-PHYSICAL-ARCHERY.md",
        "docs/assignments/archive/U-ACT-FULL-003-PLAYABLE-ARCHERY-RULES.md",
        "docs/assignments/archive/U-ACT-FULL-003.md",
        "docs/design/U-ACT-FULL-003-arena-equipment-adoption-packet-2026-11-22.md",
        "docs/design/U-ACT-FULL-003-coordinator-review-2026-11-19.md",
        "docs/reports/ACTIVE-PROGRESS.md",
        "docs/reports/README.md",
        "docs/reports/archive/README.md",
        "docs/reports/archive/U-ACT-FULL-003-phase2-regression-disposition-20261130.md",
    }
    for commit in tail:
        paths = subprocess.run(["git", "diff-tree", "--no-commit-id", "--name-only", "-r", commit], cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
        if not paths or any(path not in closeout_paths and not path.startswith("workspace/encounter-playtest/") for path in paths):
            fail("commits after the engineering closeout may update only verified closeout materials")
    chain = [checkpoint.group(1), *engineering]
    for previous, commit in zip(chain, chain[1:]):
        commit_parent = subprocess.run(["git", "rev-parse", f"{commit}^"], cwd=ROOT, check=False, capture_output=True, text=True).stdout.strip()
        if commit_parent != previous:
            fail("reported engineering commits are not a contiguous chain from the task-entry checkpoint")
    hashes = re.findall(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])", report)
    if set(hashes) != set(chain):
        fail("report contains an unverified or stale commit hash")

    tasks = tasks_text
    active = re.findall(r"^[-*] \[ \] \*\*([^*]+) — ACTIVE", tasks, re.M)
    if len(active) != 1 or "U-ACT-FULL-003" not in active[0]:
        fail("U-ACT-FULL-003 must remain the sole ACTIVE program")
    if not re.search(r"\*\*U-PER-SCALE-001 — DONE \(accepted\)", tasks):
        fail("accepted persistence scale scope must remain recorded")

    for name, expected in ARCHIVE_HASHES.items():
        path = ROOT / "workspace/projectile-playtest" / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            fail(f"preserved playtest archive differs or is absent: {name}")
    source = (ROOT / "src/encounter_inspection.py").read_text(encoding="utf-8")
    recorder = source.split("def prepare_record", 1)[1].split("def ", 1)[0]
    if "pre_action.pop('target_awareness_history', None)" not in recorder:
        fail("derived trajectory awareness must remain excluded from stored EntityInspection snapshots")
    replay = (ROOT / "src/native_history.py").read_text(encoding="utf-8")
    if "json.loads(_canonical(value).decode(\"ascii\"))" not in replay:
        fail("native history replay must detach nested installed values before mutation")
    spatial = (ROOT / "src/spatial/state.py").read_text(encoding="utf-8")
    if "truncate_position" in spatial or "truncate_measurement" in spatial:
        fail("R63 full spatial precision must remain authoritative")
    persistence = (ROOT / "src/arena_persistence.py").read_text(encoding="utf-8")
    if "MAX_NATIVE_STATE_BYTES = 64 * 1024 * 1024" not in persistence:
        fail("nested Arena native state must retain the strict 64 MiB bound")

    print("PASS: 65 Action IDs match; " + ", ".join(
        f"{number} {name}" for name, number in counts.items()))
    print("PASS: accepted DONE sentinels, report structure/execution timing, sole active program, R63/history invariants, and seven archive hashes")


if __name__ == "__main__":
    main()
