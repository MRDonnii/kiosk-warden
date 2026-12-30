# Places: the only folders data may live in. conf["places"] is [{id, name, path, min_free_gb}], "system" (DATA) first.
# Rows of machine.json that cannot be used are in conf["bad_places"] as [{id, name, path, error}], never in "places".
RESERVE_ROOT = "/srv/reserve"
RESERVE_OPEN = "/srv/reserve/kiosk"  # the only part of the reserve's disk that is ours
ZIGBEE_ROOT = "/srv/zigbee-reserve"
DRIVES = "/srv/drev"  # disks taken into use are mounted here
PLACE_NEVER = ("/bin", "/boot", "/dev", "/etc", "/home", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run", "/sbin",
               "/sys", "/usr", "/var", "/srv/net")  # /srv/net: network drives, never looked at by every command
MAX_PLACES = 24
SHARE_GROUP = "kw-share"  # who may write in shared folders: the sharing users and the files page's own user
DRIVE_MOUNTS = "/proc/self/mounts"

# Warden's own top folders in a place, by what they hold (the apps have a folder with their id beside these).
PLACE_OWN = {".backup": "backups", ".stack-backup": "backups", ".removed": "trash", ".stack-removed": "trash",
             "vm": "vms", "vms": "vms"}


def app_ids():
    """The ids of all installed apps, of both kinds. Their folders are never shared, opened or given other rights."""
    folder = os.path.join(os.path.dirname(APPS), "stacks")
    try:
        names = os.listdir(folder)
    except OSError:
        names = []
    return {s["id"] for s in all_specs() if isinstance(s.get("id"), str)} | {n.split(".")[0] for n in names if n.endswith(".json")}


def share_gid(create=True):
    """The gid of kw-share, made when asked; None when it is not there."""
    try:
        return grp.getgrnam(SHARE_GROUP).gr_gid
    except KeyError:
        if not create:
            return None
    run(["groupadd", "--system", "--", SHARE_GROUP])
    try:
        return grp.getgrnam(SHARE_GROUP).gr_gid
    except KeyError:
        raise Refused("Gruppen til delte mapper kunne ikke oprettes.") from None


def drive_shared(folder, info):
    """True when the group that may write in the top folder of a mounted drive is kw-share, whose accounts reach files only
    through Samba and the files page. NTFS and exFAT are mounted that way; on others it means the whole drive is shared."""
    if folder == DRIVES or not path_inside(folder, DRIVES) or info.st_mode & 0o002 or info.st_gid != share_gid(create=False):
        return False
    mountpoint = os.path.join(DRIVES, folder[len(DRIVES) + 1:].split("/")[0])
    return any(len(f) > 1 and f[1] == mountpoint for f in (line.split() for line in read_text(DRIVE_MOUNTS).splitlines()))


def path_inside(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def path_overlaps(a, b):
    return path_inside(a, b) or path_inside(b, a)


def protected_path(path):
    """True for what must never be deleted, remounted, shared or opened: the reserve's data, or a folder that holds it."""
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path:
        return True
    plain = os.path.normpath("/" + path.lstrip("/"))
    return any(not path_inside(p, RESERVE_OPEN) and (path_overlaps(p, RESERVE_ROOT) or path_overlaps(p, ZIGBEE_ROOT))
               for p in (plain, os.path.realpath(plain)))


def place_error(path, taken):
    """Why this folder cannot be a place, or None."""
    if not isinstance(path, str) or len(path) > 200 or not HPATH.fullmatch(path) or os.path.normpath(path) != path \
            or path.startswith("//"):
        return "Stien er ikke gyldig"
    if protected_path(path):
        return "Stien rummer reservens data og kan ikke bruges"
    if any(path_inside(path, folder) for folder in PLACE_NEVER):
        return "Stien ligger i systemets egne mapper"
    if any(path_overlaps(path, other) for other in taken):
        return "Stien overlapper et andet sted"
    try:
        if path_inside(path, DRIVES):  # an empty mount point would silently fill the system disk
            name = path[len(DRIVES) + 1:].split("/")[0]
            if not name or not os.path.ismount(os.path.join(DRIVES, name)):
                return "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen."
        if os.path.realpath(path) != path or not os.path.isdir(path):
            return "Mappen findes ikke eller går gennem en genvej"
        info = os.lstat(path)
        others_write = info.st_mode & (0o002 if drive_shared(path, info) else 0o022)
        if not root_only_path(path) or info.st_uid not in (0, ROOT_UID) or others_write:
            return "Mappen eller en mappe over den kan ændres af andre end root"
    except (OSError, ValueError):
        return "Mappen kan ikke læses"
    return None


def load_places(raw, min_free):
    """{"places": [...], "bad_places": [...]} from machine.json; never raises."""
    good = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e7
    spare = float(min_free) if good(min_free) else 5.0
    places, bad = [{"id": "system", "name": "Systemdisken", "path": DATA, "min_free_gb": spare}], []
    rows = raw.get("places")
    if rows is not None and not isinstance(rows, list):
        bad.append({"id": "", "name": "places", "path": "", "error": "places i machine.json skal være en liste"})
        rows = []
    for number_, row in enumerate(rows or []):
        row = row if isinstance(row, dict) else {}
        pid, name, path, free = row.get("id"), row.get("name"), row.get("path"), row.get("min_free_gb", spare)
        pid = pid if isinstance(pid, str) and APP_ID.fullmatch(pid) else ""
        named = isinstance(name, str) and 0 < len(name.strip()) <= 40 and name.isprintable()
        if number_ >= MAX_PLACES:
            error = "Der er for mange steder i machine.json"
        elif not pid or any(p["id"] == pid for p in places):
            error = "Stedets id er ikke gyldigt eller bruges allerede"
        elif not named:
            error = "Stedets navn mangler eller er for langt"
        elif not good(free):
            error = "min_free_gb skal være et tal"
        else:
            error = place_error(path, [p["path"] for p in places])
        if error:
            bad.append({"id": pid, "name": clean(name, 40) if isinstance(name, str) else "",
                        "path": clean(path) if isinstance(path, str) else "", "error": error})
        else:
            places.append({"id": pid, "name": name.strip(), "path": path, "min_free_gb": float(free)})
    return {"places": places, "bad_places": bad}


def place_of(conf, pid):
    """The place with that id, or a refusal the page can show."""
    found = next((p for p in conf["places"] if p["id"] == pid), None)
    if found:
        return found
    why = next((p["error"] for p in conf["bad_places"] if pid and p["id"] == pid), "Vælg et sted på listen.")
    raise Refused(f"Stedet kan ikke bruges: {why}")
