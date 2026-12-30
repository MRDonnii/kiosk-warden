"""All servers in one place: which machines answer on the home network. Strictly reading.

The list lives in ~/kiosk/servers.json, the last day in ~/kiosk/servers-history.json. Nothing is watched until the user
turns it on. Only private addresses are ever contacted: a name is looked up once, every answer must be private, and the
connection goes to that very address. Redirects are not followed, and nothing that was fetched is ever shown.
"""
import concurrent.futures
import copy
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import ssl
import subprocess
import threading
import time
import urllib.parse

import machine


DIR = None  # ~/kiosk unless the web server says otherwise
PING = ["ping"]
MAX_MACHINES, MAX_CHECKS = 20, 8
INTERVAL, MAX_WAIT = 60, 300      # seconds between looks; a silent machine is asked less and less often
STALE = 900                        # an older answer says nothing about now
SLOT, SLOTS = 1800, 48             # the 24 hour strip
CONNECT, DEADLINE = 3.0, 6.0
MAX_METRICS, MAX_PEER = 4 * 1024 * 1024, 4096
NETWORKS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"))
HOST = re.compile(r"(?=.{1,253}\Z)[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)*\.?")
PATH = re.compile(r"/[A-Za-z0-9._~!$&'()*+,;=:@%/?-]{0,200}")
KEY = re.compile(r"[A-Za-z0-9_-]{16,64}")
MID = re.compile(r"m[0-9a-f]{8}")
WORSE = {"u": 1, "t": 2, "d": 3}
LETTER = {"up": "u", "trouble": "t", "down": "d"}

BAD_NAME = "Skriv et navn på højst 40 tegn."
BAD_HOST = "Adressen er ikke gyldig. Skriv fx 192.168.1.20 eller nas.local."
NOT_HOME = "Kun adresser på hjemmenetværket kan bruges, fx 192.168.x.x eller 10.x.x.x."
BAD_PORT = "Porten skal være et tal fra 1 til 65535."
BAD_PATH = "Stien skal begynde med / og må ikke have mellemrum."
BAD_PAGE = "Linket til maskinens egen side skal begynde med http:// eller https://."
BAD_CHECKS = "Vælg mindst én ting, der skal holdes øje med, og højst 8."
BAD_KEY = "Indsæt nøglen fra den anden Kiosk Warden."
TOO_MANY = "Der kan højst være 20 maskiner på listen."
UNKNOWN_MACHINE = "Maskinen findes ikke på listen."
BROKEN_FILE = "Listen over maskiner kan ikke læses, så der gemmes ikke noget. Flyt filen servers.json væk, og begynd forfra."
NO_WRITE = "Listen kunne ikke gemmes. Se, om disken er fuld."


class Bad(Exception):
    """A request that is turned down, with the sentence to show."""


# ---------- addresses ----------
def private(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip.version == net.version and ip in net for net in NETWORKS)


def is_ip(text):
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def good_host(value):
    """The address as it is stored, or Bad."""
    if not isinstance(value, str):
        raise Bad(BAD_HOST)
    value = value.strip()
    if is_ip(value):
        if not private(value):
            raise Bad(NOT_HOME)
        return value
    if not HOST.fullmatch(value) or re.fullmatch(r"[0-9]+|0[xX][0-9a-fA-F]+", value.rstrip(".").rsplit(".", 1)[-1]):
        raise Bad(BAD_HOST)
    return value


def resolve(host, lookup=socket.getaddrinfo):
    """(address, None) to connect to, or (None, why). One lookup; a name with any public address is not used."""
    if is_ip(host):
        return (host, None) if private(host) else (None, "public")
    try:
        found = [row[4][0] for row in lookup(host, None, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError):
        return None, "noname"
    if not found:
        return None, "noname"
    if not all(private(address) for address in found):
        return None, "public"
    return sorted(found, key=lambda a: ":" in a)[0], None


# ---------- looking ----------
def result(state, why=None, ms=None):
    return {"state": state, "why": why, "ms": None if ms is None else max(0, round(ms, 1))}


def probe_ping(address):
    try:
        done = subprocess.run([*PING, "-n", "-c", "1", "-W", "2", address], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=5, check=False)
    except subprocess.TimeoutExpired:
        return result("down")
    except OSError:
        return result("unknown", "noping")
    if done.returncode == 0:
        found = re.search(rb"time[=<]([0-9.]+) ?ms", done.stdout)
        try:
            return result("up", ms=float(found[1]) if found else None)
        except ValueError:
            return result("up")
    return result("down") if done.returncode == 1 else result("unknown", "noping")


def probe_port(address, port):
    start = time.monotonic()
    try:
        with socket.create_connection((address, port), CONNECT):
            return result("up", ms=(time.monotonic() - start) * 1000)
    except ConnectionRefusedError:
        return result("down", "refused")
    except OSError:
        return result("down")


def _send(address, port, host, path, https, headers=()):
    """A connected socket with the request sent. The Host header is the name; the connection goes to `address`."""
    sock = socket.create_connection((address, port), CONNECT)
    try:
        sock.settimeout(CONNECT)
        if https:  # home machines sign their own certificates, and nothing secret is sent here
            context = ssl.create_default_context()
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
            sock = context.wrap_socket(sock, server_hostname=None if is_ip(host) else host)
        name = f"[{host}]" if ":" in host else host
        lines = [f"GET {path} HTTP/1.0", f"Host: {name}:{port}", "User-Agent: KioskWarden", "Connection: close", *headers]
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))
    except BaseException:
        sock.close()
        raise
    return sock


def _read(sock, limit, until=None):
    """At most `limit` bytes before the deadline; None when it is too much or too slow."""
    data, end = bytearray(), time.monotonic() + DEADLINE
    while until is None or until not in data:
        left = end - time.monotonic()
        if left <= 0:
            return None
        sock.settimeout(min(left, CONNECT))
        piece = sock.recv(16384)
        if not piece:
            break
        data += piece
        if len(data) > limit:
            return None
    return bytes(data)


def probe_web(address, port, host, path="/", https=False):
    start = time.monotonic()
    try:
        sock = _send(address, port, host, path, https)
    except ConnectionRefusedError:
        return result("down", "refused")
    except ssl.SSLError:
        return result("trouble", "noweb")
    except (OSError, UnicodeError, ValueError):
        return result("down")
    with sock:
        try:
            head = _read(sock, 65536, b"\r\n")
        except OSError:
            head = None
    ms = (time.monotonic() - start) * 1000
    status = re.match(rb"HTTP/\d(?:\.\d)? (\d{3})", head or b"")
    if not status:
        return result("trouble", "noweb", ms)
    return result("trouble", "weberror", ms) if int(status[1]) >= 500 else result("up", ms=ms)


def fetch(address, port, host, path, limit, headers=()):
    """The body of a 200 answer, or None. Redirects are just another answer that is not 200."""
    try:
        with _send(address, port, host, path, False, headers) as sock:
            data = _read(sock, limit)
    except (OSError, UnicodeError, ValueError):
        return None
    if not data or not re.match(rb"HTTP/\d(?:\.\d)? 200 ", data) or b"\r\n\r\n" not in data:
        return None
    return data.split(b"\r\n\r\n", 1)[1]


# ---------- readings ----------
def _number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        return None
    return round(float(value), 1)


def readings(cpu=None, ram=None, disk=None, temp=None):
    return {"cpu": _number(cpu, 0, 100), "ram": _number(ram, 0, 100), "disk": _number(disk, 0, 100), "temp": _number(temp, -40, 150)}


METRIC = re.compile(r'(node_(?:cpu_seconds_total|memory_MemTotal_bytes|memory_MemAvailable_bytes|filesystem_size_bytes|'
                    r'filesystem_avail_bytes|hwmon_temp_celsius|thermal_zone_temp))(\{(?:[^"}]|"(?:[^"\\]|\\.)*")*\})? +(\S+)')
LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def parse_metrics(text, before=None):
    """(readings, cpu counters to compare with next time) from node_exporter's /metrics."""
    total = idle = 0.0
    memory, size, free, kinds, temps, zones = {}, {}, {}, {}, [], []
    for line in text.splitlines():
        found = METRIC.match(line)
        if not found:
            continue
        name, labels = found[1], dict(LABEL.findall(found[2] or ""))
        try:
            value = float(found[3])
        except ValueError:
            continue
        if not math.isfinite(value):
            continue
        if name == "node_cpu_seconds_total":
            total += value
            idle += value if labels.get("mode") in ("idle", "iowait") else 0
        elif name.startswith("node_memory_"):
            memory[name] = value
        elif name.startswith("node_filesystem_"):
            mount = labels.get("mountpoint", "")
            kinds[mount] = labels.get("fstype", "")
            (size if "size" in name else free)[mount] = value
        elif -40 <= value <= 150:
            (temps if name == "node_hwmon_temp_celsius" else zones).append(value)
    cpu = ram = disk = None
    if before and total > before[0]:
        cpu = 100 * (1 - (idle - before[1]) / (total - before[0]))
    have, avail = memory.get("node_memory_MemTotal_bytes"), memory.get("node_memory_MemAvailable_bytes")
    if have and have > 0 and avail is not None:
        ram = 100 * (1 - avail / have)
    real = [m for m in size if m in free and size[m] > 0
            and kinds.get(m) not in ("tmpfs", "rootfs", "ramfs", "overlay", "squashfs", "devtmpfs", "iso9660")]
    if real:
        mount = "/" if "/" in real else max(real, key=lambda m: size[m])
        disk = 100 * (1 - free[mount] / size[mount])
    warm = temps or zones
    return readings(cpu, ram, disk, max(warm) if warm else None), (total, idle) if total else None


def local_readings(before=None):
    """This machine, straight from the kernel: (readings, cpu counters)."""
    cpu = ram = disk = temp = counters = None
    try:
        with open("/proc/stat", encoding="ascii") as fh:
            values = [float(v) for v in fh.readline().split()[1:9]]
        counters = (sum(values), values[3] + values[4])
        if before and counters[0] > before[0]:
            cpu = 100 * (1 - (counters[1] - before[1]) / (counters[0] - before[0]))
    except (OSError, ValueError, IndexError):
        pass
    try:
        with open("/proc/meminfo", encoding="ascii") as fh:
            memory = {line.split(":")[0]: float(line.split()[1]) for line in fh}
        ram = 100 * (1 - memory["MemAvailable"] / memory["MemTotal"])
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError):
        pass
    try:
        space = os.statvfs("/")
        used = space.f_blocks - space.f_bfree
        disk = 100 * used / (used + space.f_bavail)
    except (OSError, ZeroDivisionError):
        pass
    found = []
    for zone in range(16):
        try:
            with open(f"/sys/class/thermal/thermal_zone{zone}/temp", encoding="ascii") as fh:
                found.append(int(fh.read()) / 1000)
        except (OSError, ValueError):
            pass
    temp = max(found) if found else None
    return readings(cpu, ram, disk, temp), counters


# ---------- files ----------
def _load_json(path, limit=1024 * 1024):
    """(data, ok). A missing file is ok and empty; a damaged one is not."""
    try:
        with open(path, "rb") as fh:
            data = json.loads(fh.read(limit + 1)[:limit])
    except FileNotFoundError:
        return {}, True
    except (OSError, ValueError, RecursionError):
        return {}, False
    return (data, True) if isinstance(data, dict) else ({}, False)


def _save_json(path, data, keep=False):
    """keep: written all the way to the disk first, for what cannot be made again after a power cut."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, separators=(",", ":"))
            if keep:
                fh.flush()
                os.fsync(fh.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


# ---------- what the user asks for ----------
def _port(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,5}", value):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 65536:
        raise Bad(BAD_PORT)
    return value


def _label(value, limit):
    if not isinstance(value, str) or len(value.strip()) > limit or not value.isprintable():
        raise Bad(BAD_NAME)
    return value.strip()


def good_page(value):
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        return ""
    try:
        parts = urllib.parse.urlsplit(value)
        port_ok = parts.port is None or parts.port > 0
    except ValueError:
        raise Bad(BAD_PAGE) from None
    if len(value) > 200 or not value.isprintable() or " " in value or "\\" in value or parts.scheme not in ("http", "https") \
            or "@" in parts.netloc or not parts.hostname or not port_ok:
        raise Bad(BAD_PAGE)
    good_host(parts.hostname)
    return value


def good_machine(req, old=None):
    """A row for servers.json from what the browser sent, or Bad."""
    name = _label(req.get("name"), 40)
    if not name:
        raise Bad(BAD_NAME)
    host = good_host(req.get("host"))
    rows = req.get("checks")
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_CHECKS:
        raise Bad(BAD_CHECKS)
    checks, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") not in ("ping", "port", "web"):
            raise Bad(BAD_CHECKS)
        kind, check = row["kind"], {"kind": row["kind"], "label": _label(row.get("label") or "", 30)}
        if kind != "ping":
            check["port"] = _port(row.get("port"))
        if kind == "web":
            path = row.get("path") or "/"
            if not isinstance(path, str) or not PATH.fullmatch(path):
                raise Bad(BAD_PATH)
            check.update(path=path, https=row.get("https") is True)
        mark = (kind, check.get("port"), check.get("path"), check.get("https"))
        if mark not in seen:
            seen.add(mark)
            checks.append(check)
    asked = req.get("stats") if isinstance(req.get("stats"), dict) else {}
    kind = asked.get("kind") or "none"
    stats = {"kind": kind}
    if kind not in ("none", "node", "warden"):
        raise Bad(BAD_CHECKS)
    if kind != "none":
        stats["port"] = _port(asked.get("port") or (9100 if kind == "node" else 8080))
    if kind == "warden":
        key = asked.get("key")
        before = (old or {}).get("stats", {})
        if not key and before.get("kind") == "warden" and old["host"] == host and before.get("port") == stats["port"]:
            key = before.get("key")  # a saved key never follows the machine to a new address
        if not isinstance(key, str) or not KEY.fullmatch(key.strip()):
            raise Bad(BAD_KEY)
        stats["key"] = key.strip()
    return {"name": name, "host": host, "page": good_page(req.get("page")), "checks": checks, "stats": stats}


def check_key(mid, check):
    return f"{mid}/{check['kind']}:{check.get('port', '')}:{check.get('path', '')}:{int(bool(check.get('https')))}:{check['host']}"


def standby_machines(path):
    """The main server and the witness, as the standby's own configuration names them. Read only."""
    raw, ok = _load_json(path, 256 * 1024)
    if not ok:
        return []
    address = re.compile(r"([A-Za-z0-9.-]{1,253}):([0-9]{1,5})")

    def split(value):
        found = address.fullmatch(value) if isinstance(value, str) else None
        return (found[1], int(found[2])) if found and 0 < int(found[2]) < 65536 else None

    out, checks, first, seen = [], [], None, set()
    reserve = raw.get("reserve")
    for name, row in reserve.items() if isinstance(reserve, dict) else []:
        found = split(row.get("main_address")) if isinstance(row, dict) else None
        if found and found not in seen and len(checks) < MAX_CHECKS - 1:
            seen.add(found)
            first = first or found[0]
            checks.append({"kind": "port", "label": str(name)[:30], "port": found[1], "host": found[0]})
    if checks:
        out.append({"id": "main", "name": "Hovedserveren", "host": first, "page": "", "stats": {"kind": "none"},
                    "checks": [{"kind": "ping", "label": "", "host": first}, *checks], "auto": "main"})
    witness = raw.get("reserve_witness")
    found = split(witness.get("address")) if isinstance(witness, dict) else None
    if found:
        name = witness.get("name")
        name = name.strip()[:40] if isinstance(name, str) and name.strip() and name.isprintable() else "Dommeren"
        out.append({"id": "witness", "name": name, "host": found[0], "page": "", "stats": {"kind": "none"}, "auto": "witness",
                    "checks": [{"kind": "web", "label": "", "port": found[1], "path": "/", "https": False, "host": found[0]}]})
    return out


def standby_active():
    """True while the standby runs or takes over, False when it does not, None when that cannot be asked."""
    reply = machine.helper(["reserve", "status"], timeout=30)
    if not reply.get("ok"):
        return None
    run = reply.get("run") or {}
    return bool(reply.get("active") or run.get("state") == "running" or any(r.get("running") for r in reply.get("items") or []))


class Store:
    """The list, the last answers and the watcher. One per web process."""

    def __init__(self, directory, clock=time.time, standby=standby_active):
        self.dir, self.clock, self.standby = directory, clock, standby
        self.lock = threading.RLock()
        self.path = os.path.join(directory, "servers.json")
        self.history_path = os.path.join(directory, "servers-history.json")
        kept, _ = _load_json(self.history_path)
        self.records = {k: v for k, v in kept.items() if isinstance(v, dict) and isinstance(v.get("slots"), dict)}
        self.stats, self.counters, self.local = {}, {}, None
        self.busy, self.saved_at, self.asked_at, self._standby = {}, 0, 0, (0, False)
        self.status_path, self.told = os.path.join(directory, "servers-status.json"), (0, None)
        self.pool = self.thread = None
        self.wake = threading.Event()

    # ---- the list ----
    def config(self):
        data, ok = _load_json(self.path)
        rows = []
        for row in data.get("machines") if isinstance(data.get("machines"), list) else []:
            try:  # the file is checked again: it decides where this machine connects
                if MID.fullmatch(str(row.get("id"))):
                    rows.append({"id": row["id"], **good_machine(row, row)})
            except (Bad, AttributeError, KeyError, TypeError):
                ok = False
        return {"watch": data.get("watch") is True, "share": data.get("share") if isinstance(data.get("share"), str) else "",
                "machines": rows[:MAX_MACHINES], "ok": ok}

    def _change(self, edit):
        with self.lock:
            conf = self.config()
            if not conf.pop("ok"):
                raise Bad(BROKEN_FILE)
            answer = edit(conf)
            try:
                _save_json(self.path, conf, keep=True)
            except OSError:
                raise Bad(NO_WRITE) from None
            return answer

    def add(self, req):
        def edit(conf):
            if len(conf["machines"]) >= MAX_MACHINES:
                raise Bad(TOO_MANY)
            mid = "m" + secrets.token_hex(4)
            conf["machines"].append({"id": mid, **good_machine(req)})
            return mid
        mid = self._change(edit)
        self.wake.set()
        return mid

    def edit(self, req):
        def edit(conf):
            for index, row in enumerate(conf["machines"]):
                if row["id"] == req.get("id"):
                    conf["machines"][index] = {"id": row["id"], **good_machine(req, row)}
                    return row["id"]
            raise Bad(UNKNOWN_MACHINE)
        mid = self._change(edit)
        with self.lock:
            self.stats.pop(mid, None)
            self.counters.pop(mid, None)
        self.wake.set()
        return mid

    def remove(self, mid):
        def edit(conf):
            rows = [r for r in conf["machines"] if r["id"] != mid]
            if len(rows) == len(conf["machines"]):
                raise Bad(UNKNOWN_MACHINE)
            conf["machines"] = rows
        self._change(edit)
        with self.lock:
            self.stats.pop(mid, None)
            self.records = {k: v for k, v in self.records.items() if not k.startswith(f"{mid}/")}
        self.save_history(force=True)

    def watch(self, on):
        self._change(lambda conf: conf.update(watch=bool(on)))
        self.tell(force=True)
        if on:
            self.start()
        self.wake.set()

    def share(self, on):
        """Lets another Kiosk Warden read this one's four numbers. The key is shown once; only its hash is kept."""
        key = secrets.token_urlsafe(24) if on else ""
        self._change(lambda conf: conf.update(share=hashlib.sha256(key.encode()).hexdigest() if key else ""))
        return key

    def peer(self, key):
        """The numbers for a caller with the right key, else None."""
        wanted = self.config()["share"]
        if not wanted or not isinstance(key, str) or not KEY.fullmatch(key) \
                or not hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), wanted):
            return None
        return self.own_readings()

    def own_readings(self):
        with self.lock:
            now = self.clock()
            if self.local and now - self.local[0] < 5:
                return self.local[1]
            before = self.local[2] if self.local else None
            if before is None:
                before = local_readings()[1]
                time.sleep(0.1)
            values, counters = local_readings(before)
            self.local = (now, values, counters)
            return values

    def machines(self, conf=None):
        conf = conf or self.config()
        rows = standby_machines(machine.CONFIG)
        for row in conf["machines"]:
            row = copy.deepcopy(row)
            for check in row["checks"]:
                check["host"] = row["host"]
            rows.append(row)
        return rows

    # ---- looking ----
    def standing_by(self):
        """Asked at most once a minute: while the standby runs, an answer from the main address may be its own."""
        at, value = self._standby
        if self.clock() - at >= INTERVAL:
            value = self.standby()
            self._standby = (self.clock(), value)
        return value

    def look(self, row, check):
        if row.get("auto") == "main":
            standing = self.standing_by()
            if standing is not False:  # not knowing is not "no": the answer could be the standby's own
                return result("unknown", "standby" if standing else "standby_unknown")
        address, why = resolve(check["host"])
        if address is None:
            return result("unknown", why)
        if check["kind"] == "ping":
            return probe_ping(address)
        if check["kind"] == "port":
            return probe_port(address, check["port"])
        return probe_web(address, check["port"], check["host"], check["path"], check["https"])

    def read_stats(self, row):
        mid, stats = row["id"], row["stats"]
        address, _ = resolve(row["host"])
        values = counters = None
        if address and stats["kind"] == "node":
            body = fetch(address, stats["port"], row["host"], "/metrics", MAX_METRICS)
            if body is not None:
                values, counters = parse_metrics(body.decode("utf-8", "replace"), self.counters.get(mid))
        elif address and stats["kind"] == "warden":
            body = fetch(address, stats["port"], row["host"], "/api/servers/peer", MAX_PEER, (f"X-Warden-Peer: {stats['key']}",))
            try:
                reply = json.loads(body) if body else None
                if isinstance(reply, dict) and reply.get("ok") is True:
                    values = readings(*(reply.get(k) for k in ("cpu", "ram", "disk", "temp")))
            except (ValueError, RecursionError):
                pass
        if values is not None and not any(v is not None for v in values.values()) and counters is None:
            values = None  # an answer without a single number we know
        with self.lock:
            previous = self.stats.get(mid, {})
            fails = 0 if values is not None else previous.get("fails", 0) + 1
            self.stats[mid] = {"at": self.clock(), "values": values, "fails": fails}
            if counters:
                self.counters[mid] = counters

    def record(self, key, answer):
        now, slot = self.clock(), str(int(self.clock() // SLOT))
        with self.lock:
            old = self.records.get(key, {"slots": {}})
            fresh = isinstance(old.get("last"), (int, float)) and now - old["last"] <= STALE
            state, why = answer["state"], answer["why"]
            fails = old.get("fails", 0) + 1 if state == "down" else 0
            if state == "down" and fails == 1 and fresh and old.get("state") in ("up", "trouble"):
                state, why = old["state"], old.get("why")  # one lost answer is not yet a machine that is gone
            letter = LETTER.get(state)
            if answer["state"] == "down":
                letter = "d" if state == "down" else "t"
            slots = {k: v for k, v in old["slots"].items() if k.isdigit() and int(k) > int(slot) - SLOTS}
            if letter and WORSE[letter] > WORSE.get(slots.get(slot), 0):
                slots[slot] = letter
            since = old.get("since") if fresh and old.get("state") == state else now
            self.records[key] = {"state": state, "why": why, "since": since, "last": now, "ms": answer["ms"],
                                 "fails": fails, "slots": slots}

    def wait_for(self, fails):
        return INTERVAL if fails < 1 else min(MAX_WAIT, INTERVAL * 2 ** min(fails - 1, 4))

    def due(self, everything=False):
        """[(name in busy, function)] that should run now."""
        now, work, keys = self.clock(), [], set()
        for row in self.machines():
            for check in row["checks"]:
                key = check_key(row["id"], check)
                keys.add(key)
                old = self.records.get(key)
                if everything or not old or now - old.get("last", 0) >= self.wait_for(old.get("fails", 0)) - 1:
                    work.append((key, lambda row=row, check=check, key=key: self.record(key, self.look(row, check))))
            if row["stats"]["kind"] != "none":
                old = self.stats.get(row["id"])
                if everything or not old or now - old["at"] >= self.wait_for(old["fails"]) - 1:
                    work.append((f"{row['id']}/stats", lambda row=row: self.read_stats(row)))
        with self.lock:
            self.records = {k: v for k, v in self.records.items() if k in keys}
        return work

    def submit(self, work):
        with self.lock:
            if self.pool is None:
                self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="servers")
            self.busy = {k: f for k, f in self.busy.items() if not f.done()}
            for name, function in work:
                if name not in self.busy:
                    self.busy[name] = self.pool.submit(function)
            return list(self.busy.values())

    def check_now(self, wait=15):
        """The button: look at everything once, whether watching is on or not."""
        with self.lock:
            if self.clock() - self.asked_at < 3:
                return
            self.asked_at = self.clock()
            self._standby = (0, False)
        concurrent.futures.wait(self.submit(self.due(everything=True)), timeout=wait)
        self.save_history(force=True)

    def save_history(self, force=False):
        with self.lock:
            if not force and self.clock() - self.saved_at < 300:
                return
            self.saved_at = self.clock()
            try:
                _save_json(self.history_path, self.records)
            except OSError:
                pass  # the strip is only lost at the next restart

    def start(self):
        """Starts the watcher when watching is on. It ends by itself when watching is turned off."""
        with self.lock:
            if not self.config()["watch"] or (self.thread and self.thread.is_alive()):
                return
            self.thread = threading.Thread(target=self._run, name="servers-watch", daemon=True)
            self.thread.start()

    def _run(self):
        while True:
            try:
                with self.lock:
                    if not self.config()["watch"]:
                        self.thread = None
                        return
                self.submit(self.due())
                self.save_history()
                self.tell()
            except Exception as error:  # noqa: BLE001 - one bad round must not end the watching
                print(f"servers: {type(error).__name__}: {error}")
            self.wake.wait(10)
            self.wake.clear()

    # ---- showing ----
    def _strip(self, record):
        now = int(self.clock() // SLOT)
        return [record.get("slots", {}).get(str(slot), "") for slot in range(now - SLOTS + 1, now + 1)]

    def view_check(self, row, check):
        record = self.records.get(check_key(row["id"], check), {})
        out = {"kind": check["kind"], "label": check["label"], "port": check.get("port"), "path": check.get("path"),
               "https": bool(check.get("https")), "state": record.get("state", "unknown"), "why": record.get("why"),
               "since": record.get("since"), "checked": record.get("last"), "ms": record.get("ms"), "strip": self._strip(record)}
        if not record:
            out["why"] = "never"
        elif self.clock() - record["last"] > STALE:
            out.update(state="unknown", why="stale", since=None, ms=None)
        return out

    @staticmethod
    def judge(checks):
        states = [c["state"] for c in checks]
        answering = any(s in ("up", "trouble") for s in states)
        if "down" in states:
            return "trouble" if answering else "down" if "unknown" not in states else "unknown"
        if "unknown" in states:
            return "unknown"
        return "trouble" if "trouble" in states else "up"

    @staticmethod
    def merge_strips(strips):
        out = []
        for column in zip(*strips):
            seen = {c for c in column if c}
            out.append("" if not seen else "t" if "d" in seen and len(seen) > 1 else max(seen, key=WORSE.get))
        return out

    def view(self):
        conf = self.config()
        rows = []
        for row in self.machines(conf):
            checks = [self.view_check(row, c) for c in row["checks"]]
            state = self.judge(checks)
            known = [c for c in checks if c["state"] != "unknown"]
            answering = [c for c in checks if c["state"] in ("up", "trouble")]
            times = [c["ms"] for c in answering if c["ms"] is not None]
            stats = self.stats.get(row["id"])
            values = stats["values"] if stats and self.clock() - stats["at"] <= STALE else None
            rows.append({"id": row["id"], "name": row["name"], "host": row["host"], "page": row["page"],
                         "auto": row.get("auto"), "state": state, "answering": bool(answering), "checks": checks,
                         # the machine has been like this since the latest of its checks changed
                         "since": max(c["since"] for c in checks) if state != "unknown" and all(c["since"] for c in checks) else None,
                         "ms": times[0] if times else None,
                         "checked": max((c["checked"] for c in known), default=None),
                         "strip": self.merge_strips([c["strip"] for c in checks]),
                         "stats": {"kind": row["stats"]["kind"], "port": row["stats"].get("port"),
                                   "has_key": bool(row["stats"].get("key")), "values": values,
                                   "tried": bool(stats)}})
        return {"watching": conf["watch"], "sharing": bool(conf["share"]), "broken": not conf["ok"], "machines": rows}

    def status(self):
        """The user's own machines and how each is, while they are watched: for messages, the list of events and the home
        screen. The main server and the witness are told about by the standby's own part."""
        view = self.view()
        return {"watching": view["watching"], "at": int(self.clock()),
                "machines": [{"id": r["id"], "name": r["name"], "state": r["state"], "since": int(r["since"]) if r["since"] else None}
                             for r in view["machines"] if not r["auto"]] if view["watching"] else []}

    def tell(self, force=False):
        """Leaves the same in a small file for the phone messages (root reads it): when something changed, else seldom."""
        try:
            now = self.status()
            at, before = self.told
            if force or now["machines"] != before or self.clock() - at >= 300:
                _save_json(self.status_path, now)
                self.told = (self.clock(), now["machines"])
        except OSError:
            pass  # a full disk: the messages say that nobody has looked

    def summary(self):
        """For a status line elsewhere: counts, and the names of those that do not answer."""
        view = self.view()
        rows = view["machines"]
        return {"watching": view["watching"], "total": len(rows), "up": sum(r["state"] == "up" for r in rows),
                "trouble": sum(r["state"] == "trouble" for r in rows), "down": sum(r["state"] == "down" for r in rows),
                "unknown": sum(r["state"] == "unknown" for r in rows),
                "names_down": [r["name"] for r in rows if r["state"] == "down"]}


_store = None
_store_lock = threading.Lock()


def store():
    global _store
    directory = DIR or os.path.expanduser("~/kiosk")
    with _store_lock:
        if _store is None or _store.dir != directory:
            _store = Store(directory)
        return _store
