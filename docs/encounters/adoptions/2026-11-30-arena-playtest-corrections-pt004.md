# Adopted Arena playtest corrections — PT-004 (2026-11-30)

**Authority:** Owner-adopted execution and interface clarifications to the bounded Arena implementation. These corrections do not change Action durations, resolution formulas, or the adopted R61/R78 combat rules.

## Encounter start

A successfully loaded pristine Encounter is active and playable immediately at its saved time. In a time-zero Arena, eligible Actions are selectable as soon as Load succeeds. Activation records the native progression mode without advancing Encounter time, consuming RNG, creating Actions, or changing pending Actions. Newly generated Arena sessions also enter this same active time-zero state. Run remains an ordinary movement Action and does not initialize the Encounter.

## Search and Listen

Search and Listen are target-free Actions. Their eligibility does not depend on selecting a Being or Object, or on the existence of an unfamiliar Being or represented discovery candidate. Each resolves at its adopted duration using applicable authored premises and discovery difficulties. With no represented candidate, resolution records no discovery without inventing information or revealing objective identity or properties. Successful discovery publishes only appropriate observer-owned evidence; Reality remains independent of Awareness and Observation. No general sound-propagation or statistical-perception subsystem is implied.

## Drop

When the acting Being holds an eligible Object, Drop is available from the Action catalog and presents eligible held Objects as Action parameters. A separate Object inspection step is not required. Native custody, functional-hand availability, timing, and persistent Object identity continue to govern resolution.

## Object strikes

Swing at Object, Thrust at Object, Two-handed Swing at Object, and Two-handed Thrust at Object share the same perceived Object target categories. A perceived Object within lawful reach at resolution may be selected whether unattended, attended, held, worn, carried, protected, or represented as an animated Being. The applicable adopted R78 resolution governs its circumstances. Two-handed weapon-use requirements remain in force. Missing magical-save provenance remains fail-closed. Arena selection does not reject a target early solely for reach; reach and physical path resolve natively at the Action boundary.

## Scenario packages

The owner prioritizes rapid development over backward compatibility. When implementation changes invalidate supplied current-format playtest starts, regenerate the complete 17-scenario package after source changes and verify it against a fresh production server. Current-format strict Save validation remains mandatory. Preserve the seven original historical projectile archives byte-identically.
