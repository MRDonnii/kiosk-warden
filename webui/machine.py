"""Kiosk Warden page "Server": apps in Docker, services, standby and the machine itself.

Everything that needs root goes through the root helper (scripts/machine-root.py, run with sudo -n). This module only checks
the shape of what the browser sends and passes it on; the helper decides what is allowed. The kiosk user's own services are
handled here directly with systemctl --user, and only units listed in the root-owned machine.json.
"""
import base64
import json
import os
import re
import subprocess


def _svg_data(bg, body):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           f'<rect width="64" height="64" rx="14" fill="{bg}"/>{body}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


_BUILTIN_ICONS = (
    ("adguard", _svg_data("#67b279", '<path d="M32 11l18 7v14c0 11.5-7.6 19.6-18 22-10.4-2.4-18-10.5-18-22V18z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="3" stroke-linejoin="round"/><path d="M23 32l6 6 13-13" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')),
    ("rclone", _svg_data("#2563eb", '<path d="M22 44h22a9 9 0 0 0 1.4-17.9A13 13 0 0 0 20.5 23 10 10 0 0 0 22 44z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="3" stroke-linejoin="round"/><path d="M27 36l5-6 5 6M32 30v10" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')),
    ("glances", _svg_data("#0f766e", '<path d="M12 36h10l5-14 8 22 6-14 4 6h7" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')),
    ("aihub", _svg_data("#6d28d9", '<rect x="13" y="16" width="38" height="32" rx="6" fill="#fff" fill-opacity=".18" stroke="#fff" stroke-width="3"/><path d="M22 28l6 5-6 5M33 38h9" fill="none" stroke="#fff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>')),
    ("zigbee2mqtt", _svg_data("#d97706", '<circle cx="32" cy="32" r="6" fill="#fff"/><circle cx="17" cy="20" r="4" fill="#fff"/><circle cx="47" cy="20" r="4" fill="#fff"/><circle cx="17" cy="44" r="4" fill="#fff"/><circle cx="47" cy="44" r="4" fill="#fff"/><path d="M20 22l9 7M44 22l-9 7M20 42l9-7M44 42l-9-7" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')),
    ("zigbee-failover", _svg_data("#ea580c", '<path d="M32 14a12 12 0 0 0-7 21.7V40a3 3 0 0 0 3 3h8a3 3 0 0 0 3-3v-4.3A12 12 0 0 0 32 14z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="3" stroke-linejoin="round"/><path d="M27 48h10M29 52h6" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')),
    ("mosquitto", _svg_data("#4f46e5", '<circle cx="32" cy="18" r="5" fill="#fff"/><circle cx="18" cy="44" r="5" fill="#fff"/><circle cx="46" cy="44" r="5" fill="#fff"/><path d="M30 22L20 40M34 22l10 18M23 44h18" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')),
    ("homeassistant", _svg_data("#18bcf2", '<path d="M14 32L32 16l18 16v18H14z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="3" stroke-linejoin="round"/><circle cx="32" cy="34" r="4" fill="#fff"/><path d="M32 38v12M23 42l9-4 9 4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')),
    ("bil-taeller", _svg_data("#334155", '<path d="M15 37l4-11a4 4 0 0 1 3.8-2.7h18.4A4 4 0 0 1 45 26l4 11v8H15z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-width="3" stroke-linejoin="round"/><circle cx="23" cy="45" r="4" fill="#fff"/><circle cx="41" cy="45" r="4" fill="#fff"/>')),
    ("ha-lyslog", _svg_data("#1e3a5f", '<rect x="17" y="14" width="30" height="36" rx="4" fill="#fff" fill-opacity=".2" stroke="#fff" stroke-width="3"/><path d="M24 25h16M24 33h16M24 41h10" stroke="#fff" stroke-width="3" stroke-linecap="round"/>')),
)


def builtin_icon(ident="", name=""):
    key = f"{ident or ''} {name or ''}".lower()
    for token, data_uri in _BUILTIN_ICONS:
        if token in key:
            return data_uri
    if "mqtt" in key:
        return dict(_BUILTIN_ICONS)["mosquitto"]
    return ""


# Settable, so tests can use a fake helper without sudo.
HELPER = "/usr/local/sbin/kiosk-warden-machine"
SUDO = ["sudo", "-n"]
CONFIG = "/etc/kiosk-warden/machine.json"
SYSTEMCTL_USER = ["systemctl", "--user"]
JOURNALCTL_USER = ["journalctl", "--user"]
HELPER_VERSION = 12
OLDEST_HELPER = 8  # the first with the reserve; an older one cannot feed these pages
VERSION_FILE = os.path.expanduser("~/kiosk/version")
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
MAX_COMPOSE_SPEC = 1024 * 1024  # a pasted compose file may be 400 KB, and JSON makes it longer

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


def helper_waiting():
    """True when the installed server part is older than these pages. Read from the file itself, so no sudo."""
    try:
        with open(HELPER, encoding="utf-8") as fh:
            found = re.search(r"^HELPER_VERSION = ([0-9]+)$", fh.read(), re.M)
    except (OSError, ValueError):
        return False
    return bool(found) and int(found[1]) < HELPER_VERSION


def update_helper():
    """Lets the helper fetch and install the version that belongs to these pages. Only ever on a click: it runs as root."""
    try:
        with open(VERSION_FILE, encoding="utf-8") as fh:
            reply = helper(["update", fh.read().strip()], timeout=180)
    except (OSError, ValueError):  # missing or damaged version file
        return _fail("Versionsnummeret kan ikke læses.")
    if reply.get("error") == "Ukendt handling":  # a helper from before it could update itself
        return _fail(f"Serverdelen kan ikke opdatere sig selv. Kør {SETUP_COMMAND} i en terminal på maskinen.")
    return reply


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


def _own_services(web):
    """The kiosk user's services with their web ports; they can be run without the root helper."""
    rows = user_services()
    for row in rows:
        row["web_port"] = web.get(row["unit"])
    return rows


def overview():
    reply = helper(["list"], timeout=30)
    if reply.get("missing"):
        return {"ok": False, "setup": SETUP_COMMAND, "reason": "missing", "user_services": _own_services(web_ports())}
    if not reply.get("ok"):
        return _fail(reply.get("error") or "Maskinen svarer ikke lige nu.", user_services=_own_services(web_ports()))
    try:
        version = int(reply.get("version") or 0)
    except (TypeError, ValueError):
        version = 0
    if version < OLDEST_HELPER:
        return {"ok": False, "setup": SETUP_COMMAND, "reason": "old", "user_services": _own_services(web_ports())}
    reply["helper_old"] = version < HELPER_VERSION
    disk = reply.get("disk") if isinstance(reply.get("disk"), dict) else {}
    reply["disk"] = {key: _gb(disk.get(key)) for key in ("total", "free")}
    reply["disk"]["min_free"] = _gb(disk.get("min_free", 5))
    web = web_ports()
    reply["user_services"] = _own_services(web)
    for row in reply.get("services") or []:
        row["web_port"] = web.get(row.get("unit"))
        row["icon"] = builtin_icon(row.get("unit"), row.get("name"))
    for row in reply.get("user_services") or []:
        row["icon"] = builtin_icon(row.get("unit"), row.get("name"))
    for row in reply.get("apps") or []:
        if not row.get("icon"):
            row["icon"] = builtin_icon(row.get("id"), row.get("name"))
    for row in (reply.get("docker") or {}).get("items") or []:
        if not row.get("icon"):
            row["icon"] = builtin_icon(row.get("name"))
    reply["setup"] = SETUP_COMMAND
    return reply


def _log_user(unit):
    if unit not in {r["unit"] for r in user_units()}:
        return _fail("Loggen findes ikke.")
    _, out = _run([*JOURNALCTL_USER, "-u", unit, "-n", "200", "--no-pager", "-o", "short-iso"])
    return {"ok": True, "log": out[-200_000:]}


def api_get(path, query):
    """GET /api/server/... and the area modules' addresses: (payload, http status)."""
    def arg(name):
        return (query.get(name) or [""])[0]

    if path == "/api/server":
        return overview(), 200
    if path == "/api/server/reserve":
        return helper(["reserve", "status"]), 200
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
    import api_areas  # here, because the area modules import this one
    return api_areas.get(path, query)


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
    if len(raw) > MAX_COMPOSE_SPEC:
        return _fail("Forespørgslen er for stor."), 413
    try:
        req = json.loads(raw or "{}")
    except ValueError:
        req = None
    # only an app of several containers may send more than the rest, for its compose file
    compose = isinstance(req, dict) and req.get("do") == "stack" and req.get("verb") in ("check", "install", "edit")
    if len(raw) > MAX_SPEC and not compose:
        return _fail("Forespørgslen er for stor."), 413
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
    if do == "reserve" and verb in ("takeover", "giveback", "hold", "unhold"):
        return helper(["reserve", verb], timeout=60), 200
    if do == "reserve" and verb == "test" and (UNIT.fullmatch(name) or APP_ID.fullmatch(name)):
        return helper(["reserve", "test", name], timeout=60), 200
    if do == "data" and verb == "delete" and FILE.fullmatch(name):
        return helper(["data", "delete", name], timeout=120), 200
    if do == "data" and verb == "restore" and FILE.fullmatch(name) and APP_ID.fullmatch(str(req.get("app") or "")):
        return helper(["data", "restore", name, req["app"]], timeout=120), 200
    if do == "images" and verb == "clean":
        return helper(["images", "clean"], timeout=300), 200
    if do != "app" or verb not in APP_VERBS:
        import api_areas
        return api_areas.action(do, verb, req) or bad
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
