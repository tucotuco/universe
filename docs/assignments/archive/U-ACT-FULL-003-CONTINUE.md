# U-ACT-FULL-003 — Ranged-combat continuation and decision-ready handoff

**Project:** Universe (`~/Projects/universe` only)
**Program:** U-ACT-FULL-003 remains the **sole ACTIVE/PARTIAL** program; this is a continuation, **not a new task ID or new ACTIVE program**.
**Install:** `docs/assignments/U-ACT-FULL-003-CONTINUE.md`
**Report:** `docs/reports/archive/U-ACT-FULL-003-continuation-report.md`
**Codex invocation:** `Execute docs/assignments/U-ACT-FULL-003-CONTINUE.md.`
**Authorization:** Scoped local commits permitted; **no push or history rewrite**. The coordinator has **not** adopted any proposed Shoot, Deflect, miss-destination, or collision mechanics.

## 1. Starting disposition and intended result

The reviewed `U-ACT-FULL-003-report.md` establishes a real native generic-Object Throw path with adopted Strength-table weights and 4–7 second preparation, observer-private generated-Arena controls, flight, shield interaction, and fresh-process Save/Load. The reported focused gates passed (Throwing 10, native Throw 20, settlement 46, paired continuation 2, and served Arena 1). **This is a bounded successful increment, not complete ranged combat.** The full Arena-persistence cohort was interrupted and must not be reported as passing or failing.

The remaining material gaps are **U-ACT-017 Shoot** (arrow/bolt speed/flight time and release/ammunition custody contract), **U-ACT-029 Deflect** (continuous Missing landing displacement and proof of requisite flight awareness), and **U-ACT-022 Throw** (generic Object targeting, non-tower cover/collision and precise miss landing). The first two have a checked-in `docs/design/U-ACT-FULL-003-ranged-rule-gaps.md` marked **PROPOSAL / NOT ADOPTED**. Read it; it is not authoritative.

**Finished outcome of this continuation:** (A) repository assignment-folder cleanup requested by the user, safely and without data loss; (B) the largest *additional native, actually playable* ranged/Throw vertical slice fully determined by adopted rules and *existing explicit* target/geometry facts, integrated through generated-Arena UI and strict fresh-process Save/Load; and (C) one short, consolidated, **decision-ready** document for whatever material rules still prevent Shoot/Deflect or complete Throw. If inspection establishes that no substantial lawful additional behavior is implementable without new rule adoption, **do not manufacture work**: deliver the cleanup and decision packet promptly with reproducible evidence, leaving the ACTIVE program PARTIAL.

## 2. Establish the live source of truth first

Read the current root `TASKS.md`, applicable `docs/encounters/README.md` and adopted revisions/supplements (especially Throw/Throwing/Missing/Shoot/Deflect/cover/perception), current Action coverage matrix, actual `docs/process/DEVELOPMENT-PROCESS.md` or checked-in authoritative equivalent, previous `docs/reports/archive/U-ACT-FULL-003-report.md`, `docs/reports/ACTIVE-PROGRESS.md`, and the existing ranged-gap proposal. Inspect source/tests, historic implementations for reuse, and `git status -sb`, HEAD, `origin/main`, staged/untracked/ignored files, and unpublished commit range. Do not treat the dated report as evidence of changes that have not landed in this checkout. Preserve the original report; this continuation has its own report path.

Keep exactly one ACTIVE program, `U-ACT-FULL-003`, unless subsequent explicit coordinator authorization changes it. Preserve stable task IDs and status distinctions: `U-SHIELD-001` DONE (bounded), `U-ACT-017` BLOCKED, `U-ACT-022` PARTIAL, `U-ACT-029` BLOCKED, `U-ACT-016` as actually verified, `U-ACT-GATE-001` FUTURE/unpassed, `U-NET-001` DEFERRED, `U-PER-003` separate manual UI VERIFY. Read `docs/ideas/inbox/*.md` at start and before the final `TASKS.md` commit, reconcile only files actually present, and record mappings/exceptions. `TASKS.md` is the **sole authoritative** tasks/ideas register; `ACTIVE-PROGRESS.md` is a compact derivative.

## 3. Perform the explicitly requested assignment-folder cleanup

Inspect the actual `docs/assignments/` contents and existing `docs/assignments/archive/` conventions before moving anything. On the inventory previously supplied by the user, the top level included seven `U-PER-SCALE-001-*.md` historical increments, `U-SHIELD-001.md`, `U-SHIELD-001-FINALIZE.md`, `U-ACT-FULL-003.md`, `README.md`, `universe-arena.json`, and `universe-arena.uarena`. The new continuation assignment supersedes `U-ACT-FULL-003.md` as the **active instruction**, not the program or its report.

- Move historical assignment Markdown files into the established archive **only after** verifying that their content is safely preserved and no equivalent archive already exists. Archive the superseded `U-ACT-FULL-003.md` as a *prior assignment phase* while the program continues. Keep links in `TASKS.md`/README/current documents valid; never overwrite different archive content or discard historical evidence. Do not move an assignment another contributor is actively running.
- Inspect the two `universe-arena` files to identify whether tracked/untracked/ignored, live session data, and any private information. Move them to an appropriate **non-published** saves/data location only when safe, preserving bytes and provenance. Do **not** commit or publish private session files or move an active file whose owner/purpose is uncertain; record a precise exception instead. Do not use a destructive cleanup command.
- Target top-level contents: `README.md` and the **current** `U-ACT-FULL-003-CONTINUE.md`, subject to independently verified concurrent work. Confirm and report the post-cleanup listing and any exceptions; no assumption that the previous execution completed this request.

Use scoped path staging and short coherent commits; preserve unrelated pre-existing staged archival operations and untracked drafts byte-for-byte. Do not broadly `git add`, reset, clean, stash, rebase or push.

## 4. Maximize real rule-determined ranged capability

First map remaining real native Throw/geometry paths against *specific adopted mechanics* and *specific existing represented facts* (Object identity, physical extent when explicitly modeled, target/attended status, line/path, terminal custody, shield and panel state). Prioritize **legally determinable** high-value behavior (e.g. Object targeting or cover where the actual target extent and collision semantics already exist) rather than cosmetic buttons, artificial fixture missiles, or another abstract inventory. Decide whether the represented physics and rules are sufficient **before** committing implementation to that variant.

Where fully determined, finish one cohesive end-to-end native Action/Choice route, generated-Arena observer-safe opaque controls, timing, atomic arrival/settlement, ownership/terminal state, rollback, deterministic Replay, and strict independent-process Save/Load. Reuse current Throw and tower-panel mechanisms; do not introduce a parallel projectile engine. Prove moving target/nonretroactive arrival, multiple simultaneous arrivals/defenses where applicable, and no targeting of observer-unknown entities. If a rule or geometric fact is genuinely absent, refuse it without mutating state or RNG; label it BLOCKED/PARTIAL with the smallest exact missing input rather than inventing Object hitboxes, miss distance, obstacle semantics, arrow speed, ammunition conventions, or Deflect outcomes.

**Shoot:** No native success claim without genuine scheduled release from a bow/launcher, correct ammunition Object custody, represented flight, observer evidence, and target or first-obstacle consequence. Do not turn the shield-side injected-missile fixture into a pretend Shoot Action.

**Deflect:** No native success claim without an adopted landing displacement and required observer awareness/eligibility. Do not substitute Block/Dodge or a fabricated defense check.

**Missing/cover:** Do not deduce physical extent from display hex occupancy, replace continuous geometry with a grid-cell guess, or treat the recorded d8 miss direction as a fully resolved landing position.

If no important new playable variant can be faithfully completed after bounded rule/code investigation, stop implementation and supply a concise user-decision packet. The purpose of the project is executable, causally coherent behavior, **not a growing stack of blocked partial prototypes**.

## 5. Consolidate the decisions that genuinely require adoption

Update the existing `docs/design/U-ACT-FULL-003-ranged-rule-gaps.md` **without adopting it** and produce a **one-page-or-so coordinator decision summary** at `docs/design/U-ACT-FULL-003-decision-brief.md` marked `PROPOSAL / NOT ADOPTED`:

1. For each indispensable outstanding Shoot/Deflect/Throw choice: quote or link exact rule section; state implemented current facts; isolate exactly why the existing rules cannot decide the result.
2. Give no more than **2–3 genuinely distinct** options per blocker, mechanical consequences (timing, collision, identity, observation, determinism, persistence), and a **clear recommended choice** compatible with the original Encounter/world goals. Distinguish a missing *numerical physical input* from a missing *rule* and from merely unimplemented code. If a question can be solved correctly from current source, implement it rather than solicit approval.
3. Group coupled choices to minimize separate user answers. State precisely what implementation becomes feasible after each adoption. Do not silently promote any proposal into `docs/encounters/` or executable behavior.

This document must make it possible for the user to decide the smallest number of genuine rule questions in the next coordinator review, without combing through the entire codebase.

## 6. Verification, task state, report and final chat

Run affected focused tests (existing Throw, shield/tower, geometry, settlement, observer controls, checkpoint, and new native/served tests), relevant nearby regressions, `py_compile`, `git diff --check`, and at least one newly relevant **fresh-process** continuation if implementation changes. Record exact commands, cwd, counts, durations, and failed/aborted runs honestly. A long full persistence suite is not mandatory; the previously interrupted run is neither passing nor failing evidence. Verify negative unsupported choices leave full state/RNG untouched and simultaneous outcomes use a common post-movement/pre-Action snapshot. Do not claim manual Chrome Save/Open unless actually exercised.

Maintain `TASKS.md` as a **current-state** register (not chronology), and `docs/reports/ACTIVE-PROGRESS.md` as derived verified/remaining gates; preserve one ACTIVE program. Use small audited locally verified commits. No push/history rewrite. Independent NPC generator, geology and other repositories remain untouched.

Write **`docs/reports/archive/U-ACT-FULL-003-continuation-report.md`**, *problems first*, then (i) runnable outcomes and exact limitations, (ii) source-linked PASS/PARTIAL/BLOCKED/VERIFY matrix with real action vs fixture differentiation, (iii) native/served/fresh-process/rollback/privacy evidence and test commands, (iv) assignment cleanup inventory/archival and save-file handling, (v) `TASKS.md` before→after and inbox mappings, (vi) Git SHA/local-vs-remote status, (vii) concise **Where we stand** and exact recommendations requiring coordinator adoption. Put detailed traces elsewhere and list their paths. Preserve the original `U-ACT-FULL-003-report.md`.

**Codex chat response — maximum four SHORT lines:** status; blockers requiring a decision; report path; other artifact paths. **No explanations, tables or engineering narrative in chat.** Complete independently feasible work before responding.

---

**Exact invocation:** `Execute docs/assignments/U-ACT-FULL-003-CONTINUE.md.`
