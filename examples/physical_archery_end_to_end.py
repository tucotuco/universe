"""Run native Shoot profiles through real Encounter chronology.

Command: PYTHONDONTWRITEBYTECODE=1 python -B examples/physical_archery_end_to_end.py

Misses continue as physical flights until represented geometry is contacted;
the demo never invents an unrepresented terminal plane.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(1, str(ROOT / 'examples'))

from archery_catalog import PROFILES
from archery_physics import POUNDS_TO_KILOGRAMS, launch_speed_m_s
from activities import ReadyPreparationAction, ShootAction
from strategy import Strategy
from being import BeingInstance
from experimental_archery_native import build_scene
from object import ObjectInstance
from spatial.geometry import AxisAlignedBox
from spatial.state import CartesianPosition
from weapon import WeaponInstance


def shoot_case(label, *, seed, target_kind='being', tower=False, moving=False,
               weapon_type='Longbow', ammo_type='Arrow (war)', distance=20.0):
    world, encounter, actor, old_bow, _old_arrow, _tower, _rng, _ = build_scene(seed)
    if not tower:
        encounter._choice_book.undo(encounter._choice_book.for_action('archery/plant').id)
        world.get_object_by_id('archery/cover-bearer').set_position(
            CartesianPosition(1.0, 10.0, 0.0))
    else:
        encounter.step(2)
        bearer = world.get_object_by_id('archery/cover-bearer')
        encounter.step(1, velocities={bearer.id: (0.0, 10.0, 0.0)})
    if weapon_type == 'Longbow':
        bow = old_bow
    else:
        bow_id = world.make_weapon_for_being(actor.id, weapon_type, f'{label} launcher')
        encounter.add_object(bow_id)
        bow = world.get_object_by_id(bow_id)
        actor.add_possession(bow_id)
        bow.parent_container_id = actor.id
    if bow.id not in actor.weapons:
        actor.weapons.append(bow.id)
    actor.set_body_part_holds_object('right hand', bow.id)

    if target_kind == 'being':
        target_definition = world.library.being_dictionary.get_object_definition('Human')
        target = BeingInstance(target_definition, f'{label} target', id=f'{label}/target')
        target.current.height = 69
    else:
        target = ObjectInstance(world.library.object_dictionary.get_object_definition('Rock'),
            f'{label} box', id=f'{label}/target')
        target.set_geometry(AxisAlignedBox(1.0, 1.0, 1.0))
    target.set_position(CartesianPosition(distance, 0.0, 1.0 if target_kind == 'object' else 0.0))
    world.add_object(target)
    if target_kind == 'being':
        encounter.add_being(target.id)
    else:
        encounter.add_object(target.id)
    encounter.mark_aware(actor.id, target.id)

    missile = ObjectInstance(world.library.object_dictionary.get_object_definition(ammo_type),
        f'{label} missile', id=f'{label}/missile')
    world.add_object(missile); encounter.add_object(missile.id)
    actor.add_possession(missile.id); missile.parent_container_id = actor.id
    if PROFILES[weapon_type].mechanism == 'hand-drawn':
        actor.current.tags.setdefault('universe.native_dominant_hand', 'right hand')
        actor.current.body_parts['right hand'] = bow.id
        actor.current.body_parts['left hand'] = missile.id
        bow.current.tags.pop('universe.native_ready_preparation', None)
        if label != 'miss':
            actor.current.skills.weapon_skills[bow.current.obj_type] = 10
        nock = ReadyPreparationAction(encounter, actor.id, bow.id, 'nock',
            encounter.time, ammunition_id=missile.id)
        encounter.schedule_choice((nock,))
        encounter.step(nock.end_time-encounter.time)
    aim_z = target.get_position().z + (69 * .0254 * .55 if target_kind == 'being' else 0.0)
    action = ShootAction(world, actor.id, None, bow.id, missile.id,
        encounter.time, strategy=Strategy(attack=10) if label != 'miss' else None,
        aim_mode='fixed', aim_position=(target.get_position().x,
            target.get_position().y, aim_z), aim_radius_m=.5,
        id=f'{label}/shoot')
    encounter.schedule_choice((action,))
    encounter.step(action.end_time-encounter.time)
    flight = missile.__dict__['_projectile_flight']
    released_position = flight.position_at(flight.release_time)
    encounter.step(1, velocities=({target.id: (100.0, 0.0, 0.0)} if moving else None))
    flight = missile.__dict__['_projectile_flight']
    for _ in range(12):
        if flight.impact_outcome is not None:
            break
        encounter.step(1)
        flight = missile.__dict__['_projectile_flight']
    print(f'{label}: weapon={weapon_type} arrow_or_bolt={missile.id} '
          f'boundary={encounter.time} release_m={released_position.as_tuple()} '
          f'end_m={flight.position_at(encounter.time).as_tuple()} '
          f'outcome={flight.impact_outcome} status={flight.status} '
          f'target_hp={getattr(target.current, "hit_points", None)} '
          f'panel_contact={flight.collision_position}')
    return flight


def main():
    print('Native candidate Shoot integration; estimates and physical-rule candidate are not adopted.')
    hit = shoot_case('hit', seed=5)
    miss = shoot_case('miss', seed=1)
    moved = shoot_case('moving-avoidance', seed=5, moving=True)
    tower = shoot_case('tower-intercept', seed=5, tower=True)
    object_hit = shoot_case('box-object-contact', seed=5, target_kind='object', distance=20.0)
    pellet_mass = (world_mass := .0771617929) * POUNDS_TO_KILOGRAMS
    pellet_speed = launch_speed_m_s(effective_energy_j=PROFILES['Pelletbow'].energy_j,
                                    projectile_mass_kg_value=pellet_mass)
    arrow_mass = .17636981 * POUNDS_TO_KILOGRAMS
    arrow_speed = launch_speed_m_s(effective_energy_j=PROFILES['Longbow'].energy_j,
                                   projectile_mass_kg_value=arrow_mass)
    print(f'profile comparison: Longbow/80g arrow={arrow_speed:.3f} m/s; '
          f'Pelletbow/35g pellet={pellet_speed:.3f} m/s')
    if not (hit.impact_outcome in ('hit', 'feature_miss_incidental')
            and miss.impact_outcome in ('hit', 'feature_miss_incidental')
            and moved.impact_outcome == 'location_reached' and tower.impact_outcome == 'shield_blocked'
            and object_hit.impact_outcome == 'object_contact'):
        raise SystemExit('one or more fixed-seed native Shoot outcomes changed')
    if moved.status != 'in_flight' or moved.impact_outcome != 'location_reached':
        raise SystemExit('missed missile did not continue along its represented physical trajectory')
    print('miss continues physically: no absent terminal surface was fabricated.')


if __name__ == '__main__':
    main()
