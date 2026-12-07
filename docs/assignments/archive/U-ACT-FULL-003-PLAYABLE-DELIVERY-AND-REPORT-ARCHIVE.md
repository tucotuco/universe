# U-ACT-FULL-003 — Deliver playable physical archery and archive accepted reports

**Repository:** `~/Projects/universe` only  
**Program:** U-ACT-FULL-003 remains the sole ACTIVE/PARTIAL program; **not a new ACTIVE task**  
**Predecessor report:** `docs/reports/archive/U-ACT-FULL-003-playable-archery-rules-report.md`  
**Operating instruction:** Complete the user-requested subsystem, not another partial geometry or documentation increment. Perform the accepted-report cleanup at the beginning, then continue through full runtime, Arena and Encounter-rule integration in the *same assignment*.  
**Git:** scoped, verified local commits permitted; no push, force-push, rebase, reset, destructive clean, or unrelated staging.

## Outcome and acceptance standard

**Deliver both outcomes before reporting:**

1. **Repository report hygiene.** All engineering reports in `docs/reports/` that are **documentably accepted** and no longer needed at the top level are moved to `docs/reports/archive/`, correctly indexed and linked. Historical conclusions and acceptance qualifiers are preserved. Active/unaccepted reports are not relabeled DONE or silently archived as accepted.
2. **Complete playable physical archery.** Deliver actual ordinary Shoot gameplay using the ten bow-family profiles and compatible missiles, the two distinct declared aiming modes (fixed 3-D region and observer-tracked specific Being/Object/feature), deterministic margin-based 3-D miss dispersion and continuing physical flight, objective earliest contact and consequences, crossbow/repeater/Ballista operating cycles, a **user-accessible** Arena equipment workflow, fresh-process persistence and rollback tests, and a coherent ready-for-adoption Encounter supplement plus revised Bows/Ammunition Tables. Demonstrate the entire subsystem rather than only profile-release smoke tests.

Prior assignments repeatedly returned PARTIAL without an external blocker. **Do not close this assignment because a useful subcomponent has been committed.** Manage internal work phases and focused green commits autonomously; make the final report only after the full acceptance exercise, or identify a genuinely unavoidable external blocker and document all independently completable work. Ordinary implementation complexity, estimated test cost, and absent coordinator micro-decisions are not sufficient reasons to stop with a tiny increment.

## A. Archive accepted engineering reports (first)

1. Read the current checkout's `TASKS.md`, `docs/reports/ACTIVE-PROGRESS.md`, `docs/reports/README.md` (if present), `docs/reports/archive/` conventions (if present), assignments/archive indexes, handoffs and accepted-milestone evidence. Inspect `git status --short`, tracked/untracked reports and existing staged operations. **Never infer current checkout contents or status from a dated handoff.**
2. Inventory **top-level engineering reports** and classify each as one of:
   - **ACCEPTED** — explicit coordinator/user acceptance of that report's bounded outcome, with an auditable acceptance reference. A parent program may remain open if the acceptance was *bounded*; preserve that qualifier.
   - **ACTIVE / UNACCEPTED** — current reports or reports whose assigned acceptance is not met, regardless of passing tests, archived assignment, or later superseding report.
   - **AMBIGUOUS** — acceptance cannot be established from repository evidence or explicit earlier decision; leave it in place and list it for later review, without blocking archiving of clearly accepted reports.
3. Check in particular previously accepted program/milestone IDs **U-OBS-001, U-ACT-FULL-001, U-ACT-FULL-002, U-PER-SCALE-001, U-SHIELD-001**, and earlier accepted **U-OPS-007, U-ARENA-001, U-REPO-001, U-REPO-003, U-REPO-004**. This is an **audit seed, not a blanket authorization to move every matching filename**: confirm the exact terminal report(s), prior explicit acceptance and whether already archived. Include any other clearly accepted reports discovered by the full inventory, not only this list. Distinguish prior unsuccessful report versions and accepted final reports where names overlap.
4. Move qualifying reports to `docs/reports/archive/` with `git mv` for tracked sources, retaining descriptive filenames; avoid collisions and double archives. A report's approval can be bounded; **archiving does not promote its parent program to DONE**. Leave `docs/reports/ACTIVE-PROGRESS.md`, `docs/reports/README.md`, current task evidence and any report for U-ACT-FULL-003 still lacking explicit completion acceptance in the active location. In particular, **do not call `U-ACT-FULL-003-playable-archery-rules-report.md` accepted or complete**; it explicitly states the complete-system gate was not met.
5. Maintain a concise `docs/reports/archive/README.md` or follow the repository's existing single archive index. For each moved report record original path, archived path, milestone, acceptance scope (including `DONE (bounded)` where applicable), dated acceptance reference if known, and any unresolved caveat. An archive index is *historical navigation*, not another tasks/status register; `TASKS.md` remains the sole current-state authority.
6. Repair relative links **both to and from** moved reports (including `../encounters` and design/document links): link-only edits are allowed, but never alter engineering findings or fabricate test outcomes. Where historical inbound links must remain stable, use a short pointer at the original path following repo convention; never keep two full copies of the report. Check Markdown paths locally and `git diff --check`; supply before/after path mapping and scoped checks in the engineering report. Preserve unrelated pre-existing staged U-CAP/THROW operations and untracked user documents. No sweeping `git add -A`.
7. Archive the **superseded assignment** `docs/assignments/U-ACT-FULL-003-PLAYABLE-ARCHERY-RULES.md` according to assignment conventions **as superseded/incomplete**, not accepted. Keep its latest report at the top level. This assignment is the sole active top-level assignment, alongside README.

**Do not spend the assignment merely rearranging files.** Commit the archive with a narrow safety audit, then proceed to the actual playable system without requesting an intermediate coordinator review.

## B. Finish ordinary native Shoot and physics

Treat user-approved **design directions** as authoritative: effective per-launcher transferred energy with actual native missile mass yields release speed; gravity and represented geometry control flight/reach; range increments control attack difficulty rather than an artificial ten-increment flight cap; original R61 combat skills, DCs where unchanged, action timing idiom, D/PT, defenses, armor, criticals, common-snapshot publication, observation privacy, deterministic RNG and Save/Load remain intact. No fixed universal 40/55 m/s speed. The consolidated **proposed** rules and tables at `docs/encounters/proposed-archery-revision-2026-11-20.md` are the baseline implementation proposal; they are **not yet adopted R61 authority**. Implement defensible scenario-independent candidate mechanics, refine numerical conventions if necessary, and report one clear adoption delta rather than soliciting serial micro-decisions. Do not silently promote proposed values into the effective rules index.

Complete **all ten** named launcher rows in their normal operational paths, rather than merely one ready-to-fire profile release:

- Ordinary bows and pellet bows: carried/held native launcher, appropriate real ammunition IDs, ready/nock and Shoot semantics, lawful intershot `T`, release identity, damage and protection.
- Hand/light/heavy crossbows: real spanning/loading readiness and action timing, legal release, post-shot reset, ready-state rejection and persistence. No ability to fire unspanned.
- Repeating crossbow: six individually identified bolts, magazine depletion, `T=2` shot interval, `30 s` cartridge reload and subsequent legal fire; Save/Load every state.
- Ballista: usable emplacement, crew/readiness operation, real bolt/dart Shoot/flight/contact. Keep crew/emplacement representation simple and consistent with native Beings/Objects, but it must be operable.

For each release, freeze the legal observer-owned aim solution, launcher energy, ammunition identity and momentum. Separate declared target/aim success from **actual collision**. Integrate the existing continuous box, sphere and oriented panel geometry into **one earliest-contact settlement**, with deterministic ties and representation/visibility safeguards. Include moving Beings/Objects where spatial state supports them, a modest anthropometric/posture-sensitive Being volume or explicitly represented physical geometry, ground/terminal surfaces where objectively present, and lawful stop/continue outcomes. Never invent a ground plane, invisible knowledge or a target-plane terminal. Misses must actually fly; do not leave `miss_unresolved` as a completed missile outcome. Apply existing tower interception and appropriate ordinary shield, armor, Object hardness/HP, critical and terminal custody rules without duplicating old code. Use proposed conventions only where adopted rules are genuinely silent, label them as such and record open adoption questions in one place.

### Two distinct aiming modes: implement the actual game design

1. **Fixed-location/region aim**: a typed world-space coordinate or bounded region, not a Being/Object identity. A shooter may aim through an empty doorway anticipating an Orc's arrival. Its precision difficulty and release solution are not recomputed according to the Orc's motion. The Orc's arrival or departure affects only whether its *real continuous geometry* intersects the physical missile trajectory. Incidental Orc hit is not converted into a deliberate Orc hit.
2. **Tracked target/feature aim**: a sufficiently perceived Object, Being, or specific perceivable feature/region, such as the right eye of an Orc, exposed dragon belly, or apple on a princess's head. Use shooter-owned observation of position, velocity and acceleration **when actually observed/derivable**, plus prediction uncertainty, to calculate an interception attempt; fix the release solution at release. Target identity/feature and motion affect difficulty. Never use unobserved future movement or permit homing.
3. **Accuracy versus impact**: skill + weapon/ammo + target precision/motion set the success/difficulty calculation. Degree of attack failure yields deterministic or seeded reproducible 3-D angular/spatial dispersion using the adopted Missing d8 directions and one defensible proposed magnitude function. The projectile's real path can hit cover, a bystander, the princess after missing the apple, or nothing. A high roll does not teleport through obstacles, and a physically deviating target may escape even if the attack roll was sufficiently accurate.

Write stable native aim/target receipts and Save/Load schema for both modes. Ensure observer-facing controls expose only perceptible targets and allowable fixed locations and do not leak unseen obstacles.

## C. Finish Arena usability, native persistence and rules-document integration

- Provide an **ordinary user-accessible** archery Arena setup/loadout (using supported NPC generator integration where available) that allows a person, without test-only injection, to equip/ready or operate at least a bow, a crossbow and the repeating crossbow, aim in both modes, fire, advance, see perceived projectiles/outcomes, Save and Load. Supply exact launch command and real UI steps. If the assistant cannot directly click Chrome, independently test the served page and actual shipped JS; mark **manual clicks VERIFY only**, not the entire workflow implemented.
- Test **fresh-process** native and Arena Save/Load with pending Shoot, flight in progress, post-impact, and crossbow/repeater readiness. Check same ammunition IDs, observer privacy, RNG/receipts and deterministic replay. Inject publication/impact faults, verify atomic rollback and exact retry. Preserve previously accepted persistence contracts and old saved Object masses.
- Reconcile **a single complete proposed operative Encounter supplement with revised ten-row Bows Table and typed Ammunition Table** against source, configuration and runtime behavior. Existing `docs/encounters/proposed-archery-revision-2026-11-20.md` is already present; **improve it, do not create another duplicate**. Include both aiming modes, ranged physical trajectory and contact, accuracy/DC/margin-to-dispersion, preparation and interval/reload/spanning, Strength/draw restrictions, all missiles, Object and Being geometry, durability, terminal custody, units, estimates/evidence, clear explicit R61 changes and one-step promotion instructions. Preserve the controlling R61 README list until the user approves promotion; keep the proposal prominently linked as pending and do not claim numeric conventions are adopted. Extend consistency tests beyond static tables to the full operational behavior for all ten types.

## D. Required integration demonstrations and acceptance gates

Complete and run, with actual outputs and named test commands:

1. **Doorway vs. Orc paired scenario:** Same apparent aim coordinates, but fixed-location accuracy/release remain identical while Orc arrival time changes incidental physical contact; tracked-Orc difficulty/lead changes with legitimate observation and acceleration. No post-release homing or future knowledge; deterministic output.
2. **Precise targets:** right eye, exposed belly patch, and apple on princess's head; both a successful intended hit and a graded miss with possible real bystander/object contact. Compare two different failure margins and resulting impact deviations.
3. **Shared collision:** nearer hidden Object/tower/ordinary shield versus target; incidental spherical and box contacts, damage/custody and represented terminal; movement through flight and exact earliest impact.
4. **Ten-row operations:** all supported paired missiles; spanning/refusal/reload, six-bolt magazine depletion and refill, actual crew-operated Ballista and continued fire. Report any honestly unverified variant as incomplete.
5. **Real Arena user route:** from Generate/Load through equipped scenario, choose fixed and tracked aim, Shoot, Advance, observe, Save and fresh-process Load; both served HTTP/JS tests and precise human manual VERIFY steps.
6. **Persistence/transactions:** fresh-process at pending release, mid-flight, terminal; across crossbow/spanning/magazine; fault-injected rollback and identical retry, complete observer privacy.
7. **Rules/runtime agreement:** all ten rows and ammunition masses/energy/velocity formulas; updated text is navigable from `docs/encounters/README.md` as a pending proposal with one explicit adoption action. Run focused validations on small commits, a broader integrated gate at final completion, `git diff --check` and the standard publication-safety check.

Provide **one command for a truly complete native demonstration** and a separate Arena launch path. A screenshot is not necessary for native proof, but a formula example, table-only test, sphere-query test, or existing `physical_archery_end_to_end.py` with unresolved misses is **not** a complete-system demonstration.

## E. Closeout and reporting

Create `docs/reports/archive/U-ACT-FULL-003-playable-delivery-report.md` with:

- **Problems first**, distinguishing actual defects, unverified gates and optional future refinements; no inflated DONE claims.
- **Accepted-report archive inventory**: original → archived report path, evidence for acceptance/scope, preserved links, ambiguous/unaccepted exclusions and audit verification.
- End-to-end ten-row operation matrix; two-mode target tests; physical contact/miss matrix; real Arena usability and persistence/rollback evidence; rules+table reconciliation and adoption status; tested commands/counts/durations, latest `TASKS.md`, branch/HEAD/remote status and remaining blockers.
- Concise **Where we stand** and exact runnable native and served Arena commands.

Maintain root `TASKS.md` as the **sole** current state/tasks/ideas register; `docs/reports/ACTIVE-PROGRESS.md` is a compact derived summary. Accepted-report archives must not create a second current-state register. Keep current `U-ACT-FULL-003` ACTIVE/PARTIAL until full evidence and coordinator acceptance. No GitHub push without explicit user authorization.

**Codex chat reply: at most four short lines** (status, verified remaining blockers, report path, demo command). All explanations/evidence belong in repository artifacts.
