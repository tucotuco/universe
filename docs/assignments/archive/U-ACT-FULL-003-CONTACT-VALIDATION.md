# U-ACT-FULL-003 — Validate and integrate ballistic contact evidence

**Repository:** `~/Projects/universe` only
**Program:** `U-ACT-FULL-003` — sole **ACTIVE/PARTIAL** program; no new program ID
**Install path:** `docs/assignments/U-ACT-FULL-003-CONTACT-VALIDATION.md`
**Companion:** `docs/design/U-ACT-FULL-003-coordinator-review-2026-11-19.md` (review observations, **NOT adopted rules**)
**Report:** `docs/reports/archive/U-ACT-FULL-003-contact-validation-report.md`
**Invocation:** `Execute docs/assignments/U-ACT-FULL-003-CONTACT-VALIDATION.md.`
**Authorization:** Scoped, internally green local commits. **No push, rebase, reset, history rewrite, or unrelated-repository changes.**

## 1. Purpose and acceptance boundary

Finish the **already assigned** rule-independent ballistic-contact foundation as a genuinely **tested native capability**, not just a new helper file. Verify correctness for real nonzero Encounter timestamps; connect the read-only query to a real native Throw and explicit stationary Object geometry; prove the same geometric evidence after a fresh-process native Save/Load. Keep actual attack/damage, collision stop, custody, cover, Shoot and Deflect behavior unchanged until separately adopted operative rules authorize them.

The user approved **design directions 1/1/1**, but **not** the proposed 50 m/s, four-second bow Shoot preparation, Deflect displacement formula/terminal stop, or general first-contact/durability/custody rules. `docs/design/U-ACT-FULL-003-mechanics-adoption-proposal.md` is a **PROPOSAL / NOT ADOPTED**. The companion coordinator-review file is an audit aid, not an adopted supplement. **The checkout's effective adopted Encounter rules are authoritative.**

**The correct geometry-and-contracts report has now been supplied:** `docs/reports/archive/U-ACT-FULL-003-geometry-and-contracts-report.md`. It records 37 passing tests (native Throw, spatial geometry, contact queries), ordinary native Save/Load equivalence, and scoped commits. Treat those as valid reported baseline evidence; **do not discard or rerun work unnecessarily**. Our source review nevertheless identified a likely elapsed-vs-absolute time error and an Action-ID/projectile-ID ambiguity not shown to be covered by the report. Inspect the checkout report/tests first, reproduce or disprove these issues, and strengthen only the missing verification. The older uploaded `U-ACT-FULL-003-report(1).md` is the *previous* Throw report, not the source for this assignment.

## 2. Inspect and preserve actual checkout

Read root `TASKS.md`, the actual development-process file, `docs/encounters/README.md` and effective adopted Throw/Shoot/Deflect/Missing/Strike-an-Object/physical-units/tower rules. Read the current assignment and previous report(s), current `docs/reports/ACTIVE-PROGRESS.md`, `docs/design/U-ACT-FULL-003-mechanics-adoption-proposal.md`, and relevant existing source/tests, including `src/spatial/ballistic_contacts.py`, `src/throwing.py`, `src/spatial/geometry.py`, native Save/Load, native Throw and Arena privacy. Verify branch, HEAD, upstream, remote tip if accessible, all staged/untracked/ignored work, and current assignment/archive layout. Preserve previously reported local saves and unrelated staged CAP/THROW operations. Do not blanket-add, reset, stash, clean or alter another project.

Archive the superseded `U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md` assignment once (only if the file is present and has been superseded), using established `docs/assignments/archive/` conventions and links; keep only `README.md` and this ACTIVE assignment at the top level. Do not re-archive material already correctly archived. Install/reference the companion design-review note as **non-authoritative**, checking for existing local versions first.

## 3. Deliverable A — correct, fully tested contact evidence

**First verify a suspected issue, then fix if confirmed:** The supplied `src/spatial/ballistic_contacts.py` computes box-face roots such as `(face - release_position.x) / velocity.x` in **elapsed time since release**, then clips them to the **absolute** interval `[flight.release_time, flight.impact_time]`. `ProjectileFlight.position_at(t)` and the panel branch appear to use absolute Encounter seconds. Establish the exact native time contract and test a projectile released at `t=14`, intersecting a narrow box around `t=14.3` while outside the box at the interval midpoint. If confirmed, consistently shift roots by `release_time` (or solve entirely in elapsed time and convert only at the public boundary); apply the same correction to vertical quadratic face crossings. A test that only releases at `t=0` is insufficient.

Check and fix any additional **real** issues discovered in the same contact primitive, including:

- Contact's `projectile_id` must genuinely identify the stable **projectile Object** rather than silently relabeling `source_action_id` as an Object ID. If the native flight model has only an Action reference, expose that reference honestly, or obtain the lawful Object ID; preserve compatibility deliberately and document the decision.
- Compare calculated entry/exit times and world positions with native `flight.position_at(t)`, including nonzero release times, nonzero vertical velocity/gravity, paths beginning inside a solid, boundary tangencies, no hit, multiple contacts, and ties. Guarantee finite numerical results and a documented precision policy; do not call binary64 arithmetic symbolically exact.
- Preserve deterministic nonphysical contact record ordering. Do not promote tie ordering into a physical collision winner.
- Refuse unsupported `Geometry3D` variants and incomplete/uncertain/moving placement history rather than treating a current position as retroactive. Require the **actual native caller** to certify stationarity for the whole evaluated interval; a manually constructed DTO alone is not proof.
- Compare a planted `OrientedPanel` contact to its already operative native shield/tower intersection without changing that special-case consequence.
- Query must be pure: no committed Action, Object, RNG, observer evidence, projectile custody, target HP, durability, history or Arena response changes from a diagnostic contact query.

**Strengthen the existing native demonstration:** The supplied report already describes a lawful native Throw, placed geometry, ordinary Save/Load and deterministic read-only query. Extend that test specifically to a **nonzero Encounter release boundary** and a fresh independent Python process: construct or resume a lawful Throw with an explicitly represented stationary `AxisAlignedBox` (and a separate tower panel case), advance into represented flight, query contact/no-contact in authoritative Cartesian coordinates, and repeat the query after native Save and **fresh-process** Load. Assert identity, time, entry/exit and world-space positions and equivalence of original/restored query results. Demonstrate that unsupported Object attack/collision outcomes still do not occur, and that private Object identities are not added to the served observer-facing UI. Run tests without relying solely on mocked ballistic objects.

Retain and run focused relevant tests (new contact unit/integration tests, native Throw, geometry, tower, atomic rollback, native persistence and served privacy). Stop short of full HTTP-inclusive suite unless a changed shared primitive materially requires it. Give exact commands, cwd, counts, outcomes and time in report; do not call interrupted suites passing.

## 4. Deliverable B — revise the proposed mechanics for a decisive user review

Review `docs/design/U-ACT-FULL-003-mechanics-adoption-proposal.md` against the effective rules and the companion coordinator note. Revise the **PROPOSAL** only where needed, with **concrete recommendation(s)** and concise worked cases, not an endless request for new research. In particular:

1. **Shoot:** distinguish weapon's adopted time **between shots** from proposed preparation/loading/release Action timings. Make launcher/ammunition ready/loading and atomic custody executable with one persistent arrow Object identity (no accidental second arrow on terminal placement). Explicitly label any initial Shortbow/Arrow velocity as a calibration **estimate**, test consistency against configured range/timing, and state unsupported pairings fail closed.
2. **Deflect/Missing:** disambiguate the d8 frame, target extent, margin and awareness evidence. Resolve or flag the proposed "redirect and immediately terminate" behavior: a projectile in flight should not automatically vanish/stop at a mathematical miss point without an explicitly adopted terminal rule. Demonstrate how the proposed deflected path/time continues or why an explicit terminal contract is desired; no unmodeled hit may be inferred.
3. **Object first contact:** articulate first-contact eligibility, non-hit obstruction vs deliberately targeted Object damage, simultaneous ties, attended-state applicability, continuity and terminal Object identity; retain tower special-case precedence. Do not infer generic physical collision from Object catalog dimensions or a display hex.

The user **has not approved** these proposed rules or numbers. Do not change operative Encounter source rules, `TASKS.md` to claim adopted combat consequences, or production Shoot/Deflect/general collision behavior. If a clean bounded recommendation still requires user preference, present **one minimal decision table with recommended defaults and clearly flagged alternatives**, not another broad inventory of gaps.

## 5. Closeout / mandatory project protocol

- Keep U-PER-SCALE-001 DONE, U-SHIELD-001 DONE (bounded), U-ACT-FULL-003 sole ACTIVE/PARTIAL, U-ACT-017 Shoot BLOCKED until adopted, U-ACT-022 Throw PARTIAL, U-ACT-029 Deflect BLOCKED, U-ACT-GATE-001 FUTURE/unpassed, U-NET-001 DEFERRED, and U-PER-003 a separate UI VERIFY unless **verified new facts** warrant narrower substatus changes.
- Root `TASKS.md` remains sole authoritative status/tasks/ideas register. `docs/reports/ACTIVE-PROGRESS.md` stays a short derived evidence/remaining-gates view, **not** a second backlog. Inspect `docs/ideas/inbox/*.md` at the beginning **and again before the final `TASKS.md` commit**; reconcile each available pending idea to an existing or stable new `U-IDEA-*` ID and move processed items only when committed. If no inbox exists, say so.
- Make a small number of **scoped, independently verified local commits**, preserving unrelated staged/untracked work. Run `py_compile`, relevant focused tests, and `git diff --check` on changed files. Audit scoped stage with the existing publication-safety check; **do not push**.
- Write a **new** problems-first validation report (distinct from the accepted-as-reported geometry work) at `docs/reports/archive/U-ACT-FULL-003-contact-validation-report.md`. It must distinguish independently tested geometry from production combat consequences; give the real proof for nonzero-time contact, native Throw integration, fresh-process equivalence, privacy, rollback where exercised, test commands/results and unsupported variants. Include task IDs before→after, idea-inbox status, assignment archive, Git SHA/upstream and exactly what remains for adoption. Cite and assess the geometry-and-contracts report without republishing its earlier tests as though newly run; do not reuse the generic Throw report.

**Codex chat reply: maximum four short lines** — `STATUS`, `BLOCKER/ADOPTION`, `REPORT path`, `OTHER FILES paths`. All explanations, test evidence and rationale go in files. Complete independently feasible work before reporting; no interim narrative.

**Exact invocation:** `Execute docs/assignments/U-ACT-FULL-003-CONTACT-VALIDATION.md.`
