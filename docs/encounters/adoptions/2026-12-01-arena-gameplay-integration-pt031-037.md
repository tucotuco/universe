# Arena gameplay integration — PT-031–PT-037

**Adopted:** 1 December 2026 by owner direction in the U-ACT-FULL-003 gameplay-integration assignment. These decisions refine Arena execution and observation; they do not add Action IDs or broaden the 65 bounded Action scopes.

## Direct attack selection and atomic replacement

A perceived Being is an Action parameter. Swing and Thrust rows remain available for selection before a target is chosen, including while the target is beyond current reach. The selected target's native eligibility preview decides whether the Action can be staged. Reach and path resolve at the ordinary Action boundary.

An ordinary Action draft implicitly proposes replacement of the actor's unfinished Action/Choice. Native cancellation, reservation changes, movement-plan changes, and RNG/time changes occur only after successful Set or Commit. Undo and dismissal preserve committed state. Empty submission is a no-op. Explicit multi-Action composition continues to use its distinct native rules. A separately chosen destination owns the single movement trajectory; an implicit melee approach does not override it.

## Observer recognition and Action presentation

A Being with any skill in a weapon group recognizes specific currently visible weapons in that group; otherwise the observer recognizes the group. A currently visible armor Object is presented by its represented armor type. Recognition is observer-owned and does not grant access to hidden native type, skill ranks, or designations. The present observation model has no distinct concealment property; concealed-armor behavior cannot be separately exercised until that premise is represented. The existing visibility evidence remains controlling.

Action target selectors keep accessible names without visible duplicate “Target” headings. Set and Commit present only the committed native Action state. Own current Actions show the selected observer-known target and exact remaining time and scheduled boundary. Other Being activity remains limited to observer-supported information and estimates.

## Follow and Delay boundaries

Generic Follow uses the followed Being's ordinary unarmed Touch reach and the same native spatial/path evaluator used by Touch. It stops within reach, resumes if the observed target leaves that reach, and uses only current observer evidence; tracking loss retains last-known location without omniscient updates.

R69 says a defense level is chosen for Delay and R61 says each Action receives strategy points from its action-relevant skill and ability contributions. Neither rule identifies Delay's relevant skills or a finite Delay-specific strategy pool. Until that missing rule is adopted, the Arena accepts only allocation 0; no positive allocation range or pool is inferred. The exact owner decision is: **which skill and ability contributions constitute the finite Combat Strategy pool for target-free Delay?**

## Bounded obstruction handling

A ground Dagger with no represented geometry does not block walking solely because its reference point shares a crossed hex. A geometryless Object of any other type still has unknown clearance and remains fail-closed; explicit geometry continues to block actual segment intersections. The model does not currently provide general Object footprints or Being jumping/clearance capabilities. No area threshold, jump height, locomotion cost, or generalized collision rule is adopted here.
