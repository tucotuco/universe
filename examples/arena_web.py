"""Loopback-only presentation adapter for the bounded native Encounter Arena."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
from activities import RunAction, SpotAction
from action_choice import ChoiceRejected
from arena_history_prefix import capture_arena_history_prefix
from arena_state_candidate import capture_arena_post_spot_state
from arena_local_checkpoint import (
    ArenaLocalCheckpointRejected,
    encode_local_bundle,
    write_local_bundle,
)
from arena_s7_checkpoint import capture_s7_candidate
from examples.npc_encounter_arena import build_unstarted_arena
from arena_state_activation import _compose_committed_inspection
from arena_browser_session import ArenaBrowserRequestError, GeneratedArenaSession
class ArenaRequestError(ValueError):
    """Request is outside the allowlisted Arena operations."""
class ArenaSession:
    """One in-memory native transactional Arena; Universe remains authoritative."""
    def __init__(self, *, die_roll=20, save_path=None, active=None):
        self.active = active
        self.save_path = save_path
        self._saved = False
        if active is None:
            self.scenario = build_unstarted_arena(die_roll=die_roll)
            self.encounter = self.scenario["encounter"]
            self.world = self.encounter.universe
            self.ari, self.bex = self.scenario["candidate_bindings"]
            self.rng = self.scenario["rng"]
        else:
            self.scenario = None
            self.encounter = active.encounter
            self.world = active.world
            self.rng = active.rng
            bindings = {row.native_being_id: row for row in active.imported_history.npc_bindings}
            self.ari = bindings["arena/being/ari"]
            self.bex = bindings["arena/being/bex"]
            self._base_bundle_wire = active.bundle_wire
        if active is None:
            self._base_bundle_wire = None
        self.die_roll = die_roll
        self._rng_initial = self.rng.state
        self._spot = None
        self._choice = None
        self._run = None
        self._run_choice = None
        self._lock = RLock()
    def _inspection(self):
        if self.encounter.time < 1 or (self.active is not None
                and self.encounter.time == self.active.start_boundary):
            return None
        return self.encounter.inspect_committed(int(self.encounter.time))
    def _position(self, being_id, inspection):
        position = (inspection.target(being_id).position if inspection is not None
                    else self.world.get_object_by_id(being_id).get_position())
        if position is None:
            return None
        x, y, _ = position.as_tuple()
        return {"x": x, "y": y}
    def gm_view(self):
        """Omniscient developer projection from native state and committed inspection."""
        with self._lock:
            inspection = self._inspection()
            participants = []
            for binding in (self.ari, self.bex):
                participants.append({
                    "name": binding.display_name,
                    "id": binding.native_being_id,
                    "position": self._position(binding.native_being_id, inspection),
                    "hit_points": self.world.get_object_by_id(binding.native_being_id).get_hit_points(),
                    "run_experience": self.world.get_object_by_id(binding.native_being_id).skill_experience.get("run", 0),
                    "aware_of": list(self.encounter.aware_beings(binding.native_being_id)),
                    "native_definition": binding.native_definition_name,
                    "source_sha256": binding.source_sha256,
                })
            choice = self.encounter.get_choice(self._run_choice.id) if self._run_choice is not None else (
                self.encounter.get_choice(self._choice.id) if self._choice is not None else None)
            committed_action = None
            if inspection is not None:
                action_id = (self._run.id if self._run is not None
                            else self._spot.id if self._spot is not None else None)
                if action_id is not None and action_id in inspection.actions:
                    result = inspection.action(action_id)
                    facts = dict(result.facts.metadata)
                    committed_action = {
                        "id": action_id, "boundary": result.resolved_boundary,
                        "actor_id": result.declaration.actor_id,
                        "target_id": result.declaration.target_id,
                        "choice_id": result.lifecycle.choice_id,
                        "outcome": result.facts.outcome, "roll": facts.get("roll"),
                        "effective_dc": facts.get("effective_dc"),
                        "metadata": facts,
                        "effect_ids": [str(effect.identity) for effect in result.effects],
                        "practice": [{
                            "being_id": row.being_id, "skill": row.skill_name,
                            "experience": row.experience, "time": row.time,
                            "causal_action_ids": [item.action_id for item in row.exercises],
                        } for row in inspection.target(self.ari.native_being_id).practice_history],
                    }
            if self.active is not None:
                payload = self.active.imported_prefix.payload()
                timeline = [{
                    "boundary": row["boundary"], "start": float.fromhex(row["start_time"]),
                    "action_ids": list(row["action_ids"]),
                    "provenance": "imported/host-accepted claim; original receipt authenticity not established",
                } for row in payload["boundaries"]]
                if self.active.start_boundary == 7:
                    claim = self.active.imported_run_claim
                    timeline.append({
                        "boundary": 7, "start": 6.0,
                        "action_ids": [claim["action"]["action_id"]],
                        "provenance": "imported/host-accepted claim; original receipt authenticity not established",
                    })
                if inspection is not None and self.active.start_boundary == 6:
                    composed = _compose_committed_inspection(self.active)
                    timeline = [{
                        "boundary": row.boundary, "start": row.start,
                        "action_ids": list(row.action_ids), "provenance": row.provenance,
                    } for row in composed.timeline]
                elif inspection is not None:
                    timeline.extend({
                        "boundary": row.boundary, "start": row.start,
                        "action_ids": list(row.action_ids),
                        "provenance": "native/publisher-issued in this process",
                    } for row in inspection.timeline)
            else:
                timeline = [] if inspection is None else [
                    {"boundary": row.boundary, "start": row.start,
                     "action_ids": list(row.action_ids),
                     "provenance": "native/publisher-issued in this process"}
                    for row in inspection.timeline]
            imported_action = None
            if self.active is not None:
                spot = self.active.imported_history.spot
                imported_action = {
                    "id": spot.action_id, "boundary": spot.resolved_boundary,
                    "outcome": spot.outcome,
                    "provenance": "imported/host-accepted claim; original receipt authenticity not established",
                }
            return {
                "audience": "GM/developer omniscient Reality view; local operator tool, not an auth boundary",
                "time": self.encounter.time, "encounter_id": self.encounter.id,
                "participants": participants,
                "choice": None if choice is None else {
                    "id": choice.id, "state": choice.state,
                    "action_ids": list(choice.action_ids), "first_start": choice.first_start},
                "spot": committed_action, "committed_timeline": timeline,
                "historical_spot_claim": imported_action,
                "historical_run_claim": (None if self.active is None or self.active.imported_run_claim is None
                    else {"id": self.active.imported_run_claim["action"]["action_id"],
                          "boundary": 7,
                          "provenance": "imported/host-accepted claim; original receipt authenticity not established"}),
                "history_mode": "trusted-local continuation" if self.active is not None else "native live Arena",
                "checkpoint_boundary": None if self.active is None else self.active.start_boundary,
                "imported_history_trust": None if self.active is None else self.active.imported_history.trust,
                "run_choice": None if self._run_choice is None else {
                    "id": self._run_choice.id, "state": self._run_choice.state,
                    "action_ids": list(self._run_choice.action_ids),
                },
                "save_available": (self.save_path is not None and not self._saved
                    and ((self.active is None and self.encounter.time == 6
                          and committed_action is not None and committed_action["outcome"] == "success")
                         or (self.active is not None and self.active.start_boundary == 6
                             and self.encounter.time == 7 and committed_action is not None
                             and committed_action["id"] == "npc-arena/action/run-ari-boundary-7"
                             and committed_action["outcome"] == "success"))),
                "save_bundle_kind": ("S7" if self.active is not None and self.active.start_boundary == 6
                                     else "S6"),
                "saved": self._saved,
                "native_receipt_boundaries": [row.boundary for row in self.encounter.__dict__.get("_atomic_interval_history", ())],
                "native_inspection_boundaries": [] if inspection is None else [row.boundary for row in inspection.timeline],
                "rng_unchanged": self.rng.state == self._rng_initial,
            }
    def observer_view(self, observer_id):
        """Observer-specific Awareness only: no position or direct Reality lookup."""
        with self._lock:
            bindings = {self.ari.native_being_id: self.ari,
                        self.bex.native_being_id: self.bex}
            if observer_id not in bindings:
                raise ArenaRequestError("unknown observer")
            known = self.encounter.aware_beings(observer_id)
            return {
                "audience": "observer-scoped Awareness projection; not a Reality or location view",
                "observer": bindings[observer_id].display_name,
                "time": self.encounter.time,
                "aware_participants": [bindings[item].display_name for item in known if item in bindings],
            }
    def submit_spot(self):
        """Use native proposal, validation, and whole-choice acceptance."""
        with self._lock:
            if self.encounter.time != 0 or self.encounter.last_processed_boundary != 0:
                raise ArenaRequestError("Spot must be submitted before the first Encounter step")
            if self._choice is not None:
                raise ArenaRequestError("the Arena Spot Choice was already submitted")
            action = SpotAction(
                self.world, self.ari.native_being_id, self.bex.native_being_id,
                start_time=0, duration=6, die_roll=self.die_roll,
                id="npc-arena/action/spot-ari-bex")
            # The native convenience adapter performs the same complete-set
            # validation and produces the closed ChoiceBook state required by
            # the existing B2 capture contract.
            choice = self.encounter.schedule_choice((action,))
            self._spot, self._choice = action, choice
            return {"choice_id": choice.id, "state": choice.state,
                    "action_ids": list(choice.action_ids)}
    def advance_one_second(self):
        with self._lock:
            limit = (6 if self.active is None else self.active.start_boundary + 1)
            if self.encounter.time >= limit:
                raise ArenaRequestError(f"this bounded Arena ends at boundary {limit}")
            if self.active is not None and self.encounter.time == self.active.start_boundary and self._run_choice is None:
                raise ArenaRequestError(f"submit the one allowlisted Run Choice before advancing boundary {limit}")
            before = self.encounter.time
            if self.active is not None:
                self.encounter.step(1, velocities={
                    self.ari.native_being_id: (1, 0, 0),
                    self.bex.native_being_id: (0, 0, 0),
                })
            else:
                self.encounter.step(1)
            if self.encounter.time != before + 1:
                raise RuntimeError("native Encounter did not advance exactly one second")
            return self.gm_view()
    def save_supported_state(self):
        """Save only a successfully committed, quiescent native boundary 6."""
        with self._lock:
            if self.save_path is None or self.active is not None:
                raise ArenaRequestError("this Arena process has no configured initial-state save destination")
            if self._saved:
                raise ArenaRequestError("this Arena boundary-6 state was already saved")
            if self.encounter.time != 6 or self.encounter.last_processed_boundary != 6:
                raise ArenaRequestError("save requires the committed boundary-6 state")
            if (self.encounter.pending_action_list or self.encounter.__dict__.get("_dispatching")
                    or self.encounter.__dict__.get("_advancing") or self.encounter.__dict__.get("_running")):
                raise ArenaRequestError("save requires quiescent Action scheduling")
            inspection = self.encounter.inspect_committed(6)
            spot = inspection.action("npc-arena/action/spot-ari-bex")
            if spot.facts.outcome != "success" or spot.resolved_boundary != 6:
                raise ArenaRequestError("only the successful boundary-6 Spot case is saveable")
            if self._choice is None or self.encounter.get_choice(self._choice.id).state != "finished":
                raise ArenaRequestError("native Spot Choice is not finished at boundary 6")
            summary = dict(self.scenario)
            prefix = capture_arena_history_prefix(summary)
            candidate = capture_arena_post_spot_state(summary, prefix)
            wire = encode_local_bundle(prefix, candidate)
            try:
                destination = write_local_bundle(
                    self.save_path, wire,
                    repository_root=Path(__file__).resolve().parents[1])
            except ArenaLocalCheckpointRejected as exc:
                raise ArenaRequestError(str(exc)) from exc
            self._saved = True
            return {
                "saved": True,
                "path": str(destination),
                "bundle_schema": "universe.arena.operator-bundle/1",
                "history_prefix_sha256": prefix.content_sha256,
                "state_candidate_sha256": candidate.content_sha256,
                "historical_trust": "untrusted data until separately host-admitted",
            }
    def save_s7_state(self):
        """Save the native boundary-7 claim as a separate non-overwriting S7 file."""
        with self._lock:
            if (self.save_path is None or self.active is None or self.active.start_boundary != 6
                    or self._base_bundle_wire is None):
                raise ArenaRequestError("S7 save requires the approved S6 continuation process")
            if self._saved:
                raise ArenaRequestError("this process already saved its supported continuation state")
            if self.encounter.time != 7 or self.encounter.last_processed_boundary != 7:
                raise ArenaRequestError("S7 save requires committed boundary 7")
            if self._run_choice is None or self.encounter.get_choice(self._run_choice.id).state != "finished":
                raise ArenaRequestError("boundary-7 Run Choice is not finished")
            candidate = capture_s7_candidate(self._base_bundle_wire, self.active)
            try:
                destination = write_local_bundle(
                    self.save_path, candidate.to_bytes(),
                    repository_root=Path(__file__).resolve().parents[1])
            except ArenaLocalCheckpointRejected as exc:
                raise ArenaRequestError(str(exc)) from exc
            self._saved = True
            return {"saved": True, "path": str(destination),
                    "bundle_schema": "universe.arena.local-s7-claim/1",
                    "content_sha256": candidate.content_sha256,
                    "historical_trust": "boundaries 1-7 remain host-accepted claims; no historical receipt authority carried"}
    def submit_run(self):
        """Accept the one fixed native Ari +X Run at the imported time-6 fence."""
        with self._lock:
            if self.active is None or self.encounter.time != self.active.start_boundary:
                raise ArenaRequestError("the supported Run Choice is available only at an approved checkpoint boundary")
            if self._run_choice is not None:
                raise ArenaRequestError("the boundary-7 Run Choice was already submitted")
            action = RunAction(
                self.world, self.ari.native_being_id, self.active.start_boundary, 1, 0.5,
                experience=4, id=f"npc-arena/action/run-ari-boundary-{self.active.start_boundary + 1}")
            self._run_choice = self.encounter.schedule_choice((action,))
            self._run = action
            return {"choice_id": self._run_choice.id, "state": self._run_choice.state,
                    "action_ids": list(self._run_choice.action_ids),
                    "provenance": "new operator-submitted native Choice; boundary 7 not yet committed"}
_PAGE = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Universe Encounter Arena</title><style>
body{font:16px system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem;color:#202533}.tag{background:#f1e8d3;padding:.65rem;border-left:4px solid #a87520}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:1rem}section{border:1px solid #ccd2da;border-radius:8px;padding:1rem}button{padding:.6rem 1rem;margin:.4rem .4rem .4rem 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f6f7f8;padding:.8rem}svg{width:100%;height:230px;background:#f5f8fb;border:1px solid #d3dae2}
</style><h1>Universe Encounter Arena</h1><p class="tag"><b>Local GM/developer tool.</b> The GM panel is omniscient Reality inspection. Ari and Bex panels are separate observer Awareness projections. This localhost page is not an authentication boundary.</p>
<section><h2>GM / developer Reality view</h2><p id="clock"></p><p id="trust"></p><svg viewBox="0 0 520 220" role="img" aria-label="Cartesian Arena map"><line x1="30" y1="180" x2="500" y2="180" stroke="#667"/><line x1="30" y1="20" x2="30" y2="180" stroke="#667"/><g id="markers"></g></svg><pre id="participants"></pre><p id="instructions">Supported operation: Ari Spots Bex (GM-directed target; fixed scenario roll). Submit before stepping, then advance one second per click. The six-second Action commits at boundary 6.</p><button id="spot">Submit Ari → Bex Spot Choice</button><button id="save" hidden>Save supported Arena state</button><button id="run" hidden>Submit Ari Run +X Choice</button><button id="advance">Advance one second</button><p id="message" role="status"></p><h3>Choice and committed result</h3><pre id="choice"></pre><h3>Boundary history and provenance</h3><pre id="timeline"></pre></section>
<div class="grid"><section><h2>Ari observer projection</h2><pre id="ari"></pre></section><section><h2>Bex observer projection</h2><pre id="bex"></pre></section></div>
<script>
async function req(path,method='GET',body){const o={method,headers:{}};if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}const r=await fetch(path,o),d=await r.json();if(!r.ok)throw Error(d.error||('HTTP '+r.status));return d}
function show(id,v){document.getElementById(id).textContent=JSON.stringify(v,null,2)}
function draw(rows){const g=document.getElementById('markers');while(g.firstChild)g.removeChild(g.firstChild);for(const p of rows){const c=document.createElementNS('http://www.w3.org/2000/svg','circle');c.setAttribute('cx',String(50+Number(p.position.x)*100));c.setAttribute('cy',String(170-Number(p.position.y)*100));c.setAttribute('r','8');c.setAttribute('fill',p.name==='Ari'?'#316ab0':'#bd573d');g.appendChild(c);const t=document.createElementNS('http://www.w3.org/2000/svg','text');t.setAttribute('x',String(62+Number(p.position.x)*100));t.setAttribute('y',String(174-Number(p.position.y)*100));t.textContent=p.name;g.appendChild(t)}}
async function refresh(){const g=await req('/api/gm');document.getElementById('clock').textContent='Encounter time: '+g.time+' s';document.getElementById('trust').textContent=g.imported_history_trust||'';draw(g.participants);show('participants',g.participants);show('choice',{native_choice:g.choice,run_choice:g.run_choice,imported_spot_claim:g.historical_spot_claim,imported_run_claim:g.historical_run_claim,committed_action:g.spot});show('timeline',g.committed_timeline);show('ari',await req('/api/observer/ari'));show('bex',await req('/api/observer/bex'));document.getElementById('spot').hidden=g.history_mode!=='native live Arena';document.getElementById('spot').disabled=!!g.choice||g.time!==0;document.getElementById('save').hidden=!g.save_available&&!g.saved;document.getElementById('save').disabled=!g.save_available;document.getElementById('save').textContent=g.save_bundle_kind==='S7'?'Save boundary-7 continuation as S7':'Save supported Arena state as S6';document.getElementById('run').hidden=g.history_mode!=='trusted-local continuation';document.getElementById('run').disabled=g.time!==g.checkpoint_boundary||!!g.run_choice;document.getElementById('advance').disabled=(g.history_mode==='native live Arena'?g.time>=6:g.time>=g.checkpoint_boundary+1)||(g.history_mode==='trusted-local continuation'&&g.time===g.checkpoint_boundary&&!g.run_choice);document.getElementById('instructions').textContent=g.history_mode==='native live Arena'?'Ari Spots Bex; advance through boundary 6, then save S6.':(g.checkpoint_boundary===6?'S6 is host-accepted local initial state. Submit Ari Run +X, commit boundary 7, then save S7 to a second file.':'S7 boundaries 1–7 are imported claims. Submit one native Ari Run +X and commit boundary 8.')}
document.getElementById('spot').onclick=async()=>{try{await req('/api/spot','POST',{operation:'ari_spots_bex'});document.getElementById('message').textContent='Choice accepted by native Encounter ChoiceBook.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
document.getElementById('advance').onclick=async()=>{try{await req('/api/advance','POST',{seconds:1});document.getElementById('message').textContent='Advanced one native Encounter second.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};refresh().catch(e=>document.getElementById('message').textContent=e.message);
document.getElementById('save').onclick=async()=>{try{const r=await req('/api/save','POST',{});document.getElementById('message').textContent='Saved '+r.bundle_schema+'; imported history remains a host-accepted claim and requires separate approval.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
document.getElementById('run').onclick=async()=>{try{await req('/api/run','POST',{operation:'ari_run_plus_x'});document.getElementById('message').textContent='Native Run Choice accepted. Advance one second to publish boundary 7.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
</script></html>'''
_GENERATED_PAGE = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Universe Arena</title><meta name="arena-ui-generation" content="011"><style>
body{font:16px system-ui,sans-serif;max-width:1050px;margin:2rem auto;padding:0 1rem;color:#202533}.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem;padding:.65rem;background:#eef2f6;border-radius:8px}.toolbar p{flex:1 1 100%;margin:.2rem 0}.encounter-heading{display:flex;align-items:center;justify-content:space-between;gap:1rem}.encounter-heading h2{margin:.4rem 0}.encounter-heading button{white-space:nowrap}section{border:1px solid #ccd2da;border-radius:8px;padding:1rem;margin:1rem 0}.sheet-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:.5rem 1rem}.sheet-group{border-top:1px solid #d5dce5;padding-top:.5rem}.sheet-group h3{margin:.5rem 0}.sheet-field{margin:.3rem 0}.sheet-item{display:block;margin:.35rem 0}.row{display:flex;flex-wrap:wrap;gap:1rem;align-items:end}label{display:grid;gap:.3rem}input{font:inherit;padding:.45rem;width:12rem}button{font:inherit;padding:.55rem .9rem}button:disabled{opacity:.5}canvas{width:100%;height:min(65vh,520px);background:#f5f8fb;border:1px solid #d3dae2}.category-icon{vertical-align:middle;flex:none;margin-right:.35rem}.hex-contents{list-style:none;padding:0}.hex-contents li{margin:.3rem 0}.hex-contents button,#entities button{display:flex;align-items:center;gap:.2rem;text-align:left}.status{padding:.7rem;background:#f1e8d3;border-left:4px solid #a87520}#error{color:#9a241e;min-height:1.3em}dialog{width:min(680px,92vw);max-height:82vh;overflow:auto;border:1px solid #9ba8b8;border-radius:10px;padding:1rem 1.25rem;color:#202533}dialog::backdrop{background:#15223588}dialog[open]{box-shadow:0 12px 40px #15223555}.dialog-heading{display:flex;justify-content:space-between;align-items:center;gap:1rem}.dialog-heading h2{margin:.3rem 0}.action-selector{margin-top:1rem;border-top:1px solid #d5dce5;padding-top:.75rem}.action-selector>summary{cursor:pointer;font-size:1.1rem;font-weight:650}.action-legend,.action-reason{font-size:.9rem;color:#505c6b}.action-filter{display:flex;align-items:center;gap:.45rem;margin:.4rem 0}.action-filter input{width:auto;margin:0}.action-count{margin:.35rem 0;font-weight:600}.action-list{max-height:32vh;overflow:auto;border:1px solid #d5dce5;border-radius:6px;padding:.4rem .7rem}.action-list h4{margin:.6rem 0 .2rem}.action-row{display:grid;grid-template-columns:minmax(7rem,10rem) 8rem minmax(12rem,1fr);gap:.4rem .7rem;align-items:start;padding:.3rem 0;border-top:1px solid #edf0f4}.action-row[hidden],.action-list h4[hidden]{display:none}.action-row button{padding:.25rem .45rem;text-align:left}.action-status{font-size:.85rem;font-weight:650;text-transform:capitalize}.action-status.available{color:#176438}.action-status.unavailable{color:#805812}.action-status.not_implemented{color:#66717f}.action-target{grid-column:2/4;font-size:.85rem;color:#34445a}@media(max-width:650px){.action-row{grid-template-columns:1fr 1fr}.action-reason{grid-column:1/-1}.action-target{grid-column:1/-1}}
</style><h1>Universe Arena</h1><p class="status">Local generated Arena. The checked-in starter profile places ordinary combat Objects on distinct ground hexes. No Encounter starts until Generate Encounter succeeds.</p>
<div id="toolbar" class="toolbar"><button id="saveFile" disabled>Save Encounter</button><button id="loadFile">Load Encounter</button><button id="startEncounter" hidden>Start Encounter (Run)</button><button id="newEncounter" hidden>New Encounter</button><input id="saveFileInput" type="file" accept=".uarena,.zip,application/zip,.json,application/json" hidden><p id="error" role="alert" aria-live="polite"></p></div>
<section id="generateSection"><h2>Generate Encounter</h2><div class="row"><label>Starting XP<input id="xp" type="text" inputmode="numeric" autocomplete="off" value="1000"></label><label>Width (hex columns)<input id="width" type="text" inputmode="numeric" autocomplete="off" value="5"></label><label>Height (hex rows)<input id="height" type="text" inputmode="numeric" autocomplete="off" value="5"></label><label>Reproducible root seed<input id="rootSeed" type="text" inputmode="numeric" autocomplete="off" placeholder="random"></label><label>Player size category<select id="playerSize"><option value="">Unspecified</option><option>diminutive</option><option>tiny</option><option>small</option><option>medium</option><option>large</option><option>huge</option><option>gargantuan</option><option>colossal</option></select></label><label>Opponent size category<select id="opponentSize"><option value="">Unspecified</option><option>diminutive</option><option>tiny</option><option>small</option><option>medium</option><option>large</option><option>huge</option><option>gargantuan</option><option>colossal</option></select></label><label>Ground-loadout profile<select id="groundProfile"></select></label><label>Upload local JSON profile<input id="groundProfileFile" type="file" accept=".json,application/json"></label><label id="scenarioControl" hidden>Playable scenario<select id="playableScenario"><option value="">Ordinary NPC generation</option><option value="ordinary-dagger-draw" hidden>Ordinary Dagger Draw · authored carried Dagger</option><option value="arena-spot-demo">Discovery exercise · authored opaque screen</option><option value="physical-archery-shortbow">Physical archery · held Shortbow and six war arrows</option><option value="physical-archery-light-crossbow">Physical archery · held Light crossbow and six bolts</option><option value="physical-archery-repeating-crossbow">Physical archery · loaded repeating crossbow with reload reserve</option><option value="physical-projectile-deflect-demo">Physical projectile · readied Deflect vs native Throw</option></select></label><label>Starting Being equipment<select id="equipmentMode"><option value="equipped">Class-appropriate equipped protagonists</option><option value="unequipped">Unequipped protagonists</option></select></label><label>Encounter mode<select id="encounterMode"><option value="player_vs_arena">Player vs Arena</option><option value="arena_vs_arena">Arena vs Arena (spectator)</option></select></label><label id="opponentStrategyLabel">Arena opponent strategy<select id="opponentStrategy"><option value="attack_only">Attack only (native Dagger)</option><option value="defense_only">Defense only (native Dodge)</option><option value="none">No autonomous opponent strategy</option></select></label><label id="strategyALabel" hidden>Arena strategy — Being A<select id="strategyA"><option value="attack_only">Attack only (native Dagger)</option><option value="defense_only">Defense only (native Dodge)</option></select></label><label id="strategyBLabel" hidden>Arena strategy — Being B<select id="strategyB"><option value="defense_only">Defense only (native Dodge)</option><option value="attack_only">Attack only (native Dagger)</option></select></label><button id="generate" disabled>Generate Encounter</button></div><p id="profilePreview" aria-live="polite">Choose a ground profile. It is independent of starting Being equipment.</p><p id="scenarioProvenance" hidden>Opt-in scenario facts are authored before Encounter publication. Dagger Draw authors a player-owned worn sheath and free right hand. The Discovery exercise authors an opaque screen, explicit target geometry, Search access, and audibility solely for this fixture; it does not imply generated Being anatomy or acoustic propagation.</p><p>Size categories are optional, user-authored encounter facts used only where an adopted rule needs size; no category is inferred from race, height, weight, or geometry. The root seed reproduces the generated characters and their starting state. Ground Objects and starting equipment remain separate.</p><p>The profile controls ground Objects only. Starting equipment is created separately as owned native Objects. Ground Objects never grant possession or equipment benefits. The all-swords and seeded weapon-group profiles require enough distinct map cells.</p></section>
<div id="disarmLanding" hidden><label>Disarm landing hex<select id="disarmLandingCell"></select></label><button id="chooseDisarmLanding" type="button">Release Weapon</button></div><section id="encounterSection" hidden><div class="encounter-heading"><h2 id="encounterTitle">Encounter</h2><button id="autoAdvance" hidden>Run up to 10 seconds</button><button id="spectatorPause" hidden>Pause run</button><button id="advance" disabled>Advance 1 second</button><button id="pauseAction" disabled>Pause current Action</button><button id="resumeAction" disabled>Resume paused Action</button></div><div class="row"><p id="clock">Time: —</p><label>Encounter display name<input id="encounterName" maxlength="40" disabled></label><button id="saveEncounterName" disabled>Apply name</button><label>Your Being name<input id="playerName" maxlength="40" disabled></label><button id="savePlayerName" disabled>Apply name</button></div><canvas id="map" tabindex="0" aria-label="Initial one-yard hex map"></canvas><p id="mapCaption">Each regular flat-top hex measures one yard (0.9144 m) between opposite sides. Columns increase east; rows increase north in the odd-column offset layout. Click a hex background to inspect its observer-perceptible Beings and Objects; use Move to this hex in that panel to plan movement. Click a Being marker to open its inspector, or an Object marker to inspect and act on it. While a plan is active, changing either option updates that destination immediately; Advance waits for those updates. The accepted plan and selected options are shown separately. Pick up is enabled only in the target hex. Close any open dialog to return to the map. Native rules determine actual movement distance.</p><div class="row"><label>Selected movement rate<select id="rate" disabled><option value="walk">Walk</option><option value="hustle">Hustle</option><option value="jog">Jog</option><option value="run">Run</option><option value="sprint">Sprint</option></select></label><label>Selected facing policy<select id="facingPolicy" disabled><option value="turn">Turn and move</option><option value="maintain">Maintain facing</option></select></label><button id="stop" disabled>Stop movement</button></div><p id="player"></p><p id="movementStatus"></p><button id="spot" disabled>Spot unavailable</button><button id="search" disabled>Search unavailable</button><button id="listen" disabled>Listen unavailable</button><p id="spotReason"></p><p id="actionResult">Inspect a hex, choose an Action, or select a movement plan; the first movement selection starts the native Encounter.</p><p id="spectatorStatus" aria-live="polite"></p></section><section id="visibleEntitiesSection" hidden><h2 id="entitiesHeading">Current and last-known evidence</h2><div id="entities"></div></section><section id="observationHistorySection" hidden><h2>My Being’s observation history</h2><p>Past samples from this Being’s own native observation ledger, including when evidence became last-known.</p><ol id="observationHistory"></ol></section><dialog id="entityDialog" aria-labelledby="dialogTitle"><div class="dialog-heading"><h2 id="dialogTitle">Entity details</h2><button id="dialogClose" type="button">Close</button></div><p class="dialog-map-hint">Close this dialog to return to the map and movement controls.</p><div id="dialogBody"></div></dialog>
<script>
const $=id=>document.getElementById(id), fields=[$('xp'),$('width'),$('height')];
const traceEnabled=__ARENA_TRACE_ENABLED__;let clientSequence=0;
function traceUI(event,detail={}){if(!traceEnabled)return null;const seq=++clientSequence;const body={seq,event,...detail};fetch('/api/generated/trace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{});return seq}
window.addEventListener('error',()=>traceUI('page_script_error'));
function exactInteger(s,min){if(!/^[0-9]+$/.test(s))return false;const n=s.replace(/^0+(?=.)/,'');const m=String(min);return n.length>m.length||(n.length===m.length&&n>=m)}
function validate(){ $('generate').disabled=!(exactInteger($('xp').value,0)&&exactInteger($('width').value,5)&&exactInteger($('height').value,5)); }
fields.forEach(x=>x.addEventListener('input',validate)); validate();
async function refreshGroundProfiles(selected){const data=await req('/api/generated/profiles');const select=$('groundProfile');select.replaceChildren();for(const profile of data.profiles){const option=document.createElement('option');option.value=profile.profile_id;option.textContent=`${profile.title} · ${profile.count_per_encounter} ground Objects`;select.appendChild(option)}select.value=selected||data.selected_profile_id||'none';const profile=data.profiles.find(row=>row.profile_id===select.value);$('profilePreview').textContent=profile?`Preview: ${profile.count_per_encounter} ground Objects · ${JSON.stringify(profile.type_counts)}${profile.groups&&profile.groups.length?` · weapon groups: ${profile.groups.join(', ')}`:''}`:'No profile selected.'}
$('groundProfile').addEventListener('change',async()=>{try{const data=await req('/api/generated/profile',{profile_id:$('groundProfile').value});await refreshGroundProfiles(data.selected_profile_id)}catch(error){$('error').textContent=error.message;await refreshGroundProfiles()}});
$('groundProfileFile').addEventListener('change',async event=>{const file=event.target.files&&event.target.files[0];event.target.value='';if(!file)return;try{const response=await fetch('/api/generated/profile-upload',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});const data=await response.json();if(!response.ok)throw Error(data.error||('HTTP '+response.status));await refreshGroundProfiles(data.selected_profile_id);$('error').textContent=`Profile uploaded and validated: ${data.preview.count_per_encounter} ground Objects.`}catch(error){$('error').textContent=`Profile upload refused: ${error.message}`}});
refreshGroundProfiles().catch(error=>{$('profilePreview').textContent=error.message});
async function req(path,body,sequence=null){const headers=body===undefined?{}:{'Content-Type':'application/json'};if(sequence!==null)headers['X-Arena-Client-Seq']=String(sequence);const r=await fetch(path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body)});const d=await r.json();if(!r.ok){const error=Error(d.error||('HTTP '+r.status));if(d.movement_refusal)error.movementRefusal=d.movement_refusal;throw error}return d}
function draw(s){const c=$('map'),ctx=c.getContext('2d'),dpr=Math.min(window.devicePixelRatio||1,2),w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,Math.round(w*dpr));c.height=Math.max(1,Math.round(h*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);if(s.state!=='active')return;const m=s.map,mw=m.width_cells,mh=m.height_cells,pad=12,minX=0,maxX=m.origin_offset_meters[0]+(mw-1)*m.column_step_meters+m.hex_vertex_offsets_meters[0][0],minY=0,maxY=mh*m.row_step_meters+(mw>1?m.odd_column_offset_meters:0),sx=(w-2*pad)/(maxX-minX),sy=(h-2*pad)/(maxY-minY),scale=Math.min(sx,sy),ox=(w-(maxX-minX)*scale)/2,oy=(h-(maxY-minY)*scale)/2,toX=x=>ox+(x-minX)*scale,toY=y=>h-oy-(y-minY)*scale;let columns=m.column_row_ranges;if(columns===null){columns=[];for(let col=0;col<mw;col++)columns.push([col,[[0,mh-1]]]);}ctx.strokeStyle='#d5dce5';ctx.lineWidth=1;ctx.beginPath();for(const [col,ranges] of columns){for(const [first,last] of ranges){for(let row=first;row<=last;row++){const cx=m.origin_offset_meters[0]+col*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(col%2)*m.odd_column_offset_meters;for(let i=0;i<6;i++){const a=m.hex_vertex_offsets_meters[i],b=m.hex_vertex_offsets_meters[(i+1)%6];if(i===0)ctx.moveTo(toX(cx+a[0]),toY(cy+a[1]));ctx.lineTo(toX(cx+b[0]),toY(cy+b[1]));}ctx.closePath();}}}ctx.stroke();const p=s.player.position_meters,px=toX(p.x),py=toY(p.y);ctx.beginPath();ctx.arc(px,py,Math.max(7,Math.min(13,scale*.22)),0,Math.PI*2);ctx.fillStyle='#316ab0';ctx.fill();ctx.fillStyle='white';ctx.font='bold 12px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText((s.player.name.trim()[0]||'P').toUpperCase(),px,py);const a=s.player.hex_facing*Math.PI/6;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(px+Math.cos(a)*22,py-Math.sin(a)*22);ctx.strokeStyle='#173b67';ctx.lineWidth=3;ctx.stroke();}
let mapView=null;
function drawFamilyMarker(ctx,family,x,y){ctx.save();ctx.translate(x,y);ctx.lineWidth=2;ctx.strokeStyle="#fff";ctx.fillStyle=family==="being"?"#9a3d55":family==="shield"?"#375f9d":"#7b5a20";ctx.beginPath();if(family==="being")ctx.arc(0,0,8,0,Math.PI*2);else if(family==="weapon"){ctx.moveTo(-8,6);ctx.lineTo(7,-7);ctx.moveTo(2,-7);ctx.lineTo(8,-7);ctx.lineTo(8,-1)}else if(family==="ammunition"){ctx.moveTo(-7,6);ctx.lineTo(7,-6);ctx.moveTo(2,-6);ctx.lineTo(7,-6);ctx.lineTo(7,-1)}else if(family==="shield"){ctx.moveTo(-7,-7);ctx.lineTo(7,-7);ctx.lineTo(6,3);ctx.lineTo(0,8);ctx.lineTo(-6,3);ctx.closePath()}else if(family==="armor"){ctx.moveTo(-7,-6);ctx.lineTo(-3,-8);ctx.lineTo(0,-5);ctx.lineTo(3,-8);ctx.lineTo(7,-6);ctx.lineTo(6,5);ctx.lineTo(0,8);ctx.lineTo(-6,5);ctx.closePath()}else if(family==="container"){ctx.rect(-7,-6,14,13);ctx.moveTo(-7,-2);ctx.lineTo(7,-2)}else if(family==="food"){ctx.arc(0,1,6,0,Math.PI*2);ctx.moveTo(0,-5);ctx.quadraticCurveTo(2,-9,6,-8)}else if(family==="material"){ctx.moveTo(-8,5);ctx.lineTo(-5,-4);ctx.lineTo(0,-8);ctx.lineTo(7,-4);ctx.lineTo(8,4);ctx.closePath()}else{ctx.moveTo(0,-8);ctx.lineTo(8,0);ctx.lineTo(0,8);ctx.lineTo(-8,0);ctx.closePath()}ctx.fill();ctx.stroke();ctx.restore()}
function appendFamilyIcon(parent,family,label){const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","-10 -10 20 20");svg.setAttribute("width","20");svg.setAttribute("height","20");svg.setAttribute("role","img");const labels={being:"Being",weapon:"weapon",ammunition:"arrow or ammunition",shield:"shield",armor:"breastplate armor",container:"container",food:"food",material:"material",misc:"other object"};svg.setAttribute("aria-label",labels[family]||label);svg.classList.add("category-icon",`icon-${family||"misc"}`);const path=document.createElementNS("http://www.w3.org/2000/svg","path");const d={being:"M0,-8a8,8 0 1,0 .01,0M-4,4h8",weapon:"M-8,7L7,-8M2,-8h6v6",ammunition:"M-8,7L7,-8M2,-8h6v6",shield:"M-7,-7H7L6,3 0,8 -6,3Z",armor:"M-7,-6 -3,-8 0,-5 3,-8 7,-6 6,5 0,8 -6,5Z",container:"M-7,-6H7V7H-7ZM-7,-2H7",food:"M-6,1a6,6 0 1,0 12,0a6,6 0 1,0 -12,0M0,-5Q2,-9 6,-8",material:"M-8,5 -5,-4 0,-8 7,-4 8,4Z",misc:"M0,-8 8,0 0,8 -8,0Z"};path.setAttribute("d",d[family]||d.misc);path.setAttribute("fill",family==="being"?"#9a3d55":family==="shield"?"#375f9d":"#7b5a20");path.setAttribute("stroke","#fff");path.setAttribute("stroke-width","1.5");svg.appendChild(path);parent.appendChild(svg);return svg}
function draw(s){const c=$('map'),ctx=c.getContext('2d'),dpr=Math.min(window.devicePixelRatio||1,2),w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,Math.round(w*dpr));c.height=Math.max(1,Math.round(h*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);mapView=null;if(s.state!=='active')return;const m=s.map,mw=m.width_cells,mh=m.height_cells,pad=12,minX=0,maxX=m.origin_offset_meters[0]+(mw-1)*m.column_step_meters+m.hex_vertex_offsets_meters[0][0],minY=0,maxY=mh*m.row_step_meters+(mw>1?m.odd_column_offset_meters:0),sx=(w-2*pad)/(maxX-minX),sy=(h-2*pad)/(maxY-minY),scale=Math.min(sx,sy),ox=(w-(maxX-minX)*scale)/2,oy=(h-(maxY-minY)*scale)/2,toX=x=>ox+(x-minX)*scale,toY=y=>h-oy-(y-minY)*scale;mapView={m,w,h,minX,minY,scale,ox,oy,toX,toY};for(const e of (s.entities||[])){if(!e.position_meters)continue;const ex=toX(e.position_meters.x),ey=toY(e.position_meters.y);drawFamilyMarker(ctx,e.icon_family|| (e.category==='being'?'being':'misc'),ex,ey);ctx.fillStyle='#202533';ctx.font='11px system-ui';ctx.textAlign='left';ctx.fillText(e.name,ex+10,ey-8)}let columns=m.column_row_ranges;if(columns===null){columns=[];for(let col=0;col<mw;col++)columns.push([col,[[0,mh-1]]]);}ctx.strokeStyle='#d5dce5';ctx.lineWidth=1;ctx.beginPath();for(const [col,ranges] of columns){for(const [first,last] of ranges){for(let row=first;row<=last;row++){const cx=m.origin_offset_meters[0]+col*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(col%2)*m.odd_column_offset_meters;for(let i=0;i<6;i++){const a=m.hex_vertex_offsets_meters[i],b=m.hex_vertex_offsets_meters[(i+1)%6];if(i===0)ctx.moveTo(toX(cx+a[0]),toY(cy+a[1]));ctx.lineTo(toX(cx+b[0]),toY(cy+b[1]));}ctx.closePath();}}}ctx.stroke();const p=s.player.position_meters,px=toX(p.x),py=toY(p.y),plan=s.movement_plan;if(plan){const d=plan.destination_position_meters,dx=toX(d.x),dy=toY(d.y);ctx.save();ctx.setLineDash([6,4]);ctx.strokeStyle='#b45d16';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(dx,dy);ctx.stroke();ctx.restore();ctx.beginPath();ctx.arc(dx,dy,7,0,Math.PI*2);ctx.strokeStyle='#b45d16';ctx.lineWidth=2;ctx.stroke();}ctx.beginPath();ctx.arc(px,py,Math.max(7,Math.min(13,scale*.22)),0,Math.PI*2);ctx.fillStyle='#316ab0';ctx.fill();ctx.fillStyle='white';ctx.font='bold 12px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText((s.player.name.trim()[0]||'P').toUpperCase(),px,py);const a=s.player.hex_facing*Math.PI/6;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(px+Math.cos(a)*22,py-Math.sin(a)*22);ctx.strokeStyle='#173b67';ctx.lineWidth=3;ctx.stroke();ctx.textAlign='left';ctx.textBaseline='alphabetic';ctx.fillStyle='#202533';ctx.font='11px system-ui';ctx.fillText(s.player.name,px+10,py-8);}
let popupKind=null,popupTrigger=null;
function conciseEntityLabel(e){const name=(e.name||'').trim(),type=(e.type||'').trim(),identity=name&&type&&name.toLowerCase()!==type.toLowerCase()?`${name} — ${type}`:(name||type||'Entity');return `${identity} · ${e.present_state}${e.cell?` · hex (${e.cell.column}, ${e.cell.row})`:''}`}
function inspectEntity(handle,trigger){const sequence=traceUI('entity_selected');return serializeMutation(async()=>{try{popupKind='entity';if(!$('entityDialog').open)popupTrigger=trigger;show(await req('/api/generated/inspect',{handle},sequence));if(!$('entityDialog').open)$('entityDialog').showModal();$('dialogClose').focus()}catch(error){$('error').textContent=error.message;try{await refresh()}catch(_){}}})}
function openCharacterPopup(trigger){if(!currentView||!currentView.character)return;popupKind='character';popupTrigger=trigger;const sequence=traceUI('character_sheet_opened');if(sequence!==null){}renderPopup(currentView);if(!$('entityDialog').open)$('entityDialog').showModal();$('dialogClose').focus()}
let selectedHex=null;function openHexPopup(cell,trigger){selectedHex=cell;popupKind='hex';popupTrigger=trigger;renderPopup(currentView);if(!$('entityDialog').open)$('entityDialog').showModal();$('dialogClose').focus()}function moveToSelectedHex(){if(!selectedHex||!currentView)return;const cell=selectedHex,rate=$('rate').value,policy=$('facingPolicy').value,sequence=traceUI('destination_request_queued',{...cell,rate,facing_policy:policy});closeEntityPopup();return serializeMutation(async()=>{try{const state=await req('/api/generated/destination',{...cell,rate,facing_policy:policy},sequence);traceUI('destination_request_accepted',cell);show(state);planUpdateFailure=null;$('error').textContent=state.movement_outcome==='already_at_destination'?'That hex is your current position. Choose a different hex.':'Destination plan accepted.'}catch(error){$('error').textContent=error.message;await refresh()}})}function renderHexPopup(s){const cell=selectedHex;if(!cell)return;const body=$('dialogBody');body.replaceChildren();$('dialogTitle').textContent=`Hex (${cell.column}, ${cell.row})`;const note=document.createElement('p');note.textContent='Observer-perceptible Beings and Objects in this hex, including equipment visibly held or worn by its occupants.';body.appendChild(note);const move=document.createElement('button');move.type='button';move.id='moveToSelectedHex';move.textContent='Move to this hex';move.disabled=!s.movement_available;move.title=s.movement_reason||'Choose a movement rate and facing policy, then plan movement to this hex.';move.addEventListener('click',moveToSelectedHex);body.appendChild(move);const entries=(s.entities||[]).filter(e=>e.currently_observable&&((e.cell&&e.cell.column===cell.column&&e.cell.row===cell.row)||(e.owner_cell&&e.owner_cell.column===cell.column&&e.owner_cell.row===cell.row)));if(!entries.length){const empty=document.createElement('p');empty.textContent='No observer-perceptible Being or Object is recorded here.';body.appendChild(empty);return}const list=document.createElement('ul');list.className='hex-contents';for(const e of entries){const item=document.createElement('li'),button=document.createElement('button');button.type='button';appendFamilyIcon(button,e.icon_family,e.icon_family||e.category);const label=document.createElement('span');label.textContent=`${conciseEntityLabel(e)} · ${e.custody_label||e.equipment_status||e.present_state}`;button.appendChild(label);button.addEventListener('click',()=>inspectEntity(e.handle,button));item.appendChild(button);list.appendChild(item)}body.appendChild(list)}
function closeEntityPopup(){const dialog=$('entityDialog');if(dialog.open)dialog.close();}
$('dialogClose').addEventListener('click',closeEntityPopup);
$('entityDialog').addEventListener('close',()=>{popupKind=null;const trigger=popupTrigger;popupTrigger=null;if(trigger&&typeof trigger.focus==='function')trigger.focus()});
function renderEntities(s){const root=$('entities');root.replaceChildren();for(const e of (s.entities||[])){const b=document.createElement('button');b.type='button';appendFamilyIcon(b,e.icon_family,e.icon_family||e.category);const text=document.createElement('span');text.textContent=conciseEntityLabel(e)+(e.currently_observable?' · currently evidenced':' · last known');b.appendChild(text);b.dataset.handle=e.handle;b.addEventListener('click',()=>inspectEntity(e.handle,b));root.appendChild(b)}}
function renderObservationHistory(s){const section=$('observationHistorySection'),root=$('observationHistory');root.replaceChildren();const rows=s.observation_history||[];section.hidden=s.state!=='active';if(!rows.length){const item=document.createElement('li');item.textContent='No recorded observations.';root.appendChild(item);return}for(const e of rows){const item=document.createElement('li'),p=e.position_meters?` · position (${e.position_meters.x}, ${e.position_meters.y}, ${e.position_meters.z}) m`:'';const m=e.observed_motion_interval?` · moved during ${e.observed_motion_interval[0]}–${e.observed_motion_interval[1]} s at (${e.observed_motion_interval[2]}, ${e.observed_motion_interval[3]}, ${e.observed_motion_interval[4]}) m/s`:'';const state=e.currently_observable?'currently evidenced':`last known · visibility changed at boundary ${e.visibility_boundary}`;item.textContent=`${e.name} · ${e.present_state} · ${state} · observed at t=${e.time_seconds} s${p}${m}`;root.appendChild(item)}}
function renderCharacterSheet(character,actionCatalog,actionContext=null){const body=$('dialogBody');body.replaceChildren();if(!character)return;const grid=document.createElement('div');grid.className='sheet-grid';body.appendChild(grid);const group=title=>{const root=document.createElement('div');root.className='sheet-group';const heading=document.createElement('h3');heading.textContent=title;root.appendChild(heading);grid.appendChild(root);return root};const field=(root,label,value)=>{const row=document.createElement('p');row.className='sheet-field';row.textContent=`${label}: ${value}`;root.appendChild(row)};const identity=character.identity,identityGroup=group('Identity and experience');field(identityGroup,'Name',identity.display_name);field(identityGroup,'Native type / race',`${identity.native_type||'Unknown'} / ${identity.race||'Unknown'}`);field(identityGroup,'Age',identity.age===null?(identity.age_status||'Unknown'):`${identity.age.toFixed(2)} years · ${identity.age_category}`);field(identityGroup,'Class / levels',identity.class_levels===null?(identity.class_levels_status||'Unknown'):identity.class_levels.map(c=>`${c.name} (ID ${c.id}) · level ${c.level}`).join('; '));field(identityGroup,'Stature',identity.stature_inches===null?'Unknown':`${identity.stature_inches.toFixed(2)} in`);field(identityGroup,'Body weight',identity.body_weight_pounds===null?'Unknown':`${identity.body_weight_pounds.toFixed(2)} lb`);field(identityGroup,'Current total native XP',character.experience.total===null?'Unknown':character.experience.total);field(identityGroup,'Initial total XP',character.experience.initial_total===null?'Unknown':character.experience.initial_total);field(identityGroup,'Class XP',character.experience.class_allocation===null?(character.experience.class_allocation_status||'Unknown'):character.experience.class_allocation.map(c=>`${c.name} (ID ${c.id}): ${c.experience} XP`).join('; '));const abilityLabels={STR:'Strength',DEX:'Dexterity',CON:'Constitution',INT:'Intelligence',WIS:'Wisdom',CHA:'Charisma',FIT:'Fitness'};const abilityGroup=group('Abilities');for(const a of character.abilities)field(abilityGroup,abilityLabels[a.name]||a.name,a.score===null?'Unknown':a.score);const skillGroup=group('Skills');const skillTitles={initial_ordinary:'Initially acquired ordinary skills',initial_weapon:'Initially acquired weapon skills',effective_category_weapon:'Effective weapon ranks from native category rules',earned_practice:'Earned practice XP'};for(const section of character.skills){const title=document.createElement('p');title.textContent=skillTitles[section.kind]||section.kind;skillGroup.appendChild(title);if(section.status==='unknown'){field(skillGroup,'Ranks','Unknown from player-authorized evidence');continue}if(!section.skills.length){field(skillGroup,section.kind==='earned_practice'?'Practice':'Ranks',section.kind==='earned_practice'?'No practice XP recorded':'None recorded');continue}for(const skill of section.skills){if(section.kind==='earned_practice')field(skillGroup,skill.name,`${skill.experience} practice XP`);else field(skillGroup,skill.name,`${skill.rank} · ${section.kind==='effective_category_weapon'?'effective; not individually acquired':'acquired'}`)}}const condition=character.condition,conditionGroup=group('Condition');field(conditionGroup,'Hit points',condition.hit_points_current===null?'Unknown':`${condition.hit_points_current} · ${condition.hit_points_maximum===null?(condition.hit_points_maximum_status||'maximum unknown'):'maximum '+condition.hit_points_maximum}`);field(conditionGroup,'Fatigue level',condition.legacy_fatigue_level===null?'Unknown':condition.legacy_fatigue_level);field(conditionGroup,'Physical fatigue reserves',condition.physical_fatigue_reserves?`Q ${condition.physical_fatigue_reserves.q} · B ${condition.physical_fatigue_reserves.b} · profile ${condition.physical_fatigue_reserves.profile_status}`:'Unknown');field(conditionGroup,'Posture',condition.posture||'Unknown');field(conditionGroup,'Conditions',condition.conditions===null?(condition.status||'Unknown'):(condition.conditions.length?condition.conditions.join(', '):'None active'));const anatomy=character.anatomy,anatomyGroup=group('Hands');if(anatomy.status==='available'){for(const hand of anatomy.hands)field(anatomyGroup,hand.name,`${hand.functional===false?'unavailable / injured; ':''}${hand.occupancy==='empty'?'empty':`${hand.object.name} — ${hand.object.type}${hand.object.readiness?` · ${hand.object.readiness}`:''}`}`)}else{field(anatomyGroup,'Hands',anatomy.status==='unknown'?'Unknown from player-authorized evidence':anatomy.status==='unrepresented'?'Unknown / not represented':'Unavailable from native state')}const movement=character.movement,movementGroup=group('Position and movement');field(movementGroup,'Position',movement.position_meters?`(${movement.position_meters.x}, ${movement.position_meters.y}, ${movement.position_meters.z}) m`:'Unknown');field(movementGroup,'Hex',movement.cell?`(${movement.cell.column}, ${movement.cell.row})`:'outside map footprint');field(movementGroup,'Facing',movement.hex_facing===null?'unknown':`${movement.hex_facing} / 12`);field(movementGroup,'Posture',movement.posture||'unknown');field(movementGroup,'Movement plan',movement.selected_plan?`${movement.selected_plan.rate} · ${movement.selected_plan.facing_policy} · destination (${movement.selected_plan.destination_cell.column}, ${movement.selected_plan.destination_cell.row}) · ${movement.selected_plan.remaining_distance_meters} m remaining`:'none');field(movementGroup,'Rate note',movement.speed_status);const inventory=character.inventory,inventoryRoot=document.createElement('section');inventoryRoot.className='sheet-inventory';const heading=document.createElement('h3');heading.textContent='Carried Objects and equipment';inventoryRoot.appendChild(heading);body.appendChild(inventoryRoot);if(inventory.status!=='available'){const unavailable=document.createElement('p');unavailable.textContent=inventory.encumbrance_status;inventoryRoot.appendChild(unavailable)}else if(!inventory.items.length){const empty=document.createElement('p');empty.textContent='No items carried';inventoryRoot.appendChild(empty)}else for(const item of inventory.items){const button=document.createElement('button');button.type='button';button.className='sheet-item';button.textContent=`${conciseEntityLabel({name:item.name,type:item.type,present_state:item.status})}${item.kind?` · ${item.kind}`:''}${item.readiness?` · ${item.readiness}`:''}${typeof item.weight_pounds==='number'?` · ${item.weight_pounds} lb`:''}`;button.dataset.handle=item.handle;button.addEventListener('click',()=>inspectEntity(item.handle,button));inventoryRoot.appendChild(button)}if(inventory.status==='available'){const total=document.createElement('p');total.textContent=`Represented carried weight: ${inventory.carried_weight_pounds} lb. ${inventory.encumbrance_status}`;inventoryRoot.appendChild(total)}renderActionSelector(actionCatalog,actionContext)}
let actionSelectorOpen=false;
function renderNPCSpecification(specification){if(!specification)return;const details=document.createElement('details');details.className='action-selector';const summary=document.createElement('summary');summary.textContent='Complete initial NPC Generator specification';details.appendChild(summary);const note=document.createElement('p');note.className='action-legend';note.textContent='Immutable generation-time source record. Fields not represented in current native Encounter state are preserved here and do not imply active simulation rules.';details.appendChild(note);const pre=document.createElement('pre');pre.textContent=JSON.stringify(specification,null,2);details.appendChild(pre);$('dialogBody').appendChild(details)}
function renderActionProgramComposer(catalog){
 if(!catalog)return;
 if(currentView&&currentView.manual_controls_available===false)return;const eligible=[];
 for(const a of catalog.entries){
  const targetless=(a.name==="Dodge"&&a.dodge_mode==="prepare")||a.name.toLowerCase()==="delay"||a.name==="Shoot at Location"||a.name==="Deflect"||a.name==="Change facing"||a.name==="Change posture";if(a.status!=="available"||(!targetless&&!a.target?.handle))continue;
  let kind=null,extra={};
  if(a.name==="Touch")kind="touch";
  else if(a.name==="Stun"){kind="stun";const m=(a.motions||[])[0];extra={motion:m?.motion,body_region:m?.body_region}}
  else if(a.name==="Subdue"){kind="subdue";const w=(a.weapon_options||[])[0];extra={motion:w?.motion,weapon_handle:w?.weapon_handle}}
  else if(a.name==="swing at being"||a.name==="thrust at being"){kind="melee";extra.motion=a.motion}
  else if(a.name==="Charge"){kind="charge";extra.motion=a.motion}
  else if(a.name==="feint (armed)"||a.name==="feint (unarmed)"){kind="feint";const m=(a.motions||[])[0];extra={motion:m?.motion,body_region:m?.body_region,unarmed:a.unarmed===true}}
  else if(a.name==="disarm (armed)"||a.name==="disarm (unarmed)"){kind="disarm";extra.motion=(a.motions||[])[0]?.motion;extra.unarmed=a.name==="disarm (unarmed)"}
  else if(a.name==="coup de grace"){kind="coup-de-grace";extra.motion=(a.motions||[])[0]?.motion}
  else if(a.name==="break weapon (armed)")kind="break-weapon";else if(a.name==="break weapon (unarmed)"){kind="break-weapon";extra.unarmed=true}
  else if(a.name==="Pick up")kind="pickup";
  else if(a.action_id==="draw"){kind="ready-weapon";extra.hand=a.hands?.[0]}
  else if(a.action_id==="nock"){kind="ready-preparation";extra.motion="nock";extra.ammunition_handle=a.nock_options?.[0]?.ammunition_handle}
  else if(a.name==="Span crossbow"){kind="ready-preparation";extra.motion="span"}
  else if(a.name==="Load crossbow"){kind="ready-preparation";extra.motion=a.load_options?.[0]?.motion}
  else if(a.name.toLowerCase()==="ready object"){kind="ready-preparation";extra.motion=(a.motions||[])[0]?.motion}
  else if(a.name.toLowerCase()==="throw"&&a.projectiles?.length){kind="throw"}
  else if(a.name==="Shoot at Object")kind="shoot";else if(a.name==="Shoot at Location"){kind="shoot";extra.aim_mode="fixed"}
  else if(a.name.toLowerCase()==="delay"){kind="delay"}
  else if(a.name==="Deflect"){kind="deflect";extra={deflect_polar_degrees:0,deflect_azimuth_degrees:0}}else if(a.action_id==="pull"){kind="pull";extra={direction:a.direction_options?.[0],willing:true}}
  else if(a.name==="Change facing"||a.name==="Change posture"){kind="in-situ-position";extra={action:a.name.toLowerCase(),value:a.choices?.[0]?.value}}
  else if(a.name==="Dodge"&&a.dodge_mode==="use")kind="dodge";
  else if(targetless){kind="dodge-prepare";extra.handle=null}
  else if(a.name==="Parry (armed)"&&a.parry_mode==="use"&&a.parry_options?.length){kind="parry";extra.weapon_handle=a.parry_options[0].weapon_handle;extra.motion=a.parry_options[0].motion}
  else if(a.name==="Block"&&a.shields?.length){kind="block";extra.shield_handle=a.shields[0].handle}
  else if(a.name==="Yield")kind="yield";
  else if(["swing at object","thrust at object","two-handed swing at object","two-handed thrust at object"].includes(a.name)){kind="object-strike";extra.motion=a.motion;extra.two_handed=a.two_handed===true}
  else if(a.group==="Physical contact"&&["break hold","release grip","grapple","grapple escape","takedown","reverse","pin","trip","grab","bull rush","overrun"].includes(a.event_type)){
   kind="contact";extra.action=a.event_type;
   if(["takedown","pin","trip"].includes(a.event_type))extra.position=a.event_type==="takedown"?"prone":a.event_type==="pin"?"pin_top":"STR";
   if(a.event_type==="grab")extra.hand=a.hands?.[0];
  }
  if(a.group==="Physical contact"&&["grab object","wrest"].includes(a.event_type)){kind="object-contact";extra.action=a.event_type;extra.hand=a.hands?.[0]}
  if(kind){let variants=[extra];if(kind==="pull"&&a.direction_options?.length)variants=a.direction_options.flatMap(direction=>[true,false].map(willing=>({...extra,direction,willing,pull_label:`heading ${direction*30}° · target ${willing?"willing":"resisting"}`})));else if(kind==="in-situ-position"&&a.choices?.length)variants=a.choices.map(choice=>({...extra,value:choice.value,position_label:choice.label}));else if(kind==="object-strike"&&a.weapon_options?.length)variants=a.weapon_options.map(w=>({...extra,weapon_handle:w.handle,weapon_name:w.name}));else if(kind==="throw"&&a.projectiles?.length)variants=a.projectiles.flatMap(projectile=>[{...extra,projectile_handle:projectile.handle,projectile_name:projectile.name},...(projectile.coup_de_grace?[{...extra,projectile_handle:projectile.handle,projectile_name:projectile.name,coup_de_grace:true}]:[])]);else if(kind==="shoot"&&a.shoot_options?.length)variants=a.name==="Shoot at Location"?a.shoot_options.map(option=>({...extra,aim_mode:"fixed",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`${option.launcher_name} · ${option.ammunition_name}`})):a.shoot_options.flatMap(option=>option.aim_feature_id?[{...extra,aim_mode:"tracked",aim_feature_id:option.aim_feature_id,launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Track feature · ${option.aim_feature_name} · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool}]:[{...extra,aim_mode:"tracked",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Track · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool},{...extra,aim_mode:"fixed",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Fixed location · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool}]);else if(kind==="stun"&&a.motions?.length)variants=a.motions.map(m=>({...extra,motion:m.motion,body_region:m.body_region}));else if(kind==="subdue"&&a.weapon_options?.length)variants=a.weapon_options.map(w=>({...extra,motion:w.motion,weapon_handle:w.weapon_handle,weapon_name:w.weapon_name}));else if(["feint (armed)","feint (unarmed)","disarm (armed)","disarm (unarmed)","coup de grace"].includes(a.name)&&a.motions?.length)variants=a.motions.map(m=>({...extra,motion:m.motion,body_region:m.body_region}));else if(kind==="ready-preparation"&&a.motions?.length)variants=a.motions.flatMap(m=>["nock","load"].includes(m.motion)?(m.ammunition||[]).map(ammo=>({...extra,motion:m.motion,ammunition_handle:ammo.handle,ammunition_name:ammo.name,timing_strategy_pool:m.timing_strategy_pool})):[{...extra,motion:m.motion}]);else if(kind==="ready-preparation"&&a.load_options?.length)variants=a.load_options.flatMap(m=>m.motion==="load"?(m.ammunition||[]).map(ammo=>({...extra,motion:m.motion,ammunition_handle:ammo.handle,ammunition_name:ammo.name})):[{...extra,motion:m.motion}]);else if(kind==="ready-weapon"&&a.hands?.length)variants=a.hands.map(hand=>({...extra,hand}));else if((kind==="contact"||kind==="object-contact")&&a.hands?.length)variants=a.hands.map(hand=>({...extra,hand}));else if(kind==="block"&&a.shields?.length)variants=a.shields.map(shield=>({...extra,shield_handle:shield.handle}));else if(kind==="parry"&&a.parry_options?.length)variants=a.parry_options.map(option=>({...extra,weapon_handle:option.weapon_handle,motion:option.motion}));for(const variant of variants)eligible.push({kind,handle:targetless||variant.aim_mode==="fixed"?null:a.target.handle,label:`${a.display_name||a.name}${variant.shoot_label?` · ${variant.shoot_label}`:""}${variant.position_label?` · ${variant.position_label}`:""}${variant.pull_label?` · ${variant.pull_label}`:""}${Number.isInteger(variant.timing_strategy_pool)?` · timing pool ${variant.timing_strategy_pool}`:""}${variant.body_region?` · ${variant.body_region}`:""}${variant.motion?` · ${variant.motion}`:""}${variant.weapon_name?` · ${variant.weapon_name}`:""}${variant.hand?` · ${variant.hand}`:""}${variant.projectile_name?` · ${variant.projectile_name}`:""}${variant.ammunition_name?` · ${variant.ammunition_name}`:""}${variant.coup_de_grace?" · Coup de grace":""}${a.target?` · ${conciseEntityLabel(a.target)}`:""}`,...variant})}
 }
 const panel=document.createElement("section");panel.className="action-program-composer";
 const title=document.createElement("h4");title.textContent="Compose an ordered native Action program";panel.appendChild(title);
 const note=document.createElement("p");note.textContent="Add one to four currently available Actions. Choose their order, start offsets, overlap priorities, and attack/defense/timing/extra-damage allocations; the native Choice validator explains rejected combinations.";panel.appendChild(note);const resource=catalog.program_resources;if(resource){const summary=document.createElement("p");summary.textContent=`Player resources · Multi-action ${resource.multi_action_skill} · STR points ${resource.strength_points} · DEX points ${resource.dexterity_points} · skills ${(resource.skill_ranks||[]).map(x=>`${x.name} ${x.rank}`).join(", ")||"none"} · weapon skills ${(resource.weapon_ranks||[]).map(x=>`${x.name} ${x.rank}`).join(", ")||"none"}`;panel.appendChild(summary)}
 if(!eligible.length){const empty=document.createElement("p");empty.textContent="No currently eligible supported components are available.";panel.appendChild(empty);$("dialogBody").appendChild(panel);return}
 const picker=document.createElement("select");picker.setAttribute("aria-label","Available program component");
 for(const [i,item]of eligible.entries()){const option=document.createElement("option");option.value=String(i);option.textContent=item.label;picker.appendChild(option)}panel.appendChild(picker);
 const fixedAim=document.createElement("fieldset");fixedAim.hidden=true;const fixedLegend=document.createElement("legend");fixedLegend.textContent="Fixed Shoot aim point · meters";fixedAim.appendChild(fixedLegend);const aimCoordinates=[];for(const [axis,value]of [["X",10],["Y",0],["Z",1]]){const label=document.createElement("label");label.textContent=`${axis} `;const input=document.createElement("input");input.type="number";input.step="any";input.value=String(value);input.setAttribute("aria-label",`Fixed Shoot aim ${axis} in meters`);label.appendChild(input);fixedAim.appendChild(label);aimCoordinates.push(input)}const aimRadiusLabel=document.createElement("label");aimRadiusLabel.textContent="Aim-region radius · meters ";const aimRadius=document.createElement("input");aimRadius.type="number";aimRadius.min="0.000001";aimRadius.step="any";aimRadius.value="0.5";aimRadius.setAttribute("aria-label","Fixed Shoot aim radius in meters");aimRadiusLabel.appendChild(aimRadius);fixedAim.appendChild(aimRadiusLabel);panel.appendChild(fixedAim);const syncFixedAim=()=>{fixedAim.hidden=eligible[Number(picker.value)]?.aim_mode!=="fixed"};picker.addEventListener("change",syncFixedAim);syncFixedAim();
 const components=[],rows=document.createElement("div");panel.appendChild(rows);
 const draw=()=>{rows.replaceChildren();components.forEach((c,index)=>{
  const row=document.createElement("div");row.className="program-component";const label=document.createElement("span");label.textContent=`${index+1}. ${c.label}`;row.appendChild(label);
  const offset=document.createElement("input");offset.type="number";offset.min="0";offset.step="1";offset.value=String(c.start_offset_seconds);offset.setAttribute("aria-label",`Component ${index+1} start offset seconds`);row.appendChild(offset);
  const priority=document.createElement("select");priority.setAttribute("aria-label",`Component ${index+1} overlap priority penalty`);
  for(const [value,text]of [["","No overlap"],["0","0"],["1","1"],["2","2"],["3","3"],["4","4"],["5","5"],["6","6"]]){const o=document.createElement("option");o.value=value;o.textContent=text;priority.appendChild(o)}priority.value=c.priority_penalty===null?"":String(c.priority_penalty);row.appendChild(priority);
  const effort={};for(const name of ["attack","defense","timing","extra_damage"]){const input=document.createElement("input");input.type="number";input.min="0";input.step="1";input.value=String(c.strategy[name]||0);input.setAttribute("aria-label",`Component ${index+1} ${name} resource`);row.appendChild(input);effort[name]=input}
  if(c.kind==="deflect"){
   const selector=document.createElement("fieldset"),legend=document.createElement("legend");legend.textContent="Desired outgoing direction · relative to incoming travel";selector.appendChild(legend);
   const polar=document.createElement("input");polar.type="range";polar.min="0";polar.max="180";polar.step="1";polar.value=String(c.deflect_polar_degrees??0);polar.setAttribute("aria-label","Deflect polar direction degrees");
   const azimuth=document.createElement("input");azimuth.type="range";azimuth.min="0";azimuth.max="359";azimuth.step="1";azimuth.value=String(c.deflect_azimuth_degrees??0);azimuth.setAttribute("aria-label","Deflect azimuth direction degrees");
   const compass=document.createElementNS("http://www.w3.org/2000/svg","svg");compass.setAttribute("viewBox","0 0 100 100");compass.setAttribute("role","img");compass.setAttribute("aria-label","Three-dimensional direction preview");
   const ring=document.createElementNS(compass.namespaceURI,"circle");ring.setAttribute("cx","50");ring.setAttribute("cy","50");ring.setAttribute("r","38");ring.setAttribute("fill","none");ring.setAttribute("stroke","currentColor");
   const axis=document.createElementNS(compass.namespaceURI,"line");axis.setAttribute("x1","50");axis.setAttribute("y1","50");axis.setAttribute("x2","88");axis.setAttribute("y2","50");axis.setAttribute("stroke","#777");
   const pointer=document.createElementNS(compass.namespaceURI,"line");pointer.setAttribute("x1","50");pointer.setAttribute("y1","50");pointer.setAttribute("stroke","#d24");pointer.setAttribute("stroke-width","4");
   compass.append(ring,axis,pointer);const readout=document.createElement("output");
   const preview=()=>{const t=Number(polar.value)*Math.PI/180,p=Number(azimuth.value)*Math.PI/180,r=36*Math.sin(t);pointer.setAttribute("x2",String(50+r*Math.cos(p)));pointer.setAttribute("y2",String(50-r*Math.sin(p)));readout.textContent=`Polar ${polar.value}° · azimuth ${azimuth.value}°`;c.deflect_polar_degrees=Number(polar.value);c.deflect_azimuth_degrees=Number(azimuth.value)};
   polar.addEventListener("input",preview);azimuth.addEventListener("input",preview);preview();selector.append(polar,azimuth,compass,readout);row.appendChild(selector)
  }
  const remove=document.createElement("button");remove.type="button";remove.textContent="Remove";remove.addEventListener("click",()=>{components.splice(index,1);draw()});row.appendChild(remove);c.inputs={offset,priority,effort};rows.appendChild(row)
 })};
 const add=document.createElement("button");add.type="button";add.textContent="Add component";add.addEventListener("click",()=>{if(components.length>=4)return;const selected={...eligible[Number(picker.value)]};if(selected.kind==="shoot"&&selected.aim_mode==="fixed"){const point=aimCoordinates.map(input=>Number(input.value));if(point.some(value=>!Number.isFinite(value))){$("error").textContent="Enter three finite meter coordinates.";return}selected.aim_position=point;selected.aim_radius_m=Number(aimRadius.value);if(!Number.isFinite(selected.aim_radius_m)||selected.aim_radius_m<=0){$("error").textContent="Aim-region radius must be a positive finite number.";return}}components.push({...selected,start_offset_seconds:0,priority_penalty:null,strategy:{}});draw()});panel.appendChild(add);
 const submit=document.createElement("button");submit.type="button";submit.textContent="Submit native program";submit.addEventListener("click",()=>{
  if(!components.length){$("error").textContent="Add at least one Action component.";return}
  const data=components.map(c=>{const strategy=Object.fromEntries(Object.entries(c.inputs.effort).map(([key,input])=>[key,Number(input.value)]));const item={...c,start_offset_seconds:Number(c.inputs.offset.value),strategy};delete item.label;delete item.shoot_label;delete item.position_label;delete item.projectile_name;delete item.weapon_name;delete item.ammunition_name;delete item.timing_strategy_pool;delete item.priority_penalty;if(c.inputs.priority.value!=="")item.priority_penalty=Number(c.inputs.priority.value);delete item.inputs;return item});
  return serializeMutation(async()=>{try{show(await req("/api/generated/action-program",{components:data}));$("error").textContent=`Native ordered program accepted with ${data.length} component${data.length===1?"":"s"}.`}catch(error){$("error").textContent=error.message;await refresh()}})
 });panel.appendChild(submit);$("dialogBody").appendChild(panel)
}
const ACTION_FILTER_STORAGE_KEY='universe-arena-show-only-actionable';
let actionOnlyActionable=(()=>{try{const saved=sessionStorage.getItem(ACTION_FILTER_STORAGE_KEY);return saved===null?true:saved==='true'}catch(_){return true}})();
function renderActionSelector(catalog,actionContext=null){const details=document.createElement('details');details.id='actionSelector';details.className='action-selector';details.open=actionSelectorOpen;details.addEventListener('toggle',()=>{actionSelectorOpen=details.open});const summary=document.createElement('summary');summary.textContent=actionContext||'Actions';details.appendChild(summary);if(!catalog){const unknown=document.createElement('p');unknown.textContent='Action availability is unknown from player-authorized evidence.';details.appendChild(unknown);$('dialogBody').appendChild(details);return}const actionableCount=catalog.entries.filter(action=>action.status==='available').length;const count=document.createElement('p');count.className='action-count';count.setAttribute('aria-live','polite');count.textContent=`${actionableCount} / ${catalog.entries.length} actionable`;details.appendChild(count);const filterLabel=document.createElement('label');filterLabel.className='action-filter';const filter=document.createElement('input');filter.type='checkbox';filter.checked=actionOnlyActionable;filter.setAttribute('aria-label','Show only currently actionable Actions');filter.addEventListener('change',()=>{actionOnlyActionable=filter.checked;try{sessionStorage.setItem(ACTION_FILTER_STORAGE_KEY,String(actionOnlyActionable))}catch(_){}applyActionFilter()});filterLabel.appendChild(filter);const filterText=document.createElement('span');filterText.textContent='Show only currently actionable Actions';filterLabel.appendChild(filterText);details.appendChild(filterLabel);const legend=document.createElement('p');legend.className='action-legend';legend.textContent='Available can be selected now · Unavailable has a supported Action blocked by current state · Not implemented has no connected Arena Action contract.';details.appendChild(legend);const list=document.createElement('div');list.className='action-list';const applyActionFilter=()=>{let heading=null,groupVisible=false;for(const child of list.children){if(child.tagName==='H4'){if(heading)heading.hidden=!groupVisible;heading=child;groupVisible=false}else{child.hidden=actionOnlyActionable&&child.dataset.actionStatus!=='available';groupVisible=groupVisible||!child.hidden}}if(heading)heading.hidden=!groupVisible};let activeGroup=null;for(const action of catalog.entries){if(action.group!==activeGroup){activeGroup=action.group;const group=document.createElement('h4');group.textContent=activeGroup;list.appendChild(group)}const row=document.createElement('div');row.className='action-row';row.dataset.actionStatus=action.status;const button=document.createElement('button');button.type='button';button.textContent=action.display_name||action.name;button.disabled=action.status!=='available';button.title=action.reason;if(action.name==='Allocate passive shield coverage'&&action.attack_options?.length){button.addEventListener('click',()=>{const menu=action.attack_options.map((x,i)=>`${i+1}. ${x.name} at second ${x.boundary}`).join('\n');const answer=window.prompt(`Choose comma-separated attacks for ${action.shield_name} (maximum ${action.shield_size}). Only prior-round-observed attacks appear.\n${menu}`);if(answer===null)return;const indexes=answer.split(',').map(x=>Number(x.trim())-1);if(!indexes.length||indexes.some(i=>!Number.isInteger(i)||i<0||i>=action.attack_options.length)||new Set(indexes).size!==indexes.length||indexes.length>action.shield_size){$('error').textContent='Choose unique listed attack numbers up to shield capacity.';return}const selected=indexes.map(i=>action.attack_options[i].handle);let allocations=null;if(action.magic_bonus>0){allocations=[];for(const handle of selected){const option=action.attack_options.find(x=>x.handle===handle);const raw=window.prompt(`Magic +${action.magic_bonus} on ${option.name}: points assigned to reducing effective shield size for this Action (0–${action.magic_bonus}). Timing points apply to timed Block Actions only.`,'0');if(raw===null)return;const sizePoints=Number(raw);if(!Number.isInteger(sizePoints)||sizePoints<0||sizePoints>action.magic_bonus){$('error').textContent='Enter an integer within the shield magic bonus for each Action.';return}allocations.push({handle,size_points:sizePoints})}}submitShieldAllocation(action.shield_handle,selected,allocations)})}if(action.name==='Run'&&action.status==='available')button.addEventListener('click',chooseRunAction);if(action.action_id==='move'&&action.status==='available'){button.id='actionMove';button.addEventListener('click',()=>{closeEntityPopup();$('error').textContent='Choose a destination hex on the map; the existing movement controls determine the lawful rate and facing.'})}if(action.name==='Touch'&&action.status==='available'&&action.target&&action.target.type)button.addEventListener('click',()=>submitTouch(action.target.handle));if(action.name==='Multiple Touch'&&action.status==='available'&&action.target){const priorities=document.createElement('select');priorities.setAttribute('aria-label','Multiple-action priority allocation');for(const [value,label]of [['0,3','Prioritize first Touch · 0, 3'],['3,0','Prioritize second Touch · 3, 0'],['1,2','Prioritize first Touch · 1, 2'],['2,1','Prioritize second Touch · 2, 1']]){const option=document.createElement('option');option.value=value;option.textContent=label;priorities.appendChild(option)}row.appendChild(priorities);button.addEventListener('click',()=>submitMultipleTouch(action.target.handle,priorities.value))}if(action.name==='Multiple Grapple + Break hold'&&action.status==='available'&&action.target){const order=document.createElement('select');order.setAttribute('aria-label','Multiple contact action order');for(const [value,label]of [['grapple,break hold','Grapple first, then Break hold'],['break hold,grapple','Break hold first, then Grapple']]){const option=document.createElement('option');option.value=value;option.textContent=label;order.appendChild(option)}row.appendChild(order);const priorities=document.createElement('select');priorities.setAttribute('aria-label','Multiple contact priority allocation');for(const [value,label]of [['0,3','Prioritize first Action · 0, 3'],['3,0','Prioritize second Action · 3, 0'],['1,2','Prioritize first Action · 1, 2'],['2,1','Prioritize second Action · 2, 1']]){const option=document.createElement('option');option.value=value;option.textContent=label;priorities.appendChild(option)}row.appendChild(priorities);button.addEventListener('click',()=>submitMultipleGrappleBreak(action.target.handle,order.value,priorities.value))}if(action.name==='Cancel Action program'&&action.status==='available')button.addEventListener('click',abortMultipleAction);if(action.name==='Shield bash'&&action.status==='available'&&action.target&&action.weapon_options?.length){const shield=document.createElement('select');shield.setAttribute('aria-label','Shield bash equipment and motion');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.motion} · ${item.duration_seconds}s`;shield.appendChild(option)}row.appendChild(shield);button.addEventListener('click',()=>{const item=action.weapon_options[Number(shield.value)];submitMeleeStrike(action.target.handle,item.motion,false,item.handle,false,true)})}if(action.group==='Physical contact'&&action.status==='available'&&action.target&&action.event_type==='end-run'){const exit=document.createElement('select');exit.setAttribute('aria-label','End Run exit hex');for(const cell of(action.exit_cells||[])){const option=document.createElement('option');option.value=JSON.stringify({column:cell.column,row:cell.row});option.textContent=`Exit ${cell.column}, ${cell.row} · ${cell.duration_seconds}s`;exit.appendChild(option)}button.disabled=button.disabled||!(action.exit_cells||[]).length;row.appendChild(exit);button.addEventListener('click',()=>{const cell=exit.value?JSON.parse(exit.value):null;submitGrappling(action.event_type,action.target.handle,null,null,cell)})}else if(action.group==='Physical contact'&&action.status==='available'&&action.target&&action.event_type!=='multiple-touch'&&action.event_type!=='multiple-contact'){let hand=null;if(['grab','grab object','release grip'].includes(action.event_type)&&action.hands?.length){const select=document.createElement('select');select.setAttribute('aria-label',action.event_type==='grab object'?'Free hand for Object Grab':action.event_type==='grab'?'Free hand for Grab':'Grip to release');for(const value of action.hands){const option=document.createElement('option');option.value=value;option.textContent=value;select.appendChild(option)}row.appendChild(select);button.addEventListener('click',()=>submitGrappling(action.event_type,action.target.handle,select.value))}else if(['takedown','pin','trip'].includes(action.event_type)){const select=document.createElement('select');select.setAttribute('aria-label',action.event_type==='trip'?'Defender Trip ability':`${action.event_type} position`);const values=action.event_type==='takedown'?['prone','kneeling']:action.event_type==='pin'?['pin_top','pin_bottom']:['STR','DEX'];for(const value of values){const option=document.createElement('option');option.value=value;option.textContent=value;select.appendChild(option)}row.appendChild(select);button.addEventListener('click',()=>submitGrappling(action.event_type,action.target.handle,null,select.value))}else button.addEventListener('click',()=>submitGrappling(action.event_type,action.target.handle,hand))}if((action.name==='disarm (armed)'||action.name==='disarm (unarmed)')&&action.status==='available'&&action.target){const motion=document.createElement('select');motion.setAttribute('aria-label','Disarm attack motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);let hand=null;if(action.unarmed){hand=document.createElement('select');hand.setAttribute('aria-label','Disarm custody result');const drop=document.createElement('option');drop.value='';drop.textContent='Drop in defender hex';hand.appendChild(drop);for(const value of(action.take_hands||[])){const option=document.createElement('option');option.value=value;option.textContent=`Take in ${value}`;hand.appendChild(option)}row.appendChild(hand)}button.addEventListener('click',()=>submitDisarm(action.target.handle,motion.value,action.unarmed===true,hand?.value||null))}if(action.name==='break weapon (armed)'&&action.status==='available'&&action.target)button.addEventListener('click',()=>submitBreakWeapon(action.target.handle));if(action.name==='coup de grace'&&action.status==='available'&&action.target){const motion=document.createElement('select');motion.setAttribute('aria-label','Coup de grace weapon motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);button.addEventListener('click',()=>submitCoupDeGrace(action.target.handle,motion.value))}if(['swing at object','thrust at object','two-handed swing at object','two-handed thrust at object'].includes(action.name)&&action.status==='available'&&action.target){let weaponChoice=null;if(action.weapon_options?.length){weaponChoice=document.createElement('select');weaponChoice.setAttribute('aria-label',action.two_handed?'Held weapon for two-handed Object strike':'Held weapon for Object strike');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.duration_seconds}s`;weaponChoice.appendChild(option)}row.appendChild(weaponChoice)}button.addEventListener('click',()=>{const item=weaponChoice&&action.weapon_options[Number(weaponChoice.value)];submitObjectStrike(action.target.handle,action.motion,item?.handle,action.two_handed===true)})}if((action.name==='feint (armed)'||action.name==='feint (unarmed)')&&action.status==='available'&&action.target){const motion=document.createElement('select');motion.setAttribute('aria-label',action.unarmed?'Unarmed Feint body profile and motion':'Feint attack motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=JSON.stringify({motion:item.motion,body_region:item.body_region||null});option.textContent=`${item.body_region?item.body_region+' · ':''}${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);button.addEventListener('click',()=>{const selected=JSON.parse(motion.value);submitFeint(action.target.handle,selected.motion,action.unarmed,selected.body_region)})}if(action.name==='Pick up'&&action.status==='available'&&action.target)button.addEventListener('click',()=>submitPickup(action.target.handle));if(action.name==='Charge'&&action.status==='available'&&action.target)button.addEventListener('click',()=>submitMeleeStrike(action.target.handle,action.motion,true));if(action.name.toLowerCase().startsWith('two-handed ')&&action.name.toLowerCase().endsWith(' at being')&&action.status==='available'&&action.target&&action.weapon_options?.length){const weapon=document.createElement('select');weapon.setAttribute('aria-label','Two-handed held weapon');for(const item of action.weapon_options){const option=document.createElement('option');option.value=item.handle;option.textContent=`${item.name} · ${item.duration_seconds}s`;weapon.appendChild(option)}row.appendChild(weapon);button.addEventListener('click',()=>submitMeleeStrike(action.target.handle,action.motion,false,weapon.value,true))}if((action.name==='swing at being'||action.name==='thrust at being')&&action.status==='available'&&action.target){let weaponChoice=null;if(action.weapon_options?.length){weaponChoice=document.createElement('select');weaponChoice.setAttribute('aria-label','Held weapon and grip');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.grip} · ${item.duration_seconds}s`;weaponChoice.appendChild(option)}row.appendChild(weaponChoice)}button.addEventListener('click',()=>{const item=weaponChoice&&action.weapon_options[Number(weaponChoice.value)];submitMeleeStrike(action.target.handle,action.motion,false,item?.handle,item?.grip==='two-handed')})}if(action.name==='Dodge'&&action.status==='available'){if(action.dodge_mode==='use'&&action.target){button.addEventListener('click',()=>submitDodge(action.target.handle));}else{const timing=document.createElement('select');timing.id='dodgeTiming';timing.setAttribute('aria-label','Dodge timing points');for(const points of(action.dodge_timing||[])){const option=document.createElement('option');option.value=points;option.textContent=`${points} timing · ${(action.strategy_pool||0)-points} defense`;timing.appendChild(option)}row.appendChild(timing);button.addEventListener('click',()=>submitDodgePreparation(action.strategy_pool,Number(timing.value)))}}if(action.name==='Parry (armed)'&&action.status==='available'){const choice=document.createElement('select');choice.setAttribute('aria-label',action.parry_mode==='use'?'Retained Parry weapon':'Parry weapon and motion');for(const [index,item]of(action.parry_options||[]).entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.motion}${item.timing_seconds?` · ${item.timing_seconds}s`:''}`;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>{const item=(action.parry_options||[])[Number(choice.value)];if(!item)return;if(action.parry_mode==='use'&&action.target)submitParry({handle:action.target.handle,weapon_handle:item.weapon_handle});else submitParry({weapon_handle:item.weapon_handle,motion:item.motion})})}if(action.name==='Parry (unarmed)'&&action.status==='available'){const choice=document.createElement('select');choice.setAttribute('aria-label','Unarmed Parry hand');for(const item of(action.parry_options||[])){const option=document.createElement('option');option.value=item.hand;option.textContent=item.name;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>{if(action.parry_mode==='use'&&action.target)submitParry({handle:action.target.handle,hand:choice.value});else submitParry({hand:choice.value})})}if(action.name==='Block'&&action.status==='available'&&action.target&&action.shields?.length){const shield=document.createElement('select');shield.setAttribute('aria-label','Equipped shield');for(const item of action.shields){const option=document.createElement('option');option.value=item.handle;option.textContent=`${item.name} · size ${item.size}${item.magic_bonus?` · magic +${item.magic_bonus}`:''}`;option.dataset.magicBonus=String(item.magic_bonus??0);shield.appendChild(option)}row.appendChild(shield);const sizePoints=document.createElement('input');sizePoints.type='number';sizePoints.min='0';sizePoints.max='5';sizePoints.step='1';sizePoints.value='0';sizePoints.setAttribute('aria-label','Magic shield size points');row.appendChild(sizePoints);const timingPoints=document.createElement('input');timingPoints.type='number';timingPoints.min='0';timingPoints.max='5';timingPoints.step='1';timingPoints.value='0';timingPoints.setAttribute('aria-label','Magic shield timing points');row.appendChild(timingPoints);const syncMagicLimit=()=>{const bonus=Number(shield.selectedOptions[0]?.dataset.magicBonus||0);sizePoints.max=String(bonus);timingPoints.max=String(bonus)};shield.addEventListener('change',syncMagicLimit);syncMagicLimit();button.addEventListener('click',()=>{const bonus=Number(shield.selectedOptions[0]?.dataset.magicBonus||0),size=Number(sizePoints.value),timing=Number(timingPoints.value);if(!Number.isInteger(size)||!Number.isInteger(timing)||size<0||timing<0||size+timing>bonus){$('error').textContent=`Allocate no more than the shield's magic bonus (${bonus}).`;return}submitBlock(action.target.handle,shield.value,size,timing)})}if(action.name==='break weapon (unarmed)'&&action.status==='available'&&action.target){button.id='actionBreakWeaponUnarmed';button.addEventListener('click',()=>submitBreakWeapon(action.target.handle,true))}if(action.name==='Yield'&&action.status==='available'&&action.target)button.addEventListener('click',()=>submitYield(action.target.handle));if(action.name==='Run')button.id='actionRun';if((action.name==='Change facing'||action.name==='Change posture')&&action.status==='available'&&action.choices?.length){const choice=document.createElement('select');choice.setAttribute('aria-label',action.name==='Change facing'?'New facing':'New posture');for(const item of action.choices){const option=document.createElement('option');option.value=String(item.value);option.textContent=item.label;choice.appendChild(option)}row.appendChild(choice);button.id=action.name==='Change facing'?'actionChangeFacing':'actionChangePosture';button.addEventListener('click',()=>submitInSituPosition(action.name.toLowerCase(),action.name==='Change facing'?Number(choice.value):choice.value))}if(action.name==='Touch')button.id='actionTouch';if(action.name==='feint (armed)'||action.name==='feint (unarmed)')button.id='actionFeint';if(action.name==='coup de grace')button.id='actionCoupDeGrace';if(action.name==='swing at object')button.id='actionObjectSwing';if(action.name==='thrust at object')button.id='actionObjectThrust';if(action.name==='Pick up')button.id='actionPickup';if(action.name==='swing at being')button.id='actionMeleeSwing';if(action.name==='thrust at being')button.id='actionMeleeThrust';if(action.name==='Dodge')button.id='actionDodge';if(action.name==='Parry (armed)')button.id='actionParry';if(action.name==='Parry (unarmed)')button.id='actionParryUnarmed';if(action.name==='Block')button.id='actionBlock';if(action.name==='Yield')button.id='actionYield';if(action.action_id==='draw'){button.id='actionReadyWeapon';if(action.target&&action.hands&&action.hands.length){const hand=document.createElement('select');hand.id='readyWeaponHand';hand.setAttribute('aria-label','Free native hand');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.addEventListener('click',()=>submitReadyWeapon(action.target.handle,hand.value))}}if((action.name.toLowerCase()==='don shield'||action.name.toLowerCase()==='remove shield')&&action.status==='available'&&action.target&&action.hands?.length){const hand=document.createElement('select');hand.setAttribute('aria-label',action.name==='don shield'?'Hand to don shield':'Hand to remove shield');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.addEventListener('click',()=>submitShieldEquipment(action.target.handle,hand.value,action.operation))}if((action.name==='Plant Tower Shield'||action.name==='Orient Tower Shield')&&action.status==='available'&&action.target&&action.facings?.length){const facing=document.createElement('select');facing.setAttribute('aria-label','Tower shield facing');for(const row of action.facings){const option=document.createElement('option');option.value=String(row.facing);option.textContent=`${row.label} · heading ${row.facing}`;facing.appendChild(option)}row.appendChild(facing);button.addEventListener('click',()=>submitShieldEquipment(action.target.handle,null,action.operation,Number(facing.value)))}if(action.action_id==='load-crossbow'&&action.status==='available'&&action.load_options?.length){const choice=document.createElement('select');choice.setAttribute('aria-label','Repeating crossbow to load');for(const item of action.load_options){const option=document.createElement('option');option.value=item.launcher_handle;option.textContent=`${item.launcher_name||action.target?.name||'Repeating crossbow'} · ${item.duration_seconds}s`;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>submitReadyPreparation(choice.value,'reload',null,0,0))}if(action.action_id==='nock'&&action.status==='available'&&action.nock_options?.length){const choice=document.createElement('select');choice.setAttribute('aria-label','Bow and held arrow to nock');for(const[index,item]of action.nock_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.launcher_name} · ${item.ammunition_name} · ${item.duration_seconds}s`;choice.appendChild(option)}row.appendChild(choice);const timing=document.createElement('input');timing.type='number';timing.min='0';timing.step='1';timing.value='0';timing.setAttribute('aria-label','Nock timing points');const syncTiming=()=>timing.max=String(action.nock_options[Number(choice.value)]?.timing_strategy_pool??0);choice.addEventListener('change',syncTiming);syncTiming();row.appendChild(timing);button.id='actionNock';button.addEventListener('click',()=>{const item=action.nock_options[Number(choice.value)];submitReadyPreparation(item.launcher_handle,'nock',item.ammunition_handle,Number(timing.value),item.timing_strategy_pool??0)})}if(action.action_id==='drop'&&action.status==='available'&&action.target){button.id='actionDrop';button.addEventListener('click',()=>submitDrop(action.target.handle))}if(action.action_id==='regrip'&&action.status==='available'&&action.target&&action.hands?.length){const hand=document.createElement('select');hand.setAttribute('aria-label','Destination hand for Regrip');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.id='actionRegrip';button.addEventListener('click',()=>submitRegrip(action.target.handle,hand.value))}if(action.name.toLowerCase()==='ready object'){button.id='actionReadyPreparation';if(action.target&&action.motions?.length){const motion=document.createElement('select');motion.id='readyPreparationMotion';motion.setAttribute('aria-label','Weapon motion to ready');for(const item of action.motions){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);const ammunition=document.createElement('select');ammunition.setAttribute('aria-label','Held arrow to nock');const timing=document.createElement('input');timing.type='number';timing.min='0';timing.step='1';timing.value='0';timing.setAttribute('aria-label','Nock timing points');const syncAmmunition=()=>{const selected=action.motions.find(item=>item.motion===motion.value);ammunition.replaceChildren();for(const item of(selected?.ammunition||[])){const option=document.createElement('option');option.value=item.handle;option.textContent=item.name;ammunition.appendChild(option)}ammunition.hidden=!((selected?.ammunition||[]).length);timing.max=String(selected?.timing_strategy_pool??0);timing.hidden=motion.value!=='nock'};motion.addEventListener('change',syncAmmunition);syncAmmunition();row.appendChild(ammunition);row.appendChild(timing);button.addEventListener('click',()=>{const selected=action.motions.find(item=>item.motion===motion.value);submitReadyPreparation(action.target.handle,motion.value,['nock','load'].includes(motion.value)?ammunition.value:null,Number(timing.value),selected?.timing_strategy_pool??0)})}}if(action.name.toLowerCase()==='delay'){button.id='actionDelay';const defense=document.createElement('input');defense.type='number';defense.min='0';defense.step='1';defense.value=String(action.defense_default??0);defense.setAttribute('aria-label','Delay defense allocation');row.appendChild(defense);button.addEventListener('click',()=>submitDelay(Number(defense.value)))}row.appendChild(button);const status=document.createElement('span');status.className=`action-status ${action.status}`;status.textContent=action.status.replace('_',' ');row.appendChild(status);const reason=document.createElement('span');reason.className='action-reason';reason.textContent=action.reason;row.appendChild(reason);if((action.name==='Pick up'||action.name==='Grab held Object'||action.name==='Wrest'||action.action_id==='draw'||action.name==='feint (armed)'||action.name==='feint (unarmed)'||action.name==='swing at being'||action.name==='thrust at being'||action.name==='touch being'||action.name==='Multiple Touch'||action.name==='Multiple Grapple + Break hold'||action.name==='Dodge')&&action.target){const target=document.createElement('span');target.className='action-target';target.textContent=`Target: ${conciseEntityLabel(action.target)}`;row.appendChild(target)}list.appendChild(row)}applyActionFilter();details.appendChild(list);$('dialogBody').appendChild(details);renderActionProgramComposer(catalog)}
function submitPickup(handle){const sequence=traceUI('pickup_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/pickup',{handle},sequence));$('error').textContent='Native Pick up Choice accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDrop(handle){const sequence=traceUI('drop_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/drop',{handle},sequence));$('error').textContent='Native one-second Drop accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitRegrip(handle,hand){const sequence=traceUI('regrip_clicked',{hand});return serializeMutation(async()=>{try{show(await req('/api/generated/regrip',{handle,hand},sequence));$('error').textContent='Native one-second Regrip accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitReadyWeapon(handle,hand){const sequence=traceUI('ready_weapon_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/ready-weapon',{handle,hand},sequence));$('error').textContent=`Native weapon draw Choice accepted for ${hand}; advance two seconds to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitShieldEquipment(handle,hand,operation,facing=null){const sequence=traceUI('shield_equipment_clicked',{operation,hand,facing});return serializeMutation(async()=>{try{show(await req('/api/generated/shield-equipment',{handle,hand,operation,facing},sequence));$('error').textContent=operation==='plant'||operation==='orient'?`Native tower-shield ${operation} accepted for 2 seconds; advance to resolve.`:`Native ${operation} Shield Choice accepted for ${hand}; advance its adopted timing to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitReadyPreparation(handle,motion,ammunition_handle=null,timing=0,timing_pool=0){if(motion==='nock'&&(!Number.isInteger(timing)||timing<0||timing>timing_pool)){$('error').textContent='Enter a whole Nock timing allocation within the displayed available pool.';return}const sequence=traceUI('ready_preparation_clicked',{motion,timing});return serializeMutation(async()=>{try{show(await req('/api/generated/ready-preparation',{handle,motion,...(ammunition_handle?{ammunition_handle}:{}),...(motion==='nock'?{strategy:{timing}}:{})},sequence));$('error').textContent=`Native Ready for ${motion} accepted; advance its preparation time to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDelay(defense){const sequence=traceUI('delay_clicked',{defense});return serializeMutation(async()=>{try{show(await req('/api/generated/delay',{defense},sequence));$('error').textContent=`Native Delay accepted with defense allocation ${defense}; advance one second to choose again.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitShieldAllocation(shield_handle,attack_handles,attack_allocations=null){const sequence=traceUI('passive_shield_allocation_clicked',{count:attack_handles.length});return serializeMutation(async()=>{try{const payload={shield_handle,attack_handles};if(attack_allocations)payload.attack_allocations=attack_allocations;show(await req('/api/generated/shield-allocation',payload,sequence));$('error').textContent='Prior-round-observed passive shield coverage recorded; no Action time or capacity was used.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitSpot(){return submitDiscovery('spot')}
function submitDiscovery(sense){const sequence=traceUI(`${sense}_clicked`);return serializeMutation(async()=>{try{show(await req('/api/generated/'+sense,{sense},sequence));$('error').textContent=`Native target-free six-second ${sense[0].toUpperCase()+sense.slice(1)} Choice accepted.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMeleeStrike(handle,motion,charge=false,weaponHandle=null,twoHanded=false,shieldBash=false){const sequence=traceUI('melee_strike_clicked'),payload={handle,motion};if(charge)payload.charge=true;if(weaponHandle)payload.weapon_handle=weaponHandle;if(twoHanded)payload.two_handed=true;if(shieldBash)payload.shield_bash=true;return serializeMutation(async()=>{try{show(await req('/api/generated/melee-strike',payload,sequence));$('error').textContent=charge?`Native Dagger Charge ${motion} Choice accepted; its relative speed and reach resolve from the movement snapshot.`:`Native Dagger ${motion} Choice accepted; advance to its native resolution boundary.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitGrappling(action,handle,hand=null,position=null,exitCell=null){const sequence=traceUI('physical_contact_action_clicked',{action});return serializeMutation(async()=>{try{const payload={action,handle};if(hand)payload.hand=hand;if(position)payload.position=position;if(exitCell)payload.exit_cell=exitCell;show(await req('/api/generated/grappling',payload,sequence));$('error').textContent=`Native ${action} Choice accepted; advance its adopted timing to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function cancelContactAction(){const sequence=traceUI('physical_contact_action_cancelled');return serializeMutation(async()=>{try{show(await req('/api/generated/cancel-contact',{},sequence));$('error').textContent='Pending contact Action cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitTouch(handle){const sequence=traceUI('touch_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/touch',{handle},sequence));$('error').textContent='Native one-second opposed Touch Choice accepted; advance to its native boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitInSituPosition(action,value){const sequence=traceUI('in_situ_position_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/in-situ-position',{action,value},sequence));$('error').textContent=`Native one-second ${action} accepted; advance one second to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMultipleTouch(handle,priorityText){const priorities=priorityText.split(',').map(Number);const sequence=traceUI('multiple_touch_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-touch',{handle,priorities},sequence));$('error').textContent='Ordered two-Touch Multiple-action program accepted; it repeats each completed cycle until cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMultipleGrappleBreak(handle,orderText,priorityText){const priorities=priorityText.split(',').map(Number),actions=orderText.split(',');const sequence=traceUI('multiple_contact_program_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-contact',{handle,actions,priorities},sequence));$('error').textContent='Ordered Grapple + Break-hold Multiple-action program accepted with native six-second and one-second timings.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function abortMultipleAction(){const sequence=traceUI('multiple_action_aborted');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-actions/abort',{},sequence));$('error').textContent='Your ordered Action program was cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDisarm(handle,motion,unarmed=false,hand=null){const sequence=traceUI('disarm_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/disarm',{handle,motion,unarmed,...(hand?{hand}:{})},sequence));$('error').textContent='Native Disarm Choice accepted; advance through its adopted timing.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDisarmLanding(handle,column,row){const sequence=traceUI('disarm_landing_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/disarm-landing',{handle,column,row},sequence));$('error').textContent='The exact Weapon was released into the selected clear hex.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitBreakWeapon(handle,unarmed=false){const sequence=traceUI('break_weapon_clicked');return serializeMutation(async()=>{try{show(await req(unarmed?'/api/generated/break-weapon-unarmed':'/api/generated/break-weapon',{handle},sequence));$('error').textContent='Native Break weapon Choice accepted; advance to its pre-attack boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitObjectStrike(handle,motion,weaponHandle=null,twoHanded=false){const sequence=traceUI('object_strike_clicked'),payload={handle,motion,two_handed:twoHanded};if(weaponHandle)payload.weapon_handle=weaponHandle;return serializeMutation(async()=>{try{show(await req('/api/generated/object-strike',payload,sequence));$('error').textContent=`Native Object ${motion} Choice accepted; advance to its weapon-timing boundary.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitCoupDeGrace(handle,motion){const sequence=traceUI('coup_de_grace_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/coup-de-grace',{handle,motion},sequence));$('error').textContent='Native Coup de grace accepted; advance through the weapon timing.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitFeint(handle,motion,unarmed=false,body_region=null){const sequence=traceUI('feint_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/feint',{handle,motion,unarmed,body_region},sequence));$('error').textContent='Native Feint Choice accepted; advance through its half-timing boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDodgePreparation(pool,timing){const sequence=traceUI('dodge_prepare_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/dodge',{defense:pool-timing,timing},sequence));$('error').textContent='Native Dodge preparation accepted; it becomes ready at its native boundary and remains available until committed.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDodge(handle){const sequence=traceUI('dodge_committed_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/dodge',{handle},sequence));$('error').textContent='Retained native Dodge assigned before the attack outcome; the ordinary attack roll determines its result.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitParry(payload){const sequence=traceUI('parry_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/parry',payload,sequence));$('error').textContent=payload.handle?'Retained native Parry assigned before the attack outcome.':'Native target-free Parry preparation accepted.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitBlock(handle,shieldHandle,size_points=0,timing_points=0){const sequence=traceUI('block_clicked',{size_points,timing_points});return serializeMutation(async()=>{try{show(await req('/api/generated/block',{handle,shield_handle:shieldHandle,size_points,timing_points},sequence));$('error').textContent='Native shield Block accepted; it resolves with the observed strike.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitYield(handle){const sequence=traceUI('yield_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/yield',{handle},sequence));$('error').textContent='Native one-second Yield accepted with the selected movement-away destination.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function chooseRunAction(){const sequence=traceUI('run_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/run',{},sequence));$('error').textContent='Native Run Choice accepted; Encounter activated.'}catch(error){$('error').textContent=error.message;await refresh()}})}
$('startEncounter').onclick=chooseRunAction;
function renderPopup(s){const body=$('dialogBody');body.replaceChildren();if(popupKind==='hex'){renderHexPopup(s);return}if(popupKind==='character'&&s.character){$('dialogTitle').textContent=s.character.identity.display_name;renderCharacterSheet(s.character,s.action_catalog);if(s.grappling_action?.status==='executing'||s.touch_action?.status==='executing'){const cancel=document.createElement('button');cancel.type='button';cancel.id='cancelContactAction';cancel.textContent='Cancel pending contact Action';cancel.addEventListener('click',cancelContactAction);body.appendChild(cancel)}renderNPCSpecification(s.character.npcgen_specification);return}const e=s.selected_entity;if(popupKind!=='entity'||!e){closeEntityPopup();return}if(e.category==='being'&&s.selected_being){$('dialogTitle').textContent=e.name;renderCharacterSheet(s.selected_being,null);renderActionSelector(s.action_catalog,`Your Actions targeting ${e.name}`);return}$('dialogTitle').textContent=conciseEntityLabel(e).split(' · ')[0];const addField=(label,value)=>{const p=document.createElement('p');p.textContent=`${label}: ${value}`;body.appendChild(p)};addField('Name',e.name);addField('Type',e.type);addField('Entity',e.category==='being'?'Being':'Object');addField('State',e.present_state);if(e.position_meters)addField('Position',`(${e.position_meters.x}, ${e.position_meters.y}, ${e.position_meters.z}) m`);if(e.observed_motion_interval){const m=e.observed_motion_interval;addField('Observed motion',`during ${m[0]}–${m[1]} s · (${m[2]}, ${m[3]}, ${m[4]}) m/s`)}else{addField('Observed motion','No movement sample recorded')};if(e.cell)addField('Hex',`(${e.cell.column}, ${e.cell.row})`);if(e.category==='object'){addField('Equipment status',e.equipment_status||e.present_state);if(e.projectile){addField('Observed flight status',e.projectile.status);if(e.projectile.outcome)addField('Observed projectile outcome',e.projectile.outcome)}addField('Weight','Unavailable from observer evidence')}const editor=document.createElement('div');editor.className='row';const label=document.createElement('label');label.textContent='Display name';const input=document.createElement('input');input.id='entityName';input.maxLength=40;input.value=e.name;label.appendChild(input);const rename=document.createElement('button');rename.id='renameEntity';rename.type='button';rename.textContent='Apply display name';rename.addEventListener('click',async()=>{const sequence=traceUI('rename_entity_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/rename-entity',{handle:e.handle,name:input.value},sequence));$('error').textContent='Display name updated for this Arena session.'}catch(error){$('error').textContent=error.message;await refresh()}})});editor.append(label,rename);body.appendChild(editor);if(e.category==='object'){const pickup=document.createElement('button');pickup.id='pickup';pickup.type='button';pickup.textContent='Pick up';pickup.disabled=!e.pickup_available;pickup.title=e.pickup_available?'':e.pickup_unavailable_reason;pickup.addEventListener('click',()=>submitPickup(e.handle));body.appendChild(pickup);const status=document.createElement('p');status.id='pickupStatus';status.textContent=e.pickup_unavailable_reason;body.appendChild(status)}if(e.category==='object'&&e.present_state==='carried'&&(/held in (left|right) hand|readied|held shield/.test(e.equipment_status||''))){const drop=document.createElement('button');drop.id='drop';drop.type='button';drop.textContent='Drop';drop.addEventListener('click',()=>submitDrop(e.handle));body.appendChild(drop);const held=(e.equipment_status||'').match(/held in (left|right) hand/);if(held){const destination=document.createElement('select');destination.id='regripHand';destination.setAttribute('aria-label','Destination hand for Regrip');for(const hand of ['left hand','right hand'])if(hand!==`${held[1]} hand`){const option=document.createElement('option');option.value=hand;option.textContent=hand;destination.appendChild(option)}const regrip=document.createElement('button');regrip.id='regrip';regrip.type='button';regrip.textContent='Regrip';regrip.title='Same-Being hand transfer · 1 second';regrip.addEventListener('click',()=>submitRegrip(e.handle,destination.value));body.append(destination,regrip)}}renderActionSelector(s.action_catalog,`Your Actions using ${e.name}`)}
function renderDiscoveryControls(s){for(const sense of ['search','listen']){const button=$(sense);button.disabled=!s[sense+'_available'];button.textContent=s[sense+'_available']?sense[0].toUpperCase()+sense.slice(1)+' (6 s)':sense[0].toUpperCase()+sense.slice(1)+' unavailable';button.title=s[sense+'_reason']||'Native target-free discovery Action.'}}
function show(s){renderEntities(s);renderObservationHistory(s);renderDiscoveryControls(s);const active=s.state==='active';$('encounterTitle').textContent=active?s.encounter_name:'No active Encounter';$('clock').textContent=active?'Native Encounter time: '+s.time_seconds+' seconds':'Time: —';$('encounterName').disabled=!active;$('playerName').disabled=!active;$('saveEncounterName').disabled=!active;$('savePlayerName').disabled=!active;$('advance').disabled=!s.advance_available;$('pauseAction').disabled=!s.pause_available;$('resumeAction').disabled=!s.resume_available;$('rate').disabled=!s.movement_available;$('facingPolicy').disabled=!s.movement_available;$('stop').disabled=!s.movement_plan;if(active){$('encounterName').value=s.encounter_name;$('playerName').value=s.player.name;const p=s.player.position_meters,cell=s.player.cell;$('player').textContent=(s.encounter_mode==='arena_vs_arena'?'Being A: ':'You: ')+s.player.name;$('entitiesHeading').textContent=s.encounter_mode==='arena_vs_arena'?'Being A observer evidence':'Visible entities'+' · '+s.player.posture+' · facing '+s.player.hex_facing+' / 12 · '+(cell?('hex ('+cell.column+', '+cell.row+')'):'outside map footprint')+' · native position ('+p.x+', '+p.y+', '+p.z+') m'+((s.contact_status||[]).length?' · '+s.contact_status.join('; ')+(s.contact_check_seconds!==null?' · next contact check in '+s.contact_check_seconds+' s':''):'');$('movementStatus').textContent=s.movement_plan?'Destination hex ('+s.movement_plan.destination_cell.column+', '+s.movement_plan.destination_cell.row+') · '+s.movement_plan.rate+' · '+s.movement_plan.facing_policy+' · '+s.movement_plan.remaining_distance_meters+' m remaining · '+s.movement_outcome:(s.movement_available?'Click a hex to choose a destination.':s.movement_reason);$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent=s.spot_available?'Spot (6 s)':'Spot unavailable';$('spot').title=s.spot_reason;const contactAction=[s.touch_action,s.grappling_action].filter(Boolean).reduce((latest,row)=>!latest||(row.end_time||0)>(latest.end_time||0)?row:latest,null);const playerActionMessage=s.paused_action?`${s.paused_action.name} paused with ${s.paused_action.seconds_remaining} seconds remaining.`:contactAction?(contactAction.status==='completed'?contactAction.name+' resolved: '+contactAction.outcome+'.':contactAction.name+' accepted; '+contactAction.seconds_remaining+' seconds remaining.'):s.feint_action?(s.feint_action.status==='completed'?'Feint resolved: '+s.feint_action.outcome+'.':'Native Feint Choice accepted; '+s.feint_action.seconds_remaining+' seconds remaining.'):s.coup_de_grace_action?(s.coup_de_grace_action.status==='completed'?'Coup de grace resolved: '+s.coup_de_grace_action.outcome+'.':'Native Coup de grace accepted; '+s.coup_de_grace_action.seconds_remaining+' seconds remaining.'):s.object_strike_action?(s.object_strike_action.status==='completed'?'Strike an object resolved: '+s.object_strike_action.outcome+'.':'Native Strike an object accepted; '+s.object_strike_action.seconds_remaining+' seconds remaining.'):s.disarm_action?(s.disarm_action.status==='completed'?'Disarm resolved: '+s.disarm_action.outcome+(s.disarm_action.margin===undefined?'':` · margin ${s.disarm_action.margin}, maximum ${s.disarm_action.maximum_landing_hexes} hexes`)+'.':'Native Disarm accepted; '+s.disarm_action.seconds_remaining+' seconds remaining.'):s.melee_action?(s.melee_action.status==='completed'?s.melee_action.name+(s.melee_action.weapon_name?' · '+s.melee_action.weapon_name:'')+' '+(s.melee_action.result_label||s.melee_action.outcome)+(s.melee_action.damage_committed?'; native damage committed':'')+' after '+s.melee_action.duration_seconds+' seconds.':s.melee_action.name+' accepted; '+s.melee_action.seconds_remaining+' seconds remaining.'):s.ready_weapon_action?(s.ready_weapon_action.status==='completed'?s.ready_weapon_action.name+' resolved: '+s.ready_weapon_action.outcome+'.':'Native '+s.ready_weapon_action.name+' Choice accepted; awaiting '+({1:'one',2:'two'}[s.ready_weapon_action.seconds_remaining]||s.ready_weapon_action.seconds_remaining)+' seconds.'):s.ready_preparation_action?(s.ready_preparation_action.status==='completed'?'Ready for '+s.ready_preparation_action.motion+' resolved: '+s.ready_preparation_action.outcome+'.':'Native Ready for '+s.ready_preparation_action.motion+' accepted; '+s.ready_preparation_action.seconds_remaining+' seconds remaining.'):s.pickup_action?(s.pickup_action.status==='completed'?'Pick up resolved: '+s.pickup_action.outcome+'.':'Native Pick up Choice accepted; '+s.pickup_action.seconds_remaining+' seconds remaining.'):s.delay_action?(s.delay_action.status==='completed'?'Delay resolved; selected defense remains active.':'Native Delay accepted; '+s.delay_action.seconds_remaining+' seconds remaining.'):(s.player_action?(s.player_action.status==='completed'?'Run resolved: '+s.player_action.outcome+'.':'Run Choice accepted; awaiting one native second.'):'Movement activation creates no Action or Choice; choose an Action from the character popup.');const opponentActionMessage=s.opponent_melee_action?(s.opponent_melee_action.status==='completed'?'Opponent '+s.opponent_melee_action.name+' resolved: '+s.opponent_melee_action.outcome+' after '+s.opponent_melee_action.duration_seconds+' seconds.':s.opponent_melee_action.status==='executing'?'Opponent '+s.opponent_melee_action.name+' is underway; '+s.opponent_melee_action.seconds_remaining+' seconds remaining.':'Opponent '+s.opponent_melee_action.name+' was cancelled.'):s.opponent_activity==='approaching'?'Opponent is approaching.':s.opponent_activity==='attack opportunity'?'Opponent has a Thrust opportunity.':'';const defenseMessage=s.defense_action?(s.defense_action.status==='completed'?s.defense_action.name+' resolved: '+s.defense_action.outcome+'.':s.defense_action.name+' '+s.defense_action.status+'; native impact in '+s.defense_action.seconds_remaining+' seconds.'):'',opponentDefenseMessage=s.opponent_defense_action?(s.opponent_defense_action.status==='completed'?'Opponent '+s.opponent_defense_action.name+' resolved: '+s.opponent_defense_action.outcome+'.':'Opponent '+s.opponent_defense_action.name+' '+s.opponent_defense_action.status+'; impact in '+s.opponent_defense_action.seconds_remaining+' seconds.'):'';const spotActionMessage=s.spot_action?(s.spot_action.status==='available'?'':s.spot_action.status==='completed'?'Spot resolved: '+s.spot_action.outcome+'.':s.spot_action.status==='executing'?'Native Spot is underway; '+s.spot_action.seconds_remaining+' seconds remain.':'Native Spot was cancelled.'):'';const discoveryActionMessage=Object.values(s.discovery_actions||{}).filter(a=>a.name!=='Spot'&&a.status!=='available').map(a=>a.status==='completed'?a.name+' resolved: '+a.outcome+'.':a.name+' underway; '+a.seconds_remaining+' seconds remain.').join(' ');const programMessage=(s.action_programs||[]).map(p=>`${p.status} ordered program · `+p.components.map(c=>`${c.order}. ${c.name}${c.target_name?` → ${c.target_name}`:''} [${c.start_seconds}–${c.end_seconds}s; ${c.seconds_remaining}s left; priority ${c.priority_penalty??'—'}; atk ${c.resources.attack}/def ${c.resources.defense}/timing ${c.resources.timing}/damage ${c.resources.extra_damage}]`).join('; ')).join(' · ');$('actionResult').textContent=[playerActionMessage,spotActionMessage,discoveryActionMessage,programMessage,defenseMessage,opponentActionMessage,opponentDefenseMessage].filter(Boolean).join(' · ');}else{$('player').textContent='';$('movementStatus').textContent='';$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent=s.spot_available?'Spot (6 s)':'Spot unavailable';$('spot').title=s.spot_reason;$('actionResult').textContent='Generate an Encounter to begin.';$('encounterName').value='';$('playerName').value='';}draw(s);if(popupKind){if(popupKind==='entity'&&!s.selected_entity){closeEntityPopup();return}renderPopup(s)}}
const showBase=show;const renderState=s=>{$('startEncounter').hidden=!s.run_available;showBase(s)};let currentView=null,viewRevision=0,refreshGeneration=0,mutationQueue=Promise.resolve(),pendingOptionUpdates=0,planUpdateFailure=null;
function updateMovementStatus(note=''){if(!currentView||currentView.state!=='active')return;const plan=currentView.movement_plan,selectedRate=$('rate').value,selectedPolicy=$('facingPolicy').value;if(plan){const selected=`selected ${selectedRate}/${selectedPolicy}`,accepted=`server accepted ${plan.rate}/${plan.facing_policy}`;const differs=selectedRate!==plan.rate||selectedPolicy!==plan.facing_policy;$('movementStatus').textContent=`Destination (${plan.destination_cell.column}, ${plan.destination_cell.row}) · ${accepted} · ${plan.remaining_distance_meters} m remaining · ${selected}${differs?' (not yet accepted)':''}${pendingOptionUpdates?' · update pending':''}${note?' · '+note:''}`;}else if(currentView.movement_outcome==='already_at_destination')$('movementStatus').textContent='Already at that hex center. Choose a different destination.';else if(currentView.movement_outcome==='stopped')$('movementStatus').textContent='Movement stopped at the committed position. Choose a destination to continue.';else if(currentView.movement_outcome==='arrived')$('movementStatus').textContent='Destination reached at the committed native position.';else $('movementStatus').textContent=currentView.movement_available?`No accepted plan. Selected ${selectedRate}/${selectedPolicy}; choose a destination.`:currentView.movement_reason;}
const hideControlLabel=(id,hidden)=>{const element=$(id);element.hidden=hidden;if(element.parentElement)element.parentElement.hidden=hidden};
show=function(s){currentView=s;viewRevision++;const sp=s.spectator_projection;$('spectatorStatus').textContent=sp?`${sp.label}. Being A: ${sp.strategies['Being A']}; Being B: ${sp.strategies['Being B']}. `+(sp.chronology.length?sp.chronology.map(a=>`${a.actor} ${a.action} ${a.outcome} at ${a.end_seconds}s${a.damage?`; ${a.damage} native damage`:''}`).join(' · '):'No committed Arena Actions yet.'):'';const active=s.state==='active';if(active){$('encounterMode').value=s.encounter_mode;$('strategyA').value=s.arena_strategies?.[0]||'none';$('strategyB').value=s.arena_strategies?.[1]||'none';$('opponentStrategy').value=s.opponent_strategy||'none';}$('generateSection').hidden=active;$('encounterSection').hidden=!active;$('visibleEntitiesSection').hidden=!active;$('observationHistorySection').hidden=!active;$('newEncounter').hidden=!active;$('groundProfile').disabled=active;$('groundProfileFile').disabled=active;$('equipmentMode').disabled=active;$('opponentStrategy').disabled=active;$('encounterMode').disabled=active;$('strategyA').disabled=active;$('strategyB').disabled=active;$('opponentStrategyLabel').hidden=$('encounterMode').value==='arena_vs_arena';$('strategyALabel').hidden=$('encounterMode').value!=='arena_vs_arena';$('strategyBLabel').hidden=$('encounterMode').value!=='arena_vs_arena';$('autoAdvance').hidden=!active||s.encounter_mode!=='arena_vs_arena';$('spectatorPause').hidden=!active||s.encounter_mode!=='arena_vs_arena';const manual=s.manual_controls_available!==false;hideControlLabel('rate',!manual);hideControlLabel('facingPolicy',!manual);$('stop').hidden=!manual;$('pauseAction').hidden=!manual;$('resumeAction').hidden=!manual;hideControlLabel('playerName',!manual);$('savePlayerName').hidden=!manual;$('playableScenario').disabled=active;$('rootSeed').disabled=active;$('scenarioControl').hidden=!s.playable_scenario_available;$('scenarioProvenance').hidden=!s.playable_scenario_available||$('playableScenario').value!=='ordinary-dagger-draw';$('playerSize').disabled=active;$('opponentSize').disabled=active;if(!active){$('playableScenario').value='';$('equipmentMode').value='equipped';$('opponentStrategy').value='attack_only';$('encounterMode').value='player_vs_arena';$('strategyA').value='attack_only';$('strategyB').value='defense_only';$('opponentStrategyLabel').hidden=false;$('strategyALabel').hidden=true;$('strategyBLabel').hidden=true;}$('saveFile').disabled=!(active&&s.save_available);$('loadFile').disabled=!s.load_available;renderState(s);updateMovementStatus();renderDisarmLanding(s)};
function serializeMutation(operation){const result=mutationQueue.then(operation,operation);mutationQueue=result.catch(()=>{});return result}
function renderDisarmLanding(s){const box=$('disarmLanding'),choice=s.disarm_landing_choice;box.hidden=!choice;if(!choice)return;const select=$('disarmLandingCell');select.replaceChildren();for(const cell of choice.cells||[]){const option=document.createElement('option');option.value=JSON.stringify(cell);option.textContent=`Hex (${cell.column}, ${cell.row})`;select.appendChild(option)}$('chooseDisarmLanding').disabled=!(choice.cells||[]).length;$('chooseDisarmLanding').title=choice.cells?.length?'':'No clear represented hex is within the rolled limit.';$('chooseDisarmLanding').onclick=()=>{const cell=select.value?JSON.parse(select.value):null;if(cell)submitDisarmLanding(choice.handle,cell.column,cell.row)}}
async function refresh(){const revision=viewRevision,generation=++refreshGeneration;const state=await req('/api/generated/state');if(revision===viewRevision&&generation===refreshGeneration)show(state)}
async function updatePlanFromSelection(sequence,rate,policy){pendingOptionUpdates++;updateMovementStatus();return serializeMutation(async()=>{try{const plan=currentView&&currentView.movement_plan;if(!plan){planUpdateFailure=null;return}const cell=plan.destination_cell;const state=await req('/api/generated/destination',{...cell,rate,facing_policy:policy},sequence);show(state);planUpdateFailure=null;$('error').textContent=`Movement plan accepted: ${state.movement_plan.rate}/${state.movement_plan.facing_policy}. Native movement limits still apply.`;}catch(error){try{const state=await req('/api/generated/state');show(state)}catch(_){}const plan=currentView&&currentView.movement_plan;planUpdateFailure=true;$('error').textContent=plan?`Plan update refused: ${error.message} Server plan remains ${plan.rate}/${plan.facing_policy}. Advance is held until a plan update succeeds or you choose another destination.`:`Plan update refused: ${error.message}`;}finally{pendingOptionUpdates--;updateMovementStatus()}})}
function optionChanged(event,detail){const sequence=traceUI(event,detail);const rate=$('rate').value,policy=$('facingPolicy').value;updateMovementStatus();return updatePlanFromSelection(sequence,rate,policy).catch(error=>{$('error').textContent=error.message})}
$('rate').addEventListener('change',()=>optionChanged('rate_selected',{rate:$('rate').value}));$('facingPolicy').addEventListener('change',()=>optionChanged('facing_policy_selected',{facing_policy:$('facingPolicy').value}));
$('encounterMode').addEventListener('change',()=>{const aa=$('encounterMode').value==='arena_vs_arena';$('opponentStrategyLabel').hidden=aa;$('strategyALabel').hidden=!aa;$('strategyBLabel').hidden=!aa});
$('playableScenario').addEventListener('change',()=>{const selected=$('playableScenario').value,draw=selected==='ordinary-dagger-draw',spot=selected==='arena-spot-demo',archery=selected.startsWith('physical-archery-'),deflect=selected==='physical-projectile-deflect-demo';$('scenarioProvenance').hidden=!selected;if(draw)$('scenarioProvenance').textContent='Opt-in scenario authors a worn sheath and free right hand before publication.';else if(spot)$('scenarioProvenance').textContent='Opt-in discovery fixture authors one target Sphere and an opaque screen before observer evidence is initialized; no geometry is inferred for generated Beings.';else if(archery)$('scenarioProvenance').textContent='Opt-in archery loadout creates one held native launcher and compatible carried missiles before publication; the repeating-crossbow case starts with six loaded bolts and six reload bolts. The rules and performance values remain a pending proposal.';else if(deflect)$('scenarioProvenance').textContent='Opt-in generated Arena practice authors one native Unarmed skill rank for the able unequipped player, kneels them, and gives the generated opponent a held native Dagger. The Arena schedules a normal native Throw Action; trajectory, interception, direction and contact use ordinary Encounter resolution.';$('equipmentMode').value=(draw||archery||deflect)?'unequipped':'equipped';$('opponentStrategy').value=(draw||spot||archery||deflect)?'none':'attack_only';});
$('generate').onclick=async()=>{const sequence=traceUI('generate_clicked');$('error').textContent='Generating…';await serializeMutation(async()=>{try{show(await req('/api/generated/generate',{starting_experience:$('xp').value,width_cells:$('width').value,height_cells:$('height').value,equipment_mode:$('equipmentMode').value,opponent_strategy:$('opponentStrategy').value,encounter_mode:$('encounterMode').value,strategy_a:$('strategyA').value,strategy_b:$('strategyB').value,authored_scenario:$('playableScenario').value||null,root_seed:$('rootSeed').value||undefined,size_categories:{player:$('playerSize').value||null,opponent:$('opponentSize').value||null}},sequence));planUpdateFailure=null;$('error').textContent='Encounter generated with native starting equipment at time zero.'}catch(error){$('error').textContent=error.message;await refresh()}})};
$('saveFile').onclick=async()=>{const sequence=traceUI('save_encounter_clicked');await serializeMutation(async()=>{try{const response=await fetch('/api/generated/save');if(!response.ok){const data=await response.json();throw Error(data.error||('HTTP '+response.status))}const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='universe-arena.uarena';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),0);$('error').textContent='Encounter downloaded as a portable native save archive.'}catch(error){$('error').textContent=error.message}})};
$('loadFile').onclick=()=>$('saveFileInput').click();
$('newEncounter').onclick=async()=>{if(!window.confirm('Start a new Encounter? The active Arena will be discarded. Save it first if you want to keep it.'))return;await serializeMutation(async()=>{try{show(await req('/api/generated/new',{},traceUI('new_encounter_clicked')));$('error').textContent='Ready to generate a new Encounter.'}catch(error){$('error').textContent=error.message}})};
$('saveFileInput').addEventListener('change',async event=>{const file=event.target.files&&event.target.files[0];event.target.value='';if(!file)return;const sequence=traceUI('load_encounter_clicked',{bytes:file.size});$('error').textContent='Validating and loading Encounter…';await serializeMutation(async()=>{try{const response=await fetch('/api/generated/load',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Arena-Client-Seq':sequence===null?'':String(sequence)},body:file});const data=await response.json();if(!response.ok)throw Error(data.error||('HTTP '+response.status));show(data);planUpdateFailure=null;$('error').textContent='Encounter loaded. Native state and observer evidence restored.'}catch(error){$('error').textContent=error.message}})});
$('saveEncounterName').onclick=async()=>{const sequence=traceUI('encounter_name_apply_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/encounter-name',{name:$('encounterName').value},sequence));$('error').textContent='Encounter display name updated.'}catch(error){$('error').textContent=error.message}})};
$('savePlayerName').onclick=async()=>{const sequence=traceUI('player_name_apply_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/player-name',{name:$('playerName').value},sequence));$('error').textContent='Your Being display name updated.'}catch(error){$('error').textContent=error.message}})};
$('spot').addEventListener('click',submitSpot);$('search').addEventListener('click',()=>submitDiscovery('search'));$('listen').addEventListener('click',()=>submitDiscovery('listen'));$('pauseAction').onclick=async()=>{await serializeMutation(async()=>{try{show(await req('/api/generated/pause',{}));$('error').textContent='Action paused at the committed boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})};$('resumeAction').onclick=async()=>{await serializeMutation(async()=>{try{show(await req('/api/generated/resume',{}));$('error').textContent='Action resumed with its remaining duration.'}catch(error){$('error').textContent=error.message;await refresh()}})};let spectatorRun=false;async function advanceNativeSecond(){return req('/api/generated/advance',{seconds:1},traceUI('advance_clicked'))} $('spectatorPause').onclick=()=>{spectatorRun=false;$('error').textContent='Spectator run paused at the last committed boundary.'};$('autoAdvance').onclick=async()=>{if(spectatorRun)return;spectatorRun=true;$('error').textContent='Running at most 10 native seconds; Pause stops after the current committed boundary.';let completed=0;for(;completed<10&&spectatorRun;completed++){try{const state=await advanceNativeSecond();show(state);if(!state.advance_available){spectatorRun=false;$('error').textContent='Autonomous controllers have no currently legal Action; run paused.';break}}catch(error){spectatorRun=false;$('error').textContent=error.message;break}}spectatorRun=false;if(completed>=10)$('error').textContent='Bounded spectator run reached 10 native seconds.'};
$('advance').onclick=async()=>{const sequence=traceUI('advance_clicked');await serializeMutation(async()=>{if(planUpdateFailure){const plan=currentView&&currentView.movement_plan;$('error').textContent=plan?`Advance held: the server plan is still ${plan.rate}/${plan.facing_policy}; correct or reapply the selected options first.`:'Advance held because the movement plan update was refused.';return}try{show(await req('/api/generated/advance',{seconds:1},sequence));$('error').textContent='One native Encounter second committed.';$('error').dataset.refusalCategory=''}catch(error){$('error').textContent=error.message;$('error').dataset.refusalCategory=error.movementRefusal?error.movementRefusal.category:'';await refresh()}})};
function clickedCell(event){if(!mapView)return null;const rect=$('map').getBoundingClientRect(),px=event.clientX-rect.left,py=event.clientY-rect.top,m=mapView.m,x=(px-mapView.ox)/mapView.scale+mapView.minX,y=(mapView.h-mapView.oy-py)/mapView.scale+mapView.minY;let best=null,bestDistance=Infinity;for(let column=0;column<m.width_cells;column++){for(let row=0;row<m.height_cells;row++){const cx=m.origin_offset_meters[0]+column*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(column%2)*m.odd_column_offset_meters,d=Math.hypot(x-cx,y-cy);if(d<bestDistance){bestDistance=d;best={column,row}}}}return best}
$('map').addEventListener('click',async event=>{
  traceUI('canvas_click_received');
  if($('entityDialog').open){traceUI('canvas_modal_blocked');return;}
  if(mapView&&currentView){
    const rect=$('map').getBoundingClientRect(),mx=event.clientX-rect.left,my=event.clientY-rect.top;
    const p=currentView.player.position_meters,pd=Math.hypot(mx-mapView.toX(p.x),my-mapView.toY(p.y));
    if(pd<=18){traceUI('canvas_player_marker_hit');openCharacterPopup($('map'));return;}
    let hit=null,distance=Infinity;
    for(const e of (currentView.entities||[])){
      if(!e.position_meters)continue;
      const d=Math.hypot(mx-mapView.toX(e.position_meters.x),my-mapView.toY(e.position_meters.y));
      if(d<distance){distance=d;hit=e;}
    }
    if(hit&&distance<=18){
      traceUI('canvas_entity_marker_hit',{entity_category:hit.category});
      await inspectEntity(hit.handle,$('map'));return;
    }
  }
  traceUI('canvas_marker_missed');
  const cell=clickedCell(event);
  if(!cell){traceUI('canvas_hex_missed');return;}
  traceUI('canvas_hex_selected',cell);
  openHexPopup(cell,$('map'));
});
$('stop').onclick=async()=>{const sequence=traceUI('stop_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/stop',{},sequence));planUpdateFailure=null;$('error').textContent='Movement plan stopped at the committed boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})};
window.addEventListener('resize',()=>refresh().catch(()=>{}));traceUI('page_script_ready');refresh().catch(error=>$('error').textContent=error.message);
</script></html>'''
def make_handler(session):
    """Create a strict HTTP handler; no caller-selected Action or Entity IDs."""
    class Handler(BaseHTTPRequestHandler):
        server_version = "UniverseArena/1"
        def _send(self, status, payload, content_type="application/json; charset=utf-8", extra_headers=None):
            body = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    if content_type.startswith("application/json") else
                    payload.encode("utf-8") if isinstance(payload, str) else payload)
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Arena-UI-Generation", "011")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            path = urlsplit(self.path).path
            try:
                if isinstance(session, GeneratedArenaSession):
                    if path == "/":
                        page = _GENERATED_PAGE.replace(
                            "__ARENA_TRACE_ENABLED__",
                            "true" if session.trace_ui_enabled else "false")
                        return self._send(200, page, "text/html; charset=utf-8")
                    if path == "/api/generated/state": return self._send(200, session.public_view())
                    if path == "/api/generated/profiles": return self._send(200, session.ground_profile_catalog())
                    if path == "/api/generated/save":
                        try:
                            wire = session.save_native_encounter_bytes()
                        except ArenaBrowserRequestError as exc:
                            return self._send(409, {"error": str(exc)})
                        return self._send(200, wire, "application/octet-stream",
                            {"Content-Disposition": 'attachment; filename="universe-arena.uarena"'})
                    return self._send(404, {"error": "unknown generated Arena endpoint"})
                if path == "/": return self._send(200, _PAGE, "text/html; charset=utf-8")
                if path == "/api/gm": return self._send(200, session.gm_view())
                if path == "/api/observer/ari": return self._send(200, session.observer_view(session.ari.native_being_id))
                if path == "/api/observer/bex": return self._send(200, session.observer_view(session.bex.native_being_id))
                return self._send(404, {"error": "unknown Arena endpoint"})
            except Exception as exc:
                message = ("Arena request failed; no session data was returned."
                           if isinstance(session, GeneratedArenaSession) else str(exc))
                return self._send(500, {"error": message})
        def do_POST(self):
            path = urlsplit(self.path).path
            generated = isinstance(session, GeneratedArenaSession)
            actions = {
                "/api/generated/generate": "generate",
                "/api/generated/new": "new_encounter",
                "/api/generated/encounter-name": "rename_encounter",
                "/api/generated/player-name": "rename_player",
                "/api/generated/destination": "destination",
                "/api/generated/stop": "stop",
                "/api/generated/run": "run",
                "/api/generated/advance": "advance",
                "/api/generated/inspect": "inspect",
                "/api/generated/pickup": "pickup",
                "/api/generated/ready-weapon": "ready_weapon",
                "/api/generated/shield-equipment": "shield_equipment",
                "/api/generated/ready-preparation": "ready_preparation",
                "/api/generated/delay": "delay",
                "/api/generated/spot": "spot",
                "/api/generated/search": "search",
                "/api/generated/listen": "listen",
                "/api/generated/pause": "pause",
                "/api/generated/resume": "resume",
                "/api/generated/melee-strike": "melee_strike",
                "/api/generated/touch": "touch",
                "/api/generated/multiple-touch": "multiple_touch",
                "/api/generated/multiple-contact": "multiple_contact",
                "/api/generated/action-program": "action_program",
                "/api/generated/multiple-actions/abort": "multiple_actions_abort",
                "/api/generated/grappling": "grappling",
                "/api/generated/cancel-contact": "cancel_contact",
                "/api/generated/feint": "feint",
                "/api/generated/object-strike": "object_strike",
                "/api/generated/disarm": "disarm",
                "/api/generated/disarm-landing": "disarm_landing",
                "/api/generated/break-weapon": "break_weapon",
                "/api/generated/break-weapon-unarmed": "break_weapon_unarmed",
                "/api/generated/coup-de-grace": "coup_de_grace",
                "/api/generated/dodge": "dodge",
                "/api/generated/parry": "parry",
                "/api/generated/in-situ-position": "in_situ_position",
                "/api/generated/block": "block",
                "/api/generated/shield-allocation": "shield_allocation",
                "/api/generated/yield": "yield",
                "/api/generated/rename-entity": "rename_entity",
            }
            action = actions.get(path, "unknown")
            request_id, client_sequence = ((None, None) if not generated or action == "unknown"
                else session.begin_trace_request(action,
                    self.headers.get("X-Arena-Client-Seq")))
            def finish(status, body, *, classification=None, detail=None):
                if generated and action != "unknown":
                    session.finish_trace_request(request_id, client_sequence, action,
                        "accepted" if status < 400 else "refused", status,
                        classification=classification, detail=detail)
                return self._send(status, body)
            def refusal_class(exc, default):
                cause = getattr(exc, "__cause__", None)
                return type(cause).__name__ if cause is not None else default
            try:
                if generated and path == "/api/generated/load":
                    from arena_persistence import MAX_BYTES
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 0 < length <= MAX_BYTES:
                        raise ArenaBrowserRequestError("Arena save file is empty or exceeds the 64 MiB limit")
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/octet-stream":
                        raise ArenaBrowserRequestError("Load Encounter requires the selected binary save file")
                    wire = self.rfile.read(length)
                    if len(wire) != length:
                        raise ArenaBrowserRequestError("Arena save upload was truncated")
                    return finish(200, session.load_encounter_bytes(wire))
                if generated and path == "/api/generated/profile-upload":
                    from arena_loadout_profiles import MAX_UPLOAD_BYTES
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 0 < length <= MAX_UPLOAD_BYTES:
                        raise ArenaBrowserRequestError(
                            f"ground profile upload must be 1..{MAX_UPLOAD_BYTES} bytes")
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/octet-stream":
                        raise ArenaBrowserRequestError("profile upload requires a local JSON file")
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ArenaBrowserRequestError("ground profile upload was truncated")
                    return self._send(200, session.upload_ground_profile(raw))
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 1024:
                    raise ArenaRequestError("request body length is outside the accepted range")
                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ArenaRequestError("request body must be valid UTF-8 JSON") from exc
                if type(payload) is not dict:
                    raise ArenaRequestError("request body must be a JSON object")
                if isinstance(session, GeneratedArenaSession):
                    if path == "/api/generated/trace":
                        if not session.trace_ui_enabled:
                            return self._send(404, {"error": "unknown generated Arena endpoint"})
                        origin = self.headers.get("Origin")
                        expected_origin = f"http://127.0.0.1:{self.server.server_port}"
                        if origin is not None and origin != expected_origin:
                            return self._send(404, {"error": "unknown generated Arena endpoint"})
                        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                            return self._send(415, {"error": "trace events require JSON"})
                        try:
                            return self._send(200, session.accept_client_trace(payload))
                        except ValueError as exc:
                            return self._send(409, {"error": str(exc)})
                    routes = {
                        "/api/generated/generate": session.generate,
                        "/api/generated/profile": session.select_ground_profile,
                        "/api/generated/new": session.new_encounter,
                        "/api/generated/encounter-name": session.rename_encounter,
                        "/api/generated/player-name": session.rename_player,
                        "/api/generated/destination": session.choose_destination,
                        "/api/generated/stop": session.stop_movement,
                        "/api/generated/inspect": session.inspect_entity,
                        "/api/generated/pickup": session.choose_pickup,
                        "/api/generated/drop": session.choose_drop,
                        "/api/generated/regrip": session.choose_regrip,
                        "/api/generated/ready-weapon": session.choose_ready_weapon,
                        "/api/generated/shield-equipment": session.choose_shield_equipment,
                        "/api/generated/ready-preparation": session.choose_ready_preparation,
                        "/api/generated/delay": session.choose_delay,
                        "/api/generated/spot": session.choose_spot,
                        "/api/generated/search": session.choose_discovery,
                        "/api/generated/listen": session.choose_discovery,
                        "/api/generated/pause": session.choose_pause_action,
                        "/api/generated/resume": session.choose_resume_action,
                        "/api/generated/melee-strike": session.choose_melee_strike,
                        "/api/generated/touch": session.choose_touch,
                        "/api/generated/multiple-touch": session.choose_multiple_touch,
                        "/api/generated/multiple-contact": session.choose_multiple_grapple_break,
                        "/api/generated/action-program": session.choose_action_program,
                        "/api/generated/multiple-actions/abort": session.cancel_multiple_action,
                        "/api/generated/grappling": session.choose_grappling,
                        "/api/generated/cancel-contact": session.cancel_pending_contact,
                        "/api/generated/feint": session.choose_feint,
                        "/api/generated/object-strike": session.choose_object_strike,
                        "/api/generated/disarm": session.choose_disarm,
                        "/api/generated/disarm-landing": session.choose_disarm_landing,
                        "/api/generated/break-weapon": session.choose_break_weapon,
                        "/api/generated/break-weapon-unarmed": session.choose_unarmed_break_weapon,
                        "/api/generated/coup-de-grace": session.choose_coup_de_grace,
                        "/api/generated/dodge": session.choose_dodge,
                        "/api/generated/parry": session.choose_parry,
                        "/api/generated/in-situ-position": session.choose_in_situ_position,
                        "/api/generated/block": session.choose_block,
                        "/api/generated/shield-allocation": session.choose_shield_allocation,
                        "/api/generated/yield": session.choose_yield,
                        "/api/generated/rename-entity": session.rename_entity,
                    }
                    if session.active_candidate is not None and session._encounter_mode == "arena_vs_arena":
                        manual_routes = set(routes) - {"/api/generated/new", "/api/generated/generate"}
                        if path in manual_routes or path == "/api/generated/run":
                            raise ArenaBrowserRequestError("manual Being controls are unavailable in Arena vs Arena spectator mode")
                    if path == "/api/generated/run":
                        if payload != {}: raise ArenaBrowserRequestError("Run accepts an empty request")
                        result = session.choose_run()
                        return finish(200, result)
                    if path == "/api/generated/advance":
                        if payload != {"seconds": 1}: raise ArenaBrowserRequestError("advance accepts exactly one second")
                        result = session.advance_one_second(
                            trace_request_id=request_id,
                            trace_client_sequence=client_sequence)
                        return finish(200, result)
                    operation = routes.get(path)
                    if operation is None:
                        return self._send(404, {"error": "unknown generated Arena endpoint"})
                    result = operation(payload)
                    detail = None
                    if action == "generate":
                        detail = (f"xp={int(payload['starting_experience'])} "
                                  f"map={int(payload['width_cells'])}x{int(payload['height_cells'])}")
                    elif action == "destination":
                        outcome = result.get("movement_outcome")
                        detail = (f"cell=({payload['column']},{payload['row']}) "
                                  f"rate={payload['rate']} policy={payload['facing_policy']} "
                                  f"plan={'accepted' if result.get('movement_plan') else outcome}")
                    elif action in ("inspect", "pickup", "drop", "ready_weapon", "shield_equipment", "ready_preparation", "delay", "melee_strike", "touch", "grappling", "rename_entity"):
                        selected = result.get("selected_entity") or {}
                        detail = f"entity_type={selected.get('category', 'visible-entity')} type={selected.get('type', 'unknown')}"
                        if action == "pickup":
                            detail += " choice=accepted"
                        elif action == "drop":
                            detail += " choice=accepted"
                        elif action == "ready_weapon":
                            detail = f"hand={payload.get('hand', 'unknown')} choice=accepted"
                        elif action == "ready_preparation":
                            detail = f"motion={payload.get('motion', 'unknown')} choice=accepted"
                        elif action == "delay":
                            detail = f"defense={payload.get('defense', 'unknown')} choice=accepted"
                        elif action == "block":
                            detail = f"shield_handle={payload.get('shield_handle', 'unknown')} choice=accepted"
                        elif action == "yield":
                            detail = "movement_away=true choice=accepted"
                        elif action == "melee_strike":
                            melee = result.get("melee_action") or {}
                            detail = f"motion={payload.get('motion', 'unknown')} status={melee.get('status', 'accepted')}"
                        elif action == "touch":
                            touch = result.get("touch_action") or {}
                            detail = f"status={touch.get('status', 'accepted')}"
                        elif action == "grappling":
                            detail = f"action={payload.get('action', 'unknown')} status=accepted"
                        elif action == "rename_entity":
                            detail += " display_name_updated=true"
                    return finish(200, result, detail=detail)
                if path == "/api/spot":
                    if payload != {"operation": "ari_spots_bex"}:
                        raise ArenaRequestError("only the allowlisted Ari→Bex Spot operation is supported")
                    return self._send(200, session.submit_spot())
                if path == "/api/advance":
                    if payload != {"seconds": 1}:
                        raise ArenaRequestError("advance accepts exactly one second")
                    return self._send(200, session.advance_one_second())
                if path == "/api/save":
                    if payload != {}:
                        raise ArenaRequestError("save accepts an empty request; destination is host-configured")
                    if session.active is not None:
                        return self._send(200, session.save_s7_state())
                    return self._send(200, session.save_supported_state())
                if path == "/api/run":
                    if payload != {"operation": "ari_run_plus_x"}:
                        raise ArenaRequestError("only the allowlisted Ari Run +X operation is supported")
                    return self._send(200, session.submit_run())
                return self._send(404, {"error": "unknown Arena endpoint"})
            except ArenaRequestError as exc:
                if generated and action != "unknown":
                    return finish(409, {"error": str(exc)}, classification="request_validation")
                return self._send(409, {"error": str(exc)})
            except ArenaBrowserRequestError as exc:
                if generated and action != "unknown":
                    body = {"error": str(exc)}
                    if exc.movement_refusal is not None:
                        body["movement_refusal"] = dict(exc.movement_refusal)
                    classification = ("native_movement_refusal" if exc.movement_refusal is not None
                                      else refusal_class(exc, "arena_request_refused"))
                    return finish(409, body, classification=classification)
                return self._send(409, {"error": str(exc)})
            except ChoiceRejected as exc:
                if generated and action != "unknown":
                    return finish(409, {"error": str(exc)}, classification="choice_rejected")
                return self._send(409, {"error": str(exc)})
            except (TypeError, ValueError) as exc:
                if generated and action != "unknown":
                    return finish(409, {"error": str(exc)}, classification="native_validation")
                return self._send(409, {"error": str(exc)})
            except Exception as exc:
                message = ("Arena request failed; no session data was returned."
                           if isinstance(session, GeneratedArenaSession) else str(exc))
                if generated and action != "unknown":
                    return finish(500, {"error": message},
                                  classification=type(exc).__name__)
                return self._send(500, {"error": message})
        def log_message(self, fmt, *args):
            return
    return Handler
def serve_local(port=8000, *, session=None):
    """Serve only on IPv4 loopback; the host is intentionally not configurable."""
    session = session or ArenaSession()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(session))
    print(f"Universe Encounter Arena: http://127.0.0.1:{server.server_port}/", flush=True)
    if isinstance(session, GeneratedArenaSession):
        print("Generated Arena shell; player projection only, no client-selected IDs. Ctrl-C to stop.", flush=True)
    else:
        print("Local GM/developer tool; no client-selected path or Action IDs. Ctrl-C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
