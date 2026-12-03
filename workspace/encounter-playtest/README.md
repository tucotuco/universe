# Universe Encounter — owner playtest kit

This is the current-format, time-zero Arena scenario set for the owner-led Phase 3 walkthrough. Each successfully loaded Encounter is active immediately at its saved time; loading does not advance time, consume RNG, initiate Actions, or alter pending Actions. Run is an ordinary movement Action. **No owner playtest or visual acceptance is claimed.** Phase 1's 65 bounded Action closures and Phase 2 at R78 remain accepted. The [scenario-to-Action index](scenario-action-index.md) covers every canonical ID and calls out prerequisites and unavailable starting paths.

The 17 `.uarena` files were regenerated through production HTTP after the final implementation change and passed fresh-process current-format Load/Save/Load with identity preservation. A newly launched production Arena server passed HTTP Load plus Save/Load round trips for all 17 files. Every start begins at Encounter time 0. The original seven historical projectile archives in `workspace/projectile-playtest/` are unchanged and are not part of this current-format kit.

## Launch and load

From the repository root, run:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py \
  --port 8053 \
  --ground-loadout-profile examples/arena_profiles/action-playtest-ground-kit.json
```

Open [http://127.0.0.1:8053/](http://127.0.0.1:8053/). The command serves the shipped Generated Arena interface on IPv4 loopback. The profile supplies the ground weapons, shields, and Objects in scenario 01; the saved encounters remain native Arena state. If the command reports that port 8053 is occupied, leave the existing process alone and use another port only after identifying that conflict.

Choose **Load Encounter**, then select a file from `workspace/encounter-playtest/scenarios/`. The loaded Encounter is active at its saved time. In scenario 00, 11 Actions are actionable at time zero: Delay, Run, Dodge, Listen, Search, Drop, Move, Change facing, Change posture, Swing at Being and Thrust at Being. The two attacks are enabled immediately: their unique lawful target, **Tobe (Arena)**, and the held **Dagger** are selected independently for each Action. They remain available before reach is established; reach is resolved at the native Action boundary. In the inspected opponent's target-specific view, the native preview exposes 16 actionable IDs; the count includes its lawful Object-strike entries as well as the baseline controls. Drop offers the held Dagger as an Action parameter and does not require opening the Dagger inspector. Search and Listen need no target.

The player's Being popup has seven numbered sections: I. Actions, II. Position and Movement, III. Identity/Experience/Hands/Condition, IV. Abilities and Skills, V. Equipment and Objects, VI. Action program, and VII. Generated NPC specification (collapsed). Move and Run appear in section II; Delay is a standalone first row in section I. The catalog has 65 canonical Action controls; 62 are in the grouped catalog, while Delay, Run and Move are placed in their existing special positions. The default available-only filter is checked and shows 11 currently actionable controls; every shown Action is enabled. Uncheck it to inspect all 65 and their current explanations. R79 Delay has no allocation, mode, numeric field or duration suffix. Its caption is “Defer completion of the current Action or initiation of a new Action by one second.” Each target-taking Action has its own target selector; offered targets and parameters belong to that Action draft entry. Choose from the visible controls; do not type internal entity IDs. Select a Being/Object on the map or in a list to inspect it. The target popup places **Your Actions targeting <Being>** immediately before that Being's own apparent Actions.

In **Position and Movement**, choose each hex coordinate independently or select **Follow** and choose a currently perceived Object/Being. Follow retains the target's native identity, updates only from current observer evidence, and reports when tracking is lost. Target-free Follow uses the followed Being’s ordinary unarmed Touch reach and native path evaluator, and updates only from current observer evidence. A committed reach-dependent melee attack uses its selected Action's adopted reach for an associated approach; a separate explicit destination retains the single movement trajectory and does not make the attack unavailable. Fixed destinations, Follow, and attack approaches obey occupied-space limits. A represented obstruction can be reported during lawful progression; when an Object has no supported clearance geometry, the route fails closed and no time/state advances. Scenario 00 currently has ground Objects with this unknown-clearance limitation on direct routes.

Selecting Actions and editing parameters changes only the popup draft. It does not schedule an Action, advance time, consume RNG, or alter pending Actions. **Undo** restores the selection state captured when that popup opened. **Commit** is the only control that submits the complete draft for native validation and scheduling; a refusal leaves the popup and draft available for correction. Escape, backdrop, X, or popup replacement discards uncommitted edits. A successful Commit itself does not advance the Encounter clock: use **Advance** to resolve the next native boundary. Loading does not advance time, consume RNG, start Actions, or change pending Actions.

To restart, stop only the Arena process launched from this command with Ctrl+C, rerun it, and hard-refresh the page (Cmd+Shift+R on macOS; Ctrl+Shift+R elsewhere). Use **Save Encounter** for a current-format `.uarena` before and after a playtest question. Preserve the supplied start files; save owner progress under a new filename.

If Load refuses a Save for native compatibility, the browser shows a generic refusal. The Arena server terminal records the mismatched persistence component and saved/current compatibility fingerprints. Those diagnostics contain compatibility metadata only; they do not expose hidden Encounter facts in the player interface.

## Recommended first walkthrough

1. **00 — Free play:** keep the actionable-only filter enabled; choose the perceived opponent in Swing and select the offered Dagger. Select an explicit map destination, then Set Swing. Confirm the movement destination remains selected, the title shows the committed target and actual time boundary, and time does not advance. Undo a later draft, then Commit a lawful replacement and Advance in ordinary seconds. The attack may hit or miss according to native resolution. Also try a destination away from the target to observe the ordinary out-of-reach result.
2. **01 — Ground kit:** pick up and Ready an Object, handle weapons, shields, and stationary strike targets.
3. **02 — Unarmed contact:** reach a visible Being and follow Touch/Grab/Grapple prerequisites using the native reason text.
4. **03 — Dagger Draw:** inspect the separate worn-sheath Draw Action, then the ordinary custody/Ready/Drop controls.
5. **10 — Spot, Search, Listen:** compare what the observer can discover and what remains unavailable.
6. **04–09 — Projectiles:** compare fixed and tracked Shoot, crossbow preparation, Deflect success/failure, and Dodge.
7. **11–16 — Physical work:** compare Object Pull, two-participant Rope tug, full/minimum siege crews, and the aligned Bull Rush obstruction setup.

## Scenario cards

All names below identify starting files, not promised results for every later choice. Unless a card says otherwise, the controlled Being is **Tobe**, XP is 10,000, the map is 12×10, the mode is Player vs Arena, and the generated opponent has no autonomous strategy. Each root seed is fixed in the file and in the [scenario manifest](../../docs/reports/U-ACT-FULL-003-phase3-scenario-manifest.json). With the same start and the same ordered choices, the native RNG makes continuation reproducible. Different choices change the subsequent roll sequence. Attack, defense, damage, contact, and Search checks are therefore not described as guaranteed unless a seeded reference is explicitly identified.

### 00 — Unstructured generated free play

**File:** `scenarios/00-free-play-baseline.uarena` · **Seed:** 14 · **Starting state:** ordinary generated equipped Beings, no authored scenario, Attack only (native Dagger) opponent.

Select the visible opposing Being and inspect its Action catalog. Try movement, facing/posture changes, Delay, Dodge, attack/defense, and an approach to Charge/Bull Rush/Overrun. The Arena opponent may schedule a native Dagger attack while the player waits or moves. Expect ordinary receipts, visible consequences, and state-dependent eligibility; exact combat outcomes follow the seed and choices. This is the free-play baseline, not a scripted combat result.

### 01 — Melee, shields, and Object handling

**File:** `scenarios/01-ground-kit-melee-shields-objects.uarena` · **Seed:** 14 · **Starting state:** equipped generated Beings, Attack only opponent, and the `uact-phase3-ground-kit` profile: Dagger, Short sword, Greatsword, Quarterstaff, Buckler, Small shield, Tower shield, Brick, Rock, Linen pillow, Ale, and Backpack.

Inspect the visible ground Objects, move to one, and use **Pick up**. Exercise ordinary Ready when the selected Object's configured preparation is positive, then Drop/Regrip as appropriate. Use the ground Brick/Rock for stationary Object strikes; the Greatsword supports the represented two-handed Being/Object paths. Pick up and Don a shield to inspect Block/Shield Bash, or select the ground Tower shield for Plant then Orient. Object identities and custody should remain consistent in the committed receipts. Hit/damage/contest results depend on the selected Action and seeded checks. Do not infer a zero-time Ready Action: zero preparation is distinct from no Ready operation.

### 02 — Unarmed contact and control

**File:** `scenarios/02-unarmed-contact-control.uarena` · **Seed:** 603102 · **Starting state:** unequipped generated Beings, no autonomous opponent strategy.

Approach the visible Being with lawful movement. Select the Being and follow Touch, Grab Being, and Grapple prerequisites in the catalog. After a Grip is actually established, inspect the offered Escape, Break hold, Wrest, Pin, Reverse, Takedown, Trip, and Release grip transitions. Stun/Subdue and unarmed Parry/Feint/Break Weapon appear only when their exact native prerequisites are met. No Grip or helpless state is pre-scripted. **Grapple Escape is not primed:** it requires another Being to hold the actor in a live Grip, and the ordinary opponent strategy in this file does not initiate Grapple. **Coup de grace is not primed:** its target must first be helpless and remain legally observable.

### 03 — Ordinary Dagger Draw

**File:** `scenarios/03-dagger-draw.uarena` · **Seed:** 20261130 · **Starting state:** unequipped player, free right hand, one identified Dagger in a worn sheath; no autonomous opponent strategy.

Select the carried Dagger and choose **Draw**. The adopted Draw duration is two seconds. After its receipt, exercise Regrip or Drop on that same Dagger; separately choose Ready only when the Object's preparation properties require it. Expect Draw to retain its distinct timing and not to grant a Ready discount. This scene does not generalize container retrieval or Quick-draw.

### 04 — Shortbow fixed Shoot

**File:** `scenarios/04-shortbow-fixed.uarena` · **Seed:** 20261130 · **Map:** 10×5 · **Starting state:** held Shortbow and six carried war Arrows, unequipped protagonists.

Choose **Nock**, then fixed **Shoot** at `(7.65, 3.65, 0.9) m` with radius `0.5 m`. The same Arrow should remain identifiable through Nock, release, flight, and settlement. The identical seed/aim had a previously recorded hit on the authored practice marker at about `t=7.14995 s`; this preparation verified the current-format start and Load path, not a new interactive rerun. Treat the earlier result as a seeded reference for the owner to reproduce.

### 05 — Shortbow tracked Shoot

**File:** `scenarios/05-shortbow-tracked.uarena` · **Seed:** 20261126 · **Map:** 15×5 · **Starting state:** held Shortbow and six carried war Arrows.

Nock a war Arrow and select the currently observed Being for tracked Shoot. The aim uses the evidence available at release and does not home afterward. A prior same-seed served run observed the Arrow in flight at `t=7 s` and settled on the ground by `t=8 s`; the current start is a fresh-format equivalent for owner reproduction.

### 06 — Light crossbow

**File:** `scenarios/06-light-crossbow.uarena` · **Seed:** 603105 · **Starting state:** held Light crossbow and compatible carried bolts.

Use **Span crossbow** and **Load crossbow** as their separate Actions, then Shoot through a currently observed target or fixed Location. Inspect each committed preparation/release time and the same bolt's identity. Rolls and impact depend on aim, current observation, and physical contact.

### 07 — Repeating crossbow

**File:** `scenarios/07-repeating-crossbow.uarena` · **Seed:** 603106 · **Starting state:** held repeating crossbow with a loaded bolt and distinct reload reserve.

Shoot the loaded bolt, then inspect the new reload/Load opportunity and its native timing. The loaded and reserve bolts have separate identities. Do not add a Ready step before Throw; Throw's own preparation and release timing remain within Throw.

### 08 — Deflect success reference and Dodge

**File:** `scenarios/08-deflect-success-and-dodge.uarena` · **Seed:** 20262005 · **Map:** 30×5 · **Starting state:** authored readied-Deflect practice against the native opponent's Throw.

Begin the encounter and select **Deflect · prepare (1 s)** with polar `90°`, azimuth `90°`. Advance through preparation and the interception opportunity. A prior same-seed browser run redirected the same Dagger at about `t=4.885255 s`; the current archive is a separately generated, current-format starting state. Optionally replay from the start and choose **Dodge** when the incoming missile is observed, moving to a legal cell. Dodge is ordinary movement and succeeds only if the resolved path clears the projectile.

### 09 — Deflect failure reference

**File:** `scenarios/09-deflect-failure.uarena` · **Seed:** 20262004 · **Map:** 10×5 · **Starting state:** the same authored native Throw/Deflect practice.

Prepare Deflect and choose polar `65°`, azimuth `210°`. The prior same-seed run failed its Deflect check: no redirection occurred and the same projectile continued its physical flight. A failed Deflect does not imply a hit. The current archive is a fresh current-format equivalent, not a new browser verification.

### 10 — Spot, Search, and Listen

**File:** `scenarios/10-spot-search-listen.uarena` · **Seed:** 73111 · **Map:** 5×5 · **Starting state:** authored observer/geometry and discovery premises.

**Player-facing steps:** inspect the current visible space; try target-free **Search** and **Listen** when offered; record only evidence the observer's interface presents. Do not choose an undiscovered Being's identity or assume a hidden property.

**Developer setup note:** this fixture authors an opaque screen, an accessible searchable area, target geometry, and audibility premise before publication. These are scenario facts, not a general geometry or perception rule. Successful discovery should add evidence only to the searching/listening observer; an unsuccessful check should not publish hidden identity/property facts.

### 11 — Free heavy Object Pull

**File:** `scenarios/11-free-object-pull.uarena` · **Seed:** 74005 · **XP:** 1,000 · **Map:** 10×5 · **Starting state:** unequipped Beings, a free 500 lb stone, and this fixture's explicit contact geometry.

Use **Grab Object** with a free hand. Then choose **Pull** and the lateral 90° heading shown by the control. The straight-through direction can be refused by the represented path/occupancy checks; follow the available heading and reason text. Expect the same non-custodial stone identity to move continuously. Optional: Save, Load, and Advance again to compare deterministic position/velocity continuation. The geometry and low-friction profile are local to this fixture.

### 12 — Two-participant Rope tug

**File:** `scenarios/12-two-participant-rope-tug.uarena` · **Seed:** 74081 · **XP:** 1,000 · **Map:** 10×10 · **Starting state:** two generated participants, a persistent ground Rope and fixture-only endpoint geometry.

Use each participant control to **Grab Object** on the Rope. Then add both participants' outward **Pull** Actions to the same boundary. Save while the paired Actions are pending, Load, and Advance through their resolution. Expect distinct Grip identities, a same-Rope non-custodial tug, and deterministic continuation. Release one named Grip to verify that the other remains. This does not add rope-shape or general force rules.

### 13 — Light Catapult

**File:** `scenarios/13-light-catapult.uarena` · **Seed:** 74030 · **Map:** 10×10 · **Starting state:** Light Catapult, two identified payload stones, and two generated nearby crew.

Use the two-person full crew to establish Location-only aim; fire the first stone. Use the one-person minimum crew for the second shot in the same direction. Observe preparation/cycle time, released Object identity, and flight/landing. Contact and damage depend on the seeded physical trajectory.

### 14 — Heavy Catapult, full and minimum crew

**File:** `scenarios/14-heavy-catapult-full-minimum-crew.uarena` · **Seed:** 74031 · **Map:** 10×10 · **Starting state:** Heavy Catapult, two payload stones, and five generated crew.

Use all five crew for initial Location-only aim and the first shot. Select the second stone and the adopted two-person minimum crew to repeat that direction. Save while aiming or pending, Load, and Advance. Observe crew/action timing and continuous flight; the exact contact point depends on the selected Location and seeded roll/energy.

### 15 — Trebuchet, full and minimum crew

**File:** `scenarios/15-trebuchet-full-minimum-crew.uarena` · **Seed:** 74032 · **Map:** 10×10 · **Starting state:** Trebuchet, two payload stones, and five generated crew.

Repeat the full-five then minimum-two crew sequence from scenario 14. The same payload Objects persist through containment, release, flight, and landing. This tests the represented siege Actions and crew counts, not unadopted engine/material extensions.


### 16 — Bull Rush with a designated target and Being obstruction

**File:** `scenarios/16-bull-rush-sequential-being-obstruction.uarena` · **Seed:** 74033 · **XP:** 10,000 · **Map:** 10×10 · **Starting state:** five visibly named Beings from a Heavy Catapult crew; `Rush attacker`, `Designated target`, and `Being obstruction` occupy consecutive cells on one axial lane. The emplacement and two payloads remain present outside that lane. The target and obstruction are both visible at time zero.

At time zero, select **Designated target** in the visible entity list. The target popup shows **Your Actions targeting Designated target**; the Bull Rush row is governed by its current native prerequisites. Select it when available; no Run or Delay is needed to activate the Encounter. Follow the current eligibility reason and contest result. The start fixes distinct identities, explicit Medium size categories, facing and spatial alignment, not velocity or contest success. If a lawful approach or Charge is used to establish axial motion, its actual movement and chronology still govern. If coupled motion continues into the next Being, resolve that Being as a sequential physical obstruction under the same R78 system; it is not a second declared target. Failure/tie, stopping, and lawful occupancy can end or limit the sequence; the fixture does not guarantee displacement or passage. Do not expect passage through the catapult or another immovable obstruction, and do not apply a combined Strength roll.

## Unavailable paths and expectations

- Catalog presence is not a promise that an Action is actionable in the loaded state. Observe the row's current availability/reason; the [index](scenario-action-index.md) records target, equipment, grip, skill, posture, timing, and helplessness prerequisites.
- The prepared generated player does not start with an acquired `Multi-action` skill rank (`program_resources.multi_action_skill` is 0 in the sampled starts). Overlapping Actions by one Being that require that rank should refuse. Different Beings' legal Actions can still coincide at a boundary through ordinary Encounter scheduling. The 65-ID catalog does not contain “Multiple action” as a separate Action.
- Grapple Escape is conditional on another Being first establishing a live Grip on the actor; no saved start pre-scripts that state. Coup de grace is conditional on an aware helpless Being; none is pre-authored.
- Unrepresented magical Object save provenance, unknown projectile/material profiles, environmental/mounted extensions, and other explicitly deferred mechanics remain fail-closed/out of scope. This kit does not change those limits.

## Capture a playtest observation

1. Before the uncertain choice, use **Save Encounter** and keep the downloaded archive as `case-before.uarena`.
2. Record the scenario filename, visible actor label, Action and UI-selected parameters, Encounter boundary/time, expected observable result, and actual observable result. Keep hidden objective facts out of player-facing notes.
3. If useful, repeat exactly from `case-before.uarena`; note whether the same choice sequence reproduces the result. Save after the result as `case-after.uarena`.
4. Give the two archives and factual notes to the developer privately. They are current native Saves containing identity, RNG and factual history for deterministic continuation and on-demand diagnosis. Existing bounded UI trace output can be enabled with `--trace-ui` for a specific reproduction; no extra telemetry or history service is part of this kit.

The owner walkthrough is the next step. Stop here until the owner plays the scenarios and reports observations.
