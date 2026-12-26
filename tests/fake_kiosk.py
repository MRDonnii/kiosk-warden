#!/usr/bin/env python3
"""The kiosk side of the fake machine: a screen with state, profiles, history and a picture,
so every page has something to show in a try-out room. Used by fake_machine.py serve.

FAKE_SCREEN=off|fault   the screen is off, or its page has failed
FAKE_UPDATE=1           a newer version is out
"""

import json
import math
import os
import shutil
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))

# Stands in for scripts/mqtt-control.sh ("do_action" is how the web interface knows it takes orders).
CONTROL = """#!%s
# do_action
import json, os, sys
folder = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(folder, "demo_screen.json")
state = json.load(open(path, encoding="utf-8"))
args = sys.argv[1:]
if args[0] == "state":
    profile = open(os.path.join(folder, "active_profile"), encoding="utf-8").read().strip()
    print(json.dumps({**state, "profile": profile}))
    sys.exit(0)
verb, value = args[1], (args[2] if len(args) > 2 else None)
if verb in ("screen_on", "screen_off"):
    state["screen"] = verb[7:]
    open(os.path.join(folder, "screen_state"), "w", encoding="utf-8").write(verb[7:].upper())
elif verb.startswith("keyboard_"):
    state["keyboard"] = verb.endswith("_on")
elif verb in ("brightness", "volume", "microphone", "zoom"):
    state[verb] = int(value)
elif verb in ("url", "window_mode", "theme"):
    state[verb] = value
json.dump(state, open(path, "w", encoding="utf-8"))
""" % sys.executable


def picture(width=640, height=360):
    """A small PNG that looks like a dashboard: a clock block and a row of tiles."""
    rows = bytearray()
    boxes = [(36, 40, 230, 110, (214, 226, 232)), (36, 122, 180, 134, (120, 146, 160))]
    boxes += [(36 + i * 196, 210, 212 + i * 196, 318, (34, 60, 76)) for i in range(3)]
    boxes += [(52 + i * 196, 232, 130 + i * 196, 262, (226, 236, 240)) for i in range(3)]
    for y in range(height):
        rows.append(0)
        line = bytearray((20, 36, 48) * width)
        for x0, y0, x1, y1, colour in boxes:
            if y0 <= y < y1:
                line[x0 * 3:x1 * 3] = bytes(colour) * (x1 - x0)
        rows += line

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def install(home, server):
    kiosk = os.path.join(home, "kiosk")
    root = os.path.dirname(HERE)
    now = int(time.time())
    scene = os.environ.get("FAKE_SCREEN", "")

    def write(name, text, mode=None):
        path = os.path.join(kiosk, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        if mode:
            os.chmod(path, mode)

    screen = "off" if scene == "off" else "on"
    write("version", "2.0.0\n")
    write("health_state", "OFF\n" if scene == "fault" else "ON\n")
    write("screen_state", screen.upper() + "\n")
    write("active_profile", "Dashboard\n")
    write("profiles.json", json.dumps({"profiles": [
        {"name": "Dashboard", "url": "http://homeassistant.local:8123", "zoom": 100},
        {"name": "Fotos", "url": "http://photos.local", "zoom": 100},
        {"name": "Vejr", "url": "http://weather.local", "zoom": 110}]}))
    write("demo_screen.json", json.dumps({"screen": screen, "brightness": 70, "volume": 40, "microphone": None, "keyboard": False,
                                          "zoom": 100, "url": "http://homeassistant.local:8123", "window_mode": "Kiosk", "theme": "Dark"}))
    write("mqtt-control.sh", CONTROL, 0o755)
    write("chrome-lifecycle.py", '#!/bin/sh\necho \'{"supported": false}\'\n', 0o755)
    write("capabilities.json", json.dumps({"display": {"brightness": True, "brightness_backend": "backlight"},
                                           "audio": {"output": True, "microphone": False}, "sensors": {}, "touch": {"guardian": True}}))
    shutil.copy(os.path.join(root, "CHANGELOG.md"), os.path.join(kiosk, "CHANGELOG.md"))
    shutil.copy(os.path.join(root, "scripts", "profile-manager.py"), os.path.join(kiosk, "profile-manager.py"))
    os.chmod(os.path.join(kiosk, "profile-manager.py"), 0o755)

    store, events = server.history_stores()
    for ago in range(1440, 0, -1):
        cpu = 12 + 9 * math.sin(ago / 37) + 5 * math.sin(ago / 7)
        store.add_sample({"time": now - ago * 60, "cpu": round(cpu, 1), "ram": 39, "cpu_temp": 48, "disk": 37})
    server._telemetry.extend({"time": now - ago * 10, "cpu": round(14 + 10 * math.sin(ago / 5), 1), "ram": 39, "cpu_temp": 48}
                             for ago in range(90, 0, -1))
    for hours, kind, value in ((24, "health", "ON"), (24, "chrome", "up"), (24, "screen", "ON"), (19, "screen", "OFF"),
                               (11.5, "screen", "ON"), (5, "health", "OFF"), (4.8, "health", "ON")):
        events.append(kind, value=value, source="demo", t=int(now - hours * 3600) + 60)
    events.append("recovery", step="reload", reason="demo", source="demo", t=now - 17400)
    if scene == "off":
        events.append("screen", value="OFF", source="demo", t=now - 1800)
    if scene == "fault":
        events.append("health", value="OFF", source="demo", t=now - 600)

    server.chrome_is_running = lambda: True
    server.read_ip = lambda: "192.168.1.50"
    image = picture()
    server._shot_from_chrome = lambda: image
    latest = "2.0.1" if os.environ.get("FAKE_UPDATE") else "2.0.0"
    server.get_cached_latest_version = lambda: {"latest_version": latest, "release_summary": "- Demo", "release_url": ""}
    server.check_latest_version = server.get_cached_latest_version
