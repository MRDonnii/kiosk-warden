"""Keys for programs and AI: where they are kept, how one is checked, how often it may ask, and what it did.

A key is random (256 bit) and shown once. Only its sha256 is kept, in a file that only the web user may read.
A file that cannot be read lets nobody in; it is only replaced when the owner removes all keys.
"""
import collections
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time


KEYS_FILE = "api-keys.json"
AUDIT_FILE = "api-keys-audit.json"
KEY = re.compile(r"kw_[A-Za-z0-9_-]{43}")
IDENT = re.compile(r"[0-9a-f]{8}")
LEVELS = ("read", "run", "manage")  # each may do what the ones before it may
DAYS = (0, 1, 7, 30, 90, 365)  # 0: never expires
MAX_KEYS = 20
NAME_LENGTH = 40
AUDIT_ROWS = 200
MERGE_SECONDS = 600  # the same thing again within this time is counted, not listed again
LAZY_SECONDS = 30  # how often reading and refused tries are written down
USED_SECONDS = 60  # how often "last used" is written down

CALLS = (120, 60)  # requests a key may make, per seconds
ACTIONS = (10, 60)  # of them, things that change something
FAILURES = (20, 300)  # wrong keys from one address before the address has to wait
MAX_ADDRESSES = 500


class KeysError(ValueError):
    """code is "name", "level", "days", "many", "taken" or "file"."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def allows(level, needed):
    return level in LEVELS and needed in LEVELS and LEVELS.index(level) >= LEVELS.index(needed)


def digest(key):
    return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()


def clean_name(value):
    name = " ".join(str(value or "").split())
    if not name or len(name) > NAME_LENGTH or not name.isprintable():
        raise KeysError("name")
    return name


def _write(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix="." + os.path.basename(path) + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:  # mkstemp makes it 0600
            json.dump(data, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _rows(path, limit):
    """The file's list, [] when there is no file, None when it cannot be used."""
    try:
        with open(path, "rb") as fh:
            body = fh.read(limit + 1)
    except FileNotFoundError:
        return []
    except OSError:
        return None
    try:
        data = json.loads(body) if len(body) <= limit else None
    except ValueError:
        return None
    return data if isinstance(data, list) and all(isinstance(row, dict) for row in data) else None


def _good_key(row):
    return (isinstance(row.get("id"), str) and isinstance(row.get("name"), str) and row.get("level") in LEVELS
            and isinstance(row.get("hash"), str) and len(row["hash"]) == 64 and row["hash"].isascii()
            and isinstance(row.get("expires"), (int, type(None))))


class Store:
    def __init__(self, folder, clock=time.time):
        self.folder, self.clock = folder, clock
        self.lock = threading.RLock()
        rows = _rows(os.path.join(folder, KEYS_FILE), 200_000)
        self.broken = rows is None or not all(_good_key(row) for row in rows)
        self.keys = [] if self.broken else rows
        self.rows = _rows(os.path.join(folder, AUDIT_FILE), 500_000) or []
        self.used_saved = self.audit_saved = 0

    def _save_keys(self):
        os.makedirs(self.folder, exist_ok=True)
        _write(os.path.join(self.folder, KEYS_FILE), self.keys)

    def public(self):
        """The keys without anything a key can be made from."""
        now = self.clock()
        with self.lock:
            return [{**{k: row.get(k) for k in ("id", "name", "level", "created", "expires", "used_at", "used_from", "tail")},
                     "expired": bool(row.get("expires")) and row["expires"] <= now} for row in self.keys]

    def create(self, name, level, days):
        """(row, key). The key is not kept anywhere; this is the only time it exists here."""
        name = clean_name(name)
        if level not in LEVELS:
            raise KeysError("level")
        if days not in DAYS:
            raise KeysError("days")
        with self.lock:
            if self.broken:
                raise KeysError("file")
            if len(self.keys) >= MAX_KEYS:
                raise KeysError("many")
            if any(row["name"].lower() == name.lower() for row in self.keys):
                raise KeysError("taken")
            key = "kw_" + secrets.token_urlsafe(32)
            ident = secrets.token_hex(4)
            while any(row["id"] == ident for row in self.keys):
                ident = secrets.token_hex(4)
            now = int(self.clock())
            row = {"id": ident, "name": name, "level": level, "created": now, "expires": now + days * 86400 if days else None,
                   "used_at": None, "used_from": None, "tail": key[-4:], "hash": digest(key)}
            self.keys.append(row)
            try:
                self._save_keys()
            except OSError:
                self.keys.remove(row)
                raise
            return dict(row), key

    def revoke(self, ident):
        """The key's name, or None. It stops working at once, also when the file cannot be written (which raises)."""
        with self.lock:
            row = next((row for row in self.keys if row["id"] == ident), None)
            if row is None:
                return None
            self.keys.remove(row)
            self._save_keys()
            return row["name"]

    def revoke_all(self):
        with self.lock:
            count, self.keys, self.broken = len(self.keys), [], False
            self._save_keys()
            return count

    def check(self, key, address):
        """The key's row when it is good now, else None. Every stored hash is compared, each in constant time."""
        if not isinstance(key, str) or not KEY.fullmatch(key):
            return None
        wanted, found = digest(key).encode(), None
        with self.lock:
            for row in self.keys:
                if hmac.compare_digest(row["hash"].encode(), wanted):
                    found = row
            now = int(self.clock())
            if found is None or found.get("expires") and found["expires"] <= now:
                return None
            moved = found.get("used_from") != address
            found["used_at"], found["used_from"] = now, address
            if moved or now - self.used_saved >= USED_SECONDS:
                self.used_saved = now
                try:
                    self._save_keys()
                except OSError:  # "last used" is not worth refusing a good key for
                    pass
            return dict(found)

    def note(self, who, address, what, target="", result="ok", lazy=False):
        """One line in the list of what happened. Never the key itself."""
        now = int(self.clock())
        # who and target may hold what a caller typed: a key put there by mistake is struck out
        hide = lambda text: re.sub(r"kw_[A-Za-z0-9_-]{20,}", "kw_***", str(text))
        entry = {"who": hide(who)[:NAME_LENGTH], "from": str(address)[:64], "what": str(what)[:40], "target": hide(target)[:80],
                 "result": str(result)[:40]}
        with self.lock:
            same = next((row for row in self.rows[:5] if all(row.get(k) == v for k, v in entry.items())
                         and now - (row.get("at") or 0) < MERGE_SECONDS), None)
            if same:
                self.rows.remove(same)
            self.rows.insert(0, {**entry, "at": now, "count": (same.get("count", 1) + 1) if same else 1})
            del self.rows[AUDIT_ROWS:]
            if not lazy or now - self.audit_saved >= LAZY_SECONDS:
                self.audit_saved = now
                try:
                    os.makedirs(self.folder, exist_ok=True)
                    _write(os.path.join(self.folder, AUDIT_FILE), self.rows)
                except OSError:  # a full disk must not stop what was asked
                    pass

    def audit(self, limit=50):
        with self.lock:
            return [dict(row) for row in self.rows[:limit]]


class Window:
    """At most `count` times in `seconds`, per name."""

    def __init__(self, count, seconds, clock=time.monotonic):
        self.count, self.seconds, self.clock = count, seconds, clock
        self.lock = threading.Lock()
        self.times = collections.OrderedDict()

    def _row(self, name):
        now = self.clock()
        row = self.times.get(name)
        if row is None:
            row = self.times[name] = collections.deque()
            while len(self.times) > MAX_ADDRESSES:
                self.times.popitem(last=False)
        self.times.move_to_end(name)
        while row and now - row[0] >= self.seconds:
            row.popleft()
        return row, now

    def wait(self, name):
        """Seconds until there is room again; 0 when there is."""
        with self.lock:
            row, now = self._row(name)
            return int(self.seconds - (now - row[0])) + 1 if len(row) >= self.count else 0

    def take(self, name):
        """0 and counted when there is room, else the seconds to wait."""
        with self.lock:
            row, now = self._row(name)
            if len(row) >= self.count:
                return int(self.seconds - (now - row[0])) + 1
            row.append(now)
            return 0
