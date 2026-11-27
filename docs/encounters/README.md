# Encounters — adopted working package (Revision 73)

**Single consolidated operative read:** [Revision 73 consolidated adopted rules](operative-encounter-rules-r73.md). This derived copy includes the R61 baseline and each currently effective supplement through R73, including later shield adoptions, with source labels. The source documents below remain the provenance and edit authority. The copy excludes historical R66 as operative rules. R72 adopts the owner-approved physical-projectile rules while keeping Throw dispersion and collision thresholds marked provisional; R73 reconciles current Encounter Action identities and scope without inventing the unresolved crossbow timing or Pull force rules.

**Controlling rules:** [Revision 61 Markdown](encounters-working-draft-adopted-r61.md), subject to the limited adopted [revision-62 addendum](encounters-consistency-decisions-r62.md), [issue supplement](encounters-rule-issues-r62.md), [revision-63 spatial-precision clarification](encounters-consistency-decisions-r63.md), [revision-64 ground Pick up Action supplement](encounters-consistency-decisions-r64.md), [revision-65 generated Arena perception supplement](encounters-consistency-decisions-r65.md), [revision-67 automatic Hold-maintenance ruling](encounters-consistency-decisions-r67.md), [revision-68 simultaneous Wrest and willing-Touch ruling](encounters-consistency-decisions-r68.md), [revision-69 Draw, Ready, and Delay supplement](encounters-consistency-decisions-r69.md), [revision-70 zero-distance Disarm landing clarification](encounters-consistency-decisions-r70.md), [revision-71 pickup, hand-custody, and Bow timing ruling](encounters-consistency-decisions-r71.md), [revision-72 physical-projectile supplement](encounters-consistency-decisions-r72.md), [revision-73 Action reconciliation](encounters-consistency-decisions-r73.md), the dated [2026-11-15 multiple-shield passive-protection supplement](encounters-adopted-supplement-2026-11-15.md), and the dated [2026-11-18 shield capability supplement](encounters-adopted-supplement-2026-11-18.md).

Revision 61 remains the adopted baseline with the effective supplements listed above. R71 governs pickup, Drop/Regrip and Bow timing. R72 governs physical projectile aiming/contact, movement-based Dodge, Deflect, and the carried-shield Block exception. R73 governs current Action identities and catalog scope. The previous 2026-11-20 physical-archery proposal is historical wherever it conflicts with R72/R73; no unrelated proposed weapon tables or provisional crossbow span/load split timings are adopted. Collision thresholds and Throw dispersion remain provisional runtime parameters, not empirically calibrated constants. These rules do not certify the full gameplay acceptance matrix; consult the current implementation coverage matrix. Existing customary-unit tables and nonprojectile rules remain unchanged.

**Historical implementation/adoption packet (R71 now governs adopted items): [Arena hands and equipment](../design/U-ACT-FULL-003-arena-equipment-adoption-packet-2026-11-22.md).

**Historical proposal:** [Proposed physical archery revision and integrated Bows/Ammunition Tables](proposed-archery-revision-2026-11-20.md). R72 supersedes its projectile attack-roll and trajectory mechanics only where explicitly stated. Its unrelated proposed table changes remain unadopted. See the current [implementation report](../reports/U-ACT-FULL-003-physical-projectile-revision-report.md) for tested capability and unfinished acceptance gates.

## Compact package — latest of each document type

- **Pending, not adopted:** [proposed 2026-11-20 physical archery revision and revised tables](proposed-archery-revision-2026-11-20.md)

- [Adopted rules baseline](encounters-working-draft-adopted-r61.md), with the controlling [revision-62 addendum](encounters-consistency-decisions-r62.md), [issue supplement](encounters-rule-issues-r62.md), [revision-63 spatial-precision clarification](encounters-consistency-decisions-r63.md), [revision-64 ground Pick up Action supplement](encounters-consistency-decisions-r64.md), [revision-65 generated Arena perception supplement](encounters-consistency-decisions-r65.md), [revision-67 automatic Hold-maintenance ruling](encounters-consistency-decisions-r67.md), [revision-68 simultaneous Wrest and willing-Touch ruling](encounters-consistency-decisions-r68.md), [revision-69 Draw, Ready, and Delay supplement](encounters-consistency-decisions-r69.md), [revision-70 zero-distance Disarm landing clarification](encounters-consistency-decisions-r70.md), [revision-71 pickup, hand-custody, and Bow timing ruling](encounters-consistency-decisions-r71.md), [revision-72 physical projectile rules](encounters-consistency-decisions-r72.md), [revision-73 Action reconciliation](encounters-consistency-decisions-r73.md), [2026-11-15 multiple-shield passive-protection supplement](encounters-adopted-supplement-2026-11-15.md), and [2026-11-18 shield capability supplement](encounters-adopted-supplement-2026-11-18.md)
- [Revision-66 weapon-readying authority correction](encounters-consistency-decisions-r66.md) (historical provenance; current rule is revision 69)
- [Cumulative decisions through revision 60](encounters-consistency-decisions-r60.md) and [supplemental revision-62 decisions](encounters-consistency-decisions-r62.md)
- [Issue history through revision 60](encounters-rule-issues-r60.md) and [revision-62 issue supplement](encounters-rule-issues-r62.md)
- [Outstanding-only to-do](encounters-outstanding-todo.md)
- [Latest ES-041 analysis](es-041-strength-force-calibration-r60.md)
- [Latest skill audit R25](encounters-skill-specification-audit-r25.md)
- [Latest check inventory R22](encounters-check-inventory-r22.md) and [CSV](encounters-check-inventory-r22.csv)
- [Latest saving audit R7](encounters-saving-check-audit-r7.md)
- [Implementation checklist (older baseline)](encounters-implementation-checklist.md)
- [Revision 59 to 60 diff](revision-59-to-60.diff)

Past revisions excluded; existing older audits not revalidated.

After editorial modifications, run `python docs/encounters/tools/generate_outstanding_todo.py` and `python docs/encounters/tools/update_encounters_toc.py`. The TOC script currently defaults to the historical revision-60 document; the current adopted R61 document's TOC was already current.

Revision 60 additionally standardizes gravity at 10 m/s², defaults release height to Being body height with override, and recalculates the reference trajectory columns. Drag and wind are deferred to the later launched-projectile review.
