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
