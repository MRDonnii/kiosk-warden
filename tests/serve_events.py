#!/usr/bin/env python3
"""The demo server (all pages, login admin / test1234) with made-up events for the tab "Hændelser" (/overview#haendelser).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_events.py serve'

FAKE_EVENTS=empty | partial | oldhelper shows those states. Only example data.
"""
import json
import os
import sys
import time

import serve_demo

ME = os.path.abspath(__file__)
BASE = serve_demo.helper


def example(now):
    hour, day = 3600, 86400
    cut = now - 3 * hour
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t))
    return {
        "ok": True, "missing": [],
        "boots": [{"boot": "a" * 32, "start": now - 6 * day, "ended": None, "ending": "unknown"},
                  {"boot": "b" * 32, "start": now - 2 * day, "ended": now - 2 * day - 70, "ending": "reboot"},
                  {"boot": "c" * 32, "start": cut, "ended": cut - 25 * 60, "ending": "unplanned"}],
        "units": [{"t": cut + 100, "unit": "kiosk-chrome.service", "what": "restarted"},
                  {"t": now - day - 5 * hour, "unit": "smbd.service", "what": "failed"}],
        "drives": [{"t": cut + 40, "drive": "usb-data", "what": "in"}, {"t": now - 40 * 60, "drive": "usb-data", "what": "out"}],
        "jobs": [{"id": "1", "app": "uptime", "name": "Uptime Kuma", "what": "update", "state": "failed", "t": now - day,
                  "finished": iso(now - day), "error": "Den nye version stoppede igen"},
                 {"id": "2", "app": "node-red", "name": "Node-RED", "what": "install", "state": "ok", "t": now - 4 * day,
                  "finished": iso(now - 4 * day), "error": ""}],
        "standby": {"history": [{"what": "takeover", "state": "ok", "started": now - 5 * day, "finished": now - 5 * day + 90},
                                {"what": "giveback", "state": "ok", "started": now - 5 * day + 2 * hour, "finished": now - 5 * day + 2 * hour + 60}],
                    "tests": [{"name": "Zigbee2MQTT", "id": "zigbee-reserve", "ok": True, "at": now - 3 * day}], "hold": None, "busy": False},
        "care": [{"kind": "update", "app": "jellyfin", "name": "Jellyfin", "ok": True, "text": "Opdateret og kører", "at": now - 9 * hour},
                 {"kind": "backup", "app": "vaultwarden", "name": "Vaultwarden", "ok": False, "text": "Der er for lidt plads på Data", "at": now - 9 * hour + 60}],
        "containers": [{"name": "uptime", "restarts": 3, "started": iso(now - 5 * 60), "running": False}],
        "main": {"state": "up", "name": "Hovedserveren", "since": now - 5 * day + 2 * hour - 120},
        "places": [{"id": "system", "name": "Systemdisken", "state": "ok"}, {"id": "data", "name": "Data", "state": "full"}],
    }


def side_files(now):
    folder = os.path.join(os.path.expanduser("~"), "kiosk")
    marker = os.path.join(folder, "demo-events-made")
    if os.path.exists(marker):
        return
    open(marker, "w").close()
    with open(os.path.join(folder, "events.jsonl"), "a", encoding="utf-8") as fh:
        for row in ({"t": now - 3 * 3600 + 60, "kind": "recovery", "step": "reload", "reason": "No Chrome page"},
                    {"t": now - 26 * 3600, "kind": "health", "value": "OFF"}, {"t": now - 26 * 3600 + 90, "kind": "health", "value": "ON"}):
            fh.write(json.dumps(row) + "\n")
        fh.write('{"t": broken\n')
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ME)), "webui"))
    import events
    events.note_blocked("192.168.1.23", folder, now - 2 * 86400 - 3000)


def helper(args, state):
    if args[:1] != ["events"]:
        return BASE(args, state)
    mode, now = os.environ.get("FAKE_EVENTS", ""), int(time.time())
    if mode == "oldhelper":
        return {"ok": False, "error": "Ukendt handling"}
    now = state.setdefault("events_demo_now", now)  # the same events at every look
    serve_demo.fake_machine.save(state)
    if args == ["events", "errors"]:
        return {"ok": True, "lines": ["2026-01-01 10:00:00 smbd: could not bind 192.168.1.9:445", "token=abc123def456 from 8.8.8.8"]}
    if mode == "empty":
        return {"ok": True, "missing": []}
    side_files(now)
    reply = example(now)
    if mode == "partial":
        reply.pop("boots")
        reply["missing"] = ["boots"]
    return reply if args == ["events", "list"] else {"ok": True, "main": reply["main"]}


if __name__ == "__main__":
    serve_demo.ME, serve_demo.helper = ME, helper
    sys.exit(serve_demo.main() or 0)
