# Phase 3 scenario-to-Action index

Every canonical Action ID is listed below. Loading a scenario makes its Encounter active at the saved time without advancing it; Run remains ordinary movement. A scenario reference identifies a prepared starting state, not a guarantee that the Action is immediately actionable: follow the catalog’s current eligibility and reason text, then satisfy prerequisites through native Actions. Search and Listen are target-free. No hidden entity ID needs to be entered. Scenario IDs refer to files described in [the owner walkthrough](README.md). The full 65-row scenario-00 starting-state audit, including exact visible reasons and Drop's Dagger parameter, is in the [PT-004 availability snapshot](../../docs/reports/PT-004-scenario-00-action-availability.json).

| Canonical ID | Action | Scenario and owner path |
|---|---|---|
| `deflect` | Deflect | 08 (success reference), 09 (failure reference) |
| `delay` | delay | 00, 02 |
| `pick-up` | Pick up | 01 |
| `ready-object` | ready object | 01, 03 |
| `run` | Run | 00 |
| `shoot-fixed-location` | Shoot at Location | 04, 06, 07, 13–15 |
| `spot` | Spot | 10 |
| `block` | Block | 00, 01 |
| `dodge` | Dodge | 00, 08 |
| `parry` | Parry (armed) | 00, 01 |
| `parry-unarmed` | Parry (unarmed) | 02 |
| `yield` | Yield | 00 |
| `charge` | Charge | 00 |
| `coup-de-grace` | coup de grace | 00, 02 (conditional; no helpless target is pre-authored) |
| `feint-armed` | feint (armed) | 00, 01 |
| `feint-unarmed` | feint (unarmed) | 02 |
| `shield-bash` | Shield bash | 01 |
| `shoot-object` | Shoot at Object | 01, 04–07 (choose only a visible, profile-supported Object) |
| `stun` | Stun | 02 (eligibility is weapon/body dependent) |
| `subdue` | Subdue | 01, 02 (eligibility is weapon/body dependent) |
| `swing-at-being` | swing at being | 00, 01 |
| `throw` | throw | 00, 01, 03 |
| `thrust-at-being` | thrust at being | 00, 01 |
| `touch` | Touch | 02 |
| `two-handed-swing-at-being` | two-handed swing at being | 01 (pick up the Greatsword) |
| `two-handed-thrust-at-being` | two-handed thrust at being | 01 (pick up the Greatsword) |
| `listen` | Listen | 10 |
| `search` | Search | 10 |
| `don-shield` | don shield | 01 |
| `draw` | Draw | 03 |
| `drop` | Drop | 01, 03 |
| `orient-tower-shield` | Orient Tower Shield | 01 (Plant the Tower shield first) |
| `plant-tower-shield` | Plant Tower Shield | 01 |
| `regrip` | Regrip | 01, 03 |
| `remove-shield` | remove shield | 01 |
| `break-weapon-armed` | break weapon (armed) | 00, 01 (conditional on legal contact/defense) |
| `disarm-armed` | disarm (armed) | 00, 01 (conditional on legal contest/contact) |
| `disarm-unarmed` | disarm (unarmed) | 02 (requires the represented unarmed path and opponent weapon) |
| `swing-at-object` | swing at object | 01 (stationary Brick/Rock) |
| `thrust-at-object` | thrust at object | 01 (stationary Brick/Rock) |
| `two-handed-swing-at-object` | two-handed swing at object | 01 (Greatsword; Object must be reachable) |
| `two-handed-thrust-at-object` | two-handed thrust at object | 01 (Greatsword; Object must be reachable) |
| `break-hold` | break hold | 02 (only after a live Being Grip exists) |
| `bull-rush` | bull rush | 16 (activate first; one declared target; aligned Being obstruction) |
| `end-run` | end-run | 00 (requires a legal occupied route and target state) |
| `grab-being` | grab being | 02 (Touch/reach and contest prerequisites) |
| `grab-object` | grab object | 01, 11, 12 (free hand/reach/contest as applicable) |
| `grapple` | grapple | 02 (requires legal contact and the represented Grip/position prerequisites) |
| `grapple-escape` | grapple escape | 02 only if another Being establishes a live Grip on the actor; this is not pre-primed |
| `overrun` | overrun | 00 (lawful same-space approach and represented contest prerequisites) |
| `pin-from-above` | pin from above | 02 after a lawful Grapple/position sequence |
| `pin-from-below` | pin from below | 02 after a lawful Grapple/position sequence |
| `pull` | Pull | 11, 12 (after Grip; follow lawful direction and obstruction reasons) |
| `release-grip` | release grip | 02, 12 (release the selected Grip only) |
| `reverse` | reverse | 02 after a lawful Grapple/position sequence |
| `takedown` | takedown | 02 after a lawful Grapple/position sequence |
| `trip` | trip | 02 after a lawful Grapple/position sequence |
| `wrest` | wrest | 02 (requires a held Object and lawful contest) |
| `nock` | Nock | 04–07 (compatible carried Arrow/bolt and launcher state) |
| `break-weapon-unarmed` | break weapon (unarmed) | 01, 02 (conditional on unarmed state, legal contact and weapon) |
| `move` | Move | 00, 02 |
| `change-facing` | Change facing | 00, 02 |
| `change-posture` | Change posture | 00, 02 |
| `span-crossbow` | Span crossbow | 06, 07 (two hands and eligible crossbow) |
| `load-crossbow` | Load crossbow | 06, 07 (eligible crossbow and compatible ammunition) |

## Coverage limits

- The catalog has 65 canonical IDs. Availability remains state-dependent; the walkthrough calls out grappling, helpless-target, weapon, grip, crew, skill, and geometry prerequisites.
- The sample generated player has no acquired Multi-action rank. Simultaneous Actions by different Beings can still be scheduled together; an overlapping Action set for one Being that requires a rank is unavailable in these starts.
- No unsupported magical save provenance, unregistered projectile/material profile, or deferred mounted/environmental mechanic is manufactured for playtest coverage.
