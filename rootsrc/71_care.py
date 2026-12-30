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
