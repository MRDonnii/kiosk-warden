#!/usr/bin/env python3
"""The demo server with made-up automatic care of apps (login admin / test1234).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_care.py serve'

CARE_SCENE: on (default), off, running, blocked. Only example data; nothing here is a real machine.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import serve_demo  # noqa: E402

BASE = serve_demo.helper
PLACES = [{"id": "system", "name": "Systemdisken"}, {"id": "data", "name": "Data"}]


def scene_state(scene):
    now = int(time.time())
    hour = 3600
    off = scene == "off"

    def app(sid, name, backup=False, update="off", **extra):
        return {"id": sid, "kind": "stack", "name": name, "eligible": True, "why": "", "backup": backup and not off,
                "update": "off" if off else update, "last_good": None, "last_result": None, "proof": None, "available": None,
                "checked": None, "note": "", **extra}

    good = lambda age, size, second=False: {"file": "20261230-030000.tar.gz", "size": size, "at": now - age, "place": "data",
                                            "place_name": "Data", "there": True, "second": second}
    said = lambda age, ok, text: {"kind": "backup", "ok": ok, "text": text, "at": now - age}
    apps = [app("jellyfin", "Jellyfin", True, "auto", last_good=None if off else good(9 * hour, 1_240_000_000, True),
                last_result=None if off else said(9 * hour, True, "Backup gemt på Data og Systemdisken"),
                proof=None if off else {"ok": True, "at": now - 12 * 24 * hour, "text": "Backuppen kunne læses igennem og er uændret"},
                available=False, checked=now - 9 * hour),
            app("paperless", "Paperless", True, "tell", available=None if off else True, checked=now - 9 * hour),
            app("uptimekuma", "Uptime Kuma"),
            app("vaultwarden", "Vaultwarden", True, "off",
                last_result=None if off else said(9 * hour, False, "Ingen backup: Der er for lidt plads på Data: 3.1 GB ledig. Der skal være mindst 5 GB.")),
            app("homeassistant", "Home Assistant (reserve)")]
    apps[-1].update(eligible=False, why="Appen er en reserve og passes ikke automatisk", backup=False)
    results = [{"kind": "backup", "app": "jellyfin", "ok": True, "text": "Backup gemt på Data og Systemdisken", "at": now - 9 * hour},
               {"kind": "update", "app": "jellyfin", "ok": True, "text": "Opdateret og kører", "at": now - 9 * hour},
               {"kind": "new-version", "app": "paperless", "ok": True, "text": "Der er en ny udgave klar", "at": now - 9 * hour},
               {"kind": "backup", "app": "paperless", "ok": True, "text": "Backup gemt på Data", "at": now - 9 * hour},
               {"kind": "backup", "app": "vaultwarden", "ok": False,
                "text": "Ingen backup: Der er for lidt plads på Data: 3.1 GB ledig. Der skal være mindst 5 GB.", "at": now - 9 * hour}]
    nights = [] if off else [{"id": "n1", "started": now - 9 * hour, "finished": now - 9 * hour + 400, "results": results},
                             {"id": "n2", "started": now - 33 * hour, "finished": now - 33 * hour + 300, "results": results[:2]}]
    return {"ok": True, "enabled": not off,
            "settings": {"place": "data", "second": "system", "daily": 7, "weekly": 4, "hour": 3, "proof": True},
            "apps": apps, "places": PLACES, "missing": [],
            "blocked": "Reserven har taget over" if scene == "blocked" else "", "timer": "off" if off else "ok",
            "next": None if off else now + 15 * hour, "late": False,
            "running": {"what": "care-night", "step": "Pakker data", "app": "jellyfin"} if scene == "running" else None,
            "nights": nights, "orphans": [] if off else [{"id": "nextcloud", "place": "Data", "count": 3, "size": 410_000_000, "time": now - 20 * 24 * hour}]}


def helper(args, state):
    if args[:1] != ["care"]:
        return BASE(args, state)
    scene = os.environ.get("CARE_SCENE", "on")
    if args == ["care", "status"]:
        return scene_state(scene)
    if args == ["care", "brief"]:
        on = scene != "off"
        return {"ok": True, "enabled": on, "backups": 3 if on else 0, "wrong": ["Vaultwarden"] if on else [], "none_yet": 1 if on else 0,
                "oldest": int(time.time()) - 9 * 3600 if on else None, "new": ["Paperless"] if on else [], "unsure": False, "late": False}
    if args[1] == "backups":
        now = int(time.time())
        return {"ok": True, "backups": [{"file": f"2026122{d}-030000.tar.gz", "size": 1_200_000_000 - d * 1_000_000,
                                         "time": now - (9 - d) * 86400, "place": "data", "place_name": "Data"} for d in (8, 7, 6)]}
    return {"ok": True}


def main():
    serve_demo.ME = os.path.abspath(__file__)
    serve_demo.helper = helper
    return serve_demo.main()


if __name__ == "__main__":
    sys.exit(main() or 0)
