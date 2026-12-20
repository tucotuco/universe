"""Receipt-backed physical Grab/Hold and distinct Grapple-control projections."""

import math

from action_evaluation import GrappleStateEffect, ObjectGripEffect


def _history_effects(being):
    history = object.__getattribute__(being, '__dict__').get('_atomic_target_history')
    if history is None:
        history = []
    from native_live_history import AppendOnlyHistory
    if type(history) not in (list, AppendOnlyHistory):
        raise ValueError('native Target history is unavailable for physical contact state')
    rows = []
    for record in history:
        state = getattr(record, 'state', None)
        for identified in getattr(state, 'incoming', ()):
            effect = getattr(identified, 'effect', None)
            if type(effect) is GrappleStateEffect:
                rows.append((record.boundary, identified.identity, effect))
    precedence = {'establish': 0, 'transition': 1, 'maintain': 2, 'set': 3, 'release': 4}
    return tuple(sorted(rows, key=lambda row: (row[0], row[2].kind,
        row[2].state_id, precedence[row[2].operation], row[1])))


def _apply_contact_rows(projection, target_id, boundary, incoming):
    grips={row[0]:row for row in projection[0]}
    controls={row[0]:row for row in projection[1]}
    rows=[]
    for identified in incoming:
        if type(identified) is tuple and len(identified)==2:
            identity,effect=identified
        else:
            effect=getattr(identified,'effect',None)
            identity=getattr(identified,'identity',None)
        if type(effect) is GrappleStateEffect:
            rows.append((boundary,identity,effect))
    precedence={'establish':0,'transition':1,'maintain':2,'set':3,'release':4}
    for at,identity,effect in sorted(rows,key=lambda row:(row[0],row[2].kind,
            row[2].state_id,precedence[row[2].operation],row[1])):
        if effect.target_id != target_id:
            raise ValueError('Grapple effect is stored under a different Target')
        if effect.kind=='posture':continue
        table=grips if effect.kind=='grip' else controls
        if effect.operation=='establish':
            table[effect.state_id]=(effect.state_id,effect.actor_id,effect.target_id,
                effect.hand,at,effect.next_check)
            if effect.kind=='control':table[effect.state_id]+=(effect.position or 'standing',)
        elif effect.operation=='maintain':
            prior=table.get(effect.state_id)
            if prior is None:raise ValueError('maintenance effect has no established native state')
            table[effect.state_id]=(*prior[:5],effect.next_check)
            if effect.kind=='control':
                table[effect.state_id]+=(effect.position if effect.position is not None
                    else (prior[6] if len(prior)>6 else 'standing'),)
        elif effect.operation=='transition':
            prior=table.get(effect.state_id)
            if prior is None or effect.kind!='control' or effect.position is None:
                raise ValueError('position transition has no established Grapple control')
            table[effect.state_id]=(*prior[:5],effect.next_check,effect.position)
        elif effect.operation=='release':table.pop(effect.state_id,None)
        else:raise ValueError('unknown native Grapple state transition')
    return (tuple(grips[key] for key in sorted(grips)),
            tuple(controls[key] for key in sorted(controls)))


def _fold_contact_history(encounter):
    """One-time integrity checked reconstruction at native activation/restore."""
    projection=((),())
    objects=encounter.universe.object_registry.object_instances
    for target_id in encounter.being_list:
        being = objects.get(target_id)
        if being is None:
            raise ValueError('Encounter Target identity is missing')
        for boundary, identity, effect in _history_effects(being):
            projection=_apply_contact_rows(projection,target_id,boundary,
                ((identity,effect),))
    return projection


def active_contact_state(encounter):
    """Return the indexed live contact state; rebuild only before activation."""
    from native_live_history import encounter_index
    cached=encounter_index(encounter,'physical_contact_projection')
    if cached is not None:return cached
    return _fold_contact_history(encounter)


def advance_contact_state(encounter, target_candidates, boundary):
    projection=active_contact_state(encounter)
    for target_id,target in sorted(target_candidates.items()):
        projection=_apply_contact_rows(projection,target_id,boundary,target.incoming)
    return projection


def active_object_grip_state(encounter):
    """Fold committed Object-owned receipts and retain only exact live custody."""
    from object import ObjectInstance
    from being import BeingInstance
    objects=encounter.universe.object_registry.object_instances
    active={}
    for object_id,obj in objects.items():
        if type(obj) is BeingInstance or not isinstance(obj,ObjectInstance):
            continue
        history=object.__getattribute__(obj,'__dict__').get('_atomic_target_history',[])
        for record in history:
            state=getattr(record,'state',None)
            for identified in getattr(state,'incoming',()):
                effect=getattr(identified,'effect',None)
                if type(effect) is not ObjectGripEffect or effect.target_id!=object_id:
                    continue
                if effect.operation=='regrip':
                    continue
                if effect.operation in ('anchor', 'release'):
                    continue
                if effect.operation=='establish':
                    active.setdefault(object_id,{})[effect.state_id]=(object_id,effect.state_id,
                        effect.actor_id,effect.holder_id,effect.actor_hand,effect.holder_hand,
                        record.boundary)
                elif effect.operation=='transfer':
                    active.setdefault(object_id,{}).pop(effect.state_id,None)
                else:
                    raise ValueError('unknown native Object Grip transition')
    valid=[]
    being_grips,_controls=active_contact_state(encounter)
    occupied_hands={(row[1],row[3]) for row in being_grips if row[3] is not None}
    for object_id,rows in active.items():
        for row in rows.values():
            _object_id,_state_id,actor_id,holder_id,actor_hand,holder_hand,_boundary=row
            actor=objects.get(actor_id);holder=objects.get(holder_id);obj=objects.get(object_id)
            if (actor is None or holder is None or obj is None
                    or obj.parent_container_id!=holder_id or obj.spatial_state is not None
                    or holder.current.body_parts.get(holder_hand)!=object_id
                    or object_id not in holder.weapons
                    or actor.current.body_parts.get(actor_hand,'missing') is not None
                    or (actor_id,actor_hand) in occupied_hands):
                continue
            valid.append(row)
    return tuple(sorted(valid))


def active_pull_object_grip_state(encounter, object_ids=None):
    """Fold non-custodial physical Grips on positioned free Objects.

    Each row is ``(object_id, grip_id, puller_id, hand, location_m, boundary)``.
    These receipts are deliberately independent of held-weapon custody/Wrest.
    """
    from object import ObjectInstance
    from being import BeingInstance
    objects = encounter.universe.object_registry.object_instances
    active = {}
    candidate_ids = objects if object_ids is None else object_ids
    for object_id in candidate_ids:
        obj = objects.get(object_id)
        if obj is None or type(obj) is BeingInstance or not isinstance(obj,ObjectInstance):
            continue
        history = object.__getattribute__(obj, '__dict__').get(
            '_atomic_target_history', ())
        for record in history:
            state = getattr(record, 'state', None)
            for identified in getattr(state, 'incoming', ()):
                effect = getattr(identified, 'effect', None)
                if (type(effect) is not ObjectGripEffect
                        or effect.target_id != object_id
                        or effect.operation not in ('anchor', 'release')):
                    continue
                if effect.operation == 'anchor':
                    active[effect.state_id] = (object_id, effect.state_id,
                        effect.actor_id, effect.actor_hand,
                        effect.grip_location_m, record.boundary)
                else:
                    active.pop(effect.state_id, None)
    result = []
    for row in active.values():
        object_id, grip_id, actor_id, hand, location, boundary = row
        obj = objects.get(object_id)
        actor = objects.get(actor_id)
        if (obj is None or actor is None or obj.spatial_state is None
                or obj.parent_container_id is not None
                or actor_id not in encounter.being_list
                or hand not in ('left hand', 'right hand')
                or actor.current.body_parts.get(hand) is not None):
            continue
        if (location is not None and
                (type(location) not in (int, float)
                 or not math.isfinite(location) or location < 0)):
            raise ValueError('non-custodial Grip location is malformed')
        result.append(row)
    return tuple(sorted(result))


def shared_object_holders(encounter, object_id):
    """Return the receipt-backed holders from the latest simultaneous Wrest batch."""
    from action import Action
    objects=encounter.universe.object_registry.object_instances
    obj=encounter.universe.object_registry.object_instances.get(object_id)
    if obj is None:
        return ()
    by_boundary={}
    for record in object.__getattribute__(obj,'__dict__').get('_atomic_target_history',()):
        state=getattr(record,'state',None)
        for identified in getattr(state,'incoming',()):
            effect=getattr(identified,'effect',None)
            if (type(effect) is ObjectGripEffect and effect.target_id==object_id
                    and effect.operation=='transfer'):
                by_boundary.setdefault(record.boundary,[]).append(effect)
    if not by_boundary:
        return ()
    effects=by_boundary[max(by_boundary)]
    actions=[encounter.universe.get_event_by_id(effect.source_action_id) for effect in effects]
    if (len(effects)<2 or any(type(action) is not Action or action.event_type!='wrest'
            or action.resolution is None or action.resolution.outcome!='success'
            for action in actions)):
        return ()
    holders=tuple(sorted((effect.actor_id,effect.actor_hand) for effect in effects))
    if len({being_id for being_id,_hand in holders})!=len(holders):
        return ()
    anchor=min(being_id for being_id,_hand in holders)
    if obj.parent_container_id!=anchor or obj.spatial_state is not None:
        return ()
    for being_id,hand in holders:
        being=objects.get(being_id)
        if (being is None or being.current.body_parts.get(hand)!=object_id
                or object_id not in being.weapons or object_id not in being.possessions):
            return ()
    return holders


def successful_touch(encounter, action_id, actor_id, target_id):
    """Require a completed native Touch receipt and matching Action identity."""
    action = encounter.universe.get_event_by_id(action_id)
    from action import Action
    if (type(action) is not Action or action.event_type != 'touch'
            or action.actor_id != actor_id or action.target_id != target_id
            or action_id not in encounter.finished_action_list
            or action.resolution is None or action.resolution.outcome != 'touched'):
        return False
    from native_live_history import encounter_index
    sources = encounter_index(encounter, 'arena_action_sources')
    latest = None if sources is None else sources.get(('touch', actor_id))
    if latest == (action.start_time, action.id, 'touched'):
        return True
    from atomic_publication import PublishedInterval
    records = [r for r in encounter._atomic_interval_history
               if type(r) is PublishedInterval and r.committed
               and r.boundary == action.end_time and action_id in r.action_ids]
    return bool(records)


def trip_contact_kind(encounter, action_id, actor_id, target_id):
    """Return the adopted prior contact kind when its committed receipt qualifies Trip."""
    from action import Action
    from melee_combat import MeleeStrike
    action = encounter.universe.get_event_by_id(action_id)
    if (action is None or action.actor_id != actor_id or action.target_id != target_id
            or action_id not in encounter.finished_action_list or action.resolution is None):
        return None
    if type(action) is Action and action.event_type == 'touch':
        valid = action.resolution.outcome == 'touched'
        kind = 'touch'
    elif type(action) is Action and action.event_type == 'grab':
        valid = action.resolution.outcome == 'success'
        kind = 'grab'
    elif type(action) is MeleeStrike and action.event_type in ('swing', 'thrust'):
        valid = action.resolution.outcome in ('normal', 'critical', 'fatal')
        kind = 'strike'
    else:
        return None
    if not valid:
        return None
    from native_live_history import encounter_index
    sources = encounter_index(encounter, 'arena_action_sources')
    latest = None if sources is None else sources.get(('trip', actor_id, target_id))
    if latest == (action.end_time, action.id, action.resolution.outcome):
        return kind
    from atomic_publication import PublishedInterval
    return kind if any(type(record) is PublishedInterval and record.committed
        and record.boundary == action.end_time and action_id in record.action_ids
        for record in encounter._atomic_interval_history) else None
