#!/usr/bin/env python3
"""The demo server with pretend phone messages (login admin / test1234). Nothing is sent anywhere.

    proeverum start <name> --in <repo> --env FAKE_FILES_ROOT=/an/empty/folder -- 'python3 -B tests/serve_notify.py serve'

FAKE_NOTIFY=on|off (default off), FAKE_LANG=da|en.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import serve_demo  # noqa: E402
import fake_machine  # noqa: E402

KINDS = (("main", True), ("standby", True), ("ready", False), ("servers", False), ("apps", False), ("care", False), ("disks", True),
         ("full", False), ("drive", True), ("power", False), ("screen", False), ("jobs", False), ("login", False))


def start(on):
    return {"enabled": on, "service": "pushover" if on else "", "timer": on,
            "pushover": {"set": on, "tail": "k3Qz" if on else ""},
            "ntfy": {"set": False, "server": "", "tail": "", "token": False},
            "quiet": {"on": True, "from": "22:00", "to": "07:00"}, "off": [], "sent_at": int(time.time()) - 4000 if on else None,
            "error": None, "stale": False, "waiting": 0}


def view(row):
    states = {"ready": ("bad", [["Reserven er ikke klar: Home Assistant", "The standby is not ready: Home Assistant"]], None),
              "apps": ("bad", [["Jellyfin kører ikke", "Jellyfin is not running"]], None),
              "servers": ("bad", [["Printer svarer ikke", "Printer does not answer"]], None),
              "care": ("none", [], ["Ingen apps passes automatisk", "No apps are cared for automatically"]),
              "screen": ("unknown", [], ["Det vides ikke, hvilken side skærmen viser", "It is not known which page the screen shows"]),
              "standby": ("ok", [], None), "drive": ("ok", [], None)}
    kinds = []
    for kind, important in KINDS:
        state, problems, note = states.get(kind, ("ok", [], None))
        on = kind not in row["off"]
        kinds.append({"id": kind, "on": on, "important": important, "state": state if row["enabled"] and on else None,
                      "problems": problems, "note": note})
    return {"ok": True, **{k: v for k, v in row.items() if k != "off"}, "kinds": kinds,
            "checked": int(time.time()) - 25 if row["enabled"] else None}


def notify(args, state, data):
    row = state.setdefault("notify", start(os.environ.get("FAKE_NOTIFY") == "on"))
    if args == ["test"]:
        if not row["service"] or not row[row["service"]]["set"]:
            return {"ok": False, "error": "Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem."}
        return {"ok": True, "sent": True, "text": "Pushover har taget imod beskeden. Se efter på telefonen.", "arg": ""}
    if args == ["set"]:
        data = data or {}
        if "pushover" in data:
            if len(data["pushover"].get("user", "")) != 30:
                return {"ok": False, "error": "Brugernøglen skal være de 30 tegn, der står på pushover.net."}
            row["pushover"] = {"set": True, "tail": data["pushover"]["user"][-4:]}
        if "ntfy" in data:
            row["ntfy"] = {"set": True, "server": "ntfy.sh", "tail": data["ntfy"]["address"][-4:], "token": False}
        row["service"] = data.get("service", row["service"])
        if "forget" in data:
            row[data["forget"]] = start(False)[data["forget"]]
            row.update(service="", enabled=False)
        if "enabled" in data:
            row.update(enabled=data["enabled"], timer=data["enabled"])
        for kind, on in (data.get("kinds") or {}).items():
            row["off"] = [k for k in row["off"] if k != kind] + ([] if on else [kind])
        row["quiet"].update(data.get("quiet") or {})
    return view(row)


_demo = serve_demo.helper


def helper(args, state):
    if args[:1] == ["notify"]:
        reply = notify(args[1:], state, serve_demo.data)
        fake_machine.save(state)
        return reply
    return _demo(args, state)


serve_demo.helper = helper
serve_demo.ME = os.path.abspath(__file__)

if __name__ == "__main__":
    sys.exit(serve_demo.main() or 0)
