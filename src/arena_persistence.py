"""Portable, strict local file wrapper for generated Arena checkpoints."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import stat
import zipfile
import zlib

from arena_native_snapshot import encode as encode_native, decode as decode_native


SCHEMA = 'universe.generated-arena-save/16'
MAX_BYTES = 64 * 1024 * 1024
MAX_NATIVE_STATE_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 4098
MAX_ARCHIVE_CONTENT_BYTES = 64 * 1024 * 1024
_FIELDS = frozenset(('schema','native_state_base64','session','sha256'))
_ARCHIVE_SCHEMA = 'universe.generated-arena-portable-archive/5'
_NATIVE_SESSION_SCHEMA = 'universe.generated-arena-native-session/4'
_PUBLISHED_PREVIEW_SAVE_SCHEMA = 'universe.generated-arena-save/15'
_PUBLISHED_PREVIEW_ARCHIVE_SCHEMA = 'universe.generated-arena-portable-archive/4'
_NATIVE_SESSION_FIELDS = frozenset((
    'schema', 'native_state_zlib_base64', 'session', 'audio_assets', 'sha256'))


class ArenaSaveRejected(ValueError):
    """Arena save data is malformed or outside the reviewed file contract."""


def _pairs(rows):
    result={}
    for key,value in rows:
        if key in result:raise ArenaSaveRejected('duplicate Arena save field')
        result[key]=value
    return result


def _canonical(value):
    try:
        return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),
                          allow_nan=False).encode('utf-8')
    except (TypeError,ValueError,UnicodeError,RecursionError) as exc:
        raise ArenaSaveRejected(f'Arena save contains unsupported data: {exc}') from exc


def _handle_bindings(session, payload):
    inverse = {handle: identity for identity, handle in session._view_handles.items()}
    referenced = set()
    def collect(value, key=None):
        if type(value) is dict:
            for child_key, child in value.items():
                collect(child, child_key)
        elif type(value) is list:
            for child in value:
                collect(child, key)
        elif key and (key == 'handle' or key.endswith('_handle')
                      or key == 'crew_handles') and value is not None:
            if type(value) is not str or value not in inverse:
                raise ArenaSaveRejected('saved Action intent contains an unknown entity handle')
            referenced.add(value)
    collect(payload)
    return [[handle, inverse[handle]] for handle in sorted(referenced)]


def _action_program_editor_state(session):
    payload = session._last_action_program_payload
    if payload is None:
        return None
    if (type(payload) is not dict or set(payload) != {'components'}
            or type(payload['components']) is not list
            or not 1 <= len(payload['components']) <= 4):
        raise ArenaSaveRejected('saved Action Program editor base is malformed')
    return {'payload': payload, 'handle_bindings': _handle_bindings(session, payload)}


def _repeat_candidate_state(session):
    payload = session._repeat_action_payload
    path = session._repeat_action_path
    if payload is None and path is None:
        return None
    if type(path) is not str or type(payload) is not dict:
        raise ArenaSaveRejected('saved Repeat Action route or payload is malformed')
    action_ids = list(session._last_action_program_action_ids)
    if len(action_ids) not in (0, 1) or any(type(value) is not str for value in action_ids):
        raise ArenaSaveRejected('Repeat Action identities are malformed')
    choice_id = session._last_action_program_choice_id
    if (len(action_ids) == 1) != (type(choice_id) is str and bool(choice_id)):
        raise ArenaSaveRejected('Repeat Action Choice identity is inconsistent')
    if len(action_ids) != 1:
        raise ArenaSaveRejected('Repeat Action candidate must name one native Action')
    candidate = session._active
    if candidate is None:
        return None
    action_id = action_ids[0]
    action = candidate.universe.get_event_by_id(action_id)
    choice = candidate.encounter._choice_book._choices.get(choice_id)
    if (action is None and (choice is None or not any(
            member.action.id == action_id for member in choice.members))):
        # Cancellation can deliberately remove a withdrawn Action from native
        # event lookup. Keep the live bounded candidate until the session ends,
        # but do not serialize a candidate whose authoritative origin cannot
        # be reconstructed by a current-format Load.
        return None
    return {'path': path, 'payload': payload, 'action_ids': action_ids,
            'choice_id': choice_id, 'handle_bindings': _handle_bindings(session, payload)}


def _tree(value,depth=0,count=None):
    if count is None:count=[0]
    count[0]+=1
    if count[0]>1_000_000 or depth>96:raise ArenaSaveRejected('Arena save exceeds structural limits')
    if value is None or type(value) in (bool,int,str):return
    if type(value) is float:
        if not math.isfinite(value):raise ArenaSaveRejected('Arena save contains a non-finite number')
        return
    if type(value) is list:
        for row in value:_tree(row,depth+1,count)
        return
    if type(value) is dict and all(type(key) is str for key in value):
        for row in value.values():_tree(row,depth+1,count)
        return
    raise ArenaSaveRejected('Arena save contains an unsupported value')


def _session_record(session, native_wire):
    from arena_browser_session import GeneratedArenaSession
    from arena_initialization import ArenaInitializationCandidate
    from arena_movement_plan_checkpoint import capture_accepted_plan
    if type(session) is not GeneratedArenaSession:
        raise ArenaSaveRejected('GeneratedArenaSession is required')
    candidate=session._active
    if type(candidate) is not ArenaInitializationCandidate:
        raise ArenaSaveRejected('Generate an Arena before saving')
    if session._opponent_strategy not in ('none', 'attack_only', 'defense_only'):
        raise ArenaSaveRejected('Arena opponent strategy is unsupported')
    if (session._encounter_mode not in ('player_vs_arena', 'arena_vs_arena')
            or type(session._arena_strategies) is not list or len(session._arena_strategies) != 2
            or any(value not in ('none', 'attack_only', 'defense_only')
                   for value in session._arena_strategies)):
        raise ArenaSaveRejected('Arena mode or controller strategies are unsupported')
    players=candidate.participants
    sources=[]
    for participant in players:
        native=participant.native
        sources.append([participant.role,participant.native.being.id,
            base64.b64encode(native.source_record_bytes).decode('ascii'),
            native.source_sha256,native.generator_context,native.generator_run])
    grounds=[]
    for row in candidate.ground_objects:
        grounds.append([row.source_item_id,row.native_object_id,row.category,
            row.native_type_key,row.origin,row.column,row.row,
            [float(v).hex() for v in row.position.as_tuple()]])
    plan=None
    if session._movement_plan is not None:
        try:plan=base64.b64encode(capture_accepted_plan(session)).decode('ascii')
        except (TypeError,ValueError) as exc:
            raise ArenaSaveRejected(f'accepted movement plan is not portable: {exc}') from exc
    premise=candidate.world_premise
    return {
        'encounter_name':session._encounter_name,
        'player_name':session._player_name,
        'player_id':players[0].native.being.id,
        'opponent_id':players[1].native.being.id,
        'starting_experience':candidate.starting_experience,
        'root_seed':candidate.root_seed,
        'placement_seed':candidate.placement_seed,
        'map':[candidate.arena_map.width_cells,candidate.arena_map.height_cells],
        'world_premise':[premise.terrain,premise.route,float(premise.terrain_multiplier).hex(),
            float(premise.hampered_multiplier).hex(),premise.unobstructed,premise.collision_adjudicated],
        'display_names':[[key,value] for key,value in sorted(session._display_names.items())],
        'display_name_history':[[key,[[when,name] for when,name in rows]]
            for key,rows in sorted(session._display_name_history.items())],
        'movement_plan_base64':plan,
        'movement_sequence':session._movement_sequence,
        'previous_self_positions': [
            [identity, boundary, [float(value).hex() for value in position.as_tuple()]]
            for identity, (boundary, position) in sorted(session._previous_self_positions.items())
            if identity in (players[0].native.being.id, players[1].native.being.id)
            and position is not None],
        'selected_entity_id':next((key for key,value in session._view_handles.items()
            if value==session._selected_entity_handle),None),
        'source_beings':sources,
        'ground_objects':grounds,
        'ground_loadout_provenance':list(candidate.ground_loadout_provenance),
        'initial_equipment_provenance':list(candidate.initial_equipment_provenance),
        'equipment_mode':candidate.equipment_mode,
        'opponent_strategy':session._opponent_strategy,
        'encounter_mode':session._encounter_mode,
        'arena_strategies':list(session._arena_strategies),
        'authored_scenario_id':session._authored_scenario_id,
        'attack_dc_events':[dict(row) for row in session._attack_dc_events],
        'audio_configuration':__import__('arena_audio_configuration').configuration_manifest(
            session._audio_configuration),
        'action_program_editor_state':_action_program_editor_state(session),
        'repeat_candidate_state':_repeat_candidate_state(session),
    }


def encode(session, native_inventory):
    from arena_history_segments import split
    try:
        snapshot, definitions, segments, metrics = split(native_inventory)
    except (TypeError, ValueError) as exc:
        raise ArenaSaveRejected(f'native Arena state cannot be segmented: {exc}') from exc
    with session._lock:
        record=_session_record(session,b'')
        _tree(record)
        entries={'session.json':_canonical(record), 'snapshot.json':snapshot,
                 'definitions.json':definitions}
        unique_audio={row['sha256']:row['data']
                      for row in session._audio_configuration.values()}
        for digest,data in unique_audio.items():
            entries[f'audio/{digest}.wav']=data
        for index, segment in enumerate(segments):
            entries[f'history/segment-{index:06d}.json']=segment
        _need_archive(len(entries) <= MAX_ARCHIVE_ENTRIES,
                      'Arena archive has too many independent entries')
        total_content=sum(map(len,entries.values()))
        _need_archive(total_content <= MAX_ARCHIVE_CONTENT_BYTES,
                      'Arena archive exceeds aggregate decoded content limit')
        listing=[{'name':name,'size':len(data),
                  'sha256':hashlib.sha256(data).hexdigest()}
                 for name,data in sorted(entries.items())]
        manifest_payload={'schema':_ARCHIVE_SCHEMA,'save_schema':SCHEMA,
            'entry_count':len(entries),'history_segment_count':len(segments),
            'snapshot_cursor':metrics['history_cursor'],
            'snapshot_sha256':hashlib.sha256(snapshot).hexdigest(),
            'definitions_sha256':hashlib.sha256(definitions).hexdigest(),
            'entries':listing,
            'metrics':{'snapshot_bytes':metrics['snapshot_bytes'],
                'definitions_bytes':metrics['definition_bytes'],
                'definitions_nodes':metrics['definition_nodes'],
                'history_bytes':metrics['history_bytes'],
                'snapshot_nodes':metrics['snapshot_nodes'],
                'snapshot_depth':metrics['snapshot_depth'],
                'history_wire_nodes':metrics['history_wire_nodes'],
                'aggregate_document_nodes':metrics['aggregate_document_nodes'],
                'history_max_depth':metrics['history_max_depth'],
                'history_segments':metrics['history_segment_count'],
                'history_owned_nodes':metrics['history_owned_nodes'],
                'completed_action_roots':metrics['completed_action_roots'],
                'total_inventory_nodes':metrics['total_inventory_nodes'],
                'history_field_entries':metrics['history_field_entries']}}
        manifest=_canonical(dict(manifest_payload,
            sha256=hashlib.sha256(_canonical(manifest_payload)).hexdigest()))
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6,strict_timestamps=True) as archive:
            _write_archive_entry(archive,'manifest.json',manifest)
            for name,data in sorted(entries.items()):
                _write_archive_entry(archive,name,data)
        wire=output.getvalue()
    if len(wire)>MAX_BYTES:raise ArenaSaveRejected('Arena archive exceeds the file size limit')
    return wire


def encode_native_session(session, native_save_wire):
    """Wrap the Arena-only presentation metadata around the native Save API.

    Native state/history remain owned by ``native_persistence``. This small
    consumer envelope carries only the generated Arena map and source-profile
    metadata needed to restore the browser view; current portable `/12` files
    and the native-session envelope remain supported.
    """
    if type(native_save_wire) is not bytes or not native_save_wire:
        raise ArenaSaveRejected('native Save payload is empty or malformed')
    if len(native_save_wire) > MAX_NATIVE_STATE_BYTES:
        raise ArenaSaveRejected('native Save payload exceeds the Arena file size limit')
    session_record = _session_record(session, native_save_wire)
    audio_assets = {row['sha256']:base64.b64encode(row['data']).decode('ascii')
                    for row in session._audio_configuration.values()}
    _tree(session_record)
    body = {
        'schema': _NATIVE_SESSION_SCHEMA,
        'native_state_zlib_base64': base64.b64encode(
            zlib.compress(native_save_wire, level=6)).decode('ascii'),
        'session': session_record,
        'audio_assets': audio_assets,
    }
    wire = _canonical(dict(body, sha256=hashlib.sha256(_canonical(body)).hexdigest()))
    if len(wire) > MAX_BYTES:
        raise ArenaSaveRejected('native Arena session file exceeds the size limit')
    return wire


def _need_archive(ok, message):
    if not ok:raise ArenaSaveRejected(message)


def _write_archive_entry(archive,name,data):
    info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
    info.compress_type=zipfile.ZIP_DEFLATED
    info.external_attr=0o600 << 16
    info.create_system=3
    archive.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)


def _decode_archive(wire):
    from arena_history_segments import reassemble
    _need_archive(type(wire) is bytes and len(wire)<=MAX_BYTES,
                  'Arena archive is empty or exceeds the file limit')
    try:
        archive=zipfile.ZipFile(io.BytesIO(wire),'r')
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArenaSaveRejected('Arena portable archive is invalid') from exc
    with archive:
        infos=archive.infolist()
        _need_archive(0<len(infos)<=MAX_ARCHIVE_ENTRIES,
                      'Arena archive entry count is outside limits')
        names=[item.filename for item in infos]
        _need_archive(len(names)==len(set(names)) and 'manifest.json' in names,
                      'Arena archive has duplicate entries or no manifest')
        _need_archive(all(not item.is_dir() and not item.flag_bits & 1
                          and item.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                          and stat.S_IFMT(item.external_attr >> 16) != stat.S_IFLNK
                          and item.file_size<=MAX_ARCHIVE_CONTENT_BYTES
                          and item.filename and not item.filename.startswith('/')
                          and '\\' not in item.filename
                          and all(part not in ('','.','..') for part in item.filename.split('/'))
                          for item in infos),
                      'Arena archive entry path or metadata is unsafe')
        decoded_total=sum(item.file_size for item in infos)
        _need_archive(decoded_total<=MAX_ARCHIVE_CONTENT_BYTES,
                      'Arena archive exceeds aggregate decoded content limit')
        _need_archive(all(item.file_size <= max(1,item.compress_size)*200
                          for item in infos),
                      'Arena archive compression ratio exceeds safety limit')
        try:
            raw={item.filename:archive.read(item) for item in infos}
        except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
            raise ArenaSaveRejected('Arena archive CRC or decompression validation failed') from exc
    def parse(name):
        try:
            value=json.loads(raw[name].decode('utf-8'),object_pairs_hook=_pairs,
                parse_constant=lambda _x:(_ for _ in ()).throw(ValueError('nonfinite number')))
        except (KeyError,UnicodeError,ValueError,RecursionError) as exc:
            raise ArenaSaveRejected(f'Arena archive {name} is invalid JSON') from exc
        canonical=(_canonical(value) if name=='session.json'
                   else __import__('arena_history_segments')._canonical(value))
        if canonical!=raw[name]:
            raise ArenaSaveRejected(f'Arena archive {name} is not canonical')
        return value
    manifest=parse('manifest.json')
    archive_versions = {
        SCHEMA: _ARCHIVE_SCHEMA,
        _PUBLISHED_PREVIEW_SAVE_SCHEMA: _PUBLISHED_PREVIEW_ARCHIVE_SCHEMA,
    }
    save_schema = manifest.get('save_schema') if type(manifest) is dict else None
    archive_schema = archive_versions.get(save_schema) if type(save_schema) is str else None
    if type(manifest) is dict and archive_schema is None:
        raise ArenaSaveRejected(
            f"unsupported legacy Arena save schema; expected {SCHEMA}")
    current_fields={'schema','save_schema','entry_count','history_segment_count',
            'snapshot_cursor','snapshot_sha256','definitions_sha256','entries','metrics','sha256'}
    _need_archive(type(manifest) is dict
        and set(manifest)==current_fields and manifest['schema']==archive_schema,
        'Arena archive manifest schema is unknown or malformed')
    payload={key:value for key,value in manifest.items() if key!='sha256'}
    _need_archive(type(manifest['sha256']) is str and hashlib.sha256(_canonical(payload)).hexdigest()==manifest['sha256'],
                  'Arena archive manifest digest does not match')
    metric_fields={'snapshot_bytes','history_bytes','snapshot_nodes',
                   'snapshot_depth','history_wire_nodes','history_max_depth',
                   'history_segments','history_owned_nodes',
                   'total_inventory_nodes','history_field_entries'}
    metric_fields |= {'definitions_bytes','definitions_nodes',
                      'aggregate_document_nodes','completed_action_roots'}
    metrics=manifest['metrics']
    history_field_entries=metrics.get('history_field_entries') if type(metrics) is dict else None
    _need_archive(type(metrics) is dict and set(metrics)==metric_fields
        and all(type(value) is int and value>=0 for key,value in metrics.items()
                if key!='history_field_entries')
        and type(history_field_entries) is dict
        and all(type(key) is str and type(value) is int and value>=0
                for key,value in history_field_entries.items())
        and type(manifest['snapshot_cursor']) is int and manifest['snapshot_cursor']>=0,
        'Arena archive metrics or history cursor are malformed')
    listing=manifest['entries']
    _need_archive(type(listing) is list and manifest['entry_count']==len(raw)-1
                  and len(listing)==len(raw)-1,
                  'Arena archive manifest entry set is incomplete')
    declared={}
    for row in listing:
        _need_archive(type(row) is dict and set(row)=={'name','size','sha256'}
            and type(row['name']) is str and row['name'] not in declared
            and type(row['size']) is int and type(row['sha256']) is str,
            'Arena archive manifest entry is malformed')
        declared[row['name']]=row
    _need_archive(set(raw)-{'manifest.json'}==set(declared),
                  'Arena archive contains undeclared or missing entries')
    for name,row in declared.items():
        _need_archive(len(raw[name])==row['size']
            and hashlib.sha256(raw[name]).hexdigest()==row['sha256'],
            'Arena archive entry digest or size does not match')
    segment_names=sorted(name for name in raw if name.startswith('history/'))
    expected_names=[f'history/segment-{index:06d}.json'
                    for index in range(len(segment_names))]
    session=parse('session.json')
    audio_names=sorted(name for name in raw if name.startswith('audio/'))
    audio_manifest=session.get('audio_configuration') if type(session) is dict else None
    try:
        audio_hashes={row['sha256'] for row in audio_manifest.values()}
        _need_archive(type(audio_manifest) is dict and len(audio_manifest)==4
            and all(type(digest) is str and len(digest)==64 for digest in audio_hashes),
            'Arena audio configuration metadata is malformed')
    except (AttributeError,KeyError,TypeError) as exc:
        raise ArenaSaveRejected('Arena audio configuration metadata is malformed') from exc
    expected_audio_names={f'audio/{digest}.wav' for digest in audio_hashes}
    fixed_entries={'snapshot.json','session.json','definitions.json'}
    _need_archive(segment_names==expected_names
        and manifest['history_segment_count']==len(segment_names)
        and set(audio_names)==expected_audio_names
        and set(raw)-{'manifest.json'}==fixed_entries | set(segment_names) | expected_audio_names,
        'Arena archive history segments are missing, duplicated or unordered')
    audio_assets={digest:raw[f'audio/{digest}.wav'] for digest in audio_hashes}
    try:
        from arena_audio_configuration import validate_configuration_manifest
        validate_configuration_manifest(audio_manifest,audio_assets)
    except (TypeError,ValueError) as exc:
        raise ArenaSaveRejected(f'Arena audio configuration was refused: {exc}') from exc
    snapshot_wire=raw['snapshot.json']
    definitions_wire=raw['definitions.json']
    snapshot_value=parse('snapshot.json')
    expected_field_entries={}
    for descriptor in snapshot_value['history_fields']:
        _need_archive(type(descriptor) is list and len(descriptor)==5
            and type(descriptor[2]) is str and type(descriptor[3]) is str
            and type(descriptor[4]) is int and descriptor[4]>=0,
            'Arena snapshot history field catalog is malformed')
        key=f'{descriptor[2]}.{descriptor[3]}'
        expected_field_entries[key]=expected_field_entries.get(key,0)+descriptor[4]
    _need_archive(history_field_entries==expected_field_entries,
                  'Arena archive history field counts disagree with its snapshot')
    _need_archive(hashlib.sha256(snapshot_wire).hexdigest()==manifest['snapshot_sha256'],
                  'Arena resumable snapshot digest does not match')
    _need_archive(hashlib.sha256(definitions_wire).hexdigest()==manifest['definitions_sha256'],
        'Arena immutable definition digest does not match')
    inventory,archive_metrics=reassemble(snapshot_wire,
        tuple(raw[name] for name in segment_names),snapshot_value=snapshot_value,
        definitions_wire=definitions_wire,
        include_metrics=True)
    sections={row[0]:row[1:] for row in inventory[1][1:]}
    nodes=sections['nodes'][0]
    encounter_rows=[row for row in nodes if row[1]=='encounter.Encounter']
    _need_archive(len(encounter_rows)==1,'Arena archive must contain one Encounter')
    cursor=dict(encounter_rows[0][2]).get('last_processed_boundary')
    _need_archive(type(cursor) is tuple and len(cursor)==2 and cursor[0]=='integer'
        and cursor[1].isdigit() and int(cursor[1])==manifest['snapshot_cursor'],
        'Arena history cursor disagrees with native Encounter state')
    _need_archive(metrics['snapshot_bytes']==len(snapshot_wire)
        and metrics['definitions_bytes']==len(definitions_wire)
        and metrics['history_bytes']==sum(len(raw[name]) for name in segment_names)
        and metrics['snapshot_nodes']==archive_metrics['snapshot_nodes']
        and metrics['definitions_nodes']==archive_metrics['definition_nodes']
        and metrics['history_wire_nodes']==archive_metrics['history_wire_nodes']
        and metrics['aggregate_document_nodes']==archive_metrics['aggregate_document_nodes']
        and metrics['snapshot_depth']==archive_metrics['snapshot_depth']
        and metrics['history_max_depth']==archive_metrics['history_max_depth']
        and metrics['history_owned_nodes']==archive_metrics['history_owned_nodes']
        and metrics['total_inventory_nodes']==len(nodes)
        and metrics['completed_action_roots']==archive_metrics.get('completed_action_roots', 0)
        and metrics['history_segments']==len(segment_names),
        'Arena archive measured content does not match its manifest')
    return {'schema':manifest['save_schema'],'session':session,'decoded_native':inventory,
            'native_wire':None,'manifest':manifest,'audio_assets':audio_assets}


def decode(wire):
    if type(wire) is not bytes or not wire or len(wire)>MAX_BYTES:
        raise ArenaSaveRejected('Arena save is empty or exceeds the file size limit')
    segmented=wire.startswith(b'PK\x03\x04')
    if segmented:
        data=_decode_archive(wire)
    else:
        try:data=json.loads(wire.decode('utf-8'),object_pairs_hook=_pairs,
            parse_constant=lambda _x:(_ for _ in ()).throw(ArenaSaveRejected('non-finite JSON number')))
        except ArenaSaveRejected:raise
        except (UnicodeDecodeError,json.JSONDecodeError,RecursionError) as exc:
            raise ArenaSaveRejected(f'Arena save is not valid UTF-8 JSON: {exc}') from exc
        schema = data.get('schema') if type(data) is dict else None
        if (type(schema) is str and schema.startswith('universe.generated-arena-save/')
                and schema not in (SCHEMA, _NATIVE_SESSION_SCHEMA)):
            raise ArenaSaveRejected(
                f"unsupported legacy Arena save schema {schema}; expected {SCHEMA} or {_NATIVE_SESSION_SCHEMA}")
        expected_fields = (_NATIVE_SESSION_FIELDS if type(data) is dict
                           and data.get('schema') == _NATIVE_SESSION_SCHEMA
                           else _FIELDS)
        if (type(data) is not dict
                or (data.get('schema') == _NATIVE_SESSION_SCHEMA
                    and set(data) != _NATIVE_SESSION_FIELDS)
                or (data.get('schema') != _NATIVE_SESSION_SCHEMA
                    and (set(data) != expected_fields or data.get('schema') != SCHEMA))):
            raise ArenaSaveRejected('unknown Arena save schema or field set')
        payload={key:data[key] for key in data if key!='sha256'}
        if type(data['sha256']) is not str or hashlib.sha256(_canonical(payload)).hexdigest()!=data['sha256']:
            raise ArenaSaveRejected('Arena save digest does not match its contents')
        if _canonical(data)!=wire:raise ArenaSaveRejected('Arena save is not canonical')
    _tree(data['session'])
    native_roots = None
    if segmented:
        native_wire=None
        decoded=data['decoded_native']
    else:
        try:
            if data['schema'] == _NATIVE_SESSION_SCHEMA:
                compressed = base64.b64decode(
                    data['native_state_zlib_base64'], validate=True)
                decoder = zlib.decompressobj()
                native_wire = decoder.decompress(compressed, MAX_NATIVE_STATE_BYTES + 1)
                if (len(native_wire) > MAX_NATIVE_STATE_BYTES or decoder.unconsumed_tail
                        or decoder.unused_data or not decoder.eof):
                    raise ArenaSaveRejected(
                        'compressed native Save exceeds bounds or has trailing data')
                native_wire += decoder.flush()
                if len(native_wire) > MAX_NATIVE_STATE_BYTES:
                    raise ArenaSaveRejected('decompressed native Save exceeds the file size limit')
            else:
                native_wire=base64.b64decode(
                    data['native_state_base64'],validate=True)
        except ArenaSaveRejected:
            raise
        except (TypeError,ValueError,zlib.error) as exc:raise ArenaSaveRejected('embedded native state encoding is invalid') from exc
        if data['schema'] == _NATIVE_SESSION_SCHEMA:
            decoded = None
        else:
            try:decoded=decode_native(native_wire)
            except (TypeError,ValueError) as exc:raise ArenaSaveRejected(f'embedded native Arena state refused: {exc}') from exc
    s=data['session']
    required={'encounter_name','player_name','player_id','opponent_id','starting_experience',
        'root_seed','placement_seed',
        'map','world_premise','display_names','display_name_history',
        'movement_plan_base64','movement_sequence',
        'selected_entity_id','source_beings','ground_objects','ground_loadout_provenance',
        'initial_equipment_provenance','equipment_mode'}
    if not segmented or data['schema'] == SCHEMA:
        required.update(('action_program_editor_state', 'repeat_candidate_state'))
    required.update(('opponent_strategy', 'authored_scenario_id', 'encounter_mode',
                     'arena_strategies', 'attack_dc_events', 'audio_configuration'))
    if type(s) is not dict or set(s) - {'previous_self_positions'} != required:
        raise ArenaSaveRejected('Arena session metadata has unknown or missing fields')
    previous = s.get('previous_self_positions', [])
    import math
    if (type(previous) is not list or len(previous) > 2
            or any(type(row) is not list or len(row) != 3
                or row[0] not in (s['player_id'], s['opponent_id'])
                or type(row[1]) is not int or row[1] < 0
                or type(row[2]) is not list or len(row[2]) != 3
                or any(type(value) is not str for value in row[2])
                for row in previous)):
        raise ArenaSaveRejected('Arena previous self-position evidence is malformed')
    try:
        if (len({row[0] for row in previous}) != len(previous)
                or any(not math.isfinite(float.fromhex(value))
                    for row in previous for value in row[2])):
            raise ValueError()
    except (ValueError, OverflowError) as exc:
        raise ArenaSaveRejected('Arena previous self-position evidence is malformed') from exc
    for key in ('encounter_name','player_name','player_id','opponent_id'):
        if type(s[key]) is not str or not s[key].strip() or len(s[key])>80:
            raise ArenaSaveRejected(f'Arena {key} is malformed')
    if (type(s['starting_experience']) is not int or s['starting_experience']<0
            or type(s['root_seed']) is not int or s['root_seed']<0
            or type(s['placement_seed']) is not int or s['placement_seed']<0
            or type(s['movement_sequence']) is not int or s['movement_sequence']<0):
        raise ArenaSaveRejected('Arena numeric session metadata is malformed')
    if (type(s['map']) is not list or len(s['map'])!=2
            or any(type(v) is not int or v<5 for v in s['map'])):
        raise ArenaSaveRejected('Arena map dimensions are malformed')
    if type(s['display_names']) is not list or any(type(row) is not list or len(row)!=2
            or any(type(v) is not str or not v for v in row) for row in s['display_names']):
        raise ArenaSaveRejected('Arena display-name records are malformed')
    if type(s['display_name_history']) is not list:
        raise ArenaSaveRejected('Arena display-name history is malformed')
    for row in s['display_name_history']:
        if (type(row) is not list or len(row) != 2 or type(row[0]) is not str
                or not row[0] or type(row[1]) is not list):
            raise ArenaSaveRejected('Arena display-name history identity is malformed')
        prior_time = -math.inf
        for entry in row[1]:
            if (type(entry) is not list or len(entry) != 2
                    or type(entry[0]) not in (int, float)
                    or not math.isfinite(entry[0]) or entry[0] < prior_time
                    or (entry[1] is not None and
                        (type(entry[1]) is not str or not entry[1].strip()
                         or len(entry[1]) > 80))):
                raise ArenaSaveRejected('Arena display-name history entry is malformed')
            prior_time = entry[0]
    scenario = s.get('authored_scenario_id')
    expected_source_count = (5 if scenario in (
        'physical-siege-heavy-catapult', 'physical-siege-trebuchet',
        'physical-siege-heavy-catapult-bull-rush') else 2)
    if (type(s['source_beings']) is not list
            or len(s['source_beings']) != expected_source_count):
        raise ArenaSaveRejected('Arena source Being records are malformed')
    for row in s['source_beings']:
        if (type(row) is not list or len(row) != 6
                or type(row[0]) is not str or not row[0]
                or type(row[1]) is not str or not row[1]
                or type(row[2]) is not str or not row[2]
                or type(row[3]) is not str or len(row[3]) != 64
                or any(ch not in '0123456789abcdef' for ch in row[3])
                or type(row[4]) is not dict or type(row[5]) is not dict):
            raise ArenaSaveRejected('Arena source Being Generator context is malformed')
        if (row[4].get('format') != 'universe-observed-npcgen-runtime'
                or row[4].get('schema_version') != 1
                or row[4].get('package') != 'npcgen'
                or type(row[4].get('package_version')) is not str
                or type(row[4].get('rules_sha256')) is not str
                or row[5].get('format') != 'universe-observed-npcgen-invocation'
                or row[5].get('schema_version') != 1
                or row[5].get('source_record_sha256') != row[3]):
            raise ArenaSaveRejected('Arena source Being Generator request or runtime provenance is invalid')
    if type(s['ground_objects']) is not list:
        raise ArenaSaveRejected('Arena ground Object records are malformed')
    if (type(s['ground_loadout_provenance']) is not list
            or type(s['initial_equipment_provenance']) is not list
            or s['equipment_mode'] not in ('equipped','unequipped')):
        raise ArenaSaveRejected('Arena starting equipment provenance is malformed')
    if s['opponent_strategy'] not in ('none', 'attack_only', 'defense_only'):
        raise ArenaSaveRejected('Arena opponent strategy is unsupported')
    if (s['encounter_mode'] not in ('player_vs_arena', 'arena_vs_arena')
            or type(s['arena_strategies']) is not list or len(s['arena_strategies']) != 2
            or any(value not in ('none', 'attack_only', 'defense_only')
                   for value in s['arena_strategies'])):
        raise ArenaSaveRejected('Arena mode or controller strategies are unsupported')
    if s['encounter_mode'] == 'player_vs_arena' and s['arena_strategies'][0] != 'none':
        raise ArenaSaveRejected('Player vs Arena save assigns an Arena controller to the player Being')
    if s['authored_scenario_id'] not in (None, 'ordinary-dagger-draw', 'arena-spot-demo',
            'physical-archery-shortbow', 'physical-archery-light-crossbow',
            'physical-archery-repeating-crossbow',
            'physical-projectile-deflect-demo',
            'physical-pull-object-demo',
            'physical-rope-tug-demo',
            'physical-siege-light-catapult', 'physical-siege-heavy-catapult',
            'physical-siege-trebuchet',
            'physical-siege-heavy-catapult-bull-rush'):
        raise ArenaSaveRejected('Arena authored scenario provenance is unsupported')
    if s['movement_plan_base64'] is not None:
        try:base64.b64decode(s['movement_plan_base64'],validate=True)
        except (TypeError,ValueError) as exc:raise ArenaSaveRejected('movement plan encoding is invalid') from exc
    def validate_action_payload(payload, bindings, label):
        _need_archive(type(payload) is dict,
            f'{label} payload is malformed')
        if 'components' in payload:
            _need_archive(set(payload)=={'components'}
                and type(payload['components']) is list
                and 1<=len(payload['components'])<=4,
                f'{label} components are malformed')
        else:
            _tree(payload)
        component_fields={'kind','handle','action','motion','hand','position','unarmed',
            'two_handed','shield_bash','grip_location_m','size_points','timing_points',
            'value','shield_handle','weapon_handle','launcher_handle','ammunition_handle',
            'crew_handles','aim_mode','aim_position','aim_radius_m','aim_feature_id',
            'body_region','projectile_handle','actor_handle','coup_de_grace','direction',
            'willing','deflect_polar_degrees','deflect_azimuth_degrees',
            'start_offset_seconds','priority_penalty','strategy'}
        for component in payload.get('components', ()):
            _need_archive(type(component) is dict
                and set(component)<=component_fields
                and type(component.get('kind')) is str and bool(component['kind'])
                and type(component.get('start_offset_seconds',0)) is int
                and component.get('start_offset_seconds',0)>=0
                and ('priority_penalty' not in component
                    or type(component['priority_penalty']) is int),
                f'{label} member is malformed')
            strategy=component.get('strategy',{})
            _need_archive(all(type(component[key]) is bool
                              for key in ('unarmed','two_handed','shield_bash') if key in component)
                and all(type(component[key]) is int and component[key]>=0
                        for key in ('size_points','timing_points') if key in component)
                and ('grip_location_m' not in component
                     or type(component['grip_location_m']) in (int, float)),
                f'{label} member selectors are malformed')
            _need_archive(type(strategy) is dict
                and set(strategy)<={'attack','defense','timing','extra_damage'}
                and all(type(value) is int and value>=0 for value in strategy.values()),
                f'{label} Strategy is malformed')
        _need_archive(type(bindings) is list and len(bindings)<=64
            and all(type(row) is list and len(row)==2
                and all(type(value) is str and value for value in row)
                for row in bindings)
            and len({row[0] for row in bindings})==len(bindings)
            and len({row[1] for row in bindings})==len(bindings),
            f'{label} handle bindings are malformed')
        referenced=set()
        def collect_handles(value,key=None):
            if type(value) is dict:
                for child_key,child in value.items():collect_handles(child,child_key)
            elif type(value) is list:
                for child in value:collect_handles(child,key)
            elif (type(key) is str and
                  (key=='handle' or key.endswith('_handle') or key=='crew_handles')
                  and value is not None):
                _need_archive(type(value) is str and bool(value),
                    f'{label} handle reference is malformed')
                referenced.add(value)
        collect_handles(payload)
        _need_archive(referenced=={row[0] for row in bindings},
            f'{label} handles and identity bindings disagree')
        _tree(payload)
    editor_state=s.get('action_program_editor_state')
    if editor_state is not None:
        _need_archive(type(editor_state) is dict
            and set(editor_state)=={'payload','handle_bindings'},
            'Action Program editor state is malformed')
        validate_action_payload(editor_state['payload'], editor_state['handle_bindings'],
            'Action Program editor')
    repeat_state=s.get('repeat_candidate_state')
    if repeat_state is not None:
        _need_archive(type(repeat_state) is dict
            and set(repeat_state)=={'path','payload','action_ids','choice_id','handle_bindings'},
            'Repeat Action candidate state is malformed')
        path=repeat_state['path']; payload=repeat_state['payload']
        action_ids=repeat_state['action_ids']; choice_id=repeat_state['choice_id']
        repeatable_routes={
            '/api/generated/action-program','/api/generated/run','/api/generated/pickup',
            '/api/generated/drop','/api/generated/regrip',
            '/api/generated/ready-weapon','/api/generated/shield-equipment',
            '/api/generated/ready-preparation','/api/generated/delay',
            '/api/generated/spot','/api/generated/search','/api/generated/listen',
            '/api/generated/melee-strike','/api/generated/touch',
            '/api/generated/grappling','/api/generated/feint',
            '/api/generated/object-strike','/api/generated/disarm',
            '/api/generated/break-weapon','/api/generated/break-weapon-unarmed',
            '/api/generated/coup-de-grace','/api/generated/dodge',
            '/api/generated/parry','/api/generated/in-situ-position',
            '/api/generated/block','/api/generated/yield'}
        _need_archive(type(path) is str and path in repeatable_routes,
            'Repeat Action route is malformed')
        _need_archive(type(action_ids) is list and len(action_ids)==1
            and all(type(identity) is str and identity for identity in action_ids),
            'Repeat Action identity is malformed')
        _need_archive(type(choice_id) is str and bool(choice_id),
            'Repeat Action Choice identity is malformed')
        validate_action_payload(payload, repeat_state['handle_bindings'], 'Repeat Action')
    if not segmented and data['schema'] == _NATIVE_SESSION_SCHEMA:
        try:
            from native_persistence import load_save
            native_roots = load_save(native_wire)
            # load_save has already strictly validated and restored the native
            # graph, including its compact authenticated history. Re-capturing
            # that whole live graph into the Arena inventory here expanded the
            # compact history back into the legacy representation and could
            # exceed the Arena inventory's node bound on long Encounters.
            # Arena restoration consumes these exact native roots below; no
            # second detached inventory projection is needed.
            decoded = None
        except (TypeError,ValueError,RuntimeError) as exc:
            raise ArenaSaveRejected(
                f'embedded native Save refused for Arena restoration: {exc}') from exc
    if segmented:
        audio_assets=data['audio_assets']
    else:
        audio_wire=data.get('audio_assets')
        if type(audio_wire) is not dict:
            raise ArenaSaveRejected('Arena audio asset table is missing or malformed')
        audio_assets={}
        total_audio=0
        for digest,encoded in audio_wire.items():
            if type(encoded) is not str:
                raise ArenaSaveRejected('Arena audio asset encoding is malformed')
            try:asset=base64.b64decode(encoded,validate=True)
            except (ValueError,TypeError) as exc:
                raise ArenaSaveRejected('Arena audio asset encoding is invalid') from exc
            total_audio+=len(asset)
            if total_audio>20*1024*1024:
                raise ArenaSaveRejected('Arena audio assets exceed the aggregate 20 MiB limit')
            audio_assets[digest]=asset
        try:
            from arena_audio_configuration import validate_configuration_manifest
            validate_configuration_manifest(s['audio_configuration'],audio_assets)
        except (TypeError,ValueError) as exc:
            raise ArenaSaveRejected(f'Arena audio configuration was refused: {exc}') from exc
    events=s['attack_dc_events']
    if type(events) is not list:
        raise ArenaSaveRejected('Arena Attack DC event history is malformed')
    prior_time=-1
    previous_value=15
    for index,event in enumerate(events,1):
        if (type(event) is not dict or set(event)!={'sequence','time_seconds','previous_value','value'}
                or event['sequence']!=index or type(event['sequence']) is not int
                or type(event['time_seconds']) is not int or event['time_seconds']<prior_time
                or type(event['previous_value']) is not int or event['previous_value']!=previous_value
                or type(event['value']) is not int or not 0<=event['value']<=30):
            raise ArenaSaveRejected('Arena Attack DC event history is invalid or unordered')
        prior_time=event['time_seconds']
        previous_value=event['value']
    result={'native_wire':native_wire,'decoded_native':decoded,'session':s,
            'audio_assets':audio_assets}
    if native_roots is not None:
        result['native_roots'] = native_roots
    if segmented:result['manifest']=data['manifest']
    return result
