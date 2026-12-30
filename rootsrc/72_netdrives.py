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
