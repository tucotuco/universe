"""Inactive native Action evaluation boundary (Universe 4 Increment 4).

Capture only at a caller-owned post-movement/pre-action integer fence. Nothing
here advances time, dispatches live resolvers, publishes effects, or commits RNG.
Exact native adapters are deliberate: this is not a Python extension sandbox.
"""
from dataclasses import dataclass, field, fields, replace
import math
import random
from types import MappingProxyType
from archery_catalog import siege_engine_profile_for

from action_calculations import (attack_hits, saving_throw, hit_outcome,
    armor_impact, armor_penetration_profile, shield_impact, damage_path,
    check_succeeds, run_outcome,
    defense_succeeds, melee_path_status)
from utils import experience_level, saving_throw_experience_modifier
from spatial.state import CartesianPosition, SpatialState
from spatial.geometry import Sphere, AxisAlignedBox, OrientedPanel
from spatial.occlusion import VisualOcclusion
from spatial.visibility import trace_sightline, trace_physical_path


class UnsupportedEvaluation(TypeError):
    """No reviewed pure adapter; no extension callback has been invoked."""


class EvaluationIntegrityError(ValueError):
    """Contradictory/corrupt native data, distinct from a gameplay outcome."""


def _timing_adjustment(strategy):
    value = strategy.get('timing', 0)
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise EvaluationIntegrityError('invalid native timing strategy')
    return math.floor((-1 + math.sqrt(1 + 8 * value)) / 2)


def freeze(value, _active=None):
    """Detach data without deepcopy/reduce/serialization extension callbacks."""
    from native_live_history import AppendOnlyHistory, HistoryPrefixView
    if type(value) is AppendOnlyHistory:
        return tuple(freeze(x, _active) for x in value)
    if type(value) is HistoryPrefixView:
        return value
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise EvaluationIntegrityError('non-finite evaluation data')
        return value
    if type(value) in (list, tuple, set, frozenset, dict, MappingProxyType):
        active=set() if _active is None else _active
        identity=id(value)
        if identity in active:
            raise EvaluationIntegrityError('cyclic nested evaluation data')
        active.add(identity)
        try:
            if type(value) in (list, tuple):
                return tuple(freeze(x, active) for x in value)
            if type(value) in (set, frozenset):
                return frozenset(freeze(x, active) for x in value)
            return MappingProxyType({freeze(k, active): freeze(v, active)
                                     for k, v in value.items()})
        finally:
            active.remove(identity)
    raise UnsupportedEvaluation('opaque nested evaluation data')


def freeze_named_data(value):
    """Freeze a named state projection with mapping order made canonical.

    This is used only for evaluator/inspection data whose dictionaries are
    keyed facts, not ordered native collections. Native persistence retains
    the source object's own representation and ordering.
    """
    if type(value) in (dict, MappingProxyType):
        if any(type(key) is not str for key in value):
            return freeze(value)
        return MappingProxyType({key:freeze_named_data(value[key])
                                 for key in sorted(value)})
    if type(value) in (list, tuple):
        return tuple(freeze_named_data(item) for item in value)
    if type(value) in (set, frozenset):
        return frozenset(freeze_named_data(item) for item in value)
    return freeze(value)


def native_data(value, classes):
    if type(value) not in classes:
        raise UnsupportedEvaluation('unreviewed native read adapter')
    data = object.__getattribute__(value, '__dict__')
    if any(callable(x) for x in data.values()):
        raise UnsupportedEvaluation('instance callback override requires a reviewed adapter')
    return data


def position(value):
    if value is None:
        return None
    data = native_data(value, (CartesianPosition,))
    return CartesianPosition(*(freeze(data[k]) for k in ('x', 'y', 'z')))


@dataclass(frozen=True)
class EntityView:
    id: str
    category: str
    hp: float
    obj_type: str
    position: CartesianPosition | None
    geometry: object
    visual_occlusion: object
    data: object
    physical_path_role: str = 'physical_entity'

    def get_position(self):
        return self.position

    def segment_intersection(self, start, end):
        return None if self.geometry is None or self.position is None else self.geometry.segment_interval(start, end, self.position)


@dataclass(frozen=True)
class ActionView:
    id: str
    family: str
    actor_id: str
    target_id: str | None
    instrument_id: str | None
    start: float
    nominal_end: float
    boundary: int
    priority: int
    order: int
    lifecycle: str
    data: object


@dataclass(frozen=True)
class EvaluationSnapshot:
    encounter_id: str
    boundary: int
    difficulty: float
    entities: object
    participant_ids: tuple
    actions: object
    awareness: object
    fatigue: object
    physiology: object
    rng_state: tuple
    schema: str = 'native-action-proposals-v1-inactive'
    practice_inputs: object = None
    objective_inputs: object = None
    omitted_objective_action_ids: tuple = ()
    imported_practice_dependency: object = None
    encounter_map: object = None
    physical_grips: tuple = ()
    grapple_controls: tuple = ()
    object_grips: tuple = ()
    pull_object_grips: tuple = ()
    moving_ids: tuple = ()
    motion_velocities_m_s: object = field(default_factory=lambda: MappingProxyType({}))
    pole_weapon_names: frozenset = frozenset()
    shield_allocations: tuple = ()
    attack_dc: int = 15

    def entity(self, identity):
        try:
            return self.entities[identity]
        except KeyError as exc:
            raise EvaluationIntegrityError('unknown Object identity') from exc

    def distance(self, first, second):
        if first not in self.participant_ids or second not in self.participant_ids:
            return None
        a, b = self.entity(first).position, self.entity(second).position
        return None if a is None or b is None else math.dist(a.as_tuple(), b.as_tuple())

    def path(self, first, second):
        distance = self.distance(first, second)
        if distance is None or distance == 0:
            return None
        return trace_sightline(self.entity(first).position, self.entity(second).position,
            ((key, self.entity(key)) for key in self.participant_ids), exclude_ids=(first, second))

    def physical_path(self, first, second):
        distance = self.distance(first, second)
        if distance is None or distance == 0:
            return None
        return trace_physical_path(self.entity(first).position, self.entity(second).position,
            ((key, entity) for key in self.participant_ids
             for entity in (self.entity(key),)
             if entity.data.get('parent_container_id') is None),
            exclude_ids=(first, second))

    def melee_physical_path(self, first, second):
        """Use Being and explicitly modeled Object geometry for melee."""
        distance = self.distance(first, second)
        if distance is None or distance == 0:
            return None
        return trace_physical_path(self.entity(first).position, self.entity(second).position,
            ((key, self.entity(key)) for key in self.participant_ids
             if self.entity(key).data.get('parent_container_id') is None
             and (self.entity(key).category == 'being'
                  or self.entity(key).geometry is not None)),
            exclude_ids=(first, second))

    def melee_status(self, action):
        from arena_hex_map import layout_from_encounter_map
        from action_calculations import melee_hex_path_status
        layout = layout_from_encounter_map(self.encounter_map)
        if layout is not None:
            source = self.entity(action.actor_id).position
            target = self.entity(action.target_id).position
            return melee_hex_path_status(source, target, action.data['reach'],
                self.melee_physical_path(action.actor_id, action.target_id), layout,
                self.entity(action.actor_id).data.get('hex_facing'))
        distance = self.distance(action.actor_id, action.target_id)
        path = self.melee_physical_path(action.actor_id, action.target_id) if distance is not None and 0 < distance <= action.data['reach'] else None
        return melee_path_status(distance, action.data['reach'], path)


def capture_snapshot(encounter, boundary, *, rng_state=None, _objective=False, _stage=None,
                     _restore_context=None, _decision_preflight=False):
    """Freeze the current state at an explicit, non-dispatching evaluation fence.

    Caller must first advance physical state to this boundary without resolving
    Actions. This inactive API never supplies that transaction coordinator.
    """
    from action import Action
    from activities import RunAction, SpotAction
    from melee_combat import MeleeStrike
    from melee_defense import MeleeDefense
    from encounter import Encounter
    from universe import Universe
    from being import BeingInstance, BeingDefinition
    from object import ObjectInstance, ObjectDefinition
    from weapon import WeaponInstance, WeaponDefinition
    from armor import ArmorInstance, ArmorDefinition
    from skill import Skills
    from states import States
    from abilities import Abilities
    from strategy import Strategy
    from exertion import Exertion
    from physical_fatigue import PhysicalFatigueState
    from encounter_fatigue_bridge import FrozenFatigueFrame
    from physiology_registry import PhysiologyRegistry
    from statistical_group import StatisticalGroup
    ed = native_data(encounter, (Encounter,))
    if _stage is not None:
        from interval_staging import _StagedReadFence
        if type(_stage) is not _StagedReadFence or _stage.encounter_identity != id(encounter) or _stage.boundary != boundary:
            raise EvaluationIntegrityError('invalid private interval read fence')
        ed = dict(ed, time=boundary, pending_action_list=_stage.pending_ids)
    elif _decision_preflight:
        if (type(_decision_preflight) is not bool or not _decision_preflight
                or ed['active_boundary'] is not None
                or ed['time'] != ed['last_processed_boundary']
                or boundary != ed['last_processed_boundary'] + 1):
            raise EvaluationIntegrityError('invalid next-boundary decision preflight')
        ed = dict(ed, time=boundary)
    if (type(boundary) is not int or boundary < 1 or ed['time'] != boundary
            or ed['_dispatching'] or ed.get('boundary_fault') is not None
            or ed['last_processed_boundary'] >= boundary):
        raise EvaluationIntegrityError('capture requires a current positive integer pre-action fence')
    world = ed['universe']
    native_data(world, (Universe,))
    # Native registry lookup only; no Action getter/universe lookup escapes.
    from object import ObjectRegistry
    from library import Library
    from weapon import WeaponDictionary
    wd = native_data(world, (Universe,))
    if _stage is not None:
        wd = dict(wd, event_history=_stage.events)
    registry = native_data(wd['object_registry'], (ObjectRegistry,))
    objects = registry['object_instances']
    if type(objects) is not dict or type(wd['event_history']) not in (dict, MappingProxyType):
        raise UnsupportedEvaluation('opaque registry mapping')
    weapon_dictionary = native_data(native_data(wd['library'], (Library,))['weapon_dictionary'], (WeaponDictionary,))
    if type(weapon_dictionary['objects']) is not dict:
        raise UnsupportedEvaluation('opaque weapon definitions')
    weapon_names = frozenset(freeze(tuple(weapon_dictionary['objects'])))
    shield_names = freeze(weapon_dictionary['object_categories']).get('Shields', ())
    participants = tuple(dict.fromkeys(freeze(ed['being_list']) + freeze(ed['non_being_object_list'])))
    actions = {}
    from activities import ThrowAction, ShootAction, PickUpAction, ReadyWeaponAction, ShieldEquipmentAction, ReadyPreparationAction, DelayAction
    families = {Action: 'combat', MeleeStrike: 'melee', MeleeDefense: 'defense',
                RunAction: 'run', SpotAction: 'spot', ThrowAction: 'throw',
                ShootAction: 'shoot', PickUpAction: 'pickup', ReadyWeaponAction: 'ready_weapon',
                ShieldEquipmentAction: 'shield_equipment',
                ReadyPreparationAction: 'ready_preparation', DelayAction: 'delay'}
    objective_actions = {}
    if _objective:
        from group_observation import ObserveGroupAction
        from history_conversation import AskAboutPastAction
        from statistical_group import StatisticalGroup
        from objective_reality import objective_action_data
        families.update({ObserveGroupAction: 'observe_group', AskAboutPastAction: 'history_request'})
    pending_ids = freeze(ed['pending_action_list'])
    from native_live_history import encounter_index, retained_defense_users
    ready_deflect_ids = frozenset(encounter_index(encounter, 'ready_deflect_action_ids', ()))
    ids = tuple(dict.fromkeys(pending_ids + freeze(ed['cancelled_action_list'])
                              + tuple(sorted(ready_deflect_ids))))
    for order, aid in enumerate(ids):
        action = wd['event_history'].get(aid)
        if type(action) not in families:
            raise UnsupportedEvaluation('Action family requires a pure adapter (Reality/evidence staging deferred)')
        action_data = object.__getattribute__(action, '__dict__')
        target = objects.get(action_data.get('target_id'))
        spot_group = (_objective and type(action) is SpotAction
                      and type(target) is StatisticalGroup
                      and action_data.get('group_fully_visible') is True)
        if _objective and (type(action) in (ObserveGroupAction, AskAboutPastAction) or spot_group):
            ad, objective = objective_action_data(action)
            objective_actions[aid] = objective
        else:
            ad = native_data(action, tuple(families))
        if _stage is not None:
            ad = dict(ad, **_stage.initialization.get(aid, {}))
        if type(ad['id']) is not str or ad['id'] != aid:
            raise EvaluationIntegrityError('Action identity mismatch')
        if ad['event_type'] not in (('swing', 'thrust', 'stun', 'subdue', 'touch', 'feint', 'coup de grace', 'strike object', 'break weapon', 'disarm', 'regrip object', 'grab', 'grab object', 'wrest', 'hold', 'break hold', 'release grip', 'grapple', 'grapple escape', 'takedown','reverse','pin','trip','bull rush','pull','overrun','end-run', 'change facing','change posture', 'parry', 'dodge', 'block', 'yield', 'deflect', 'run', 'search', 'spot', 'listen', 'throw', 'shoot', 'experimental bow shot', 'pick up', 'drop object', 'ready weapon', 'ready object', 'don shield', 'remove shield', 'plant tower shield', 'orient tower shield', 'delay') + (('observe_group', 'ask_about_past') if _objective else ())):
            raise UnsupportedEvaluation('unsupported base Action activity')
        finished = aid in ed['finished_action_list']
        if aid in ready_deflect_ids:
            resolution = ad.get('resolution')
            if (not finished or type(action) is not MeleeDefense
                    or ad['kind'] != 'deflect' or ad.get('target_action_id') is not None
                    or ad['parent_event_id'] != ed['id'] or ad['universe'] is not world
                    or type(resolution) is not ActionProposal or resolution.action_id != aid
                    or resolution.outcome != 'ready'):
                raise EvaluationIntegrityError('invalid committed Deflect readiness source')
        if aid in ed['cancelled_action_list'] and ad.get('_atomic_acknowledged_boundary') is not None:
            ack = ad['_atomic_acknowledged_boundary']
            from observer_proposals import LifecycleEffect
            from atomic_publication import PublishedInterval
            life, outcome = ad.get('_atomic_lifecycle'), ad.get('resolution')
            deadline = ad['end_time']
            history = ed.get('_atomic_interval_history', ())
            if (type(ack) is not int or ack < 1 or ack > ed['last_processed_boundary']
                    or type(deadline) not in (int,float) or not math.isfinite(deadline) or math.ceil(deadline) != ack
                    or type(life) is not LifecycleEffect or life.action_id != aid or life.source_action_id != aid
                    or life.boundary != ack or life.status != 'cancelled'
                    or type(outcome) is not ActionProposal or outcome.action_id != aid or outcome.outcome != 'interrupted'
                    or type(history).__name__ not in ('list', 'AppendOnlyHistory') or not any(type(record) is PublishedInterval and record.committed
                        and record.boundary == ack and aid in record.action_ids for record in history)):
                raise EvaluationIntegrityError('invalid or unbacked committed cancellation acknowledgement')
            continue
        if not finished and any(ad.get(k) is not None
                for k in ('resolution', 'combat_result', 'result')):
            raise EvaluationIntegrityError('Action already has a successful live result')
        book = object.__getattribute__(encounter, '__dict__').get('_choice_book')
        paused = bool(book is not None and book.is_paused(aid))
        # A newly started Action's interval initialization is authoritative
        # inside this detached common-boundary snapshot. The live ChoiceBook
        # deadline is not published until interval commit and can still show
        # the constructor's placeholder deadline (notably for timed Yield).
        staged_start = (_stage is not None and aid in _stage.initialization
                        and 'end_time' in _stage.initialization[aid])
        end = (ad['end_time'] if book is None or staged_start
               else book.effective_end(action))
        if type(end) not in (int, float) or not math.isfinite(end):
            raise EvaluationIntegrityError('invalid Action deadline')
        cancelled = aid in ed['cancelled_action_list']
        if not cancelled and not finished and not paused and math.ceil(end) < boundary:
            raise EvaluationIntegrityError('stale pending Action')
        strategy = freeze(native_data(ad['strategy'], (Strategy,)))
        family = ('drop' if type(action) is Action and ad['event_type']=='drop object' else
                  'end_run' if type(action) is Action and ad['event_type']=='end-run' else
                  'ready_preparation' if type(action) is Action and ad['event_type']=='ready object' else
                  'shield_equipment' if type(action) is ShieldEquipmentAction else
                  'delay' if type(action) is Action and ad['event_type']=='delay' else
                  'in_situ' if type(action) is Action and ad['event_type'] in ('change facing','change posture') else
                  'disarm' if type(action) is Action and ad['event_type']=='disarm' else
                  'object_strike' if type(action) is Action and ad['event_type'] in ('strike object','break weapon') else
                  'pull' if type(action) is Action and ad['event_type'] == 'pull' else
                  'grappling' if type(action) is Action and ad['event_type'] in ('regrip object','grab','grab object','wrest','hold','break hold','release grip','grapple','grapple escape','takedown','reverse','pin','trip','bull rush','overrun') else
                  'experimental_archery' if type(action) is Action and ad['event_type'] == 'experimental bow shot' else
                  'melee' if type(action) is Action and ad['event_type'] in ('stun', 'subdue', 'feint', 'coup de grace')
                  else families[type(action)])
        multiple_action_priority = None
        book = object.__getattribute__(encounter, '__dict__').get('_choice_book')
        if book is not None:
            for record in book._choices.values():
                for member in record.members:
                    if member.action.id == aid:
                        multiple_action_priority = member.priority_penalty
                        break
                if multiple_action_priority is not None:
                    break
        selected = {'event_type': ad['event_type'], 'strategy': strategy}
        if type(action) is ShootAction:
            selected['launcher_id'] = freeze(ad['launcher_id'])
            selected['crew_ids'] = freeze(ad.get('crew_ids', ()))
            selected['aim_mode'] = freeze(ad.get('aim_mode', 'tracked'))
            selected['aim_position'] = (None if ad.get('aim_position') is None
                else tuple(freeze(value) for value in ad['aim_position']))
            selected['aim_radius_m'] = freeze(ad.get('aim_radius_m', 0.05))
            selected['aim_feature_id'] = freeze(ad.get('aim_feature_id'))
            selected['coup_de_grace'] = freeze(ad.get('coup_de_grace', False))
            from archery_catalog import siege_engine_profile_for, siege_shoot_plan
            launcher_native = encounter.universe.get_object_by_id(ad['launcher_id'])
            if (launcher_native is not None and siege_engine_profile_for(
                    launcher_native.current.obj_type) is not None):
                selected['siege_plan'] = freeze(siege_shoot_plan(
                    encounter.universe, launcher_native, ad['aim_position'],
                    len(ad.get('crew_ids', ()))))
            observed_samples = ()
            if ad.get('target_id') is not None:
                actor_native = objects.get(ad['actor_id'])
                ledger = (None if actor_native is None else
                    object.__getattribute__(actor_native, '__dict__').get('_arena_perception_ledger'))
                if ledger is not None:
                    observed_samples = tuple((float(row.time), *row.position.as_tuple())
                        for row in ledger._history
                        if row.observer_id == ad['actor_id']
                        and row.entity_id == ad['target_id']
                        and row.currently_observable and row.present_state == 'present'
                        and row.position is not None)[-3:]
            selected['observed_target_samples'] = freeze(observed_samples)
        if multiple_action_priority is not None:
            selected['multiple_action_priority'] = multiple_action_priority
        for key in ('reach','body_region','two_handed','shield_bash','shield_hand','motion','feint_motion','feint_source_action_id','coup_motion','object_motion','break_motion','break_weapon_id','break_target_action_id','break_unarmed','break_arm_hand','disarm_weapon_id','disarm_motion','disarm_hand','ready_motion','readying_seconds','nocked_ammunition_id','kind','target_action_id','ready_at','threat_at_schedule','pull_direction','pull_target_willing','pull_object_anchor','grip_location_m','shield_size_points','shield_timing_points',
                    'minimum_distance','practice_experience','max_distance','spotting_conditions','declared_roll','episode_time','topic','experience_policy','canceled_at','cancellation_reason','parry_motion','parry_hand','prepared_defense_action_id','strategy_pool','deflect_polar_degrees','deflect_azimuth_degrees','grab_hand','touch_action_id','touch_willing','grip_id','grapple_id','grapple_position','trip_source_action_id','trip_defender_ability','trip_size_categories','holder_id','holder_hand','object_grip_id','grip_location_m','charge','charge_continuation_source_id','bull_rush_target_willing','end_run_exit_position','end_run_movement_conditions','end_run_occupant_willing','end_run_rate','end_run_origin_position','end_run_target_position','end_run_origin_cell','end_run_target_cell','end_run_phase_result','new_facing','new_posture'):
            if key in ad:
                selected[key] = (position(ad[key]) if key in (
                    'end_run_exit_position','end_run_origin_position',
                    'end_run_target_position') else freeze(ad[key]))
        if ('bull_rush_target_willing' in selected
                and (ad['event_type'] != 'bull rush'
                     or type(selected['bull_rush_target_willing']) is not bool)):
            raise EvaluationIntegrityError('Bull Rush willingness must be an explicit native boolean scenario fact')
        if type(action) is Action and ad['event_type'] == 'grab':
            from physical_contact import successful_touch
            selected['contact_verified'] = successful_touch(encounter,ad.get('touch_action_id'),
                ad.get('actor_id'),ad.get('target_id'))
        if type(action) is Action and ad['event_type'] == 'trip':
            from physical_contact import trip_contact_kind
            selected['trip_contact_kind'] = trip_contact_kind(encounter,
                ad.get('trip_source_action_id'),ad.get('actor_id'),ad.get('target_id'))
        prepared_id = ad.get('prepared_defense_action_id')
        if prepared_id is not None:
            source = wd['event_history'].get(prepared_id)
            if type(source) is not MeleeDefense:
                raise EvaluationIntegrityError('retained defense source is not a native MeleeDefense Action')
            source_data = native_data(source, (MeleeDefense,))
            source_resolution = source_data.get('resolution')
            if (source_data['id'] != prepared_id
                    or prepared_id not in ed['finished_action_list']
                    or source_data['parent_event_id'] != ed['id'] or source_data['universe'] is not world
                    or type(source_resolution) is not ActionProposal
                    or source_resolution.action_id != prepared_id
                    or source_resolution.outcome != 'ready'
                    or source_data.get('target_action_id') is not None
                    or source_data.get('actor_id') != ad.get('actor_id')
                    or source_data.get('kind') != ad.get('kind')
                    or type(source_data.get('ready_at')) not in (int, float)
                    or source_data['ready_at'] > boundary):
                raise EvaluationIntegrityError('retained defense source is not ready for this boundary')
            # World's reverse lookup covers past registered users. The
            # staged map also includes unpublished users in this interval.
            if (retained_defense_users(world, prepared_id) - {aid}
                    or (_stage is not None and any(type(other) is MeleeDefense and
                        other.prepared_defense_action_id == prepared_id
                        for other_id, other in wd['event_history'].items() if other_id != aid))):
                raise EvaluationIntegrityError('one retained defense cannot be committed more than once')
            selected['prepared_defense'] = freeze({
                'id': source_data['id'], 'kind': source_data['kind'],
                'actor_id': source_data['actor_id'],
                'instrument_id': source_data.get('instrument_id'),
                'ready_at': source_data['ready_at'],
                'strategy': native_data(source_data['strategy'], (Strategy,)),
                'parry_motion': source_data.get('parry_motion'),
                'parry_hand': source_data.get('parry_hand'),
                'strategy_pool': source_data.get('strategy_pool'),
                'deflect_polar_degrees': source_data.get('deflect_polar_degrees', 0.0),
                'deflect_azimuth_degrees': source_data.get('deflect_azimuth_degrees', 0.0),
            })
        if type(action) is SpotAction:
            selected['group_fully_visible'] = freeze(ad['group_fully_visible'])
        if type(action) is RunAction:
            selected['start_position'] = position(ad['start_position'])
            selected['started'] = ad.get('_activity_started', False)
        if type(action) is Action and ad.get('event_type') in ('bull rush','overrun'):
            source_id = ad.get('charge_continuation_source_id')
            if source_id is not None:
                from melee_combat import MeleeStrike
                source = wd['event_history'].get(source_id)
                source_data = native_data(source, (MeleeStrike, Action)) if type(source) in (MeleeStrike, Action) else None
                resolution = None if source_data is None else source_data.get('resolution')
                source_target = None if source_data is None else source_data.get('target_id')
                actor_object = objects.get(ad.get('actor_id'))
                actor_tags = ({} if actor_object is None else actor_object.current.tags)
                coupled = actor_tags.get('universe.native_bull_rush_coupling', {})
                members = coupled.get('participant_ids', ()) if type(coupled) is dict else ()
                target_matches = source_target == ad.get('target_id')
                new_rush_obstruction = (ad.get('event_type') == 'bull rush'
                    and source_target in members and ad.get('target_id') not in members
                    and ad.get('target_id') in ed['being_list'])
                common = (source_data is not None
                    and source_data['id'] == source_id
                    and source_id in ed['finished_action_list']
                    and source_data['parent_event_id'] == ed['id']
                    and source_data['universe'] is world
                    and source_data.get('actor_id') == ad.get('actor_id')
                    and (target_matches or new_rush_obstruction)
                    and source_data.get('end_time') == ad.get('start_time')
                    and type(resolution) is ActionProposal and resolution.action_id == source_id)
                if (type(source) is MeleeStrike and common
                        and source_data.get('charge') is True
                        and resolution.outcome in ('normal','critical')):
                    selected['charge_continuation'] = True
                elif (ad.get('event_type') == 'overrun' and type(source) is Action
                        and common and source_data.get('event_type') == 'bull rush'
                        and resolution.outcome in ('success','success_pending_displacement')):
                    selected['bull_rush_continuation'] = True
                elif (ad.get('event_type') == 'bull rush' and type(source) is Action
                        and common and source_data.get('event_type') == 'bull rush'
                        and resolution.outcome == 'success_pending_displacement'):
                    selected['bull_rush_continuation'] = True
                else:
                    raise EvaluationIntegrityError('continuation lacks its immediately successful Charge or Bull Rush receipt')
        if type(action) is MeleeDefense and action.kind == 'yield':
            selected['start_position'] = position(ad.get('start_position'))
            selected['target_position'] = position(ad.get('target_position'))
        if type(action) is ThrowAction:
            for key in ('heavy_load_reference_lb','elevation_degrees','azimuth_degrees','landing_elevation_m'):
                selected[key] = freeze(ad[key])
            selected['coup_de_grace'] = freeze(ad.get('coup_de_grace', False))
        if type(action) is PickUpAction:
            selected['map_width_cells'] = freeze(ad['map_width_cells'])
            selected['map_height_cells'] = freeze(ad['map_height_cells'])
            selected['hands'] = freeze(ad['hands'])
            selected['pickup_lift_limit_lb'] = freeze(ad['effective_lift_limit_lb'])
        if type(action) is ReadyWeaponAction:
            selected['hand'] = freeze(ad['hand'])
        if type(action) is ShieldEquipmentAction:
            selected['hand'] = freeze(ad['hand'])
            selected['shield_operation'] = freeze(ad['operation'])
            selected['shield_facing'] = freeze(ad.get('facing'))
            selected['shield_reference_facing'] = freeze(ad.get('reference_facing'))
        if type(action) is ReadyPreparationAction:
            selected['ready_motion'] = freeze(ad['ready_motion'])
            selected['readying_seconds'] = freeze(ad['readying_seconds'])
            selected['ammunition_ids'] = freeze(ad.get('ammunition_ids', ()))
        if not cancelled and not finished:
            # Reuse Increment 3 ownership and declaration validation, after the
            # exact-type/callback preflight above. No scheduling hook executes.
            from encounter import BoundaryInvariantError
            try:
                if _stage is None:
                    encounter._choice_book.assert_registered(action)
                elif aid not in _stage.registered or _stage.events[aid] is not action:
                    raise EvaluationIntegrityError('unregistered staged Action')
            except BoundaryInvariantError as exc:
                raise EvaluationIntegrityError(str(exc)) from exc
        # Position is an immutable native value; no arbitrary object survives.
        if type(action) is Action and ad['event_type'] == 'feint':
            if (ad.get('feint_motion') not in ('swing', 'thrust')
                    or (ad.get('instrument_id') is None
                        and ad.get('body_region') not in ('Arm', 'Leg'))
                    or type(ad.get('reach')) not in (int, float)
                    or not math.isfinite(ad['reach']) or ad['reach'] <= 0):
                raise EvaluationIntegrityError('native Feint declaration is incomplete')
        if type(action) is Action and ad['event_type'] == 'coup de grace':
            if (ad.get('coup_motion') not in ('swing', 'thrust')
                    or ad.get('instrument_id') is None
                    or type(ad.get('reach')) not in (int, float)
                    or not math.isfinite(ad['reach']) or ad['reach'] <= 0):
                raise EvaluationIntegrityError('native Coup de grace declaration is incomplete')
        feint_source = ad.get('feint_source_action_id')
        if type(action) is MeleeStrike and feint_source is not None:
            source = wd['event_history'].get(feint_source)
            if (type(source) is not Action or source.event_type != 'feint'
                    or source.actor_id != ad.get('actor_id')
                    or source.target_id != ad.get('target_id')
                    or source.id != feint_source or feint_source not in ed['finished_action_list']
                    or source.parent_event_id != ed['id'] or source.universe is not world
                    or type(source.resolution) is not ActionProposal
                    or source.resolution.action_id != feint_source
                    or source.resolution.outcome != 'success'):
                raise EvaluationIntegrityError('MeleeStrike references an ineligible Feint result')
        actions[aid] = ActionView(aid, family, freeze(ad['actor_id']),
            freeze(ad['target_id']), freeze(ad['instrument_id']), freeze(ad['start_time']),
            end, math.ceil(end), -1 if type(action) is MeleeDefense else 0, order,
            'cancelled' if cancelled else ('finished' if finished else
                ('paused' if paused else 'pending')), MappingProxyType(selected))
    object_classes = (BeingInstance, ObjectInstance, WeaponInstance, ArmorInstance,
                      StatisticalGroup)
    entities = {}
    wanted = set(participants)
    for a in actions.values():
        wanted.update(x for x in (a.actor_id, a.target_id, a.instrument_id) if x is not None)
    # Pull represented Being inventory and container contents into the same
    # pre-action snapshot used by the interval movement and Action phases.
    inventory_roots = set()
    for key in tuple(wanted):
        if key not in objects:
            raise EvaluationIntegrityError('unknown Object identity')
        obj = objects[key]
        od = native_data(obj, object_classes)
        if type(obj) is BeingInstance:
            current = native_data(od['current'], (BeingDefinition,))
            inventory = (tuple(freeze(od.get('possessions', ())))
                + tuple(freeze(od.get('weapons', ())))
                + tuple(x for x in freeze(current['body_parts']).values() if x is not None)
                + (() if current['armor_id'] is None else (freeze(current['armor_id']),)))
            wanted.update(inventory)
            inventory_roots.update(inventory)
    while inventory_roots:
        parent_id = inventory_roots.pop()
        for child_id, child in objects.items():
            child_data = native_data(child, object_classes)
            if child_data.get('parent_container_id') == parent_id and child_id not in wanted:
                wanted.add(child_id)
                inventory_roots.add(child_id)
    # Complete transitive type preflight before reading any held item metadata.
    for key in wanted:
        if key not in objects:
            raise EvaluationIntegrityError('unknown transitive Object identity')
        item = native_data(objects[key], object_classes)
        current_data = native_data(item['current'], (BeingDefinition, ObjectDefinition, WeaponDefinition, ArmorDefinition))
        if type(current_data['obj_type']) is not str:
            raise EvaluationIntegrityError('Object type must be a native name')
    object_types = {key: object.__getattribute__(
        object.__getattribute__(objects[key], '__dict__')['current'], '__dict__')['obj_type']
        for key in wanted}
    for key in sorted(wanted):
        if key not in objects:
            raise EvaluationIntegrityError('unknown Object identity')
        obj = objects[key]
        od = native_data(obj, object_classes)
        if od['id'] != key:
            raise EvaluationIntegrityError('Object identity mismatch')
        cd = native_data(od['current'], (BeingDefinition, ObjectDefinition, WeaponDefinition, ArmorDefinition))
        spatial = od['spatial_state']
        pos = None if spatial is None else position(native_data(spatial, (SpatialState,))['position'])
        if _stage is not None and key in _stage.positions:
            pos = _stage.positions[key]
        shape = od['geometry']
        if shape is not None:
            gd = native_data(shape, (Sphere, AxisAlignedBox, OrientedPanel))
            shape = type(shape)(**freeze(gd))
        optics = od['visual_occlusion']
        if optics is not None:
            optics = VisualOcclusion(**freeze(native_data(optics, (VisualOcclusion,))))
        try:
            object_size_category = freeze(
                object.__getattribute__(obj, '__dict__').get('size_category')
                if type(obj) is BeingInstance else obj.current.size_category())
        except (AttributeError, TypeError, ValueError):
            object_size_category = None
        object_size_category = {
            'D': 'diminutive', 'T': 'tiny', 'S': 'small', 'M': 'medium',
            'L': 'large', 'H': 'huge', 'G': 'gargantuan', 'C': 'colossal',
        }.get(object_size_category, object_size_category)
        authored_size = cd.get('tags', {}).get('size_category')
        if type(authored_size) is str:
            object_size_category = freeze(authored_size)
        data = {'hardness': freeze(cd['hardness']),
                'is_magical': freeze(cd.get('is_magical', False)),
                'weight': freeze(cd.get('weight')),
                'length_m': freeze((cd.get('length') or 0) * 0.0254),
                'size_category': object_size_category,
                'parent_container_id': freeze(od.get('parent_container_id')),
                'discovery_dc': freeze(cd.get('discovery_dc')),
                'name': freeze(od.get('name')),
                'tags': freeze(cd.get('tags', {}))}
        category = 'object'
        if type(obj) is BeingInstance:
            category = 'being'
            skills = native_data(cd['skills'], (Skills,))
            abilities = freeze(native_data(cd['abilities'], (Abilities,))['abilities'])
            being_size = object.__getattribute__(obj, '__dict__').get('size_category')
            size_codes = {'diminutive':'D','tiny':'T','small':'S','medium':'M',
                          'large':'L','huge':'H','gargantuan':'G','colossal':'C'}
            state_values = dict(native_data(cd['states'], (States,))['states'])
            from archery_features import FEATURE_REGIONS_TAG, validate_feature_regions
            try:
                feature_regions = validate_feature_regions(
                    cd.get('tags', {}).get(FEATURE_REGIONS_TAG, {}))
            except ValueError as exc:
                raise EvaluationIntegrityError(
                    f'Being {obj.id} has malformed authored archery features') from exc
            stun_until = state_values.get('stunned_until')
            if type(stun_until) in (int, float):
                state_values['stunned'] = stun_active_at(stun_until, boundary)
            burden = state_values.get('subdual_damage', 0)
            anchor = state_values.get('subdual_recovery_anchor')
            if type(burden) is int and type(anchor) in (int, float):
                burden, _ = subdual_recovery_state(burden, anchor, boundary)
                state_values['subdual_unconscious'] = burden >= current['hit_points']
                state_values['subdual_damage_current'] = burden
            strategy_state=native_data(od['strategy'], (Strategy,))
            strategy_view=MappingProxyType({key:freeze(strategy_state[key])
                                             for key in sorted(strategy_state)})
            data.update(skills=freeze(skills['skills']), weapon_skills=freeze(skills['weapon_skills']),
                race=freeze(cd.get('race')),
                immunities=freeze(cd.get('immunities', {})),
                stun_category=freeze((cd.get('tags') or {}).get('universe.stun_category')),
                stun_categories=freeze((cd.get('tags') or {}).get('universe.stun_categories', {})
                    if type(cd.get('tags')) is dict else {}),
                abilities=abilities, states=freeze(state_values),
                posture=freeze(obj.get_posture()),
                size_category=freeze(being_size), size_code=freeze(size_codes.get(being_size)),
                dominant_hand=freeze((cd.get('tags') or {}).get('universe.native_dominant_hand')),
                ambidexterity_advantage=freeze((cd.get('tags') or {}).get('universe.native_ambidexterity_advantage') is True),
                experience=freeze(cd['experience']), armor_id=freeze(cd['armor_id']),
                height=freeze(cd.get('height')), length=freeze(cd.get('length')),
                weight=freeze(cd.get('weight')),
                archery_feature_regions=freeze_named_data(feature_regions),
                body_parts=freeze(cd['body_parts']), strategy=strategy_view,
                fatigue_level=freeze(od['fatigue_level']),
                exertion=freeze_named_data(native_data(od['exertion'], (Exertion,))),
                fatigue_adjustments=freeze(od['exertion'].fatigue_levels))
            body_mass_lb = cd.get('weight')
            carried_ids = set(od.get('possessions', ())) | set(od.get('weapons', ()))
            if cd.get('armor_id') is not None:
                carried_ids.add(cd['armor_id'])
            pending = list(carried_ids)
            while pending:
                carried = objects.get(pending.pop())
                if carried is None or type(carried) not in object_classes[1:4]:
                    continue
                for identity, possible in objects.items():
                    if possible.parent_container_id == carried.id and identity not in carried_ids:
                        carried_ids.add(identity)
                        pending.append(identity)
            equipment_mass_lb = 0.0
            mass_known = (type(body_mass_lb) in (int, float)
                          and math.isfinite(body_mass_lb) and body_mass_lb > 0)
            if mass_known:
                for identity in carried_ids:
                    carried = objects.get(identity)
                    if carried is None or type(carried) not in object_classes[1:4]:
                        continue
                    carried_data = native_data(carried.current, (ObjectDefinition, WeaponDefinition, ArmorDefinition))
                    weight = carried_data.get('weight')
                    if type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0:
                        mass_known = False
                        break
                    equipment_mass_lb += weight
            data['moving_mass_kg'] = freeze(
                None if not mass_known else (body_mass_lb + equipment_mass_lb) * 0.45359237)
            # Deflect needs observer-owned, boundary-complete evidence rather
            # than only the mutable current Encounter awareness set. Target
            # records are already committed and checkpointed by the native
            # transaction layer; expose only this observer's own awareness
            # history in the detached combat snapshot.
            target_history = object.__getattribute__(obj, '__dict__').get(
                '_atomic_target_history', ())
            from native_live_history import AppendOnlyHistory
            data['target_awareness_history'] = (target_history.prefix_view()
                if type(target_history) is AppendOnlyHistory else tuple(
                    (record.boundary, tuple(sorted(record.state.aware_of)))
                    for record in target_history))
            # Arena passive perception is observer-owned evidence, distinct
            # from retained Awareness. Preserve only this Being's committed
            # sighting boundaries in the detached snapshot so projectile
            # Deflect can require an uninterrupted observation of the same
            # Object across its actual flight.
            ledger = object.__getattribute__(obj, '__dict__').get(
                '_arena_perception_ledger')
            if ledger is not None:
                data['arena_projectile_observations'] = tuple(
                    (row.entity_id, row.boundary, row.present_state,
                     row.currently_observable)
                    for row in ledger._history
                    if row.category == 'object')
            data['unarmed_profiles'] = freeze({name:
                native_data(weapon_dictionary['objects'][name], (WeaponDefinition,))['attacks']
                for name in ('Arm','Leg') if name in weapon_dictionary['objects']})
            arm_definition = weapon_dictionary['objects'].get('Arm')
            if arm_definition is not None:
                arm_data = native_data(arm_definition, (WeaponDefinition,))
                data['unarmed_break_profile'] = freeze({
                    'attacks': arm_data['attacks'], 'hardness': arm_data['hardness'],
                    'hit_points': arm_data['hit_points'], 'length': arm_data['length']})
            armor_penalty = 0
            armor_id = cd.get('armor_id')
            if armor_id is not None:
                armor_obj = objects.get(armor_id)
                if type(armor_obj) is not ArmorInstance:
                    raise EvaluationIntegrityError('Grapple armor identity is not native armor')
                armor_current = native_data(armor_obj.current, (ArmorDefinition,))
                armor_penalty = armor_current['armor_check_penalty']
            data['armor_check_penalty'] = freeze(armor_penalty)
            data['free_hands'] = tuple(slot for slot, held in cd['body_parts'].items()
                if slot in ('left hand','right hand') and held is None)
            # A Being may carry an explicit, provisional physical contact
            # profile, just like a profiled Object. No tissue response is
            # inferred from identity, armor, or material names.
            tags = cd.get('tags')
            if type(tags) is not dict:
                raise EvaluationIntegrityError('Being tags must be a native dictionary')
            collision_profile_id = tags.get(
                'universe.physical_projectile_collision_profile')
            if collision_profile_id is not None:
                from projectile_physics import COLLISION_PROFILES
                if (type(collision_profile_id) is not str
                        or collision_profile_id not in COLLISION_PROFILES):
                    raise EvaluationIntegrityError(
                        'Being has an unknown explicit physical collision profile')
            data['collision_profile_id'] = freeze(collision_profile_id)
            facing = (_stage.facings[key] if _stage is not None and key in _stage.facings
                      else od.get('hex_facing'))
            data['hex_facing'] = freeze(facing)
            data['possessions'] = freeze(od.get('possessions', ()))
            data['weapons'] = freeze(od.get('weapons', ()))
            # Preserve category membership and insertion order, including RNG choice.
            shields = shield_names
            attached_bucklers = []
            attached_buckler_arms = []
            from weapon import native_forearm_buckler_attachment
            def usable_shield(shield_id):
                shield = objects.get(shield_id)
                if (type(shield) is not WeaponInstance
                        or object_types.get(shield_id) not in shields):
                    return False
                shield_data = native_data(shield, object_classes)
                shield_current = native_data(shield_data['current'], (WeaponDefinition,))
                # Adopted Shields text: at zero HP a shield is useless and
                # beyond repair. A broken but still held Object must not stay
                # in the passive-protection eligibility set at later seconds.
                return shield_current['hit_points'] > 0
            for shield_id in od.get('weapons', ()):
                shield = objects.get(shield_id)
                if type(shield) is not WeaponInstance:
                    continue
                attachment = native_forearm_buckler_attachment(shield)
                if (usable_shield(shield_id) and attachment is not None
                        and attachment['owner_id'] == obj.id
                        and object_types.get(shield_id) in shields
                        and shield.parent_container_id == obj.id
                        and shield_id in od.get('possessions', ())
                        and shield.get_position() is None):
                    attached_bucklers.append(shield_id)
                    attached_buckler_arms.append(attachment['arm'])
            data['held'] = tuple(v for v in data['body_parts'].values() if v is not None and
                v in objects and object_types[v] in weapon_names)
            data['shields'] = tuple(dict.fromkeys(
                [v for v in data['body_parts'].values() if v is not None and
                 v in objects and usable_shield(v)] + attached_bucklers))
            data['attached_bucklers'] = tuple(attached_bucklers)
            data['buckler_arms'] = tuple(attached_buckler_arms)
            freeze(native_data(od['physical_fatigue'], (PhysicalFatigueState,)))
            freeze(od['physiology_id'])
        elif type(obj) is WeaponInstance:
            category = 'weapon'
            from weapon import (NATIVE_DRAW_LOCATION_TAG, DRAWABLE_WORN_SHEATH,
                                native_ready_preparation,
                                native_repeating_crossbow_magazine,
                                native_crossbow_load,
                                native_locked_gauntlet_weapon_attachment,
                                native_tower_shield_plant,
                                native_bow_handedness)
            tags = cd.get('tags')
            if type(tags) is not dict:
                raise EvaluationIntegrityError('Weapon tags must be a native dictionary')
            collision_profile_id = tags.get(
                'universe.physical_projectile_collision_profile')
            if collision_profile_id is not None:
                from projectile_physics import COLLISION_PROFILES
                if (type(collision_profile_id) is not str
                        or collision_profile_id not in COLLISION_PROFILES):
                    raise EvaluationIntegrityError(
                        'Weapon has an unknown explicit physical collision profile')
            location = tags.get(NATIVE_DRAW_LOCATION_TAG)
            if location is not None and (type(location) is not dict
                    or set(location) != {'kind', 'owner_id'}
                    or location.get('kind') != DRAWABLE_WORN_SHEATH
                    or type(location.get('owner_id')) is not str
                    or not location['owner_id']):
                raise EvaluationIntegrityError('native Weapon draw-location record is malformed')
            original_type = native_data(od['original'], (WeaponDefinition,))['obj_type']
            weapon_categories = tuple(name for name, members in
                weapon_dictionary.get('object_categories', {}).items()
                if original_type in members)
            data.update(attacks=freeze(cd['attacks']), size=freeze(cd['weapon_size']),
                        weight=freeze(cd.get('weight')),
                        collision_profile_id=freeze(collision_profile_id),
                        original_type=freeze(original_type), is_shield=freeze(original_type in shield_names),
                        weapon_categories=freeze(weapon_categories),
                        is_magical=freeze(cd['is_magical']),
                        magic_bonus=freeze(cd.get('magic_bonus')),
                        two_handed_design=freeze(tags.get('universe.native_two_handed_design') is True),
                        draw_location=freeze(location),
                        ready_profiles=freeze(cd.get('ready_profiles')),
                        ready_preparation=freeze(native_ready_preparation(obj)),
                        bow_handedness=freeze(native_bow_handedness(obj)),
                        repeating_magazine=freeze(native_repeating_crossbow_magazine(obj)),
                        crossbow_load=freeze(native_crossbow_load(obj)),
                        tower_shield_plant=freeze(native_tower_shield_plant(obj)),
                        archery_profile=freeze(tags.get('universe.experimental_archery_profile')),
                        archery_energy_j=freeze(tags.get('universe.archery_energy_j')),
                        locked_gauntlet_attachment=freeze(native_locked_gauntlet_weapon_attachment(obj)))
            flight = object.__getattribute__(obj, '__dict__').get('_projectile_flight')
            if flight is not None:
                from throwing import ProjectileFlight
                if type(flight) is not ProjectileFlight:
                    raise UnsupportedEvaluation('unreviewed Weapon flight descriptor in shield snapshot')
                data.update(projectile_status=(
                    flight.status if flight.status == 'miss_unresolved' else
                    'landed' if flight.impact_time <= boundary else 'in_flight'),
                    projectile_target_id=flight.target_id,
                    projectile_impact_time=flight.impact_time,
                    projectile_source_action_id=flight.source_action_id,
                    projectile_attacker_id=flight.attacker_id,
                    projectile_collision_object_id=flight.collision_object_id,
                    projectile_collision_object_ids=flight.collision_object_ids,
                    projectile_impact_outcome=flight.impact_outcome)
            attachment=data['locked_gauntlet_attachment']
            if attachment is not None:
                owner=objects.get(attachment['owner_id']);gauntlet=objects.get(attachment['gauntlet_id'])
                from being import BeingInstance
                if (type(owner) is not BeingInstance or type(gauntlet) is not WeaponInstance
                        or gauntlet.original.obj_type!='Locked gauntlet'
                        or obj.id not in owner.weapons
                        or sum(value==obj.id for value in owner.current.body_parts.values())!=1
                        or gauntlet.id not in owner.weapons and gauntlet.id not in owner.possessions):
                    raise EvaluationIntegrityError('locked-gauntlet attachment lacks authentic native owner/hand/Object custody')
        elif type(obj) is ArmorInstance:
            category = 'armor'
            armor_data = native_data(od['original'], (ArmorDefinition,))
            data['defenses'] = freeze(cd['defenses'])
            data['original_type'] = freeze(armor_data['obj_type'])
            from weapon import native_ready_preparation
            data['ready_profiles'] = freeze(cd.get('ready_profiles'))
            data['ready_preparation'] = freeze(native_ready_preparation(obj))
        elif type(obj) is ObjectInstance:
            # The native Object Spot adapter may report only whether this
            # Object's already modeled point-mass flight is active at the
            # boundary. Position is captured through the common staged frame
            # above; no release cause or future trajectory is exposed here.
            data['projectile_status'] = None
            data['is_magical'] = freeze(cd['is_magical'])
            data['projectile_target_id'] = None
            data['projectile_impact_time'] = None
            data['projectile_source_action_id'] = None
            data['projectile_attacker_id'] = None
            data['projectile_collision_object_id'] = None
            data['projectile_impact_outcome'] = None
            tags = cd.get('tags')
            if type(tags) is not dict:
                raise EvaluationIntegrityError('Object tags must be a native dictionary')
            collision_profile_id = tags.get(
                'universe.physical_projectile_collision_profile')
            if collision_profile_id is not None:
                from projectile_physics import COLLISION_PROFILES
                if (type(collision_profile_id) is not str
                        or collision_profile_id not in COLLISION_PROFILES):
                    raise EvaluationIntegrityError(
                        'Object has an unknown explicit physical collision profile')
            data['weight'] = freeze(cd.get('weight'))
            from weapon import native_ready_preparation
            data['ready_profiles'] = freeze(cd.get('ready_profiles'))
            data['ready_preparation'] = freeze(native_ready_preparation(obj))
            data['collision_profile_id'] = freeze(collision_profile_id)
            flight = object.__getattribute__(obj, '__dict__').get('_projectile_flight')
            if flight is not None:
                from throwing import ProjectileFlight
                if type(flight) is not ProjectileFlight:
                    raise UnsupportedEvaluation('unreviewed Object flight descriptor in Spot snapshot')
                data['projectile_status'] = (
                    flight.status if flight.status == 'miss_unresolved' else
                    'landed' if flight.impact_time <= boundary else 'in_flight')
                data['projectile_target_id'] = flight.target_id
                data['projectile_impact_time'] = flight.impact_time
                data['projectile_source_action_id'] = flight.source_action_id
                data['projectile_attacker_id'] = flight.attacker_id
                data['projectile_collision_object_id'] = flight.collision_object_id
                data['projectile_impact_outcome'] = flight.impact_outcome
        spatial_role = ('aggregate_extent' if type(obj) is StatisticalGroup
                        else 'physical_entity')
        entities[key] = EntityView(key, category, freeze(cd['hit_points']), freeze(cd['obj_type']),
                                   pos, shape, optics, MappingProxyType(data), spatial_role)
    # Reuse the existing Q/B/profile equations; detach the resulting frame too.
    physiology_registry = ed['_physiology_registry']
    if physiology_registry is not None:
        registry_data = native_data(physiology_registry, (PhysiologyRegistry,))
        from physiology_registry import PhysiologyDefinition
        if type(registry_data['_definitions']) is not dict:
            raise UnsupportedEvaluation('opaque physiology definitions')
        for definition in registry_data['_definitions'].values():
            freeze(native_data(definition, (PhysiologyDefinition,)))
    frame = FrozenFatigueFrame((objects[x] for x in ed['being_list']), registry=physiology_registry)
    profiles = {}
    if physiology_registry is not None:
        for key in ed['being_list']:
            profiles[key] = {}
            for mode in ('ordinary', 'running'):
                resolved = frame.physiology(key, mode=mode)
                profiles[key][mode] = {f.name: (freeze({p.name: getattr(resolved.profile, p.name) for p in fields(resolved.profile)})
                    if f.name == 'profile' else freeze(getattr(resolved, f.name))) for f in fields(resolved)}
    from frozen_practice import capture_practice_inputs
    imported_dependency = None
    if _restore_context is None:
        practice_inputs = capture_practice_inputs(world, objects, entities)
    else:
        from checkpoint_restore_dependencies import _PreparedContinuationContext
        from frozen_practice import (_capture_prepared_practice_inputs,
            _validate_imported_prefix)
        if type(_restore_context) is not _PreparedContinuationContext:
            raise EvaluationIntegrityError('unsupported trusted-local practice context')
        _validate_imported_prefix(_restore_context.imported_prefix)
        imported_dependency = _restore_context.evaluation_binding()
        practice_ids = tuple(key for key, view in entities.items()
                             if view.category == 'being')
        practice_inputs = _capture_prepared_practice_inputs(world, objects,
            practice_ids, _restore_context.imported_prefix)
    objective_inputs = None
    if _objective:
        from objective_reality import capture_objective_inputs
        objective_inputs = capture_objective_inputs(objects, objective_actions, participants)
    from physical_contact import (active_contact_state, active_object_grip_state,
        active_pull_object_grip_state)
    grips, controls = active_contact_state(encounter)
    object_grips=active_object_grip_state(encounter)
    pull_object_grips=active_pull_object_grip_state(encounter)
    object_grip_hands={(row[2],row[4]) for row in object_grips}
    for key in tuple(entities):
        entity = entities[key]
        if entity.category != 'being':
            continue
        occupied = tuple(row[3] for row in grips if row[1] == key and row[3] is not None)
        if occupied:
            data = dict(entity.data)
            data['free_hands'] = tuple(hand for hand in data.get('free_hands', ())
                                       if hand not in occupied)
            entities[key] = replace(entity, data=MappingProxyType(data))
    for key,entity in tuple(entities.items()):
        if entity.category=='being' and (
                any(owner_id==key for owner_id,_hand in object_grip_hands)
                or any(row[2]==key for row in pull_object_grips)):
            data=dict(entity.data)
            data['free_hands']=tuple(hand for hand in data.get('free_hands',())
                if (key,hand) not in object_grip_hands
                and not any(row[2]==key and row[3]==hand for row in pull_object_grips))
            entities[key]=replace(entity,data=MappingProxyType(data))
    moving_ids = set()
    if _stage is not None:
        for key, position_value in _stage.positions.items():
            if key not in objects or type(objects[key]) is not BeingInstance:
                continue
            spatial = object.__getattribute__(objects[key], '__dict__').get('spatial_state')
            prior_position = None if spatial is None else spatial.position
            if position_value != prior_position:
                moving_ids.add(key)
    for row in actions.values():
        if (row.lifecycle == 'pending'
                and row.start <= boundary <= row.nominal_end
                and (row.family == 'run' or row.data.get('event_type')
                     in ('trip', 'takedown', 'reverse', 'pin'))):
            moving_ids.add(row.actor_id)
            if row.data.get('event_type') in ('trip', 'takedown', 'reverse', 'pin'):
                moving_ids.add(row.target_id)
    snapshot = EvaluationSnapshot(ed['id'], boundary, freeze(ed['difficulty_class']),
        MappingProxyType(entities), participants, MappingProxyType(actions), freeze(ed['awareness']),
        freeze(frame.to_dict()), freeze(profiles), freeze(random.getstate() if rng_state is None else rng_state),
        practice_inputs=practice_inputs, objective_inputs=objective_inputs,
        imported_practice_dependency=imported_dependency,
        encounter_map=freeze(ed.get('map')), physical_grips=grips,
        grapple_controls=controls, object_grips=object_grips,
        pull_object_grips=pull_object_grips,
        moving_ids=tuple(sorted(moving_ids)),
        attack_dc=freeze(ed['attack_dc']),
        motion_velocities_m_s=MappingProxyType({} if _stage is None else
            {key: freeze(value) for key,value in _stage.motion_velocities_m_s.items()}),
        pole_weapon_names=frozenset(
            tuple(weapon_dictionary['object_categories'].get('Spears', ()))
            + tuple(weapon_dictionary['object_categories'].get('Lances', ()))))
    snapshot = replace(snapshot, shield_allocations=freeze(ed.get('_shield_allocation_choices', ())))
    # Validate identities/defense graph before any provisional draw.
    for a in actions.values():
        if (a.family in ('combat', 'melee')
                and snapshot.entity(a.target_id).category != 'being'
                and not (a.family == 'combat' and a.data['event_type'] == 'touch')):
            raise UnsupportedEvaluation('non-Being combat target lacks a native saving-throw contract')
        if (a.family == 'object_strike' and a.data['event_type'] == 'break weapon'
                and snapshot.entity(a.target_id).category != 'being'):
            raise EvaluationIntegrityError('Break weapon requires its aware Being opponent')
        if snapshot.entity(a.actor_id).category != 'being':
            raise EvaluationIntegrityError('Action actor must be a Being')
        for key in (a.target_id, a.instrument_id):
            if key is not None:
                snapshot.entity(key)
        if (a.family == 'defense' and a.data['target_action_id'] is not None
                and a.data['target_action_id'] not in actions):
            target = entities.get(a.data['target_action_id'])
            if (a.data.get('kind') != 'block' or target is None
                    or target.category not in ('object', 'weapon')
                    or target.data.get('projectile_source_action_id') is None
                    or target.data.get('projectile_target_id') != a.actor_id):
                raise EvaluationIntegrityError('missing designated strike or projectile')
    return snapshot


@dataclass(frozen=True)
class DamageEffect:
    source_action_id: str
    target_id: str
    amount: float
    component: str  # body, critical_bypass, shield, armor


@dataclass(frozen=True)
class StunEffect:
    source_action_id: str
    target_id: str
    duration_seconds: int


@dataclass(frozen=True)
class SubdualEffect:
    source_action_id: str
    target_id: str
    amount: int


def subdual_recovery_state(amount, anchor, boundary):
    """Return adopted one-point-per-hour Subdual burden and its exact anchor."""
    if (type(amount) is not int or amount < 0 or type(anchor) not in (int, float)
            or type(boundary) not in (int, float) or boundary < anchor):
        return amount, anchor
    hours = math.floor((boundary-anchor)/3600)
    return max(0, amount-hours), anchor + hours*3600


def stun_active_at(stunned_until, boundary):
    """Stun remains active strictly before its committed expiration instant."""
    return (type(stunned_until) in (int, float)
            and type(boundary) in (int, float)
            and boundary < stunned_until)


@dataclass(frozen=True)
class FatalEffect:
    source_action_id: str
    target_id: str


@dataclass(frozen=True)
class ProtectionEffect:
    source_action_id: str
    target_id: str
    layer: str
    incoming: float
    passed: float
    intercepted: bool


@dataclass(frozen=True)
class PracticeEffect:
    source_action_id: str
    target_id: str
    skill: str
    experience: int


@dataclass(frozen=True)
class AwarenessEffect:
    source_action_id: str
    target_id: str
    observed_id: str
    distance: float
    max_distance: float | None
    basis: str = 'spot_check_geometric_path'


@dataclass(frozen=True)
class DefenseEffect:
    source_action_id: str
    strike_id: str
    kind: str
    eligible: bool
    success: bool


@dataclass(frozen=True)
class ProjectileReleaseEffect:
    source_action_id: str
    target_id: str
    release_time: float
    release_position: tuple
    velocity_m_s: tuple
    impact_time: float
    landing_position: tuple
    landing_elevation_m: float
    intended_target_id: str | None = None
    attack_bonus: int = 0
    range_dc_adjustment: int = 0
    source_moving: bool = False
    attacker_id: str | None = None
    extra_damage: int = 0
    damage_potential: int | None = None
    damage_penetration: str = 'B'
    coup_de_grace: bool = False
    # Shoot and Throw both publish physical missile paths. Keeping this flag
    # on the released fact lets settlement route geometry and contact through
    # the adopted projectile model rather than an abstract attack roll.
    is_missile: bool = False
    aim_mode: str = 'tracked'
    aim_position: tuple | None = None
    release_aim_position: tuple | None = None
    aim_radius_m: float | None = None
    accuracy_total: int | None = None
    accuracy_dc: int | None = None
    accuracy_success: bool | None = None
    accuracy_outcome: str | None = None
    failure_margin: int | None = None
    miss_direction: int | None = None
    prediction_samples: tuple = ()
    prediction_velocity: tuple = (0.0, 0.0, 0.0)
    prediction_acceleration: tuple = (0.0, 0.0, 0.0)
    prediction_uncertainty_m: float = 0.0
    aim_feature_id: str | None = None
    accuracy_model: str | None = None
    dispersion_sigma_degrees: float | None = None
    dispersion_angle_degrees: float | None = None
    dispersion_heading_degrees: float | None = None
    underdraw_fraction: float = 0.0
    dispersion_quantile_d100: int | None = None
    underdraw_quantile_d100: int | None = None
    # R74 siege energy sampling is retained as a shot fact for audit. The
    # release velocity remains the authoritative persisted physical result.
    sampled_launch_energy_j: float | None = None
    energy_quantile_d100: int | None = None


@dataclass(frozen=True)
class PickupEffect:
    """One same-identity Object custody transfer caused by a PickUpAction."""
    source_action_id: str
    target_id: str  # acquiring Being, as the Target-owned recipient
    object_id: str
    hands: tuple


@dataclass(frozen=True)
class ReadyWeaponEffect:
    """Draw a carried weapon into an explicitly selected native hand."""
    source_action_id: str
    target_id: str  # acting Being
    object_id: str
    hand: str


@dataclass(frozen=True)
class ShieldEquipmentEffect:
    """Commit a timed shield hand transition or tower-shield placement."""
    source_action_id: str
    target_id: str  # acting Being
    object_id: str
    hand: str
    operation: str
    facing: int | None = None
    position: tuple | None = None


@dataclass(frozen=True)
class ReadyPreparationEffect:
    """Persist motion-specific Ready preparation on the native Weapon Object."""
    source_action_id: str
    target_id: str
    object_id: str
    motion: str
    readying_seconds: int
    pole_set: bool = False
    nocked_ammunition_id: str | None = None


@dataclass(frozen=True)
class ReadyConsumptionEffect:
    """Consume prior Ready preparation when an Action uses that Object."""
    source_action_id: str
    target_id: str
    object_id: str
    ready_action_id: str


@dataclass(frozen=True)
class DelayDefenseEffect:
    """Carry the selected defense level into the Being's committed waiting state."""
    source_action_id: str
    target_id: str
    defense: int


@dataclass(frozen=True)
class DropObjectEffect:
    """Release an exact native Object to an explicitly resolved ground point."""
    source_action_id: str
    target_id: str
    owner_id: str
    position: tuple


@dataclass(frozen=True)
class DisarmTakeEffect:
    """Transfer the exact disarmed Weapon to an unarmed attacker's selected hand."""
    source_action_id: str
    target_id: str
    owner_id: str
    actor_id: str
    hand: str


@dataclass(frozen=True)
class DisarmLandingPendingEffect:
    """Persist a successful Disarm until its post-roll landing is selected."""
    source_action_id: str
    target_id: str
    owner_id: str
    actor_id: str
    margin: int
    maximum_landing_hexes: int
    origin_position: tuple


@dataclass(frozen=True)
class GrappleStateEffect:
    """A Target-owned, receipt-backed physical grip or Grapple-control transition."""
    source_action_id: str
    target_id: str
    actor_id: str
    state_id: str
    kind: str
    operation: str
    hand: str | None
    next_check: int | None
    position: str | None = None


@dataclass(frozen=True)
class PositionEffect:
    """Receipt-backed exact position change from an adopted maneuver result."""
    source_action_id: str
    target_id: str
    position: tuple


@dataclass(frozen=True)
class InSituPositionEffect:
    """Receipt-backed one-second facing or posture change without translation."""
    source_action_id: str
    target_id: str
    kind: str
    value: object


@dataclass(frozen=True)
class PullMotionEffect:
    """Aggregated, receipt-backed velocity after one physical Pull boundary."""
    source_action_id: str
    target_id: str
    velocity_m_s: tuple
    clipped_action_ids: tuple
    coupled_velocities: tuple = ()


@dataclass(frozen=True)
class BullRushMotionEffect:
    """Momentum-conserving axial coupling after successful first contact."""
    source_action_id: str
    attacker_id: str
    target_id: str
    axis: tuple
    attacker_mass_kg: float
    defender_mass_kg: float
    common_axial_velocity_m_s: float
    attacker_velocity_m_s: tuple
    defender_velocity_m_s: tuple


@dataclass(frozen=True)
class BullRushTerminationEffect:
    """End the receipt-backed coupled phase without erasing either velocity."""
    source_action_id: str
    attacker_id: str
    target_id: str


def _in_situ_position(snapshot, action):
    actor = snapshot.entity(action.actor_id)
    if (actor.category != 'being' or actor.position is None
            or action.target_id is not None or action.instrument_id is not None
            or actor.hp <= 0 or actor.data.get('fatigue_level', 0) >= 5):
        return ActionProposal(action.id, actor.id, (), 'unable_to_act')
    if action.data['event_type'] == 'change facing':
        value = action.data.get('new_facing')
        from hex_facing import validate_facing
        try:
            validate_facing(value)
        except ValueError as exc:
            raise EvaluationIntegrityError('Change facing snapshot contains an invalid heading') from exc
        if value == actor.data.get('hex_facing'):
            return ActionProposal(action.id, actor.id, (), 'unchanged')
        kind = 'facing'
    else:
        value = action.data.get('new_posture')
        old = actor.data.get('posture')
        if (value not in ('standing', 'kneeling', 'crouching', 'lying')
                or old not in ('standing', 'kneeling', 'crouching', 'lying')):
            return ActionProposal(action.id, actor.id, (), 'posture_unknown')
        if value == old:
            return ActionProposal(action.id, actor.id, (), 'unchanged')
        if (old == 'lying' and value == 'standing'
                and (actor.data.get('skills', {}).get('tumble', 0) or 0) <= 0):
            return ActionProposal(action.id, actor.id, (), 'must_kneel_first')
        kind = 'posture'
    effect = InSituPositionEffect(action.id, actor.id, kind, value)
    return ActionProposal(action.id, actor.id, (actor.id,), 'success', (effect,))


def _pull_batch(snapshot, actions, rng):
    """Resolve simultaneous established-grip Being/Object Pulls on shared targets."""
    from pull_physics import (combine_force_vectors, intrinsic_reference_force_n,
        sample_force_epsilon, supported_mass_kg, varied_pull_force,
        resolve_horizontal_pull)
    proposals = {}
    def supported_mass(view):
        carried = []
        for identity in view.data.get('possessions', ()):
            item = snapshot.entities.get(identity)
            if item is not None and item.category != 'being':
                carried.append(item.data.get('weight'))
        return supported_mass_kg(view.data['weight'], carried)

    by_target = {}
    for action in actions:
        by_target.setdefault(action.target_id, []).append(action)
    for target_id, group in by_target.items():
        target = snapshot.entities.get(target_id)
        if target is None:
            for action in group:
                proposals[action.id] = ActionProposal(action.id, action.actor_id,
                    (target_id,), 'unavailable')
            continue
        object_target = target.category == 'object'
        valid = []
        for action in sorted(group, key=lambda row: row.id):
            actor = snapshot.entities.get(action.actor_id)
            grip = (next((row for row in snapshot.pull_object_grips
                if row[0] == target_id and row[2] == action.actor_id), None)
                if object_target else next((row for row in snapshot.physical_grips
                if row[1] == action.actor_id and row[2] == target_id), None))
            if (actor is None or actor.category != 'being' or grip is None
                    or actor.hp <= 0 or actor.data.get('fatigue_level', 0) >= 5
                    or actor.position is None or target.position is None
                    or (not object_target and target.category != 'being')
                    or (object_target and (target.data.get('parent_container_id') is not None
                        or target.data.get('tags', {}).get('fixed') is True))):
                proposals[action.id] = ActionProposal(action.id, action.actor_id,
                    (target_id,), 'unavailable')
                continue
            try:
                if not object_target and type(action.data.get('pull_target_willing')) is not bool:
                    raise EvaluationIntegrityError('Being Pull willingness must be an explicit snapshot fact')
                if not object_target and not action.data['pull_target_willing']:
                    actor_total = sum(rng.roll('1d6') for _ in range(3)) + (
                        actor.data['abilities'].get('STR', 10) - 10) // 2
                    target_total = sum(rng.roll('1d6') for _ in range(3)) + (
                        target.data['abilities'].get('STR', 10) - 10) // 2
                    if actor_total <= target_total:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'failed')
                        continue
                direction = tuple(float(value) for value in action.data['pull_direction'])
                nominal = intrinsic_reference_force_n(actor.data['abilities'].get('STR', 10))
                support_mass = supported_mass(actor)
                epsilon = sample_force_epsilon(rng.rng)
                draw_value = int(round((epsilon + .01) / .02 * ((1 << 53) - 1)))
                rng.trace.append(RandomDraw(action.id, 'pull_force_epsilon', 1 << 53,
                                            draw_value))
                vector, clipped = varied_pull_force(nominal, direction, epsilon,
                    transmission_limit_n=.60 * support_mass * 10.0)
                valid.append((action, vector, clipped))
            except EvaluationIntegrityError:
                raise
            except (KeyError, TypeError, ValueError, OverflowError):
                proposals[action.id] = ActionProposal(action.id, action.actor_id,
                    (target_id,), 'unsupported_object')
        if not valid:
            continue
        force = combine_force_vectors(row[1] for row in valid)
        # A represented resisting Being contributes one physical opposing
        # force after the initiating contest succeeds. Their support limit is
        # a cap on that active force; it is not also subtracted as a second
        # copy of ground friction. Willing targets contribute no active force.
        resisting = (not object_target and
            any(not row[0].data['pull_target_willing'] for row in valid))
        mass = (supported_mass(target) if not object_target else
            supported_mass_kg(target.data.get('weight')))
        if resisting:
            resultant_length = math.hypot(force[0], force[1])
            if resultant_length > 1e-12:
                epsilon = sample_force_epsilon(rng.rng)
                draw_value = int(round((epsilon + .01) / .02 * ((1 << 53) - 1)))
                owner_id = min((row[0].id for row in valid))
                rng.trace.append(RandomDraw(owner_id,
                    'pull_resistance_force_epsilon', 1 << 53, draw_value))
                target_force, _clipped = varied_pull_force(
                    intrinsic_reference_force_n(target.data['abilities'].get('STR', 10)),
                    (-force[0], -force[1], 0.0), epsilon,
                    transmission_limit_n=.60 * mass * 10.0)
                force = combine_force_vectors((force, target_force))
        velocity = snapshot.motion_velocities_m_s.get(target_id, (0.0, 0.0, 0.0))
        if object_target:
            profile = target.data.get('tags', {}).get('pull_profile', {})
            if type(profile) not in (dict, MappingProxyType):
                raise EvaluationIntegrityError('Object Pull profile must be a native mapping')
            allowed = {'gravity_m_s2', 'static_friction', 'kinetic_friction',
                       'rolling_resistance', 'rolling'}
            if set(profile) - allowed:
                raise EvaluationIntegrityError('Object Pull profile contains unsupported fields')
            gravity = profile.get('gravity_m_s2', 10.0)
            static = profile.get('static_friction', .50)
            kinetic = profile.get('kinetic_friction', .35)
            rolling_resistance = profile.get('rolling_resistance', .05)
            rolling = profile.get('rolling', False)
            if type(rolling) is not bool:
                raise EvaluationIntegrityError('Object Pull rolling state must be explicit')
            tensile = target.data.get('tags', {}).get('rope_tensile_strength_n')
            if tensile is not None:
                from pull_physics import resolve_one_axis_tug
                anchors = sorted((row for row in snapshot.pull_object_grips
                                  if row[0] == target_id),
                                 key=lambda row: (row[4], row[2]))
                if (len(anchors) != 2 or len(valid) != 2
                        or {row[2] for row in anchors} != {row[0].actor_id for row in valid}
                        or type(tensile) not in (int, float) or not math.isfinite(tensile)
                        or tensile <= 0):
                    for action, _vector, _clipped in valid:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'unsupported_rope_state')
                    continue
                first, second = (snapshot.entity(row[2]) for row in anchors)
                dx = second.position.x - first.position.x
                dy = second.position.y - first.position.y
                separation = math.hypot(dx, dy)
                length = target.data.get('length_m')
                locations = (anchors[1][4] - anchors[0][4])
                if (type(length) not in (int, float) or length <= 0
                        or abs(locations - length) > .001
                        or abs(separation - length) > .001):
                    for action, _vector, _clipped in valid:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'unavailable')
                    continue
                axis = (dx / separation, dy / separation, 0.0)
                force_by_actor = {row[0].actor_id: row[1] for row in valid}
                force_a = -(force_by_actor[first.id][0] * axis[0]
                            + force_by_actor[first.id][1] * axis[1])
                force_b = (force_by_actor[second.id][0] * axis[0]
                           + force_by_actor[second.id][1] * axis[1])
                if force_a < 0 or force_b < 0:
                    for action, _vector, _clipped in valid:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'rope_pull_direction')
                    continue
                mass_a = supported_mass(first)
                mass_b = supported_mass(second)
                rope_mass = supported_mass_kg(target.data.get('weight'))
                tug = resolve_one_axis_tug(force_a_n=force_a, force_b_n=force_b,
                    mass_a_kg=mass_a, mass_b_kg=mass_b, rope_mass_kg=rope_mass,
                    grip_limit_a_n=tensile, grip_limit_b_n=tensile)
                previous = snapshot.motion_velocities_m_s.get(first.id,
                    (0.0, 0.0, 0.0))
                other_previous = snapshot.motion_velocities_m_s.get(second.id,
                    (0.0, 0.0, 0.0))
                rope_previous = snapshot.motion_velocities_m_s.get(target_id,
                    (0.0, 0.0, 0.0))
                if (math.dist(previous, other_previous) > 1e-9
                        or math.dist(previous, rope_previous) > 1e-9):
                    for action, _vector, _clipped in valid:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'rope_velocity_constraint')
                    continue
                net_force = tug.force_b_n - tug.force_a_n
                rope_motion = resolve_horizontal_pull(
                    position=target.position.as_tuple(), velocity=rope_previous,
                    force=(axis[0] * net_force, axis[1] * net_force, 0.0),
                    mass_kg=mass_a + mass_b + rope_mass,
                    support_mass_kg=0.0, gravity_m_s2=gravity,
                    support_static_coefficient=None,
                    object_static_coefficient=static,
                    object_kinetic_coefficient=kinetic,
                    rolling_resistance_coefficient=rolling_resistance,
                    rolling=rolling, friction_mass_kg=rope_mass,
                    duration_s=1.0)
                velocity = rope_motion.velocity
                displacement = tuple(rope_motion.position[i]
                                    - target.position.as_tuple()[i]
                                    for i in range(3))
                connected_ids = {first.id, second.id, target_id}
                from spatial.state import CartesianPosition
                from spatial.visibility import trace_physical_path
                from arena_hex_map import layout_from_encounter_map
                layout = layout_from_encounter_map(snapshot.encounter_map)
                obstructed = False
                for mover in (first, second, target):
                    if mover.position is None:
                        obstructed = True
                        break
                    origin = CartesianPosition(*mover.position.as_tuple())
                    destination = CartesianPosition(*(
                        mover.position.as_tuple()[i] + displacement[i]
                        for i in range(3)))
                    candidates = ((identity, entity)
                        for identity, entity in snapshot.entities.items()
                        if identity not in connected_ids
                        and entity.position is not None
                        and entity.data.get('parent_container_id') is None)
                    path = trace_physical_path(origin, destination, candidates)
                    leaves_map = (layout is not None
                        and layout.cell_at_position(destination) is None)
                    if path.intersections or path.unmodeled_entity_ids or leaves_map:
                        obstructed = True
                        break
                if obstructed:
                    for action, _vector, _clipped in valid:
                        proposals[action.id] = ActionProposal(action.id,
                            action.actor_id, (target_id,), 'unavailable')
                    continue
                owner = min((row[0] for row in valid), key=lambda row: row.id)
                coupled = tuple((member.id, velocity) for member in (first, second))
                effect = PullMotionEffect(owner.id, target_id, velocity,
                    tuple(row[0].id for row in valid
                          if row[2] or tug.clipped), coupled)
                for action, _vector, _clipped in valid:
                    proposals[action.id] = ActionProposal(action.id, action.actor_id,
                        (target_id,), 'success', (effect,) if action.id == owner.id else ())
                continue
            motion = resolve_horizontal_pull(position=target.position.as_tuple(),
                velocity=velocity, force=force, mass_kg=mass, support_mass_kg=0.0,
                gravity_m_s2=gravity, support_static_coefficient=None,
                object_static_coefficient=static, object_kinetic_coefficient=kinetic,
                rolling_resistance_coefficient=rolling_resistance,
                rolling=rolling, duration_s=1.0)
        else:
            motion = resolve_horizontal_pull(position=target.position.as_tuple(),
                velocity=velocity, force=force, mass_kg=mass, support_mass_kg=mass,
                # A resisting Being contributes its separately sampled force;
                # Object surface friction is not assigned to Being targets.
                gravity_m_s2=0.0, support_static_coefficient=None,
                object_static_coefficient=0.0, object_kinetic_coefficient=0.0,
                rolling_resistance_coefficient=0.0, duration_s=1.0)
        if motion.position != target.position.as_tuple():
            from spatial.state import CartesianPosition
            from spatial.visibility import trace_physical_path
            origin = CartesianPosition(*target.position.as_tuple())
            destination = CartesianPosition(*motion.position)
            candidates = ((identity, entity) for identity, entity in
                snapshot.entities.items()
                if identity != target_id and entity.position is not None
                and entity.data.get('parent_container_id') is None)
            path = trace_physical_path(origin, destination, candidates)
            from arena_hex_map import layout_from_encounter_map
            layout = layout_from_encounter_map(snapshot.encounter_map)
            leaves_map = (layout is not None
                and layout.cell_at_position(destination) is None)
            if path.intersections or path.unmodeled_entity_ids or leaves_map:
                # Do not publish velocity that would send an Object or Being
                # through a represented blocker, an unmodeled physical Entity,
                # or outside the adopted Arena footprint.
                for action, _vector, _clipped in valid:
                    proposals[action.id] = ActionProposal(action.id,
                        action.actor_id, (target_id,), 'unavailable')
                continue
        owner = min((row[0] for row in valid), key=lambda row: row.id)
        effect = PullMotionEffect(owner.id, target_id, motion.velocity,
            tuple(row[0].id for row in valid if row[2]))
        for action, _vector, _clipped in valid:
            proposals[action.id] = ActionProposal(action.id, action.actor_id,
                (target_id,), 'success', (effect,) if action.id == owner.id else ())
    return proposals


def _siege_shoot(snapshot, action, rng):
    """Resolve an R74 Location-only catapult/trebuchet physical release.

    The energy dispersion uses the owner-adopted mean-corrected lognormal
    distribution at the R74 relative standard deviation. It adds no separate
    aiming or miss rule.
    """
    from archery_catalog import siege_engine_profile_for
    from archery_physics import POUNDS_TO_KILOGRAMS
    from projectile_physics import perturb_velocity_direction, rayleigh_deviation_degrees
    from spatial.state import CartesianPosition
    from throwing import aim_drag_free_trajectory_at_point, project_trajectory_from_velocity
    from statistics import NormalDist

    actor = snapshot.entities.get(action.actor_id)
    engine = snapshot.entities.get(action.data.get('launcher_id'))
    payload = snapshot.entities.get(action.instrument_id)
    profile = None if engine is None else siege_engine_profile_for(engine.obj_type)
    aim_values = action.data.get('aim_position')
    crew_ids = tuple(action.data.get('crew_ids', ()))
    if (actor is None or engine is None or payload is None or profile is None
            or actor.category != 'being' or engine.category != 'weapon'
            or payload.category != 'object' or actor.position is None
            or engine.position is None or payload.position is not None
            or payload.data.get('parent_container_id') != engine.id
            or action.target_id is not None or action.data.get('aim_mode') != 'fixed'
            or type(aim_values) is not tuple or len(aim_values) != 3
            or len(crew_ids) not in (profile.full_crew, profile.minimum_crew)
            or len(set(crew_ids)) != len(crew_ids) or actor.id not in crew_ids):
        return ActionProposal(action.id, action.actor_id,
            tuple(crew_ids) + (action.instrument_id,), 'unavailable')
    for identity in crew_ids:
        member = snapshot.entities.get(identity)
        if (member is None or member.category != 'being' or member.position is None
                or _helpless(member) or math.dist(member.position.as_tuple(),
                    engine.position.as_tuple()) > 1.5):
            return ActionProposal(action.id, action.actor_id, tuple(crew_ids), 'unavailable')
    try:
        from archery_catalog import siege_shoot_plan
        plan = action.data.get('siege_plan')
        if plan is None:
            raise ValueError('siege aim and crew plan was not frozen at the Encounter boundary')
        if (plan['duration_seconds'] != action.nominal_end - action.start
                or (not plan['same_aim'] and len(crew_ids) != profile.full_crew)):
            raise ValueError('crew and aim schedule changed after preflight')
        mass = payload.data['weight'] * POUNDS_TO_KILOGRAMS
        if not math.isfinite(mass) or mass <= 0:
            raise ValueError('siege payload must have a positive represented mass')
        q_energy = rng.roll('1d100')
        z = NormalDist().inv_cdf((q_energy - .5) / 100.0)
        log_sigma = math.sqrt(math.log1p(profile.relative_energy_sigma ** 2))
        energy = profile.reference_energy_j * math.exp(log_sigma * z - .5 * log_sigma ** 2)
        speed = math.sqrt(2.0 * energy / mass)
        bounds = engine.geometry.bounds(engine.position)
        release = CartesianPosition(engine.position.x, engine.position.y,
                                    bounds.maximum.z + .01)
        aim = CartesianPosition(*aim_values)
        _elevation, _azimuth, nominal = aim_drag_free_trajectory_at_point(
            release_velocity_yd_s=speed / .9144, release_position=release,
            target_position=aim)
        lead_skill = actor.data.get('weapon_skills', {}).get('Catapult', 0) or 0
        accuracy = max(0, int(lead_skill))
        q_angle = rng.roll('1d100')
        q_heading = rng.roll('1d360')
        angle = rayleigh_deviation_degrees(quantile_d100=q_angle,
            accuracy_points=accuracy) * (.25 / .43)
        heading = q_heading - 1
        velocity = perturb_velocity_direction(nominal.velocity_m_s,
            angular_degrees=angle, heading_degrees=heading)
        trajectory = project_trajectory_from_velocity(velocity_m_s=velocity,
            release_position=release, landing_elevation_m=0.0)
        damage = engine.data.get('attacks', {}).get('R', {}).get('d')
        penetration = engine.data.get('attacks', {}).get('R', {}).get('p')
        if type(damage) is not int or damage <= 0 or not penetration:
            raise ValueError('siege engine lacks its configured ranged damage profile')
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return ActionProposal(action.id, action.actor_id,
            (engine.id, action.instrument_id), 'unreachable')
    effect = ProjectileReleaseEffect(action.id, payload.id, snapshot.boundary,
        release.as_tuple(), trajectory.velocity_m_s,
        snapshot.boundary + trajectory.flight_time_s,
        trajectory.landing_position.as_tuple(), trajectory.landing_position.z,
        None, int(lead_skill), 0, False, actor.id, 0, damage, penetration,
        False, True, 'fixed', tuple(aim_values), tuple(aim_values),
        action.data.get('aim_radius_m'), accuracy_model='rayleigh-d100-v1',
        dispersion_sigma_degrees=.25 * 2.0 ** (-accuracy / 4.0),
        dispersion_angle_degrees=angle, dispersion_heading_degrees=float(heading),
        dispersion_quantile_d100=q_angle, sampled_launch_energy_j=energy,
        energy_quantile_d100=q_energy)
    return ActionProposal(action.id, actor.id, (payload.id,), 'released', (effect,),
        metadata=(('effective_energy_j', energy), ('energy_quantile_d100', q_energy),
                  ('projectile_mass_kg', mass),
                  ('launch_speed_m_s', math.sqrt(sum(value * value for value in velocity))),
                  ('impact_time', snapshot.boundary + trajectory.flight_time_s),
                  ('accuracy_model', 'rayleigh-d100-v1'),
                  ('dispersion_sigma_degrees', .25 * 2.0 ** (-accuracy / 4.0)),
                  ('dispersion_angle_degrees', angle),
                  ('dispersion_heading_degrees', float(heading)),
                  ('dispersion_quantile_d100', q_angle)))


@dataclass(frozen=True)
class ObjectGripEffect:
    """Typed, Target-owned receipt for an Object Grip or same-ID Wrest transfer."""
    source_action_id: str
    target_id: str
    actor_id: str
    holder_id: str
    state_id: str
    operation: str
    actor_hand: str
    holder_hand: str
    grip_location_m: float | None = None


@dataclass(frozen=True)
class ActionProposal:
    action_id: str
    actor_id: str
    target_ids: tuple
    outcome: str
    effects: tuple = ()
    defenses: tuple = ()
    metadata: tuple = ()


@dataclass(frozen=True)
class RandomDraw:
    action_id: str
    purpose: str
    sides: int
    value: int


@dataclass(frozen=True, order=True)
class EffectIdentity:
    """Stable batch/source/channel/slot identity, allocated before reduction."""
    encounter_id: str
    boundary: int
    source_action_id: str
    channel: str
    slot: int


@dataclass(frozen=True)
class IdentifiedEffect:
    identity: EffectIdentity
    effect: object


@dataclass(frozen=True)
class EvaluationResult:
    proposals: tuple
    trace: tuple
    provisional_rng_state: tuple
    # Exact transient frozen read boundary, never a live Encounter reference.
    snapshot: EvaluationSnapshot | None = field(default=None, repr=False, compare=False)
    identified_effects: tuple = ()
    observer_context: object = field(default=None, repr=False, compare=False)


def bind_evaluation_result(snapshot, proposals, trace, provisional_rng_state):
    """Package already-calculated native proposals, without evaluating/reducing.

    This is an internal provenance envelope, not authentication of arbitrary
    Python producers. The candidate reconciler validates complete coverage and
    typed records. Mirrored strike defense dependencies are references, not new
    effects; only the designated defense owns its defense record.
    """
    if type(snapshot) is not EvaluationSnapshot or type(proposals) is not tuple:
        raise EvaluationIntegrityError('native snapshot and proposal tuple required')
    identified = []
    for proposal in proposals:
        if (type(proposal) is not ActionProposal or type(proposal.action_id) is not str
                or type(proposal.effects) is not tuple or type(proposal.defenses) is not tuple):
            raise UnsupportedEvaluation('opaque proposal envelope')
        for slot, effect in enumerate(proposal.effects):
            identified.append(IdentifiedEffect(EffectIdentity(snapshot.encounter_id,
                snapshot.boundary, proposal.action_id, 'effect', slot), effect))
        for slot, effect in enumerate(proposal.defenses):
            if type(effect) is DefenseEffect and type(effect.source_action_id) is not str:
                raise EvaluationIntegrityError('opaque defense source identity')
            if type(effect) is DefenseEffect and effect.source_action_id == proposal.action_id:
                identified.append(IdentifiedEffect(EffectIdentity(snapshot.encounter_id,
                    snapshot.boundary, proposal.action_id, 'defense', slot), effect))
    return EvaluationResult(proposals, trace, provisional_rng_state, snapshot, tuple(identified))


class _ProvisionalRandom:
    def __init__(self, state):
        self.rng = random.Random()
        self.rng.setstate(state)
        self.trace = []
        self.action_id = None
        self.calculation_rows = {}

    def record_calculation(self, subject_id, *, dice, ability=0, skill=0,
                           situational=0, total=None, label='opposed check'):
        """Retain operands already used by a native check without drawing again."""
        self.calculation_rows.setdefault(self.action_id, []).append({
            'subject_id': subject_id, 'dice': tuple(dice), 'ability': ability,
            'skill': skill, 'situational': situational,
            'total': sum(dice) + ability + skill + situational
                if total is None else total,
            'label': label,
        })

    def roll(self, dice):
        sides = int(dice.removeprefix('1d').split('+')[0])
        value = self.rng.randint(1, sides)
        self.trace.append(RandomDraw(self.action_id, dice, sides, value))
        return value

    def roll_probability(self, probability, purpose):
        if type(probability) not in (int,float) or not 0 <= probability <= 1:
            raise EvaluationIntegrityError('invalid probability for native grip release')
        value = self.rng.getrandbits(53)
        self.trace.append(RandomDraw(self.action_id, purpose, 2**53, value))
        return value < int(probability * (2**53))

    def choose_shield(self, shields):
        if not shields:
            return None
        index = self.rng.choice(range(len(shields)))
        self.trace.append(RandomDraw(self.action_id, 'shield_choice_index', len(shields), index))
        return shields[index]


def _helpless(actor):
    d = actor.data
    return (actor.hp <= 0 or d['fatigue_level'] == 5 or d['states'].get('paralyzed', False)
        or d['states'].get('stunned', False) or d['states'].get('subdual_unconscious', False)
        or any(d['abilities'][k] == 0 for k in ('STR','DEX','CON')))


def _first_tower_shield_path_intersection(snapshot, flight):
    """Return the earliest planted panel hit by a represented ballistic path."""
    if flight.impact_outcome == 'shield_blocked' and flight.collision_object_id is not None:
        committed = snapshot.entities.get(flight.collision_object_id)
        if (committed is not None and committed.category == 'weapon'
                and committed.data.get('tower_shield_plant') is not None):
            return committed.id
    duration = flight.impact_time - flight.release_time
    from spatial.geometry import OrientedPanel
    intersections = []
    for entity in snapshot.entities.values():
        if (entity.category != 'weapon'
                or entity.data.get('tower_shield_plant') is None
                or type(entity.geometry) is not OrientedPanel
                or entity.position is None):
            continue
        elapsed = entity.geometry.ballistic_intersection_time(
            flight.release_position, flight.velocity_m_s, duration,
            entity.position, gravity_m_s2=10.0)
        if elapsed is not None and elapsed < duration - 1e-9:
            intersections.append((elapsed, entity.id))
    if not intersections:
        return None
    intersections.sort()
    if (len(intersections) > 1
            and abs(intersections[0][0] - intersections[1][0]) <= 1e-9):
        raise UnsupportedEvaluation(
            'coincident planted tower shields leave the first cover Object underdetermined')
    return intersections[0][1]


def _magic_weapon_can_damage_shield(shield, weapon):
    """Apply adopted magic-shield damage immunity and enhancement comparison."""
    if shield.data.get('is_magical') is not True:
        return True
    if weapon is None or weapon.data.get('is_magical') is not True:
        return False
    shield_bonus = shield.data.get('magic_bonus')
    weapon_bonus = weapon.data.get('magic_bonus')
    if (type(shield_bonus) is not int or not 1 <= shield_bonus <= 5
            or type(weapon_bonus) is not int or not 1 <= weapon_bonus <= 5):
        raise UnsupportedEvaluation(
            'magical shield durability requires authored numeric bonuses for both Objects')
    return weapon_bonus >= shield_bonus


def _shield_allocation_entries(row):
    """Normalize persisted legacy and magic-aware passive allocation rows."""
    if type(row) is not tuple or len(row) not in (4, 6) or type(row[3]) is not tuple:
        raise EvaluationIntegrityError('passive shield allocation row is malformed')
    if len(row) == 4 and row[3] and type(row[3][0]) is tuple:
        entries = row[3]
        if any(type(entry) is not tuple or len(entry) != 3
                or type(entry[0]) is not str
                or type(entry[1]) is not int or entry[1] < 0
                or type(entry[2]) is not int or entry[2] < 0
                for entry in entries):
            raise EvaluationIntegrityError('passive shield per-Action allocation is malformed')
        return entries
    if len(row) == 4:
        if any(type(identity) is not str for identity in row[3]):
            raise EvaluationIntegrityError('legacy passive shield allocation is malformed')
        return tuple((identity, 0, 0) for identity in row[3])
    size_points, timing_points = row[4:]
    if (any(type(identity) is not str for identity in row[3])
            or type(size_points) is not int or size_points < 0
            or type(timing_points) is not int or timing_points < 0):
        raise EvaluationIntegrityError('passive shield magic allocation is malformed')
    return tuple((identity, size_points, timing_points) for identity in row[3])


def resolve_targeted_throw_arrival(snapshot, flight, projectile_id, rng):
    """Resolve a thrown physical missile at its actual represented contact.

    The native Throw Action freezes aim dispersion in its launch velocity and
    then shares the Shoot interval flight, geometry, contact ordering, Deflect,
    impact-profile, custody, and persistence machinery. Arrival never performs
    an abstract attack roll or manufactures a miss direction.
    """
    if getattr(flight, 'is_missile', False) is not True:
        raise EvaluationIntegrityError(
            'unsupported legacy nonphysical Throw flight classification')
    collision_id = getattr(flight, 'collision_object_id', None)
    target = snapshot.entities.get(collision_id or flight.target_id)
    shield_allocations = tuple(row for row in snapshot.shield_allocations
        if target is not None and type(row) is tuple and len(row) in (4, 6)
        and row[0] == snapshot.boundary and row[1] == target.id)
    shields = tuple(() if target is None else target.data.get('shields', ()))
    collision_is_tower = (collision_id is not None and target is not None
        and target.category == 'weapon'
        and target.data.get('tower_shield_plant') is not None)
    tower_shield_id = (collision_id if collision_is_tower else
        _first_tower_shield_path_intersection(snapshot, flight))
    attacker = snapshot.entities.get(flight.attacker_id)
    projectile = snapshot.entities.get(projectile_id)
    if attacker is None or attacker.category != 'being' or projectile is None:
        raise EvaluationIntegrityError('targeted projectile arrival lost its native source facts')
    if getattr(flight, 'is_missile', False) and collision_id is not None:
        from arena_hex_map import terminal_surfaces_from_encounter_map
        if collision_id in {row[0] for row in
                terminal_surfaces_from_encounter_map(snapshot.encounter_map)}:
            return 'terminal_surface_contact', None, (), 0
    if (getattr(flight, 'is_missile', False) and collision_id is None
            and tower_shield_id is None):
        if flight.aim_mode == 'fixed':
            return 'location_reached', None, (), 0
        if target is None:
            return 'accurate_no_contact', None, (), 0
    if getattr(flight, 'is_missile', False) and (tower_shield_id is not None or target is None):
        if tower_shield_id is None:
            raise UnsupportedEvaluation(
                'missile flight has no planted-panel intersection; a native Shoot target resolver is not implemented')
        if flight.damage_potential is None:
            raise UnsupportedEvaluation(
                'missile panel collision requires an explicitly represented damage potential')
        # The adopted missile rule treats the planted tower as an obstacle:
        # stop before resolving any attack against the Being behind it. Its
        # fixed size-5 durability uses ordinary damage above shield size.
        rng.action_id = flight.source_action_id
        incoming = rng.roll(f'1d{flight.damage_potential}') + flight.extra_damage
        shield = snapshot.entity(tower_shield_id)
        durability_loss = max(0, incoming - 5)
        effects = ()
        if durability_loss and _magic_weapon_can_damage_shield(shield, projectile):
            effects = (DamageEffect(flight.source_action_id, tower_shield_id,
                                    durability_loss, 'shield'),)
        return 'shield_blocked', None, effects, (durability_loss if effects else 0)
    if tower_shield_id is not None and not getattr(flight, 'is_missile', False):
        # A native Throw follows the targeted-arrival damage path, but a
        # planted panel encountered before its target still ends that flight.
        # Use the same represented kinetic-energy estimate as the ordinary
        # thrown impact; HP remains a consequence, never an energy unit.
        relative_speed = math.dist(flight.velocity_m_s,
            snapshot.motion_velocities_m_s.get(tower_shield_id, (0.0, 0.0, 0.0)))
        incoming_potential = math.floor(2 * projectile.data['weight']
            * (relative_speed / 20.0) ** 2 + 0.5)
        if incoming_potential <= 0:
            return 'shield_blocked', None, (), 0
        rng.action_id = flight.source_action_id
        incoming = rng.roll(f'1d{incoming_potential}') + flight.extra_damage
        shield = snapshot.entity(tower_shield_id)
        durability_loss = max(0, incoming - 5)
        effects = ()
        if durability_loss and _magic_weapon_can_damage_shield(shield, projectile):
            effects = (DamageEffect(flight.source_action_id, tower_shield_id,
                                    durability_loss, 'shield'),)
        return 'shield_blocked', None, effects, (durability_loss if effects else 0)
    if target is None or target.category != 'being':
        if getattr(flight, 'is_missile', False):
            from spatial.geometry import AxisAlignedBox
            if (target is not None and target.category in ('object', 'weapon')
                    and collision_id is not None):
                if (target.data.get('parent_container_id') is not None
                        or target.data.get('is_magical') is True
                        or target.hp <= 0):
                    raise UnsupportedEvaluation(
                        'attended, magical, or destroyed Object impact lacks an adopted missile consequence')
                hardness = target.data.get('hardness')
                if type(hardness) not in (int, float) or hardness < 0:
                    raise UnsupportedEvaluation(
                        'Object impact requires explicit nonnegative hardness')
                if flight.damage_potential is None:
                    if target.data.get('collision_profile_id') is not None:
                        # Generic thrown Objects have no ordinary weapon die.
                        # The explicit profile supplies the separate physical
                        # response; do not invent an HP-to-energy conversion.
                        return 'object_contact', None, (), 0
                    raise UnsupportedEvaluation(
                        'Object impact requires an explicitly represented damage potential')
                rng.action_id = flight.source_action_id
                from action_calculations import attack_hits, hit_outcome
                if getattr(flight, 'is_missile', False):
                    attack = 'normal'
                else:
                    attack = hit_outcome(
                        snapshot.attack_dc + flight.range_dc_adjustment,
                        rng.roll,
                        lambda roll, difficulty: attack_hits(
                            roll, flight.attack_bonus, 0, difficulty),
                        lambda _difficulty: True, lambda _difficulty: True)
                if attack == 'miss':
                    direction = (flight.aim_miss_direction
                        if flight.aim_miss_direction is not None else rng.roll('1d8'))
                    return 'miss', direction, (), 0
                if attack == 'fatal':
                    raise UnsupportedEvaluation(
                        'Object impact cannot use a Being-only fatal consequence')
                raw = rng.roll(f'1d{flight.damage_potential}') + flight.extra_damage
                if attack == 'critical':
                    raw += rng.roll(f'1d{flight.damage_potential}')
                amount = max(0, raw - hardness)
                effects = (() if amount == 0 else
                    (DamageEffect(flight.source_action_id, target.id, amount, 'object'),))
                return 'object_contact', None, effects, amount
            if (target is not None and target.category in ('object', 'weapon')
                    and type(target.geometry) is AxisAlignedBox
                    and target.position is not None
                    and target.geometry.contains(flight.landing_position, target.position)):
                # Bounded Object contact stops the same missile; this candidate
                # does not invent durability damage for an unmodeled attack.
                return 'object_contact', None, (), 0
            return ('accurate_no_contact' if getattr(flight, 'is_missile', False)
                    else 'miss', None if getattr(flight, 'is_missile', False)
                    else rng.roll('1d8'), (), 0)
        return 'target_moved', None, (), 0
    if target.position is None:
        if getattr(flight, 'is_missile', False):
            rng.action_id = flight.source_action_id
            return ('accurate_no_contact', None, (), 0)
        return 'target_moved', None, (), 0
    landing = (flight.collision_position if collision_id is not None
               else flight.landing_position)
    if getattr(flight, 'is_missile', False):
        target_height = target.data.get('height') or target.data.get('length')
        target_weight = target.data.get('weight')
        if (type(target_height) not in (int, float)
                or type(target_weight) not in (int, float)):
            raise UnsupportedEvaluation(
                'Being projectile contact requires represented height and weight')
        from archery_geometry import being_hit_envelope
        try:
            envelope = being_hit_envelope(position=target.position,
                height_inches=target_height, weight_lb=target_weight,
                posture=target.data.get('posture') or 'standing',
                facing=target.data.get('hex_facing'))
        except (TypeError, ValueError) as exc:
            raise UnsupportedEvaluation(
                f'Being projectile envelope is unavailable: {exc}') from exc
        coincident = (collision_id is not None or envelope.contains(landing))
    else:
        coincident = math.dist(target.position.as_tuple(), landing.as_tuple()) <= 1e-6
    if not coincident:
        if getattr(flight, 'is_missile', False):
            return 'accurate_no_contact', None, (), 0
        return 'target_moved', None, (), 0
    feature_miss_incidental = False
    if (getattr(flight, 'is_missile', False)
            and getattr(flight, 'aim_feature_id', None) is not None
            and collision_id == flight.target_id):
        feature = target.data.get('archery_feature_regions', {}).get(
            flight.aim_feature_id)
        if feature is None:
            raise EvaluationIntegrityError(
                'tracked feature receipt lost its authored region')
        from archery_features import feature_center
        velocity = snapshot.motion_velocities_m_s.get(target.id, (0.0, 0.0, 0.0))
        elapsed = max(0.0, snapshot.boundary - flight.collision_time)
        contact_parent = CartesianPosition(
            target.position.x - velocity[0] * elapsed,
            target.position.y - velocity[1] * elapsed,
            target.position.z - velocity[2] * elapsed)
        center = feature_center(contact_parent, feature)
        feature_miss_incidental = math.dist(
            center.as_tuple(), landing.as_tuple()) > feature['radius_m']
    if len(shields) > 1 and not shield_allocations and tower_shield_id is None:
        raise UnsupportedEvaluation(
            'multiple shields require prior visible-flight allocation before projectile outcomes')
    posture_adjustment = {'lying': 4, 'prone': 4, 'sitting': 2,
                          'kneeling': 2}.get(target.data.get('posture'), 0)
    size_adjustment = {'diminutive': 12, 'tiny': 8, 'small': 4,
                       'large': -4, 'huge': -8, 'gargantuan': -12,
                       'colossal': -16}.get(target.data.get('size_category'), 0)
    moving_adjustment = 2 if target.id in snapshot.moving_ids else 0
    source_adjustment = 4 if flight.source_moving else 0
    dc = (snapshot.attack_dc + flight.range_dc_adjustment + posture_adjustment
          + size_adjustment + moving_adjustment + source_adjustment)
    target_defense = target.data.get('strategy', {}).get('defense', 0)
    rng.action_id = flight.source_action_id
    from action_calculations import (attack_hits, hit_outcome, saving_throw,
        armor_impact, armor_penetration_profile, shield_impact)
    from utils import experience_level, saving_throw_experience_modifier
    def hits(roll, difficulty):
        return attack_hits(roll, flight.attack_bonus, target_defense, difficulty)
    def save(being, difficulty):
        return saving_throw(rng.roll('1d20'), difficulty,
            saving_throw_experience_modifier(experience_level(being.data['experience'])))
    coup_de_grace = getattr(flight, 'coup_de_grace', False)
    coup_contact = coup_de_grace and collision_id == flight.target_id
    if coup_contact and _helpless(target):
        attack = 'critical'
    elif coup_contact:
        return 'target_moved', None, (), 0
    elif getattr(flight, 'is_missile', False):
        attack = 'normal'
    elif (flight.accuracy_success is not None
            and collision_id == flight.target_id
            and not feature_miss_incidental):
        if not flight.accuracy_success and not feature_miss_incidental:
            return 'miss', flight.aim_miss_direction, (), 0
        attack = flight.accuracy_outcome or 'normal'
    else:
        attack = hit_outcome(dc, rng.roll, hits,
            lambda difficulty: save(target, difficulty),
            lambda difficulty: save(attacker, difficulty))
    if attack == 'fatal':
        return 'fatal', None, (FatalEffect(flight.source_action_id, target.id),), 0
    if attack not in ('normal', 'critical'):
        direction = rng.roll('1d8')
        return 'miss', direction, (), 0

    target_velocity = snapshot.motion_velocities_m_s.get(target.id, (0.0, 0.0, 0.0))
    relative_speed = math.dist(flight.velocity_m_s, target_velocity)
    if flight.damage_potential is not None:
        potential = flight.damage_potential
        penetration = flight.damage_penetration
    else:
        maximum = 2 * projectile.data['weight'] * (relative_speed / 20.0) ** 2
        potential = math.floor(maximum + 0.5)
        penetration = 'B'
    effects = []
    if potential == 0:
        return 'hit', None, (), 0
    ordinary = rng.roll(f'1d{potential}') + flight.extra_damage
    critical = rng.roll(f'1d{potential}') if attack == 'critical' else 0
    protected = ordinary
    if shields or tower_shield_id is not None:
        projectile_blocks = tuple(row for row in snapshot.actions.values()
            if row.family == 'defense' and row.lifecycle == 'pending'
            and row.boundary == snapshot.boundary
            and row.data.get('kind') == 'block'
            and row.data.get('target_action_id') == projectile_id
            and row.actor_id == target.id)
        if len(projectile_blocks) > 1:
            raise EvaluationIntegrityError(
                'one projectile cannot be assigned to multiple active Block Actions')
        block_action = projectile_blocks[0] if projectile_blocks else None
        assigned_row = next((row for row in shield_allocations
            if projectile_id in tuple(item[0] for item in _shield_allocation_entries(row))), None)
        assigned = None if assigned_row is None else assigned_row[2]
        block_shield_id = None if block_action is None else block_action.instrument_id
        if (block_shield_id is not None and block_shield_id not in shields):
            raise EvaluationIntegrityError('projectile Block names a shield not borne by its defender')
        if (assigned is not None and block_shield_id is not None
                and assigned != block_shield_id):
            raise EvaluationIntegrityError(
                'passive shield allocation and active Block cannot select different shields')
        if block_shield_id is not None:
            shield_id = block_shield_id
        elif assigned is not None:
            shield_id = assigned
        elif tower_shield_id is not None:
            shield_id = tower_shield_id
        elif shield_allocations:
            shield_id = None
        else:
            shield_id = rng.choose_shield(shields)
        if shield_id is not None and shield_id not in shields and shield_id != tower_shield_id:
            raise EvaluationIntegrityError('projectile allocation names a shield not borne at the snapshot')
        if shield_id is not None:
            shield = snapshot.entity(shield_id)
            allocation = next(((size_points, timing_points)
                for identity, size_points, timing_points in _shield_allocation_entries(assigned_row)
                if identity == projectile_id), (0, 0)) if assigned_row is not None else (0, 0)
            if block_action is not None:
                allocation = (block_action.data.get('shield_size_points', 0),
                              block_action.data.get('shield_timing_points', 0))
            effective_size = max(1, int(shield.data['size']) - allocation[0])
            interception_size = effective_size + (1 if block_action is not None else 0)
            intercepted, through = shield_impact(
                protected, interception_size, rng.roll('1d10+0'))
            effects.append(ProtectionEffect(flight.source_action_id, shield_id, 'shield',
                protected, through, intercepted))
            if intercepted:
                if block_action is not None:
                    through = max(0, protected - interception_size - 2)
                    effects[-1] = ProtectionEffect(flight.source_action_id,
                        shield_id, 'shield', protected, through, intercepted)
                shield_hp_loss = max(0, protected - effective_size)
                throw_profile = (flight.accuracy_model
                    == 'estimated-throw-rayleigh-d100-v1')
                if ((not getattr(flight, 'is_missile', False) or throw_profile)
                        and shield_hp_loss
                        and _magic_weapon_can_damage_shield(shield, projectile)):
                    effects.append(DamageEffect(flight.source_action_id, shield_id,
                                                shield_hp_loss, 'shield'))
            protected = through
    armor_id = target.data.get('armor_id')
    if armor_id is not None:
        armor = snapshot.entity(armor_id)
        dealt, through = armor_impact(protected, armor.data['defenses'], penetration)
        effects.extend((ProtectionEffect(flight.source_action_id, armor_id,
            'armor', protected, through, True),
            DamageEffect(flight.source_action_id, armor_id, dealt, 'armor')))
        protected = through
    effects.append(DamageEffect(flight.source_action_id, target.id, protected, 'body'))
    if critical:
        effects.append(DamageEffect(flight.source_action_id, target.id, critical, 'critical_bypass'))
    if coup_de_grace and target.hp - protected - critical > -10:
        if not save(target, 10 + protected + critical):
            effects.append(FatalEffect(flight.source_action_id, target.id))
            return 'fatal', None, tuple(effects), protected + critical
    return ('feature_miss_incidental' if feature_miss_incidental else 'hit',
            None, tuple(effects), protected + critical)


def defense_practice_skill(action, entities):
    """Identify the skill exercised by the declared defense instrument."""
    if action.data['kind'] != 'parry':
        return 'tumble'
    if action.instrument_id is None:
        return 'unarmed combat'
    return entities[action.instrument_id].data['original_type']


def _defense(snapshot, action, rng):
    actor = snapshot.entity(action.actor_id)
    kind = action.data['kind']
    if action.data.get('target_action_id') is None:
        if kind not in ('parry', 'dodge', 'deflect') or action.target_id is not None:
            raise EvaluationIntegrityError('only Dodge, Parry, and Deflect can be prepared without a target')
        if action.data.get('ready_at') != action.nominal_end:
            raise EvaluationIntegrityError('target-free defense preparation must end when ready')
        if kind == 'deflect':
            from hand_resources import functional_hands
            if (_helpless(actor)
                    or (actor.data.get('skills', {}).get('unarmed combat', 0) or 0) <= 0
                    or actor.position is None
                    or not any(hand in ('left hand', 'right hand')
                        for hand in functional_hands(
                            dict(actor.data.get('body_parts', {})),
                            dict(actor.data.get('states', {}))))):
                return ActionProposal(action.id, actor.id, (), 'unable_to_defend')
        if kind == 'parry' and action.instrument_id is None:
            from hand_resources import functional_hands
            if (_helpless(actor)
                    or action.data.get('parry_hand') not in functional_hands(
                        dict(actor.data.get('body_parts', {})),
                        dict(actor.data.get('states', {})))
                    or (actor.data.get('skills', {}).get('unarmed combat', 0) or 0) <= 0
                    or type(actor.data.get('weight')) not in (int, float)
                    or actor.data['weight'] <= 0):
                return ActionProposal(action.id, actor.id, (), 'unable_to_defend')
        return ActionProposal(action.id, actor.id, (), 'ready')
    attacker = snapshot.entity(action.target_id)
    target_identity = action.data['target_action_id']
    projectile_target = snapshot.entities.get(target_identity)
    if (kind == 'block' and projectile_target is not None
            and projectile_target.category in ('object', 'weapon')
            and projectile_target.data.get('projectile_source_action_id') is not None):
        projectile = projectile_target
        if (_helpless(actor) or action.instrument_id not in actor.data['shields']):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
        if (projectile is None or action.data.get('ready_at') is None
                or action.data['ready_at'] != snapshot.boundary
                or projectile.data.get('projectile_target_id') != actor.id
                or projectile.data.get('projectile_status') not in ('in_flight', 'landed')
                or projectile.data.get('projectile_impact_time') > snapshot.boundary):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        if projectile.id not in snapshot.awareness.get(actor.id, ()):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        dependency = DefenseEffect(action.id, projectile.id, kind, True, True)
        return ActionProposal(action.id, actor.id, (attacker.id,), 'blocked', (),
                              (dependency,))
    strike = snapshot.actions[target_identity]
    if kind == 'block' and strike.family in ('throw', 'shoot'):
        projectile = next((entity for entity in snapshot.entities.values()
            if entity.category in ('object', 'weapon')
            and entity.data.get('projectile_source_action_id') == strike.id
            and entity.data.get('projectile_target_id') == actor.id
            and entity.data.get('projectile_status') in ('in_flight', 'landed')
            and entity.data.get('projectile_impact_time') <= snapshot.boundary), None)
        if (_helpless(actor) or action.instrument_id not in actor.data['shields']):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
        if (projectile is None or action.data.get('ready_at') is None
                or action.data['ready_at'] != snapshot.boundary
                or strike.actor_id != attacker.id):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        if projectile.id not in snapshot.awareness.get(actor.id, ()):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        dependency = DefenseEffect(action.id, strike.id, kind, True, True)
        return ActionProposal(action.id, actor.id, (attacker.id,), 'blocked', (),
                              (dependency,))
    if kind == 'yield' and strike.family == 'grappling' and strike.data.get('event_type') == 'bull rush':
        if (strike.lifecycle != 'pending' or strike.actor_id != attacker.id
                or strike.target_id != actor.id or strike.nominal_end != action.nominal_end):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        start, attacker_start = (action.data.get('start_position'),
                                 action.data.get('target_position'))
        current_distance = snapshot.distance(actor.id, attacker.id)
        if (start is None or attacker_start is None or current_distance is None
                or math.dist(actor.position.as_tuple(), attacker.position.as_tuple())
                   <= math.dist(start.as_tuple(), attacker_start.as_tuple())):
            dependency = DefenseEffect(action.id, strike.id, kind, False, False)
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_space', (),
                                  (dependency,))
        dependency = DefenseEffect(action.id, strike.id, kind, True, True)
        return ActionProposal(action.id, actor.id, (attacker.id,), 'yielded', (),
                              (dependency,))
    prepared = action.data.get('prepared_defense')
    if prepared is not None:
        if (kind not in ('parry', 'dodge') or prepared['kind'] != kind
                or prepared['actor_id'] != actor.id
                or prepared['ready_at'] > strike.nominal_end
                or strike.family != 'melee' or strike.lifecycle != 'pending'
                or strike.actor_id != attacker.id or strike.target_id != actor.id
                or strike.nominal_end != action.nominal_end):
            raise EvaluationIntegrityError('invalid retained-defense assignment')
        if _helpless(actor):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
        if attacker.id not in snapshot.awareness.get(actor.id, ()):
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        if kind == 'parry':
            incoming_weapon = snapshot.entity(strike.instrument_id)
            if prepared['instrument_id'] is None:
                from hand_resources import functional_hands
                if (prepared.get('parry_hand') not in functional_hands(
                        dict(actor.data.get('body_parts', {})),
                        dict(actor.data.get('states', {})))
                        or (actor.data.get('skills', {}).get('unarmed combat', 0) or 0) <= 0
                        or incoming_weapon.data.get('weight') is None
                        or actor.data.get('weight') is None
                        or incoming_weapon.data['weight'] > .15 * actor.data['weight']):
                    return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
            else:
                if prepared['instrument_id'] not in actor.data['held']:
                    return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
                parrying_weapon = snapshot.entity(prepared['instrument_id'])
                if parrying_weapon.hp <= 0:
                    return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
                if (parrying_weapon.data.get('weight') is None
                        or incoming_weapon.data.get('weight') is None
                        or incoming_weapon.data['weight'] > 3 * parrying_weapon.data['weight']
                        or actor.data['weapon_skills'].get(parrying_weapon.data['original_type'], 0) <= 1):
                    return ActionProposal(action.id, actor.id, (attacker.id,), 'unable_to_defend')
        if snapshot.melee_status(strike)[0] != 'in_reach':
            return ActionProposal(action.id, actor.id, (attacker.id,), 'no_threat')
        dependency = DefenseEffect(action.id, strike.id, kind, True, False)
        return ActionProposal(action.id, actor.id, (attacker.id,), 'assigned', (), (dependency,))
    eligible = False
    success = False
    effects = ()
    resolution_parameters = {}
    if (_helpless(actor) or (kind == 'parry' and
            (action.instrument_id not in actor.data['held']
             or snapshot.entity(action.instrument_id).hp <= 0))):
        outcome = 'unable_to_defend'
    elif kind == 'block' and action.instrument_id not in actor.data['shields']:
        outcome = 'unable_to_defend'
    elif (strike.family != 'melee' or strike.lifecycle != 'pending' or
          strike.actor_id != attacker.id or strike.target_id != actor.id or
          strike.nominal_end != action.nominal_end):
        outcome = 'no_threat'
    elif action.data['ready_at'] is None or action.data['ready_at'] > strike.nominal_end:
        raise EvaluationIntegrityError('invalid defense readiness')
    else:
        status = snapshot.melee_status(strike)[0]
        eligible = status == 'in_reach' or (kind == 'dodge' and (strike.id, True) in action.data['threat_at_schedule'])
        if not eligible:
            outcome = 'no_threat'
        else:
            if kind == 'yield':
                start, attacker_start = (action.data.get('start_position'),
                                         action.data.get('target_position'))
                current_distance = snapshot.distance(actor.id, attacker.id)
                if (start is None or attacker_start is None or current_distance is None
                        or math.dist(actor.position.as_tuple(), attacker.position.as_tuple())
                           <= math.dist(start.as_tuple(), attacker_start.as_tuple())):
                    dependency = DefenseEffect(action.id, strike.id, kind, False, False)
                    return ActionProposal(action.id, actor.id, (attacker.id,), 'no_space', (),
                                          (dependency,))
                dependency = DefenseEffect(action.id, strike.id, kind, True, True)
                return ActionProposal(action.id, actor.id, (attacker.id,), 'yielded', (),
                                      (dependency,))
            if kind == 'block':
                success = True
                outcome = 'blocked'
                dependency = DefenseEffect(action.id, strike.id, kind, True, True)
                return ActionProposal(action.id, actor.id, (attacker.id,), outcome, (), (dependency,))
            skill = defense_practice_skill(action, snapshot.entities)
            skill_book = (actor.data['skills'] if kind == 'parry'
                          and action.instrument_id is None
                          else actor.data['weapon_skills'] if kind == 'parry'
                          else actor.data['skills'])
            rank = skill_book.get(skill, 0) or 0
            if status != 'in_reach':
                success = True
            else:
                weapon = snapshot.entity(strike.instrument_id)
                attack_rank = attacker.data['weapon_skills'].get(weapon.data['original_type'], 0) or 0
                defense_priority = action.data.get('multiple_action_priority', 0) or 0
                attack_priority = strike.data.get('multiple_action_priority', 0) or 0
                defense_roll = rng.roll('1d20')
                attack_roll = rng.roll('1d20')
                defense_allocation = actor.data['strategy']['defense']
                attack_allocation = strike.data['strategy']['attack']
                defense_total = (defense_roll + rank + defense_allocation
                    - defense_priority)
                attack_total = (attack_roll + attack_rank + attack_allocation
                    - attack_priority)
                success = defense_succeeds(defense_roll, rank,
                    defense_allocation - defense_priority,
                    attack_roll, attack_rank,
                    attack_allocation - attack_priority)
                resolution_parameters = {
                    'defender_roll': defense_roll,
                    'defender_skill_rank': rank,
                    'defender_strategy': defense_allocation,
                    'defender_priority_penalty': defense_priority,
                    'defender_total': defense_total,
                    'attacker_roll': attack_roll,
                    'attacker_skill_rank': attack_rank,
                    'attacker_strategy': attack_allocation,
                    'attacker_priority_penalty': attack_priority,
                    'attacker_total': attack_total,
                    'defense_margin': defense_total-attack_total,
                    'defense_succeeded': success,
                }
            outcome = ('deflected' if kind == 'parry' else 'evaded') if success else 'failed'
            effects = (PracticeEffect(action.id, actor.id, skill, 10),)
    dependency = DefenseEffect(action.id, strike.id, kind, eligible, success)
    metadata = (() if not resolution_parameters else (('resolution_parameters',
        tuple(sorted(resolution_parameters.items())),),))
    return ActionProposal(action.id, actor.id, (attacker.id,), outcome, effects,
                          (dependency,), metadata)


def _combat(snapshot, action, rng, dependencies, *, pole_set_charge=False,
            pole_charge_speed=None, charge_intercepted=False):
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    weapon = snapshot.entity(action.instrument_id) if action.instrument_id else None
    if action.data.get('event_type') == 'stun':
        from types import SimpleNamespace
        region, motion = action.data.get('body_region'), action.data.get('motion')
        profile = actor.data.get('unarmed_profiles', {}).get(region, {}).get(
            'S' if motion == 'swing' else 'T')
        if profile is not None:
            weapon = SimpleNamespace(id=actor.id, category='weapon', hp=1,
                obj_type=region, data={'attacks': {'S': profile, 'T': profile},
                    'original_type': region, 'size': actor.data.get('size_code'),
                    'two_handed_design': False})
    elif (action.family == 'melee' and action.data['event_type'] == 'feint'
          and action.instrument_id is None):
        from types import SimpleNamespace
        region, motion = action.data.get('body_region'), action.data.get('feint_motion')
        profile = actor.data.get('unarmed_profiles', {}).get(region, {}).get(
            'S' if motion == 'swing' else 'T')
        if profile is not None:
            weapon = SimpleNamespace(id=actor.id, category='weapon', hp=1,
                obj_type=region, data={'attacks': {'S': profile, 'T': profile},
                    'original_type': region, 'size': actor.data.get('size_code'),
                    'two_handed_design': False})
    effects = []
    meta = []
    resolution_parameters = {}
    attempted = False
    outcome = None
    charge_extra_damage = 0
    pinned_controls = tuple(row for row in snapshot.grapple_controls
        if len(row) > 6 and row[6] in ('pin_top', 'pin_bottom'))
    if action.family == 'combat' and action.data['event_type'] == 'touch':
        distance = snapshot.distance(actor.id, target.id)
        resolution_parameters = {}
        object_target = target.category != 'being'
        parent_id = target.data.get('parent_container_id') if object_target else None
        protector = snapshot.entities.get(parent_id) if parent_id is not None else None
        if (object_target and parent_id is not None
                and (protector is None or protector.category != 'being')):
            return ActionProposal(action.id, actor.id, (target.id,),
                'unsupported_object', metadata=())
        if (object_target and target.data.get('is_magical') is True
                and protector is None):
            return ActionProposal(action.id, actor.id, (target.id,),
                'unsupported_object', metadata=())
        willing = (action.data.get('touch_willing') is True if not object_target
            else protector is None)
        if willing and _helpless(actor):
            return ActionProposal(action.id, actor.id, (target.id,), 'unable_to_act')
        if actor.position is None or target.position is None or distance is None:
            outcome = 'unplaced'
        else:
            from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
            try:
                reach = reference_arm_length_inches(
                    height_inches=actor.data.get('height'),
                    length_inches=actor.data.get('length')) * INCHES_TO_METERS
            except ValueError:
                outcome = 'unsupported_reach'
            if outcome is None:
                from arena_hex_map import layout_from_encounter_map
                layout = layout_from_encounter_map(snapshot.encounter_map)
                if layout is None:
                    if distance > reach: outcome = 'out_of_reach'
                else:
                    from action_calculations import melee_hex_occupancy_path_status
                    path = snapshot.physical_path(actor.id, target.id)
                    if object_target and actor.position == target.position:
                        # A coincident ground reference has no interior segment to
                        # obstruct. Optical sightlines still require distinct points.
                        from spatial.visibility import PhysicalPathResult
                        path = PhysicalPathResult(actor.position, target.position, (), ())
                    status, _ = melee_hex_occupancy_path_status(actor.position, target.position,
                        reach, path, layout)
                    if status != 'in_reach': outcome = status
            if outcome is None:
                if willing:
                    other_actions = tuple(row for row in snapshot.actions.values()
                        if row.id != action.id and row.lifecycle == 'pending'
                        and row.start <= snapshot.boundary <= row.nominal_end)
                    actor_busy = any(row.actor_id == actor.id for row in other_actions)
                    moving_ids = set(getattr(snapshot, 'moving_ids', ()))
                    actor_moving = actor.id in moving_ids or any(
                        row.actor_id == actor.id and row.family == 'run' for row in other_actions)
                    target_moving = (target.id in moving_ids or any(
                        row.actor_id == target.id and row.family == 'run' for row in other_actions)
                        or (object_target and math.sqrt(sum(v * v for v in
                            snapshot.motion_velocities_m_s.get(target.id, (0.0, 0.0, 0.0)))) > 1e-9))
                    check = actor_busy or actor_moving or target_moving
                    if not check:
                        outcome = 'touched'
                        resolution_parameters.update({
                            'touch_check_performed': False,
                            'touch_check_reason': 'willing_contact_without_action_or_motion',
                        })
                    else:
                        dice_count = 4 if actor_moving and target_moving else 3
                        dexterity = actor.data['abilities'].get('DEX', 10)
                        dice = tuple(rng.roll('1d6') for _ in range(dice_count))
                        total = sum(dice)
                        outcome = 'touched' if total <= dexterity else 'missed'
                        resolution_parameters.update({
                            'touch_check_performed': True,
                            'touch_check_kind': 'willing_contact_dexterity',
                            'touch_dice': ','.join(str(value) for value in dice),
                            'touch_total': total,
                            'touch_dexterity': dexterity,
                            'touch_comparison': 'total <= Dexterity',
                            'touch_succeeded': outcome == 'touched',
                        })
                else:
                    defender = protector if object_target else target
                    if defender is None or defender.category != 'being':
                        return ActionProposal(action.id, actor.id, (target.id,),
                            'unsupported_object', metadata=())
                    attack_roll = rng.roll('1d20')
                    priority = action.data.get('multiple_action_priority', 0) or 0
                    attack_strategy = actor.data['strategy']['attack']
                    defense_roll = rng.roll('1d20')
                    defense_strategy = defender.data['strategy']['defense']
                    attack_total = attack_roll + attack_strategy - priority
                    defense_total = defense_roll + defense_strategy
                    outcome = 'touched' if attack_total > defense_total else 'missed'
                    resolution_parameters.update({
                        'touch_check_performed': True,
                        'touch_check_kind': 'opposed_attack_and_defense',
                        'attacker_roll': attack_roll,
                        'attacker_strategy': attack_strategy,
                        'attacker_priority_penalty': priority,
                        'attacker_total': attack_total,
                        'defender_roll': defense_roll,
                        'defender_strategy': defense_strategy,
                        'defender_total': defense_total,
                        'touch_margin': attack_total - defense_total,
                        'touch_comparison': 'attacker total > defender total',
                        'touch_succeeded': outcome == 'touched',
                    })
        metadata = []
        if distance is not None:
            metadata.append(('distance', distance))
        if resolution_parameters:
            metadata.append(('resolution_parameters', tuple(sorted(
                resolution_parameters.items()))))
        return ActionProposal(action.id, actor.id, (target.id,), outcome,
            (), (), tuple(metadata))
    if action.family == 'melee':
        status, distance = snapshot.melee_status(action)
        meta.append(('distance', distance))
        if pole_set_charge and pole_charge_speed is not None:
            meta.append(('relative_charge_speed_yd_s', pole_charge_speed))
        if action.data.get('charge') is True and not charge_intercepted:
            actor_velocity = snapshot.motion_velocities_m_s.get(actor.id)
            target_velocity = snapshot.motion_velocities_m_s.get(target.id, (0.0, 0.0, 0.0))
            if actor_velocity is None:
                outcome = 'insufficient_charge_speed'
            else:
                relative_speed_yd_s = math.dist(actor_velocity, target_velocity) / 0.9144
                meta.append(('relative_charge_speed_yd_s', relative_speed_yd_s))
                if relative_speed_yd_s < 4.0:
                    outcome = 'insufficient_charge_speed'
                else:
                    charge_extra_damage = math.floor((relative_speed_yd_s - 4.0) / 2.0)
        if outcome is None and any(row[2] == actor.id for row in pinned_controls):
            outcome = 'unable_to_act'
        elif outcome is None and any(row[1] == actor.id and row[2] == target.id
                 for row in pinned_controls):
            outcome = 'grapple_restricted'
        elif outcome is None and (any(actor.id in (row[1], row[2]) for row in snapshot.grapple_controls)
                and not any({actor.id, target.id} == {row[1], row[2]}
                            for row in snapshot.grapple_controls)):
            outcome = 'grapple_restricted'
        elif outcome is None and (actor.hp <= 0 or actor.data['fatigue_level'] >= 5
                or actor.data['states'].get('subdual_unconscious', False)):
            outcome = 'unable_to_act'
        elif outcome is None and target.hp <= 0 and action.data['event_type'] != 'coup de grace':
            outcome = 'target_down'
        elif outcome is None and (
                (action.data.get('event_type') not in ('stun', 'feint')
                 and action.instrument_id not in actor.data['held']
                 and not (action.data.get('shield_bash') is True
                          and action.instrument_id in actor.data.get('shields', ())))
                or weapon is None or weapon.hp <= 0):
            outcome = 'weapon_unavailable'
        elif outcome is None and action.data.get('shield_bash') is True and (
                action.instrument_id not in actor.data.get('shields', ())
                or 'tower' in (weapon.data.get('original_type') or '').casefold()
                or actor.data.get('dominant_hand') not in ('left hand','right hand')):
            outcome = 'shield_unavailable'
        elif outcome is None and action.data.get('shield_bash') is True and (
                action.instrument_id not in actor.data.get('held', ())
                and action.instrument_id not in actor.data.get('attached_bucklers', ())):
            outcome = 'shield_unavailable'
        elif outcome is None and status != 'in_reach':
            outcome = status
        elif outcome is None and any(d.eligible and d.success and d.kind in ('parry', 'dodge') for d in dependencies):
            first = next(d for d in dependencies if d.eligible and d.success
                         and d.kind in ('parry', 'dodge'))
            outcome = 'parried' if first.kind == 'parry' else 'dodged'
            attempted = True
    if outcome is None:
        if weapon is None or weapon.category != 'weapon':
            outcome = 'weapon_unavailable'
        else:
            def hits(roll, dc):
                adjustment = 0
                target_defense = target.data.get('strategy', {}).get('defense', 0)
                if action.family == 'melee':
                    adjustment = actor.data['fatigue_adjustments'][actor.data['fatigue_level']]['ability_adjustment']
                    if adjustment is None:
                        return False
                    from arena_hex_map import layout_from_encounter_map
                    if layout_from_encounter_map(snapshot.encounter_map) is not None:
                        target_facing = target.data.get('hex_facing')
                        if target_facing is not None:
                            from hex_facing import vector_is_behind
                            source_position, target_position = actor.position, target.position
                            if vector_is_behind(target_facing,
                                (source_position.x - target_position.x,
                                 source_position.y - target_position.y,
                                 source_position.z - target_position.z)):
                                target_defense = 0
                parry_bonus = sum(2 for dependency in dependencies
                    if dependency.kind == 'parry' and dependency.eligible
                    and (dependency.success or snapshot.actions[dependency.source_action_id].data.get('prepared_defense') is not None))
                dodge_dependencies = [dependency for dependency in dependencies
                    if dependency.kind == 'dodge' and dependency.eligible
                    and snapshot.actions[dependency.source_action_id].data.get('prepared_defense') is not None]
                if dodge_dependencies:
                    dodge = snapshot.actions[dodge_dependencies[0].source_action_id].data['prepared_defense']
                    target_defense = (dodge['strategy']['defense']
                                      + (target.data['skills'].get('tumble', 0) or 0) // 4)
                block_penalty = 4 if any(dependency.kind == 'block'
                    and dependency.eligible and dependency.success
                    for dependency in dependencies) else 0
                yield_penalty = sum(1 for dependency in dependencies
                    if dependency.kind == 'yield' and dependency.eligible
                    and dependency.success)
                feint_bonus = 2 if action.data.get('feint_source_action_id') is not None else 0
                pin_bonus = 4 if any(row[2] == target.id for row in pinned_controls) else 0
                priority_penalty = action.data.get('multiple_action_priority', 0) or 0
                offhand_penalty = (3 if action.data.get('shield_bash') is True
                    and action.data.get('shield_hand') != actor.data.get('dominant_hand')
                    and not (actor.data.get('skills', {}).get('ambidexterity', 0) or 0) else 0)
                buckler_arms = actor.data.get('buckler_arms', ())
                if action.data.get('two_handed') is True:
                    weapon_hands = ('left', 'right')
                else:
                    weapon_hands = tuple(
                        hand.removesuffix(' hand') for hand, object_id
                        in actor.data.get('body_parts', {}).items()
                        if object_id == action.instrument_id
                        and hand in ('left hand', 'right hand'))
                buckler_penalty = (2 if action.data.get('shield_bash') is not True
                    and any(arm in weapon_hands for arm in buckler_arms) else 0)
                skill_bonus = ((actor.data['skills'].get('unarmed combat', 0) or 0)
                    if action.data.get('event_type') == 'stun'
                    or (action.data.get('event_type') == 'feint'
                        and action.instrument_id is None) else
                    actor.data['weapon_skills'].get(weapon.obj_type, 0))
                armor_check_penalty = (actor.data.get('armor_check_penalty', 0)
                    if action.data.get('event_type') == 'stun' else 0)
                action_attack_strategy = action.data['strategy']['attack']
                # Combat/weapon skill ranks already contributed to the
                # Strategy pool when the Action was declared.  R78's Attack
                # Roll procedure forbids adding them again here.
                attack_total = (action_attack_strategy - priority_penalty - offhand_penalty
                    - armor_check_penalty
                    - buckler_penalty
                    + feint_bonus + pin_bonus
                    + (2 if action.data.get('charge') is True and not charge_intercepted else 0)
                    + (2 if pole_set_charge else 0))
                defense_total = target_defense + parry_bonus
                roll_total = roll - block_penalty - yield_penalty
                effective_dc = dc - adjustment
                final_attack_roll = roll_total + attack_total
                resolution_parameters.update({
                    'base_attack_dc': dc,
                    'circumstantial_attack_dc_adjustment': -adjustment,
                    'effective_attack_dc': effective_dc,
                    'attack_roll_after_block_and_yield': roll_total,
                    'attacker_skill_rank': skill_bonus,
                    'attack_strategy': action_attack_strategy,
                    'attack_effective_total': attack_total,
                    'final_modified_attack_roll': final_attack_roll,
                    'multiple_action_priority_penalty': priority_penalty,
                    'offhand_penalty': offhand_penalty,
                    'armor_check_penalty': armor_check_penalty,
                    'buckler_penalty': buckler_penalty,
                    'feint_bonus': feint_bonus, 'pin_bonus': pin_bonus,
                    'charge_bonus': (2 if action.data.get('charge') is True
                        and not charge_intercepted else 0),
                    'pole_set_charge_bonus': 2 if pole_set_charge else 0,
                    'defender_base_strategy': target.data.get('strategy', {}).get('defense', 0),
                    'parry_bonus': parry_bonus,
                    'defender_effective_total': defense_total,
                    'fatigue_ability_adjustment': adjustment,
                    'effective_difficulty': effective_dc,
                    'attack_roll_succeeds': (final_attack_roll - defense_total >= effective_dc),
                    'attack_defense_margin': (roll_total + attack_total
                        - defense_total - effective_dc),
                })
                return attack_hits(roll_total, attack_total, defense_total,
                    effective_dc)
            if action.family == 'melee' and action.data['event_type'] == 'feint':
                skill = ((actor.data['skills'].get('unarmed combat', 0) or 0)
                    if action.instrument_id is None else
                    (actor.data['weapon_skills'].get(weapon.obj_type, 0) or 0))
                if skill <= (0 if action.instrument_id is None else 1):
                    outcome = 'weapon_unavailable'
                    resolution_parameters.update({
                        'feint_check_performed': False,
                        'feint_skill_rank': skill,
                        'feint_skill_requirement': (0 if action.instrument_id is None else 2),
                    })
                else:
                    adjustment = actor.data['fatigue_adjustments'][actor.data['fatigue_level']]['ability_adjustment']
                    roll = rng.roll('1d20')
                    succeeded = adjustment is not None and hits(roll, snapshot.attack_dc)
                    outcome = 'success' if succeeded else 'failure'
                    resolution_parameters.update({
                        'feint_check_performed': True,
                        'feint_skill_rank': skill,
                        'feint_fatigue_ability_adjustment': adjustment,
                        'feint_roll': roll,
                        'feint_success': succeeded,
                    })
                if resolution_parameters:
                    meta.append(('resolution_parameters', tuple(sorted(
                        resolution_parameters.items()))))
                return ActionProposal(action.id, actor.id, (target.id,), outcome,
                                      (), tuple(dependencies), tuple(meta))
            def save(being, dc):
                roll = rng.roll('1d20')
                modifier = saving_throw_experience_modifier(
                    experience_level(being.data['experience']))
                success = saving_throw(roll, dc, modifier)
                index = 1 + resolution_parameters.get('saving_throw_count', 0)
                resolution_parameters['saving_throw_count'] = index
                prefix = f'saving_throw_{index}_'
                resolution_parameters[prefix + 'subject'] = (
                    'defender' if being.id == target.id else
                    'attacker' if being.id == actor.id else 'other Being')
                resolution_parameters[prefix + 'roll'] = roll
                resolution_parameters[prefix + 'difficulty'] = dc
                resolution_parameters[prefix + 'experience_modifier'] = modifier
                resolution_parameters[prefix + 'success'] = success
                return success
            coup_de_grace = (action.family == 'melee'
                             and action.data['event_type'] == 'coup de grace')
            attack_roll = [None]
            if coup_de_grace:
                if not _helpless(target):
                    return ActionProposal(action.id, actor.id, (target.id,),
                        'ineligible_target', (), tuple(dependencies), (('distance', distance),))
                outcome = 'critical'
                resolution_parameters.update({
                    'automatic_critical': True,
                    'attack_roll_required': False,
                    'target_helpless_at_snapshot': True,
                })
            else:
                def combat_roll(dice):
                    value = rng.roll(dice)
                    if attack_roll[0] is None and dice == '1d20':
                        attack_roll[0] = value
                    return value
                outcome = hit_outcome(snapshot.attack_dc, combat_roll, hits,
                    lambda dc: save(target, dc), lambda dc: save(actor, dc))
            stun_success = False
            if action.data.get('event_type') == 'stun' and outcome in ('normal','critical','fatal'):
                raw = attack_roll[0]
                category = target.data.get('stun_category')
                trained = actor.data.get('stun_categories', {}).get(category, 0) if category else 0
                threat = raw is not None and raw >= 20 - ((trained or 0) // 2)
                immune = (target.data.get('immunities', {}).get('critical hits') is True
                          or target.data.get('immunities', {}).get('critical') is True)
                eligible = snapshot.attack_dc <= 20 and not immune
                if outcome != 'fatal' and threat and eligible:
                    stun_save = saving_throw(rng.roll('1d20'), 20,
                        saving_throw_experience_modifier(experience_level(target.data['experience'])))
                    stun_success = not stun_save
                stun_confirmed_critical = outcome == 'critical'
                if outcome != 'fatal':
                    if stun_success:
                        duration = sum(rng.roll('1d6') for _ in range(
                            actor.data['skills'].get('stun', 0) or 0))
                        effects.append(StunEffect(action.id, target.id, duration))
                        outcome = 'stunned_critical' if stun_confirmed_critical else 'stunned'
                    else:
                        # A failed Stun attack deals half ordinary damage even
                        # when the attack's critical confirmation succeeded.
                        outcome = 'stun_failed'
            attempted = True
            redirected_pin = next((row for row in pinned_controls
                if row[2] == target.id and row[1] != actor.id
                and outcome == 'miss' and attack_roll[0] is not None
                and attack_roll[0] <= (2 if row[6] == 'pin_top' else 1)), None)
            if redirected_pin is not None:
                outcome = 'normal'
            recipient = (actor if outcome == 'hit self' else
                         snapshot.entity(redirected_pin[1]) if redirected_pin else target)
            if outcome == 'fatal':
                effects.append(FatalEffect(action.id, target.id))
            motion = action.data.get('motion', action.data['event_type'])
            attack_profile = weapon.data['attacks']['S' if motion == 'swing' else 'T']
            potential = attack_profile['d']
            penetration = attack_profile['p']
            def shield(damage):
                if action.data.get('event_type') == 'stun' and outcome == 'stun_failed':
                    damage //= 2
                blocks = [d for d in dependencies if d.kind == 'block'
                          and d.eligible and d.success]
                sid = (snapshot.actions[blocks[0].source_action_id].instrument_id
                       if blocks else None)
                shields = tuple(recipient.data.get('shields', ()))
                def assigned_shield():
                    selected = next((row[2] for row in snapshot.shield_allocations
                        if type(row) is tuple and len(row) in (4, 6)
                        and row[0] == snapshot.boundary and row[1] == recipient.id
                        and any(item[0] == action.id for item in _shield_allocation_entries(row))), None)
                    if selected is not None:
                        return selected
                    return next((row.instrument_id for row in snapshot.actions.values()
                        if row.boundary == snapshot.boundary and row.lifecycle == 'pending'
                        and row.family == 'defense' and row.data.get('kind') == 'block'
                        and row.data.get('target_action_id') == action.id), None)
                if not blocks and shields:
                    simultaneous = tuple(row for row in snapshot.actions.values()
                        if row.boundary == snapshot.boundary and row.lifecycle == 'pending'
                        and row.family in ('melee', 'combat')
                        and row.data.get('event_type') in ('swing', 'thrust', 'stun', 'subdue')
                        and row.target_id == recipient.id and row.actor_id != recipient.id
                        and ('reach' not in row.data
                             or snapshot.melee_status(row)[0] == 'in_reach'))
                    allocated_shield = assigned_shield()
                    has_allocation = any(type(row) is tuple and len(row) in (4, 6)
                        and row[0] == snapshot.boundary and row[1] == recipient.id
                        for row in snapshot.shield_allocations)
                    if (len(shields) > 1 or has_allocation or
                            (shields and len(simultaneous) >
                             int(snapshot.entity(shields[0]).data['size']))):
                        # A multi-shield bearer must choose the Object identity
                        # for each protected attack. The adopted rule provides
                        # no default priority or stacked fallback.
                        sid = allocated_shield
                        if sid is None:
                            return damage
                    else:
                        sid = rng.choose_shield(shields)
                if sid is None:
                    return damage
                item = snapshot.entity(sid)
                source_weapon = snapshot.entities.get(action.instrument_id)
                blocked = bool(blocks)
                block_action = snapshot.actions[blocks[0].source_action_id] if blocked else None
                points = ((block_action.data.get('shield_size_points', 0),
                           block_action.data.get('shield_timing_points', 0))
                    if block_action is not None else
                    next(((size_points, timing_points)
                        for row in snapshot.shield_allocations
                        if type(row) is tuple and len(row) in (4, 6)
                        and row[0] == snapshot.boundary and row[1] == recipient.id
                        for identity, size_points, timing_points in _shield_allocation_entries(row)
                        if identity == action.id), (0, 0)))
                effective_size = max(1, int(item.data['size']) - points[0])
                shield_size = effective_size + (1 if blocked else 0)
                intercepted, through = shield_impact(damage, shield_size, rng.roll('1d10+0'))
                if intercepted and blocked:
                    through = max(0, damage - shield_size - 2)
                effects.append(ProtectionEffect(action.id, sid, 'shield', damage, through, intercepted))
                if intercepted:
                    # ES-003 selects the Shields section: shield durability
                    # loses only ordinary incoming damage in excess of the
                    # shield's actual size. Block's temporary stopping bonus
                    # does not redefine the Shield table size for durability.
                    shield_hp_loss = max(0, damage - effective_size)
                    if shield_hp_loss and _magic_weapon_can_damage_shield(item, source_weapon):
                        effects.append(DamageEffect(action.id, sid, shield_hp_loss, 'shield'))
                return through
            def armor(damage):
                aid = recipient.data.get('armor_id')
                if aid is None:
                    return damage
                item = snapshot.entity(aid)
                if item.category != 'armor':
                    raise EvaluationIntegrityError('armor identity is not armor')
                from action_calculations import (armor_penetration_comparison,
                    armor_penetration_selection_reason)
                dealt, through = armor_impact(damage, item.data['defenses'], penetration)
                selected_penetration, selected_hardness, selected_stopping = \
                    armor_penetration_profile(item.data['defenses'], penetration,
                                              incoming_damage=damage)
                comparison = armor_penetration_comparison(
                    item.data['defenses'], penetration, damage)
                resolution_parameters.update({
                    'armor_selected_penetration': selected_penetration,
                    'armor_selected_hardness': selected_hardness,
                    'armor_selected_stopping_power': selected_stopping,
                    'armor_penetration_comparison': '; '.join(
                        f"{kind}: wearer={wearer}, armor={armor}, "
                        f"hardness={hardness}, stopping={stopping}, {status}"
                        for kind, hardness, stopping, wearer, armor, status
                        in comparison),
                    'armor_penetration_selection_reason':
                        armor_penetration_selection_reason(comparison),
                })
                effects.extend((ProtectionEffect(action.id, aid, 'armor', damage, through, True),
                                DamageEffect(action.id, aid, dealt, 'armor')))
                return through
            damage_outcome = ('critical' if action.data.get('event_type') == 'stun'
                and outcome == 'stunned_critical' else
                'normal' if outcome in ('stunned','stun_failed') else outcome)
            def body(ordinary, critical):
                effects.append(DamageEffect(action.id, recipient.id, ordinary, 'body'))
                if damage_outcome == 'critical':
                    effects.append(DamageEffect(action.id, recipient.id, critical, 'critical_bypass'))
            if pole_charge_speed is not None:
                pole_extra_damage = math.floor((pole_charge_speed - 4.0) / 2.0)
            else:
                pole_extra_damage = 0
            damage_multiplier = (1.5 if action.family == 'melee'
                and action.data.get('two_handed') is True
                and ('DTSMLHGC'.index(weapon.data.get('size'))
                     <= 'DTSMLHGC'.index(actor.data.get('size_code')))
                and weapon.data.get('two_handed_design') is not True else 1.0)
            ordinary_dice = 2 if pole_set_charge else 1
            extra_added = (action.data['strategy']['extra_damage']
                + (0 if charge_intercepted else charge_extra_damage)
                + pole_extra_damage)
            resolution_parameters.update({
                'weapon_damage_die_sides': potential,
                'weapon_damage_penetration': penetration,
                'extra_damage_added': extra_added,
                'ordinary_damage_dice': ordinary_dice,
                'weapon_damage_multiplier': damage_multiplier,
                'critical_damage_uses_second_die': outcome == 'critical',
                'damage_recipient_is_declared_target': recipient.id == target.id,
            })
            damage_path(damage_outcome,
                potential,
                extra_added,
                rng.roll, shield, armor, body,
                damage_dice=ordinary_dice,
                weapon_damage_multiplier=damage_multiplier)
            if action.data.get('event_type') == 'subdue' and outcome in ('normal','critical'):
                body_amount = sum(effect.amount for effect in effects
                    if type(effect) is DamageEffect and effect.target_id == recipient.id
                    and effect.component in ('body','critical_bypass'))
                effects.append(SubdualEffect(action.id, recipient.id, int(body_amount)))
                effects[:] = [DamageEffect(effect.source_action_id, effect.target_id,
                    body_amount // 2 if effect.component == 'body' else 0,
                    effect.component) if type(effect) is DamageEffect
                    and effect.target_id == recipient.id and effect.component in ('body','critical_bypass') else effect
                    for effect in effects]
                final_layer = ('armor' if recipient.data.get('armor_id') is not None else
                    'shield' if recipient.data.get('shields', ()) else None)
                if final_layer is not None:
                    last = next((i for i in range(len(effects)-1,-1,-1)
                        if type(effects[i]) is ProtectionEffect and effects[i].layer == final_layer), None)
                    if last is not None:
                        row = effects[last]
                        effects[last] = ProtectionEffect(row.source_action_id, row.target_id,
                            row.layer, row.incoming, body_amount // 2, row.intercepted)
            if coup_de_grace:
                damage_dealt = sum(effect.amount for effect in effects
                    if type(effect) is DamageEffect and effect.target_id == target.id
                    and effect.component in ('body', 'critical_bypass'))
                if target.hp - damage_dealt > -10:
                    saved = save(target, 10 + damage_dealt)
                    resolution_parameters['coup_damage_dealt'] = damage_dealt
                    resolution_parameters['coup_fortitude_success'] = saved
                    if not saved:
                        outcome = 'fatal'
                        effects.append(FatalEffect(action.id, target.id))
            hp_damage = sum(effect.amount for effect in effects
                if type(effect) is DamageEffect and effect.target_id == recipient.id
                and effect.component in ('body','critical_bypass'))
            if hp_damage > 0 and recipient.hp > 0:
                for grip in snapshot.physical_grips:
                    if grip[1] != recipient.id:
                        continue
                    probability = min(1.0, hp_damage / recipient.hp)
                    purpose = f'grip_release:{grip[0]}:{hp_damage}/{recipient.hp}'
                    if rng.roll_probability(probability,purpose):
                        effects.append(GrappleStateEffect(action.id,grip[2],grip[1],
                            grip[0],'grip','release',grip[3],None))
    if outcome in ('parried','dodged'):
        if attempted and action.family == 'melee' and action.data.get('event_type') != 'stun':
            effects.append(PracticeEffect(action.id, actor.id, weapon.data['original_type'], 10))
        affected = tuple(dict.fromkeys((target.id,) + tuple(
            effect.target_id for effect in effects if hasattr(effect, 'target_id'))))
        return ActionProposal(action.id, actor.id, affected, outcome, tuple(effects),
                              tuple(dependencies), tuple(meta))
    if resolution_parameters:
        meta.append(('resolution_parameters', tuple(sorted(
            resolution_parameters.items()))))
    if attempted and action.family == 'melee' and action.data.get('event_type') != 'stun':
        effects.append(PracticeEffect(action.id, actor.id, weapon.data['original_type'], 10))
    affected = tuple(dict.fromkeys((target.id,) + tuple(e.target_id for e in effects if hasattr(e, 'target_id'))))
    return ActionProposal(action.id, actor.id, affected, outcome, tuple(effects), tuple(dependencies), tuple(meta))


_GRAPPLE_SIZE_ORDER = ('diminutive', 'tiny', 'small', 'medium', 'large',
                      'huge', 'gargantuan', 'colossal')


def _effective_grapple_size(being):
    category = being.data.get('size_category')
    if category not in _GRAPPLE_SIZE_ORDER:
        return None
    return 2 ** (_GRAPPLE_SIZE_ORDER.index(category) - 1)


def _grapple_attackers(snapshot, target_id):
    return ({row[1] for row in snapshot.physical_grips if row[2] == target_id}
            | {row[1] for row in snapshot.grapple_controls if row[2] == target_id})


def _grapple_capacity_and_bonus(snapshot, actor, target):
    """Return adopted multi-attacker capacity and bonus from this frozen frame."""
    other_ids = _grapple_attackers(snapshot, target.id) - {actor.id}
    declared_ids = {row.actor_id for row in snapshot.actions.values()
                    if row.actor_id != actor.id and row.target_id == target.id
                    and row.boundary == snapshot.boundary
                    and row.data.get('event_type') in ('grab', 'hold', 'grapple')}
    if not other_ids and not declared_ids:
        return True, 0
    target_size = _effective_grapple_size(target)
    capacity_ids = other_ids | declared_ids | {actor.id}
    attacker_sizes = [_effective_grapple_size(snapshot.entity(identity))
                      for identity in capacity_ids]
    if target_size is None or any(size is None for size in attacker_sizes):
        return False, 0
    total = sum(attacker_sizes)
    if total > 4 * target_size:
        return False, 0
    # Revision 34: independent opposed checks, with +2 times the effective
    # sizes of other existing attackers divided by the target's effective size.
    bonus = 2 * sum(_effective_grapple_size(snapshot.entity(identity))
                    for identity in other_ids) / target_size
    return True, bonus


def _grapple_roll(rng, being, *, escape=False, strength_only=False, bonus=0):
    skills = being.data.get('skills', {})
    skill_modifier = 0
    if strength_only:
        score = being.data['abilities'].get('STR', 10)
        modifier = (score - 10) // 2
    else:
        abilities = being.data['abilities']
        modifier = max((abilities.get('STR', 10) - 10) // 2,
                       (abilities.get('DEX', 10) - 10) // 2)
        improved = next((value for name, value in skills.items()
                         if name.casefold() == 'improved grapple'), 0) or 0
        modifier += improved
        skill_modifier += improved
        if escape:
            escape_rank = next((value for name, value in skills.items()
                                if name.casefold() == 'escape artist'), 0) or 0
            modifier += escape_rank
            skill_modifier += escape_rank
    armor_penalty = being.data.get('armor_check_penalty', 0) or 0
    modifier -= armor_penalty
    dice = tuple(rng.roll('1d6') for _ in range(3))
    total = sum(dice) + modifier + bonus
    if hasattr(rng, 'record_calculation'):
        ability_modifier = modifier + armor_penalty - skill_modifier
        rng.record_calculation(being.id, dice=dice,
            ability=ability_modifier, skill=skill_modifier,
            situational=bonus - armor_penalty,
            total=total, label=('Strength contest' if strength_only
                else 'Grapple contest'))
    return total


def _attach_contest_calculation(proposal, action, rng):
    """Bind already-used contest operands to the immutable Action receipt."""
    rows = getattr(rng, 'calculation_rows', {}).get(action.id, ())
    if not rows:
        return proposal
    values = dict(next((pair[1] for pair in proposal.metadata
                        if pair[0] == 'resolution_parameters'), ()))
    for index, row in enumerate(rows, 1):
        subject = ('actor' if row['subject_id'] == action.actor_id else
                   'target' if row['subject_id'] == action.target_id else 'other')
        prefix = f'contest_{index}_'
        values.update({
            prefix + 'label': row['label'],
            prefix + 'subject': subject,
            prefix + 'dice_values': ','.join(str(value) for value in row['dice']),
            prefix + 'ability_modifier': row['ability'],
            prefix + 'skill_modifier': row['skill'],
            prefix + 'situational_modifier': row['situational'],
            prefix + 'total': row['total'],
        })
    metadata = tuple(pair for pair in proposal.metadata
                     if pair[0] != 'resolution_parameters')
    metadata += (('resolution_parameters', tuple(sorted(values.items()))),)
    return replace(proposal, metadata=metadata)


def _represented_extra_legs(being):
    """Apply the adopted +2 stability modifier from explicit named leg slots."""
    parts = being.data.get('body_parts')
    if type(parts) not in (dict, MappingProxyType):
        return 0
    count = sum(1 for name in parts
                if type(name) is str and name.casefold().strip().endswith(' leg'))
    return 2 if count > 2 else 0


def _bull_rush_momentum_effect(snapshot, action):
    """Build a momentum-conserving axial collision for the moving Rush group."""
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    if actor.position is None or target.position is None:
        return None
    delta = (target.position.x-actor.position.x,
             target.position.y-actor.position.y,
             target.position.z-actor.position.z)
    distance = math.sqrt(sum(value*value for value in delta))
    if distance <= 0:
        return None
    axis = tuple(value/distance for value in delta)
    action_data=getattr(action,'data',{})
    coupling = (actor.data.get('tags', {}).get('universe.native_bull_rush_coupling', {})
        if action_data.get('bull_rush_continuation') is True else {})
    prior = coupling.get('participant_ids', ()) if type(coupling) in (dict, MappingProxyType) else ()
    if (type(prior) is not tuple or any(type(identity) is not str for identity in prior)
            or len(set(prior)) != len(prior) or actor.id not in prior
            or target.id in prior):
        prior = (actor.id,)
    elif not prior:
        prior = (actor.id,)
    existing = tuple(snapshot.entity(identity) for identity in prior)
    masses = tuple(member.data.get('moving_mass_kg') for member in existing)
    if any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
           for value in masses + (target.data.get('moving_mass_kg'),)):
        return None
    new_mass = target.data.get('moving_mass_kg')
    va = snapshot.motion_velocities_m_s.get(actor.id, (0.0, 0.0, 0.0))
    vb = snapshot.motion_velocities_m_s.get(target.id, (0.0, 0.0, 0.0))
    old_velocities = tuple(snapshot.motion_velocities_m_s.get(member.id, (0.0, 0.0, 0.0))
                           for member in existing)
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for vector in old_velocities + (tuple(va), tuple(vb)) for value in vector):
        return None
    ua = sum(a*b for a,b in zip(va, axis))
    ub = sum(a*b for a,b in zip(vb, axis))
    total_mass = sum(masses)
    momentum = sum(mass * sum(v * d for v, d in zip(velocity, axis))
                   for mass, velocity in zip(masses, old_velocities))
    common = (momentum + new_mass*ub)/(total_mass+new_mass)
    new_a = tuple(v + direction*(common-ua) for v,direction in zip(va,axis))
    new_b = tuple(v + direction*(common-ub) for v,direction in zip(vb,axis))
    return BullRushMotionEffect(action.id, actor.id, target.id, axis,
        float(total_mass),
        float(new_mass), common, new_a, new_b)


def _charge_overrun_destination(snapshot, action):
    """Resolve only an unambiguous, open one-hex adopted Charge-Overrun landing."""
    from arena_hex_map import HexAddress, layout_from_encounter_map
    from hex_facing import facing_vector
    layout = layout_from_encounter_map(snapshot.encounter_map)
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    if (layout is None or actor.position is None or target.position is None
            or target.id in snapshot.moving_ids):
        return None
    source = layout.cell_at_position(target.position)
    facing = actor.data.get('hex_facing')
    if source is None or type(facing) is not int:
        return None
    fx, fy = facing_vector(facing)
    center = layout.center_position(source, z=target.position.z)
    candidates = []
    for address in layout.neighbors(source):
        if not layout.contains(address):
            continue
        position = layout.center_position(address, z=target.position.z)
        dx, dy = position.x-center.x, position.y-center.y
        candidates.append((dx*fx+dy*fy, address, position))
    if not candidates:
        return None
    candidates.sort(key=lambda row: (-row[0], row[1].column, row[1].row))
    if (len(candidates) > 1
            and math.isclose(candidates[0][0], candidates[1][0], rel_tol=0, abs_tol=1e-10)):
        return None
    if candidates[0][0] <= 0:
        return None
    _, destination_cell, destination = candidates[0]
    for identity in snapshot.participant_ids:
        if identity in (actor.id, target.id):
            continue
        entity = snapshot.entity(identity)
        if entity.position is not None and layout.cell_at_position(entity.position) == destination_cell:
            return None
    from spatial.visibility import trace_physical_path
    path = trace_physical_path(target.position, destination,
        ((identity, snapshot.entity(identity)) for identity in snapshot.participant_ids
         if identity != target.id and snapshot.entity(identity).position is not None
         and snapshot.entity(identity).geometry is not None
         and snapshot.entity(identity).data.get('parent_container_id') is None),
        exclude_ids=(target.id,))
    if path.intersections or path.unmodeled_entity_ids:
        return None
    # R63 keeps the authoritative destination at the full precision produced
    # by the spatial calculation; rounding here would change occupancy state.
    return destination.as_tuple()


def _grappling(snapshot, action, rng, dependencies=()):
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    event_type = action.data['event_type']
    priority_penalty = action.data.get('multiple_action_priority', 0) or 0
    effects = []
    if event_type == 'regrip object':
        source = action.data.get('holder_hand')
        destination = action.data.get('grab_hand')
        if (actor.hp <= 0 or target.category not in ('object', 'weapon', 'armor')
                or action.nominal_end-action.start != 1
                or source not in ('left hand', 'right hand')
                or destination not in ('left hand', 'right hand') or source == destination
                or actor.data.get('body_parts', {}).get(source) != target.id
                or target.id not in actor.data.get('held', ())
                or target.data.get('parent_container_id') != actor.id
                or destination not in actor.data.get('free_hands', ())):
            return ActionProposal(action.id, actor.id, (target.id,), 'hand_unavailable')
        effects.append(ObjectGripEffect(action.id, target.id, actor.id, actor.id,
            action.id, 'regrip', destination, source))
        return ActionProposal(action.id, actor.id, (target.id,),
                              'success', tuple(effects))
    if event_type == 'grab object' and action.data.get('pull_object_anchor') is True:
        hand = action.data.get('grab_hand')
        grip_location = action.data.get('grip_location_m')
        if (actor.hp <= 0 or actor.data.get('fatigue_level', 0) >= 5
                or action.nominal_end-action.start != 1
                or target.category not in ('object', 'weapon', 'armor')
                or target.data.get('parent_container_id') is not None
                or target.data.get('tags', {}).get('fixed') is True
                or target.position is None or actor.position is None
                or hand not in actor.data.get('free_hands', ())):
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        if target.data.get('tags', {}).get('rope_tensile_strength_n') is not None:
            if (type(grip_location) not in (int, float)
                    or not math.isfinite(grip_location)
                    or not 0 <= grip_location <= target.data.get('length_m', 0) + .001):
                return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        if any(row[0] == target.id and row[2] == actor.id and row[3] == hand
               for row in snapshot.pull_object_grips):
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        from melee_combat import reference_arm_length_inches
        try:
            reach = reference_arm_length_inches(
                height_inches=actor.data.get('height'),
                length_inches=actor.data.get('length'),
                size_category=actor.data.get('size_category')) * 0.0254
        except ValueError:
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        from arena_hex_map import layout_from_encounter_map
        layout = layout_from_encounter_map(snapshot.encounter_map)
        if layout is None:
            status, _ = melee_path_status(
                math.dist(actor.position.as_tuple(), target.position.as_tuple()),
                reach, snapshot.physical_path(actor.id, target.id))
        else:
            from action_calculations import melee_hex_occupancy_path_status
            status, _ = melee_hex_occupancy_path_status(actor.position,
                target.position, reach, snapshot.physical_path(actor.id, target.id),
                layout)
        if status != 'in_reach':
            return ActionProposal(action.id, actor.id, (target.id,), status)
        target_size_code = {
            'diminutive': 'D', 'tiny': 'T', 'small': 'S', 'medium': 'M',
            'large': 'L', 'huge': 'H', 'gargantuan': 'G', 'colossal': 'C',
        }.get(target.data.get('size_category'),
             target.data.get('size_category'))
        size_mod = {'D': 12, 'T': 8, 'S': 4, 'M': 0,
                    'L': -4, 'H': -8, 'G': -12, 'C': -16}.get(target_size_code)
        if size_mod is None:
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        if not attack_hits(rng.roll('1d20'),
                actor.data['strategy']['attack'] - priority_penalty,
                0, snapshot.difficulty + 5 + size_mod):
            return ActionProposal(action.id, actor.id, (target.id,), 'failed')
        effect = ObjectGripEffect(action.id, target.id, actor.id, actor.id,
            action.id, 'anchor', hand, hand, grip_location)
        return ActionProposal(action.id, actor.id, (target.id,), 'success',
                              (effect,))
    if event_type in ('grab object','wrest'):
        holder=snapshot.entity(action.data['holder_id'])
        if actor.hp<=0 or actor.data['fatigue_level']>=5 or holder.hp<=0:
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        hand=action.data.get('grab_hand');holder_hand=action.data.get('holder_hand')
        if (target.category!='weapon' or target.data.get('parent_container_id')!=holder.id
                or target.id not in holder.data.get('held',())
                or holder.data.get('body_parts',{}).get(holder_hand)!=target.id):
            return ActionProposal(action.id,actor.id,(target.id,),'not_held')
        if event_type=='grab object' and hand not in actor.data.get('free_hands',()):
            return ActionProposal(action.id,actor.id,(target.id,),'hand_unavailable')
        if actor.position is None or holder.position is None:
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        from melee_combat import reference_arm_length_inches
        try:
            reach=reference_arm_length_inches(height_inches=actor.data.get('height'),
                length_inches=actor.data.get('length'),size_category=actor.data.get('size_category'))*0.0254
        except ValueError:
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        path=snapshot.physical_path(actor.id,holder.id)
        from arena_hex_map import layout_from_encounter_map
        layout=layout_from_encounter_map(snapshot.encounter_map)
        if layout is None:
            status,_=melee_path_status(math.dist(actor.position.as_tuple(),holder.position.as_tuple()),reach,path)
        else:
            from action_calculations import melee_hex_occupancy_path_status
            status,_=melee_hex_occupancy_path_status(actor.position,holder.position,reach,path,layout)
        if status!='in_reach':return ActionProposal(action.id,actor.id,(target.id,),status)
        competing=[row for row in snapshot.actions.values() if row.lifecycle=='pending'
            and row.boundary==action.boundary and row.target_id==target.id
            and row.id!=action.id and row.data.get('event_type') in ('grab object','wrest')]
        if any(row.data.get('event_type')!=event_type for row in competing):
            return ActionProposal(action.id,actor.id,(target.id,),'contested')
        losing=[row for row in snapshot.actions.values() if row.lifecycle=='pending'
            and row.boundary==action.boundary and row.data.get('event_type')=='disarm'
            and row.data.get('disarm_weapon_id')==target.id]
        holder_use=[row for row in snapshot.actions.values() if row.lifecycle=='pending'
            and row.boundary==action.boundary and row.id!=action.id
            and row.actor_id==holder.id and row.instrument_id==target.id]
        if losing or holder_use:
            return ActionProposal(action.id,actor.id,(target.id,),'custody_conflict')
        existing=next((row for row in snapshot.object_grips
                       if row[0]==target.id and row[2]==actor.id),None)
        if event_type=='grab object':
            if existing is not None:
                return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
            size_mod={'D':4,'T':2,'S':1,'M':0,'L':-1,'H':-2,'G':-4,'C':-8}.get(target.data.get('size'))
            if size_mod is None:
                return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
            roll=rng.roll('1d20')
            success=attack_hits(roll,actor.data['strategy']['attack']-priority_penalty,
                holder.data['strategy']['defense'],snapshot.difficulty+5+size_mod)
            if not success:
                return ActionProposal(action.id,actor.id,(target.id,),'failed')
            effects.append(ObjectGripEffect(action.id,target.id,actor.id,holder.id,
                action.id,'establish',hand,holder_hand))
            return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
        grip_id=action.data.get('object_grip_id')
        if (existing is None or existing[2]!=actor.id
                or existing[3]!=holder.id or existing[4]!=hand or existing[5]!=holder_hand
                or existing[1]!=grip_id):
            return ActionProposal(action.id,actor.id,(target.id,),'grip_lost')
        actor_total=(sum(rng.roll('1d6') for _ in range(3))
                     +(actor.data['abilities'].get('STR',10)-10)//2-priority_penalty)
        holder_total=sum(rng.roll('1d6') for _ in range(3))+(holder.data['abilities'].get('STR',10)-10)//2
        if actor_total<=holder_total:
            return ActionProposal(action.id,actor.id,(target.id,),'failed')
        effects.append(ObjectGripEffect(action.id,target.id,actor.id,holder.id,
            grip_id,'transfer',hand,holder_hand))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if (event_type == 'release grip'
            and target.category in ('object', 'weapon', 'armor')):
        grip = next((row for row in snapshot.pull_object_grips
                     if row[0] == target.id and row[1] == action.data.get('grip_id')
                     and row[2] == actor.id), None)
        if grip is None:
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        effect = ObjectGripEffect(action.id, target.id, actor.id, actor.id,
            grip[1], 'release', grip[3], grip[3], grip[4])
        return ActionProposal(action.id, actor.id, (target.id,), 'success',
                              (effect,))
    if event_type in ('grab', 'hold', 'break hold', 'release grip', 'grapple','takedown','reverse','pin','trip','bull rush','overrun'):
        distance = snapshot.distance(actor.id, target.id)
        if actor.position is None or target.position is None or distance is None:
            return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
        layout = None
        from arena_hex_map import layout_from_encounter_map
        layout = layout_from_encounter_map(snapshot.encounter_map)
        if layout is not None:
            from action_calculations import melee_hex_occupancy_path_status
            status, _ = melee_hex_occupancy_path_status(actor.position,target.position,
                .9144,snapshot.physical_path(actor.id,target.id),layout)
        else:
            status = 'in_reach' if distance <= .9144 else 'out_of_reach'
        if status != 'in_reach':
            return ActionProposal(action.id, actor.id, (target.id,), status)
    if event_type == 'overrun':
        if (actor.data.get('posture') != 'standing'
                or target.data.get('posture') != 'standing'):
            return ActionProposal(action.id, actor.id, (target.id,), 'wrong_position')
        from arena_hex_map import layout_from_encounter_map
        layout = layout_from_encounter_map(snapshot.encounter_map)
        if layout is not None:
            if (layout.cell_at_position(actor.position) is None
                    or layout.cell_at_position(target.position) is None
                    or distance > .9144):
                return ActionProposal(action.id, actor.id, (target.id,), 'wrong_position')
        elif math.dist(actor.position.as_tuple(), target.position.as_tuple()) > .9144:
            return ActionProposal(action.id, actor.id, (target.id,), 'out_of_reach')
        from hex_facing import FacingSector, classify_vector
        facing = actor.data.get('hex_facing')
        if (facing is None or classify_vector(facing,
                (target.position.x-actor.position.x,target.position.y-actor.position.y,
                 target.position.z-actor.position.z)) is not FacingSector.FRONT):
            return ActionProposal(action.id, actor.id, (target.id,), 'not_facing')
        order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
        sizes=(actor.data.get('size_category'),target.data.get('size_category'))
        if any(value not in order for value in sizes):
            return ActionProposal(action.id,actor.id,(target.id,),'size_category_unknown')
        if any(type(snapshot.entity(shield_id).data.get('original_type')) is str
               and 'tower' in snapshot.entity(shield_id).data['original_type'].casefold()
               for shield_id in actor.data.get('shields', ())):
            return ActionProposal(action.id,actor.id,(target.id,),'tower_shield_restricted')
        difference=order.index(sizes[1])-order.index(sizes[0])
        if difference>1:
            return ActionProposal(action.id,actor.id,(target.id,),'size_limit')
        actor_size=actor.data['abilities'].get('STR',10)
        target_size=target.data['abilities'].get('STR',10)
        actor_dex=actor.data['abilities'].get('DEX',10)
        target_dex=target.data['abilities'].get('DEX',10)
        size_modifier=4*(order.index(sizes[0])-order.index(sizes[1]))
        shield_bonus = 0
        if action.instrument_id is not None:
            if action.instrument_id not in actor.data.get('shields', ()):
                return ActionProposal(action.id, actor.id, (target.id,), 'shield_unavailable')
            shield = snapshot.entity(action.instrument_id)
            shield_type = shield.data.get('original_type')
            if type(shield_type) is not str or 'tower' in shield_type.casefold():
                return ActionProposal(action.id, actor.id, (target.id,), 'shield_unavailable')
            shield_rank = actor.data['weapon_skills'].get(shield_type, 0) or 0
            shield_bonus = 2 if shield_rank > 1 else 1
        actor_dice = tuple(rng.roll('1d6') for _ in range(3))
        target_dice = tuple(rng.roll('1d6') for _ in range(3))
        actor_ability = (actor_size-10)//2+(actor_dex-10)//2
        actor_situational = (max(0,size_modifier)+shield_bonus
            +_represented_extra_legs(actor)-priority_penalty
            +(1 if (action.data.get('charge_continuation') is True
                    or action.data.get('bull_rush_continuation') is True) else 0))
        target_ability = (target_size-10)//2+(target_dex-10)//2
        target_situational = (max(0,-size_modifier)
            +_represented_extra_legs(target))
        actor_total = sum(actor_dice)+actor_ability+actor_situational
        target_total = sum(target_dice)+target_ability+target_situational
        rng.record_calculation(actor.id, dice=actor_dice,
            ability=actor_ability, situational=actor_situational,
            total=actor_total, label='Overrun contest')
        rng.record_calculation(target.id, dice=target_dice,
            ability=target_ability, situational=target_situational,
            total=target_total, label='Overrun contest')
        if actor_total<=target_total:
            return ActionProposal(action.id,actor.id,(target.id,),'failed')
        if action.data.get('charge_continuation') is True:
            destination = _charge_overrun_destination(snapshot, action)
            if destination is None:
                return ActionProposal(action.id,actor.id,(target.id,),
                    'success_pending_displacement')
            effects.append(PositionEffect(action.id,target.id,destination))
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
            'posture','set',None,None,'lying'))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if event_type == 'bull rush':
        if any(row.kind == 'yield' and row.eligible and row.success
               and row.strike_id == action.id for row in dependencies):
            termination = (BullRushTerminationEffect(action.id, actor.id, target.id),)
            return ActionProposal(action.id, actor.id, (target.id,), 'yielded',
                termination if action.data.get('bull_rush_continuation') is True else ())
        from arena_hex_map import layout_from_encounter_map
        layout = layout_from_encounter_map(snapshot.encounter_map)
        if layout is not None and (layout.cell_at_position(actor.position) is None
                or layout.cell_at_position(target.position) is None):
            return ActionProposal(action.id,actor.id,(target.id,),'wrong_position')
        from hex_facing import FacingSector, classify_vector
        facing = actor.data.get('hex_facing')
        if (facing is None or classify_vector(facing,
                (target.position.x-actor.position.x,target.position.y-actor.position.y,
                 target.position.z-actor.position.z)) is not FacingSector.FRONT):
            return ActionProposal(action.id,actor.id,(target.id,),'not_facing')
        order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
        sizes=(actor.data.get('size_category'),target.data.get('size_category'))
        if any(value not in order for value in sizes):
            return ActionProposal(action.id,actor.id,(target.id,),'size_category_unknown')
        difference=order.index(sizes[0])-order.index(sizes[1])
        if difference < -1:
            return ActionProposal(action.id,actor.id,(target.id,),'size_limit')
        if any(type(snapshot.entity(shield_id).data.get('original_type')) is str
               and 'tower' in snapshot.entity(shield_id).data['original_type'].casefold()
               for shield_id in actor.data.get('shields', ())):
            return ActionProposal(action.id,actor.id,(target.id,),'tower_shield_restricted')
        if action.data.get('bull_rush_target_willing') is True:
            if action.data.get('bull_rush_continuation') is True:
                return ActionProposal(action.id,actor.id,(target.id,),
                                      'success_pending_displacement')
            momentum = _bull_rush_momentum_effect(snapshot, action)
            return (ActionProposal(action.id, actor.id, (target.id,), 'mass_unknown')
                    if momentum is None else ActionProposal(action.id,actor.id,
                        (target.id,), 'success_pending_displacement', (momentum,)))
        shield_bonus=0
        if action.instrument_id is not None:
            if action.instrument_id not in actor.data.get('shields', ()):
                return ActionProposal(action.id,actor.id,(target.id,),'shield_unavailable')
            shield=snapshot.entity(action.instrument_id)
            shield_type=shield.data.get('original_type')
            if type(shield_type) is not str or 'tower' in shield_type.casefold():
                return ActionProposal(action.id,actor.id,(target.id,),'shield_unavailable')
            shield_rank=actor.data['weapon_skills'].get(shield_type,0) or 0
            shield_bonus=2 if shield_rank>1 else 1
        actor_dice = tuple(rng.roll('1d6') for _ in range(3))
        target_dice = tuple(rng.roll('1d6') for _ in range(3))
        actor_ability = (actor.data['abilities'].get('STR',10)-10)//2
        actor_situational = (4*max(0,difference)+shield_bonus
            +_represented_extra_legs(actor)-priority_penalty
            +(2 if action.data.get('charge_continuation') is True else
              1 if action.data.get('bull_rush_continuation') is True else 0))
        target_ability = (target.data['abilities'].get('STR',10)-10)//2
        target_situational = (4*max(0,-difference)
            +_represented_extra_legs(target))
        actor_total = sum(actor_dice)+actor_ability+actor_situational
        target_total = sum(target_dice)+target_ability+target_situational
        rng.record_calculation(actor.id, dice=actor_dice,
            ability=actor_ability, situational=actor_situational,
            total=actor_total, label='Bull Rush contest')
        rng.record_calculation(target.id, dice=target_dice,
            ability=target_ability, situational=target_situational,
            total=target_total, label='Bull Rush contest')
        if actor_total <= target_total:
            termination = (BullRushTerminationEffect(action.id, actor.id, target.id),)
            return ActionProposal(action.id,actor.id,(target.id,),'failed',
                termination if action.data.get('bull_rush_continuation') is True else ())
        if action.data.get('bull_rush_continuation') is True:
            coupling = actor.data.get('tags', {}).get(
                'universe.native_bull_rush_coupling', {})
            members = (coupling.get('participant_ids', ())
                if type(coupling) in (dict, MappingProxyType) else ())
            if target.id not in members:
                momentum = _bull_rush_momentum_effect(snapshot, action)
                return (ActionProposal(action.id, actor.id, (target.id,), 'mass_unknown')
                    if momentum is None else ActionProposal(action.id,actor.id,
                        (target.id,), 'success_pending_displacement', (momentum,)))
            return ActionProposal(action.id,actor.id,(target.id,),
                                  'success_pending_displacement')
        momentum = _bull_rush_momentum_effect(snapshot, action)
        return (ActionProposal(action.id, actor.id, (target.id,), 'mass_unknown')
                if momentum is None else ActionProposal(action.id,actor.id,
                    (target.id,), 'success_pending_displacement', (momentum,)))
    if event_type == 'grab':
        source = action.data['touch_action_id']
        if not any(row.id == source and row.actor_id == actor.id and row.target_id == target.id
                   and row.lifecycle == 'pending' and row.data.get('event_type') == 'touch'
                   for row in snapshot.actions.values()):
            # Completed Touch is verified at native scheduling; it is retained
            # in the action declaration as a receipt-backed contact reference.
            if not action.data.get('contact_verified'):
                return ActionProposal(action.id,actor.id,(target.id,),'touched_required')
        if action.data['grab_hand'] not in actor.data.get('free_hands',()):
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        if actor.hp <= 0 or target.hp <= 0 or actor.data['fatigue_level'] >= 5:
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        allowed, bonus = _grapple_capacity_and_bonus(snapshot, actor, target)
        if not allowed:
            return ActionProposal(action.id,actor.id,(target.id,),'capacity_exceeded')
        holder = _grapple_roll(rng,actor,bonus=bonus-priority_penalty)
        pinned = any(row[2] == target.id and len(row) > 6
                     and row[6] in ('pin_top', 'pin_bottom')
                     for row in snapshot.grapple_controls)
        if not pinned and holder <= _grapple_roll(rng,target):
            return ActionProposal(action.id,actor.id,(target.id,),'failed')
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
            'grip','establish',action.data['grab_hand'],action.boundary+6))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if event_type == 'hold':
        grip = next((row for row in snapshot.physical_grips if row[0] == action.data['grip_id']
                     and row[1] == actor.id and row[2] == target.id),None)
        if grip is None: return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        if grip[5] != action.boundary: return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        allowed, bonus = _grapple_capacity_and_bonus(snapshot, actor, target)
        if not allowed:
            return ActionProposal(action.id,actor.id,(target.id,),'capacity_exceeded')
        if _grapple_roll(rng,actor,bonus=bonus-priority_penalty) <= _grapple_roll(rng,target):
            effects.append(GrappleStateEffect(action.id,target.id,actor.id,grip[0],
                'grip','release',grip[3],None))
            return ActionProposal(action.id,actor.id,(target.id,),'failed',tuple(effects))
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,grip[0],
            'grip','maintain',grip[3],action.boundary+6))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if event_type == 'break hold':
        grip = next((row for row in snapshot.physical_grips if row[0] == action.data['grip_id']
                     and row[1] == target.id and row[2] == actor.id),None)
        if grip is None: return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        if (_grapple_roll(rng,actor,strength_only=True,bonus=-priority_penalty)
                <= _grapple_roll(rng,target,strength_only=True)):
            return ActionProposal(action.id,actor.id,(target.id,),'failed')
        effects.append(GrappleStateEffect(action.id,actor.id,actor.id,grip[0],
            'grip','release',grip[3],None))
        return ActionProposal(action.id,actor.id,tuple(sorted((target.id,actor.id))),
            'success',tuple(effects))
    if event_type == 'release grip':
        if target.category in ('object', 'weapon', 'armor'):
            grip = next((row for row in snapshot.pull_object_grips
                         if row[0] == target.id and row[1] == action.data.get('grip_id')
                         and row[2] == actor.id), None)
            if grip is None:
                return ActionProposal(action.id, actor.id, (target.id,), 'unavailable')
            effect = ObjectGripEffect(action.id, target.id, actor.id, actor.id,
                grip[1], 'release', grip[3], grip[3], grip[4])
            return ActionProposal(action.id, actor.id, (target.id,), 'success',
                                  (effect,))
        grip = next((row for row in snapshot.physical_grips if row[0] == action.data['grip_id']
                     and row[1] == actor.id and row[2] == target.id),None)
        if grip is None:
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,grip[0],
            'grip','release',grip[3],None))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if event_type == 'grapple':
        grip = next((row for row in snapshot.physical_grips if row[0] == action.data['grip_id']
                     and row[1] == actor.id and row[2] == target.id),None)
        if grip is None:
            grip = next((row for row in snapshot.physical_grips
                         if row[1] == actor.id and row[2] == target.id),None)
        if grip is None: return ActionProposal(action.id,actor.id,(target.id,),'grip_lost')
        if any(row[1] == actor.id and row[2] == target.id
               for row in snapshot.grapple_controls):
            return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
        if grip[5] != action.boundary:
            return ActionProposal(action.id,actor.id,(target.id,),'grip_lost')
        # Revision 41: the initial Grapple check replaces maintenance of this
        # same prerequisite grip at the coincident six-second boundary.
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,grip[0],
            'grip','maintain',grip[3],action.boundary+6))
        allowed, bonus = _grapple_capacity_and_bonus(snapshot, actor, target)
        if not allowed:
            return ActionProposal(action.id,actor.id,(target.id,),'capacity_exceeded')
        if _grapple_roll(rng,actor,bonus=bonus-priority_penalty) <= _grapple_roll(rng,target):
            return ActionProposal(action.id,actor.id,(target.id,),'failed',tuple(effects))
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
            'control','establish',None,action.boundary+6))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects))
    if event_type == 'trip':
        contact_kind=action.data.get('trip_contact_kind')
        if contact_kind not in ('touch','grab','strike'):
            return ActionProposal(action.id,actor.id,(target.id,),'touch_required')
        metadata=(('contact_kind',contact_kind),)
        order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
        a_size,t_size=actor.data.get('size_category'),target.data.get('size_category')
        if a_size not in order or t_size not in order:
            return ActionProposal(action.id,actor.id,(target.id,),'size_category_unknown')
        attacker_modifier=(actor.data['abilities'].get('STR',10)-10)//2+4*(order.index(a_size)-order.index(t_size))
        if contact_kind == 'grab':
            attacker_modifier+=2
        defender_ability=action.data.get('trip_defender_ability')
        defender_modifier=(target.data['abilities'].get(defender_ability,10)-10)//2+4*(order.index(t_size)-order.index(a_size))
        attacker_dice = tuple(rng.roll('1d6') for _ in range(3))
        defender_dice = tuple(rng.roll('1d6') for _ in range(3))
        attacker_situational = -priority_penalty
        attacker=sum(attacker_dice)+attacker_modifier+attacker_situational
        defender=sum(defender_dice)+defender_modifier
        rng.record_calculation(actor.id, dice=attacker_dice,
            ability=attacker_modifier, situational=attacker_situational,
            total=attacker, label='Trip contest')
        rng.record_calculation(target.id, dice=defender_dice,
            ability=defender_modifier, total=defender, label='Trip contest')
        if attacker<=defender:
            return ActionProposal(action.id,actor.id,(target.id,),'failed',metadata=metadata)
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
            'posture','set',None,None,'lying'))
        return ActionProposal(action.id,actor.id,(target.id,),'success',tuple(effects),metadata=metadata)
    if event_type in ('takedown','reverse','pin'):
        control = next((row for row in snapshot.grapple_controls
                    if row[0] == action.data['grapple_id'] and row[1] == actor.id
                    and row[2] == target.id),None)
    else:
        control = next((row for row in snapshot.grapple_controls
                    if row[0] == action.data['grapple_id'] and row[1] == target.id
                    and row[2] == actor.id),None)
    if control is None: return ActionProposal(action.id,actor.id,(target.id,),'no_control')
    if control[5] != action.boundary: return ActionProposal(action.id,actor.id,(target.id,),'unavailable')
    if event_type in ('takedown','reverse','pin'):
        position=control[6] if len(control)>6 else 'standing'
        if event_type=='takedown':
            if position!='standing':return ActionProposal(action.id,actor.id,(target.id,),'wrong_position')
            goal='advantaged_takedown_top'
        elif event_type=='reverse':
            if position not in ('disadvantaged_takedown_bottom','pin_bottom'):
                return ActionProposal(action.id,actor.id,(target.id,),'wrong_position')
            goal='advantaged_takedown_top' if position=='disadvantaged_takedown_bottom' else 'pin_top'
        else:
            if position!='advantaged_takedown_top':return ActionProposal(action.id,actor.id,(target.id,),'wrong_position')
            goal=action.data['grapple_position']
        if event_type in ('takedown','reverse'):
            order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
            sizes=(actor.data.get('size_category'),target.data.get('size_category'))
            if any(value not in order for value in sizes):
                return ActionProposal(action.id,actor.id,(target.id,),'size_category_unknown')
            if order.index(sizes[1])-order.index(sizes[0])>1:
                return ActionProposal(action.id,actor.id,(target.id,),'size_limit')
        allowed, bonus = _grapple_capacity_and_bonus(snapshot, actor, target)
        if not allowed:
            return ActionProposal(action.id,actor.id,(target.id,),'capacity_exceeded')
        if _grapple_roll(rng,actor,bonus=bonus-priority_penalty)<=_grapple_roll(rng,target):
            return ActionProposal(action.id,actor.id,(target.id,),'failed')
        effects.append(GrappleStateEffect(action.id,target.id,actor.id,control[0],
            'control','transition',None,action.boundary+6,goal))
        if event_type=='takedown':
            effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
                'posture','set',None,None,'lying' if action.data.get('grapple_position')=='prone' else 'kneeling'))
        if event_type=='pin':
            effects.append(GrappleStateEffect(action.id,target.id,actor.id,action.id,
                'posture','set',None,None,'lying'))
        return ActionProposal(action.id,actor.id,(target.id,), 'success',tuple(effects))
    escape = _grapple_roll(rng,actor,escape=True,bonus=-priority_penalty)
    allowed, bonus = _grapple_capacity_and_bonus(snapshot, target, actor)
    if not allowed:
        return ActionProposal(action.id,actor.id,(target.id,),'capacity_exceeded')
    resist = _grapple_roll(rng,target,bonus=bonus)
    if escape > resist:
        position=control[6] if len(control)>6 else 'standing'
        if position == 'pin_top':
            effects.append(GrappleStateEffect(action.id,actor.id,target.id,control[0],
                'control','transition',None,action.boundary+6,'advantaged_takedown_top'))
        elif position == 'pin_bottom':
            effects.append(GrappleStateEffect(action.id,actor.id,target.id,control[0],
                'control','transition',None,action.boundary+6,'disadvantaged_takedown_bottom'))
        elif position == 'advantaged_takedown_top':
            effects.append(GrappleStateEffect(action.id,actor.id,target.id,control[0],
                'control','transition',None,action.boundary+6,'standing'))
        else:
            effects.append(GrappleStateEffect(action.id,actor.id,target.id,control[0],
                'control','release',None,None))
        return ActionProposal(action.id,actor.id,tuple(sorted((actor.id,target.id))),
            'success',tuple(effects))
    effects.append(GrappleStateEffect(action.id,actor.id,target.id,control[0],
        'control','maintain',None,action.boundary+6))
    return ActionProposal(action.id,actor.id,tuple(sorted((actor.id,target.id))),
        'failed',tuple(effects))


def _object_strike(snapshot, action, rng):
    """Resolve supported R61 stationary and held nonmagical Object strikes."""
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    priority_penalty = action.data.get('multiple_action_priority', 0) or 0
    unarmed_break = (action.data['event_type'] == 'break weapon'
                     and action.data.get('break_unarmed') is True)
    weapon = None if unarmed_break else snapshot.entity(action.instrument_id)
    if action.data['event_type'] == 'break weapon':
        defender = target
        victim_weapon = snapshot.entity(action.data['break_weapon_id'])
        following = [row for row in snapshot.actions.values()
            if row.family in ('melee','defense') and row.actor_id == defender.id
            and row.instrument_id == victim_weapon.id
            and row.boundary == action.boundary + 1]
        target_action_id=action.data.get('break_target_action_id')
        if target_action_id is None:
            following=[row for row in following if row.family=='melee' and row.target_id==actor.id]
        else:
            following=[row for row in following if row.id==target_action_id and (
                (row.family=='melee' and row.target_id not in (actor.id,defender.id))
                or (row.family=='defense' and row.data.get('kind')=='parry'
                    and any(candidate.id==row.data.get('target_action_id')
                        and candidate.family=='melee' and candidate.actor_id==actor.id
                        and candidate.target_id==defender.id for candidate in snapshot.actions.values()))) ]
        if len(following) != 1:
            return ActionProposal(action.id,actor.id,(defender.id,),
                'no_prior_second_attack',metadata=())
        distance=snapshot.distance(actor.id,defender.id)
        metadata=() if distance is None else (('distance',distance),)
        if actor.hp<=0 or actor.data['fatigue_level']>=5:
            return ActionProposal(action.id,actor.id,(defender.id,),'unable_to_act',metadata=metadata)
        if (victim_weapon.id not in defender.data['held'] or victim_weapon.hp<=0
                or (not unarmed_break and (weapon is None or weapon.id not in actor.data['held']
                    or weapon.hp<=0))):
            return ActionProposal(action.id,actor.id,(defender.id,),'weapon_unavailable',metadata=metadata)
        # The adopted magical-weapon paragraph requires saving throws against
        # DC 15 plus a magic bonus. No native saving-bonus fact is represented.
        if victim_weapon.data.get('is_magical') is True:
            return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_object',metadata=metadata)
        status,distance=snapshot.melee_status(action)
        if status!='in_reach':
            return ActionProposal(action.id,actor.id,(defender.id,),status,metadata=metadata)
        hardness=victim_weapon.data.get('hardness')
        source_profile = actor.data.get('unarmed_break_profile', {}) if unarmed_break else {}
        source_object_id = None
        if unarmed_break and actor.data.get('armor_id') is not None:
            armor = snapshot.entity(actor.data['armor_id'])
            armor_type=armor.data.get('original_type')
            if armor_type in ('No armor', 'Normal clothing', 'Cold clothing',
                              'Very cold clothing', 'Breastplate', 'Chain shirt'):
                source_profile=actor.data.get('unarmed_break_profile', {})
            elif armor_type in (
                    'Gauntlet', 'Locked gauntlet', 'Spiked gauntlet',
                    'Padded armor', 'Leather armor', 'Studded leather armor',
                    'Ring mail', 'Hide', 'Scale mail', 'Brigandine armor',
                    'Chain mail', 'Banded armor', 'Half-plate armor', 'Full plate armor'):
                source_object_id = armor.id
                source_profile = {'hardness': armor.data.get('hardness'), 'hit_points': armor.hp}
            else:
                return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_object',metadata=metadata)
        source_hardness=(source_profile.get('hardness') if unarmed_break
                         else weapon.data.get('hardness'))
        if any(type(x) not in (int,float) or x<0 for x in (hardness,source_hardness)):
            return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_object',metadata=metadata)
        motion='S'
        attack_profile = (actor.data.get('unarmed_break_profile', {}).get('attacks', {}).get(motion)
                          if unarmed_break else weapon.data['attacks'][motion])
        if type(attack_profile) not in (dict, MappingProxyType) or type(attack_profile.get('d')) is not int:
            return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_object',metadata=metadata)
        attack_die=attack_profile['d']
        opposing_defense=following[0].family=='defense'
        following_motion = (following[0].data.get('parry_motion') if opposing_defense
                            else following[0].data['event_type'])
        attacking_actor=(not opposing_defense and following[0].target_id==actor.id)
        defender_die=(victim_weapon.data['attacks']['S' if following_motion == 'swing' else 'T']['d']
                      if attacking_actor else None)
        opposing_level=(defender.data['strategy']['attack'] if attacking_actor else
            following[0].data.get('strategy',{}).get('defense'))
        if not opposing_defense and type(opposing_level) is not int:
            return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_object',metadata=metadata)
        skill=(actor.data['skills'].get('unarmed combat',0) if unarmed_break else
               actor.data['weapon_skills'].get(weapon.data['original_type'],0))
        adjustment=actor.data['fatigue_adjustments'][actor.data['fatigue_level']]['ability_adjustment']
        if adjustment is None:
            return ActionProposal(action.id,actor.id,(defender.id,),'unable_to_act',metadata=metadata)
        def hits(roll,dc):
            return attack_hits(roll,skill+actor.data['strategy']['attack']-priority_penalty-opposing_level,0,dc-adjustment)
        outcome=('normal' if opposing_defense else
            hit_outcome(snapshot.attack_dc,rng.roll,hits,lambda dc:True,lambda dc:True))
        effects=[]
        if outcome in ('normal','critical'):
            own_raw=rng.roll(f'1d{attack_die}')+action.data['strategy']['extra_damage']
            if outcome=='critical':own_raw+=rng.roll(f'1d{attack_die}')
            other_raw=((rng.roll(f'1d{defender_die}')
                       +following[0].data['strategy']['extra_damage']) if attacking_actor else 0)
            total_raw=own_raw+other_raw
            threshold=hardness+victim_weapon.hp
            breaks=total_raw>=threshold
            victim_loss=victim_weapon.hp if breaks else (total_raw-hardness if total_raw>hardness else 0)
            effects.append(DamageEffect(action.id,victim_weapon.id,victim_loss,'object'))
            own_hp = actor.hp if unarmed_break and source_object_id is None else (
                source_profile.get('hit_points') if unarmed_break else weapon.hp)
            own_threshold=source_hardness+own_hp
            if breaks and own_threshold< threshold:
                if unarmed_break and source_object_id is None:
                    constitution_bonus=(actor.data['abilities'].get('CON',10)-10)//2
                    backlash_die=(6 if victim_weapon.data.get('original_type') in snapshot.pole_weapon_names
                                  else victim_weapon.data['attacks']['S']['d'])
                    backlash=max(0,rng.roll(f'1d{backlash_die}')-constitution_bonus)
                    effects.append(DamageEffect(action.id,actor.id,min(actor.hp,backlash),'body'))
                else:
                    source_id=source_object_id if unarmed_break else weapon.id
                    source_hp=own_hp if unarmed_break else weapon.hp
                    effects.append(DamageEffect(action.id,source_id,source_hp,'object'))
            outcome='broken' if breaks else 'normal'
        if outcome in ('normal', 'miss', 'spectacular miss', 'drop weapon', 'hit self'):
            effects.append(PracticeEffect(action.id, actor.id,
                snapshot.entity(action.instrument_id).data['original_type'], 10))
        targets=tuple(sorted({defender.id,*(e.target_id for e in effects)}))
        return ActionProposal(action.id,actor.id,targets,outcome,tuple(effects),metadata=metadata)
    distance = snapshot.distance(actor.id, target.id)
    metadata = () if distance is None else (('distance', distance),)
    if actor.hp <= 0 or actor.data['fatigue_level'] >= 5:
        return ActionProposal(action.id, actor.id, (target.id,), 'unable_to_act', metadata=metadata)
    if target.category == 'being':
        # An animated Object has Being identity and uses the ordinary creature
        # strike pipeline; no synthetic Being facts are manufactured here.
        from dataclasses import replace as dataclass_replace
        data = dict(action.data)
        data['event_type'] = action.data['object_motion']
        proposal=_combat(snapshot, dataclass_replace(action, family='melee',
            data=MappingProxyType(data)), rng, ())
        if (proposal.outcome in ('normal','critical','fatal','stunned',
                'stunned_critical','parried','dodged')
                and not any(type(effect) is PracticeEffect for effect in proposal.effects)):
            practice=PracticeEffect(action.id,actor.id,
                weapon.data['original_type'],10)
            proposal=dataclass_replace(proposal,
                target_ids=tuple(dict.fromkeys(proposal.target_ids+(actor.id,))),
                effects=proposal.effects+(practice,))
        return proposal
    hardness = target.data.get('hardness')
    if type(hardness) not in (int, float) or hardness < 0 or target.hp <= 0:
        return ActionProposal(action.id, actor.id, (target.id,), 'unsupported_object', metadata=metadata)
    holder_id = target.data.get('parent_container_id')
    holder = None
    seen_containers = set()
    while holder_id is not None and holder_id not in seen_containers:
        seen_containers.add(holder_id)
        container = snapshot.entities.get(holder_id)
        if container is None:
            break
        if container.category == 'being':
            holder = container
            break
        holder_id = container.data.get('parent_container_id')
    attended = holder is not None
    if distance is None and attended and holder.position is not None:
        distance = snapshot.distance(actor.id, holder.id)
        metadata = () if distance is None else (('distance', distance),)
    # R61 requires a magical item's creator-level save. The native Object
    # definitions do not retain creator experience provenance, so such a save
    # cannot be derived safely, for attended or unattended magic.
    if target.data.get('is_magical') is True:
        return ActionProposal(action.id, actor.id, (target.id,), 'unsupported_object', metadata=metadata)
    if weapon.category != 'weapon' or weapon.hp <= 0 or action.instrument_id not in actor.data['held']:
        return ActionProposal(action.id, actor.id, (target.id,), 'weapon_unavailable', metadata=metadata)
    if distance is None or actor.position is None or (target.position is None and not attended):
        return ActionProposal(action.id, actor.id, (target.id,), 'unplaced')
    if distance > action.data['reach']:
        return ActionProposal(action.id, actor.id, (target.id,), 'out_of_reach', metadata=metadata)
    path_target_id = holder.id if attended and target.position is None else target.id
    path = snapshot.physical_path(actor.id, path_target_id)
    if path is not None and path.intersections:
        return ActionProposal(action.id, actor.id, (target.id,), 'blocked', metadata=metadata)
    if path is not None and path.unmodeled_entity_ids:
        return ActionProposal(action.id, actor.id, (target.id,), 'uncertain_path', metadata=metadata)
    motion = action.data['object_motion']
    attack = weapon.data['attacks']['S' if motion == 'swing' else 'T']['d']
    adjustment = actor.data['fatigue_adjustments'][actor.data['fatigue_level']]['ability_adjustment']
    if adjustment is None:
        return ActionProposal(action.id, actor.id, (target.id,), 'unable_to_act', metadata=metadata)
    skill = actor.data['weapon_skills'].get(weapon.data['original_type'], 0)
    size_adjustment = 0
    if attended:
        size_adjustment = {'diminutive': 3, 'tiny': 2, 'small': 1,
            'medium': 0, 'large': -1, 'huge': -2,
            'gargantuan': -3, 'colossal': -4}.get(target.data.get('size_category'))
        if size_adjustment is None or type(holder.data.get('strategy', {}).get('defense')) is not int:
            return ActionProposal(action.id, actor.id, (target.id,), 'unsupported_object', metadata=metadata)
    resolution_parameters = {}
    def hits(roll, dc):
        attack_strategy = action.data['strategy']['attack']
        attack = skill + attack_strategy - priority_penalty + size_adjustment
        defense = holder.data['strategy']['defense'] if attended else 0
        effective_dc = dc + (5 if attended else 0) - adjustment
        resolution_parameters.update({
            'attack_roll': roll,
            'attacker_skill_rank': skill,
            'attack_strategy': attack_strategy,
            'multiple_action_priority_penalty': priority_penalty,
            'target_size_adjustment': size_adjustment,
            'attacker_fatigue_adjustment': adjustment,
            'attended_target': attended,
            'defender_strategy': defense,
            'base_attack_dc': dc,
            'effective_attack_dc': effective_dc,
            'attack_total': attack,
            'attack_margin': roll + attack - defense - effective_dc,
        })
        return attack_hits(roll, attack, defense, effective_dc)
    def attended_save(dc):
        return (attended and saving_throw(rng.roll('1d20'), dc,
            saving_throw_experience_modifier(experience_level(holder.data['experience']))))
    outcome = hit_outcome(snapshot.attack_dc, rng.roll, hits,
                          attended_save if attended else lambda dc: True,
                          lambda dc: True)
    effects = ()
    if outcome in ('normal', 'critical'):
        potential = attack
        raw = [0]
        def collect(amount, critical): raw[0] += amount + critical
        damage_path(outcome, potential, action.data['strategy']['extra_damage'], rng.roll,
                    lambda amount: amount, lambda amount: amount, collect)
        if (action.data.get('two_handed') is True
                and ('DTSMLHGC'.index(weapon.data.get('size'))
                     <= 'DTSMLHGC'.index(actor.data.get('size_code')))
                and weapon.data.get('two_handed_design') is not True):
            raw[0] = math.floor(1.5 * raw[0])
        amount = raw[0] - hardness if raw[0] > hardness else 0
        effects = (DamageEffect(action.id, target.id, amount, 'object'),)
        resolution_parameters.update({
            'weapon_damage_die_sides': potential,
            'extra_damage_allocation': action.data['strategy']['extra_damage'],
            'raw_damage_before_hardness': raw[0],
            'target_hardness': hardness,
            'object_damage': amount,
            'critical': outcome == 'critical',
        })
    metadata = tuple(metadata) + (('resolution_parameters',
        tuple(sorted(resolution_parameters.items()))),)
    return ActionProposal(action.id, actor.id, (target.id,), outcome,
                          effects, metadata=metadata)


def _disarm(snapshot, action, rng):
    actor,defender=snapshot.entity(action.actor_id),snapshot.entity(action.target_id)
    attacker_weapon=(snapshot.entity(action.instrument_id)
                     if action.instrument_id is not None else None)
    target_weapon=snapshot.entity(action.data['disarm_weapon_id'])
    distance=snapshot.distance(actor.id,defender.id)
    metadata=[] if distance is None else [('distance',distance)]
    if actor.hp<=0 or actor.data['fatigue_level']>=5:
        return ActionProposal(action.id,actor.id,(defender.id,),'unable_to_act',metadata=tuple(metadata))
    if (target_weapon.hp<=0 or target_weapon.id not in defender.data['held']):
        return ActionProposal(action.id,actor.id,(defender.id,),'weapon_unavailable',metadata=tuple(metadata))
    # The adopted rule makes gauntlets immune to Disarm. Their native weapon
    # identity is enough to enforce this without inferring a separate worn item.
    if target_weapon.data.get('original_type') in ('Gauntlet','Locked gauntlet','Spiked gauntlet'):
        return ActionProposal(action.id,actor.id,(defender.id,),'not_disarmable',metadata=tuple(metadata))
    attachment=target_weapon.data.get('locked_gauntlet_attachment')
    if (attachment is not None and attachment.get('owner_id')==defender.id
            and attachment.get('gauntlet_id') in defender.data.get('weapons',())):
        gauntlet=snapshot.entities.get(attachment['gauntlet_id'])
        if gauntlet is not None and gauntlet.data.get('original_type')=='Locked gauntlet':
            return ActionProposal(action.id,actor.id,(defender.id,),'not_disarmable',metadata=tuple(metadata))
    unarmed = attacker_weapon is None
    if unarmed:
        if ((actor.data['skills'].get('unarmed combat',0) or 0)<=0
                or not any(hand in ('left hand','right hand') and value is None
                           for hand,value in actor.data.get('body_parts',{}).items())):
            return ActionProposal(action.id,actor.id,(defender.id,),'weapon_unavailable',metadata=tuple(metadata))
        from melee_combat import reference_arm_length_inches,INCHES_TO_METERS
        try:
            reach=reference_arm_length_inches(height_inches=actor.data.get('height'),
                length_inches=actor.data.get('length'),size_category=actor.data.get('size_category'))*INCHES_TO_METERS
        except ValueError:
            return ActionProposal(action.id,actor.id,(defender.id,),'unsupported_reach',metadata=tuple(metadata))
        if not math.isclose(action.data.get('reach',-1),reach,rel_tol=1e-12,abs_tol=1e-12):
            raise EvaluationIntegrityError('unarmed Disarm reach differs from native arm dimensions')
    elif attacker_weapon.hp<=0 or action.instrument_id not in actor.data['held']:
        return ActionProposal(action.id,actor.id,(defender.id,),'weapon_unavailable',metadata=tuple(metadata))
    status,distance=snapshot.melee_status(action)
    if status!='in_reach':
        return ActionProposal(action.id,actor.id,(defender.id,),status,metadata=tuple(metadata))
    skill=((actor.data['skills'].get('unarmed combat',0) or 0) if unarmed else
           actor.data['weapon_skills'].get(attacker_weapon.data['original_type'],0))
    if skill <= (0 if unarmed else 1):
        return ActionProposal(action.id,actor.id,(defender.id,),'weapon_unavailable',metadata=tuple(metadata))
    adjustment=actor.data['fatigue_adjustments'][actor.data['fatigue_level']]['ability_adjustment']
    if adjustment is None:
        return ActionProposal(action.id,actor.id,(defender.id,),'unable_to_act',metadata=tuple(metadata))
    priority_penalty=action.data.get('multiple_action_priority',0) or 0
    disarm_bonus = 0
    if not unarmed:
        weapon_name = attacker_weapon.data.get('original_type')
        categories = attacker_weapon.data.get('weapon_categories', ())
        if ('Flails' in categories or weapon_name in ('Ranseur','Spiked chain')):
            disarm_bonus = 2
        elif weapon_name in ('Lasso','Whip'):
            target_categories = target_weapon.data.get('weapon_categories', ())
            if 'Swords' not in target_categories and target_weapon.data.get('size') != 'T':
                disarm_bonus = 2
    attacker_roll = rng.roll('1d20')
    attacker_total=(attacker_roll+skill+action.data['strategy']['attack']
                    +disarm_bonus-priority_penalty-adjustment)
    grappled=any(row[2]==defender.id for row in snapshot.grapple_controls)
    defender_roll = rng.roll('1d20')
    defender_strategy = defender.data['strategy']['defense']
    defender_ungrappled_bonus = 0 if grappled else 5
    defender_total=defender_roll+defender_strategy+defender_ungrappled_bonus
    margin=attacker_total-defender_total
    metadata.extend((('margin',margin),('maximum_landing_hexes',max(0,margin//3))))
    metadata.append(('resolution_parameters', tuple(sorted((
        ('attacker_roll', attacker_roll), ('attacker_skill_rank', skill),
        ('attacker_strategy', action.data['strategy']['attack']),
        ('disarm_weapon_bonus', disarm_bonus),
        ('multiple_action_priority_penalty', priority_penalty),
        ('attacker_fatigue_adjustment', adjustment),
        ('attacker_total', attacker_total),
        ('defender_roll', defender_roll),
        ('defender_strategy', defender_strategy),
        ('defender_ungrappled_bonus', defender_ungrappled_bonus),
        ('defender_total', defender_total), ('contest_margin', margin),
    )))))
    if margin<=0:
        return ActionProposal(action.id,actor.id,(defender.id,),'failure',metadata=tuple(metadata))
    if defender.position is None:
        return ActionProposal(action.id,actor.id,(defender.id,),'unplaced',metadata=tuple(metadata[:-1]))
    take_hand=action.data.get('disarm_hand')
    if (unarmed and margin>=5 and take_hand in actor.data.get('free_hands',())):
        effect=DisarmTakeEffect(action.id,target_weapon.id,defender.id,actor.id,take_hand)
        return ActionProposal(action.id,actor.id,tuple(sorted((defender.id,target_weapon.id))),
            'disarmed_taken',(effect,),metadata=tuple(metadata))
    from arena_hex_map import layout_from_encounter_map
    layout=layout_from_encounter_map(snapshot.encounter_map)
    if layout is None or layout.cell_at_position(defender.position) is None:
        return ActionProposal(action.id,actor.id,(defender.id,),'unplaced',metadata=tuple(metadata[:-1]))
    effect=DisarmLandingPendingEffect(action.id,target_weapon.id,defender.id,actor.id,
        margin,max(0,margin//3),defender.position.as_tuple())
    return ActionProposal(action.id,actor.id,tuple(sorted((defender.id,target_weapon.id))),
        'landing_choice_pending',(effect,),metadata=tuple(metadata))


def pickup_eligibility(snapshot, action):
    """Return the r64 ordinary failure code or ``None`` when a pickup is eligible.

    The test is entirely against the common post-movement snapshot. Arena hex
    membership is used only as the adopted coarse access convention; this
    helper does not infer body contact, collision, or reach geometry.
    """
    from arena_hex_map import ArenaHexLayout

    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    if actor.category != 'being' or target.category not in ('object', 'weapon', 'armor'):
        return 'unavailable'
    if _helpless(actor):
        return 'unable_to_act'
    if actor.position is None or target.position is None:
        return 'unplaced' if target.data.get('parent_container_id') is None else 'unavailable'
    if target.data.get('parent_container_id') is not None:
        return 'unavailable'
    inventory_refs = set()
    for entity in snapshot.entities.values():
        if entity.category != 'being':
            continue
        data = entity.data
        inventory_refs.update(data.get('possessions', ()))
        inventory_refs.update(data.get('weapons', ()))
        inventory_refs.update(value for value in data.get('body_parts', {}).values()
                              if value is not None)
        armor_id = data.get('armor_id')
        if armor_id is not None:
            inventory_refs.add(armor_id)
    if action.target_id in inventory_refs:
        return 'unavailable'
    if any(entity.data.get('parent_container_id') == action.target_id
           for entity in snapshot.entities.values()):
        return 'unsupported_contents'

    try:
        layout = ArenaHexLayout.rectangle(action.data['map_width_cells'],
                                          action.data['map_height_cells'])
        actor_cell = layout.cell_at_position(actor.position)
        object_cell = layout.cell_at_position(target.position)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise UnsupportedEvaluation('Pick up snapshot lacks its reviewed Arena hex convention') from exc
    if actor_cell is None or object_cell is None or actor_cell != object_cell:
        return 'inaccessible'

    from hand_resources import available_hands, pickup_hands_required
    required = pickup_hands_required(target.category, actor.data.get('size_category'),
        target.data.get('size'), target.data.get('tags', {}))
    selected = action.data.get('hands')
    if required is None:
        return 'unsupported_bulk'
    if type(selected) not in (tuple, list) or len(selected) != required:
        return 'hands_unavailable' if required == 1 else 'two_hands_required'
    free = available_hands(dict(actor.data.get('body_parts', {})),
                           dict(actor.data.get('states', {})))
    if not set(selected).issubset(free):
        return 'hands_unavailable' if required == 1 else 'two_hands_required'

    weight = target.data.get('weight')
    if (type(weight) not in (int, float) or not math.isfinite(weight) or weight < 0):
        return 'unknown_weight'
    from movement_intent import effective_lift_limit_lb, pickup_duration_seconds
    abilities, adjustments = actor.data.get('abilities'), actor.data.get('fatigue_adjustments')
    fatigue = actor.data.get('fatigue_level')
    fatigue_row = adjustments.get(fatigue) if hasattr(adjustments, 'get') else None
    adjustment = fatigue_row.get('ability_adjustment') if hasattr(fatigue_row, 'get') else None
    strength = abilities.get('STR') if hasattr(abilities, 'get') else None
    if (type(strength) not in (int, float) or not math.isfinite(strength)
            or type(adjustment) is not int):
        return 'unknown_capacity'
    effective_strength = strength + adjustment
    limit = effective_lift_limit_lb(effective_strength)
    if limit is None:
        return 'unknown_capacity'
    if weight > limit:
        return 'too_heavy'
    declared_limit = action.data.get('pickup_lift_limit_lb')
    duration = pickup_duration_seconds(weight, declared_limit)
    if duration is None and (type(declared_limit) not in (int, float)
                             or not math.isfinite(declared_limit)
                             or declared_limit <= 0 or weight < 0):
        return 'unknown_capacity'
    if duration is None:
        return 'too_heavy'
    if action.nominal_end - action.start != duration:
        return 'timing_mismatch'

    inventory = (tuple(actor.data.get('possessions', ()))
                 + tuple(actor.data.get('weapons', ()))
                 + tuple(value for value in actor.data.get('body_parts', {}).values()
                         if value is not None)
                 + (() if actor.data.get('armor_id') is None else (actor.data['armor_id'],)))
    pending = list(dict.fromkeys(inventory))
    visited = set()
    total = 0.0
    while pending:
        object_id = pending.pop()
        if object_id in visited:
            continue
        visited.add(object_id)
        item = snapshot.entity(object_id)
        if item.category in ('being', 'statistical_group'):
            return 'unknown_capacity'
        item_weight = item.data.get('weight')
        if (type(item_weight) not in (int, float) or not math.isfinite(item_weight)
                or item_weight < 0):
            return 'unknown_capacity'
        total += float(item_weight)
        pending.extend(entity.id for entity in snapshot.entities.values()
                       if entity.data.get('parent_container_id') == object_id)
    if total + float(weight) > limit:
        return 'over_capacity'
    return None


def drop_eligibility(snapshot, action):
    """Fail-closed owner-only release of one held native Object."""
    actor = snapshot.entity(action.actor_id)
    target = snapshot.entity(action.target_id)
    if actor is None or actor.category != 'being' or target is None or target.category not in ('object', 'weapon', 'armor'):
        return 'unavailable'
    if actor.position is None:
        return 'unplaced'
    if action.target_id not in actor.data.get('held', ()):
        return 'unavailable'
    return None


def ready_weapon_eligibility(snapshot, action):
    """Return a bounded initial-readying refusal code from the common snapshot."""
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    if actor.category != 'being' or target.category != 'weapon':
        return 'unavailable'
    if _helpless(actor):
        return 'unable_to_act'
    if target.data.get('is_shield') is True:
        return 'unsupported_weapon'
    if action.data.get('hand') not in ('left hand', 'right hand'):
        return 'hand_unavailable'
    body_parts = actor.data.get('body_parts')
    if type(body_parts) not in (dict, MappingProxyType) or action.data['hand'] not in body_parts:
        return 'hand_unavailable'
    if body_parts[action.data['hand']] is not None:
        return 'hand_unavailable'
    if action.target_id not in actor.data.get('possessions', ()):
        return 'unavailable'
    if target.data.get('parent_container_id') != actor.id or target.position is not None:
        return 'unavailable'
    if (action.target_id == actor.data.get('armor_id')
            or action.target_id in actor.data.get('weapons', ())
            or action.target_id in tuple(body_parts.values())):
        return 'already_ready'
    for entity in snapshot.entities.values():
        if entity.category != 'being' or entity.id == actor.id:
            continue
        data = entity.data
        if (action.target_id in data.get('possessions', ())
                or action.target_id in data.get('weapons', ())
                or action.target_id in tuple(data.get('body_parts', {}).values())
                or action.target_id == data.get('armor_id')):
            return 'unavailable'
    location = target.data.get('draw_location')
    if (type(location) not in (dict, MappingProxyType)
            or location.get('kind') != 'worn_sheath'
            or location.get('owner_id') != actor.id):
        return 'unavailable'
    return None


def shield_equipment_eligibility(snapshot, action):
    """Return a refusal code unless the native shield transition is represented."""
    actor, shield = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    operation, hand = action.data.get('shield_operation'), action.data.get('hand')
    if actor.category != 'being' or shield.category != 'weapon' or not shield.data.get('is_shield'):
        return 'unavailable'
    if _helpless(actor):
        return 'unable_to_act'
    tower = type(shield.data.get('original_type')) is str and 'tower' in shield.data['original_type'].casefold()
    if operation in ('plant', 'orient'):
        if not tower:
            return 'unavailable'
        if action.nominal_end - action.start != 2:
            return 'unsupported_tower_timing'
        facing = action.data.get('shield_facing')
        reference = action.data.get('shield_reference_facing')
        if (type(facing) is not int or not 0 <= facing < 12
                or type(reference) is not int or not 0 <= reference < 12
                or (facing - reference) % 12 not in (0, 1, 11)):
            return 'facing_unavailable'
        if actor.position is None:
            return 'position_unknown'
        if operation == 'plant':
            if (action.target_id not in actor.data.get('possessions', ())
                    or shield.data.get('parent_container_id') != actor.id
                    or shield.position is not None
                    or action.target_id in actor.data.get('weapons', ())
                    or action.target_id in actor.data.get('held', ())
                    or shield.geometry is not None or shield.visual_occlusion is not None):
                return 'unavailable'
        else:
            plant = shield.data.get('tower_shield_plant')
            if (plant is None or plant['owner_id'] != actor.id
                    or shield.position is None or action.target_id in actor.data.get('possessions', ())):
                return 'unavailable'
        return None
    if operation not in ('don', 'remove'):
        return 'hand_unavailable'
    if operation == 'don' and tower:
        return 'tower_shield_cannot_be_borne'
    if operation not in ('don', 'remove') or hand not in ('left hand', 'right hand'):
        return 'hand_unavailable'
    body = actor.data.get('body_parts')
    if type(body) not in (dict, MappingProxyType) or hand not in body:
        return 'hand_unavailable'
    attacks = shield.data.get('attacks', {})
    swing = attacks.get('S') if type(attacks) in (dict, MappingProxyType) else None
    timing = swing.get('t') if type(swing) in (dict, MappingProxyType) else None
    duration = action.nominal_end - action.start
    required = timing * (5 if operation == 'don' else 2) if type(timing) is int and timing > 0 else None
    if required is None or duration != required:
        return 'unsupported_shield_timing'
    if (action.target_id not in actor.data.get('possessions', ())
            or shield.data.get('parent_container_id') != actor.id or shield.position is not None):
        return 'unavailable'
    held = tuple(body.values())
    if operation == 'don':
        if body[hand] is not None:
            return 'hand_unavailable'
        if action.target_id in held or action.target_id in actor.data.get('weapons', ()):
            return 'already_equipped'
    else:
        if body[hand] != action.target_id or action.target_id not in actor.data.get('weapons', ()):
            return 'unavailable'
    return None


def ready_preparation_eligibility(snapshot, action):
    """Validate a motion-specific Ready Action against the common snapshot."""
    actor, weapon = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    if actor.category != 'being':
        return 'unavailable'
    if _helpless(actor):
        return 'unable_to_act'
    if weapon.category in ('object', 'armor'):
        profiles = weapon.data.get('ready_profiles')
        requirement = (None if profiles is None else
            profiles.get(action.data.get('ready_motion'), profiles.get('*')))
        if requirement in (None, 'unknown'):
            return 'unknown_timing'
        if requirement == 'not_applicable':
            return 'not_applicable'
        if requirement == 'included':
            return 'preparation_included'
        if type(requirement) is not int or requirement < 0:
            return 'unsupported_timing'
        if requirement == 0:
            return 'no_preparation_required'
        if (type(action.data.get('readying_seconds')) is not int
                or action.data['readying_seconds'] != requirement):
            return 'unsupported_timing'
        if (action.target_id not in actor.data.get('possessions', ())
                or weapon.data.get('parent_container_id') != actor.id
                or action.target_id not in dict(actor.data.get('body_parts', {})).values()):
            return 'unavailable'
        return 'already_ready' if weapon.data.get('ready_preparation') is not None else None
    if weapon.category != 'weapon':
        return 'unavailable'
    if action.data.get('ready_motion') == 'load':
        from archery_catalog import profile_for, validate_pairing
        from hand_resources import functional_hands
        arrow_id = action.data.get('nocked_ammunition_id')
        arrow = snapshot.entity(arrow_id) if type(arrow_id) is str else None
        profile = profile_for(weapon.obj_type)
        span = weapon.data.get('ready_preparation')
        hands = functional_hands(dict(actor.data.get('body_parts', {})),
                                 dict(actor.data.get('states', {})))
        if (profile is None or profile.mechanism not in
                ('manual-spanning', 'mechanical-spanning')
                or span is None or span.get('motion') != 'span'
                or weapon.data.get('crossbow_load') is not None
                or len(hands) < 2 or arrow is None or arrow.category != 'object'
                or arrow_id not in actor.data.get('possessions', ())
                or arrow_id not in dict(actor.data.get('body_parts', {})).values()
                or type(action.data.get('readying_seconds')) is not int
                or action.data['readying_seconds'] != max(1, 2-
                    _timing_adjustment(action.data.get('strategy', {})))):
            return 'unavailable'
        try:
            validate_pairing(weapon.obj_type, arrow.obj_type,
                             arrow.data['weight'] * 0.45359237)
        except (TypeError, ValueError, KeyError):
            return 'unsupported_motion'
        return None
    if action.data.get('ready_motion') == 'nock':
        from archery_catalog import profile_for, validate_pairing
        from hand_resources import functional_hands
        arrow_id = action.data.get('nocked_ammunition_id')
        arrow = snapshot.entity(arrow_id) if type(arrow_id) is str else None
        profile = profile_for(weapon.obj_type)
        hands = functional_hands(dict(actor.data.get('body_parts', {})),
                                 dict(actor.data.get('states', {})))
        from strategy import Strategy
        nock_expected = max(1, 2-Strategy(
            timing=action.data.get('strategy', {}).get('timing', 0)).timing_adjustment())
        if (profile is None or profile.mechanism != 'hand-drawn'
                or len(hands) < 2 or arrow is None or arrow.category != 'object'
                or arrow_id not in actor.data.get('possessions', ())
                or arrow_id not in dict(actor.data.get('body_parts', {})).values()
                or weapon.data.get('ready_preparation') is not None
                or type(action.data.get('readying_seconds')) is not int
                or action.data['readying_seconds'] != nock_expected):
            return 'unavailable'
        try:
            validate_pairing(weapon.obj_type, arrow.obj_type,
                             arrow.data['weight'] * 0.45359237)
        except (TypeError, ValueError, KeyError):
            return 'unsupported_motion'
        return None
    if action.data.get('ready_motion') == 'reload':
        from hand_resources import functional_hands
        if len(functional_hands(dict(actor.data.get('body_parts', {})),
                                dict(actor.data.get('states', {})))) < 2:
            return 'hand_unavailable'
        from archery_catalog import profile_for
        profile = profile_for(weapon.obj_type)
        magazine = weapon.data.get('repeating_magazine')
        ids = action.data.get('ammunition_ids', ())
        if (profile is None or profile.mechanism != 'six-bolt-magazine'
                or type(action.data.get('readying_seconds')) is not int
                or action.data['readying_seconds'] != 20
                or type(ids) is not tuple or len(ids) != 6 or len(set(ids)) != 6
                or (magazine is not None and magazine.get('ammunition_ids'))
                or action.target_id not in actor.data.get('weapons', ())
                or action.target_id not in actor.data.get('held', ())
                or any(identity not in actor.data.get('possessions', ())
                    or snapshot.entity(identity).obj_type not in profile.ammunition
                    for identity in ids)):
            return 'reload_unavailable'
        return None
    pole_set = action.data.get('ready_motion') == 'set pole'
    if action.data.get('ready_motion') == 'span':
        from hand_resources import functional_hands
        if len(functional_hands(dict(actor.data.get('body_parts', {})),
                                dict(actor.data.get('states', {})))) < 2:
            return 'hand_unavailable'
        from archery_catalog import profile_for
        profile = profile_for(weapon.obj_type)
        profiles = weapon.data.get('ready_profiles')
        span_seconds = profiles.get('span') if type(profiles) in (dict, MappingProxyType) else None
        if (profile is None or profile.mechanism not in
                ('manual-spanning', 'mechanical-spanning', 'six-bolt-magazine') or span_seconds is None):
            return 'unsupported_motion'
        expected = (span_seconds if profile.mechanism == 'six-bolt-magazine' else
            max(1, span_seconds-_timing_adjustment(action.data.get('strategy', {}))))
        if (type(action.data.get('readying_seconds')) is not int
                or action.data['readying_seconds'] != expected):
            return 'unsupported_timing'
        if (action.target_id not in actor.data.get('weapons', ())
                or action.target_id not in actor.data.get('held', ())):
            return 'unavailable'
        return ('already_ready' if weapon.data.get('ready_preparation') is not None
                else None)
    motion = 'thrust' if pole_set else action.data.get('ready_motion')
    attacks = weapon.data.get('attacks', {})
    key = {'swing': 'S', 'thrust': 'T'}.get(motion)
    if key is None or type(attacks) not in (dict, MappingProxyType) or attacks.get(key) is None:
        return 'unsupported_motion'
    if (action.target_id not in actor.data.get('weapons', ())
            or action.target_id not in actor.data.get('held', ())):
        return 'unavailable'
    profiles = weapon.data.get('ready_profiles')
    configured = (profiles.get('set pole') if type(profiles) in (dict, MappingProxyType)
                  else None) if pole_set else 4
    if type(configured) is not int or configured < 1:
        return 'unsupported_timing'
    expected_seconds = max(1, configured - _timing_adjustment(action.data.get('strategy', {})))
    if pole_set and (weapon.data.get('original_type') not in snapshot.pole_weapon_names
                     or key != 'T' or action.data.get('readying_seconds') != expected_seconds):
        return 'unsupported_pole_set'
    if weapon.data.get('ready_preparation') is not None:
        return 'already_ready'
    if type(action.data.get('readying_seconds')) is not int or action.data['readying_seconds'] < 1:
        return 'unsupported_timing'
    return None


def resolve_end_run_contest(snapshot, action, rng):
    """Resolve the adopted End Run contest from one movement-phase snapshot."""
    actor, target = snapshot.entity(action.actor_id), snapshot.entity(action.target_id)
    data = action.data
    if actor.position is None or target.position is None:
        return ActionProposal(action.id, actor.id, (target.id,), 'unplaced')
    if data.get('end_run_occupant_willing') is True:
        return ActionProposal(action.id, actor.id, (target.id,), 'success')
    actor_dex, target_dex = (actor.data['abilities'].get('DEX'),
                             target.data['abilities'].get('DEX'))
    if type(actor_dex) is not int or type(target_dex) is not int:
        return ActionProposal(action.id, actor.id, (target.id,), 'dexterity_unknown')
    target_facing = target.data.get('hex_facing')
    if type(target_facing) is not int:
        return ActionProposal(action.id, actor.id, (target.id,), 'facing_unknown')
    from hex_facing import vector_is_behind
    behind = vector_is_behind(target_facing,
        (actor.position.x-target.position.x,
         actor.position.y-target.position.y,
         actor.position.z-target.position.z))
    immobilized = (target.data.get('states', {}).get('immobilized') is True
                   or any(len(row) > 6 and row[2] == target.id
                          and row[6] in ('pin_top', 'pin_bottom')
                          for row in snapshot.grapple_controls))
    if behind or immobilized:
        roll = sum(rng.roll('1d6') for _ in range(3))
        outcome = 'success' if roll <= actor_dex else 'failed'
        return ActionProposal(action.id, actor.id, (target.id,), outcome,
            metadata=(('rolls', (roll,)), ('initiator_total', roll),
                      ('occupant_total', actor_dex),
                      ('reason', 'behind_or_immobilized')))
    sizes = ('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
    actor_size, target_size = (actor.data.get('size_category'),
                               target.data.get('size_category'))
    if actor_size not in sizes or target_size not in sizes:
        return ActionProposal(action.id, actor.id, (target.id,), 'size_unknown')
    size_bonus = 2 * max(0, sizes.index(target_size)-sizes.index(actor_size))
    penalty = data.get('multiple_action_priority', 0) or 0
    if type(penalty) is not int or penalty < 0:
        raise EvaluationIntegrityError('End Run Multiple-action priority penalty is invalid')
    actor_rolls = tuple(rng.roll('1d6') for _ in range(3))
    target_rolls = tuple(rng.roll('1d6') for _ in range(3))
    actor_total = sum(actor_rolls) + (actor_dex-10)//2 + size_bonus - penalty
    target_total = sum(target_rolls) + (target_dex-10)//2
    outcome = 'success' if actor_total > target_total else 'failed'
    return ActionProposal(action.id, actor.id, (target.id,), outcome,
        metadata=(('rolls', actor_rolls+target_rolls),
                  ('initiator_total', actor_total), ('occupant_total', target_total),
                  ('reason', 'opposed_dexterity')))


def _end_run(snapshot, action, rng):
    result = action.data.get('end_run_phase_result')
    if (type(result) is not tuple or len(result) != 2
            or type(result[0]) is not str or type(result[1]) is not tuple):
        raise EvaluationIntegrityError('End Run requires an authoritative movement-phase result')
    outcome, metadata = result
    return ActionProposal(action.id, action.actor_id, (action.target_id,), outcome,
                          metadata=metadata)


def _tracked_observation_prediction(samples, at_time):
    """Predict only from the attacker's ordered, persisted perception samples."""
    if type(samples) not in (tuple, list) or not samples:
        return None, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 1.0
    rows = tuple(samples[-3:])
    if any(type(row) is not tuple or len(row) != 4
           or any(type(value) not in (int, float) or not math.isfinite(value)
                  for value in row) for row in rows):
        raise EvaluationIntegrityError('tracked Shoot observation samples are malformed')
    if any(rows[index][0] >= rows[index+1][0] for index in range(len(rows)-1)):
        raise EvaluationIntegrityError('tracked Shoot observations are not time ordered')
    zero = (0.0, 0.0, 0.0)
    if len(rows) < 2:
        position = rows[-1][1:]
        return tuple(position), zero, zero, 1.0
    first, last = rows[-2:]
    dt = last[0]-first[0]
    v1 = tuple((b-a)/dt for a,b in zip(first[1:],last[1:]))
    acceleration = zero
    uncertainty = .5
    if len(rows) == 3:
        earlier, middle, latest = rows
        dt1, dt2 = middle[0]-earlier[0], latest[0]-middle[0]
        v0 = tuple((b-a)/dt1 for a,b in zip(earlier[1:],middle[1:]))
        v1 = tuple((b-a)/dt2 for a,b in zip(middle[1:],latest[1:]))
        average_interval = (dt1+dt2)/2
        acceleration = tuple((b-a)/average_interval for a,b in zip(v0,v1))
        expected = tuple(p+v*dt2 for p,v in zip(middle[1:],v0))
        uncertainty = math.dist(expected, latest[1:])
    elapsed = max(0.0, float(at_time)-last[0])
    predicted = tuple(p+v*elapsed+.5*a*elapsed*elapsed
                      for p,v,a in zip(last[1:],v1,acceleration))
    return predicted, tuple(v1), tuple(acceleration), uncertainty


def _activity(snapshot, action, rng):
    from spatial.state import CartesianPosition
    actor = snapshot.entity(action.actor_id)
    effects = []
    metadata = []
    if action.family == 'run':
        start = action.data['start_position']
        if start is None and not action.data['started']:
            raise EvaluationIntegrityError('Run has no activity start metadata')
        if start is None or actor.position is None:
            outcome = 'unplaced'
        else:
            displacement = math.dist(start.as_tuple(), actor.position.as_tuple())
            outcome = run_outcome(displacement, action.data['minimum_distance'])
            metadata.append(('displacement', displacement))
            if displacement:
                effects.append(PracticeEffect(action.id, actor.id, 'run', action.data['practice_experience']))
    elif action.family == 'experimental_archery':
        from archery_physics import (launch_speed_m_s, projectile_mass_kg,
                                     validate_profile)
        from throwing import project_drag_free_trajectory
        bow = snapshot.entity(action.target_id)
        arrow = snapshot.entity(action.instrument_id)
        profile = validate_profile(dict(bow.data.get('archery_profile') or {}))
        actor_data = actor.data
        if (actor.position is None or bow.category != 'weapon' or arrow.category != 'object'
                or action.instrument_id not in actor_data.get('possessions', ())
                or action.target_id not in actor_data.get('possessions', ())):
            outcome = 'unavailable'
        elif profile['ammunition_type'] != arrow.obj_type:
            outcome = 'unsupported_pairing'
        else:
            mass_kg = projectile_mass_kg(arrow.data['weight'])
            speed_m_s = launch_speed_m_s(effective_energy_j=profile['effective_energy_j'],
                                          projectile_mass_kg_value=mass_kg)
            release = CartesianPosition(actor.position.x, actor.position.y,
                actor.position.z + profile['release_height_m'])
            try:
                trajectory = project_drag_free_trajectory(
                    release_velocity_yd_s=speed_m_s / 0.9144,
                    release_position=release,
                    landing_elevation_m=profile['landing_elevation_m'],
                    elevation_degrees=profile['elevation_degrees'],
                    azimuth_degrees=profile['azimuth_degrees'])
            except ValueError:
                outcome = 'unsupported_trajectory'
            else:
                bow_damage = bow.data.get('attacks', {}).get('R', {}).get('d')
                bow_penetration = bow.data.get('attacks', {}).get('R', {}).get('p', 'P')
                if type(bow_damage) is not int or bow_damage < 1:
                    raise UnsupportedEvaluation('experimental bow has no adopted ranged damage profile')
                effects.append(ProjectileReleaseEffect(action.id, arrow.id,
                    snapshot.boundary, release.as_tuple(), trajectory.velocity_m_s,
                    snapshot.boundary + trajectory.flight_time_s,
                    trajectory.landing_position.as_tuple(),
                    trajectory.landing_position.z, None, 0, 0,
                    actor.id in snapshot.moving_ids, actor.id, 0,
                    bow_damage, bow_penetration, False, True))
                outcome = 'released'
                metadata.extend((('effective_energy_j', profile['effective_energy_j']),
                    ('projectile_mass_kg', mass_kg), ('launch_speed_m_s', speed_m_s),
                    ('impact_time', snapshot.boundary + trajectory.flight_time_s)))
    elif action.family == 'shoot':
        from archery_catalog import ENERGY_TAG, profile_for, validate_pairing
        from archery_physics import POUNDS_TO_KILOGRAMS, launch_speed_m_s
        from throwing import aim_drag_free_trajectory_at_point
        from spatial.state import CartesianPosition
        target = (None if action.target_id is None
            else snapshot.entity(action.target_id))
        bow = snapshot.entity(action.data['launcher_id'])
        missile = snapshot.entity(action.instrument_id)
        profile = profile_for(bow.obj_type)
        ballista = profile is not None and profile.mechanism == 'mounted-crew-operated'
        crew_ids = action.data.get('crew_ids', ())
        from hand_resources import functional_hands
        hand_slots = {hand: value for hand, value in actor.data.get('body_parts', {}).items()
                      if hand in ('left hand', 'right hand')}
        usable_hands = functional_hands(hand_slots, dict(actor.data.get('states', {})))
        required_shooting_hands = (0 if ballista else
            1 if bow.obj_type == 'Hand crossbow' else 2)
        launcher_held = action.data.get('launcher_id') in hand_slots.values()
        handedness_unknown = (profile is not None and profile.mechanism == 'hand-drawn'
            and (bow.data.get('bow_handedness') not in ('left','right')
                 or actor.data.get('dominant_hand') not in ('left hand','right hand')))
        hand_refusal = (not ballista and (not launcher_held
            or len(usable_hands) < required_shooting_hands or handedness_unknown))
        loaded_crossbow_missile = (profile is not None
            and profile.mechanism in ('manual-spanning', 'mechanical-spanning')
            and bow.data.get('crossbow_load') is not None
            and bow.data['crossbow_load'].get('ammunition_id') == action.instrument_id
            and missile.data.get('parent_container_id') == action.data['launcher_id'])
        magazine = bow.data.get('repeating_magazine')
        loaded_repeater_missile = (profile is not None
            and profile.mechanism == 'six-bolt-magazine'
            and magazine is not None and magazine.get('ammunition_ids')
            and magazine['ammunition_ids'][0] == action.instrument_id
            and missile.data.get('parent_container_id') == action.data['launcher_id'])
        repeating_span = bow.data.get('ready_preparation')
        fixed_aim = action.data.get('aim_mode', 'tracked') == 'fixed'
        feature = None
        if ((not fixed_aim and (target is None
                or target.category not in ('being', 'object', 'weapon')
                or target.position is None
                or not action.data.get('observed_target_samples')))
                or type(action.data.get('coup_de_grace', False)) is not bool
                or (action.data.get('coup_de_grace', False)
                    and (fixed_aim or target is None
                        or target.category != 'being' or not _helpless(target)
                        or _helpless(actor)))
                or (fixed_aim and (action.data.get('aim_position') is None
                    or action.data.get('aim_radius_m', 0) <= 0))
                or actor.position is None or bow.category != 'weapon'
                or missile.category != 'object' or profile is None
                or (not ballista and action.data['launcher_id'] not in actor.data.get('possessions', ()))
                or (ballista and (len(crew_ids) != 3 or len(set(crew_ids)) != 3
                    or actor.id not in crew_ids or bow.position is None
                    or any(snapshot.entity(identity).category != 'being'
                        or snapshot.entity(identity).position is None
                        or _helpless(snapshot.entity(identity))
                        or math.dist(snapshot.entity(identity).position.as_tuple(),
                            bow.position.as_tuple()) > 1.5 for identity in crew_ids)))
                or (action.instrument_id not in actor.data.get('possessions', ())
                    and not loaded_crossbow_missile and not loaded_repeater_missile)
                or hand_refusal):
            outcome = 'unavailable'
        elif (profile.mechanism == 'hand-drawn'
                and (bow.data.get('ready_preparation') is None
                     or bow.data['ready_preparation'].get('owner_id') != actor.id
                     or bow.data['ready_preparation'].get('motion') != 'nock'
                     or bow.data['ready_preparation'].get('nocked_ammunition_id') != action.instrument_id)):
            outcome = 'unavailable'
        elif (profile.mechanism == 'six-bolt-magazine'
                and (repeating_span is None
                    or repeating_span.get('owner_id') != actor.id
                    or repeating_span.get('motion') != 'span')):
            outcome = 'unavailable'
        elif (profile.mechanism in ('manual-spanning', 'mechanical-spanning')
                and (bow.data.get('ready_preparation') is None
                     or (bow.data['ready_preparation'].get('owner_id') != actor.id
                         and not loaded_crossbow_missile)
                     or bow.data['ready_preparation'].get('motion') != 'span'
                     or bow.data.get('crossbow_load') is None
                     or bow.data['crossbow_load'].get('ammunition_id') != action.instrument_id)):
            outcome = 'unavailable'
        else:
            try:
                mass_kg = missile.data['weight'] * POUNDS_TO_KILOGRAMS
                validate_pairing(bow.obj_type, missile.obj_type, mass_kg)
                energy = bow.data.get('archery_energy_j') or profile.energy_j
                speed = launch_speed_m_s(effective_energy_j=energy,
                    projectile_mass_kg_value=mass_kg)
                actor_inches = actor.data.get('height') or actor.data.get('length')
                if ballista:
                    if bow.position is None:
                        raise ValueError('Ballista emplacement position is unavailable')
                    bounds = bow.geometry.bounds(bow.position)
                    release = CartesianPosition(bow.position.x, bow.position.y,
                        bounds.maximum.z + .01)
                else:
                    if not actor_inches:
                        raise ValueError('shooter physical height is unavailable')
                    release = CartesianPosition(actor.position.x, actor.position.y,
                        actor.position.z + actor_inches * .0254 * .72)
                if fixed_aim:
                    aim = CartesianPosition(*action.data['aim_position'])
                elif action.data.get('aim_feature_id') is not None:
                    feature = target.data.get('archery_feature_regions', {}).get(
                        action.data['aim_feature_id'])
                    if target.category != 'being' or feature is None:
                        raise ValueError('tracked Being feature lacks an authored physical region')
                    from archery_features import feature_center
                    aim = feature_center(target.position, feature)
                elif target.category == 'being':
                    target_inches = target.data.get('height') or target.data.get('length')
                    if not target_inches:
                        raise ValueError('target physical height is unavailable')
                    aim = CartesianPosition(target.position.x, target.position.y,
                        target.position.z + target_inches * .0254 * .55)
                else:
                    from spatial.geometry import AxisAlignedBox, Sphere
                    if type(target.geometry) not in (AxisAlignedBox, Sphere):
                        raise ValueError('Object Shoot requires represented box or sphere geometry')
                    aim = target.position
                prediction_velocity = (0.0, 0.0, 0.0)
                prediction_acceleration = (0.0, 0.0, 0.0)
                prediction_uncertainty = 0.0
                if not fixed_aim:
                    predicted, prediction_velocity, prediction_acceleration, prediction_uncertainty = (
                        _tracked_observation_prediction(
                            action.data.get('observed_target_samples', ()), snapshot.boundary))
                    if predicted is not None:
                        if feature is not None:
                            from archery_features import feature_center
                            aim = feature_center(CartesianPosition(*predicted), feature)
                        else:
                            height_offset = (0.0 if target.category != 'being' else
                                (target.data.get('height') or target.data.get('length') or 0)
                                * .0254 * .55)
                            aim = CartesianPosition(predicted[0], predicted[1],
                                predicted[2] + height_offset)
                declared_aim = aim
                _elevation, _azimuth, trajectory = aim_drag_free_trajectory_at_point(
                    release_velocity_yd_s=speed / .9144,
                    release_position=release, target_position=aim)
                if not fixed_aim and action.data.get('observed_target_samples'):
                    for _ in range(3):
                        predicted, prediction_velocity, prediction_acceleration, prediction_uncertainty = (
                            _tracked_observation_prediction(
                                action.data['observed_target_samples'],
                                snapshot.boundary + trajectory.flight_time_s))
                        if feature is not None:
                            from archery_features import feature_center
                            aim = feature_center(CartesianPosition(*predicted), feature)
                        else:
                            height_offset = (0.0 if target.category != 'being' else
                                (target.data.get('height') or target.data.get('length') or 0)
                                * .0254 * .55)
                            aim = CartesianPosition(predicted[0], predicted[1],
                                predicted[2] + height_offset)
                        _elevation, _azimuth, trajectory = aim_drag_free_trajectory_at_point(
                            release_velocity_yd_s=speed / .9144,
                            release_position=release, target_position=aim)
            except (TypeError, ValueError, KeyError) as exc:
                outcome = 'unreachable'
            else:
                range_dc = 0
                weapon_skill = actor.data['weapon_skills'].get(bow.obj_type, 0) or 0
                attack_bonus = (weapon_skill + action.data.get('strategy', {}).get('attack', 0)
                    + (actor.data['abilities']['STR'] - 10) // 2
                        if profile.weapon_type.startswith('Composite') else
                    weapon_skill + action.data.get('strategy', {}).get('attack', 0))
                if profile.mechanism == 'hand-drawn':
                    ambidextrous = (actor.data.get('ambidexterity_advantage') is True
                        or (actor.data.get('skills', {}).get('ambidexterity', 0) or 0) > 0)
                    from archery_catalog import bow_offhand_attack_adjustment
                    attack_bonus += bow_offhand_attack_adjustment(
                        bow.data['bow_handedness'], actor.data['dominant_hand'], ambidextrous)
                attack_bonus -= action.data.get('multiple_action_priority', 0) or 0
                from projectile_physics import (SHOOT_SIGMA0_DEGREES,
                    THROW_SIGMA_DEGREES, half_normal_underdraw_fraction,
                    perturb_velocity_direction, rayleigh_deviation_degrees)
                from throwing import project_trajectory_from_velocity
                if profile.mechanism == 'hand-drawn':
                    from archery_catalog import bow_offhand_attack_adjustment
                    ambidextrous = (actor.data.get('ambidexterity_advantage') is True
                        or (actor.data.get('skills', {}).get('ambidexterity', 0) or 0) > 0)
                    offhand_adjustment = bow_offhand_attack_adjustment(
                        bow.data['bow_handedness'], actor.data['dominant_hand'], ambidextrous)
                    if offhand_adjustment is None:
                        raise UnsupportedEvaluation(
                            'physical Bow dispersion requires known handedness')
                else:
                    offhand_adjustment = 0
                strategy_attack = action.data.get('strategy', {}).get('attack', 0)
                accuracy_points = max(0, strategy_attack + offhand_adjustment
                    - (action.data.get('multiple_action_priority', 0) or 0))
                magic_accuracy = (bow.data.get('magic_bonus') or 0
                    if bow.data.get('is_magical') is True else 0)
                if type(magic_accuracy) is not int or magic_accuracy < 0:
                    raise UnsupportedEvaluation('magical Bow accuracy bonus is not numeric')
                accuracy_points += magic_accuracy
                sigma = SHOOT_SIGMA0_DEGREES * 2.0 ** (-accuracy_points / 4.0)
                magnitude_q = rng.roll('1d100')
                heading_q = rng.roll('1d360')
                deviation = rayleigh_deviation_degrees(
                    quantile_d100=magnitude_q, accuracy_points=accuracy_points)
                heading = heading_q - 1
                nominal_velocity = trajectory.velocity_m_s
                dispersed_velocity = perturb_velocity_direction(
                    nominal_velocity, angular_degrees=deviation,
                    heading_degrees=heading)
                underdraw = 0.0
                underdraw_quantile = None
                if profile.mechanism == 'hand-drawn' and weapon_skill == 0:
                    underdraw_quantile = rng.roll('1d100')
                    underdraw = half_normal_underdraw_fraction(
                        quantile_d100=underdraw_quantile)
                actual_velocity = tuple(value * (1.0-underdraw)
                                        for value in dispersed_velocity)
                trajectory = project_trajectory_from_velocity(
                    velocity_m_s=actual_velocity, release_position=release,
                    landing_elevation_m=0.0)
                accuracy_total = accuracy_dc = failure_margin = miss_direction = None
                accuracy_outcome = accuracy_success = None
                effects.append(ProjectileReleaseEffect(action.id, missile.id,
                    snapshot.boundary, release.as_tuple(), trajectory.velocity_m_s,
                    snapshot.boundary + trajectory.flight_time_s,
                    trajectory.landing_position.as_tuple(), trajectory.landing_position.z,
                    None if fixed_aim else target.id, attack_bonus, range_dc,
                    actor.id in snapshot.moving_ids, actor.id,
                    action.data.get('strategy', {}).get('extra_damage', 0),
                    profile.damage, profile.penetration,
                    action.data.get('coup_de_grace', False), True,
                    'fixed' if fixed_aim else 'tracked', declared_aim.as_tuple(),
                    aim.as_tuple(),
                    (action.data['aim_radius_m'] if fixed_aim else
                     2.0 * feature['radius_m'] if feature is not None else None),
                    accuracy_total, accuracy_dc, accuracy_success,
                    accuracy_outcome, failure_margin, miss_direction,
                    tuple(action.data.get('observed_target_samples', ())) if not fixed_aim else (),
                    prediction_velocity, prediction_acceleration,
                    prediction_uncertainty if not fixed_aim else 0.0,
                    aim_feature_id=action.data.get('aim_feature_id'),
                    accuracy_model='rayleigh-d100-v1',
                    dispersion_sigma_degrees=sigma,
                    dispersion_angle_degrees=deviation,
                    dispersion_heading_degrees=float(heading),
                    underdraw_fraction=underdraw,
                    dispersion_quantile_d100=magnitude_q,
                    underdraw_quantile_d100=underdraw_quantile))
                if profile.mechanism in ('hand-drawn', 'manual-spanning',
                        'mechanical-spanning', 'six-bolt-magazine'):
                    ready = bow.data['ready_preparation']
                    effects.append(ReadyConsumptionEffect(action.id, actor.id,
                        bow.id, ready['ready_action_id']))
                outcome = 'released'
                actual_speed = math.sqrt(sum(value*value for value in actual_velocity))
                metadata.extend((('effective_energy_j', energy),
                    ('projectile_mass_kg', mass_kg), ('launch_speed_m_s', actual_speed),
                    ('range_dc_adjustment', range_dc),
                    ('impact_time', snapshot.boundary + trajectory.flight_time_s)))
                metadata.extend((('accuracy_total', accuracy_total),
                    ('accuracy_dc', accuracy_dc),
                    ('accuracy_success', accuracy_success),
                    ('accuracy_outcome', accuracy_outcome),
                    ('failure_margin', failure_margin),
                    ('miss_direction', miss_direction),
                    ('accuracy_model', 'rayleigh-d100-v1'),
                    ('dispersion_sigma_degrees', sigma),
                    ('dispersion_angle_degrees', deviation),
                    ('dispersion_heading_degrees', float(heading)),
                    ('underdraw_fraction', underdraw)))
                if underdraw_quantile is not None:
                    metadata.append(('underdraw_quantile_d100', underdraw_quantile))
                metadata.append(('dispersion_quantile_d100', magnitude_q))
    elif action.family == 'throw':
        from throwing import (release_velocity_yd_s, project_drag_free_trajectory,
                              aim_drag_free_trajectory_or_max_range,
                              project_trajectory_from_velocity)
        from projectile_physics import (THROW_SIGMA_DEGREES,
            perturb_velocity_direction, rayleigh_deviation_degrees)
        projectile = snapshot.entity(action.instrument_id)
        if actor.position is None:
            outcome = 'unplaced'
        elif (action.instrument_id not in actor.data.get('possessions', ())
                and action.instrument_id not in actor.data.get('held', ())):
            outcome = 'unavailable'
        else:
            # Generated NPCs preserve their measured source stature in the
            # native Being `length` field; the static Being table's `height`
            # field is zero for those records. Use the measured stature as the
            # release-height/arm-length source rather than inventing a default.
            height = actor.data['height'] or actor.data.get('length')
            speed = release_velocity_yd_s(strength=actor.data['abilities']['STR'],
                throw_skill_level=actor.data['skills'].get('throw', 0),
                projectile_weight_lb=projectile.data['weight'],
                heavy_load_reference_lb=action.data['heavy_load_reference_lb'],
                height_inches=height, length_inches=actor.data.get('length'),
                size_category=actor.data.get('size_category'))
            release = CartesianPosition(actor.position.x, actor.position.y,
                actor.position.z + height * 0.0254)
            intended_target_id = action.target_id
            if intended_target_id is None:
                trajectory = project_drag_free_trajectory(release_velocity_yd_s=speed,
                    release_position=release, landing_elevation_m=action.data['landing_elevation_m'],
                    elevation_degrees=action.data['elevation_degrees'],
                    azimuth_degrees=action.data['azimuth_degrees'])
            else:
                target = snapshot.entity(intended_target_id)
                if target.category != 'being' or target.position is None:
                    return ActionProposal(action.id, actor.id, (intended_target_id,), 'unplaced')
                _angle, _azimuth, trajectory = aim_drag_free_trajectory_or_max_range(
                    release_velocity_yd_s=speed, release_position=release,
                    target_position=target.position)
            weapon_skill = (actor.data['weapon_skills'].get(projectile.data.get('original_type'), 0) or 0
                            if projectile.category == 'weapon' else 0)
            held_throw_hands = tuple(hand for hand, held in actor.data.get('body_parts', {}).items()
                                      if hand in ('left hand', 'right hand')
                                      and held == action.instrument_id)
            buckler_throw_penalty = (4 if held_throw_hands and any(
                hand.split()[0] in actor.data.get('buckler_arms', ())
                for hand in held_throw_hands) else 0)
            attack_bonus = ((actor.data['skills'].get('throw', 0) or 0) + weapon_skill
                + action.data.get('strategy', {}).get('attack', 0)
                - (action.data.get('multiple_action_priority', 0) or 0)
                - buckler_throw_penalty)
            accuracy_points = max(0, attack_bonus)
            sigma = THROW_SIGMA_DEGREES * 2.0 ** (-accuracy_points / 4.0)
            magnitude_q = rng.roll('1d100')
            heading = rng.roll('1d360') - 1
            deviation = rayleigh_deviation_degrees(
                quantile_d100=magnitude_q,
                sigma_degrees=sigma)
            dispersed_velocity = perturb_velocity_direction(
                trajectory.velocity_m_s, angular_degrees=deviation,
                heading_degrees=heading)
            landing_elevation = (action.data['landing_elevation_m']
                if intended_target_id is None else target.position.z)
            trajectory = project_trajectory_from_velocity(
                velocity_m_s=dispersed_velocity, release_position=release,
                landing_elevation_m=landing_elevation)
            range_dc_adjustment = 0
            effects.append(ProjectileReleaseEffect(action.id, projectile.id,
                snapshot.boundary, release.as_tuple(), trajectory.velocity_m_s,
                snapshot.boundary + trajectory.flight_time_s,
                trajectory.landing_position.as_tuple(),
                trajectory.landing_position.z, intended_target_id, attack_bonus,
                range_dc_adjustment, actor.id in snapshot.moving_ids, actor.id,
                action.data.get('strategy', {}).get('extra_damage', 0),
                (projectile.data.get('attacks', {}).get('R', {}).get('d')
                 if projectile.category == 'weapon' else None),
                (projectile.data.get('attacks', {}).get('R', {}).get('p', 'B')
                 if projectile.category == 'weapon' else 'B'),
                action.data.get('coup_de_grace', False), True,
                accuracy_model='estimated-throw-rayleigh-d100-v1',
                dispersion_sigma_degrees=sigma,
                dispersion_angle_degrees=deviation,
                dispersion_heading_degrees=float(heading),
                dispersion_quantile_d100=magnitude_q))
            outcome = 'released'
            metadata.extend((('release_speed_yd_s', speed),
                             ('impact_time', snapshot.boundary + trajectory.flight_time_s),
                             ('accuracy_model', 'estimated-throw-rayleigh-d100-v1'),
                             ('dispersion_sigma_degrees', sigma),
                             ('dispersion_angle_degrees', deviation),
                             ('dispersion_heading_degrees', float(heading)),
                             ('dispersion_quantile_d100', magnitude_q)))
    elif action.family == 'spot' and action.target_id is None:
        if action.data['event_type'] not in ('search', 'listen'):
            raise UnsupportedEvaluation('Spot requires its privately bound discovery candidate')
        outcome = 'no_discoverable_entity'
    else:
        target = snapshot.entity(action.target_id)
        distance = snapshot.distance(actor.id, target.id)
        if distance is None:
            outcome = 'unplaced'
        elif action.data['event_type'] == 'spot' and target.geometry is None:
            outcome = 'unmodeled_target'
        elif action.data['event_type'] == 'spot':
            path = snapshot.path(actor.id, target.id)
            metadata.append(('path_status', None if path is None else path.status))
            if path is None or not path.clear:
                outcome = 'no_clear_path'
            else:
                roll = action.data['declared_roll']
                if roll is None:
                    roll = rng.roll('1d20')
                metadata.append(('roll', roll))
                from discovery import SpottingConditions, discovery_dc, racial_discovery_bonus
                conditions = SpottingConditions(action.data['spotting_conditions'])
                base_dc = discovery_dc(target.data['discovery_dc'])
                adjustment = conditions.dc_adjustment
                racial = racial_discovery_bonus(actor.data['race'], 'spot')
                dc = base_dc + adjustment
                metadata.extend((('discovery_dc', base_dc), ('spotting_dc_adjustment', adjustment),
                                 ('racial_action_bonus', racial), ('effective_dc', dc)))
                outcome = 'success' if roll + racial >= dc else 'failure'
                # Awareness is the Encounter's Being-to-Being relation. A
                # successful discovery of an Object is published through the
                # observer-owned ObjectObservationLedger by observer settlement.
                if outcome == 'success' and target.category == 'being':
                    effects.append(AwarenessEffect(action.id, actor.id, target.id, distance, None))
        else:
            from discovery import HearingConditions, SpottingConditions, discovery_dc, racial_discovery_bonus
            sense = action.data['event_type']
            premise = 'arena_search_accessible' if sense == 'search' else 'arena_audible'
            if sense == 'search' and action.data['spotting_conditions'] != ():
                raise UnsupportedEvaluation('Search has no additional authored modifier table')
            search_tags = target.data.get('tags', {})
            searchable = (search_tags.get(premise) is True
                or target.category == 'object'
                   and search_tags.get('arena_searchable_area') is True)
            if not searchable:
                outcome = 'no_search_access' if sense == 'search' else 'no_audible_evidence'
            else:
                conditions = (HearingConditions(action.data['spotting_conditions'])
                              if sense == 'listen' else None)
                if sense == 'listen' and conditions.impossible:
                    outcome = 'impossible'
                else:
                    roll = action.data['declared_roll']
                    if roll is None:
                        roll = rng.roll('1d20')
                    metadata.append(('roll', roll))
                    base_dc = discovery_dc(target.data['discovery_dc'])
                    adjustment = 0 if conditions is None else conditions.dc_adjustment
                    racial = racial_discovery_bonus(actor.data['race'], sense)
                    dc = base_dc + adjustment
                    metadata.extend((('discovery_dc', base_dc),
                        (f'{sense}_dc_adjustment', adjustment),
                        ('racial_action_bonus', racial), ('effective_dc', dc)))
                    outcome = 'success' if roll + racial >= dc else 'failure'
                    if outcome == 'success' and target.category == 'being':
                        basis = ('search_authored_access_evidence' if sense == 'search'
                                 else 'listen_authored_audibility_evidence')
                        effects.append(AwarenessEffect(action.id, actor.id, target.id,
                                                       distance, None, basis))
    affected = (() if action.target_id is None else (action.target_id,))
    if action.family in ('throw', 'experimental_archery', 'shoot'):
        affected = tuple(dict.fromkeys(affected + tuple(effect.target_id for effect in effects)))
    return ActionProposal(action.id, actor.id, affected,
                          outcome, tuple(effects), metadata=tuple(metadata))


def evaluate_snapshot(snapshot, action_ids=None):
    """Return all-or-nothing proposals/RNG trace; never publish anything.

    Stable native priority then accepted queue order allocates draws. All due
    designated defenses must be included explicitly when requesting a subset.
    Repeating this call allocates from the same frozen initial RNG state.
    """
    if type(snapshot) is not EvaluationSnapshot:
        raise TypeError('expected native EvaluationSnapshot')
    ids = tuple(action_ids) if action_ids is not None else tuple(a.id for a in snapshot.actions.values()
        if a.boundary == snapshot.boundary and a.start < snapshot.boundary
        and a.lifecycle != 'paused')
    if len(set(ids)) != len(ids):
        raise EvaluationIntegrityError('duplicate evaluation identity')
    selected = [snapshot.actions[key] for key in ids]
    for action in selected:
        if action.boundary != snapshot.boundary or action.start >= snapshot.boundary:
            raise EvaluationIntegrityError('Action not due at this evaluation boundary')
        if action.family in ('melee', 'combat'):
            required = {d.id for d in snapshot.actions.values() if d.family == 'defense'
                and d.lifecycle == 'pending' and d.boundary == snapshot.boundary
                and d.data['target_action_id'] == action.id}
            if not required.issubset(ids):
                raise EvaluationIntegrityError('missing explicit designated defense dependency')
    # Assignment is a persisted, no-cost bearer choice, limited at declaration
    # time to attacks known from the preceding round. Unselected or unseen
    # simultaneous attacks receive no passive shield coverage.
    due_attacks = tuple(action for action in snapshot.actions.values()
        if action.boundary == snapshot.boundary and action.lifecycle == 'pending'
        and action.family in ('melee', 'combat')
        and action.data.get('event_type') in ('swing', 'thrust', 'stun', 'subdue'))
    due_projectiles = {identity for identity, entity in snapshot.entities.items()
        if entity.category in ('object', 'weapon')
        and entity.data.get('projectile_status') == 'in_flight'
        and entity.data.get('projectile_target_id') in snapshot.entities
        and entity.data.get('projectile_impact_time') <= snapshot.boundary}
    passive_shield_assignment = {}
    passive_shield_magic_points = {}
    active_block_assignment = {action.data.get('target_action_id'): action.instrument_id
        for action in snapshot.actions.values()
        if action.boundary == snapshot.boundary and action.lifecycle == 'pending'
        and action.family == 'defense' and action.data.get('kind') == 'block'
        and type(action.data.get('target_action_id')) is str
        and type(action.instrument_id) is str}
    for target_id in {action.target_id for action in due_attacks}:
        target = snapshot.entities.get(target_id)
        if target is None:
            continue
        shields = tuple(target.data.get('shields', ()))
        incoming = tuple(action for action in due_attacks
            if action.target_id == target_id and action.actor_id != target_id
            and ('reach' not in action.data
                 or snapshot.melee_status(action)[0] == 'in_reach'))
        rows = [row for row in snapshot.shield_allocations
                if type(row) is tuple and len(row) in (4, 6)
                and row[0] == snapshot.boundary and row[1] == target_id]
        rows_by_shield = {}
        incoming_ids = {item.id for item in incoming}
        incoming_projectile_ids = {identity for identity in due_projectiles
            if snapshot.entity(identity).data.get('projectile_target_id') == target_id}
        eligible_ids = incoming_ids | incoming_projectile_ids
        for row in rows:
            for attack_id, size_points, timing_points in _shield_allocation_entries(row):
                _boundary, _bearer, shield_id = row[:3]
                shield = snapshot.entities.get(shield_id)
                if shield_id not in shields or shield is None:
                    raise EvaluationIntegrityError('passive allocation names a shield not borne at the snapshot')
                capacity = shield.data.get('size')
                if type(capacity) is str and capacity.isdigit():
                    capacity = int(capacity)
                if (type(capacity) not in (int, float) or not math.isfinite(capacity)
                        or capacity <= 0 or int(capacity) != capacity
                        or attack_id not in eligible_ids):
                    raise EvaluationIntegrityError(
                        'passive shield allocation exceeds capacity or names an ineligible attack')
                rows_by_shield.setdefault(shield_id, []).append(attack_id)
                bonus = shield.data.get('magic_bonus')
                if timing_points:
                    raise EvaluationIntegrityError(
                        'passive shield allocation cannot spend timing points without a timed shield Action')
                if size_points + timing_points and (type(bonus) is not int
                        or size_points + timing_points > bonus):
                    raise EvaluationIntegrityError('passive shield magic allocation exceeds authored bonus')
                if attack_id in passive_shield_assignment:
                    raise EvaluationIntegrityError('one incoming attack cannot be assigned to multiple shields')
                passive_shield_assignment[attack_id] = shield_id
                passive_shield_magic_points[attack_id] = (size_points, timing_points)
        for shield_id, allocated in rows_by_shield.items():
            if len(allocated) > int(snapshot.entity(shield_id).data['size']):
                raise EvaluationIntegrityError('passive shield allocation exceeds per-round capacity')
        if (len(shields) > 1 and incoming and not rows
                and any(action.id not in active_block_assignment for action in incoming)):
            raise UnsupportedEvaluation(
                'multiple shields require explicit per-shield allocation before attack outcomes')
        for action in incoming:
            block_shield = active_block_assignment.get(action.id)
            if block_shield is None:
                continue
            if block_shield not in shields:
                raise EvaluationIntegrityError('designated Block shield is not borne at the snapshot')
            assigned = passive_shield_assignment.get(action.id)
            if assigned is not None and assigned != block_shield:
                raise EvaluationIntegrityError(
                    'Active Block and passive allocation cannot assign one attack to different shields')
            passive_shield_assignment[action.id] = block_shield
        if len(shields) == 1 and shields:
            shield_id = shields[0]
            shield = snapshot.entities.get(shield_id)
            if shield is None:
                raise EvaluationIntegrityError('borne shield is absent from the common snapshot')
            capacity = shield.data.get('size')
            if type(capacity) is str and capacity.isdigit():
                capacity = int(capacity)
            if (type(capacity) not in (int, float) or not math.isfinite(capacity)
                    or capacity <= 0 or int(capacity) != capacity):
                raise EvaluationIntegrityError('borne shield has unsupported attack capacity')
            if len(incoming) > capacity and shield_id not in rows_by_shield:
                raise UnsupportedEvaluation(
                    'passive shield capacity exceeded without one persisted bearer allocation')
            if shield_id in rows_by_shield:
                for attack_id in rows_by_shield[shield_id]:
                    passive_shield_assignment[attack_id] = shield_id
    if any(a.family not in ('combat', 'melee', 'object_strike', 'disarm', 'grappling', 'pull', 'end_run', 'defense', 'run', 'spot', 'throw', 'experimental_archery', 'shoot', 'pickup', 'drop', 'ready_weapon', 'shield_equipment', 'ready_preparation', 'delay', 'in_situ') for a in selected):
        raise UnsupportedEvaluation('objective-only declarations require their separate inactive context; complete Action effects remain unsupported')
    pickup_status = {action.id: pickup_eligibility(snapshot, action)
                     for action in selected if action.lifecycle == 'pending'
                     and action.family == 'pickup'}
    drop_status = {action.id: drop_eligibility(snapshot, action)
                   for action in selected if action.lifecycle == 'pending'
                   and action.family == 'drop'}
    ready_status = {action.id: ready_weapon_eligibility(snapshot, action)
                    for action in selected if action.lifecycle == 'pending'
                    and action.family == 'ready_weapon'}
    shield_status = {action.id: shield_equipment_eligibility(snapshot, action)
                     for action in selected if action.lifecycle == 'pending'
                     and action.family == 'shield_equipment'}
    preparation_status = {action.id: ready_preparation_eligibility(snapshot, action)
                    for action in selected if action.lifecycle == 'pending'
                    and action.family == 'ready_preparation'}
    pickup_by_object = {}
    for action in selected:
        if (action.lifecycle == 'pending' and action.family == 'pickup'
                and pickup_status[action.id] is None):
            pickup_by_object.setdefault(action.target_id, []).append(action.id)
    ready_claims = {}
    for action in selected:
        if (action.lifecycle == 'pending' and action.family == 'ready_weapon'
                and ready_status[action.id] is None):
            ready_claims.setdefault((action.actor_id, action.data['hand']), []).append(action.id)
            ready_claims.setdefault(('weapon', action.target_id), []).append(action.id)
    shield_claims = {}
    for action in selected:
        if (action.lifecycle == 'pending' and action.family == 'shield_equipment'
                and shield_status[action.id] is None):
            shield_claims.setdefault((action.actor_id, action.data['hand']), []).append(action.id)
            shield_claims.setdefault(('shield', action.target_id), []).append(action.id)
    preparation_claims = {}
    for action in selected:
        if (action.lifecycle == 'pending' and action.family == 'ready_preparation'
                and preparation_status[action.id] is None):
            preparation_claims.setdefault(action.target_id, []).append(action.id)
    # Revision-14 coupled pole interception. Both attacks use this same
    # frozen snapshot; evaluate a declared prepared-pole attack immediately
    # before its matching charge so the charge's classification is known
    # without publishing either attack's effects first.
    pole_pairs = {}
    pole_charge_pairs = {}
    for charge in selected:
        if (charge.family != 'melee' or charge.lifecycle != 'pending'
                or charge.data.get('charge') is not True):
            continue
        velocity = snapshot.motion_velocities_m_s.get(charge.actor_id)
        target_velocity = snapshot.motion_velocities_m_s.get(charge.target_id, (0.0, 0.0, 0.0))
        if velocity is None:
            continue
        speed = math.dist(velocity, target_velocity) / 0.9144
        if speed < 4.0:
            continue
        for pole in selected:
            if (pole.family != 'melee' or pole.lifecycle != 'pending'
                    or pole.data.get('charge') is True or pole.data.get('event_type') != 'thrust'
                    or pole.actor_id != charge.target_id or pole.target_id != charge.actor_id
                    or pole.instrument_id is None):
                continue
            preparation = snapshot.entity(pole.instrument_id).data.get('ready_preparation')
            if (preparation is None or preparation.get('pole_set') is not True
                    or preparation.get('owner_id') != pole.actor_id
                    or preparation.get('motion') != 'thrust'
                    or preparation.get('completed_at', snapshot.boundary) > pole.start):
                continue
            pole_pairs[pole.id] = (charge.id, speed)
            pole_charge_pairs.setdefault(charge.id, []).append(pole.id)
    rng = _ProvisionalRandom(snapshot.rng_state)
    proposals = []
    defense_effects = []
    ordered = sorted(selected, key=lambda a: (a.priority, a.order))
    # The adopted coupled interaction is declared as one adjudication. Give
    # the set-pole attack the first deterministic draw allocation within its
    # pair even if its declaration followed the charge.
    for pole_id, (charge_id, _speed) in pole_pairs.items():
        pole = next(row for row in ordered if row.id == pole_id)
        charge = next(row for row in ordered if row.id == charge_id)
        if ordered.index(pole) > ordered.index(charge):
            ordered.remove(pole)
            ordered.insert(ordered.index(charge), pole)
    # Physical projectile release samples belong to their Action identities,
    # not the order in which a simultaneous Choice happened to list them.
    # Keep their launch RNG allocation stable across equivalent declarations.
    projectile_slots = [index for index, action in enumerate(ordered)
        if action.lifecycle == 'pending' and action.family in ('shoot', 'throw')]
    projectile_rows = sorted((ordered[index] for index in projectile_slots),
                             key=lambda action: action.id)
    for index, action in zip(projectile_slots, projectile_rows):
        ordered[index] = action
    successful_pole_interceptions = set()
    pull_batch = None
    for action in ordered:
        rng.action_id = action.id
        rng.calculation_rows[action.id] = []
        if action.lifecycle == 'cancelled':
            proposal = ActionProposal(action.id, action.actor_id,
                () if action.target_id is None else (action.target_id,), 'interrupted')
        elif action.family == 'in_situ':
            proposal = _in_situ_position(snapshot, action)
        elif action.family == 'defense':
            proposal = _defense(snapshot, action, rng)
            defense_effects.extend(proposal.defenses)
        elif action.family in ('combat', 'melee'):
            pole_pair = pole_pairs.get(action.id)
            intercepted = (action.id in pole_charge_pairs
                and any(pole_id in successful_pole_interceptions
                        for pole_id in pole_charge_pairs[action.id]))
            proposal = _combat(snapshot, action, rng,
                tuple(d for d in defense_effects if d.strike_id == action.id),
                pole_set_charge=pole_pair is not None,
                pole_charge_speed=None if pole_pair is None else pole_pair[1],
                charge_intercepted=intercepted)
            if pole_pair is not None and proposal.outcome in ('normal', 'critical'):
                successful_pole_interceptions.add(action.id)
        elif action.family == 'object_strike':
            proposal = _object_strike(snapshot, action, rng)
        elif action.family == 'disarm':
            proposal = _disarm(snapshot,action,rng)
        elif action.family == 'grappling':
            proposal = _grappling(snapshot,action,rng,
                tuple(d for d in defense_effects if d.strike_id == action.id))
        elif action.family == 'pull':
            if pull_batch is None:
                pull_batch = _pull_batch(snapshot, [row for row in ordered
                    if row.lifecycle == 'pending' and row.family == 'pull'], rng)
            proposal = pull_batch.get(action.id, ActionProposal(action.id,
                action.actor_id, (action.target_id,), 'unavailable'))
        elif action.family == 'pickup':
            status = pickup_status[action.id]
            if status is not None:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), status)
            elif len(pickup_by_object[action.target_id]) > 1:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), 'contested')
            else:
                effect = PickupEffect(action.id, action.actor_id, action.target_id,
                                      tuple(action.data['hands']))
                proposal = ActionProposal(action.id, action.actor_id,
                    tuple(sorted((action.target_id, action.actor_id), key=str)), 'success', (effect,))
        elif action.family == 'drop':
            status = drop_status[action.id]
            if status is not None:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), status)
            else:
                effect = DropObjectEffect(action.id, action.target_id, action.actor_id,
                                          snapshot.entity(action.actor_id).position.as_tuple())
                proposal = ActionProposal(action.id, action.actor_id,
                    tuple(sorted((action.target_id, action.actor_id), key=str)), 'success', (effect,))
        elif action.family == 'ready_weapon':
            status = ready_status[action.id]
            if status is not None:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), status)
            elif any(len(ready_claims[key]) > 1 for key in (
                    (action.actor_id, action.data['hand']), ('weapon', action.target_id))):
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), 'contested')
            else:
                effect = ReadyWeaponEffect(action.id, action.actor_id, action.target_id,
                                           action.data['hand'])
                proposal = ActionProposal(action.id, action.actor_id,
                    tuple(sorted((action.target_id, action.actor_id), key=str)), 'success', (effect,))
        elif action.family == 'shield_equipment':
            status = shield_status[action.id]
            if status is not None:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), status)
            elif any(len(shield_claims[key]) > 1 for key in (
                    (action.actor_id, action.data['hand']), ('shield', action.target_id))):
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), 'contested')
            else:
                effect = ShieldEquipmentEffect(action.id, action.actor_id,
                    action.target_id, action.data['hand'],
                    action.data['shield_operation'],
                    action.data.get('shield_facing'),
                    (tuple(snapshot.entity(action.actor_id).position.as_tuple())
                     if action.data['shield_operation'] == 'plant'
                     and snapshot.entity(action.actor_id).position is not None else None))
                proposal = ActionProposal(action.id, action.actor_id,
                    tuple(sorted((action.target_id, action.actor_id), key=str)),
                    'success', (effect,))
        elif action.family == 'ready_preparation':
            status = preparation_status[action.id]
            if status is not None:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), status)
            elif len(preparation_claims[action.target_id]) > 1:
                proposal = ActionProposal(action.id, action.actor_id, (action.target_id,), 'contested')
            else:
                effect = ReadyPreparationEffect(action.id, action.actor_id, action.target_id,
                    ('thrust' if action.data['ready_motion'] == 'set pole'
                     else action.data['ready_motion']), action.data['readying_seconds'],
                    action.data['ready_motion'] == 'set pole',
                    action.data.get('nocked_ammunition_id'))
                targets = {action.target_id, action.actor_id}
                if action.data['ready_motion'] == 'load':
                    targets.add(action.data['nocked_ammunition_id'])
                proposal = ActionProposal(action.id, action.actor_id,
                    tuple(sorted(targets, key=str)), 'success', (effect,))
        elif action.family == 'end_run':
            proposal = _end_run(snapshot, action, rng)
        elif action.family == 'delay':
            proposal = ActionProposal(action.id, action.actor_id,
                (), 'success', ())
        elif (action.family == 'shoot'
                and siege_engine_profile_for(snapshot.entity(
                    action.data['launcher_id']).obj_type) is not None):
            proposal = _siege_shoot(snapshot, action, rng)
        else:
            proposal = _activity(snapshot, action, rng)
        if action.family == 'grappling':
            proposal = _attach_contest_calculation(proposal, action, rng)
        if (action.lifecycle == 'pending' and action.instrument_id is not None
                and action.family not in ('ready_preparation', 'ready_weapon', 'delay')):
            instrument = snapshot.entity(action.instrument_id)
            preparation = instrument.data.get('ready_preparation')
            if (instrument.category in ('weapon', 'object', 'armor')
                    and action.family != 'throw' and preparation is not None
                    and preparation.get('owner_id') == action.actor_id):
                consume = ReadyConsumptionEffect(action.id, action.actor_id,
                    action.instrument_id, preparation['ready_action_id'])
                proposal = replace(proposal, target_ids=tuple(sorted(set(proposal.target_ids) | {action.actor_id})),
                                   effects=proposal.effects + (consume,))
        proposals.append(proposal)
    # Adopted revision 36–37: separately declared Grapple actions whose
    # successful same-boundary results prescribe incompatible states of the
    # same control are rerolled as one fixed group, without advancing time or
    # changing any eligibility/modifier inputs from this snapshot.
    by_id = {proposal.action_id: proposal for proposal in proposals}
    control_groups = {}
    for proposal in proposals:
        if proposal.outcome != 'success':
            continue
        action = snapshot.actions[proposal.action_id]
        if action.family != 'grappling':
            continue
        for effect in proposal.effects:
            if type(effect) is GrappleStateEffect and effect.kind == 'control' \
                    and effect.operation in ('establish','transition','release'):
                key=(effect.target_id,effect.state_id)
                signature=(effect.actor_id,effect.operation,effect.position,effect.next_check)
                control_groups.setdefault(key,[]).append((action,signature))
    conflict_groups=[]
    for rows in control_groups.values():
        if len(rows)>1 and len({signature for _action,signature in rows})>1:
            conflict_groups.append(tuple(sorted((action for action,_signature in rows),
                key=lambda action:(action.priority,action.order,action.id))))
    for group in conflict_groups:
        while True:
            rerolled=[]
            for action in group:
                rng.action_id=action.id
                rng.calculation_rows[action.id] = []
                rerolled.append(_attach_contest_calculation(
                    _grappling(snapshot,action,rng), action, rng))
            successes=[proposal for proposal in rerolled if proposal.outcome=='success']
            signatures=[]
            for proposal in successes:
                for effect in proposal.effects:
                    if type(effect) is GrappleStateEffect and effect.kind=='control' \
                            and effect.operation in ('establish','transition','release'):
                        signatures.append((effect.actor_id,effect.operation,effect.position,effect.next_check))
            compatible=len(set(signatures))<=1
            if (len(group)==2 and len(successes)==1) or (len(group)>=3 and successes and compatible):
                by_id.update((proposal.action_id,proposal) for proposal in rerolled)
                break
    proposals=[by_id[proposal.action_id] for proposal in proposals]
    # Preparation is retained until the defender assigns it. Assignment is
    # fixed before the roll; its result follows the ordinary shared attack
    # result and both records publish in the same atomic boundary.
    by_id = {proposal.action_id: proposal for proposal in proposals}
    for defense_action in selected:
        if (defense_action.family != 'defense'
                or defense_action.lifecycle != 'pending'
                or defense_action.data.get('prepared_defense') is None):
            continue
        defense_proposal = by_id.get(defense_action.id)
        if defense_proposal is None or not defense_proposal.defenses:
            continue
        strike_id = defense_action.data['target_action_id']
        strike_proposal = by_id.get(strike_id)
        if strike_proposal is None:
            raise EvaluationIntegrityError('retained defense assignment lacks its same-boundary attack result')
        source_action = snapshot.actions[strike_id]
        landed = (strike_proposal.outcome in ('normal', 'critical', 'fatal')
                  or (source_action.family == 'melee'
                      and source_action.data.get('event_type') == 'feint'
                      and strike_proposal.outcome == 'success'))
        success = not landed
        outcome = ('deflected' if defense_action.data['kind'] == 'parry' else 'evaded') if success else 'failed'
        effect = replace(defense_proposal.defenses[0], success=success)
        skill = defense_practice_skill(defense_action, snapshot.entities)
        practice = PracticeEffect(defense_action.id, defense_action.actor_id, skill, 10)
        by_id[defense_action.id] = replace(defense_proposal,
            outcome=outcome, effects=(practice,), defenses=(effect,))
        attack_effects = tuple(effect if old.source_action_id == defense_action.id else old
                               for old in strike_proposal.defenses)
        by_id[strike_id] = replace(strike_proposal, defenses=attack_effects)
    proposals = [by_id[proposal.action_id] for proposal in proposals]
    # Preserve the one already-authorized random stream as compact native
    # receipt data. This neither draws again nor changes RNG order/outcomes.
    # Deterministic Actions need no receipt entry; their native outcome and
    # effects are the complete no-roll resolution record.
    draws_by_action = {}
    for draw in rng.trace:
        if draw.action_id is not None:
            draws_by_action.setdefault(draw.action_id, []).append(
                (draw.purpose, draw.sides, draw.value))
    proposals = [replace(proposal, metadata=proposal.metadata +
        (('random_draws', tuple(draws_by_action[proposal.action_id])),))
        if proposal.action_id in draws_by_action else proposal
        for proposal in proposals]
    return bind_evaluation_result(snapshot, tuple(proposals), tuple(rng.trace), rng.rng.getstate())


@dataclass(frozen=True)
class RealityAdapterRequest:
    """Future adapter boundary: objective candidate plus observer evidence needed.

    A future batch supplies a shared candidate Reality view, established-fact
    constraints and observer-specific frozen capabilities. It must stage facts,
    evidence, interpretation/testimony, practice and notification intents together.
    No generator/counts/history/completion callback is retained or invoked here.
    """
    action_id: str
    observer_id: str
    subject_id: str
    kind: str
    objective_key: tuple
    requires_shared_candidate: bool = True


def future_reality_request(action):
    from group_observation import ObserveGroupAction
    from history_conversation import AskAboutPastAction
    from activities import SpotAction
    if type(action) not in (ObserveGroupAction, AskAboutPastAction, SpotAction):
        raise UnsupportedEvaluation('not a native Reality inquiry')
    if type(action) is SpotAction:
        if object.__getattribute__(action, '__dict__').get('group_fully_visible') is not True:
            raise UnsupportedEvaluation('ordinary Spot does not declare a shared-Reality request')
        from objective_reality import objective_action_data
        objective_action_data(action)  # checked target type, visibility premise, and owner ledger
    # Do not run native_data's callable rejection: history deliberately stores
    # a generator. Read only primitive declaration fields, never the generator.
    data = object.__getattribute__(action, '__dict__')
    key = (('group-composition', freeze(data['target_id'])) if type(action) is ObserveGroupAction
           or type(action) is SpotAction and data.get('group_fully_visible') is True
           else ('personal-history', freeze(data['target_id']), freeze(data['episode_time']), freeze(data['topic'])))
    return RealityAdapterRequest(freeze(data['id']), freeze(data['actor_id']),
        freeze(data['target_id']), freeze(data['event_type']), key)
