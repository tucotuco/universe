# Universe–Geology product inquiry boundary

**Status:** Owner-established architectural boundary, 2026-11-21. **This is not an executable API specification, a probability model, an adopted Encounter rule, or authorization to implement.** The source intake is [`IDEA-SUB-20261121-GEO-PRODUCTS-001`](../ideas/processed/IDEA-SUB-20261121-geological-products-and-discovery.md). The one deferred integration task is [U-GEO-002 in TASKS.md](../../TASKS.md).

## Central question and two-way geological reasoning

The geological inquiry is: **“Given the geology of this area, what products could its geological processes have produced?”** It must support both targeted questions about a named product (for example emerald, smoky quartz, gold, or obsidian) and open-ended questions that infer candidate products from a setting and its history. Open-ended inquiry matters because an explorer may encounter something they did not anticipate. Geological products include nonmineral materials such as obsidian (volcanic glass).

Reasoning must work in both directions: a product implies formation conditions that should be checked against geology, while a setting, source rocks, processes, assemblages, and history constrain plausible products. Related products can share causes and therefore have correlated conditional probabilities. Separate unrelated random draws must not create a mutually inconsistent geology. Any provider probability and any persistent actual occurrence belong to Universe Geology, conditioned on its established geological history.

## Existence, search, and area semantics

Two different uncertain events must remain separate:

1. **Geological existence:** whether a qualifying occurrence is conditionally plausible or has been realized in objective geological history.
2. **Being encounter, detection, and recognition:** whether a particular Being's interaction lets them encounter, detect, identify, or understand a particular realized occurrence.

The second event cannot create or erase the first. A failed search does not prove absence. Repeating a search cannot create a fresh deposit. A Being may physically encounter a valuable material without recognizing it; geological occurrence is not the Being's knowledge, belief, or valuation.

A uniform random sample over surface area estimates the fraction of that area meeting a point property. It is not the probability that the whole area contains at least one occurrence above a chosen amount or quality. A future inquiry must give meaningful geographic and temporal scope and a qualifying occurrence criterion. Depth, accessibility, quantity, and quality belong in that criterion where relevant. Conditional potential, objective realized presence or absence, inaccessible presence, unresolved geology, and provider capability limits are different facts. `UNKNOWN` and `NOT_MODELED` are not `ABSENT`.

Nested, overlapping, repeated, and order-varied queries at different scales must refer to the same world. They must respect already-realized locations, identities, time, and geology; a later finer query may refine unresolved detail but cannot contradict committed history. Resolution is on demand from established planetary and regional processes, not an exhaustive precomputed mineral map. Occurrence identities, provenance, random decisions, provider versions, and portable continuation must remain stable across saves and processes.

## Ownership boundary

| Universe Geology owns | Universe owns |
| --- | --- |
| Geological evolution and history; rock and material origin; geological processes and assemblages; product plausibility and conditionally modeled occurrence; on-demand occurrence realization, stable occurrence identity, geological properties, and provenance. | Being Actions, category/product search plans, skills, methods, effort and duration; observer-owned evidence and beliefs; encounter, detection, recognition and accessibility during interaction; contextual cultural, technological and economic valuation; extraction, possession, use and exchange. |

The boundary is about authority, not a requirement to duplicate one repository's logic in the other. Universe may request geologically eligible candidates or query an occurrence, then resolve Being interaction through Reality, Observation, and Belief. The provider's objective query result is not automatically evidence available to a Being. A visible rock can be encountered without being identified as valuable; a later valuation depends on the Being's culture, technology, needs, and market context, not an intrinsic geology-owned trade price.

Preserve Universe's observer ownership/privacy, native Action scheduling and common-boundary settlement, deterministic coherent statistical-to-realized sampling, stable identities, explicit evidence, and persistence/rollback. A provider query must not grant omniscience to an observer or bypass native Action/evidence boundaries.

## Future interface boundary (semantic constraint, not schema)

A future versioned provider contract must be able to express both:

- a **targeted inquiry** for a named product and a **candidate-products inquiry** from geology, setting, and established history; and
- the inquiry's geographic footprint, epoch/time, and a qualifying occurrence criterion that can specify depth/access, amount, or quality where needed.

Its semantics must distinguish conditional candidate/potential information from an occurrence already realized in objective history; realized presence from confirmed absence; accessibility from presence; and both from a Being's search evidence or belief. It must be able to say the relevant geology is unresolved or that the provider has `NOT_MODELED` the requested capability. Such outcomes cannot be converted into absence. Actual occurrence answers must preserve stable identity, provenance, location/time consistency, and reproducibility across overlapping and refined queries.

These are concepts the interface must eventually carry, **not committed field names, payloads, formulas, rates, timers, or discovery procedures**. Those remain undesigned. In particular, this note does not define a geological occurrence distribution, a Being Search Action's duration or probability, a discovery formula, an Object adapter, or a trade-value model.

## Deferred scope and linked foundations

This is future integration only. Fossil generation and discovery are explicitly deferred until geological and biological/ecological histories can be made coherent together. No mineral generator, Being-search implementation, provider API field, search rate, or Encounter rule is introduced here.

Use the following current Universe foundations without duplicating their scope:

- [U-GEO-001](../../TASKS.md) — multiresolution geography and environment.
- [U-SPOT-002](../../TASKS.md) — general category-directed Search and discovery.
- [U-GEN-002](../../TASKS.md) — correlated statistical-to-realized constraints.
- [U-OBS-002](../../TASKS.md) — fallible observation and epistemic uncertainty.
- [U-PER-002](../../TASKS.md) and accepted [U-PER-SCALE-001 persistence evidence](../reports/archive/U-PER-SCALE-001-report.md) — current supported Save/Load foundations; not a promise of arbitrary future provider state.
- [`docs/tasks/broader-universe.md`](../tasks/broader-universe.md) — broader-world roadmap.

The implementation prerequisites and cross-domain acceptance remain solely in [U-GEO-002 in TASKS.md](../../TASKS.md). This document records the boundary; it is not another task or ideas register.
