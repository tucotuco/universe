# Object readiness inventory — R77 Phase 1

Generated from the three current Object definition tables: `objects.tsv` (37 rows), `weapons.tsv` (141 rows), and `armors.tsv` (20 rows), for 198 catalog entries. Rows are table definitions; repeated names across tables are retained because they are distinct definitions. Timing shown for weapons applies the existing one-third, floor-to-seconds weapon Ready rule. Crossbow operations, Throw timing, armor operations and ammunition handling stay with their distinct adopted Actions.

**Adoption boundary:** R77 does not silently make the proposed missing values operative. The classification identifies existing adopted timing/Action ownership where present and marks the remaining preparation-property gaps for owner approval. “0s by formula” means no separate Ready Action is scheduled; it is not a zero-duration Action. Unknown remains unknown.

| Definition table | Object type | Current classification | Current timing / proposal status |
|---|---|---|---|
| Object | Boar | Ready not applicable | Creature/Being-like Object definition |
| Object | Bull | Ready not applicable | Creature/Being-like Object definition |
| Object | Linen pillow | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Silk pillow | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Breeches | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Cap | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Ale (pint) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Beer (pint) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Awl (leather) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Backpack (80 lb. capacity) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Adder's-tongue ointment (oz.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Birthwort (oz.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Amaryllis stalk (ea.) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Belladonna (oz.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Brick | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Brocade (yd.) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Arrow (ea.) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, hand crossbow | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, hand crossbow (light) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Arrow (light) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Arrow (war) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Pellet (stone) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Pellet (lead) | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, light crossbow | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, heavy crossbow | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, repeating crossbow | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Bolt, ballista | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Dart, ballista | Preparation included in another Action | Nock/Span/Load/Shoot or Throw timing governs this ammunition/payload use |
| Object | Barley, rye, corn  (lb.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Beef (lb.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Acid (strong, oz.) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Acorns (lb.) | Missing preparation property | Use-specific preparation (e.g. consume/apply/process) is not defined; proposal requires owner approval |
| Object | Bit and Bridle | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Halter | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Barge | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Canoe (small) | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Object | Rock | Missing preparation property | Object-specific preparation operation/duration not authored; proposal requires owner approval |
| Weapon | Aklys | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Arm | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 3) |
| Weapon | Armor spike | Existing positive Ready duration / zero-by-formula motion | thrust 2s (source timing 6) |
| Weapon | Atlatl | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Bardiche | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Bastard sword | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Battle scythe | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Battleaxe | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Bec de corbin | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Blowgun | Preparation included in another Action | Ranged/Throw preparation follows the adopted release Action; no separate Ready inferred |
| Weapon | Bo stick | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Bola | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Boomerang | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Broadsword | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Caltrops (Tetsu-bishi) | Preparation included in another Action | Ranged/Throw preparation follows the adopted release Action; no separate Ready inferred |
| Weapon | Chain | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Chakram | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Chijiriki | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Club | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Dagger | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Punching dagger (Katar) | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Dart | Existing positive Ready duration / zero-by-formula motion | thrust 1s (source timing 4) |
| Weapon | Falchion | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Fang | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Fauchard | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Fauchard-fork | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Heavy flail | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Light flail | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Garrote | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5) |
| Weapon | Gauntlet | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Locked gauntlet | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Spiked gauntlet | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Glaive | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Glaive-guisarme | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Greataxe | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Greatclub | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Greatsword (2-handed) | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Guisarme (Bill hook) | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Guisarme-voulge | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Halberd | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Halfspear | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Hammer | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Handaxe | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Harpoon | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Hook fauchard | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Hooked net | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Javelin | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Jo stick | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Kama (Sickle) | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Katana | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Kau sin ke | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Kawanaga | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Kiseru | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Knife | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Kukri | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Kumade | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Kusari-gama | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Lajatang | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Heavy lance | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Light lance | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Medium lance | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Lasso | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Leg | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Lochaber axe | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Longsword | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Lucern hammer | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Heavy mace | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Light mace | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Machete (Parang) | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Man catcher | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Military fork | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Morningstar | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Nagimaki | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Naginata | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Needle (Pin) | Existing positive Ready duration / zero-by-formula motion | thrust 1s (source timing 4) |
| Weapon | Nekode | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Net | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Nunchaku | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Partisan | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Heavy pick | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Light pick | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 4) |
| Weapon | Pike | Existing positive Ready duration / zero-by-formula motion | thrust 2s (source timing 6) |
| Weapon | Quarterstaff | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Portable ram | Existing positive Ready duration / zero-by-formula motion | thrust 2s (source timing 6) |
| Weapon | Six-person ram | Existing positive Ready duration / zero-by-formula motion | thrust 2s (source timing 6) |
| Weapon | Suspended ram | Existing positive Ready duration / zero-by-formula motion | thrust 4s (source timing 12) |
| Weapon | Ranseur | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Rapier | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Sai (Jitte) | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Sap (Blackjack) | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5) |
| Weapon | Scimitar | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Scourge | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5) |
| Weapon | Short sword | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Shuriken | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5) |
| Weapon | Siangham | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Sling | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Spear | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Spetum | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Spiked chain | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6) |
| Weapon | Staff-sling | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Stone | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Tetsubo | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Three-piece staff | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Tomahawk | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Trident | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Uichi-ne | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Voulge | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Wakizashi | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 4) |
| Weapon | Warhammer | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 1s (source timing 5) |
| Weapon | Whip | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5) |
| Weapon | Shortbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Pelletbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Longbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Composite shortbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Composite longbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Hand crossbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Light crossbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Heavy crossbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Repeating crossbow | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Ballista | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Light catapult | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Heavy catapult | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Trebuchet | Preparation included in another Action | Use adopted Nock/Span/Load/Shoot/Throw operation as applicable; no generic Ready inferred |
| Weapon | Wooden buckler | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Buckler | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Small wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Small shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Medium wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Medium shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Large wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Large shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Tower shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 7); thrust 2s (source timing 7) |
| Weapon | Spiked wooden buckler | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Spiked buckler | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Spiked small wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 4); thrust 1s (source timing 4) |
| Weapon | Spiked small shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Spiked medium wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 1s (source timing 5); thrust 1s (source timing 5) |
| Weapon | Spiked medium shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Spiked large wooden shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Spiked large shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 6); thrust 2s (source timing 6) |
| Weapon | Spiked tower shield | Existing positive Ready duration / zero-by-formula motion | swing 2s (source timing 7); thrust 2s (source timing 7) |
| Armor | No armor | Ready not applicable | No armor Object preparation |
| Armor | Gauntlet | Preparation included in another Action | Attack preparation follows the corresponding weapon motion; worn/hand state remains separate |
| Armor | Locked gauntlet | Preparation included in another Action | Attack preparation follows the corresponding weapon motion; worn/hand state remains separate |
| Armor | Spiked gauntlet | Preparation included in another Action | Attack preparation follows the corresponding weapon motion; worn/hand state remains separate |
| Armor | Normal clothing | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Cold clothing | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Very cold clothing | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Padded armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Leather armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Studded leather armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Ring mail | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Chain shirt | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Hide | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Scale mail | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Brigandine armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Chain mail | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Breastplate | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Banded armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Half-plate armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |
| Armor | Full plate armor | Preparation included in another Action | Wear/remove is an armor operation, not native Ready preparation |

## Proposed missing properties and rationale

- **Ordinary held, manually prepared tool or item:** proposed 1 second for a single simple preparation once the Object is already in the user’s hand and the use is specified. This leaves Draw, Pick up, retrieval, and the consuming/use Action distinct. Rationale: provides a positive native Action duration and avoids conflating custody with preparation. Approval is needed before applying it to any listed type.
- **Food, drink, medicine, ingredients, clothing, and bulk material:** no universal duration proposed. Their use can involve consumption, application, donning, processing, or another Action; the Object type alone does not identify the intended use. Define a per-use property and duration before enabling Ready.
- **Creature definitions, `Arm`, `Leg`, and `No armor`:** proposed Ready applicability `false`; these are not independently prepared Objects. Approval is needed for catalog schema treatment if the owner intends any of them to be readyable.
- **Ammunition, bows, crossbows, and siege payloads:** preserve the existing operation-specific Actions and Throw/Shoot timing. No generic Ready is proposed where that would duplicate Nock, Span, Load, or release preparation.

## Owner decisions still required

1. Approve, reject, or revise the proposed 1-second preparation for each eligible ordinary held tool/item type; the inventory labels every presently unauthored type individually.
2. Define use-specific preparation properties and timing for food/drink, medicine, ingredients, clothing, and material Objects where Ready is desired.
3. Confirm the `Ready not applicable` treatment for creature/anatomical definitions and `No armor` if those definitions must remain in the generic Object catalog.

These are actual missing Object preparation properties required by the owner’s R77 intrinsic-property requirement. They do not block independent implementation of the unified Ready mechanism, its existing weapon/crossbow profiles, or the Search/Bull Rush work.
