# Copies of folders to another drive or a network drive, with older versions kept. Its own copy engine, not rsync: every
# name is opened relative to an already open folder and never through a link, so nobody who may write in a shared folder can
# lead root anywhere else while a copy runs, and nothing can be written to the system disk when a drive is away (all writing
# goes through the folder that was opened on the drive). A version is a plain folder tree; files that did not change are hard
# links to the version before, where the drive can do that.
#   <drive>/KioskWarden-backup/<copy>/.kw-backup.json        which copy this folder belongs to
#   <drive>/KioskWarden-backup/<copy>/.partial/              the version being made; it is carried on after a power cut
#   <drive>/KioskWarden-backup/<copy>/versions/<date_time>/  one finished version
# What is known about the versions is kept on the system disk too, so the page never has to touch the drive to list them.
FBACKUP_FOLDER = "KioskWarden-backup"
FBACKUP_DIR = "/etc/kiosk-warden/folderbackup"
FBACKUP_UNITS = "/etc/systemd/system"
FBACKUP_UNIT = "kiosk-warden-copies"
FBACKUP_MARK = "# Made by Kiosk Warden (folder copies)."
FBACKUP_NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,23}")
FBACKUP_VERSION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{4}(-[0-9]{1,3})?")
FBACKUP_MARKER = ".kw-backup.json"
FBACKUP_PART = ".partial"
FBACKUP_TMP = ".kw-tmp-"
FBACKUP_RESTORE = ".kw-restore-"
FBACKUP_MAX = 12
FBACKUP_MAX_SOURCES = 20
FBACKUP_LIST_MAX = 2000
FBACKUP_CHUNK = 1024 * 1024
FBACKUP_CHECK_SECONDS = 10  # how often a running copy looks for the standby and the drives
FBACKUP_VERIFY_DAYS = 30
FBACKUP_TRIES = 3  # nightly tries before it waits for the next night
FBACKUP_NET_SPARE = 1.0  # GB always left free on a network drive
FBACKUP_MAX_ERRORS = 100  # more files than this that cannot be read: something is wrong with the drive or the connection
FBACKUP_SHRINK = 0.5  # fewer files than this share of the version before: nothing old is deleted until somebody has looked
# Errors that mean the drive or the other machine is gone, or cannot take more: the copy stops and is carried on later.
FBACKUP_FATAL = (errno.ENOSPC, errno.EDQUOT, errno.EROFS, errno.EHOSTDOWN, errno.EHOSTUNREACH, errno.ENOTCONN, errno.ETIMEDOUT,
                 errno.ENODEV, errno.ENXIO, errno.ESTALE, errno.ECONNABORTED, errno.ECONNRESET, errno.ENETDOWN, errno.ENETUNREACH)

FBACKUP_GONE = "Kopien findes ikke længere. Genindlæs siden."
FBACKUP_NO_DRIVE = "Drevet til kopien er ikke sat i eller ikke monteret. Der er ikke skrevet noget."
FBACKUP_WRONG = "Mappen med kopierne findes ikke på drevet. Er det det rigtige drev? Der er ikke skrevet noget."
FBACKUP_NO_SOURCE = "En af mapperne findes ikke længere, eller drevet med den er væk. Der er ikke lavet en ny udgave."
FBACKUP_EMPTY = "Mapperne er tomme. Der er ikke lavet en ny udgave, og de gamle er beholdt."
FBACKUP_SAME_DRIVE = "Kopien skal ligge på et andet drev end de mapper, der kopieres."
FBACKUP_CUT = "Forbindelsen til drevet blev afbrudt. Kopien fortsætter, hvor den slap, næste gang."
FBACKUP_PAUSED = "Reserven går forud. Kopien fortsætter, hvor den slap, når den er stoppet igen."

PLACE_OWN[FBACKUP_FOLDER] = "backups"  # counted as backups, and never shared as part of a whole drive


# ---------------------------------------------------------------- what is stored

def fbackup_record(name):
    if not isinstance(name, str) or not FBACKUP_NAME.fullmatch(name):
        return {}
    row = trusted_json(os.path.join(FBACKUP_DIR, name + ".json"))
    dest, sources = row.get("dest"), row.get("sources")
    if row.get("name") != name or not isinstance(dest, dict) or dest.get("type") not in ("place", "net") \
            or not isinstance(dest.get("id"), str) or not isinstance(sources, list) or not sources \
            or not all(isinstance(s, dict) and all(isinstance(s.get(k), str) for k in ("root", "path", "folder")) for s in sources):
        return {}
    whole = lambda key, default, high: row[key] if type(row.get(key)) is int and 0 <= row[key] <= high else default
    return {"name": name, "title": clean(str(row.get("title") or name), 40), "id": str(row.get("id") or ""),
            "dest": {"type": dest["type"], "id": dest["id"]}, "mount": str(row.get("mount") or ""),
            "sources": [{k: s[k] for k in ("root", "path", "folder", "label", "mount") if isinstance(s.get(k), str)}
                        for s in sources[:FBACKUP_MAX_SOURCES]],
            "enabled": row.get("enabled") is True, "hour": whole("hour", 2, 23), "keep": max(1, whole("keep", 14, 365)),
            "months": whole("months", 6, 120), "created": whole("created", 0, 2 ** 40), "since": whole("since", 0, 2 ** 40)}


def fbackup_records():
    try:
        names = sorted(os.listdir(FBACKUP_DIR))
    except OSError:
        return []
    return [rec for rec in (fbackup_record(n[:-5]) for n in names if n.endswith(".json")) if rec]


def fbackup_save(rec):
    atomic_write(os.path.join(private_dir(FBACKUP_DIR), rec["name"] + ".json"), json.dumps(rec, ensure_ascii=False) + "\n")


def fbackup_state_file(name, kind="json"):
    return os.path.join(state_dir("folderbackup"), f"{name}.{kind}")


def fbackup_state(name):
    return read_json(fbackup_state_file(name))


def fbackup_note(name, **changes):
    """Changes what is known about a copy. A full system disk must not stop the copy itself."""
    with contextlib.suppress(OSError):
        with Lock("fbackup-state", 10):
            data = fbackup_state(name)
            data.update(changes)
            atomic_write(fbackup_state_file(name), json.dumps(data, ensure_ascii=False))


def fbackup_using_net(name):
    """The titles of the copies that read from or write to a network drive."""
    root = "share:net:" + name
    return [rec["title"] for rec in fbackup_records()
            if rec["dest"] == {"type": "net", "id": name} or any(s["root"] == root for s in rec["sources"])]


# ---------------------------------------------------------------- the folders, always through open folders

def fbackup_mount_of(path, mounts=None):
    """(mount point, type) of the file system that holds the path, from the kernel's list. No drive is touched."""
    found = ("", "")
    for target, fstype, _source in net_mounts() if mounts is None else mounts:
        if path_inside(path, target) and len(target) >= len(found[0]):
            found = (target, fstype)  # the last one mounted on a point wins
    return found


def fbackup_other_disk(fd):
    """True when the open folder is not on the system disk."""
    return os.fstat(fd).st_dev != os.stat("/").st_dev


def fbackup_child(fd, name, create=False, mode=0o700):
    """A folder inside an open folder, never through a link. The caller closes it."""
    if create:
        with contextlib.suppress(FileExistsError):
            os.mkdir(name, mode, dir_fd=fd)
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)


def fbackup_walk(fd, parts, create=False):
    """The folder parts below an open folder; a new open folder, also for no parts."""
    here = os.dup(fd)
    try:
        for part in parts:
            there = fbackup_child(here, part, create, 0o770)
            os.close(here)
            here = there
        return here
    except BaseException:
        os.close(here)
        raise


def fbackup_stat(fd, name):
    if fd is None:
        return None
    try:
        return os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def fbackup_remove(fd, name):
    """Removes a file, a link or a whole tree inside an open folder. Links are removed, never followed."""
    info = fbackup_stat(fd, name)
    if info is None:
        return
    if stat.S_ISDIR(info.st_mode):
        shutil.rmtree(name, dir_fd=fd)
    else:
        os.unlink(name, dir_fd=fd)


def fbackup_read_json(fd, name):
    try:
        handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError:
        return {}
    with os.fdopen(handle, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            return {}
        try:
            data = json.loads(fh.read(1_000_000))
        except ValueError:
            return {}
    return data if isinstance(data, dict) else {}


def fbackup_write_json(fd, name, data):
    tmp = FBACKUP_TMP + secrets.token_hex(6)
    handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)


def fbackup_abilities(fd):
    """What the drive can do, tried in the folder itself: {"links", "owners", "symlinks", "cases"}. "cases": two names
    that only differ in capital letters are two files."""
    base = FBACKUP_TMP + secrets.token_hex(6)
    names = [base, base + "-l", base + "-s"]
    found = {"links": False, "owners": False, "symlinks": False, "cases": False}
    handle = os.open(base, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        found["cases"] = fbackup_stat(fd, base.upper()) is None
        with contextlib.suppress(OSError):
            os.link(base, names[1], src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            one, two = os.stat(base, dir_fd=fd), os.stat(names[1], dir_fd=fd)
            found["links"] = one.st_ino == two.st_ino and two.st_nlink > 1
        with contextlib.suppress(OSError):
            os.fchown(handle, 65534, 65534)
            found["owners"] = os.fstat(handle).st_uid == 65534
        with contextlib.suppress(OSError):
            os.symlink("x", names[2], dir_fd=fd)
            found["symlinks"] = True
    finally:
        os.close(handle)
        for name in names:
            with contextlib.suppress(OSError):
                os.unlink(name, dir_fd=fd)
    return found


# ---------------------------------------------------------------- where it comes from and where it goes

def fbackup_source(conf, item, rows=None):
    """(row of the files page, parts below it, path) of one folder to copy. Refuses when it cannot be read for sure."""
    row = next((r for r in (file_roots(conf) if rows is None else rows) if r["id"] == item["root"]), None)
    if not row:
        raise Refused(FBACKUP_NO_SOURCE)
    if row.get("gate"):
        row["gate"]()
    parts = file_parts(item["path"], row=row)
    path = os.path.join(row["path"], *parts)
    if protected_path(path):
        raise Refused(FBACKUP_NO_SOURCE)
    return row, parts, path


def fbackup_open_source(conf, item, rows=None):
    """(open folder, row, mount point) of one folder to copy; the mount it was on when chosen must still be there."""
    row, _parts, path = fbackup_source(conf, item, rows)
    try:
        fd = open_dir("/", *path.strip("/").split("/"))
    except OSError:
        raise Refused(FBACKUP_NO_SOURCE) from None
    mount = fbackup_mount_of(path)[0]
    if item.get("mount") and mount != item["mount"]:  # an empty folder where a drive used to be is not the folder
        os.close(fd)
        raise Refused(FBACKUP_NO_SOURCE)
    return fd, row, mount


def fbackup_dest_root(conf, dest):
    """(path of the drive's top, GB to keep free) of where a copy may go. Looks at the drive only after it has answered."""
    if dest["type"] == "net":
        rec = net_record(dest["id"])
        if not rec:
            raise Refused(FBACKUP_NO_DRIVE)
        if not rec["write"]:
            raise Refused(NET_READ_ONLY)
        net_gate(dest["id"])
        return net_point(dest["id"]), FBACKUP_NET_SPARE
    place = next((p for p in conf["places"] if p["id"] == dest["id"] and p["id"] != "system"), None)
    if not place:
        raise Refused(FBACKUP_NO_DRIVE)
    return place["path"], place["min_free_gb"]


def fbackup_open_dest(conf, rec, create=False):
    """(open folder of this copy on the drive, mount point, GB to keep free). The drive must be there every single time:
    mounted, the same one as when the copy was made, not the system disk, and holding this copy's mark."""
    root, spare = fbackup_dest_root(conf, rec["dest"])
    mount, fstype = fbackup_mount_of(root)
    if mount in ("", "/") or fstype == "autofs" or rec.get("mount") and mount != rec["mount"]:
        raise Refused(FBACKUP_NO_DRIVE)
    fds = []
    try:
        fds.append(open_dir("/", *root.strip("/").split("/")))
        if not fbackup_other_disk(fds[0]):
            raise Refused(FBACKUP_NO_DRIVE)
        fds.append(fbackup_child(fds[0], FBACKUP_FOLDER, create))
        fds.append(fbackup_child(fds[1], rec["name"], create))
    except FileNotFoundError:
        raise Refused(FBACKUP_WRONG) from None
    except OSError as exc:
        raise Refused(file_error(exc)) from None
    else:
        base = fds.pop()
    finally:
        for fd in fds:
            os.close(fd)
    try:
        marker = fbackup_read_json(base, FBACKUP_MARKER)
        if create and not marker:
            fbackup_write_json(base, FBACKUP_MARKER, {"id": rec["id"], "name": rec["name"]})
        elif marker.get("id") != rec["id"]:
            raise Refused(FBACKUP_WRONG)
    except OSError as exc:
        os.close(base)
        raise Refused(file_error(exc)) from None
    except BaseException:
        os.close(base)
        raise
    return base, mount, spare


def fbackup_versions(base):
    """The finished versions on the drive, newest first, with what their lists say."""
    try:
        folder = fbackup_child(base, "versions")
    except FileNotFoundError:
        return []
    try:
        rows = []
        names = set(os.listdir(folder))
        for name in names:
            info = fbackup_stat(folder, name)
            if not FBACKUP_VERSION.fullmatch(name) or info is None or not stat.S_ISDIR(info.st_mode):
                continue
            note = fbackup_read_json(folder, name + ".json") if name + ".json" in names else {}
            count = lambda key: note[key] if type(note.get(key)) is int else 0
            rows.append({"version": name, "files": count("files"), "bytes": count("bytes"), "errors": count("errors"),
                         "complete": note.get("complete") is True, "owned": note.get("owned") is True,
                         "sources": [s for s in note.get("sources") or [] if isinstance(s, dict)
                                     and all(isinstance(s.get(k), str) for k in ("folder", "root", "path"))]})
        return sorted(rows, key=lambda r: fbackup_order(r["version"]), reverse=True)
    finally:
        os.close(folder)


def fbackup_order(version):
    """2026-12-30_0200-10 comes after -9: the number after the minute is a number."""
    stem, _, extra = version[10:].partition("-")
    return version[:10] + stem, int(extra or 0)


# ---------------------------------------------------------------- the copy

class FbackupRun:
    """One running job: its counters, and the checks that stop it."""

    def __init__(self, conf, job, checks):
        self.conf, self.job, self.checks = conf, job, checks  # checks: [(mount point, type)] that must stay as they are
        self.files = self.bytes = self.copied = self.linked = self.errors = self.skipped = 0
        self.notes = []
        self.next = 0.0
        self.abilities = {"links": False, "owners": False, "symlinks": True, "cases": True}
        self.cannot = 0  # files whose name or size the drive cannot take
        self.bad = set()
        self.room = None  # (open folder on the drive, bytes to keep free)

    def look(self, force=False):
        """Every few seconds: is the standby wanted, are the drives still there, is there still room?"""
        if not force and time.monotonic() < self.next:
            return
        self.next = time.monotonic() + FBACKUP_CHECK_SECONDS
        if net_standby_busy(self.conf):
            raise Refused(FBACKUP_PAUSED)
        mounts = net_mounts()
        for point, fstype in self.checks:
            if fbackup_mount_of(point, mounts) != (point, fstype):
                raise Refused(FBACKUP_CUT)
        if self.room:
            fd, spare = self.room
            info = os.fstatvfs(fd)
            if info.f_bavail * info.f_frsize < spare:
                raise Refused("Der er ikke plads til mere på drevet. Intet gammelt er slettet for at gøre plads.")
        if self.job:
            self.job.step(f"Arbejder: {self.files} filer set")

    def problem(self, rel, exc):
        """One file that could not be copied. A drive that is gone ends the whole run instead."""
        if exc.errno in (errno.EINVAL, errno.ENAMETOOLONG, errno.EFBIG, errno.EILSEQ):
            self.refuse(rel)  # the same every night: said, but it does not make every version unfinished
            return
        if exc.errno in FBACKUP_FATAL:
            raise Refused(FBACKUP_CUT if exc.errno not in (errno.ENOSPC, errno.EDQUOT) else
                          "Der er ikke plads til mere på drevet. Intet gammelt er slettet for at gøre plads.")
        self.errors += 1
        if self.errors > FBACKUP_MAX_ERRORS:  # over a dead connection every file would take half a minute to fail
            raise Refused("For mange filer kunne ikke læses. Tjek drevet og forbindelsen. De gamle udgaver er beholdt.")
        if len(self.notes) < 20:
            self.notes.append(clean("/".join(rel), 200))
        if self.job:
            self.job.say(f"Kunne ikke kopiere {clean('/'.join(rel), 200)}: {exc.strerror or exc.errno}")


    def refuse(self, rel):
        self.cannot += 1
        if len(self.notes) < 20:
            self.notes.append(clean("/".join(rel), 200))
        if self.job:
            self.job.say(f"Kan ikke ligge på det drev (navnet eller størrelsen): {clean('/'.join(rel), 200)}")


def fbackup_same(one, two, owners):
    """Whether two files can be taken to be the same: size and time, and who owns them where the drive keeps that."""
    if one is None or not stat.S_ISREG(one.st_mode) or one.st_size != two.st_size or abs(one.st_mtime - two.st_mtime) > 2:
        return False
    return not owners or (one.st_uid, one.st_gid, one.st_mode & 0o777) == (two.st_uid, two.st_gid, two.st_mode & 0o777)


def fbackup_skip(name, depth, deny):
    return name.startswith(FILE_HIDDEN) or depth == 0 and (name in (FILE_TRASH, FBACKUP_FOLDER, "lost+found") or name in deny)


def fbackup_measure(run_, src, prev, part, rel, deny, depth=0):
    """(files, bytes that will have to be written) without writing anything."""
    files = need = 0
    run_.look()
    for name in os.listdir(src):
        if fbackup_skip(name, depth, deny) or depth > FILE_MAX_DEPTH:
            continue
        try:
            info = fbackup_stat(src, name)
            if info is None:
                continue
            if stat.S_ISREG(info.st_mode):
                files += 1
                have = fbackup_stat(part, name)
                if not fbackup_same(have, info, run_.abilities["owners"]) and not (
                        run_.abilities["links"] and fbackup_same(fbackup_stat(prev, name), info, run_.abilities["owners"])
                        and "/".join([*rel, name]) not in run_.bad):
                    need += info.st_size
                continue
            if not stat.S_ISDIR(info.st_mode) or info.st_dev != os.fstat(src).st_dev:
                continue
            inner = [fbackup_child(src, name)]
            try:
                for other in (prev, part):
                    there = fbackup_stat(other, name)
                    inner.append(fbackup_child(other, name) if there and stat.S_ISDIR(there.st_mode) else None)
                more, bytes_ = fbackup_measure(run_, *inner, [*rel, name], deny, depth + 1)
                files, need = files + more, need + bytes_
            finally:
                for fd in inner:
                    if fd is not None:
                        os.close(fd)
        except OSError as exc:
            if exc.errno in FBACKUP_FATAL:
                raise Refused(FBACKUP_CUT) from None
    return files, need


def fbackup_data(run_, source, target):
    """Copies the bytes of an open file into another; the number copied."""
    done = 0
    while True:
        chunk = os.read(source, FBACKUP_CHUNK)
        if not chunk:
            return done
        view = memoryview(chunk)
        while view:
            view = view[os.write(target, view):]
        done += len(chunk)
        run_.look()


def fbackup_file(run_, src, prev, dst, name, info, rel):
    """One file into the new version: kept from an earlier try, linked to the version before, or copied under another name
    first, so no half file ever has the real name. An existing file is never written into (it may be an older version too)."""
    owners = run_.abilities["owners"]
    run_.files += 1
    run_.bytes += info.st_size
    have = fbackup_stat(dst, name)
    if fbackup_same(have, info, owners):
        return
    if have is not None and stat.S_ISDIR(have.st_mode):
        fbackup_remove(dst, name)
    tmp = FBACKUP_TMP + secrets.token_hex(6)
    try:
        if run_.abilities["links"] and "/".join(rel) not in run_.bad and fbackup_same(fbackup_stat(prev, name), info, owners):
            try:
                os.link(name, tmp, src_dir_fd=prev, dst_dir_fd=dst, follow_symlinks=False)
                os.replace(tmp, name, src_dir_fd=dst, dst_dir_fd=dst)
                run_.linked += 1
                return
            except OSError as exc:
                if exc.errno in FBACKUP_FATAL:
                    raise
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
        try:
            opened = os.fstat(source)
            if not stat.S_ISREG(opened.st_mode):
                run_.skipped += 1
                return
            target = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
            try:
                fbackup_data(run_, source, target)
                if owners:
                    os.fchown(target, opened.st_uid, opened.st_gid)
                with contextlib.suppress(OSError):
                    os.fchmod(target, opened.st_mode & 0o777)
                with contextlib.suppress(OSError):
                    os.posix_fadvise(target, 0, 0, os.POSIX_FADV_DONTNEED)  # the standby and the screen keep their memory
            finally:
                os.close(target)
            os.utime(tmp, ns=(opened.st_atime_ns, opened.st_mtime_ns), dir_fd=dst, follow_symlinks=False)
            os.replace(tmp, name, src_dir_fd=dst, dst_dir_fd=dst)
            run_.copied += 1
        finally:
            with contextlib.suppress(OSError):
                os.posix_fadvise(source, 0, 0, os.POSIX_FADV_DONTNEED)
            os.close(source)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp, dir_fd=dst)


def fbackup_tree(run_, src, prev, dst, rel, deny, depth=0):
    """Makes dst the same as src. What is in dst from an earlier try and no longer in src is taken out of dst only."""
    run_.look()
    wanted, folded = set(), set()
    for name in sorted(os.listdir(src)):
        if fbackup_skip(name, depth, deny):
            continue
        here = [*rel, name]
        if not run_.abilities["cases"]:
            if name.casefold() in folded:  # the second would silently replace the first
                run_.refuse(here)
                continue
            folded.add(name.casefold())
        try:
            info = fbackup_stat(src, name)
            if info is None:
                continue  # gone since the folder was read
            if stat.S_ISREG(info.st_mode):
                wanted.add(name)
                fbackup_file(run_, src, prev, dst, name, info, here)
            elif stat.S_ISLNK(info.st_mode):
                if not run_.abilities["symlinks"]:
                    run_.skipped += 1
                    continue
                wanted.add(name)
                fbackup_remove(dst, name)
                os.symlink(os.readlink(name, dir_fd=src), name, dir_fd=dst)
            elif stat.S_ISDIR(info.st_mode):
                if info.st_dev != os.fstat(src).st_dev or depth >= FILE_MAX_DEPTH:
                    run_.skipped += 1  # something else is mounted there
                    continue
                wanted.add(name)
                fbackup_folder(run_, src, prev, dst, name, info, here, deny, depth)
            else:
                run_.skipped += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            run_.problem(here, exc)
    for name in os.listdir(dst):
        if name not in wanted:
            fbackup_remove(dst, name)


def fbackup_folder(run_, src, prev, dst, name, info, rel, deny, depth):
    inner = fbackup_child(src, name)
    old = new = None
    try:
        have = fbackup_stat(dst, name)
        if have is not None and not stat.S_ISDIR(have.st_mode):
            os.unlink(name, dir_fd=dst)
        new = fbackup_child(dst, name, True)
        there = fbackup_stat(prev, name)
        if there is not None and stat.S_ISDIR(there.st_mode):
            old = fbackup_child(prev, name)
        fbackup_tree(run_, inner, old, new, rel, deny, depth + 1)
        fbackup_meta(run_, new, info)
    finally:
        for fd in (inner, old, new):
            if fd is not None:
                os.close(fd)


def fbackup_meta(run_, fd, info):
    """Owner, rights and time of a folder, after its contents."""
    with contextlib.suppress(OSError):
        if run_.abilities["owners"]:
            os.fchown(fd, info.st_uid, info.st_gid)
        os.fchmod(fd, stat.S_IMODE(info.st_mode) & 0o2777 | 0o700)
    with contextlib.suppress(OSError):
        os.utime(fd, ns=(info.st_atime_ns, info.st_mtime_ns))


def fbackup_keep(versions, keep, months):
    """The names of the finished versions that stay: the newest `keep`, and the newest of each of the last `months` months."""
    good = [v["version"] for v in versions if v["complete"]]
    stay = set(good[:max(1, keep)])
    seen = []
    for version in good:
        month = version[:7]
        if month not in seen:
            seen.append(month)
            if len(seen) <= months:
                stay.add(version)
    return stay


def fbackup_drop_version(folder, version):
    """Takes one version away. The list goes first, so a half deleted one never looks finished."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(version + ".json", dir_fd=folder)
    doomed = ".deleting-" + version
    fbackup_remove(folder, doomed)
    os.rename(version, doomed, src_dir_fd=folder, dst_dir_fd=folder)
    fbackup_remove(folder, doomed)


def fbackup_prune(run_, base, rec):
    """Old versions go only after a new finished one is safely there; the newest finished one never goes."""
    versions = fbackup_versions(base)
    if not any(v["complete"] for v in versions):
        return 0
    stay = fbackup_keep(versions, rec["keep"], rec["months"])
    newest = next(v["version"] for v in versions if v["complete"])
    # An unfinished version older than the newest finished one holds nothing that one lacks.
    drop = [v["version"] for v in versions if v["version"] not in stay
            and (v["complete"] or fbackup_order(v["version"]) < fbackup_order(newest))]
    if not drop:
        return 0
    folder = fbackup_child(base, "versions")
    try:
        for version in drop:
            run_.look()
            fbackup_drop_version(folder, version)
    finally:
        os.close(folder)
    return len(drop)


def fbackup_quiet(jid):
    """This job takes little: the screen, the standby's DNS and everything else go first."""
    with contextlib.suppress(OSError):
        os.nice(19)
    run(["ionice", "-c", "3", "-p", str(os.getpid())], timeout=10)
    run(["systemctl", "set-property", "--runtime", f"kiosk-warden-job-{jid}.service", "MemoryHigh=256M", "CPUWeight=20",
         "IOWeight=20"], timeout=20)


def fbackup_sync(fd):
    """Everything written to the copy's drive is on the disk (or the server) before the version gets its name."""
    code, out = run(["sync", "-f", "--", f"/proc/{os.getpid()}/fd/{fd}"], timeout=1800)
    if code:
        raise Refused("Drevet kunne ikke gemme det sidste. " + last_line(out, ""))


def fbackup_make(conf, job, rec):
    """One new version. Returns what it says about itself."""
    state = fbackup_state(rec["name"])
    base, mount, spare = fbackup_open_dest(conf, rec)
    open_fds = [base]
    try:
        rows = file_roots(conf)
        sources, checks = [], [(mount, fbackup_mount_of(mount)[1])]
        for item in rec["sources"]:
            fd, row, where = fbackup_open_source(conf, item, rows)
            open_fds.append(fd)
            if where == mount:
                raise Refused(FBACKUP_SAME_DRIVE)
            sources.append((item, fd, row["deny"]))
            checks.append((where, fbackup_mount_of(where)[1]))
        run_ = FbackupRun(conf, job, checks)
        run_.abilities = fbackup_abilities(base)
        run_.bad = set(state.get("bad") or [])
        versions = fbackup_versions(base)
        before = next((v for v in versions if v["complete"]), None)
        folder = fbackup_child(base, "versions", True)
        open_fds.append(folder)
        for name in os.listdir(folder):  # half deleted ones from a power cut
            if name.startswith(".deleting-"):
                fbackup_remove(folder, name)
        part = fbackup_child(base, FBACKUP_PART, True)
        open_fds.append(part)
        old = None
        if versions:  # unchanged files are linked from the newest one, also when a file or two were missing in it
            old = fbackup_child(folder, versions[0]["version"])
            open_fds.append(old)

        def inner(parent, name):
            info = fbackup_stat(parent, name) if parent is not None else None
            if info is None or not stat.S_ISDIR(info.st_mode):
                return None
            open_fds.append(fbackup_child(parent, name))
            return open_fds[-1]

        job.step("Tæller filerne og ser, om der er plads")
        files = need = 0
        for item, fd, deny in sources:
            count, bytes_ = fbackup_measure(run_, fd, inner(old, item["folder"]), inner(part, item["folder"]),
                                            [item["folder"]], deny)
            files, need = files + count, need + bytes_
        if not files and before and before["files"]:
            raise Refused(FBACKUP_EMPTY)
        info = os.fstatvfs(base)
        free = info.f_bavail * info.f_frsize
        if need + spare * 1e9 > free:
            raise Refused(f"Der er ikke plads: kopien skal bruge {need / 1e9:.1f} GB, og der er {free / 1e9:.1f} GB ledig, "
                          f"hvoraf {spare:.0f} GB altid holdes fri. Intet gammelt er slettet. Gem færre udgaver, eller brug et større drev.")
        run_.room = (base, spare * 1e9)
        job.step("Kopierer filerne")
        wanted = set()
        for item, fd, deny in sources:
            wanted.add(item["folder"])
            target = fbackup_child(part, item["folder"], True)
            open_fds.append(target)
            fbackup_tree(run_, fd, inner(old, item["folder"]), target, [item["folder"]], deny)
            fbackup_meta(run_, target, os.fstat(fd))
        for name in os.listdir(part):
            if name not in wanted:
                fbackup_remove(part, name)
        run_.look(force=True)  # a drive that went away while we copied must not end in a finished version
        job.step("Skriver det hele færdigt på drevet")
        fbackup_sync(base)
        minute, number_ = time.strftime("%Y-%m-%d_%H%M"), 1
        version = minute
        while fbackup_stat(folder, version) or fbackup_stat(folder, version + ".json"):
            number_ += 1
            version = f"{minute}-{number_}"
        note = {"version": version, "files": run_.files, "bytes": run_.bytes, "errors": run_.errors,
                "complete": not run_.errors, "cannot": run_.cannot, "owned": run_.abilities["owners"], "links": run_.abilities["links"],
                "sources": [{k: item[k] for k in ("folder", "root", "path")} for item, _fd, _deny in sources]}
        os.rename(FBACKUP_PART, version, src_dir_fd=base, dst_dir_fd=folder)
        fbackup_write_json(folder, version + ".json", note)
        os.fsync(folder)
        os.fsync(base)
        note.update(copied=run_.copied, linked=run_.linked, skipped=run_.skipped, notes=run_.notes,
                    before=before["files"] if before else None)
        return note, run_
    finally:
        for fd in reversed(open_fds):
            with contextlib.suppress(OSError):
                os.close(fd)


def fbackup_after(conf, rec, note, run_):
    """Retention, and what the page is told. Called with the new version safely in place."""
    state = fbackup_state(rec["name"])
    hold = state.get("hold") or ""
    if note["before"] and note["before"] > 10 and note["files"] < note["before"] * FBACKUP_SHRINK:
        hold = (f"Der er kun {note['files']} filer mod {note['before']} sidst. Intet gammelt slettes, før du har set efter "
                "og trykket på, at det er i orden.")
    base = fbackup_open_dest(conf, rec)[0]
    try:
        removed = 0
        if note["complete"] and not hold and not state.get("bad"):
            removed = fbackup_prune(run_, base, rec)
        versions = fbackup_versions(base)
        info = os.fstatvfs(base)
        free = info.f_bavail * info.f_frsize
    finally:
        os.close(base)
    fbackup_note(rec["name"], hold=hold, links=note["links"], free=free, removed=removed, skipped=note["skipped"],
                 cannot=note["cannot"], versions=[{k: v[k] for k in ("version", "files", "bytes", "complete")} for v in versions[:200]])


def work_fbackup_run(conf, job, spec):
    rec = fbackup_wanted((spec or {}).get("name"))
    net_calm(conf)
    fbackup_quiet(job.data["id"])
    fbackup_note(rec["name"], tried=int(time.time()))
    try:
        with Lock("fbackup-" + rec["name"], 5) as lock:
            if not lock.got:
                raise Refused(BUSY)
            note, run_ = fbackup_make(conf, job, rec)
            if note["complete"]:
                fbackup_note(rec["name"], ok=int(time.time()), error="", error_at=None, waiting=None)
            fbackup_after(conf, rec, note, run_)
    except Refused as exc:
        fbackup_note(rec["name"], error=str(exc), error_at=int(time.time()))
        raise
    except OSError as exc:
        reason = FBACKUP_CUT if exc.errno in FBACKUP_FATAL else file_error(exc)
        fbackup_note(rec["name"], error=reason, error_at=int(time.time()))
        raise Refused(reason) from None
    if not note["complete"]:
        reason = (f"Kopien blev lavet, men {note['errors']} filer kunne ikke læses (se jobbets log). "
                  "De gamle udgaver er beholdt.")
        fbackup_note(rec["name"], error=reason, error_at=int(time.time()))
        raise Refused(reason)
    job.say(f"{note['files']} filer, {note['copied']} kopieret, {note['linked']} uændrede")


# ---------------------------------------------------------------- reading a version back, once a month

def fbackup_hash(run_, fd, name):
    """sha256 of a file, read from the drive itself as far as the kernel can be asked to."""
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return ""
        with contextlib.suppress(OSError):
            os.posix_fadvise(handle, 0, 0, os.POSIX_FADV_DONTNEED)
        digest = hashlib.sha256()
        while True:
            chunk = os.read(handle, FBACKUP_CHUNK)
            if not chunk:
                return digest.hexdigest()
            digest.update(chunk)
            run_.look()
    finally:
        with contextlib.suppress(OSError):
            os.posix_fadvise(handle, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(handle)


def fbackup_prove(run_, copy_fd, original_fd, rel, known, sums, bad, depth=0):
    """Reads every file of a version. It is compared with what was read a month ago, or with the original when that has not
    changed since the copy was made."""
    for name in os.listdir(copy_fd):
        here = "/".join([*rel, name])
        try:
            info = fbackup_stat(copy_fd, name)
            if info is None or depth > FILE_MAX_DEPTH:
                continue
            if stat.S_ISDIR(info.st_mode):
                inner = fbackup_child(copy_fd, name)
                original = None
                try:
                    there = fbackup_stat(original_fd, name)
                    if there is not None and stat.S_ISDIR(there.st_mode):
                        original = fbackup_child(original_fd, name)
                    fbackup_prove(run_, inner, original, [*rel, name], known, sums, bad, depth + 1)
                finally:
                    os.close(inner)
                    if original is not None:
                        os.close(original)
            elif stat.S_ISREG(info.st_mode):
                run_.files += 1
                run_.look()
                found = fbackup_hash(run_, copy_fd, name)
                before = known.get(here)
                if before and before[:2] == [info.st_size, int(info.st_mtime)]:
                    if before[2] != found:
                        bad.append(here)
                        sums[here] = before  # what it should be is kept
                        continue
                elif fbackup_same(fbackup_stat(original_fd, name), info, False) and fbackup_hash(run_, original_fd, name) != found:
                    bad.append(here)
                    continue
                sums[here] = [info.st_size, int(info.st_mtime), found]
        except OSError as exc:
            if exc.errno in FBACKUP_FATAL and exc.errno != errno.EIO:
                raise Refused(FBACKUP_CUT) from None
            bad.append(here)


def work_fbackup_verify(conf, job, spec):
    rec = fbackup_wanted((spec or {}).get("name"))
    net_calm(conf)
    fbackup_quiet(job.data["id"])
    fbackup_note(rec["name"], verify_tried=int(time.time()))
    with Lock("fbackup-" + rec["name"], 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        base, mount, _spare = fbackup_open_dest(conf, rec)
        fds = [base]
        try:
            newest = next((v for v in fbackup_versions(base) if v["complete"]), None)
            if not newest:
                raise Refused("Der er ingen færdig udgave at læse endnu.")
            versions = fbackup_child(base, "versions")
            fds.append(versions)
            top = fbackup_child(versions, newest["version"])
            fds.append(top)
            run_ = FbackupRun(conf, job, [(mount, fbackup_mount_of(mount)[1])])
            job.step("Læser alle filer i den nyeste udgave")
            known = read_json(fbackup_state_file(rec["name"], "sums"))
            sums, bad, rows = {}, [], file_roots(conf)
            for item in newest["sources"]:
                original = None
                try:
                    original = fbackup_open_source(conf, item, rows)[0]
                    fds.append(original)
                except Refused:  # the original is away: the copy is still read
                    pass
                inner = fbackup_child(top, item["folder"])
                fds.append(inner)
                fbackup_prove(run_, inner, original, [item["folder"]], known, sums, bad)
        finally:
            for fd in reversed(fds):
                os.close(fd)
    with contextlib.suppress(OSError):
        atomic_write(fbackup_state_file(rec["name"], "sums"), json.dumps(sums))
    result = {"at": int(time.time()), "version": newest["version"], "files": run_.files, "bad": len(bad),
              "names": [clean(b, 200) for b in bad[:20]]}
    fbackup_note(rec["name"], verify=result, bad=bad[:5000])
    if bad:
        for name in result["names"]:
            job.say("Kan ikke læses rigtigt: " + name)
        raise Refused(f"{len(bad)} filer i kopien kunne ikke læses rigtigt. Intet gammelt bliver slettet. "
                      "Tjek drevet, kør en ny kopi, og læs den efter.")


# ---------------------------------------------------------------- restoring

def fbackup_rel(path):
    """The names of a path inside a version: nothing that steps outside, nothing of our own."""
    if path in ("", None):
        return []
    if not isinstance(path, str) or len(path) > FILE_MAX_PATH or "\0" in path:
        raise Refused(FILE_BAD_PATH)
    parts = path.strip("/").split("/")
    if len(parts) > FILE_MAX_DEPTH or any(p in ("", ".", "..") or p.startswith(FILE_HIDDEN) for p in parts) \
            or any(any("\ud800" <= c <= "\udfff" for c in p) for p in parts):
        raise Refused(FILE_BAD_PATH)
    return parts


def fbackup_open_version(conf, rec, version):
    """(open folder of the version, what its list says)."""
    if not isinstance(version, str) or not FBACKUP_VERSION.fullmatch(version):
        raise Refused("Udgaven findes ikke")
    base = fbackup_open_dest(conf, rec)[0]
    try:
        row = next((v for v in fbackup_versions(base) if v["version"] == version), None)
        if not row:
            raise Refused("Udgaven findes ikke")
        folder = fbackup_child(base, "versions")
        try:
            return fbackup_child(folder, version), row
        finally:
            os.close(folder)
    finally:
        os.close(base)


def fbackup_browse(conf, req):
    rec = fbackup_wanted(req.get("name"))
    parts = fbackup_rel(req.get("path"))
    top, row = fbackup_open_version(conf, rec, req.get("version"))
    try:
        try:
            folder = fbackup_walk(top, parts)
        except OSError:
            raise Refused(FILE_GONE) from None
        try:
            entries, total = [], 0
            for name in sorted(os.listdir(folder), key=str.casefold):
                if name.startswith(FILE_HIDDEN):
                    continue
                info = fbackup_stat(folder, name)
                if info is None:
                    continue
                total += 1
                if len(entries) < FBACKUP_LIST_MAX:
                    entry = {"name": file_show(name), "dir": stat.S_ISDIR(info.st_mode),
                             "size": info.st_size if stat.S_ISREG(info.st_mode) else None, "mtime": int(info.st_mtime),
                             "link": stat.S_ISLNK(info.st_mode), "unusable": file_show(name) != name}
                    entries.append(entry)
        finally:
            os.close(folder)
    finally:
        os.close(top)
    entries.sort(key=lambda e: not e["dir"])
    labels = {s["folder"]: s.get("label") or s["folder"] for s in rec["sources"]}
    if not parts:
        for entry in entries:
            entry["label"] = labels.get(entry["name"], entry["name"])
    return {"entries": entries, "total": total, "files": row["files"]}


def fbackup_put(run_, src, src_name, dst, dst_name, owner):
    """Copies a file, link or folder out of a version to a name that does not exist. owner: (uid, gid) when the copy does
    not know who owned it, else None."""
    info = os.stat(src_name, dir_fd=src, follow_symlinks=False)
    who = owner or (info.st_uid, info.st_gid)
    if stat.S_ISLNK(info.st_mode):
        os.symlink(os.readlink(src_name, dir_fd=src), dst_name, dir_fd=dst)
        return
    if stat.S_ISDIR(info.st_mode):
        inner = fbackup_child(src, src_name)
        try:
            os.mkdir(dst_name, 0o700, dir_fd=dst)
            new = fbackup_child(dst, dst_name)
            try:
                for name in os.listdir(inner):
                    if not name.startswith(FILE_HIDDEN):
                        try:
                            fbackup_put(run_, inner, name, new, name, owner)
                        except OSError as exc:
                            run_.problem([dst_name, name], exc)
                with contextlib.suppress(OSError):
                    os.fchown(new, *who)
                with contextlib.suppress(OSError):
                    os.fchmod(new, (0o2770 if owner else stat.S_IMODE(info.st_mode) & 0o2777) | 0o700)
                with contextlib.suppress(OSError):
                    os.utime(new, ns=(info.st_atime_ns, info.st_mtime_ns))
            finally:
                os.close(new)
        finally:
            os.close(inner)
        return
    if not stat.S_ISREG(info.st_mode):
        run_.skipped += 1
        return
    source = os.open(src_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
    try:
        target = os.open(dst_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
        try:
            fbackup_data(run_, source, target)
            run_.files += 1
            with contextlib.suppress(OSError):
                os.fchown(target, *who)
            with contextlib.suppress(OSError):
                os.fchmod(target, 0o660 if owner else info.st_mode & 0o777)
            os.fsync(target)
        finally:
            os.close(target)
        os.utime(dst_name, ns=(info.st_atime_ns, info.st_mtime_ns), dir_fd=dst, follow_symlinks=False)
    finally:
        os.close(source)


def fbackup_free_name(fd, name, folder):
    """"name (gendannet 2026-12-30)", numbered until it is free. Nothing that is there is ever overwritten."""
    stem, ext = (name, "") if folder else os.path.splitext(name)
    stem = stem.encode()[:200].decode("utf-8", "ignore")
    day = time.strftime("%Y-%m-%d")
    for number_ in range(1, 200):
        tail = f" (gendannet {day})" if number_ == 1 else f" (gendannet {day}, {number_})"
        if fbackup_stat(fd, stem + tail + ext) is None:
            return stem + tail + ext
    raise Refused("Der ligger allerede mange gendannede udgaver af den. Ryd op, og prøv igen.")


def work_fbackup_restore(conf, job, spec):
    spec = spec or {}
    rec = fbackup_wanted(spec.get("name"))
    net_calm(conf)
    parts = fbackup_rel(spec.get("path"))
    if not parts:
        raise Refused(FILE_BAD_PATH)
    fbackup_quiet(job.data["id"])
    top, row = fbackup_open_version(conf, rec, spec.get("version"))
    fds = [top]
    try:
        item = next((s for s in row["sources"] if s["folder"] == parts[0]), None)
        if not item:
            raise Refused(FILE_GONE)
        # The folder it came from, as it is now. A folder that has been deleted since is made again below its root.
        known = next((s for s in rec["sources"] if s["folder"] == parts[0]), {})
        rows = file_roots(conf)
        home, home_parts, path = fbackup_source(conf, item, rows)
        if known.get("mount") and fbackup_mount_of(path)[0] != known["mount"]:
            raise Refused(FBACKUP_NO_SOURCE)
        if home["id"].startswith("share:net:") and not net_record(home["id"][10:]).get("write"):
            raise Refused(NET_READ_ONLY)
        try:
            root = open_dir("/", *home["path"].strip("/").split("/"))
        except OSError:
            raise Refused(FBACKUP_NO_SOURCE) from None
        fds.append(root)
        if len(parts) == 1:  # the whole folder comes back as a new folder beside what is in it
            into, inside_version, wanted = home_parts, [], item["path"].strip("/").split("/")[-1] or item["folder"]
            src_name = parts[0]
        else:
            into, inside_version, wanted = [*home_parts, *parts[1:-1]], parts[:-1], parts[-1]
            src_name = parts[-1]
        try:
            source = fbackup_walk(top, inside_version)
            fds.append(source)
            info = os.stat(src_name, dir_fd=source, follow_symlinks=False)
        except OSError:
            raise Refused(FILE_GONE) from None
        target = os.dup(root)
        fds.append(target)
        for part in into:  # missing folders are made again, owned like the one above them
            above = os.fstat(target)
            made = fbackup_stat(target, part) is None
            there = fbackup_child(target, part, True, 0o770)
            fds.append(there)
            if made:
                with contextlib.suppress(OSError):
                    os.fchown(there, above.st_uid, above.st_gid)
                    os.fchmod(there, stat.S_IMODE(above.st_mode))
            target = there
        above = os.fstat(target)
        free = os.fstatvfs(target)
        if info.st_size + home["spare"] * 1e9 > free.f_bavail * free.f_frsize:
            raise Refused(FILE_NO_ROOM)
        run_ = FbackupRun(conf, job, [(fbackup_mount_of(path)[0], fbackup_mount_of(path)[1])])
        run_.room = (target, home["spare"] * 1e9)
        name = fbackup_free_name(target, wanted, stat.S_ISDIR(info.st_mode))
        job.step("Gendanner")
        # Built under a hidden name that only root can get into, and given its real name when it is whole.
        tmp = FBACKUP_RESTORE + secrets.token_hex(6)
        os.mkdir(tmp, 0o700, dir_fd=target)
        holder = fbackup_child(target, tmp)
        fds.append(holder)
        if os.fstat(holder).st_uid not in (0, ROOT_UID):  # somebody who may write here swapped it
            raise Refused(FILE_READONLY)
        try:
            fbackup_put(run_, source, src_name, holder, "it", None if row["owned"] else (above.st_uid, above.st_gid))
            if fbackup_stat(target, name) is not None:
                raise Refused("Der er allerede noget med det navn. Prøv igen.")
            os.rename("it", name, src_dir_fd=holder, dst_dir_fd=target)
        finally:
            fbackup_remove(target, tmp)
    except OSError as exc:
        raise Refused(FBACKUP_CUT if exc.errno in FBACKUP_FATAL else file_error(exc)) from None
    finally:
        for fd in reversed(fds):
            with contextlib.suppress(OSError):
                os.close(fd)
    where = "/".join([home["name"], *into])
    job.save(restored={"name": clean(file_show(name), 255), "where": clean(where, 400)})
    if run_.errors:
        raise Refused(f"Gendannet som {clean(file_show(name), 200)}, men {run_.errors} filer kunne ikke læses. Se jobbets log.")


# ---------------------------------------------------------------- the page's actions

def fbackup_wanted(name):
    rec = fbackup_record(name)
    if not rec:
        raise Refused(FBACKUP_GONE)
    return rec


def fbackup_jobs(name=None):
    """The copy jobs that wait or run."""
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    return [j for j in jobs if str(j.get("what")).startswith("fbackup-") and j.get("state") in ("queued", "running")
            and (name is None or j.get("copy") == name)]


def fbackup_settle(conf):
    """A job that was stopped or cut off is marked as ended. One that still holds its lock is left alone."""
    for job in fbackup_jobs():
        if JOB_APP.fullmatch(str(job.get("app") or "")):
            settle_app(conf, job["app"], False)


def fbackup_queue(conf, name, what, spec=None):
    return queue_job(conf, "disk-bk:" + name, what, {"name": name, **(spec or {})}, copy=name)


def fbackup_label(row, parts):
    return " / ".join([row["name"], *parts])


def fbackup_folders(conf, wanted, dest_mount):
    """The chosen folders as they are stored. Each gets its own folder inside a version."""
    if not isinstance(wanted, list) or not 0 < len(wanted) <= FBACKUP_MAX_SOURCES:
        raise Refused("Vælg mindst én mappe, der skal kopieres.")
    rows, found, used = file_roots(conf), [], set()
    for item in wanted:
        if not isinstance(item, dict) or not isinstance(item.get("root"), str) or not isinstance(item.get("path", ""), str):
            raise Refused(FILE_BAD_PATH)
        item = {"root": item["root"], "path": item.get("path", "").strip("/")}
        fd, row, mount = fbackup_open_source(conf, item, rows)
        os.close(fd)
        parts = file_parts(item["path"], row=row)
        path = os.path.join(row["path"], *parts)
        if mount == dest_mount:
            raise Refused(FBACKUP_SAME_DRIVE)
        if any(path_overlaps(path, other) for other, _ in found):
            raise Refused("To af de valgte mapper ligger inden i hinanden. Vælg kun den yderste.")
        stem = re.sub(r"[^\w .-]+", "-", parts[-1] if parts else row["name"]).strip(" .-")[:60] or "mappe"
        folder, number_ = stem, 1
        while folder.casefold() in used:
            number_ += 1
            folder = f"{stem}-{number_}"
        used.add(folder.casefold())
        found.append((path, {**item, "folder": folder, "label": clean(fbackup_label(row, parts), 120), "mount": mount}))
    return [item for _path, item in found]


def fbackup_settings(req, rec):
    """The choices that can be changed later."""
    for key, low, high in (("hour", 0, 23), ("keep", 1, 365), ("months", 0, 120)):
        if key in req:
            rec[key] = whole_number(req[key], low, high, "Tallet")
    if "enabled" in req:
        if not isinstance(req["enabled"], bool):
            raise Refused(FBACKUP_GONE)
        if req["enabled"] and not rec.get("enabled"):
            rec["since"] = int(time.time())  # the first time is the coming night, not right now
        rec["enabled"] = req["enabled"]
    return rec


def fbackup_add(conf, req):
    net_calm(conf)
    name = req.get("name")
    if not isinstance(name, str) or not FBACKUP_NAME.fullmatch(name):
        raise Refused("Navnet skal være 2-24 små bogstaver (a-z), tal eller bindestreg")
    title = plain_text(req.get("title") or name, "Navnet", 40).strip()
    if not title or not title.isprintable():
        raise Refused("Navnet er ikke gyldigt")
    dest = req.get("dest")
    if not isinstance(dest, dict) or dest.get("type") not in ("place", "net") or not isinstance(dest.get("id"), str):
        raise Refused("Vælg, hvor kopien skal ligge.")
    with Lock("fbackup-edit", 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        if os.path.lexists(os.path.join(FBACKUP_DIR, name + ".json")):
            raise Refused("Der er allerede en kopi med det navn")
        if len(fbackup_records()) >= FBACKUP_MAX:
            raise Refused("Der er for mange kopier")
        rec = {"name": name, "title": title, "id": secrets.token_hex(12), "dest": {"type": dest["type"], "id": dest["id"]},
               "enabled": False, "hour": 2, "keep": 14, "months": 6, "created": int(time.time()), "since": 0}
        fbackup_settings(req, rec)
        root, _spare = fbackup_dest_root(conf, rec["dest"])
        mount = fbackup_mount_of(root)[0]
        if mount in ("", "/"):
            raise Refused(FBACKUP_SAME_DRIVE if mount == "/" else FBACKUP_NO_DRIVE)
        rec["mount"] = mount
        rec["sources"] = fbackup_folders(conf, req.get("sources"), mount)
        base = fbackup_open_dest(conf, rec, create=True)[0]
        try:
            links = fbackup_abilities(base)["links"]
        finally:
            os.close(base)
        fbackup_save(rec)
        for kind in ("json", "sums"):  # an older copy with the same name says nothing about this one
            with contextlib.suppress(OSError):
                os.unlink(fbackup_state_file(name, kind))
        fbackup_note(name, links=links)
        fbackup_timer()
    return {"copy": name, "links": links}


def fbackup_edit(conf, req):
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    fbackup_save(fbackup_settings(req, rec))
    if req.get("release") is True:  # "I have looked: it is right that there are fewer files"
        fbackup_note(rec["name"], hold="")
    fbackup_timer()
    return {}


def fbackup_delete(conf, req):
    """Forgets the copy. What is on the drive stays there."""
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    fbackup_settle(conf)
    if fbackup_jobs(rec["name"]):
        raise Refused(BUSY)
    for path in (os.path.join(FBACKUP_DIR, rec["name"] + ".json"), fbackup_state_file(rec["name"]),
                 fbackup_state_file(rec["name"], "sums")):
        with contextlib.suppress(OSError):
            os.unlink(path)
    fbackup_timer()
    return {}


def fbackup_start(conf, req, what):
    net_calm(conf)
    rec = fbackup_wanted(req.get("name"))
    if what == "fbackup-run" and not shutil.which("sync", path=ENV["PATH"]):
        raise Refused("Programmet sync mangler på maskinen")
    spec = {}
    if what == "fbackup-restore":
        if not isinstance(req.get("version"), str) or not FBACKUP_VERSION.fullmatch(req["version"]):
            raise Refused("Udgaven findes ikke")
        spec = {"version": req["version"], "path": "/".join(fbackup_rel(req.get("path")))}
        if not spec["path"]:
            raise Refused(FILE_BAD_PATH)
    return fbackup_queue(conf, rec["name"], what, spec)


def fbackup_targets(conf):
    """Where a copy can go: drives taken into use (not the system disk) and network drives that may be written to."""
    found = [{"type": "place", "id": p["id"], "name": p["name"]} for p in conf["places"]
             if p["id"] != "system" and fbackup_mount_of(p["path"])[0] not in ("", "/")]
    return found + [{"type": "net", "id": r["name"], "name": r["title"]} for r in net_records() if r["ready"] and r["write"]]


def fbackup_due(rec, state, now_):
    """The last time of night it should have run, when it has not run since then; else None."""
    today = time.localtime(now_)
    slot = time.mktime((today.tm_year, today.tm_mon, today.tm_mday, rec["hour"], 0, 0, 0, 0, -1))
    if slot > now_:
        slot = time.mktime((today.tm_year, today.tm_mon, today.tm_mday - 1, rec["hour"], 0, 0, 0, 0, -1))
    if max(rec["created"], rec["since"]) > slot or (state.get("ok") or 0) >= slot:
        return None
    return slot


def fbackup_tick(conf):
    """Once an hour from the timer. It only starts jobs, one at a time, and never touches a drive itself."""
    records = [r for r in fbackup_records() if r["enabled"]]
    fbackup_settle(conf)
    if not records or fbackup_jobs():
        return {"started": None}
    now_ = time.time()
    due, prove = [], []
    for rec in records:
        state = fbackup_state(rec["name"])
        slot = fbackup_due(rec, state, now_)
        if slot:
            tries = state.get("tries") if state.get("slot") == slot else 0
            if (tries or 0) < FBACKUP_TRIES:
                due.append((rec, slot, tries or 0))
        checked = max((state.get("verify") or {}).get("at") or 0, state.get("verify_tried") or 0)
        if state.get("ok") and not slot and now_ - max(checked, rec["created"]) > FBACKUP_VERIFY_DAYS * 86400:
            prove.append(rec)
    if not due and not prove:
        return {"started": None}
    if net_standby_busy(conf):  # not counted as a try: it starts when the standby is stopped again
        for rec, _slot, _tries in due:
            fbackup_note(rec["name"], waiting=int(now_))
        return {"started": None}
    if due:
        rec, slot, tries = min(due, key=lambda d: (d[2], d[0]["name"]))
        fbackup_note(rec["name"], slot=slot, tries=tries + 1, waiting=None)
        fbackup_queue(conf, rec["name"], "fbackup-run")
        return {"started": rec["name"]}
    fbackup_note(prove[0]["name"], verify_tried=int(now_))
    fbackup_queue(conf, prove[0]["name"], "fbackup-verify")
    return {"started": prove[0]["name"]}


def fbackup_timer():
    """The hourly timer is there only while at least one copy is set to run by itself."""
    service = os.path.join(FBACKUP_UNITS, FBACKUP_UNIT + ".service")
    timer = os.path.join(FBACKUP_UNITS, FBACKUP_UNIT + ".timer")
    if any(r["enabled"] for r in fbackup_records()):
        disk_save(service, f"{FBACKUP_MARK}\n[Unit]\nDescription=Kiosk Warden: start the folder copies that are due\n\n"
                  f"[Service]\nType=oneshot\nNice=19\nExecStart={HELPER} copies tick\n", "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(timer, f"{FBACKUP_MARK}\n[Unit]\nDescription=Kiosk Warden: folder copies\n\n"
                  "[Timer]\nOnBootSec=15min\nOnCalendar=hourly\nRandomizedDelaySec=5min\nPersistent=true\n\n"
                  "[Install]\nWantedBy=timers.target\n", "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")
        net_systemctl("daemon-reload")
        net_systemctl("enable", "--now", FBACKUP_UNIT + ".timer")
    elif read_text(timer).startswith(FBACKUP_MARK):
        run(["systemctl", "disable", "--now", FBACKUP_UNIT + ".timer"], timeout=60)
        for path in (timer, service):
            with contextlib.suppress(OSError):
                os.unlink(path)
        run(["systemctl", "daemon-reload"], timeout=60)


def fbackup_list(conf):
    """Only what is written down on the system disk: a drive that is away or a server that is down changes nothing here."""
    fbackup_settle(conf)
    running, targets = fbackup_jobs(), fbackup_targets(conf)
    copies = []
    for rec in fbackup_records():
        state = fbackup_state(rec["name"])
        job = next((j for j in running if j.get("copy") == rec["name"]), None)
        where = next((t["name"] for t in targets if {"type": t["type"], "id": t["id"]} == rec["dest"]), "")
        copies.append({"name": rec["name"], "title": rec["title"], "folders": [s.get("label") or s["folder"] for s in rec["sources"]],
                       "dest": rec["dest"], "dest_name": where, "enabled": rec["enabled"], "hour": rec["hour"],
                       "keep": rec["keep"], "months": rec["months"], "job": {"id": job["id"], "what": job["what"]} if job else None,
                       "ok_at": state.get("ok"), "error": state.get("error") or "", "error_at": state.get("error_at"),
                       "waiting": state.get("waiting"), "links": state.get("links"), "free": state.get("free"),
                       "hold": state.get("hold") or "", "skipped": state.get("skipped") or 0, "cannot": state.get("cannot") or 0,
                       "verify": state.get("verify"), "versions": state.get("versions") or []})
    return {"copies": copies, "targets": targets, "standby": net_standby_busy(conf), "ready": bool(shutil.which("sync", path=ENV["PATH"]))}


def fbackup_command(conf, args):
    verb = args[1] if len(args) == 2 else ""
    if verb == "list":
        return fbackup_list(conf)
    if verb == "tick":
        return fbackup_tick(conf)
    work = {"add": fbackup_add, "edit": fbackup_edit, "remove": fbackup_delete, "browse": fbackup_browse,
            "run": lambda c, r: fbackup_start(c, r, "fbackup-run"),
            "verify": lambda c, r: fbackup_start(c, r, "fbackup-verify"),
            "restore": lambda c, r: fbackup_start(c, r, "fbackup-restore")}.get(verb)
    if not work:
        raise Refused("Ukendt handling")
    req = read_stdin()
    if not isinstance(req, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return work(conf, req)


def fbackup_recover(conf, job):
    """A copy that was cut off (power cut, stopped): nothing to undo. The unfinished version is carried on next time."""
    job["error"] = {"fbackup-run": "Kopien blev afbrudt. Den fortsætter, hvor den slap, næste gang.",
                    "fbackup-verify": "Efterlæsningen blev afbrudt. Den prøves igen senere.",
                    "fbackup-restore": "Gendannelsen blev afbrudt. Der er ikke skrevet noget halvt over dine filer. Start den igen."
                    }.get(job.get("what"), job.get("error"))
    save_job(job)
    name = job.get("copy")
    if job.get("what") == "fbackup-run" and isinstance(name, str) and FBACKUP_NAME.fullmatch(name):
        fbackup_note(name, error=job["error"], error_at=int(time.time()), slot=None, tries=0)


def fbackup_stop(job):
    if JOB_ID.fullmatch(str(job.get("id") or "")):
        run(["systemctl", "stop", "--no-block", f"kiosk-warden-job-{job['id']}.service"], timeout=10)


def fbackup_before_takeover(conf, run_):
    """Our own copy jobs stop, so the standby has the drives and the memory. Nothing is unmounted or changed."""
    for job in fbackup_jobs():
        fbackup_stop(job)


def fbackup_drive_gone(conf, mountpoint):
    """A drive was pulled out: the copies that read from it or write to it let go of it."""
    for job in fbackup_jobs():
        rec = fbackup_record(job.get("copy"))
        if rec and mountpoint in (rec["mount"], *(s.get("mount") for s in rec["sources"])):
            fbackup_stop(job)


HANDLERS["copies"] = fbackup_command
WORK["fbackup-run"] = work_fbackup_run
WORK["fbackup-verify"] = work_fbackup_verify
WORK["fbackup-restore"] = work_fbackup_restore
RECOVER["fbackup-run"] = fbackup_recover
RECOVER["fbackup-verify"] = fbackup_recover
RECOVER["fbackup-restore"] = fbackup_recover
BEFORE_TAKEOVER.append(fbackup_before_takeover)
DRIVE_GONE.append(fbackup_drive_gone)
