"""Opt-in in-memory atomic publication/recovery. No default dispatch activation.

Supported isolation requires an explicit quiescent authority lease: every other
reader/writer of the closure uses coordinated_access or is stopped by its owner.
Uncooperative raw Python access is outside this contract, never made thread-safe
by the scheduling lock. No native completion/mutation callbacks execute here.
"""
from contextlib import contextmanager
from dataclasses import dataclass, replace
import itertools
import math
import random
import threading
import weakref
from types import MappingProxyType

from action_evaluation import UnsupportedEvaluation, EvaluationIntegrityError, freeze, subdual_recovery_state, stun_active_at
from interval_staging import (IntervalCandidate, AuthorityReference, _ISSUED_CANDIDATES,
    validate_interval_candidate, _read_set, _rng_input, _native_lock, _preflight, _semantic,
    _validate_closure, _digest, _guard_methods, _current_event_dependencies)
from action_choice import declaration
from action_evaluation import ProjectileReleaseEffect, PickupEffect, ReadyWeaponEffect, ShieldEquipmentEffect, ReadyPreparationEffect, ReadyConsumptionEffect, DelayDefenseEffect, DropObjectEffect, DisarmTakeEffect, DisarmLandingPendingEffect, GrappleStateEffect, PositionEffect, InSituPositionEffect, ObjectGripEffect, StunEffect, SubdualEffect, PullMotionEffect, BullRushMotionEffect, BullRushTerminationEffect
from throwing import ProjectileFlight, ProjectileBoundaryState
from encounter import Encounter
from experience import BatchSkillUse
from realization import RealityLedger, CommittedFact
from observer_proposals import (BeliefProjection, AccountsProjection,
                                LocationEvidenceProjection, ObjectEvidenceProjection,
                                _capture_object_evidence)
from statistical_group import StatisticalGroup
from object import ObjectInstance
from being import BeingInstance
from weapon import WeaponInstance
from armor import ArmorInstance
from spatial.state import CartesianPosition
from encounter_fatigue_bridge import FrozenFatigueFrame, FrozenFatigueView
from physiology_registry import ResolvedPhysiology
from universe_physical_fatigue_r4 import Profile


PHASES = ('movement','registrations','targets','practice','reality','observers',
          'lifecycle','endpoint_starts','frames_clock','adult_registry',
          'adult_group_member','adult_group_realized','adult_group_motion',
          'adult_encounter_participant','adult_reproduction_binding',
          'adult_reproduction_request','rng','consistency','mark_committed')
_GATE = threading.RLock()  # Stable lock order: process gate, then world schedule lock.
_ACTIVE = None
_PUBLISHING = False
_FAULTS = {}
_EMERGENCIES = {}  # No automatic reset: shared RNG/recipient authority may be tainted.
_COMMITTED_RECEIPTS = {}  # Process-local successful issuance; never a replay format.
_DISARM_LANDING_RECEIPTS = {}
_ARENA_RESTORED_RECEIPT_AUTHORITY = object()
_COUNTER = itertools.count(1)
_MODULE_GETSTATE, _MODULE_SETSTATE = random.getstate, random.setstate


class PublicationOwnershipError(RuntimeError):
    pass


class PublicationRejected(ValueError):
    """Pre-write caller/candidate/adapter refusal; no fault is latched."""


class PublicationFailure(RuntimeError):
    """Application failed and stopped; inspect rollback/restoration and token."""
    def __init__(self, original, phase, recovery_token, rollback_errors=()):
        self.original = original
        self.phase = phase
        self.recovery_token = recovery_token
        self.rollback_errors = tuple(rollback_errors)
        super().__init__(f'Interval publication failed at {phase}: {original}; '
            + ('ROLLBACK INTEGRITY FAILURE: '+repr(self.rollback_errors) if rollback_errors else 'checkpoint restored; explicit recovery required'))


class RollbackIntegrityFailure(PublicationFailure):
    """Emergency: automatic recovery is prohibited; external repair is required."""


@dataclass
class RNGCursor:
    """Explicit caller-owned, coordinated native RNG cursor; never serialized."""
    state: tuple


@dataclass(eq=False,frozen=True)
class _AuthorityLease:
    encounter: object
    thread: int


@dataclass(frozen=True)
class TargetIntervalRecord:
    encounter_id: str
    boundary: int
    state: object  # TargetCandidate: resulting state is Target-owned.


@dataclass(frozen=True)
class ObjectiveCommitProvenance:
    encounter_id: str
    boundary: int
    key: object
    revision: int
    origins: tuple
    requesters: tuple
    consumers: tuple


@dataclass(frozen=True)
class PublishedInterval:
    encounter_id: str
    boundary: int
    action_ids: tuple
    effect_ids: tuple
    rng_state: tuple
    notification_intents: tuple
    committed: bool = True
    inspection: object = None  # Frozen display provenance; Target state stays Target-owned.


@dataclass
class _FailureState:
    encounter: object  # weakref
    candidate: object
    diagnostic: dict
    token: str
    restored: bool


def _emergency(world):
    value = _EMERGENCIES.get(id(world))
    return value is not None and value[0]() is world


def _ordered_lock(world):
    lock=_native_lock(world)
    # Reject the inverted entry before waiting for the process gate; otherwise
    # another owner holding that gate could be waiting for this schedule lock.
    if lock._is_owned() and not _GATE._is_owned():
        raise PublicationOwnershipError('lock order requires publication/coordinated gate before schedule lock')
    return lock


@contextmanager
def publication_boundary(encounter, *, quiescent=False):
    """Explicit exclusive authority contract, not a claim about raw Python.

    The owner asserts unmanaged readers/writers, legacy facades, physical updates
    and RNG users are stopped. Cooperating concurrent users must bracket their
    entire native access in coordinated_access, which blocks on this same gate.
    All recipients (including external lists) and the RNG owner are included.
    """
    global _ACTIVE
    if quiescent is not True:
        raise PublicationOwnershipError('publication requires explicit quiescent/coordinated authority')
    if type(encounter) is not Encounter:raise PublicationOwnershipError('native Encounter ownership required')
    world = object.__getattribute__(encounter,'__dict__')['universe']
    lock=_ordered_lock(world)
    with _GATE:
        if _ACTIVE is not None:
            raise PublicationOwnershipError('nested/reentrant publication ownership')
        if _EMERGENCIES:
            raise PublicationOwnershipError('Controlled publication process blocked by rollback integrity emergency')
        if _native_lock(world) is not lock:raise PublicationOwnershipError('schedule lock identity changed')
        with lock:
            lease = _AuthorityLease(encounter, threading.get_ident())
            _ACTIVE = lease
            try: yield lease
            finally:
                _ACTIVE = None


def publication_owned(encounter):
    """Whether the current thread owns the explicit native publication lease."""
    return (_ACTIVE is not None and _ACTIVE.encounter is encounter
            and _ACTIVE.thread == threading.get_ident())


def disarm_landing_options(encounter, weapon_id):
    """Return clear, represented cells within the persisted rolled limit."""
    from weapon import WeaponInstance, native_pending_disarm_landing
    from arena_hex_map import layout_from_encounter_map, HexAddress
    if type(weapon_id) is not str:raise PublicationRejected('native Weapon identity required')
    obj=encounter.universe.get_object_by_id(weapon_id)
    if type(obj) is not WeaponInstance:
        raise PublicationRejected('Disarm landing Weapon is unavailable')
    pending=native_pending_disarm_landing(obj)
    if pending is None:
        raise PublicationRejected('Weapon has no pending post-roll Disarm landing')
    layout=layout_from_encounter_map(encounter.map)
    origin=HexAddress(*pending['origin_cell'])
    if layout is None or not layout.contains(origin):
        raise PublicationRejected('pending Disarm has no authored Arena map')
    occupied={}
    for identity in encounter.being_list:
        being=encounter.get_being(identity)
        if being is not None and being.get_position() is not None:
            cell=layout.cell_at_position(being.get_position())
            if cell is not None:occupied.setdefault(cell,set()).add(identity)
    for other in encounter.universe.object_registry.object_instances.values():
        if other is obj or getattr(other,'parent_container_id',None) is not None:
            continue
        position=other.get_position() if hasattr(other,'get_position') else None
        if position is not None:
            cell=layout.cell_at_position(position)
            if cell is not None:occupied.setdefault(cell,set()).add(other.id)
    def legal_occupancy(cell):
        occupants=occupied.get(cell,set())
        if not occupants:return True
        return (pending['max_landing_hexes']==0 and cell==origin
            and occupants=={pending['owner_id']})
    return tuple(HexAddress(column,row) for column in range(layout.width_columns)
        for row in range(layout.height_rows)
        if (cell:=HexAddress(column,row)) and layout.contains(cell) and legal_occupancy(cell)
        and layout.distance(origin,cell)<=pending['max_landing_hexes'])


def choose_disarm_landing(encounter, weapon_id, column, row):
    """Commit the observed post-roll landing choice without advancing time."""
    from weapon import (WeaponInstance, native_pending_disarm_landing,
        NATIVE_PENDING_DISARM_LANDING_TAG, NATIVE_READY_PREPARATION_TAG)
    from arena_hex_map import layout_from_encounter_map, HexAddress
    from encounter_inspection import DisarmLandingReceipt, inspect_encounter, fingerprint
    if type(weapon_id) is not str or type(column) is not int or type(row) is not int:
        raise PublicationRejected('Disarm landing requires a native Weapon and integer hex address')
    inspected=inspect_encounter(encounter)
    obj=encounter.universe.get_object_by_id(weapon_id)
    if type(obj) is not WeaponInstance:
        raise PublicationRejected('Disarm landing Weapon is unavailable')
    pending=native_pending_disarm_landing(obj)
    if pending is None:
        raise PublicationRejected('Weapon has no pending post-roll Disarm landing')
    action=encounter.universe.get_event_by_id(pending['source_action_id'])
    action_receipt=inspected.action(pending['source_action_id'])
    if (action is None or action_receipt.facts.outcome!='landing_choice_pending'
            or action.actor_id!=pending['actor_id'] or action.target_id!=pending['owner_id']
            or action.disarm_weapon_id!=weapon_id):
        raise PublicationRejected('pending landing no longer matches its committed Disarm Action')
    layout=layout_from_encounter_map(encounter.map)
    address=HexAddress(column,row)
    origin=HexAddress(*pending['origin_cell'])
    if address not in disarm_landing_options(encounter,weapon_id):
        raise PublicationRejected('selected Disarm landing is occupied or outside its rolled distance')
    owner=encounter.get_being(pending['owner_id']); actor=encounter.get_being(pending['actor_id'])
    slots=[] if owner is None else [key for key,value in owner.current.body_parts.items() if value==weapon_id]
    if (owner is None or actor is None or len(slots)!=1 or owner.weapons.count(weapon_id)!=1
            or obj.parent_container_id not in (None,owner.id) or obj.spatial_state is not None):
        raise PublicationRejected('pending Disarm custody changed before the landing choice')
    position=layout.center_position(address,0.0)
    receipt=DisarmLandingReceipt(action.id,weapon_id,owner.id,actor.id,
        encounter.last_processed_boundary,pending['origin_cell'],(column,row),pending['margin'],
        pending['max_landing_hexes'],position.as_tuple())
    from spatial.state import SpatialState
    from being import BeingInstance
    with publication_boundary(encounter,quiescent=True):
        plan=_WritePlan()
        body_parts=dict(owner.current.body_parts);body_parts[slots[0]]=None
        weapons=list(owner.weapons);weapons.remove(weapon_id)
        possessions=list(owner.possessions)
        if weapon_id in possessions:possessions.remove(weapon_id)
        tags=dict(obj.current.tags);tags.pop(NATIVE_PENDING_DISARM_LANDING_TAG,None)
        tags.pop(NATIVE_READY_PREPARATION_TAG,None)
        plan.contents('targets',owner.current.body_parts,body_parts)
        plan.contents('targets',owner.weapons,weapons)
        plan.contents('targets',owner.possessions,possessions)
        plan.contents('targets',obj.current.tags,tags)
        plan.attr('targets',obj,'parent_container_id',None)
        plan.attr('targets',obj,'spatial_state',SpatialState(position))
        # The post-roll choice is an observable no-time event.  Refresh each
        # observer-owned record of this already-visible Object in the same
        # atomic publication as its custody and position change.
        from arena_perception import ArenaPerceptionEvidence, ArenaPerceptionLedger
        for observer_id in encounter.being_list:
            observer=encounter.get_being(observer_id)
            if observer is None:continue
            ledger=object.__getattribute__(observer,'__dict__').get('_arena_perception_ledger')
            if ledger is None:continue
            if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id!=observer_id:
                raise PublicationRejected('Disarm landing observer ledger is missing or misowned')
            prior=ledger._current.get(weapon_id)
            if prior is None:continue
            updated=ArenaPerceptionEvidence(observer_id,weapon_id,prior.category,
                prior.name,prior.type_key,position,'ground',encounter.last_processed_boundary,
                float(encounter.time),owner_id=None,equipment_status=None)
            current=dict(ledger._current);current[weapon_id]=updated
            history = ledger._history
            from native_live_history import AppendOnlyHistory
            if type(history) is AppendOnlyHistory:
                replace_index = history.last_entity_at_boundary(
                    weapon_id, encounter.last_processed_boundary)
            elif type(history) is list:
                replace_index = None
                if history and history[-1].boundary == encounter.last_processed_boundary:
                    for index in range(len(history) - 1, -1, -1):
                        row = history[index]
                        if row.boundary != encounter.last_processed_boundary:
                            break
                        if row.entity_id == weapon_id:
                            replace_index = index
                            break
            else:
                raise UnsupportedEvaluation('unsupported observer history owner')
            if replace_index is None:
                from checkpoint_arena_perception import MAX_HISTORY_ROWS
                if len(history)>=MAX_HISTORY_ROWS:
                    raise PublicationRejected('Disarm landing would exceed the bounded perception history')
            plan.contents('observers',ledger._current,current)
            plan.history_tail('observers', ledger, '_history', updated,
                              replace_index=replace_index)
        plan.append('mark_committed',encounter,'_disarm_landing_receipts',receipt)
        plan.validate_aliases()
        try:
            for phase in PHASES:plan.apply_phase(phase)
            plan.verify()
        except BaseException:
            errors=plan.rollback()
            if errors:
                raise PublicationEmergency('Disarm landing rollback failed')
            raise
    key=id(receipt)
    _DISARM_LANDING_RECEIPTS[key]=(weakref.ref(receipt,
        lambda ref,key=key:_DISARM_LANDING_RECEIPTS.pop(key,None)),
        weakref.ref(encounter),fingerprint(receipt))
    encounter._choice_book._lan_record('disarm-landing', (encounter, plan, receipt))
    import native_history
    native_history.record_committed_disarm_landing(encounter)
    return receipt


def _restore_lan_disarm_landing(encounter, plan, receipt):
    """Undo the no-time write plan if its enclosing joint boundary was refused."""
    with publication_boundary(encounter, quiescent=True):
        if plan.rollback():
            raise PublicationEmergency('Joint Disarm landing rollback failed')
        del _DISARM_LANDING_RECEIPTS[id(receipt)]


@contextmanager
def coordinated_access(world):
    """Bracket ALL native reads/writes by a cooperating external participant.

    This does not retrofit arbitrary Python getters/setters with locking.
    Reentrant access during application is refused, not exposed midway.
    """
    lock=_ordered_lock(world)
    with _GATE:
        if _ACTIVE is not None and (_PUBLISHING or object.__getattribute__(_ACTIVE.encounter,'__dict__')['universe'] is not world):
            raise PublicationOwnershipError('intermediate or cross-world reentrant native access')
        if _EMERGENCIES:raise PublicationOwnershipError('controlled access blocked by rollback integrity emergency')
        if _native_lock(world) is not lock:raise PublicationOwnershipError('schedule lock identity changed')
        with lock:yield


def _owned(encounter, ownership):
    if _EMERGENCIES:raise PublicationOwnershipError('rollback integrity emergency requires out-of-band repair; no controlled recovery')
    if (type(ownership) is not _AuthorityLease or ownership is not _ACTIVE
            or ownership.thread != threading.get_ident() or ownership.encounter is not encounter
            or _PUBLISHING):
        raise PublicationOwnershipError('current same-thread exclusive publication lease required')


def target_interval_history(target):
    return tuple(object.__getattribute__(target,'__dict__').get('_atomic_target_history',()))


def target_effects_from(target, action_id):
    return tuple(row for batch in target_interval_history(target) for row in batch.state.incoming
                 if row.identity.source_action_id == action_id)


def _materialize(value):
    """Native JSON fact/frame data only; no serializers or custom deepcopy."""
    if type(value) is MappingProxyType:return {k:_materialize(v) for k,v in value.items()}
    if type(value) is tuple:return [_materialize(v) for v in value]
    if value is None or type(value) in (str,int,float,bool):return value
    raise UnsupportedEvaluation('non-native mutable fact/frame publication value')


@dataclass
class _AttributeWrite:
    storage: dict
    key: str
    after: object
    existed: bool
    before: object
    before_order: tuple

    def apply(self):dict.__setitem__(self.storage,self.key,self.after)
    def undo(self):
        if self.existed:dict.__setitem__(self.storage,self.key,self.before)
        else:dict.pop(self.storage,self.key,None)
        # A partly failed write may have removed its key. Restore its original
        # insertion position too, retaining other entries until their inverses.
        if tuple(key for key in self.storage if key in self.before_order)!=tuple(key for key in self.before_order if key in self.storage):
            current=dict(self.storage)
            ordered={key:current[key] for key in self.before_order if key in current}
            ordered.update((key,value) for key,value in current.items() if key not in ordered)
            dict.clear(self.storage);dict.update(self.storage,ordered)
    def verify(self):return self.key in self.storage and self.storage[self.key] is self.after


@dataclass
class _ContentsWrite:
    storage: object
    after: object
    before: object

    def _put(self,value):
        if type(self.storage) is dict:dict.clear(self.storage);dict.update(self.storage,value)
        elif type(self.storage) is list:list.__setitem__(self.storage,slice(None),value)
        else:set.clear(self.storage);set.update(self.storage,value)
    def apply(self):self._put(self.after)
    def undo(self):self._put(self.before)
    def verify(self):
        if type(self.storage) is dict:
            return tuple(self.storage)==tuple(self.after) and all(self.storage[key] is value for key,value in self.after.items())
        if type(self.storage) is list:
            return len(self.storage)==len(self.after) and all(a is b for a,b in zip(self.storage,self.after))
        return self.storage==self.after


@dataclass
class _AppendWrite:
    """O(1) reversible append for a committed append-only history list."""
    storage: object
    values: tuple
    before_root: object
    before_revision: int

    def __post_init__(self):
        from native_live_history import immutable_history_value
        self.values = tuple(immutable_history_value(value) for value in self.values)

    def apply(self):
        from native_live_history import AppendOnlyHistory, _APPEND_AUTHORITY
        if (type(self.storage) is not AppendOnlyHistory
                or self.storage.revision != self.before_revision
                or self.storage.dependency_token()[3] != id(self.before_root)):
            raise EvaluationIntegrityError('append-only history changed before publication')
        for value in self.values:
            self.storage._append(value, _APPEND_AUTHORITY)

    def undo(self):
        from native_live_history import _APPEND_AUTHORITY
        if (self.storage.revision == self.before_revision + len(self.values)
                and self.storage[-1] is self.values[-1]):
            self.storage._restore_root(self.before_root, self.before_revision,
                                       _APPEND_AUTHORITY)
        elif (self.storage.revision != self.before_revision
              or self.storage.dependency_token()[3] != id(self.before_root)):
            raise EvaluationIntegrityError('append-only history inverse found an unexpected tail')

    def verify(self):
        return (self.storage.revision == self.before_revision + len(self.values)
                and len(self.storage) > 0 and self.storage[-1] is self.values[-1])


@dataclass
class _HistoryTailWrite:
    """Reversible append or same-boundary suffix correction for observer evidence."""
    storage: object
    operation: str
    value: object
    before_length: int
    before_tail: object
    before_root: object = None
    before_revision: int = 0
    before_index: object = None
    before_checkpoint_list: object = None
    replace_index: int | None = None
    after_root: object = None

    def __post_init__(self):
        if self.operation not in ('append', 'replace'):
            raise ValueError('unsupported history tail operation')
        if type(self.storage) is list:
            if self.operation == 'replace' and not self.storage:
                raise EvaluationIntegrityError('cannot replace an empty observer history')
            if self.operation == 'replace':
                if (type(self.replace_index) is not int
                        or not 0 <= self.replace_index < len(self.storage)):
                    raise EvaluationIntegrityError('observer history replacement index is invalid')
                self.before_tail = self.storage[self.replace_index]
            else:
                self.before_tail = None
        else:
            from native_live_history import AppendOnlyHistory
            if type(self.storage) is not AppendOnlyHistory:
                raise UnsupportedEvaluation('unsupported observer history owner')
            from native_live_history import immutable_history_value
            self.value = immutable_history_value(self.value)
            self.before_revision = self.storage.revision
            self.before_root = object.__getattribute__(self.storage,
                '_AppendOnlyHistory__root')
            self.before_index = object.__getattribute__(self.storage,
                '_AppendOnlyHistory__index')
            self.before_checkpoint_list = object.__getattribute__(self.storage,
                '_AppendOnlyHistory__checkpoint_list')
            self.before_tail = None if self.before_root is None else self.before_root.value
            if self.operation == 'replace' and (self.before_root is None
                    or type(self.replace_index) is not int
                    or not 0 <= self.replace_index < self.before_length):
                raise EvaluationIntegrityError('cannot replace an empty observer history')

    def apply(self):
        if len(self.storage) != self.before_length:
            raise EvaluationIntegrityError('observer history changed before publication')
        if type(self.storage) is list:
            if self.operation == 'append':
                self.storage.append(self.value)
            else:
                if self.storage[self.replace_index] is not self.before_tail:
                    raise EvaluationIntegrityError('observer history tail changed before publication')
                self.storage[self.replace_index] = self.value
            return
        from native_live_history import _APPEND_AUTHORITY
        if (self.storage.revision != self.before_revision
                or object.__getattribute__(self.storage, '_AppendOnlyHistory__root') is not self.before_root):
            raise EvaluationIntegrityError('protected observer history changed before publication')
        if self.operation == 'append':
            self.storage._append(self.value, _APPEND_AUTHORITY)
        else:
            self.storage._replace_at(self.replace_index, self.value, _APPEND_AUTHORITY)
        self.after_root = object.__getattribute__(self.storage,
            '_AppendOnlyHistory__root')

    def undo(self):
        if type(self.storage) is list:
            if self.operation == 'append':
                if len(self.storage) == self.before_length + 1 and self.storage[-1] is self.value:
                    self.storage.pop()
                elif len(self.storage) != self.before_length:
                    raise EvaluationIntegrityError('observer history append inverse found an unexpected tail')
            else:
                if (len(self.storage) != self.before_length
                        or self.storage[self.replace_index] is not self.value):
                    raise EvaluationIntegrityError('observer history replacement inverse found an unexpected tail')
                self.storage[self.replace_index] = self.before_tail
            return
        if self.storage.revision == self.before_revision and object.__getattribute__(
                self.storage, '_AppendOnlyHistory__root') is self.before_root:
            return
        expected_revision = self.before_revision + 1
        current_root = object.__getattribute__(self.storage, '_AppendOnlyHistory__root')
        if (self.storage.revision != expected_revision or current_root is not self.after_root):
            raise EvaluationIntegrityError('protected observer history inverse found an unexpected root')
        from native_live_history import _APPEND_AUTHORITY
        self.storage._restore_replaced_tail(self.before_root, self.before_revision,
            self.before_index, self.before_checkpoint_list, _APPEND_AUTHORITY)

    def verify(self):
        if self.operation == 'append':
            expected_length = self.before_length + 1
        else:
            expected_length = self.before_length
        if len(self.storage) != expected_length:
            return False
        if type(self.storage) is list:
            index = -1 if self.operation == 'append' else self.replace_index
            return self.storage[index] is self.value
        current_root = object.__getattribute__(self.storage,
            '_AppendOnlyHistory__root')
        if (self.storage.revision != self.before_revision + 1
                or current_root is not self.after_root):
            return False
        index = -1 if self.operation == 'append' else self.replace_index
        return self.storage[index] is self.value


@dataclass
class _DictEntryWrite:
    storage: dict
    key: object
    before_present: bool
    before: object
    after_present: bool
    after: object
    prior_order: tuple | None = None

    def apply(self):
        if self.after_present:
            self.storage[self.key] = self.after
        else:
            self.storage.pop(self.key, None)

    def undo(self):
        if self.before_present and not self.after_present and self.prior_order is not None:
            current=dict(self.storage)
            current[self.key]=self.before
            ordered=((key,current[key]) for key in self.prior_order if key in current)
            self.storage.clear();self.storage.update(ordered)
        elif self.before_present:
            self.storage[self.key] = self.before
        else:
            self.storage.pop(self.key, None)

    def verify(self):
        return ((self.key in self.storage) == self.after_present
                and (not self.after_present or self.storage[self.key] is self.after))


@dataclass
class _RNGWrite:
    role: str
    owner: object
    before: tuple
    after: tuple

    def _put(self,state):
        if self.role=='module':_MODULE_SETSTATE(state)
        elif self.role=='native_random':random.Random.setstate(self.owner,state)
        else:object.__getattribute__(self.owner,'__dict__')['state' if self.role=='caller_cursor' else '_rng_state']=state
    def apply(self):self._put(self.after)
    def undo(self):self._put(self.before)
    def verify(self):
        actual = (_MODULE_GETSTATE() if self.role=='module' else random.Random.getstate(self.owner)
            if self.role=='native_random' else object.__getattribute__(self.owner,'__dict__')['state' if self.role=='caller_cursor' else '_rng_state'])
        return actual==self.after


class _WritePlan:
    def __init__(self):
        self.phases={phase:[] for phase in PHASES}
        self.locations={}
        self.journal=[]
        self.adult_realization=None  # Detached until its explicit publication phases.
        self.adult_reproduction_binding=None

    def _add(self,phase,location,operation,chain=False):
        if location in self.locations and not chain:
            raise UnsupportedEvaluation('aliased/duplicate authoritative write location')
        self.locations[location]=operation;self.phases[phase].append(operation)

    def attr(self,phase,obj,key,value,*,chain=False):
        data=object.__getattribute__(obj,'__dict__')
        if type(data) is not dict:raise UnsupportedEvaluation('unsupported attribute storage')
        location=('attribute',id(data),key)
        prior=self.locations.get(location)
        self._add(phase,location,_AttributeWrite(data,key,value,True if prior is not None else key in data,
            prior.after if prior is not None else data.get(key),tuple(data)),chain=chain)

    def contents(self,phase,storage,value,*,chain=False):
        kind=type(storage)
        if kind not in (dict,list,set):raise UnsupportedEvaluation('unsupported retained container')
        after=kind(value);before=kind(storage)
        location=('contents',id(storage));prior=self.locations.get(location)
        self._add(phase,location,_ContentsWrite(storage,after,kind(prior.after) if prior is not None else before),chain=chain)

    def dict_entry(self,phase,storage,key,value,*,delete=False):
        if type(storage) is not dict:raise UnsupportedEvaluation('unsupported native index storage')
        location=('dict_entry',id(storage),key)
        prior=self.locations.get(location)
        before_present=(key in storage) if prior is None else prior.after_present
        before=storage.get(key) if prior is None else prior.after
        self._add(phase,location,_DictEntryWrite(storage,key,before_present,before,
            not delete,value,tuple(storage) if delete and prior is None and key in storage else None),
            chain=prior is not None)

    def append(self,phase,obj,key,value):
        return self.append_many(phase,obj,key,(value,))

    def history_tail(self, phase, obj, key, value, *, replace_index=None):
        """Stage one observer-history append or same-boundary indexed correction."""
        data = object.__getattribute__(obj, '__dict__')
        if type(data) is not dict or key not in data:
            raise UnsupportedEvaluation('observer history owner is unavailable')
        storage = data[key]
        from native_live_history import AppendOnlyHistory
        if type(storage) not in (list, AppendOnlyHistory):
            raise UnsupportedEvaluation('unsupported observer history owner')
        location = ('contents', id(storage))
        replacing = replace_index is not None
        operation = _HistoryTailWrite(storage, 'replace' if replacing else 'append',
                                      value, len(storage), None,
                                      replace_index=replace_index)
        self._add(phase, location, operation)
        return storage

    def append_many(self,phase,obj,key,values):
        data=object.__getattribute__(obj,'__dict__')
        values=tuple(values)
        if not values:return data.get(key)
        from native_live_history import AppendOnlyHistory
        if key not in data:
            storage=AppendOnlyHistory(values);self.attr(phase,obj,key,storage)
        else:
            if type(data[key]) is list:
                self.contents(phase, data[key], data[key] + list(values))
                return data[key]
            if type(data[key]) is not AppendOnlyHistory:raise UnsupportedEvaluation('unsupported native history storage')
            storage=data[key]
            location=('contents',id(storage))
            root=object.__getattribute__(storage,'_AppendOnlyHistory__root')
            existing=self.locations.get(location)
            if existing is not None:
                if not isinstance(existing, _AppendWrite):
                    raise UnsupportedEvaluation('aliased/duplicate authoritative append location')
                existing.values += tuple(__import__('native_live_history').immutable_history_value(v)
                                         for v in values)
            else:
                self._add(phase,location,_AppendWrite(storage,values,root,storage.revision))
        return storage

    def validate_aliases(self):
        full={loc[1] for loc in self.locations if loc[0]=='contents'}
        if any(loc[0]=='attribute' and loc[1] in full for loc in self.locations):
            raise UnsupportedEvaluation('overlapping attribute/container write plan')

    def apply_phase(self,phase):
        for operation in self.phases[phase]:
            # Journal first: even an operation failing partway must be undone.
            self.journal.append(operation);operation.apply()

    def verify(self, *, skip_phase=None):
        skipped={id(op) for op in self.phases.get(skip_phase,())}
        if not all(operation.verify() for operation in (*self.locations.values(),*self.phases['rng']) if id(operation) not in skipped):
            raise EvaluationIntegrityError('post-application write-plan consistency failure')

    def rollback(self,fail_at=None):
        errors=[]
        for index,operation in enumerate(reversed(self.journal)):
            try:
                if fail_at==index:raise RuntimeError('injected inverse-journal failure')
                operation.undo()
            except BaseException as exc:errors.append(f'{type(exc).__name__}: {exc}')
        return errors


def _frame(snapshot):
    """Rebuild only native frame values from the already frozen common reads."""
    frame=object.__new__(FrozenFatigueFrame)
    frame._views=MappingProxyType({key:FrozenFatigueView(key,**dict(value)) for key,value in snapshot.fatigue.items()})
    profiles={}
    for key,modes in snapshot.physiology.items():
        profiles[key]=MappingProxyType({mode:ResolvedPhysiology(Profile(**dict(row['profile'])),
            row['identifier'],tuple(row['lineage']),row['version_hash'],row['mode']) for mode,row in modes.items()})
    frame._profiles=MappingProxyType(profiles)
    return frame


def _resolve_metadata(encounter,metadata):
    result={}
    for key,value in metadata.items():
        if type(value) is AuthorityReference:
            if value.role!='encounter' or value.identity!=id(encounter) or value.key!=encounter.id:
                raise PublicationRejected('unresolved metadata authority reference')
            value=encounter
        result[key]=value
    return result


def _recipient_handles(encounter,candidate):
    handles={}
    sources=[encounter.universe.event_history[aid] for aid in candidate.pre_action_snapshot.actions if aid in encounter.universe.event_history]
    sources += [m.action for r in encounter._choice_book._live_choices.values() for m in r.members]
    for action in sources:
        data=object.__getattribute__(action,'__dict__')
        if data.get('ledger') is not None:handles[('in_world_belief_ledger',id(data['ledger']))]=data['ledger']
        if data.get('received_accounts') is not None:handles[('in_world_received_accounts',id(data['received_accounts']))]=data['received_accounts']
        if data.get('location_ledger') is not None:handles[('observer_location_evidence',id(data['location_ledger']))]=data['location_ledger']
        if data.get('object_ledger') is not None:handles[('observer_object_evidence',id(data['object_ledger']))]=data['object_ledger']
    return {identity:handles[(identity.role,identity.object_identity)] for identity in candidate.supported_candidate.recipients}


def _preserve_known(existing,projected):
    if type(existing) is not dict or not set(existing).issubset(projected):
        raise UnsupportedEvaluation('native acquisition cannot remove existing recipient records')
    result={}
    for key,value in projected.items():
        if key in existing:
            if existing[key]!=value:raise UnsupportedEvaluation('unsupported replacement of established recipient record')
            value=existing[key]
        result[key]=value
    return result


def _append_projection(existing,projected):
    if type(existing) is not list or tuple(existing)!=tuple(projected[:len(existing)]):
        raise UnsupportedEvaluation('native recipient history must retain its existing prefix')
    return list(existing)+list(projected[len(existing):])


def _make_plan(encounter,candidate,rng_owner):
    """All inverse values and final values exist before the first write."""
    from being import BeingInstance
    plan=_WritePlan();world=encounter.universe;book=encounter._choice_book
    objects=world.object_registry.object_instances;changes=candidate.proposed_authoritative_changes
    supported=candidate.supported_candidate;queues=changes['queues'];snapshot=candidate.pre_action_snapshot
    released_projectile_spatial_states={}
    if candidate.adult_member_candidate is not None:
        from group_member_realization import (
            _construct_detached_adult, validate_adult_member_candidate,
        )
        operation=candidate.adult_member_candidate
        group=world.get_object_by_id(operation.request.group_id)
        try:
            validate_adult_member_candidate(encounter,group,operation)
            being,proposed_member=_construct_detached_adult(operation,encounter,group)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            raise PublicationRejected('adult-member candidate failed publisher preflight') from exc
        slot=(operation.request.household,'adults',operation.request.index)
        member=group._members.get(slot)
        if member is None:member=proposed_member
        elif member!=proposed_member:raise PublicationRejected('GroupMember identity/placement mismatch')
        if (being.id in objects or being.id in encounter.being_list
                or being.id in encounter.non_being_object_list):
            raise PublicationRejected('adult-member identity collision before publication')
        plan.adult_realization=(operation,group,being,member,slot)
        if operation.request.reproductive_person_id is not None:
            from reproduction_being_bridge import (
                _NativeBeingBindingRecord, _definition_signature,
            )
            reproduction=world._reproduction_group_registry
            if (operation.reproduction_registry_identity!=id(reproduction)
                    or operation.reproduction_registry_revision!=reproduction._revision
                    or operation.reproduction_group_id
                    != reproduction._canonical_group_id_unlocked(
                        reproduction._group_id_by_offspring.get(operation.member_id, ''))):
                raise PublicationRejected('ReproductionGroup binding dependencies changed')
            definition_signature=_definition_signature(being.original)
            normalized=(being.id,being.name,definition_signature)
            request_key=operation.request.reproduction_request_key
            if (operation.member_id not in reproduction._person_id_reservations
                    or reproduction._group_id_by_offspring.get(operation.member_id) is None
                    or operation.member_id in reproduction._native_beings_by_person_id
                    or request_key in reproduction._native_being_requests
                    or request_key in reproduction._requests
                    or request_key in reproduction._generation_requests
                    or request_key in reproduction._progressive_requests):
                raise PublicationRejected('explicit offspring binding is no longer available')
            binding_record=_NativeBeingBindingRecord(
                request_key,operation.member_id,normalized,being)
            plan.adult_reproduction_binding=(reproduction,binding_record)
    events, _, _ = _current_event_dependencies(encounter, book._live_choices,
                                                book._live_registered)
    for record in book._live_choices.values():
        for member in record.members:
            if member.action.id in changes['action_metadata']:
                events[member.action.id] = member.action
    for key,pos in changes['positions'].items():
        if pos is not None and objects[key].spatial_state.position!=pos:
            plan.attr('movement',objects[key].spatial_state,'position',pos)
    for key,velocity in changes['velocities'].items():
        target=objects.get(key)
        if (target is None or target.spatial_state is None
                or type(velocity) is not tuple or len(velocity)!=3
                or any(type(value) not in (int,float)
                       or not math.isfinite(value) for value in velocity)):
            raise PublicationRejected('Rope capture velocity target or value is invalid')
        plan.attr('movement',target.spatial_state,'velocity_m_s',velocity)
    coupling_key='universe.native_bull_rush_coupling'
    for identity in changes['bull_rush_terminations']:
        being=objects.get(identity)
        if type(being) is not BeingInstance or being.spatial_state is None:
            raise PublicationRejected('immovable Bull Rush obstruction participant changed')
        tags=dict(being.current.tags)
        if type(tags.get(coupling_key)) is not dict:
            raise PublicationRejected('immovable Bull Rush obstruction lost its coupling state')
        tags.pop(coupling_key,None)
        plan.contents('movement',being.current.tags,tags)
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is PositionEffect:
            source=events.get(effect.source_action_id)
            target=objects.get(effect.target_id)
            if (source is None or source.event_type!='overrun'
                    or source.actor_id not in encounter.being_list
                    or effect.target_id not in encounter.being_list
                    or type(target) is not BeingInstance or target.spatial_state is None):
                raise PublicationRejected('Charge-Overrun position target or source changed before publication')
            plan.attr('movement',target.spatial_state,'position',
                CartesianPosition(*effect.position),chain=True)
            continue
        if type(effect) is PullMotionEffect:
            source = events.get(effect.source_action_id)
            target = objects.get(effect.target_id)
            if (source is None or source.event_type != 'pull'
                    or source.target_id != effect.target_id
                    or type(target) not in (BeingInstance, ObjectInstance, WeaponInstance, ArmorInstance)
                    or target.spatial_state is None
                    or (type(target) is not BeingInstance
                        and target.parent_container_id is not None)):
                raise PublicationRejected('Pull motion target or source changed before publication')
            plan.attr('movement', target.spatial_state, 'velocity_m_s',
                tuple(effect.velocity_m_s), chain=True)
            for identity, velocity in effect.coupled_velocities:
                member = objects.get(identity)
                if (type(member) is not BeingInstance or identity not in encounter.being_list
                        or member.spatial_state is None):
                    raise PublicationRejected('coupled Pull member changed before publication')
                plan.attr('movement', member.spatial_state, 'velocity_m_s',
                    tuple(velocity), chain=True)
            continue
        if type(effect) is BullRushMotionEffect:
            source = events.get(effect.source_action_id)
            attacker = objects.get(effect.attacker_id)
            defender = objects.get(effect.target_id)
            if (source is None or source.event_type != 'bull rush'
                    or source.actor_id != effect.attacker_id
                    or source.target_id != effect.target_id
                    or type(attacker) is not BeingInstance or type(defender) is not BeingInstance
                    or attacker.spatial_state is None or defender.spatial_state is None):
                raise PublicationRejected('Bull Rush momentum participants or successful initial contact changed')
            tag='universe.native_bull_rush_coupling'
            prior=attacker.current.tags.get(tag,{})
            members=prior.get('participant_ids',())
            if (type(members) is not tuple or attacker.id not in members
                    or defender.id in members):
                members=(attacker.id,)
            members=tuple(sorted((*members,defender.id)))
            axis=effect.axis
            for identity in members:
                being=objects.get(identity)
                if type(being) is not BeingInstance or being.spatial_state is None:
                    raise PublicationRejected('Bull Rush coupled participant changed before publication')
                before=tuple(being.spatial_state.velocity_m_s)
                axial=sum(value*direction for value,direction in zip(before,axis))
                velocity=tuple(value+direction*(effect.common_axial_velocity_m_s-axial)
                    for value,direction in zip(before,axis))
                if identity==attacker.id:velocity=tuple(effect.attacker_velocity_m_s)
                elif identity==defender.id:velocity=tuple(effect.defender_velocity_m_s)
                plan.attr('movement',being.spatial_state,'velocity_m_s',velocity,chain=True)
            for identity in members:
                being=objects[identity]
                tags=dict(being.current.tags)
                tags[tag]={
                    'counterpart_id': (defender.id if identity==attacker.id else
                        attacker.id if identity==defender.id and len(members)==2 else None),
                    'participant_ids': members,
                    'source_action_id': effect.source_action_id}
                plan.contents('targets',being.current.tags,tags)
            continue
        if type(effect) is BullRushTerminationEffect:
            source=events.get(effect.source_action_id)
            attacker=objects.get(effect.attacker_id)
            defender=objects.get(effect.target_id)
            tag='universe.native_bull_rush_coupling'
            tag_data=attacker.current.tags.get(tag,{}) if type(attacker) is BeingInstance else {}
            members=tag_data.get('participant_ids',(effect.attacker_id,effect.target_id))
            if (source is None or source.event_type!='bull rush'
                    or source.actor_id!=effect.attacker_id or source.target_id!=effect.target_id
                    or type(attacker) is not BeingInstance or type(defender) is not BeingInstance
                    or type(members) is not tuple or attacker.id not in members
                    or any(identity not in objects or type(objects[identity]) is not BeingInstance
                           or objects[identity].current.tags.get(tag,{}).get('participant_ids')!=members
                           for identity in members)):
                raise PublicationRejected('Bull Rush coupling termination no longer matches its participant group')
            for identity in members:
                being=objects[identity]
                tags=dict(being.current.tags);tags.pop(tag,None)
                plan.contents('targets',being.current.tags,tags)
            continue
        if type(effect) is InSituPositionEffect:
            source=events.get(effect.source_action_id)
            target=objects.get(effect.target_id)
            expected='change facing' if effect.kind=='facing' else 'change posture'
            if (source is None or source.event_type!=expected
                    or source.actor_id!=effect.target_id
                    or effect.target_id not in encounter.being_list
                    or type(target) is not BeingInstance or target.spatial_state is None):
                raise PublicationRejected('in-situ position target or source changed before publication')
            if effect.kind=='facing':
                plan.attr('targets',target,'hex_facing',effect.value,chain=True)
            else:
                plan.attr('targets',target,'_posture',effect.value,chain=True)
            continue
        if type(effect) is GrappleStateEffect and effect.kind == 'posture':
            being=objects.get(effect.target_id)
            if type(being) is not BeingInstance or effect.operation != 'set' or effect.position not in ('lying','kneeling'):
                raise PublicationRejected('native posture effect is unsupported or not a participating Being')
            plan.attr('targets',being,'_posture','lying')
    for key,facing in changes['facings'].items():
        if key not in encounter.being_list or type(objects.get(key)) is not BeingInstance:
            raise PublicationRejected('facing update recipient is not a participating Being')
        from hex_facing import validate_facing
        try:
            validate_facing(facing)
        except ValueError as exc:
            raise PublicationRejected('facing update is outside the native twelve-way encoding') from exc
        if objects[key].hex_facing != facing:
            plan.attr('movement',objects[key],'hex_facing',facing)
    for update in candidate.projectile_updates:
        obj=objects.get(update.object_id)
        if (obj is None or type(update.prior_flight) is not ProjectileFlight
                or object.__getattribute__(obj,'__dict__').get('_projectile_flight') is not update.prior_flight
                or type(update.next_flight) is not ProjectileFlight
                or type(update.state) is not ProjectileBoundaryState):
            raise PublicationRejected('projectile flight dependency changed')
        plan.attr('movement',obj,'_projectile_flight',update.next_flight)
        plan.append('movement',obj,'_atomic_projectile_history',update.state)
    repeating_magazine_depletions={}
    crossbow_load_depletions={}
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not ProjectileReleaseEffect:continue
        obj=objects.get(effect.target_id);source=events.get(effect.source_action_id)
        if (obj is None or type(obj) not in (ObjectInstance,WeaponInstance) or source is None
                or object.__getattribute__(obj,'__dict__').get('_projectile_flight') is not None
                or (obj.spatial_state is not None and obj.get_position() is None)):
            raise PublicationRejected('projectile release target is unavailable or already in flight')
        actor=objects.get(source.actor_id)
        crossbow_owned = False
        siege_payload = False
        if source.event_type == 'shoot':
            from weapon import (native_crossbow_load, native_repeating_crossbow_magazine)
            from archery_catalog import siege_engine_profile_for
            launcher = objects.get(getattr(source, 'launcher_id', None))
            siege_profile = (None if type(launcher) is not WeaponInstance else
                siege_engine_profile_for(launcher.current.obj_type))
            siege_payload = (siege_profile is not None
                and type(obj) is ObjectInstance
                and source.instrument_id == effect.target_id
                and obj.parent_container_id == launcher.id
                and launcher.parent_container_id is None
                and launcher.get_position() is not None)
            loaded = (None if type(launcher) is not WeaponInstance
                      else native_crossbow_load(launcher))
            magazine = (None if type(launcher) is not WeaponInstance
                        else native_repeating_crossbow_magazine(launcher))
            crossbow_owned = (type(launcher) is WeaponInstance
                and launcher.id in getattr(actor, 'possessions', ())
                and obj.parent_container_id == launcher.id
                and ((loaded is not None and loaded['ammunition_id'] == effect.target_id)
                    or (magazine is not None and magazine['ammunition_ids']
                        and magazine['ammunition_ids'][0] == effect.target_id)))
        if (actor is None or (effect.target_id not in actor.possessions
                and not (type(obj) is WeaponInstance and effect.target_id in actor.weapons
                    and effect.target_id in actor.current.body_parts.values())
                and not crossbow_owned and not siege_payload)):
            raise PublicationRejected('projectile release no longer owns its Object')
        if source.event_type == 'shoot':
            from archery_catalog import profile_for
            from activities import ShootAction
            from weapon import (NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG,
                                native_repeating_crossbow_magazine,
                                native_crossbow_load)
            launcher=objects.get(getattr(source,'launcher_id',None))
            profile=(None if type(launcher) is not WeaponInstance else
                     profile_for(launcher.current.obj_type))
            if profile is not None and profile.mechanism == 'six-bolt-magazine':
                magazine=(None if type(launcher) is not WeaponInstance else
                          native_repeating_crossbow_magazine(launcher))
                if (type(source) is not ShootAction or magazine is None
                        or not magazine['ammunition_ids']
                        or magazine['ammunition_ids'][0] != effect.target_id
                        or source.instrument_id != effect.target_id
                        or launcher.id in repeating_magazine_depletions):
                    raise PublicationRejected('repeating crossbow release does not consume the next loaded missile exactly once')
                repeating_magazine_depletions[launcher.id]=(launcher,magazine,
                    magazine['ammunition_ids'][1:])
            elif profile is not None and profile.mechanism in (
                    'manual-spanning', 'mechanical-spanning'):
                loaded = None if type(launcher) is not WeaponInstance else native_crossbow_load(launcher)
                if (type(source) is not ShootAction or loaded is None
                        or loaded['ammunition_id'] != effect.target_id
                        or source.instrument_id != effect.target_id
                        or launcher.id in crossbow_load_depletions):
                    raise PublicationRejected('crossbow release does not consume its exact loaded bolt once')
                crossbow_load_depletions[launcher.id] = launcher
        if effect.target_id in actor.possessions:
            plan.contents('targets',actor.possessions,
                [key for key in actor.possessions if key!=effect.target_id])
        held_hands=[hand for hand,value in actor.current.body_parts.items()
            if hand in ('left hand','right hand') and value==effect.target_id]
        if type(obj) is WeaponInstance:
            if effect.target_id not in actor.weapons or len(held_hands)!=1:
                raise PublicationRejected('thrown weapon custody or hand changed before release')
            weapons=list(actor.weapons);weapons.remove(effect.target_id)
            plan.contents('targets',actor.weapons,weapons)
        if held_hands:
            parts=dict(actor.current.body_parts)
            for hand in held_hands: parts[hand]=None
            plan.contents('targets',actor.current.body_parts,parts)
        if obj.parent_container_id is not None:
            plan.attr('targets',obj,'parent_container_id',None)
        identity=(row.identity.encounter_id,row.identity.boundary,row.identity.source_action_id,
                  row.identity.channel,row.identity.slot)
        release_position=CartesianPosition(*effect.release_position)
        landing_position=CartesianPosition(*effect.landing_position)
        from spatial.state import SpatialState
        release_spatial_state=(obj.spatial_state if obj.spatial_state is not None
            else SpatialState(release_position))
        # SpatialState's ordinary constructor stores presentation precision.
        # Projectile trajectory state is the reviewed full-precision exception.
        if obj.spatial_state is None:
            object.__setattr__(release_spatial_state,'position',release_position)
        released_projectile_spatial_states[obj.id]=release_spatial_state
        flight=ProjectileFlight(effect.source_action_id,effect.release_time,effect.impact_time,
            release_position,landing_position,effect.velocity_m_s,
            effect.landing_elevation_m,identity,target_id=effect.intended_target_id,
            attack_bonus=effect.attack_bonus,range_dc_adjustment=effect.range_dc_adjustment,
            source_moving=effect.source_moving,attacker_id=effect.attacker_id,
            extra_damage=effect.extra_damage,damage_potential=effect.damage_potential,
            damage_penetration=effect.damage_penetration,
            coup_de_grace=effect.coup_de_grace,is_missile=effect.is_missile,
            aim_arrival_time=effect.impact_time if effect.is_missile else None,
            aim_mode=effect.aim_mode, aim_position=effect.aim_position,
            release_aim_position=effect.release_aim_position,
            aim_radius_m=effect.aim_radius_m,
            accuracy_total=effect.accuracy_total, accuracy_dc=effect.accuracy_dc,
            accuracy_success=effect.accuracy_success,
            accuracy_outcome=effect.accuracy_outcome,
            failure_margin=effect.failure_margin,
            aim_miss_direction=effect.miss_direction,
            prediction_samples=effect.prediction_samples,
            prediction_velocity=effect.prediction_velocity,
            prediction_acceleration=effect.prediction_acceleration,
            prediction_uncertainty_m=effect.prediction_uncertainty_m,
            aim_feature_id=effect.aim_feature_id,
            accuracy_model=effect.accuracy_model,
            dispersion_sigma_degrees=effect.dispersion_sigma_degrees,
            dispersion_angle_degrees=effect.dispersion_angle_degrees,
            dispersion_heading_degrees=effect.dispersion_heading_degrees,
            underdraw_fraction=effect.underdraw_fraction,
            dispersion_quantile_d100=effect.dispersion_quantile_d100,
            underdraw_quantile_d100=effect.underdraw_quantile_d100,
            sampled_launch_energy_j=effect.sampled_launch_energy_j,
            energy_quantile_d100=effect.energy_quantile_d100)
        state=ProjectileBoundaryState(effect.source_action_id,candidate.boundary,
            release_position,'in_flight',effect.impact_time,identity)
        if obj.spatial_state is None:
            plan.attr('targets',obj,'spatial_state',release_spatial_state)
        else:
            plan.attr('targets',obj.spatial_state,'position',release_position,chain=True)
        plan.attr('targets',obj,'_projectile_flight',flight)
        plan.append('targets',obj,'_atomic_projectile_history',state)
    from weapon import NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG
    repeating_magazine_depletion_tag_updates = {}
    for launcher,magazine,remaining in repeating_magazine_depletions.values():
        tags=dict(launcher.current.tags)
        tags[NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG]={
            **magazine,'ammunition_ids':tuple(remaining)}
        repeating_magazine_depletion_tag_updates[launcher.id]=(launcher,tags)
    from weapon import NATIVE_CROSSBOW_LOAD_TAG
    for launcher in crossbow_load_depletions.values():
        # The launcher tag write is combined with readiness changes below.
        pass
    pickup_additions={}
    pickup_hand_assignments={}
    pickup_weapon_additions={}
    pickup_objects=[]
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not PickupEffect:continue
        source=events.get(effect.source_action_id)
        actor=objects.get(effect.target_id)
        obj=objects.get(effect.object_id)
        if (source is None or source.actor_id!=effect.target_id
                or type(actor) is not BeingInstance
                or type(obj) not in (ObjectInstance,WeaponInstance,ArmorInstance)
                or effect.object_id!=source.target_id
                or obj.parent_container_id is not None or obj.spatial_state is None
                or type(actor.possessions) is not list
                or type(actor.current.body_parts) is not dict
                or len(effect.hands) not in (1, 2)
                or any(hand not in actor.current.body_parts
                       or actor.current.body_parts[hand] is not None
                       for hand in effect.hands)
                or effect.object_id in actor.possessions
                or any(effect.object_id in tuple(getattr(other,name,()) or ())
                       for key,other in objects.items() if type(other) is BeingInstance
                       for name in ('possessions','weapons','body_parts','armor'))):
            raise PublicationRejected('Pick up target custody changed before atomic publication')
        pickup_additions.setdefault(actor.id,[]).append(effect.object_id)
        for hand in effect.hands:
            if (actor.id, hand) in pickup_hand_assignments:
                raise PublicationRejected('simultaneous Pick up claims one hand twice')
            pickup_hand_assignments[(actor.id, hand)] = effect.object_id
        if type(obj) is WeaponInstance:
            pickup_weapon_additions.setdefault(actor.id, []).append(effect.object_id)
        pickup_objects.append((actor,obj,effect.object_id))
    for actor_id,ids in pickup_additions.items():
        actor=objects[actor_id]
        plan.contents('targets',actor.possessions,actor.possessions+ids)
        body_parts=dict(actor.current.body_parts)
        for (owner_id, hand), object_id in pickup_hand_assignments.items():
            if owner_id == actor_id:
                body_parts[hand] = object_id
        plan.contents('targets',actor.current.body_parts,body_parts)
        weapons=pickup_weapon_additions.get(actor_id, ())
        if weapons:
            plan.contents('targets',actor.weapons,actor.weapons+list(weapons))
    for actor,obj,object_id in pickup_objects:
        plan.attr('targets',obj,'parent_container_id',actor.id)
        plan.attr('targets',obj,'spatial_state',None)
        from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG, native_tower_shield_plant
        if native_tower_shield_plant(obj) is not None:
            tags=dict(obj.current.tags)
            tags.pop(NATIVE_TOWER_SHIELD_PLANT_TAG, None)
            plan.contents('targets',obj.current.tags,tags)
            plan.attr('targets',obj,'geometry',None)
            plan.attr('targets',obj,'visual_occlusion',None)
    ready_weapons=[]
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not ReadyWeaponEffect:continue
        from weapon import NATIVE_DRAW_LOCATION_TAG, native_weapon_draw_location
        source=events.get(effect.source_action_id)
        actor=objects.get(effect.target_id)
        obj=objects.get(effect.object_id)
        if (source is None or source.actor_id!=effect.target_id
                or source.target_id!=effect.object_id
                or type(actor) is not BeingInstance or type(obj) is not WeaponInstance
                or effect.hand not in ('left hand','right hand')
                or type(actor.current.body_parts) is not dict
                or effect.hand not in actor.current.body_parts
                or actor.current.body_parts[effect.hand] is not None
                or effect.object_id not in actor.possessions
                or actor.possessions.count(effect.object_id)!=1
                or effect.object_id in actor.weapons
                or obj.parent_container_id!=actor.id or obj.spatial_state is not None
                or native_weapon_draw_location(obj) is None
                or native_weapon_draw_location(obj).get('owner_id')!=actor.id
                or any(effect.object_id in tuple(getattr(other,name,()) or ())
                       for key,other in objects.items() if type(other) is BeingInstance
                       and other is not actor for name in ('possessions','weapons','body_parts','armor'))
                or effect.object_id in tuple(actor.current.body_parts.values())):
            raise PublicationRejected('Ready weapon identity, custody, or hand changed before atomic publication')
        ready_weapons.append((actor,obj,effect.object_id,effect.hand))
    for actor,obj,object_id,hand in ready_weapons:
        plan.contents('targets',actor.weapons,actor.weapons+[object_id])
        updated=dict(actor.current.body_parts)
        updated[hand]=object_id
        plan.contents('targets',actor.current.body_parts,updated)
        updated_tags=dict(obj.current.tags)
        updated_tags.pop(NATIVE_DRAW_LOCATION_TAG, None)
        plan.contents('targets',obj.current.tags,updated_tags)
    shield_transitions=[]
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not ShieldEquipmentEffect:continue
        source=events.get(effect.source_action_id)
        actor=objects.get(effect.target_id)
        obj=objects.get(effect.object_id)
        if (source is None or source.actor_id!=effect.target_id
                or source.target_id!=effect.object_id
                or type(actor) is not BeingInstance or type(obj) is not WeaponInstance
                or effect.operation not in ('don','remove','plant','orient')):
            raise PublicationRejected('Shield transition identity changed before publication')
        category=set(world.library.weapon_dictionary.get_objects_in_category('Shields'))
        if obj.current.obj_type not in category:
            raise PublicationRejected('Shield transition target is not a configured shield')
        if effect.operation in ('plant','orient'):
            from hex_facing import validate_facing
            from spatial.geometry import OrientedPanel
            from spatial.occlusion import VisualOcclusion
            from spatial.state import SpatialState
            from weapon import (NATIVE_TOWER_SHIELD_PLANT_TAG,
                                native_tower_shield_plant)
            if ('tower' not in obj.current.obj_type.casefold()
                    or source.end_time-source.start_time != 2
                    or source.operation != effect.operation
                    or source.hand is not None or source.facing != effect.facing
                    or type(effect.facing) is not int
                    or type(source.reference_facing) is not int
                    or not 0 <= source.reference_facing < 12
                    or (effect.facing-source.reference_facing) % 12 not in (0,1,11)):
                raise PublicationRejected('Tower shield action no longer matches its two-second forward-facing rule')
            validate_facing(effect.facing)
            if effect.operation == 'plant':
                if (effect.position is None or actor.get_position() is None
                        or tuple(actor.get_position().as_tuple()) != tuple(effect.position)
                        or effect.object_id not in actor.possessions
                        or actor.possessions.count(effect.object_id)!=1
                        or obj.parent_container_id!=actor.id or obj.spatial_state is not None
                        or effect.object_id in actor.weapons
                        or effect.object_id in actor.current.body_parts.values()
                        or obj.geometry is not None or obj.visual_occlusion is not None
                        or native_tower_shield_plant(obj) is not None):
                    raise PublicationRejected('Tower shield planting custody or position changed before publication')
            else:
                record=native_tower_shield_plant(obj)
                if (record is None or record['owner_id']!=actor.id
                        or effect.object_id in actor.possessions
                        or obj.spatial_state is None
                        or type(obj.geometry) is not OrientedPanel
                        or obj.geometry.facing!=record['facing']
                        or effect.position is not None):
                    raise PublicationRejected('Tower shield reorientation no longer matches its planted state')
            shield_transitions.append((actor,obj,effect))
            continue
        if (effect.hand not in ('left hand','right hand')
                or effect.facing is not None or effect.position is not None
                or effect.object_id not in actor.possessions
                or obj.parent_container_id!=actor.id or obj.spatial_state is not None):
            raise PublicationRejected('Shield transition identity or carried custody changed before publication')
        if effect.operation=='don':
            if (actor.current.body_parts.get(effect.hand) is not None
                    or effect.object_id in actor.weapons
                    or effect.object_id in actor.current.body_parts.values()):
                raise PublicationRejected('Don Shield hand/Object eligibility changed before publication')
        elif (actor.current.body_parts.get(effect.hand)!=effect.object_id
                or actor.weapons.count(effect.object_id)!=1):
            raise PublicationRejected('Remove Shield hand/Object eligibility changed before publication')
        shield_transitions.append((actor,obj,effect))
    for actor,obj,effect in shield_transitions:
        if effect.operation == 'plant':
            from spatial.geometry import OrientedPanel
            from spatial.occlusion import VisualOcclusion
            from spatial.state import SpatialState
            from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG
            position=CartesianPosition(*effect.position)
            plan.contents('targets',actor.possessions,
                [identity for identity in actor.possessions if identity!=effect.object_id])
            plan.attr('targets',obj,'parent_container_id',None)
            plan.attr('targets',obj,'spatial_state',SpatialState(position))
            plan.attr('targets',obj,'geometry',OrientedPanel(.76,1.52,effect.facing))
            plan.attr('targets',obj,'visual_occlusion',VisualOcclusion(1.0))
            tags=dict(obj.current.tags)
            tags[NATIVE_TOWER_SHIELD_PLANT_TAG]={'version':1,
                'owner_id':actor.id,'facing':effect.facing}
            plan.contents('targets',obj.current.tags,tags)
            continue
        if effect.operation == 'orient':
            from spatial.geometry import OrientedPanel
            from weapon import NATIVE_TOWER_SHIELD_PLANT_TAG, native_tower_shield_plant
            current=native_tower_shield_plant(obj)
            plan.attr('targets',obj,'geometry',OrientedPanel(
                obj.geometry.width_m,obj.geometry.height_m,effect.facing))
            tags=dict(obj.current.tags)
            tags[NATIVE_TOWER_SHIELD_PLANT_TAG]={**current,'facing':effect.facing}
            plan.contents('targets',obj.current.tags,tags)
            continue
        body=dict(actor.current.body_parts)
        if effect.operation=='don':
            plan.contents('targets',actor.weapons,actor.weapons+[effect.object_id])
            body[effect.hand]=effect.object_id
        else:
            weapons=list(actor.weapons);weapons.remove(effect.object_id)
            plan.contents('targets',actor.weapons,weapons)
            body[effect.hand]=None
        plan.contents('targets',actor.current.body_parts,body)
    from weapon import (NATIVE_READY_PREPARATION_TAG, NATIVE_CROSSBOW_LOAD_TAG,
                        native_ready_preparation, native_crossbow_load)
    ready_preparations=[]
    crossbow_load_updates=[]
    repeating_magazine_updates=[]
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not ReadyPreparationEffect:continue
        source=events.get(effect.source_action_id)
        actor=objects.get(effect.target_id)
        obj=objects.get(effect.object_id)
        if effect.motion == 'reload':
            from archery_catalog import profile_for
            from activities import ReadyPreparationAction
            from weapon import native_repeating_crossbow_magazine
            profile = None if type(obj) is not WeaponInstance else profile_for(obj.current.obj_type)
            magazine = (None if type(obj) is not WeaponInstance
                        else native_repeating_crossbow_magazine(obj))
            ammunition_ids = (None if type(source) is not ReadyPreparationAction
                              else tuple(getattr(source, 'ammunition_ids', ())))
            if (source is None or source.event_type != 'ready object'
                    or source.actor_id != effect.target_id or source.target_id != effect.object_id
                    or getattr(source, 'ready_motion', None) != 'reload'
                    or source.readying_seconds != 20 or effect.readying_seconds != 20
                    or type(actor) is not BeingInstance or type(obj) is not WeaponInstance
                    or profile is None or profile.mechanism != 'six-bolt-magazine'
                    or len(ammunition_ids or ()) != 6 or len(set(ammunition_ids or ())) != 6
                    or (magazine is not None and magazine['ammunition_ids'])
                    or effect.object_id not in actor.weapons
                    or effect.object_id not in actor.armed_with(world).values()
                    or any(identity not in actor.possessions
                        or type(objects.get(identity)) is not ObjectInstance
                        or objects[identity].current.obj_type not in profile.ammunition
                        or objects[identity].parent_container_id != actor.id
                        for identity in (ammunition_ids or ()))):
                raise PublicationRejected('repeating crossbow reload identity, timing, or ammunition custody changed')
            repeating_magazine_updates.append((obj, actor, ammunition_ids, effect.source_action_id))
            continue
        if effect.motion == 'load':
            from archery_catalog import profile_for, validate_pairing
            source_ammunition = getattr(source, 'nocked_ammunition_id', None)
            ammunition = objects.get(source_ammunition)
            profile = None if type(obj) is not WeaponInstance else profile_for(obj.current.obj_type)
            span = None if type(obj) is not WeaponInstance else native_ready_preparation(obj)
            if (source is None or source.event_type != 'ready object'
                    or source.actor_id != effect.target_id or source.target_id != effect.object_id
                    or getattr(source, 'ready_motion', None) != 'load'
                    or source_ammunition != effect.nocked_ammunition_id
                    or type(actor) is not BeingInstance or type(obj) is not WeaponInstance
                    or type(ammunition) is not ObjectInstance or profile is None
                    or profile.mechanism not in ('manual-spanning','mechanical-spanning')
                    or span is None or span.get('motion') != 'span'
                    or native_crossbow_load(obj) is not None):
                raise PublicationRejected('crossbow Load identity or spanned launcher state changed')
            if (ammunition.id not in actor.possessions
                    or ammunition.parent_container_id != actor.id
                    or ammunition.id not in actor.current.body_parts.values()):
                raise PublicationRejected('crossbow Load requires a same-owner held bolt')
            held_slots = [name for name, value in actor.current.body_parts.items()
                          if name in ('left hand', 'right hand') and value == ammunition.id]
            if len(held_slots) != 1:
                raise PublicationRejected('crossbow Load bolt must occupy exactly one represented hand')
            try:
                validate_pairing(obj.current.obj_type, ammunition.current.obj_type,
                                 ammunition.current.weight * 0.45359237)
            except (TypeError, ValueError) as exc:
                raise PublicationRejected('crossbow Load bolt no longer matches its launcher') from exc
            crossbow_load_updates.append((obj, actor, ammunition, held_slots[0],
                effect.source_action_id))
            continue
        if type(obj) is ObjectInstance:
            from object import ready_preparation_requirement
            requirement = ready_preparation_requirement(obj, effect.motion)
            if (source is None or source.event_type != 'ready object'
                    or source.actor_id != effect.target_id or source.target_id != effect.object_id
                    or getattr(source, 'ready_motion', None) != effect.motion
                    or source.readying_seconds != effect.readying_seconds
                    or effect.pole_set or effect.nocked_ammunition_id is not None
                    or type(actor) is not BeingInstance
                    or effect.object_id not in actor.possessions
                    or effect.object_id not in actor.current.body_parts.values()
                    or obj.parent_container_id != actor.id
                    or requirement != effect.readying_seconds
                    or type(requirement) is not int or requirement < 1
                    or native_ready_preparation(obj) is not None):
                raise PublicationRejected('Object Ready identity, configured timing, or held custody changed')
            ready_preparations.append((obj, {
                'owner_id': actor.id, 'motion': effect.motion,
                'ready_action_id': effect.source_action_id,
                'completed_at': candidate.boundary,
                'readying_seconds': effect.readying_seconds}))
            continue
        if (source is None or source.event_type!='ready object'
                or source.actor_id!=effect.target_id or source.target_id!=effect.object_id
                or ('thrust' if source.ready_motion=='set pole' else source.ready_motion)!=effect.motion
                or source.readying_seconds!=effect.readying_seconds
                or effect.pole_set!=(source.ready_motion=='set pole')
                or effect.nocked_ammunition_id!=getattr(source,'nocked_ammunition_id',None)
                or type(actor) is not BeingInstance or type(obj) is not WeaponInstance
                or effect.object_id not in actor.weapons
                or effect.object_id not in actor.armed_with(world).values()
                or native_ready_preparation(obj) is not None):
            raise PublicationRejected('Ready preparation identity or held-weapon state changed before atomic publication')
        record = {
            'owner_id': actor.id, 'motion': effect.motion,
            'ready_action_id': effect.source_action_id,
            'completed_at': candidate.boundary,
            'readying_seconds': effect.readying_seconds}
        if effect.pole_set:
            record['pole_set'] = True
        if effect.motion == 'nock':
            from archery_catalog import profile_for, validate_pairing
            arrow_id = effect.nocked_ammunition_id
            arrow = objects.get(arrow_id)
            held_slots = ([] if type(actor) is not BeingInstance else
                [name for name, value in actor.current.body_parts.items()
                 if name in ('left hand', 'right hand') and value == arrow_id])
            profile = None if type(obj) is not WeaponInstance else profile_for(obj.current.obj_type)
            if (profile is None or profile.mechanism != 'hand-drawn'
                    or type(arrow) is not ObjectInstance or len(held_slots) != 1
                    or arrow_id not in actor.possessions or arrow.parent_container_id != actor.id
                    or arrow.spatial_state is not None):
                raise PublicationRejected('nocked arrow identity or hand custody changed before publication')
            try:
                validate_pairing(obj.current.obj_type, arrow.current.obj_type,
                                 arrow.current.weight * 0.45359237)
            except (TypeError, ValueError) as exc:
                raise PublicationRejected('nocked arrow no longer matches its bow') from exc
            record['nocked_ammunition_id'] = arrow_id
        ready_preparations.append((obj, record))
    for obj, record in ready_preparations:
        updated_tags=dict(obj.current.tags)
        updated_tags[NATIVE_READY_PREPARATION_TAG]=record
        plan.contents('targets',obj.current.tags,updated_tags)
    crossbow_load_tag_updates = {}
    for obj, actor, ammunition, hand, action_id in crossbow_load_updates:
        parts = dict(actor.current.body_parts)
        parts[hand] = None
        plan.contents('targets', actor.current.body_parts, parts)
        plan.contents('targets', actor.possessions,
            [identity for identity in actor.possessions if identity != ammunition.id])
        plan.attr('targets', ammunition, 'parent_container_id', obj.id)
        crossbow_load_tag_updates[obj.id] = {
            'ammunition_id': ammunition.id, 'loaded_at': candidate.boundary,
            'load_action_id': action_id}
    from weapon import NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG
    repeating_magazine_tag_updates = {}
    for obj, actor, ammunition_ids, action_id in repeating_magazine_updates:
        repeating_magazine_tag_updates[obj.id] = (obj, {
            **dict(obj.current.tags), NATIVE_REPEATING_CROSSBOW_MAGAZINE_TAG: {
            'owner_id': actor.id, 'ammunition_ids': tuple(ammunition_ids),
            'loaded_at': candidate.boundary, 'reload_action_id': action_id}})
    ready_consumptions=[]
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is not ReadyConsumptionEffect:continue
        source=events.get(effect.source_action_id)
        actor=objects.get(effect.target_id)
        obj=objects.get(effect.object_id)
        preparation=(None if type(obj) not in (WeaponInstance, ObjectInstance, ArmorInstance)
                     else native_ready_preparation(obj))
        source_object_id = (getattr(source, 'launcher_id', None)
            if source is not None and source.event_type == 'shoot'
            else None if source is None else source.instrument_id)
        transferred_loaded_crossbow = False
        if (source is not None and source.event_type == 'shoot'
                and type(obj) is WeaponInstance):
            from weapon import native_crossbow_load
            load = native_crossbow_load(obj)
            transferred_loaded_crossbow = (preparation is not None
                and preparation.get('motion') == 'span'
                and load is not None
                and load.get('ammunition_id') == source.instrument_id)
        if (source is None or source_object_id!=effect.object_id
                or source.actor_id!=effect.target_id
                or type(actor) is not BeingInstance
                or type(obj) not in (WeaponInstance, ObjectInstance, ArmorInstance)
                or preparation is None
                or (preparation['owner_id']!=actor.id and not transferred_loaded_crossbow)
                or preparation['ready_action_id']!=effect.ready_action_id):
            raise PublicationRejected('Ready consumption no longer matches the used Weapon preparation')
        ready_consumptions.append(obj)
    readiness_tag_updates = dict(repeating_magazine_tag_updates)
    readiness_tag_updates.update(repeating_magazine_depletion_tag_updates)
    for identity, obj in ((row.id, row) for row in ready_consumptions):
        readiness_tag_updates.setdefault(identity, (obj, dict(obj.current.tags)))
    for obj, tags in readiness_tag_updates.values():
        tags.pop(NATIVE_READY_PREPARATION_TAG, None)
    for identity, load_record in crossbow_load_tag_updates.items():
        obj, tags = readiness_tag_updates.get(identity,
            (objects[identity], dict(objects[identity].current.tags)))
        tags[NATIVE_CROSSBOW_LOAD_TAG] = load_record
        readiness_tag_updates[identity] = (obj, tags)
    for identity, launcher in crossbow_load_depletions.items():
        obj, tags = readiness_tag_updates.get(identity,
            (launcher, dict(launcher.current.tags)))
        tags.pop(NATIVE_CROSSBOW_LOAD_TAG, None)
        readiness_tag_updates[identity] = (obj, tags)
    for obj, updated_tags in readiness_tag_updates.values():
        plan.contents('targets', obj.current.tags, updated_tags)
    from action import Action
    pending_disarms=[row.effect for row in supported.boundary.effects.values()
                     if type(row.effect) is DisarmLandingPendingEffect]
    if len({effect.target_id for effect in pending_disarms})!=len(pending_disarms):
        raise PublicationRejected('simultaneous Disarm claims the same native weapon')
    from arena_hex_map import layout_from_encounter_map
    from weapon import NATIVE_PENDING_DISARM_LANDING_TAG
    for effect in pending_disarms:
        source=events.get(effect.source_action_id)
        owner=objects.get(effect.owner_id);actor=objects.get(effect.actor_id)
        obj=objects.get(effect.target_id)
        layout=layout_from_encounter_map(encounter.map)
        origin=None if layout is None else layout.cell_at_position(CartesianPosition(*effect.origin_position))
        if (type(source) is not Action or source.event_type!='disarm'
                or source.actor_id!=effect.actor_id or source.target_id!=effect.owner_id
                or source.disarm_weapon_id!=effect.target_id
                or type(owner) is not BeingInstance or type(actor) is not BeingInstance
                or type(obj) is not WeaponInstance or origin is None
                or origin not in tuple(layout.addresses())
                or obj.parent_container_id not in (None,owner.id) or obj.spatial_state is not None
                or effect.target_id not in owner.weapons
                or effect.target_id not in tuple(owner.current.body_parts.values())):
            raise PublicationRejected('pending Disarm landing no longer matches the native Weapon or Arena hex')
        tags=dict(obj.current.tags)
        if NATIVE_PENDING_DISARM_LANDING_TAG in tags:
            raise PublicationRejected('Weapon already has an unresolved Disarm landing')
        tags[NATIVE_PENDING_DISARM_LANDING_TAG]={
            'actor_id':effect.actor_id,'margin':effect.margin,
            'max_landing_hexes':effect.maximum_landing_hexes,
            'origin_cell':(origin.column,origin.row),'owner_id':effect.owner_id,
            'source_action_id':effect.source_action_id}
        plan.contents('targets',obj.current.tags,tags)
    disarm_drops=[row.effect for row in supported.boundary.effects.values()
                  if type(row.effect) is DropObjectEffect
                  and getattr(events.get(row.effect.source_action_id), 'event_type', None) == 'disarm']
    if len({effect.target_id for effect in disarm_drops})!=len(disarm_drops):
        raise PublicationRejected('simultaneous Disarm claims the same native weapon')
    from spatial.state import SpatialState
    dropped_spatial_states={}
    by_owner={}
    for effect in disarm_drops:
        owner=objects.get(effect.owner_id);obj=objects.get(effect.target_id)
        if (type(owner) is not BeingInstance or type(obj) is not WeaponInstance
                or effect.target_id not in tuple(owner.current.body_parts.values())
                or effect.target_id not in owner.weapons or obj.parent_container_id not in (None,owner.id)
                or obj.spatial_state is not None):
            raise PublicationRejected('Disarm target custody changed before atomic release')
        slots=[slot for slot,value in owner.current.body_parts.items() if value==effect.target_id]
        if len(slots)!=1:
            raise PublicationRejected('Disarm target does not occupy exactly one native hand/body slot')
        by_owner.setdefault(owner.id,[]).append((owner,obj,effect,slots[0]))
        dropped_spatial_states[effect.target_id]=SpatialState(CartesianPosition(*effect.position))
    for owner_id,rows in by_owner.items():
        owner=objects[owner_id]
        body_parts=dict(owner.current.body_parts)
        weapons=list(owner.weapons)
        possessions=list(owner.possessions)
        for _owner,obj,effect,slot in rows:
            body_parts[slot]=None
            if weapons.count(effect.target_id)!=1:
                raise PublicationRejected('Disarm weapon identity is not uniquely owned')
            weapons.remove(effect.target_id)
            if effect.target_id in possessions:possessions.remove(effect.target_id)
            plan.attr('targets',obj,'parent_container_id',None)
            plan.attr('targets',obj,'spatial_state',dropped_spatial_states[effect.target_id])
            from weapon import NATIVE_READY_PREPARATION_TAG
            tags=dict(obj.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
            plan.contents('targets',obj.current.tags,tags)
        plan.contents('targets',owner.current.body_parts,body_parts)
        plan.contents('targets',owner.weapons,weapons)
        plan.contents('targets',owner.possessions,possessions)
    voluntary_drops=[row.effect for row in supported.boundary.effects.values()
        if type(row.effect) is DropObjectEffect
        and getattr(events.get(row.effect.source_action_id), 'event_type', None) == 'drop object']
    if len({effect.target_id for effect in voluntary_drops}) != len(voluntary_drops):
        raise PublicationRejected('simultaneous Drop claims the same native Object')
    voluntary_by_owner={}
    for effect in voluntary_drops:
        owner=objects.get(effect.owner_id);obj=objects.get(effect.target_id)
        if (type(owner) is not BeingInstance or type(obj) not in (ObjectInstance,WeaponInstance,ArmorInstance)
                or effect.target_id not in tuple(owner.current.body_parts.values())
                or owner.possessions.count(effect.target_id)!=1
                or obj.parent_container_id not in (None,owner.id) or obj.spatial_state is not None):
            raise PublicationRejected('Drop custody changed before atomic release')
        slots=[slot for slot,value in owner.current.body_parts.items() if value==effect.target_id]
        if not slots:
            raise PublicationRejected('Drop Object has no represented holding hand')
        if any((owner.id,slot) in pickup_hand_assignments for slot in slots):
            raise PublicationRejected('simultaneous Drop and Pick up claim one hand')
        voluntary_by_owner.setdefault(owner.id,[]).append((owner,obj,effect,slots))
    for owner_id,rows in voluntary_by_owner.items():
        owner=objects[owner_id]
        body_parts=dict(owner.current.body_parts);weapons=list(owner.weapons);possessions=list(owner.possessions)
        for _owner,obj,effect,slots in rows:
            for slot in slots:body_parts[slot]=None
            if type(obj) is WeaponInstance:
                if weapons.count(effect.target_id)!=1:
                    raise PublicationRejected('Drop Weapon identity is not uniquely wielded')
                weapons.remove(effect.target_id)
            possessions.remove(effect.target_id)
            plan.attr('targets',obj,'parent_container_id',None)
            plan.attr('targets',obj,'spatial_state',SpatialState(CartesianPosition(*effect.position)))
            if type(obj) is WeaponInstance:
                from weapon import NATIVE_READY_PREPARATION_TAG
                tags=dict(obj.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
                plan.contents('targets',obj.current.tags,tags)
        plan.contents('targets',owner.current.body_parts,body_parts)
        plan.contents('targets',owner.weapons,weapons)
        plan.contents('targets',owner.possessions,possessions)
    disarm_takes=[row.effect for row in supported.boundary.effects.values()
                  if type(row.effect) is DisarmTakeEffect]
    all_disarm_claims=[effect.target_id for effect in disarm_drops+disarm_takes]
    if len(all_disarm_claims)!=len(set(all_disarm_claims)):
        raise PublicationRejected('simultaneous Disarm claims the same native weapon')
    for effect in disarm_takes:
        source=events.get(effect.source_action_id)
        owner=objects.get(effect.owner_id);actor=objects.get(effect.actor_id)
        obj=objects.get(effect.target_id)
        if (type(source) is not Action or source.event_type!='disarm'
                or source.actor_id!=effect.actor_id or source.target_id!=effect.owner_id
                or source.disarm_weapon_id!=effect.target_id or source.disarm_hand!=effect.hand
                or type(owner) is not BeingInstance or type(actor) is not BeingInstance
                or type(obj) is not WeaponInstance or effect.actor_id not in encounter.being_list
                or effect.owner_id not in encounter.being_list or owner is actor
                or owner.weapons.count(effect.target_id)!=1 or obj.parent_container_id not in (None,owner.id)
                or obj.spatial_state is not None or actor.current.body_parts.get(effect.hand,'missing') is not None
                or effect.target_id in tuple(actor.current.body_parts.values())
                or effect.target_id in actor.weapons or effect.target_id in actor.possessions):
            raise PublicationRejected('Disarm take custody or receiving hand changed before atomic transfer')
        slots=[slot for slot,value in owner.current.body_parts.items() if value==effect.target_id]
        if len(slots)!=1:
            raise PublicationRejected('Disarm take target does not occupy exactly one native hand')
        if any(effect.target_id in tuple(getattr(other,name,()) or ())
               for other in objects.values() if type(other) is BeingInstance
               and other.id not in (owner.id,actor.id)
               for name in ('possessions','weapons','body_parts','armor')):
            raise PublicationRejected('Disarm take Object has an unrelated native custody reference')
        owner_parts=dict(owner.current.body_parts);owner_parts[slots[0]]=None
        actor_parts=dict(actor.current.body_parts);actor_parts[effect.hand]=effect.target_id
        owner_weapons=list(owner.weapons);owner_weapons.remove(effect.target_id)
        owner_possessions=list(owner.possessions)
        if effect.target_id in owner_possessions:owner_possessions.remove(effect.target_id)
        plan.contents('targets',owner.current.body_parts,owner_parts)
        plan.contents('targets',owner.weapons,owner_weapons)
        plan.contents('targets',owner.possessions,owner_possessions)
        plan.contents('targets',actor.current.body_parts,actor_parts)
        plan.contents('targets',actor.weapons,actor.weapons+[effect.target_id])
        plan.contents('targets',actor.possessions,actor.possessions+[effect.target_id])
        plan.attr('targets',obj,'parent_container_id',actor.id)
        from weapon import (NATIVE_READY_PREPARATION_TAG, native_crossbow_load,
                            native_ready_preparation)
        loaded = (None if type(obj) is not WeaponInstance else native_crossbow_load(obj))
        preparation = (None if type(obj) is not WeaponInstance
                       else native_ready_preparation(obj))
        if not (loaded is not None and preparation is not None
                and preparation.get('motion') == 'span'):
            tags=dict(obj.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
            plan.contents('targets',obj.current.tags,tags)
    regrips=[row.effect for row in supported.boundary.effects.values()
        if type(row.effect) is ObjectGripEffect and row.effect.operation=='regrip']
    if len({effect.target_id for effect in regrips}) != len(regrips):
        raise PublicationRejected('simultaneous Regrip claims the same native Object')
    for effect in regrips:
        source=events.get(effect.source_action_id)
        owner=objects.get(effect.actor_id);obj=objects.get(effect.target_id)
        source_hand=effect.holder_hand;target_hand=effect.actor_hand
        if (type(source) is not Action or source.event_type!='regrip object'
                or source.actor_id!=effect.actor_id or source.target_id!=effect.target_id
                or source.holder_hand!=source_hand or source.grab_hand!=target_hand
                or effect.holder_id!=effect.actor_id or effect.state_id!=source.id
                or type(owner) is not BeingInstance
                or type(obj) not in (ObjectInstance,WeaponInstance,ArmorInstance)
                or owner.current.body_parts.get(source_hand)!=obj.id
                or owner.current.body_parts.get(target_hand,'missing') is not None
                or owner.possessions.count(obj.id)!=1
                or obj.parent_container_id!=owner.id or obj.spatial_state is not None
                or sum(value==obj.id for value in owner.current.body_parts.values())!=1):
            raise PublicationRejected('Regrip custody or selected hands changed before atomic transfer')
        states=getattr(getattr(owner.current,'states',None),'states',{})
        from hand_resources import functional_hands
        if source_hand not in functional_hands(owner.current.body_parts,states) or target_hand not in functional_hands(owner.current.body_parts,states):
            raise PublicationRejected('Regrip requires two functional native hands')
        parts=dict(owner.current.body_parts);parts[source_hand]=None;parts[target_hand]=obj.id
        plan.contents('targets',owner.current.body_parts,parts)
        if type(obj) is WeaponInstance:
            from weapon import (NATIVE_READY_PREPARATION_TAG,
                                native_ready_preparation)
            preparation=native_ready_preparation(obj)
            tags=None
            if preparation is not None and preparation.get('motion')=='nock':
                tags=dict(obj.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
            if tags is not None:
                plan.contents('targets',obj.current.tags,tags)
        # A regripped nocked arrow invalidates only its exact Bow's readiness.
        for possible in objects.values():
            if type(possible) is not WeaponInstance:
                continue
            from weapon import (NATIVE_READY_PREPARATION_TAG,
                                native_ready_preparation)
            preparation=native_ready_preparation(possible)
            if (preparation is not None and preparation.get('owner_id')==owner.id
                    and preparation.get('motion')=='nock'
                    and preparation.get('nocked_ammunition_id')==obj.id):
                tags=dict(possible.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
                plan.contents('targets',possible.current.tags,tags)
    wrests=[row.effect for row in supported.boundary.effects.values()
            if type(row.effect) is ObjectGripEffect and row.effect.operation=='transfer']
    wrest_by_object={}
    for effect in wrests:
        wrest_by_object.setdefault(effect.target_id,[]).append(effect)
    for object_id,effects in wrest_by_object.items():
        first=effects[0]
        holder=objects.get(first.holder_id);obj=objects.get(object_id)
        receivers=[]
        for effect in effects:
            source=events.get(effect.source_action_id)
            receiver=objects.get(effect.actor_id)
            if (type(source) is not Action or source.event_type!='wrest'
                    or type(receiver) is not BeingInstance or type(holder) is not BeingInstance
                    or type(obj) is not WeaponInstance or receiver is holder
                    or effect.actor_id not in encounter.being_list or effect.holder_id!=holder.id
                    or effect.holder_hand!=first.holder_hand
                    or effect.actor_id in {row.id for row in receivers}
                    or receiver.current.body_parts.get(effect.actor_hand,'missing') is not None
                    or holder.current.body_parts.get(effect.holder_hand)!=object_id
                    or holder.weapons.count(object_id)!=1 or obj.parent_container_id!=holder.id
                    or obj.spatial_state is not None
                    or object_id in tuple(receiver.current.body_parts.values())
                    or object_id in receiver.weapons or object_id in receiver.possessions):
                raise PublicationRejected('Wrest custody or receiving hand changed before atomic transfer')
            receivers.append(receiver)
        receiver_ids={row.id for row in receivers}
        if any(object_id in tuple(getattr(other,name,()) or ())
               for other in objects.values() if type(other) is BeingInstance
               and other.id not in receiver_ids | {holder.id}
               for name in ('possessions','weapons','body_parts','armor')):
            raise PublicationRejected('Wrest Object has an unrelated native custody reference')
        holder_parts=dict(holder.current.body_parts);holder_parts[first.holder_hand]=None
        holder_weapons=list(holder.weapons);holder_weapons.remove(object_id)
        holder_possessions=list(holder.possessions)
        if object_id in holder_possessions:holder_possessions.remove(object_id)
        plan.contents('targets',holder.current.body_parts,holder_parts)
        plan.contents('targets',holder.weapons,holder_weapons)
        plan.contents('targets',holder.possessions,holder_possessions)
        for effect,receiver in zip(effects,receivers):
            receiver_parts=dict(receiver.current.body_parts)
            receiver_parts[effect.actor_hand]=object_id
            plan.contents('targets',receiver.current.body_parts,receiver_parts)
            plan.contents('targets',receiver.weapons,receiver.weapons+[object_id])
            plan.contents('targets',receiver.possessions,receiver.possessions+[object_id])
        from weapon import (NATIVE_READY_PREPARATION_TAG, native_crossbow_load,
                            native_ready_preparation)
        load = native_crossbow_load(obj)
        preparation = native_ready_preparation(obj)
        if not (load is not None and preparation is not None
                and preparation.get('motion') == 'span'):
            tags=dict(obj.current.tags);tags.pop(NATIVE_READY_PREPARATION_TAG,None)
            plan.contents('targets',obj.current.tags,tags)
        # A spanned, loaded crossbow remains physically ready when its exact
        # Object and nested bolt move to a new holder. Bow nocking remains
        # owner-bound and is cleared here.
        # parent_container_id is the stable containment anchor for legacy
        # tree readers; every physical co-holder is represented in native
        # hands, weapons and possessions, all referencing this one Object ID.
        plan.attr('targets',obj,'parent_container_id',min(receiver_ids))
    initial={aid:_resolve_metadata(encounter,data) for aid,data in changes['action_metadata'].items()}
    endpoint_new={aid for fence in candidate.start_fences if fence.phase=='after_settlement' for aid in fence.registered_action_ids}
    endpoint_started={aid for fence in candidate.start_fences if fence.phase=='after_settlement' for aid in fence.started_action_ids}
    endpoint_choices={cid for fence in candidate.start_fences if fence.phase=='after_settlement' for cid in fence.published_choices}
    from action_choice import _native_index_store
    from native_live_history import feint_actor, feint_count_store
    feint_counts = feint_count_store(world)
    new_feint_counts = {}
    registrations={}
    for intent in queues.event_registrations:
        action=events[intent.action.key]
        if id(action)!=intent.action.identity:raise PublicationRejected('Action publication identity mismatch')
        record=book._choices[intent.choice_id]
        packet=next(p for p in record.prepared if p.action_id==action.id)
        if id(packet)!=intent.accepted_packet.identity:raise PublicationRejected('accepted packet identity mismatch')
        registrations[action.id]=(intent.choice_id,packet,declaration(action,_initialization=initial[action.id]))
        phase='endpoint_starts' if action.id in endpoint_new else 'registrations'
        from native_live_history import (defense_use_store, event_store,
                                         retained_defense_source)
        event_mapping=(event_store(world) if type(world.event_history) is MappingProxyType
                       else world.event_history)
        plan.dict_entry(phase,event_mapping,action.id,action)
        actor = feint_actor(action)
        if actor is not None and feint_counts is not None:
            count = new_feint_counts.get(actor, feint_counts.get(actor, 0)) + 1
            new_feint_counts[actor] = count
            plan.dict_entry(phase, feint_counts, actor, count)
        source = retained_defense_source(action)
        uses = defense_use_store(world)
        if source is not None and uses is not None:
            plan.dict_entry(phase, uses, source, uses.get(source, frozenset()) | {action.id})
        plan.dict_entry(phase,_native_index_store(book,'registered'),action.id,registrations[action.id])
        plan.dict_entry(phase,book._live_registered,action.id,registrations[action.id])
    for aid,data in initial.items():
        for key,value in data.items():
            late=aid in endpoint_new or (aid in endpoint_started and key in ('_activity_started','start_position','threat_at_schedule'))
            plan.attr('endpoint_starts' if late else 'registrations',events[aid],key,value)
    target_anchors={}
    picked_up_ids={row.effect.object_id for row in supported.boundary.effects.values()
                   if type(row.effect) is PickupEffect}
    from weapon import native_tower_shield_plant
    picked_up_tower_shields={identity for identity in picked_up_ids
        if type(objects.get(identity)) is WeaponInstance
        and native_tower_shield_plant(objects[identity]) is not None}
    from encounter_inspection import prepare_record, fingerprint
    for key,target in supported.boundary.targets.items():
        obj=objects[key]
        if obj.current.hit_points!=target.projected_hp:plan.attr('targets',obj.current,'hit_points',target.projected_hp)
        if type(obj) is BeingInstance:
            incoming = [row.effect for row in target.incoming]
            status = obj.current.states.states
            projected = dict(status)
            stun_until = projected.get('stunned_until')
            if type(stun_until) in (int,float):
                projected['stunned'] = stun_active_at(stun_until, candidate.boundary)
            burden = projected.get('subdual_damage', 0)
            anchor = projected.get('subdual_recovery_anchor')
            if type(burden) is int and type(anchor) in (int,float):
                burden, projected['subdual_recovery_anchor'] = subdual_recovery_state(
                    burden, anchor, candidate.boundary)
                projected['subdual_damage'] = burden
            stun_rows = [effect for effect in incoming if type(effect) is StunEffect]
            subdual_rows = [effect for effect in incoming if type(effect) is SubdualEffect]
            if stun_rows:
                projected['stunned_until'] = max([candidate.boundary + row.duration_seconds for row in stun_rows]
                    + ([stun_until] if type(stun_until) in (int,float) else []))
                projected['stunned'] = True
            if subdual_rows:
                burden += sum(row.amount for row in subdual_rows)
                projected['subdual_damage'] = burden
                projected['subdual_recovery_anchor'] = candidate.boundary
            if 'subdual_damage' in projected:
                projected['subdual_unconscious'] = projected['subdual_damage'] >= target.projected_hp
            if projected != status:
                plan.contents('targets', status, projected)
        # TargetIntervalRecord identity and boundary remain unique, while an
        # identical immutable TargetCandidate can be shared with the previous
        # receipt. This records the full historical value once for unchanged
        # Targets instead of copying it into every quiet boundary.
        from action_settlement import TargetCandidate
        prior_history=object.__getattribute__(obj,'__dict__').get('_atomic_target_history',())
        if (prior_history and type(prior_history[-1]) is TargetIntervalRecord
                and type(prior_history[-1].state) is TargetCandidate
                and type(target) is TargetCandidate and prior_history[-1].state==target):
            target=prior_history[-1].state
        record=TargetIntervalRecord(encounter.id,candidate.boundary,target)
        storage=plan.append('targets',obj,'_atomic_target_history',record)
        expected_spatial_state=(id(None) if key in picked_up_ids else
            id(dropped_spatial_states[key]) if key in dropped_spatial_states else
            id(released_projectile_spatial_states[key]) if key in released_projectile_spatial_states else
            id(obj.spatial_state))
        target_anchors[key]=(id(obj),id(obj.current),expected_spatial_state,id(storage),id(record),fingerprint(record))
        practice=target.practice_state
        if practice is not None:
            plan.contents('practice',obj.current.skills.skills,practice.ordinary_levels)
            plan.contents('practice',obj.current.skills.weapon_skills,practice.weapon_levels)
            plan.contents('practice',obj.skill_experience,practice.skill_experience)
            plan.contents('practice',obj._skill_practice_baselines,practice.baselines)
            for transition in practice.transitions:
                uses=tuple(x for x in practice.exercises if x.skill_name==transition.skill_name)
                plan.append('practice',obj,'skill_use_history',
                    BatchSkillUse(key,transition.skill_name,sum(x.experience for x in uses),
                        transition.level_before,transition.level_after,transition.time,uses))
    for key,state in supported.objective.subjects.items():
        subject=objects[key]
        ledger=subject._composition_reality if type(subject) is StatisticalGroup else subject.personal_history.reality
        if type(ledger) is not RealityLedger or id(ledger)!=state.ledger_identity:raise PublicationRejected('objective ledger identity mismatch')
        records=dict(ledger._records);new=[f for f in state.facts.values() if not f.established]
        revision=ledger._revision+(1 if new else 0)
        for fact in new:
            if fact.key in records:raise PublicationRejected('objective fact unexpectedly established')
            records[fact.key]=CommittedFact(fact.key,_materialize(fact.value),fact.origins[0],revision)
        if new:
            plan.contents('reality',ledger._records,records);plan.attr('reality',ledger,'_revision',revision)
        use={row.key:row for row in supported.objective_use if row.subject_id==key}
        provenance=list(ledger.__dict__.get('_atomic_provenance',[]))
        for fact in state.facts.values():
            consumers=use[fact.key].consumed_by if fact.key in use else ()
            if consumers:provenance.append(ObjectiveCommitProvenance(encounter.id,candidate.boundary,fact.key,
                records[fact.key].revision,fact.origins,fact.requesting_action_ids,consumers))
        if provenance!=ledger.__dict__.get('_atomic_provenance',[]):
            if '_atomic_provenance' not in ledger.__dict__:plan.attr('reality',ledger,'_atomic_provenance',provenance)
            else:plan.contents('reality',ledger._atomic_provenance,provenance)
        if state.counts is not None:
            if subject._counts is None:plan.attr('reality',subject,'_counts',dict(state.counts))
            elif dict(subject._counts)!=dict(state.counts):raise PublicationRejected('established group cache disagrees')
    handles=_recipient_handles(encounter,candidate)
    for identity,projection in supported.recipients.items():
        handle=handles[identity]
        if type(projection) is BeliefProjection:
            plan.contents('observers',handle._evidence,_preserve_known(handle._evidence,projection.evidence))
            plan.contents('observers',handle._interpretations,_preserve_known(handle._interpretations,projection.interpretations))
            plan.contents('observers',handle._current_reassessments,_preserve_known(handle._current_reassessments,projection.current_readings))
            plan.contents('observers',handle._belief_history,_append_projection(handle._belief_history,projection.belief_history))
            # Auxiliary arrays remain native and unchanged by acquisition.
        elif type(projection) is AccountsProjection:plan.contents('observers',handle,_append_projection(handle,projection.accounts))
        elif type(projection) is LocationEvidenceProjection:
            from location_observation import LocationEvidenceLedger
            if (type(handle) is not LocationEvidenceLedger
                    or handle.observer_id != projection.observer_id
                    or identity.role != 'observer_location_evidence'):
                raise UnsupportedEvaluation('location recipient identity/owner mismatch')
            plan.contents('observers',handle._observations,
                          _preserve_known(handle._observations,projection.observations))
        elif type(projection) is ObjectEvidenceProjection:
            from object_observation import ObjectObservationLedger
            if (type(handle) is not ObjectObservationLedger
                    or handle.observer_id != projection.observer_id
                    or identity.role != 'observer_object_evidence'):
                raise UnsupportedEvaluation('Object evidence recipient identity/owner mismatch')
            plan.contents('observers',handle._observations,
                          _preserve_known(handle._observations,projection.observations))
        else:raise UnsupportedEvaluation('unsupported authoritative recipient publication')
    awareness_updates={key:set(target.aware_of) for key,target in supported.boundary.targets.items()
        if target.category=='being'}
    # Revision-65 Arena perception is refreshed from the same detached shared
    # post-movement snapshot. The ledger update is part of this publication,
    # after movement and custody writes have been prepared and before readers
    # can observe the committed boundary.
    from arena_perception import (ArenaPerceptionEvidence, ArenaPerceptionLedger,
        BASIS, modeled_sightline_blocked, _injury_category)
    from action_evaluation import AwarenessEffect
    pickup_effects = {row.effect.object_id: row.effect
                      for row in supported.boundary.effects.values()
                      if type(row.effect) is PickupEffect}
    pickup_owners = {entity_id: effect.target_id
                     for entity_id, effect in pickup_effects.items()}
    voluntary_drop_positions = {row.effect.target_id: CartesianPosition(*row.effect.position)
        for row in supported.boundary.effects.values()
        if type(row.effect) is DropObjectEffect
        and getattr(events.get(row.effect.source_action_id), 'event_type', None) == 'drop object'}
    object_transfers = {}
    for row in supported.boundary.effects.values():
        effect=row.effect
        if type(effect) is ObjectGripEffect and effect.operation=='transfer':
            object_transfers.setdefault(effect.target_id,{})[effect.actor_id]=effect.actor_hand
    weapon_draws = {row.effect.object_id: (row.effect.target_id,row.effect.hand)
                    for row in supported.boundary.effects.values()
                    if type(row.effect) is ReadyWeaponEffect}
    tower_placements = {row.effect.object_id: row.effect
        for row in supported.boundary.effects.values()
        if type(row.effect) is ShieldEquipmentEffect and row.effect.operation == 'plant'}
    projectile_releases = {row.effect.target_id: row.effect
        for row in supported.boundary.effects.values()
        if type(row.effect) is ProjectileReleaseEffect}
    projectile_flights = {row.object_id: row.next_flight
        for row in candidate.projectile_updates}
    discovery_evidence = {(row.effect.target_id, row.effect.observed_id): row.effect.basis
        for row in supported.boundary.effects.values()
        if type(row.effect) is AwarenessEffect}
    observed_motion = {}
    for segment in candidate.movement:
        for entity_id, velocity in segment.velocities.items():
            vector = tuple(float(value) for value in velocity)
            if any(vector):
                observed_motion[entity_id] = (float(segment.start), float(segment.end), *vector)
    for observer_id in encounter.being_list:
        observer = objects.get(observer_id)
        if type(observer) is not BeingInstance:
            continue
        ledger = object.__getattribute__(observer, '__dict__').get('_arena_perception_ledger')
        if ledger is None and not encounter.arena_activation_enabled:
            continue
        if type(ledger) is not ArenaPerceptionLedger or ledger.observer_id != observer_id:
            raise PublicationRejected('Arena observer perception ledger is missing or misowned')
        current = dict(ledger._current)
        history_additions = []
        aware_ids = set(awareness_updates.get(observer_id, ()))
        for entity_id, prior in tuple(current.items()):
            view = candidate.pre_action_snapshot.entities.get(entity_id)
            if view is None:
                raise PublicationRejected('Arena passive perception entity disappeared from the native snapshot')
            blocked = modeled_sightline_blocked(encounter, observer_id, entity_id,
                changes['positions'])
            if blocked:
                updated = replace(prior, currently_observable=False,
                                  visibility_boundary=candidate.boundary)
                current[entity_id] = updated
                if prior.currently_observable:
                    history_additions.append(updated)
                continue
            position = (CartesianPosition(*tower_placements[entity_id].position)
                        if entity_id in tower_placements else
                        voluntary_drop_positions.get(entity_id,
                            changes['positions'].get(entity_id, view.position)))
            released = projectile_releases.get(entity_id)
            active_flight = None
            if released is None and prior.category == 'object':
                projectile_native = objects.get(entity_id)
                active_flight = projectile_flights.get(entity_id)
                if active_flight is None and projectile_native is not None:
                    active_flight = object.__getattribute__(
                        projectile_native, '__dict__').get('_projectile_flight')
                if type(active_flight) is not ProjectileFlight:
                    active_flight = None
            loaded_in = None
            if (released is None and prior.category == 'object'
                    and view.data.get('parent_container_id') is not None):
                from weapon import native_crossbow_load
                container_id = view.data.get('parent_container_id')
                container = objects.get(container_id)
                if type(container) is WeaponInstance:
                    load = native_crossbow_load(container)
                    if load is not None and load.get('ammunition_id') == entity_id:
                        loaded_in = container_id
                    elif container.current.obj_type == 'Repeating crossbow':
                        from weapon import native_repeating_crossbow_magazine
                        magazine = native_repeating_crossbow_magazine(container)
                        if (magazine is not None
                                and entity_id in magazine['ammunition_ids']):
                            loaded_in = container_id
            owner_id = (None if entity_id in tower_placements
                or entity_id in voluntary_drop_positions or released is not None else
                pickup_owners.get(entity_id, view.data.get('parent_container_id')))
            if entity_id in object_transfers:
                owner_id = min(object_transfers[entity_id])
            if loaded_in is not None:
                transfer_receivers = object_transfers.get(loaded_in, {})
                owner_id = (min(transfer_receivers)
                    if transfer_receivers else objects[loaded_in].parent_container_id)
            carried = owner_id is not None
            state = ('present' if prior.category == 'being' else
                     'carried' if carried else 'ground' if position is not None else 'unplaced')
            if active_flight is not None and active_flight.status == 'in_flight':
                state = 'in_flight'
            elif (active_flight is not None and active_flight.status == 'landed'
                    and not carried):
                state = 'ground'
            if released is not None:
                position = CartesianPosition(*released.release_position)
            equipment_status = None
            if prior.category == 'object' and owner_id is not None:
                owner_native=objects.get(owner_id)
                if type(owner_native) is not BeingInstance:
                    from archery_catalog import siege_engine_profile_for
                    if (type(owner_native) is WeaponInstance
                            and siege_engine_profile_for(owner_native.current.obj_type) is not None
                            and owner_id in encounter.non_being_object_list
                            and owner_native.parent_container_id is None
                            and owner_native.get_position() is not None
                            and objects[entity_id].parent_container_id == owner_id):
                        # Object container IDs are not Being owner facts in
                        # the observer ledger. Keep the visible carried state
                        # without serializing the hidden parent identity.
                        owner_id = None
                    else:
                        raise PublicationRejected('visible carried Object owner is not a participating Being or represented siege engine')
                elif loaded_in is not None:
                    equipment_status = 'loaded'
                elif owner_native.current.armor_id == entity_id:
                    equipment_status = 'worn'
                else:
                    slots=dict(owner_native.current.body_parts)
                    if entity_id in pickup_effects:
                        for hand in pickup_effects[entity_id].hands:
                            slots[hand] = entity_id
                    if owner_id in object_transfers.get(entity_id,{}):
                        slots[object_transfers[entity_id][owner_id]]=entity_id
                    if entity_id in weapon_draws:
                        _owner_id,hand=weapon_draws[entity_id]
                        slots[hand]=entity_id
                    held = [slot for slot, item_id in slots.items() if item_id == entity_id]
                    equipment_status = f"held in {held[0]}" if held else 'carried'
            if active_flight is None:
                motion_interval = observed_motion.get(entity_id)
            else:
                motion_start, _motion_origin, motion_velocity = active_flight.active_motion_at(
                    float(candidate.boundary))
                motion_end = (active_flight.collision_time
                    if active_flight.collision_time is not None else
                    active_flight.impact_time)
                if motion_end <= motion_start:
                    motion_start = float(active_flight.release_time)
                    motion_velocity = active_flight.velocity_m_s
                    motion_end = float(active_flight.impact_time)
                motion_interval = (float(motion_start), float(motion_end),
                    *tuple(float(value) for value in motion_velocity))
            updated = ArenaPerceptionEvidence(observer_id, entity_id, prior.category,
                view.data.get('name') or prior.type_key,
                prior.type_key if prior.category == 'being' else view.obj_type,
                None if carried else position, state, candidate.boundary,
                float(candidate.boundary), BASIS, owner_id, equipment_status,
                motion_interval, True, candidate.boundary,
                hex_facing=(changes['facings'].get(entity_id,
                    view.data.get('hex_facing')) if prior.category == 'being' else None),
                posture=(view.data.get('posture') if prior.category == 'being' else None),
                injury_category=(_injury_category(objects[entity_id],
                    supported.boundary.targets[entity_id].projected_hp
                    if entity_id in supported.boundary.targets else view.hp)
                    if prior.category == 'being' else None))
            current[entity_id] = updated
            if (updated.name, updated.type_key, updated.position, updated.present_state,
                    updated.owner_id, updated.equipment_status, updated.motion_interval,
                    updated.currently_observable, updated.hex_facing, updated.posture,
                    updated.injury_category) != (
                    prior.name, prior.type_key, prior.position, prior.present_state,
                    prior.owner_id, prior.equipment_status, prior.motion_interval,
                    prior.currently_observable, prior.hex_facing, prior.posture,
                    prior.injury_category):
                history_additions.append(updated)
        # A projectile that was already visible as a held Object becomes a
        # visible flight at its committed release boundary. Publish this fact
        # into the same observer-owned, native-history-backed ledger used by
        # Arena controls; a browser-side handle must never manufacture sight.
        for entity_id, effect in projectile_releases.items():
            prior = current.get(entity_id)
            if (prior is None or prior.category != 'object'
                    or not prior.currently_observable):
                continue
            release_position = CartesianPosition(*effect.release_position)
            positions = dict(changes['positions'])
            positions[entity_id] = release_position
            if modeled_sightline_blocked(encounter, observer_id, entity_id, positions):
                continue
            velocity = tuple(float(value) for value in effect.velocity_m_s)
            updated = ArenaPerceptionEvidence(observer_id, entity_id, 'object',
                prior.name, prior.type_key, release_position, 'in_flight',
                candidate.boundary, float(candidate.boundary), BASIS,
                currently_observable=True, visibility_boundary=candidate.boundary,
                motion_interval=(float(effect.release_time), float(effect.impact_time),
                                 *velocity))
            current[entity_id] = updated
            same_boundary = next((index for index in range(len(history_additions) - 1, -1, -1)
                if history_additions[index].entity_id == entity_id
                and history_additions[index].visibility_boundary == candidate.boundary), None)
            if same_boundary is None:
                history_additions.append(updated)
            else:
                history_additions[same_boundary] = updated
        # A successful native Spot may add a previously unknown Being to the
        # observer's actual Awareness in this same atomic boundary. Publish its
        # evidence only when the post-movement segment is not blocked by
        # represented opaque geometry.
        for entity_id in sorted(aware_ids - set(current)):
            view = candidate.pre_action_snapshot.entities.get(entity_id)
            if view is None or view.category != 'being':
                continue
            basis = discovery_evidence.get((observer_id, entity_id))
            if basis in ('search_authored_access_evidence',
                         'listen_authored_audibility_evidence'):
                # Authored Search/Listen evidence identifies the Being but
                # supplies no unmodeled bearing or location.
                position = None
            else:
                if modeled_sightline_blocked(encounter, observer_id, entity_id,
                        changes['positions']):
                    continue
                position = changes['positions'].get(entity_id, view.position)
            updated = ArenaPerceptionEvidence(observer_id, entity_id, 'being',
                view.data.get('name') or view.obj_type, 'Being', position,
                'present', candidate.boundary, float(candidate.boundary), BASIS,
                currently_observable=True, visibility_boundary=candidate.boundary,
                hex_facing=changes['facings'].get(entity_id, view.data.get('hex_facing')),
                posture=view.data.get('posture'),
                injury_category=_injury_category(objects[entity_id], view.hp))
            current[entity_id] = updated
            history_additions.append(updated)
        # In the initial Arena, unobstructed Beings are passively observable.
        # A committed movement that removes an explicitly represented screen
        # creates one meaningful visual discovery opportunity. Do not poll or
        # retry hidden Entities on ordinary stationary seconds.
        if candidate.movement:
            for entity_id in encounter.being_list:
                if entity_id == observer_id or entity_id in current:
                    continue
                view = candidate.pre_action_snapshot.entities.get(entity_id)
                if (view is None or view.category != 'being'
                        or not modeled_sightline_blocked(encounter, observer_id, entity_id)):
                    continue
                if modeled_sightline_blocked(encounter, observer_id, entity_id,
                        changes['positions']):
                    continue
                position = changes['positions'].get(entity_id, view.position)
                updated = ArenaPerceptionEvidence(observer_id, entity_id, 'being',
                    view.data.get('name') or view.obj_type, 'Being', position,
                    'present', candidate.boundary, float(candidate.boundary), BASIS,
                    currently_observable=True, visibility_boundary=candidate.boundary,
                    hex_facing=changes['facings'].get(entity_id, view.data.get('hex_facing')),
                    posture=view.data.get('posture'),
                    injury_category=_injury_category(objects[entity_id], view.hp))
                current[entity_id] = updated
                history_additions.append(updated)
                awareness_updates.setdefault(observer_id, set()).add(entity_id)
        plan.contents('observers', ledger._current, current)
        plan.append_many('observers', ledger, '_history', history_additions)
    for key,value in awareness_updates.items():
        if key in encounter.awareness:
            plan.contents('observers',encounter.awareness[key],value)
        else:
            data=encounter.awareness
            plan._add('observers',('attribute',id(data),key),_AttributeWrite(data,key,value,False,None,tuple(data)))
    for aid,proposal in supported.boundary.actions.items():
        action=events[aid]
        plan.attr('lifecycle',action,'resolution',proposal)
        plan.attr('lifecycle',action,'_atomic_effect_ids',tuple(row.identity for row in supported.effects.values() if row.identity.source_action_id==aid))
        plan.attr('lifecycle',action,'_atomic_lifecycle',supported.lifecycle[aid])
        if snapshot.actions[aid].lifecycle=='cancelled':plan.attr('lifecycle',action,'_atomic_acknowledged_boundary',candidate.boundary)
    from native_live_history import (arena_action_source_updates, encounter_index,
                                     encounter_index_store)
    sources = encounter_index(encounter, 'arena_action_sources')
    if sources is not None:
        updates = arena_action_source_updates(
            sources, (events[intent.action.key] for intent in queues.event_registrations),
            ((events[aid], proposal.outcome) for aid, proposal in supported.boundary.actions.items()))
        for key, value in updates.items():
            plan.dict_entry('lifecycle', sources, key, value)
    previous_ready_deflects = encounter_index(encounter, 'ready_deflect_action_ids')
    ready_deflects = set(previous_ready_deflects or ())
    for update in candidate.projectile_updates:
        added = update.next_flight.collision_receipts[len(update.prior_flight.collision_receipts):]
        ready_deflects.difference_update(row[2] for row in added if row[0] == 'deflect')
    for aid,proposal in supported.boundary.actions.items():
        action=events[aid]
        if (type(action).__name__=='MeleeDefense' and action.kind=='deflect'
                and getattr(proposal,'outcome',None)=='ready'):
            ready_deflects.add(aid)
    if ready_deflects != (previous_ready_deflects or frozenset()):
        plan.dict_entry('lifecycle', encounter_index_store(encounter),
                        'ready_deflect_action_ids', frozenset(ready_deflects))
    from physical_contact import advance_contact_state
    contact_projection=advance_contact_state(encounter,supported.boundary.targets,candidate.boundary)
    if contact_projection != encounter_index(encounter,'physical_contact_projection',((),())):
        plan.dict_entry('lifecycle',encounter_index_store(encounter),
            'physical_contact_projection',contact_projection)
    plan.contents('lifecycle',encounter.pending_action_list,tuple(aid for aid in queues.pending if aid not in endpoint_new))
    if endpoint_new:plan.contents('endpoint_starts',encounter.pending_action_list,queues.pending,chain=True)
    from native_live_history import AppendOnlyHistory
    for name,existing,proposed in (
            ('finished_action_list', encounter.finished_action_list, queues.finished),
            ('cancelled_action_list', encounter.cancelled_action_list, queues.cancelled)):
        if type(existing) is AppendOnlyHistory:
            additions=tuple(action_id for action_id in proposed if action_id not in existing)
            for action_id in additions:
                plan.append('lifecycle',encounter,name,action_id)
        elif proposed:
            additions=tuple(action_id for action_id in proposed if action_id not in existing)
            if additions:plan.contents('lifecycle', existing, list(existing) + list(additions))
    for aid,state in queues.action_states.items():
        interim=('registered' if aid in endpoint_started else state)
        phase='endpoint_starts' if aid in endpoint_new or aid in endpoint_started else 'lifecycle'
        plan.dict_entry(phase,_native_index_store(book,'states'),aid,interim)
        if interim in ('registered','executing'):
            plan.dict_entry(phase,book._live_states,aid,interim)
        else:
            plan.dict_entry(phase,book._live_states,aid,None,delete=True)
            plan.dict_entry(phase,book._live_registered,aid,None,delete=True)
    for cid,state in queues.choice_states.items():
        record=book._choices.get(cid)
        if record is None:raise PublicationRejected('live choice record disappeared during publication')
        updated=(record if record.view.state==state else
            replace(record,view=replace(record.view,state=state)))
        phase='endpoint_starts' if cid in endpoint_choices else 'lifecycle'
        plan.dict_entry(phase,_native_index_store(book,'choices'),cid,updated)
        if state in ('accepted','executing'):
            plan.dict_entry(phase,book._live_choices,cid,updated)
        else:
            plan.dict_entry(phase,book._live_choices,cid,None,delete=True)
            if (state=='finished' and len(updated.members)>1
                    and any(member.priority_penalty is not None for member in updated.members)):
                repeat_candidates=set(book._repeat_candidates);repeat_candidates.add(cid)
                plan.contents('lifecycle',book._repeat_candidates,repeat_candidates)
    plan.attr('lifecycle',book,'_reservations',queues.reservations)
    if book._uncommitted_cancelled:
        plan.contents('lifecycle',book._uncommitted_cancelled,[])
    plan.attr('lifecycle',world,'_schedule_revision',queues.schedule_revision-len(endpoint_choices))
    if endpoint_choices:plan.attr('endpoint_starts',world,'_schedule_revision',queues.schedule_revision,chain=True)
    plan.attr('frames_clock',encounter,'last_fatigue_frame',_frame(snapshot))
    plan.append('frames_clock',encounter,'fatigue_frame_history',
        _materialize(changes['fatigue_history'][-1]))
    for name,value in changes['clock'].items():
        plan.attr('frames_clock',encounter,{'coordinator_time':'_coordinator_time','interval_start':'_interval_start'}.get(name,name),value)
    if plan.adult_realization is not None:
        operation,group,being,member,slot=plan.adult_realization
        registry_after=dict(objects);registry_after[operation.member_id]=being
        plan.contents('adult_registry',objects,registry_after)
        if slot not in group._members:
            members_after=dict(group._members);members_after[slot]=member
            plan.contents('adult_group_member',group._members,members_after)
        realized_after=dict(group._realized_beings);realized_after[operation.member_id]=being
        plan.contents('adult_group_realized',group._realized_beings,realized_after)
        motion_after=set(group._motion_attached_native_ids);motion_after.add(operation.member_id)
        plan.contents('adult_group_motion',group._motion_attached_native_ids,motion_after)
        participants_after=list(encounter.being_list);participants_after.append(operation.member_id)
        plan.contents('adult_encounter_participant',encounter.being_list,participants_after)
    if plan.adult_reproduction_binding is not None:
        reproduction,binding_record=plan.adult_reproduction_binding
        bindings_after=dict(reproduction._native_beings_by_person_id)
        bindings_after[binding_record.person_id]=binding_record.being
        plan.contents('adult_reproduction_binding',
                      reproduction._native_beings_by_person_id,bindings_after)
        requests_after=dict(reproduction._native_being_requests)
        requests_after[binding_record.request_key]=binding_record
        plan.contents('adult_reproduction_request',
                      reproduction._native_being_requests,requests_after)
    receipt=PublishedInterval(encounter.id,candidate.boundary,tuple(supported.boundary.actions),tuple(supported.effects),
        candidate.provisional_rng.after,supported.notification_intents,inspection=prepare_record(encounter,candidate,target_anchors,events))
    plan.append('mark_committed',encounter,'_atomic_interval_history',receipt)
    role=candidate.provisional_rng.role
    if role=='caller_state':raise UnsupportedEvaluation('immutable caller RNG state has no owned write location; restage with RNGCursor')
    if random.getstate is not _MODULE_GETSTATE or random.setstate is not _MODULE_SETSTATE:
        raise UnsupportedEvaluation('unreviewed module RNG override')
    plan.phases['rng'].append(_RNGWrite(role,rng_owner,candidate.provisional_rng.before,candidate.provisional_rng.after))
    plan.validate_aliases()
    return plan,receipt


def _committed_consistency(encounter,candidate,plan):
    _validate_closure(candidate)
    if candidate.integrity_token!=_digest(_semantic(candidate)):
        raise EvaluationIntegrityError('candidate seal changed during publication')
    plan.verify(skip_phase='mark_committed')
    encounter._pending_schedule()
    from frozen_practice import capture_practice_inputs
    from objective_reality import _frozen_group
    from observer_proposals import _capture_belief
    objects=encounter.universe.object_registry.object_instances
    picked_up_ids={row.effect.object_id
        for row in candidate.supported_candidate.boundary.effects.values()
        if type(row.effect) is PickupEffect}
    from weapon import native_tower_shield_plant
    picked_up_tower_shields={identity for identity in picked_up_ids
        if type(objects.get(identity)) is WeaponInstance
        and native_tower_shield_plant(objects[identity]) is not None}
    views={}
    for key,view in candidate.pre_action_snapshot.entities.items():
        if view.category=='being':
            skills=objects[key].current.skills
            view=replace(view,data=MappingProxyType(dict(view.data,skills=freeze(skills.skills),weapon_skills=freeze(skills.weapon_skills))))
        views[key]=view
    capture_practice_inputs(encounter.universe,objects,views)
    for key in candidate.supported_candidate.objective.subjects:
        if type(objects[key]) is StatisticalGroup:_frozen_group(objects[key])
    for identity,handle in _recipient_handles(encounter,candidate).items():
        if identity.role=='in_world_belief_ledger':_capture_belief(handle,handle.observer_id)
        elif identity.role=='observer_location_evidence':
            from observer_proposals import _capture_location_evidence
            _capture_location_evidence(handle,handle.observer_id)
        elif identity.role=='observer_object_evidence':
            _capture_object_evidence(handle,handle.observer_id)
    for update in candidate.projectile_updates:
        obj=objects[update.object_id]
        if (obj.spatial_state.position!=update.state.position
                or obj.__dict__.get('_projectile_flight') is not update.next_flight
                or obj.__dict__.get('_atomic_projectile_history',())[-1] is not update.state):
            raise PublicationRejected('projectile boundary post-write consistency failed')
    for row in candidate.supported_candidate.boundary.effects.values():
        effect=row.effect
        if type(effect) is ProjectileReleaseEffect:
            obj=objects[effect.target_id]
            actor=objects[candidate.supported_candidate.boundary.actions[effect.source_action_id].actor_id]
            if (obj.spatial_state.position!=CartesianPosition(*effect.release_position)
                    or obj.__dict__.get('_projectile_flight') is None
                    or obj.__dict__.get('_projectile_flight').source_action_id!=effect.source_action_id
                    or effect.target_id in actor.possessions):
                raise PublicationRejected('projectile release post-write consistency failed: '
                    f'position={obj.spatial_state.position!r}, flight={obj.__dict__.get("_projectile_flight")!r}, '
                    f'possessed={effect.target_id in actor.possessions}')
            if type(obj) is WeaponInstance and (effect.target_id in actor.weapons
                    or effect.target_id in actor.current.body_parts.values()
                    or obj.parent_container_id is not None):
                raise PublicationRejected('thrown weapon release retained native hand or container custody')
        elif type(effect) is PickupEffect:
            obj=objects[effect.object_id]
            actor=objects[effect.target_id]
            if (actor.possessions.count(effect.object_id)!=1
                    or obj.parent_container_id!=actor.id or obj.spatial_state is not None
                    or any(actor.current.body_parts.get(hand)!=effect.object_id
                           for hand in effect.hands)
                    or (type(obj) is WeaponInstance
                        and (actor.weapons.count(effect.object_id)!=1
                             or effect.object_id not in actor.current.body_parts.values()))
                    or any(effect.object_id in tuple(getattr(other,name,()) or ())
                           for key,other in objects.items() if type(other) is BeingInstance
                           and other is not actor for name in ('possessions','weapons','body_parts','armor'))):
                raise PublicationRejected('Pick up custody post-write consistency failed')
            if (effect.object_id in picked_up_tower_shields
                    and (obj.current.tags.get('universe.tower_shield_plant') is not None
                         or obj.geometry is not None or obj.visual_occlusion is not None)):
                raise PublicationRejected('Pick up failed to clear planted tower-shield cover state')
        elif type(effect) is ReadyWeaponEffect:
            obj=objects[effect.object_id]
            actor=objects[effect.target_id]
            if (actor.weapons.count(effect.object_id)!=1
                    or actor.current.body_parts.get(effect.hand)!=effect.object_id
                    or actor.possessions.count(effect.object_id)!=1
                    or obj.parent_container_id!=actor.id or obj.spatial_state is not None
                    or sum(value==effect.object_id for value in actor.current.body_parts.values())!=1
                    or any(effect.object_id in tuple(getattr(other,name,()) or ())
                           for key,other in objects.items() if type(other) is BeingInstance
                           and other is not actor for name in ('possessions','weapons','body_parts','armor'))):
                raise PublicationRejected('Ready weapon identity/custody post-write consistency failed')
        elif type(effect) is ShieldEquipmentEffect:
            obj=objects[effect.object_id]
            actor=objects[effect.target_id]
            if effect.operation=='plant':
                from spatial.geometry import OrientedPanel
                from spatial.occlusion import VisualOcclusion
                from weapon import native_tower_shield_plant
                record=native_tower_shield_plant(obj)
                if (effect.object_id in actor.possessions or obj.parent_container_id is not None
                        or obj.get_position() is None or type(obj.geometry) is not OrientedPanel
                        or obj.geometry.facing!=effect.facing
                        or obj.visual_occlusion!=VisualOcclusion(1.0)
                        or record is None or record['owner_id']!=actor.id
                        or record['facing']!=effect.facing):
                    raise PublicationRejected('Tower shield plant post-write consistency failed')
            elif effect.operation=='orient':
                from spatial.geometry import OrientedPanel
                from weapon import native_tower_shield_plant
                record=native_tower_shield_plant(obj)
                if (record is None or record['owner_id']!=actor.id
                        or record['facing']!=effect.facing
                        or type(obj.geometry) is not OrientedPanel
                        or obj.geometry.facing!=effect.facing):
                    raise PublicationRejected('Tower shield orientation post-write consistency failed')
            elif (actor.possessions.count(effect.object_id)!=1
                    or obj.parent_container_id!=actor.id or obj.spatial_state is not None):
                raise PublicationRejected('Shield custody post-write consistency failed')
            elif effect.operation=='don':
                if (actor.weapons.count(effect.object_id)!=1
                        or actor.current.body_parts.get(effect.hand)!=effect.object_id):
                    raise PublicationRejected('Don Shield equipment post-write consistency failed')
            elif (effect.object_id in actor.weapons
                    or actor.current.body_parts.get(effect.hand) is not None):
                raise PublicationRejected('Remove Shield equipment post-write consistency failed')
        elif type(effect) is ReadyPreparationEffect:
            from weapon import (native_ready_preparation, native_repeating_crossbow_magazine,
                                native_crossbow_load)
            if effect.motion == 'reload':
                source=encounter.universe.event_history.get(effect.source_action_id)
                magazine=native_repeating_crossbow_magazine(objects[effect.object_id])
                if (magazine is None or magazine['owner_id']!=effect.target_id
                        or magazine['ammunition_ids']!=tuple(getattr(source,'ammunition_ids',()))
                        or magazine['loaded_at']!=candidate.boundary
                        or magazine['reload_action_id']!=effect.source_action_id):
                    raise PublicationRejected('Repeating crossbow reload post-write consistency failed')
                continue
            if effect.motion == 'load':
                loaded = native_crossbow_load(objects[effect.object_id])
                if (loaded is None or loaded['ammunition_id'] != effect.nocked_ammunition_id
                        or loaded['loaded_at'] != candidate.boundary
                        or loaded['load_action_id'] != effect.source_action_id):
                    raise PublicationRejected('Crossbow Load post-write consistency failed')
                continue
            preparation=native_ready_preparation(objects[effect.object_id])
            if (preparation is None or preparation['owner_id']!=effect.target_id
                    or preparation['motion']!=effect.motion
                    or preparation['ready_action_id']!=effect.source_action_id
                    or preparation['completed_at']!=candidate.boundary
                    or preparation['readying_seconds']!=effect.readying_seconds
                    or preparation.get('pole_set', False)!=effect.pole_set):
                raise PublicationRejected('Ready preparation post-write consistency failed')
            if effect.motion == 'nock':
                arrow = objects.get(effect.nocked_ammunition_id)
                if (preparation.get('nocked_ammunition_id') != effect.nocked_ammunition_id
                        or type(arrow) is not ObjectInstance
                        or arrow.parent_container_id != effect.target_id
                        or effect.nocked_ammunition_id not in objects[effect.target_id].current.body_parts.values()):
                    raise PublicationRejected('Nock did not retain the same arrow in the operating Being hand')
        elif type(effect) is PositionEffect:
            target=objects.get(effect.target_id)
            if (type(target) is not BeingInstance or target.get_position() is None
                    or target.get_position().as_tuple()!=effect.position):
                raise PublicationRejected('Charge-Overrun position post-write consistency failed')
        elif type(effect) is PullMotionEffect:
            target = objects.get(effect.target_id)
            if (type(target) not in (BeingInstance, ObjectInstance, WeaponInstance, ArmorInstance)
                    or target.spatial_state is None
                    or (type(target) is not BeingInstance and target.parent_container_id is not None)
                    or tuple(target.spatial_state.velocity_m_s) != tuple(effect.velocity_m_s)):
                raise PublicationRejected('Pull velocity post-write consistency failed')
            for identity, velocity in effect.coupled_velocities:
                member = objects.get(identity)
                if (type(member) is not BeingInstance or member.spatial_state is None
                        or tuple(member.spatial_state.velocity_m_s) != tuple(velocity)):
                    raise PublicationRejected('coupled Pull velocity post-write consistency failed')
        elif type(effect) is BullRushMotionEffect:
            attacker = objects.get(effect.attacker_id)
            defender = objects.get(effect.target_id)
            if (type(attacker) is not BeingInstance or type(defender) is not BeingInstance
                    or attacker.spatial_state is None or defender.spatial_state is None
                    or tuple(attacker.spatial_state.velocity_m_s) != tuple(effect.attacker_velocity_m_s)
                    or tuple(defender.spatial_state.velocity_m_s) != tuple(effect.defender_velocity_m_s)):
                raise PublicationRejected('Bull Rush momentum post-write consistency failed')
        elif type(effect) is InSituPositionEffect:
            target=objects.get(effect.target_id)
            current=(None if type(target) is not BeingInstance else
                target.hex_facing if effect.kind=='facing' else target.get_posture())
            if current!=effect.value:
                raise PublicationRejected('in-situ position post-write consistency failed')
        elif type(effect) is ReadyConsumptionEffect:
            from weapon import native_ready_preparation
            if native_ready_preparation(objects[effect.object_id]) is not None:
                raise PublicationRejected('Ready consumption post-write consistency failed')
    if candidate.adult_member_candidate is not None:
        operation,group,being,member,slot=plan.adult_realization
        objects=encounter.universe.object_registry.object_instances
        if (objects.get(operation.member_id) is not being
                or group._realized_beings.get(operation.member_id) is not being
                or group._members.get(slot)!=member
                or operation.member_id not in group._motion_attached_native_ids
                or encounter.being_list.count(operation.member_id)!=1
                or operation.member_id in encounter.non_being_object_list
                or operation.member_id in encounter.awareness
                or group.__dict__.get('_counts')!=dict(operation.formation_counts)
                or operation.member_id in candidate.pre_action_snapshot.entities
                or operation.first_eligible_boundary!=candidate.boundary+1):
            raise PublicationRejected('adult-member realization post-write consistency failed')
        if operation.request.reproductive_person_id is not None:
            reproduction=encounter.universe._reproduction_group_registry
            from reproduction_being_bridge import _definition_signature
            request_key=operation.request.reproduction_request_key
            record=reproduction._native_being_requests.get(request_key)
            if (reproduction._native_beings_by_person_id.get(operation.member_id) is not being
                    or record is None or record.being is not being
                    or record.person_id!=operation.member_id
                    or record.request_key!=request_key
                    or record.normalized_request!=(being.id,being.name,
                                                   _definition_signature(being.original))):
                raise PublicationRejected('native reproductive identity post-write consistency failed')
            reproduction._assert_consistent()


def _without_fault(read_set):
    return tuple((name,tuple((key,None if key=='boundary_fault' else value) for key,value in token)
        if name=='encounter' else token) for name,token in read_set)


def publish_interval_candidate(encounter,candidate,*,ownership=None,rng_state=None,rng_owner=None,
                               _fail_after=None,_rollback_fail_at=None):
    """Explicit opt-in, issued-candidate-only, one-interval publication.

    Private fault controls are data-only test points, never callbacks. All
    validation/plan errors before the first application leave no fault latch.
    """
    _owned(encounter,ownership)
    from transactional_progression import validate_publication_entry
    validate_publication_entry(encounter,ownership)
    if _fail_after is not None and (type(_fail_after) is not str or _fail_after not in PHASES):raise PublicationRejected('unknown fault-injection phase')
    if _rollback_fail_at is not None and (type(_rollback_fail_at) is not int or _rollback_fail_at<0):raise PublicationRejected('invalid inverse fault point')
    issued=_ISSUED_CANDIDATES.get(id(candidate))
    if type(candidate) is not IntervalCandidate or issued is None or issued() is not candidate:
        raise PublicationRejected('foreign, consumed or non-issued interval candidate')
    # Build the detached inverse plan first, then validate once immediately
    # before the first write. _make_plan is read-only; validating both before
    # and after it repeated the full authoritative read-set walk (including
    # append-only history identity fences) without closing an additional
    # mutation window. The post-application consistency check below remains.
    plan,receipt=_make_plan(encounter,candidate,rng_owner)
    from encounter_inspection import fingerprint
    receipt_fingerprint=fingerprint(receipt)
    # Build the complete inverse plan before mutation, then repeat dependencies
    # under the same ownership. No check-then-write window for coordinated users.
    validate_interval_candidate(encounter,candidate,rng_state=rng_state,rng_owner=rng_owner)
    global _PUBLISHING
    _PUBLISHING=True;phase='movement'
    try:
        for phase in PHASES:
            plan.apply_phase(phase)
            if phase=='consistency':
                _committed_consistency(encounter,candidate,plan)
            if phase=='mark_committed':plan.verify()
            if phase==_fail_after:raise RuntimeError('injected publication failure after '+phase)
        _COMMITTED_RECEIPTS[id(receipt)]=(weakref.ref(receipt,lambda ref,key=id(receipt):_COMMITTED_RECEIPTS.pop(key,None)),
            weakref.ref(encounter),receipt_fingerprint)
        _ISSUED_CANDIDATES.pop(id(candidate),None)
        return receipt
    except BaseException as original:
        try:errors=plan.rollback(_rollback_fail_at)
        except BaseException as rollback_failure:errors=[f'inverse journal runner failed: {type(rollback_failure).__name__}: {rollback_failure}']
        try:
            if _read_set(encounter)!=candidate.start_checkpoint.read_set:errors.append('restored authority differs from starting checkpoint')
            if _rng_input(encounter,rng_state,rng_owner)!=(candidate.provisional_rng.role,candidate.provisional_rng.owner_identity,candidate.provisional_rng.before):errors.append('RNG restoration mismatch')
        except BaseException as verification:errors.append(f'rollback verification failed: {verification}')
        token=f'{encounter.id}/publication-fault/{next(_COUNTER)}'
        diagnostic={'kind':'atomic_publication','boundary':candidate.boundary,'last_processed':candidate.start_checkpoint.last_processed_boundary,
            'phase':phase,'error':type(original).__name__,'message':str(original),'rollback':'failed' if errors else 'restored','recovery_token':token}
        encounter.__dict__['boundary_fault']=diagnostic
        _FAULTS[id(encounter)]=_FailureState(weakref.ref(encounter),candidate,dict(diagnostic),token,not errors)
        _ISSUED_CANDIDATES.pop(id(candidate),None)
        if errors:_EMERGENCIES[id(encounter.universe)]=(weakref.ref(encounter.universe),token)
        cls=RollbackIntegrityFailure if errors else PublicationFailure
        raise cls(original,phase,token,errors) from original
    finally:_PUBLISHING=False


def _register_quarantined_movement_import(encounter, receipt, rng_owner, *, authority):
    """Register one exact imported 0->1 Arena movement receipt for inspection only.

    This is a restoration-owner hook, not an issuance API for callers. It never
    publishes an interval and accepts only an already reconstructed, quarantined
    graph with two Target-owned Being rows and no Actions/effects.
    """
    from checkpoint_restore_preparation import _MOVEMENT_IMPORT_AUTHORITY
    from encounter_inspection import (CommittedBoundaryRecord, fingerprint)
    from transactional_progression import is_quarantined
    from encounter import Encounter
    from being import BeingInstance
    from action_settlement import TargetCandidate
    from checkpoint_adapters import _movement_activation_state, CheckpointRejected
    from atomic_publication import RNGCursor, TargetIntervalRecord, PublishedInterval

    def need(value, message):
        if not value:
            raise PublicationRejected(message)

    need(authority is _MOVEMENT_IMPORT_AUTHORITY,
         'quarantined movement receipt import is restoration-owner controlled')
    need(type(encounter) is Encounter and is_quarantined(encounter)
         and type(receipt) is PublishedInterval and type(rng_owner) is RNGCursor,
         'quarantined native Encounter, receipt and exclusive RNG cursor are required')
    need(encounter.start_time == 0 and encounter.time == 1
         and encounter.last_processed_boundary == 1
         and encounter._coordinator_time == 1 and encounter._interval_start == 1,
         'only the committed 0-to-1 Arena movement boundary may be imported')
    try:
        activation = _movement_activation_state(encounter)
    except CheckpointRejected as exc:
        raise PublicationRejected(f'inconsistent Arena movement activation: {exc}') from exc
    need(activation is encounter.arena_movement_activation,
         'native Arena movement activation is not bound to this Encounter')
    entity_ids = tuple(sorted(tuple(encounter.being_list) + tuple(encounter.non_being_object_list)))
    history = object.__getattribute__(encounter, '__dict__').get('_atomic_interval_history')
    from native_live_history import AppendOnlyHistory
    need(type(history) in (list, AppendOnlyHistory) and tuple(history) == (receipt,)
         and receipt.encounter_id == encounter.id and receipt.boundary == 1
         and receipt.committed is True and not receipt.action_ids
         and not receipt.effect_ids and not receipt.notification_intents
         and tuple(receipt.rng_state) == tuple(rng_owner.state),
         'imported PublishedInterval differs from the recorded movement-only event')
    meta = receipt.inspection
    need(type(meta) is CommittedBoundaryRecord and meta.start == 0 and meta.end == 1
         and not meta.actions and not meta.action_anchors and not meta.effects
         and not meta.objective and not meta.objective_use and not meta.recipients
         and not meta.starts and set(meta.participants) == set(entity_ids)
         and set(meta.entities) == set(entity_ids)
         and set(meta.target_anchors) == set(entity_ids),
         'imported committed inspection record has unsupported Action/Target coverage')
    need(set(entity_ids) == set(meta.target_anchors) and len(encounter.being_list) == 2,
         'imported Target anchors do not cover exactly the registered Encounter entities')
    registry = encounter.universe.object_registry.object_instances
    for entity_id in entity_ids:
        entity = registry.get(entity_id)
        category = ('being' if type(entity) is BeingInstance else
                    'weapon' if type(entity) is WeaponInstance else
                    'armor' if type(entity) is ArmorInstance else
                    'object' if type(entity) is ObjectInstance else None)
        need(category is not None and entity.id == entity_id,
             'movement Target owner is not a supported registered native Entity')
        storage = object.__getattribute__(entity, '__dict__').get('_atomic_target_history')
        need(type(storage) is list and len(storage) == 1
             and type(storage[0]) is TargetIntervalRecord
             and storage[0].encounter_id == encounter.id and storage[0].boundary == 1
             and type(storage[0].state) is TargetCandidate
             and storage[0].state.target_id == entity_id
             and storage[0].state.category == category,
             'imported Target history is missing, duplicated or misowned')
        record = storage[0]
        anchor = meta.target_anchors[entity_id]
        expected = (id(entity), id(entity.current), id(entity.spatial_state),
                    id(storage), id(record), fingerprint(record))
        need(type(anchor) is tuple and anchor == expected,
             'imported Target anchor differs from its newly materialized native identities')
    key = id(receipt)
    need(key not in _COMMITTED_RECEIPTS,
         'imported receipt identity collides with an existing process-local receipt')
    receipt_fingerprint = fingerprint(receipt)
    _COMMITTED_RECEIPTS[key] = (
        weakref.ref(receipt, lambda ref, key=key: _COMMITTED_RECEIPTS.pop(key, None)),
        weakref.ref(encounter), receipt_fingerprint)
    return receipt_fingerprint


def _register_quarantined_movement_chain_import(encounter, receipts, rng_owner, *, authority):
    """Register only the validated consecutive Action-free movement prefix."""
    from checkpoint_restore_preparation import _MOVEMENT_IMPORT_AUTHORITY
    from encounter_inspection import CommittedBoundaryRecord, fingerprint
    from transactional_progression import is_quarantined
    from encounter import Encounter
    from being import BeingInstance
    from action_settlement import TargetCandidate
    from checkpoint_adapters import _movement_activation_state, CheckpointRejected
    from atomic_publication import RNGCursor, TargetIntervalRecord, PublishedInterval

    def need(value, message):
        if not value:
            raise PublicationRejected(message)

    need(authority is _MOVEMENT_IMPORT_AUTHORITY,
         'movement receipt-chain import is restoration-owner controlled')
    need(type(encounter) is Encounter and is_quarantined(encounter)
         and type(receipts) is tuple and 2 <= len(receipts) <= 4096
         and all(type(row) is PublishedInterval for row in receipts)
         and type(rng_owner) is RNGCursor,
         'quarantined Encounter, two receipts and exclusive RNG cursor are required')
    boundary_count = len(receipts)
    need(encounter.start_time == 0 and encounter.time == boundary_count
         and encounter.last_processed_boundary == boundary_count
         and encounter._coordinator_time == boundary_count
         and encounter._interval_start == boundary_count
         and tuple(encounter.__dict__.get('_atomic_interval_history', ())) == receipts,
         'movement receipt chain differs from Encounter committed chronology')
    try:
        activation = _movement_activation_state(encounter)
    except CheckpointRejected as exc:
        raise PublicationRejected(f'inconsistent Arena movement activation: {exc}') from exc
    need(activation is encounter.arena_movement_activation
         and activation.time == 0 and activation.movement_decision_id,
         'initial movement activation is missing or inconsistent')
    entity_ids = tuple(sorted(tuple(encounter.being_list) + tuple(encounter.non_being_object_list)))
    metas = []
    for index, receipt in enumerate(receipts):
        boundary = index + 1
        meta = receipt.inspection
        need(receipt.encounter_id == encounter.id and receipt.boundary == boundary
             and receipt.committed is True and not receipt.action_ids
             and not receipt.effect_ids and not receipt.notification_intents
             and type(meta) is CommittedBoundaryRecord and meta.start == boundary - 1
             and meta.end == boundary and not meta.actions and not meta.action_anchors
             and not meta.effects and not meta.objective and not meta.objective_use
             and not meta.recipients and not meta.starts
             and set(meta.participants) == set(entity_ids)
             and set(meta.entities) == set(entity_ids)
             and set(meta.target_anchors) == set(entity_ids),
             'movement receipt or its committed inspection record is invalid')
        if boundary == boundary_count:
            need(tuple(receipt.rng_state) == tuple(rng_owner.state),
                 'latest movement receipt RNG differs from the exclusive cursor')
        metas.append(meta)
    need(len(encounter.being_list) == 2, 'exactly two movement participants are required')
    registry = encounter.universe.object_registry.object_instances
    for entity_id in entity_ids:
        entity = registry.get(entity_id)
        category = ('being' if type(entity) is BeingInstance else
                    'weapon' if type(entity) is WeaponInstance else
                    'armor' if type(entity) is ArmorInstance else
                    'object' if type(entity) is ObjectInstance else None)
        need(category is not None and entity.id == entity_id,
             'movement Target owner is not a supported registered native Entity')
        storage = entity.__dict__.get('_atomic_target_history')
        need(type(storage) is list and len(storage) == boundary_count,
             'movement Target history must contain the complete owned receipt prefix')
        for index, record in enumerate(storage):
            boundary = index + 1
            need(type(record) is TargetIntervalRecord and record.encounter_id == encounter.id
                 and record.boundary == boundary and type(record.state) is TargetCandidate
                 and record.state.target_id == entity_id and record.state.category == category,
                 'movement Target record is missing, duplicated or misowned')
            anchor = metas[index].target_anchors.get(entity_id)
            expected = (id(entity), id(entity.current), id(entity.spatial_state),
                        id(storage), id(record), fingerprint(record))
            need(type(anchor) is tuple and anchor == expected,
                 'movement Target anchor differs from the reconstructed native record')
    keys = tuple(id(row) for row in receipts)
    need(len(set(keys)) == len(receipts) and not set(keys).intersection(_COMMITTED_RECEIPTS),
         'movement receipt identity collides with an existing process-local receipt')
    fingerprints = tuple(fingerprint(row) for row in receipts)
    for receipt, receipt_fingerprint in zip(receipts, fingerprints):
        key = id(receipt)
        _COMMITTED_RECEIPTS[key] = (
            weakref.ref(receipt, lambda ref, key=key: _COMMITTED_RECEIPTS.pop(key, None)),
            weakref.ref(encounter), receipt_fingerprint)
    return fingerprints


def _unregister_quarantined_movement_import(encounter, receipt, *, authority):
    """Rollback an unexposed restoration graph after a later private bind fails."""
    from checkpoint_restore_preparation import _MOVEMENT_IMPORT_AUTHORITY
    if authority is not _MOVEMENT_IMPORT_AUTHORITY:
        raise PublicationRejected('quarantined movement rollback is restoration-owner controlled')
    receipts = receipt if type(receipt) is tuple else (receipt,)
    for row in receipts:
        entry = _COMMITTED_RECEIPTS.get(id(row))
        if entry is not None and entry[0]() is row and entry[1]() is encounter:
            _COMMITTED_RECEIPTS.pop(id(row), None)


def _register_arena_restored_receipts(encounter, authority):
    """Restoration-owner import of an exact generated-Arena receipt chain."""
    if authority is not _ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise PublicationRejected('Arena receipt import is restoration-owner controlled')
    from encounter import Encounter
    from encounter_inspection import CommittedBoundaryRecord, fingerprint
    if type(encounter) is not Encounter:
        raise PublicationRejected('native Arena Encounter is required')
    history = encounter.__dict__.get('_atomic_interval_history')
    from native_live_history import AppendOnlyHistory
    if type(history) not in (list, AppendOnlyHistory):
        raise PublicationRejected('native Arena receipt history is malformed')
    if not history:
        return ()
    origin_boundary = math.floor(encounter.start_time)
    if (len(history) > 4096
            or encounter.time != origin_boundary + len(history)
            or encounter.last_processed_boundary != encounter.time
            or encounter._coordinator_time != encounter.time
            or encounter._interval_start != encounter.time):
        raise PublicationRejected('native Arena receipt chronology is inconsistent '
            f'(start={encounter.start_time!r}, time={encounter.time!r}, '
            f'cursor={encounter.last_processed_boundary!r}, coordinator={encounter._coordinator_time!r}, '
            f'interval={encounter._interval_start!r}, receipts={len(history)})')
    previous = origin_boundary
    for boundary, receipt in enumerate(history, origin_boundary + 1):
        if (type(receipt) is not PublishedInterval or receipt.encounter_id != encounter.id
                or receipt.boundary != boundary or receipt.committed is not True
                or type(receipt.inspection) is not CommittedBoundaryRecord
                or receipt.inspection.start != previous
                or receipt.inspection.end != boundary
                or tuple(receipt.action_ids) != tuple(receipt.inspection.actions)
                or tuple(receipt.effect_ids) != tuple(receipt.inspection.effects)):
            raise PublicationRejected('native Arena receipt chain is incomplete or inconsistent')
        previous = boundary
    keys = tuple(id(row) for row in history)
    if len(set(keys)) != len(keys) or set(keys).intersection(_COMMITTED_RECEIPTS):
        raise PublicationRejected('native Arena receipt identity collides with current process state')
    import weakref
    fingerprints = tuple(fingerprint(row) for row in history)
    for receipt, stamp in zip(history, fingerprints):
        key = id(receipt)
        _COMMITTED_RECEIPTS[key] = (
            weakref.ref(receipt, lambda ref, key=key: _COMMITTED_RECEIPTS.pop(key, None)),
            weakref.ref(encounter), stamp)
    return fingerprints


def _unregister_arena_restored_receipts(encounter, authority):
    if authority is not _ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise PublicationRejected('Arena receipt rollback is restoration-owner controlled')
    for receipt in encounter.__dict__.get('_atomic_interval_history', ()):
        row = _COMMITTED_RECEIPTS.get(id(receipt))
        if row is not None and row[0]() is receipt and row[1]() is encounter:
            _COMMITTED_RECEIPTS.pop(id(receipt), None)


def _register_arena_restored_disarm_landings(encounter, authority):
    if authority is not _ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise PublicationRejected('Disarm landing import is restoration-owner controlled')
    from encounter_inspection import DisarmLandingReceipt, fingerprint
    from arena_hex_map import layout_from_encounter_map, HexAddress
    from weapon import native_pending_disarm_landing
    rows=encounter.__dict__.get('_disarm_landing_receipts')
    if type(rows) is not list:raise PublicationRejected('native Disarm landing history is malformed')
    prepared=[]
    for receipt in rows:
        if type(receipt) is not DisarmLandingReceipt:
            raise PublicationRejected('native Disarm landing receipt type is unsupported')
        source=encounter.universe.get_event_by_id(receipt.source_action_id)
        obj=encounter.universe.get_object_by_id(receipt.target_id)
        layout=layout_from_encounter_map(encounter.map)
        origin=HexAddress(*receipt.origin_cell);landing=HexAddress(*receipt.landing_cell)
        if (source is None or getattr(source.resolution,'outcome',None)!='landing_choice_pending'
                or source.actor_id!=receipt.actor_id or source.target_id!=receipt.owner_id
                or source.disarm_weapon_id!=receipt.target_id or type(obj) is not WeaponInstance
                or native_pending_disarm_landing(obj) is not None or layout is None
                or not layout.contains(origin) or not layout.contains(landing)
                or receipt.margin<=0 or receipt.maximum_landing_hexes!=receipt.margin//3
                or layout.distance(origin,landing)>receipt.maximum_landing_hexes
                or layout.center_position(landing,0.0).as_tuple()!=receipt.position
                or obj.parent_container_id is not None or obj.get_position()!=CartesianPosition(*receipt.position)
                or receipt.boundary>encounter.last_processed_boundary):
            raise PublicationRejected('native Disarm landing receipt contradicts its Action, map or Object')
        prepared.append((id(receipt),receipt,fingerprint(receipt)))
    if len({key for key,_,_ in prepared})!=len(prepared):
        raise PublicationRejected('duplicate native Disarm landing receipt identity')
    for key,receipt,digest in prepared:
        _DISARM_LANDING_RECEIPTS[key]=(weakref.ref(receipt,
            lambda ref,key=key:_DISARM_LANDING_RECEIPTS.pop(key,None)),weakref.ref(encounter),digest)


def _unregister_arena_restored_disarm_landings(encounter, authority):
    if authority is not _ARENA_RESTORED_RECEIPT_AUTHORITY:
        raise PublicationRejected('Disarm landing rollback is restoration-owner controlled')
    for receipt in encounter.__dict__.get('_disarm_landing_receipts',()):
        row=_DISARM_LANDING_RECEIPTS.get(id(receipt))
        if row is not None and row[0]() is receipt and row[1]() is encounter:
            _DISARM_LANDING_RECEIPTS.pop(id(receipt),None)


def recover_interval_publication(encounter,recovery_token,*,ownership=None,rng_state=None,rng_owner=None):
    """Acknowledge a restored fault only; never replay or repair a broken graph.

    Correct the code/injection cause first. Recovery checks the exact restored
    checkpoint. Apply any desired input correction AFTER this acknowledgement,
    then stage a fresh candidate explicitly. No automatic retry is performed.
    """
    _owned(encounter,ownership)
    if type(recovery_token) is not str:raise PublicationRejected('native recovery token required')
    fault=_FAULTS.get(id(encounter))
    if fault is None or fault.encounter() is not encounter or recovery_token!=fault.token:
        raise PublicationRejected('unknown or foreign controlled-recovery token')
    if not fault.restored or _emergency(encounter.universe):
        raise PublicationOwnershipError('rollback integrity emergency requires external repair; no automatic recovery')
    if encounter.boundary_fault!=fault.diagnostic:raise PublicationRejected('fault diagnostic was altered')
    candidate=fault.candidate
    if (_without_fault(_read_set(encounter))!=candidate.start_checkpoint.read_set
        or _rng_input(encounter,rng_state,rng_owner)!=(candidate.provisional_rng.role,candidate.provisional_rng.owner_identity,candidate.provisional_rng.before)):
        raise PublicationRejected('restored checkpoint changed; recovery refused')
    _guard_methods()
    encounter.__dict__['boundary_fault']=None
    del _FAULTS[id(encounter)]
    return candidate.start_checkpoint
