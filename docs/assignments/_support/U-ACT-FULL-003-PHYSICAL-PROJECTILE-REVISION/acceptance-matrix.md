# Acceptance matrix — U-ACT-FULL-003 physical projectile revision

Each test group needs evidence for native resolution; where a user Action is involved, demonstrate the **served Arena + shipped JavaScript** path as well. A passing fixture-only scenario is not a playable PASS. Provide real seeds, inputs, position/velocity/HP/identity receipts and save/replay checkpoints.

| ID | Scenario / invariant | Required observation |
|---|---|---|
| ACC-01 | σ=.43°, scaling /4, skill 0–20 varied **actual** accuracy allocation | Rayleigh d100 sampled, expected sigma monotonic, no duplicate skill/DEX |
| ACC-02 | Natural 1/100, 100/100, extrema and zero strategy pool | No automatic hit/fumble; lawful vector; reproducible RNG |
| ACC-03 | Untrained bow underdraw 5% capped 10% | d100 quantile; shot elevation frozen from nominal draw, impact changes |
| ACC-04 | Fixed doorway opening vs tracked Orc crossing at different times | Fixed release trajectory unchanged by Orc motion; tracked depends only on prior observed motion; incidental vs intended distinct |
| ACC-05 | Apple/Object beside Being, authored tiny Being feature | Actual first geometry contact; missed apple may hit Being; no target identity substitution |
| ACC-06 | Missed target continues into later Object/Being | No target-plane stop; actual geometry and custody persist |
| DEF-01 | Deflect readied before shot, projectile passes inside reach | Instant subsecond event before later collision, usable hand/weapon and skill check |
| DEF-02 | Projectile passes **outside** eligible hand/weapon reach | No Deflect attempt applied despite high DEX; no ghost RNG |
| DEF-03 | Unseen projectile, occupied hand, missing Unarmed skill, blocked mobility, excessive projectile weight | Lawful explicit refusal; observer privacy |
| DEF-04 | Flight time `t=1.00,.95,.80,.55,.30` s | Penalties `0,1,2,5,7` applied exactly once; boundary tests |
| DEF-05 | Barely successful roll `m=0` | No selected direction; uniform random sphere; observable actual change |
| DEF-06 | Deflect margins `m=1,2,3,4,5` | Radii `90°,45°,22.5°,11.25°,5.625°`, uniform cap-area, direction input never affects *success* roll |
| DEF-07 | Chosen direction visual UI / changed arrow path / further contact | Real user-facing direction control, accurate feedback, same arrow ID, no injury to Deflector on success |
| DEF-08 | Ordinary projectile Dodge vs comparable stationary defender | Only motion/geometry changes contact; Defense Level does not |
| SHD-01 | Size3 incoming 8 damage passive vs Active Block | Stop `3` vs `5`; shield HP loss `5` in both; ordinary armor residual |
| SHD-02 | Shield size/d10, magic, multiple missiles, one shield per attack | Existing mechanics and simultaneous allocation preserved |
| SHD-03 | Planted tower before intended Being | Panel geometric contact, same shield ID and durability; no phantom target hit |
| SHD-04 | Carried shield interception with supported impact profile | Existing shield roll triggers transient impact; stop/embed/pass postflight; no duplicated bearer damage |
| COL-01 | 80g, 115J arrow vs supported bare 9mm limewood | Pass, about 19.365m/s outgoing, target reaction recorded |
| COL-02 | Same arrow vs supported leather-faced 9mm wood | Embed, same arrow ID embedded_in same shield ID, inheriting parent motion |
| COL-03 | Same arrow vs supported 1mm steel, e=.15 | Nonpenetrating rebound ~8.04m/s backward |
| COL-04 | Low-speed nonpenetrating wood, metal, stone, elastic ball pairs | e values used only for eligible profiles, correct elastic/inelastic response |
| COL-05 | Two freely moving different-mass Objects | Momentum matches before/after within numerical tolerance; nonnegative dissipated energy |
| COL-06 | Anchored rigid target | Recorded opposite impulse on world; no false projectile-only momentum conservation |
| COL-07 | Threshold exact at Eentry, exactly Wtraverse, slight above | Deterministic boundary branch per adopted profile algorithm; no NaN/negative energy |
| COL-08 | Pass through one target then contact a later Being/Object | Correct time order, two distinct damages/receipts, one projectile ID |
| COL-09 | `e=0` and Object broken at HP0 | No automatic embed from zero restitution; destroyed Object remains one unresolved, identity-bearing aggregate, with destruction state preserved through Save/Load |
| COL-10 | Unsupported projectile/material/geometry | Explicit bounded diagnostic; no silent universal default or invented terminal coords |
| COL-11 | Sensitivity `Etraverse×.5/2`, `e±.15` | Tests demonstrate outcomes differ consistently, estimates labeled provisional |
| TIME-01 | Multiple missile flights, two Deflects, Block and movement in a single second | Correct subsecond chronology + common-snapshot Action semantics, no same-contact replay |
| SAVE-01 | Native Save/Load pending, in-flight, deflected, embedded, traversed, destroyed | Fresh-process equal outcome/ID/history/RNG/private evidence |
| SAVE-02 | Inject fault mid projectile release/interception/impact | Atomic rollback, RNG restored, exact deterministic retry |
| ARENA-01 | Genuine Generate/Load equipped scenario with Nock/Shoot, Throw, Deflect direction widget, shields, Dodge | Served HTTP and shipped JS tests, honest manual Chrome VERIFY vs PASS |
| REG-01 | Existing r71 Bow cycle and hand resources, crossbows/repeater/Ballista, melee Parry/Dodge and criticals | Existing supported paths unbroken; actual focused regression evidence |
| DOC-01 | README effective authority, decisions/supplements and tables, TASKS | No conflicting live rules or inflated DONE claims |

**Report format:** For each ID: PASS (source/tests/demo) / PARTIAL (exact gap) / UNSUPPORTED (reason), plus command and measured duration. If scenario depends on current Arena fixture not available in production, it is PARTIAL for playability. Prior documents are historical snapshots; inspect actual repo and adjust names of existing tests to what is present.
