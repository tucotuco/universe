# Revision 79 — simplified Delay

**Adopted:** 2 December 2026, by explicit owner decision. **Applies to:** Revision 69 Delay as previously supplemented through Revision 78.

## Delay

Delay defers completion of the current Action or initiation of a new Action by one ordinary second. It creates no defensive allocation, defense bonus, strategy pool, or alternate Delay mode. A Being seeking defense uses an applicable defensive Action. A prior allocation on a deferred Action remains unchanged.

When a started Action is deferred, the native scheduler preserves its identity, remaining active duration, resources, and fixed allocations; the one-second deferral uses the existing pause receipt and resumes the same Action after the Delay boundary. When an accepted Action has not started, its native start fence and completion boundary move together by one second while preserving identity, duration, order, and reservations. With no current Action, Delay is an ordinary one-second wait before another Action may be initiated. Repeated Delay remains available at subsequent lawful boundaries. Delay does not cancel or replace a current Action merely because ordinary replacement is available.

The existing restrictions on pausing momentum-dependent Actions and spellcasting continue to apply. No new pause behavior is authorized for a released projectile or momentum-dependent activity. Delay otherwise follows ordinary one-second chronology; it grants no additional Action and has no retroactive effects.

The native Delay Action takes no target, mode, or allocation parameters. Stale requests carrying an allocation are refused atomically. Delay resolution does not write the Being's strategy state.
