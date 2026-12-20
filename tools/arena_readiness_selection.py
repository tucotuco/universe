#!/usr/bin/env python3
"""Resolve the next Arena readiness selection without running tests by default.

Run from the repository root. Categories come from exact historical IDs; new
discovered IDs default to supported. `--run` executes from canonical `src` cwd
and exports absolute child-process import paths.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"
TESTS = ROOT / "tests"
EXAMPLES = ROOT / "examples"
NPC_GENERATOR = ROOT.parent / "npc-generator"
LEDGER = ROOT / "docs/reports/archive/UNI-033-regression-disposition.tsv"
EXCLUSIONS = ROOT / "docs/reports/archive/UNI-031-exclusions.md"
MANIFEST = ROOT / "docs/reports/archive/UNI-034-readiness-manifest.tsv"

DEFERRED_DISPOSITIONS = {
    "Retain as separately tracked future capability subject to owner/coordinator acceptance; no release-scope retirement or test change.": "checkpoint-envelope-composition",
    "Unresolved decision: owner/coordinator must decide whether the fixed local operator-bundle workflow is in scope for upcoming Arena manual testing; if yes, repair before that testing; otherwise retain separately tracked as future capability subject to acceptance.": "experimental-local-operator-bundle",
    "Retain as separately tracked future capability subject to owner/coordinator acceptance; do not classify shared staging infrastructure itself as experimental or remove these tests.": "population-realization-staging",
}
SUPPORTED_DISPOSITION = "No new scope decision; retain non-green."
RESOLVED_DISPOSITION = "Verified bounded correction; mark this historical occurrence resolved by UNI-033."
SUPPLEMENTAL_ENVELOPE_IDS = {
    "tests.test_arena_checkpoint_activation.GeneratedArenaCheckpointActivationTests.test_first_movement_boundary_closes_receipt_before_next_strict_checkpoint_refusal",
    "tests.test_checkpoint_adapters.TestNativeCheckpointAdapters.test_movement_activation_phase_is_certified_but_not_resumable",
    "tests.test_checkpoint_bounded_closure.TestBoundedClosureBlockers.test_committed_batch_and_future_choice_use_portable_choice_descriptor",
    "tests.test_checkpoint_bounded_closure.TestBoundedClosureBlockers.test_initial_native_universe_has_no_field_level_closure_proof",
    "tests.test_checkpoint_bounded_closure.TestBoundedClosureBlockers.test_live_signatures_stay_unchanged_and_unsafe_rng_or_callback_refuses",
    "tests.test_checkpoint_bounded_closure.TestBoundedClosureBlockers.test_one_boundary_and_optional_spatial_qb_fields_have_closed_descriptor",
    "tests.test_checkpoint_reconstruction.TestInitialNativeReconstruction.test_future_multiple_action_priorities_survive_fresh_process_reconstruction",
}


def discover_ids() -> list[str]:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(SOURCE))
    sys.path.insert(0, str(TESTS))
    suite = unittest.defaultTestLoader.discover(str(TESTS), top_level_dir=str(ROOT))
    errors = unittest.defaultTestLoader.errors[:]
    if errors:
        raise RuntimeError("test discovery errors: " + " | ".join(errors))
    ids = sorted(test.id() for test in iter_tests(suite))
    if len(ids) != len(set(ids)):
        raise RuntimeError("discovery produced duplicate test IDs")
    return ids


def configure_test_import_environment() -> None:
    """Set absolute module roots before discovery imports test modules.

    Some tests capture child-process environments at module import time. The
    environment must therefore be complete before unittest discovery, not
    only before the selected suite is executed.
    """
    roots = tuple(map(str, (ROOT, SOURCE, EXAMPLES, TESTS, NPC_GENERATOR)))
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PYTHONPATH"] = os.pathsep.join(roots)
    for root in reversed(roots):
        while root in sys.path:
            sys.path.remove(root)
        sys.path.insert(0, root)


def iter_tests(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from iter_tests(test)
        else:
            yield test


def load_ledgers():
    with LEDGER.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    if len(rows) != 223:
        raise RuntimeError(f"UNI-033 source ledger row count changed: {len(rows)}")
    if len({row["stable_row_id"] for row in rows}) != len(rows):
        raise RuntimeError("UNI-033 source ledger has duplicate stable row IDs")
    return rows


def historical_exclusions():
    loopback, restricted = set(), set()
    for line in EXCLUSIONS.read_text(encoding="utf-8").splitlines():
        if not line.startswith("EXCLUDED="):
            continue
        payload = line.removeprefix("EXCLUDED=")
        reasons, test_id = payload.split(" ", 1)
        if "loopback-transport" in reasons:
            loopback.add(test_id)
        if "restricted-scenario-01-16" in reasons:
            restricted.add(test_id)
    if (len(loopback), len(restricted), len(loopback & restricted), len(loopback | restricted)) != (63, 2, 1, 64):
        raise RuntimeError("UNI-031 historical exclusion accounting changed")
    return loopback, restricted


def classify(ids: list[str], rows: list[dict[str, str]]):
    deferred: dict[str, str] = {}
    unresolved = set()
    resolved = set()
    by_id: dict[str, set[str]] = {}
    for row in rows:
        disposition = row["proposed_scope_disposition"]
        by_id.setdefault(row["test_id"], set()).add(disposition)
        if disposition in DEFERRED_DISPOSITIONS:
            family = DEFERRED_DISPOSITIONS[disposition]
            old = deferred.setdefault(row["test_id"], family)
            if old != family:
                raise RuntimeError("one historical ID crosses deferred families")
        elif disposition == SUPPORTED_DISPOSITION:
            unresolved.add(row["test_id"])
        elif disposition == RESOLVED_DISPOSITION:
            resolved.add(row["test_id"])
        else:
            raise RuntimeError(f"unclassified historical disposition: {disposition}")
    mixed = unresolved & set(deferred)
    if mixed:
        raise RuntimeError(f"mixed supported/deferred IDs must remain supported explicitly: {sorted(mixed)}")
    deferred_counts = Counter(row["proposed_scope_disposition"] for row in rows
                              if row["proposed_scope_disposition"] in DEFERRED_DISPOSITIONS)
    expected_counts = {
        "Retain as separately tracked future capability subject to owner/coordinator acceptance; no release-scope retirement or test change.": 74,
        "Unresolved decision: owner/coordinator must decide whether the fixed local operator-bundle workflow is in scope for upcoming Arena manual testing; if yes, repair before that testing; otherwise retain separately tracked as future capability subject to acceptance.": 31,
        "Retain as separately tracked future capability subject to owner/coordinator acceptance; do not classify shared staging infrastructure itself as experimental or remove these tests.": 32,
    }
    if dict(deferred_counts) != expected_counts:
        raise RuntimeError(f"release-only per-family row accounting changed: {dict(deferred_counts)}")
    if (sum(row["proposed_scope_disposition"] in DEFERRED_DISPOSITIONS for row in rows),
            len(set(row["test_id"] for row in rows if row["proposed_scope_disposition"] in DEFERRED_DISPOSITIONS))) != (137, 122):
        raise RuntimeError("release-only deferral accounting differs from 137 occurrences / 122 IDs")
    supported_rows = [row for row in rows if row["proposed_scope_disposition"] == SUPPORTED_DISPOSITION]
    if (len(supported_rows), len(unresolved)) != (82, 82):
        raise RuntimeError("supported historical complement differs from 82 occurrences / 82 IDs")
    if len([r for r in rows if r["proposed_scope_disposition"] == RESOLVED_DISPOSITION]) != 4:
        raise RuntimeError("UNI-033 resolved historical row count differs from four")

    supplemental_rows = [row for row in rows if row["test_id"] in SUPPLEMENTAL_ENVELOPE_IDS]
    if (len(supplemental_rows) != len(SUPPLEMENTAL_ENVELOPE_IDS)
            or any(row["proposed_scope_disposition"] != SUPPORTED_DISPOSITION
                   or row["subtest"] for row in supplemental_rows)):
        raise RuntimeError("supplemental envelope deferral lacks exact single-row source evidence")
    if any(not row["test_id"].startswith(("tests.test_checkpoint_",
            "tests.test_arena_checkpoint_activation.")) for row in supplemental_rows):
        raise RuntimeError("supplemental envelope IDs escape the reviewed checkpoint-only families")
    historical_unresolved = set(unresolved)
    deferred.update({test_id: "checkpoint-envelope-composition"
                     for test_id in SUPPLEMENTAL_ENVELOPE_IDS})
    unresolved.difference_update(SUPPLEMENTAL_ENVELOPE_IDS)
    if len(unresolved) != 75:
        raise RuntimeError("effective supported historical ID complement differs from 75")

    loopback, restricted = historical_exclusions()
    discovered = set(ids)
    missing = (set(deferred) | loopback | restricted) - discovered
    if missing:
        raise RuntimeError(f"manifest exception IDs are not discovered: {sorted(missing)}")
    manifest_rows = []
    for test_id in ids:
        reasons = []
        if test_id in loopback:
            reasons.append("historical-loopback-transport")
        if test_id in restricted:
            reasons.append("restricted-scenario-01-16")
        if test_id in deferred:
            reasons.append("release-deferred:" + deferred[test_id])
        category = "+".join(reasons) if reasons else "supported"
        manifest_rows.append({"test_id": test_id, "category": category,
                              "historical_unresolved": str(test_id in historical_unresolved).lower(),
                              "historical_resolved_by_uni033": str(test_id in resolved).lower(),
                              "reason": ";".join(reasons) if reasons else "default-supported"})
    return manifest_rows, deferred, unresolved, resolved, loopback, restricted


def write_manifest(rows):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("test_id", "category", "historical_unresolved",
            "historical_resolved_by_uni033", "reason"), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def audit_release_boundary() -> None:
    standalone = (ROOT / "examples/npc_encounter_arena_web.py").read_text(encoding="utf-8")
    web = (ROOT / "examples/arena_web.py").read_text(encoding="utf-8")
    preview = (ROOT / "docs/releases/arena-preview-1.md").read_text(encoding="utf-8")
    if "developer tool for experimental native Arena bundles" not in standalone:
        raise RuntimeError("standalone operator bundle launch is not labeled developer-only")
    if "not a current-format Arena Save" not in standalone:
        raise RuntimeError("standalone --save-path lacks current-format Save distinction")
    if ("Save experimental local bundle" not in web
            or "not current-format Arena Encounter Saves" not in web):
        raise RuntimeError("operator page does not truthfully label S6/S7 experimental bundles")
    if "GeneratedArenaSession()" not in preview or "/api/generated/save" not in web:
        raise RuntimeError("published Preview does not use the generated current-format Save route")
    if "wire = session.save_native_encounter_bytes()" not in web:
        raise RuntimeError("generated /api/save route no longer uses supported native Save")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-manifest", action="store_true", help="write the complete discovered-ID manifest")
    parser.add_argument("--verify", action="store_true", help="discover and resolve selected IDs without executing tests")
    parser.add_argument("--list-supported", action="store_true", help="print exact supported IDs without executing tests")
    parser.add_argument("--run", action="store_true", help="execute the supported selection; do not use for dry-run verification")
    args = parser.parse_args()
    configure_test_import_environment()
    ids = discover_ids()
    rows = load_ledgers()
    manifest, deferred, unresolved, resolved, loopback, restricted = classify(ids, rows)
    audit_release_boundary()
    if args.refresh_manifest:
        write_manifest(manifest)
    supported = [r["test_id"] for r in manifest if r["category"] == "supported"]
    if args.verify or args.run:
        suite = unittest.defaultTestLoader.loadTestsFromNames(supported)
        count = suite.countTestCases()
        if count != len(supported):
            raise RuntimeError(f"ID resolution mismatch: {count} resolved / {len(supported)} selected")
    print(f"discovered={len(ids)} supported={len(supported)} deferred_ids={len(deferred)} "
          f"loopback={len(loopback)} restricted={len(restricted)} overlap={len(loopback & restricted)} "
          f"historically_unresolved={len(unresolved)+len(SUPPLEMENTAL_ENVELOPE_IDS)} "
          f"historical_supported={len(unresolved)} historical_resolved={len(resolved)} "
          f"supplemental_envelope_ids={len(SUPPLEMENTAL_ENVELOPE_IDS)} "
          f"deferred_exclusion_overlap={len(set(deferred) & (loopback | restricted))}")
    if args.refresh_manifest:
        print(f"manifest={MANIFEST.relative_to(ROOT)} rows={len(manifest)}")
    if args.list_supported:
        print("\n".join(supported))
    if args.run:
        os.chdir(SOURCE)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
