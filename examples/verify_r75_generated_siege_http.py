#!/usr/bin/env python3
"""Exercise the current served production HTTP route for the t=265 siege cut.

Start `generated_arena_browser.py` on a free loopback port, then invoke this
client with that port. It creates the lawful seed-74031 Heavy Catapult
scenario, completes the full-crew cycle one HTTP second at a time, declares
the minimum-crew repeat, Saves, then Loads that returned archive.
"""
import http.client
import json
import sys
import time


def request(connection, method, path, payload=None, *, binary=False):
    if binary:
        body = payload
        content_type = "application/octet-stream"
    else:
        body = json.dumps(payload or {}, separators=(",", ":")).encode("utf-8")
        content_type = "application/json"
    connection.request(method, path, body,
        {"Content-Type": content_type, "Content-Length": str(len(body))})
    response = connection.getresponse()
    data = response.read()
    if response.status >= 400:
        raise RuntimeError(f"HTTP {response.status} {path}: "
            + data.decode("utf-8", errors="replace"))
    if response.getheader("Content-Type", "").startswith("application/octet-stream"):
        return response.status, data
    return response.status, json.loads(data.decode("utf-8"))


def run(port):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3600)
    request(connection, "POST", "/api/generated/generate", {
        "starting_experience": "10000", "width_cells": "10",
        "height_cells": "10", "root_seed": "74031",
        "equipment_mode": "unequipped", "opponent_strategy": "none",
        "encounter_mode": "player_vs_arena",
        "authored_scenario": "physical-siege-heavy-catapult",
    })
    request(connection, "POST", "/api/generated/delay", {"defense": 0})
    request(connection, "POST", "/api/generated/advance", {"seconds": 1})
    _, state = request(connection, "GET", "/api/generated/state")
    shoot = next(row for row in state["action_catalog"]["entries"]
                 if row["name"] == "Shoot at Location")
    full = next(row for row in shoot["shoot_options"]
        if row["launcher_name"] == "Heavy catapult emplacement"
        and row["crew_count"] == 5)
    request(connection, "POST", "/api/generated/action-program", {
        "components": [{"kind": "shoot", "aim_mode": "fixed",
            "aim_position": [100, 0, 0], "aim_radius_m": .5,
            "launcher_handle": full["launcher_handle"],
            "ammunition_handle": full["ammunition_handle"],
            "crew_handles": full["crew_handles"]}]})
    started = time.perf_counter()
    for step in range(264):
        request(connection, "POST", "/api/generated/advance", {"seconds": 1})
        if (step + 1) % 15 == 0:
            print(f"HTTP Encounter boundaries committed: {step + 2}",
                  file=sys.stderr, flush=True)
    _, state = request(connection, "GET", "/api/generated/state")
    if state["time_seconds"] != 265:
        raise RuntimeError("the full-crew Shoot did not reach the t=265 cut")
    shoot = next(row for row in state["action_catalog"]["entries"]
                 if row["name"] == "Shoot at Location")
    minimum = next(row for row in shoot["shoot_options"]
        if row["launcher_name"] == "Heavy catapult emplacement"
        and row["crew_count"] == 2
        and row["ammunition_handle"] != full["ammunition_handle"])
    request(connection, "POST", "/api/generated/action-program", {
        "components": [{"kind": "shoot", "aim_mode": "fixed",
            "aim_position": [100, 0, 0], "aim_radius_m": .5,
            "launcher_handle": minimum["launcher_handle"],
            "ammunition_handle": minimum["ammunition_handle"],
            "crew_handles": minimum["crew_handles"]}]})
    started = time.perf_counter() - started
    save_started = time.perf_counter()
    status, archive = request(connection, "GET", "/api/generated/save")
    save_seconds = time.perf_counter() - save_started
    load_started = time.perf_counter()
    _, loaded = request(connection, "POST", "/api/generated/load", archive,
                        binary=True)
    load_seconds = time.perf_counter() - load_started
    connection.close()
    print(json.dumps({
        "scenario": "physical-siege-heavy-catapult",
        "seed": 74031,
        "encounter_time": loaded.get("time_seconds"),
        "save_http_status": status,
        "archive_bytes": len(archive),
        "http_advance_seconds": round(started, 3),
        "save_seconds": round(save_seconds, 3),
        "load_seconds": round(load_seconds, 3),
        "route": "served production HTTP Generate/Advance/Save/Load",
    }, sort_keys=True))


if __name__ == "__main__":
    run(int(sys.argv[1]))
