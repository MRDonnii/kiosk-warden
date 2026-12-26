"""Kiosk Warden page "Server": apps in Docker, services, standby and the machine itself.

Everything that needs root goes through the root helper (scripts/machine-root.py, run with sudo -n). This module only checks
the shape of what the browser sends and passes it on; the helper decides what is allowed. The kiosk user's own services are
handled here directly with systemctl --user, and only units listed in the root-owned machine.json.
"""
import html
import json
import os
import re
import subprocess
import threading
import time

from ui_assets import icon

# Settable, so tests can use a fake helper without sudo.
HELPER = "/usr/local/sbin/kiosk-warden-machine"
SUDO = ["sudo", "-n"]
CONFIG = "/etc/kiosk-warden/machine.json"
SYSTEMCTL_USER = ["systemctl", "--user"]
JOURNALCTL_USER = ["journalctl", "--user"]
HELPER_VERSION = 7
VERSION_FILE = os.path.expanduser("~/kiosk/version")
UPDATE_WAIT = 15  # seconds between tries; the version file is the last thing an update writes
RETRY_AFTER = 600
SETUP_COMMAND = "sudo ~/kiosk/setup-machine.sh"
NEVER_STOP = {"kiosk-webui.service"}

APP_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,120}\.service")
JOB = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")
FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,120}")
VERBS = ("start", "stop", "restart")
DOCKER_VERBS = VERBS + ("autostart", "manual")
APP_VERBS = {"install": (False, True), "edit": (True, True), "start": (True, False), "stop": (True, False),
             "restart": (True, False), "update": (True, False), "backup": (True, False), "remove": (True, False),
             "restore": (True, False)}  # verb: (needs an app id, needs a spec)
JOB_VERBS = {"install", "edit", "update", "backup", "restore"}
MAX_SPEC = 64 * 1024

DESCRIPTION = "Apps, tjenester og plads på denne maskine. Alt kan styres herfra, også når hovedserveren er nede."
ENGLISH_TEXT = {
    DESCRIPTION: "Apps, services and storage on this machine. Everything can be managed here, even when the main server is down.",
    "</svg>Tjenester</button>": "</svg>Services</button>", "</svg>Reserve</button>": "</svg>Standby</button>",
    "Henter oplysninger fra maskinen…": "Fetching information from the machine…",
    "Siden kræver JavaScript.": "This page needs JavaScript.",
}


def _fail(error, **extra):
    return {"ok": False, "error": error, **extra}


def helper(args, data=None, timeout=60):
    """Runs the root helper and returns its one JSON line; never raises."""
    if not os.path.exists(HELPER):
        return _fail("Serverdelen er ikke sat op endnu.", missing=True)
    payload = json.dumps(data).encode("utf-8") if data is not None else b""
    try:
        done = subprocess.run([*SUDO, HELPER, *args], input=payload, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return _fail("Maskinen svarede ikke i tide. Prøv igen om lidt.")
    except OSError:
        return _fail("Serverdelen kunne ikke startes.", missing=True)
    for line in reversed(done.stdout.decode("utf-8", "replace").splitlines()):
        try:
            reply = json.loads(line)
        except ValueError:
            continue
        if isinstance(reply, dict) and "ok" in reply:
            return reply
    if b"password" in done.stderr:
        return _fail("Serverdelen har ikke lov til at køre endnu.", missing=True)
    return _fail("Maskinen gav et svar, siden ikke forstår.")


_updating = {"thread": None, "failed": 0.0}
_updating_lock = threading.Lock()


def _update_helper():
    for attempt in range(4):
        if attempt:
            time.sleep(UPDATE_WAIT)
        try:
            with open(VERSION_FILE, encoding="utf-8") as fh:
                version = fh.read().strip()
            reply = helper(["update", version], timeout=180)
        except (OSError, ValueError):  # missing or damaged version file
            break
        if reply.get("ok"):
            return
        if reply.get("error") == "Ukendt handling":  # a helper from before it could update itself
            break
    _updating["failed"] = time.monotonic()


def update_helper():
    """Lets an outdated helper update itself in the background. True while it works, False when it did not succeed lately."""
    with _updating_lock:
        if _updating["thread"] and _updating["thread"].is_alive():
            return True
        if _updating["failed"] and time.monotonic() - _updating["failed"] < RETRY_AFTER:
            return False
        _updating["thread"] = threading.Thread(target=_update_helper, daemon=True)
        _updating["thread"].start()
        return True


def _run(args, timeout=20):
    try:
        done = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


def web_ports():
    """{unit: port} for the services root gave a "web_port" in machine.json, so the page can open their web page."""
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            data = json.load(fh)
        rows = [r for key in ("services", "user_services") if isinstance(data.get(key), list) for r in data[key]]
    except (OSError, ValueError, AttributeError):
        return {}
    return {r["unit"]: r["web_port"] for r in rows if isinstance(r, dict) and isinstance(r.get("unit"), str)
            and type(r.get("web_port")) is int and 0 < r["web_port"] < 65536}


def user_units():
    """The kiosk user's own services the page may show, from the root-owned machine.json."""
    try:
        with open(CONFIG, encoding="utf-8") as fh:
            rows = json.load(fh).get("user_services")
    except (OSError, ValueError, AttributeError):
        return []
    if not isinstance(rows, list):
        return []
    return [{"unit": r["unit"], "name": str(r.get("name") or r["unit"]), "stop": r.get("stop") is True and r["unit"] not in NEVER_STOP}
            for r in rows if isinstance(r, dict) and isinstance(r.get("unit"), str) and UNIT.fullmatch(r["unit"])]


def user_services():
    rows = user_units()
    if not rows:
        return []
    _, out = _run([*SYSTEMCTL_USER, "show", *[r["unit"] for r in rows], "--property=LoadState,ActiveState,SubState"])
    blocks = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line) for block in out.strip().split("\n\n")]
    items = []
    for row, show in zip(rows, blocks + [{}] * (len(rows) - len(blocks))):
        if show.get("LoadState", "loaded") == "loaded":
            items.append({**row, "active": show.get("ActiveState", ""), "sub": show.get("SubState", "")})
    return items


def _gb(value):
    """Disk figures in bytes; a small number is taken to be GB already."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if value > 100_000 else value * 1e9


def overview():
    reply = helper(["list"], timeout=30)
    if reply.get("missing"):
        return {"ok": False, "setup": SETUP_COMMAND, "reason": "missing"}
    if not reply.get("ok"):
        return _fail(reply.get("error") or "Maskinen svarer ikke lige nu.")
    try:
        version = int(reply.get("version") or 0)
    except (TypeError, ValueError):
        version = 0
    if version < HELPER_VERSION:
        if update_helper():
            return {"ok": False, "updating": True, "error": "Serverdelen opdaterer sig selv."}
        return {"ok": False, "setup": SETUP_COMMAND, "reason": "old"}
    disk = reply.get("disk") if isinstance(reply.get("disk"), dict) else {}
    reply["disk"] = {key: _gb(disk.get(key)) for key in ("total", "free")}
    reply["disk"]["min_free"] = _gb(disk.get("min_free", 5))
    reply["user_services"] = user_services()
    web = web_ports()
    for row in [*(reply.get("services") or []), *reply["user_services"]]:
        row["web_port"] = web.get(row.get("unit"))
    reply["setup"] = SETUP_COMMAND
    return reply


def _log_user(unit):
    if unit not in {r["unit"] for r in user_units()}:
        return _fail("Loggen findes ikke.")
    _, out = _run([*JOURNALCTL_USER, "-u", unit, "-n", "200", "--no-pager", "-o", "short-iso"])
    return {"ok": True, "log": out[-200_000:]}


def api_get(path, query):
    """GET /api/server/...: (payload, http status)."""
    def arg(name):
        return (query.get(name) or [""])[0]

    if path == "/api/server":
        return overview(), 200
    if path == "/api/server/stats":
        return helper(["stats"]), 200
    if path == "/api/server/hardware":
        return helper(["hardware"]), 200
    if path == "/api/server/catalog":
        return helper(["catalog"]), 200
    if path in ("/api/server/app", "/api/server/backups"):
        app = arg("id")
        if not APP_ID.fullmatch(app):
            return _fail("Ukendt app."), 400
        return helper(["app", "get" if path.endswith("/app") else "backups", app]), 200
    if path == "/api/server/log":
        kind, name = arg("kind"), arg("name")
        if kind == "user_service" and UNIT.fullmatch(name):
            return _log_user(name), 200
        pattern = {"docker": CONTAINER, "service": UNIT, "job": JOB}.get(kind)
        if pattern is None or not pattern.fullmatch(name):
            return _fail("Loggen findes ikke."), 400
        return helper(["log", kind, name]), 200
    return _fail("Ukendt adresse."), 404


def _user_action(verb, unit):
    row = next((r for r in user_units() if r["unit"] == unit), None)
    if verb not in VERBS or row is None:
        return _fail("Ukendt handling.")
    if verb == "stop" and not row["stop"]:
        return _fail("Tjenesten må ikke stoppes herfra.")
    # Restarting the web UI itself kills this request, so let systemd do it after the answer.
    code, out = _run([*SYSTEMCTL_USER, verb, *(["--no-block"] if unit in NEVER_STOP else []), unit], timeout=100)
    if code:
        return _fail((out.strip().splitlines() or ["Tjenesten kunne ikke udføre det."])[-1][:300])
    return {"ok": True}


def api_action(raw):
    """POST /api/server/action with JSON {do, verb, name, spec?, file?}: (payload, http status)."""
    if len(raw) > MAX_SPEC:
        return _fail("Forespørgslen er for stor."), 413
    try:
        req = json.loads(raw or "{}")
    except ValueError:
        req = None
    if not isinstance(req, dict):
        return _fail("Forespørgslen kunne ikke læses."), 400
    do, verb, name = str(req.get("do") or ""), str(req.get("verb") or ""), str(req.get("name") or "")
    bad = (_fail("Ukendt handling."), 400)
    if do == "docker" and verb in DOCKER_VERBS and CONTAINER.fullmatch(name):
        return helper(["docker", verb, name], timeout=180), 200
    if do == "service" and verb in VERBS and UNIT.fullmatch(name):
        return helper(["service", verb, name], timeout=120), 200
    if do == "user_service" and UNIT.fullmatch(name):
        return _user_action(verb, name), 200
    if do == "standby" and verb in ("overtag", "tilbage"):
        return helper(["standby", verb], timeout=30), 200
    if do == "data" and verb == "delete" and FILE.fullmatch(name):
        return helper(["data", "delete", name], timeout=120), 200
    if do == "data" and verb == "restore" and FILE.fullmatch(name) and APP_ID.fullmatch(str(req.get("app") or "")):
        return helper(["data", "restore", name, req["app"]], timeout=120), 200
    if do == "images" and verb == "clean":
        return helper(["images", "clean"], timeout=300), 200
    if do != "app" or verb not in APP_VERBS:
        return bad
    needs_id, needs_spec = APP_VERBS[verb]
    args = ["app", verb]
    if needs_id:
        if not APP_ID.fullmatch(name):
            return _fail("Ukendt app."), 400
        args.append(name)
    if verb == "restore":
        file = str(req.get("file") or "")
        if not FILE.fullmatch(file):
            return _fail("Ukendt backup."), 400
        args.append(file)
    spec = req.get("spec")
    if needs_spec and not isinstance(spec, dict):
        return _fail("Appens oplysninger mangler."), 400
    return helper(args, spec if needs_spec else None, timeout=30 if verb in JOB_VERBS else 180), 200


def render_body(conf):
    """The page frame; machine.js fills it in from /api/server (all machine text is set with textContent)."""
    tabs = [("srv-apps", "Docker", "apps", ""), ("srv-services", "Tjenester", "settings", ""),
            ("srv-reserve", "Reserve", "shield-check", " hidden"), ("srv-machine", "Maskine", "server", "")]
    bar = "".join(f'<button type="button" role="tab" id="{tid}-btn" aria-controls="{tid}" aria-selected="false"{hide}>{icon(ico)}{label}</button>'
                  for tid, label, ico, hide in tabs)
    panels = "".join(f'<section class="tab-panel" id="{tid}" role="tabpanel" aria-labelledby="{tid}-btn" hidden></section>' for tid, *_ in tabs)
    return (f'<div id="srv" class="srv" data-setup="{html.escape(SETUP_COMMAND)}">'
            '<section id="srv-top" class="srv-top" aria-live="polite"><div class="paper srv-wait">Henter oplysninger fra maskinen…</div></section>'
            f'<div class="tabs" role="tablist" data-tabs="server" hidden>{bar}</div>{panels}'
            '<noscript><p class="status">Siden kræver JavaScript.</p></noscript></div>')
