# U-ACT-FULL-003 — Phase 3: availability and Delay correction

## Objective and authority

Restore elementary scenario 00 gameplay and deliver the exact owner-requested interface. This is a bounded continuation of the sole ACTIVE program, not a new program or a broad reassessment. Follow root AGENTS.md and docs/process/DEVELOPMENT-PROCESS.md. Capture execution start before work. Recover current checkout, adopted rules, TASKS.md, latest consolidated report and scenario kit. Preserve accepted R77/R78 scopes except the specific Delay rule supersession below. No push, reset, clean, stash, unrelated changes, or manual authorization requests. Use existing authorized local execution mechanisms and reviewed isolated-index commits.

## 1. Reopened PT-031, PT-019/PT-022: actual availability

Owner reproduction: load current scenario 00, open player Being, Actions section, Show only available actions checked by default. Direct attacks displays Swing at Being and Thrust at Being, both gray and with an Unavailable label, despite a readied Dagger and perceived opponent. Previous reports claimed correction; do not repeat the workaround of displaying unavailable configurable rows under the available-only filter.

Distinguish availability (at least one lawful parameter combination exists in the current state, including lawful replacement of an unfinished Action) from completeness of a particular draft declaration. Use authoritative native eligibility/preflight, not a second invented ruleset in JavaScript. A missing user selection is not evidence that no lawful combination exists. A distant perceived target is not by itself grounds for refusing a melee declaration; preserve adopted approach and resolution-time reach. Account for dependent target/weapon/motion options, reservations and replacement. Do not conflate availability with guaranteed success. Read-only preview changes no time, RNG or committed state.

For scenario 00, with exactly one lawful target and Dagger configuration, populate the unique eligible choices automatically, so both ordinary Being attack buttons are enabled and bold green immediately on opening. If multiple choices exist, allow lawful configuration without a forced arbitrary target; an incomplete declaration cannot be submitted until complete. Keep independent parameters per Action. Available-only shows only genuinely available Actions; uncheck to inspect unavailable ones. Keep invariant total 65, and calculate actionable count from the same availability predicate used for filtering. Remove all visible Available/Unavailable status labels and redundant Target labels and button timing suffixes across all Action render paths; use enabled state and bold green versus gray text. Reasons and useful explanations remain below controls, not standalone status labels. Preserve existing group layout, section order and draft/Undo/Set/Commit semantics.

## 2. PT-035: owner-adopted simplified Delay

Superseding decision: Delay is simply a deferral of one second of completion of the current Action or initiation of a new one. No new distribution of defensive allocation; whatever was allocated (if any) remains allocated. No two modes of Delay, no new strategy pool, no new defensive bonus. A Being seeking defensive allocation should choose an appropriate defensive Action. Withdraw the proposed highest-melee-pool formula and the outstanding Delay pool question. Preserve existing restrictions on physically unpausable Actions unless a concrete conflict with the owner decision is identified and reported; do not invent pause mechanics for momentum-dependent or released-projectile activity. Delay is an ordinary one-second chronology operation; existing independent activity continues lawfully, no free extra action, no retroactive effects. Repeated Delay may defer again lawfully. Preserve identity, remaining active duration, allocations and resource semantics of deferred work. If no current Action exists, wait one second without adding defense. Do not implicitly cancel an existing Action when selecting Delay merely because ordinary replacement exists. Reconcile native declarations, validation, scheduler, persistence, Arena routes, composer and shipped UI; remove allocation selection and any nonzero new-allocation path (reject invalid stale inputs atomically rather than silently granting defense). No migration for obsolete saves is required. Document the owner decision in adopted source and regenerate operative reading copy, reconcile coverage and TASKS.md. Do not edit historical source text to pretend it never existed.

Exact visible button: `Delay`. Caption: `Defer completion of the current Action or initiation of a new Action by one second.` No textbox, allocation selector, mode selector or timing suffix. Test no-current-action waiting, existing lawful deferral with nonzero previously allocated defense, repeated deferral/resume, invalid allocation refusal, unpausable restrictions, deterministic current-format Save/Load. Keep 65 IDs; no extra Delay modes/IDs.

## 3. Acceptance: integrated delivered interface, not disconnected checks

Reproduce owner failure before correction and record root cause. Test final shipped page against actual regenerated scenario 00 via production server, with default fresh browser-session preferences. If an already authorized real browser is available use it; do not request authorization or retry permissions. Otherwise execute actual shipped JS with strict DOM and production HTTP integration; explicitly distinguish this from human browser/visual verification. Do not claim visual success based on harness. Verify rendered controls, not just internal metadata or mocked eligibility. Capture compact exact observed evidence in the current report for every row below, including failures; do not mark unrun checks PASS.

| Criterion | Required outcome |
|---|---|
| Load final scenario 00 | active, t=0, no implicit action |
| Open player Being | I. Actions first; default available-only checked |
| Swing at Being | enabled, bold green; no duration or status label |
| Thrust at Being | enabled, bold green; no duration or status label |
| Targets | unique eligible Tobe (Arena) automatically selected independently per Action |
| Weapon | Dagger offered/selected when uniquely lawful |
| Filter | every displayed Action available; unavailable actions hidden; total 65 invariant |
| All Action controls | no visible status/Target labels or timing suffixes |
| Delay | exact button/caption; no numeric or mode controls |
| Set Swing | native acceptance; stays open, title shows actual Action, target, remaining seconds and resolution boundary; time unchanged |
| Undo subsequent draft | preserves committed Swing |
| Advance | normal movement/attack progression; reach evaluated at resolution |
| Replacement | no Replace toggle; lawful replacement atomic, invalid replacement retains old action |
| Delay during lawful unfinished Action | deferral retains allocation and identity; no new defense |
| Save/Load | deterministic continuation including pending/deferred Action |

Include negative cases (no lawful target, no suitable weapon, multiple eligible targets, incomplete draft, target-specific parameter changes, filter unchecked, repeated popup renders). Check exact DOM text and enabled states and CSS classes/computed styles where supported. No false status from mere missing selection. Verify native/HTTP and shipped JS agree. Preserve observer privacy. Do not force a hit or manipulate scenario state to manufacture success.

## 4. Delivery and closeout

Run affected focused tests and nearby scheduler/Delay/availability/persistence regressions; no full suite unless material shared-primitive risk warrants it, with reason. Regenerate all 17 current-format starts after final source changes if fingerprints invalidate them; always run permanent fresh production HTTP Load/Save/Load delivery regression on final package. Preserve seven original historical projectile archives byte-identical. Run structural gate `python tools/check_uact_delivery.py --report`, diff checks and staged publication-safety audits. Keep one concise consolidated current Phase 3 report, archive superseded material as appropriate, TASKS.md sole status register. Record exact results, elapsed interval, commit hashes, blockers and whether real browser was exercised. Do not report COMPLETE if independently feasible required work remains. Return to OWNER VERIFY; no claim of owner acceptance. Preserve other outstanding issues (Follow uses following Being's reach; general geometry-dependent obstruction) for subsequent authorized work; do not broaden this increment to solve them.

Final Codex response follows permanent four-line format:

Verdict: <verdict> | Report: <path> | Tests: <summary> | Commits: <hashes>
Start: <ISO-8601 timestamp with offset>
End: <ISO-8601 timestamp with offset>
Elapsed: <ISO-8601 duration>
