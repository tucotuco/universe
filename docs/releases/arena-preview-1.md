# Universe — Arena Playable Preview 1

**Status:** proposed local preview checkpoint; not yet published. Tag: `arena-preview-1`. Implementation commit: `2fd5f5c5e5288d56d7d2f375fc00e2593c99f8dd` (the annotated tag will pin the final candidate tree). This preview preserves the owner-selected closest-to-playable Arena checkpoint; it is not a completed Universe release and does not accept U-ACT-FULL-003 Phase 3.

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

## GitHub publication plan (owner approval required)

The prepared remote is `origin` (`https://github.com/tucotuco/universe.git`); authentication, repository visibility and remote tip have not been checked. At execution start, local `main` was 402 commits ahead of `origin/main`. The candidate tag descends from that local history. Publishing it may make those ancestor commits reachable on GitHub even if `main` is not advanced. Review the exact commit, tag, remote and history exposure before approving publication.

After that approval, verify the candidate and publish the tag without force:

```sh
git show --no-patch --format='%H %s' arena-preview-1
git rev-parse arena-preview-1^{tree}
git status --short
git push --dry-run origin refs/tags/arena-preview-1
git push origin refs/tags/arena-preview-1
```

Then create a GitHub **pre-release** (not a completed Universe release) for tag `arena-preview-1`, titled `Universe — Arena Playable Preview 1`, using this file as the release description. In the GitHub Releases UI, choose **Draft a new release**, select the existing tag, paste these notes, check **Set as a pre-release**, and publish only after owner approval. The repository itself contains the scenario and credited WAV assets; no extra binary attachment is required. Do not publish the prepared branch unless the owner separately approves its exact ref and history scope.
