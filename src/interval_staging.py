"""Inactive native whole-interval staging (5C1), with no publication API.

The private read fence overlays reviewed data during existing snapshot capture;
no cloned Encounter, live walker, resolver, callback, or temporary write executes.
Process-local identity/read tokens are dependencies, not a save/replay format.
"""
from dataclasses import dataclass, fields, is_dataclass, replace
import hashlib
import inspect
import math
import random
import weakref
from types import MappingProxyType, MethodType, FunctionType
from _thread import RLock

from action_evaluation import (EvaluationIntegrityError, UnsupportedEvaluation,
    capture_snapshot, freeze, native_data, position, GrappleStateEffect, StunEffect, SubdualEffect)
from observer_proposals import capture_observer_context, build_supported_candidate
from spatial.state import CartesianPosition, SpatialState, integrate_position
from spatial.frame import LocalFrame
from measured_values import truncate_position, truncate_measurement
from encounter import Encounter
from universe import Universe
from action_choice import ChoiceBook, ChoiceView, ChoiceMember, Reservation, _Accepted, declaration
from scheduling import PreparedSchedule
from action import Action
from activities import RunAction, SpotAction, ThrowAction, ShootAction, PickUpAction, ReadyWeaponAction, ShieldEquipmentAction, ReadyPreparationAction, DelayAction
from melee_combat import MeleeStrike
from melee_defense import MeleeDefense
from group_observation import ObserveGroupAction, SampledGroupObservation
from history_conversation import AskAboutPastAction
from being import BeingInstance, BeingDefinition
from object import ObjectInstance, ObjectRegistry, ObjectDefinition
from weapon import WeaponInstance, WeaponDefinition
from armor import ArmorInstance, ArmorDefinition
from statistical_group import StatisticalGroup
from physiology_registry import PhysiologyRegistry
from field_interpretation import FieldInterpreter
from field_observation import BeliefLedger
from location_observation import LocationEvidenceLedger
from encounter_fatigue_bridge import FrozenFatigueFrame
from library import Library
from skill import Skills, SkillDictionary
from abilities import Abilities
from states import States
from exertion import Exertion
from throwing import ProjectileFlight, ProjectileBoundaryState


_ISSUED_CANDIDATES = {}  # Process-local native issuance, never serialized.


class IntervalIntegrityError(EvaluationIntegrityError):
    """Invalid committed checkpoint or incomplete interval candidate."""


class StaleInterval(IntervalIntegrityError):
    """The captured authority/dependency identity or content has changed."""


def _require(test, reason):
    if not test:
        raise IntervalIntegrityError(reason)


_ACTIONS = (Action, RunAction, SpotAction, ThrowAction, ShootAction, PickUpAction, ReadyWeaponAction, ShieldEquipmentAction, ReadyPreparationAction, DelayAction, MeleeStrike, MeleeDefense,
            ObserveGroupAction, AskAboutPastAction)
_OBJECTS = (BeingInstance, ObjectInstance, WeaponInstance, ArmorInstance, StatisticalGroup)
# Pin methods at import, before any user-provided extension is inspected. This
# includes inherited read methods invoked by older native capture adapters.
_CLASSES = (Encounter, Universe, ChoiceBook, ObjectRegistry, *_ACTIONS, *_OBJECTS,
            SpatialState, CartesianPosition, LocalFrame, PhysiologyRegistry,
            FrozenFatigueFrame, SampledGroupObservation, FieldInterpreter, BeliefLedger,
            LocationEvidenceLedger,
            BeingDefinition, ObjectDefinition, WeaponDefinition, ArmorDefinition, Library,
            Skills, SkillDictionary, Abilities, States, Exertion,
            ProjectileFlight, ProjectileBoundaryState, random.Random)
_METHODS = {(cls, name): inspect.getattr_static(cls, name)
            for cls in _CLASSES for name in dir(cls)
            if callable(inspect.getattr_static(cls, name))}
_METHODS.update({(cls,name):inspect.getattr_static(cls,name,None) for cls in _CLASSES
    for name in ('__getattr__','on_schedule','on_completed')})

# Resolve the expected owner once, while retaining the entire prefix of each
# MRO. Runtime shadowing on a more-derived class must still fail closed.
_METHOD_LOOKUPS = []
for (cls, name), expected in _METHODS.items():
    shadow_namespaces = []
    owner_namespace = None
    for base in cls.__mro__:
        namespace = base.__dict__
        if name in namespace:
            owner_namespace = namespace
            break
        shadow_namespaces.append(namespace)
    _METHOD_LOOKUPS.append((cls, name, expected, tuple(shadow_namespaces),
                            owner_namespace))


def _guard_methods():
    # Keep validating live class dictionaries, but avoid rebuilding a generator
    # and scanning every MRO for every guarded Action during sustained steps.
    for cls, name, expected, shadow_namespaces, owner_namespace in _METHOD_LOOKUPS:
        if any(name in namespace for namespace in shadow_namespaces):
            raise UnsupportedEvaluation(f'unreviewed {cls.__name__}.{name} interval hook')
        actual = None if owner_namespace is None else owner_namespace.get(name)
        if actual is not expected:
            raise UnsupportedEvaluation(f'unreviewed {cls.__name__}.{name} interval hook')


@dataclass(frozen=True)
class AuthorityReference:
    role: str
    key: str
    identity: int


@dataclass(frozen=True)
class IntervalCheckpoint:
    encounter: AuthorityReference
    universe: AuthorityReference
    start: float
    last_processed_boundary: int
    schedule_revision: int
    read_set: tuple
    dependency_token: str
    schema: str = 'native-interval-checkpoint-v1-process-local-inactive'


@dataclass(frozen=True)
class MovementSegment:
    start: float
    end: float
    velocities: object
    before: object
    after: object


@dataclass(frozen=True)
class ProjectileMotionUpdate:
    object_id: str
    prior_flight: ProjectileFlight
    next_flight: ProjectileFlight
    state: ProjectileBoundaryState


def _apply_profile_target_reaction(movement, positions, target_id, event_time,
                                   boundary, contact_position, direction,
                                   target_velocity_before,
                                   target_velocity_after):
    """Apply a supported collision impulse to the remaining boundary path."""
    delta_speed = target_velocity_after - target_velocity_before
    if abs(delta_speed) <= 1e-12 or boundary <= event_time:
        return
    delta = tuple(component * delta_speed for component in direction)
    segments = []
    reaction_started = False
    current_target_position = contact_position

    def with_reaction(velocity):
        return tuple(velocity[index] + delta[index] for index in range(3))

    for segment in movement:
        if segment.end <= event_time or segment.start >= boundary:
            segments.append(segment)
            if segment.end <= event_time and target_id in segment.after:
                current_target_position = segment.after[target_id]
            continue
        if segment.start < event_time < segment.end:
            before_event = dict(segment.before)
            event_positions = dict(segment.after)
            for identity, velocity in segment.velocities.items():
                origin = segment.before[identity]
                event_positions[identity] = integrate_position(origin, velocity,
                    event_time - segment.start)
            before_event.setdefault(target_id, contact_position)
            event_positions.setdefault(target_id, contact_position)
            segments.append(MovementSegment(segment.start, event_time,
                segment.velocities, MappingProxyType(before_event),
                MappingProxyType(event_positions)))
            current_target_position = event_positions[target_id]
            velocities = dict(segment.velocities)
            prior_velocity = velocities.get(target_id, (0.0, 0.0, 0.0))
            velocities[target_id] = with_reaction(prior_velocity)
            after_positions = dict(event_positions)
            after_positions[target_id] = integrate_position(
                current_target_position, velocities[target_id],
                segment.end - event_time)
            segments.append(MovementSegment(event_time, segment.end,
                MappingProxyType(velocities), MappingProxyType(event_positions),
                MappingProxyType(after_positions)))
            current_target_position = after_positions[target_id]
            reaction_started = True
            continue
        if segment.start >= event_time:
            before = dict(segment.before)
            before[target_id] = current_target_position
            velocities = dict(segment.velocities)
            velocities[target_id] = with_reaction(
                velocities.get(target_id, (0.0, 0.0, 0.0)))
            after = dict(segment.after)
            after[target_id] = integrate_position(current_target_position,
                velocities[target_id], segment.end - segment.start)
            segments.append(MovementSegment(segment.start, segment.end,
                MappingProxyType(velocities), MappingProxyType(before),
                MappingProxyType(after)))
            current_target_position = after[target_id]
            reaction_started = True
    if not reaction_started:
        segments.append(MovementSegment(event_time, boundary,
            MappingProxyType({target_id: delta}),
            MappingProxyType({target_id: contact_position}),
            MappingProxyType({target_id: integrate_position(contact_position,
                delta, boundary-event_time)})))
    movement[:] = sorted(segments, key=lambda row: (row.start, row.end))
    positions[target_id] = current_target_position


def _profile_supported_collision(snapshot, flight, projectile_id, contact,
                                movement):
    """Resolve one explicitly authored target profile at contact."""
    target = snapshot.entities.get(contact.object_id)
    projectile = snapshot.entities.get(projectile_id)
    if (target is None or projectile is None
            or target.data.get('collision_profile_id') is None):
        intended_endpoint_contact = (target is not None
            and flight.target_id == target.id)
        if (target is not None and flight.aim_mode == 'fixed'
                and flight.aim_position is not None
                and flight.aim_radius_m is not None):
            from spatial.state import CartesianPosition
            aim_point = CartesianPosition(*flight.aim_position)
            intended_endpoint_contact = intended_endpoint_contact or (
                math.dist(contact.entry_position.as_tuple(),
                    flight.aim_position) <= flight.aim_radius_m + 1e-9)
            if (target.category != 'being' and target.geometry is not None
                    and target.geometry.contains(aim_point, target.position)):
                intended_endpoint_contact = True
        if (target is not None and projectile is not None
                and target.category != 'being'
                and target.data.get('collision_profile_id') is None
                and not intended_endpoint_contact
                and contact.entry_time < flight.impact_time - 1e-9):
            raise UnsupportedEvaluation(
                'incidental Object contact before the declared projectile '
                f'endpoint ({target.id}) requires an explicit supported collision profile')
        return None
    profile_id = target.data['collision_profile_id']
    from projectile_physics import (COLLISION_PROFILES, projectile_mass_kg,
                                    resolve_collision_1d)
    profile = COLLISION_PROFILES.get(profile_id)
    projectile_type = (projectile.obj_type or '').casefold()
    if profile is None:
        raise UnsupportedEvaluation(
            f'explicit collision profile {profile_id!r} is not registered')
    arrow_pair = (profile.projectile_kind == 'pointed arrow/bolt'
        and ('arrow' in projectile_type or 'bolt' in projectile_type))
    blunt_stone_pair = (profile.profile_id in (
            'blunt_stone_wood_no_penetration',
            'blunt_stone_stone_no_penetration')
        and profile.projectile_kind == 'blunt thrown stone'
        and 'stone' in projectile_type and target.category == 'object')
    # These four versioned rows are the explicit low-speed calibration pairs.
    # The target's profile ID supplies its authored geometry; require the
    # native projectile Object type to identify the paired material/kind.
    calibrated_pair_material = {
        'wood_wood': 'wood',
        'metal_metal': 'metal',
        'stone_stone': 'stone',
        'elastic_ball_rigid': 'elastic ball',
    }.get(profile.profile_id)
    calibrated_object_pair = (calibrated_pair_material is not None
        and profile.projectile_kind in ('any', calibrated_pair_material)
        and calibrated_pair_material in projectile_type
        and target.category == 'object')
    siege_stone_pair = (profile.profile_id == 'blunt_stone_wood'
        and profile.projectile_kind == 'blunt stone'
        and 'stone' in projectile_type and target.category == 'object')
    if not (arrow_pair or blunt_stone_pair or calibrated_object_pair
            or siege_stone_pair):
        raise UnsupportedEvaluation(
            f'collision profile {profile_id!r} does not support projectile '
            f'{projectile.obj_type!r}')
    if (target.category == 'being'
            and profile_id != 'arrow_soft_tissue_030m'):
        raise UnsupportedEvaluation(
            'Being contact requires the explicit arrow_soft_tissue_030m profile')
    if (target.category == 'being'
            and target.data.get('armor_id') is not None):
        raise UnsupportedEvaluation(
            'arrow_soft_tissue_030m is limited to an explicitly unarmored Being')
    target_segments = [row for row in movement
        if row.start <= contact.entry_time <= row.end]
    target_segment = None if not target_segments else target_segments[-1]
    target_velocity = ((0.0, 0.0, 0.0) if target_segment is None else
        target_segment.velocities.get(target.id, (0.0, 0.0, 0.0)))
    target_position_at_contact = target.position
    if target_segment is not None and target.id in target_segment.before:
        target_position_at_contact = integrate_position(
            target_segment.before[target.id], target_velocity,
            contact.entry_time-target_segment.start)
    if (target.category != 'being'
            and any(abs(value) > 1e-12 for value in target_velocity)):
        raise UnsupportedEvaluation(
            'provisional collision profile integration currently requires a stationary target; moving-target contact geometry remains supported')
    weight = projectile.data.get('weight')
    if type(weight) not in (int, float) or weight <= 0:
        raise UnsupportedEvaluation(
            'profile-supported missile collision requires projectile mass from its native Object')
    motion_start, _origin, initial_velocity = flight.active_motion_at(
        contact.entry_time)
    elapsed = contact.entry_time - motion_start
    vx, vy, vz = initial_velocity
    incoming = (vx, vy, vz-10.0*elapsed)
    speed = math.sqrt(sum(value*value for value in incoming))
    if speed <= 0:
        raise UnsupportedEvaluation('profile-supported collision has no incoming speed')
    direction = tuple(value/speed for value in incoming)
    target_axial_velocity = sum(a*b for a, b in zip(target_velocity, direction))
    target_mass = None
    if target.category == 'being':
        target_weight = target.data.get('weight')
        if type(target_weight) not in (int, float) or target_weight <= 0:
            raise UnsupportedEvaluation(
                'profile-supported Being contact requires native target mass')
        target_mass = projectile_mass_kg(target_weight)
    result = resolve_collision_1d(
        projectile_mass=projectile_mass_kg(weight), target_mass=target_mass,
        projectile_velocity=speed, target_velocity=target_axial_velocity,
        profile=profile)
    outgoing = tuple(result.projectile_velocity_after_m_s*value
                     + incoming[index] - speed*value
                     for index, value in enumerate(direction))
    receipt = (profile.profile_id, result.mode, target.id,
        contact.entry_time, contact.exit_time, *contact.entry_position.as_tuple(),
        result.incoming_relative_speed_m_s, result.outgoing_relative_speed_m_s,
        result.relative_energy_before_j, result.relative_energy_after_j,
        result.dissipated_energy_j, result.momentum_before_kg_m_s,
        result.momentum_after_kg_m_s, result.support_reaction_impulse_kg_m_s)
    reaction = ((target.id, direction, target_axial_velocity,
                 result.target_velocity_after_m_s, target_position_at_contact)
                if target.category == 'being' else None)
    if result.mode not in ('pass_through', 'rebound'):
        return result, receipt, None, reaction
    from throwing import project_trajectory_from_velocity
    projection = project_trajectory_from_velocity(velocity_m_s=outgoing,
        release_position=contact.entry_position,
        landing_elevation_m=flight.landing_elevation_m)
    segment = (contact.entry_time, *contact.entry_position.as_tuple(), *outgoing)
    continued = replace(flight,
        impact_time=contact.entry_time+projection.flight_time_s,
        landing_position=projection.landing_position,
        trajectory_segments=flight.trajectory_segments+(segment,),
        collision_receipts=flight.collision_receipts+(receipt,),
        collision_time=None, collision_position=None,
        collision_object_id=None, collision_object_ids=(),
        status='in_flight', landing_recorded_at=None)
    return result, receipt, continued, reaction


def _first_geometry_contact(snapshot, flight, projectile_id, movement, *,
                            after_time=None):
    """Return the earliest represented Object or Being contact in this interval."""
    from spatial.ballistic_contacts import (BallisticSegmentPlacement,
        _CapsuleGeometry, query_ballistic_segment_contacts)
    contacts = []
    feature_owners = {}
    for segment in movement:
        start = max(segment.start, flight.release_time+1e-9,
            -math.inf if after_time is None else after_time+1e-9)
        if flight.trajectory_segments:
            start = max(start, flight.trajectory_segments[-1][0]+1e-9)
        end = min(segment.end, flight.impact_time)
        if end <= start:
            continue
        motion_start, _origin, base_velocity = flight.active_motion_at(start)
        origin = flight.position_at(start)
        offset = start - motion_start
        vx, vy, vz = base_velocity
        segment_flight = replace(flight, release_time=start,
            release_position=origin,
            velocity_m_s=(vx, vy, vz-10.0*offset),
            trajectory_segments=(), collision_receipts=(),
            embedded_in_target_id=None, collision_time=None,
            collision_position=None, collision_object_id=None,
            collision_object_ids=(), aim_arrival_time=None)
        placements = []
        for entity in snapshot.entities.values():
            if (entity.id in (projectile_id, flight.attacker_id)
                    or entity.position is None):
                continue
            if (flight.collision_receipts
                    and flight.collision_receipts[-1][1] == 'pass_through'
                    and entity.id == flight.collision_receipts[-1][2]
                    and start < flight.collision_receipts[-1][4]):
                # The same continuous overlap is one traversal, not another
                # impact. Other Objects remain candidates during this interval.
                continue
            object_start = segment.before.get(entity.id, entity.position)
            velocity = segment.velocities.get(entity.id, (0.0, 0.0, 0.0))
            geometry = entity.geometry
            if geometry is None and entity.category == 'being':
                height = entity.data.get('height') or entity.data.get('length')
                weight = entity.data.get('weight')
                if type(height) not in (int, float) or type(weight) not in (int, float):
                    raise UnsupportedEvaluation(
                        'continuous Being contact requires represented height and weight')
                from archery_geometry import being_hit_envelope
                try:
                    envelope = being_hit_envelope(position=object_start,
                        height_inches=height, weight_lb=weight,
                        posture=entity.data.get('posture') or 'standing',
                        facing=entity.data.get('hex_facing'))
                except (TypeError, ValueError) as exc:
                    raise UnsupportedEvaluation(
                        f'continuous Being contact envelope is unavailable: {exc}') from exc
                geometry = _CapsuleGeometry(CartesianPosition(*(
                    value-origin for value, origin in zip(
                        envelope.axis_start.as_tuple(), object_start.as_tuple()))),
                    CartesianPosition(*(value-origin for value, origin in zip(
                        envelope.axis_end.as_tuple(), object_start.as_tuple()))),
                    envelope.radius_m)
                feature_regions = entity.data.get('archery_feature_regions', {})
                if feature_regions:
                    from spatial.geometry import Sphere
                    from archery_features import feature_center
                    for feature_id, region in feature_regions.items():
                        center = feature_center(object_start, region)
                        placement_id = f'{entity.id}#archery-feature:{feature_id}'
                        feature_owners[placement_id] = entity.id
                        placements.append(BallisticSegmentPlacement(
                            placement_id, Sphere(region['radius_m']), center,
                            tuple(velocity)))
            if geometry is None:
                continue
            placements.append(BallisticSegmentPlacement(entity.id,
                geometry, object_start, tuple(velocity)))
        from arena_hex_map import terminal_surfaces_from_encounter_map
        from spatial.geometry import AxisAlignedBox
        for surface_id, center_m, size_m in terminal_surfaces_from_encounter_map(
                snapshot.encounter_map):
            if surface_id in snapshot.entities:
                raise UnsupportedEvaluation(
                    'terminal-surface identity collides with a native Object ID')
            placements.append(BallisticSegmentPlacement(surface_id,
                AxisAlignedBox(*size_m), CartesianPosition(*center_m)))
        if placements:
            rows = query_ballistic_segment_contacts(segment_flight,
                tuple(placements), projectile_id=projectile_id,
                start_time=start, end_time=end)
            contacts.extend(replace(row,
                object_id=feature_owners.get(row.object_id, row.object_id))
                for row in rows)
    if not contacts:
        return None
    earliest = min(row.entry_time for row in contacts)
    tied = tuple(row for row in contacts
                 if row.entry_time <= earliest + 1e-9)
    tower_ids = {entity.id for entity in snapshot.entities.values()
        if entity.category == 'weapon'
        and entity.data.get('tower_shield_plant') is not None}
    tower_ties = tuple(sorted({row.object_id for row in tied
                               if row.object_id in tower_ids}))
    selected_ids = (tower_ties[:1] if tower_ties else
        tuple(sorted({row.object_id for row in tied})))
    by_id = {row.object_id: row for row in tied}
    return tuple(by_id[identity] for identity in selected_ids)


def _first_deflect_interception(snapshot, flight, projectile_id, movement,
                                rng, spent_deflects, *, preview=False):
    """Resolve the earliest aware, readied Deflect at its actual reach event."""
    from spatial.ballistic_contacts import (BallisticSegmentPlacement,
        Sphere, query_ballistic_segment_contacts)
    from melee_combat import reference_arm_length_inches, INCHES_TO_METERS
    from projectile_physics import deflect_short_flight_penalty, spherical_cap_direction
    from throwing import project_trajectory_from_velocity
    from hand_resources import functional_hands
    from throwing import _LIGHT_LOAD_UPPER_LB
    from spatial.visibility import trace_sightline

    def full_path_awareness(actor):
        """Require awareness at the last committed boundary before release,
        at every subsequent boundary, and in the current pre-action snapshot.

        This rejects a stale current awareness set after a clear/reacquire gap;
        it does not infer an observation from another Being or future state.
        """
        rows = actor.data.get('target_awareness_history', ())
        arena_observations = actor.data.get('arena_projectile_observations')
        if arena_observations is not None:
            if type(arena_observations) is not tuple:
                return False
            # A native Arena ledger is authoritative for passive visual
            # evidence. Require a visible in-flight observation at every
            # committed boundary from the first whole boundary after release
            # through the latest committed boundary before this interval. A carried sighting before
            # release does not substitute for flight observation, and a
            # blocked/lost boundary cannot be bridged by stale Awareness.
            by_boundary = {}
            for row in arena_observations:
                if (type(row) is not tuple or len(row) != 4
                        or row[0] != projectile_id
                        or type(row[1]) is not int
                        or type(row[2]) is not str
                        or type(row[3]) is not bool):
                    continue
                by_boundary.setdefault(row[1], []).append(row)
            first_boundary = max(1, math.ceil(flight.release_time - 1e-12))
            for boundary in range(first_boundary, snapshot.boundary):
                if not any(row[2] == 'in_flight' and row[3]
                        for row in by_boundary.get(boundary, ())):
                    return False
            return True
        from native_live_history import HistoryPrefixView
        first_full_boundary = max(1, math.floor(flight.release_time))
        if type(rows) is HistoryPrefixView:
            # The protected prefix stores TargetIntervalRecord values.
            # Inspect only the suffix covering this flight's committed span.
            from atomic_publication import TargetIntervalRecord
            committed = reversed(rows)
            for boundary in range(snapshot.boundary - 1, first_full_boundary - 1, -1):
                record = next(committed, None)
                if (type(record) is not TargetIntervalRecord
                        or record.encounter_id != snapshot.encounter_id
                        or record.boundary != boundary
                        or projectile_id not in record.state.aware_of):
                    return False
            return projectile_id in snapshot.awareness.get(actor.id, ())
        if type(rows) is not tuple:
            return False
        by_boundary = {}
        for row in rows:
            if (type(row) is not tuple or len(row) != 2
                    or type(row[0]) is not int or row[0] in by_boundary
                    or type(row[1]) is not tuple):
                return False
            by_boundary[row[0]] = row[1]
        # Include the last committed boundary at or before release: awareness
        # acquired after launch cannot be used retroactively to justify an
        # earlier part of the observed trajectory.
        for boundary in range(first_full_boundary, snapshot.boundary):
            if (boundary not in by_boundary
                    or projectile_id not in by_boundary[boundary]):
                return False
        return projectile_id in snapshot.awareness.get(actor.id, ())

    candidates = []
    missile = snapshot.entities.get(projectile_id)
    missile_weight = None if missile is None else missile.data.get('weight')
    if (type(missile_weight) not in (int, float) or not math.isfinite(missile_weight)
            or missile_weight <= 0):
        return None
    # The thrower is not the observer for every defender. Each ready defender
    # must have their own committed evidence of this exact missile.
    for action in snapshot.actions.values():
        if (action.family != 'defense' or action.lifecycle != 'finished'
                or action.data.get('kind') != 'deflect'
                or action.data.get('ready_at') is None
                or action.data['ready_at'] > snapshot.boundary
                or action.id in spent_deflects):
            continue
        actor = snapshot.entities.get(action.actor_id)
        if (actor is None or actor.category != 'being' or actor.position is None
                or not full_path_awareness(actor)
                or actor.data.get('skills', {}).get('unarmed combat', 0) <= 0
                or actor.data.get('posture') in ('helpless', 'unconscious', 'dead')
                or not any(hand in ('left hand', 'right hand') for hand in
                    functional_hands(dict(actor.data.get('body_parts', {})),
                        dict(actor.data.get('states', {}))))):
            continue
        strength = actor.data.get('abilities', {}).get('STR')
        if type(strength) is not int or strength not in _LIGHT_LOAD_UPPER_LB:
            continue
        # R72 retains the native light-load weight ceiling. Inventory is
        # collected from identity-bearing native references and contained
        # Objects; missing weights refuse eligibility rather than guessing.
        inventory_ids = list(actor.data.get('possessions', ()))
        inventory_ids.extend(actor.data.get('weapons', ()))
        inventory_ids.extend(value for value in actor.data.get('body_parts', {}).values()
                             if value is not None)
        if actor.data.get('armor_id') is not None:
            inventory_ids.append(actor.data['armor_id'])
        visited, carried_weight = set(), 0.0
        inventory_ok = True
        while inventory_ids:
            item_id = inventory_ids.pop()
            if item_id in visited:
                continue
            visited.add(item_id)
            item = snapshot.entities.get(item_id)
            weight = None if item is None else item.data.get('weight')
            if (type(weight) not in (int, float) or not math.isfinite(weight)
                    or weight < 0):
                inventory_ok = False
                break
            carried_weight += float(weight)
            inventory_ids.extend(row.id for row in snapshot.entities.values()
                                 if row.data.get('parent_container_id') == item_id)
        if (not inventory_ok or carried_weight + missile_weight
                > _LIGHT_LOAD_UPPER_LB[strength]):
            continue
        try:
            reach = (reference_arm_length_inches(
                height_inches=actor.data.get('height'),
                length_inches=actor.data.get('length')) * INCHES_TO_METERS)
        except (TypeError, ValueError):
            continue
        if reach <= 0:
            continue
        candidates.append((action, actor, reach))
    if not candidates:
        return None

    # A reachable hand is not a chance to Deflect a missile that already
    # struck an intervening body. At exact equality, the physical contact
    # owns the event: Deflect is eligible only when reach entry precedes that
    # contact, never as a retroactive rescue. Preserve the ordinary flight
    # chronology; only an explicitly profiled pass-through/rebound keeps the
    # original flight eligible beyond that first contact in this interval.
    blocking_contact_time = None
    prior_contacts = _first_geometry_contact(snapshot, flight, projectile_id,
        movement)
    if prior_contacts:
        first_contact = prior_contacts[0]
        physical = _profile_supported_collision(snapshot, flight, projectile_id,
            first_contact, movement)
        if physical is None or physical[2] is None:
            blocking_contact_time = first_contact.entry_time

    def visible_through_path(actor, end_time):
        """Reject a readied interception hidden during the incoming flight.

        Boundary-owned awareness remains the authority for acquisition and
        reacquisition. Between those boundaries, check represented opaque
        geometry along the complete path. Coarse deterministic intervals are
        recursively split whenever swept ray and obstacle bounds overlap;
        unresolved overlaps refuse the attempt. This is deliberately
        fail-closed for modeled shapes. Unrepresented light, terrain and
        Objects without geometry do not become visible or transparent by
        inference.
        """
        start_time = max(flight.release_time + 1e-9,
            min((row.start for row in movement), default=end_time),
            flight.trajectory_segments[-1][0] + 1e-9
            if flight.trajectory_segments else flight.release_time + 1e-9)
        if end_time <= start_time:
            return True

        class SightlineEntity:
            __slots__ = ('geometry', 'visual_occlusion', 'position', 'data',
                         'parent_container_id')

            def __init__(self, entity, at_position):
                self.geometry = getattr(entity, 'geometry', None)
                self.visual_occlusion = getattr(entity, 'visual_occlusion', None)
                self.position = at_position
                self.data = entity.data
                self.parent_container_id = entity.data.get('parent_container_id')

            def get_position(self):
                return self.position

            def segment_intersection(self, start, end):
                return (None if self.geometry is None or self.position is None
                    else self.geometry.segment_interval(start, end, self.position))

        def sightline_sample(at):
            path_segment = next((row for row in movement
                if row.start <= at <= row.end), None)
            if path_segment is None:
                return None
            actor_origin = path_segment.before.get(actor.id, actor.position)
            actor_velocity = path_segment.velocities.get(actor.id, (0, 0, 0))
            observer_position = integrate_position(actor_origin, actor_velocity,
                at-path_segment.start)
            eye_height = actor.data.get('height') or actor.data.get('length')
            if type(eye_height) not in (int, float):
                return None
            observer_eye = CartesianPosition(observer_position.x,
                observer_position.y,
                observer_position.z + eye_height*INCHES_TO_METERS*.85)
            projectile_position = flight.position_at(at)
            if observer_eye == projectile_position:
                return (observer_eye, projectile_position, path_segment, {})
            placements = []
            opaque_bounds = {}
            for entity in snapshot.entities.values():
                if entity.id in (actor.id, projectile_id):
                    continue
                origin = path_segment.before.get(entity.id, entity.position)
                if origin is None:
                    current = None
                else:
                    velocity = path_segment.velocities.get(entity.id, (0, 0, 0))
                    current = integrate_position(origin, velocity,
                        at-path_segment.start)
                placements.append((entity.id, SightlineEntity(entity, current)))
                optics = getattr(entity, 'visual_occlusion', None)
                geometry = getattr(entity, 'geometry', None)
                if (current is not None and geometry is not None and optics is not None
                        and optics.opacity == 1.0 and entity.data.get(
                            'parent_container_id') in (None, 'universe')):
                    try:
                        opaque_bounds[entity.id] = geometry.bounds(current)
                    except (AttributeError, TypeError, ValueError):
                        return None
            sightline = trace_sightline(observer_eye, projectile_position,
                placements, exclude_ids=(actor.id, projectile_id))
            if sightline.status == 'blocked':
                return None
            return (observer_eye, projectile_position, path_segment,
                    opaque_bounds)

        def boxes_overlap(first, second):
            return all(a_low <= b_high and b_low <= a_high
                for a_low, a_high, b_low, b_high in zip(
                    first.minimum.as_tuple(), first.maximum.as_tuple(),
                    second.minimum.as_tuple(), second.maximum.as_tuple()))

        def interval_clear(start, end, depth=0):
            middle = (start + end) / 2.0
            left, center, right = (sightline_sample(value)
                for value in (start, middle, end))
            if left is None or center is None or right is None:
                return False
            opaque_ids = set(left[3]) | set(center[3]) | set(right[3])
            possible_occlusion = False
            if opaque_ids:
                from spatial.geometry import Bounds3D
                ray_points = [point for row in (left, center, right)
                              for point in row[:2]]
                motion_start, _origin, velocity = flight.active_motion_at(start)
                apex = motion_start + velocity[2] / 10.0
                if start < apex < end:
                    ray_points.append(flight.position_at(apex))
                ray_box = Bounds3D(CartesianPosition(
                    min(point.x for point in ray_points),
                    min(point.y for point in ray_points),
                    min(point.z for point in ray_points)), CartesianPosition(
                    max(point.x for point in ray_points),
                    max(point.y for point in ray_points),
                    max(point.z for point in ray_points)))
                for identity in opaque_ids:
                    obstacle_boxes = [row[3][identity] for row in
                        (left, center, right) if identity in row[3]]
                    obstacle_box = Bounds3D(CartesianPosition(
                        min(box.minimum.x for box in obstacle_boxes),
                        min(box.minimum.y for box in obstacle_boxes),
                        min(box.minimum.z for box in obstacle_boxes)),
                        CartesianPosition(
                        max(box.maximum.x for box in obstacle_boxes),
                        max(box.maximum.y for box in obstacle_boxes),
                        max(box.maximum.z for box in obstacle_boxes)))
                    if boxes_overlap(ray_box, obstacle_box):
                        possible_occlusion = True
                        break
            if not possible_occlusion:
                return True
            if depth >= 12 or end-start <= 1e-5:
                # An unresolved overlap is fail-closed. This can conservatively
                # refuse a near miss but cannot skip a represented opaque shape.
                return False
            return interval_clear(start, middle, depth+1) and interval_clear(
                middle, end, depth+1)

        cuts = {start_time, end_time}
        cuts.update(row.start for row in movement
                    if start_time < row.start < end_time)
        cuts.update(start_time + (end_time-start_time)*index/
                    max(1, math.ceil((end_time-start_time)/0.02))
                    for index in range(1,
                        max(1, math.ceil((end_time-start_time)/0.02))))
        ordered = sorted(cuts)
        return all(interval_clear(left, right)
                   for left, right in zip(ordered, ordered[1:]))

    contacts = []
    last_start = (flight.trajectory_segments[-1][0]
                  if flight.trajectory_segments else flight.release_time)
    for segment in movement:
        start = max(segment.start, flight.release_time + 1e-9,
                    last_start + 1e-9)
        end = min(segment.end, flight.impact_time,
            math.inf if blocking_contact_time is None else
                blocking_contact_time - 1e-9)
        if end <= start:
            continue
        motion_start, _origin, velocity = flight.active_motion_at(start)
        origin = flight.position_at(start)
        offset = start - motion_start
        vx, vy, vz = velocity
        segment_flight = replace(flight, release_time=start,
            release_position=origin, velocity_m_s=(vx, vy, vz-10.0*offset),
            trajectory_segments=(), collision_receipts=(),
            collision_time=None, collision_position=None,
            collision_object_id=None, collision_object_ids=(),
            aim_arrival_time=None)
        for action, actor, reach in candidates:
            for target_segment in movement:
                if not target_segment.start <= start <= target_segment.end:
                    continue
                target_velocity = target_segment.velocities.get(actor.id, (0,0,0))
                target_origin = target_segment.before.get(actor.id, actor.position)
                target_position = integrate_position(target_origin,
                    target_velocity, start-target_segment.start)
                stature_inches = actor.data.get('height') or actor.data.get('length')
                if type(stature_inches) not in (int, float):
                    continue
                posture = actor.data.get('posture') or 'standing'
                center_fraction = {'standing': .5, 'upright': .5,
                    'kneeling': .35, 'sitting': .275}.get(posture, 0.0)
                center = CartesianPosition(target_position.x,
                    target_position.y,
                    target_position.z + stature_inches*INCHES_TO_METERS*center_fraction)
                placement = BallisticSegmentPlacement(actor.id,
                    Sphere(reach), center, tuple(target_velocity))
                rows = query_ballistic_segment_contacts(segment_flight,
                    (placement,), projectile_id=projectile_id,
                    start_time=start, end_time=end)
                contacts.extend((row.entry_time, action.order, action.id,
                                 action, actor, row)
                                for row in rows
                                if visible_through_path(actor, row.entry_time))
    if not contacts:
        return None
    _time, _order, _identity, action, actor, contact = min(contacts)
    if preview:
        return contact.entry_time, action.id
    incoming_start, _origin, base_velocity = flight.active_motion_at(contact.entry_time)
    elapsed = contact.entry_time-incoming_start
    incoming = (base_velocity[0], base_velocity[1], base_velocity[2]-10.0*elapsed)
    penalty = deflect_short_flight_penalty(contact.entry_time-flight.release_time)
    armor_penalty = actor.data.get('armor_check_penalty')
    if type(armor_penalty) is not int:
        raise UnsupportedEvaluation('Deflect armor check penalty is unavailable')
    threshold = actor.data.get('abilities', {}).get('DEX')
    if type(threshold) is not int:
        raise UnsupportedEvaluation('Deflect Dexterity is unavailable')
    incoming_speed = math.sqrt(sum(value*value for value in incoming))
    speed_penalty = math.ceil(incoming_speed/(0.9144*5.0)-1e-12)
    threshold -= armor_penalty + penalty + speed_penalty
    rng.action_id = action.id
    # The native deterministic cursor exposes one die per draw. One 3d6 check
    # is therefore exactly three ordered d6 draws under this Action identity.
    roll = sum(rng.roll('1d6') for _ in range(3))
    margin = threshold-roll
    if margin < 0:
        receipt = ('deflect', 'deflect_failed', action.id, actor.id,
            contact.entry_time, contact.entry_time,
            *contact.entry_position.as_tuple(), roll, threshold, margin,
            penalty, speed_penalty)
        return replace(flight,
            collision_receipts=flight.collision_receipts+(receipt,)), action.id
    polar = action.data.get('deflect_polar_degrees', 0.0)
    azimuth = action.data.get('deflect_azimuth_degrees', 0.0)
    quantile, heading = rng.roll('1d100'), rng.roll('1d100')
    outgoing = spherical_cap_direction(incoming, polar, azimuth, margin,
        quantile_d100=quantile, heading_d100=heading)
    projection = project_trajectory_from_velocity(velocity_m_s=outgoing,
        release_position=contact.entry_position,
        landing_elevation_m=flight.landing_elevation_m)
    receipt = ('deflect', 'deflected', action.id, actor.id, contact.entry_time,
        contact.entry_time, *contact.entry_position.as_tuple(), roll,
        threshold, margin, penalty, speed_penalty, polar, azimuth,
        quantile, heading, incoming_speed,
        math.sqrt(sum(value*value for value in outgoing)))
    segment = (contact.entry_time, *contact.entry_position.as_tuple(), *outgoing)
    continued = replace(flight,
        impact_time=contact.entry_time+projection.flight_time_s,
        landing_position=projection.landing_position,
        trajectory_segments=flight.trajectory_segments+(segment,),
        collision_receipts=flight.collision_receipts+(receipt,),
        collision_time=None, collision_position=None,
        collision_object_id=None, collision_object_ids=(), status='in_flight',
        # A Deflected missile is now a free physical trajectory with its own
        # projected landing time. Do not retain the original Shoot/Throw miss
        # outcome: boundary staging treats unresolved misses as horizon-extended
        # flights, which would otherwise keep this redirect airborne forever.
        impact_outcome='deflected',
        landing_recorded_at=None,
        # Deflection changes a targeted Throw into a freely flying physical
        # projectile. Keeping its old intended target would let the legacy
        # targeted-arrival path override the chosen outgoing trajectory, and
        # keeping is_missile=False would skip subsequent geometry contacts.
        target_id=None, is_missile=True, aim_feature_id=None)
    return continued, action.id


def _order_projectile_updates_by_deflect_event(snapshot, updates, movement,
                                               spent_deflects):
    """Order incoming flights by their first eligible subsecond Deflect event.

    The earlier eligible missile consumes a readied one-projectile Deflect
    first. Source identity is only the stable tie breaker; it cannot make a
    later flight displace an earlier physical interception.
    """
    prioritized = []
    for update in updates:
        priority = None
        flight = update.next_flight
        if (flight.collision_object_id is None
                and update.prior_flight.status == 'in_flight'):
            priority = _first_deflect_interception(snapshot, flight,
                update.object_id, movement, None, spent_deflects, preview=True)
        event_time = math.inf if priority is None else priority[0]
        prioritized.append((event_time,
            update.prior_flight.source_effect_identity, update))
    return tuple(row[2] for row in sorted(prioritized,
        key=lambda row: (row[0], row[1])))


@dataclass(frozen=True)
class StartFence:
    time: float
    phase: str
    published_choices: tuple
    registered_action_ids: tuple
    started_action_ids: tuple
    metadata: object


@dataclass(frozen=True)
class RegistrationIntent:
    action: AuthorityReference
    choice_id: str
    accepted_packet: AuthorityReference
    metadata: object
    signature_from_final_native_declaration: bool = True


@dataclass(frozen=True)
class QueueProjection:
    pending: tuple
    finished: tuple
    cancelled: tuple
    event_registrations: tuple
    action_states: object
    choice_states: object
    reservations: tuple
    schedule_revision: int


@dataclass(frozen=True)
class ProvisionalRNG:
    role: str
    owner_identity: int | None
    before: tuple
    after: tuple
    core_trace: tuple
    observer_trace: tuple
    objective_trace: tuple
    apply_only_with_interval_commit: bool = True


@dataclass(frozen=True)
class IntervalCandidate:
    encounter_id: str
    boundary: int
    start_checkpoint: IntervalCheckpoint
    movement: tuple
    start_fences: tuple
    pre_action_snapshot: object
    supported_candidate: object
    provisional_rng: ProvisionalRNG
    proposed_authoritative_changes: object
    coverage: str = 'complete_supported_interval'
    ready_for_publication: bool = False
    remaining_dependencies: tuple = ('5C2_identity_preserving_atomic_publication_and_recovery',
        '5C3_activation_consumers_checkpoint_replay_compatibility')
    integrity_token: str = ''
    # A typed non-Action world-state operation; never part of Action coverage.
    adult_member_candidate: object = None
    projectile_updates: tuple = ()


@dataclass(frozen=True)
class _StagedReadFence:
    """Transient capture input. Live references never survive into the candidate."""
    encounter_identity: int
    boundary: int
    pending_ids: tuple
    events: object
    initialization: object
    registered: object
    states: object
    positions: object
    facings: object
    motion_velocities_m_s: object


def _digest(value):
    return hashlib.sha256(repr(value).encode()).hexdigest()


def _semantic(value, _memo=None):
    """Check/digest detached native proposal data, including hidden source views.

    Interval candidates are immutable DAGs: queue and receipt projections may
    share the same frozen substructure. Memoizing by object identity for this
    one traversal avoids re-walking those aliases without caching a digest or
    weakening later candidate-integrity validation.
    """
    from native_live_history import AppendOnlyHistory, HistoryPrefixView
    if type(value) is AppendOnlyHistory:
        return ('append_only_history', value.dependency_token())
    if type(value) is HistoryPrefixView:
        return ('history_prefix_view', value.dependency_token())
    memo = {} if _memo is None else _memo
    if value is None or type(value) in (str, int, float, bool):
        return value
    identity = id(value)
    if identity in memo:
        return memo[identity]
    if type(value) is tuple:
        result = tuple(_semantic(v, memo) for v in value)
    elif type(value) is MappingProxyType:
        result = tuple((_semantic(k, memo), _semantic(v, memo))
                       for k, v in value.items())
    elif type(value) in (set, frozenset):
        result = tuple(sorted((_semantic(v, memo) for v in value), key=repr))
    elif is_dataclass(value) and type(value).__dataclass_params__.frozen:
        result = (type(value).__module__, type(value).__name__, tuple(
            (f.name, _semantic(getattr(value, f.name), memo))
            for f in fields(value) if not (
                (type(value) is IntervalCandidate and f.name == 'integrity_token')
                # The checkpoint's dependency token seals the read set. Its
                # live equality and token are revalidated independently by
                # validate_interval_candidate; serializing the complete
                # historical read set into every candidate seal duplicated
                # that work at issuance, validation, and publication.
                or (type(value) is IntervalCheckpoint and f.name == 'read_set'))))
    else:
        raise UnsupportedEvaluation('opaque or mutable value escaped interval staging')
    memo[identity] = result
    return result


def _current_event_dependencies(encounter, live_choices, live_registered):
    """Return the scoped Event lookup and the authoritative IDs it depends on."""
    from native_live_history import encounter_index, retained_defense_users

    history = encounter.universe.event_history
    ready_deflects = encounter_index(encounter, 'ready_deflect_action_ids', ())
    live_ids = set(encounter.pending_action_list) | set(live_registered)
    members = {member.action.id: member.action for record in live_choices.values()
               for member in record.members}
    events = {}
    for identity in sorted(live_ids | members.keys()):
        action = history.get(identity)
        if action is not None:
            events[identity] = action
    reference_ids = set(ready_deflects)
    for action in (events | members).values():
        data = object.__getattribute__(action, '__dict__')
        for field in ('prepared_defense_action_id', 'feint_source_action_id',
                      'charge_continuation_source_id', 'touch_action_id',
                      'trip_source_action_id'):
            identity = data.get(field)
            if identity is not None:
                _require(type(identity) is str, 'native Event dependency must have a string identity')
                reference_ids.add(identity)
                if field == 'prepared_defense_action_id':
                    reference_ids.update(retained_defense_users(encounter.universe, identity))
    # Flights have a committed release Action even after it leaves the live
    # schedule. The release ID continues to own impact effects.
    registry = encounter.universe.object_registry.object_instances
    for identity in encounter.non_being_object_list:
        obj = registry.get(identity)
        if obj is None:
            continue
        flight = object.__getattribute__(obj, '__dict__').get('_projectile_flight')
        if type(flight) is ProjectileFlight and flight.status == 'in_flight':
            reference_ids.add(flight.source_action_id)
    lookup_ids = live_ids | members.keys() | reference_ids | set(encounter.cancelled_action_list)
    for identity in sorted(lookup_ids - events.keys()):
        action = history.get(identity)
        if action is not None:
            events[identity] = action
    return events, lookup_ids, reference_ids


def _validate_committed_event_dependencies(encounter, events, reference_ids):
    """A terminal source still has exactly one registered native owner."""
    book = encounter._choice_book
    for identity in reference_ids:
        if identity not in encounter.finished_action_list:
            continue
        action = events.get(identity)
        registration = book._registered.get(identity)
        choice = None if registration is None else book._choices.get(registration[0])
        _require(action is not None and action.id == identity
            and book._states.get(identity) == 'finished' and choice is not None
            and any(member.action is action for member in choice.members),
            'committed Event dependency has a missing or replaced native identity')


def _read_set(encounter):
    """Bounded native graph read token: identities, aliasing, values, revisions.

    Encounter/Universe backreferences are terminal; the selected authoritative
    roots below, not arbitrary unrelated Universe state, define the read set.
    Native opaque leaves (locks/functions) are tracked by identity, never called.
    """
    ed = object.__getattribute__(encounter, '__dict__'); world = ed['universe']
    from native_live_history import AppendOnlyHistory, retained_defense_users, retained_defense_source
    wd = object.__getattribute__(world, '__dict__'); book = ed['_choice_book']
    objects = object.__getattribute__(wd['object_registry'], '__dict__')['object_instances']
    # All registered Object identities protect registry alias/rebinding, while
    # content traversal covers only participants, holdings and Action references.
    keys = set(ed['being_list'] + ed['non_being_object_list'])
    live_choices = getattr(book, '_live_choices', book._choices)
    live_states = getattr(book, '_live_states', book._states)
    live_registered = getattr(book, '_live_registered', book._registered)
    events, lookup_ids, reference_ids = _current_event_dependencies(
        encounter, live_choices, live_registered)
    _validate_committed_event_dependencies(encounter, events, reference_ids)
    # Fence the authoritative lookup separately from accepted member data.
    event_slots = tuple((aid, id(events[aid]) if aid in events else None)
                        for aid in sorted(lookup_ids))
    retained_registrations = tuple(
        (aid, book._registered.get(aid), book._states.get(aid))
        for aid in sorted(reference_ids))
    for record in live_choices.values():
        for member in record.members:
            events[member.action.id] = member.action
    defense_sources = set()
    for action in events.values():
        data = object.__getattribute__(action, '__dict__')
        keys.update(v for k in ('actor_id', 'target_id', 'instrument_id') if (v := data.get(k)) is not None)
        source = retained_defense_source(action)
        if source is not None:
            defense_sources.add(source)
    defense_uses = tuple((aid, retained_defense_users(world, aid))
                         for aid in sorted(defense_sources))
    for key in tuple(keys):
        if key not in objects:
            continue
        data = object.__getattribute__(objects[key], '__dict__')
        if type(objects[key]) is BeingInstance:
            current = object.__getattribute__(data['current'], '__dict__')
            keys.update(x for x in current['body_parts'].values() if x is not None)
            if current['armor_id'] is not None: keys.add(current['armor_id'])
    def history_token(value):
        # These rows are closed frozen values, appended only by atomic
        # publication. Capture the full identity sequence so concurrent list
        # replacement, reorder, insertion or deletion is detected without
        # recursively copying every previously committed receipt. Strict
        # checkpoint/inspection paths still validate row content/fingerprints.
        if type(value) is AppendOnlyHistory:
            return ('immutable_append_history', value.dependency_token())
        return ('append_only_history', id(value), tuple(id(row) for row in value))

    roots = (
        ('encounter', {k:v for k,v in ed.items() if k not in ('universe','_choice_book')}),
        ('choice_book', {k:v for k,v in book.__dict__.items() if k not in
            ('encounter','lock','_choices','_states','_registered','_repeat_candidates')} | {
                '_live_choices': live_choices, '_live_states': live_states,
                '_live_registered': live_registered}),
        ('world_identity', id(world)), ('world_registry', id(wd['object_registry'])),
        ('native_live_indexes', tuple(sorted(__import__('native_live_history').encounter_index_store(encounter).items()))),
        ('object_registry', (id(objects),tuple((k,id(v)) for k,v in objects.items()))),
        ('event_registry', (id(wd['event_history']), len(wd['event_history']), event_slots)),
        ('retained_registrations', retained_registrations),
        ('retained_defense_uses', defense_uses),
        ('objects', {key:objects[key] for key in sorted(keys) if key in objects}),
        ('events', events), ('library', wd['library']),
        ('schedule', (wd['_schedule_revision'],id(wd['_schedule_lock']),id(wd['_choice_books']),
            tuple(
                (id(b),id(b.encounter),b.encounter.time,b.encounter.last_processed_boundary,
                 b._reservations,tuple(sorted(getattr(b,'_live_states',b._states).items())),
                 tuple(sorted((cid,r.view) for cid,r in getattr(b,'_live_choices',b._choices).items())))
                for b in wd['_choice_books']))))
    seen = set()
    terminals = {id(encounter), id(world), id(book)}
    def walk(value):
        if value is None or type(value) in (str, int, float, bool):return value
        identity = id(value)
        if identity in terminals:return ('authority_ref', type(value).__name__, identity)
        if type(value) in (FunctionType, MethodType):
            return ('callable', id(value.__func__),id(value.__self__)) if type(value) is MethodType else ('callable',identity)
        if identity in seen:return ('alias', identity)
        seen.add(identity)
        if type(value) in (dict, MappingProxyType):return ('mapping',identity,tuple((walk(k),walk(v)) for k,v in value.items()))
        if type(value) in (list, tuple):return (type(value).__name__,identity,tuple(walk(v) for v in value))
        if type(value) in (set, frozenset):return (type(value).__name__,identity,tuple(sorted((walk(v) for v in value),key=repr)))
        # Native data graph, never an arbitrary property/serializer/deepcopy.
        cls = type(value)
        if cls.__module__ in _DATA_MODULES:
            try: data = object.__getattribute__(value, '__dict__')
            except AttributeError: return ('native_leaf', cls.__name__, identity)
            data_identity = id(data)
            if data_identity in seen:
                data_token = ('alias', data_identity)
            else:
                seen.add(data_identity)
                data_token = ('mapping', data_identity, tuple(
                    (walk(key), history_token(item)
                     if ((cls.__module__, cls.__name__, key) in _APPEND_ONLY_HISTORY_FIELDS
                         and type(item) in (list, AppendOnlyHistory)) else walk(item))
                    for key, item in data.items()))
            return ('native',cls.__module__,cls.__name__,identity,data_token)
        return ('opaque_identity',cls.__module__,cls.__name__,identity)
    # The synthetic root maps have fresh identities on each capture; discard
    # their container identities while retaining actual authority descendants.
    result = []
    for name, value in roots:
        if name == 'choice_book':
            token = tuple((key,
                ('live_index',tuple((walk(k),walk(v)) for k,v in sorted(item.items())))
                if key in ('_live_choices','_live_states','_live_registered') else walk(item))
                for key,item in value.items())
        elif name in ('encounter','objects','events'):
            token = tuple((key, history_token(item)
                if (type(encounter).__module__, type(encounter).__name__, key)
                    in _APPEND_ONLY_HISTORY_FIELDS
                    and type(item) in (list, AppendOnlyHistory)
                else walk(item)) for key,item in value.items())
        elif name == 'retained_registrations':
            token = tuple((aid, walk(row), state) for aid, row, state in value)
        elif name == 'library':
            token = walk(value)
        elif name == 'schedule':
            token = _semantic(value)
        else:
            token = value
        result.append((name,token))
    result.append(('native_class_constants',tuple((cls.__module__,cls.__name__,key,walk(value))
        for cls in _CLASSES for key,value in vars(cls).items() if not key.startswith('__')
        and type(value) in (str,int,float,bool,tuple,list,dict,set,frozenset))))
    return tuple(result)


# Modules containing the reviewed data-only graph (not a callback allowlist).
_DATA_MODULES = frozenset(('being','object','weapon','armor','action','activities','melee_combat',
    'melee_defense','group_observation','history_conversation','personal_history','realization',
    'statistical_group','field_observation','field_interpretation','objective_reality','action_choice',
    'transactional_progression','encounter_inspection','atomic_publication','action_evaluation','action_settlement','frozen_practice','scheduling','spatial.state','spatial.geometry','spatial.occlusion','spatial.frame','strategy',
    'location_observation','arena_perception',
    'skill','states','abilities','exertion','physical_fatigue','physiology_registry','library',
    'ability','experience','condition','encounter','standard_fatigue_check','encounter_fatigue_bridge'))

# These are source-reviewed append-only durable records. The checkpoint
# inventory owns their full content validation; the per-boundary read fence
# uses only the sequence owner, length and terminal identity to detect a
# publication/rebinding race without making quiet-time progression quadratic.
_APPEND_ONLY_HISTORY_FIELDS = frozenset({
    ('encounter', 'Encounter', '_atomic_interval_history'),
    ('encounter', 'Encounter', 'fatigue_frame_history'),
    ('encounter', 'Encounter', 'finished_action_list'),
    ('encounter', 'Encounter', 'cancelled_action_list'),
    ('being', 'BeingInstance', '_atomic_target_history'),
    ('being', 'BeingInstance', 'skill_use_history'),
    ('object', 'ObjectInstance', '_atomic_target_history'),
    ('object', 'ObjectInstance', '_atomic_projectile_history'),
    ('weapon', 'WeaponInstance', '_atomic_target_history'),
    ('weapon', 'WeaponInstance', '_atomic_projectile_history'),
    ('armor', 'ArmorInstance', '_atomic_target_history'),
    ('arena_perception', 'ArenaPerceptionLedger', '_history'),
})


def _rng_input(encounter, rng_state, rng_owner):
    if rng_owner is None:
        role, identity = ('module', id(random)) if rng_state is None else ('caller_state', None)
        state = random.getstate() if rng_state is None else freeze(rng_state)
    elif type(rng_owner) is random.Random:
        if set(vars(rng_owner)) - {'gauss_next'}:
            raise UnsupportedEvaluation('custom RNG instance attributes require a reviewed owner')
        role, identity, state = 'native_random', id(rng_owner), rng_owner.getstate()
    else:
        from atomic_publication import RNGCursor
        if type(rng_owner) is RNGCursor:
            state = freeze(native_data(rng_owner,(RNGCursor,))['state'])
            if rng_state is not None:_require(state==freeze(rng_state), 'explicit RNG state disagrees with caller cursor')
            try:random.Random(0).setstate(state)
            except (TypeError,ValueError) as exc:raise IntervalIntegrityError('invalid caller RNG cursor') from exc
            return 'caller_cursor',id(rng_owner),state
        from tactical_duel import TacticalDuel
        from ai_duel import AgentDuel
        if type(rng_owner) not in (TacticalDuel, AgentDuel):
            raise UnsupportedEvaluation('unsupported provisional RNG owner')
        data = object.__getattribute__(rng_owner, '__dict__')
        _require(data.get('encounter') is encounter, 'facade RNG belongs to another Encounter')
        role, identity, state = 'native_facade', id(rng_owner), freeze(data['_rng_state'])
    if rng_owner is not None and rng_state is not None:
        _require(state == freeze(rng_state), 'explicit RNG state disagrees with owner')
    try: random.Random(0).setstate(state)
    except (TypeError,ValueError) as exc: raise IntervalIntegrityError('invalid provisional RNG state') from exc
    return role, identity, freeze(state)


def _preflight(encounter, boundary):
    _guard_methods()
    ed = native_data(encounter, (Encounter,)); wd = native_data(ed['universe'], (Universe,))
    from native_live_history import AppendOnlyHistory
    _require(ed['initiated'], 'interval requires an initiated Encounter')
    _require(not any(ed[k] for k in ('_advancing','_dispatching','_running')) and ed['active_boundary'] is None
        and ed['boundary_fault'] is None and ed['_boundary_context'] is None
        and ed['_active_fatigue_frame'] is None, 'active, faulted or reentrant interval checkpoint')
    _require(type(boundary) is int and boundary > 0 and boundary == ed['last_processed_boundary']+1,
        'interval must end at exactly the next positive integer boundary')
    now = ed['time']
    _require(type(now) in (int,float) and math.isfinite(now) and now >= 0
        and ed['_coordinator_time'] == now and ed['_interval_start'] == now
        and ed['last_processed_boundary'] == math.floor(now)
        and (now == ed['start_time'] or now == ed['last_processed_boundary']) and now < boundary,
        'fractional tail or inconsistent committed checkpoint')
    _require(ed['end_time'] is None or boundary <= ed['end_time'], 'interval exceeds Encounter end')
    _require(type(wd['event_history']) in (dict,MappingProxyType) and wd['event_history'].get(ed['id']) in (None,encounter),
        'Encounter registry identity mismatch')
    if ed['map'] is not None and type(ed['map']) is not dict:
        raise UnsupportedEvaluation('unreviewed environment/map contract')
    if ed['map'] is not None:freeze(ed['map'])
    registry = native_data(wd['object_registry'], (ObjectRegistry,))['object_instances']
    _require(type(registry) is dict, 'unsupported Object registry')
    for key in ('being_list','non_being_object_list','pending_action_list','finished_action_list','cancelled_action_list'):
        value=ed[key]
        if key in ('finished_action_list','cancelled_action_list') and type(value) is AppendOnlyHistory:
            # Activation/restore validated the complete prefix before binding;
            # the protected history root and revision fence later changes.
            continue
        _require(type(value) is list and all(type(x) is str for x in value)
            and len(value) == len(set(value)), 'duplicate/opaque checkpoint membership')
    participants = ed['being_list']+ed['non_being_object_list']
    _require(len(participants)==len(set(participants)), 'aliased participant roles')
    for key in participants:
        obj = registry.get(key)
        data = native_data(obj, _OBJECTS)
        _require(data['id'] == key and sum(v is obj for v in registry.values()) == 1, 'aliased Object registry identity')
        _require((type(obj) is BeingInstance) == (key in ed['being_list']), 'invalid participant role')
    book = ed['_choice_book']; native_data(book,(ChoiceBook,))
    _require(type(book._paused) is dict, 'opaque paused-Action store')
    for aid,row in book._paused.items():
        action=wd['event_history'].get(aid)
        _require(type(aid) is str and type(row) is dict
            and set(row)=={'original_end','effective_end','paused_at','remaining','total_paused'}
            and action is not None and aid in book._registered
            and type(row['original_end']) in (int,float) and math.isfinite(row['original_end'])
            and row['original_end']==action.end_time
            and type(row['effective_end']) in (int,float) and math.isfinite(row['effective_end'])
            and type(row['total_paused']) in (int,float) and math.isfinite(row['total_paused'])
            and row['total_paused']>=0, 'invalid paused-Action receipt')
        if row['paused_at'] is not None:
            _require(type(row['paused_at']) in (int,float) and math.isfinite(row['paused_at'])
                and type(row['remaining']) in (int,float) and math.isfinite(row['remaining'])
                and row['remaining']>0 and row['effective_end']>=row['original_end'],
                'invalid active pause boundary/remaining duration')
        else:
            _require(row['remaining'] is None and row['effective_end']>=row['original_end'],
                'invalid resumed Action deadline')
    _require(book.encounter is encounter and book.lock is wd['_schedule_lock']
        and type(wd['_choice_books']) is list and wd['_choice_books'].count(book)==1, 'choice ownership/index mismatch')
    for other in wd['_choice_books']:
        native_data(other,(ChoiceBook,)); native_data(other.encounter,(Encounter,))
        _require(type(other._choices) is MappingProxyType and type(other._registered) is MappingProxyType
            and type(other._states) is MappingProxyType
            and type(other._reservations) is tuple and all(type(r) is Reservation for r in other._reservations), 'opaque choice/reservation stores')
        active_choices = getattr(other, '_live_choices', other._choices)
        _require(all(type(r) is _Accepted and type(r.view) is ChoiceView and type(r.members) is tuple
            and all(type(m) is ChoiceMember and type(m.key) is str for m in r.members) for r in active_choices.values()), 'unreviewed live choice records')
        _require(other.encounter.universe is ed['universe'] and other.lock is wd['_schedule_lock'], 'foreign choice-book owner')
        if other is not book and set(participants).intersection(other.encounter.being_list+other.encounter.non_being_object_list):
            raise UnsupportedEvaluation('shared cross-Encounter physical/recipient ownership requires a world coordinator')
    live_states = getattr(book, '_live_states', book._states)
    live_registered = getattr(book, '_live_registered', book._registered)
    _require(set(live_states)==set(live_registered), 'live choice state/registration index mismatch')
    _require(set(ed['pending_action_list'])=={aid for aid,value in live_states.items()
        if value in ('registered','executing')}, 'pending Action/live choice lifecycle mismatch')
    for queue in ('pending_action_list',):
        for aid in ed[queue]:
            action=wd['event_history'].get(aid)
            if type(action) not in _ACTIONS:raise UnsupportedEvaluation('missing or unsupported lifecycle Action reference')
            data=object.__getattribute__(action,'__dict__')
            if data['id'] != aid or data['parent_event_id'] != ed['id']:
                # Preserve a useful terminal diagnostic without returning
                # Action identity or objective-state detail to the player.
                raise IntervalIntegrityError(
                    'lifecycle Action registry/owner mismatch '
                    f'(registry_key_matches={data["id"] == aid}, '
                    f'parent_matches={data["parent_event_id"] == ed["id"]})')
    # Terminal queues are protected append-only histories. Their complete
    # chronology is checked on activation, restore, Save and historical audit.
    # Family/type preflight precedes native schedule validation or any getters.
    action_refs = [wd['event_history'].get(aid) for aid in
        tuple(ed['pending_action_list'])+tuple(ed['cancelled_action_list'])]
    action_refs += [m.action for record in getattr(book, '_live_choices', book._choices).values()
                    for m in record.members]
    for action in action_refs:
        if type(action) not in _ACTIONS:raise UnsupportedEvaluation('unsupported whole-interval Action family')
        data = object.__getattribute__(action, '__dict__')
        if inspect.getattr_static(type(action),'on_schedule',None) is not None:
            raise UnsupportedEvaluation('unreviewed scheduling hook')
        if 'on_completed' in data:
            raise UnsupportedEvaluation('unreviewed completion metadata')
        if type(action) in (ObserveGroupAction,AskAboutPastAction) or (
                type(action) is SpotAction and data.get('group_fully_visible') is True):
            from objective_reality import objective_action_data
            objective_action_data(action)
        if any(callable(v) for k,v in data.items() if k != 'generate'):
            raise UnsupportedEvaluation('unreviewed Action callback before interval capture')
        _require(data['universe'] is ed['universe'], 'Action belongs to another Universe')
        if data.get('encounter',encounter) is not encounter or data.get('_encounter',encounter) not in (None,encounter):
            raise IntervalIntegrityError('Action Encounter reference mismatch')
    # Reviewed native assertions are read-only and validate declarations/packets.
    encounter._pending_schedule()
    reservations = tuple(r for b in wd['_choice_books'] for r in b._reservations)
    reservation_actions = {m.action.id:m.action for b in wd['_choice_books']
        for record in b._choices.values() for m in record.members}
    from action_choice import _compatible_simultaneous_object_claims
    for index,r in enumerate(reservations):
        _require(r.object_id in registry and r.start < r.boundary, 'invalid active-Object reservation')
        for old in reservations[:index]:
            compatible=(r.object_id==old.object_id and _compatible_simultaneous_object_claims(
                reservation_actions.get(r.action_id),reservation_actions.get(old.action_id),r.object_id))
            _require(compatible or not (r.object_id==old.object_id
                and max(r.start,old.start)<min(r.boundary,old.boundary)),
                'overlapping or duplicate active-Object reservations')
    for cid, record in book._choices.items():
        _require(record.view.id==cid and record.view.action_ids==tuple(m.action.id for m in record.members)
            and len(record.prepared)==len(record.members)==len(record.signatures)
            and record.view.first_start==min(p.start_time for p in record.prepared), 'choice packet/membership mismatch')
        for member,packet in zip(record.members,record.prepared):
            _require(type(packet) is PreparedSchedule and packet.action_id==member.action.id, 'invalid prepared packet')
            state = 'accepted' if record.view.state=='accepted' else book._states.get(packet.action_id)
            if state in ('accepted','registered','executing'):
                expected = {(cid,packet.action_id,key,packet.start_time,math.ceil(packet.end_time)) for key in packet.active_object_ids}
                actual = {(r.choice_id,r.action_id,r.object_id,r.start,r.boundary) for r in book._reservations if r.action_id==packet.action_id}
                _require(actual==expected, 'missing or changed active-Object reservation')
            if state in ('registered','executing'):
                known=book._registered.get(packet.action_id)
                _require(known is not None and known[0]==cid and known[1] is packet
                    and packet.start_time==member.action.start_time and packet.end_time==member.action.end_time, 'changed registered packet ownership')
            if state == 'registered':
                _require(packet.start_time >= now, 'missed Action start fence')
            if state == 'executing':
                _require(packet.start_time <= now and getattr(member.action,'_activity_started',False), 'invalid executing Action start')
    return ed,wd,registry,book


def _motion(positions, velocities, frame, velocity_frame, duration):
    if velocity_frame not in ('global','local'):raise ValueError('invalid velocity frame')
    if velocity_frame == 'local' and frame is None:raise ValueError('local movement requires a LocalFrame')
    if frame is not None:native_data(frame,(LocalFrame,))
    velocities = {} if velocities is None else velocities
    if type(velocities) is not dict:raise UnsupportedEvaluation('movement requires a native velocity dict')
    result = {}
    for key,vector in velocities.items():
        _require(key in positions and positions[key] is not None, 'moving Object must be a positioned participant')
        if type(vector) not in (tuple,list) or len(vector)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in vector):
            raise ValueError('velocity requires three finite native numeric components')
        value = tuple(float(v) for v in vector)
        if velocity_frame == 'local': value = frame.vector_to_global(value)
        integrate_position(positions[key],value,duration)  # Native full-displacement preflight.
        result[key] = value
    return MappingProxyType(result)


def _taut_rope_motion_groups(encounter, objects, positions, motion):
    """Return currently taut two-Grip Rope systems with shared velocities.

    A taut Rope is inextensible while its participants translate together.
    Use full-precision committed positions; R63 forbids spatial quantization.
    """
    from physical_contact import active_pull_object_grip_state
    rope_ids = {identity for identity, obj in objects.items()
        if type(obj) is ObjectInstance
        and 'rope_tensile_strength_n' in obj.current.tags}
    if not rope_ids:
        return ()
    grouped = {}
    for row in active_pull_object_grip_state(encounter, rope_ids):
        grouped.setdefault(row[0], []).append(row)
    result = []
    for rope_id, rows in grouped.items():
        rope = objects.get(rope_id)
        if type(rope) is not ObjectInstance:
            continue
        definition = native_data(rope.current, (ObjectDefinition,))
        tags = definition['tags']
        length = (definition['length'] or 0) * .0254
        if (type(tags) is not dict or type(length) not in (int, float)
                or length <= 0
                or len(rows) != 2):
            continue
        anchors = sorted(rows, key=lambda row: (row[4], row[2]))
        member_ids = (anchors[0][2], anchors[1][2], rope_id)
        if (any(identity not in positions or positions[identity] is None
                or identity not in motion for identity in member_ids)
                or len({tuple(motion[identity]) for identity in member_ids}) != 1):
            continue
        first, second = (positions[identity] for identity in member_ids[:2])
        separation = math.hypot(second.x - first.x, second.y - first.y)
        if abs((anchors[1][4] - anchors[0][4]) - length) > .001 \
                or abs(separation - length) > .001:
            continue
        result.append(member_ids)
    return tuple(result)


def _slack_rope_capture(encounter, objects, positions, motion, duration):
    """Find the earliest one-axis Rope endpoint capture inside a segment."""
    from physical_contact import active_pull_object_grip_state
    from pull_physics import (resolve_slack_rope_capture,
                              supported_mass_kg)

    rope_ids = {identity for identity, obj in objects.items()
        if type(obj) is ObjectInstance
        and 'rope_tensile_strength_n' in obj.current.tags}
    grouped = {}
    for row in active_pull_object_grip_state(encounter, rope_ids):
        grouped.setdefault(row[0], []).append(row)
    candidates = []
    for rope_id, rows in grouped.items():
        if len(rows) != 2:
            continue
        anchors = sorted(rows, key=lambda row: (row[4], row[2]))
        first_id, second_id = anchors[0][2], anchors[1][2]
        if (any(identity not in positions or positions[identity] is None
                for identity in (first_id, second_id, rope_id))
                or any(identity not in motion
                       for identity in (first_id, second_id))):
            continue
        span = anchors[1][4] - anchors[0][4]
        if not math.isfinite(span) or span <= 0:
            continue
        first, second = positions[first_id], positions[second_id]
        delta = tuple(second.as_tuple()[i] - first.as_tuple()[i]
                      for i in range(3))
        distance = math.sqrt(sum(value * value for value in delta))
        if distance >= span - 1e-12 or distance <= 1e-12:
            continue
        axis = tuple(value / distance for value in delta)
        relative = tuple(motion[second_id][i] - motion[first_id][i]
                         for i in range(3))
        radial_speed = sum(relative[i] * axis[i] for i in range(3))
        if radial_speed <= 1e-12:
            continue
        capture_after = (span - distance) / radial_speed
        if not 1e-12 < capture_after <= duration + 1e-12:
            continue
        rope = objects[rope_id]
        rope_definition = native_data(rope.current, (ObjectDefinition,))
        first_mass = supported_mass_kg(objects[first_id].current.weight)
        second_mass = supported_mass_kg(objects[second_id].current.weight)
        rope_mass = supported_mass_kg(rope_definition['weight'])
        candidates.append((capture_after, rope_id, first_id, second_id,
            resolve_slack_rope_capture(position_a=first.as_tuple(),
                velocity_a=motion[first_id], position_b=second.as_tuple(),
                velocity_b=motion[second_id],
                rope_velocity=motion.get(rope_id, (0.0, 0.0, 0.0)),
                mass_a_kg=first_mass, mass_b_kg=second_mass,
                rope_mass_kg=rope_mass)))
    return min(candidates, key=lambda row: (row[0], row[1])) if candidates else None


def _data_metadata(updates, encounter):
    return MappingProxyType({aid:MappingProxyType({key:(AuthorityReference('encounter',encounter.id,id(encounter))
        if key=='_encounter' else value) for key,value in data.items()}) for aid,data in updates.items()})


def _stage_start_fence(encounter, boundary, time, phase, positions, pending, events, initialization,
                       registered, states, choice_states, records, rng_state):
    """Native publish_due/_start_due metadata as data, never native callbacks."""
    published, added, started = [],[],[]
    for cid,record in records.items():
        if choice_states[cid] == 'accepted' and record.view.first_start == time:
            # Complete choice is visible before any member is sampled/started.
            published.append(cid); choice_states[cid]='executing'
            for member,packet in zip(record.members,record.prepared):
                aid = packet.action_id
                _require(aid not in pending and (aid not in events or events[aid] is member.action), 'duplicate staged publication')
                events[aid]=member.action; pending.append(aid); added.append(aid)
                initialization[aid] = {k:v for k,v in packet.initialization if k!='start_position'}
                initialization[aid].update(end_time=packet.end_time,parent_event_id=encounter.id)
                registered[aid]=(cid,packet,declaration(member.action)); states[aid]='registered'
    # Read geometry with all newly published dependencies present. No Action
    # result/effects are evaluated here; defense start samples are geometric.
    updates = {}
    for aid,(cid,packet,_) in registered.items():
        if states[aid]!='registered' or packet.start_time!=time:continue
        for book in encounter.universe._choice_books:
            for old in book._reservations:
                if old.choice_id!=cid and old.object_id in packet.active_object_ids and old.boundary<=time:
                    _require(book.encounter.last_processed_boundary>=old.boundary or
                        (book is encounter._choice_book and phase=='after_settlement' and old.boundary==boundary),
                        'Object handoff requires preceding boundary settlement')
        action=events[aid]; data={'_activity_started':True}
        if type(action) is RunAction:data['start_position']=positions[action.actor_id]
        if type(action) is MeleeDefense:
            fence=_StagedReadFence(id(encounter),boundary,tuple(pending),events,initialization,registered,states,positions,{}, {})
            snap=capture_snapshot(encounter,boundary,rng_state=rng_state,_objective=True,_stage=fence)
            strike=snap.actions.get(initialization.get(aid,{}).get('target_action_id',action.target_action_id))
            if strike is not None:
                threatened = (strike.family == 'melee'
                    and snap.melee_status(strike)[0] == 'in_reach')
                data['threat_at_schedule']=((strike.id,threatened),)
            if action.kind=='yield':
                data['start_position']=positions.get(action.actor_id)
                data['target_position']=positions.get(action.target_id)
        updates[aid]=data
    for aid,data in updates.items():
        initialization.setdefault(aid,{}).update(data); states[aid]='executing'; started.append(aid)
    metadata={aid:dict(initialization[aid]) for aid in set(added+started)}
    return StartFence(time,phase,tuple(published),tuple(added),tuple(started),_data_metadata(metadata,encounter))


def _validate_closure(candidate):
    _require(type(candidate) is IntervalCandidate and candidate.coverage=='complete_supported_interval'
        and candidate.ready_for_publication is False, 'invalid interval completeness/readiness')
    snapshot=candidate.pre_action_snapshot; supported=candidate.supported_candidate
    _require(supported.coverage=='complete_supported_due_set' and not supported.ready_for_publication
        and supported.boundary.source_snapshot is snapshot and supported.boundary.coverage=='complete_supported_batch'
        and supported.boundary.observer_reconciliation_complete, 'incomplete supported interval Action coverage')
    due={aid for aid,a in snapshot.actions.items() if a.boundary==candidate.boundary and a.lifecycle!='paused'}
    _require(set(supported.boundary.actions)==due and set(supported.lifecycle)==due, 'missing interval due Action')
    changes=candidate.proposed_authoritative_changes
    _require(set(changes)=={'clock','positions','velocities','facings','environment','fatigue_history','targets','objective','recipients',
        'lifecycle','action_metadata','queues','rng','bull_rush_terminations'}, 'incomplete authoritative recipient inventory')
    _require(changes['targets'] is supported.boundary.targets and changes['objective'] is supported.objective
        and changes['recipients'] is supported.recipients and changes['lifecycle'] is supported.lifecycle,
        'disconnected authoritative effect projection')
    _require(changes['clock']['time']==candidate.boundary and snapshot.boundary==candidate.boundary
        and snapshot.encounter_id==candidate.encounter_id, 'wrong interval boundary/Encounter')
    fatigue = changes['fatigue_history']
    _require(type(fatigue) is tuple and len(fatigue) == 1
        and fatigue[0]['start'] == candidate.start_checkpoint.start
        and fatigue[0]['time'] == candidate.boundary,
        'fatigue history proposal must contain exactly the newly committed frame')
    queues=changes['queues']
    _require(len(queues.pending)==len(set(queues.pending)) and not set(queues.pending).intersection(queues.finished),
        'inconsistent proposed queues')
    _require(all(r.boundary>candidate.boundary for r in queues.reservations), 'early or missing resource release')
    _require(candidate.provisional_rng.after==supported.boundary.provisional_rng_state, 'RNG projection mismatch')
    _require(type(candidate.projectile_updates) is tuple
        and len({u.object_id for u in candidate.projectile_updates})==len(candidate.projectile_updates),
        'invalid projectile boundary update set')
    from arena_hex_map import terminal_surfaces_from_encounter_map
    terminal_surface_ids = {row[0] for row in
        terminal_surfaces_from_encounter_map(snapshot.encounter_map)}
    for update in candidate.projectile_updates:
        collision_ids_valid = False
        deflect_succeeded = False
        if (type(update) is ProjectileMotionUpdate
                and type(update.next_flight) is ProjectileFlight):
            deflect_succeeded = any(
                row[0] == 'deflect' and row[1] == 'deflected'
                for row in update.next_flight.collision_receipts[
                    len(update.prior_flight.collision_receipts):])
            collision_ids_valid = (update.next_flight.collision_time is None or
                (update.next_flight.collision_time <= candidate.boundary
                 and update.next_flight.collision_object_id in
                     set(snapshot.entities).union(terminal_surface_ids)
                 and all(identity in snapshot.entities or identity in terminal_surface_ids
                     for identity in update.next_flight.collision_object_ids)
                 and update.next_flight.collision_position==update.next_flight.position_at(
                     update.next_flight.collision_time)))
        _require(type(update) is ProjectileMotionUpdate and type(update.prior_flight) is ProjectileFlight
            and type(update.next_flight) is ProjectileFlight and type(update.state) is ProjectileBoundaryState
            and update.state.boundary==candidate.boundary
            and update.state.source_action_id==update.prior_flight.source_action_id
            and update.state.source_effect_identity==update.prior_flight.source_effect_identity
            and update.state.position==candidate.proposed_authoritative_changes['positions'].get(update.object_id)
            and update.state.status==update.next_flight.status
            and update.next_flight.source_action_id==update.prior_flight.source_action_id
            and update.next_flight.source_effect_identity==update.prior_flight.source_effect_identity
            and update.next_flight.release_time==update.prior_flight.release_time
            and (update.next_flight.impact_time==update.prior_flight.impact_time
                 or (update.next_flight.is_missile
                     and update.next_flight.impact_outcome in ('miss','location_reached','accurate_no_contact')
                     and update.next_flight.collision_time is None
                     and update.next_flight.impact_time==candidate.boundary+1)
                 or (len(update.next_flight.collision_receipts)
                         > len(update.prior_flight.collision_receipts)
                     and update.next_flight.collision_receipts[
                         :len(update.prior_flight.collision_receipts)]
                         == update.prior_flight.collision_receipts
                     and len(update.next_flight.trajectory_segments)
                         == len(update.prior_flight.trajectory_segments)+sum(
                             row[1] in ('pass_through','rebound','deflected')
                             for row in update.next_flight.collision_receipts[
                                 len(update.prior_flight.collision_receipts):])
                     and update.next_flight.trajectory_segments[
                         :len(update.prior_flight.trajectory_segments)]
                         == update.prior_flight.trajectory_segments
                     and ((update.next_flight.impact_time>candidate.boundary
                           and update.next_flight.status=='in_flight')
                          or (update.next_flight.impact_time<=candidate.boundary
                              and update.next_flight.status=='landed')))
                 or (update.next_flight.impact_outcome=='shield_blocked'
                     and update.next_flight.collision_time is not None
                     and update.next_flight.collision_object_id is not None))
            and (update.next_flight.aim_arrival_time==update.prior_flight.aim_arrival_time
                 or (update.next_flight.impact_outcome=='shield_blocked'
                     and update.next_flight.aim_arrival_time is None))
            and update.next_flight.aim_mode==update.prior_flight.aim_mode
            and update.next_flight.aim_position==update.prior_flight.aim_position
            and update.next_flight.release_aim_position==update.prior_flight.release_aim_position
            and update.next_flight.aim_radius_m==update.prior_flight.aim_radius_m
            and update.next_flight.accuracy_total==update.prior_flight.accuracy_total
            and update.next_flight.accuracy_dc==update.prior_flight.accuracy_dc
            and update.next_flight.accuracy_success==update.prior_flight.accuracy_success
            and update.next_flight.accuracy_outcome==update.prior_flight.accuracy_outcome
            and update.next_flight.failure_margin==update.prior_flight.failure_margin
            and update.next_flight.aim_miss_direction==update.prior_flight.aim_miss_direction
            and update.next_flight.prediction_samples==update.prior_flight.prediction_samples
            and update.next_flight.prediction_velocity==update.prior_flight.prediction_velocity
            and update.next_flight.prediction_acceleration==update.prior_flight.prediction_acceleration
            and update.next_flight.prediction_uncertainty_m==update.prior_flight.prediction_uncertainty_m
            and (update.next_flight.aim_feature_id==update.prior_flight.aim_feature_id
                 or (deflect_succeeded and update.next_flight.aim_feature_id is None))
            and update.next_flight.release_position==update.prior_flight.release_position
            and (update.next_flight.landing_position==update.prior_flight.landing_position
                 or (update.next_flight.is_missile
                     and update.next_flight.impact_outcome in ('miss','location_reached','accurate_no_contact')
                     and update.next_flight.collision_time is None
                     and update.next_flight.landing_position==
                         update.next_flight.position_at(update.next_flight.impact_time))
                 or (len(update.next_flight.collision_receipts)
                         > len(update.prior_flight.collision_receipts)
                     and update.next_flight.collision_receipts[
                         :len(update.prior_flight.collision_receipts)]
                         == update.prior_flight.collision_receipts
                     and len(update.next_flight.trajectory_segments)
                         == len(update.prior_flight.trajectory_segments)+sum(
                             row[1] in ('pass_through','rebound','deflected')
                             for row in update.next_flight.collision_receipts[
                                 len(update.prior_flight.collision_receipts):])
                     and update.next_flight.trajectory_segments[
                         :len(update.prior_flight.trajectory_segments)]
                         == update.prior_flight.trajectory_segments
                     and math.dist(update.next_flight.landing_position.as_tuple(),
                         update.next_flight.position_at(
                             update.next_flight.impact_time).as_tuple())<=1e-9)
                 or (update.next_flight.impact_outcome=='shield_blocked'
                     and update.next_flight.collision_time is not None
                     and update.next_flight.landing_position
                         == update.next_flight.collision_position))
            and update.next_flight.velocity_m_s==update.prior_flight.velocity_m_s
            and (update.next_flight.target_id==update.prior_flight.target_id
                 or (deflect_succeeded and update.next_flight.target_id is None))
            and update.next_flight.attack_bonus==update.prior_flight.attack_bonus
            and update.next_flight.range_dc_adjustment==update.prior_flight.range_dc_adjustment
            and update.next_flight.source_moving==update.prior_flight.source_moving
            and update.next_flight.attacker_id==update.prior_flight.attacker_id
            and update.next_flight.extra_damage==update.prior_flight.extra_damage
            and update.next_flight.damage_potential==update.prior_flight.damage_potential
            and update.next_flight.damage_penetration==update.prior_flight.damage_penetration
            and getattr(update.next_flight,'is_missile',False)==getattr(update.prior_flight,'is_missile',False)
            and getattr(update.next_flight,'coup_de_grace',False)==getattr(update.prior_flight,'coup_de_grace',False)
            and update.state.collision_object_id==update.next_flight.collision_object_id
            and collision_ids_valid
            and ((update.state.status in ('landed','miss_unresolved'))
                 == (update.next_flight.impact_time<=candidate.boundary
                     or update.next_flight.collision_time is not None
                        and update.next_flight.collision_time<=candidate.boundary)
                 if not (update.next_flight.is_missile
                         and update.next_flight.impact_outcome in ('miss','location_reached','accurate_no_contact')
                         and update.next_flight.collision_time is None)
                 else update.state.status=='in_flight')
            and (update.next_flight.landing_recorded_at==float(candidate.boundary)
                 if update.state.status=='landed' else update.next_flight.landing_recorded_at is None)
            and (update.state.status!='miss_unresolved'
                 or (update.state.impact_outcome=='miss'
                     and update.state.miss_direction in range(1,9))),
            'inconsistent projectile boundary projection')
    operation=candidate.adult_member_candidate
    if operation is not None:
        from group_member_realization import AdultMemberCandidate
        _require(type(operation) is AdultMemberCandidate
            and operation.request.publication_boundary==candidate.boundary
            and operation.first_eligible_boundary==candidate.boundary+1
            and operation.encounter_id==candidate.encounter_id
            and operation.encounter_identity==candidate.start_checkpoint.encounter.identity
            and operation.universe_identity==candidate.start_checkpoint.universe.identity
            and operation.read_dependencies==candidate.start_checkpoint.read_set,
            'invalid or stale adult-member system operation')
        _require(operation.request.group_id in snapshot.entities
            and operation.member_id not in snapshot.entities
            and all(operation.member_id not in (getattr(action,'actor_id',None),
                getattr(action,'target_id',None),getattr(action,'instrument_id',None))
                for action in snapshot.actions.values()),
            'adult realization would cross the current shared snapshot boundary')


def _native_lock(world):
    data=native_data(world,(Universe,))
    if type(data['_schedule_lock']) is not RLock:
        raise UnsupportedEvaluation('unreviewed scheduling lock/context callback')
    return data['_schedule_lock']


def prepare_interval_candidate(encounter, next_boundary, *, velocities=None, velocity_frame='global', facing_updates=None,
                               movement_stop_times=None, movement_targets=None,
                               rng_state=None, rng_owner=None, _restore_context=None,
                               adult_member_candidate=None):
    """Read one committed checkpoint; return one inactive, detached interval.

    The schedule lock protects acceptance/publication during capture. Other
    authoritative writes must obey the owning caller's quiescence contract;
    start/end read-set checks detect content/identity drift, not a world lock.
    """
    if type(encounter) is not Encounter:raise UnsupportedEvaluation('native Encounter interval adapter required')
    if velocities is not None and type(velocities) is not dict:
        raise UnsupportedEvaluation('movement requires a native velocity dict')
    world=object.__getattribute__(encounter,'__dict__')['universe']
    native_data(world,(Universe,))
    with _native_lock(world):
        ed,wd,objects,book=_preflight(encounter,next_boundary)
        role,owner_identity,before_rng=_rng_input(encounter,rng_state,rng_owner)
        read_set=_read_set(encounter)
        if adult_member_candidate is not None:
            from group_member_realization import (
                AdultMemberCandidate, validate_adult_member_candidate,
            )
            _require(type(adult_member_candidate) is AdultMemberCandidate,
                'unsupported non-Action interval operation')
            _require(_restore_context is None,
                'adult realization cannot be combined with checkpoint continuation')
            _require(adult_member_candidate.request.publication_boundary==next_boundary
                and adult_member_candidate.read_dependencies==read_set,
                'adult-member candidate boundary or read dependency is stale')
            group=world.get_object_by_id(adult_member_candidate.request.group_id)
            validate_adult_member_candidate(encounter,group,adult_member_candidate)
        checkpoint=IntervalCheckpoint(AuthorityReference('encounter',encounter.id,id(encounter)),
            AuthorityReference('universe',world.id,id(world)),ed['time'],ed['last_processed_boundary'],
            wd['_schedule_revision'],read_set,_digest(read_set))
        for key,obj in objects.items():
            if key in ed['being_list']+ed['non_being_object_list']:
                _require(sum(x is obj for x in objects.values())==1, 'aliased authoritative Object')
        positions={key:None if objects[key].spatial_state is None else position(
            native_data(objects[key].spatial_state,(SpatialState,))['position']) for key in ed['being_list']+ed['non_being_object_list']}
        active_flight_ids={key for key in positions
            if type(object.__getattribute__(objects[key],'__dict__').get('_projectile_flight')) is ProjectileFlight
            and object.__getattribute__(objects[key],'__dict__')['_projectile_flight'].status=='in_flight'}
        if velocities is not None and active_flight_ids.intersection(velocities):
            raise UnsupportedEvaluation('in-flight projectile motion is derived from its committed launch state')
        # A committed physical Pull velocity continues through later Encounter
        # intervals. Explicit voluntary movement for the same identity takes
        # precedence; all other spatial velocities remain authoritative.
        continued = {}
        for key, obj in objects.items():
            state = obj.spatial_state
            if (key in positions and state is not None
                    and math.hypot(*state.velocity_m_s[:2]) > 1e-12):
                continued[key] = tuple(state.velocity_m_s)
        staged_velocities = dict(continued)
        if velocities is not None:
            staged_velocities.update(velocities)
        interval_duration=next_boundary-ed['time']
        motion=dict(_motion(positions,staged_velocities,ed['local_frame'],velocity_frame,interval_duration))
        bull_rush_terminations=set()
        # A coupled Bull Rush participant group moves as one axial system.
        # Arena occupancy remains hard: a group obstruction clamps translation
        # without erasing authoritative velocity or permitting passage.
        if ed['map'] is not None:
            from arena_hex_map import layout_from_encounter_map
            layout=layout_from_encounter_map(ed['map'])
            if layout is not None:
                from movement_intent import MovementIntentRefusal, _movement_hexes
                coupling_key='universe.native_bull_rush_coupling'
                groups=[]
                for being_id in ed['being_list']:
                    being=objects[being_id]
                    tag=being.current.tags.get(coupling_key)
                    if type(tag) is not dict:continue
                    members=tag.get('participant_ids')
                    if type(members) is not tuple:
                        other_id=tag.get('counterpart_id')
                        members=(being_id,other_id) if type(other_id) is str else ()
                    if (len(members)>=2 and being_id==min(members)
                            and all(identity in ed['being_list']
                                and objects[identity].current.tags.get(coupling_key,{}).get(
                                    'participant_ids',members)==members
                                for identity in members)):
                        groups.append(tuple(members))
                for member_ids in groups:
                    blocked=False
                    environment_blocked=False
                    destinations={}
                    routes={}
                    for identity in member_ids:
                        start=positions[identity]
                        vector=motion.get(identity,(0.0,0.0,0.0))
                        end=CartesianPosition(start.x+vector[0]*interval_duration,
                            start.y+vector[1]*interval_duration,start.z+vector[2]*interval_duration)
                        cell=layout.cell_at_position(end)
                        if cell is None:
                            blocked=True
                            environment_blocked=True
                        destinations[identity]=(start,end,cell)
                        try:routes[identity]=_movement_hexes(start,end,layout)
                        except MovementIntentRefusal:
                            routes[identity]=frozenset()
                            blocked=True
                            environment_blocked=True
                    participant_ids=set(member_ids)
                    for occupant_id in ed['being_list']:
                        if occupant_id in participant_ids:continue
                        occupant_start=positions.get(occupant_id)
                        if occupant_start is None:continue
                        occupant_vector=motion.get(occupant_id,(0.0,0.0,0.0))
                        occupant_end=CartesianPosition(occupant_start.x+occupant_vector[0]*interval_duration,
                            occupant_start.y+occupant_vector[1]*interval_duration,
                            occupant_start.z+occupant_vector[2]*interval_duration)
                        occupied_cell=layout.cell_at_position(occupant_start)
                        try:occupied_route=_movement_hexes(occupant_start,occupant_end,layout)
                        except MovementIntentRefusal:
                            occupied_route=frozenset()
                            blocked=True
                        if (occupied_cell is None
                                or layout.cell_at_position(occupant_end) is None):
                            blocked=True
                        else:
                            for identity,(start,_,_) in destinations.items():
                                route=routes[identity]-{layout.cell_at_position(start)}
                                if (occupied_cell in route
                                        or route & (occupied_route-{occupied_cell})):
                                    blocked=True
                    for object_id in ed['non_being_object_list']:
                        obstacle=objects[object_id]
                        if obstacle.parent_container_id is not None:continue
                        if type(obstacle) not in (ObjectInstance,WeaponInstance,ArmorInstance):
                            blocked=True
                            environment_blocked=True
                            continue
                        obstacle_position=positions.get(object_id)
                        if obstacle_position is None:continue
                        obstacle_cell=layout.cell_at_position(obstacle_position)
                        for identity,(start,end,_) in destinations.items():
                            route=routes[identity]-{layout.cell_at_position(start)}
                            if obstacle.geometry is None:
                                if obstacle_cell in route:
                                    blocked=True
                                    environment_blocked=True
                            elif obstacle.segment_intersection(start,end) is not None:
                                blocked=True
                                environment_blocked=True
                    if blocked:
                        for identity in member_ids:
                            motion[identity]=(0.0,0.0,0.0)
                        if environment_blocked:
                            bull_rush_terminations.update(member_ids)
        taut_rope_groups = _taut_rope_motion_groups(
            encounter, objects, positions, motion)
        movement_stop_times = {} if movement_stop_times is None else dict(movement_stop_times)
        movement_targets = {} if movement_targets is None else dict(movement_targets)
        _require(set(movement_stop_times) == set(movement_targets),
            'movement arrival times and exact destination positions must have matching participants')
        _require(all(key in motion and type(value) in (int, float)
                     and math.isfinite(value) and ed['time'] < value <= next_boundary
                     for key, value in movement_stop_times.items()),
            'movement arrival time must fall inside this committed interval')
        _require(all(key in motion and type(value) is CartesianPosition
                     for key, value in movement_targets.items()),
            'exact movement destinations must be native Cartesian positions')
        facing_updates = {} if facing_updates is None else dict(facing_updates)
        from being import BeingInstance
        from hex_facing import validate_facing
        if any(key not in ed['being_list'] or type(objects[key]) is not BeingInstance
               or key not in motion or not any(motion[key])
               or validate_facing(value) != value for key, value in facing_updates.items()):
            raise UnsupportedEvaluation('facing updates require a moving participant Being and legal native orientation')
        projectile_updates=[]
        velocity_updates={}
        for key in tuple(positions):
            flight=object.__getattribute__(objects[key],'__dict__').get('_projectile_flight')
            if flight is None:continue
            _require(type(flight) is ProjectileFlight
                and flight.status in ('in_flight','landed','miss_unresolved'),
                'unsupported projectile flight descriptor')
            if flight.status!='in_flight':continue
            history=object.__getattribute__(objects[key],'__dict__').get('_atomic_projectile_history')
            from native_live_history import AppendOnlyHistory
            prior_state=history[-1] if type(history) in (list, AppendOnlyHistory) and history else None
            _require(type(prior_state) is ProjectileBoundaryState
                and prior_state.boundary==ed['time']
                and prior_state.source_action_id==flight.source_action_id
                and prior_state.source_effect_identity==flight.source_effect_identity
                and prior_state.position == flight.position_at(ed['time'])
                and prior_state.position == positions[key],
                'projectile starting position disagrees with its committed boundary state')
            continuing_miss = (flight.is_missile and flight.impact_outcome in ('miss','location_reached','accurate_no_contact')
                and flight.collision_object_id is None)
            if continuing_miss:
                # A missed missile has no adopted terminal surface. Keep its
                # physical trajectory in flight and advance a bounded horizon
                # so every committed boundary remains exactly replayable.
                next_flight=replace(flight,status='in_flight',
                    impact_time=float(next_boundary+1),landing_recorded_at=None)
                next_flight=replace(next_flight,
                    landing_position=next_flight.position_at(next_flight.impact_time))
                target_position=next_flight.position_at(next_boundary)
                landed=False
            else:
                landed=flight.impact_time<=next_boundary
                target_position=(flight.landing_position if landed
                    else flight.position_at(next_boundary))
                next_flight=replace(flight,status='landed' if landed else 'in_flight',
                    landing_recorded_at=float(next_boundary) if landed else None)
            state=ProjectileBoundaryState(flight.source_action_id,next_boundary,target_position,
                next_flight.status,next_flight.impact_time,
                flight.source_effect_identity)
            positions[key]=target_position
            projectile_updates.append(ProjectileMotionUpdate(key,flight,next_flight,state))
        pending=list(ed['pending_action_list']);initialization={}
        live_choices=getattr(book,'_live_choices',book._choices)
        live_registered=getattr(book,'_live_registered',book._registered)
        live_states=getattr(book,'_live_states',book._states)
        records=live_choices
        events, _, _ = _current_event_dependencies(encounter, live_choices, live_registered)
        registered=dict(live_registered);states=dict(live_states)
        # The bounded live-state index contains only registered/executing
        # Actions. A mixed-duration program can have an earlier member already
        # finished while a later member remains live; recover terminal state
        # only for the member IDs in currently live choices so the complete
        # Choice can close when its final component settles.
        for record in records.values():
            for action_id in record.view.action_ids:
                if action_id not in states:
                    states[action_id]=book._states.get(action_id)
        for aid in ed['cancelled_action_list']:
            if aid in book._registered:
                registered[aid]=book._registered[aid]
                states[aid]=book._states[aid]
        choice_states={cid:r.view.state for cid,r in live_choices.items()}
        fences=[];movement=[];now=ed['time']
        def start(time,phase):
            fence=_stage_start_fence(encounter,next_boundary,time,phase,positions,pending,events,
                initialization,registered,states,choice_states,records,before_rng)
            if fence.published_choices or fence.started_action_ids:fences.append(fence)
        start(now,'before_movement')
        while now<next_boundary:
            times=[r.view.first_start for cid,r in records.items() if choice_states[cid]=='accepted' and r.view.first_start>now]
            times += [packet.start_time for aid,(_,packet,_) in registered.items() if states[aid]=='registered' and packet.start_time>now]
            times += [value for value in movement_stop_times.values() if value > now]
            capture = _slack_rope_capture(encounter, objects, positions,
                motion, next_boundary - now)
            capture_time = None if capture is None else now + capture[0]
            if capture_time is not None:
                times.append(capture_time)
            dest=min([next_boundary]+times)
            segment_motion = {key: vector for key, vector in motion.items()
                              if key not in movement_stop_times or now < movement_stop_times[key]}
            old={key:positions[key] for key in segment_motion}
            new={key:integrate_position(positions[key],vector,dest-now)
                 for key,vector in segment_motion.items()}
            constrained = set()
            for member_ids in taut_rope_groups:
                if (not set(member_ids) <= set(segment_motion)
                        or constrained.intersection(member_ids)):
                    continue
                reference_id = member_ids[0]
                reference_new = new[reference_id]
                reference_old = old[reference_id]
                # R63 positions remain continuous at every commitment. Apply
                # one common displacement so a coupled taut Rope cannot gain
                # or lose span through per-member quantization.
                displacement = tuple(
                    reference_new.as_tuple()[index]
                    - reference_old.as_tuple()[index] for index in range(3))
                for identity in member_ids:
                    prior = old[identity]
                    new[identity] = CartesianPosition(*(prior.as_tuple()[index]
                        + displacement[index] for index in range(3)))
                constrained.update(member_ids)
            for key, stop_time in movement_stop_times.items():
                if stop_time == dest:
                    new[key] = movement_targets[key]
            positions.update(new)
            movement.append(MovementSegment(now,dest,MappingProxyType(segment_motion),
                                             MappingProxyType(old),MappingProxyType(new)))
            now=dest
            if capture is not None and abs(now - capture_time) <= 1e-12:
                _elapsed, rope_id, first_id, second_id, captured = capture
                motion[first_id] = captured.velocity_a
                motion[second_id] = captured.velocity_b
                motion[rope_id] = captured.velocity_rope
                velocity_updates.update({first_id: captured.velocity_a,
                    second_id: captured.velocity_b,
                    rope_id: captured.velocity_rope})
            if now<next_boundary:start(now,'before_boundary')
        # Embedded missiles retain their own Object identity while following
        # the containing Object's committed position at each boundary.
        for key in tuple(positions):
            flight = object.__getattribute__(objects[key], '__dict__').get(
                '_projectile_flight')
            target_id = (None if type(flight) is not ProjectileFlight else
                        flight.embedded_in_target_id)
            if target_id is None:
                continue
            if target_id not in positions or positions[target_id] is None:
                target = objects.get(target_id)
                owners = set()
                if target is not None:
                    container_id = getattr(target, 'parent_container_id', None)
                    if container_id in positions and positions[container_id] is not None:
                        owners.add(container_id)
                    for candidate in objects.values():
                        if not isinstance(candidate, BeingInstance):
                            continue
                        carried = (tuple(candidate.possessions)
                            + tuple(candidate.weapons)
                            + tuple(value for value in
                                candidate.current.body_parts.values()
                                if value is not None)
                            + ((candidate.armor.id,)
                               if getattr(candidate, 'armor', None) is not None else ()))
                        if target_id in carried and positions.get(candidate.id) is not None:
                            owners.add(candidate.id)
                if len(owners) != 1:
                    raise UnsupportedEvaluation(
                        'embedded projectile cannot follow an unavailable or ambiguous containing Object')
                positions[key] = positions[next(iter(owners))]
            else:
                positions[key] = positions[target_id]
        # R63 commits the authoritative full-precision spatial position.
        boundary_motion = {key: vector for key, vector in motion.items()
                           if key not in movement_stop_times
                           or movement_stop_times[key] >= next_boundary}
        fence=_StagedReadFence(id(encounter),next_boundary,tuple(pending),MappingProxyType(events),
            MappingProxyType(initialization),MappingProxyType(registered),MappingProxyType(states),MappingProxyType(positions),
            MappingProxyType(facing_updates), MappingProxyType(boundary_motion))
        context=capture_observer_context(encounter,next_boundary,rng_state=before_rng,
            _stage=fence,_restore_context=_restore_context)
        end_run_rng = None
        end_run_trace = ()
        due_end_runs = tuple(sorted((view for view in context.snapshot.actions.values()
            if view.family == 'end_run' and view.lifecycle == 'pending'
            and view.boundary == next_boundary), key=lambda view:(view.priority,view.order,view.id)))
        if due_end_runs:
            from action_evaluation import _ProvisionalRandom, resolve_end_run_contest
            from movement_intent import (MovementIntent, MovementRateConditions,
                MovementIntentRefusal, prepare_movement_intent, validate_end_run_path,
                _movement_hexes)
            from arena_hex_map import layout_from_encounter_map
            layout = layout_from_encounter_map(context.snapshot.encounter_map)
            end_run_rng = _ProvisionalRandom(before_rng)
            prepared = {}
            results = {}
            for view in due_end_runs:
                data = view.data
                actor = context.snapshot.entity(view.actor_id)
                target = context.snapshot.entity(view.target_id)
                origin = data.get('end_run_origin_position')
                target_origin = data.get('end_run_target_position')
                exit_position = data.get('end_run_exit_position')
                if (layout is None or actor.position is None or target.position is None
                        or origin != actor.position):
                    results[view.id] = ('mover_displaced', ())
                    continue
                if target_origin != target.position:
                    results[view.id] = ('target_moved', ())
                    continue
                conditions_data = data.get('end_run_movement_conditions')
                if (type(conditions_data) is not tuple or len(conditions_data) != 4
                        or type(exit_position) is not CartesianPosition):
                    results[view.id] = ('movement_unavailable', ())
                    continue
                target_cell = layout.cell_at_position(target.position)
                exit_cell = layout.cell_at_position(exit_position)
                origin_cell = layout.cell_at_position(actor.position)
                recorded_target_cell = data.get('end_run_target_cell')
                if (target_cell is None or origin_cell is None or exit_cell is None
                        or target_cell == origin_cell or exit_cell in (origin_cell,target_cell)
                        or recorded_target_cell != (target_cell.column,target_cell.row)):
                    results[view.id] = ('unknown_path', ())
                    continue
                try:
                    conditions = MovementRateConditions(
                        conditions_data[0], conditions_data[1], None,
                        conditions_data[2], conditions_data[3])
                    intent = MovementIntent(view.actor_id, exit_position,
                        data.get('end_run_rate'), view.id, next_boundary,
                        'turn', None)
                    row = prepare_movement_intent(encounter,intent,conditions,
                        duration=1.0,pre_action_snapshot=context.snapshot)
                    if (row.arrival_time_seconds is None
                            or row.arrival_time_seconds > 1.0):
                        results[view.id] = ('insufficient_movement', ())
                        continue
                    route_cells = _movement_hexes(row.start_position,exit_position,layout)
                    if target_cell not in route_cells:
                        results[view.id] = ('unknown_path', ())
                        continue
                    validate_end_run_path(view.actor_id,view.target_id,
                        row.start_position,exit_position,context.snapshot)
                    prepared[view.id] = row
                except MovementIntentRefusal as exc:
                    code = ('occupied_exit' if exc.code in ('occupied_path','conflicting_routes')
                            else 'unknown_path' if exc.code in ('unknown_path','blocked_path','uncertain_path')
                            else 'movement_unavailable')
                    results[view.id] = (code, (('reason',exc.code),))
            # Ambiguous simultaneous claims are refused as a group. No order or
            # identity-based winner is introduced for a shared passage.
            conflicted = set()
            for index,left in enumerate(due_end_runs):
                if left.id not in prepared: continue
                lrow = prepared[left.id]
                lstart = lrow.start_position
                lcells = _movement_hexes(lstart,lrow.intent.destination,layout)
                ltarget = context.snapshot.entity(left.target_id).position
                ltarget_cell = layout.cell_at_position(ltarget)
                for right in due_end_runs[index+1:]:
                    if right.id not in prepared: continue
                    rrow = prepared[right.id]
                    rcells = _movement_hexes(rrow.start_position,rrow.intent.destination,layout)
                    rtarget = context.snapshot.entity(right.target_id).position
                    rtarget_cell = layout.cell_at_position(rtarget)
                    if (left.target_id == right.target_id
                            or ((lcells-{layout.cell_at_position(lstart),ltarget_cell})
                                & (rcells-{layout.cell_at_position(rrow.start_position),rtarget_cell}))):
                        conflicted.update((left.id,right.id))
            for action_id in conflicted:
                results[action_id] = ('contested', ())
            end_run_outputs = {}
            for view in due_end_runs:
                if view.id not in results:
                    end_run_rng.action_id = view.id
                    proposal = resolve_end_run_contest(context.snapshot,view,end_run_rng)
                    metadata = proposal.metadata
                    results[view.id] = (proposal.outcome, metadata)
                outcome, metadata = results[view.id]
                end_run_outputs[view.id] = (outcome,metadata)
                initialization.setdefault(view.id,{})['end_run_phase_result'] = (outcome,metadata)
                if outcome == 'success' and view.id in prepared:
                    row=prepared[view.id]
                    positions[view.actor_id]=row.intent.destination
                    if row.facing_update is not None:
                        facing_updates[view.actor_id]=row.facing_update
                    movement.append(MovementSegment(next_boundary-1,next_boundary,
                        MappingProxyType({view.actor_id:row.velocity_meters_per_second}),
                        MappingProxyType({view.actor_id:row.start_position}),
                        MappingProxyType({view.actor_id:positions[view.actor_id]})))
            end_run_trace=tuple(end_run_rng.trace)
            fence=_StagedReadFence(id(encounter),next_boundary,tuple(pending),
                MappingProxyType(events),MappingProxyType(initialization),
                MappingProxyType(registered),MappingProxyType(states),
                MappingProxyType(positions),MappingProxyType(facing_updates),
                MappingProxyType(boundary_motion))
            context=capture_observer_context(encounter,next_boundary,
                rng_state=end_run_rng.rng.getstate(),_stage=fence,
                _restore_context=_restore_context)
        if adult_member_candidate is not None:
            _require(adult_member_candidate.member_id not in context.snapshot.entities,
                'new adult must be absent from the common interval snapshot')
            _require(all(adult_member_candidate.member_id not in (
                getattr(action,'actor_id',None),getattr(action,'target_id',None),
                getattr(action,'instrument_id',None))
                for action in context.snapshot.actions.values()),
                'current-boundary Action already references proposed adult')
        if _restore_context is not None:
            from checkpoint_restore_dependencies import _PreparedContinuationContext
            from frozen_practice import _validate_imported_prefix
            if type(_restore_context) is not _PreparedContinuationContext:
                raise EvaluationIntegrityError('unsupported trusted-local practice context')
            _validate_imported_prefix(_restore_context.imported_prefix)
            if (_restore_context.evaluation_binding() !=
                    getattr(context.snapshot, 'imported_practice_dependency', None)):
                raise EvaluationIntegrityError('imported practice dependency differs from activated context')
        # Shared mutable Target storage would require an additional aliasing
        # contract during identity-preserving application. Refuse it now.
        current_owners={}; spatial_owners={}
        for key in context.snapshot.entities:
            obj=objects[key]
            _require(sum(x is obj for x in objects.values())==1, 'aliased transitive Object identity')
            obj_data=object.__getattribute__(obj,'__dict__')
            current=id(obj_data['current'])
            _require(current not in current_owners, 'aliased mutable Target current state')
            current_owners[current]=key
            if key in positions and obj_data['spatial_state'] is not None:
                spatial=id(obj_data['spatial_state'])
                _require(spatial not in spatial_owners, 'aliased mutable spatial state')
                spatial_owners[spatial]=key
        supported=build_supported_candidate(context)
        # Resolve targeted Throws only when their committed trajectory reaches
        # the next integer Encounter boundary. The attack and all simultaneous
        # Actions use this same postmovement/preaction snapshot; the following
        # changes stay inside the interval's single atomic publication.
        from action_evaluation import (resolve_targeted_throw_arrival,
            _ProvisionalRandom, EffectIdentity, IdentifiedEffect,
            ProtectionEffect)
        from action_settlement import _project_hp
        impact_rng = _ProvisionalRandom(supported.boundary.provisional_rng_state)
        impact_effects = dict(supported.boundary.effects)
        impact_targets = dict(supported.boundary.targets)
        impact_source_slots = {}
        for identity in impact_effects:
            impact_source_slots[identity.source_action_id] = max(
                impact_source_slots.get(identity.source_action_id, -1), identity.slot)
        spent_deflects = {row[2] for entity in context.snapshot.entities.values()
            for row in getattr(object.__getattribute__(objects[entity.id], '__dict__').get(
                '_projectile_flight'), 'collision_receipts', ())
            if len(row) > 2 and row[0] == 'deflect'}
        updated_projectiles = []
        ordered_projectiles = _order_projectile_updates_by_deflect_event(
            context.snapshot, projectile_updates, movement, spent_deflects)
        for update in ordered_projectiles:
            flight = update.next_flight
            geometry_contact = None
            # The provisional endpoint projection may already say "landed"
            # when impact falls inside this one-second interval. Deflect is an
            # earlier subsecond event, so search the committed incoming flight
            # before accepting that endpoint status as final.
            if (flight.collision_object_id is None
                    and update.prior_flight.status == 'in_flight'):
                interception = _first_deflect_interception(context.snapshot,
                    flight, update.object_id, movement, impact_rng,
                    spent_deflects)
                if interception is not None:
                    flight, used_deflect = interception
                    spent_deflects.add(used_deflect)
                    if (flight.collision_receipts
                            and flight.collision_receipts[-1][1] == 'deflected'):
                        continued_position = flight.position_at(next_boundary)
                        update = replace(update, next_flight=flight,
                            state=replace(update.state, position=continued_position,
                                status='in_flight', impact_time=flight.impact_time,
                                collision_object_id=None))
                        positions[update.object_id] = continued_position
            if flight.is_missile and flight.collision_object_id is None:
                contacts = _first_geometry_contact(context.snapshot,
                    flight, update.object_id, movement)
                if contacts:
                    contact = contacts[0]
                    geometry_contact = contact
                    contact_ids = tuple(row.object_id for row in contacts)
                    flight = replace(flight, status='landed',
                        landing_recorded_at=float(next_boundary),
                        collision_time=contact.entry_time,
                        collision_position=contact.entry_position,
                        collision_object_id=contact.object_id,
                        collision_object_ids=contact_ids)
                    update = replace(update, next_flight=flight,
                        state=replace(update.state, position=contact.entry_position,
                            status='landed', impact_time=contact.entry_time,
                            collision_object_id=contact.object_id))
                    positions[update.object_id] = contact.entry_position
            collided_now = (flight.collision_time is not None
                and flight.collision_time <= next_boundary)
            # On the interception boundary the incoming Throw may already
            # carry an accurate_no_contact/miss result from its old intended
            # target. A successful Deflect supersedes that outcome. With no
            # later represented contact in this interval, retain the redirect
            # and either continue its own trajectory or settle at its projected
            # endpoint; never extend it using the stale target-miss horizon.
            if (flight.impact_outcome == 'deflected'
                    and geometry_contact is None
                    and flight.collision_object_id is None):
                if flight.impact_time <= next_boundary:
                    settled = replace(flight, status='landed',
                        landing_recorded_at=float(next_boundary))
                    endpoint = settled.landing_position
                    state = replace(update.state, position=endpoint,
                        status='landed', impact_time=settled.impact_time,
                        impact_outcome='deflected', collision_object_id=None)
                    positions[update.object_id] = endpoint
                else:
                    current_position = flight.position_at(next_boundary)
                    settled = flight
                    state = replace(update.state, position=current_position,
                        status='in_flight', impact_time=flight.impact_time,
                        impact_outcome='deflected', collision_object_id=None)
                    positions[update.object_id] = current_position
                updated_projectiles.append(replace(update,
                    next_flight=settled, state=state))
                continue
            if (flight.is_missile and flight.impact_outcome in ('miss','location_reached','accurate_no_contact')
                    and flight.collision_object_id is None and not collided_now):
                updated_projectiles.append(update)
                continue
            if ((flight.target_id is None and not flight.is_missile)
                    or flight.impact_time > next_boundary and not collided_now):
                updated_projectiles.append(update)
                continue
            physical_continuation = None
            physical_result = None
            physical_receipt = None
            physical_reaction = None
            contact_ids = flight.collision_object_ids or (
                (flight.collision_object_id,) if flight.collision_object_id else ())
            if len(contact_ids) > 1:
                results = [resolve_targeted_throw_arrival(context.snapshot,
                    replace(flight, collision_object_id=identity,
                        collision_object_ids=(identity,)),
                    update.object_id, impact_rng) for identity in contact_ids]
                outcomes = [row[0] for row in results]
                outcome = ('feature_miss_incidental'
                    if 'feature_miss_incidental' in outcomes else
                    'simultaneous_contact')
                direction = None
                resolved_effects = tuple(effect for row in results for effect in row[2])
                damage = sum(row[3] for row in results)
            else:
                outcome, direction, resolved_effects, damage = resolve_targeted_throw_arrival(
                    context.snapshot, flight, update.object_id, impact_rng)
            physical_contact = geometry_contact
            if geometry_contact is not None and len(contact_ids) == 1:
                body = context.snapshot.entities.get(geometry_contact.object_id)
                intercepted_shield = next((effect for effect in resolved_effects
                    if type(effect) is ProtectionEffect
                    and effect.layer == 'shield' and effect.intercepted
                    and body is not None
                    and effect.target_id in body.data.get('shields', ())), None)
                if intercepted_shield is not None:
                    shield = context.snapshot.entities.get(
                        intercepted_shield.target_id)
                    if (shield is not None
                            and shield.data.get('collision_profile_id') is not None):
                        physical_contact = replace(geometry_contact,
                            object_id=shield.id)
            if physical_contact is not None and len(contact_ids) == 1:
                contact_entity = context.snapshot.entities.get(
                    physical_contact.object_id)
                # A planted tower panel is already resolved by the adopted
                # shield interception path above. It is not an incidental
                # material contact that requires a projectile collision
                # profile.
                if (contact_entity is not None
                        and contact_entity.data.get('tower_shield_plant') is not None):
                    physical_contact = None
            if physical_contact is not None and len(contact_ids) == 1:
                physical = _profile_supported_collision(context.snapshot,
                    flight, update.object_id, physical_contact, movement)
                if physical is not None:
                    (physical_result, physical_receipt,
                     physical_continuation, physical_reaction) = physical
                    if physical_reaction is not None:
                        target_id, contact_axis, before_speed, after_speed, target_position = physical_reaction
                        _apply_profile_target_reaction(movement, positions,
                            target_id, physical_contact.entry_time, next_boundary,
                            target_position, contact_axis, before_speed, after_speed)
            impact_state = replace(update.state, impact_outcome=outcome,
                miss_direction=direction, impact_damage=damage)
            resolved_flight = replace(flight, impact_outcome=outcome,
                miss_direction=direction)
            if physical_continuation is not None:
                continued_position = physical_continuation.position_at(next_boundary)
                resolved_flight = replace(physical_continuation,
                    impact_outcome=outcome, miss_direction=direction)
                impact_state = replace(update.state, position=continued_position,
                    status='in_flight', impact_time=resolved_flight.impact_time,
                    impact_outcome=outcome, miss_direction=direction,
                    impact_damage=damage, collision_object_id=None)
                positions[update.object_id] = continued_position
            elif physical_result is not None:
                collision_identity = physical_receipt[2]
                resolved_flight = replace(resolved_flight,
                    landing_position=geometry_contact.entry_position,
                    collision_time=geometry_contact.entry_time,
                    collision_position=geometry_contact.entry_position,
                    collision_object_id=collision_identity,
                    collision_object_ids=(collision_identity,), status='landed',
                    landing_recorded_at=float(next_boundary),
                    collision_receipts=flight.collision_receipts+
                        (physical_receipt,),
                    embedded_in_target_id=(collision_identity
                        if physical_result.mode == 'embedded' else None))
                impact_state = replace(impact_state,
                    position=geometry_contact.entry_position, status='landed',
                    impact_time=geometry_contact.entry_time,
                    collision_object_id=collision_identity)
                positions[update.object_id] = geometry_contact.entry_position
            if physical_continuation is not None:
                all_resolved_effects = list(resolved_effects)
                total_impact_damage = damage
                # Keep the first contact's adopted HP outcome on the moving
                # flight record as it traverses later geometry. Otherwise a
                # clean pass-through could publish its solver receipt and
                # trajectory while dropping the Being damage and leaving the
                # eventual projectile impact outcome unset.
                continuing = resolved_flight
                for contact_count in range(16):
                    contacts = _first_geometry_contact(context.snapshot,
                        continuing, update.object_id, movement,
                        after_time=continuing.trajectory_segments[-1][0])
                    if not contacts:
                        if continuing.impact_time <= next_boundary:
                            resolved_flight = replace(continuing, status='landed',
                                landing_recorded_at=float(next_boundary))
                            landing = continuing.landing_position
                            impact_state = replace(impact_state,
                                position=landing, status='landed',
                                impact_time=continuing.impact_time)
                            positions[update.object_id] = landing
                        break
                    contact = contacts[0]
                    contact_ids = tuple(row.object_id for row in contacts)
                    contact_flight = replace(continuing, status='landed',
                        landing_recorded_at=float(next_boundary),
                        impact_time=contact.entry_time,
                        landing_position=contact.entry_position,
                        collision_time=contact.entry_time,
                        collision_position=contact.entry_position,
                        collision_object_id=contact.object_id,
                        collision_object_ids=contact_ids,
                        embedded_in_target_id=None)
                    if len(contact_ids) > 1:
                        rows = [resolve_targeted_throw_arrival(context.snapshot,
                            replace(contact_flight, collision_object_id=identity,
                                collision_object_ids=(identity,)),
                            update.object_id, impact_rng) for identity in contact_ids]
                        next_outcome = 'simultaneous_contact'
                        next_direction = None
                        next_effects = tuple(effect for row in rows for effect in row[2])
                        next_damage = sum(row[3] for row in rows)
                        next_physical = None
                    else:
                        next_outcome, next_direction, next_effects, next_damage = (
                            resolve_targeted_throw_arrival(context.snapshot,
                                contact_flight, update.object_id, impact_rng))
                        next_physical = _profile_supported_collision(
                            context.snapshot, contact_flight, update.object_id,
                            contact, movement)
                    all_resolved_effects.extend(next_effects)
                    total_impact_damage += next_damage
                    if next_physical is None:
                        resolved_flight = replace(contact_flight,
                            impact_outcome=next_outcome,
                            miss_direction=next_direction)
                        impact_state = replace(impact_state,
                            position=contact.entry_position, status='landed',
                            impact_time=contact.entry_time,
                            impact_outcome=next_outcome,
                            miss_direction=next_direction,
                            impact_damage=total_impact_damage,
                            collision_object_id=contact.object_id)
                        positions[update.object_id] = contact.entry_position
                        break
                    (next_result, next_receipt, next_continuation,
                     next_reaction) = next_physical
                    if next_reaction is not None:
                        target_id, direction, before_speed, after_speed, target_position = next_reaction
                        _apply_profile_target_reaction(movement, positions,
                            target_id, contact.entry_time, next_boundary,
                            target_position, direction, before_speed, after_speed)
                    if next_continuation is None:
                        resolved_flight = replace(contact_flight,
                            impact_outcome=next_outcome,
                            miss_direction=next_direction,
                            collision_receipts=continuing.collision_receipts+
                                (next_receipt,),
                            embedded_in_target_id=(contact.object_id
                                if next_result.mode == 'embedded' else None))
                        impact_state = replace(impact_state,
                            position=contact.entry_position, status='landed',
                            impact_time=contact.entry_time,
                            impact_outcome=next_outcome,
                            miss_direction=next_direction,
                            impact_damage=total_impact_damage,
                            collision_object_id=contact.object_id)
                        positions[update.object_id] = contact.entry_position
                        break
                    continuing = replace(next_continuation,
                        impact_outcome=next_outcome,
                        miss_direction=next_direction)
                    continued_position = continuing.position_at(next_boundary)
                    resolved_flight = continuing
                    impact_state = replace(impact_state,
                        position=continued_position, status='in_flight',
                        impact_time=continuing.impact_time,
                        impact_outcome=next_outcome,
                        miss_direction=next_direction,
                        impact_damage=total_impact_damage,
                        collision_object_id=None)
                    positions[update.object_id] = continued_position
                else:
                    raise UnsupportedEvaluation(
                        'one-boundary projectile contact chain exceeded sixteen impacts')
                resolved_effects = tuple(all_resolved_effects)
                impact_state = replace(impact_state,
                    impact_damage=total_impact_damage)
            if outcome == 'shield_blocked':
                from action_evaluation import _first_tower_shield_path_intersection
                tower_id = _first_tower_shield_path_intersection(context.snapshot, flight)
                tower_view = None if tower_id is None else context.snapshot.entity(tower_id)
                if tower_view is None or tower_view.geometry is None or tower_view.position is None:
                    raise UnsupportedEvaluation('tower interception lacks its committed contact geometry')
                elapsed = tower_view.geometry.ballistic_intersection_time(
                    flight.release_position, flight.velocity_m_s,
                    flight.impact_time-flight.release_time, tower_view.position, 10.0)
                if elapsed is None:
                    raise UnsupportedEvaluation('tower interception lost its continuous contact root')
                collision_time = flight.release_time + elapsed
                collision_position = flight.position_at(collision_time)
                resolved_flight = replace(resolved_flight,
                    landing_position=collision_position,
                    collision_time=collision_time, collision_position=collision_position,
                    collision_object_id=tower_id, collision_object_ids=(tower_id,),
                    aim_arrival_time=None, status='landed',
                    landing_recorded_at=next_boundary,
                    impact_outcome='shield_blocked')
                positions[update.object_id] = collision_position
                impact_state = replace(impact_state, position=collision_position,
                    status='landed', collision_object_id=tower_id,
                    impact_time=collision_time, impact_outcome='shield_blocked')
            # A missile miss keeps flying along its committed physical ray.
            # No terminal surface is inferred from an absent map feature.
            if (outcome in ('miss','location_reached','accurate_no_contact') and resolved_flight.is_missile
                    and resolved_flight.collision_object_id is None):
                horizon=float(next_boundary+1)
                resolved_flight=replace(resolved_flight,status='in_flight',
                    landing_recorded_at=None,impact_time=horizon)
                resolved_flight=replace(resolved_flight,
                    landing_position=resolved_flight.position_at(horizon))
                miss_position=resolved_flight.position_at(next_boundary)
                impact_state=replace(impact_state,status='in_flight',
                    position=miss_position,impact_time=horizon)
                positions[update.object_id]=miss_position
            # Legacy Throw has no adopted miss distance; preserve its existing
            # explicit unresolved custody outcome.
            elif outcome == 'miss' and resolved_flight.collision_object_id is None:
                history = object.__getattribute__(objects[update.object_id], '__dict__').get(
                    '_atomic_projectile_history', ())
                positions[update.object_id] = history[-1].position
                impact_state = replace(impact_state, position=history[-1].position)
                impact_state = replace(impact_state, status='miss_unresolved')
                resolved_flight = replace(resolved_flight,
                    status='miss_unresolved', landing_recorded_at=None)
            updated_projectiles.append(replace(update, next_flight=resolved_flight,
                state=impact_state))
            for effect in resolved_effects:
                impact_source_slots[flight.source_action_id] = (
                    impact_source_slots.get(flight.source_action_id, -1) + 1)
                identity = EffectIdentity(encounter.id, next_boundary,
                    flight.source_action_id, 'effect', impact_source_slots[flight.source_action_id])
                row = IdentifiedEffect(identity, effect)
                impact_effects[identity] = row
                target = impact_targets[effect.target_id]
                incoming = target.incoming + (row,)
                total, hp, fatals = _project_hp(target.starting_hp, incoming)
                impact_targets[effect.target_id] = replace(target,
                    projected_hp=hp, actual_damage=total, fatal_effect_ids=fatals,
                    incoming=incoming)
                actor_id = flight.attacker_id
                if actor_id in impact_targets:
                    actor = impact_targets[actor_id]
                    impact_targets[actor_id] = replace(actor,
                        outgoing_effect_ids=actor.outgoing_effect_ids + (identity,))
        if any(update.next_flight.impact_outcome is not None for update in updated_projectiles):
            boundary_candidate = replace(supported.boundary,
                targets=MappingProxyType(impact_targets),
                effects=MappingProxyType(impact_effects),
                provisional_rng_state=impact_rng.rng.getstate(),
                trace=supported.boundary.trace + tuple(impact_rng.trace))
            supported = replace(supported, boundary=boundary_candidate,
                effects=boundary_candidate.effects)
        # Position/status transitions also publish when no damage outcome was
        # produced (for example, a fixed physical ray reaching its endpoint).
        projectile_updates = [replace(update,
            state=replace(update.state,
                position=update.state.position))
            for update in updated_projectiles]
        for update in projectile_updates:
            positions[update.object_id] = update.state.position
        # Derive adopted interruptions from the complete successful proposal
        # batch before building queue changes. These cancellations share the
        # Trip/release publication boundary and never rewrite same-boundary
        # outcomes from the frozen common snapshot.
        interrupt_ids=set()
        released_grips={row.effect.state_id for row in supported.boundary.effects.values()
            if type(row.effect) is GrappleStateEffect and row.effect.kind=='grip'
            and row.effect.operation=='release'}
        if released_grips:
            surviving_grips=tuple(row for row in context.snapshot.physical_grips
                if row[0] not in released_grips)
            for view in context.snapshot.actions.values():
                if (view.lifecycle!='pending' or view.family!='grappling'
                        or view.data.get('event_type')!='grapple'
                        or view.boundary<=next_boundary
                        or view.data.get('grip_id') not in released_grips):
                    continue
                if not any(grip[1]==view.actor_id and grip[2]==view.target_id
                           for grip in surviving_grips):
                    interrupt_ids.add(view.id)
        for source_id,proposal in supported.boundary.actions.items():
            source=context.snapshot.actions[source_id]
            if (source.data.get('event_type')!='trip' or proposal.outcome!='success'
                    or source.target_id is None):
                continue
            for view in context.snapshot.actions.values():
                if (view.lifecycle=='pending' and view.family=='melee'
                        and view.data.get('event_type') in ('swing','thrust')
                        and view.actor_id==source.target_id
                        and view.start < next_boundary < view.nominal_end
                        and view.boundary>next_boundary):
                    interrupt_ids.add(view.id)

        incapacitated_ids = {row.effect.target_id for row in supported.boundary.effects.values()
            if type(row.effect) is StunEffect}
        subdual_totals = {}
        for row in supported.boundary.effects.values():
            if type(row.effect) is SubdualEffect:
                subdual_totals[row.effect.target_id] = (
                    subdual_totals.get(row.effect.target_id, 0) + row.effect.amount)
        for target_id, amount in subdual_totals.items():
            target = context.snapshot.entity(target_id)
            states_view = target.data.get('states', {})
            prior = states_view.get('subdual_damage_current', states_view.get('subdual_damage', 0))
            if type(prior) is int and prior + amount >= target.hp:
                incapacitated_ids.add(target_id)
        for target_id in incapacitated_ids:
            for view in context.snapshot.actions.values():
                if (view.lifecycle == 'pending' and view.actor_id == target_id
                        and view.start < next_boundary < view.nominal_end
                        and view.boundary > next_boundary):
                    interrupt_ids.add(view.id)

        # Exactly the native settled ordering: finish due Actions, apply
        # outcome-backed cancellations, release their resources, then publish
        # or start choices at the endpoint fence.
        finished=[];cancelled=[]
        cancelled_added=[]
        for aid in supported.boundary.actions:
            if aid in pending:
                pending.remove(aid)
                if aid not in ed['cancelled_action_list']:
                    finished.append(aid);states[aid]='finished'
        canceled_now=[]
        for aid in sorted(interrupt_ids):
            if aid not in pending:
                continue
            pending.remove(aid);cancelled.append(aid);cancelled_added.append(aid);states[aid]='cancelled'
            canceled_now.append(aid)
        for cid,record in records.items():
            if choice_states[cid] in ('accepted','executing') and all(
                    states.get(aid) in ('finished','cancelled') for aid in record.view.action_ids):
                choice_states[cid]='finished'
        reservations=tuple(r for r in book._reservations if r.boundary>next_boundary)
        reservations=tuple(r for r in reservations if r.action_id not in canceled_now)
        for cid,r in records.items():
            if choice_states[cid]=='executing' and all(states.get(aid) in ('finished','cancelled') for aid in r.view.action_ids):
                choice_states[cid]='finished'
        # Physical profile reactions are applied at their actual subsecond
        # contact after the initial movement-position quantization. Reapply the
        # native centimeter storage rule at final settlement; trajectory and
        # collision receipts retain their own full precision.
        for identity, final_position in tuple(positions.items()):
            if final_position is not None:
                positions[identity] = final_position
        start(next_boundary,'after_settlement')
        revision=wd['_schedule_revision']+sum(len(f.published_choices) for f in fences)+sum(
            a.lifecycle!='cancelled' for a in context.snapshot.actions.values() if a.boundary==next_boundary)+1
        metadata={aid:dict(data) for aid,data in _data_metadata(initialization,encounter).items()}
        for aid in canceled_now:
            metadata.setdefault(aid,{})['canceled_at']=next_boundary
            metadata[aid]['cancellation_reason']=('successful_trip' if any(
                context.snapshot.actions[source_id].data.get('event_type')=='trip'
                and proposal.outcome=='success'
                and context.snapshot.actions[source_id].target_id==context.snapshot.actions[aid].actor_id
                for source_id,proposal in supported.boundary.actions.items())
                else 'last_prerequisite_grip_released')
        metadata=MappingProxyType({aid:MappingProxyType(data) for aid,data in metadata.items()})
        queued_cancelled=tuple(book._uncommitted_cancelled)+tuple(cancelled)
        queues=QueueProjection(tuple(pending),tuple(finished),queued_cancelled,
            tuple(RegistrationIntent(AuthorityReference('event',aid,id(events[aid])),registered[aid][0],
                AuthorityReference('accepted_packet',aid,id(registered[aid][1])),metadata[aid])
                for f in fences for aid in f.registered_action_ids),
            MappingProxyType(states),MappingProxyType(choice_states),reservations,revision)
        provisional=ProvisionalRNG(role,owner_identity,before_rng,supported.boundary.provisional_rng_state,
            end_run_trace+supported.boundary.trace,supported.observer_trace,supported.objective.draws)
        # The authoritative history remains append-only in Encounter state.
        # A candidate needs only its new frame; publication already retains
        # the live history list and appends this one value atomically.
        history=(freeze({'start':checkpoint.start,'time':next_boundary,
            'views':context.snapshot.fatigue}),)
        changes=MappingProxyType({'clock':freeze({'time':next_boundary,'coordinator_time':next_boundary,
            'last_processed_boundary':next_boundary,'interval_start':next_boundary,'active_boundary':None}),
            'positions':MappingProxyType(dict(positions)),
            'velocities':MappingProxyType(dict(velocity_updates)),
            'facings':MappingProxyType(facing_updates), 'environment':freeze({'adapter':'native_update_environment_noop',
                'fatigue':context.snapshot.fatigue,'physiology':context.snapshot.physiology}),
            'fatigue_history':history,'targets':supported.boundary.targets,'objective':supported.objective,
            'recipients':supported.recipients,'lifecycle':supported.lifecycle,
            'action_metadata':metadata,'queues':queues,'rng':provisional,
            'bull_rush_terminations':tuple(sorted(bull_rush_terminations))})
        candidate=IntervalCandidate(encounter.id,next_boundary,checkpoint,tuple(movement),tuple(fences),
            context.snapshot,supported,provisional,changes,
            adult_member_candidate=adult_member_candidate,
            projectile_updates=tuple(projectile_updates))
        _validate_closure(candidate)
        from transactional_progression import _validate_restored_candidate_context
        _validate_restored_candidate_context(encounter,candidate)
        _guard_methods()
        _require(_read_set(encounter)==read_set, 'authoritative dependency changed during interval preparation')
        _require(_rng_input(encounter,rng_state,rng_owner)==(role,owner_identity,before_rng), 'RNG owner changed during preparation')
        issued = replace(candidate,integrity_token=_digest(_semantic(candidate)))
        key = id(issued)
        _ISSUED_CANDIDATES[key] = weakref.ref(issued, lambda ref: _ISSUED_CANDIDATES.pop(key, None))
        return issued


def validate_interval_candidate(encounter, candidate, *, rng_state=None, rng_owner=None):
    """Read-only stale-dependency check for a future 5C2 publisher, not approval.

    No application/commit/rollback is supplied. The same RNG ownership arguments
    used at preparation must be supplied here for caller/facade-owned streams.
    """
    _validate_closure(candidate)
    _require(candidate.integrity_token==_digest(_semantic(candidate)), 'interval candidate integrity mismatch')
    checkpoint=candidate.start_checkpoint
    if id(encounter)!=checkpoint.encounter.identity or encounter.id!=candidate.encounter_id:
        raise StaleInterval('wrong authoritative Encounter identity')
    world=object.__getattribute__(encounter,'__dict__')['universe']
    try: lock=_native_lock(world)
    except (TypeError,KeyError) as exc: raise StaleInterval('changed Universe/lock authority') from exc
    with lock:
        try:
            _preflight(encounter,candidate.boundary)
            if candidate.adult_member_candidate is not None:
                from group_member_realization import validate_adult_member_candidate
                group=world.get_object_by_id(candidate.adult_member_candidate.request.group_id)
                validate_adult_member_candidate(encounter,group,candidate.adult_member_candidate)
            from transactional_progression import _validate_restored_candidate_context
            _validate_restored_candidate_context(encounter,candidate)
            current=_read_set(encounter)
            rng=_rng_input(encounter,rng_state,rng_owner)
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            raise StaleInterval('invalid or changed interval authority') from exc
        if (current!=checkpoint.read_set or _digest(current)!=checkpoint.dependency_token
            or rng!=(candidate.provisional_rng.role,candidate.provisional_rng.owner_identity,candidate.provisional_rng.before)):
            raise StaleInterval('interval identity/content/revision/RNG dependency changed')
    return True
