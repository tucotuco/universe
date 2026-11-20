# Physical archery profile catalogue — implementation candidate

**Status:** implemented candidate for coordinator review; not yet an adopted
Encounter supplement. This document replaces neither Revision 61 nor its
damage, penetration, timing and accuracy values until adopted. The runtime
catalogue is `src/archery_catalog.py`; the same values and compatibility
envelopes are tested in `tests/test_canonical_shoot.py`.

## Provenance and method

Revision 61 supplies launcher names, `T`, `D`, penetration, range increments,
the ten-increment maximum, and repeating-crossbow cartridge reload time. The
candidate keeps `T` as the minimum between releases and keeps `D` and
penetration. It replaces the ten-increment physical ceiling with an accuracy
penalty of `ceil(horizontal yards / increment) - 1`; projectile reach is set
by its realized speed and the represented trajectory. The old composite-bow
`+5 yd per Strength modifier` range increase is removed; composite Strength
contributes only to damage as Revision 61 says.

Museum evidence describes a wide spread of surviving Mary Rose bow draw
weights and arrows, and an experimental reconstruction program; it does not
identify the effective energy of each Universe table row. A Met collection
crossbow bolt is 65 g, while the Met study discusses a 74 g specimen bolt.
Museum descriptions of repeating crossbows establish the lever/magazine
mechanism and their comparatively short range. The figures below are therefore
**bounded game-design estimates**, not measurements of historical named
variants. They deliberately use representative modern/experimental-scale
energies only as plausibility anchors. No drag-free maximum is described as an
effective range.

Sources: [Mary Rose Trust, Archery and longbows on the Mary Rose](https://maryrose.org/discover/collections/the-weaponry-of-the-mary-rose/longbows-and-arrows/);
[The Met, A Deadly Art: European Crossbows, 1250–1850](https://resources.metmuseum.org/resources/metpublications/pdf/A_Deadly_Art_European_Crossbows_1250_1850.pdf);
[Musée de l'Archerie et du Valois, Repeating crossbow](https://www.musee-archerie-valois.fr/en/2021/10/01/repeating-crossbow/).

All masses are native Object pounds converted once with exactly
`0.45359237 kg/lb`; `v = sqrt(2E/m)`. Energies are transferred projectile
energies; efficiency is not applied a second time. Arrow, bolt and dart masses
below are selectable per Object, and a realized launcher may override its
reference energy with `universe.archery_energy_j`. Existing saved Objects keep
their own saved weight; the legacy `Arrow (ea.)` remains 0.3 lb.

## Executable reference rows

| R61 launcher | Compatible ammunition; reference mass | Estimated energy | Derived reference speed | First preparation | R61 `T` | Increment | R61 `D` / PT | Strength or mechanism | Confidence |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| Short bow | Arrow (light), 60 g; Arrow (war), 80 g | 65 J | 46.5 m/s (60 g) | 2 s | 6 s | 20 yd | 4 / P | STR ≥ 8 | Low; generic self-bow proxy |
| Pellet bow | Stone/lead pellet, 35 g | 20 J | 33.8 m/s | 2 s | 6 s | 30 yd | 5 / B | STR ≥ 8 | Low; energy and drag are estimates |
| Long bow | Arrow (light), 60 g; Arrow (war), 80 g | 115 J | 53.6 m/s (80 g) | 2 s | 6 s | 30 yd | 6 / P | STR ≥ 10 | Low; experimental longbow scale, row is representative |
| Composite short bow | Arrow (light), 60 g; Arrow (war), 80 g | 90 J | 52.6 m/s (65 g calibration proxy) | 2 s | 6 s | 20 yd | 4 / P | STR ≥ 8; retains STR damage modifier | Low; no variant-specific measurement |
| Composite long bow | Arrow (light), 60 g; Arrow (war), 80 g | 135 J | 58.1 m/s (80 g) | 2 s | 6 s | 30 yd | 6 / P | STR ≥ 8; retains STR damage modifier | Low; no variant-specific measurement |
| Hand crossbow | Light hand bolt, 30 g | 15 J | 31.6 m/s | 3 s | 7 s | 10 yd | 4 / P | Manually spanned; no bow draw STR gate | Low; game estimate |
| Light crossbow | Light bolt, 75 g | 70 J | 43.2 m/s | 4 s | 8 s | 25 yd | 8 / P | Manually spanned; no bow draw STR gate | Low; museum bolt masses anchor mass scale only |
| Heavy crossbow | Heavy bolt, 100 g | 180 J | 60.0 m/s | 5 s | 9 s | 40 yd | 10 / P | Mechanical spanning; no bow draw STR gate | Low; game estimate |
| Repeating crossbow | Repeating bolt, 30 g | 20 J | 36.5 m/s | 2 s | 2 s; 30 s to reload six in R61 | 25 yd | 8 / P | Six-bolt lever magazine | Low; museum mechanism evidence, performance estimate |
| Ballista | Ballista bolt/dart, 1,200 g | 2,200 J | 60.6 m/s | 6 s | 18 s | 40 yd | 15 / B,P | Mounted, crew-operated object; crew logistics bounded | Very low; scaled game estimate |

The `65 g` composite-short calibration velocity in the implementation-policy
seed table is illustrative; the executable Arrow Objects are 60 g and 80 g,
so each realized pair derives its own speed. For example, a 115 J Long Bow and
an 80 g war arrow produce 53.6 m/s, while the 20 J Pellet Bow with a 35 g
pellet produces 33.8 m/s. These are catalogue-derived launch speeds, not
measured weapon performance. The model is drag-free, so travel time and
effective range can overstate real flight, especially for a pellet. Wind,
drag and aerodynamic coefficients remain out of scope for this first candidate;
the table labels that limitation rather than presenting ideal ballistic range
as real range.

## New mechanics in the candidate

- One `ShootAction` names the held launcher, the same carried missile Object,
  and a currently perceived Being target. Preparation is a single scheduled
  command; initial preparation values above are new conventions. `T` remains
  the minimum between successful releases.
- A normal bow requires the table's candidate minimum Strength; a composite
  bow does not gain energy from Strength. Crossbows do not use hand-bow draw
  strength. Spanning mechanisms and the six-bolt repeating magazine need
  persistent ready/load state before a full implementation may claim those
  variants complete; current code only selects their profile and ordinary
  between-release time.
- At release the lower ballistic arc is solved to the perceived Being's
  represented vertical centerline (72% shooter height to 55% target height).
  The speed must physically reach that point. The aim is frozen; no later
  target coordinates redirect flight. A represented planted tower intercepts
  first. Ordinary shield, armor, attack and damage use the native arrival
  resolver and retain missile Object identity.
- Non-hit attacks currently retain an unresolved physical destination after
  target contact. A continuous miss path to a represented final surface,
  generated-body collision geometry, incidental Object attack consequences,
  and Object-target selection remain incomplete. The current body target is a
  vertical point/height proxy rather than a complete anthropometric collision
  envelope; this is an explicit acceptance gap.
- Ballista crew count, emplacement/recoil, material-specific missile damage,
  repeating magazine custody/reload, and spanning choices are bounded and
  must not be counted as supported full paths yet.

## Save compatibility

Only new Object-definition rows are added. The old `Arrow (ea.)` and
`Bolt, hand crossbow` definitions are not rewritten. Native saves serialize
realized Object weights and will not replace them from these reference rows.
The new Shoot Action and its projectile flight use the existing native graph,
history, identity and rollback pathways; old Saves lacking new Shoot-only
fields remain readable.
