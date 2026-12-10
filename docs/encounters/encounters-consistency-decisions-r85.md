# Revision 85 — runtime Arena Attack DC and scenario sound configuration

**Status:** Owner-adopted PT-103–PT-106 direction, 2026-12-09.

## Runtime Attack DC

During an active Arena Encounter, the configured base Attack DC remains editable at any time. The default is 15 and the explicit value 0 is valid. A successful change applies to every applicable attack Action at its subsequent native resolution, including an Action already executing when the value changes. The resolution boundary reads the then-current authoritative Attack DC so that a simultaneous boundary uses one common value. Other checks retain their own adopted DC rules.

An edit is serialized against advancement and recorded as an ordered configuration event with its effective Encounter time. It does not advance time, consume RNG, replace/cancel pending Actions, or revise prior receipts. Current-format Save/Load preserves the current value and ordered events.

## Encounter sound settings

Each new Arena Encounter starts with the four recorded local WAV defaults. Its four sound categories are Player Being hit, Arena Being hit, Player Being crossing below zero HP, and Arena Being crossing below zero HP. Choosing or resetting a sound updates only the Encounter's presentation configuration. Current-format Save embeds configured WAV bytes and display filenames; Load restores them. Configuration and playback do not change Reality, evidence, Action history, Encounter time, or RNG. Ordinary Load and rerender remain silent. Preview is an explicit user action. Audio playback failure is visibly diagnosed and does not interrupt simulation.

The Arena limits each WAV to 5 MiB, validates supported mono 16-bit PCM WAV content, uses allowlisted local routes, treats filenames as display metadata only, and stores deduplicated content outside native Encounter state. The audio settings use responsive, keyboard-accessible controls with a visible active filename and default/custom status.

## Scope

This revision records the Arena owner directions and bounded runtime behavior. It does not establish a new universal resolution DC for non-Arena Encounters, persist mute preference, claim subjective sound quality, or alter simulation rules beyond applying the explicitly configured Arena Attack DC at settlement.
