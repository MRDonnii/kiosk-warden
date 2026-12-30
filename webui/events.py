"""What happened: one list from what the machine and Kiosk Warden already write down.

collect() reads the root helper ("events list", pure reading) and the web side's own files, and merges what it finds
into ~/kiosk/timeline.jsonl, so it lasts longer than the sources (their logs roll over). Nothing is made up: every
line has a source, and a source that cannot be read is reported as missing. The store is bounded (RETENTION,
MAX_EVENTS), 0600, rewritten atomically, and a broken line only loses itself.

Each event: {id, t, area, level, code, a:[values]}; TEXT turns code and values into Danish or English.
"""
import fcntl
import ipaddress
import json
import math
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile

import history
import machine
import servers

KIOSK_DIR = None  # ~/kiosk, or the folder the server names
RETENTION = 90 * 86400
MAX_EVENTS = 1500
MAX_LOGIN = 60
WATCH_SECONDS = 300
CACHE_SECONDS = 30
AREAS = {"power": ("Strøm og genstart", "Power and restarts"), "server": ("Servere og reserve", "Servers and standby"),
         "apps": ("Apps", "Apps"), "drives": ("Drev og plads", "Drives and space"), "update": ("Opdateringer", "Updates"),
         "screen": ("Skærm", "Screen"), "services": ("Tjenester", "Services"), "login": ("Login", "Sign-in")}
LEVELS = ("ok", "info", "warn", "bad", "unk")
WRONG = ("warn", "bad", "unk")

TEXT = {
    "power_cut": ("Maskinen blev afbrudt uden at lukke ned (strømsvigt eller hård sluk) og startede igen",
                  "The machine stopped without shutting down (power cut or hard switch-off) and started again"),
    "restart": ("Maskinen blev genstartet (planlagt)", "The machine was restarted (planned)"),
    "shut_down": ("Maskinen var slukket (lukket pænt ned) og startede igen", "The machine was off (shut down properly) and started again"),
    "boot": ("Maskinen startede igen (lukket pænt ned før)", "The machine started again (it had shut down properly)"),
    "boot_unknown": ("Maskinen startede. Det vides ikke, hvordan den blev slukket", "The machine started. It is not known how it was switched off"),
    "main_down": ("{0} holdt op med at svare", "{0} stopped answering"),
    "main_up": ("{0} svarer igen", "{0} is answering again"),
    "takeover_ok": ("Reserven tog over", "The standby took over"),
    "takeover_failed": ("Reserven kunne ikke tage over helt: {0}", "The standby could not take over completely: {0}"),
    "giveback_ok": ("Reserven gav tilbage", "The standby handed back"),
    "giveback_failed": ("Reserven kunne ikke give helt tilbage: {0}", "The standby could not hand back completely: {0}"),
    "test_ok": ("Reserven blev prøvet, og {0} virkede", "The standby was tested and {0} worked"),
    "test_failed": ("Prøven af reserven mislykkedes for {0}", "The standby test failed for {0}"),
    "held": ("Reserven blev sat til at blive ved med at køre", "The standby was set to keep running"),
    "installed": ("{0} blev installeret", "{0} was installed"),
    "updated": ("{0} blev opdateret", "{0} was updated"),
    "restored": ("{0} blev hentet tilbage fra en backup", "{0} was restored from a backup"),
    "vm_made": ("Den virtuelle maskine {0} blev lavet", "The virtual machine {0} was made"),
    "formatted": ("Et drev blev formateret", "A drive was formatted"),
    "feature": ("En ekstra programpakke blev installeret", "An extra package was installed"),
    "care_updated": ("{0} blev opdateret om natten, efter en backup", "{0} was updated at night, after a backup"),
    "care_new": ("Der er en ny udgave af {0}", "There is a new version of {0}"),
    "care_backup": ("Den automatiske backup af {0} lykkedes ikke: {1}", "The automatic backup of {0} did not succeed: {1}"),
    "care_update": ("{0} blev ikke opdateret automatisk: {1}", "{0} was not updated automatically: {1}"),
    "care_proof": ("Backuppen af {0} kunne ikke læses: {1}", "The backup of {0} could not be read: {1}"),
    "server_down": ("{0} holdt op med at svare", "{0} stopped answering"),
    "server_up": ("{0} svarer igen", "{0} is answering again"),
    "job_failed": ("{0} mislykkedes for {1}: {2}", "{0} failed for {1}: {2}"),
    "app_restarts": ("{0} har genstartet sig selv {1} gange", "{0} has restarted itself {1} times"),
    "unit_failed": ("Tjenesten {0} gik ned", "The service {0} failed"),
    "unit_restarted": ("Tjenesten {0} blev genstartet af sig selv efter en fejl", "The service {0} was restarted by itself after a fault"),
    "drive_in": ("Drevet {0} blev sat i", "The drive {0} was connected"),
    "drive_out": ("Drevet {0} blev taget ud", "The drive {0} was disconnected"),
    "drive_failed": ("Drevet {0} kunne ikke åbnes", "The drive {0} could not be opened"),
    "full": ("Der er næsten ikke mere plads på {0}", "There is almost no room left on {0}"),
    "gone": ("{0} kan ikke findes (er drevet sat i?)", "{0} cannot be found (is the drive connected?)"),
    "warden_updated": ("Kiosk Warden blev opdateret til {0}", "Kiosk Warden was updated to {0}"),
    "warden_failed": ("Opdateringen af Kiosk Warden mislykkedes", "The Kiosk Warden update failed"),
    "os_updated": ("Styresystemet blev opdateret", "The operating system was updated"),
    "os_failed": ("Opdateringen af styresystemet mislykkedes", "The operating system update failed"),
    "screen_fixed": ("Skærmen havde en fejl og blev rettet ({0})", "The screen had a fault and was repaired ({0})"),
    "screen_not_fixed": ("Skærmen havde en fejl, som ikke kunne rettes", "The screen had a fault that could not be repaired"),
    "screen_bad": ("Skærmsiden fejlede", "The screen page failed"),
    "screen_good": ("Skærmsiden virker igen", "The screen page works again"),
    "browser_stopped": ("Browseren på skærmen stoppede", "The browser on the screen stopped"),
    "browser_started": ("Browseren på skærmen startede", "The browser on the screen started"),
    "login_blocked": ("Mange forkerte forsøg på at logge ind fra {0}. Adgangen blev spærret i 5 minutter",
                      "Many wrong sign-in attempts from {0}. Sign-in was blocked for 5 minutes"),
}
# values that are words of ours, not names
WORDS = {"resize": ("skærmstørrelsen", "screen size"), "resume": ("siden blev vækket", "page woken"),
         "reload": ("siden blev genindlæst", "page reloaded"), "restart": ("browseren blev genstartet", "browser restarted"),
         "chrome-restart": ("browseren blev startet igen", "browser started again"),
         "fallback": ("offlinesiden blev vist", "offline page shown"),
         "lightdm": ("skærmsystemet blev genstartet", "display system restarted"),
         "install": ("Installationen", "The installation"), "edit": ("Ændringen", "The change"), "update": ("Opdateringen", "The update"),
         "backup": ("Backuppen", "The backup"), "restore": ("Gendannelsen", "The restore"), "disk-format": ("Formateringen", "The format"),
         "feature-install": ("Installationen af en pakke", "Installing a package"), "vm": ("Opgaven med maskinen", "The machine task"),
         "job": ("Opgaven", "The task"), "care-night": ("Den automatiske pleje", "Automatic care"),
         "care": ("apps", "apps"), "outside": ("en adresse uden for hjemmenettet", "an address outside the home network"),
         "main": ("Hovedserveren", "The main server"), "unknown": ("ukendt årsag", "unknown reason")}
SOURCES = {"helper": ("maskinens egne oplysninger", "the machine's own records"), "boots": ("genstarter og strømsvigt", "restarts and power cuts"),
           "units": ("tjenester, der gik ned", "failed services"), "drives": ("drev sat i og taget ud", "drives in and out"),
           "jobs": ("installationer og opdateringer", "installs and updates"), "standby": ("reserven", "the standby"),
           "containers": ("apps, der genstarter", "apps that restart"), "main": ("hovedserveren", "the main server"),
           "places": ("ledig plads", "free space"),
           "care": ("den automatiske pleje", "the automatic care"), "servers": ("siden Servere", "the Servers page"),
           "system": ("styresystemets opdateringer", "operating system updates"), "update": ("opdateringer", "updates"),
           "screen": ("skærmen", "the screen")}

_lock = threading.Lock()
_cache = {"at": 0.0, "dir": None, "missing": [], "busy": False}
_login_seen = {}
_watch_at = 0.0
# the page's English for job errors; api_events fills it from the server's dictionary
TRANSLATE = {}


def folder_():
    return KIOSK_DIR or os.path.join(os.path.expanduser("~"), "kiosk")


def path_of(name):
    return os.path.join(folder_(), name)


def clean(value, limit=120):
    return history.clean_text(value, limit)


def event(ident, t, area, level, code, *values, **extra):
    return {"id": ident, "t": int(t), "area": area, "level": level, "code": code,
            "a": [v if isinstance(v, int) else clean(v) for v in values], **extra}


def valid(row):
    try:
        return (isinstance(row["id"], str) and len(row["id"]) <= 300 and type(row["t"]) is int and 0 < row["t"] < 2**40
                and row["area"] in AREAS and row["level"] in LEVELS and row["code"] in TEXT and isinstance(row["a"], list)
                and len(row["a"]) == len(set(re.findall(r"\{(\d)\}", TEXT[row["code"]][0])))
                and all(isinstance(v, (str, int)) for v in row["a"]))
    except (KeyError, TypeError):
        return False


def stored():
    return [row for row in history.read_json_lines(path_of("timeline.jsonl")) if valid(row)]


def merge(found, closed=(), now=None):
    """Add or update events by id. `closed` are ids of conditions that are over. Returns all, newest first."""
    now = time.time() if now is None else now
    with _lock:
        try:
            os.makedirs(folder_(), exist_ok=True)
            fd = os.open(path_of("timeline.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
        except OSError:
            fd = None
        try:
            if fd is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            rows = {row["id"]: row for row in stored()}
            before = dict(rows)
            for row in found:
                if not valid(row):
                    continue
                old = rows.get(row["id"])
                if old:
                    if row["code"] == "boot_unknown":  # the journal rolled over: keep what was known
                        continue
                    if row.get("open"):  # still the same condition: it began when it was first seen
                        row = {**row, "t": old["t"]}
                rows[row["id"]] = row
            for ident in closed:
                if ident in rows and rows[ident].get("open"):
                    rows[ident] = {**rows[ident], "open": False}
            keep = sorted((r for r in rows.values() if now - RETENTION <= r["t"] <= now + 86400), key=lambda r: (r["t"], r["id"]))
            logins = [r for r in keep if r["code"] == "login_blocked"]
            drop = {r["id"] for r in logins[:-MAX_LOGIN]}
            keep = [r for r in keep if r["id"] not in drop][-MAX_EVENTS:]
            if {r["id"]: r for r in keep} != before and fd is not None:
                temp = path_of("timeline.jsonl.tmp")
                try:
                    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
                        for row in keep:
                            fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                    os.replace(temp, path_of("timeline.jsonl"))
                except OSError:
                    pass  # a full disk: the list is still shown
            return keep[::-1]
        finally:
            if fd is not None:
                os.close(fd)


# ---------------------------------------------------------------- the sources

def when(value):
    """Seconds from a number or an ISO time; None when it says nothing."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value) if math.isfinite(value) and value > 0 else None
    text = str(value or "")
    match = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?$", text)
    if not match:
        return None
    zone = (match[2] or "").replace("Z", "+0000").replace(":", "")
    try:
        import datetime
        stamp = datetime.datetime.strptime(match[1] + zone, "%Y-%m-%dT%H:%M:%S" + ("%z" if zone else ""))
        return int(stamp.timestamp()) if stamp.year > 1971 else None
    except (ValueError, OverflowError, OSError):
        return None


def rows_of(value):
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def from_boots(reply):
    out = []
    for row in rows_of(reply.get("boots")):
        start, ended = when(row.get("start")), when(row.get("ended"))
        if not start:
            continue
        code, level = {"reboot": ("restart", "info"), "off": ("shut_down", "info"), "clean": ("boot", "info"),
                       "unplanned": ("power_cut", "bad")}.get(row.get("ending"), ("boot_unknown", "unk"))
        out.append(event(f"boot:{row.get('boot')}", start, "power", level, code, **({"ended": ended} if ended else {})))
    return out


JOB_DONE = {"install": "installed", "stack-install": "installed", "update": "updated", "stack-update": "updated",
            "restore": "restored", "stack-restore": "restored", "care-restore": "restored", "vm-create": "vm_made", "disk-format": "formatted",
            "feature-install": "feature"}


def from_jobs(reply):
    out = []
    for job in rows_of(reply.get("jobs")):
        at = when(job.get("finished")) or when(job.get("t"))
        what, state = str(job.get("what")), job.get("state")
        area = "drives" if what.startswith("disk-") else "apps"
        name = job.get("name") or job.get("app") or "?"
        if not at:
            continue
        if state == "ok" and what in JOB_DONE:
            code = JOB_DONE[what]
            values = () if code in ("formatted", "feature") else (name,)
            out.append(event(f"job:{job.get('id')}", at, area, "ok", code, *values))
        elif state == "failed":
            kind = "restore" if what == "care-restore" else what.replace("stack-", "")
            if what in ("care-night", "care-check"):  # its lock name is no app
                kind, name = "care-night", "=care"
            kind = kind if kind in WORDS else "vm" if what.startswith("vm-") else "job"
            out.append(event(f"job:{job.get('id')}", at, area, "bad", "job_failed", "=" + kind, name, job.get("error") or "=unknown"))
    return out


def from_standby(reply):
    standby = reply.get("standby") if isinstance(reply.get("standby"), dict) else {}
    out = []
    for row in rows_of(standby.get("history")):
        at, what = when(row.get("finished")) or when(row.get("started")), row.get("what")
        if not at or what not in ("takeover", "giveback"):
            continue
        ok = row.get("state") == "ok"
        ident = f"standby:{what}:{when(row.get('started')) or at}"
        out.append(event(ident, at, "server", ("warn" if what == "takeover" else "ok") if ok else "bad",
                         f"{what}_{'ok' if ok else 'failed'}", *([] if ok else [row.get("error") or "=unknown"])))
    for row in rows_of(standby.get("tests")):
        if when(row.get("at")):
            ok = row.get("ok") is True
            out.append(event(f"test:{row.get('id')}:{row['at']}", row["at"], "server", "ok" if ok else "bad",
                             "test_ok" if ok else "test_failed", row.get("name") or "?"))
    if when(standby.get("hold")):
        out.append(event(f"hold:{standby['hold']}", standby["hold"], "server", "info", "held"))
    return out


def from_units(reply):
    out = []
    for row in rows_of(reply.get("units")):
        at = when(row.get("t"))
        if at:
            failed = row.get("what") == "failed"
            out.append(event(f"unit:{row.get('unit')}:{row.get('what')}:{at // 3600}", at, "services", "bad" if failed else "warn",
                             "unit_failed" if failed else "unit_restarted", str(row.get("unit") or "?").removesuffix(".service")))
    return out


def from_drives(reply, boots):
    # a shutdown takes every drive out: that is not somebody pulling a plug
    downs = [b["ended"] for b in boots if b.get("ended") and b["code"] != "power_cut"]
    out = []
    for row in rows_of(reply.get("drives")):
        at, what, name = when(row.get("t")), row.get("what"), row.get("drive")
        if not at or what not in ("in", "out", "failed") or (what == "out" and any(-30 <= d - at <= 180 for d in downs)):
            continue
        out.append(event(f"drive:{name}:{what}:{at}", at, "drives", {"in": "info", "out": "warn", "failed": "bad"}[what],
                         f"drive_{what}", name or "?"))
    return out


def from_containers(reply, now):
    out = []
    for row in rows_of(reply.get("containers")):
        count = row.get("restarts")
        if type(count) is int and count > 0:
            out.append(event(f"restarts:{row.get('name')}", when(row.get("started")) or now, "apps",
                             "warn" if row.get("running") else "bad", "app_restarts", row.get("name") or "?", count))
    return out


def from_main(reply, now):
    main = reply.get("main") if isinstance(reply.get("main"), dict) else {}
    since = when(main.get("since"))
    if not since or main.get("state") not in ("up", "down"):
        return []
    name = main.get("name") or "=main"
    if main["state"] == "down":
        return [event(f"main:down:{since}", since, "server", "bad", "main_down", name)]
    # "up since" is only news when we know it was down before that
    if any(r["code"] == "main_down" and r["t"] <= since for r in stored()):
        return [event(f"main:up:{since}", since, "server", "ok", "main_up", name)]
    return []


CARE = {("update", True): ("care_updated", "ok"), ("new-version", True): ("care_new", "info"), ("backup", False): ("care_backup", "warn"),
        ("update", False): ("care_update", "warn"), ("proof", False): ("care_proof", "bad")}


def from_care(reply):
    out = []
    for row in rows_of(reply.get("care")):
        at, found = when(row.get("at")), CARE.get((row.get("kind"), row.get("ok") is True))
        if at and found:
            code, level = found
            values = (row.get("name") or row.get("app") or "?", row.get("text") or "=unknown")
            out.append(event(f"care:{row['kind']}:{row.get('app')}:{at}", at, "apps", level, code, *values[:1 if row.get("ok") is True else 2]))
    return out


def from_servers():
    """The machines on the page Servere that went away or came back. The main server has its own source."""
    out, gone = [], {}
    for row in stored():
        if row["code"] in ("server_down", "server_up"):
            mid = row["id"].split(":")[2]
            gone[mid] = max(gone.get(mid, (0, "")), (row["t"], row["code"]))
    for row in servers.store().status()["machines"]:
        since, last = when(row["since"]), gone.get(row["id"], (0, ""))
        if not since or since <= last[0]:
            continue
        if row["state"] == "down" and last[1] != "server_down":
            out.append(event(f"server:down:{row['id']}:{since}", since, "server", "bad", "server_down", row["name"]))
        elif row["state"] == "up" and last[1] == "server_down":  # "up since" is only news after a time away
            out.append(event(f"server:up:{row['id']}:{since}", since, "server", "ok", "server_up", row["name"]))
    return out


def from_places(reply, now):
    """(events, ids of conditions that are over). One event per stretch of time, not one per look."""
    out, over = [], []
    open_ = {r["id"].rsplit(":", 1)[0]: r["id"] for r in stored() if r.get("open")}
    for row in rows_of(reply.get("places")):
        for code in ("full", "gone"):
            key = f"{code}:{row.get('id')}"
            if row.get("state") == code:
                out.append(event(open_.get(key) or f"{key}:{int(now)}", now, "drives", "bad" if code == "gone" else "warn",
                                 code, row.get("name") or "?", open=True))
            elif key in open_ and row.get("state") != "unknown":
                over.append(open_[key])
    return out, over


SCREEN = {("health", "OFF"): ("screen_bad", "warn"), ("health", "ON"): ("screen_good", "ok"),
          ("chrome", "down"): ("browser_stopped", "warn"), ("chrome", "up"): ("browser_started", "info")}


def from_screen():
    out = []
    for row in history.EventLog(path_of("events.jsonl")).read():
        at = when(row.get("t"))
        if not at:
            continue
        if row["kind"] == "recovery":
            step = str(row.get("step"))
            if step == "failed":
                out.append(event(f"screen:{at}:{step}", at, "screen", "bad", "screen_not_fixed"))
            else:
                out.append(event(f"screen:{at}:{step}", at, "screen", "warn", "screen_fixed", "=" + (step if step in WORDS else "job")))
        else:
            found = SCREEN.get((row["kind"], row.get("value")))
            if found:
                out.append(event(f"screen:{at}:{row['kind']}:{row['value']}", at, "screen", found[1], found[0]))
    return out


def read_json_file(path):
    try:
        with open(path, "rb") as fh:
            data = json.loads(fh.read(65536))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def from_updates(reply):
    out = []
    own = read_json_file(path_of("update_status.json"))
    at = when(own.get("updated_at"))
    if at and own.get("result") == "failed":
        out.append(event(f"warden:failed:{at}", at, "update", "bad", "warden_failed"))
    elif at and own.get("result") == "complete":
        match = re.search(r"Kiosk Warden ([0-9]+\.[0-9]+\.[0-9]+) er installeret", str(own.get("message")))
        if match:
            out.append(event(f"warden:{match[1]}", at, "update", "ok", "warden_updated", match[1]))
    system = reply.get("system") if isinstance(reply.get("system"), dict) else {}
    at = when(system.get("finished"))
    if at and system.get("state") in ("ok", "failed"):
        failed = system["state"] == "failed"
        out.append(event(f"os:{at}", at, "update", "bad" if failed else "ok", "os_failed" if failed else "os_updated"))
    return out


def collect(now=None, force=False):
    """{"events": newest first, "missing": [sources], "busy": the standby runs}"""
    now = time.time() if now is None else now
    if not force and _cache["dir"] == folder_() and 0 <= now - _cache["at"] < CACHE_SECONDS:
        return {"events": stored()[::-1], "missing": _cache["missing"], "busy": _cache["busy"]}
    reply = machine.helper(["events", "list"], timeout=90)
    if reply.get("ok"):
        missing = [m for m in reply.get("missing") or [] if m in SOURCES]
    else:
        reply, missing = {}, ["helper"]
    found, closed = [], []
    boots = []

    def take(source, func):
        try:
            found.extend(func())
        except Exception as exc:  # noqa: BLE001 - one broken source must not hide the others
            print(f"events {source}: {type(exc).__name__}: {exc}", file=sys.stderr)
            missing.append(source)

    def places():
        rows, over = from_places(reply, now)
        closed.extend(over)
        return rows

    def booted():
        boots.extend(from_boots(reply))
        return boots

    take("boots", booted)
    take("jobs", lambda: from_jobs(reply))
    take("standby", lambda: from_standby(reply))
    take("units", lambda: from_units(reply))
    take("drives", lambda: from_drives(reply, boots))
    take("containers", lambda: from_containers(reply, now))
    take("main", lambda: from_main(reply, now))
    take("places", places)
    take("care", lambda: from_care(reply))
    take("servers", from_servers)
    take("screen", from_screen)
    take("update", lambda: from_updates(reply))
    standby = reply.get("standby") if isinstance(reply.get("standby"), dict) else {}
    busy = standby.get("busy") if "standby" in reply else None
    rows = merge(found, closed, now)
    _cache.update(at=now, dir=folder_(), missing=missing, busy=busy)
    return {"events": rows, "missing": missing, "busy": busy}


# ---------------------------------------------------------------- words and what belongs together

def pieces(text):
    """A reason with names and numbers in it: the known pieces around them become English."""
    for danish in sorted((k for k in TRANSLATE if len(k) >= 12), key=len, reverse=True):
        if danish in text:
            text = text.replace(danish, TRANSLATE[danish])
    return text


def word(value, language):
    if isinstance(value, str) and value.startswith("=") and value[1:] in WORDS:
        return WORDS[value[1:]][language]
    if language and isinstance(value, str):
        return TRANSLATE.get(value) or pieces(value)
    return value


def text_of(row, language=0):
    return TEXT[row["code"]][language].format(*[word(v, language) for v in row["a"]])


BOOT_CODES = ("power_cut", "restart", "shut_down", "boot", "boot_unknown")
TOGETHER = {
    "power_cut": ("Det her hænger sandsynligvis sammen: maskinen blev afbrudt, startede igen, og resten fulgte efter.",
                  "These probably belong together: the machine was cut off, started again, and the rest followed."),
    "restart": ("Det her skete, mens maskinen startede op efter en genstart.", "This happened while the machine was starting up after a restart."),
    "takeover": ("Hovedserveren svarede ikke, og reserven tog over.", "The main server did not answer, and the standby took over."),
    "update": ("Det her skete lige efter en opdatering af Kiosk Warden. Korte afbrud er ventet.",
               "This happened right after a Kiosk Warden update. Short interruptions are expected."),
}
WORSE = (" Noget gik galt undervejs: se de røde punkter.", " Something went wrong on the way: see the red items.")


def together(rows):
    """{event id: group key}, {group key: [Danish, English]}. Only events close in time, never more than a guess."""
    of, groups = {}, {}

    def group(anchor, members, kind):
        members = [m for m in members if m["id"] not in of]
        if anchor["id"] in of or len(members) < 1:
            return
        key = anchor["id"]
        for row in [anchor, *members]:
            of[row["id"]] = key
        bad = any(m["level"] == "bad" for m in members)
        groups[key] = [TOGETHER[kind][i] + (WORSE[i] if bad else "") for i in (0, 1)]

    for row in rows:
        if row["code"] in BOOT_CODES:
            group(row, [m for m in rows if m is not row and -5 <= m["t"] - row["t"] <= 600 and m["code"] not in BOOT_CODES
                        and m["area"] in ("apps", "drives", "screen", "services", "server")],
                  "power_cut" if row["code"] == "power_cut" else "restart")
    for row in rows:
        if row["code"] in ("takeover_ok", "takeover_failed"):
            group(row, [m for m in rows if m["code"] == "main_down" and 0 <= row["t"] - m["t"] <= 1800], "takeover")
    for row in rows:
        if row["code"] == "warden_updated":
            group(row, [m for m in rows if 0 <= m["t"] - row["t"] <= 600 and m["area"] in ("screen", "services")], "update")
    return of, groups


def latest(count=4, max_age=300):
    """The newest few, for the card on the home screen. The machine is only asked when nobody has for five minutes."""
    now = time.time()
    fresh = _cache["dir"] == folder_() and 0 <= now - _cache["at"] < max_age
    found = {"events": stored()[::-1], "missing": _cache["missing"]} if fresh else collect(now)
    rows = found["events"][:count]
    return {"ok": True, "events": [{"t": r["t"], "level": r["level"], "da": text_of(r), "en": text_of(r, 1)} for r in rows],
            "missing": bool(found["missing"])}


def listing(force=False):
    found = collect(force=force)
    of, groups = together(found["events"])
    events = [{"id": r["id"], "t": r["t"], "area": r["area"], "level": r["level"], "da": text_of(r), "en": text_of(r, 1),
               **({"group": of[r["id"]]} if r["id"] in of else {}),
               **({"ended": r["ended"]} if r["code"] == "power_cut" and r.get("ended") else {})} for r in found["events"]]
    return {"ok": True, "events": events, "groups": groups, "areas": {k: list(v) for k, v in AREAS.items()},
            "missing": [list(SOURCES.get(m, (m, m))) for m in dict.fromkeys(found["missing"])], "watch": watching()}


# ---------------------------------------------------------------- refused sign-ins

def home_address(address):
    try:
        ip = ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:
        return None
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return str(ip) if ip.is_private or ip.is_loopback or ip.is_link_local else None


def note_blocked(address, folder=None, now=None):
    """Called when the sign-in limit stops somebody. Bounded: at most one write a minute per address at home, one for
    everybody outside together; only addresses of the home network are written down. Never raises."""
    global KIOSK_DIR
    try:
        KIOSK_DIR = folder or KIOSK_DIR
        now = time.time() if now is None else now
        who = home_address(address) or "=outside"
        if now - _login_seen.get(who, 0) < 60:
            return
        if len(_login_seen) > 200:
            _login_seen.clear()
        _login_seen[who] = now
        merge([event(f"login:{who}:{int(now) // 3600}", now, "login", "warn", "login_blocked", who)], now=now)
    except Exception as exc:  # noqa: BLE001 - the sign-in page must keep working
        print(f"events login: {type(exc).__name__}", file=sys.stderr)


# ---------------------------------------------------------------- watching when nobody looks (off until asked for)

def watching():
    return read_json_file(path_of("timeline_settings.json")).get("watch") is True


def set_watch(on):
    os.makedirs(folder_(), exist_ok=True)
    temp = path_of("timeline_settings.json.tmp")
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        json.dump({"watch": bool(on)}, fh)
    os.replace(temp, path_of("timeline_settings.json"))


def look():
    reply = machine.helper(["events", "main"], timeout=20)
    if reply.get("ok"):
        merge(from_main(reply, time.time()))


def tick(now=None, folder=None):
    """From the server's measuring loop. Does nothing unless the watch is on; then, every five minutes, reads what is
    known about the main server (the one thing that is gone again before anybody looks)."""
    global _watch_at, KIOSK_DIR
    KIOSK_DIR = folder or KIOSK_DIR
    now = time.time() if now is None else now
    if now - _watch_at < WATCH_SECONDS or not watching():
        return False
    _watch_at = now
    threading.Thread(target=look, daemon=True).start()
    return True


# ---------------------------------------------------------------- the help report

SECRET_PAIR = re.compile(r"""(?ix)(["']?[\w.-]*(?:pass(?:word|wd)?|pwd|secret|token|api[_-]?key|auth(?:orization)?|cookie|
    credential|private[_-]?key|webhook|hash|psk)[\w.-]*["']?\s*(?:[:=]|\bis\b)\s*)("[^"]*"?|'[^']*'?|(?:(?:Bearer|Basic)\s+)?[^\s,;"'}]+)""")
BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
LONG_TOKEN = re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z_+=-]*[0-9])[A-Za-z0-9_+=-]{32,}(?![A-Za-z0-9])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
MAC = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
IPV6 = re.compile(r"(?<![\w:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:])")
HOME_DIR = re.compile(r"/home/[^/\s:\"']+")


def known_secrets():
    """The values of the settings that must never leave the machine, so they are also found where nothing names them."""
    found = set()
    for line in history_lines(path_of("kiosk.conf")):
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if sep and re.search(r"PASS|TOKEN|SECRET|KEY|HASH|WEBHOOK|USER", key) and len(value) >= 4 and \
                value.lower() not in ("admin", "kiosk", "mqtt", "true", "false"):
            found.add(value)
    name = socket.gethostname()
    if len(name) >= 4 and name.lower() not in ("kiosk", "localhost"):
        found.add(name)
    return sorted(found, key=len, reverse=True)


def history_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(1_000_000).splitlines()
    except OSError:
        return []


def redact(text, secrets_=()):
    def outside(match):
        try:
            ipaddress.ip_address(match[0])
        except ValueError:
            return match[0]  # a version number, a time of day
        return match[0] if home_address(match[0]) else "[adresse udefra]"

    for value in secrets_:
        text = text.replace(value, "[fjernet]")
    lines = []
    for line in text.splitlines():
        line = history.clean_text(line, 2000) if "://" in line else line[:2000]  # the patterns are slow on endless lines
        line = BEARER.sub(r"\1 [fjernet]", line)
        line = SECRET_PAIR.sub(r"\1[fjernet]", line)
        line = LONG_TOKEN.sub("[fjernet]", line)
        line = EMAIL.sub("[e-mail]", line)
        line = MAC.sub("[netkort]", line)
        line = IPV4.sub(outside, line)
        line = IPV6.sub(outside, line)
        lines.append(HOME_DIR.sub("/home/bruger", line))
    return "\n".join(lines)


def diagnostics():
    """The parts of create-diagnostics.sh's package that help and carry no addresses of web pages."""
    script = path_of("create-diagnostics.sh")
    if not os.path.exists(script):
        return None
    try:
        done = subprocess.run([script], capture_output=True, text=True, timeout=45, check=False,
                              env={**os.environ, "KIOSK_DIR": folder_()})
        bundle = done.stdout.strip().splitlines()[-1]
        if os.path.dirname(bundle) != path_of("diagnostics"):
            return None
        parts = {}
        with zipfile.ZipFile(bundle) as zf:
            for name in ("version.txt", "services.txt", "journal.txt", "recovery.log", "self_test.json"):
                if name in zf.namelist():
                    with zf.open(name) as fh:
                        parts[name] = fh.read(400_000).decode("utf-8", "replace")
        os.unlink(bundle)
        return parts
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired, zipfile.BadZipFile):
        return None


def report(language=0, now=None):
    """A readable text to copy to whoever helps. What was wrong first; secrets and outside addresses taken out."""
    now = time.time() if now is None else now
    say = lambda da, en: (da, en)[language]
    stamp = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    found = collect(now=now, force=True)
    version = "".join(history_lines(path_of("version"))[:1]) or say("ukendt", "unknown")
    out = [say("HJÆLP MIG MED AT FINDE FEJLEN", "HELP ME FIND THE FAULT"),
           say(f"Lavet {stamp(now)}. Adgangskoder, nøgler og adresser udefra er fjernet. Læs teksten igennem, før du sender den.",
               f"Made {stamp(now)}. Passwords, keys and outside addresses have been removed. Read the text before you send it."),
           f"Kiosk Warden {version} · {platform.system()} {platform.release()}"]
    try:
        usage = shutil.disk_usage(folder_())
        out.append(say(f"Ledig plads: {usage.free / 1e9:.1f} af {usage.total / 1e9:.1f} GB",
                       f"Free space: {usage.free / 1e9:.1f} of {usage.total / 1e9:.1f} GB"))
    except OSError:
        out.append(say("Ledig plads: ukendt", "Free space: unknown"))
    if found["missing"]:
        out.append(say("Kunne IKKE læses (derfor kan listen mangle noget): ", "Could NOT be read (so the list may be incomplete): ")
                   + ", ".join(SOURCES.get(m, (m, m))[language] for m in dict.fromkeys(found["missing"])))
    recent = [r for r in found["events"] if now - r["t"] <= 7 * 86400]
    for title, rows in ((say("Det, der var galt de sidste 7 dage", "What was wrong in the last 7 days"),
                         [r for r in recent if r["level"] in WRONG][:60]),
                        (say("Alt, der skete, nyeste først", "Everything that happened, newest first"), recent[:80])):
        out += ["", f"== {title} =="] + ([f"{stamp(r['t'])}  [{AREAS[r['area']][language]}] {text_of(r, language)}" for r in rows]
                                         or [say("Intet registreret.", "Nothing recorded.")])
    errors = machine.helper(["events", "errors"], timeout=30)
    out += ["", say("== Fejllinjer fra systemets log (3 døgn) ==", "== Error lines from the system log (3 days) ==")]
    out += [str(x) for x in errors.get("lines") or []][-60:] if errors.get("ok") else [say("Kunne ikke læses.", "Could not be read.")]
    # the package starts programs of its own, so it waits while the standby is known to work
    parts = diagnostics() if found["busy"] is not True else None
    if found["busy"] is True:
        out += ["", say("Reserven kører, så skærmens fejloplysninger er ikke samlet nu.",
                        "The standby is running, so the screen's fault details were not collected now.")]
    elif parts is None:
        out += ["", say("Skærmens fejloplysninger kunne ikke samles.", "The screen's fault details could not be collected.")]
    else:
        trouble = re.compile(r"(?i)error|fail|warn|fejl|denied|refused|timeout|traceback")
        picks = {"version.txt": lambda rows: rows[:4],
                 "services.txt": lambda rows: [r for r in rows if r.lstrip().startswith(("●", "○", "×", "Active:"))][:60],
                 "journal.txt": lambda rows: [r for r in rows if trouble.search(r)][-40:],
                 "recovery.log": lambda rows: rows[-20:], "self_test.json": lambda rows: rows[:40]}
        for name, text in parts.items():
            rows = picks[name](text.splitlines())
            if rows:
                out += ["", f"== {name} =="] + rows
    return redact("\n".join(out), known_secrets())[:60_000] + "\n"
