# U-ACT-FULL-003 coordinator review observations

**Status: NON-AUTHORITATIVE REVIEW AID — NOT ADOPTED RULES.**
Prepared 2026-11-19 from the current source checkout. Current adopted Encounter rules and any explicit user adoption remain authoritative. This file records verification issues and points to proposals; it does not itself adopt mechanics.

## Verified code-review issues

1. `src/spatial/ballistic_contacts.py` originally formed box face roots in elapsed seconds from release, then clipped them against absolute Encounter times. A release at zero concealed the mismatch. This checkout now tests and corrects a flight released at `t=14`.
2. The first contact record named `source_action_id` as `projectile_id`. These are distinct stable identities. The contact record now carries both, with `projectile_id` supplied from the native projectile Object.
3. A manually assembled placement record was accepted without native interval evidence. The native path now builds query placements only after checking committed Object positions on every whole-second boundary from floor(release) through ceil(impact); moving, missing and unrepresented intervals refuse. Geometry replacement is not independently persisted in native movement history, so callers must not mutate `Object.geometry` outside committed Encounter work; generic shape-history guarantees remain incomplete.
4. Existing tower interception is a distinct operative combat consequence. The query provides geometric evidence only and is compared against that native panel path in regression coverage; it does not change the tower resolution.

The previously supplied [geometry-and-contracts report](../reports/archive/U-ACT-FULL-003-geometry-and-contracts-report.md) remains accurate as its own recorded run. Its 37-test group predates these targeted nonzero-time and fresh-process checks and did not test them. The group result was not invalidated for the routes it actually covered; the time-zero fixture simply did not expose issue 1.

## Minimal adoption review

See the decision table at the top of [`U-ACT-FULL-003-mechanics-adoption-proposal.md`](U-ACT-FULL-003-mechanics-adoption-proposal.md). It recommends one configured Longbow/Arrow profile with an explicitly estimated (not calibrated) 40 m/s profile, careful distinction of `T=6 s` between releases from new preparation/loading times, same-Object custody, continuous Deflect evidence and a trajectory that continues to ground, and conservative first-contact behavior with same-Object terminal placement. All are still proposals requiring adoption. The current discrete observer ledger cannot prove awareness at every continuous point, and the current native model does not persist geometry-change history; these are implementation limits, not permission to infer certainty.
