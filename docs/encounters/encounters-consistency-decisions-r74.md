# Adopted Encounter mechanics — Revision 74

**Owner decision date:** 2026-11-27
**Status:** Adopted by the rules owner through `docs/assignments/archive/U-ACT-FULL-003-R74-completion.md`. This supplement supersedes conflicting earlier provisions only on the subjects below. Numerical Pull and siege-engine profiles are provisional gameplay calibration.

## 1. Unarmed Parry and Break weapon

**Unarmed Parry.** Parry with a designated functional arm and Unarmed combat skill greater than zero. Treat one arm's effective weight as 5% of the Being's body weight. Apply the ordinary three-times-weight eligibility, readiness, expenditure, defense benefit (+2), and awareness rules. Base preparation is the arm Swing timing minus one second (normally three seconds), subject to ordinary Action modifiers and a minimum of one second. Species-specific refinement is deferred.

**Unarmed Break weapon.** The ordinary Break weapon prerequisites, timing, reach, target weapon use, attack, and destruction rules apply, including positive Unarmed combat skill. Armor covering the attacking arm, including bracers and gauntlets, substitutes its hardness and HP for the attacker's instrument in the reciprocal-break comparison and consequence. Unrelated armor such as a helmet does not. With an unarmored fist, compare fist hardness plus the breaker's current HP against target-weapon hardness plus HP in the common snapshot. If the weapon breaks and the attacker's effective hardness-plus-HP is lower, inflict target-weapon damage less the breaker's Constitution bonus, floored at zero; do not destroy the fist. Use Swing damage range, substituting Quarterstaff Swing d6 for polearms. Preserve simultaneous atomic effects. Multiple arm-covering armor selection remains unspecified; fail closed only for that ambiguous case while supporting unarmored and single-covering-armor cases.

## 2. Crossbow operation timing

Span, Load, and Shoot remain independently selectable operations with persistent physical launcher/ammunition state. Durations in seconds are:

| Crossbow | Span | Load | Shoot | Normal repeat cycle |
|---|---:|---:|---:|---:|
| Hand | 3 | 2 | 2 | 7 |
| Light | 4 | 2 | 2 | 8 |
| Heavy | 5 | 2 | 2 | 9 |
| Repeating | 2 per bolt, fixed | 20 per six-bolt cartridge | 2, alterable | 4 per bolt after loading |

This table supersedes the R61 crossbow timing interpretation in the Bows Table: `T` is the normal repeating cycle shown above (Hand 7, Light 8, Heavy 9, Repeating 4 per bolt after initial cartridge load); the Repeating parenthetical is a 20-second cartridge Load. `Span`, `Load`, and `Shoot` are separate Action durations in the table above. Keep the other Bows Table values unchanged.

Repeating-cartridge loading precedes the first shot cycle; no per-bolt Load occurs inside the cartridge. Each bolt requires fixed, unalterable two-second Span and normal alterable two-second Shoot, reducible to one second. Ordinary timing mechanics apply to other listed durations; the twenty-second Repeating cartridge value is normal duration without an added special modifier. Full six-shot Repeating cycle including cartridge loading is 44 seconds. Spanning and loading every crossbow requires two functional hands. Firing a Hand crossbow requires only the suitable holding hand where other weapon rules permit.

## 3. Touch against Objects

Touch remains one one-second Action requiring physical access. Preserve Being and willing-Touch concurrency rules. An unprotected non-Being Object is a willing recipient and uses the already-adopted 3d6/4d6 Dexterity procedure for the actual stationary/moving Object and actor activity/motion case. A protected Object uses the unwilling-recipient opposed d20 procedure; the defending value comes from the protecting Being or represented magic. Do not apply Grab's +5 DC or size modifier. Do not infer absent magical-defense facts. Reach and an unobstructed contact path are required.

## 4. Pull — provisional physical model

### Capacity, support, and surfaces

Effective Strength selects the maximum heavy load from the Carrying Capacity Table, including its extension rule. Convert pounds to kilograms with `0.45359237`; intrinsic reference force is heavy-load mass times `10 m/s²`. Horizontal Pull coefficient is `1.0`. Local gravity changes actual support/friction, not intrinsic muscular force. Supported mass includes applicable equipment. Ordinary horizontal traction is static coefficient × supported mass × local gravity. Nominal usable force is capped by muscular capacity, support/traction, and represented grip constraints. An established functional grip may transmit this modeled force unless a represented fact limits it. Bracing adds support only when physically represented.

Provisional effective traction coefficients: ice `0.10`, wet/slippery ground `0.25`, loose ground `0.40`, ordinary firm ground `0.60`, high traction `0.90`. Default Object surface profile on ordinary firm ground: static sliding friction `0.50`, kinetic sliding friction `0.35`, rolling resistance `0.05`. Explicit material/surface profiles override defaults. Fixed Objects need structural/attachment facts and do not slide freely.

### Variation and deterministic resolution

For each participating Being independently in each second of a continuing Pull contest, sample uniform `epsilon ∈ [-0.01,+0.01]` and multiply nominal force by `1+epsilon`. Hard physical transmission limits cap the sample. A clipped sample is recorded as clipped; do not describe realized force as remaining uniform after clipping. Variation affects force, never Strength. Use deterministic RNG, stable participant order, common snapshots, atomic rollback and Save/replay; UI refresh and rejected transactions consume no draw. Initial/ordinary contest success uses the adopted contest procedure, but an ongoing conventional tug with effective grips resolves physically, not by a fresh opposed Strength contest each second.

### Motion, friction, grips, and coupled systems

Combine successful applied force vectors before motion. Static friction balances resultant force up to its limit; after sliding begins, kinetic friction opposes motion. Rolling resistance applies to rolling Objects. Net force divided by mass gives acceleration. Integrate continuous native velocity and displacement over the interval, including stopping without friction-induced reversal. Respect existing legal movement, reach, grip, path and occupancy constraints.

For a taut inextensible one-axis rope tug, participants and rope form one connected mechanical system: `a=(F_A-F_B)/(M_A+M_B+M_rope)`, where `F_A/B` are external ground forces. Do not count internal tension twice. Check tension, grip, support and muscle limits; model slipping/dragging through coupled constraints, never independent teleportation. Equal forces balance; independent per-person variations break exact symmetry. Active resistance is not counted both as ground-force contribution and extra friction. The adopted bounded solver does not claim arbitrary flexible-body or rope dynamics. Remaining narrow limitations are recorded by coverage without holding ordinary Pull cases open.

## 5. Catapult and trebuchet Shoot — provisional profiles

Catapults and trebuchets intentionally target Locations only; Being/Object targeting remains unavailable. Physical incidental collisions with any Being/Object remain possible. Use R72 physical flight/collision and existing d20/d30/d36 bludgeoning damage, crew and lead-engineer skill rules where compatible. Remove independent destination scatter and the guaranteed repeat-hit rule. Nominal trajectory derives from mechanism settings, payload and gravity. No persistent random machine aiming error is modeled.

| Parameter | Light | Heavy | Trebuchet |
|---|---:|---:|---:|
| Reference projectile mass (kg) | 1.5 | 8 | 15 |
| Reference transferred energy (J) | 1200 | 8100 | 18750 |
| Nominal reference velocity (m/s) | 40 | 45 | 50 |
| Full crew | 2 | 5 | 5 |
| Minimum operating crew | 1 | 2 | 2 |
| Initial aim (s) | 120 | 240 | 240 |
| Full directional re-aim (s) | 120 | 240 | 240 |
| Full-crew preparation + Shoot (s) | 15 | 24 | 24 |
| Minimum-crew preparation + Shoot (s) | 60 | 96 | 96 |

Full crew is required for initial aim and full directional re-aim. Preserve mechanical aim state, not random error. Same nominal settings/payload yield the same nominal trajectory; range adjustments without direction changes can occur during preparation when mechanically supported. Impact observation does not provide automatic perfect aim knowledge. Independently sample shot-to-shot angular dispersion `sigma=0.25°` with the R72 angular distribution and applicable accuracy scaling, and launch-energy relative dispersion `sigma=2%` with physically positive energy. Use native deterministic sampling; no separate persistent aim-error draw or old scatter roll. Launch velocity is `sqrt(2E/m)`. Ideal same-height no-drag maximum reference ranges at `g=10 m/s²` are 160, 202.5 and 250 m respectively, not hard range limits. Preserve mechanical bounds and compatible range-increment rules. Keep trebuchet counterweight separate from structure when represented. These profiles are provisional game calibration, not historical facts.

Intermediate crew counts of three/four for Heavy/Trebuchet and an exact separate preparation/release split remain unspecified. Support full and minimum crew without invented interpolation; use the specified combined cycle for Shoot where suitable.

## 6. In-situ facing and posture; two-handed Object strikes

Implement the existing one-second in-situ facing and posture rules. Ordinary facing/posture changes cause no translation. Facing may coincide with movement and otherwise-compatible Actions. A Being rising from lying normally passes through kneeling before standing; Tumble permits the adopted exception. Complete all four separate two-handed Swing/Thrust at Being/Object variants. Apply native two-handed grip and damage rules equally to Object targets; no additional multiplier applies to weapons designed for two hands.

## 7. Authority and preserved scope

This supplement supersedes conflicting R61–R73 text only for the explicitly described mechanics, timings and calibrations. Preserve accepted bounded Action scopes as DONE unless an evidenced regression, adopted change, concrete incompatibility, erroneous acceptance evidence, or explicit owner expansion warrants reopening. Catalog additions and deferred future subsystems do not erase another variant's closure. The Action Completeness Gate and `TASKS.md` remain authoritative for separate bounded closure and overall U-ACT-FULL-003 status.

## 8. Owner clarification — siege launch-energy distribution

**Owner decision date: 2026-11-29.** For the R74 catapult and trebuchet launch-energy relative dispersion `sigma=2%`, sample a mean-corrected lognormal distribution. Given arithmetic mean reference energy `E_mean` and relative standard deviation `r=0.02`, set `sigma_log² = ln(1+r²)` and `mu_log = ln(E_mean) - sigma_log²/2`; sample `E = exp(mu_log + sigma_log·Z)` for standard normal `Z`. This preserves `E_mean`, has relative standard deviation `r`, and produces strictly positive energy. Use deterministic Encounter RNG and retain the sampled energy and its quantile in the shot receipt. The owner explicitly accepts this distribution; the distribution choice is no longer open.
