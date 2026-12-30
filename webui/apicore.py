"""What a program with a key can see and do. Used by /api/v1 and /mcp (apiweb.py, apimcp.py).

Everything goes through the root helper, as the pages do. Rules on top of the helper's:
- nothing that deletes, formats, purges, handles users, takes over, hands back or touches the screen is here at all;
- the standby comes first: while it runs, is being tried or a takeover or handback is under way (or that cannot be
  read), nothing is started, stopped, updated or backed up, and the standby's own apps never are;
- a fact that cannot be read is said to be unknown, never fine;
- text written by apps (logs, job errors) is cleaned, secrets are struck out, and it is marked as untrusted.
"""
import re
import time

import api_areas
import apikeys
import machine


ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SERVICE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,60}")
APP_VERBS = {"start": "run", "stop": "run", "restart": "run", "update": "manage", "backup": "manage"}
MACHINE_VERBS = {"start": "run", "stop": "run", "restart": "run"}
LOG_LINES = 100
LOG_LINES_MAX = 500
LOG_CHARS = 20_000
EVENT_ADDRESSES = ("/api/timeline", "/api/events")
BROKEN_STATES = {"restarting": ("genstarter hele tiden", "keeps restarting"), "partial": ("kører kun delvist", "is only partly running"),
                 "dead": ("er gået ned", "has crashed"), "missing": ("mangler sin container", "has lost its container")}

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b.")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
_SECRETS = (
    (re.compile(r"kw_[A-Za-z0-9_-]{20,}"), "kw_***"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 ***"),
    (re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s:@'\"]+:[^/\s@'\"]+@"), r"\1***@"),
    (re.compile(r"(?i)((?:password|passwd|passw|pwd|secret|token|api[_-]?key|private[_-]?key|authorization|cookie|adgangskode)"
                r"[A-Za-z0-9_-]*[\"']?\s*[:=]\s*[\"']?)(?!bearer |basic |\*\*\*)[^\s\"',;&}]+"), r"\1***"),
)


class Refusal(Exception):
    """status: HTTP status for /api/v1. code: stable English word. The text is in the user's language."""

    def __init__(self, status, code, text):
        super().__init__(text)
        self.status, self.code, self.text = status, code, text


def plain(text, limit=300):
    """One line that is safe to show and to hand on: no control characters, no secrets."""
    return " ".join(redact(str(text or "")).split())[:limit]


def redact(text):
    text = _CONTROL.sub("", _ANSI.sub("", text))
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


def gb(value):
    return f"{value / 1e9:.0f} GB" if isinstance(value, (int, float)) else None


class Core:
    def __init__(self, conf, level="read", translate=None, facts=None):
        self.conf, self.level, self.translate = conf, level, translate
        self.facts = facts or {}  # {"name": func} from the web server: version, uptime
        self.english = conf.get("UI_LANGUAGE", "en") != "da"

    def say(self, danish, english):
        return english if self.english else danish

    def told(self, text, limit=300):
        """A text from the helper (Danish), in the user's language."""
        text = str(text or "")
        if self.english and self.translate and text:
            text = self.translate(text)
        return plain(text, limit)

    def _read(self, args, timeout=60):
        reply = machine.helper(args, timeout=timeout)
        if not reply.get("ok"):
            raise Refusal(503, "unavailable", self.told(reply.get("error")) or
                          self.say("Maskinen svarer ikke lige nu.", "The machine does not answer right now."))
        return reply

    def _job_text(self, job):
        return {**{k: job.get(k) for k in ("id", "app", "what", "state", "started", "finished")},
                "step": self.told(job.get("step"), 160) or None, "error": self.told(job.get("error")) or None,
                "warning": self.told(job.get("warning")) or None}

    # ---------- the standby ----------
    def reserve(self):
        return self._read(["reserve", "status"], timeout=30)

    def quiet_reason(self, reply):
        """Why nothing may be changed now, or None. reply: the helper's "reserve status"."""
        if not isinstance(reply, dict) or not reply.get("ok") or "configured" not in reply:
            return self.say("Det kan ikke ses, hvad reserven laver.", "What the standby is doing cannot be read.")
        run = reply.get("run")
        if isinstance(run, dict) and run.get("state") == "running":
            return self.say("En overtagelse eller tilbagelevering er i gang.", "A takeover or handback is under way.")
        if reply.get("testing"):
            return self.say("Reserven bliver prøvet lige nu.", "The standby is being tried right now.")
        running = [item.get("running") for item in reply.get("items") or []]
        if any(state is True for state in running):
            return self.say("Reserven kører.", "The standby is running.")
        if any(state is not False for state in running):
            return self.say("Det kan ikke ses, om reserven kører.", "Whether the standby is running cannot be read.")
        if reply.get("active"):
            return self.say("Reserven har overtaget og er ikke leveret tilbage.", "The standby has taken over and has not handed back.")
        return None

    def reserve_from(self, overview):
        """The same as reserve(), taken from the machine's overview when it is there, so it is not asked for twice."""
        if overview and overview.get("ok") and isinstance(overview.get("reserve"), dict):
            return {"ok": True, **overview["reserve"]}
        return self.reserve()

    def standby(self):
        reply = self.reserve()
        items = [{"id": i.get("id"), "name": plain(i.get("name"), 60), "running": i.get("running"), "ready": i.get("ready"),
                  "problems": [self.told(p.get("text"), 200) for p in i.get("problems") or [] if p.get("level") != "note"]}
                 for i in reply.get("items") or []]
        run = reply.get("run") if isinstance(reply.get("run"), dict) else {}
        main = reply.get("main") if isinstance(reply.get("main"), dict) else {}
        states = [i["running"] for i in items]
        reason = self.quiet_reason(reply)
        return {"configured": reply.get("configured"), "ready": reply.get("ready"),
                "running": True if True in states else None if None in states else False,
                "main_server": main.get("state") or "unknown", "danger": bool(reply.get("danger")), "held": bool(reply.get("hold")),
                "under_way": run.get("what") if run.get("state") == "running" else None,
                "keys_may_change_things": reason is None, "why_not": reason, "items": items}

    # ---------- apps ----------
    def apps(self, reserved=None):
        """reserved: ids of the standby's own parts, when the caller already has read them."""
        if reserved is None:
            try:
                reserved = {i.get("id") for i in self.reserve().get("items") or []}
            except Refusal:
                reserved = None
        reply = self._read(["stack", "apps"], timeout=45)
        rows = []
        for row in reply.get("apps") or []:
            web = row.get("web") if isinstance(row.get("web"), dict) else {}
            entry = {"id": row.get("id"), "name": plain(row.get("name"), 60), "kind": row.get("kind"),
                     "state": row.get("state") or "unknown", "running": row.get("running"), "web_port": web.get("port"),
                     "update_available": bool(row.get("update")), "job": row.get("job"), "standby": None, "can": [], "why_not": None}
            if reserved is not None:
                entry["standby"] = entry["id"] in reserved
            if row.get("locked"):
                entry["why_not"] = self.say("Den er låst, fordi en anden tjeneste styrer den.", "It is locked because another service controls it.")
            elif entry["kind"] not in ("app", "stack"):
                entry["why_not"] = self.say("Den er ikke lavet i Warden. Styr den på siden.", "It was not made in Warden. Manage it on the pages.")
            elif entry["standby"] is None:
                entry["why_not"] = self.say("Det kan ikke ses, hvad reserven laver.", "What the standby is doing cannot be read.")
            elif entry["standby"]:
                entry["why_not"] = self.say("Den er en del af reserven og kan ikke styres med en nøgle.",
                                            "It is part of the standby and cannot be controlled with a key.")
            else:
                entry["can"] = [verb for verb, needed in APP_VERBS.items() if apikeys.allows(self.level, needed)]
            rows.append(entry)
        return {"apps": rows, "docker": reply.get("docker")}

    def app(self, ident, reserved=None):
        row = next((r for r in self.apps(reserved)["apps"] if r["id"] == ident), None)
        if row is None:
            raise Refusal(404, "not_found", self.say("Appen findes ikke.", "The app does not exist."))
        return row

    def log(self, ident, service=None, lines=LOG_LINES):
        """The end of an app's log: untrusted text written by the app."""
        if not isinstance(ident, str) or not CONTAINER.fullmatch(ident) or \
                service is not None and (not isinstance(service, str) or not SERVICE.fullmatch(service)):
            raise Refusal(400, "bad_request", self.say("Loggen findes ikke.", "There is no such log."))
        lines = lines if type(lines) is int and 1 <= lines <= LOG_LINES_MAX else LOG_LINES
        row = self.app(ident, reserved=set())
        if row["kind"] == "stack":
            reply = self._read(["stack", "log", ident, *([service] if service else [])], timeout=90)
        else:
            reply = self._read(["log", "docker", ident], timeout=60)
        text = "\n".join(redact(str(reply.get("log") or "")).splitlines()[-lines:])
        return {"app": ident, "name": row["name"], "untrusted": True, "log": text[-LOG_CHARS:]}

    # ---------- machines, drives, jobs, events ----------
    def machines(self):
        reply = self._read(["vms", "list"], timeout=60)
        rows = [{"id": m.get("id"), "name": plain(m.get("name"), 60), "state": m.get("state") or "unknown",
                 "system": plain(m.get("os_name"), 60), "cpus": m.get("cpus"), "memory_mb": m.get("memory_mb"),
                 "warning": self.told(m.get("warning")) or None, "job": (m.get("job") or {}).get("id"),
                 "can": [verb for verb, needed in MACHINE_VERBS.items() if apikeys.allows(self.level, needed)]}
                for m in reply.get("machines") or []]
        return {"machines": rows, "installed": reply.get("installed"), "problem": self.told(reply.get("problem")) or None}

    def drives(self):
        reply = self._read(["disks", "list"], timeout=90)
        disks = []
        for disk in reply.get("disks") or []:
            health = disk.get("health") if isinstance(disk.get("health"), dict) else {}
            disks.append({"name": disk.get("kname"), "model": plain(disk.get("model"), 80), "size_bytes": disk.get("size"),
                          "health": health.get("state") or "unknown", "temperature_c": health.get("temperature"),
                          "notes": [self.told(n, 200) for n in health.get("notes") or []],
                          "mounted_at": sorted({plain(m, 120) for part in disk.get("parts") or [] for m in part.get("mounts") or []})})
        places = [{"id": p.get("id"), "name": plain(p.get("name"), 60), "total_bytes": p.get("total"), "free_bytes": p.get("free"),
                   "keep_free_gb": p.get("min_free_gb")} for p in reply.get("places") or []]
        away = [{"name": plain(d.get("name"), 60), "connected": d.get("connected"), "mounted": d.get("mounted")}
                for d in reply.get("drives") or []]
        return {"disks": disks, "places": places, "drives": away}

    def jobs(self):
        return {"jobs": [self._job_text(j) for j in self._read(["list"], timeout=30).get("jobs") or []]}

    def events(self):
        """What has happened, when this Warden has a timeline; else it says that it has none."""
        for address in EVENT_ADDRESSES:
            func = api_areas.GET.get(address)
            if func:
                payload, status = api_areas.call(func, {})
                if status != 200 or not payload.get("ok"):
                    raise Refusal(503, "unavailable", self.told(payload.get("error")))
                rows = payload.get("events")
                return {"available": True, "events": self._cleaned(rows[:100] if isinstance(rows, list) else [])}
        return {"available": False, "events": []}

    def _cleaned(self, value, depth=0):
        if isinstance(value, str):
            return plain(value, 500)
        if isinstance(value, list) and depth < 5:
            return [self._cleaned(v, depth + 1) for v in value]
        if isinstance(value, dict) and depth < 5:
            return {str(k)[:60]: self._cleaned(v, depth + 1) for k, v in value.items()
                    if not re.search(r"(?i)password|secret|token|cookie|hash", str(k))}
        return value if isinstance(value, (int, float, bool)) else None

    # ---------- status ----------
    def _fact(self, name):
        try:
            return self.facts[name]()
        except Exception:  # noqa: BLE001 - a fact that cannot be read is left unknown
            return None

    def status(self):
        reply = machine.overview()
        out = {"name": plain(self.conf.get("KIOSK_NAME") or "Kiosk", 60), "version": self._fact("version"), "api": 1,
               "time": int(time.time()), "uptime_seconds": self._fact("uptime"), "level": self.level,
               "machine_part": bool(reply.get("ok")), "disk": None, "standby": None, "memory": None,
               "keys_may_change_things": False, "why_not": None}
        if reply.get("ok"):
            disk = reply.get("disk") or {}
            out["disk"] = {"total_bytes": disk.get("total"), "free_bytes": disk.get("free")}
        try:
            reserve = self.reserve_from(reply)
        except Refusal:
            reserve = None
        out["why_not"] = self.quiet_reason(reserve)
        out["keys_may_change_things"] = out["why_not"] is None
        if reserve:
            states = [i.get("running") for i in reserve.get("items") or []]
            out["standby"] = {"configured": reserve.get("configured"), "ready": reserve.get("ready"),
                              "running": True if True in states else None if None in states else False,
                              "main_server": (reserve.get("main") or {}).get("state") or "unknown"}
        budget = machine.helper(["budget"], timeout=30)
        if budget.get("ok"):
            out["memory"] = {k: budget.get(k) for k in ("total_mb", "free_mb", "apps_mb", "vms_mb", "reserve_mb")}
        return out

    # ---------- things that change something ----------
    def act(self, kind, ident, verb):
        """kind: "app" or "machine". Raises Refusal; returns {"message", "job"}."""
        verbs = APP_VERBS if kind == "app" else MACHINE_VERBS
        if verb not in verbs:
            raise Refusal(404, "not_found", self.say("Den handling findes ikke.", "There is no such action."))
        if not apikeys.allows(self.level, verbs[verb]):
            raise Refusal(403, "not_allowed", self.say("Nøglen må ikke gøre det.", "The key is not allowed to do that."))
        if not isinstance(ident, str) or not ID.fullmatch(ident):
            raise Refusal(404, "not_found", self.say("Den findes ikke.", "It does not exist."))
        try:
            reserve = self.reserve()
        except Refusal:
            reserve = None  # not knowing is a reason to wait, too
        reason = self.quiet_reason(reserve)
        if reason:
            raise Refusal(409, "standby", reason + " " + self.say("Imens kan der kun læses. Prøv igen senere.",
                                                                  "Meanwhile things can only be read. Try again later."))
        if kind == "app":
            row = self.app(ident, {i.get("id") for i in reserve.get("items") or []})
            if verb not in row["can"]:
                raise Refusal(403, "not_allowed", row["why_not"])
            if row["job"]:
                raise Refusal(409, "busy", self.say("Appen er i gang med noget andet. Vent, til det er færdigt.",
                                                    "The app is busy with something else. Wait until it is done."))
            args = ["stack" if row["kind"] == "stack" else "app", verb, ident]
        else:
            row = next((m for m in self.machines()["machines"] if m["id"] == ident), None)
            if row is None:
                raise Refusal(404, "not_found", self.say("Maskinen findes ikke.", "The machine does not exist."))
            args = ["vms", verb, ident]
        reply = machine.helper(args, timeout=30 if verb in ("update", "backup") else 180)
        if not reply.get("ok"):
            raise Refusal(409, "refused", self.told(reply.get("error")))
        if reply.get("job"):
            message = self.say("Sat i gang. Følg jobbet for at se, hvordan det går.", "Started. Follow the job to see how it goes.")
        else:
            message = self.told(reply.get("note")) or self.say("Det er gjort.", "Done.")
        return {"message": message, "job": reply.get("job"), "name": row["name"]}

    # ---------- problems, in plain words ----------
    def look(self):
        """Reads everything once: (facts, problems [(level, text)], unread [text])."""
        facts, problems, unread = {}, [], []

        def read(name, func, what):
            try:
                facts[name] = func()
            except Refusal:
                unread.append(what)
                facts[name] = None

        server = machine.overview()
        facts["server"] = server if server.get("ok") else None
        if not server.get("ok"):
            unread.append(self.say("maskinens tjenester, jobs og plads", "the machine's services, jobs and space"))
        read("reserve", lambda: self.reserve_from(server), self.say("reserven", "the standby"))
        reserve = facts["reserve"]
        reserved = {i.get("id") for i in reserve.get("items") or []} if reserve else None
        read("apps", lambda: self.apps(reserved), self.say("apps", "the apps"))
        read("machines", self.machines, self.say("de virtuelle maskiner", "the virtual machines"))
        read("drives", self.drives, self.say("drevene", "the drives"))
        add = lambda level, danish, english: problems.append((level, self.say(danish, english)))

        if reserve and reserve.get("configured"):
            if reserve.get("danger"):
                add("bad", "Hovedserveren svarer, mens reserven kører. Stop reserven på siden Reserve.",
                    "The main server answers while the standby runs. Stop the standby on the Standby page.")
            main = (reserve.get("main") or {}).get("state")
            if main == "down":
                add("bad", "Hovedserveren er nede.", "The main server is down.")
            elif main != "up":
                add("warn", "Det vides ikke, om hovedserveren kører.", "It is not known whether the main server is running.")
            run = reserve.get("run") or {}
            if run.get("state") in ("failed", "interrupted"):
                text = self.told(run.get("error"))
                add("warn", f"Reservens seneste kørsel lykkedes ikke. {text}", f"The standby's last run did not succeed. {text}")
            for item in reserve.get("items") or []:
                for row in item.get("problems") or []:
                    if row.get("level") != "note":
                        name, text = plain(item.get("name"), 60), self.told(row.get("text"), 200)
                        add("warn", f"Reserven, {name}: {text}", f"Standby, {name}: {text}")
        elif reserve and reserve.get("configured") is None:
            unread.append(self.say("om reserven er sat op", "whether the standby is set up"))

        if facts["apps"]:
            if facts["apps"].get("docker") is False:
                add("bad", "Docker svarer ikke, så apps kan ikke ses.", "Docker does not answer, so the apps cannot be seen.")
            for app in facts["apps"]["apps"]:
                name, ident, state = app["name"], app["id"], app["state"]
                if app["standby"]:
                    continue  # the standby's own parts are meant to be stopped
                if state in BROKEN_STATES:
                    danish, english = BROKEN_STATES[state]
                    add("bad", f"Appen {name} ({ident}) {danish}.", f"The app {name} ({ident}) {english}.")
                elif state == "unknown":
                    add("warn", f"Appen {name} ({ident}) har en ukendt tilstand.", f"The state of the app {name} ({ident}) is unknown.")
                elif state != "running":
                    add("info", f"Appen {name} ({ident}) er stoppet.", f"The app {name} ({ident}) is stopped.")
                if app["update_available"]:
                    add("info", f"Der er en opdatering til {name} ({ident}).", f"There is an update for {name} ({ident}).")

        if facts["machines"]:
            if facts["machines"]["problem"] and facts["machines"]["installed"]:
                problems.append(("bad", facts["machines"]["problem"]))
            for m in facts["machines"]["machines"]:
                if m["warning"]:
                    problems.append(("warn", f"{m['name']}: {m['warning']}"))
                if m["state"] == "unknown":
                    add("warn", f"Maskinen {m['name']} har en ukendt tilstand.", f"The state of the machine {m['name']} is unknown.")
                elif m["state"] == "paused":
                    add("warn", f"Maskinen {m['name']} står på pause.", f"The machine {m['name']} is paused.")

        if facts["drives"]:
            for disk in facts["drives"]["disks"]:
                name = disk["model"] or disk["name"]
                if disk["health"] == "fail":
                    add("bad", f"Disken {name} melder fejl. Tag en kopi af det, der ligger på den.",
                        f"The disk {name} reports failures. Copy what is on it.")
                elif disk["health"] == "warn":
                    add("warn", f"Disken {name} viser tegn på slid eller varme.", f"The disk {name} shows signs of wear or heat.")
                elif disk["health"] == "unknown":
                    add("info", f"Disken {name} har ukendt helbred.", f"The health of the disk {name} is unknown.")
            for place in facts["drives"]["places"]:
                free, keep = place["free_bytes"], place["keep_free_gb"]
                if free is None:
                    add("warn", f"Stedet {place['name']} kan ikke måles. Er drevet sat i?",
                        f"The place {place['name']} cannot be measured. Is the drive connected?")
                elif isinstance(keep, (int, float)) and free < keep * 1e9:
                    add("bad", f"{place['name']} er næsten fuld: {gb(free)} ledig.", f"{place['name']} is almost full: {gb(free)} free.")
            for drive in facts["drives"]["drives"]:
                if drive["mounted"] is False:
                    add("warn", f"Drevet {drive['name']} er ikke monteret.", f"The drive {drive['name']} is not mounted.")

        if facts["server"]:
            services = [*(facts["server"].get("services") or []), *(facts["server"].get("user_services") or [])]
            for row in services:
                if row.get("active") == "failed":
                    name = plain(row.get("name") or row.get("unit"), 60)
                    add("bad", f"Tjenesten {name} er gået i fejl.", f"The service {name} has failed.")
            day = time.time() - 86400
            for job in facts["server"].get("jobs") or []:
                when = job.get("finished") or job.get("started")
                if job.get("state") == "failed" and (not isinstance(when, (int, float)) or when >= day):
                    row = self._job_text(job)
                    error = row["error"] or self.say("ingen forklaring", "no explanation")
                    add("warn", f"Jobbet {row['what']} for {row['app']} fejlede: {error}",
                        f"The job {row['what']} for {row['app']} failed: {error}")
        order = {"bad": 0, "warn": 1, "info": 2}
        return facts, sorted(problems, key=lambda p: order[p[0]]), unread

    def problem_text(self, problems, unread):
        words = {"bad": self.say("Fejl", "Failure"), "warn": self.say("Pas på", "Warning"), "info": self.say("Til orientering", "Note")}
        lines = [f"- {words[level]}: {text}" for level, text in problems]
        if not lines:
            lines = [self.say("Ingen problemer i det, der kunne læses.", "No problems in what could be read.")]
        if unread:
            lines.append(self.say("Kunne ikke læses (det vides altså ikke): ", "Could not be read (so it is not known): ") + ", ".join(unread) + ".")
        return "\n".join(lines)

    def overview_text(self):
        facts, problems, unread = self.look()
        unknown = self.say("ukendt", "unknown")
        lines = [f"{plain(self.conf.get('KIOSK_NAME') or 'Kiosk', 60)} (Kiosk Warden {self._fact('version') or unknown})"]
        uptime = self._fact("uptime")
        if isinstance(uptime, (int, float)):
            days, hours = int(uptime // 86400), int(uptime % 86400 // 3600)
            lines.append(self.say(f"Har kørt i {days} dage og {hours} timer.", f"Up for {days} days and {hours} hours."))
        for name, key, danish, english in (("apps", "apps", "Apps", "Apps"), ("machines", "machines", "Maskiner", "Machines")):
            if facts[name] is None or name == "apps" and facts[name].get("docker") is False:
                lines.append(self.say(f"{danish}: {unknown}.", f"{english}: {unknown}."))
                continue
            rows = [r for r in facts[name][key] if not r.get("standby")]
            up = sum(1 for r in rows if r["state"] == "running")
            lines.append(self.say(f"{danish}: {up} af {len(rows)} kører.", f"{english}: {up} of {len(rows)} running."))
        disk = (facts["server"] or {}).get("disk") or {}
        if disk.get("free") is not None and disk.get("total") is not None:
            lines.append(self.say(f"Systemdisken: {gb(disk['free'])} ledig af {gb(disk['total'])}.",
                                  f"System disk: {gb(disk['free'])} free of {gb(disk['total'])}."))
        else:
            lines.append(self.say(f"Ledig plads: {unknown}.", f"Free space: {unknown}."))
        reserve = facts["reserve"]
        if reserve is None or reserve.get("configured") is None:
            lines.append(self.say(f"Reserven: {unknown}.", f"Standby: {unknown}."))
        elif not reserve.get("configured"):
            lines.append(self.say("Reserven er ikke sat op.", "No standby is set up."))
        else:
            states = [i.get("running") for i in reserve.get("items") or []]
            running = self.say("kører", "running") if True in states else unknown if None in states else self.say("kører ikke", "not running")
            ready = {True: self.say("klar", "ready"), False: self.say("ikke klar", "not ready")}.get(reserve.get("ready"), unknown)
            main = {"up": self.say("svarer", "answers"), "down": self.say("er nede", "is down")}.get((reserve.get("main") or {}).get("state"), unknown)
            lines.append(self.say(f"Reserven: {ready}, {running}. Hovedserveren: {main}.", f"Standby: {ready}, {running}. Main server: {main}."))
        reason = self.quiet_reason(reserve)
        if self.level == "read":
            lines.append(self.say("Denne nøgle kan kun læse.", "This key can only read."))
        elif reason:
            lines.append(self.say("Lige nu kan der kun læses: ", "Right now things can only be read: ") + reason)
        lines += ["", self.say("Problemer:", "Problems:"), self.problem_text(problems, unread)]
        return "\n".join(lines)
