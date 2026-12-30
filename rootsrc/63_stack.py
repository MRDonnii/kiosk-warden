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
