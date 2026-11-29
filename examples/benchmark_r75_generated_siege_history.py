#!/usr/bin/env python3
"""Reproduce the generated five-Being R75 siege Save/Load cut at t=265.

This exercises the production Arena Generate/Action APIs in process, then
uses native Encounter progression for the long interval to avoid 265 HTTP
round-trips. It preserves the lawful Heavy Catapult full-crew then minimum-
crew same-direction sequence. No file is written.
"""
import json
import sys
import time
from collections import defaultdict

from arena_browser_session import GeneratedArenaSession
from archery_catalog import siege_engine_profile_for
from native_history import _canonical, current_recording
from native_persistence import export_save, load_save


def entity_context_breakdown(history):
    """Profile exact EntityInspection fields without changing recorded facts."""
    context = history.get("entity_context", {})
    if context.get("available") is not True:
        return {"available": False}
    encode = lambda value: len(_canonical(value))
    initial_by_field = defaultdict(int)
    for identity, record in context.get("initial", {}).items():
        fields = record.get("fields", {}) if type(record) is dict else {}
        for name, value in fields.items():
            initial_by_field[name] += encode(value)
            if name == "pre_action" and type(value) is dict:
                for detail, item in value.items():
                    initial_by_field[f"pre_action.{detail}"] += encode(item)

    changed_by_field = defaultdict(lambda: {"bytes": 0, "value_bytes": 0,
                                             "changes": 0})
    largest = []
    for boundary in context.get("changes", ()):
        for change in boundary.get("changes", ()):
            path = change.get("path", ())
            if len(path) < 3 or path[1] != "fields":
                continue
            name = path[2]
            if name == "pre_action" and len(path) > 3:
                name = f"pre_action.{path[3]}"
            target = changed_by_field[name]
            target["bytes"] += encode(change)
            target["value_bytes"] += encode(change.get("value"))
            target["changes"] += 1
            if "value" in change:
                largest.append((encode(change.get("value")), {
                    "boundary": boundary.get("boundary"),
                    "entity_id": path[0], "path": list(path),
                    "value_type": type(change["value"]).__name__,
                    "value_preview": _canonical(change["value"])[:240].decode(
                        "ascii", errors="replace"),
                }))
    largest.sort(key=lambda row: row[0], reverse=True)
    return {
        "initial_bytes_by_entity_field": dict(sorted(initial_by_field.items(),
            key=lambda row: (-row[1], row[0]))),
        "changed_bytes_by_field": dict(sorted(changed_by_field.items(),
            key=lambda row: (-row[1]["bytes"], row[0]))),
        "largest_changed_values": [row[1] for row in largest[:8]],
    }


def run(*, arena_steps=False, arena_wrapper=False):
    session = GeneratedArenaSession(root_seed_factory=lambda: 74030)
    session.generate({
        "starting_experience": "10000", "width_cells": "10",
        "height_cells": "10", "root_seed": "74031",
        "equipment_mode": "unequipped", "opponent_strategy": "none",
        "encounter_mode": "player_vs_arena",
        "authored_scenario": "physical-siege-heavy-catapult",
    })
    session.choose_delay({"defense": 0})
    session.advance_one_second()
    candidate = session.active_candidate
    encounter = candidate.encounter
    profile = siege_engine_profile_for("Heavy catapult")
    engine_name = "Heavy catapult emplacement"
    catalog = session.public_view()["action_catalog"]["entries"]
    shoot = next(row for row in catalog if row["name"] == "Shoot at Location")
    options = [row for row in shoot["shoot_options"]
               if row["launcher_name"] == engine_name]
    full = next(row for row in options if row["crew_count"] == profile.full_crew)
    session.choose_action_program({"components": [{
        "kind": "shoot", "aim_mode": "fixed", "aim_position": [100, 0, 0],
        "aim_radius_m": 0.5, "launcher_handle": full["launcher_handle"],
        "ammunition_handle": full["ammunition_handle"],
        "crew_handles": full["crew_handles"],
    }]})
    first = next(member.action for record in encounter._choice_book._choices.values()
                 for member in record.members
                 if type(member.action).__name__ == "ShootAction")
    started = time.perf_counter()
    duration = first.end_time - int(encounter.time)
    if arena_steps:
        for index in range(duration):
            session.advance_one_second()
            if (index + 1) % 15 == 0:
                print(f"Arena boundaries committed: {encounter.time}",
                      file=sys.stderr, flush=True)
    else:
        encounter.step(duration)
    full_crew_seconds = time.perf_counter() - started
    if (encounter.time != 265 or first.resolution is None
            or first.resolution.outcome != "released"):
        raise RuntimeError("full-crew Shoot did not release at the expected t=265 cut")

    catalog = session.public_view()["action_catalog"]["entries"]
    shoot = next(row for row in catalog if row["name"] == "Shoot at Location")
    options = [row for row in shoot["shoot_options"]
               if row["launcher_name"] == engine_name
               and row["ammunition_handle"] != full["ammunition_handle"]]
    minimum = next(row for row in options if row["crew_count"] == 2)
    session.choose_action_program({"components": [{
        "kind": "shoot", "aim_mode": "fixed", "aim_position": [100, 0, 0],
        "aim_radius_m": 0.5, "launcher_handle": minimum["launcher_handle"],
        "ammunition_handle": minimum["ammunition_handle"],
        "crew_handles": minimum["crew_handles"],
    }]})
    second = next(member.action for record in encounter._choice_book._choices.values()
                  for member in record.members
                  if type(member.action).__name__ == "ShootAction"
                  and member.action.id != first.id)
    second_record = next(record for record in encounter._choice_book._choices.values()
                         if any(member.action.id == second.id
                                for member in record.members))
    if encounter.time != 265 or second_record.view.state != "accepted":
        raise RuntimeError("minimum-crew repeat is not accepted at the t=265 cut")

    if arena_steps:
        import native_history
        with native_history._RECORDER_LOCK:
            recorder = native_history._RECORDERS.get(encounter)
        history = None if recorder is None else recorder._log
        if history is None:
            raise RuntimeError("Arena per-second route did not retain a history Recorder")
        raw_history_bytes = len(_canonical(history))
        component_bytes = {key: len(_canonical(value))
                           for key, value in history.items() if key != "sha256"}
        try:
            current_recording(encounter)
            export_error = None
        except Exception as exc:
            export_error = f"{type(exc).__name__}: {exc}"
        try:
            session.save_native_encounter_bytes()
            save_error = None
        except Exception as exc:
            save_error = f"{type(exc).__name__}: {exc}"
        print(json.dumps({
            "seed": 74031,
            "scenario": "physical-siege-heavy-catapult",
            "t265_time": encounter.time,
            "raw_history_bytes": raw_history_bytes,
            "history_component_bytes": component_bytes,
            "entity_context_field_breakdown": entity_context_breakdown(history),
            "recorder_export_error": export_error,
            "production_arena_save_error": save_error,
            "route": "production Arena session one-second progression",
        }, sort_keys=True))
        return

    history = current_recording(encounter)
    raw_history_bytes = len(_canonical(history))
    component_bytes = {key: len(_canonical(value))
                       for key, value in history.items() if key != "sha256"}
    started = time.perf_counter()
    if arena_wrapper:
        archive = session.save_native_encounter_bytes()
    else:
        archive = export_save(encounter)
    save_seconds = time.perf_counter() - started

    started = time.perf_counter()
    if arena_wrapper:
        restored_session = GeneratedArenaSession()
        restored_session.load_encounter_bytes(archive)
        restored_world = restored_session.active_candidate.universe
        restored_encounter = restored_session.active_candidate.encounter
        restored_rng = restored_session._rng_cursor
    else:
        restored_world, restored_encounter, restored_rng = load_save(archive)
    load_seconds = time.perf_counter() - started
    if restored_encounter.time != 265 or not any(
            member.action.id == second.id
            for record in restored_encounter._choice_book._choices.values()
            for member in record.members):
        raise RuntimeError("fresh Load did not restore the same t=265 accepted cut")

    second_id = second.id
    second_action = second
    encounter.step(1)
    restored_encounter.step(1)
    restored_action = restored_world.get_event_by_id(second_id)
    if (encounter.time != restored_encounter.time
            or second_action.resolution != restored_action.resolution
            or session._rng_cursor.state != restored_rng.state):
        raise RuntimeError("post-Load continuation changed Action result or RNG")
    print(json.dumps({
        "seed": 74031,
        "scenario": "physical-siege-heavy-catapult",
        "t265_pending_action": second_id,
        "full_crew_progression_seconds": round(full_crew_seconds, 3),
        "history_bytes": raw_history_bytes,
        "history_component_bytes": component_bytes,
        "entity_context_field_breakdown": entity_context_breakdown(history),
        "native_archive_bytes": len(archive),
        "save_seconds": round(save_seconds, 3),
        "load_seconds": round(load_seconds, 3),
        "post_load_continuation": "same Action result and RNG",
        "route": ("production Generate/Action APIs; native interval progression; "
                  + ("Arena Save/Load wrapper" if arena_wrapper
                     else "native Save/Load")),
    }, sort_keys=True))


if __name__ == "__main__":
    run(arena_steps="--arena-steps" in sys.argv[1:],
        arena_wrapper="--arena-wrapper" in sys.argv[1:])
