# Universe — Arena Playable Preview 1

**Status:** Arena Playable Preview 1 GitHub pre-release. Annotated tag: `arena-preview-1`, targeting verified release commit `aa7804ae47bc700d218a98b08f72e671614b2214`. The underlying implementation checkpoint begins at `2fd5f5c5e5288d56d7d2f375fc00e2593c99f8dd`. This preview preserves the owner-selected closest-to-playable Arena checkpoint; it is not a completed Universe release and does not accept U-ACT-FULL-003 Phase 3.

## Scope

This repository checkpoint contains scenario 00 only: `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena` (489,364 bytes; SHA-256 `75b13c52f3fd99f0957663cc4b2d5e9630e2355922f4e6f8a0a0c0055ab9bbc7`). It includes the current Arena source, focused scenario-00 regressions, current-format audio configuration, and four recorded local WAV cues. The scenario is playable from its initial state with the normal autonomous opponent. The owner-accepted R84 penetration selection and R85 runtime Attack DC/audio behavior are included. All 65 canonical Action scopes remain DONE (bounded); overall Phase 3 remains NOT YET ACCEPTED.

Scenarios 01–16 were not opened, loaded, changed, or tested. Their current-format fingerprints may need later reconciliation before use. The repository archive and assets are the portable release contents; no generated ZIP or local Save is needed.

## Recorded audio

The four distinct role/crossing cues are embedded in the scenario and bundled under `examples/arena_assets/audio/`. The default mappings are Player hit → `player-hit.wav`, Arena Being hit → `arena-hit.wav`, Player below-zero crossing → `player-below-zero.wav`, Arena Being below-zero crossing → `arena-below-zero.wav`. The WAVs are mono signed 16-bit PCM at 44.1 kHz. The asset credit file records source, CC0 1.0 license, processing and SHA-256 for each file. Audio is stored in presentation configuration, not Reality or Encounter history. Preview is explicit; ordinary Load and rerender are silent.

## Launch locally

Use Python 3 with the independently maintained `npcgen` package installed. The compatible public API is `npcgen.api.generate` with canonical `npcgen-npc` schema v6 and the public record export/load APIs. This checkpoint was verified with `npcgen` 2.2.0, source commit `6e852f97d2756c24df7a999ff6fc58663c22c2b7`; Universe does not vendor or modify that project. Install the compatible Generator checkout separately (for example, `python3 -m pip install -e ../npc-generator` after placing that checkout beside this repository), then from the Universe repository root run:

```sh
PYTHONPATH=src:examples python3 -c 'from arena_browser_session import GeneratedArenaSession; from arena_web import serve_local; serve_local(port=8000, session=GeneratedArenaSession())'
```

Open `http://127.0.0.1:8000/`, choose **Load**, and select `workspace/encounter-playtest/scenarios/00-free-play-baseline.uarena`. The server binds only to IPv4 loopback. Stop it with Ctrl-C. If port 8000 is occupied, change `port=8000` to another local port.

## Verification and limitations

The permanent six-test scenario-00 regression set and 10 targeted scenario-00/UI/native persistence, DC, audio and R84 checks passed in the candidate tree. Production HTTP scenario load and shipped JavaScript were exercised. A separate fresh-process current-format Save/Load continuation matched one-second state and RNG; the archive loaded at t=0 with Attack DC 15 and all four expected audio hashes. Both generated inline scripts passed `node --check`; 21 changed Python modules compiled. Earlier real-browser evidence for Preview and combat playback reached a non-silent Web Audio signal; this is not a claim of human hearing or subjective sound quality.

Known boundaries remain: exact Objective Calculation Ledger formatting and cross-Action Strategy validity; full owner walkthrough of the eligible-target Coup workflow; owner review of observed state on unconsciousness; human visual and audible quality review, including crossing cues; a scheduler audit-metadata difference after independent Save/Load continuation; deferred integer-centimetre/centisecond and compact-identifier representation; deferred append-only/incremental history architecture. These do not change the limited scenario-00 scope. See the current engineering report for exact evidence, test commands, and remaining owner verification.

## NPC Generator dependency availability

The compatible source checked for this preview is `npcgen` commit `6e852f97d2756c24df7a999ff6fc58663c22c2b7` (source version 2.2.0). The exact commit's independent consumer availability has not been established: the local sibling checkout has no configured remote, and no canonical public fetch URL for this commit is available in these release materials. The example `pip install -e ../npc-generator` assumes consumers have already obtained that checkout. Universe does not vendor or modify the NPC Generator. Consumers should treat the Arena preview as requiring a separately obtained compatible dependency; this repository alone does not provide that dependency or establish where to fetch the pinned commit.

## Publication scope

This is a GitHub pre-release for tag `arena-preview-1`, not a completed Universe release. The owner authorized publishing this exact tag to the public `origin` remote and accepted its audited outgoing history. Only the tag ref is published; `main` and the preparation branch are not part of the publication. The tag preserves scenario 00 only and does not accept overall U-ACT-FULL-003 Phase 3.
