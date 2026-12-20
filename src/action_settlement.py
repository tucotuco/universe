"""Inactive Target-owned candidate reconciliation (Universe 4 Increment 5A).

Consumes already-calculated native effects. No combat calculation, world lookup,
publication, callbacks, RNG draws, practice awards, or persistent history writes.
"""
from collections import Counter
from dataclasses import dataclass, field, fields, replace
import math
import random
from types import MappingProxyType
from spatial.state import CartesianPosition

from action_evaluation import (EvaluationSnapshot, EvaluationResult, ActionView,
    EntityView, ActionProposal, DamageEffect, FatalEffect, ProtectionEffect, DropObjectEffect, DisarmTakeEffect, DisarmLandingPendingEffect, GrappleStateEffect, PositionEffect, InSituPositionEffect,
    PracticeEffect, AwarenessEffect, DefenseEffect, DelayDefenseEffect, EffectIdentity, IdentifiedEffect,
    RandomDraw, ProjectileReleaseEffect, PickupEffect, ReadyWeaponEffect, ShieldEquipmentEffect, ReadyPreparationEffect, ReadyConsumptionEffect, ObjectGripEffect, StunEffect, SubdualEffect, PullMotionEffect, BullRushMotionEffect, BullRushTerminationEffect, UnsupportedEvaluation,
    EvaluationIntegrityError, defense_practice_skill, freeze, position, pickup_eligibility)


class SettlementIntegrityError(EvaluationIntegrityError):
    """The complete candidate cannot be built from these inconsistent inputs."""


@dataclass(frozen=True)
class TargetCandidate:
    """Only this Target projection owns its proposed HP/state/provenance.

    Practice state/history is projected from frozen native inputs.
    Awareness is an observer's projected directed
    relation; it does not migrate the live Encounter's awareness storage.
    """
    target_id: str
    category: str
    starting_hp: int | float
    projected_hp: int | float
    actual_damage: int | float
    fatal_effect_ids: tuple
    incoming: tuple
    outgoing_effect_ids: tuple
    aware_of: frozenset
    practice_state: object = None
    observer_state: object = None

    def effects_from(self, action_id):
        return tuple(row for row in self.incoming if row.identity.source_action_id == action_id)

    @property
    def practice(self):
        return tuple(row for row in self.incoming if type(row.effect) is PracticeEffect)


@dataclass(frozen=True)
class BoundaryCandidate:
    encounter_id: str
    boundary: int
    targets: object
    actions: object
    effects: object
    trace: tuple
    provisional_rng_state: tuple
    practice_validation: str
    schema: str = 'native-target-candidate-v1-inactive'
    ready_for_publication: bool = False
    source_snapshot: object = field(default=None, repr=False, compare=False)
    evaluation: object = field(default=None, repr=False, compare=False)
    observer_reconciliation_complete: bool = False
    publication_dependencies: tuple = ('5B3_observer_evidence_testimony_and_lifecycle',
        'whole_interval_publication_and_recovery', 'checkpoint_replay_compatibility')

    @property
    def coverage(self):
        if self.evaluation is not None and self.evaluation.observer_context is not None and not self.observer_reconciliation_complete:
            return 'core_effects_only'
        return 'native_fragment' if self.source_snapshot is not None and self.source_snapshot.omitted_objective_action_ids else 'complete_supported_batch'

    def target(self, target_id):
        return self.targets[target_id]

    def effects_of(self, action_id):
        return tuple(row for row in self.effects.values() if row.identity.source_action_id == action_id)


_EFFECTS = (DamageEffect, FatalEffect, ProtectionEffect, PracticeEffect, AwarenessEffect, DefenseEffect, DelayDefenseEffect, ProjectileReleaseEffect, PickupEffect, ReadyWeaponEffect, ShieldEquipmentEffect, ReadyPreparationEffect, ReadyConsumptionEffect, DropObjectEffect, DisarmTakeEffect, DisarmLandingPendingEffect, GrappleStateEffect, PositionEffect, InSituPositionEffect, ObjectGripEffect, StunEffect, SubdualEffect, PullMotionEffect, BullRushMotionEffect, BullRushTerminationEffect)
_FAMILIES = frozenset(('combat', 'melee', 'object_strike', 'disarm', 'drop', 'grappling', 'pull', 'end_run', 'defense', 'run', 'spot', 'throw', 'experimental_archery', 'shoot', 'pickup', 'ready_weapon', 'shield_equipment', 'ready_preparation', 'delay', 'in_situ', 'observe_group', 'history_request'))
_ATTACK_OUTCOMES = frozenset(('normal', 'critical', 'stunned', 'stunned_critical', 'stun_failed', 'fatal', 'hit self', 'miss', 'spectacular miss', 'drop weapon'))
_OUTCOMES = {
    'observe_group': frozenset(('unplaced', 'out_of_range', 'success', 'failure')),
    'history_request': frozenset(('unplaced', 'out_of_range', 'not_aware', 'heard')),
    'combat': _ATTACK_OUTCOMES | {'weapon_unavailable', 'touched', 'missed', 'unable_to_act',
        'unplaced', 'out_of_reach', 'blocked', 'uncertain_path', 'unsupported_reach'},
    'melee': _ATTACK_OUTCOMES | {'stun_failed', 'unable_to_act', 'target_down', 'weapon_unavailable',
        'unplaced', 'out_of_reach', 'not_facing', 'blocked', 'uncertain_path',
        'parried', 'dodged', 'success', 'failure', 'ineligible_target', 'insufficient_charge_speed'},
    'object_strike': frozenset(('normal', 'critical', 'broken', 'miss', 'spectacular miss', 'drop weapon',
        'weapon_unavailable', 'unable_to_act', 'unsupported_object', 'attended_object',
        'unplaced', 'out_of_reach', 'blocked', 'uncertain_path','no_prior_second_attack')),
    'disarm': frozenset(('disarmed','disarmed_taken','landing_choice_pending','failure','unable_to_act','weapon_unavailable','not_disarmable','unplaced',
        'out_of_reach','not_facing','blocked','uncertain_path')),
    'defense': frozenset(('ready', 'unable_to_defend', 'no_threat', 'deflected', 'evaded', 'failed', 'blocked', 'yielded', 'no_space')),
    'run': frozenset(('unplaced', 'no_movement', 'success', 'partial')),
    'spot': frozenset(('unplaced', 'unmodeled_target', 'no_clear_path', 'success', 'failure',
                       'no_search_access', 'no_audible_evidence', 'impossible',
                       'no_discoverable_entity')),
    'throw': frozenset(('unplaced', 'unavailable', 'released')),
    'experimental_archery': frozenset(('unavailable', 'unsupported_pairing', 'unsupported_trajectory', 'released')),
    'shoot': frozenset(('unavailable', 'unreachable', 'released')),
    'pickup': frozenset(('unplaced', 'unavailable', 'inaccessible', 'over_capacity', 'too_heavy', 'timing_mismatch',
                         'unknown_weight', 'unknown_capacity', 'unable_to_act',
                         'hands_unavailable', 'two_hands_required', 'unsupported_bulk',
                         'unsupported_contents', 'contested', 'success')),
    'drop': frozenset(('unavailable', 'unplaced', 'success')),
    'ready_weapon': frozenset(('unavailable', 'unable_to_act', 'unsupported_weapon',
                               'hand_unavailable', 'already_ready', 'contested', 'success')),
    'shield_equipment': frozenset(('unavailable', 'unable_to_act', 'unsupported_shield_timing',
        'unsupported_tower_shield', 'unsupported_tower_timing',
        'facing_unavailable', 'position_unknown', 'tower_shield_cannot_be_borne',
        'hand_unavailable', 'already_equipped', 'contested', 'success')),
    'ready_preparation': frozenset(('unavailable', 'unable_to_act', 'unsupported_motion', 'unsupported_pole_set', 'reload_unavailable',
                                    'unsupported_timing', 'unknown_timing', 'no_preparation_required',
                                    'not_applicable', 'preparation_included', 'already_ready', 'hand_unavailable', 'contested', 'success')),
    'delay': frozenset(('success',)),
    'in_situ': frozenset(('success','unable_to_act','unchanged','posture_unknown','must_kneel_first')),
    'pull': frozenset(('unavailable','success','failed','unsupported_object')),
    'end_run': frozenset(('success','failed','unplaced','dexterity_unknown','facing_unknown','size_unknown','target_moved','mover_displaced','unknown_path','occupied_exit','insufficient_movement','movement_unavailable','contested')),
    'grappling': frozenset(('touched_required','touch_required','size_category_unknown','size_limit','wrong_position','out_of_reach','not_facing','blocked','uncertain_path','mass_unknown',
        'unavailable','failed','success','success_pending_displacement','yielded','tower_shield_restricted','shield_unavailable','grip_lost','no_control','not_held','holder_unavailable','hand_unavailable','contested','custody_conflict','capacity_exceeded')),
}
_METADATA = {'combat': ('distance','resolution_parameters'), 'melee': ('distance','relative_charge_speed_yd_s','resolution_parameters'), 'object_strike': ('distance','resolution_parameters'), 'disarm': ('distance','margin','maximum_landing_hexes','resolution_parameters'), 'defense': ('resolution_parameters',), 'run': ('displacement',),
             'in_situ': (),
             'spot': ('path_status', 'roll', 'discovery_dc', 'spotting_dc_adjustment',
                      'search_dc_adjustment', 'listen_dc_adjustment',
                      'racial_action_bonus', 'effective_dc', 'observation_id',
                      'objective_key', 'evidence_kind', 'visible_count'),
             'observe_group': ('skill_level_used', 'roll', 'observation_id', 'objective_key'),
             'history_request': ('account_id', 'objective_key', 'newly_constructed'),
             'pickup': (), 'drop': (), 'ready_weapon': (), 'shield_equipment': (), 'ready_preparation': (), 'delay': (), 'grappling': ('contact_kind','resolution_parameters'), 'pull': ('resolution_parameters',)}
_METADATA['throw'] = ('release_speed_yd_s', 'impact_time', 'accuracy_model', 'dispersion_sigma_degrees', 'dispersion_angle_degrees', 'dispersion_heading_degrees', 'dispersion_quantile_d100')
_METADATA['experimental_archery'] = ('effective_energy_j', 'projectile_mass_kg', 'launch_speed_m_s', 'impact_time')
_METADATA['shoot'] = ('effective_energy_j', 'projectile_mass_kg', 'launch_speed_m_s', 'range_dc_adjustment', 'impact_time', 'accuracy_total', 'accuracy_dc', 'accuracy_success', 'accuracy_outcome', 'failure_margin', 'miss_direction', 'accuracy_model', 'dispersion_sigma_degrees', 'dispersion_angle_degrees', 'dispersion_heading_degrees', 'underdraw_fraction', 'dispersion_quantile_d100', 'underdraw_quantile_d100', 'energy_quantile_d100')
_METADATA['end_run'] = ('rolls','initiator_total','occupant_total','reason','exit_distance_m')
# Every finalized Action receipt may carry the draws already made by the one
# authoritative evaluation stream. An empty tuple means that the Action was
# resolved without randomness; it never causes or authorizes a new draw.
_METADATA = {family: tuple(keys) + ('random_draws',)
             for family, keys in _METADATA.items()}


def _require(condition, reason):
    if not condition:
        raise SettlementIntegrityError(reason)


def _valid_random_draw(draw):
    """Validate exact die rolls and the two native zero-based RNG operations."""
    if (type(draw) is not tuple or len(draw) != 3
            or type(draw[0]) is not str or not draw[0]
            or type(draw[1]) is not int or draw[1] < 1
            or type(draw[2]) is not int):
        return False
    purpose, size, value = draw
    if purpose == 'shield_choice_index' or purpose.startswith('grip_release:'):
        return 0 <= value < size
    return 1 <= value <= size


def _identity(value):
    _require(type(value) is str and bool(value), 'expected nonempty native identity')
    return value


def _number(value, *, nonnegative=False):
    _require(type(value) in (int, float), 'expected native numeric state/contribution')
    _require(type(value) is int or math.isfinite(value), 'non-finite state/contribution')
    _require(not nonnegative or value >= 0, 'negative damage or magnitude is not a supported effect')
    return value


def _tuple(value):
    _require(type(value) is tuple, 'expected immutable native tuple')
    return value


def _mapping(value):
    _require(type(value) in (dict, MappingProxyType), 'opaque lookup is unsupported')
    return value


def _effect(effect):
    if type(effect) not in _EFFECTS:
        raise UnsupportedEvaluation('effect family requires a reviewed candidate adapter')
    # Reconstruct primitive fields; no mutable producer alias or opaque callback.
    values = {f.name: freeze(getattr(effect, f.name)) for f in fields(effect)}
    _identity(values['source_action_id'])
    _identity(values['strike_id'] if type(effect) is DefenseEffect else values['target_id'])
    if type(effect) is PickupEffect:
        _identity(values['object_id'])
    if type(effect) is ReadyWeaponEffect:
        _identity(values['object_id'])
        _require(values['hand'] in ('left hand', 'right hand'), 'unsupported native Ready weapon hand')
    if type(effect) is ShieldEquipmentEffect:
        _identity(values['object_id'])
        _require(values['operation'] in ('don', 'remove', 'plant', 'orient')
                 and ((values['operation'] in ('don', 'remove')
                       and values['hand'] in ('left hand', 'right hand')
                       and values['facing'] is None and values['position'] is None)
                      or (values['operation'] in ('plant', 'orient')
                          and values['hand'] is None
                          and type(values['facing']) is int and 0 <= values['facing'] < 12
                          and ((values['operation'] == 'plant'
                                and type(values['position']) is tuple
                                and len(values['position']) == 3)
                               or (values['operation'] == 'orient'
                                   and values['position'] is None)))),
                 'unsupported native shield equipment transition')
    if type(effect) in (ReadyPreparationEffect, ReadyConsumptionEffect):
        _identity(values['object_id'])
    if type(effect) is ReadyPreparationEffect:
        _require(type(values['motion']) is str and bool(values['motion']) and type(values['pole_set']) is bool
                 and type(values['readying_seconds']) is int and values['readying_seconds'] >= 1
                 and (values.get('nocked_ammunition_id') is None
                      or type(values.get('nocked_ammunition_id')) is str),
                 'unsupported native Ready preparation descriptor')
    if type(effect) is ReadyConsumptionEffect:
        _identity(values['ready_action_id'])
    if type(effect) is DelayDefenseEffect:
        _number(values['defense'], nonnegative=True)
    if type(effect) is ObjectGripEffect:
        for name in ('actor_id','holder_id','state_id'):_identity(values[name])
        _require(values['operation'] in ('establish','transfer','regrip','anchor','release')
                 and values['actor_hand'] in ('left hand','right hand')
                 and values['holder_hand'] in ('left hand','right hand')
                 and (values.get('grip_location_m') is None or
                      type(values['grip_location_m']) in (int,float)
                      and math.isfinite(values['grip_location_m'])
                      and values['grip_location_m'] >= 0),
                 'invalid native Object Grip transition')
    if type(effect) is DropObjectEffect:
        _identity(values['owner_id'])
        _require(type(values['position']) is tuple and len(values['position'])==3,
                 'invalid native disarm landing position')
        for value in values['position']:_number(value)
    if type(effect) is DisarmTakeEffect:
        _identity(values['owner_id']); _identity(values['actor_id'])
        _require(values['hand'] in ('left hand','right hand'),
                 'invalid native Disarm take hand')
    if type(effect) is DisarmLandingPendingEffect:
        _identity(values['owner_id']);_identity(values['actor_id'])
        _require(type(values['margin']) is int and values['margin']>0
                 and type(values['maximum_landing_hexes']) is int
                 and values['maximum_landing_hexes']==values['margin']//3
                 and type(values['origin_position']) is tuple and len(values['origin_position'])==3,
                 'invalid native post-roll Disarm landing request')
        for value in values['origin_position']:_number(value)
    if type(effect) is PositionEffect:
        _identity(values['target_id'])
        _require(type(values['position']) is tuple and len(values['position']) == 3,
                 'invalid native position effect')
        for value in values['position']:_number(value)
    if type(effect) is PullMotionEffect:
        _identity(values['target_id'])
        _require(type(values['velocity_m_s']) is tuple and len(values['velocity_m_s']) == 3,
                 'invalid Pull velocity vector')
        for value in values['velocity_m_s']:_number(value)
        _require(type(values['clipped_action_ids']) is tuple
                 and all(type(value) is str for value in values['clipped_action_ids']),
                 'invalid Pull force clipping receipt')
    if type(effect) is BullRushMotionEffect:
        _identity(values['attacker_id']); _identity(values['target_id'])
        _require(type(values['axis']) is tuple and len(values['axis']) == 3
                 and type(values['attacker_velocity_m_s']) is tuple
                 and len(values['attacker_velocity_m_s']) == 3
                 and type(values['defender_velocity_m_s']) is tuple
                 and len(values['defender_velocity_m_s']) == 3,
                 'invalid Bull Rush momentum vectors')
        for value in values['axis'] + values['attacker_velocity_m_s'] + values['defender_velocity_m_s']:
            _number(value)
        _number(values['attacker_mass_kg'], nonnegative=True)
        _number(values['defender_mass_kg'], nonnegative=True)
        _require(values['attacker_mass_kg'] > 0 and values['defender_mass_kg'] > 0,
                 'Bull Rush masses must be positive')
        _number(values['common_axial_velocity_m_s'])
    if type(effect) is BullRushTerminationEffect:
        _identity(values['attacker_id']); _identity(values['target_id'])
    if type(effect) is InSituPositionEffect:
        _identity(values['target_id'])
        _require(values['kind'] in ('facing','posture'), 'invalid in-situ position effect kind')
        if values['kind'] == 'facing':
            _require(type(values['value']) is int and 0 <= values['value'] < 12,
                     'invalid in-situ facing value')
        else:
            _require(values['value'] in ('standing','kneeling','crouching','lying'),
                     'invalid in-situ posture value')
    if type(effect) is StunEffect:
        _identity(values['source_action_id'])
        _require(type(values['duration_seconds']) is int and values['duration_seconds'] >= 1,
                 'Stun duration must be a positive integer second count')
    if type(effect) is SubdualEffect:
        _identity(values['source_action_id'])
        _require(type(values['amount']) is int and values['amount'] >= 0,
                 'Subdual effect must be a nonnegative integer')
    if type(effect) is ProjectileReleaseEffect:
        _identity(values['attacker_id'])
        _require(type(values['attack_bonus']) is int
            and type(values['range_dc_adjustment']) is int
            and values['range_dc_adjustment'] >= 0
            and type(values['source_moving']) is bool
            and type(values['extra_damage']) is int,
            'invalid targeted projectile attack declaration')
        _require(values['damage_potential'] is None or
            type(values['damage_potential']) is int and values['damage_potential'] > 0
            and type(values['damage_penetration']) is str and bool(values['damage_penetration']),
            'invalid thrown weapon damage profile')
        if (effect.accuracy_model not in (None, 'rayleigh-d100-v1',
                                         'estimated-throw-rayleigh-d100-v1')
                or type(effect.underdraw_fraction) not in (int, float)
                or not math.isfinite(effect.underdraw_fraction)
                or not 0 <= effect.underdraw_fraction <= .10):
            raise SettlementIntegrityError('invalid physical projectile accuracy receipt')
        for value in (effect.dispersion_sigma_degrees,
                      effect.dispersion_angle_degrees,
                      effect.dispersion_heading_degrees):
            if value is not None and (type(value) not in (int, float)
                    or not math.isfinite(value)):
                raise SettlementIntegrityError('invalid projectile dispersion receipt')
        if (effect.dispersion_heading_degrees is not None
                and not 0 <= effect.dispersion_heading_degrees < 360
                or effect.dispersion_angle_degrees is not None
                and effect.dispersion_angle_degrees < 0):
            raise SettlementIntegrityError('projectile dispersion receipt is outside bounds')
        if effect.dispersion_quantile_d100 is not None and (
                type(effect.dispersion_quantile_d100) is not int
                or not 1 <= effect.dispersion_quantile_d100 <= 100):
            raise SettlementIntegrityError('projectile dispersion quantile is outside d100 bounds')
        if (effect.sampled_launch_energy_j is not None
                and (type(effect.sampled_launch_energy_j) not in (int, float)
                     or not math.isfinite(effect.sampled_launch_energy_j)
                     or effect.sampled_launch_energy_j <= 0)
                or effect.energy_quantile_d100 is not None
                and (type(effect.energy_quantile_d100) is not int
                     or effect.energy_quantile_d100 not in range(1, 101))):
            raise SettlementIntegrityError('siege launch-energy receipt is outside bounds')
        if effect.underdraw_quantile_d100 is not None and (
                type(effect.underdraw_quantile_d100) is not int
                or not 1 <= effect.underdraw_quantile_d100 <= 100):
            raise SettlementIntegrityError('projectile underdraw quantile is outside d100 bounds')
    if type(effect) is GrappleStateEffect:
        _identity(values['actor_id']); _identity(values['state_id'])
        _require(values['kind'] in ('grip','control','posture')
                 and values['operation'] in ('establish','maintain','release','transition','set'),
                 'invalid native Grapple state transition')
        if values['position'] is not None:
            _require(values['position'] in ('standing','advantaged_takedown_top',
                'disadvantaged_takedown_bottom','pin_top','pin_bottom','kneeling','prone','lying'),
                'invalid Grapple position/posture value')
        if values['hand'] is not None:
            _require(values['hand'] in ('left hand','right hand'), 'unsupported physical grip hand')
        if values['next_check'] is not None:
            _require(type(values['next_check']) is int and values['next_check'] > 0,
                     'invalid native Grapple check boundary')
    for key in ('component', 'layer', 'skill', 'observed_id', 'basis', 'kind'):
        if key in values:
            _identity(values[key])
    for key in ('amount', 'incoming', 'passed', 'distance', 'max_distance'):
        if key in values:
            if key == 'max_distance' and values[key] is None and type(effect) is AwarenessEffect:
                continue
            _number(values[key], nonnegative=True)
    if 'experience' in values:
        _require(type(values['experience']) is int and values['experience'] >= 0, 'invalid practice award')
    for key in ('eligible', 'success', 'intercepted'):
        if key in values:
            _require(type(values[key]) is bool, 'invalid effect boolean')
    return type(effect)(**values)


def _signature(effect):
    return (type(effect).__name__, tuple(getattr(effect, f.name) for f in fields(effect)))


def _copy_actions(snapshot):
    actions = {}
    for key, view in _mapping(snapshot.actions).items():
        _identity(key)
        _require(type(view) is ActionView, 'invalid frozen Action type')
        _require(_identity(view.id) == key, 'invalid frozen Action identity')
        if type(view.family) is not str or view.family not in _FAMILIES:
            raise UnsupportedEvaluation('unsupported snapshot Action family; no partial fallback')
        _identity(view.actor_id)
        if view.target_id is not None:
            _identity(view.target_id)
        if view.instrument_id is not None:
            _identity(view.instrument_id)
        _number(view.start); _number(view.nominal_end)
        _require(type(view.boundary) is int and view.boundary == math.ceil(view.nominal_end), 'invalid Action boundary')
        _require(type(view.order) is int and view.order >= 0 and type(view.priority) is int, 'invalid native Action order')
        _identity(view.lifecycle)
        _require(view.lifecycle in ('pending', 'paused', 'cancelled', 'finished'), 'unsupported Action lifecycle')
        _require(view.lifecycle in ('cancelled','paused','finished')
            or view.boundary >= snapshot.boundary, 'stale pending Action')
        data = {_identity(k): (position(v) if k in ('start_position','target_position',
            'end_run_exit_position','end_run_origin_position','end_run_target_position')
            else freeze(v)) for k, v in _mapping(view.data).items()}
        actions[key] = replace(view, data=MappingProxyType(data))
    _require(len({a.order for a in actions.values()}) == len(actions), 'ambiguous scheduling order')
    return actions


def _copy_proposal(proposal, actions, entities):
    if type(proposal) is not ActionProposal:
        raise UnsupportedEvaluation('opaque Action proposal')
    _identity(proposal.action_id); _identity(proposal.actor_id)
    _require(proposal.action_id in actions, 'unknown source Action')
    action = actions[proposal.action_id]
    _require(proposal.actor_id == action.actor_id, 'proposal actor does not match declaration')
    _require(type(proposal.outcome) is str, 'opaque outcome')
    if action.lifecycle == 'cancelled':
        targets = () if action.target_id is None else (action.target_id,)
        _require(proposal.outcome == 'interrupted' and _tuple(proposal.target_ids) == targets
                 and all(target in entities for target in targets)
                 and not _tuple(proposal.effects) and not _tuple(proposal.defenses)
                 and not _tuple(proposal.metadata),
                 'interrupted Action must carry only its declared target and no resolution effects')
        return ActionProposal(action.id, action.actor_id, targets, 'interrupted')
    allowed = _OUTCOMES[action.family]
    if action.family == 'melee':
        allowed = (allowed & ({'stunned','stunned_critical','stun_failed','normal','critical','fatal','miss','hit self','spectacular miss','drop weapon',
                              'unable_to_act','target_down','weapon_unavailable','unplaced','out_of_reach','not_facing','blocked','uncertain_path','parried','dodged'}
                   if action.data.get('event_type') == 'stun' else
                   {'normal','critical','fatal','hit self','miss','spectacular miss','drop weapon',
                    'unable_to_act','target_down','weapon_unavailable','unplaced','out_of_reach','not_facing','blocked','uncertain_path','parried','dodged'}
                   if action.data.get('event_type') == 'subdue' else
                   {'success', 'failure', 'unable_to_act', 'target_down',
                              'weapon_unavailable', 'unplaced', 'out_of_reach',
                              'not_facing', 'blocked', 'uncertain_path', 'parried', 'dodged'}
                   if action.data.get('event_type') == 'feint' else
                   allowed & {'normal', 'critical', 'fatal', 'hit self', 'miss',
                              'spectacular miss', 'drop weapon', 'unable_to_act',
                              'target_down', 'weapon_unavailable', 'unplaced',
                              'out_of_reach', 'not_facing', 'blocked',
                              'uncertain_path', 'parried', 'dodged',
                              'ineligible_target', 'grapple_restricted',
                              'insufficient_charge_speed',
                              }))
    _require(proposal.outcome in allowed, 'outcome contradicts native Action family/lifecycle')
    targets = tuple(_identity(k) for k in _tuple(proposal.target_ids))
    _require(len(set(targets)) == len(targets) and all(k in entities for k in targets), 'invalid affected Target reference')
    metadata = freeze(_tuple(proposal.metadata))
    _require(all(type(pair) is tuple and len(pair) == 2 and type(pair[0]) is str for pair in metadata), 'invalid outcome metadata')
    domain_metadata = tuple(pair for pair in metadata
        if pair[0] not in ('random_draws', 'resolution_parameters'))
    if action.family == 'combat' and action.data.get('event_type') == 'touch':
        touch_outcomes = {'touched', 'missed', 'unable_to_act', 'unplaced', 'out_of_reach', 'unsupported_reach', 'unsupported_object', 'blocked', 'uncertain_path'}
        _require(proposal.outcome in touch_outcomes
                 and not proposal.effects and not proposal.defenses,
                 'Touch must resolve only its adopted contact result')
        if proposal.outcome in ('unplaced', 'unable_to_act'):
            _require(domain_metadata == (), 'unplaced Touch must not claim a distance')
        else:
            _require(len(domain_metadata) == 1 and domain_metadata[0][0] == 'distance',
                     'Touch must record only its bounded target distance')
            _number(domain_metadata[0][1], nonnegative=True)
    if action.family == 'melee' and action.data.get('event_type') == 'feint':
        _require(proposal.outcome in ('success', 'failure', 'unable_to_act', 'target_down',
                    'weapon_unavailable', 'unplaced', 'out_of_reach', 'not_facing',
                    'blocked', 'uncertain_path', 'parried', 'dodged')
                 and not proposal.effects,
                 'Feint must resolve its non-damaging attack contract')
        if proposal.outcome == 'unplaced':
            _require(domain_metadata == (), 'unplaced Feint must not claim a distance')
        else:
            _require(len(domain_metadata) == 1 and domain_metadata[0][0] == 'distance',
                     'Feint must record only its bounded target distance')
            _number(domain_metadata[0][1], nonnegative=True)
    if action.family == 'melee' and action.data.get('event_type') == 'coup de grace':
        _require(proposal.outcome in ('critical', 'fatal', 'ineligible_target',
                    'unable_to_act', 'target_down', 'weapon_unavailable', 'unplaced',
                    'out_of_reach', 'not_facing', 'blocked', 'uncertain_path',
                    'parried', 'dodged'), 'unsupported Coup de grace outcome')
        if proposal.outcome == 'unplaced':
            _require(domain_metadata == (), 'unplaced Coup de grace must not claim a distance')
        else:
            _require(len(domain_metadata) == 1 and domain_metadata[0][0] == 'distance',
                     'Coup de grace must record only its bounded target distance')
            _number(domain_metadata[0][1], nonnegative=True)
        if proposal.outcome == 'ineligible_target':
            _require(not proposal.effects and not proposal.defenses,
                     'ineligible Coup de grace has no effects')
    if action.family == 'pull':
        pulls = [effect for effect in proposal.effects
                 if type(effect) is PullMotionEffect]
        _require(len(pulls) == len(proposal.effects) and len(pulls) <= 1
                 and all(effect.source_action_id == action.id
                         and effect.target_id == action.target_id for effect in pulls),
                 'Pull motion effect does not match its source and target')
    if action.family == 'disarm':
        _require(proposal.outcome in ('disarmed','disarmed_taken','landing_choice_pending','failure','unable_to_act','weapon_unavailable','not_disarmable',
            'unplaced','out_of_reach','not_facing','blocked','uncertain_path'),
            'unsupported Disarm outcome')
        drops=[e for e in proposal.effects if type(e) is DropObjectEffect]
        takes=[e for e in proposal.effects if type(e) is DisarmTakeEffect]
        pending=[e for e in proposal.effects if type(e) is DisarmLandingPendingEffect]
        _require(len(drops)==0 and len(pending)==int(proposal.outcome=='landing_choice_pending')
                 and len(takes)==int(proposal.outcome=='disarmed_taken'),
                 'Disarm custody effect does not match its opposed roll')
        if proposal.outcome in ('landing_choice_pending','disarmed_taken','failure'):
            values=dict(metadata)
            _require(type(values.get('margin')) is int
                     and values.get('maximum_landing_hexes')==max(0,values['margin']//3)
                     and ((values['margin']>0) if proposal.outcome in ('landing_choice_pending','disarmed_taken') else values['margin']<=0)
                     and (proposal.outcome!='disarmed_taken' or values['margin']>=5),
                     'Disarm outcome contradicts opposed attack-roll margin')
    if action.family == 'drop':
        _require(proposal.outcome in ('unavailable','unplaced','success'),
                 'unsupported voluntary Drop outcome')
        drops=[e for e in proposal.effects if type(e) is DropObjectEffect]
        _require(len(drops)==int(proposal.outcome=='success'),
                 'voluntary Drop custody effect does not match its outcome')
    if action.family == 'grappling':
        state_effects = [e for e in proposal.effects if type(e) in (GrappleStateEffect,PositionEffect,ObjectGripEffect,BullRushMotionEffect,BullRushTerminationEffect)]
        event = action.data.get('event_type')
        if event == 'trip' and action.lifecycle == 'pending':
            values = dict(metadata)
            contact_kind = action.data.get('trip_contact_kind')
            if contact_kind in ('touch', 'grab', 'strike') and proposal.outcome in ('success', 'failed'):
                _require(values.get('contact_kind') == contact_kind,
                         'Trip receipt does not preserve its qualifying contact source')
            else:
                _require('contact_kind' not in values,
                         'Trip receipt claims unsupported contact provenance')
        rush_members=entities[action.actor_id].data.get('tags',{}).get(
            'universe.native_bull_rush_coupling',{}).get('participant_ids',())
        rush_impulse=(action.data.get('bull_rush_continuation') is not True
            or action.target_id not in rush_members)
        expected_effects = (2 if event == 'grapple' and proposal.outcome == 'success'
            else 1 if event == 'bull rush' and (
                proposal.outcome == 'success_pending_displacement' and rush_impulse
                or proposal.outcome in ('failed','yielded')
                and action.data.get('bull_rush_continuation') is True)
            else 2 if event == 'overrun' and action.data.get('charge_continuation') is True
                      and proposal.outcome == 'success'
            else 1 if ((event in ('hold','grapple escape') and proposal.outcome in ('success','failed'))
                       or (event in ('regrip object','grab','break hold','release grip','grab object','wrest') and proposal.outcome == 'success')
                       or (event == 'grapple' and proposal.outcome == 'failed')
                       or (event in ('trip','overrun') and proposal.outcome == 'success')) else
            2 if event == 'pin' and proposal.outcome == 'success' else
            2 if event in ('takedown','pin') and proposal.outcome == 'success' else
            1 if event == 'reverse' and proposal.outcome == 'success' else 0)
        _require(len(state_effects) == expected_effects,
                 'physical-contact state effect must match the successful native Action')
        _require(len(proposal.effects) == len(state_effects) and not proposal.defenses,
                 'physical-contact Actions have only typed native state effects')
    names = tuple(pair[0] for pair in metadata)
    _require(len(set(names)) == len(names) and set(names).issubset(_METADATA[action.family]), 'unsupported metadata (no Target HP on Actions)')
    for key, value in metadata:
        if key == 'relative_charge_speed_yd_s':
            _number(value, nonnegative=True)
        elif key == 'random_draws':
            _require(type(value) is tuple and all(map(_valid_random_draw, value)),
                     'invalid native Action random-draw trace')
        elif key == 'resolution_parameters':
            _require(type(value) is tuple and all(
                type(item) is tuple and len(item) == 2
                and type(item[0]) is str and bool(item[0])
                and (item[1] is None or type(item[1]) in
                     (str, bool, int, float))
                for item in value), 'invalid native Action calculation parameters')
    effects = tuple(_effect(e) for e in _tuple(proposal.effects))
    defenses = tuple(_effect(d) for d in _tuple(proposal.defenses))
    _require(all(type(d) is DefenseEffect for d in defenses), 'non-defense dependency')
    _require(not any(type(e) is DefenseEffect for e in effects), 'defenses must use dependency channel')
    expected_targets = set(() if action.target_id is None else (action.target_id,))
    if action.family in ('combat', 'melee', 'object_strike', 'disarm', 'drop', 'grappling', 'throw', 'experimental_archery', 'shoot'):
        expected_targets.update(e.target_id for e in effects)
    if action.family == 'pickup':
        expected_targets.update(e.target_id for e in effects)
    if action.family == 'drop':
        expected_targets.update(e.owner_id for e in effects if type(e) is DropObjectEffect)
    if action.family in ('ready_weapon', 'shield_equipment', 'ready_preparation', 'delay', 'in_situ'):
        expected_targets.update(e.target_id for e in effects)
    expected_targets.update(e.nocked_ammunition_id for e in effects
        if type(e) is ReadyPreparationEffect and e.motion == 'load')
    expected_targets.update(e.target_id for e in effects if type(e) is ReadyConsumptionEffect)
    _require(set(targets) == expected_targets, 'affected Target references do not match causal records')
    return ActionProposal(proposal.action_id, proposal.actor_id, tuple(sorted(targets)),
                          proposal.outcome, effects, defenses, tuple(sorted(metadata)))


def _validate_effect(effect, proposal, action, actions, entities, participants, snapshot):
    _require(effect.source_action_id == action.id, 'effect source contradicts owner Action')
    actor = entities[action.actor_id]
    if type(effect) is PullMotionEffect:
        target = entities.get(effect.target_id)
        _require(action.family == 'pull' and action.data.get('event_type') == 'pull'
                 and proposal.outcome == 'success' and target is not None
                 and target.category in ('being','object')
                 and action.target_id == effect.target_id
                 and (target.category != 'object' or any(
                     row[0] == effect.target_id and row[2] == action.actor_id
                     for row in snapshot.pull_object_grips))
                 and len(effect.velocity_m_s) == 3
                 and abs(effect.velocity_m_s[2]) <= 1e-9,
                 'Pull velocity must resolve a receipt-gripped Being or Object target')
        _require(type(effect.coupled_velocities) is tuple
                 and all(type(row) is tuple and len(row) == 2
                     and row[0] in entities and entities[row[0]].category == 'being'
                     and type(row[1]) is tuple and len(row[1]) == 3
                     and abs(row[1][2]) <= 1e-9
                     and any(grip[0] == effect.target_id and grip[2] == row[0]
                             for grip in snapshot.pull_object_grips)
                     and any(member.family == 'pull' and member.target_id == effect.target_id
                             and member.actor_id == row[0] for member in actions.values())
                     for row in effect.coupled_velocities),
                 'coupled Pull velocities must match active Rope Grips')
        for identity in effect.clipped_action_ids:
            member = actions.get(identity)
            _require(member is not None and member.family == 'pull'
                     and member.target_id == effect.target_id,
                     'Pull clipping receipt names an unrelated participant')
        return effect.target_id, ('pull_velocity', action.id, effect.target_id,
                                  effect.velocity_m_s)
    if type(effect) is BullRushMotionEffect:
        coupling=entities[action.actor_id].data.get('tags',{}).get(
            'universe.native_bull_rush_coupling',{})
        members=(coupling.get('participant_ids',())
            if type(coupling) in (dict,MappingProxyType) else ())
        initial_contact=action.data.get('bull_rush_continuation') is not True
        new_member_contact=(action.data.get('bull_rush_continuation') is True
            and effect.target_id not in members)
        _require(action.family == 'grappling' and action.data.get('event_type') == 'bull rush'
                 and (initial_contact or new_member_contact)
                 and proposal.outcome == 'success_pending_displacement'
                 and effect.source_action_id == action.id
                 and effect.attacker_id == action.actor_id
                 and effect.target_id == action.target_id
                 and entities[effect.target_id].category == 'being'
                 and entities[effect.attacker_id].category == 'being',
                 'Bull Rush momentum effect differs from its initial successful contact')
        from action_evaluation import _bull_rush_momentum_effect
        expected = _bull_rush_momentum_effect(snapshot, action)
        _require(expected is not None and _signature(expected) == _signature(effect),
                 'Bull Rush momentum does not conserve adopted axial momentum')
        return effect.target_id, ('bull_rush_momentum', action.id,
                                  effect.attacker_id, effect.target_id,
                                  effect.attacker_velocity_m_s,
                                  effect.defender_velocity_m_s)
    if type(effect) is BullRushTerminationEffect:
        _require(action.family == 'grappling' and action.data.get('event_type') == 'bull rush'
                 and action.data.get('bull_rush_continuation') is True
                 and proposal.outcome in ('failed','yielded')
                 and effect.source_action_id == action.id
                 and effect.attacker_id == action.actor_id
                 and effect.target_id == action.target_id
                 and entities[effect.attacker_id].category == 'being'
                 and entities[effect.target_id].category == 'being',
                 'Bull Rush termination must follow a failed, tied, or yielded continuation')
        return effect.target_id, ('bull_rush_termination', action.id,
                                  effect.attacker_id, effect.target_id)
    if type(effect) is DefenseEffect:
        _identity(effect.strike_id)
        _require(action.family == 'defense' and effect.strike_id == action.data['target_action_id'], 'invalid designated defense source')
        projectile_block = (effect.kind == 'block'
            and effect.strike_id in entities
            and entities[effect.strike_id].data.get('projectile_source_action_id') is not None)
        if projectile_block:
            strike = entities[effect.strike_id]
            _require(strike.data.get('projectile_target_id') == action.actor_id
                and strike.data.get('projectile_attacker_id') == action.target_id
                and strike.data.get('projectile_impact_time') <= snapshot.boundary
                and action.nominal_end == snapshot.boundary
                and effect.eligible and effect.success,
                'projectile Block does not match the arriving observer-known missile')
        else:
            _require(effect.strike_id in actions, 'missing designated strike')
            strike = actions[effect.strike_id]
        bull_rush_yield = (not projectile_block and effect.kind == 'yield' and strike.family == 'grappling'
            and strike.data.get('event_type') == 'bull rush'
            and strike.actor_id == action.target_id and strike.target_id == action.actor_id)
        ordinary_melee_defense = (not projectile_block and strike.family == 'melee'
            and strike.actor_id == action.target_id and strike.target_id == action.actor_id)
        _require(projectile_block or ((bull_rush_yield or ordinary_melee_defense)
            and strike.nominal_end == action.nominal_end),
            'contradictory designated defense relationship')
        _require(effect.kind == action.data['kind'] and effect.kind in ('parry', 'dodge', 'block', 'yield'), 'invalid defense kind')
        _require(type(effect.eligible) is bool and type(effect.success) is bool and (effect.eligible or not effect.success), 'invalid defense eligibility/success')
        expected = ('blocked' if effect.kind == 'block' else
                    'yielded' if effect.kind == 'yield' else
                    'deflected' if effect.kind == 'parry' else 'evaded') if effect.success else 'failed' if effect.eligible else None
        no_effect_outcomes = ('no_threat', 'unable_to_defend', 'no_space')
        _require(proposal.outcome == expected if expected is not None else proposal.outcome in no_effect_outcomes, 'defense outcome contradicts dependency')
        if effect.kind == 'block' and effect.eligible and effect.success:
            _require(action.instrument_id in actor.data.get('shields', ()),
                     'Block does not use the actor’s actually equipped shield')
        if effect.kind == 'yield' and effect.eligible and effect.success:
            start, attacker_start = (action.data.get('start_position'),
                                     action.data.get('target_position'))
            current_distance = snapshot.distance(action.actor_id, action.target_id)
            _require(start is not None and attacker_start is not None
                     and current_distance is not None
                     and current_distance > math.dist(start.as_tuple(), attacker_start.as_tuple()),
                     'Yield is unsupported unless committed movement opens distance from the attacker')
        if effect.eligible and not projectile_block:
            _require(strike.lifecycle == 'pending', 'eligible defense designates interrupted strike')
        return action.actor_id, ('defense', action.id, effect.strike_id)
    _identity(effect.target_id)
    _require(effect.target_id in entities, 'unknown effect recipient')
    recipient = entities[effect.target_id]
    if type(effect) is StunEffect:
        _require(action.family == 'melee' and action.data.get('event_type') == 'stun'
                 and proposal.outcome in ('stunned','stunned_critical') and effect.target_id == action.target_id
                 and recipient.category == 'being'
                 and effect.duration_seconds >= 1,
                 'Stun condition must be a successful declared Stun against a Being')
        return effect.target_id, ('stun_condition', action.id, effect.target_id)
    if type(effect) is SubdualEffect:
        _require(action.family == 'melee' and action.data.get('event_type') == 'subdue'
                 and proposal.outcome in ('normal','critical')
                 and effect.target_id == action.target_id and recipient.category == 'being',
                 'Subdual burden must come from a successful Subdue against a Being')
        return effect.target_id, ('subdual_condition', action.id, effect.target_id)
    if type(effect) is ObjectGripEffect:
        _identity(effect.actor_id); _identity(effect.holder_id); _identity(effect.state_id)
        event = action.data.get('event_type')
        expected_holder_id = (
            action.actor_id
            if event in ('regrip object', 'release grip')
            or event == 'grab object' and action.data.get('pull_object_anchor') is True
            else action.data.get('holder_id'))
        _require(action.family == 'grappling' and event in ('regrip object','grab object','wrest','release grip')
                 and recipient.category in ('object','weapon','armor') and effect.target_id == action.target_id
                 and effect.actor_id == action.actor_id
                 and effect.holder_id == expected_holder_id
                 and effect.actor_hand in ('left hand','right hand')
                 and effect.holder_hand in ('left hand','right hand'),
                 'Object Grip effect differs from its native Object Action')
        expected = ('regrip' if event == 'regrip object' else
                    'release' if event == 'release grip' else
                    'anchor' if action.data.get('pull_object_anchor') is True else
                    'establish' if event == 'grab object' else 'transfer')
        _require(effect.operation == expected and proposal.outcome == 'success'
                 and effect.state_id == (action.id if expected in ('establish','regrip','anchor') else
                    action.data.get('grip_id') if expected == 'release' else action.data.get('object_grip_id')),
                 'Object Grip receipt does not match the declared successful transition')
        return effect.target_id, ('object_grip', action.id, effect.target_id, effect.operation)
    if type(effect) is PositionEffect:
        from action_evaluation import _charge_overrun_destination
        _require(action.family == 'grappling' and action.data.get('event_type') == 'overrun'
                 and action.data.get('charge_continuation') is True
                 and proposal.outcome == 'success' and effect.target_id == action.target_id
                 and recipient.category == 'being'
                 and effect.position == _charge_overrun_destination(snapshot, action),
                 'Charge-Overrun position effect differs from the adopted one-hex landing')
        return effect.target_id, ('charge_overrun_position', action.id, effect.target_id)
    if type(effect) is InSituPositionEffect:
        expected = ('facing' if action.data.get('event_type') == 'change facing'
                    else 'posture' if action.data.get('event_type') == 'change posture'
                    else None)
        _require(action.family == 'in_situ' and expected == effect.kind
                 and proposal.outcome == 'success' and effect.target_id == action.actor_id
                 and recipient.category == 'being',
                 'in-situ position effect differs from its native Action')
        return effect.target_id, ('in_situ_position', action.id, effect.kind)
    if type(effect) is GrappleStateEffect:
        event_type = action.data.get('event_type')
        is_damage_release = (action.family == 'melee'
            and event_type in ('swing','thrust')
            and proposal.outcome in ('normal','critical','fatal')
            and effect.kind == 'grip' and effect.operation == 'release')
        is_failed_initial_grapple_maintenance = (
            action.family == 'grappling' and event_type == 'grapple'
            and proposal.outcome == 'failed' and effect.kind == 'grip'
            and effect.operation == 'maintain'
            and effect.state_id == action.data.get('grip_id')
            and effect.actor_id == action.actor_id
            and effect.target_id == action.target_id
            and effect.next_check == snapshot.boundary + 6)
        is_failed_grapple_escape_maintenance = (
            action.family == 'grappling' and event_type == 'grapple escape'
            and proposal.outcome == 'failed' and effect.kind == 'control'
            and effect.operation == 'maintain'
            and effect.state_id == action.data.get('grapple_id')
            and effect.target_id == action.actor_id
            and effect.actor_id == action.target_id
            and effect.next_check == snapshot.boundary + 6
            and effect.position is None)
        _require((action.family == 'grappling'
                 and (proposal.outcome == 'success'
                      or (event_type == 'hold' and proposal.outcome == 'failed')
                      or is_failed_initial_grapple_maintenance
                      or is_failed_grapple_escape_maintenance)
                 or is_damage_release)
                 and recipient.category == 'being'
                 and effect.target_id in participants
                 and entities[effect.target_id].category == 'being',
                 'Grapple state effect requires a native Being contact Action')
        if action.family == 'grappling' and event_type in ('takedown','reverse','pin'):
            if effect.kind == 'control':
                _require(effect.operation == 'transition' and proposal.outcome == 'success'
                    and effect.state_id == action.data.get('grapple_id')
                    and effect.actor_id == action.actor_id and effect.target_id == action.target_id
                    and effect.next_check == snapshot.boundary+6 and effect.position is not None,
                    'position transition must replace the next existing Grapple check')
            else:
                _require(effect.kind == 'posture' and effect.operation == 'set'
                    and proposal.outcome == 'success' and effect.target_id == action.target_id
                    and effect.position in ('lying','kneeling')
                    and (event_type != 'takedown' or effect.position == ('lying' if action.data.get('grapple_position')=='prone' else 'kneeling')),
                    'position Action posture must match its declared native outcome')
        elif action.family == 'grappling' and event_type == 'trip':
            _require(effect.kind == 'posture' and effect.operation == 'set'
                and effect.target_id == action.target_id and effect.position == 'lying'
                and proposal.outcome == 'success'
                and action.data.get('trip_contact_kind') in ('touch','grab','strike'),
                'Trip requires its recorded successful contact and prone effect')
        elif action.family == 'grappling' and event_type == 'overrun':
            _require(effect.kind == 'posture' and effect.operation == 'set'
                and effect.actor_id == action.actor_id and effect.target_id == action.target_id
                and effect.position == 'lying' and proposal.outcome == 'success'
                and entities[action.actor_id].data.get('posture') == 'standing'
                and entities[action.target_id].data.get('posture') == 'standing',
                'Overrun must be a successful standing contest that leaves its target prone')
        elif is_damage_release:
            grip = next((r for r in snapshot.physical_grips if r[0] == effect.state_id),None)
            body_id = action.actor_id if proposal.outcome == 'hit self' else action.target_id
            actual = sum(row.amount for row in proposal.effects if type(row) is DamageEffect
                         and row.target_id == body_id and row.component in ('body','critical_bypass'))
            _require(grip is not None and grip[1] == effect.actor_id
                     and grip[2] == effect.target_id and entities[body_id].hp > 0
                     and actual > 0 and effect.next_check is None,
                     'damage-induced release lacks positive post-protection HP damage to its holder')
            return effect.target_id, ('grapple_state',action.id,effect.kind,effect.state_id,effect.operation)
        if event_type == 'grab':
            _require(effect.operation == 'establish' and effect.kind == 'grip'
                and effect.source_action_id == action.id and effect.state_id == action.id
                and effect.actor_id == action.actor_id and effect.target_id == action.target_id
                and effect.hand == action.data.get('grab_hand')
                and action.data.get('contact_verified') is True and effect.next_check == snapshot.boundary+6,
                'Grab does not cite the prior successful Touch or native hand/due boundary')
        elif event_type in ('hold','break hold','release grip'):
            grip = next((r for r in snapshot.physical_grips if r[0] == action.data.get('grip_id')),None)
            _require(grip is not None and effect.kind == 'grip' and effect.state_id == grip[0],
                     'Hold transition lacks one exact receipt-backed grip')
            if event_type == 'hold':
                if proposal.outcome == 'success':
                    _require(effect.operation == 'maintain' and effect.actor_id == grip[1]
                        and effect.target_id == grip[2] and effect.next_check == snapshot.boundary+6,
                        'Hold maintenance differs from its individual grip')
                else:
                    _require(proposal.outcome == 'failed' and effect.operation == 'release'
                        and effect.actor_id == grip[1] and effect.target_id == grip[2]
                        and effect.next_check is None,
                        'failed Hold maintenance must release only its individual grip')
            elif event_type == 'break hold':
                _require(effect.operation == 'release' and effect.actor_id == action.actor_id
                    and effect.target_id == action.actor_id and grip[1] == action.target_id
                    and grip[2] == action.actor_id and effect.next_check is None,
                    'Break hold releases anything other than its named physical grip')
            else:
                _require(proposal.outcome == 'success' and effect.operation == 'release'
                    and effect.actor_id == action.actor_id and effect.target_id == action.target_id
                    and grip[1] == action.actor_id and grip[2] == action.target_id
                    and effect.next_check is None,
                    'voluntary release must affect only the acting Being’s named physical Grip')
        elif event_type == 'grapple':
            grip_effect = next((candidate for candidate in proposal.effects
                if type(candidate) is GrappleStateEffect and candidate.kind=='grip'),None)
            grip = next((r for r in snapshot.physical_grips
                if grip_effect is not None and r[0] == grip_effect.state_id),None)
            _require(grip is not None,
                'initial Grapple lacks its separately established prerequisite Grab')
            if effect.kind == 'grip':
                _require(effect.operation == 'maintain' and effect.state_id == grip[0]
                    and effect.actor_id == grip[1] and effect.target_id == grip[2]
                    and effect.next_check == snapshot.boundary+6,
                    'coincident initial Grapple check must replace this grip maintenance')
            else:
                _require(proposal.outcome == 'success' and effect.kind == 'control'
                    and effect.operation == 'establish' and effect.state_id == action.id
                    and effect.actor_id == action.actor_id and effect.target_id == action.target_id
                    and effect.next_check == snapshot.boundary+6,
                    'initial Grapple control lacks its distinct prerequisite Grip')
        elif event_type == 'grapple escape':
            control = next((r for r in snapshot.grapple_controls
                            if r[0] == action.data.get('grapple_id')),None)
            _require(control is not None and effect.kind == 'control'
                and effect.state_id == control[0] and effect.target_id == action.actor_id
                and effect.actor_id == action.target_id,
                'Grapple Escape must refer to its established control')
            if proposal.outcome == 'success':
                _require((effect.operation == 'release' and effect.next_check is None)
                         or (effect.operation == 'transition' and effect.next_check == snapshot.boundary+6
                             and effect.position in ('advantaged_takedown_top','disadvantaged_takedown_bottom','standing')),
                         'successful Escape must apply its adopted position-specific result')
            else:
                _require(proposal.outcome == 'failed' and effect.operation == 'maintain'
                         and effect.next_check == snapshot.boundary+6,
                         'failed Escape must retain control for the next interval')
        return effect.target_id, ('grapple_state',action.id,effect.kind,effect.state_id,effect.operation)
    if type(effect) is PickupEffect:
        _identity(effect.object_id)
        _require(action.family == 'pickup' and proposal.outcome == 'success'
                 and effect.target_id == action.actor_id
                 and effect.object_id == action.target_id
                 and recipient.category == 'being'
                 and entities[effect.object_id].category in ('object', 'weapon', 'armor')
                 and type(effect.hands) is tuple and len(effect.hands) in (1, 2)
                 and len(set(effect.hands)) == len(effect.hands)
                 and set(effect.hands) == set(action.data.get('hands', ())),
                 'Pick up effect does not transfer its declared Object to its actor')
        return effect.target_id, ('pickup', action.id, effect.object_id)
    if type(effect) is DropObjectEffect:
        _identity(effect.owner_id)
        if action.family == 'drop':
            owner = entities.get(effect.owner_id)
            _require(proposal.outcome == 'success' and effect.owner_id == action.actor_id
                and effect.target_id == action.target_id and recipient.category in ('object','weapon','armor')
                and owner is not None and owner.category == 'being'
                and effect.target_id in owner.data.get('held',()) and owner.position is not None
                and effect.position == owner.position.as_tuple(),
                'voluntary Drop differs from its held Object or committed owner position')
            return effect.target_id, ('drop', action.id, effect.target_id, effect.owner_id)
        _require(action.family=='disarm' and proposal.outcome=='disarmed'
            and effect.owner_id==action.target_id and effect.target_id==action.data.get('disarm_weapon_id')
            and recipient.category=='weapon' and entities[effect.owner_id].category=='being'
            and effect.target_id in entities[effect.owner_id].data.get('held',())
            and entities[effect.owner_id].position is not None
            and effect.position==entities[effect.owner_id].position.as_tuple(),
            'Disarm release differs from the frozen target weapon or legal defender hex')
        return effect.target_id,('disarm_drop',action.id,effect.target_id,effect.owner_id)
    if type(effect) is DisarmLandingPendingEffect:
        _identity(effect.owner_id); _identity(effect.actor_id)
        _require(action.family=='disarm' and proposal.outcome=='landing_choice_pending'
            and effect.owner_id==action.target_id and effect.actor_id==action.actor_id
            and effect.target_id==action.data.get('disarm_weapon_id')
            and effect.margin==dict(proposal.metadata).get('margin')
            and effect.maximum_landing_hexes==dict(proposal.metadata).get('maximum_landing_hexes')
            and recipient.category=='weapon' and entities[effect.owner_id].category=='being'
            and effect.target_id in entities[effect.owner_id].data.get('held',())
            and entities[effect.owner_id].position is not None
            and effect.origin_position==entities[effect.owner_id].position.as_tuple(),
            'pending Disarm landing differs from the frozen native weapon or holder')
        return effect.target_id,('disarm_landing_pending',action.id,effect.target_id,effect.actor_id)
    if type(effect) is DisarmTakeEffect:
        _identity(effect.owner_id); _identity(effect.actor_id)
        _require(action.family=='disarm' and proposal.outcome=='disarmed_taken'
            and effect.owner_id==action.target_id and effect.actor_id==action.actor_id
            and effect.target_id==action.data.get('disarm_weapon_id')
            and action.data.get('disarm_hand')==effect.hand
            and effect.hand in ('left hand','right hand')
            and recipient.category=='weapon' and entities[effect.owner_id].category=='being'
            and effect.target_id in entities[effect.owner_id].data.get('held',())
            and entities[effect.actor_id].category=='being'
            and effect.hand in entities[effect.actor_id].data.get('free_hands',()),
            'Disarm take differs from the frozen Weapon, selected hand, or owner')
        values=dict(proposal.metadata)
        _require(type(values.get('margin')) is int and values['margin']>=5,
                 'Disarm take requires a five-point opposed margin')
        return effect.target_id,('disarm_take',action.id,effect.target_id,effect.actor_id,effect.hand)
    if type(effect) is ReadyWeaponEffect:
        _identity(effect.object_id)
        _require(action.family == 'ready_weapon' and proposal.outcome == 'success'
                 and effect.target_id == action.actor_id and effect.object_id == action.target_id
                 and effect.hand == action.data.get('hand') and recipient.category == 'being'
                 and entities[effect.object_id].category == 'weapon',
                 'Ready weapon effect does not match its declared actor, Weapon, and hand')
        from action_evaluation import ready_weapon_eligibility
        _require(ready_weapon_eligibility(snapshot, action) is None,
                 'Ready weapon effect is ineligible in the common snapshot')
        return effect.target_id, ('ready_weapon', action.id, effect.object_id, effect.hand)
    if type(effect) is ShieldEquipmentEffect:
        _identity(effect.object_id)
        _require(action.family == 'shield_equipment' and proposal.outcome == 'success'
                 and effect.target_id == action.actor_id and effect.object_id == action.target_id
                 and effect.hand == action.data.get('hand')
                 and effect.operation == action.data.get('shield_operation')
                 and effect.facing == action.data.get('shield_facing')
                 and ((effect.operation == 'plant'
                       and effect.position is not None
                       and tuple(effect.position) == tuple(snapshot.entity(action.actor_id).position.as_tuple()))
                      or (effect.operation != 'plant' and effect.position is None))
                 and recipient.category == 'being' and entities[effect.object_id].category == 'weapon',
                 'Shield equipment effect differs from its declared Object, hand, facing, or operation')
        from action_evaluation import shield_equipment_eligibility
        _require(shield_equipment_eligibility(snapshot, action) is None,
                 'Shield equipment effect is ineligible in the common snapshot')
        return effect.target_id, ('shield_equipment', action.id, effect.object_id,
                                  effect.hand, effect.operation, effect.facing, effect.position)
    if type(effect) is ReadyPreparationEffect:
        _identity(effect.object_id)
        _require(action.family == 'ready_preparation' and proposal.outcome == 'success'
                 and effect.target_id == action.actor_id and effect.object_id == action.target_id
                 and effect.motion == ('thrust' if action.data.get('ready_motion') == 'set pole'
                                       else action.data.get('ready_motion'))
                 and effect.readying_seconds == action.data.get('readying_seconds')
                 and effect.pole_set == (action.data.get('ready_motion') == 'set pole')
                 and effect.nocked_ammunition_id == action.data.get('nocked_ammunition_id')
                 and recipient.category == 'being'
                 and entities[effect.object_id].category in ('weapon', 'object', 'armor'),
                 'Ready preparation effect does not match its declared actor, Object, and use')
        if entities[effect.object_id].category != 'weapon':
            _require(not effect.pole_set and effect.motion not in ('reload','load','nock','span'),
                     'generic Object Ready cannot invoke weapon-specific preparation')
        if effect.motion == 'span':
            from archery_catalog import profile_for
            profile = profile_for(entities[effect.object_id].obj_type)
            _require(profile is not None and profile.mechanism in
                     ('manual-spanning', 'mechanical-spanning', 'six-bolt-magazine')
                     and not effect.pole_set,
                     'crossbow span effect names a non-spanning launcher')
        from action_evaluation import ready_preparation_eligibility
        _require(ready_preparation_eligibility(snapshot, action) is None,
                 'Ready preparation effect is ineligible in the common snapshot')
        return effect.target_id, ('ready_preparation', action.id, effect.object_id, effect.motion)
    if type(effect) is ReadyConsumptionEffect:
        _identity(effect.object_id); _identity(effect.ready_action_id)
        ready_object_id = (action.data.get('launcher_id')
            if action.family == 'shoot' else action.instrument_id)
        preparation = entities.get(effect.object_id)
        ready = None if preparation is None else preparation.data.get('ready_preparation')
        load = None if preparation is None else preparation.data.get('crossbow_load')
        transferred_loaded_crossbow = (action.family == 'shoot' and ready is not None
            and ready.get('motion') == 'span' and load is not None
            and load.get('ammunition_id') == action.instrument_id)
        _require(action.lifecycle == 'pending' and ready_object_id == effect.object_id
                 and effect.target_id == action.actor_id and recipient.category == 'being'
                 and preparation is not None and preparation.category in ('weapon', 'object', 'armor')
                 and ready is not None
                 and (ready.get('owner_id') == action.actor_id or transferred_loaded_crossbow)
                 and ready.get('ready_action_id') == effect.ready_action_id,
                 'Ready consumption does not match the held weapon used by this Action')
        return effect.target_id, ('ready_consumption', action.id, effect.object_id, effect.ready_action_id)
    if type(effect) is DelayDefenseEffect:
        raise SettlementIntegrityError('Delay cannot create or distribute a defensive allocation')
    if type(effect) is ProjectileReleaseEffect:
        if action.family == 'shoot':
            from archery_catalog import siege_engine_profile_for
            siege = entities.get(action.data.get('launcher_id'))
            siege_profile = (None if siege is None else
                siege_engine_profile_for(siege.obj_type))
            if siege_profile is not None:
                from statistics import NormalDist
                from archery_physics import POUNDS_TO_KILOGRAMS
                from projectile_physics import (perturb_velocity_direction,
                    rayleigh_deviation_degrees)
                from throwing import (aim_drag_free_trajectory_at_point,
                    project_trajectory_from_velocity)
                from spatial.state import CartesianPosition as SiegePosition
                payload = recipient
                crew = tuple(action.data.get('crew_ids', ()))
                q_energy = effect.energy_quantile_d100
                q_angle = effect.dispersion_quantile_d100
                heading = effect.dispersion_heading_degrees
                plan = action.data.get('siege_plan')
                try:
                    mass = payload.data['weight'] * POUNDS_TO_KILOGRAMS
                    z = NormalDist().inv_cdf((q_energy - .5) / 100.0)
                    log_sigma = math.sqrt(math.log1p(
                        siege_profile.relative_energy_sigma ** 2))
                    expected_energy = siege_profile.reference_energy_j * math.exp(
                        log_sigma * z - .5 * log_sigma ** 2)
                    speed = math.sqrt(2.0 * expected_energy / mass)
                    bounds = siege.geometry.bounds(siege.position)
                    release = SiegePosition(siege.position.x, siege.position.y,
                        bounds.maximum.z + .01)
                    aim = SiegePosition(*action.data['aim_position'])
                    _elevation, _azimuth, nominal = aim_drag_free_trajectory_at_point(
                        release_velocity_yd_s=speed / .9144,
                        release_position=release, target_position=aim)
                    lead_skill = actor.data.get('weapon_skills', {}).get('Catapult', 0) or 0
                    accuracy = max(0, int(lead_skill))
                    angle = rayleigh_deviation_degrees(quantile_d100=q_angle,
                        accuracy_points=accuracy) * (.25 / .43)
                    expected_velocity = perturb_velocity_direction(
                        nominal.velocity_m_s, angular_degrees=angle,
                        heading_degrees=heading)
                    actual = project_trajectory_from_velocity(
                        velocity_m_s=expected_velocity, release_position=release,
                        landing_elevation_m=0.0)
                    damage = siege.data.get('attacks', {}).get('R', {}).get('d')
                    penetration = siege.data.get('attacks', {}).get('R', {}).get('p')
                except (AttributeError, KeyError, TypeError, ValueError,
                        OverflowError) as exc:
                    raise SettlementIntegrityError(
                        'siege release cannot be reconstructed from native facts') from exc
                _require(action.target_id is None and action.data.get('aim_mode') == 'fixed'
                    and effect.aim_mode == 'fixed'
                    and effect.intended_target_id is None
                    and effect.aim_position == tuple(action.data['aim_position'])
                    and effect.release_aim_position == tuple(action.data['aim_position'])
                    and effect.accuracy_total is None and effect.accuracy_dc is None
                    and effect.accuracy_success is None and effect.accuracy_outcome is None
                    and effect.sampled_launch_energy_j is not None
                    and math.isclose(effect.sampled_launch_energy_j, expected_energy,
                        rel_tol=1e-13, abs_tol=1e-13)
                    and effect.energy_quantile_d100 in range(1, 101)
                    and q_angle in range(1, 101) and type(heading) in (int, float)
                    and math.isclose(effect.dispersion_angle_degrees, angle,
                        rel_tol=1e-13, abs_tol=1e-13)
                    and effect.dispersion_sigma_degrees == .25 * 2.0 ** (-accuracy / 4.0)
                    and effect.damage_potential == damage
                    and effect.damage_penetration == penetration
                    and effect.release_position == release.as_tuple()
                    and effect.velocity_m_s == actual.velocity_m_s
                    and effect.landing_position == actual.landing_position.as_tuple()
                    and math.isclose(effect.impact_time,
                        action.boundary + actual.flight_time_s,
                        rel_tol=1e-13, abs_tol=1e-13)
                    and payload.category == 'object'
                    and payload.data.get('parent_container_id') == siege.id
                    and len(crew) in (siege_profile.full_crew,
                        siege_profile.minimum_crew)
                    and action.actor_id in crew and len(set(crew)) == len(crew)
                    and plan is not None,
                    'siege release differs from its adopted crew, Location, energy, or trajectory')
                return effect.target_id, ('projectile_release', action.id,
                    action.target_id, effect.aim_mode, effect.aim_position,
                    effect.release_aim_position, None, effect.aim_radius_m,
                    None, None, None, None, None, None)
            from archery_catalog import profile_for, validate_pairing
            from archery_physics import POUNDS_TO_KILOGRAMS, launch_speed_m_s
            from throwing import (aim_drag_free_trajectory_at_point,
                                  project_trajectory_from_velocity)
            from projectile_physics import (rayleigh_deviation_degrees,
                                              perturb_velocity_direction,
                                              half_normal_underdraw_fraction)
            from spatial.state import CartesianPosition as ShootPosition
            bow = entities.get(action.data.get('launcher_id'))
            missile = recipient
            target = entities.get(action.target_id)
            fixed_aim = effect.aim_mode == 'fixed'
            profile = None if bow is None else profile_for(bow.obj_type)
            ballista = profile is not None and profile.mechanism == 'mounted-crew-operated'
            load = None if bow is None else bow.data.get('crossbow_load')
            loaded_crossbow = (profile is not None
                and profile.mechanism in ('manual-spanning', 'mechanical-spanning')
                and load is not None
                and load.get('ammunition_id') == action.instrument_id
                and missile is not None
                and missile.data.get('parent_container_id') == action.data.get('launcher_id'))
            magazine = None if bow is None else bow.data.get('repeating_magazine')
            loaded_repeating = (profile is not None
                and profile.mechanism == 'six-bolt-magazine'
                and magazine is not None and magazine.get('ammunition_ids')
                and magazine['ammunition_ids'][0] == action.instrument_id
                and missile is not None
                and missile.data.get('parent_container_id') == action.data.get('launcher_id'))
            crew_ids = tuple(action.data.get('crew_ids', ()))
            try:
                mass = missile.data['weight'] * POUNDS_TO_KILOGRAMS
                validate_pairing(bow.obj_type, missile.obj_type, mass)
                energy = bow.data.get('archery_energy_j') or profile.energy_j
                speed = launch_speed_m_s(effective_energy_j=energy, projectile_mass_kg_value=mass)
                if ballista:
                    bounds = bow.geometry.bounds(bow.position)
                    release = ShootPosition(bow.position.x, bow.position.y,
                        bounds.maximum.z + .01)
                else:
                    release_height = actor.data.get('height') or actor.data.get('length')
                    release = ShootPosition(actor.position.x, actor.position.y,
                        actor.position.z + release_height * .0254 * .72)
                if (type(effect.release_aim_position) is not tuple
                        or len(effect.release_aim_position) != 3):
                    raise ValueError('Shoot release lacks a frozen aim solution')
                aim = ShootPosition(*effect.release_aim_position)
                _elevation, _azimuth, projection = aim_drag_free_trajectory_at_point(
                    release_velocity_yd_s=speed/.9144, release_position=release,
                    target_position=aim)
                strategy = action.data.get('strategy', {})
                offhand = 0
                if profile.mechanism == 'hand-drawn':
                    from archery_catalog import bow_offhand_attack_adjustment
                    ambidextrous = (actor.data.get('ambidexterity_advantage') is True
                        or (actor.data.get('skills', {}).get('ambidexterity', 0) or 0) > 0)
                    offhand = bow_offhand_attack_adjustment(
                        bow.data['bow_handedness'], actor.data['dominant_hand'],
                        ambidextrous)
                    if offhand is None:
                        raise ValueError('unknown Bow handedness')
                accuracy_points = max(0, strategy.get('attack', 0) + offhand
                    - (action.data.get('multiple_action_priority', 0) or 0))
                if bow.data.get('is_magical') is True:
                    accuracy_points += bow.data.get('magic_bonus') or 0
                sigma = .43 * 2.0 ** (-accuracy_points / 4.0)
                expected_angle = rayleigh_deviation_degrees(
                    quantile_d100=effect.dispersion_quantile_d100,
                    accuracy_points=accuracy_points)
                untrained_bow = (profile.mechanism == 'hand-drawn'
                    and actor.data['weapon_skills'].get(bow.obj_type, 0) == 0)
                if untrained_bow:
                    underdraw_valid = (
                        effect.underdraw_quantile_d100 in range(1, 101)
                        and math.isclose(effect.underdraw_fraction,
                            half_normal_underdraw_fraction(
                                quantile_d100=effect.underdraw_quantile_d100),
                            rel_tol=1e-13, abs_tol=1e-13))
                else:
                    underdraw_valid = (effect.underdraw_quantile_d100 is None
                        and effect.underdraw_fraction == 0)
                dispersed = perturb_velocity_direction(projection.velocity_m_s,
                    angular_degrees=expected_angle,
                    heading_degrees=effect.dispersion_heading_degrees)
                expected_velocity = tuple(value * (1.0-effect.underdraw_fraction)
                    for value in dispersed)
                actual_projection = project_trajectory_from_velocity(
                    velocity_m_s=expected_velocity, release_position=release,
                    landing_elevation_m=0.0)
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                raise SettlementIntegrityError('Shoot release does not match native launcher/ammunition facts') from exc
            if not fixed_aim:
                from action_evaluation import _tracked_observation_prediction
                samples = tuple(action.data.get('observed_target_samples', ()))
                _predicted, predicted_velocity, predicted_acceleration, uncertainty = (
                    _tracked_observation_prediction(samples, action.boundary))
            else:
                samples = ()
                predicted_velocity = predicted_acceleration = (0.0, 0.0, 0.0)
                uncertainty = 0.0
            _require(proposal.outcome == 'released'
                and action.instrument_id == effect.target_id and missile.category == 'object'
                and bow.category == 'weapon'
                and effect.aim_feature_id == action.data.get('aim_feature_id')
                and ((fixed_aim and action.target_id is None
                      and effect.intended_target_id is None
                      and effect.aim_mode == action.data.get('aim_mode') == 'fixed'
                      and effect.aim_position == tuple(action.data.get('aim_position'))
                      and effect.aim_radius_m == action.data.get('aim_radius_m')
                      and effect.accuracy_model == 'rayleigh-d100-v1'
                      and effect.accuracy_total is None and effect.accuracy_dc is None
                      and effect.accuracy_success is None and effect.accuracy_outcome is None
                      and effect.dispersion_quantile_d100 in range(1,101)
                      and math.isclose(effect.dispersion_sigma_degrees, sigma,
                          rel_tol=1e-13, abs_tol=1e-13)
                      and math.isclose(effect.dispersion_angle_degrees, expected_angle,
                          rel_tol=1e-13, abs_tol=1e-13)
                      and effect.dispersion_heading_degrees == int(effect.dispersion_heading_degrees)
                      and underdraw_valid)
                     or (not fixed_aim and target is not None
                      and target.category in ('being', 'object', 'weapon')
                      and effect.aim_mode == 'tracked'
                      and effect.intended_target_id == target.id
                      and effect.aim_position is not None
                      and effect.accuracy_model == 'rayleigh-d100-v1'
                      and effect.accuracy_total is None and effect.accuracy_dc is None
                      and effect.accuracy_success is None and effect.accuracy_outcome is None
                      and effect.dispersion_quantile_d100 in range(1,101)
                      and math.isclose(effect.dispersion_sigma_degrees, sigma,
                          rel_tol=1e-13, abs_tol=1e-13)
                      and math.isclose(effect.dispersion_angle_degrees, expected_angle,
                          rel_tol=1e-13, abs_tol=1e-13)
                      and effect.dispersion_heading_degrees == int(effect.dispersion_heading_degrees)
                      and underdraw_valid
                      and effect.prediction_samples == samples
                      and effect.prediction_velocity == predicted_velocity
                      and effect.prediction_acceleration == predicted_acceleration
                      and effect.prediction_uncertainty_m == uncertainty))
                and ((not ballista and action.data['launcher_id'] in actor.data.get('possessions', ()))
                    or (ballista and len(crew_ids) == 3 and len(set(crew_ids)) == 3
                        and actor.id in crew_ids and bow.position is not None
                        and all(identity in entities and entities[identity].category == 'being'
                            and entities[identity].position is not None
                            and math.dist(entities[identity].position.as_tuple(),
                                bow.position.as_tuple()) <= 1.5 for identity in crew_ids)))
                and (action.instrument_id in actor.data.get('possessions', ())
                    or loaded_crossbow or loaded_repeating)
                and effect.is_missile is True
                and effect.attacker_id == actor.id and effect.release_time == action.boundary
                and effect.velocity_m_s == actual_projection.velocity_m_s
                and effect.release_position == projection.release_position.as_tuple()
                and effect.landing_position == actual_projection.landing_position.as_tuple()
                and math.isclose(effect.impact_time, action.boundary+actual_projection.flight_time_s,
                    rel_tol=1e-13, abs_tol=1e-13),
                'Shoot release differs from its scheduled launcher, target, or frozen trajectory')
            return effect.target_id, ('projectile_release', action.id,
                action.target_id, effect.aim_mode, effect.aim_position,
                effect.release_aim_position, effect.accuracy_total,
                effect.aim_radius_m, effect.accuracy_dc, effect.accuracy_success,
                effect.accuracy_outcome, effect.aim_feature_id,
                effect.failure_margin, effect.miss_direction)
        if action.family == 'experimental_archery':
            from archery_physics import (launch_speed_m_s, projectile_mass_kg,
                                         validate_profile)
            from throwing import project_drag_free_trajectory
            from spatial.state import CartesianPosition as ArcheryPosition
            bow = entities.get(action.target_id)
            profile = None if bow is None else bow.data.get('archery_profile')
            try:
                profile = validate_profile(dict(profile or {}))
                mass = projectile_mass_kg(recipient.data.get('weight'))
                speed = launch_speed_m_s(effective_energy_j=profile['effective_energy_j'],
                                           projectile_mass_kg_value=mass)
                release = ArcheryPosition(actor.position.x, actor.position.y,
                    actor.position.z + profile['release_height_m'])
                projection = project_drag_free_trajectory(
                    release_velocity_yd_s=speed/0.9144, release_position=release,
                    landing_elevation_m=profile['landing_elevation_m'],
                    elevation_degrees=profile['elevation_degrees'],
                    azimuth_degrees=profile['azimuth_degrees'])
            except (TypeError, ValueError, KeyError, AttributeError) as exc:
                raise SettlementIntegrityError('experimental archery lacks explicit native profile or mass') from exc
            _require(proposal.outcome == 'released'
                and action.instrument_id == effect.target_id
                and recipient.category == 'object'
                and profile['ammunition_type'] == recipient.obj_type
                and profile['strength_compatible'] is True
                and action.nominal_end-action.start == profile['preparation_seconds']
                and bow.category == 'weapon'
                and action.target_id in actor.data.get('possessions', ())
                and effect.target_id in actor.data.get('possessions', ())
                and effect.release_time == action.boundary
                and math.isclose(effect.impact_time, action.boundary+projection.flight_time_s,
                                 rel_tol=1e-13, abs_tol=1e-13)
                and effect.release_position == projection.release_position.as_tuple()
                and effect.velocity_m_s == projection.velocity_m_s
                and effect.landing_position == projection.landing_position.as_tuple()
                and effect.landing_elevation_m == profile['landing_elevation_m']
                and effect.intended_target_id is None and effect.is_missile is True
                and effect.damage_potential == bow.data.get('attacks', {}).get('R', {}).get('d')
                and effect.damage_penetration == bow.data.get('attacks', {}).get('R', {}).get('p'),
                'experimental release differs from its explicit launcher, ammunition, or trajectory facts')
            return effect.target_id, ('projectile_release', action.id, effect.target_id)
        from throwing import (maximum_throwable_weight_lb,
                              heavy_load_throw_reference_lb,
                              object_throw_preparation_seconds)
        actor_strength = actor.data.get('abilities', {}).get('STR')
        try:
            maximum_weight = maximum_throwable_weight_lb(actor_strength)
            base_duration = (4 if recipient.category == 'weapon'
                else object_throw_preparation_seconds(actor_strength,
                                                       recipient.data.get('weight')))
            expected_load_reference = heavy_load_throw_reference_lb(actor_strength)
        except (KeyError, TypeError, ValueError) as exc:
            raise SettlementIntegrityError('Throw lacks supported Strength, weight, or timing facts') from exc
        from action_evaluation import _timing_adjustment
        expected_duration = max(1, base_duration -
            _timing_adjustment(action.data.get('strategy', {})))
        _require(action.family == 'throw' and proposal.outcome == 'released'
                 and action.instrument_id == effect.target_id
                 and recipient.category in ('object','weapon'),
                 'projectile release must target its declared Object instrument')
        _require(effect.is_missile is True,
                 'Throw release must publish a physical missile path')
        _require(effect.release_time == action.boundary and effect.impact_time > effect.release_time
                 and action.nominal_end-action.start==expected_duration,
                 'invalid projectile release chronology')
        coup_de_grace = action.data.get('coup_de_grace', False)
        _require(type(coup_de_grace) is bool and effect.coup_de_grace == coup_de_grace,
                 'thrown Coup de grace mode differs from its committed Action')
        if coup_de_grace:
            target = entities.get(action.target_id)
            from action_evaluation import _helpless
            _require(recipient.category == 'weapon' and target is not None
                and target.category == 'being' and target.position is not None
                and math.hypot(actor.position.x-target.position.x,
                               actor.position.y-target.position.y) <= 0.9144
                and target.id in snapshot.awareness.get(actor.id, ())
                and _helpless(target) and not _helpless(actor),
                'thrown Coup de grace requires an aware helpless target within one yard')
        _require(type(effect.release_position) is tuple and len(effect.release_position)==3
                 and type(effect.landing_position) is tuple and len(effect.landing_position)==3
                 and type(effect.velocity_m_s) is tuple and len(effect.velocity_m_s) == 3,
                 'invalid projectile trajectory proposal')
        for value in effect.release_position+effect.landing_position: _number(value)
        _number(effect.landing_elevation_m)
        for value in effect.velocity_m_s: _number(value)
        if actor.position is None or (effect.target_id not in actor.data.get('possessions', ())
                and effect.target_id not in actor.data.get('held', ())):
            raise SettlementIntegrityError('Throw Object is not a positioned available possession')
        _require(type(recipient.data.get('weight')) in (int,float)
            and 0 < recipient.data['weight'] <= maximum_weight,
            'Throw projectile exceeds its adopted maximum-weight limit')
        _require(action.data.get('heavy_load_reference_lb') == expected_load_reference,
            'Throw heavy-load reference differs from its adopted Strength table')
        if recipient.category == 'weapon':
            _require(effect.target_id in actor.data.get('held',())
                and type(recipient.data.get('attacks')) in (dict,MappingProxyType)
                and type(recipient.data['attacks'].get('R')) in (dict,MappingProxyType)
                and recipient.data['attacks']['R'].get('t') == 4
                and recipient.data['attacks']['R'].get('d') == effect.damage_potential
                and recipient.data['attacks']['R'].get('p') == effect.damage_penetration,
                'thrown weapon lacks the supported held four-second range profile')
        else:
            _require(effect.damage_potential is None and effect.damage_penetration == 'B',
                'generic thrown Object cannot substitute weapon damage data')
        from throwing import (release_velocity_yd_s, project_drag_free_trajectory,
                              aim_drag_free_trajectory_or_max_range,
                              project_trajectory_from_velocity)
        from projectile_physics import (THROW_SIGMA_DEGREES,
            rayleigh_deviation_degrees, perturb_velocity_direction)
        height=actor.data.get('height') or actor.data.get('length')
        speed=release_velocity_yd_s(strength=actor.data['abilities']['STR'],
            throw_skill_level=actor.data['skills'].get('throw',0),
            projectile_weight_lb=recipient.data['weight'],
            heavy_load_reference_lb=action.data['heavy_load_reference_lb'],
            height_inches=height,length_inches=actor.data.get('length'),
            size_category=actor.data.get('size_category'))
        release_position=CartesianPosition(actor.position.x,actor.position.y,
            actor.position.z+height*0.0254)
        _require(effect.intended_target_id == action.target_id,
            'targeted Throw release must preserve its selected Being identity')
        if action.target_id is None:
            projected=project_drag_free_trajectory(release_velocity_yd_s=speed,
                release_position=release_position,
                landing_elevation_m=action.data['landing_elevation_m'],
                elevation_degrees=action.data['elevation_degrees'],
                azimuth_degrees=action.data['azimuth_degrees'])
        else:
            target=entities.get(action.target_id)
            _require(target is not None and target.category == 'being'
                and target.position is not None,
                'targeted Throw requires the Being point in the common snapshot')
            _angle,_azimuth,projected=aim_drag_free_trajectory_or_max_range(
                release_velocity_yd_s=speed,release_position=release_position,
                target_position=target.position)
        weapon_skill = (actor.data['weapon_skills'].get(recipient.data.get('original_type'), 0) or 0
                        if recipient.category == 'weapon' else 0)
        held_throw_hands = tuple(hand for hand, held in actor.data.get('body_parts', {}).items()
                                 if hand in ('left hand', 'right hand')
                                 and held == action.instrument_id)
        buckler_throw_penalty = (4 if held_throw_hands and any(
            hand.split()[0] in actor.data.get('buckler_arms', ())
            for hand in held_throw_hands) else 0)
        expected_attack = ((actor.data['skills'].get('throw', 0) or 0) + weapon_skill
            + action.data.get('strategy', {}).get('attack', 0)
            - (action.data.get('multiple_action_priority', 0) or 0)
            - buckler_throw_penalty)
        accuracy_points = max(0, expected_attack)
        sigma = THROW_SIGMA_DEGREES * 2.0 ** (-accuracy_points / 4.0)
        expected_angle = rayleigh_deviation_degrees(
            quantile_d100=effect.dispersion_quantile_d100,
            sigma_degrees=sigma)
        expected_velocity = perturb_velocity_direction(projected.velocity_m_s,
            angular_degrees=expected_angle,
            heading_degrees=effect.dispersion_heading_degrees)
        landing_elevation = (action.data['landing_elevation_m'] if action.target_id is None
                             else entities[action.target_id].position.z)
        projected = project_trajectory_from_velocity(velocity_m_s=expected_velocity,
            release_position=release_position, landing_elevation_m=landing_elevation)
        _require(effect.accuracy_model == 'estimated-throw-rayleigh-d100-v1'
            and effect.underdraw_fraction == 0
            and effect.dispersion_quantile_d100 in range(1, 101)
            and math.isclose(effect.dispersion_sigma_degrees, sigma, rel_tol=1e-13, abs_tol=1e-13)
            and math.isclose(effect.dispersion_angle_degrees, expected_angle,
                rel_tol=1e-13, abs_tol=1e-13)
            and effect.dispersion_heading_degrees == int(effect.dispersion_heading_degrees),
            'Throw dispersion does not match its estimated Rayleigh receipt')
        expected_time=action.boundary+projected.flight_time_s
        _require(effect.release_position==projected.release_position.as_tuple()
            and effect.velocity_m_s==projected.velocity_m_s
            and effect.landing_position==projected.landing_position.as_tuple()
            and math.isclose(effect.impact_time,expected_time,rel_tol=1e-13,abs_tol=1e-13),
            'projectile release contradicts the adopted frozen launch calculation')
        if effect.intended_target_id is not None:
            _require(effect.intended_target_id in entities
                and entities[effect.intended_target_id].category == 'being',
                'targeted projectile must retain a participating Being identity')
        expected_range = 0
        _require(effect.attacker_id == actor.id and effect.attack_bonus == expected_attack
            and effect.range_dc_adjustment == expected_range
            and effect.source_moving == (actor.id in snapshot.moving_ids)
            and effect.extra_damage == action.data.get('strategy', {}).get('extra_damage', 0)
            and effect.damage_penetration == (
                recipient.data['attacks']['R']['p'] if recipient.category == 'weapon' else 'B'),
            'projectile attack inputs differ from the native release snapshot')
        return effect.target_id, ('projectile_release', action.id, effect.target_id)
    if type(effect) in (DamageEffect, FatalEffect, ProtectionEffect):
        allowed_damage_outcomes=('normal','critical','stunned','stunned_critical','hit self','fatal')
        if action.family == 'melee' and action.data.get('event_type') == 'stun':
            allowed_damage_outcomes += ('stun_failed',)
        if action.family=='object_strike' and action.data.get('event_type')=='break weapon':
            allowed_damage_outcomes=allowed_damage_outcomes+('broken',)
        _require(action.family in ('combat', 'melee', 'object_strike') and proposal.outcome in allowed_damage_outcomes, 'damage/protection on an inapplicable Action')
        body_id = action.actor_id if proposal.outcome == 'hit self' else action.target_id
        body = entities[body_id]
        if type(effect) is FatalEffect:
            _require(proposal.outcome == 'fatal' and recipient.category == 'being' and effect.target_id == action.target_id, 'unsupported or contradictory fatal recipient')
            return effect.target_id, ('fatal', action.id, effect.target_id)
        if type(effect) is DamageEffect:
            _number(effect.amount, nonnegative=True)
            _require(effect.component in ('body', 'critical_bypass', 'shield', 'armor', 'object'), 'unsupported damage component')
            layer = effect.component
            if layer == 'object':
                projectile = entities.get(action.instrument_id)
                missile_contact = (action.family == 'shoot'
                    and proposal.outcome == 'released'
                    and projectile is not None
                    and projectile.data.get('projectile_source_action_id') == action.id
                    and projectile.data.get('projectile_impact_outcome') in
                        ('object_contact', 'simultaneous_contact', 'feature_miss_incidental')
                    and effect.target_id in (projectile.data.get('projectile_collision_object_ids')
                        or (projectile.data.get('projectile_collision_object_id'),)))
                valid_target = (effect.target_id == action.target_id if action.data.get('event_type') == 'strike object'
                    else action.data.get('event_type') == 'break weapon' and effect.target_id in
                        (action.instrument_id,action.data.get('break_weapon_id'),
                         actor.data.get('armor_id') if action.data.get('break_unarmed') is True else None)
                        and (effect.target_id in actor.data.get('held',()) or effect.target_id in body.data.get('held',())
                             or effect.target_id == actor.data.get('armor_id')))
                ordinary_object_strike = (action.family == 'object_strike'
                    and proposal.outcome in ('normal','critical','broken') and valid_target)
                held_break_target = (ordinary_object_strike
                    and action.data.get('event_type') == 'break weapon'
                    and recipient.data.get('parent_container_id') in (actor.id, body.id))
                custody_owner_id = recipient.data.get('parent_container_id')
                custody_seen = set()
                while (custody_owner_id is not None and custody_owner_id not in custody_seen
                       and not (custody_owner_id in participants
                                and entities.get(custody_owner_id) is not None
                                and entities[custody_owner_id].category == 'being')):
                    custody_seen.add(custody_owner_id)
                    container = entities.get(custody_owner_id)
                    custody_owner_id = (None if container is None else
                        container.data.get('parent_container_id'))
                custody_owner = entities.get(custody_owner_id) if custody_owner_id is not None else None
                held_object_strike = (ordinary_object_strike
                    and action.data.get('event_type') == 'strike object'
                    and custody_owner_id in participants and custody_owner is not None
                    and custody_owner.category == 'being'
                    and recipient.data.get('is_magical') is not True)
                _require((ordinary_object_strike or missile_contact)
                         and recipient.category in ('object','weapon','armor')
                         and type(recipient.data.get('hardness')) in (int,float)
                         and recipient.data['hardness'] >= 0
                         and (recipient.data.get('parent_container_id') is None
                              or held_break_target or held_object_strike)
                         and recipient.data.get('is_magical') is not True,
                         'Object damage lacks supported target hardness and strike provenance')
                return effect.target_id, ('object_damage', action.id, effect.target_id)
            if layer in ('body', 'critical_bypass'):
                if (action.family == 'object_strike' and action.data.get('event_type') == 'break weapon'
                        and action.data.get('break_unarmed') is True):
                    _require(layer == 'body' and proposal.outcome == 'broken'
                             and effect.target_id == action.actor_id
                             and recipient.category == 'being',
                             'Unarmed Break injury must damage only its breaker')
                    return effect.target_id, ('damage', action.id, effect.target_id, 'body')
                _require(effect.target_id == body_id, 'body/self-hit recipient contradicts Action')
                if layer == 'critical_bypass':
                    _require(proposal.outcome in ('critical', 'stunned_critical', 'fatal'), 'critical bypass on noncritical Action')
            elif layer == 'armor':
                _require(recipient.category == 'armor' and body.data.get('armor_id') == effect.target_id, 'armor recipient is not snapshot protection')
            else:
                _require(recipient.category == 'weapon' and effect.target_id in body.data.get('shields', ()), 'shield recipient is not snapshot protection')
            return effect.target_id, ('damage', action.id, effect.target_id, layer)
        _require(effect.layer in ('shield', 'armor') and type(effect.intercepted) is bool, 'invalid protection contribution')
        _number(effect.incoming, nonnegative=True); _number(effect.passed, nonnegative=True)
        _require(effect.passed <= effect.incoming, 'protection invents damage')
        if effect.layer == 'armor':
            _require(recipient.category == 'armor' and body.data.get('armor_id') == effect.target_id and effect.intercepted, 'invalid armor protection recipient')
        else:
            _require(recipient.category == 'weapon' and effect.target_id in body.data.get('shields', ()), 'invalid shield protection recipient')
        return effect.target_id, ('protection', action.id, effect.target_id, effect.layer)
    _require(effect.target_id == action.actor_id and actor.category == 'being', 'practice/awareness must belong to actor')
    if type(effect) is PracticeEffect:
        _identity(effect.skill)
        _require(type(effect.experience) is int and effect.experience >= 0, 'invalid practice award')
        _require(action.family != 'combat', 'base Action has no native practice adapter')
        if action.family == 'run':
            _require(effect.skill == 'run' and proposal.outcome in ('partial', 'success'), 'invalid Run practice')
        elif action.family == 'observe_group':
            _require(effect.skill == 'spot', 'invalid Group observation practice')
            _require(proposal.outcome in ('success', 'failure'), 'ineligible observation practice')
        elif action.family == 'defense':
            _require(action.data['kind'] in ('parry', 'dodge') and proposal.outcome in ('deflected', 'evaded', 'failed'), 'ineligible defense practice')
            skill = defense_practice_skill(action, entities)
            _require(effect.skill == skill, 'invalid defense practice skill')
        else:
            _require(proposal.outcome in _ATTACK_OUTCOMES | {'parried', 'dodged'}, 'inapplicable strike practice')
            _require(effect.skill == entities[action.instrument_id].data['original_type'], 'invalid strike practice skill')
        return effect.target_id, ('practice', action.id, effect.target_id, effect.skill)
    discovery_success = (action.family == 'spot'
        and action.data.get('event_type') in ('spot', 'search', 'listen')
        and proposal.outcome == 'success')
    _require(type(effect) is AwarenessEffect and ((discovery_success or
        action.family == 'observe_group' and proposal.outcome == 'success')
        or (action.family == 'history_request' and proposal.outcome == 'heard')), 'unsupported awareness effect')
    _identity(effect.observed_id)
    _require(effect.observed_id == action.target_id and effect.observed_id in participants
        and effect.target_id in participants and effect.observed_id != effect.target_id, 'invalid awareness reference')
    _number(effect.distance, nonnegative=True)
    basis = ({'spot':'spot_check_geometric_path',
              'search':'search_authored_access_evidence',
              'listen':'listen_authored_audibility_evidence'}[action.data['event_type']]
             if action.family == 'spot' else
             {'observe_group':'sampled_group_observation',
              'history_request':'heard_account_range_scaffold'}[action.family])
    if action.family == 'spot':
        _require(effect.max_distance is None and effect.basis == basis,
                 'discovery has no adopted fixed distance threshold')
    else:
        _number(effect.max_distance, nonnegative=True)
        _require(effect.max_distance > 0 and effect.distance <= effect.max_distance and effect.basis == basis, 'invalid awareness evidence')
    return effect.target_id, ('awareness', action.id, effect.target_id, effect.observed_id, effect.basis)



def _validate_complete_outcome(proposal, action, entities, snapshot):
    """Validate required typed contributions, without redoing any calculation."""
    effects = proposal.effects
    pickups = [e for e in effects if type(e) is PickupEffect]
    _require(len(pickups) == int(action.family == 'pickup' and proposal.outcome == 'success'),
             'missing/extra native Pick up custody effect')
    ready = [e for e in effects if type(e) is ReadyWeaponEffect]
    _require(len(ready) == int(action.family == 'ready_weapon' and proposal.outcome == 'success'),
             'missing/extra native Ready weapon equipment effect')
    shield_equipment = [e for e in effects if type(e) is ShieldEquipmentEffect]
    _require(len(shield_equipment) == int(action.family == 'shield_equipment' and proposal.outcome == 'success'),
             'missing/extra native shield Don/Remove equipment effect')
    preparations = [e for e in effects if type(e) is ReadyPreparationEffect]
    _require(len(preparations) == int(action.family == 'ready_preparation' and proposal.outcome == 'success'),
             'missing/extra native Ready preparation effect')
    delays = [e for e in effects if type(e) is DelayDefenseEffect]
    _require(not delays, 'Delay cannot create or distribute a defensive allocation')
    drops=[e for e in effects if type(e) is DropObjectEffect]
    _require(len(drops)==int((action.family=='disarm' and proposal.outcome=='disarmed')
                              or (action.family=='drop' and proposal.outcome=='success')),
             'missing/extra native Object custody release')
    takes=[e for e in effects if type(e) is DisarmTakeEffect]
    _require(len(takes)==int(action.family=='disarm' and proposal.outcome=='disarmed_taken'),
             'missing/extra native Disarm take custody transfer')
    pending=[e for e in effects if type(e) is DisarmLandingPendingEffect]
    _require(len(pending)==int(action.family=='disarm' and proposal.outcome=='landing_choice_pending'),
             'missing/extra native Disarm landing request')
    object_grips=[e for e in effects if type(e) is ObjectGripEffect]
    grip_event=action.data.get('event_type')
    grip_target=entities.get(action.target_id)
    expects_object_grip=(action.family=='grappling'
        and grip_event in ('regrip object','grab object','wrest','release grip')
        and proposal.outcome=='success'
        and (grip_event!='release grip'
             or (grip_target is not None
                 and grip_target.category in ('object','weapon','armor'))))
    _require(len(object_grips)==int(expects_object_grip),
             'missing/extra native Object Grip receipt')
    positions=[e for e in effects if type(e) is PositionEffect]
    _require(len(positions)==int(action.family=='grappling'
        and action.data.get('event_type')=='overrun'
        and action.data.get('charge_continuation') is True
        and proposal.outcome=='success'),
        'missing/extra adopted Charge-Overrun position receipt')
    in_situ=[e for e in effects if type(e) is InSituPositionEffect]
    _require(len(in_situ) == int(action.family == 'in_situ' and proposal.outcome == 'success'),
             'missing/extra native in-situ position receipt')
    releases = [e for e in effects if type(e) is ProjectileReleaseEffect]
    _require(len(releases) == int(action.family in ('throw','experimental_archery','shoot') and proposal.outcome == 'released'),
             'missing/extra projectile release contribution')
    practice = [e for e in effects if type(e) is PracticeEffect]
    expected_practice = None
    if action.lifecycle == 'pending':
        if ((action.family == 'melee' and action.data.get('event_type') != 'stun'
                or action.family == 'object_strike'
                    and entities[action.target_id].category == 'being')
                and proposal.outcome in _ATTACK_OUTCOMES | {'parried', 'dodged'}):
            expected_practice = (entities[action.instrument_id].data['original_type'], 10)
        elif (action.family == 'defense' and action.data.get('target_action_id') is not None
              and action.data['kind'] in ('parry', 'dodge')
              and proposal.defenses[0].eligible):
            expected_practice = (defense_practice_skill(action, entities), 10)
        elif action.family == 'observe_group' and proposal.outcome in ('success', 'failure'):
            expected_practice = ('spot', action.data['experience_policy'][proposal.outcome])
        elif action.family == 'run' and proposal.outcome in ('success', 'partial'):
            expected_practice = ('run', action.data['practice_experience'])
    _require(len(practice) == (0 if expected_practice is None else 1), 'missing/extra qualifying practice proposal')
    if expected_practice is not None:
        _require((practice[0].skill, practice[0].experience) == expected_practice, 'practice differs from declared native award')
    awareness = [e for e in effects if type(e) is AwarenessEffect]
    _require(len(awareness) == int((action.family == 'spot' and action.data.get('event_type') in ('spot','search','listen') and proposal.outcome == 'success'
                                   and entities[action.target_id].category == 'being')
        or (action.family == 'observe_group' and proposal.outcome == 'success')
        or (action.family == 'history_request' and proposal.outcome == 'heard')), 'missing/extra Spot awareness')
    damage = [e for e in effects if type(e) is DamageEffect]
    stuns = [e for e in effects if type(e) is StunEffect]
    subduals = [e for e in effects if type(e) is SubdualEffect]
    _require(len(stuns) == int(action.family == 'melee'
        and action.data.get('event_type') == 'stun' and proposal.outcome in ('stunned','stunned_critical')),
        'missing or extra native Stun duration')
    _require(len(subduals) == int(action.family == 'melee'
        and action.data.get('event_type') == 'subdue' and proposal.outcome in ('normal','critical')),
        'missing or extra native Subdual burden')
    fatals = [e for e in effects if type(e) is FatalEffect]
    _require(len(fatals) == int(proposal.outcome == 'fatal'), 'missing/extra fatal effect')
    animated_object_strike=(action.family=='object_strike'
        and entities[action.target_id].category=='being')
    if action.family == 'object_strike' and not animated_object_strike:
        object_impacts=[e for e in damage if e.component == 'object']
        unarmed_break = (action.data.get('event_type') == 'break weapon'
                         and action.data.get('break_unarmed') is True)
        self_injuries=[e for e in damage if e.component == 'body']
        expected = int(proposal.outcome in ('normal','critical','broken'))
        _require(len(object_impacts) >= expected and len(object_impacts) <= expected+1
                 and (not unarmed_break or len(self_injuries) <= 1)
                 and len(effects) == len(object_impacts)+len(self_injuries),
                 'Object strike damage does not match its native outcome')
    if action.family=='disarm' and proposal.outcome=='landing_choice_pending':
        _require(dict(proposal.metadata).get('margin',0)>0
                 and pending[0].target_id==action.data.get('disarm_weapon_id'),
                 'Disarm landing request does not reference its specifically declared weapon')
    if (action.family in ('combat', 'melee') or animated_object_strike) and proposal.outcome in ('normal', 'critical', 'stunned', 'stunned_critical', 'stun_failed', 'hit self'):
        _require(sum(e.component == 'body' for e in damage) == 1, 'missing body contribution')
        _require(sum(e.component == 'critical_bypass' for e in damage) == int(proposal.outcome in ('critical','stunned_critical')), 'missing/extra critical bypass')
        body_id = action.actor_id if proposal.outcome == 'hit self' else action.target_id
        body = entities[body_id]
        shields = [e for e in effects if type(e) is ProtectionEffect and e.layer == 'shield']
        armor = [e for e in effects if type(e) is ProtectionEffect and e.layer == 'armor']
        _require(len(shields) == int(bool(body.data.get('shields', ()))) and len(armor) == int(body.data.get('armor_id') is not None), 'missing/extra native protection contribution')
        actual_body = next(e.amount for e in damage if e.component == 'body')
        if armor:
            _require(armor[0].passed == actual_body, 'armor through-damage contradicts body contribution')
            if shields:
                _require(shields[0].passed == armor[0].incoming, 'shield/armor chain contradicts proposals')
        elif shields:
            _require(shields[0].passed == actual_body, 'shield through-damage contradicts body contribution')
    for protection in (e for e in effects if type(e) is ProtectionEffect):
        impacts = [e for e in damage if e.target_id == protection.target_id and e.component == protection.layer]
        if protection.layer == 'shield':
            if protection.intercepted:
                shield_size = int(entities[protection.target_id].data['size'])
                size_points = 0
                if action.family in ('combat', 'melee', 'throw'):
                    body_id = (proposal.actor_id if proposal.outcome == 'hit self'
                               else action.target_id)
                    block = next((candidate for candidate in snapshot.actions.values()
                        if candidate.family == 'defense'
                        and candidate.data.get('kind') == 'block'
                        and candidate.data.get('target_action_id') == action.id
                        and candidate.instrument_id == protection.target_id), None) \
                        if action.family in ('combat', 'melee') else None
                    if block is not None:
                        size_points = block.data.get('shield_size_points', 0)
                    else:
                        allocation_attack_id = action.id
                        if action.family == 'throw':
                            projectile_ids = [identity for identity, entity in snapshot.entities.items()
                                if entity.data.get('projectile_source_action_id') == action.id]
                            allocation_attack_id = projectile_ids[0] if len(projectile_ids) == 1 else None
                        def allocates(row):
                            if len(row) == 6:
                                return allocation_attack_id in row[3]
                            if row[3] and type(row[3][0]) is tuple:
                                return allocation_attack_id in tuple(entry[0] for entry in row[3])
                            return allocation_attack_id in row[3]
                        allocation = next((row for row in snapshot.shield_allocations
                            if type(row) is tuple and len(row) in (4, 6)
                            and row[0] == snapshot.boundary and row[1] == body_id
                            and protection.target_id == row[2]
                            and allocates(row)), None)
                        if allocation is not None:
                            if len(allocation) == 6:
                                size_points = allocation[4]
                            elif allocation[3] and type(allocation[3][0]) is tuple:
                                size_points = next(entry[1] for entry in allocation[3]
                                    if entry[0] == allocation_attack_id)
                effective_size = max(1, shield_size - size_points)
                expected_hp_loss = max(0, protection.incoming - effective_size)
                shield = entities[protection.target_id]
                weapon = entities.get(action.instrument_id)
                if shield.data.get('is_magical') is True:
                    if weapon is None or weapon.data.get('is_magical') is not True:
                        expected_hp_loss = 0
                    elif (type(shield.data.get('magic_bonus')) is not int
                            or type(weapon.data.get('magic_bonus')) is not int):
                        raise SettlementIntegrityError('magical shield durability lacks numeric bonus facts')
                    elif weapon.data['magic_bonus'] < shield.data['magic_bonus']:
                        expected_hp_loss = 0
                _require(len(impacts) == int(expected_hp_loss > 0)
                         and (not impacts or impacts[0].amount == expected_hp_loss),
                         'shield durability loss differs from ordinary damage in excess of shield size')
            else:
                _require(not impacts, 'an unintercepted attack damages shield durability')
                _require(protection.passed == protection.incoming, 'unintercepted shield changes damage')
        else:
            _require(len(impacts) == int(protection.intercepted), 'missing/extra actual protection impact')
    for impact in (e for e in damage if e.component in ('armor', 'shield')):
        _require(any(type(e) is ProtectionEffect and e.target_id == impact.target_id and e.layer == impact.component for e in effects), 'equipment damage lacks protection provenance')

def _project_hp(starting, rows):
    damage = [row.effect.amount for row in rows if type(row.effect) is DamageEffect]
    # Exact integers remain exact; fsum gives deterministic, accurate float sums.
    try:
        total = sum(damage) if all(type(x) is int for x in damage) else math.fsum(damage)
        fatal_ids = tuple(row.identity for row in rows if type(row.effect) is FatalEffect)
        hp = (min(starting, -10) if fatal_ids else starting) - total
    except (OverflowError, ValueError) as exc:
        raise SettlementIntegrityError('unrepresentable candidate damage total') from exc
    _number(total, nonnegative=True); _number(hp)
    return total, hp, fatal_ids


def reconcile_boundary(snapshot, result):
    """Validate one complete supported evaluation, return a detached candidate.

    Effect IDs are allocated by evaluation, not by reducer enumeration. Mirrored
    defense dependencies must agree with their owning proposal; no reroll or
    recalculation is used to hide contradictions. Failure returns no candidate.
    """
    _require(type(snapshot) is EvaluationSnapshot and type(result) is EvaluationResult, 'native snapshot/result required')
    _require(result.snapshot is snapshot, 'evaluation belongs to a different frozen read boundary')
    _identity(snapshot.encounter_id)
    _require(type(snapshot.boundary) is int and snapshot.boundary > 0, 'invalid candidate boundary')
    _require(type(snapshot.schema) is str and snapshot.schema == 'native-action-proposals-v1-inactive', 'unsupported snapshot schema')
    if any(a.family in ('observe_group', 'history_request') for a in snapshot.actions.values()):
        if result.observer_context is None:
            raise UnsupportedEvaluation('complete observer/lifecycle context is required; no partial fallback')
        from observer_proposals import validate_complete_context
        validate_complete_context(result.observer_context)
        _require(result.observer_context.snapshot is snapshot, 'observer result has different snapshot')
    actions = _copy_actions(snapshot)
    participants = frozenset(_identity(k) for k in _tuple(snapshot.participant_ids))
    entities = {}
    for key, entity in _mapping(snapshot.entities).items():
        _identity(key)
        _require(type(entity) is EntityView, 'invalid Target type')
        _require(_identity(entity.id) == key, 'invalid Target identity')
        _identity(entity.category)
        _require(entity.category in ('being', 'object', 'armor', 'weapon'), 'unsupported Target category')
        _number(entity.hp)
        entities[key] = replace(entity, data=freeze(entity.data))
    _require(participants.issubset(entities), 'unknown participating Target')
    for action in actions.values():
        _require(action.actor_id in participants and entities[action.actor_id].category == 'being', 'unknown/non-Being actor')
        for key in (action.target_id, action.instrument_id):
            _require(key is None or key in entities, 'unknown Action reference')
        if action.family in ('combat', 'melee'):
            _require(action.target_id is not None and (
                entities[action.target_id].category == 'being'
                or action.family == 'combat' and action.data.get('event_type') == 'touch'
                    and entities[action.target_id].category in ('object', 'weapon', 'armor')),
                'non-Being combat adapter remains unsupported')
        if action.family == 'object_strike' and action.data.get('event_type') == 'strike object':
            _require(action.target_id is not None and entities[action.target_id].category in ('being','object','weapon','armor'), 'Strike an object requires a native Object or animated Being target')
        if action.family == 'object_strike' and action.data.get('event_type') == 'break weapon':
            _require(action.target_id is not None and entities[action.target_id].category == 'being', 'Break weapon requires a Being defender')
    due = {key for key, action in actions.items() if action.boundary == snapshot.boundary and action.lifecycle!='paused'}
    _require(all(actions[key].start < snapshot.boundary for key in due), 'due Action has not started')
    proposals = {}
    for raw in _tuple(result.proposals):
        p = _copy_proposal(raw, actions, entities)
        _require(p.action_id not in proposals, 'duplicate Action proposal')
        proposals[p.action_id] = p
    _require(set(proposals) == due, 'complete eligible boundary required; missing/extra Action proposals')
    order = lambda aid: (actions[aid].priority, actions[aid].order, aid)
    owned = {}
    for aid, p in proposals.items():
        action = actions[aid]
        if action.family == 'defense' and action.lifecycle == 'pending':
            preparing = action.data.get('target_action_id') is None and p.outcome == 'ready'
            _require((not p.defenses if preparing else
                      len(p.defenses) == 1 and p.defenses[0].source_action_id == aid),
                     'missing or unexpected owned defense result')
        elif action.family not in ('melee', 'combat'):
            _require(not p.defenses, 'unexpected defense dependency')
        owned[(aid, 'effect')] = p.effects
        owned[(aid, 'defense')] = tuple(d for d in p.defenses if d.source_action_id == aid)
    rows, seen_semantics = {}, set()
    for raw in _tuple(result.identified_effects):
        _require(type(raw) is IdentifiedEffect and type(raw.identity) is EffectIdentity, 'invalid effect envelope')
        key = raw.identity
        _identity(key.encounter_id); _identity(key.source_action_id); _identity(key.channel)
        _require(type(key.boundary) is int and key.encounter_id == snapshot.encounter_id and key.boundary == snapshot.boundary, 'effect from wrong boundary/Encounter')
        _require(key.source_action_id in due and key.channel in ('effect', 'defense') and type(key.slot) is int and key.slot >= 0, 'invalid source/channel/slot')
        _require(key not in rows, 'duplicate effect identity')
        effect = _effect(raw.effect)
        _require((type(effect) is DefenseEffect) == (key.channel == 'defense'), 'effect channel mismatch')
        owner = key.source_action_id
        recipient, semantic = _validate_effect(effect, proposals[owner], actions[owner], actions, entities, participants, snapshot)
        _require(semantic not in seen_semantics, 'duplicate causal contribution under different identities')
        seen_semantics.add(semantic)
        rows[key] = (IdentifiedEffect(EffectIdentity(key.encounter_id, key.boundary, owner, key.channel, key.slot), effect), recipient)
    for (aid, channel), expected in owned.items():
        actual = [row for key, (row, _) in rows.items() if key.source_action_id == aid and key.channel == channel]
        _require({row.identity.slot for row in actual} == set(range(len(expected))), 'missing/extra effect identity slots')
        _require(Counter(_signature(row.effect) for row in actual) == Counter(_signature(e) for e in expected), 'identified effects contradict Action proposal')
    for aid, proposal in proposals.items():
        _validate_complete_outcome(proposal, actions[aid], entities, snapshot)
    eligible_pickups = {}
    for aid in due:
        action = actions[aid]
        if action.family != 'pickup' or action.lifecycle != 'pending':
            continue
        status = pickup_eligibility(snapshot, action)
        if status is None:
            eligible_pickups.setdefault(action.target_id, []).append(aid)
    for aid in due:
        action = actions[aid]
        if action.family != 'pickup' or action.lifecycle != 'pending':
            continue
        status = pickup_eligibility(snapshot, action)
        expected = (status if status is not None else
                    'contested' if len(eligible_pickups[action.target_id]) > 1 else 'success')
        _require(proposals[aid].outcome == expected,
                 'Pick up outcome contradicts same-snapshot eligibility/contention')
    from action_evaluation import ready_weapon_eligibility
    ready_claims = {}
    for aid in due:
        action = actions[aid]
        if action.family == 'ready_weapon' and action.lifecycle == 'pending':
            status = ready_weapon_eligibility(snapshot, action)
            if status is None:
                ready_claims.setdefault((action.actor_id, action.data['hand']), []).append(aid)
                ready_claims.setdefault(('weapon', action.target_id), []).append(aid)
    for aid in due:
        action = actions[aid]
        if action.family != 'ready_weapon' or action.lifecycle != 'pending':
            continue
        status = ready_weapon_eligibility(snapshot, action)
        expected = (status if status is not None else
                    'contested' if any(len(ready_claims[key]) > 1 for key in (
                        (action.actor_id, action.data['hand']), ('weapon', action.target_id)))
                    else 'success')
        _require(proposals[aid].outcome == expected,
                 'Ready weapon outcome contradicts same-snapshot eligibility/contention')
    from action_evaluation import shield_equipment_eligibility
    shield_claims = {}
    for aid in due:
        action = actions[aid]
        if action.family == 'shield_equipment' and action.lifecycle == 'pending':
            if shield_equipment_eligibility(snapshot, action) is None:
                shield_claims.setdefault((action.actor_id, action.data['hand']), []).append(aid)
                shield_claims.setdefault(('shield', action.target_id), []).append(aid)
    for aid in due:
        action = actions[aid]
        if action.family != 'shield_equipment' or action.lifecycle != 'pending':
            continue
        status = shield_equipment_eligibility(snapshot, action)
        expected = (status if status is not None else
                    'contested' if any(len(shield_claims[key]) > 1 for key in (
                        (action.actor_id, action.data['hand']), ('shield', action.target_id)))
                    else 'success')
        _require(proposals[aid].outcome == expected,
                 'Shield operation contradicts common-snapshot hand/Object/facing eligibility')
    from action_evaluation import ready_preparation_eligibility
    preparation_claims = {}
    for aid in due:
        action = actions[aid]
        if action.family == 'ready_preparation' and action.lifecycle == 'pending':
            status = ready_preparation_eligibility(snapshot, action)
            if status is None:
                preparation_claims.setdefault(action.target_id, []).append(aid)
    for aid in due:
        action = actions[aid]
        if action.family != 'ready_preparation' or action.lifecycle != 'pending':
            continue
        status = ready_preparation_eligibility(snapshot, action)
        expected = (status if status is not None else
                    'contested' if len(preparation_claims[action.target_id]) > 1 else 'success')
        _require(proposals[aid].outcome == expected,
                 'Ready preparation outcome contradicts same-snapshot eligibility/contention')
    for aid in due:
        action = actions[aid]
        ready_object_id = (action.data.get('launcher_id')
            if action.family == 'shoot' else action.instrument_id)
        preparation = (None if ready_object_id is None else
                       snapshot.entity(ready_object_id).data.get('ready_preparation'))
        crossbow_load = (None if ready_object_id is None else
                         snapshot.entity(ready_object_id).data.get('crossbow_load'))
        transferred_loaded_crossbow = (action.family == 'shoot' and preparation is not None
            and preparation.get('motion') == 'span' and crossbow_load is not None
            and crossbow_load.get('ammunition_id') == action.instrument_id)
        ready_shoot = (action.family != 'shoot' or preparation is not None and
            ((preparation.get('motion') == 'span') or
             (preparation.get('motion') == 'nock' and
              preparation.get('nocked_ammunition_id') == action.instrument_id)))
        expected = (preparation is not None and action.lifecycle == 'pending'
                    and action.family not in ('ready_preparation', 'ready_weapon', 'delay')
                    and (preparation.get('owner_id') == action.actor_id
                         or transferred_loaded_crossbow)
                    and ready_shoot)
        actual = [effect for effect in proposals[aid].effects
                  if type(effect) is ReadyConsumptionEffect]
        _require(len(actual) == int(expected),
                 'Action proposal omits or invents the applicable Ready consumption')
    # Defense references are not applied twice. Check all due owning outcomes,
    # including failures, against the explicit strike dependencies.
    for aid, p in proposals.items():
        if actions[aid].family not in ('combat', 'melee'):
            continue
        expected = [d for pid, owner in proposals.items() if actions[pid].family == 'defense'
            and actions[pid].lifecycle == 'pending' for d in owner.defenses if d.strike_id == aid]
        _require(Counter(_signature(d) for d in p.defenses) == Counter(_signature(d) for d in expected), 'missing/contradictory designated defense dependency')
        successes = [d for d in expected if d.eligible and d.success]
        combat_defenses = [d for d in successes if d.kind in ('parry', 'dodge')]
        if combat_defenses:
            target = entities[actions[aid].target_id]
            defended_ids = {actions[aid].target_id}
            armor_id = target.data.get('armor_id')
            if armor_id is not None:
                defended_ids.add(armor_id)
            defended_ids.update(target.data.get('shields', ()))
            harmful = any(type(effect) in (DamageEffect, FatalEffect, ProtectionEffect)
                          and effect.target_id in defended_ids for effect in p.effects)
            # A successful Parry/Dodge can coincide with an attack miss or a
            # self-hit; it must prevent effects on the defender, not erase
            # unrelated consequences of the same attack roll.
            _require(p.outcome not in ('normal', 'critical', 'fatal') and not harmful,
                     'successful defense conflicts with attack effects')
        if p.outcome in ('parried', 'dodged'):
            kind = 'parry' if p.outcome == 'parried' else 'dodge'
            _require(any(d.kind == kind for d in combat_defenses), 'defended outcome lacks successful dependency')
    # Canonical presentation order never establishes effect precedence.
    sorted_rows = sorted(rows.values(), key=lambda pair: (order(pair[0].identity.source_action_id), pair[0].identity.channel, pair[0].identity.slot))
    incoming = {key: [] for key in entities}
    outgoing = {key: [] for key in entities}
    awareness = {key: set() for key in entities}
    for observer, targets in _mapping(snapshot.awareness).items():
        _identity(observer)
        _require(observer in participants and entities[observer].category == 'being', 'invalid awareness owner')
        for target in freeze(targets):
            _identity(target)
            _require(target in participants and target != observer, 'invalid snapshot awareness reference')
            awareness[observer].add(target)
    for row, recipient in sorted_rows:
        incoming[recipient].append(row)
        outgoing[actions[row.identity.source_action_id].actor_id].append(row.identity)
        if type(row.effect) is AwarenessEffect:
            awareness[recipient].add(row.effect.observed_id)
    from frozen_practice import project_practice
    targets = {}
    for key in sorted(entities):
        entity = entities[key]
        total, hp, fatals = _project_hp(entity.hp, incoming[key])
        targets[key] = TargetCandidate(key, entity.category, entity.hp, hp, total, fatals,
            tuple(incoming[key]), tuple(outgoing[key]), frozenset(awareness[key]),
            project_practice(snapshot, key, incoming[key], actions, proposals) if entity.category == 'being' else None)
    # Validate/copy the carried provisional context; no simulation draws occur.
    trace = []
    for draw in _tuple(result.trace):
        _require(type(draw) is RandomDraw, 'opaque RNG trace')
        values = {f.name: freeze(getattr(draw, f.name)) for f in fields(draw)}
        _identity(values['action_id'])
        _require(values['action_id'] in due and type(values['purpose']) is str and type(values['sides']) is int and values['sides'] > 0 and type(values['value']) is int, 'invalid provisional trace identity')
        value = values['value']
        _require(0 <= value < values['sides'] if values['purpose'] == 'shield_choice_index' else 1 <= value <= values['sides'], 'provisional draw outside declared range')
        trace.append(RandomDraw(**values))
    rng_state = freeze(_tuple(result.provisional_rng_state))
    try:
        random.Random(0).setstate(rng_state)  # Structural validation only; no draws.
    except (ValueError, TypeError, OverflowError) as exc:
        raise SettlementIntegrityError('invalid provisional RNG state') from exc
    has_practice = any(type(row.effect) is PracticeEffect for row, _ in sorted_rows)
    # Canonicalize Action descriptions too, so producer enumeration order does
    # not alter an otherwise identical candidate or its provenance presentation.
    for aid, proposal in tuple(proposals.items()):
        effects = tuple(row.effect for row, _ in sorted_rows if row.identity.source_action_id == aid and row.identity.channel == 'effect')
        defenses = tuple(sorted(proposal.defenses, key=lambda d: order(d.source_action_id)))
        proposals[aid] = replace(proposal, effects=effects, defenses=defenses)
    return BoundaryCandidate(snapshot.encounter_id, snapshot.boundary, MappingProxyType(targets),
        MappingProxyType({aid: proposals[aid] for aid in sorted(proposals, key=order)}),
        MappingProxyType({row.identity: row for row, _ in sorted_rows}), tuple(trace), rng_state,
        'validated' if has_practice else 'no_practice', source_snapshot=snapshot, evaluation=result,
        publication_dependencies=(('5B3_observer_and_lifecycle_reconciliation','5C_whole_interval_staging_publication_and_recovery','D7_checkpoint_replay_compatibility')
            if result.observer_context is not None else ('5B3_observer_evidence_testimony_and_lifecycle',
                'whole_interval_publication_and_recovery','checkpoint_replay_compatibility')))
