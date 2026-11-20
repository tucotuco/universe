# Physical archery calibration and rule delta

**Status: PROPOSAL / NOT ADOPTED.** This note records a runnable experimental
vertical slice and a small set of decisions needed before ordinary Shoot can
use it. The user's 2026-11-19 physical-archery direction approves the design
principles, not the scenario values or action contract below.

## What the current sources say

- Revision 61's [Archery and Bows Table](../encounters/encounters-working-draft-adopted-r61.md#archery)
  gives the Long Bow `T=6`, `D=6`, `P`, a 30 yd range increment, and a maximum of
  ten increments. Its combat [Shoot Action](../encounters/encounters-working-draft-adopted-r61.md#shoot)
  says timing is weapon timing and points back to Archery; it does not define
  ammunition custody, release boundary, projectile speed/time aloft, or an
  impact/landing procedure for arrows. The ten-increment maximum remains an
  adopted *game eligibility* rule until expressly revised.
- `src/config/weapons.tsv` has Longbow `T=6, D=6, P`; it has no Shortbow row,
  although Revision 61 lists Short Bow. `src/config/objects.tsv` defines
  `Arrow (ea.)` at **0.3 lb**. This increment leaves that configured mass
  unchanged. Conversion is `0.3 lb × 0.45359237 = 0.136077711 kg`.
- Revision 62's `g=10 m/s²` drag-free model, height inputs, and Throw defaults
  are for Throw. They do not supply an archery launch height or loading rule.
  The Throw resolver derives speed from Strength and mass; that is a separate
  game mechanic and is not used by experimental archery.
- Composite-bow rules continue to grant their existing Strength modifier to
  damage and range increment, and disallow use for a negative modifier. They
  do not establish a draw-strength threshold or alter a fixed bow's energy.
- The 2026-11-15 multiple-shield supplement retains prior-round perceptibility
  for allocation. The 2026-11-18 tower-cover supplement adopts the two-second
  plant, finite vertical panel, collision, stop, and durability consequences;
  it does not create a Shoot Action.

## Proposed per-instance data shape

The implemented experimental tag `universe.experimental_archery_profile`
records explicit scenario facts on one realized bow:

| Field | Meaning | Current experimental use |
|---|---|---|
| `effective_energy_j` | Energy transferred to this projectile, already net of any efficiency | Required; example uses 100 J |
| `ammunition_type` | Exact supported native Object type | Required; `Arrow (ea.)` |
| `preparation_seconds` | Scenario-authored time to this release | Required; 2 seconds, not global |
| `between_release_seconds` | Minimum time between releases from this bow | Required; reads adopted Longbow T=6 |
| `strength_compatible` | Scenario-authored compatibility for this particular Being and bow | Required; `true` in the bounded scene, no threshold inferred |
| `release_height_m` | Explicit release point above the Being's position | Required; example uses 1.2 m |
| `elevation_degrees`, `azimuth_degrees` | Explicit launch direction | Required; example uses horizontal, 0° azimuth |
| `landing_elevation_m` | Explicit terminal plane for this bounded scene | Required; example uses z=0, not a world default |
| Arrow `weight` | Native Object mass in pounds, converted once to kilograms | Read from the same Arrow Object ID |

Launch speed is `sqrt(2 × effective_energy_j / projectile_mass_kg)`. Effective
energy is not draw force or stored bow energy, so no efficiency multiplier is
applied a second time. The rule-neutral calculation tests also cover a 180 J,
0.12 kg pair (`54.772 m/s`). The transparent 100 J / 0.090 kg fixture yields
`47.140 m/s` and equal-height ideal maximum range `222.222 m` at `g=10`; those
values are test inputs, not historically calibrated bow defaults. The native
demo instead uses the configured 0.3 lb Arrow, yielding `38.337 m/s`.

Future catalogue data could add an optional, explicitly defined draw/use
requirement and an optional measured or estimated energy interval. Neither is
implemented. A Being's Strength must not scale a fixed energy value.

## Minimal suggested rule delta

Keep range increments as accuracy/DC bands. Represented continuous flight
determines the physical path and reach. Replace the ten-increment *physical*
cutoff only through an adopted rule revision; until then keep the current cap
for ordinary production Shoot. Preserve the table and its D/PT/timing values
for compatibility until a calibration is explicitly adopted. Do not apply the
Throw table's height-dependent range increment to a bow.

| Operative decision | Existing authority / gap | Recommended proposal |
|---|---|---|
| Between-shot timing | Bow T is stated between shots | Retain T as minimum between releases; keep any load/prepare time separately specified |
| First preparation and ammunition custody | Not specified for bows | Specify a ready/loaded bow state and exact Arrow ID; reject missing or ambiguous custody |
| Release boundary | Not specified | Freeze source, bow, arrow, release point, aim and energy in the scheduled Action; publish on its completion boundary |
| Aim/elevation | Accuracy intent exists; ballistic launch angle does not | Store explicit per-Action aim/elevation; never aim at future target coordinates |
| Projectile calibration | No adopted energy/mass values | Add per-bow transferred energy and per-Arrow measured mass; label estimates and preserve their source/uncertainty |
| Strength compatibility | Composite-bow restriction only | Do not invent a universal threshold; adopt any draw requirement per bow and define its Being comparison separately |
| Impact and terminal surface | Tower collision is adopted; general terrain/body/Object outcomes are incomplete | Use represented continuous geometry and adopted collision effects; require explicit scenario terrain until general terrain is adopted |
| Aerodynamics | Drag and wind are deferred | Start with adopted `g=10`, drag-free flight; adopt coefficients only with evidence and a separate decision |
| Damage versus impact energy | Existing bow D/PT are specified | Keep existing damage/armor/shield/critical rules; track impact energy as evidence, not a replacement damage rule |
| Maximum range | Ten increments currently caps range | Preserve cap in production until adoption; then separate physical reach from hit difficulty |

No external historical calibration source was consulted for bow energy or
arrow-mass estimates. Do not treat a representative historical profile as
verified unless its source is added and independently checked.

## Current executable boundary

`examples/experimental_archery_native.py` declares `experimental bow shot`;
it is an exact native base Action evaluated and settled through native
Encounter publication, projectile history, and Save/Load. It is explicitly
**EXPERIMENTAL / NOT ADOPTED**, is not canonical Shoot, and has no generated
Arena control. The example uses a native carried Longbow, the native configured
Arrow object, a two-second plant Action for a second Being's tower shield, and
the adopted tower obstacle/durability procedure. Its level z=0 endpoint and
horizontal aim are scenario facts. No being-target hit/miss route, Object
target attack, general recovery, or observer-facing archery control is claimed.
