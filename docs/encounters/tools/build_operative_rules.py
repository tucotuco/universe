#!/usr/bin/env python3
"""Build the consolidated, verbatim operative rules read from adopted sources."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ENCOUNTERS = ROOT / "docs" / "encounters"
SOURCES = (
    "encounters-working-draft-adopted-r61.md",
    "encounters-consistency-decisions-r62.md",
    "encounters-rule-issues-r62.md",
    "encounters-consistency-decisions-r63.md",
    "encounters-consistency-decisions-r64.md",
    "encounters-consistency-decisions-r65.md",
    "encounters-consistency-decisions-r67.md",
    "encounters-consistency-decisions-r68.md",
    "encounters-consistency-decisions-r69.md",
    "encounters-consistency-decisions-r70.md",
    "encounters-consistency-decisions-r71.md",
    "encounters-consistency-decisions-r72.md",
    "encounters-consistency-decisions-r73.md",
    "encounters-consistency-decisions-r74.md",
    "encounters-consistency-decisions-r75.md",
    "encounters-consistency-decisions-r76.md",
    "encounters-consistency-decisions-r77.md",
    "encounters-consistency-decisions-r78.md",
    "encounters-adopted-supplement-2026-11-15.md",
    "encounters-adopted-supplement-2026-11-18.md",
    "adoptions/2026-11-15-multiple-shield-passive-protection.md",
    "adoptions/2026-11-18-magic-shield-allocation.md",
    "adoptions/2026-11-18-tower-shield-ground-cover.md",
    "adoptions/2026-11-30-arena-playtest-corrections-pt004.md",
    "adoptions/2026-12-01-arena-playtest-corrections-pt022-030.md",
    "adoptions/2026-12-01-arena-gameplay-integration-pt031-037.md",
    "encounters-consistency-decisions-r79.md",
    "encounters-consistency-decisions-r80.md",
    "encounters-consistency-decisions-r81.md",
    "adoptions/2026-12-02-arena-observation-and-movement-pt038-048.md",
    "adoptions/2026-12-02-arena-tactical-controls-and-observation.md",
)
OUTPUT = ENCOUNTERS / "operative-encounter-rules-r78.md"


def build() -> str:
    parts = [
        "# Operative Encounter rules — consolidated adopted read (through Revision 81 and current Arena control requirements)\n",
        "**Authority:** This is a navigable, derived reading copy of adopted rules and explicit provisional implementation notes. Each source section is included verbatim below, retaining its own provenance and wording. Read the Revision 61 baseline first, then the effective supplements in this listed order; later supplements control only where they expressly amend or supersede earlier text. Revision 66 is historical and omitted from operative text; Revision 69 controls its Draw/Ready/Delay subject. The source files remain the archival provenance; edit those sources through an adopted decision, then regenerate this copy.\n",
        "**Known operative precedence:** Revision 63 governs authoritative spatial precision over R61 nearest-0.1 m commitment. Revision 64's universal one-second custody-only pickup is superseded by R71 strength-scaled hand pickup. Revision 65 adds generated-Arena perception. Revisions 67–70 govern Hold maintenance, Wrest/Touch, Draw/Ready/Delay and the zero-distance Disarm exception respectively. Revision 71 adopts Drop/Regrip and independently timed Bow Nock/Shoot with a two-second repeat-cycle floor. Revision 72 governs physical projectiles. Revision 73 governs current Action identities and catalog scope. Revision 74 adopts unarmed Parry/Break weapon, crossbow operation timing, Touch circumstances, provisional Pull and siege-engine physical models, and in-situ facing/posture plus two-handed Object-strike requirements. Revision 75 generalizes physical Grips and Rope state. Revision 76 adopts slack-to-taut inelastic capture and continued Rope constraints. Revision 77 adopts Bull Rush axial momentum transfer, unified Object readiness with fail-closed unknown preparation, and six-second Search of authored reachable Objects/areas; R76 Throw preparation/release timing remains in the Throw Action. Revision 78 adopts variable-membership inelastic axial Bull Rush collisions and states the Object-strike, armed-Parry attribution, and obsolete-Save disposition without inventing missing save provenance. Revision 79 simplifies Delay: it defers an existing completion or new initiation by one second without creating defensive allocation. PT-004 records owner-adopted Arena activation, target-free Search/Listen, Drop selection, and Object-strike target-category clarifications without changing their adopted mechanics. PT-022–PT-030 record intent-driven Arena movement, Action-associated melee approach, atomic Action replacement, obstruction-time progression, commitment controls, privacy, and display precision; PT-023 reuses native Touch reach for Follow; PT-031–PT-037 govern targeting, replacement, recognition and presentation; Revision 79 supersedes their provisional Delay strategy-pool question. Revision 80 adopts PT-038–PT-048 observer-owned state and movement evidence, categorical injury, native-receipt-backed Observation History, hover, title, and canonical Action-label presentation. Revision 81 adopts the north-zero clockwise native heading convention, PT-030's temporary non-Being Object occupancy passability, and Grapple's no-allocation opposed-check rule. The 2026-11-15 and 2026-11-18 adopted shield supplements govern shield variants. The current Arena tactical-controls and observation adoption note refines presentation and interaction with existing native Change Facing, Combat Strategy, observer evidence, and the valid map footprint without changing adopted Encounter resolution. All remaining R61 and R62 mechanics remain controlling unless expressly changed.\n",
        "## Source contents\n",
    ]
    for name in SOURCES:
        path = ENCOUNTERS / name
        parts.extend((f"\n---\n\n## Source: `{name}`\n\n", path.read_text(), "\n"))
    return "".join(parts).rstrip() + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(build())
    print(f"Wrote {OUTPUT.relative_to(ROOT)} from {len(SOURCES)} adopted sources")
