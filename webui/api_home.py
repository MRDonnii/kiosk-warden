"""The home screen as the user arranged it: order, hidden icons, folders, own names, own shortcuts and which
small cards are on. Kept by the web part itself (no root helper), one file for the one account, so every device
looks the same. A file that cannot be read is never treated as fine: the standard screen is shown and says so.

A picture for a shortcut is fetched once, checked and stored next to the layout; the browser gets it as data.
"""
import base64
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import stat
import tempfile
import threading
import time
import urllib.parse

DIR = os.path.join(os.path.expanduser("~"), "kiosk")
FILE, PICTURES = "home-layout.json", "home-icons"
MAX_FILE = 60 * 1024          # what one save from the browser may carry too
MAX_PICTURE = 128 * 1024
MAX_PICTURES = 60
MAX_SHORTCUTS, MAX_FOLDERS, MAX_KEYS = 40, 30, 300
FETCH_SECONDS = 10

CARDS = {"screen": True, "reserve": True, "memory": True, "disk": True, "servers": True, "care": True,
         "load": False, "vms": False, "events": False}
KEY = re.compile(r"(?:(?:app|page):[A-Za-z0-9][A-Za-z0-9_.@:-]{0,127}|[sf]:[a-z0-9]{4,16})")
ITEM = re.compile(r"[sf]:[a-z0-9]{4,16}")
SHORT = re.compile(r"[a-z0-9]{4,16}")
PICTURE = re.compile(r"p-[0-9a-f]{20}")
HOST = re.compile(r"[\w.-]{1,253}")

BAD = "Opsætningen kunne ikke læses. Genindlæs siden, og prøv igen."
BAD_URL = "Adressen skal begynde med http:// eller https:// og må ikke indeholde mellemrum, brugernavn eller kode."
BAD_NAME = "Navnet skal være 1 til 40 tegn."
TOO_MANY = "Der er ikke plads til flere. Fjern nogle genveje eller mapper først."
STALE = "Hjemmeskærmen blev ændret på en anden enhed. Den nye opsætning vises nu."
NO_SAVE = "Opsætningen kunne ikke gemmes. Er der plads på disken?"
NO_HOST = "Adressen kunne ikke findes. Tjek, at den er skrevet rigtigt, og at enheden er tændt."
NOT_THERE = "Der kunne ikke hentes et billede fra adressen."
NOT_PICTURE = "Det er ikke et billede, der kan bruges. Brug PNG, JPG, GIF, WebP eller ICO."
TOO_BIG = "Billedet er for stort. Det må højst fylde 128 KB."
FORBIDDEN = "Der kan ikke hentes billeder fra den adresse."
BUSY = "Der hentes allerede et billede. Vent et øjeblik, og prøv igen."
MISSING = "Billedet findes ikke."

_lock = threading.Lock()
_fetching = threading.Lock()


class Bad(ValueError):
    pass


# ---------- checking ----------
def standard():
    return {"order": [], "hidden": [], "folders": [], "names": {}, "shortcuts": [], "cards": dict(CARDS)}


def _name(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if 0 < len(value) <= 40 and value.isprintable() else None


def web_address(value):
    """value when it is a plain http(s) address, else None. No scripts, no spaces, no login in the address."""
    if not isinstance(value, str) or not 0 < len(value) <= 500 or "\\" in value:
        return None
    if any(c.isspace() or not c.isprintable() for c in value):
        return None
    if not value.lower().startswith(("http://", "https://")):
        return None
    try:
        parts = urllib.parse.urlsplit(value)
        port, host = parts.port, parts.hostname
    except ValueError:
        return None
    if not host or "@" in parts.netloc or port == 0:
        return None
    if ":" in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            return None
    elif not HOST.fullmatch(host):
        return None
    return value


def clean(data):
    """(layout, problem). Everything that does not fit is left out; problem is the first reason why, or ""."""
    out, problems = standard(), []

    def take(kind, name):
        value = data.get(name, kind())
        if isinstance(value, kind):
            return value
        problems.append(BAD)
        return kind()

    if not isinstance(data, dict):
        return out, BAD
    ids = set()
    for row in take(list, "shortcuts"):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not SHORT.fullmatch(row["id"]) or row["id"] in ids:
            problems.append(BAD)
            continue
        name, url = _name(row.get("name")), web_address(row.get("url"))
        if name is None or url is None:
            problems.append(BAD_NAME if name is None else BAD_URL)
            continue
        letter, color, picture = row.get("letter", ""), row.get("color", 0), row.get("picture", "")
        if not isinstance(letter, str) or len(letter) > 4 or not (letter == "" or letter.isprintable()):
            letter = ""
        if type(color) is not int or not 0 <= color <= 5:
            color = 0
        if not isinstance(picture, str) or not PICTURE.fullmatch(picture):
            picture = ""
        ids.add(row["id"])
        out["shortcuts"].append({"id": row["id"], "name": name, "url": url, "letter": letter.strip(), "color": color, "picture": picture})

    placed, folder_ids = set(), set()
    for row in take(list, "folders"):
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not SHORT.fullmatch(row["id"]) \
                or row["id"] in folder_ids or not isinstance(row.get("items"), list):
            problems.append(BAD)
            continue
        items = []
        for key in row["items"]:  # an icon is in one folder at most, and folders are never inside folders
            if isinstance(key, str) and KEY.fullmatch(key) and not key.startswith("f:") and key not in placed:
                placed.add(key)
                items.append(key)
        if items:
            folder_ids.add(row["id"])
            out["folders"].append({"id": row["id"], "name": _name(row.get("name")) or "Mappe", "items": items[:MAX_KEYS]})

    for field in ("order", "hidden"):
        seen = set()
        for key in take(list, field):
            if not isinstance(key, str) or not KEY.fullmatch(key):
                problems.append(BAD)
            elif key not in seen and not (field == "order" and key in placed):
                seen.add(key)
                out[field].append(key)
    for key, value in take(dict, "names").items():
        name = _name(value)
        if isinstance(key, str) and KEY.fullmatch(key) and not ITEM.fullmatch(key) and name:
            out["names"][key] = name
        else:
            problems.append(BAD_NAME if name is None else BAD)
    for key, value in take(dict, "cards").items():
        if key in CARDS and isinstance(value, bool):
            out["cards"][key] = value
    if len(out["shortcuts"]) > MAX_SHORTCUTS or len(out["folders"]) > MAX_FOLDERS \
            or len(out["order"]) > MAX_KEYS or len(out["hidden"]) > MAX_KEYS or len(out["names"]) > MAX_KEYS:
        problems.append(TOO_MANY)
        out["shortcuts"], out["folders"] = out["shortcuts"][:MAX_SHORTCUTS], out["folders"][:MAX_FOLDERS]
        out["order"], out["hidden"] = out["order"][:MAX_KEYS], out["hidden"][:MAX_KEYS]
        out["names"] = dict(list(out["names"].items())[:MAX_KEYS])
    return out, problems[0] if problems else ""


# ---------- the files ----------
def _read(path, limit):
    """The bytes of an ordinary file of at most limit bytes; never through a link, never waiting on a pipe."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OSError("not a small ordinary file")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            return handle.read(limit + 1)[:limit]
    finally:
        os.close(fd)


def _write(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".home-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.lexists(temporary):
            os.unlink(temporary)


def load():
    """{"layout", "rev", "broken"}; broken means: there is a saved file, but it could not be read as it was."""
    try:
        data = json.loads(_read(os.path.join(DIR, FILE), MAX_FILE * 2).decode("utf-8"))
        rev = data["rev"]
        if type(rev) is not int or rev < 0:
            raise ValueError("rev")
        layout, problem = clean(data["layout"])
    except FileNotFoundError:
        return {"layout": standard(), "rev": 0, "broken": False}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return {"layout": standard(), "rev": 0, "broken": True}
    return {"layout": layout, "rev": rev, "broken": bool(problem)}


def _store(layout, was):
    path = os.path.join(DIR, FILE)
    if was["broken"]:  # keep what could not be read, in case somebody wants it back
        try:
            os.replace(path, path + ".broken")
        except OSError:
            pass
    rev = max(was["rev"] + 1, int(time.time()))  # also newer than a file that could not be read
    _write(path, json.dumps({"rev": rev, "layout": layout}, ensure_ascii=False).encode("utf-8"))
    _sweep(layout)
    return rev


def _sweep(layout):
    """Removes pictures no shortcut uses; fresh ones stay, a dialog may still be open with them."""
    used = {row["picture"] for row in layout["shortcuts"]}
    folder = os.path.join(DIR, PICTURES)
    try:
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if name not in used and time.time() - os.lstat(path).st_mtime > 3600:
                os.unlink(path)
    except OSError:
        pass


# ---------- the pictures ----------
def _kind(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "image/x-icon"
    return None


def _data_url(data):
    return "data:%s;base64,%s" % (_kind(data), base64.b64encode(data).decode("ascii"))


def _addresses(host, port):
    """The addresses of host that may be asked: the home network or the internet, never the machine itself."""
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise Bad(NO_HOST) from None
    out = []
    for row in found:
        ip = ipaddress.ip_address(row[4][0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise Bad(FORBIDDEN)
        out.append(ip)
    if not out:
        raise Bad(NO_HOST)
    return out


def _hang_up(copy):
    try:
        copy.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    copy.close()


def _request(url, deadline):
    """One GET to the address that was checked (a name cannot change in between): (status, location, body)."""
    parts = urllib.parse.urlsplit(url)
    secure = parts.scheme.lower() == "https"
    port = parts.port or (443 if secure else 80)
    ip = _addresses(parts.hostname, port)[0]
    left = max(0.1, deadline - time.monotonic())
    sock = socket.create_connection((str(ip), port), timeout=min(left, 5))
    # each read has its own limit; this one is for a server that sends a letter at a time for ever
    guard = threading.Timer(max(0.1, deadline - time.monotonic()), _hang_up, (sock.dup(),))
    guard.daemon = True
    guard.start()
    try:
        if secure:
            context = ssl.create_default_context()
            if ip.is_private:  # things at home sign their own certificates; nothing secret is sent
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            sock = context.wrap_socket(sock, server_hostname=parts.hostname)
        connection = http.client.HTTPConnection(parts.hostname, port, timeout=5)
        connection.sock = sock
        path = urllib.parse.quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if parts.query:
            path += "?" + urllib.parse.quote(parts.query, safe="/%:@!$&'()*+,;=-._~?")
        host = "[%s]" % parts.hostname if ":" in parts.hostname else parts.hostname.encode("idna").decode("ascii")
        if parts.port:
            host += ":%d" % parts.port
        connection.request("GET", path, headers={"Host": host, "User-Agent": "Kiosk-Warden", "Accept": "image/*", "Connection": "close"})
        reply = connection.getresponse()
        body = bytearray()
        if reply.status == 200:
            while len(body) <= MAX_PICTURE:
                if time.monotonic() > deadline:
                    raise Bad(NOT_THERE)
                piece = reply.read1(16384)
                if not piece:
                    break
                body += piece
        return reply.status, reply.headers.get("Location"), bytes(body)
    finally:
        guard.cancel()
        guard.args[0].close()
        sock.close()


def fetch_picture(url):
    """The picture at url, following at most three moves; raises Bad with what to tell."""
    deadline = time.monotonic() + FETCH_SECONDS
    for _ in range(4):
        if web_address(url) is None:
            raise Bad(BAD_URL)
        try:
            status, location, body = _request(url, deadline)
        except Bad:
            raise
        except (OSError, ValueError, http.client.HTTPException):
            raise Bad(NOT_THERE) from None
        if status in (301, 302, 303, 307, 308) and location:
            url = urllib.parse.urljoin(url, location)
            continue
        if status != 200:
            raise Bad(NOT_THERE)
        if len(body) > MAX_PICTURE:
            raise Bad(TOO_BIG)
        if _kind(body) is None:
            raise Bad(NOT_PICTURE)
        return body
    raise Bad(NOT_THERE)


# ---------- what the browser asks ----------
def _no(error, status=200, **more):
    return {"ok": False, "error": error, **more}, status


def get_layout(_query):
    return {"ok": True, "saved": load()}, 200


def get_picture(query):
    name = (query.get("id") or [""])[0]
    if not PICTURE.fullmatch(name):
        return _no(MISSING, 400)
    try:
        data = _read(os.path.join(DIR, PICTURES, name), MAX_PICTURE)
    except OSError:
        return _no(MISSING)
    if _kind(data) is None:
        return _no(MISSING)
    return {"ok": True, "picture": {"id": name, "data": _data_url(data)}}, 200


def save(req):
    rev, layout = req.get("rev"), req.get("layout")
    if type(rev) is not int or not isinstance(layout, dict):
        return _no(BAD, 400)
    layout, problem = clean(layout)
    if problem:
        return _no(problem, 400)
    if len(json.dumps(layout, ensure_ascii=False).encode("utf-8")) > MAX_FILE:
        return _no(TOO_MANY, 400)
    with _lock:
        was = load()
        if rev != was["rev"]:
            return _no(STALE, stale=True, saved=was)
        try:
            rev = _store(layout, was)
        except OSError:
            return _no(NO_SAVE)
    return {"ok": True, "saved": {"layout": layout, "rev": rev, "broken": False}}, 200


def reset(_req):
    with _lock:
        was = load()
        layout = standard()
        try:
            rev = _store(layout, was)
        except OSError:
            return _no(NO_SAVE)
    return {"ok": True, "saved": {"layout": layout, "rev": rev, "broken": False}}, 200


def fetch_icon(req):
    """{url}: a picture address, or with site=true the page whose own icon is wanted."""
    url = web_address(req.get("url"))
    if url is None:
        return _no(BAD_URL, 400)
    if not _fetching.acquire(blocking=False):
        return _no(BUSY)
    try:
        urls = [urllib.parse.urljoin(url, path) for path in ("/apple-touch-icon.png", "/favicon.ico")] \
            if req.get("site") is True else [url]
        data, why = None, NOT_THERE
        for address in urls:
            try:
                data = fetch_picture(address)
                break
            except Bad as error:
                why = str(error)
        if data is None:
            return _no(why)
        name = "p-" + hashlib.sha256(data).hexdigest()[:20]
        folder = os.path.join(DIR, PICTURES)
        try:
            with _lock:
                _sweep(load()["layout"])
                if os.path.isdir(folder) and len(os.listdir(folder)) >= MAX_PICTURES:
                    return _no(TOO_MANY)
                _write(os.path.join(folder, name), data)
        except OSError:
            return _no(NO_SAVE)
    finally:
        _fetching.release()
    return {"ok": True, "picture": {"id": name, "data": _data_url(data)}}, 200


GET = {"/api/home/layout": get_layout, "/api/home/picture": get_picture}
ACTIONS = {("home", "save"): save, ("home", "reset"): reset, ("home", "icon"): fetch_icon}

EN = {
    BAD: "The setup could not be read. Reload the page and try again.",
    BAD_URL: "The address must start with http:// or https:// and must not contain spaces, a user name or a password.",
    BAD_NAME: "The name must be 1 to 40 characters.",
    TOO_MANY: "There is no room for more. Remove some shortcuts or folders first.",
    STALE: "The home screen was changed on another device. The new setup is shown now.",
    NO_SAVE: "The setup could not be saved. Is there room on the disk?",
    NO_HOST: "The address could not be found. Check that it is written correctly and that the device is on.",
    NOT_THERE: "No picture could be fetched from the address.",
    NOT_PICTURE: "This is not a picture that can be used. Use PNG, JPG, GIF, WebP or ICO.",
    TOO_BIG: "The picture is too large. It may take up 128 KB at most.",
    FORBIDDEN: "Pictures cannot be fetched from that address.",
    BUSY: "A picture is already being fetched. Wait a moment and try again.",
    MISSING: "The picture does not exist.",
}
