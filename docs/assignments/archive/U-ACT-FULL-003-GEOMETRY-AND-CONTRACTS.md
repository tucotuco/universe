# U-ACT-FULL-003 — Approved ranged directions, physical-contact foundation and rule-ready contracts

**Repository:** `~/Projects/universe` only
**Program:** U-ACT-FULL-003 remains the **sole ACTIVE/PARTIAL** program; **no new task ID**.
**Install:** `docs/assignments/U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md`
**Companion approved-direction record:** `docs/design/U-ACT-FULL-003-approved-directions-2026-11-19.md`
**Report:** `docs/reports/archive/U-ACT-FULL-003-geometry-and-contracts-report.md`
**Invocation:** `Execute docs/assignments/U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md.`
**Authorization:** Scoped, internally verified local commits; **no push, history rewrite or publication**. No new numeric mechanics or otherwise unadopted consequences are approved by this assignment.

## 1. Coordinator decision and finished outcome

On 2026-11-19, the user approved **Option 1 in all three clusters** of `docs/design/U-ACT-FULL-003-decision-brief.md`: (1) per-launcher/ammunition Shoot profiles, (2) a continuous Missing/Deflect displacement and awareness contract, and (3) geometry-gated Object targeting/collision. The companion record fixes the **directions only**. The user explicitly did **not** approve unspecified values, release/custody rules, formulas or collision effects. Do not label the entire pre-existing proposal or all its details ADOPTED. The actual effective Encounter rules in this checkout govern mechanics.

**Intended delivered result:** (a) preserve the approved directions precisely in the repository, (b) build and demonstrate the highest-value *rule-independent* foundation for continuous ballistic contact with **explicitly represented** Object geometry using the existing projectile trajectory and identity model, (c) give the coordinator a concise, *fully specified and example-driven* proposed mechanics supplement ready for genuine adoption, and (d) maintain the existing working native Throw, shield, observer privacy and native fresh-process persistence without regressions. Do **not** fabricate a native Shoot, Deflect or generic Object hit when mandatory rules/facts remain unspecified.

Prior continuation finished the assignment-directory cleanup, preserved local Arena saves, and confirmed the Throw baseline; do not repeat the cleanup or move the saved files again. Its report is `docs/reports/archive/U-ACT-FULL-003-continuation-report.md`. The distinct existing proposal files remain proposal material pending precise adoption.

## 2. Verify authority, state, and preserve current work

Read current `TASKS.md`, `docs/process/DEVELOPMENT-PROCESS.md` (or actual authoritative path), `docs/encounters/README.md`, effective adopted Encounter revisions/supplements and the source sections for Throwing, Throw, Missing, Shoot, Deflect, Strike an Object, perception, physical units and tower panels. Read `docs/design/U-ACT-FULL-003-decision-brief.md`, `docs/design/U-ACT-FULL-003-ranged-rule-gaps.md`, the companion approved-directions record, current Action coverage matrix, `docs/reports/ACTIVE-PROGRESS.md`, and the two previous U-ACT-FULL-003 reports. Inspect native source and tests before deciding how to integrate. The *rules* outrank the approved high-level direction, which in turn does not settle unspecified mechanical details.

Verify `git status -sb`, HEAD, `origin/main`, changes staged by other work, ignored files, and untracked drafts; do not touch independent `npc-generator`, geology or other repositories. Respect current local archived assignment state. At the start of this phase, safely archive the superseded `docs/assignments/U-ACT-FULL-003-CONTINUE.md` using established `docs/assignments/archive/` conventions, update relevant README and task links, preserve content/links and keep exactly `README.md` plus this new active assignment at the top level, unless conflicting live work is found. Preserve prior unrelated staged U-CAP and U-THROW archive operations; do not blanket-stage/reset/stash/clean.

Keep `U-SHIELD-001` DONE (bounded), `U-PER-SCALE-001` DONE, `U-ACT-FULL-003` ACTIVE/PARTIAL, `U-ACT-017` BLOCKED, `U-ACT-022` PARTIAL, `U-ACT-029` BLOCKED, `U-ACT-GATE-001` FUTURE/unpassed, `U-NET-001` DEFERRED and `U-PER-003` separate VERIFY unless new actual evidence changes a *substatus*. `TASKS.md` alone remains the canonical current-state/tasks/ideas register; `ACTIVE-PROGRESS.md` is a short derived view. Inspect `docs/ideas/inbox/` at start and at task-register closeout; reconcile only real items.

## 3. Real physical-contact capability — build a reusable tested vertical slice

### Goal

Given an **already-lawful, existing** native thrown flight with an explicit continuous ballistic trajectory and an Object with **explicitly modeled continuous world-space geometry and placement**, determine whether/where/when the trajectory intersects the represented geometry, with deterministic contact ordering and identity. The result is *geometric evidence*, **not** an attack success, durability loss, projectile stop, cover rule, object targeting, damage, or authorization to expose hidden Object identities. Reuse current `ProjectileFlight`, `Geometry3D` and the exact planted-tower-path work rather than another projectile engine.

### Required behaviors where already supported by representation

- Work in authoritative metric Cartesian world coordinates, not display hexes, bounding cells, inferred geometry from length/width/height, or a sampled approximate line standing in for a ballistic path. Accept only geometry types whose intersection can be determined with a documented precision/termination policy; refuse unsupported shapes explicitly.
- Return a contact representation that can describe projectile ID, contact Object ID, path parameter or time, world-space position and contact ordering. Where the existing source supports a contact normal or entry/exit, include it; do not invent it. Treat two simultaneous paths and multiple objects deterministically; define stable non-physical tie-ordering for records without inventing which collision wins physically.
- Handle an Object changing position only with actually represented position history; do not treat a current position as retroactive geometry. If moving geometry is not supported, refuse it or explicitly restrict the query to a stationary Object on the represented interval.
- Use no target-directed success/damage calculation for this geometry query. Do not commit a collision, change Object/projectile custody, mutate target HP, or consume RNG. Preserve current planted tower shield **operative** cover rule as the separate, existing adopted special case.
- Expose private contact identities only to authorized internal evaluation. Do not add privileged IDs to the observer-facing Arena catalog/response. If a diagnostic interface is necessary, keep it non-player-facing or authorization-gated.
- Cover path nonintersection, entry/exit, boundary grazing, first vs later contacts, multiple Objects, deterministic ties, and conservative refusal for unknown shapes or motion. Ensure queries do not mutate committed state/RNG, survive appropriate save/restore of their existing underlying inputs, and reproduce in a second process if serialization is affected.

Do a bounded feasibility pass through the actual shape hierarchy first. If a full generic `Geometry3D` ballistic intersection requires guessing or unsafe approximations, **implement a well-defined supported subset** with a real test/demo, and explicitly refuse others. If there is *no* meaningful supported subset, do not manufacture synthetic pass cases: record the code-level obstacle and spend the remaining assignment on precise complete rule-contract proposals below. No endless investigation loops.

### Integration expectations

A compact executable example/test should construct actual represented Objects and a lawful native Throw, advance through real trajectory state, query the contact interface, and show reproducible world-space contact/no-contact without changing existing combat results. Test rollback or fresh-process continuation for any new persisted live facts; otherwise demonstrate that the query is derived, pure, and produces equivalent results after ordinary native Save/Load. Include the shipped tower panel as a compatibility check (its previous gameplay impact remains unchanged), and prove that no broad Object collision has silently been enabled.

## 4. Deliver one **mechanically complete proposal** for later user adoption

Produce `docs/design/U-ACT-FULL-003-mechanics-adoption-proposal.md`, labeled **PROPOSAL / NOT ADOPTED — NUMERIC AND OUTCOME RULES PENDING**. This should reduce the next coordinator decision to a short, well-defined approval or correction, rather than another catalogue of missing facts. Include an adoption-ready normative draft (plain-language wording suitable for `docs/encounters/`) for all three approved directions:

1. **Shoot** — An explicitly enumerated initial supported launcher/ammunition pair(s) selected from actual configuration; source-grounded *proposed* speed(s) or full flight profile and units; release at a specified Action boundary, timing and ammo ready/loading; stable ammo Object identity, transfer of custody and terminal handling through hit/miss/obstacle; chosen ballistic assumptions including drag/wind limitations; optional negative cases. Distinguish realistic estimates from adopted facts, and never infer projectile velocity from range alone without a documented model.
2. **Deflect/Missing** — An unambiguous 3-D direction frame and d8 mapping, explicit physical target extent/target-size source, proposed distance formula for miss margin plus target extent, trajectory redirection and terminal status; rigorous conditions for continuously certified *observer-owned* awareness over the relevant path interval, occlusion/unknown handling, Dexterity check and existing adopted timing/weight/armor limitations. Specify how moving targets and multiple interceptors resolve under one-second common-snapshot chronology.
3. **Throw at Objects / general contact** — Eligibility of explicit Object geometry, placement and target-size profile (no dimensional automatic inference); attended and unattended attack/durability/saving resolution anchored in already adopted rules; continuous first-contact precedence, projectile pass/stop/ricochet/lodging/custody semantics, cases of multiple simultaneous contacts and unknown shape/motion. Distinguish an attacked target from an incidental obstacle; preserve tower special-case precedence unless explicitly superseded by later adoption.

For each cluster, provide (i) **one recommended complete operative contract**, not just “specify X”; (ii) a worked numeric/identity/position example, with assumptions labeled; (iii) why it is plausible/coherent for the Universe model; (iv) exactly which pieces came from existing adopted rules versus newly proposed conventions; (v) impact on native Action/Choice scheduling, atomic settlement, privacy, history, replay and persistence; and (vi) any essential smaller alternative. Separate unknown empirical calibration from rule ambiguity. If a plausible value has no trustworthy basis in repository evidence, flag it explicitly as an estimate requiring adoption; do not smuggle it into production.

The user's approval of Options 1/1/1 is **not** approval of any values selected or recommended in this file. Leave production Shoot, Deflect, generic Object damage/collision and physically resolved Missing unchanged until adoption of their operative details. Do not silently edit the effective Encounter rules to include proposed formulas. Keep the existing decision brief as historical context, and link the new draft for next review.

## 5. Verification, commits, and problems-first report

Run focused affected geometry/Throw/tower/perception/evaluation/checkpoint/served Arena tests plus new pure-query and native integration tests, using a time-conscious approach; full suite only if a shared primitive change materially warrants it. Check `py_compile` and `git diff --check` on edited paths. Record exact commands, cwd, PASS/FAIL/ABORT, counts, timing and the limits of the tested routes; no manual browser claims. Test observer nonleakage, deterministic ordering, zero state/RNG mutation, moving-geometry refusal and accurate replay/persistence when relevant. Check current stage and scoped Git publication-safety before each small coherent local commit. No push.

Write **`docs/reports/archive/U-ACT-FULL-003-geometry-and-contracts-report.md`** with (1) **problems first**: source contradictions, unresolved numeric/outcome adoption decisions, implementation limits, test failures; (2) exact implemented runnable behavior vs pure geometry evidence; (3) source-linked PASS/PARTIAL/BLOCKED/VERIFY variant matrix; (4) commands, test counts and actual results, fresh-process evidence if claimed; (5) assignment archival/inbox/task-register reconciliation and Git SHAs versus remote; (6) concise **Where we stand** and a direct coordinator adoption recommendation referring to the full proposal. Keep `docs/reports/ACTIVE-PROGRESS.md` current but short. Do not call the whole U-ACT-FULL-003 program DONE or U-ACT-GATE-001 passed without real evidence.

**Codex chat reply: maximum 3–4 short lines** — status; blocker/required user adoption if any; report path; proposal/other artifact paths. **No explanations, tables, tests, reasoning or progress narrative in chat.** Complete independent work in the repository before reporting.

---

**Exact Codex prompt:** `Execute docs/assignments/U-ACT-FULL-003-GEOMETRY-AND-CONTRACTS.md.`
