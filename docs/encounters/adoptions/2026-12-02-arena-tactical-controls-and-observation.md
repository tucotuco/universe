# Arena tactical controls and observation — owner-adopted requirements

**Adopted:** 2026-12-02 by the owner. This note adds bounded Arena control and presentation requirements after Revision 80. It does not alter underlying Encounter resolution rules or add hidden-information permissions.

- An attack-only autonomous Being may use a lawful native in-place Change Facing Action when facing prevents an otherwise eligible observed melee opportunity. Facing changes follow ordinary scheduling and native Action timing.
- Arena controls expose ordinary melee Combat Strategy allocations for the selected weapon and target. Native Action validation remains authoritative for the adopted allocation pool and applicable limits.
- Remove the separate Visible entities section. Hovering a map hex lists every currently perceived Being and Object at that hex, including an Object whose owner/custody association places it there. The listing may use only that observer's current evidence; it must not reveal hidden identities, stale current state, or unobserved properties. Refresh the listing when the pointer moves or the observed map state changes.
- Observation History presents observer-evidence changes instead of repeating complete state snapshots at every boundary. Native evidence, committed outcomes, attribution limits, privacy, current-format Save/Load, and deterministic continuation remain controlling.
- Action labels use consistent capitalization, movement destination selectors include only valid cells from the represented map footprint, and Action availability counts match the canonical catalog's current actionable entries.
- The independently maintained NPC Generator's adopted precision and birth-time requirements remain subject to its repository's actual write authorization and its adopted public data contract. Universe must not modify that sibling repository without authorization or invent missing precision/time values.

These requirements preserve the R61 and R74 Combat Strategy and Change Facing rules, Revision 63 authoritative spatial precision, Revision 80 observer-owned evidence, and all accepted bounded Action scopes. They govern Arena exposure and use of existing native capabilities, not new combat bonuses, perception rolls, or simulation-time changes.
