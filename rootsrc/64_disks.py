# Disks: list them, take one into use as a place, let it go again, and format one.
# Fail closed: whenever it cannot be told what a disk is used for, nothing is written to it.
DISK_UNITS = "/etc/systemd/system"
DISK_BACK_UNIT = "kiosk-warden-drive"
DISK_BLOCK = "/sys/class/block"
DISK_MOUNTINFO = "/proc/self/mountinfo"
DISK_SAMBA = "/etc/samba"
DISK_LIBVIRT = "/etc/libvirt/qemu"
DISK_MARK = "# Made by Kiosk Warden (disks page). drive="
DISK_KNAME = re.compile(r"sd[a-z]{1,3}|nvme[0-9]{1,3}n[0-9]{1,3}|mmcblk[0-9]{1,3}|vd[a-z]{1,3}|xvd[a-z]{1,3}|hd[a-z]")
DISK_BYID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+=@#-]{0,127}")
DISK_BYID_ORDER = ("ata-", "nvme-", "usb-", "scsi-S", "mmc-", "virtio-", "scsi-", "wwn-")
DISK_UUID = re.compile(r"[A-Fa-f0-9][A-Fa-f0-9-]{3,63}")
DISK_FS = {"ext4": "ext4", "xfs": "xfs", "btrfs": "btrfs", "ntfs": "ntfs3", "exfat": "exfat"}
# Windows' own file systems have no owners: everything belongs to root, others may only read.
# root owns everything on these; the group kw-share may write, so shared folders and the files page work there too.
DISK_FS_OPTIONS = {"ntfs3": ",uid=0,gid={gid},dmask=002,fmask=113,windows_names",
                   "exfat": ",uid=0,gid={gid},dmask=002,fmask=113"}
DISK_SYSTEM_DIRS = ("/boot", "/usr", "/var", "/etc", "/home", "/opt")
DISK_AUTOMOUNTS = ("/media", "/run/media")  # where a desktop session mounts a stick by itself
# Partition types that belong to a computer's start-up, never to data: EFI, BIOS boot, Microsoft reserved and recovery.
DISK_BOOT_TYPES = ("c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "21686148-6449-6e6f-744e-656564454649",
                   "e3c9e316-0b5c-4db8-817d-f92df00215ae", "de94bba4-06d1-4d40-a16a-bfd50179d6ac", "0xef", "0x27")
# Programs that only look at a disk for a moment (the list page itself asks smartctl).
DISK_LOOKERS = ("smartctl", "smartd", "udevadm", "(udev-worker)", "systemd-udevd", "udisksd", "lsblk", "blkid", "wipefs")
DISK_LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
DISK_MIN_BYTES = 1_000_000_000
DISK_MIB = 1024 * 1024
DISK_WAIT = 30  # seconds for a new partition to show up
DISK_SIZE_SECONDS = 8  # for counting what takes up the space, all places together
DISK_VM_SYSTEM = "/srv/kiosk-vm"  # VM_SYSTEM of the vms module: the system disk's machines
DISK_HEALTH_SECONDS = 40  # for asking all disks how they are; the page waits for the answer
DISK_MKFS_SECONDS = 3600

DISK_R_SYSTEM = "Systemdisken: maskinen kører fra den"
DISK_R_RESERVE = "Rummer reservens data"
DISK_R_SWAP = "Bruges til swap"
DISK_R_FSTAB = "Står i maskinens opstartsfiler (fstab eller systemd) og bruges af den"
DISK_R_MOUNTED = "Er monteret. Afmontér eller frigiv den først."
DISK_R_DRIVE = "Er taget i brug som drev. Frigiv det først."
DISK_R_ADOPTED = "Er allerede taget i brug"
DISK_R_LVM = "Bruges af LVM"
DISK_R_RAID = "Er en del af et RAID"
DISK_R_ZFS = "Er en del af en ZFS-pulje"
DISK_R_LUKS = "Er krypteret"
DISK_R_LAYER = "Bruges af et andet lag (LVM, RAID eller kryptering)"
DISK_R_OPEN = "Er åben i et program"
DISK_R_VM = "Bruges af en virtuel maskine"
DISK_R_RO = "Er skrivebeskyttet"
DISK_R_SERIAL = "Har intet entydigt serienummer, så den kan ikke formateres sikkert herfra"
DISK_R_SMALL = "Er for lille (under 1 GB)"
DISK_R_JOB = "Disken formateres lige nu"
DISK_R_NOFS = "Der er intet filsystem. Formatér disken for at bruge den."
DISK_R_FSTYPE = "Filsystemet kan ikke bruges her. Kopiér filerne væk, og formatér disken."
DISK_R_DOUBLE = "Flere dele har samme UUID (klonet disk eller filsystem over flere diske)"
DISK_R_BOOTPART = "Er en opstartspartition"
DISK_R_NOROOT = "Systemdisken kunne ikke findes, så der røres ikke ved nogen diske"


def disk_dev(path):
    return os.path.join(DEV_ROOT, path.lstrip("/"))


def disk_flag(value):
    return value in (True, 1, "1")


def disk_json(args, timeout, what):
    code, out = run(args, timeout=timeout, merge=False)
    if code == 127:
        raise Refused(f"Programmet {args[0]} mangler på maskinen")
    try:
        data = json.loads(out) if not code else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise Refused(what)
    return data


# ---------------------------------------------------------------- reading the machine

def disk_node(raw, parent=None):
    kname = str(raw.get("kname") or raw.get("name") or "")
    try:
        size = int(raw.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return {"kname": kname, "parent": parent, "type": str(raw.get("type") or ""), "size": size,
            "model": str(raw.get("model") or "").strip(), "serial": str(raw.get("serial") or "").strip(),
            "tran": str(raw.get("tran") or ""), "rm": disk_flag(raw.get("rm")) or disk_flag(raw.get("hotplug")),
            "ro": disk_flag(raw.get("ro")), "fstype": str(raw.get("fstype") or ""), "label": str(raw.get("label") or ""),
            "uuid": str(raw.get("uuid") or ""), "partuuid": str(raw.get("partuuid") or ""),
            "partlabel": str(raw.get("partlabel") or ""), "parttype": str(raw.get("parttype") or "").lower(),
            "majmin": str(raw.get("maj:min") or ""),
            "mounts": {m for m in raw.get("mountpoints") or [] if isinstance(m, str) and m}}


def disk_tree(raw, parent=None, depth=0):
    """The node and everything built on top of it, as a flat list."""
    node = disk_node(raw, parent)
    nodes = [node]
    for child in raw.get("children") or []:
        if isinstance(child, dict) and depth < 8:
            nodes += disk_tree(child, node["kname"], depth + 1)
    return nodes


def disk_lsblk():
    data = disk_json(["lsblk", "--json", "-b", "-o", "NAME,KNAME,TYPE,SIZE,MODEL,SERIAL,TRAN,RM,RO,HOTPLUG,FSTYPE,LABEL,UUID,"
                      "PARTTYPE,PARTLABEL,PARTUUID,MOUNTPOINTS,MAJ:MIN"], 30, "Drevene kunne ikke læses")
    disks = {}
    for raw in data.get("blockdevices") or []:
        if not isinstance(raw, dict) or raw.get("type") != "disk":
            continue
        nodes = disk_tree(raw)
        if DISK_KNAME.fullmatch(nodes[0]["kname"]) and nodes[0]["size"] > 0:
            disks[nodes[0]["kname"]] = nodes
    return disks


def disk_findmnt():
    data = disk_json(["findmnt", "--json", "--list", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,MAJ:MIN,UUID"], 30,
                     "Monteringerne kunne ikke læses")
    rows = []
    for row in data.get("filesystems") or []:
        if isinstance(row, dict) and isinstance(row.get("target"), str):
            rows.append({"target": row["target"], "source": str(row.get("source") or "").split("[")[0],
                         "uuid": str(row.get("uuid") or ""), "majmin": str(row.get("maj:min") or "")})
    return rows


def disk_lines(path):
    """The fields of each line that is not a comment; [] when the file is not there, a refusal when it cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(1_000_000)
    except FileNotFoundError:
        return []
    except OSError:
        raise Refused(f"{path} kunne ikke læses") from None
    rows = (line.split() for line in text.splitlines())
    return [[re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), f) for f in r] for r in rows if r and r[0][:1] != "#"]


def disk_kname_of(path):
    """The kernel name behind /dev/..., following the links udev makes; "" when there is no such device."""
    if not path.startswith("/dev/") or "\0" in path:
        return ""
    real = os.path.realpath(disk_dev(path))
    return os.path.basename(real) if os.path.exists(real) else ""


def disk_byid():
    """{kname: [by-id names, best first]}"""
    folder = disk_dev("/dev/disk/by-id")
    found = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return {}
    for name in names:
        if DISK_BYID.fullmatch(name) and not re.search(r"-part[0-9]+$", name):
            found.setdefault(os.path.basename(os.path.realpath(os.path.join(folder, name))), []).append(name)
    rank = lambda n: (n.startswith(("nvme-eui.", "nvme-nvme.")),
                      next((i for i, p in enumerate(DISK_BYID_ORDER) if n.startswith(p)), len(DISK_BYID_ORDER)), len(n), n)
    return {k: sorted(v, key=rank) for k, v in found.items()}


def disk_unit_name(name):
    return "srv-drev-" + name.replace("-", "\\x2d") + ".mount"


def disk_units():
    """(ours: {drive: uuid}, others: [(What, Where)]) from the unit files."""
    ours_, others = {}, []
    try:
        names = os.listdir(DISK_UNITS)
    except FileNotFoundError:
        return {}, []
    except OSError:
        raise Refused("Systemd-enhederne kunne ikke læses") from None
    for file in names:
        if not file.endswith((".mount", ".swap")):
            continue
        text = read_text(os.path.join(DISK_UNITS, file))
        values = dict(re.findall(r"^\s*(What|Where)\s*=\s*(.*?)\s*$", text, re.M))
        first = text.split("\n", 1)[0]
        name = first[len(DISK_MARK):] if first.startswith(DISK_MARK) else ""
        if APP_ID.fullmatch(name) and file == disk_unit_name(name) \
                and values.get("What", "").startswith("/dev/disk/by-uuid/"):
            ours_[name] = values["What"].rsplit("/", 1)[1]
        elif values.get("What"):
            others.append((values["What"], values.get("Where", "")))
    return ours_, others


def disk_vm_devices():
    """Kernel names that a virtual machine's description points at, also while it is shut down."""
    found = set()
    for path in glob.glob(os.path.join(DISK_LIBVIRT, "*.xml")):
        for device in re.findall(r"/dev/[^\s'\"<>]+", read_text(path)):
            found.add(disk_kname_of(device))
    return found - {""}


def disk_open_devices():
    """Kernel names of devices another process has open (a virtual machine on a raw disk, a running copy)."""
    found, proc = set(), disk_dev("/proc")
    try:
        pids = [p for p in os.listdir(proc) if p.isdigit() and int(p) != os.getpid()]
    except OSError:
        raise Refused("Det kan ikke ses, om disken er i brug") from None
    for pid in pids:
        if read_text(os.path.join(proc, pid, "comm")).strip() in DISK_LOOKERS:
            continue
        folder = os.path.join(proc, pid, "fd")
        try:
            handles = os.listdir(folder)
        except OSError:  # the process is gone
            continue
        for handle in handles:
            with contextlib.suppress(OSError):
                target = os.readlink(os.path.join(folder, handle))
                if target.startswith("/dev/"):
                    found.add(os.path.basename(target))
    return found


def disk_reference(value, nodes):
    """Kernel names that an fstab or unit source means: UUID=, LABEL=, PARTUUID=, PARTLABEL=, ID= or /dev/..."""
    value = value.strip()
    key, eq, rest = value.partition("=")
    if eq and key in ("UUID", "LABEL", "PARTUUID", "PARTLABEL"):
        rest, field = rest.strip("\"'"), key.lower()
        return {n["kname"] for n in nodes if rest and n[field].lower() == rest.lower()}
    if eq and key == "ID":
        value = "/dev/disk/by-id/" + rest.strip("\"'")
    for prefix, field in (("/dev/disk/by-uuid/", "uuid"), ("/dev/disk/by-label/", "label"),
                          ("/dev/disk/by-partuuid/", "partuuid"), ("/dev/disk/by-partlabel/", "partlabel")):
        if value.startswith(prefix):
            rest = value[len(prefix):]
            return {n["kname"] for n in nodes if rest and n[field].lower() == rest.lower()}
    return {disk_kname_of(value)} - {""}


def disk_snapshot(conf):
    disks = disk_lsblk()
    nodes = [n for tree in disks.values() for n in tree]
    mounts = disk_findmnt()
    for row in mounts:
        real = disk_kname_of(row["source"])
        for n in nodes:
            if n["majmin"] and n["majmin"] == row["majmin"] or real and n["kname"] == real \
                    or row["uuid"] and n["uuid"] == row["uuid"]:
                n["mounts"].add(row["target"])
    swaps = set()
    for row in disk_lines(disk_dev("/proc/swaps")):
        swaps.add(disk_kname_of(row[0]))
    boot = []  # (kernel names, mount point) that start-up files tie to a disk, mounted or not
    for row in disk_lines(disk_dev("/etc/fstab")):
        if len(row) > 1:
            boot.append((disk_reference(row[0], nodes), row[1]))
    ours_, others = disk_units()
    boot += [(disk_reference(what, nodes), where) for what, where in others]
    for n in nodes:
        n["holders"] = bool(glob.glob(disk_dev(f"/sys/class/block/{glob.escape(n['kname'])}/holders/*")))
    uuids = collections.Counter(n["uuid"].lower() for n in {n["kname"]: n for n in nodes}.values() if n["uuid"])
    return {"disks": disks, "nodes": nodes, "mounts": mounts, "swaps": swaps - {""}, "boot": boot, "units": ours_,
            "byid": disk_byid(), "vm": disk_vm_devices(), "uuids": uuids,
            "serials": collections.Counter(t[0]["serial"] for t in disks.values())}


def disk_containing(snap, path):
    """The mount point that holds the folder."""
    real = os.path.realpath(path)
    found = [r["target"] for r in snap["mounts"] if path_inside(real, r["target"])]
    return max(found, key=len) if found else "/"


def disk_roles(conf, snap):
    """{disk kname: DISK_R_SYSTEM or DISK_R_RESERVE} for the disks that are never touched."""
    system_mounts = {disk_containing(snap, p) for p in (DATA, STATE, APPS, CONFIG)} | {"/"}
    reserve_mounts = {disk_containing(snap, p) for p in (RESERVE_ROOT, ZIGBEE_ROOT)}
    for entry in (conf.get("reserve") or {}).values():
        reserve_mounts |= {disk_containing(snap, entry[k]) for k in ("path", "copy_file") if isinstance(entry.get(k), str)}
    reserve_mounts.discard("/")
    in_reserve = lambda m: m in reserve_mounts or path_inside(m, RESERVE_ROOT) or path_inside(m, ZIGBEE_ROOT)
    in_system = lambda m: m in system_mounts or any(path_inside(m, d) for d in DISK_SYSTEM_DIRS)
    roles = {}
    for kname, tree in snap["disks"].items():
        names = {n["kname"] for n in tree}
        where = {m for n in tree for m in n["mounts"]} | {target for knames, target in snap["boot"] if knames & names}
        if any(in_reserve(m) for m in where):
            roles[kname] = DISK_R_RESERVE
        if any(in_system(m) and not in_reserve(m) for m in where):
            roles[kname] = DISK_R_SYSTEM
    return roles


def disk_rootless(snap):
    """True when no disk can be seen to hold "/". Then nothing is known well enough to write anywhere."""
    return not any("/" in n["mounts"] for n in snap["nodes"])


def disk_member(fstype):
    """Why a signature means the data belongs to something bigger, or None."""
    kind = fstype.lower()
    if kind.startswith("lvm"):
        return DISK_R_LVM
    if kind.startswith("zfs"):
        return DISK_R_ZFS
    if kind.startswith("crypto"):
        return DISK_R_LUKS
    if "raid" in kind:
        return DISK_R_RAID
    if kind.endswith("_member") or kind in ("bcache", "drbd", "ceph_bluestore"):
        return DISK_R_LAYER
    return None


def disk_layered(node):
    return disk_member(node["fstype"]) or (DISK_R_LAYER if node["type"] not in ("disk", "part") or node["holders"] else None)


def disk_used(snap, node):
    """The reasons every write and every mount respect, or None."""
    why = disk_layered(node)
    if why:
        return why
    if node["kname"] in snap["swaps"] or node["fstype"] == "swap" or "[SWAP]" in node["mounts"]:
        return DISK_R_SWAP
    if node["kname"] in snap["vm"]:
        return DISK_R_VM
    return None


def disk_drive_of(snap, node):
    """The drive (our unit) that means this file system, or ""."""
    return next((name for name, uuid_ in sorted(snap["units"].items())
                 if node["uuid"] and uuid_.lower() == node["uuid"].lower()), "")


def disk_place_ids(conf):
    return {p["id"] for p in conf["places"]} | {p["id"] for p in conf["bad_places"] if p["id"]}


def disk_adopt_reason(conf, snap, roles, disk, node, busy=()):
    """Why this part cannot be taken into use, or None."""
    top = snap["disks"][disk][0]
    if disk_rootless(snap):
        return DISK_R_NOROOT
    if disk in roles:
        return roles[disk]
    if disk in busy:
        return DISK_R_JOB
    if top["ro"] or node["ro"]:
        return DISK_R_RO
    why = disk_used(snap, node)
    if why:
        return why
    drive = disk_drive_of(snap, node)
    mine = os.path.join(DRIVES, drive) if drive else None
    if drive and drive in disk_place_ids(conf):
        return DISK_R_ADOPTED
    if any(node["kname"] in knames for knames, _ in snap["boot"]):
        return DISK_R_FSTAB
    if any(m != mine and not any(path_inside(m, a) for a in DISK_AUTOMOUNTS) for m in node["mounts"]):
        return DISK_R_MOUNTED
    if node["parttype"] in DISK_BOOT_TYPES:
        return DISK_R_BOOTPART
    if not node["fstype"]:
        return DISK_R_NOFS
    if node["fstype"] not in DISK_FS or not DISK_UUID.fullmatch(node["uuid"]):
        return DISK_R_FSTYPE
    if snap["uuids"][node["uuid"].lower()] > 1:
        return DISK_R_DOUBLE
    return None


def disk_format_reason(conf, snap, roles, disk, busy=()):
    """Why the whole disk cannot be formatted, or None."""
    tree = snap["disks"][disk]
    top = tree[0]
    if disk_rootless(snap):
        return DISK_R_NOROOT
    if disk in roles:
        return roles[disk]
    if disk in busy:
        return DISK_R_JOB
    if any(n["ro"] for n in tree):
        return DISK_R_RO
    for node in tree:
        why = disk_used(snap, node)
        if why:
            return why
        if disk_drive_of(snap, node):
            return DISK_R_DRIVE
        if node["mounts"]:
            return DISK_R_MOUNTED
        if any(node["kname"] in knames for knames, _ in snap["boot"]):
            return DISK_R_FSTAB
        if node["uuid"] and snap["uuids"][node["uuid"].lower()] > 1 and node["fstype"] == "btrfs":
            return DISK_R_DOUBLE
    if top["size"] < DISK_MIN_BYTES:
        return DISK_R_SMALL
    serial = top["serial"]
    if len(serial) < 4 or len(set(serial)) < 2 or snap["serials"][serial] > 1 or not snap["byid"].get(disk):
        return DISK_R_SERIAL
    return None


def disk_jobs():
    """The format jobs that are waiting or running."""
    jobs = all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else []
    return [j for j in jobs if j.get("what") == "disk-format" and j.get("state") in ("queued", "running")]


def disk_settle_jobs(conf):
    """A format that died (power cut, kill) is cleaned up before its disk or name is looked at again."""
    for job in disk_jobs():
        if JOB_APP.fullmatch(str(job.get("app") or "")):
            settle_app(conf, job["app"], False)


def disk_busy():
    return {j["kname"]: j["id"] for j in disk_jobs() if j.get("kname")}


# ---------------------------------------------------------------- listing

def disk_no_health(note):
    return {"state": "unknown", "temperature": None, "hours": None, "notes": [note]}


def disk_health(kname):
    """{"state": ok|warn|fail|sleeping|unknown, "temperature", "hours", "notes": [...]} from smartctl."""
    result = {"state": "unknown", "temperature": None, "hours": None, "notes": []}
    base = ["smartctl", "--json=c", "-i", "-H", "-A", "-n", "standby"]
    data = {}
    for extra in ([], ["-d", "sat"]):  # many USB boxes only answer when told what is inside
        code, out = run([*base, *extra, "/dev/" + kname], timeout=15, merge=False)
        if code == 127:
            result["notes"].append("smartmontools er ikke installeret")
            return result
        if code == 124:
            result["notes"].append("Disken svarede ikke i tide")
            return result
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        if "smart_status" in data or "STANDBY" in out or not kname.startswith("sd"):
            break
    table = lambda v: v if isinstance(v, dict) else {}
    count = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else None
    messages = table(data.get("smartctl")).get("messages")
    if any("STANDBY" in str(table(m).get("string")) for m in (messages if isinstance(messages, list) else [])):
        result["state"] = "sleeping"
        return result
    passed = table(data.get("smart_status")).get("passed")
    result["temperature"] = count(table(data.get("temperature")).get("current"))
    result["hours"] = count(table(data.get("power_on_time")).get("hours"))
    notes = []
    rows = table(data.get("ata_smart_attributes")).get("table")
    for row in rows if isinstance(rows, list) else []:
        number_, raw = table(row).get("id"), count(table(table(row).get("raw")).get("value"))
        if number_ in (5, 197, 198) and raw:
            notes.append("Disken har dårlige sektorer")
    nvme = table(data.get("nvme_smart_health_information_log"))
    low, limit = count(nvme.get("available_spare")), count(nvme.get("available_spare_threshold"))
    if count(nvme.get("media_errors")):
        notes.append("Disken har haft læsefejl")
    if (count(nvme.get("percentage_used")) or 0) >= 90 or low is not None and limit is not None and low < limit:
        notes.append("Disken er næsten slidt op")
    if count(nvme.get("critical_warning")):
        notes.append("Disken melder en kritisk advarsel")
    status = count(table(data.get("smartctl")).get("exit_status")) or 0
    if passed is True and status & 0x10:
        notes.append("Disken er tæt på sin fejlgrænse")
    if (result["temperature"] or 0) >= 60:
        notes.append("Disken er meget varm")
    if passed is False or status & 0x08:
        result["state"] = "fail"
        notes.insert(0, "Disken melder selv fejl. Tag en kopi af dine filer nu.")
    elif passed is True:
        result["state"] = "warn" if notes else "ok"
    else:
        notes.append("Disken oplyser ikke sit helbred")
    result["notes"] = list(dict.fromkeys(notes))
    return result


# ---- the health tool: smartmontools is fetched in its own job after a click that takes a drive into use or formats one

def disk_smart_missing():
    return not shutil.which("smartctl", path=ENV["PATH"])


def disk_smart_wanted(conf):
    """Never holds up or fails what the user asked for. Without the tool the page shows the health as unknown."""
    if disk_smart_missing() and shutil.which("apt-get", path=ENV["PATH"]):
        with contextlib.suppress(Refused, OSError):
            queue_job(conf, "disk-smart", "disk-smart")


def work_disk_smart(conf, job, spec):
    if not disk_smart_missing():
        return
    job.step("Henter helbredstjek til diskene")
    apt = ["env", "DEBIAN_FRONTEND=noninteractive", "NEEDRESTART_SUSPEND=1", "apt-get", "-o", "DPkg::Lock::Timeout=300"]
    install = ["install", "--no-install-recommends", "--no-remove", "smartmontools"]
    code, out = run([*apt, "-s", *install], timeout=600, log=job.log)
    if code:  # a new machine may not have the package lists yet
        run([*apt, "update"], timeout=900, log=job.log)
        code, out = run([*apt, "-s", *install], timeout=600, log=job.log)
    if not code and any(line.startswith("Remv ") for line in out.splitlines()):
        raise Refused("Helbredstjekket blev ikke hentet, fordi det ville fjerne andre programmer.")
    if not code:
        code, out = run([*apt, "-y", *install], timeout=1800, log=job.log)
    if code or disk_smart_missing():
        raise Refused(f"Helbredstjekket kunne ikke hentes: {last_line(out, 'apt-get fejlede')}")
    # Only the program smartctl is used. The package's own watcher would wake sleeping disks.
    run(["systemctl", "disable", "--now", "smartmontools.service"], timeout=60)


def disk_recover_smart(conf, job):
    job["error"] = "Hentningen af helbredstjekket blev afbrudt. Det hentes igen, næste gang et drev tages i brug."
    save_job(job)


def disk_measure(root, deadline):
    """({kind: bytes}, complete) for what is in a place. Never follows links or leaves the file system."""
    special = {"filer": "files", "delt": "files", "lost+found": "other", **PLACE_OWN, **dict.fromkeys(app_ids(), "apps")}
    sizes, seen = {}, set()
    try:
        device = os.lstat(root).st_dev
        with os.scandir(root) as entries:
            tops = list(entries)
    except OSError:
        return {}, False
    complete = True
    for top in tops:
        todo = [top.path]
        try:
            folder = top.is_dir(follow_symlinks=False)
        except OSError:
            continue
        kind = special.get(top.name, "folders")
        while todo:
            if time.monotonic() > deadline:
                return sizes, False
            path = todo.pop()
            try:
                info = os.lstat(path)
                if info.st_dev != device:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    with os.scandir(path) as entries:
                        todo += [e.path for e in entries]
            except OSError:
                complete = False
                continue
            if info.st_nlink > 1 and not stat.S_ISDIR(info.st_mode):
                if info.st_ino in seen:
                    continue
                seen.add(info.st_ino)
            sizes[kind] = sizes.get(kind, 0) + info.st_blocks * 512
    return sizes, complete


def disk_measure_beside(folder, place, deadline):
    """(bytes, complete) of a folder outside a place that still counts as part of it. 0 when it is on another file system."""
    try:
        if os.lstat(folder).st_dev != os.stat(place).st_dev:
            return 0, True
    except OSError:
        return 0, True
    sizes, complete = disk_measure(folder, deadline)
    return sum(sizes.values()), complete


def disk_place_rows(conf, units):
    deadline = time.monotonic() + DISK_SIZE_SECONDS
    rows = []
    for place in conf["places"]:
        path = place["path"]
        drive = path[len(DRIVES) + 1:] if path_inside(path, DRIVES) and path != DRIVES else ""
        row = {**place, "kind": "system" if place["id"] == "system" else "drive" if drive in units else "folder",
               "drive": drive if drive in units else "", "total": None, "free": None, "parts": [], "partial": False}
        probe = path
        while probe != "/" and not os.path.isdir(probe):
            probe = os.path.dirname(probe)
        try:
            usage = shutil.disk_usage(probe)
        except OSError:
            rows.append(row)
            continue
        sizes, complete = disk_measure(path, deadline) if probe == path else ({}, True)
        if place["id"] == "system":  # the system disk's machines have their own folder beside the place
            machines, all_of_it = disk_measure_beside(DISK_VM_SYSTEM, probe, deadline)
            if machines:
                sizes["vms"] = sizes.get("vms", 0) + machines
            complete = complete and all_of_it
        sizes["other"] = sizes.get("other", 0) + max(0, usage.used - sum(sizes.values()))
        row.update(total=usage.total, free=usage.free, partial=not complete,
                   parts=[{"what": k, "bytes": v} for k, v in sorted(sizes.items()) if v] + [{"what": "free", "bytes": usage.free}])
        rows.append(row)
    return rows


def disk_list(conf):
    snap = disk_snapshot(conf)
    roles, busy = disk_roles(conf, snap), disk_busy()
    disks = []
    asked_until = time.monotonic() + DISK_HEALTH_SECONDS
    for kname, tree in sorted(snap["disks"].items()):
        top = tree[0]
        inside = list({n["kname"]: n for n in tree[1:]}.values()) or ([top] if top["fstype"] else [])
        parts = []
        for node in inside:
            why = disk_adopt_reason(conf, snap, roles, kname, node, busy)
            drive = disk_drive_of(snap, node)
            holds = [p["id"] for p in conf["places"] if disk_containing(snap, p["path"]) in node["mounts"]]
            parts.append({"kname": node["kname"], "size": node["size"], "fstype": clean(node["fstype"], 40),
                          "label": clean(node["label"], 80), "uuid": clean(node["uuid"], 80),
                          "mounts": sorted(clean(m) for m in node["mounts"]), "drive": drive, "places": holds,
                          "adoptable": why is None, "adopt_reason": why or ""})
        refused = disk_format_reason(conf, snap, roles, kname, busy)
        if kname in busy:
            health = disk_no_health(DISK_R_JOB)
        elif time.monotonic() > asked_until:
            health = disk_no_health("Disken svarede ikke i tide")
        else:
            health = disk_health(kname)
        disks.append({"id": (snap["byid"].get(kname) or [""])[0], "kname": kname, "model": clean(top["model"], 80),
                      "serial": clean(top["serial"], 128), "size": top["size"], "transport": clean(top["tran"], 20),
                      "removable": top["rm"] or top["tran"] == "usb",
                      "health": health,
                      "protected": kname in roles, "reason": roles.get(kname, ""),
                      "formattable": refused is None, "format_reason": refused or "", "job": busy.get(kname, ""),
                      "parts": parts})
    drives = []
    for name, uuid_ in sorted(snap["units"].items()):
        drives.append({"name": name, "uuid": uuid_,
                       "connected": any(n["uuid"].lower() == uuid_.lower() for n in snap["nodes"]),
                       "mounted": os.path.ismount(os.path.join(DRIVES, name)),
                       "place": name in disk_place_ids(conf)})
    return {"disks": disks, "drives": drives, "places": disk_place_rows(conf, snap["units"]), "bad_places": conf["bad_places"]}


# ---------------------------------------------------------------- taking a drive into use and letting it go

def disk_raw_config(conf):
    """machine.json as it is, only when it can be rewritten without losing anything."""
    raw = trusted_json(CONFIG)
    if conf["broken"] or not raw and os.path.lexists(CONFIG) and read_text(CONFIG).strip() != "{}":
        raise Refused("machine.json kan ikke læses. Ret filen, og prøv igen.")
    if raw.get("places") is not None and not isinstance(raw.get("places"), list):
        raise Refused("places i machine.json skal være en liste. Ret filen, og prøv igen.")
    return raw


def disk_save_config(raw):
    text = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
    disk_save(CONFIG, text, "Indstillingerne kunne ikke gemmes (er systemdisken fuld?)")


def disk_save(path, text, failed):
    """atomic_write for a file everybody may read; a full disk leaves the old file and no leftovers."""
    old = os.umask(0o022)
    try:
        os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
        mode = stat.S_IMODE(os.stat(path).st_mode) if os.path.exists(path) else 0o644
        atomic_write(path, text, mode)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.{os.getpid()}.tmp"))
        raise Refused(failed) from None
    finally:
        os.umask(old)


def disk_name(value):
    if not isinstance(value, str) or not APP_ID.fullmatch(value) or value == "system":
        raise Refused("Navnet skal være 2-31 små bogstaver (a-z), tal eller bindestreg")
    return value


def disk_new_name(conf, snap, name, uuid_=""):
    """Refuses a name that is taken, before anything is changed."""
    disk_name(name)
    raw = disk_raw_config(conf)
    mountpoint = os.path.join(DRIVES, name)
    if name in disk_place_ids(conf) or any(isinstance(r, dict) and r.get("path") == mountpoint for r in raw.get("places") or []):
        raise Refused("Der er allerede et sted med det navn")
    if len(raw.get("places") or []) >= MAX_PLACES:
        raise Refused("Der er for mange steder i machine.json")
    unit = os.path.join(DISK_UNITS, disk_unit_name(name))
    if os.path.lexists(unit) and snap["units"].get(name, "").lower() != (uuid_.lower() or None):
        raise Refused("Navnet bruges af et andet drev")
    if os.path.islink(mountpoint) or os.path.lexists(mountpoint) and not os.path.isdir(mountpoint):
        raise Refused(f"{mountpoint} findes allerede og er ikke en mappe")
    if os.path.ismount(mountpoint) and not (uuid_ and snap["units"].get(name, "").lower() == uuid_.lower()):
        raise Refused(f"Der er allerede monteret noget på {mountpoint}. Vælg et andet navn.")
    if os.path.isdir(mountpoint) and not os.path.ismount(mountpoint) and os.listdir(mountpoint):
        raise Refused(f"Der ligger allerede filer i {mountpoint}. Flyt dem, eller vælg et andet navn.")


def disk_mountpoint(name):
    mountpoint = os.path.join(DRIVES, name)
    for folder in (DRIVES, mountpoint):
        try:
            os.mkdir(folder)
            os.chmod(folder, 0o755)  # the helper runs with a tight umask
        except FileExistsError:
            pass
        except OSError:
            raise Refused(f"Mappen {folder} kunne ikke oprettes (er systemdisken fuld?)") from None
        if os.path.islink(folder) or not os.path.isdir(folder):
            raise Refused(f"{folder} er ikke en mappe")
    if not root_only_path(mountpoint):
        raise Refused("Mappen eller en mappe over den kan ændres af andre end root")
    return mountpoint


def disk_device_unit(uuid_):
    return "dev-disk-by\\x2duuid-" + uuid_.replace("-", "\\x2d") + ".device"


def disk_gone_unit(name):
    return f"{DISK_BACK_UNIT}-gone-{name}.service"


def disk_unit_text(name, uuid_, fstype):
    """Nothing waits for it at start-up: it is mounted when the disk shows up (also when plugged in later)."""
    device = disk_device_unit(uuid_)
    options = DISK_FS_OPTIONS.get(fstype, "")
    if options:
        options = options.format(gid=share_gid())
    return (f"{DISK_MARK}{name}\n"
            f"[Unit]\nDescription=Kiosk Warden drive {name}\nDefaultDependencies=no\nBindsTo={device}\n"
            f"After=local-fs-pre.target {device}\nWants={DISK_BACK_UNIT}@{name}.service\nWants={disk_gone_unit(name)}\n"
            f"Conflicts=umount.target\nBefore=umount.target docker.service libvirt-guests.service {DISK_BACK_UNIT}@{name}.service\n\n"
            f"[Mount]\nWhat=/dev/disk/by-uuid/{uuid_}\nWhere={os.path.join(DRIVES, name)}\nType={fstype}\n"
            f"Options=nofail,nosuid,nodev{options}\nTimeoutSec=30\n\n"
            f"[Install]\nWantedBy={device}\n")


def disk_back_text():
    """Runs each time a drive is mounted. At boot it waits for Docker and for the clean-up after a power cut."""
    return (f"{DISK_MARK}\n[Unit]\nDescription=Kiosk Warden: start what is on drive %i\n"
            "After=docker.service smbd.service kiosk-warden-machine-recover.service\n\n"
            f"[Service]\nType=oneshot\nExecStart={HELPER} disks back %i\n")


def disk_gone_text(name, uuid_):
    """Lives as long as the disk is plugged in. A drive that is taken out while something has a file open on it cannot be
    unmounted, and then it could not be mounted again when it comes back."""
    device = disk_device_unit(uuid_)
    return (f"{DISK_MARK}{name}\n[Unit]\nDescription=Kiosk Warden: let go of drive {name} when it is taken out\n"
            f"BindsTo={device}\nAfter={device}\n\n"
            f"[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/bin/true\nExecStop={HELPER} disks gone {name}\n"
            "TimeoutStopSec=150\n")


def disk_dead(mountpoint):
    """True when what is mounted there was a disk that is no longer in the machine."""
    source = ""
    for line in read_text(DISK_MOUNTINFO).splitlines():
        left, _, right = line.partition(" - ")
        row, tail = left.split(), right.split()
        if len(row) > 4 and row[4] == mountpoint and len(tail) > 1:
            source = tail[1]
    return source.startswith("/dev/") and not os.path.exists(os.path.join(DISK_BLOCK, os.path.basename(source)))


def disk_gone(conf, name):
    """The drive was taken out (also run at every shutdown, where the disk is still there and nothing happens)."""
    mountpoint, unit = os.path.join(DRIVES, disk_name(name)), disk_unit_name(name)
    uuid_ = disk_units()[0].get(name)
    if not uuid_ or not os.path.ismount(mountpoint) or not disk_dead(mountpoint):
        return {}
    run_hooks(DRIVE_GONE, conf, mountpoint, together=True)
    if disk_dead(mountpoint):
        run(["umount", "--lazy", "--", mountpoint], timeout=60)
    if os.path.exists(os.path.join("/dev/disk/by-uuid", uuid_)):  # it is back already: only a loose cable
        run(["systemctl", "start", "--no-block", unit], timeout=30)
    return {}


def disk_back(conf, name):
    """A drive is there (again): the apps and shared folders on it are started. One that fails does not stop the others."""
    mountpoint = os.path.join(DRIVES, disk_name(name))
    if not os.path.ismount(mountpoint):
        raise Refused("Drevet findes ikke")
    for hook in list(DRIVE_BACK):
        try:
            hook(conf, mountpoint)
        except Exception as exc:
            print(f"kiosk-warden: {type(exc).__name__}: {exc}", file=sys.stderr)
    return {}


def disk_systemctl(*args, timeout=60):
    code, out = run(["systemctl", *args], timeout=timeout)
    if code == 127:
        raise Refused("systemctl findes ikke på maskinen")
    if code:
        raise Refused(last_line(out, "systemd kunne ikke udføre det"))


def disk_drop_unit(name):
    """Removes our unit and the empty folder, as far as possible. A drive that will not let go keeps its unit, so it
    can still be seen and released."""
    unit, mountpoint = disk_unit_name(name), os.path.join(DRIVES, name)
    run(["systemctl", "stop", unit], timeout=90)
    if os.path.ismount(mountpoint):
        return
    run(["systemctl", "disable", unit], timeout=90)
    path = os.path.join(DISK_UNITS, unit)
    if read_text(path).startswith(DISK_MARK):
        with contextlib.suppress(OSError):
            os.unlink(path)
    gone = os.path.join(DISK_UNITS, disk_gone_unit(name))
    if read_text(gone).startswith(DISK_MARK):
        run(["systemctl", "stop", disk_gone_unit(name)], timeout=160)
        with contextlib.suppress(OSError):
            os.unlink(gone)
    back = os.path.join(DISK_UNITS, DISK_BACK_UNIT + "@.service")
    with contextlib.suppress(OSError, Refused):
        if not disk_units()[0] and read_text(back).startswith(DISK_MARK):  # that was the last drive
            os.unlink(back)
    run(["systemctl", "daemon-reload"], timeout=60)
    run(["chattr", "-i", "--", mountpoint], timeout=10)
    with contextlib.suppress(OSError):
        os.rmdir(mountpoint)


def disk_mounted_at(mountpoint, node):
    for row in disk_findmnt():
        if row["target"] == mountpoint:
            return row["uuid"].lower() == node["uuid"].lower() or disk_kname_of(row["source"]) == node["kname"] \
                or row["majmin"] == node["majmin"]
    return False


def disk_own_root(mountpoint, fstype):
    """A place belongs to root and only root changes its top folder. What is in it is left as it is."""
    if fstype in DISK_FS_OPTIONS and fstype != "ntfs3":
        return False
    fd = os.open(mountpoint, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if fstype == "ntfs3":  # the kernel shows the top folder of an NTFS drive as 0777 whatever dmask says; this is kept on the drive
            if info.st_mode & 0o002 or info.st_uid != ROOT_UID or info.st_gid != share_gid():
                os.fchown(fd, ROOT_UID, share_gid())
                os.fchmod(fd, 0o775)
            return False
        if info.st_uid in (0, ROOT_UID) and not info.st_mode & 0o022:
            return False
        os.fchown(fd, ROOT_UID, -1)
        os.fchmod(fd, stat.S_IMODE(info.st_mode) & 0o755 | 0o755)
        return True
    finally:
        os.close(fd)


def disk_take(conf, uuid_, name, title, min_free):
    """Mounts the file system with that UUID under DRIVES/name and makes it a place. The caller holds the disks lock.
    The place in machine.json is written last; until then every step is undone on failure and can be run again."""
    snap = disk_snapshot(conf)
    found = {n["kname"]: (d, n) for d, tree in snap["disks"].items() for n in tree if n["uuid"].lower() == uuid_.lower()}
    if not found:
        raise Refused("Disken er ikke længere sat i. Sæt den i, og prøv igen.")
    if len(found) > 1:
        raise Refused(DISK_R_DOUBLE)
    disk, node = next(iter(found.values()))
    why = disk_adopt_reason(conf, snap, disk_roles(conf, snap), disk, node, disk_busy_other())
    if why:
        raise Refused(why)
    half = disk_drive_of(snap, node)  # a unit without a place: an earlier try was cut off
    if half and half != name:
        disk_new_name(conf, snap, name)
        disk_drop_unit(half)
        snap = disk_snapshot(conf)
    disk_new_name(conf, snap, name, node["uuid"])
    fstype = DISK_FS[node["fstype"]]
    mountpoint = os.path.join(DRIVES, name)
    if fstype in DISK_FS_OPTIONS:
        share_gid()  # the group the drive is mounted for is made before anything is touched
    for where in sorted(node["mounts"] - {mountpoint}, key=len, reverse=True):
        code, _ = run(["umount", "--", where], timeout=60)
        if code:
            raise Refused(f"Drevet er i brug på {where}. Luk det, der bruger det, og prøv igen.")
    disk_mountpoint(name)
    if not os.path.ismount(mountpoint):
        # While the drive is away, nothing (an app that starts early) can fill the system disk through the empty folder.
        run(["chattr", "+i", "--", mountpoint], timeout=10)
    try:
        disk_save(os.path.join(DISK_UNITS, DISK_BACK_UNIT + "@.service"), disk_back_text(),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(os.path.join(DISK_UNITS, disk_gone_unit(name)), disk_gone_text(name, node["uuid"]),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_save(os.path.join(DISK_UNITS, disk_unit_name(name)), disk_unit_text(name, node["uuid"], fstype),
                  "Monteringen kunne ikke gemmes (er systemdisken fuld?)")
        disk_systemctl("daemon-reload")
        disk_systemctl("enable", disk_unit_name(name))
        try:
            disk_systemctl("start", disk_unit_name(name), timeout=90)
        except Refused as exc:
            hint = " Blev drevet ikke lukket pænt i Windows, så skub det ud der først." if fstype in DISK_FS_OPTIONS else ""
            raise Refused(f"Drevet kunne ikke monteres: {exc}.{hint}") from None
        if not os.path.ismount(mountpoint) or not disk_mounted_at(mountpoint, node):
            raise Refused("Drevet blev ikke monteret. Tag det ud, sæt det i igen, og prøv igen.")
        try:
            chowned = disk_own_root(mountpoint, fstype)
        except OSError:
            raise Refused("Ejeren af drevets øverste mappe kunne ikke ændres") from None
        raw = disk_raw_config(conf)
        others = [p["path"] for p in conf["places"]]
        error = place_error(mountpoint, others)
        if error:
            raise Refused(error)
        place = {"id": name, "name": title, "path": mountpoint, "min_free_gb": min_free}
        raw["places"] = [*(raw.get("places") or []), place]
        disk_save_config(raw)
    except BaseException:
        disk_drop_unit(name)
        raise
    return {"place": place, "chowned": chowned}


def disk_busy_other():
    """Disks a format job still has to write to (the job that is taking its own disk into use does not count)."""
    return {j["kname"] for j in disk_jobs() if j.get("kname") and j.get("phase") not in ("formatted", "adopted")}


def disk_wanted(req):
    """(title, min_free_gb) of a new place."""
    title = plain_text(req.get("title") or req.get("name") or "", "Navnet på stedet", 40).strip()
    if not title or not title.isprintable():
        raise Refused("Navnet på stedet er ikke gyldigt")
    free = req.get("min_free_gb", 5)
    if not number(free) or not 0 <= free <= 100_000:
        raise Refused("Den frie plads skal være et tal mellem 0 og 100000 GB")
    return title, free


@contextlib.contextmanager
def disk_lock(wait=5):
    with Lock("diskops", wait) as lock:
        if not lock.got:
            raise Refused("Der arbejdes allerede med drevene. Vent et øjeblik, og prøv igen.")
        yield


def disk_adopt(conf, req):
    name = disk_name(req.get("name"))
    uuid_ = req.get("uuid")
    if not isinstance(uuid_, str) or not DISK_UUID.fullmatch(uuid_):
        raise Refused("Vælg et drev på listen")
    title, free = disk_wanted(req)
    disk_settle_jobs(conf)
    with disk_lock():
        if any(j.get("drive") == name for j in disk_jobs()):
            raise Refused("Navnet bruges af en formatering, der er i gang")
        taken = disk_take(load_conf(), uuid_, name, title, free)
    disk_smart_wanted(conf)
    return taken


def disk_user_names(path, text, pattern):
    """What the page calls the owner of one of our own files; the file's name when it is not one we know."""
    kind = os.path.basename(os.path.dirname(path))
    base = os.path.basename(path).split(".")[0]
    if kind == "stacks":
        return [f"appen {clean((read_json(os.path.join(os.path.dirname(path), base + '.json')) or {}).get('name') or base, 40)}"]
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict) and base == "shares" and isinstance(data.get("shares"), dict):
        return [f"den delte mappe {clean(row.get('name') or key, 40)}" for key, row in data["shares"].items()
                if isinstance(row, dict) and pattern.search(json.dumps(row))]
    if isinstance(data, dict) and kind == "vms":
        return [f"maskinen {clean(data.get('name') or base, 40)}"]
    return [os.path.basename(path)]


def disk_users(conf, name):
    """What still points into the drive; names for the refusal."""
    mountpoint = os.path.join(DRIVES, name)
    pattern = re.compile(re.escape(mountpoint) + r"(?![A-Za-z0-9_.+-])|\"place\"\s*:\s*\"" + re.escape(name) + "\"")
    found = []
    for entry, row in (conf.get("reserve") or {}).items():
        if any(isinstance(row.get(k), str) and path_inside(row[k], mountpoint) for k in ("path", "copy_file")):
            found.append(f"reserven ({entry})")
    for spec in all_specs():
        if any(f.get("host") and path_inside(f["host"], mountpoint) for f in spec.get("folders", [])):
            found.append(f"appen {clean(spec.get('name') or spec['id'], 40)}")
    try:
        items = containers() or []
    except Refused:
        raise Refused("Docker svarer ikke, så det kan ikke ses, om drevet er i brug") from None
    for item in items:
        if any(path_inside(f["host"], mountpoint) for f in item["folders"] if f["host"].startswith("/")):
            found.append(f"containeren {clean(item['name'], 60)}")
    files = glob.glob(os.path.join(DISK_SAMBA, "*.conf")) + glob.glob(os.path.join(DISK_LIBVIRT, "*.xml")) \
        + [p for p in glob.glob(os.path.join(os.path.dirname(APPS), "**", "*.json"), recursive=True)
           if os.path.dirname(p) != APPS]
    for folder, _dirs, names in os.walk(STATE):
        if os.path.relpath(folder, STATE).split(os.sep)[0] not in ("jobs", "tmp", "locks"):
            files += [os.path.join(folder, n) for n in names if n.endswith((".json", ".conf", ".xml", ".yml", ".yaml"))]
    for path in sorted(files):
        if os.path.abspath(path) != os.path.abspath(CONFIG):
            text = read_text(path)
            if pattern.search(text):
                found += disk_user_names(path, text, pattern)
    if any(f.startswith("den delte mappe ") for f in found):  # Samba's own file only repeats what the shares say
        found = [f for f in found if f != "kiosk-warden.conf"]
    return list(dict.fromkeys(found))


def disk_release(conf, req):
    name = disk_name(req.get("name"))
    disk_settle_jobs(conf)
    with disk_lock():
        conf = load_conf()
        snap_units, _ = disk_units()
        mountpoint = os.path.join(DRIVES, name)
        raw = disk_raw_config(conf)
        rows = raw.get("places") or []
        keep = [r for r in rows if not (isinstance(r, dict) and isinstance(r.get("path"), str)
                                        and path_inside(r["path"], mountpoint))]
        mine = name in snap_units
        if not mine and len(keep) == len(rows):
            raise Refused("Drevet findes ikke")
        if not mine and os.path.ismount(mountpoint):
            raise Refused("Drevet er monteret i hånden og fjernes i fstab og machine.json")
        users = disk_users(conf, name)
        if users:
            raise Refused(f"Drevet bruges stadig og kan ikke frigives. Fjern det først fra: {', '.join(users[:8])}")
        if mine and os.path.ismount(mountpoint):
            code, _ = run(["systemctl", "stop", disk_unit_name(name)], timeout=120)
            if code == 127:
                raise Refused("systemctl findes ikke på maskinen")
            if code or os.path.ismount(mountpoint):
                raise Refused("Drevet er i brug og kan ikke frigives. Luk det, der bruger det, og prøv igen.")
        if len(keep) != len(rows):
            raw["places"] = keep
            try:
                disk_save_config(raw)
            except Refused:
                run(["systemctl", "start", "--no-block", disk_unit_name(name)])  # nothing was released
                raise
        if mine:
            disk_drop_unit(name)
    return {}


# ---------------------------------------------------------------- formatting

def disk_by_request(snap, wanted):
    """The kernel name of the whole disk with that by-id name."""
    if not isinstance(wanted, str) or not DISK_BYID.fullmatch(wanted):
        raise Refused("Vælg en disk på listen")
    found = next((k for k, names in snap["byid"].items() if wanted in names and k in snap["disks"]), None)
    if not found:
        raise Refused("Disken er ikke længere sat i")
    return found


def disk_check_format(conf, snap, wanted, serial):
    """Every check before a format; returns (kname, the disk's node)."""
    kname = disk_by_request(snap, wanted)
    top = snap["disks"][kname][0]
    why = disk_format_reason(conf, snap, disk_roles(conf, snap), kname)
    if why:
        raise Refused(why)
    if not isinstance(serial, str) or serial.strip() != top["serial"]:
        raise Refused("Serienummeret passer ikke. Skriv hele serienummeret, som det står på listen.")
    if disk_open_devices() & {n["kname"] for n in snap["disks"][kname]}:
        raise Refused(DISK_R_OPEN)
    return kname, top


def disk_format(conf, req):
    disk_settle_jobs(conf)
    name = disk_name(req.get("name"))
    title, free = disk_wanted(req)
    with disk_lock():
        snap = disk_snapshot(conf)
        kname, top = disk_check_format(conf, snap, req.get("disk"), req.get("serial"))
        disk_new_name(conf, snap, name)
        for tool in ("mkfs.ext4", "wipefs"):
            if run([tool, "-V"], timeout=10)[0] == 127:
                raise Refused(f"Programmet {tool} mangler på maskinen")
        jobs = disk_jobs()
        if any(j.get("drive") == name for j in jobs):
            raise Refused("Navnet bruges af en formatering, der er i gang")
        if any(j.get("kname") == kname for j in jobs):
            raise Refused(DISK_R_JOB)
        wanted = snap["byid"][kname][0]
        lock_name = "disk-" + re.sub(r"[^A-Za-z0-9_.:+-]", "_", wanted)[:100]
        spec = {"disk": wanted, "serial": top["serial"], "size": top["size"], "name": name, "title": title,
                "min_free_gb": free}
        return queue_job(conf, lock_name, "disk-format", spec, kname=kname, drive=name)


def disk_claim(kname):
    """An exclusive hold on the whole disk: the kernel refuses it while anything on the disk is mounted or assembled,
    and refuses all of those while we hold it."""
    try:
        return os.open(disk_dev("/dev/" + kname), os.O_RDWR | os.O_EXCL)
    except OSError as exc:
        if exc.errno == errno.EBUSY:
            raise Refused("Disken er i brug. Afmontér den, og prøv igen.") from None
        raise Refused("Disken kunne ikke åbnes. Tag den ud, sæt den i igen, og prøv igen.") from None


def disk_same_device(fd, node):
    info = os.fstat(fd)
    return stat.S_ISBLK(info.st_mode) and node["majmin"] == f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"


def disk_signatures(kname, tree):
    """A last look at the bytes themselves (lsblk shows what udev remembers)."""
    for name in dict.fromkeys(n["kname"] for n in tree):
        code, out = run(["wipefs", "--json", "--no-act", "/dev/" + name], timeout=60, merge=False)
        try:
            found = json.loads(out or "{}")["signatures"] if out.strip() else []
            kinds = [str(s["type"]) for s in found]
        except (ValueError, KeyError, TypeError):
            code = 1
        if code:
            raise Refused("Diskens indhold kunne ikke undersøges, så den formateres ikke")
        for kind in kinds:
            why = disk_member(kind)
            if why:
                raise Refused(why)


def disk_gpt(total, sector, disk_guid, part_guid):
    """([(offset, bytes)], first partition byte, partition bytes): a new GPT with one Linux partition."""
    sectors = total // sector
    entry_sectors = 16384 // sector
    first, last = 2 + entry_sectors, sectors - 2 - entry_sectors
    align = DISK_MIB // sector
    start, end = align, (last + 1) // align * align - 1
    if end <= start:
        raise Refused(DISK_R_SMALL)
    entry = struct.pack("<16s16sQQQ72s", uuid.UUID(DISK_LINUX_TYPE).bytes_le, part_guid.bytes_le, start, end, 0,
                        "Kiosk Warden".encode("utf-16-le"))
    entries = entry.ljust(16384, b"\0")

    def header(mine, other, table):
        fields = [b"EFI PART", 0x00010000, 92, 0, 0, mine, other, first, last, disk_guid.bytes_le, table, 128, 128,
                  zlib.crc32(entries)]
        fields[3] = zlib.crc32(struct.pack("<8sIIIIQQQQ16sQIII", *fields))
        return struct.pack("<8sIIIIQQQQ16sQIII", *fields).ljust(sector, b"\0")

    protective = struct.pack("<B3sB3sII", 0, b"\0\x02\0", 0xEE, b"\xff\xff\xff", 1, min(sectors - 1, 0xFFFFFFFF))
    mbr = (bytes(446) + protective + bytes(48) + b"\x55\xaa").ljust(sector, b"\0")
    writes = [(sector, header(1, sectors - 1, 2)), (2 * sector, entries),
              ((sectors - 1 - entry_sectors) * sector, entries),
              ((sectors - 1) * sector, header(sectors - 1, 1, sectors - 1 - entry_sectors)), (0, mbr)]
    return writes, start * sector, (end - start + 1) * sector


def disk_write_at(fd, offset, data):
    view = memoryview(data)
    while view:
        done = os.pwrite(fd, view, offset)
        if done <= 0:
            raise OSError(errno.EIO, "nothing written")
        view, offset = view[done:], offset + done


def disk_write_table(fd, total, sector, disk_guid, part_guid):
    """Wipes the start and end of the disk (old tables and signatures), then writes the new table."""
    writes, start, _ = disk_gpt(total, sector, disk_guid, part_guid)
    edge = min(start + 3 * DISK_MIB, total)  # also the start of the new partition
    disk_write_at(fd, 0, bytes(edge))
    disk_write_at(fd, max(0, total - 3 * DISK_MIB), bytes(min(3 * DISK_MIB, total)))
    os.fsync(fd)
    for offset, data in writes:
        disk_write_at(fd, offset, data)
    os.fsync(fd)


def disk_reread(fd):
    try:
        fcntl.ioctl(fd, 0x125F)  # BLKRRPART
        return True
    except OSError:
        return False


def disk_settle():
    run(["udevadm", "settle", "--timeout=20"], timeout=30)


def disk_new_partition(kname, part_guid):
    """Waits for the partition we just made. Its random id cannot belong to any other disk."""
    link = f"/dev/disk/by-partuuid/{part_guid}"
    deadline = time.monotonic() + DISK_WAIT
    while True:
        disk_settle()
        part = disk_kname_of(link)
        if part and os.path.isdir(disk_dev(f"/sys/class/block/{kname}/{part}")):
            return link
        if time.monotonic() > deadline:
            raise Refused("Maskinen så ikke den nye partition. Tag disken ud, sæt den i igen, og formatér på ny.")
        run(["udevadm", "trigger", "--subsystem-match=block"], timeout=30)
        time.sleep(POLL)


def work_disk_format(conf, job, spec):
    if not spec:
        raise Refused("Jobbets oplysninger mangler")
    name = disk_name(spec.get("name"))
    job.step("Tjekker disken igen")
    disk_settle()
    kname = disk_by_request(disk_snapshot(conf), spec.get("disk"))
    fd = disk_claim(kname)
    guid, part_guid, fs_guid = uuid.uuid4(), uuid.uuid4(), str(uuid.uuid4())
    erased = False
    try:
        try:
            snap = disk_snapshot(conf)  # again, now that nothing can be mounted behind our back
            now_kname, top = disk_check_format(conf, snap, spec.get("disk"), spec.get("serial"))
            if now_kname != kname or top["size"] != spec.get("size") or not disk_same_device(fd, top):
                raise Refused("Disken er skiftet ud, siden du bad om formateringen. Der er ikke slettet noget.")
            disk_new_name(conf, snap, name)
            disk_signatures(kname, snap["disks"][kname])
            total = os.lseek(fd, 0, os.SEEK_END)
            sector = read_text(disk_dev(f"/sys/class/block/{kname}/queue/logical_block_size")).strip()
            sector = int(sector) if sector in ("512", "4096") else 0
            if not sector or total != top["size"]:
                raise Refused("Diskens størrelse kunne ikke læses sikkert. Der er ikke slettet noget.")
            job.step("Sletter disken")
            job.save(phase="wiping")
            erased = True
            disk_write_table(fd, total, sector, guid, part_guid)
            disk_reread(fd)
        finally:
            os.close(fd)
        partition = disk_new_partition(kname, part_guid)
        job.step("Laver filsystemet (det kan tage nogle minutter)")
        code, out = run(["mkfs.ext4", "-q", "-F", "-L", name[:16], "-m", "1", "-U", fs_guid, "-E", "root_owner=0:0",
                         "--", partition], timeout=DISK_MKFS_SECONDS, log=job.log)
        if code:
            raise Refused(f"Filsystemet kunne ikke laves: {last_line(out, 'mkfs.ext4 fejlede')}")
    except (Refused, OSError) as exc:
        if isinstance(exc, OSError):
            job.say(f"{type(exc).__name__}: {exc}")
            exc = Refused("Der kunne ikke skrives på disken. Tjek disken og kablet.")
        if erased:
            raise Refused(f"{str(exc).rstrip('.')}. Disken er delvist slettet: formatér den igen.") from None
        raise exc from None
    job.save(phase="formatted", uuid=fs_guid, title=spec.get("title"), min_free_gb=spec.get("min_free_gb"))
    job.step("Tager drevet i brug")
    run(["udevadm", "trigger", "--subsystem-match=block"], timeout=30)
    disk_settle()
    try:
        with disk_lock(60):
            disk_take(load_conf(), fs_guid, name, spec.get("title") or name, spec.get("min_free_gb", 5))
    except (Refused, OSError) as exc:
        why = str(exc) if isinstance(exc, Refused) else "Fejl på maskinen"
        raise Refused(f"Disken er formateret, men kunne ikke tages i brug: {why.rstrip('.')}. "
                      "Tryk Tag i brug på siden Drev.") from None
    job.save(phase="adopted")
    disk_smart_wanted(conf)


def disk_recover_format(conf, job):
    """A format cut off by a power cut or a kill. Nothing can be undone; say how far it got and finish what is safe."""
    phase = job.get("phase")
    if phase == "wiping":
        job["error"] = "Formateringen blev afbrudt, og disken er delvist slettet. Formatér den igen."
    elif phase == "formatted" and job.get("uuid") and job.get("drive"):
        job["error"] = "Disken er formateret, men ikke taget i brug. Tryk Tag i brug på siden Drev."
        try:
            with disk_lock():
                fresh = load_conf()
                if job["drive"] not in disk_place_ids(fresh):
                    disk_take(fresh, job["uuid"], job["drive"], job.get("title") or job["drive"],
                              job.get("min_free_gb", 5))
            job.update(state="ok", step="Færdig", error=None)
        except (Refused, OSError):
            pass
    elif phase == "adopted":
        job.update(state="ok", step="Færdig", error=None)
    else:
        job["error"] = "Formateringen kom ikke i gang. Der er ikke slettet noget."
    save_job(job)


def disk_command(conf, args):
    if len(args) == 3 and args[:2] == ["disks", "back"]:
        return disk_back(conf, args[2])
    if len(args) == 3 and args[:2] == ["disks", "gone"]:
        return disk_gone(conf, args[2])
    if args == ["disks", "list"]:
        return disk_list(conf)
    actions = {"adopt": disk_adopt, "release": disk_release, "format": disk_format}
    if len(args) != 2 or args[1] not in actions:
        raise Refused("Ukendt handling")
    req = read_stdin()
    if not isinstance(req, dict):
        raise Refused("Beskrivelsen er ikke gyldig")
    return actions[args[1]](conf, req)


HANDLERS["disks"] = disk_command
WORK["disk-format"] = work_disk_format
RECOVER["disk-format"] = disk_recover_format
WORK["disk-smart"] = work_disk_smart
RECOVER["disk-smart"] = disk_recover_smart
