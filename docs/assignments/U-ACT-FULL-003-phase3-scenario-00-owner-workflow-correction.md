# U-ACT-FULL-003 Phase 3 — scenario 00 owner workflow correction

## Authority and objective

Continue the sole ACTIVE program U-ACT-FULL-003 under AGENTS.md and the permanent development process. R85 remains operative, including R84 armor selection and runtime Attack DC. The owner has reported recurring regressions after the PT-103–106 delivery. Restore the actual owner-facing workflow, not merely native metadata or mocked DOM behavior. Scenario 00 only; no access to scenarios 01–16 or their dedicated tests, no full integration suite or broad delivery gate. No NPC Generator changes or push. Keep the deferred append-only history, compact identifiers and native integer centimetre/centisecond migration deferred. Display formatting is not a reason to migrate authoritative representation.

Archive the superseded runtime-dc-and-persistent-audio assignment verbatim (12,568 bytes, SHA-256 a68b3ded2e2c152f5571c4ea328b380983320e4227f23e50610567b5310c68cc). Preserve unrelated repository work; use audited isolated scoped commits if genuinely feasible, report actual blockers otherwise. TASKS.md remains the sole authoritative register. Keep current report concise; distinguish historical evidence from current runs.

## PT-107 — Header, controls and pause semantics

Remove the visible Encounter name label, retain naked name textbox and accessible name. Reduce Attack DC textbox width to approximately 14% of current rendered width, retaining usable numeric input and validation. Move Cheat / diagnostic mode checkbox and label below the map, preferably alongside Objective Reality below Observation History, not above map. Remove entire section containing “Local generated Arena. The checked-in starter profile places ordinary combat Objects on distinct ground hexes. No Encounter starts until Generate Encounter succeeds.” Preserve actual generation/load behavior.

Audit Pause current action and Resume paused action controls against current operative rules. Explain exact eligibility, effect on remaining duration, commitment identity and resources, difference from Delay, and Save/Load. Do not allow strikes, Charge, spellcasting or other nonpausable Actions to pause. Present controls only when applicable, with concise explanations; no new pause semantics without owner adoption. Preserve ordinary Action replacement. Verify actual rendered header and controls.

## PT-108 — Explicit human-readable Objective Calculation Ledger

The owner rejects generic dictionary dumps and wants the exact hierarchical multiline presentation previously supplied. One numbered Action group, not numbered fields. Use an explicit renderer selecting actual applicable recorded operands, not recursive traversal of native mappings, lookup tables, configuration dictionaries or raw JSON. Most important information first. The following is the owner's supplied hierarchy and illustrative original values; do NOT hard-code obsolete DC-zero or mixed penetration results. Populate from actual native committed results, using corrected terminology and R84/R85 mechanics. Omit irrelevant fields and duplicate aliases, not applicable zero values needed to explain results.

```text
1. [t=3 s] Tobe Swing → Tobe (Arena) using Dagger · hit for 2 points
  Strategy: attack 1, defense 0, timing -1 s (1 point), extra damage 0
  Action duration: 3 s; Distance to target: 0.92 m
  Rolls:
    To hit: 1d20 = 4; Weapon damage: 1d4 = 2;
  Outcome: hit for 2 points
    Hit parameters:
      Base attack DC [actual]; Effective attack DC [actual];
      Attack roll [actual]; Attack level [actual]; Defense level [actual];
      Modified attack roll [actual]; Margin of success [actual];
      [Applicable independent roll/DC modifiers, weapon damage dice,
       penetration types and selected type, critical/extra damage if applicable]
    Effects:
      Studded leather armor:
        [Incoming damage, hardness, stopping power, passed damage];
        [Armor durability damage];
      Target:
        [Being name and actual body damage, including critical bypass if applicable];
        [Applicable condition, HP and saving throw consequences]
```

Indent by two spaces per level; preserve physical line breaks in UI, use pre-wrap or equivalent; one numbered entry per Action, not an unstructured wall of text. Expand/collapse may remain but expanded entry must match hierarchy. First line includes actual total damage to Being (ordinary body plus critical bypass, without counting armor loss or double counting); distinguish miss, zero-damage hit and other outcomes. Fatal state-setting effects must not be misleadingly represented as ordinary dice damage. Use actor/target event-time designations. Provide both Beings' objective traces independently of Cheat. Observation History remains observer-owned. Preserve separately downloadable one-numbered-physical-line-per-Action text export (previously adopted), with same relevant facts and terminology. Do not silently discard actual calculation operands; capture missing ones at resolution in optional diagnostic ledger rather than inflating structural history. No rerolls or reconstruction from current mutable state. Audit Effective attack DC versus Effective attack difficulty, retain only former if equivalent, otherwise explain actual distinction using rules vocabulary. Remove redundant raw dictionaries and zero-valued irrelevant parameters. Misses must not show unrolled damage dice as actual rolls. Include complete applicable Coup de grace trace (PT-113).

## PT-109 — Consistent display precision

Use shared formatting for every local spatial coordinate, distance, reach, weapon dimension in Arena UI, hover, history and ledger exports: metres with exactly two decimal places for distance and coordinate values; label target distance as “Distance to target” when center-to-center distance is meant. Include units. Audit actual emitted text, including nested diagnostic values; do not merely test formatter in isolation. Example 0.9204758265291496 -> 0.92 m, 1.1790405405405404 -> 1.18 m, 4 -> 4.00 m. Preserve existing whole-second history display and R63 native precision; no native integer migration. No rounding of values used in calculations. Report any other physical quantities with their appropriate units and concise precision; never change actual dice/integer counts.

## PT-110 — Live combat audio, not Preview alone

Owner verifies all Preview sounds work; successful damaging attacks still silent. Trace the actual production-browser path from committed hit/HP crossing through observer feedback event, HTTP delta/cursor, outer and inner state rendering wrappers, deduplication, mute, audio context and selected source to connected output. Compare with known-working earlier implementation if available; establish exact root cause, not speculation. Preserve working Preview, layout, custom WAV configuration and portable Save/Load. Verify actual live player-hit and arena-hit events in both directions using normal scenario 00 gameplay and configurable DC where useful; no fabricated events as sole evidence. Verify armor-only/zero-body-damage perceptible hit, below-zero crossing once, and simultaneous hit/crossing independently. Real browser non-silent output signal from live combat (not Preview alone) is required evidence where authorized; disclose any actual browser access blocker and never claim physical listening without hearing. Mute suppresses cues; Load/rerender silent; failures visible. Add regression specifically guarding the failed live path including cursor/wrapper interaction. No hidden opponent facts via ordinary feedback.

## PT-111 — Designation editing and observation names

Owner again finds no name editing in Being popups. Restore actual visible editable name field in both Player and Arena Being dialogs. Player edit applied via Set/Commit, no redundant own Save/Cancel; opponent observer-owned designation edit via its adopted separate Save designation mechanism. Verify actual browser popup appearance and editing, not simply existence of JS function or metadata. Update title, map/hover, current target labels and new Observation History/Ledger entries. Use actual Player Being name rather than “You” in Observation History, including incoming attacks and equipment associations. Preserve stable native identities and historical event-time names, no retrospective renaming of committed history. Observer designation must not rename objective opponent identity unless adopted rules explicitly authorize; objective diagnostic can identify known designation without changing Reality.

## PT-112 — Strategy retention across successive Actions

Owner requires reuse of prior combat allocations between Actions unless no longer valid. Preserve last selected lawful Attack, Defense, Timing (actual reduction and cost), Extra damage values as the starting draft for next applicable Action, including after completion, reopening, rerender and new declaration. Retain committed values/highlight during execution as already required. When Action/weapon/abilities/pool change, retain still-lawful allocations; invalid settings must be visibly identified and corrected by player before declaration, not silently redistributed or submitted. If policy requires clearing invalid fields, clearly indicate which and why; no arbitrary redistribution. Respect category caps, nonlinear timing cost and shared pool; no overspending, no double charging, no mutation of committed allocations. Do not auto-repeat Action merely by remembering allocations. Verify two successive Swing declarations without manually reentering legal allocations, including exact owner workflow Set/Commit/advance/reopen, replacement with different legal limits, and Save/Load where draft preference is persisted. Keep draft preferences distinct from authoritative commitments.

## PT-113 — Observed state and complete Coup de grace workflow

Owner observes Arena Being at -1 HP but bar reads “Observed injury: Heavily wounded.” Use “Observed state:” and appropriate observed consciousness/life state when that state is evidenced, e.g. Unconscious if the operative rules and actual native condition establish it; verify exact zero/negative HP, stabilization and death semantics from adopted rules rather than assume every negative HP Being unconscious or dead. Injury severity may be secondary; do not leak exact opponent HP or hidden conditions into ordinary view. Preserve Player exact HP hover.

Recover all earlier Coup de grace requirements from operative rules and previous sustained-gameplay assignment/PT-082/PT-083. Do not restrict this to a single isolated native unit test. In actual Arena popup, eligible helpless/undefended target, automatic critical hit, ordinary weapon duration, lawful Timing options (e.g. 4 s -> 3 s with one point if eligible), no Attack benefit to automatic hit. Verify actual UI timing selector, retained allocations, current Action title and target, countdown and resolution boundary, Set/repeated Set/Commit single commitment and reservation, no duplicate strategy spending/receipts. Explain ordinary damage, armor/shield effects, separate additional critical weapon die bypassing protection, total body HP consequence, and if target survives applicable Fortitude DC 10 + damage, actual roll/modifiers/result, survival or death; verify actual adopted rules for exact damage operand and fatal state. Include all applicable values in Objective Ledger with plain-language critical bypass explanation and Observation History when perceptible. Never force death or invent roll.

NEW owner requirement: Coup de grace targeting out-of-reach helpless Being must initiate the same lawful tracked approach used by ordinary melee and orient toward target, including in-place facing correction if needed, respecting movement and occupancy rules. Preserve separately committed explicit movement priority as adopted. Re-evaluate reach, facing, helplessness and undefended eligibility at settlement; do not teleport, artificially extend reach, bypass obstacles or guarantee success when physical prerequisites fail. Verify target outside reach, wrong initial facing, close legal case, target becomes ineligible, ordinary simultaneous settlement. Test through actual shipped interface with scenario-00-derived focused fixtures as needed, plus normal scenario gameplay; label derived fixtures accurately.

## PT-114 — Change facing selector

Owner selects heading 6 and advances one second; heading becomes 0. Trace actual selection, native request payload, validation, commitment, movement/facing interaction, settlement and projection. Correct root cause, preserve 12 headings 0 north, clockwise 30 degrees, 6 south. No default fallback from selected heading to zero; zero remains legitimate. Verify actual popup selection, Set/Commit as appropriate, advance one second, native heading and map/hover agree, including 0,6 and noncardinal heading. Preserve no translational movement from Change facing alone, unless independently committed lawful movement. Verify subsequent attack approach semantics unchanged.

## Verification and closeout

Run permanent six-test scenario-00 gate (current objective ledger test supersedes old Cheat-only test) and narrowly affected focused tests. Check actual generated inline JS syntax. Add owner-workflow regression assertions for each previously accepted behavior that regressed: designation controls, retained Strategy across completed successive Actions, actual formatted ledger text and indentation, two-decimal distances, live audio after combat, Coup de grace UI/timing/approach, heading selection. Use real production browser for critical actual rendered UI and live audio where authorized; do not rely only on mock DOM; report exact limitations. Avoid long profiling, broad tests or other scenario work. Regenerate only scenario 00 if fingerprint requires; current strict format only. Preserve four bundled WAVs and persistent custom audio, R85 runtime DC, R84 armor selection, actual observer-owned history, self-target incoming damage accounting, no hidden leakage, current native precision, incremental streams, all accepted functionality. Record source roots and focused results for every owner finding in matrix and concise current report; no claim COMPLETE with unresolved in-scope engineering blocker. Human audible/visual checks remain OWNER VERIFY where appropriate. Capture start before work, end after final repository operation; no reconstructed times. Mandatory final response exactly four lines:

Verdict: <verdict> | Report: <path> | Tests: <summary> | Commits: <hashes>
Start: <ISO-8601 timestamp with offset>
End: <ISO-8601 timestamp with offset>
Elapsed: <ISO-8601 duration>
