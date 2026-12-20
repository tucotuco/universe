# Arena Playable Preview 2 — testing/checkpoint prerelease

This release preserves the completed Universe Arena implementation checkpoint for testing. It is not a stable release or a self-contained consumer distribution. The audited source snapshot is a release-only child of the protected Arena Playable Preview 1 commit; the implementation source identity is `d8e4e72d36f6d785cc50a3341fdd34a7af0aa9ae`. It preserves the code checkpoint and selected test/configuration source without publishing development `main` or its private history.

## What is included

The updated checkpoint carries Move replacement, rate and path handling; map controls and inspection; ongoing versus committed Action display; stable labels, tooltips and configuration; Repeat and Multiple Actions; role-private LAN choices, Ready and retry; and explicit on-demand native persistence. Only Scenario 00 is included as a playable start file. Scenario 01–16 assets and unrelated workbench/private material are omitted.

The package requires the independently maintained NPC Generator at source commit `6e852f97d2756c24df7a999ff6fc58663c22c2b7` (reported version 2.2.0). It is required by the Arena code and is intentionally not included or distributed. The verified environment was Python 3.14.3 on macOS; no cross-platform claim is made. Universe source is under the included Apache License 2.0. The four recorded WAV cues and their CC0 1.0 credits are included.

## Automated evidence and limits

UNI-036-R1/R2 produced terminal PASS for all 2,633 supported IDs across segmented runs at the same implementation checkpoint. This was not one uninterrupted full-suite run. 193 excluded IDs remain NOT RUN (129 deferred and 64 environment/restricted-scenario exclusions). The included test source and selection tooling are retained for checkpoint provenance; not every test fixture is part of this release snapshot, and this prerelease does not claim a runnable full test bundle. No comprehensive all-Universe suite, systematic manual scenario test, human visual/audio assessment, eligible-target review, or real transport/two-device acceptance is claimed. Phase 3 remains NOT YET ACCEPTED.

Human visual/audio review, eligible-target interaction, real transport/two-device review, and systematic Scenario 00 walkthrough remain OWNER VERIFY. Experimental capabilities and LAN Save/Load/restart recovery remain outside the accepted preview scope.

For reproducible issues, use the Universe issue tracker and omit credentials or private session data: https://github.com/tucotuco/universe/issues
