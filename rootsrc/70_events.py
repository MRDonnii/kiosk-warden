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
