# U-OPS-001 — Install the durable Universe Codex operating contract

**Status:** Documentation-only process maintenance; **not** a second ACTIVE program. U-ACT-FULL-003 remains ACTIVE/PARTIAL, and its original full acceptance criteria remain unchanged.

**Install in:** `docs/assignments/U-OPS-001-OPERATING-CONTRACT.md`  
**Report:** `docs/reports/U-OPS-001-operating-contract-report.md`

## Objective

Make Universe's long-standing engineering collaboration rules reliably available to Codex at the start of future repository sessions, without repeatedly copying them into assignments or growing context unnecessarily. Implement a concise repository-root `AGENTS.md` plus a minimal reconciliation of the existing `docs/process/DEVELOPMENT-PROCESS.md`. This is a bounded documentation operation, **not** permission to change gameplay or resume the projectile implementation in this execution.

The impetus is two consecutive **NOT YET ACCEPTED** U-ACT-FULL-003 reports despite ordinary engineering work remaining feasible. The latest report (`docs/reports/archive/U-ACT-FULL-003-physical-projectile-completion-report.md`) confirms no native Deflect/Arena control yet and only narrow profile-based native collision integration. Do not turn these facts into claims that the implementation has been completed or that a usage-limit event caused either interruption.

## Input and authority

- `docs/process/Universe-AGENTS-proposed.md` — short root-instruction candidate, **not** already adopted.
- `docs/process/Universe-process-amendment-proposal.md` — process changes, **not** already adopted.
- Current root `AGENTS.md` or `AGENTS.override.md` if present; any nested or global Codex instructions discoverable from the checkout.
- Current `docs/process/DEVELOPMENT-PROCESS.md`, root `TASKS.md`, adopted `docs/encounters/README.md`, and the current U-ACT-FULL-003 reports/assignments for factual context only.

**Precedence:** owner-adopted simulation rules > implementation evidence for actual state > `TASKS.md` for project status > current authorized assignment for work scope. `AGENTS.md` and the process document govern operating method, **not** combat rules. Preserve any later local process changes. Do not replace the current process file with an older candidate.

## Required work

1. Check working tree, HEAD, branch, tracked/untracked files and existing staged changes. Preserve unrelated staged CAP/archival operations, untracked user files, saves, `legacy/`, backups and independent `npc-generator`. No resets, wholesale stashes, cleans, history rewrite or push. Inspect any existing root or nested `AGENTS` instructions and their precedence.
2. Reconcile the proposed root instructions with existing local instructions. Create or minimally amend repository-root `AGENTS.md` so it remains short (target approximately 500–700 words), nonduplicative and automatically discoverable by Codex. Keep high-value invariants: actual executable outcomes first; ordered independently working vertical slices; tested small audited commits; focused-before-broad testing; truthful status and browser evidence; exact interruption cause when known or `unknown` when not; safe resumption; no unauthorized Git publication; owner rule authority and TASKS single-register semantics. Do not demand an impossible guarantee of continuing through external usage/tool limits.
3. Amend the existing `docs/process/DEVELOPMENT-PROCESS.md` **surgically**, rather than replacing it. Preserve established owner/project/process rules and idea-intake protocol, but remove the instruction to duplicate a full mandatory TASKS boilerplate clause in every new assignment. New assignments should reference root `AGENTS.md` and the detailed process as needed and add only *assignment-specific* targets, impacted IDs, acceptance evidence and report path. Preserve the full underlying TASKS duties in the standing contract and process.
4. Define an interruption/resumption contract: if incomplete, document verified/unknown termination cause, evidence, last green commit, uncommitted state, original acceptance gaps and exact next step; never classify ordinary remaining code/UI/test work as a blocker. At restart, inspect actual checkout and resume the **same** ACTIVE assignment. Explicitly state that a clean progress report does not itself fulfill acceptance.
5. Check for contradictory duplication, broken Markdown references, unexpected `AGENTS.override.md` shadowing and accidental expansion of the instruction text. Confirm, to the extent this Codex environment allows, that root `AGENTS.md` will be loaded in a **fresh subsequent** Codex invocation. Do not make a speculative claim that the currently running agent reloaded newly created root instructions mid-turn.
6. Keep `TASKS.md` and the operative Encounter rules untouched except for an essential, minimal link correction if justified by observed repository state. Preserve U-ACT-FULL-003 ACTIVE/PARTIAL and reports; do **not** archive unaccepted work or open a competing ACTIVE program. The two proposal files may be removed **only after** their contents are safely incorporated and only if they were installed by this assignment and do not contain independent user changes.
7. Run documentation/link and `git diff --check` verification and the usual scoped staged-publication safety audit (if available). Make one small audited local documentation commit, without including unrelated staged paths. Do **not** run large game test suites for docs-only changes.

## Acceptance

- One concise authoritative root `AGENTS.md` that preserves local existing instructions and accurately directs Codex to current process, `TASKS.md` and rules.
- The **existing** process document updated without duplicate second authority or lost task/idea rules.
- The root instructions require independently working vertical slices, persistent acceptance status, bounded testing, safe continuation and explicit incomplete-stop diagnosis.
- Existing U-ACT-FULL-003 remains ACTIVE/PARTIAL; no combat code or rules changed; unrelated changes preserved; no push.
- A short report at the specified path lists changed files, instruction loading/precedence check, verified checks, exact commit, any genuine conflicts, and the next action: **resume U-ACT-FULL-003 with native readied Deflect and an executable Arena route, using the established comprehensive acceptance criteria**.

## Future assignment economy

After this installation, new implementation assignments should contain (a) the user-visible objective, (b) authoritative domain rules specific to that objective, (c) ordered executable acceptance slices and exclusions, (d) impacted TASKS IDs, and (e) the report path. Do **not** repeat the standing Git safety, idea intake, reporting, stop/continuation or generic test discipline verbatim. Preserve all these duties in root AGENTS + the existing process.

## Invocation

`Execute docs/assignments/U-OPS-001-OPERATING-CONTRACT.md. Documentation-only operating-contract installation; leave U-ACT-FULL-003 ACTIVE/PARTIAL. No push.`
