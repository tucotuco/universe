"""Explicit native Encounter mode/dispatch gate (5C3A).

This module owns no simulation timeline or result reducer. Each routed second
uses the existing committed cursor, 5C1 staging and 5C2 publication unchanged.
Control bindings are process-local and never an authoritative save format.
"""
from dataclasses import dataclass
import math
import threading
import uuid
import weakref
from contextlib import contextmanager


_ARENA_FIRST_CHOICE_AUTHORITY = object()
_ARENA_FIRST_CHOICE_SCOPE = threading.local()


class TransactionalProgressionError(ValueError):
    pass


def assert_not_quarantined(encounter, operation='gameplay operation'):
    data = object.__getattribute__(encounter, '__dict__')
    world = data.get('universe')
    active = _ACTIVE_RESTORED_EXECUTION
    if (active is not None and active[0]() is encounter
            and active[1] == threading.get_ident()):
        return
    if is_quarantined(encounter) or (world is not None and is_quarantined(world)):
        raise TransactionalProgressionError(operation + ' is forbidden on a quarantined checkpoint reconstruction')


@dataclass(frozen=True)
class ProgressionMode:
    name: str
    encounter_identity: int
    rng_role: str
    rng_owner_identity: int
    authority_contract: str = 'quiescent_or_coordinated_native_access'


@dataclass(frozen=True)
class _Binding:
    encounter: object  # weakref
    mode: ProgressionMode
    rng_owner: object
    running: object  # nonblocking control lock, outside the checkpoint graph
    restore_context: object = None


_BINDINGS = {}
_FACADES = {}
_LEGACY_USED = {}
_ROUTED_OWNERSHIP = {}
_QUARANTINED = weakref.WeakSet()
_ACTIVE_RESTORED_EXECUTION = None
_AUTOMATIC_HOLD_SCHEDULES = set()


def is_automatic_hold_schedule(encounter, action):
    """Whether this native Hold is the no-cost system maintenance event."""
    return (id(encounter), id(action)) in _AUTOMATIC_HOLD_SCHEDULES


def _is_automatic_hold_schedule(encounter, action):
    return (id(encounter), id(action)) in _AUTOMATIC_HOLD_SCHEDULES


def _schedule_automatic_hold_check(encounter, boundary):
    """Stage the due physical Hold check as a system Action, not an actor choice."""
    from action import Action
    from physical_contact import active_contact_state
    # ChoiceBook and the world scheduler share this reentrant lock. Serialize
    # the check-and-schedule pair so concurrent step callers cannot create two
    # system Actions for the same Grip/boundary.
    with encounter._choice_book.lock:
        due_grips, _controls = active_contact_state(encounter)
        due_grips = tuple(row for row in due_grips if row[5] == boundary)
        if not due_grips:
            return
        accepted = []
        for record in encounter._choice_book._choices.values():
            if record.view.state not in ('accepted', 'executing'):
                continue
            accepted.extend(member.action for member in record.members
                            if type(member.action) is Action)
        accepted.extend(encounter.universe.get_event_by_id(action_id)
                        for action_id in encounter.pending_action_list)
        for grip in due_grips:
            grip_id, actor_id, target_id, _hand, _started, _next = grip
            same_check = [action for action in accepted if type(action) is Action
                          and action.actor_id == actor_id and action.target_id == target_id
                          and action.end_time == boundary]
            # Initial Grapple explicitly replaces maintenance for this one Grip.
            if any(action.event_type == 'grapple'
                   and getattr(action, 'grip_id', None) == grip_id for action in same_check):
                continue
            if any(action.event_type == 'hold'
                   and getattr(action, 'grip_id', None) == grip_id for action in same_check):
                continue
            # System maintenance is a logical Action identified by its owner,
            # Grip and due boundary. A random constructor UUID changes on a
            # fresh-process continuation and corrupts the native history even
            # when the same check and result are reproduced.
            action_id = str(uuid.uuid5(uuid.NAMESPACE_URL,
                f"universe:automatic-hold:{encounter.id}:{grip_id}:{boundary}"))
            action = Action(encounter.universe, encounter.time, boundary, 'hold',
                            actor_id, target_id, None, id=action_id)
            action.grip_id = grip_id
            key = (id(encounter), id(action))
            _AUTOMATIC_HOLD_SCHEDULES.add(key)
            try:
                encounter.schedule_action(action)
            finally:
                _AUTOMATIC_HOLD_SCHEDULES.discard(key)


@contextmanager
def _trusted_local_execution_scope(encounter, context):
    """Private one-call scope; quarantine markers stay intact outside/inside it."""
    global _ACTIVE_RESTORED_EXECUTION
    from checkpoint_restore_dependencies import _PreparedContinuationContext
    if (type(context) is not _PreparedContinuationContext
            or mode_of(encounter) != 'legacy' or not is_quarantined(encounter)):
        raise TransactionalProgressionError('exact quarantined prepared continuation is required')
    if _ACTIVE_RESTORED_EXECUTION is not None:
        raise TransactionalProgressionError('nested trusted-local continuation is forbidden')
    _ACTIVE_RESTORED_EXECUTION = (weakref.ref(encounter), threading.get_ident(), context)
    try:
        yield
    finally:
        _ACTIVE_RESTORED_EXECUTION = None


def _enable_prepared_transactional_progression(encounter, rng_owner, restore_context):
    """Bind only the reviewed, quarantined time-1 Run continuation context."""
    from encounter import Encounter
    from interval_staging import _rng_input
    active = _ACTIVE_RESTORED_EXECUTION
    if (type(encounter) is not Encounter or active is None
            or active[0]() is not encounter or active[1] != threading.get_ident()
            or active[2] is not restore_context):
        raise TransactionalProgressionError('trusted-local activation scope is not current')
    if mode_of(encounter) != 'legacy':
        raise TransactionalProgressionError('restored native progression is already configured')
    ed = object.__getattribute__(encounter, '__dict__')
    facade = _FACADES.get(id(encounter)); used = _LEGACY_USED.get(id(encounter))
    if (encounter.start_time != 0 or encounter.time != 1
            or encounter.last_processed_boundary != 1
            or encounter._coordinator_time != 1 or encounter._interval_start != 1
            or encounter.finished_action_list or encounter.cancelled_action_list
            or encounter.fatigue_frame_history or ed.get('_atomic_interval_history')
            or ed.get('pending_action_list') or (used is not None and used() is encounter)
            or (facade is not None and facade[0]() is encounter and facade[1]() is not None)):
        raise TransactionalProgressionError('prepared checkpoint is outside the exact fresh boundary-1 continuation state')
    role, identity, _ = _rng_input(encounter, None, rng_owner)
    if role != 'caller_cursor':
        raise TransactionalProgressionError('trusted-local continuation requires its exclusive private RNG cursor')
    if encounter._choice_book._counter != restore_context.choice_counter_floor:
        raise TransactionalProgressionError('ChoiceBook counter differs from imported identity floor')
    _all_declarations(encounter, 2, rng_owner)
    descriptor = ProgressionMode('transactional', id(encounter), role, identity)
    key = id(encounter)
    binding = _Binding(weakref.ref(encounter,
        lambda ref: _BINDINGS.pop(key, None)), descriptor, rng_owner,
        threading.Lock(), restore_context)
    _BINDINGS[key] = binding
    try:
        ed['_transactional_mode'] = descriptor
    except BaseException:
        _BINDINGS.pop(key, None)
        raise
    return descriptor


def _validate_restored_candidate_context(encounter, candidate):
    """Bind an issued interval to the exact private imported-prefix context."""
    binding = _BINDINGS.get(id(encounter))
    if binding is None or binding.encounter() is not encounter:
        if candidate.pre_action_snapshot.imported_practice_dependency is None:
            return True
        raise TransactionalProgressionError('candidate imported practice lacks a current native mode binding')
    context = binding.restore_context
    snapshot = candidate.pre_action_snapshot
    if context is None:
        if snapshot.imported_practice_dependency is not None:
            raise TransactionalProgressionError('unbound imported-practice dependency in interval')
        return True
    from checkpoint_restore_dependencies import _PreparedContinuationContext
    from frozen_practice import BatchSkillUse, _validate_imported_prefix
    if type(context) is not _PreparedContinuationContext:
        raise TransactionalProgressionError('unsupported private restored continuation binding')
    _validate_imported_prefix(context.imported_prefix)
    if (snapshot.imported_practice_dependency != context.evaluation_binding()
            or snapshot.boundary != 2 or candidate.boundary != 2
            or snapshot.encounter_id != encounter.id):
        raise TransactionalProgressionError('candidate differs from its trusted-local boundary-2 dependency')
    if (set(candidate.supported_candidate.boundary.actions) != set(context.future_action_ids)
            or any(snapshot.actions[aid].family != 'run' for aid in context.future_action_ids)):
        raise TransactionalProgressionError('candidate does not cover the admitted Run Action set')
    choices = encounter._choice_book._choices
    record = choices.get(context.future_choice_id)
    if (record is None or tuple(record.view.action_ids) != context.future_action_ids
            or record.view.state not in ('accepted', 'executing')):
        raise TransactionalProgressionError('admitted native Choice changed before candidate validation')
    prior = snapshot.practice_inputs.beings[context.imported_prefix.target_id].prior_uses
    imported = tuple(use for use in prior if type(use) is BatchSkillUse
        and use.being_id == context.imported_prefix.target_id
        and tuple(row.action_id for row in use.exercises) == context.imported_prefix.action_ids)
    if imported != context.imported_prefix.uses or len(imported) != 1:
        raise TransactionalProgressionError('imported Target practice is missing or duplicated')
    return True


def quarantine_reconstruction(encounter):
    """Register an inactive reconstruction in process-local entry-point guards."""
    world = object.__getattribute__(encounter, '__dict__').get('universe')
    _QUARANTINED.add(encounter)
    if world is not None:
        _QUARANTINED.add(world)
    object.__getattribute__(encounter, '__dict__')['_checkpoint_quarantined'] = True
    if world is not None:
        object.__getattribute__(world, '__dict__')['_checkpoint_quarantined'] = True


def quarantine_reconstructed_graph(universe, objects):
    """Mark private identity-only native objects as quarantined roots.

    This records process-local quarantine state; it does not make native Python
    objects immutable. Safety for this adapter comes from retaining these
    references privately and exposing only detached value views.
    """
    roots = (universe,) + tuple(objects)
    for value in roots:
        data = object.__getattribute__(value, '__dict__')
        _QUARANTINED.add(value)
        data['_checkpoint_quarantined'] = True


def is_quarantined(value):
    return value in _QUARANTINED or object.__getattribute__(value, '__dict__').get('_checkpoint_quarantined') is True


def mode_of(encounter):
    data=object.__getattribute__(encounter,'__dict__')
    binding=_BINDINGS.get(id(encounter));declared=data.get('_transactional_mode')
    # A dead weak binding can outlive its Encounter until cyclic GC runs. If
    # CPython later reuses that object ID for a fresh legacy Encounter, retire
    # only the dead map entry; live or explicitly marked bindings still fail
    # closed below.
    if binding is not None and binding.encounter() is None and declared is None:
        if _BINDINGS.get(id(encounter)) is binding:
            _BINDINGS.pop(id(encounter),None)
        binding=None
    if binding is None and declared is None:return 'legacy'
    if (binding is None or binding.encounter() is not encounter or declared is not binding.mode
            or type(declared) is not ProgressionMode or declared.encounter_identity!=id(encounter)):
        raise TransactionalProgressionError('missing/changed native transactional mode binding; no legacy fallback')
    return binding.mode.name


def _bind_quarantined_movement_inspection(encounter, rng_owner, receipt, *, authority):
    """Bind a read-only inspection mode after the restoration owner imports a receipt."""
    from checkpoint_restore_preparation import _MOVEMENT_IMPORT_AUTHORITY
    from atomic_publication import RNGCursor, _COMMITTED_RECEIPTS
    from encounter import Encounter
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise TransactionalProgressionError(
            'quarantined movement inspection binding is restoration-owner controlled')
    if (type(encounter) is not Encounter or not is_quarantined(encounter)
            or type(rng_owner) is not RNGCursor or receipt is None):
        raise TransactionalProgressionError(
            'quarantined native movement graph and exclusive RNG cursor are required')
    receipts = receipt if type(receipt) is tuple else (receipt,)
    history = encounter.__dict__.get('_atomic_interval_history')
    latest = receipts[-1] if receipts else None
    from native_live_history import AppendOnlyHistory
    if (type(history) not in (list, AppendOnlyHistory) or tuple(history) != receipts or not receipts
            or any((lambda issued, row: issued is None or issued[0]() is not row
                    or issued[1]() is not encounter)(_COMMITTED_RECEIPTS.get(id(row)), row)
                   for row in receipts)
            or not 1 <= latest.boundary <= 4096
            or tuple(latest.rng_state) != tuple(rng_owner.state)
            or encounter.time != latest.boundary
            or encounter.last_processed_boundary != latest.boundary):
        raise TransactionalProgressionError(
            'native imported receipt, RNG or boundary is not consistently registered')
    key = id(encounter)
    if key in _BINDINGS or '_transactional_mode' in encounter.__dict__:
        raise TransactionalProgressionError('Encounter already has a progression binding')
    mode = ProgressionMode('quarantined_inspection', id(encounter),
        'caller_cursor', id(rng_owner), 'imported_movement_inspection_only')
    binding = _Binding(weakref.ref(encounter,
        lambda ref: _BINDINGS.pop(key, None)), mode, rng_owner, threading.Lock())
    _BINDINGS[key] = binding
    try:
        encounter.__dict__['_transactional_mode'] = mode
    except BaseException:
        _BINDINGS.pop(key, None)
        raise
    return mode


def _unbind_quarantined_movement_inspection(encounter, *, authority):
    """Remove only the inspection-only binding while rolling back an unexposed import."""
    from checkpoint_restore_preparation import _MOVEMENT_IMPORT_AUTHORITY
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise TransactionalProgressionError('movement inspection rollback is restoration-owner controlled')
    key = id(encounter)
    binding = _BINDINGS.get(key)
    if binding is None or binding.encounter() is not encounter:
        return
    if binding.mode.name != 'quarantined_inspection':
        raise TransactionalProgressionError('refusing to remove a non-imported progression binding')
    _BINDINGS.pop(key, None)
    encounter.__dict__.pop('_transactional_mode', None)


@contextmanager
def _trusted_imported_movement_scope(encounter, import_handle, *, authority):
    """Open one restoration-owner-controlled boundary-1→2 execution scope."""
    global _ACTIVE_RESTORED_EXECUTION
    from checkpoint_restore_preparation import (
        _MOVEMENT_IMPORT_AUTHORITY, _QUARANTINED_MOVEMENT_IMPORTS)
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise TransactionalProgressionError('imported movement continuation is restoration-owner controlled')
    entry = _QUARANTINED_MOVEMENT_IMPORTS.get(import_handle)
    if (entry is None or entry.native.encounter is not encounter
            or not is_quarantined(encounter)
            or mode_of(encounter) != 'quarantined_inspection'
            or _ACTIVE_RESTORED_EXECUTION is not None):
        raise TransactionalProgressionError('exact quarantined movement import is required')
    context = (import_handle, object())
    _ACTIVE_RESTORED_EXECUTION = (weakref.ref(encounter), threading.get_ident(), context)
    try:
        yield context
    finally:
        _ACTIVE_RESTORED_EXECUTION = None


def _bind_trusted_imported_movement_progression(encounter, import_handle, rng_owner,
                                                receipt, context, *, authority):
    """Temporarily bind normal progression to one validated imported boundary."""
    from checkpoint_restore_preparation import (
        _MOVEMENT_IMPORT_AUTHORITY, _QUARANTINED_MOVEMENT_IMPORTS)
    from atomic_publication import RNGCursor, _COMMITTED_RECEIPTS
    from encounter import Encounter
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise TransactionalProgressionError('imported movement activation is restoration-owner controlled')
    active = _ACTIVE_RESTORED_EXECUTION
    entry = _QUARANTINED_MOVEMENT_IMPORTS.get(import_handle)
    issued = _COMMITTED_RECEIPTS.get(id(receipt))
    receipts = entry.receipts or (entry.receipt,)
    base_boundary = len(receipts)
    if (active is None or active[0]() is not encounter
            or active[1] != threading.get_ident() or active[2] is not context
            or context[0] is not import_handle or entry is None
            or entry.native.encounter is not encounter or type(encounter) is not Encounter
            or not is_quarantined(encounter) or mode_of(encounter) != 'quarantined_inspection'
            or type(rng_owner) is not RNGCursor or entry.native.rng_owner is not rng_owner
            or receipts[-1] is not receipt or type(issued) is not tuple
            or issued[0]() is not receipt or issued[1]() is not encounter
            or encounter.time != base_boundary or encounter.last_processed_boundary != base_boundary
            or encounter._coordinator_time != base_boundary or encounter._interval_start != base_boundary
            or tuple(encounter._atomic_interval_history) != receipts
            or encounter.pending_action_list or encounter.finished_action_list
            or encounter.cancelled_action_list or encounter._choice_book._counter != 0
            or encounter._choice_book._choices or encounter._choice_book._drafts
            or encounter._choice_book._registered or encounter._choice_book._reservations):
        raise TransactionalProgressionError('imported movement continuation preconditions changed')
    old = _BINDINGS.get(id(encounter))
    if old is None or old.encounter() is not encounter or old.mode.name != 'quarantined_inspection':
        raise TransactionalProgressionError('quarantined inspection binding is missing')
    mode = ProgressionMode('transactional', id(encounter), 'caller_cursor', id(rng_owner),
        f'trusted_imported_movement_boundary_{base_boundary}_to_{base_boundary + 1}')
    _BINDINGS[id(encounter)] = _Binding(old.encounter, mode, rng_owner, old.running)
    encounter.__dict__['_transactional_mode'] = mode
    return mode


def _restore_quarantined_movement_inspection(encounter, import_handle, receipt, *, authority):
    """Reinstate read-only mode after an unpublished continuation refusal."""
    from checkpoint_restore_preparation import (
        _MOVEMENT_IMPORT_AUTHORITY, _QUARANTINED_MOVEMENT_IMPORTS)
    from atomic_publication import _COMMITTED_RECEIPTS
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise TransactionalProgressionError('quarantined movement rollback is restoration-owner controlled')
    private = _QUARANTINED_MOVEMENT_IMPORTS.get(import_handle)
    binding = _BINDINGS.get(id(encounter))
    receipts = receipt if type(receipt) is tuple else (receipt,)
    current_receipts = (private.receipts or (private.receipt,)) if private is not None else ()
    latest = receipts[-1] if receipts else None
    receipt_entry = _COMMITTED_RECEIPTS.get(id(latest)) if latest is not None else None
    if (private is None or private.native.encounter is not encounter
            or current_receipts != receipts or binding is None
            or binding.encounter() is not encounter
            or binding.mode.name != 'transactional'
            or not binding.mode.authority_contract.startswith('trusted_imported_movement_boundary_')
            or not is_quarantined(encounter)
            or encounter.time != len(receipts) or encounter.last_processed_boundary != len(receipts)
            or tuple(encounter.__dict__.get('_atomic_interval_history', ())) != receipts
            or receipt_entry is None or receipt_entry[0]() is not latest
            or receipt_entry[1]() is not encounter):
        raise TransactionalProgressionError('failed movement continuation is outside exact pre-boundary rollback')
    mode = ProgressionMode('quarantined_inspection', id(encounter), 'caller_cursor',
        id(binding.rng_owner), 'imported_movement_inspection_only')
    _BINDINGS[id(encounter)] = _Binding(binding.encounter, mode,
        binding.rng_owner, binding.running)
    encounter.__dict__['_transactional_mode'] = mode


def guard_legacy_encounter(encounter, operation='legacy consumer'):
    assert_not_quarantined(encounter, operation)
    if mode_of(encounter)=='transactional':
        scope = getattr(_ARENA_FIRST_CHOICE_SCOPE, 'active', None)
        if (scope == (id(encounter), threading.get_ident())
                and operation in ('direct ChoiceBook.publish',
                                  'direct ChoiceBook._publish_updates',
                                  'direct ChoiceBook._start_due')):
            from atomic_publication import publication_owned
            if publication_owned(encounter):
                return
        raise TransactionalProgressionError(operation+' is unavailable on a transactional Encounter; native step() only (5C3A)')


@contextmanager
def _arena_first_choice_publication(encounter, choice_id, *, authority):
    """Permit only Encounter-owned first-Choice publication in native mode."""
    from atomic_publication import publication_owned
    from encounter import ArenaActionActivation
    if (authority is not _ARENA_FIRST_CHOICE_AUTHORITY
            or not publication_owned(encounter)
            or mode_of(encounter) != 'transactional'):
        raise TransactionalProgressionError(
            'Arena first-Choice publication scope is Encounter-owned')
    activation = encounter.arena_activation
    record = encounter._choice_book._choices.get(choice_id)
    if (type(activation) is not ArenaActionActivation
            or activation.choice_id != choice_id
            or activation.encounter_id != encounter.id
            or record is None or record.origin != 'arena-first-player-choice'
            or record.view.state != 'accepted'
            or record.view.first_start != encounter.time
            or len(record.members) != 1
            or record.members[0].action.actor_id != activation.actor_id):
        raise TransactionalProgressionError(
            'Arena first-Choice publication does not match its native activation')
    if getattr(_ARENA_FIRST_CHOICE_SCOPE, 'active', None) is not None:
        raise TransactionalProgressionError('nested Arena first-Choice publication is forbidden')
    _ARENA_FIRST_CHOICE_SCOPE.active = (id(encounter), threading.get_ident())
    try:
        yield
    finally:
        del _ARENA_FIRST_CHOICE_SCOPE.active


def register_legacy_facade(encounter,facade):
    key=id(encounter)
    _FACADES[key]=(weakref.ref(encounter),weakref.ref(facade))


def _owned_ids(encounter,world_data):
    ed=object.__getattribute__(encounter,'__dict__')
    ids=set(ed['being_list']+ed['non_being_object_list'])
    registry=object.__getattribute__(world_data['object_registry'],'__dict__')['object_instances']
    for key in tuple(ids):
        item=registry.get(key)
        if item is None:continue
        current=object.__getattribute__(object.__getattribute__(item,'__dict__')['current'],'__dict__')
        ids.update(value for value in current.get('body_parts',{}).values() if value is not None)
        if current.get('armor_id') is not None:ids.add(current['armor_id'])
    return ids


def guard_legacy_action(action, *, effect=False):
    """Block reviewed direct legacy mutators for a selected native authority.

    Record legacy execution attempts associated with an existing Encounter, so
    an unrecorded direct resolver cannot later be mistaken for a fresh graph.
    Pure preparation/geometry/roll calculations are not intercepted.
    """
    ad=object.__getattribute__(action,'__dict__');world=ad.get('universe')
    if ad.get('_checkpoint_quarantined') is True:
        raise TransactionalProgressionError('Action resolution/completion is forbidden on a quarantined reconstruction')
    if not _BINDINGS and not effect:return
    if world is None:return
    wd=object.__getattribute__(world,'__dict__')
    for book in wd.get('_choice_books',()):
        enc=object.__getattribute__(book,'__dict__')['encounter']
        assert_not_quarantined(enc, 'Action resolution/completion')
        ed=object.__getattribute__(enc,'__dict__')
        related=(ad.get('encounter') is enc or ad.get('_encounter') is enc
            or ad.get('parent_event_id')==ed['id']
            or any(ad.get(key) in _owned_ids(enc,wd) for key in ('actor_id','target_id','instrument_id') if ad.get(key) is not None))
        if not related:continue
        if mode_of(enc)=='transactional':
            raise TransactionalProgressionError('direct legacy Action resolution/completion/damage/export is forbidden on transactional authority')
        if effect:
            key=id(enc)
            _LEGACY_USED[key]=weakref.ref(enc,lambda ref,key=key:_LEGACY_USED.pop(key,None))


def validate_publication_entry(encounter,ownership):
    assert_not_quarantined(encounter, 'interval publication')
    if mode_of(encounter)=='transactional' and _ROUTED_OWNERSHIP.get(id(encounter)) is not ownership:
        raise TransactionalProgressionError('selected transactional Encounters publish only through their native step route')


def planning_entry(encounter):
    assert_not_quarantined(encounter, 'choice/cancellation planning')
    if mode_of(encounter)=='transactional' and _BINDINGS[id(encounter)].running.locked():
        raise TransactionalProgressionError('choice/cancellation editing is allowed only between transactional step calls')


def validate_action_contract(encounter,action,*,_force=False):
    """Closed declaration checks before native preparation or publication."""
    from activities import SpotAction, PickUpAction, ReadyWeaponAction
    if type(action) is SpotAction:
        if (type(action.start_time) not in (int, float)
                or type(action.end_time) not in (int, float)
                or not math.isfinite(action.start_time) or not math.isfinite(action.end_time)
                or action.end_time - action.start_time != 6):
            raise TransactionalProgressionError('deliberate Spot must retain its six-second duration')
        from discovery import SpottingConditions
        try:
            SpottingConditions(action.spotting_conditions)
        except (TypeError, ValueError) as exc:
            raise TransactionalProgressionError(str(exc)) from exc
    if type(action) is PickUpAction:
        if (type(action.start_time) not in (int, float)
                or type(action.end_time) not in (int, float)
                or not math.isfinite(action.start_time) or not math.isfinite(action.end_time)
                or action.event_type != 'pick up'
                or type(action.duration_seconds) is not int
                or action.end_time - action.start_time != action.duration_seconds
                or type(action.map_width_cells) is not int
                or type(action.map_height_cells) is not int
                or action.map_width_cells < 5 or action.map_height_cells < 5
                or action.map_width_cells * action.map_height_cells > 1_000_000):
            raise TransactionalProgressionError('Pick up must retain its adopted R71 duration and same-hex declaration')
    if type(action) is ReadyWeaponAction:
        if (type(action.start_time) not in (int, float)
                or type(action.end_time) not in (int, float)
                or not math.isfinite(action.start_time) or not math.isfinite(action.end_time)
                or action.event_type != 'ready weapon'
                or action.end_time - action.start_time != ReadyWeaponAction.DRAW_DURATION_SECONDS
                or action.hand not in ReadyWeaponAction.HANDS):
            raise TransactionalProgressionError('weapon draw must retain its two-second native hand declaration')
    from activities import ShieldEquipmentAction
    if type(action) is ShieldEquipmentAction:
        from weapon import WeaponInstance
        shield = encounter.universe.get_object_by_id(action.target_id)
        category = set(encounter.universe.library.weapon_dictionary.get_objects_in_category('Shields'))
        tower = (type(shield) is WeaponInstance
                 and 'tower' in shield.current.obj_type.casefold())
        if action.operation in ('plant', 'orient'):
            expected = 2
            expected_event = ('plant tower shield' if action.operation == 'plant'
                              else 'orient tower shield')
            valid_extra = (tower and action.hand is None
                           and type(action.facing) is int and 0 <= action.facing < 12
                           and type(action.reference_facing) is int
                           and 0 <= action.reference_facing < 12
                           and (action.facing-action.reference_facing) % 12 in (0,1,11))
        else:
            swing = None if type(shield) is not WeaponInstance else shield.St()
            expected = None if type(swing) is not int else swing * (5 if action.operation == 'don' else 2)
            expected_event = 'don shield' if action.operation == 'don' else 'remove shield'
            valid_extra = (action.hand in ('left hand', 'right hand')
                           and action.facing is None and action.reference_facing is None)
        if (type(action.start_time) not in (int, float)
                or type(action.end_time) not in (int, float)
                or not math.isfinite(action.start_time) or not math.isfinite(action.end_time)
                or action.event_type != expected_event
                or type(shield) is not WeaponInstance or shield.current.obj_type not in category
                or expected is None or action.end_time - action.start_time != expected
                or not valid_extra):
            raise TransactionalProgressionError('Shield operation must retain its native shield, hand/facing, and adopted timing')
    from activities import ReadyPreparationAction, DelayAction
    if type(action) is ReadyPreparationAction:
        span_weapon = encounter.universe.get_object_by_id(action.target_id)
        from object import ObjectInstance, ready_preparation_requirement
        if type(span_weapon) is ObjectInstance:
            configured = ready_preparation_requirement(span_weapon, action.ready_motion)
            if (type(action.ready_motion) is not str or not action.ready_motion
                    or type(action.readying_seconds) is not int or action.readying_seconds < 1
                    or configured != action.readying_seconds
                    or action.end_time-action.start_time != action.readying_seconds
                    or action.ready_motion in ('set pole','span','reload','nock','load')):
                raise TransactionalProgressionError(
                    'Object Ready must retain its loaded positive use-specific timing')
        else:
            profiles = getattr(getattr(span_weapon, 'current', None), 'ready_profiles', None)
            span_base = (profiles.get('span')
                if action.ready_motion == 'span' and type(profiles) is dict else None)
            from archery_catalog import profile_for
            span_profile = profile_for(getattr(getattr(span_weapon, 'current', None), 'obj_type', None))
            span_expected = (None if span_base is None else
            span_base if span_profile is not None and span_profile.mechanism == 'six-bolt-magazine'
            else max(1, span_base-action.strategy.timing_adjustment()))
            repeating = profile_for(getattr(getattr(span_weapon, 'current', None), 'obj_type', None))
            reload_expected = (20 if repeating is not None
            and repeating.mechanism == 'six-bolt-magazine' else None)
            nock_expected = (max(1, 2-action.strategy.timing_adjustment())
            if repeating is not None and action.ready_motion == 'nock'
            and repeating.mechanism == 'hand-drawn' else None)
            load_expected = (max(1, 2-action.strategy.timing_adjustment()) if repeating is not None
            and repeating.mechanism in ('manual-spanning', 'mechanical-spanning') else None)
            if (type(action.start_time) not in (int, float)
                or type(action.end_time) not in (int, float)
                or not math.isfinite(action.start_time) or not math.isfinite(action.end_time)
                or action.event_type != 'ready object'
                or type(action.ready_motion) is not str or action.ready_motion not in ('swing', 'thrust', 'set pole', 'span', 'reload', 'nock', 'load')
                or type(action.readying_seconds) is not int or action.readying_seconds < 1
                or action.end_time - action.start_time != action.readying_seconds
                or (action.ready_motion == 'set pole' and action.readying_seconds != max(1,
                    (span_weapon.current.ready_profiles or {}).get('set pole', 0)
                    -action.strategy.timing_adjustment()))
                or (action.ready_motion == 'span' and action.readying_seconds != span_expected)
                or (action.ready_motion == 'reload' and action.readying_seconds != reload_expected)
                or (action.ready_motion == 'nock' and action.readying_seconds != nock_expected)
                or (action.ready_motion == 'load' and action.readying_seconds != load_expected)):
                raise TransactionalProgressionError('weapon Ready must retain its selected motion and one-third timing')
    if type(action) is DelayAction:
        if (action.event_type != 'delay' or action.target_id is not None
                or action.instrument_id is not None
                or type(action.strategy).__name__ != 'Strategy'
                or any(getattr(action.strategy, name, None) != 0
                       for name in ('attack', 'defense', 'timing', 'extra_damage'))
                or action.end_time-action.start_time != DelayAction.DURATION_SECONDS):
            raise TransactionalProgressionError('Delay must remain a target-free one-second deferral without allocation')
    if not _force and mode_of(encounter)!='transactional':return
    from interval_staging import _guard_methods
    _guard_methods()
    import inspect
    from action import Action
    from activities import RunAction,SpotAction,PickUpAction,ReadyWeaponAction,ShieldEquipmentAction,ReadyPreparationAction,DelayAction
    from activities import ThrowAction, ShootAction
    from melee_combat import MeleeStrike
    from melee_defense import MeleeDefense
    from group_observation import ObserveGroupAction
    from history_conversation import AskAboutPastAction
    from observer_proposals import _NATIVE_RESOLVERS,_NATIVE_HOOKS,_capture_belief,frozen_value
    from objective_reality import objective_action_data
    from action_evaluation import UnsupportedEvaluation
    if type(action) not in (Action,RunAction,SpotAction,ThrowAction,ShootAction,PickUpAction,ReadyWeaponAction,ShieldEquipmentAction,ReadyPreparationAction,DelayAction,MeleeStrike,MeleeDefense,ObserveGroupAction,AskAboutPastAction):
        raise UnsupportedEvaluation('transactional progression requires a reviewed exact native Action family')
    data=object.__getattribute__(action,'__dict__')
    if (inspect.getattr_static(type(action),'resolve') is not _NATIVE_RESOLVERS[type(action)]
            or 'on_completed' in data or inspect.getattr_static(type(action),'on_completed',None) is not _NATIVE_HOOKS.get(type(action))
            or any(callable(value) for key,value in data.items() if key!='generate')):
        raise UnsupportedEvaluation('transactional Action callback/override requires a reviewed proposal adapter')
    if type(action) is Action and data['event_type'] not in ('swing','thrust','stun','subdue','touch','feint','coup de grace','strike object','break weapon','disarm','drop object','regrip object','grab','grab object','wrest','hold','break hold','release grip','grapple','grapple escape','takedown','reverse','pin','trip','bull rush','pull','overrun','end-run','don shield','remove shield','delay','change facing','change posture','experimental bow shot','shoot'):
        raise UnsupportedEvaluation('unsupported transactional base Action activity')
    if type(action) is Action and data['event_type'] == 'touch' and (
            data.get('instrument_id') is not None
            or data.get('end_time') - data.get('start_time') != 1):
        raise TransactionalProgressionError('native Touch must be an unarmed one-second Action')
    if type(action) is Action and data['event_type'] == 'feint':
        if (data.get('target_id') is None
                or data.get('feint_motion') not in ('swing', 'thrust')
                or (data.get('instrument_id') is None
                    and data.get('body_region') not in ('Arm', 'Leg'))):
            raise TransactionalProgressionError('native Feint requires its target, supported weapon/body profile, and attack motion')
    if type(action) is Action and data['event_type'] == 'coup de grace':
        if (data.get('instrument_id') is None or data.get('target_id') is None
                or data.get('coup_motion') not in ('swing', 'thrust')):
            raise TransactionalProgressionError('native Coup de grace requires its target, weapon, and attack motion')
    if type(action) is Action and data['event_type'] == 'break weapon':
        unarmed = data.get('break_unarmed') is True
        if (data.get('target_id') is None or type(data.get('break_weapon_id')) is not str
                or data.get('break_motion') != 'swing'
                or (unarmed and (data.get('instrument_id') is not None
                    or data.get('break_arm_hand') not in ('left hand','right hand')))
                or (not unarmed and data.get('instrument_id') is None)):
            raise TransactionalProgressionError('native Break weapon requires its target, source profile, and swing motion')
    if type(action) is Action and data['event_type'] == 'disarm':
        if (data.get('target_id') is None
                or type(data.get('disarm_weapon_id')) is not str
                or data.get('disarm_motion') not in ('swing','thrust')):
            raise TransactionalProgressionError('native Disarm requires a target weapon and attack motion')
    if type(action) is Action and data['event_type'] in ('grab object','wrest'):
        free_anchor=(data['event_type']=='grab object'
                     and data.get('pull_object_anchor') is True)
        expected=(('grab_hand',) if free_anchor else
            ('holder_id','holder_hand','grab_hand')
            + (('object_grip_id',) if data['event_type']=='wrest' else ()))
        if (any(type(data.get(key)) is not str or not data[key] for key in expected)
                or (not free_anchor and data.get('holder_hand') not in ('left hand','right hand'))
                or data.get('grab_hand') not in ('left hand','right hand')
                or data.get('instrument_id') is not None
                or data.get('end_time')-data.get('start_time')!=1):
            raise TransactionalProgressionError('native held-Object Action lacks its exact Object, owner, hand, or timing declaration')
    if type(action) is Action and data['event_type'] in ('grab','hold','break hold','release grip','grapple','grapple escape','takedown','reverse','pin','trip'):
        expected = {'grab': ('touch_action_id','grab_hand'), 'hold': ('grip_id',),
                    'break hold': ('grip_id',), 'release grip': ('grip_id',), 'grapple': ('grip_id',),
                    'grapple escape': ('grapple_id',), 'takedown': ('grapple_id','grapple_position'),
                    'reverse': ('grapple_id',), 'pin': ('grapple_id','grapple_position'),
                    'trip': ('trip_source_action_id','trip_defender_ability')}[data['event_type']]
        if any(type(data.get(key)) is not str or not data[key] for key in expected):
            raise TransactionalProgressionError('native physical-contact Action lacks its exact source identity or hand')
    if type(action) is ThrowAction:
        from throwing import object_throw_preparation_seconds
        from weapon import WeaponInstance
        actor = encounter.universe.get_object_by_id(data.get('actor_id'))
        projectile = encounter.universe.get_object_by_id(data.get('instrument_id'))
        duration = None
        if actor is not None and projectile is not None:
            duration = (projectile.current.attacks.get('R', {}).get('t')
                if type(projectile) is WeaponInstance else
                object_throw_preparation_seconds(actor.current.abilities.STR(),
                                                  projectile.current.weight))
        expected_duration = None
        from strategy import Strategy
        strategy = getattr(action, 'strategy', None)
        if type(strategy) is Strategy and type(duration) is int:
            expected_duration = max(1, duration - strategy.timing_adjustment())
        if (data.get('event_type') != 'throw'
                or (data.get('target_id') is not None
                    and (type(data.get('target_id')) is not str or not data['target_id']))
                or type(data.get('instrument_id')) is not str
                or type(duration) is not int or duration < 1
                or type(expected_duration) is not int
                or data.get('end_time') - data.get('start_time') != expected_duration
                or any(type(data.get(key)) not in (int,float) or not math.isfinite(data[key])
                       for key in ('heavy_load_reference_lb','elevation_degrees','azimuth_degrees','landing_elevation_m'))):
            raise TransactionalProgressionError('invalid reviewed Throw declaration')
    if type(action) in (ObserveGroupAction,AskAboutPastAction) or (
            type(action) is SpotAction and data.get('group_fully_visible') is True):
        objective_action_data(action)
    if type(action) is SpotAction and data.get('group_fully_visible') is True:
        _capture_belief(data['ledger'],data['actor_id'])
    if type(action) is ObserveGroupAction and data['ledger'] is not None:
        _capture_belief(data['ledger'],data['actor_id'])
    if type(action) is AskAboutPastAction and data['received_accounts'] is not None:
        from history_conversation import HeardAccount
        accounts=data['received_accounts']
        if type(accounts) is not list or any(type(item) is not HeardAccount for item in accounts):
            raise UnsupportedEvaluation('transactional testimony requires a native in-world account list')
        frozen_value(accounts)


def validate_choice_actions(encounter,actions):
    if mode_of(encounter)!='transactional':return
    from action_choice import ChoiceMember
    if type(actions) not in (tuple,list,dict):
        raise TransactionalProgressionError('transactional choices require native list/tuple/dict declarations')
    for member in (actions.values() if type(actions) is dict else actions):
        validate_action_contract(encounter,member.action if type(member) is ChoiceMember else member)


def _all_declarations(encounter,boundary,rng_owner):
    """Reuse native capture for static coverage, including unpublished futures.

    This is declaration validation only: no endpoint evaluation or speculative
    future interval is created. Actual movement/start/effect evaluation remains
    exclusively in prepare_interval_candidate at its real next checkpoint.
    """
    from interval_staging import (_preflight, _rng_input, _StagedReadFence,
        _current_event_dependencies, _validate_committed_event_dependencies)
    from observer_proposals import capture_observer_context
    from action_choice import declaration
    ed, _, _, book = _preflight(encounter, boundary)
    _,_,rng=_rng_input(encounter,None,rng_owner)
    pending=list(ed['pending_action_list'])
    events, _, references = _current_event_dependencies(
        encounter, book._live_choices, book._live_registered)
    _validate_committed_event_dependencies(encounter, events, references)
    registered=dict(book._live_registered);states=dict(book._live_states);initial={}
    for aid in ed['cancelled_action_list']:
        if aid in book._registered:
            registered[aid]=book._registered[aid]
            states[aid]=book._states[aid]
    for record in book._live_choices.values():
        # Only accepted future Choices need to be staged into the next
        # declaration fence. Executing members are already in the pending
        # registries and checked by _pending_schedule; terminal Choice inputs
        # are committed history and must not be revalidated as current work.
        if record.view.state != 'accepted':
            continue
        for member,packet in zip(record.members,record.prepared):
            validate_action_contract(encounter,member.action,_force=True)
            aid=packet.action_id;events[aid]=member.action;pending.append(aid)
            initial[aid]={key:value for key,value in packet.initialization if key!='start_position'}
            initial[aid].update(end_time=packet.end_time,parent_event_id=encounter.id)
            registered[aid]=(record.view.id,packet,declaration(member.action));states[aid]='registered'
    fence=_StagedReadFence(id(encounter),boundary,tuple(pending),events,initial,registered,states,{}, {}, {})
    return capture_observer_context(encounter,boundary,rng_state=rng,_stage=fence)


def enable_transactional_progression(encounter, *, quiescent=False, rng_owner=None):
    from encounter import Encounter
    from atomic_publication import publication_boundary
    if type(encounter) is not Encounter:raise TransactionalProgressionError('native Encounter required')
    if mode_of(encounter)!='legacy':raise TransactionalProgressionError('transactional mode is irreversible and cannot be reconfigured')
    with publication_boundary(encounter,quiescent=quiescent):
        return _enable_transactional_progression_owned(encounter, rng_owner=rng_owner)


def _bind_restored_arena_progression(encounter, rng_owner, authority):
    """Bind a fully validated native Arena graph to ordinary progression."""
    import atomic_publication as publication
    from encounter import Encounter
    from interval_staging import _rng_input
    if authority is not publication._ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise TransactionalProgressionError('Arena progression restore is restoration-owner controlled')
    if type(encounter) is not Encounter or mode_of(encounter) != 'legacy':
        raise TransactionalProgressionError('fresh native Arena Encounter is required')
    if is_quarantined(encounter) or is_quarantined(encounter.universe):
        raise TransactionalProgressionError('Arena restore graph cannot be quarantined')
    ed = object.__getattribute__(encounter, '__dict__')
    history = ed.get('_atomic_interval_history')
    origin_boundary = math.floor(encounter.start_time)
    from native_live_history import AppendOnlyHistory
    expected_boundary = origin_boundary + len(history) if type(history) in (list, AppendOnlyHistory) else None
    if (type(history) not in (list, AppendOnlyHistory) or encounter.time != encounter.last_processed_boundary
            or encounter.time != expected_boundary or encounter.active_boundary is not None
            or [row.boundary for row in history]
                != list(range(origin_boundary + 1, expected_boundary + 1))
            or encounter.boundary_fault is not None or encounter.pending_action_list is None
            or encounter._advancing or encounter._running or encounter._dispatching):
        raise TransactionalProgressionError('restored Arena cursor/receipt chain is not quiescent')
    role, identity, state = _rng_input(encounter, None, rng_owner)
    if role != 'caller_cursor' or (history and tuple(history[-1].rng_state) != tuple(state)):
        raise TransactionalProgressionError('restored Arena RNG cursor is not the committed native state')
    # Restore reconstructs plain Save-format collections. Reinstall the
    # protected append-only history and private ChoiceBook indexes before the
    # first declaration preflight reads those stores.
    from native_live_history import bind_encounter_histories
    bind_encounter_histories(encounter)
    encounter._choice_book.assert_accepted()
    if encounter.initiated:
        _all_declarations(encounter, encounter.last_processed_boundary + 1, rng_owner)
    elif (history or encounter.pending_action_list or encounter.finished_action_list
          or encounter.cancelled_action_list or encounter._choice_book._choices):
        raise TransactionalProgressionError('uninitiated Arena contains committed or scheduled native state')
    descriptor = ProgressionMode('transactional', id(encounter), role, identity)
    key = id(encounter)
    binding = _Binding(weakref.ref(encounter,
        lambda ref: _BINDINGS.pop(key, None)), descriptor, rng_owner,
        threading.Lock())
    _BINDINGS[key] = binding
    try:
        ed['_transactional_mode'] = descriptor
    except BaseException:
        _BINDINGS.pop(key, None)
        raise
    return descriptor


def _unbind_restored_arena_progression(encounter, authority):
    import atomic_publication as publication
    if authority is not publication._ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise TransactionalProgressionError('Arena progression rollback is restoration-owner controlled')
    binding = _BINDINGS.get(id(encounter))
    if binding is not None and binding.encounter() is encounter:
        _BINDINGS.pop(id(encounter), None)
        object.__getattribute__(encounter, '__dict__').pop('_transactional_mode', None)


def _enable_transactional_progression_owned(encounter, *, rng_owner=None):
    """Select transactional mode inside an already-held publication lease."""
    from encounter import Encounter
    from atomic_publication import publication_owned
    from interval_staging import _rng_input
    if type(encounter) is not Encounter or not publication_owned(encounter):
        raise TransactionalProgressionError('transactional selection requires native publication ownership')
    if mode_of(encounter)!='legacy':
        raise TransactionalProgressionError('transactional mode is irreversible and cannot be reconfigured')
    ed=object.__getattribute__(encounter,'__dict__')
    facade=_FACADES.get(id(encounter));used=_LEGACY_USED.get(id(encounter))
    if (ed['time']!=ed['start_time'] or ed['fatigue_frame_history'] or ed['finished_action_list'] or ed['cancelled_action_list']
            or ed.get('_atomic_interval_history') or (used is not None and used() is encounter)
            or (facade is not None and facade[0]() is encounter and facade[1]() is not None)):
        raise TransactionalProgressionError('select native programmatic mode before any legacy progression/resolution, incompatible history or facade ownership')
    role,identity,rng_state=_rng_input(encounter,None,rng_owner)
    if role not in ('module','native_random','caller_cursor'):
        raise TransactionalProgressionError('facade RNG ownership is outside native programmatic progression (5C3B)')
    unactivated_arena=(ed.get('arena_activation_enabled') is True
        and ed.get('initiated') is False and ed['time']==ed['start_time']
        and not ed.get('_atomic_interval_history') and not ed['pending_action_list']
        and not ed['finished_action_list'] and not ed['cancelled_action_list']
        and not ed['_choice_book']._choices and not ed['_choice_book']._drafts
        and not ed['_choice_book']._registered)
    if not unactivated_arena:
        _all_declarations(encounter,ed['last_processed_boundary']+1,rng_owner)
    from native_live_history import bind_encounter_histories
    bind_encounter_histories(encounter)
    # Retain the exact cursor that anchors this native history. Receipts keep
    # post-boundary cursors; without this origin the initial boundary cannot
    # answer a historical RNG query or validate the first RNG transition.
    descriptor=ProgressionMode('transactional',id(encounter),role,identity)
    key=id(encounter)
    binding=_Binding(weakref.ref(encounter,lambda ref:_BINDINGS.pop(key,None)),descriptor,rng_owner,threading.Lock())
    _BINDINGS[key]=binding
    try:
        ed['_native_rng_origin_state']=rng_state
        ed['_transactional_mode']=descriptor
    except BaseException:
        ed.pop('_native_rng_origin_state',None)
        _BINDINGS.pop(key,None);raise
    return descriptor


def _enable_quiescent_headless_resume(encounter, *, rng_owner, completed_action_ids):
    """Bind a validated, bounded native restore with externalized old receipts.

    This narrow restoration-owner hook is for the experimental headless
    initial+delta proof only. It accepts a closed history of completed native
    Run/Delay Events, with their Action objects materialized in the restored
    Universe and finished queue. Old publication receipts remain in the
    experimental history artifact rather than being fabricated here. New
    intervals still use the ordinary transactional Encounter engine.

    This is not a portable Save/Load API and deliberately rejects other
    Action families, pending choices, old native receipt rows and non-quiescent
    state. Arena checkpoint restore continues to use its separate owner path.
    """
    from encounter import Encounter
    from atomic_publication import RNGCursor, publication_boundary
    from action import Action
    from action_evaluation import ActionProposal
    from activities import RunAction, DelayAction
    from interval_staging import _rng_input

    if type(encounter) is not Encounter or mode_of(encounter) != 'legacy':
        raise TransactionalProgressionError('headless native restore requires a fresh native Encounter')
    if type(completed_action_ids) is not tuple or any(type(value) is not str or not value for value in completed_action_ids):
        raise TransactionalProgressionError('restored completed Action IDs must be an explicit tuple')
    if len(completed_action_ids) != len(set(completed_action_ids)):
        raise TransactionalProgressionError('restored completed Action IDs are duplicated')

    with publication_boundary(encounter, quiescent=True) as ownership:
        if not ownership:
            raise TransactionalProgressionError('headless native restore requires publication ownership')
        ed = object.__getattribute__(encounter, '__dict__')
        world = encounter.universe
        book = encounter._choice_book
        history = ed.get('_atomic_interval_history', ())
        actions = []
        for action_id in completed_action_ids:
            action = world.get_event_by_id(action_id)
            if (type(action) not in (RunAction, DelayAction)
                    or not isinstance(action, Action)
                    or action.id != action_id or action.universe is not world
                    or action.parent_event_id != encounter.id
                    or action.actor_id not in encounter.being_list
                    or type(action.resolution) is not ActionProposal
                    or action.resolution.action_id != action_id
                    or action.resolution.actor_id != action.actor_id
                    or type(action.start_time) not in (int, float)
                    or type(action.end_time) not in (int, float)
                    or action.start_time < encounter.start_time
                    or action.end_time > encounter.time):
                raise TransactionalProgressionError('completed native history contains an unsupported or inconsistent Action')
            actions.append(action)
        from action_choice import _Accepted, ChoiceDraft, ChoiceView, ChoiceMember, declaration
        from scheduling import PreparedSchedule
        choice_ids = set()
        registered_ids = set()
        for choice_id, record in book._choices.items():
            if (type(record) is not _Accepted or type(record.view) is not ChoiceView
                    or record.view.id != choice_id or record.view.state != 'finished'
                    or record.origin not in ('choice', 'single-adapter')
                    or len(record.members) != len(record.prepared)
                    or len(record.members) != len(record.view.action_ids)
                    or not record.members):
                raise TransactionalProgressionError('restored ChoiceBook contains an unsupported settled program')
            choice_ids.add(choice_id)
            for member, packet, action_id in zip(record.members, record.prepared,
                                                  record.view.action_ids):
                if (type(member) is not ChoiceMember or type(packet) is not PreparedSchedule
                        or member.action.id != action_id or member.priority_penalty is not None
                        or action_id not in completed_action_ids
                        or packet.action_id != action_id
                        or book._states.get(action_id) != 'finished'
                        or not all(type(field) is str for field in (member.key, action_id))):
                    raise TransactionalProgressionError('settled ChoiceBook member/packet is inconsistent')
                registered = book._registered.get(action_id)
                if (type(registered) is not tuple or len(registered) != 3
                        or registered[0] != choice_id or registered[1] != packet
                        or registered[2] != declaration(member.action)):
                    raise TransactionalProgressionError('settled ChoiceBook registration is inconsistent')
                registered_ids.add(action_id)
        draft_ids = set(book._drafts)
        if (book._closed_drafts != choice_ids or draft_ids != choice_ids
                or registered_ids != set(completed_action_ids)
                or set(book._states) != set(completed_action_ids)
                or book._paused or book._tokens or book._reservations):
            raise TransactionalProgressionError('headless restored ChoiceBook closure is incomplete')
        registered_history = tuple(sorted(
            (event_id for event_id, event in world.event_history.items()
             if isinstance(event, Action)), key=lambda value: value))
        if (not encounter.initiated
                or type(encounter.time) is not int or encounter.time <= 0
                or encounter.time != encounter.last_processed_boundary
                or encounter.time != encounter._coordinator_time
                or encounter.time != encounter._interval_start
                or encounter.active_boundary is not None or encounter.boundary_fault is not None
                or encounter._advancing or encounter._dispatching or encounter._running
                or encounter.pending_action_list
                or tuple(encounter.finished_action_list) != completed_action_ids
                or encounter.cancelled_action_list
                or type(history) not in (tuple, list) or history
                or registered_history != tuple(sorted(completed_action_ids))
                or book.encounter is not encounter
                or type(book._counter) is not int or book._counter < len(choice_ids)
                or any(draft_id not in book._closed_drafts
                       or type(draft) is not ChoiceDraft or draft.id != draft_id
                       for draft_id, draft in book._drafts.items())
                or world._schedule_lock is not book.lock):
            raise TransactionalProgressionError('headless restored Encounter is not the exact supported quiescent closure')
        if type(rng_owner) is not RNGCursor:
            raise TransactionalProgressionError('headless native restore requires an exclusive RNG cursor')
        role, identity, _state = _rng_input(encounter, None, rng_owner)
        if role != 'caller_cursor':
            raise TransactionalProgressionError('headless native restore requires caller-owned RNG state')
        _all_declarations(encounter, encounter.last_processed_boundary + 1, rng_owner)
        descriptor = ProgressionMode('transactional', id(encounter), role, identity,
                                     'validated_quiescent_headless_resume_v1')
        key = id(encounter)
        _BINDINGS[key] = _Binding(weakref.ref(encounter,
            lambda ref: _BINDINGS.pop(key, None)), descriptor, rng_owner,
            threading.Lock())
        try:
            ed['_transactional_mode'] = descriptor
        except BaseException:
            _BINDINGS.pop(key, None)
            raise
        return descriptor


def step_transactionally(encounter,duration,velocities,velocity_frame,*,adult_member_candidate=None,
                        movement_intent=None,movement_conditions=None,movement_intents=None):
    from atomic_publication import publication_boundary,publish_interval_candidate
    from interval_staging import _motion
    from encounter import EncounterStep
    assert_not_quarantined(encounter, 'Encounter progression')
    if mode_of(encounter)!='transactional':raise TransactionalProgressionError('explicit transactional selection required')
    from weapon import WeaponInstance, native_pending_disarm_landing
    for obj in encounter.universe.object_registry.object_instances.values():
        if type(obj) is WeaponInstance and native_pending_disarm_landing(obj) is not None:
            raise TransactionalProgressionError(
                'Encounter progression is paused until the post-roll Disarm landing is selected')
    if movement_intent is not None and movement_intents is not None:
        raise TransactionalProgressionError('singular and plural MovementIntent inputs cannot be combined')
    if movement_intents is not None:
        if type(movement_intents) not in (tuple, list) or not movement_intents:
            raise TransactionalProgressionError('movement_intents must be a nonempty native sequence')
        if type(movement_conditions) is not dict:
            raise TransactionalProgressionError('plural movement intents require actor-keyed native rate conditions')
        movement_intents=tuple(movement_intents)
        actors=[getattr(intent,'actor_id',None) for intent in movement_intents]
        if any(type(actor) is not str or not actor for actor in actors) or len(set(actors))!=len(actors):
            raise TransactionalProgressionError('plural movement intents require distinct native actors')
        if set(movement_conditions)!=set(actors):
            raise TransactionalProgressionError('plural movement conditions must match the intent actors exactly')
    elif movement_intent is not None:
        movement_intents=(movement_intent,)
        if movement_conditions is None:
            raise TransactionalProgressionError('a MovementIntent requires movement conditions')
        if type(movement_conditions) is dict:
            raise TransactionalProgressionError('singular MovementIntent requires one MovementRateConditions value')
    elif movement_conditions is not None:
        raise TransactionalProgressionError('movement conditions require a MovementIntent')
    if movement_intents is not None:
        if velocities is not None:
            raise TransactionalProgressionError('MovementIntent and caller-supplied velocities cannot be combined')
        if duration != 1.0:
            raise TransactionalProgressionError('MovementIntent applies to exactly one native second')
    binding=_BINDINGS[id(encounter)]
    # Native real inputs only; opaque numeric conversion is not an adapter.
    if type(duration) not in (int,float) or not math.isfinite(duration) or duration<=0:
        raise TransactionalProgressionError('transactional duration must be finite and positive')
    start=encounter.time;end=start+duration
    if not math.isfinite(end) or end<=start or end!=math.floor(end):
        raise TransactionalProgressionError('transactional step must end at an exact integer boundary; fractional tails are unsupported')
    if encounter.end_time is not None and end>encounter.end_time:
        raise TransactionalProgressionError('transactional step exceeds Encounter end')
    if duration > 1 and movement_intents is None:
        # Commit every physical second as its own interval. Besides keeping
        # intermediate snapshots exact, this lets recurring, automatic
        # contact checks enter the same scheduler before their due second.
        steps=[]
        remaining_adult=adult_member_candidate
        for _ in range(int(duration)):
            steps.append(step_transactionally(encounter,1.0,velocities,velocity_frame,
                adult_member_candidate=remaining_adult))
            remaining_adult=None
        moved=tuple(dict.fromkeys(identity for step in steps
                                  for identity in step.moved_entity_ids))
        completed=tuple(identity for step in steps for identity in step.completed_action_ids)
        decisions=tuple(identity for step in steps for identity in step.movement_decision_ids)
        return EncounterStep(start,end,moved,completed,decisions)
    _schedule_automatic_hold_check(encounter, encounter.time + 1)
    if not binding.running.acquire(blocking=False):raise TransactionalProgressionError('reentrant/concurrent transactional progression')
    try:
        completed=[];motion=None;facing_updates=None;movement_stop_times=None;movement_targets=None;movement_decision_ids=[];movement_outcomes=[]
        first_initial_schedule=None
        first_initial_entities=None
        while encounter.time<end:
            with publication_boundary(encounter,quiescent=True) as ownership:
                # Reentrant entry checks are private control state, not timeline
                # flags; 5C1/5C2 see an actual committed native checkpoint.
                boundary=encounter.last_processed_boundary+1
                if (first_initial_schedule is None
                        and not encounter.__dict__.get('_atomic_interval_history')):
                    from native_history import (NativeHistoryRejected,
                                                capture_initial_schedule)
                    try:
                        first_initial_schedule=capture_initial_schedule(encounter)
                    except NativeHistoryRejected:
                        # History is an auxiliary persistence service. An
                        # unsupported pre-boundary projection must not change
                        # the native Action's ordinary transaction outcome.
                        first_initial_schedule=None
                context=_all_declarations(encounter,boundary,binding.rng_owner)
                if (first_initial_entities is None
                        and not encounter.__dict__.get('_atomic_interval_history')):
                    from native_history import initial_entities_from_snapshot
                    try:
                        first_initial_entities=initial_entities_from_snapshot(
                            encounter,context.snapshot)
                    except Exception:
                        # The simulation remains authoritative if an unreviewed
                        # Entity family cannot be detached. Native history will
                        # explicitly mark its initial projection unavailable.
                        first_initial_entities=None
                if motion is None:
                    positions={key:context.snapshot.entities[key].position for key in context.snapshot.participant_ids}
                    if movement_intents is not None:
                        from movement_intent import prepare_movement_intent
                        prepared_rows=[]
                        for intent in sorted(movement_intents,key=lambda row:row.actor_id):
                            conditions=(movement_conditions[intent.actor_id]
                                        if type(movement_conditions) is dict else movement_conditions)
                            prepared_rows.append((intent,prepare_movement_intent(
                                encounter,intent,conditions,duration=duration,
                                pre_action_snapshot=context.snapshot)))
                        from movement_intent import (validate_grip_relative_movement,
                                                     validate_arena_movement_paths)
                        validate_grip_relative_movement(tuple(prepared for _,prepared in prepared_rows),
                                                        context.snapshot)
                        prepared_rows = list(zip(
                            [intent for intent, _ in prepared_rows],
                            validate_arena_movement_paths(
                                tuple(prepared for _, prepared in prepared_rows),
                                context.snapshot)))
                        motion={intent.actor_id:prepared.velocity_meters_per_second
                                for intent,prepared in prepared_rows}
                        facing_updates={intent.actor_id:prepared.facing_update
                                        for intent,prepared in prepared_rows
                                        if prepared.facing_update is not None}
                        arrivals=[(intent,prepared) for intent,prepared in prepared_rows
                                  if prepared.arrival_time_seconds is not None]
                        if arrivals:
                            movement_stop_times={intent.actor_id:start+prepared.arrival_time_seconds
                                                 for intent,prepared in arrivals}
                            movement_targets={intent.actor_id:intent.destination
                                              for intent,prepared in arrivals}
                        movement_decision_ids.extend(intent.decision_id
                                                     for intent,_ in prepared_rows)
                        movement_outcomes.extend(
                            (intent.actor_id, "occupied_next_hex")
                            for intent, prepared in prepared_rows
                            if prepared.blocked_by_occupied_hex)
                    else:
                        motion=dict(_motion(positions,velocities,encounter.local_frame,velocity_frame,end-start))
                        from movement_intent import validate_arena_velocity_paths
                        validate_arena_velocity_paths(motion, context.snapshot, end-start)
                # The same scope covers validation, staging and publication.
                if mode_of(encounter)!='transactional':raise TransactionalProgressionError('mode changed')
                _ROUTED_OWNERSHIP[id(encounter)]=ownership
                try:
                    candidate=encounter.prepare_interval_candidate(boundary,velocities=motion,
                        facing_updates=facing_updates,
                        movement_stop_times=movement_stop_times, movement_targets=movement_targets,
                        rng_owner=binding.rng_owner,_restore_context=binding.restore_context,
                        adult_member_candidate=adult_member_candidate)
                    receipt=publish_interval_candidate(encounter,candidate,ownership=ownership,rng_owner=binding.rng_owner)
                    completed.extend(receipt.action_ids)
                    # One non-Action realization request belongs to exactly
                    # one interval; later boundaries in a long step are normal.
                    adult_member_candidate=None
                finally:_ROUTED_OWNERSHIP.pop(id(encounter),None)
        result=EncounterStep(start,end,tuple(motion),tuple(completed),tuple(movement_decision_ids),
                             tuple(movement_outcomes))
    finally:binding.running.release()
    # Native history has a one-receipt append contract. Duration > 1 recurses
    # into one-second calls above, so each authenticated receipt is recorded
    # after its own publication/progression ownership scope has been released.
    from native_history import record_committed_boundary
    record_committed_boundary(encounter, initial_schedule=first_initial_schedule,
                              initial_entities=first_initial_entities)
    encounter._choice_book._repeat_completed_programs(encounter.last_processed_boundary)
    return result


def recover_transactional_progression(encounter,token):
    from atomic_publication import publication_boundary,recover_interval_publication
    if mode_of(encounter)!='transactional':raise TransactionalProgressionError('explicit transactional selection required')
    binding=_BINDINGS[id(encounter)]
    if not binding.running.acquire(blocking=False):raise TransactionalProgressionError('cannot recover during active progression')
    try:
        with publication_boundary(encounter,quiescent=True) as ownership:
            return recover_interval_publication(encounter,token,ownership=ownership,rng_owner=binding.rng_owner)
    finally:binding.running.release()
