"""Native Encounter Arena server; generated Arena can opt into trusted LAN binding."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import socket
from pathlib import Path
from threading import RLock
from urllib.parse import parse_qs, unquote, urlsplit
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
from arena_browser_session import (ArenaBrowserRequestError, GeneratedArenaSession,
                                   _REPEATABLE_ARENA_ACTION_ROUTES,
                                   _RECORDED_ARENA_ACTION_ROUTES)
from arena_equipment_labels import WEAPON_GROUP_LABELS
from arena_lan import ArenaLANCoordinator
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
body{font:16px system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem;color:#202533}.tag{background:#f1e8d3;padding:.65rem;border-left:4px solid #a87520}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:1rem}section{border:1px solid #ccd2da;border-radius:8px;padding:1rem}button{padding:.6rem 1rem;margin:.4rem .4rem .4rem 0}.action-row button.available{color:#176b2c;font-weight:700}.action-row button.unavailable:disabled{color:#707782;opacity:1}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f6f7f8;padding:.8rem}svg{width:100%;height:230px;background:#f5f8fb;border:1px solid #d3dae2}

</style><h1>Universe Encounter Arena</h1><p class="tag"><b>Local GM/developer tool.</b> The GM panel is omniscient Reality inspection. Ari and Bex panels are separate observer Awareness projections. This localhost page is not an authentication boundary.</p>
<section><h2>GM / developer Reality view</h2><p>This standalone developer tool can create experimental local operator bundles (S6/S7). These bundles are not current-format Arena Encounter Saves and are not part of the published generated Arena workflow.</p><p id="clock"></p><p id="trust"></p><svg viewBox="0 0 520 220" role="img" aria-label="Cartesian Arena map"><line x1="30" y1="180" x2="500" y2="180" stroke="#667"/><line x1="30" y1="20" x2="30" y2="180" stroke="#667"/><g id="markers"></g></svg><pre id="participants"></pre><p id="instructions">Experimental developer workflow: Ari Spots Bex (fixed scenario roll). Submit before stepping, then advance one second per click.</p><button id="spot">Submit Ari → Bex Spot Choice</button><button id="save" hidden>Save experimental local bundle</button><button id="run" hidden>Submit Ari Run +X Choice</button><button id="advance">Advance one second</button><p id="message" role="status"></p><h3>Choice and committed result</h3><pre id="choice"></pre><h3>Boundary history and provenance</h3><pre id="timeline"></pre></section>
<div class="grid"><section><h2>Ari observer projection</h2><pre id="ari"></pre></section><section><h2>Bex observer projection</h2><pre id="bex"></pre></section></div>
<script>
async function req(path,method='GET',body){const o={method,headers:{}};if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}const r=await fetch(path,o),d=await r.json();if(!r.ok)throw Error(d.error||('HTTP '+r.status));return d}
function show(id,v){document.getElementById(id).textContent=JSON.stringify(v,null,2)}
function draw(rows){const g=document.getElementById('markers');while(g.firstChild)g.removeChild(g.firstChild);for(const p of rows){const c=document.createElementNS('http://www.w3.org/2000/svg','circle');c.setAttribute('cx',String(50+Number(p.position.x)*100));c.setAttribute('cy',String(170-Number(p.position.y)*100));c.setAttribute('r','8');c.setAttribute('fill',p.name==='Ari'?'#316ab0':'#bd573d');g.appendChild(c);const t=document.createElementNS('http://www.w3.org/2000/svg','text');t.setAttribute('x',String(62+Number(p.position.x)*100));t.setAttribute('y',String(174-Number(p.position.y)*100));t.textContent=p.name;g.appendChild(t)}}
async function refresh(){const g=await req('/api/gm');document.getElementById('clock').textContent='Encounter time: '+g.time+' s';document.getElementById('trust').textContent=g.imported_history_trust||'';draw(g.participants);show('participants',g.participants);show('choice',{native_choice:g.choice,run_choice:g.run_choice,imported_spot_claim:g.historical_spot_claim,imported_run_claim:g.historical_run_claim,committed_action:g.spot});show('timeline',g.committed_timeline);show('ari',await req('/api/observer/ari'));show('bex',await req('/api/observer/bex'));document.getElementById('spot').hidden=g.history_mode!=='native live Arena';document.getElementById('spot').disabled=!!g.choice||g.time!==0;document.getElementById('save').hidden=!g.save_available&&!g.saved;document.getElementById('save').disabled=!g.save_available;document.getElementById('save').textContent=g.save_bundle_kind==='S7'?'Save experimental local bundle (S7)':'Save experimental local bundle (S6)';document.getElementById('run').hidden=g.history_mode!=='trusted-local continuation';document.getElementById('run').disabled=g.time!==g.checkpoint_boundary||!!g.run_choice;document.getElementById('advance').disabled=(g.history_mode==='native live Arena'?g.time>=6:g.time>=g.checkpoint_boundary+1)||(g.history_mode==='trusted-local continuation'&&g.time===g.checkpoint_boundary&&!g.run_choice);document.getElementById('instructions').textContent=g.history_mode==='native live Arena'?'Experimental developer workflow: Ari Spots Bex; advance through boundary 6, then save an experimental local S6 bundle.':(g.checkpoint_boundary===6?'S6 is a host-accepted experimental local bundle, not a current-format Arena Save. Submit Ari Run +X, commit boundary 7, then save S7 to a second file.':'S7 boundaries 1–7 are imported experimental claims. Submit one native Ari Run +X and commit boundary 8.')}
document.getElementById('spot').onclick=async()=>{try{await req('/api/spot','POST',{operation:'ari_spots_bex'});document.getElementById('message').textContent='Choice accepted by native Encounter ChoiceBook.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
document.getElementById('advance').onclick=async()=>{try{await req('/api/advance','POST',{seconds:1});document.getElementById('message').textContent='Advanced one native Encounter second.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};refresh().catch(e=>document.getElementById('message').textContent=e.message);
document.getElementById('save').onclick=async()=>{try{const r=await req('/api/save','POST',{});document.getElementById('message').textContent='Saved '+r.bundle_schema+'; imported history remains a host-accepted claim and requires separate approval.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
document.getElementById('run').onclick=async()=>{try{await req('/api/run','POST',{operation:'ari_run_plus_x'});document.getElementById('message').textContent='Native Run Choice accepted. Advance one second to publish boundary 7.';await refresh()}catch(e){document.getElementById('message').textContent=e.message}};
</script></html>'''
_GENERATED_PAGE = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Universe Arena</title><meta name="arena-ui-generation" content="011"><style>
@keyframes feedback-pulse{0%{background:#fff1be;transform:scale(1)}100%{background:transparent;transform:scale(1)}}.native-event-feedback{padding:.35rem .6rem;border-left:4px solid #a87520;animation:feedback-pulse .7s ease-out}body{font:16px system-ui,sans-serif;max-width:1050px;margin:2rem auto;padding:0 1rem;color:#202533}.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem;padding:.65rem;background:#eef2f6;border-radius:8px}.toolbar p{flex:1 1 100%;margin:.2rem 0}.encounter-heading{display:flex;align-items:center;gap:.65rem;flex-wrap:wrap}.encounter-heading label{display:flex;align-items:center;gap:.5rem;white-space:nowrap;font-weight:650}.encounter-heading input:not(.attack-dc-input){width:min(17rem,35vw)}.encounter-heading .attack-dc-input{width:14%;min-width:4.5rem}.encounter-heading>#encounterName{width:min(17rem,35vw)}.diagnostic-mode-row{margin-top:.35rem}.diagnostic-mode-row .cheat-mode,.feedback-mute{display:flex;flex-direction:row;align-items:center;gap:.45rem}.cheat-mode input[type=checkbox],.feedback-mute input[type=checkbox]{width:auto;margin:0;padding:0;flex:none}#calculationLedger .calculation-entry-details pre{white-space:pre-wrap;margin:.45rem 0;font:inherit}.encounter-heading button{white-space:nowrap}section{border:1px solid #ccd2da;border-radius:8px;padding:1rem;margin:1rem 0}.being-section{width:100%;box-sizing:border-box;margin:.65rem 0;border:1px solid #ccd2da;border-radius:8px;padding:.65rem .8rem}.being-section>summary{cursor:pointer;font-weight:700;font-size:1.04rem}.being-section-content{padding:.35rem 0}.being-section-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem 1rem}.being-section-column{min-width:0}.sheet-weight-total{border-top:1px solid #d5dce5;padding-top:.55rem;grid-column:1/-1;margin:.45rem 0}.being-section-controls{display:flex;gap:.5rem;justify-content:flex-end}.action-category{border-top:1px solid #edf0f4;padding:.25rem .2rem}.action-category>summary{cursor:pointer;font-weight:650}.action-category[hidden]{display:none}.action-category .action-row[hidden]{display:none}.action-row.is-committed{outline:2px solid #51754b;outline-offset:2px;border-radius:4px}.action-row.is-committed>button.selected{box-shadow:0 0 0 2px #51754b;font-weight:700}.action-catalog{width:100%}.being-hover-info{position:absolute;z-index:4;left:1rem;top:100%;padding:.35rem .55rem;border:1px solid #8894a2;border-radius:5px;background:#fff;color:#202533;box-shadow:0 2px 8px #15223533;white-space:normal;max-width:min(24rem,80vw);pointer-events:none}.map-being-hover-info{position:fixed;left:0;top:0}.injury-bar{display:flex;width:min(19rem,100%);height:.72rem;gap:2px;margin:.3rem 0 .2rem;overflow:hidden;border-radius:3px}.injury-segment{height:100%;opacity:.24}.injury-segment[data-category="essentially unaffected"]{background:#81b69a}.injury-segment[data-category="slightly wounded"]{background:#dfc66a}.injury-segment[data-category="wounded"]{background:#df9254}.injury-segment[data-category="heavily wounded"]{background:#b9524d}.injury-segment[aria-current="true"]{opacity:1}.injury-bar.stale{outline:1px dashed #596574;outline-offset:2px}.injury-bar-label{font-size:.85rem;color:#424b57}.entity-being,.entity-object{position:relative}.sheet-group{border-top:1px solid #d5dce5;padding-top:.5rem}.sheet-group h3{margin:.5rem 0}.sheet-field{margin:.3rem 0}.sheet-item{display:block;margin:.35rem 0}.row{display:flex;flex-wrap:wrap;gap:1rem;align-items:end}label{display:grid;gap:.3rem}input{font:inherit;padding:.45rem;width:12rem}button{font:inherit;padding:.55rem .9rem}button:disabled{opacity:.5}canvas{width:100%;height:min(65vh,520px);background:#f5f8fb;border:1px solid #d3dae2}.map-wrap{position:relative}#mapInfo{position:absolute;left:.65rem;top:.65rem;z-index:2}#mapInfo>summary{cursor:pointer;list-style:none;background:white;border:1px solid #667;border-radius:50%;width:1.8rem;height:1.8rem;display:grid;place-items:center;font-weight:700}#mapInfo>div{position:absolute;left:2.2rem;top:0;width:min(24rem,75vw);padding:.5rem .8rem;background:#fff;border:1px solid #8894a2;border-radius:6px;box-shadow:0 2px 8px #15223533;pointer-events:none}#mapInfo:not([open])>div{display:none}.category-icon{vertical-align:middle;flex:none;margin-right:.35rem}.hex-contents{list-style:none;padding:0}.hex-contents li{margin:.3rem 0}.hex-contents button{display:flex;align-items:center;gap:.2rem;text-align:left}.status{padding:.7rem;background:#f1e8d3;border-left:4px solid #a87520}#error{color:#9a241e;min-height:1.3em}.file-picker-proxy{position:fixed;left:-10000px;top:0;width:1px;height:1px;opacity:0}dialog{width:min(720px,94vw);max-height:88vh;overflow:auto;border:1px solid #9ba8b8;border-radius:10px;padding:1rem 1.25rem;color:#202533}dialog::backdrop{background:#15223588}dialog[open]{box-shadow:0 12px 40px #15223555}.dialog-heading{display:flex;justify-content:space-between;align-items:center;gap:1rem}.dialog-heading h2{margin:.3rem 0}.being-section-controls{display:flex;gap:.5rem;justify-content:flex-end}.being-section-controls button{padding:.35rem .65rem}.action-selector{margin-top:1rem;border-top:1px solid #d5dce5;padding-top:.75rem}.action-selector>summary{cursor:pointer;font-size:1.1rem;font-weight:650}.action-legend,.action-reason{font-size:.9rem;color:#505c6b}.action-filter{display:flex;align-items:center;gap:.45rem;margin:.4rem 0}.action-filter input{width:auto;margin:0}.action-count{margin:.35rem 0;font-weight:600}.action-list{max-height:32vh;overflow:auto;border:1px solid #d5dce5;border-radius:6px;padding:.4rem .7rem}.action-list h4{margin:.6rem 0 .2rem}.action-row{display:flex;flex-wrap:wrap;align-items:flex-start;gap:.4rem .65rem;padding:.4rem 0;border-top:1px solid #edf0f4}.action-row[hidden],.action-list h4[hidden]{display:none}.action-row>button{min-width:8rem;text-align:left;font-weight:700}.action-row>button.available{color:#176b2c;background:#f1f4f7;border-color:#aeb8c4}.action-row>button.unavailable,.action-row>button:disabled{color:#737b86}.action-row>button.selected{outline:2px solid #2b5797;outline-offset:1px;background:#eaf2ff}.action-row.is-committed>button.selected,.action-row.is-lan-pending>button.selected{color:#fff;background:#228B22;border-color:#176b1b}.action-row .action-target-selector{display:inline-grid;min-width:12rem}.action-explanation{flex:1 0 100%;display:flex;flex-wrap:wrap;gap:.35rem .6rem;align-items:baseline}.action-explanation .action-reason{flex:1 1 100%}.action-target{font-size:.85rem;color:#34445a}.action-draft{border:1px solid #b6c3d2;background:#f5f8fc;border-radius:6px;padding:.6rem .8rem;margin:.6rem 0}.action-draft-item{display:flex;gap:.5rem;align-items:center}.action-draft-actions{display:flex;gap:.5rem;margin-top:.4rem}@media(max-width:650px){.being-section-grid{grid-template-columns:1fr}.action-row{align-items:stretch}.action-row>button{min-width:6rem}.action-row .action-target-selector{min-width:min(12rem,100%)}.action-explanation{width:100%}}

.sound-slot{display:grid;grid-template-columns:minmax(12rem,1fr) minmax(8rem,1.2fr);gap:.4rem .8rem;align-items:center;min-width:0;margin:.7rem 0;padding:.65rem .8rem}.sound-slot legend{font-weight:650;padding:0 .25rem}.sound-filename{min-width:0;overflow-wrap:anywhere;color:#374151}.sound-controls{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem}.sound-file-picker{position:relative;display:inline-flex;align-items:center;justify-content:center;min-height:2.35rem;padding:.35rem .8rem;border:1px solid #788493;border-radius:5px;background:#f5f7f9;cursor:pointer;box-sizing:border-box}.sound-file-picker:focus-within{outline:3px solid #4478b5;outline-offset:2px}.sound-file-picker input[type=file]{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}.sound-controls button{margin:0;min-height:2.35rem}#soundStatus{min-height:1.5em;overflow-wrap:anywhere}@media(max-width:700px){.sound-slot{grid-template-columns:minmax(0,1fr)}.sound-controls{gap:.5rem}.sound-file-picker,.sound-controls button{flex:1 1 auto}}
.lan-chat-history{line-height:1.3;max-height:calc(1.3em * 5);overflow-y:auto;overscroll-behavior:contain}.lan-chat-host{color:#174f91}.lan-chat-guest{color:#7a3e12}.lan-chat-history>p{margin:0}.lan-essential-controls{align-items:center}.lan-essential-controls #lanReadiness{flex:1 1 auto;margin:.3rem 0}.diagnostic-mode-row .cheat-mode,.feedback-mute{display:flex;align-items:center;gap:.45rem}.diagnostic-mode-row .cheat-mode[hidden]{display:none}.diagnostic-mode-row input[type=checkbox],.feedback-mute input[type=checkbox]{width:auto;margin:0}.lan-chat-section .row{align-items:end;gap:.5rem}.lan-chat-section .row label{flex:1 1 0;min-width:0}.lan-chat-section #lanChatMessage{width:100%;box-sizing:border-box}.action-row.is-lan-pending{outline:2px solid #315f91;outline-offset:2px;border-radius:4px} .catalog-action{position:relative;display:inline-block}.catalog-action button{margin:.2rem;padding:.4rem .65rem;border:1px solid #aeb8c4;background:transparent;color:#202533}.catalog-action .active-action{background:#228B22;color:white;border-color:#176b1b}.catalog-action .unavailable-action{color:#707782;opacity:1}.catalog-action[data-reason]:hover::after,.catalog-action[data-reason]:focus::after{content:attr(data-reason);position:absolute;z-index:5;left:0;top:100%;width:max-content;max-width:20rem;padding:.4rem;background:white;color:#202533;border:1px solid #8894a2;box-shadow:0 2px 8px #15223533;pointer-events:none}.action-config-submit[hidden]{display:none!important}#actionConfigurationContent .action-row{border:0}#actionConfigurationContent .action-reason{display:block;margin:.4rem 0}body{max-width:none;margin:1rem auto;box-sizing:border-box}
.arena-display-row{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:1rem;align-items:start}
.arena-map-column{min-width:0}
.map-scroll{width:100%;aspect-ratio:var(--arena-map-viewport-ratio,2.0);overflow:auto;overscroll-behavior:contain;--arena-zoom:1}
.arena-map-column #map{display:block;box-sizing:border-box;width:calc(70% * var(--arena-zoom,1));max-width:none;height:auto;margin-inline:auto;aspect-ratio:var(--arena-map-ratio,1.4)}
#actionConfigurationDialog[open]{display:flex;flex-direction:column;overflow:hidden;box-sizing:border-box}#actionConfigurationDialog .action-configuration-body{min-height:0;overflow:auto;overscroll-behavior:contain}#actionConfigurationStatus{flex:none;margin:.4rem 0;color:#743b10}#actionConfigurationStatus:empty{margin:0}#actionConfigurationDialog> .row,#actionPendingChoiceWrap{flex:none}
.map-zoom-control{display:flex;align-items:center;gap:.5rem;margin:.35rem 0}.map-zoom-control input{width:10rem}
#objectInformationSection{box-sizing:border-box;min-width:0;margin:0;overflow:auto;overscroll-behavior:contain}
.arena-display-row #objectInformationSection[open]{height:var(--arena-map-height,20rem)}
@media(max-width:760px){.arena-display-row{grid-template-columns:minmax(0,1fr)}.arena-display-row #objectInformationSection[open]{height:auto;max-height:22rem}}
</style><style>.feedback-target{display:inline-block;margin:.12rem .2rem;padding:.12rem .35rem;border:1px solid #a87520;border-radius:4px;font-weight:650;animation:feedback-pulse .7s ease-out}</style><h1>Universe Arena</h1>
<section id="lanSetup"><h2>Two-player LAN</h2><p>Host or join one shared scenario 00 Arena on a trusted local network. Plain HTTP traffic can be read by other devices on the network.</p><div class="row"><button id="lanHost" type="button">Host scenario 00</button><label>Six-character invite code<input id="lanInviteCode" maxlength="6" autocomplete="one-time-code" autocapitalize="characters"></label><button id="lanJoin" type="button">Join host</button></div><p id="lanSetupStatus" role="status" aria-live="polite"></p></section>
<section id="lanPanel" hidden><div class="row lan-essential-controls"><p id="lanReadiness"></p><button id="lanWithdraw" type="button">Withdraw readiness</button><button id="lanEnd" type="button">End LAN game</button></div><p id="lanBoundaryStatus" role="status" hidden></p><details id="lanDetails" open><summary>LAN Arena · <span id="lanRoleLabel"></span></summary><p id="lanConnection"></p><p id="lanInvites"></p><p id="lanOwnProposal"></p></details></section>
<div id="toolbar" class="toolbar"><button id="saveFile" disabled>Save Encounter</button><button id="loadFile" type="button" aria-controls="saveFileInput">Load Encounter</button><button id="startEncounter" hidden>Start Encounter (Run)</button><button id="newEncounter" hidden>New Encounter</button><input id="saveFileInput" class="file-picker-proxy" type="file" accept=".uarena,.zip,application/zip,.json,application/json" aria-label="Choose a saved Arena Encounter"><p id="error" role="alert" aria-live="polite"></p></div>
<section id="generateSection"><h2>Generate Encounter</h2><div class="row"><label>Starting XP<input id="xp" type="text" inputmode="numeric" autocomplete="off" value="10000" aria-describedby="generateHint"></label><label>Width (hex columns)<input id="width" type="text" inputmode="numeric" autocomplete="off" value="12" aria-describedby="generateHint"></label><label>Height (hex rows)<input id="height" type="text" inputmode="numeric" autocomplete="off" value="10" aria-describedby="generateHint"></label><label>Reproducible root seed<input id="rootSeed" type="text" inputmode="numeric" autocomplete="off" placeholder="random"></label><label>Player size category<select id="playerSize"><option value="">Unspecified</option><option>diminutive</option><option>tiny</option><option>small</option><option>medium</option><option>large</option><option>huge</option><option>gargantuan</option><option>colossal</option></select></label><label>Opponent size category<select id="opponentSize"><option value="">Unspecified</option><option>diminutive</option><option>tiny</option><option>small</option><option>medium</option><option>large</option><option>huge</option><option>gargantuan</option><option>colossal</option></select></label><label>Ground-loadout profile<select id="groundProfile"></select></label><label>Upload local JSON profile<input id="groundProfileFile" type="file" accept=".json,application/json"></label><label id="scenarioControl" hidden>Playable scenario<select id="playableScenario"><option value="">Ordinary NPC generation</option><option value="ordinary-dagger-draw" hidden>Ordinary Dagger Draw · authored carried Dagger</option><option value="arena-spot-demo">Discovery exercise · authored opaque screen</option><option value="physical-archery-shortbow">Physical archery · held Shortbow and six war arrows</option><option value="physical-archery-light-crossbow">Physical archery · held Light crossbow and six bolts</option><option value="physical-archery-repeating-crossbow">Physical archery · loaded repeating crossbow with reload reserve</option><option value="physical-projectile-deflect-demo">Physical projectile · readied Deflect vs native Throw</option><option value="physical-pull-object-demo">Physical Pull · free 500 lb ground Object</option><option value="physical-rope-tug-demo">Physical Rope tug · two participants</option><option value="physical-siege-light-catapult">Physical siege · Light Catapult</option><option value="physical-siege-heavy-catapult">Physical siege · Heavy Catapult full crew</option><option value="physical-siege-trebuchet">Physical siege · Trebuchet full crew</option></select></label><label>Starting Being equipment<select id="equipmentMode"><option value="equipped">Class-appropriate equipped protagonists</option><option value="unequipped">Unequipped protagonists</option></select></label><label>Encounter mode<select id="encounterMode"><option value="player_vs_arena">Player vs Arena</option><option value="arena_vs_arena">Arena vs Arena (spectator)</option></select></label><label id="opponentStrategyLabel">Arena opponent strategy<select id="opponentStrategy"><option value="attack_only">Attack only (native Dagger)</option><option value="defense_only">Defense only (native Dodge)</option><option value="none">No autonomous opponent strategy</option></select></label><label id="strategyALabel" hidden>Arena strategy — Being A<select id="strategyA"><option value="attack_only">Attack only (native Dagger)</option><option value="defense_only">Defense only (native Dodge)</option></select></label><label id="strategyBLabel" hidden>Arena strategy — Being B<select id="strategyB"><option value="defense_only">Defense only (native Dodge)</option><option value="attack_only">Attack only (native Dagger)</option></select></label><button id="generate" type="button" disabled aria-describedby="generateHint">Generate Encounter</button></div><p id="generateHint" role="status" aria-live="polite">Checking Generate Encounter requirements…</p><p id="profilePreview" aria-live="polite">Choose a ground profile. It is independent of starting Being equipment.</p><p id="scenarioProvenance" hidden>Opt-in scenario facts are authored before Encounter publication. Dagger Draw authors a player-owned worn sheath and free right hand. The Discovery exercise authors an opaque screen, explicit target geometry, Search access, and audibility solely for this fixture; it does not imply generated Being anatomy or acoustic propagation.</p><p>Size categories are optional, user-authored encounter facts used only where an adopted rule needs size; no category is inferred from race, height, weight, or geometry. The root seed reproduces the generated characters and their starting state. Ground Objects and starting equipment remain separate.</p><p>The profile controls ground Objects only. Starting equipment is created separately as owned native Objects. Ground Objects never grant possession or equipment benefits. The all-swords and seeded weapon-group profiles require enough distinct map cells.</p></section>
<div id="disarmLanding" hidden><label>Disarm landing hex<select id="disarmLandingCell"></select></label><button id="chooseDisarmLanding" type="button">Release Weapon</button></div><section id="encounterSection" hidden><div class="encounter-heading"><input id="encounterName" aria-label="Encounter name" title="Encounter name" maxlength="40" disabled><button id="saveEncounterName" disabled>Apply name</button><label>Attack DC<input id="attackDC" class="attack-dc-input" aria-label="Encounter attack DC" type="number" min="0" max="30" step="1" value="15" disabled></label><button id="applyAttackDC" type="button" disabled>Apply DC</button><button id="repeatAction" type="button" disabled title="No completed unambiguous single Action is currently available to Repeat.">Repeat</button><button id="advance" disabled>Advance 1 second</button><button id="autoAdvance" hidden>Run up to 10 seconds</button><button id="spectatorPause" hidden>Pause run</button><button id="pauseAction" disabled>Pause current Action</button><button id="resumeAction" disabled>Resume paused Action</button></div><div class="row"><p id="clock">Time: —</p></div><div class="arena-display-row"><div class="arena-map-column"><label class="map-zoom-control">Zoom <input id="mapZoom" type="range" min="75" max="200" step="25" value="100"><output id="mapZoomValue" for="mapZoom">100%</output></label><div class="map-wrap"><div class="map-scroll" id="mapScroll"><canvas id="map" title="" tabindex="0" aria-label="Initial one-yard hex map"></canvas></div><details id="mapInfo"><summary aria-label="Map information and legend" title="Map information and legend">ⓘ</summary><div><p id="mapInfoInstructions">Each regular flat-top hex measures one yard (0.9144 m) between opposite sides. Columns increase east; rows increase north in the odd-column offset layout. A solid arrow shows current facing; dashed arrows show last-known evidence. Heading 0 points north; headings increase clockwise by 30 degrees (3 east, 6 south, 9 west). Hover a hex to list currently perceived Beings and Objects there. Click a Being or Object marker to inspect it in Object Information below the map, or open Move to plan movement. While a plan is active, changing either option updates that destination immediately; Advance waits for those updates. Committing another Move or Action replaces an explicit Move. Use Zoom to resize the map and scroll to reach enlarged areas. The accepted plan and selected options are shown separately. An orange dashed line with an endpoint marks active movement; a purple dashed line marks your private proposed movement. Each line shows intended direction to its current destination, not a guaranteed traversable route. Pick up is enabled only in the target hex. The independent Actions and Object Information sections remain below the map and Chat. Native rules determine actual movement distance.</p><p>Solid facing arrows are current observer evidence; dashed arrows are last-known evidence. Hex hovers show currently perceived Beings and Objects, including visible custody associations.</p></div></details></div><p id="mapCaption">One-yard flat-top hex map. Columns increase east; rows increase north.</p></div><details id="objectInformationSection" open><summary>Object Information</summary><div id="objectNameEditor" hidden><div class="row"><label><span id="objectNameLabel">Object name</span><input id="objectNameInput" maxlength="40"></label><button id="objectNameSave" type="button">Save name</button></div><p id="objectNameStatus" role="status"></p></div><div id="objectInformationContent"><p>Select a currently observable Being or Object on the map to inspect it.</p></div></details></div><details id="persistentActionsSection" open><summary id="persistentActionsSummary">Actions</summary><button type="button" id="editPendingActionSet" hidden>Edit pending Action set</button><div id="persistentActionContent"></div></details><details id="lanChatSection" class="lan-chat-section" hidden><summary>Chat</summary><div id="lanChat" class="lan-chat-history" role="log" aria-live="polite"></div><div class="row"><label>Message<input id="lanChatMessage" maxlength="500"></label><button id="lanSendChat" type="button">Send</button></div></details><dialog id="actionConfigurationDialog" aria-labelledby="actionConfigurationTitle"><h2 id="actionConfigurationTitle">Configure Action</h2><div class="action-configuration-body"><div id="actionConfigurationContent"></div><div id="moveConfiguration" hidden><div class="row"><label>Movement destination<select id="moveMode"><option value="fixed">Selected hex</option><option value="follow">Move to target</option><option value="stop">Stop movement</option></select></label><label>Movement rate<select id="rate"><option value="walk">Walk</option><option value="hustle">Hustle</option><option value="jog">Jog</option><option value="run">Run</option><option value="sprint">Sprint</option></select></label><label>Facing policy<select id="facingPolicy"><option value="turn">Turn and move</option><option value="maintain">Maintain facing</option></select></label></div><div class="row" id="moveCoordinates"><label>Destination column<select id="destinationColumn"></select></label><label>Destination row<select id="destinationRow"></select></label></div><label id="moveTargetLabel">Move to target<select id="followTarget"></select></label><p id="movementStatus" role="status"></p></div></div><div id="actionMultiEditor" hidden></div><p id="actionConfigurationStatus" role="status" aria-live="polite" aria-atomic="true"></p><label id="actionPendingChoiceWrap" hidden>When an Action is already pending<select id="actionPendingChoice"><option value="">Choose how to handle it</option><option value="replace">Replace pending Action</option><option value="multi">Add to native Multi-action</option></select></label><div class="row"><button id="actionConfigurationCancel" type="button">Cancel</button><button id="actionConfigurationChoose" type="button">Commit Action</button></div></dialog><details id="arenaInventoryDetails"><summary>Perceived Arena inventory</summary><p id="arenaInventoryCounts"></p><ul id="arenaInventory"></ul></details><p id="player" hidden></p><button id="spot" disabled>Spot</button><button id="search" disabled>Search</button><button id="listen" disabled>Listen</button><p id="spotReason"></p><p id="actionResult" hidden></p><label class="feedback-mute"><input id="feedbackMute" type="checkbox">Mute audiovisual feedback</label><div id="eventFeedback" aria-live="polite"></div><details id="soundSettings"><summary>Configurable sound effects</summary><p>Choose a short PCM WAV file (mono, 16-bit, 44.1 or 48 kHz; maximum 5 MiB). Each sound is saved with this Encounter. Audio files are uploaded only to this local Arena server.</p><div id="soundSlots"></div><p id="soundStatus" role="status" aria-live="polite"></p></details><p id="spectatorStatus" aria-live="polite"></p></section><section id="observationHistorySection" hidden><h2>My Being’s observation history</h2><p>Past samples from this Being’s own native observation ledger, including when evidence became last-known.</p><ol id="observationHistory"></ol></section><div class="row diagnostic-mode-row"><label class="cheat-mode"><input id="cheatMode" type="checkbox">Cheat / diagnostic mode (exposes objective Reality)</label></div><details id="diagnosticDetails" hidden><summary>Objective Reality — diagnostic inspection</summary><pre id="diagnosticView"></pre></details><details id="calculationLedgerDetails"><summary>Optional textual native calculation ledger</summary><p>Receipt-backed calculation detail is separate from Observation History and does not alter the Encounter record.</p><a id="saveCalculationLedger" href="/api/generated/calculation-ledger" download="universe-arena-calculation-ledger.txt">Save calculation ledger separately</a><ol id="calculationLedger"></ol></details><dialog id="entityDialog" aria-labelledby="dialogTitle"><div class="dialog-heading"><h2 id="dialogTitle">Entity details</h2><div class="dialog-commit-controls"><button id="dialogUndo" type="button">Undo</button><button id="dialogSet" type="button">Set</button><button id="dialogCommit" type="button">Commit</button><button id="dialogDiscard" type="button" aria-label="Discard draft and close">×</button></div></div><p id="dialogMapHint" class="dialog-map-hint">Uncommitted Actions are discarded when this dialog closes. Encounter time advances only after a committed Action reaches its native boundary.</p><div id="dialogBody"></div></dialog>
<script>
window.addEventListener('error',event=>{const output=document.getElementById('error');if(output)output.textContent=`Arena JavaScript error: ${event.message||'inspect the browser console'}`});
window.addEventListener('unhandledrejection',event=>{const reason=event.reason,output=document.getElementById('error');if(output)output.textContent=`Arena request failed: ${reason&&reason.message||String(reason)}`});
</script><script>
const $=id=>document.getElementById(id), fields=[$('xp'),$('width'),$('height')];
const traceEnabled=__ARENA_TRACE_ENABLED__;let clientSequence=0;
function traceUI(event,detail={}){if(!traceEnabled||(typeof lanToken!=='undefined'&&lanToken))return null;const seq=++clientSequence;const body={seq,event,...detail};fetch('/api/generated/trace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).catch(()=>{});return seq}
window.addEventListener('error',event=>{traceUI('page_script_error');const output=$('error');if(output)output.textContent=`Arena JavaScript error: ${event.message||'inspect the browser console'}`});window.addEventListener('unhandledrejection',event=>{const reason=event.reason;const output=$('error');if(output)output.textContent=`Arena request failed: ${reason&&reason.message||String(reason)}`});
const weaponGroupLabels = new Map(__ARENA_WEAPON_GROUP_LABELS__);
function weaponGroupLabel(group){return weaponGroupLabels.get(group)??group}
function weaponSkillPresentation(skill){return {name:skill.name,categories:Array.isArray(skill.native_categories)?skill.native_categories.map(weaponGroupLabel):[]}}
function groundProfilePreview(profile){return profile?`Preview: ${profile.count_per_encounter} ground Objects · ${JSON.stringify(profile.type_counts)}${profile.groups&&profile.groups.length?` · weapon groups: ${profile.groups.map(weaponGroupLabel).join(', ')}`:''}`:'No profile selected.'}
function exactInteger(s,min){if(!/^[0-9]+$/.test(s))return false;const n=s.replace(/^0+(?=.)/,'');const m=String(min);return n.length>m.length||(n.length===m.length&&n>=m)}
function validate(){const problems=[];if(!exactInteger($('xp').value,0))problems.push('Starting XP must be a whole number at least 0.');if(!exactInteger($('width').value,5))problems.push('Width must be a whole number of at least 5 hex columns.');if(!exactInteger($('height').value,5))problems.push('Height must be a whole number of at least 5 hex rows.');$('generate').disabled=problems.length>0;$('generateHint').textContent=problems.length?`Cannot generate: ${problems.join(' ')}`:'Ready to generate. Enter an optional seed or choose other available settings.';}
fields.forEach(x=>{x.addEventListener('input',validate);x.addEventListener('change',validate)}); validate();
function openEncounterFilePicker(){const input=$('saveFileInput');$('error').textContent='';try{if(typeof input.showPicker==='function'){input.showPicker();return}input.click()}catch(error){try{input.click()}catch(fallbackError){$('error').textContent=`Could not open the Encounter file chooser: ${fallbackError.message||error.message||'browser refused file selection'}`}}}
$('loadFile').addEventListener('click',openEncounterFilePicker);
function loadEncounterFile(event){const file=event.target.files&&event.target.files[0];event.target.value='';if(!file)return;const sequence=traceUI('load_encounter_clicked',{bytes:file.size});$('error').textContent='Validating and loading Encounter…';return serializeMutation(async()=>{try{const response=await fetch('/api/generated/load',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Arena-Client-Seq':sequence===null?'':String(sequence)},body:file});const data=await response.json();if(!response.ok)throw Error(data.error||('HTTP '+response.status));show(data);planUpdateFailure=null;$('error').textContent='Encounter loaded. Native state and observer evidence restored.'}catch(error){$('error').textContent=`Encounter Load failed: ${error&&error.message||String(error)}`}})}
$('saveFileInput').addEventListener('change',loadEncounterFile);
async function refreshGroundProfiles(selected){const data=await req('/api/generated/profiles');const select=$('groundProfile');select.replaceChildren();for(const profile of data.profiles){const option=document.createElement('option');option.value=profile.profile_id;option.textContent=`${profile.title} · ${profile.count_per_encounter} ground Objects`;select.appendChild(option)}select.value=selected||data.selected_profile_id||'none';const profile=data.profiles.find(row=>row.profile_id===select.value);$('profilePreview').textContent=groundProfilePreview(profile)}
$('groundProfile').addEventListener('change',async()=>{try{const data=await req('/api/generated/profile',{profile_id:$('groundProfile').value});await refreshGroundProfiles(data.selected_profile_id)}catch(error){$('error').textContent=error.message;await refreshGroundProfiles()}});
$('groundProfileFile').addEventListener('change',async event=>{const file=event.target.files&&event.target.files[0];event.target.value='';if(!file)return;try{const response=await fetch('/api/generated/profile-upload',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});const data=await response.json();if(!response.ok)throw Error(data.error||('HTTP '+response.status));await refreshGroundProfiles(data.selected_profile_id);$('error').textContent=`Profile uploaded and validated: ${data.preview.count_per_encounter} ground Objects.`}catch(error){$('error').textContent=`Profile upload refused: ${error.message}`}});
let lanToken=null,lanRole=null,lanPollTimer=null,currentView=null;try{lanToken=sessionStorage.getItem('universe-arena-lan-token');lanRole=sessionStorage.getItem('universe-arena-lan-role')}catch(_){}
function lanCursorPath(path){if(!lanToken||!currentView||!(path==='/api/lan/state'||path==='/api/lan/ready'||path==='/api/lan/chat'||path.startsWith('/api/generated/')))return path;const values=[currentView.observation_history_cursor,currentView.calculation_ledger_cursor,currentView.audiovisual_events_cursor];if(!values.every(value=>Number.isSafeInteger(value)&&value>=0))return path;const params=new URLSearchParams({history_cursor:String(values[0]),calculation_cursor:String(values[1]),feedback_cursor:String(values[2])});return path+(path.includes('?')?'&':'?')+params.toString()}
async function nativeReq(path,body,sequence=null,replacePrivate=false){const headers=body===undefined?{}:{'Content-Type':'application/json'};if(typeof lanToken!=='undefined'&&lanToken)headers.Authorization='Bearer '+lanToken;if(sequence!==null)headers['X-Arena-Client-Seq']=String(sequence);if(replacePrivate&&lanToken)headers['X-Arena-Replace-Proposal']='1';const r=await fetch(lanCursorPath(path),{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body)});const d=await r.json();if(!r.ok){const error=Error(d.error||('HTTP '+r.status));if(d.movement_refusal)error.movementRefusal=d.movement_refusal;throw error}return d}
const POPUP_ACTION_ROUTES=new Set(['/api/generated/run','/api/generated/pickup','/api/generated/drop','/api/generated/regrip','/api/generated/ready-weapon','/api/generated/shield-equipment','/api/generated/ready-preparation','/api/generated/delay','/api/generated/spot','/api/generated/search','/api/generated/listen','/api/generated/melee-strike','/api/generated/touch','/api/generated/multiple-touch','/api/generated/multiple-contact','/api/generated/action-program','/api/generated/multiple-actions/abort','/api/generated/grappling','/api/generated/cancel-contact','/api/generated/feint','/api/generated/object-strike','/api/generated/disarm','/api/generated/disarm-landing','/api/generated/break-weapon','/api/generated/break-weapon-unarmed','/api/generated/coup-de-grace','/api/generated/dodge','/api/generated/parry','/api/generated/in-situ-position','/api/generated/block','/api/generated/shield-allocation','/api/generated/yield','/api/generated/destination']);
async function req(path,body,sequence=null){if(POPUP_ACTION_ROUTES.has(path)&&activePopupActionDraft&&!activePopupActionDraft.committing){stagePopupAction(path,body,sequence);return currentView}return nativeReq(path,body,sequence)}
refreshGroundProfiles().catch(error=>{$('profilePreview').textContent=error.message});
function draw(s){const c=$('map'),ctx=c.getContext('2d'),dpr=Math.min(window.devicePixelRatio||1,2),w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,Math.round(w*dpr));c.height=Math.max(1,Math.round(h*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);if(s.state!=='active')return;const m=s.map,mw=m.width_cells,mh=m.height_cells,pad=12,minX=0,maxX=m.origin_offset_meters[0]+(mw-1)*m.column_step_meters+m.hex_vertex_offsets_meters[0][0],minY=0,maxY=mh*m.row_step_meters+(mw>1?m.odd_column_offset_meters:0),sx=(w-2*pad)/(maxX-minX),sy=(h-2*pad)/(maxY-minY),scale=Math.min(sx,sy),ox=(w-(maxX-minX)*scale)/2,oy=(h-(maxY-minY)*scale)/2,toX=x=>ox+(x-minX)*scale,toY=y=>h-oy-(y-minY)*scale;let columns=m.column_row_ranges;if(columns===null){columns=[];for(let col=0;col<mw;col++)columns.push([col,[[0,mh-1]]]);}ctx.strokeStyle='#d5dce5';ctx.lineWidth=1;ctx.beginPath();for(const [col,ranges] of columns){for(const [first,last] of ranges){for(let row=first;row<=last;row++){const cx=m.origin_offset_meters[0]+col*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(col%2)*m.odd_column_offset_meters;for(let i=0;i<6;i++){const a=m.hex_vertex_offsets_meters[i],b=m.hex_vertex_offsets_meters[(i+1)%6];if(i===0)ctx.moveTo(toX(cx+a[0]),toY(cy+a[1]));ctx.lineTo(toX(cx+b[0]),toY(cy+b[1]));}ctx.closePath();}}}ctx.stroke();const p=s.player.position_meters,px=toX(p.x),py=toY(p.y);ctx.beginPath();ctx.arc(px,py,Math.max(7,Math.min(13,scale*.22)),0,Math.PI*2);ctx.fillStyle='#316ab0';ctx.fill();ctx.fillStyle='white';ctx.font='bold 12px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText((s.player.name.trim()[0]||'P').toUpperCase(),px,py);const a=s.player.hex_facing*Math.PI/6;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(px+Math.sin(a)*22,py-Math.cos(a)*22);ctx.strokeStyle='#173b67';ctx.lineWidth=3;ctx.stroke();}
function ownerMapMovement(s){
 if(['arrived','within_reach','stopped','already_at_destination','superseded','blocked_occupied_hex','contact_reach_not_defined','tracking_lost'].includes(s?.movement_outcome))return null;
 let plan=s?.movement_plan||null,privatePlan=false;
 if(!plan){
  const rows=s?.lan?.own_pending_actions||[];
  const movement=[...rows].reverse().find(row=>row.movement&&['fixed','follow'].includes(row.movement.mode))?.movement;
  if(!movement)return null;
  const cell=movement.cell;
  if(movement.mode==='fixed'&&cell&&cell.column===s.player?.cell?.column&&cell.row===s.player?.cell?.row)return null;
  let destination=null,targetName=null;
  if(movement.mode==='fixed'&&cell){
   const m=s.map;destination={x:m.origin_offset_meters[0]+cell.column*m.column_step_meters,
    y:m.origin_offset_meters[1]+cell.row*m.row_step_meters+(cell.column%2)*m.odd_column_offset_meters,z:0};
  }else if(movement.mode==='follow'){
   const target=(s.entities||[]).find(entity=>entity.handle===movement.target_handle
    &&entity.currently_observable===true&&entity.position_meters);
   if(target){destination=target.position_meters;targetName=target.name}
  }
  plan={destination_position_meters:destination,destination_cell:cell||null,
   target_handle:movement.mode==='follow'?movement.target_handle:null,target_name:targetName,
   rate:movement.rate,facing_policy:movement.facing_policy,state:'proposed',
   action_associated:false};privatePlan=true;
 }
 return {...plan,private_plan:privatePlan};
}
let mapView=null;
function drawFacingMarker(ctx,x,y,facing,stale=false){if(!Number.isInteger(facing)||facing<0||facing>11)return;const angle=facing*Math.PI/6,length=19,endX=x+Math.sin(angle)*length,endY=y-Math.cos(angle)*length;ctx.save();ctx.strokeStyle=stale?'#687486':'#173b67';ctx.lineWidth=2.5;if(stale)ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(endX,endY);const wing=5;ctx.moveTo(endX,endY);ctx.lineTo(endX-Math.sin(angle-.55)*wing,endY+Math.cos(angle-.55)*wing);ctx.moveTo(endX,endY);ctx.lineTo(endX-Math.sin(angle+.55)*wing,endY+Math.cos(angle+.55)*wing);ctx.stroke();ctx.restore()}
function drawFamilyMarker(ctx,family,x,y){ctx.save();ctx.translate(x,y);ctx.lineWidth=family==="weapon"||family==="ammunition"?4:2;ctx.strokeStyle="#fff";ctx.fillStyle=family==="weapon"||family==="ammunition"?"#202833":family==="being"?"#9a3d55":family==="shield"?"#375f9d":"#7b5a20";ctx.beginPath();if(family==="being")ctx.arc(0,0,8,0,Math.PI*2);else if(family==="weapon"){ctx.moveTo(-8,6);ctx.lineTo(7,-7);ctx.moveTo(2,-7);ctx.lineTo(8,-7);ctx.lineTo(8,-1)}else if(family==="ammunition"){ctx.moveTo(-7,6);ctx.lineTo(7,-6);ctx.moveTo(2,-6);ctx.lineTo(7,-6);ctx.lineTo(7,-1)}else if(family==="shield"){ctx.moveTo(-7,-7);ctx.lineTo(7,-7);ctx.lineTo(6,3);ctx.lineTo(0,8);ctx.lineTo(-6,3);ctx.closePath()}else if(family==="armor"){ctx.moveTo(-7,-6);ctx.lineTo(-3,-8);ctx.lineTo(0,-5);ctx.lineTo(3,-8);ctx.lineTo(7,-6);ctx.lineTo(6,5);ctx.lineTo(0,8);ctx.lineTo(-6,5);ctx.closePath()}else if(family==="container"){ctx.rect(-7,-6,14,13);ctx.moveTo(-7,-2);ctx.lineTo(7,-2)}else if(family==="food"){ctx.arc(0,1,6,0,Math.PI*2);ctx.moveTo(0,-5);ctx.quadraticCurveTo(2,-9,6,-8)}else if(family==="material"){ctx.moveTo(-8,5);ctx.lineTo(-5,-4);ctx.lineTo(0,-8);ctx.lineTo(7,-4);ctx.lineTo(8,4);ctx.closePath()}else{ctx.moveTo(0,-8);ctx.lineTo(8,0);ctx.lineTo(0,8);ctx.lineTo(-8,0);ctx.closePath()}ctx.fill();ctx.stroke();if(family==="weapon"||family==="ammunition"){ctx.lineWidth=1.5;ctx.strokeStyle="#202833";ctx.stroke()}ctx.restore()}
function appendFamilyIcon(parent,family,label){const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","-10 -10 20 20");svg.setAttribute("width","20");svg.setAttribute("height","20");svg.setAttribute("role","img");const labels={being:"Being",weapon:"weapon",ammunition:"arrow or ammunition",shield:"shield",armor:"breastplate armor",container:"container",food:"food",material:"material",misc:"other object"};svg.setAttribute("aria-label",labels[family]||label);svg.classList.add("category-icon",`icon-${family||"misc"}`);const path=document.createElementNS("http://www.w3.org/2000/svg","path");const d={being:"M0,-8a8,8 0 1,0 .01,0M-4,4h8",weapon:"M-8,7L7,-8M2,-8h6v6",ammunition:"M-8,7L7,-8M2,-8h6v6",shield:"M-7,-7H7L6,3 0,8 -6,3Z",armor:"M-7,-6 -3,-8 0,-5 3,-8 7,-6 6,5 0,8 -6,5Z",container:"M-7,-6H7V7H-7ZM-7,-2H7",food:"M-6,1a6,6 0 1,0 12,0a6,6 0 1,0 -12,0M0,-5Q2,-9 6,-8",material:"M-8,5 -5,-4 0,-8 7,-4 8,4Z",misc:"M0,-8 8,0 0,8 -8,0Z"};path.setAttribute("d",d[family]||d.misc);path.setAttribute("fill",family==="being"?"#9a3d55":family==="shield"?"#375f9d":"#7b5a20");path.setAttribute("stroke","#fff");path.setAttribute("stroke-width","1.5");svg.appendChild(path);parent.appendChild(svg);return svg}
function draw(s){const c=$('map'),ctx=c.getContext('2d'),dpr=Math.min(window.devicePixelRatio||1,2),w=c.clientWidth,h=c.clientHeight;c.width=Math.max(1,Math.round(w*dpr));c.height=Math.max(1,Math.round(h*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);mapView=null;if(s.state!=='active'){clearMapBeingHover();return}const m=s.map,mw=m.width_cells,mh=m.height_cells,pad=12,minX=0,maxX=m.origin_offset_meters[0]+(mw-1)*m.column_step_meters+m.hex_vertex_offsets_meters[0][0],minY=0,maxY=mh*m.row_step_meters+(mw>1?m.odd_column_offset_meters:0),sx=(w-2*pad)/(maxX-minX),sy=(h-2*pad)/(maxY-minY),scale=Math.min(sx,sy),ox=(w-(maxX-minX)*scale)/2,oy=(h-(maxY-minY)*scale)/2,toX=x=>ox+(x-minX)*scale,toY=y=>h-oy-(y-minY)*scale;mapView={m,w,h,minX,minY,scale,ox,oy,toX,toY};for(const e of (s.entities||[])){if(!e.position_meters||(e.category==='object'&&e.currently_observable!==true))continue;const ex=toX(e.position_meters.x),ey=toY(e.position_meters.y);drawFamilyMarker(ctx,e.icon_family|| (e.category==='being'?'being':'misc'),ex,ey);if(e.category==='being')drawFacingMarker(ctx,ex,ey,e.hex_facing,e.currently_observable!==true);ctx.fillStyle='#202533';ctx.font='11px system-ui';ctx.textAlign='left';ctx.fillText(e.name,ex+10,ey-8)}let columns=m.column_row_ranges;if(columns===null){columns=[];for(let col=0;col<mw;col++)columns.push([col,[[0,mh-1]]]);}ctx.strokeStyle='#d5dce5';ctx.lineWidth=1;ctx.beginPath();for(const [col,ranges] of columns){for(const [first,last] of ranges){for(let row=first;row<=last;row++){const cx=m.origin_offset_meters[0]+col*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(col%2)*m.odd_column_offset_meters;for(let i=0;i<6;i++){const a=m.hex_vertex_offsets_meters[i],b=m.hex_vertex_offsets_meters[(i+1)%6];if(i===0)ctx.moveTo(toX(cx+a[0]),toY(cy+a[1]));ctx.lineTo(toX(cx+b[0]),toY(cy+b[1]));}ctx.closePath();}}}ctx.stroke();const p=s.player.position_meters,px=toX(p.x),py=toY(p.y),plan=ownerMapMovement(s);if(plan?.destination_position_meters){const d=plan.destination_position_meters,dx=toX(d.x),dy=toY(d.y);ctx.save();ctx.setLineDash(plan.private_plan?[3,4]:[6,4]);ctx.strokeStyle=plan.private_plan?'#6e43a6':'#b45d16';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(px,py);ctx.lineTo(dx,dy);ctx.stroke();ctx.restore();ctx.beginPath();ctx.arc(dx,dy,7,0,Math.PI*2);ctx.strokeStyle=plan.private_plan?'#6e43a6':'#b45d16';ctx.lineWidth=2;ctx.stroke();}ctx.beginPath();ctx.arc(px,py,Math.max(7,Math.min(13,scale*.22)),0,Math.PI*2);ctx.fillStyle='#316ab0';ctx.fill();ctx.fillStyle='white';ctx.font='bold 12px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText((s.player.name.trim()[0]||'P').toUpperCase(),px,py);drawFacingMarker(ctx,px,py,s.player.hex_facing,false);ctx.textAlign='left';ctx.textBaseline='alphabetic';ctx.fillStyle='#202533';ctx.font='11px system-ui';ctx.fillText(s.player.name,px+10,py-8);if(mapBeingHoverEvent)updateMapBeingHover(mapBeingHoverEvent);}
let mapBeingHoverHandle=null,mapBeingHoverTooltip=null,mapBeingHoverEvent=null;
function clearMapBeingHover(){if(mapBeingHoverTooltip){mapBeingHoverTooltip.remove();mapBeingHoverTooltip=null}mapBeingHoverHandle=null;mapBeingHoverEvent=null}
function beingActivitySuffix(activity){const parts=[];if(Array.isArray(activity?.actions)&&activity.actions.length)parts.push(activity.actions.join(', '));if(activity?.movement_category)parts.push(`Move: ${activity.movement_category} → ${activity.movement_target||'destination'}`);return parts.length?' · '+parts.join(' · '):''}
function beingActivityText(entity){return entity&&entity.currently_observable?beingActivitySuffix(entity.apparent_activity):''}
function beingEvidenceText(entity){if(!entity||entity.category!=='being')return '';const p=entity.position_meters,position=p&&Number(p.z)!==0?` · z=${formatMeters(p.z)} m`:'',current=entity.currently_observable===true,previous=entity.previous_cell?`(${entity.previous_cell.column}, ${entity.previous_cell.row})`:'unknown';const facing=entity.hex_facing===null||entity.hex_facing===undefined?'facing unknown':`facing ${entity.hex_facing}/12${current?'':' (last known)'}`,posture=entity.posture?` · ${entity.posture}`:'',injury=entity.injury_category&&entity.injury_category!==entity.observed_state?` · ${entity.injury_category}`:'',state=entity.observed_state?` · observed state ${entity.observed_state}`:'';return `${position} · ${facing} · previous hex ${previous}${posture}${state}${injury}` }
function objectDesignationAndTypeLabel(entity){const type=String(entity?.type||'Object').trim()||'Object';if(entity?.designation_state==='unnamed')return type;const designation=String(entity?.name||'').trim();if(!designation||designation.toLocaleLowerCase()===type.toLocaleLowerCase())return designation||type;return `${designation} · ${type}`}
function objectHoverText(entity){if(!entity||entity.category!=='object'||entity.currently_observable!==true)return '';const p=entity.position_meters,position=p&&Number(p.z)!==0?` · z=${formatMeters(p.z)} m`:'';const custody=entity.custody_label||entity.equipment_status||entity.present_state||'';const condition=Array.isArray(entity.conditions)&&entity.conditions.length?entity.conditions.join(', '):entity.condition||'';const state=[custody,condition].filter(Boolean).join(' · ');return `${objectDesignationAndTypeLabel(entity)}${position}${state?` · ${state}`:''}` }
function currentHexEntries(s,cell){const same=(address)=>address&&address.column===cell.column&&address.row===cell.row,rows=[];const player=s.player;if(same(player?.cell)){rows.push({handle:player.handle,category:'being',name:player.name,type:s.character?.identity?.native_type||'Being',currently_observable:true,cell:player.cell,previous_cell:s.character?.movement?.previous_cell,position_meters:player.position_meters,hex_facing:player.hex_facing,posture:player.posture,injury_category:s.character?.condition?.observed_injury,hp_current:player.hp_current,hp_maximum:player.hp_maximum,evidence_time_seconds:s.time_seconds,observed_motion_interval:s.character?.movement?.observed_motion_interval,apparent_activity:s.player_apparent_activity})}for(const entity of(s.entities||[])){if(entity.currently_observable!==true||!['being','object'].includes(entity.category))continue;if(same(entity.cell)||same(entity.owner_cell))rows.push(entity)}const unique=new Map();for(const row of rows)if(row.handle)unique.set(row.handle,row);return [...unique.values()]}
function updateMapBeingHover(event){if(!mapView||!currentView){clearMapBeingHover();return}mapBeingHoverEvent={clientX:event.clientX,clientY:event.clientY};const cell=clickedCell(event);if(!cell){clearMapBeingHover();return}const key=`hex:${cell.column},${cell.row}`;if(mapBeingHoverHandle!==key||!mapBeingHoverTooltip){clearMapBeingHover();mapBeingHoverEvent={clientX:event.clientX,clientY:event.clientY};mapBeingHoverHandle=key;mapBeingHoverTooltip=document.createElement('div');mapBeingHoverTooltip.className='being-hover-info map-being-hover-info';mapBeingHoverTooltip.setAttribute('role','tooltip');document.body.appendChild(mapBeingHoverTooltip)}mapBeingHoverTooltip.replaceChildren();const heading=document.createElement('div');heading.textContent=`Hex (${cell.column}, ${cell.row})`;mapBeingHoverTooltip.appendChild(heading);const entries=currentHexEntries(currentView,cell);if(!entries.length){const empty=document.createElement('div');empty.textContent='No currently perceived Beings or Objects';mapBeingHoverTooltip.appendChild(empty)}for(const entity of entries){const line=document.createElement('div');line.textContent=entity.category==='object'?objectHoverText(entity):`${entity.name} · ${entity.type}${entity.handle===currentView.player?.handle&&Number.isFinite(entity.hp_current)&&Number.isFinite(entity.hp_maximum)?` · HP ${entity.hp_current}/${entity.hp_maximum}`:''}${beingEvidenceText(entity)}${beingActivityText(entity)}`;mapBeingHoverTooltip.appendChild(line);if(entity.category==='being'&&entity.injury_category){const bar=createInjuryBar(entity.injury_category,entity.currently_observable!==true,entity.observed_state);if(bar)mapBeingHoverTooltip.appendChild(bar)}}mapBeingHoverTooltip.style.whiteSpace='pre-line';mapBeingHoverTooltip.style.left=String(event.clientX+12)+'px';mapBeingHoverTooltip.style.top=String(event.clientY+12)+'px'}
let popupKind=null,popupTrigger=null;
let activePopupActionDraft=null,suppressPopupStateRender=false;
let persistentActionsActive=false;function popupActionContext(s){if(persistentActionsActive&&s?.character)return `player:${s.player?.name||s.character.identity.display_name}`;if(popupKind==='character'&&s?.character)return `player:${s.player?.name||s.character.identity.display_name}`;if(popupKind==='entity'&&s?.selected_entity)return `entity:${s.selected_entity.handle}`;return null}
function ensurePopupActionDraft(s){const context=popupActionContext(s);if(!context){activePopupActionDraft=null;updatePopupCommitControls();return}if(activePopupActionDraft?.context===context)return;activePopupActionDraft={context,opening:{requests:[],targets:{},parameters:{},designation:null},requests:[],targets:{},parameters:{},designation:null,replacePending:false,committing:false,openingCaptured:false};updatePopupCommitControls();renderActionDraftPanel()}
function stagePopupAction(path,body,sequence){if(!activePopupActionDraft)return;activePopupActionDraft.requests.push({path,body:body===undefined?undefined:JSON.parse(JSON.stringify(body)),sequence,name:activeDraftActionName||path.split('/').pop(),action_id:activeDraftActionId||null});if(activeDraftActionId){const row=[...$('dialogBody').querySelectorAll('.action-row'),...$('persistentActionContent').querySelectorAll('.action-row')].find(item=>item.dataset.actionId===activeDraftActionId);if(row){row.classList.add('is-drafted');for(const control of row.querySelectorAll('.combat-strategy-allocation select'))control.disabled=false;if(row.children[0])row.children[0].className=(row.children[0].className+' selected').trim()}}activeDraftActionName=null;activeDraftActionId=null;suppressPopupStateRender=true;renderActionDraftPanel()}
let activeDraftActionName=null,activeDraftActionId=null;
let actionTargetProjectionCache=new Map(),pendingActionTargetPreviews=new Set();
function actionTargetCacheKey(actionId,handle){return `${actionId}|${handle||''}`}
async function previewPopupActionTarget(actionId,handle){const context=activePopupActionDraft?.context,key=String(handle||'');if(pendingActionTargetPreviews.has(key))return;pendingActionTargetPreviews.add(key);try{const state=await nativeReq('/api/generated/action-target-preview',{handle:handle||null});if(!activePopupActionDraft||activePopupActionDraft.context!==context)return;for(const entry of state.action_catalog?.entries||[])actionTargetProjectionCache.set(actionTargetCacheKey(entry.action_id,handle),entry);if(currentView){if($('actionConfigurationDialog').open&&!multiActionReview)renderActionConfiguration();else if(persistentActionsActive)renderPersistentActions(currentView);else renderPopup(currentView)}}catch(error){$('error').textContent=`Eligibility preview unavailable; no Action was scheduled. ${error.message}`}finally{pendingActionTargetPreviews.delete(key)}}
function bindPopupDraftControls(){const body=$('dialogBody'),draft=activePopupActionDraft;if(!body||!draft)return;let index=0,bound=0;const visit=(node,scope)=>{if(node.className==='action-row')scope=`action:${node.dataset.actionId}`;else if(node.className==='action-program-composer')scope='program';if((node.tagName==='INPUT'||node.tagName==='SELECT'||node.tagName==='TEXTAREA')&&node.dataset.designationEditor!=='true'){bound++;const label=node.getAttribute('aria-label')||node.id||String(index++),key=`${scope||'popup'}|${label}`;if(Object.prototype.hasOwnProperty.call(draft.parameters,key))node.value=draft.parameters[key];const save=()=>{if(activePopupActionDraft===draft)draft.parameters[key]=node.value};node.addEventListener('change',save);node.addEventListener('input',save)}for(const child of node.children||[])visit(child,scope)};visit(body,null);const persistent=$('persistentActionContent');if(persistent)visit(persistent,null);const configuration=$('actionConfigurationContent');if(configuration)visit(configuration,null);if(!draft.openingCaptured&&bound){draft.opening={requests:[],targets:JSON.parse(JSON.stringify(draft.targets)),parameters:JSON.parse(JSON.stringify(draft.parameters)),designation:JSON.parse(JSON.stringify(draft.designation))};draft.openingCaptured=true}}
function renderActionDraftPanel(){const body=$('dialogBody');if(!body||!activePopupActionDraft)return;bindPopupDraftControls();const prior=body.querySelector('#actionDraftPanel');if(prior)prior.remove();const panel=document.createElement('section');panel.id='actionDraftPanel';panel.className='action-draft';const heading=document.createElement('h3');heading.textContent='Action draft';panel.appendChild(heading);const note=document.createElement('p');note.textContent=activePopupActionDraft.requests.length?`${activePopupActionDraft.requests.length} staged selection${activePopupActionDraft.requests.length===1?'':'s'} · no Action is scheduled until Commit.`:'Choose Actions and set their parameters; no Action is scheduled until Commit.';panel.appendChild(note);for(const [index,item]of activePopupActionDraft.requests.entries()){const row=document.createElement('div');row.className='action-draft-item';const label=document.createElement('span');label.textContent=`${index+1}. ${item.name}`;row.appendChild(label);const remove=document.createElement('button');remove.type='button';remove.textContent='Remove';remove.setAttribute('aria-label',`Remove draft item ${index+1}`);remove.addEventListener('click',()=>{activePopupActionDraft.requests.splice(index,1);renderActionDraftPanel()});row.appendChild(remove);panel.appendChild(row)}body.appendChild(panel);updatePopupCommitControls();if(typeof renderPersistentActionDraft==='function')renderPersistentActionDraft()}
function updatePopupCommitControls(){const commit=$('dialogCommit'),undo=$('dialogUndo'),set=$('dialogSet'),hint=$('dialogMapHint');if(!commit)return;const hasDraft=!!activePopupActionDraft;commit.textContent=hasDraft?'Commit':'Close';commit.disabled=!!activePopupActionDraft?.committing;undo.hidden=!hasDraft;undo.disabled=!!activePopupActionDraft?.committing;if(set){set.hidden=!hasDraft;set.disabled=!!activePopupActionDraft?.committing}if(hint)hint.hidden=!hasDraft}
function undoActionDraft(){if(!activePopupActionDraft||activePopupActionDraft.committing)return;activePopupActionDraft.requests=JSON.parse(JSON.stringify(activePopupActionDraft.opening.requests));activePopupActionDraft.targets=JSON.parse(JSON.stringify(activePopupActionDraft.opening.targets));activePopupActionDraft.parameters=JSON.parse(JSON.stringify(activePopupActionDraft.opening.parameters));activePopupActionDraft.designation=JSON.parse(JSON.stringify(activePopupActionDraft.opening.designation));if(currentView){if(persistentActionsActive)renderPersistentActions(currentView);else renderPopup(currentView)}$('error').textContent='Draft restored to its opening selections. Encounter time and native state are unchanged.'}
function draftProgramComponent(item){
 const b=item.body||{},handle=b.handle;
 switch(item.path){
  case '/api/generated/run':return {kind:'run',handle:null};
  case '/api/generated/touch':return {kind:'touch',handle};
  case '/api/generated/melee-strike':{
   const {charge,...configuration}=b;return {kind:b.charge?'charge':'melee',...configuration};
  }
  case '/api/generated/grappling':
   if(b.exit_cell)return undefined;
   if(['grab object','wrest'].includes(b.action)||b.grip_location_m!==undefined)
    return {kind:'object-contact',...b};
   return {kind:'contact',...b};
  case '/api/generated/feint':return {kind:'feint',...b};
  case '/api/generated/object-strike':return {kind:'object-strike',...b};
  case '/api/generated/disarm':return {kind:'disarm',...b};
  case '/api/generated/break-weapon':
  case '/api/generated/break-weapon-unarmed':return {kind:'break-weapon',handle,unarmed:item.path.endsWith('unarmed')};
  case '/api/generated/coup-de-grace':return {kind:'coup-de-grace',...b};
  case '/api/generated/dodge':return handle?{kind:'dodge',handle}:{kind:'dodge-prepare',handle:null,strategy:{defense:b.defense,timing:b.timing}};
  case '/api/generated/parry':
   return handle&&b.weapon_handle?{kind:'parry',...b}:undefined;
  case '/api/generated/block':return {kind:'block',...b};
  case '/api/generated/in-situ-position':return {kind:'in-situ-position',handle:null,...b};
  case '/api/generated/yield':return {kind:'yield',handle};
  case '/api/generated/pickup':return {kind:'pickup',handle};
  case '/api/generated/ready-weapon':return {kind:'ready-weapon',...b};
  case '/api/generated/ready-preparation':return {kind:'ready-preparation',...b};
  case '/api/generated/delay':return {kind:'delay'};
  default:return undefined;
 }
}
function incompleteActionDraftReason(item){const body=item.body||{};if(item.path==='/api/generated/melee-strike'){if(typeof body.handle!=='string'||!body.handle)return 'Choose an opposing Being before committing this attack.';if(typeof body.weapon_handle!=='string'||!body.weapon_handle)return 'Choose a held weapon and grip before committing this attack.'}if(item.path==='/api/generated/object-strike'){if(typeof body.handle!=='string'||!body.handle)return 'Choose a perceived Object before committing this strike.';if(typeof body.weapon_handle!=='string'||!body.weapon_handle)return 'Choose a held weapon before committing this strike.'}return null}
function cleanNativeActionProgramPayload(payload){const allowed=new Set(['kind','handle','action','motion','hand','position','unarmed','two_handed','shield_bash','value','shield_handle','weapon_handle','launcher_handle','ammunition_handle','crew_handles','aim_mode','aim_position','aim_radius_m','aim_feature_id','body_region','projectile_handle','actor_handle','grip_location_m','size_points','timing_points','coup_de_grace','direction','willing','deflect_polar_degrees','deflect_azimuth_degrees','start_offset_seconds','priority_penalty','strategy']);return {...payload,components:payload.components.map(component=>Object.fromEntries(Object.entries(component).filter(([key])=>allowed.has(key))))}}
function combinePopupDraft(){const components=[];for(const item of activePopupActionDraft.requests){const incomplete=incompleteActionDraftReason(item);if(incomplete)return {error:incomplete};if(item.path==='/api/generated/action-program'){components.push(...item.body.components);continue}const component=draftProgramComponent(item);if(component===undefined)return {error:`${item.name} cannot be combined atomically with the other draft selections by the current native Action program contract.`};components.push(component)}if(components.length<1||components.length>4)return {error:'The native Action program accepts one to four compatible ordered components.'};return {payload:{components,...(activePopupActionDraft?.replacePending?{replace_pending:true}:{})}}}
async function submitActionDraft(keepOpen=false){
 const draft=activePopupActionDraft;if(!draft)return closeEntityPopup();if(draft.committing)return;
 const designation=(draft.designation&&draft.designation.name!==draft.designation.original)?{handle:draft.designation.handle,name:draft.designation.name}:null;
 if(!draft.requests.length&&!designation){if(!keepOpen)closeEntityPopup();return}
 for(const item of draft.requests){const incomplete=incompleteActionDraftReason(item);if(incomplete){$('error').textContent=incomplete;return}}
 let path='/api/generated/action-program',payload;
 const designationField=designation?{designation}:{};
 if(draft.requests.length===1){
  const item=draft.requests[0],component=draftProgramComponent(item);
  if(component===undefined){if(designation){$('error').textContent='This Action cannot be combined atomically with a designation edit; no change was submitted.';return}({path,body:payload}=item)}
  else{payload={components:[component],...designationField};if(draft.replacePending)payload.replace_pending=true}
 }else if(draft.requests.length>1){
  const combined=combinePopupDraft();if(combined.error){$('error').textContent=combined.error;return}payload={...combined.payload,...designationField}
 }else payload={components:[],designation};
 if(path==='/api/generated/action-program'&&Array.isArray(payload?.components))payload=cleanNativeActionProgramPayload(payload);
 draft.committing=true;updatePopupCommitControls();const sequence=traceUI(keepOpen?'popup_action_draft_set':'popup_action_draft_committed',{count:draft.requests.length,designation:!!designation});
 return serializeMutation(async()=>{let accepted=false;try{
   const state=await nativeReq(path,payload,sequence,!!draft.replacePrivate);accepted=true;
  if(keepOpen){draft.requests=[];draft.targets={};draft.parameters={};draft.designation=null;draft.replacePending=false;draft.opening={requests:[],targets:{},parameters:{},designation:null};draft.openingCaptured=false}
  show(state);
  if(keepOpen){if(persistentActionsActive)renderPersistentActions(state);else renderPopup(state);$('error').textContent=state.lan?.enabled?`Your Action and target are staged privately for Ready; native scheduling waits until both players are ready.`:`Set accepted by the native scheduler. Encounter time remains ${state.time_seconds} s; use Advance to resolve Actions.`}
  else{$('error').textContent=state.lan?.enabled?`Your Action and target are staged privately for Ready; native scheduling waits until both players are ready.`:`Native Action commitment accepted. Encounter time remains ${state.time_seconds} s until the next native boundary is advanced.`;if(!persistentActionsActive)closeEntityPopup();else{draft.requests=[];draft.targets={};draft.parameters={};draft.designation=null;draft.replacePending=false;draft.opening={requests:[],targets:{},parameters:{},designation:null};draft.openingCaptured=false;renderPersistentActions(state)}}
  return true;
 }catch(error){if(accepted){$('error').textContent='The server accepted the submission, but the display could not refresh. Refresh before choosing again.';return true}
 $('error').textContent=`${keepOpen?'Set':'Commit'} refused; the draft remains open. ${error.message}`;return false}
 finally{if(activePopupActionDraft===draft){draft.committing=false;updatePopupCommitControls()}}})
}
function commitActionDraft(){return submitActionDraft(false)}function setActionDraft(){return submitActionDraft(true)}
function conciseEntityLabel(e){const parts=[];for(const value of [e.name,e.type,e.present_state]){const text=(value||'').trim();if(text&&!parts.some(part=>part.toLocaleLowerCase()===text.toLocaleLowerCase()))parts.push(text)}if(e.cell)parts.push(`hex (${e.cell.column}, ${e.cell.row})`);return parts.join(' · ')||'Entity'}
function inspectEntity(handle,trigger){inspectionOwnSelected=false;clearMapBeingHover();if($('entityDialog').open)closeEntityPopup();const sequence=traceUI('entity_selected');return serializeMutation(async()=>{try{popupKind=null;show(await req('/api/generated/inspect',{handle},sequence));$('objectInformationSection').open=true;$('objectInformationSection').scrollIntoView({block:'nearest'})}catch(error){$('error').textContent=error.message;try{await refresh()}catch(_){}}})}
function openCharacterPopup(trigger){if(!currentView||!currentView.character)return;popupKind='character';popupTrigger=trigger;const sequence=traceUI('character_sheet_opened');if(sequence!==null){}renderPopup(currentView);if(!$('entityDialog').open)$('entityDialog').showModal();$('dialogCommit').focus()}
let selectedHex=null;function openHexPopup(cell,trigger){selectedHex=cell;popupKind='hex';popupTrigger=trigger;renderPopup(currentView);if(!$('entityDialog').open)$('entityDialog').showModal();$('dialogCommit').focus()}function moveToSelectedHex(){if(!selectedHex||!currentView)return;const cell=selectedHex,rate=movePreferences.rate,policy=movePreferences.policy,sequence=traceUI('destination_request_queued',{...cell,rate,facing_policy:policy});closeEntityPopup();return serializeMutation(async()=>{try{const state=await nativeReq('/api/generated/destination',{...cell,rate,facing_policy:policy},sequence);movePreferences={mode:'fixed',rate,policy,cell,target:''};traceUI('destination_request_accepted',cell);show(state);planUpdateFailure=null;$('error').textContent=state.movement_outcome==='already_at_destination'?'That hex is your current position. Choose a different hex.':'Destination plan accepted.'}catch(error){$('error').textContent=error.message;await refresh()}})}function renderHexPopup(s){const cell=selectedHex;if(!cell)return;const body=$('dialogBody');body.replaceChildren();$('dialogTitle').textContent=`Hex (${cell.column}, ${cell.row})`;const note=document.createElement('p');note.textContent='Observer-perceptible Beings and Objects in this hex, including equipment visibly held or worn by its occupants.';body.appendChild(note);const move=document.createElement('button');move.type='button';move.id='moveToSelectedHex';move.textContent='Move to this hex';move.disabled=!s.movement_available;move.title=s.movement_reason||'Choose a movement rate and facing policy, then plan movement to this hex.';move.addEventListener('click',moveToSelectedHex);body.appendChild(move);const entries=(s.entities||[]).filter(e=>e.currently_observable&&((e.cell&&e.cell.column===cell.column&&e.cell.row===cell.row)||(e.owner_cell&&e.owner_cell.column===cell.column&&e.owner_cell.row===cell.row)));if(!entries.length){const empty=document.createElement('p');empty.textContent='No observer-perceptible Being or Object is recorded here.';body.appendChild(empty);return}const list=document.createElement('ul');list.className='hex-contents';for(const e of entries){const item=document.createElement('li'),button=document.createElement('button');button.type='button';button.dataset.handle=e.handle;appendFamilyIcon(button,e.icon_family,e.icon_family||e.category);const label=document.createElement('span');label.textContent=`${conciseEntityLabel(e)} · ${e.custody_label||e.equipment_status||e.present_state}`;button.appendChild(label);button.addEventListener('click',()=>inspectEntity(e.handle,button));item.appendChild(button);list.appendChild(item)}body.appendChild(list)}
function closeEntityPopup(){const dialog=$('entityDialog');if(dialog.open)dialog.close();else activePopupActionDraft=null;}
$('dialogCommit').addEventListener('click',commitActionDraft);$('dialogSet').addEventListener('click',setActionDraft);$('dialogUndo').addEventListener('click',undoActionDraft);$('dialogDiscard').addEventListener('click',closeEntityPopup);
$('entityDialog').addEventListener('cancel',()=>{activePopupActionDraft=null});$('entityDialog').addEventListener('click',event=>{if(event.target===$('entityDialog'))$('entityDialog').close()});$('entityDialog').addEventListener('close',()=>{activePopupActionDraft=null;popupKind=null;const trigger=popupTrigger;popupTrigger=null;if(trigger&&typeof trigger.focus==='function')trigger.focus()});window.addEventListener('blur',clearMapBeingHover);
function formatMeters(value){return Number(value).toFixed(2)}
function formatWholeSeconds(value){const number=Math.round(Number(value));return String(Object.is(number,-0)?0:number)}
function formatSeconds(value){const number=Number(value);return (Object.is(number,-0)||Math.abs(number)<0.05?0:number).toFixed(1)}
const INJURY_BAR_CATEGORIES=[['essentially unaffected',5],['slightly wounded',15],['wounded',50],['heavily wounded',30]];
function createInjuryBar(category,stale=false,observedState=null){if(!INJURY_BAR_CATEGORIES.some(([name])=>name===category))return null;const wrap=document.createElement('div');wrap.className='injury-status';const label=document.createElement('div');label.className='injury-bar-label';label.textContent=observedState?`${stale?'Last known observed state: ':'Observed state: '}${observedState}`:(stale?'Last known observed injury: ':'Observed injury: ')+category;wrap.appendChild(label);const bar=document.createElement('div');bar.className='injury-bar'+(stale?' stale':'');bar.setAttribute('role','img');bar.setAttribute('aria-label',label.textContent);for(const [name,width]of INJURY_BAR_CATEGORIES){const segment=document.createElement('span');segment.className='injury-segment';segment.dataset.category=name;segment.style.width=width+'%';segment.setAttribute('aria-current',String(name===category));bar.appendChild(segment)}wrap.appendChild(bar);return wrap}
function resolutionFactLabel(name){const labels={distance:'Distance to target',relative_charge_speed_yd_s:'Relative charge speed',rolls:'Native contest rolls',initiator_total:'Initiator total',occupant_total:'Defender total',margin:'Contest margin',maximum_landing_hexes:'Maximum landing distance',displacement:'Movement displacement',effective_energy_j:'Effective launch energy',projectile_mass_kg:'Projectile mass',launch_speed_m_s:'Launch speed',accuracy_total:'Accuracy total',accuracy_dc:'Accuracy difficulty',accuracy_success:'Accuracy succeeded',accuracy_outcome:'Accuracy result',failure_margin:'Failure margin',miss_direction:'Miss direction',path_status:'Physical path result',discovery_dc:'Discovery difficulty',effective_dc:'Effective difficulty',racial_action_bonus:'Applicable racial Action bonus',observation_id:'Native observation identity',attack_roll_after_block_and_yield:'Attack roll after Block/Yield',attacker_skill_rank:'Skill rank used to form Strategy pool (not added again)',attack_strategy:'Attack Strategy allocation',attack_effective_total:'Attack modifiers total (Strategy plus applicable modifiers)',attack_defense_margin:'True attack margin',final_modified_attack_roll:'Final modified attack roll',attack_roll_succeeds:'Attack roll meets effective DC',circumstantial_attack_dc_adjustment:'Circumstantial attack DC adjustment',multiple_action_priority_penalty:'Multi-action priority penalty',offhand_penalty:'Off-hand penalty',armor_check_penalty:'Armor check penalty',buckler_penalty:'Buckler penalty',feint_bonus:'Feint bonus',pin_bonus:'Pin bonus',charge_bonus:'Charge bonus',pole_set_charge_bonus:'Set-charge bonus',defender_base_strategy:'Defender Strategy allocation',parry_bonus:'Parry bonus',defender_effective_total:'Defense modifiers total',fatigue_ability_adjustment:'Fatigue ability adjustment',effective_difficulty:'Effective attack difficulty',weapon_damage_die_sides:'Weapon damage die',weapon_damage_penetration:'Weapon penetration types',armor_selected_penetration:'Armor-selected penetration type',armor_selected_hardness:'Selected armor hardness',armor_selected_stopping_power:'Selected armor stopping power',extra_damage_added:'Extra damage added',ordinary_damage_dice:'Ordinary damage dice',weapon_damage_multiplier:'Weapon damage multiplier',critical_damage_uses_second_die:'Critical adds a second damage die',damage_recipient_is_declared_target:'Damage recipient is declared target',automatic_critical:'Automatic critical against eligible helpless target',attack_roll_required:'Attack roll required',target_helpless_at_snapshot:'Target was helpless at resolution',saving_throw_count:'Saving throws made',coup_damage_dealt:'Coup damage dealt',coup_fortitude_success:'Coup Fortitude save succeeded',attack_roll:'Attack roll',target_size_adjustment:'Target size modifier',attacker_fatigue_adjustment:'Attacker fatigue modifier',attended_target:'Target is attended',defender_strategy:'Defender Strategy allocation',base_attack_dc:'Base attack DC',effective_attack_dc:'Effective attack DC',attack_total:'Attack total',attack_margin:'True attack margin',extra_damage_allocation:'Extra damage allocation',raw_damage_before_hardness:'Damage before Object hardness',target_hardness:'Target Object hardness',object_damage:'Object damage',critical:'Critical hit',attacker_roll:'Attacker roll',defender_roll:'Defender roll',attacker_total:'Attacker total',defender_total:'Defender total',attacker_strategy:'Attacker Strategy allocation',attacker_ungrappled_bonus:'Defender ungrappled bonus',attacker_fatigue_adjustment:'Attacker fatigue modifier',defender_ungrappled_bonus:'Defender ungrappled bonus',defense_margin:'Defense margin',defense_succeeded:'Defense succeeded',contest_margin:'Contest margin',contest_1_label:'Contest type',contest_1_subject:'Contest side',contest_1_dice_values:'Contest dice',contest_1_ability_modifier:'Ability modifier',contest_1_skill_modifier:'Skill modifier',contest_1_situational_modifier:'Situational modifier',contest_1_total:'Contest total',contest_2_label:'Contest type',contest_2_subject:'Contest side',contest_2_dice_values:'Contest dice',contest_2_ability_modifier:'Ability modifier',contest_2_skill_modifier:'Skill modifier',contest_2_situational_modifier:'Situational modifier',contest_2_total:'Contest total'};return labels[name]||name.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase())}
function resolutionDrawLabel(draw,index){const purpose=String(draw.purpose||'');if(/^1d\d+(?:[+-]\d+)?$/.test(purpose))return `${index+1}. ${purpose} roll: ${draw.value}`;if(purpose==='shield_choice_index')return `Shield choice among ${draw.sides}: native index ${draw.value}`;if(purpose.startsWith('grip_release:'))return `Grip release check (${purpose.split(':').at(-1)}): native draw ${draw.value}`;return `${index+1}. ${resolutionFactLabel(purpose)}: ${draw.value} (range ${draw.sides})`}
function resolutionComponentLabel(name){return ({body:'Body damage',critical_bypass:'Critical damage bypassing armor and shield',armor:'Armor durability damage',shield:'Shield durability damage',object:'Object damage'})[name]||resolutionFactLabel(name)}
function renderArenaInventory(s){const root=$('arenaInventory'),counts=$('arenaInventoryCounts');root.replaceChildren();const entities=Array.isArray(s.entities)?s.entities:[],positioned=entities.filter(e=>(e.category==='being'||e.category==='object')&&e.currently_observable===true&&e.position_meters),beings=positioned.filter(e=>e.category==='being'),objects=positioned.filter(e=>e.category==='object'),custody=entities.filter(e=>e.category==='object'&&e.currently_observable===true&&e.custody_label),lastKnown=entities.filter(e=>e.currently_observable===false&&(e.position_meters||e.present_state==='observed_by_search'));counts.textContent=`Currently perceived and positioned: ${beings.length} Being(s), ${objects.length} Object(s). Known carried/worn/held Objects: ${custody.length}. Last-known or Search evidence: ${lastKnown.length}.`;for(const e of entities.filter(e=>positioned.includes(e)||custody.includes(e)||lastKnown.includes(e))){const item=document.createElement('li');const location=e.position_meters?`at (${formatMeters(e.position_meters.x)}, ${formatMeters(e.position_meters.y)}, ${formatMeters(e.position_meters.z)}) m`:e.cell?`in hex (${e.cell.column}, ${e.cell.row})`:'position unknown';const evidence=e.currently_observable?'currently perceived':e.present_state==='observed_by_search'?`Search evidence from t=${formatSeconds(e.evidence_time_seconds??e.time_seconds)} s`:`last known at t=${formatSeconds(e.evidence_time_seconds??e.time_seconds)} s`;item.textContent=`${e.category==='being'?'Being':'Object'} · ${e.name} · ${e.type||'type unknown'} · ${e.custody_label||e.equipment_status||e.present_state||'unclassified'} · ${location} · ${evidence}`;root.appendChild(item)}if(!root.children.length){const empty=document.createElement('li');empty.textContent='No positioned or carried items are currently represented in this observer’s evidence.';root.appendChild(empty)}}
function displayResolutionValue(name,value){if(name==='distance'&&typeof value==='number')return formatMeters(value)+' m';return JSON.stringify(value)}
function historyEntryText(e){if(e.kind==='action_outcome'){const damage=(e.damage||[]).map(row=>` · ${row.target} ${Object.entries(row.components).map(([name,value])=>`${resolutionComponentLabel(name)} ${value}`).join(', ')}`).join('');const condition=e.injury_category?` · ${e.injury_category}`:'';return `t=${formatWholeSeconds(e.time_seconds)} s · ${e.actor} ${e.action}${e.target?` → ${e.target}`:''}${e.instrument?` using ${e.instrument}`:''} · ${e.outcome}${damage}${condition}`}const changed=new Set(e.changes||[]),details=[];if(changed.has('first_observed'))details.push(`first observed as ${e.present_state}${e.identity_label?` · ${e.identity_label}`:''}`);if(changed.has('presence'))details.push(`state ${e.present_state}`);if(changed.has('identification'))details.push(`identified as ${e.name} · ${e.type}`);if(changed.has('position')&&e.position_meters)details.push(`position (${formatMeters(e.position_meters.x)}, ${formatMeters(e.position_meters.y)}, ${formatMeters(e.position_meters.z)}) m`);if(changed.has('movement')&&e.observed_motion_interval){const m=e.observed_motion_interval;details.push(`moving during ${formatWholeSeconds(m[0])}–${formatWholeSeconds(m[1])} s at (${formatMeters(m[2])}, ${formatMeters(m[3])}, ${formatMeters(m[4])}) m/s`)}if(changed.has('custody'))details.push(`${e.equipment_status||e.present_state}${e.possessor_name?` by ${e.possessor_name}`:''}`);if(changed.has('facing'))details.push(e.hex_facing===null||e.hex_facing===undefined?'facing unknown':`facing ${e.hex_facing}/12`);if(changed.has('posture')&&e.posture)details.push(e.posture);if(changed.has('condition')&&e.injury_category)details.push(e.injury_category);if(changed.has('visibility'))details.push(e.currently_observable?'visible again':'current observation lost');if(!details.length)details.push('observer evidence updated');const state=e.currently_observable?'currently evidenced':`last known · visibility changed at boundary ${e.visibility_boundary}`;return `t=${formatWholeSeconds(e.time_seconds)} s · ${e.identity_label?e.identity_label+' · ':''}${e.name} · ${details.join(' · ')} · ${state}`}
function appendObservationHistoryRows(rows){const root=$('observationHistory'),section=$('observationHistorySection');section.hidden=false;if(rows.length&&root.children.length===1&&root.children[0].textContent==='No recorded observations.')root.replaceChildren();if(!rows.length&&root.children.length===0){const item=document.createElement('li');item.textContent='No recorded observations.';root.appendChild(item);return}for(const e of rows){const item=document.createElement('li');item.textContent=historyEntryText(e);root.appendChild(item)}}
function renderObservationHistory(s){const section=$('observationHistorySection'),root=$('observationHistory');root.replaceChildren();const rows=s.observation_history||[];section.hidden=s.state!=='active';if(!rows.length){appendObservationHistoryRows([]);return}appendObservationHistoryRows(rows)}
let calculationLedgerRows=[];
let displayedDiagnosticRevision=null;
function diagnosticResponseIsCurrent(s){const revision=Number.isSafeInteger(s?.diagnostic_revision)?s.diagnostic_revision:0;return displayedDiagnosticRevision===null||revision>=displayedDiagnosticRevision}
function calculationLedgerEntryText(e,index=1){
 const c=e.calculation||{},target=e.target||'',actor=e.actor||'Unknown actor',action=e.action||'Action',instrument=e.instrument?` using ${e.instrument}`:'',outcome=e.outcome||'unavailable';
 const parameters=new Map();for(const fact of c.native_facts||[])if(fact.name==='resolution_parameters'&&Array.isArray(fact.value))for(const [name,value]of fact.value)parameters.set(name,value);
 const targetIdentity=c.declaration_inputs?.target_id||e.target_id||null;const targetChange=(c.diagnostic_targets||[]).find(row=>targetIdentity?row.id===targetIdentity:row.name===target)||null;
 const damage=targetChange&&Number.isFinite(targetChange.hp_before)&&Number.isFinite(targetChange.hp_after)?Math.max(0,targetChange.hp_before-targetChange.hp_after):null;
 const resultLabel=outcome==='hit'?(damage===null?'hit; body damage unavailable':`hit for ${damage} point${damage===1?'':'s'}`):outcome;
 const lines=[`${index}. [t=${formatWholeSeconds(e.time_seconds)} s] ${actor} ${action}${target?` → ${target}`:''}${instrument} · ${resultLabel}`];
 if(c.status==='unavailable'){lines.push(`  Calculation: ${c.reason||'unavailable in the committed receipt.'}`);return lines.join('\n')}
 if(c.strategy){const timing=c.timing||{};lines.push(`  Strategy: attack ${c.strategy.attack??0}, defense ${c.strategy.defense??0}, timing ${timing.seconds_saved===undefined?'unavailable':`${Number(timing.seconds_saved)?'−':''}${formatSeconds(timing.seconds_saved)} s`} (${c.strategy.timing??0} point${c.strategy.timing===1?'':'s'}), extra damage ${c.strategy.extra_damage??0}`)}
 const duration=Number(c.duration_seconds);if(Number.isFinite(duration))lines.push(`  Action duration: ${formatSeconds(duration)} s`);
 const distance=(c.native_facts||[]).find(f=>f.name==='distance');if(distance&&Number.isFinite(Number(distance.value)))lines.push(`  Distance to target: ${formatMeters(distance.value)} m`);
 if((c.draws||[]).length){lines.push('  Rolls:');for(const draw of c.draws||[])lines.push(`    ${resolutionDrawLabel(draw,0)}`)}
 const labels={base_attack_dc:'Base attack DC',circumstantial_attack_dc_adjustment:'Circumstantial attack DC adjustment',effective_attack_dc:'Effective attack DC',final_modified_attack_roll:'Modified attack roll',attack_roll_succeeds:'Attack roll meets DC',attacker_skill_rank:'Attacker skill bonus',attack_strategy:'Attack Strategy',attack_effective_total:'Attack modifiers total',defender_base_strategy:'Defender base Strategy',defender_effective_total:'Defender modifiers total',parry_bonus:'Parry bonus',offhand_penalty:'Off-hand penalty',armor_check_penalty:'Armor check penalty',buckler_penalty:'Buckler penalty',multiple_action_priority_penalty:'Multiple Action penalty',effective_difficulty:'Effective attack difficulty (distinct native field)',attack_defense_margin:'Margin of success',weapon_damage_die_sides:'Weapon damage die',weapon_damage_penetration:'Weapon penetration',armor_selected_penetration:'Selected penetration type',armor_selected_hardness:'Selected armor hardness',armor_selected_stopping_power:'Selected armor stopping power',extra_damage_added:'Extra damage added',critical_damage_uses_second_die:'Critical damage uses a second weapon die'};
 const selected=['base_attack_dc','circumstantial_attack_dc_adjustment','effective_attack_dc','final_modified_attack_roll','attacker_skill_rank','attack_strategy','attack_effective_total','defender_base_strategy','defender_effective_total','parry_bonus','offhand_penalty','armor_check_penalty','buckler_penalty','multiple_action_priority_penalty','attack_defense_margin','weapon_damage_die_sides','weapon_damage_penetration','armor_selected_penetration','armor_selected_hardness','armor_selected_stopping_power','extra_damage_added','critical_damage_uses_second_die'];
 if(parameters.has('effective_difficulty')&&parameters.get('effective_difficulty')!==parameters.get('effective_attack_dc'))selected.splice(selected.indexOf('effective_attack_dc')+1,0,'effective_difficulty');
 const present=selected.filter(name=>parameters.has(name));if(present.length){lines.push('  Outcome:');lines.push('    Hit parameters:');for(const name of present)lines.push(`      ${labels[name]}: ${displayResolutionValue(name,parameters.get(name))}`)}
 for(const effect of c.native_effects||[]){if(effect.kind==='protection'){const layer=effect.layer==='armor'?' armor':' '+effect.layer;lines.push(`    Effects: ${effect.target||target}${layer}: incoming ${effect.incoming??'unavailable'}, passed ${effect.passed??'unavailable'}${effect.hardness===null||effect.hardness===undefined?'':`; hardness ${effect.hardness}; stopping power ${effect.stopping_power}`}${effect.penetration_type?`; penetration ${effect.penetration_type}`:''}`)}else if(effect.kind==='damage')lines.push(`    Effects: ${effect.target||target} ${effect.component||'body'} damage: ${effect.amount??'unavailable'}`)}
 const actorIdentity=c.declaration_inputs?.actor_id||null;for(const row of c.diagnostic_targets||[])if(row.hp_before!==null&&row.hp_before!==undefined&&row.hp_after!==null&&row.hp_after!==undefined){const label=row.id===actorIdentity?actor:(row.id===targetIdentity?target:(row.name||'Being'));lines.push(`    Objective HP — ${label}: ${row.hp_before} → ${row.hp_after} (${row.hp_basis||'native receipt'})`)}
 for(const name of c.unavailable_facts||[])lines.push(`  ${resolutionFactLabel(name)}: unavailable in the committed receipt.`);
 return lines.join('\n')
}
function drawCalculationLedgerRows(rows){const root=$('calculationLedger');root.replaceChildren();for(const [index,e]of calculationLedgerRows.entries()){const item=document.createElement('li'),group=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('pre');group.className='calculation-entry-details';summary.textContent=`${index+1}. ${calculationLedgerEntryText(e,index+1).split('\n')[0].replace(/^\d+\. /,'')}`;text.textContent=calculationLedgerEntryText(e,index+1).split('\n').slice(1).join('\n');group.appendChild(summary);group.appendChild(text);item.appendChild(group);root.appendChild(item)}}
function appendCalculationLedgerRows(rows){calculationLedgerRows.push(...rows);const details=$('calculationLedgerDetails');if(details.open)drawCalculationLedgerRows()}
function renderCalculationLedger(s){const details=$('calculationLedgerDetails');details.hidden=s.state!=='active';if(Array.isArray(s.calculation_ledger)){calculationLedgerRows=s.calculation_ledger.slice();if(details.open)drawCalculationLedgerRows(calculationLedgerRows)}}
$('calculationLedgerDetails').addEventListener('toggle',()=>{if($('calculationLedgerDetails').open)drawCalculationLedgerRows(calculationLedgerRows)});
function renderObserverStreams(s){const revision=Number.isSafeInteger(s?.diagnostic_revision)?s.diagnostic_revision:0;if(displayedDiagnosticRevision!==null&&revision<displayedDiagnosticRevision)return false;if(displayedDiagnosticRevision!==revision||!s.cheat_mode){calculationLedgerRows=[];$('calculationLedger').replaceChildren();if($('calculationLedgerDetails').open)drawCalculationLedgerRows([])}displayedDiagnosticRevision=revision;if(Array.isArray(s.observation_history_delta))appendObservationHistoryRows(s.observation_history_delta);else renderObservationHistory(s);if(Array.isArray(s.calculation_ledger_delta))appendCalculationLedgerRows(s.calculation_ledger_delta);else renderCalculationLedger(s);return true}
const BEING_SECTION_STORAGE_PREFIX='universe-arena-being-section:';
const BEING_SECTIONS=[['actions','I. Actions',true],['movement','II. Position and Movement',true],['identity','III. Identity, Experience, Hands and Condition',true],['abilities','IV. Abilities and Skills',true],['equipment','V. Equipment and Objects',true],['program','VI. Action program',true],['npc-specification','VII. Generated NPC specification (cheating)',false]];
function beingSection(key,title,defaultOpen=true){const details=document.createElement('details');details.className='being-section';details.dataset.section=key;const saved=(()=>{try{return sessionStorage.getItem(BEING_SECTION_STORAGE_PREFIX+key)}catch(_){return null}})();details.open=saved===null?defaultOpen:saved==='true';details.addEventListener('toggle',()=>{try{sessionStorage.setItem(BEING_SECTION_STORAGE_PREFIX+key,String(details.open))}catch(_){}});const summary=document.createElement('summary');summary.textContent=title;details.appendChild(summary);const content=document.createElement('div');content.className='being-section-content';details.appendChild(content);return {details,content}}
function renderPopupDesignationEditor(body,character,showActions,ownBeing=false){const handle=showActions||ownBeing?currentView?.player?.handle:currentView?.selected_entity?.handle;if(!handle)return;const wrap=document.createElement('div');wrap.className='popup-designation-editor';const label=document.createElement('label');label.textContent=showActions||ownBeing?'Being name':'Observer designation';const input=document.createElement('input');input.maxLength=40;input.setAttribute('aria-label',showActions||ownBeing?'Being name':'Observer designation');input.value=showActions?(currentView?.player?.name||character.identity.display_name||''):(ownBeing?(currentView?.player?.name||character.identity.display_name||''):(currentView?.selected_entity?.name||character.identity.display_name||''));label.appendChild(input);wrap.appendChild(label);if(showActions){input.addEventListener('input',()=>{if(!activePopupActionDraft)ensurePopupActionDraft(currentView);const draft=activePopupActionDraft;if(draft)draft.designation={handle,name:input.value,original:currentView?.player?.name||character.identity.display_name||''};updatePopupCommitControls()})}else{const save=document.createElement('button');save.type='button';save.textContent=ownBeing?'Save Being name':'Save designation';save.addEventListener('click',async()=>{try{show(await nativeReq('/api/generated/rename-entity',{handle,name:input.value}));$('error').textContent=ownBeing?'Your Being name was updated.':'Observer-owned designation saved.'}catch(error){$('error').textContent=error.message}});wrap.appendChild(save)}body.appendChild(wrap)}
function renderCharacterSheet(character,actionCatalog,actionContext=null,showActions=true,knownEntities=[],npcSpecification=null,body=$('dialogBody'),ownBeing=false){body.replaceChildren();if(!character)return;beingActionCategories=[];beingStrategySections=[];if(body.id!=='objectInformationContent')renderPopupDesignationEditor(body,character,showActions,ownBeing);const controls=document.createElement('div');controls.className='being-section-controls';const expand=document.createElement('button');expand.type='button';expand.textContent='Expand all';const collapse=document.createElement('button');collapse.type='button';collapse.textContent='Collapse all';controls.append(expand,collapse);body.appendChild(controls);const sections={};for(const [key,title,defaultOpen]of BEING_SECTIONS){sections[key]=beingSection(key,title,defaultOpen);body.appendChild(sections[key].details)}const setAll=open=>{for(const [key]of BEING_SECTIONS){sections[key].details.open=open;try{sessionStorage.setItem(BEING_SECTION_STORAGE_PREFIX+key,String(open))}catch(_){}}for(const category of beingActionCategories){category.open=open;try{sessionStorage.setItem(ACTION_CATEGORY_STORAGE_PREFIX+category.dataset.category,String(open))}catch(_){}}for(const section of beingStrategySections){section.open=open;try{sessionStorage.setItem('universe-arena-strategy-section:'+section.dataset.strategyIndex,String(open))}catch(_){}}};expand.addEventListener('click',()=>setAll(true));collapse.addEventListener('click',()=>setAll(false));const columns=(host,left,right)=>{const grid=document.createElement('div');grid.className='being-section-grid';host.appendChild(grid);const a=document.createElement('div'),b=document.createElement('div');a.className='being-section-column';b.className='being-section-column';grid.append(a,b);return [left(a),right(b)]};const group=(host,title)=>{const root=document.createElement('div');root.className='sheet-group';const heading=document.createElement('h3');heading.textContent=title;root.appendChild(heading);host.appendChild(root);return root};const field=(root,label,value)=>{const row=document.createElement('p');row.className='sheet-field';row.textContent=`${label}: ${value}`;root.appendChild(row)};const identity=character.identity,experience=character.experience,condition=character.condition,anatomy=character.anatomy;
 columns(sections.identity.content,(host)=>{const g=group(host,'Identity');field(g,'Name',identity.display_name);field(g,'Native type / race',`${identity.native_type||'Unknown'} / ${identity.race||'Unknown'}`);field(g,'Age',identity.age===null?(identity.age_status||'Unknown'):`${identity.age.toFixed(2)} years · ${identity.age_category}`);field(g,'Class / levels',identity.class_levels===null?(identity.class_levels_status||'Unknown'):identity.class_levels.map(c=>`${c.name} (ID ${c.id}) · level ${c.level}`).join('; '));field(g,'Stature',identity.stature_inches===null?'Unknown':`${identity.stature_inches.toFixed(2)} in`);field(g,'Body weight',identity.body_weight_pounds===null?'Unknown':`${identity.body_weight_pounds.toFixed(2)} lb`);const ex=group(host,'Experience');field(ex,'Current total native XP',experience.total===null?'Unknown':experience.total);field(ex,'Initial total XP',experience.initial_total===null?'Unknown':experience.initial_total);field(ex,'Class XP',experience.class_allocation===null?(experience.class_allocation_status||'Unknown'):experience.class_allocation.map(c=>`${c.name} (ID ${c.id}): ${c.experience} XP`).join('; '));return ex},(host)=>{const g=group(host,'Hands');if(anatomy.status==='available'){for(const hand of anatomy.hands){const item=hand.occupancy==='empty'?'empty':hand.occupancy==='unknown'?'Unknown from player-authorized evidence.':`${conciseEntityLabel(hand.object)}${hand.object.readiness?` · ${hand.object.readiness}`:''}`;field(g,hand.name,`${hand.functional===false?'unavailable / injured; ':''}${item}`)}}else field(g,'Hands',anatomy.status==='unknown'?'Unknown from player-authorized evidence':anatomy.status==='unrepresented'?'Unknown / not represented':'Unavailable from native state');const c=group(host,'Condition');field(c,'Hit points',condition.hit_points_current===null?'Unknown':`${condition.hit_points_current} · ${condition.hit_points_maximum===null?(condition.hit_points_maximum_status||'maximum unknown'):'maximum '+condition.hit_points_maximum}`);if(condition.observed_injury){field(c,condition.observed_state?'Observed state':'Observed injury',condition.observed_state||condition.observed_injury);const injury=createInjuryBar(condition.observed_injury,condition.observation_status==='last_known',condition.observed_state);if(injury)c.appendChild(injury)}field(c,'Fatigue level',condition.legacy_fatigue_level===null?'Unknown':condition.legacy_fatigue_level);field(c,'Physical fatigue reserves',condition.physical_fatigue_reserves?`Q ${condition.physical_fatigue_reserves.q} · B ${condition.physical_fatigue_reserves.b} · profile ${condition.physical_fatigue_reserves.profile_status}`:'Unknown');field(c,'Posture',condition.posture||'Unknown');field(c,'Conditions',condition.conditions===null?(condition.status||'Unknown'):(condition.conditions.length?condition.conditions.join(', '):'None active'));return c});
 const activity=character.apparent_activity||{},facts=Array.isArray(activity.actions)?[...activity.actions]:[];
 if(activity.movement_category)facts.push('Moving');
 const currentActivity=document.createElement('p');currentActivity.className='action-legend';
 currentActivity.textContent=facts.length?facts.join(' · '):'No ongoing activity is represented by current observation.';
 sections.actions.content.appendChild(currentActivity);
 const movementActions=document.createElement('div');movementActions.className='movement-action-controls';if(showActions){renderActionSelector(actionCatalog,actionContext||'Actions',sections.actions.content,false,false);const actionCatalogRoot=sections.actions.content.querySelector('.action-catalog');if(actionCatalogRoot){const rows=[...actionCatalogRoot.querySelectorAll('.action-row[data-action-id]')];for(const row of rows){if(row.dataset.actionId==='run'||row.dataset.actionId==='move'){beingRelocatedActionRows.push(row);movementActions.appendChild(row)}else if(row.dataset.actionId==='delay'){beingRelocatedActionRows.push(row);sections.actions.content.insertBefore(row,sections.actions.content.firstChild)}}for(const category of [...actionCatalogRoot.querySelectorAll('.action-category')])if(!category.querySelector('.action-row'))category.remove();for(const row of beingRelocatedActionRows)row.hidden=actionOnlyActionable&&row.dataset.actionStatus!=='available'}}
 columns(sections.abilities.content,(host)=>{const g=group(host,'Abilities'),labels={STR:'Strength',DEX:'Dexterity',CON:'Constitution',INT:'Intelligence',WIS:'Wisdom',CHA:'Charisma',FIT:'Fitness'};for(const a of character.abilities)field(g,labels[a.name]||a.name,a.score===null?'Unknown':a.score);return g},(host)=>{const g=group(host,'Skills'),titles={combat:'Combat and defensive Skills',other_acquired:'Other acquired Skills',effective_category_weapon:'Effective weapon values · category-derived',earned_practice:'Earned practice XP'};for(const section of character.skills){const title=document.createElement('p');title.textContent=titles[section.kind]||section.kind;g.appendChild(title);if(section.status==='unknown'){field(g,'Skills','Unknown from player-authorized evidence');continue}if(!section.skills.length){field(g,section.kind==='earned_practice'?'Practice':'Skills',section.kind==='earned_practice'?'No practice XP recorded':section.kind==='effective_category_weapon'?'None above untrained default':'None acquired at positive native rank');continue}for(const skill of section.skills){const shown=weaponSkillPresentation(skill);if(section.kind==='earned_practice')field(g,shown.name,`${skill.experience} practice XP`);else if(section.kind==='effective_category_weapon'){const categories=shown.categories.length?` · ${shown.categories.join(', ')}`:'';field(g,shown.name,`effective ${skill.rank} · category-derived; not individually acquired${categories}`)}else{const categories=shown.categories.length?` · ${shown.categories.join(', ')}`:'';field(g,shown.name,`acquired ${skill.rank} · ${skill.classification}${categories}`)}}}if(showActions){const note=document.createElement('p');note.className='action-legend';note.textContent='Only positive current native Skill ranks are listed as acquired. Untrained defaults are not presented as learned ranks.';g.appendChild(note)}return g});const movement=character.movement,mg=group(sections.movement.content,'Position and movement');const fmt=formatMeters,privateMove=(ownBeing||character===currentView?.character)?(currentView?.lan?.own_pending_actions||[]).map(row=>row.movement).filter(plan=>plan&&['fixed','follow'].includes(plan.mode)).at(-1):null;let selectedPlan=movement.selected_plan;if(!selectedPlan&&privateMove&&!(privateMove.mode==='fixed'&&privateMove.cell?.column===currentView?.player?.cell?.column&&privateMove.cell?.row===currentView?.player?.cell?.row))selectedPlan={...privateMove,state:'proposed',action_associated:false,destination_cell:privateMove.cell,target_name:privateMove.target_handle?(knownEntities.find(row=>row.handle===privateMove.target_handle&&row.currently_observable)?.name||'target not currently observed'):null};field(mg,'Position',movement.position_meters?`(${fmt(movement.position_meters.x)}, ${fmt(movement.position_meters.y)}, ${fmt(movement.position_meters.z)}) m`:'Unknown');field(mg,'Hex',movement.cell?`(${movement.cell.column}, ${movement.cell.row})`:'outside map footprint');if(movement.observation_status==='current')field(mg,'Facing',movement.hex_facing===null?'unknown':`${movement.hex_facing} / 12${movement.observation_status==='current'?'':' (last known)'}`);field(mg,'Previous hex',movement.previous_cell?`(${movement.previous_cell.column}, ${movement.previous_cell.row})`:'Unknown');field(mg,'Posture',movement.posture||'unknown');const planState=selectedPlan?.state==='proposed'?'private proposal':['destination_selected','committed'].includes(selectedPlan?.state)?'committed':['arrived','within_reach','stopped','already_at_destination','superseded','blocked_occupied_hex','contact_reach_not_defined','tracking_lost'].includes(selectedPlan?.state)?selectedPlan.state:'active';const planText=selectedPlan?[planState,selectedPlan.mode||(selectedPlan.target_name?'follow':'fixed'),selectedPlan.rate,selectedPlan.facing_policy,selectedPlan.target_name?'target '+selectedPlan.target_name:selectedPlan.destination_cell?'location ('+selectedPlan.destination_cell.column+', '+selectedPlan.destination_cell.row+')':'destination unavailable',selectedPlan.action_associated?'associated with another Action':'',Number.isFinite(selectedPlan.remaining_distance_meters)?fmt(selectedPlan.remaining_distance_meters)+' m remaining':''].filter(Boolean).join(' · '):'none';field(mg,'Movement plan',planText);mg.appendChild(movementActions);
 const inventory=character.inventory,carried=group(sections.equipment.content,'Carried Equipment');if(inventory.status!=='available')field(carried,'Equipment',inventory.encumbrance_status);else if(!inventory.items.length)field(carried,'Equipment','No items carried');else for(const item of inventory.items){const button=document.createElement('button');button.type='button';button.className='sheet-item';button.textContent=`${conciseEntityLabel(item)}`;button.dataset.handle=item.handle;button.addEventListener('click',()=>inspectEntity(item.handle,button));carried.appendChild(button)}const weight=document.createElement('p');weight.className='sheet-weight-total';weight.textContent=inventory.status==='available'?`Represented carried weight: ${inventory.carried_weight_pounds} lb. ${inventory.encumbrance_status}`:inventory.encumbrance_status;sections.equipment.content.lastChild.appendChild(weight);
 if(showActions){renderActionProgramComposer(actionCatalog,sections.program.content);renderActionDraftPanel()}renderNPCSpecification(npcSpecification,sections['npc-specification'].content)}
let actionSelectorOpen=false;
function renderNPCSpecification(specification,host){if(!specification)return;const note=document.createElement('p');note.className='action-legend';note.textContent='Immutable generation-time source record. Fields not represented in current native Encounter state are preserved here and do not imply active simulation rules.';host.appendChild(note);const pre=document.createElement('pre');pre.textContent=JSON.stringify(specification,null,2);host.appendChild(pre)}
function renderActionProgramComposer(catalog,host=$('dialogBody'),review=null){
 if(!catalog)return;
 if(currentView&&currentView.manual_controls_available===false)return;const eligible=[];const previewedEntries=[...actionTargetProjectionCache.values()].filter(entry=>entry.status==="available");const composerEntries=[...catalog.entries,...previewedEntries.filter(entry=>!catalog.entries.some(base=>base.action_id===entry.action_id&&base.target?.handle===entry.target?.handle))];
 if(review)for(const entry of catalog.entries){
  if(!['touch','pick-up'].includes(entry.action_id))continue;
  for(const target of entry.target_options||[]){
   if(!composerEntries.some(row=>row.action_id===entry.action_id&&row.target?.handle===target.handle))
    composerEntries.push({...entry,status:'available',target});
  }
 }
 for(const a of composerEntries){
  const targetless=a.action_id==="run"||(a.name==="Dodge"&&a.dodge_mode==="prepare")||a.name.toLowerCase()==="delay"||a.name==="Shoot at Location"||a.name==="Deflect"||a.name==="Change facing"||a.name==="Change posture";if(a.status!=="available"||(!targetless&&!a.target?.handle))continue;
  let kind=null,extra={};
  if(a.action_id==="run")kind="run";
  else if(a.name==="Touch")kind="touch";
  else if(a.name==="Stun"){kind="stun";const m=(a.motions||[])[0];extra={motion:m?.motion,body_region:m?.body_region,strategy_limits:m?.strategy_limits}}
  else if(a.name==="Subdue"){kind="subdue";const w=(a.weapon_options||[])[0];extra={motion:w?.motion,weapon_handle:w?.weapon_handle,strategy_limits:w?.strategy_limits}}
  else if(a.name==="swing at being"||a.name==="thrust at being"){kind="melee";extra.motion=a.motion}
  else if(a.name==="Charge"){kind="charge"}
  else if(a.name==="feint (armed)"||a.name==="feint (unarmed)"){kind="feint";const m=(a.motions||[])[0];extra={motion:m?.motion,body_region:m?.body_region,unarmed:a.unarmed===true,strategy_limits:m?.strategy_limits}}
  else if(a.name==="disarm (armed)"||a.name==="disarm (unarmed)"){kind="disarm";extra.motion=(a.motions||[])[0]?.motion;extra.unarmed=a.name==="disarm (unarmed)";extra.strategy_limits=(a.motions||[])[0]?.strategy_limits}
  else if(a.name==="coup de grace"){kind="coup-de-grace";extra.motion=(a.motions||[])[0]?.motion;extra.strategy_limits=(a.motions||[])[0]?.strategy_limits}
  else if(a.name==="break weapon (armed)"){kind="break-weapon";extra.strategy_limits=a.strategy_limits}else if(a.name==="break weapon (unarmed)"){kind="break-weapon";extra.unarmed=true;extra.strategy_limits=a.strategy_limits}
  else if(a.name==="Pick up")kind="pickup";
  else if(a.action_id==="draw"){kind="ready-weapon";extra.hand=a.hands?.[0]}
  else if(a.action_id==="nock"){kind="ready-preparation";extra.motion="nock";extra.ammunition_handle=a.nock_options?.[0]?.ammunition_handle;extra.strategy_limits=a.nock_options?.[0]?.strategy_limits}
  else if(a.name==="Span crossbow"){kind="ready-preparation";extra.motion="span";extra.strategy_limits=a.span_options?.[0]?.strategy_limits}
  else if(a.name==="Load crossbow"){kind="ready-preparation";extra.motion=a.load_options?.[0]?.motion;extra.strategy_limits=a.load_options?.[0]?.strategy_limits}
  else if(a.name.toLowerCase()==="ready object"){kind="ready-preparation";extra.motion=(a.motions||[])[0]?.motion;extra.strategy_limits=(a.motions||[])[0]?.strategy_limits}
  else if(a.name.toLowerCase()==="throw"&&a.projectiles?.length){kind="throw"}
  else if(a.name==="Shoot at Object")kind="shoot";else if(a.name==="Shoot at Location"){kind="shoot";extra.aim_mode="fixed"}
  else if(a.name.toLowerCase()==="delay"){kind="delay"}
  else if(a.name==="Deflect"){kind="deflect";extra={deflect_polar_degrees:0,deflect_azimuth_degrees:0}}else if(a.action_id==="pull"){kind="pull";extra={direction:a.direction_options?.[0],willing:true}}
  else if(a.name==="Change facing"||a.name==="Change posture"){kind="in-situ-position";extra={action:a.name.toLowerCase(),value:a.choices?.[0]?.value}}
  else if(a.name==="Dodge"&&a.dodge_mode==="use")kind="dodge";
  else if(targetless){kind="dodge-prepare";extra={handle:null,strategy_limits:a.strategy_limits}}
  else if(a.name==="Parry (armed)"&&a.parry_mode==="use"&&a.parry_options?.length){kind="parry";extra.weapon_handle=a.parry_options[0].weapon_handle;extra.motion=a.parry_options[0].motion}
  else if(a.name==="Block"&&a.shields?.length){kind="block";extra.shield_handle=a.shields[0].handle}
  else if(a.name==="Yield")kind="yield";
  else if(["swing at object","thrust at object","two-handed swing at object","two-handed thrust at object"].includes(a.name)){kind="object-strike";extra.motion=a.motion;extra.two_handed=a.two_handed===true}
  else if(a.group==="Physical contact"&&!(a.event_type==="release grip"&&a.target_type==="object")&&["break hold","release grip","grapple","grapple escape","takedown","reverse","pin","trip","grab","bull rush","overrun"].includes(a.event_type)){
   kind="contact";extra.action=a.event_type;
   if(["takedown","pin","trip"].includes(a.event_type))extra.position=a.event_type==="takedown"?"prone":a.event_type==="pin"?a.position:"STR";
   if(a.event_type==="grab")extra.hand=a.hands?.[0];
  }
  if(a.group==="Physical contact"&&(["grab object","wrest"].includes(a.event_type)||(a.event_type==="release grip"&&a.target_type==="object"))){kind="object-contact";extra.action=a.event_type;extra.hand=a.hands?.[0]}
  if(kind){let variants=[extra];if(kind==="pull"&&a.direction_options?.length){const actors=a.actor_options?.length?a.actor_options:[null];variants=actors.flatMap(actor=>(actor?.direction_options||a.direction_options).flatMap(direction=>(a.requires_willingness?[true,false]:[false]).map(willing=>({...extra,direction,willing,...(actor?{actor_handle:actor.handle,puller_name:actor.name}:{}),pull_label:`${actor?`${actor.name} · `:""}heading ${direction*30}°${a.requires_willingness?` · target ${willing?"willing":"resisting"}`:""}`}))))}else if(kind==="in-situ-position"&&a.choices?.length)variants=a.choices.map(choice=>({...extra,value:choice.value,position_label:choice.label}));else if((kind==="melee"||kind==="charge")&&a.weapon_options?.length)variants=a.weapon_options.map(w=>({...extra,...(w.motion?{motion:w.motion}:{}),weapon_handle:w.handle,weapon_name:w.name,grip:w.grip,...(w.two_handed?{two_handed:true}:{}),strategy_limits:w.strategy_limits}));else if(kind==="object-strike"&&a.weapon_options?.length)variants=a.weapon_options.map(w=>({...extra,weapon_handle:w.handle,weapon_name:w.name,strategy_limits:w.strategy_limits}));else if(kind==="throw"&&a.projectiles?.length)variants=a.projectiles.flatMap(projectile=>[{...extra,projectile_handle:projectile.handle,projectile_name:projectile.name,strategy_limits:projectile.strategy_limits},...(projectile.coup_de_grace?[{...extra,projectile_handle:projectile.handle,projectile_name:projectile.name,coup_de_grace:true,strategy_limits:projectile.strategy_limits}]:[])]);else if(kind==="shoot"&&a.shoot_options?.length)variants=a.name==="Shoot at Location"?a.shoot_options.map(option=>({...extra,aim_mode:"fixed",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,...(option.crew_handles?{crew_handles:option.crew_handles}:{}),shoot_label:`${option.launcher_name} · ${option.ammunition_name}${option.crew_count?` · crew ${option.crew_names?.join(", ")||option.crew_count}`:""}`,strategy_limits:option.strategy_limits})):a.shoot_options.flatMap(option=>{const base=option.aim_feature_id?[{...extra,aim_mode:"tracked",aim_feature_id:option.aim_feature_id,launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Track feature · ${option.aim_feature_name} · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool,strategy_limits:option.strategy_limits}]:[{...extra,aim_mode:"tracked",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Track · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool,strategy_limits:option.strategy_limits},{...extra,aim_mode:"fixed",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,shoot_label:`Fixed location · ${option.launcher_name} · ${option.ammunition_name}`,timing_strategy_pool:option.timing_strategy_pool,strategy_limits:option.strategy_limits}];return [...base,...(option.coup_de_grace?[{...extra,aim_mode:"tracked",launcher_handle:option.launcher_handle,ammunition_handle:option.ammunition_handle,coup_de_grace:true,shoot_label:`Bow Coup de grace · ${option.launcher_name} · ${option.ammunition_name}`,strategy_limits:option.strategy_limits}]:[])];});else if(kind==="stun"&&a.motions?.length)variants=a.motions.map(m=>({...extra,motion:m.motion,body_region:m.body_region}));else if(kind==="subdue"&&a.weapon_options?.length)variants=a.weapon_options.map(w=>({...extra,motion:w.motion,weapon_handle:w.weapon_handle,weapon_name:w.weapon_name,strategy_limits:w.strategy_limits||extra.strategy_limits}));else if(["feint (armed)","feint (unarmed)","disarm (armed)","disarm (unarmed)","coup de grace"].includes(a.name)&&a.motions?.length)variants=a.motions.map(m=>({...extra,motion:m.motion,body_region:m.body_region,strategy_limits:m.strategy_limits||extra.strategy_limits}));else if(a.action_id==="nock"&&a.nock_options?.length)variants=a.nock_options.map(option=>({...extra,ammunition_handle:option.ammunition_handle,ammunition_name:option.ammunition_name,strategy_limits:option.strategy_limits}));else if(kind==="ready-preparation"&&a.motions?.length)variants=a.motions.flatMap(m=>["nock","load"].includes(m.motion)?(m.ammunition||[]).map(ammo=>({...extra,motion:m.motion,ammunition_handle:ammo.handle,ammunition_name:ammo.name,timing_strategy_pool:m.timing_strategy_pool,strategy_limits:m.strategy_limits})):[{...extra,motion:m.motion,strategy_limits:m.strategy_limits}]);else if(kind==="ready-preparation"&&a.load_options?.length)variants=a.load_options.flatMap(m=>m.motion==="load"?(m.ammunition||[]).map(ammo=>({...extra,motion:m.motion,ammunition_handle:ammo.handle,ammunition_name:ammo.name,strategy_limits:m.strategy_limits})):[{...extra,motion:m.motion,strategy_limits:m.strategy_limits}]);else if(kind==="ready-weapon"&&a.hands?.length)variants=a.hands.map(hand=>({...extra,hand}));else if(kind==="object-contact"&&a.hands?.length){const actors=a.actor_options?.length?a.actor_options:[null];variants=actors.flatMap(actor=>a.hands.map(hand=>({...extra,hand,...(actor?{actor_handle:actor.handle,puller_name:actor.name}:{})}))) }else if(kind==="contact"&&a.hands?.length)variants=a.hands.map(hand=>({...extra,hand}));else if(kind==="block"&&a.shields?.length)variants=a.shields.map(shield=>({...extra,shield_handle:shield.handle}));else if(kind==="parry"&&a.parry_options?.length)variants=a.parry_options.map(option=>({...extra,weapon_handle:option.weapon_handle,motion:option.motion}));for(const variant of variants)eligible.push({kind,action_id:a.action_id,handle:targetless||variant.aim_mode==="fixed"?null:a.target.handle,label:`${a.display_name||a.name}${variant.shoot_label?` · ${variant.shoot_label}`:""}${variant.position_label?` · ${variant.position_label}`:""}${variant.pull_label?` · ${variant.pull_label}`:""}${Number.isInteger(variant.timing_strategy_pool)?` · timing pool ${variant.timing_strategy_pool}`:""}${variant.body_region?` · ${variant.body_region}`:""}${variant.motion?` · ${variant.motion}`:""}${variant.weapon_name?` · ${variant.weapon_name}`:""}${variant.grip?` · ${variant.grip}`:""}${variant.hand?` · ${variant.hand}`:""}${variant.puller_name?` · ${variant.puller_name}`:""}${variant.projectile_name?` · ${variant.projectile_name}`:""}${variant.ammunition_name?` · ${variant.ammunition_name}`:""}${variant.coup_de_grace?" · Coup de grace":""}${a.target?` · ${conciseEntityLabel(a.target)}`:""}`,...variant})}
 }
 const panel=document.createElement("section");panel.className="action-program-composer";

 const note=document.createElement("p");note.textContent=review?"Configure each member, then commit the complete set. Leave priority unset for sequential members.":"Build one to four native Action components with independent targets, order, offsets, priorities and resource allocations. Add the selection to your draft; Set or Commit performs complete native validation.";panel.appendChild(note);const resource=catalog.program_resources;if(resource){const summary=document.createElement("p");summary.textContent=`Player resources · Multi-action ${resource.multi_action_skill} · STR points ${resource.strength_points} · DEX points ${resource.dexterity_points} · skills ${(resource.skill_ranks||[]).map(x=>`${x.name} ${x.rank}`).join(", ")||"none"} · weapon skills ${(resource.weapon_ranks||[]).map(x=>`${x.name} ${x.rank}`).join(", ")||"none"}`;panel.appendChild(summary)}
 if(!eligible.length&&!review){const empty=document.createElement("p");empty.textContent="No currently eligible supported components are available.";panel.appendChild(empty);host.appendChild(panel);return}
 const picker=document.createElement("select");picker.setAttribute("aria-label","Available program component");
 for(const [i,item]of eligible.entries()){const option=document.createElement("option");option.value=String(i);option.textContent=item.label;picker.appendChild(option)}panel.appendChild(picker);
 const fixedAim=document.createElement("fieldset");fixedAim.hidden=true;const fixedLegend=document.createElement("legend");fixedLegend.textContent="Fixed Shoot aim point · meters";fixedAim.appendChild(fixedLegend);const aimCoordinates=[];for(const [axis,value]of [["X",10],["Y",0],["Z",1]]){const label=document.createElement("label");label.textContent=`${axis} `;const input=document.createElement("input");input.type="number";input.step="any";input.value=String(value);input.setAttribute("aria-label",`Fixed Shoot aim ${axis} in meters`);label.appendChild(input);fixedAim.appendChild(label);aimCoordinates.push(input)}const aimRadiusLabel=document.createElement("label");aimRadiusLabel.textContent="Aim-region radius · meters ";const aimRadius=document.createElement("input");aimRadius.type="number";aimRadius.min="0.000001";aimRadius.step="any";aimRadius.value="0.5";aimRadius.setAttribute("aria-label","Fixed Shoot aim radius in meters");aimRadiusLabel.appendChild(aimRadius);fixedAim.appendChild(aimRadiusLabel);panel.appendChild(fixedAim);const syncFixedAim=()=>{fixedAim.hidden=eligible[Number(picker.value)]?.aim_mode!=="fixed"};picker.addEventListener("change",syncFixedAim);syncFixedAim();
 const composerKey='program:components';const identityOf=item=>JSON.stringify([item.action_id,item.kind,item.handle,item.weapon_handle,item.projectile_handle,item.launcher_handle,item.ammunition_handle,item.motion,item.two_handed===true,item.aim_mode,item.aim_feature_id,item.actor_handle,item.hand,item.direction,item.position,item.position_label]);const savedComponents=activePopupActionDraft?.parameters?.[composerKey];const selectorFields=['kind','handle','action','motion','weapon_handle','shield_handle',
  'hand','position','actor_handle','launcher_handle','ammunition_handle','projectile_handle',
  'aim_mode','aim_feature_id','body_region','direction','willing','value','unarmed','two_handed'];
 const seed=(review?.components||(Array.isArray(savedComponents)?savedComponents:[]));
 const components=seed.map(saved=>{
  const match=eligible.find(item=>review
    ? selectorFields.every(key=>(item[key]??null)===(saved[key]??null))
    : identityOf(item)===saved.identity);
  const target=(currentView?.entities||[]).find(entity=>entity.currently_observable&&entity.handle===saved.handle);
  const name=String(saved.action||saved.kind).replaceAll('-',' ');
  return {...saved,label:match?.label||saved.label||[name,saved.motion,target?.name].filter(Boolean).join(' · '),
          strategy_limits:match?.strategy_limits,invalid_context:!review&&!match};
 });
 const readComponents=()=>components.map(component=>{const saved={...component};delete saved.inputs;if(!review)delete saved.strategy_limits;delete saved.invalid_context;saved.identity=component.identity||identityOf(component);if(component.inputs){saved.start_offset_seconds=Number(component.inputs.offset.value||0);saved.priority_penalty=component.inputs.priority.value===""?null:Number(component.inputs.priority.value);saved.strategy={...component.strategy,...Object.fromEntries(Object.entries(component.inputs.effort).filter(([,input])=>!input.disabled).map(([key,input])=>[key,Number(input.value||0)]))}}return saved});
 const persistComposer=()=>{
  const saved=readComponents();
  if(review)review.components=saved;
  else if(activePopupActionDraft)activePopupActionDraft.parameters[composerKey]=saved;
 };
 const rows=document.createElement("div");panel.appendChild(rows);
 const draw=()=>{rows.replaceChildren();components.forEach((c,index)=>{
  const row=document.createElement("div");row.className="program-component";const label=document.createElement("span");label.textContent=`${index+1}. ${c.label}`;row.appendChild(label);
  if(review){
   const configure=document.createElement("select");
   configure.setAttribute("aria-label","Configure member "+(index+1));
   const unchanged=document.createElement("option");unchanged.value="";
   unchanged.textContent="Keep this configuration";configure.appendChild(unchanged);
   for(const [variantIndex,variant] of eligible.entries()){
    const option=document.createElement("option");option.value=String(variantIndex);
    option.textContent=variant.label;configure.appendChild(option);
   }
   configure.disabled=!eligible.length;
   configure.addEventListener("change",()=>{
    if(configure.value==="")return;
    const previous=readComponents()[index],variant=eligible[Number(configure.value)];
    const next=configuredProgramVariant(variant);
    if(!next){configure.value="";return}
    persistComposer();components.splice(0,components.length,...review.components);
    components[index]={...next,start_offset_seconds:previous.start_offset_seconds,
                       priority_penalty:previous.priority_penalty,strategy:previous.strategy};
    draw();persistComposer();
   });
   row.appendChild(configure);
  }
  if(c.invalid_context){const stale=document.createElement("p");stale.className="action-reason";stale.textContent="Saved Action context is no longer eligible. Remove it and choose a currently eligible Action, target, and weapon before adding this program.";row.appendChild(stale)}
  const offset=document.createElement("input");offset.type="number";offset.min="0";offset.step="1";offset.value=String(c.start_offset_seconds??0);offset.setAttribute("aria-label",`Component ${index+1} start offset seconds`);row.appendChild(offset);
  const priority=document.createElement("select");priority.setAttribute("aria-label",`Component ${index+1} overlap priority penalty`);
  const penalties=[...new Set(Object.entries(resource?.priority_allocations||{})
   .filter(([size])=>Number(size)<=components.length).flatMap(([,rows])=>rows.flat()))].sort((a,b)=>a-b);
  const priorityOptions=[["","No overlap"],...penalties.map(value=>[String(value),String(value)])];
  if(Number.isInteger(c.priority_penalty)&&!penalties.includes(c.priority_penalty))
   priorityOptions.push([String(c.priority_penalty),String(c.priority_penalty)+" (out of range)"]);
  for(const [value,text]of priorityOptions){const o=document.createElement("option");o.value=value;o.textContent=text;priority.appendChild(o)}priority.value=c.priority_penalty==null?"":String(c.priority_penalty);row.appendChild(priority);
  offset.addEventListener("input",persistComposer);priority.addEventListener("change",persistComposer);
  const strategyDetails=document.createElement("details");strategyDetails.className="strategy-section";strategyDetails.dataset.strategyIndex=String(index);let savedStrategyOpen=null;try{savedStrategyOpen=sessionStorage.getItem('universe-arena-strategy-section:'+index)}catch(_){}strategyDetails.open=savedStrategyOpen===null?true:savedStrategyOpen==='true';strategyDetails.addEventListener('toggle',()=>{try{sessionStorage.setItem('universe-arena-strategy-section:'+index,String(strategyDetails.open))}catch(_){}});beingStrategySections.push(strategyDetails);const strategyHeading=document.createElement("summary");strategyHeading.textContent=`Combat Strategy · ${c.label}`;strategyDetails.appendChild(strategyHeading);const effort={};for(const name of ["attack","defense","timing","extra_damage"]){const select=document.createElement("select");const visibleName=name==="extra_damage"?"Extra damage":name[0].toUpperCase()+name.slice(1);const duration=Number.isInteger(c.strategy_limits?.base_duration_seconds)?` (${c.strategy_limits.base_duration_seconds}s)`:'';select.setAttribute("aria-label",`Component ${index+1} ${visibleName}${name==="timing"?duration:''} allocation`);const label=document.createElement("label");const caption=document.createElement("span");caption.textContent=visibleName+(name==="timing"?duration:'');label.appendChild(caption);const limit=c.strategy_limits?.[name];if(!c.strategy_limits||!Number.isInteger(limit))select.disabled=true;label.appendChild(select);strategyDetails.appendChild(label);effort[name]=select}row.appendChild(strategyDetails)
  if(c.strategy_limits){const summary=document.createElement("p");summary.className="strategy-pool-summary";summary.setAttribute("aria-live","polite");const valuesNow=()=>Object.fromEntries(Object.entries(effort).map(([key,input])=>[key,Number(input.value||c.strategy?.[key]||0)]));const update=()=>{const values=valuesNow();const allocated=Object.values(values).reduce((a,b)=>a+(Number.isInteger(b)?b:0),0);for(const [name,select]of Object.entries(effort)){if(select.disabled)continue;const prior=values[name],others=Object.entries(values).reduce((sum,[key,value])=>sum+(key===name?0:(Number.isInteger(value)?value:0)),0),affordable=Math.max(0,Math.min(c.strategy_limits[name]??0,c.strategy_limits.pool-others));const options=[];if(name==="timing"&&Array.isArray(c.strategy_limits.timing_options)){for(const item of c.strategy_limits.timing_options){if(item.points<=affordable||item.points===prior){const pointLabel=item.points===1?"point":"points";options.push({value:item.points,label:item.seconds_saved===0?`No reduction (${item.points} ${pointLabel})`:`−${item.seconds_saved}s (${item.points} ${pointLabel})`})}}}else{for(let points=0;points<=affordable;points++)options.push({value:points,label:String(points)})}if(!options.some(option=>option.value===prior))options.push({value:prior,label:`${prior} (current; over native limit)`});select.replaceChildren();for(const item of options){const option=document.createElement("option");option.value=String(item.value);option.textContent=item.label;select.appendChild(option)}select.value=String(prior);select.dataset.affordable=String(affordable)}const invalid=Object.entries(values).some(([key,value])=>!Number.isInteger(value)||value<0||value>(c.strategy_limits[key]??0))||allocated>c.strategy_limits.pool||(c.kind==="dodge-prepare"&&values.defense+values.timing!==c.strategy_limits.pool);const preview=[];if(Number.isInteger(c.strategy_limits.attack_base_level))preview.push(`Attack level ${c.strategy_limits.attack_base_level+values.attack}`);if(Number.isInteger(c.strategy_limits.defense_base_level))preview.push(`Defense contribution ${c.strategy_limits.defense_base_level+values.defense}`);const duration=c.strategy_limits.adjusted_duration_by_timing?.[String(values.timing)];if(Number.isInteger(duration))preview.push(`Duration ${duration}s`);const basis=c.strategy_limits.extra_damage_basis;if(basis)preview.push(`Extra damage cap ${basis.maximum} (${basis.skill_name} ${basis.skill_level} + Strength ${basis.strength_modifier>=0?'+':''}${basis.strength_modifier})`);summary.textContent=`Pool: ${c.strategy_limits.pool} · Allocated: ${allocated} · Unallocated: ${Math.max(0,c.strategy_limits.pool-allocated)}${preview.length?' · '+preview.join(' · '):''}${invalid?' · Invalid allocation; correct the values.':' · Unused points are permitted.'}`;summary.dataset.valid=String(!invalid)};for(const select of Object.values(effort))select.addEventListener("change",()=>{update();persistComposer()});offset.addEventListener("input",persistComposer);priority.addEventListener("change",persistComposer);update();strategyDetails.appendChild(summary)}else{const note=document.createElement("p");note.textContent="No general Combat Strategy allocation applies to this Action.";strategyDetails.appendChild(note)}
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
  const remove=document.createElement("button");remove.type="button";remove.textContent="Remove";remove.addEventListener("click",()=>{
   persistComposer();if(review)components.splice(0,components.length,...review.components);
   components.splice(index,1);draw();persistComposer();
   if(review&&!components.length)renderMultiActionClear(host);
  });row.appendChild(remove);c.inputs={offset,priority,effort};rows.appendChild(row)
 })};draw();
 function configuredProgramVariant(variant){
  if(!variant)return null;
  const selected={...variant};
  if(selected.kind==="shoot"&&selected.aim_mode==="fixed"){
   const point=aimCoordinates.map(input=>Number(input.value));
   selected.aim_radius_m=Number(aimRadius.value);
   if(point.some(value=>!Number.isFinite(value))||!Number.isFinite(selected.aim_radius_m)||selected.aim_radius_m<=0){
    $("error").textContent="Enter finite aim coordinates and a positive radius.";return null;
   }
   selected.aim_position=point;
  }
  selected.identity=identityOf(selected);return selected;
 }
 const add=document.createElement("button");add.type="button";add.textContent="Add component";
 add.disabled=!eligible.length;add.addEventListener("click",()=>{
  if(components.length>=4)return;
  const selected=configuredProgramVariant(eligible[Number(picker.value)]);if(!selected)return;
  persistComposer();if(review)components.splice(0,components.length,...review.components);
  components.push({...selected,start_offset_seconds:0,priority_penalty:null,strategy:{}});draw();persistComposer();
 });panel.appendChild(add);
 if(review){host.appendChild(panel);return}
 const submit=document.createElement("button");submit.type="button";submit.textContent="Add program to draft";submit.addEventListener("click",()=>{
  if(!components.length){$("error").textContent="Add at least one Action component.";return}if(components.some(component=>component.invalid_context)){$("error").textContent="A saved Action, target, or weapon context is no longer eligible. Remove or correct it before adding this program.";return}persistComposer()
  const invalid=components.find(c=>c.strategy_limits&&(Object.entries(c.inputs.effort).some(([key,input])=>!input.disabled&&(!Number.isInteger(Number(input.value))||Number(input.value)<0||Number(input.value)>c.strategy_limits[key]))||Object.entries(c.inputs.effort).filter(([,input])=>!input.disabled).reduce((sum,[,input])=>sum+Number(input.value),0)>c.strategy_limits.pool||(c.kind==="dodge-prepare"&&Number(c.inputs.effort.defense.value)+Number(c.inputs.effort.timing.value)!==c.strategy_limits.pool)));if(invalid){$("error").textContent="Correct the highlighted native Strategy allocation before adding this program.";return}const data=components.map(c=>{const strategy=Object.fromEntries(Object.entries(c.inputs.effort).filter(([,input])=>!input.disabled).map(([key,input])=>[key,Number(input.value)]));const item={...c,start_offset_seconds:Number(c.inputs.offset.value),strategy};delete item.label;delete item.shoot_label;delete item.position_label;delete item.projectile_name;delete item.weapon_name;delete item.ammunition_name;delete item.timing_strategy_pool;delete item.strategy_limits;delete item.priority_penalty;if(c.inputs.priority.value!=="")item.priority_penalty=Number(c.inputs.priority.value);delete item.inputs;delete item.identity;delete item.action_id;return item});
  activeDraftActionName='Action program';activeDraftActionId=null;return serializeMutation(async()=>{try{show(await req("/api/generated/action-program",{components:data}));activePopupActionDraft.parameters[composerKey]=[];if(currentView){if(persistentActionsActive)renderPersistentActions(currentView);else renderPopup(currentView);}$("error").textContent=`Native ordered program added to the draft with ${data.length} component${data.length===1?"":"s"}.`}catch(error){$("error").textContent=error.message;await refresh()}})
 });panel.appendChild(submit);host.appendChild(panel)
}
const canonicalActionLabel=name=>typeof name==='string'&&name.length?name[0].toUpperCase()+name.slice(1):name;
const ACTION_FILTER_STORAGE_KEY='universe-arena-show-only-actionable';
let actionOnlyActionable=(()=>{try{const saved=sessionStorage.getItem(ACTION_FILTER_STORAGE_KEY);return saved===null?false:saved==='true'}catch(_){return false}})();
const ACTION_PRESENTATION_GROUPS=[{"title": "Direct attacks", "ids": ["swing-at-being", "thrust-at-being", "two-handed-swing-at-being", "two-handed-thrust-at-being", "swing-at-object", "thrust-at-object", "two-handed-swing-at-object", "two-handed-thrust-at-object", "shield-bash", "break-weapon-armed", "break-weapon-unarmed"]}, {"title": "Special attacks", "ids": ["stun", "subdue", "coup-de-grace", "disarm-armed", "disarm-unarmed"]}, {"title": "Missile weapons", "ids": ["shoot-object", "shoot-fixed-location", "throw", "nock", "span-crossbow", "load-crossbow"]}, {"title": "Armed defenses", "ids": ["block", "parry", "feint-armed"]}, {"title": "Unarmed and general defenses", "ids": ["parry-unarmed", "feint-unarmed", "dodge", "yield", "deflect"]}, {"title": "Being and Object manipulation", "ids": ["touch", "grab-being", "grab-object", "grapple", "grapple-escape", "break-hold", "pin-from-above", "pin-from-below", "reverse", "takedown", "trip", "wrest", "pull", "release-grip"]}, {"title": "Movement and positioning", "ids": ["charge", "bull-rush", "overrun", "end-run", "change-facing", "change-posture"]}, {"title": "Equipment handling and preparation", "ids": ["pick-up", "draw", "ready-object", "drop", "regrip", "don-shield", "remove-shield", "plant-tower-shield", "orient-tower-shield"]}, {"title": "Perception", "ids": ["spot", "listen", "search"]}];
for(const group of ACTION_PRESENTATION_GROUPS){group.ids=group.ids.filter(id=>id!=='move');if(group.title==='Movement and positioning'){group.title='Movement and Positioning';group.ids.unshift('move')}}
const ACTION_PRESENTATION_BY_ID=new Map(ACTION_PRESENTATION_GROUPS.flatMap(group=>group.ids.map((id,index)=>[id,{title:group.title,index,rank:ACTION_PRESENTATION_GROUPS.indexOf(group)*100+index}])));
const ACTION_CATEGORY_STORAGE_PREFIX='universe-arena-action-category:';let beingActionCategories=[];let beingStrategySections=[];let beingRelocatedActionRows=[];
function renderActionSelector(catalog,actionContext=null,host=$('dialogBody'),collapsible=true,includeProgram=true){const catalogRoot=document.createElement('div');catalogRoot.className='action-catalog';if(collapsible){const selector=document.createElement('details');selector.id='actionSelector';selector.className='action-selector';selector.open=actionSelectorOpen;selector.addEventListener('toggle',()=>{actionSelectorOpen=selector.open});const summary=document.createElement('summary');summary.textContent=actionContext||'Actions';selector.appendChild(summary);selector.appendChild(catalogRoot);host.appendChild(selector)}else{host.appendChild(catalogRoot);if(actionContext){const context=document.createElement('p');context.className='action-context';context.textContent=actionContext;catalogRoot.appendChild(context)}}if(!catalog){const unknown=document.createElement('p');unknown.textContent='Action availability is unknown from player-authorized evidence.';catalogRoot.appendChild(unknown);return}const count=document.createElement('p');count.className='action-count';count.setAttribute('aria-live','polite');count.textContent=`0 / ${catalog.entries.length} actionable`;catalogRoot.appendChild(count);const renderedAvailability=new Map();const filterLabel=document.createElement('label');filterLabel.className='action-filter';const filter=document.createElement('input');filter.type='checkbox';filter.checked=actionOnlyActionable;filter.setAttribute('aria-label','Show only currently actionable Actions');filter.addEventListener('change',()=>{actionOnlyActionable=filter.checked;try{sessionStorage.setItem(ACTION_FILTER_STORAGE_KEY,String(actionOnlyActionable))}catch(_){}applyActionFilter()});filterLabel.appendChild(filter);const filterText=document.createElement('span');filterText.textContent='Show only currently actionable Actions';filterLabel.appendChild(filterText);catalogRoot.appendChild(filterLabel);const list=document.createElement('div');list.className='action-list';const applyActionFilter=()=>{for(const category of list.children){let visible=false;for(const child of category.children){if(child.className!=='action-row')continue;child.hidden=actionOnlyActionable&&child.dataset.actionStatus!=='available';visible=visible||!child.hidden}category.hidden=actionOnlyActionable&&!visible}for(const row of beingRelocatedActionRows)row.hidden=actionOnlyActionable&&row.dataset.actionStatus!=='available'};let activeGroup=null,activeCategory=null;const controls=catalog.controls||[];const presentation=[...catalog.entries,...controls].map((action,original)=>({action,original,presentation:ACTION_PRESENTATION_BY_ID.get(action.action_id)||(['Multiple Touch','Multiple Grapple + Break hold'].includes(action.name)?{title:'Being and Object manipulation',rank:580+controls.indexOf(action)}:{title:action.group||'Other Actions',rank:10000+original,index:original})})).sort((a,b)=>a.presentation.rank-b.presentation.rank||a.original-b.original);for(const item of presentation){let action=item.action;const targetType=action.target_type;const targetable=['being','object','weapon','entity'].includes(targetType);const eligibleTargetHandles=Array.isArray(action.target_options)?new Set(action.target_options.map(option=>String(option.handle))):null;const objectStrikeIds=new Set(['swing-at-object','thrust-at-object','two-handed-swing-at-object','two-handed-thrust-at-object']);const selectedEntity=currentView?.selected_entity;const selectedProjection=selectedEntity&&action.action_id?actionTargetProjectionCache.get(actionTargetCacheKey(action.action_id,selectedEntity.handle)):null;const targetCandidates=(currentView?.entities||[]).filter(entity=>{if(entity.currently_observable!==true)return false;const objectStrikeProxy=objectStrikeIds.has(action.action_id)&&entity.category==='being'&&selectedProjection?.status==='available'&&selectedProjection.target?.handle===entity.handle;const categoryMatches=(targetType==='entity'&&['being','object'].includes(entity.category))||(targetType==='being'&&entity.category==='being')||((targetType==='object'||targetType==='weapon')&&entity.category==='object')||objectStrikeProxy;return categoryMatches&&(!eligibleTargetHandles||eligibleTargetHandles.has(String(entity.handle))||objectStrikeProxy)});let targetSelect=null;const inspectedDefault=popupKind==='entity'&&selectedEntity&&((targetType==='being'&&selectedEntity.category==='being')||((targetType==='object'||targetType==='weapon')&&selectedEntity.category==='object')||(objectStrikeIds.has(action.action_id)&&selectedEntity.category==='being'&&selectedProjection?.status==='available'))?selectedEntity.handle:null;const candidateHandles=new Set(targetCandidates.map(entity=>String(entity.handle)));const uniqueEligibleTarget=action.target_options?.length===1?action.target_options[0].handle:null;const hasTargetDraft=Object.prototype.hasOwnProperty.call(activePopupActionDraft?.targets||{},action.action_id);const targetHandle=targetable?(hasTargetDraft?(candidateHandles.has(String(activePopupActionDraft.targets[action.action_id]))?activePopupActionDraft.targets[action.action_id]:''):([action.target?.handle,uniqueEligibleTarget,currentView?.action_target_handle,inspectedDefault].find(handle=>handle&&candidateHandles.has(String(handle)))||'')):'';if(targetable){if(activePopupActionDraft&&!Object.prototype.hasOwnProperty.call(activePopupActionDraft.targets,action.action_id))activePopupActionDraft.targets[action.action_id]=targetHandle;const cached=actionTargetProjectionCache.get(actionTargetCacheKey(action.action_id,targetHandle));if(cached)action=cached;else if(targetHandle!==String(action.target?.handle||''))action={...action,target:null,status:'unavailable',reason:targetHandle?'Eligibility preview is needed for this selected target.':'Select a perceived target to check this Action.'};}if(action.action_id)renderedAvailability.set(action.action_id,action.status);const groupTitle=item.presentation.title;if(groupTitle!==activeGroup){activeGroup=groupTitle;activeCategory=document.createElement('details');activeCategory.className='action-category';activeCategory.dataset.category=groupTitle;const saved=(()=>{try{return sessionStorage.getItem(ACTION_CATEGORY_STORAGE_PREFIX+groupTitle)}catch(_){return null}})();activeCategory.open=saved===null?true:saved==='true';const categoryNode=activeCategory;activeCategory.addEventListener('toggle',()=>{try{sessionStorage.setItem(ACTION_CATEGORY_STORAGE_PREFIX+groupTitle,String(categoryNode.open))}catch(_){}});beingActionCategories.push(activeCategory);const group=document.createElement('summary');group.textContent=groupTitle;activeCategory.appendChild(group);list.appendChild(activeCategory)}const row=document.createElement('div');row.className='action-row';let delayCaption=null;row.dataset.actionStatus=action.status;row.dataset.selectionAvailable=action.selection_available===true?'true':'false';row.dataset.actionId=action.action_id||'';const committedComponent=(currentView?.action_programs||[]).flatMap(program=>program.components||[]).find(component=>component.canonical_action_id===action.action_id&&['accepted','committed','executing'].includes(component.status));if(committedComponent){row.classList.add('is-committed');row.dataset.commitmentId=String(committedComponent.commitment_id||'')}const button=document.createElement('button');button.type='button';button.textContent=canonicalActionLabel(action.action_id==='delay'?'Delay':(action.name||action.display_name));button.className=action.status==='available'?'available':'unavailable';if(committedComponent)button.classList.add('selected');button.disabled=action.status!=='available';if(button.disabled){button.removeAttribute('title');button.setAttribute('aria-description',action.reason||'This Action is currently unavailable.')}else button.title=action.reason;button.addEventListener('click',()=>{activeDraftActionName=action.name||action.display_name;activeDraftActionId=action.action_id||null});if(targetable){const label=document.createElement('label');label.className='action-target-selector';targetSelect=document.createElement('select');targetSelect.setAttribute('aria-label',`${action.display_name||action.name} target`);const empty=document.createElement('option');empty.value='';empty.textContent='Choose target';targetSelect.appendChild(empty);for(const entity of targetCandidates){const option=document.createElement('option');option.value=entity.handle;option.textContent=conciseEntityLabel(entity);targetSelect.appendChild(option)}targetSelect.value=targetHandle;targetSelect.addEventListener('change',()=>{button.disabled=true;if($('actionConfigurationDialog').open)$('actionConfigurationChoose').disabled=true;if(activePopupActionDraft)activePopupActionDraft.targets[action.action_id]=targetSelect.value;previewPopupActionTarget(action.action_id,targetSelect.value)});label.appendChild(targetSelect);row.appendChild(label);if(targetHandle&&!actionTargetProjectionCache.has(actionTargetCacheKey(action.action_id,targetHandle))&&String(action.target?.handle||'')!==String(targetHandle))previewPopupActionTarget(action.action_id,targetHandle)}const selectedActionTarget=()=>targetSelect?(targetSelect.value||null):(action.target?.handle||null);if(action.name==='Allocate passive shield coverage'&&action.attack_options?.length){button.addEventListener('click',()=>{const menu=action.attack_options.map((x,i)=>`${i+1}. ${x.name} at second ${x.boundary}`).join('\n');const answer=window.prompt(`Choose comma-separated attacks for ${action.shield_name} (maximum ${action.shield_size}). Only prior-round-observed attacks appear.\n${menu}`);if(answer===null)return;const indexes=answer.split(',').map(x=>Number(x.trim())-1);if(!indexes.length||indexes.some(i=>!Number.isInteger(i)||i<0||i>=action.attack_options.length)||new Set(indexes).size!==indexes.length||indexes.length>action.shield_size){$('error').textContent='Choose unique listed attack numbers up to shield capacity.';return}const selected=indexes.map(i=>action.attack_options[i].handle);let allocations=null;if(action.magic_bonus>0){allocations=[];for(const handle of selected){const option=action.attack_options.find(x=>x.handle===handle);const raw=window.prompt(`Magic +${action.magic_bonus} on ${option.name}: points assigned to reducing effective shield size for this Action (0–${action.magic_bonus}). Timing points apply to timed Block Actions only.`,'0');if(raw===null)return;const sizePoints=Number(raw);if(!Number.isInteger(sizePoints)||sizePoints<0||sizePoints>action.magic_bonus){$('error').textContent='Enter an integer within the shield magic bonus for each Action.';return}allocations.push({handle,size_points:sizePoints})}}submitShieldAllocation(action.shield_handle,selected,allocations)})}if(action.action_id==='spot'&&action.status==='available')button.addEventListener('click',()=>submitDiscovery('spot'));if(action.action_id==='listen'&&action.status==='available')button.addEventListener('click',()=>submitDiscovery('listen'));if(action.action_id==='search'&&action.status==='available')button.addEventListener('click',()=>submitDiscovery('search'));if(action.name==='Run'&&action.status==='available')button.addEventListener('click',()=>stagePopupAction('/api/generated/run',{},traceUI('run_clicked')));if(action.action_id==='move'&&action.status==='available'){button.id='actionMove';const destination=document.createElement('select');destination.setAttribute('aria-label','Move destination hex');const map=currentView?.map;if(map){const columns=map.column_row_ranges||Array.from({length:map.width_cells},(_,column)=>[column,[[0,map.height_cells-1]]]);for(const [column,ranges]of columns)for(const [first,last]of ranges)for(let rowIndex=first;rowIndex<=last;rowIndex++){const option=document.createElement('option');option.value=JSON.stringify({column,row:rowIndex});option.textContent=`Hex (${column}, ${rowIndex})`;destination.appendChild(option)}}row.appendChild(destination);const rate=document.createElement('select');rate.setAttribute('aria-label','Move rate');for(const value of ['walk','hustle','jog','run','sprint']){const option=document.createElement('option');option.value=value;option.textContent=value[0].toUpperCase()+value.slice(1);rate.appendChild(option)}rate.value=currentView?.movement_plan?.rate||'walk';row.appendChild(rate);const facing=document.createElement('select');facing.setAttribute('aria-label','Move facing policy');for(const [value,label]of [['turn','Turn and move'],['maintain','Maintain facing']]){const option=document.createElement('option');option.value=value;option.textContent=label;facing.appendChild(option)}facing.value=currentView?.movement_plan?.facing_policy||'turn';row.appendChild(facing);button.addEventListener('click',()=>{if(!destination.value){$('error').textContent='Choose a represented destination hex.';return}const cell=JSON.parse(destination.value),sequence=traceUI('popup_move_action_selected',{...cell,rate:rate.value,facing_policy:facing.value});return serializeMutation(async()=>{await req('/api/generated/destination',{...cell,rate:rate.value,facing_policy:facing.value},sequence);$('error').textContent='Move added to the draft. Commit submits the movement plan; movement advances only at native Encounter boundaries.'})})}if(action.name==='Touch'&&action.status==='available'&&(targetSelect||action.target)&&(targetSelect||action.target).type)button.addEventListener('click',()=>submitTouch(selectedActionTarget()));if(action.name==='Multiple Touch'&&action.status==='available'&&(targetSelect||action.target)){const priorities=document.createElement('select');priorities.setAttribute('aria-label','Multiple-action priority allocation');for(const [value,label]of [['0,3','Prioritize first Touch · 0, 3'],['3,0','Prioritize second Touch · 3, 0'],['1,2','Prioritize first Touch · 1, 2'],['2,1','Prioritize second Touch · 2, 1']]){const option=document.createElement('option');option.value=value;option.textContent=label;priorities.appendChild(option)}row.appendChild(priorities);button.addEventListener('click',()=>submitMultipleTouch(selectedActionTarget(),priorities.value))}if(action.name==='Multiple Grapple + Break hold'&&action.status==='available'&&(targetSelect||action.target)){const order=document.createElement('select');order.setAttribute('aria-label','Multiple contact action order');for(const [value,label]of [['grapple,break hold','Grapple first, then Break hold'],['break hold,grapple','Break hold first, then Grapple']]){const option=document.createElement('option');option.value=value;option.textContent=label;order.appendChild(option)}row.appendChild(order);const priorities=document.createElement('select');priorities.setAttribute('aria-label','Multiple contact priority allocation');for(const [value,label]of [['0,3','Prioritize first Action · 0, 3'],['3,0','Prioritize second Action · 3, 0'],['1,2','Prioritize first Action · 1, 2'],['2,1','Prioritize second Action · 2, 1']]){const option=document.createElement('option');option.value=value;option.textContent=label;priorities.appendChild(option)}row.appendChild(priorities);button.addEventListener('click',()=>submitMultipleGrappleBreak(selectedActionTarget(),order.value,priorities.value))}if(action.name==='Cancel Action program'&&action.status==='available')button.addEventListener('click',abortMultipleAction);if(action.name==='Shield bash'&&action.status==='available'&&(targetSelect||action.target)&&action.weapon_options?.length){const shield=document.createElement('select');shield.setAttribute('aria-label','Shield bash equipment and motion');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.motion} · ${item.duration_seconds}s`;shield.appendChild(option)}row.appendChild(shield);const selectedShield=()=>action.weapon_options[Number(shield.value)];const allocation=createCombatStrategyEditor(row,selectedShield,action.action_id,selectedActionTarget);shield.addEventListener('change',allocation.sync);button.addEventListener('click',()=>{const item=selectedShield();submitMeleeStrike(selectedActionTarget(),item.motion,false,item.handle,false,true,allocation.values())})}if(action.group==='Physical contact'&&action.status==='available'&&(targetSelect||action.target)&&action.event_type==='end-run'){const exit=document.createElement('select');exit.setAttribute('aria-label','End Run exit hex');for(const cell of(action.exit_cells||[])){const option=document.createElement('option');option.value=JSON.stringify({column:cell.column,row:cell.row});option.textContent=`Exit ${cell.column}, ${cell.row} · ${cell.duration_seconds}s`;exit.appendChild(option)}button.disabled=button.disabled||!(action.exit_cells||[]).length;row.appendChild(exit);button.addEventListener('click',()=>{const cell=exit.value?JSON.parse(exit.value):null;submitGrappling(action.event_type,selectedActionTarget(),null,null,cell)})}else if(action.group==='Physical contact'&&action.action_id!=='touch'&&action.status==='available'&&(targetSelect||action.target)&&action.event_type!=='multiple-touch'&&action.event_type!=='multiple-contact'){let hand=null;if(['grab','grab object','release grip'].includes(action.event_type)&&action.hands?.length){const select=document.createElement('select');select.setAttribute('aria-label',action.event_type==='grab object'?'Free hand for Object Grab':action.event_type==='grab'?'Free hand for Grab':'Grip to release');for(const value of action.hands){const option=document.createElement('option');option.value=value;option.textContent=value;select.appendChild(option)}row.appendChild(select);let gripLocation=null;if(action.event_type==='grab object'&&action.grip_locations?.length){gripLocation=document.createElement('select');gripLocation.setAttribute('aria-label','Rope Grip location');for(const value of action.grip_locations){const option=document.createElement('option');option.value=String(value);option.textContent=`Grip at ${value} m`;gripLocation.appendChild(option)}row.appendChild(gripLocation)}button.addEventListener('click',()=>submitGrappling(action.event_type,selectedActionTarget(),select.value,null,null,gripLocation?Number(gripLocation.value):null))}else if(action.event_type==='pin'){button.setAttribute('aria-label',`${action.name} · ${action.position==='pin_top'?'on top':'on bottom'}`);button.addEventListener('click',()=>submitGrappling(action.event_type,selectedActionTarget(),null,action.position))}else if(['takedown','trip'].includes(action.event_type)){const select=document.createElement('select');select.setAttribute('aria-label',action.event_type==='trip'?'Defender Trip ability':`${action.event_type} position`);const values=action.event_type==='takedown'?['prone','kneeling']:['STR','DEX'];for(const value of values){const option=document.createElement('option');option.value=value;option.textContent=value;select.appendChild(option)}row.appendChild(select);button.addEventListener('click',()=>submitGrappling(action.event_type,selectedActionTarget(),null,select.value))}else button.addEventListener('click',()=>submitGrappling(action.event_type,selectedActionTarget(),hand))}if((action.name==='disarm (armed)'||action.name==='disarm (unarmed)')&&action.status==='available'&&(targetSelect||action.target)){const motion=document.createElement('select');motion.setAttribute('aria-label','Disarm attack motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);let hand=null;if(action.unarmed){hand=document.createElement('select');hand.setAttribute('aria-label','Disarm custody result');const drop=document.createElement('option');drop.value='';drop.textContent='Drop in defender hex';hand.appendChild(drop);for(const value of(action.take_hands||[])){const option=document.createElement('option');option.value=value;option.textContent=`Take in ${value}`;hand.appendChild(option)}row.appendChild(hand)}button.addEventListener('click',()=>submitDisarm(selectedActionTarget(),motion.value,action.unarmed===true,hand?.value||null))}if(action.name==='break weapon (armed)'&&action.status==='available'&&(targetSelect||action.target))button.addEventListener('click',()=>submitBreakWeapon(selectedActionTarget()));if(action.name==='coup de grace'&&action.status==='available'&&(targetSelect||action.target)){const motion=document.createElement('select');motion.setAttribute('aria-label','Coup de grace weapon motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);const selectedMotion=()=>action.motions.find(item=>item.motion===motion.value),allocation=createCombatStrategyEditor(row,()=>{const item=selectedMotion();return item?{handle:null,strategy_limits:item.strategy_limits}:null},action.action_id,selectedActionTarget);motion.addEventListener('change',allocation.sync);button.addEventListener('click',()=>submitCoupDeGrace(selectedActionTarget(),motion.value,allocation.values()))}if(['swing at object','thrust at object','two-handed swing at object','two-handed thrust at object'].includes(action.name)&&action.status==='available'&&(targetSelect||action.target)){let weaponChoice=null;if(action.weapon_options?.length){weaponChoice=document.createElement('select');weaponChoice.setAttribute('aria-label',action.two_handed?'Held weapon for two-handed Object strike':'Held weapon for Object strike');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.duration_seconds}s`;weaponChoice.appendChild(option)}row.appendChild(weaponChoice)}const selectedWeapon=()=>weaponChoice&&action.weapon_options[Number(weaponChoice.value)];const allocation=createCombatStrategyEditor(row,selectedWeapon,action.action_id,selectedActionTarget);if(weaponChoice)weaponChoice.addEventListener('change',allocation.sync);button.addEventListener('click',()=>{const item=selectedWeapon();submitObjectStrike(selectedActionTarget(),action.motion,item?.handle,action.two_handed===true,allocation.values())})}if((action.name==='feint (armed)'||action.name==='feint (unarmed)')&&action.status==='available'&&(targetSelect||action.target)){const motion=document.createElement('select');motion.setAttribute('aria-label',action.unarmed?'Unarmed Feint body profile and motion':'Feint attack motion');for(const item of(action.motions||[])){const option=document.createElement('option');option.value=JSON.stringify({motion:item.motion,body_region:item.body_region||null});option.textContent=`${item.body_region?item.body_region+' · ':''}${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);button.addEventListener('click',()=>{const selected=JSON.parse(motion.value);submitFeint(selectedActionTarget(),selected.motion,action.unarmed,selected.body_region)})}if(action.name==='Pick up'&&action.status==='available'&&(targetSelect||action.target)){button.id='actionPickup';button.addEventListener('click',()=>stagePopupAction('/api/generated/pickup',{handle:selectedActionTarget()},traceUI('pickup_clicked')))}if(action.name==='Charge'&&action.status==='available'&&(targetSelect||action.target)&&action.weapon_options?.length){const choice=document.createElement('select');choice.setAttribute('aria-label','Charge held Weapon, motion and grip');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.motion} · ${item.grip} · ${item.duration_seconds}s`;choice.appendChild(option)}row.appendChild(choice);const selectedCharge=()=>action.weapon_options[Number(choice.value)];const allocation=createCombatStrategyEditor(row,selectedCharge,action.action_id,selectedActionTarget);choice.addEventListener('change',allocation.sync);button.addEventListener('click',()=>{const item=selectedCharge();submitMeleeStrike(selectedActionTarget(),item.motion,true,item.handle,item.two_handed===true,false,allocation.values())})}if(action.name.toLowerCase().startsWith('two-handed ')&&action.name.toLowerCase().endsWith(' at being')&&action.status==='available'&&(targetSelect||action.target)&&action.weapon_options?.length){const weapon=document.createElement('select');weapon.setAttribute('aria-label','Two-handed held weapon');for(const item of action.weapon_options){const option=document.createElement('option');option.value=item.handle;option.textContent=`${item.name} · ${item.duration_seconds}s`;weapon.appendChild(option)}row.appendChild(weapon);const allocation=createCombatStrategyEditor(row,()=>action.weapon_options.find(item=>item.handle===weapon.value),action.action_id,selectedActionTarget);weapon.addEventListener('change',allocation.sync);button.addEventListener('click',()=>submitMeleeStrike(selectedActionTarget(),action.motion,false,weapon.value,true,false,allocation.values()))}if((action.name.toLowerCase()==='swing at being'||action.name.toLowerCase()==='thrust at being')&&action.status==='available'&&(targetSelect||action.target)){let weaponChoice=null;if(action.weapon_options?.length){weaponChoice=document.createElement('select');weaponChoice.setAttribute('aria-label','Held weapon and grip');for(const [index,item]of action.weapon_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.grip} · ${item.duration_seconds}s`;weaponChoice.appendChild(option)}row.appendChild(weaponChoice)}const selectedWeapon=()=>weaponChoice&&action.weapon_options[Number(weaponChoice.value)];const allocation=createCombatStrategyEditor(row,selectedWeapon,action.action_id,selectedActionTarget);if(weaponChoice)weaponChoice.addEventListener('change',allocation.sync);button.addEventListener('click',()=>{const item=selectedWeapon();submitMeleeStrike(selectedActionTarget(),action.motion,false,item?.handle,item?.grip==='two-handed',false,allocation.values())})}if(action.name==='Dodge'&&action.status==='available'){if(action.dodge_mode==='use'&&(targetSelect||action.target)){button.addEventListener('click',()=>submitDodge(selectedActionTarget()));}else{const timing=document.createElement('select');timing.id='dodgeTiming';timing.setAttribute('aria-label','Dodge timing points');for(const points of(action.dodge_timing||[])){const option=document.createElement('option');option.value=points;option.textContent=`${points} timing · ${(action.strategy_pool||0)-points} defense`;timing.appendChild(option)}row.appendChild(timing);button.addEventListener('click',()=>submitDodgePreparation(action.strategy_pool,Number(timing.value)))}}if(action.name==='Parry (armed)'&&action.status==='available'){const choice=document.createElement('select');choice.setAttribute('aria-label',action.parry_mode==='use'?'Retained Parry weapon':'Parry weapon and motion');for(const [index,item]of(action.parry_options||[]).entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.name} · ${item.motion}${item.timing_seconds?` · ${item.timing_seconds}s`:''}`;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>{const item=(action.parry_options||[])[Number(choice.value)];if(!item)return;if(action.parry_mode==='use'&&(targetSelect||action.target))submitParry({handle:selectedActionTarget(),weapon_handle:item.weapon_handle});else submitParry({weapon_handle:item.weapon_handle,motion:item.motion})})}if(action.name==='Parry (unarmed)'&&action.status==='available'){const choice=document.createElement('select');choice.setAttribute('aria-label','Unarmed Parry hand');for(const item of(action.parry_options||[])){const option=document.createElement('option');option.value=item.hand;option.textContent=item.name;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>{if(action.parry_mode==='use'&&(targetSelect||action.target))submitParry({handle:selectedActionTarget(),hand:choice.value});else submitParry({hand:choice.value})})}if(action.name==='Block'&&action.status==='available'&&(targetSelect||action.target)&&action.shields?.length){const shield=document.createElement('select');shield.setAttribute('aria-label','Equipped shield');for(const item of action.shields){const option=document.createElement('option');option.value=item.handle;option.textContent=`${item.name} · size ${item.size}${item.magic_bonus?` · magic +${item.magic_bonus}`:''}`;option.dataset.magicBonus=String(item.magic_bonus??0);shield.appendChild(option)}row.appendChild(shield);const sizePoints=document.createElement('input');sizePoints.type='number';sizePoints.min='0';sizePoints.max='5';sizePoints.step='1';sizePoints.value='0';sizePoints.setAttribute('aria-label','Magic shield size points');row.appendChild(sizePoints);const timingPoints=document.createElement('input');timingPoints.type='number';timingPoints.min='0';timingPoints.max='5';timingPoints.step='1';timingPoints.value='0';timingPoints.setAttribute('aria-label','Magic shield timing points');row.appendChild(timingPoints);const syncMagicLimit=()=>{const bonus=Number(shield.selectedOptions[0]?.dataset.magicBonus||0);sizePoints.max=String(bonus);timingPoints.max=String(bonus)};shield.addEventListener('change',syncMagicLimit);syncMagicLimit();button.addEventListener('click',()=>{const bonus=Number(shield.selectedOptions[0]?.dataset.magicBonus||0),size=Number(sizePoints.value),timing=Number(timingPoints.value);if(!Number.isInteger(size)||!Number.isInteger(timing)||size<0||timing<0||size+timing>bonus){$('error').textContent=`Allocate no more than the shield's magic bonus (${bonus}).`;return}submitBlock(selectedActionTarget(),shield.value,size,timing)})}if(action.name==='break weapon (unarmed)'&&action.status==='available'&&(targetSelect||action.target)){button.id='actionBreakWeaponUnarmed';button.addEventListener('click',()=>submitBreakWeapon(selectedActionTarget(),true))}if(action.name==='Yield'&&action.status==='available'&&(targetSelect||action.target))button.addEventListener('click',()=>submitYield(selectedActionTarget()));if(action.name==='Run')button.id='actionRun';if((action.name==='Change facing'||action.name==='Change posture')&&action.status==='available'&&action.choices?.length){const choice=document.createElement('select');choice.setAttribute('aria-label',action.name==='Change facing'?'New facing':'New posture');for(const item of action.choices){const option=document.createElement('option');option.value=String(item.value);option.textContent=item.label;choice.appendChild(option)}row.appendChild(choice);button.id=action.name==='Change facing'?'actionChangeFacing':'actionChangePosture';button.addEventListener('click',()=>submitInSituPosition(action.name.toLowerCase(),action.name==='Change facing'?Number(choice.value):choice.value))}if(action.name==='Touch')button.id='actionTouch';if(action.name==='feint (armed)'||action.name==='feint (unarmed)')button.id='actionFeint';if(action.name==='coup de grace')button.id='actionCoupDeGrace';if(action.name==='swing at object')button.id='actionObjectSwing';if(action.name==='thrust at object')button.id='actionObjectThrust';if(action.name==='Pick up')button.id='actionPickup';if(action.name==='swing at being')button.id='actionMeleeSwing';if(action.name==='thrust at being')button.id='actionMeleeThrust';if(action.name==='Dodge')button.id='actionDodge';if(action.name==='Parry (armed)')button.id='actionParry';if(action.name==='Parry (unarmed)')button.id='actionParryUnarmed';if(action.name==='Block')button.id='actionBlock';if(action.name==='Yield')button.id='actionYield';if(action.action_id==='draw'){button.id='actionReadyWeapon';if(action.target&&action.hands&&action.hands.length){const hand=document.createElement('select');hand.id='readyWeaponHand';hand.setAttribute('aria-label','Free native hand');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.addEventListener('click',()=>stagePopupAction('/api/generated/ready-weapon',{handle:selectedActionTarget(),hand:hand.value},traceUI('ready_weapon_clicked')))}}if((action.name.toLowerCase()==='don shield'||action.name.toLowerCase()==='remove shield')&&action.status==='available'&&(targetSelect||action.target)&&action.hands?.length){const hand=document.createElement('select');hand.setAttribute('aria-label',action.name==='don shield'?'Hand to don shield':'Hand to remove shield');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.addEventListener('click',()=>submitShieldEquipment(selectedActionTarget(),hand.value,action.operation))}if((action.name==='Plant Tower Shield'||action.name==='Orient Tower Shield')&&action.status==='available'&&(targetSelect||action.target)&&action.facings?.length){const facing=document.createElement('select');facing.setAttribute('aria-label','Tower shield facing');for(const row of action.facings){const option=document.createElement('option');option.value=String(row.facing);option.textContent=`${row.label} · heading ${row.facing}`;facing.appendChild(option)}row.appendChild(facing);button.addEventListener('click',()=>submitShieldEquipment(selectedActionTarget(),null,action.operation,Number(facing.value)))}if(action.action_id==='load-crossbow'&&action.status==='available'&&action.load_options?.length){const choice=document.createElement('select');choice.setAttribute('aria-label','Repeating crossbow to load');for(const item of action.load_options){const option=document.createElement('option');option.value=item.launcher_handle;option.textContent=`${item.launcher_name||action.target?.name||'Repeating crossbow'} · ${item.duration_seconds}s`;choice.appendChild(option)}row.appendChild(choice);button.addEventListener('click',()=>submitReadyPreparation(choice.value,'reload',null,0,0))}if(action.action_id==='nock'&&action.status==='available'&&action.nock_options?.length){const choice=document.createElement('select');choice.setAttribute('aria-label','Bow and held arrow to nock');for(const[index,item]of action.nock_options.entries()){const option=document.createElement('option');option.value=String(index);option.textContent=`${item.launcher_name} · ${item.ammunition_name} · ${item.duration_seconds}s`;choice.appendChild(option)}row.appendChild(choice);const timing=document.createElement('input');timing.type='number';timing.min='0';timing.step='1';timing.value='0';timing.setAttribute('aria-label','Nock timing points');const syncTiming=()=>timing.max=String(action.nock_options[Number(choice.value)]?.timing_strategy_pool??0);choice.addEventListener('change',syncTiming);syncTiming();row.appendChild(timing);button.id='actionNock';button.addEventListener('click',()=>{const item=action.nock_options[Number(choice.value)];submitReadyPreparation(item.launcher_handle,'nock',item.ammunition_handle,Number(timing.value),item.timing_strategy_pool??0)})}if(action.action_id==='drop'&&action.status==='available'&&action.drop_options?.length){const dropChoice=document.createElement('select');dropChoice.setAttribute('aria-label','Held Object to Drop');for(const item of action.drop_options){const option=document.createElement('option');option.value=item.handle;option.textContent=`${item.name} · ${item.hand||'held'}`;dropChoice.appendChild(option)}row.appendChild(dropChoice);button.id='actionDrop';button.addEventListener('click',()=>submitDrop(dropChoice.value))}if(action.action_id==='regrip'&&action.status==='available'&&(targetSelect||action.target)&&action.hands?.length){const hand=document.createElement('select');hand.setAttribute('aria-label','Destination hand for Regrip');for(const name of action.hands){const option=document.createElement('option');option.value=name;option.textContent=name;hand.appendChild(option)}row.appendChild(hand);button.id='actionRegrip';button.addEventListener('click',()=>submitRegrip(selectedActionTarget(),hand.value))}if(action.name.toLowerCase()==='ready object'){button.id='actionReadyPreparation';if(action.target&&action.motions?.length){const motion=document.createElement('select');motion.id='readyPreparationMotion';motion.setAttribute('aria-label','Weapon motion to ready');for(const item of action.motions){const option=document.createElement('option');option.value=item.motion;option.textContent=`${item.motion} · ${item.duration_seconds}s`;motion.appendChild(option)}row.appendChild(motion);const ammunition=document.createElement('select');ammunition.setAttribute('aria-label','Held arrow to nock');const timing=document.createElement('input');timing.type='number';timing.min='0';timing.step='1';timing.value='0';timing.setAttribute('aria-label','Nock timing points');const syncAmmunition=()=>{const selected=action.motions.find(item=>item.motion===motion.value);ammunition.replaceChildren();for(const item of(selected?.ammunition||[])){const option=document.createElement('option');option.value=item.handle;option.textContent=item.name;ammunition.appendChild(option)}ammunition.hidden=!((selected?.ammunition||[]).length);timing.max=String(selected?.timing_strategy_pool??0);timing.hidden=motion.value!=='nock'};motion.addEventListener('change',syncAmmunition);syncAmmunition();row.appendChild(ammunition);row.appendChild(timing);button.addEventListener('click',()=>{const selected=action.motions.find(item=>item.motion===motion.value);submitReadyPreparation(selectedActionTarget(),motion.value,['nock','load'].includes(motion.value)?ammunition.value:null,Number(timing.value),selected?.timing_strategy_pool??0)})}}if(action.name.toLowerCase()==='delay'){button.id='actionDelay';button.textContent='Delay';button.setAttribute('aria-label','Delay');const caption=document.createElement('span');caption.className='action-reason';caption.textContent='Defer completion of the current Action or initiation of a new Action by one second.';delayCaption=caption;button.title=caption.textContent;button.addEventListener('click',()=>submitDelay())}row.insertBefore(button,row.firstChild||null);const explanation=document.createElement('div');explanation.className='action-explanation';if(delayCaption)explanation.appendChild(delayCaption);else{const reason=document.createElement('span');reason.className='action-reason';reason.textContent=action.reason;explanation.appendChild(reason)}row.appendChild(explanation);activeCategory.appendChild(row)}count.textContent=`${[...renderedAvailability.values()].filter(status=>status==='available').length} / ${catalog.entries.length} actionable`;catalogRoot.appendChild(list);const relocated=[...list.querySelectorAll('.action-row[data-action-id]')].filter(row=>['delay','run','move'].includes(row.dataset.actionId));beingRelocatedActionRows=relocated;const delayRow=relocated.find(row=>row.dataset.actionId==='delay');if(delayRow)catalogRoot.insertBefore(delayRow,list);const movementRows=relocated.filter(row=>row.dataset.actionId==='run'||row.dataset.actionId==='move');if(movementRows.length){const movementGroup=document.createElement('div');movementGroup.className='action-special-group';for(const row of movementRows)movementGroup.appendChild(row);catalogRoot.insertBefore(movementGroup,list)}for(const category of [...list.querySelectorAll('.action-category')])if(!category.querySelector('.action-row'))category.remove();applyActionFilter();if(includeProgram)renderActionProgramComposer(catalog,host)}
function createCombatStrategyEditor(row, weaponFor, actionId=null, targetHandleFor=()=>null){
 const fieldset=document.createElement('fieldset'); fieldset.className='combat-strategy-allocation';
 const legend=document.createElement('legend'); legend.textContent='Combat Strategy allocation'; fieldset.appendChild(legend);
 const summary=document.createElement('p'); summary.className='strategy-pool-summary'; summary.setAttribute('aria-live','polite'); fieldset.appendChild(summary);
 const keys=['attack','defense','timing','extra_damage'], inputs={};
 const committed=(currentView?.action_programs||[]).flatMap(program=>program.components||[]).find(component=>component.canonical_action_id===actionId&&component.target_handle===(targetHandleFor()||null)&&(!weaponFor()?.handle||component.instrument_handle===weaponFor()?.handle));
 const locked=!!committed;let preferred={};try{preferred=JSON.parse(localStorage.getItem('universe-arena-strategy-preference')||'{}')||{}}catch(_){}
 for(const key of keys){
  const label=document.createElement('label'),text=document.createElement('span'); text.textContent=key.replace('_',' '); label.appendChild(text);
  const input=document.createElement('select'),limits=weaponFor()?.strategy_limits||{};
  const duration=Number.isInteger(limits.base_duration_seconds)?` (${limits.base_duration_seconds}s)`:'';
  input.setAttribute('aria-label',`${key==='timing'?'Timing'+duration:key.replace('_',' ')} allocation`);
  if(key==='extra_damage'&&limits.extra_damage_basis){const basis=limits.extra_damage_basis;label.title=`Maximum: max(0, ${basis.skill_name} ${basis.skill_level} + Strength modifier ${basis.strength_modifier >= 0?'+':''}${basis.strength_modifier}) = ${basis.maximum}; also limited by the shared pool.`}
  const initial=Number(committed?.resources?.[key]??preferred[key]??0),cap=limits[key];
  if(key==='timing'&&Array.isArray(limits.timing_options))for(const item of limits.timing_options){const option=document.createElement('option');option.value=String(item.points);option.textContent=item.seconds_saved===0?`No reduction (${item.points} ${item.points===1?'point':'points'})`:`−${item.seconds_saved}s (${item.points} ${item.points===1?'point':'points'})`;input.appendChild(option)}
  else if(Number.isInteger(cap))for(let value=0;value<=cap;value++){const option=document.createElement('option');option.value=String(value);option.textContent=String(value);input.appendChild(option)}
  input.value=String(initial); input.disabled=locked; label.appendChild(input); fieldset.appendChild(label); inputs[key]=input;
 }
 if(locked)fieldset.dataset.commitmentId=String(committed.canonical_action_id);
 const sync=()=>{
  const limits=weaponFor()?.strategy_limits||{},pool=limits.pool; let allocated=0,invalid=false; const values={};
  for(const key of keys)values[key]=Number(inputs[key].value);
  for(const key of keys){
   const input=inputs[key],value=values[key],cap=limits[key],otherAllocated=keys.reduce((sum,name)=>sum+(name===key?0:(Number.isInteger(values[name])?values[name]:0)),0);
   const affordable=Number.isInteger(pool)&&Number.isInteger(cap)?Math.max(0,Math.min(cap,pool-otherAllocated)):0;
   const options=[];
   if(key==='timing'&&Array.isArray(limits.timing_options)){
    for(const item of limits.timing_options){if(item.points<=affordable||item.points===value){const cost=item.points===1?'point':'points';options.push({value:item.points,label:item.seconds_saved===0?`No reduction (${item.points} ${cost})`:`−${item.seconds_saved}s (${item.points} ${cost})`})}}
   }else if(Number.isInteger(cap)){
    for(let points=0;points<=Math.min(cap,affordable);points++)options.push({value:points,label:String(points)})
   }
   if(Number.isInteger(value)&&value>=0&&!options.some(option=>option.value===value))options.push({value,label:`${value} (current; over pool)`});
   input.replaceChildren();for(const item of options){const option=document.createElement('option');option.value=String(item.value);option.textContent=item.label;input.appendChild(option)}input.value=String(value);
   const allowed=options.some(option=>Number(option.value)===value)&&Number.isInteger(cap)&&value<=cap&&Number.isInteger(pool)&&allocated+value<=pool;
   if(Number.isInteger(value))allocated+=value;
   if(!allowed)invalid=true; input.setAttribute('aria-invalid',String(!allowed));input.dataset.affordable=String(affordable);
   const draftReplacement=!!(activePopupActionDraft?.requests||[]).some(request=>request.action_id===actionId);
   input.disabled=!draftReplacement&&(locked||!options.length);
  }
  const replacement=(activePopupActionDraft?.requests||[]).find(request=>request.action_id===actionId);
  if(replacement&&replacement.body&&Number.isInteger(pool))replacement.body.strategy={...values};
  if(!Number.isInteger(pool)||allocated>pool)invalid=true;
  const duration=limits.adjusted_duration_by_timing?.[String(values.timing)],preview=[];
  if(Number.isInteger(limits.attack_base_level))preview.push(`Attack level ${limits.attack_base_level+values.attack}`);
  if(Number.isInteger(limits.defense_base_level))preview.push(`Defense contribution ${limits.defense_base_level+values.defense}`);
  if(Number.isInteger(duration))preview.push(`Duration ${duration}s`);
  const extraBasis=limits.extra_damage_basis,extraLabel=extraBasis?`Extra damage cap ${extraBasis.maximum} (${extraBasis.skill_name} ${extraBasis.skill_level} + Strength ${extraBasis.strength_modifier>=0?'+':''}${extraBasis.strength_modifier})`:'';
  summary.textContent=Number.isInteger(pool)?`Pool: ${pool} · Allocated: ${allocated} · Unallocated: ${Math.max(0,pool-allocated)}${preview.length?' · '+preview.join(' · '):''}${extraLabel?' · '+extraLabel:''}${invalid?' · Invalid allocation; correct the highlighted values.':' · Unused points are permitted.'}`:'Strategy pool unavailable for this weapon.';
  summary.dataset.valid=String(!invalid&&Number.isInteger(pool));
 };
 for(const input of Object.values(inputs))input.addEventListener('change',()=>{sync();try{localStorage.setItem('universe-arena-strategy-preference',JSON.stringify(Object.fromEntries(keys.map(key=>[key,Number(inputs[key].value)]))))}catch(_){}}); row.appendChild(fieldset); sync();
 return {sync,values:()=>{
  if(!Number.isInteger(weaponFor()?.strategy_limits?.pool))return null;
  return Object.fromEntries(keys.map(key=>[key,Number(inputs[key].value)]));
 }};
}
function submitPickup(handle){const sequence=traceUI('pickup_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/pickup',{handle},sequence));$('error').textContent='Native Pick up Choice accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDrop(handle){const sequence=traceUI('drop_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/drop',{handle},sequence));$('error').textContent='Native one-second Drop accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitRegrip(handle,hand){const sequence=traceUI('regrip_clicked',{hand});return serializeMutation(async()=>{try{show(await req('/api/generated/regrip',{handle,hand},sequence));$('error').textContent='Native one-second Regrip accepted; advance one second to resolve.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitReadyWeapon(handle,hand){const sequence=traceUI('ready_weapon_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/ready-weapon',{handle,hand},sequence));$('error').textContent=`Native weapon draw Choice accepted for ${hand}; advance two seconds to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitShieldEquipment(handle,hand,operation,facing=null){const sequence=traceUI('shield_equipment_clicked',{operation,hand,facing});return serializeMutation(async()=>{try{show(await req('/api/generated/shield-equipment',{handle,hand,operation,facing},sequence));$('error').textContent=operation==='plant'||operation==='orient'?`Native tower-shield ${operation} accepted for 2 seconds; advance to resolve.`:`Native ${operation} Shield Choice accepted for ${hand}; advance its adopted timing to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitReadyPreparation(handle,motion,ammunition_handle=null,timing=0,timing_pool=0){if(motion==='nock'&&(!Number.isInteger(timing)||timing<0||timing>timing_pool)){$('error').textContent='Enter a whole Nock timing allocation within the displayed available pool.';return}const sequence=traceUI('ready_preparation_clicked',{motion,timing});return serializeMutation(async()=>{try{show(await req('/api/generated/ready-preparation',{handle,motion,...(ammunition_handle?{ammunition_handle}:{}),...(motion==='nock'?{strategy:{timing}}:{})},sequence));$('error').textContent=`Native Ready for ${motion} accepted; advance its preparation time to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDelay(){const sequence=traceUI('delay_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/delay',{},sequence));$('error').textContent='Native Delay accepted; advance one second to continue.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitShieldAllocation(shield_handle,attack_handles,attack_allocations=null){const sequence=traceUI('passive_shield_allocation_clicked',{count:attack_handles.length});return serializeMutation(async()=>{try{const payload={shield_handle,attack_handles};if(attack_allocations)payload.attack_allocations=attack_allocations;show(await req('/api/generated/shield-allocation',payload,sequence));$('error').textContent='Prior-round-observed passive shield coverage recorded; no Action time or capacity was used.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitSpot(){return submitDiscovery('spot')}
function submitDiscovery(sense){const sequence=traceUI(`${sense}_clicked`),payload=sense==='spot'?{}:{sense};return serializeMutation(async()=>{try{show(await req('/api/generated/'+sense,payload,sequence));$('error').textContent=`Native target-free six-second ${sense[0].toUpperCase()+sense.slice(1)} Choice accepted.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMeleeStrike(handle,motion,charge=false,weaponHandle=null,twoHanded=false,shieldBash=false,strategy=null){const sequence=traceUI('melee_strike_clicked'),payload={handle,motion};if(charge)payload.charge=true;if(weaponHandle)payload.weapon_handle=weaponHandle;if(charge||twoHanded)payload.two_handed=twoHanded;if(shieldBash)payload.shield_bash=true;if(strategy)payload.strategy=strategy;return serializeMutation(async()=>{try{show(await req('/api/generated/melee-strike',payload,sequence));$('error').textContent=charge?`Native Charge ${motion} Choice accepted; its relative speed and reach resolve at impact.`:`Native Dagger ${motion} Choice accepted; advance to its native resolution boundary.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitGrappling(action,handle,hand=null,position=null,exitCell=null,gripLocation=null){const sequence=traceUI('physical_contact_action_clicked',{action});return serializeMutation(async()=>{try{const payload={action,handle};if(hand)payload.hand=hand;if(position)payload.position=position;if(exitCell)payload.exit_cell=exitCell;if(gripLocation!==null)payload.grip_location_m=gripLocation;show(await req('/api/generated/grappling',payload,sequence));$('error').textContent=`Native ${action} Choice accepted; advance its adopted timing to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function cancelContactAction(){const sequence=traceUI('physical_contact_action_cancelled');return serializeMutation(async()=>{try{show(await req('/api/generated/cancel-contact',{},sequence));$('error').textContent='Pending contact Action cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitTouch(handle){const sequence=traceUI('touch_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/touch',{handle},sequence));$('error').textContent='Native one-second opposed Touch Choice accepted; advance to its native boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitInSituPosition(action,value){const sequence=traceUI('in_situ_position_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/in-situ-position',{action,value},sequence));$('error').textContent=`Native one-second ${action} accepted; advance one second to resolve.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMultipleTouch(handle,priorityText){const priorities=priorityText.split(',').map(Number);const sequence=traceUI('multiple_touch_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-touch',{handle,priorities},sequence));$('error').textContent='Ordered two-Touch Multiple-action program accepted; it repeats each completed cycle until cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitMultipleGrappleBreak(handle,orderText,priorityText){const priorities=priorityText.split(',').map(Number),actions=orderText.split(',');const sequence=traceUI('multiple_contact_program_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-contact',{handle,actions,priorities},sequence));$('error').textContent='Ordered Grapple + Break-hold Multiple-action program accepted with native six-second and one-second timings.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function abortMultipleAction(){const sequence=traceUI('multiple_action_aborted');return serializeMutation(async()=>{try{show(await req('/api/generated/multiple-actions/abort',{},sequence));$('error').textContent='Your ordered Action program was cancelled.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDisarm(handle,motion,unarmed=false,hand=null){const sequence=traceUI('disarm_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/disarm',{handle,motion,unarmed,...(hand?{hand}:{})},sequence));$('error').textContent='Native Disarm Choice accepted; advance through its adopted timing.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDisarmLanding(handle,column,row){const sequence=traceUI('disarm_landing_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/disarm-landing',{handle,column,row},sequence));$('error').textContent='The exact Weapon was released into the selected clear hex.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitBreakWeapon(handle,unarmed=false){const sequence=traceUI('break_weapon_clicked');return serializeMutation(async()=>{try{show(await req(unarmed?'/api/generated/break-weapon-unarmed':'/api/generated/break-weapon',{handle},sequence));$('error').textContent='Native Break weapon Choice accepted; advance to its pre-attack boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitObjectStrike(handle,motion,weaponHandle=null,twoHanded=false,strategy=null){const sequence=traceUI('object_strike_clicked'),payload={handle,motion,two_handed:twoHanded};if(weaponHandle)payload.weapon_handle=weaponHandle;if(strategy)payload.strategy=strategy;return serializeMutation(async()=>{try{show(await req('/api/generated/object-strike',payload,sequence));$('error').textContent=`Native Object ${motion} Choice accepted; advance to its weapon-timing boundary.`}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitCoupDeGrace(handle,motion,strategy){const sequence=traceUI('coup_de_grace_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/coup-de-grace',{handle,motion,strategy},sequence));$('error').textContent='Native Coup de grace accepted; advance through the weapon timing.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitFeint(handle,motion,unarmed=false,body_region=null){const sequence=traceUI('feint_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/feint',{handle,motion,unarmed,body_region},sequence));$('error').textContent='Native Feint Choice accepted; advance through its half-timing boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDodgePreparation(pool,timing){const sequence=traceUI('dodge_prepare_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/dodge',{defense:pool-timing,timing},sequence));$('error').textContent='Native Dodge preparation accepted; it becomes ready at its native boundary and remains available until committed.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitDodge(handle){const sequence=traceUI('dodge_committed_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/dodge',{handle},sequence));$('error').textContent='Retained native Dodge assigned before the attack outcome; the ordinary attack roll determines its result.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitParry(payload){const sequence=traceUI('parry_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/parry',payload,sequence));$('error').textContent=payload.handle?'Retained native Parry assigned before the attack outcome.':'Native target-free Parry preparation accepted.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitBlock(handle,shieldHandle,size_points=0,timing_points=0){const sequence=traceUI('block_clicked',{size_points,timing_points});return serializeMutation(async()=>{try{show(await req('/api/generated/block',{handle,shield_handle:shieldHandle,size_points,timing_points},sequence));$('error').textContent='Native shield Block accepted; it resolves with the observed strike.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function submitYield(handle){const sequence=traceUI('yield_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/yield',{handle},sequence));$('error').textContent='Native one-second Yield accepted with the selected movement-away destination.'}catch(error){$('error').textContent=error.message;await refresh()}})}
function chooseRunAction(){const sequence=traceUI('run_clicked');return serializeMutation(async()=>{try{show(await req('/api/generated/run',{},sequence));$('error').textContent='Native Run Choice accepted; Encounter activated.'}catch(error){$('error').textContent=error.message;await refresh()}})}
$('startEncounter').onclick=chooseRunAction;
function renderLanPendingAction(s){for(const pending of s.lan?.own_pending_actions||[]){const rows=[...$('dialogBody').querySelectorAll('.action-row[data-action-id]'),...$('persistentActionContent').querySelectorAll('.action-row[data-action-id]')],row=rows.find(item=>item.dataset.actionId===pending.action_id)||rows.find(item=>(item.querySelector('button')?.textContent||'').trim().toLocaleLowerCase()===(pending.name||'').trim().toLocaleLowerCase());if(!row)continue;row.classList.add('is-lan-pending');const button=row.querySelector('button');if(button){button.classList.add('selected');button.setAttribute('aria-pressed','true')}if(pending.target_handle){for(const select of row.querySelectorAll('select'))if([...select.options].some(option=>option.value===pending.target_handle))select.value=pending.target_handle;let target=row.querySelector('.action-target');if(!target){target=document.createElement('span');target.className='action-target';row.appendChild(target)}target.textContent=`Pending Ready · ${pending.target_name||'target'}`}for(const select of row.querySelectorAll('.combat-strategy-allocation select')){const key=select.getAttribute('aria-label')||select.name||'';const match=Object.entries(pending.strategy||{}).find(([name])=>key.toLowerCase().includes(name.toLowerCase()));if(match)select.value=String(match[1])}}}
function renderPopup(s){const body=$('dialogBody');body.replaceChildren();if(popupKind==='hex'){ensurePopupActionDraft(null);renderHexPopup(s);return}if(popupKind==='character'&&s.character){ensurePopupActionDraft(s);$('dialogTitle').textContent=s.character.identity.display_name+beingActivitySuffix(s.player_apparent_activity);renderCharacterSheet(s.character,s.action_catalog,null,true,s.entities||[],s.character.npcgen_specification);renderLanPendingAction(s);if(s.grappling_action?.status==='executing'||s.touch_action?.status==='executing'){const cancel=document.createElement('button');cancel.type='button';cancel.id='cancelContactAction';cancel.textContent='Cancel pending contact Action';cancel.addEventListener('click',cancelContactAction);body.appendChild(cancel)}return}const e=s.selected_entity;if(popupKind!=='entity'||!e){closeEntityPopup();return}if(e.category==='being'&&s.selected_being){ensurePopupActionDraft(null);$('dialogTitle').textContent=e.name+beingActivityText(e);renderCharacterSheet(s.selected_being,null,`Your Actions targeting ${e.name}`,false,s.entities||[]);return}ensurePopupActionDraft(s);$('dialogTitle').textContent=conciseEntityLabel(e).split(' · ')[0];const addField=(label,value)=>{const p=document.createElement('p');p.textContent=`${label}: ${value}`;body.appendChild(p)};addField('Name',e.name);if(!e.type||e.type.trim().toLocaleLowerCase()!==String(e.name||'').trim().toLocaleLowerCase())addField('Type',e.type);addField('Entity',e.category==='being'?'Being':'Object');addField('State',e.present_state);if(e.position_meters)addField('Position',`(${formatMeters(e.position_meters.x)}, ${formatMeters(e.position_meters.y)}, ${formatMeters(e.position_meters.z)}) m`);if(e.observed_motion_interval){const m=e.observed_motion_interval;addField('Observed motion',`during ${m[0]}–${m[1]} s · (${formatMeters(m[2])}, ${formatMeters(m[3])}, ${formatMeters(m[4])}) m/s`)}else{addField('Observed motion','No movement sample recorded')};if(e.cell)addField('Hex',`(${e.cell.column}, ${e.cell.row})`);if(e.category==='object'){addField('Equipment status',e.equipment_status||e.present_state);if(e.projectile){addField('Observed flight status',e.projectile.status);if(e.projectile.outcome)addField('Observed projectile outcome',e.projectile.outcome)}addField('Weight','Unavailable from observer evidence')}const editor=document.createElement('div');editor.className='row';const label=document.createElement('label');label.textContent='Display name';const input=document.createElement('input');input.id='entityName';input.maxLength=40;input.value=e.designation_state==='unnamed'?'':e.name;input.placeholder=e.designation_state==='unnamed'?'Unnamed (no explicit designation)':'Clear and apply to reset';label.appendChild(input);const rename=document.createElement('button');rename.id='renameEntity';rename.type='button';rename.textContent='Apply display name';rename.addEventListener('click',async()=>{const sequence=traceUI('rename_entity_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/rename-entity',{handle:e.handle,name:input.value},sequence));$('error').textContent=input.value.trim()?'Display name updated for this observer.':'Observer designation reset to the current observed name.'}catch(error){$('error').textContent=error.message;await refresh()}})});editor.append(label,rename);body.appendChild(editor);if(e.category==='object'){const pickup=document.createElement('button');pickup.id='pickup';pickup.type='button';pickup.textContent='Pick up';pickup.disabled=!e.pickup_available;pickup.title=e.pickup_available?'':e.pickup_unavailable_reason;pickup.addEventListener('click',()=>submitPickup(e.handle));body.appendChild(pickup);const status=document.createElement('p');status.id='pickupStatus';status.textContent=e.pickup_unavailable_reason;body.appendChild(status)}if(e.category==='object'&&e.present_state==='carried'&&(/held in (left|right) hand|readied|held shield/.test(e.equipment_status||''))){const drop=document.createElement('button');drop.id='drop';drop.type='button';drop.textContent='Drop';drop.addEventListener('click',()=>submitDrop(e.handle));body.appendChild(drop);const held=(e.equipment_status||'').match(/held in (left|right) hand/);if(held){const destination=document.createElement('select');destination.id='regripHand';destination.setAttribute('aria-label','Destination hand for Regrip');for(const hand of ['left hand','right hand'])if(hand!==`${held[1]} hand`){const option=document.createElement('option');option.value=hand;option.textContent=hand;destination.appendChild(option)}const regrip=document.createElement('button');regrip.id='regrip';regrip.type='button';regrip.textContent='Regrip';regrip.title='Same-Being hand transfer · 1 second';regrip.addEventListener('click',()=>submitRegrip(e.handle,destination.value));body.append(destination,regrip)}}renderActionSelector(s.action_catalog,`Your Actions using ${e.name}`);renderActionDraftPanel()}
function renderDiscoveryControls(s){for(const sense of ['search','listen']){const button=$(sense);button.disabled=!s[sense+'_available'];button.textContent=s[sense+'_available']?sense[0].toUpperCase()+sense.slice(1)+' (6 s)':sense[0].toUpperCase()+sense.slice(1)+' unavailable';button.title=s[sense+'_reason']||'Native target-free discovery Action.'}}
let arenaAudioContext=null,feedbackMuted=false;const liveFeedbackIds=new Set();let audioConfiguration={};try{feedbackMuted=localStorage.getItem('universe-arena-feedback-muted')==='true'}catch(_){}function replayFeedbackBatch(events,cursor=null){const rows=Array.isArray(events)?events:[],start=cursor===null?0:Math.max(0,rows.findIndex(row=>row.event_id===cursor)+1);const batch=rows.slice(start);return {events:batch,cursor:batch.length?batch[batch.length-1].event_id:cursor}}window.arenaReplayFeedbackBatch=replayFeedbackBatch;window.arenaPresentFeedbackReplayBatch=function(events){const root=$('eventFeedback');root.replaceChildren();for(const event of (Array.isArray(events)?events:[])){const item=document.createElement('p');item.className='native-event-feedback';const targets=(event.targets||[]).map(target=>target.name).filter(Boolean);item.textContent=`Replay · ${event.action} ${event.outcome}${targets.length?` · ${targets.join(', ')}`:''}`;root.appendChild(item);for(const cue of event.cues||[])playObserverCue(cue)}return events.length};async function unlockArenaAudio(){const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)throw Error('This browser does not provide Web Audio (AudioContext).');if(!arenaAudioContext)arenaAudioContext=new Audio();if(arenaAudioContext.state==='closed')throw Error('The audio context is closed; reload the Arena page.');if(arenaAudioContext.state!=='running')await arenaAudioContext.resume();if(arenaAudioContext.state!=='running')throw Error(`Audio context did not start (state: ${arenaAudioContext.state}).`);return arenaAudioContext}const SOUND_CUE_SLOTS=[['player_hit','When Player Being hit'],['arena_hit','When Arena Being hit'],['player_below_zero','When Player Being goes below zero HP'],['arena_below_zero','When Arena Being goes below zero HP']];const DEFAULT_SOUND_ASSETS={player_hit:'/assets/audio/player-hit.wav',arena_hit:'/assets/audio/arena-hit.wav',player_below_zero:'/assets/audio/player-below-zero.wav',arena_below_zero:'/assets/audio/arena-below-zero.wav'};const decodedFeedbackAudio=new Map();function soundStatus(message){const output=$('soundStatus');if(output)output.textContent=message}function wavHeaderIsSupported(buffer){const v=new DataView(buffer),tag=(offset)=>String.fromCharCode(v.getUint8(offset),v.getUint8(offset+1),v.getUint8(offset+2),v.getUint8(offset+3));if(buffer.byteLength<44||tag(0)!=='RIFF'||tag(8)!=='WAVE')throw Error('Choose an uncompressed PCM WAV file.');let offset=12,format=null,channels=null,rate=null,bits=null,hasData=false;while(offset+8<=buffer.byteLength){const name=tag(offset),size=v.getUint32(offset+4,true),body=offset+8;if(size>buffer.byteLength-body)throw Error('The WAV file has a truncated chunk.');if(name==='fmt '&&size>=16){format=v.getUint16(body,true);channels=v.getUint16(body+2,true);rate=v.getUint32(body+4,true);bits=v.getUint16(body+14,true)}if(name==='data'&&size>0)hasData=true;offset=body+size+(size%2)}if(format!==1||channels!==1||![44100,48000].includes(rate)||bits!==16||!hasData)throw Error('WAV must be PCM, mono, 16-bit, 44.1 or 48 kHz, with audio data.')}function renderSoundConfiguration(){for(const [cue,label]of SOUND_CUE_SLOTS){const row=audioConfiguration[cue];const name=$(`soundName-${cue}`);if(name)name.textContent=row?`${row.filename} · ${row.is_default?'recorded default':'custom'}`:'No active Encounter sound configuration.'}}async function playObserverCue(cue,{preview=false}={}){if(feedbackMuted){if(preview)soundStatus('Playback is muted. Unmute audiovisual feedback to preview this sound.');return false}try{const context=await unlockArenaAudio();const row=audioConfiguration[cue];if(!row)throw Error('No saved sound configuration is available for this slot.');const key=`${cue}:${row.sha256}`;let clip=decodedFeedbackAudio.get(key);if(!clip){soundStatus(`${row.filename}: loading and decoding WAV…`);const response=await fetch(`/api/generated/audio/${encodeURIComponent(cue)}`,{cache:'no-store',headers:(typeof lanToken!=='undefined'&&lanToken)?{Authorization:`Bearer ${lanToken}`}:{}});if(!response.ok)throw Error(`Configured WAV request failed (${response.status}).`);const type=(response.headers.get('content-type')||'').split(';')[0].trim().toLowerCase();if(type!=='audio/wav'&&type!=='audio/x-wav')throw Error(`Configured WAV returned unexpected content type ${type||'(missing)'}.`);const bytes=await response.arrayBuffer();if(bytes.byteLength!==row.size)throw Error(`Configured WAV size mismatch (${bytes.byteLength} bytes; expected ${row.size}).`);wavHeaderIsSupported(bytes);clip=await context.decodeAudioData(bytes.slice(0));if(clip.numberOfChannels!==1||![44100,48000].includes(clip.sampleRate))throw Error('Decoded WAV format does not match the supported mono sample rates.');let peak=0;for(let channel=0;channel<clip.numberOfChannels;channel++){const samples=clip.getChannelData(channel);for(let i=0;i<samples.length;i++)peak=Math.max(peak,Math.abs(samples[i]))}if(peak===0)throw Error('The configured WAV decodes to silence.');decodedFeedbackAudio.set(key,clip)}const source=context.createBufferSource(),meter=context.createAnalyser();meter.fftSize=256;source.buffer=clip;source.connect(meter);meter.connect(context.destination);source.start();await new Promise(resolve=>setTimeout(resolve,60));const samples=new Uint8Array(meter.fftSize);meter.getByteTimeDomainData(samples);const signal=samples.some(value=>value!==128);if(!signal)throw Error('No non-silent signal was detected at the connected browser output after playback started.');soundStatus(`${preview?'Preview':'Live feedback'} · ${row.filename}: decoded (${clip.sampleRate} Hz); AudioContext ${context.state}; source started and non-silent signal detected at the connected browser output.`);return true}catch(error){soundStatus(`Audio playback failed${preview?' during Preview':''}: ${error.message||String(error)} Encounter simulation is unaffected.`);return false}}function initializeSoundSettings(){const root=$('soundSlots');if(!root)return;root.replaceChildren();for(const [cue,labelText]of SOUND_CUE_SLOTS){const row=document.createElement('fieldset');row.className='sound-slot';const legend=document.createElement('legend'),controls=document.createElement('div'),fileLabel=document.createElement('label'),file=document.createElement('input'),name=document.createElement('span'),preview=document.createElement('button'),reset=document.createElement('button');legend.textContent=labelText;controls.className='sound-controls';fileLabel.className='sound-file-picker';fileLabel.textContent='Choose file';file.type='file';file.accept='.wav,audio/wav,audio/wave';file.setAttribute('aria-label',labelText+' sound file');fileLabel.appendChild(file);name.id=`soundName-${cue}`;name.className='sound-filename';preview.type=reset.type='button';preview.textContent='Preview';preview.setAttribute('aria-label',`Preview ${labelText}`);reset.textContent='Reset';reset.setAttribute('aria-label',`Reset ${labelText} to recorded default`);file.addEventListener('change',async()=>{const selected=file.files&&file.files[0];if(!selected)return;try{if(selected.size>5*1024*1024)throw Error('Sound file exceeds the 5 MiB limit.');const bytes=await selected.arrayBuffer();wavHeaderIsSupported(bytes);const response=await fetch(`/api/generated/audio/${encodeURIComponent(cue)}`,{method:'POST',headers:{'Content-Type':'audio/wav','X-Arena-Filename':encodeURIComponent(selected.name)},body:bytes});const result=await response.json();if(!response.ok)throw Error(result.error||`HTTP ${response.status}`);const prior=audioConfiguration[cue];audioConfiguration=result.audio_configuration;if(prior)decodedFeedbackAudio.delete(`${cue}:${prior.sha256}`);renderSoundConfiguration();soundStatus(`${labelText}: ${selected.name} validated and saved in this Encounter.`)}catch(error){soundStatus(`${labelText}: ${error.message||String(error)} The previous valid sound is unchanged.`)}finally{file.value=''}});preview.addEventListener('click',async()=>{soundStatus(`${labelText}: starting Preview…`);await playObserverCue(cue,{preview:true})});reset.addEventListener('click',async()=>{try{const response=await fetch(`/api/generated/audio/reset/${encodeURIComponent(cue)}`,{method:'POST'}),result=await response.json();if(!response.ok)throw Error(result.error||`HTTP ${response.status}`);audioConfiguration=result.audio_configuration;renderSoundConfiguration();soundStatus(`${labelText}: recorded default restored and saved.`)}catch(error){soundStatus(`${labelText}: reset failed: ${error.message||String(error)}`)}});controls.append(fileLabel,preview,reset);row.append(legend,name,controls);root.appendChild(row)}}initializeSoundSettings();window.arenaUpdateAudioConfiguration=function(config){const next=config||{};for(const [cue,row]of Object.entries(audioConfiguration))if(!next[cue]||next[cue].sha256!==row.sha256)decodedFeedbackAudio.delete(`${cue}:${row.sha256}`);audioConfiguration=next;renderSoundConfiguration()};function presentNativeFeedback(s,context){const events=context==='progression'&&Array.isArray(s.audiovisual_events_delta)?s.audiovisual_events_delta:(Array.isArray(s.audiovisual_events)?s.audiovisual_events:[]),root=$('eventFeedback');if(feedbackMuted){$('feedbackMute').textContent='Unmute audiovisual feedback';$('feedbackMute').setAttribute('aria-pressed','true')}else{$('feedbackMute').textContent='Mute audiovisual feedback';$('feedbackMute').setAttribute('aria-pressed','false')}const novel=[];for(const event of events){if(context==='progression'&&!liveFeedbackIds.has(event.event_id)){liveFeedbackIds.add(event.event_id);novel.push(event)}}if(context!=='progression'||!novel.length)return;root.replaceChildren();for(const event of novel){const item=document.createElement('p');item.className='native-event-feedback';const targets=(event.targets||[]).map(target=>target.name).filter(Boolean);item.textContent=`${event.action} ${event.outcome}${targets.length?` · ${targets.join(', ')}`:''}`;root.appendChild(item);for(const cue of event.cues||[])playObserverCue(cue)}}function show(s){const suppressPopup=suppressPopupStateRender;suppressPopupStateRender=false;actionTargetProjectionCache.clear();pendingActionTargetPreviews.clear();renderObservationHistory(s);renderDiscoveryControls(s);const active=s.state==='active';$('encounterTitle').textContent=active?s.encounter_name:'No active Encounter';$('clock').textContent=active?'Native Encounter time: '+s.time_seconds+' seconds':'Time: —';$('encounterName').disabled=!active;$('saveEncounterName').disabled=!active;$('advance').disabled=!s.advance_available;$('pauseAction').disabled=!s.pause_available;$('resumeAction').disabled=!s.resume_available;$('pauseAction').title='Pause preserves this Action commitment, remaining duration, and reserved resources; unlike Delay, it does not schedule a separate Action.';$('resumeAction').title='Resume the same paused Action with its remaining duration and resources.';$('rate').disabled=!s.movement_available;$('facingPolicy').disabled=!s.movement_available;if(active){if(document.activeElement!==$('attackDC'))$('attackDC').value=String(s.attack_dc);$('attackDC').disabled=false;$('applyAttackDC').disabled=false;if(s.audio_configuration)window.arenaUpdateAudioConfiguration(s.audio_configuration);if(document.activeElement!==$('encounterName'))$('encounterName').value=s.encounter_name;const p=s.player.position_meters,cell=s.player.cell;$('player').textContent=s.player.name;$('movementStatus').textContent=s.movement_plan?'Destination hex ('+s.movement_plan.destination_cell.column+', '+s.movement_plan.destination_cell.row+') · '+s.movement_plan.rate+' · '+s.movement_plan.facing_policy+' · '+formatMeters(s.movement_plan.remaining_distance_meters)+' m remaining · '+s.movement_outcome:(s.movement_available?'':s.movement_reason);$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent='Spot';$('spot').title=s.spot_reason;const contactAction=[s.touch_action,s.grappling_action].filter(Boolean).reduce((latest,row)=>!latest||(row.end_time||0)>(latest.end_time||0)?row:latest,null);const playerActionMessage=s.paused_action?`${s.paused_action.name} paused with ${s.paused_action.seconds_remaining} seconds remaining.`:contactAction?(contactAction.status==='completed'?contactAction.name+' resolved: '+contactAction.outcome+'.':contactAction.name+' accepted; '+contactAction.seconds_remaining+' seconds remaining.'):s.feint_action?(s.feint_action.status==='completed'?'Feint resolved: '+s.feint_action.outcome+'.':'Native Feint Choice accepted; '+s.feint_action.seconds_remaining+' seconds remaining.'):s.coup_de_grace_action?(s.coup_de_grace_action.status==='completed'?'Coup de grace resolved: '+s.coup_de_grace_action.outcome+'.':'Native Coup de grace accepted; '+s.coup_de_grace_action.seconds_remaining+' seconds remaining.'):s.object_strike_action?(s.object_strike_action.status==='completed'?'Strike an object resolved: '+s.object_strike_action.outcome+'.':'Native Strike an object accepted; '+s.object_strike_action.seconds_remaining+' seconds remaining.'):s.disarm_action?(s.disarm_action.status==='completed'?'Disarm resolved: '+s.disarm_action.outcome+(s.disarm_action.margin===undefined?'':` · margin ${s.disarm_action.margin}, maximum ${s.disarm_action.maximum_landing_hexes} hexes`)+'.':'Native Disarm accepted; '+s.disarm_action.seconds_remaining+' seconds remaining.'):s.melee_action?(s.melee_action.status==='completed'?s.melee_action.name+(s.melee_action.weapon_name?' · '+s.melee_action.weapon_name:'')+' '+(s.melee_action.result_label||s.melee_action.outcome)+(s.melee_action.damage_committed?'; native damage committed':'')+' after '+s.melee_action.duration_seconds+' seconds.':s.melee_action.name+' accepted; '+s.melee_action.seconds_remaining+' seconds remaining.'):s.ready_weapon_action?(s.ready_weapon_action.status==='completed'?s.ready_weapon_action.name+' resolved: '+s.ready_weapon_action.outcome+'.':'Native '+s.ready_weapon_action.name+' Choice accepted; awaiting '+({1:'one',2:'two'}[s.ready_weapon_action.seconds_remaining]||s.ready_weapon_action.seconds_remaining)+' seconds.'):s.ready_preparation_action?(s.ready_preparation_action.status==='completed'?'Ready for '+s.ready_preparation_action.motion+' resolved: '+s.ready_preparation_action.outcome+'.':'Native Ready for '+s.ready_preparation_action.motion+' accepted; '+s.ready_preparation_action.seconds_remaining+' seconds remaining.'):s.pickup_action?(s.pickup_action.status==='completed'?'Pick up resolved: '+s.pickup_action.outcome+'.':'Native Pick up Choice accepted; '+s.pickup_action.seconds_remaining+' seconds remaining.'):s.delay_action?(s.delay_action.status==='completed'?'Delay resolved.':'Native Delay accepted; '+s.delay_action.seconds_remaining+' seconds remaining.'):(s.player_action?(s.player_action.status==='completed'?'Run resolved: '+s.player_action.outcome+'.':'Run Choice accepted; awaiting one native second.'):'Movement activation creates no Action or Choice; choose an Action from the character popup.');const opponentActionMessage=s.opponent_melee_action?(s.opponent_melee_action.status==='completed'?'Opponent '+s.opponent_melee_action.name+' resolved: '+s.opponent_melee_action.outcome+' after '+s.opponent_melee_action.duration_seconds+' seconds.':s.opponent_melee_action.status==='executing'?'Opponent '+s.opponent_melee_action.name+' is underway; '+s.opponent_melee_action.seconds_remaining+' seconds remaining.':'Opponent '+s.opponent_melee_action.name+' was cancelled.'):s.opponent_activity==='approaching'?'Opponent is approaching.':s.opponent_activity==='attack opportunity'?'Opponent has a Thrust opportunity.':'';const defenseMessage=s.defense_action?(s.defense_action.status==='completed'?s.defense_action.name+' resolved: '+s.defense_action.outcome+'.':s.defense_action.name+' '+s.defense_action.status+'; native impact in '+s.defense_action.seconds_remaining+' seconds.'):'',opponentDefenseMessage=s.opponent_defense_action?(s.opponent_defense_action.status==='completed'?'Opponent '+s.opponent_defense_action.name+' resolved: '+s.opponent_defense_action.outcome+'.':'Opponent '+s.opponent_defense_action.name+' '+s.opponent_defense_action.status+'; impact in '+s.opponent_defense_action.seconds_remaining+' seconds.'):'';const spotActionMessage=s.spot_action?(s.spot_action.status==='available'?'':s.spot_action.status==='completed'?'Spot resolved: '+s.spot_action.outcome+'.':s.spot_action.status==='executing'?'Native Spot is underway; '+s.spot_action.seconds_remaining+' seconds remain.':'Native Spot was cancelled.'):'';const discoveryActionMessage=Object.values(s.discovery_actions||{}).filter(a=>a.name!=='Spot'&&a.status!=='available').map(a=>a.status==='completed'?a.name+' resolved: '+a.outcome+'.':a.name+' underway; '+a.seconds_remaining+' seconds remain.').join(' ');const programMessage=(s.action_programs||[]).map(p=>`${p.status} ordered program · `+p.components.map(c=>`${c.order}. ${c.name}${c.target_name?` → ${c.target_name}`:''} [${c.start_seconds}–${c.end_seconds}s; ${c.seconds_remaining}s left; priority ${c.priority_penalty??'—'}; atk ${c.resources.attack}/def ${c.resources.defense}/timing ${c.resources.timing}/damage ${c.resources.extra_damage}]`).join('; ')).join(' · ');$('actionResult').textContent=[playerActionMessage,spotActionMessage,discoveryActionMessage,programMessage,defenseMessage,opponentActionMessage,opponentDefenseMessage].filter(Boolean).join(' · ');}else{$('player').textContent='';$('movementStatus').textContent='';$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent='Spot';$('spot').title=s.spot_reason;$('actionResult').textContent='Generate an Encounter to begin.';$('encounterName').value='';$('playerName').value='';}draw(s);if(active){$('attackDC').disabled=false;$('applyAttackDC').disabled=false;if(s.audio_configuration)window.arenaUpdateAudioConfiguration(s.audio_configuration)}if(popupKind&&!suppressPopup){if(popupKind==='entity'&&!s.selected_entity){closeEntityPopup();return}renderPopup(s)}}
function show(s){const suppressPopup=suppressPopupStateRender;suppressPopupStateRender=false;actionTargetProjectionCache.clear();pendingActionTargetPreviews.clear();renderObserverStreams(s);renderArenaInventory(s);renderDiscoveryControls(s);$('cheatMode').checked=!!s.cheat_mode;$('diagnosticDetails').hidden=!s.cheat_mode;$('diagnosticView').textContent=s.cheat_mode?JSON.stringify(s.diagnostic||{},null,2):'';const active=s.state==='active';$('clock').textContent=active?'Native Encounter time: '+s.time_seconds+' seconds':'Time: —';$('encounterName').disabled=!active;$('saveEncounterName').disabled=!active;$('advance').disabled=!s.advance_available;$('pauseAction').disabled=!s.pause_available;$('resumeAction').disabled=!s.resume_available;$('rate').disabled=!s.movement_available;$('facingPolicy').disabled=!s.movement_available;if(active){if(document.activeElement!==$('encounterName'))$('encounterName').value=s.encounter_name;const p=s.player.position_meters,cell=s.player.cell;$('player').textContent=s.player.name;$('movementStatus').textContent=s.movement_plan?'Destination hex ('+s.movement_plan.destination_cell.column+', '+s.movement_plan.destination_cell.row+') · '+s.movement_plan.rate+' · '+s.movement_plan.facing_policy+' · '+formatMeters(s.movement_plan.remaining_distance_meters)+' m remaining · '+s.movement_outcome:(s.movement_available?'':s.movement_reason);$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent='Spot';$('spot').title=s.spot_reason;const contactAction=[s.touch_action,s.grappling_action].filter(Boolean).reduce((latest,row)=>!latest||(row.end_time||0)>(latest.end_time||0)?row:latest,null);const playerActionMessage=s.paused_action?`${s.paused_action.name} paused with ${s.paused_action.seconds_remaining} seconds remaining.`:contactAction?(contactAction.status==='completed'?contactAction.name+' resolved: '+contactAction.outcome+'.':contactAction.name+' accepted; '+contactAction.seconds_remaining+' seconds remaining.'):s.feint_action?(s.feint_action.status==='completed'?'Feint resolved: '+s.feint_action.outcome+'.':'Native Feint Choice accepted; '+s.feint_action.seconds_remaining+' seconds remaining.'):s.coup_de_grace_action?(s.coup_de_grace_action.status==='completed'?'Coup de grace resolved: '+s.coup_de_grace_action.outcome+'.':'Native Coup de grace accepted; '+s.coup_de_grace_action.seconds_remaining+' seconds remaining.'):s.object_strike_action?(s.object_strike_action.status==='completed'?'Strike an object resolved: '+s.object_strike_action.outcome+'.':'Native Strike an object accepted; '+s.object_strike_action.seconds_remaining+' seconds remaining.'):s.disarm_action?(s.disarm_action.status==='completed'?'Disarm resolved: '+s.disarm_action.outcome+(s.disarm_action.margin===undefined?'':` · margin ${s.disarm_action.margin}, maximum ${s.disarm_action.maximum_landing_hexes} hexes`)+'.':'Native Disarm accepted; '+s.disarm_action.seconds_remaining+' seconds remaining.'):s.melee_action?(s.melee_action.status==='completed'?s.melee_action.name+(s.melee_action.weapon_name?' · '+s.melee_action.weapon_name:'')+' '+(s.melee_action.result_label||s.melee_action.outcome)+(s.melee_action.damage_committed?'; native damage committed':'')+' after '+s.melee_action.duration_seconds+' seconds.':s.melee_action.name+' accepted; '+s.melee_action.seconds_remaining+' seconds remaining.'):s.ready_weapon_action?(s.ready_weapon_action.status==='completed'?s.ready_weapon_action.name+' resolved: '+s.ready_weapon_action.outcome+'.':'Native '+s.ready_weapon_action.name+' Choice accepted; awaiting '+({1:'one',2:'two'}[s.ready_weapon_action.seconds_remaining]||s.ready_weapon_action.seconds_remaining)+' seconds.'):s.ready_preparation_action?(s.ready_preparation_action.status==='completed'?'Ready for '+s.ready_preparation_action.motion+' resolved: '+s.ready_preparation_action.outcome+'.':'Native Ready for '+s.ready_preparation_action.motion+' accepted; '+s.ready_preparation_action.seconds_remaining+' seconds remaining.'):s.pickup_action?(s.pickup_action.status==='completed'?'Pick up resolved: '+s.pickup_action.outcome+'.':'Native Pick up Choice accepted; '+s.pickup_action.seconds_remaining+' seconds remaining.'):s.delay_action?(s.delay_action.status==='completed'?'Delay resolved.':'Native Delay accepted; '+s.delay_action.seconds_remaining+' seconds remaining.'):(s.player_action?(s.player_action.status==='completed'?'Run resolved: '+s.player_action.outcome+'.':'Run Choice accepted; awaiting one native second.'):'Movement activation creates no Action or Choice; choose an Action from the character popup.');const opponentActionMessage=s.opponent_melee_action?(s.opponent_melee_action.status==='completed'?'Opponent '+s.opponent_melee_action.name+' resolved: '+s.opponent_melee_action.outcome+' after '+s.opponent_melee_action.duration_seconds+' seconds.':s.opponent_melee_action.status==='executing'?'Opponent '+s.opponent_melee_action.name+' is underway; '+s.opponent_melee_action.seconds_remaining+' seconds remaining.':'Opponent '+s.opponent_melee_action.name+' was cancelled.'):s.opponent_activity==='approaching'?'Opponent is approaching.':s.opponent_activity==='attack opportunity'?'Opponent has a Thrust opportunity.':'';const defenseMessage=s.defense_action?(s.defense_action.status==='completed'?s.defense_action.name+' resolved: '+s.defense_action.outcome+'.':s.defense_action.name+' '+s.defense_action.status+'; native impact in '+s.defense_action.seconds_remaining+' seconds.'):'',opponentDefenseMessage=s.opponent_defense_action?(s.opponent_defense_action.status==='completed'?'Opponent '+s.opponent_defense_action.name+' resolved: '+s.opponent_defense_action.outcome+'.':'Opponent '+s.opponent_defense_action.name+' '+s.opponent_defense_action.status+'; impact in '+s.opponent_defense_action.seconds_remaining+' seconds.'):'';const spotActionMessage=s.spot_action?(s.spot_action.status==='available'?'':s.spot_action.status==='completed'?'Spot resolved: '+s.spot_action.outcome+'.':s.spot_action.status==='executing'?'Native Spot is underway; '+s.spot_action.seconds_remaining+' seconds remain.':'Native Spot was cancelled.'):'';const discoveryActionMessage=Object.values(s.discovery_actions||{}).filter(a=>a.name!=='Spot'&&a.status!=='available').map(a=>a.status==='completed'?a.name+' resolved: '+a.outcome+'.':a.name+' underway; '+a.seconds_remaining+' seconds remain.').join(' ');const programMessage=(s.action_programs||[]).map(p=>`${p.status} ordered program · `+p.components.map(c=>`${c.order}. ${c.name}${c.target_name?` → ${c.target_name}`:''} [${c.start_seconds}–${c.end_seconds}s; ${c.seconds_remaining}s left; priority ${c.priority_penalty??'—'}; atk ${c.resources.attack}/def ${c.resources.defense}/timing ${c.resources.timing}/damage ${c.resources.extra_damage}]`).join('; ')).join(' · ');$('actionResult').textContent=[playerActionMessage,spotActionMessage,discoveryActionMessage,programMessage,defenseMessage,opponentActionMessage,opponentDefenseMessage].filter(Boolean).join(' · ');}else{$('player').textContent='';$('movementStatus').textContent='';$('spotReason').textContent=s.spot_reason;$('spot').disabled=!s.spot_available;$('spot').textContent='Spot';$('spot').title=s.spot_reason;$('actionResult').textContent='Generate an Encounter to begin.';$('encounterName').value='';}draw(s);if(popupKind&&!suppressPopup){if(popupKind==='entity'&&!s.selected_entity){closeEntityPopup();return}renderPopup(s)}}
// The catalog is deliberately separate from the parameter editor.
let configuredActionId=null;
let movePreferences={mode:'fixed',rate:'walk',policy:'turn',cell:null,target:''};
const actionDialogDefaults=new Map();
function renderPersistentActionDraft(){}
function renderPersistentActions(s){
 const edit=$('editPendingActionSet');
 const hasPendingSet=!!s?.action_catalog?.replacement_available||!!s?.lan?.own_proposed;
 if(edit)edit.hidden=!hasPendingSet||!actionProgramEditorBase(s)?.components?.length;
 const section=$('persistentActionsSection'),root=$('persistentActionContent');if(!section||!root)return;
 const available=s?.state==='active'&&s?.action_catalog&&s?.character;
 persistentActionsActive=!!available;section.hidden=!available;root.replaceChildren();if(!available)return;
 const entries=s.action_catalog.entries||[];
 $('persistentActionsSummary').textContent='Actions ('+entries.length+')';
 const active=new Set((s.action_programs||[]).flatMap(p=>p.components||[]).filter(c=>['accepted','committed','executing'].includes(c.status)).map(c=>c.canonical_action_id));
 const pending=new Set((s.lan?.own_pending_actions||[]).map(a=>a.action_id));
 if(s.movement_plan)active.add('move');
 const ordered=entries.map((entry,index)=>({entry,index,group:ACTION_PRESENTATION_BY_ID.get(entry.action_id)||{title:entry.group,rank:10000+index}})).sort((a,b)=>a.group.rank-b.group.rank||a.index-b.index);
 let group=null;
 for(const {entry,group:meta} of ordered){
  if(group?.dataset.category!==meta.title){
   group=document.createElement('details');group.className='action-category';group.dataset.category=meta.title;
   const key=ACTION_CATEGORY_STORAGE_PREFIX+meta.title;let saved=null;try{saved=sessionStorage.getItem(key)}catch(_){}
   group.open=saved===null||saved==='true';const current=group;group.addEventListener('toggle',()=>{try{sessionStorage.setItem(key,String(current.open))}catch(_){}});
   const heading=document.createElement('summary');heading.textContent=meta.title;group.appendChild(heading);root.appendChild(group);
  }
  const wrap=document.createElement('span');wrap.className='catalog-action';
  const button=document.createElement('button');button.type='button';button.textContent=canonicalActionLabel(entry.name);button.dataset.actionId=entry.action_id;
  const committed=active.has(entry.action_id),privatePending=pending.has(entry.action_id);
  button.className=committed||privatePending?'active-action':entry.status==='available'?'available-action':'unavailable-action';
  button.setAttribute('aria-pressed',String(committed||privatePending));
  button.disabled=entry.status!=='available';
  if(button.disabled){wrap.tabIndex=0;wrap.dataset.reason=entry.reason||'Unavailable from the current native projection.';wrap.setAttribute('aria-label',canonicalActionLabel(entry.name)+': '+wrap.dataset.reason);wrap.setAttribute('aria-description',wrap.dataset.reason);}
  else button.addEventListener('click',()=>openActionConfiguration(entry.action_id));
  wrap.appendChild(button);group.appendChild(wrap);
 }
}
let persistentObjectSelection=null,inspectionOwnSelected=false;function inspectOwnBeing(){inspectionOwnSelected=true;if(!currentView?.character||!currentView?.player)return;persistentObjectSelection={entity:{handle:currentView.player.handle,category:'being',name:currentView.player.name,type:currentView.character.identity?.native_type||'Being'},being:currentView.character,own:true};renderObjectInformation(currentView);$('objectInformationSection').open=true;$('objectInformationSection').scrollIntoView({block:'nearest'})}
function renderObjectInformation(s){const section=$('objectInformationSection'),root=$('objectInformationContent');if(!section||!root)return;if(s?.selected_entity&&!inspectionOwnSelected){persistentObjectSelection={entity:s.selected_entity,being:s.selected_being||null,own:s.selected_entity.handle===s.player?.handle}}else if(persistentObjectSelection?.own&&s?.player?.handle===persistentObjectSelection.entity.handle){persistentObjectSelection={...persistentObjectSelection,entity:{...persistentObjectSelection.entity,name:s.player.name},being:s.character}}else if(s?.state!=='active')persistentObjectSelection=null;const selected=persistentObjectSelection,entity=selected?.entity;if(!entity){root.replaceChildren();const empty=document.createElement('p');empty.textContent='Select a currently observable Being or Object on the map to inspect it.';root.appendChild(empty);return}root.replaceChildren();if(entity.category==='being'&&selected.being){const own=selected.own===true;const heading=document.createElement('h3');heading.textContent=entity.name||selected.being.identity?.display_name||'Being';root.appendChild(heading);renderCharacterSheet(selected.being,null,null,false,s.entities||[],null,root,own);return}const addField=(label,value)=>{const p=document.createElement('p');p.className='sheet-field';p.textContent=label+': '+value;root.appendChild(p)};const heading=document.createElement('h3');heading.textContent=conciseEntityLabel(entity).split(' · ')[0];root.appendChild(heading);addField('Entity','Object');addField('Type',entity.type||'Unknown');addField('State',entity.present_state||'Unknown from observer evidence');if(entity.position_meters&&entity.currently_observable)addField('Position','('+formatMeters(entity.position_meters.x)+', '+formatMeters(entity.position_meters.y)+', '+formatMeters(entity.position_meters.z)+') m');if(entity.cell)addField('Hex','('+entity.cell.column+', '+entity.cell.row+')');if(entity.observed_motion_interval){const m=entity.observed_motion_interval;addField('Observed motion','during '+m[0]+'–'+m[1]+' s · ('+formatMeters(m[2])+', '+formatMeters(m[3])+', '+formatMeters(m[4])+') m/s')}else addField('Observed motion','No movement sample recorded');addField('Equipment status',entity.equipment_status||entity.present_state||'Unknown from observer evidence');if(entity.projectile){addField('Observed flight status',entity.projectile.status);if(entity.projectile.outcome)addField('Observed projectile outcome',entity.projectile.outcome)}addField('Weight','Unavailable from observer evidence');}
function renderActionConfiguration(){
 const content=$('actionConfigurationContent'),entry=currentView?.action_catalog?.entries?.find(a=>a.action_id===configuredActionId);
 if(!entry||!activePopupActionDraft){content.replaceChildren();$('actionConfigurationChoose').disabled=true;return}
 const detached=document.createElement('div');
 renderActionSelector({entries:[entry],controls:[]},null,detached,false,false);
 const row=detached.querySelector('.action-row');content.replaceChildren();
 if(!row){$('actionConfigurationChoose').disabled=true;return}
 const button=row.querySelector('button');button.hidden=true;button.classList.add('action-config-submit');
 content.appendChild(row);bindPopupDraftControls();
 $('actionConfigurationChoose').disabled=button.disabled;
}
let pendingChoiceSignature=null;
function syncPendingChoice(view,initialize=false){
 const nativePending=!!view?.action_catalog?.replacement_available;
 const privateActions=view?.lan?.own_pending_actions||[],privatePending=privateActions.length>0;
 const movement=privateActions.length===1&&privateActions[0].action_id==='move'?privateActions[0].movement:null;
 const automatic=!nativePending&&!!movement&&['fixed','follow'].includes(movement.mode);
 const required=!automatic&&(nativePending||privatePending);
 const signature=JSON.stringify([nativePending,privateActions.map(a=>[a.action_id,a.movement?.mode||null])]);
 const choice=$('actionPendingChoice');
 if(initialize||signature!==pendingChoiceSignature){
  choice.value=(automatic||required)?'replace':'';pendingChoiceSignature=signature;
 }
 if(automatic)choice.value='replace';
 const options=Array.from(choice.options||[]);
 if(options.length&&required){
  const selected=options.find(option=>option.value===choice.value);
  if(!selected||selected.disabled){const replacement=options.find(option=>option.value==='replace'&&!option.disabled);if(replacement)choice.value='replace'}
 }
 $('actionPendingChoiceWrap').hidden=!required||!!multiActionReview;
 if(movement&&['fixed','follow'].includes(movement.mode)&&movement.rate){
  movePreferences={mode:movement.mode,rate:movement.rate,policy:movement.facing_policy,
   cell:movement.cell||movePreferences.cell,target:movement.target_handle||''};
 }
 return {nativePending,privatePending,automatic,required,choice:choice.value};
}
function pendingPreferenceKey(id,view){return [view?.lan?.role||'single',view?.player?.handle||'player',id].join('|')}
$('actionPendingChoice').addEventListener('change',()=>{
 if(!configuredActionId)return;
 const option=$('actionPendingChoice').selectedOptions?.[0];
 if(!option||option.disabled||!option.value)return;
 const key=pendingPreferenceKey(configuredActionId,currentView),prior=actionDialogDefaults.get(key)||{};
 actionDialogDefaults.set(key,{...prior,replacementChoice:option.value});
});
let multiActionReview=null;
function actionProgramEditorBase(view){
 const ownProposal=view?.lan?.own_proposed?view.lan.own_last_action_proposal:null;
 if(ownProposal){if(ownProposal.path==='/api/generated/action-program')return {components:ownProposal.payload?.components||[]};const component=draftProgramComponent({path:ownProposal.path,body:ownProposal.payload});return component?{components:[component]}:null}
 if(view?.action_program_editor_base)return view.action_program_editor_base;
 const repeat=view?.repeat_action_configuration;if(!repeat)return null;
 if(repeat.path==='/api/generated/action-program')return {components:repeat.payload?.components||[]};
 const component=draftProgramComponent({path:repeat.path,body:repeat.payload});return component?{components:[component]}:null;
}
function renderMultiActionClear(root){
 root.replaceChildren();root.hidden=false;const title=document.createElement('h3');title.textContent='No Action members remain';root.appendChild(title);
 const note=document.createElement('p');note.textContent='Cancel this editor to keep the accepted set. To clear the pending native set, use its explicit cancellation.';root.appendChild(note);
 const lanOwnProposal=!!currentView?.lan?.own_proposed;
 const nativeMulti=(currentView?.action_programs||[]).some(program=>['accepted','executing'].includes(program.status)&&(program.components||[]).length>1);
 const clear=document.createElement('button');clear.type='button';clear.textContent=lanOwnProposal?'Withdraw private Action set':'Cancel pending Action set';clear.disabled=!lanOwnProposal&&!nativeMulti&&!currentView?.action_catalog?.replacement_available;
 clear.addEventListener('click',async()=>{clear.disabled=true;try{let state;if(currentView?.lan?.enabled&&lanOwnProposal){state=await lanJson('/api/lan/proposals/withdraw',multiActionReview.version)}else state=await nativeReq('/api/generated/multiple-actions/abort',{clear_set:true},traceUI('multiple_action_set_cleared'));show(state);multiActionReview=null;root.replaceChildren();root.hidden=true;$('actionConfigurationDialog').close();$('error').textContent=state.lan?.enabled?(lanOwnProposal?'Private Action proposal withdrawn.':'Cancellation staged privately. Mutual Ready clears the set without advancing.'):'Pending Action set cancelled.'}catch(error){$('actionConfigurationStatus').textContent=`The accepted set was preserved. ${error.message}`;clear.disabled=false}});root.appendChild(clear);
}
function renderMultiActionReview(components){
 const lan=currentView.lan,pending=syncPendingChoice(currentView);
 multiActionReview={components:structuredClone(components),replaceNative:pending.nativePending,
  replacePrivate:pending.privatePending,
  version:lan?.enabled?{generation:lan.generation,boundary:lan.boundary,revision:lan.revision}:null};
 const root=$('actionMultiEditor');root.replaceChildren();root.hidden=false;
 $('actionConfigurationContent').hidden=true;$('moveConfiguration').hidden=true;
 $('actionPendingChoiceWrap').hidden=true;
 $('actionConfigurationChoose').disabled=false;$('actionConfigurationChoose').textContent='Commit complete set';
 renderActionProgramComposer(currentView.action_catalog,root,multiActionReview);
}
$('editPendingActionSet').addEventListener('click',editAcceptedActionSet);
function editAcceptedActionSet(){
 const base=actionProgramEditorBase(currentView),dialog=$('actionConfigurationDialog');
 if(dialog.open||!base?.components?.length)return;
 ensurePopupActionDraft(currentView);
 $('actionConfigurationTitle').textContent='Edit pending Action set';
 $('actionConfigurationStatus').textContent='';
 renderMultiActionReview(base.components);dialog.showModal();$('actionConfigurationCancel').focus();
}
async function commitMultiActionReview(draft){
 const review=multiActionReview;if(!review||draft.committing||!review.components.length)return false;
 const components=review.components.map(component=>{
  const item={...component};if(item.priority_penalty==null)delete item.priority_penalty;
  return item;
 });
 const payload=cleanNativeActionProgramPayload({components,replace_pending:review.replaceNative,
  ...(review.version?{lan_version:review.version}:{})});
 $('actionConfigurationChoose').disabled=true;draft.committing=true;updatePopupCommitControls();
 try{
  const state=await nativeReq('/api/generated/action-program',payload,traceUI('multiple_action_complete_set_committed'),review.replacePrivate);
  show(state);$('error').textContent=state.lan?.enabled?'Complete Action set proposed privately. Use Ready to resolve it.':'Complete Action set accepted. Encounter time is unchanged.';
  $('actionConfigurationDialog').close();return true;
 }catch(error){
  $('actionConfigurationStatus').textContent='Complete set refused. The previous accepted set is unchanged. '+error.message;
  return false;
 }finally{draft.committing=false;$('actionConfigurationChoose').disabled=false;updatePopupCommitControls()}
}
function openActionConfiguration(id){
 const dialog=$('actionConfigurationDialog');if(dialog.open)return;
 const entry=currentView?.action_catalog?.entries?.find(a=>a.action_id===id);if(!entry||entry.status!=='available')return;
 configuredActionId=id;ensurePopupActionDraft(currentView);
 $('actionConfigurationChoose').disabled=false;
 const draft=activePopupActionDraft,preferenceKey=pendingPreferenceKey(id,currentView),prior=actionDialogDefaults.get(preferenceKey);
 draft.requests=[];draft.targets=prior?{...prior.targets}:{};draft.parameters=prior?{...prior.parameters}:{};draft.replacePending=false;draft.replacePrivate=false;draft.openingCaptured=false;
 $('actionConfigurationTitle').textContent='Configure '+canonicalActionLabel(entry.name);$('actionConfigurationStatus').textContent='';
 const pendingState=syncPendingChoice(currentView,true);
 const choice=$('actionPendingChoice');
 const remembered=prior?.replacementChoice;
 if(pendingState.required&&!pendingState.automatic&&remembered
   &&[...choice.options].some(option=>option.value===remembered&&!option.disabled))choice.value=remembered;
 const qualified=Number(currentView.action_catalog.program_resources?.multi_action_skill)>0;
 const privatePending=!!currentView.lan?.own_pending_actions?.length;
 const base=actionProgramEditorBase(currentView);
 const canAdd=qualified&&!!base&&Array.isArray(base.components)&&base.components.length>0&&base.components.length<4;
 choice.querySelector('option[value="multi"]').disabled=!canAdd;
 choice.querySelector('option[value="multi"]').textContent=canAdd?'Add to Multiple Action':privatePending?'Multi-action addition is unavailable while a private proposal is pending':!qualified?'Multi-action requires acquired skill':'No editable native Action program is available';
 $('moveConfiguration').hidden=id!=='move';$('actionConfigurationContent').hidden=id==='move';
 $('actionConfigurationChoose').textContent=id==='move'?'Commit movement':'Commit Action';
 if(id==='move'){
  updateDestinationSelectors(currentView,true);
  const privateMove=currentView.lan?.own_pending_actions?.some(a=>a.action_id==='move');
  const plan=privateMove?null:currentView.movement_plan,cell=(privateMove?movePreferences.cell:plan?.destination_cell)||movePreferences.cell||currentView.player.cell;
  $('destinationColumn').value=String(cell.column);$('destinationColumn').onchange();
  $('destinationRow').value=String(cell.row);
  $('rate').value=privateMove?movePreferences.rate:(plan?.rate||movePreferences.rate);
  $('facingPolicy').value=privateMove?movePreferences.policy:(plan?.facing_policy||movePreferences.policy);
  $('moveMode').value=plan?.target_handle?'follow':movePreferences.mode;
  const targetHandle=plan?.target_handle||movePreferences.target||'';
  if(targetHandle&&![...$('followTarget').options].some(option=>option.value===targetHandle)){
   const unavailable=document.createElement('option');unavailable.value=targetHandle;
   unavailable.textContent='Previously selected target is no longer perceived';
   unavailable.disabled=true;$('followTarget').appendChild(unavailable);
  }
  $('followTarget').value=targetHandle;
  if($('moveMode').value==='follow')syncFollowCoordinates();updateMoveMode();updateMovementStatus();
 }else renderActionConfiguration();
 dialog.showModal();$('actionConfigurationCancel').focus();
}
$('actionConfigurationCancel').addEventListener('click',()=>{$('actionConfigurationDialog').close()});
$('actionConfigurationChoose').addEventListener('click',async()=>{
 if(configuredActionId==='move'){
  const mode=$('moveMode').value,rate=$('rate').value,facing_policy=$('facingPolicy').value;
  const cell={column:Number($('destinationColumn').value),row:Number($('destinationRow').value)},target=$('followTarget').value;
  if(mode==='follow'&&!target){$('actionConfigurationStatus').textContent='Choose a perceived target.';return}
  const pending=syncPendingChoice(currentView),choice=pending.choice;
  if(pending.required&&choice!=='replace'){$('actionConfigurationStatus').textContent='Choose replacement before committing.';return}
  const path=mode==='stop'?'/api/generated/stop':mode==='follow'?'/api/generated/follow':'/api/generated/destination';
  const payload=mode==='stop'?{}:mode==='follow'?{handle:target,rate,facing_policy}:{...cell,rate,facing_policy};
  $('actionConfigurationChoose').disabled=true;
  try{
   const state=await serializeMutation(()=>nativeReq(path,payload,traceUI('move_committed'),pending.privatePending&&choice==='replace'));
   movePreferences={mode,rate,policy:facing_policy,cell,target};show(state);
   $('actionConfigurationDialog').close();
   $('error').textContent=state.lan?.enabled?'Movement proposed privately for Ready.':'Movement plan accepted.';
  }catch(error){$('actionConfigurationStatus').textContent=error.message}
  finally{$('actionConfigurationChoose').disabled=false}
  return;
 }
 if(multiActionReview){await commitMultiActionReview(activePopupActionDraft);return}
 const button=$('actionConfigurationContent').querySelector('.action-config-submit'),draft=activePopupActionDraft;
 if(!button||button.disabled||!draft){$('actionConfigurationStatus').textContent='The configuration is not ready. Review the selection or reopen the dialog.';return}
 if(draft.committing){$('actionConfigurationStatus').textContent='A commitment is already in progress.';return}
 const pending=syncPendingChoice(currentView);
 draft.replacePending=false;draft.replacePrivate=false;
 if(pending.required||pending.automatic){const choice=pending.choice;if(choice!=='replace'&&choice!=='multi'){$('actionConfigurationStatus').textContent='Choose replacement or native Multi-action before committing.';return}
  if(choice==='multi'&&Number(currentView?.action_catalog?.program_resources?.multi_action_skill)<=0){$('actionConfigurationStatus').textContent='Native Multi-action skill is required.';return}
  draft.replacePending=choice==='replace'&&pending.nativePending;
  draft.replacePrivate=choice==='replace'&&pending.privatePending;
 }
 const defaults={targets:{...draft.targets},parameters:{...draft.parameters}},id=configuredActionId;
 // A refused configuration remains editable. Replace its previous staged
 // submission on retry so the same selection is not sent twice.
 if(draft.configurationSubmissionFailed){draft.requests=[];draft.configurationSubmissionFailed=false}
 $('actionConfigurationChoose').disabled=true;
 try{
  button.click();await mutationQueue;
  if(!draft.requests.length){$('actionConfigurationStatus').textContent='No Action was staged. Review the configuration and try again.';return}
  if(pending.choice==='multi'){
   const base=actionProgramEditorBase(currentView),added=draftProgramComponent(draft.requests.at(-1));
   if(!added||!base||!Array.isArray(base.components)){$('actionConfigurationStatus').textContent='The complete prior program cannot be reconstructed; no change was submitted.';return}
   if(base.components.length>=4){$('actionConfigurationStatus').textContent='The native complete program already contains four members.';return}
   renderMultiActionReview([...base.components,added]);
   $('actionConfigurationStatus').textContent='Review the full proposed set, remove a member if needed, and enter each native priority before committing.';
   $('actionConfigurationChoose').textContent='Commit complete set';return
  }
  $('error').textContent='';
  const accepted=await commitActionDraft();
  if(accepted===true){const preferenceKey=pendingPreferenceKey(configuredActionId,currentView);actionDialogDefaults.set(preferenceKey,{...defaults,replacementChoice:$('actionPendingChoice').value});$('actionConfigurationDialog').close()}
  else {draft.configurationSubmissionFailed=true;$('actionConfigurationStatus').textContent=$('error').textContent||'Commit was not accepted. Review the configuration and try again.'}
 }catch(error){draft.configurationSubmissionFailed=true;$('actionConfigurationStatus').textContent=`Commit could not be completed. ${error.message||'Review the configuration and try again.'}`}
 finally{$('actionConfigurationChoose').disabled=button.disabled}
});
$('actionConfigurationDialog').addEventListener('close',()=>{
 if($('actionConfigurationDialog').open)return;
 configuredActionId=null;activePopupActionDraft=null;multiActionReview=null;$('actionMultiEditor').replaceChildren();$('actionMultiEditor').hidden=true;$('actionConfigurationContent').replaceChildren();
 $('persistentActionsSection')?.querySelector('summary')?.focus();flushDeferredLanState();
});
const showWithPersistent=show;show=function(s,...args){const result=showWithPersistent(s,...args);if($('actionConfigurationDialog').open)syncPendingChoice(s);renderPersistentActions(s);renderObjectInformation(s);return result};
const showBase=show;const renderState=s=>{$('startEncounter').hidden=!s.run_available;showBase(s)};let viewRevision=0,refreshGeneration=0,mutationQueue=Promise.resolve(),pendingOptionUpdates=0,planUpdateFailure=null;
function updateDestinationSelectors(s,force=false){if(!s||s.state!=='active'||(!force&&configuredActionId==='move'))return;const column=$('destinationColumn'),row=$('destinationRow'),target=$('followTarget');if(!column||!row||!target)return;const ranges=s.map.column_row_ranges||Array.from({length:s.map.width_cells},(_,col)=>[col,[[0,s.map.height_cells-1]]]);const rowsFor=col=>{const entry=ranges.find(([value])=>value===Number(col));return entry?entry[1].flatMap(([first,last])=>Array.from({length:last-first+1},(_,index)=>first+index)):[]};const selectedColumn=column.value;column.replaceChildren();for(const [value]of ranges){const option=document.createElement('option');option.value=String(value);option.textContent=String(value);column.appendChild(option)}column.value=rowsFor(selectedColumn).length?selectedColumn:String(s.player.cell?.column??ranges[0]?.[0]??'');const syncRows=()=>{const previous=row.value,valid=rowsFor(column.value);row.replaceChildren();for(const value of valid){const option=document.createElement('option');option.value=String(value);option.textContent=String(value);row.appendChild(option)}const preferred=previous&&valid.includes(Number(previous))?previous:(Number(column.value)===s.player.cell?.column&&valid.includes(s.player.cell?.row)?String(s.player.cell.row):String(valid[0]??''));row.value=preferred};column.onchange=syncRows;syncRows();target.replaceChildren();const blank=document.createElement('option');blank.value='';blank.textContent='Choose a currently perceived Being or Object';target.appendChild(blank);for(const entity of (s.entities||[]).filter(e=>e.currently_observable&&e.position_meters&&['being','object'].includes(e.category)&&e.handle!==s.player.handle)){const option=document.createElement('option');option.value=entity.handle;option.textContent=`${entity.name}${entity.cell?' · hex ('+entity.cell.column+', '+entity.cell.row+')':''}`;target.appendChild(option)}if(s.movement_plan?.target_handle)target.value=s.movement_plan.target_handle;for(const id of ['destinationColumn','destinationRow','followTarget'])$(id).disabled=!s.movement_available;}
function updateMovementStatus(note=''){if(!currentView||currentView.state!=='active')return;const plan=currentView.movement_plan,selectedRate=$('rate').value,selectedPolicy=$('facingPolicy').value;if(plan){const selected=`selected ${selectedRate}/${selectedPolicy}`,accepted=`server accepted ${plan.rate}/${plan.facing_policy}`;const differs=selectedRate!==plan.rate||selectedPolicy!==plan.facing_policy;const target=plan.target_name||'perceived target';$('movementStatus').textContent=`${plan.target_handle?'Following '+target:'Fixed location ('+plan.destination_cell.column+', '+plan.destination_cell.row+')'} · ${accepted} · ${formatMeters(plan.remaining_distance_meters)} m remaining · ${selected}${differs?' (not yet accepted)':''}${pendingOptionUpdates?' · update pending':''}${note?' · '+note:''}${currentView.movement_outcome==='blocked_occupied_hex'?' · stopped before an occupied Being hex; destination retained':''}${currentView.movement_outcome==='tracking_lost'?' · tracking lost; using last-known position':''}${currentView.movement_outcome==='within_reach'?' · within reach; waiting for target movement':''}`;}else if(currentView.movement_outcome==='blocked_occupied_hex')$('movementStatus').textContent='Stopped before an occupied Being hex. The destination is retained; other Actions and Encounter time continue.';else if(currentView.movement_outcome==='already_at_destination')$('movementStatus').textContent='Already at that hex center. Choose a different destination.';else if(currentView.movement_outcome==='stopped')$('movementStatus').textContent='Movement stopped at the committed position. Choose a destination to continue.';else if(currentView.movement_outcome==='arrived')$('movementStatus').textContent='Destination reached at the committed native position.';else $('movementStatus').textContent='';}
const hideControlLabel=(id,hidden)=>{const element=$(id);element.hidden=hidden;if(element.parentElement)element.parentElement.hidden=hidden};
function appendFeedbackTargets(root,event){for(const target of event.targets||[]){if(!target.name)continue;const label=document.createElement('span');label.className='feedback-target';label.textContent=target.name;if(target.handle)label.dataset.entityHandle=target.handle;root.appendChild(label)}}
const nativeFeedbackPresenter=presentNativeFeedback;presentNativeFeedback=function(state,context){const previouslySeen=new Set(liveFeedbackIds);nativeFeedbackPresenter(state,context);if(context!=='progression')return;const root=$('eventFeedback'),events=Array.isArray(state.audiovisual_events_delta)?state.audiovisual_events_delta:(state.audiovisual_events||[]);for(const event of events)if(!previouslySeen.has(event.event_id)&&liveFeedbackIds.has(event.event_id))appendFeedbackTargets(root,event)};
window.arenaPresentFeedbackReplayBatch=function(events){const rows=Array.isArray(events)?events:[],root=$('eventFeedback');root.replaceChildren();for(const event of rows){const item=document.createElement('p');item.className='native-event-feedback';item.textContent=`Replay · ${event.action} ${event.outcome}`;root.appendChild(item);appendFeedbackTargets(root,event);for(const cue of event.cues||[])playObserverCue(cue)}return rows.length};
show=function(s,feedbackContext='render'){if(!diagnosticResponseIsCurrent(s))return false;currentView=s;viewRevision++;const sp=s.spectator_projection;$('spectatorStatus').textContent=sp?`${sp.label}. Being A: ${sp.strategies['Being A']}; Being B: ${sp.strategies['Being B']}. `+(sp.chronology.length?sp.chronology.map(a=>`${a.actor} ${a.action} ${a.outcome} at ${a.end_seconds}s${a.damage?`; ${a.damage} native damage`:''}`).join(' · '):'No committed Arena Actions yet.'):'';const active=s.state==='active';if(active){$('encounterMode').value=s.encounter_mode;$('strategyA').value=s.arena_strategies?.[0]||'none';$('strategyB').value=s.arena_strategies?.[1]||'none';$('opponentStrategy').value=s.opponent_strategy||'none';}$('generateSection').hidden=active;$('encounterSection').hidden=!active;$('observationHistorySection').hidden=!active;$('newEncounter').hidden=!active;$('groundProfile').disabled=active;$('groundProfileFile').disabled=active;$('equipmentMode').disabled=active;$('opponentStrategy').disabled=active;$('encounterMode').disabled=active;$('strategyA').disabled=active;$('strategyB').disabled=active;$('opponentStrategyLabel').hidden=$('encounterMode').value==='arena_vs_arena';$('strategyALabel').hidden=$('encounterMode').value!=='arena_vs_arena';$('strategyBLabel').hidden=$('encounterMode').value!=='arena_vs_arena';$('autoAdvance').hidden=!active||s.encounter_mode!=='arena_vs_arena';$('spectatorPause').hidden=!active||s.encounter_mode!=='arena_vs_arena';const manual=s.manual_controls_available!==false;$('pauseAction').hidden=!manual||!s.pause_available;$('resumeAction').hidden=!manual||!s.resume_available;$('playableScenario').disabled=active;$('rootSeed').disabled=active;$('scenarioControl').hidden=!s.playable_scenario_available;$('scenarioProvenance').hidden=!s.playable_scenario_available||$('playableScenario').value!=='ordinary-dagger-draw';$('playerSize').disabled=active;$('opponentSize').disabled=active;if(!active){$('playableScenario').value='';$('equipmentMode').value='equipped';$('opponentStrategy').value='attack_only';$('encounterMode').value='player_vs_arena';$('strategyA').value='attack_only';$('strategyB').value='defense_only';$('opponentStrategyLabel').hidden=false;$('strategyALabel').hidden=true;$('strategyBLabel').hidden=true;}$('saveFile').disabled=!(active&&s.save_available);$('loadFile').disabled=!s.load_available;renderRepeatAvailability(s);renderState(s);if(active){if(document.activeElement!==$('attackDC'))$('attackDC').value=String(s.attack_dc);$('attackDC').disabled=false;$('applyAttackDC').disabled=false;if(s.audio_configuration)window.arenaUpdateAudioConfiguration(s.audio_configuration)}updateDestinationSelectors(s);updateMovementStatus();renderDisarmLanding(s);presentNativeFeedback(s,feedbackContext);updateLanPresentation(s)};
function serializeMutation(operation){const execute=async()=>{const before=activePopupActionDraft?.requests.length||0;const result=await operation();if(activePopupActionDraft&&!activePopupActionDraft.committing&&activePopupActionDraft.requests.length>before)$("error").textContent="Action added to the popup draft. Select Commit to submit; Encounter time and native state are unchanged.";return result};const result=mutationQueue.then(execute,execute);mutationQueue=result.catch(()=>{});return result}
function renderDisarmLanding(s){const box=$('disarmLanding'),choice=s.disarm_landing_choice;box.hidden=!choice;if(!choice)return;const select=$('disarmLandingCell');select.replaceChildren();for(const cell of choice.cells||[]){const option=document.createElement('option');option.value=JSON.stringify(cell);option.textContent=`Hex (${cell.column}, ${cell.row})`;select.appendChild(option)}$('chooseDisarmLanding').disabled=!(choice.cells||[]).length;$('chooseDisarmLanding').title=choice.cells?.length?'':'No clear represented hex is within the rolled limit.';$('chooseDisarmLanding').onclick=()=>{const cell=select.value?JSON.parse(select.value):null;if(cell)submitDisarmLanding(choice.handle,cell.column,cell.row)}}
async function refresh(){const revision=viewRevision,generation=++refreshGeneration;const state=await req('/api/generated/state');if(revision===viewRevision&&generation===refreshGeneration)show(state)}
function updateMoveMode(){
 const mode=$('moveMode').value;
 $('moveCoordinates').hidden=mode==='stop';$('moveTargetLabel').hidden=mode!=='follow';
 $('destinationColumn').disabled=mode==='follow';$('destinationRow').disabled=mode==='follow';
 $('rate').disabled=mode==='stop';$('facingPolicy').disabled=mode==='stop';
 $('actionConfigurationChoose').disabled=mode==='follow'&&(!$('followTarget').value||!!$('followTarget').selectedOptions[0]?.disabled);
 if(mode==='follow')syncFollowCoordinates();
}
$('moveMode').addEventListener('change',updateMoveMode);
function syncFollowCoordinates(){
 const target=(currentView?.entities||[]).find(e=>e.handle===$('followTarget').value&&e.currently_observable);
 if(target?.cell){$('destinationColumn').value=String(target.cell.column);$('destinationColumn').onchange();$('destinationRow').value=String(target.cell.row)}
}
$('followTarget').addEventListener('change',()=>{syncFollowCoordinates();updateMoveMode()});
$('encounterMode').addEventListener('change',()=>{const aa=$('encounterMode').value==='arena_vs_arena';$('opponentStrategyLabel').hidden=aa;$('strategyALabel').hidden=!aa;$('strategyBLabel').hidden=!aa});
$('playableScenario').addEventListener('change',()=>{const selected=$('playableScenario').value,draw=selected==='ordinary-dagger-draw',spot=selected==='arena-spot-demo',archery=selected.startsWith('physical-archery-'),deflect=selected==='physical-projectile-deflect-demo',pull=selected==='physical-pull-object-demo',rope=selected==='physical-rope-tug-demo',siege=selected.startsWith('physical-siege-');$('scenarioProvenance').hidden=!selected;if(draw)$('scenarioProvenance').textContent='Opt-in scenario authors a worn sheath and free right hand before publication.';else if(spot)$('scenarioProvenance').textContent='Opt-in discovery fixture authors one target Sphere and an opaque screen before observer evidence is initialized; no geometry is inferred for generated Beings.';else if(archery)$('scenarioProvenance').textContent='Opt-in archery loadout creates one held native launcher and compatible carried missiles before publication; the repeating-crossbow case starts with six loaded bolts and six reload bolts. The rules and performance values remain a pending proposal.';else if(deflect)$('scenarioProvenance').textContent='Opt-in generated Arena practice authors one native Unarmed skill rank for the able unequipped player, kneels them, and gives the generated opponent a held native Dagger. The Arena schedules a normal native Throw Action; trajectory, interception, direction and contact use ordinary Encounter resolution.';else if(pull)$('scenarioProvenance').textContent='Opt-in R75 Object Pull practice authors explicit encounter-only geometry for both generated Beings and one free 500 lb ground stone with a low-friction profile. This fixture does not infer anatomy or alter general rules.';else if(rope)$('scenarioProvenance').textContent='Opt-in R76 Rope tug practice authors explicit geometry and a persistent ground Rope between two generated participants. Use each participant selector with ordinary Grab Object and Pull Actions; no general anatomy is inferred.';else if(siege)$('scenarioProvenance').textContent='Opt-in R74 siege practice creates the selected native ground engine, one contained reference-mass stone payload, and distinct generated crew at the engine. The five-person Heavy Catapult and Trebuchet scenarios require the full crew for initial aim; repeat the same direction with the adopted minimum crew.';$('equipmentMode').value=(draw||archery||deflect||pull||rope||siege)?'unequipped':'equipped';$('opponentStrategy').value=(draw||spot||archery||deflect||pull||rope||siege)?'none':'attack_only';});
$('generate').onclick=async()=>{const sequence=traceUI('generate_clicked');$('error').textContent='Generating…';await serializeMutation(async()=>{try{show(await req('/api/generated/generate',{starting_experience:$('xp').value,width_cells:$('width').value,height_cells:$('height').value,equipment_mode:$('equipmentMode').value,opponent_strategy:$('opponentStrategy').value,encounter_mode:$('encounterMode').value,strategy_a:$('strategyA').value,strategy_b:$('strategyB').value,authored_scenario:$('playableScenario').value||null,root_seed:$('rootSeed').value||undefined,size_categories:{player:$('playerSize').value||null,opponent:$('opponentSize').value||null}},sequence));planUpdateFailure=null;$('error').textContent='Encounter generated with native starting equipment at time zero.'}catch(error){$('error').textContent=error.message;await refresh()}})};
$('saveFile').onclick=async()=>{const sequence=traceUI('save_encounter_clicked');await serializeMutation(async()=>{try{const response=await fetch('/api/generated/save');if(!response.ok){const data=await response.json();throw Error(data.error||('HTTP '+response.status))}const blob=await response.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='universe-arena.uarena';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),0);$('error').textContent='Encounter downloaded as a portable native save archive.'}catch(error){$('error').textContent=error.message}})};
$('newEncounter').onclick=async()=>{if(!window.confirm('Start a new Encounter? The active Arena will be discarded. Save it first if you want to keep it.'))return;await serializeMutation(async()=>{try{show(await req('/api/generated/new',{},traceUI('new_encounter_clicked')));$('error').textContent='Ready to generate a new Encounter.'}catch(error){$('error').textContent=error.message}})};

$('saveEncounterName').onclick=async()=>{const sequence=traceUI('encounter_name_apply_clicked');await serializeMutation(async()=>{try{show(await req('/api/generated/encounter-name',{name:$('encounterName').value},sequence));$('error').textContent='Encounter display name updated.'}catch(error){$('error').textContent=error.message}})};$('applyAttackDC').onclick=async()=>{const button=$('applyAttackDC'),prior=button.disabled;button.disabled=true;try{await serializeMutation(async()=>{try{const state=await req('/api/generated/attack-dc',{value:$('attackDC').value},traceUI('attack_dc_changed',{value:$('attackDC').value}));show(state);$('error').textContent=`Attack DC ${state.attack_dc} applies at the next applicable Action resolution.`}catch(error){$('error').textContent=`Attack DC unchanged: ${error.message}`;await refresh()}})}finally{button.disabled=prior||!currentView||currentView.state!=='active'}};

$('spot').addEventListener('click',submitSpot);$('search').addEventListener('click',()=>submitDiscovery('search'));$('listen').addEventListener('click',()=>submitDiscovery('listen'));$('pauseAction').onclick=async()=>{await serializeMutation(async()=>{try{show(await req('/api/generated/pause',{}));$('error').textContent='Action paused at the committed boundary.'}catch(error){$('error').textContent=error.message;await refresh()}})};$('resumeAction').onclick=async()=>{await serializeMutation(async()=>{try{show(await req('/api/generated/resume',{}));$('error').textContent='Action resumed with its remaining duration.'}catch(error){$('error').textContent=error.message;await refresh()}})};let spectatorRun=false;function progressionPayload(){const payload={seconds:1,history_cursor:Number(currentView?.observation_history_cursor??currentView?.observation_history?.length??0),calculation_cursor:Number(currentView?.calculation_ledger_cursor??currentView?.calculation_ledger?.length??0),feedback_cursor:Number(currentView?.audiovisual_events_cursor??currentView?.audiovisual_events?.length??0)};if(currentView?.lan?.enabled)Object.assign(payload,{lan_generation:currentView.lan.generation,lan_boundary:currentView.lan.boundary,lan_revision:currentView.lan.revision});return payload} async function advanceNativeSecond(){return req('/api/generated/advance',progressionPayload(),traceUI('advance_clicked'))} $('spectatorPause').onclick=()=>{spectatorRun=false;$('error').textContent='Spectator run paused at the last committed boundary.'};$('autoAdvance').onclick=async()=>{if(spectatorRun)return;unlockArenaAudio();spectatorRun=true;$('error').textContent='Running at most 10 native seconds; Pause stops after the current committed boundary.';let completed=0;for(;completed<10&&spectatorRun;completed++){try{const state=await advanceNativeSecond();show(state,'progression');if(!state.advance_available){spectatorRun=false;$('error').textContent='Autonomous controllers have no currently legal Action; run paused.';break}}catch(error){spectatorRun=false;$('error').textContent=error.message;break}}spectatorRun=false;if(completed>=10)$('error').textContent='Bounded spectator run reached 10 native seconds.'};
let repeatInFlight=false;
$('repeatAction').onclick=async()=>{
 if(repeatInFlight||!currentView?.repeat_available)return;
 const payload={version:currentView.repeat_version},lan=currentView.lan;
 if(lan?.enabled)Object.assign(payload,{generation:lan.generation,boundary:lan.boundary,revision:lan.revision});
 repeatInFlight=true;$('repeatAction').disabled=true;
 try{const state=await nativeReq('/api/generated/repeat',payload,traceUI('repeat_action_clicked'));show(state);
  $('error').textContent=state.lan?.enabled?'Repeat proposed privately; mutual Ready is still required.':'A fresh Action was accepted. Encounter time and resolution RNG are unchanged.';
 }catch(error){$('error').textContent=error.message;await refresh()}
 finally{repeatInFlight=false;renderRepeatAvailability(currentView)}
};
function renderRepeatAvailability(state){
 const control=$('repeatAction'),reason=state?.repeat_reason||'';
 control.hidden=state?.manual_controls_available===false;
 control.disabled=repeatInFlight||!state?.repeat_available;
 control.title=reason;
 control.setAttribute('aria-description',reason);
}
let advanceInFlight=false;$('advance').onclick=async()=>{if(advanceInFlight)return;advanceInFlight=true;$('advance').disabled=true;$('error').textContent='Advancing one native Encounter second…';const sequence=traceUI('advance_clicked');try{await serializeMutation(async()=>{if(planUpdateFailure){const plan=currentView&&currentView.movement_plan;$('error').textContent=plan?`Advance held: the server plan is still ${plan.rate}/${plan.facing_policy}; correct or reapply the selected options first.`:'Advance held because the movement plan update was refused.';return}try{unlockArenaAudio();const result=await req('/api/generated/advance',progressionPayload(),sequence);show(result,'progression');const lan=currentView?.lan;$('error').textContent=lan?.enabled?(lan.own_ready?'Readiness accepted; waiting for the other player.':lan.message?'':'Readiness was cleared; review the current Encounter state.'):'One native Encounter second committed.';$('error').dataset.refusalCategory=''}catch(error){$('error').textContent=error.message;$('error').dataset.refusalCategory=error.movementRefusal?error.movementRefusal.category:'';await refresh()}})}finally{advanceInFlight=false;if(currentView)$('advance').disabled=currentView.lan?.enabled?(currentView.lan.ready_available===false||!!currentView.lan.own_ready):!currentView.advance_available}};
function clickedCell(event){if(!mapView)return null;const rect=$('map').getBoundingClientRect(),px=event.clientX-rect.left,py=event.clientY-rect.top,m=mapView.m,x=(px-mapView.ox)/mapView.scale+mapView.minX,y=(mapView.h-mapView.oy-py)/mapView.scale+mapView.minY;let best=null,bestDistance=Infinity;for(let column=0;column<m.width_cells;column++)for(let row=0;row<m.height_cells;row++){const cx=m.origin_offset_meters[0]+column*m.column_step_meters,cy=m.origin_offset_meters[1]+row*m.row_step_meters+(column%2)*m.odd_column_offset_meters,d=Math.hypot(x-cx,y-cy);if(d<bestDistance){bestDistance=d;best={column,row}}}const radius=Math.max(...m.hex_vertex_offsets_meters.map(vertex=>Math.hypot(vertex[0],vertex[1]))),ranges=m.column_row_ranges,valid=!ranges||ranges.some(([column,spans])=>column===best?.column&&spans.some(([first,last])=>best.row>=first&&best.row<=last));return best&&bestDistance<=radius&&valid?best:null}
$('feedbackMute').addEventListener('change',()=>{unlockArenaAudio();feedbackMuted=$('feedbackMute').checked;try{localStorage.setItem('universe-arena-feedback-muted',String(feedbackMuted))}catch(_){}presentNativeFeedback(currentView||{},'render')});$('cheatMode').addEventListener('change',()=>{const enabled=$('cheatMode').checked;serializeMutation(async()=>{try{show(await req('/api/generated/cheat-mode',{enabled},traceUI('cheat_mode_changed',{enabled})))}catch(error){$('error').textContent=error.message;await refresh()}})});$('map').addEventListener('pointermove',updateMapBeingHover);$('map').addEventListener('pointerleave',clearMapBeingHover);window.addEventListener('blur',clearMapBeingHover);const mapInfo=$('mapInfo');mapInfo.addEventListener('pointerenter',()=>mapInfo.open=true);mapInfo.addEventListener('pointerleave',()=>mapInfo.open=false);mapInfo.addEventListener('focusin',()=>mapInfo.open=true);mapInfo.addEventListener('focusout',event=>{if(!mapInfo.contains(event.relatedTarget))mapInfo.open=false});
$('map').addEventListener('click',async event=>{
  traceUI('canvas_click_received');
  if($('entityDialog').open){traceUI('canvas_modal_blocked');return;}
  if(mapView&&currentView){
    const rect=$('map').getBoundingClientRect(),mx=event.clientX-rect.left,my=event.clientY-rect.top;
    const p=currentView.player.position_meters,pd=Math.hypot(mx-mapView.toX(p.x),my-mapView.toY(p.y));
    if(pd<=9){traceUI('canvas_player_marker_hit');inspectOwnBeing();return;}
    let hit=null,distance=Infinity;
    for(const e of (currentView.entities||[])){
      if(!e.position_meters||e.currently_observable!==true||!['being','object'].includes(e.category))continue;
      const d=Math.hypot(mx-mapView.toX(e.position_meters.x),my-mapView.toY(e.position_meters.y));
      if(d<distance){distance=d;hit=e;}
    }
    const markerRadius=hit?.category==='object'?10:8;
    if(hit&&distance<=markerRadius){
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

function lanJson(path,body){const headers={'Content-Type':'application/json'};if(lanToken)headers.Authorization='Bearer '+lanToken;return fetch(lanCursorPath(path),{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body)}).then(async r=>{const d=await r.json();if(!r.ok){const error=Error(d.error||('HTTP '+r.status));error.status=r.status;throw error}return d})}
function saveLanIdentity(identity){lanToken=identity.token;lanRole=identity.role;try{sessionStorage.setItem('universe-arena-lan-token',lanToken);sessionStorage.setItem('universe-arena-lan-role',lanRole)}catch(_){}}
function clearLanIdentity(){lanToken=null;lanRole=null;try{sessionStorage.removeItem('universe-arena-lan-token');sessionStorage.removeItem('universe-arena-lan-role')}catch(_){}if(lanPollTimer){clearInterval(lanPollTimer);lanPollTimer=null}}
function renderLanChat(rows,generation){
 const chat=$('lanChat'),scrollTop=chat.scrollTop,messages=Array.isArray(rows)?rows:[];
 for(let index=0;index<messages.length;index++){
  const row=messages[index],key=String(generation)+':'+String(row.id);
  let line=chat.children[index];
  if(!line||line.dataset.chatKey!==key){line=document.createElement('p');line.dataset.chatKey=key;chat.insertBefore(line,chat.children[index]||null)}
  const sender=row.player==='host'?'Host':'Guest',text=sender+': '+row.message;
  if(line.dataset.chatText!==text){const label=document.createElement('strong');label.textContent=sender;line.replaceChildren(label,document.createTextNode(': '+row.message));line.dataset.chatText=text}
  line.className=row.player==='host'?'lan-chat-host':'lan-chat-guest';
 }
 while(chat.children.length>messages.length)chat.lastElementChild.remove();
 chat.scrollTop=scrollTop;
}
function updateLanPresentation(s){
 const active=!!s?.lan?.enabled,lan=s?.lan||{};
 $('lanPanel').hidden=!active;$('lanChatSection').hidden=!active;$('lanSetup').hidden=active;
 const status=$('lanBoundaryStatus'),message=active?(lan.message||''):'';if(status.textContent!==message)status.textContent=message;status.hidden=!message;
 $('lanRoleLabel').textContent=active?(lan.role==='host'?'Host · '+(s.player?.name||'Being A'):'Guest · '+(s.player?.name||'Being B')):'';
 if(!active){$('lanHost').hidden=false;$('saveFile').hidden=false;$('loadFile').hidden=false;$('soundSettings').hidden=false;return}
 const host=lan.role==='host';$('cheatMode').closest('label').hidden=!host;$('calculationLedgerDetails').hidden=!host;$('diagnosticDetails').hidden=!host||!s.cheat_mode;const previous=window.lanLastReadiness;
 if(previous&&previous.generation===lan.generation&&previous.role===lan.role){
  if(lan.message)$('error').textContent='';
  else if(Number(s.time_seconds)>previous.boundary)$('error').textContent='A new Encounter second is available; readiness has reset.';
  else if(previous.own_ready&&!lan.own_ready)$('error').textContent='Readiness was cleared; Ready is available for this second.';
  else if(!previous.own_ready&&lan.own_ready)$('error').textContent='Readiness accepted; waiting for the other player.';
 }
 window.lanLastReadiness={generation:lan.generation,role:lan.role,boundary:Number(s.time_seconds)||0,own_ready:!!lan.own_ready};
 $('lanHost').hidden=true;$('saveFile').hidden=true;$('loadFile').hidden=true;$('newEncounter').hidden=true;$('soundSettings').hidden=true;$('generateSection').hidden=true;$('cheatMode').closest('label').hidden=!host;$('calculationLedgerDetails').hidden=!host;$('diagnosticDetails').hidden=!host||!s.cheat_mode;$('autoAdvance').hidden=true;$('spectatorPause').hidden=true;
 $('lanConnection').textContent=lan.opponent_online?'Opponent connected':'Waiting for the other player or reconnect';
 $('lanReadiness').textContent=`Next second · Host ${lan.host_ready?'ready':'waiting'} · Guest ${lan.guest_ready?'ready':'waiting'}`;
 $('lanOwnProposal').textContent=lan.own_proposed?'Your private Action or movement choice is staged. The other player cannot see it.':'';
 $('advance').textContent=lan.own_ready?'Waiting':'Ready';$('advance').disabled=lan.ready_available===false||!!lan.own_ready;
 $('lanWithdraw').disabled=!lan.own_ready;renderLanChat(lan.chat,lan.generation);
 $('lanSetupStatus').textContent=lan.message||'';
 if(lan.role==='host'&&!window.lanHostInfoLoaded){window.lanHostInfoLoaded=true;lanJson('/api/lan/host-info').then(info=>{$('lanInvites').textContent=`Guest invite code: ${info.guest_code||'already used or expired'} · Host URL: ${info.guest_url||'Use the host computer LAN address and port '+info.port}`}).catch(()=>{$('lanInvites').textContent='Host invite details are available on the host computer only.'})}else if(lan.role==='guest')$('lanInvites').textContent='You are connected to the host Arena.'
}
let lanPollDeferredState=null,lanPollFlushTimer=null,lanPollRequestActive=false,lanPollMutationCount=0;
function compareLanStateVersion(a,b){const av=a?.lan||{},bv=b?.lan||{};for(const [left,right]of [[Number(av.generation)||0,Number(bv.generation)||0],[Number(av.boundary??a?.time_seconds)||0,Number(bv.boundary??b?.time_seconds)||0],[Number(av.revision)||0,Number(bv.revision)||0],[Number(av.status_revision)||0,Number(bv.status_revision)||0]]){if(left!==right)return left<right?-1:1}return 0}
// Draft selections live in activePopupActionDraft and are reapplied by the
// renderer. They must not freeze authoritative time/readiness updates; only
// an actively edited control, open dialog, or in-flight mutation defers polling.
function lanInteractionActive(){const dialog=$('entityDialog'),active=document.activeElement;return !!dialog?.open||!!$('actionConfigurationDialog')?.open||lanPollMutationCount>0||pendingOptionUpdates>0||!!(active&&active.matches('input,textarea,select,[contenteditable="true"],[role="combobox"]'))}
function flushDeferredLanState(){clearTimeout(lanPollFlushTimer);lanPollFlushTimer=setTimeout(()=>{if(lanInteractionActive()||!lanPollDeferredState)return;const state=lanPollDeferredState;lanPollDeferredState=null;show(state)},80)}
const lanPollOriginalFetch=window.fetch.bind(window);
window.fetch=async function(input,init={}){const url=typeof input==='string'?input:input.url,method=String(init.method||(typeof input!=='string'&&input.method)||'GET').toUpperCase(),path=new URL(url,location.href).pathname,track=method==='POST'&&/^\/api\/(?:generated|lan)\//.test(path);if(track)lanPollMutationCount++;try{return await lanPollOriginalFetch(input,init)}finally{if(track){lanPollMutationCount=Math.max(0,lanPollMutationCount-1);flushDeferredLanState()}}};
const lanPollOriginalShow=show;show=function(state,...args){if(state?.lan?.enabled&&currentView?.lan?.enabled&&state.lan.role===currentView.lan.role&&compareLanStateVersion(state,currentView)<0)return;if(lanPollDeferredState&&compareLanStateVersion(state,lanPollDeferredState)>=0)lanPollDeferredState=null;return lanPollOriginalShow(state,...args)};
document.addEventListener('focusin',()=>clearTimeout(lanPollFlushTimer),true);
document.addEventListener('focusout',flushDeferredLanState,true);
document.addEventListener('change',flushDeferredLanState,true);
document.addEventListener('pointerup',flushDeferredLanState,true);
$('entityDialog').addEventListener('close',flushDeferredLanState);
async function pollLan(){if(lanPollRequestActive)return;lanPollRequestActive=true;try{const state=await lanJson('/api/lan/state');if(lanInteractionActive()){if(!lanPollDeferredState||compareLanStateVersion(state,lanPollDeferredState)>=0)lanPollDeferredState=state;return}show(state)}catch(error){$('lanSetupStatus').textContent='LAN connection paused: '+error.message+' Reconnect to the host; no time advances automatically.'}finally{lanPollRequestActive=false}}
async function initializeLanPage(){try{const boot=await lanJson('/api/lan/bootstrap');if(lanToken){try{const state=await lanJson('/api/lan/state');show(state);if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500);return}catch(error){clearLanIdentity();$('lanSetupStatus').textContent='Saved LAN session is no longer active. '+error.message}}if(boot.enabled){$('lanHost').hidden=true;$('lanSetupStatus').textContent='A LAN game is active. Enter the host’s unused six-character invitation code to join.';return}else await refresh()}catch(error){$('error').textContent=error.message}}
$('lanHost').onclick=async()=>{try{if(!['127.0.0.1','::1','localhost'].includes(location.hostname))throw Error('Start the LAN game from the host computer using its loopback URL.');const started=await lanJson('/api/lan/host',{});const identity=await lanJson('/api/lan/join',{code:started.host_code});saveLanIdentity(identity);window.lanHostInfoLoaded=false;await pollLan();if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500);$('lanSetupStatus').textContent='Scenario 00 loaded. Share the guest URL and six-character guest code with one player.'}catch(error){$('lanSetupStatus').textContent=error.message}};
$('lanJoin').onclick=async()=>{try{const identity=await lanJson('/api/lan/join',{code:$('lanInviteCode').value.trim().toUpperCase()});saveLanIdentity(identity);const state=await lanJson('/api/lan/state');show(state);if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500)}catch(error){$('lanSetupStatus').textContent=error.message}};
$('lanWithdraw').onclick=async()=>{try{const lan=currentView.lan,state=await lanJson('/api/lan/ready',{generation:lan.generation,boundary:lan.boundary,revision:lan.revision});show(state);$('error').textContent='Readiness withdrawn. Ready is available for this second.'}catch(error){$('lanSetupStatus').textContent=error.message}};
$('lanSendChat').onclick=async()=>{try{const message=$('lanChatMessage').value;show(await lanJson('/api/lan/chat',{message}));$('lanChatMessage').value=''}catch(error){$('lanSetupStatus').textContent=error.message}};
$('lanEnd').onclick=async()=>{try{await lanJson('/api/lan/end',{});clearLanIdentity();window.lanHostInfoLoaded=false;$('lanSetupStatus').textContent='LAN game ended. Reload to return to the single-player Arena.';await refresh()}catch(error){$('lanSetupStatus').textContent=error.message}};
// Keep join recovery separate from invitation redemption. A rendering failure
// after a successful join must never discard the already-issued role token.
$('lanJoin').onclick=async()=>{try{if(lanToken){const state=await lanJson('/api/lan/state');show(state);if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500);return}const input=$('lanInviteCode');if(!input)throw Error('Invitation field is unavailable.');const code=String(input.value||'').trim().toUpperCase();if(!code)throw Error('Enter the six-character invitation code.');const identity=await lanJson('/api/lan/join',{code});saveLanIdentity(identity);try{const state=await lanJson('/api/lan/state');show(state);if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500)}catch(error){$('lanSetupStatus').textContent='The invitation assigned your '+identity.role+' role. Its credential is retained; refresh or click Join host to recover without reusing the invitation. '+error.message}}catch(error){if(error.status===401||error.status===403)clearLanIdentity();$('lanSetupStatus').textContent=error.message}};
const updateLanPresentationBase=updateLanPresentation;
updateLanPresentation=function(s){updateLanPresentationBase(s);const active=!!s?.lan?.enabled,guestControls=active&&s.lan.role!=='host';$('encounterName').disabled=guestControls;$('saveEncounterName').disabled=guestControls;$('attackDC').disabled=guestControls;$('applyAttackDC').disabled=guestControls;if(active)$('startEncounter').hidden=true};
initializeLanPage=async function(){try{const boot=await lanJson('/api/lan/bootstrap');if(lanToken){let state;try{state=await lanJson('/api/lan/state')}catch(error){if(error.status===401||error.status===403)clearLanIdentity();$('lanSetupStatus').textContent=(lanToken?'Saved LAN credential retained; reconnect is still available. ':'Saved LAN session is no longer active. ')+error.message;return}try{show(state)}catch(error){$('lanSetupStatus').textContent='Your LAN role is still assigned and its credential was retained; refresh to retry display. '+error.message;return}if(!lanPollTimer)lanPollTimer=setInterval(pollLan,1500);return}if(boot.enabled){$('lanHost').hidden=true;$('lanSetupStatus').textContent='A LAN game is active. Enter the host’s unused six-character invitation code to join.';return}else await refresh()}catch(error){$('error').textContent=error.message}};
function renderPopupDesignationEditor(body,character,showActions){const handle=showActions?currentView?.player?.handle:currentView?.selected_entity?.handle;if(!handle)return;const immediateOwnName=showActions&&currentView?.lan?.enabled,wrap=document.createElement('div');wrap.className='popup-designation-editor';const label=document.createElement('label');label.textContent=showActions?'Being name':'Observer designation';const input=document.createElement('input');input.maxLength=40;input.setAttribute('aria-label',showActions?'Being name':'Observer designation');input.value=showActions?(currentView?.player?.name||character.identity.display_name||''):(currentView?.selected_entity?.name||character.identity.display_name||'');label.appendChild(input);wrap.appendChild(label);if(showActions&&!immediateOwnName){input.addEventListener('input',()=>{if(!activePopupActionDraft)ensurePopupActionDraft(currentView);const draft=activePopupActionDraft;if(draft)draft.designation={handle,name:input.value,original:currentView?.player?.name||character.identity.display_name||''};updatePopupCommitControls()})}else{const save=document.createElement('button');save.type='button';save.textContent=showActions?'Save Being name':'Save designation';save.addEventListener('click',async()=>{try{show(await nativeReq('/api/generated/rename-entity',{handle,name:input.value}));$('error').textContent=showActions?'Your Being name was updated without advancing the Encounter.':'Observer-owned designation saved.'}catch(error){$('error').textContent=error.message}});wrap.appendChild(save)}body.appendChild(wrap)}
const designationStyle=document.createElement('style');designationStyle.textContent='.popup-designation-editor{display:flex;align-items:center;gap:.5rem;flex-wrap:nowrap}.popup-designation-editor label{display:flex;align-items:center;gap:.5rem;white-space:nowrap}.popup-designation-editor label input{width:12rem;min-width:5rem}';document.head.appendChild(designationStyle);
let inspectionEditorHandle=null,inspectionEditorDirty=false;
const renderInspectionBase=renderObjectInformation;
renderObjectInformation=function(s){
 const panel=$('objectInformationSection'),scroll=panel.scrollTop;
 renderInspectionBase(s);
 const entity=persistentObjectSelection?.entity,own=entity?.handle===s?.player?.handle;
 const shared=entity?.category==='object'&&entity.can_rename_object&&(!s?.lan?.enabled||s.lan.role==='host');
 const allowed=!!entity&&(own||shared||entity.category==='being'||entity.category==='object');
 const editor=$('objectNameEditor'),input=$('objectNameInput');
 editor.hidden=!allowed;
 if(allowed){
  const mode=own?'Being name':shared?'Object name':'Observer designation';
  $('objectNameLabel').textContent=mode;
  $('objectNameSave').textContent=own?'Save Being name':shared?'Save Object name':'Save designation';
  $('objectNameStatus').textContent=own?'Arena designation, shared with the other player in LAN.':shared?'Saved to the shared Arena state.':'Visible only to this observer.';
  if(inspectionEditorHandle!==entity.handle){inspectionEditorHandle=entity.handle;inspectionEditorDirty=false;input.value=entity.designation_state==='unnamed'?'':entity.name||''}
  else if(!inspectionEditorDirty&&document.activeElement!==input)input.value=entity.designation_state==='unnamed'?'':entity.name||'';
  editor.dataset.mode=own?'own':shared?'shared':'local';
 }else{inspectionEditorHandle=null;inspectionEditorDirty=false}
 panel.scrollTop=scroll;
};
$('objectNameInput').addEventListener('input',()=>{inspectionEditorDirty=true});
$('objectNameSave').addEventListener('click',async()=>{
 const handle=inspectionEditorHandle,mode=$('objectNameEditor').dataset.mode,name=$('objectNameInput').value;
 if(!handle)return;
 try{
  const path=mode==='own'?'/api/generated/player-name':mode==='shared'?'/api/generated/rename-object':'/api/generated/rename-entity';
  const state=await nativeReq(path,mode==='own'?{name}:{handle,name});
  inspectionEditorDirty=false;show(state);$('objectNameStatus').textContent='Name saved.';
 }catch(error){$('objectNameStatus').textContent=error.message}
});
const drawWithArenaLayout=draw;
draw=function(s){
 const m=s?.map;
 if(m){const width=m.origin_offset_meters[0]+(m.width_cells-1)*m.column_step_meters+m.hex_vertex_offsets_meters[0][0],height=m.height_cells*m.row_step_meters+(m.width_cells>1?m.odd_column_offset_meters:0);
 if(width>0&&height>0){$('map').style.setProperty('--arena-map-ratio',String(width/height));$('mapScroll').style.setProperty('--arena-map-viewport-ratio',String(width/height/0.7))}}
 return drawWithArenaLayout(s);
};
$('mapZoom').addEventListener('input',()=>{
 const zoom=Number($('mapZoom').value);
 if(!Number.isFinite(zoom)||zoom<75||zoom>200)return;
 const viewport=$('mapScroll'),left=viewport.scrollLeft,top=viewport.scrollTop;
 const old=Number(viewport.style.getPropertyValue('--arena-zoom'))||1;
 const centerX=(left+viewport.clientWidth/2)/old,centerY=(top+viewport.clientHeight/2)/old;
 viewport.style.setProperty('--arena-zoom',String(zoom/100));
 $('mapZoomValue').textContent=zoom+'%';
 viewport.scrollLeft=centerX*(zoom/100)-viewport.clientWidth/2;
 viewport.scrollTop=centerY*(zoom/100)-viewport.clientHeight/2;
 if(currentView?.state==='active')draw(currentView);
});
if(typeof ResizeObserver!=='undefined'){
 const mapResize=new ResizeObserver(()=>{const canvas=$('map'),row=canvas.closest('.arena-display-row');if(!row)return;
 const height=$('mapScroll').getBoundingClientRect().height;row.style.setProperty('--arena-map-height',height+'px');
 if(currentView?.state==='active')draw(currentView);
 });mapResize.observe($('map'));
}
window.addEventListener('resize',()=>refresh().catch(()=>{}));traceUI('page_script_ready');initializeLanPage();
</script></html>'''.replace(
    "__ARENA_WEAPON_GROUP_LABELS__", json.dumps(list(WEAPON_GROUP_LABELS.items()))
)
def _lan_history_cursors(query_string):
    query = parse_qs(query_string, keep_blank_values=True)
    result = {}
    for query_name, argument_name in (
            ("history_cursor", "history_cursor"),
            ("calculation_cursor", "calculation_cursor"),
            ("feedback_cursor", "feedback_cursor")):
        values = query.get(query_name)
        if values is None:
            continue
        if (len(values) != 1 or not values[0].isascii()
                or not values[0].isdecimal()):
            raise ValueError("LAN history cursors must be single nonnegative integers")
        result[argument_name] = int(values[0])
    return result


def make_handler(session):
    """Create a strict HTTP handler; no caller-selected Action or Entity IDs."""
    lan = ArenaLANCoordinator(session) if isinstance(session, GeneratedArenaSession) else None
    class Handler(BaseHTTPRequestHandler):
        server_version = "UniverseArena/1"
        def _send(self, status, payload, content_type="application/json; charset=utf-8", extra_headers=None):
            if isinstance(payload, (bytes, bytearray)):
                body = bytes(payload)
            elif content_type.startswith("application/json"):
                body = json.dumps(payload, ensure_ascii=False,
                    separators=(",", ":")).encode("utf-8")
            else:
                body = payload.encode("utf-8") if isinstance(payload, str) else payload
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Arena-UI-Generation", "011")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            for key, value in (extra_headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            request_url = urlsplit(self.path)
            path = request_url.path
            try:
                history_cursors = _lan_history_cursors(request_url.query)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            try:
                audio_assets = {
                    "player-hit.wav", "arena-hit.wav",
                    "player-below-zero.wav", "arena-below-zero.wav",
                }
                if path.startswith("/assets/audio/"):
                    asset_name = path.removeprefix("/assets/audio/")
                    if asset_name not in audio_assets:
                        return self._send(404, {"error": "unknown Arena audio asset"})
                    asset_path = Path(__file__).resolve().parent / "arena_assets" / "audio" / asset_name
                    if not asset_path.is_file():
                        return self._send(404, {"error": "Arena audio asset is unavailable"})
                    return self._send(200, asset_path.read_bytes(), "audio/wav")
                if isinstance(session, GeneratedArenaSession):
                    lan_role = None
                    if lan is not None and lan.enabled and (
                            path.startswith("/api/generated/")
                            or path in ("/api/lan/host-info", "/api/lan/state")):
                        lan_role = lan.authenticate(self.headers.get("Authorization"),
                                                    self.client_address[0])
                        if lan_role is None:
                            return self._send(401, {"error": "Join this LAN Encounter first."})
                    if path == "/api/lan/bootstrap":
                        return self._send(200, {"enabled": bool(lan and lan.enabled)})
                    if path == "/api/lan/host-info":
                        if lan is None or lan_role is None:
                            return self._send(404, {"error": "unknown LAN endpoint"})
                        try:
                            info = lan.host_info(lan_role, self.client_address[0])
                            info["port"] = self.server.server_port
                            host = info.get("host_address")
                            info["guest_url"] = (None if not host else
                                f"http://{host}:{self.server.server_port}/")
                            return self._send(200, info)
                        except ArenaBrowserRequestError as exc:
                            return self._send(403, {"error": str(exc)})
                    if path == "/api/lan/state":
                        if lan is None or lan_role is None:
                            return self._send(401, {"error": "Join this LAN Encounter first."})
                        return self._send(200, lan.state(lan_role, **history_cursors))
                    if path == "/":
                        page = _GENERATED_PAGE.replace(
                            "__ARENA_TRACE_ENABLED__",
                            "true" if session.trace_ui_enabled else "false")
                        return self._send(200, page, "text/html; charset=utf-8")
                    if path.startswith("/api/generated/audio/"):
                        cue = path.removeprefix("/api/generated/audio/")
                        from arena_audio_configuration import SLOT_IDS
                        if cue not in SLOT_IDS:
                            return self._send(404, {"error": "unknown Arena sound slot"})
                        return self._send(200, session.audio_asset(cue), "audio/wav",
                            {"Cache-Control": "no-store"})
                    if path == "/api/generated/state":
                        if lan is not None and lan.enabled:
                            return self._send(200, lan.state(lan_role, **history_cursors))
                        return self._send(200, session.public_view(**history_cursors))
                    if path == "/api/generated/profiles":
                        return self._send(200, session.ground_profile_catalog())
                    if path == "/api/generated/save":
                        if lan is not None and lan.enabled:
                            return self._send(403, {"error": "Native Save is disabled in two-player LAN mode."})
                        try:
                            wire = session.save_native_encounter_bytes()
                        except ArenaBrowserRequestError as exc:
                            return self._send(409, {"error": str(exc)})
                        return self._send(200, wire, "application/octet-stream",
                            {"Content-Disposition": 'attachment; filename="universe-arena.uarena"'})
                    if path == "/api/generated/calculation-ledger":
                        if lan is not None and lan.enabled and lan_role != "host":
                            return self._send(403, {"error": "Only the authenticated LAN host may download the objective Calculation Ledger."})
                        try:
                            if lan is not None and lan.enabled:
                                with lan.as_role("host"):
                                    if (session.active_candidate is not None
                                            and not session._objective_diagnostics_authorized_unlocked()):
                                        return self._send(403, {"error": "Explicit Cheat mode is required to download objective diagnostics."})
                                    wire = session.save_calculation_ledger_bytes()
                            else:
                                with session._lock:
                                    if (session.active_candidate is not None
                                            and not session._objective_diagnostics_authorized_unlocked()):
                                        return self._send(403, {"error": "Explicit Cheat mode is required to download objective diagnostics."})
                                wire = session.save_calculation_ledger_bytes()
                        except ArenaBrowserRequestError as exc:
                            return self._send(409, {"error": str(exc)})
                        return self._send(200, wire, "text/plain; charset=utf-8",
                            {"Content-Disposition": 'attachment; filename="universe-arena-calculation-ledger.txt"'})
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
            request_url = urlsplit(self.path)
            path = request_url.path
            try:
                history_cursors = _lan_history_cursors(request_url.query)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            generated = isinstance(session, GeneratedArenaSession)
            actions = {
                "/api/generated/generate": "generate",
                "/api/generated/new": "new_encounter",
                "/api/generated/encounter-name": "rename_encounter",
                "/api/generated/attack-dc": "set_attack_dc",
                "/api/generated/player-name": "rename_player",
                "/api/generated/destination": "destination",
                "/api/generated/stop": "stop",
                "/api/generated/run": "run",
                "/api/generated/advance": "advance",
                "/api/generated/inspect": "inspect",
                "/api/generated/action-target": "action_target",
                "/api/generated/action-target-preview": "action_target_preview",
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
                "/api/generated/cheat-mode": "cheat_mode",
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
                if (lan_role is not None and type(body) is dict
                        and all(name in body for name in (
                            "observation_history", "calculation_ledger",
                            "audiovisual_events"))
                        and history_cursors):
                    body = lan._project_state_cursors(body, **history_cursors)
                return self._send(status, body)
            def refusal_class(exc, default):
                cause = getattr(exc, "__cause__", None)
                return type(cause).__name__ if cause is not None else default
            try:
                if generated and lan is not None and path in (
                        "/api/lan/host", "/api/lan/join", "/api/lan/chat",
                        "/api/lan/ready", "/api/lan/end",
                        "/api/lan/proposals/withdraw"):
                    try:
                        length = int(self.headers.get("Content-Length", "-1"))
                        if not 0 <= length <= 8192:
                            raise ValueError("payload length")
                        raw = self.rfile.read(length)
                        payload = json.loads(raw.decode("utf-8")) if length else {}
                        if type(payload) is not dict:
                            raise ValueError("payload type")
                    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
                        return self._send(400, {"error": "LAN request must be a small UTF-8 JSON object"})
                    if path == "/api/lan/host":
                        if payload:
                            return self._send(400, {"error": "Host start accepts an empty request"})
                        try:
                            return self._send(201, lan.start(self.client_address[0]))
                        except ArenaBrowserRequestError as exc:
                            return self._send(409, {"error": str(exc)})
                    if path == "/api/lan/join":
                        if set(payload) != {"code"}:
                            return self._send(400, {"error": "Join requires an invitation code"})
                        try:
                            return self._send(200, lan.join(payload["code"], self.client_address[0]))
                        except ArenaBrowserRequestError as exc:
                            status = 429 if "Too many" in str(exc) else 409
                            return self._send(status, {"error": str(exc)})
                    role = lan.authenticate(self.headers.get("Authorization"),
                                            self.client_address[0])
                    if role is None:
                        return self._send(401, {"error": "Join this LAN Encounter first."})
                    try:
                        if path == "/api/lan/chat":
                            return self._send(200, lan._project_state_cursors(
                                lan.send_chat(role, payload), **history_cursors))
                        if path == "/api/lan/ready":
                            return self._send(200, lan.withdraw_or_ready(
                                role, payload, False, **history_cursors))
                        if path == "/api/lan/proposals/withdraw":
                            return self._send(200, lan.withdraw_proposals(
                                role, payload, **history_cursors))
                        return self._send(200, lan.end(role))
                    except ArenaBrowserRequestError as exc:
                        return self._send(409, {"error": str(exc)})
                lan_role = None
                if generated and lan is not None and lan.enabled \
                        and path.startswith("/api/generated/"):
                    lan_role = lan.authenticate(self.headers.get("Authorization"),
                                                self.client_address[0])
                    if lan_role is None:
                        return self._send(401, {"error": "Join this LAN Encounter first."})
                    if path in ("/api/generated/audio/reset", "/api/generated/load",
                                "/api/generated/profile-upload") \
                            or path.startswith("/api/generated/audio/reset/") \
                            or path.startswith("/api/generated/audio/"):
                        return self._send(403, {"error": "Audio editing and Save/Load administration are disabled in LAN mode."})
                if generated and path.startswith("/api/generated/audio/reset/"):
                    cue=path.removeprefix("/api/generated/audio/reset/")
                    configuration=session.reset_audio_asset(cue)
                    return self._send(200, {"audio_configuration":configuration})
                if generated and path.startswith("/api/generated/audio/"):
                    cue=path.removeprefix("/api/generated/audio/")
                    from arena_audio_configuration import MAX_ASSET_BYTES
                    length=int(self.headers.get("Content-Length", "-1"))
                    if not 0 < length <= MAX_ASSET_BYTES:
                        raise ArenaBrowserRequestError("Sound WAV must be 1 byte to 5 MiB")
                    media=self.headers.get("Content-Type", "").split(";",1)[0].strip().lower()
                    if media not in ("audio/wav", "audio/x-wav", "application/octet-stream"):
                        raise ArenaBrowserRequestError("Sound selection must upload a local PCM WAV file")
                    data=self.rfile.read(length)
                    if len(data)!=length:
                        raise ArenaBrowserRequestError("Sound WAV upload was truncated")
                    filename=unquote(self.headers.get("X-Arena-Filename", "custom.wav"), errors="strict")
                    configuration=session.configure_audio_asset(cue,filename,data)
                    return self._send(200, {"audio_configuration":configuration})
                if generated and path == "/api/generated/load":
                    if lan is not None and lan.enabled:
                        return self._send(403, {"error": "Native Load is disabled in LAN mode."})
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
                    if lan is not None and lan.enabled:
                        return self._send(403, {"error": "Profile uploads are disabled in LAN mode."})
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
                request_limit = 16_384 if lan is not None and lan.enabled else 1024
                if not 0 <= length <= request_limit:
                    raise ArenaRequestError("request body length is outside the accepted range")
                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ArenaRequestError("request body must be valid UTF-8 JSON") from exc
                if type(payload) is not dict:
                    raise ArenaRequestError("request body must be a JSON object")
                if isinstance(session, GeneratedArenaSession):
                    if path == "/api/generated/trace":
                        if lan is not None and lan.enabled:
                            return self._send(404, {"error": "unknown generated Arena endpoint"})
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
                        "/api/generated/attack-dc": session.set_attack_dc,
                        "/api/generated/player-name": session.rename_player,
                        "/api/generated/destination": session.choose_destination,
                        "/api/generated/follow": session.choose_follow,
                        "/api/generated/stop": session.stop_movement,
                        "/api/generated/inspect": session.inspect_entity,
                        "/api/generated/rename-object": session.rename_world_object,
                        "/api/generated/action-target": session.select_action_target,
                        "/api/generated/action-target-preview": session.preview_action_target,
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
                        "/api/generated/repeat": session.repeat_last_action,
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
                        "/api/generated/cheat-mode": session.choose_cheat_mode,
                    }
                    if session.active_candidate is not None and session._encounter_mode == "arena_vs_arena":
                        manual_routes = set(routes) - {"/api/generated/new", "/api/generated/generate"}
                        if path in manual_routes or path == "/api/generated/run":
                            raise ArenaBrowserRequestError("manual Being controls are unavailable in Arena vs Arena spectator mode")
                    if lan is not None and lan.enabled:
                        if path in ("/api/generated/encounter-name", "/api/generated/attack-dc"):
                            if lan_role != "host":
                                return finish(403, {"error": "Only the host may change Encounter name or Attack DC."})
                            operation = routes[path]
                            try:
                                result = lan.configure_host(lan_role, operation, payload)
                                return finish(200, result, detail="host_encounter_configuration_changed")
                            except ArenaBrowserRequestError as exc:
                                return finish(409, {"error": str(exc)},
                                              classification="host_configuration_refused")
                        if path in ("/api/generated/generate", "/api/generated/new"):
                            return self._send(403, {"error": "Only the host may replace the Encounter; global settings are locked during this LAN game."})
                        if path == "/api/generated/run":
                            return finish(409, {"error": "The LAN Encounter is already active at time zero; both players use Ready to advance it."},
                                          classification="lan_start_run_unavailable")
                        if path == "/api/generated/cheat-mode":
                            if lan_role != "host":
                                return self._send(403, {"error": "Only the authenticated LAN host may use objective diagnostic mode."})
                            try:
                                with lan.as_role("host"):
                                    result = routes[path](payload)
                                    result = lan._redact_player_view(
                                        result, allow_objective_diagnostics=session._cheat_mode)
                                    result["lan"] = lan._status("host", result)
                                return finish(200, result, detail="host_objective_diagnostic_changed")
                            except ArenaBrowserRequestError as exc:
                                return finish(409, {"error": str(exc)},
                                              classification="host_diagnostic_refused")
                        if lan.can_propose(path):
                            try:
                                replace_header = self.headers.get("X-Arena-Replace-Proposal")
                                if replace_header not in (None, "1"):
                                    raise ArenaBrowserRequestError("Invalid private proposal replacement request")
                                return finish(202, lan.propose(lan_role, path, payload,
                                              replace_private=replace_header == "1",
                                              **history_cursors),
                                              detail="private_proposal_staged")
                            except ArenaBrowserRequestError as exc:
                                return finish(409, {"error": str(exc)},
                                              classification="lan_proposal_refused")
                        if path == "/api/generated/advance":
                            fields = {"seconds", "history_cursor", "calculation_cursor",
                                      "feedback_cursor", "lan_generation", "lan_boundary",
                                      "lan_revision"}
                            if (type(payload) is not dict or payload.get("seconds") != 1
                                    or type(payload.get("seconds")) is not int
                                    or set(payload) - fields
                                    or any(type(payload.get(k)) is not int
                                           for k in ("lan_generation", "lan_boundary", "lan_revision"))):
                                return self._send(409, {"error": "LAN readiness is stale or malformed; refresh this Encounter."})
                            ready_body = {"generation": payload["lan_generation"],
                                          "boundary": payload["lan_boundary"],
                                          "revision": payload["lan_revision"]}
                            try:
                                return finish(200, lan.withdraw_or_ready(lan_role,
                                    ready_body, True, **history_cursors),
                                    detail="player_ready")
                            except ArenaBrowserRequestError as exc:
                                return finish(409, {"error": str(exc)},
                                              classification="lan_readiness_refused")
                        safe_immediate = {
                            "/api/generated/inspect", "/api/generated/action-target",
                            "/api/generated/rename-object",
                            "/api/generated/action-target-preview", "/api/generated/rename-entity",
                            "/api/generated/player-name",
                        }
                        if path not in safe_immediate:
                            return self._send(403, {"error": "This administrative or diagnostic route is unavailable to LAN players."})
                        operation = routes.get(path)
                        if operation is None:
                            return self._send(404, {"error": "unknown generated Arena endpoint"})
                        try:
                            if path == "/api/generated/player-name":
                                result = lan.rename_player(lan_role, payload)
                            elif path == "/api/generated/rename-object":
                                result = lan.rename_world_object(lan_role, payload)
                            elif path == "/api/generated/rename-entity":
                                result = lan.rename_entity(lan_role, operation, payload)
                            else:
                                with lan.as_role(lan_role):
                                    result = operation(payload)
                                    result = lan._redact_player_view(
                                        result, allow_objective_diagnostics=(
                                            lan_role == "host" and session._cheat_mode))
                                    if path in ("/api/generated/inspect", "/api/generated/action-target"):
                                        lan._invalidate_state_projection_cache(lan_role)
                                    result["lan"] = lan._status(lan_role, result)
                        except ArenaBrowserRequestError as exc:
                            return finish(409, {"error": str(exc)},
                                          classification="lan_player_edit_refused")
                        return finish(200, result)
                    if path == "/api/generated/run":
                        if payload != {}: raise ArenaBrowserRequestError("Run accepts an empty request")
                        previous_choice_id = session._latest_native_choice_id()
                        result = session.choose_run()
                        session._invalidate_action_program_editor_base()
                        session._capture_repeat_action_choice(
                            path, payload, previous_choice_id)
                        session._update_repeat_projection(result)
                        return finish(200, result)
                    if path == "/api/generated/advance":
                        if (type(payload) is not dict or payload.get("seconds") != 1
                                or type(payload.get("seconds")) is not int
                                or set(payload) - {"seconds", "history_cursor",
                                    "calculation_cursor", "feedback_cursor"}
                                or any(type(payload.get(key)) is not int
                                       or payload[key] < 0 for key in
                                       set(payload) - {"seconds"})):
                            raise ArenaBrowserRequestError(
                                "advance accepts exactly one second and optional nonnegative observer-history cursors")
                        result = session.advance_one_second(
                            trace_request_id=request_id,
                            trace_client_sequence=client_sequence,
                            history_cursor=payload.get("history_cursor"),
                            calculation_cursor=payload.get("calculation_cursor"),
                            feedback_cursor=payload.get("feedback_cursor"))
                        return finish(200, result)
                    operation = routes.get(path)
                    if operation is None:
                        return self._send(404, {"error": "unknown generated Arena endpoint"})
                    previous_choice_id = (session._latest_native_choice_id()
                        if path in _RECORDED_ARENA_ACTION_ROUTES else None)
                    result = operation(payload)
                    if path in _RECORDED_ARENA_ACTION_ROUTES:
                        session._invalidate_action_program_editor_base()
                        session._capture_repeat_action_choice(
                            path, payload, previous_choice_id)
                        session._update_repeat_projection(result)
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
                # Keep native failure context in the local terminal. The
                # observer-safe JSON response remains deliberately generic.
                if generated:
                    logging.getLogger("universe.arena").error(
                        "Arena request refused: path=%s cause=%s",
                        path, type(exc.__cause__).__name__ if exc.__cause__ else type(exc).__name__,
                        exc_info=(type(exc), exc, exc.__traceback__))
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
def serve_local(port=8053, *, host="127.0.0.1", session=None):
    """Serve the Arena; generated sessions may opt into a trusted-LAN bind."""
    session = session or ArenaSession()
    if host not in ("127.0.0.1", "::1", "localhost") and not isinstance(session, GeneratedArenaSession):
        raise ValueError("the local GM Arena must remain loopback-only")
    server = ThreadingHTTPServer((host, port), make_handler(session))
    display_host = "127.0.0.1" if host in ("localhost", "::1") else host
    print(f"Universe Encounter Arena: http://{display_host}:{server.server_port}/", flush=True)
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
