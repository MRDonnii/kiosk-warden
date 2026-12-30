# Files: only the shared folders and "filer/" on each place. Root does no more than open a root folder; every file is then
# touched as kw-files:kw-share, relative to that open folder and never through a link.
FILE_USER = "kw-files"
FILE_GROUP = "kw-share"
FILE_FOLDER = "filer"
FILE_TRASH = "Papirkurv"  # one at the top of each root, the same as Samba's recycle bin; mirrors where things came from
FILE_HIDDEN = ".kw-"
FILE_STAGING = ".kw-upload"  # uploads are written here and get their real name only when complete
FILE_UPLOAD_PART = ".kw-upload-"
FILE_COPY_PART = ".kw-part-"
FILE_JOBS = ("file-copy", "file-move", "file-delete")
FILE_STDIN, FILE_STDOUT = 0, 1
FILE_CHUNK = 1024 * 1024
FILE_MAX_UPLOAD = 50 * 1000 ** 3
FILE_CHECK_BYTES = 256 * 1024 * 1024  # how often the free space is looked at while writing
FILE_MAX_PATH = 2000
FILE_MAX_DEPTH = 100
FILE_MAX_ITEMS = 500
FILE_MAX_ZIP = 100
FILE_LIST_MAX = 5000
FILE_SEARCH_HITS = 500
FILE_SEARCH_SEEN = 200_000
FILE_SEARCH_SECONDS = 20
FILE_THUMB_BYTES = 25 * 1000 * 1000
FILE_SWEEP_AGE = 60
FILE_IMAGE_NAME = re.compile(r".*\.(png|jpe?g|gif|webp)", re.I | re.S)

FILE_NO_ROOT = "Mappen er ikke delt eller findes ikke længere. Genindlæs siden."
FILE_BAD_PATH = "Stien til filen er ikke gyldig."
FILE_BAD_NAME = "Navnet kan ikke bruges. Undgå skråstreg og meget lange navne."
FILE_BAD_REQUEST = "Forespørgslen om filer mangler oplysninger. Genindlæs siden og prøv igen."
FILE_GONE = "Filen eller mappen findes ikke længere. Genindlæs listen."
FILE_EXISTS = "Der findes allerede noget med det navn. Vælg et andet navn, eller flyt det gamle først."
FILE_LINK = "Genveje kan ikke åbnes eller følges."
FILE_SHARED = "Mappen er delt eller indeholder en delt mappe. Fjern delingen først."
FILE_INSIDE = "En mappe kan ikke lægges ind i sig selv."
FILE_SAME = "Filen ligger allerede i den mappe."
FILE_READONLY = "Ingen adgang til at skrive her. Filerne tilhører en anden bruger, eller drevet kan kun læses."
FILE_NO_ROOM = "Der er ikke plads nok på drevet. Der skal blive ved med at være ledig plads til reserven og systemet."
FILE_CUT = "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."
FILE_TOO_BIG = "Filen er større end 50 GB. Del den op, eller kopiér den over netværksdelingen."
FILE_TOO_DEEP = "Mapperne ligger for dybt inde i hinanden."
FILE_MOUNT = "Mappen er et andet drev, der er monteret her. Den kan ikke slettes."
FILE_OTHER_DRIVE = "Det ligger på et andet drev end papirkurven. Vælg Slet permanent."
FILE_NO_TRASH = "Papirkurven kan ikke bruges i denne mappe. Vælg Slet permanent."
FILE_NOT_FILE = "Det er ikke en almindelig fil."
FILE_NO_THUMB = "Der kan ikke vises et lille billede af den fil."
FILE_NO_USER = "Brugeren til filer kunne ikke oprettes. Se systemets log."
FILE_DIED = "Filhandlingen blev afbrudt. Se systemets log, og prøv igen."
FILE_FOREIGN = "Mappen filer på stedet tilhører noget andet (fx en app med navnet filer). Flyt eller omdøb den først."
FILE_UNKNOWN_JOB = "Ukendt job."
FILE_LEFT = "Alt er kopieret, men noget blev også liggende, hvor det var: det blev ændret imens, eller må ikke slettes."
FILE_SKIPPED = "Særlige filer (fx forbindelser til programmer) blev sprunget over."


# ---------------------------------------------------------------- who we are and where we may go

def file_identity():
    """(uid, gid) every file is touched as. The user and the group are made the first time they are needed."""
    def group():
        try:
            return grp.getgrnam(FILE_GROUP).gr_gid
        except KeyError:
            return None

    def user():
        try:
            return pwd.getpwnam(FILE_USER).pw_uid
        except KeyError:
            return None

    gid = group()
    if gid is None:
        run(["groupadd", "--system", FILE_GROUP])
        gid = group()
    uid = user()
    if uid is None and gid is not None:
        run(["useradd", "--system", "--gid", FILE_GROUP, "--no-create-home", "--home-dir", "/nonexistent",
             "--shell", "/usr/sbin/nologin", FILE_USER])
        uid = user()
    if not uid or not gid:  # also never root
        raise Refused(FILE_NO_USER)
    return uid, gid


def file_drop(identity=None):
    """Gives up root for good. Fails closed: nothing is touched unless the process is exactly the files user."""
    uid, gid = identity or file_identity()
    try:
        if os.geteuid() == 0:
            os.setgroups([gid])
            os.setgid(gid)
            os.setuid(uid)
    except OSError:
        raise Refused(FILE_NO_USER) from None
    if os.geteuid() != uid or os.geteuid() == 0:
        raise Refused(FILE_NO_USER)
    os.umask(0o007)


def file_error(exc):
    return {errno.ENOSPC: "Disken er fuld. Slet noget, eller vælg et andet sted.",
            errno.EDQUOT: "Disken er fuld. Slet noget, eller vælg et andet sted.",
            errno.EACCES: FILE_READONLY, errno.EPERM: FILE_READONLY, errno.EROFS: FILE_READONLY,
            errno.ENOENT: FILE_GONE, errno.EEXIST: FILE_EXISTS, errno.ENOTEMPTY: FILE_EXISTS,
            errno.ELOOP: FILE_LINK, errno.ENAMETOOLONG: FILE_BAD_NAME, errno.EINVAL: "Navnet kan ikke bruges på det drev.",
            errno.EXDEV: "Det ligger på to forskellige drev. Kopiér det i stedet, og slet originalen bagefter.", errno.EFBIG: "Filen er for stor til drevets filsystem.",
            errno.EIO: "Drevet gav en læse- eller skrivefejl. Tjek det under Drev.",
            errno.EBUSY: "Mappen er i brug. Prøv igen om lidt."}.get(exc.errno, "Filhandlingen lykkedes ikke.")


@contextlib.contextmanager
def file_errors():
    try:
        yield
    except OSError as exc:
        raise Refused(file_error(exc)) from None


def file_as_user(work, on_progress=None):
    """work(report) in a child that is no longer root; returns what it returns. The parent stays root (job files)."""
    identity = file_identity()
    reader, writer = os.pipe()
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(reader)

            def send(message):
                file_write(writer, (json.dumps(message) + "\n").encode("ascii"))

            try:
                file_drop(identity)
                send({"done": work(lambda progress: send({"progress": progress}))})
            except Refused as exc:
                send({"refused": str(exc)})
            except OSError as exc:
                send({"refused": file_error(exc)})
            except BaseException:
                print(traceback.format_exc(), file=sys.stderr, flush=True)
                send({"refused": FILE_DIED})
        finally:
            os._exit(0)
    os.close(writer)
    last = None
    try:
        with os.fdopen(reader, "rb") as fh:
            for line in fh:
                try:
                    message = json.loads(line)
                except ValueError:  # cut off: the child was killed
                    break
                if "progress" not in message:
                    last = message
                elif on_progress:
                    on_progress(message["progress"])
    finally:
        os.waitpid(pid, 0)
    if last is None:
        raise Refused(FILE_DIED)
    if "refused" in last:
        raise Refused(last["refused"])
    return last["done"]


def file_share_roots(conf):
    """[{id, name, path, time_machine, deny}] of the folders that are shared now, from share_folders() of the shares
    module when it is there. deny: Warden's own top folders in a share of a whole drive."""
    source = globals().get("share_folders")
    if not callable(source):
        return []
    try:
        rows, found = source(conf), []
        for row in rows:
            name, path = row.get("name"), row.get("path")
            if isinstance(name, str) and name and isinstance(path, str):
                own = globals().get("share_warden_folders")
                found.append({"id": name, "name": name, "path": path, "time_machine": row.get("time_machine") is True,
                              "deny": set(own()) if row.get("folder") == "/" and callable(own) else set()})
        return found
    except Exception:  # a broken share list must not take the places' files with it
        print(traceback.format_exc(), file=sys.stderr)
        return []


def file_share_place(conf, path):
    """The place a shared folder lies in, or None when it may not be opened."""
    if not path.startswith("/") or "\0" in path or os.path.normpath(path) != path or protected_path(path):
        return None
    homes = [p for p in conf["places"] if path_inside(path, p["path"])]
    if not homes:
        return None
    place = max(homes, key=lambda p: len(p["path"]))
    rest = path[len(place["path"]):].strip("/")
    if rest.startswith(".") or (place["path"] == DATA and not rest):  # app backups and removed data
        return None
    return place


def file_roots(conf):
    rows = []
    for share in file_share_roots(conf):
        place = file_share_place(conf, share["path"])
        if place:
            rows.append({"id": "share:" + share["id"], "name": share["name"], "path": share["path"], "kind": "share",
                         "place": place["id"], "spare": place["min_free_gb"], "deny": share["deny"],
                         "time_machine": share["time_machine"]})
    for place in conf["places"]:
        rows.append({"id": "place:" + place["id"], "name": place["name"], "path": os.path.join(place["path"], FILE_FOLDER),
                     "kind": "place", "place": place["id"], "spare": place["min_free_gb"], "deny": set(),
                     "time_machine": False})
    extra = globals().get("net_file_roots")  # network drives (72_netdrives)
    return rows + (extra(conf) if callable(extra) else [])


def file_make_folder(conf, row):
    """<place>/filer, made by root. A place is only root's to write in, so nobody can swap it under our feet."""
    path = row["path"]
    app = read_spec(FILE_FOLDER)
    if app and (app.get("place") or "system") == row["place"]:
        raise Refused(FILE_FOREIGN)
    if os.path.dirname(path) == DATA:
        data_root()
    _uid, gid = file_identity()
    passing = 0  # "others may pass through", which the shares module sets where Samba needs it, is kept
    try:
        os.mkdir(path, 0o770)
    except FileExistsError:
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, ROOT_UID):
            raise Refused(FILE_FOREIGN) from None
        if info.st_gid == gid and info.st_mode & 0o2770 == 0o2770 and not info.st_mode & 0o006:
            return
        passing = info.st_mode & 0o001
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for change in (lambda: os.fchown(fd, -1, gid), lambda: os.fchmod(fd, 0o2770 | passing)):
            try:
                change()
            except OSError:  # exfat and ntfs: the mount options decide who may write
                pass
    finally:
        os.close(fd)


def file_root(conf, rid, make=True, rows=None):
    """(row, open folder) of one root. Call it as root; everything below is done relative to the folder."""
    row = next((r for r in (file_roots(conf) if rows is None else rows) if r["id"] == rid), None)
    if not row:
        raise Refused(FILE_NO_ROOT)
    path = row["path"]
    with file_errors():
        if row.get("gate"):  # a network drive: refused within seconds when the other machine does not answer
            row["gate"]()
        if protected_path(path):
            raise Refused(FILE_NO_ROOT)
        if row["kind"] == "place" and make:
            file_make_folder(conf, row)
        return row, open_dir("/", *path.strip("/").split("/"))


# ---------------------------------------------------------------- names and folders

def file_text_ok(text):
    return not any(c == "\0" or "\ud800" <= c <= "\udfff" for c in text)


def file_parts(path, allow_empty=True, row=None):
    """The names of a path below a root. No "..", nothing of ours, nothing that is not text."""
    if path in (None, "", "/") and allow_empty:
        return []
    if not isinstance(path, str) or not file_text_ok(path) or len(path.encode()) > FILE_MAX_PATH:
        raise Refused(FILE_BAD_PATH)
    parts = path.strip("/").split("/")
    if len(parts) > FILE_MAX_DEPTH or any(p in ("", ".", "..") or len(p.encode()) > 255 or p.startswith(FILE_HIDDEN)
                                          for p in parts) \
            or parts[0] == FILE_TRASH or (row and parts[0] in row["deny"]):
        raise Refused(FILE_BAD_PATH)
    return parts


def file_name(name, row=None, parts=()):
    """A name a new file or folder may get in parts of a root."""
    if not isinstance(name, str) or name in ("", ".", "..") or "/" in name or not file_text_ok(name) \
            or any(ord(c) < 32 or ord(c) == 127 for c in name) or len(name.encode()) > 255 \
            or name.startswith(FILE_HIDDEN) or (not parts and (name == FILE_TRASH or (row and name in row["deny"]))):
        raise Refused(FILE_BAD_NAME)
    return name


def file_show(name):
    """A name as it can be sent on: bytes that are not UTF-8 become question marks."""
    return name.encode("utf-8", "replace").decode("utf-8")


def file_dir(fd, name):
    try:
        return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    except OSError as exc:
        if exc.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Refused(FILE_LINK if stat.S_ISLNK(file_stat(fd, name).st_mode) else FILE_GONE) from None
        raise


def file_stat(fd, name):
    return os.stat(name, dir_fd=fd, follow_symlinks=False)


def file_exists(fd, name):
    try:
        file_stat(fd, name)
        return True
    except FileNotFoundError:
        return False


def file_open(fd, parts, create=False):
    """A new open folder for parts below fd."""
    current = os.dup(fd)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o770, dir_fd=current)
                except FileExistsError:
                    if not stat.S_ISDIR(file_stat(current, part).st_mode):
                        raise Refused(FILE_EXISTS) from None
            below = file_dir(current, part)
            os.close(current)
            current = below
        return current
    except BaseException:
        os.close(current)
        raise


def file_numbered(name, number_, is_dir):
    stem, ext = (name, "") if is_dir else os.path.splitext(name)
    tail = f" ({number_}){ext}"
    while stem and len((stem + tail).encode("utf-8", "surrogateescape")) > 255:
        stem = stem[:-1]
    return stem + tail


def file_rename_new(sfd, sname, dfd, dname):
    """A rename that never replaces anything (FileExistsError). The name is first reserved, so this works on every drive."""
    info = file_stat(sfd, sname)
    try:
        there = file_stat(dfd, dname)
    except FileNotFoundError:
        there = None
    if there is not None:
        if os.path.samestat(info, there) and sname != dname and sname.casefold() == dname.casefold():
            os.rename(sname, dname, src_dir_fd=sfd, dst_dir_fd=dfd)  # only the case changes on exfat or ntfs
            return
        raise FileExistsError(errno.EEXIST, "exists", dname)
    folder = stat.S_ISDIR(info.st_mode)
    if folder:
        os.mkdir(dname, 0o700, dir_fd=dfd)
    else:
        os.close(os.open(dname, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd))
    try:
        os.rename(sname, dname, src_dir_fd=sfd, dst_dir_fd=dfd)
    except BaseException:
        try:
            (os.rmdir if folder else os.unlink)(dname, dir_fd=dfd)
        except OSError:
            pass
        raise


def file_place_new(sfd, sname, dfd, name):
    """Like file_rename_new, but takes "name (2)" and so on when the name is taken. Returns the name it got."""
    is_dir = stat.S_ISDIR(file_stat(sfd, sname).st_mode)
    for number_ in range(1, 1000):
        candidate = name if number_ == 1 else file_numbered(name, number_, is_dir)
        try:
            file_rename_new(sfd, sname, dfd, candidate)
            return candidate
        except FileExistsError:
            continue
    raise Refused(FILE_EXISTS)


def file_merge(sfd, sname, dfd, name, depth=0):
    """Moves into a folder tree: folders that are there already are merged, files get a number. Used for the trash."""
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    try:
        file_rename_new(sfd, sname, dfd, name)
        return name
    except FileExistsError:
        pass
    if not (stat.S_ISDIR(file_stat(sfd, sname).st_mode) and stat.S_ISDIR(file_stat(dfd, name).st_mode)):
        return file_place_new(sfd, sname, dfd, name)
    source = file_dir(sfd, sname)
    try:
        target = file_dir(dfd, name)
        try:
            for child in os.listdir(source):
                file_merge(source, child, target, child, depth + 1)
        finally:
            os.close(target)
    finally:
        os.close(source)
    os.rmdir(sname, dir_fd=sfd)
    return name


def file_remove(fd, name, dev=None, depth=0):
    """Deletes for good, without following links and without going into another drive."""
    info = file_stat(fd, name)
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(name, dir_fd=fd)
        return
    if info.st_dev != (os.fstat(fd).st_dev if dev is None else dev):
        raise Refused(FILE_MOUNT)
    if depth > FILE_MAX_DEPTH * 2:
        raise Refused(FILE_TOO_DEEP)
    inner = file_dir(fd, name)
    try:
        for child in os.listdir(inner):
            file_remove(inner, child, info.st_dev, depth + 1)
    finally:
        os.close(inner)
    os.rmdir(name, dir_fd=fd)


def file_discard(fd, name):
    if file_exists(fd, name):
        file_remove(fd, name)


def file_write(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def file_free(fd):
    info = os.fstatvfs(fd)
    return info.f_bavail * info.f_frsize


def file_guard(conf, row, items):
    """A folder that is (or holds) a shared folder or a place's "filer" is not moved, renamed or deleted from outside.
    That also goes for a share that is not on the network right now."""
    others = [other["path"] for other in file_roots(conf)]
    used = globals().get("share_uses")
    for parts in items:
        path = os.path.join(row["path"], *parts)
        try:
            names = used(conf, path) if callable(used) else []
        except Refused:  # the list of shares is damaged: only what is known can be protected
            names = []
        if names or any(path_inside(other, path) for other in others):
            raise Refused(FILE_SHARED)


# ---------------------------------------------------------------- uploads left behind

def file_sweep(fd):
    """Removes half uploads nobody is writing any more (their writer holds a lock while it lives)."""
    for name in os.listdir(fd):
        if not name.startswith(FILE_UPLOAD_PART):
            continue
        try:
            part = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except OSError:
            continue
        try:
            info = os.fstat(part)
            if stat.S_ISREG(info.st_mode) and time.time() - info.st_mtime >= FILE_SWEEP_AGE:
                fcntl.flock(part, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.unlink(name, dir_fd=fd)
        except OSError:
            pass
        finally:
            os.close(part)


def file_active_jobs():
    return {j["id"] for j in all_jobs() if j.get("state") in ("queued", "running")}


def file_sweep_copies(fd, active):
    """Removes hidden half copies that belong to no job that is queued or running."""
    for name in os.listdir(fd):
        jid = name[len(FILE_COPY_PART):]
        if not name.startswith(FILE_COPY_PART) or not JOB_ID.fullmatch(jid) or jid in active:
            continue
        try:
            if time.time() - file_stat(fd, name).st_ctime >= FILE_SWEEP_AGE:
                file_remove(fd, name)
        except (OSError, Refused):
            pass


def file_sweep_root(fd):
    try:
        staging = file_dir(fd, FILE_STAGING)
    except (OSError, Refused):
        return
    try:
        file_sweep(staging)
    finally:
        os.close(staging)


def file_boot(conf):
    try:
        pwd.getpwnam(FILE_USER)
    except KeyError:  # files were never used here
        return
    for row in file_roots(conf):
        if row.get("gate"):  # a network drive is not woken at start-up
            continue
        try:
            _row, fd = file_root(conf, row["id"], make=False)
        except (Refused, OSError):
            continue
        try:
            file_as_user(lambda report, fd=fd: file_sweep_root(fd))
        except (Refused, OSError):
            pass
        finally:
            os.close(fd)


# ---------------------------------------------------------------- reading

def file_rows(conf):
    """Every root with its free space; one that cannot be opened says why."""
    opened, rows, known = [], [], file_roots(conf)
    for row in known:
        entry = {k: row[k] for k in ("id", "name", "kind", "place", "time_machine")}
        try:
            opened.append((entry, file_root(conf, row["id"], rows=known)[1]))
        except (Refused, OSError) as exc:
            entry["error"] = str(exc) if isinstance(exc, Refused) else file_error(exc)
        rows.append(entry)

    def look(report):
        found = []
        for _entry, fd in opened:
            try:
                info = os.fstatvfs(fd)
                found.append({"free_gb": round(info.f_bavail * info.f_frsize / 1e9, 1),
                              "total_gb": round(info.f_blocks * info.f_frsize / 1e9, 1),
                              "writable": os.access(".", os.W_OK | os.X_OK, dir_fd=fd)})
            except OSError as exc:
                found.append({"error": file_error(exc)})
        return found

    if opened:
        for (entry, fd), extra in zip(opened, file_as_user(look)):
            entry.update(extra)
            os.close(fd)
    return {"roots": rows}


def file_area(fd, spec_parts, trash):
    """The open folder of parts below the root, or below its trash."""
    if not trash:
        return file_open(fd, spec_parts)
    if not spec_parts and not file_exists(fd, FILE_TRASH):
        return None  # an empty trash
    return file_open(fd, [FILE_TRASH, *spec_parts])


def file_entry(fd, name):
    info = file_stat(fd, name)
    is_dir, regular = stat.S_ISDIR(info.st_mode), stat.S_ISREG(info.st_mode)
    row = {"name": file_show(name), "dir": is_dir, "size": info.st_size if regular else None, "mtime": int(info.st_mtime)}
    if stat.S_ISLNK(info.st_mode):
        row["link"] = True
    elif not is_dir and not regular:
        row["other"] = True
    if name.startswith("."):
        row["hidden"] = True
    if row["name"] != name:
        row["unusable"] = True  # not UTF-8: it can only be handled together with its folder
    if regular and FILE_IMAGE_NAME.fullmatch(name) and info.st_size <= FILE_THUMB_BYTES:
        row["image"] = True
    return row, info


def file_list(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    trash = spec.get("trash") is True
    parts = file_parts(spec.get("path"), row=row)
    shared = {other["path"] for other in file_roots(conf)}
    base = os.path.join(row["path"], *parts)
    active = file_active_jobs()

    def look(report):
        folder = file_area(fd, parts, trash)
        entries = []
        if folder is not None:
            file_sweep_root(fd)
            file_sweep(folder)
            file_sweep_copies(folder, active)
            for name in os.listdir(folder):
                if name.startswith(FILE_HIDDEN) or (not trash and not parts and (name == FILE_TRASH or name in row["deny"])):
                    continue
                try:
                    entry, info = file_entry(folder, name)
                except FileNotFoundError:
                    continue
                if trash:
                    entry["deleted"] = int(info.st_ctime)
                elif entry["dir"] and any(path_inside(other, os.path.join(base, name)) for other in shared):
                    entry["shared"] = True
                entries.append(entry)
        entries.sort(key=lambda e: (not e["dir"], e["name"].casefold(), e["name"]))
        return {"entries": entries[:FILE_LIST_MAX], "total": len(entries), "truncated": len(entries) > FILE_LIST_MAX,
                "writable": os.access(".", os.W_OK | os.X_OK, dir_fd=fd if folder is None else folder),
                "free_gb": round(file_free(fd) / 1e9, 1)}

    try:
        found = file_as_user(look)
    finally:
        os.close(fd)
    return {"folder": {"root": row["id"], "name": row["name"], "path": "/".join(parts), "trash": trash, **found}}


def file_search(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), row=row)
    text = spec.get("q")
    if not isinstance(text, str) or not text.strip() or len(text) > 100 or not file_text_ok(text):
        os.close(fd)
        raise Refused("Skriv 1 til 100 tegn at søge efter.")
    wanted = text.strip().casefold()

    def look(report):
        hits, state = [], {"seen": 0, "truncated": False}
        deadline = time.monotonic() + FILE_SEARCH_SECONDS

        def walk(folder, below, depth):
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                return
            for name in names:
                if state["truncated"]:
                    return
                if name.startswith(FILE_HIDDEN) or (not below and (name == FILE_TRASH or name in row["deny"])):
                    continue
                state["seen"] += 1
                try:
                    info = file_stat(folder, name)
                except OSError:
                    continue
                is_dir = stat.S_ISDIR(info.st_mode)
                if wanted in name.casefold():
                    hits.append({"path": file_show("/".join([*below, name])), "name": file_show(name), "dir": is_dir,
                                 "size": info.st_size if stat.S_ISREG(info.st_mode) else None, "mtime": int(info.st_mtime)})
                if len(hits) >= FILE_SEARCH_HITS or state["seen"] >= FILE_SEARCH_SEEN or time.monotonic() > deadline:
                    state["truncated"] = True
                elif is_dir and depth < FILE_MAX_DEPTH:
                    try:
                        inner = file_dir(folder, name)
                    except (OSError, Refused):
                        continue
                    try:
                        walk(inner, [*below, name], depth + 1)
                    finally:
                        os.close(inner)

        start = file_open(fd, parts)
        walk(start, parts, 0)
        return {"hits": hits, "truncated": state["truncated"]}

    try:
        found = file_as_user(look)
    finally:
        os.close(fd)
    return {"search": {"root": row["id"], "path": "/".join(parts), "q": text.strip(), **found}}


# ---------------------------------------------------------------- changes that are done at once

def file_items(spec, row):
    """[[name, ...], ...] of the paths a request is about."""
    paths = spec.get("paths")
    if not isinstance(paths, list) or not 0 < len(paths) <= FILE_MAX_ITEMS:
        raise Refused(FILE_BAD_REQUEST)
    items = []
    for path in paths:
        parts = file_parts(path, allow_empty=False, row=row)
        if parts not in items:
            items.append(parts)
    # a folder and something in it: the folder is enough
    return [p for p in items if not any(o != p and p[:len(o)] == o for o in items)]


def file_mkdir(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), row=row)
    name = file_name(spec.get("name"), row, parts)

    def work(report):
        os.mkdir(name, 0o770, dir_fd=file_open(fd, parts))

    try:
        file_as_user(work)
    finally:
        os.close(fd)
    return {"made": {"name": name}}


def file_rename(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    parts = file_parts(spec.get("path"), allow_empty=False, row=row)
    name = file_name(spec.get("name"), row, parts[:-1])
    file_guard(conf, row, [parts])

    def work(report):
        folder = file_open(fd, parts[:-1])
        if name != parts[-1]:
            file_rename_new(folder, parts[-1], folder, name)
            os.fsync(folder)

    try:
        file_as_user(work)
    finally:
        os.close(fd)
    return {"renamed": {"name": name}}


def file_trash_folder(fd, parts):
    """The trash folder that mirrors parts; where a file is in the way of a folder's name, the folder gets a number."""
    try:
        os.mkdir(FILE_TRASH, 0o770, dir_fd=fd)
    except FileExistsError:
        pass
    except PermissionError:
        raise Refused(FILE_NO_TRASH) from None
    current = file_dir(fd, FILE_TRASH)
    if not os.access(".", os.W_OK | os.X_OK, dir_fd=current):
        os.close(current)
        raise Refused(FILE_NO_TRASH)
    for part in parts:
        for number_ in range(1, 100):
            candidate = part if number_ == 1 else file_numbered(part, number_, True)
            try:
                os.mkdir(candidate, 0o770, dir_fd=current)
            except FileExistsError:
                if not stat.S_ISDIR(file_stat(current, candidate).st_mode):
                    continue
            below = file_dir(current, candidate)
            os.close(current)
            current = below
            break
        else:
            raise Refused(FILE_EXISTS)
    return current


def file_to_trash(fd, parts):
    folder = file_open(fd, parts[:-1])
    try:
        if file_stat(folder, parts[-1]).st_dev != os.fstat(fd).st_dev:
            raise Refused(FILE_OTHER_DRIVE)
        if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
            raise Refused(FILE_READONLY)
        target = file_trash_folder(fd, parts[:-1])
        try:
            file_merge(folder, parts[-1], target, parts[-1])
            os.fsync(target)
        finally:
            os.close(target)
        os.fsync(folder)
    finally:
        os.close(folder)


def file_each(items, act):
    """Runs act on each; when one fails after others succeeded, the answer says how far it got."""
    done = 0
    for parts in items:
        try:
            with file_errors():
                act(parts)
        except Refused as exc:
            if not done:
                raise
            raise Refused(f"{exc} Antal, der nåede igennem før fejlen: {done}.") from None
        done += 1
    return done


def file_trash(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    file_guard(conf, row, items)
    try:
        done = file_as_user(lambda report: file_each(items, lambda parts: file_to_trash(fd, parts)))
    finally:
        os.close(fd)
    return {"deleted": done}


def file_restore(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)

    def back(parts):
        source = file_open(fd, [FILE_TRASH, *parts[:-1]])
        try:
            file_stat(source, parts[-1])
            target = file_open(fd, parts[:-1], create=True)
            try:
                file_merge(source, parts[-1], target, parts[-1])
                os.fsync(target)
            finally:
                os.close(target)
        finally:
            os.close(source)
        for length in range(len(parts) - 1, 0, -1):  # empty folders left in the trash
            above = file_open(fd, [FILE_TRASH, *parts[:length - 1]])
            try:
                os.rmdir(parts[length - 1], dir_fd=above)
            except OSError:
                break
            finally:
                os.close(above)

    try:
        done = file_as_user(lambda report: file_each(items, back))
    finally:
        os.close(fd)
    return {"restored": done}


def file_transfer_plan(conf, spec, move):
    """Checks a move or copy as far as it can without touching anything: (rows, open folders, items, destination)."""
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    to_row, to_fd = file_root(conf, spec.get("to_root") or spec.get("root"))
    target = file_parts(spec.get("to"), row=to_row)
    if move:
        file_guard(conf, row, items)
    for parts in items:
        if not target and (parts[-1] == FILE_TRASH or parts[-1] in to_row["deny"]):
            raise Refused(FILE_BAD_NAME)
        if path_inside(os.path.join(to_row["path"], *target), os.path.join(row["path"], *parts)):
            raise Refused(FILE_INSIDE)
    return row, fd, to_row, to_fd, items, target


def file_check_transfer(fd, to_fd, items, target, move):
    """As the files user: is everything there, writable and, for a move, free of name clashes? True: one drive."""
    dest = file_open(to_fd, target)
    if not os.access(".", os.W_OK | os.X_OK, dir_fd=dest):
        raise Refused(FILE_READONLY)
    same, names = True, set()
    for parts in items:
        folder = file_open(fd, parts[:-1])
        try:
            info = file_stat(folder, parts[-1])
            if move:
                if os.path.samestat(os.fstat(folder), os.fstat(dest)):
                    raise Refused(FILE_SAME)
                if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
                    raise Refused(FILE_READONLY)
                if file_exists(dest, parts[-1]) or parts[-1] in names:
                    raise Refused(FILE_EXISTS)
                names.add(parts[-1])
                same = same and info.st_dev == os.fstat(dest).st_dev
        finally:
            os.close(folder)
    return same


def file_label(items):
    return file_show(items[0][-1])[:80] + (f" (+{len(items) - 1})" if len(items) > 1 else "")


def file_move(conf, spec):
    """At once on one drive; between drives it becomes a job."""
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move=True)

    def work(report):
        if not file_check_transfer(fd, to_fd, items, target, True):
            return None
        dest = file_open(to_fd, target)

        def rename(parts):
            folder = file_open(fd, parts[:-1])
            try:
                file_rename_new(folder, parts[-1], dest, parts[-1])
                os.fsync(folder)
            finally:
                os.close(folder)

        done = file_each(items, rename)
        os.fsync(dest)
        return done

    try:
        done = file_as_user(work)
    finally:
        os.close(fd)
        os.close(to_fd)
    if done is None:
        return file_queue(conf, "file-move", spec.get("root"), items, to_row["id"], target)
    return {"moved": done}


def file_copy(conf, spec):
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move=False)
    try:
        file_as_user(lambda report: file_check_transfer(fd, to_fd, items, target, False))
    finally:
        os.close(fd)
        os.close(to_fd)
    return file_queue(conf, "file-copy", spec.get("root"), items, to_row["id"], target)


def file_queue(conf, what, root, items, to_root=None, target=None, trash=False):
    paths = None if items is None else ["/".join(p) for p in items]
    spec = {"root": root, "paths": paths, "to_root": to_root, "to": "/".join(target or []), "trash": trash}
    return queue_job(conf, "files", what, spec, label=file_label(items) if items else "Papirkurven",
                     files={"to_root": to_root, "to": spec["to"]})


def file_purge(conf, spec):
    """For good: from the trash, or straight from the folder."""
    row, fd = file_root(conf, spec.get("root"))
    items = file_items(spec, row)
    trash = spec.get("trash") is True
    if not trash:
        file_guard(conf, row, items)

    def check(report):
        for parts in items:
            file_stat(file_open(fd, ([FILE_TRASH] if trash else []) + parts[:-1]), parts[-1])

    try:
        file_as_user(check)
    finally:
        os.close(fd)
    return file_queue(conf, "file-delete", row["id"], items, trash=trash)


def file_empty(conf, spec):
    row, fd = file_root(conf, spec.get("root"))
    os.close(fd)
    return file_queue(conf, "file-delete", row["id"], None, trash=True)


# ---------------------------------------------------------------- jobs: copy, move between drives, delete for good

def file_measure(fd, name, depth=0):
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    info = file_stat(fd, name)
    if stat.S_ISREG(info.st_mode):
        return info.st_size
    if not stat.S_ISDIR(info.st_mode):
        return 0
    inner = file_dir(fd, name)
    try:
        return sum(file_measure(inner, child, depth + 1) for child in os.listdir(inner)
                   if not child.startswith(FILE_HIDDEN))
    finally:
        os.close(inner)


def file_key(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def file_progress_tick(state, force=False):
    if state["report"] and (force or time.monotonic() - state["told"] >= 2):
        state["told"] = time.monotonic()
        state["report"]({"done": state["done"], "total": state["total"]})


def file_copy_data(sfd, sname, dfd, dname, state):
    source = os.open(sname, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=sfd)
    try:
        info = os.fstat(source)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(FILE_NOT_FILE)
        os.set_blocking(source, True)
        out = os.open(dname, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660, dir_fd=dfd)
        try:
            while True:
                chunk = os.read(source, FILE_CHUNK)
                if not chunk:
                    break
                file_write(out, chunk)
                state["done"] += len(chunk)
                state["unchecked"] += len(chunk)
                if state["unchecked"] >= FILE_CHECK_BYTES:
                    state["unchecked"] = 0
                    if file_free(out) < state["spare"]:
                        raise Refused(FILE_NO_ROOM)
                file_progress_tick(state)
            file_keep(out, dfd, info)
            os.fsync(out)
        finally:
            os.close(out)
        if file_key(os.fstat(source)) == file_key(info):  # changed while we read it: a move leaves it where it is
            state["copied"].add(file_key(info))
    finally:
        os.close(source)


def file_keep(target, folder, info):
    """The folder's group and the old times on a copy, where the drive can."""
    for change in (lambda: os.fchown(target, -1, os.fstat(folder).st_gid),
                   lambda: os.utime(target, ns=(info.st_atime_ns, info.st_mtime_ns))):
        try:
            change()
        except OSError:
            pass


def file_copy_entry(sfd, sname, dfd, dname, state, depth=0):
    if depth > FILE_MAX_DEPTH:
        raise Refused(FILE_TOO_DEEP)
    info = file_stat(sfd, sname)
    if stat.S_ISDIR(info.st_mode):
        os.mkdir(dname, 0o770, dir_fd=dfd)
        source = file_dir(sfd, sname)
        try:
            target = file_dir(dfd, dname)
            try:
                for child in os.listdir(source):
                    if not child.startswith(FILE_HIDDEN):
                        file_copy_entry(source, child, target, child, state, depth + 1)
                file_keep(target, dfd, info)
                os.fsync(target)
            finally:
                os.close(target)
        finally:
            os.close(source)
    elif stat.S_ISREG(info.st_mode):
        file_copy_data(sfd, sname, dfd, dname, state)
    elif stat.S_ISLNK(info.st_mode):
        try:  # the link itself is copied, never what it points at
            os.symlink(os.readlink(sname, dir_fd=sfd), dname, dir_fd=dfd)
            state["copied"].add(file_key(info))
        except OSError:
            state["skipped"] += 1
    else:
        state["skipped"] += 1


def file_remove_copied(fd, name, copied, depth=0):
    """Deletes the source of a move, but only what is known to be at the destination. False: something stayed."""
    info = file_stat(fd, name)
    if not stat.S_ISDIR(info.st_mode):
        if file_key(info) not in copied:
            return False
        os.unlink(name, dir_fd=fd)
        return True
    if info.st_dev != os.fstat(fd).st_dev or depth > FILE_MAX_DEPTH:
        return False
    inner = file_dir(fd, name)
    try:
        everything = True
        for child in os.listdir(inner):
            try:
                everything = file_remove_copied(inner, child, copied, depth + 1) and everything
            except (OSError, Refused):
                everything = False
    finally:
        os.close(inner)
    if everything:
        os.rmdir(name, dir_fd=fd)
    return everything


def file_transfer(fd, to_fd, items, target, spare, jid, move, report):
    """Each item is built under a hidden name and renamed when it is whole. A source goes only after that is on the disk."""
    dest = file_open(to_fd, target)
    total = 0
    for parts in items:
        folder = file_open(fd, parts[:-1])
        try:
            total += file_measure(folder, parts[-1])
        finally:
            os.close(folder)
    if file_free(dest) - total < spare:
        raise Refused(FILE_NO_ROOM)
    state = {"done": 0, "total": total, "told": 0, "unchecked": 0, "spare": spare, "report": report, "copied": set(),
             "skipped": 0}
    part = FILE_COPY_PART + jid
    notes = []
    file_progress_tick(state, force=True)

    def one(parts):
        folder = file_open(fd, parts[:-1])
        try:
            name = parts[-1]
            if move and file_exists(dest, name):
                raise Refused(FILE_EXISTS)
            state["copied"], skipped = set(), state["skipped"]
            file_discard(dest, part)
            try:
                file_copy_entry(folder, name, dest, part, state)
                os.fsync(dest)
                file_place_new(dest, part, dest, name)
            except BaseException:
                try:
                    file_discard(dest, part)
                except (OSError, Refused):
                    pass
                raise
            os.fsync(dest)
            if state["skipped"] > skipped:
                notes.append(FILE_SKIPPED)
            if move:
                try:
                    gone = state["skipped"] == skipped and file_remove_copied(folder, name, state["copied"])
                except (OSError, Refused):
                    gone = False
                if not gone:
                    notes.append(FILE_LEFT)
                os.fsync(folder)
        finally:
            os.close(folder)

    file_each(items, one)
    file_progress_tick(state, force=True)
    return {"note": " ".join(dict.fromkeys(notes))}


def file_job_progress(job, doing):
    def update(progress):
        share = min(100, progress["done"] * 100 // progress["total"]) if progress["total"] else 0
        job.save(step=f"{doing} ({share} %)", done=progress["done"], total=progress["total"])
    return update


def work_file_transfer(conf, job, spec, move):
    if not spec:
        raise Refused(FILE_BAD_REQUEST)
    _row, fd, to_row, to_fd, items, target = file_transfer_plan(conf, spec, move)
    doing = "Flytter" if move else "Kopierer"
    job.step(doing)
    try:
        result = file_as_user(lambda report: file_transfer(fd, to_fd, items, target, to_row["spare"] * 1e9,
                                                           job.data["id"], move, report), file_job_progress(job, doing))
    except Refused:
        try:  # the child may have been killed before it could clear its half copy away
            file_as_user(lambda report: file_discard(file_open(to_fd, target), FILE_COPY_PART + job.data["id"]))
        except (Refused, OSError):
            pass
        raise
    finally:
        os.close(fd)
        os.close(to_fd)
    if result["note"]:
        job.say(result["note"])
        job.save(note=result["note"])


def work_file_copy(conf, job, spec):
    work_file_transfer(conf, job, spec, move=False)


def work_file_move(conf, job, spec):
    work_file_transfer(conf, job, spec, move=True)


def work_file_delete(conf, job, spec):
    if not spec:
        raise Refused(FILE_BAD_REQUEST)
    row, fd = file_root(conf, spec.get("root"))
    trash = spec.get("trash") is True
    items = None if spec.get("paths") is None and trash else file_items(spec, row)
    if not trash:
        file_guard(conf, row, items)
    job.step("Sletter")

    def work(report):
        if items is None:
            if not file_exists(fd, FILE_TRASH):
                return 0
            bin_ = file_dir(fd, FILE_TRASH)
            return file_each([[name] for name in os.listdir(bin_)], lambda parts: file_remove(bin_, parts[0]))

        def gone(parts):
            folder = file_open(fd, ([FILE_TRASH] if trash else []) + parts[:-1])
            try:
                file_remove(folder, parts[-1])
                os.fsync(folder)
            finally:
                os.close(folder)

        return file_each(items, gone)

    try:
        file_as_user(work)
    finally:
        os.close(fd)


def recover_file_job(job, text):
    job["error"] = text
    save_job(job)


def recover_file_transfer(conf, job):
    """A dead copy or move leaves only its hidden part; no source is ever touched here."""
    moved = job.get("what") == "file-move"
    recover_file_job(job, "Flytningen blev afbrudt. Intet er tabt: det, der ikke nåede over, ligger, hvor det var."
                     if moved else "Kopieringen blev afbrudt. De halve filer er ryddet væk; start den igen.")
    info = job.get("files") or {}
    if not info.get("to_root") or not JOB_ID.fullmatch(str(job.get("id"))):
        return
    _row, fd = file_root(conf, info["to_root"], make=False)
    try:
        target = file_parts(info.get("to"), row=_row)
        file_as_user(lambda report: file_discard(file_open(fd, target), FILE_COPY_PART + job["id"]))
    finally:
        os.close(fd)


def recover_file_delete(conf, job):
    recover_file_job(job, "Sletningen blev afbrudt. Noget kan ligge der endnu; slet det igen.")


def file_job_row(job):
    return {k: job.get(k) for k in ("id", "what", "label", "state", "step", "error", "note", "done", "total", "started",
                                    "finished")}


def file_job_list(conf):
    settle_app(conf, "files", False)
    return {"jobs": [file_job_row(j) for j in all_jobs() if j.get("what") in FILE_JOBS][:20]}


def file_job_one(conf, jid):
    settle_app(conf, "files", False)
    job = read_job(jid)
    if job.get("what") not in FILE_JOBS:
        raise Refused(FILE_UNKNOWN_JOB)
    return {"job": file_job_row(job)}


def file_job_cancel(conf, jid):
    job = read_job(jid)
    if job.get("what") not in FILE_JOBS:
        raise Refused(FILE_UNKNOWN_JOB)
    if job.get("state") not in ("queued", "running"):
        raise Refused("Jobbet er allerede færdigt.")
    run(["systemctl", "stop", f"kiosk-warden-job-{jid}.service"], timeout=60)
    with Lock("files", 10) as lock:
        if not lock.got:
            raise Refused("Jobbet kunne ikke stoppes. Prøv igen om lidt.")
        job = read_job(jid)
        if job.get("state") in ("queued", "running"):
            job.update(state="failed", finished=now())
            try:
                recover_other(conf, job)
                job["error"] = "Afbrudt."
            except Refused as exc:
                job["error"] = f"Afbrudt. Oprydning: {exc}"
            save_job(job)
    return {"cancelled": True}


# ---------------------------------------------------------------- streams: download, zip, upload

def file_line(**data):
    file_write(FILE_STDOUT, (json.dumps(data) + "\n").encode("ascii"))


def file_image_type(head):
    for start, kind in ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"),
                        (b"GIF89a", "image/gif")):
        if head.startswith(start):
            return kind
    return "image/webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else "application/octet-stream"


def file_download(conf, rid, path, area, thumb):
    """One regular file. After the first line nothing else may reach standard output, so every failure ends with exit 3."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, allow_empty=False, row=row)
    file_drop()
    with file_errors():
        folder = file_open(fd, ([FILE_TRASH] if area == "trash" else []) + parts[:-1])
        if stat.S_ISLNK(file_stat(folder, parts[-1]).st_mode):
            raise Refused(FILE_LINK)
        source = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        info = os.fstat(source)
        if not stat.S_ISREG(info.st_mode):
            raise Refused(FILE_NOT_FILE)
        os.set_blocking(source, True)
        kind = file_image_type(os.pread(source, 16, 0))
    if thumb == "thumb" and (not kind.startswith("image/") or info.st_size > FILE_THUMB_BYTES):
        raise Refused(FILE_NO_THUMB)
    file_line(ok=True, name=file_show(parts[-1]), size=info.st_size, type=kind)
    try:
        left = info.st_size
        while left:
            chunk = os.read(source, min(FILE_CHUNK, left))
            if not chunk:
                break  # the file got shorter: the browser notices that bytes are missing
            file_write(FILE_STDOUT, chunk)
            left -= len(chunk)
    except BaseException:
        sys.exit(3)
    finally:
        os.close(source)


def file_zip_add(archive, fd, name, inside, depth=0):
    info = file_stat(fd, name)
    if stat.S_ISDIR(info.st_mode):
        if depth > FILE_MAX_DEPTH:
            raise Refused(FILE_TOO_DEEP)
        inner = file_dir(fd, name)
        try:
            names = [n for n in os.listdir(inner) if not n.startswith(FILE_HIDDEN)]
            if not names:
                archive.writestr(zipfile.ZipInfo(file_show(inside) + "/"), b"")
            for child in sorted(names):
                file_zip_add(archive, inner, child, f"{inside}/{child}", depth + 1)
        finally:
            os.close(inner)
    elif stat.S_ISREG(info.st_mode):
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            if not stat.S_ISREG(os.fstat(source).st_mode):
                return
            os.set_blocking(source, True)
            when = time.localtime(min(max(info.st_mtime, 315619200), 4102444800))[:6]
            entry = zipfile.ZipInfo(file_show(inside), when)
            entry.compress_type = zipfile.ZIP_DEFLATED
            with archive.open(entry, "w", force_zip64=True) as out:
                while True:
                    chunk = os.read(source, FILE_CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
        finally:
            os.close(source)


def file_zip(conf, rid, path, area, names):
    """Several files or whole folders as one zip, made while it is sent."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, row=row)
    if not 0 < len(names) <= FILE_MAX_ZIP:
        raise Refused(FILE_BAD_REQUEST)
    if any("/" in name or not name for name in names):
        raise Refused(FILE_BAD_PATH)
    wanted = [file_parts("/".join([*parts, name]), allow_empty=False, row=row)[-1] for name in names]
    wanted = list(dict.fromkeys(wanted))
    file_drop()
    with file_errors():
        folder = file_open(fd, ([FILE_TRASH] if area == "trash" else []) + parts)
        for name in wanted:
            file_stat(folder, name)
    title = wanted[0] if len(wanted) == 1 else (parts[-1] if parts else "filer")
    file_line(ok=True, name=file_show(title) + ".zip", size=None, type="application/zip")
    archive = None
    try:
        with os.fdopen(FILE_STDOUT, "wb", closefd=False) as out:
            archive = zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1)
            for name in wanted:
                file_zip_add(archive, folder, name, name)
            archive.close()
    except BaseException:
        print(traceback.format_exc(), file=sys.stderr)
        if archive:
            archive.fp = None  # a broken zip must not get its table of contents later
        sys.exit(3)


def file_link_new(sfd, part, dfd, name):
    """Gives a finished upload its name without ever replacing anything. Returns the name."""
    for number_ in range(1, 1000):
        candidate = name if number_ == 1 else file_numbered(name, number_, False)
        try:
            try:
                os.link(part, candidate, src_dir_fd=sfd, dst_dir_fd=dfd, follow_symlinks=False)
            except FileExistsError:
                raise
            except OSError as exc:
                if exc.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK, errno.EACCES):
                    raise
                file_rename_new(sfd, part, dfd, candidate)  # exfat and ntfs have no hard links
            return candidate
        except FileExistsError:
            continue
    raise Refused(FILE_EXISTS)


def file_upload(conf, rid, path, name, size, mode):
    """Exactly size bytes from standard input. The real name appears only when all of them are safely on the disk."""
    row, fd = file_root(conf, rid)
    parts = file_parts(path, row=row)
    name = file_name(name, row, parts)
    if not (size.isascii() and size.isdigit() and len(size) < 16) or mode not in ("keep", "replace"):
        raise Refused(FILE_BAD_REQUEST)
    size, spare = int(size), row["spare"] * 1e9
    if size > FILE_MAX_UPLOAD:
        raise Refused(FILE_TOO_BIG)
    shared = mode == "replace" and any(path_inside(o["path"], os.path.join(row["path"], *parts, name))
                                       for o in file_roots(conf))
    file_drop()
    with file_errors():
        folder = file_open(fd, parts)
        file_sweep_root(fd)
        file_sweep(folder)
        if mode == "replace" and file_exists(folder, name) and (shared or stat.S_ISDIR(file_stat(folder, name).st_mode)):
            raise Refused(FILE_EXISTS)
        if not os.access(".", os.W_OK | os.X_OK, dir_fd=folder):
            raise Refused(FILE_READONLY)
        if file_free(folder) - size < spare:
            raise Refused(FILE_NO_ROOM)
        staging = folder
        try:
            os.mkdir(FILE_STAGING, 0o700, dir_fd=fd)
        except OSError:
            pass
        try:
            own = file_dir(fd, FILE_STAGING)
            if os.fstat(own).st_dev == os.fstat(folder).st_dev and os.access(".", os.W_OK | os.X_OK, dir_fd=own):
                staging = own
        except (OSError, Refused):
            pass
        part = FILE_UPLOAD_PART + secrets.token_hex(8)
        out = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660, dir_fd=staging)
        try:
            fcntl.flock(out, fcntl.LOCK_EX)
            left, unchecked = size, 0
            while left:
                chunk = os.read(FILE_STDIN, min(FILE_CHUNK, left))
                if not chunk:
                    raise Refused(FILE_CUT)
                file_write(out, chunk)
                left -= len(chunk)
                unchecked += len(chunk)
                if unchecked >= FILE_CHECK_BYTES:
                    unchecked = 0
                    if file_free(out) < spare:
                        raise Refused(FILE_NO_ROOM)
            try:
                os.fchown(out, -1, os.fstat(folder).st_gid)
            except OSError:
                pass
            os.fsync(out)
            if mode == "replace" and file_exists(folder, name):
                file_to_trash(fd, [*parts, name])  # the old one can be fetched back
            final = file_link_new(staging, part, folder, name)
            os.fsync(folder)
        finally:
            try:
                os.unlink(part, dir_fd=staging)
            except OSError:
                pass
            os.close(out)
    return {"file": {"name": final, "size": size}}


# ---------------------------------------------------------------- the commands

FILE_REQUESTS = {"list": file_list, "search": file_search, "mkdir": file_mkdir, "rename": file_rename, "move": file_move,
                 "copy": file_copy, "delete": file_trash, "restore": file_restore, "purge": file_purge,
                 "empty": file_empty}


def file_command(conf, args):
    verb = args[1] if len(args) > 1 else ""
    if verb == "download" and len(args) == 6:
        return file_download(conf, *args[2:])
    if verb == "zip" and len(args) >= 6:
        return file_zip(conf, args[2], args[3], args[4], args[5:])
    if verb == "upload" and len(args) == 7:
        return file_upload(conf, *args[2:])
    if verb == "roots" and len(args) == 2:
        return file_rows(conf)
    if verb == "jobs" and len(args) == 2:
        return file_job_list(conf)
    if verb in ("job", "cancel") and len(args) == 3 and JOB_ID.fullmatch(args[2]):
        return (file_job_one if verb == "job" else file_job_cancel)(conf, args[2])
    if verb in FILE_REQUESTS and len(args) == 2:
        spec = read_stdin()
        if not isinstance(spec, dict) or not isinstance(spec.get("root"), str):
            raise Refused(FILE_BAD_REQUEST)
        with file_errors():
            return FILE_REQUESTS[verb](conf, spec)
    raise Refused("Ukendt handling.")


HANDLERS["files"] = file_command
WORK["file-copy"] = work_file_copy
WORK["file-move"] = work_file_move
WORK["file-delete"] = work_file_delete
RECOVER["file-copy"] = recover_file_transfer
RECOVER["file-move"] = recover_file_transfer
RECOVER["file-delete"] = recover_file_delete
AT_BOOT.append(file_boot)
