# U-ACT-FULL-003 — Ranged combat completion (Throw, Deflect, Shoot)

**Project:** Universe (`~/Projects/universe` only)
**Install path:** `docs/assignments/U-ACT-FULL-003.md`
**Engineering report:** `docs/reports/archive/U-ACT-FULL-003-report.md`
**Invocation:** `Execute docs/assignments/U-ACT-FULL-003.md.`
**Coordinator authorization:** U-SHIELD-001 is ACCEPTED/DONE **within executable shield scope** after the 2026-11-18 final report; launched-missile production is expressly *not* accepted. Start the next dependency-ordered ranged-combat program only after verifying the actual checkout and safely reconciling the shield closeout. This assignment authorizes **no GitHub push** and **no new adopted mechanics**.

## 1. Finished outcome and boundaries

Deliver the broadest **real executable, integrated ranged-combat capability permitted by the adopted Encounter rules**, with particular attention to the existing native Throw flight route, Deflect, Shoot and missile/tower interception. A successful result is **native Action scheduling and simultaneous resolution, player-usable generated-Arena controls, observer-correct flight evidence, durable fresh-process Save/Load and reproducible representative combat scenarios**, not an Action catalog label, a fixture-injected projectile, an unexplained refusal or an isolated simulation demo.

The prior shield program established an independently testable shield-side missile obstacle, not a native Shoot producer. The final U-SHIELD-001 report finds adopted arrow launch velocity/flight-time and ammunition-release facts insufficient to implement Shoot faithfully. **Do not invent arrow speeds, flight-time tables, rates of fire, damage values, ammunition semantics, Deflect rules, or ballistic shortcuts.** First inspect the *actual currently adopted rules* and represented Object/weapon data. Implement any fully determined variants autonomously. Where a material choice really is absent, isolate the smallest precise rule decision in an additional file, with options, mechanical consequences and a recommended option marked **PROPOSAL / NOT ADOPTED**; continue independent, rule-determined work rather than blocking the whole program prematurely. No synthetic Shoot path passed only through authored test facts counts as live Shoot.

This is a substantive **ranged Action vertical slice**, not a general physics-engine project, passive shield reimplementation, a resumption of accepted native persistence engineering or a premature pass of the full Action-completeness milestone. Do not enlarge U-ACT-GATE-001, U-NET-001, or the independent NPC Generator or Geology projects.

## 2. Required startup and shield acceptance closeout

1. Read the actual root `TASKS.md`, development process (`docs/process/DEVELOPMENT-PROCESS.md` or checked-in authoritative location), `docs/encounters/README.md`, all operative revision/supplements for Shoot/Throw/Deflect, the complete existing Action coverage matrix and Action-completeness gate. Read `docs/reports/U-SHIELD-001-report.md` and `docs/reports/ACTIVE-PROGRESS.md` and inspect implementation/tests; the uploaded final report is guidance, **not** proof of later repository changes. Check branch/HEAD, `origin/main`, `git status -sb`, tracked/staged/untracked preservation requirements, pending ideas and unpublished history before edits.
2. Apply the **coordinator acceptance of U-SHIELD-001 as DONE (bounded)** to the sole authoritative `TASKS.md`, shield coverage matrix and derived `ACTIVE-PROGRESS.md` as necessary, unless an already checked-in reconciliation is correct. Archive accepted U-SHIELD-001 assignment and final report under the existing `docs/assignments/archive/` and `docs/reports/archive/` conventions **at the beginning of this new assignment**, maintaining source links and preserving all historical report evidence. Preserve existing accepted U-PER-SCALE-001 archives. Avoid duplicate moves/entries if already archived. Use audited, path-scoped commits.
3. Make **U-ACT-FULL-003 the sole ACTIVE program** after the shield closeout; maintain stable IDs `U-ACT-017` (Shoot), `U-ACT-022` (Throw), `U-ACT-029` (Deflect), and the shield/geometry entries. `U-ACT-GATE-001` remains **FUTURE / unpassed**, `U-NET-001` **DEFERRED**, and `U-PER-003` a separate manual browser **VERIFY**. No other program becomes ACTIVE by implication.
4. Inspect `docs/ideas/inbox/*.md` at the beginning **and again before the final `TASKS.md` commit**; reconcile each available pending idea into the register without treating it as authorized implementation, move only completed submissions to `docs/ideas/processed/`, and report Intake ID → task ID mappings and pending exceptions.

## 3. Implement the actual ranged Action capability

### A. Rule- and code-grounded variant inventory

Produce a concise source-linked matrix starting from adopted rules and the live code, covering at least:

- **Throw:** existing targeted generic Object and held-weapon routes, one-second interval movement/flight, hit/ordinary miss/d8 consequences, target movement during flight, collision/cover, equipment and ammunition custody, reach/range where specified, simultaneous arrival/defense, terminal Objects and durability.
- **Deflect:** authorization, timing, prerequisites, perception/awareness of the flight, physical path/reach, selected projectile and conflicting defenses, and actual native result; distinguish fully adopted but unimplemented behavior from underdetermined variants.
- **Shoot:** bow/launcher and ammunition identities; Draw/Ready/launch scheduling and release; represented velocity/time and path; projectile and observer evidence; arrival attack, target/miss/collision/cover, ammunition custody and post-impact state. Separate *what rules actually determine* from missing adopted input facts.
- **Cross-cutting:** planted tower first-panel stop and size-5 durability, other shield allocation/Active Block interactions, ordinary cover, movement-before-Action impact, continuous 3-D path rather than hex-cell guess, observer-private targeting, and independently reproducible Save/Load.

Do not implement an arbitrary “full” variant by silently assuming an uninterpreted Object has projectile physics. Distinguish the pre-existing shield-side *represented missile fixture* from a real native Shoot Action.

### B. Native Actions and real play paths

1. **Complete the largest rule-determined native ranged path first.** Reuse the existing Throw resolver, flight evidence/trajectory, selected projectile identity, atomic publication, impact settlement, equipment custody and shield interception rather than creating parallel systems. Expand Throw's executable supported variants and collision/defense cases where adopted inputs suffice. Reuse the existing tower panel and common-snapshot durability resolver.
2. **Implement Deflect for fully specified applicable projectile classes**, including incoming-flight evidence, legal declaration timing, real deflection outcome and non-retroactive simultaneous resolution. If the operative rules omit an indispensable detail, report the exact gap; do not substitute Block, Dodge, arbitrary hit chance or pre-scripted test-only resolution.
3. **Implement Shoot only to the extent the authoritative input and rule contract can actually support.** A working Shoot must have a real native launch producer (Action/Choice, bow/launcher and ammunition identity), physically represented release and flight, observable trajectory, arrival/target or cover resolution, and deterministic continuation. A terminal “missing adopted profile” refusal remains legitimate for unsupported variants, but **does not count as delivered Shoot**. If adopting new numerical/rule facts is necessary, place the minimal decision proposal in `docs/design/` (or the established decision-proposal location), label it unadopted, and keep `U-ACT-017` OPEN/BLOCKED as justified rather than inventing values.
4. Expose every newly executable legitimate variant through the **served generated-Arena HTTP/session UI**, with only observer-owned opaque targeting and prior-round flight handles. Preserve the separation of objective Reality from observed/last-known evidence. A player may not Deflect or shield-allocate against invisible future attacks. Provide accurate no-mutation refusal reasons for truly unsupported variants; do not call an inert button a working Action.
5. Preserve the one-second chronological postmovement/pre-Action snapshot, batch simultaneity, deterministic RNG, strict equipment identity, independent defenses, full rollback on failed publication, and the existing 3-D geometry representation. A moving target, simultaneous missiles, multiple blockers, tower panel damage/destruction, and mixed Throw/Shoot cases must not leak future facts or retroactively modify a simultaneous strike.

### C. Dependency decision standard

Seek user adoption **only** where an indispensable substantive rule is genuinely missing. For any blocker, give the precise checked-in rule citation, what is represented in data/code, why existing rules cannot resolve it, and **at most a few** labeled alternatives with distinct consequences. Prefer one short decision document to scattered chat questions. The document must not itself adopt the proposal or turn it into executable physics. If Shoot is blocked but Deflect/Throw can genuinely progress, finish and test those first. If no new runnable variant can be delivered at all, stop with an evidence-based blocker report rather than consuming an assignment on documentation churn.

## 4. Acceptance and verification

Provide real native and served Arena demonstrations appropriate to achieved variants. Include a deterministic scenario featuring a moving target, a launched/thrown projectile on an actually supported route, an observed vs unobserved defender, one or more planted tower panels, an intervening shield/Deflect choice where legal, and a simultaneous arrival. Do not force incompatible combinations into one contrived fixture; use small complementary scenarios with a shared source-linked matrix. For unsupported parts, state precisely why they cannot yet run.

Required evidence:

- **Genuine Actions:** accepted legal scheduling, publication, release, per-second in-flight state, observable arrival, damage/defense/cover, custody and final projectile status; negative refusal cases preserve all state and RNG. Evidence must trace real Action receipts, not only test-injected projectile facts.
- **Privacy:** same-round hidden attack vs prior-round known flight; opaque Arena handles; no player-only control exposes referee facts or creates automatic awareness.
- **Simultaneity and rollback:** common snapshot, first eligible blocker, no stacked protection, independent durability, movement-at-impact, publication-fault rollback and deterministic retry.
- **Persistence:** native Save before launch, during flight and before target/defense resolution; strict independent-process Load, continue and compare IDs, positions/flight, Outcomes/Events, target and shield HP, observer evidence, history, RNG and canonical current state. Keep existing legacy readers. At least one served HTTP/session Save/Load path for newly supported ranged behavior. Manual Chrome file-picker Open remains separate U-PER-003 VERIFY if still unproven.
- **Regressions:** affected Throw/shield/geometry/evaluation/settlement/perception/Atomic publication/Action scheduling cohorts, then an appropriately bounded integrated gate. The final shield report reports **194/194** action-evaluation+settlement and **18/18** native Throw tests; check local baseline rather than assuming those numbers still hold. Avoid routinely rerunning the expensive full persistence suite. Report commands, cwd, counts, elapsed time, failures and exact baseline attribution. Test names alone are not execution evidence.

**Acceptance classification:** Do not mark U-ACT-FULL-003 DONE merely for extending fixture-level projectile state, new controls that only refuse, or one Throw variant. For each adopted source variant say `PASS`, `PARTIAL`, `BLOCKED` (with exact missing rule), or `VERIFY` (manual only), and distinguish a bounded successful ranged increment from the future **complete** ranged program and U-ACT-GATE-001. Continue autonomously through multiple meaningful, internally verified commits until the authorized, actually executable work is finished. If the full promise is blocked on unadopted mechanics, leave the program ACTIVE/PARTIAL pending coordinator decision rather than asserting unconditional completion.

## 5. Authoritative task register, report and engineering practice

### `TASKS.md` integration (required)

- Before editing source, read repository-root `TASKS.md`, the checked-in development process and pending files under `docs/ideas/inbox/`, alongside authoritative rules, prior relevant reports and `git status -sb`, HEAD and branch. Affected IDs: **U-SHIELD-001**, **U-ACT-FULL-003**, **U-ACT-017**, **U-ACT-022**, **U-ACT-029**, **U-ACT-016**, **U-ACT-GATE-001**, **U-NET-001**, **U-PER-003**, and any existing specific geometry/coverage ID established from the actual register.
- Preserve all unrelated tasks, deferred ideas, stable IDs, other contributors' changes and historical DONE entries. Do not create an additional ACTIVE program. Register newly discovered dependencies only if they are genuinely distinct and cannot be represented by an existing ID; proposals remain ideas, **not** adopted rules.
- At each meaningful verified outcome and before the report, keep `TASKS.md` a compact **current-state register**, not a chronological development diary. Mark DONE only for explicitly accepted supported bounded scope; distinguish OPEN/PARTIAL/BLOCKED/VERIFY and update linked coverage. Update derived `docs/reports/ACTIVE-PROGRESS.md` with a brief “verified / remaining gates / blocker” view, not parallel task authority.
- Inspect `docs/ideas/inbox/*.md` at the beginning **and again before the final `TASKS.md` commit**; reconcile each available pending idea into the register without treating it as authorized implementation, move only completed submissions to `docs/ideas/processed/`, and report Intake ID → task ID mappings and pending exceptions.
- Review the `TASKS.md` diff and include reviewed updates in a path-scoped local commit. Report **Task IDs before → after**, idea mappings, and whether the register was actually committed. If status cannot safely be reconciled, explain and do not overwrite conflicts.

### Safe execution

- Work only in `~/Projects/universe`. **Do not edit** `universe-old`, `npc-generator`, `universe-geology` or other projects. Audit the entire pre-existing dirty/staged/untracked checkout including archival moves and ignored saves. Never use destructive reset, broad stage/commit, clean or unapproved stash. Preserve unrelated user workspace state byte-for-byte.
- Make **small, independently green, audited local commits** at meaningful boundaries, without interrupting for per-commit approval. Run focused/new tests before each. The 21 unpublished shield-era commits reported on 2026-11-18 were **not authorized to push**; verify current history and do not assume the count remains unchanged. **No push, rebase, force, remote change or history rewrite** without explicit new user authorization.
- Keep `docs/reports/ACTIVE-PROGRESS.md` current as a compact derived view during long runs. Complete independently feasible work before reporting; ask only for genuine adopted-rule decisions, external blockers or an irreconcilable state conflict.

### Engineering report: `docs/reports/archive/U-ACT-FULL-003-report.md`

**Problems first, accomplishments second.** Include (1) genuine missing rules, unsupported variants, defects/regressions and unresolved manual UI evidence, distinguishing them cleanly; (2) implemented native/served outcomes and exclusions; (3) variant-by-variant source-linked acceptance matrix; (4) reproducible Action/demo chronology, tests including exact commands/counts/timings, privacy, rollback and fresh-process results; (5) Git branch/SHA/unpublished range/preserved workspace and task-state/idea intake reconciliation; (6) concise **Where we stand** and recommendation for acceptance or the exact decision still required. Put lengthy traces or proposals in separate named files and list them in the report.

**Codex chat response contract — mandatory:** At completion, reply in **no more than four short lines**: outcome/status, one blocker line if needed, report path, and any other artifact paths. **No explanations, test tables, reasoning, implementation walkthrough, or narrative in chat**; all details belong in `docs/reports/archive/U-ACT-FULL-003-report.md` or linked supporting files. Do not create redundant chat updates during an autonomous run.

---

**Exact Codex invocation:** `Execute docs/assignments/U-ACT-FULL-003.md.`
