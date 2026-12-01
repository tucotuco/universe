# Engineering report archive

This directory preserves accepted bounded outcomes and earlier report history. `TASKS.md` remains the sole source for current task and program status. Archiving a report does not imply that its parent program or the global Action Completeness Gate is complete.

## Accepted evidence checked for U-ACT-FULL-003 delivery

| Milestone | Archived report | Accepted scope and evidence |
| --- | --- | --- |
| U-OBS-001 | [U-OBS-001-report.md](U-OBS-001-report.md) | DONE (bounded), recorded in current `TASKS.md`; the report details the remaining perception limits. |
| U-ACT-FULL-001 | [U-ACT-FULL-001-report.md](U-ACT-FULL-001-report.md) | DONE (bounded), current `TASKS.md`; 52-row Action coverage and ordinary shield equipment control only. |
| U-ACT-FULL-002 | [U-ACT-FULL-002-report.md](U-ACT-FULL-002-report.md) | DONE (bounded), current `TASKS.md`; single-shield passive protection only. |
| U-PER-SCALE-001 | [U-PER-SCALE-001-report.md](U-PER-SCALE-001-report.md) | ChatGPT accepted DONE under revised full-capability criteria on 2026-11-18; manual Chrome file Save/Open remains separate VERIFY. |
| U-SHIELD-001 | [U-SHIELD-001-report.md](U-SHIELD-001-report.md) | Coordinator accepted DONE within executable shield scope on 2026-11-18; this does not accept native Shoot. |
| U-ARENA-001 | [U-ARENA-001-report.md](U-ARENA-001-report.md) | Already archived in the 2026-11-13 historical sweep; current `TASKS.md` groups it within the bounded U-ARENA-001–005 foundation. No report was moved in the 2026-11-20 audit. |

The accepted seed reports were already archived, so this audit moved **zero** accepted reports and made no duplicate archives. U-ACT-FULL-003 now keeps a single concise active Phase 3 report at `docs/reports/U-ACT-FULL-003-phase3-playtest-delivery-report.md`. Superseded substantive reports, including incomplete intermediate reports, are archived here with their original contents; archival preserves evidence and does not imply full-program acceptance. The prior cumulative Phase 3 report is preserved as [history through 2026-12-01](U-ACT-FULL-003-phase3-history-through-2026-12-01.md). The accepted Phase 2 case-by-case disposition is [archived here](U-ACT-FULL-003-phase2-regression-disposition-20261130.md); its latest successful raw full-suite log remains ignored local evidence at `docs/reports/U-ACT-FULL-003-phase2-regression-final-20261130-r2.log`. `U-OPS-007` is OPEN in `TASKS.md`. U-REPO-001/003/004 appear only in the grouped DONE status and handoff provenance; no corresponding top-level report was present. The archived U-REPO-005/008/008C/010/012/013 reports are separate milestones and were not treated as evidence for those IDs.

## Archive workflow

The earlier 2026-11-13 report records the one-time sweep of 95 reports then present at the active top level: [archive sweep evidence](UNIVERSE-DOCUMENTATION-ARCHIVE-2026-11-13-report.md). New engineering reports belong in `docs/reports/` until explicit review and acceptance; then move them here with `git mv`, preserve scope and caveats, and repair maintained links. See the [report workflow](../README.md) and [development process](../../process/DEVELOPMENT-PROCESS.md).
