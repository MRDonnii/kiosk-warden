#!/usr/bin/python3 -I
"""Kiosk Warden "Server", root part. helper-version: 7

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

Commands (one JSON line back, {"ok": true, ...} or {"ok": false, "error": "..."}; "<" = JSON on stdin):
  list | stats | hardware | catalog | recover [--boot] (--boot: only the boot unit)
  log docker|service|job NAME
  docker start|stop|restart NAME          service start|stop|restart UNIT          standby overtag|tilbage
  docker autostart|manual NAME (containers that were not made here: start with the machine, or only by hand)
  app install <  | app edit ID <  | app get|start|stop|restart|update|backup|backups|remove ID  | app restore ID FILE
  apps standby start [--uanset]|stop   | data delete|restore NAME [ID]   | images clean   | job JOBID (run by systemd-run)
  update X.Y.Z (installs the helper, catalog and setup of that release when its helper is newer)
"""
import errno
import fcntl
import fnmatch
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import urllib.request

HELPER_VERSION = 7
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
    return {"raw": raw,
            "locked": {n.lower() for n in ALWAYS_LOCKED} | {n.lower() for n in strings("locked_containers")},
            "keep": list(ALWAYS_KEEP) + strings("keep_images"),
            "min_free_gb": float(min_free) if isinstance(min_free, (int, float)) and not isinstance(min_free, bool) and min_free >= 0 else 5.0,
            "allow_custom": raw.get("allow_custom", True) is not False,
            "custom_host_network": raw.get("custom_host_network") is True,
            "host_paths": host_paths,
            "main_down_file": down if isinstance(down, str) and down.startswith("/") else ""}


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
    private_dir(os.path.dirname(APPS))
    private_dir(APPS)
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
            "started": str(state.get("StartedAt", "")), "restarts": raw.get("RestartCount", 0), "ports": sorted(ports),
            "web_port": min(web)[1] if web else None, "web_https": bool(web) and min(web)[0] == 1, "exit_code": state.get("ExitCode"),
            "autostart": (host.get("RestartPolicy") or {}).get("Name") in ("always", "unless-stopped"),
            "folders": [{"host": str(m.get("Source") or m.get("Name") or ""), "path": str(m.get("Destination", "")), "ro": m.get("RW") is False}
                        for m in raw.get("Mounts") or [] if isinstance(m, dict)]}


def containers():
    """All containers, or None when docker is not installed. Raises Refused when docker does not answer."""
    code, out = docker("ps", "-aq", "--no-trunc", merge=False)
    if code == 127:
        return None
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
    return [_container(r) for r in rows if isinstance(r, dict)]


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
    for job in all_jobs():
        if job.get("app") != app or job.get("state") not in ("queued", "running"):
            continue
        if job["state"] == "running" or time.time() - job.get("t", 0) > QUEUE_TIMEOUT:
            if not held:
                with Lock(app, 0) as lock:
                    if lock.got:
                        settle_app(conf, app, True)
                return
            job.update(state="failed", finished=now(),
                       error="Jobbet blev afbrudt (fx af en genstart). Det, der var gjort, er rullet tilbage." if job["state"] == "running"
                       else "Jobbet startede ikke")
            save_job(job)
            try:
                recover_app(conf, job)
            except Refused as exc:
                job["error"] += f" Oprydning: {exc}"
                save_job(job)


def settle_all(conf):
    for app in {j.get("app") for j in all_jobs() if j.get("state") in ("queued", "running")}:
        if isinstance(app, str) and APP_ID.fullmatch(app):
            settle_app(conf, app, False)


def recover_app(conf, job):
    """Undoes what a job that died halfway left behind (power cut, kill). Never touches containers that are not the app's."""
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
    if not first.get("app") or not APP_ID.fullmatch(first["app"]):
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
    if was:
        job.step("Stopper den gamle version")
        docker_ok("stop", current["id"], timeout=180, log=job.log)
    job.save(phase="swap")
    docker_ok("rename", current["id"], app + OLD, log=job.log)
    try:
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
    if not read_spec(app):
        raise Refused("Appen findes ikke")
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


def restore_filter(app):
    def keep(member, dest):
        if member.name != app and not member.name.startswith(app + "/"):
            return None
        try:
            clean = tarfile.data_filter(member, dest)
        except tarfile.FilterError:
            return None
        if not clean:
            return None
        # data_filter leaves folder modes out, so they would stay 0700 and an app that is not root could not read them
        mode = member.mode & 0o755 if member.isdir() else clean.mode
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
            tar.extractall(os.path.join(DATA, work), filter=restore_filter(app), numeric_owner=True)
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
        require_main_down(conf)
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
    """Standby apps and standby services in one `order` (services first on a tie); stop runs in reverse."""
    if verb == "start" and not force:
        require_main_down(conf)
    rows = sorted([((s.get("order", 100), 1, s["id"]), s["id"], False) for s in all_specs() if s.get("mode") == "standby"] +
                  [((u["order"], 0, u["unit"]), u["unit"], True) for u in standby_units(conf["raw"])])
    done, failed = [], []
    for _, name, unit in reversed(rows) if verb == "stop" else rows:
        try:
            if unit:
                systemctl(verb, name)
            else:
                app_simple(conf, verb, name, checked=True)
            done.append(name)
        except Refused as exc:
            failed.append({"id": name, "error": str(exc)})
    return {"done": done, "failed": failed}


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


def systemctl(verb, unit):
    code, out = run(["systemctl", verb, unit], timeout=100)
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
        if verb != "stop":
            require_main_down(conf)
    elif verb == "stop" and not rule[unit]:
        raise Refused("Tjenesten må ikke stoppes herfra")
    if unit == "docker.service" and verb != "start":
        check_docker_idle(conf)
    systemctl(verb, unit)
    return {}


def unit_show(unit):
    _, out = run(["systemctl", "show", unit, "--property=LoadState,ActiveState,SubState,UnitFileState"])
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


def main_down(conf):
    """True/False from main_down_file; None when it is not set, missing, unreadable or older than MAIN_DOWN_MAX_AGE."""
    if not conf["main_down_file"]:
        return None
    try:
        fd = os.open(conf["main_down_file"], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as fh:
        info = os.fstat(fh.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, ROOT_UID) or info.st_mode & 0o022 or \
                abs(time.time() - info.st_mtime) > MAIN_DOWN_MAX_AGE:
            return None
        try:
            data = json.loads(fh.read(65536))
        except (OSError, ValueError):
            return None
    down = data.get("down") if isinstance(data, dict) else None
    return down if isinstance(down, bool) else None


def require_main_down(conf):
    """A standby start needs a fresh, clear "down": true when root has set main_down_file."""
    if not conf["main_down_file"]:
        return
    down = main_down(conf)
    if down is False:
        raise Refused("Hovedserveren kører, så reserven må ikke startes")
    if down is not True:
        raise Refused("Det er ikke sikkert, at hovedserveren er nede (ingen ny besked), så reserven må ikke startes")


def log(conf, kind, name):
    if kind == "docker" and CONTAINER.fullmatch(name) and not is_locked(conf, name) and \
            any(c["name"] == name for c in need_containers()):
        out = run(["docker", "logs", "--tail", str(LOG_LINES), name])[1]
    elif kind == "service" and (name in {u for u, _, _ in configured(conf["raw"], "services")} or
                                name in {u["unit"] for u in standby_units(conf["raw"])}):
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
    items = containers()
    docker_info = {"installed": items is not None, "ok": items is not None, "items": []}
    if items is not None:
        settle_all(conf)
        items = containers() or []
        docker_info["items"] = sorted(({**{k: c[k] for k in ("name", "image", "state", "running", "started", "exit_code", "autostart", "web_port", "web_https",
                                                             "folders")},
                                        "ports": sorted({p for p, _ in c["ports"]}), "app": c["app"],
                                        "locked": is_locked(conf, c["name"])} for c in items), key=lambda i: i["name"].lower())
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    apps = []
    for spec in sorted(all_specs(), key=lambda s: (s.get("order", 100), s["id"])):
        row = hide_secrets(spec)
        match = [c for c in items or [] if c["name"] == spec["id"]]
        c = match[0] if match and match[0]["app"] == spec["id"] else None
        row.update(state=c["state"] if c else "missing", status=c["state"] if c else "", running=bool(c and c["running"]), image_id=c["image_id"] if c else "",
                   started=c["started"] if c else "", conflict=bool(match and not c),
                   job=next((j["id"] for j in jobs if j.get("app") == spec["id"] and j.get("state") in ("queued", "running")), None))
        apps.append(row)
    disk = shutil.disk_usage(DATA if os.path.isdir(DATA) else "/")
    return {"version": HELPER_VERSION, "docker": docker_info, "apps": apps, "services": services(conf), "standby": standby(),
            "user_services": [{"unit": u, "name": n, "stop": s} for u, n, s in configured(conf["raw"], "user_services")],
            "standby_services": standby_services(conf),
            "main_down": main_down(conf), "jobs": [{k: j.get(k) for k in ("id", "app", "what", "state", "step", "started", "finished", "error")}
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
        return recover_all(conf, boot=True)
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
    raise Refused("Ukendt handling")


def main():
    if os.geteuid() != 0:
        print("must run as root", file=sys.stderr)
        return 1
    os.umask(0o077)
    try:
        print(json.dumps({"ok": True, **answer(sys.argv[1:])}, ensure_ascii=False))
        return 0
    except Refused as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 3
    except OSError as exc:
        print(json.dumps({"ok": False, "error": f"Fejl på maskinen: {exc.strerror or exc}"}, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    sys.exit(main())
