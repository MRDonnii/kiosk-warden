#!/usr/bin/python3 -I
"""Kiosk Warden "Server", root part. helper-version: 12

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

HELPER_VERSION = 12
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
OWN_IDS = ("delt", "feature", "filer", "files", "share", "store", "vm", "vms")  # folders in a place and job lock names
OWN_ID_STARTS = ("vm-", "disk-")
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
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:  # a full disk: the old file stays, and nothing is left beside it
        os.unlink(tmp)
        raise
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
    wanted = spec.get("id")
    # An app that already has such a name keeps working; a new one would share a folder or a lock with Warden's own things.
    if not old and isinstance(wanted, str) and (wanted in OWN_IDS or wanted.startswith(OWN_ID_STARTS)):
        raise Refused("Navnet bruges af Kiosk Warden selv. Vælg et andet navn.")
    if not old and isinstance(wanted, str) and APP_ID.fullmatch(wanted) and \
            os.path.lexists(os.path.join(os.path.dirname(APPS), "stacks", wanted + ".json")):  # also one without containers now
        raise Refused("Der er allerede en app med det navn")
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
        if here.st_mode & 0o022 and not (here.st_mode & stat.S_ISVTX and child.st_uid in (0, ROOT_UID)) \
                and not drive_shared(parent, here):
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


def docker_says(out, fallback):
    """Docker's own last line, except where the page can say it better."""
    taken = re.search(r":([0-9]{1,5})(?:/(?:tcp|udp))?\b[^\n]*(?:address already in use|port is already allocated)", out)
    if taken:
        return f"Porten {taken[1]} bruges lige nu af et andet program på maskinen. Stop det, eller giv appen en anden port."
    return last_line(out, fallback)


def docker_ok(*args, timeout=60, log=None, fallback="Docker kunne ikke udføre det"):
    code, out = docker(*args, timeout=timeout, log=log)
    if code == 127:
        raise Refused("Docker er ikke installeret")
    if code:
        raise Refused(docker_says(out, fallback))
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
        if isinstance(job, Job):  # "ok" alone would read as "updated"
            job.save(warning="En ny version kunne ikke hentes, så den, der allerede var her, bruges stadig.")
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
    # Newest first by the time it was asked for: ids only count whole seconds and end in random letters, so two jobs
    # from the same second would otherwise swap places (and hide a failed update behind the install before it).
    return sorted((r for r in rows if r.get("id")),
                  key=lambda r: (r["t"] if isinstance(r.get("t"), (int, float)) else 0, str(r["id"])), reverse=True)


def prune_jobs():
    done = [j for j in all_jobs() if j.get("state") in ("ok", "failed")]
    for job in done[50:]:
        for ext in (".json", ".log", ".spec"):
            try:
                os.unlink(job_file(job["id"], ext))
            except FileNotFoundError:
                pass


def interrupted(job):
    """What an ended job says. Only an app's own jobs put things back; the others are simply started again."""
    what = str(job.get("what"))
    if job.get("phase") == "committed":
        return "Jobbet blev afbrudt til sidst, men ændringen er gennemført. Se, om appen kører."
    return "Jobbet blev afbrudt (fx af en genstart). " + (
        "Det, der var gjort, er rullet tilbage." if what in APP_JOBS or what.startswith("stack-") else "Start det igen.")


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
                       error=interrupted(job) if job["state"] == "running"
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
            raise Refused(f"{str(exc).rstrip('.')}. Den gamle version kører videre.") from None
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
    run_hooks(BEFORE_TAKEOVER, conf, row, together=True)  # the takeover waits 90 s for all of them, not for each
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
    clean_tmp()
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
    return {}


def clean_tmp():
    """What killed jobs left in the work folder. Nothing in use is this old: no job lives a day or through a restart."""
    tmp = os.path.join(STATE, "tmp")
    up = read_text("/proc/uptime").split()
    booted = time.time() - float(up[0]) if up else 0
    for name in os.listdir(tmp) if os.path.isdir(tmp) else []:
        path = os.path.join(tmp, name)
        try:
            info = os.lstat(path)
            if info.st_mtime >= booted and time.time() - info.st_mtime < (3600 if name.endswith(".env") else 86400):
                continue
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.unlink(path)
        except OSError:
            continue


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
    except (UnicodeDecodeError, ValueError, RecursionError):  # the last one: thousands of brackets inside each other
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
import ssl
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
# AFTER_FEATURE: func(conf, name). The feature installer calls run_hooks(AFTER_FEATURE, conf, name) when the packages of
#   the feature "compose", "shares" or "vms" are in place.
# DRIVE_BACK: func(conf, mountpoint), when one of our drives was mounted: at boot, and after somebody put it in again.
# DRIVE_GONE: func(conf, mountpoint), when one of our drives was taken out while it was mounted. Whatever still holds it open
#   must let go; the dead mount is taken away afterwards.
HANDLERS = {}
RECOVER = {}
BEFORE_TAKEOVER = []
AT_BOOT = []
AFTER_FEATURE = []
DRIVE_BACK = []
DRIVE_GONE = []
APP_JOBS = ("install", "edit", "update", "backup", "restore")
HOOK_SECONDS = 90  # the longest wait for a hook, and for all of BEFORE_TAKEOVER's together
# The "app" of a job is its lock name: <id> (also "share", "store", "feature"), vm-<id> or disk-<something>.
JOB_APP = re.compile(r"[a-z0-9][a-z0-9-]{1,30}|vm-[a-z0-9][a-z0-9-]{1,30}|disk-[A-Za-z0-9][A-Za-z0-9_.:+-]{0,99}")


def run_hooks(hooks, *args, together=False):
    """A module's hook must never stop or stall what it is hooked into: errors are only logged, a hang is left behind.
    together: HOOK_SECONDS is for all of them; a later hook is still started, but may get no waiting time."""
    deadline = time.monotonic() + HOOK_SECONDS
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
        thread.join(max(0, deadline - time.monotonic()) if together else HOOK_SECONDS)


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
               "/sys", "/usr", "/var", "/srv/net")  # /srv/net: network drives, never looked at by every command
MAX_PLACES = 24
SHARE_GROUP = "kw-share"  # who may write in shared folders: the sharing users and the files page's own user
DRIVE_MOUNTS = "/proc/self/mounts"

# Warden's own top folders in a place, by what they hold (the apps have a folder with their id beside these).
PLACE_OWN = {".backup": "backups", ".stack-backup": "backups", ".removed": "trash", ".stack-removed": "trash",
             "vm": "vms", "vms": "vms"}


def app_ids():
    """The ids of all installed apps, of both kinds. Their folders are never shared, opened or given other rights."""
    folder = os.path.join(os.path.dirname(APPS), "stacks")
    try:
        names = os.listdir(folder)
    except OSError:
        names = []
    return {s["id"] for s in all_specs() if isinstance(s.get("id"), str)} | {n.split(".")[0] for n in names if n.endswith(".json")}


def share_gid(create=True):
    """The gid of kw-share, made when asked; None when it is not there."""
    try:
        return grp.getgrnam(SHARE_GROUP).gr_gid
    except KeyError:
        if not create:
            return None
    run(["groupadd", "--system", "--", SHARE_GROUP])
    try:
        return grp.getgrnam(SHARE_GROUP).gr_gid
    except KeyError:
        raise Refused("Gruppen til delte mapper kunne ikke oprettes.") from None


def drive_shared(folder, info):
    """True when the group that may write in the top folder of a mounted drive is kw-share, whose accounts reach files only
    through Samba and the files page. NTFS and exFAT are mounted that way; on others it means the whole drive is shared."""
    if folder == DRIVES or not path_inside(folder, DRIVES) or info.st_mode & 0o002 or info.st_gid != share_gid(create=False):
        return False
    mountpoint = os.path.join(DRIVES, folder[len(DRIVES) + 1:].split("/")[0])
    return any(len(f) > 1 and f[1] == mountpoint for f in (line.split() for line in read_text(DRIVE_MOUNTS).splitlines()))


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
        others_write = info.st_mode & (0o002 if drive_shared(path, info) else 0o022)
        if not root_only_path(path) or info.st_uid not in (0, ROOT_UID) or others_write:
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


# ---- rootsrc/60_feature.py
# Optional packages, installed only when asked: "feature list" and "feature install compose|shares|vms" (a job with apt).
# The shares services are left masked and disabled, so nothing is shared before the shares module has written its own safe
# setup: it unmasks and enables them itself. libvirt is started, but its default network (with its own DNS server) never is.
FEATURE_SETS = {
    "compose": {"name": "Apps (Docker Compose)", "packages": ("docker-compose-v2",), "optional": (), "masks": (), "space_gb": 0.5},
    "shares": {"name": "Netværksdeling (Samba)", "packages": ("samba", "wsdd"), "optional": ("samba-vfs-modules", "wsdd-server", "avahi-daemon"),
               "masks": ("smbd.service", "nmbd.service", "samba-ad-dc.service", "wsdd.service", "wsdd-server.service"),
               "space_gb": 0.5},
    "vms": {"name": "Virtuelle maskiner",
            "packages": ("qemu-system-x86", "qemu-utils", "libvirt-daemon-system", "libvirt-clients", "virtinst", "ovmf", "swtpm",
                         "swtpm-tools", "dnsmasq-base", "ipxe-qemu", "novnc", "genisoimage"), "optional": (),
            "masks": ("libvirtd.service", "libvirtd.socket", "libvirtd-ro.socket", "libvirtd-admin.socket",
                      "virtnetworkd.service", "virtnetworkd.socket"), "space_gb": 2.0},
}
# wsdd-server: where newer Ubuntus keep the service that makes the machine show up in Windows. avahi-daemon: the name
# <machine>.local for Macs; the desktop has it, a server install does not.
# Upgrading one of these would restart containers, DNS or the network while the house depends on them.
FEATURE_CRITICAL = ("docker.io", "docker-ce", "containerd", "containerd.io", "runc", "unbound", "network-manager", "systemd",
                    "netplan.io")
FEATURE_PACKAGE_ENV = {"DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l", "NEEDRESTART_SUSPEND": "1",
                       "APT_LISTCHANGES_FRONTEND": "none"}
FEATURE_APT = ("-o", "DPkg::Lock::Timeout=600", "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold")
FEATURE_NET_AUTOSTART = "/etc/libvirt/qemu/networks/autostart/default.xml"
FEATURE_SECONDS = 1800


def feature_installed(package):
    code, out = run(["dpkg-query", "-W", "-f=${db:Status-Status}", package], merge=False)
    return not code and out.strip() == "installed"


def feature_marker(fid):
    return os.path.join(STATE, f"feature-{fid}.masked")


def feature_ready(fid):
    """Installed and finished. A marker means an earlier install stopped halfway."""
    if os.path.lexists(feature_marker(fid)):
        return False
    if fid == "compose":
        return not docker("compose", "version", timeout=30, merge=False)[0]
    return all(feature_installed(p) for p in FEATURE_SETS[fid]["packages"])


def feature_list(conf):
    busy = next((j for j in (all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else [])
                 if j.get("app") == "feature" and j.get("state") in ("queued", "running")), None)
    rows = [{"id": fid, "name": row["name"], "installed": feature_ready(fid), "partial": os.path.lexists(feature_marker(fid)),
             "packages": list(row["packages"]), "job": busy["id"] if busy and busy.get("feature") == fid else None}
            for fid, row in FEATURE_SETS.items()]
    return {"features": rows}


def feature_space(conf, fid):
    need = conf["min_free_gb"] + FEATURE_SETS[fid]["space_gb"]
    free = free_gb("/")
    if free < need:
        raise Refused(f"Der er ikke plads nok på systemdisken: {free:.1f} GB ledig, og der skal bruges {need:.1f} GB.")


def feature_exec(args, job, timeout=FEATURE_SECONDS, capture=False):
    """A package command with no questions and no service restarts. Its output goes to the job's log as it comes."""
    env = {**ENV, **FEATURE_PACKAGE_ENV}
    if not capture:
        job.log.flush()
    try:
        done = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture else job.log,
                              stderr=subprocess.STDOUT, timeout=timeout, check=False)
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    return done.returncode, done.stdout.decode("utf-8", "replace") if capture else ""


def feature_packages(row, job):
    """The required packages plus those of the optional ones this Ubuntu has."""
    found = [p for p in row["optional"] if not feature_exec(["apt-cache", "show", "--no-all-versions", p], job, 60, True)[0]]
    return [*row["packages"], *found]


def feature_simulate(packages, job):
    """What apt would do; refuses anything that removes, downgrades or restarts something the house needs."""
    code, out = feature_exec(["apt-get", "-s", *FEATURE_APT, "install", "--no-install-recommends", "--no-remove", "-y", "--",
                              *packages], job, 900, True)
    job.log.write(out[-20_000:])
    job.log.flush()
    for line in out.splitlines():
        word = line.split()
        if len(word) > 1 and word[0] in ("Remv", "Purg"):
            raise Refused(f"Installationen ville fjerne pakken {word[1]}. Intet er ændret.")
        found = re.match(r"Inst (\S+) \[([^\]]+)\] \((\S+)", line)
        if not found:
            continue
        name, old, new = found[1].split(":")[0], found[2], found[3]
        if not run(["dpkg", "--compare-versions", new, "lt", old])[0]:
            raise Refused(f"Installationen ville nedgradere pakken {name}. Intet er ændret.")
        if name in FEATURE_CRITICAL:
            raise Refused(f"Installationen ville også opdatere {name}, som huset bruger lige nu. "
                          "Kør systemopdateringerne først, og prøv igen.")
    if code:
        raise Refused("Pakkerne kan ikke installeres: " + last_line(out, "apt-get fejlede"))


def feature_mask(fid):
    """Before apt: masks the services that do not run yet, so a fresh package cannot start them. The marker is written first
    and remembers which ones, also across a power cut; it exists as long as the install is not finished."""
    if os.path.lexists(feature_marker(fid)):
        units = [u for u in read_text(feature_marker(fid)).split() if u in FEATURE_SETS[fid]["masks"]]
    else:
        units = []
        for unit in FEATURE_SETS[fid]["masks"]:
            show = unit_show(unit)
            if show.get("ActiveState") != "active" and show.get("UnitFileState") != "masked":
                units.append(unit)
        state_dir("tmp")
        atomic_write(feature_marker(fid), "".join(u + "\n" for u in units))
    if units:
        code, out = run(["systemctl", "mask", *units], timeout=60)
        if code:
            raise Refused("Tjenesterne kunne ikke holdes lukket under installationen: " + last_line(out, "systemctl fejlede"))


def feature_finish(fid):
    """After the packages are there: what may open, opens; the marker goes last."""
    units = read_text(feature_marker(fid)).split()
    units = [u for u in units if u in FEATURE_SETS[fid]["masks"]]
    if fid == "shares":
        for unit in units:
            run(["systemctl", "disable", "--now", unit], timeout=100)
    elif fid == "vms" and "libvirtd.service" in units:  # a libvirt somebody already runs is left as it is
        try:
            os.unlink(FEATURE_NET_AUTOSTART)  # before libvirt may start: its dnsmasq would take port 53 on an address
        except FileNotFoundError:
            pass
        if units:
            run(["systemctl", "unmask", *units], timeout=60)
        code, out = run(["systemctl", "enable", "--now", "libvirtd.service"], timeout=120)
        if code:
            raise Refused("libvirt kunne ikke startes: " + last_line(out, "systemctl fejlede"))
        run(["virsh", "-c", "qemu:///system", "net-destroy", "default"], timeout=30)
        run(["virsh", "-c", "qemu:///system", "net-autostart", "default", "--disable"], timeout=30)
    try:
        os.unlink(feature_marker(fid))
    except FileNotFoundError:
        pass


def feature_work_install(conf, job, spec):
    fid = job.data.get("feature")
    row = FEATURE_SETS.get(fid)
    if not row:
        raise Refused("Ukendt pakke")
    if feature_ready(fid):
        job.say("Allerede installeret")
        return
    feature_space(conf, fid)
    job.step("Holder de nye tjenester lukket")
    feature_mask(fid)
    code, out = feature_exec(["dpkg", "--audit"], job, 120, True)
    if out.strip():
        job.step("Færdiggør en afbrudt installation")
        code, _ = feature_exec(["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"], job)
        if code:
            raise Refused("En tidligere installation er ikke færdig, og den kunne ikke færdiggøres. Se jobbets log.")
    job.step("Henter pakkelisterne")
    if feature_exec(["apt-get", *FEATURE_APT, "update"], job, 900)[0]:
        job.say("Pakkelisterne kunne ikke hentes helt; fortsætter med dem, der er her")
    packages = feature_packages(row, job)
    if fid == "compose" and docker("version", "--format", "{{.Client.Version}}", merge=False)[0] == 127:
        packages.append("docker.io")
    job.step("Undersøger, hvad der skal installeres")
    feature_simulate(packages, job)
    job.step("Installerer pakkerne")
    code, _ = feature_exec(["apt-get", *FEATURE_APT, "install", "--no-install-recommends", "--no-remove", "-y", "--", *packages], job)
    if code:
        raise Refused("Installationen lykkedes ikke. Se jobbets log, og prøv igen.")
    missing = [p for p in row["packages"] if not feature_installed(p)]
    if missing:
        raise Refused(f"Pakken {missing[0]} blev ikke installeret. Se jobbets log.")
    job.step("Gør klar")
    feature_finish(fid)
    run_hooks(AFTER_FEATURE, conf, fid)  # the module sets its own things up; if that fails, the page still offers it


def feature_command(conf, args):
    if args == ["feature", "list"]:
        return feature_list(conf)
    if len(args) == 3 and args[1] == "install" and args[2] in FEATURE_SETS:
        if feature_ready(args[2]):
            raise Refused("Pakken er allerede installeret")
        feature_space(conf, args[2])
        private_dir(STATE)
        return queue_job(conf, "feature", "feature-install", feature=args[2])
    raise Refused("Ukendt handling")


HANDLERS["feature"] = feature_command
WORK["feature-install"] = feature_work_install


# ---- rootsrc/61_budget.py
# Memory: what the standby needs is never handed out. "budget" answers in MB; budget_check(conf, mb) is what a virtual
# machine passes before it starts; before a takeover our own virtual machines are shut down if the standby lacks room.
BUDGET_MEMINFO = "/proc/meminfo"
BUDGET_PROC = "/proc"
BUDGET_CGROUP = "/sys/fs/cgroup"
BUDGET_RESERVE_MB = 12288
BUDGET_MARGIN_MB = 512
BUDGET_STOP_SECONDS = 60
BUDGET_VM_PREFIX = "kw-"


def budget_meminfo():
    """(total, available) in MB, or None."""
    found = dict(re.findall(r"^(MemTotal|MemAvailable):\s+([0-9]+) kB", read_text(BUDGET_MEMINFO), re.M))
    if len(found) != 2:
        return None
    return int(found["MemTotal"]) // 1024, int(found["MemAvailable"]) // 1024


def budget_container_mb(cid):
    """What a running container really holds (without file cache it can give back), from its cgroup."""
    for folder in (f"system.slice/docker-{cid}.scope", f"docker/{cid}"):
        base = os.path.join(BUDGET_CGROUP, folder)
        current = read_text(os.path.join(base, "memory.current")).strip()
        if current.isdigit():
            found = re.search(r"^inactive_file ([0-9]+)$", read_text(os.path.join(base, "memory.stat")), re.M)
            return max(0, int(current) - (int(found[1]) if found else 0)) // (1024 * 1024)
    return 0


def budget_virsh(*args, timeout=10):
    return run(["virsh", "-c", "qemu:///system", *args], timeout=timeout, merge=False)


def budget_vm_processes():
    """{name: {pid: resident MB}} of the qemu processes of our own machines; needs no answer from libvirt."""
    out = {}
    try:
        names = os.listdir(BUDGET_PROC)
    except OSError:
        return out
    for pid in names:
        if not pid.isdigit():
            continue
        cmdline = read_text(os.path.join(BUDGET_PROC, pid, "cmdline"))
        found = re.search(r"(?:^|\0)guest=(kw-[A-Za-z0-9_.-]{1,60})[,\0]", cmdline)
        if found:
            rss = re.search(r"^VmRSS:\s+([0-9]+) kB", read_text(os.path.join(BUDGET_PROC, pid, "status")), re.M)
            out.setdefault(found[1], {})[int(pid)] = int(rss[1]) // 1024 if rss else 0
    return out


def budget_registered(vms):
    """Only the machines this program made: a stranger's machine may also be called kw-something. The files' names are
    enough, so a damaged one still counts; with no list at all the name decides, because the standby must get its room."""
    try:
        made = {BUDGET_VM_PREFIX + name[:-5] for name in os.listdir(globals().get("VM_SPECS", "")) if name.endswith(".json")}
    except OSError:
        made = set()
    return [vm for vm in vms if vm["name"] in made] if made else vms


def budget_vm_rss():
    """{name: resident MB} of our own machines."""
    return {name: sum(pids.values()) for name, pids in budget_vm_processes().items()}


def budget_vms():
    """Our running (or paused) virtual machines: [{name, mb (allocated), rss}]."""
    code, out = budget_virsh("list", "--name")
    rss, rows = budget_vm_rss(), []
    if code:  # libvirt is missing or hangs; machines that run anyway still hold their memory
        return [{"name": name, "mb": mb, "rss": mb} for name, mb in sorted(rss.items())]
    for name in out.split():
        if not name.startswith(BUDGET_VM_PREFIX) or not re.fullmatch(r"[A-Za-z0-9_.-]{4,63}", name):
            continue
        code, info = budget_virsh("dominfo", name) if code != 124 else (124, "")  # one that hangs hangs for all of them
        found = re.search(r"^Max memory:\s+([0-9]+) KiB", info, re.M)
        used = rss.get(name, 0)
        rows.append({"name": name, "mb": int(found[1]) // 1024 if found else used, "rss": used})
    return rows


def budget_reserve(conf, items):
    """(MB set aside for the standby, MB it holds right now, ids of the standby's apps)."""
    try:
        rows = reserve_rows(conf)
    except Exception:  # a broken standby list must not take the budget down
        print(traceback.format_exc(), file=sys.stderr)
        rows = []
    wanted = conf["raw"].get("reserve_memory_mb")
    if not (isinstance(wanted, int) and not isinstance(wanted, bool) and 0 <= wanted < 10_000_000):
        wanted = BUDGET_RESERVE_MB if rows or conf["broken"] else 0
    apps = {row["id"] for row in rows if row["kind"] == "app"}
    used = 0
    for row in rows:
        if row.get("unknown"):
            continue
        if row["kind"] == "service":
            _, out = run(["systemctl", "show", row["id"], "--property=MemoryCurrent"], timeout=10)
            found = re.search(r"^MemoryCurrent=([0-9]{1,15})$", out, re.M)
            used += int(found[1]) // (1024 * 1024) if found else 0
    used += sum(budget_container_mb(c["id"]) for c in items if c["running"] and c["name"] in apps)
    return wanted, used, apps


def budget(conf):
    """{total_mb, system_mb, apps_mb, vms_mb, reserve_mb, free_mb}. The standby's share counts whether it runs or not."""
    memory = budget_meminfo()
    if not memory:
        raise Refused("Hukommelsen kan ikke aflæses")
    total, available = memory
    try:
        items = containers() or []
    except Refused:
        items = []
    reserve, held, reserve_apps = budget_reserve(conf, items)
    apps = sum(budget_container_mb(c["id"]) for c in items if c["running"] and c["name"] not in reserve_apps)
    vms = budget_vms()
    used = total - available
    system = max(0, used - apps - held - sum(v["rss"] for v in vms))
    allocated = sum(v["mb"] for v in vms)
    # A standby bigger than its share keeps what it holds; the free figure must not promise that memory to others.
    free = max(0, total - system - apps - allocated - max(reserve, held))
    return {"total_mb": total, "system_mb": system, "apps_mb": apps, "vms_mb": allocated, "reserve_mb": reserve, "free_mb": free}


def budget_check(conf, mb):
    """Refuses to hand out memory the standby needs."""
    whole_number(mb, 1, 10_000_000, "Hukommelsen (MB)")
    row = budget(conf)
    if mb > row["free_mb"]:
        kept = f" Reservens plads ({row['reserve_mb']} MB) bliver ikke brugt." if row["reserve_mb"] else ""
        raise Refused(f"Der er ikke hukommelse nok: der skal bruges {mb} MB, men kun {row['free_mb']} MB er fri.{kept} "
                      "Luk en anden maskine eller app, eller vælg mindre hukommelse.")
    return row


@contextlib.contextmanager
def budget_hold(conf, mb):
    """budget_check, and no other start is checked until the block ends (two machines cannot take the same room)."""
    with Lock("_budget", 60) as lock:
        if not lock.got:
            raise Refused(BUSY)
        yield budget_check(conf, mb)


def budget_make_room(conf, run_):
    """Before a takeover: when the standby lacks room, our own machines are shut down, politely first. Never anything else."""
    until = time.monotonic() + BUDGET_STOP_SECONDS
    try:
        items = containers() or []
    except Refused:
        items = []
    reserve, held, _ = budget_reserve(conf, items)
    if reserve <= 0:
        return
    vms = budget_registered(budget_vms())
    if not vms:
        return
    memory = budget_meminfo()
    need = reserve - held + BUDGET_MARGIN_MB
    if memory and memory[1] >= need:
        return
    chosen, gain = [], memory[1] if memory else None
    for vm in sorted(vms, key=lambda v: (-(v["rss"] or v["mb"]), v["name"])):
        chosen.append(vm["name"])
        if gain is not None:  # unknown memory: the standby goes first, so all of them
            gain += vm["rss"] or vm["mb"]
            if gain >= need:
                break
    print(f"kiosk-warden: shutting down {', '.join(chosen)} to make room for the standby", file=sys.stderr)
    deaf = False  # libvirt does not answer: every call would only take time from the standby
    for name in chosen:
        deaf = deaf or budget_virsh("shutdown", name, timeout=5)[0] == 124
    left = list(chosen)
    while left and not deaf and time.monotonic() < until:
        code, out = budget_virsh("list", "--name", timeout=5)
        deaf = code == 124
        if not code:
            left = [name for name in left if name in out.split()]
        if left and not deaf:
            time.sleep(POLL)
    for name in left:
        deaf = deaf or budget_virsh("destroy", name, timeout=8)[0] == 124
    if deaf:
        budget_vm_end(left)


def budget_vm_end(names):
    """Ends the machines' own processes, as libvirt's "destroy" would have done."""
    for sign, seconds in ((signal.SIGTERM, 5), (signal.SIGKILL, 3)):
        until = time.monotonic() + seconds
        for pid in [pid for name, pids in budget_vm_processes().items() if name in names for pid in pids]:
            with contextlib.suppress(OSError):
                os.kill(pid, sign)
        while time.monotonic() < until:
            if not any(name in names for name in budget_vm_processes()):
                return
            time.sleep(min(POLL, 0.2))


def budget_command(conf, args):
    if args != ["budget"]:
        raise Refused("Ukendt handling")
    return budget(conf)


HANDLERS["budget"] = budget_command
BEFORE_TAKEOVER.append(budget_make_room)


# ---- rootsrc/62_store.py
# The app store: one fixed release of CasaOS-AppStore (Apache-2.0), checked against its SHA-256 before anything in it is
# read. "store refresh" (a job) turns it into an index, one recipe per app and small icons under /var/lib/kiosk-warden-store:
# root's folder, readable by all. Every recipe goes through the same check as a pasted compose file when it is installed.
STORE = "/var/lib/kiosk-warden-store"
STORE_TAG = "v2.0.29"
STORE_SHA256 = "ad0f45a97474ce2237fdf357db4a10bbe2872f1e8b77f6729e230bfe2dae6592"
STORE_URL = f"https://github.com/IceWhaleTech/CasaOS-AppStore/releases/download/{STORE_TAG}/main.zip"
STORE_ZIP_BYTES = 20_000_000
STORE_UNPACKED_BYTES = 150_000_000
STORE_ICON_BYTES = 300_000
STORE_ICON_HOSTS = ("cdn.jsdelivr.net", "raw.githubusercontent.com", "icon.casaos.io")
STORE_MEMBER = re.compile(r"(?:[^/]{1,100}/){0,12}Apps/([A-Za-z0-9][A-Za-z0-9_.-]{0,60})/docker-compose\.yml")
STORE_ICON_TYPES = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}


def store_current():
    return os.path.join(STORE, "current")


def store_index():
    data = trusted_json(os.path.join(store_current(), "index.json"))
    return data if isinstance(data.get("apps"), list) else {}


def store_versions():
    return {a["id"]: a["sha"] for a in store_index().get("apps", [])}


def store_recipe(sid):
    if not isinstance(sid, str) or not APP_ID.fullmatch(sid):
        raise Refused("Appen findes ikke i butikken")
    data = trusted_json(os.path.join(store_current(), "recipes", f"{sid}.json"))
    if data.get("id") != sid or not isinstance(data.get("source"), str):
        raise Refused("Appen findes ikke i butikken. Hent butikken igen.")
    return data


def store_hoist(text):
    """Compose keeps only top level x- keys in its JSON. The store's descriptions of ports, folders and settings sit under
    each service, so they are copied to "x-kw-svc-<name>". Where the layout is not the expected one, nothing is added."""
    lines, extra = text.split("\n"), []
    section, service_indent, key_indent, service = "", None, None, ""
    for number_, line in enumerate(lines):
        bare = line.strip()
        if not bare or bare.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            section, service_indent = bare.split(":")[0], None
            continue
        if section != "services":
            continue
        if service_indent is None:
            service_indent = indent
        if indent == service_indent:
            service, key_indent = bare.rstrip(":"), None
            continue
        if key_indent is None:
            key_indent = indent
        if indent == key_indent and bare == "x-casaos:" and STACK_SERVICE_NAME.fullmatch(service):
            block = []
            for following in lines[number_ + 1:]:
                if following.strip() and len(following) - len(following.lstrip(" ")) <= key_indent:
                    break
                block.append(following[key_indent:])
            if any(b.strip() for b in block):
                extra += [f"x-kw-svc-{service}:", *block]
    return text if not extra else text.rstrip("\n") + "\n" + "\n".join(extra).rstrip("\n") + "\n"


def store_download(job):
    """The release's zip in a file of our own; refused unless it is exactly the one this version of the helper expects."""
    path = os.path.join(state_dir("tmp"), f"store-{secrets.token_hex(6)}.zip")
    digest, size = hashlib.sha256(), 0
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as out:
            try:
                with urllib.request.urlopen(STORE_URL, timeout=60) as reply:
                    while True:
                        part = reply.read(65536)
                        if not part:
                            break
                        size += len(part)
                        if size > STORE_ZIP_BYTES:
                            raise Refused("Butikkens fil er større end ventet")
                        digest.update(part)
                        out.write(part)
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as exc:
                job.say(f"Hentningen fejlede: {clean(exc)}")
                raise Refused("Butikken kunne ikke hentes. Tjek internetforbindelsen, og prøv igen.") from None
        if digest.hexdigest() != STORE_SHA256:
            raise Refused("Butikkens fil passer ikke med den forventede kontrolsum. Den bruges ikke.")
    except BaseException:
        if os.path.lexists(path):
            os.unlink(path)
        raise
    return path


def store_sources(path):
    """{folder name: compose text} read straight from the zip; nothing is unpacked to disk."""
    out = {}
    try:
        with zipfile.ZipFile(path) as archive:
            rows = archive.infolist()
            if len(rows) > 5000 or sum(r.file_size for r in rows) > STORE_UNPACKED_BYTES:
                raise Refused("Butikkens fil har uventet meget indhold")
            for row in rows:
                found = STORE_MEMBER.fullmatch(row.filename)
                if not found or row.file_size > 250_000:
                    continue
                with archive.open(row) as fh:
                    body = fh.read(250_001)
                if len(body) <= 250_000:
                    out[found[1]] = body.decode("utf-8", "replace")
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise Refused("Butikkens fil er beskadiget") from None
    return out


def store_id(folder, taken):
    base = re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-")[:28] or "app"
    base = base if APP_ID.fullmatch(base) else f"app-{base}"[:28]
    sid, number_ = base, 2
    while sid in taken or sid in STACK_TAKEN_IDS:
        sid, number_ = f"{base}-{number_}", number_ + 1
    return sid


def store_entry(conf, sid, folder, text, total_mb):
    """(index row, recipe) of one app, or None when it is not for this kind of machine."""
    source = store_hoist(text)
    try:
        project, _ = stack_config(source, stack_values(sid, {}, False), {})
    except Refused:
        if source == text:
            raise
        source = text
        project, _ = stack_config(source, stack_values(sid, {}, False), {})
    meta = project.get("x-casaos") if isinstance(project.get("x-casaos"), dict) else {}
    arches = meta.get("architectures")
    if isinstance(arches, list) and arches and "amd64" not in arches:
        return None
    name_line = re.search(r"^name:[ \t]*['\"]?([A-Za-z0-9_.-]{1,60})", text, re.M)
    compose_name = name_line[1] if name_line else ""
    main = stack_main(project, {})
    plan = stack_analyse(conf, project, {
        "id": sid, "place": conf["places"][0], "aliases": {sid, "kwcheck", compose_name.lower(), folder.lower(), main.lower()},
        "env": None, "ports": {}, "folders": {}, "memory_mb": None, "total_mb": total_mb, "meta": None})
    asks = plan["asks"]
    web = plan["web"]
    if web and plan["services"][plan["main"]].get("network_mode") == "host" and web["port"] in STACK_RESERVED_PORTS:
        who = STACK_RESERVED_PORTS[web["port"]]
        stack_ask(asks, "block", "hostport", f"Appen skal bruge porten {web['port']}, som er reserveret til {who}.",
                  f"The app needs port {web['port']}, which is reserved.")
    name = stack_local(meta.get("title"))[:60] or folder
    name = "".join(c for c in name if c.isprintable()).strip() or folder
    category = meta.get("category") if isinstance(meta.get("category"), str) else ""
    row = {"id": sid, "name": name, "tagline": stack_local(meta.get("tagline"))[:200], "category": clean(category, 40),
           "version": clean(str(meta.get("version") or ""), 40), "level": stack_level(asks),
           "reasons": [{"text": a["text"], "en": a["en"]} for a in asks if a["level"] == stack_level(asks) != "ok"][:4],
           "wants_mb": store_wants(project), "web_port": web["port"] if web else None,
           "sha": hashlib.sha256(text.encode()).hexdigest()[:16], "icon": ""}
    recipe = {"id": sid, "dir": folder, "compose_name": compose_name, "name": name, "version": row["version"], "sha": row["sha"],
              "source": source, "icon_url": meta.get("icon") if isinstance(meta.get("icon"), str) else "", "icon_data": ""}
    return row, recipe


def store_wants(project):
    """MB the recipe says it needs (its reservations); 0 when it does not say. The limits are far more generous."""
    total = 0
    for service in project["services"].values():
        deploy = service.get("deploy") if isinstance(service.get("deploy"), dict) else {}
        reserved = ((deploy.get("resources") or {}).get("reservations") or {}).get("memory")
        total += (stack_bytes(reserved) or 0) // 1024 ** 2
    return total


def store_icon_kind(body):
    """png, webp or svg by what the file holds; the name it came under says nothing."""
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "webp"
    head = body[:2000].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith((b"<svg", b"<?xml", b"<!--", b"<!DOCTYPE svg")) and b"<svg" in body[:4000]:
        return "svg"
    return None


def store_icon_url(url):
    """The address to fetch, pinned to the release where it points at the store itself; None for any other host."""
    if not isinstance(url, str) or len(url) > 300 or not re.fullmatch(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9._~@/%+-]*", url):
        return None
    if url.split("/")[2] not in STORE_ICON_HOSTS:
        return None
    # The store's own icons come from GitHub at the pinned release (the CDN refuses a repository this big).
    for own in ("https://cdn.jsdelivr.net/gh/IceWhaleTech/CasaOS-AppStore@main/",
                "https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/main/"):
        if url.startswith(own):
            return f"https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/{STORE_TAG}/{url[len(own):]}"
    return url


def store_fetch_icon(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as reply:
            body = reply.read(STORE_ICON_BYTES + 1)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return body if len(body) <= STORE_ICON_BYTES else None


def store_icons(rows, recipes, folder, job):
    """Fetches the icons, a few at a time; an app without one is simply shown without."""
    todo = [(sid, url) for sid in recipes for url in [store_icon_url(recipes[sid]["icon_url"])] if url]
    found, guard = {}, threading.Lock()
    until = time.monotonic() + 600

    def work():
        while time.monotonic() < until:
            with guard:
                if not todo:
                    return
                sid, url = todo.pop()
            body = store_fetch_icon(url)
            kind = store_icon_kind(body) if body else None
            if kind:
                found[sid] = (kind, body)

    threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(620)
    for row in rows:
        kind, body = found.get(row["id"], (None, None))
        if kind:
            row["icon"] = f"{row['id']}.{kind}"
            store_write(os.path.join(folder, "icons", row["icon"]), body)
            recipes[row["id"]]["icon_data"] = f"data:{STORE_ICON_TYPES[kind]};base64,{base64.b64encode(body).decode()}"
    job.say(f"{len(found)} ikoner hentet")


def store_write(path, body):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(body)
        os.fchmod(fh.fileno(), 0o644)  # the helper's umask would hide it from the web page


def store_folder(path):
    os.makedirs(path, mode=0o755, exist_ok=True)
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != ROOT_UID:
        raise Refused(f"{path} er ikke en mappe, der tilhører root")
    os.chmod(path, 0o755)


def store_switch(name):
    """Makes <name> the store in use, in one step, and removes the others (also what a power cut left)."""
    link = os.path.join(STORE, ".next")
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink(name, link)
    os.replace(link, store_current())
    for other in os.listdir(STORE):
        if other.startswith("v-") and other != name:
            shutil.rmtree(os.path.join(STORE, other), ignore_errors=True)


def store_work_refresh(conf, job, _spec):
    if docker("compose", "version", timeout=30, merge=False)[0]:
        raise Refused(STACK_NO_COMPOSE)
    store_folder(STORE)
    if free_gb(STORE) < 0.3:
        raise Refused("Der er ikke plads nok til butikken på systemdisken")
    job.step("Henter butikken")
    archive = store_download(job)
    try:
        sources = store_sources(archive)
    finally:
        os.unlink(archive)
    if not sources:
        raise Refused("Butikkens fil indeholder ingen apps")
    name = f"v-{secrets.token_hex(6)}"
    folder = os.path.join(STORE, name)
    try:
        for sub in ("", "recipes", "icons"):
            store_folder(os.path.join(folder, sub))
        memory = budget_meminfo()
        rows, recipes, failed = [], {}, 0
        for number_, app in enumerate(sorted(sources, key=str.lower)):
            if not number_ % 20:
                job.step(f"Gennemgår apps ({number_} af {len(sources)})")
            try:
                found = store_entry(conf, store_id(app, recipes), app, sources[app], memory[0] if memory else 8192)
            except Exception as exc:  # one odd recipe must not take the whole store with it
                job.say(f"{app} springes over: {clean(exc)}")
                failed += 1
                continue
            if found:
                rows.append(found[0])
                recipes[found[0]["id"]] = found[1]
        if not rows or failed > len(sources) // 2:
            raise Refused("Butikken kunne ikke læses. Den gamle bruges stadig. Se jobbets log.")
        job.step("Henter ikoner")
        store_icons(rows, recipes, folder, job)
        for sid, recipe in recipes.items():
            store_write(os.path.join(folder, "recipes", f"{sid}.json"), json.dumps(recipe, ensure_ascii=False).encode())
        index = {"release": STORE_TAG, "refreshed": int(time.time()), "skipped": failed, "apps": rows}
        store_write(os.path.join(folder, "index.json"), json.dumps(index, ensure_ascii=False).encode())
        os.sync()
        store_switch(name)
    except OSError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        if exc.errno == errno.ENOSPC:
            raise Refused("Disken er fuld. Den gamle butik bruges stadig.") from None
        raise
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    job.say(f"{len(rows)} apps er klar")


def store_list(conf):
    index = store_index()
    installed = {r["store_id"] for r in stack_all() if r.get("store_id")}
    busy = next((j["id"] for j in (all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else [])
                 if j.get("app") == "store" and j.get("state") in ("queued", "running")), None)
    return {"fetched": bool(index), "release": index.get("release", ""), "wanted": STORE_TAG,
            "refreshed": index.get("refreshed"), "job": busy,
            "apps": [{**{k: row.get(k) for k in ("id", "name", "tagline", "category", "version", "level", "reasons",
                                                 "wants_mb", "web_port", "icon")}, "installed": row["id"] in installed}
                     for row in index.get("apps", [])]}


def store_command(conf, args):
    if args == ["store", "list"]:
        return store_list(conf)
    if args == ["store", "refresh"]:
        if docker("compose", "version", timeout=30, merge=False)[0]:
            raise Refused(STACK_NO_COMPOSE)
        return queue_job(conf, "store", "store-refresh")
    if len(args) == 3 and args[1] == "get":
        recipe = store_recipe(args[2])
        return stack_describe(conf, {"store_id": recipe["id"]})
    raise Refused("Ukendt handling")


HANDLERS["store"] = store_command
WORK["store-refresh"] = store_work_refresh


# ---- rootsrc/63_stack.py
# Apps made of one or more containers, from the store or from a compose file the user pasted. The text is turned into JSON
# by "docker compose config" inside a sandbox, checked against a list of what is allowed, and only what this file writes
# itself is given to Docker: project kw-<id>, data under <place>/<id>/, our own label, no-new-privileges and limits.
# Containers: their own label (never the single-app label, so the app code leaves them alone); the main one is named <id>.
STACK_LABEL = "kiosk-warden.stack"
STACK_SANDBOX = True  # root reads an unknown compose file only in a unit that sees nothing of the machine
STACK_SOURCE_BYTES = 400_000
STACK_MAX_SERVICES = 20
STACK_MAX_PORTS = 200
STACK_MAX_VOLUMES = 60
STACK_SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,60}")
STACK_ENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}")
STACK_TARGET = re.compile(r"/[^\x00-\x1f:]{0,299}")
STACK_WEB_PATH = re.compile(r"/[A-Za-z0-9._~/#=?&%-]{0,100}")
STACK_BACKUP_DIR = ".stack-backup"  # not the single apps' folders: their page must never offer to delete ours
STACK_REMOVED_DIR = ".stack-removed"
STACK_SHARED = "filer"  # <place>/filer is where the user's own files live; an app may be given a folder in it
STACK_TAKEN_IDS = ("filer", "vm", "vms", "iso", "images", "share", "shares", "store", "feature", "backup", "removed",
                   "aihub-reserve", "kiosk-warden")
# Ports the house needs, also while the program that uses them is stopped (the standby's own, DNS, Warden, sharing).
STACK_RESERVED_PORTS = {22: "fjernadgang (SSH)", 53: "husets DNS", 67: "netværkets DHCP", 68: "netværkets DHCP",
                        80: "AdGuard", 139: "netværksdelingen", 443: "krypteret web på maskinen", 445: "netværksdelingen",
                        853: "husets DNS", 1883: "reservens MQTT", 3702: "netværksdelingen", 5335: "husets DNS",
                        5353: "netværkets navne", 5355: "netværkets navne", 5900: "fjernskærmen", 6080: "fjernskærmen",
                        8080: "Zigbee2MQTT / Warden", 8099: "Warden", 8123: "reservens Home Assistant",
                        8561: "AI CLI Hub-reserven"}
STACK_CAPS_OK = ("CHOWN", "DAC_OVERRIDE", "FOWNER", "FSETID", "SETUID", "SETGID", "SETPCAP", "NET_BIND_SERVICE", "KILL",
                 "SYS_CHROOT", "AUDIT_WRITE", "SYS_NICE", "IPC_LOCK")
STACK_CAPS_WARN = ("NET_ADMIN", "NET_RAW")
STACK_DEVICES = re.compile(r"/dev/(dri(/(renderD|card)[0-9]{1,3})?|net/tun|snd|video[0-9]{1,3}|dvb(/adapter[0-9]{1,2}(/[a-z]+[0-9]{1,2})?)?"
                           r"|apex_[0-9]{1,2}|ttyUSB[0-9]{1,3}|ttyACM[0-9]{1,3}|serial/by-id/[A-Za-z0-9_.+-]{1,200}|vcsm|vchiq)")
STACK_GROUPS = ("video", "render", "audio", "dialout", "plugdev")
# Keys of a service that are copied or translated, and keys that are simply left out. Every other key stops the install.
STACK_KEYS = ("image", "command", "entrypoint", "environment", "depends_on", "healthcheck", "user", "working_dir", "hostname",
              "tty", "stdin_open", "init", "read_only", "tmpfs", "shm_size", "stop_grace_period", "stop_signal", "ulimits",
              "expose", "extra_hosts", "sysctls", "cap_add", "cap_drop", "security_opt", "devices", "group_add",
              "network_mode", "networks", "ports", "volumes", "configs", "restart", "container_name", "mem_limit", "deploy",
              "platform", "pid", "ipc", "uts", "userns_mode", "cgroup", "runtime", "privileged", "links")
STACK_IGNORED = ("labels", "logging", "domainname", "cpu_shares", "cpus", "cpu_count", "cpu_percent", "cpu_quota",
                 "cpu_period", "cpuset", "mem_reservation", "memswap_limit", "mem_swappiness", "pids_limit", "pull_policy",
                 "annotations", "attach", "dns", "dns_search", "dns_opt", "mac_address", "oom_kill_disable",
                 "oom_score_adj", "profiles", "scale")
STACK_KEY_TEXT = {
    "privileged": ("kræver fuld adgang til maskinen (privileged)", "needs full access to the machine (privileged)"),
    "build": ("skal bygges fra kildekode, hvilket ikke understøttes", "has to be built from source, which is not supported"),
    "secrets": ("læser hemmeligheder fra filer på maskinen", "reads secrets from files on the machine"),
    "volumes_from": ("låner mapper fra en anden container", "borrows folders from another container"),
    "external_links": ("vil forbinde til containere udenfor appen", "wants to link to containers outside the app"),
    "device_cgroup_rules": ("vil selv bestemme, hvilke enheder den må bruge", "wants to choose itself which devices it may use"),
    "cgroup_parent": ("vil omgå maskinens begrænsninger", "wants to get around the machine's limits"),
    "gpus": ("kræver et NVIDIA-grafikkort", "needs an NVIDIA graphics card"),
}
STACK_UP_SECONDS = 900
STACK_PROC = "/proc"
STACK_WAKE_UNIT = "kiosk-warden-apps-start"
STACK_NO_COMPOSE = "Docker Compose er ikke installeret. Installér pakken Apps først."


def stack_secret(key, value):
    """A password by its name, or an address with one in it (postgres://user:password@host)."""
    return bool(SECRET.search(key) or isinstance(value, str) and re.search(r"://[^/\s:@]*:[^@\s]+@", value))


def stack_dir():
    return os.path.join(os.path.dirname(APPS), "stacks")


def stack_file(sid, ext=".json"):
    return os.path.join(stack_dir(), sid + ext)


def stack_read(sid):
    if not isinstance(sid, str) or not APP_ID.fullmatch(sid):
        return None
    data = trusted_json(stack_file(sid))
    return data if data.get("id") == sid else None


def stack_all():
    try:
        names = sorted(os.listdir(stack_dir()))
    except OSError:
        return []
    return [r for r in (stack_read(n[:-5]) for n in names if n.endswith(".json")) if r]


def stack_need(sid):
    record = stack_read(sid)
    if not record:
        raise Refused("Appen findes ikke")
    return record


def stack_escape(value):
    """Compose reads $ as a variable; in what we hand it every $ must be literal."""
    if isinstance(value, str):
        return value.replace("$", "$$")
    if isinstance(value, list):
        return [stack_escape(v) for v in value]
    if isinstance(value, dict):
        return {k: stack_escape(v) for k, v in value.items()}
    return value


def stack_unescape(value):
    """"docker compose config" writes a literal $ as $$."""
    if isinstance(value, str):
        return value.replace("$$", "$")
    if isinstance(value, list):
        return [stack_unescape(v) for v in value]
    if isinstance(value, dict):
        return {stack_unescape(k): stack_unescape(v) for k, v in value.items()}
    return value


def stack_save(record, project):
    """The record and the file Docker gets, each written in one step, 0600: they hold the app's passwords."""
    private_dir(stack_dir())
    atomic_write(stack_file(record["id"], ".compose.json"), json.dumps(stack_escape(project), ensure_ascii=False, indent=1) + "\n")
    atomic_write(stack_file(record["id"]), json.dumps(record, ensure_ascii=False, indent=1) + "\n")


def stack_forget(sid):
    for ext in (".json", ".compose.json", ".old.json", ".old.compose.json", ".off"):
        try:
            os.unlink(stack_file(sid, ext))
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------- reading a compose file

def stack_sandbox(work):
    """(command prefix, where work is seen inside). Nothing of the machine but /usr is visible to the program."""
    if not STACK_SANDBOX:
        return [], work
    # ProtectHome: DynamicUser alone means "read-only", which wins over a TemporaryFileSystem on the home folders.
    return (["systemd-run", "--pipe", "--wait", "--quiet", "--collect", "--property=DynamicUser=yes", "--property=ProtectHome=tmpfs",
             "--property=PrivateNetwork=yes", "--property=PrivateDevices=yes", "--property=ProtectProc=invisible",
             "--property=TemporaryFileSystem=/etc /var /srv /boot /mnt /media /opt /run /tmp",
             f"--property=BindReadOnlyPaths={work}:/tmp/kw", "--property=MemoryMax=512M", "--property=RuntimeMaxSec=60",
             "--property=WorkingDirectory=/tmp/kw", "--setenv=HOME=/tmp/kw", "--"], "/tmp/kw")


def stack_work_file(work, name, text):
    path = os.path.join(work, name)
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o644)


def stack_config(source, values, typed):
    """(project, names of variables without a value). values: variables for ${...}; typed: what an env_file of the app holds."""
    if not isinstance(source, str) or not source.strip():
        raise Refused("Compose-filen er tom")
    if len(source.encode("utf-8", "replace")) > STACK_SOURCE_BYTES or "\0" in source:
        raise Refused("Compose-filen er for stor eller indeholder ulovlige tegn")
    text = lambda rows: "".join(f"{k}='{v}'\n" for k, v in rows.items())
    work = tempfile.mkdtemp(prefix="compose-", dir=state_dir("tmp"))
    try:
        os.chmod(work, 0o755)  # only the sandbox sees it: the folder above is root's alone
        stack_work_file(work, "compose.yaml", source)
        stack_work_file(work, ".vars", text(values))
        prefix, inside = stack_sandbox(work)
        for _ in range(10):
            args = [*prefix, "docker", "compose", "-p", "kwcheck", "--project-directory", inside, "--env-file",
                    f"{inside}/.vars", "-f", f"{inside}/compose.yaml", "config", "--format", "json", "--no-path-resolution"]
            try:
                done = subprocess.run(args, env=ENV, cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=90,
                                      check=False)
            except FileNotFoundError:
                raise Refused(STACK_NO_COMPOSE) from None
            except subprocess.TimeoutExpired:
                raise Refused("Compose-filen kunne ikke læses i tide") from None
            error = done.stderr.decode("utf-8", "replace")
            if not done.returncode:
                break
            missing = re.search(r"env file (\S+) not found", error)
            if not missing:
                if "is not a docker command" in error or "unknown command: docker compose" in error:
                    raise Refused(STACK_NO_COMPOSE)
                unset = stack_unset(error)
                if unset:
                    raise Refused(f"Compose-filen skal have værdier for: {', '.join(unset[:20])}. Skriv dem under Variabler.")
                raise Refused("Compose-filen kan ikke læses: " + clean(last_line(error, "ukendt fejl")))
            name = missing[1].removeprefix(inside + "/")
            name = name[2:] if name.startswith("./") else name
            parts = name.split("/")
            if len(parts) > 4 or not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", p) and p not in (".", "..") for p in parts) \
                    or name in ("compose.yaml", ".vars") or os.path.lexists(os.path.join(work, name)):
                raise Refused("Appen vil læse en fil på maskinen (env_file). Skriv værdierne under Indstillinger i stedet.")
            stack_work_file(work, name, text(typed))  # its env file is what the user typed, never a file of the machine
        else:
            raise Refused("Compose-filen bruger for mange env-filer")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        project = json.loads(done.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Refused("Compose-filen kunne ikke læses") from None
    if not isinstance(project, dict) or not isinstance(project.get("services"), dict) or not project["services"]:
        raise Refused("Compose-filen har ingen tjenester")
    return stack_unescape(project), stack_unset(error)


def stack_unset(error):
    """The variables compose warned about or insists on."""
    return sorted(set(re.findall(r'The \\?"([A-Za-z_][A-Za-z0-9_]{0,63})\\?" variable is not set', error)) |
                  set(re.findall(r"required variable ([A-Za-z_][A-Za-z0-9_]{0,63}) is missing", error)))


def stack_values(sid, vars_, shared):
    """The variables a compose file may use: the store's own and what the user typed."""
    group = 1000
    if shared:
        try:
            group = grp.getgrnam("kw-share").gr_gid
        except KeyError:
            pass
    return {**vars_, "AppID": sid, "PUID": "1000", "PGID": str(group), "TZ": timezone()}


# ---------------------------------------------------------------- what is allowed

def stack_ask(asks, level, key, text, en):
    if not any(a["key"] == key for a in asks):
        asks.append({"level": level, "key": key, "text": text, "en": en})


def stack_block_key(asks, service, key):
    text, en = STACK_KEY_TEXT.get(key, (f"bruger indstillingen \"{clean(key, 40)}\", som ikke er tilladt",
                                        f"uses the setting \"{clean(key, 40)}\", which is not allowed"))
    stack_ask(asks, "block", f"key:{service}:{key}", f"{service} {text}.", f"{service} {en}.")


def stack_level(asks):
    levels = {a["level"] for a in asks}
    return "block" if "block" in levels else "warn" if "warn" in levels else "ok"


def stack_text_list(value, limit=200):
    """A command or a list of strings of sane size, or None."""
    if isinstance(value, str) and len(value) <= 8192 and "\0" not in value:
        return value
    if isinstance(value, list) and len(value) <= limit and all(isinstance(v, str) and len(v) <= 8192 and "\0" not in v for v in value):
        return value
    return None


def stack_bytes(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    found = re.fullmatch(r"([0-9]{1,15})([kmg]?)b?", str(value or "").strip().lower())
    return int(found[1]) * {"": 1, "k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}[found[2]] or None if found else None


def stack_parts(path):
    """The components of a relative data path, or None when it cannot be used."""
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if len(parts) > 16 or any(p == ".." or len(p.encode("utf-8", "replace")) > 100 or not p.isprintable() for p in parts):
        return None
    return parts


def stack_data_path(source, aliases):
    """The place inside the app's own folder for a CasaOS /DATA path."""
    parts = stack_parts(source[len("/DATA"):])
    if parts is None:
        return None
    if not parts:
        return ["DATA"]
    if parts[0] != "AppData":
        return parts
    rest = parts[1:]
    if rest and rest[0].lower() in aliases:
        rest = rest[1:]
    return rest or ["app"]


def stack_shared_path(conf, value):
    """(place, path below it) for {"place": id, "folder": "filer/..."}: a folder in the user's files that exists."""
    if not isinstance(value, dict):
        raise Refused("Vælg en mappe under filer")
    place = place_of(conf, value.get("place") or "system")
    folder = value.get("folder")
    parts = stack_parts(folder) if isinstance(folder, str) else None
    if not parts or parts[0] != STACK_SHARED or protected_path(os.path.join(place["path"], *parts)):
        raise Refused("Vælg en mappe under filer")
    try:
        os.close(open_dir(place["path"], *parts))
    except FileNotFoundError:
        raise Refused("Mappen findes ikke. Opret den under Filer først.") from None
    return place, parts


def stack_may_write(path):
    """A program in a container is often root. Where other accounts of the machine can reach what it writes, a set-uid
    program from it must not work: the drive has to be mounted nosuid and nodev, as for the single apps (check_mount).
    Below DATA nobody but root gets in (data_root keeps it closed)."""
    if path_inside(path, DATA):
        data_root()
        return True
    need = os.ST_NOSUID | os.ST_NODEV
    return os.statvfs(path).f_flag & need == need


def stack_under_places(conf, source, sid):
    """("own" or "shared", place, parts) when a written-out host path lies where this app may be, else None."""
    if not source.startswith("/") or os.path.normpath(source) != source:
        return None
    for place in conf["places"]:
        if not source.startswith(place["path"] + "/"):
            continue
        parts = stack_parts(source[len(place["path"]):])
        if parts and parts[0] == STACK_SHARED:
            return "shared", place, parts
        if parts and len(parts) > 1 and parts[0] == sid:
            return "own", place, parts[1:]
    return None


def stack_device(conf, asks, devices, service, source, target, permissions="rwm"):
    """Adds a device when it is a harmless kind and is there."""
    if not isinstance(source, str) or not isinstance(target, str) or os.path.normpath(source) != source \
            or not STACK_DEVICES.fullmatch(source) or not target.startswith("/dev/") or os.path.normpath(target) != target \
            or not STACK_TARGET.fullmatch(target) or not re.fullmatch(r"[rwm]{1,3}", permissions or "rwm"):
        stack_ask(asks, "block", f"device:{clean(source, 80)}", f"Appen må ikke få enheden {clean(source, 80)}.",
                  f"The app may not use the device {clean(source, 80)}.")
        return
    real = device_path(source)
    if not os.path.exists(real):
        stack_ask(asks, "ok", f"nodevice:{source}", f"Enheden {source} findes ikke på maskinen og udelades.",
                  f"The device {source} is not on this machine and is left out.")
        return
    if source.startswith(("/dev/tty", "/dev/serial/")):
        target_real = "/" + os.path.relpath(os.path.realpath(real), os.path.realpath(DEV_ROOT))
        standby = {os.path.realpath(device_path(d)) for s in all_specs() if s.get("mode") == "standby" for d in s.get("devices", [])}
        if not SERIAL.fullmatch(target_real) or os.path.realpath(real) in standby:
            stack_ask(asks, "block", f"device:{source}", f"Enheden {source} bruges af reserven eller er ikke en seriel enhed.",
                      f"The device {source} is used by the standby or is not a serial device.")
            return
    row = f"{source}:{target}:{permissions or 'rwm'}"
    if row not in devices:
        devices.append(row)
    stack_ask(asks, "warn", f"device:{source}", f"{service} får direkte adgang til enheden {source}.",
              f"{service} gets direct access to the device {source}.")


def stack_environment(asks, name, raw):
    env = {}
    if raw is None:
        return env
    if not isinstance(raw, dict) or len(raw) > 200:
        stack_block_key(asks, name, "environment")
        return env
    for key, value in raw.items():
        if value is None:
            continue
        if not STACK_ENV_KEY.fullmatch(str(key)) or not isinstance(value, (str, int, float)) or len(str(value)) > 8192 or "\0" in str(value):
            stack_block_key(asks, name, "environment")
            continue
        env[key] = str(value)
    return env


def stack_healthcheck(raw):
    if not isinstance(raw, dict):
        return None
    out = {}
    for key, value in raw.items():
        if key == "test" and stack_text_list(value) is not None:
            out[key] = value
        elif key in ("interval", "timeout", "start_period", "start_interval") and isinstance(value, str) \
                and re.fullmatch(r"([0-9.]{1,9}(ns|us|ms|s|m|h))+", value):
            out[key] = value
        elif key == "retries" and type(value) is int and 0 <= value <= 1000:
            out[key] = value
        elif key == "disable" and value is True:
            out[key] = True
    return out or None


def stack_service_options(asks, name, raw, out, host):
    """The simple settings: copied when they have the right shape, otherwise the app is refused."""
    for key in ("command", "entrypoint"):
        if raw.get(key) is not None:
            if stack_text_list(raw[key]) is None:
                stack_block_key(asks, name, key)
            else:
                out[key] = raw[key]
    for key, pattern in (("user", r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,31}(:[A-Za-z0-9_][A-Za-z0-9_.-]{0,31})?"),
                         ("working_dir", r"/[^\x00-\x1f]{0,299}"), ("hostname", r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}"),
                         ("stop_signal", r"(SIG)?[A-Z0-9+]{2,10}"), ("stop_grace_period", r"([0-9.]{1,6}(ms|s|m))+")):
        if raw.get(key) not in (None, ""):
            if not isinstance(raw[key], str) or not re.fullmatch(pattern, raw[key]):
                stack_block_key(asks, name, key)
            else:
                out[key] = raw[key]
    for key in ("tty", "stdin_open", "init", "read_only"):
        if raw.get(key) is True:
            out[key] = True
    if raw.get("healthcheck") is not None:
        check = stack_healthcheck(raw["healthcheck"])
        if check:
            out["healthcheck"] = check
    if raw.get("shm_size") is not None:
        size = stack_bytes(raw["shm_size"])
        if size:
            out["shm_size"] = min(size, 2 * 1024 ** 3)
    if raw.get("tmpfs") is not None:
        rows = [raw["tmpfs"]] if isinstance(raw["tmpfs"], str) else raw["tmpfs"]
        if stack_text_list(rows, 20) is None or not all(re.fullmatch(r"/[^\x00-\x1f]{0,200}", r) for r in rows):
            stack_block_key(asks, name, "tmpfs")
        else:
            out["tmpfs"] = rows
    if raw.get("expose"):
        rows = [str(p) for p in raw["expose"]] if isinstance(raw["expose"], list) else []
        out["expose"] = [p for p in rows[:50] if re.fullmatch(r"[0-9]{1,5}(-[0-9]{1,5})?(/(tcp|udp))?", p)]
    limits = raw.get("ulimits")
    if limits is not None:
        good = lambda v: type(v) is int and -1 <= v <= 10_000_000
        if isinstance(limits, dict) and all(k in ("nofile", "nproc", "memlock") and (good(v) or isinstance(v, dict) and
                                            set(v) <= {"soft", "hard"} and all(good(n) for n in v.values())) for k, v in limits.items()):
            out["ulimits"] = limits
        else:
            stack_block_key(asks, name, "ulimits")
    hosts = raw.get("extra_hosts")
    if hosts:
        rows = [f"{k}={v}" for k, v in hosts.items()] if isinstance(hosts, dict) else hosts
        fine = []
        for row in rows if isinstance(rows, list) else []:
            found = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9_.-]{0,100})[=:](host-gateway|[0-9a-fA-F:.]{2,45})", str(row))
            if found:
                fine.append(f"{found[1]}={found[2]}")
        if not isinstance(rows, list) or len(fine) != len(rows):
            stack_block_key(asks, name, "extra_hosts")
        else:
            out["extra_hosts"] = fine
    sysctls = raw.get("sysctls")
    if sysctls:
        if isinstance(sysctls, dict) and not host and all(re.fullmatch(r"net\.[a-z0-9_.]{1,80}", str(k)) and
                                                          re.fullmatch(r"[0-9 ]{1,40}", str(v)) for k, v in sysctls.items()):
            out["sysctls"] = {k: str(v) for k, v in sysctls.items()}
            stack_ask(asks, "warn", f"sysctls:{name}", f"{name} ændrer netværksindstillinger inde i sin container.",
                      f"{name} changes network settings inside its container.")
        else:
            stack_block_key(asks, name, "sysctls")


def stack_security(asks, name, raw, out, host):
    """Capabilities, namespaces and the other ways out of a container."""
    for key in ("privileged",):
        if raw.get(key):
            stack_block_key(asks, name, key)
    for key, fine in (("userns_mode", ()), ("uts", ()), ("cgroup", ("private",)), ("runtime", ("runc",)),
                      ("platform", ("linux/amd64",))):
        if raw.get(key) not in (None, "", *fine):
            if key == "runtime" and raw[key] == "nvidia":
                stack_block_key(asks, name, "gpus")
            else:
                stack_block_key(asks, name, key)
    for value in raw.get("security_opt") or []:
        if value not in ("no-new-privileges", "no-new-privileges:true", "no-new-privileges=true"):
            stack_ask(asks, "block", f"security:{name}", f"{name} slår maskinens sikkerhed fra (security_opt).",
                      f"{name} switches off the machine's security (security_opt).")
    adds = raw.get("cap_add") or []
    adds = [str(c).upper().removeprefix("CAP_") for c in adds] if isinstance(adds, list) else ["?"]
    for cap in adds:
        shown = clean(cap, 40)
        if cap in STACK_CAPS_OK:
            continue
        if cap in STACK_CAPS_WARN and not host:
            stack_ask(asks, "warn", f"cap:{name}:{cap}", f"{name} får ekstra rettigheder til netværket ({shown}).",
                      f"{name} gets extra rights over the network ({shown}).")
        else:
            stack_ask(asks, "block", f"cap:{name}:{shown}", f"{name} kræver en for stor rettighed ({shown}).",
                      f"{name} needs too great a right ({shown}).")
    if adds:
        out["cap_add"] = [c for c in adds if c in STACK_CAPS_OK + STACK_CAPS_WARN]
    drops = raw.get("cap_drop") or []
    drops = [str(c).upper().removeprefix("CAP_") for c in drops if re.fullmatch(r"[A-Za-z_]{3,40}", str(c))] if isinstance(drops, list) else []
    # No device files or file capabilities in the app's folders; on the machine's own network also no raw packets.
    out["cap_drop"] = sorted(set(drops) | {"MKNOD", "SETFCAP"} | ({"NET_RAW"} if host else set()))
    groups = raw.get("group_add") or []
    if groups:
        if isinstance(groups, list) and all(str(g) in STACK_GROUPS or re.fullmatch(r"[1-9][0-9]{0,4}", str(g)) for g in groups):
            out["group_add"] = [str(g) for g in groups]
        else:
            stack_block_key(asks, name, "group_add")


def stack_namespaces(asks, name, raw, out, names):
    for key in ("pid", "ipc"):
        value = raw.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, str) and value.startswith("service:") and value[8:] in names:
            out[key] = value
        elif key == "ipc" and value in ("private", "shareable"):
            out[key] = value
        elif value == "host":
            stack_ask(asks, "block", f"{key}:{name}", f"{name} vil se maskinens egne programmer ({key}: host).",
                      f"{name} wants to see the machine's own programs ({key}: host).")
        else:
            stack_block_key(asks, name, key)


def stack_on_host(services, name):
    """True when the service sits on the machine's own network, itself or through the service whose network it shares."""
    for _ in range(len(services)):
        mode = services[name].get("network_mode")
        if mode == "host":
            return True
        if not (isinstance(mode, str) and mode.startswith("service:") and mode[8:] in services):
            return False
        name = mode[8:]
    return False


def stack_network(asks, name, raw, out, names, declared):
    """network_mode or networks. Aliases keep the file's host names working."""
    mode = raw.get("network_mode")
    aliases = []
    for value in (raw.get("container_name"), raw.get("hostname")):
        if isinstance(value, str) and STACK_SERVICE_NAME.fullmatch(value) and value != name and value not in aliases:
            aliases.append(value)
    links = raw.get("links") or []
    for link in links if isinstance(links, list) else ["?"]:
        service, _, alias = str(link).partition(":")
        if service not in names or alias and not STACK_SERVICE_NAME.fullmatch(alias):
            stack_block_key(asks, name, "links")
    if mode == "host":
        out["network_mode"] = "host"
        stack_ask(asks, "warn", f"host:{name}", f"{name} bruger maskinens eget netværk og kan se og bruge alt på det.",
                  f"{name} uses the machine's own network and can see and use everything on it.")
        return
    if mode == "none" or isinstance(mode, str) and mode.startswith("service:") and mode[8:] in names:
        out["network_mode"] = mode
        return
    if mode not in (None, "", "bridge", "default"):
        stack_ask(asks, "block", f"net:{name}", f"{name} vil bruge en anden containers netværk.",
                  f"{name} wants to use another container's network.")
        return
    wanted = raw.get("networks") if mode in (None, "") else None
    wanted = wanted if isinstance(wanted, dict) and wanted else {"default": None}
    out["networks"] = {}
    for network, options in wanted.items():
        if network != "default" and network not in declared:
            stack_block_key(asks, name, "networks")
            continue
        extra = options.get("aliases") if isinstance(options, dict) else None
        rows = [a for a in extra if isinstance(a, str) and STACK_SERVICE_NAME.fullmatch(a)] if isinstance(extra, list) else []
        rows = list(dict.fromkeys(rows + aliases))
        out["networks"][network] = {"aliases": rows} if rows else {}


def stack_networks(asks, project):
    """The project's own private networks: {name: {} or {"internal": True}}."""
    raw = project.get("networks") or {}
    out = {}
    for name, net in raw.items() if isinstance(raw, dict) else []:
        net = net or {}
        if not STACK_SERVICE_NAME.fullmatch(str(name)) or not isinstance(net, dict) or net.get("external") \
                or net.get("driver") not in (None, "", "bridge"):
            stack_ask(asks, "block", f"network:{clean(name, 40)}", f"Netværket {clean(name, 40)} rækker udenfor appen.",
                      f"The network {clean(name, 40)} reaches outside the app.")
            continue
        out[name] = {"internal": True} if net.get("internal") is True else {}
    return out


def stack_ports(asks, name, raw, override, host):
    """[{service, container, proto, host, default, host_ip}]; host None: not opened."""
    rows = []
    listed = raw.get("ports") or []
    if not isinstance(listed, list) or len(listed) > STACK_MAX_PORTS:
        stack_block_key(asks, name, "ports")
        return rows
    for port in listed:
        if not isinstance(port, dict):
            stack_block_key(asks, name, "ports")
            continue
        inside, published = port.get("target"), str(port.get("published") or "")
        proto = str(port.get("protocol") or "tcp").lower()
        found = re.fullmatch(r"([0-9]{1,5})(-[0-9]{1,5})?", published)
        outside = int(found[1]) if found else None
        if type(inside) is not int or not 0 < inside < 65536 or proto not in ("tcp", "udp") or published and not found \
                or outside is not None and not 0 < outside < 65536:
            stack_block_key(asks, name, "ports")
            continue
        address = port.get("host_ip")
        if address not in (None, "", "0.0.0.0", "::"):
            try:
                address = str(ipaddress.ip_address(address))
            except ValueError:
                stack_block_key(asks, name, "ports")
                continue
        else:
            address = None
        if host:
            continue  # on the machine's own network there is nothing to map
        rows.append({"service": name, "container": inside, "proto": proto, "default": outside,
                     "host": override.get((name, inside, proto), outside), "host_ip": address})
    return rows


def stack_port_overrides(raw):
    out = {}
    if raw is None:
        return out
    if not isinstance(raw, list) or len(raw) > STACK_MAX_PORTS:
        raise Refused("Portene er ikke gyldige")
    for row in raw:
        if not isinstance(row, dict) or not isinstance(row.get("service"), str):
            raise Refused("Portene er ikke gyldige")
        inside = whole_number(row.get("container"), 1, 65535, "Containerens port")
        proto = str(row.get("proto") or "tcp").lower()
        if proto not in ("tcp", "udp"):
            raise Refused("Portene er ikke gyldige")
        out[(row["service"], inside, proto)] = whole_number(row.get("host"), 1, 65535, "Porten", allow_none=True)
    return out


def stack_env_overrides(raw, services):
    """{service: {key: value}} from [{service, key, value}] or {key: value} (every service that has the key). None: keep."""
    out = {}
    if raw is None:
        return out
    if isinstance(raw, dict):
        rows = [{"service": s, "key": k, "value": v} for k, v in raw.items() for s in services
                if k in services[s] or len(services) == 1]
    else:
        rows = raw
    if not isinstance(rows, list) or len(rows) > 400:
        raise Refused("Indstillingerne er ikke gyldige")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("service"), str):
            raise Refused("Indstillingerne er ikke gyldige")
        key, value = row.get("key"), row.get("value")
        if not isinstance(key, str) or not STACK_ENV_KEY.fullmatch(key):
            raise Refused("Et navn på en indstilling er ikke gyldigt")
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 8192 or "\0" in value:
            raise Refused(f"Værdien for {key} er ikke gyldig")
        out.setdefault(row["service"], {})[key] = value
    return out


def stack_image(asks, conf, name, raw):
    image = raw.get("image")
    if isinstance(image, str) and image and "@" not in image and ":" not in image.rsplit("/", 1)[-1]:
        image += ":latest"
    if raw.get("build") is not None:
        stack_block_key(asks, name, "build")
    if not good_image(image):
        stack_ask(asks, "block", f"image:{name}", f"{name} mangler et gyldigt program (image).",
                  f"{name} has no valid program (image).")
        return ""
    if keep_image(conf, [image]):
        stack_ask(asks, "block", f"image:{name}", f"{name} bruger et program, der er låst.", f"{name} uses a program that is locked.")
    return image


def stack_memory(raw, total_mb):
    """MB this service may use: what the file asks for, else generous room above what it says it needs."""
    deploy = raw.get("deploy") if isinstance(raw.get("deploy"), dict) else {}
    resources = deploy.get("resources") if isinstance(deploy.get("resources"), dict) else {}
    limit = stack_bytes(raw.get("mem_limit")) or stack_bytes((resources.get("limits") or {}).get("memory"))
    wish = stack_bytes((resources.get("reservations") or {}).get("memory"))
    mb = limit // 1024 ** 2 if limit else max(2048, 4 * wish // 1024 ** 2) if wish else 2048
    return max(64, min(mb, max(512, total_mb // 2)))


def stack_deploy(asks, name, raw):
    deploy = raw.get("deploy") or {}
    resources = deploy.get("resources") if isinstance(deploy, dict) else None
    if not isinstance(deploy, dict) or ((resources or {}).get("reservations") or {}).get("devices") \
            or ((resources or {}).get("limits") or {}).get("devices"):
        stack_block_key(asks, name, "gpus")


def stack_volumes(conf, asks, plan, name, raw, ctx):
    """The mounts of one service as [{kind: own|shared|system|tmpfs, parts, target, ro, volume}]; devices are moved aside."""
    rows = []
    listed = raw.get("volumes") or []
    if not isinstance(listed, list) or len(listed) > STACK_MAX_VOLUMES:
        stack_block_key(asks, name, "volumes")
        return rows
    top = plan["top_volumes"]
    for mount in listed:
        if not isinstance(mount, dict):
            stack_block_key(asks, name, "volumes")
            continue
        kind, source, target = mount.get("type"), mount.get("source") or "", mount.get("target")
        ro = mount.get("read_only") is True
        if not isinstance(source, str) or not isinstance(target, str) or not STACK_TARGET.fullmatch(target) \
                or os.path.normpath(target) != target or target.strip("/") == "" or "\0" in source:
            stack_block_key(asks, name, "volumes")
            continue
        row = {"service": name, "target": target, "ro": ro, "volume": None, "place": None, "source": source}
        override = ctx["folders"].get(target)
        if kind == "tmpfs":
            rows.append({**row, "kind": "tmpfs", "parts": []})
            continue
        if kind == "volume":
            definition = top.get(source) or {}
            if source and (source not in top or definition.get("external") or definition.get("driver") not in (None, "", "local")
                           or definition.get("driver_opts")):
                stack_ask(asks, "block", f"volume:{clean(source, 60)}", f"Mappen {clean(source, 60)} peger udenfor appen.",
                          f"The folder {clean(source, 60)} points outside the app.")
                continue
            label = source or "anon-" + re.sub(r"[^A-Za-z0-9]+", "-", f"{name}-{target}").strip("-")[:80]
            if not STACK_SERVICE_NAME.fullmatch(label) and not re.fullmatch(r"anon-[A-Za-z0-9-]{1,80}", label):
                stack_block_key(asks, name, "volumes")
                continue
            row.update(kind="own", parts=[label], volume=label)
        elif kind != "bind":
            stack_block_key(asks, name, "volumes")
            continue
        elif source.endswith((".sock", "/docker")) and source.startswith(("/var/run", "/run")) or source in ("/var/run", "/run"):
            stack_ask(asks, "block", "socket", "Appen vil styre Docker eller maskinens tjenester (docker.sock). Det svarer til fuld adgang.",
                      "The app wants to control Docker or the machine's services (docker.sock). That equals full access.")
            continue
        elif source == "/dev" or source.startswith("/dev/"):
            device = "/dev/net/tun" if source == "/dev/net" else source
            stack_device(conf, asks, plan["devices"].setdefault(name, []), name, device,
                         "/dev/net/tun" if source == "/dev/net" else target)
            continue
        elif source in ("/etc/localtime", "/etc/timezone") and target in ("/etc/localtime", "/etc/timezone"):
            if os.path.exists(source):
                rows.append({**row, "kind": "system", "ro": True, "parts": []})
            continue
        elif source == "/opt/vc" or source.startswith("/opt/vc/"):
            stack_ask(asks, "ok", "pi", "Mapper, der kun findes på en Raspberry Pi, udelades.",
                      "Folders that only exist on a Raspberry Pi are left out.")
            continue
        elif source == "/DATA" or source.startswith("/DATA/"):
            parts = stack_data_path(source, ctx["aliases"])
            if parts is None:
                stack_block_key(asks, name, "volumes")
                continue
            row.update(kind="own", parts=parts)
        elif not source.startswith(("/", "~")):
            parts = stack_parts(source)
            if parts is None or os.path.normpath(source).startswith(".."):
                stack_ask(asks, "block", f"path:{clean(source, 80)}", f"Mappen {clean(source, 80)} ligger udenfor appen.",
                          f"The folder {clean(source, 80)} is outside the app.")
                continue
            row.update(kind="own", parts=parts or ["app"])
        else:
            found = stack_under_places(conf, source, ctx["id"])
            if not found:
                stack_ask(asks, "block", f"path:{clean(source, 80)}",
                          f"Appen vil have mappen {clean(source, 80)} på maskinen. Kun appens egne mapper og filer er tilladt.",
                          f"The app wants the folder {clean(source, 80)} on the machine. Only its own folders and your files are allowed.")
                continue
            row.update(kind=found[0], parts=found[2], place=found[1])
        if override is not None:
            place, parts = stack_shared_path(conf, override)
            row.update(kind="shared", parts=parts, place=place, volume=None)
        rows.append(row)
    return rows


def stack_layout(conf, asks, mounts, place, sid):
    """Host paths. A folder that lies inside a writable mount of the app is moved aside: the app could otherwise turn it
    into a link and get the machine's own files at the next start."""
    fold = lambda parts: tuple(p.casefold() for p in parts)  # some drives do not tell upper from lower case
    writable = {fold(m["parts"]) for m in mounts if m["kind"] == "own" and not m["ro"]}
    for mount in mounts:
        if mount["kind"] == "own":
            parts = tuple(mount["parts"])
            if parts[0].casefold() == "_inner":
                stack_ask(asks, "block", "inner", "Mappenavnet _inner er reserveret.", "The folder name _inner is reserved.")
            if any(fold(parts)[:n] in writable for n in range(1, len(parts))):
                mount["parts"] = ["_inner", "_".join(parts)[-90:] + "-" + hashlib.sha256("/".join(parts).encode()).hexdigest()[:8]]
            mount["path"] = os.path.join(place["path"], sid, *mount["parts"])
        elif mount["kind"] == "shared":
            mount["path"] = os.path.join(mount["place"]["path"], *mount["parts"])
            if protected_path(mount["path"]):
                stack_ask(asks, "block", "protected", "Mappen rummer reservens data.", "The folder holds the standby's data.")
            elif not mount["ro"] and os.path.isdir(mount["path"]) and not stack_may_write(mount["path"]):
                stack_ask(asks, "block", f"nosuid:{mount['path']}",
                          f"Appen må ikke skrive i {mount['path']}, fordi stedet ikke er monteret med nosuid og nodev. Vælg en mappe på "
                          "et drev, der er taget i brug under Drev, eller se README om apps, der skriver i dine filer.",
                          f"The app may not write in {mount['path']}, because the place is not mounted with nosuid and nodev. Choose a "
                          "folder on a drive taken into use under Drives, or see the README about apps that write in your files.")
            stack_ask(asks, "warn", f"shared:{mount['path']}",
                      f"Appen får adgang til dine filer i {mount['path']}" + (" (kun læse)." if mount["ro"] else "."),
                      f"The app gets access to your files in {mount['path']}" + (" (read only)." if mount["ro"] else "."))
    shared = [m for m in mounts if m["kind"] == "shared"]
    for outer in shared:
        for inner in shared:
            if not outer["ro"] and inner["path"] != outer["path"] and path_inside(inner["path"], outer["path"]):
                stack_ask(asks, "block", "nested", "To valgte mapper ligger inde i hinanden. Vælg mapper hver for sig.",
                          "Two of the chosen folders are inside each other. Choose separate folders.")


def stack_analyse(conf, project, ctx):
    """ctx: {id, place, aliases, env, ports (overrides), folders {target: {place, folder}}, memory_mb, total_mb, meta}.
    Returns the plan; what is not allowed is in plan["asks"] with level "block", never silently dropped."""
    asks = []
    raw_services = project["services"]
    names = [n for n in raw_services]
    if len(names) > STACK_MAX_SERVICES or not all(STACK_SERVICE_NAME.fullmatch(n) and isinstance(raw_services[n], dict) for n in names):
        raise Refused("Compose-filen har for mange eller ugyldige tjenester")
    networks = stack_networks(asks, project)
    top_volumes = project.get("volumes") or {}
    plan = {"asks": asks, "devices": {}, "top_volumes": {k: v or {} for k, v in top_volumes.items()} if isinstance(top_volumes, dict) else {}}
    configs = {}
    for cname, row in (project.get("configs") or {}).items():
        if isinstance(row, dict) and isinstance(row.get("content"), str) and not row.get("file") and not row.get("external") \
                and not row.get("environment") and STACK_SERVICE_NAME.fullmatch(str(cname)) and len(row["content"]) <= 65_536:
            configs[cname] = {"content": row["content"]}
        else:
            stack_ask(asks, "block", f"config:{clean(cname, 40)}", "Appen læser en indstillingsfil fra maskinen.",
                      "The app reads a settings file from the machine.")
    if project.get("secrets"):
        stack_block_key(asks, "Appen", "secrets")
    hints = {n: project.get(f"x-kw-svc-{n}") if isinstance(project.get(f"x-kw-svc-{n}"), dict) else {} for n in names}
    services, mounts, ports = {}, [], []
    env_over = stack_env_overrides(ctx["env"], {n: (raw_services[n].get("environment") or {}) for n in names})
    waits_for_end = {d for s in raw_services.values() for d, o in (s.get("depends_on") or {}).items()
                     if isinstance(o, dict) and o.get("condition") == "service_completed_successfully"}
    envs, memory = [], {}
    main = stack_main(project, ctx)
    for name in names:
        raw, out = raw_services[name], {}
        for key, value in raw.items():
            if key in STACK_KEYS or key in STACK_IGNORED or key.startswith("x-"):
                continue
            if value not in (None, False, "", [], {}):
                stack_block_key(asks, name, key)
        out["image"] = stack_image(asks, conf, name, raw)
        stack_namespaces(asks, name, raw, out, names)
        stack_network(asks, name, raw, out, names, networks)
        host = stack_on_host(raw_services, name)
        stack_security(asks, name, raw, out, host)
        stack_service_options(asks, name, raw, out, host)
        stack_deploy(asks, name, raw)
        env = stack_environment(asks, name, raw.get("environment"))
        env.setdefault("TZ", timezone())
        helps = {str(h.get("container")): h.get("description") for h in hints[name].get("envs") or [] if isinstance(h, dict)}
        given = env_over.get(name, {})
        for key, value in given.items():
            env[key] = value
        for key, value in env.items():
            if key == "TZ" and key not in given and key not in (raw.get("environment") or {}):
                continue
            envs.append({"service": name, "key": key, "value": value, "secret": stack_secret(key, value),
                         "help": stack_local(helps.get(key))})
        out["environment"] = env
        depends = {}
        for other, options in (raw.get("depends_on") or {}).items():
            options = options if isinstance(options, dict) else {}
            condition = options.get("condition") or "service_started"
            if other not in names or condition not in ("service_started", "service_healthy", "service_completed_successfully"):
                if other in names or options.get("required", True):
                    stack_block_key(asks, name, "depends_on")
                continue
            depends[other] = {"condition": condition, **({"restart": True} if options.get("restart") is True else {})}
        if depends:
            out["depends_on"] = depends
        restart = raw.get("restart")
        if name in waits_for_end:
            out["restart"] = "no"
        elif restart == "no" or isinstance(restart, str) and restart.startswith("on-failure"):
            out["restart"] = "no" if restart == "no" else "on-failure:10"
        else:
            out["restart"] = "unless-stopped"
        listed = raw.get("devices") or []
        for dev in listed if isinstance(listed, list) else [None]:
            dev = dev if isinstance(dev, dict) else {}
            stack_device(conf, asks, plan["devices"].setdefault(name, []), name, dev.get("source"), dev.get("target"),
                         dev.get("permissions") or "rwm")
        mounts += stack_volumes(conf, asks, plan, name, raw, ctx)
        ports += stack_ports(asks, name, raw, ctx["ports"], host)
        wanted = []
        for row in raw.get("configs") or []:
            if isinstance(row, dict) and row.get("source") in configs and STACK_TARGET.fullmatch(str(row.get("target") or f"/{row['source']}")):
                wanted.append({k: row[k] for k in ("source", "target", "uid", "gid", "mode") if row.get(k) is not None})
            else:
                stack_block_key(asks, name, "configs")
        if wanted:
            out["configs"] = wanted
        memory[name] = stack_memory(raw, ctx["total_mb"])
        if name == main and ctx.get("memory_mb"):
            memory[name] = whole_number(ctx["memory_mb"], 64, max(64, ctx["total_mb"]), "Hukommelsen (MB)")
        out["mem_limit"] = f"{memory[name]}m"
        out["pids_limit"] = 4096
        out["oom_score_adj"] = 500  # when memory runs out, apps go first, not the standby or DNS
        out["security_opt"] = ["no-new-privileges:true"]
        out["logging"] = {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}
        out["labels"] = {STACK_LABEL: ctx["id"]}
        services[name] = out
    stack_layout(conf, asks, mounts, ctx["place"], ctx["id"])
    seen = set()
    for port in ports:
        if port["host"] is not None:
            if (port["host"], port["proto"]) in seen:
                stack_ask(asks, "block", f"twice:{port['host']}", f"Porten {port['host']} bruges to gange i appen.",
                          f"Port {port['host']} is used twice by the app.")
            seen.add((port["host"], port["proto"]))
    services[main]["container_name"] = ctx["id"]
    plan.update(services=services, mounts=mounts, ports=ports, env=envs, main=main, networks=networks, configs=configs,
                memory=memory, hints=hints, web=stack_web(project, main, services, ports))
    return plan


def stack_main(project, ctx):
    meta = project.get("x-casaos") if isinstance(project.get("x-casaos"), dict) else {}
    names = list(project["services"])
    if meta.get("main") in names:
        return meta["main"]
    return next((n for n in names if project["services"][n].get("ports")), names[0])


def stack_local(value):
    """A text of the store in English (it has no Danish), without control characters."""
    if isinstance(value, dict):
        lower = {str(k).lower(): v for k, v in value.items()}
        value = lower.get("da_dk") or lower.get("en_us") or lower.get("en_gb") or next(iter(value.values()), "")
    return value.strip()[:4000] if isinstance(value, str) else ""


def stack_web(project, main, services, ports):
    """{port, path, scheme} of the page to open, or None."""
    meta = project.get("x-casaos") if isinstance(project.get("x-casaos"), dict) else {}
    wanted = str(meta.get("port_map") or "")
    wanted = int(wanted) if wanted.isdigit() and 0 < int(wanted) < 65536 else None
    host = services[main].get("network_mode") == "host"
    number_ = wanted if host else None
    if not host:
        tcp = [p for p in ports if p["proto"] == "tcp" and p["host"] is not None]
        found = next((p for p in tcp if wanted and p["default"] == wanted), None)
        found = found or next((p for p in tcp if p["service"] == main and p["container"] not in NOT_WEB), None)
        number_ = found["host"] if found else None
    if not number_:
        return None
    path = meta.get("index") if isinstance(meta.get("index"), str) and STACK_WEB_PATH.fullmatch(meta["index"]) else "/"
    return {"port": number_, "path": path, "scheme": "https" if meta.get("scheme") == "https" else "http"}


# ---------------------------------------------------------------- ports

def stack_port_owners(conf, items, sid):
    """{(port, proto): who} for every port something else owns, running or not. sid's own are left out."""
    taken = {}
    for port, who in STACK_RESERVED_PORTS.items():
        taken[(port, "tcp")] = taken[(port, "udp")] = who
    for spec in all_specs():
        for p in spec.get("ports", []):
            taken[(p["host"], p["proto"])] = spec["name"]
        if spec.get("network") == "host" and spec.get("web_port"):
            taken[(spec["web_port"], "tcp")] = spec["name"]
    for record in stack_all():
        if record["id"] != sid:
            for port, proto in record.get("claims", []):
                taken[(port, proto)] = record["name"]
    mine = stack_read(sid) or {}
    own = {tuple(p) for p in mine.get("claims", [])}
    for c in items:
        if c["name"] != sid and not c["name"].startswith(f"kw-{sid}-"):
            for port in c["ports"]:
                if port not in own:
                    taken.setdefault(port, c["name"])
    return taken


def stack_claims(plan):
    """[[port, proto]] the app will hold: published ports, and the web page of one on the machine's own network."""
    out = {(p["host"], p["proto"]) for p in plan["ports"] if p["host"] is not None}
    if plan["services"][plan["main"]].get("network_mode") == "host" and plan["web"]:
        out.add((plan["web"]["port"], "tcp"))
    return sorted([list(p) for p in out])


def stack_port_problem(port, proto, taken, mine):
    """Who has the port, or None when it is free."""
    if (port, proto) in taken:
        return taken[(port, proto)]
    if (port, proto) not in mine and port_busy(port, proto):
        return "et program på maskinen"
    return None


def stack_suggest(port, proto, taken, used):
    for candidate in range(port + 1, min(port + 300, 65536)):
        if candidate >= 1024 and (candidate, proto) not in taken and candidate not in used and not port_busy(candidate, proto):
            return candidate
    return None


def stack_check_ports(conf, items, sid, plan, old=None):
    taken = stack_port_owners(conf, items, sid)
    mine = {tuple(p) for p in (old or {}).get("claims", [])}
    for port, proto in stack_claims(plan):
        who = stack_port_problem(port, proto, taken, mine)
        if who:
            raise Refused(f"Porten {port} bruges allerede af {who}. Vælg en anden port.")


# ---------------------------------------------------------------- places and folders

def stack_id_free(conf, sid, items):
    if not isinstance(sid, str) or not APP_ID.fullmatch(sid):
        raise Refused("Navnet (id) må kun have små bogstaver, tal og bindestreg (2-31 tegn)")
    if sid in STACK_TAKEN_IDS or sid.startswith(("vm-", "disk-", "kw-")) or is_locked(conf, sid) or sid in conf["reserve"] \
            or sid in {u["unit"] for u in standby_units(conf["raw"])}:
        raise Refused("Navnet er reserveret. Vælg et andet.")
    if stack_read(sid) or read_spec(sid) or os.path.lexists(spec_path(sid)):
        raise Refused("Der er allerede en app med det navn")
    if any(c["name"] == sid or c["app"] == sid or c["name"].startswith(f"kw-{sid}-") for c in items):
        raise Refused(f"Navnet {sid} bruges allerede af en anden container")
    for place in conf["places"]:
        if os.path.lexists(os.path.join(place["path"], sid)):
            raise Refused(f"Der ligger allerede data med navnet {sid} på stedet {place['name']}. Vælg et andet navn.")


def stack_room(place, extra_gb=0.0):
    try:
        if place["path"] == DATA:
            data_root()
        free = free_gb(place["path"])
    except OSError:
        raise Refused(f"Stedet {place['name']} kan ikke læses") from None
    if free - extra_gb < place["min_free_gb"]:
        raise Refused(f"Der er for lidt plads på {place['name']}: {free:.1f} GB ledig. Der skal være mindst {place['min_free_gb']:g} GB.")


def stack_shared_free(sid, plan_mounts):
    """Two apps must not get folders inside each other when one of them may write there."""
    for record in stack_all():
        if record["id"] == sid:
            continue
        for other in record.get("shared", []):
            for mount in plan_mounts:
                if mount["kind"] != "shared" or other["path"] == mount["path"]:
                    continue
                if path_inside(mount["path"], other["path"]) and not other["ro"] \
                        or path_inside(other["path"], mount["path"]) and not mount["ro"]:
                    raise Refused(f"Mappen {mount['path']} ligger inde i eller omkring en mappe, som {record['name']} skriver i. "
                                  "Vælg en anden mappe.")


def stack_verify_folders(conf, record):
    """Before every start: the place is there and every folder is a real folder, reached without a link."""
    place = place_of(conf, record["place"])
    base = os.path.join(place["path"], record["id"])
    try:
        for path in record.get("paths", []):
            if not path_inside(path, base) or path == base:
                raise Refused("Appens mapper er ikke, hvor de skal være. Appen startes ikke.")
            os.close(open_dir(place["path"], *path[len(place["path"]) + 1:].split("/")))
        for row in record.get("shared", []):
            owner = place_of(conf, row["place"])
            if protected_path(row["path"]) or not path_inside(row["path"], os.path.join(owner["path"], STACK_SHARED)):
                raise Refused("Appens mapper er ikke, hvor de skal være. Appen startes ikke.")
            os.close(open_dir(owner["path"], *row["path"][len(owner["path"]) + 1:].split("/")))
            if not row["ro"] and not stack_may_write(row["path"]):
                raise Refused(f"Appen må ikke skrive i {row['path']}, fordi stedet ikke er monteret med nosuid og nodev. "
                              "Appen startes ikke. Ret monteringen, eller vælg en anden mappe.")
    except FileNotFoundError:
        raise Refused(f"En af appens mapper mangler på {place['name']}. Er drevet sat i?") from None
    for row in record.get("devices", []):
        if not os.path.exists(device_path(row)):
            raise Refused(f"Enheden {row} findes ikke. Er den sat i?")
    return place


def stack_make_folders(record):
    """Creates the app's folders under its place, never through a link. Returns those that are new or still empty."""
    place = record["place_path"]
    if place == DATA:
        data_root()
    fresh = []
    os.close(open_dir(place, record["id"], create=True, mode=0o700))
    for path in record["paths"]:
        fd = open_dir(place, *path[len(place) + 1:].split("/"), create=True, mode=0o755)
        try:
            if not os.listdir(fd):
                fresh.append(path)
        finally:
            os.close(fd)
    return fresh


def stack_own_folders(record, project, fresh):
    """An empty folder gets the owner the program runs as, so it can write; a user known only by name cannot be looked up
    from here, and then every user may write (the folder above is root's alone, so nobody else on the machine gets in)."""
    volumes = {name: row["driver_opts"]["device"] for name, row in project.get("volumes", {}).items()}
    for service in project["services"].values():
        binds = [m["source"] for m in service.get("volumes", []) if m["type"] == "bind" and not m.get("read_only")]
        binds += [volumes[m["source"]] for m in service.get("volumes", []) if m["type"] == "volume" and m["source"] in volumes]
        env = service.get("environment", {})
        user = service.get("user") or (f"{env['PUID']}:{env.get('PGID', env['PUID'])}" if str(env.get("PUID", "")).isdigit() else "")
        named = False
        if not user:
            _, out = docker("image", "inspect", "--format", "{{.Config.User}}", service["image"], merge=False)
            user, named = out.strip(), True
        if not user or user.split(":")[0] in ("0", "root"):
            continue
        for path in binds:
            if path not in fresh:
                continue
            fd = open_dir(record["place_path"], *path[len(record["place_path"]) + 1:].split("/"))
            try:
                if USER.fullmatch(user):
                    os.fchown(fd, *owner_ids(user))
                elif named or not user.split(":")[0].isdigit():
                    os.fchmod(fd, 0o777)
            finally:
                os.close(fd)


def stack_project(plan, record):
    """The compose project Docker gets, built from the plan only."""
    services = {name: dict(row) for name, row in plan["services"].items()}
    volumes = {}
    for name, service in services.items():
        mounts = []
        for m in [m for m in plan["mounts"] if m["service"] == name]:
            if m["kind"] == "tmpfs":
                mounts.append({"type": "tmpfs", "target": m["target"]})
                continue
            row = {"target": m["target"], **({"read_only": True} if m["ro"] else {})}
            if m["kind"] == "system":
                mounts.append({"type": "bind", "source": m["source"], **row, "bind": {"create_host_path": False}})
            elif m["volume"]:
                volumes[m["volume"]] = {"driver": "local", "driver_opts": {"type": "none", "o": "bind", "device": m["path"]},
                                        "labels": {STACK_LABEL: record["id"]}}
                mounts.append({"type": "volume", "source": m["volume"], **row})
            else:
                mounts.append({"type": "bind", "source": m["path"], **row, "bind": {"create_host_path": False}})
        if mounts:
            service["volumes"] = mounts
        if plan["devices"].get(name):
            service["devices"] = plan["devices"][name]
        ports = [{"target": p["container"], "published": str(p["host"]), "protocol": p["proto"],
                  **({"host_ip": p["host_ip"]} if p["host_ip"] else {})} for p in plan["ports"]
                 if p["service"] == name and p["host"] is not None]
        if ports:
            service["ports"] = ports
    project = {"name": f"kw-{record['id']}", "services": services}
    nets = {n: {**v, "labels": {STACK_LABEL: record["id"]}} for n, v in plan["networks"].items()}
    nets.setdefault("default", {"labels": {STACK_LABEL: record["id"]}})
    project["networks"] = nets
    if volumes:
        project["volumes"] = volumes
    if plan["configs"]:
        project["configs"] = plan["configs"]
    return project


# ---------------------------------------------------------------- the request

def stack_input(raw, old=None):
    """The fields the page sent, each checked for shape; with old, what is not sent is kept."""
    if not isinstance(raw, dict):
        raise Refused("Beskrivelsen skal være et JSON-objekt")
    known = ("id", "name", "store_id", "compose", "env", "vars", "ports", "folders", "place", "accept", "memory_mb")
    for key in raw:
        if key not in known:
            raise Refused(f"Feltet \"{clean(key, 40)}\" er ikke tilladt")
    spec = dict(raw)
    if old:
        if spec.get("id", old["id"]) != old["id"] or spec.get("place", old["place"]) != old["place"] \
                or spec.get("store_id", old["store_id"]) != old["store_id"] or old["store_id"] and spec.get("compose"):
            raise Refused("Navn, sted og kilde kan ikke ændres. Fjern appen og installér den igen.")
        spec.update(id=old["id"], place=old["place"], store_id=old["store_id"])
        for key in ("name", "vars", "folders", "memory_mb"):
            spec.setdefault(key, old.get(key))
        if not old["store_id"]:
            spec.setdefault("compose", old["source"])
    vars_ = spec.get("vars") or {}
    if not isinstance(vars_, dict) or len(vars_) > 100:
        raise Refused("Variablerne er ikke gyldige")
    if old:  # the page never sees the kept values, so null (or nothing) keeps them
        vars_ = {**(old.get("vars") or {}), **{k: v for k, v in vars_.items() if v is not None}}
    for key, value in vars_.items():
        if not ENV_KEY.fullmatch(str(key)) or not isinstance(value, str) or len(value) > 4096 \
                or any(c in value for c in "'\0\r\n") or str(key).startswith(("DOCKER_", "COMPOSE_", "LD_")) or key in ("PATH", "HOME"):
            raise Refused(f"Variablen {clean(key, 40)} er ikke gyldig (ingen ' eller linjeskift)")
    folders = spec.get("folders") or {}
    if not isinstance(folders, dict) or len(folders) > STACK_MAX_VOLUMES:
        raise Refused("Mapperne er ikke gyldige")
    spec.update(vars=vars_, folders=folders, place=spec.get("place") or "system")
    return spec


def stack_source(conf, spec, record=None):
    """(compose text, store meta or None). record: an installed app, whose kept text is used unless refresh is wanted."""
    if spec.get("store_id"):
        recipe = store_recipe(spec["store_id"])
        return recipe["source"], recipe
    if not isinstance(spec.get("compose"), str):
        raise Refused("Vælg en app fra butikken, eller indsæt en compose-fil")
    if not conf["allow_custom"] and not record:
        raise Refused("Egne apps er slået fra på denne maskine")
    return spec["compose"], None


def stack_prepare(conf, spec, source, meta, place, env=None, ports=None):
    """(plan, unset variables) for one request. env and ports default to the request's."""
    sid = spec["id"]
    values = stack_values(sid, spec["vars"], bool(spec["folders"]))
    project, unset = stack_config(source, values, spec["vars"])
    aliases = {sid, "kwcheck"}
    aliases |= {str(n).lower() for n in (spec.get("store_id"), (meta or {}).get("compose_name"), (meta or {}).get("dir"),
                                         stack_main(project, {})) if n}
    memory = budget_meminfo()
    plan = stack_analyse(conf, project, {
        "id": sid, "place": place, "aliases": aliases, "env": env if env is not None else spec.get("env"),
        "ports": ports if ports is not None else stack_port_overrides(spec.get("ports")), "folders": spec["folders"],
        "memory_mb": spec.get("memory_mb"), "total_mb": memory[0] if memory else 8192, "meta": meta})
    plan["project_meta"] = project.get("x-casaos") if isinstance(project.get("x-casaos"), dict) else {}
    return plan, unset


def stack_refuse(plan, accept, known=()):
    """Nothing blocked is installed; what needs a yes is installed only with one."""
    blocked = [a["text"] for a in plan["asks"] if a["level"] == "block"]
    if blocked:
        raise Refused(" ".join(blocked[:3]))
    warns = [a["text"] for a in plan["asks"] if a["level"] == "warn" and a["key"] not in known]
    if warns and accept is not True:
        raise Refused("Appen kræver, at du siger ja til: " + " ".join(warns[:5]))


def stack_record(conf, spec, plan, source, meta, place, env, old=None):
    """What is kept about an app. env: only what the user set, so a newer compose file brings its own new defaults."""
    info = plan["project_meta"]
    title = stack_local(info.get("title")) or (meta or {}).get("name") or spec["id"]
    name = plain_text(spec.get("name") or (old or {}).get("name") or title[:60], "Navnet", 60)
    own = sorted({m["path"] for m in plan["mounts"] if m["kind"] == "own"})
    shared = [{"path": m["path"], "place": m["place"]["id"], "ro": m["ro"]} for m in plan["mounts"] if m["kind"] == "shared"]
    given = stack_env_overrides(env, {n: s["environment"] for n, s in plan["services"].items()})
    overrides = [{"service": n, "key": k, "value": v} for n, rows in sorted(given.items()) if n in plan["services"]
                 for k, v in rows.items()]
    return {"id": spec["id"], "name": name, "store_id": spec.get("store_id"), "version": (meta or {}).get("version", ""),
            "sha": (meta or {}).get("sha", ""),
            "meta": {k: (meta or {}).get(k) for k in ("version", "sha", "dir", "compose_name", "name")}, "place": place["id"], "place_path": place["path"], "source": source,
            "vars": spec["vars"], "folders": spec["folders"], "memory_mb": spec.get("memory_mb"),
            "env": overrides, "claims": stack_claims(plan),
            "ports": [{k: p[k] for k in ("service", "container", "proto", "host")} for p in plan["ports"]],
            "paths": own, "shared": shared, "devices": sorted({d.split(":")[0] for rows in plan["devices"].values() for d in rows}),
            "web": plan["web"], "main": plan["main"], "services": sorted(plan["services"]),
            "once": sorted(n for n, s in plan["services"].items() if s["restart"] != "unless-stopped"),
            "accepted": sorted(a["key"] for a in plan["asks"] if a["level"] == "warn"),
            "icon": (meta or {}).get("icon_data") or (old or {}).get("icon", ""),
            "created": (old or {}).get("created", now()), "updated": now()}


def stack_overrides_of(record):
    """The user's own settings of an installed app, to lay over a new or changed compose file."""
    env = [dict(row) for row in record.get("env", [])]
    ports = {(p["service"], p["container"], p["proto"]): p["host"] for p in record.get("ports", [])}
    return env, ports


def stack_kept_meta(record):
    """The store facts an app was installed with: the same names must give the same folders again."""
    return {**(record.get("meta") or {}), "icon_data": record.get("icon", "")}


# ---------------------------------------------------------------- docker compose

def stack_compose(sid, *args, timeout=180, log=None, path=None):
    """docker compose on the app's own project and our own file, nothing else."""
    args = ["docker", "compose", "-p", f"kw-{sid}", "--project-directory", stack_dir(), "--env-file", "/dev/null",
            "-f", path or stack_file(sid, ".compose.json"), *args]
    return run(args, timeout=timeout, log=log)


def stack_compose_ok(sid, *args, timeout=180, log=None, fallback="Docker kunne ikke udføre det"):
    code, out = stack_compose(sid, *args, timeout=timeout, log=log)
    if code == 127:
        raise Refused(STACK_NO_COMPOSE)
    if code:
        raise Refused(clean(docker_says(out, fallback), 300))
    return out


def stack_containers(sid=None):
    """[{id, stack, service, name, running, state, exit_code, restarts, health, image_id}] of our apps only."""
    code, out = docker("ps", "-aq", "--no-trunc", "--filter", f"label={STACK_LABEL}" + (f"={sid}" if sid else ""), merge=False)
    if code == 127:
        raise Refused("Docker er ikke installeret")
    if code:
        raise Refused("Docker svarer ikke")
    ids = out.split()
    if not ids:
        return []
    _, out = docker("inspect", "--type", "container", *ids, merge=False)
    try:
        rows = json.loads(out or "[]")
    except ValueError:
        raise Refused("Docker svarer ikke") from None
    found = []
    for raw in rows:
        labels = (raw.get("Config") or {}).get("Labels") or {}
        state = raw.get("State") or {}
        if not labels.get(STACK_LABEL) or sid and labels[STACK_LABEL] != sid:
            continue
        found.append({"id": raw.get("Id", ""), "stack": labels[STACK_LABEL], "service": labels.get("com.docker.compose.service", ""),
                      "name": str(raw.get("Name", "")).lstrip("/"), "running": bool(state.get("Running")),
                      "state": state.get("Status", ""), "exit_code": state.get("ExitCode", 0), "restarts": raw.get("RestartCount", 0),
                      "health": (state.get("Health") or {}).get("Status", ""), "image_id": raw.get("Image", ""), "pid": state.get("Pid") or 0})
    return found


def stack_state(record, items):
    mine = [c for c in items if c["stack"] == record["id"]]
    long_running = [s for s in record["services"] if s not in record.get("once", [])] or record["services"]
    if not mine:
        return "missing"
    up = {c["service"] for c in mine if c["running"] and c["state"] != "restarting"}
    if any(c["state"] == "restarting" for c in mine):
        return "restarting"
    if all(s in up for s in long_running):
        return "running"
    return "partial" if up else "stopped"


def stack_verify(record, job):
    """Waits until every long-running service has run for VERIFY_SECONDS without restarting."""
    job.step("Holder øje med, at appen bliver ved med at køre")
    wanted = [s for s in record["services"] if s not in record.get("once", [])]
    start = time.monotonic()
    since, counts, problem = None, None, "Appen startede ikke"
    while time.monotonic() - start < 8 * VERIFY_SECONDS:
        items = {c["service"]: c for c in stack_containers(record["id"])}
        failed = next((s for s in record.get("once", []) if s in items and not items[s]["running"] and items[s]["exit_code"]), None)
        if failed:
            raise Refused(f"Tjenesten {failed} fejlede under opstarten")
        bad = next((s for s in wanted if s not in items or not items[s]["running"] or items[s]["state"] == "restarting"
                    or items[s]["health"] == "unhealthy"), None)
        now_counts = {s: items[s]["restarts"] for s in wanted if s in items}
        if bad or (counts is not None and now_counts != counts):
            problem = f"Tjenesten {bad} kører ikke" if bad else "Appen bliver ved med at genstarte"
            since = None
        elif since is None:
            since = time.monotonic()
        elif time.monotonic() - since >= VERIFY_SECONDS:
            return
        counts = now_counts
        time.sleep(max(POLL, VERIFY_SECONDS / 10))
    raise Refused(f"{problem}. Se appens log.")


def stack_remove_volumes(sid, job=None):
    code, out = docker("volume", "ls", "-q", "--filter", f"label=com.docker.compose.project=kw-{sid}", merge=False)
    for name in out.split() if not code else []:
        if name.startswith(f"kw-{sid}_"):
            docker("volume", "rm", name, log=job.log if job else None)


def stack_down(sid, job=None):
    """Removes the app's containers, networks and volume names. The data folders stay where they are."""
    log = job.log if job else None
    if os.path.exists(stack_file(sid, ".compose.json")):
        stack_compose(sid, "down", "--remove-orphans", "--timeout", "60", timeout=600, log=log)
    left = stack_containers(sid)
    if left:
        docker("rm", "-f", *[c["id"] for c in left], timeout=300, log=log)
        if stack_containers(sid):
            raise Refused("Appens containere kunne ikke fjernes")
    stack_remove_volumes(sid, job)


def stack_pull(conf, project, job):
    images = {}
    for name, service in sorted(project["services"].items()):
        if service["image"] not in images:
            images[service["image"]] = pull(conf, service["image"], job, required=False)
    return images


def stack_up(conf, record, job, start):
    """The folders are checked here, when the old containers have stopped: until then one could swap a folder for a link."""
    stack_verify_folders(conf, record)
    job.step("Starter appen" if start else "Gør appen klar")
    stack_compose_ok(record["id"], "up", "-d" if start else "--no-start", "--remove-orphans", "--pull", "never",
                     timeout=STACK_UP_SECONDS, log=job.log, fallback="Appen kunne ikke startes")


def stack_aside(record, name):
    """Moves the app's data into the removed folder of its place; an app without data leaves nothing behind."""
    place = record["place_path"]
    source = os.path.join(place, record["id"])
    if not os.path.isdir(source) or os.path.islink(source):
        return None
    if not any(files for _, _, files in os.walk(source)):
        shutil.rmtree(source, ignore_errors=True)
        return None
    os.close(open_dir(place, STACK_REMOVED_DIR, create=True))
    moved = name or f"{record['id']}-{stamp()}"
    while os.path.lexists(os.path.join(place, STACK_REMOVED_DIR, moved)):
        time.sleep(1)
        moved = f"{record['id']}-{stamp()}"
    os.rename(source, os.path.join(place, STACK_REMOVED_DIR, moved))
    return moved


# ---------------------------------------------------------------- jobs

def stack_work_install(conf, job, spec):
    spec = stack_input(spec)
    sid = job.data["app"]
    if spec.get("id") != sid:
        raise Refused("Jobbet passer ikke til appen")
    job.step("Kontrollerer")
    place = place_of(conf, spec["place"])
    source, meta = stack_source(conf, spec)
    plan, _ = stack_prepare(conf, spec, source, meta, place)
    stack_refuse(plan, spec.get("accept"))
    items = need_containers()
    stack_id_free(conf, sid, items)
    stack_check_ports(conf, items, sid, plan)
    stack_shared_free(sid, plan["mounts"])
    stack_room(place)
    record = stack_record(conf, spec, plan, source, meta, place, spec.get("env"))
    project = stack_project(plan, record)
    job.save(stack_place=place["path"], phase="files")
    try:
        fresh = stack_make_folders(record)
        stack_save(record, project)
        images = stack_pull(conf, project, job)
        stack_room(place)
        stack_own_folders(record, project, fresh)
        stack_remove_volumes(sid, job)  # names left by an earlier app must not decide where the data goes
        stack_up(conf, record, job, True)
        stack_verify(record, job)
    except BaseException as exc:
        job.step("Rydder op efter fejlen")
        try:
            _, out = stack_compose(sid, "logs", "--tail", "50", "--no-color", timeout=60)
            job.say(out[-10_000:])
            stack_drop(sid, record, job)
        except (Refused, OSError) as again:
            job.say(f"Oprydningen lykkedes ikke helt: {again}")
        if isinstance(exc, Refused):
            raise Refused(f"{str(exc).rstrip('.')}. Intet er installeret.") from None
        if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
            raise Refused("Disken er fuld. Intet er installeret.") from None
        raise
    record["images"] = images
    atomic_write(stack_file(sid), json.dumps(record, ensure_ascii=False, indent=1) + "\n")
    job.save(phase="committed")
    job.say("Appen kører")


def stack_drop(sid, record, job=None):
    """Takes a half installed app away again: containers, then record, then data moved aside."""
    stack_down(sid, job)
    stack_forget(sid)
    moved = stack_aside(record, None)
    if moved and job:
        job.say(f"Data ligger under fjernede data som {moved}")


def stack_keep_old(sid):
    """Copies of the record and compose file, so a change can be taken back, also after a power cut."""
    for ext, old in ((".json", ".old.json"), (".compose.json", ".old.compose.json")):
        atomic_write(stack_file(sid, old), read_text(stack_file(sid, ext)))


def stack_restore_old(conf, sid, job, was, images):
    """Puts the app back as it was before a change: files, image names, containers."""
    if not os.path.exists(stack_file(sid, ".old.json")):
        return
    stack_down(sid, job)
    for ref, image_id in images or []:
        if "@" not in ref and image_id:
            docker("tag", image_id, ref, log=job.log if job else None)
    for ext, old in ((".compose.json", ".old.compose.json"), (".json", ".old.json")):
        atomic_write(stack_file(sid, ext), read_text(stack_file(sid, old)))
    record = stack_need(sid)
    stack_up(conf, record, job or Quiet(), was)
    for ext in (".old.json", ".old.compose.json"):
        os.unlink(stack_file(sid, ext))


def stack_change(conf, job, record, spec, source, meta, env, ports, accept, pull_all):
    """Replaces the app with one made from a new plan; takes it all back when the new one does not keep running."""
    sid = record["id"]
    place = stack_verify_folders(conf, record)
    plan, _ = stack_prepare(conf, spec, source, meta, place, env=env, ports=ports)
    stack_refuse(plan, accept, record.get("accepted", []))
    items = need_containers()
    stack_check_ports(conf, items, sid, plan, record)
    stack_shared_free(sid, plan["mounts"])
    stack_room(place)
    new = stack_record(conf, spec, plan, source, meta, place, env, record)
    project = stack_project(plan, new)
    mine = stack_containers(sid)
    was = any(c["running"] for c in mine)
    # What the app runs on right now, not what the image's name points at: another app with the same image may have moved it.
    before = read_json(stack_file(sid, ".compose.json")).get("services") or {}
    runs = {before[c["service"]].get("image"): c["image_id"] for c in mine if c["service"] in before and c["image_id"]}
    refs = sorted({s["image"] for s in project["services"].values()})
    old_images = [[ref, runs.get(ref) or (image_info(ref) or {}).get("id", "")] for ref in refs]
    job.save(stack_place=place["path"], was_running=was, old_images=old_images, phase="pull")
    try:
        fresh = stack_make_folders(new)
        if pull_all:
            new["images"] = stack_pull(conf, project, job)
        else:
            for name, service in sorted(project["services"].items()):
                if not image_info(service["image"]):
                    pull(conf, service["image"], job, required=True)
        stack_room(place)
        stack_own_folders(new, project, fresh)
        stack_keep_old(sid)
        job.save(phase="swap")
        if was:
            job.step("Stopper den gamle version")
        stack_down(sid, job)
        stack_save(new, project)
        stack_up(conf, new, job, was)
        if was:
            stack_verify(new, job)
    except BaseException as exc:
        job.step("Sætter den gamle version tilbage")
        try:
            if job.data.get("phase") == "swap":
                _, out = stack_compose(sid, "logs", "--tail", "50", "--no-color", timeout=60)
                job.say(out[-10_000:])
                stack_restore_old(conf, sid, job, was, old_images)
            else:
                for ref, image_id in old_images:  # nothing was touched but a newer image under the same name
                    if "@" not in ref and image_id:
                        docker("tag", image_id, ref, log=job.log)
            job.save(phase=None)
        except (Refused, OSError) as again:
            job.say(f"Den gamle version kunne ikke sættes helt tilbage: {again}")
            raise Refused(f"{str(exc).rstrip('.')}. Den gamle version kunne ikke startes igen: {again}") from None
        if isinstance(exc, Refused):
            raise Refused(f"{str(exc).rstrip('.')}. Den gamle version kører videre.") from None
        if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
            raise Refused("Disken er fuld. Den gamle version kører videre.") from None
        raise
    job.save(phase="committed")
    for ext in (".old.json", ".old.compose.json"):
        os.unlink(stack_file(sid, ext))
    job.say("Færdig" if was else "Ændringen er gemt. Appen er stadig stoppet.")


def stack_edit_request(record, spec):
    """(spec, env, ports) of an edit: what is sent replaces what the app has; secrets sent as null are kept."""
    env, ports = stack_overrides_of(record)
    spec = stack_input(spec, record)
    sent = spec.get("env")
    if sent is not None:
        have = {(r["service"], r["key"]) for r in env}
        if isinstance(sent, dict):
            sent = [{"service": s, "key": k, "value": v} for k, v in sent.items() for s in record["services"]
                    if (s, k) in have or len(record["services"]) == 1]
        if not isinstance(sent, list) or not all(isinstance(r, dict) and isinstance(r.get("service"), str)
                                                 and isinstance(r.get("key"), str) for r in sent):
            raise Refused("Indstillingerne er ikke gyldige")
        merged = {(r["service"], r["key"]): r for r in env}
        for row in sent:
            if row.get("value") is not None:
                merged[(row["service"], row["key"])] = row
        env = list(merged.values())
    ports.update(stack_port_overrides(spec.get("ports")))
    return spec, env, ports


def stack_work_edit(conf, job, spec):
    record = stack_need(job.data["app"])
    job.step("Kontrollerer")
    spec = spec or {}
    accept = spec.get("accept")
    wanted, env, ports = stack_edit_request(record, spec)
    if record["store_id"]:
        source, meta = record["source"], stack_kept_meta(record)
    else:
        source, meta = wanted["compose"], None
    stack_change(conf, job, record, wanted, source, meta, env, ports, accept, False)


def stack_work_update(conf, job, spec):
    record = stack_need(job.data["app"])
    job.step("Kontrollerer")
    wanted = stack_input({}, record)
    env, ports = stack_overrides_of(record)
    if record["store_id"]:
        source, meta = stack_source(conf, wanted, record)
    else:
        source, meta = record["source"], None
    job.say("Appen opdateres. Data ændres af appen selv; tag en sikkerhedskopi først, hvis de er vigtige.")
    stack_change(conf, job, record, wanted, source, meta, env, ports, job.data.get("accept") is True, True)


def stack_backup_folder(record):
    os.close(open_dir(record["place_path"], STACK_BACKUP_DIR, record["id"], create=True))
    return os.path.join(record["place_path"], STACK_BACKUP_DIR, record["id"])


def stack_backups(record):
    folder = os.path.join(record["place_path"], STACK_BACKUP_DIR, record["id"])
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


def stack_work_backup(conf, job, _spec):
    record = stack_need(job.data["app"])
    sid = record["id"]
    place = stack_verify_folders(conf, record)
    os.close(open_dir(place["path"], sid))
    source = os.path.join(place["path"], sid)
    stack_room(place, tree_size(source) / 1e9)
    was = any(c["running"] for c in stack_containers(sid))
    job.save(stack_place=place["path"], was_running=was, phase="backup")
    folder = stack_backup_folder(record)
    name = f"{stamp()}.tar.gz"
    while os.path.lexists(os.path.join(folder, name)):
        time.sleep(1)
        name = f"{stamp()}.tar.gz"
    tmp = os.path.join(folder, f".{name}.tmp")
    try:
        if was:
            job.step("Stopper appen imens")
            stack_compose_ok(sid, "stop", "--timeout", "60", timeout=600, log=job.log)
        job.step("Pakker data")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as raw:
                with tarfile.open(fileobj=raw, mode="w:gz") as tar:
                    tar.add(source, arcname=sid)
                raw.flush()
                os.fsync(raw.fileno())
            os.rename(tmp, os.path.join(folder, name))
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise Refused("Disken blev fuld under sikkerhedskopien") from None
            raise
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        if was:
            job.step("Starter appen igen")
            stack_up(conf, record, job, True)
    for old in stack_backups(record)[KEEP_BACKUPS:]:
        os.unlink(os.path.join(folder, old["file"]))
    job.say(f"Sikkerhedskopi gemt: {name}" + (". Dine egne filer i delte mapper er ikke med." if record.get("shared") else ""))


def stack_work_restore(conf, job, _spec):
    record = stack_need(job.data["app"])
    sid, name = record["id"], job.data.get("file", "")
    place = stack_verify_folders(conf, record)
    path = place["path"]
    if not BACKUP.fullmatch(name):
        raise Refused("Sikkerhedskopien findes ikke")
    try:
        dfd = open_dir(path, STACK_BACKUP_DIR, sid)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
        finally:
            os.close(dfd)
    except OSError:
        raise Refused("Sikkerhedskopien findes ikke") from None
    work, skipped = f".restore-{job.data['id']}", []
    with os.fdopen(fd, "rb") as raw:
        if not stat.S_ISREG(os.fstat(raw.fileno()).st_mode):
            raise Refused("Sikkerhedskopien findes ikke")
        try:
            with tarfile.open(fileobj=raw, mode="r:gz") as tar:
                stack_room(place, sum(m.size for m in tar.getmembers()) / 1e9)
                job.save(stack_place=path, restore_dir=work, phase="extract")
                os.close(open_dir(path, work, create=True))
                job.step("Pakker sikkerhedskopien ud")
                tar.extractall(os.path.join(path, work), filter=restore_filter(sid, skipped), numeric_owner=True)
        except BaseException as exc:  # nothing of the app is touched yet: only the unpacked half goes away
            shutil.rmtree(os.path.join(path, work), ignore_errors=True)
            if isinstance(exc, (tarfile.TarError, EOFError, gzip.BadGzipFile, zlib.error)):
                raise Refused("Sikkerhedskopien er beskadiget") from None
            if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                raise Refused("Disken er fuld") from None
            raise
    for line in skipped:
        job.say(f"Ikke gendannet: {line}")
    if skipped:
        job.save(warning=f"Ikke alt blev gendannet. Det mangler: {len(skipped)} filer eller genveje. Se jobbets log.")
    restored = os.path.join(path, work, sid)
    info = os.lstat(restored) if os.path.lexists(restored) else None
    if not info or not stat.S_ISDIR(info.st_mode):
        shutil.rmtree(os.path.join(path, work), ignore_errors=True)
        raise Refused("Sikkerhedskopien indeholder ingen data til appen")
    was = any(c["running"] for c in stack_containers(sid))
    job.save(was_running=was)
    if was:
        job.step("Stopper appen")
        stack_compose_ok(sid, "stop", "--timeout", "60", timeout=600, log=job.log)
    os.close(open_dir(path, STACK_REMOVED_DIR, create=True))
    moved = f"{sid}-{stamp()}"
    while os.path.lexists(os.path.join(path, STACK_REMOVED_DIR, moved)):
        time.sleep(1)
        moved = f"{sid}-{stamp()}"
    if os.path.lexists(os.path.join(path, sid)):
        job.save(moved_to=moved, phase="swap")
        os.rename(os.path.join(path, sid), os.path.join(path, STACK_REMOVED_DIR, moved))
    os.rename(restored, os.path.join(path, sid))
    os.chmod(os.path.join(path, sid), 0o700)
    job.save(phase="committed")
    shutil.rmtree(os.path.join(path, work), ignore_errors=True)
    job.say(f"De gamle data ligger under fjernede data som {moved}")
    stack_make_folders(record)
    stack_verify_folders(conf, record)
    if was:
        job.step("Starter appen igen")
        stack_up(conf, record, job, True)


# ---------------------------------------------------------------- recovery

def stack_recover(conf, job):
    """What a job that died halfway left behind. The app's lock is held."""
    sid, what, phase = job["app"], job["what"], job.get("phase")
    if phase is None or not APP_ID.fullmatch(sid):
        return  # it never changed anything
    path = job.get("stack_place")
    record = stack_read(sid)
    if what == "stack-install":
        if phase != "committed":
            stack_drop(sid, record or {"id": sid, "place_path": path or DATA})
        return
    if what in ("stack-edit", "stack-update"):
        if phase == "swap":
            stack_restore_old(conf, sid, None, job.get("was_running"), job.get("old_images"))
        elif phase == "pull":
            for ref, image_id in job.get("old_images") or []:
                if "@" not in ref and image_id:
                    docker("tag", image_id, ref)
        for ext in (".old.json", ".old.compose.json"):
            if os.path.exists(stack_file(sid, ext)):
                os.unlink(stack_file(sid, ext))
        return
    if not record or not path or path != record["place_path"]:
        return
    place_of(conf, record["place"])  # a drive that is not there cannot be cleaned up yet
    if what == "stack-backup":
        folder = os.path.join(path, STACK_BACKUP_DIR, sid)
        for name in os.listdir(folder) if os.path.isdir(folder) else []:
            if BACKUP_TMP.fullmatch(name):
                os.unlink(os.path.join(folder, name))
    if what == "stack-restore":
        if job.get("moved_to") and phase != "committed":
            moved = os.path.join(path, STACK_REMOVED_DIR, job["moved_to"])
            if not os.path.lexists(os.path.join(path, sid)) and os.path.isdir(moved) and not os.path.islink(moved):
                os.rename(moved, os.path.join(path, sid))
        if job.get("restore_dir"):
            shutil.rmtree(os.path.join(path, job["restore_dir"]), ignore_errors=True)
    if job.get("was_running"):
        stack_up(conf, record, Quiet(), True)


def stack_at_boot(conf):
    """Docker starts apps by itself at boot; one whose folders are missing or changed is stopped again. One that Docker
    gave up, or that was stopped here at an earlier start, is started in a unit of its own: that may take long."""
    ready = []
    for record in stack_all():
        try:
            stack_verify_folders(conf, record)
            ready.append(record)
        except (Refused, OSError):
            with Lock(record["id"], 0) as lock:
                if lock.got:
                    stack_compose(record["id"], "stop", "--timeout", "30", timeout=80)
    items = stack_containers() if ready else []
    if any(stack_asleep(record, items) for record in ready):
        run(["systemd-run", "--quiet", "--collect", f"--unit={STACK_WAKE_UNIT}", HELPER, "stack", "wake"], timeout=30)


def stack_asleep(record, items):
    """An app that ought to run, and does not: nobody stopped it by hand, and it is more than a helper that has finished."""
    return not os.path.lexists(stack_file(record["id"], ".off")) and any(
        c["stack"] == record["id"] and not c["running"] and c["service"] not in record.get("once", []) for c in items)


def stack_begin(conf, record, timeout):
    sid = record["id"]
    stack_verify_folders(conf, record)  # also after a stop: a container may change its folders while it stops
    idle = not any(c["running"] for c in stack_containers(sid))
    try:
        stack_compose_ok(sid, "up", "-d", "--remove-orphans", "--pull", "never", timeout=timeout, fallback="Appen kunne ikke startes")
    except Refused:
        if idle:  # half an app that nobody asked for would keep running (a database without its page)
            stack_compose(sid, "stop", "--timeout", "30", timeout=100)
        raise


def stack_wake(conf, mountpoint=None):
    """Starts the apps that ought to run and do not. Docker never tries again when a drive was missing, and an app that kept
    running still has the old, dead drive open. mountpoint: only those with something on the drive that came back."""
    for record in stack_all():
        sid = record["id"]
        if mountpoint and not any(path_inside(p, mountpoint)
                                  for p in [record["place_path"], *(r["path"] for r in record.get("shared", []))]):
            continue
        with Lock(sid, 60) as lock:
            try:
                if not lock.got:
                    continue
                settle_app(conf, sid, True)
                if any(j.get("app") == sid and j.get("state") in ("queued", "running") for j in all_jobs()):
                    continue
                stack_verify_folders(conf, record)
                items = stack_containers(sid)
                dead = mountpoint and any(c["running"] and stack_dead_mount(sid, c, mountpoint) for c in items)
                if dead:
                    stack_compose_ok(sid, "stop", "--timeout", "30", timeout=170)
                if dead or stack_asleep(record, items):
                    stack_begin(conf, record, STACK_UP_SECONDS)
            except (Refused, OSError) as exc:  # the next app may still come up
                print(f"kiosk-warden: {sid}: {exc}", file=sys.stderr)
    return {}


def mount_numbers(pid, target):
    """The device number of what is mounted on target, as that process sees it; "" when nothing is."""
    found = ""
    for row in (line.split() for line in read_text(os.path.join(STACK_PROC, str(pid), "mountinfo")).splitlines()):
        if len(row) > 4 and re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), row[4]) == target:
            found = row[2]
    return found


def stack_dead_mount(sid, container, mountpoint):
    """True when a running container has a folder open on that drive from before it was taken out."""
    project = read_json(stack_file(sid, ".compose.json"))
    volumes = {name: (v.get("driver_opts") or {}).get("device", "") for name, v in (project.get("volumes") or {}).items()}
    service = (project.get("services") or {}).get(container["service"]) or {}
    now_there = mount_numbers("self", mountpoint)
    for row in service.get("volumes") or []:
        source = volumes.get(row.get("source"), "") if row.get("type") == "volume" else str(row.get("source"))
        if path_inside(source, mountpoint):
            inside = mount_numbers(container["pid"], row["target"])
            if inside and now_there and inside != now_there:
                return True
    return False


# ---------------------------------------------------------------- what the page asks

def stack_describe(conf, raw):
    """Everything the page shows before an install: asks, ports, folders, settings. Nothing is changed."""
    old = stack_read(raw.get("id")) if isinstance(raw, dict) else None
    spec = stack_input(raw, old)
    env = ports = None
    if old:
        spec, env, ports = stack_edit_request(old, raw)
    source, meta = (old["source"], stack_kept_meta(old)) if old and old["store_id"] else stack_source(conf, spec, old)
    spec.setdefault("id", spec.get("store_id") or "app")
    if not isinstance(spec["id"], str) or not APP_ID.fullmatch(spec["id"]):
        raise Refused("Navnet (id) må kun have små bogstaver, tal og bindestreg (2-31 tegn)")
    place = place_of(conf, spec["place"])
    plan, unset = stack_prepare(conf, spec, source, meta, place, env=env, ports=ports)
    items = containers() or []
    taken = stack_port_owners(conf, items, spec["id"] if old else "")
    mine = {tuple(p) for p in (old or {}).get("claims", [])}
    id_error = ""
    if not old:
        try:
            stack_id_free(conf, spec["id"], items)
        except Refused as exc:
            id_error = str(exc)
    used = {p["host"] for p in plan["ports"] if p["host"] is not None}
    shown = []
    for port in plan["ports"]:
        who = stack_port_problem(port["host"], port["proto"], taken, mine) if port["host"] is not None else None
        shown.append({**{k: port[k] for k in ("service", "container", "proto", "host", "default")}, "free": who is None,
                      "used_by": who or "", "suggested": stack_suggest(port["host"], port["proto"], taken, used) if who else None,
                      "help": stack_port_help(plan, port)})
    if plan["services"][plan["main"]].get("network_mode") == "host" and plan["web"]:
        who = stack_port_problem(plan["web"]["port"], "tcp", taken, mine)
        if who:
            stack_ask(plan["asks"], "block", "hostport",
                      f"Porten {plan['web']['port']} bruges allerede af {who}, og den kan ikke vælges om for denne app.",
                      f"Port {plan['web']['port']} is already used by {who}, and it cannot be changed for this app.")
    for name in unset:
        stack_ask(plan["asks"], "ok", f"var:{name}", f"Variablen {name} har ingen værdi.", f"The variable {name} has no value.")
    folders, seen = [], set()
    for mount in plan["mounts"]:
        if mount["kind"] in ("own", "shared") and (mount["service"], mount["target"]) not in seen:
            seen.add((mount["service"], mount["target"]))
            folders.append({"service": mount["service"], "target": mount["target"], "path": mount["path"],
                            "shared": mount["kind"] == "shared", "read_only": mount["ro"], "help": stack_volume_help(plan, mount)})
    secret_values = {}
    env_rows = []
    for row in plan["env"]:
        same = secret_values.setdefault(row["value"], f"{row['service']}.{row['key']}") if row["secret"] and row["value"] else None
        env_rows.append({**row, "value": None if row["secret"] and old else row["value"],
                         "same_as": same if same and same != f"{row['service']}.{row['key']}" else None})
    info = plan["project_meta"]
    tips = info.get("tips") if isinstance(info.get("tips"), dict) else {}
    return {"id": spec["id"], "id_error": id_error, "name": (old or {}).get("name") or stack_local(info.get("title")) or (meta or {}).get("name") or spec["id"],
            "level": stack_level(plan["asks"]), "asks": plan["asks"], "ports": shown, "folders": folders, "env": env_rows,
            "services": [{"name": n, "image": s["image"], "memory_mb": plan["memory"][n]} for n, s in plan["services"].items()],
            "memory_mb": plan["memory"][plan["main"]], "web": plan["web"], "place": place["id"], "missing_vars": unset,
            "tips": stack_local(tips.get("before_install")), "compose": source,
            "places": [{"id": p["id"], "name": p["name"]} for p in conf["places"]]}


def stack_port_help(plan, port):
    for row in plan["hints"].get(port["service"], {}).get("ports") or []:
        if isinstance(row, dict) and str(row.get("container")) == str(port["container"]):
            return stack_local(row.get("description"))
    return ""


def stack_volume_help(plan, mount):
    for row in plan["hints"].get(mount["service"], {}).get("volumes") or []:
        if isinstance(row, dict) and row.get("container") == mount["target"]:
            return stack_local(row.get("description"))
    return ""


def stack_list(conf):
    records = stack_all()
    settle_all(conf, modules_only=True)
    try:
        items = stack_containers()
    except Refused:
        items = []
    updates = store_versions()
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    rows = []
    for record in records:
        job = next((j["id"] for j in jobs if j.get("app") == record["id"] and j.get("state") in ("queued", "running")), None)
        state = stack_state(record, items)
        sha = updates.get(record["store_id"])
        rows.append({"id": record["id"], "name": record["name"], "icon": record.get("icon", ""), "kind": "stack", "state": state,
                     "running": state in ("running", "partial", "restarting"), "web": record.get("web"),
                     "update": bool(sha and sha != record.get("sha")), "locked": False, "place": record["place"],
                     "store_id": record["store_id"], "version": record.get("version", ""), "job": job})
    return rows


def stack_apps(conf):
    """One list for the page: the single apps, the apps made here, and containers somebody else made."""
    try:
        items = containers()
    except Refused:
        items = None
    rows = stack_list(conf) if items is not None else [
        {"id": r["id"], "name": r["name"], "icon": r.get("icon", ""), "kind": "stack", "state": "missing", "running": False,
         "web": r.get("web"), "update": False, "locked": False, "place": r["place"], "job": None} for r in stack_all()]
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    specs = all_specs()
    for spec in specs:
        c = next((c for c in items or [] if c["name"] == spec["id"] and c["app"] == spec["id"]), None)
        web = {"port": c["web_port"], "path": "/", "scheme": "https" if c.get("web_https") else "http"} if c and c.get("web_port") else None
        if spec.get("web_port"):
            web = {"port": spec["web_port"], "path": spec.get("web_path") or "/",
                   "scheme": "https" if spec["web_port"] in HTTPS else "http"}
        rows.append({"id": spec["id"], "name": spec["name"], "icon": "", "kind": "app", "state": c["state"] if c else "missing",
                     "running": bool(c and c["running"]), "web": web, "update": False, "locked": is_locked(conf, spec["id"]),
                     "place": "system",
                     "job": next((j["id"] for j in jobs if j.get("app") == spec["id"] and j.get("state") in ("queued", "running")), None)})
    mine = {r["id"] for r in rows}
    try:
        ours_ = {c["name"] for c in stack_containers()} if items is not None else set()
    except Refused:
        ours_ = set()
    for c in items or []:
        if c["name"] in ours_ or c["app"] in mine or c["name"] in mine or c["name"].endswith(OLD):
            continue
        web = {"port": c["web_port"], "path": "/", "scheme": "https" if c.get("web_https") else "http"} if c.get("web_port") else None
        rows.append({"id": c["name"], "name": c["name"], "icon": "", "kind": "other", "state": c["state"], "running": c["running"],
                     "web": web, "update": False, "locked": is_locked(conf, c["name"]), "place": "system", "job": None})
    return {"apps": sorted(rows, key=lambda r: (r["name"].lower(), r["id"])), "docker": items is not None}


def stack_get(conf, sid):
    record = stack_need(sid)
    try:
        items = stack_containers(sid)
    except Refused:
        items = []
    env = [{**row, "secret": hide, "value": None if hide else row["value"]}
           for row in record.get("env", []) for hide in [stack_secret(row["key"], row["value"])]]
    return {**{k: record.get(k) for k in ("id", "name", "store_id", "version", "place", "web", "folders", "memory_mb", "ports",
                                           "paths", "shared", "devices", "created", "updated", "main", "icon")},
            "compose": record["source"], "env": env, "vars": sorted(record.get("vars", {})), "state": stack_state(record, items),
            "containers": [{k: c[k] for k in ("service", "name", "state", "health", "restarts", "exit_code")} for c in items]}


def stack_locked_run(conf, sid, work):
    """A direct command on an installed app: under its lock, with no job under way."""
    with Lock(sid, 1) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settle_app(conf, sid, True)
        if any(j.get("app") == sid and j.get("state") in ("queued", "running") for j in all_jobs()):
            raise Refused(BUSY)
        return work(stack_need(sid))


def stack_simple(conf, verb, sid):
    def work(record):
        if verb == "stop":
            stack_compose_ok(sid, "stop", "--timeout", "60", timeout=170)
            with contextlib.suppress(OSError):  # so it is not started when the machine or its drive comes back
                atomic_write(stack_file(sid, ".off"), "")
            return {}
        stack_verify_folders(conf, record)
        if verb == "restart":
            stack_compose_ok(sid, "stop", "--timeout", "60", timeout=170)
        stack_begin(conf, record, 170)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(stack_file(sid, ".off"))
        return {}

    return stack_locked_run(conf, sid, work)


def stack_remove(conf, sid):
    """Takes the app away. Its data is moved to the removed folder of its place, never deleted here."""
    def work(record):
        stack_down(sid)
        moved = None
        try:
            place = place_of(conf, record["place"])
        except Refused:
            place = None  # the drive is not there: the data stays on it
        if place and place["path"] == record["place_path"]:
            moved = stack_aside(record, None)
        stack_forget(sid)
        return {"moved": moved, "data_left": not place}

    return stack_locked_run(conf, sid, work)


def stack_removed(conf):
    rows = []
    for place in conf["places"]:
        folder = os.path.join(place["path"], STACK_REMOVED_DIR)
        backups_ = os.path.join(place["path"], STACK_BACKUP_DIR)
        for name in sorted(os.listdir(folder), reverse=True) if os.path.isdir(folder) and not os.path.islink(folder) else []:
            info = os.lstat(os.path.join(folder, name))
            if REMOVED.fullmatch(name) and stat.S_ISDIR(info.st_mode):
                rows.append({"name": name, "app": name[:-16], "kind": "data", "place": place["id"], "time": int(info.st_mtime)})
        for name in sorted(os.listdir(backups_)) if os.path.isdir(backups_) and not os.path.islink(backups_) else []:
            if APP_ID.fullmatch(name) and not stack_read(name):
                found = stack_backups({"id": name, "place_path": place["path"]})
                if found:
                    rows.append({"name": f"{name}-backup", "app": name, "kind": "backup", "place": place["id"],
                                 "time": found[0]["time"], "size": sum(b["size"] for b in found), "backups": len(found)})
    return rows


def stack_purge(conf, pid, name):
    """Deletes removed data, or the backups of a removed app, for good."""
    place = place_of(conf, pid)
    base = name[:-len("-backup")] if name.endswith("-backup") else ""
    if REMOVED.fullmatch(name):
        where = STACK_REMOVED_DIR
    elif APP_ID.fullmatch(base) and not stack_read(base):
        where, name = STACK_BACKUP_DIR, base
    else:
        raise Refused("Ukendt mappe")
    try:
        dfd = open_dir(place["path"], where)
    except FileNotFoundError:
        raise Refused("Ukendt mappe") from None
    try:
        if not stat.S_ISDIR(os.stat(name, dir_fd=dfd, follow_symlinks=False).st_mode):
            raise Refused("Ukendt mappe")
        shutil.rmtree(name, dir_fd=dfd)  # never follows links inside
    except FileNotFoundError:
        raise Refused("Ukendt mappe") from None
    finally:
        os.close(dfd)
    return {}


def stack_recover_data(conf, sid, name):
    """Puts removed data back as the data of a stopped app; what it has now is moved aside."""
    if not REMOVED.fullmatch(name):
        raise Refused("Ukendt mappe")

    def work(record):
        place = stack_verify_folders(conf, record)
        if any(c["running"] for c in stack_containers(sid)):
            raise Refused("Stop appen først")
        try:
            os.close(open_dir(place["path"], STACK_REMOVED_DIR, name))
            for path in record["paths"]:
                inner = path[len(os.path.join(place["path"], sid)) + 1:].split("/")
                try:
                    os.close(open_dir(place["path"], STACK_REMOVED_DIR, name, *inner))
                except FileNotFoundError:
                    pass
        except FileNotFoundError:
            raise Refused("Ukendt mappe") from None
        moved = f"{sid}-{stamp()}"
        while os.path.lexists(os.path.join(place["path"], STACK_REMOVED_DIR, moved)):
            time.sleep(1)
            moved = f"{sid}-{stamp()}"
        os.rename(os.path.join(place["path"], sid), os.path.join(place["path"], STACK_REMOVED_DIR, moved))
        os.rename(os.path.join(place["path"], STACK_REMOVED_DIR, name), os.path.join(place["path"], sid))
        os.chmod(os.path.join(place["path"], sid), 0o700)
        stack_make_folders(record)
        return {"restored": name, "moved": moved}

    return stack_locked_run(conf, sid, work)


def stack_command(conf, args):
    n = len(args)
    verb = args[1] if n > 1 else ""
    if n == 2 and verb == "list":
        return {"stacks": stack_list(conf)}
    if n == 2 and verb == "apps":
        return stack_apps(conf)
    if n == 2 and verb == "wake":
        return stack_wake(conf)
    if n == 2 and verb == "removed":
        return {"removed": stack_removed(conf)}
    if n == 2 and verb == "check":
        return stack_describe(conf, read_stdin())
    if n == 2 and verb == "install":
        spec = stack_input(read_stdin())
        place = place_of(conf, spec["place"])
        source, meta = stack_source(conf, spec)
        spec.setdefault("id", spec.get("store_id"))
        sid = spec["id"]
        items = need_containers()
        stack_id_free(conf, sid, items)
        plan, _ = stack_prepare(conf, spec, source, meta, place)
        stack_refuse(plan, spec.get("accept"))
        stack_check_ports(conf, items, sid, plan)
        stack_shared_free(sid, plan["mounts"])
        stack_record(conf, spec, plan, source, meta, place, spec.get("env"))  # the name is checked before the job is queued
        stack_room(place)
        return queue_job(conf, sid, "stack-install", spec)
    if n == 4 and verb == "purge":
        return stack_purge(conf, args[2], args[3])
    if n < 3 or not APP_ID.fullmatch(args[2]):
        raise Refused("Ukendt handling")
    sid = args[2]
    if n == 3 and verb == "get":
        return stack_get(conf, sid)
    if n == 3 and verb in ("start", "stop", "restart"):
        return stack_simple(conf, verb, sid)
    if n == 3 and verb == "remove":
        return stack_remove(conf, sid)
    if n == 3 and verb == "backups":
        return {"backups": stack_backups(stack_need(sid))}
    if n == 3 and verb == "backup":
        stack_need(sid)
        return queue_job(conf, sid, "stack-backup")
    if n == 4 and verb == "restore":
        if not BACKUP.fullmatch(args[3]) or not any(b["file"] == args[3] for b in stack_backups(stack_need(sid))):
            raise Refused("Sikkerhedskopien findes ikke")
        return queue_job(conf, sid, "stack-restore", file=args[3])
    if (n == 3 or n == 4 and args[3] == "--accept") and verb == "update":
        stack_need(sid)
        return queue_job(conf, sid, "stack-update", accept=n == 4)
    if n == 3 and verb == "edit":
        record = stack_need(sid)
        raw = read_stdin()
        spec, env, ports = stack_edit_request(record, raw)
        place = stack_verify_folders(conf, record)
        source, meta = (record["source"], stack_kept_meta(record)) if record["store_id"] else (spec["compose"], None)
        plan, _ = stack_prepare(conf, spec, source, meta, place, env=env, ports=ports)
        stack_refuse(plan, spec.get("accept"), record.get("accepted", []))
        stack_check_ports(conf, need_containers(), sid, plan, record)
        stack_shared_free(sid, plan["mounts"])
        return queue_job(conf, sid, "stack-edit", raw)
    if n in (3, 4) and verb == "log":
        record = stack_need(sid)
        service = args[3] if n == 4 else None
        if service is not None and service not in record["services"]:
            raise Refused("Loggen findes ikke")
        _, out = stack_compose(sid, "logs", "--tail", str(LOG_LINES), "--no-color", *([service] if service else []), timeout=60)
        return {"log": out[-LOG_BYTES:]}
    if n == 4 and verb == "recover":
        return stack_recover_data(conf, sid, args[3])
    raise Refused("Ukendt handling")


HANDLERS["stack"] = stack_command
WORK.update({"stack-install": stack_work_install, "stack-edit": stack_work_edit, "stack-update": stack_work_update,
             "stack-backup": stack_work_backup, "stack-restore": stack_work_restore})
RECOVER.update({what: stack_recover for what in
                ("stack-install", "stack-edit", "stack-update", "stack-backup", "stack-restore")})
AT_BOOT.append(stack_at_boot)
DRIVE_BACK.append(stack_wake)


# ---- rootsrc/64_disks.py
# Disks: list them, take one into use as a place, let it go again, and format one.
# Fail closed: whenever it cannot be told what a disk is used for, nothing is written to it.
DISK_UNITS = "/etc/systemd/system"
DISK_BACK_UNIT = "kiosk-warden-drive"
DISK_BLOCK = "/sys/class/block"
DISK_MOUNTINFO = "/proc/self/mountinfo"
DISK_SAMBA = "/etc/samba"
DISK_LIBVIRT = "/etc/libvirt/qemu"
DISK_MARK = "# Made by Kiosk Warden (disks page). drive="
DISK_KNAME = re.compile(r"sd[a-z]{1,3}|nvme[0-9]{1,3}n[0-9]{1,3}|mmcblk[0-9]{1,3}|vd[a-z]{1,3}|xvd[a-z]{1,3}|hd[a-z]")
DISK_BYID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+=@#-]{0,127}")
DISK_BYID_ORDER = ("ata-", "nvme-", "usb-", "scsi-S", "mmc-", "virtio-", "scsi-", "wwn-")
DISK_UUID = re.compile(r"[A-Fa-f0-9][A-Fa-f0-9-]{3,63}")
DISK_FS = {"ext4": "ext4", "xfs": "xfs", "btrfs": "btrfs", "ntfs": "ntfs3", "exfat": "exfat"}
# Windows' own file systems have no owners: everything belongs to root, others may only read.
# root owns everything on these; the group kw-share may write, so shared folders and the files page work there too.
DISK_FS_OPTIONS = {"ntfs3": ",uid=0,gid={gid},dmask=002,fmask=113,windows_names",
                   "exfat": ",uid=0,gid={gid},dmask=002,fmask=113"}
DISK_SYSTEM_DIRS = ("/boot", "/usr", "/var", "/etc", "/home", "/opt")
DISK_AUTOMOUNTS = ("/media", "/run/media")  # where a desktop session mounts a stick by itself
# Partition types that belong to a computer's start-up, never to data: EFI, BIOS boot, Microsoft reserved and recovery.
DISK_BOOT_TYPES = ("c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "21686148-6449-6e6f-744e-656564454649",
                   "e3c9e316-0b5c-4db8-817d-f92df00215ae", "de94bba4-06d1-4d40-a16a-bfd50179d6ac", "0xef", "0x27")
# Programs that only look at a disk for a moment (the list page itself asks smartctl).
DISK_LOOKERS = ("smartctl", "smartd", "udevadm", "(udev-worker)", "systemd-udevd", "udisksd", "lsblk", "blkid", "wipefs")
DISK_LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
DISK_MIN_BYTES = 1_000_000_000
DISK_MIB = 1024 * 1024
DISK_WAIT = 30  # seconds for a new partition to show up
DISK_SIZE_SECONDS = 8  # for counting what takes up the space, all places together
DISK_VM_SYSTEM = "/srv/kiosk-vm"  # VM_SYSTEM of the vms module: the system disk's machines
DISK_HEALTH_SECONDS = 40  # for asking all disks how they are; the page waits for the answer
DISK_MKFS_SECONDS = 3600

DISK_R_SYSTEM = "Systemdisken: maskinen kører fra den"
DISK_R_RESERVE = "Rummer reservens data"
DISK_R_SWAP = "Bruges til swap"
DISK_R_FSTAB = "Står i maskinens opstartsfiler (fstab eller systemd) og bruges af den"
DISK_R_MOUNTED = "Er monteret. Afmontér eller frigiv den først."
DISK_R_DRIVE = "Er taget i brug som drev. Frigiv det først."
DISK_R_ADOPTED = "Er allerede taget i brug"
DISK_R_LVM = "Bruges af LVM"
DISK_R_RAID = "Er en del af et RAID"
DISK_R_ZFS = "Er en del af en ZFS-pulje"
DISK_R_LUKS = "Er krypteret"
DISK_R_LAYER = "Bruges af et andet lag (LVM, RAID eller kryptering)"
DISK_R_OPEN = "Er åben i et program"
DISK_R_VM = "Bruges af en virtuel maskine"
DISK_R_RO = "Er skrivebeskyttet"
DISK_R_SERIAL = "Har intet entydigt serienummer, så den kan ikke formateres sikkert herfra"
DISK_R_SMALL = "Er for lille (under 1 GB)"
DISK_R_JOB = "Disken formateres lige nu"
DISK_R_NOFS = "Der er intet filsystem. Formatér disken for at bruge den."
DISK_R_FSTYPE = "Filsystemet kan ikke bruges her. Kopiér filerne væk, og formatér disken."
DISK_R_DOUBLE = "Flere dele har samme UUID (klonet disk eller filsystem over flere diske)"
DISK_R_BOOTPART = "Er en opstartspartition"
DISK_R_NOROOT = "Systemdisken kunne ikke findes, så der røres ikke ved nogen diske"


def disk_dev(path):
    return os.path.join(DEV_ROOT, path.lstrip("/"))


def disk_flag(value):
    return value in (True, 1, "1")


def disk_json(args, timeout, what):
    code, out = run(args, timeout=timeout, merge=False)
    if code == 127:
        raise Refused(f"Programmet {args[0]} mangler på maskinen")
    try:
        data = json.loads(out) if not code else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise Refused(what)
    return data


# ---------------------------------------------------------------- reading the machine

def disk_node(raw, parent=None):
    kname = str(raw.get("kname") or raw.get("name") or "")
    try:
        size = int(raw.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return {"kname": kname, "parent": parent, "type": str(raw.get("type") or ""), "size": size,
            "model": str(raw.get("model") or "").strip(), "serial": str(raw.get("serial") or "").strip(),
            "tran": str(raw.get("tran") or ""), "rm": disk_flag(raw.get("rm")) or disk_flag(raw.get("hotplug")),
            "ro": disk_flag(raw.get("ro")), "fstype": str(raw.get("fstype") or ""), "label": str(raw.get("label") or ""),
            "uuid": str(raw.get("uuid") or ""), "partuuid": str(raw.get("partuuid") or ""),
            "partlabel": str(raw.get("partlabel") or ""), "parttype": str(raw.get("parttype") or "").lower(),
            "majmin": str(raw.get("maj:min") or ""),
            "mounts": {m for m in raw.get("mountpoints") or [] if isinstance(m, str) and m}}


def disk_tree(raw, parent=None, depth=0):
    """The node and everything built on top of it, as a flat list."""
    node = disk_node(raw, parent)
    nodes = [node]
    for child in raw.get("children") or []:
        if isinstance(child, dict) and depth < 8:
            nodes += disk_tree(child, node["kname"], depth + 1)
    return nodes


def disk_lsblk():
    data = disk_json(["lsblk", "--json", "-b", "-o", "NAME,KNAME,TYPE,SIZE,MODEL,SERIAL,TRAN,RM,RO,HOTPLUG,FSTYPE,LABEL,UUID,"
                      "PARTTYPE,PARTLABEL,PARTUUID,MOUNTPOINTS,MAJ:MIN"], 30, "Drevene kunne ikke læses")
    disks = {}
    for raw in data.get("blockdevices") or []:
        if not isinstance(raw, dict) or raw.get("type") != "disk":
            continue
        nodes = disk_tree(raw)
        if DISK_KNAME.fullmatch(nodes[0]["kname"]) and nodes[0]["size"] > 0:
            disks[nodes[0]["kname"]] = nodes
    return disks


def disk_findmnt():
    data = disk_json(["findmnt", "--json", "--list", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,MAJ:MIN,UUID"], 30,
                     "Monteringerne kunne ikke læses")
    rows = []
    for row in data.get("filesystems") or []:
        if isinstance(row, dict) and isinstance(row.get("target"), str):
            rows.append({"target": row["target"], "source": str(row.get("source") or "").split("[")[0],
                         "uuid": str(row.get("uuid") or ""), "majmin": str(row.get("maj:min") or "")})
    return rows


def disk_lines(path):
    """The fields of each line that is not a comment; [] when the file is not there, a refusal when it cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(1_000_000)
    except FileNotFoundError:
        return []
    except OSError:
        raise Refused(f"{path} kunne ikke læses") from None
    rows = (line.split() for line in text.splitlines())
    return [[re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), f) for f in r] for r in rows if r and r[0][:1] != "#"]


def disk_kname_of(path):
    """The kernel name behind /dev/..., following the links udev makes; "" when there is no such device."""
    if not path.startswith("/dev/") or "\0" in path:
        return ""
    real = os.path.realpath(disk_dev(path))
    return os.path.basename(real) if os.path.exists(real) else ""


def disk_byid():
    """{kname: [by-id names, best first]}"""
    folder = disk_dev("/dev/disk/by-id")
    found = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return {}
    for name in names:
        if DISK_BYID.fullmatch(name) and not re.search(r"-part[0-9]+$", name):
            found.setdefault(os.path.basename(os.path.realpath(os.path.join(folder, name))), []).append(name)
    rank = lambda n: (n.startswith(("nvme-eui.", "nvme-nvme.")),
                      next((i for i, p in enumerate(DISK_BYID_ORDER) if n.startswith(p)), len(DISK_BYID_ORDER)), len(n), n)
    return {k: sorted(v, key=rank) for k, v in found.items()}


def disk_unit_name(name):
    return "srv-drev-" + name.replace("-", "\\x2d") + ".mount"


def disk_units():
    """(ours: {drive: uuid}, others: [(What, Where)]) from the unit files."""
    ours_, others = {}, []
    try:
        names = os.listdir(DISK_UNITS)
    except FileNotFoundError:
        return {}, []
    except OSError:
        raise Refused("Systemd-enhederne kunne ikke læses") from None
    for file in names:
        if not file.endswith((".mount", ".swap")):
            continue
        text = read_text(os.path.join(DISK_UNITS, file))
        values = dict(re.findall(r"^\s*(What|Where)\s*=\s*(.*?)\s*$", text, re.M))
        first = text.split("\n", 1)[0]
        name = first[len(DISK_MARK):] if first.startswith(DISK_MARK) else ""
        if APP_ID.fullmatch(name) and file == disk_unit_name(name) \
                and values.get("What", "").startswith("/dev/disk/by-uuid/"):
            ours_[name] = values["What"].rsplit("/", 1)[1]
        elif values.get("What"):
            others.append((values["What"], values.get("Where", "")))
    return ours_, others


def disk_vm_devices():
    """Kernel names that a virtual machine's description points at, also while it is shut down."""
    found = set()
    for path in glob.glob(os.path.join(DISK_LIBVIRT, "*.xml")):
        for device in re.findall(r"/dev/[^\s'\"<>]+", read_text(path)):
            found.add(disk_kname_of(device))
    return found - {""}


def disk_open_devices():
    """Kernel names of devices another process has open (a virtual machine on a raw disk, a running copy)."""
    found, proc = set(), disk_dev("/proc")
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit() and int(p) != os.getpid()]
    except OSError:
        raise Refused("Det kan ikke ses, om disken er i brug") from None
    for pid in pids:
        if read_text(os.path.join(proc, pid, "comm")).strip() in DISK_LOOKERS:
            continue
        folder = os.path.join(proc, pid, "fd")
        try:
            handles = os.listdir(folder)
        except OSError:  # the process is gone
            continue
        for handle in handles:
            with contextlib.suppress(OSError):
                target = os.readlink(os.path.join(folder, handle))
                if target.startswith("/dev/"):
                    found.add(os.path.basename(target))
    return found


def disk_reference(value, nodes):
    """Kernel names that an fstab or unit source means: UUID=, LABEL=, PARTUUID=, PARTLABEL=, ID= or /dev/..."""
    value = value.strip()
    key, eq, rest = value.partition("=")
    if eq and key in ("UUID", "LABEL", "PARTUUID", "PARTLABEL"):
        rest, field = rest.strip("\"'"), key.lower()
        return {n["kname"] for n in nodes if rest and n[field].lower() == rest.lower()}
    if eq and key == "ID":
        value = "/dev/disk/by-id/" + rest.strip("\"'")
    for prefix, field in (("/dev/disk/by-uuid/", "uuid"), ("/dev/disk/by-label/", "label"),
                          ("/dev/disk/by-partuuid/", "partuuid"), ("/dev/disk/by-partlabel/", "partlabel")):
        if value.startswith(prefix):
            rest = value[len(prefix):]
            return {n["kname"] for n in nodes if rest and n[field].lower() == rest.lower()}
    return {disk_kname_of(value)} - {""}


def disk_snapshot(conf):
    disks = disk_lsblk()
    nodes = [n for tree in disks.values() for n in tree]
    mounts = disk_findmnt()
    for row in mounts:
        real = disk_kname_of(row["source"])
        for n in nodes:
            if n["majmin"] and n["majmin"] == row["majmin"] or real and n["kname"] == real \
                    or row["uuid"] and n["uuid"] == row["uuid"]:
                n["mounts"].add(row["target"])
    swaps = set()
    for row in disk_lines(disk_dev("/proc/swaps")):
        swaps.add(disk_kname_of(row[0]))
    boot = []  # (kernel names, mount point) that start-up files tie to a disk, mounted or not
    for row in disk_lines(disk_dev("/etc/fstab")):
        if len(row) > 1:
            boot.append((disk_reference(row[0], nodes), row[1]))
    ours_, others = disk_units()
    boot += [(disk_reference(what, nodes), where) for what, where in others]
    for n in nodes:
        n["holders"] = bool(glob.glob(disk_dev(f"/sys/class/block/{glob.escape(n['kname'])}/holders/*")))
    uuids = collections.Counter(n["uuid"].lower() for n in {n["kname"]: n for n in nodes}.values() if n["uuid"])
    return {"disks": disks, "nodes": nodes, "mounts": mounts, "swaps": swaps - {""}, "boot": boot, "units": ours_,
            "byid": disk_byid(), "vm": disk_vm_devices(), "uuids": uuids,
            "serials": collections.Counter(t[0]["serial"] for t in disks.values())}


def disk_containing(snap, path):
    """The mount point that holds the folder."""
    real = os.path.realpath(path)
    found = [r["target"] for r in snap["mounts"] if path_inside(real, r["target"])]
    return max(found, key=len) if found else "/"


def disk_roles(conf, snap):
    """{disk kname: DISK_R_SYSTEM or DISK_R_RESERVE} for the disks that are never touched."""
    system_mounts = {disk_containing(snap, p) for p in (DATA, STATE, APPS, CONFIG)} | {"/"}
    reserve_mounts = {disk_containing(snap, p) for p in (RESERVE_ROOT, ZIGBEE_ROOT)}
    for entry in (conf.get("reserve") or {}).values():
        reserve_mounts |= {disk_containing(snap, entry[k]) for k in ("path", "copy_file") if isinstance(entry.get(k), str)}
    reserve_mounts.discard("/")
    in_reserve = lambda m: m in reserve_mounts or path_inside(m, RESERVE_ROOT) or path_inside(m, ZIGBEE_ROOT)
    in_system = lambda m: m in system_mounts or any(path_inside(m, d) for d in DISK_SYSTEM_DIRS)
    roles = {}
    for kname, tree in snap["disks"].items():
        names = {n["kname"] for n in tree}
        where = {m for n in tree for m in n["mounts"]} | {target for knames, target in snap["boot"] if knames & names}
        if any(in_reserve(m) for m in where):
            roles[kname] = DISK_R_RESERVE
        if any(in_system(m) and not in_reserve(m) for m in where):
            roles[kname] = DISK_R_SYSTEM
    return roles


def disk_rootless(snap):
    """True when no disk can be seen to hold "/". Then nothing is known well enough to write anywhere."""
    return not any("/" in n["mounts"] for n in snap["nodes"])


def disk_member(fstype):
    """Why a signature means the data belongs to something bigger, or None."""
    kind = fstype.lower()
    if kind.startswith("lvm"):
        return DISK_R_LVM
    if kind.startswith("zfs"):
        return DISK_R_ZFS
    if kind.startswith("crypto"):
        return DISK_R_LUKS
    if "raid" in kind:
        return DISK_R_RAID
    if kind.endswith("_member") or kind in ("bcache", "drbd", "ceph_bluestore"):
        return DISK_R_LAYER
    return None


def disk_layered(node):
    return disk_member(node["fstype"]) or (DISK_R_LAYER if node["type"] not in ("disk", "part") or node["holders"] else None)


def disk_used(snap, node):
    """The reasons every write and every mount respect, or None."""
    why = disk_layered(node)
    if why:
        return why
    if node["kname"] in snap["swaps"] or node["fstype"] == "swap" or "[SWAP]" in node["mounts"]:
        return DISK_R_SWAP
    if node["kname"] in snap["vm"]:
        return DISK_R_VM
    return None


def disk_drive_of(snap, node):
    """The drive (our unit) that means this file system, or ""."""
    return next((name for name, uuid_ in sorted(snap["units"].items())
                 if node["uuid"] and uuid_.lower() == node["uuid"].lower()), "")


def disk_place_ids(conf):
    return {p["id"] for p in conf["places"]} | {p["id"] for p in conf["bad_places"] if p["id"]}


def disk_adopt_reason(conf, snap, roles, disk, node, busy=()):
    """Why this part cannot be taken into use, or None."""
    top = snap["disks"][disk][0]
    if disk_rootless(snap):
        return DISK_R_NOROOT
    if disk in roles:
        return roles[disk]
    if disk in busy:
        return DISK_R_JOB
    if top["ro"] or node["ro"]:
        return DISK_R_RO
    why = disk_used(snap, node)
    if why:
        return why
    drive = disk_drive_of(snap, node)
    mine = os.path.join(DRIVES, drive) if drive else None
    if drive and drive in disk_place_ids(conf):
        return DISK_R_ADOPTED
    if any(node["kname"] in knames for knames, _ in snap["boot"]):
        return DISK_R_FSTAB
    if any(m != mine and not any(path_inside(m, a) for a in DISK_AUTOMOUNTS) for m in node["mounts"]):
        return DISK_R_MOUNTED
    if node["parttype"] in DISK_BOOT_TYPES:
        return DISK_R_BOOTPART
    if not node["fstype"]:
        return DISK_R_NOFS
    if node["fstype"] not in DISK_FS or not DISK_UUID.fullmatch(node["uuid"]):
        return DISK_R_FSTYPE
    if snap["uuids"][node["uuid"].lower()] > 1:
        return DISK_R_DOUBLE
    return None


def disk_format_reason(conf, snap, roles, disk, busy=()):
    """Why the whole disk cannot be formatted, or None."""
    tree = snap["disks"][disk]
    top = tree[0]
    if disk_rootless(snap):
        return DISK_R_NOROOT
    if disk in roles:
        return roles[disk]
    if disk in busy:
        return DISK_R_JOB
    if any(n["ro"] for n in tree):
        return DISK_R_RO
    for node in tree:
        why = disk_used(snap, node)
        if why:
            return why
        if disk_drive_of(snap, node):
            return DISK_R_DRIVE
        if node["mounts"]:
            return DISK_R_MOUNTED
        if any(node["kname"] in knames for knames, _ in snap["boot"]):
            return DISK_R_FSTAB
        if node["uuid"] and snap["uuids"][node["uuid"].lower()] > 1 and node["fstype"] == "btrfs":
            return DISK_R_DOUBLE
    if top["size"] < DISK_MIN_BYTES:
        return DISK_R_SMALL
    serial = top["serial"]
    if len(serial) < 4 or len(set(serial)) < 2 or snap["serials"][serial] > 1 or not snap["byid"].get(disk):
        return DISK_R_SERIAL
    return None


def disk_jobs():
    """The format jobs that are waiting or running."""
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    return [j for j in jobs if j.get("what") == "disk-format" and j.get("state") in ("queued", "running")]


def disk_settle_jobs(conf):
    """A format that died (power cut, kill) is cleaned up before its disk or name is looked at again."""
    for job in disk_jobs():
        if JOB_APP.fullmatch(str(job.get("app") or "")):
            settle_app(conf, job["app"], False)


def disk_busy():
    return {j["kname"]: j["id"] for j in disk_jobs() if j.get("kname")}


# ---------------------------------------------------------------- listing

def disk_no_health(note):
    return {"state": "unknown", "temperature": None, "hours": None, "notes": [note]}


def disk_health(kname):
    """{"state": ok|warn|fail|sleeping|unknown, "temperature", "hours", "notes": [...]} from smartctl."""
    result = {"state": "unknown", "temperature": None, "hours": None, "notes": []}
    base = ["smartctl", "--json=c", "-i", "-H", "-A", "-n", "standby"]
    data = {}
    for extra in ([], ["-d", "sat"]):  # many USB boxes only answer when told what is inside
        code, out = run([*base, *extra, "/dev/" + kname], timeout=15, merge=False)
        if code == 127:
            result["notes"].append("smartmontools er ikke installeret")
            return result
        if code == 124:
            result["notes"].append("Disken svarede ikke i tide")
            return result
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        if "smart_status" in data or "STANDBY" in out or not kname.startswith("sd"):
            break
    table = lambda v: v if isinstance(v, dict) else {}
    count = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else None
    messages = table(data.get("smartctl")).get("messages")
    if any("STANDBY" in str(table(m).get("string")) for m in (messages if isinstance(messages, list) else [])):
        result["state"] = "sleeping"
        return result
    passed = table(data.get("smart_status")).get("passed")
    result["temperature"] = count(table(data.get("temperature")).get("current"))
    result["hours"] = count(table(data.get("power_on_time")).get("hours"))
    notes = []
    rows = table(data.get("ata_smart_attributes")).get("table")
    for row in rows if isinstance(rows, list) else []:
        number_, raw = table(row).get("id"), count(table(table(row).get("raw")).get("value"))
        if number_ in (5, 197, 198) and raw:
            notes.append("Disken har dårlige sektorer")
    nvme = table(data.get("nvme_smart_health_information_log"))
    low, limit = count(nvme.get("available_spare")), count(nvme.get("available_spare_threshold"))
    if count(nvme.get("media_errors")):
        notes.append("Disken har haft læsefejl")
    if (count(nvme.get("percentage_used")) or 0) >= 90 or low is not None and limit is not None and low < limit:
        notes.append("Disken er næsten slidt op")
    if count(nvme.get("critical_warning")):
        notes.append("Disken melder en kritisk advarsel")
    status = count(table(data.get("smartctl")).get("exit_status")) or 0
    if passed is True and status & 0x10:
        notes.append("Disken er tæt på sin fejlgrænse")
    if (result["temperature"] or 0) >= 60:
        notes.append("Disken er meget varm")
    if passed is False or status & 0x08:
        result["state"] = "fail"
        notes.insert(0, "Disken melder selv fejl. Tag en kopi af dine filer nu.")
    elif passed is True:
        result["state"] = "warn" if notes else "ok"
    else:
        notes.append("Disken oplyser ikke sit helbred")
    result["notes"] = list(dict.fromkeys(notes))
    return result


# ---- the health tool: smartmontools is fetched in its own job after a click that takes a drive into use or formats one

def disk_smart_missing():
    return not shutil.which("smartctl", path=ENV["PATH"])


def disk_smart_wanted(conf):
    """Never holds up or fails what the user asked for. Without the tool the page shows the health as unknown."""
    if disk_smart_missing() and shutil.which("apt-get", path=ENV["PATH"]):
        with contextlib.suppress(Refused, OSError):
            queue_job(conf, "disk-smart", "disk-smart")


def work_disk_smart(conf, job, spec):
    if not disk_smart_missing():
        return
    job.step("Henter helbredstjek til diskene")
    apt = ["env", "DEBIAN_FRONTEND=noninteractive", "NEEDRESTART_SUSPEND=1", "apt-get", "-o", "DPkg::Lock::Timeout=300"]
    install = ["install", "--no-install-recommends", "--no-remove", "smartmontools"]
    code, out = run([*apt, "-s", *install], timeout=600, log=job.log)
    if code:  # a new machine may not have the package lists yet
        run([*apt, "update"], timeout=900, log=job.log)
        code, out = run([*apt, "-s", *install], timeout=600, log=job.log)
    if not code and any(line.startswith("Remv ") for line in out.splitlines()):
        raise Refused("Helbredstjekket blev ikke hentet, fordi det ville fjerne andre programmer.")
    if not code:
        code, out = run([*apt, "-y", *install], timeout=1800, log=job.log)
    if code or disk_smart_missing():
        raise Refused(f"Helbredstjekket kunne ikke hentes: {last_line(out, 'apt-get fejlede')}")
    # Only the program smartctl is used. The package's own watcher would wake sleeping disks.
    run(["systemctl", "disable", "--now", "smartmontools.service"], timeout=60)


def disk_recover_smart(conf, job):
    job["error"] = "Hentningen af helbredstjekket blev afbrudt. Det hentes igen, næste gang et drev tages i brug."
    save_job(job)


def disk_measure(root, deadline):
    """({kind: bytes}, complete) for what is in a place. Never follows links or leaves the file system."""
    special = {"filer": "files", "delt": "files", "lost+found": "other", **PLACE_OWN, **dict.fromkeys(app_ids(), "apps")}
    sizes, seen = {}, set()
    try:
        device = os.lstat(root).st_dev
        with os.scandir(root) as entries:
            tops = list(entries)
    except OSError:
        return {}, False
    complete = True
    for top in tops:
        todo = [top.path]
        try:
            folder = top.is_dir(follow_symlinks=False)
        except OSError:
            continue
        kind = special.get(top.name, "folders")
        while todo:
            if time.monotonic() > deadline:
                return sizes, False
            path = todo.pop()
            try:
                info = os.lstat(path)
                if info.st_dev != device:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    with os.scandir(path) as entries:
                        todo += [e.path for e in entries]
            except OSError:
                complete = False
                continue
            if info.st_nlink > 1 and not stat.S_ISDIR(info.st_mode):
                if info.st_ino in seen:
                    continue
                seen.add(info.st_ino)
            sizes[kind] = sizes.get(kind, 0) + info.st_blocks * 512
    return sizes, complete


def disk_measure_beside(folder, place, deadline):
    """(bytes, complete) of a folder outside a place that still counts as part of it. 0 when it is on another file system."""
    try:
        if os.lstat(folder).st_dev != os.stat(place).st_dev:
            return 0, True
    except OSError:
        return 0, True
    sizes, complete = disk_measure(folder, deadline)
    return sum(sizes.values()), complete


def disk_place_rows(conf, units):
    deadline = time.monotonic() + DISK_SIZE_SECONDS
    rows = []
    for place in conf["places"]:
        path = place["path"]
        drive = path[len(DRIVES) + 1:] if path_inside(path, DRIVES) and path != DRIVES else ""
        row = {**place, "kind": "system" if place["id"] == "system" else "drive" if drive in units else "folder",
               "drive": drive if drive in units else "", "total": None, "free": None, "parts": [], "partial": False}
        probe = path
        while probe != "/" and not os.path.isdir(probe):
            probe = os.path.dirname(probe)
        try:
            usage = shutil.disk_usage(probe)
        except OSError:
            rows.append(row)
            continue
        sizes, complete = disk_measure(path, deadline) if probe == path else ({}, True)
        if place["id"] == "system":  # the system disk's machines have their own folder beside the place
            machines, all_of_it = disk_measure_beside(DISK_VM_SYSTEM, probe, deadline)
            if machines:
                sizes["vms"] = sizes.get("vms", 0) + machines
            complete = complete and all_of_it
        sizes["other"] = sizes.get("other", 0) + max(0, usage.used - sum(sizes.values()))
        row.update(total=usage.total, free=usage.free, partial=not complete,
                   parts=[{"what": k, "bytes": v} for k, v in sorted(sizes.items()) if v] + [{"what": "free", "bytes": usage.free}])
        rows.append(row)
    return rows


def disk_list(conf):
    snap = disk_snapshot(conf)
    roles, busy = disk_roles(conf, snap), disk_busy()
    disks = []
    asked_until = time.monotonic() + DISK_HEALTH_SECONDS
    for kname, tree in sorted(snap["disks"].items()):
        top = tree[0]
        inside = list({n["kname"]: n for n in tree[1:]}.values()) or ([top] if top["fstype"] else [])
        parts = []
        for node in inside:
            why = disk_adopt_reason(conf, snap, roles, kname, node, busy)
            drive = disk_drive_of(snap, node)
            holds = [p["id"] for p in conf["places"] if disk_containing(snap, p["path"]) in node["mounts"]]
            parts.append({"kname": node["kname"], "size": node["size"], "fstype": clean(node["fstype"], 40),
                          "label": clean(node["label"], 80), "uuid": clean(node["uuid"], 80),
                          "mounts": sorted(clean(m) for m in node["mounts"]), "drive": drive, "places": holds,
                          "adoptable": why is None, "adopt_reason": why or ""})
        refused = disk_format_reason(conf, snap, roles, kname, busy)
        if kname in busy:
            health = disk_no_health(DISK_R_JOB)
        elif time.monotonic() > asked_until:
            health = disk_no_health("Disken svarede ikke i tide")
        else:
            health = disk_health(kname)
        disks.append({"id": (snap["byid"].get(kname) or [""])[0], "kname": kname, "model": clean(top["model"], 80),
                      "serial": clean(top["serial"], 128), "size": top["size"], "transport": clean(top["tran"], 20),
                      "removable": top["rm"] or top["tran"] == "usb",
                      "health": health,
                      "protected": kname in roles, "reason": roles.get(kname, ""),
                      "formattable": refused is None, "format_reason": refused or "", "job": busy.get(kname, ""),
                      "parts": parts})
    drives = []
    for name, uuid_ in sorted(snap["units"].items()):
        drives.append({"name": name, "uuid": uuid_,
                       "connected": any(n["uuid"].lower() == uuid_.lower() for n in snap["nodes"]),
                       "mounted": os.path.ismount(os.path.join(DRIVES, name)),
                       "place": name in disk_place_ids(conf)})
    return {"disks": disks, "drives": drives, "places": disk_place_rows(conf, snap["units"]), "bad_places": conf["bad_places"]}


# ---------------------------------------------------------------- taking a drive into use and letting it go

def disk_raw_config(conf):
    """machine.json as it is, only when it can be rewritten without losing anything."""
    raw = trusted_json(CONFIG)
    if conf["broken"] or not raw and os.path.lexists(CONFIG) and read_text(CONFIG).strip() != "{}":
        raise Refused("machine.json kan ikke læses. Ret filen, og prøv igen.")
    if raw.get("places") is not None and not isinstance(raw.get("places"), list):
        raise Refused("places i machine.json skal være en liste. Ret filen, og prøv igen.")
    return raw


def disk_save_config(raw):
    text = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
    disk_save(CONFIG, text, "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")


def disk_save(path, text, failed):
    """atomic_write for a file everybody may read; a full disk leaves the old file and no leftovers."""
    old = os.umask(0o022)
    try:
        os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
        mode = stat.S_IMODE(os.stat(path).st_mode) if os.path.exists(path) else 0o644
        atomic_write(path, text, mode)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.{os.getpid()}.tmp"))
        raise Refused(failed) from None
    finally:
        os.umask(old)


def disk_name(value):
    if not isinstance(value, str) or not APP_ID.fullmatch(value) or value == "system":
        raise Refused("Navnet skal være 2-31 små bogstaver (a-z), tal eller bindestreg")
    return value


def disk_new_name(conf, snap, name, uuid_=""):
    """Refuses a name that is taken, before anything is changed."""
    disk_name(name)
    raw = disk_raw_config(conf)
    mountpoint = os.path.join(DRIVES, name)
    if name in disk_place_ids(conf) or any(isinstance(r, dict) and r.get("path") == mountpoint for r in raw.get("places") or []):
        raise Refused("Der er allerede et sted med det navn")
    if len(raw.get("places") or []) >= MAX_PLACES:
        raise Refused("Der er for mange steder i machine.json")
    unit = os.path.join(DISK_UNITS, disk_unit_name(name))
    if os.path.lexists(unit) and snap["units"].get(name, "").lower() != (uuid_.lower() or None):
        raise Refused("Navnet bruges af et andet drev")
    if os.path.islink(mountpoint) or os.path.lexists(mountpoint) and not os.path.isdir(mountpoint):
        raise Refused(f"{mountpoint} findes allerede og er ikke en mappe")
    if os.path.ismount(mountpoint) and not (uuid_ and snap["units"].get(name, "").lower() == uuid_.lower()):
        raise Refused(f"Der er allerede monteret noget på {mountpoint}. Vælg et andet navn.")
    if os.path.isdir(mountpoint) and not os.path.ismount(mountpoint) and os.listdir(mountpoint):
        raise Refused(f"Der ligger allerede filer i {mountpoint}. Flyt dem, eller vælg et andet navn.")


def disk_mountpoint(name):
    mountpoint = os.path.join(DRIVES, name)
    for folder in (DRIVES, mountpoint):
        try:
            os.mkdir(folder)
            os.chmod(folder, 0o755)  # the helper runs with a tight umask
        except FileExistsError:
            pass
        except OSError:
            raise Refused(f"Mappen {folder} kunne ikke oprettes (er systemdisken fuld?)") from None
        if os.path.islink(folder) or not os.path.isdir(folder):
            raise Refused(f"{folder} er ikke en mappe")
    if not root_only_path(mountpoint):
        raise Refused("Mappen eller en mappe over den kan ændres af andre end root")
    return mountpoint


def disk_device_unit(uuid_):
    return "dev-disk-by\\x2duuid-" + uuid_.replace("-", "\\x2d") + ".device"


def disk_gone_unit(name):
    return f"{DISK_BACK_UNIT}-gone-{name}.service"


def disk_unit_text(name, uuid_, fstype):
    """Nothing waits for it at start-up: it is mounted when the disk shows up (also when plugged in later)."""
    device = disk_device_unit(uuid_)
    options = DISK_FS_OPTIONS.get(fstype, "")
    if options:
        options = options.format(gid=share_gid())
    return (f"{DISK_MARK}{name}\n"
            f"[Unit]\nDescription=Kiosk Warden drive {name}\nDefaultDependencies=no\nBindsTo={device}\n"
            f"After=local-fs-pre.target {device}\nWants={DISK_BACK_UNIT}@{name}.service\nWants={disk_gone_unit(name)}\n"
            f"Conflicts=umount.target\nBefore=umount.target docker.service libvirt-guests.service {DISK_BACK_UNIT}@{name}.service\n\n"
            f"[Mount]\nWhat=/dev/disk/by-uuid/{uuid_}\nWhere={os.path.join(DRIVES, name)}\nType={fstype}\n"
            f"Options=nofail,nosuid,nodev{options}\nTimeoutSec=30\n\n"
            f"[Install]\nWantedBy={device}\n")


def disk_back_text():
    """Runs each time a drive is mounted. At boot it waits for Docker and for the clean-up after a power cut."""
    return (f"{DISK_MARK}\n[Unit]\nDescription=Kiosk Warden: start what is on drive %i\n"
            "After=docker.service smbd.service kiosk-warden-machine-recover.service\n\n"
            f"[Service]\nType=oneshot\nExecStart={HELPER} disks back %i\n")


def disk_gone_text(name, uuid_):
    """Lives as long as the disk is plugged in. A drive that is taken out while something has a file open on it cannot be
    unmounted, and then it could not be mounted again when it comes back."""
    device = disk_device_unit(uuid_)
    return (f"{DISK_MARK}{name}\n[Unit]\nDescription=Kiosk Warden: let go of drive {name} when it is taken out\n"
            f"BindsTo={device}\nAfter={device}\n\n"
            f"[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/bin/true\nExecStop={HELPER} disks gone {name}\n"
            "TimeoutStopSec=150\n")


def disk_dead(mountpoint):
    """True when what is mounted there was a disk that is no longer in the machine."""
    source = ""
    for line in read_text(DISK_MOUNTINFO).splitlines():
        left, _, right = line.partition(" - ")
        row, tail = left.split(), right.split()
        if len(row) > 4 and row[4] == mountpoint and len(tail) > 1:
            source = tail[1]
    return source.startswith("/dev/") and not os.path.exists(os.path.join(DISK_BLOCK, os.path.basename(source)))


def disk_gone(conf, name):
    """The drive was taken out (also run at every shutdown, where the disk is still there and nothing happens)."""
    mountpoint, unit = os.path.join(DRIVES, disk_name(name)), disk_unit_name(name)
    uuid_ = disk_units()[0].get(name)
    if not uuid_ or not os.path.ismount(mountpoint) or not disk_dead(mountpoint):
        return {}
    run_hooks(DRIVE_GONE, conf, mountpoint, together=True)
    if disk_dead(mountpoint):
        run(["umount", "--lazy", "--", mountpoint], timeout=60)
    if os.path.exists(os.path.join("/dev/disk/by-uuid", uuid_)):  # it is back already: only a loose cable
        run(["systemctl", "start", "--no-block", unit], timeout=30)
    return {}


def disk_back(conf, name):
    """A drive is there (again): the apps and shared folders on it are started. One that fails does not stop the others."""
    mountpoint = os.path.join(DRIVES, disk_name(name))
    if not os.path.ismount(mountpoint):
        raise Refused("Drevet findes ikke")
    for hook in list(DRIVE_BACK):
        try:
            hook(conf, mountpoint)
        except Exception as exc:
            print(f"kiosk-warden: {type(exc).__name__}: {exc}", file=sys.stderr)
    return {}


def disk_systemctl(*args, timeout=60):
    code, out = run(["systemctl", *args], timeout=timeout)
    if code == 127:
        raise Refused("systemctl findes ikke på maskinen")
    if code:
        raise Refused(last_line(out, "systemd kunne ikke udføre det"))


def disk_drop_unit(name):
    """Removes our unit and the empty folder, as far as possible. A drive that will not let go keeps its unit, so it
    can still be seen and released."""
    unit, mountpoint = disk_unit_name(name), os.path.join(DRIVES, name)
    run(["systemctl", "stop", unit], timeout=90)
    if os.path.ismount(mountpoint):
        return
    run(["systemctl", "disable", unit], timeout=90)
    path = os.path.join(DISK_UNITS, unit)
    if read_text(path).startswith(DISK_MARK):
        with contextlib.suppress(OSError):
            os.unlink(path)
    gone = os.path.join(DISK_UNITS, disk_gone_unit(name))
    if read_text(gone).startswith(DISK_MARK):
        run(["systemctl", "stop", disk_gone_unit(name)], timeout=160)
        with contextlib.suppress(OSError):
            os.unlink(gone)
    back = os.path.join(DISK_UNITS, DISK_BACK_UNIT + "@.service")
    with contextlib.suppress(OSError, Refused):
        if not disk_units()[0] and read_text(back).startswith(DISK_MARK):  # that was the last drive
            os.unlink(back)
    run(["systemctl", "daemon-reload"], timeout=60)
    run(["chattr", "-i", "--", mountpoint], timeout=10)
    with contextlib.suppress(OSError):
        os.rmdir(mountpoint)


def disk_mounted_at(mountpoint, node):
    for row in disk_findmnt():
        if row["target"] == mountpoint:
            return row["uuid"].lower() == node["uuid"].lower() or disk_kname_of(row["source"]) == node["kname"] \
                or row["majmin"] == node["majmin"]
    return False


def disk_own_root(mountpoint, fstype):
    """A place belongs to root and only root changes its top folder. What is in it is left as it is."""
    if fstype in DISK_FS_OPTIONS and fstype != "ntfs3":
        return False
    fd = os.open(mountpoint, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if fstype == "ntfs3":  # the kernel shows the top folder of an NTFS drive as 0777 whatever dmask says; this is kept on the drive
            if info.st_mode & 0o002 or info.st_uid != ROOT_UID or info.st_gid != share_gid():
                os.fchown(fd, ROOT_UID, share_gid())
                os.fchmod(fd, 0o775)
            return False
        if info.st_uid in (0, ROOT_UID) and not info.st_mode & 0o022:
            return False
        os.fchown(fd, ROOT_UID, -1)
        os.fchmod(fd, stat.S_IMODE(info.st_mode) & 0o755 | 0o755)
        return True
    finally:
        os.close(fd)


def disk_take(conf, uuid_, name, title, min_free):
    """Mounts the file system with that UUID under DRIVES/name and makes it a place. The caller holds the disks lock.
    The place in machine.json is written last; until then every step is undone on failure and can be run again."""
    snap = disk_snapshot(conf)
    found = {n["kname"]: (d, n) for d, tree in snap["disks"].items() for n in tree if n["uuid"].lower() == uuid_.lower()}
    if not found:
        raise Refused("Disken er ikke længere sat i. Sæt den i, og prøv igen.")
    if len(found) > 1:
        raise Refused(DISK_R_DOUBLE)
    disk, node = next(iter(found.values()))
    why = disk_adopt_reason(conf, snap, disk_roles(conf, snap), disk, node, disk_busy_other())
    if why:
        raise Refused(why)
    half = disk_drive_of(snap, node)  # a unit without a place: an earlier try was cut off
    if half and half != name:
        disk_new_name(conf, snap, name)
        disk_drop_unit(half)
        snap = disk_snapshot(conf)
    disk_new_name(conf, snap, name, node["uuid"])
    fstype = DISK_FS[node["fstype"]]
    mountpoint = os.path.join(DRIVES, name)
    if fstype in DISK_FS_OPTIONS:
        share_gid()  # the group the drive is mounted for is made before anything is touched
    for where in sorted(node["mounts"] - {mountpoint}, key=len, reverse=True):
        code, _ = run(["umount", "--", where], timeout=60)
        if code:
            raise Refused(f"Drevet er i brug på {where}. Luk det, der bruger det, og prøv igen.")
    disk_mountpoint(name)
    if not os.path.ismount(mountpoint):
        # While the drive is away, nothing (an app that starts early) can fill the system disk through the empty folder.
        run(["chattr", "+i", "--", mountpoint], timeout=10)
    try:
        disk_save(os.path.join(DISK_UNITS, DISK_BACK_UNIT + "@.service"), disk_back_text(),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(os.path.join(DISK_UNITS, disk_gone_unit(name)), disk_gone_text(name, node["uuid"]),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(os.path.join(DISK_UNITS, disk_unit_name(name)), disk_unit_text(name, node["uuid"], fstype),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_systemctl("daemon-reload")
        disk_systemctl("enable", disk_unit_name(name))
        try:
            disk_systemctl("start", disk_unit_name(name), timeout=90)
        except Refused as exc:
            hint = " Blev drevet ikke lukket pænt i Windows, så skub det ud der først." if fstype in DISK_FS_OPTIONS else ""
            raise Refused(f"Drevet kunne ikke monteres: {exc}.{hint}") from None
        if not os.path.ismount(mountpoint) or not disk_mounted_at(mountpoint, node):
            raise Refused("Drevet blev ikke monteret. Tag det ud, sæt det i igen, og prøv igen.")
        try:
            chowned = disk_own_root(mountpoint, fstype)
        except OSError:
            raise Refused("Ejeren af drevets øverste mappe kunne ikke ændres") from None
        raw = disk_raw_config(conf)
        others = [p["path"] for p in conf["places"]]
        error = place_error(mountpoint, others)
        if error:
            raise Refused(error)
        place = {"id": name, "name": title, "path": mountpoint, "min_free_gb": min_free}
        raw["places"] = [*(raw.get("places") or []), place]
        disk_save_config(raw)
    except BaseException:
        disk_drop_unit(name)
        raise
    return {"place": place, "chowned": chowned}


def disk_busy_other():
    """Disks a format job still has to write to (the job that is taking its own disk into use does not count)."""
    return {j["kname"] for j in disk_jobs() if j.get("kname") and j.get("phase") not in ("formatted", "adopted")}


def disk_wanted(req):
    """(title, min_free_gb) of a new place."""
    title = plain_text(req.get("title") or req.get("name") or "", "Navnet på stedet", 40).strip()
    if not title or not title.isprintable():
        raise Refused("Navnet på stedet er ikke gyldigt")
    free = req.get("min_free_gb", 5)
    if not number(free) or not 0 <= free <= 100_000:
        raise Refused("Den frie plads skal være et tal mellem 0 og 100000 GB")
    return title, free


@contextlib.contextmanager
def disk_lock(wait=5):
    with Lock("diskops", wait) as lock:
        if not lock.got:
            raise Refused("Der arbejdes allerede med drevene. Vent et øjeblik, og prøv igen.")
        yield


def disk_adopt(conf, req):
    name = disk_name(req.get("name"))
    uuid_ = req.get("uuid")
    if not isinstance(uuid_, str) or not DISK_UUID.fullmatch(uuid_):
        raise Refused("Vælg et drev på listen")
    title, free = disk_wanted(req)
    disk_settle_jobs(conf)
    with disk_lock():
        if any(j.get("drive") == name for j in disk_jobs()):
            raise Refused("Navnet bruges af en formatering, der er i gang")
        taken = disk_take(load_conf(), uuid_, name, title, free)
    disk_smart_wanted(conf)
    return taken


def disk_user_names(path, text, pattern):
    """What the page calls the owner of one of our own files; the file's name when it is not one we know."""
    kind = os.path.basename(os.path.dirname(path))
    base = os.path.basename(path).split(".")[0]
    if kind == "stacks":
        return [f"appen {clean((read_json(os.path.join(os.path.dirname(path), base + '.json')) or {}).get('name') or base, 40)}"]
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict) and base == "shares" and isinstance(data.get("shares"), dict):
        return [f"den delte mappe {clean(row.get('name') or key, 40)}" for key, row in data["shares"].items()
                if isinstance(row, dict) and pattern.search(json.dumps(row))]
    if isinstance(data, dict) and kind == "vms":
        return [f"maskinen {clean(data.get('name') or base, 40)}"]
    return [os.path.basename(path)]


def disk_users(conf, name):
    """What still points into the drive; names for the refusal."""
    mountpoint = os.path.join(DRIVES, name)
    pattern = re.compile(re.escape(mountpoint) + r"(?![A-Za-z0-9_.+-])|\"place\"\s*:\s*\"" + re.escape(name) + "\"")
    found = []
    for entry, row in (conf.get("reserve") or {}).items():
        if any(isinstance(row.get(k), str) and path_inside(row[k], mountpoint) for k in ("path", "copy_file")):
            found.append(f"reserven ({entry})")
    for spec in all_specs():
        if any(f.get("host") and path_inside(f["host"], mountpoint) for f in spec.get("folders", [])):
            found.append(f"appen {clean(spec.get('name') or spec['id'], 40)}")
    try:
        items = containers() or []
    except Refused:
        raise Refused("Docker svarer ikke, så det kan ikke ses, om drevet er i brug") from None
    for item in items:
        if any(path_inside(f["host"], mountpoint) for f in item["folders"] if f["host"].startswith("/")):
            found.append(f"containeren {clean(item['name'], 60)}")
    files = glob.glob(os.path.join(DISK_SAMBA, "*.conf")) + glob.glob(os.path.join(DISK_LIBVIRT, "*.xml")) \
        + [p for p in glob.glob(os.path.join(os.path.dirname(APPS), "**", "*.json"), recursive=True)
           if os.path.dirname(p) != APPS]
    for folder, _dirs, names in os.walk(STATE):
        if os.path.relpath(folder, STATE).split(os.sep)[0] not in ("jobs", "tmp", "locks"):
            files += [os.path.join(folder, n) for n in names if n.endswith((".json", ".conf", ".xml", ".yml", ".yaml"))]
    for path in sorted(files):
        if os.path.abspath(path) != os.path.abspath(CONFIG):
            text = read_text(path)
            if pattern.search(text):
                found += disk_user_names(path, text, pattern)
    if any(f.startswith("den delte mappe ") for f in found):  # Samba's own file only repeats what the shares say
        found = [f for f in found if f != "kiosk-warden.conf"]
    return list(dict.fromkeys(found))


def disk_release(conf, req):
    name = disk_name(req.get("name"))
    disk_settle_jobs(conf)
    with disk_lock():
        conf = load_conf()
        snap_units, _ = disk_units()
        mountpoint = os.path.join(DRIVES, name)
        raw = disk_raw_config(conf)
        rows = raw.get("places") or []
        keep = [r for r in rows if not (isinstance(r, dict) and isinstance(r.get("path"), str)
                                        and path_inside(r["path"], mountpoint))]
        mine = name in snap_units
        if not mine and len(keep) == len(rows):
            raise Refused("Drevet findes ikke")
        if not mine and os.path.ismount(mountpoint):
            raise Refused("Drevet er monteret i hånden og fjernes i fstab og machine.json")
        users = disk_users(conf, name)
        if users:
            raise Refused(f"Drevet bruges stadig og kan ikke frigives. Fjern det først fra: {', '.join(users[:8])}")
        if mine and os.path.ismount(mountpoint):
            code, _ = run(["systemctl", "stop", disk_unit_name(name)], timeout=120)
            if code == 127:
                raise Refused("systemctl findes ikke på maskinen")
            if code or os.path.ismount(mountpoint):
                raise Refused("Drevet er i brug og kan ikke frigives. Luk det, der bruger det, og prøv igen.")
        if len(keep) != len(rows):
            raw["places"] = keep
            try:
                disk_save_config(raw)
            except Refused:
                run(["systemctl", "start", "--no-block", disk_unit_name(name)])  # nothing was released
                raise
        if mine:
            disk_drop_unit(name)
    return {}


# ---------------------------------------------------------------- formatting

def disk_by_request(snap, wanted):
    """The kernel name of the whole disk with that by-id name."""
    if not isinstance(wanted, str) or not DISK_BYID.fullmatch(wanted):
        raise Refused("Vælg en disk på listen")
    found = next((k for k, names in snap["byid"].items() if wanted in names and k in snap["disks"]), None)
    if not found:
        raise Refused("Disken er ikke længere sat i")
    return found


def disk_check_format(conf, snap, wanted, serial):
    """Every check before a format; returns (kname, the disk's node)."""
    kname = disk_by_request(snap, wanted)
    top = snap["disks"][kname][0]
    why = disk_format_reason(conf, snap, disk_roles(conf, snap), kname)
    if why:
        raise Refused(why)
    if not isinstance(serial, str) or serial.strip() != top["serial"]:
        raise Refused("Serienummeret passer ikke. Skriv hele serienummeret, som det står på listen.")
    if disk_open_devices() & {n["kname"] for n in snap["disks"][kname]}:
        raise Refused(DISK_R_OPEN)
    return kname, top


def disk_format(conf, req):
    disk_settle_jobs(conf)
    name = disk_name(req.get("name"))
    title, free = disk_wanted(req)
    with disk_lock():
        snap = disk_snapshot(conf)
        kname, top = disk_check_format(conf, snap, req.get("disk"), req.get("serial"))
        disk_new_name(conf, snap, name)
        for tool in ("mkfs.ext4", "wipefs"):
            if run([tool, "-V"], timeout=10)[0] == 127:
                raise Refused(f"Programmet {tool} mangler på maskinen")
        jobs = disk_jobs()
        if any(j.get("drive") == name for j in jobs):
            raise Refused("Navnet bruges af en formatering, der er i gang")
        if any(j.get("kname") == kname for j in jobs):
            raise Refused(DISK_R_JOB)
        wanted = snap["byid"][kname][0]
        lock_name = "disk-" + re.sub(r"[^A-Za-z0-9_.:+-]", "_", wanted)[:100]
        spec = {"disk": wanted, "serial": top["serial"], "size": top["size"], "name": name, "title": title,
                "min_free_gb": free}
        return queue_job(conf, lock_name, "disk-format", spec, kname=kname, drive=name)


def disk_claim(kname):
    """An exclusive hold on the whole disk: the kernel refuses it while anything on the disk is mounted or assembled,
    and refuses all of those while we hold it."""
    try:
        return os.open(disk_dev("/dev/" + kname), os.O_RDWR | os.O_EXCL)
    except OSError as exc:
        if exc.errno == errno.EBUSY:
            raise Refused("Disken er i brug. Afmontér den, og prøv igen.") from None
        raise Refused("Disken kunne ikke åbnes. Tag den ud, sæt den i igen, og prøv igen.") from None


def disk_same_device(fd, node):
    info = os.fstat(fd)
    return stat.S_ISBLK(info.st_mode) and node["majmin"] == f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"


def disk_signatures(kname, tree):
    """A last look at the bytes themselves (lsblk shows what udev remembers)."""
    for name in dict.fromkeys(n["kname"] for n in tree):
        code, out = run(["wipefs", "--json", "--no-act", "/dev/" + name], timeout=60, merge=False)
        try:
            found = json.loads(out or "{}")["signatures"] if out.strip() else []
            kinds = [str(s["type"]) for s in found]
        except (ValueError, KeyError, TypeError):
            code = 1
        if code:
            raise Refused("Diskens indhold kunne ikke undersøges, så den formateres ikke")
        for kind in kinds:
            why = disk_member(kind)
            if why:
                raise Refused(why)


def disk_gpt(total, sector, disk_guid, part_guid):
    """([(offset, bytes)], first partition byte, partition bytes): a new GPT with one Linux partition."""
    sectors = total // sector
    entry_sectors = 16384 // sector
    first, last = 2 + entry_sectors, sectors - 2 - entry_sectors
    align = DISK_MIB // sector
    start, end = align, (last + 1) // align * align - 1
    if end <= start:
        raise Refused(DISK_R_SMALL)
    entry = struct.pack("<16s16sQQQ72s", uuid.UUID(DISK_LINUX_TYPE).bytes_le, part_guid.bytes_le, start, end, 0,
                        "Kiosk Warden".encode("utf-16-le"))
    entries = entry.ljust(16384, b"\0")

    def header(mine, other, table):
        fields = [b"EFI PART", 0x00010000, 92, 0, 0, mine, other, first, last, disk_guid.bytes_le, table, 128, 128,
                  zlib.crc32(entries)]
        fields[3] = zlib.crc32(struct.pack("<8sIIIIQQQQ16sQIII", *fields))
        return struct.pack("<8sIIIIQQQQ16sQIII", *fields).ljust(sector, b"\0")

    protective = struct.pack("<B3sB3sII", 0, b"\0\x02\0", 0xEE, b"\xff\xff\xff", 1, min(sectors - 1, 0xFFFFFFFF))
    mbr = (bytes(446) + protective + bytes(48) + b"\x55\xaa").ljust(sector, b"\0")
    writes = [(sector, header(1, sectors - 1, 2)), (2 * sector, entries),
              ((sectors - 1 - entry_sectors) * sector, entries),
              ((sectors - 1) * sector, header(sectors - 1, 1, sectors - 1 - entry_sectors)), (0, mbr)]
    return writes, start * sector, (end - start + 1) * sector


def disk_write_at(fd, offset, data):
    view = memoryview(data)
    while view:
        done = os.pwrite(fd, view, offset)
        if done <= 0:
            raise OSError(errno.EIO, "nothing written")
        view, offset = view[done:], offset + done


def disk_write_table(fd, total, sector, disk_guid, part_guid):
    """Wipes the start and end of the disk (old tables and signatures), then writes the new table."""
    writes, start, _ = disk_gpt(total, sector, disk_guid, part_guid)
    edge = min(start + 3 * DISK_MIB, total)  # also the start of the new partition
    disk_write_at(fd, 0, bytes(edge))
    disk_write_at(fd, max(0, total - 3 * DISK_MIB), bytes(min(3 * DISK_MIB, total)))
    os.fsync(fd)
    for offset, data in writes:
        disk_write_at(fd, offset, data)
    os.fsync(fd)


def disk_reread(fd):
    try:
        fcntl.ioctl(fd, 0x125F)  # BLKRRPART
        return True
    except OSError:
        return False


def disk_settle():
    run(["udevadm", "settle", "--timeout=20"], timeout=30)


def disk_new_partition(kname, part_guid):
    """Waits for the partition we just made. Its random id cannot belong to any other disk."""
    link = f"/dev/disk/by-partuuid/{part_guid}"
    deadline = time.monotonic() + DISK_WAIT
    while True:
        disk_settle()
        part = disk_kname_of(link)
        if part and os.path.isdir(disk_dev(f"/sys/class/block/{kname}/{part}")):
            return link
        if time.monotonic() > deadline:
            raise Refused("Maskinen så ikke den nye partition. Tag disken ud, sæt den i igen, og formatér på ny.")
        run(["udevadm", "trigger", "--subsystem-match=block"], timeout=30)
        time.sleep(POLL)


def work_disk_format(conf, job, spec):
    if not spec:
        raise Refused("Jobbets oplysninger mangler")
    name = disk_name(spec.get("name"))
    job.step("Tjekker disken igen")
    disk_settle()
    kname = disk_by_request(disk_snapshot(conf), spec.get("disk"))
    fd = disk_claim(kname)
    guid, part_guid, fs_guid = uuid.uuid4(), uuid.uuid4(), str(uuid.uuid4())
    erased = False
    try:
        try:
            snap = disk_snapshot(conf)  # again, now that nothing can be mounted behind our back
            now_kname, top = disk_check_format(conf, snap, spec.get("disk"), spec.get("serial"))
            if now_kname != kname or top["size"] != spec.get("size") or not disk_same_device(fd, top):
                raise Refused("Disken er skiftet ud, siden du bad om formateringen. Der er ikke slettet noget.")
            disk_new_name(conf, snap, name)
            disk_signatures(kname, snap["disks"][kname])
            total = os.lseek(fd, 0, os.SEEK_END)
            sector = read_text(disk_dev(f"/sys/class/block/{kname}/queue/logical_block_size")).strip()
            sector = int(sector) if sector in ("512", "4096") else 0
            if not sector or total != top["size"]:
                raise Refused("Diskens størrelse kunne ikke læses sikkert. Der er ikke slettet noget.")
            job.step("Sletter disken")
            job.save(phase="wiping")
            erased = True
            disk_write_table(fd, total, sector, guid, part_guid)
            disk_reread(fd)
        finally:
            os.close(fd)
        partition = disk_new_partition(kname, part_guid)
        job.step("Laver filsystemet (det kan tage nogle minutter)")
        code, out = run(["mkfs.ext4", "-q", "-F", "-L", name[:16], "-m", "1", "-U", fs_guid, "-E", "root_owner=0:0",
                         "--", partition], timeout=DISK_MKFS_SECONDS, log=job.log)
        if code:
            raise Refused(f"Filsystemet kunne ikke laves: {last_line(out, 'mkfs.ext4 fejlede')}")
    except (Refused, OSError) as exc:
        if isinstance(exc, OSError):
            job.say(f"{type(exc).__name__}: {exc}")
            exc = Refused("Der kunne ikke skrives på disken. Tjek disken og kablet.")
        if erased:
            raise Refused(f"{str(exc).rstrip('.')}. Disken er delvist slettet: formatér den igen.") from None
        raise exc from None
    job.save(phase="formatted", uuid=fs_guid, title=spec.get("title"), min_free_gb=spec.get("min_free_gb"))
    job.step("Tager drevet i brug")
    run(["udevadm", "trigger", "--subsystem-match=block"], timeout=30)
    disk_settle()
    try:
        with disk_lock(60):
            disk_take(load_conf(), fs_guid, name, spec.get("title") or name, spec.get("min_free_gb", 5))
    except (Refused, OSError) as exc:
        why = str(exc) if isinstance(exc, Refused) else "Fejl på maskinen"
        raise Refused(f"Disken er formateret, men kunne ikke tages i brug: {why.rstrip('.')}. "
                      "Tryk Tag i brug på siden Drev.") from None
    job.save(phase="adopted")
    disk_smart_wanted(conf)


def disk_recover_format(conf, job):
    """A format cut off by a power cut or a kill. Nothing can be undone; say how far it got and finish what is safe."""
    phase = job.get("phase")
    if phase == "wiping":
        job["error"] = "Formateringen blev afbrudt, og disken er delvist slettet. Formatér den igen."
    elif phase == "formatted" and job.get("uuid") and job.get("drive"):
        job["error"] = "Disken er formateret, men ikke taget i brug. Tryk Tag i brug på siden Drev."
        try:
            with disk_lock():
                fresh = load_conf()
                if job["drive"] not in disk_place_ids(fresh):
                    disk_take(fresh, job["uuid"], job["drive"], job.get("title") or job["drive"],
                              job.get("min_free_gb", 5))
            job.update(state="ok", step="Færdig", error=None)
        except (Refused, OSError):
            pass
    elif phase == "adopted":
        job.update(state="ok", step="Færdig", error=None)
    else:
        job["error"] = "Formateringen kom ikke i gang. Der er ikke slettet noget."
    save_job(job)


def disk_command(conf, args):
    if len(args) == 3 and args[:2] == ["disks", "back"]:
        return disk_back(conf, args[2])
    if len(args) == 3 and args[:2] == ["disks", "gone"]:
        return disk_gone(conf, args[2])
    if args == ["disks", "list"]:
        return disk_list(conf)
    actions = {"adopt": disk_adopt, "release": disk_release, "format": disk_format}
    if len(args) != 2 or args[1] not in actions:
        raise Refused("Ukendt handling")
    req = read_stdin()
    if not isinstance(req, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return actions[args[1]](conf, req)


HANDLERS["disks"] = disk_command
WORK["disk-format"] = work_disk_format
RECOVER["disk-format"] = disk_recover_format
WORK["disk-smart"] = work_disk_smart
RECOVER["disk-smart"] = disk_recover_smart


# ---- rootsrc/65_shares.py
# Shared folders (Samba) and the users who may open them. Warden owns one file that smb.conf includes; nothing else of
# Samba's setup is changed. Passwords only ever travel on standard input. Removing a share never deletes its files.
#
# For other modules: share_gid() (the group of the shared files), share_setup(conf) (after installing Samba),
# share_folders(conf) (the folders that are shared now) and share_uses(conf, path) (names of shares below a folder).
SHARE_STATE = "/etc/kiosk-warden/shares.json"
SHARE_SMB_CONF = "/etc/samba/smb.conf"
SHARE_OWN_CONF = "/etc/samba/kiosk-warden.conf"
SHARE_MAP = "/etc/samba/kiosk-warden.users"
SHARE_WSDD = ("wsdd-server.service", "wsdd.service")
SHARE_UNITS = "/etc/systemd/system"
SHARE_NET = "/sys/class/net"
SHARE_PREFIX = "kw-"
SHARE_MARK = "Kiosk Warden share user"
SHARE_TRASH = "Papirkurv"
SHARE_USER = re.compile(r"[a-z][a-z0-9_-]{0,27}")
SHARE_RESERVED_USERS = ("app", "apps", "disk", "feature", "files", "guest", "nobody", "root", "share", "store", "vm", "vms")
SHARE_RESERVED_NAMES = ("admin$", "global", "homes", "ipc$", "print$", "printers")
SHARE_PRIVATE = "127.0.0.0/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 ::1 fe80::/10 fc00::/7"
SHARE_TOPS = ("delt", "filer")  # the only folders that may be shared on a disk Warden also uses for other things
SHARE_MAX = 64
SHARE_MAX_USERS = 64
SHARE_WATCH_UNIT = "kiosk-warden-share-watch"
SHARE_NOT_INSTALLED = "Delte mapper er ikke installeret endnu. Tryk Installér under Funktioner."
SHARE_BROKEN = "Indstillingerne for delte mapper kan ikke læses. Ret eller slet /etc/kiosk-warden/shares.json."
SHARE_BUSY = "Delte mapper er i gang med noget andet. Vent lidt, og prøv igen."
SHARE_UNKNOWN = "Den delte mappe findes ikke."
SHARE_NO_USER = "Brugeren findes ikke."
SHARE_REFUSED_CONF = "Samba afviste den nye opsætning, så den gamle bruges stadig."
SHARE_NO_SMB_CONF = "Sambas opsætning mangler. Installér delte mapper igen."
SHARE_NO_RELOAD = "Ændringen er gemt, men Samba kunne ikke genindlæse den. Genstart maskinen, hvis den ikke virker."
SHARE_ONLY_READ = "Drevet lader kun delingsbrugerne læse, så ingen kan skrive i mappen endnu. Tag drevet i brug igen under Drev."
SHARE_WHY = {
    "ok": "", "full": "Disken er næsten fuld, så mappen kan kun læses lige nu. Ryd op på stedet.",
    "nodrive": "Stedet kan ikke bruges. Er drevet sat i?", "missing": "Mappen findes ikke på disken.",
    "link": "Mappen er blevet til en genvej, så den deles ikke.",
    "empty": "Ingen har adgang. Vælg en bruger, ellers deles mappen ikke.",
}


def share_account(login):
    try:
        return pwd.getpwnam(login)
    except KeyError:
        return None


def share_installed():
    return all(shutil.which(name, path=ENV["PATH"]) for name in ("smbd", "testparm", "smbpasswd", "pdbedit"))


def share_need_samba():
    if not share_installed():
        raise Refused(SHARE_NOT_INSTALLED)


@contextlib.contextmanager
def share_lock(wait=30):
    with Lock("share-conf", wait) as lock:
        if not lock.got:
            raise Refused(SHARE_BUSY)
        yield


def share_write(path, data, mode):
    """In one step, and nothing is left behind when the disk is full. An existing file keeps its mode and owner."""
    folder = os.path.dirname(path)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        old = os.stat(path)
    except FileNotFoundError:
        old = None
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            if old:
                os.fchown(fh.fileno(), old.st_uid, old.st_gid)
            os.fchmod(fh.fileno(), stat.S_IMODE(old.st_mode) if old else mode)
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
    dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def share_bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


# ---- names, folders and the saved state

def share_name(value):
    if not isinstance(value, str) or not 0 < len(value) <= 40 or not value[0].isalnum() or value != value.rstrip() \
            or not all(c.isalnum() or c in " _-" for c in value):
        raise Refused("Delingens navn må være højst 40 bogstaver, tal, mellemrum, - og _, og skal starte med et bogstav eller tal.")
    if share_key(value) in SHARE_RESERVED_NAMES:
        raise Refused("Det navn bruger Samba selv. Vælg et andet.")
    return value


def share_key(name):
    """Samba compares names without case and without spaces."""
    return "".join(str(name).split()).casefold()


def share_part(part):
    return 0 < len(part) <= 64 and part == part.strip() and not part.startswith(".") and part.casefold() != "lost+found" \
        and all(c.isalnum() or c in " _-.@+(),&!" for c in part)


def share_parts(folder):
    """["delt", "Film"] from "delt/Film"; [] is the whole drive, written "/"."""
    if folder == "/":
        return []
    parts = folder.split("/") if isinstance(folder, str) else []
    if not parts or len(folder) > 200 or len(parts) > 6 or not all(share_part(p) for p in parts):
        raise Refused("Mappens navn er ikke gyldigt.")
    return parts


def share_login_name(value):
    if not isinstance(value, str) or not SHARE_USER.fullmatch(value) or value.startswith(SHARE_PREFIX):
        raise Refused("Brugernavnet skal være små bogstaver a-z, tal, - og _, starte med et bogstav og være højst 28 tegn.")
    if value in SHARE_RESERVED_USERS:
        raise Refused("Det brugernavn er optaget. Vælg et andet.")
    return value


def share_password(value):
    bad = "Adgangskoden skal være 8 til 127 tegn uden linjeskift."
    if not isinstance(value, str) or not 8 <= len(value) <= 127 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise Refused(bad)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise Refused(bad) from None
    return value


def share_state():
    """Raises when the file is there but cannot be used, so a damaged file is never taken for "nothing is shared"."""
    if not os.path.lexists(SHARE_STATE):
        return {"v": 1, "users": {}, "shares": {}}
    data = trusted_json(SHARE_STATE)
    try:
        users, shares = data["users"], data["shares"]
        if data["v"] != 1:
            raise ValueError
        for name, row in users.items():
            share_login_name(name)
            if not isinstance(row["enabled"], bool):
                raise ValueError
        for key, row in shares.items():
            share_parts(row["folder"])
            if share_key(share_name(row["name"])) != key or not APP_ID.fullmatch(row["place"]) \
                    or row["guest"] not in ("", "read", "write") \
                    or not all(SHARE_USER.fullmatch(u) for u in row["read"] + row["write"]) \
                    or not all(isinstance(row[k], bool) for k in ("time_machine", "recycle")):
                raise ValueError
            whole_number(row["tm_gb"], 0, 1_000_000, "tm_gb")
    except (KeyError, TypeError, ValueError, AttributeError, Refused):
        raise Refused(SHARE_BROKEN) from None
    return data


def share_save(state):
    share_write(SHARE_STATE, (json.dumps(state, ensure_ascii=False, indent=1) + "\n").encode("utf-8"), 0o600)


def share_place(conf, row):
    return next((p for p in conf["places"] if p["id"] == row["place"]), None)


def share_path(place_path, folder):
    return os.path.join(place_path, *share_parts(folder))


def share_is_drive(place):
    return path_inside(place["path"], DRIVES)


def share_warden_folders():
    """Top folders Warden keeps its own things in: never shared as part of a whole drive."""
    return set(PLACE_OWN) | app_ids()


def share_folders(conf):
    """[{name, place, folder, path, time_machine}] for the shares that are on the network now."""
    state = share_state()
    status = share_statuses(conf, state, set())
    return [{"name": row["name"], "place": row["place"], "folder": row["folder"], "path": status[key][1],
             "time_machine": row["time_machine"]}
            for key, row in sorted(state["shares"].items()) if status[key][0] in ("ok", "full")]


def share_uses(conf, path):
    """Names of the shares on or below a folder, also when its drive is not there."""
    where = {p["id"]: p["path"] for p in conf["bad_places"] + conf["places"] if p.get("path")}
    return [row["name"] for row in share_state()["shares"].values()
            if row["place"] in where and path_inside(share_path(where[row["place"]], row["folder"]), path)]


# ---- what each share is right now, and the Samba file

def share_status(conf, row, was_full):
    """(state, path or None)"""
    place = share_place(conf, row)
    if not place:
        return "nodrive", None
    path = share_path(place["path"], row["folder"])
    if not os.path.lexists(path):
        return "missing", path
    if os.path.realpath(path) != path or not os.path.isdir(path) or protected_path(path):
        return "link", path
    if not (row["read"] or row["write"] or row["guest"]):
        return "empty", path
    try:
        free = free_gb(path)
    except OSError:  # a drive on its way out
        return "missing", path
    # One GB of slack before it opens again, so it does not flap.
    if free < place["min_free_gb"] + (1 if was_full else 0):
        return "full", path
    return "ok", path


def share_statuses(conf, state, was_full):
    return {key: share_status(conf, row, key in was_full) for key, row in state["shares"].items()}


def share_was_full(text):
    return set(re.findall(r"^# kw-full: (.+)$", text, re.M))


def share_current_full():
    return share_was_full((share_bytes(SHARE_OWN_CONF) or b"").decode("utf-8", "replace"))


def share_xattr(path):
    """Whether the filesystem stores extended attributes (exFAT does not). Only reads, so idle drives stay idle."""
    try:
        os.getxattr(path, "user.kiosk_warden")
    except OSError as exc:
        return exc.errno != errno.ENOTSUP
    return True


def share_foreign(main):
    """(names of the sections in smb.conf itself, whether it has its own username map)."""
    names = {share_key(n) for n in re.findall(r"^[ \t]*\[([^\]\n]+)\]", main, re.M)}
    return names, bool(re.search(r"^[ \t]*username[ \t]*map[ \t]*=[ \t]*(?!%s[ \t]*$)\S" % re.escape(SHARE_MAP), main, re.M))


def share_logins(state, own_map):
    """{user: the name typed at the computer}. The short name only when no account of the machine has it."""
    return {name: name if not own_map and share_account(name) is None else SHARE_PREFIX + name for name in state["users"]}


def share_section(row, key, state_word, path):
    users = sorted(set(row["read"]) | set(row["write"]))
    names = lambda rows: " ".join(SHARE_PREFIX + u for u in sorted(rows))
    full, guest = state_word == "full", row["guest"]
    xattr = share_xattr(path)
    vfs = ["fruit", "streams_xattr"] if xattr else []
    trash = row["recycle"] and not row["time_machine"]
    vfs += ["recycle"] if trash else []
    lines = [f"[{row['name']}]", f"   path = {path}", "   browseable = yes",
             f"   read only = {'no' if guest == 'write' and not full else 'yes'}",
             f"   guest ok = {'yes' if guest else 'no'}"]
    if users and not guest:  # without "valid users" everyone could get in, so such a share is left out in share_status
        lines.append(f"   valid users = {names(users)}")
    if row["write"] and not full:
        lines.append(f"   write list = {names(row['write'])}")
    if row["read"] and guest == "write":  # also when guests may write, these may only read
        lines.append(f"   read list = {names(row['read'])}")
    lines += [f"   force group = {SHARE_GROUP}", "   create mask = 0660", "   force create mode = 0660",
              "   directory mask = 2770", "   force directory mode = 2770", "   wide links = no"]
    if vfs:
        lines.append(f"   vfs objects = {' '.join(vfs)}")
    if not xattr:
        lines += ["   ea support = no", "   store dos attributes = no"]
    veto = sorted(f for f in share_warden_folders() if os.path.isdir(os.path.join(path, f))) if row["folder"] == "/" else []
    if veto:
        lines += [f"   veto files = /{'/'.join(veto)}/", "   delete veto files = no"]
    if trash:
        lines += [f"   recycle:repository = {SHARE_TRASH}", "   recycle:keeptree = yes", "   recycle:versions = yes",
                  "   recycle:touch_mtime = yes", "   recycle:directory_mode = 2770", "   recycle:subdir_mode = 2770",
                  "   recycle:exclude = *.tmp *.temp ~$* .DS_Store ._*"]
    if row["time_machine"]:
        lines += ["   fruit:time machine = yes", f"   fruit:time machine max size = {row['tm_gb']}G",
                  "   durable handles = yes", "   kernel oplocks = no", "   kernel share modes = no",
                  "   posix locking = no", "   inherit acls = yes"]
    if full:
        lines.append(f"# kw-full: {key}")
    return "\n".join(lines) + "\n"


def share_render(conf, state, main, was_full):
    """(the text of Warden's file, the text of the username map)."""
    foreign, own_map = share_foreign(main)
    status = share_statuses(conf, state, was_full)
    shown = [(key, row) for key, row in sorted(state["shares"].items()) if status[key][0] in ("ok", "full")]
    logins = share_logins(state, own_map)
    mapped = "".join(f"!{SHARE_PREFIX}{u} = {u}\n" for u, login in sorted(logins.items()) if login == u)
    lines = [
        "# Written by Kiosk Warden. Changes here are overwritten.", "[global]",
        "   server role = standalone server", "   security = user",
        f"   map to guest = {'Bad User' if any(row['guest'] for _, row in shown) else 'Never'}",
        f"   restrict anonymous = {0 if any(row['guest'] for _, row in shown) else 2}",  # no list of shares without a login
        "   guest account = nobody", "   server min protocol = SMB3_00", "   ntlm auth = ntlmv2-only",
        f"   hosts allow = {SHARE_PRIVATE}", "   hosts deny = ALL",
        "   disable netbios = yes", "   smb ports = 445",
        "   load printers = no", "   printing = bsd", "   printcap name = /dev/null", "   disable spoolss = yes",
        "   usershare max shares = 0", "   usershare allow guests = no",
        "   unix password sync = no", "   pam password change = no",
        "   obey pam restrictions = no",  # Ubuntu's PAM session sets umask 022: nobody else could change a user's new files
        "   allow insecure wide links = no",
        "   fruit:aapl = yes", "   fruit:model = MacSamba", "   fruit:nfs_aces = no",
        "   fruit:posix_rename = yes", "   fruit:veto_appledouble = no", "   fruit:delete_empty_adfiles = yes",
        "   fruit:wipe_intentionally_left_blank_rfork = yes"]
    if not own_map:
        lines.append(f"   username map = {SHARE_MAP}")
    text = "\n".join(lines) + "\n"
    for name in ("homes", "printers", "print$"):  # smb.conf's own; they stay in the file but are not offered
        if share_key(name) in foreign:
            text += f"\n[{name}]\n   available = no\n   browseable = no\n"
    for key, row in shown:
        text += "\n" + share_section(row, key, *status[key])
    return text, mapped


def share_sections(text):
    """{name: lines} of the sections in Warden's file."""
    found = {}
    for block in re.split(r"^(?=\[)", text, flags=re.M)[1:]:
        found[block[1:block.find("]")]] = block.strip()
    return found


def share_testparm(path):
    code, out = run(["testparm", "-s", "--suppress-prompt", path], timeout=30)
    return code == 0, out


def share_close(names):
    for name in sorted(names):
        run(["smbcontrol", "smbd", "close-share", name], timeout=20)


def share_apply(conf, state):
    """Makes Samba match the state. The old setup stays when anything goes wrong. Returns a warning or None."""
    main = share_bytes(SHARE_SMB_CONF)
    if main is None:
        raise Refused(SHARE_NO_SMB_CONF)
    main_text = main.decode("utf-8", "surrogateescape")
    old = (share_bytes(SHARE_OWN_CONF) or b"").decode("utf-8", "replace")
    text, mapped = share_render(conf, state, main_text, share_was_full(old))
    line = f"include = {SHARE_OWN_CONF}"
    included = re.search(r"^[ \t]*include[ \t]*=[ \t]*%s[ \t]*$" % re.escape(SHARE_OWN_CONF), main_text, re.M)
    if text == old and included and (share_bytes(SHARE_MAP) or b"") == mapped.encode():
        return None
    new = main_text if included else main_text.rstrip("\n") + f"\n\n# Kiosk Warden\n{line}\n"
    real_main = os.path.realpath(SHARE_SMB_CONF)
    candidate = SHARE_OWN_CONF + ".new"
    trial = os.path.join(os.path.dirname(SHARE_OWN_CONF), ".kiosk-warden-test.conf")
    try:
        share_write(candidate, text.encode("utf-8"), 0o644)
        os.chmod(candidate, 0o644)
        tried = re.sub(r"^([ \t]*include[ \t]*=[ \t]*)%s[ \t]*$" % re.escape(SHARE_OWN_CONF),
                       lambda m: m.group(1) + candidate, new, flags=re.M)
        share_write(trial, tried.encode("utf-8", "surrogateescape"), 0o600)
        # Warden's file alone shows mistakes of its own (testparm only warns about them); together with smb.conf it
        # must be a setup Samba accepts.
        own = share_testparm(candidate)[1]
        good, out = share_testparm(trial)
        if not good or re.search(r"unknown parameter|ignoring invalid|badly formed", own, re.I):
            print(own[-2000:], out[-2000:], file=sys.stderr)
            raise Refused(SHARE_REFUSED_CONF)
        share_write(SHARE_MAP, mapped.encode("utf-8"), 0o644)
        os.chmod(SHARE_MAP, 0o644)
        os.replace(candidate, SHARE_OWN_CONF)
        if not included:
            backup = real_main + ".before-kiosk-warden"
            if not os.path.lexists(backup):
                share_write(backup, main, stat.S_IMODE(os.stat(real_main).st_mode))
            share_write(real_main, new.encode("utf-8", "surrogateescape"), 0o644)
    finally:
        for path in (candidate, trial):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
    before, after = share_sections(old), share_sections(text)
    announced = [sorted(n for n, block in rows.items() if "fruit:time machine = yes" in block) for rows in (before, after)]
    code = 0  # a server that is not running reads the new file when it starts
    if share_running():  # Samba only tells the Macs about its Time Machine folders when it starts
        code, _ = run(["systemctl", "reload-or-restart" if announced[0] == announced[1] else "restart", "smbd.service"], timeout=60)
    share_close(name for name, block in before.items() if after.get(name) != block and name not in ("global", "homes", "printers", "print$"))
    return SHARE_NO_RELOAD if code else None


def share_running():
    return not run(["systemctl", "is-active", "--quiet", "smbd.service"], timeout=30)[0]


def share_cards():
    """The network cards with the machine's own addresses: real ones, or the bridge or bond a real one is part of.
    Never Docker's bridges, which only hold the containers' ends."""
    def has(name, what):
        return os.path.lexists(os.path.join(SHARE_NET, name, what))

    try:
        names = [n for n in sorted(os.listdir(SHARE_NET)) if re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", n)]
    except OSError:
        return []
    real = {n for n in names if has(n, "device")}
    for _ in range(2):  # a bridge on top of a bond
        real |= {n for n in names if (has(n, "bridge") or has(n, "bonding")) and any(has(n, "lower_" + r) for r in real)}
    return [n for n in names if n in real and not has(n, "master")]


def share_discovery():
    """wsdd under the name this Ubuntu gives it, and only on the machine's real network cards: by default it also opens a
    port on every Docker network."""
    run(["systemctl", "unmask", *SHARE_WSDD], timeout=60)
    for unit in SHARE_WSDD:
        show = unit_show(unit)
        if show.get("LoadState") != "loaded":
            continue
        cards = share_cards()
        folder = os.path.join(SHARE_UNITS, unit + ".d")
        text = "# Written by Kiosk Warden: only the machine's own network cards.\n[Service]\nExecStart=\n" \
               "ExecStart=/usr/bin/wsdd --shortlog --chroot=/run/wsdd " + " ".join(f"-i {c}" for c in cards) + "\n"
        path = os.path.join(folder, "kiosk-warden.conf")
        changed = bool(cards) and read_text(path) != text
        if changed:
            os.makedirs(folder, mode=0o755, exist_ok=True)
            os.chmod(folder, 0o755)
            atomic_write(path, text, 0o644)
            os.chmod(path, 0o644)  # the helper's umask hides it
            run(["systemctl", "daemon-reload"], timeout=60)
        run(["systemctl", "enable", unit], timeout=60)
        run(["systemctl", "restart" if changed else "start", unit], timeout=60)
        return


def share_services():
    """Lets the servers run, only ever after Warden's setup is in place (the installer leaves them masked).
    Returns a warning or None. wsdd only makes the machine show up in Windows, so it may fail."""
    run(["systemctl", "unmask", "smbd.service"], timeout=60)
    code, _ = run(["systemctl", "enable", "--now", "smbd.service"], timeout=60)
    share_discovery()
    return "Samba kunne ikke startes. Se systemets log." if code else None


def share_watch_start():
    """A timer that keeps the shares true to the disks: full, gone or back. Running already is fine."""
    run(["systemd-run", "--quiet", "--collect", f"--unit={SHARE_WATCH_UNIT}", "--on-active=60", "--on-unit-active=60",
         "--timer-property=AccuracySec=5", "--property=LogLevelMax=notice", HELPER, "share", "watch"], timeout=30)


def share_reply(warning, **extra):
    return {**extra, **({"warning": warning} if warning else {})}


def share_setup(conf):
    """Samba set up the way Warden wants it, and running. Also right after it is installed."""
    share_need_samba()
    with share_lock():
        state = share_state()
        share_gid()
        warning = share_apply(conf, state)
    run(["systemctl", "disable", "--now", "nmbd.service"], timeout=60)
    run(["systemctl", "disable", "--now", "samba-ad-dc.service"], timeout=60)
    failed = share_services()
    if state["shares"]:
        share_watch_start()
    return share_reply(failed or warning)


def share_after_feature(conf, name):
    """Sharing is ready as soon as it is installed; the page's setup button stays for when this did not work."""
    if name == "shares":
        share_setup(conf)


def share_watch(conf):
    if not share_installed():
        return {"changed": False}
    with share_lock(5):
        state = share_state()
        if not state["shares"] and not os.path.exists(SHARE_OWN_CONF):
            return {"changed": False}
        before = share_bytes(SHARE_OWN_CONF)
        share_apply(conf, state)
        return {"changed": before != share_bytes(SHARE_OWN_CONF)}


def share_at_boot(conf):
    if share_installed() and os.path.lexists(SHARE_STATE):
        share_watch(conf)
        share_discovery()  # a network card may have a new name since the last start
        share_watch_start()


def share_drive_back(conf, _mountpoint):
    if share_installed() and os.path.lexists(SHARE_STATE):
        share_watch(conf)


# ---- shares

def share_ip():
    """The address on the home network, for computers that cannot use the name."""
    code, out = run(["ip", "-j", "-4", "route", "get", "1.1.1.1"], timeout=10, merge=False)
    try:
        return str(ipaddress.IPv4Address(json.loads(out)[0]["prefsrc"])) if not code else ""
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def share_addresses(ip, name=""):
    host = socket.gethostname().split(".")[0].lower()
    tail = "/" + urllib.parse.quote(name) if name else ""
    win = "\\" + name if name else ""
    return {"mac": f"smb://{host}.local{tail}", "windows": f"\\\\{host.upper()}{win}",
            "mac_ip": f"smb://{ip}{tail}" if ip else "", "windows_ip": f"\\\\{ip}{win}" if ip else ""}


def share_open(info, gid):
    """Whether members of kw-share can open what has this stat, and change it."""
    need = 0o7 if stat.S_ISDIR(info.st_mode) else 0o6
    bits = (info.st_mode >> 3 if info.st_gid == gid else info.st_mode) & need
    return bits == need


def share_writable(path, gid):
    try:
        return share_open(os.stat(path), gid)
    except OSError:
        return False


def share_needs_rights(path, gid):
    try:
        if not share_open(os.stat(path), gid):
            return True
        with os.scandir(path) as entries:
            for number_, entry in enumerate(entries):
                if number_ >= 200:
                    break
                if entry.name.startswith(".") or entry.name in share_warden_folders() or entry.name == "lost+found" \
                        or entry.is_symlink():
                    continue
                if not share_open(entry.stat(follow_symlinks=False), gid):
                    return True
    except OSError:
        pass
    return False


def share_view(conf, row, status, gid, ip):
    state_word, path = status
    place = share_place(conf, row)
    view = {k: row[k] for k in ("name", "place", "folder", "read", "write", "guest", "time_machine", "tm_gb", "recycle")}
    view.update(path=path, place_name=place["name"] if place else row["place"], state=state_word, why=SHARE_WHY[state_word],
                needs_rights=state_word in ("ok", "full") and share_needs_rights(path, gid),
                writable=state_word == "ok" and share_writable(path, gid),
                **share_addresses(ip, row["name"]))
    return view


def share_overview(conf):
    try:
        state, broken = share_state(), ""
    except Refused as exc:
        state, broken = {"users": {}, "shares": {}}, str(exc)
    installed = share_installed()
    gid = share_gid(create=False)
    status = share_statuses(conf, state, share_current_full())
    ip = share_ip()
    main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
    logins = share_logins(state, share_foreign(main)[1])
    known = set()
    if installed:
        code, out = run(["pdbedit", "-L"], timeout=30, merge=False)
        known = {line.split(":")[0] for line in out.splitlines()} if not code else set()
    users = [{"name": name, "account": SHARE_PREFIX + name, "login": logins[name], "enabled": row["enabled"],
              "password_set": SHARE_PREFIX + name in known,
              "shares": sorted(s["name"] for s in state["shares"].values() if name in s["read"] + s["write"])}
             for name, row in sorted(state["users"].items())]
    places = []
    for place in conf["places"]:
        why = "Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev." if place["id"] == "system" else ""
        try:
            free = round(free_gb(place["path"]), 1)
        except OSError:
            free = None
        places.append({"id": place["id"], "name": place["name"], "path": place["path"], "free_gb": free,
                       "min_free_gb": place["min_free_gb"], "drive": share_is_drive(place), "usable": not why, "why": why})
    running = installed and share_running()
    included = re.search(r"^[ \t]*include[ \t]*=[ \t]*%s[ \t]*$" % re.escape(SHARE_OWN_CONF), main, re.M)
    return {"installed": installed, "running": running, "ready": bool(running and included), "broken": broken, "server": share_addresses(ip),
            "trash": SHARE_TRASH, "places": places, "users": users,
            "shares": [share_view(conf, row, status[key], gid, ip) for key, row in sorted(state["shares"].items())]}


def share_trash_size(path):
    total, seen = 0, 0
    with contextlib.suppress(OSError):  # no trash folder yet
        for _top, _dirs, files, fd in os.fwalk(os.path.join(path, SHARE_TRASH), follow_symlinks=False):
            for name in files:
                seen += 1
                with contextlib.suppress(OSError):
                    total += os.stat(name, dir_fd=fd, follow_symlinks=False).st_size
            if seen > 100_000:
                break
    return total


def share_find(state, name):
    row = state["shares"].get(share_key(name)) if isinstance(name, str) else None
    if not row:
        raise Refused(SHARE_UNKNOWN)
    return row


def share_get(conf, raw):
    state = share_state()
    row = share_find(state, raw.get("name"))
    status = share_status(conf, row, share_key(row["name"]) in share_current_full())
    view = share_view(conf, row, status, share_gid(create=False), share_ip())
    if status[0] in ("ok", "full", "empty"):
        view["trash_bytes"] = share_trash_size(status[1])
    return {"share": view}


def share_access(raw, state, old=None):
    """Who may do what, from the request (missing fields keep what the share has)."""
    old = old or {"read": [], "write": [], "guest": "", "time_machine": False, "tm_gb": 0, "recycle": True}
    row = {k: raw.get(k, old[k]) for k in ("read", "write", "guest", "time_machine", "tm_gb", "recycle")}
    for key in ("read", "write"):
        if not isinstance(row[key], list) or len(row[key]) > SHARE_MAX_USERS or \
                not all(isinstance(u, str) and u in state["users"] for u in row[key]):
            raise Refused("Listen over brugere er ikke gyldig. Opret brugeren først.")
    row["write"] = sorted(set(row["write"]))
    row["read"] = sorted(set(row["read"]) - set(row["write"]))
    if row["guest"] not in ("", "read", "write"):
        raise Refused("Gæsteadgang skal være ingen, læse eller skrive.")
    if not isinstance(row["time_machine"], bool) or not isinstance(row["recycle"], bool):
        raise Refused("Time Machine og papirkurv skal være til eller fra.")
    if not (row["read"] or row["write"] or row["guest"]):
        raise Refused("Vælg mindst én bruger, eller tillad gæster.")
    if row["guest"] and row["guest"] != old["guest"] and raw.get("accept") is not True:
        raise Refused("Med gæsteadgang kan alle på netværket åbne mappen uden adgangskode. Bekræft, at du vil det.")
    if row["time_machine"]:
        if row["guest"] or not row["write"]:
            raise Refused("Time Machine kræver en bruger, der må skrive, og ingen gæsteadgang.")
        whole_number(row["tm_gb"], 10, 100_000, "Grænsen for Time Machine i GB")
        row["recycle"] = False
    else:
        row["tm_gb"] = 0
    return row


def share_check_time_machine(row, place, path):
    if not row["time_machine"]:
        return
    if not share_xattr(path):
        raise Refused("Drevets filsystem kan ikke bruges til Time Machine. Brug et drev med ext4, xfs eller btrfs.")
    if row["tm_gb"] > shutil.disk_usage(path).total / 1e9 - place["min_free_gb"]:
        raise Refused("Time Machine-grænsen er større, end der er plads til på stedet.")


def share_reachable(place, path, gid):
    """Everyone on the way to the share must be able to pass through. Only the place's own folder is opened for that."""
    folder = os.path.dirname(path) if path != "/" else "/"
    while True:
        info = os.stat(folder)
        passes = info.st_mode & (0o010 if info.st_gid == gid else 0o001)
        if not passes and folder == place["path"]:
            os.chmod(folder, stat.S_IMODE(info.st_mode) | 0o001)
        elif not passes and path_inside(folder, place["path"]):
            raise Refused("En mappe over den delte er lukket for delingsbrugerne. Vælg en anden mappe.")
        elif not passes:
            raise Refused(f"Delingsbrugerne kan ikke komme forbi {folder}. Giv mappen adgang for alle (chmod o+x).")
        if folder == "/":
            return
        folder = os.path.dirname(folder)


def share_new_folder(conf, raw, name, state):
    """Checks the wanted folder and returns (place, folder, path)."""
    place = place_of(conf, raw.get("place"))
    if place["id"] == "system":
        raise Refused("Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev.")
    folder = raw.get("folder") or f"delt/{name}"
    parts = share_parts(folder)
    if not share_is_drive(place) and (not parts or parts[0] not in SHARE_TOPS or parts == ["delt"]):
        raise Refused("På dette sted skal mappen ligge under delt/ eller filer/.")
    if parts and parts[0] in share_warden_folders():
        raise Refused("Mappen bruges af Warden til apps eller maskiner og kan ikke deles.")
    if not parts and any(os.path.lexists(os.path.join(place["path"], f)) for f in share_warden_folders()):
        raise Refused("Drevet indeholder apps eller maskiner, så hele drevet kan ikke deles. Vælg en mappe.")
    path = os.path.join(place["path"], *parts)
    if protected_path(path):
        raise Refused("Mappen rummer reservens data og kan ikke deles.")
    for row in state["shares"].values():
        other = share_place(conf, row)
        if other and path_overlaps(path, share_path(other["path"], row["folder"])):
            raise Refused(f"Mappen overlapper den delte mappe {row['name']}. Vælg en anden mappe.")
    return place, "/".join(parts) or "/", path


def share_make_folder(place, folder, path, gid):
    """Returns the folders that were made, outermost first. Never follows a link."""
    parts, made = share_parts(folder), []
    for number_ in range(len(parts)):
        step = os.path.join(place["path"], *parts[:number_ + 1])
        if not os.path.lexists(step):
            made.append(step)
    try:
        fd = open_dir(place["path"], *parts, create=True, mode=0o755)
    except OSError as exc:
        share_unmake(made)
        raise Refused(f"Mappen kunne ikke oprettes: {exc.strerror}") from None
    except Refused:
        share_unmake(made)
        raise
    try:
        info = os.fstat(fd)
        mode = 0o2770 if path in made else stat.S_IMODE(info.st_mode) | 0o2070
        for change in (lambda: os.fchown(fd, -1, gid), lambda: os.fchmod(fd, mode)):
            with contextlib.suppress(PermissionError):  # NTFS and exFAT decide this when they are mounted
                change()
        info = os.fstat(fd)
    finally:
        os.close(fd)
    if (info.st_mode >> 3 if info.st_gid == gid else info.st_mode) & 0o5 != 0o5:  # not even to read
        share_unmake(made)
        raise Refused("Drevet styrer selv rettighederne og lukker delingsbrugerne ude. Tag drevet i brug igen under Drev.")
    return made


def share_unmake(made):
    for folder in reversed(made):
        with contextlib.suppress(OSError):  # only when empty
            os.rmdir(folder)


def share_commit(conf, state, before):
    """Saves and applies; the earlier state comes back when Samba does not get the new one."""
    share_save(state)
    try:
        return share_apply(conf, state)
    except BaseException:
        with contextlib.suppress(OSError):
            share_save(before)
        raise


def share_add(conf, raw):
    share_need_samba()
    name = share_name(raw.get("name"))
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        key = share_key(name)
        main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
        if key in state["shares"] or key in share_foreign(main)[0]:
            raise Refused("Der er allerede en delt mappe med det navn.")
        if len(state["shares"]) >= SHARE_MAX:
            raise Refused("Der kan ikke være flere delte mapper.")
        access = share_access(raw, state)
        place, folder, path = share_new_folder(conf, raw, name, state)
        gid = share_gid()
        made = share_make_folder(place, folder, path, gid)
        try:
            share_reachable(place, path, gid)
            share_check_time_machine(access, place, path)
            writable = share_writable(path, gid)
            if access["time_machine"] and not writable:
                raise Refused(SHARE_ONLY_READ)
            state["shares"][key] = {"name": name, "place": place["id"], "folder": folder, **access}
            warning = share_commit(conf, state, before)
        except BaseException:
            share_unmake(made)
            raise
    warning = share_services() or warning
    share_watch_start()
    if not writable and (access["write"] or access["guest"] == "write"):
        warning = warning or SHARE_ONLY_READ
    return share_reply(warning, needs_rights=share_needs_rights(path, gid), addresses=share_addresses(share_ip(), name))


def share_edit(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        row = share_find(state, raw.get("name"))
        for key in ("place", "folder"):
            if raw.get(key) not in (None, "", row[key]):
                raise Refused("Stedet og mappen kan ikke ændres. Fjern delingen, og opret den igen.")
        access = share_access(raw, state, row)
        place = share_place(conf, row)
        if access["time_machine"] and (access["tm_gb"] != row["tm_gb"] or not row["time_machine"]):
            if not place or share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
                raise Refused("Mappen kan ikke nås lige nu, så Time Machine kan ikke ændres.")
            share_check_time_machine(access, place, share_path(place["path"], row["folder"]))
        row.update(access)
        return share_reply(share_commit(conf, state, before))


def share_remove(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        row = share_find(state, raw.get("name"))
        del state["shares"][share_key(row["name"])]
        return share_reply(share_commit(conf, state, before))


def share_job(conf, what, raw):
    """"Fix the rights" and "empty the trash" may take long, so they are jobs."""
    state = share_state()
    row = share_find(state, raw.get("name"))
    if share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
        raise Refused("Mappen kan ikke nås lige nu. Sæt drevet i, og prøv igen.")
    return queue_job(conf, "share", what, {"name": row["name"]})


def share_job_folder(conf, spec):
    """(row, fd of the shared folder), checked again when the job runs."""
    row = share_find(share_state(), (spec or {}).get("name"))
    if share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
        raise Refused("Mappen kan ikke nås lige nu. Sæt drevet i, og prøv igen.")
    return row, open_dir(share_place(conf, row)["path"], *share_parts(row["folder"]))


def share_fix_one(name, dirfd, gid, device):
    """1 changed, 0 fine or left alone, -1 could not."""
    try:
        info = os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        folder = stat.S_ISDIR(info.st_mode)
        if not (folder or stat.S_ISREG(info.st_mode)) or info.st_dev != device:
            return 0
        # A file with several names may also be reachable from outside the share, and set-id files are never opened up.
        if not folder and (info.st_nlink > 1 or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):
            return 0
        if info.st_gid == gid and share_open(info, gid) and (not folder or info.st_mode & stat.S_ISGID):
            return 0
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
        try:
            now_ = os.fstat(fd)
            if (now_.st_ino, now_.st_dev, stat.S_IFMT(now_.st_mode)) != (info.st_ino, info.st_dev, stat.S_IFMT(info.st_mode)) \
                    or not folder and now_.st_nlink > 1:
                return 0
            os.fchown(fd, -1, gid)
            os.fchmod(fd, stat.S_IMODE(now_.st_mode) | (0o2070 if folder else 0o060))
        finally:
            os.close(fd)
    except OSError:
        return -1
    return 1


def share_work_rights(conf, job, spec):
    row, top = share_job_folder(conf, spec)
    try:
        gid, device = share_gid(), os.fstat(top).st_dev
        skip = share_warden_folders() if row["folder"] == "/" else set()
        job.step("Retter rettigheder")
        changed = failed = seen = 0
        done = share_fix_one(".", top, gid, device)
        changed, failed = changed + (done > 0), failed + (done < 0)
        for root, dirs, files, fd in os.fwalk(".", dir_fd=top, follow_symlinks=False):
            if root == ".":
                dirs[:] = [d for d in dirs if d not in skip and d != "lost+found"]
                files = [f for f in files if f not in skip]
            for name in dirs + files:
                done = share_fix_one(name, fd, gid, device)
                changed, failed, seen = changed + (done > 0), failed + (done < 0), seen + 1
                if seen % 5000 == 0:
                    job.say(f"{seen} filer og mapper gennemgået")
        job.say(f"{changed} rettet, {failed} kunne ikke rettes, {seen} gennemgået")
    finally:
        os.close(top)
    if failed and not changed:
        raise Refused("Drevet tillader ikke at rettighederne ændres. Tag drevet i brug igen under Drev.")


def share_work_empty(conf, job, spec):
    _row, top = share_job_folder(conf, spec)
    try:
        job.step("Tømmer papirkurven")
        try:
            info = os.stat(SHARE_TRASH, dir_fd=top, follow_symlinks=False)
        except FileNotFoundError:
            return
        try:
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(SHARE_TRASH, dir_fd=top)  # does not follow links
            else:
                os.unlink(SHARE_TRASH, dir_fd=top)
        except OSError as exc:
            raise Refused(f"Papirkurven kunne ikke tømmes helt: {exc.strerror}") from None
    finally:
        os.close(top)


# ---- users

def share_set_password(account, password):
    """smbpasswd reads it twice from standard input; it is never an argument and never logged."""
    try:
        done = subprocess.run(["smbpasswd", "-s", "-a", account], input=f"{password}\n{password}\n".encode("utf-8"),
                              env=ENV, capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    if done is None or done.returncode:
        raise Refused("Samba kunne ikke gemme adgangskoden.")


def share_delete_account(account):
    """Takes away the login first, then the account. Only accounts made here are ever removed."""
    found = share_account(account)
    if found and found.pw_gecos.split(",")[0] != SHARE_MARK:
        return
    code, out = run(["pdbedit", "-L"], timeout=30, merge=False)
    if code or any(line.split(":")[0] == account for line in out.splitlines()):
        if run(["pdbedit", "-x", "-u", account], timeout=60)[0]:
            raise Refused("Samba kunne ikke fjerne brugerens adgang. Prøv igen.")
    if found:
        run(["userdel", "--", account], timeout=60)
        if share_account(account):
            raise Refused("Brugerens konto kunne ikke slettes. Prøv igen om lidt.")


def share_user_add(conf, raw):
    share_need_samba()
    name, password = share_login_name(raw.get("name")), share_password(raw.get("password"))
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        if name in state["users"]:
            raise Refused("Der er allerede en bruger med det navn.")
        if len(state["users"]) >= SHARE_MAX_USERS:
            raise Refused("Der kan ikke være flere brugere.")
        account = SHARE_PREFIX + name
        found = share_account(account)
        if found and found.pw_gecos.split(",")[0] != SHARE_MARK:
            raise Refused("Maskinen har allerede en konto med det navn, som ikke er lavet her. Vælg et andet navn.")
        share_gid()
        if not found:  # one left by a power cut halfway is simply used again
            run(["useradd", "--no-create-home", "--no-user-group", "--home-dir", "/nonexistent", "--shell",
                 "/usr/sbin/nologin", "--gid", SHARE_GROUP, "--comment", SHARE_MARK, "--", account], timeout=60)
            if not share_account(account):
                raise Refused("Brugerens konto kunne ikke oprettes.")
        try:
            share_set_password(account, password)
            state["users"][name] = {"enabled": True}
            run(["smbpasswd", "-e", account], timeout=60)
            warning = share_commit(conf, state, before)
        except BaseException:
            with contextlib.suppress(Refused, OSError):
                share_delete_account(account)
            raise
        warning = share_services() or warning
        main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
        return share_reply(warning, user={"name": name, "login": share_logins(state, share_foreign(main)[1])[name]})


def share_known(state, raw):
    name = raw.get("name")
    if not isinstance(name, str) or name not in state["users"]:
        raise Refused(SHARE_NO_USER)
    return name


def share_close_for(state, name):
    """Open connections outlive a changed password, so the user's shares are reopened."""
    share_close(row["name"] for row in state["shares"].values() if row["guest"] or name in row["read"] + row["write"])


def share_user_password(conf, raw):
    share_need_samba()
    password = share_password(raw.get("password"))
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        account = SHARE_PREFIX + name
        if not share_account(account):
            raise Refused("Brugerens konto mangler. Slet brugeren, og opret den igen.")
        share_set_password(account, password)
        if not state["users"][name]["enabled"]:
            run(["smbpasswd", "-d", account], timeout=60)
        share_close_for(state, name)
        return {}


def share_user_enable(conf, raw):
    share_need_samba()
    enabled = raw.get("enabled")
    if not isinstance(enabled, bool):
        raise Refused("Brugeren skal være til eller fra.")
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        if run(["smbpasswd", "-e" if enabled else "-d", SHARE_PREFIX + name], timeout=60)[0]:
            raise Refused("Samba kunne ikke ændre brugeren. Sæt en ny adgangskode, og prøv igen.")
        state["users"][name]["enabled"] = enabled
        share_save(state)
        if not enabled:
            share_close_for(state, name)
        return {}


def share_user_remove(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        share_delete_account(SHARE_PREFIX + name)  # first: whatever happens next, this login is gone
        share_close_for(state, name)
        del state["users"][name]
        for row in state["shares"].values():
            row["read"] = [u for u in row["read"] if u != name]
            row["write"] = [u for u in row["write"] if u != name]
        share_save(state)
        warning = share_apply(conf, state)
        empty = sorted(r["name"] for r in state["shares"].values() if not (r["read"] or r["write"] or r["guest"]))
        return share_reply(warning, no_access=empty)


SHARE_ACTIONS = {"add": share_add, "edit": share_edit, "remove": share_remove, "get": share_get,
                 "rights": lambda conf, raw: share_job(conf, "share-rights", raw),
                 "empty": lambda conf, raw: share_job(conf, "share-empty", raw),
                 "user-add": share_user_add, "user-password": share_user_password,
                 "user-enable": share_user_enable, "user-remove": share_user_remove}


def share_command(conf, args):
    what = args[1] if len(args) == 2 else ""
    if what == "status":
        return share_overview(conf)
    if what == "setup":
        return share_setup(conf)
    if what == "watch":
        return share_watch(conf)
    if what not in SHARE_ACTIONS:
        raise Refused("Ukendt handling")
    raw = read_stdin()
    if not isinstance(raw, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return SHARE_ACTIONS[what](conf, raw)


HANDLERS["share"] = share_command
WORK["share-rights"] = share_work_rights
WORK["share-empty"] = share_work_empty
AT_BOOT.append(share_at_boot)
DRIVE_BACK.append(share_drive_back)
AFTER_FEATURE.append(share_after_feature)


# ---- rootsrc/66_files.py
# Files: only the shared folders and "filer/" on each place. Root does no more than open a root folder; every file is then
# touched as kw-files:kw-share, relative to that open folder and never through a link.
FILE_USER = "kw-files"
FILE_GROUP = "kw-share"
FILE_FOLDER = "filer"
FILE_TRASH = "Papirkurv"  # one at the top of each root, the same as Samba's recycle bin; mirrors where things came from
FILE_HIDDEN = ".kw-"
FILE_STAGING = ".kw-upload"  # uploads are written here and get their real name only when complete
FILE_UPLOAD_PART = ".kw-upload-"
FILE_COPY_PART = ".kw-part-"
FILE_JOBS = ("file-copy", "file-move", "file-delete")
FILE_STDIN, FILE_STDOUT = 0, 1
FILE_CHUNK = 1024 * 1024
FILE_MAX_UPLOAD = 50 * 1000 ** 3
FILE_CHECK_BYTES = 256 * 1024 * 1024  # how often the free space is looked at while writing
FILE_MAX_PATH = 2000
FILE_MAX_DEPTH = 100
FILE_MAX_ITEMS = 500
FILE_MAX_ZIP = 100
FILE_LIST_MAX = 5000
FILE_SEARCH_HITS = 500
FILE_SEARCH_SEEN = 200_000
FILE_SEARCH_SECONDS = 20
FILE_THUMB_BYTES = 25 * 1000 * 1000
FILE_SWEEP_AGE = 60
FILE_IMAGE_NAME = re.compile(r".*\.(png|jpe?g|gif|webp)", re.I | re.S)

FILE_NO_ROOT = "Mappen er ikke delt eller findes ikke længere. Genindlæs siden."
FILE_BAD_PATH = "Stien til filen er ikke gyldig."
FILE_BAD_NAME = "Navnet kan ikke bruges. Undgå skråstreg og meget lange navne."
FILE_BAD_REQUEST = "Forespørgslen om filer mangler oplysninger. Genindlæs siden og prøv igen."
FILE_GONE = "Filen eller mappen findes ikke længere. Genindlæs listen."
FILE_EXISTS = "Der findes allerede noget med det navn. Vælg et andet navn, eller flyt det gamle først."
FILE_LINK = "Genveje kan ikke åbnes eller følges."
FILE_SHARED = "Mappen er delt eller indeholder en delt mappe. Fjern delingen først."
FILE_INSIDE = "En mappe kan ikke lægges ind i sig selv."
FILE_SAME = "Filen ligger allerede i den mappe."
FILE_READONLY = "Ingen adgang til at skrive her. Filerne tilhører en anden bruger, eller drevet kan kun læses."
FILE_NO_ROOM = "Der er ikke plads nok på drevet. Der skal blive ved med at være ledig plads til reserven og systemet."
FILE_CUT = "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."
FILE_TOO_BIG = "Filen er større end 50 GB. Del den op, eller kopiér den over netværksdelingen."
FILE_TOO_DEEP = "Mapperne ligger for dybt inde i hinanden."
FILE_MOUNT = "Mappen er et andet drev, der er monteret her. Den kan ikke slettes."
FILE_OTHER_DRIVE = "Det ligger på et andet drev end papirkurven. Vælg Slet permanent."
FILE_NO_TRASH = "Papirkurven kan ikke bruges i denne mappe. Vælg Slet permanent."
FILE_NOT_FILE = "Det er ikke en almindelig fil."
FILE_NO_THUMB = "Der kan ikke vises et lille billede af den fil."
FILE_NO_USER = "Brugeren til filer kunne ikke oprettes. Se systemets log."
FILE_DIED = "Filhandlingen blev afbrudt. Se systemets log, og prøv igen."
FILE_FOREIGN = "Mappen filer på stedet tilhører noget andet (fx en app med navnet filer). Flyt eller omdøb den først."
FILE_UNKNOWN_JOB = "Ukendt job."
FILE_LEFT = "Alt er kopieret, men noget blev også liggende, hvor det var: det blev ændret imens, eller må ikke slettes."
FILE_SKIPPED = "Særlige filer (fx forbindelser til programmer) blev sprunget over."


# ---------------------------------------------------------------- who we are and where we may go

def file_identity():
    """(uid, gid) every file is touched as. The user and the group are made the first time they are needed."""
    def group():
        try:
            return grp.getgrnam(FILE_GROUP).gr_gid
        except KeyError:
            return None

    def user():
        try:
            return pwd.getpwnam(FILE_USER).pw_uid
        except KeyError:
            return None

    gid = group()
    if gid is None:
        run(["groupadd", "--system", FILE_GROUP])
        gid = group()
    uid = user()
    if uid is None and gid is not None:
        run(["useradd", "--system", "--gid", FILE_GROUP, "--no-create-home", "--home-dir", "/nonexistent",
             "--shell", "/usr/sbin/nologin", FILE_USER])
        uid = user()
    if not uid or not gid:  # also never root
        raise Refused(FILE_NO_USER)
    return uid, gid


def file_drop(identity=None):
    """Gives up root for good. Fails closed: nothing is touched unless the process is exactly the files user."""
    uid, gid = identity or file_identity()
    try:
        if os.geteuid() == 0:
            os.setgroups([gid])
            os.setgid(gid)
            os.setuid(uid)
    except OSError:
        raise Refused(FILE_NO_USER) from None
    if os.geteuid() != uid or os.geteuid() == 0:
        raise Refused(FILE_NO_USER)
    os.umask(0o007)


def file_error(exc):
    return {errno.ENOSPC: "Disken er fuld. Slet noget, eller vælg et andet sted.",
            errno.EDQUOT: "Disken er fuld. Slet noget, eller vælg et andet sted.",
            errno.EACCES: FILE_READONLY, errno.EPERM: FILE_READONLY, errno.EROFS: FILE_READONLY,
            errno.ENOENT: FILE_GONE, errno.EEXIST: FILE_EXISTS, errno.ENOTEMPTY: FILE_EXISTS,
            errno.ELOOP: FILE_LINK, errno.ENAMETOOLONG: FILE_BAD_NAME, errno.EINVAL: "Navnet kan ikke bruges på det drev.",
            errno.EXDEV: "Det ligger på to forskellige drev. Kopiér det i stedet, og slet originalen bagefter.", errno.EFBIG: "Filen er for stor til drevets filsystem.",
            errno.EIO: "Drevet gav en læse- eller skrivefejl. Tjek det under Drev.",
            errno.EBUSY: "Mappen er i brug. Prøv igen om lidt."}.get(exc.errno, "Filhandlingen lykkedes ikke.")


@contextlib.contextmanager
def file_errors():
    try:
        yield
    except OSError as exc:
        raise Refused(file_error(exc)) from None


def file_as_user(work, on_progress=None):
    """work(report) in a child that is no longer root; returns what it returns. The parent stays root (job files)."""
    identity = file_identity()
    reader, writer = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(reader)

            def send(message):
                file_write(writer, (json.dumps(message) + "\n").encode("ascii"))

            try:
                file_drop(identity)
                send({"done": work(lambda progress: send({"progress": progress}))})
            except Refused as exc:
                send({"refused": str(exc)})
            except OSError as exc:
                send({"refused": file_error(exc)})
            except BaseException:
                print(traceback.format_exc(), file=sys.stderr, flush=True)
                send({"refused": FILE_DIED})
        finally:
            os._exit(0)
    os.close(writer)
    last = None
    try:
        with os.fdopen(reader, "rb") as fh:
            for line in fh:
                try:
                    message = json.loads(line)
                except ValueError:  # cut off: the child was killed
                    break
                if "progress" not in message:
                    last = message
                elif on_progress:
                    on_progress(message["progress"])
    finally:
        os.waitpid(pid, 0)
    if last is None:
        raise Refused(FILE_DIED)
    if "refused" in last:
        raise Refused(last["refused"])
    return last["done"]


def file_share_roots(conf):
    """[{id, name, path, time_machine, deny}] of the folders that are shared now, from share_folders() of the shares
    module when it is there. deny: Warden's own top folders in a share of a whole drive."""
    source = globals().get("share_folders")
    if not callable(source):
        return []
    try:
        rows, found = source(conf), []
        for row in rows:
            name, path = row.get("name"), row.get("path")
            if isinstance(name, str) and name and isinstance(path, str):
                own = globals().get("share_warden_folders")
                found.append({"id": name, "name": name, "path": path, "time_machine": row.get("time_machine") is True,
                              "deny": set(own()) if row.get("folder") == "/" and callable(own) else set()})
        return found
    except Exception:  # a broken share list must not take the places' files with it
        print(traceback.format_exc(), file=sys.stderr)
        return []


def file_share_place(conf, path):
    """The place a shared folder lies in, or None when it may not be opened."""
    if not path.startswith("/") or "\0" in path or os.path.normpath(path) != path or protected_path(path):
        return None
    homes = [p for p in conf["places"] if path_inside(path, p["path"])]
    if not homes:
        return None
    place = max(homes, key=lambda p: len(p["path"]))
    rest = path[len(place["path"]):].strip("/")
    if rest.startswith(".") or (place["path"] == DATA and not rest):  # app backups and removed data
        return None
    return place


def file_roots(conf):
    rows = []
    for share in file_share_roots(conf):
        place = file_share_place(conf, share["path"])
        if place:
            rows.append({"id": "share:" + share["id"], "name": share["name"], "path": share["path"], "kind": "share",
                         "place": place["id"], "spare": place["min_free_gb"], "deny": share["deny"],
                         "time_machine": share["time_machine"]})
    for place in conf["places"]:
        rows.append({"id": "place:" + place["id"], "name": place["name"], "path": os.path.join(place["path"], FILE_FOLDER),
                     "kind": "place", "place": place["id"], "spare": place["min_free_gb"], "deny": set(),
                     "time_machine": False})
    extra = globals().get("net_file_roots")  # network drives (72_netdrives)
    return rows + (extra(conf) if callable(extra) else [])


def file_make_folder(conf, row):
    """<place>/filer, made by root. A place is only root's to write in, so nobody can swap it under our feet."""
    path = row["path"]
    app = read_spec(FILE_FOLDER)
    if app and (app.get("place") or "system") == row["place"]:
        raise Refused(FILE_FOREIGN)
    if os.path.dirname(path) == DATA:
        data_root()
    _uid, gid = file_identity()
    passing = 0  # "others may pass through", which the shares module sets where Samba needs it, is kept
    try:
        os.mkdir(path, 0o770)
    except FileExistsError:
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, ROOT_UID):
            raise Refused(FILE_FOREIGN) from None
        if info.st_gid == gid and info.st_mode & 0o2770 == 0o2770 and not info.st_mode & 0o006:
            return
        passing = info.st_mode & 0o001
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for change in (lambda: os.fchown(fd, -1, gid), lambda: os.fchmod(fd, 0o2770 | passing)):
            try:
                change()
            except OSError:  # exfat and ntfs: the mount options decide who may write
                pass
    finally:
        os.close(fd)


def file_root(conf, rid, make=True, rows=None):
    """(row, open folder) of one root. Call it as root; everything below is done relative to the folder."""
    row = next((r for r in (file_roots(conf) if rows is None else rows) if r["id"] == rid), None)
    if not row:
        raise Refused(FILE_NO_ROOT)
    path = row["path"]
    with file_errors():
        if row.get("gate"):  # a network drive: refused within seconds when the other machine does not answer
            row["gate"]()
        if protected_path(path):
            raise Refused(FILE_NO_ROOT)
        if row["kind"] == "place" and make:
            file_make_folder(conf, row)
        return row, open_dir("/", *path.strip("/").split("/"))


# ---------------------------------------------------------------- names and folders

def file_text_ok(text):
    return not any(c == "\0" or "\ud800" <= c <= "\udfff" for c in text)


def file_parts(path, allow_empty=True, row=None):
    """The names of a path below a root. No "..", nothing of ours, nothing that is not text."""
    if path in (None, "", "/") and allow_empty:
        return []
    if not isinstance(path, str) or not file_text_ok(path) or len(path.encode()) > FILE_MAX_PATH:
        raise Refused(FILE_BAD_PATH)
    parts = path.strip("/").split("/")
    if len(parts) > FILE_MAX_DEPTH or any(p in ("", ".", "..") or len(p.encode()) > 255 or p.startswith(FILE_HIDDEN)
                                          for p in parts) \
            or parts[0] == FILE_TRASH or (row and parts[0] in row["deny"]):
        raise Refused(FILE_BAD_PATH)
    return parts


def file_name(name, row=None, parts=()):
    """A name a new file or folder may get in parts of a root."""
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or not file_text_ok(name) \
            or any(ord(c) < 32 or ord(c) == 127 for c in name) or len(name.encode()) > 255 \
            or name.startswith(FILE_HIDDEN) or (not parts and (name == FILE_TRASH or (row and name in row["deny"]))):
        raise Refused(FILE_BAD_NAME)
    return name


def file_show(name):
    """A name as it can be sent on: bytes that are not UTF-8 become question marks."""
    return name.encode("utf-8", "replace").decode("utf-8")


def file_dir(fd, name):
    try:
        return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Refused(FILE_LINK if stat.S_ISLNK(file_stat(fd, name).st_mode) else FILE_GONE) from None
        raise


def file_stat(fd, name):
    return os.stat(name, dir_fd=fd, follow_symlinks=False)


def file_exists(fd, name):
    try:
        file_stat(fd, name)
        return True
    except FileNotFoundError:
        return False


def file_open(fd, parts, create=False):
    """A new open folder for parts below fd."""
    current = os.dup(fd)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o770, dir_fd=current)
                except FileExistsError:
                    if not stat.S_ISDIR(file_stat(current, part).st_mode):
                        raise Refused(FILE_EXISTS) from None
            below = file_dir(current, part)
            os.close(current)
            current = below
        return current
    except BaseException:
        os.close(current)
        raise


def file_numbered(name, number_, is_dir):
    stem, ext = (name, "") if is_dir else os.path.splitext(name)
    tail = f" ({number_}){ext}"
    while stem and len((stem + tail).encode("utf-8", "surrogateescape")) > 255:
        stem = stem[:-1]
    return stem + tail


def file_rename_new(sfd, sname, dfd, dname):
    """A rename that never replaces anything (FileExistsError). The name is first reserved, so this works on every drive."""
    info = file_stat(sfd, sname)
    try:
        there = file_stat(dfd, dname)
    except FileNotFoundError:
        there = None
    if there is not None:
        if os.path.samestat(info, there) and sname != dname and sname.casefold() == dname.casefold():
            os.rename(sname, dname, src_dir_fd=sfd, dst_dir_fd=dfd)  # only the case changes on exfat or ntfs
            return
        raise FileExistsError(errno.EEXIST, "exists", dname)
    folder = stat.S_ISDIR(info.st_mode)
    if folder:
        os.mkdir(dname, 0o700, dir_fd=dfd)
    else:
        os.close(os.open(dname, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd))
    try:
        os.rename(sname, dname, src_dir_fd=sfd, dst_dir_fd=dfd)
    except BaseException:
        try:
            (os.rmdir if folder else os.unlink)(dname, dir_fd=dfd)
        except OSError:
            pass
        raise


def file_place_new(sfd, sname, dfd, name):
    """Like file_rename_new, but takes "name (2)" and so on when the name is taken. Returns the name it got."""
    is_dir = stat.S_ISDIR(file_stat(sfd, sname).st_mode)
    for number_ in range(1, 1000):
        candidate = name if number_ == 1 else file_numbered(name, number_, is_dir)
        try:
            file_rename_new(sfd, sname, dfd, candidate)
            return candidate
        except FileExistsError:
            continue
    raise Refused(FILE_EXISTS)


def file_merge(sfd, sname, dfd, name, depth=0):
    """Moves into a folder tree: folders that are there already are merged, files get a number. Used for the trash."""
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    try:
        file_rename_new(sfd, sname, dfd, name)
        return name
    except FileExistsError:
        pass
    if not (stat.S_ISDIR(file_stat(sfd, sname).st_mode) and stat.S_ISDIR(file_stat(dfd, name).st_mode)):
        return file_place_new(sfd, sname, dfd, name)
    source = file_dir(sfd, sname)
    try:
        target = file_dir(dfd, name)
        try:
            for child in os.listdir(source):
                file_merge(source, child, target, child, depth + 1)
        finally:
            os.close(target)
    finally:
        os.close(source)
    os.rmdir(sname, dir_fd=sfd)
    return name


def file_remove(fd, name, dev=None, depth=0):
    """Deletes for good, without following links and without going into another drive."""
    info = file_stat(fd, name)
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(name, dir_fd=fd)
        return
    if info.st_dev != (os.fstat(fd).st_dev if dev is None else dev):
        raise Refused(FILE_MOUNT)
    if depth > FILE_MAX_DEPTH * 2:
        raise Refused(FILE_TOO_DEEP)
    inner = file_dir(fd, name)
    try:
        for child in os.listdir(inner):
            file_remove(inner, child, info.st_dev, depth + 1)
    finally:
        os.close(inner)
    os.rmdir(name, dir_fd=fd)


def file_discard(fd, name):
    if file_exists(fd, name):
        file_remove(fd, name)


def file_write(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def file_free(fd):
    info = os.fstatvfs(fd)
    return info.f_bavail * info.f_frsize


def file_guard(conf, row, items):
    """A folder that is (or holds) a shared folder or a place's "filer" is not moved, renamed or deleted from outside.
    That also goes for a share that is not on the network right now."""
    others = [other["path"] for other in file_roots(conf)]
    used = globals().get("share_uses")
    for parts in items:
        path = os.path.join(row["path"], *parts)
        try:
            names = used(conf, path) if callable(used) else []
        except Refused:  # the list of shares is damaged: only what is known can be protected
            names = []
        if names or any(path_inside(other, path) for other in others):
            raise Refused(FILE_SHARED)


# ---------------------------------------------------------------- uploads left behind

def file_sweep(fd):
    """Removes half uploads nobody is writing any more (their writer holds a lock while it lives)."""
    for name in os.listdir(fd):
        if not name.startswith(FILE_UPLOAD_PART):
            continue
        try:
            part = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except OSError:
            continue
        try:
            info = os.fstat(part)
            if stat.S_ISREG(info.st_mode) and time.time() - info.st_mtime >= FILE_SWEEP_AGE:
                fcntl.flock(part, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.unlink(name, dir_fd=fd)
        except OSError:
            pass
        finally:
            os.close(part)


def file_active_jobs():
    return {j["id"] for j in all_jobs() if j.get("state") in ("queued", "running")}


def file_sweep_copies(fd, active):
    """Removes hidden half copies that belong to no job that is queued or running."""
    for name in os.listdir(fd):
        jid = name[len(FILE_COPY_PART):]
        if not name.startswith(FILE_COPY_PART) or not JOB_ID.fullmatch(jid) or jid in active:
            continue
        try:
            if time.time() - file_stat(fd, name).st_ctime >= FILE_SWEEP_AGE:
                file_remove(fd, name)
        except (OSError, Refused):
            pass


def file_sweep_root(fd):
    try:
        staging = file_dir(fd, FILE_STAGING)
    except (OSError, Refused):
        return
    try:
        file_sweep(staging)
    finally:
        os.close(staging)


def file_boot(conf):
    try:
        pwd.getpwnam(FILE_USER)
    except KeyError:  # files were never used here
        return
    for row in file_roots(conf):
        if row.get("gate"):  # a network drive is not woken at start-up
            continue
        try:
            _row, fd = file_root(conf, row["id"], make=False)
        except (Refused, OSError):
            continue
        try:
            file_as_user(lambda report, fd=fd: file_sweep_root(fd))
        except (Refused, OSError):
            pass
        finally:
            os.close(fd)


# ---------------------------------------------------------------- reading

def file_rows(conf):
    """Every root with its free space; one that cannot be opened says why."""
    opened, rows, known = [], [], file_roots(conf)
    for row in known:
        entry = {k: row[k] for k in ("id", "name", "kind", "place", "time_machine")}
        try:
            opened.append((entry, file_root(conf, row["id"], rows=known)[1]))
        except (Refused, OSError) as exc:
            entry["error"] = str(exc) if isinstance(exc, Refused) else file_error(exc)
        rows.append(entry)

    def look(report):
        found = []
        for _entry, fd in opened:
            try:
                info = os.fstatvfs(fd)
                found.append({"free_gb": round(info.f_bavail * info.f_frsize / 1e9, 1),
                              "total_gb": round(info.f_blocks * info.f_frsize / 1e9, 1),
                              "writable": os.access(".", os.W_OK | os.X_OK, dir_fd=fd)})
            except OSError as exc:
                found.append({"error": file_error(exc)})
        return found

    if opened:
        for (entry, fd), extra in zip(opened, file_as_user(look)):
            entry.update(extra)
            os.close(fd)
    return {"roots": rows}


def file_area(fd, spec_parts, trash):
    """The open folder of parts below the root, or below its trash."""
    if not trash:
        return file_open(fd, spec_parts)
    if not spec_parts and not file_exists(fd, FILE_TRASH):
        return None  # an empty trash
    return file_open(fd, [FILE_TRASH, *spec_parts])


def file_entry(fd, name):
    info = file_stat(fd, name)
    is_dir, regular = stat.S_ISDIR(info.st_mode), stat.S_ISREG(info.st_mode)
    row = {"name": file_show(name), "dir": is_dir, "size": info.st_size if regular else None, "mtime": int(info.st_mtime)}
    if stat.S_ISLNK(info.st_mode):
        row["link"] = True
    elif not is_dir and not regular:
        row["other"] = True
    if name.startswith("."):
        row["hidden"] = True
    if row["name"] != name:
        row["unusable"] = True  # not UTF-8: it can only be handled together with its folder
    if regular and FILE_IMAGE_NAME.fullmatch(name) and info.st_size <= FILE_THUMB_BYTES:
        row["image"] = True
    return row, info


def file_list(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    trash = spec.get("trash") is True
    parts = file_parts(spec.get("path"), row=row)
    shared = {other["path"] for other in file_roots(conf)}
    base = os.path.join(row["path"], *parts)
    active = file_active_jobs()

    def look(report):
        folder = file_area(fd, parts, trash)
        entries = []
        if folder is not None:
            file_sweep_root(fd)
            file_sweep(folder)
            file_sweep_copies(folder, active)
            for name in os.listdir(folder):
                if name.startswith(FILE_HIDDEN) or (not trash and not parts and (name == FILE_TRASH or name in row["deny"])):
                    continue
                try:
                    entry, info = file_entry(folder, name)
                except FileNotFoundError:
                    continue
                if trash:
                    entry["deleted"] = int(info.st_ctime)
                elif entry["dir"] and any(path_inside(other, os.path.join(base, name)) for other in shared):
                    entry["shared"] = True
                entries.append(entry)
        entries.sort(key=lambda e: (not e["dir"], e["name"].casefold(), e["name"]))
        return {"entries": entries[:FILE_LIST_MAX], "total": len(entries), "truncated": len(entries) > FILE_LIST_MAX,
                "writable": os.access(".", os.W_OK | os.X_OK, dir_fd=fd if folder is None else folder),
                "free_gb": round(file_free(fd) / 1e9, 1)}

    try:
        found = file_as_user(look)
    finally:
        os.close(fd)
    return {"folder": {"root": row["id"], "name": row["name"], "path": "/".join(parts), "trash": trash, **found}}


def file_search(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), row=row)
    text = spec.get("q")
    if not isinstance(text, str) or not text.strip() or len(text) > 100 or not file_text_ok(text):
        os.close(fd)
        raise Refused("Skriv 1 til 100 tegn at søge efter.")
    wanted = text.strip().casefold()

    def look(report):
        hits, state = [], {"seen": 0, "truncated": False}
        deadline = time.monotonic() + FILE_SEARCH_SECONDS

        def walk(folder, below, depth):
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                return
            for name in names:
                if state["truncated"]:
                    return
                if name.startswith(FILE_HIDDEN) or (not below and (name == FILE_TRASH or name in row["deny"])):
                    continue
                state["seen"] += 1
                try:
                    info = file_stat(folder, name)
                except OSError:
                    continue
                is_dir = stat.S_ISDIR(info.st_mode)
                if wanted in name.casefold():
                    hits.append({"path": file_show("/".join([*below, name])), "name": file_show(name), "dir": is_dir,
                                 "size": info.st_size if stat.S_ISREG(info.st_mode) else None, "mtime": int(info.st_mtime)})
                if len(hits) >= FILE_SEARCH_HITS or state["seen"] >= FILE_SEARCH_SEEN or time.monotonic() > deadline:
                    state["truncated"] = True
                elif is_dir and depth < FILE_MAX_DEPTH:
                    try:
                        inner = file_dir(folder, name)
                    except (OSError, Refused):
                        continue
                    try:
                        walk(inner, [*below, name], depth + 1)
                    finally:
                        os.close(inner)

        start = file_open(fd, parts)
        walk(start, parts, 0)
        return {"hits": hits, "truncated": state["truncated"]}

    try:
        found = file_as_user(look)
    finally:
        os.close(fd)
    return {"search": {"root": row["id"], "path": "/".join(parts), "q": text.strip(), **found}}


# ---------------------------------------------------------------- changes that are done at once

def file_items(spec, row):
    """[[name, ...], ...] of the paths a request is about."""
    paths = spec.get("paths")
    if not isinstance(paths, list) or not 0 < len(paths) <= FILE_MAX_ITEMS:
        raise Refused(FILE_BAD_REQUEST)
    items = []
    for path in paths:
        parts = file_parts(path, allow_empty=False, row=row)
        if parts not in items:
            items.append(parts)
    # a folder and something in it: the folder is enough
    return [p for p in items if not any(o != p and p[:len(o)] == o for o in items)]


def file_mkdir(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), row=row)
    name = file_name(spec.get("name"), row, parts)

    def work(report):
        os.mkdir(name, 0o770, dir_fd=file_open(fd, parts))

    try:
        file_as_user(work)
    finally:
        os.close(fd)
    return {"made": {"name": name}}


def file_rename(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), allow_empty=False, row=row)
    name = file_name(spec.get("name"), row, parts[:-1])
    file_guard(conf, row, [parts])

    def work(report):
        folder = file_open(fd, parts[:-1])
        if name != parts[-1]:
            file_rename_new(folder, parts[-1], folder, name)
            os.fsync(folder)

    try:
        file_as_user(work)
    finally:
        os.close(fd)
    return {"renamed": {"name": name}}


def file_trash_folder(fd, parts):
    """The trash folder that mirrors parts; where a file is in the way of a folder's name, the folder gets a number."""
    try:
        os.mkdir(FILE_TRASH, 0o770, dir_fd=fd)
    except FileExistsError:
        pass
    except PermissionError:
        raise Refused(FILE_NO_TRASH) from None
    current = file_dir(fd, FILE_TRASH)
    if not os.access(".", os.W_OK | os.X_OK, dir_fd=current):
        os.close(current)
        raise Refused(FILE_NO_TRASH)
    for part in parts:
        for number_ in range(1, 100):
            candidate = part if number_ == 1 else file_numbered(part, number_, True)
            try:
                os.mkdir(candidate, 0o770, dir_fd=current)
            except FileExistsError:
                if not stat.S_ISDIR(file_stat(current, candidate).st_mode):
                    continue
            below = file_dir(current, candidate)
            os.close(current)
            current = below
            break
        else:
            raise Refused(FILE_EXISTS)
    return current


def file_to_trash(fd, parts):
    folder = file_open(fd, parts[:-1])
    try:
        if file_stat(folder, parts[-1]).st_dev != os.fstat(fd).st_dev:
            raise Refused(FILE_OTHER_DRIVE)
        if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
            raise Refused(FILE_READONLY)
        target = file_trash_folder(fd, parts[:-1])
        try:
            file_merge(folder, parts[-1], target, parts[-1])
            os.fsync(target)
        finally:
            os.close(target)
        os.fsync(folder)
    finally:
        os.close(folder)


def file_each(items, act):
    """Runs act on each; when one fails after others succeeded, the answer says how far it got."""
    done = 0
    for parts in items:
        try:
            with file_errors():
                act(parts)
        except Refused as exc:
            if not done:
                raise
            raise Refused(f"{exc} Antal, der nåede igennem før fejlen: {done}.") from None
        done += 1
    return done


def file_trash(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    file_guard(conf, row, items)
    try:
        done = file_as_user(lambda report: file_each(items, lambda parts: file_to_trash(fd, parts)))
    finally:
        os.close(fd)
    return {"deleted": done}


def file_restore(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)

    def back(parts):
        source = file_open(fd, [FILE_TRASH, *parts[:-1]])
        try:
            file_stat(source, parts[-1])
            target = file_open(fd, parts[:-1], create=True)
            try:
                file_merge(source, parts[-1], target, parts[-1])
                os.fsync(target)
            finally:
                os.close(target)
        finally:
            os.close(source)
        for length in range(len(parts) - 1, 0, -1):  # empty folders left in the trash
            above = file_open(fd, [FILE_TRASH, *parts[:length - 1]])
            try:
                os.rmdir(parts[length - 1], dir_fd=above)
            except OSError:
                break
            finally:
                os.close(above)

    try:
        done = file_as_user(lambda report: file_each(items, back))
    finally:
        os.close(fd)
    return {"restored": done}


def file_transfer_plan(conf, spec, move):
    """Checks a move or copy as far as it can without touching anything: (rows, open folders, items, destination)."""
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    to_row, to_fd = file_root(conf, spec.get("to_root") or spec.get("root"))
    target = file_parts(spec.get("to"), row=to_row)
    if move:
        file_guard(conf, row, items)
    for parts in items:
        if not target and (parts[-1] == FILE_TRASH or parts[-1] in to_row["deny"]):
            raise Refused(FILE_BAD_NAME)
        if path_inside(os.path.join(to_row["path"], *target), os.path.join(row["path"], *parts)):
            raise Refused(FILE_INSIDE)
    return row, fd, to_row, to_fd, items, target


def file_check_transfer(fd, to_fd, items, target, move):
    """As the files user: is everything there, writable and, for a move, free of name clashes? True: one drive."""
    dest = file_open(to_fd, target)
    if not os.access(".", os.W_OK | os.X_OK, dir_fd=dest):
        raise Refused(FILE_READONLY)
    same, names = True, set()
    for parts in items:
        folder = file_open(fd, parts[:-1])
        try:
            info = file_stat(folder, parts[-1])
            if move:
                if os.path.samestat(os.fstat(folder), os.fstat(dest)):
                    raise Refused(FILE_SAME)
                if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
                    raise Refused(FILE_READONLY)
                if file_exists(dest, parts[-1]) or parts[-1] in names:
                    raise Refused(FILE_EXISTS)
                names.add(parts[-1])
                same = same and info.st_dev == os.fstat(dest).st_dev
        finally:
            os.close(folder)
    return same


def file_label(items):
    return file_show(items[0][-1])[:80] + (f" (+{len(items) - 1})" if len(items) > 1 else "")


def file_move(conf, spec):
    """At once on one drive; between drives it becomes a job."""
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move=True)

    def work(report):
        if not file_check_transfer(fd, to_fd, items, target, True):
            return None
        dest = file_open(to_fd, target)

        def rename(parts):
            folder = file_open(fd, parts[:-1])
            try:
                file_rename_new(folder, parts[-1], dest, parts[-1])
                os.fsync(folder)
            finally:
                os.close(folder)

        done = file_each(items, rename)
        os.fsync(dest)
        return done

    try:
        done = file_as_user(work)
    finally:
        os.close(fd)
        os.close(to_fd)
    if done is None:
        return file_queue(conf, "file-move", spec.get("root"), items, to_row["id"], target)
    return {"moved": done}


def file_copy(conf, spec):
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move=False)
    try:
        file_as_user(lambda report: file_check_transfer(fd, to_fd, items, target, False))
    finally:
        os.close(fd)
        os.close(to_fd)
    return file_queue(conf, "file-copy", spec.get("root"), items, to_row["id"], target)


def file_queue(conf, what, root, items, to_root=None, target=None, trash=False):
    paths = None if items is None else ["/".join(p) for p in items]
    spec = {"root": root, "paths": paths, "to_root": to_root, "to": "/".join(target or []), "trash": trash}
    return queue_job(conf, "files", what, spec, label=file_label(items) if items else "Papirkurven",
                     files={"to_root": to_root, "to": spec["to"]})


def file_purge(conf, spec):
    """For good: from the trash, or straight from the folder."""
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    trash = spec.get("trash") is True
    if not trash:
        file_guard(conf, row, items)

    def check(report):
        for parts in items:
            file_stat(file_open(fd, ([FILE_TRASH] if trash else []) + parts[:-1]), parts[-1])

    try:
        file_as_user(check)
    finally:
        os.close(fd)
    return file_queue(conf, "file-delete", row["id"], items, trash=trash)


def file_empty(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    os.close(fd)
    return file_queue(conf, "file-delete", row["id"], None, trash=True)


# ---------------------------------------------------------------- jobs: copy, move between drives, delete for good

def file_measure(fd, name, depth=0):
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    info = file_stat(fd, name)
    if stat.S_ISREG(info.st_mode):
        return info.st_size
    if not stat.S_ISDIR(info.st_mode):
        return 0
    inner = file_dir(fd, name)
    try:
        return sum(file_measure(inner, child, depth + 1) for child in os.listdir(inner)
                   if not child.startswith(FILE_HIDDEN))
    finally:
        os.close(inner)


def file_key(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def file_progress_tick(state, force=False):
    if state["report"] and (force or time.monotonic() - state["told"] >= 2):
        state["told"] = time.monotonic()
        state["report"]({"done": state["done"], "total": state["total"]})


def file_copy_data(sfd, sname, dfd, dname, state):
    source = os.open(sname, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=sfd)
    try:
        info = os.fstat(source)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(FILE_NOT_FILE)
        os.set_blocking(source, True)
        out = os.open(dname, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660, dir_fd=dfd)
        try:
            while True:
                chunk = os.read(source, FILE_CHUNK)
                if not chunk:
                    break
                file_write(out, chunk)
                state["done"] += len(chunk)
                state["unchecked"] += len(chunk)
                if state["unchecked"] >= FILE_CHECK_BYTES:
                    state["unchecked"] = 0
                    if file_free(out) < state["spare"]:
                        raise Refused(FILE_NO_ROOM)
                file_progress_tick(state)
            file_keep(out, dfd, info)
            os.fsync(out)
        finally:
            os.close(out)
        if file_key(os.fstat(source)) == file_key(info):  # changed while we read it: a move leaves it where it is
            state["copied"].add(file_key(info))
    finally:
        os.close(source)


def file_keep(target, folder, info):
    """The folder's group and the old times on a copy, where the drive can."""
    for change in (lambda: os.fchown(target, -1, os.fstat(folder).st_gid),
                   lambda: os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns))):
        try:
            change()
        except OSError:
            pass


def file_copy_entry(sfd, sname, dfd, dname, state, depth=0):
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    info = file_stat(sfd, sname)
    if stat.S_ISDIR(info.st_mode):
        os.mkdir(dname, 0o770, dir_fd=dfd)
        source = file_dir(sfd, sname)
        try:
            target = file_dir(dfd, dname)
            try:
                for child in os.listdir(source):
                    if not child.startswith(FILE_HIDDEN):
                        file_copy_entry(source, child, target, child, state, depth + 1)
                file_keep(target, dfd, info)
                os.fsync(target)
            finally:
                os.close(target)
        finally:
            os.close(source)
    elif stat.S_ISREG(info.st_mode):
        file_copy_data(sfd, sname, dfd, dname, state)
    elif stat.S_ISLNK(info.st_mode):
        try:  # the link itself is copied, never what it points at
            os.symlink(os.readlink(sname, dir_fd=sfd), dname, dir_fd=dfd)
            state["copied"].add(file_key(info))
        except OSError:
            state["skipped"] += 1
    else:
        state["skipped"] += 1


def file_remove_copied(fd, name, copied, depth=0):
    """Deletes the source of a move, but only what is known to be at the destination. False: something stayed."""
    info = file_stat(fd, name)
    if not stat.S_ISDIR(info.st_mode):
        if file_key(info) not in copied:
            return False
        os.unlink(name, dir_fd=fd)
        return True
    if info.st_dev != os.fstat(fd).st_dev or depth > FILE_MAX_DEPTH:
        return False
    inner = file_dir(fd, name)
    try:
        everything = True
        for child in os.listdir(inner):
            try:
                everything = file_remove_copied(inner, child, copied, depth + 1) and everything
            except (OSError, Refused):
                everything = False
    finally:
        os.close(inner)
    if everything:
        os.rmdir(name, dir_fd=fd)
    return everything


def file_transfer(fd, to_fd, items, target, spare, jid, move, report):
    """Each item is built under a hidden name and renamed when it is whole. A source goes only after that is on the disk."""
    dest = file_open(to_fd, target)
    total = 0
    for parts in items:
        folder = file_open(fd, parts[:-1])
        try:
            total += file_measure(folder, parts[-1])
        finally:
            os.close(folder)
    if file_free(dest) - total < spare:
        raise Refused(FILE_NO_ROOM)
    state = {"done": 0, "total": total, "told": 0, "unchecked": 0, "spare": spare, "report": report, "copied": set(),
             "skipped": 0}
    part = FILE_COPY_PART + jid
    notes = []
    file_progress_tick(state, force=True)

    def one(parts):
        folder = file_open(fd, parts[:-1])
        try:
            name = parts[-1]
            if move and file_exists(dest, name):
                raise Refused(FILE_EXISTS)
            state["copied"], skipped = set(), state["skipped"]
            file_discard(dest, part)
            try:
                file_copy_entry(folder, name, dest, part, state)
                os.fsync(dest)
                file_place_new(dest, part, dest, name)
            except BaseException:
                try:
                    file_discard(dest, part)
                except (OSError, Refused):
                    pass
                raise
            os.fsync(dest)
            if state["skipped"] > skipped:
                notes.append(FILE_SKIPPED)
            if move:
                try:
                    gone = state["skipped"] == skipped and file_remove_copied(folder, name, state["copied"])
                except (OSError, Refused):
                    gone = False
                if not gone:
                    notes.append(FILE_LEFT)
                os.fsync(folder)
        finally:
            os.close(folder)

    file_each(items, one)
    file_progress_tick(state, force=True)
    return {"note": " ".join(dict.fromkeys(notes))}


def file_job_progress(job, doing):
    def update(progress):
        share = min(100, progress["done"] * 100 // progress["total"]) if progress["total"] else 0
        job.save(step=f"{doing} ({share} %)", done=progress["done"], total=progress["total"])
    return update


def work_file_transfer(conf, job, spec, move):
    if not spec:
        raise Refused(FILE_BAD_REQUEST)
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move)
    doing = "Flytter" if move else "Kopierer"
    job.step(doing)
    try:
        result = file_as_user(lambda report: file_transfer(fd, to_fd, items, target, to_row["spare"] * 1e9,
                                                           job.data["id"], move, report), file_job_progress(job, doing))
    except Refused:
        try:  # the child may have been killed before it could clear its half copy away
            file_as_user(lambda report: file_discard(file_open(to_fd, target), FILE_COPY_PART + job.data["id"]))
        except (Refused, OSError):
            pass
        raise
    finally:
        os.close(fd)
        os.close(to_fd)
    if result["note"]:
        job.say(result["note"])
        job.save(note=result["note"])


def work_file_copy(conf, job, spec):
    work_file_transfer(conf, job, spec, move=False)


def work_file_move(conf, job, spec):
    work_file_transfer(conf, job, spec, move=True)


def work_file_delete(conf, job, spec):
    if not spec:
        raise Refused(FILE_BAD_REQUEST)
    row, fd = file_root(conf, spec.get("root"))
    trash = spec.get("trash") is True
    items = None if spec.get("paths") is None and trash else file_items(spec, row)
    if not trash:
        file_guard(conf, row, items)
    job.step("Sletter")

    def work(report):
        if items is None:
            if not file_exists(fd, FILE_TRASH):
                return 0
            bin_ = file_dir(fd, FILE_TRASH)
            return file_each([[name] for name in os.listdir(bin_)], lambda parts: file_remove(bin_, parts[0]))

        def gone(parts):
            folder = file_open(fd, ([FILE_TRASH] if trash else []) + parts[:-1])
            try:
                file_remove(folder, parts[-1])
                os.fsync(folder)
            finally:
                os.close(folder)

        return file_each(items, gone)

    try:
        file_as_user(work)
    finally:
        os.close(fd)


def recover_file_job(job, text):
    job["error"] = text
    save_job(job)


def recover_file_transfer(conf, job):
    """A dead copy or move leaves only its hidden part; no source is ever touched here."""
    moved = job.get("what") == "file-move"
    recover_file_job(job, "Flytningen blev afbrudt. Intet er tabt: det, der ikke nåede over, ligger, hvor det var."
                     if moved else "Kopieringen blev afbrudt. De halve filer er ryddet væk; start den igen.")
    info = job.get("files") or {}
    if not info.get("to_root") or not JOB_ID.fullmatch(str(job.get("id"))):
        return
    _row, fd = file_root(conf, info["to_root"], make=False)
    try:
        target = file_parts(info.get("to"), row=_row)
        file_as_user(lambda report: file_discard(file_open(fd, target), FILE_COPY_PART + job["id"]))
    finally:
        os.close(fd)


def recover_file_delete(conf, job):
    recover_file_job(job, "Sletningen blev afbrudt. Noget kan ligge der endnu; slet det igen.")


def file_job_row(job):
    return {k: job.get(k) for k in ("id", "what", "label", "state", "step", "error", "note", "done", "total", "started",
                                    "finished")}


def file_job_list(conf):
    settle_app(conf, "files", False)
    return {"jobs": [file_job_row(j) for j in all_jobs() if j.get("what") in FILE_JOBS][:20]}


def file_job_one(conf, jid):
    settle_app(conf, "files", False)
    job = read_job(jid)
    if job.get("what") not in FILE_JOBS:
        raise Refused(FILE_UNKNOWN_JOB)
    return {"job": file_job_row(job)}


def file_job_cancel(conf, jid):
    job = read_job(jid)
    if job.get("what") not in FILE_JOBS:
        raise Refused(FILE_UNKNOWN_JOB)
    if job.get("state") not in ("queued", "running"):
        raise Refused("Jobbet er allerede færdigt.")
    run(["systemctl", "stop", f"kiosk-warden-job-{jid}.service"], timeout=60)
    with Lock("files", 10) as lock:
        if not lock.got:
            raise Refused("Jobbet kunne ikke stoppes. Prøv igen om lidt.")
        job = read_job(jid)
        if job.get("state") in ("queued", "running"):
            job.update(state="failed", finished=now())
            try:
                recover_other(conf, job)
                job["error"] = "Afbrudt."
            except Refused as exc:
                job["error"] = f"Afbrudt. Oprydning: {exc}"
            save_job(job)
    return {"cancelled": True}


# ---------------------------------------------------------------- streams: download, zip, upload

def file_line(**data):
    file_write(FILE_STDOUT, (json.dumps(data) + "\n").encode("ascii"))


def file_image_type(head):
    for start, kind in ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"),
                        (b"GIF89a", "image/gif")):
        if head.startswith(start):
            return kind
    return "image/webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else "application/octet-stream"


def file_download(conf, rid, path, area, thumb):
    """One regular file. After the first line nothing else may reach standard output, so every failure ends with exit 3."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, allow_empty=False, row=row)
    file_drop()
    with file_errors():
        folder = file_open(fd, ([FILE_TRASH] if area == "trash" else []) + parts[:-1])
        if stat.S_ISLNK(file_stat(folder, parts[-1]).st_mode):
            raise Refused(FILE_LINK)
        source = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        info = os.fstat(source)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(FILE_NOT_FILE)
        os.set_blocking(source, True)
        kind = file_image_type(os.pread(source, 16, 0))
    if thumb == "thumb" and (not kind.startswith("image/") or info.st_size > FILE_THUMB_BYTES):
        raise Refused(FILE_NO_THUMB)
    file_line(ok=True, name=file_show(parts[-1]), size=info.st_size, type=kind)
    try:
        left = info.st_size
        while left:
            chunk = os.read(source, min(FILE_CHUNK, left))
            if not chunk:
                break  # the file got shorter: the browser notices that bytes are missing
            file_write(FILE_STDOUT, chunk)
            left -= len(chunk)
    except BaseException:
        sys.exit(3)
    finally:
        os.close(source)


def file_zip_add(archive, fd, name, inside, depth=0):
    info = file_stat(fd, name)
    if stat.S_ISDIR(info.st_mode):
        if depth > FILE_MAX_DEPTH:
            raise Refused(FILE_TOO_DEEP)
        inner = file_dir(fd, name)
        try:
            names = [n for n in os.listdir(inner) if not n.startswith(FILE_HIDDEN)]
            if not names:
                archive.writestr(zipfile.ZipInfo(file_show(inside) + "/"), b"")
            for child in sorted(names):
                file_zip_add(archive, inner, child, f"{inside}/{child}", depth + 1)
        finally:
            os.close(inner)
    elif stat.S_ISREG(info.st_mode):
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            if not stat.S_ISREG(os.fstat(source).st_mode):
                return
            os.set_blocking(source, True)
            when = time.localtime(min(max(info.st_mtime, 315619200), 4102444800))[:6]
            entry = zipfile.ZipInfo(file_show(inside), when)
            entry.compress_type = zipfile.ZIP_DEFLATED
            with archive.open(entry, "w", force_zip64=True) as out:
                while True:
                    chunk = os.read(source, FILE_CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
        finally:
            os.close(source)


def file_zip(conf, rid, path, area, names):
    """Several files or whole folders as one zip, made while it is sent."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, row=row)
    if not 0 < len(names) <= FILE_MAX_ZIP:
        raise Refused(FILE_BAD_REQUEST)
    if any("/" in name or not name for name in names):
        raise Refused(FILE_BAD_PATH)
    wanted = [file_parts("/".join([*parts, name]), allow_empty=False, row=row)[-1] for name in names]
    wanted = list(dict.fromkeys(wanted))
    file_drop()
    with file_errors():
        folder = file_open(fd, ([FILE_TRASH] if area == "trash" else []) + parts)
        for name in wanted:
            file_stat(folder, name)
    title = wanted[0] if len(wanted) == 1 else (parts[-1] if parts else "filer")
    file_line(ok=True, name=file_show(title) + ".zip", size=None, type="application/zip")
    archive = None
    try:
        with os.fdopen(FILE_STDOUT, "wb", closefd=False) as out:
            archive = zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1)
            for name in wanted:
                file_zip_add(archive, folder, name, name)
            archive.close()
    except BaseException:
        print(traceback.format_exc(), file=sys.stderr)
        if archive:
            archive.fp = None  # a broken zip must not get its table of contents later
        sys.exit(3)


def file_link_new(sfd, part, dfd, name):
    """Gives a finished upload its name without ever replacing anything. Returns the name."""
    for number_ in range(1, 1000):
        candidate = name if number_ == 1 else file_numbered(name, number_, False)
        try:
            try:
                os.link(part, candidate, src_dir_fd=sfd, dst_dir_fd=dfd, follow_symlinks=False)
            except FileExistsError:
                raise
            except OSError as exc:
                if exc.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK, errno.EACCES):
                    raise
                file_rename_new(sfd, part, dfd, candidate)  # exfat and ntfs have no hard links
            return candidate
        except FileExistsError:
            continue
    raise Refused(FILE_EXISTS)


def file_upload(conf, rid, path, name, size, mode):
    """Exactly size bytes from standard input. The real name appears only when all of them are safely on the disk."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, row=row)
    name = file_name(name, row, parts)
    if not (size.isascii() and size.isdigit() and len(size) < 16) or mode not in ("keep", "replace"):
        raise Refused(FILE_BAD_REQUEST)
    size, spare = int(size), row["spare"] * 1e9
    if size > FILE_MAX_UPLOAD:
        raise Refused(FILE_TOO_BIG)
    shared = mode == "replace" and any(path_inside(o["path"], os.path.join(row["path"], *parts, name))
                                       for o in file_roots(conf))
    file_drop()
    with file_errors():
        folder = file_open(fd, parts)
        file_sweep_root(fd)
        file_sweep(folder)
        if mode == "replace" and file_exists(folder, name) and (shared or stat.S_ISDIR(file_stat(folder, name).st_mode)):
            raise Refused(FILE_EXISTS)
        if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
            raise Refused(FILE_READONLY)
        if file_free(folder) - size < spare:
            raise Refused(FILE_NO_ROOM)
        staging = folder
        try:
            os.mkdir(FILE_STAGING, 0o700, dir_fd=fd)
        except OSError:
            pass
        try:
            own = file_dir(fd, FILE_STAGING)
            if os.fstat(own).st_dev == os.fstat(folder).st_dev and os.access(".", os.W_OK | os.X_OK, dir_fd=own):
                staging = own
        except (OSError, Refused):
            pass
        part = FILE_UPLOAD_PART + secrets.token_hex(8)
        out = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660, dir_fd=staging)
        try:
            fcntl.flock(out, fcntl.LOCK_EX)
            left, unchecked = size, 0
            while left:
                chunk = os.read(FILE_STDIN, min(FILE_CHUNK, left))
                if not chunk:
                    raise Refused(FILE_CUT)
                file_write(out, chunk)
                left -= len(chunk)
                unchecked += len(chunk)
                if unchecked >= FILE_CHECK_BYTES:
                    unchecked = 0
                    if file_free(out) < spare:
                        raise Refused(FILE_NO_ROOM)
            try:
                os.fchown(out, -1, os.fstat(folder).st_gid)
            except OSError:
                pass
            os.fsync(out)
            if mode == "replace" and file_exists(folder, name):
                file_to_trash(fd, [*parts, name])  # the old one can be fetched back
            final = file_link_new(staging, part, folder, name)
            os.fsync(folder)
        finally:
            try:
                os.unlink(part, dir_fd=staging)
            except OSError:
                pass
            os.close(out)
    return {"file": {"name": final, "size": size}}


# ---------------------------------------------------------------- the commands

FILE_REQUESTS = {"list": file_list, "search": file_search, "mkdir": file_mkdir, "rename": file_rename, "move": file_move,
                 "copy": file_copy, "delete": file_trash, "restore": file_restore, "purge": file_purge,
                 "empty": file_empty}


def file_command(conf, args):
    verb = args[1] if len(args) > 1 else ""
    if verb == "download" and len(args) == 6:
        return file_download(conf, *args[2:])
    if verb == "zip" and len(args) >= 6:
        return file_zip(conf, args[2], args[3], args[4], args[5:])
    if verb == "upload" and len(args) == 7:
        return file_upload(conf, *args[2:])
    if verb == "roots" and len(args) == 2:
        return file_rows(conf)
    if verb == "jobs" and len(args) == 2:
        return file_job_list(conf)
    if verb in ("job", "cancel") and len(args) == 3 and JOB_ID.fullmatch(args[2]):
        return (file_job_one if verb == "job" else file_job_cancel)(conf, args[2])
    if verb in FILE_REQUESTS and len(args) == 2:
        spec = read_stdin()
        if not isinstance(spec, dict) or not isinstance(spec.get("root"), str):
            raise Refused(FILE_BAD_REQUEST)
        with file_errors():
            return FILE_REQUESTS[verb](conf, spec)
    raise Refused("Ukendt handling.")


HANDLERS["files"] = file_command
WORK["file-copy"] = work_file_copy
WORK["file-move"] = work_file_move
WORK["file-delete"] = work_file_delete
RECOVER["file-copy"] = recover_file_transfer
RECOVER["file-move"] = recover_file_transfer
RECOVER["file-delete"] = recover_file_delete
AT_BOOT.append(file_boot)


# ---- rootsrc/67_vms.py
# Virtual machines. Only libvirt domains "kw-<id>" with our record in VM_SPECS and the same uuid are ever changed. The
# reserve's machine is plain qemu, not libvirt's, and is never looked at. The host's network is never changed.
VM_URI = "qemu:///system"
VM_SPECS = "/etc/kiosk-warden/vms"
VM_SYSTEM = "/srv/kiosk-vm"  # the system disk's machine folder: DATA stays closed to the user qemu runs as
VM_NET = "kw-nat"
VM_BRIDGE = "virbr-kw"
VM_SUBNETS = ("192.168.193", "192.168.213", "10.213.193")
VM_XMLNS = "https://github.com/MRDonnii/kiosk-warden/vm"
VM_DNSMASQ_NS = "http://libvirt.org/schemas/network/dnsmasq/1.0"
VM_QEMU_USER = "libvirt-qemu"
VM_KVM = "/dev/kvm"
VM_MEMINFO = "/proc/meminfo"
VM_PROC = "/proc"
VM_SYSNET = "/sys/class/net"
VM_MOUNTS = "/proc/self/mounts"
VM_NO_OWNERS = ("exfat", "vfat", "msdos", "ntfs", "ntfs3", "fuseblk", "cifs", "smb3")  # qemu cannot be given the disk there
VM_GUESTS = "/etc/default/libvirt-guests"
VM_FIRMWARE = "/usr/share/qemu/firmware"
VM_RETRY_SECONDS = 300
VM_RETRIES = 12
VM_RESERVE_MB = 12288
VM_HOST_MB = 2048  # what a single machine always leaves to the host
VM_MAX = 32
VM_SNAPSHOTS = 10
VM_ISO_MAX = 50 * 1000 ** 3
VM_IMAGE_MAX = 8 * 1000 ** 3
VM_DOWNLOAD_SECONDS = 4 * 3600
VM_CHUNK = 1024 * 1024
VM_ISO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,120}\.[iI][sS][oO]")
VM_USER = re.compile(r"[a-z][a-z0-9_-]{0,30}")
VM_USERS_TAKEN = ("root", "daemon", "bin", "sys", "nobody", "admin", "sudo", "adm", "www-data")
VM_SSH_KEY = re.compile(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|"
                        r"sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]{40,4000}={0,3}( [A-Za-z0-9 ._@+-]{0,100})?")
VM_SNAPSHOT = re.compile(r"kw-[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")
VM_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
VM_MAC = re.compile(r"52:54:00(:[0-9a-f]{2}){3}")
VM_DEV = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}")
VM_KEYBOARDS = ("dk", "us", "gb", "de", "se", "no", "fr", "es")
VM_OS = {
    "ubuntu-26.04": {"name": "Ubuntu Server 26.04", "min_disk": 10, "min_mem": 1024, "min_cpus": 1,
                     "image": "https://cloud-images.ubuntu.com/releases/resolute/release/ubuntu-26.04-server-cloudimg-amd64.img",
                     "sums": "https://cloud-images.ubuntu.com/releases/resolute/release/SHA256SUMS", "hash": "sha256"},
    # Debian publishes SHA512SUMS only.
    "debian-13": {"name": "Debian 13", "min_disk": 10, "min_mem": 512, "min_cpus": 1,
                  "image": "https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2",
                  "sums": "https://cloud.debian.org/images/cloud/trixie/latest/SHA512SUMS", "hash": "sha512"},
    "windows11": {"name": "Windows 11", "min_disk": 64, "min_mem": 4096, "min_cpus": 2, "windows": True, "secure": True},
    "windows": {"name": "Windows 10 eller Server", "min_disk": 32, "min_mem": 2048, "min_cpus": 1, "windows": True},
    "iso": {"name": "Andet system fra ISO", "min_disk": 5, "min_mem": 512, "min_cpus": 1},
}
# virtio drivers for Windows, a fixed release checked against the file it was when this was written
VM_DRIVERS = {"file": "virtio-win-0.1.302.iso", "size": 877373440,
              "url": "https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/"
                     "virtio-win-0.1.302-1/virtio-win-0.1.302.iso",
              "sha256": "303f7ae40dad495d6ae474fdc571df58958a4dbc5c37a522d80f9a203867949d"}
VM_OFF = "Sluk maskinen først."
VM_NO_LIBVIRT = "Maskinstyringen (libvirt) svarer ikke. Vent et øjeblik, eller genstart Kiosk."
VM_NO_FIRMWARE = "Maskinens firmware (UEFI) blev ikke fundet. Installér virtuelle maskiner igen under funktioner."
VM_GONE = "Maskinen findes ikke."
VM_WORKING = "Maskinen er i gang med noget andet. Vent til det er færdigt."
VM_COLD_ONLY = "Maskinen skal være slukket: denne udgave af Ubuntu kan ikke tage øjebliksbilleder, mens den kører. Luk den ned, og prøv igen."
VM_STUCK = "Maskinen er sat på pause, fordi drevet er fuldt eller ikke svarer. Frigør plads, og tryk på Fortsæt."
VM_PULLED = "Drevet blev taget ud, mens maskinen kørte, så den blev slukket."
VM_FULL = "Disken er ved at være fuld, så hentningen er stoppet. Frigør plads, og prøv igen."
VM_CUT = "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."
VM_INSECURE = "Hentningen blev sendt til en usikker adresse og er stoppet."
VM_TOO_BIG = "Filen på serveren er uventet stor og bliver ikke hentet."


# ------------------------------------------------------------ libvirt

def vm_virsh(*args, timeout=60):
    return run(["virsh", "-c", VM_URI, *args], timeout=timeout)


def vm_error(out, fallback):
    lines = [line.strip().removeprefix("error:").strip() for line in out.splitlines() if line.strip()]
    return clean(f"{fallback}: {lines[-1]}" if lines else fallback, 300)


def vm_virsh_ok(*args, timeout=60, fallback="Det lykkedes ikke"):
    code, out = vm_virsh(*args, timeout=timeout)
    if code:
        raise Refused(vm_error(out, fallback))
    return out


def vm_modern():
    """libvirt 10.10 and newer take UEFI variables as qcow2 by themselves and snapshot a machine that runs. Ubuntu 24.04 has 10.0."""
    found = re.search(r"(\d+)\.(\d+)\.\d+", run(["virsh", "--version"], timeout=10)[1])
    return not found or (int(found[1]), int(found[2])) >= (10, 10)


def vm_firmware(secure):
    """(code, template for the variables): what an older libvirt would have picked, from the descriptions the firmware brings."""
    for name in sorted(os.listdir(VM_FIRMWARE)) if os.path.isdir(VM_FIRMWARE) else []:
        data = read_json(os.path.join(VM_FIRMWARE, name))
        try:
            have = set(data["features"])
            code, variables = data["mapping"]["executable"], data["mapping"]["nvram-template"]
            fits = any(t["architecture"] == "x86_64" and "pc-q35-*" in t["machines"] for t in data["targets"])
            if fits and "uefi" in data["interface-types"] and code["format"] == variables["format"] == "raw" and \
                    all((feature in have) is secure for feature in ("secure-boot", "enrolled-keys")) and \
                    os.path.isfile(code["filename"]) and os.path.isfile(variables["filename"]):
                return code["filename"], variables["filename"]
        except (KeyError, TypeError):
            continue  # another kind of firmware
    raise Refused(VM_NO_FIRMWARE)


def vm_domain(vid):
    return "kw-" + vid


# virsh's warnings come on the same stream as its answer, before it: read the last line, or from the first tag.
def vm_last(out):
    return (out.strip().splitlines() or [""])[-1].strip()


def vm_parse(out):
    """The XML virsh wrote, or None."""
    try:
        return xml.etree.ElementTree.fromstring(out[max(0, out.find("<")):])
    except xml.etree.ElementTree.ParseError:
        return None


def vm_states(timeout=15):
    """{domain: state} of everything libvirt knows, None when it does not answer."""
    code, out = vm_virsh("list", "--all", timeout=timeout)
    if code:
        return None
    return dict(m.groups() for m in (re.fullmatch(r"\s*(?:\d+|-)\s+(\S+)\s+(.+?)\s*", line) for line in out.splitlines()) if m)


def vm_defined(rec, timeout=15):
    """True when our domain is there, False when there is none. A domain of that name that is not ours is refused."""
    code, out = vm_virsh("domuuid", vm_domain(rec["id"]), timeout=timeout)
    if code:
        if "failed to get domain" in out or "Domain not found" in out:
            return False
        raise Refused(VM_NO_LIBVIRT)
    if vm_last(out) != rec["uuid"]:
        raise Refused("Der findes en anden maskine med det navn, som Warden ikke har lavet. Den bliver ikke rørt.")
    return True


def vm_state(rec):
    """libvirt's word for the state ("running", "shut off", "paused" ...), "" when the domain is not defined."""
    if not vm_defined(rec):
        return ""
    return vm_last(vm_virsh_ok("domstate", vm_domain(rec["id"]), timeout=15, fallback="Tilstanden kan ikke læses"))


def vm_is_off(state):
    return state in ("", "shut off", "crashed")


def vm_missing(windows=False):
    need = ["virsh", "qemu-img"] + (["swtpm"] if windows else [])
    return [name for name in need if not shutil.which(name)]


def vm_ready(os_key=None):
    """Refuses with what to do when this machine cannot run virtual machines."""
    if vm_missing(bool(VM_OS.get(os_key, {}).get("secure"))):
        raise Refused("Virtuelle maskiner er ikke slået til. Tryk først på Installér under funktioner.")
    if not os.path.exists(VM_KVM):
        raise Refused("Processorens virtualisering er slået fra. Slå VT-x eller AMD-V til i maskinens BIOS.")


# ------------------------------------------------------------ records and folders

def vm_valid(rec, vid=None):
    """A record as vm_save writes it; anything else is left alone."""
    if not isinstance(rec, dict):
        return False
    text = lambda key, pattern: isinstance(rec.get(key), str) and bool(pattern.fullmatch(rec[key]))
    whole = lambda key: isinstance(rec.get(key), int) and not isinstance(rec.get(key), bool) and 0 < rec[key] < 10 ** 7
    return (text("id", APP_ID) and (vid is None or rec["id"] == vid) and text("place", APP_ID) and text("uuid", VM_UUID)
            and text("mac", VM_MAC) and rec.get("os") in VM_OS and rec.get("network") in ("nat", "lan")
            and isinstance(rec.get("name"), str) and isinstance(rec.get("autostart"), bool)
            and whole("cpus") and whole("memory_mb") and whole("disk_gb")
            and (rec.get("iso") == "" or text("iso", VM_ISO_NAME) and text("iso_place", APP_ID)))


def vm_read(vid):
    if not isinstance(vid, str) or not APP_ID.fullmatch(vid):
        return None
    rec = trusted_json(os.path.join(VM_SPECS, vid + ".json"))
    return rec if vm_valid(rec, vid) else None


def vm_get(vid):
    rec = vm_read(vid)
    if not rec:
        raise Refused(VM_GONE)
    return rec


def vm_records():
    try:
        names = sorted(os.listdir(VM_SPECS))
    except OSError:
        return []
    rows = (vm_read(n[:-5]) for n in names if n.endswith(".json"))
    return [r for r in rows if r]


def vm_root(place):
    return VM_SYSTEM if place["id"] == "system" else os.path.join(place["path"], "vm")


def vm_folder(conf, rec):
    return os.path.join(vm_root(place_of(conf, rec["place"])), "machines", rec["id"])


def vm_iso_path(conf, rec):
    return os.path.join(vm_root(place_of(conf, rec["iso_place"])), "iso", rec["iso"])


def vm_dir(path):
    """A folder of ours that qemu's user can pass through but not list or change."""
    try:
        os.mkdir(path, 0o711)
    except FileExistsError:
        pass
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != ROOT_UID or info.st_mode & 0o022:
        raise Refused(f"Mappen kan ændres af andre end root og bruges ikke: {path}")
    os.chmod(path, 0o711)
    return path


def vm_reach(path):
    """qemu does not run as root: every folder above its files must let it through."""
    while True:
        if not os.stat(path).st_mode & 0o001:
            raise Refused(f"Maskinen kan ikke komme ind i mappen. Giv andre lov til at gå igennem den (chmod o+x): {path}")
        if os.path.dirname(path) == path:
            return
        path = os.path.dirname(path)


def vm_fs(path):
    """The type of the file system the path is on, "" when it cannot be told."""
    best, kind = "", ""
    for line in read_text(VM_MOUNTS).splitlines():
        parts = line.split()
        if len(parts) > 2:
            mount = parts[1].replace("\\040", " ")
            if path_inside(path, mount) and len(mount) >= len(best):
                best, kind = mount, parts[2]
    return kind


def vm_needs_owners(place):
    """A machine's disk is handed to qemu's user while it runs, which Windows file systems cannot do."""
    kind = vm_fs(vm_root(place))
    if kind in VM_NO_OWNERS:
        raise Refused(f"Virtuelle maskiner kan ikke ligge på et drev med {kind}. Vælg et drev med ext4, xfs eller btrfs.")


def vm_tree(place):
    """The machine folders of a place, made when missing."""
    root = vm_dir(vm_root(place))
    for name in ("machines", "iso", "images", "removed"):
        vm_dir(os.path.join(root, name))
    vm_reach(root)
    return root


def vm_save(conf, rec):
    """The record, and a copy beside the disk so a removed machine can come back."""
    private_dir(VM_SPECS)
    text = json.dumps(rec, ensure_ascii=False) + "\n"
    try:
        folder = vm_folder(conf, rec)
        if os.path.isdir(folder):
            atomic_write(os.path.join(folder, "vm.json"), text)
    except Refused:
        pass  # the drive is away: the record alone is changed
    atomic_write(os.path.join(VM_SPECS, rec["id"] + ".json"), text)


def vm_forget(vid):
    try:
        os.unlink(os.path.join(VM_SPECS, vid + ".json"))
    except FileNotFoundError:
        pass
    vm_note(vid)


def vm_notes():
    data = read_json(os.path.join(STATE, "vm-state.json"))
    part = lambda key, kind: data[key] if isinstance(data.get(key), kind) else kind()
    return {"pending": [i for i in part("pending", list) if isinstance(i, str)],
            "failed": dict(part("failed", dict)), "tries": data["tries"] if isinstance(data.get("tries"), int) else 0}


def vm_notes_change(change):
    with Lock("_vm-state", 5):
        notes = vm_notes()
        change(notes)
        private_dir(STATE)
        atomic_write(os.path.join(STATE, "vm-state.json"), json.dumps(notes, ensure_ascii=False) + "\n")


def vm_note(vid):
    """The machine was handled by hand: nothing is waiting for it any more."""
    def change(notes):
        notes["pending"] = [i for i in notes["pending"] if i != vid]
        notes["failed"].pop(vid, None)

    vm_notes_change(change)


def vm_jobs(vid=None):
    """Jobs of machines that are waiting or running."""
    return [j for j in all_jobs() if str(j.get("what", "")).startswith("vm-") and j.get("state") in ("queued", "running")
            and (vid is None or j.get("app") == "vm-" + vid)]


@contextlib.contextmanager
def vm_locked(conf, vid):
    """The machine's lock, with dead jobs cleared away and no live job on it."""
    if not APP_ID.fullmatch(vid):
        raise Refused(VM_GONE)
    with Lock("vm-" + vid, 2) as lock:
        if not lock.got:
            raise Refused(VM_WORKING)
        settle_app(conf, "vm-" + vid, True)
        if vm_jobs(vid):
            raise Refused(VM_WORKING)
        yield


# ------------------------------------------------------------ the host

def vm_meminfo(key):
    found = re.search(rf"^{key}:\s+(\d+)", read_text(VM_MEMINFO), re.M)
    return int(found[1]) // 1024 if found else 0


def vm_host():
    total = vm_meminfo("MemTotal")
    return {"cpus": os.cpu_count() or 1, "memory_mb": total, "max_memory_mb": max(0, total - VM_HOST_MB)}


def vm_route():
    """(device, own address) towards the router, or None. Only read, never changed."""
    code, out = run(["ip", "-4", "route", "get", "1.1.1.1"], timeout=10)
    dev, src = re.search(r"\bdev (\S+)", out), re.search(r"\bsrc (\S+)", out)
    if code or not dev or not src or not VM_DEV.fullmatch(dev[1]):
        return None
    try:
        return dev[1], str(ipaddress.IPv4Address(src[1]))
    except ValueError:
        return None


def vm_lan_dev():
    route = vm_route()
    if not route:
        raise Refused("Kiosk har ingen netforbindelse lige nu, så maskinen kan ikke kobles direkte på netværket.")
    if not os.path.isdir(os.path.join(VM_SYSNET, route[0])):
        raise Refused("Netkortet blev ikke fundet. Brug nettet bag Kiosk i stedet.")
    if os.path.isdir(os.path.join(VM_SYSNET, route[0], "wireless")):
        raise Refused("Direkte på netværket virker ikke over wi-fi. Brug nettet bag Kiosk i stedet.")
    return route[0]


def vm_subnet():
    """A /24 that no route of the host overlaps."""
    taken = []
    for line in run(["ip", "-4", "route"], timeout=10)[1].splitlines():
        try:
            taken.append(ipaddress.ip_network(line.split()[0], strict=False))
        except (ValueError, IndexError):
            pass
    for base in VM_SUBNETS:
        mine = ipaddress.ip_network(base + ".0/24")
        if not any(mine.overlaps(other) for other in taken if other.prefixlen):
            return base
    raise Refused("Der er ikke et ledigt netværk til maskinerne. Brug direkte på netværket i stedet.")


def vm_net_xml(base, dns, uid):
    ET = xml.etree.ElementTree
    ET.register_namespace("dnsmasq", VM_DNSMASQ_NS)
    net = ET.Element("network")
    ET.SubElement(net, "name").text = VM_NET
    if uid:
        ET.SubElement(net, "uuid").text = uid
    ET.SubElement(net, "forward", mode="nat")
    ET.SubElement(net, "bridge", name=VM_BRIDGE, stp="on", delay="0")
    ET.SubElement(net, "dns", enable="no")  # no second DNS server beside the house's own
    ip = ET.SubElement(net, "ip", address=base + ".1", netmask="255.255.255.0")
    ET.SubElement(ET.SubElement(ip, "dhcp"), "range", start=base + ".10", end=base + ".250")
    if dns:
        options = ET.SubElement(net, f"{{{VM_DNSMASQ_NS}}}options")
        ET.SubElement(options, f"{{{VM_DNSMASQ_NS}}}option", value=f"dhcp-option=option:dns-server,{dns}")
    return ET.tostring(net, encoding="unicode")


def vm_temp_xml(text):
    fd, path = tempfile.mkstemp(suffix=".xml", dir=state_dir("tmp"))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def vm_define_xml(verb, text, fallback):
    path = vm_temp_xml(text)
    try:
        vm_virsh_ok(verb, path, "--validate", timeout=60, fallback=fallback)
    finally:
        os.unlink(path)


def vm_net_ensure():
    """Our own NAT network: made when missing, started when down. Guests get the host's own DNS server from DHCP."""
    with Lock("_vm-net", 60) as lock:
        if not lock.got:
            raise Refused(BUSY)
        code, out = vm_virsh("net-info", VM_NET, timeout=20)
        if code and "Network not found" not in out and "failed to get network" not in out:
            raise Refused(VM_NO_LIBVIRT)
        active = not code and bool(re.search(r"^Active:\s+yes", out, re.M))
        if not active:
            base, uid = None, None
            if not code:
                old = vm_virsh_ok("net-dumpxml", VM_NET, "--inactive", timeout=20, fallback="Netværket kan ikke læses")
                found = re.search(r"<ip address=['\"](\d+\.\d+\.\d+)\.1['\"]", old)
                kept = re.search(r"<uuid>([0-9a-f-]{36})</uuid>", old)
                base, uid = found[1] if found and found[1] in VM_SUBNETS else None, kept[1] if kept else None
            route = vm_route()
            vm_define_xml("net-define", vm_net_xml(base or vm_subnet(), route and route[1], uid), "Netværket kunne ikke oprettes")
            vm_virsh_ok("net-start", VM_NET, timeout=60, fallback="Netværket kunne ikke startes")
    vm_firewall()


def vm_firewall():
    """Docker sets forwarding to drop, which also cuts off our guests. Only our own bridge is let through."""
    iptables = lambda *args: run(["iptables", "-w", "5", *args], timeout=15)
    code, out = iptables("-S", "FORWARD")
    route = vm_route()
    if code or "-P FORWARD DROP" not in out or not route or iptables("-S", "DOCKER-USER")[0]:
        return
    dev = route[0]
    for rule in (["-i", VM_BRIDGE, "-o", dev, "-j", "ACCEPT"],
                 ["-i", dev, "-o", VM_BRIDGE, "-m", "conntrack", "--ctstate", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
                 ["-i", VM_BRIDGE, "-o", VM_BRIDGE, "-j", "ACCEPT"]):
        if iptables("-C", "DOCKER-USER", *rule)[0]:
            iptables("-I", "DOCKER-USER", *rule)


def vm_guests_off():
    """libvirt-guests would start machines again at boot, past the check for the reserve. Keep its file, add our lines.
    At a restart the house has no name server until the last machine is closed: 60 seconds at most, as before a takeover."""
    old = read_text(VM_GUESTS)
    if not os.path.isfile(VM_GUESTS) or "# Kiosk Warden" in old:
        return
    if not os.path.lexists(VM_GUESTS + ".kw-orig"):
        atomic_write(VM_GUESTS + ".kw-orig", old, 0o644)
    atomic_write(VM_GUESTS, old.rstrip("\n") + "\n\n# Kiosk Warden starts machines itself, after the reserve.\n"
                 "ON_BOOT=ignore\nON_SHUTDOWN=shutdown\nSHUTDOWN_TIMEOUT=60\n", 0o644)


# ------------------------------------------------------------ the domain

def vm_xml(conf, rec):
    ET = xml.etree.ElementTree
    ET.register_namespace("kw", VM_XMLNS)
    kind, folder = VM_OS[rec["os"]], vm_folder(conf, rec)
    windows, secure = bool(kind.get("windows")), bool(kind.get("secure"))
    sub = ET.SubElement
    dom = ET.Element("domain", type="kvm")
    sub(dom, "name").text = vm_domain(rec["id"])
    sub(dom, "uuid").text = rec["uuid"]
    sub(dom, "title").text = rec["name"]
    sub(sub(sub(dom, "metadata"), f"{{{VM_XMLNS}}}vm"), f"{{{VM_XMLNS}}}id").text = rec["id"]
    sub(dom, "memory", unit="MiB").text = str(rec["memory_mb"])
    sub(dom, "vcpu").text = str(rec["cpus"])
    nvram, modern = os.path.join(folder, "nvram.qcow2"), vm_modern()
    system = sub(dom, "os", **({"firmware": "efi"} if modern else {}))
    sub(system, "type", arch="x86_64", machine="q35").text = "hvm"
    # The variables are qcow2, so internal snapshots work with UEFI. libvirt 12 only finds a firmware when the template's
    # format is told too; one from before 10.10 does not know that word, so there the firmware is named.
    if modern:
        firmware = sub(system, "firmware")
        for feature in ("enrolled-keys", "secure-boot"):
            sub(firmware, "feature", enabled="yes" if secure else "no", name=feature)
        if secure:
            sub(system, "loader", secure="yes")
        sub(system, "nvram", templateFormat="raw", format="qcow2").text = nvram
    else:
        sub(system, "loader", readonly="yes", type="pflash", **({"secure": "yes"} if secure else {})).text = vm_firmware(secure)[0]
        sub(system, "nvram", format="qcow2").text = nvram
    features = sub(dom, "features")
    sub(features, "acpi")
    sub(features, "apic")
    if windows:
        hyperv = sub(features, "hyperv", mode="custom")
        sub(hyperv, "relaxed", state="on")
        sub(hyperv, "vapic", state="on")
        sub(hyperv, "spinlocks", state="on", retries="8191")
    if secure:
        sub(features, "smm", state="on")
    sub(dom, "cpu", mode="host-passthrough", check="none", migratable="on")
    clock = sub(dom, "clock", offset="localtime" if windows else "utc")
    sub(clock, "timer", name="rtc", tickpolicy="catchup")
    sub(clock, "timer", name="pit", tickpolicy="delay")
    sub(clock, "timer", name="hpet", present="no")
    if windows:
        sub(clock, "timer", name="hypervclock", present="yes")
    sub(dom, "on_poweroff").text = "destroy"
    sub(dom, "on_reboot").text = "restart"
    sub(dom, "on_crash").text = "destroy"
    devices = sub(dom, "devices")

    def disk(path, target, bus, device="disk", boot=None, fmt="raw"):
        cd = device == "cdrom"
        node = sub(devices, "disk", type="file", device=device, **({"snapshot": "no"} if fmt == "raw" else {}))
        sub(node, "driver", name="qemu", type=fmt, **({"discard": "unmap"} if fmt == "qcow2" else {}))
        if path:
            sub(node, "source", file=path)
        sub(node, "target", dev=target, bus=bus)
        if cd or fmt == "raw":
            sub(node, "readonly")
        if boot:
            sub(node, "boot", order=str(boot))

    disk(os.path.join(folder, "disk.qcow2"), "vda", "virtio", boot=1, fmt="qcow2")
    if "image" in kind:
        disk(os.path.join(folder, "seed.iso"), "vdb", "virtio")
    else:
        disk(vm_iso_path(conf, rec) if rec["iso"] else "", "sda", "sata", "cdrom", boot=2)
    drivers = os.path.join(vm_root(place_of(conf, rec["place"])), "images", VM_DRIVERS["file"])
    if windows and os.path.isfile(drivers):
        disk(drivers, "sdb", "sata", "cdrom")
    sub(devices, "controller", type="usb", model="qemu-xhci")
    if rec["network"] == "lan":
        nic = sub(devices, "interface", type="direct")
        sub(nic, "source", dev=vm_lan_dev(), mode="bridge")
    else:
        nic = sub(devices, "interface", type="network")
        sub(nic, "source", network=VM_NET)
    sub(nic, "mac", address=rec["mac"])
    sub(nic, "model", type="virtio")
    sub(devices, "serial", type="pty")
    sub(devices, "console", type="pty")
    sub(sub(devices, "channel", type="unix"), "target", type="virtio", name="org.qemu.guest_agent.0")
    sub(devices, "input", type="tablet", bus="usb")
    sub(sub(devices, "graphics", type="vnc"), "listen", type="socket")  # no TCP port: only root can reach it
    sub(sub(devices, "video"), "model", type="virtio")
    if secure:
        sub(sub(devices, "tpm", model="tpm-crb"), "backend", type="emulator", version="2.0")
    sub(devices, "memballoon", model="virtio")
    sub(sub(devices, "rng", model="virtio"), "backend", model="random").text = "/dev/urandom"
    return ET.tostring(dom, encoding="unicode")


def vm_define(conf, rec):
    if rec["iso"] and "image" not in VM_OS[rec["os"]] and not os.path.isfile(vm_iso_path(conf, rec)):
        raise Refused("ISO-filen findes ikke længere. Skub den ud, eller læg den op igen.")
    vm_define_xml("define", vm_xml(conf, rec), "Maskinen kunne ikke sættes op")
    vm_nvram(conf, rec)


def vm_nvram(conf, rec):
    """libvirt does not turn a raw firmware template into the qcow2 file itself (12.0 refuses at start), so it is made here
    from the template libvirt picked."""
    path = os.path.join(vm_folder(conf, rec), "nvram.qcow2")
    if os.path.isfile(path):
        return
    if vm_modern():
        out = vm_virsh_ok("dumpxml", vm_domain(rec["id"]), "--inactive", timeout=20, fallback="Maskinen kunne ikke sættes op")
        tree = vm_parse(out)
        node = tree.find("os/nvram") if tree is not None else None
        template = node.get("template") if node is not None else None
    else:
        template = vm_firmware(bool(VM_OS[rec["os"]].get("secure")))[1]
    if not template or not os.path.isfile(template):
        raise Refused(VM_NO_FIRMWARE)
    part = path + ".part"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(part)
    vm_qemu_img("convert", "-f", "raw", "-O", "qcow2", template, part)
    os.replace(part, path)


def vm_start(conf, rec):
    """Starts a machine when the reserve's memory allows it. False when it already ran."""
    vm_ready(rec["os"])
    folder = vm_folder(conf, rec)
    if not os.path.isfile(os.path.join(folder, "disk.qcow2")):
        raise Refused("Maskinens disk findes ikke. Sæt drevet i, eller fjern maskinen.")
    state = vm_state(rec)
    if state == "running":
        return False
    if state == "paused":  # its memory is taken already
        vm_virsh_ok("resume", vm_domain(rec["id"]), fallback="Maskinen kunne ikke fortsætte")
        return True
    if not vm_is_off(state):
        raise Refused("Maskinen er ved at lukke ned. Vent lidt, og prøv igen.")
    with budget_hold(conf, rec["memory_mb"]):  # the standby's memory is never handed out
        vm_reach(folder)
        if rec["network"] == "nat":
            vm_net_ensure()
        vm_define(conf, rec)
        vm_virsh_ok("start", vm_domain(rec["id"]), timeout=120, fallback="Maskinen kunne ikke starte")
    return True


# ------------------------------------------------------------ disk space

def vm_committed(conf, device):
    """Bytes our machines' disks may still grow by on that file system."""
    total = 0
    for rec in vm_records():
        try:
            info = os.stat(os.path.join(vm_folder(conf, rec), "disk.qcow2"))
        except (OSError, Refused):
            continue
        if info.st_dev == device:
            total += max(0, rec["disk_gb"] * 2 ** 30 - info.st_blocks * 512)
    return total


def vm_spare(conf, folder):
    """The strictest min_free_gb of the places on the folder's file system."""
    device, spare = os.stat(folder).st_dev, [0.0]
    for place in conf["places"]:
        path = VM_SYSTEM if place["id"] == "system" else place["path"]
        try:
            if os.stat(path if os.path.isdir(path) else os.path.dirname(path)).st_dev == device:
                spare.append(place["min_free_gb"])
        except OSError:
            pass
    return max(spare)


def vm_free_bytes(conf, folder):
    """What machines may still take on the folder's file system."""
    return int((free_gb(folder) - vm_spare(conf, folder)) * 1e9 - vm_committed(conf, os.stat(folder).st_dev))


def vm_room_on_disk(conf, root, need):
    have = vm_free_bytes(conf, root)
    if need > have:
        raise Refused(f"Der er ikke plads nok på stedet. Ledigt til maskiner: {max(0, have) // 10 ** 9} GB. "
                      "Vælg en mindre disk eller et andet sted.")


# ------------------------------------------------------------ downloads

class VmHttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise Refused(VM_INSECURE)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def vm_open(url, timeout=60):
    opener = urllib.request.build_opener(VmHttpsOnly())
    return opener.open(urllib.request.Request(url, headers={"User-Agent": "kiosk-warden"}), timeout=timeout)


def vm_expected(url, name, kind):
    """The official checksum of one file from a SHA256SUMS or SHA512SUMS list."""
    with vm_open(url) as reply:
        text = reply.read(1024 * 1024).decode("utf-8", "replace")
    length = hashlib.new(kind).digest_size * 2
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and re.fullmatch(rf"[0-9a-f]{{{length}}}", parts[0]):
            return parts[0]
    raise Refused("Den officielle kontrolsum blev ikke fundet. Prøv igen senere.")


def vm_hash(path, kind):
    digest = hashlib.new(kind)
    with open(path, "rb") as fh:
        while chunk := fh.read(VM_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def vm_fetch(url, part, job, label, kind, spare_gb):
    """Downloads into `part` and returns its checksum. The disk never gets fuller than spare_gb allows."""
    digest, total, shown, began = hashlib.new(kind), 0, -1, time.monotonic()
    folder = os.path.dirname(part)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(part)
    with vm_open(url) as reply:
        if not reply.geturl().startswith("https://"):
            raise Refused(VM_INSECURE)
        length = str(reply.headers.get("Content-Length") or "")
        length = int(length) if length.isdigit() else 0
        if length > VM_IMAGE_MAX:
            raise Refused(VM_TOO_BIG)
        if free_gb(folder) - length / 1e9 < spare_gb:
            raise Refused(VM_FULL)
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as out:
            while chunk := reply.read(VM_CHUNK):
                total += len(chunk)
                if total > VM_IMAGE_MAX:
                    raise Refused(VM_TOO_BIG)
                if time.monotonic() - began > VM_DOWNLOAD_SECONDS:
                    raise Refused("Hentningen tog for lang tid. Prøv igen.")
                if total // (64 * VM_CHUNK) != (total - len(chunk)) // (64 * VM_CHUNK) and free_gb(folder) < spare_gb:
                    raise Refused(VM_FULL)
                out.write(chunk)
                digest.update(chunk)
                if length and total * 10 // length != shown:
                    shown = total * 10 // length
                    job.step(f"{label}: {shown * 10} %")
            out.flush()
            os.fsync(out.fileno())
    if length and total != length:
        raise Refused(VM_CUT)
    return digest.hexdigest()


def vm_cached(conf, place, job, url, name, kind, expected, label):
    # expected(fresh) is the checksum the file must have
    """A checked download in the place's image folder; a file that still matches is used again."""
    folder = os.path.join(vm_root(place), "images")
    path, part = os.path.join(folder, name), os.path.join(folder, name + ".part")
    with Lock("_vm-images", VM_DOWNLOAD_SECONDS) as lock:
        if not lock.got:
            raise Refused(BUSY)
        want = expected(False)  # before the download: no point in fetching what cannot be checked
        if os.path.isfile(path) and not os.path.islink(path) and vm_hash(path, kind) == want:
            return path
        try:
            for attempt in (1, 2):  # "latest" may be replaced between the list and the file
                got = vm_fetch(url, part, job, label, kind, vm_spare(conf, folder))
                if got == expected(attempt > 1):
                    os.chmod(part, 0o644)
                    os.replace(part, path)
                    return path
            raise Refused("Kontrolsummen passer ikke med den officielle. Filen er slettet. Prøv igen senere.")
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise Refused(f"Filen kunne ikke hentes: {clean(str(getattr(exc, 'reason', None) or getattr(exc, 'strerror', None) or exc), 150)}") from None
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(part)


def vm_image(conf, place, job, os_key):
    kind = VM_OS[os_key]
    name = kind["image"].rsplit("/", 1)[1]
    seen = {}

    def expected(fresh):
        if fresh or "sum" not in seen:
            try:
                seen["sum"] = vm_expected(kind["sums"], name, kind["hash"])
            except (OSError, ValueError, http.client.HTTPException):
                path = os.path.join(vm_root(place), "images", name)
                seen["sum"] = read_text(path + ".sum").strip()
                if not os.path.isfile(path) or not seen["sum"]:
                    raise Refused("Den officielle kontrolsum kan ikke hentes. Kontrollér netforbindelsen, og prøv igen.") from None
                job.say("Ingen forbindelse: bruger det billede, der er hentet og kontrolleret før")
        return seen["sum"]

    path = vm_cached(conf, place, job, kind["image"], name, kind["hash"], expected, f"Henter {kind['name']}")
    atomic_write(path + ".sum", expected(False) + "\n")
    return path


def vm_drivers(conf, place, job):
    return vm_cached(conf, place, job, VM_DRIVERS["url"], VM_DRIVERS["file"], "sha256", lambda fresh: VM_DRIVERS["sha256"],
                     "Henter drivere til Windows")


# ------------------------------------------------------------ first boot settings

def vm_password_hash(password, salt=None):
    """SHA-512 crypt, as /etc/shadow has it (Python 3.13 has no crypt module)."""
    alphabet = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    salt = salt or "".join(secrets.choice(alphabet) for _ in range(16))
    key, grain = password.encode("utf-8"), salt.encode("ascii")[:16]
    sha = lambda data: hashlib.sha512(data).digest()
    repeat = lambda block, size: (block * (size // len(block) + 1))[:size]
    other = sha(key + grain + key)
    start = key + grain + repeat(other, len(key))
    bits = len(key)
    while bits:
        start += other if bits & 1 else key
        bits >>= 1
    mixed = sha(start)
    keys = repeat(sha(key * len(key)), len(key))
    salts = repeat(sha(grain * (16 + mixed[0])), len(grain))
    for round_ in range(5000):
        data = keys if round_ & 1 else mixed
        if round_ % 3:
            data += salts
        if round_ % 7:
            data += keys
        mixed = sha(data + (mixed if round_ & 1 else keys))
    out = ""
    order = [(i, i + 21, i + 42) for i in range(21)]
    for number_, (a, b, c) in enumerate(order):
        a, b, c = ((a, b, c), (b, c, a), (c, a, b))[number_ % 3]
        value = mixed[a] << 16 | mixed[b] << 8 | mixed[c]
        for _ in range(4):
            out += alphabet[value & 63]
            value >>= 6
    value = mixed[63]
    out += alphabet[value & 63] + alphabet[value >> 6 & 63]
    return f"$6${salt[:16]}${out}"


def vm_iso_write(path, label, files):
    """A small ISO 9660 image with Joliet names, enough for cloud-init's "cidata" drive. files is {name: bytes}."""
    sector = 2048
    both16 = lambda n: struct.pack("<H", n) + struct.pack(">H", n)
    both32 = lambda n: struct.pack("<I", n) + struct.pack(">I", n)
    padded = lambda data: data + b"\0" * (-len(data) % sector)
    date = bytes([126, 1, 1, 0, 0, 0, 0])

    def record(name, start, size, folder=False):
        body = b"\0" + both32(start) + both32(size) + date + bytes([2 if folder else 0, 0, 0]) + both16(1)
        body += bytes([len(name)]) + name + (b"" if len(name) % 2 else b"\0")
        return bytes([len(body) + 1]) + body

    names = sorted(files)
    starts, at = {}, 25
    for name in names:
        starts[name] = at
        at += max(1, -(-len(files[name]) // sector))

    def root(at_sector, encode):
        rows = record(b"\0", at_sector, sector, True) + record(b"\1", at_sector, sector, True)
        rows += b"".join(record(encode(n), starts[n], len(files[n])) for n in names)
        if len(rows) > sector:
            raise Refused("Der er for mange filer til opstartsdrevet.")
        return padded(rows)

    def descriptor(kind, joliet, l_table, root_sector):
        def text(value, size):
            if not joliet:
                return value.encode("ascii")[:size].ljust(size)
            data = value.encode("utf-16-be")[:size // 2 * 2]
            return (data + b"\0 " * size)[:size]

        head = bytes([kind]) + b"CD001" + b"\1\0" + text("", 32) + text(label, 32) + b"\0" * 8 + both32(at)
        head += (b"%/E".ljust(32, b"\0") if joliet else b"\0" * 32) + both16(1) + both16(1) + both16(sector) + both32(10)
        head += struct.pack("<I", l_table) + b"\0" * 4 + struct.pack(">I", l_table + 1) + b"\0" * 4
        head += record(b"\0", root_sector, sector, True)
        head += text("", 128) * 4 + text("", 37) * 3 + (b"0" * 16 + b"\0") * 4 + b"\1\0"
        return padded(head)

    table = lambda order, start: padded(bytes([1, 0]) + struct.pack(order + "IH", start, 1) + b"\0\0")
    image = b"\0" * 16 * sector
    image += descriptor(1, False, 19, 23) + descriptor(2, True, 21, 24) + padded(b"\xffCD001\1")
    image += table("<", 23) + table(">", 23) + table("<", 24) + table(">", 24)
    image += root(23, lambda n: re.sub(r"[^A-Z0-9_]", "", n.upper())[:8].encode("ascii") + b".;1")
    image += root(24, lambda n: n.encode("utf-16-be"))
    image += b"".join(padded(files[n]) or b"\0" * sector for n in names)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(image)
        out.flush()
        os.fsync(out.fileno())


def vm_seed(path, rec, login):
    """cloud-init's files. JSON is YAML too, so nothing the user typed can add settings of its own."""
    user = {"name": rec["user"], "shell": "/bin/bash", "groups": ["sudo"], "lock_passwd": not login.get("password_hash"),
            "sudo": "ALL=(ALL) ALL" if login.get("password_hash") else "ALL=(ALL) NOPASSWD:ALL"}
    if login.get("password_hash"):
        user["passwd"] = login["password_hash"]
    if login.get("ssh_key"):
        user["ssh_authorized_keys"] = [login["ssh_key"]]
    data = {"hostname": rec["id"], "users": [user], "ssh_pwauth": bool(login.get("password_hash")) and not login.get("ssh_key"),
            "timezone": timezone(), "keyboard": {"layout": login.get("keyboard", "dk")}, "package_update": True,
            "packages": ["qemu-guest-agent"], "runcmd": [["systemctl", "start", "qemu-guest-agent"]]}
    if rec["os"].startswith("debian"):  # its image has nothing that sets the text screen's keyboard, and cloud-init then fails
        data["write_files"] = [{"path": "/etc/default/keyboard", "content":
                                f'XKBMODEL="pc105"\nXKBLAYOUT="{data.pop("keyboard")["layout"]}"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n'}]
        data["packages"].append("console-setup")
        data["runcmd"].append(["systemctl", "restart", "keyboard-setup", "console-setup"])
    vm_iso_write(path, "cidata", {
        "user-data": ("#cloud-config\n" + json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "meta-data": json.dumps({"instance-id": rec["uuid"], "local-hostname": rec["id"]}).encode("utf-8")})
    try:
        owner = pwd.getpwnam(VM_QEMU_USER)
        os.chown(path, owner.pw_uid, owner.pw_gid)
    except (KeyError, OSError):
        pass  # libvirt hands the file over itself when the machine starts


# ------------------------------------------------------------ create

def vm_hardware(rec):
    """Refuses sizes the system or this machine cannot take."""
    kind, host = VM_OS[rec["os"]], vm_host()
    whole_number(rec["cpus"], kind["min_cpus"], host["cpus"], f"Antal processorkerner til {kind['name']}")
    if host["max_memory_mb"] < kind["min_mem"]:
        raise Refused("Kiosk har ikke hukommelse nok til det system.")
    whole_number(rec["memory_mb"], kind["min_mem"], host["max_memory_mb"], f"Hukommelse (MB) til {kind['name']}")
    whole_number(rec["disk_gb"], kind["min_disk"], 4000, f"Diskstørrelse (GB) til {kind['name']}")


def vm_media(conf, raw, rec):
    """Puts the chosen ISO on the record."""
    name = raw.get("iso") or ""
    if not name:
        rec.update(iso="", iso_place="")
        return
    if not isinstance(name, str) or not VM_ISO_NAME.fullmatch(name):
        raise Refused("ISO-filens navn er ikke gyldigt.")
    pid = raw.get("iso_place") or rec["place"]
    rec.update(iso=name, iso_place=place_of(conf, pid if isinstance(pid, str) else "")["id"])
    if not os.path.isfile(vm_iso_path(conf, rec)) or os.path.islink(vm_iso_path(conf, rec)):
        raise Refused("ISO-filen findes ikke. Læg den op først.")


def vm_login(raw):
    user, password, key = raw.get("user"), raw.get("password") or "", raw.get("ssh_key") or ""
    if not isinstance(user, str) or not VM_USER.fullmatch(user) or user in VM_USERS_TAKEN:
        raise Refused("Brugernavnet skal begynde med et lille bogstav og må ikke være root eller admin.")
    if password:
        plain_text(password, "Adgangskoden", 128)
        if len(password) < 8:
            raise Refused("Adgangskoden skal være mindst 8 tegn.")
    if key:
        key = plain_text(key.strip() if isinstance(key, str) else key, "SSH-nøglen", 4500)
        if not VM_SSH_KEY.fullmatch(key):
            raise Refused("SSH-nøglen er ikke en offentlig nøgle. Indsæt hele linjen fra .pub-filen.")
    if not password and not key:
        raise Refused("Vælg en adgangskode eller indsæt en SSH-nøgle, så du kan logge ind.")
    keyboard = raw.get("keyboard") or "dk"
    if keyboard not in VM_KEYBOARDS:
        raise Refused("Ukendt tastaturlayout.")
    login = {"ssh_key": key, "keyboard": keyboard}
    if password:
        login["password_hash"] = vm_password_hash(password)
    return user, login


def vm_create(conf, raw):
    if not isinstance(raw, dict):
        raise Refused("Maskinens oplysninger mangler.")
    os_key = raw.get("os")
    if not isinstance(os_key, str) or os_key not in VM_OS:
        raise Refused("Vælg et system på listen.")
    vm_ready(os_key)
    vid = raw.get("id")
    if not isinstance(vid, str) or not APP_ID.fullmatch(vid):
        raise Refused("Navnet må kun bruge små bogstaver, tal og bindestreg (2-31 tegn).")
    if os.path.lexists(os.path.join(VM_SPECS, vid + ".json")):
        raise Refused("Der er allerede en maskine med det navn.")
    if len(vm_records()) >= VM_MAX:
        raise Refused("Der er ikke plads til flere maskiner. Fjern en først.")
    states = vm_states()
    if states is None:
        raise Refused(VM_NO_LIBVIRT)
    if vm_domain(vid) in states:
        raise Refused("libvirt har allerede en maskine med det navn, som Warden ikke har lavet. Vælg et andet navn.")
    name = plain_text(raw.get("name") or vid, "Navnet", 40).strip() or vid
    place = place_of(conf, raw.get("place") if isinstance(raw.get("place"), str) else "")
    network = raw.get("network") or "nat"
    if network not in ("nat", "lan"):
        raise Refused("Vælg et netværk på listen.")
    for key in ("autostart", "start"):
        if not isinstance(raw.get(key, False), bool):
            raise Refused("Start-valget er ikke gyldigt.")
    rec = {"id": vid, "name": name, "os": os_key, "place": place["id"], "cpus": raw.get("cpus"),
           "memory_mb": raw.get("memory_mb"), "disk_gb": raw.get("disk_gb"), "network": network,
           "autostart": raw.get("autostart", False), "uuid": str(uuid.uuid4()),
           "mac": "52:54:00:" + ":".join(f"{b:02x}" for b in secrets.token_bytes(3)), "created": now(),
           "user": "", "iso": "", "iso_place": ""}
    vm_hardware(rec)
    vm_needs_owners(place)
    spec = {"record": rec, "start": raw.get("start", True)}
    root = vm_tree(place)
    if "image" in VM_OS[os_key]:
        rec["user"], spec["login"] = vm_login(raw)
    else:
        vm_media(conf, raw, rec)
        if not rec["iso"]:
            raise Refused("Vælg en ISO-fil at installere fra.")
    extra = 3 * 10 ** 9 if "image" in VM_OS[os_key] else 0  # the downloaded cloud image
    if VM_OS[os_key].get("windows") and not os.path.isfile(os.path.join(root, "images", VM_DRIVERS["file"])):
        extra += VM_DRIVERS["size"]
    vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30 + extra)
    if network == "lan":
        vm_lan_dev()
    if spec["start"]:
        budget_check(conf, rec["memory_mb"])
    return queue_job(conf, "vm-" + vid, "vm-create", spec)


def work_vm_create(conf, job, spec):
    rec = spec.get("record") if isinstance(spec, dict) else None
    if not vm_valid(rec) or job.data["app"] != "vm-" + rec["id"]:
        raise Refused("Maskinens oplysninger mangler.")
    vm_ready(rec["os"])
    kind = VM_OS[rec["os"]]
    place = place_of(conf, rec["place"])
    root = vm_tree(place)
    folder = vm_folder(conf, rec)
    if os.path.lexists(folder) or vm_read(rec["id"]):
        raise Refused("Der ligger allerede data for en maskine med det navn.")
    job.save(phase="files", uuid=rec["uuid"], vm_place=rec["place"])
    try:
        vm_guests_off()
        os.mkdir(folder, 0o711)
        os.chmod(folder, 0o711)
        atomic_write(os.path.join(folder, "vm.json"), json.dumps(rec, ensure_ascii=False) + "\n")
        disk = os.path.join(folder, "disk.qcow2")
        if "image" in kind:
            image = vm_image(conf, place, job, rec["os"])
            vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30)
            job.step("Laver disken")
            vm_qemu_img("convert", "-f", "qcow2", "-O", "qcow2", image, disk, timeout=3600)
            vm_qemu_img("resize", "-f", "qcow2", disk, f"{rec['disk_gb']}G")
            job.step("Skriver opstartsindstillinger")
            vm_seed(os.path.join(folder, "seed.iso"), rec, spec.get("login") or {})
        else:
            if kind.get("windows"):
                vm_drivers(conf, place, job)
            vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30)
            job.step("Laver disken")
            vm_qemu_img("create", "-f", "qcow2", disk, f"{rec['disk_gb']}G")
            os.chmod(vm_iso_path(conf, rec), 0o644)
        if rec["network"] == "nat":
            job.step("Gør netværket klar")
            vm_net_ensure()
        job.step("Sætter maskinen op")
        vm_define(conf, rec)
        vm_save(conf, rec)
        job.save(phase="committed")
    except BaseException:
        vm_undo(conf, job.data)
        raise
    if spec.get("start"):
        job.step("Starter maskinen")
        try:
            vm_start(conf, rec)
        except Refused as exc:  # the machine is made; only the start is left
            job.say(f"Maskinen er lavet, men startede ikke: {exc}")
            job.save(warning=str(exc))


def vm_qemu_img(*args, timeout=300):
    code, out = run(["qemu-img", *args], timeout=timeout)
    if code:
        raise Refused(vm_error(out.replace("qemu-img:", ""), "Disken kunne ikke laves"))


def vm_undo(conf, job):
    """Takes back a machine that was not finished. Only what carries the job's own uuid is removed."""
    vid, uid = str(job.get("app", ""))[3:], job.get("uuid")
    if not APP_ID.fullmatch(vid) or not isinstance(uid, str) or not VM_UUID.fullmatch(uid):
        return
    rec = vm_read(vid)
    if rec and rec["uuid"] != uid:
        return
    try:
        if vm_defined({"id": vid, "uuid": uid}):
            vm_virsh("destroy", vm_domain(vid), timeout=30)
            vm_virsh("undefine", vm_domain(vid), "--nvram", "--snapshots-metadata", timeout=30)
    except Refused as exc:
        print(exc, file=sys.stderr)
    place = next((p for p in conf["places"] if p["id"] == job.get("vm_place")), None)
    if place:
        folder = os.path.join(vm_root(place), "machines", vid)
        if os.path.isdir(folder) and not os.path.islink(folder) and \
                (not os.listdir(folder) or read_json(os.path.join(folder, "vm.json")).get("uuid") == uid
                 or all(n.startswith(".vm.json.") for n in os.listdir(folder))):
            shutil.rmtree(folder, ignore_errors=True)
        with Lock("_vm-images", 0) as lock:
            images = os.path.join(vm_root(place), "images")
            for name in os.listdir(images) if lock.got and os.path.isdir(images) else []:
                if name.endswith(".part"):
                    with contextlib.suppress(OSError):
                        os.unlink(os.path.join(images, name))
    if rec:
        vm_forget(vid)


def recover_vm_create(conf, job):
    rec = vm_read(str(job.get("app", ""))[3:])
    if job.get("phase") != "committed" and not (rec and rec["uuid"] == job.get("uuid")):
        vm_undo(conf, job)


# ------------------------------------------------------------ everyday actions

def vm_power(conf, verb, vid):
    with vm_locked(conf, vid):
        rec = vm_get(vid)
        dom = vm_domain(vid)
        if verb == "start":
            started = vm_start(conf, rec)
            vm_note(vid)
            return {"note": "Maskinen starter." if started else "Maskinen kørte allerede."}
        vm_ready()
        state = vm_state(rec)
        if vm_is_off(state):
            vm_note(vid)
            return {"note": "Maskinen var allerede slukket."}
        if verb == "kill":
            vm_virsh_ok("destroy", dom, fallback="Maskinen kunne ikke slukkes")
            vm_note(vid)
            return {"note": "Maskinen er slukket."}
        if state == "paused":
            raise Refused("Maskinen står på pause. Start den igen, eller sluk den hårdt.")
        if verb == "stop":
            vm_virsh_ok("shutdown", dom, fallback="Maskinen kunne ikke bedes om at lukke")
            vm_note(vid)
            return {"note": "Maskinen er bedt om at lukke ned. Svarer den ikke, så sluk den hårdt."}
        vm_virsh_ok("reboot", dom, fallback="Maskinen kunne ikke genstartes")
        return {"note": "Maskinen er bedt om at genstarte."}


def vm_eject(conf, vid):
    with vm_locked(conf, vid):
        vm_ready()
        rec = vm_get(vid)
        if "image" in VM_OS[rec["os"]] or not rec["iso"]:
            return {"note": "Der sidder ingen ISO i maskinen."}
        state = vm_state(rec)
        if not vm_is_off(state):
            vm_virsh_ok("change-media", vm_domain(vid), "sda", "--eject", "--live", "--config", "--force",
                        fallback="ISO'en kunne ikke skubbes ud")
        rec.update(iso="", iso_place="")
        if vm_is_off(state) and state:
            vm_define(conf, rec)
        vm_save(conf, rec)
        return {"note": "ISO'en er skubbet ud."}


def vm_edit(conf, vid, raw):
    if not isinstance(raw, dict) or not raw or set(raw) - {"name", "cpus", "memory_mb", "disk_gb", "network", "autostart",
                                                         "iso", "iso_place"}:
        raise Refused("Ændringen er ikke gyldig.")
    with vm_locked(conf, vid):
        rec = vm_get(vid)
        new = dict(rec)
        if "name" in raw:
            new["name"] = plain_text(raw["name"], "Navnet", 40).strip() or rec["id"]
        for key in ("cpus", "memory_mb", "disk_gb"):
            if key in raw:
                new[key] = raw[key]
        if "network" in raw:
            if raw["network"] not in ("nat", "lan"):
                raise Refused("Vælg et netværk på listen.")
            new["network"] = raw["network"]
        if "autostart" in raw:
            if not isinstance(raw["autostart"], bool):
                raise Refused("Start-valget er ikke gyldigt.")
            new["autostart"] = raw["autostart"]
        if "iso" in raw:
            if "image" in VM_OS[rec["os"]]:
                raise Refused("Maskinen er lavet fra et færdigt billede og bruger ikke ISO-filer.")
            vm_media(conf, raw, new)
        hardware = any(new[k] != rec[k] for k in ("cpus", "memory_mb", "disk_gb", "network", "iso", "iso_place"))
        if not hardware:
            if not new["autostart"]:
                vm_note(vid)
            vm_save(conf, new)
            return {"note": "Gemt."}
        vm_ready(rec["os"])
        state = vm_state(rec)
        if not vm_is_off(state):
            raise Refused(VM_OFF)
        if any(new[k] != rec[k] for k in ("cpus", "memory_mb", "disk_gb")):
            vm_hardware(new)
        if new["network"] == "nat" and rec["network"] != "nat":
            vm_net_ensure()
        if new["disk_gb"] != rec["disk_gb"]:
            if new["disk_gb"] < rec["disk_gb"]:
                raise Refused("En disk kan ikke gøres mindre.")
            if state and vm_snapshot_names(rec):
                raise Refused("Slet øjebliksbillederne, før disken gøres større.")
            folder = vm_folder(conf, rec)
            vm_room_on_disk(conf, os.path.dirname(folder), (new["disk_gb"] - rec["disk_gb"]) * 2 ** 30)
            vm_qemu_img("resize", "-f", "qcow2", os.path.join(folder, "disk.qcow2"), f"{new['disk_gb']}G")
            vm_save(conf, {**rec, "disk_gb": new["disk_gb"]})  # the disk has grown whatever happens next
        vm_define(conf, new)
        vm_save(conf, new)
        return {"note": "Gemt. Ændringen gælder, næste gang maskinen starter."}


def vm_autostart_set(conf, vid, value):
    if value not in ("on", "off"):
        raise Refused("Start-valget er ikke gyldigt.")
    return vm_edit(conf, vid, {"autostart": value == "on"})


# ------------------------------------------------------------ remove, restore, purge

def vm_snapshot_names(rec):
    out = vm_virsh_ok("snapshot-list", vm_domain(rec["id"]), "--name", timeout=30, fallback="Øjebliksbillederne kan ikke læses")
    return [n for n in out.split() if VM_SNAPSHOT.fullmatch(n)]


def vm_snapshots(rec):
    rows = []
    for name in vm_snapshot_names(rec):
        code, out = vm_virsh("snapshot-dumpxml", vm_domain(rec["id"]), name, timeout=20)
        tree = None if code else vm_parse(out)
        if tree is None:
            continue
        stamp_ = tree.findtext("creationTime") or ""
        rows.append({"name": name, "label": clean(tree.findtext("description") or "", 80), "state": clean(tree.findtext("state"), 20),
                     "created": int(stamp_) if stamp_.isdigit() else None})
    return sorted(rows, key=lambda r: (r["created"] or 0, r["name"]))


def vm_remove(conf, vid, raw):
    delete = isinstance(raw, dict) and raw.get("delete_disk") is True
    with vm_locked(conf, vid):
        vm_ready()
        rec = vm_get(vid)
        state = vm_state(rec)
        if not vm_is_off(state):
            raise Refused(VM_OFF)
        try:
            folder = vm_folder(conf, rec)
        except Refused:
            if delete:
                raise  # the data cannot be deleted while the drive is away
            folder = None
        there = bool(folder) and os.path.isdir(folder) and not os.path.islink(folder)
        if there and not delete and state:
            saved = [vm_virsh_ok("snapshot-dumpxml", vm_domain(vid), n, "--security-info", timeout=20,
                                 fallback="Øjebliksbillederne kan ikke læses") for n in vm_snapshot_names(rec)]
            saved = [text[max(0, text.find("<")):] for text in saved]
            text = json.dumps(saved)
            atomic_write(os.path.join(folder, "snapshots.json"), text)
            atomic_write(vm_kept_mark(rec["uuid"]), hashlib.sha256(text.encode()).hexdigest() + "\n")
        if state:
            flags = ["--nvram"] if delete else ["--keep-nvram", "--keep-tpm"]
            vm_virsh_ok("undefine", vm_domain(vid), *flags, "--snapshots-metadata", fallback="Maskinen kunne ikke fjernes")
        if there and delete:
            shutil.rmtree(folder)
        elif there:
            vm_save(conf, rec)
            removed = vm_dir(os.path.join(os.path.dirname(os.path.dirname(folder)), "removed"))
            os.rename(folder, os.path.join(removed, f"{vid}-{stamp()}"))
        vm_forget(vid)
        if folder is None:
            return {"note": "Maskinen er fjernet fra listen. Dens filer ligger stadig på drevet."}
        return {"note": "Maskinen og dens disk er slettet." if delete else "Maskinen er fjernet. Disken er gemt og kan hentes tilbage."}


def vm_removed_folder(conf, raw):
    pid, name = (raw.get("place"), raw.get("folder")) if isinstance(raw, dict) else (None, None)
    if not isinstance(name, str) or not REMOVED.fullmatch(name):
        raise Refused("Den fjernede maskine findes ikke.")
    place = place_of(conf, pid if isinstance(pid, str) else "")
    folder = os.path.join(vm_root(place), "removed", name)
    if not os.path.isdir(folder) or os.path.islink(folder):
        raise Refused("Den fjernede maskine findes ikke.")
    return place, folder


def vm_kept_mark(uid):
    """Our own note, on the machine itself, of the snapshots that were put beside a removed machine's disk."""
    return os.path.join(state_dir("vm-removed"), uid)


def vm_check_kept(folder):
    """A drive can have been prepared on another computer. Nothing in the folder may lead to a file outside it, for the
    guest would then read that file: no links, and no disk that is built on top of, or keeps its data in, another file."""
    root, name = os.path.split(folder)
    try:
        fd = open_dir(os.path.dirname(root), os.path.basename(root), name)
    except OSError:
        raise Refused("Den fjernede maskine findes ikke.") from None
    try:
        for entry in os.listdir(fd):
            if not stat.S_ISREG(os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode):
                raise Refused("Den gemte maskines mappe rummer en genvej eller noget andet, der ikke er en fil. Den hentes ikke tilbage.")
        for disk in ("disk.qcow2", "nvram.qcow2"):
            try:
                with os.fdopen(os.open(disk, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as fh:
                    head = fh.read(80).ljust(80, b"\0")
            except FileNotFoundError:
                continue
            number_ = lambda start, size: int.from_bytes(head[start:start + size], "big")
            # qcow2: the magic, the version, where the name of a backing file is, and (from version 3) features: 4 = data elsewhere
            if head[:4] != b"QFI\xfb" or number_(4, 4) not in (2, 3):
                raise Refused("Den gemte maskines disk kan ikke læses.")
            if number_(8, 8) or number_(4, 4) == 3 and number_(72, 8) & 4:
                raise Refused("Den gemte maskines disk bygger på en anden fil. Den hentes ikke tilbage.")
    finally:
        os.close(fd)


def vm_restore(conf, raw):
    place, source = vm_removed_folder(conf, raw)
    vm_check_kept(source)
    rec = trusted_json(os.path.join(source, "vm.json"))
    if not vm_valid(rec):
        raise Refused("Den gemte maskines oplysninger kan ikke læses.")
    with vm_locked(conf, rec["id"]):
        vm_ready(rec["os"])
        states = vm_states()
        if states is None:
            raise Refused(VM_NO_LIBVIRT)
        if os.path.lexists(os.path.join(VM_SPECS, rec["id"] + ".json")) or vm_domain(rec["id"]) in states:
            raise Refused("Der er allerede en maskine med det navn. Fjern den først.")
        rec["place"] = place["id"]
        rec["autostart"] = False
        vm_needs_owners(place)
        vm_tree(place)
        try:
            if rec["iso"] and not os.path.isfile(vm_iso_path(conf, rec)):
                rec.update(iso="", iso_place="")
        except Refused:
            rec.update(iso="", iso_place="")
        target = vm_folder(conf, rec)
        if os.path.lexists(target):
            raise Refused("Der ligger allerede data for en maskine med det navn.")
        private_dir(VM_SPECS)
        vm_save(conf, rec)  # first, so a power cut leaves a machine that can be seen
        try:
            os.rename(source, target)
            if rec["network"] == "nat":
                vm_net_ensure()
            vm_define(conf, rec)
        except BaseException:
            if os.path.isdir(target) and not os.path.exists(source):
                os.rename(target, source)
            vm_forget(rec["id"])
            raise
        vm_save(conf, rec)
        warning = vm_restore_snapshots(rec, target)
    return {"note": "Maskinen er hentet tilbage." + warning}


def vm_restore_snapshots(rec, folder):
    path = os.path.join(folder, "snapshots.json")
    try:
        with open(path, encoding="utf-8") as fh:
            whole = fh.read()
            saved = json.loads(whole)
    except (OSError, ValueError):
        return ""
    # A snapshot holds a whole machine, with any file or device of the host in it. Only what we wrote ourselves is used.
    known = read_text(vm_kept_mark(rec["uuid"])).strip() == hashlib.sha256(whole.encode()).hexdigest()
    lost = bool(saved) and not known
    for text in saved if known and isinstance(saved, list) else []:
        temp = vm_temp_xml(str(text))
        try:
            lost = bool(vm_virsh("snapshot-create", vm_domain(rec["id"]), temp, "--redefine", timeout=60)[0]) or lost
        finally:
            os.unlink(temp)
    for done in (path, vm_kept_mark(rec["uuid"])):
        with contextlib.suppress(OSError):
            os.unlink(done)
    return " Et eller flere øjebliksbilleder kunne ikke hentes tilbage." if lost else ""


def vm_purge(conf, raw):
    _place, folder = vm_removed_folder(conf, raw)
    with Lock("_vm-removed", 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        uid = read_json(os.path.join(folder, "vm.json")).get("uuid")
        shutil.rmtree(folder)
    # its kept TPM state is of no use any more, unless a machine has the same uuid again
    if isinstance(uid, str) and VM_UUID.fullmatch(uid) and uid not in {r["uuid"] for r in vm_records()}:
        shutil.rmtree(os.path.join("/var/lib/libvirt/swtpm", uid), ignore_errors=True)
        with contextlib.suppress(OSError):
            os.unlink(vm_kept_mark(uid))
    return {"note": "Den fjernede maskine er slettet for altid."}


# ------------------------------------------------------------ snapshots

def vm_snapshot_job(conf, what, vid, name="", raw=None):
    if not APP_ID.fullmatch(vid):
        raise Refused(VM_GONE)
    vm_ready()
    rec = vm_get(vid)
    if not vm_defined(rec):
        raise Refused("Start maskinen én gang først.")
    folder = vm_folder(conf, rec)
    have = vm_snapshot_names(rec)
    spec = {"snapshot": name, "label": ""}
    if what == "vm-snapshot":
        if len(have) >= VM_SNAPSHOTS:
            raise Refused("Maskinen har for mange øjebliksbilleder. Slet et gammelt først.")
        label = raw.get("label", "") if isinstance(raw, dict) else ""
        spec = {"snapshot": f"kw-{stamp()}-{secrets.token_hex(2)}", "label": plain_text(label, "Beskrivelsen", 80).strip()}
        live = not vm_is_off(vm_state(rec))
        if live and not vm_modern():
            raise Refused(VM_COLD_ONLY)
        vm_room_on_disk(conf, os.path.dirname(folder), (rec["memory_mb"] * 2 ** 20 if live else 0) + 2 ** 30)
    elif name not in have:
        raise Refused("Øjebliksbilledet findes ikke.")
    return queue_job(conf, "vm-" + vid, what, spec)


def vm_job_record(job, spec):
    rec = vm_get(job.data["app"][3:])
    name = spec.get("snapshot") if isinstance(spec, dict) else None
    if not isinstance(name, str) or not VM_SNAPSHOT.fullmatch(name) or not vm_defined(rec):
        raise Refused("Øjebliksbilledet findes ikke.")
    return rec, name


def work_vm_snapshot(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    job.step("Tager øjebliksbillede. Maskinen står stille imens")
    label = [f"--description={spec['label']}"] if spec.get("label") else []
    vm_virsh_ok("snapshot-create-as", vm_domain(rec["id"]), name, *label, timeout=1800,
                fallback="Øjebliksbilledet kunne ikke tages")


def work_vm_snapshot_delete(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    job.step("Sletter øjebliksbilledet")
    vm_virsh_ok("snapshot-delete", vm_domain(rec["id"]), name, timeout=1800, fallback="Øjebliksbilledet kunne ikke slettes")


def work_vm_revert(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    saved = next((s for s in vm_snapshots(rec) if s["name"] == name), None)
    if not saved:
        raise Refused("Øjebliksbilledet findes ikke.")
    wakes = saved["state"] in ("running", "paused") and vm_is_off(vm_state(rec))
    with budget_hold(conf, rec["memory_mb"]) if wakes else contextlib.nullcontext():
        if wakes and rec["network"] == "nat":
            vm_net_ensure()
        job.step("Går tilbage til øjebliksbilledet")
        vm_virsh_ok("snapshot-revert", vm_domain(rec["id"]), name, timeout=1800, fallback="Det lykkedes ikke at gå tilbage")
    vm_sync(conf, rec)


def vm_sync(conf, rec):
    """A snapshot brings its own settings back: the record follows them."""
    code, out = vm_virsh("dumpxml", vm_domain(rec["id"]), "--inactive", timeout=20)
    if code:
        return
    try:
        tree = vm_parse(out)
        memory = tree.find("memory")
        unit = {"KiB": 1024, "MiB": 1, "GiB": 1 / 1024}[memory.get("unit", "KiB")]
        rec["memory_mb"] = int(int(memory.text) / unit) or rec["memory_mb"]
        rec["cpus"] = int(tree.findtext("vcpu")) or rec["cpus"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return
    if "image" not in VM_OS[rec["os"]]:
        disc = next((d for d in tree.iter("disk") if d.find("target") is not None and d.find("target").get("dev") == "sda"), None)
        if disc is not None and disc.find("source") is None:
            rec.update(iso="", iso_place="")
    vm_save(conf, rec)


def recover_vm_revert(conf, job):
    rec = vm_read(str(job.get("app", ""))[3:])
    if rec:
        vm_sync(conf, rec)
    raise Refused("Se, om maskinen er som ventet, og prøv ellers igen.")


# ------------------------------------------------------------ reading

def vm_addresses(rec):
    code, out = vm_virsh("domifaddr", vm_domain(rec["id"]), "--source", "lease" if rec["network"] == "nat" else "agent", timeout=6)
    return [] if code else [a for a in re.findall(r"ipv4\s+([0-9.]+)/", out) if not a.startswith("127.")]


def vm_view(conf, rec, states, notes):
    """One machine for the page."""
    jobs = vm_jobs(rec["id"])
    row = {k: rec.get(k) for k in ("id", "name", "os", "place", "cpus", "memory_mb", "disk_gb", "network", "autostart",
                                   "iso", "iso_place", "user", "created")}
    row.update(os_name=VM_OS[rec["os"]]["name"], addresses=[], used_bytes=None, note=None, warning=None,
               job={k: jobs[0].get(k) for k in ("id", "what", "step")} if jobs else None)
    try:
        folder = vm_folder(conf, rec)
        info = os.stat(os.path.join(folder, "disk.qcow2"))
        row["used_bytes"] = info.st_blocks * 512
    except Refused as exc:
        row["warning"] = str(exc)
    except OSError:
        row["warning"] = "Maskinens disk findes ikke."
    words = {"running": "running", "paused": "paused", "in shutdown": "stopping", "shut off": "off", "crashed": "off",
             "pmsuspended": "suspended", "idle": "running"}
    if states is None:
        row["state"] = "unknown"
    else:
        row["state"] = words.get(states.get(vm_domain(rec["id"]), "shut off"), "unknown")
    if row["state"] == "running":
        row["addresses"] = vm_addresses(rec)
    if row["state"] == "paused" and "I/O error" in vm_virsh("domstate", vm_domain(rec["id"]), "--reason", timeout=6)[1]:
        row["warning"] = row["warning"] or VM_STUCK
    if row["state"] == "off" and rec["id"] in notes["pending"]:
        row["note"] = "waiting"
    if rec["id"] in notes["failed"] and row["state"] == "off":
        row["warning"] = row["warning"] or clean(notes["failed"][rec["id"]], 300)
    return row


def vm_removed(conf):
    rows = []
    for place in conf["places"]:
        folder = os.path.join(vm_root(place), "removed")
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            rec = trusted_json(os.path.join(path, "vm.json")) if REMOVED.fullmatch(name) else {}
            if vm_valid(rec):
                rows.append({"place": place["id"], "folder": name, "id": rec["id"], "name": rec["name"],
                             "bytes": tree_size(path)})
    return rows


def vm_problem():
    try:
        vm_ready()
    except Refused as exc:
        return str(exc)
    return None


def vm_list(conf):
    settle_all(conf, modules_only=True)
    problem = vm_problem()
    states = None if vm_missing() else vm_states()
    if not problem and states is None:
        problem = VM_NO_LIBVIRT
    notes = vm_notes()
    jobs = [{**{k: j.get(k) for k in ("id", "what", "state", "step", "error", "warning", "started", "finished")},
             "machine": str(j.get("app", ""))[3:]} for j in all_jobs() if str(j.get("what", "")).startswith("vm-")][:10]
    return {"installed": not vm_missing(), "problem": problem, "machines": [vm_view(conf, r, states, notes) for r in vm_records()],
            "removed": vm_removed(conf), "jobs": jobs}


def vm_isos(conf):
    used = {(r["iso_place"], r["iso"]) for r in vm_records() if r["iso"]}
    rows = []
    for place in conf["places"]:
        folder = os.path.join(vm_root(place), "iso")
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            if VM_ISO_NAME.fullmatch(name) and os.path.isfile(path) and not os.path.islink(path):
                rows.append({"place": place["id"], "name": name, "bytes": os.path.getsize(path), "used": (place["id"], name) in used})
    return rows


def vm_options(conf):
    places = []
    for place in conf["places"]:
        path = place["path"] if os.path.isdir(place["path"]) else os.path.dirname(place["path"])
        root = vm_root(place)
        try:
            free = vm_free_bytes(conf, root if os.path.isdir(root) else path)
        except OSError:
            free = 0
        places.append({"id": place["id"], "name": place["name"], "free_gb": max(0, free // 10 ** 9),
                       "machines": vm_fs(root) not in VM_NO_OWNERS})
    try:
        lan = {"ok": True, "dev": vm_lan_dev(), "why": None}
    except Refused as exc:
        lan = {"ok": False, "dev": None, "why": str(exc)}
    return {"installed": not vm_missing(), "problem": vm_problem(), "windows11_ok": not vm_missing(True), "host": vm_host(),
            "places": places, "bad_places": conf["bad_places"], "isos": vm_isos(conf), "lan": lan,
            "systems": [{"id": key, "name": kind["name"], "iso": "image" not in kind, "windows": bool(kind.get("windows")),
                         **{k: kind[k] for k in ("min_cpus", "min_mem", "min_disk")}} for key, kind in VM_OS.items()],
            "keyboards": list(VM_KEYBOARDS),
            "lan_note": "Direkte på netværket får maskinen sin egen adresse fra routeren, men Kiosk og maskinen kan ikke se "
                        "hinanden. Bruger routeren Kiosk som navneserver, kan maskinen ikke slå navne op.",
            "nat_note": "Bag Kiosk kan maskinen nå netværket og internettet, men andre enheder kan ikke nå ind til den.",
            "windows_note": "Windows ser ikke disken med det samme. Vælg Indlæs driver, og find mappen viostor\\w11\\amd64 på "
                            "det ekstra drev. Netkortets driver ligger i NetKVM\\w11\\amd64."}


def vm_detail(conf, vid):
    rec = vm_get(vid)
    states = None if vm_missing() else vm_states()
    snapshots = []
    if states is not None and vm_domain(vid) in states:
        try:
            snapshots = vm_snapshots(rec)
        except Refused:
            pass
    return {"machine": vm_view(conf, rec, states, vm_notes()), "snapshots": snapshots}


# ------------------------------------------------------------ ISO files

def vm_iso_upload(conf, pid, size, name, source=None):
    """Reads exactly `size` bytes; the file only gets its name when all of them arrived."""
    if not size.isdigit() or not 40_000 <= int(size) <= VM_ISO_MAX:
        raise Refused("Filen er for lille eller for stor til en ISO-fil.")
    size = int(size)
    if not VM_ISO_NAME.fullmatch(name):
        raise Refused("Navnet skal ende på .iso og må kun bruge bogstaver, tal, mellemrum og . _ - ( ) +")
    source = source or sys.stdin.buffer
    folder = os.path.join(vm_tree(place_of(conf, pid)), "iso")
    final = os.path.join(folder, name)
    for old in os.listdir(folder):  # what a power cut left behind
        path = os.path.join(folder, old)
        if old.startswith(".upload-") and time.time() - os.lstat(path).st_mtime > 3600:
            os.unlink(path)
    if os.path.lexists(final):
        raise Refused("Der ligger allerede en ISO-fil med det navn.")
    vm_room_on_disk(conf, folder, size)
    spare = vm_spare(conf, folder)
    temp = os.path.join(folder, f".upload-{secrets.token_hex(8)}.part")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), 0o644)
            left, since = size, 0
            while left:
                chunk = source.read(min(VM_CHUNK, left))
                if not chunk:
                    raise Refused(VM_CUT)
                out.write(chunk)
                left -= len(chunk)
                since += len(chunk)
                if since >= 64 * VM_CHUNK:
                    since = 0
                    if free_gb(folder) < spare:
                        raise Refused(VM_FULL)
            out.flush()
            os.fsync(out.fileno())
        with open(temp, "rb") as fh:
            fh.seek(32769)
            if fh.read(5) not in (b"CD001", b"BEA01"):
                raise Refused("Filen er ikke et ISO-drev.")
        if os.path.lexists(final):
            raise Refused("Der ligger allerede en ISO-fil med det navn.")
        os.rename(temp, final)
        dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp)
    return {"note": "ISO-filen er lagt op.", "iso": {"place": pid, "name": name, "bytes": size}}


def vm_iso_delete(conf, raw):
    pid, name = (raw.get("place"), raw.get("name")) if isinstance(raw, dict) else (None, None)
    if not isinstance(name, str) or not VM_ISO_NAME.fullmatch(name):
        raise Refused("ISO-filen findes ikke.")
    pid = place_of(conf, pid if isinstance(pid, str) else "")["id"]
    path = os.path.join(vm_root(place_of(conf, pid)), "iso", name)
    users = [r["id"] for r in vm_records() if (r["iso_place"], r["iso"]) == (pid, name)]
    if users:
        raise Refused(f"ISO-filen sidder i en maskine. Skub den ud først: {', '.join(users)}")
    if not os.path.isfile(path) or os.path.islink(path):
        raise Refused("ISO-filen findes ikke.")
    os.unlink(path)
    return {"note": "ISO-filen er slettet."}


# ------------------------------------------------------------ screen

def vm_running(vid):
    vm_ready()
    rec = vm_get(vid)
    if vm_state(rec) not in ("running", "paused"):
        raise Refused("Maskinen kører ikke, så der er ingen skærm at vise.")
    return rec


def vm_socket_path(rec):
    out = vm_virsh_ok("dumpxml", vm_domain(rec["id"]), timeout=20, fallback="Skærmen kan ikke findes")
    tree = vm_parse(out)
    for node in tree.iter("graphics") if tree is not None else []:
        listen = node.find("listen")
        path = node.get("socket") or (listen.get("socket") if listen is not None else None)
        if node.get("type") == "vnc" and path:
            return path
    raise Refused("Skærmen kan ikke findes. Sluk maskinen, og start den igen.")


def vm_console(conf, vid, fd_in=0, fd_out=1):
    """Raw bytes between the web server and the machine's VNC socket, until either side ends."""
    path = vm_socket_path(vm_running(vid))
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        try:
            if not stat.S_ISSOCK(os.stat(path).st_mode):
                raise OSError(errno.ENOTSOCK, "not a socket")
            sock.connect(path)
        except OSError:
            raise Refused("Der kunne ikke forbindes til maskinens skærm.") from None
        sys.stdout.flush()

        def send(data):
            while data:
                data = data[os.write(fd_out, data):]

        send(b'{"ok": true}\n')
        try:
            while True:
                ready = select.select([fd_in, sock], [], [])[0]
                if fd_in in ready:
                    data = os.read(fd_in, 65536)
                    if not data:
                        break
                    sock.sendall(data)
                if sock in ready:
                    data = sock.recv(65536)
                    if not data:
                        break
                    send(data)
        except OSError:
            pass  # one end went away
    finally:
        sock.close()


def vm_png(ppm, width=400):
    """A small PNG from the PPM picture qemu makes. None when it is not one."""
    head = re.match(rb"P6\s+(?:#[^\n]*\n\s*)*(\d{1,5})\s+(\d{1,5})\s+255\s", ppm[:200])
    if not head:
        return None
    wide, high = int(head[1]), int(head[2])
    pixels = memoryview(ppm)[head.end():]
    if not wide or not high or len(pixels) < wide * high * 3:
        return None
    step = max(1, -(-wide // width))
    out_w, out_h = len(range(0, wide, step)), len(range(0, high, step))
    rows = bytearray()
    for y in range(0, high, step):
        line = bytes(pixels[y * wide * 3:(y + 1) * wide * 3])
        small = bytearray(out_w * 3)
        for colour in range(3):
            small[colour::3] = line[colour::3 * step]
        rows += b"\0" + small
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b"")


def vm_shot(conf, vid):
    rec = vm_running(vid)
    with tempfile.TemporaryDirectory(dir=state_dir("tmp")) as folder:
        path = os.path.join(folder, "screen")
        vm_virsh_ok("screenshot", vm_domain(rec["id"]), path, timeout=20, fallback="Skærmbilledet kunne ikke tages")
        try:
            with open(path, "rb") as fh:
                data = fh.read(64 * 1024 * 1024)
        except OSError:
            data = b""
    png = data if data.startswith(b"\x89PNG") else vm_png(data)
    if not png:
        raise Refused("Skærmbilledet kunne ikke tages.")
    out = sys.stdout.buffer
    out.write(json.dumps({"ok": True, "name": rec["id"] + ".png", "size": len(png), "type": "image/png"}).encode() + b"\n")
    out.write(png)
    out.flush()


# ------------------------------------------------------------ reserve and boot

def vm_reserve_active(conf):
    """True while the reserve runs, takes over or is about to. Unsure counts as yes."""
    try:
        if run_active(reserve_record()):
            return True
        rows = reserve_rows(conf)
        if rows and main_down(conf) is True:
            return True
        items = containers() or []
        return any(item_state(item, items)[1] for item in rows)
    except Exception:  # noqa: BLE001
        print(traceback.format_exc(), file=sys.stderr)
        return True


def vm_schedule(seconds):
    run(["systemd-run", "--quiet", "--collect", f"--unit=kiosk-warden-vm-start-{secrets.token_hex(4)}",
         f"--on-active={seconds}", HELPER, "vms", "autostart"], timeout=20)


def vm_autostart(conf):
    """Starts the machines that wait (after a boot or a takeover), once the reserve is not in use."""
    with Lock("_vm-autostart", 0) as lock:
        if not lock.got:
            return {"started": []}
        pending = vm_notes()["pending"]
        if not pending:
            return {"started": []}
        if vm_reserve_active(conf):
            vm_schedule(VM_RETRY_SECONDS)
            return {"started": [], "waiting": True}
        started, later, failed = [], [], {}
        for vid in pending:
            rec = vm_read(vid)
            if not rec or not rec["autostart"]:
                continue
            try:
                with vm_locked(conf, vid):
                    vm_start(conf, rec)
                started.append(vid)
            except Refused as exc:
                failed[vid] = str(exc)
                later.append(vid)
        tries = vm_notes()["tries"] + 1
        if tries >= VM_RETRIES:
            later = []

        def change(notes):
            notes["pending"] = [i for i in notes["pending"] if i not in pending or i in later]
            notes["tries"] = tries
            for vid in started:
                notes["failed"].pop(vid, None)
            notes["failed"].update(failed)

        vm_notes_change(change)
        if later:
            vm_schedule(VM_RETRY_SECONDS)
    return {"started": started}


def vm_boot(conf):
    if not vm_records():
        return
    ids = [r["id"] for r in vm_records() if r["autostart"]]
    vm_notes_change(lambda notes: notes.update(pending=ids, failed={}, tries=0))
    if ids:
        vm_schedule(30)  # not now: libvirt may still be starting, and the takeover hooks must not wait


def vm_drive_back(conf, mountpoint):
    """A drive came late or was put in again: the machines on it that start by themselves get their turn, as after a boot."""
    paths = {p["id"]: p["path"] for p in conf["places"] if p["id"] != "system"}
    ids = [r["id"] for r in vm_records() if r["autostart"] and (paths.get(r["place"], "") + "/").startswith(mountpoint + "/")]
    states = vm_states(timeout=8) if ids else {}
    ids = [i for i in ids if states is None or vm_is_off(states.get(vm_domain(i), "shut off"))]
    if ids:
        vm_notes_change(lambda notes: notes.update(pending=sorted({*notes["pending"], *ids}), tries=0))
        vm_schedule(5)


def vm_drive_gone(conf, mountpoint):
    """The drive was taken out: a machine that runs from it can save nothing any more, and holds on to the dead drive."""
    # as written down: a place on a dead drive may be left out of conf["places"]
    paths = {str(p.get("id")): str(p.get("path")) for p in conf["raw"].get("places") or [] if isinstance(p, dict)}
    ids = [r["id"] for r in vm_records() if (paths.get(r["place"], "") + "/").startswith(mountpoint + "/")]
    states = (vm_states(timeout=8) or {}) if ids else {}
    ids = [i for i in ids if not vm_is_off(states.get(vm_domain(i), "shut off"))]
    for vid in ids:
        vm_virsh("destroy", vm_domain(vid), timeout=20)
    if ids:
        vm_notes_change(lambda notes: notes["failed"].update(dict.fromkeys(ids, VM_PULLED)))


def vm_pids(ids):
    """{id: pid} of our machines' qemu processes, read from /proc for when libvirt does not answer."""
    found = {}
    names = {f"guest={vm_domain(i)}": i for i in ids}
    for entry in os.listdir(VM_PROC):
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(VM_PROC, entry, "cmdline"), "rb") as fh:
                args = fh.read(65536).decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        if os.path.basename(args[0]).startswith("qemu"):
            for flag, value in zip(args, args[1:]):
                if flag == "-name" and value.split(",")[0] in names:
                    found[names[value.split(",")[0]]] = int(entry)
    return found


def vm_take_over(conf, row):
    """Runs before budget_make_room, which closes machines when the standby lacks room. Here the machines that start by
    themselves are remembered, so they come back after the standby is handed back, also when libvirt does not answer."""
    records = {r["id"]: r for r in vm_records()}
    if not records:
        return
    states = vm_states(timeout=8)
    if states is None:
        on = set(vm_pids(records))
    else:
        on = {i for i in records if not vm_is_off(states.get(vm_domain(i), "shut off"))}
    back = [i for i in sorted(on) if records[i]["autostart"]]
    if back:
        def change(notes):
            notes["pending"] = sorted({*notes["pending"], *back})
            notes["tries"] = 0

        vm_notes_change(change)
        vm_schedule(VM_RETRY_SECONDS)


# ------------------------------------------------------------ commands

def vm_command(conf, args):
    verb = args[1] if len(args) > 1 else ""
    rest = args[2:]
    one = len(rest) == 1
    if verb == "list" and not rest:
        return vm_list(conf)
    if verb == "options" and not rest:
        return vm_options(conf)
    if verb == "get" and one:
        return vm_detail(conf, rest[0])
    if verb == "create" and not rest:
        return vm_create(conf, read_stdin())
    if verb in ("start", "stop", "kill", "restart") and one:
        return vm_power(conf, verb, rest[0])
    if verb == "eject" and one:
        return vm_eject(conf, rest[0])
    if verb == "edit" and one:
        return vm_edit(conf, rest[0], read_stdin())
    if verb == "remove" and one:
        return vm_remove(conf, rest[0], read_stdin())
    if verb == "restore" and not rest:
        return vm_restore(conf, read_stdin())
    if verb == "purge" and not rest:
        return vm_purge(conf, read_stdin())
    if verb == "autostart":
        if not rest:
            return vm_autostart(conf)
        if len(rest) == 2:
            return vm_autostart_set(conf, *rest)
    if verb == "snapshot" and one:
        return vm_snapshot_job(conf, "vm-snapshot", rest[0], raw=read_stdin())
    if verb in ("revert", "snapshot-delete") and len(rest) == 2:
        return vm_snapshot_job(conf, "vm-" + verb, *rest)
    if verb == "iso-delete" and not rest:
        return vm_iso_delete(conf, read_stdin())
    if verb == "iso-upload" and len(rest) == 3:
        return vm_iso_upload(conf, *rest)
    if verb == "console" and one:
        return vm_console(conf, rest[0])
    if verb == "shot" and one:
        return vm_shot(conf, rest[0])
    raise Refused("Ukendt handling")


HANDLERS["vms"] = vm_command
WORK.update({"vm-create": work_vm_create, "vm-snapshot": work_vm_snapshot, "vm-snapshot-delete": work_vm_snapshot_delete,
             "vm-revert": work_vm_revert})
RECOVER["vm-create"] = recover_vm_create
RECOVER["vm-revert"] = recover_vm_revert
DRIVE_BACK.append(vm_drive_back)
DRIVE_GONE.append(vm_drive_gone)
BEFORE_TAKEOVER.insert(0, vm_take_over)  # before budget_make_room closes anything
AT_BOOT.append(vm_boot)


# ---- rootsrc/70_events.py
# Facts for the page "Hændelser": what the machine itself remembers. Pure reading: it starts, stops and writes nothing
# (all_jobs only reads; the standby's record is only read). A source that cannot be read is named in "missing" and is
# never shown as if nothing had happened.
#   events list    everything below
#   events main    only what main_down_file says (for the page's own watch)
#   events errors  the newest error lines of the journal, for the help report
EVENTS_BOOTS = 12
EVENTS_DAYS = 30
EVENTS_LINES = 300
# systemd's own message ids: "a unit failed with a result" and "an automatic restart is scheduled"
EVENTS_FAILED = "d9b373ed55a64feb8242e02dbe79a49c"
EVENTS_RESTART = "5eb03494b6584870a536b337290809b3"
EVENTS_BOOT_ID = re.compile(r"[0-9a-f]{32}")
EVENTS_REBOOT = ("Reached target reboot.target", "Reached target System Reboot", "System is rebooting", "Rebooting.")
EVENTS_OFF = ("Reached target poweroff.target", "Reached target System Power Off", "System is powering down",
              "Powering off.", "Reached target halt.target", "System is halting")
EVENTS_CLEAN = ("Journal stopped", "Shutting down.", "Reached target shutdown.target", "Reached target System Shutdown")


EVENTS_SECRET = re.compile(r"""(?ix)(["']?[\w.-]*(?:pass(?:word|wd|phrase)?|pwd|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key|psk)
    [\w.-]*["']?\s*(?:[:=]|\bis\b)\s*)("[^"]*"?|'[^']*'?|(?:(?:bearer|basic)\s+)?[^\s,;"'}]+)""")
EVENTS_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
EVENTS_LOGIN = re.compile(r"([a-z][a-z0-9+.-]*://)[^\s/@]+@", re.I)


def events_text(value, limit=200):
    if isinstance(value, list):  # journalctl gives bytes that are not UTF-8 as a list of numbers
        value = ""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(value or "")).strip()[:limit]


def events_journal(*args, timeout=15):
    """The journal's records, oldest first; None when it cannot be read. Broken lines are skipped."""
    code, out = run(["journalctl", "--no-pager", "-q", "-o", "json", *args], timeout=timeout, merge=False)
    if code:
        return None
    rows = []
    for line in out.splitlines():
        try:
            row = json.loads(line)
            row["_t"] = int(row["__REALTIME_TIMESTAMP"]) // 1_000_000
        except (ValueError, TypeError, KeyError, RecursionError):
            continue
        rows.append(row)
    return rows


def events_ending(rows):
    """How a boot ended, from its last lines: reboot, off, unplanned (no sign of a shutdown) or unknown."""
    if not rows:
        return "unknown"
    said = []
    for row in rows:
        who = row.get("SYSLOG_IDENTIFIER")
        if who == "systemd" and row.get("_PID") != "1":  # a user's own manager also "shuts down" at logout
            continue
        if who in ("systemd", "systemd-logind", "systemd-shutdown", "systemd-journald"):
            said.append(events_text(row.get("MESSAGE"), 300))
            if who == "systemd-shutdown":
                said.append(EVENTS_CLEAN[1])
    for kind, marks in (("reboot", EVENTS_REBOOT), ("off", EVENTS_OFF), ("clean", EVENTS_CLEAN)):
        if any(mark in text for text in said for mark in marks):
            return kind
    return "unplanned"


def events_boots(newest=EVENTS_BOOTS):
    code, out = run(["journalctl", "--list-boots", "--no-pager", "-q", "-o", "json"], timeout=15, merge=False)
    if code:
        return None
    try:
        found = sorted(((int(r["first_entry"]) // 1_000_000, int(r["last_entry"]) // 1_000_000, str(r["boot_id"]))
                        for r in json.loads(out)))[-newest:]
    except (ValueError, TypeError, KeyError, RecursionError):
        return None
    boots, before = [], None
    for first, last, boot in found:
        if not EVENTS_BOOT_ID.fullmatch(boot):
            continue
        row = {"boot": boot, "start": first, "ended": None, "ending": "unknown"}
        if before:
            row.update(ended=before[0], ending=events_ending(events_journal("-b", before[1], "-n", "150")))
        boots.append(row)
        before = (last, boot)
    return boots


def events_units():
    rows = events_journal("--since", f"-{EVENTS_DAYS} days", "-n", str(EVENTS_LINES),
                          f"MESSAGE_ID={EVENTS_FAILED}", f"MESSAGE_ID={EVENTS_RESTART}")
    if rows is None:
        return None
    found = []
    for row in rows:
        unit = events_text(row.get("UNIT") or row.get("USER_UNIT"), 120)
        if UNIT.fullmatch(unit) and not unit.startswith(("kiosk-warden-job-", "run-")):
            found.append({"t": row["_t"], "unit": unit,
                          "what": "restarted" if row.get("MESSAGE_ID") == EVENTS_RESTART else "failed"})
    return found


def events_drives():
    rows = events_journal("--since", f"-{EVENTS_DAYS} days", "-n", str(EVENTS_LINES), "-u", "srv-drev-*.mount")
    if rows is None:
        return None
    found = []
    for row in rows:
        unit, text = events_text(row.get("UNIT"), 200), events_text(row.get("MESSAGE"), 300)
        what = "in" if text.startswith("Mounted ") else "out" if text.startswith("Unmounted ") else \
            "failed" if text.startswith("Failed to mount") else None
        if what and unit.startswith("srv-drev-") and unit.endswith(".mount"):
            found.append({"t": row["_t"], "drive": unit[9:-6].replace("\\x2d", "-"), "what": what})
    return found


def events_jobs():
    if not os.path.isdir(os.path.join(STATE, "jobs")):
        return []
    rows = []
    for job in all_jobs()[:60]:
        app = events_text(job.get("app"), 100)
        spec = read_spec(app) if APP_ID.fullmatch(app) else None
        rows.append({"id": events_text(job.get("id"), 40), "app": app, "name": events_text((spec or {}).get("name") or app, 60),
                     "what": events_text(job.get("what"), 40), "state": events_text(job.get("state"), 20),
                     "t": job.get("t") if number(job.get("t")) else None, "finished": events_text(job.get("finished"), 40),
                     "error": events_text(job.get("error"))})
    return rows


def events_standby(conf):
    record = reserve_record()
    names = {r["id"]: r["name"] for r in reserve_rows(conf)}
    return {"history": [{k: h.get(k) if k in ("started", "finished") and number(h.get(k)) else events_text(h.get(k))
                         for k in RUN_FIELDS} for h in record["history"]],
            "tests": [{"name": events_text(names.get(name, name), 60), "id": events_text(name, 130), "ok": test.get("ok") is True,
                       "at": int(test["at"])} for name, test in record["tests"].items()],
            "hold": int(record["hold"]["at"]) if record["hold"] else None,
            "busy": bool(record["active"]) or run_active(record)}


def events_containers():
    items = containers()
    if items is None:
        return []
    return [{"name": events_text(c["name"], 128), "restarts": c["restarts"], "started": events_text(c["started"], 40),
             "running": c["running"]} for c in items if type(c["restarts"]) is int and c["restarts"] > 0]


def events_places(conf):
    rows = []
    for place in conf["places"]:
        try:
            free = shutil.disk_usage(place["path"]).free
        except OSError:
            rows.append({"id": place["id"], "name": events_text(place["name"], 60), "state": "unknown"})
            continue
        rows.append({"id": place["id"], "name": events_text(place["name"], 60),
                     "state": "full" if free < place["min_free_gb"] * 1e9 else "ok"})
    rows += [{"id": p["id"], "name": events_text(p["name"], 60), "state": "gone"} for p in conf["bad_places"] if p["id"]]
    return rows


def events_system():
    """How the last operating system update went (system-update-root.sh writes it; the folder may be closed to the web)."""
    last = read_json(os.path.join(STATE, "system-update.json"))
    return {"state": events_text(last.get("state"), 20), "finished": events_text(last.get("finished"), 40)}


def events_care():
    """What the automatic care of apps did: what went wrong, updates and new versions. A backup that worked is no event."""
    return [{"kind": events_text(r.get("kind"), 20), "app": events_text(r.get("app"), 40), "name": notify_app_name(r.get("app")),
             "ok": r.get("ok") is True, "text": events_text(r.get("text")), "at": int(r["at"])}
            for r in care_results()[-120:] if number(r.get("at")) and r.get("app") and not (r.get("ok") is True and r.get("kind") in ("backup", "proof"))]


def events_hide(line):
    """Whatever a program wrote as a password or key does not leave the helper; the page takes out more (events.redact)."""
    return EVENTS_LOGIN.sub(r"\1[fjernet]@", EVENTS_BEARER.sub(r"\1 [fjernet]", EVENTS_SECRET.sub(r"\1[fjernet]", line)))


def events_errors():
    rows = events_journal("--since", "-3 days", "-n", "80", "-p", "err")
    if rows is None:
        raise Refused("Systemets log kan ikke læses")
    return {"lines": [f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r['_t']))} "
                      f"{events_text(r.get('SYSLOG_IDENTIFIER'), 60)}: {events_hide(events_text(r.get('MESSAGE'), 1000))[:300]}" for r in rows]}


def events_command(conf, args):
    if args == ["events", "main"]:
        return {"main": main_info(conf)}
    if args == ["events", "errors"]:
        return events_errors()
    if args != ["events", "list"]:
        raise Refused("Ukendt handling")
    reply, missing = {}, []
    for key, read in (("boots", events_boots), ("units", events_units), ("drives", events_drives), ("jobs", events_jobs),
                      ("standby", lambda: events_standby(conf)), ("containers", events_containers),
                      ("main", lambda: main_info(conf)), ("places", lambda: events_places(conf)),
                      ("care", events_care), ("system", events_system)):
        try:
            value = read()
        except Exception:  # one broken source must not hide the others
            print(traceback.format_exc(), file=sys.stderr)
            value = None
        if value is None:
            missing.append(key)
        else:
            reply[key] = value
    return {**reply, "missing": missing}


HANDLERS["events"] = events_command


# ---- rootsrc/70_notify.py
# Phone messages ("notify ..."): Pushover or ntfy. A timer, there only while the user has turned it on, runs "notify check"
# once a minute: it only reads how things are (never locks, starts, stops or repairs anything), and sends when something
# important changes and again when it is good. Keys are root's alone (0600) and are never given back.
#
#   notify status | notify set (stdin) | notify test | notify check
#
# What is told is kept in a state file, so the same thing is never told twice in a row; what cannot be sent stays in an
# outbox until the internet is back.
NOTIFY_UNITS = "/etc/systemd/system"
NOTIFY_UNIT = "kiosk-warden-notify"
NOTIFY_MOUNTS = "/proc/self/mounts"
NOTIFY_SYS_BLOCK = "/sys/block"
NOTIFY_PUSHOVER = "api.pushover.net"
NOTIFY_NTFY = "ntfy.sh"
NOTIFY_DOH = ("1.1.1.1", "1.0.0.1")  # asked only when the house's own DNS does not answer
NOTIFY_SECONDS = 12  # for one connection
NOTIFY_SMART_SECONDS = 1800
NOTIFY_CLEAR_SECONDS = 120  # good for this long before it is told
NOTIFY_REMIND = (86400, 3 * 86400, 7 * 86400)  # still wrong: told again after a day, then 3 days later, then weekly
NOTIFY_FLAP_SECONDS = 3600
NOTIFY_OUTBOX = 40
NOTIFY_OUTBOX_SECONDS = 7 * 86400
NOTIFY_DAY_LIMIT = 40  # messages a day; after that only the important ones, so the service's quota is never used up
NOTIFY_TEST_GAP = 10
NOTIFY_FULL_PERCENT = 95
NOTIFY_LOOK_SECONDS = 90  # what has not been looked at by then waits for the next look, so the rest still gets told
NOTIFY_SERVERS_STALE = 900
NOTIFY_LOGIN_GAP = 6 * 3600  # one message about refused sign-ins, however long somebody keeps trying
NOTIFY_CARE_LATE = 2  # days
# kind -> important (sent in the quiet hours too)
NOTIFY_KINDS = {"main": True, "standby": True, "ready": False, "servers": False, "apps": False, "care": False, "disks": True,
                "full": False, "drive": True, "power": False, "screen": False, "jobs": False, "login": False}
NOTIFY_PUSHOVER_KEY = re.compile(r"[A-Za-z0-9]{30}")
NOTIFY_TOPIC = re.compile(r"[A-Za-z0-9_-]{1,64}")
NOTIFY_TOKEN = re.compile(r"[A-Za-z0-9_]{8,80}")
NOTIFY_HOST = re.compile(r"(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
NOTIFY_CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
NOTIFY_SERVER = re.compile(r"m[0-9a-f]{8}")  # a machine's id on the page Servere
NOTIFY_USER = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
NOTIFY_PRIVATE_NAMES = (".local", ".home", ".lan", ".internal", ".home.arpa", ".localdomain")

# Refusals and the reasons a message did not leave. The page translates them.
NOTIFY_E_KEYS = "Indsæt først nøglerne til den tjeneste, du har valgt, og tryk Gem."
NOTIFY_E_BAD = "Indstillingerne kunne ikke læses."
NOTIFY_E_USER_KEY = "Brugernøglen skal være de 30 tegn, der står på pushover.net."
NOTIFY_E_APP_KEY = "Programnøglen (API Token) skal være 30 tegn fra pushover.net."
NOTIFY_E_ADDRESS = "Adressen til ntfy er ikke gyldig. Skriv et emnenavn eller https://server/emnenavn."
NOTIFY_E_HTTPS = "Adressen til ntfy skal begynde med https://"
NOTIFY_E_TOKEN = "Adgangsnøglen til ntfy er ikke gyldig."
NOTIFY_E_CLOCK = "Skriv klokkeslæt som 22:00."
NOTIFY_E_BUSY = "Reserven er i gang. Slå beskeder til, når den er stoppet igen."
NOTIFY_E_TIMER = "Den faste kontrol kunne ikke sættes i gang på maskinen."
NOTIFY_E_WAIT = "Vent et øjeblik, før du sender en prøve igen."
NOTIFY_SEND = {
    "dns": "Adressen kunne ikke slås op. Er internettet væk?",
    "connect": "Der er ikke forbindelse til tjenesten. Er internettet væk?",
    "cert": "Tjenestens sikkerhedsbevis kan ikke godkendes, så intet er sendt.",
    "timeout": "Tjenesten svarede ikke i tide.",
    "address": "Adressen peger på denne maskine eller et forbudt sted, så intet er sendt.",
    "pushover_user": "Pushover kender ikke brugernøglen.",
    "pushover_token": "Pushover kender ikke programnøglen (API Token).",
    "pushover_limit": "Pushovers grænse for antal beskeder er nået.",
    "pushover_refused": "Pushover afviste beskeden. Se, at telefonen er sat op i Pushover-appen.",
    "ntfy_auth": "ntfy-serveren afviste: adgangsnøglen er forkert eller mangler.",
    "ntfy_limit": "ntfy-serveren har fået for mange beskeder. Prøv senere.",
    "status": "Tjenesten svarede med fejl nummer {0}.",
}
NOTIFY_SENT = {"pushover": "Pushover har taget imod beskeden. Se efter på telefonen.",
               "ntfy": "ntfy har taget imod beskeden. Kommer den ikke, så se, at telefonen følger det samme emnenavn."}

# code -> (Danish title, Danish text, English title, English text, Danish good, English good)
NOTIFY_WORDS = {
    "main_down": ("Hovedserveren svarer ikke", "{0}", "The main server does not answer", "{0}",
                  "Hovedserveren svarer igen", "The main server answers again"),
    "main_dead": ("Hovedserverens tjenester svarer ikke", "Maskinen svarer, men ingen af dens tjenester har gjort det siden kl. {0}.",
                  "The main server's services do not answer", "The machine answers, but none of its services have since {0}.",
                  "Hovedserverens tjenester svarer igen", "The main server's services answer again"),
    "main_unknown": ("Det vides ikke, om hovedserveren kører", "Der har ikke været en klar besked i en halv time.",
                     "It is not known whether the main server runs", "There has been no clear news for half an hour.",
                     "Der er igen besked om hovedserveren", "There is news of the main server again"),
    "standby_runs": ("Reserven har overtaget", "Kører nu på Kiosk: {0}.", "The standby has taken over", "Now running on Kiosk: {0}.",
                     "Reserven er stoppet igen", "The standby is stopped again"),
    "standby_stalled": ("Reserven skulle køre, men gør det ikke", "Der er overtaget, men intet kører. Se siden Reserve.",
                        "The standby should be running but is not", "It took over, but nothing runs. See the Standby page.",
                        "Reserven er på plads igen", "The standby is in order again"),
    "standby_danger": ("Begge servere kører på én gang", "Hovedserveren svarer, mens reserven stadig kører: {0}.",
                       "Both servers run at once", "The main server answers while the standby still runs: {0}.",
                       "Nu kører kun den ene", "Only one of them runs now"),
    "takeover_failed": ("Overtagelsen lykkedes ikke", "{0}", "The takeover did not succeed", "See the Standby page.", "", ""),
    "giveback_failed": ("Tilbageleveringen lykkedes ikke", "{0}", "The handback did not succeed", "See the Standby page.", "", ""),
    "ai_runs": ("AI-reserven har overtaget", "Den kører i stedet for hovedserveren.", "The AI standby has taken over",
                "It runs instead of the main server.", "AI-reserven er givet tilbage", "The AI standby is handed back"),
    "ai_not_ready": ("AI-reserven er ikke klar", "Se siden Reserve.", "The AI standby is not ready", "See the Standby page.",
                     "AI-reserven er klar igen", "The AI standby is ready again"),
    "not_ready": ("Reserven er ikke klar: {0}", "{1}", "The standby is not ready: {0}", "{1}",
                  "Reserven er klar igen: {0}", "The standby is ready again: {0}"),
    "witness": ("Dommeren er i tvivl om hovedserveren", "{0}", "The witness is in doubt about the main server", "{0}",
                "Dommeren er enig igen", "The witness agrees again"),
    "config": ("Opsætningen kan ikke læses", "machine.json kan ikke læses, så reserven kendes ikke.",
               "The setup cannot be read", "machine.json cannot be read, so the standby is not known.",
               "Opsætningen kan læses igen", "The setup can be read again"),
    "app_down": ("{0} kører ikke", "Den skulle køre, men har været nede i over 5 minutter.", "{0} is not running",
                 "It should be running but has been down for more than 5 minutes.", "{0} kører igen", "{0} is running again"),
    "docker": ("Docker svarer ikke", "Apps kan ikke ses, og de kører måske ikke.", "Docker does not answer",
               "Apps cannot be seen and may not be running.", "Docker svarer igen", "Docker answers again"),
    "disk_fail": ("Disk på vej til at fejle: {0}", "{1}", "Disk about to fail: {0}", "{1}",
                  "Disken melder ikke længere fejl: {0}", "The disk no longer reports a fault: {0}"),
    "disk_hot": ("Disk meget varm: {0}", "Se, om der kan komme luft til.", "Disk very hot: {0}", "See whether it can get some air.",
                 "Disken er kølet af: {0}", "The disk has cooled down: {0}"),
    "full": ("Næsten fuld: {0}", "Der er {1} GB ledig ({2} % brugt).", "Nearly full: {0}", "{1} GB free ({2} % used).",
             "Der er plads igen: {0}", "There is room again: {0}"),
    "drive": ("Et drev er forsvundet: {0}", "Det er i brug, men kan ikke ses. Tjek stik og strøm.", "A drive has disappeared: {0}",
              "It is in use but cannot be seen. Check the cable and the power.", "Drevet er tilbage: {0}", "The drive is back: {0}"),
    "screen": ("Skærmens side svarer ikke", "Siden, kiosk-skærmen viser, har ikke svaret i over 5 minutter.",
               "The screen's page does not answer", "The page the kiosk screen shows has not answered for more than 5 minutes.",
               "Skærmens side svarer igen", "The screen's page answers again"),
    "server_down": ("{0} svarer ikke", "Den har ikke svaret siden kl. {1}. Se siden Servere.", "{0} does not answer",
                    "It has not answered since {1}. See the Servers page.", "{0} svarer igen", "{0} answers again"),
    "care_backup": ("Der kom ingen ny backup af {0}", "{1}", "There is no new backup of {0}", "See Automatic care under My apps.",
                    "Backuppen af {0} lykkes igen", "The backup of {0} works again"),
    "care_update": ("{0} blev ikke opdateret", "{1}", "{0} was not updated", "See Automatic care under My apps.", "", ""),
    "care_proof": ("Backuppen af {0} kan ikke læses", "{1}", "The backup of {0} cannot be read", "See Automatic care under My apps.",
                   "Backuppen af {0} kan læses igen", "The backup of {0} can be read again"),
    "care_late": ("Den automatiske pleje har ikke kørt i over to døgn", "Der er derfor ingen nye backups. Se Mine apps.",
                  "Automatic care has not run for more than two days", "So there are no new backups. See My apps.",
                  "Den automatiske pleje kører igen", "Automatic care is running again"),
    "care_updated": ("{0} er opdateret", "Der blev taget en backup først.", "{0} has been updated", "A backup was made first.", "", ""),
    "care_new": ("Ny udgave klar: {0}", "Opdatér under Mine apps, når det passer dig.", "New version ready: {0}",
                 "Update it under My apps when it suits you.", "", ""),
    "power": ("Maskinen har været uden strøm", "Den stoppede uden at lukke ned og er startet igen.",
              "The machine lost power", "It stopped without shutting down and has started again.", "", ""),
    "login": ("Mange forkerte forsøg på at logge ind", "Fra {0}. Adgangen blev spærret i 5 minutter. Var det ikke dig, så se Hændelser.",
              "Many wrong attempts to sign in", "From {0}. Sign-in was blocked for 5 minutes. If it was not you, see Events.", "", ""),
    "job": ("En opgave mislykkedes", "{0}", "A task failed", "{1}", "", ""),
    "unit": ("En fast opgave fejlede: {0}", "Se den på siden Ydelse.", "A scheduled task failed: {0}", "See it on the Performance page.",
             "Opgaven kører igen: {0}", "The task works again: {0}"),
}
NOTIFY_JOBS = {  # what a job is called: (Danish, English)
    "install": ("Installationen af {0}", "Installing {0}"), "update": ("Opdateringen af {0}", "Updating {0}"),
    "edit": ("Ændringen af {0}", "Changing {0}"), "backup": ("Backuppen af {0}", "The backup of {0}"),
    "restore": ("Gendannelsen af {0}", "Restoring {0}"), "disk-format": ("Formateringen af et drev", "Formatting a drive"),
    "feature-install": ("Installationen af en pakke", "Installing a package"), "vm": ("Opgaven med maskinen {0}", "The task for the machine {0}"),
    "care-night": ("Den automatiske pleje", "Automatic care"), "care-check": ("Eftersynet for nye udgaver", "Looking for new versions"),
    "": ("Opgaven", "The task")}
NOTIFY_PROBLEMS = {  # the reserve's problem codes: (Danish, English)
    "config": ("Opsætningen er ikke gyldig.", "The setup is not valid."),
    "missing": ("Den er ikke sat op, eller et drev mangler.", "It is not set up, or a drive is missing."),
    "unreadable": ("Dens tilstand kan ikke læses.", "Its state cannot be read."),
    "copy_unreadable": ("Kopiens tilstand kan ikke læses.", "The state of the copy cannot be read."),
    "no_copy": ("Der er ingen brugbar kopi endnu.", "There is no usable copy yet."),
    "copy_old": ("Kopien er for gammel ({0} timer).", "The copy is too old ({0} hours)."),
    "copy_failed": ("Seneste kopi fejlede.", "The latest copy failed."),
    "version": ("Hovedserveren bruger en anden udgave.", "The main server uses another version."),
    "space": ("Der er for lidt plads.", "There is too little room."),
    "test_failed": ("Seneste prøve fejlede.", "The latest trial failed."),
}
NOTIFY_HEALTH = {
    "Disken har dårlige sektorer": "The disk has bad sectors",
    "Disken har haft læsefejl": "The disk has had read errors",
    "Disken er næsten slidt op": "The disk is almost worn out",
    "Disken melder en kritisk advarsel": "The disk reports a critical warning",
    "Disken er tæt på sin fejlgrænse": "The disk is close to its failure limit",
    "Disken melder selv fejl. Tag en kopi af dine filer nu.": "The disk itself reports that it is failing. Copy your files now.",
}


class NotifyUnsent(Exception):
    def __init__(self, code, arg=""):
        super().__init__(code)
        self.code, self.arg = code, arg


# ------------------------------------------------------------ settings and state

def notify_clock():
    return time.time()


def notify_config():
    raw = trusted_json(os.path.join(state_dir("notify"), "config.json"))
    kinds = raw.get("kinds") if isinstance(raw.get("kinds"), dict) else {}
    quiet = raw.get("quiet") if isinstance(raw.get("quiet"), dict) else {}
    clock = lambda value, other: value if isinstance(value, str) and NOTIFY_CLOCK.fullmatch(value) else other
    pushover, ntfy = raw.get("pushover"), raw.get("ntfy")
    return {"enabled": raw.get("enabled") is True, "epoch": raw.get("epoch") if number(raw.get("epoch")) else 0,
            "service": raw.get("service") if raw.get("service") in ("pushover", "ntfy") else "",
            "pushover": pushover if isinstance(pushover, dict) and pushover.get("user") and pushover.get("token") else None,
            "ntfy": ntfy if isinstance(ntfy, dict) and ntfy.get("host") and ntfy.get("topic") else None,
            "kinds": {k: kinds.get(k) is not False for k in NOTIFY_KINDS},
            "quiet": {"on": quiet.get("on") is not False, "from": clock(quiet.get("from"), "22:00"), "to": clock(quiet.get("to"), "07:00")},
            "user": raw.get("user") if isinstance(raw.get("user"), str) and NOTIFY_USER.fullmatch(raw["user"]) else ""}


def notify_ready(cfg):
    return bool(cfg["service"] and cfg[cfg["service"]])


def notify_state_paths():
    return os.path.join(state_dir("notify"), "state.json"), os.path.join(RUNTIME, NOTIFY_UNIT + "-state.json")


def notify_read_state():
    """The newest of the two: the one in /run is used when the system disk is full."""
    found = [trusted_json(path) for path in notify_state_paths()]
    return max(found, key=lambda s: s.get("checked") if number(s.get("checked")) else 0)


def notify_load(cfg):
    data = notify_read_state()
    data = data if data.get("epoch") == cfg["epoch"] else {}  # turned on again: nothing old is sent
    kinds = {"problems": dict, "outbox": list, "recent": dict, "seen_jobs": list, "smart": dict, "send": dict, "kinds": dict,
             "sent": list}
    since = lambda key: data[key] if number(data.get(key)) else cfg["epoch"] / 1000  # nothing from before it was turned on
    return {**{key: data[key] if isinstance(data.get(key), kind) else kind() for key, kind in kinds.items()},
            "epoch": cfg["epoch"], "checked": data.get("checked") if number(data.get("checked")) else 0,
            "boot": str(data.get("boot") or ""), "boot_seen": str(data.get("boot_seen") or ""),
            "care_at": since("care_at"), "login_at": since("login_at"), "login_told": number(data.get("login_told")) and data["login_told"] or 0,
            "smart_at": data.get("smart_at") if number(data.get("smart_at")) else 0}


def notify_save(state):
    text = json.dumps(state, ensure_ascii=False)
    first, second = notify_state_paths()
    try:
        atomic_write(first, text)
    except OSError:
        atomic_write(second, text)


# ------------------------------------------------------------ what the kiosk screen shows

def notify_user_file(user, name, limit=65536):
    """The text of a file in the kiosk user's own ~/kiosk, or None. That user decides what is in it, so no link is followed,
    only a plain file of that user is read, and whoever uses it checks every value."""
    try:
        who = pwd.getpwnam(user) if user else None
        if not who:
            return None
        folder = open_dir(who.pw_dir, "kiosk")
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        finally:
            os.close(folder)
        with os.fdopen(fd, "rb") as fh:
            info = os.fstat(fh.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != who.pw_uid or info.st_size > limit:
                return None
            return fh.read(limit).decode("utf-8", "replace")
    except (KeyError, OSError, Refused, ValueError):
        return None


def notify_kiosk_conf(user):
    """KIOSK_NAME, KIOSK_URL and UI_LANGUAGE from kiosk.conf, or None. Nothing else in it (it holds passwords) is looked at."""
    text = notify_user_file(user, "kiosk.conf")
    if text is None:
        return None
    found = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition("=")
        if key in ("KIOSK_NAME", "KIOSK_URL", "UI_LANGUAGE"):
            value = value.strip()
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                value = re.sub(r'\\([\\$`"])', r"\1", value[1:-1])
            elif len(value) >= 2 and value[0] == value[-1] == "'":
                value = value[1:-1]
            found[key] = value
    return found


def notify_page_answers(url):
    """True when the page answers at all (also with "log in first"), False when not; None for what cannot be asked.
    One GET, no redirect followed, nothing of the answer is kept."""
    if len(url) > 2000 or any(c < " " or c == "\x7f" for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    path = urllib.parse.quote((parts.path or "/") + ("?" + parts.query if parts.query else ""), safe="/?=&%:+,;@!$'()*-._~[]")
    if parts.scheme not in ("http", "https") or not host or any(c <= " " or ord(c) > 126 for c in host):
        return None
    if parts.scheme == "https":  # only whether it answers: a home server's own certificate is fine
        connection = http.client.HTTPSConnection(host, port or 443, timeout=8, context=ssl._create_unverified_context())
    else:
        connection = http.client.HTTPConnection(host, port or 80, timeout=8)
    try:
        connection.request("GET", path, headers={"Connection": "close", "User-Agent": "kiosk-warden"})
        return connection.getresponse().status < 500
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        connection.close()


# ------------------------------------------------------------ looking at how things are

def notify_fill(text, args, english):
    for index, value in enumerate(args):
        if isinstance(value, (list, tuple)):
            value = value[1 if english else 0]
        text = text.replace("{%d}" % index, str(value))
    return text


class NotifySeen:
    """What one look found. unknown: what could not be looked at, so what was said about it before stands."""

    def __init__(self):
        self.found, self.unknown, self.drop, self.none, self.why, self.events = {}, set(), set(), {}, {}, []

    def add(self, key, kind, code, *args, grace=0, important=None):
        words = NOTIFY_WORDS[code]
        pair = lambda da, en: [notify_fill(da, args, False), notify_fill(en, args, True)]
        self.found[key] = {"kind": kind, "important": NOTIFY_KINDS[kind] if important is None else important, "grace": grace,
                           "title": pair(words[0], words[2]), "text": pair(words[1], words[3]), "good": pair(words[4], words[5])}

    def tell(self, kind, code, *args):
        """Something that happened, told once."""
        words = NOTIFY_WORDS[code]
        self.events.append({"kind": kind, "title": [notify_fill(words[0], args, False), notify_fill(words[2], args, True)],
                            "text": [notify_fill(words[1], args, False), notify_fill(words[3], args, True)]})

    def cannot(self, key):
        self.unknown.add(key)

    def known(self, key):
        return not any(key == part or key.startswith(part + ".") for part in self.unknown)


def notify_hour(value):
    return time.strftime("%H:%M", time.localtime(value))


def notify_see_standby(conf, seen):
    """The main server, the reserve and the AI standby: what Warden already knows about them."""
    if conf["broken"]:
        seen.add("ready.config", "ready", "config")
        for key in ("main", "standby", "ready.item", "ready.witness"):
            seen.cannot(key)
        return
    status = reserve_status(conf)
    main, witness = status["main"], status["witness"]
    watched = witness["text"] if witness and witness.get("state") == "ok" else ""
    if main["state"] != "up":
        seen.cannot("main.dead")  # only a server that answers can be said to have silent services, or working ones
    if main["state"] == "unset":
        seen.cannot("main.down")
        seen.none["main"] = ["Intet holder øje med hovedserveren", "Nothing watches the main server"]
    elif main["state"] == "down":
        since = [f"Intet svar siden kl. {notify_hour(main['since'])}." if main["since"] else "Der kommer intet svar fra den.",
                 f"No answer since {notify_hour(main['since'])}." if main["since"] else "It gives no answer."]
        seen.add("main.down", "main", "main_down", [since[0] + (" " + watched if watched else ""), since[1]], grace=120)
    elif main["state"] == "unknown":
        seen.cannot("main.down")
        seen.add("main.unknown", "main", "main_unknown", grace=1800, important=False)
    elif main["dead_since"]:
        seen.add("main.dead", "main", "main_dead", notify_hour(main["dead_since"]))

    items = status["items"]
    running = [i["name"] for i in items if i["running"]]
    names = ", ".join(running)[:300]
    if any(i["running"] is None for i in items):
        seen.cannot("standby.runs")
        seen.cannot("standby.stalled")
        seen.cannot("standby.danger")
    if running:
        seen.cannot("main.dead")  # the answers may be the reserve's own
        seen.add("standby.runs", "standby", "standby_runs", names, grace=60)  # a takeover takes a while
        if status["danger"]:
            seen.add("standby.danger", "standby", "standby_danger", names, grace=60)
    elif status["active"] and seen.known("standby.stalled"):
        seen.cannot("standby.runs")
        seen.add("standby.stalled", "standby", "standby_stalled", grace=300)
    row = status["run"]
    if row and row.get("state") in ("failed", "interrupted") and number(row.get("started")) and notify_clock() - row["started"] < 86400:
        what = "takeover" if row.get("what") == "takeover" else "giveback"
        seen.add(f"standby.failed.{int(row['started'])}", "standby", what + "_failed", clean(row.get("error")) or "Se siden Reserve.")

    for item in items:
        key = "ready.item." + item["id"]
        if item["running"] is not False:
            seen.cannot(key)
            continue
        wrong = [p for p in item["problems"] if p["level"] in ("block", "warn") and p["code"] in NOTIFY_PROBLEMS]
        if not wrong:
            continue
        kept = item.get("copy") or {}
        hours = int(max(0, notify_clock() - kept["ok_at"]) // 3600) if kept.get("ok_at") else 0
        text = [" ".join(notify_fill(NOTIFY_PROBLEMS[p["code"]][i], [hours], bool(i)) for p in wrong) for i in (0, 1)]
        seen.add(key, "ready", "not_ready", item["name"], text, grace=900)
    if witness and witness.get("state") not in (None, "ok"):
        if witness["state"] in ("silent", "disagree", "config") or main["state"] in ("up", "down"):
            english = {"silent": "It is not answering, so it may not be watching.",
                       "disagree": "It does not agree with this machine about the main server.",
                       "config": "Its setup is not valid."}.get(witness["state"], "It cannot tell how the main server is doing.")
            seen.add("ready.witness", "ready", "witness", [witness["text"], english], grace=1800)


def notify_see_ai(seen):
    found = standby()
    if found is None:
        return False
    if not found.get("ok"):
        seen.cannot("standby.ai")
        seen.cannot("ready.ai")
    elif re.fullmatch(r"(?i)active|aktiv|overtaget|takeover|primary", str(found.get("mode") or "")):
        seen.add("standby.ai", "standby", "ai_runs")
        seen.cannot("ready.ai")
    elif found.get("ready") is False:
        seen.add("ready.ai", "ready", "ai_not_ready", grace=900)
    return True


def notify_busy_apps():
    if not os.path.isdir(os.path.join(STATE, "jobs")):
        return set()
    return {j.get("app") for j in all_jobs() if j.get("state") in ("queued", "running")}


def notify_see_apps(conf, seen):
    """What should be running: apps set to start by themselves, apps of several parts that nobody stopped, the services
    Warden shows, and machines that crashed. Stopped by hand is not "down"."""
    singles = [s for s in all_specs() if s.get("mode", "always") == "always" and isinstance(s.get("id"), str)]
    stacks = [r for r in stack_all() if not os.path.lexists(stack_file(r["id"], ".off"))]
    busy = notify_busy_apps()
    try:
        items = containers() if singles else []
        parts = stack_containers() if stacks else []
        if items is None:
            raise Refused("Docker er ikke installeret")
    except Refused:
        items = None
        if singles or stacks:
            seen.cannot("apps.app")
            seen.add("apps.docker", "apps", "docker", grace=600)
    if items is not None:
        for spec in singles:
            key = "apps.app." + spec["id"]
            if spec["id"] in busy:
                seen.cannot(key)
                continue
            c = next((c for c in items if c["name"] == spec["id"] and c["app"] == spec["id"]), None)
            # "docker stop" ends a program with 0, 137 or 143; anything else ended by itself
            if not c or c["state"] in ("restarting", "dead") or c["health"] == "unhealthy" or \
                    not c["running"] and c["exit_code"] not in (0, 137, 143):
                seen.add(key, "apps", "app_down", clean(spec.get("name"), 60) or spec["id"], grace=300)
        for record in stacks:
            key = "apps.app." + record["id"]
            if record["id"] in busy:
                seen.cannot(key)
            elif stack_state(record, parts) != "running":
                seen.add(key, "apps", "app_down", clean(record.get("name"), 60) or record["id"], grace=300)
    for unit, name, _ in configured(conf["raw"], "services"):
        active = unit_show(unit).get("ActiveState")
        if not active:
            seen.cannot("apps.unit." + unit)
        elif active == "failed":
            seen.add("apps.unit." + unit, "apps", "app_down", name, grace=300)
    machines = [r for r in vm_records() if r["autostart"]]
    if machines:
        states = vm_states()
        if states is None:
            seen.cannot("apps.vm")
        else:
            for record in machines:
                if states.get(vm_domain(record["id"])) == "crashed":
                    seen.add("apps.vm." + record["id"], "apps", "app_down", clean(record["name"], 60), grace=300)


def notify_app_name(app):
    app = str(app or "")
    if app.startswith("vm-"):
        return next((clean(r["name"], 60) for r in vm_records() if "vm-" + r["id"] == app), app[3:])
    record = (read_spec(app) or stack_read(app) or {}) if APP_ID.fullmatch(app) else {}
    return clean(record.get("name"), 60) or clean(app, 40)


def notify_see_care(seen, state):
    """How the automatic care of apps went. The newest word about each app counts."""
    settings = care_settings()
    if not care_enabled(settings):
        seen.drop.update(k for k in state["problems"] if k.startswith("care."))
        seen.none["care"] = ["Ingen apps passes automatisk", "No apps are cared for automatically"]
        return
    now_, newest = notify_clock(), {}
    for row in care_results():
        kind, app, at = row.get("kind"), row.get("app"), row.get("at")
        if app not in settings["apps"] or not number(at):
            continue
        if kind in ("backup", "update", "proof"):
            newest[(kind, app)] = row
        if at > state["care_at"] and (kind == "new-version" or kind == "update" and row.get("ok") is True):
            seen.tell("care", "care_new" if kind == "new-version" else "care_updated", notify_app_name(app))
            state["care_at"] = at
    for (kind, app), row in newest.items():
        # an update that was not made is only news while the nights keep saying so; the user may have done it by hand
        if row.get("ok") is not True and (kind != "update" or now_ - row["at"] < 3 * 86400):
            seen.add(f"care.{kind}.{app}", "care", "care_" + kind, notify_app_name(app), clean(row.get("text"), 300))
    seen.drop.update(k for k in state["problems"] if k.startswith("care.") and k != "care.late" and k.split(".", 2)[2] not in settings["apps"])
    last = care_state().get("last_night")
    try:
        late = (datetime.date.fromisoformat(care_due(settings["hour"])[1]) - datetime.date.fromisoformat(last)).days
    except (TypeError, ValueError):
        seen.cannot("care.late")
        return
    if late > NOTIFY_CARE_LATE:
        seen.add("care.late", "care", "care_late", grace=3600)


def notify_see_servers(seen, state, user):
    """The machines on the page Servere, as the web part last saw them. The main server and the witness have their own."""
    try:
        data = json.loads(notify_user_file(user, "servers-status.json") or "{}")
        rows = data["machines"] if data["watching"] is True else None
        at = data["at"]
    except (ValueError, TypeError, KeyError, RecursionError):
        rows = at = None
    if not isinstance(rows, list) or not number(at):
        seen.drop.update(k for k in state["problems"] if k.startswith("servers."))
        seen.none["servers"] = ["Der bliver ikke holdt øje på siden Servere", "Watching is off on the Servers page"]
        return
    known = [r for r in rows[:40] if isinstance(r, dict) and isinstance(r.get("id"), str) and NOTIFY_SERVER.fullmatch(r["id"])]
    seen.drop.update(k for k in state["problems"] if k.startswith("servers.") and k[8:] not in {r["id"] for r in known})
    if not -60 <= notify_clock() - at <= NOTIFY_SERVERS_STALE:
        seen.cannot("servers")
        seen.why["servers"] = ["Siden Servere har ikke set efter for nylig", "The Servers page has not looked recently"]
        return
    for row in known:
        key = "servers." + row["id"]
        if row.get("state") == "down":
            since = row["since"] if number(row.get("since")) and 0 < row["since"] <= notify_clock() else at
            seen.add(key, "servers", "server_down", clean(row.get("name"), 40) or "?", notify_hour(since), grace=60)
        elif row.get("state") not in ("up", "trouble"):
            seen.cannot(key)


def notify_see_power(seen, state):
    """A start after a stop nobody asked for, told once per start."""
    boot = read_text(BOOT_ID).strip().replace("-", "")
    before, state["boot_seen"] = state["boot_seen"], boot
    if not before or before == boot:
        return
    boots = events_boots(2)
    if not boots or boots[-1]["boot"] != boot or boots[-1]["ending"] == "unknown":
        seen.why["power"] = ["Det kan ikke læses, hvordan maskinen sidst blev slukket", "It cannot be read how the machine was last switched off"]
        seen.cannot("power")
    elif boots[-1]["ending"] == "unplanned":
        seen.tell("power", "power")


def notify_see_logins(seen, state, user):
    """Refused sign-ins, from the web part's own list of events."""
    text = notify_user_file(user, "timeline.jsonl", 2_000_000)
    if text is None:
        return  # no list yet: nobody has been refused
    now_, found, newest = notify_clock(), [], state["login_at"]
    for line in text.splitlines():
        if '"login_blocked"' not in line:
            continue
        try:
            row = json.loads(line)
            at, who = row["t"], row["a"][0]
            who = str(ipaddress.ip_address(who)) if who != "=outside" else ""
        except (ValueError, TypeError, KeyError, IndexError, RecursionError):
            continue
        if number(at) and state["login_at"] < at <= now_ + 60:
            newest = max(newest, at)
            found.append(who)
    if found and now_ - state["login_told"] >= NOTIFY_LOGIN_GAP:
        homes = list(dict.fromkeys(w for w in found if w))[:3]
        outside = "" in found
        seen.tell("login", "login", [", ".join(homes + ["en adresse udefra"] * outside), ", ".join(homes + ["an outside address"] * outside)])
        state["login_told"] = now_
    state["login_at"] = newest


def notify_see_disks(seen, state):
    """SMART, at most every half hour, and a sleeping disk is left asleep."""
    now_ = notify_clock()
    try:
        names = sorted(n for n in os.listdir(NOTIFY_SYS_BLOCK)
                       if DISK_KNAME.fullmatch(n) and read_text(os.path.join(NOTIFY_SYS_BLOCK, n, "size")).strip() not in ("", "0"))
    except OSError:
        seen.cannot("disks")
        return
    by_id, folder = {}, disk_dev("/dev/disk/by-id")
    for link in sorted(os.listdir(folder), key=lambda n: (next((i for i, p in enumerate(DISK_BYID_ORDER) if n.startswith(p)), 99), n)) \
            if os.path.isdir(folder) else []:
        if DISK_BYID.fullmatch(link):
            by_id.setdefault(os.path.basename(os.path.realpath(os.path.join(folder, link))), link)
    ask = now_ - state["smart_at"] >= NOTIFY_SMART_SECONDS or now_ < state["smart_at"]
    kept, until = {}, time.monotonic() + NOTIFY_LOOK_SECONDS / 2
    for kname in names:
        ident = by_id.get(kname, kname)
        row = state["smart"].get(ident)
        if time.monotonic() > until:  # one that hangs must not keep the look from ever ending
            row = row if isinstance(row, dict) else {"state": "unknown", "notes": [], "name": kname}
        elif ask or not isinstance(row, dict):
            health = disk_health(kname)
            if "smartmontools er ikke installeret" in health["notes"]:
                seen.cannot("disks")
                seen.why["disks"] = ["Værktøjet til at læse diskens helbred mangler", "The tool that reads disk health is missing"]
                return
            name = clean(read_text(os.path.join(NOTIFY_SYS_BLOCK, kname, "device/model")), 60) or kname
            if health["state"] in ("ok", "warn", "fail"):
                row = {"state": health["state"], "notes": health["notes"], "name": name}
            elif not isinstance(row, dict):  # asleep or silent and never heard from
                row = {"state": "unknown", "notes": [], "name": name}
            # otherwise what it said last still stands
        if row.get("state") == "unknown":
            seen.cannot("disks." + ident)
            seen.why["disks"] = ["Mindst én disk fortæller ikke, hvordan den har det", "At least one disk does not say how it is"]
        kept[ident] = row
        bad = [n for n in row.get("notes") or [] if n in NOTIFY_HEALTH]
        if row.get("state") == "fail" or bad:
            seen.add("disks." + ident, "disks", "disk_fail", row["name"],
                     [". ".join(n.rstrip(".") for n in bad) + ".", ". ".join(NOTIFY_HEALTH[n].rstrip(".") for n in bad) + "."]
                     if bad else ["Disken melder selv fejl.", "The disk itself reports that it is failing."])
        if "Disken er meget varm" in (row.get("notes") or []):
            seen.add("disks." + ident + ".hot", "disks", "disk_hot", row["name"], grace=1800, important=False)
    # a disk that was taken out is not "fine again": what was said about it is just forgotten
    seen.drop.update(k for k in state["problems"] if k.startswith("disks.") and
                     not any(k in ("disks." + i, "disks." + i + ".hot") for i in [*kept, *(by_id.get(n, n) for n in names)]))
    state["smart"] = kept
    if ask:
        state["smart_at"] = now_


def notify_mounts():
    """[(mount point, device)] of real drives, each device once."""
    found, devices = [], set()
    for line in read_text(NOTIFY_MOUNTS).splitlines():
        cols = line.split()
        if len(cols) < 3 or not cols[0].startswith("/dev/") or cols[0].startswith("/dev/loop") or cols[2] in ("squashfs", "iso9660", "udf"):
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), cols[1])
        if cols[0] in devices or point.startswith(("/boot", "/var/lib/docker", "/snap")):
            continue
        devices.add(cols[0])
        found.append((point, cols[0]))
    return found


def notify_see_full(conf, seen, state):
    mounts = notify_mounts()
    if not mounts:
        seen.cannot("full")
        return
    for point, _ in mounts:
        key = "full." + point
        try:
            use = shutil.disk_usage(point)
        except OSError:
            seen.cannot(key)
            continue
        if use.used + use.free <= 0:
            continue
        percent = 100 * use.used / (use.used + use.free)
        places = [p for p in conf["places"] if path_inside(p["path"], point) and
                  not any(o != point and path_inside(o, point) and path_inside(p["path"], o) for o, _ in mounts)]
        least = max([p["min_free_gb"] for p in places] or [conf["min_free_gb"]])
        # once told, it has to get clearly better before it counts as good again
        loose = 2 if key in state["problems"] else 0
        if percent >= NOTIFY_FULL_PERCENT - loose or use.free / 1e9 < least * (1.1 if loose else 1) and percent >= 85 - loose:
            own = next((p for p in places if p["id"] != "system"), None)
            name = ["Systemdisken", "The system disk"] if point == "/" else clean(own["name"] if own else point, 80)
            seen.add(key, "full", "full", name, int(use.free / 1e9), int(percent), grace=600)
    seen.drop.update(k for k in state["problems"] if k.startswith("full.") and k[5:] not in [p for p, _ in mounts])


def notify_see_drives(conf, seen):
    """Drives in use: taken into use on the Drives page, or listed as a place in machine.json."""
    rows = conf["raw"].get("places")
    paths = [r["path"] for r in rows if isinstance(r, dict) and isinstance(r.get("path"), str)] if isinstance(rows, list) else []
    covered = []
    for name, uuid_ in disk_units()[0].items():
        point = os.path.join(DRIVES, name)
        if not any(path_inside(p, point) for p in paths):
            continue
        covered.append(point)
        if not os.path.exists(disk_dev("/dev/disk/by-uuid/" + uuid_)) or not os.path.ismount(point) or disk_dead(point):
            seen.add("drive." + name, "drive", "drive", name, grace=120)
    for row in conf["bad_places"]:
        if row["id"] and row["error"].startswith(("Drevet er ikke sat i", "Mappen findes ikke")) and \
                not any(path_inside(row["path"], p) for p in covered):
            seen.add("drive.place." + row["id"], "drive", "drive", row["name"] or row["id"], grace=120)


def notify_see_screen(seen, kiosk):
    if kiosk is None:
        seen.cannot("screen")
        seen.none["screen"] = ["Det vides ikke, hvilken side skærmen viser", "It is not known which page the screen shows"]
        return
    answers_ = notify_page_answers(kiosk.get("KIOSK_URL") or "")
    if answers_ is None:
        seen.cannot("screen")
        seen.none["screen"] = ["Skærmens side er ikke en web-adresse", "The screen's page is not a web address"]
    elif not answers_:
        seen.add("screen.page", "screen", "screen", grace=300)


def notify_see_jobs(conf, seen, state):
    """Warden's own jobs that failed since the messages were turned on (told once), and failed systemd units."""
    done = set(state["seen_jobs"])
    rows = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    for job in rows:
        jid = job.get("id")
        if job.get("state") != "failed" or jid in done:
            continue
        done.add(jid)
        if number(job.get("t")) and job["t"] * 1000 >= state["epoch"] and notify_clock() - job["t"] < 2 * 86400:
            what = str(job.get("what") or "").removeprefix("stack-")
            words = NOTIFY_JOBS.get("restore" if what == "care-restore" else "vm" if what.startswith("vm-") else what) or NOTIFY_JOBS[""]
            name = notify_app_name(job.get("app"))
            seen.tell("jobs", "job", notify_fill(words[0], [name], False) + ": " + (clean(job.get("error")) or "ukendt fejl"),
                      notify_fill(words[1], [name], True) + ": see Kiosk Warden.")
    state["seen_jobs"] = sorted(done & {j.get("id") for j in rows})
    code, out = run(["systemctl", "list-units", "--state=failed", "--plain", "--no-legend", "--no-pager"], merge=False)
    if code:
        seen.cannot("jobs")
        return
    elsewhere = {u["unit"] for u in standby_units(conf["raw"])} | {u for u, _, _ in configured(conf["raw"], "services")} | \
        {r.get("test_unit") for r in conf["reserve"].values()}
    for line in out.splitlines():
        unit = next((w for w in line.split()[:2] if UNIT.fullmatch(w)), "")
        if unit and unit not in elsewhere and not unit.startswith(("kiosk-warden-job-", "kiosk-warden-reserve-", NOTIFY_UNIT)):
            seen.add("jobs.unit." + unit, "jobs", "unit", unit[:-len(".service")], grace=60)


def notify_look(conf, cfg, state, kiosk):
    """Everything, one part at a time: a part that breaks makes only its own things unknown. While a takeover or handback
    is under way only the main server and the reserve are looked at."""
    seen = NotifySeen()
    kinds = cfg["kinds"]
    record = reserve_record()
    moving = run_active(record) or queued(record["run"])
    until = time.monotonic() + NOTIFY_LOOK_SECONDS

    def part(prefixes, work, *args, always=False):
        if (moving or time.monotonic() > until) and not always:
            for prefix in prefixes:
                seen.cannot(prefix)
            return None
        try:
            return work(*args)
        except Exception:  # noqa: BLE001 - see above
            print(traceback.format_exc(), file=sys.stderr)
            for prefix in prefixes:
                seen.cannot(prefix)
            return None

    part(["main", "standby", "ready"], notify_see_standby, conf, seen, always=True)
    ai = part(["standby.ai", "ready.ai"], notify_see_ai, seen)
    if not conf["broken"] and not reserve_rows(conf) and not ai:
        for kind in ("standby", "ready"):
            seen.none[kind] = ["Ingen reserve sat op", "No standby is set up"]
    for kind, work, args in (("servers", notify_see_servers, (seen, state, cfg["user"])), ("apps", notify_see_apps, (conf, seen)),
                             ("care", notify_see_care, (seen, state)), ("power", notify_see_power, (seen, state)),
                             ("login", notify_see_logins, (seen, state, cfg["user"])),
                             ("full", notify_see_full, (conf, seen, state)), ("drive", notify_see_drives, (conf, seen)),
                             ("screen", notify_see_screen, (seen, kiosk)), ("jobs", notify_see_jobs, (conf, seen, state)),
                             ("disks", notify_see_disks, (seen, state))):  # last: asking slow disks may take the longest
        if kinds[kind]:
            part([kind], work, *args)
    # what happens while a kind is off is not told when it is turned on again
    if not kinds["care"]:
        state["care_at"] = notify_clock()
    if not kinds["login"]:
        state["login_at"] = notify_clock()
    if not kinds["power"]:
        state["boot_seen"] = read_text(BOOT_ID).strip().replace("-", "")
    return seen


# ------------------------------------------------------------ what to tell

def notify_event(state, key, kind, important, type_, title, text):
    state["outbox"].append({"key": key, "kind": kind, "important": important, "type": type_, "title": title, "text": text,
                            "at": notify_clock(), "tried": False})


def notify_is_quiet(quiet, when=None):
    if not quiet["on"] or quiet["from"] == quiet["to"]:
        return False
    at = time.strftime("%H:%M", time.localtime(notify_clock() if when is None else when))
    start, end = quiet["from"], quiet["to"]
    return start <= at < end if start < end else at >= start or at < end


def notify_update(state, cfg, seen):
    now_ = notify_clock()
    problems, recent = state["problems"], state["recent"]
    boot = read_text(BOOT_ID).strip()
    if state["checked"] and (now_ - state["checked"] > 600 or now_ < state["checked"]) or boot != state["boot"]:
        for row in problems.values():  # nobody looked in between, so "wrong for so long" cannot be said
            if not row.get("told"):
                row["first"] = now_
    state["boot"] = boot
    for key in [k for k, row in problems.items() if k in seen.drop or not cfg["kinds"].get(row.get("kind"))]:
        del problems[key]
    state["outbox"] = [e for e in state["outbox"] if cfg["kinds"].get(e.get("kind"))]
    for key, found in seen.found.items():
        if not cfg["kinds"][found["kind"]]:
            continue
        row = problems.get(key)
        if not row:
            old = recent.get(key) or {}
            flaps = old.get("flaps", 0) if now_ - old.get("cleared", 0) < NOTIFY_FLAP_SECONDS else 0
            row = problems[key] = {"first": now_, "told": 0, "reminded": 0, "flaps": flaps, "gone": 0}
        row.update({k: found[k] for k in ("kind", "important", "title", "text", "good")}, gone=0)
        # something that comes and goes has to stay longer each time before it is told again
        grace = min(max(found["grace"], 300) * 2 ** row["flaps"], 6 * 3600) if row["flaps"] else found["grace"]
        if not row["told"]:
            if now_ - row["first"] >= grace:
                notify_event(state, key, row["kind"], row["important"], "bad", row["title"], row["text"])
                row["told"] = now_
        elif found["good"][0] and now_ - row["told"] >= NOTIFY_REMIND[min(row["reminded"], len(NOTIFY_REMIND) - 1)]:
            state["outbox"] = [e for e in state["outbox"] if not (e["key"] == key and e["type"] == "still")]
            notify_event(state, key, row["kind"], row["important"], "still",
                         ["Stadig: " + row["title"][0], "Still: " + row["title"][1]], row["text"])
            row.update(told=now_, reminded=row["reminded"] + 1)
    for key in [k for k in problems if k not in seen.found]:
        row = problems[key]
        if not seen.known(key):
            row["gone"] = 0
            continue
        row["gone"] = row["gone"] or now_
        if now_ - row["gone"] < NOTIFY_CLEAR_SECONDS:
            continue
        del problems[key]
        if not row["told"]:
            continue
        recent[key] = {"cleared": now_, "flaps": min(row["flaps"] + 1, 8)}
        waiting = [e for e in state["outbox"] if e["key"] == key]
        # came and went in the quiet hours without ever being tried: there is nothing left to say
        if waiting and not row["important"] and not any(e["tried"] for e in waiting) and notify_is_quiet(cfg["quiet"]):
            state["outbox"] = [e for e in state["outbox"] if e["key"] != key]
        elif row["good"][0]:
            notify_event(state, key, row["kind"], row["important"], "good", row["good"], ["", ""])
    for event in seen.events:
        if cfg["kinds"][event["kind"]]:
            notify_event(state, "", event["kind"], NOTIFY_KINDS[event["kind"]], "event", event["title"], event["text"])
    state["recent"] = {k: v for k, v in recent.items() if now_ - v.get("cleared", 0) < NOTIFY_FLAP_SECONDS}
    state["outbox"] = [e for e in state["outbox"] if now_ - e.get("at", 0) < NOTIFY_OUTBOX_SECONDS][-NOTIFY_OUTBOX:]

    view = {}
    for kind in NOTIFY_KINDS:
        wrong = [row["title"] for row in problems.values() if row.get("kind") == kind]
        word = "off" if not cfg["kinds"][kind] else "bad" if wrong else "none" if kind in seen.none else \
            "unknown" if any(u == kind or u.startswith(kind + ".") for u in seen.unknown) else "ok"
        view[kind] = {"state": word, "problems": wrong[:8], "note": seen.none.get(kind) or seen.why.get(kind)}
    state["kinds"] = view


def notify_message(events, name, lang):
    """(title, text, high) for one message about all of them."""
    i = 1 if lang == "en" else 0
    now_ = notify_clock()
    events = sorted(events, key=lambda e: (not e["important"], e["at"]))
    high = any(e["important"] and e["type"] in ("bad", "still") for e in events)
    head = lambda e: ("OK: " if e["type"] == "good" else "") + e["title"][i]
    if len(events) == 1:
        one = events[0]
        text = one["text"][i] or head(one)
        if now_ - one["at"] > 600:
            text += f" ({'at' if i else 'kl.'} {notify_hour(one['at'])})"
        return f"{name}: {head(one)}"[:250], text[:1000], high
    lines, size = [], 0
    for event in events:
        when = f"{notify_hour(event['at'])} " if now_ - event["at"] > 600 else ""
        line = f"• {when}{head(event)}" + (f" - {event['text'][i]}" if event["text"][i] else "")
        line = line[:240]
        if size + len(line) > 930:
            break
        lines.append(line)
        size += len(line) + 1
    if len(lines) < len(events):
        more = len(events) - len(lines)
        lines.append(f"... {more} more. See Kiosk Warden." if i else f"... og {more} mere. Se Kiosk Warden.")
    title = f"{name}: {len(events)} " + ("messages" if i else "beskeder")
    return title, "\n".join(lines), high


def notify_deliver(cfg, state, name, lang):
    """One message with everything that may go now. True when the state changed."""
    now_ = notify_clock()
    quiet = notify_is_quiet(cfg["quiet"])
    send_ = state["send"]
    state["sent"] = [t for t in state["sent"] if number(t) and 0 <= now_ - t < 86400]
    full = len(state["sent"]) >= NOTIFY_DAY_LIMIT
    ready = [e for e in state["outbox"] if e["important"] or not (quiet or full)]
    if not ready or number(send_.get("next")) and now_ < send_["next"] <= now_ + 3600:
        return False
    title, text, high = notify_message(ready, name, lang)
    try:
        notify_send(cfg, title, text, high)
    except NotifyUnsent as exc:
        fails = send_.get("fails", 0) + 1
        for event in ready:
            event["tried"] = True
        state["send"] = {**send_, "fails": fails, "next": now_ + min(60 * 2 ** min(fails - 1, 10), 300), "error": exc.code,
                         "arg": exc.arg}
        return True
    state["outbox"] = [e for e in state["outbox"] if e not in ready]
    state["send"] = {"fails": 0, "next": 0, "error": "", "arg": "", "ok_at": now_, "title": title}
    state["sent"].append(now_)
    return True


# ------------------------------------------------------------ sending, over https only

def notify_usable(ip, public):
    try:
        found = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    found = getattr(found, "ipv4_mapped", None) or found
    if found.is_loopback or found.is_link_local or found.is_multicast or found.is_unspecified or found.is_reserved:
        return False
    return found.is_global or not public


def notify_literal(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def notify_doh(host):
    """Asks a public DNS server over https (by its number, so no DNS is needed)."""
    for server in NOTIFY_DOH:
        connection = http.client.HTTPSConnection(server, 443, timeout=NOTIFY_SECONDS, context=ssl.create_default_context())
        try:
            connection.request("GET", "/dns-query?type=A&name=" + urllib.parse.quote(host), headers={"accept": "application/dns-json"})
            reply = connection.getresponse()
            data = json.loads(reply.read(65536)) if reply.status == 200 else {}
            found = [r["data"] for r in data.get("Answer") or [] if isinstance(r, dict) and r.get("type") == 1
                     and notify_usable(str(r.get("data")), True)]
            if found:
                return found
        except (OSError, ValueError, AttributeError, http.client.HTTPException, RecursionError):
            continue
        finally:
            connection.close()
    return []


def notify_addresses(host):
    """The addresses to try, never this machine itself."""
    try:
        found = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        # a name of the house's own is never asked about outside the house
        private = "." not in host or host.lower().endswith(NOTIFY_PRIVATE_NAMES) or notify_literal(host)
        found = [] if private else notify_doh(host)
        if not found:
            raise NotifyUnsent("dns") from None
    usable = [ip for ip in found if notify_usable(ip, False)]
    if not usable:
        raise NotifyUnsent("address")
    return sorted(usable, key=lambda ip: ":" in ip)[:4]


class NotifyConnection(http.client.HTTPSConnection):
    """https to an address that was looked at first, with the certificate checked against the name."""

    def __init__(self, host, port, ip):
        self.notify_context = ssl.create_default_context()
        super().__init__(host, port, timeout=NOTIFY_SECONDS, context=self.notify_context)
        self.notify_ip = ip

    def connect(self):
        raw = socket.create_connection((self.notify_ip, self.port), self.timeout)
        try:
            self.sock = self.notify_context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def notify_post(host, port, path, body, headers):
    """(status, answer). No proxy and no redirect."""
    for ip in notify_addresses(host):
        connection = NotifyConnection(host, port, ip)
        try:
            try:
                connection.connect()
            except ssl.SSLCertVerificationError:
                raise NotifyUnsent("cert") from None
            except (OSError, ValueError):
                continue  # nothing was sent: try the next address
            try:
                connection.request("POST", path, body=body, headers={"User-Agent": "kiosk-warden", "Connection": "close", **headers})
                reply = connection.getresponse()
                return reply.status, reply.read(4096)
            except (OSError, ValueError, http.client.HTTPException):
                raise NotifyUnsent("timeout") from None
        finally:
            connection.close()
    raise NotifyUnsent("connect")


def notify_send(cfg, title, text, high=False):
    if cfg["service"] == "pushover":
        keys = cfg["pushover"]
        body = urllib.parse.urlencode({"token": keys["token"], "user": keys["user"], "title": title, "message": text,
                                       "priority": 1 if high else 0}).encode()
        status, answer_ = notify_post(NOTIFY_PUSHOVER, 443, "/1/messages.json", body,
                                      {"Content-Type": "application/x-www-form-urlencoded"})
        try:
            data = json.loads(answer_)
            data = data if isinstance(data, dict) else {}
        except (ValueError, RecursionError):
            data = {}
        if status == 200 and data.get("status") == 1:
            return
        errors = " ".join(str(e) for e in data.get("errors") or [] if isinstance(e, str)).lower() \
            if isinstance(data.get("errors"), list) else ""
        if status == 429:
            raise NotifyUnsent("pushover_limit")
        if "token" in errors:
            raise NotifyUnsent("pushover_token")
        if "user" in errors and "valid" in errors:
            raise NotifyUnsent("pushover_user")
        if 400 <= status < 500:
            raise NotifyUnsent("pushover_refused")
        raise NotifyUnsent("status", str(status))
    keys = cfg["ntfy"]
    body = json.dumps({"topic": keys["topic"], "title": title, "message": text, "priority": 4 if high else 3}).encode()
    headers = {"Content-Type": "application/json"}
    if keys.get("token"):
        headers["Authorization"] = "Bearer " + keys["token"]
    status, _ = notify_post(keys["host"], keys.get("port") or 443, "/", body, headers)
    if status in (401, 403):
        raise NotifyUnsent("ntfy_auth")
    if status == 429:
        raise NotifyUnsent("ntfy_limit")
    if status != 200:
        raise NotifyUnsent("status", str(status))


# ------------------------------------------------------------ the commands

def notify_check(conf):
    cfg = notify_config()
    if not cfg["enabled"] or not notify_ready(cfg):
        return {"checked": False}
    with Lock("_notify-check", 0) as lock:
        if not lock.got:
            return {"checked": False, "busy": True}
        state = notify_load(cfg)
        kiosk = notify_kiosk_conf(cfg["user"])
        seen = notify_look(conf, cfg, state, kiosk)
        notify_update(state, cfg, seen)
        state["checked"] = notify_clock()
        notify_save(state)  # first: what is waiting must survive whatever happens while it is sent
        cfg = notify_config()  # it may have been turned off while we looked
        if cfg["enabled"] and cfg["epoch"] == state["epoch"] and notify_ready(cfg):
            name = clean((kiosk or {}).get("KIOSK_NAME"), 40) or "Kiosk Warden"
            lang = "en" if (kiosk or {}).get("UI_LANGUAGE") == "en" else "da"
            if notify_deliver(cfg, state, name, lang):
                notify_save(state)
    return {"checked": True, "waiting": len(state["outbox"])}


def notify_tail(value):
    return value[-4:] if isinstance(value, str) and len(value) >= 8 else ""


def notify_unit(ext):
    return os.path.join(NOTIFY_UNITS, NOTIFY_UNIT + ext)


def notify_reason(code, arg=""):
    return {"text": NOTIFY_SEND.get(code, ""), "arg": clean(str(arg), 10)} if code else None


def notify_status(conf):
    cfg = notify_config()
    state = notify_read_state()
    if state.get("epoch") != cfg["epoch"] or not cfg["enabled"]:
        state = {}
    send_ = state.get("send") if isinstance(state.get("send"), dict) else {}
    view = state.get("kinds") if isinstance(state.get("kinds"), dict) else {}
    pushover, ntfy = cfg["pushover"] or {}, cfg["ntfy"] or {}
    server = ntfy.get("host", "") + (f":{ntfy['port']}" if ntfy.get("port") not in (None, 443) else "")
    timer = os.path.exists(notify_unit(".timer")) and unit_show(NOTIFY_UNIT + ".timer").get("ActiveState") == "active"
    checked = state.get("checked") if number(state.get("checked")) else 0
    return {"enabled": cfg["enabled"], "service": cfg["service"], "timer": timer,
            "pushover": {"set": bool(cfg["pushover"]), "tail": notify_tail(pushover.get("user"))},
            "ntfy": {"set": bool(cfg["ntfy"]), "server": server, "tail": notify_tail(ntfy.get("topic")), "token": bool(ntfy.get("token"))},
            "quiet": cfg["quiet"],
            "kinds": [{"id": kind, "on": cfg["kinds"][kind], "important": important,
                       "state": (view.get(kind) or {}).get("state") if checked and cfg["kinds"][kind] else None,
                       "problems": (view.get(kind) or {}).get("problems") or [], "note": (view.get(kind) or {}).get("note")}
                      for kind, important in NOTIFY_KINDS.items()],
            "checked": int(checked) or None, # never looked counts from when it was turned on
            "stale": bool(cfg["enabled"] and (not timer or notify_clock() - (checked or cfg["epoch"] / 1000) > 600)),
            "waiting": len(state.get("outbox") or []), "sent_at": int(send_["ok_at"]) if number(send_.get("ok_at")) else None,
            "error": notify_reason(send_.get("error"), send_.get("arg")) if state.get("outbox") else None}


def notify_address(value):
    """{"host", "port", "topic"} of a topic name, or of https://server/topic."""
    value = value.strip()
    if NOTIFY_TOPIC.fullmatch(value):
        return {"host": NOTIFY_NTFY, "port": 443, "topic": value}
    if "://" not in value:
        value = "https://" + value
    if not value.lower().startswith("https://"):
        raise Refused(NOTIFY_E_HTTPS)
    try:
        parts = urllib.parse.urlsplit(value)
        host, port = parts.hostname or "", parts.port or 443
    except ValueError:
        raise Refused(NOTIFY_E_ADDRESS) from None
    topic = parts.path.strip("/")
    literal = notify_literal(host)
    if parts.username is not None or parts.password is not None or parts.query or parts.fragment or not 0 < port < 65536 or \
            not (literal and notify_usable(host, False) or not literal and NOTIFY_HOST.fullmatch(host)) or \
            host.lower() == "localhost" or host.lower().endswith(".localhost") or not NOTIFY_TOPIC.fullmatch(topic):
        raise Refused(NOTIFY_E_ADDRESS)
    return {"host": host.lower(), "port": port, "topic": topic}


def notify_apply(cfg, raw):
    """cfg with what the user sent; every field is checked."""
    if not isinstance(raw, dict) or set(raw) - {"enabled", "service", "pushover", "ntfy", "kinds", "quiet", "forget"}:
        raise Refused(NOTIFY_E_BAD)
    cfg = copy.deepcopy(cfg)
    flag = lambda value: value if isinstance(value, bool) else None
    text = lambda value: value.strip() if isinstance(value, str) and len(value) <= 300 else ""
    if "pushover" in raw:
        row = raw["pushover"]
        if not isinstance(row, dict) or set(row) - {"user", "token"}:
            raise Refused(NOTIFY_E_BAD)
        keys = dict(cfg["pushover"] or {})
        for field, why in (("user", NOTIFY_E_USER_KEY), ("token", NOTIFY_E_APP_KEY)):
            if text(row.get(field)):
                keys[field] = text(row[field])
            if not NOTIFY_PUSHOVER_KEY.fullmatch(keys.get(field) or ""):
                raise Refused(why)
        cfg["pushover"] = keys
    if "ntfy" in raw:
        row = raw["ntfy"]
        if not isinstance(row, dict) or set(row) - {"address", "token"}:
            raise Refused(NOTIFY_E_BAD)
        old = cfg["ntfy"] or {}
        address = notify_address(text(row.get("address"))) if text(row.get("address")) else \
            {k: old[k] for k in ("host", "port", "topic") if k in old}
        if not address:
            raise Refused(NOTIFY_E_ADDRESS)
        token = text(row.get("token"))
        if token and not NOTIFY_TOKEN.fullmatch(token):
            raise Refused(NOTIFY_E_TOKEN)
        # a saved token only ever goes to the server it was saved for
        same = address.get("host") == old.get("host") and address.get("port") == old.get("port")
        cfg["ntfy"] = {**address, "token": token or (old.get("token") or "" if same else "")}
    if "service" in raw:
        if raw["service"] not in ("pushover", "ntfy"):
            raise Refused(NOTIFY_E_BAD)
        cfg["service"] = raw["service"]
    if "kinds" in raw:
        row = raw["kinds"]
        if not isinstance(row, dict) or set(row) - set(NOTIFY_KINDS) or any(flag(v) is None for v in row.values()):
            raise Refused(NOTIFY_E_BAD)
        cfg["kinds"] = {**cfg["kinds"], **row}
    if "quiet" in raw:
        row = raw["quiet"]
        if not isinstance(row, dict) or set(row) - {"on", "from", "to"} or "on" in row and flag(row["on"]) is None:
            raise Refused(NOTIFY_E_BAD)
        if any(not isinstance(row[k], str) or not NOTIFY_CLOCK.fullmatch(row[k]) for k in ("from", "to") if k in row):
            raise Refused(NOTIFY_E_CLOCK)
        cfg["quiet"] = {**cfg["quiet"], **row}
    if "forget" in raw:
        if raw["forget"] not in ("pushover", "ntfy"):
            raise Refused(NOTIFY_E_BAD)
        cfg[raw["forget"]] = None
        if cfg["service"] == raw["forget"]:
            cfg.update(service="", enabled=False)
    if "enabled" in raw:
        if flag(raw["enabled"]) is None:
            raise Refused(NOTIFY_E_BAD)
        cfg["enabled"] = raw["enabled"]
    if cfg["enabled"] and not notify_ready(cfg):
        raise Refused(NOTIFY_E_KEYS)
    return cfg


def notify_timer_on(conf):
    record = reserve_record()
    if run_active(record) or queued(record["run"]) or any(runs for _, runs in item_states(reserve_rows(conf))):
        raise Refused(NOTIFY_E_BUSY)
    units = {".service": "[Unit]\nDescription=Kiosk Warden: phone messages, one look\n\n"
                         f"[Service]\nType=oneshot\nExecStart={HELPER} notify check\n"
                         "Nice=10\nIOSchedulingClass=idle\nMemoryMax=160M\nOOMScoreAdjust=500\nTimeoutStartSec=180\n"
                         "StandardOutput=null\nLogLevelMax=notice\n",  # once a minute: only trouble goes to the journal
             ".timer": "[Unit]\nDescription=Kiosk Warden: phone messages, every minute\n\n"
                       "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=60\nAccuracySec=10\n\n[Install]\nWantedBy=timers.target\n"}
    try:
        for ext, body in units.items():
            atomic_write(notify_unit(ext), body, 0o644)
            os.chmod(notify_unit(ext), 0o644)
    except OSError:
        notify_timer_off()
        raise Refused(NOTIFY_E_TIMER) from None
    run(["systemctl", "daemon-reload"], timeout=60)
    code, _ = run(["systemctl", "enable", "--now", NOTIFY_UNIT + ".timer"], timeout=60)
    if code:
        notify_timer_off()
        raise Refused(NOTIFY_E_TIMER)


def notify_timer_off():
    if not any(os.path.lexists(notify_unit(ext)) for ext in (".timer", ".service")):
        return
    run(["systemctl", "disable", "--now", NOTIFY_UNIT + ".timer"], timeout=60)
    for ext in (".timer", ".service"):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(notify_unit(ext))
    run(["systemctl", "daemon-reload"], timeout=60)


def notify_set(conf, raw):
    with Lock("_notify-conf", 10) as lock:
        if not lock.got:
            raise Refused("Prøv igen om lidt.")
        old = notify_config()
        cfg = notify_apply(old, raw)
        user = os.environ.get("SUDO_USER", "")
        if NOTIFY_USER.fullmatch(user) and user != "root":
            cfg["user"] = user
        if cfg["enabled"] and not old["enabled"]:
            cfg["epoch"] = int(notify_clock() * 1000)  # a new start: nothing old is sent
        if cfg["enabled"] and not (old["enabled"] and os.path.exists(notify_unit(".timer"))):
            notify_timer_on(conf)
        atomic_write(os.path.join(state_dir("notify"), "config.json"), json.dumps(cfg) + "\n")
        if not cfg["enabled"]:
            notify_timer_off()
    return notify_status(conf)


def notify_test():
    cfg = notify_config()
    if not notify_ready(cfg):
        raise Refused(NOTIFY_E_KEYS)
    stamp_ = os.path.join(state_dir("notify"), "test.at")
    last = read_text(stamp_).strip()
    if last.isdigit() and 0 <= notify_clock() - int(last) < NOTIFY_TEST_GAP:
        raise Refused(NOTIFY_E_WAIT)
    atomic_write(stamp_, str(int(notify_clock())))
    user = os.environ.get("SUDO_USER", "")
    kiosk = notify_kiosk_conf(user if NOTIFY_USER.fullmatch(user) and user != "root" else cfg["user"]) or {}
    name = clean(kiosk.get("KIOSK_NAME"), 40) or "Kiosk Warden"
    english = kiosk.get("UI_LANGUAGE") == "en"
    try:
        notify_send(cfg, f"{name}: " + ("test" if english else "prøve"),
                    "It works. This is what a message from Kiosk Warden looks like." if english else
                    "Det virker. Sådan ser en besked fra Kiosk Warden ud.")
    except NotifyUnsent as exc:
        return {"sent": False, **notify_reason(exc.code, exc.arg)}
    return {"sent": True, "text": NOTIFY_SENT[cfg["service"]], "arg": ""}


def notify_command(conf, args):
    if args == ["notify", "status"]:
        return notify_status(conf)
    if args == ["notify", "set"]:
        return notify_set(conf, read_stdin())
    if args == ["notify", "test"]:
        return notify_test()
    if args == ["notify", "check"]:
        return notify_check(conf)
    raise Refused("Ukendt handling")


HANDLERS["notify"] = notify_command


# ---- rootsrc/71_care.py
# Automatic care of apps: a nightly copy of chosen apps to a chosen place, "there is a new version", an optional update at
# night that takes a copy first, and a monthly check that a copy can still be read. Everything is off until it is turned on.
# The copy and the update themselves are the ones the apps already have (work_backup, stack_work_update, ...): this file only
# decides when, keeps the copies, and says how it went. Standby apps and locked containers are never touched, and nothing
# starts while the standby runs or a takeover is under way; a takeover in the middle of a night stops the night.
# One job at a time: the lock name "disk-kw:care" can never be an app's id.
CARE_LOCK = "disk-kw:care"
CARE_DIR = ".care-backup"  # <place>/.care-backup/<app id>/: our copies, root only
CARE_UNITS = "/etc/systemd/system"
CARE_UNIT = "kiosk-warden-care"
CARE_MODES = ("off", "tell", "auto")
CARE_DAILY, CARE_WEEKLY = 7, 4
CARE_WINDOW = 4 * 3600  # how long after the chosen hour an update may still be applied
CARE_ASK_AGAIN = 20 * 3600  # the registry is asked about an image at most this often
CARE_ASK_AFTER_ERROR = 6 * 3600
CARE_ASK_AFTER_LIMIT = 24 * 3600
CARE_PROOF_DAYS = 30
CARE_ATTEMPTS = 6  # tries for one night that was stopped or cut off
CARE_OTHER_WAIT = 600  # how long a night waits for another job before it leaves that app for next time
CARE_WATCH_SECONDS = 10
CARE_NICE = 10
CARE_CHUNK = 1024 * 1024
CARE_NIGHTS = 14
CARE_RESULTS = 200
CARE_DIGESTS = 200
CARE_SOCKET = "/var/run/docker.sock"
CARE_PAUSED = "Stoppet, fordi reserven skal bruge maskinen. Resten tages, når reserven er i ro igen."
PLACE_OWN[CARE_DIR] = "backups"


class CareStop(Refused):
    """The standby needs the machine: what the night is doing is given up, and put back the way it was."""


class CareLimit(Refused):
    """The registry says it has been asked too often."""


# ---------------------------------------------------------------- what is chosen, and how it went

def care_path(name):
    return os.path.join(state_dir("care"), name)


def care_settings():
    raw = trusted_json(care_path("settings.json"))
    number_ = lambda key, default, low, high: raw[key] if type(raw.get(key)) is int and low <= raw[key] <= high else default
    name = lambda key: raw[key] if isinstance(raw.get(key), str) and APP_ID.fullmatch(raw[key]) else ""
    apps = {}
    for sid, row in (raw.get("apps") if isinstance(raw.get("apps"), dict) else {}).items():
        if APP_ID.fullmatch(sid) and isinstance(row, dict):
            apps[sid] = {"backup": row.get("backup") is True,
                         "update": row["update"] if row.get("update") in CARE_MODES else "off"}
    return {"apps": apps, "place": name("place"), "second": name("second"), "daily": number_("daily", CARE_DAILY, 1, 60),
            "weekly": number_("weekly", CARE_WEEKLY, 0, 52), "hour": number_("hour", 3, 0, 23), "proof": raw.get("proof") is True}


def care_enabled(settings):
    return any(row["backup"] or row["update"] != "off" for row in settings["apps"].values())


def care_state():
    data = read_json(care_path("state.json"))
    for key, kind in (("apps", dict), ("digests", dict), ("nights", list), ("attempts", dict), ("pending", dict)):
        if not isinstance(data.get(key), kind):
            data[key] = kind()
    return data


def care_change(change):
    """Read, change and write under one lock: the night and a click may come at the same time."""
    with Lock("_care", 30) as lock:
        if not lock.got:
            raise Refused(BUSY)
        data = care_state()
        change(data)
        atomic_write(care_path("state.json"), json.dumps(data, ensure_ascii=False) + "\n")
        return data


def care_app_change(sid, **values):
    care_change(lambda data: data["apps"].setdefault(sid, {}).update(values))


def care_results():
    """[{kind, app, ok, text, at}], oldest first: for a module that sends messages."""
    rows = read_json(care_path("results.json")).get("results")
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def care_night(data, night):
    """The record of one night, made when it is not there."""
    found = next((n for n in data["nights"] if n.get("id") == night), None)
    if not found:
        found = {"id": night, "started": int(time.time()), "finished": None, "results": []}
        data["nights"] = [*data["nights"], found][-CARE_NIGHTS:]
    return found


def care_result(night, kind, app, ok, text, job=None):
    row = {"kind": kind, "app": app, "ok": bool(ok), "text": clean(text, 300), "at": int(time.time())}
    if job:
        job.say(f"{app or 'Pleje'}: {row['text']}")
    atomic_write(care_path("results.json"), json.dumps({"results": [*care_results(), row][-CARE_RESULTS:]}, ensure_ascii=False) + "\n")

    def change(data):
        care_night(data, night)["results"].append(row)
        if app and kind in ("backup", "update"):
            data["apps"].setdefault(app, {})["last_result"] = row

    care_change(change)


# ---------------------------------------------------------------- which apps

def care_standby_ids(conf):
    return {row["id"] for row in reserve_rows(conf)} | set(conf["reserve"])


def care_apps(conf):
    """[{id, kind, name, eligible, why}] of the apps Warden has made; containers somebody else made are not cared for."""
    standby_ = care_standby_ids(conf)
    try:
        items = stack_containers()
    except Refused:
        items = []
    rows = []
    for record in stack_all():
        sid = record["id"]
        locked = is_locked(conf, sid) or any(is_locked(conf, c["name"]) for c in items if c["stack"] == sid)
        rows.append({"id": sid, "kind": "stack", "name": record["name"], "standby": sid in standby_, "locked": locked})
    for spec in all_specs():
        sid = spec["id"]
        rows.append({"id": sid, "kind": "app", "name": spec["name"], "locked": is_locked(conf, sid),
                     "standby": sid in standby_ or spec.get("mode") == "standby"})
    for row in rows:
        standby_app, locked = row.pop("standby"), row.pop("locked")
        row["why"] = "Appen er en reserve og passes ikke automatisk" if standby_app else \
            "Appen er låst og passes ikke automatisk" if locked else ""
        row["eligible"] = not row["why"]
    return sorted(rows, key=lambda r: (r["name"].lower(), r["id"]))


def care_need(conf, sid):
    """The app, when it may be cared for."""
    row = next((a for a in care_apps(conf) if a["id"] == sid), None)
    if not row:
        raise Refused("Appen findes ikke")
    if not row["eligible"]:
        raise Refused(row["why"])
    return row


def care_exists(sid):
    return os.path.lexists(stack_file(sid)) or os.path.lexists(spec_path(sid))


def care_app_place(conf, app):
    """The place the app's own data is in."""
    return place_of(conf, stack_need(app["id"])["place"] if app["kind"] == "stack" else "system")


def care_running(app):
    """True, False, or None when Docker does not answer."""
    try:
        if app["kind"] == "stack":
            return stack_state(stack_need(app["id"]), stack_containers(app["id"])) == "running"
        found = ours(app["id"], need_containers())
        return bool(found and found["running"])
    except Refused:
        return None


# ---------------------------------------------------------------- the standby first

def care_blocked(conf):
    """Why nothing may be started now, or "". What cannot be read counts as a reason."""
    if conf["broken"]:
        return BROKEN
    record = reserve_record()
    if run_active(record) or queued(record["run"]):
        return "En overtagelse eller tilbagelevering er i gang"
    if record["testing"] and held("_test", record["testing"]):
        return "Reserven bliver prøvet"
    if record["hold"] or record["active"]:
        return "Reserven har taget over"
    rows = reserve_rows(conf)
    states = item_states(rows) if rows else []
    if any(runs for _, runs in states):
        return "Reserven kører"
    if any(runs is None for _, runs in states):
        return "Det vides ikke, om reserven kører"
    hub = standby()
    if hub is not None and not hub.get("ok"):
        return "AI-reserven svarer ikke, så det vides ikke, om den kører"
    if hub is not None and hub.get("mode") != "standby":
        return "AI-reserven har taget over"
    main = main_info(conf)
    if main["state"] == "down" or main["alive"] is False:
        return "Hovedserveren svarer ikke, så reserven kan få brug for maskinen"
    return ""


class CareWatch:
    """Watches for the standby while a night runs. Inside `armed`, the work in hand is broken off the moment it wakes."""

    def __init__(self, conf):
        self.conf, self.since, self.woke, self.armed = conf, time.time(), False, False
        self.swapped = False  # the update got as far as putting the new version in
        self.done = threading.Event()
        self.old = None

    def __enter__(self):
        if threading.current_thread() is threading.main_thread():
            self.old = signal.signal(signal.SIGALRM, self.alarm)
            signal.setitimer(signal.ITIMER_REAL, 1, 1)
        threading.Thread(target=self.watch, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.armed = False
        self.done.set()
        if self.old is not None:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, self.old)

    def watch(self):
        """The slower questions (services, the AI standby) are asked beside the work."""
        while not self.done.wait(CARE_WATCH_SECONDS):
            try:
                if care_blocked(self.conf):
                    self.woke = True
            except BaseException:  # not knowing is a reason to stop
                self.woke = True

    def stopped(self):
        """Quick enough to ask between two blocks of a file."""
        if not self.woke:
            try:
                flag = os.stat(care_path("stop")).st_mtime >= self.since
            except FileNotFoundError:
                flag = False
            record = reserve_record()
            self.woke = flag or run_active(record) or queued(record["run"])
        return self.woke

    def alarm(self, *_):
        if self.armed and self.stopped():
            self.armed = False  # once: what is put back afterwards is left alone
            raise CareStop(CARE_PAUSED)

    def check(self):
        if self.stopped() or care_blocked(self.conf):
            self.woke = True
            raise CareStop(CARE_PAUSED)


def care_stop(conf, _run):
    """Before a takeover: only a mark the night looks for. Nothing here may take time."""
    atomic_write(care_path("stop"), str(int(time.time())) + "\n")


class CareJob:
    """Stands in for the job of the app while the night runs the app's own backup or update, so a power cut can be undone."""

    def __init__(self, job, watch, app, action):
        self.job, self.watch, self.log = job, watch, job.log
        self.data = {"id": job.data["id"], "app": app["id"], "phase": None}
        self.key = {"app": app["id"], "kind": app["kind"], "action": action}

    def remember(self):
        care_change(lambda data: data["pending"].update({self.data["app"]: {**self.key, "job": self.data}}))

    def done(self):
        """Forgets the app again, unless it is still half way between two versions: then the clean-up tries later."""
        if self.data.get("phase") != "swap":
            care_change(lambda data: data["pending"].pop(self.data["app"], None))

    def save(self, **changes):
        swap_now = changes.get("phase") == "swap"
        if swap_now:  # the last moment before the app is touched
            self.watch.check()
            self.watch.armed = False
            self.watch.swapped = True
        self.data.update(changes)
        self.remember()

    def say(self, text):
        self.job.say(text)

    def step(self, text):
        if text == "Stopper appen imens":
            self.watch.check()
        if text == "Starter appen igen":
            self.watch.armed = False
        self.job.say(f"{self.data['app']}: {text}")
        self.job.save(step=text, care_app=self.data["app"])
        if text == "Pakker data":
            self.watch.armed = True


# ---------------------------------------------------------------- the copies

def care_copy_folder(place, sid, create=False):
    if create and place["path"] == DATA:
        data_root()
    for left in (2, 1, 0):  # an exFAT or NTFS drive has no rights to set: the folder is made, only not marked as ours alone
        try:
            os.close(open_dir(place["path"], CARE_DIR, sid, create=create))
            break
        except PermissionError:
            if not create or not left:
                raise
    return os.path.join(place["path"], CARE_DIR, sid)


def care_local_folder(app):
    if app["kind"] == "stack":
        return stack_backup_folder(stack_need(app["id"]))
    return backup_dir(app["id"])


def care_copies(folder):
    """[{file, size, time}], newest first."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    rows = []
    for name in sorted((n for n in names if BACKUP.fullmatch(n)), reverse=True):
        info = os.lstat(os.path.join(folder, name))
        if stat.S_ISREG(info.st_mode):
            rows.append({"file": name, "size": info.st_size, "time": int(info.st_mtime)})
    return rows


def care_all_copies(conf, sid):
    """[{file, size, time, place}] over every place, newest first; the chosen place first for the same file."""
    settings, rows = care_settings(), []
    for place in sorted(conf["places"], key=lambda p: (p["id"] == settings["second"], p["id"] != settings["place"])):
        folder = os.path.join(place["path"], CARE_DIR, sid)
        try:
            care_copy_folder(place, sid)
        except (OSError, Refused):
            continue
        rows += [{**row, "place": place["id"]} for row in care_copies(folder)]
    return sorted(rows, key=lambda r: r["file"], reverse=True)


def care_open(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise Refused("Sikkerhedskopien findes ikke")
    return os.fdopen(fd, "rb")


def care_sum(path, stopped=None, from_disk=False):
    digest = hashlib.sha256()
    with care_open(path) as fh:
        if from_disk:  # what is on the drive, not what is still in memory
            os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        for block in iter(lambda: fh.read(CARE_CHUNK), b""):
            if stopped and stopped():
                raise CareStop(CARE_PAUSED)
            digest.update(block)
    return digest.hexdigest()


def care_sync(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def care_put(source, folder, name, total, stopped=None):
    """source into folder/name: the same file under a second name when the drive allows it, otherwise a copy that is read
    back and compared. Never a half file under the real name."""
    target = os.path.join(folder, name)
    if os.path.lexists(target):
        if care_sum(target, stopped) != total:
            raise Refused("Der ligger allerede en anden fil med samme navn")
        return target
    try:
        os.link(source, target, follow_symlinks=False)
        care_sync(folder)
        return target
    except OSError:
        pass  # another drive, or one without such names
    tmp = os.path.join(folder, f".{name}.tmp")
    try:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as out, care_open(source) as data:
            for block in iter(lambda: data.read(CARE_CHUNK), b""):
                if stopped and stopped():
                    raise CareStop(CARE_PAUSED)
                out.write(block)
            out.flush()
            os.fsync(out.fileno())
        if care_sum(tmp, stopped, from_disk=True) != total:
            raise Refused("Backuppen blev ikke magen til originalen")
        os.rename(tmp, target)
        care_sync(folder)
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise Refused("Disken blev fuld under kopieringen") from None
        raise Refused(f"Backuppen kunne ikke skrives ({type(exc).__name__})") from None
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)
    return target


def care_keep(names, daily, weekly):
    """Which of these copies stay: the newest of each of the last `daily` days, and of each of the last `weekly` weeks."""
    days, weeks, kept = set(), set(), set()
    for name in sorted(names, reverse=True):
        try:
            day = datetime.datetime.strptime(name[:8], "%Y%m%d").date()
        except ValueError:
            kept.add(name)
            continue
        if day not in days and len(days) < daily:
            days.add(day)
            kept.add(name)
        week = day.isocalendar()[:2]
        if week not in weeks and len(weeks) < weekly:
            weeks.add(week)
            kept.add(name)
    return kept


def care_prune(folder, settings):
    """Only after a new copy is safely there."""
    names = [r["file"] for r in care_copies(folder)]
    keep = care_keep(names, settings["daily"], settings["weekly"])
    for name in os.listdir(folder):
        base = name[:-len(".sha256")] if name.endswith(".sha256") else name
        if BACKUP.fullmatch(base) and base not in keep or BACKUP_TMP.fullmatch(name):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(os.path.join(folder, name))


def care_stash(folder):
    """The app's own backup keeps only the newest few. A second name for each keeps the night from pushing out any that
    somebody made by hand."""
    for row in care_copies(folder):
        with contextlib.suppress(OSError):
            os.link(os.path.join(folder, row["file"]), os.path.join(folder, f".care-keep-{row['file']}"), follow_symlinks=False)


def care_unstash(folder):
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        real = name[len(".care-keep-"):]
        if name.startswith(".care-keep-") and BACKUP.fullmatch(real):
            if os.path.lexists(os.path.join(folder, real)):
                os.unlink(os.path.join(folder, name))
            else:
                os.rename(os.path.join(folder, name), os.path.join(folder, real))


def care_room(place, source_place, gigabytes):
    try:
        if place["path"] == DATA:
            data_root()
        if os.stat(place["path"]).st_dev == os.stat(source_place["path"]).st_dev:
            return  # the app's own backup checks this drive
    except OSError:
        raise Refused(f"Stedet {place['name']} kan ikke læses") from None
    stack_room(place, gigabytes)


def care_backup(conf, job, watch, app, settings):
    """Takes a copy of the app now and keeps it. Returns (ok, text)."""
    sid = app["id"]
    own = care_app_place(conf, app)
    dest = place_of(conf, settings["place"]) if settings["place"] else own
    data = os.path.join(own["path"], sid)
    care_room(dest, own, tree_size(data) / 1e9)
    local = care_local_folder(app)
    care_unstash(local)
    before = {r["file"] for r in care_copies(local)}
    proxy = CareJob(job, watch, app, "backup")
    proxy.remember()
    care_stash(local)
    try:
        (stack_work_backup if app["kind"] == "stack" else work_backup)(conf, proxy, None)
    finally:
        watch.armed = False
        care_unstash(local)
        care_ensure_running(conf, app, proxy.data)
        proxy.done()
    made = next((r for r in care_copies(local) if r["file"] not in before), None)
    if not made:
        raise Refused("Der kom ingen ny sikkerhedskopi")
    name = made["file"]
    source = os.path.join(local, name)
    try:
        total = care_sum(source, watch.stopped)
        folder = care_copy_folder(dest, sid, create=True)
        care_put(source, folder, name, total, watch.stopped)
        atomic_write(os.path.join(folder, name + ".sha256"), total + "\n")
    finally:
        # It lives in our folder now, and the app's own list is as it was. When it could not be moved it goes too: a drive
        # that fails every night would otherwise fill the app's own drive with one more each time.
        os.unlink(source)
    care_prune(folder, settings)
    good = {"file": name, "size": made["size"], "at": int(time.time()), "place": dest["id"], "second": False}
    care_app_change(sid, last_good=good)
    ok, text = True, f"Backup gemt på {dest['name']}"
    if settings["second"] and settings["second"] != dest["id"]:
        try:
            other = place_of(conf, settings["second"])
            if os.stat(other["path"]).st_dev == os.stat(dest["path"]).st_dev:
                raise Refused(f"{other['name']} er det samme drev som {dest['name']}")
            stack_room(other, made["size"] / 1e9)
            second = care_copy_folder(other, sid, create=True)
            care_put(os.path.join(folder, name), second, name, total, watch.stopped)
            atomic_write(os.path.join(second, name + ".sha256"), total + "\n")
            care_prune(second, settings)
            care_app_change(sid, last_good={**good, "second": True})
            text = f"Backup gemt på {dest['name']} og {other['name']}"
        except CareStop:
            raise
        except (Refused, OSError) as exc:
            ok, text = False, f"Backup gemt på {dest['name']}, men den ekstra backup lykkedes ikke: {exc}"
    return ok, text


def care_ensure_running(conf, app, data):
    """An app the night stopped is started again, also when the stop was cut short."""
    if not data.get("was_running") or care_running(app) is not False:
        return
    if app["kind"] == "stack":
        stack_up(conf, stack_need(app["id"]), Quiet(), True)
    else:
        found = ours(app["id"], need_containers())
        if found:
            start_app(conf, app["id"], found["id"])


def care_recover_app(conf, sid, current):
    """Undoes what a night that died halfway left of one app. The record stays until that has worked."""
    kind, action = current.get("kind"), current.get("action")
    if care_exists(sid):
        if containers() is None:
            raise Refused("Docker svarer ikke")
        with Lock(sid, 5) as lock:
            if not lock.got:
                raise Refused(BUSY)
            data = {**current["job"], "app": sid}
            care_unstash(care_local_folder({"id": sid, "kind": kind}))
            if kind == "stack":
                stack_recover(conf, {**data, "what": f"stack-{action}"})
                if data.get("was_running") and not os.path.lexists(stack_file(sid, ".off")) \
                        and care_running({"id": sid, "kind": kind}) is False:
                    stack_up(conf, stack_need(sid), Quiet(), True)
            else:
                recover_app(conf, {**data, "what": action})
    care_change(lambda d: d["pending"].pop(sid, None))


def care_recover_pending(conf):
    """Every app a night left behind gets its try; one that cannot be cleaned up yet does not hold up the others.
    While things are being taken over or handed back nothing is started here: the tick a little later does it."""
    record = reserve_record()
    if run_active(record) or queued(record["run"]):
        return
    for sid, current in care_state()["pending"].items():
        if APP_ID.fullmatch(sid) and isinstance(current, dict) and isinstance(current.get("job"), dict):
            try:
                care_recover_app(conf, sid, current)
            except (Refused, OSError) as exc:  # a drive that is not there, Docker not up yet: tried again later
                print(f"kiosk-warden: {sid} is not cleaned up yet: {exc}", file=sys.stderr)


def care_recover(conf, _job):
    care_recover_pending(conf)


# ---------------------------------------------------------------- is there a newer version?

class CareConnection(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=20)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(CARE_SOCKET)


def care_registry_digest(ref):
    """The digest the image's name stands for at its registry right now. Docker asks for us; nothing is downloaded."""
    conn = CareConnection()
    try:
        conn.request("GET", f"/distribution/{urllib.parse.quote(ref, safe='/:@')}/json")
        reply = conn.getresponse()
        body = reply.read(200_000)
    except (OSError, http.client.HTTPException):
        raise Refused("Docker svarer ikke") from None
    finally:
        conn.close()
    if reply.status == 429 or b"toomanyrequests" in body:
        raise CareLimit("Kilden siger, at der er spurgt for tit")
    try:
        digest = json.loads(body)["Descriptor"]["digest"] if reply.status == 200 else ""
    except (ValueError, KeyError, TypeError):
        digest = ""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", str(digest)):
        raise Refused("Kilden svarede ikke med en udgave")
    return digest


def care_digest(ref, limited, force=False):
    """The remembered answer while it is fresh enough; None when it is not known. limited: [] that gets an entry when the
    registry says stop, after which nothing more is asked."""
    row = care_state()["digests"].get(ref) or {}
    wait = 600 if force else (row.get("next", 0) - row.get("tried", 0))
    if limited or row and 0 <= time.time() - row.get("tried", 0) < wait:
        return row.get("digest")
    digest, after = None, CARE_ASK_AGAIN
    try:
        digest = care_registry_digest(ref)
    except CareLimit:
        limited.append(ref)
        after = CARE_ASK_AFTER_LIMIT
    except Refused:
        after = CARE_ASK_AFTER_ERROR
    tried = int(time.time())

    def change(data):
        rows = {**data["digests"], ref: {"digest": digest, "tried": tried, "next": tried + after}}
        data["digests"] = dict(sorted(rows.items(), key=lambda r: r[1].get("tried", 0))[-CARE_DIGESTS:])

    care_change(change)
    return digest


def care_images(app):
    """[(image name, image id of the container)] the app runs on."""
    if app["kind"] == "stack":
        services = read_json(stack_file(app["id"], ".compose.json")).get("services") or {}
        return sorted({(services[c["service"]].get("image"), c["image_id"]) for c in stack_containers(app["id"])
                       if c["service"] in services and c["image_id"]})
    found = ours(app["id"], need_containers())
    return [(read_spec(app["id"])["image"], found["image_id"])] if found and found["image_id"] else []


def care_local_digests(image_id):
    code, out = docker("image", "inspect", "--format", "{{json .RepoDigests}}", image_id, merge=False)
    try:
        rows = json.loads(out) if not code else []
    except ValueError:
        rows = []
    return {str(r).split("@")[-1] for r in rows or [] if "@" in str(r)}


def care_check(app, limited, force=False):
    """Finds out whether there is something newer, and remembers it. available: True, False, or None when not known."""
    note, available, keys, images = "", False, [], []
    try:
        images = care_images(app)
        if not images:
            available, note = None, "Appen har ingen container at sammenligne med"
        if app["kind"] == "stack":
            record = stack_need(app["id"])
            sha = store_versions().get(record["store_id"])
            if sha and sha != record.get("sha"):
                available, keys = True, [f"recipe:{sha}"]
        for ref, image_id in images:
            if "@" in ref:
                note = note or "Appen er låst til en bestemt udgave"
                continue
            if not IMAGE.fullmatch(ref):
                available, note = available or None, "Det kan ikke ses, om der er en nyere udgave"
                continue
            tagged = ref if ":" in ref.rsplit("/", 1)[-1] else f"{ref}:latest"
            mine, theirs = care_local_digests(image_id), care_digest(tagged, limited, force)
            if not mine or not theirs:
                available = available or None
                note = "Kilden siger, at der er spurgt for tit. Der prøves igen i morgen." if limited else \
                    "Det kan ikke ses, om der er en nyere udgave"
            elif theirs not in mine:
                available, keys = True, [*keys, theirs]
    except Refused as exc:
        available, note = None, str(exc)
    row = {"available": available, "at": int(time.time()), "note": "" if available else note, "key": " ".join(sorted(keys)),
           "images": sorted(i for _, i in images)}
    care_app_change(app["id"], update=row)
    return row


def care_update(conf, job, watch, app):
    """The app's own update, without a yes to anything new. Returns (ok, text)."""
    proxy = CareJob(job, watch, app, "update")
    proxy.data["accept"] = False
    proxy.remember()
    watch.armed = True
    try:
        (stack_work_update if app["kind"] == "stack" else work_update)(conf, proxy, None)
    finally:
        watch.armed = False
        care_ensure_running(conf, app, proxy.data)
        proxy.done()
    return True, "Opdateret og kører"


# ---------------------------------------------------------------- can the copy still be read?

def care_read(path, stopped):
    """Reads the whole copy: the same bytes as when it was made, and an archive whose every file comes out."""
    try:
        with care_open(path + ".sha256") as fh:
            total = fh.read(200).decode("ascii", "replace").strip()
    except OSError:
        total = ""
    if total and care_sum(path, stopped, from_disk=True) != total:
        raise Refused("Backuppen er ændret eller beskadiget")
    try:
        with care_open(path) as raw, tarfile.open(fileobj=raw, mode="r:gz") as tar:
            for member in tar:
                data = tar.extractfile(member) if member.isreg() else None
                while data and data.read(CARE_CHUNK):
                    if stopped():
                        raise CareStop(CARE_PAUSED)
    except (tarfile.TarError, EOFError, OSError, zlib.error):
        raise Refused("Backuppen kan ikke læses") from None
    return bool(total)


def care_prove(conf, job, watch, app, night):
    sid = app["id"]
    last = care_state()["apps"].get(sid, {}).get("proof") or {}
    if last.get("ok") and time.time() - last.get("at", 0) < CARE_PROOF_DAYS * 86400:
        return
    newest = {}
    for row in care_all_copies(conf, sid):
        newest.setdefault(row["place"], row["file"])
    if not newest:
        return
    job.save(care_app=sid)
    job.step("Læser backuppen igennem")
    ok, text = True, "Backuppen kunne læses igennem og er uændret"
    for pid, name in newest.items():
        place = place_of(conf, pid)  # only places that just listed a copy
        try:
            checked = care_read(os.path.join(place["path"], CARE_DIR, sid, name), watch.stopped)
            if not checked and ok:
                text = "Backuppen kunne læses igennem"
        except CareStop:
            raise
        except (Refused, OSError) as exc:
            ok, text = False, f"Backuppen på {place['name']} kunne ikke læses: {exc}"
    care_app_change(sid, proof={"ok": ok, "at": int(time.time()), "text": text})
    care_result(night, "proof", sid, ok, text, job)


# ---------------------------------------------------------------- when

def care_due(hour, now_=None):
    """(timestamp, date) of the latest moment the night should have started."""
    now_ = time.time() if now_ is None else now_
    today = datetime.datetime.fromtimestamp(now_).replace(hour=hour, minute=0, second=0, microsecond=0)
    if today.timestamp() > now_:
        today -= datetime.timedelta(days=1)
    return today.timestamp(), today.date().isoformat()


def care_other_job():
    return any(j.get("state") in ("queued", "running") and j.get("app") != CARE_LOCK for j in all_jobs())


def care_wait_turn(watch):
    deadline = time.monotonic() + CARE_OTHER_WAIT
    while care_other_job():
        if time.monotonic() >= deadline:
            return False
        watch.check()
        time.sleep(max(POLL, min(10, CARE_OTHER_WAIT / 10)))
    return True


def care_one(conf, job, watch, app, settings, night, in_window, limited):
    """Everything the night does for one app, under the app's own lock."""
    sid = app["id"]
    row = settings["apps"].get(sid) or {"backup": False, "update": "off"}
    update = care_check(app, limited) if row["update"] != "off" else None
    wanted = row["update"] == "auto" and in_window and update and update["available"] is True
    if update and update["available"] is True and not wanted and care_state()["apps"].get(sid, {}).get("told") != update["key"]:
        care_result(night, "new-version", sid, True, "Der er en ny udgave klar", job)  # said once for each new version
        care_app_change(sid, told=update["key"])
    failed = care_state()["apps"].get(sid, {}).get("failed")
    if wanted and failed and failed == update["key"]:
        care_result(night, "update", sid, False, "Den nye udgave virkede ikke sidst og prøves ikke igen. Opdatér selv, hvis du vil.", job)
        wanted = False
    if not row["backup"] and not wanted:
        return
    if sid in care_state()["pending"]:
        care_result(night, "backup", sid, False, "Sprunget over: der skal først ryddes op efter en afbrudt kørsel", job)
        return
    if not care_wait_turn(watch):
        care_result(night, "backup", sid, False, "Sprunget over: en anden opgave kørte", job)
        return
    with Lock(sid, 5) as lock:
        if not lock.got:
            care_result(night, "backup", sid, False, "Sprunget over: appen var i gang med noget andet", job)
            return
        settle_app(conf, sid, True)
        if any(j.get("app") == sid and j.get("state") in ("queued", "running") for j in all_jobs()):
            care_result(night, "backup", sid, False, "Sprunget over: appen var i gang med noget andet", job)
            return
        watch.check()
        care_need(conf, sid)
        if wanted and care_running(app) is not True:
            care_result(night, "update", sid, False, "Ikke opdateret: appen kører ikke, så en ny udgave kan ikke afprøves", job)
            wanted = False
            if not row["backup"]:
                return
        try:
            ok, text = care_backup(conf, job, watch, app, settings)
        except CareStop:
            raise
        except (Refused, OSError) as exc:
            care_result(night, "backup", sid, False, f"Ingen backup: {exc}", job)
            if wanted:
                care_result(night, "update", sid, False, "Ikke opdateret, fordi der ikke kunne tages en backup først", job)
            return
        care_result(night, "backup", sid, ok, text, job)
        if not wanted:
            return
        try:
            if budget(conf)["free_mb"] <= 0:
                care_result(night, "update", sid, False, "Ikke opdateret: der er ikke ledig hukommelse ud over reservens plads", job)
                return
            watch.swapped = False
            ok, text = care_update(conf, job, watch, app)
            care_app_change(sid, failed="")
            care_check(app, limited)
        except CareStop:
            raise
        except (Refused, OSError) as exc:
            if watch.woke:
                raise CareStop(CARE_PAUSED) from None
            ok, text = False, f"Opdateringen blev ikke gennemført: {exc}"
            # tried and did not keep running, or wants more access than it was given: not again. A failed download is.
            if watch.swapped or "siger ja" in str(exc):
                care_app_change(sid, failed=update["key"])
        care_result(night, "update", sid, ok, text, job)


def care_work_night(conf, job, _spec):
    settings = care_settings()
    reason = care_blocked(conf)
    if reason:
        job.say(reason)
        job.save(warning=CARE_PAUSED)
        return
    if CARE_NICE:
        os.nice(CARE_NICE)
    button = job.data.get("by") == "button"
    due_ts, due = care_due(settings["hour"])
    night = job.data["id"] if button else due
    in_window = button or time.time() - due_ts < CARE_WINDOW
    def begin(data):
        data["attempts"] = {due: data["attempts"].get(due, 0) + (0 if button else 1)}
        care_night(data, night)

    care_change(begin)
    care_recover_pending(conf)
    limited, stopped = [], False
    with CareWatch(conf) as watch:
        try:
            apps = [a for a in care_apps(conf) if a["eligible"] and a["id"] in settings["apps"]]
            for app in apps:
                if not button and care_state()["apps"].get(app["id"], {}).get("done") == due:
                    continue
                watch.check()
                try:
                    care_one(conf, job, watch, app, settings, night, in_window, limited)
                except CareStop:
                    raise
                except (Refused, OSError) as exc:
                    care_result(night, "backup", app["id"], False, str(exc), job)
                except Exception:  # one app must not take the night with it
                    job.say(traceback.format_exc())
                    care_result(night, "backup", app["id"], False, "Uventet fejl. Se jobbets log.", job)
                if not button:
                    care_app_change(app["id"], done=due)
            if settings["proof"]:
                for app in apps:
                    watch.check()
                    care_prove(conf, job, watch, app, night)
        except CareStop:
            stopped = True
            care_result(night, "night", "", False, CARE_PAUSED, job)

    def finish(data):
        found = next((n for n in data["nights"] if n.get("id") == night), None)
        if found:
            found["finished"] = int(time.time())
        if not stopped and not button:
            data["last_night"] = due

    data = care_change(finish)
    broken = sum(not r["ok"] for n in data["nights"] if n.get("id") == night for r in n["results"])
    if stopped or broken:
        job.save(warning=CARE_PAUSED if stopped else "Ikke alt lykkedes. Se Automatisk pleje.")


def care_work_check(conf, job, _spec):
    settings, limited = care_settings(), []
    for app in care_apps(conf):
        if app["eligible"] and (settings["apps"].get(app["id"]) or {}).get("update", "off") != "off":
            job.save(care_app=app["id"])
            job.step("Ser efter en ny udgave")
            care_check(app, limited, force=True)
    if limited:
        job.save(warning="Kilden siger, at der er spurgt for tit. Der prøves igen i morgen.")


def care_work_restore(conf, job, _spec):
    sid, name = job.data["app"], job.data.get("file", "")
    reason = care_blocked(conf)
    if reason:
        raise Refused(reason)
    app = care_need(conf, sid)
    place = place_of(conf, job.data.get("place", ""))
    if not BACKUP.fullmatch(name):
        raise Refused("Sikkerhedskopien findes ikke")
    try:
        folder = care_copy_folder(place, sid)
        source = os.path.join(folder, name)
        job.step("Henter backuppen frem")
        total = care_sum(source, from_disk=True)
    except OSError:
        raise Refused("Sikkerhedskopien findes ikke") from None
    with contextlib.suppress(OSError):
        with care_open(source + ".sha256") as fh:
            if fh.read(200).decode("ascii", "replace").strip() != total:
                raise Refused("Backuppen er ændret eller beskadiget. Vælg en anden.")
    local = care_local_folder(app)
    stack_room(care_app_place(conf, app), 0 if os.stat(local).st_dev == os.stat(folder).st_dev else os.path.getsize(source) / 1e9)
    care_put(source, local, name, total)
    job.save(care_kind=app["kind"])
    (stack_work_restore if app["kind"] == "stack" else work_restore)(conf, job, None)


def care_recover_restore(conf, job):
    if job.get("care_kind") == "stack":
        stack_recover(conf, {**job, "what": "stack-restore"})
    elif job.get("care_kind") == "app":
        if containers() is None:
            raise Refused("Docker svarer ikke")
        recover_app(conf, {**job, "what": "restore"})


# ---------------------------------------------------------------- the timer

def care_timer(on):
    """The clock that asks every quarter of an hour whether the night is due. Only there while something is turned on."""
    service = os.path.join(CARE_UNITS, CARE_UNIT + ".service")
    timer = os.path.join(CARE_UNITS, CARE_UNIT + ".timer")
    if on:
        atomic_write(service, "[Unit]\nDescription=Kiosk Warden: automatic care of apps\nAfter=docker.service\n\n"
                              f"[Service]\nType=oneshot\nExecStart={HELPER} care tick\nNice=10\nIOSchedulingClass=idle\n", 0o644)
        atomic_write(timer, "[Unit]\nDescription=Kiosk Warden: is the night's care of apps due?\n\n"
                            "[Timer]\nOnBootSec=10min\nOnUnitActiveSec=15min\nAccuracySec=1min\n\n"
                            "[Install]\nWantedBy=timers.target\n", 0o644)
        run(["systemctl", "daemon-reload"], timeout=60)
        code, _ = run(["systemctl", "enable", "--now", CARE_UNIT + ".timer"], timeout=60)
        if code:
            raise Refused("Natplanen kunne ikke slås til. Prøv igen, og se systemets log, hvis det bliver ved.")
    elif os.path.lexists(timer):
        run(["systemctl", "disable", "--now", CARE_UNIT + ".timer"], timeout=60)
        for path in (timer, service):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
        run(["systemctl", "daemon-reload"], timeout=60)


def care_timer_state():
    code, out = run(["systemctl", "is-active", CARE_UNIT + ".timer"], timeout=15)
    return "ok" if not code and out.strip() == "active" else "off"


def care_tidy():
    """The choices of an app that has been removed do not wait for a new one with the same name. Its copies stay."""
    with Lock("_care-set", 10) as lock:
        if not lock.got:
            return
        settings = care_settings()
        gone = [sid for sid in settings["apps"] if not care_exists(sid)]
        if not gone:
            return
        for sid in gone:
            del settings["apps"][sid]
        care_save(settings)
        care_timer(care_enabled(settings))
    care_change(lambda d: [d["apps"].pop(sid, None) for sid in gone])


def care_tick(conf):
    care_tidy()
    settings = care_settings()
    if not care_enabled(settings):
        return {}
    care_change(lambda d: d.update(tick=int(time.time())))
    settle_app(conf, CARE_LOCK, False)
    if any(j.get("app") == CARE_LOCK and j.get("state") in ("queued", "running") for j in all_jobs()):
        return {}
    care_recover_pending(conf)
    state, due = care_state(), care_due(settings["hour"])[1]
    if state.get("last_night", "") >= due or state["attempts"].get(due, 0) >= CARE_ATTEMPTS:
        return {}
    if care_blocked(conf) or care_other_job():
        return {}
    return queue_job(conf, CARE_LOCK, "care-night", by="timer")


# ---------------------------------------------------------------- what the page asks

def care_orphans(conf, known):
    rows = []
    for place in conf["places"]:
        try:
            names = os.listdir(os.path.join(place["path"], CARE_DIR))
        except OSError:
            continue
        for sid in sorted(names):
            if APP_ID.fullmatch(sid) and sid not in known and not care_exists(sid):
                copies = care_copies(os.path.join(place["path"], CARE_DIR, sid))
                if copies:
                    rows.append({"id": sid, "place": place["name"], "count": len(copies),
                                 "size": sum(c["size"] for c in copies), "time": copies[0]["time"]})
    return rows


def care_status(conf):
    settings = care_settings()
    settle_app(conf, CARE_LOCK, False)
    state, apps = care_state(), care_apps(conf)
    try:
        now_images = {}
        for c in stack_containers():
            now_images.setdefault(c["stack"], set()).add(c["image_id"])
        for c in need_containers():
            if c["app"] == c["name"]:
                now_images[c["name"]] = {c["image_id"]}
    except Refused:
        now_images = None
    names = {p["id"]: p["name"] for p in conf["places"]}
    rows = []
    for app in apps:
        sid = app["id"]
        row, kept = settings["apps"].get(sid) or {"backup": False, "update": "off"}, state["apps"].get(sid) or {}
        update = kept.get("update") or {}
        # an answer about other containers than the ones running now says nothing
        fresh = now_images is not None and set(update.get("images") or []) == now_images.get(sid, set())
        good = kept.get("last_good")
        if good:  # a copy that is gone, or on a drive that is out, is not a good copy
            there = any(c["file"] == good["file"] for c in care_all_copies(conf, sid))
            good = {**good, "place_name": names.get(good["place"], good["place"]), "there": there}
        rows.append({**app, "backup": row["backup"], "update": row["update"], "last_good": good,
                     "last_result": kept.get("last_result"), "proof": kept.get("proof"),
                     "available": update.get("available") if fresh and row["update"] != "off" else None,
                     "checked": update.get("at") if fresh else None, "note": update.get("note", "") if fresh else ""})
    job = next((j for j in all_jobs() if j.get("app") == CARE_LOCK and j.get("state") in ("queued", "running")), None)
    on = care_enabled(settings)
    due_ts, due = care_due(settings["hour"])
    late = on and state.get("last_night", "") < due
    return {"enabled": on, "settings": {k: settings[k] for k in ("place", "second", "daily", "weekly", "hour", "proof")},
            "apps": rows, "places": [{"id": p["id"], "name": p["name"]} for p in conf["places"]],
            "missing": [{"id": p["id"], "name": p["name"]} for p in conf["bad_places"]],
            "blocked": care_blocked(conf) if on else "", "timer": care_timer_state() if on else "off",
            "next": int(due_ts if late else due_ts + 86400) if on else None, "late": bool(late),
            "running": {"what": job["what"], "step": job.get("step", ""), "app": job.get("care_app", "")} if job else None,
            "nights": list(reversed(state["nights"]))[:7], "orphans": care_orphans(conf, {a["id"] for a in apps})}


def care_brief():
    """The short word for the home screen: only what is already written down, nothing is asked."""
    settings, state = care_settings(), care_state()
    apps = [sid for sid, row in settings["apps"].items() if row["backup"]]
    kept = {sid: state["apps"].get(sid) or {} for sid in settings["apps"]}
    wrong = [sid for sid in settings["apps"] if (kept[sid].get("last_result") or {}).get("ok") is False
             or (kept[sid].get("proof") or {}).get("ok") is False]
    good = [kept[sid]["last_good"]["at"] if kept[sid].get("last_good") else None for sid in apps]
    due = care_due(settings["hour"])[1]
    return {"enabled": care_enabled(settings), "backups": len(apps), "wrong": [notify_app_name(sid) for sid in wrong],
            "none_yet": sum(at is None for at in good), "oldest": min((at for at in good if at), default=None),
            "new": [notify_app_name(sid) for sid in settings["apps"] if settings["apps"][sid]["update"] != "off"
                    and (kept[sid].get("update") or {}).get("available") is True],
            "unsure": any(settings["apps"][sid]["update"] != "off" and (kept[sid].get("update") or {}).get("available") is None
                          for sid in settings["apps"]),
            "late": state.get("last_night", "") < due if care_enabled(settings) else False}


def care_save(settings):
    atomic_write(care_path("settings.json"), json.dumps(settings, ensure_ascii=False) + "\n")


def care_set_app(conf, sid, raw):
    raw = raw if isinstance(raw, dict) else {}
    backup, update = raw.get("backup"), raw.get("update")
    if not isinstance(backup, bool) or update not in CARE_MODES:
        raise Refused("Indstillingerne er ikke gyldige")
    if backup or update != "off":
        care_need(conf, sid)
    with Lock("_care-set", 10) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settings = care_settings()
        was = care_enabled(settings)
        if backup or update != "off":
            settings["apps"][sid] = {"backup": backup, "update": update}
        else:
            settings["apps"].pop(sid, None)
        on = care_enabled(settings)
        care_timer(on)
        if on and not was:  # the first run is the coming night, not at once
            care_change(lambda d: d.update(last_night=care_due(settings["hour"])[1]))
        care_save(settings)
    return {}


def care_set(conf, raw):
    raw = raw if isinstance(raw, dict) else {}
    with Lock("_care-set", 10) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settings = care_settings()
        for key in ("place", "second"):
            value = raw.get(key, settings[key])
            if value != "":
                value = place_of(conf, value if isinstance(value, str) else "")["id"]
            settings[key] = value
        if settings["second"] and settings["second"] == settings["place"]:
            raise Refused("Den ekstra backup skal ligge på et andet drev end den første")
        for key, low, high in (("daily", 1, 60), ("weekly", 0, 52), ("hour", 0, 23)):
            value = raw.get(key, settings[key])
            if type(value) is not int or not low <= value <= high:
                raise Refused("Indstillingerne er ikke gyldige")
            settings[key] = value
        proof = raw.get("proof", settings["proof"])
        if not isinstance(proof, bool):
            raise Refused("Indstillingerne er ikke gyldige")
        settings["proof"] = proof
        care_save(settings)
    return {}


def care_forget(conf, sid):
    """The copies and choices of an app that has been removed."""
    if care_exists(sid):
        raise Refused("Appen findes stadig. Fjern den først.")
    for place in conf["places"]:
        try:
            dfd = open_dir(place["path"], CARE_DIR)
        except (FileNotFoundError, NotADirectoryError):
            continue
        try:
            shutil.rmtree(sid, dir_fd=dfd)  # never follows links
        except FileNotFoundError:
            pass
        finally:
            os.close(dfd)
    with Lock("_care-set", 10) as lock:
        if not lock.got:
            raise Refused(BUSY)
        settings = care_settings()
        settings["apps"].pop(sid, None)
        care_save(settings)
        care_timer(care_enabled(settings))
    care_change(lambda d: (d["apps"].pop(sid, None), d["pending"].pop(sid, None)))
    return {}


def care_command(conf, args):
    n = len(args)
    verb = args[1] if n > 1 else ""
    if n == 2 and verb == "status":
        return care_status(conf)
    if n == 2 and verb == "brief":
        return care_brief()
    if n == 2 and verb == "tick":
        return care_tick(conf)
    if n == 2 and verb == "set":
        return care_set(conf, read_stdin())
    if n == 2 and verb in ("run", "check"):
        if not care_enabled(care_settings()):
            raise Refused("Slå først pleje til for mindst en app")
        reason = care_blocked(conf)
        if reason:
            raise Refused(reason)
        return queue_job(conf, CARE_LOCK, "care-night" if verb == "run" else "care-check", by="button")
    if n >= 3 and APP_ID.fullmatch(args[2]):
        sid = args[2]
        if n == 3 and verb == "app":
            return care_set_app(conf, sid, read_stdin())
        if n == 3 and verb == "backups":
            names = {p["id"]: p["name"] for p in conf["places"]}
            return {"backups": [{**r, "place_name": names[r["place"]]} for r in care_all_copies(conf, sid)]}
        if n == 3 and verb == "forget":
            return care_forget(conf, sid)
        if n == 5 and verb == "restore" and BACKUP.fullmatch(args[3]) and APP_ID.fullmatch(args[4]):
            care_need(conf, sid)
            reason = care_blocked(conf)
            if reason:
                raise Refused(reason)
            if not any(r["file"] == args[3] and r["place"] == args[4] for r in care_all_copies(conf, sid)):
                raise Refused("Sikkerhedskopien findes ikke")
            return queue_job(conf, sid, "care-restore", file=args[3], place=args[4])
    raise Refused("Ukendt handling")


HANDLERS["care"] = care_command
WORK.update({"care-night": care_work_night, "care-check": care_work_check, "care-restore": care_work_restore})
RECOVER.update({"care-night": care_recover, "care-check": care_recover, "care-restore": care_recover_restore})
BEFORE_TAKEOVER.append(care_stop)


# ---- rootsrc/72_hass.py
# Home Assistant: what the MQTT publisher (scripts/mqtt-server.py) reads, and the only control it may use.
#
# "hass state" and "hass drives" only read. They do not settle jobs or clean up, so they are safe while the standby runs.
# "hass do KIND VERB ID" starts, stops or restarts one app or virtual machine. It refuses standbys, locked containers,
# containers Warden did not make, and everything while the standby runs or a takeover is under way.
HASS_VERBS = ("start", "stop", "restart")
HASS_STANDBY = "Det er en reserve, og den kan ikke styres herfra."
HASS_LOCKED = "Den er låst og kan ikke styres herfra."
HASS_BUSY = "Reserven kører eller er på vej. Intet kan styres imens."
HASS_UNKNOWN = "Ukendt app eller maskine."


def hass_block(conf, sid, names=(), spec=None):
    """Why this one may never be controlled from Home Assistant, or "". names: its containers."""
    if conf["broken"]:
        return BROKEN
    if (spec or {}).get("mode") == "standby" or any(n in conf["reserve"] for n in (sid, *names)):
        return HASS_STANDBY
    if any(is_locked(conf, n) for n in (sid, *names)):
        return HASS_LOCKED
    return ""


def hass_apps(conf):
    items = containers()
    stacks = stack_all()
    mine = stack_containers() if items is not None else []
    updates = store_versions()
    rows = []

    def add(sid, name, kind, state, update, why):
        rows.append({"id": sid, "name": name, "kind": kind, "state": state, "update": update, "control": not why, "why": why})

    for record in stacks:
        sha = updates.get(record["store_id"]) if record["store_id"] else None
        names = [c["name"] for c in mine if c["stack"] == record["id"]]
        add(record["id"], record["name"], "stack", stack_state(record, mine) if items is not None else "unknown",
            sha != record.get("sha") if sha else None, hass_block(conf, record["id"], names))
    specs = all_specs()
    for spec in specs:
        c = next((c for c in items or [] if c["name"] == spec["id"] and c["app"] == spec["id"]), None)
        state = "unknown" if items is None else "missing" if not c else c["state"]
        add(spec["id"], spec["name"], "app", state, None, hass_block(conf, spec["id"], spec=spec))
    known = {r["id"] for r in rows}
    ours_ = {c["name"] for c in mine}
    for c in items or []:
        if c["name"] in ours_ or c["name"] in known or c["app"] in known or c["name"].endswith(OLD):
            continue
        add(c["name"], c["name"], "other", c["state"], None, "Den er ikke lavet af Kiosk Warden.")
    return rows


def hass_vms(conf):
    records = vm_records()
    if not records:
        return []
    states = None if vm_missing() else vm_states()
    words = {"running": "running", "idle": "running", "paused": "paused", "in shutdown": "stopping", "shut off": "off",
             "crashed": "off", "pmsuspended": "paused"}
    return [{"id": r["id"], "name": r["name"],
             "state": "unknown" if states is None else words.get(states.get(vm_domain(r["id"]), "shut off"), "unknown"),
             "control": not hass_block(conf, r["id"]), "why": hass_block(conf, r["id"])} for r in records]


def hass_backup():
    """When the newest backup of any app was made, or None."""
    rows = [b for record in stack_all() for b in stack_backups(record)[:1]]
    rows += [b for spec in all_specs() for b in backups(spec["id"])[:1]]
    return max((b["time"] for b in rows), default=None)


def hass_state(conf):
    """A part that cannot be read is None: unknown, which is not the same as empty."""
    reply = {}
    for key, read in (("apps", lambda: hass_apps(conf)), ("vms", lambda: hass_vms(conf)), ("backup", lambda: {"at": hass_backup()})):
        try:
            reply[key] = read()
        except (Refused, OSError):
            reply[key] = None
    reply["reserve_busy"] = vm_reserve_active(conf)
    return reply


def hass_drives(conf):
    snap = disk_snapshot(conf)
    busy = disk_busy()
    disks, until = [], time.monotonic() + DISK_HEALTH_SECONDS
    for kname, tree in sorted(snap["disks"].items()):
        top = tree[0]
        ident = (snap["byid"].get(kname) or [""])[0] or clean(top["serial"], 128)
        if not ident:
            continue  # nothing that stays the same after a restart, so it cannot be followed
        health = disk_health(kname) if kname not in busy and time.monotonic() <= until else disk_no_health("")
        disks.append({"id": ident, "name": clean(top["model"], 80) or kname, "health": health["state"],
                      "temperature": health["temperature"]})
    places = []
    for place in conf["places"]:
        path, total, free = place["path"], None, None
        away = path_inside(path, DRIVES) and path != DRIVES and not os.path.ismount(path)  # else the system disk answers
        if not away and os.path.isdir(path):
            with contextlib.suppress(OSError):
                usage = shutil.disk_usage(path)
                total, free = usage.total, usage.free
        places.append({"id": place["id"], "name": place["name"], "total": total, "free": free})
    return {"disks": disks, "places": places}


def hass_do(conf, kind, verb, sid):
    if kind not in ("app", "vm") or verb not in HASS_VERBS or not APP_ID.fullmatch(sid):
        raise Refused(HASS_UNKNOWN)
    if vm_reserve_active(conf):
        raise Refused(HASS_BUSY)
    if kind == "vm":
        if not any(r["id"] == sid for r in vm_records()):
            raise Refused(HASS_UNKNOWN)
        why = hass_block(conf, sid)
        if why:
            raise Refused(why)
        vm_power(conf, verb, sid)
        return {}
    if any(r["id"] == sid for r in stack_all()):
        why = hass_block(conf, sid, [c["name"] for c in stack_containers(sid)])
        if why:
            raise Refused(why)
        stack_simple(conf, verb, sid)
        return {}
    spec = read_spec(sid)
    if not spec:
        raise Refused(HASS_UNKNOWN)
    why = hass_block(conf, sid, spec=spec)
    if why:
        raise Refused(why)
    app_simple(conf, verb, sid)
    return {}


def hass_command(conf, args):
    if args == ["hass", "state"]:
        return hass_state(conf)
    if args == ["hass", "drives"]:
        return hass_drives(conf)
    if len(args) == 5 and args[1] == "do":
        return hass_do(conf, *args[2:])
    raise Refused("Ukendt handling")


HANDLERS["hass"] = hass_command


# ---- rootsrc/72_netdrives.py
# Network drives: a shared folder on another machine at home (SMB or NFS), mounted by systemd the first time it is used.
# The rule of this module is that a machine which does not answer must never make anything here wait for ever: the list only
# reads files and asks the network with a short deadline, and a drive is only touched after that, from a child that can be
# left behind. Nothing is shared by this module; it only reaches out.
NET_ROOT = "/srv/net"
NET_DIR = "/etc/kiosk-warden/netdrives"  # one <name>.json and, for SMB with a password, one <name>.cred, both root's only
NET_UNITS = "/etc/systemd/system"
NET_MOUNTINFO = "/proc/self/mountinfo"
NET_MARK = "# Made by Kiosk Warden (network drive). name="
NET_NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,23}")
NET_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,251}[A-Za-z0-9])?")
# No "%" (unit files read it as a specifier), no "\", no "," (mount options) and no control characters.
NET_SMB_SHARE = re.compile(r"[\w$][\w .$()&+=@!'#-]{0,79}")
NET_NFS_PATH = re.compile(r"/[\w./+@()-]{0,199}")
NET_USER = re.compile(r"[\w][\w .@$-]{0,63}")
NET_PORTS = {"smb": 445, "nfs": 2049}
NET_PROGRAMS = {"smb": "mount.cifs", "nfs": "mount.nfs4"}
NET_FSTYPES = {"smb": ("cifs", "smb3"), "nfs": ("nfs", "nfs4")}
NET_MAX = 12
NET_PROBE_SECONDS = 2.0
NET_SCAN_SECONDS = 0.7
NET_TOUCH_SECONDS = 25  # a little more than the mount unit's own limit
NET_MOUNT_SECONDS = 20
NET_IDLE_SECONDS = 600
NET_NO_ANSWER = "Serveren svarer ikke. Tjek, at maskinen er tændt og på netværket."
NET_STANDBY = "Reserven kører eller er ved at tage over (eller det kan ikke ses). Lige nu kan der kun kigges. Prøv igen bagefter."
NET_GONE = "Netværksdrevet findes ikke længere. Genindlæs siden."
NET_NOT_UP = "Netværksdrevet er ikke sat til. Fjern det, og forbind det igen."
NET_READ_ONLY = "Netværksdrevet er sat til kun at læse"

FEATURE_SETS["netdrives"] = {"name": "Netværksdrev", "packages": ("cifs-utils", "nfs-common", "smbclient"),
                             "optional": ("avahi-utils",),
                             # nfs-common brings rpcbind, which would answer the whole network. NFS version 4 does not need it.
                             "masks": ("rpcbind.service", "rpcbind.socket"), "space_gb": 0.2}


def net_standby_busy(conf):
    """True while the standby runs, is taking over or is being tried, and also when that cannot be told."""
    try:
        record = reserve_record()
        if run_active(record) or record["active"] or record["testing"] and held("_test", record["testing"]):
            return True
        return any(runs is not False for _state, runs in item_states(reserve_rows(conf)))
    except Exception:
        print(traceback.format_exc(), file=sys.stderr)
        return True


def net_calm(conf):
    if net_standby_busy(conf):
        raise Refused(NET_STANDBY)


def net_bounded(work, seconds):
    """work() in a child that is given `seconds`: (True, its answer) or (False, errno or None when it did not come back).
    A child stuck in a dead network drive cannot be killed at once, so it is left behind. It holds none of our files or
    locks, so neither the web page's wait for this program nor the next command is held up by it."""
    reader, writer = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        try:
            null = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            os.closerange(3, writer)
            os.closerange(writer + 1, 4096)
            try:
                reply = {"done": work()}
            except OSError as exc:
                reply = {"errno": exc.errno or 0}
            os.write(writer, json.dumps(reply).encode("ascii")[:60_000])
        finally:
            os._exit(0)
    os.close(writer)
    data, deadline = b"", time.monotonic() + seconds
    try:
        while True:
            ready, _, _ = select.select([reader], [], [], max(0, deadline - time.monotonic()))
            chunk = os.read(reader, 65536) if ready else b""
            if not chunk:
                break
            data += chunk
    finally:
        os.close(reader)
    if not data:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        os.waitpid(pid, os.WNOHANG if not data else 0)
    try:
        reply = json.loads(data)
    except ValueError:
        return False, None
    return (True, reply["done"]) if "done" in reply else (False, reply.get("errno"))


def net_within(work, seconds, fallback=None):
    """For what only waits for the network (names, connections): a thread that is left behind when it takes too long."""
    box = [fallback]

    def attempt():
        with contextlib.suppress(Exception):
            box[0] = work()

    thread = threading.Thread(target=attempt, daemon=True)
    thread.start()
    thread.join(seconds)
    return box[0]


def net_lookup(host):
    return sorted({row[4][0] for row in socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)})


def net_interfaces():
    """[(interface, address, prefix)] of this machine's IPv4 addresses."""
    code, out = run(["ip", "-j", "-4", "addr", "show"], timeout=10, merge=False)
    try:
        rows = json.loads(out) if not code else []
    except ValueError:
        rows = []
    found = []
    for row in rows if isinstance(rows, list) else []:
        for info in row.get("addr_info") or [] if isinstance(row, dict) else []:
            if isinstance(info, dict) and isinstance(info.get("local"), str) and isinstance(info.get("prefixlen"), int):
                found.append((str(row.get("ifname") or ""), info["local"], info["prefixlen"]))
    return found


def net_home_address(address):
    """True for an address a machine in the house can have."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and ip.is_private and not (ip.is_loopback or ip.is_unspecified or ip.is_multicast
                                                     or ip.is_reserved)


def net_address(host):
    """The address behind a name, only when it is another machine at home."""
    found = net_within(lambda: net_lookup(host), 4) or []
    if not found:
        raise Refused("Navnet kunne ikke findes på netværket. Skriv maskinens IP-adresse i stedet.")
    if not all(net_home_address(a) for a in found):
        raise Refused("Adressen er ikke en anden maskine i huset. Kun adresser på hjemmenetværket kan bruges.")
    if set(found) & {address for _name, address, _prefix in net_interfaces()}:
        raise Refused("Det er denne maskines egen adresse. Vælg en anden maskine.")
    return found[0]


def net_connect(address, port, seconds=NET_PROBE_SECONDS):
    try:
        with socket.create_connection((address, port), timeout=seconds):
            return True
    except OSError:
        return False


def net_answers(host, kind):
    """Whether something answers on the sharing port right now. Never waits more than a few seconds."""
    address = net_within(lambda: net_lookup(host), 3)
    return bool(address) and net_home_address(address[0]) and net_connect(address[0], NET_PORTS[kind])


def net_mounts():
    """[(mount point, file system type, source)] as the kernel has them now. Reading it never touches a drive."""
    plain = lambda text: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)
    rows = []
    for line in read_text(NET_MOUNTINFO).splitlines():
        left, _, right = line.partition(" - ")
        row, tail = left.split(), right.split()
        if len(row) > 4 and len(tail) > 1:
            rows.append((plain(row[4]), tail[0], plain(tail[1])))
    return rows


def net_point(name):
    return os.path.join(NET_ROOT, name)


def net_source(rec):
    return f"//{rec['server']}/{rec['share']}" if rec["kind"] == "smb" else f"{rec['server']}:{rec['share']}"


def net_mounted(rec, mounts=None):
    """True when the other machine's folder is really what is at the mount point (the last thing mounted there wins)."""
    point = net_point(rec["name"])
    there = [(fstype, source) for target, fstype, source in (net_mounts() if mounts is None else mounts) if target == point]
    return bool(there) and there[-1][0] in NET_FSTYPES[rec["kind"]] and there[-1][1].rstrip("/") == net_source(rec).rstrip("/")


def net_record(name):
    """The stored drive, or {} - also when the file has been made wrong by hand."""
    if not isinstance(name, str) or not NET_NAME.fullmatch(name):
        return {}
    row = trusted_json(os.path.join(NET_DIR, name + ".json"))
    kind, server, share = row.get("kind"), row.get("server"), row.get("share")
    if row.get("name") != name or kind not in NET_PORTS or not isinstance(server, str) or not NET_HOST.fullmatch(server) \
            or not isinstance(share, str) or not (NET_SMB_SHARE if kind == "smb" else NET_NFS_PATH).fullmatch(share):
        return {}
    return {"name": name, "title": clean(str(row.get("title") or name), 40), "kind": kind, "server": server, "share": share,
            "user": clean(str(row.get("user") or ""), 64), "write": row.get("write") is True, "ready": row.get("ready") is True}


def net_records():
    try:
        names = sorted(os.listdir(NET_DIR))
    except OSError:
        return []
    return [rec for rec in (net_record(n[:-5]) for n in names if n.endswith(".json")) if rec]


def net_save(rec):
    atomic_write(os.path.join(private_dir(NET_DIR), rec["name"] + ".json"), json.dumps(rec, ensure_ascii=False) + "\n")


@contextlib.contextmanager
def net_lock():
    with Lock("netdrives", 5) as lock:
        if not lock.got:
            raise Refused("Der arbejdes allerede med netværksdrevene. Vent et øjeblik, og prøv igen.")
        yield


def net_unit_name(name, suffix):
    return "srv-net-" + name.replace("-", "\\x2d") + "." + suffix


def net_cred_path(name):
    return os.path.join(NET_DIR, name + ".cred")


def net_options(rec):
    """nosuid, nodev, noexec: nothing on another machine's disk can run here or give rights. soft: a program that reads from
    a machine that went away gets an error instead of waiting for ever."""
    options = ["_netdev", "nosuid", "nodev", "noexec", "x-gvfs-hide", "rw" if rec["write"] else "ro", "soft"]
    if rec["kind"] == "nfs":
        return ",".join([*options, "timeo=100", "retrans=2", "retry=0", "sec=sys"])
    uid, gid = file_identity()  # the files page's own user, so the drive can be opened there
    who = f"credentials={net_cred_path(rec['name'])}" if rec["user"] else "guest"
    return ",".join([*options, "echo_interval=10", who, f"uid={uid}", f"gid={gid}", "forceuid", "forcegid",
                     "file_mode=0660", "dir_mode=0770", "iocharset=utf8"])


def net_unit_texts(rec):
    point, mark = net_point(rec["name"]), NET_MARK + rec["name"]
    fstype = "cifs" if rec["kind"] == "smb" else "nfs4"
    mount = (f"{mark}\n[Unit]\nDescription=Kiosk Warden network drive {rec['name']}\n"
             # no start limit: after some failures systemd would otherwise switch the automount off for good
             "After=network-online.target\nWants=network-online.target\nStartLimitIntervalSec=0\n\n"
             f"[Mount]\nWhat={net_source(rec)}\nWhere={point}\nType={fstype}\nOptions={net_options(rec)}\n"
             f"TimeoutSec={NET_MOUNT_SECONDS}\nLazyUnmount=yes\nForceUnmount=yes\n")
    # Only this unit starts with the machine. It mounts nothing until somebody looks, so start-up never waits for it.
    auto = (f"{mark}\n[Unit]\nDescription=Kiosk Warden network drive {rec['name']} (when used)\n\n"
            f"[Automount]\nWhere={point}\nTimeoutIdleSec={NET_IDLE_SECONDS}\nDirectoryMode=0755\n\n"
            "[Install]\nWantedBy=multi-user.target\n")
    return {net_unit_name(rec["name"], "mount"): mount, net_unit_name(rec["name"], "automount"): auto}


def net_write_units(rec):
    for unit, text in net_unit_texts(rec).items():
        path = os.path.join(NET_UNITS, unit)
        if os.path.lexists(path) and not read_text(path).startswith(NET_MARK):
            raise Refused("Navnet bruges allerede af noget andet på maskinen. Vælg et andet navn.")
        disk_save(path, text, "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")


def net_systemctl(*args, timeout=60):
    code, out = run(["systemctl", *args], timeout=timeout)
    if code:
        raise Refused(last_line(out, "systemd kunne ikke udføre det"))


def net_mountpoint(name):
    for folder in (NET_ROOT, net_point(name)):
        try:
            os.mkdir(folder)
            os.chmod(folder, 0o755)
        except FileExistsError:
            pass
        except OSError:
            raise Refused(f"Mappen {folder} kunne ikke oprettes (er systemdisken fuld?)") from None
        if os.path.islink(folder) or not os.path.isdir(folder):
            raise Refused(f"{folder} er ikke en mappe")
    if os.listdir(net_point(name)):
        raise Refused(f"Der ligger allerede filer i {net_point(name)}. Flyt dem, eller vælg et andet navn.")
    run(["chattr", "+i", "--", net_point(name)], timeout=10)  # nothing can be written here while nothing is mounted


def net_why(rec):
    """A sentence about why the mount failed, from the journal. The journal lines themselves are never passed on."""
    _, out = run(["journalctl", "-u", net_unit_name(rec["name"], "mount"), "-n", "20", "--no-pager", "-o", "cat"], timeout=15)
    found = re.findall(r"mount error\(([0-9]{1,3})\)", out)
    code = int(found[-1]) if found else 0
    if code in (13, 1) or "access denied" in out.lower() or "permission denied" in out.lower():
        return "Serveren afviste adgangen. Tjek brugernavn og adgangskode (for NFS: at serveren tillader denne maskine)."
    if code == 2 or "no such file or directory" in out.lower():
        return "Den delte mappe findes ikke på serveren. Tjek navnet."
    if code in (101, 110, 111, 112, 113, 115) or "timed out" in out.lower():
        return NET_NO_ANSWER
    if code == 95 or "protocol" in out.lower():
        return "Serveren taler ikke en version, der kan bruges (SMB 2 eller nyere, NFS 4)."
    return "Mappen kunne ikke forbindes. Se systemets log."


def net_text(value, pattern, error):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Refused(error)
    return value


def net_secret(value):
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value) > 127 or not value.isprintable() or value != value.strip():
        raise Refused("Adgangskoden kan ikke bruges. Den må ikke begynde eller slutte med mellemrum og højst fylde 127 tegn.")
    return value


def net_login(req):
    """(user, password, domain) as typed; an empty user means without a login."""
    user = req.get("user") or ""
    if user:
        net_text(user, NET_USER, "Brugernavnet har tegn, der ikke kan bruges.")
    domain = req.get("domain") or ""
    if domain:
        net_text(domain, NET_HOST, "Domænet har tegn, der ikke kan bruges.")
    return user, net_secret(req.get("password")) if user else "", domain


def net_auth_text(user, password, domain):
    return f"username={user}\npassword={password}\n" + (f"domain={domain}\n" if domain else "")


def net_need(kind):
    if not shutil.which(NET_PROGRAMS[kind], path=ENV["PATH"]):
        raise Refused("Det nødvendige program mangler. Tryk Installér under Netværksdrev først.")


def net_add(conf, req):
    net_calm(conf)
    name = net_text(req.get("name"), NET_NAME, "Navnet skal være 2-24 små bogstaver (a-z), tal eller bindestreg")
    title = plain_text(req.get("title") or name, "Navnet", 40).strip()
    if not title or not title.isprintable():
        raise Refused("Navnet er ikke gyldigt")
    kind = req.get("kind")
    if kind not in NET_PORTS:
        raise Refused("Vælg Windows-deling (SMB) eller NFS.")
    server = net_text(req.get("server"), NET_HOST, "Serverens navn eller adresse er ikke gyldig.")
    share = req.get("share")
    if kind == "smb":
        share = net_text(share, NET_SMB_SHARE, "Navnet på den delte mappe kan ikke bruges.").rstrip()
        user, password, domain = net_login(req)
    else:
        share = net_text(share, NET_NFS_PATH, "Stien på serveren skal begynde med / og må ikke have mellemrum.")
        if ".." in share.split("/"):
            raise Refused("Stien på serveren skal begynde med / og må ikke have mellemrum.")
        user = password = domain = ""
    write = req.get("write") is True
    net_need(kind)
    rec = {"name": name, "title": title, "kind": kind, "server": server, "share": share, "user": user, "write": write,
           "ready": False}
    with net_lock():
        if net_record(name) or os.path.lexists(os.path.join(NET_DIR, name + ".json")):
            raise Refused("Der er allerede et netværksdrev med det navn")
        if len(net_records()) >= NET_MAX:
            raise Refused("Der er for mange netværksdrev")
        net_address(server)
        if not net_answers(server, kind):
            raise Refused(NET_NO_ANSWER)
        for unit in net_unit_texts(rec):
            path = os.path.join(NET_UNITS, unit)
            if os.path.lexists(path) and not read_text(path).startswith(NET_MARK):
                raise Refused("Navnet bruges allerede af noget andet på maskinen. Vælg et andet navn.")
        net_mountpoint(name)
        try:
            net_save(rec)
            if user:
                atomic_write(net_cred_path(name), net_auth_text(user, password, domain))
            net_write_units(rec)
            net_systemctl("daemon-reload")
            # Mounted once by itself first, so a wrong password is said now and not some night.
            code, _ = run(["systemctl", "start", net_unit_name(name, "mount")], timeout=NET_MOUNT_SECONDS + 25)
            if code:
                raise Refused(net_why(rec))
            net_systemctl("stop", net_unit_name(name, "mount"))
            net_systemctl("enable", "--now", net_unit_name(name, "automount"))
            rec["ready"] = True
            net_save(rec)
        except BaseException:
            net_drop(name)
            raise
    return {"drive": name}


def net_drop(name):
    """Takes our units, the login and the empty folder away, as far as possible. The record goes last."""
    auto, mount = net_unit_name(name, "automount"), net_unit_name(name, "mount")
    run(["systemctl", "disable", "--now", auto], timeout=60)
    run(["systemctl", "stop", mount], timeout=NET_MOUNT_SECONDS + 25)
    for unit in (auto, mount):
        path = os.path.join(NET_UNITS, unit)
        if read_text(path).startswith(NET_MARK):
            with contextlib.suppress(OSError):
                os.unlink(path)
    run(["systemctl", "daemon-reload"], timeout=60)
    point = net_point(name)
    if not any(target == point for target, _type, _source in net_mounts()):
        run(["chattr", "-i", "--", point], timeout=10)
        with contextlib.suppress(OSError):
            os.rmdir(point)
    for path in (net_cred_path(name), os.path.join(NET_DIR, name + ".json")):
        with contextlib.suppress(OSError):
            os.unlink(path)


def net_wanted(req):
    rec = net_record(req.get("name"))
    if not rec:
        raise Refused(NET_GONE)
    return rec


def net_in_use(name):
    """The folder copies that read from or write to this drive."""
    source = globals().get("fbackup_using_net")
    return source(name) if callable(source) else []


def net_remove(conf, req):
    net_calm(conf)
    with net_lock():
        name = net_text(req.get("name"), NET_NAME, NET_GONE)
        if not os.path.lexists(os.path.join(NET_DIR, name + ".json")):
            raise Refused(NET_GONE)
        users = net_in_use(name)
        if users:
            raise Refused("Drevet bruges af en kopi af mapper og kan ikke fjernes. Fjern først kopien: " + ", ".join(users))
        net_drop(name)
    return {}


def net_set_write(conf, req):
    net_calm(conf)
    with net_lock():
        rec = net_wanted(req)
        write = req.get("write")
        if not isinstance(write, bool):
            raise Refused(NET_GONE)
        if not write and net_in_use(rec["name"]):
            raise Refused("Der gemmes kopier på drevet. Fjern først kopien, før drevet sættes til kun at læse.")
        rec["write"] = write
        run(["systemctl", "stop", net_unit_name(rec["name"], "automount")], timeout=60)
        run(["systemctl", "stop", net_unit_name(rec["name"], "mount")], timeout=NET_MOUNT_SECONDS + 25)
        if any(target == net_point(rec["name"]) for target, _type, _source in net_mounts()):
            run(["systemctl", "start", net_unit_name(rec["name"], "automount")], timeout=60)
            raise Refused("Drevet er i brug lige nu. Luk det, der bruger det, og prøv igen.")
        net_write_units(rec)
        net_systemctl("daemon-reload")
        net_systemctl("enable", "--now", net_unit_name(rec["name"], "automount"))
        net_save(rec)
    return {}


def net_gate(name):
    """Before anything opens the drive: the other machine answers, and its folder really is at the mount point. Refuses
    otherwise, after seconds and never after minutes."""
    rec = net_record(name)
    if not rec or not rec["ready"]:
        raise Refused(NET_GONE)
    point = net_point(name)
    if not any(target == point for target, _type, _source in net_mounts()):
        raise Refused(NET_NOT_UP)
    if not net_answers(rec["server"], rec["kind"]):
        raise Refused(NET_NO_ANSWER)

    def look():
        with os.scandir(point) as entries:
            next(entries, None)
        return True

    came, why = net_bounded(look, NET_TOUCH_SECONDS)
    if not came:
        if why in (errno.EACCES, errno.EPERM):
            raise Refused("Serveren afviste adgangen. Tjek brugernavn og adgangskode (for NFS: at serveren tillader denne maskine).")
        raise Refused(NET_NO_ANSWER)
    if not net_mounted(rec):
        raise Refused(NET_NO_ANSWER)
    return rec


def net_space(point):
    came, value = net_bounded(lambda: list(os.statvfs(point))[:5], 8)
    if not came:
        return None, None
    return value[4] * value[1], value[2] * value[1]  # free, total


def net_state(rec, mounts):
    point = net_point(rec["name"])
    if not rec["ready"] or not any(target == point for target, _type, _source in mounts):
        return "off"
    if not net_answers(rec["server"], rec["kind"]):
        return "down"
    return "ok" if net_mounted(rec, mounts) else "ready"


def net_list(conf):
    records, mounts = net_records(), net_mounts()
    states = [None] * len(records)

    def ask(number_, rec):
        states[number_] = net_state(rec, mounts)

    threads = [threading.Thread(target=ask, args=(i, rec), daemon=True) for i, rec in enumerate(records)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(8)
    drives = []
    for rec, state in zip(records, states):
        row = {**rec, "state": state or "unknown", "address": net_source(rec), "free": None, "total": None,
               "used_by": net_in_use(rec["name"])}
        if state == "ok":  # only what is mounted and answering is asked for its size
            row["free"], row["total"] = net_space(net_point(rec["name"]))
        drives.append(row)
    busy = net_standby_busy(conf)
    job = next((j["id"] for j in (all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else [])
                if j.get("app") == "feature" and j.get("feature") == "netdrives" and j.get("state") in ("queued", "running")), None)
    return {"drives": drives, "installed": feature_ready("netdrives"), "install_job": job, "standby": busy}


def net_local_hosts():
    """The other addresses of the home network this machine is on; at most the 254 around each own address."""
    own = [(name, address, prefix) for name, address, prefix in net_interfaces()
           if net_home_address(address) and not name.startswith(("docker", "veth", "br-", "virbr", "tun", "wg", "tailscale"))]
    mine = {address for _name, address, _prefix in net_interfaces()}
    hosts = []
    for _name, address, prefix in own[:3]:
        network = ipaddress.ip_network(f"{address}/{max(24, min(prefix, 30))}", strict=False)
        hosts += [str(h) for h in network.hosts() if str(h) not in mine]
    return list(dict.fromkeys(hosts))


def net_scan(hosts, seconds=NET_SCAN_SECONDS):
    """{address: {"smb": bool, "nfs": bool}} of those that answer on a sharing port."""
    wanted = [(host, kind) for host in hosts for kind in NET_PORTS]
    found = {}
    guard = threading.Lock()

    def work():
        while True:
            with guard:
                if not wanted:
                    return
                host, kind = wanted.pop()
            if net_connect(host, NET_PORTS[kind], seconds):
                with guard:
                    found.setdefault(host, {"smb": False, "nfs": False})[kind] = True

    threads = [threading.Thread(target=work, daemon=True) for _ in range(64)]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + 20
    for thread in threads:
        thread.join(max(0, deadline - time.monotonic()))
    return found


def net_find(conf):
    found = net_scan(net_local_hosts())
    names = {}

    def name_of(address):
        name = net_within(lambda: socket.gethostbyaddr(address)[0], 2)
        if name and NET_HOST.fullmatch(name) and address in (net_within(lambda: net_lookup(name), 2) or []):
            names[address] = name

    threads = [threading.Thread(target=name_of, args=(a,), daemon=True) for a in list(found)[:40]]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    servers = [{"address": a, "name": names.get(a, ""), **found[a]}
               for a in sorted(found, key=lambda a: ipaddress.ip_address(a))]
    return {"servers": servers[:60]}


def net_shares(conf, req):
    """The shared folders a server says it has. The password is only ever in a file that is root's and gone right after."""
    kind = req.get("kind")
    if kind not in NET_PORTS:
        raise Refused("Vælg Windows-deling (SMB) eller NFS.")
    server = net_text(req.get("server"), NET_HOST, "Serverens navn eller adresse er ikke gyldig.")
    address = net_address(server)
    if not net_connect(address, NET_PORTS[kind]):
        raise Refused(NET_NO_ANSWER)
    if kind == "nfs":
        code, out = run(["showmount", "--no-headers", "-e", address], timeout=15, merge=False)
        rows = [line.split()[0] for line in out.splitlines() if line.strip()] if not code else []
        shares = [{"name": p, "note": ""} for p in rows if NET_NFS_PATH.fullmatch(p)]
        return {"shares": shares[:100], "listed": not code}
    if not shutil.which("smbclient", path=ENV["PATH"]):
        raise Refused("Det nødvendige program mangler. Tryk Installér under Netværksdrev først.")
    user, password, domain = net_login(req)
    args = ["smbclient", "-g", "-t", "8", "-L", "//" + address]
    auth = None
    try:
        if user:
            auth = os.path.join(state_dir("tmp"), f"net-{secrets.token_hex(8)}.auth")
            atomic_write(auth, net_auth_text(user, password, domain))
            args += ["-A", auth]
        else:
            args += ["-N"]
        code, out = run(args, timeout=25)
    finally:
        if auth:
            with contextlib.suppress(OSError):
                os.unlink(auth)
    shares = []
    for line in out.splitlines():
        row = line.split("|")
        if len(row) >= 2 and row[0] == "Disk" and NET_SMB_SHARE.fullmatch(row[1]) and not row[1].endswith("$"):
            shares.append({"name": row[1], "note": clean(row[2], 80) if len(row) > 2 else ""})
    if code and not shares:
        if "LOGON_FAILURE" in out or "ACCESS_DENIED" in out:
            raise Refused("Serveren afviste adgangen. Tjek brugernavn og adgangskode (for NFS: at serveren tillader denne maskine).")
        return {"shares": [], "listed": False}
    return {"shares": shares[:100], "listed": True}


def net_test(conf, req):
    rec = net_wanted(req)
    net_calm(conf)
    net_gate(rec["name"])
    free, total = net_space(net_point(rec["name"]))
    return {"free": free, "total": total}


def net_install(conf):
    net_calm(conf)
    return feature_command(conf, ["feature", "install", "netdrives"])


def net_command(conf, args):
    verb = args[1] if len(args) == 2 else ""
    if verb == "list":
        return net_list(conf)
    if verb == "find":
        return net_find(conf)
    if verb == "install":
        return net_install(conf)
    work = {"add": net_add, "remove": net_remove, "write": net_set_write, "shares": net_shares, "test": net_test}.get(verb)
    if not work:
        raise Refused("Ukendt handling")
    req = read_stdin()
    if not isinstance(req, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return work(conf, req)


def net_file_roots(conf):
    """The drives as folders of the files page. "gate" is asked before one is opened."""
    return [{"id": "share:net:" + rec["name"], "name": rec["title"], "path": net_point(rec["name"]), "kind": "share",
             "place": "", "spare": 0, "deny": {"KioskWarden-backup"}, "time_machine": False,
             "gate": lambda name=rec["name"]: net_gate(name)}
            for rec in net_records() if rec["ready"]]


HANDLERS["netdrive"] = net_command


# ---- rootsrc/73_folderbackup.py
# Copies of folders to another drive or a network drive, with older versions kept. Its own copy engine, not rsync: every
# name is opened relative to an already open folder and never through a link, so nobody who may write in a shared folder can
# lead root anywhere else while a copy runs, and nothing can be written to the system disk when a drive is away (all writing
# goes through the folder that was opened on the drive). A version is a plain folder tree; files that did not change are hard
# links to the version before, where the drive can do that.
#   <drive>/KioskWarden-backup/<copy>/.kw-backup.json        which copy this folder belongs to
#   <drive>/KioskWarden-backup/<copy>/.partial/              the version being made; it is carried on after a power cut
#   <drive>/KioskWarden-backup/<copy>/versions/<date_time>/  one finished version
# What is known about the versions is kept on the system disk too, so the page never has to touch the drive to list them.
FBACKUP_FOLDER = "KioskWarden-backup"
FBACKUP_DIR = "/etc/kiosk-warden/folderbackup"
FBACKUP_UNITS = "/etc/systemd/system"
FBACKUP_UNIT = "kiosk-warden-copies"
FBACKUP_MARK = "# Made by Kiosk Warden (folder copies)."
FBACKUP_NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,23}")
FBACKUP_VERSION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}(-[0-9]{1,3})?")
FBACKUP_MARKER = ".kw-backup.json"
FBACKUP_PART = ".partial"
FBACKUP_TMP = ".kw-tmp-"
FBACKUP_RESTORE = ".kw-restore-"
FBACKUP_MAX = 12
FBACKUP_MAX_SOURCES = 20
FBACKUP_LIST_MAX = 2000
FBACKUP_CHUNK = 1024 * 1024
FBACKUP_CHECK_SECONDS = 10  # how often a running copy looks for the standby and the drives
FBACKUP_VERIFY_DAYS = 30
FBACKUP_TRIES = 3  # nightly tries before it waits for the next night
FBACKUP_NET_SPARE = 1.0  # GB always left free on a network drive
FBACKUP_MAX_ERRORS = 100  # more files than this that cannot be read: something is wrong with the drive or the connection
FBACKUP_SHRINK = 0.5  # fewer files than this share of the version before: nothing old is deleted until somebody has looked
# Errors that mean the drive or the other machine is gone, or cannot take more: the copy stops and is carried on later.
FBACKUP_FATAL = (errno.ENOSPC, errno.EDQUOT, errno.EROFS, errno.EHOSTDOWN, errno.EHOSTUNREACH, errno.ENOTCONN, errno.ETIMEDOUT,
                 errno.ENODEV, errno.ENXIO, errno.ESTALE, errno.ECONNABORTED, errno.ECONNRESET, errno.ENETDOWN, errno.ENETUNREACH)

FBACKUP_GONE = "Kopien findes ikke længere. Genindlæs siden."
FBACKUP_NO_DRIVE = "Drevet til kopien er ikke sat i eller ikke monteret. Der er ikke skrevet noget."
FBACKUP_WRONG = "Mappen med kopierne findes ikke på drevet. Er det det rigtige drev? Der er ikke skrevet noget."
FBACKUP_NO_SOURCE = "En af mapperne findes ikke længere, eller drevet med den er væk. Der er ikke lavet en ny udgave."
FBACKUP_EMPTY = "Mapperne er tomme. Der er ikke lavet en ny udgave, og de gamle er beholdt."
FBACKUP_SAME_DRIVE = "Kopien skal ligge på et andet drev end de mapper, der kopieres."
FBACKUP_CUT = "Forbindelsen til drevet blev afbrudt. Kopien fortsætter, hvor den slap, næste gang."
FBACKUP_PAUSED = "Reserven går forud. Kopien fortsætter, hvor den slap, når den er stoppet igen."

PLACE_OWN[FBACKUP_FOLDER] = "backups"  # counted as backups, and never shared as part of a whole drive


# ---------------------------------------------------------------- what is stored

def fbackup_record(name):
    if not isinstance(name, str) or not FBACKUP_NAME.fullmatch(name):
        return {}
    row = trusted_json(os.path.join(FBACKUP_DIR, name + ".json"))
    dest, sources = row.get("dest"), row.get("sources")
    if row.get("name") != name or not isinstance(dest, dict) or dest.get("type") not in ("place", "net") \
            or not isinstance(dest.get("id"), str) or not isinstance(sources, list) or not sources \
            or not all(isinstance(s, dict) and all(isinstance(s.get(k), str) for k in ("root", "path", "folder")) for s in sources):
        return {}
    whole = lambda key, default, high: row[key] if type(row.get(key)) is int and 0 <= row[key] <= high else default
    return {"name": name, "title": clean(str(row.get("title") or name), 40), "id": str(row.get("id") or ""),
            "dest": {"type": dest["type"], "id": dest["id"]}, "mount": str(row.get("mount") or ""),
            "sources": [{k: s[k] for k in ("root", "path", "folder", "label", "mount") if isinstance(s.get(k), str)}
                        for s in sources[:FBACKUP_MAX_SOURCES]],
            "enabled": row.get("enabled") is True, "hour": whole("hour", 2, 23), "keep": max(1, whole("keep", 14, 365)),
            "months": whole("months", 6, 120), "created": whole("created", 0, 2 ** 40), "since": whole("since", 0, 2 ** 40)}


def fbackup_records():
    try:
        names = sorted(os.listdir(FBACKUP_DIR))
    except OSError:
        return []
    return [rec for rec in (fbackup_record(n[:-5]) for n in names if n.endswith(".json")) if rec]


def fbackup_save(rec):
    atomic_write(os.path.join(private_dir(FBACKUP_DIR), rec["name"] + ".json"), json.dumps(rec, ensure_ascii=False) + "\n")


def fbackup_state_file(name, kind="json"):
    return os.path.join(state_dir("folderbackup"), f"{name}.{kind}")


def fbackup_state(name):
    return read_json(fbackup_state_file(name))


def fbackup_note(name, **changes):
    """Changes what is known about a copy. A full system disk must not stop the copy itself."""
    with contextlib.suppress(OSError):
        with Lock("fbackup-state", 10):
            data = fbackup_state(name)
            data.update(changes)
            atomic_write(fbackup_state_file(name), json.dumps(data, ensure_ascii=False))


def fbackup_using_net(name):
    """The titles of the copies that read from or write to a network drive."""
    root = "share:net:" + name
    return [rec["title"] for rec in fbackup_records()
            if rec["dest"] == {"type": "net", "id": name} or any(s["root"] == root for s in rec["sources"])]


# ---------------------------------------------------------------- the folders, always through open folders

def fbackup_mount_of(path, mounts=None):
    """(mount point, type) of the file system that holds the path, from the kernel's list. No drive is touched."""
    found = ("", "")
    for target, fstype, _source in net_mounts() if mounts is None else mounts:
        if path_inside(path, target) and len(target) >= len(found[0]):
            found = (target, fstype)  # the last one mounted on a point wins
    return found


def fbackup_other_disk(fd):
    """True when the open folder is not on the system disk."""
    return os.fstat(fd).st_dev != os.stat("/").st_dev


def fbackup_child(fd, name, create=False, mode=0o700):
    """A folder inside an open folder, never through a link. The caller closes it."""
    if create:
        with contextlib.suppress(FileExistsError):
            os.mkdir(name, mode, dir_fd=fd)
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)


def fbackup_walk(fd, parts, create=False):
    """The folder parts below an open folder; a new open folder, also for no parts."""
    here = os.dup(fd)
    try:
        for part in parts:
            there = fbackup_child(here, part, create, 0o770)
            os.close(here)
            here = there
        return here
    except BaseException:
        os.close(here)
        raise


def fbackup_stat(fd, name):
    if fd is None:
        return None
    try:
        return os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def fbackup_remove(fd, name):
    """Removes a file, a link or a whole tree inside an open folder. Links are removed, never followed."""
    info = fbackup_stat(fd, name)
    if info is None:
        return
    if stat.S_ISDIR(info.st_mode):
        shutil.rmtree(name, dir_fd=fd)
    else:
        os.unlink(name, dir_fd=fd)


def fbackup_read_json(fd, name):
    try:
        handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError:
        return {}
    with os.fdopen(handle, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            return {}
        try:
            data = json.loads(fh.read(1_000_000))
        except ValueError:
            return {}
    return data if isinstance(data, dict) else {}


def fbackup_write_json(fd, name, data):
    tmp = FBACKUP_TMP + secrets.token_hex(6)
    handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)


def fbackup_abilities(fd):
    """What the drive can do, tried in the folder itself: {"links", "owners", "symlinks", "cases"}. "cases": two names
    that only differ in capital letters are two files."""
    base = FBACKUP_TMP + secrets.token_hex(6)
    names = [base, base + "-l", base + "-s"]
    found = {"links": False, "owners": False, "symlinks": False, "cases": False}
    handle = os.open(base, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        found["cases"] = fbackup_stat(fd, base.upper()) is None
        with contextlib.suppress(OSError):
            os.link(base, names[1], src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            one, two = os.stat(base, dir_fd=fd), os.stat(names[1], dir_fd=fd)
            found["links"] = one.st_ino == two.st_ino and two.st_nlink > 1
        with contextlib.suppress(OSError):
            os.fchown(handle, 65534, 65534)
            found["owners"] = os.fstat(handle).st_uid == 65534
        with contextlib.suppress(OSError):
            os.symlink("x", names[2], dir_fd=fd)
            found["symlinks"] = True
    finally:
        os.close(handle)
        for name in names:
            with contextlib.suppress(OSError):
                os.unlink(name, dir_fd=fd)
    return found


# ---------------------------------------------------------------- where it comes from and where it goes

def fbackup_source(conf, item, rows=None):
    """(row of the files page, parts below it, path) of one folder to copy. Refuses when it cannot be read for sure."""
    row = next((r for r in (file_roots(conf) if rows is None else rows) if r["id"] == item["root"]), None)
    if not row:
        raise Refused(FBACKUP_NO_SOURCE)
    if row.get("gate"):
        row["gate"]()
    parts = file_parts(item["path"], row=row)
    path = os.path.join(row["path"], *parts)
    if protected_path(path):
        raise Refused(FBACKUP_NO_SOURCE)
    return row, parts, path


def fbackup_open_source(conf, item, rows=None):
    """(open folder, row, mount point) of one folder to copy; the mount it was on when chosen must still be there."""
    row, _parts, path = fbackup_source(conf, item, rows)
    try:
        fd = open_dir("/", *path.strip("/").split("/"))
    except OSError:
        raise Refused(FBACKUP_NO_SOURCE) from None
    mount = fbackup_mount_of(path)[0]
    if item.get("mount") and mount != item["mount"]:  # an empty folder where a drive used to be is not the folder
        os.close(fd)
        raise Refused(FBACKUP_NO_SOURCE)
    return fd, row, mount


def fbackup_dest_root(conf, dest):
    """(path of the drive's top, GB to keep free) of where a copy may go. Looks at the drive only after it has answered."""
    if dest["type"] == "net":
        rec = net_record(dest["id"])
        if not rec:
            raise Refused(FBACKUP_NO_DRIVE)
        if not rec["write"]:
            raise Refused(NET_READ_ONLY)
        net_gate(dest["id"])
        return net_point(dest["id"]), FBACKUP_NET_SPARE
    place = next((p for p in conf["places"] if p["id"] == dest["id"] and p["id"] != "system"), None)
    if not place:
        raise Refused(FBACKUP_NO_DRIVE)
    return place["path"], place["min_free_gb"]


def fbackup_open_dest(conf, rec, create=False):
    """(open folder of this copy on the drive, mount point, GB to keep free). The drive must be there every single time:
    mounted, the same one as when the copy was made, not the system disk, and holding this copy's mark."""
    root, spare = fbackup_dest_root(conf, rec["dest"])
    mount, fstype = fbackup_mount_of(root)
    if mount in ("", "/") or fstype == "autofs" or rec.get("mount") and mount != rec["mount"]:
        raise Refused(FBACKUP_NO_DRIVE)
    fds = []
    try:
        fds.append(open_dir("/", *root.strip("/").split("/")))
        if not fbackup_other_disk(fds[0]):
            raise Refused(FBACKUP_NO_DRIVE)
        fds.append(fbackup_child(fds[0], FBACKUP_FOLDER, create))
        fds.append(fbackup_child(fds[1], rec["name"], create))
    except FileNotFoundError:
        raise Refused(FBACKUP_WRONG) from None
    except OSError as exc:
        raise Refused(file_error(exc)) from None
    else:
        base = fds.pop()
    finally:
        for fd in fds:
            os.close(fd)
    try:
        marker = fbackup_read_json(base, FBACKUP_MARKER)
        if create and not marker:
            fbackup_write_json(base, FBACKUP_MARKER, {"id": rec["id"], "name": rec["name"]})
        elif marker.get("id") != rec["id"]:
            raise Refused(FBACKUP_WRONG)
    except OSError as exc:
        os.close(base)
        raise Refused(file_error(exc)) from None
    except BaseException:
        os.close(base)
        raise
    return base, mount, spare


def fbackup_versions(base):
    """The finished versions on the drive, newest first, with what their lists say."""
    try:
        folder = fbackup_child(base, "versions")
    except FileNotFoundError:
        return []
    try:
        rows = []
        names = set(os.listdir(folder))
        for name in names:
            info = fbackup_stat(folder, name)
            if not FBACKUP_VERSION.fullmatch(name) or info is None or not stat.S_ISDIR(info.st_mode):
                continue
            note = fbackup_read_json(folder, name + ".json") if name + ".json" in names else {}
            count = lambda key: note[key] if type(note.get(key)) is int else 0
            rows.append({"version": name, "files": count("files"), "bytes": count("bytes"), "errors": count("errors"),
                         "complete": note.get("complete") is True, "owned": note.get("owned") is True,
                         "sources": [s for s in note.get("sources") or [] if isinstance(s, dict)
                                     and all(isinstance(s.get(k), str) for k in ("folder", "root", "path"))]})
        return sorted(rows, key=lambda r: fbackup_order(r["version"]), reverse=True)
    finally:
        os.close(folder)


def fbackup_order(version):
    """2026-12-30_0200-10 comes after -9: the number after the minute is a number."""
    stem, _, extra = version[10:].partition("-")
    return version[:10] + stem, int(extra or 0)


# ---------------------------------------------------------------- the copy

class FbackupRun:
    """One running job: its counters, and the checks that stop it."""

    def __init__(self, conf, job, checks):
        self.conf, self.job, self.checks = conf, job, checks  # checks: [(mount point, type)] that must stay as they are
        self.files = self.bytes = self.copied = self.linked = self.errors = self.skipped = 0
        self.notes = []
        self.next = 0.0
        self.abilities = {"links": False, "owners": False, "symlinks": True, "cases": True}
        self.cannot = 0  # files whose name or size the drive cannot take
        self.bad = set()
        self.room = None  # (open folder on the drive, bytes to keep free)

    def look(self, force=False):
        """Every few seconds: is the standby wanted, are the drives still there, is there still room?"""
        if not force and time.monotonic() < self.next:
            return
        self.next = time.monotonic() + FBACKUP_CHECK_SECONDS
        if net_standby_busy(self.conf):
            raise Refused(FBACKUP_PAUSED)
        mounts = net_mounts()
        for point, fstype in self.checks:
            if fbackup_mount_of(point, mounts) != (point, fstype):
                raise Refused(FBACKUP_CUT)
        if self.room:
            fd, spare = self.room
            info = os.fstatvfs(fd)
            if info.f_bavail * info.f_frsize < spare:
                raise Refused("Der er ikke plads til mere på drevet. Intet gammelt er slettet for at gøre plads.")
        if self.job:
            self.job.step(f"Arbejder: {self.files} filer set")

    def problem(self, rel, exc):
        """One file that could not be copied. A drive that is gone ends the whole run instead."""
        if exc.errno in (errno.EINVAL, errno.ENAMETOOLONG, errno.EFBIG, errno.EILSEQ):
            self.refuse(rel)  # the same every night: said, but it does not make every version unfinished
            return
        if exc.errno in FBACKUP_FATAL:
            raise Refused(FBACKUP_CUT if exc.errno not in (errno.ENOSPC, errno.EDQUOT) else
                          "Der er ikke plads til mere på drevet. Intet gammelt er slettet for at gøre plads.")
        self.errors += 1
        if self.errors > FBACKUP_MAX_ERRORS:  # over a dead connection every file would take half a minute to fail
            raise Refused("For mange filer kunne ikke læses. Tjek drevet og forbindelsen. De gamle udgaver er beholdt.")
        if len(self.notes) < 20:
            self.notes.append(clean("/".join(rel), 200))
        if self.job:
            self.job.say(f"Kunne ikke kopiere {clean('/'.join(rel), 200)}: {exc.strerror or exc.errno}")


    def refuse(self, rel):
        self.cannot += 1
        if len(self.notes) < 20:
            self.notes.append(clean("/".join(rel), 200))
        if self.job:
            self.job.say(f"Kan ikke ligge på det drev (navnet eller størrelsen): {clean('/'.join(rel), 200)}")


def fbackup_same(one, two, owners):
    """Whether two files can be taken to be the same: size and time, and who owns them where the drive keeps that."""
    if one is None or not stat.S_ISREG(one.st_mode) or one.st_size != two.st_size or abs(one.st_mtime - two.st_mtime) > 2:
        return False
    return not owners or (one.st_uid, one.st_gid, one.st_mode & 0o777) == (two.st_uid, two.st_gid, two.st_mode & 0o777)


def fbackup_skip(name, depth, deny):
    return name.startswith(FILE_HIDDEN) or depth == 0 and (name in (FILE_TRASH, FBACKUP_FOLDER, "lost+found") or name in deny)


def fbackup_measure(run_, src, prev, part, rel, deny, depth=0):
    """(files, bytes that will have to be written) without writing anything."""
    files = need = 0
    run_.look()
    for name in os.listdir(src):
        if fbackup_skip(name, depth, deny) or depth > FILE_MAX_DEPTH:
            continue
        try:
            info = fbackup_stat(src, name)
            if info is None:
                continue
            if stat.S_ISREG(info.st_mode):
                files += 1
                have = fbackup_stat(part, name)
                if not fbackup_same(have, info, run_.abilities["owners"]) and not (
                        run_.abilities["links"] and fbackup_same(fbackup_stat(prev, name), info, run_.abilities["owners"])
                        and "/".join([*rel, name]) not in run_.bad):
                    need += info.st_size
                continue
            if not stat.S_ISDIR(info.st_mode) or info.st_dev != os.fstat(src).st_dev:
                continue
            inner = [fbackup_child(src, name)]
            try:
                for other in (prev, part):
                    there = fbackup_stat(other, name)
                    inner.append(fbackup_child(other, name) if there and stat.S_ISDIR(there.st_mode) else None)
                more, bytes_ = fbackup_measure(run_, *inner, [*rel, name], deny, depth + 1)
                files, need = files + more, need + bytes_
            finally:
                for fd in inner:
                    if fd is not None:
                        os.close(fd)
        except OSError as exc:
            if exc.errno in FBACKUP_FATAL:
                raise Refused(FBACKUP_CUT) from None
    return files, need


def fbackup_data(run_, source, target):
    """Copies the bytes of an open file into another; the number copied."""
    done = 0
    while True:
        chunk = os.read(source, FBACKUP_CHUNK)
        if not chunk:
            return done
        view = memoryview(chunk)
        while view:
            view = view[os.write(target, view):]
        done += len(chunk)
        run_.look()


def fbackup_file(run_, src, prev, dst, name, info, rel):
    """One file into the new version: kept from an earlier try, linked to the version before, or copied under another name
    first, so no half file ever has the real name. An existing file is never written into (it may be an older version too)."""
    owners = run_.abilities["owners"]
    run_.files += 1
    run_.bytes += info.st_size
    have = fbackup_stat(dst, name)
    if fbackup_same(have, info, owners):
        return
    if have is not None and stat.S_ISDIR(have.st_mode):
        fbackup_remove(dst, name)
    tmp = FBACKUP_TMP + secrets.token_hex(6)
    try:
        if run_.abilities["links"] and "/".join(rel) not in run_.bad and fbackup_same(fbackup_stat(prev, name), info, owners):
            try:
                os.link(name, tmp, src_dir_fd=prev, dst_dir_fd=dst, follow_symlinks=False)
                os.replace(tmp, name, src_dir_fd=dst, dst_dir_fd=dst)
                run_.linked += 1
                return
            except OSError as exc:
                if exc.errno in FBACKUP_FATAL:
                    raise
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
        try:
            opened = os.fstat(source)
            if not stat.S_ISREG(opened.st_mode):
                run_.skipped += 1
                return
            target = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
            try:
                fbackup_data(run_, source, target)
                if owners:
                    os.fchown(target, opened.st_uid, opened.st_gid)
                with contextlib.suppress(OSError):
                    os.fchmod(target, opened.st_mode & 0o777)
                with contextlib.suppress(OSError):
                    os.posix_fadvise(target, 0, 0, os.POSIX_FADV_DONTNEED)  # the standby and the screen keep their memory
            finally:
                os.close(target)
            os.utime(tmp, ns=(opened.st_atime_ns, opened.st_mtime_ns), dir_fd=dst, follow_symlinks=False)
            os.replace(tmp, name, src_dir_fd=dst, dst_dir_fd=dst)
            run_.copied += 1
        finally:
            with contextlib.suppress(OSError):
                os.posix_fadvise(source, 0, 0, os.POSIX_FADV_DONTNEED)
            os.close(source)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp, dir_fd=dst)


def fbackup_tree(run_, src, prev, dst, rel, deny, depth=0):
    """Makes dst the same as src. What is in dst from an earlier try and no longer in src is taken out of dst only."""
    run_.look()
    wanted, folded = set(), set()
    for name in sorted(os.listdir(src)):
        if fbackup_skip(name, depth, deny):
            continue
        here = [*rel, name]
        if not run_.abilities["cases"]:
            if name.casefold() in folded:  # the second would silently replace the first
                run_.refuse(here)
                continue
            folded.add(name.casefold())
        try:
            info = fbackup_stat(src, name)
            if info is None:
                continue  # gone since the folder was read
            if stat.S_ISREG(info.st_mode):
                wanted.add(name)
                fbackup_file(run_, src, prev, dst, name, info, here)
            elif stat.S_ISLNK(info.st_mode):
                if not run_.abilities["symlinks"]:
                    run_.skipped += 1
                    continue
                wanted.add(name)
                fbackup_remove(dst, name)
                os.symlink(os.readlink(name, dir_fd=src), name, dir_fd=dst)
            elif stat.S_ISDIR(info.st_mode):
                if info.st_dev != os.fstat(src).st_dev or depth >= FILE_MAX_DEPTH:
                    run_.skipped += 1  # something else is mounted there
                    continue
                wanted.add(name)
                fbackup_folder(run_, src, prev, dst, name, info, here, deny, depth)
            else:
                run_.skipped += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            run_.problem(here, exc)
    for name in os.listdir(dst):
        if name not in wanted:
            fbackup_remove(dst, name)


def fbackup_folder(run_, src, prev, dst, name, info, rel, deny, depth):
    inner = fbackup_child(src, name)
    old = new = None
    try:
        have = fbackup_stat(dst, name)
        if have is not None and not stat.S_ISDIR(have.st_mode):
            os.unlink(name, dir_fd=dst)
        new = fbackup_child(dst, name, True)
        there = fbackup_stat(prev, name)
        if there is not None and stat.S_ISDIR(there.st_mode):
            old = fbackup_child(prev, name)
        fbackup_tree(run_, inner, old, new, rel, deny, depth + 1)
        fbackup_meta(run_, new, info)
    finally:
        for fd in (inner, old, new):
            if fd is not None:
                os.close(fd)


def fbackup_meta(run_, fd, info):
    """Owner, rights and time of a folder, after its contents."""
    with contextlib.suppress(OSError):
        if run_.abilities["owners"]:
            os.fchown(fd, info.st_uid, info.st_gid)
        os.fchmod(fd, stat.S_IMODE(info.st_mode) & 0o2777 | 0o700)
    with contextlib.suppress(OSError):
        os.utime(fd, ns=(info.st_atime_ns, info.st_mtime_ns))


def fbackup_keep(versions, keep, months):
    """The names of the finished versions that stay: the newest `keep`, and the newest of each of the last `months` months."""
    good = [v["version"] for v in versions if v["complete"]]
    stay = set(good[:max(1, keep)])
    seen = []
    for version in good:
        month = version[:7]
        if month not in seen:
            seen.append(month)
            if len(seen) <= months:
                stay.add(version)
    return stay


def fbackup_drop_version(folder, version):
    """Takes one version away. The list goes first, so a half deleted one never looks finished."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(version + ".json", dir_fd=folder)
    doomed = ".deleting-" + version
    fbackup_remove(folder, doomed)
    os.rename(version, doomed, src_dir_fd=folder, dst_dir_fd=folder)
    fbackup_remove(folder, doomed)


def fbackup_prune(run_, base, rec):
    """Old versions go only after a new finished one is safely there; the newest finished one never goes."""
    versions = fbackup_versions(base)
    if not any(v["complete"] for v in versions):
        return 0
    stay = fbackup_keep(versions, rec["keep"], rec["months"])
    newest = next(v["version"] for v in versions if v["complete"])
    # An unfinished version older than the newest finished one holds nothing that one lacks.
    drop = [v["version"] for v in versions if v["version"] not in stay
            and (v["complete"] or fbackup_order(v["version"]) < fbackup_order(newest))]
    if not drop:
        return 0
    folder = fbackup_child(base, "versions")
    try:
        for version in drop:
            run_.look()
            fbackup_drop_version(folder, version)
    finally:
        os.close(folder)
    return len(drop)


def fbackup_quiet(jid):
    """This job takes little: the screen, the standby's DNS and everything else go first."""
    with contextlib.suppress(OSError):
        os.nice(19)
    run(["ionice", "-c", "3", "-p", str(os.getpid())], timeout=10)
    run(["systemctl", "set-property", "--runtime", f"kiosk-warden-job-{jid}.service", "MemoryHigh=256M", "CPUWeight=20",
         "IOWeight=20"], timeout=20)


def fbackup_sync(fd):
    """Everything written to the copy's drive is on the disk (or the server) before the version gets its name."""
    code, out = run(["sync", "-f", "--", f"/proc/{os.getpid()}/fd/{fd}"], timeout=1800)
    if code:
        raise Refused("Drevet kunne ikke gemme det sidste. " + last_line(out, ""))


def fbackup_make(conf, job, rec):
    """One new version. Returns what it says about itself."""
    state = fbackup_state(rec["name"])
    base, mount, spare = fbackup_open_dest(conf, rec)
    open_fds = [base]
    try:
        rows = file_roots(conf)
        sources, checks = [], [(mount, fbackup_mount_of(mount)[1])]
        for item in rec["sources"]:
            fd, row, where = fbackup_open_source(conf, item, rows)
            open_fds.append(fd)
            if where == mount:
                raise Refused(FBACKUP_SAME_DRIVE)
            sources.append((item, fd, row["deny"]))
            checks.append((where, fbackup_mount_of(where)[1]))
        run_ = FbackupRun(conf, job, checks)
        run_.abilities = fbackup_abilities(base)
        run_.bad = set(state.get("bad") or [])
        versions = fbackup_versions(base)
        before = next((v for v in versions if v["complete"]), None)
        folder = fbackup_child(base, "versions", True)
        open_fds.append(folder)
        for name in os.listdir(folder):  # half deleted ones from a power cut
            if name.startswith(".deleting-"):
                fbackup_remove(folder, name)
        part = fbackup_child(base, FBACKUP_PART, True)
        open_fds.append(part)
        old = None
        if versions:  # unchanged files are linked from the newest one, also when a file or two were missing in it
            old = fbackup_child(folder, versions[0]["version"])
            open_fds.append(old)

        def inner(parent, name):
            info = fbackup_stat(parent, name) if parent is not None else None
            if info is None or not stat.S_ISDIR(info.st_mode):
                return None
            open_fds.append(fbackup_child(parent, name))
            return open_fds[-1]

        job.step("Tæller filerne og ser, om der er plads")
        files = need = 0
        for item, fd, deny in sources:
            count, bytes_ = fbackup_measure(run_, fd, inner(old, item["folder"]), inner(part, item["folder"]),
                                            [item["folder"]], deny)
            files, need = files + count, need + bytes_
        if not files and before and before["files"]:
            raise Refused(FBACKUP_EMPTY)
        info = os.fstatvfs(base)
        free = info.f_bavail * info.f_frsize
        if need + spare * 1e9 > free:
            raise Refused(f"Der er ikke plads: kopien skal bruge {need / 1e9:.1f} GB, og der er {free / 1e9:.1f} GB ledig, "
                          f"hvoraf {spare:.0f} GB altid holdes fri. Intet gammelt er slettet. Gem færre udgaver, eller brug et større drev.")
        run_.room = (base, spare * 1e9)
        job.step("Kopierer filerne")
        wanted = set()
        for item, fd, deny in sources:
            wanted.add(item["folder"])
            target = fbackup_child(part, item["folder"], True)
            open_fds.append(target)
            fbackup_tree(run_, fd, inner(old, item["folder"]), target, [item["folder"]], deny)
            fbackup_meta(run_, target, os.fstat(fd))
        for name in os.listdir(part):
            if name not in wanted:
                fbackup_remove(part, name)
        run_.look(force=True)  # a drive that went away while we copied must not end in a finished version
        job.step("Skriver det hele færdigt på drevet")
        fbackup_sync(base)
        minute, number_ = time.strftime("%Y-%m-%d_%H%M"), 1
        version = minute
        while fbackup_stat(folder, version) or fbackup_stat(folder, version + ".json"):
            number_ += 1
            version = f"{minute}-{number_}"
        note = {"version": version, "files": run_.files, "bytes": run_.bytes, "errors": run_.errors,
                "complete": not run_.errors, "cannot": run_.cannot, "owned": run_.abilities["owners"], "links": run_.abilities["links"],
                "sources": [{k: item[k] for k in ("folder", "root", "path")} for item, _fd, _deny in sources]}
        os.rename(FBACKUP_PART, version, src_dir_fd=base, dst_dir_fd=folder)
        fbackup_write_json(folder, version + ".json", note)
        os.fsync(folder)
        os.fsync(base)
        note.update(copied=run_.copied, linked=run_.linked, skipped=run_.skipped, notes=run_.notes,
                    before=before["files"] if before else None)
        return note, run_
    finally:
        for fd in reversed(open_fds):
            with contextlib.suppress(OSError):
                os.close(fd)


def fbackup_after(conf, rec, note, run_):
    """Retention, and what the page is told. Called with the new version safely in place."""
    state = fbackup_state(rec["name"])
    hold = state.get("hold") or ""
    if note["before"] and note["before"] > 10 and note["files"] < note["before"] * FBACKUP_SHRINK:
        hold = (f"Der er kun {note['files']} filer mod {note['before']} sidst. Intet gammelt slettes, før du har set efter "
                "og trykket på, at det er i orden.")
    base = fbackup_open_dest(conf, rec)[0]
    try:
        removed = 0
        if note["complete"] and not hold and not state.get("bad"):
            removed = fbackup_prune(run_, base, rec)
        versions = fbackup_versions(base)
        info = os.fstatvfs(base)
        free = info.f_bavail * info.f_frsize
    finally:
        os.close(base)
    fbackup_note(rec["name"], hold=hold, links=note["links"], free=free, removed=removed, skipped=note["skipped"],
                 cannot=note["cannot"], versions=[{k: v[k] for k in ("version", "files", "bytes", "complete")} for v in versions[:200]])


def work_fbackup_run(conf, job, spec):
    rec = fbackup_wanted((spec or {}).get("name"))
    net_calm(conf)
    fbackup_quiet(job.data["id"])
    fbackup_note(rec["name"], tried=int(time.time()))
    try:
        with Lock("fbackup-" + rec["name"], 5) as lock:
            if not lock.got:
                raise Refused(BUSY)
            note, run_ = fbackup_make(conf, job, rec)
            if note["complete"]:
                fbackup_note(rec["name"], ok=int(time.time()), error="", error_at=None, waiting=None)
            fbackup_after(conf, rec, note, run_)
    except Refused as exc:
        fbackup_note(rec["name"], error=str(exc), error_at=int(time.time()))
        raise
    except OSError as exc:
        reason = FBACKUP_CUT if exc.errno in FBACKUP_FATAL else file_error(exc)
        fbackup_note(rec["name"], error=reason, error_at=int(time.time()))
        raise Refused(reason) from None
    if not note["complete"]:
        reason = (f"Kopien blev lavet, men {note['errors']} filer kunne ikke læses (se jobbets log). "
                  "De gamle udgaver er beholdt.")
        fbackup_note(rec["name"], error=reason, error_at=int(time.time()))
        raise Refused(reason)
    job.say(f"{note['files']} filer, {note['copied']} kopieret, {note['linked']} uændrede")


# ---------------------------------------------------------------- reading a version back, once a month

def fbackup_hash(run_, fd, name):
    """sha256 of a file, read from the drive itself as far as the kernel can be asked to."""
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return ""
        with contextlib.suppress(OSError):
            os.posix_fadvise(handle, 0, 0, os.POSIX_FADV_DONTNEED)
        digest = hashlib.sha256()
        while True:
            chunk = os.read(handle, FBACKUP_CHUNK)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)
            run_.look()
    finally:
        with contextlib.suppress(OSError):
            os.posix_fadvise(handle, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(handle)


def fbackup_prove(run_, copy_fd, original_fd, rel, known, sums, bad, depth=0):
    """Reads every file of a version. It is compared with what was read a month ago, or with the original when that has not
    changed since the copy was made."""
    for name in os.listdir(copy_fd):
        here = "/".join([*rel, name])
        try:
            info = fbackup_stat(copy_fd, name)
            if info is None or depth > FILE_MAX_DEPTH:
                continue
            if stat.S_ISDIR(info.st_mode):
                inner = fbackup_child(copy_fd, name)
                original = None
                try:
                    there = fbackup_stat(original_fd, name)
                    if there is not None and stat.S_ISDIR(there.st_mode):
                        original = fbackup_child(original_fd, name)
                    fbackup_prove(run_, inner, original, [*rel, name], known, sums, bad, depth + 1)
                finally:
                    os.close(inner)
                    if original is not None:
                        os.close(original)
            elif stat.S_ISREG(info.st_mode):
                run_.files += 1
                run_.look()
                found = fbackup_hash(run_, copy_fd, name)
                before = known.get(here)
                if before and before[:2] == [info.st_size, int(info.st_mtime)]:
                    if before[2] != found:
                        bad.append(here)
                        sums[here] = before  # what it should be is kept
                        continue
                elif fbackup_same(fbackup_stat(original_fd, name), info, False) and fbackup_hash(run_, original_fd, name) != found:
                    bad.append(here)
                    continue
                sums[here] = [info.st_size, int(info.st_mtime), found]
        except OSError as exc:
            if exc.errno in FBACKUP_FATAL and exc.errno != errno.EIO:
                raise Refused(FBACKUP_CUT) from None
            bad.append(here)


def work_fbackup_verify(conf, job, spec):
    rec = fbackup_wanted((spec or {}).get("name"))
    net_calm(conf)
    fbackup_quiet(job.data["id"])
    fbackup_note(rec["name"], verify_tried=int(time.time()))
    with Lock("fbackup-" + rec["name"], 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        base, mount, _spare = fbackup_open_dest(conf, rec)
        fds = [base]
        try:
            newest = next((v for v in fbackup_versions(base) if v["complete"]), None)
            if not newest:
                raise Refused("Der er ingen færdig udgave at læse endnu.")
            versions = fbackup_child(base, "versions")
            fds.append(versions)
            top = fbackup_child(versions, newest["version"])
            fds.append(top)
            run_ = FbackupRun(conf, job, [(mount, fbackup_mount_of(mount)[1])])
            job.step("Læser alle filer i den nyeste udgave")
            known = read_json(fbackup_state_file(rec["name"], "sums"))
            sums, bad, rows = {}, [], file_roots(conf)
            for item in newest["sources"]:
                original = None
                try:
                    original = fbackup_open_source(conf, item, rows)[0]
                    fds.append(original)
                except Refused:  # the original is away: the copy is still read
                    pass
                inner = fbackup_child(top, item["folder"])
                fds.append(inner)
                fbackup_prove(run_, inner, original, [item["folder"]], known, sums, bad)
        finally:
            for fd in reversed(fds):
                os.close(fd)
    with contextlib.suppress(OSError):
        atomic_write(fbackup_state_file(rec["name"], "sums"), json.dumps(sums))
    result = {"at": int(time.time()), "version": newest["version"], "files": run_.files, "bad": len(bad),
              "names": [clean(b, 200) for b in bad[:20]]}
    fbackup_note(rec["name"], verify=result, bad=bad[:5000])
    if bad:
        for name in result["names"]:
            job.say("Kan ikke læses rigtigt: " + name)
        raise Refused(f"{len(bad)} filer i kopien kunne ikke læses rigtigt. Intet gammelt bliver slettet. "
                      "Tjek drevet, kør en ny kopi, og læs den efter.")


# ---------------------------------------------------------------- restoring

def fbackup_rel(path):
    """The names of a path inside a version: nothing that steps outside, nothing of our own."""
    if path in ("", None):
        return []
    if not isinstance(path, str) or len(path) > FILE_MAX_PATH or "\0" in path:
        raise Refused(FILE_BAD_PATH)
    parts = path.strip("/").split("/")
    if len(parts) > FILE_MAX_DEPTH or any(p in ("", ".", "..") or p.startswith(FILE_HIDDEN) for p in parts) \
            or any(any("\ud800" <= c <= "\udfff" for c in p) for p in parts):
        raise Refused(FILE_BAD_PATH)
    return parts


def fbackup_open_version(conf, rec, version):
    """(open folder of the version, what its list says)."""
    if not isinstance(version, str) or not FBACKUP_VERSION.fullmatch(version):
        raise Refused("Udgaven findes ikke")
    base = fbackup_open_dest(conf, rec)[0]
    try:
        row = next((v for v in fbackup_versions(base) if v["version"] == version), None)
        if not row:
            raise Refused("Udgaven findes ikke")
        folder = fbackup_child(base, "versions")
        try:
            return fbackup_child(folder, version), row
        finally:
            os.close(folder)
    finally:
        os.close(base)


def fbackup_browse(conf, req):
    rec = fbackup_wanted(req.get("name"))
    parts = fbackup_rel(req.get("path"))
    top, row = fbackup_open_version(conf, rec, req.get("version"))
    try:
        try:
            folder = fbackup_walk(top, parts)
        except OSError:
            raise Refused(FILE_GONE) from None
        try:
            entries, total = [], 0
            for name in sorted(os.listdir(folder), key=str.casefold):
                if name.startswith(FILE_HIDDEN):
                    continue
                info = fbackup_stat(folder, name)
                if info is None:
                    continue
                total += 1
                if len(entries) < FBACKUP_LIST_MAX:
                    entry = {"name": file_show(name), "dir": stat.S_ISDIR(info.st_mode),
                             "size": info.st_size if stat.S_ISREG(info.st_mode) else None, "mtime": int(info.st_mtime),
                             "link": stat.S_ISLNK(info.st_mode), "unusable": file_show(name) != name}
                    entries.append(entry)
        finally:
            os.close(folder)
    finally:
        os.close(top)
    entries.sort(key=lambda e: not e["dir"])
    labels = {s["folder"]: s.get("label") or s["folder"] for s in rec["sources"]}
    if not parts:
        for entry in entries:
            entry["label"] = labels.get(entry["name"], entry["name"])
    return {"entries": entries, "total": total, "files": row["files"]}


def fbackup_put(run_, src, src_name, dst, dst_name, owner):
    """Copies a file, link or folder out of a version to a name that does not exist. owner: (uid, gid) when the copy does
    not know who owned it, else None."""
    info = os.stat(src_name, dir_fd=src, follow_symlinks=False)
    who = owner or (info.st_uid, info.st_gid)
    if stat.S_ISLNK(info.st_mode):
        os.symlink(os.readlink(src_name, dir_fd=src), dst_name, dir_fd=dst)
        return
    if stat.S_ISDIR(info.st_mode):
        inner = fbackup_child(src, src_name)
        try:
            os.mkdir(dst_name, 0o700, dir_fd=dst)
            new = fbackup_child(dst, dst_name)
            try:
                for name in os.listdir(inner):
                    if not name.startswith(FILE_HIDDEN):
                        try:
                            fbackup_put(run_, inner, name, new, name, owner)
                        except OSError as exc:
                            run_.problem([dst_name, name], exc)
                with contextlib.suppress(OSError):
                    os.fchown(new, *who)
                with contextlib.suppress(OSError):
                    os.fchmod(new, (0o2770 if owner else stat.S_IMODE(info.st_mode) & 0o2777) | 0o700)
                with contextlib.suppress(OSError):
                    os.utime(new, ns=(info.st_atime_ns, info.st_mtime_ns))
            finally:
                os.close(new)
        finally:
            os.close(inner)
        return
    if not stat.S_ISREG(info.st_mode):
        run_.skipped += 1
        return
    source = os.open(src_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
    try:
        target = os.open(dst_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
        try:
            fbackup_data(run_, source, target)
            run_.files += 1
            with contextlib.suppress(OSError):
                os.fchown(target, *who)
            with contextlib.suppress(OSError):
                os.fchmod(target, 0o660 if owner else info.st_mode & 0o777)
            os.fsync(target)
        finally:
            os.close(target)
        os.utime(dst_name, ns=(info.st_atime_ns, info.st_mtime_ns), dir_fd=dst, follow_symlinks=False)
    finally:
        os.close(source)


def fbackup_free_name(fd, name, folder):
    """"name (gendannet 2026-12-30)", numbered until it is free. Nothing that is there is ever overwritten."""
    stem, ext = (name, "") if folder else os.path.splitext(name)
    stem = stem.encode()[:200].decode("utf-8", "ignore")
    day = time.strftime("%Y-%m-%d")
    for number_ in range(1, 200):
        tail = f" (gendannet {day})" if number_ == 1 else f" (gendannet {day}, {number_})"
        if fbackup_stat(fd, stem + tail + ext) is None:
            return stem + tail + ext
    raise Refused("Der ligger allerede mange gendannede udgaver af den. Ryd op, og prøv igen.")


def work_fbackup_restore(conf, job, spec):
    spec = spec or {}
    rec = fbackup_wanted(spec.get("name"))
    net_calm(conf)
    parts = fbackup_rel(spec.get("path"))
    if not parts:
        raise Refused(FILE_BAD_PATH)
    fbackup_quiet(job.data["id"])
    top, row = fbackup_open_version(conf, rec, spec.get("version"))
    fds = [top]
    try:
        item = next((s for s in row["sources"] if s["folder"] == parts[0]), None)
        if not item:
            raise Refused(FILE_GONE)
        # The folder it came from, as it is now. A folder that has been deleted since is made again below its root.
        known = next((s for s in rec["sources"] if s["folder"] == parts[0]), {})
        rows = file_roots(conf)
        home, home_parts, path = fbackup_source(conf, item, rows)
        if known.get("mount") and fbackup_mount_of(path)[0] != known["mount"]:
            raise Refused(FBACKUP_NO_SOURCE)
        if home["id"].startswith("share:net:") and not net_record(home["id"][10:]).get("write"):
            raise Refused(NET_READ_ONLY)
        try:
            root = open_dir("/", *home["path"].strip("/").split("/"))
        except OSError:
            raise Refused(FBACKUP_NO_SOURCE) from None
        fds.append(root)
        if len(parts) == 1:  # the whole folder comes back as a new folder beside what is in it
            into, inside_version, wanted = home_parts, [], item["path"].strip("/").split("/")[-1] or item["folder"]
            src_name = parts[0]
        else:
            into, inside_version, wanted = [*home_parts, *parts[1:-1]], parts[:-1], parts[-1]
            src_name = parts[-1]
        try:
            source = fbackup_walk(top, inside_version)
            fds.append(source)
            info = os.stat(src_name, dir_fd=source, follow_symlinks=False)
        except OSError:
            raise Refused(FILE_GONE) from None
        target = os.dup(root)
        fds.append(target)
        for part in into:  # missing folders are made again, owned like the one above them
            above = os.fstat(target)
            made = fbackup_stat(target, part) is None
            there = fbackup_child(target, part, True, 0o770)
            fds.append(there)
            if made:
                with contextlib.suppress(OSError):
                    os.fchown(there, above.st_uid, above.st_gid)
                    os.fchmod(there, stat.S_IMODE(above.st_mode))
            target = there
        above = os.fstat(target)
        free = os.fstatvfs(target)
        if info.st_size + home["spare"] * 1e9 > free.f_bavail * free.f_frsize:
            raise Refused(FILE_NO_ROOM)
        run_ = FbackupRun(conf, job, [(fbackup_mount_of(path)[0], fbackup_mount_of(path)[1])])
        run_.room = (target, home["spare"] * 1e9)
        name = fbackup_free_name(target, wanted, stat.S_ISDIR(info.st_mode))
        job.step("Gendanner")
        # Built under a hidden name that only root can get into, and given its real name when it is whole.
        tmp = FBACKUP_RESTORE + secrets.token_hex(6)
        os.mkdir(tmp, 0o700, dir_fd=target)
        holder = fbackup_child(target, tmp)
        fds.append(holder)
        if os.fstat(holder).st_uid not in (0, ROOT_UID):  # somebody who may write here swapped it
            raise Refused(FILE_READONLY)
        try:
            fbackup_put(run_, source, src_name, holder, "it", None if row["owned"] else (above.st_uid, above.st_gid))
            if fbackup_stat(target, name) is not None:
                raise Refused("Der er allerede noget med det navn. Prøv igen.")
            os.rename("it", name, src_dir_fd=holder, dst_dir_fd=target)
        finally:
            fbackup_remove(target, tmp)
    except OSError as exc:
        raise Refused(FBACKUP_CUT if exc.errno in FBACKUP_FATAL else file_error(exc)) from None
    finally:
        for fd in reversed(fds):
            with contextlib.suppress(OSError):
                os.close(fd)
    where = "/".join([home["name"], *into])
    job.save(restored={"name": clean(file_show(name), 255), "where": clean(where, 400)})
    if run_.errors:
        raise Refused(f"Gendannet som {clean(file_show(name), 200)}, men {run_.errors} filer kunne ikke læses. Se jobbets log.")


# ---------------------------------------------------------------- the page's actions

def fbackup_wanted(name):
    rec = fbackup_record(name)
    if not rec:
        raise Refused(FBACKUP_GONE)
    return rec


def fbackup_jobs(name=None):
    """The copy jobs that wait or run."""
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    return [j for j in jobs if str(j.get("what")).startswith("fbackup-") and j.get("state") in ("queued", "running")
            and (name is None or j.get("copy") == name)]


def fbackup_settle(conf):
    """A job that was stopped or cut off is marked as ended. One that still holds its lock is left alone."""
    for job in fbackup_jobs():
        if JOB_APP.fullmatch(str(job.get("app") or "")):
            settle_app(conf, job["app"], False)


def fbackup_queue(conf, name, what, spec=None):
    return queue_job(conf, "disk-bk:" + name, what, {"name": name, **(spec or {})}, copy=name)


def fbackup_label(row, parts):
    return " / ".join([row["name"], *parts])


def fbackup_folders(conf, wanted, dest_mount):
    """The chosen folders as they are stored. Each gets its own folder inside a version."""
    if not isinstance(wanted, list) or not 0 < len(wanted) <= FBACKUP_MAX_SOURCES:
        raise Refused("Vælg mindst én mappe, der skal kopieres.")
    rows, found, used = file_roots(conf), [], set()
    for item in wanted:
        if not isinstance(item, dict) or not isinstance(item.get("root"), str) or not isinstance(item.get("path", ""), str):
            raise Refused(FILE_BAD_PATH)
        item = {"root": item["root"], "path": item.get("path", "").strip("/")}
        fd, row, mount = fbackup_open_source(conf, item, rows)
        os.close(fd)
        parts = file_parts(item["path"], row=row)
        path = os.path.join(row["path"], *parts)
        if mount == dest_mount:
            raise Refused(FBACKUP_SAME_DRIVE)
        if any(path_overlaps(path, other) for other, _ in found):
            raise Refused("To af de valgte mapper ligger inden i hinanden. Vælg kun den yderste.")
        stem = re.sub(r"[^\w .-]+", "-", parts[-1] if parts else row["name"]).strip(" .-")[:60] or "mappe"
        folder, number_ = stem, 1
        while folder.casefold() in used:
            number_ += 1
            folder = f"{stem}-{number_}"
        used.add(folder.casefold())
        found.append((path, {**item, "folder": folder, "label": clean(fbackup_label(row, parts), 120), "mount": mount}))
    return [item for _path, item in found]


def fbackup_settings(req, rec):
    """The choices that can be changed later."""
    for key, low, high in (("hour", 0, 23), ("keep", 1, 365), ("months", 0, 120)):
        if key in req:
            rec[key] = whole_number(req[key], low, high, "Tallet")
    if "enabled" in req:
        if not isinstance(req["enabled"], bool):
            raise Refused(FBACKUP_GONE)
        if req["enabled"] and not rec.get("enabled"):
            rec["since"] = int(time.time())  # the first time is the coming night, not right now
        rec["enabled"] = req["enabled"]
    return rec


def fbackup_add(conf, req):
    net_calm(conf)
    name = req.get("name")
    if not isinstance(name, str) or not FBACKUP_NAME.fullmatch(name):
        raise Refused("Navnet skal være 2-24 små bogstaver (a-z), tal eller bindestreg")
    title = plain_text(req.get("title") or name, "Navnet", 40).strip()
    if not title or not title.isprintable():
        raise Refused("Navnet er ikke gyldigt")
    dest = req.get("dest")
    if not isinstance(dest, dict) or dest.get("type") not in ("place", "net") or not isinstance(dest.get("id"), str):
        raise Refused("Vælg, hvor kopien skal ligge.")
    with Lock("fbackup-edit", 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        if os.path.lexists(os.path.join(FBACKUP_DIR, name + ".json")):
            raise Refused("Der er allerede en kopi med det navn")
        if len(fbackup_records()) >= FBACKUP_MAX:
            raise Refused("Der er for mange kopier")
        rec = {"name": name, "title": title, "id": secrets.token_hex(12), "dest": {"type": dest["type"], "id": dest["id"]},
               "enabled": False, "hour": 2, "keep": 14, "months": 6, "created": int(time.time()), "since": 0}
        fbackup_settings(req, rec)
        root, _spare = fbackup_dest_root(conf, rec["dest"])
        mount = fbackup_mount_of(root)[0]
        if mount in ("", "/"):
            raise Refused(FBACKUP_SAME_DRIVE if mount == "/" else FBACKUP_NO_DRIVE)
        rec["mount"] = mount
        rec["sources"] = fbackup_folders(conf, req.get("sources"), mount)
        base = fbackup_open_dest(conf, rec, create=True)[0]
        try:
            links = fbackup_abilities(base)["links"]
        finally:
            os.close(base)
        fbackup_save(rec)
        for kind in ("json", "sums"):  # an older copy with the same name says nothing about this one
            with contextlib.suppress(OSError):
                os.unlink(fbackup_state_file(name, kind))
        fbackup_note(name, links=links)
        fbackup_timer()
    return {"copy": name, "links": links}


def fbackup_edit(conf, req):
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    fbackup_save(fbackup_settings(req, rec))
    if req.get("release") is True:  # "I have looked: it is right that there are fewer files"
        fbackup_note(rec["name"], hold="")
    fbackup_timer()
    return {}


def fbackup_delete(conf, req):
    """Forgets the copy. What is on the drive stays there."""
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    fbackup_settle(conf)
    if fbackup_jobs(rec["name"]):
        raise Refused(BUSY)
    for path in (os.path.join(FBACKUP_DIR, rec["name"] + ".json"), fbackup_state_file(rec["name"]),
                 fbackup_state_file(rec["name"], "sums")):
        with contextlib.suppress(OSError):
            os.unlink(path)
    fbackup_timer()
    return {}


def fbackup_start(conf, req, what):
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    if what == "fbackup-run" and not shutil.which("sync", path=ENV["PATH"]):
        raise Refused("Programmet sync mangler på maskinen")
    spec = {}
    if what == "fbackup-restore":
        if not isinstance(req.get("version"), str) or not FBACKUP_VERSION.fullmatch(req["version"]):
            raise Refused("Udgaven findes ikke")
        spec = {"version": req["version"], "path": "/".join(fbackup_rel(req.get("path")))}
        if not spec["path"]:
            raise Refused(FILE_BAD_PATH)
    return fbackup_queue(conf, rec["name"], what, spec)


def fbackup_targets(conf):
    """Where a copy can go: drives taken into use (not the system disk) and network drives that may be written to."""
    found = [{"type": "place", "id": p["id"], "name": p["name"]} for p in conf["places"]
             if p["id"] != "system" and fbackup_mount_of(p["path"])[0] not in ("", "/")]
    return found + [{"type": "net", "id": r["name"], "name": r["title"]} for r in net_records() if r["ready"] and r["write"]]


def fbackup_due(rec, state, now_):
    """The last time of night it should have run, when it has not run since then; else None."""
    today = time.localtime(now_)
    slot = time.mktime((today.tm_year, today.tm_mon, today.tm_mday, rec["hour"], 0, 0, 0, 0, -1))
    if slot > now_:
        slot = time.mktime((today.tm_year, today.tm_mon, today.tm_mday - 1, rec["hour"], 0, 0, 0, 0, -1))
    if max(rec["created"], rec["since"]) > slot or (state.get("ok") or 0) >= slot:
        return None
    return slot


def fbackup_tick(conf):
    """Once an hour from the timer. It only starts jobs, one at a time, and never touches a drive itself."""
    records = [r for r in fbackup_records() if r["enabled"]]
    fbackup_settle(conf)
    if not records or fbackup_jobs():
        return {"started": None}
    now_ = time.time()
    due, prove = [], []
    for rec in records:
        state = fbackup_state(rec["name"])
        slot = fbackup_due(rec, state, now_)
        if slot:
            tries = state.get("tries") if state.get("slot") == slot else 0
            if (tries or 0) < FBACKUP_TRIES:
                due.append((rec, slot, tries or 0))
        checked = max((state.get("verify") or {}).get("at") or 0, state.get("verify_tried") or 0)
        if state.get("ok") and not slot and now_ - max(checked, rec["created"]) > FBACKUP_VERIFY_DAYS * 86400:
            prove.append(rec)
    if not due and not prove:
        return {"started": None}
    if net_standby_busy(conf):  # not counted as a try: it starts when the standby is stopped again
        for rec, _slot, _tries in due:
            fbackup_note(rec["name"], waiting=int(now_))
        return {"started": None}
    if due:
        rec, slot, tries = min(due, key=lambda d: (d[2], d[0]["name"]))
        fbackup_note(rec["name"], slot=slot, tries=tries + 1, waiting=None)
        fbackup_queue(conf, rec["name"], "fbackup-run")
        return {"started": rec["name"]}
    fbackup_note(prove[0]["name"], verify_tried=int(now_))
    fbackup_queue(conf, prove[0]["name"], "fbackup-verify")
    return {"started": prove[0]["name"]}


def fbackup_timer():
    """The hourly timer is there only while at least one copy is set to run by itself."""
    service = os.path.join(FBACKUP_UNITS, FBACKUP_UNIT + ".service")
    timer = os.path.join(FBACKUP_UNITS, FBACKUP_UNIT + ".timer")
    if any(r["enabled"] for r in fbackup_records()):
        disk_save(service, f"{FBACKUP_MARK}\n[Unit]\nDescription=Kiosk Warden: start the folder copies that are due\n\n"
                  f"[Service]\nType=oneshot\nNice=19\nExecStart={HELPER} copies tick\n", "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(timer, f"{FBACKUP_MARK}\n[Unit]\nDescription=Kiosk Warden: folder copies\n\n"
                  "[Timer]\nOnBootSec=15min\nOnCalendar=hourly\nRandomizedDelaySec=5min\nPersistent=true\n\n"
                  "[Install]\nWantedBy=timers.target\n", "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")
        net_systemctl("daemon-reload")
        net_systemctl("enable", "--now", FBACKUP_UNIT + ".timer")
    elif read_text(timer).startswith(FBACKUP_MARK):
        run(["systemctl", "disable", "--now", FBACKUP_UNIT + ".timer"], timeout=60)
        for path in (timer, service):
            with contextlib.suppress(OSError):
                os.unlink(path)
        run(["systemctl", "daemon-reload"], timeout=60)


def fbackup_list(conf):
    """Only what is written down on the system disk: a drive that is away or a server that is down changes nothing here."""
    fbackup_settle(conf)
    running, targets = fbackup_jobs(), fbackup_targets(conf)
    copies = []
    for rec in fbackup_records():
        state = fbackup_state(rec["name"])
        job = next((j for j in running if j.get("copy") == rec["name"]), None)
        where = next((t["name"] for t in targets if {"type": t["type"], "id": t["id"]} == rec["dest"]), "")
        copies.append({"name": rec["name"], "title": rec["title"], "folders": [s.get("label") or s["folder"] for s in rec["sources"]],
                       "dest": rec["dest"], "dest_name": where, "enabled": rec["enabled"], "hour": rec["hour"],
                       "keep": rec["keep"], "months": rec["months"], "job": {"id": job["id"], "what": job["what"]} if job else None,
                       "ok_at": state.get("ok"), "error": state.get("error") or "", "error_at": state.get("error_at"),
                       "waiting": state.get("waiting"), "links": state.get("links"), "free": state.get("free"),
                       "hold": state.get("hold") or "", "skipped": state.get("skipped") or 0, "cannot": state.get("cannot") or 0,
                       "verify": state.get("verify"), "versions": state.get("versions") or []})
    return {"copies": copies, "targets": targets, "standby": net_standby_busy(conf), "ready": bool(shutil.which("sync", path=ENV["PATH"]))}


def fbackup_command(conf, args):
    verb = args[1] if len(args) == 2 else ""
    if verb == "list":
        return fbackup_list(conf)
    if verb == "tick":
        return fbackup_tick(conf)
    work = {"add": fbackup_add, "edit": fbackup_edit, "remove": fbackup_delete, "browse": fbackup_browse,
            "run": lambda c, r: fbackup_start(c, r, "fbackup-run"),
            "verify": lambda c, r: fbackup_start(c, r, "fbackup-verify"),
            "restore": lambda c, r: fbackup_start(c, r, "fbackup-restore")}.get(verb)
    if not work:
        raise Refused("Ukendt handling")
    req = read_stdin()
    if not isinstance(req, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return work(conf, req)


def fbackup_recover(conf, job):
    """A copy that was cut off (power cut, stopped): nothing to undo. The unfinished version is carried on next time."""
    job["error"] = {"fbackup-run": "Kopien blev afbrudt. Den fortsætter, hvor den slap, næste gang.",
                    "fbackup-verify": "Efterlæsningen blev afbrudt. Den prøves igen senere.",
                    "fbackup-restore": "Gendannelsen blev afbrudt. Der er ikke skrevet noget halvt over dine filer. Start den igen."
                    }.get(job.get("what"), job.get("error"))
    save_job(job)
    name = job.get("copy")
    if job.get("what") == "fbackup-run" and isinstance(name, str) and FBACKUP_NAME.fullmatch(name):
        fbackup_note(name, error=job["error"], error_at=int(time.time()), slot=None, tries=0)


def fbackup_stop(job):
    if JOB_ID.fullmatch(str(job.get("id") or "")):
        run(["systemctl", "stop", "--no-block", f"kiosk-warden-job-{job['id']}.service"], timeout=10)


def fbackup_before_takeover(conf, run_):
    """Our own copy jobs stop, so the standby has the drives and the memory. Nothing is unmounted or changed."""
    for job in fbackup_jobs():
        fbackup_stop(job)


def fbackup_drive_gone(conf, mountpoint):
    """A drive was pulled out: the copies that read from it or write to it let go of it."""
    for job in fbackup_jobs():
        rec = fbackup_record(job.get("copy"))
        if rec and mountpoint in (rec["mount"], *(s.get("mount") for s in rec["sources"])):
            fbackup_stop(job)


HANDLERS["copies"] = fbackup_command
WORK["fbackup-run"] = work_fbackup_run
WORK["fbackup-verify"] = work_fbackup_verify
WORK["fbackup-restore"] = work_fbackup_restore
RECOVER["fbackup-run"] = fbackup_recover
RECOVER["fbackup-verify"] = fbackup_recover
RECOVER["fbackup-restore"] = fbackup_recover
BEFORE_TAKEOVER.append(fbackup_before_takeover)
DRIVE_GONE.append(fbackup_drive_gone)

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
