"""The web side of the keys: /api/v1/ and /mcp (Bearer key, no cookies), and the settings page's own addresses
(login cookie and CSRF token, checked by server.py before it gets here).

On the key routes no cookie is read or set, the key is only taken from the Authorization header, and nothing about it
is ever written to a log. A browser from another address is turned away by its Origin header.
"""
import ipaddress
import json
import socket
import sys
import threading
import traceback
import urllib.parse

import apicore
import apikeys
import apimcp


API = "/api/v1"
MCP = "/mcp"
MAX_BODY = 64 * 1024
AT_ONCE = 4  # helper calls cost memory; more wait outside
LOCAL_ENDINGS = (".local", ".lan", ".home", ".internal", ".home.arpa")

busy = threading.BoundedSemaphore(AT_ONCE)
calls = apikeys.Window(*apikeys.CALLS)
actions = apikeys.Window(*apikeys.ACTIONS)
failures = apikeys.Window(*apikeys.FAILURES)
_stores, _stores_lock = {}, threading.Lock()

ENDPOINTS = (
    ("GET", API, "read"), ("GET", f"{API}/status", "read"), ("GET", f"{API}/apps", "read"), ("GET", f"{API}/apps/{{id}}", "read"),
    ("GET", f"{API}/apps/{{id}}/log?lines=100", "read"), ("GET", f"{API}/machines", "read"), ("GET", f"{API}/drives", "read"),
    ("GET", f"{API}/standby", "read"), ("GET", f"{API}/events", "read"), ("GET", f"{API}/jobs", "read"),
    ("GET", f"{API}/problems", "read"), ("POST", f"{API}/apps/{{id}}/{{start|stop|restart}}", "run"),
    ("POST", f"{API}/apps/{{id}}/{{update|backup}}", "manage"), ("POST", f"{API}/machines/{{id}}/{{start|stop|restart}}", "run"),
)


def store(sv):
    with _stores_lock:
        found = _stores.get(sv.KIOSK_DIR)
        if found is None:
            found = _stores[sv.KIOSK_DIR] = apikeys.Store(sv.KIOSK_DIR)
        return found


def mine(path):
    """True for the addresses this module answers without a login. The OAuth ones only so that an MCP client that goes
    looking after a refused key gets "there is none" instead of the login page."""
    return path == MCP or path == API or path.startswith(API + "/") or path.startswith("/.well-known/oauth-")


def local_name(host):
    """A name only a home network gives out, so a web site cannot point its own name here and be believed."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    host = host.lower().rstrip(".")
    return bool(host) and ("." not in host or host.endswith(LOCAL_ENDINGS) or host == socket.getfqdn().lower())


def origin_ok(origin, host):
    """No Origin (a program) is fine. A browser must come from this very address."""
    if origin is None:
        return True
    try:
        parts = urllib.parse.urlsplit(origin)
        name = parts.hostname
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(name) and parts.netloc.lower() == (host or "").lower() and local_name(name)


def bearer(headers):
    kind, _, value = (headers.get("Authorization") or "").partition(" ")
    return value.strip() if kind.lower() == "bearer" else ""


def send(handler, status, payload, extra=()):
    data = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8", "replace")
    handler.send_response(status)
    if data:
        handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    for name, value in extra:
        handler.send_header(name, value)
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(data)


def _fail(handler, status, code, text, extra=()):
    send(handler, status, {"ok": False, "code": code, "error": text}, extra)


def _body(handler):
    """The request's body, or None when it has no sensible length."""
    try:
        length = int(handler.headers.get("Content-Length", 0) or 0)
    except ValueError:
        return None
    if not 0 <= length <= MAX_BODY or handler.headers.get("Transfer-Encoding"):
        return None
    return handler.rfile.read(length) if length else b""


def serve(handler, sv, method):
    """One request on /api/v1 or /mcp."""
    try:
        _serve(handler, sv, method)
    except (BrokenPipeError, ConnectionError, socket.timeout):
        pass
    except Exception:  # noqa: BLE001 - ends this one request only
        traceback.print_exc(file=sys.stderr)
        try:
            _fail(handler, 500, "error", "Something unexpected went wrong. See the system log.")
        except OSError:
            pass


def _serve(handler, sv, method):
    parsed = urllib.parse.urlsplit(handler.path)
    path, address = parsed.path, handler.client_address[0]
    # read first, so the answer is not lost with an unread body
    body = _body(handler) if method == "POST" else b""
    if body is None:
        return _fail(handler, 413, "too_large", "The request is too large or has no length.")
    if path.startswith("/.well-known/"):
        return _fail(handler, 404, "not_found", "There is no such address. Use a key: Authorization: Bearer ...")
    if not origin_ok(handler.headers.get("Origin"), handler.headers.get("Host")):
        return _fail(handler, 403, "origin", "Requests from other web pages are not allowed.")
    conf = sv.read_conf()
    core_words = apicore.Core(conf)
    say = core_words.say
    keys = store(sv)

    wait = failures.wait(address)
    if wait:
        return _fail(handler, 429, "rate_limited", say("For mange forkerte nøgler herfra. Vent lidt.", "Too many wrong keys from here. Wait a while."),
                     [("Retry-After", str(wait))])
    key = bearer(handler.headers)
    row = keys.check(key, address) if conf.get("WEBUI_PASSWORD_HASH") else None
    if row is None:
        if key:
            failures.take(address)
            keys.note("", address, "denied", "", "bad_key", lazy=True)
        return _fail(handler, 401, "unauthorized", say("Nøglen mangler, er forkert, udløbet eller trukket tilbage.",
                                                       "The key is missing, wrong, expired or revoked."),
                     [("WWW-Authenticate", 'Bearer realm="Kiosk Warden"')])
    wait = calls.take(row["id"])
    if wait:
        keys.note(row["name"], address, "denied", "", "rate_limited", lazy=True)
        return _fail(handler, 429, "rate_limited", say("For mange forespørgsler. Vent lidt.", "Too many requests. Wait a while."),
                     [("Retry-After", str(wait))])
    if path == MCP and method != "POST":  # no event stream and no session to end
        return send(handler, 405, None, [("Allow", "POST")])
    if not busy.acquire(timeout=5):
        return _fail(handler, 503, "busy", say("Serveren har travlt. Prøv igen om lidt.", "The server is busy. Try again shortly."),
                     [("Retry-After", "5")])
    try:
        core = apicore.Core(conf, row["level"], translate=lambda text: sv.localize_html(text, "en"),
                            facts={"version": sv.current_version, "uptime": sv.uptime_seconds})
        if path == MCP:
            return _mcp(handler, sv, core, keys, row, address, body)
        return _api(handler, core, keys, row, address, method, path, urllib.parse.parse_qs(parsed.query))
    finally:
        busy.release()


def _mcp(handler, sv, core, keys, row, address, body):
    if (handler.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
        return _fail(handler, 415, "bad_request", "Content-Type must be application/json.")

    def used(what, target, result):
        keys.note(row["name"], address, what, target, result, lazy=result == "ok" and what not in ("restart_app", "backup_app"))

    server = apimcp.Server(core, sv.current_version(), used, lambda: actions.take(row["id"]))
    send(handler, *server.handle(handler.headers, body))


def _api(handler, core, keys, row, address, method, path, query):
    parts = [p for p in path[len(API):].split("/") if p]
    say = core.say
    action = method == "POST" and len(parts) == 3 and parts[0] in ("apps", "machines")
    what = f"{parts[0][:-1]}.{parts[2]}" if action else "read"
    target = parts[1] if action else ""  # reading is one line in the list, not one per address

    def done(status, payload, result="ok", extra=()):
        # the list never holds what a caller made up as a path: unknown addresses are one line
        keys.note(row["name"], address, what, target, result, lazy=not action)
        send(handler, status, payload, extra)

    try:
        if action:
            wait = actions.take(row["id"])
            if wait:
                return done(429, {"ok": False, "code": "rate_limited",
                                  "error": say(f"For mange ændringer. Vent {wait} sekunder.", f"Too many changes. Wait {wait} seconds.")},
                            "rate_limited", [("Retry-After", str(wait))])
            result = core.act(parts[0][:-1], parts[1], parts[2])
            return done(200, {"ok": True, "message": result["message"], "job": result["job"]})
        payload = _read(core, parts, query) if method == "GET" else None
        if payload is None:
            return done(404, {"ok": False, "code": "not_found", "error": say("Ukendt adresse.", "Unknown address.")}, "not_found")
        return done(200, {"ok": True, **payload})
    except apicore.Refusal as refusal:
        return done(refusal.status, {"ok": False, "code": refusal.code, "error": refusal.text}, refusal.code)


def _read(core, parts, query):
    """The answer to GET /api/v1/<parts>, or None."""
    if not parts:
        return {"api": 1, "level": core.level, "endpoints": [{"method": m, "path": p, "level": lv} for m, p, lv in ENDPOINTS], "mcp": MCP}
    single = {"status": core.status, "apps": core.apps, "machines": core.machines, "drives": core.drives,
              "standby": core.standby, "events": core.events, "jobs": core.jobs}
    if len(parts) == 1 and parts[0] in single:
        return single[parts[0]]()
    if parts == ["problems"]:
        _, problems, unread = core.look()
        return {"problems": [{"level": level, "text": text} for level, text in problems], "unread": unread}
    if len(parts) == 2 and parts[0] == "apps":
        return {"app": core.app(parts[1])}
    if len(parts) == 3 and parts[0] == "apps" and parts[2] == "log":
        lines = (query.get("lines") or [""])[0]
        return core.log(parts[1], (query.get("service") or [None])[0],
                        int(lines) if lines.isascii() and lines.isdigit() and len(lines) < 6 else apicore.LOG_LINES)
    return None


# ---------- the settings page ----------
ERRORS = {
    "name": "Giv nøglen et navn på højst 40 tegn.",
    "level": "Vælg, hvad nøglen må.",
    "days": "Vælg, hvornår nøglen udløber.",
    "many": "Der er allerede 20 nøgler. Træk en tilbage først.",
    "taken": "Der er allerede en nøgle med det navn.",
    "file": "Nøglefilen kan ikke læses. Tryk på Træk alle tilbage for at starte forfra.",
}
SAVE_FAILED = "Nøglen kunne ikke gemmes. Er disken fuld?"
REVOKE_UNSAVED = "Nøglen er spærret nu, men det kunne ikke gemmes, så den kan virke igen efter en genstart. Er disken fuld?"


def listing(sv):
    """GET /api/keys, for the logged in owner."""
    keys = store(sv)
    return {"ok": True, "keys": keys.public(), "audit": keys.audit(), "broken": keys.broken, "ip": sv.read_ip()}


def manage(handler, sv, path, fields, conf):
    """POST /keys/create|revoke|revoke-all. server.py has checked the login and the CSRF token."""
    field = lambda name: fields.get(name, [""])[0]
    address = handler.client_address[0]
    keys = store(sv)
    owner = conf.get("WEBUI_USERNAME") or "admin"
    refuse = lambda text, where=None, status=200: handler._send_json({"ok": False, "error": text, "field": where}, status)
    try:
        if path == "/keys/create":
            # A borrowed session must not be enough to give itself a lasting way in.
            if sv.login_blocked(address):
                return refuse("For mange loginforsøg. Prøv igen om lidt.")
            if not sv.verify_password(field("current_password"), conf.get("WEBUI_PASSWORD_HASH", "")):
                return refuse("Den nuværende adgangskode er forkert.", "current_password")
            sv.clear_login_failures(address)
            days = field("days")
            row, key = keys.create(field("name"), field("level"), int(days) if days.isascii() and days.isdigit() and len(days) < 5 else -1)
            keys.note(owner, address, "made", row["name"])
            # nested, so the translation of the answer can never touch the key or the name
            return handler._send_json({"ok": True, "made": {"key": key, "name": row["name"], "level": row["level"]}})
        if path == "/keys/revoke":
            try:
                name = keys.revoke(field("id")) if apikeys.IDENT.fullmatch(field("id")) else None
            except OSError:
                return refuse(REVOKE_UNSAVED)
            if name is None:
                return refuse("Nøglen findes ikke længere.")
            keys.note(owner, address, "revoked", name)
            return handler._send_json({"ok": True, "message": "Nøglen er trukket tilbage."})
        if path == "/keys/revoke-all":
            try:
                count = keys.revoke_all()
            except OSError:
                return refuse(REVOKE_UNSAVED)
            keys.note(owner, address, "revoked", f"*{count}")
            return handler._send_json({"ok": True, "message": "Alle nøgler er trukket tilbage."})
    except apikeys.KeysError as error:
        return refuse(ERRORS[error.code], {"name": "name", "taken": "name", "level": "level", "days": "days"}.get(error.code))
    except OSError:
        return refuse(SAVE_FAILED)
    handler.send_response(404)
    handler.end_headers()
