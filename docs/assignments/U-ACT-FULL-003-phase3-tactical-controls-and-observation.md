# U-ACT-FULL-003 — Phase 3 tactical controls and observation

Follow repository-root `AGENTS.md` and `docs/process/DEVELOPMENT-PROCESS.md`. Affected `TASKS.md` IDs: **U-ACT-FULL-003, U-ACT-039**.

Continue the sole active U-ACT-FULL-003 program. Phase 1 and Phase 2 remain accepted. Implement the owner's adopted Arena tactical-control and observation corrections in the current checkout. Preserve all 65 accepted bounded Action scopes, R63 authoritative precision, R79 Delay, current-format persistence, deterministic continuation, observer privacy, previous Phase 3 behavior, the seven original projectile archives, and unrelated repository work.

## Required outcome

1. Correct attack-only autonomous facing using the native facing Action when an otherwise eligible melee opportunity is not facing the observed target. Preserve native scheduling and do not reveal opponent intent beyond its observed Action.
2. Expose ordinary Combat Strategy allocation for melee Actions through Arena controls and validate the allocations using the adopted native rules and actual selected weapon/Being.
3. Remove the separate **Visible entities** section. Map hex hover lists all Beings and Objects currently perceived in that hex, including Objects known through custody/equipment associations. Use observer-owned evidence only; withhold hidden identities, stale current state, and unobserved properties. Refresh the listing after map/state updates and preserve marker selection.
4. Present Observation History as changes in observer evidence, not repeated whole-state samples. Keep native evidence, committed Action outcomes, attribution limits, observer privacy, current-format persistence, and deterministic continuation intact.
5. Correct Action capitalization, movement destination selector values, and displayed availability counts at their source so labels, selectable choices, and counts match the actual catalog and valid map footprint.
6. Implement the owner-adopted NPC Generator precision and birth-time requirements only within actual authorized repository write scope. Inspect the sibling repository read-only as needed. Do not modify an independently maintained repository without its required write authorization; report any unavailable exact requirement or authorization precisely.

## Acceptance evidence

- Reproduce relevant scenario 00 behavior before correction when feasible.
- Verify the integrated scenario 00 sequence through native session behavior and the actual shipped JavaScript: active time-zero state, available melee selection, Combat Strategy allocation, autonomous facing, attack resolution and observer-history result.
- Verify hex hover listing, custody associations, hidden/stale evidence exclusion, map/state refresh, pointer departure and marker click behavior with strict DOM-parent tests for the shipped JavaScript.
- Verify that the Action count equals actionable canonical rows; capitalization is consistent; movement selectors offer only valid destinations.
- Verify no-change Observation History boundaries do not create redundant rows and that meaningful evidence/outcomes survive current-format Save/Load with deterministic continuation.
- Use focused tests. Regenerate all 17 current-format scenario starts after the final source changes when compatibility fingerprints require it, and verify each through a fresh production server's HTTP Load/Save/Load path.
- Run `python tools/check_uact_delivery.py --report`. Do not run a full regression suite solely for this assignment.

## Reporting

Update `TASKS.md`, adopted rule/adoption documentation where behavior is adopted, and the concise current report `docs/reports/U-ACT-FULL-003-phase3-playtest-delivery-report.md`. Distinguish automated harness evidence, production HTTP evidence, sibling-repository authorization, and owner interactive review. Return to **OWNER VERIFY**. Do not push.
