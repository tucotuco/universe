"""Encapsulated O(1)-append storage for committed native history prefixes.

Committed rows are deeply immutable and linked by identity. Runtime validation
can therefore fence a prefix by its root, length, and revision without copying
or hashing its prior rows. Iteration remains an explicit historical query.
"""
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from types import MappingProxyType
import weakref


_APPEND_AUTHORITY = object()
_EVENT_STORES = weakref.WeakKeyDictionary()
_DEFENSE_USERS = weakref.WeakKeyDictionary()
_FEINT_COUNTS = weakref.WeakKeyDictionary()
_ENCOUNTER_INDEXES = weakref.WeakKeyDictionary()


def encounter_index_store(encounter):
    return _ENCOUNTER_INDEXES.setdefault(encounter,{})


def encounter_index(encounter, key, default=None):
    return encounter_index_store(encounter).get(key,default)


def arena_action_source_updates(sources, declarations, settled):
    """Return changed dependency entries for newly published native Actions."""
    from action import Action
    from melee_combat import MeleeStrike
    from melee_defense import MeleeDefense

    updates = {}

    def latest(key, rank, action, outcome=None):
        value = (rank, action.id, outcome)
        prior = updates.get(key, sources.get(key))
        if prior is None or value[:2] > prior[:2]:
            updates[key] = value

    for action in declarations:
        latest(('choice_start', action.actor_id), action.start_time, action)
    for action, outcome in settled:
        actor, target = action.actor_id, action.target_id
        latest(('choice_start', actor), action.start_time, action)
        if type(action) is Action and action.event_type == 'touch':
            latest(('touch', actor), action.start_time, action, outcome)
        if type(action) is Action and action.event_type == 'feint' and outcome == 'success':
            latest(('feint', actor, target), action.end_time, action, outcome)
        if ((type(action) is Action and action.event_type == 'touch' and outcome == 'touched')
                or (type(action) is Action and action.event_type == 'grab' and outcome == 'success')
                or (type(action) is MeleeStrike and action.event_type in ('swing', 'thrust')
                    and outcome in ('normal', 'critical', 'fatal'))):
            latest(('trip', actor, target), action.end_time, action, outcome)
        if type(action) is MeleeDefense and action.kind != 'deflect':
            key = ('ready_defense', actor, action.kind)
            ready = updates.get(key, sources.get(key, frozenset()))
            if action.prepared_defense_action_id is not None:
                ready = ready - {action.prepared_defense_action_id}
            if outcome == 'ready':
                ready = ready | {action.id}
            if ready != sources.get(key, frozenset()) or key in updates:
                updates[key] = ready
    return updates


def event_store(universe):
    return _EVENT_STORES[universe]


def retained_defense_source(action):
    from melee_defense import MeleeDefense
    return action.prepared_defense_action_id if type(action) is MeleeDefense else None


def retained_defense_users(universe, source_id):
    """Look up published uses, including terminal/cancelled commitments."""
    index = _DEFENSE_USERS.get(universe)
    if index is not None:
        return index.get(source_id, frozenset())
    # Inactive legacy callers still own their original plain Event dictionary.
    return frozenset(key for key, action in universe.event_history.items()
                     if retained_defense_source(action) == source_id)


def defense_use_store(universe):
    return _DEFENSE_USERS.get(universe)


def feint_count_store(universe):
    return _FEINT_COUNTS.get(universe)


def feint_actor(action):
    from action import Action
    return action.actor_id if type(action) is Action and action.event_type == 'feint' else None


def _change_feint_count(counts, action, delta):
    actor = feint_actor(action)
    if actor is not None:
        count = counts.get(actor, 0) + delta
        if count:
            counts[actor] = count
        else:
            counts.pop(actor, None)


def _change_defense_use(index, identity, source, *, remove=False):
    if source is None:
        return
    users = index.get(source, frozenset())
    users = users - {identity} if remove else users | {identity}
    if users:
        index[source] = users
    else:
        index.pop(source, None)


def _rebuild_event_indexes(universe, events):
    uses = {}
    feints = {}
    for identity, action in events.items():
        _change_defense_use(uses, identity, retained_defense_source(action))
        _change_feint_count(feints, action, 1)
    _DEFENSE_USERS[universe] = uses
    _FEINT_COUNTS[universe] = feints


def bind_event_history(universe):
    data=object.__getattribute__(universe,'__dict__')
    current=data['event_history']
    if type(current) is MappingProxyType:
        return current
    if type(current) is not dict:
        raise TypeError('Universe event registry is not a native dictionary')
    store=dict(current)
    _EVENT_STORES[universe]=store
    _rebuild_event_indexes(universe, store)
    data['event_history']=MappingProxyType(store)
    return data['event_history']


def register_event(universe, event):
    history=object.__getattribute__(universe,'__dict__')['event_history']
    if type(history) is MappingProxyType:
        store = event_store(universe)
        index = _DEFENSE_USERS[universe]
        prior = store.get(event.id)
        _change_defense_use(index, event.id, retained_defense_source(prior), remove=True)
        _change_feint_count(_FEINT_COUNTS[universe], prior, -1)
        store[event.id] = event
        _change_defense_use(index, event.id, retained_defense_source(event))
        _change_feint_count(_FEINT_COUNTS[universe], event, 1)
    elif type(history) is dict:
        history[event.id]=event
    else:
        raise TypeError('unsupported Universe event registry')


def restore_event_history(universe, values):
    history=object.__getattribute__(universe,'__dict__')['event_history']
    if type(history) is MappingProxyType:
        store=event_store(universe);store.clear();store.update(values)
        _rebuild_event_indexes(universe, store)
    elif type(history) is dict:
        history.clear();history.update(values)
    else:
        raise TypeError('unsupported Universe event registry')


def unregister_event(universe, identity, expected):
    """Remove one just-added unpublished event without copying prior history."""
    history=object.__getattribute__(universe,'__dict__')['event_history']
    store=event_store(universe) if type(history) is MappingProxyType else history
    if store.get(identity) is not expected:
        raise RuntimeError('event inverse found an unexpected registry value')
    if type(history) is MappingProxyType:
        _change_defense_use(_DEFENSE_USERS[universe], identity,
                            retained_defense_source(expected), remove=True)
        _change_feint_count(_FEINT_COUNTS[universe], expected, -1)
    del store[identity]


def capture_history_root(history):
    """Capture an append-only root for an O(1) journal inverse."""
    if type(history) is not AppendOnlyHistory:
        raise TypeError('transactional history root requires append-only storage')
    return (object.__getattribute__(history,'_AppendOnlyHistory__root'),
            history.revision)


def rollback_history_appends(history, root, revision, values):
    """Reverse a known append suffix and update its membership index in O(k)."""
    if type(history) is not AppendOnlyHistory:
        raise TypeError('transactional history rollback requires append-only storage')
    node=object.__getattribute__(history,'_AppendOnlyHistory__root')
    applied=[]
    for value in reversed(tuple(values)):
        if node is None or node.value != value:
            break
        applied.append(value)
        node=node.previous
    if node is not root:
        raise RuntimeError('history inverse found an unexpected root')
    index=object.__getattribute__(history,'_AppendOnlyHistory__index')
    if index is not None:
        for value in applied:
            index.discard(value)
    object.__setattr__(history,'_AppendOnlyHistory__root',root)
    object.__setattr__(history,'_AppendOnlyHistory__revision',revision)
    object.__setattr__(history,'_AppendOnlyHistory__checkpoint_list',None)


def immutable_history_value(value, _freeze_record_tree=False, _memo=None):
    """Detach mutable JSON-like history rows into deeply read-only values."""
    if value is None or type(value) in (str, int, float, bool, bytes):
        return value
    memo={} if _memo is None else _memo
    if id(value) in memo:
        return memo[id(value)]
    if type(value) is dict:
        result=MappingProxyType({immutable_history_value(k, _freeze_record_tree, memo): immutable_history_value(v, _freeze_record_tree, memo)
                                 for k, v in value.items()})
        memo[id(value)]=result
        return result
    if type(value) is list:
        result=tuple(immutable_history_value(item, _freeze_record_tree, memo) for item in value)
        memo[id(value)]=result
        return result
    if type(value) is set:
        result=frozenset(immutable_history_value(item, _freeze_record_tree, memo) for item in value)
        memo[id(value)]=result
        return result
    if type(value) is tuple:
        result=tuple(immutable_history_value(item, _freeze_record_tree, memo) for item in value)
        memo[id(value)]=result
        return result
    if type(value) is MappingProxyType:
        result=MappingProxyType({immutable_history_value(k, _freeze_record_tree, memo): immutable_history_value(v, _freeze_record_tree, memo)
                                 for k, v in value.items()})
        memo[id(value)]=result
        return result
    if type(value) is frozenset:
        result=frozenset(immutable_history_value(item, _freeze_record_tree, memo) for item in value)
        memo[id(value)]=result
        return result
    params = getattr(type(value), '__dataclass_params__', None)
    if (is_dataclass(value) and params is not None and params.frozen
            and (_freeze_record_tree or type(value).__name__ == 'TargetIntervalRecord')):
        memo[id(value)]=value
        freeze_tree = _freeze_record_tree or type(value).__name__ == 'TargetIntervalRecord'
        for field in fields(value):
            prior = getattr(value, field.name)
            frozen = immutable_history_value(prior, freeze_tree, memo)
            if frozen is not prior:
                # Preserve the identity of publication-authenticated frozen
                # records: receipts may carry that exact object's identity as
                # an anchor. The record's owner is sealing it before exposing
                # the append-only prefix.
                object.__setattr__(value, field.name, frozen)
    memo[id(value)]=value
    return value


def _deeply_immutable(value, seen=None):
    if value is None or type(value) in (str, int, float, bool, bytes):
        return True
    seen = set() if seen is None else seen
    identity = id(value)
    if identity in seen:
        return True
    seen.add(identity)
    if type(value) in (tuple, frozenset):
        return all(_deeply_immutable(item, seen) for item in value)
    if type(value) is MappingProxyType:
        return all(_deeply_immutable(k, seen) and _deeply_immutable(v, seen)
                   for k, v in value.items())
    params = getattr(type(value), '__dataclass_params__', None)
    if is_dataclass(value) and params is not None and params.frozen:
        return all(_deeply_immutable(getattr(value, field.name), seen)
                   for field in fields(value))
    return False


def _mutable_path(value, path='row', seen=None):
    if value is None or type(value) in (str, int, float, bool, bytes): return None
    seen=set() if seen is None else seen
    if id(value) in seen:return None
    seen.add(id(value))
    if type(value) in (tuple, frozenset):
        for index,item in enumerate(value):
            found=_mutable_path(item,f'{path}[{index}]',seen)
            if found:return found
        return None
    if type(value) is MappingProxyType:
        for key,item in value.items():
            found=_mutable_path(key,f'{path}.key',seen) or _mutable_path(item,f'{path}[{key!r}]',seen)
            if found:return found
        return None
    if type(value) is dict:return path+' is mutable dict'
    if type(value) is list:return path+' is mutable list'
    params=getattr(type(value),'__dataclass_params__',None)
    if is_dataclass(value) and params is not None and params.frozen:
        for field in fields(value):
            found=_mutable_path(getattr(value,field.name),f'{path}.{field.name}',seen)
            if found:return found
        return None
    return f'{path} is mutable {type(value).__name__}'


class _HistoryNode:
    __slots__ = ('previous', 'value', 'length')

    def __init__(self, previous, value):
        object.__setattr__(self, 'previous', previous)
        object.__setattr__(self, 'value', value)
        object.__setattr__(self, 'length', 1 if previous is None else previous.length + 1)

    def __setattr__(self, name, value):
        raise AttributeError('committed history nodes are immutable')


class HistoryPrefixView(Sequence):
    """Immutable view of one protected root, stable across later appends."""
    __slots__ = ('__owner_id','__root','__length','__revision')

    def __init__(self, owner, root, length, revision):
        object.__setattr__(self,'_HistoryPrefixView__owner_id',id(owner))
        object.__setattr__(self,'_HistoryPrefixView__root',root)
        object.__setattr__(self,'_HistoryPrefixView__length',length)
        object.__setattr__(self,'_HistoryPrefixView__revision',revision)

    def __setattr__(self, name, value):
        raise AttributeError('committed history prefix views are read-only')

    def __len__(self):return object.__getattribute__(self,'_HistoryPrefixView__length')

    def __iter__(self):
        rows=[];node=object.__getattribute__(self,'_HistoryPrefixView__root')
        while node is not None:
            rows.append(node.value);node=node.previous
        return reversed(rows)

    def __reversed__(self):
        node = object.__getattribute__(self, '_HistoryPrefixView__root')
        while node is not None:
            yield node.value
            node = node.previous

    def __getitem__(self,index):
        return tuple(self)[index]

    def dependency_token(self):
        return (object.__getattribute__(self,'_HistoryPrefixView__owner_id'),
            object.__getattribute__(self,'_HistoryPrefixView__revision'),len(self),
            id(object.__getattribute__(self,'_HistoryPrefixView__root')))

    def __eq__(self,other):
        return type(other) is HistoryPrefixView and self.dependency_token()==other.dependency_token()

    def __hash__(self):return hash(self.dependency_token())


class AppendOnlyHistory(Sequence):
    """Read-only Sequence whose native owner can append a closed immutable row."""
    __slots__ = ('__root', '__revision', '__index', '__checkpoint_list')

    def __init__(self, values=()):
        root = None
        index = set()
        indexed = True
        for value in values:
            value = immutable_history_value(value)
            if not _deeply_immutable(value):
                raise TypeError(
                    'committed history row is not deeply immutable: '
                    f'{_mutable_path(value)}')
            root = _HistoryNode(root, value)
            try:index.add(value)
            except TypeError:indexed=False
        object.__setattr__(self, '_AppendOnlyHistory__root', root)
        object.__setattr__(self, '_AppendOnlyHistory__revision', len(self))
        object.__setattr__(self, '_AppendOnlyHistory__index', index if indexed else None)
        object.__setattr__(self, '_AppendOnlyHistory__checkpoint_list', None)

    def __setattr__(self, name, value):
        raise AttributeError('committed history storage is read-only')

    def __len__(self):
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        return 0 if root is None else root.length

    def __iter__(self):
        rows = []
        node = object.__getattribute__(self, '_AppendOnlyHistory__root')
        while node is not None:
            rows.append(node.value)
            node = node.previous
        return reversed(rows)

    def __contains__(self, value):
        index = object.__getattribute__(self, '_AppendOnlyHistory__index')
        if index is not None:
            try:return value in index
            except TypeError:return False
        return any(row == value for row in self)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self)[index]
        if type(index) is not int:
            raise TypeError('history indices must be integers or slices')
        length = len(self)
        if index < 0:
            index += length
        if index < 0 or index >= length:
            raise IndexError('committed history index out of range')
        node = object.__getattribute__(self, '_AppendOnlyHistory__root')
        for _ in range(length - index - 1):
            node = node.previous
        return node.value

    def __eq__(self, other):
        try:
            return tuple(self) == tuple(other)
        except TypeError:
            return False

    @property
    def revision(self):
        return object.__getattribute__(self, '_AppendOnlyHistory__revision')

    def dependency_token(self):
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        return (id(self), self.revision, len(self), id(root),
                None if root is None else id(root.value))

    def prefix_view(self):
        return HistoryPrefixView(self,
            object.__getattribute__(self,'_AppendOnlyHistory__root'),len(self),self.revision)

    def _checkpoint_list(self):
        rows=object.__getattribute__(self,'_AppendOnlyHistory__checkpoint_list')
        if rows is None:
            rows=list(self)
            object.__setattr__(self,'_AppendOnlyHistory__checkpoint_list',rows)
        return rows

    def _append(self, value, authority):
        if authority is not _APPEND_AUTHORITY:
            raise PermissionError('committed history append is publication-owned')
        if not _deeply_immutable(value):
            value = immutable_history_value(value)
        if not _deeply_immutable(value):
            raise TypeError('committed history row is not deeply immutable')
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        object.__setattr__(self, '_AppendOnlyHistory__root', _HistoryNode(root, value))
        object.__setattr__(self, '_AppendOnlyHistory__revision', self.revision + 1)
        object.__setattr__(self, '_AppendOnlyHistory__checkpoint_list', None)
        index = object.__getattribute__(self, '_AppendOnlyHistory__index')
        if index is not None:
            try:index.add(value)
            except TypeError:object.__setattr__(self, '_AppendOnlyHistory__index', None)

    def _restore_root(self, root, revision, authority):
        if authority is not _APPEND_AUTHORITY:
            raise PermissionError('committed history rollback is publication-owned')
        if root is not None and type(root) is not _HistoryNode:
            raise TypeError('invalid committed history root')
        object.__setattr__(self, '_AppendOnlyHistory__root', root)
        object.__setattr__(self, '_AppendOnlyHistory__revision', revision)
        object.__setattr__(self, '_AppendOnlyHistory__checkpoint_list', None)
        index=set();node=root;indexed=True
        while node is not None:
            try:index.add(node.value)
            except TypeError:indexed=False;break
            node=node.previous
        object.__setattr__(self, '_AppendOnlyHistory__index', index if indexed else None)

    def last_entity_at_boundary(self, entity_id, boundary):
        """Find a matching row in the current boundary suffix in O(suffix)."""
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        if root is None or root.value.boundary != boundary:
            return None
        index = root.length - 1
        node = root
        while node is not None and node.value.boundary == boundary:
            if node.value.entity_id == entity_id:
                return index
            node = node.previous
            index -= 1
        return None

    def tail_values_at_boundary(self, boundary):
        """Return only immutable values from the final observer boundary."""
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        if root is None or root.value.boundary != boundary:
            return ()
        values = []
        node = root
        while node is not None and node.value.boundary == boundary:
            values.append(node.value)
            node = node.previous
        values.reverse()
        return tuple(values)

    def _replace_at(self, index, value, authority):
        """Replace one row by path-copying only the current history suffix."""
        if authority is not _APPEND_AUTHORITY:
            raise PermissionError('committed history replacement is publication-owned')
        root = object.__getattribute__(self, '_AppendOnlyHistory__root')
        length = 0 if root is None else root.length
        if type(index) is not int or not 0 <= index < length:
            raise IndexError('committed history replacement index is invalid')
        value = immutable_history_value(value)
        if not _deeply_immutable(value):
            raise TypeError('committed history row is not deeply immutable')
        suffix = []
        node = root
        for _ in range(length - index - 1):
            suffix.append(node.value)
            node = node.previous
        replacement = _HistoryNode(node.previous, value)
        for prior in reversed(suffix):
            replacement = _HistoryNode(replacement, prior)
        object.__setattr__(self, '_AppendOnlyHistory__root', replacement)
        object.__setattr__(self, '_AppendOnlyHistory__revision', self.revision + 1)
        object.__setattr__(self, '_AppendOnlyHistory__index', None)
        object.__setattr__(self, '_AppendOnlyHistory__checkpoint_list', None)

    def _restore_replaced_tail(self, root, revision, index, checkpoint_list, authority):
        """Restore an exact owner-captured tail root and derived-cache pointers."""
        if authority is not _APPEND_AUTHORITY:
            raise PermissionError('committed history rollback is publication-owned')
        if root is not None and type(root) is not _HistoryNode:
            raise TypeError('invalid committed history root')
        object.__setattr__(self, '_AppendOnlyHistory__root', root)
        object.__setattr__(self, '_AppendOnlyHistory__revision', revision)
        object.__setattr__(self, '_AppendOnlyHistory__index', index)
        object.__setattr__(self, '_AppendOnlyHistory__checkpoint_list', checkpoint_list)


def bind_committed_history(owner, field, *, values=None):
    """Bind a list-backed checkpoint field to immutable append-only storage."""
    data = object.__getattribute__(owner, '__dict__')
    current = data.get(field, [] if values is None else values)
    if type(current) is AppendOnlyHistory:
        return current
    if not isinstance(current, (list, tuple)):
        raise TypeError(f'{field} is not a native history sequence')
    history = AppendOnlyHistory(current)
    data[field] = history
    return history


def append_controlled(history, value):
    """Append from an existing scheduler-owned mutation boundary."""
    if type(history) is AppendOnlyHistory:
        history._append(value, _APPEND_AUTHORITY)
    elif type(history) is list:
        history.append(value)
    else:
        raise TypeError('unsupported committed history storage')


def bind_encounter_histories(encounter):
    """Install the runtime boundary after checkpoint validation or at activation."""
    data = object.__getattribute__(encounter, '__dict__')
    from action_choice import bind_choicebook_indexes
    # A Universe may own several Encounters. Native preflight examines their
    # accepted ChoiceBooks together, so restore each protected index before
    # checking any one Encounter's next live dependency set.
    for book in getattr(data['universe'], '_choice_books', ()):
        bind_choicebook_indexes(book)
    bind_choicebook_indexes(data['_choice_book'])
    for field in ('_atomic_interval_history', 'fatigue_frame_history',
                  'finished_action_list', 'cancelled_action_list'):
        bind_committed_history(encounter, field)
    world = data['universe']
    bind_event_history(world)
    indexes=encounter_index_store(encounter)
    if 'arena_action_sources' not in indexes:
        # Restore the bounded projections once from authoritative scheduler
        # records. No application metadata or new portable field is required.
        declarations = (member.action
                        for record in data['_choice_book']._choices.values()
                        if record.view.state in ('accepted', 'executing', 'finished')
                        for member in record.members)
        from itertools import chain
        def settled_actions():
            for identity in chain(data['finished_action_list'], data['cancelled_action_list']):
                action = world.event_history.get(identity)
                outcome = getattr(getattr(action, 'resolution', None), 'outcome', None)
                if outcome is not None:
                    yield action, outcome
        sources = arena_action_source_updates({}, declarations, settled_actions())
        # A committed use can predate this reconstruction's iteration order.
        for key, identities in tuple(sources.items()):
            if key[0] == 'ready_defense':
                sources[key] = frozenset(identity for identity in identities
                                         if not retained_defense_users(world, identity))
        indexes['arena_action_sources'] = sources
    if 'ready_deflect_action_ids' not in indexes:
        ready = set()
        from melee_defense import MeleeDefense
        from action_evaluation import ActionProposal
        for action_id in data['finished_action_list']:
            action = world.event_history.get(action_id)
            if (type(action) is MeleeDefense and action.kind == 'deflect'
                    and type(action.resolution) is ActionProposal
                    and action.resolution.outcome == 'ready'):
                ready.add(action_id)
        # Native restore derives the ready set from existing Action and
        # projectile records, so consumed preparations need no wire fields.
        for obj in world.object_registry.object_instances.values():
            flight = object.__getattribute__(obj, '__dict__').get('_projectile_flight')
            ready.difference_update(row[2] for row in getattr(flight, 'collision_receipts', ())
                                    if row[0] == 'deflect')
        indexes['ready_deflect_action_ids'] = frozenset(ready)
    if 'physical_contact_projection' not in indexes:
        from physical_contact import _fold_contact_history
        indexes['physical_contact_projection'] = _fold_contact_history(encounter)
    objects = world.object_registry.object_instances
    for entity in objects.values():
        fields_to_bind = ('_atomic_target_history', 'skill_use_history',
                          '_atomic_projectile_history')
        entity_data = object.__getattribute__(entity, '__dict__')
        for field in fields_to_bind:
            if field in entity_data:
                bind_committed_history(entity, field)
        for field in ('_arena_perception_ledger', '_arena_search_object_ledger'):
            ledger = entity_data.get(field)
            if ledger is not None:
                ledger_data = object.__getattribute__(ledger, '__dict__')
                if '_history' in ledger_data:
                    bind_committed_history(ledger, '_history')
    return encounter
