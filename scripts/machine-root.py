#!/usr/bin/python3 -I
"""Kiosk Warden "Server", root part. helper-version: 10

setup-machine.sh installs this file as /usr/local/sbin/kiosk-warden-machine (owned by root) and lets the kiosk user run it
without a password. The web UI asks it for things; it must never become a way to get root on the machine. Therefore:
  - every argument and every app description is checked here, nothing goes through a shell, no value can look like a flag;
  - apps never get privileged mode, extra capabilities (MKNOD, SETFCAP and NET_RAW are dropped), host pid, docker.sock,
    host folders other than their own under /srv/kiosk-apps/<id> (or exactly a folder root listed in machine.json, checked
    again before every start), or devices outside a short list;
  - only the root-owned catalog may add host mounts (from a fixed list) and files;
  - locked containers and images on keep_images are never touched;
  - long work runs as a job in its own systemd unit, one job per app at a time, and is rolled back after a crash;
  - "update" fetches a newer helper itself from the tagged release below; it never uses files the kiosk user can change;
  - standby apps and services only start when main_down_file clearly says the main server is down (if it is set),
    never by themselves after a reboot; only root itself may skip the check with "apps standby start --uanset".
  - "reserve" in machine.json only names units, addresses and paths, never a command; the copy's status file may be written
    by the kiosk user, so it is read as untrusted data and only its known fields are passed on.

Commands (one JSON line back, {"ok": true, ...} or {"ok": false, "error": "..."}; "<" = JSON on stdin):
  list | stats | hardware | catalog | recover [--boot] (--boot: only the boot unit)
  log docker|service|job NAME
  docker start|stop|restart NAME          service start|stop|restart UNIT          standby overtag|tilbage
  docker autostart|manual NAME (containers that were not made here: start with the machine, or only by hand)
  app install <  | app edit ID <  | app get|start|stop|restart|update|backup|backups|remove ID  | app restore ID FILE
  reserve status|takeover|giveback|hold|unhold | reserve test ID (background) | reserve run takeover|giveback|test [ID] (by systemd-run)
  apps standby start [--uanset]|stop (the same takeover and handback, but waits for the result; stop does nothing while held)   | data delete|restore NAME [ID]   | images clean   | job JOBID (run by systemd-run)
  update X.Y.Z (installs the helper, catalog and setup of that release when its helper is newer)
"""
import errno
import fcntl
import fnmatch
import hashlib
import http.client
import json
import os
import queue
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import urllib.request

HELPER_VERSION = 10
WITNESS_SECONDS = 2.0  # everything about asking the witness, with the retry
WITNESS_BYTES = 4096
WITNESS_CACHE_SECONDS = 8
WITNESS_MAX_AGE = 60  # an older "checked" from the witness says nothing about now
HELPER = "/usr/local/sbin/kiosk-warden-machine"
SOURCE = "https://raw.githubusercontent.com/MRDonnii/kiosk-warden/refs/tags/v{}/"
CONFIG = "/etc/kiosk-warden/machine.json"
APPS = "/etc/kiosk-warden/apps"
CATALOG = "/usr/local/share/kiosk-warden/apps.json"
DATA = "/srv/kiosk-apps"
STATE = "/var/lib/kiosk-warden"
BASH = "/usr/bin/bash"
STANDBY = "/etc/aihub-reserve.json"
DEV_ROOT = "/"
ROOT_UID = 0
VERIFY_SECONDS = 15
MAIN_DOWN_MAX_AGE = 300  # an older main_down_file counts as unknown
QUEUE_TIMEOUT = 60
CREATE_WAIT = 60
ANSWER_SECONDS = 300  # how long a standby service with a ready_address may take to answer
STOP_SECONDS = 330  # a virtual machine needs minutes to shut down
TEST_SECONDS = 1800
POLL = 1
DEAD_SECONDS = 300  # the main server answers, but its services have been silent this long: they count as dead
SERVICES_CACHE_SECONDS = 30
SERVICES_GAP = 900  # with nobody looking for longer than this, "silent all the time" cannot be said
PROGRAM_BYTES = 5_000_000
RUNTIME = "/run"
BOOT_ID = "/proc/sys/kernel/random/boot_id"
ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": "/root"}

NETWORK = "kiosk-apps"
LABEL = "kiosk-warden.app"
OLD = "_old"  # suffix of the previous container during an update; "_" can never be part of an app id
ALWAYS_LOCKED = ("aihub-reserve",)
ALWAYS_KEEP = ("aihub-reserve:*",)
# The only host mounts a catalog entry may add, always read-only. /run/dbus lets a container that runs as root control the
# machine through systemd, so the shipped catalog does not use it.
HOST_MOUNTS_OK = ("/run/dbus", "/run/udev")
KEEP_BACKUPS = 3
LOG_LINES = 200
LOG_BYTES = 200_000
STDIN_BYTES = 256_000

VERSION = re.compile(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}")
APP_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,120}\.service")
JOB_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{6}")
BACKUP = re.compile(r"[0-9]{8}-[0-9]{6}\.tar\.gz")
BACKUP_TMP = re.compile(r"\.[0-9]{8}-[0-9]{6}\.tar\.gz\.tmp")  # see work_backup
REMOVED = re.compile(r"[a-z0-9][a-z0-9-]{1,30}-[0-9]{8}-[0-9]{6}")
FOLDER = re.compile(r"[a-z0-9][a-z0-9_-]{0,30}")
CPATH = re.compile(r"(/[A-Za-z0-9_.@+-]+)+")
HPATH = re.compile(r"(/[A-Za-z0-9_.@+ -]+)+")
ENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
SECRET = re.compile(r"PASS|SECRET|TOKEN|KEY|PWD|AUTH|CREDENTIAL|PRIVATE|CERT", re.I)
DEVICE = re.compile(r"/dev/serial/by-id/[A-Za-z0-9_.+-]{1,200}|/dev/tty(USB|ACM)[0-9]{1,2}|/dev/dri")
SERIAL = re.compile(r"/dev/tty(USB|ACM)[0-9]{1,3}")
USER = re.compile(r"[0-9]{1,7}(:[0-9]{1,7})?")
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}:[0-9]{1,5}")
WEB_PATH = re.compile(r"/[A-Za-z0-9._~/-]{0,100}")
FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
TZ = re.compile(r"[A-Za-z0-9_+-]{1,32}(/[A-Za-z0-9_+-]{1,32}){0,2}")
_PART = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*(?::[0-9]{1,5})?/"
IMAGE = re.compile(rf"(?:{_HOST})?{_PART}(?:/{_PART})*(?::[A-Za-z0-9_][A-Za-z0-9_.-]{{0,127}})?(?:@sha256:[a-f0-9]{{64}})?")

FIELDS = ("id", "name", "image", "catalog", "mode", "order", "network", "ports", "folders", "env", "devices", "memory_mb",
          "web_port", "web_path", "user")
INFO_FIELDS = ("state", "status", "image_id", "size", "running", "job", "conflict", "started")
# Published ports that are not a web page, so the page offers no "open" button for them.
NOT_WEB = {21, 22, 25, 53, 110, 143, 465, 587, 993, 995, 1883, 3306, 5432, 6379, 8883, 27017}
HTTP_FIRST = {80, 3000, 5000, 8080, 8123}  # the likely web page when a container publishes several ports
HTTPS = {443, 8443, 9443}
BUSY = "Appen er i gang med noget andet. Vent til det er færdigt."


class Refused(Exception):
    """The answer the web UI shows."""


# ---------------------------------------------------------------- small tools

def run(args, timeout=20, merge=True, log=None):
    try:
        done = subprocess.run(args, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT if merge else subprocess.DEVNULL, timeout=timeout, check=False)
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, "Svarede ikke i tide"
    out = done.stdout.decode("utf-8", "replace")
    if log:
        log.write(out[-20_000:])
        log.flush()
    return done.returncode, out


def last_line(out, fallback):
    return (out.strip().splitlines() or [fallback])[-1][:300]


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def atomic_write(path, text, mode=0o600):
    folder = os.path.dirname(path)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def trusted_json(path):
    """Only a regular file that belongs to root and that nobody else may change is used."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return {}
    with os.fdopen(fd, encoding="utf-8") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != ROOT_UID or info.st_mode & 0o022:
            return {}
        try:
            data = json.load(fh)
        except ValueError:
            return {}
    return data if isinstance(data, dict) else {}


def private_dir(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != ROOT_UID:
        raise Refused(f"{path} er ikke en mappe, der tilhører root")
    if info.st_mode & 0o077:
        os.chmod(path, 0o700)
    return path


def state_dir(name):
    private_dir(STATE)
    return private_dir(os.path.join(STATE, name))


def open_dir(base, *parts, create=False, mode=0o700, owner=None):
    """Opens base/parts without ever following a symlink; creates missing parts when asked."""
    fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, mode, dir_fd=fd)
                    made = True
                except FileExistsError:
                    made = False
            try:
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise Refused(f"Mappen {part} er en genvej eller en fil. Det er ikke tilladt.") from None
                raise
            os.close(fd)
            fd = nfd
            if create and made:
                os.fchmod(fd, mode)
                if owner and part == parts[-1]:
                    os.fchown(fd, *owner)
        return fd
    except BaseException:
        os.close(fd)
        raise


def data_root():
    private_dir(DATA)
    return DATA


def tree_size(path):
    total = 0
    for top, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(top, name)).st_size
            except OSError:
                pass
    return total


def free_gb(path):
    return shutil.disk_usage(path).free / 1e9


class Lock:
    """flock on /var/lib/kiosk-warden/locks/<name>.lock; `got` is False when it could not be taken in time."""

    def __init__(self, name, wait):
        self.path = os.path.join(state_dir("locks"), f"{name}.lock")
        self.wait = wait
        self.fd = None
        self.got = False

    def __enter__(self):
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.got = True
                return self
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    return self
                time.sleep(0.1)

    def __exit__(self, *exc):
        os.close(self.fd)


# ---------------------------------------------------------------- configuration and catalog

def configured(raw, key):
    """[(unit, name, may be stopped)] in the order of the file; anything malformed is left out."""
    rows = raw.get(key)
    if not isinstance(rows, list):
        return []
    return [(r["unit"], str(r.get("name") or r["unit"])[:80], r.get("stop") is True)
            for r in rows if isinstance(r, dict) and isinstance(r.get("unit"), str) and UNIT.fullmatch(r["unit"])]


def standby_units(raw):
    """[{unit, name, order}] from standby_services; anything malformed is left out."""
    rows = raw.get("standby_services")
    found = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and isinstance(r.get("unit"), str) and UNIT.fullmatch(r["unit"]):
            order = r.get("order", 100)
            found.append({"unit": r["unit"], "name": str(r.get("name") or r["unit"])[:80],
                          "order": order if isinstance(order, int) and not isinstance(order, bool) else 100})
    return found


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_reserve(raw):
    """{app id or unit: its fields} from "reserve"; anything wrong gives {"bad": True}, which blocks the start and is shown."""
    rows = raw.get("reserve")
    taken = {r[0] for r in configured(raw, "services")} | {u["unit"] for u in standby_units(raw)}
    path = lambda v: isinstance(v, str) and HPATH.fullmatch(v) and os.path.normpath(v) == v
    address = lambda v: isinstance(v, str) and ADDRESS.fullmatch(v) and 0 < int(v.rsplit(":", 1)[1]) < 65536
    good = {"copy_file": path, "path": path, "main_address": address, "ready_address": address,
            "copy_max_hours": lambda v: number(v) and 0 < v < 1e6,
            "ready_seconds": lambda v: type(v) is int and 0 < v <= 900,
            "test_unit": lambda v: isinstance(v, str) and UNIT.fullmatch(v) and v not in taken and not v.startswith("kiosk-warden-")}
    found = {}
    for name, row in rows.items() if isinstance(rows, dict) else [("reserve (machine.json)", None)] if rows is not None else []:
        fine = (APP_ID.fullmatch(name) or UNIT.fullmatch(name)) and isinstance(row, dict) and \
            all(k in good and good[k](v) for k, v in row.items()) and not ("ready_address" in row and not UNIT.fullmatch(name))
        found[name] = row if fine else {"bad": True}
    return found


def load_witness(raw):
    """"reserve_witness": None when not set, else {name, address}; anything wrong adds "bad", which is shown."""
    row = raw.get("reserve_witness")
    if row is None:
        return None
    row = row if isinstance(row, dict) else {"bad": True}
    name, address = row.get("name"), row.get("address")
    named = isinstance(name, str) and 0 < len(name) <= 40 and name.isprintable() and bool(name.strip())
    fine = named and set(row) == {"name", "address"} and isinstance(address, str) and ADDRESS.fullmatch(address) and \
        0 < int(address.rsplit(":", 1)[1]) < 65536
    return {"name": name, "address": address} if fine else {"name": name if named else "Dommeren", "bad": True}


def load_conf():
    raw = trusted_json(CONFIG)
    strings = lambda key: [str(v) for v in raw.get(key) or [] if isinstance(v, str)] if isinstance(raw.get(key), list) else []
    host_paths = []
    for row in raw.get("host_paths") or [] if isinstance(raw.get("host_paths"), list) else []:
        path, rw = (row, False) if isinstance(row, str) else (row.get("path"), row.get("rw") is True) if isinstance(row, dict) else (None, False)
        if isinstance(path, str) and HPATH.fullmatch(path) and os.path.normpath(path) == path and path != "/":
            host_paths.append((path, rw))
    min_free = raw.get("min_free_gb", 5)
    down = raw.get("main_down_file")
    return {"raw": raw, "broken": not raw and os.path.lexists(CONFIG) and read_text(CONFIG).strip() != "{}",
            "locked": {n.lower() for n in ALWAYS_LOCKED} | {n.lower() for n in strings("locked_containers")},
            "keep": list(ALWAYS_KEEP) + strings("keep_images"),
            "min_free_gb": float(min_free) if isinstance(min_free, (int, float)) and not isinstance(min_free, bool) and min_free >= 0 else 5.0,
            "allow_custom": raw.get("allow_custom", True) is not False,
            "custom_host_network": raw.get("custom_host_network") is True,
            "host_paths": host_paths, "reserve": load_reserve(raw), "witness": load_witness(raw),
            "main_down_file": down if isinstance(down, str) and down.startswith("/") else "",
            **load_places(raw, min_free)}


def is_locked(conf, name):
    base = name[:-len(OLD)] if name.endswith(OLD) else name
    return name.lower() in conf["locked"] or base.lower() in conf["locked"]


def keep_image(conf, refs):
    for ref in refs:
        short = ref
        for prefix in ("docker.io/", "index.docker.io/", "registry-1.docker.io/", "library/"):
            short = short[len(prefix):] if short.lower().startswith(prefix) else short
        if any(fnmatch.fnmatchcase(r, pat) for pat in conf["keep"] for r in (ref, short)):
            return True
    return False


def split_image(ref):
    name, _, digest = ref.partition("@")
    slash, colon = name.rfind("/"), name.rfind(":")
    return (name[:colon], name[colon + 1:], digest) if colon > slash else (name, "", digest)


def good_image(ref):
    if not isinstance(ref, str) or len(ref) > 255 or not IMAGE.fullmatch(ref):
        return False
    _, tag, digest = split_image(ref)
    return bool(tag or digest)


def load_catalog():
    raw = trusted_json(CATALOG)
    out = {}
    for entry in raw.get("apps") or [] if isinstance(raw.get("apps"), list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not APP_ID.fullmatch(entry["id"]):
            continue
        if not good_image(entry.get("image")):
            continue
        folders = {f.get("name") for f in entry.get("folders") or [] if isinstance(f, dict)}
        mounts = [{"host": m["host"], "path": m["host"]} for m in entry.get("host_mounts") or []
                  if isinstance(m, dict) and m.get("host") in HOST_MOUNTS_OK and m.get("path", m.get("host")) == m.get("host")]
        files = [{"folder": f["folder"], "name": f["name"], "content": f["content"], "mode": int(f.get("mode", 0o644)) & 0o777,
                  "owner": f.get("owner") or ""}
                 for f in entry.get("files") or []
                 if isinstance(f, dict) and f.get("folder") in folders and isinstance(f.get("name"), str)
                 and FILE_NAME.fullmatch(f["name"]) and isinstance(f.get("content"), str) and len(f["content"]) <= 65_536
                 and isinstance(f.get("mode", 0), int) and (not f.get("owner") or isinstance(f["owner"], str) and USER.fullmatch(f["owner"]))]
        required = [k for k in entry.get("required_env") or [] if isinstance(k, str) and ENV_KEY.fullmatch(k)]
        out[entry["id"]] = {**{k: entry[k] for k in FIELDS if k in entry and k != "catalog"},
                            "catalog": entry["id"], "description": str(entry.get("description", ""))[:500],
                            "note": str(entry.get("note", ""))[:2000], "host_mounts": mounts, "files": files,
                            "required_env": required, "net_raw": entry.get("net_raw") is True,
                            "ask": [str(a) for a in entry.get("ask") or [] if isinstance(a, str)]}
    return out


# ---------------------------------------------------------------- app descriptions

def spec_path(app):
    return os.path.join(APPS, f"{app}.json")


def read_spec(app):
    if not APP_ID.fullmatch(app):
        return None
    data = trusted_json(spec_path(app))
    return data if data.get("id") == app else None


def all_specs():
    try:
        names = sorted(os.listdir(APPS))
    except OSError:
        return []
    return [s for s in (read_spec(n[:-5]) for n in names if n.endswith(".json")) if s]


def write_spec(spec):
    private_dir(APPS)  # its parent stays readable: the web UI reads machine.json there
    atomic_write(spec_path(spec["id"]), json.dumps(spec, ensure_ascii=False, indent=2) + "\n")


def hide_secrets(spec):
    env = {k: (None if SECRET.search(k) else v) for k, v in (spec.get("env") or {}).items()}
    return {**spec, "env": env}


def whole_number(value, low, high, what, allow_none=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise Refused(f"{what} skal være et helt tal mellem {low} og {high}")
    return value


def plain_text(value, what, limit):
    if not isinstance(value, str) or len(value) > limit or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise Refused(f"{what} er ikke gyldig")
    return value


def build_spec(raw, conf, catalog, old=None):
    """The description the user sent, merged with the catalog entry or the old description, checked field by field."""
    if not isinstance(raw, dict):
        raise Refused("Beskrivelsen skal være et JSON-objekt")
    for key in raw:
        if key not in FIELDS and key not in INFO_FIELDS:
            raise Refused(f"Feltet \"{str(key)[:40]}\" er ikke tilladt")
    raw = {k: v for k, v in raw.items() if k in FIELDS}
    entry = None
    if old:
        if raw.get("id", old["id"]) != old["id"] or raw.get("catalog", old.get("catalog")) != old.get("catalog"):
            raise Refused("Navn og katalog kan ikke ændres. Fjern appen og installér den igen.")
        entry = catalog.get(old["catalog"]) if old.get("catalog") else None
        env = dict(raw.get("env") or {}) if isinstance(raw.get("env", {}), dict) else raw.get("env")
        if isinstance(env, dict):
            for key, value in list(env.items()):
                if value is None and key in (old.get("env") or {}):
                    env[key] = old["env"][key]
        spec = {**old, **raw, "env": env if "env" in raw else old.get("env", {})}
    elif raw.get("catalog") is not None:
        entry = catalog.get(raw["catalog"]) if isinstance(raw["catalog"], str) else None
        if not entry:
            raise Refused("Appen findes ikke i kataloget")
        base = {k: entry[k] for k in FIELDS if k in entry}
        env = {**(entry.get("env") or {}), **(raw.get("env") or {})} if isinstance(raw.get("env", {}), dict) else raw.get("env")
        spec = {**base, **raw, "catalog": entry["catalog"], "env": env}
        spec.setdefault("id", entry["catalog"])
    else:
        if not conf["allow_custom"]:
            raise Refused("Egne apps er slået fra på denne maskine")
        spec = {**raw, "catalog": None}
    if spec.get("id") in conf["reserve"] and spec.get("mode", "always") != "standby":
        raise Refused("Appen er en del af reserven og skal blive ved med at være det.")
    return check_spec(spec, conf, entry)


def check_spec(spec, conf, entry):
    out = {}
    app = spec.get("id")
    if not isinstance(app, str) or not APP_ID.fullmatch(app):
        raise Refused("Navnet (id) må kun have små bogstaver, tal og bindestreg (2-31 tegn)")
    if is_locked(conf, app):
        raise Refused("Navnet er låst, fordi en anden tjeneste bruger det")
    out["id"] = app
    out["name"] = plain_text(spec.get("name") or app, "Navnet", 60)
    if not good_image(spec.get("image")):
        raise Refused("Billedet (image) er ikke gyldigt. Skriv fx navn:version")
    if keep_image(conf, [spec["image"]]):
        raise Refused("Det billede er låst og kan ikke bruges af en app")
    if entry and split_image(spec["image"])[0] != split_image(entry["image"])[0]:
        raise Refused("En app fra kataloget kan kun skifte version, ikke billede")
    out["image"] = spec["image"]
    out["catalog"] = spec.get("catalog") if entry else None
    if spec.get("mode", "always") not in ("always", "manual", "standby"):
        raise Refused("Ukendt starttype")
    out["mode"] = spec.get("mode", "always")
    out["order"] = whole_number(spec.get("order", 100), 0, 9999, "Rækkefølgen")
    if spec.get("network", "bridge") not in ("bridge", "host"):
        raise Refused("Ukendt netværk")
    out["network"] = spec.get("network", "bridge")
    if out["network"] == "host" and (entry or {}).get("network") != "host" and not conf.get("custom_host_network"):
        raise Refused("Kun apps fra kataloget må dele netværk med maskinen")

    ports, seen = [], set()
    rows = spec.get("ports") or []
    if not isinstance(rows, list) or len(rows) > 20:
        raise Refused("For mange porte")
    if rows and out["network"] == "host":
        raise Refused("Porte bruges ikke, når appen deler netværk med maskinen")
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"host", "container", "proto"}:
            raise Refused("En port er ikke gyldig")
        proto = row.get("proto", "tcp")
        if proto not in ("tcp", "udp"):
            raise Refused("En port skal være tcp eller udp")
        port = {"host": whole_number(row.get("host"), 1, 65535, "Porten"),
                "container": whole_number(row.get("container", row.get("host")), 1, 65535, "Porten"), "proto": proto}
        if (port["host"], proto) in seen:
            raise Refused(f"Porten {port['host']} står der to gange")
        seen.add((port["host"], proto))
        ports.append(port)
    out["ports"] = ports

    folders, targets = [], []
    rows = spec.get("folders") or []
    if not isinstance(rows, list) or len(rows) > 10:
        raise Refused("For mange mapper")
    reserved = [m["path"] for m in (entry or {}).get("host_mounts", [])]
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"name", "path", "ro", "host"}:
            raise Refused("En mappe er ikke gyldig")
        name, path = row.get("name"), row.get("path")
        if not isinstance(name, str) or not FOLDER.fullmatch(name) or name in {f["name"] for f in folders}:
            raise Refused("Et mappenavn må kun have små bogstaver, tal, - og _ og skal være unikt")
        if not isinstance(path, str) or not CPATH.fullmatch(path) or len(path) > 200 or \
                any(p in (".", "..") for p in path.split("/")) or path in ("/",) or \
                any(path == p or path.startswith(p + "/") for p in ("/proc", "/sys", "/dev", "/run/docker.sock", "/var/run")):
            raise Refused(f"Stien inde i appen er ikke tilladt: {str(path)[:80]}")
        for other in targets + reserved:
            if path == other or path.startswith(other + "/") or other.startswith(path + "/"):
                raise Refused("To mapper må ikke ligge inden i hinanden")
        targets.append(path)
        folder = {"name": name, "path": path, "ro": row.get("ro") is True}
        if row.get("host") is not None:
            folder["host"], rw = host_folder(conf, row["host"])
            folder["ro"] = folder["ro"] or not rw
            check_mount(folder)
        folders.append(folder)
    out["folders"] = folders

    env = spec.get("env") or {}
    if not isinstance(env, dict) or len(env) > 60:
        raise Refused("For mange indstillinger (env)")
    clean = {}
    for key, value in env.items():
        if not isinstance(key, str) or not ENV_KEY.fullmatch(key):
            raise Refused(f"Navnet på en indstilling er ikke gyldigt: {str(key)[:40]}")
        if value is None:
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = str(value)
        if not isinstance(value, str) or len(value) > 4096 or any(c in value for c in "\x00\n\r"):
            raise Refused(f"Værdien af {key} er ikke gyldig (ingen linjeskift)")
        clean[key] = value
    for key in (entry or {}).get("required_env", []):
        if not clean.get(key):
            raise Refused(f"{key} skal udfyldes")
    out["env"] = clean

    devices = spec.get("devices") or []
    if not isinstance(devices, list) or len(devices) > 8:
        raise Refused("For mange enheder")
    for dev in devices:
        if not isinstance(dev, str) or not DEVICE.fullmatch(dev) or devices.count(dev) > 1:
            raise Refused(f"Enheden er ikke tilladt: {str(dev)[:80]}")
    out["devices"] = list(devices)
    out["memory_mb"] = whole_number(spec.get("memory_mb"), 32, 262_144, "Hukommelse (MB)", allow_none=True)
    out["web_port"] = whole_number(spec.get("web_port"), 1, 65535, "Webporten", allow_none=True)
    web_path = spec.get("web_path") or ""
    if web_path and (not isinstance(web_path, str) or not WEB_PATH.fullmatch(web_path)):
        raise Refused("Webstien er ikke gyldig")
    out["web_path"] = web_path
    user = spec.get("user") or ""
    if user and (not isinstance(user, str) or not USER.fullmatch(user)):
        raise Refused("Brugeren skal skrives som tal, fx 1000:1000")
    out["user"] = user
    return out


def host_folder(conf, path):
    """Exactly a host folder root listed in machine.json: no folder inside it (an app could swap that for a symlink),
    no overlap with another listed folder, no symlinks, and only root can change the folders on the way to it."""
    if not isinstance(path, str) or not HPATH.fullmatch(path) or os.path.normpath(path) != path:
        raise Refused("Værtsmappen er ikke gyldig")
    rw = next((rw for allowed, rw in conf["host_paths"] if allowed == path), None)
    if rw is None:
        if any(path.startswith(allowed + "/") for allowed, _ in conf["host_paths"]):
            raise Refused("Kun selve den tilladte værtsmappe kan bruges, ikke en mappe inden i den")
        raise Refused("Værtsmappen er ikke på listen over tilladte mapper")
    if any(other.startswith(path + "/") or path.startswith(other + "/") for other, _ in conf["host_paths"]):
        raise Refused("Værtsmappen overlapper en anden tilladt mappe i machine.json")
    if os.path.realpath(path) != path or not os.path.isdir(path):
        raise Refused("Værtsmappen findes ikke eller går gennem en genvej")
    data = os.path.realpath(DATA)
    if path == data or path.startswith(data + "/") or data.startswith(path + "/"):
        raise Refused("Værtsmappen må ikke ligge i appdata")
    if not root_only_path(path):
        raise Refused("Værtsmappen ligger i en mappe, som andre end root kan ændre")
    return path, rw


def root_only_path(path):
    """Every folder above path belongs to root and nobody else can rename what is in it (sticky only for root's own)."""
    parent = "/"
    for part in path.strip("/").split("/"):
        here, child = os.lstat(parent), os.lstat(os.path.join(parent, part))
        if not stat.S_ISDIR(here.st_mode) or here.st_uid not in (0, ROOT_UID) or not stat.S_ISDIR(child.st_mode):
            return False
        if here.st_mode & 0o022 and not (here.st_mode & stat.S_ISVTX and child.st_uid in (0, ROOT_UID)):
            return False
        parent = os.path.join(parent, part)
    return True


def check_mount(folder):
    """A writable host folder must not be able to hold a setuid program or a device file that works on the machine."""
    need = os.ST_NOSUID | os.ST_NODEV
    if not folder["ro"] and os.statvfs(folder["host"]).f_flag & need != need:
        raise Refused(f"Appen må ikke skrive i {folder['host']}, fordi drevet ikke er monteret med nosuid og nodev. "
                      "Ret monteringen, eller gør mappen skrivebeskyttet for appen.")


def check_host_folders(conf, spec):
    for folder in (spec or {}).get("folders", []):
        if folder.get("host"):
            host_folder(conf, folder["host"])
            check_mount(folder)


def start_app(conf, app, cid, log=None, verb="start", fallback="Appen kunne ikke starte"):
    """Every start of an existing app container goes through here, so its host folders are checked again first."""
    check_host_folders(conf, read_spec(app))
    docker_ok(verb, cid, timeout=180, log=log, fallback=fallback)


def device_path(dev):
    return os.path.join(DEV_ROOT, dev.lstrip("/"))


def check_devices(spec):
    for dev in spec["devices"]:
        real = device_path(dev)
        if not os.path.exists(real):
            raise Refused(f"Enheden {dev} findes ikke. Er den sat i?")
        if dev.startswith("/dev/serial/"):
            target = "/" + os.path.relpath(os.path.realpath(real), os.path.realpath(DEV_ROOT))
            if not SERIAL.fullmatch(target):
                raise Refused(f"Enheden {dev} peger ikke på en seriel USB-enhed")


def port_busy(port, proto):
    kind = socket.SOCK_STREAM if proto == "tcp" else socket.SOCK_DGRAM
    for family, addr in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        try:
            sock = socket.socket(family, kind)
        except OSError:
            continue
        try:
            if proto == "tcp":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((addr, port))
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                return True
        finally:
            sock.close()
    return False


def check_ports(spec, conf, items, old=None):
    """Refuses ports in use by the machine, by another container or by another app (also a stopped one)."""
    mine = {(p["host"], p["proto"]) for p in (old or {}).get("ports", [])}
    wanted = [(p["host"], p["proto"]) for p in spec["ports"]]
    if spec["network"] == "host" and spec["web_port"] and (not old or old.get("web_port") != spec["web_port"]):
        wanted.append((spec["web_port"], "tcp"))
    taken = {}
    for other in all_specs():
        if other["id"] != spec["id"]:
            for p in other.get("ports", []):
                taken[(p["host"], p["proto"])] = other["name"]
            if other.get("network") == "host" and other.get("web_port"):
                taken[(other["web_port"], "tcp")] = other["name"]
    for c in items:
        if c["app"] != spec["id"]:
            for port in c["ports"]:
                taken.setdefault(port, c["name"])
    for port, proto in wanted:
        if (port, proto) in taken:
            raise Refused(f"Porten {port} bruges allerede af {taken[(port, proto)]}")
        if (port, proto) not in mine and port_busy(port, proto):
            raise Refused(f"Porten {port} er allerede i brug på maskinen")


# ---------------------------------------------------------------- docker

def docker(*args, timeout=60, log=None, merge=True):
    return run(["docker", *args], timeout=timeout, log=log, merge=merge)


def docker_ok(*args, timeout=60, log=None, fallback="Docker kunne ikke udføre det"):
    code, out = docker(*args, timeout=timeout, log=log)
    if code == 127:
        raise Refused("Docker er ikke installeret")
    if code:
        raise Refused(last_line(out, fallback))
    return out


def _container(raw):
    config, state, host = raw.get("Config") or {}, raw.get("State") or {}, raw.get("HostConfig") or {}
    ports, web = set(), []
    for key, binds in (host.get("PortBindings") or {}).items():
        inside, _, proto = key.partition("/")
        for bind in binds or []:
            if str(bind.get("HostPort", "")).isdigit():
                ports.add((int(bind["HostPort"]), proto))
                if proto == "tcp" and inside.isdigit() and int(inside) not in NOT_WEB and not str(bind.get("HostIp") or "").startswith(("127.", "::1")):
                    web.append((0 if int(inside) in HTTP_FIRST else 1 if int(inside) in HTTPS else 2, int(bind["HostPort"])))
    return {"id": str(raw.get("Id", "")), "name": str(raw.get("Name", "")).lstrip("/"), "image": str(config.get("Image", "")),
            "image_id": str(raw.get("Image", "")), "app": (config.get("Labels") or {}).get(LABEL),
            "state": str(state.get("Status", "")), "running": state.get("Running") is True,
            "health": (state.get("Health") or {}).get("Status") or None,
            "started": str(state.get("StartedAt", "")), "restarts": raw.get("RestartCount", 0), "ports": sorted(ports),
            "web_port": min(web)[1] if web else None, "web_https": bool(web) and min(web)[0] == 1, "exit_code": state.get("ExitCode"),
            "autostart": (host.get("RestartPolicy") or {}).get("Name") in ("always", "unless-stopped"),
            "folders": [{"host": str(m.get("Source") or m.get("Name") or ""), "path": str(m.get("Destination", "")), "ro": m.get("RW") is False}
                        for m in raw.get("Mounts") or [] if isinstance(m, dict)]}


def containers():
    """All containers, or None when docker is not installed. Raises Refused when docker does not answer."""
    for _ in range(2):  # inspect also fails when a container was removed since ps, so look once more
        code, out = docker("ps", "-aq", "--no-trunc", merge=False)
        if code == 127:
            return None
        if code:
            break
        ids = out.split()
        if not ids:
            return []
        code, out = docker("inspect", "--type", "container", *ids, merge=False)
        if code == 124:
            break
        if not code:
            try:
                return [_container(r) for r in json.loads(out) if isinstance(r, dict)]
            except ValueError:
                break
    raise Refused("Docker svarer ikke")


def need_containers():
    items = containers()
    if items is None:
        raise Refused("Docker er ikke installeret")
    return items


def ours(app, items, name=None):
    """The app's container (or its previous one); refuses a container with that name that belongs to someone else."""
    name = name or app
    for c in items:
        if c["name"] == name:
            if c["app"] != app:
                raise Refused(f"Containeren {name} tilhører ikke appen. Den bliver ikke rørt.")
            return c
    return None


def image_info(ref):
    code, out = docker("image", "inspect", ref, merge=False)
    if code:
        return None
    try:
        row = json.loads(out)[0]
    except (ValueError, IndexError, KeyError):
        return None
    return {"id": str(row.get("Id", "")), "tags": [str(t) for t in row.get("RepoTags") or []], "size": row.get("Size", 0)}


def docker_free():
    code, out = docker("info", "--format", "{{.DockerRootDir}}", merge=False)
    path = out.strip() if not code and out.strip().startswith("/") else "/"
    return free_gb(path if os.path.isdir(path) else "/")


def remember_image(image_id, ref):
    path = os.path.join(STATE, "images.json")
    data = read_json(path)
    data.setdefault("images", {})[image_id] = ref
    atomic_write(path, json.dumps(data, indent=1) + "\n")


def pull(conf, image, job, required):
    """Fetches the image; checks free space before and after. Returns the local image id."""
    free = docker_free()
    if free < conf["min_free_gb"]:
        raise Refused(f"Der er kun {free:.1f} GB ledig plads. Der skal være mindst {conf['min_free_gb']:g} GB.")
    before = image_info(image)
    job.step("Henter programmet")
    code, out = docker("pull", image, timeout=3600, log=job.log)
    after = image_info(image)
    if after and (keep_image(conf, after["tags"]) or after["id"] in {c["image_id"] for c in need_containers() if is_locked(conf, c["name"])}):
        raise Refused("Det billede er låst og kan ikke bruges af en app")
    if code or not after:
        if required or not after:
            raise Refused("Programmet kunne ikke hentes: " + last_line(out, "ukendt fejl"))
        job.say("Kunne ikke hente en ny version; bruger den, der allerede er her")
        return after["id"]
    if not before or before["id"] != after["id"]:
        remember_image(after["id"], image)  # an image that was already here is not ours to clean up
    if docker_free() < conf["min_free_gb"]:
        if (not before or before["id"] != after["id"]) and not keep_image(conf, after["tags"]) and \
                after["id"] not in {c["image_id"] for c in need_containers()}:
            docker("image", "rm", after["id"], log=job.log)
        raise Refused(f"Der blev for lidt plads efter hentningen. Der skal være mindst {conf['min_free_gb']:g} GB ledig.")
    return after["id"]


def timezone():
    try:
        with open("/etc/timezone", encoding="utf-8") as fh:
            name = fh.read().strip()
    except OSError:
        link = os.path.realpath("/etc/localtime")
        name = link.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in link else "UTC"
    return name if TZ.fullmatch(name) else "UTC"


def create(spec, entry, job):
    """docker create from a checked description. Env goes through a 0600 file, never the command line."""
    app = spec["id"]
    args = ["create", "--name", app, "--label", f"{LABEL}={app}", "--security-opt", "no-new-privileges=true",
            "--log-driver", "json-file", "--log-opt", "max-size=10m", "--log-opt", "max-file=3",
            "--restart", "unless-stopped" if spec["mode"] == "always" else "no",
            "--network", NETWORK if spec["network"] == "bridge" else "host"]
    if not (entry or {}).get("net_raw"):
        args += ["--cap-drop", "NET_RAW"]
    args += ["--cap-drop", "MKNOD", "--cap-drop", "SETFCAP"]  # no device files or file capabilities in host folders
    for port in spec["ports"]:
        args += ["--publish", f"{port['host']}:{port['container']}/{port['proto']}"]
    for folder in spec["folders"]:
        source = folder.get("host") or os.path.join(DATA, app, folder["name"])
        args += ["--mount", f"type=bind,source={source},target={folder['path']}" + (",readonly" if folder["ro"] else "")]
    for mount in (entry or {}).get("host_mounts", []):
        args += ["--mount", f"type=bind,source={mount['host']},target={mount['path']},readonly"]
    for dev in spec["devices"]:
        args += ["--device", f"{dev}:{dev}"]
    if spec["memory_mb"]:
        args += ["--memory", f"{spec['memory_mb']}m"]
    if spec["user"]:
        args += ["--user", spec["user"]]
    env = {"TZ": timezone(), **spec["env"]}
    tmp = state_dir("tmp")
    path = os.path.join(tmp, f"{app}-{secrets.token_hex(6)}.env")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("".join(f"{k}={v}\n" for k, v in env.items()))
        docker_ok(*args, "--env-file", path, spec["image"], log=job.log, fallback="Containeren kunne ikke oprettes")
    finally:
        os.unlink(path)


def ensure_network(spec, job):
    if spec["network"] == "bridge" and docker("network", "inspect", NETWORK, merge=False)[0]:
        docker_ok("network", "create", "--label", f"{LABEL}=network", NETWORK, log=job.log)


def owner_ids(user):
    if not user:
        return None
    uid = int(user.split(":")[0])
    return uid, int(user.split(":")[1]) if ":" in user else uid


def ensure_dirs(spec, entry):
    """/srv/kiosk-apps/<id>/<folder> as real directories (no symlinks), then the catalog's files when they are missing."""
    owner = owner_ids(spec["user"])
    os.close(open_dir(data_root(), spec["id"], create=True, mode=0o700))
    for folder in spec["folders"]:
        if not folder.get("host"):
            os.close(open_dir(data_root(), spec["id"], folder["name"], create=True, mode=0o755, owner=owner))
    for item in (entry or {}).get("files", []):
        if item["folder"] not in {f["name"] for f in spec["folders"] if not f.get("host")}:
            continue
        dfd = open_dir(data_root(), spec["id"], item["folder"])
        try:
            fd = os.open(item["name"], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, item["mode"], dir_fd=dfd)
        except FileExistsError:
            continue
        finally:
            os.close(dfd)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(item["content"])
            os.fchmod(fh.fileno(), item["mode"])
            if item.get("owner"):
                os.fchown(fh.fileno(), *owner_ids(item["owner"]))


def running_ok(app):
    time.sleep(VERIFY_SECONDS)
    c = next((c for c in need_containers() if c["name"] == app), None)
    return bool(c and c["running"] and not c["restarts"])


def remove_container(c, job=None):
    docker("rm", "-f", c["id"], timeout=120, log=job.log if job else None)


# ---------------------------------------------------------------- jobs

class Job:
    def __init__(self, data):
        self.data = data
        self.log = open(job_file(data["id"], ".log"), "a", encoding="utf-8")

    def save(self, **changes):
        self.data.update(changes)
        save_job(self.data)

    def say(self, text):
        self.log.write(f"{time.strftime('%H:%M:%S')} {text}\n")
        self.log.flush()

    def step(self, text):
        self.say(text)
        self.save(step=text)


class Quiet:
    """Stands in for a Job when a command runs directly (recovery, standby)."""
    log = None

    def say(self, text):
        pass

    step = say


def job_file(jid, ext=".json"):
    return os.path.join(state_dir("jobs"), jid + ext)


def save_job(job):
    atomic_write(job_file(job["id"]), json.dumps(job, ensure_ascii=False) + "\n")


def read_job(jid):
    return read_json(job_file(jid)) if JOB_ID.fullmatch(jid) else {}


def all_jobs():
    folder = state_dir("jobs")
    rows = [read_json(os.path.join(folder, n)) for n in os.listdir(folder) if n.endswith(".json") and JOB_ID.fullmatch(n[:-5])]
    return sorted((r for r in rows if r.get("id")), key=lambda r: r["id"], reverse=True)


def prune_jobs():
    done = [j for j in all_jobs() if j.get("state") in ("ok", "failed")]
    for job in done[50:]:
        for ext in (".json", ".log", ".spec"):
            try:
                os.unlink(job_file(job["id"], ext))
            except FileNotFoundError:
                pass


def settle_app(conf, app, held):
    """Marks dead jobs of an app as failed and rolls back what they left. The caller holds the app's lock when held=True."""
    if not held:
        with Lock(app, 0) as lock:
            if lock.got:
                settle_app(conf, app, True)
        return
    for job in all_jobs():
        if job.get("app") != app or job.get("state") not in ("queued", "running"):
            continue
        if job["state"] == "running" or time.time() - job.get("t", 0) > QUEUE_TIMEOUT:
            job.update(state="failed", finished=now(),
                       error="Jobbet blev afbrudt (fx af en genstart). Det, der var gjort, er rullet tilbage." if job["state"] == "running"
                       else "Jobbet startede ikke")
            save_job(job)
            try:
                recover_app(conf, job)
            except Refused as exc:
                job["error"] += f" Oprydning: {exc}"
                save_job(job)
    job = half_swapped(all_jobs()).get(app)
    if job:
        try:
            finish_swap_back(conf, job)
        except Refused:
            pass  # Docker does not answer yet; it is tried again next time


def half_swapped(jobs):
    """{app: job} where the app's newest job failed in the middle of a swap, so its previous container may still be set aside."""
    newest = {}
    for job in jobs:
        newest.setdefault(job.get("app"), job)
    return {app: job for app, job in newest.items()
            if job.get("what") in APP_JOBS and job.get("state") == "failed" and job.get("phase") == "swap"}


def finish_swap_back(conf, job):
    app = job["app"]
    if ours(app, need_containers(), app + OLD):
        try:
            recover_app(conf, job)
        except Refused as exc:
            if ours(app, need_containers(), app + OLD):
                raise
            job["error"] = f"{job.get('error') or ''} Oprydning: {exc}".strip()
    job["phase"] = None
    save_job(job)


def settle_all(conf, modules_only=False):
    """modules_only: leave the app jobs for later, for when docker cannot be asked. The modules' jobs do not need it."""
    jobs = all_jobs()
    busy = {j.get("app") for j in jobs if j.get("state") in ("queued", "running")
            and not (modules_only and j.get("what") in APP_JOBS)}
    if not modules_only:  # putting a half swapped app back needs docker too
        busy |= set(half_swapped(jobs))
    for app in busy:
        if isinstance(app, str) and JOB_APP.fullmatch(app):
            settle_app(conf, app, False)
            settle_app(conf, app, False)


def recover_app(conf, job):
    """Undoes what a job that died halfway left behind (power cut, kill). Never touches containers that are not the app's."""
    if job.get("what") not in APP_JOBS:
        return recover_other(conf, job)
    app, phase = job["app"], job.get("phase")
    items = containers() or []
    new, old = ours(app, items), ours(app, items, app + OLD)
    if old:
        if phase == "committed" and new:
            remove_container(old)
        else:
            if new:
                remove_container(new)
            docker_ok("rename", old["id"], app)
            new = old
    if job.get("what") == "install" and phase != "committed" and new and not read_spec(app):
        remove_container(new)
        new = None
    if job.get("what") == "restore" and job.get("moved_to") and phase != "committed":
        moved = os.path.join(DATA, ".removed", job["moved_to"])
        if not os.path.lexists(os.path.join(DATA, app)) and os.path.isdir(moved) and not os.path.islink(moved):
            os.rename(moved, os.path.join(DATA, app))
    if job.get("restore_dir"):
        shutil.rmtree(os.path.join(DATA, job["restore_dir"]), ignore_errors=True)
    if new and job.get("was_running"):
        if (read_spec(app) or {}).get("mode") == "standby":  # standby never starts by itself, also not after a reboot
            raise Refused("Appen er en reserve og er stoppet. Start den selv, hvis den skal køre.")
        start_app(conf, app, new["id"])


def queue_job(conf, app, what, spec=None, **extra):
    if not JOB_APP.fullmatch(app):
        raise Refused("Navnet er ikke gyldigt")
    with Lock(app, 1) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settle_app(conf, app, True)
        if any(j.get("app") == app and j.get("state") in ("queued", "running") for j in all_jobs()):
            raise Refused(BUSY)
        if what == "install" and read_spec(app):
            raise Refused("Der er allerede en app med det navn")
        jid = f"{stamp()}-{secrets.token_hex(3)}"
        if spec:
            atomic_write(job_file(jid, ".spec"), json.dumps(spec, ensure_ascii=False))
        job = {"id": jid, "app": app, "what": what, "state": "queued", "step": "Venter", "started": now(), "t": time.time(),
               "finished": None, "error": None, "phase": None, **extra}
        save_job(job)
    prune_jobs()
    code, out = run(["systemd-run", "--quiet", "--collect", f"--unit=kiosk-warden-job-{jid}", HELPER, "job", jid], timeout=30)
    if code:
        job.update(state="failed", finished=now(), error="Jobbet kunne ikke startes: " + last_line(out, "systemd-run fejlede"))
        save_job(job)
        raise Refused(job["error"])
    return {"job": jid}


def run_job(conf, jid):
    if not JOB_ID.fullmatch(jid):
        raise Refused("Ukendt job")
    first = read_job(jid)
    if not first.get("app") or not JOB_APP.fullmatch(first["app"]):
        raise Refused("Ukendt job")
    with Lock(first["app"], 120) as lock:
        if not lock.got:
            raise Refused(BUSY)
        data = read_job(jid)
        if data.get("state") != "queued":
            raise Refused("Jobbet er allerede kørt")
        job = Job(data)
        job.save(state="running", step="Starter")
        try:
            spec = read_json(job_file(jid, ".spec")) or None
            WORK[data["what"]](conf, job, spec)
            job.save(state="ok", step="Færdig", finished=now())
        except Refused as exc:
            job.say(f"Fejl: {exc}")
            job.save(state="failed", error=str(exc), finished=now())
        except Exception:  # anything unexpected still ends the job, with details in its log
            job.say(traceback.format_exc())
            job.save(state="failed", error="Uventet fejl. Se jobbets log.", finished=now())
        finally:
            job.log.close()
            try:
                os.unlink(job_file(jid, ".spec"))
            except FileNotFoundError:
                pass
    return {"job": jid, "state": job.data["state"], "error": job.data.get("error")}


def work_install(conf, job, spec):
    catalog = load_catalog()
    entry = catalog.get(spec["catalog"]) if spec.get("catalog") else None
    spec = check_spec(spec, conf, entry)
    job.step("Kontrollerer")
    items = need_containers()
    if read_spec(spec["id"]) or ours(spec["id"], items) or ours(spec["id"], items, spec["id"] + OLD):
        raise Refused("Der er allerede en app med det navn")
    check_devices(spec)
    check_ports(spec, conf, items)
    pull(conf, spec["image"], job, required=False)
    ensure_network(spec, job)
    made = not os.path.lexists(os.path.join(DATA, spec["id"]))
    try:
        ensure_dirs(spec, entry)
        with Lock("_create", CREATE_WAIT) as lock:
            if not lock.got:
                raise Refused(BUSY)
            items = need_containers()
            if ours(spec["id"], items):
                raise Refused("Der er allerede en container med det navn")
            check_ports(spec, conf, items)
            job.step("Opretter appen")
            create(spec, entry, job)
    except BaseException:
        if made:  # only what this job created, and nothing has used it yet
            shutil.rmtree(os.path.join(DATA, spec["id"]), ignore_errors=True)
        raise
    write_spec(spec)
    job.save(phase="committed")
    if spec["mode"] != "standby":
        job.step("Starter appen og holder øje i 15 sekunder")
        docker_ok("start", spec["id"], timeout=120, log=job.log, fallback="Appen kunne ikke starte")
        if not running_ok(spec["id"]):
            raise Refused("Appen er installeret, men den stoppede igen lige efter start. Se appens log.")


def swap(conf, job, spec, entry, current):
    """Replaces the app's container with one made from spec. Rolls back to the old one if the new one does not start."""
    app = spec["id"]
    was = current["running"]
    job.save(was_running=was)
    try:
        if was:
            job.step("Stopper den gamle version")
            docker_ok("stop", current["id"], timeout=180, log=job.log)
        job.save(phase="swap")
        docker_ok("rename", current["id"], app + OLD, log=job.log)
        ensure_dirs(spec, entry)
        with Lock("_create", CREATE_WAIT) as lock:
            if not lock.got:
                raise Refused(BUSY)
            job.step("Opretter den nye version")
            create(spec, entry, job)
        if was:
            job.step("Starter og holder øje i 15 sekunder")
            docker_ok("start", app, timeout=120, log=job.log, fallback="Den nye version kunne ikke starte")
            if not running_ok(app):
                raise Refused("Den nye version stoppede igen")
    except Exception as exc:
        job.step("Sætter den gamle version tilbage")
        new = ours(app, need_containers())
        if not new or new["id"] != current["id"]:
            if new:
                remove_container(new, job)
            docker_ok("rename", current["id"], app, log=job.log)
        job.save(phase=None)
        if was:
            try:
                start_app(conf, app, current["id"], log=job.log)
            except Refused as again:
                job.say(f"Den gamle version kunne ikke starte: {again}")
        if isinstance(exc, Refused):
            raise Refused(f"{exc}. Den gamle version kører videre.") from None
        raise
    write_spec(spec)
    job.save(phase="committed")
    remove_container(current, job)


def app_container(conf, app):
    items = need_containers()
    current = ours(app, items)
    if not current:
        raise Refused("Appens container findes ikke")
    if is_locked(conf, current["name"]):
        raise Refused("Containeren er låst")
    return current


def work_update(conf, job, _spec):
    spec = read_spec(job.data["app"])
    if not spec:
        raise Refused("Appen findes ikke")
    current = app_container(conf, spec["id"])
    new_id = pull(conf, spec["image"], job, required=True)
    if new_id == current["image_id"]:
        job.step("Den nyeste version kører allerede")
        return
    entry = load_catalog().get(spec["catalog"]) if spec.get("catalog") else None
    swap(conf, job, check_spec(spec, conf, entry), entry, current)


def work_edit(conf, job, spec):
    old = read_spec(job.data["app"])
    if not old:
        raise Refused("Appen findes ikke")
    entry = load_catalog().get(old["catalog"]) if old.get("catalog") else None
    spec = check_spec(spec, conf, entry)
    current = app_container(conf, spec["id"])
    check_devices(spec)
    check_ports(spec, conf, need_containers(), old)
    pull(conf, spec["image"], job, required=False)
    ensure_network(spec, job)
    swap(conf, job, spec, entry, current)


def backup_dir(app):
    os.close(open_dir(data_root(), ".backup", app, create=True))
    return os.path.join(DATA, ".backup", app)


def work_backup(conf, job, _spec):
    app = job.data["app"]
    spec = read_spec(app)
    if not spec:
        raise Refused("Appen findes ikke")
    outside = [f["host"] for f in spec["folders"] if f.get("host")]
    if outside and len(outside) == len(spec["folders"]):
        raise Refused(f"Alle appens data ligger i mapper på maskinen, som ikke kommer med i en backup: {', '.join(outside)}")
    os.close(open_dir(data_root(), app))
    source = os.path.join(DATA, app)
    need = tree_size(source) / 1e9
    free = free_gb(DATA)
    if free - need < conf["min_free_gb"]:
        raise Refused(f"Der er ikke plads til en backup ({need:.1f} GB). Der skal være mindst {conf['min_free_gb']:g} GB ledig bagefter.")
    current = ours(app, need_containers())
    was = bool(current and current["running"])
    job.save(was_running=was)
    folder = backup_dir(app)
    name = f"{stamp()}.tar.gz"
    while os.path.lexists(os.path.join(folder, name)):
        time.sleep(1)
        name = f"{stamp()}.tar.gz"
    tmp = os.path.join(folder, f".{name}.tmp")
    try:
        if was:
            job.step("Stopper appen imens")
            docker_ok("stop", current["id"], timeout=180, log=job.log)
        job.step("Pakker data")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
            tar.add(source, arcname=app)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        os.rename(tmp, os.path.join(folder, name))
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        if was:
            job.step("Starter appen igen")
            start_app(conf, app, current["id"], log=job.log)
    for old in backups(app)[KEEP_BACKUPS:]:
        os.unlink(os.path.join(folder, old["file"]))
    job.say(f"Backup gemt: {name}")
    if outside:
        job.say(f"Ikke med i backuppen: {', '.join(outside)}")


def clean_backup_tmp():
    """Removes half-written backups a power cut left. A running backup holds its app's lock, so its file is not touched."""
    top = os.path.join(DATA, ".backup")
    for app in os.listdir(top) if os.path.isdir(top) else []:
        folder = os.path.join(top, app)
        if not APP_ID.fullmatch(app) or os.path.islink(folder) or not os.path.isdir(folder):
            continue
        with Lock(app, 0) as lock:
            for name in os.listdir(folder) if lock.got else []:
                path = os.path.join(folder, name)
                if BACKUP_TMP.fullmatch(name) and stat.S_ISREG(os.lstat(path).st_mode):
                    os.unlink(path)


def backups(app):
    folder = os.path.join(DATA, ".backup", app)
    try:
        names = [n for n in os.listdir(folder) if BACKUP.fullmatch(n)]
    except OSError:
        return []
    rows = []
    for name in sorted(names, reverse=True):
        info = os.lstat(os.path.join(folder, name))
        if stat.S_ISREG(info.st_mode):
            rows.append({"file": name, "size": info.st_size, "time": int(info.st_mtime)})
    return rows


def restore_filter(app, skipped):
    """`skipped` gets a line for everything that is left out."""
    def keep(member, dest):
        if member.name != app and not member.name.startswith(app + "/"):
            skipped.append(f"{member.name!r}: hører ikke til appen")
            return None
        try:
            clean = tarfile.data_filter(member, dest)
        except tarfile.FilterError as exc:
            skipped.append(f"{member.name!r}: {type(exc).__name__}")
            return None
        # data_filter leaves folder modes out, so they would stay 0700 and an app that is not root could not read them.
        # It also takes the group's right to write, which the app may need; nobody else gets to write.
        mode = member.mode & 0o775 if member.isdir() else clean.mode if clean.mode is None else clean.mode | member.mode & 0o020
        return clean.replace(uid=member.uid, gid=member.gid, uname="", gname="", mode=mode, deep=False)
    return keep


def work_restore(conf, job, _spec):
    app, name = job.data["app"], job.data.get("file", "")
    if not read_spec(app) or not BACKUP.fullmatch(name):
        raise Refused("Backuppen findes ikke")
    dfd = open_dir(data_root(), ".backup", app)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
    except OSError:
        raise Refused("Backuppen findes ikke") from None
    finally:
        os.close(dfd)
    with os.fdopen(fd, "rb") as raw:
        if not stat.S_ISREG(os.fstat(raw.fileno()).st_mode):
            raise Refused("Backuppen findes ikke")
        with tarfile.open(fileobj=raw, mode="r:gz") as tar:
            need = sum(m.size for m in tar.getmembers()) / 1e9
            if free_gb(DATA) - need < conf["min_free_gb"]:
                raise Refused("Der er ikke plads til at gendanne backuppen")
            work = f".restore-{job.data['id']}"
            job.save(restore_dir=work)
            os.close(open_dir(data_root(), work, create=True))
            job.step("Pakker backuppen ud")
            skipped = []
            tar.extractall(os.path.join(DATA, work), filter=restore_filter(app, skipped), numeric_owner=True)
    for line in skipped:
        job.say(f"Ikke gendannet: {line}")
    if skipped:
        job.save(warning=f"Ikke alt blev gendannet. Det mangler: {len(skipped)} filer eller genveje. Se jobbets log.")
    restored = os.path.join(DATA, work, app)
    info = os.lstat(restored) if os.path.lexists(restored) else None
    if not info or not stat.S_ISDIR(info.st_mode):
        raise Refused("Backuppen indeholder ingen data til appen")
    current = ours(app, need_containers())
    was = bool(current and current["running"])
    job.save(was_running=was)
    if was:
        job.step("Stopper appen")
        docker_ok("stop", current["id"], timeout=180, log=job.log)
    os.close(open_dir(data_root(), ".removed", create=True))
    moved = aside_name(app)
    if os.path.lexists(os.path.join(DATA, app)):
        job.save(moved_to=moved)
        os.rename(os.path.join(DATA, app), os.path.join(DATA, ".removed", moved))
    os.rename(restored, os.path.join(DATA, app))
    os.chmod(os.path.join(DATA, app), 0o700)
    job.save(phase="committed")
    shutil.rmtree(os.path.join(DATA, work), ignore_errors=True)
    job.say(f"De gamle data ligger under fjernede data som {moved}")
    if was:
        job.step("Starter appen igen")
        start_app(conf, app, current["id"], log=job.log)


WORK = {"install": work_install, "update": work_update, "edit": work_edit, "backup": work_backup, "restore": work_restore}


# ---------------------------------------------------------------- direct commands

def app_simple(conf, verb, app, checked=False):
    spec = read_spec(app)
    if not spec:
        raise Refused("Appen findes ikke")
    if verb in ("start", "restart") and spec.get("mode") == "standby" and not checked:
        return guard_single(conf, app, lambda: app_simple(conf, verb, app, checked=True))
    with Lock(app, 1) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settle_app(conf, app, True)
        if any(j.get("app") == app and j.get("state") in ("queued", "running") for j in all_jobs()):
            raise Refused(BUSY)
        items = need_containers()
        if verb == "remove":
            return remove_app(conf, spec, items)
        current = ours(app, items)
        if not current:
            raise Refused("Appens container findes ikke")
        if is_locked(conf, current["name"]):
            raise Refused("Containeren er låst")
        if verb == "stop":
            docker_ok(verb, current["id"], timeout=180)
        else:
            if spec["devices"]:
                check_devices(spec)
            start_app(conf, app, current["id"], verb=verb, fallback="Docker kunne ikke udføre det")
    return {}


def remove_app(conf, spec, items):
    """Removes the app's own containers (a foreign one with the same name is left alone) and moves its data aside."""
    app = spec["id"]
    for c in items:
        if c["app"] == app and c["name"] in (app, app + OLD) and not is_locked(conf, c["name"]):
            remove_container(c)
    moved = None
    if os.path.lexists(os.path.join(DATA, app)):
        os.close(open_dir(data_root(), ".removed", create=True))
        moved = aside_name(app)
        os.rename(os.path.join(DATA, app), os.path.join(DATA, ".removed", moved))
    os.unlink(spec_path(app))
    return {"removed": moved}


def aside_name(app):
    """A free name under .removed for data moved aside now."""
    while True:
        name = f"{app}-{stamp()}"
        if not os.path.lexists(os.path.join(DATA, ".removed", name)):
            return name
        time.sleep(1)


def removed_list():
    folder = os.path.join(DATA, ".removed")
    try:
        names = sorted(os.listdir(folder), reverse=True)
    except OSError:
        return []
    rows = []
    for name in names:
        info = os.lstat(os.path.join(folder, name))
        if REMOVED.fullmatch(name) and stat.S_ISDIR(info.st_mode):
            rows.append({"name": name, "app": name[:-16], "kind": "data", "time": int(info.st_mtime)})
    return rows + orphan_backups()


def orphan_backups():
    """Backups of apps that no longer exist, as "<id>-backup", so they can be seen and deleted."""
    folder = os.path.join(DATA, ".backup")
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    rows = []
    for name in names:
        if APP_ID.fullmatch(name) and not read_spec(name) and stat.S_ISDIR(os.lstat(os.path.join(folder, name)).st_mode):
            found = backups(name)
            if found:
                rows.append({"name": f"{name}-backup", "app": name, "kind": "backup", "time": found[0]["time"],
                             "size": sum(b["size"] for b in found), "backups": len(found)})
    return rows


def data_delete(name):
    base = name[:-len("-backup")] if name.endswith("-backup") else ""
    if not REMOVED.fullmatch(name):
        if not (APP_ID.fullmatch(base) and not read_spec(base)):
            raise Refused("Ukendt mappe")
        where, name = ".backup", base
    else:
        where = ".removed"
    dfd = open_dir(data_root(), where)
    try:
        info = os.stat(name, dir_fd=dfd, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode):
            raise Refused("Ukendt mappe")
        shutil.rmtree(name, dir_fd=dfd)  # never follows symlinks inside
    except FileNotFoundError:
        raise Refused("Ukendt mappe") from None
    finally:
        os.close(dfd)
    return {}


def data_restore(conf, name, app):
    """Puts saved data of a removed app back as the data of an installed, stopped app; its current data is moved aside."""
    if not REMOVED.fullmatch(name):
        raise Refused("Ukendt mappe")
    spec = read_spec(app)
    if not spec:
        raise Refused("Appen findes ikke. Installér den først, og hent så dataene tilbage.")
    with Lock(app, 1) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settle_app(conf, app, True)
        if any(j.get("app") == app and j.get("state") in ("queued", "running") for j in all_jobs()):
            raise Refused(BUSY)
        current = ours(app, need_containers())
        if current and current["running"]:
            raise Refused("Stop appen først")
        try:
            os.close(open_dir(data_root(), ".removed", name))
            for folder in spec["folders"]:
                if not folder.get("host") and os.path.lexists(os.path.join(DATA, ".removed", name, folder["name"])):
                    os.close(open_dir(data_root(), ".removed", name, folder["name"]))
        except FileNotFoundError:
            raise Refused("Ukendt mappe") from None
        moved = None
        if os.path.lexists(os.path.join(DATA, app)):
            moved = aside_name(app)
            os.rename(os.path.join(DATA, app), os.path.join(DATA, ".removed", moved))
        os.rename(os.path.join(DATA, ".removed", name), os.path.join(DATA, app))
        os.chmod(os.path.join(DATA, app), 0o700)
        ensure_dirs(spec, load_catalog().get(spec["catalog"]) if spec.get("catalog") else None)
    return {"restored": name, "moved": moved}


def images_clean(conf):
    path = os.path.join(STATE, "images.json")
    known = read_json(path).get("images") or {}
    items = need_containers()
    used = {c["image_id"] for c in items}
    locked_ids = {c["image_id"] for c in items if is_locked(conf, c["name"])}
    wanted = {s["image"] for s in all_specs()}
    removed, failed, left = [], [], {}
    for image_id, ref in known.items():
        info = image_info(image_id)
        if not info:
            continue
        if image_id in used or image_id in locked_ids or keep_image(conf, info["tags"]) or set(info["tags"]) & wanted or ref in wanted:
            left[image_id] = ref
            continue
        # By id, so an image that also has a name someone else gave it fails and is reported instead of losing that name.
        code, out = docker("image", "rm", image_id, timeout=120)
        if code:
            left[image_id] = ref
            failed.append({"image": ref, "error": last_line(out, "Kunne ikke slettes")})
        elif ref not in removed:
            removed.append(ref)
    if os.path.isdir(STATE):
        atomic_write(path, json.dumps({"images": left}, indent=1) + "\n")
    return {"removed": removed, "failed": failed}


def standby_apps(conf, verb, force=False):
    """The command line's takeover and handback: the same run as the page's, but the answer comes when it is over."""
    if verb == "start":
        if not force:
            require_main_down(conf)
        return reserve_run(conf, "takeover", force)
    record = reserve_record()
    # A hold keeps what runs. When nothing does (Kiosk restarted), the main server must be let in, or neither side runs.
    if record["hold"] and (run_active(record) or any(runs is not False for _, runs in item_states(reserve_rows(conf)))):
        return {"ok": False, "hold": True, "done": [], "failed": [], "error": HELD}
    cancel_takeover(conf)
    return reserve_run(conf, "giveback")


def docker_action(conf, verb, name):
    if verb not in ("start", "stop", "restart", "autostart", "manual") or not CONTAINER.fullmatch(name):
        raise Refused("Ukendt handling")
    found = next((c for c in need_containers() if c["name"] == name), None)
    if not found:
        raise Refused("Containeren findes ikke")
    if is_locked(conf, name):
        raise Refused("Containeren er låst, fordi en anden tjeneste styrer den")
    if found["app"]:
        if found["name"] != found["app"]:
            raise Refused("Containeren er midt i en opdatering")
        if verb in ("autostart", "manual"):
            raise Refused("Appens starttype ændres under Redigér")
        return app_simple(conf, verb, found["app"])
    if verb in ("autostart", "manual"):
        docker_ok("update", "--restart", "unless-stopped" if verb == "autostart" else "no", found["id"])
    else:
        docker_ok(verb, found["id"], timeout=170)
    return {}


def systemctl(verb, unit, *flags, timeout=100):
    code, out = run(["systemctl", verb, *flags, unit], timeout=timeout)
    if code:
        raise Refused(last_line(out, "Tjenesten kunne ikke udføre det"))


def check_docker_idle(conf):
    """Restarting Docker stops every container, so not while a locked container or a standby app runs."""
    for c in containers() or []:
        if c["running"] and is_locked(conf, c["name"]):
            raise Refused(f"Docker må ikke genstartes eller stoppes nu, fordi den låste container {c['name']} kører og ville stoppe")
        if c["running"] and c["app"] and (read_spec(c["app"]) or {}).get("mode") == "standby":
            raise Refused(f"Docker må ikke genstartes eller stoppes nu, fordi reserven {c['app']} kører og ville stoppe")


def service_action(conf, verb, unit):
    rule = {u: stop for u, _, stop in configured(conf["raw"], "services")}
    standby_set = {u["unit"] for u in standby_units(conf["raw"])}
    if verb not in ("start", "stop", "restart") or (unit not in rule and unit not in standby_set):
        raise Refused("Ukendt handling")
    if is_locked(conf, unit[:-len(".service")]):
        raise Refused("Tjenesten er låst, fordi en anden tjeneste styrer den")
    if unit in standby_set:
        if verb == "stop":  # may take minutes, so the page follows its state instead of waiting
            systemctl(verb, unit, "--no-block")
            return {}
        return guard_single(conf, unit, lambda: systemctl(verb, unit) or {})
    elif verb == "stop" and not rule[unit]:
        raise Refused("Tjenesten må ikke stoppes herfra")
    if unit == "docker.service" and verb != "start":
        check_docker_idle(conf)
    systemctl(verb, unit)
    return {}


def unit_show(unit):
    _, out = run(["systemctl", "show", unit, "--property=LoadState,ActiveState,SubState,UnitFileState,Type,NRestarts"])
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def services(conf):
    items = []
    for unit, name, stop in configured(conf["raw"], "services"):
        show = unit_show(unit)
        if show.get("LoadState") == "loaded":
            items.append({"unit": unit, "name": name, "stop": stop, "active": show.get("ActiveState", ""), "sub": show.get("SubState", "")})
    return items


def standby_services(conf):
    items = []
    for row in standby_units(conf["raw"]):
        show = unit_show(row["unit"])
        if show.get("LoadState") == "loaded":
            items.append({**row, "active": show.get("ActiveState", ""), "sub": show.get("SubState", ""),
                          "enabled": show.get("UnitFileState", "").startswith("enabled")})
    return items


def standby(path=None):
    """The AI CLI Hub standby, if this machine has one. Its token never leaves this process."""
    conf = read_json(STANDBY)
    if not conf.get("token"):
        return None
    url = f"http://127.0.0.1:{int(conf.get('port') or 8561)}/{path or 'state'}"
    ask = urllib.request.Request(url, method="POST" if path else "GET", data=b"" if path else None,
                                 headers={"Authorization": f"Bearer {conf['token']}"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(ask, timeout=8) as reply:
            data = json.load(reply)
    except (OSError, ValueError):
        return {"ok": False}
    return {"ok": True, **{k: data.get(k) for k in ("mode", "step", "name", "main", "last_ok", "ready", "pending", "error", "online")}}


def main_info(conf):
    """What main_down_file says: state up, down, unknown (missing, damaged, not root's, too old, or silent but not surely down)
    or unset (no file chosen). `alive` is the file's own word for "it answers right now", None when it does not say."""
    info = {"state": "unknown", "name": "", "since": None, "checked": None, "alive": None, "dead_since": None}
    if not conf["main_down_file"]:
        return {**info, "state": "unset"}
    try:
        fd = os.open(conf["main_down_file"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return info
    with os.fdopen(fd, "rb") as fh:
        found = os.fstat(fh.fileno())
        if not stat.S_ISREG(found.st_mode) or found.st_uid not in (0, ROOT_UID) or found.st_mode & 0o022:
            return info
        try:
            data = json.loads(fh.read(65536))
        except (OSError, ValueError, RecursionError):
            return info
    if not isinstance(data, dict):
        return info
    in_time = lambda value: number(value) and abs(time.time() - value) <= MAIN_DOWN_MAX_AGE
    info["name"] = clean(data.get("main"), 60)
    for key in ("since", "checked"):
        if number(data.get(key)) and 0 <= data[key] <= time.time() + MAIN_DOWN_MAX_AGE:
            info[key] = int(data[key])
    if isinstance(data.get("down"), bool) and in_time(found.st_mtime) and in_time(data.get("checked", found.st_mtime)):
        info["alive"] = data["alive"] if isinstance(data.get("alive"), bool) else None
        if data["down"] and not info["alive"]:
            info["state"] = "down"
        elif info["alive"] is not False:
            info["state"] = "up"
    return info


def main_down(conf):
    """True/False from main_down_file; None when it is not set or does not say so clearly and recently."""
    return {"down": True, "up": False}.get(main_info(conf)["state"])


def require_main_down(conf):
    """A standby start needs a fresh, clear "down": true when root has set main_down_file."""
    if not conf["main_down_file"]:
        return
    down = main_down(conf)
    if down is False:
        raise Refused("Hovedserveren kører, så reserven må ikke startes")
    if down is None and main_info(conf)["alive"] is False:
        raise Refused("Hovedserveren svarer ikke, men det kan være netværket. Reserven må først startes, når det er sikkert, at den er nede")
    if down is not True:
        raise Refused("Det er ikke sikkert, at hovedserveren er nede (ingen ny besked), så reserven må ikke startes")


# ---------------------------------------------------------------- the reserve: is it ready, take over, hand back, test

RESERVE_BUSY = "Reserven er allerede i gang med noget. Vent til det er færdigt."
MAIN_BACK = "Hovedserveren svarer igen. Resten er ikke startet. Stop reserven."
HELD = "Reserven holdes i gang på denne maskine. Den skal slippes eller gives tilbage på siden Reserve, før hovedserveren må starte sine egne."
BROKEN = "machine.json kan ikke læses, så det vides ikke, hvad reserven består af. Ret filen."
STOPPED = ("inactive", "failed", "missing")
RUN_FIELDS = ("what", "state", "by", "started", "finished", "error")


def clean(value, limit=200):
    """Text from a file somebody else may write: no control characters or half characters, and short."""
    return "".join(c if c.isprintable() else " " for c in value[:limit * 2])[:limit].strip() if isinstance(value, str) else ""


def reserve_rows(conf):
    """Standby apps and services in one `order` (services first on a tie), then names in "reserve" that are neither."""
    rows = [((s.get("order", 100), 1, s["id"]), {"id": s["id"], "kind": "app", "name": s["name"], "order": s.get("order", 100), "spec": s})
            for s in all_specs() if s.get("mode") == "standby"]
    rows += [((u["order"], 0, u["unit"]), {"id": u["unit"], "kind": "service", "name": u["name"], "order": u["order"]})
             for u in standby_units(conf["raw"])]
    known = {row["id"] for _, row in rows}
    rows += [((100, 2, name), {"id": name, "kind": "service" if UNIT.fullmatch(name) else "app", "name": name, "order": 100, "unknown": True})
             for name in conf["reserve"] if name not in known]
    return [{**row, "rule": conf["reserve"].get(row["id"], {})} for _, row in sorted(rows, key=lambda r: r[0])]


def item_state(item, items=None):
    """(state, runs). A service counts as running until it is fully stopped."""
    if item.get("unknown"):
        return "missing", False
    if item["kind"] == "service":
        show = unit_show(item["id"])
        state = show.get("ActiveState")
        if not state:  # no answer is not the same as stopped
            raise Refused("Tjenestens tilstand kan ikke læses")
        if state in STOPPED and show.get("LoadState") != "loaded":
            state = "missing"
        return state, state not in STOPPED
    found = (containers() if items is None else items) or []
    c = next((c for c in found if c["name"] == item["id"] and c["app"] == item["id"]), None)
    return (c["state"], c["running"]) if c else ("missing", False)


def item_states(rows, items=None):
    """[(state, runs)]. What cannot be read is ("unknown", None), never "not running". `items` is False when Docker does not answer."""
    if items is None and any(row["kind"] == "app" and not row.get("unknown") for row in rows):
        try:
            items = containers() or []
        except Refused:
            items = False
    found = []
    for row in rows:
        try:
            if items is False and row["kind"] == "app" and not row.get("unknown"):
                raise Refused("Docker svarer ikke")
            found.append(item_state(row, items or []))
        except Refused:
            found.append(("unknown", None))
    return found


def read_foreign(path):
    """JSON in a small file somebody else may write, or None. The caller checks every field; nothing of it ends up in an error text."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as fh:
        try:
            body = fh.read(4097) if stat.S_ISREG(os.fstat(fh.fileno()).st_mode) else b""
            data = json.loads(body) if len(body) <= 4096 else None
        except (OSError, ValueError, RecursionError):
            return None
    return data if isinstance(data, dict) else None


def service_trouble(item):
    """What a running standby service itself says went wrong, or None. It may write /run/<its name>/status.json:
    {"v":1,"mqtt":"ok|failed","db":"ok|failed|skipped","text":"..."}"""
    if item["kind"] != "service":
        return None
    path = os.path.join(RUNTIME, item["id"][:-len(".service")], "status.json")
    if not os.path.lexists(path):
        return None
    data = read_foreign(path) or {}
    if type(data.get("v")) is not int or data["v"] != 1 or data.get("mqtt") not in ("ok", "failed") or data.get("db") not in ("ok", "failed", "skipped"):
        return f"{item['name']} kører, men dens egen status kan ikke læses."
    if "failed" not in (data["mqtt"], data["db"]):
        return None
    why = clean(data.get("text")) or ("MQTT-adressen blev ikke rettet." if data["mqtt"] == "failed" else "Databasen kunne ikke rettes.")
    return f"{item['name']} kører, men ikke alt virker: {why}"


def program_sum(item):
    """Checksum of the programs behind a standby service and its test; None when there are none. A test only counts for these."""
    units, programs = [item["id"]] if item["kind"] == "service" else [], set()
    for unit in units + ([item["rule"]["test_unit"]] if item["rule"].get("test_unit") else []):
        programs.update(re.findall(r"\{ path=(/[^ ;]+) ;", run(["systemctl", "show", unit, "--property=ExecStart"])[1]))
    total = hashlib.sha256()
    for path in sorted(programs):
        total.update(path.encode() + b"\0")
        try:
            with open(path, "rb") as fh:
                total.update(fh.read(PROGRAM_BYTES))
        except OSError:
            total.update(b"?")
    return total.hexdigest() if programs else None


def read_copy(path):
    """The status file a copy script writes. None when it cannot be trusted."""
    data = read_foreign(path)
    if not data or data.get("state") not in ("ok", "skipped", "failed") or \
            not all(number(data.get(k)) and 0 <= data[k] <= time.time() + 300 for k in ("at", "ok_at")):
        return None
    return {"state": data["state"], "at": int(data["at"]), "ok_at": int(data["ok_at"]), "text": clean(data.get("text")),
            "image": data["image"] if good_image(data.get("image")) else None}


def item_problems(conf, item, state, runs, main, test):
    """(problems, copy, free_gb). block: cannot start; warn: not ready, but may start; note: only for information."""
    rule, name, found = item["rule"], item["name"], []
    add = lambda level, code, text: found.append({"level": level, "code": code, "text": text})
    if rule.get("bad"):
        add("block", "config", f"Opsætningen af {name} er ikke gyldig. Ret den i machine.json.")
    if state == "missing":
        add("block", "missing", f"{name} er ikke sat op på denne maskine.")
    if state == "unknown":
        add("block", "unreadable", f"Det kan ikke læses, om {name} kører.")
    places = [rule["path"]] if rule.get("path") else []
    places += [f["host"] for f in (item.get("spec") or {}).get("folders", []) if f.get("host")]
    free = None
    for place in places or ([DATA] if item["kind"] == "app" and os.path.isdir(DATA) else []):
        try:
            free = min(free_gb(place), free if free is not None else float("inf"))
        except OSError:
            add("block", "missing", f"Mappen {place} findes ikke. Er drevet sat til?")
    copy = read_copy(rule["copy_file"]) if rule.get("copy_file") else None
    if runs:  # its copy and space no longer decide anything
        trouble = service_trouble(item)
        if trouble:
            add("warn", "service", trouble)
        return found, copy, free
    if rule.get("copy_file") and not copy:
        add("block", "copy_unreadable", "Kopiens tilstand kan ikke læses.")
    elif copy:
        # A copy cannot be renewed while the main server is down, so that time does not count against it.
        down_for = max(0, time.time() - main["since"]) if main["state"] == "down" and main["since"] else 0
        age = time.time() - copy["ok_at"]
        if not copy["ok_at"]:
            add("block", "no_copy", f"Der er ingen brugbar kopi af {name} endnu.")
        elif age > rule.get("copy_max_hours", 26) * 3600 + down_for:
            add("warn", "copy_old", f"Kopien er {int(age // 3600)} timer gammel.")
        if copy["state"] == "failed":
            add("warn", "copy_failed", f"Seneste kopi fejlede: {copy['text']}")
        if copy["image"] and item.get("spec") and copy["image"] != item["spec"]["image"]:
            add("warn", "version", f"Hovedserveren bruger en anden udgave ({copy['image']}).")
    if free is not None and free < conf["min_free_gb"]:
        add("warn", "space", f"Der er kun {int(free)} GB ledig plads.")
    if test and test.get("expired"):
        add("note", "not_tested", "Programmet er ændret siden sidste prøve.")
    elif test and not test.get("ok"):
        add("warn", "test_failed", "Seneste prøve fejlede.")
    elif not test or time.time() - test.get("at", 0) > 180 * 86400:
        add("note", "not_tested", "Ikke prøvet i over et halvt år." if test else "Aldrig prøvet.")
    return found, copy, free


def answers(address):
    host, _, port = address.rpartition(":")
    try:
        socket.create_connection((host, int(port)), timeout=2).close()
        return True
    except (OSError, ValueError):
        return False


def guard_item(conf, item, state):
    """What must hold for every start, also with --uanset: data to start on, and no sister running on the main server."""
    if conf["broken"]:
        raise Refused(BROKEN)
    problems = item_problems(conf, item, state, False, main_info(conf), None)[0]
    block = next((p["text"] for p in problems if p["level"] == "block"), None)
    if block:
        raise Refused(block)
    unit = item["rule"].get("test_unit")
    if unit and unit_show(unit).get("ActiveState") not in (None, "inactive", "failed"):
        raise Refused(f"{item['name']} er ved at blive prøvet. Vent, til prøven er færdig.")
    if item["rule"].get("main_address") and answers(item["rule"]["main_address"]):
        raise Refused(f"{item['name']} svarer stadig på hovedserveren. Der må aldrig køre to.")


def guard_single(conf, name, start):
    """One standby app or service, started or restarted on its own. Holds the reserve's lock, so no handback can pass it."""
    require_main_down(conf)
    with Lock("_reserve", 1) as lock:
        if not lock.got or queued(reserve_record()["run"]):
            raise Refused(RESERVE_BUSY)
        item = next((i for i in reserve_rows(conf) if i["id"] == name), None)
        if item:
            state, runs = item_state(item)
            if not runs:
                guard_item(conf, item, state)
        return start()


def reserve_record():
    data = read_json(os.path.join(STATE, "reserve.json"))
    run_ = data.get("run")
    marked = lambda key: data[key] if isinstance(data.get(key), dict) and number(data[key].get("at")) else None
    return {"hold": marked("hold"), "active": marked("active"),
            "run": run_ if isinstance(run_, dict) and isinstance(run_.get("steps"), list) else None,
            "testing": data["testing"] if isinstance(data.get("testing"), dict) else None,
            "tests": {k: v for k, v in data["tests"].items() if isinstance(v, dict) and number(v.get("at"))} if isinstance(data.get("tests"), dict) else {},
            "history": [h for h in data["history"] if isinstance(h, dict)] if isinstance(data.get("history"), list) else []}


def change_record(change):
    """A run and a test may write at the same time, so read, change and write happen under one lock."""
    with Lock("_record", 10) as lock:
        if not lock.got:
            raise Refused(RESERVE_BUSY)
        data = reserve_record()
        change(data)
        atomic_write(os.path.join(STATE, "reserve.json"), json.dumps(data, ensure_ascii=False) + "\n")


def remember(**marks):
    """hold: the reserve stays although the main server is back. active: a takeover started something and nobody has handed it back."""
    try:
        change_record(lambda data: data.update(marks))
    except (OSError, Refused):  # a full disk must not get in the way of starting or stopping
        pass


def queued(row):
    """Asked for less than a minute ago, but its systemd unit has not begun yet."""
    return bool(row) and row.get("state", "running") == "running" and not row.get("begun") and \
        number(row.get("t")) and time.time() - row["t"] < QUEUE_TIMEOUT


def held(name, row):
    """Is the run or test in `row` alive? It holds its lock; before it has begun, it gets a minute to do so."""
    if queued(row):
        return True
    with Lock(name, 0) as lock:
        return not lock.got


def run_active(record):
    return bool(record["run"]) and record["run"].get("state") == "running" and held("_reserve", record["run"])


def new_run(conf, what, begun):
    steps = [(i["id"], i["name"]) for i in reserve_rows(conf)]
    steps = [("main", "Hovedserveren er nede"), *steps] if what == "takeover" else \
        [*steps[::-1], ("clear", "Reserven er helt stoppet"), ("main", "Hovedserveren svarer")]
    return {"what": what, "state": "running", "by": "web" if through_sudo() else "root", "started": int(time.time()), "finished": None,
            "error": None, "unit": f"kiosk-warden-reserve-{what}", "steps": [{"id": i, "name": n, "state": "waiting", "text": ""} for i, n in steps],
            "t": time.time(), "begun": begun, "pid": os.getpid() if begun else None}


def put_run(row):
    def change(data):
        old = data["run"]
        if old and old.get("state") == "running" and old.get("t") != row["t"]:
            data["history"].insert(0, {**{k: old.get(k) for k in RUN_FIELDS}, "state": "interrupted"})
        if row["state"] != "running":
            data["history"].insert(0, {k: row[k] for k in RUN_FIELDS})
        data.update(run=row, history=data["history"][:20])
    change_record(change)


class Run:
    """The run the page follows: every change of a step is written at once."""

    def __init__(self, conf, what):
        asked = reserve_record()["run"]
        self.row = new_run(conf, what, True)
        if asked and asked.get("state") == "running" and not asked.get("begun") and asked.get("what") == what:
            self.row.update(by=asked["by"], started=asked["started"], t=asked["t"])
        self.save()

    def save(self):
        try:
            put_run(self.row)
        except OSError:  # a full disk must not keep the reserve from starting, and least of all from stopping
            pass

    def step(self, name, state, text=""):
        next(s for s in self.row["steps"] if s["id"] == name).update(state=state, text=text)
        self.save()

    def end(self, error=None):
        self.row.update(state="failed" if error else "ok", finished=int(time.time()), error=error)
        self.save()


def start_item(conf, item):
    """Starts one thing and waits until it works. Returns seconds, or None when it already ran."""
    state, runs = item_state(item)
    if state == "deactivating":
        raise Refused(f"{item['name']} er ved at lukke ned. Vent lidt, og prøv igen.")
    if runs:
        return None
    guard_item(conf, item, state)
    began, rule, name = time.monotonic(), item["rule"], item["name"]
    address = rule.get("ready_address")
    restarts = None
    limit = rule.get("ready_seconds", ANSWER_SECONDS if address else VERIFY_SECONDS)
    if item["kind"] == "app":
        app_simple(conf, "start", item["id"], checked=True)
    else:
        systemctl("start", item["id"], timeout=max(100, limit))
        show = unit_show(item["id"])
        restarts = show.get("NRestarts")
        if show.get("Type") == "oneshot" and not address:
            return int(time.monotonic() - began)
    until = time.monotonic() + limit
    while True:
        if item["kind"] == "app":
            c = ours(item["id"], need_containers())
            alive = bool(c) and c["running"] and not c["restarts"] and c["health"] != "unhealthy"
        else:
            show = unit_show(item["id"])
            # systemd starting it again and again also looks active most of the time
            alive = show.get("ActiveState") in ("active", "activating", "reloading") and (address or show.get("NRestarts") == restarts)
        if not alive:
            raise Refused(f"{name} startede, men stoppede igen. Se loggen.")
        if address and answers(address):
            break
        if time.monotonic() >= until:
            if address:
                raise Refused(f"{name} startede, men svarer ikke efter {limit} sekunder.")
            break
        time.sleep(POLL)
    return int(time.monotonic() - began)


def stop_item(conf, item):
    state, runs = item_state(item)
    if state == "missing" and not any(j.get("app") == item["id"] and j.get("state") in ("queued", "running") for j in all_jobs()):
        return  # but in the middle of an update the container is only gone for a moment
    try:
        if item["kind"] == "app":
            app_simple(conf, "stop", item["id"])
        else:
            systemctl("stop", item["id"], "--no-block")
            until = time.monotonic() + STOP_SECONDS
            while item_state(item)[1]:
                if time.monotonic() >= until:
                    raise Refused("Den lukker ikke ned")
                time.sleep(POLL)
    except Refused as exc:
        raise Refused(f"{item['name']} kunne ikke stoppes. Hovedserveren må ikke starte sin egen endnu. ({exc})") from None


def reserve_run(conf, what, force=False, background=False):
    """The one way standby things start and stop together. {"done": [ids], "failed": [{id, error}], "skipped": [ids]}"""
    with Lock("_reserve", 5) as lock:
        if not lock.got:
            raise Refused(RESERVE_BUSY)
        asked = reserve_record()["run"]
        if background and what == "takeover" and not (queued(asked) and asked.get("what") == what):
            raise Refused("Overtagelsen er ikke bestilt eller blev afbrudt.")  # a handback came before this unit began
        row = Run(conf, what)
        try:
            return (take_over if what == "takeover" else hand_back)(conf, row, force)
        except Refused as exc:
            row.end(str(exc))
            raise
        except Exception:
            row.end("Uventet fejl. Se, hvad der kører, og prøv igen.")
            raise


def take_over(conf, row, force):
    """Every thing gets its try, because half a reserve is better than none. Only the main server coming back stops the row."""
    items, done, failed = reserve_rows(conf), [], []
    if not force:
        try:
            require_main_down(conf)
        except Refused as exc:
            row.step("main", "failed", str(exc))
            raise
    row.step("main", "ok", "Ikke undersøgt (--uanset)" if force else "Intet signal er sat op" if not conf["main_down_file"] else "")
    run_hooks(BEFORE_TAKEOVER, conf, row)
    for unit in {i["rule"]["test_unit"] for i in items if i["rule"].get("test_unit")}:
        if unit_show(unit).get("ActiveState") not in (None, "inactive", "failed"):
            run(["systemctl", "stop", unit], timeout=100)
    back = None
    for item in items:
        # Only a real answer counts: a router that blinks must not leave half a reserve. guard_item still asks each service.
        if not force and main_info(conf)["state"] == "up":
            back = MAIN_BACK
            break
        row.step(item["id"], "running", "Venter på, at den virker")
        try:
            seconds = start_item(conf, item)
            trouble = service_trouble(item)
            if seconds is not None:
                note_test(item["id"], not trouble, seconds, "takeover", program_sum(item))
            row.step(item["id"], "warn" if trouble else "ok",
                     trouble or ("Kørte allerede" if seconds is None else f"Virker efter {seconds} sekunder"))
            if not done:
                remember(active={"at": int(time.time()), "boot": read_text(BOOT_ID).strip()})
            done.append(item["id"])
        except Refused as exc:
            row.step(item["id"], "failed", str(exc))
            failed.append({"id": item["id"], "error": str(exc)})
    tried = {*done, *(f["id"] for f in failed)}
    if back or failed:
        row.end(f"{len(done)} af {len(items)} kører. {back or failed[0]['error']}")
    else:
        row.end()
    return {"done": done, "failed": failed, "skipped": [i["id"] for i in items if i["id"] not in tried]}


def hand_back(conf, row, _force):
    """Stops everything in reverse, also after a failure. "clear" only turns green when nothing at all runs any more."""
    items, done, failed = reserve_rows(conf)[::-1], [], []
    for item in items:
        row.step(item["id"], "running", "Lukker pænt ned")
        try:
            stop_item(conf, item)
            row.step(item["id"], "ok", "Stoppet")
            done.append(item["id"])
        except Refused as exc:
            row.step(item["id"], "failed", str(exc))
            failed.append({"id": item["id"], "error": str(exc)})
    for item in items:
        if item["id"] in done:
            try:
                error = f"{item['name']} kører igen. Hovedserveren må ikke starte sin egen endnu." if item_state(item)[1] else None
            except Refused as exc:
                error = str(exc)
            if error:
                done.remove(item["id"])
                failed.append({"id": item["id"], "error": error})
                row.step(item["id"], "failed", error)
    if conf["broken"]:  # there may be services nobody here knows about
        failed.append({"id": "machine.json", "error": BROKEN})
    if failed:
        row.step("clear", "failed", "Noget kører stadig")
        row.end(failed[0]["error"])
    else:
        remember(hold=None, active=None)
        row.step("clear", "ok")
        up = main_info(conf)["state"] == "up"
        row.step("main", "ok" if up else "waiting", "" if up else "Hovedserveren må startes nu")
        row.end()
    return {"done": done, "failed": failed, "skipped": []}


def cancel_takeover(conf):
    record = reserve_record()
    if run_active(record) and record["run"]["what"] == "takeover":
        # What it already started lives in its own units and containers; the handback stops that.
        run(["systemctl", "stop", record["run"]["unit"] + ".service"], timeout=60)
        record = reserve_record()
        pid = (record["run"] or {}).get("pid")
        # "apps standby start" runs outside that unit
        if run_active(record) and type(pid) is int and "standby\0start" in read_text(f"/proc/{pid}/cmdline"):
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


def reserve_background(conf, what, item=None):
    """Starts a run or a test in its own systemd unit; the fixed unit name also keeps it to one at a time."""
    code, out = run(["systemd-run", "--quiet", "--collect", f"--unit=kiosk-warden-reserve-{what}", HELPER, "reserve", "run", what,
                     *([item] if item else [])], timeout=30)
    return None if not code else "Det kunne ikke startes: " + last_line(out, "systemd-run fejlede")


def reserve_start(conf, what):
    if not reserve_rows(conf):
        raise Refused("Der er ikke sat nogen reserve op.")
    before = reserve_record()
    if what == "takeover":
        require_main_down(conf)
    if run_active(before) and before["run"]["what"] in (what, "giveback"):
        raise Refused(RESERVE_BUSY)
    if what == "giveback":
        cancel_takeover(conf)
    with Lock("_reserve", 5) as lock:
        # Somebody else was faster: also when their run is already over.
        if not lock.got or (reserve_record()["run"] or {}).get("t") != (before["run"] or {}).get("t"):
            raise Refused(RESERVE_BUSY)
        row = new_run(conf, what, False)
        try:
            put_run(row)
        except OSError:
            if what == "takeover":
                raise
    error = reserve_background(conf, what)
    if error:
        put_run({**row, "state": "failed", "finished": int(time.time()), "error": error})
        raise Refused(error)
    return {"started": True}


def reserve_hold(conf, on):
    """Keeps the reserve although the main server is back (it may be sick), or lets go again. It lapses at a handback, also the main server's own when nothing runs here."""
    if on:
        record = reserve_record()
        if run_active(record) and record["run"]["what"] == "giveback":
            raise Refused(RESERVE_BUSY)
        if not any(runs for _, runs in item_states(reserve_rows(conf))):
            raise Refused("Der kører intet fra reserven, så der er ikke noget at beholde.")
    change_record(lambda data: data.update(hold={"at": int(time.time()), "by": "web" if through_sudo() else "root"} if on else None))
    return {}


def note_test(name, ok, seconds, source, programs):
    try:
        change_record(lambda data: data["tests"].update({name: {"ok": ok, "at": int(time.time()), "seconds": seconds, "source": source, "programs": programs}}))
    except OSError:
        pass


def test_item(conf, name):
    item = next((i for i in reserve_rows(conf) if i["id"] == name), None)
    unit = (item or {"rule": {}})["rule"].get("test_unit")
    if not unit:
        raise Refused(f"{item['name'] if item else name} kan ikke prøves herfra.")
    if unit_show(unit).get("Type") != "oneshot":
        raise Refused("Prøven er ikke sat rigtigt op (tjenesten skal findes og være af typen oneshot).")
    if item_state(item)[1]:
        raise Refused(f"{item['name']} kører. Den kan først prøves, når den er stoppet.")
    if run_active(reserve_record()):
        raise Refused(RESERVE_BUSY)
    return unit


def test_start(conf, name):
    test_item(conf, name)
    now_testing = reserve_record()["testing"]
    if now_testing and held("_test", now_testing):
        raise Refused("Der er allerede en prøve i gang.")
    change_record(lambda data: data.update(testing={"id": name, "t": time.time(), "begun": False}))
    error = reserve_background(conf, "test", name)
    if error:
        change_record(lambda data: data.update(testing=None))
        raise Refused(error)
    return {"started": True}


def test_run(conf, name):
    with Lock("_test", 5) as lock:
        if not lock.got:
            raise Refused("Der er allerede en prøve i gang.")
        try:
            unit = test_item(conf, name)
            change_record(lambda data: data.update(testing={"id": name, "t": time.time(), "begun": True}))
            programs = program_sum(next(i for i in reserve_rows(conf) if i["id"] == name))
            began = time.monotonic()
            code, _ = run(["systemctl", "restart", unit], timeout=TEST_SECONDS)
            if code == 124:
                run(["systemctl", "stop", unit])
            seconds = int(time.monotonic() - began)
            if code and run_active(reserve_record()):
                return {"cancelled": True}  # a takeover stopped it; that says nothing about the reserve
            note_test(name, not code, seconds, "test", programs)
        finally:
            change_record(lambda data: data.update(testing=None))
    return {"passed": not code, "seconds": seconds}


# The witness: another small machine that watches the main server by itself. What it says is only shown; nothing here
# starts, stops or blocks anything on it, and its answer is data from a stranger.

def witness_reply(data):
    """The known fields of an answer, or None when one of them is missing or wrong."""
    stamp = lambda value: number(value) and 0 <= value <= time.time() + 300
    if not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] != 1 or data.get("main") not in ("up", "down", "unknown") \
            or not isinstance(data.get("network"), bool) or not stamp(data.get("checked")):
        return None
    return {"v": 1, "main": data["main"], "network": data["network"], "checked": int(data["checked"]),
            "since": int(data["since"]) if stamp(data.get("since")) else None}


def fetch_witness(address):
    """GET / with one retry. http.client follows no redirect and uses no proxy."""
    host, _, port = address.rpartition(":")
    for _ in range(2):
        connection = http.client.HTTPConnection(host, int(port), timeout=WITNESS_SECONDS * 0.45)
        try:
            connection.request("GET", "/", headers={"Connection": "close"})
            response = connection.getresponse()
            body = response.read(WITNESS_BYTES + 1) if response.status == 200 else b""
            reply = witness_reply(json.loads(body)) if 0 < len(body) <= WITNESS_BYTES else None
            if reply:
                return reply
        except (OSError, ValueError, http.client.HTTPException, RecursionError):
            pass
        finally:
            connection.close()
    return None


def witness_start(address):
    """Asks in the background and gives back a function that waits for the answer, never past the deadline.
    The answer, also no answer, is kept for a few seconds, so an open page does not hammer the witness."""
    path = os.path.join(STATE, "witness.json")
    kept = read_json(path)
    if kept.get("address") == address and number(kept.get("at")) and 0 <= time.time() - kept["at"] < WITNESS_CACHE_SECONDS:
        return lambda: witness_reply(kept.get("reply"))
    box, deadline = [], time.monotonic() + WITNESS_SECONDS
    thread = threading.Thread(target=lambda: box.append(fetch_witness(address)), daemon=True)
    thread.start()

    def done():
        thread.join(max(0, deadline - time.monotonic()))
        reply = box[0] if box else None
        try:
            atomic_write(path, json.dumps({"address": address, "at": time.time(), "reply": reply}))
        except OSError:
            pass  # without the note it is simply asked again next time
        return reply
    return done


def witness_view(witness, reply, own):
    """{name, state, main, since, checked, text}. `own` is what this machine itself knows about the main server."""
    name = witness["name"]
    view = {"name": name, "state": "unsure", "main": "unknown", "since": None, "checked": None}
    say = lambda state, text: {**view, "state": state, "text": text}
    if witness.get("bad"):
        return say("config", "Opsætningen af dommeren er ikke gyldig. Ret den i machine.json.")
    if not reply:
        return say("silent", f"{name} svarer ikke, så den holder måske ikke øje.")
    view["checked"] = reply["checked"]
    if not reply["network"]:
        return say("unsure", f"{name} kan ikke nå routeren, så dens vurdering tæller ikke.")
    if time.time() - reply["checked"] > WITNESS_MAX_AGE:
        return say("unsure", f"{name} har ikke tjekket hovedserveren for nylig.")
    if reply["main"] == "unknown":
        return say("unsure", f"{name} ved ikke, om hovedserveren kører.")
    view.update(main=reply["main"], since=reply["since"])
    if own not in ("up", "down"):
        return say("unsure", f"{name} kan ikke sammenlignes med denne maskine, som ikke selv ved, om hovedserveren kører.")
    if reply["main"] == own:
        return say("ok", f"{name} er enig: hovedserveren {'svarer' if own == 'up' else 'er nede'}.")
    if own == "up":
        return say("disagree", f"{name} mener, at hovedserveren er nede, men denne maskine får svar fra den.")
    return say("disagree", f"{name} får svar fra hovedserveren, men det gør denne maskine ikke.")


def main_dead_since(conf, main, idle):
    """Since when the main server answers while none of its services do, once that has lasted DEAD_SECONDS; else None.
    Only shown: nothing here unlocks a takeover. Not asked while the reserve runs, for then the answers may be its own."""
    if main["state"] in ("unknown", "unset"):
        return None
    addresses = sorted({r["main_address"] for r in conf["reserve"].values() if not r.get("bad") and r.get("main_address")})
    path = os.path.join(STATE, "main-services.json")
    if not addresses:
        return None
    if main["state"] != "up" or not idle:
        try:
            os.unlink(path)
        except OSError:
            pass
        return None
    now_, kept = time.time(), read_json(path)
    if kept.get("addresses") != addresses or not number(kept.get("at")) or not 0 <= now_ - kept["at"] < SERVICES_GAP:
        kept = {}
    if not kept or now_ - kept["at"] >= SERVICES_CACHE_SECONDS:
        box = queue.Queue()
        for address in addresses:
            threading.Thread(target=lambda a=address: box.put(answers(a)), daemon=True).start()
        try:
            alive = any(box.get(timeout=3) for _ in addresses)
        except queue.Empty:
            alive = False
        since = kept.get("since")
        kept = {"addresses": addresses, "at": now_, "since": None if alive else since if number(since) else now_}
        try:
            atomic_write(path, json.dumps(kept))
        except OSError:
            pass
    since = kept.get("since")
    return int(since) if number(since) and now_ - since >= DEAD_SECONDS else None


def reserve_status(conf, items=None):
    record, main, rows = reserve_record(), main_info(conf), []
    witness = conf.get("witness")
    ask = witness_start(witness["address"]) if witness and not witness.get("bad") else lambda: None
    found = reserve_rows(conf)
    for item, (state, runs) in zip(found, item_states(found, items)):
        test = record["tests"].get(item["id"])
        if test:
            programs = program_sum(item)
            test = {**{k: test.get(k) for k in ("ok", "at", "seconds", "source")}, "expired": bool(programs) and test.get("programs") != programs}
        problems, copy, free = item_problems(conf, item, state, runs, main, test)
        rows.append({**{k: item[k] for k in ("id", "kind", "name", "order")}, "running": runs, "state": state,
                     "ready": all(p["level"] == "note" for p in problems), "copy": copy, "free_gb": round(free, 1) if free is not None else None,
                     "can_test": bool(item["rule"].get("test_unit")), "test": test, "problems": problems})
    if record["run"] and record["run"].get("state") == "running" and not run_active(record):
        # It may have ended since the record was read. The end is written before the lock is let go, so read once more.
        record = reserve_record()
    row, testing = record["run"], record["testing"]
    if row:
        if row.get("state") == "running" and not run_active(record):
            row.update(state="interrupted", error="Overtagelsen blev afbrudt. Se, hvad der kører, og prøv igen." if row.get("what") == "takeover"
                       else "Tilbageleveringen blev afbrudt. Se, hvad der kører, og prøv igen.")
        row = {k: row.get(k) for k in (*RUN_FIELDS, "unit", "steps")}
    main["dead_since"] = main_dead_since(conf, main, all(r["running"] is False for r in rows))
    hold, active = record["hold"], record["active"]
    seen = witness_view(witness, ask(), main["state"]) if witness else None
    ready = all(r["ready"] for r in rows) and (not seen or seen["state"] == "ok")  # a doubtful witness wants attention
    return {"configured": bool(rows), "ready": ready if rows else None, "witness": seen,
            "danger": main["state"] == "up" and not hold and any(r["running"] for r in rows),
            "hold": {"at": int(hold["at"]), "by": hold.get("by")} if hold else None,
            "active": {"at": int(active["at"]), "restarted": active.get("boot") != read_text(BOOT_ID).strip()} if active else None,
            "main": main, "items": rows, "run": row,
            "testing": testing.get("id") if testing and held("_test", testing) else None, "history": record["history"][:20]}


def log(conf, kind, name):
    if kind == "docker" and CONTAINER.fullmatch(name) and not is_locked(conf, name) and \
            any(c["name"] == name for c in need_containers()):
        out = run(["docker", "logs", "--tail", str(LOG_LINES), name])[1]
    elif kind == "service" and (name in {u for u, _, _ in configured(conf["raw"], "services")} or
                                name in {u["unit"] for u in standby_units(conf["raw"])} or
                                name in {r["test_unit"] for r in conf["reserve"].values() if r.get("test_unit")}):
        out = run(["journalctl", "-u", name, "-n", str(LOG_LINES), "--no-pager", "-o", "short-iso"])[1]
    elif kind == "job" and JOB_ID.fullmatch(name) and os.path.isfile(job_file(name, ".log")):
        with open(job_file(name, ".log"), encoding="utf-8", errors="replace") as fh:
            out = fh.read()
    else:
        raise Refused("Loggen findes ikke")
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out)[-LOG_BYTES:]


def stats():
    code, out = run(["docker", "stats", "--no-stream", "--format", "{{json .}}"], merge=False)
    rows = {}
    for line in out.splitlines() if not code else []:
        try:
            row = json.loads(line)
            rows[row["Name"]] = {"cpu": row.get("CPUPerc", ""), "memory": str(row.get("MemUsage", "")).split(" / ")[0]}
        except (ValueError, KeyError, TypeError):
            continue
    return rows


def hardware():
    code, out = run(["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,FSTYPE,MODEL,TRAN"], merge=False)
    try:
        disks = json.loads(out).get("blockdevices", []) if not code else []
    except ValueError:
        disks = []
    usb, by_id = [], os.path.join(DEV_ROOT, "dev/serial/by-id")
    for name in sorted(os.listdir(by_id)) if os.path.isdir(by_id) else []:
        target = os.path.realpath(os.path.join(by_id, name))
        usb.append({"path": f"/dev/serial/by-id/{name}", "target": "/" + os.path.relpath(target, os.path.realpath(DEV_ROOT)),
                    "name": re.sub(r"^usb-|-if[0-9]+(-port[0-9]+)?$", "", name).replace("_", " ")})
    _, out = run(["lsusb"], merge=False)
    devices = [line.split(": ID ", 1)[1][10:].strip() for line in out.splitlines() if ": ID " in line]
    _, out = run(["ss", "-Hltnup"], merge=False)
    ports = []
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[4].rsplit(":", 1)[-1].isdigit():
            proc = re.search(r'\("([^"]+)"', line)
            ports.append({"proto": cols[0], "port": int(cols[4].rsplit(":", 1)[-1]), "process": proc.group(1) if proc else ""})
    os_name = next((v.strip('"') for k, _, v in (line.strip().partition("=") for line in read_text("/etc/os-release").splitlines())
                    if k == "PRETTY_NAME"), "")
    return {"disks": disks, "usb": usb, "usb_devices": devices, "ports": sorted({(p["proto"], p["port"]): p for p in ports}.values(),
            key=lambda p: (p["port"], p["proto"])), "os": os_name, "kernel": os.uname().release}


def listing(conf):
    try:
        items = containers()
        if items is not None:
            settle_all(conf)
            items = containers() or []
        docker_info = {"installed": items is not None, "ok": items is not None, "items": []}
    except Refused:  # the services, and what the reserve is doing, can still be shown
        items, docker_info = False, {"installed": True, "ok": False, "items": []}
    if items:
        docker_info["items"] = sorted(({**{k: c[k] for k in ("name", "image", "state", "running", "started", "exit_code", "autostart", "web_port", "web_https",
                                                             "folders", "health", "restarts")},
                                        "ports": sorted({p for p, _ in c["ports"]}), "app": c["app"],
                                        "locked": is_locked(conf, c["name"])} for c in items), key=lambda i: i["name"].lower())
    if items is None or items is False:  # docker cannot be asked; the modules' dead jobs do not need it
        settle_all(conf, modules_only=True)
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    apps = []
    for spec in sorted(all_specs(), key=lambda s: (s.get("order", 100), s["id"])):
        row = hide_secrets(spec)
        match = [c for c in items or [] if c["name"] == spec["id"]]
        c = match[0] if match and match[0]["app"] == spec["id"] else None
        state = c["state"] if c else "unknown" if items is False else "missing"
        row.update(state=state, status=state if c else "", running=bool(c and c["running"]), image_id=c["image_id"] if c else "",
                   started=c["started"] if c else "", conflict=bool(match and not c),
                   job=next((j["id"] for j in jobs if j.get("app") == spec["id"] and j.get("state") in ("queued", "running")), None))
        apps.append(row)
    disk = shutil.disk_usage(DATA if os.path.isdir(DATA) else "/")
    return {"version": HELPER_VERSION, "docker": docker_info, "apps": apps, "services": services(conf), "standby": standby(),
            "user_services": [{"unit": u, "name": n, "stop": s} for u, n, s in configured(conf["raw"], "user_services")],
            "standby_services": standby_services(conf),
            "reserve": reserve_status(conf, False if items is False else items or []), "main_down": main_down(conf), "jobs": [{k: j.get(k) for k in ("id", "app", "what", "state", "step", "started", "finished", "error", "warning")}
                                                   for j in jobs[:20]],
            "disk": {"total": disk.total, "free": disk.free, "min_free": int(conf["min_free_gb"] * 1e9)},
            "removed": removed_list(), "allow_custom": conf["allow_custom"]}


def recover_all(conf, boot=False):
    # Standby must never start by itself after a reboot. Disabling is too late for the boot that is going on, so the boot
    # unit also stops it (even when it is only about to start). Any other recover may come in the middle of a takeover.
    stop = boot and main_down(conf) is not True
    for row in standby_units(conf["raw"]):
        if unit_show(row["unit"]).get("UnitFileState") in ("enabled", "enabled-runtime"):
            run(["systemctl", "disable", row["unit"]], timeout=60)
        if stop:
            run(["systemctl", "stop", "--no-block", row["unit"]])
    clean_backup_tmp()
    if containers() is None:
        settle_all(conf, modules_only=True)
        return {"recovered": 0}
    settle_all(conf)
    # Docker itself starts "always" apps at boot; one whose host folder is no longer safe is stopped again.
    items = containers() or []
    for spec in all_specs():
        try:
            check_host_folders(conf, spec)
        except (Refused, OSError):
            c = next((c for c in items if c["name"] == spec["id"] and c["app"] == spec["id"]), None)
            if c and c["running"]:
                docker("stop", c["id"], timeout=180)
    tmp = os.path.join(STATE, "tmp")
    for name in os.listdir(tmp) if os.path.isdir(tmp) else []:
        path = os.path.join(tmp, name)
        if name.endswith(".env") and time.time() - os.lstat(path).st_mtime > 3600:
            os.unlink(path)
    return {}


def update_helper(version):
    """Installs the helper of a release. The caller only picks the version: the files come from SOURCE straight into a folder
    only root can change, and an older or equal helper is refused, so this cannot bring an old mistake back."""
    if not VERSION.fullmatch(version):
        raise Refused("Ukendt version")
    user = os.environ.get("SUDO_USER", "")
    if not user or user == "root":
        raise Refused("Serverdelen kan kun opdateres gennem kiosk-brugeren")
    with Lock("_update", 0) as lock:
        if not lock.got:
            raise Refused("Serverdelen er ved at blive opdateret")
        with tempfile.TemporaryDirectory(dir=state_dir("tmp")) as folder:
            os.mkdir(os.path.join(folder, "catalog"), 0o700)
            for name in ("scripts/machine-root.py", "scripts/setup-machine.sh", "catalog/apps.json"):
                try:
                    with urllib.request.urlopen(SOURCE.format(version) + name, timeout=20) as reply:
                        body = reply.read(1_000_001)
                except (OSError, ValueError, http.client.HTTPException):
                    raise Refused("Den nye serverdel kunne ikke hentes") from None
                if len(body) > 1_000_000:
                    raise Refused("Den nye serverdel er for stor")
                with open(os.path.join(folder, name.removeprefix("scripts/")), "wb") as fh:
                    fh.write(body)
            source = read_text(os.path.join(folder, "machine-root.py"))
            found = re.search(r"^HELPER_VERSION = ([0-9]{1,6})$", source, re.M)
            if not found or int(found[1]) <= HELPER_VERSION:
                raise Refused("Serverdelen er allerede så ny som den udgave")
            try:
                compile(source, "machine-root.py", "exec")
            except (SyntaxError, ValueError):
                raise Refused("Den nye serverdel er ikke hel") from None
            try:
                done = subprocess.run([BASH, os.path.join(folder, "setup-machine.sh")], env={**ENV, "SUDO_USER": user}, cwd="/",
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90, check=False)
            except (OSError, subprocess.TimeoutExpired):
                raise Refused("Opsætningen af den nye serverdel blev ikke færdig") from None
            if done.returncode:
                raise Refused(last_line(done.stdout.decode("utf-8", "replace"), "Opsætningen af den nye serverdel fejlede"))
    return {"version": int(found[1])}


def read_stdin():
    data = sys.stdin.buffer.read(STDIN_BYTES + 1)
    if len(data) > STDIN_BYTES:
        raise Refused("Beskrivelsen er for stor")
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refused("Beskrivelsen er ikke gyldig JSON") from None


def through_sudo():
    return "SUDO_USER" in os.environ or "SUDO_UID" in os.environ


def answer(args):
    conf = load_conf()
    n = len(args)
    if args == ["list"]:
        return listing(conf)
    if args == ["stats"]:
        return stats()
    if args == ["hardware"]:
        return hardware()
    if args == ["catalog"]:
        return {"apps": sorted(load_catalog().values(), key=lambda e: (e.get("order", 100), e["catalog"])),
                "allow_custom": conf["allow_custom"]}
    if args == ["recover"]:
        return recover_all(conf)
    if args == ["recover", "--boot"]:
        if through_sudo():
            raise Refused("--boot kan kun bruges, når maskinen starter")
        try:
            return recover_all(conf, boot=True)
        finally:
            run_hooks(AT_BOOT, conf)
    if n == 3 and args[0] == "docker":
        return docker_action(conf, args[1], args[2])
    if n == 3 and args[0] == "service":
        return service_action(conf, args[1], args[2])
    if n == 3 and args[0] == "log":
        return {"log": log(conf, args[1], args[2])}
    if n == 2 and args[0] == "standby" and args[1] in ("overtag", "tilbage"):
        reply = standby(args[1])
        if not reply or not reply["ok"]:
            raise Refused("Reserven svarer ikke")
        return {}
    if args == ["reserve", "status"]:
        return reserve_status(conf)
    if n == 2 and args[0] == "reserve" and args[1] in ("takeover", "giveback"):
        return reserve_start(conf, args[1])
    if args in (["reserve", "hold"], ["reserve", "unhold"]):
        return reserve_hold(conf, args[1] == "hold")
    if n == 3 and args[:2] == ["reserve", "run"] and args[2] in ("takeover", "giveback"):
        return reserve_run(conf, args[2], background=True)
    if (n == 3 and args[:2] == ["reserve", "test"] or n == 4 and args[:3] == ["reserve", "run", "test"]) and \
            (APP_ID.fullmatch(args[-1]) or UNIT.fullmatch(args[-1])):
        return test_start(conf, args[2]) if n == 3 else test_run(conf, args[3])
    if n == 2 and args[0] == "job":
        return run_job(conf, args[1])
    if n == 2 and args[0] == "update":
        return update_helper(args[1])
    if args == ["images", "clean"]:
        return images_clean(conf)
    if n == 3 and args[:2] == ["data", "delete"]:
        return data_delete(args[2])
    if n == 4 and args[:2] == ["data", "restore"] and APP_ID.fullmatch(args[3]):
        return data_restore(conf, args[2], args[3])
    if n == 3 and args[:2] == ["apps", "standby"] and args[2] in ("start", "stop"):
        return standby_apps(conf, args[2])
    if args == ["apps", "standby", "start", "--uanset"]:
        if through_sudo():
            raise Refused("--uanset kan kun bruges af root direkte, ikke gennem sudo")
        return standby_apps(conf, "start", force=True)
    if args == ["app", "install"]:
        spec = build_spec(read_stdin(), conf, load_catalog())
        items = need_containers()
        if any(c["name"] in (spec["id"], spec["id"] + OLD) for c in items):
            raise Refused(f"Navnet {spec['id']} bruges allerede af en anden container")
        check_devices(spec)
        check_ports(spec, conf, items)
        return queue_job(conf, spec["id"], "install", spec)
    if n >= 3 and args[0] == "app" and APP_ID.fullmatch(args[2]):
        verb, app = args[1], args[2]
        if n == 3 and verb == "edit":
            old = read_spec(app)
            if not old:
                raise Refused("Appen findes ikke")
            spec = build_spec(read_stdin(), conf, load_catalog(), old)
            check_devices(spec)
            check_ports(spec, conf, need_containers(), old)
            return queue_job(conf, app, "edit", spec)
        if n == 3 and verb == "get":
            spec = read_spec(app)
            if not spec:
                raise Refused("Appen findes ikke")
            return {"app": hide_secrets(spec)}
        if n == 3 and verb in ("start", "stop", "restart", "remove"):
            return app_simple(conf, verb, app)
        if n == 3 and verb in ("update", "backup"):
            if not read_spec(app):
                raise Refused("Appen findes ikke")
            return queue_job(conf, app, verb)
        if n == 3 and verb == "backups":
            return {"backups": backups(app)}
        if n == 4 and verb == "restore" and BACKUP.fullmatch(args[3]):
            if not read_spec(app) or not any(b["file"] == args[3] for b in backups(app)):
                raise Refused("Backuppen findes ikke")
            return queue_job(conf, app, "restore", file=args[3])
    if args and args[0] in HANDLERS:  # last, so a module can never take over one of the commands above
        return HANDLERS[args[0]](conf, args)
    raise Refused("Ukendt handling")


# >>> rootsrc: made by tools/build_root.py, change the files in rootsrc/ instead >>>

# ---- rootsrc/00_imports.py
# Every import a module in rootsrc/ needs beyond the ones at the top of the helper. Modules never import themselves.
import base64
import binascii
import collections
import configparser
import contextlib
import copy
import datetime
import glob
import grp
import gzip
import hashlib
import hmac
import io
import ipaddress
import math
import pwd
import resource
import select
import struct
import urllib.parse
import uuid
import xml.etree.ElementTree
import xml.sax.saxutils
import zipfile
import zlib


# ---- rootsrc/01_hooks.py
# Hooks the modules fill in. They share one namespace with the core, so a module adds to these and never replaces them.
#
# HANDLERS: first word of the command -> func(conf, args) -> dict. args is the whole command, the first word included.
#   A stream (see webui/stream.py) writes one JSON line and then its bytes to standard output itself and returns None.
# RECOVER: job "what" -> func(conf, job) for a job that died. The job's lock is held, and "phase" may be None (the job never
#   started). A module's "what" must not be one of APP_JOBS; its jobs never get the app clean-up, also without a hook.
# BEFORE_TAKEOVER: func(conf, run), run is the reserve's Run. AT_BOOT: func(conf), only from "recover --boot".
HANDLERS = {}
RECOVER = {}
BEFORE_TAKEOVER = []
AT_BOOT = []
APP_JOBS = ("install", "edit", "update", "backup", "restore")
HOOK_SECONDS = 90  # a takeover never waits longer than this for one hook
# The "app" of a job is its lock name: <id> (also "share", "store", "feature"), vm-<id> or disk-<something>.
JOB_APP = re.compile(r"[a-z0-9][a-z0-9-]{1,30}|vm-[a-z0-9][a-z0-9-]{1,30}|disk-[A-Za-z0-9][A-Za-z0-9_.:+-]{0,99}")


def run_hooks(hooks, *args):
    """A module's hook must never stop or stall what it is hooked into: errors are only logged, a hang is left behind."""
    for hook in list(hooks):
        def attempt(hook=hook):
            try:
                hook(*args)
            except BaseException:
                print(traceback.format_exc(), file=sys.stderr)

        thread = threading.Thread(target=attempt, daemon=True)
        try:
            thread.start()
        except RuntimeError:  # no more threads: go on without this hook
            continue
        thread.join(HOOK_SECONDS)


def recover_other(conf, job):
    """A module's clean-up of its own job. A broken one must not stop the listing or the other jobs."""
    hook = RECOVER.get(job.get("what"))
    if not hook:
        return
    try:
        hook(conf, job)
    except Refused:
        raise
    except Exception as exc:
        print(traceback.format_exc(), file=sys.stderr)
        raise Refused(f"Den lykkedes ikke ({type(exc).__name__}). Prøv handlingen igen.") from None


# ---- rootsrc/02_places.py
# Places: the only folders data may live in. conf["places"] is [{id, name, path, min_free_gb}], "system" (DATA) first.
# Rows of machine.json that cannot be used are in conf["bad_places"] as [{id, name, path, error}], never in "places".
RESERVE_ROOT = "/srv/reserve"
RESERVE_OPEN = "/srv/reserve/kiosk"  # the only part of the reserve's disk that is ours
ZIGBEE_ROOT = "/srv/zigbee-reserve"
DRIVES = "/srv/drev"  # disks taken into use are mounted here
PLACE_NEVER = ("/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run", "/sbin",
               "/sys", "/usr", "/var")
MAX_PLACES = 24


def path_inside(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def path_overlaps(a, b):
    return path_inside(a, b) or path_inside(b, a)


def protected_path(path):
    """True for what must never be deleted, remounted, shared or opened: the reserve's data, or a folder that holds it."""
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path:
        return True
    plain = os.path.normpath("/" + path.lstrip("/"))
    return any(not path_inside(p, RESERVE_OPEN) and (path_overlaps(p, RESERVE_ROOT) or path_overlaps(p, ZIGBEE_ROOT))
               for p in (plain, os.path.realpath(plain)))


def place_error(path, taken):
    """Why this folder cannot be a place, or None."""
    if not isinstance(path, str) or len(path) > 200 or not HPATH.fullmatch(path) or os.path.normpath(path) != path \
            or path.startswith("//"):
        return "Stien er ikke gyldig"
    if protected_path(path):
        return "Stien rummer reservens data og kan ikke bruges"
    if any(path_inside(path, folder) for folder in PLACE_NEVER):
        return "Stien ligger i systemets egne mapper"
    if any(path_overlaps(path, other) for other in taken):
        return "Stien overlapper et andet sted"
    try:
        if path_inside(path, DRIVES):  # an empty mount point would silently fill the system disk
            name = path[len(DRIVES) + 1:].split("/")[0]
            if not name or not os.path.ismount(os.path.join(DRIVES, name)):
                return "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen."
        if os.path.realpath(path) != path or not os.path.isdir(path):
            return "Mappen findes ikke eller går gennem en genvej"
        info = os.lstat(path)
        if not root_only_path(path) or info.st_uid not in (0, ROOT_UID) or info.st_mode & 0o022:
            return "Mappen eller en mappe over den kan ændres af andre end root"
    except (OSError, ValueError):
        return "Mappen kan ikke læses"
    return None


def load_places(raw, min_free):
    """{"places": [...], "bad_places": [...]} from machine.json; never raises."""
    good = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e7
    spare = float(min_free) if good(min_free) else 5.0
    places, bad = [{"id": "system", "name": "Systemdisken", "path": DATA, "min_free_gb": spare}], []
    rows = raw.get("places")
    if rows is not None and not isinstance(rows, list):
        bad.append({"id": "", "name": "places", "path": "", "error": "places i machine.json skal være en liste"})
        rows = []
    for number_, row in enumerate(rows or []):
        row = row if isinstance(row, dict) else {}
        pid, name, path, free = row.get("id"), row.get("name"), row.get("path"), row.get("min_free_gb", spare)
        pid = pid if isinstance(pid, str) and APP_ID.fullmatch(pid) else ""
        named = isinstance(name, str) and 0 < len(name.strip()) <= 40 and name.isprintable()
        if number_ >= MAX_PLACES:
            error = "Der er for mange steder i machine.json"
        elif not pid or any(p["id"] == pid for p in places):
            error = "Stedets id er ikke gyldigt eller bruges allerede"
        elif not named:
            error = "Stedets navn mangler eller er for langt"
        elif not good(free):
            error = "min_free_gb skal være et tal"
        else:
            error = place_error(path, [p["path"] for p in places])
        if error:
            bad.append({"id": pid, "name": clean(name, 40) if isinstance(name, str) else "",
                        "path": clean(path) if isinstance(path, str) else "", "error": error})
        else:
            places.append({"id": pid, "name": name.strip(), "path": path, "min_free_gb": float(free)})
    return {"places": places, "bad_places": bad}


def place_of(conf, pid):
    """The place with that id, or a refusal the page can show."""
    found = next((p for p in conf["places"] if p["id"] == pid), None)
    if found:
        return found
    why = next((p["error"] for p in conf["bad_places"] if pid and p["id"] == pid), "Vælg et sted på listen.")
    raise Refused(f"Stedet kan ikke bruges: {why}")

# <<< rootsrc <<<


def main():
    if os.geteuid() != 0:
        print("must run as root", file=sys.stderr)
        return 1
    os.umask(0o077)
    try:
        reply = answer(sys.argv[1:])
        if reply is None:  # a module's stream already wrote everything itself
            return 0
        reply = {"ok": True, **reply}
        print(json.dumps(reply, ensure_ascii=False))
        return 0 if reply["ok"] else 3
    except Refused as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 3
    except OSError as exc:
        print(json.dumps({"ok": False, "error": f"Fejl på maskinen: {exc.strerror or exc}"}, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    sys.exit(main())
