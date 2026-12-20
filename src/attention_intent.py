"""Narrow Agent attention-intent adapter for native discovery Actions.

The adapter accepts no target ID and returns no Action/target identity. Native
developer APIs remain omniscient; this is an owner-facing response boundary,
not a general Python security boundary.
"""
from dataclasses import dataclass

from transactional_progression import mode_of, planning_entry


@dataclass(frozen=True)
class AttentionIntentResult:
    accepted: bool
    status: str


def accept_spot_attention(encounter, actor_id, *, location_ledger=None):
    """Bind one unfamiliar participating Being to an ordinary six-second Spot.

    Zero or multiple candidates produce the same identity-free refusal and do
    not create an Action. A unique target is captured while holding the native
    scheduling lock and is never retargeted during the Spot interval.
    """
    return accept_discovery_attention(encounter, actor_id, 'spot',
                                      location_ledger=location_ledger)


def accept_discovery_attention(encounter, actor_id, sense, *, location_ledger=None,
                               preview=False):
    """Accept a target-free authored Search, Spot, or Listen declaration.

    Search candidates are resolved privately from authored premises. The
    caller supplies no hidden target identity; Search accepts the first
    reachable/examinable candidate in stable identity order.
    """
    from activities import SpotAction

    if sense not in ('search', 'spot', 'listen'):
        raise ValueError('unsupported discovery sense')

    if mode_of(encounter) != 'transactional':
        raise ValueError('attention intent requires a selected native transactional Encounter')
    planning_entry(encounter)
    lock = encounter.universe._schedule_lock
    with lock:
        encounter._assert_timeline()
        if mode_of(encounter) != 'transactional':
            raise ValueError('attention intent requires a selected native transactional Encounter')
        if encounter.get_being(actor_id) is None:
            return AttentionIntentResult(False, 'not_accepted')
        if location_ledger is not None:
            from location_observation import LocationEvidenceLedger
            if (type(location_ledger) is not LocationEvidenceLedger
                    or location_ledger.observer_id != actor_id):
                return AttentionIntentResult(False, 'not_accepted')

        candidates = eligible_discovery_targets(encounter, actor_id, sense)
        if sense == 'spot' and len(candidates) != 1:
            return AttentionIntentResult(False, 'not_accepted')

        # The declared Action is target-free. Bind an authored candidate
        # privately when one exists; with none, retain a genuinely null target
        # and resolve the six-second attempt as no_discoverable_entity.
        target_id = (None if not candidates else
            candidates[0] if sense != 'search' else sorted(candidates)[0])
        object_ledger = None
        target = None if target_id is None else encounter.get_entity(target_id)
        from object import ObjectInstance
        if sense == 'search' and type(target) is ObjectInstance:
            from object_observation import ObjectObservationLedger
            actor = encounter.get_being(actor_id)
            actor_data = object.__getattribute__(actor, '__dict__')
            ledger_present = '_arena_search_object_ledger' in actor_data
            object_ledger = actor_data.get('_arena_search_object_ledger')
            if object_ledger is None:
                book = encounter._choice_book
                if not preview and getattr(book, '_arena_boundary_journal', None) is not None:
                    book._lan_record('search-ledger',
                        (actor, ledger_present, object_ledger))
                object_ledger = ObjectObservationLedger(actor_id)
                if not preview:
                    actor._arena_search_object_ledger = object_ledger
        action = SpotAction(encounter.universe, actor_id, target_id,
                            encounter.time, location_ledger=location_ledger,
                            object_ledger=object_ledger, sense=sense)
        book = encounter._choice_book
        if preview:
            book.check_declaration((action,))
            return action
        prior_drafts = set(book._drafts)
        try:
            encounter.schedule_choice((action,))
        except Exception:
            # Native schedule publication is rollback-protected. Do not return
            # diagnostics or leave an open proposal that could disclose the
            # privately bound target through the Agent-facing adapter.
            for draft_id in set(book._drafts) - prior_drafts:
                book._drafts.pop(draft_id, None)
            return AttentionIntentResult(False, 'not_accepted')
        return AttentionIntentResult(True, 'accepted')


def eligible_discovery_targets(encounter, actor_id, sense):
    """Return native eligible candidates without publishing their identities."""
    if sense not in ('search', 'spot', 'listen'):
        raise ValueError('unsupported discovery sense')
    known = set(encounter.aware_beings(actor_id))
    candidates = []
    for being_id in encounter.being_list:
        target = encounter.get_being(being_id)
        if being_id == actor_id or being_id in known or target is None:
            continue
        if sense == 'search' and target.current.tags.get('arena_search_accessible') is not True:
            continue
        if sense == 'listen' and target.current.tags.get('arena_audible') is not True:
            continue
        candidates.append(being_id)
    if sense == 'search':
        from object import ObjectInstance
        actor = encounter.get_being(actor_id)
        ledger = actor.__dict__.get('_arena_search_object_ledger')
        known_objects = (set() if ledger is None else
            {row.object_id for row in ledger.observations})
        for identity, target in encounter.universe.object_registry.object_instances.items():
            if (type(target) is not ObjectInstance
                    or not (target.current.tags.get('arena_search_accessible') is True
                            or target.current.tags.get('arena_searchable_area') is True)):
                continue
            if identity in known_objects or target.get_position() is None:
                continue
            distance = encounter.distance_between_entities(actor_id, identity)
            if (type(distance) in (int, float) and distance <= 0.9144
                    or target.current.tags.get('arena_search_examinable') is True):
                candidates.append(identity)
    return tuple(sorted(dict.fromkeys(candidates)) if sense == 'search'
                 else dict.fromkeys(candidates))
