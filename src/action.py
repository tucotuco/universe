#!/usr/bin/env python
# -*- coding: utf-8 -*-

__author__ = "John Wieczorek"
__copyright__ = "Copyright 2024 Rauthiflor LLC"
__version__ = "action.py 2024-03-26T08:36-3:00"

# TODO: Implement drop_weapon()
# TODO: Implement other options in damage_potential()
# TODO: Implement Locations as possible targets
# TODO: Implement Spells as instruments

from transactional_progression import guard_legacy_action
import json
import math

from armor import ArmorInstance
from being import BeingInstance
from event import Event
from object import ObjectInstance
from strategy import Strategy
from utils import roll_dice, get_random_key
from weapon import WeaponInstance
from scheduling import PreparedSchedule

class Action(Event):
    """
    An Event with an ObjectInstance as the actor and an ObjectInstance or Location as an
    optional target.
    """

    def __init__(
        self,
        universe,
        start_time,
        end_time,
        event_type,
        actor_id,
        target_id,
        instrument_id,
        strategy=None,
        location=None,
        name=None,
        parent_event_id=None,
        id=None
    ):
        Event.__init__(
            self,
            universe,
            start_time,
            end_time,
            event_type,
            location,
            name,
            parent_event_id,
            id=id
        )
        self.actor_id = actor_id
        self.target_id = target_id
        self.instrument_id = instrument_id
        self.strategy = strategy or Strategy()
        self.resolution = None  # Set only after successful structured resolution.
        base_duration = (3 if self.event_type == "end-run" else
                         4 if self.event_type == "overrun" else
                         1 if self.event_type in ("bull rush", "pull") else 0)
        self.end_time = self.calculate_end_time(base_duration, self.strategy.timing_adjustment())
        instrument = self.get_instrument()
        if instrument is not None:
            if self.event_type == 'swing':
                self.end_time = self.calculate_end_time(instrument.current.St(), self.strategy.timing_adjustment())
            elif self.event_type == 'thrust':
                self.end_time = self.calculate_end_time(instrument.current.Tt(), self.strategy.timing_adjustment())

    def to_json(self):
        """
        Serialize the Action as JSON.
        """
        guard_legacy_action(self)
        def handle_circular_refs(obj):
            if isinstance(obj, (Universe)):
                return obj.id  # Return only the ID for Universe
            return obj.__dict__

        parent_json = super().to_json()
        data = {
            **json.loads(parent_json),
            "actor_id": self.actor_id,
            "target_id": self.target_id,
            "instrument_id": self.instrument_id,
            "strategy": json.loads(self.strategy.to_json()),
            "resolution": None if self.resolution is None else self.resolution.to_dict()
        }
        return json.dumps(data, indent = 2)

    def prepare_schedule(self, encounter, *, proposed_actions=None, target_action_id=None):
        """Derive a candidate without modifying this Action or the world.

        Encounter invokes only reviewed native implementations. The Encounter
        argument is read-only during preparation, never an extension sandbox.
        """
        if self.event_type in ('change facing', 'change posture'):
            from encounter import Encounter
            from being import BeingInstance
            from hex_facing import validate_facing
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('in-situ position changes require the native transactional Encounter pathway')
            actor = encounter.get_being(self.actor_id)
            if type(actor) is not BeingInstance or actor.id not in encounter.being_list:
                raise ValueError('in-situ position change requires a participating Being')
            if actor.is_helpless() or self.target_id is not None or self.instrument_id is not None:
                raise ValueError('in-situ position change requires an able, unarmed, target-free Being Action')
            if self.end_time - self.start_time != 1:
                raise ValueError('in-situ facing and posture changes take one second')
            if self.event_type == 'change facing':
                facing = object.__getattribute__(self, '__dict__').get('new_facing')
                try:
                    validate_facing(facing)
                except ValueError as exc:
                    raise ValueError('Change facing requires a native 0..11 heading') from exc
                if actor.hex_facing == facing:
                    raise ValueError('Change facing must select a different heading')
            else:
                posture = object.__getattribute__(self, '__dict__').get('new_posture')
                try:
                    actor.validate_posture(posture)
                except ValueError as exc:
                    raise ValueError('Change posture requires a known native posture') from exc
                old_posture = actor.get_posture()
                if posture not in ('standing', 'kneeling', 'crouching', 'lying') or old_posture is None:
                    raise ValueError('Change posture requires a known posture and a supported destination')
                if posture == old_posture:
                    raise ValueError('Change posture must select a different posture')
                if old_posture == 'lying' and posture == 'standing' and (actor.get_skill_level('tumble') or 0) <= 0:
                    raise ValueError('a Being without Tumble must kneel before standing from lying')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'pull':
            from being import BeingInstance
            from object import ObjectInstance
            from pull_physics import unit_horizontal
            actor = encounter.get_being(self.actor_id)
            target = encounter.universe.get_object_by_id(self.target_id)
            direction = object.__getattribute__(self, '__dict__').get('pull_direction')
            willing = object.__getattribute__(self, '__dict__').get('pull_target_willing')
            being_target = type(target) is BeingInstance
            if (encounter.progression_mode != 'transactional'
                    or type(actor) is not BeingInstance
                    or actor.id not in encounter.being_list
                    or actor.get_position() is None or target is None
                    or target is actor or target.get_position() is None
                    or self.end_time - self.start_time != 1):
                raise ValueError('Pull requires a positioned participant and a one-second native Action')
            if being_target:
                if (target.id not in encounter.being_list
                        or type(willing) is not bool):
                    raise ValueError('Being Pull requires an Encounter target and explicit willingness')
                from physical_contact import active_contact_state
                grips, _controls = active_contact_state(encounter)
                if not any(row[1] == actor.id and row[2] == target.id for row in grips):
                    raise ValueError('Pull requires an established physical Grip on its Being target')
            elif type(target) is ObjectInstance:
                if (target.id not in encounter.non_being_object_list
                        or target.parent_container_id is not None
                        or getattr(target.current, 'tags', {}).get('fixed') is True):
                    raise ValueError('Object Pull requires a free, movable Encounter Object')
                from physical_contact import active_pull_object_grip_state
                if not any(row[0] == target.id and row[2] == actor.id
                           for row in active_pull_object_grip_state(encounter)):
                    raise ValueError('Object Pull requires the actor\'s established physical Grip')
            else:
                raise ValueError('Pull target is not a supported Being or Object')
            unit_horizontal(direction)
            from hex_facing import classify_vector, FacingSector
            facing = actor.hex_facing
            try:
                sector = classify_vector(facing, direction)
            except (TypeError, ValueError) as exc:
                raise ValueError('Pull requires a represented puller facing') from exc
            if sector is FacingSector.FRONT:
                raise ValueError('Pull direction must be non-forward relative to the puller\'s facing')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'shoot':
            from activities import ShootAction
            from archery_catalog import ENERGY_TAG, validate_pairing
            from archery_physics import POUNDS_TO_KILOGRAMS
            from being import BeingInstance
            from object import ObjectInstance
            from weapon import WeaponInstance
            if type(self) is not ShootAction or encounter.progression_mode != 'transactional':
                raise ValueError('Shoot requires native transactional progression')
            actor = encounter.get_being(self.actor_id)
            target = encounter.universe.get_object_by_id(self.target_id)
            aim_mode = getattr(self, 'aim_mode', 'tracked')
            aim_position = getattr(self, 'aim_position', None)
            aim_radius_m = getattr(self, 'aim_radius_m', 0.05)
            aim_feature_id = getattr(self, 'aim_feature_id', None)
            launcher_id = getattr(self, 'launcher_id', None)
            launcher = encounter.universe.get_object_by_id(launcher_id)
            missile = encounter.universe.get_object_by_id(self.instrument_id)
            target_is_being = (aim_mode == 'tracked' and type(target) is BeingInstance
                and self.target_id in encounter.being_list)
            target_is_object = (aim_mode == 'tracked' and type(target) in (ObjectInstance, WeaponInstance)
                and self.target_id in encounter.non_being_object_list
                and target.geometry is not None)
            feature_region = None
            if aim_feature_id is not None:
                from archery_features import feature_region_for
                feature_region = (feature_region_for(target, aim_feature_id)
                    if target_is_being else None)
                if (feature_region is not None
                        and actor.id not in feature_region['observer_ids']):
                    feature_region = None
            ledger = (None if actor is None else actor.__dict__.get('_arena_perception_ledger'))
            evidence = (None if ledger is None or ledger.observer_id != self.actor_id else
                next((row for row in ledger.current
                    if row.entity_id == self.target_id and row.observer_id == self.actor_id
                    and row.present_state in ('present', 'ground') and row.position is not None), None))
            target_valid = ((target_is_being or target_is_object)
                    and target is not actor and encounter.is_aware(actor.id, target.id)
                    and target.get_position() is not None and evidence is not None
                    and (aim_feature_id is None or feature_region is not None))
            fixed_valid = (aim_mode == 'fixed' and self.target_id is None
                and type(aim_position) is tuple and len(aim_position) == 3
                and all(type(value) in (int, float) and math.isfinite(value)
                        for value in aim_position)
                and type(aim_radius_m) in (int, float)
                and math.isfinite(aim_radius_m) and aim_radius_m > 0)
            from archery_catalog import profile_for
            profile = None if type(launcher) is not WeaponInstance else profile_for(launcher.current.obj_type)
            from archery_catalog import siege_engine_profile_for, siege_shoot_plan
            siege_profile = (None if type(launcher) is not WeaponInstance else
                siege_engine_profile_for(launcher.current.obj_type))
            if siege_profile is not None:
                from spatial.geometry import AxisAlignedBox, OrientedPanel, Sphere
                crew = tuple(getattr(self, 'crew_ids', ()))
                if (type(actor) is not BeingInstance or not fixed_valid
                        or actor.get_position() is None
                        or launcher_id not in encounter.non_being_object_list
                        or launcher.parent_container_id is not None
                        or launcher.get_position() is None
                        or type(launcher.geometry) not in (AxisAlignedBox, OrientedPanel, Sphere)
                        or type(missile) is not ObjectInstance
                        or self.instrument_id not in encounter.non_being_object_list
                        or missile.parent_container_id != launcher_id
                        or missile.get_position() is not None):
                    raise ValueError('siege Shoot requires a represented ground engine, contained Object payload and fixed Location aim')
                try:
                    plan = siege_shoot_plan(encounter.universe, launcher,
                        aim_position, len(crew))
                except (TypeError, ValueError) as exc:
                    raise ValueError(str(exc)) from exc
                if (len(set(crew)) != len(crew) or self.actor_id not in crew
                        or self.end_time - self.start_time != plan['duration_seconds']):
                    raise ValueError('siege Shoot crew or combined aim/preparation timing differs from its adopted profile')
                for crew_id in crew:
                    member = encounter.get_being(crew_id)
                    if (type(member) is not BeingInstance or member.get_position() is None
                            or member.is_helpless()
                            or math.dist(member.get_position().as_tuple(),
                                launcher.get_position().as_tuple()) > 1.5):
                        raise ValueError('siege crew must be able participating Beings at the represented emplacement')
                return PreparedSchedule.from_action(self)
            ballista = profile is not None and profile.mechanism == 'mounted-crew-operated'
            loaded_crossbow = False
            loaded_repeater = False
            if profile is not None and profile.mechanism == 'six-bolt-magazine':
                from weapon import native_repeating_crossbow_magazine
                magazine = native_repeating_crossbow_magazine(launcher)
                loaded_repeater = (magazine is not None
                    and bool(magazine['ammunition_ids'])
                    and magazine['ammunition_ids'][0] == self.instrument_id
                    and missile is not None and missile.parent_container_id == launcher_id)
            if (profile is not None and profile.mechanism in
                    ('manual-spanning', 'mechanical-spanning')
                    and type(launcher) is WeaponInstance):
                from weapon import native_crossbow_load
                load = native_crossbow_load(launcher)
                loaded_crossbow = (load is not None
                    and load.get('ammunition_id') == self.instrument_id
                    and missile is not None
                    and missile.parent_container_id == launcher_id)
            held_launcher = (type(actor) is BeingInstance and launcher_id in actor.possessions
                and launcher_id in actor.weapons
                and launcher_id in actor.current.body_parts.values())
            if (aim_mode not in ('tracked', 'fixed') or (aim_mode == 'tracked'
                    and aim_position is not None) or (aim_mode == 'fixed'
                    and aim_feature_id is not None)):
                raise ValueError('Shoot aim declaration is malformed')
            if (type(actor) is not BeingInstance or not (target_valid or fixed_valid)
                    or type(launcher) is not WeaponInstance
                    or (not ballista and not held_launcher)
                    or (ballista and (launcher.get_position() is None
                        or self.instrument_id not in actor.possessions))
                    or type(missile) is not ObjectInstance
                    or (self.instrument_id not in actor.possessions
                        and not loaded_crossbow and not loaded_repeater)
                    or (missile.parent_container_id != actor.id
                        and not loaded_crossbow and not loaded_repeater)
                    or actor.get_position() is None):
                raise ValueError('Shoot requires a held launcher (or operated mounted Ballista), carried ammunition, and either a perceived target or fixed world-space aim')
            if profile is None:
                raise ValueError('unsupported launcher definition')
            if profile.mechanism == 'hand-drawn':
                from weapon import native_bow_handedness
                handedness = native_bow_handedness(launcher)
                dominant = (actor.current.tags.get('universe.native_dominant_hand')
                    if type(actor.current.tags) is dict else None)
                if handedness is None or dominant not in ('left hand', 'right hand'):
                    raise ValueError('Bow handedness or Being hand preference is unknown; Shoot cannot safely resolve the off-hand modifier.')
            if ballista:
                from spatial.geometry import AxisAlignedBox, OrientedPanel, Sphere
                crew = tuple(getattr(self, 'crew_ids', ()))
                if (len(crew) != 3 or len(set(crew)) != 3 or actor.id not in crew
                        or launcher_id not in encounter.non_being_object_list
                        or launcher.parent_container_id is not None
                        or launcher_id in actor.possessions or launcher_id in actor.weapons
                        or launcher_id in actor.current.body_parts.values()
                        or type(launcher.geometry) not in (AxisAlignedBox, OrientedPanel, Sphere)
                        or self.end_time-self.start_time != profile.first_shot_seconds):
                    raise ValueError('Ballista requires a mounted launcher with represented emplacement geometry, three crew, and its six-second operation')
                for crew_id in crew:
                    member = encounter.get_being(crew_id)
                    if (type(member) is not BeingInstance or member.get_position() is None
                            or member.is_helpless()
                            or math.dist(member.get_position().as_tuple(),
                                launcher.get_position().as_tuple()) > 1.5):
                        raise ValueError('Ballista crew must be three able participating Beings at the represented emplacement')
            elif getattr(self, 'crew_ids', ()):
                raise ValueError('only Ballista Shoot declares an operational crew')
            if profile.mechanism == 'six-bolt-magazine':
                from weapon import (native_repeating_crossbow_magazine,
                                    native_ready_preparation)
                magazine = native_repeating_crossbow_magazine(launcher)
                preparation = native_ready_preparation(launcher)
                if (magazine is None or not magazine['ammunition_ids']
                        or self.instrument_id != magazine['ammunition_ids'][0]
                        or preparation is None or preparation.get('owner_id') != actor.id
                        or preparation.get('motion') != 'span'):
                    raise ValueError('repeating crossbow must span and fire the next bolt from its loaded magazine')
            if profile.mechanism in ('manual-spanning', 'mechanical-spanning'):
                from weapon import native_ready_preparation, native_crossbow_load
                prepared = native_ready_preparation(launcher)
                load = native_crossbow_load(launcher)
                transferred_loaded = (load is not None
                    and load.get('ammunition_id') == self.instrument_id
                    and missile.parent_container_id == launcher.id)
                if (prepared is None or (prepared.get('owner_id') != actor.id
                        and not transferred_loaded)
                        or prepared.get('motion') != 'span'):
                    raise ValueError('crossbow must complete its span Action before Shoot')
            mass = missile.current.weight * POUNDS_TO_KILOGRAMS
            validate_pairing(launcher.current.obj_type, missile.current.obj_type, mass)
            from archery_catalog import ENERGY_TAG
            energy = launcher.current.tags.get(ENERGY_TAG)
            if energy is not None and (type(energy) not in (int, float)
                    or not math.isfinite(energy) or energy <= 0):
                raise ValueError('launcher has invalid realized archery energy')
            strength = actor.current.abilities.STR()
            if profile.minimum_strength is not None and strength < profile.minimum_strength:
                raise ValueError('Being does not meet this bow profile minimum Strength')
            from archery_catalog import shoot_duration_seconds
            if profile.mechanism == 'hand-drawn':
                from archery_catalog import validate_archery_strategy
                validate_archery_strategy(actor, launcher, self.strategy)
            duration = shoot_duration_seconds(profile, launcher, actor.id, self.strategy,
                                              self.instrument_id)
            if self.end_time - self.start_time != duration:
                raise ValueError('Shoot preparation time differs from the launcher profile')
            prior_releases = []
            for prior in encounter.universe.event_history.values():
                if (type(prior) is ShootAction and prior.event_type == 'shoot'
                        and getattr(prior, 'launcher_id', None) == launcher_id
                        and prior.id not in encounter.cancelled_action_list
                        and (prior.resolution is None or prior.resolution.outcome == 'released')):
                    prior_releases.append(prior)
                    if (profile.mechanism != 'hand-drawn'
                            and abs(self.end_time - prior.end_time) < profile.between_release_seconds):
                        raise ValueError('Shoot violates the launcher between-release interval')
            if profile.mechanism == 'hand-drawn' and prior_releases:
                from weapon import native_ready_preparation
                latest = max(prior_releases, key=lambda row: row.end_time)
                prepared = native_ready_preparation(launcher)
                nock = (None if prepared is None else
                        encounter.universe.event_history.get(prepared.get('ready_action_id')))
                if (self.end_time - latest.end_time < 2 or nock is None
                        or getattr(nock, 'ready_motion', None) != 'nock'
                        or nock.start_time < latest.end_time
                        or nock.end_time > self.start_time):
                    raise ValueError('repeat Bow release requires a new completed Nock after the prior shot and at least two seconds per cycle')
            return PreparedSchedule.from_action(self)
        if self.event_type in ('stun', 'subdue'):
            from encounter import Encounter
            from being import BeingInstance
            from weapon import WeaponInstance
            from spatial.state import CartesianPosition
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Stun/Subdue require the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            if (type(actor) is not BeingInstance or type(target) is not BeingInstance
                    or actor is target or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id, self.target_id)):
                raise ValueError('Stun/Subdue require two distinct aware participating Beings')
            if actor.is_helpless() or actor.get_position() is None or target.get_position() is None:
                raise ValueError('Stun/Subdue require a positioned able Actor and target')
            if (type(self.reach) not in (int, float) or not math.isfinite(self.reach)
                    or self.reach <= 0 or self.end_time <= self.start_time):
                raise ValueError('Stun/Subdue require represented positive reach and timing')
            if self.event_type == 'stun':
                if (self.instrument_id is not None or (actor.current.skills.get_skill_level('stun') or 0) < 1
                        or getattr(self, 'body_region', None) not in ('Arm', 'Leg')
                        or getattr(self, 'motion', None) not in ('swing', 'thrust')):
                    raise ValueError('Stun requires acquired skill and a represented unarmed body motion')
                if self.body_region == 'Leg' and self.motion == 'thrust':
                    raise ValueError('the represented Leg profile does not support thrust')
                definition = encounter.universe.library.weapon_dictionary.objects[self.body_region]
                base = definition.St() if self.motion == 'swing' else definition.Tt()
                if self.end_time-self.start_time != max(1, base-self.strategy.timing_adjustment()):
                    raise ValueError('Stun timing must match the selected adopted unarmed body motion')
                armor_penalty = 0
                armor_id = actor.current.armor_id
                if armor_id is not None:
                    armor = encounter.universe.get_object_by_id(armor_id)
                    if armor is None:
                        raise ValueError('Stun armor check penalty is unsupported')
                    armor_penalty = armor.current.armor_check_penalty
                strength_mod = math.floor((actor.STR()-10)/2)
                dexterity_mod = math.floor((actor.DEX()-10)/2)
                pool = max(0, 2*(actor.current.skills.get_skill_level('unarmed combat') or 0)
                    + strength_mod + dexterity_mod - armor_penalty)
                allocations = (self.strategy.attack,self.strategy.defense,
                    self.strategy.timing,self.strategy.extra_damage)
                if any(type(value) is not int or value < 0 for value in allocations) or sum(allocations) > pool:
                    raise ValueError(f'Stun strategy exceeds its current {pool}-point pool')
                if self.strategy.extra_damage > max(0,
                        (actor.current.skills.get_skill_level('unarmed combat') or 0)+strength_mod):
                    raise ValueError('Stun extra damage exceeds its unarmed combat and Strength limit')
            else:
                weapon = encounter.universe.get_object_by_id(self.instrument_id)
                if (type(weapon) is not WeaponInstance
                        or self.instrument_id not in actor.armed_with(encounter.universe).values()
                        or self.motion not in ('swing', 'thrust')
                        or self.motion not in weapon.get_melee_types()):
                    raise ValueError('Subdue requires an actually held weapon and supported motion')
                profile = weapon.current.attacks['S' if self.motion == 'swing' else 'T']
                if profile.get('p') != 'B':
                    raise ValueError('Subdue requires a bludgeon penetration profile')
                if target.current.immunities.get('subdual') is True:
                    raise ValueError('a represented subdual immunity prohibits this Action')
                # R61 allocates the armed-combat pool among the four adopted
                # Strategy categories. Validate again at the native scheduler
                # boundary so direct declarations and stale Arena drafts fail
                # atomically just like other armed Actions.
                combat = actor.get_skill_level('armed combat') or 0
                weapon_skill = actor.get_weapon_skill_level(weapon.original.obj_type) or 0
                strength = math.floor((actor.STR() - 10) / 2)
                dexterity = math.floor((actor.DEX() - 10) / 2)
                magic = weapon.current.magic_bonus
                if type(magic) is not int or magic < 0:
                    if weapon.current.is_magical:
                        raise ValueError('Subdue cannot verify an unknown magical Strategy bonus')
                    magic = 0
                if any(type(value) is not int or value < 0
                        for value in (combat, weapon_skill)):
                    raise ValueError('Subdue requires represented nonnegative armed and weapon skills')
                pool = max(0, combat + weapon_skill + magic + strength + dexterity)
                allocation = (self.strategy.attack, self.strategy.defense,
                    self.strategy.timing, self.strategy.extra_damage)
                if (any(type(value) is not int or value < 0 for value in allocation)
                        or sum(allocation) > pool):
                    raise ValueError(f'Subdue Strategy exceeds its current {pool}-point pool')
                if self.strategy.timing > max(0, combat + dexterity):
                    raise ValueError('Subdue timing allocation exceeds the adopted timing capacity')
                if self.strategy.extra_damage > max(0, combat + strength):
                    raise ValueError('Subdue extra damage exceeds the adopted armed-combat and Strength limit')
                base = weapon.current.St() if self.motion == 'swing' else weapon.current.Tt()
                if self.end_time-self.start_time != max(1, base-self.strategy.timing_adjustment()):
                    raise ValueError('Subdue timing must match the selected weapon motion')
            distance = encounter.distance_between_beings(self.actor_id, self.target_id)
            if distance is None or distance <= 0:
                raise ValueError('Stun/Subdue requires represented distinct target positions')
            from arena_hex_map import layout_from_encounter_map
            layout = layout_from_encounter_map(encounter.map)
            if layout is None:
                from action_calculations import melee_path_status
                status, _ = melee_path_status(distance, self.reach,
                    encounter.melee_physical_path(self.actor_id,self.target_id))
            else:
                from action_calculations import melee_hex_path_status
                status, _ = melee_hex_path_status(actor.get_position(),target.get_position(),
                    self.reach,encounter.melee_physical_path(self.actor_id,self.target_id),layout,
                    actor.hex_facing)
            if status != 'in_reach':
                raise ValueError(f'Stun/Subdue target is not in supported melee reach: {status}')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'end-run':
            from encounter import Encounter
            from being import BeingInstance
            from spatial.state import CartesianPosition
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('End Run requires the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            data = object.__getattribute__(self, '__dict__')
            destination = data.get('end_run_exit_position')
            conditions = data.get('end_run_movement_conditions')
            rate = data.get('end_run_rate')
            if (type(actor) is not BeingInstance or type(target) is not BeingInstance
                    or actor is target or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id, self.target_id)):
                raise ValueError('End Run requires two distinct aware participating Beings')
            if (actor.is_helpless() or actor.get_position() is None
                    or target.get_position() is None):
                raise ValueError('End Run requires positioned able participants')
            if type(destination) is not CartesianPosition:
                raise ValueError('End Run requires an explicitly selected native exit position')
            if (type(conditions) is not tuple or len(conditions) != 4
                    or type(conditions[0]) not in (float, int)
                    or type(conditions[1]) not in (float, int)
                    or conditions[2] not in ('forward', 'backward', 'sideways', 'non_forward')
                    or conditions[3] is not False):
                raise ValueError('End Run requires explicit ordinary movement-rate conditions')
            if type(rate) is not str or rate not in ('sprint','run','jog','hustle','walk'):
                raise ValueError('End Run requires an adopted ordinary movement rate')
            from arena_hex_map import layout_from_encounter_map
            layout = layout_from_encounter_map(encounter.map)
            if layout is None:
                raise ValueError('End Run requires a modeled Arena hex map')
            origin_cell = layout.cell_at_position(actor.get_position())
            target_cell = layout.cell_at_position(target.get_position())
            exit_cell = layout.cell_at_position(destination)
            if (origin_cell is None or target_cell is None or exit_cell is None
                    or target_cell == origin_cell or exit_cell == origin_cell
                    or exit_cell == target_cell):
                raise ValueError('End Run exit must be a distinct modeled hex beyond the occupant')
            duration = max(1, 3 - self.strategy.timing_adjustment())
            if self.end_time - self.start_time != duration:
                raise ValueError('End Run preparation must use its adopted three-second timing')
            return PreparedSchedule.from_action(self, initialization=(
                ('end_run_origin_position', actor.get_position()),
                ('end_run_target_position', target.get_position()),
                ('end_run_origin_cell', (origin_cell.column, origin_cell.row)),
                ('end_run_target_cell', (target_cell.column, target_cell.row))))
        if self.event_type == 'bull rush':
            from encounter import Encounter
            from arena_hex_map import layout_from_encounter_map
            from hex_facing import FacingSector, classify_vector
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Bull Rush requires the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            if (actor is None or target is None or actor is target
                    or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id, self.target_id)):
                raise ValueError('Bull Rush requires two distinct aware participating Beings')
            if actor.is_helpless() or target.is_helpless():
                raise ValueError('Bull Rush requires able participants')
            shields = actor.shielded_with(encounter.universe)
            if any('tower' in (encounter.universe.get_object_by_id(shield_id).current.obj_type or '').casefold()
                   for shield_id in shields.values()
                   if encounter.universe.get_object_by_id(shield_id) is not None):
                raise ValueError('a Being bearing a tower shield cannot Bull Rush')
            if self.instrument_id is not None:
                shield = encounter.universe.get_object_by_id(self.instrument_id)
                shield_type = None if shield is None or shield.current is None else shield.current.obj_type
                if self.instrument_id not in shields.values() or type(shield_type) is not str:
                    raise ValueError('Bull Rush shield must be equipped on the actor')
            order = ('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
            sizes = (getattr(actor,'size_category',None), getattr(target,'size_category',None))
            if any(value not in order for value in sizes):
                raise ValueError('Bull Rush requires explicit native size categories for both Beings')
            if order.index(sizes[1])-order.index(sizes[0]) > 1:
                raise ValueError('a single Bull Rush cannot defeat a target more than one size category larger')
            duration = max(1, 1 - self.strategy.timing_adjustment())
            if (self.strategy.attack != 0 or self.strategy.defense != 0
                    or self.end_time-self.start_time != duration):
                raise ValueError('Bull Rush requires zero attack/defense levels and one-second timing')
            source, destination = actor.get_position(), target.get_position()
            layout = layout_from_encounter_map(encounter.map)
            if source is None or destination is None:
                raise ValueError('Bull Rush requires positioned participants')
            if layout is not None:
                if (layout.cell_at_position(source) is None
                        or layout.cell_at_position(destination) is None
                        or math.dist(source.as_tuple(), destination.as_tuple()) > 0.9144):
                    raise ValueError('Bull Rush requires positioned participants within represented one-yard reach')
            elif math.dist(source.as_tuple(), destination.as_tuple()) > 0.9144:
                raise ValueError('Bull Rush requires represented one-yard reach')
            facing = actor.hex_facing
            if (facing is None or classify_vector(facing,
                    (destination.x-source.x,destination.y-source.y,destination.z-source.z))
                    is not FacingSector.FRONT):
                raise ValueError('Bull Rush target must be in the actor’s forward direction')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'overrun':
            from encounter import Encounter
            from arena_hex_map import layout_from_encounter_map
            from hex_facing import FacingSector, classify_vector
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Overrun requires the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            if (actor is None or target is None or actor is target
                    or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id, self.target_id)):
                raise ValueError('Overrun requires two distinct aware participating Beings')
            if (actor.is_helpless() or target.is_helpless()
                    or actor.get_posture() != 'standing' or target.get_posture() != 'standing'):
                raise ValueError('bounded Overrun requires able standing participants')
            shields = actor.shielded_with(encounter.universe)
            if any('tower' in (encounter.universe.get_object_by_id(shield_id).current.obj_type or '').casefold()
                   for shield_id in shields.values()
                   if encounter.universe.get_object_by_id(shield_id) is not None):
                raise ValueError('a Being bearing a tower shield cannot Overrun')
            if self.instrument_id is not None:
                shield = encounter.universe.get_object_by_id(self.instrument_id)
                shield_type = None if shield is None or shield.current is None else shield.current.obj_type
                if self.instrument_id not in shields.values() or type(shield_type) is not str:
                    raise ValueError('Overrun shield must be equipped on the actor')
            order = ('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
            sizes = (getattr(actor,'size_category',None), getattr(target,'size_category',None))
            if any(value not in order for value in sizes):
                raise ValueError('Overrun requires explicit native size categories for both Beings')
            if order.index(sizes[1])-order.index(sizes[0]) > 1:
                raise ValueError('a single Overrun cannot defeat a target more than one size category larger')
            duration = max(1, 4 - self.strategy.timing_adjustment())
            if (self.strategy.attack != 0
                    or self.strategy.defense != 0
                    or self.end_time-self.start_time != duration):
                raise ValueError('Overrun requires zero attack/defense levels and adopted adjusted four-second timing')
            source, destination = actor.get_position(), target.get_position()
            layout = layout_from_encounter_map(encounter.map)
            if source is None or destination is None:
                raise ValueError('Overrun requires positioned participants')
            if layout is not None:
                if (layout.cell_at_position(source) is None
                        or layout.cell_at_position(destination) is None
                        or math.dist(source.as_tuple(), destination.as_tuple()) > 0.9144):
                    raise ValueError('bounded Overrun requires positioned participants within represented one-yard reach')
            elif math.dist(source.as_tuple(), destination.as_tuple()) > 0.9144:
                raise ValueError('bounded Overrun requires represented one-yard reach')
            facing = actor.hex_facing
            if (facing is None or classify_vector(facing,
                    (destination.x-source.x,destination.y-source.y,destination.z-source.z))
                    is not FacingSector.FRONT):
                raise ValueError('Overrun target must be in the actor’s forward direction')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'feint':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Feint requires the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            weapon = self.get_instrument()
            motion = object.__getattribute__(self, '__dict__').get('feint_motion')
            reach = object.__getattribute__(self, '__dict__').get('reach')
            if (actor is None or target is None or actor is target
                    or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list):
                raise ValueError('Feint requires two distinct participating Beings')
            if not encounter.is_aware(self.actor_id, self.target_id):
                raise ValueError('Feint requires current native awareness of its target')
            region = object.__getattribute__(self, '__dict__').get('body_region')
            if motion not in ('swing', 'thrust'):
                raise ValueError('Feint requires a supported attack motion')
            if weapon is None:
                if ((actor.current.skills.get_skill_level('unarmed combat') or 0) <= 0
                        or region not in ('Arm', 'Leg')):
                    raise ValueError('unarmed Feint requires Unarmed combat skill and a represented Arm or Leg profile')
                weapon = encounter.universe.library.weapon_dictionary.objects.get(region)
                if weapon is None or weapon.attacks.get('S' if motion == 'swing' else 'T', {}).get('t') is None:
                    raise ValueError('unarmed Feint requires a supported native body-weapon motion')
                skill = actor.current.skills.get_skill_level('unarmed combat') or 0
            else:
                if (self.instrument_id not in actor.armed_with(encounter.universe).values()
                        or motion not in weapon.get_melee_types()):
                    raise ValueError('armed Feint requires an actually held weapon and supported attack motion')
                skill = actor.current.skills.weapon_skills.get(weapon.original.obj_type, 0)
                if skill <= 1:
                    raise ValueError('armed Feint requires advanced skill with the selected weapon')
            native_timing = weapon.St() if motion == 'swing' else weapon.Tt()
            if type(native_timing) not in (int, float) or not math.isfinite(native_timing) or native_timing <= 0:
                raise ValueError('Feint requires a supported positive weapon attack timing')
            duration = max(1, math.ceil(native_timing / 2) - self.strategy.timing_adjustment())
            if (self.end_time - self.start_time != duration
                    or type(reach) not in (int, float) or not math.isfinite(reach) or reach <= 0):
                raise ValueError('Feint timing or native reach declaration is invalid')
            from melee_combat import effective_melee_reach_meters
            expected_reach = effective_melee_reach_meters(
                actor.current, weapon if self.instrument_id is None else weapon.current)
            if not math.isclose(reach, expected_reach, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Feint reach does not match native Being/weapon dimensions')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'coup de grace':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Coup de grace requires the native transactional Encounter pathway')
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            weapon = self.get_instrument()
            motion = object.__getattribute__(self, '__dict__').get('coup_motion')
            reach = object.__getattribute__(self, '__dict__').get('reach')
            if (actor is None or target is None or actor is target
                    or self.actor_id not in encounter.being_list
                    or self.target_id not in encounter.being_list):
                raise ValueError('Coup de grace requires two distinct participating Beings')
            if not encounter.is_aware(self.actor_id, self.target_id):
                raise ValueError('Coup de grace requires current native awareness of its target')
            if actor.is_helpless() or not target.is_helpless():
                raise ValueError('Coup de grace requires an able Actor and helpless target')
            if (weapon is None or self.instrument_id not in actor.armed_with(encounter.universe).values()
                    or motion not in ('swing', 'thrust')
                    or motion not in weapon.get_melee_types()):
                raise ValueError('Coup de grace requires an actually held weapon and supported motion')
            native_timing = weapon.St() if motion == 'swing' else weapon.Tt()
            if (type(native_timing) not in (int, float) or not math.isfinite(native_timing)
                    or native_timing <= 0
                    or self.end_time - self.start_time != max(1, native_timing - self.strategy.timing_adjustment())
                    or type(reach) not in (int, float) or not math.isfinite(reach) or reach <= 0):
                raise ValueError('Coup de grace timing or native reach declaration is invalid')
            from melee_combat import effective_melee_reach_meters
            expected_reach = effective_melee_reach_meters(actor.current, weapon.current)
            if not math.isclose(reach, expected_reach, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Coup de grace reach does not match native Being/weapon dimensions')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'touch':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Touch requires the native transactional Encounter pathway')
            actor = encounter.get_being(self.actor_id)
            target = encounter.get_being(self.target_id)
            object_target = encounter.universe.get_object_by_id(self.target_id)
            being_target = (target is not None and self.target_id in encounter.being_list
                and target is not actor)
            object_targeted = (target is None and object_target is not None
                and self.target_id in encounter.non_being_object_list)
            if (actor is None or self.actor_id not in encounter.being_list
                    or not (being_target or object_targeted)):
                raise ValueError('Touch requires a distinct participating Being or Encounter Object target')
            if not encounter.is_aware(self.actor_id, self.target_id):
                raise ValueError('Touch requires current native awareness of the target')
            if (self.instrument_id is not None
                    or self.end_time - self.start_time != 1):
                raise ValueError('Touch is a one-second unarmed Action')
            if ('touch_willing' in object.__getattribute__(self, '__dict__')
                    and type(object.__getattribute__(self, '__dict__')['touch_willing']) is not bool):
                raise ValueError('Touch willingness must be an explicit native Boolean')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'strike object':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Strike an object requires the native transactional Encounter pathway')
            actor = encounter.get_being(self.actor_id)
            target = encounter.universe.get_object_by_id(self.target_id)
            weapon = self.get_instrument()
            motion = object.__getattribute__(self, '__dict__').get('object_motion')
            reach = object.__getattribute__(self, '__dict__').get('reach')
            if actor is None or self.actor_id not in encounter.being_list or target is None or target is actor:
                raise ValueError('Strike an object requires a participating Being and a native Object target')
            if not encounter.is_aware(self.actor_id, self.target_id):
                raise ValueError('Strike an object requires current native awareness of its target')
            if weapon is None or self.instrument_id not in actor.armed_with(encounter.universe).values():
                raise ValueError('Strike an object requires an actually held weapon')
            two_handed = object.__getattribute__(self, '__dict__').get('two_handed', False)
            if type(two_handed) is not bool:
                raise ValueError('two-handed Object strike must be an explicit Boolean')
            if two_handed:
                from hand_resources import functional_hands
                hands = actor.current.body_parts
                weapon_hand = next((hand for hand, value in hands.items()
                    if hand in ('left hand', 'right hand') and value == self.instrument_id), None)
                if weapon_hand is None or len(functional_hands(hands,
                        getattr(getattr(actor.current, 'states', None), 'states', {}))) < 2:
                    raise ValueError('two-handed Object strike requires the held weapon and two functional hands')
                other_hand = 'left hand' if weapon_hand == 'right hand' else 'right hand'
                other_item_id = hands.get(other_hand)
                if other_item_id is not None:
                    other_item = encounter.universe.get_object_by_id(other_item_id)
                    shield_names = encounter.universe.library.weapon_dictionary.get_objects_in_category('Shields')
                    if (other_item is None or other_item.current.obj_type not in shield_names
                            or 'buckler' not in other_item.current.obj_type.casefold()):
                        raise ValueError('two-handed Object strike requires the other hand free or a buckler')
                size_codes = ('D', 'T', 'S', 'M', 'L', 'H', 'G', 'C')
                size_names = {'diminutive':'D','tiny':'T','small':'S','medium':'M',
                    'large':'L','huge':'H','gargantuan':'G','colossal':'C'}
                actor_size = size_names.get(getattr(actor, 'size_category', None))
                weapon_size = weapon.get_weapon_size()
                if actor_size is None or weapon_size not in size_codes:
                    raise ValueError('two-handed Object strike requires known native Being and weapon sizes')
                if size_codes.index(weapon_size) - size_codes.index(actor_size) > 1:
                    raise ValueError('weapon is more than one size category larger than the Being')
            if motion not in ('swing', 'thrust') or motion not in weapon.get_melee_types():
                raise ValueError('Strike an object requires a supported weapon motion')
            native_timing = weapon.St() if motion == 'swing' else weapon.Tt()
            if (type(native_timing) not in (int, float) or not math.isfinite(native_timing)
                    or native_timing <= 0 or self.end_time - self.start_time !=
                    max(1, native_timing - self.strategy.timing_adjustment())
                    or type(reach) not in (int, float) or not math.isfinite(reach) or reach <= 0):
                raise ValueError('Strike an object timing or reach declaration is invalid')
            from melee_combat import effective_melee_reach_meters
            expected_reach = effective_melee_reach_meters(actor.current, weapon.current)
            if not math.isclose(reach, expected_reach, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Strike an object reach does not match native Being/weapon dimensions')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'break weapon':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('Break weapon requires the native transactional Encounter pathway')
            actor, defender = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            data = object.__getattribute__(self,'__dict__')
            unarmed = data.get('break_unarmed') is True
            weapon, victim_weapon = self.get_instrument(), encounter.universe.get_object_by_id(
                data.get('break_weapon_id'))
            motion = object.__getattribute__(self,'__dict__').get('break_motion')
            reach = object.__getattribute__(self,'__dict__').get('reach')
            if (actor is None or defender is None or actor is defender
                    or self.actor_id not in encounter.being_list or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id,self.target_id)):
                raise ValueError('Break weapon requires two aware participating Beings')
            if victim_weapon is None or victim_weapon.id not in defender.armed_with(encounter.universe).values():
                raise ValueError('Break weapon requires the actual held target weapon')
            if unarmed:
                hand = data.get('break_arm_hand')
                from hand_resources import functional_hands
                if (weapon is not None or self.instrument_id is not None
                        or hand not in ('left hand', 'right hand')
                        or hand not in functional_hands(actor.current.body_parts,
                            getattr(getattr(actor.current, 'states', None), 'states', {}))
                        or actor.current.body_parts.get(hand) is not None
                        or (actor.get_skill_level('unarmed combat') or 0) <= 0):
                    raise ValueError('Unarmed Break requires a free functional arm and positive Unarmed combat skill')
                arm = encounter.universe.library.weapon_dictionary.get_object_definition('Arm')
                if arm is None or motion != 'swing':
                    raise ValueError('Unarmed Break requires the native Arm Swing profile')
                native_timing = arm.St()
                from melee_combat import effective_melee_reach_meters
                expected_reach = effective_melee_reach_meters(actor.current, arm)
            else:
                if weapon is None or self.instrument_id not in actor.armed_with(encounter.universe).values():
                    raise ValueError('Break weapon requires the actual held attacking weapon')
                if motion != 'swing' or motion not in weapon.get_melee_types():
                    raise ValueError('Break weapon uses a supported swing with the attacking weapon')
                native_timing = weapon.St()
                from melee_combat import effective_melee_reach_meters
                expected_reach = effective_melee_reach_meters(actor.current, weapon.current)
            if (type(native_timing) not in (int, float) or not math.isfinite(native_timing)
                    or native_timing <= 0
                    or self.end_time - self.start_time != max(1, native_timing - self.strategy.timing_adjustment())
                    or type(reach) not in (int, float) or not math.isfinite(reach) or reach <= 0
                    or not math.isclose(reach, expected_reach, rel_tol=1e-12, abs_tol=1e-12)):
                raise ValueError('Break weapon Swing timing or Reach declaration is invalid')
            from melee_combat import MeleeStrike
            from melee_defense import MeleeDefense
            # A legal response may be chosen against an opponent's accepted
            # but not yet started Action. Choices are authoritative scheduler
            # state; checking only pending_action_list incorrectly rejected
            # that interval before its first one-second activation boundary.
            declarations=[encounter.universe.get_event_by_id(aid)
                          for aid in encounter.pending_action_list]
            declarations.extend(row for row in (proposed_actions or {}).values()
                                if type(row) in (MeleeStrike,MeleeDefense))
            book=encounter._choice_book
            for choice in book._choices.values():
                if choice.view.state not in ('accepted','executing'):
                    continue
                declarations.extend(member.action for member in choice.members
                                    if type(member.action) in (MeleeStrike,MeleeDefense))
            declarations={row.id:row for row in declarations
                if type(row) in (MeleeStrike,MeleeDefense)}.values()
            target_action_id=object.__getattribute__(self,'__dict__').get('break_target_action_id')
            attacks=[row for row in declarations if type(row) is MeleeStrike
                and row.actor_id==defender.id
                and row.instrument_id==victim_weapon.id
                and math.ceil(row.end_time)==math.ceil(self.end_time)+1
                and ((target_action_id is None and row.target_id==actor.id)
                     or (target_action_id==row.id and row.target_id not in (actor.id,defender.id)))]
            if target_action_id is not None:
                attacks.extend(row for row in declarations if type(row) is MeleeDefense
                    and row.id==target_action_id and row.actor_id==defender.id
                    and row.kind=='parry' and row.instrument_id==victim_weapon.id
                    and math.ceil(row.end_time)==math.ceil(self.end_time)+1
                    and any(type(candidate) is MeleeStrike and candidate.id==row.target_action_id
                        and candidate.actor_id==actor.id and candidate.target_id==defender.id
                        for candidate in declarations))
            if len(attacks)!=1:
                raise ValueError('Break weapon must resolve in the second before the targeted weapon attack')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'disarm':
            from encounter import Encounter
            if type(encounter) is not Encounter or encounter.progression_mode!='transactional':
                raise ValueError('Disarm requires the native transactional Encounter pathway')
            actor,defender=encounter.get_being(self.actor_id),encounter.get_being(self.target_id)
            from weapon import WeaponInstance
            weapon=self.get_instrument()
            target_weapon=encounter.universe.get_object_by_id(object.__getattribute__(self,'__dict__').get('disarm_weapon_id'))
            motion=object.__getattribute__(self,'__dict__').get('disarm_motion')
            reach=object.__getattribute__(self,'__dict__').get('reach')
            if (actor is None or defender is None or actor is defender
                    or self.actor_id not in encounter.being_list or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id,self.target_id)):
                raise ValueError('Disarm requires two aware participating Beings')
            if (type(target_weapon) is not WeaponInstance
                    or target_weapon.id not in defender.armed_with(encounter.universe).values()):
                raise ValueError('Disarm requires a specifically held target weapon')
            if motion not in ('swing','thrust'):
                raise ValueError('Disarm requires a supported swing or thrust motion')
            if weapon is None:
                from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
                from weapon import WeaponInstance
                if (actor.current.skills.get_skill_level('unarmed combat') or 0)<=0:
                    raise ValueError('unarmed Disarm requires Unarmed combat skill')
                if not any(hand in ('left hand','right hand') and value is None
                           for hand,value in actor.current.body_parts.items()):
                    raise ValueError('unarmed Disarm requires an available arm')
                disarm_hand=object.__getattribute__(self,'__dict__').get('disarm_hand')
                if (disarm_hand is not None and (disarm_hand not in ('left hand','right hand')
                        or actor.current.body_parts.get(disarm_hand) is not None)):
                    raise ValueError('unarmed Disarm take hand must be an available native hand')
                timing={'swing':4,'thrust':3}[motion]
                expected_reach=reference_arm_length_inches(
                    height_inches=actor.current.height,length_inches=actor.current.length,
                    size_category=getattr(actor,'size_category',None))*INCHES_TO_METERS
            else:
                if object.__getattribute__(self,'__dict__').get('disarm_hand') is not None:
                    raise ValueError('armed Disarm has no receiving-hand option')
                if (type(weapon) is not WeaponInstance or weapon.id not in actor.armed_with(encounter.universe).values()
                        or actor.current.skills.weapon_skills.get(weapon.original.obj_type,0)<=1
                        or motion not in weapon.get_melee_types()):
                    raise ValueError('armed Disarm requires an actually held weapon, advanced skill, and supported motion')
                timing=weapon.St() if motion=='swing' else weapon.Tt()
                from melee_combat import effective_melee_reach_meters
                expected_reach=effective_melee_reach_meters(actor.current,weapon.current)
            if (type(timing) not in (int,float) or timing<=0
                    or self.end_time-self.start_time!=max(1,timing-self.strategy.timing_adjustment())
                    or type(reach) not in (int,float) or not math.isfinite(reach) or reach<=0):
                raise ValueError('Disarm timing or reach is invalid')
            if not math.isclose(reach,expected_reach,rel_tol=1e-12,abs_tol=1e-12):
                raise ValueError('Disarm reach differs from native Being/weapon dimensions')
            return PreparedSchedule.from_action(self)
        if self.event_type in ('grab object','wrest'):
            from encounter import Encounter
            from weapon import WeaponInstance
            from physical_contact import active_object_grip_state
            if type(encounter) is not Encounter or encounter.progression_mode!='transactional':
                raise ValueError('Object Grip Actions require native transactional progression')
            actor=encounter.get_being(self.actor_id)
            target_obj=encounter.universe.get_object_by_id(self.target_id)
            data=object.__getattribute__(self,'__dict__')
            if self.event_type=='grab object' and data.get('pull_object_anchor') is True:
                from being import BeingInstance
                from object import ObjectInstance
                from physical_contact import active_contact_state, active_pull_object_grip_state
                if (type(actor) is not BeingInstance or actor.id not in encounter.being_list
                        or type(target_obj) is not ObjectInstance
                        or target_obj.id not in encounter.non_being_object_list
                        or target_obj.parent_container_id is not None
                        or target_obj.spatial_state is None
                        or target_obj.current.tags.get('fixed') is True
                        or data.get('holder_id') is not None
                        or self.instrument_id is not None
                        or self.end_time-self.start_time!=1):
                    raise ValueError('Object Grip anchor requires a free positioned movable Object and a one-second Action')
                hand=data.get('grab_hand')
                if hand not in ('left hand','right hand') or actor.current.body_parts.get(hand,'missing') is not None:
                    raise ValueError('Object Grip anchor requires an explicitly free functional hand')
                being_grips,_controls=active_contact_state(encounter)
                if any(row[1]==actor.id and row[3]==hand for row in being_grips):
                    raise ValueError('Object Grip anchor hand already maintains a Being Grip')
                if any(row[2]==actor.id and row[4]==hand for row in active_object_grip_state(encounter)):
                    raise ValueError('Object Grip anchor hand already maintains held-weapon custody Grip')
                if any(row[2]==actor.id and row[3]==hand for row in active_pull_object_grip_state(encounter)):
                    raise ValueError('Object Grip anchor hand already grips another free Object')
                if actor.get_position() is None:
                    raise ValueError('Object Grip anchor requires a positioned Being')
                if not encounter.is_aware(actor.id,target_obj.id):
                    raise ValueError('Object Grip anchor requires a currently identified target Object')
                from melee_combat import reference_arm_length_inches
                reach=reference_arm_length_inches(height_inches=actor.current.height,
                    length_inches=actor.current.length,size_category=getattr(actor,'size_category',None))*0.0254
                from arena_hex_map import layout_from_encounter_map
                from action_calculations import melee_hex_occupancy_path_status, melee_path_status
                ap=actor.get_position();tp=target_obj.get_position()
                layout=layout_from_encounter_map(encounter.map)
                status,_=(melee_path_status(math.dist(ap.as_tuple(),tp.as_tuple()),reach,
                    encounter.physical_path(actor.id,target_obj.id)) if layout is None
                    else melee_hex_occupancy_path_status(ap,tp,reach,
                        encounter.physical_path(actor.id,target_obj.id),layout))
                if status!='in_reach':
                    raise ValueError('Object Grip anchor is outside native arm reach or has a blocked/uncertain path')
                location=data.get('grip_location_m')
                if location is not None and (type(location) not in (int,float)
                        or not math.isfinite(location) or location<0):
                    raise ValueError('Object Grip location must be a finite nonnegative distance')
                return PreparedSchedule.from_action(self)
            holder=encounter.get_being(data.get('holder_id'))
            if (actor is None or holder is None or actor is holder or self.actor_id not in encounter.being_list
                    or data.get('holder_id') not in encounter.being_list
                    or not encounter.is_aware(self.actor_id,holder.id)
                    or type(target_obj) is not WeaponInstance or target_obj.id not in holder.weapons
                    or target_obj.parent_container_id!=holder.id or target_obj.spatial_state is not None):
                raise ValueError('Object Grip requires a specifically perceived Weapon held by an aware opponent')
            slots=object.__getattribute__(holder.current,'__dict__').get('body_parts',{})
            hands=[hand for hand,value in slots.items() if hand in ('left hand','right hand') and value==target_obj.id]
            if len(hands)!=1 or data.get('holder_hand')!=hands[0]:
                raise ValueError('Object Grip requires the actual unique holder hand')
            actor_parts=object.__getattribute__(actor.current,'__dict__').get('body_parts',{})
            actor_hand=data.get('grab_hand')
            if actor_hand not in ('left hand','right hand'):
                raise ValueError('Object Grip requires an explicitly represented hand')
            if self.instrument_id is not None or self.end_time-self.start_time!=1:
                raise ValueError('Object Grip Actions are one-second unarmed Actions')
            from melee_combat import reference_arm_length_inches
            reach=reference_arm_length_inches(height_inches=actor.current.height,
                length_inches=actor.current.length,size_category=getattr(actor,'size_category',None))*0.0254
            ap=actor.get_position();hp=holder.get_position()
            if ap is None or hp is None:
                raise ValueError('Object Grip target is outside the actor’s native arm reach')
            from arena_hex_map import layout_from_encounter_map
            from action_calculations import melee_hex_occupancy_path_status, melee_path_status
            path=encounter.physical_path(actor.id,holder.id)
            layout=layout_from_encounter_map(encounter.map)
            status,_=(melee_path_status(math.dist(ap.as_tuple(),hp.as_tuple()),reach,path)
                if layout is None else melee_hex_occupancy_path_status(ap,hp,reach,path,layout))
            if status!='in_reach':
                raise ValueError('Object Grip target is outside native reach or has a blocked/uncertain path')
            grips=active_object_grip_state(encounter)
            if self.event_type=='grab object':
                if actor_parts.get(actor_hand,'missing') is not None:
                    raise ValueError('Object Grip requires an explicitly free receiving hand')
                from physical_contact import active_contact_state
                being_grips,_controls=active_contact_state(encounter)
                if any(row[1]==actor.id and row[3]==actor_hand for row in being_grips):
                    raise ValueError('receiving hand already maintains a physical Being Grip')
                if any(row[2]==actor.id and row[4]==actor_hand for row in grips):
                    raise ValueError('receiving hand already maintains an Object Grip')
                if any(row[0]==target_obj.id for row in grips):
                    from physical_contact import shared_object_holders
                    if shared_object_holders(encounter,target_obj.id):
                        raise ValueError('Object has simultaneous holders; later Object contests are not adopted')
                    if any(row[0]==target_obj.id and row[2]==actor.id for row in grips):
                        raise ValueError('This Being already has an established Object Grip on the Object')
            else:
                from physical_contact import shared_object_holders
                if shared_object_holders(encounter,target_obj.id):
                    raise ValueError('Subsequent Wrest contests between joint holders are not adopted')
                grip=next((row for row in grips if row[0]==target_obj.id
                    and row[2]==actor.id and row[3]==holder.id),None)
                if (grip is None or grip[4]!=actor_hand or grip[5]!=hands[0]
                        or data.get('object_grip_id')!=grip[1]
                        or actor_parts.get(actor_hand,'missing') is not None):
                    raise ValueError('Wrest requires this actor’s current receipt-backed Object Grip')
            return PreparedSchedule.from_action(self)
        if self.event_type in ('grab', 'hold', 'break hold', 'release grip', 'grapple', 'grapple escape',
                               'takedown', 'reverse', 'pin', 'trip'):
            from encounter import Encounter
            from physical_contact import active_contact_state, successful_touch
            if type(encounter) is not Encounter or encounter.progression_mode != 'transactional':
                raise ValueError('physical contact Actions require native transactional Encounter progression')
            if self.event_type=='release grip':
                target_obj=encounter.universe.get_object_by_id(self.target_id)
                from object import ObjectInstance
                if type(target_obj) is ObjectInstance:
                    actor=encounter.get_being(self.actor_id)
                    from physical_contact import active_pull_object_grip_state
                    data=object.__getattribute__(self,'__dict__')
                    grip=next((row for row in active_pull_object_grip_state(encounter)
                        if row[0]==target_obj.id and row[1]==data.get('grip_id')
                        and row[2]==self.actor_id),None)
                    if (actor is None or actor.id not in encounter.being_list or grip is None
                            or self.instrument_id is not None
                            or self.end_time-self.start_time!=1):
                        raise ValueError('Release grip requires one identified free-Object Grip and a one-second Action')
                    return PreparedSchedule.from_action(self)
            actor, target = encounter.get_being(self.actor_id), encounter.get_being(self.target_id)
            if (actor is None or target is None or actor is target
                    or self.actor_id not in encounter.being_list or self.target_id not in encounter.being_list
                    or not encounter.is_aware(self.actor_id, self.target_id)):
                raise ValueError('physical contact requires two aware participating Beings')
            if actor.is_helpless() or target.is_helpless():
                raise ValueError('physical contact requires able participants')
            grips, controls = active_contact_state(encounter)
            data = object.__getattribute__(self, '__dict__')
            if self.event_type == 'grab':
                hand, touch_id = data.get('grab_hand'), data.get('touch_action_id')
                if not successful_touch(encounter, touch_id, actor.id, target.id):
                    raise ValueError('Grab requires a completed successful Touch by this actor against this target')
                if hand not in ('left hand', 'right hand') or actor.current.body_parts.get(hand, 'missing') is not None:
                    raise ValueError('Grab requires one explicitly represented free native hand')
                if any(row[1] == actor.id and row[3] == hand for row in grips):
                    raise ValueError('Grab requires a hand not maintaining another physical Grip')
                from physical_contact import active_object_grip_state
                if any(row[2]==actor.id and row[4]==hand for row in active_object_grip_state(encounter)):
                    raise ValueError('Grab requires a hand not maintaining an Object Grip')
                if self.instrument_id is not None or self.end_time - self.start_time != 1:
                    raise ValueError('Grab is a separate unarmed one-second Action')
            elif self.event_type == 'hold':
                from transactional_progression import _is_automatic_hold_schedule
                if not _is_automatic_hold_schedule(encounter, self):
                    raise ValueError('Hold maintenance is an automatic six-second check, not a declared Action')
                state_id = data.get('grip_id')
                row = next((r for r in grips if r[0] == state_id and r[1] == actor.id
                            and r[2] == target.id), None)
                if row is None or self.end_time - self.start_time != 1 or self.end_time != row[5]:
                    raise ValueError('Hold maintenance must resolve at its individual six-second due boundary')
            elif self.event_type == 'break hold':
                state_id = data.get('grip_id')
                if not any(r[0] == state_id and r[1] == target.id and r[2] == actor.id
                           for r in grips):
                    raise ValueError('Break hold requires one identifiable physical grip on the actor')
                if self.instrument_id is not None or self.end_time - self.start_time != 1:
                    raise ValueError('Break hold is a one-second unarmed Action')
            elif self.event_type == 'release grip':
                state_id = data.get('grip_id')
                if not any(r[0] == state_id and r[1] == actor.id and r[2] == target.id
                           for r in grips):
                    raise ValueError('Release grip requires one of this Being’s identified physical Grips')
                if self.instrument_id is not None or self.end_time - self.start_time != 1:
                    raise ValueError('Release grip is a one-second unarmed Action')
            elif self.event_type == 'grapple':
                state_id = data.get('grip_id')
                if not any(r[0] == state_id and r[1] == actor.id and r[2] == target.id
                           for r in grips):
                    raise ValueError('Grapple initiation requires an established physical Grab')
                if self.instrument_id is not None or self.end_time - self.start_time != 6:
                    raise ValueError('initial Grapple requires separate six-second preparation')
                grip = next(r for r in grips if r[0] == state_id)
                if grip[5] != self.end_time:
                    raise ValueError('Grapple check must coincide with the prerequisite Grip maintenance boundary')
            elif self.event_type == 'grapple escape':
                state_id = data.get('grapple_id')
                if not any(r[0] == state_id and r[1] == target.id and r[2] == actor.id
                           for r in controls):
                    raise ValueError('Grapple Escape requires an established control held over this Being')
                if self.instrument_id is not None or self.end_time - self.start_time != 6:
                    raise ValueError('Grapple Escape resolves at the next six-second control check')
                control = next(r for r in controls if r[0] == state_id)
                if self.end_time != control[5]:
                    raise ValueError('Grapple Escape must resolve at the established control check boundary')
            elif self.event_type in ('takedown','reverse','pin'):
                control_id = data.get('grapple_id')
                control = next((r for r in controls if r[0] == control_id
                    and r[1] == actor.id and r[2] == target.id), None)
                if control is None or self.end_time != control[5] or self.end_time-self.start_time != 6:
                    raise ValueError('position transition requires the established control’s next six-second check')
                source_position = control[6] if len(control)>6 else 'standing'
                if self.event_type == 'takedown':
                    if source_position != 'standing' or actor.get_posture() != 'standing' or target.get_posture() != 'standing':
                        raise ValueError('Takedown requires standing Grapple control and two standing participants')
                    sizes = (getattr(actor,'size_category',None),getattr(target,'size_category',None))
                    order = ('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
                    if any(value not in order for value in sizes):
                        raise ValueError('Takedown requires explicit native size categories for both Beings')
                    if order.index(sizes[1])-order.index(sizes[0]) > 1:
                        raise ValueError('target is more than one size category larger')
                    if data.get('grapple_position') not in ('kneeling','prone'):
                        raise ValueError('Takedown must declare kneeling or prone outcome')
                elif self.event_type == 'reverse':
                    if source_position not in ('disadvantaged_takedown_bottom','pin_bottom'):
                        raise ValueError('Reverse requires a disadvantaged takedown or pin-from-below position')
                    sizes=(getattr(actor,'size_category',None),getattr(target,'size_category',None))
                    order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
                    if any(value not in order for value in sizes):
                        raise ValueError('Reverse requires explicit native size categories for both Beings')
                    if order.index(sizes[1])-order.index(sizes[0]) > 1:
                        raise ValueError('Reverse target is more than one size category larger')
                elif source_position != 'advantaged_takedown_top' or data.get('grapple_position') not in ('pin_top','pin_bottom'):
                    raise ValueError('Pin requires advantaged takedown control and a declared top/bottom position')
                if self.instrument_id is not None:
                    raise ValueError('Grapple position transitions are unarmed Actions')
            else:
                contact_id=data.get('trip_source_action_id')
                from physical_contact import trip_contact_kind
                if (trip_contact_kind(encounter,contact_id,actor.id,target.id) is None
                        or self.end_time-self.start_time != 2 or self.instrument_id is not None):
                    raise ValueError('Trip requires this actor’s committed successful Touch, Grab, or Strike and two-second unarmed timing')
                if data.get('trip_defender_ability') not in ('STR','DEX'):
                    raise ValueError('Trip requires the defender’s Strength or Dexterity choice')
                sizes=(getattr(actor,'size_category',None),getattr(target,'size_category',None))
                order=('diminutive','tiny','small','medium','large','huge','gargantuan','colossal')
                if any(value not in order for value in sizes):
                    raise ValueError('Trip requires explicit native size categories for both Beings')
            return PreparedSchedule.from_action(self)
        if self.event_type == 'experimental bow shot':
            from archery_physics import ARCHERY_PROFILE_TAG, validate_profile
            from object import ObjectInstance
            from weapon import WeaponInstance
            actor = encounter.get_being(self.actor_id)
            bow = encounter.universe.get_object_by_id(self.target_id)
            arrow = encounter.universe.get_object_by_id(self.instrument_id)
            if (actor is None or type(bow) is not WeaponInstance
                    or 'bow' not in bow.current.obj_type.casefold()
                    or type(arrow) is not ObjectInstance
                    or self.target_id not in encounter.non_being_object_list
                    or self.instrument_id not in actor.possessions
                    or arrow.parent_container_id != actor.id
                    or self.target_id not in actor.possessions
                    or bow.parent_container_id != actor.id):
                raise ValueError('experimental bow shot requires carried native bow and arrow Objects')
            profile = validate_profile(bow.current.tags.get(ARCHERY_PROFILE_TAG))
            if (profile['strength_compatible'] is not True
                    or profile['ammunition_type'] != arrow.current.obj_type
                    or self.end_time - self.start_time != profile['preparation_seconds']):
                raise ValueError('experimental bow shot lacks compatibility or matching ammunition/preparation facts')
            for prior in encounter.universe.event_history.values():
                if (type(prior) is Action and prior is not self
                        and prior.event_type == 'experimental bow shot'
                        and prior.target_id == self.target_id
                        and prior.id not in encounter.cancelled_action_list
                        and (prior.resolution is None or prior.resolution.outcome == 'released')
                        and abs(self.end_time - prior.end_time) < profile['between_release_seconds']):
                    raise ValueError('experimental bow shot violates its profile between-release interval')
            return PreparedSchedule.from_action(self)
        if self.instrument_id is not None and self.event_type not in ('swing', 'thrust'):
            if encounter.universe.get_object_by_id(self.instrument_id) is None:
                raise ValueError('action instrument must be an existing Object')
            from scheduling import UnsupportedScheduleExtension
            raise UnsupportedScheduleExtension(
                'Active instrument semantics require a reviewed native Action adapter')
        return PreparedSchedule.from_action(self)

    def resolve(self, difficulty_class):
        """
        Resolve the effects of this Action.
        """
        guard_legacy_action(self, effect=True)
        hit_type = self.hit_result(difficulty_class)
        if hit_type == "normal":
            self.do_normal_hit()
        elif hit_type == "critical":
            self.do_critical_hit()
        elif hit_type == "fatal":
            self.do_fatal_hit()
        elif hit_type == "hit self":
            self.do_critical_failure()
        elif hit_type == "drop weapon":
            self.do_drop_weapon()
        elif hit_type == "miss":
            self.do_miss()
        elif hit_type == "spectacular miss":
            self.do_spectacular_miss()

    # Actor Management
    def set_actor_id(self, actor_id):
        """
        Set the actor_id of the Action, making sure that it is an ObjectInstance.
        """
        self.actor_id = None
        actor = self.universe.get_object_by_id(actor_id)
        if actor is None:
            print("Ojo, eh! This shouldn't happen. set_actor_id() has no such actor.")
            return
        self.actor_id = actor_id

    def get_actor(self):
        """
        Get the instance of the actor for the Action.
        """
        return self.universe.get_object_by_id(self.actor_id)

    def get_actor_strategy(self):
        """
        Get the strategy used by the actor in the Action.
        """
        actor = self.get_actor()
        if actor is None:
            print("Ojo, eh! This shouldn't happen. get_actor_strategy() has no such actor.")
            return None
        return actor.strategy

    def get_actor_armor_id(self):
        """
        Get the id of the ArmorInstance used by the actor in the Action.
        """
        actor = self.get_actor()
        if actor is None:
            print("Ojo, eh! This shouldn't happen. get_actor_armor_id() has no such actor.")
            return None
        if isinstance(actor, BeingInstance):
            return actor.get_armor_id()
        return None

    # Target Management
    def set_target_id(self, target_id):
        """
        Set the target_id of the Action, making sure that it is an ObjectInstance.
        """
        self.target_id = None
        target = self.universe.get_object_by_id(target_id)
        if target is None:
            print("Ojo, eh! This shouldn't happen. set_target_id() has no such target.")
            return
        self.target_id = target_id

    def get_target(self):
        """
        Get the instance of the target of the Action.
        """
        return self.universe.get_object_by_id(self.target_id)

    def get_target_strategy(self):
        """
        Get the strategy used by the target of the Action.
        """
        target = self.get_target()
        if target is None:
            print("Ojo, eh! This shouldn't happen. get_target_strategy() has no such target.")
            return None
        return target.strategy

    def get_target_armor_id(self):
        """
        Get the id of the ArmorInstance used by the target in the Action.
        """
        target = self.get_target()
        if target is None:
            print("Ojo, eh! This shouldn't happen. get_target_armor_id() has no such target.")
            return None
        if isinstance(target, BeingInstance):
            return target.get_armor_id()
        return None

    # Instrument Management
    def set_instrument_id(self, instrument_id):
        """
        Set the instrument_id used by the actor, making sure that it is a valid instrument type.
        """
        self.instrument_id = None
        instrument = self.universe.get_object_by_id(instrument_id)
        if instrument is None:
            print("Ojo, eh! This shouldn't happen. set_instrument_id() has no such instrument.")
            return
        self.instrument_id = instrument_id

    def get_instrument(self):
        """
        Get the instance of the instrument used for the Action.
        """
        return self.universe.get_object_by_id(self.instrument_id)

    # Strategy Management
    def set_strategy(self, strategy):
        """
        Set the strategy used by the actor. If none is given, make a default one.
        """
        if isinstance(strategy, Strategy):
            print("Ojo, eh! This shouldn't happen. set_strategy() is not setting a Strategy, default new Strategy created.")
            self.strategy = strategy
        else:
            self.strategy = Strategy()

    # Damage Calculation and Application
    def damage_potential(self):
        """
        Get the base damage that can be done by the instrument in the Action.
        """
        instrument = self.get_instrument()
        if self.event_type == 'swing':
            if instrument.Sd() is None:
                return 0
            return instrument.Sd()
        elif self.event_type == 'thrust':
            if instrument.Td() is None:
                return 0
            return instrument.Td()
        return 0

    def _resolve_damage_to_target_shield(self, damage):
        """
        Apply damage to the target's shield and return the amount that gets through.
        """
        # See if damage hits a shield
        guard_legacy_action(self, effect=True)
        target = self.get_target()
        if not isinstance(target, BeingInstance):
            return damage
        shields = target.shielded_with(self.universe)
        target_shield_location = get_random_key(shields)
        target_shield_id = shields.get(target_shield_location)
        return self._resolve_damage_to_shield(target_shield_id, damage)

    def _resolve_damage_to_actor_shield(self, damage):
        """
        Apply damage to the actor's shield and return the amount that gets through.
        """
        # See if damage hits a shield
        guard_legacy_action(self, effect=True)
        actor = self.get_actor()
        if not isinstance(actor, BeingInstance):
            return damage
        shields = actor.shielded_with(self.universe)
        actor_shield_location = get_random_key(shields)
        actor_shield_id = shields.get(actor_shield_location)
#        print(f"actor_shield: {actor_shield_id} location: {actor_shield_location} shields: {shields}")
        return self._resolve_damage_to_shield(actor_shield_id, damage)

    def _resolve_damage_to_shield(self, shield_id, damage):
        """
        Apply damage to a specified shield and return the amount that gets through.
        """
        guard_legacy_action(self, effect=True)
        shield_instance = self.universe.get_object_by_id(shield_id)
#        print(f"{shield_instance.to_json()}")
        if shield_instance is None:
#            print(f"No shield instance in _resolve_damage_to_actor_shield()")
            return damage
        if not isinstance(shield_instance, WeaponInstance):
#            print(f"Shield instance not a WeaponInstance in _resolve_damage_to_actor_shield()")
            return damage
        shield_size = shield_instance.get_weapon_size()
        # If a roll on a d10 is less than or equal to the shield size+4, the attack
        # hits the shield first and it will stop damage equal to the lesser of a) the
        # damage done in the attack and, b) the shield size. For each hit on the
        # shield,  the total damage in excess of the shield size is taken from the
        # shield’s hit points.
        shield_roll = roll_dice("1d10+0")
#        print(f"Shield size: {shield_size} shield roll: {shield_roll}")
        from action_calculations import shield_impact
        intercepted, remaining_damage = shield_impact(damage, shield_size, shield_roll)
        if intercepted:
            # Damage shield
            shield_instance.damage(damage)
#            print(f"Shield {shield_instance.name} was hit for {damage} damage leaving {shield_instance.current.hit_points} hit points")
#            print(f"{remaining_damage} gets through shield")
            return remaining_damage
        else:
#            print(f"All {damage} damage passes shield")
            pass
        return damage

    def _resolve_damage_to_target_armor(self, damage):
        """
        Apply damage to the target's armor and return the amount that gets through.
        """
        guard_legacy_action(self, effect=True)
        target_armor = self.universe.get_object_by_id(self.get_target_armor_id())
        if target_armor is None:
            return damage
        weapon = self.universe.get_object_by_id(self.instrument_id)
        if weapon is None:
            return damage
        attack_type = self.event_type
        penetration_types = weapon.get_penetration_types(attack_type)
        damage_to_armor = target_armor.damage_to_armor(damage, penetration_types)
        damage_through = target_armor.damage_through(damage, weapon, attack_type)
        target_armor.damage(damage_to_armor)
#        print(f"_resolve_damage_to_target_armor(): {target_armor.name} hit for {damage_to_armor} from {attack_type} leaving {target_armor.hit_points()}, penetration types: {penetration_types}, {damage_through} gets through")
        return damage_through

    def _resolve_damage_to_actor_armor(self, damage):
        """
        Apply damage to the actor's armor and return the amount that gets through.
        """
        guard_legacy_action(self, effect=True)
        actor_armor = self.universe.get_object_by_id(self.get_actor_armor_id())
        if actor_armor is None:
            return damage
        weapon = self.universe.get_object_by_id(self.instrument_id)
        if weapon is None:
            return damage
        attack_type = self.event_type
        penetration_types = weapon.get_penetration_types(attack_type)
        damage_to_armor = actor_armor.damage_to_armor(damage, penetration_types)
        damage_through = actor_armor.damage_through(damage, weapon, attack_type)
        actor_armor.damage(damage_to_armor)
#        print(f"PTs: {penetration_types} damage to armor: {damage_to_armor} damage through: {damage_through}")
        return damage_through

    # Hit Results and Types
    def roll_hits(self, roll, difficulty_class):
        """
        Determine if the roll is sufficient to hit.
        """
        actor = self.get_actor()
        if actor is None:
            print("Ojo, eh! This shouldn't happen. roll_hits() has no actor.")
            return False

        # Get the attacker's attack level
        actor_strategy = self.get_actor_strategy()
        aal = 0
        # Weapon skills are indexed by weapon *type*, not instance identifier.
        instrument = self.get_instrument()
        if isinstance(instrument, WeaponInstance):
            aal += actor.get_weapon_skill_level(instrument.current.obj_type)
        if actor_strategy is not None:
            aal += actor_strategy.attack 

        # Get the defender's defense level
        target_strategy = self.get_target_strategy()
        ddl = 0
        if target_strategy is not None:
            ddl = target_strategy.defense
        from action_calculations import attack_hits
        return attack_hits(roll, aal, ddl, difficulty_class)

    def hit_result(self, difficulty_class):
        """
        Determine the type of result from an attempt to hit.
        """
        guard_legacy_action(self, effect=True)
        from action_calculations import hit_outcome
        actor, target = self.get_actor(), self.get_target()
        if actor is None:
            roll_dice('1d20')  # Preserve the direct legacy helper's draw.
            print("Ojo, eh! This shouldn't happen. hit_result() has no actor.")
            return None
        return hit_outcome(difficulty_class, roll_dice, self.roll_hits,
            lambda dc: target.makes_save(target.current.abilities.CON, dc),
            lambda dc: actor.makes_save(actor.current.abilities.DEX, dc))

    def _distribute_hit_damage(self, outcome):
        guard_legacy_action(self, effect=True)
        from action_calculations import damage_path
        self_hit = outcome == 'hit self'
        potential = self.damage_potential()
        failed = False

        def legacy_damage_roll(dice):
            # Direct legacy helpers retain their old malformed-die fallback.
            # Pure evaluation never uses this mutating/error-suppressing adapter.
            nonlocal failed
            if failed:
                return 0
            try:
                return roll_dice(dice)
            except Exception:
                failed = True
                instrument = self.get_instrument()
                method = 'do_critical_hit' if outcome == 'critical' else 'do_normal_hit'
                print(f"Ojo, eh! This shouldn't happen. {method}() trying to roll 1d{{normal_damage}}.")
                print(f'event type: {self.event_type} normal_damage: {potential} SD: {instrument.Sd()} TD: {instrument.Td()}')
                return 0

        damage_path(outcome, potential, self.strategy.extra_damage,
            roll_dice if self_hit else legacy_damage_roll,
            self._resolve_damage_to_actor_shield if self_hit else self._resolve_damage_to_target_shield,
            self._resolve_damage_to_actor_armor if self_hit else self._resolve_damage_to_target_armor,
            lambda ordinary, critical: (self.get_actor() if self_hit else self.get_target()).damage(ordinary + critical))

    def do_normal_hit(self):
        guard_legacy_action(self, effect=True)
        self._distribute_hit_damage('normal')

    def do_critical_hit(self):
        guard_legacy_action(self, effect=True)
        self._distribute_hit_damage('critical')

    def do_critical_failure(self):
        guard_legacy_action(self, effect=True)
        self._distribute_hit_damage('hit self')

    def do_miss(self):
        """
        Resolve the effect of a miss.
        """
        guard_legacy_action(self, effect=True)
        actor = self.get_actor()
#        print(f"{actor.name} missed")

    def do_spectacular_miss(self):
        """
        Resolve the effect of a spectacular miss.
        """
        guard_legacy_action(self, effect=True)
        actor = self.get_actor()
#        print(f"{actor.name} missed spectacularly")

    def do_drop_weapon(self):
        """
        Resolve the effect of dropping a weapon used in the action.
        """
        guard_legacy_action(self, effect=True)
        actor = self.get_actor()
        if actor is None:
            print("Ojo, eh! This shouldn't happen. do_drop_weapon() has no actor.")
            return
        actor.drop_weapon(self.instrument_id)
#        print(f"{actor.name} dropped weapon")

    def do_fatal_hit(self):
        """
        Resolve the effect of a critical hit that kills the target outright.
        """
        guard_legacy_action(self, effect=True)
        target = self.get_target()
        if target is None:
            print("Ojo, eh! This shouldn't happen. do_fatal_hit() has no target.")
            return
        if target.hit_points() > -10:
            target.set_hit_points(-10)
#        print(f"{target.name} fatally hit leaving {target.current.hit_points} hit points")

    # Utility Methods
    def calculate_end_time(self, action_timing, timing_adjustment):
        """
        Determine when the Action will finish.
        """
        if action_timing is None:
            return self.start_time + 1
        if timing_adjustment >= action_timing:
            return self.start_time + 1
        else: 
            return self.start_time + action_timing - timing_adjustment
