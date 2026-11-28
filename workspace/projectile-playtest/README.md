# Projectile playtest Encounters

These seven `.uarena` files are native production-Arena saves at Encounter time **0**, before the listed test Actions. They were made with the production Generate UI and lawful scenarios/loadouts. The fixed/tracked Shoot and Deflect outcomes below have been observed in the served Arena with the same seeds; Throw, Block and Dodge results depend on the owner's choices and resolved rolls.

## Launch

From the repository root, start the current generated Arena application:

```sh
PYTHONPATH=../npc-generator .venv/bin/python examples/generated_arena_browser.py --port 8053
```

Open [http://127.0.0.1:8053/](http://127.0.0.1:8053/). Use **Load Encounter** to select a `.uarena` file in this folder. The archives were each submitted to the running application's native Load endpoint and returned an active time-zero Encounter. The saved files are initial states; perform the actions below after loading.

## Reproduce with Generate Encounter

For every entry below, set all Generate fields as listed. Both size categories are **Unspecified**. Encounter mode is **Player vs Arena**. The Arena strategy — Being A field is **Attack only (native Dagger)** and Being B is **Defense only (native Dodge)** (these spectator-mode defaults have no effect in Player vs Arena). Upload no local profile except where explicitly stated. Generate and save before starting or performing any Action.

### 01 — `01-shortbow-fixed-shoot.uarena`

- **Starting XP:** 10000; **map:** 10 columns × 5 rows; **root seed:** 20261130.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Physical archery · held Shortbow and six war arrows.
- **Starting Being equipment:** Unequipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** No autonomous opponent strategy.
- **Action:** Start the Encounter, Nock a war Arrow, then choose fixed Shoot. Enter aim `(7.65, 3.65, 0.9) m` and radius `0.5 m`.
- **Expected:** The same Arrow follows its physical path and hits Tobe (Arena) at about `t=7.14995 s` (visible in the Encounter after advancing to `t=8 s`). This fixed-aim result was verified with this seed.

### 02 — `02-shortbow-tracked-shoot.uarena`

- **Starting XP:** 10000; **map:** 15 × 5; **root seed:** 20261126.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Physical archery · held Shortbow and six war arrows.
- **Starting Being equipment:** Unequipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** No autonomous opponent strategy.
- **Action:** Start the Encounter, Nock a war Arrow, then choose tracked Shoot at the currently observed Tobe (Arena).
- **Expected:** The same Arrow is physically in flight at `t=7 s`, then misses and settles on the ground by `t=8 s`. This tracked result was verified with this seed; the aim follows observed evidence at release and does not home.

### 03 — `03-dagger-throw.uarena`

- **Starting XP:** 10000; **map:** 10 × 5; **root seed:** 14.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Ordinary NPC generation.
- **Starting Being equipment:** Class-appropriate equipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** Attack only (native Dagger).
- **Action:** Start the Encounter, select the Player's held native Dagger, and use the Action composer to Throw at the currently observed Arena opponent.
- **Expected:** The native Dagger leaves the Player's custody and remains the same physical Object through flight, contact or ground settlement. Contact/outcome depends on the resolved trajectory and opponent response.

### 04 — `04-deflect-success.uarena`

- **Starting XP:** 10000; **map:** 30 × 5; **root seed:** 20262005.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Physical projectile · readied Deflect vs native Throw.
- **Starting Being equipment:** Unequipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** No autonomous opponent strategy.
- **Action:** Start the Encounter. Add **Deflect · prepare (1 s)** and choose polar `90°`, azimuth `90°` in the direction selector. Advance through readiness and interception.
- **Expected:** The native Dagger is intercepted at about `t=4.885255 s`; on the successful seeded roll its same Object ID continues on the selected redirected physical trajectory. This seed and direction were browser-verified.

### 05 — `05-deflect-failure.uarena`

- **Starting XP:** 10000; **map:** 10 × 5; **root seed:** 20262004.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Physical projectile · readied Deflect vs native Throw.
- **Starting Being equipment:** Unequipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** No autonomous opponent strategy.
- **Action:** Start the Encounter. Prepare Deflect for one second and set polar `65°`, azimuth `210°`; advance through the attempted interception.
- **Expected:** The seeded Deflect roll fails: the Dagger is not deliberately redirected and continues its original physical flight to subsequent contact or settlement. A failure does not imply an automatic hit.

### 06 — `06-shield-block.uarena`

- **Starting XP:** 10000; **map:** 10 × 5; **root seed:** 14.
- **Ground-loadout profile:** uploaded profile `shield-block-ground-profile.json`; after upload the UI preview must read **Projectile playtest · one native buckler · 1 ground Objects** (`Buckler ×1`). Upload that file from this folder.
- **Playable scenario:** Ordinary NPC generation.
- **Starting Being equipment:** Class-appropriate equipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** Attack only (native Dagger).
- **Action:** Start the Encounter. Move the Player to the ground Buckler (the generated seed places the Player at hex `(9,0)` and Buckler at `(7,0)`), pick it up, and Don the shield on the left hand while retaining the Dagger in the right. Let the opponent approach; use native Block against its Dagger attack.
- **Expected:** Block resolves through the native shield/attack rules and its actual roll; inspect the Action receipt, shield and projectile/Object custody, and any damage. The outcome is roll-dependent. This lawful Generate setup exercises melee Dagger Block. Generate currently has no option that starts a shield-equipped Player with an incoming native Throw, so it does not claim a prearranged projectile Block.

### 07 — `07-projectile-avoidance.uarena`

- **Starting XP:** 10000; **map:** 30 × 5; **root seed:** 20262005.
- **Ground-loadout profile:** No ground Objects · 0 ground Objects; **upload:** none.
- **Playable scenario:** Physical projectile · readied Deflect vs native Throw.
- **Starting Being equipment:** Unequipped protagonists; **mode:** Player vs Arena; **Arena opponent strategy:** No autonomous opponent strategy.
- **Action:** Start the Encounter. When the incoming Dagger is evidenced, choose the Player's native Dodge Action and move to a legal destination out of its path; advance through the Dodge and projectile contact.
- **Expected:** Dodge resolves as ordinary physical movement. Compare the projectile's observed path/contact with the Player's resulting position; it can miss after successful evasion or contact if the resolved movement/path does not clear it. No automatic projectile-Parry behavior is expected.

## Files

```text
01-shortbow-fixed-shoot.uarena
02-shortbow-tracked-shoot.uarena
03-dagger-throw.uarena
04-deflect-success.uarena
05-deflect-failure.uarena
06-shield-block.uarena
07-projectile-avoidance.uarena
shield-block-ground-profile.json
```

## R75 physical Pull and R74 siege-engine scenarios

These scenarios are generated through the production Generate UI and start before the test Actions. They do not replace the seven preserved `.uarena` regression archives above.

### Free heavy Object Pull — `physical-pull-object-demo`

Launch the application as above. In Generate, set **Starting XP 1000**, **map 10 × 5**, **root seed 74005**, **ground-loadout profile No ground Objects · 0**, **no uploaded profile**, **Physical Pull · free 500 lb ground Object**, **Unequipped protagonists**, **Player vs Arena**, **No autonomous opponent strategy**. Leave both size categories **Unspecified**. This scenario explicitly supplies encounter-only geometry for its generated Beings and a low-friction profile for the 500 lb stone; it does not infer general anatomy. Generate and leave the Encounter at time 0.

Run the Encounter. Inspect the stone, then choose **Grab Object** and the available free hand. Once the Grip is established, select **Pull**. The straight-through direction is expected to be refused by represented collision/path checks; choose the lateral heading shown as 90° (heading 3). Advance at least one further second. Optionally Save, Load that archive, then Advance again.

Expected: Grab establishes a non-custodial physical Grip (the stone does not enter inventory), and lateral Pull starts continuous stone displacement. Save/Load retains the same Object identity, position, velocity and RNG continuation. The current HTTP regression also verifies the blocked direction remains unavailable and replayed post-load displacement is identical.

### Rope tug-of-war — native regression scenario

The production Arena does not yet provide two independently controlled Pullers in one Action boundary, so the tug is currently a reproducible native scenario rather than a two-controller UI walkthrough. Reproduce the implemented taut-Rope case with:

```sh
PYTHONPATH=src:examples:../npc-generator:tests .venv/bin/python -m unittest \
  tests.test_action_evaluation.TestActionEvaluation.test_r75_taut_rope_tug_couples_two_pullers_and_persists -v
```

Expected: two independent physical Grips at opposite Rope endpoints; each participant receives its own ±1% force sample and support/tensile clipping; the 0.05 lb Rope uses the adopted default Object static/kinetic friction scaled by its own mass during continuous coupled motion; friction and stopping prevent reversal; fresh Save/Load continuation reproduces positions, velocities and RNG. Slack-to-taut transition, dynamic Grip slip/release, and the two-controller Arena route remain unfinished.

### Heavy Catapult and Trebuchet Location-only Shoot

Use Generate with **Starting XP 10000**, **map 10 × 10**, **ground-loadout profile No ground Objects · 0**, **no upload**, **Unequipped protagonists**, **Player vs Arena**, **No autonomous opponent strategy**, and **Unspecified** size categories. Select either **Physical siege · Heavy Catapult** (root seed **74031**) or **Physical siege · Trebuchet** (root seed **74032**); leave other fields at their normal generated defaults. Generate before acting.

Start the Encounter. In **Shoot at Location**, choose the authored emplacement, first stone and all five distinct nearby crew handles. Choose fixed Location `(100, 0, 0) m`, radius `0.5 m`; submit and optionally Save/Load while it is pending. After that full-crew initial aim/cycle, select the second stone and the adopted minimum crew (two Beings), repeat the same fixed Location/direction, then Advance until release and contact/landing.

Expected: the first shot uses full crew and establishes the fixed aim. The second stone supports the adopted minimum-crew same-direction repeat. The same contained stone Object is released into physical flight and the pending Action survives Save/Load. The HTTP suite covers generated Heavy Catapult and Trebuchet selection/persistence; native tests cover physical contact and damage for both engines.

To reproduce the seed-74031 t=265 performance and persistence cut without 265 HTTP round-trips, run from the repository root:

```sh
PYTHONPATH=src:examples:../npc-generator .venv/bin/python -c 'import benchmark_r75_generated_siege_history as benchmark; benchmark.run(arena_wrapper=True)'
```

This uses the production Generate and Action APIs, then native interval progression, followed by the production Arena Save/Load wrapper. It prints factual-history section sizes, Save/Load timings, and the deterministic post-Load continuation result. The measured t=265 Save and Load were 219.521 s and 316.274 s for the 105,774,270-byte history; both completed below six minutes, and the pending Action plus RNG continued identically. The 105,620,697-byte `entity_context` section is the principal history-size source. Strict Save/Load validation remains enabled; no timeout or size limit was changed in this continuation.
