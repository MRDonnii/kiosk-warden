# Shared folders (Samba) and the users who may open them. Warden owns one file that smb.conf includes; nothing else of
# Samba's setup is changed. Passwords only ever travel on standard input. Removing a share never deletes its files.
#
# For other modules: share_gid() (the group of the shared files), share_setup(conf) (after installing Samba),
# share_folders(conf) (the folders that are shared now) and share_uses(conf, path) (names of shares below a folder).
SHARE_STATE = "/etc/kiosk-warden/shares.json"
SHARE_SMB_CONF = "/etc/samba/smb.conf"
SHARE_OWN_CONF = "/etc/samba/kiosk-warden.conf"
SHARE_MAP = "/etc/samba/kiosk-warden.users"
SHARE_WSDD = ("wsdd-server.service", "wsdd.service")
SHARE_UNITS = "/etc/systemd/system"
SHARE_NET = "/sys/class/net"
SHARE_PREFIX = "kw-"
SHARE_MARK = "Kiosk Warden share user"
SHARE_TRASH = "Papirkurv"
SHARE_USER = re.compile(r"[a-z][a-z0-9_-]{0,27}")
SHARE_RESERVED_USERS = ("app", "apps", "disk", "feature", "files", "guest", "nobody", "root", "share", "store", "vm", "vms")
SHARE_RESERVED_NAMES = ("admin$", "global", "homes", "ipc$", "print$", "printers")
SHARE_PRIVATE = "127.0.0.0/8 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 ::1 fe80::/10 fc00::/7"
SHARE_TOPS = ("delt", "filer")  # the only folders that may be shared on a disk Warden also uses for other things
SHARE_MAX = 64
SHARE_MAX_USERS = 64
SHARE_WATCH_UNIT = "kiosk-warden-share-watch"
SHARE_NOT_INSTALLED = "Delte mapper er ikke installeret endnu. Tryk Installér under Funktioner."
SHARE_BROKEN = "Indstillingerne for delte mapper kan ikke læses. Ret eller slet /etc/kiosk-warden/shares.json."
SHARE_BUSY = "Delte mapper er i gang med noget andet. Vent lidt, og prøv igen."
SHARE_UNKNOWN = "Den delte mappe findes ikke."
SHARE_NO_USER = "Brugeren findes ikke."
SHARE_REFUSED_CONF = "Samba afviste den nye opsætning, så den gamle bruges stadig."
SHARE_NO_SMB_CONF = "Sambas opsætning mangler. Installér delte mapper igen."
SHARE_NO_RELOAD = "Ændringen er gemt, men Samba kunne ikke genindlæse den. Genstart maskinen, hvis den ikke virker."
SHARE_ONLY_READ = "Drevet lader kun delingsbrugerne læse, så ingen kan skrive i mappen endnu. Tag drevet i brug igen under Drev."
SHARE_WHY = {
    "ok": "", "full": "Disken er næsten fuld, så mappen kan kun læses lige nu. Ryd op på stedet.",
    "nodrive": "Stedet kan ikke bruges. Er drevet sat i?", "missing": "Mappen findes ikke på disken.",
    "link": "Mappen er blevet til en genvej, så den deles ikke.",
    "empty": "Ingen har adgang. Vælg en bruger, ellers deles mappen ikke.",
}


def share_account(login):
    try:
        return pwd.getpwnam(login)
    except KeyError:
        return None


def share_installed():
    return all(shutil.which(name, path=ENV["PATH"]) for name in ("smbd", "testparm", "smbpasswd", "pdbedit"))


def share_need_samba():
    if not share_installed():
        raise Refused(SHARE_NOT_INSTALLED)


@contextlib.contextmanager
def share_lock(wait=30):
    with Lock("share-conf", wait) as lock:
        if not lock.got:
            raise Refused(SHARE_BUSY)
        yield


def share_write(path, data, mode):
    """In one step, and nothing is left behind when the disk is full. An existing file keeps its mode and owner."""
    folder = os.path.dirname(path)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    try:
        old = os.stat(path)
    except FileNotFoundError:
        old = None
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            if old:
                os.fchown(fh.fileno(), old.st_uid, old.st_gid)
            os.fchmod(fh.fileno(), stat.S_IMODE(old.st_mode) if old else mode)
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
    dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def share_bytes(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


# ---- names, folders and the saved state

def share_name(value):
    if not isinstance(value, str) or not 0 < len(value) <= 40 or not value[0].isalnum() or value != value.rstrip() \
            or not all(c.isalnum() or c in " _-" for c in value):
        raise Refused("Delingens navn må være højst 40 bogstaver, tal, mellemrum, - og _, og skal starte med et bogstav eller tal.")
    if share_key(value) in SHARE_RESERVED_NAMES:
        raise Refused("Det navn bruger Samba selv. Vælg et andet.")
    return value


def share_key(name):
    """Samba compares names without case and without spaces."""
    return "".join(str(name).split()).casefold()


def share_part(part):
    return 0 < len(part) <= 64 and part == part.strip() and not part.startswith(".") and part.casefold() != "lost+found" \
        and all(c.isalnum() or c in " _-.@+(),&!" for c in part)


def share_parts(folder):
    """["delt", "Film"] from "delt/Film"; [] is the whole drive, written "/"."""
    if folder == "/":
        return []
    parts = folder.split("/") if isinstance(folder, str) else []
    if not parts or len(folder) > 200 or len(parts) > 6 or not all(share_part(p) for p in parts):
        raise Refused("Mappens navn er ikke gyldigt.")
    return parts


def share_login_name(value):
    if not isinstance(value, str) or not SHARE_USER.fullmatch(value) or value.startswith(SHARE_PREFIX):
        raise Refused("Brugernavnet skal være små bogstaver a-z, tal, - og _, starte med et bogstav og være højst 28 tegn.")
    if value in SHARE_RESERVED_USERS:
        raise Refused("Det brugernavn er optaget. Vælg et andet.")
    return value


def share_password(value):
    bad = "Adgangskoden skal være 8 til 127 tegn uden linjeskift."
    if not isinstance(value, str) or not 8 <= len(value) <= 127 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise Refused(bad)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise Refused(bad) from None
    return value


def share_state():
    """Raises when the file is there but cannot be used, so a damaged file is never taken for "nothing is shared"."""
    if not os.path.lexists(SHARE_STATE):
        return {"v": 1, "users": {}, "shares": {}}
    data = trusted_json(SHARE_STATE)
    try:
        users, shares = data["users"], data["shares"]
        if data["v"] != 1:
            raise ValueError
        for name, row in users.items():
            share_login_name(name)
            if not isinstance(row["enabled"], bool):
                raise ValueError
        for key, row in shares.items():
            share_parts(row["folder"])
            if share_key(share_name(row["name"])) != key or not APP_ID.fullmatch(row["place"]) \
                    or row["guest"] not in ("", "read", "write") \
                    or not all(SHARE_USER.fullmatch(u) for u in row["read"] + row["write"]) \
                    or not all(isinstance(row[k], bool) for k in ("time_machine", "recycle")):
                raise ValueError
            whole_number(row["tm_gb"], 0, 1_000_000, "tm_gb")
    except (KeyError, TypeError, ValueError, AttributeError, Refused):
        raise Refused(SHARE_BROKEN) from None
    return data


def share_save(state):
    share_write(SHARE_STATE, (json.dumps(state, ensure_ascii=False, indent=1) + "\n").encode("utf-8"), 0o600)


def share_place(conf, row):
    return next((p for p in conf["places"] if p["id"] == row["place"]), None)


def share_path(place_path, folder):
    return os.path.join(place_path, *share_parts(folder))


def share_is_drive(place):
    return path_inside(place["path"], DRIVES)


def share_warden_folders():
    """Top folders Warden keeps its own things in: never shared as part of a whole drive."""
    return set(PLACE_OWN) | app_ids()


def share_folders(conf):
    """[{name, place, folder, path, time_machine}] for the shares that are on the network now."""
    state = share_state()
    status = share_statuses(conf, state, set())
    return [{"name": row["name"], "place": row["place"], "folder": row["folder"], "path": status[key][1],
             "time_machine": row["time_machine"]}
            for key, row in sorted(state["shares"].items()) if status[key][0] in ("ok", "full")]


def share_uses(conf, path):
    """Names of the shares on or below a folder, also when its drive is not there."""
    where = {p["id"]: p["path"] for p in conf["bad_places"] + conf["places"] if p.get("path")}
    return [row["name"] for row in share_state()["shares"].values()
            if row["place"] in where and path_inside(share_path(where[row["place"]], row["folder"]), path)]


# ---- what each share is right now, and the Samba file

def share_status(conf, row, was_full):
    """(state, path or None)"""
    place = share_place(conf, row)
    if not place:
        return "nodrive", None
    path = share_path(place["path"], row["folder"])
    if not os.path.lexists(path):
        return "missing", path
    if os.path.realpath(path) != path or not os.path.isdir(path) or protected_path(path):
        return "link", path
    if not (row["read"] or row["write"] or row["guest"]):
        return "empty", path
    try:
        free = free_gb(path)
    except OSError:  # a drive on its way out
        return "missing", path
    # One GB of slack before it opens again, so it does not flap.
    if free < place["min_free_gb"] + (1 if was_full else 0):
        return "full", path
    return "ok", path


def share_statuses(conf, state, was_full):
    return {key: share_status(conf, row, key in was_full) for key, row in state["shares"].items()}


def share_was_full(text):
    return set(re.findall(r"^# kw-full: (.+)$", text, re.M))


def share_current_full():
    return share_was_full((share_bytes(SHARE_OWN_CONF) or b"").decode("utf-8", "replace"))


def share_xattr(path):
    """Whether the filesystem stores extended attributes (exFAT does not). Only reads, so idle drives stay idle."""
    try:
        os.getxattr(path, "user.kiosk_warden")
    except OSError as exc:
        return exc.errno != errno.ENOTSUP
    return True


def share_foreign(main):
    """(names of the sections in smb.conf itself, whether it has its own username map)."""
    names = {share_key(n) for n in re.findall(r"^[ \t]*\[([^\]\n]+)\]", main, re.M)}
    return names, bool(re.search(r"^[ \t]*username[ \t]*map[ \t]*=[ \t]*(?!%s[ \t]*$)\S" % re.escape(SHARE_MAP), main, re.M))


def share_logins(state, own_map):
    """{user: the name typed at the computer}. The short name only when no account of the machine has it."""
    return {name: name if not own_map and share_account(name) is None else SHARE_PREFIX + name for name in state["users"]}


def share_section(row, key, state_word, path):
    users = sorted(set(row["read"]) | set(row["write"]))
    names = lambda rows: " ".join(SHARE_PREFIX + u for u in sorted(rows))
    full, guest = state_word == "full", row["guest"]
    xattr = share_xattr(path)
    vfs = ["fruit", "streams_xattr"] if xattr else []
    trash = row["recycle"] and not row["time_machine"]
    vfs += ["recycle"] if trash else []
    lines = [f"[{row['name']}]", f"   path = {path}", "   browseable = yes",
             f"   read only = {'no' if guest == 'write' and not full else 'yes'}",
             f"   guest ok = {'yes' if guest else 'no'}"]
    if users and not guest:  # without "valid users" everyone could get in, so such a share is left out in share_status
        lines.append(f"   valid users = {names(users)}")
    if row["write"] and not full:
        lines.append(f"   write list = {names(row['write'])}")
    if row["read"] and guest == "write":  # also when guests may write, these may only read
        lines.append(f"   read list = {names(row['read'])}")
    lines += [f"   force group = {SHARE_GROUP}", "   create mask = 0660", "   force create mode = 0660",
              "   directory mask = 2770", "   force directory mode = 2770", "   wide links = no"]
    if vfs:
        lines.append(f"   vfs objects = {' '.join(vfs)}")
    if not xattr:
        lines += ["   ea support = no", "   store dos attributes = no"]
    veto = sorted(f for f in share_warden_folders() if os.path.isdir(os.path.join(path, f))) if row["folder"] == "/" else []
    if veto:
        lines += [f"   veto files = /{'/'.join(veto)}/", "   delete veto files = no"]
    if trash:
        lines += [f"   recycle:repository = {SHARE_TRASH}", "   recycle:keeptree = yes", "   recycle:versions = yes",
                  "   recycle:touch_mtime = yes", "   recycle:directory_mode = 2770", "   recycle:subdir_mode = 2770",
                  "   recycle:exclude = *.tmp *.temp ~$* .DS_Store ._*"]
    if row["time_machine"]:
        lines += ["   fruit:time machine = yes", f"   fruit:time machine max size = {row['tm_gb']}G",
                  "   durable handles = yes", "   kernel oplocks = no", "   kernel share modes = no",
                  "   posix locking = no", "   inherit acls = yes"]
    if full:
        lines.append(f"# kw-full: {key}")
    return "\n".join(lines) + "\n"


def share_render(conf, state, main, was_full):
    """(the text of Warden's file, the text of the username map)."""
    foreign, own_map = share_foreign(main)
    status = share_statuses(conf, state, was_full)
    shown = [(key, row) for key, row in sorted(state["shares"].items()) if status[key][0] in ("ok", "full")]
    logins = share_logins(state, own_map)
    mapped = "".join(f"!{SHARE_PREFIX}{u} = {u}\n" for u, login in sorted(logins.items()) if login == u)
    lines = [
        "# Written by Kiosk Warden. Changes here are overwritten.", "[global]",
        "   server role = standalone server", "   security = user",
        f"   map to guest = {'Bad User' if any(row['guest'] for _, row in shown) else 'Never'}",
        f"   restrict anonymous = {0 if any(row['guest'] for _, row in shown) else 2}",  # no list of shares without a login
        "   guest account = nobody", "   server min protocol = SMB3_00", "   ntlm auth = ntlmv2-only",
        f"   hosts allow = {SHARE_PRIVATE}", "   hosts deny = ALL",
        "   disable netbios = yes", "   smb ports = 445",
        "   load printers = no", "   printing = bsd", "   printcap name = /dev/null", "   disable spoolss = yes",
        "   usershare max shares = 0", "   usershare allow guests = no",
        "   unix password sync = no", "   pam password change = no",
        "   obey pam restrictions = no",  # Ubuntu's PAM session sets umask 022: nobody else could change a user's new files
        "   allow insecure wide links = no",
        "   fruit:aapl = yes", "   fruit:model = MacSamba", "   fruit:nfs_aces = no",
        "   fruit:posix_rename = yes", "   fruit:veto_appledouble = no", "   fruit:delete_empty_adfiles = yes",
        "   fruit:wipe_intentionally_left_blank_rfork = yes"]
    if not own_map:
        lines.append(f"   username map = {SHARE_MAP}")
    text = "\n".join(lines) + "\n"
    for name in ("homes", "printers", "print$"):  # smb.conf's own; they stay in the file but are not offered
        if share_key(name) in foreign:
            text += f"\n[{name}]\n   available = no\n   browseable = no\n"
    for key, row in shown:
        text += "\n" + share_section(row, key, *status[key])
    return text, mapped


def share_sections(text):
    """{name: lines} of the sections in Warden's file."""
    found = {}
    for block in re.split(r"^(?=\[)", text, flags=re.M)[1:]:
        found[block[1:block.find("]")]] = block.strip()
    return found


def share_testparm(path):
    code, out = run(["testparm", "-s", "--suppress-prompt", path], timeout=30)
    return code == 0, out


def share_close(names):
    for name in sorted(names):
        run(["smbcontrol", "smbd", "close-share", name], timeout=20)


def share_apply(conf, state):
    """Makes Samba match the state. The old setup stays when anything goes wrong. Returns a warning or None."""
    main = share_bytes(SHARE_SMB_CONF)
    if main is None:
        raise Refused(SHARE_NO_SMB_CONF)
    main_text = main.decode("utf-8", "surrogateescape")
    old = (share_bytes(SHARE_OWN_CONF) or b"").decode("utf-8", "replace")
    text, mapped = share_render(conf, state, main_text, share_was_full(old))
    line = f"include = {SHARE_OWN_CONF}"
    included = re.search(r"^[ \t]*include[ \t]*=[ \t]*%s[ \t]*$" % re.escape(SHARE_OWN_CONF), main_text, re.M)
    if text == old and included and (share_bytes(SHARE_MAP) or b"") == mapped.encode():
        return None
    new = main_text if included else main_text.rstrip("\n") + f"\n\n# Kiosk Warden\n{line}\n"
    real_main = os.path.realpath(SHARE_SMB_CONF)
    candidate = SHARE_OWN_CONF + ".new"
    trial = os.path.join(os.path.dirname(SHARE_OWN_CONF), ".kiosk-warden-test.conf")
    try:
        share_write(candidate, text.encode("utf-8"), 0o644)
        os.chmod(candidate, 0o644)
        tried = re.sub(r"^([ \t]*include[ \t]*=[ \t]*)%s[ \t]*$" % re.escape(SHARE_OWN_CONF),
                       lambda m: m.group(1) + candidate, new, flags=re.M)
        share_write(trial, tried.encode("utf-8", "surrogateescape"), 0o600)
        # Warden's file alone shows mistakes of its own (testparm only warns about them); together with smb.conf it
        # must be a setup Samba accepts.
        own = share_testparm(candidate)[1]
        good, out = share_testparm(trial)
        if not good or re.search(r"unknown parameter|ignoring invalid|badly formed", own, re.I):
            print(own[-2000:], out[-2000:], file=sys.stderr)
            raise Refused(SHARE_REFUSED_CONF)
        share_write(SHARE_MAP, mapped.encode("utf-8"), 0o644)
        os.chmod(SHARE_MAP, 0o644)
        os.replace(candidate, SHARE_OWN_CONF)
        if not included:
            backup = real_main + ".before-kiosk-warden"
            if not os.path.lexists(backup):
                share_write(backup, main, stat.S_IMODE(os.stat(real_main).st_mode))
            share_write(real_main, new.encode("utf-8", "surrogateescape"), 0o644)
    finally:
        for path in (candidate, trial):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path)
    before, after = share_sections(old), share_sections(text)
    announced = [sorted(n for n, block in rows.items() if "fruit:time machine = yes" in block) for rows in (before, after)]
    code = 0  # a server that is not running reads the new file when it starts
    if share_running():  # Samba only tells the Macs about its Time Machine folders when it starts
        code, _ = run(["systemctl", "reload-or-restart" if announced[0] == announced[1] else "restart", "smbd.service"], timeout=60)
    share_close(name for name, block in before.items() if after.get(name) != block and name not in ("global", "homes", "printers", "print$"))
    return SHARE_NO_RELOAD if code else None


def share_running():
    return not run(["systemctl", "is-active", "--quiet", "smbd.service"], timeout=30)[0]


def share_cards():
    """The network cards with the machine's own addresses: real ones, or the bridge or bond a real one is part of.
    Never Docker's bridges, which only hold the containers' ends."""
    def has(name, what):
        return os.path.lexists(os.path.join(SHARE_NET, name, what))

    try:
        names = [n for n in sorted(os.listdir(SHARE_NET)) if re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", n)]
    except OSError:
        return []
    real = {n for n in names if has(n, "device")}
    for _ in range(2):  # a bridge on top of a bond
        real |= {n for n in names if (has(n, "bridge") or has(n, "bonding")) and any(has(n, "lower_" + r) for r in real)}
    return [n for n in names if n in real and not has(n, "master")]


def share_discovery():
    """wsdd under the name this Ubuntu gives it, and only on the machine's real network cards: by default it also opens a
    port on every Docker network."""
    run(["systemctl", "unmask", *SHARE_WSDD], timeout=60)
    for unit in SHARE_WSDD:
        show = unit_show(unit)
        if show.get("LoadState") != "loaded":
            continue
        cards = share_cards()
        folder = os.path.join(SHARE_UNITS, unit + ".d")
        text = "# Written by Kiosk Warden: only the machine's own network cards.\n[Service]\nExecStart=\n" \
               "ExecStart=/usr/bin/wsdd --shortlog --chroot=/run/wsdd " + " ".join(f"-i {c}" for c in cards) + "\n"
        path = os.path.join(folder, "kiosk-warden.conf")
        changed = bool(cards) and read_text(path) != text
        if changed:
            os.makedirs(folder, mode=0o755, exist_ok=True)
            os.chmod(folder, 0o755)
            atomic_write(path, text, 0o644)
            os.chmod(path, 0o644)  # the helper's umask hides it
            run(["systemctl", "daemon-reload"], timeout=60)
        run(["systemctl", "enable", unit], timeout=60)
        run(["systemctl", "restart" if changed else "start", unit], timeout=60)
        return


def share_services():
    """Lets the servers run, only ever after Warden's setup is in place (the installer leaves them masked).
    Returns a warning or None. wsdd only makes the machine show up in Windows, so it may fail."""
    run(["systemctl", "unmask", "smbd.service"], timeout=60)
    code, _ = run(["systemctl", "enable", "--now", "smbd.service"], timeout=60)
    share_discovery()
    return "Samba kunne ikke startes. Se systemets log." if code else None


def share_watch_start():
    """A timer that keeps the shares true to the disks: full, gone or back. Running already is fine."""
    run(["systemd-run", "--quiet", "--collect", f"--unit={SHARE_WATCH_UNIT}", "--on-active=60", "--on-unit-active=60",
         "--timer-property=AccuracySec=5", "--property=LogLevelMax=notice", HELPER, "share", "watch"], timeout=30)


def share_reply(warning, **extra):
    return {**extra, **({"warning": warning} if warning else {})}


def share_setup(conf):
    """Samba set up the way Warden wants it, and running. Also right after it is installed."""
    share_need_samba()
    with share_lock():
        state = share_state()
        share_gid()
        warning = share_apply(conf, state)
    run(["systemctl", "disable", "--now", "nmbd.service"], timeout=60)
    run(["systemctl", "disable", "--now", "samba-ad-dc.service"], timeout=60)
    failed = share_services()
    if state["shares"]:
        share_watch_start()
    return share_reply(failed or warning)


def share_after_feature(conf, name):
    """Sharing is ready as soon as it is installed; the page's setup button stays for when this did not work."""
    if name == "shares":
        share_setup(conf)


def share_watch(conf):
    if not share_installed():
        return {"changed": False}
    with share_lock(5):
        state = share_state()
        if not state["shares"] and not os.path.exists(SHARE_OWN_CONF):
            return {"changed": False}
        before = share_bytes(SHARE_OWN_CONF)
        share_apply(conf, state)
        return {"changed": before != share_bytes(SHARE_OWN_CONF)}


def share_at_boot(conf):
    if share_installed() and os.path.lexists(SHARE_STATE):
        share_watch(conf)
        share_discovery()  # a network card may have a new name since the last start
        share_watch_start()


def share_drive_back(conf, _mountpoint):
    if share_installed() and os.path.lexists(SHARE_STATE):
        share_watch(conf)


# ---- shares

def share_ip():
    """The address on the home network, for computers that cannot use the name."""
    code, out = run(["ip", "-j", "-4", "route", "get", "1.1.1.1"], timeout=10, merge=False)
    try:
        return str(ipaddress.IPv4Address(json.loads(out)[0]["prefsrc"])) if not code else ""
    except (ValueError, KeyError, IndexError, TypeError):
        return ""


def share_addresses(ip, name=""):
    host = socket.gethostname().split(".")[0].lower()
    tail = "/" + urllib.parse.quote(name) if name else ""
    win = "\\" + name if name else ""
    return {"mac": f"smb://{host}.local{tail}", "windows": f"\\\\{host.upper()}{win}",
            "mac_ip": f"smb://{ip}{tail}" if ip else "", "windows_ip": f"\\\\{ip}{win}" if ip else ""}


def share_open(info, gid):
    """Whether members of kw-share can open what has this stat, and change it."""
    need = 0o7 if stat.S_ISDIR(info.st_mode) else 0o6
    bits = (info.st_mode >> 3 if info.st_gid == gid else info.st_mode) & need
    return bits == need


def share_writable(path, gid):
    try:
        return share_open(os.stat(path), gid)
    except OSError:
        return False


def share_needs_rights(path, gid):
    try:
        if not share_open(os.stat(path), gid):
            return True
        with os.scandir(path) as entries:
            for number_, entry in enumerate(entries):
                if number_ >= 200:
                    break
                if entry.name.startswith(".") or entry.name in share_warden_folders() or entry.name == "lost+found" \
                        or entry.is_symlink():
                    continue
                if not share_open(entry.stat(follow_symlinks=False), gid):
                    return True
    except OSError:
        pass
    return False


def share_view(conf, row, status, gid, ip):
    state_word, path = status
    place = share_place(conf, row)
    view = {k: row[k] for k in ("name", "place", "folder", "read", "write", "guest", "time_machine", "tm_gb", "recycle")}
    view.update(path=path, place_name=place["name"] if place else row["place"], state=state_word, why=SHARE_WHY[state_word],
                needs_rights=state_word in ("ok", "full") and share_needs_rights(path, gid),
                writable=state_word == "ok" and share_writable(path, gid),
                **share_addresses(ip, row["name"]))
    return view


def share_overview(conf):
    try:
        state, broken = share_state(), ""
    except Refused as exc:
        state, broken = {"users": {}, "shares": {}}, str(exc)
    installed = share_installed()
    gid = share_gid(create=False)
    status = share_statuses(conf, state, share_current_full())
    ip = share_ip()
    main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
    logins = share_logins(state, share_foreign(main)[1])
    known = set()
    if installed:
        code, out = run(["pdbedit", "-L"], timeout=30, merge=False)
        known = {line.split(":")[0] for line in out.splitlines()} if not code else set()
    users = [{"name": name, "account": SHARE_PREFIX + name, "login": logins[name], "enabled": row["enabled"],
              "password_set": SHARE_PREFIX + name in known,
              "shares": sorted(s["name"] for s in state["shares"].values() if name in s["read"] + s["write"])}
             for name, row in sorted(state["users"].items())]
    places = []
    for place in conf["places"]:
        why = "Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev." if place["id"] == "system" else ""
        try:
            free = round(free_gb(place["path"]), 1)
        except OSError:
            free = None
        places.append({"id": place["id"], "name": place["name"], "path": place["path"], "free_gb": free,
                       "min_free_gb": place["min_free_gb"], "drive": share_is_drive(place), "usable": not why, "why": why})
    running = installed and share_running()
    included = re.search(r"^[ \t]*include[ \t]*=[ \t]*%s[ \t]*$" % re.escape(SHARE_OWN_CONF), main, re.M)
    return {"installed": installed, "running": running, "ready": bool(running and included), "broken": broken, "server": share_addresses(ip),
            "trash": SHARE_TRASH, "places": places, "users": users,
            "shares": [share_view(conf, row, status[key], gid, ip) for key, row in sorted(state["shares"].items())]}


def share_trash_size(path):
    total, seen = 0, 0
    with contextlib.suppress(OSError):  # no trash folder yet
        for _top, _dirs, files, fd in os.fwalk(os.path.join(path, SHARE_TRASH), follow_symlinks=False):
            for name in files:
                seen += 1
                with contextlib.suppress(OSError):
                    total += os.stat(name, dir_fd=fd, follow_symlinks=False).st_size
            if seen > 100_000:
                break
    return total


def share_find(state, name):
    row = state["shares"].get(share_key(name)) if isinstance(name, str) else None
    if not row:
        raise Refused(SHARE_UNKNOWN)
    return row


def share_get(conf, raw):
    state = share_state()
    row = share_find(state, raw.get("name"))
    status = share_status(conf, row, share_key(row["name"]) in share_current_full())
    view = share_view(conf, row, status, share_gid(create=False), share_ip())
    if status[0] in ("ok", "full", "empty"):
        view["trash_bytes"] = share_trash_size(status[1])
    return {"share": view}


def share_access(raw, state, old=None):
    """Who may do what, from the request (missing fields keep what the share has)."""
    old = old or {"read": [], "write": [], "guest": "", "time_machine": False, "tm_gb": 0, "recycle": True}
    row = {k: raw.get(k, old[k]) for k in ("read", "write", "guest", "time_machine", "tm_gb", "recycle")}
    for key in ("read", "write"):
        if not isinstance(row[key], list) or len(row[key]) > SHARE_MAX_USERS or \
                not all(isinstance(u, str) and u in state["users"] for u in row[key]):
            raise Refused("Listen over brugere er ikke gyldig. Opret brugeren først.")
    row["write"] = sorted(set(row["write"]))
    row["read"] = sorted(set(row["read"]) - set(row["write"]))
    if row["guest"] not in ("", "read", "write"):
        raise Refused("Gæsteadgang skal være ingen, læse eller skrive.")
    if not isinstance(row["time_machine"], bool) or not isinstance(row["recycle"], bool):
        raise Refused("Time Machine og papirkurv skal være til eller fra.")
    if not (row["read"] or row["write"] or row["guest"]):
        raise Refused("Vælg mindst én bruger, eller tillad gæster.")
    if row["guest"] and row["guest"] != old["guest"] and raw.get("accept") is not True:
        raise Refused("Med gæsteadgang kan alle på netværket åbne mappen uden adgangskode. Bekræft, at du vil det.")
    if row["time_machine"]:
        if row["guest"] or not row["write"]:
            raise Refused("Time Machine kræver en bruger, der må skrive, og ingen gæsteadgang.")
        whole_number(row["tm_gb"], 10, 100_000, "Grænsen for Time Machine i GB")
        row["recycle"] = False
    else:
        row["tm_gb"] = 0
    return row


def share_check_time_machine(row, place, path):
    if not row["time_machine"]:
        return
    if not share_xattr(path):
        raise Refused("Drevets filsystem kan ikke bruges til Time Machine. Brug et drev med ext4, xfs eller btrfs.")
    if row["tm_gb"] > shutil.disk_usage(path).total / 1e9 - place["min_free_gb"]:
        raise Refused("Time Machine-grænsen er større, end der er plads til på stedet.")


def share_reachable(place, path, gid):
    """Everyone on the way to the share must be able to pass through. Only the place's own folder is opened for that."""
    folder = os.path.dirname(path) if path != "/" else "/"
    while True:
        info = os.stat(folder)
        passes = info.st_mode & (0o010 if info.st_gid == gid else 0o001)
        if not passes and folder == place["path"]:
            os.chmod(folder, stat.S_IMODE(info.st_mode) | 0o001)
        elif not passes and path_inside(folder, place["path"]):
            raise Refused("En mappe over den delte er lukket for delingsbrugerne. Vælg en anden mappe.")
        elif not passes:
            raise Refused(f"Delingsbrugerne kan ikke komme forbi {folder}. Giv mappen adgang for alle (chmod o+x).")
        if folder == "/":
            return
        folder = os.path.dirname(folder)


def share_new_folder(conf, raw, name, state):
    """Checks the wanted folder and returns (place, folder, path)."""
    place = place_of(conf, raw.get("place"))
    if place["id"] == "system":
        raise Refused("Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev.")
    folder = raw.get("folder") or f"delt/{name}"
    parts = share_parts(folder)
    if not share_is_drive(place) and (not parts or parts[0] not in SHARE_TOPS or parts == ["delt"]):
        raise Refused("På dette sted skal mappen ligge under delt/ eller filer/.")
    if parts and parts[0] in share_warden_folders():
        raise Refused("Mappen bruges af Warden til apps eller maskiner og kan ikke deles.")
    if not parts and any(os.path.lexists(os.path.join(place["path"], f)) for f in share_warden_folders()):
        raise Refused("Drevet indeholder apps eller maskiner, så hele drevet kan ikke deles. Vælg en mappe.")
    path = os.path.join(place["path"], *parts)
    if protected_path(path):
        raise Refused("Mappen rummer reservens data og kan ikke deles.")
    for row in state["shares"].values():
        other = share_place(conf, row)
        if other and path_overlaps(path, share_path(other["path"], row["folder"])):
            raise Refused(f"Mappen overlapper den delte mappe {row['name']}. Vælg en anden mappe.")
    return place, "/".join(parts) or "/", path


def share_make_folder(place, folder, path, gid):
    """Returns the folders that were made, outermost first. Never follows a link."""
    parts, made = share_parts(folder), []
    for number_ in range(len(parts)):
        step = os.path.join(place["path"], *parts[:number_ + 1])
        if not os.path.lexists(step):
            made.append(step)
    try:
        fd = open_dir(place["path"], *parts, create=True, mode=0o755)
    except OSError as exc:
        share_unmake(made)
        raise Refused(f"Mappen kunne ikke oprettes: {exc.strerror}") from None
    except Refused:
        share_unmake(made)
        raise
    try:
        info = os.fstat(fd)
        mode = 0o2770 if path in made else stat.S_IMODE(info.st_mode) | 0o2070
        for change in (lambda: os.fchown(fd, -1, gid), lambda: os.fchmod(fd, mode)):
            with contextlib.suppress(PermissionError):  # NTFS and exFAT decide this when they are mounted
                change()
        info = os.fstat(fd)
    finally:
        os.close(fd)
    if (info.st_mode >> 3 if info.st_gid == gid else info.st_mode) & 0o5 != 0o5:  # not even to read
        share_unmake(made)
        raise Refused("Drevet styrer selv rettighederne og lukker delingsbrugerne ude. Tag drevet i brug igen under Drev.")
    return made


def share_unmake(made):
    for folder in reversed(made):
        with contextlib.suppress(OSError):  # only when empty
            os.rmdir(folder)


def share_commit(conf, state, before):
    """Saves and applies; the earlier state comes back when Samba does not get the new one."""
    share_save(state)
    try:
        return share_apply(conf, state)
    except BaseException:
        with contextlib.suppress(OSError):
            share_save(before)
        raise


def share_add(conf, raw):
    share_need_samba()
    name = share_name(raw.get("name"))
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        key = share_key(name)
        main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
        if key in state["shares"] or key in share_foreign(main)[0]:
            raise Refused("Der er allerede en delt mappe med det navn.")
        if len(state["shares"]) >= SHARE_MAX:
            raise Refused("Der kan ikke være flere delte mapper.")
        access = share_access(raw, state)
        place, folder, path = share_new_folder(conf, raw, name, state)
        gid = share_gid()
        made = share_make_folder(place, folder, path, gid)
        try:
            share_reachable(place, path, gid)
            share_check_time_machine(access, place, path)
            writable = share_writable(path, gid)
            if access["time_machine"] and not writable:
                raise Refused(SHARE_ONLY_READ)
            state["shares"][key] = {"name": name, "place": place["id"], "folder": folder, **access}
            warning = share_commit(conf, state, before)
        except BaseException:
            share_unmake(made)
            raise
    warning = share_services() or warning
    share_watch_start()
    if not writable and (access["write"] or access["guest"] == "write"):
        warning = warning or SHARE_ONLY_READ
    return share_reply(warning, needs_rights=share_needs_rights(path, gid), addresses=share_addresses(share_ip(), name))


def share_edit(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        row = share_find(state, raw.get("name"))
        for key in ("place", "folder"):
            if raw.get(key) not in (None, "", row[key]):
                raise Refused("Stedet og mappen kan ikke ændres. Fjern delingen, og opret den igen.")
        access = share_access(raw, state, row)
        place = share_place(conf, row)
        if access["time_machine"] and (access["tm_gb"] != row["tm_gb"] or not row["time_machine"]):
            if not place or share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
                raise Refused("Mappen kan ikke nås lige nu, så Time Machine kan ikke ændres.")
            share_check_time_machine(access, place, share_path(place["path"], row["folder"]))
        row.update(access)
        return share_reply(share_commit(conf, state, before))


def share_remove(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        row = share_find(state, raw.get("name"))
        del state["shares"][share_key(row["name"])]
        return share_reply(share_commit(conf, state, before))


def share_job(conf, what, raw):
    """"Fix the rights" and "empty the trash" may take long, so they are jobs."""
    state = share_state()
    row = share_find(state, raw.get("name"))
    if share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
        raise Refused("Mappen kan ikke nås lige nu. Sæt drevet i, og prøv igen.")
    return queue_job(conf, "share", what, {"name": row["name"]})


def share_job_folder(conf, spec):
    """(row, fd of the shared folder), checked again when the job runs."""
    row = share_find(share_state(), (spec or {}).get("name"))
    if share_status(conf, row, False)[0] not in ("ok", "full", "empty"):
        raise Refused("Mappen kan ikke nås lige nu. Sæt drevet i, og prøv igen.")
    return row, open_dir(share_place(conf, row)["path"], *share_parts(row["folder"]))


def share_fix_one(name, dirfd, gid, device):
    """1 changed, 0 fine or left alone, -1 could not."""
    try:
        info = os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        folder = stat.S_ISDIR(info.st_mode)
        if not (folder or stat.S_ISREG(info.st_mode)) or info.st_dev != device:
            return 0
        # A file with several names may also be reachable from outside the share, and set-id files are never opened up.
        if not folder and (info.st_nlink > 1 or info.st_mode & (stat.S_ISUID | stat.S_ISGID)):
            return 0
        if info.st_gid == gid and share_open(info, gid) and (not folder or info.st_mode & stat.S_ISGID):
            return 0
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
        try:
            now_ = os.fstat(fd)
            if (now_.st_ino, now_.st_dev, stat.S_IFMT(now_.st_mode)) != (info.st_ino, info.st_dev, stat.S_IFMT(info.st_mode)) \
                    or not folder and now_.st_nlink > 1:
                return 0
            os.fchown(fd, -1, gid)
            os.fchmod(fd, stat.S_IMODE(now_.st_mode) | (0o2070 if folder else 0o060))
        finally:
            os.close(fd)
    except OSError:
        return -1
    return 1


def share_work_rights(conf, job, spec):
    row, top = share_job_folder(conf, spec)
    try:
        gid, device = share_gid(), os.fstat(top).st_dev
        skip = share_warden_folders() if row["folder"] == "/" else set()
        job.step("Retter rettigheder")
        changed = failed = seen = 0
        done = share_fix_one(".", top, gid, device)
        changed, failed = changed + (done > 0), failed + (done < 0)
        for root, dirs, files, fd in os.fwalk(".", dir_fd=top, follow_symlinks=False):
            if root == ".":
                dirs[:] = [d for d in dirs if d not in skip and d != "lost+found"]
                files = [f for f in files if f not in skip]
            for name in dirs + files:
                done = share_fix_one(name, fd, gid, device)
                changed, failed, seen = changed + (done > 0), failed + (done < 0), seen + 1
                if seen % 5000 == 0:
                    job.say(f"{seen} filer og mapper gennemgået")
        job.say(f"{changed} rettet, {failed} kunne ikke rettes, {seen} gennemgået")
    finally:
        os.close(top)
    if failed and not changed:
        raise Refused("Drevet tillader ikke at rettighederne ændres. Tag drevet i brug igen under Drev.")


def share_work_empty(conf, job, spec):
    _row, top = share_job_folder(conf, spec)
    try:
        job.step("Tømmer papirkurven")
        try:
            info = os.stat(SHARE_TRASH, dir_fd=top, follow_symlinks=False)
        except FileNotFoundError:
            return
        try:
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(SHARE_TRASH, dir_fd=top)  # does not follow links
            else:
                os.unlink(SHARE_TRASH, dir_fd=top)
        except OSError as exc:
            raise Refused(f"Papirkurven kunne ikke tømmes helt: {exc.strerror}") from None
    finally:
        os.close(top)


# ---- users

def share_set_password(account, password):
    """smbpasswd reads it twice from standard input; it is never an argument and never logged."""
    try:
        done = subprocess.run(["smbpasswd", "-s", "-a", account], input=f"{password}\n{password}\n".encode("utf-8"),
                              env=ENV, capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        done = None
    if done is None or done.returncode:
        raise Refused("Samba kunne ikke gemme adgangskoden.")


def share_delete_account(account):
    """Takes away the login first, then the account. Only accounts made here are ever removed."""
    found = share_account(account)
    if found and found.pw_gecos.split(",")[0] != SHARE_MARK:
        return
    code, out = run(["pdbedit", "-L"], timeout=30, merge=False)
    if code or any(line.split(":")[0] == account for line in out.splitlines()):
        if run(["pdbedit", "-x", "-u", account], timeout=60)[0]:
            raise Refused("Samba kunne ikke fjerne brugerens adgang. Prøv igen.")
    if found:
        run(["userdel", "--", account], timeout=60)
        if share_account(account):
            raise Refused("Brugerens konto kunne ikke slettes. Prøv igen om lidt.")


def share_user_add(conf, raw):
    share_need_samba()
    name, password = share_login_name(raw.get("name")), share_password(raw.get("password"))
    with share_lock():
        state = share_state()
        before = copy.deepcopy(state)
        if name in state["users"]:
            raise Refused("Der er allerede en bruger med det navn.")
        if len(state["users"]) >= SHARE_MAX_USERS:
            raise Refused("Der kan ikke være flere brugere.")
        account = SHARE_PREFIX + name
        found = share_account(account)
        if found and found.pw_gecos.split(",")[0] != SHARE_MARK:
            raise Refused("Maskinen har allerede en konto med det navn, som ikke er lavet her. Vælg et andet navn.")
        share_gid()
        if not found:  # one left by a power cut halfway is simply used again
            run(["useradd", "--no-create-home", "--no-user-group", "--home-dir", "/nonexistent", "--shell",
                 "/usr/sbin/nologin", "--gid", SHARE_GROUP, "--comment", SHARE_MARK, "--", account], timeout=60)
            if not share_account(account):
                raise Refused("Brugerens konto kunne ikke oprettes.")
        try:
            share_set_password(account, password)
            state["users"][name] = {"enabled": True}
            run(["smbpasswd", "-e", account], timeout=60)
            warning = share_commit(conf, state, before)
        except BaseException:
            with contextlib.suppress(Refused, OSError):
                share_delete_account(account)
            raise
        warning = share_services() or warning
        main = (share_bytes(SHARE_SMB_CONF) or b"").decode("utf-8", "replace")
        return share_reply(warning, user={"name": name, "login": share_logins(state, share_foreign(main)[1])[name]})


def share_known(state, raw):
    name = raw.get("name")
    if not isinstance(name, str) or name not in state["users"]:
        raise Refused(SHARE_NO_USER)
    return name


def share_close_for(state, name):
    """Open connections outlive a changed password, so the user's shares are reopened."""
    share_close(row["name"] for row in state["shares"].values() if row["guest"] or name in row["read"] + row["write"])


def share_user_password(conf, raw):
    share_need_samba()
    password = share_password(raw.get("password"))
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        account = SHARE_PREFIX + name
        if not share_account(account):
            raise Refused("Brugerens konto mangler. Slet brugeren, og opret den igen.")
        share_set_password(account, password)
        if not state["users"][name]["enabled"]:
            run(["smbpasswd", "-d", account], timeout=60)
        share_close_for(state, name)
        return {}


def share_user_enable(conf, raw):
    share_need_samba()
    enabled = raw.get("enabled")
    if not isinstance(enabled, bool):
        raise Refused("Brugeren skal være til eller fra.")
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        if run(["smbpasswd", "-e" if enabled else "-d", SHARE_PREFIX + name], timeout=60)[0]:
            raise Refused("Samba kunne ikke ændre brugeren. Sæt en ny adgangskode, og prøv igen.")
        state["users"][name]["enabled"] = enabled
        share_save(state)
        if not enabled:
            share_close_for(state, name)
        return {}


def share_user_remove(conf, raw):
    share_need_samba()
    with share_lock():
        state = share_state()
        name = share_known(state, raw)
        share_delete_account(SHARE_PREFIX + name)  # first: whatever happens next, this login is gone
        share_close_for(state, name)
        del state["users"][name]
        for row in state["shares"].values():
            row["read"] = [u for u in row["read"] if u != name]
            row["write"] = [u for u in row["write"] if u != name]
        share_save(state)
        warning = share_apply(conf, state)
        empty = sorted(r["name"] for r in state["shares"].values() if not (r["read"] or r["write"] or r["guest"]))
        return share_reply(warning, no_access=empty)


SHARE_ACTIONS = {"add": share_add, "edit": share_edit, "remove": share_remove, "get": share_get,
                 "rights": lambda conf, raw: share_job(conf, "share-rights", raw),
                 "empty": lambda conf, raw: share_job(conf, "share-empty", raw),
                 "user-add": share_user_add, "user-password": share_user_password,
                 "user-enable": share_user_enable, "user-remove": share_user_remove}


def share_command(conf, args):
    what = args[1] if len(args) == 2 else ""
    if what == "status":
        return share_overview(conf)
    if what == "setup":
        return share_setup(conf)
    if what == "watch":
        return share_watch(conf)
    if what not in SHARE_ACTIONS:
        raise Refused("Ukendt handling")
    raw = read_stdin()
    if not isinstance(raw, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return SHARE_ACTIONS[what](conf, raw)


HANDLERS["share"] = share_command
WORK["share-rights"] = share_work_rights
WORK["share-empty"] = share_work_empty
AT_BOOT.append(share_at_boot)
DRIVE_BACK.append(share_drive_back)
AFTER_FEATURE.append(share_after_feature)
