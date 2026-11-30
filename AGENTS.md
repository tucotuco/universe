# Universe development contract

This file is the concise repository entry point for engineering work. The detailed workflow is in [`docs/process/DEVELOPMENT-PROCESS.md`](docs/process/DEVELOPMENT-PROCESS.md); read the relevant sections when needed. Neither file changes simulation rules or authorizes work outside the user's request.

## Authority and orientation

- User-adopted rules and decisions govern simulation behavior; [`docs/encounters/README.md`](docs/encounters/README.md) identifies current Encounter authority. Code and tests establish implementation, not adoption.
- [`TASKS.md`](TASKS.md) is the sole live task, status and idea register. The current assignment defines its authorized outcome. Reports and archives are evidence, not competing authorities.
- At task start, inspect actual branch, HEAD, upstream, staged/unstaged/untracked state, relevant task IDs, assignment, rules, source and tests. Do not assume a handoff or report matches the checkout. Read additional history only as needed.
- Preserve on-demand resolution, Reality/Observation/Belief separation, persistent Object/Being identity, deterministic RNG, atomic rollback, observer privacy and adopted Encounter chronology. `npcgen` is independent; use its public interface and do not modify that repository without authorization.
- Persistence acceptance covers current published formats only: validate strict schemas, preserve identity and deterministic continuation, and reject unsupported legacy Saves with a clear version error. Obsolete Save compatibility and migration are not required.

## Deliver working outcomes

- Work toward the assignment's observable end-to-end result. Identify a minimum complete vertical slice, reuse existing implementation, then extend it to all acceptance criteria. A helper, isolated test, mock control or partial report is not completion.
- At independently green functional boundaries, run focused verification and make a small audited local commit where appropriate. Continue the same assignment while feasible acceptance work remains; do not create a new assignment to stop at a routine increment.
- Preserve previously accepted bounded Action scopes as durable `DONE` entries unless there is specific evidence of a regression, adopted rule change, incompatibility, erroneous prior evidence, or explicit owner scope expansion. A new variant does not reopen a different accepted scope; audit and state the evidence and reason before changing closure status.
- Ordinary coding, tests, integration, UI and debugging are not blockers. Interrupt only for a genuine missing adopted rule, authorization boundary, unavailable external dependency, incompatible requirement, user scope change, or hard execution interruption. Finish independent work first.
- On interruption, preserve verified commits and unrelated work. Record the cause and evidence, last known-good commit, exact remaining acceptance gaps, worktree/index safety, and next executable step in a durable continuation checkpoint when possible. A checkpoint is not acceptance. On resumption, verify Git and tests, then continue the same assignment without restarting design.

## State, safety and reporting

- Update only relevant stable IDs in `TASKS.md` at verified boundaries and closeout. Preserve one ACTIVE program, check `docs/ideas/inbox/` at start and before closeout, and keep DONE/PARTIAL/OPEN/BLOCKED evidence accurate.
- Preserve unrelated staged/untracked files and local data. Stage only reviewed paths; before every commit inspect the staged list and run `python tools/check_publication_safety.py --staged` (or document an equivalent). Never reset, clean or stash wholesale, modify independent repositories, push, or rewrite history without explicit authorization.
- Codex engineering verification is native tests, fresh-process Save/Load, production HTTP/session integration, shipped-JavaScript execution and deterministic continuation. Interactive browser walkthroughs, visual assessment and exploratory UI testing belong to the owner and are optional Codex work only when already authorized and operational without owner intervention. Do not request browser authorization or retry unavailable browser-control facilities. Record outstanding human-interface review as **OWNER VERIFY**; it is not a blocker to an otherwise complete engineering assignment. Distinguish engineering completion from final owner acceptance, and report only checks actually performed.
- For U-ACT-FULL-003 closeout, run `python tools/check_uact_delivery.py --report`. This structural gate checks the 65 Action IDs/statuses, execution timing, retained bounded DONE scopes, original archive hashes, and core persistence/R63 invariants; it supplements focused functional verification and does not certify gameplay acceptance.
- Every execution closeout records one status: `COMPLETE`, `BLOCKED`, `INTERRUPTED`, or `INCOMPLETE`. `INCOMPLETE` is not a voluntary stopping condition while independent authorized work remains. Before an interrupted/incomplete closeout, inspect available local session diagnostics read-only, evidence the cause or state that it cannot be established, preserve an exact continuation checkpoint, and never infer quota exhaustion without telemetry. See the execution-termination rule in the development process.
- Keep assignments specific to outcome, affected IDs, adoption/authorization needs and acceptance evidence. Link here and to the development process for standing procedure; do not copy universal boilerplate into every assignment.
