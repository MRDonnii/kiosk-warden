# Virtual machines. Only libvirt domains "kw-<id>" with our record in VM_SPECS and the same uuid are ever changed. The
# reserve's machine is plain qemu, not libvirt's, and is never looked at. The host's network is never changed.
VM_URI = "qemu:///system"
VM_SPECS = "/etc/kiosk-warden/vms"
VM_SYSTEM = "/srv/kiosk-vm"  # the system disk's machine folder: DATA stays closed to the user qemu runs as
VM_NET = "kw-nat"
VM_BRIDGE = "virbr-kw"
VM_SUBNETS = ("192.168.193", "192.168.213", "10.213.193")
VM_XMLNS = "https://github.com/MRDonnii/kiosk-warden/vm"
VM_DNSMASQ_NS = "http://libvirt.org/schemas/network/dnsmasq/1.0"
VM_QEMU_USER = "libvirt-qemu"
VM_KVM = "/dev/kvm"
VM_MEMINFO = "/proc/meminfo"
VM_PROC = "/proc"
VM_SYSNET = "/sys/class/net"
VM_MOUNTS = "/proc/self/mounts"
VM_NO_OWNERS = ("exfat", "vfat", "msdos", "ntfs", "ntfs3", "fuseblk", "cifs", "smb3")  # qemu cannot be given the disk there
VM_GUESTS = "/etc/default/libvirt-guests"
VM_FIRMWARE = "/usr/share/qemu/firmware"
VM_RETRY_SECONDS = 300
VM_RETRIES = 12
VM_RESERVE_MB = 12288
VM_HOST_MB = 2048  # what a single machine always leaves to the host
VM_MAX = 32
VM_SNAPSHOTS = 10
VM_ISO_MAX = 50 * 1000 ** 3
VM_IMAGE_MAX = 8 * 1000 ** 3
VM_DOWNLOAD_SECONDS = 4 * 3600
VM_CHUNK = 1024 * 1024
VM_ISO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,120}\.[iI][sS][oO]")
VM_USER = re.compile(r"[a-z][a-z0-9_-]{0,30}")
VM_USERS_TAKEN = ("root", "daemon", "bin", "sys", "nobody", "admin", "sudo", "adm", "www-data")
VM_SSH_KEY = re.compile(r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|"
                        r"sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]{40,4000}={0,3}( [A-Za-z0-9 ._@+-]{0,100})?")
VM_SNAPSHOT = re.compile(r"kw-[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")
VM_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
VM_MAC = re.compile(r"52:54:00(:[0-9a-f]{2}){3}")
VM_DEV = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,14}")
VM_KEYBOARDS = ("dk", "us", "gb", "de", "se", "no", "fr", "es")
VM_OS = {
    "ubuntu-26.04": {"name": "Ubuntu Server 26.04", "min_disk": 10, "min_mem": 1024, "min_cpus": 1,
                     "image": "https://cloud-images.ubuntu.com/releases/resolute/release/ubuntu-26.04-server-cloudimg-amd64.img",
                     "sums": "https://cloud-images.ubuntu.com/releases/resolute/release/SHA256SUMS", "hash": "sha256"},
    # Debian publishes SHA512SUMS only.
    "debian-13": {"name": "Debian 13", "min_disk": 10, "min_mem": 512, "min_cpus": 1,
                  "image": "https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2",
                  "sums": "https://cloud.debian.org/images/cloud/trixie/latest/SHA512SUMS", "hash": "sha512"},
    "windows11": {"name": "Windows 11", "min_disk": 64, "min_mem": 4096, "min_cpus": 2, "windows": True, "secure": True},
    "windows": {"name": "Windows 10 eller Server", "min_disk": 32, "min_mem": 2048, "min_cpus": 1, "windows": True},
    "iso": {"name": "Andet system fra ISO", "min_disk": 5, "min_mem": 512, "min_cpus": 1},
}
# virtio drivers for Windows, a fixed release checked against the file it was when this was written
VM_DRIVERS = {"file": "virtio-win-0.1.302.iso", "size": 877373440,
              "url": "https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/"
                     "virtio-win-0.1.302-1/virtio-win-0.1.302.iso",
              "sha256": "303f7ae40dad495d6ae474fdc571df58958a4dbc5c37a522d80f9a203867949d"}
VM_OFF = "Sluk maskinen først."
VM_NO_LIBVIRT = "Maskinstyringen (libvirt) svarer ikke. Vent et øjeblik, eller genstart Kiosk."
VM_NO_FIRMWARE = "Maskinens firmware (UEFI) blev ikke fundet. Installér virtuelle maskiner igen under funktioner."
VM_GONE = "Maskinen findes ikke."
VM_WORKING = "Maskinen er i gang med noget andet. Vent til det er færdigt."
VM_COLD_ONLY = "Maskinen skal være slukket: denne udgave af Ubuntu kan ikke tage øjebliksbilleder, mens den kører. Luk den ned, og prøv igen."
VM_STUCK = "Maskinen er sat på pause, fordi drevet er fuldt eller ikke svarer. Frigør plads, og tryk på Fortsæt."
VM_PULLED = "Drevet blev taget ud, mens maskinen kørte, så den blev slukket."
VM_FULL = "Disken er ved at være fuld, så hentningen er stoppet. Frigør plads, og prøv igen."
VM_CUT = "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."
VM_INSECURE = "Hentningen blev sendt til en usikker adresse og er stoppet."
VM_TOO_BIG = "Filen på serveren er uventet stor og bliver ikke hentet."


# ------------------------------------------------------------ libvirt

def vm_virsh(*args, timeout=60):
    return run(["virsh", "-c", VM_URI, *args], timeout=timeout)


def vm_error(out, fallback):
    lines = [line.strip().removeprefix("error:").strip() for line in out.splitlines() if line.strip()]
    return clean(f"{fallback}: {lines[-1]}" if lines else fallback, 300)


def vm_virsh_ok(*args, timeout=60, fallback="Det lykkedes ikke"):
    code, out = vm_virsh(*args, timeout=timeout)
    if code:
        raise Refused(vm_error(out, fallback))
    return out


def vm_modern():
    """libvirt 10.10 and newer take UEFI variables as qcow2 by themselves and snapshot a machine that runs. Ubuntu 24.04 has 10.0."""
    found = re.search(r"(\d+)\.(\d+)\.\d+", run(["virsh", "--version"], timeout=10)[1])
    return not found or (int(found[1]), int(found[2])) >= (10, 10)


def vm_firmware(secure):
    """(code, template for the variables): what an older libvirt would have picked, from the descriptions the firmware brings."""
    for name in sorted(os.listdir(VM_FIRMWARE)) if os.path.isdir(VM_FIRMWARE) else []:
        data = read_json(os.path.join(VM_FIRMWARE, name))
        try:
            have = set(data["features"])
            code, variables = data["mapping"]["executable"], data["mapping"]["nvram-template"]
            fits = any(t["architecture"] == "x86_64" and "pc-q35-*" in t["machines"] for t in data["targets"])
            if fits and "uefi" in data["interface-types"] and code["format"] == variables["format"] == "raw" and \
                    all((feature in have) is secure for feature in ("secure-boot", "enrolled-keys")) and \
                    os.path.isfile(code["filename"]) and os.path.isfile(variables["filename"]):
                return code["filename"], variables["filename"]
        except (KeyError, TypeError):
            continue  # another kind of firmware
    raise Refused(VM_NO_FIRMWARE)


def vm_domain(vid):
    return "kw-" + vid


# virsh's warnings come on the same stream as its answer, before it: read the last line, or from the first tag.
def vm_last(out):
    return (out.strip().splitlines() or [""])[-1].strip()


def vm_parse(out):
    """The XML virsh wrote, or None."""
    try:
        return xml.etree.ElementTree.fromstring(out[max(0, out.find("<")):])
    except xml.etree.ElementTree.ParseError:
        return None


def vm_states(timeout=15):
    """{domain: state} of everything libvirt knows, None when it does not answer."""
    code, out = vm_virsh("list", "--all", timeout=timeout)
    if code:
        return None
    return dict(m.groups() for m in (re.fullmatch(r"\s*(?:\d+|-)\s+(\S+)\s+(.+?)\s*", line) for line in out.splitlines()) if m)


def vm_defined(rec, timeout=15):
    """True when our domain is there, False when there is none. A domain of that name that is not ours is refused."""
    code, out = vm_virsh("domuuid", vm_domain(rec["id"]), timeout=timeout)
    if code:
        if "failed to get domain" in out or "Domain not found" in out:
            return False
        raise Refused(VM_NO_LIBVIRT)
    if vm_last(out) != rec["uuid"]:
        raise Refused("Der findes en anden maskine med det navn, som Warden ikke har lavet. Den bliver ikke rørt.")
    return True


def vm_state(rec):
    """libvirt's word for the state ("running", "shut off", "paused" ...), "" when the domain is not defined."""
    if not vm_defined(rec):
        return ""
    return vm_last(vm_virsh_ok("domstate", vm_domain(rec["id"]), timeout=15, fallback="Tilstanden kan ikke læses"))


def vm_is_off(state):
    return state in ("", "shut off", "crashed")


def vm_missing(windows=False):
    need = ["virsh", "qemu-img"] + (["swtpm"] if windows else [])
    return [name for name in need if not shutil.which(name)]


def vm_ready(os_key=None):
    """Refuses with what to do when this machine cannot run virtual machines."""
    if vm_missing(bool(VM_OS.get(os_key, {}).get("secure"))):
        raise Refused("Virtuelle maskiner er ikke slået til. Tryk først på Installér under funktioner.")
    if not os.path.exists(VM_KVM):
        raise Refused("Processorens virtualisering er slået fra. Slå VT-x eller AMD-V til i maskinens BIOS.")


# ------------------------------------------------------------ records and folders

def vm_valid(rec, vid=None):
    """A record as vm_save writes it; anything else is left alone."""
    if not isinstance(rec, dict):
        return False
    text = lambda key, pattern: isinstance(rec.get(key), str) and bool(pattern.fullmatch(rec[key]))
    whole = lambda key: isinstance(rec.get(key), int) and not isinstance(rec.get(key), bool) and 0 < rec[key] < 10 ** 7
    return (text("id", APP_ID) and (vid is None or rec["id"] == vid) and text("place", APP_ID) and text("uuid", VM_UUID)
            and text("mac", VM_MAC) and rec.get("os") in VM_OS and rec.get("network") in ("nat", "lan")
            and isinstance(rec.get("name"), str) and isinstance(rec.get("autostart"), bool)
            and whole("cpus") and whole("memory_mb") and whole("disk_gb")
            and (rec.get("iso") == "" or text("iso", VM_ISO_NAME) and text("iso_place", APP_ID)))


def vm_read(vid):
    if not isinstance(vid, str) or not APP_ID.fullmatch(vid):
        return None
    rec = trusted_json(os.path.join(VM_SPECS, vid + ".json"))
    return rec if vm_valid(rec, vid) else None


def vm_get(vid):
    rec = vm_read(vid)
    if not rec:
        raise Refused(VM_GONE)
    return rec


def vm_records():
    try:
        names = sorted(os.listdir(VM_SPECS))
    except OSError:
        return []
    rows = (vm_read(n[:-5]) for n in names if n.endswith(".json"))
    return [r for r in rows if r]


def vm_root(place):
    return VM_SYSTEM if place["id"] == "system" else os.path.join(place["path"], "vm")


def vm_folder(conf, rec):
    return os.path.join(vm_root(place_of(conf, rec["place"])), "machines", rec["id"])


def vm_iso_path(conf, rec):
    return os.path.join(vm_root(place_of(conf, rec["iso_place"])), "iso", rec["iso"])


def vm_dir(path):
    """A folder of ours that qemu's user can pass through but not list or change."""
    try:
        os.mkdir(path, 0o711)
    except FileExistsError:
        pass
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != ROOT_UID or info.st_mode & 0o022:
        raise Refused(f"Mappen kan ændres af andre end root og bruges ikke: {path}")
    os.chmod(path, 0o711)
    return path


def vm_reach(path):
    """qemu does not run as root: every folder above its files must let it through."""
    while True:
        if not os.stat(path).st_mode & 0o001:
            raise Refused(f"Maskinen kan ikke komme ind i mappen. Giv andre lov til at gå igennem den (chmod o+x): {path}")
        if os.path.dirname(path) == path:
            return
        path = os.path.dirname(path)


def vm_fs(path):
    """The type of the file system the path is on, "" when it cannot be told."""
    best, kind = "", ""
    for line in read_text(VM_MOUNTS).splitlines():
        parts = line.split()
        if len(parts) > 2:
            mount = parts[1].replace("\\040", " ")
            if path_inside(path, mount) and len(mount) >= len(best):
                best, kind = mount, parts[2]
    return kind


def vm_needs_owners(place):
    """A machine's disk is handed to qemu's user while it runs, which Windows file systems cannot do."""
    kind = vm_fs(vm_root(place))
    if kind in VM_NO_OWNERS:
        raise Refused(f"Virtuelle maskiner kan ikke ligge på et drev med {kind}. Vælg et drev med ext4, xfs eller btrfs.")


def vm_tree(place):
    """The machine folders of a place, made when missing."""
    root = vm_dir(vm_root(place))
    for name in ("machines", "iso", "images", "removed"):
        vm_dir(os.path.join(root, name))
    vm_reach(root)
    return root


def vm_save(conf, rec):
    """The record, and a copy beside the disk so a removed machine can come back."""
    private_dir(VM_SPECS)
    text = json.dumps(rec, ensure_ascii=False) + "\n"
    try:
        folder = vm_folder(conf, rec)
        if os.path.isdir(folder):
            atomic_write(os.path.join(folder, "vm.json"), text)
    except Refused:
        pass  # the drive is away: the record alone is changed
    atomic_write(os.path.join(VM_SPECS, rec["id"] + ".json"), text)


def vm_forget(vid):
    try:
        os.unlink(os.path.join(VM_SPECS, vid + ".json"))
    except FileNotFoundError:
        pass
    vm_note(vid)


def vm_notes():
    data = read_json(os.path.join(STATE, "vm-state.json"))
    part = lambda key, kind: data[key] if isinstance(data.get(key), kind) else kind()
    return {"pending": [i for i in part("pending", list) if isinstance(i, str)],
            "failed": dict(part("failed", dict)), "tries": data["tries"] if isinstance(data.get("tries"), int) else 0}


def vm_notes_change(change):
    with Lock("_vm-state", 5):
        notes = vm_notes()
        change(notes)
        private_dir(STATE)
        atomic_write(os.path.join(STATE, "vm-state.json"), json.dumps(notes, ensure_ascii=False) + "\n")


def vm_note(vid):
    """The machine was handled by hand: nothing is waiting for it any more."""
    def change(notes):
        notes["pending"] = [i for i in notes["pending"] if i != vid]
        notes["failed"].pop(vid, None)

    vm_notes_change(change)


def vm_jobs(vid=None):
    """Jobs of machines that are waiting or running."""
    return [j for j in all_jobs() if str(j.get("what", "")).startswith("vm-") and j.get("state") in ("queued", "running")
            and (vid is None or j.get("app") == "vm-" + vid)]


@contextlib.contextmanager
def vm_locked(conf, vid):
    """The machine's lock, with dead jobs cleared away and no live job on it."""
    if not APP_ID.fullmatch(vid):
        raise Refused(VM_GONE)
    with Lock("vm-" + vid, 2) as lock:
        if not lock.got:
            raise Refused(VM_WORKING)
        settle_app(conf, "vm-" + vid, True)
        if vm_jobs(vid):
            raise Refused(VM_WORKING)
        yield


# ------------------------------------------------------------ the host

def vm_meminfo(key):
    found = re.search(rf"^{key}:\s+(\d+)", read_text(VM_MEMINFO), re.M)
    return int(found[1]) // 1024 if found else 0


def vm_host():
    total = vm_meminfo("MemTotal")
    return {"cpus": os.cpu_count() or 1, "memory_mb": total, "max_memory_mb": max(0, total - VM_HOST_MB)}


def vm_route():
    """(device, own address) towards the router, or None. Only read, never changed."""
    code, out = run(["ip", "-4", "route", "get", "1.1.1.1"], timeout=10)
    dev, src = re.search(r"\bdev (\S+)", out), re.search(r"\bsrc (\S+)", out)
    if code or not dev or not src or not VM_DEV.fullmatch(dev[1]):
        return None
    try:
        return dev[1], str(ipaddress.IPv4Address(src[1]))
    except ValueError:
        return None


def vm_lan_dev():
    route = vm_route()
    if not route:
        raise Refused("Kiosk har ingen netforbindelse lige nu, så maskinen kan ikke kobles direkte på netværket.")
    if not os.path.isdir(os.path.join(VM_SYSNET, route[0])):
        raise Refused("Netkortet blev ikke fundet. Brug nettet bag Kiosk i stedet.")
    if os.path.isdir(os.path.join(VM_SYSNET, route[0], "wireless")):
        raise Refused("Direkte på netværket virker ikke over wi-fi. Brug nettet bag Kiosk i stedet.")
    return route[0]


def vm_subnet():
    """A /24 that no route of the host overlaps."""
    taken = []
    for line in run(["ip", "-4", "route"], timeout=10)[1].splitlines():
        try:
            taken.append(ipaddress.ip_network(line.split()[0], strict=False))
        except (ValueError, IndexError):
            pass
    for base in VM_SUBNETS:
        mine = ipaddress.ip_network(base + ".0/24")
        if not any(mine.overlaps(other) for other in taken if other.prefixlen):
            return base
    raise Refused("Der er ikke et ledigt netværk til maskinerne. Brug direkte på netværket i stedet.")


def vm_net_xml(base, dns, uid):
    ET = xml.etree.ElementTree
    ET.register_namespace("dnsmasq", VM_DNSMASQ_NS)
    net = ET.Element("network")
    ET.SubElement(net, "name").text = VM_NET
    if uid:
        ET.SubElement(net, "uuid").text = uid
    ET.SubElement(net, "forward", mode="nat")
    ET.SubElement(net, "bridge", name=VM_BRIDGE, stp="on", delay="0")
    ET.SubElement(net, "dns", enable="no")  # no second DNS server beside the house's own
    ip = ET.SubElement(net, "ip", address=base + ".1", netmask="255.255.255.0")
    ET.SubElement(ET.SubElement(ip, "dhcp"), "range", start=base + ".10", end=base + ".250")
    if dns:
        options = ET.SubElement(net, f"{{{VM_DNSMASQ_NS}}}options")
        ET.SubElement(options, f"{{{VM_DNSMASQ_NS}}}option", value=f"dhcp-option=option:dns-server,{dns}")
    return ET.tostring(net, encoding="unicode")


def vm_temp_xml(text):
    fd, path = tempfile.mkstemp(suffix=".xml", dir=state_dir("tmp"))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def vm_define_xml(verb, text, fallback):
    path = vm_temp_xml(text)
    try:
        vm_virsh_ok(verb, path, "--validate", timeout=60, fallback=fallback)
    finally:
        os.unlink(path)


def vm_net_ensure():
    """Our own NAT network: made when missing, started when down. Guests get the host's own DNS server from DHCP."""
    with Lock("_vm-net", 60) as lock:
        if not lock.got:
            raise Refused(BUSY)
        code, out = vm_virsh("net-info", VM_NET, timeout=20)
        if code and "Network not found" not in out and "failed to get network" not in out:
            raise Refused(VM_NO_LIBVIRT)
        active = not code and bool(re.search(r"^Active:\s+yes", out, re.M))
        if not active:
            base, uid = None, None
            if not code:
                old = vm_virsh_ok("net-dumpxml", VM_NET, "--inactive", timeout=20, fallback="Netværket kan ikke læses")
                found = re.search(r"<ip address=['\"](\d+\.\d+\.\d+)\.1['\"]", old)
                kept = re.search(r"<uuid>([0-9a-f-]{36})</uuid>", old)
                base, uid = found[1] if found and found[1] in VM_SUBNETS else None, kept[1] if kept else None
            route = vm_route()
            vm_define_xml("net-define", vm_net_xml(base or vm_subnet(), route and route[1], uid), "Netværket kunne ikke oprettes")
            vm_virsh_ok("net-start", VM_NET, timeout=60, fallback="Netværket kunne ikke startes")
    vm_firewall()


def vm_firewall():
    """Docker sets forwarding to drop, which also cuts off our guests. Only our own bridge is let through."""
    iptables = lambda *args: run(["iptables", "-w", "5", *args], timeout=15)
    code, out = iptables("-S", "FORWARD")
    route = vm_route()
    if code or "-P FORWARD DROP" not in out or not route or iptables("-S", "DOCKER-USER")[0]:
        return
    dev = route[0]
    for rule in (["-i", VM_BRIDGE, "-o", dev, "-j", "ACCEPT"],
                 ["-i", dev, "-o", VM_BRIDGE, "-m", "conntrack", "--ctstate", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
                 ["-i", VM_BRIDGE, "-o", VM_BRIDGE, "-j", "ACCEPT"]):
        if iptables("-C", "DOCKER-USER", *rule)[0]:
            iptables("-I", "DOCKER-USER", *rule)


def vm_guests_off():
    """libvirt-guests would start machines again at boot, past the check for the reserve. Keep its file, add our lines.
    At a restart the house has no name server until the last machine is closed: 60 seconds at most, as before a takeover."""
    old = read_text(VM_GUESTS)
    if not os.path.isfile(VM_GUESTS) or "# Kiosk Warden" in old:
        return
    if not os.path.lexists(VM_GUESTS + ".kw-orig"):
        atomic_write(VM_GUESTS + ".kw-orig", old, 0o644)
    atomic_write(VM_GUESTS, old.rstrip("\n") + "\n\n# Kiosk Warden starts machines itself, after the reserve.\n"
                 "ON_BOOT=ignore\nON_SHUTDOWN=shutdown\nSHUTDOWN_TIMEOUT=60\n", 0o644)


# ------------------------------------------------------------ the domain

def vm_xml(conf, rec):
    ET = xml.etree.ElementTree
    ET.register_namespace("kw", VM_XMLNS)
    kind, folder = VM_OS[rec["os"]], vm_folder(conf, rec)
    windows, secure = bool(kind.get("windows")), bool(kind.get("secure"))
    sub = ET.SubElement
    dom = ET.Element("domain", type="kvm")
    sub(dom, "name").text = vm_domain(rec["id"])
    sub(dom, "uuid").text = rec["uuid"]
    sub(dom, "title").text = rec["name"]
    sub(sub(sub(dom, "metadata"), f"{{{VM_XMLNS}}}vm"), f"{{{VM_XMLNS}}}id").text = rec["id"]
    sub(dom, "memory", unit="MiB").text = str(rec["memory_mb"])
    sub(dom, "vcpu").text = str(rec["cpus"])
    nvram, modern = os.path.join(folder, "nvram.qcow2"), vm_modern()
    system = sub(dom, "os", **({"firmware": "efi"} if modern else {}))
    sub(system, "type", arch="x86_64", machine="q35").text = "hvm"
    # The variables are qcow2, so internal snapshots work with UEFI. libvirt 12 only finds a firmware when the template's
    # format is told too; one from before 10.10 does not know that word, so there the firmware is named.
    if modern:
        firmware = sub(system, "firmware")
        for feature in ("enrolled-keys", "secure-boot"):
            sub(firmware, "feature", enabled="yes" if secure else "no", name=feature)
        if secure:
            sub(system, "loader", secure="yes")
        sub(system, "nvram", templateFormat="raw", format="qcow2").text = nvram
    else:
        sub(system, "loader", readonly="yes", type="pflash", **({"secure": "yes"} if secure else {})).text = vm_firmware(secure)[0]
        sub(system, "nvram", format="qcow2").text = nvram
    features = sub(dom, "features")
    sub(features, "acpi")
    sub(features, "apic")
    if windows:
        hyperv = sub(features, "hyperv", mode="custom")
        sub(hyperv, "relaxed", state="on")
        sub(hyperv, "vapic", state="on")
        sub(hyperv, "spinlocks", state="on", retries="8191")
    if secure:
        sub(features, "smm", state="on")
    sub(dom, "cpu", mode="host-passthrough", check="none", migratable="on")
    clock = sub(dom, "clock", offset="localtime" if windows else "utc")
    sub(clock, "timer", name="rtc", tickpolicy="catchup")
    sub(clock, "timer", name="pit", tickpolicy="delay")
    sub(clock, "timer", name="hpet", present="no")
    if windows:
        sub(clock, "timer", name="hypervclock", present="yes")
    sub(dom, "on_poweroff").text = "destroy"
    sub(dom, "on_reboot").text = "restart"
    sub(dom, "on_crash").text = "destroy"
    devices = sub(dom, "devices")

    def disk(path, target, bus, device="disk", boot=None, fmt="raw"):
        cd = device == "cdrom"
        node = sub(devices, "disk", type="file", device=device, **({"snapshot": "no"} if fmt == "raw" else {}))
        sub(node, "driver", name="qemu", type=fmt, **({"discard": "unmap"} if fmt == "qcow2" else {}))
        if path:
            sub(node, "source", file=path)
        sub(node, "target", dev=target, bus=bus)
        if cd or fmt == "raw":
            sub(node, "readonly")
        if boot:
            sub(node, "boot", order=str(boot))

    disk(os.path.join(folder, "disk.qcow2"), "vda", "virtio", boot=1, fmt="qcow2")
    if "image" in kind:
        disk(os.path.join(folder, "seed.iso"), "vdb", "virtio")
    else:
        disk(vm_iso_path(conf, rec) if rec["iso"] else "", "sda", "sata", "cdrom", boot=2)
    drivers = os.path.join(vm_root(place_of(conf, rec["place"])), "images", VM_DRIVERS["file"])
    if windows and os.path.isfile(drivers):
        disk(drivers, "sdb", "sata", "cdrom")
    sub(devices, "controller", type="usb", model="qemu-xhci")
    if rec["network"] == "lan":
        nic = sub(devices, "interface", type="direct")
        sub(nic, "source", dev=vm_lan_dev(), mode="bridge")
    else:
        nic = sub(devices, "interface", type="network")
        sub(nic, "source", network=VM_NET)
    sub(nic, "mac", address=rec["mac"])
    sub(nic, "model", type="virtio")
    sub(devices, "serial", type="pty")
    sub(devices, "console", type="pty")
    sub(sub(devices, "channel", type="unix"), "target", type="virtio", name="org.qemu.guest_agent.0")
    sub(devices, "input", type="tablet", bus="usb")
    sub(sub(devices, "graphics", type="vnc"), "listen", type="socket")  # no TCP port: only root can reach it
    sub(sub(devices, "video"), "model", type="virtio")
    if secure:
        sub(sub(devices, "tpm", model="tpm-crb"), "backend", type="emulator", version="2.0")
    sub(devices, "memballoon", model="virtio")
    sub(sub(devices, "rng", model="virtio"), "backend", model="random").text = "/dev/urandom"
    return ET.tostring(dom, encoding="unicode")


def vm_define(conf, rec):
    if rec["iso"] and "image" not in VM_OS[rec["os"]] and not os.path.isfile(vm_iso_path(conf, rec)):
        raise Refused("ISO-filen findes ikke længere. Skub den ud, eller læg den op igen.")
    vm_define_xml("define", vm_xml(conf, rec), "Maskinen kunne ikke sættes op")
    vm_nvram(conf, rec)


def vm_nvram(conf, rec):
    """libvirt does not turn a raw firmware template into the qcow2 file itself (12.0 refuses at start), so it is made here
    from the template libvirt picked."""
    path = os.path.join(vm_folder(conf, rec), "nvram.qcow2")
    if os.path.isfile(path):
        return
    if vm_modern():
        out = vm_virsh_ok("dumpxml", vm_domain(rec["id"]), "--inactive", timeout=20, fallback="Maskinen kunne ikke sættes op")
        tree = vm_parse(out)
        node = tree.find("os/nvram") if tree is not None else None
        template = node.get("template") if node is not None else None
    else:
        template = vm_firmware(bool(VM_OS[rec["os"]].get("secure")))[1]
    if not template or not os.path.isfile(template):
        raise Refused(VM_NO_FIRMWARE)
    part = path + ".part"
    with contextlib.suppress(FileNotFoundError):
        os.unlink(part)
    vm_qemu_img("convert", "-f", "raw", "-O", "qcow2", template, part)
    os.replace(part, path)


def vm_start(conf, rec):
    """Starts a machine when the reserve's memory allows it. False when it already ran."""
    vm_ready(rec["os"])
    folder = vm_folder(conf, rec)
    if not os.path.isfile(os.path.join(folder, "disk.qcow2")):
        raise Refused("Maskinens disk findes ikke. Sæt drevet i, eller fjern maskinen.")
    state = vm_state(rec)
    if state == "running":
        return False
    if state == "paused":  # its memory is taken already
        vm_virsh_ok("resume", vm_domain(rec["id"]), fallback="Maskinen kunne ikke fortsætte")
        return True
    if not vm_is_off(state):
        raise Refused("Maskinen er ved at lukke ned. Vent lidt, og prøv igen.")
    with budget_hold(conf, rec["memory_mb"]):  # the standby's memory is never handed out
        vm_reach(folder)
        if rec["network"] == "nat":
            vm_net_ensure()
        vm_define(conf, rec)
        vm_virsh_ok("start", vm_domain(rec["id"]), timeout=120, fallback="Maskinen kunne ikke starte")
    return True


# ------------------------------------------------------------ disk space

def vm_committed(conf, device):
    """Bytes our machines' disks may still grow by on that file system."""
    total = 0
    for rec in vm_records():
        try:
            info = os.stat(os.path.join(vm_folder(conf, rec), "disk.qcow2"))
        except (OSError, Refused):
            continue
        if info.st_dev == device:
            total += max(0, rec["disk_gb"] * 2 ** 30 - info.st_blocks * 512)
    return total


def vm_spare(conf, folder):
    """The strictest min_free_gb of the places on the folder's file system."""
    device, spare = os.stat(folder).st_dev, [0.0]
    for place in conf["places"]:
        path = VM_SYSTEM if place["id"] == "system" else place["path"]
        try:
            if os.stat(path if os.path.isdir(path) else os.path.dirname(path)).st_dev == device:
                spare.append(place["min_free_gb"])
        except OSError:
            pass
    return max(spare)


def vm_free_bytes(conf, folder):
    """What machines may still take on the folder's file system."""
    return int((free_gb(folder) - vm_spare(conf, folder)) * 1e9 - vm_committed(conf, os.stat(folder).st_dev))


def vm_room_on_disk(conf, root, need):
    have = vm_free_bytes(conf, root)
    if need > have:
        raise Refused(f"Der er ikke plads nok på stedet. Ledigt til maskiner: {max(0, have) // 10 ** 9} GB. "
                      "Vælg en mindre disk eller et andet sted.")


# ------------------------------------------------------------ downloads

class VmHttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise Refused(VM_INSECURE)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def vm_open(url, timeout=60):
    opener = urllib.request.build_opener(VmHttpsOnly())
    return opener.open(urllib.request.Request(url, headers={"User-Agent": "kiosk-warden"}), timeout=timeout)


def vm_expected(url, name, kind):
    """The official checksum of one file from a SHA256SUMS or SHA512SUMS list."""
    with vm_open(url) as reply:
        text = reply.read(1024 * 1024).decode("utf-8", "replace")
    length = hashlib.new(kind).digest_size * 2
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name and re.fullmatch(rf"[0-9a-f]{{{length}}}", parts[0]):
            return parts[0]
    raise Refused("Den officielle kontrolsum blev ikke fundet. Prøv igen senere.")


def vm_hash(path, kind):
    digest = hashlib.new(kind)
    with open(path, "rb") as fh:
        while chunk := fh.read(VM_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def vm_fetch(url, part, job, label, kind, spare_gb):
    """Downloads into `part` and returns its checksum. The disk never gets fuller than spare_gb allows."""
    digest, total, shown, began = hashlib.new(kind), 0, -1, time.monotonic()
    folder = os.path.dirname(part)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(part)
    with vm_open(url) as reply:
        if not reply.geturl().startswith("https://"):
            raise Refused(VM_INSECURE)
        length = str(reply.headers.get("Content-Length") or "")
        length = int(length) if length.isdigit() else 0
        if length > VM_IMAGE_MAX:
            raise Refused(VM_TOO_BIG)
        if free_gb(folder) - length / 1e9 < spare_gb:
            raise Refused(VM_FULL)
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as out:
            while chunk := reply.read(VM_CHUNK):
                total += len(chunk)
                if total > VM_IMAGE_MAX:
                    raise Refused(VM_TOO_BIG)
                if time.monotonic() - began > VM_DOWNLOAD_SECONDS:
                    raise Refused("Hentningen tog for lang tid. Prøv igen.")
                if total // (64 * VM_CHUNK) != (total - len(chunk)) // (64 * VM_CHUNK) and free_gb(folder) < spare_gb:
                    raise Refused(VM_FULL)
                out.write(chunk)
                digest.update(chunk)
                if length and total * 10 // length != shown:
                    shown = total * 10 // length
                    job.step(f"{label}: {shown * 10} %")
            out.flush()
            os.fsync(out.fileno())
    if length and total != length:
        raise Refused(VM_CUT)
    return digest.hexdigest()


def vm_cached(conf, place, job, url, name, kind, expected, label):
    # expected(fresh) is the checksum the file must have
    """A checked download in the place's image folder; a file that still matches is used again."""
    folder = os.path.join(vm_root(place), "images")
    path, part = os.path.join(folder, name), os.path.join(folder, name + ".part")
    with Lock("_vm-images", VM_DOWNLOAD_SECONDS) as lock:
        if not lock.got:
            raise Refused(BUSY)
        want = expected(False)  # before the download: no point in fetching what cannot be checked
        if os.path.isfile(path) and not os.path.islink(path) and vm_hash(path, kind) == want:
            return path
        try:
            for attempt in (1, 2):  # "latest" may be replaced between the list and the file
                got = vm_fetch(url, part, job, label, kind, vm_spare(conf, folder))
                if got == expected(attempt > 1):
                    os.chmod(part, 0o644)
                    os.replace(part, path)
                    return path
            raise Refused("Kontrolsummen passer ikke med den officielle. Filen er slettet. Prøv igen senere.")
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise Refused(f"Filen kunne ikke hentes: {clean(str(getattr(exc, 'reason', None) or getattr(exc, 'strerror', None) or exc), 150)}") from None
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(part)


def vm_image(conf, place, job, os_key):
    kind = VM_OS[os_key]
    name = kind["image"].rsplit("/", 1)[1]
    seen = {}

    def expected(fresh):
        if fresh or "sum" not in seen:
            try:
                seen["sum"] = vm_expected(kind["sums"], name, kind["hash"])
            except (OSError, ValueError, http.client.HTTPException):
                path = os.path.join(vm_root(place), "images", name)
                seen["sum"] = read_text(path + ".sum").strip()
                if not os.path.isfile(path) or not seen["sum"]:
                    raise Refused("Den officielle kontrolsum kan ikke hentes. Kontrollér netforbindelsen, og prøv igen.") from None
                job.say("Ingen forbindelse: bruger det billede, der er hentet og kontrolleret før")
        return seen["sum"]

    path = vm_cached(conf, place, job, kind["image"], name, kind["hash"], expected, f"Henter {kind['name']}")
    atomic_write(path + ".sum", expected(False) + "\n")
    return path


def vm_drivers(conf, place, job):
    return vm_cached(conf, place, job, VM_DRIVERS["url"], VM_DRIVERS["file"], "sha256", lambda fresh: VM_DRIVERS["sha256"],
                     "Henter drivere til Windows")


# ------------------------------------------------------------ first boot settings

def vm_password_hash(password, salt=None):
    """SHA-512 crypt, as /etc/shadow has it (Python 3.13 has no crypt module)."""
    alphabet = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    salt = salt or "".join(secrets.choice(alphabet) for _ in range(16))
    key, grain = password.encode("utf-8"), salt.encode("ascii")[:16]
    sha = lambda data: hashlib.sha512(data).digest()
    repeat = lambda block, size: (block * (size // len(block) + 1))[:size]
    other = sha(key + grain + key)
    start = key + grain + repeat(other, len(key))
    bits = len(key)
    while bits:
        start += other if bits & 1 else key
        bits >>= 1
    mixed = sha(start)
    keys = repeat(sha(key * len(key)), len(key))
    salts = repeat(sha(grain * (16 + mixed[0])), len(grain))
    for round_ in range(5000):
        data = keys if round_ & 1 else mixed
        if round_ % 3:
            data += salts
        if round_ % 7:
            data += keys
        mixed = sha(data + (mixed if round_ & 1 else keys))
    out = ""
    order = [(i, i + 21, i + 42) for i in range(21)]
    for number_, (a, b, c) in enumerate(order):
        a, b, c = ((a, b, c), (b, c, a), (c, a, b))[number_ % 3]
        value = mixed[a] << 16 | mixed[b] << 8 | mixed[c]
        for _ in range(4):
            out += alphabet[value & 63]
            value >>= 6
    value = mixed[63]
    out += alphabet[value & 63] + alphabet[value >> 6 & 63]
    return f"$6${salt[:16]}${out}"


def vm_iso_write(path, label, files):
    """A small ISO 9660 image with Joliet names, enough for cloud-init's "cidata" drive. files is {name: bytes}."""
    sector = 2048
    both16 = lambda n: struct.pack("<H", n) + struct.pack(">H", n)
    both32 = lambda n: struct.pack("<I", n) + struct.pack(">I", n)
    padded = lambda data: data + b"\0" * (-len(data) % sector)
    date = bytes([126, 1, 1, 0, 0, 0, 0])

    def record(name, start, size, folder=False):
        body = b"\0" + both32(start) + both32(size) + date + bytes([2 if folder else 0, 0, 0]) + both16(1)
        body += bytes([len(name)]) + name + (b"" if len(name) % 2 else b"\0")
        return bytes([len(body) + 1]) + body

    names = sorted(files)
    starts, at = {}, 25
    for name in names:
        starts[name] = at
        at += max(1, -(-len(files[name]) // sector))

    def root(at_sector, encode):
        rows = record(b"\0", at_sector, sector, True) + record(b"\1", at_sector, sector, True)
        rows += b"".join(record(encode(n), starts[n], len(files[n])) for n in names)
        if len(rows) > sector:
            raise Refused("Der er for mange filer til opstartsdrevet.")
        return padded(rows)

    def descriptor(kind, joliet, l_table, root_sector):
        def text(value, size):
            if not joliet:
                return value.encode("ascii")[:size].ljust(size)
            data = value.encode("utf-16-be")[:size // 2 * 2]
            return (data + b"\0 " * size)[:size]

        head = bytes([kind]) + b"CD001" + b"\1\0" + text("", 32) + text(label, 32) + b"\0" * 8 + both32(at)
        head += (b"%/E".ljust(32, b"\0") if joliet else b"\0" * 32) + both16(1) + both16(1) + both16(sector) + both32(10)
        head += struct.pack("<I", l_table) + b"\0" * 4 + struct.pack(">I", l_table + 1) + b"\0" * 4
        head += record(b"\0", root_sector, sector, True)
        head += text("", 128) * 4 + text("", 37) * 3 + (b"0" * 16 + b"\0") * 4 + b"\1\0"
        return padded(head)

    table = lambda order, start: padded(bytes([1, 0]) + struct.pack(order + "IH", start, 1) + b"\0\0")
    image = b"\0" * 16 * sector
    image += descriptor(1, False, 19, 23) + descriptor(2, True, 21, 24) + padded(b"\xffCD001\1")
    image += table("<", 23) + table(">", 23) + table("<", 24) + table(">", 24)
    image += root(23, lambda n: re.sub(r"[^A-Z0-9_]", "", n.upper())[:8].encode("ascii") + b".;1")
    image += root(24, lambda n: n.encode("utf-16-be"))
    image += b"".join(padded(files[n]) or b"\0" * sector for n in names)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(image)
        out.flush()
        os.fsync(out.fileno())


def vm_seed(path, rec, login):
    """cloud-init's files. JSON is YAML too, so nothing the user typed can add settings of its own."""
    user = {"name": rec["user"], "shell": "/bin/bash", "groups": ["sudo"], "lock_passwd": not login.get("password_hash"),
            "sudo": "ALL=(ALL) ALL" if login.get("password_hash") else "ALL=(ALL) NOPASSWD:ALL"}
    if login.get("password_hash"):
        user["passwd"] = login["password_hash"]
    if login.get("ssh_key"):
        user["ssh_authorized_keys"] = [login["ssh_key"]]
    data = {"hostname": rec["id"], "users": [user], "ssh_pwauth": bool(login.get("password_hash")) and not login.get("ssh_key"),
            "timezone": timezone(), "keyboard": {"layout": login.get("keyboard", "dk")}, "package_update": True,
            "packages": ["qemu-guest-agent"], "runcmd": [["systemctl", "start", "qemu-guest-agent"]]}
    if rec["os"].startswith("debian"):  # its image has nothing that sets the text screen's keyboard, and cloud-init then fails
        data["write_files"] = [{"path": "/etc/default/keyboard", "content":
                                f'XKBMODEL="pc105"\nXKBLAYOUT="{data.pop("keyboard")["layout"]}"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n'}]
        data["packages"].append("console-setup")
        data["runcmd"].append(["systemctl", "restart", "keyboard-setup", "console-setup"])
    vm_iso_write(path, "cidata", {
        "user-data": ("#cloud-config\n" + json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
        "meta-data": json.dumps({"instance-id": rec["uuid"], "local-hostname": rec["id"]}).encode("utf-8")})
    try:
        owner = pwd.getpwnam(VM_QEMU_USER)
        os.chown(path, owner.pw_uid, owner.pw_gid)
    except (KeyError, OSError):
        pass  # libvirt hands the file over itself when the machine starts


# ------------------------------------------------------------ create

def vm_hardware(rec):
    """Refuses sizes the system or this machine cannot take."""
    kind, host = VM_OS[rec["os"]], vm_host()
    whole_number(rec["cpus"], kind["min_cpus"], host["cpus"], f"Antal processorkerner til {kind['name']}")
    if host["max_memory_mb"] < kind["min_mem"]:
        raise Refused("Kiosk har ikke hukommelse nok til det system.")
    whole_number(rec["memory_mb"], kind["min_mem"], host["max_memory_mb"], f"Hukommelse (MB) til {kind['name']}")
    whole_number(rec["disk_gb"], kind["min_disk"], 4000, f"Diskstørrelse (GB) til {kind['name']}")


def vm_media(conf, raw, rec):
    """Puts the chosen ISO on the record."""
    name = raw.get("iso") or ""
    if not name:
        rec.update(iso="", iso_place="")
        return
    if not isinstance(name, str) or not VM_ISO_NAME.fullmatch(name):
        raise Refused("ISO-filens navn er ikke gyldigt.")
    pid = raw.get("iso_place") or rec["place"]
    rec.update(iso=name, iso_place=place_of(conf, pid if isinstance(pid, str) else "")["id"])
    if not os.path.isfile(vm_iso_path(conf, rec)) or os.path.islink(vm_iso_path(conf, rec)):
        raise Refused("ISO-filen findes ikke. Læg den op først.")


def vm_login(raw):
    user, password, key = raw.get("user"), raw.get("password") or "", raw.get("ssh_key") or ""
    if not isinstance(user, str) or not VM_USER.fullmatch(user) or user in VM_USERS_TAKEN:
        raise Refused("Brugernavnet skal begynde med et lille bogstav og må ikke være root eller admin.")
    if password:
        plain_text(password, "Adgangskoden", 128)
        if len(password) < 8:
            raise Refused("Adgangskoden skal være mindst 8 tegn.")
    if key:
        key = plain_text(key.strip() if isinstance(key, str) else key, "SSH-nøglen", 4500)
        if not VM_SSH_KEY.fullmatch(key):
            raise Refused("SSH-nøglen er ikke en offentlig nøgle. Indsæt hele linjen fra .pub-filen.")
    if not password and not key:
        raise Refused("Vælg en adgangskode eller indsæt en SSH-nøgle, så du kan logge ind.")
    keyboard = raw.get("keyboard") or "dk"
    if keyboard not in VM_KEYBOARDS:
        raise Refused("Ukendt tastaturlayout.")
    login = {"ssh_key": key, "keyboard": keyboard}
    if password:
        login["password_hash"] = vm_password_hash(password)
    return user, login


def vm_create(conf, raw):
    if not isinstance(raw, dict):
        raise Refused("Maskinens oplysninger mangler.")
    os_key = raw.get("os")
    if not isinstance(os_key, str) or os_key not in VM_OS:
        raise Refused("Vælg et system på listen.")
    vm_ready(os_key)
    vid = raw.get("id")
    if not isinstance(vid, str) or not APP_ID.fullmatch(vid):
        raise Refused("Navnet må kun bruge små bogstaver, tal og bindestreg (2-31 tegn).")
    if os.path.lexists(os.path.join(VM_SPECS, vid + ".json")):
        raise Refused("Der er allerede en maskine med det navn.")
    if len(vm_records()) >= VM_MAX:
        raise Refused("Der er ikke plads til flere maskiner. Fjern en først.")
    states = vm_states()
    if states is None:
        raise Refused(VM_NO_LIBVIRT)
    if vm_domain(vid) in states:
        raise Refused("libvirt har allerede en maskine med det navn, som Warden ikke har lavet. Vælg et andet navn.")
    name = plain_text(raw.get("name") or vid, "Navnet", 40).strip() or vid
    place = place_of(conf, raw.get("place") if isinstance(raw.get("place"), str) else "")
    network = raw.get("network") or "nat"
    if network not in ("nat", "lan"):
        raise Refused("Vælg et netværk på listen.")
    for key in ("autostart", "start"):
        if not isinstance(raw.get(key, False), bool):
            raise Refused("Start-valget er ikke gyldigt.")
    rec = {"id": vid, "name": name, "os": os_key, "place": place["id"], "cpus": raw.get("cpus"),
           "memory_mb": raw.get("memory_mb"), "disk_gb": raw.get("disk_gb"), "network": network,
           "autostart": raw.get("autostart", False), "uuid": str(uuid.uuid4()),
           "mac": "52:54:00:" + ":".join(f"{b:02x}" for b in secrets.token_bytes(3)), "created": now(),
           "user": "", "iso": "", "iso_place": ""}
    vm_hardware(rec)
    vm_needs_owners(place)
    spec = {"record": rec, "start": raw.get("start", True)}
    root = vm_tree(place)
    if "image" in VM_OS[os_key]:
        rec["user"], spec["login"] = vm_login(raw)
    else:
        vm_media(conf, raw, rec)
        if not rec["iso"]:
            raise Refused("Vælg en ISO-fil at installere fra.")
    extra = 3 * 10 ** 9 if "image" in VM_OS[os_key] else 0  # the downloaded cloud image
    if VM_OS[os_key].get("windows") and not os.path.isfile(os.path.join(root, "images", VM_DRIVERS["file"])):
        extra += VM_DRIVERS["size"]
    vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30 + extra)
    if network == "lan":
        vm_lan_dev()
    if spec["start"]:
        budget_check(conf, rec["memory_mb"])
    return queue_job(conf, "vm-" + vid, "vm-create", spec)


def work_vm_create(conf, job, spec):
    rec = spec.get("record") if isinstance(spec, dict) else None
    if not vm_valid(rec) or job.data["app"] != "vm-" + rec["id"]:
        raise Refused("Maskinens oplysninger mangler.")
    vm_ready(rec["os"])
    kind = VM_OS[rec["os"]]
    place = place_of(conf, rec["place"])
    root = vm_tree(place)
    folder = vm_folder(conf, rec)
    if os.path.lexists(folder) or vm_read(rec["id"]):
        raise Refused("Der ligger allerede data for en maskine med det navn.")
    job.save(phase="files", uuid=rec["uuid"], vm_place=rec["place"])
    try:
        vm_guests_off()
        os.mkdir(folder, 0o711)
        os.chmod(folder, 0o711)
        atomic_write(os.path.join(folder, "vm.json"), json.dumps(rec, ensure_ascii=False) + "\n")
        disk = os.path.join(folder, "disk.qcow2")
        if "image" in kind:
            image = vm_image(conf, place, job, rec["os"])
            vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30)
            job.step("Laver disken")
            vm_qemu_img("convert", "-f", "qcow2", "-O", "qcow2", image, disk, timeout=3600)
            vm_qemu_img("resize", "-f", "qcow2", disk, f"{rec['disk_gb']}G")
            job.step("Skriver opstartsindstillinger")
            vm_seed(os.path.join(folder, "seed.iso"), rec, spec.get("login") or {})
        else:
            if kind.get("windows"):
                vm_drivers(conf, place, job)
            vm_room_on_disk(conf, root, rec["disk_gb"] * 2 ** 30)
            job.step("Laver disken")
            vm_qemu_img("create", "-f", "qcow2", disk, f"{rec['disk_gb']}G")
            os.chmod(vm_iso_path(conf, rec), 0o644)
        if rec["network"] == "nat":
            job.step("Gør netværket klar")
            vm_net_ensure()
        job.step("Sætter maskinen op")
        vm_define(conf, rec)
        vm_save(conf, rec)
        job.save(phase="committed")
    except BaseException:
        vm_undo(conf, job.data)
        raise
    if spec.get("start"):
        job.step("Starter maskinen")
        try:
            vm_start(conf, rec)
        except Refused as exc:  # the machine is made; only the start is left
            job.say(f"Maskinen er lavet, men startede ikke: {exc}")
            job.save(warning=str(exc))


def vm_qemu_img(*args, timeout=300):
    code, out = run(["qemu-img", *args], timeout=timeout)
    if code:
        raise Refused(vm_error(out.replace("qemu-img:", ""), "Disken kunne ikke laves"))


def vm_undo(conf, job):
    """Takes back a machine that was not finished. Only what carries the job's own uuid is removed."""
    vid, uid = str(job.get("app", ""))[3:], job.get("uuid")
    if not APP_ID.fullmatch(vid) or not isinstance(uid, str) or not VM_UUID.fullmatch(uid):
        return
    rec = vm_read(vid)
    if rec and rec["uuid"] != uid:
        return
    try:
        if vm_defined({"id": vid, "uuid": uid}):
            vm_virsh("destroy", vm_domain(vid), timeout=30)
            vm_virsh("undefine", vm_domain(vid), "--nvram", "--snapshots-metadata", timeout=30)
    except Refused as exc:
        print(exc, file=sys.stderr)
    place = next((p for p in conf["places"] if p["id"] == job.get("vm_place")), None)
    if place:
        folder = os.path.join(vm_root(place), "machines", vid)
        if os.path.isdir(folder) and not os.path.islink(folder) and \
                (not os.listdir(folder) or read_json(os.path.join(folder, "vm.json")).get("uuid") == uid
                 or all(n.startswith(".vm.json.") for n in os.listdir(folder))):
            shutil.rmtree(folder, ignore_errors=True)
        with Lock("_vm-images", 0) as lock:
            images = os.path.join(vm_root(place), "images")
            for name in os.listdir(images) if lock.got and os.path.isdir(images) else []:
                if name.endswith(".part"):
                    with contextlib.suppress(OSError):
                        os.unlink(os.path.join(images, name))
    if rec:
        vm_forget(vid)


def recover_vm_create(conf, job):
    rec = vm_read(str(job.get("app", ""))[3:])
    if job.get("phase") != "committed" and not (rec and rec["uuid"] == job.get("uuid")):
        vm_undo(conf, job)


# ------------------------------------------------------------ everyday actions

def vm_power(conf, verb, vid):
    with vm_locked(conf, vid):
        rec = vm_get(vid)
        dom = vm_domain(vid)
        if verb == "start":
            started = vm_start(conf, rec)
            vm_note(vid)
            return {"note": "Maskinen starter." if started else "Maskinen kørte allerede."}
        vm_ready()
        state = vm_state(rec)
        if vm_is_off(state):
            vm_note(vid)
            return {"note": "Maskinen var allerede slukket."}
        if verb == "kill":
            vm_virsh_ok("destroy", dom, fallback="Maskinen kunne ikke slukkes")
            vm_note(vid)
            return {"note": "Maskinen er slukket."}
        if state == "paused":
            raise Refused("Maskinen står på pause. Start den igen, eller sluk den hårdt.")
        if verb == "stop":
            vm_virsh_ok("shutdown", dom, fallback="Maskinen kunne ikke bedes om at lukke")
            vm_note(vid)
            return {"note": "Maskinen er bedt om at lukke ned. Svarer den ikke, så sluk den hårdt."}
        vm_virsh_ok("reboot", dom, fallback="Maskinen kunne ikke genstartes")
        return {"note": "Maskinen er bedt om at genstarte."}


def vm_eject(conf, vid):
    with vm_locked(conf, vid):
        vm_ready()
        rec = vm_get(vid)
        if "image" in VM_OS[rec["os"]] or not rec["iso"]:
            return {"note": "Der sidder ingen ISO i maskinen."}
        state = vm_state(rec)
        if not vm_is_off(state):
            vm_virsh_ok("change-media", vm_domain(vid), "sda", "--eject", "--live", "--config", "--force",
                        fallback="ISO'en kunne ikke skubbes ud")
        rec.update(iso="", iso_place="")
        if vm_is_off(state) and state:
            vm_define(conf, rec)
        vm_save(conf, rec)
        return {"note": "ISO'en er skubbet ud."}


def vm_edit(conf, vid, raw):
    if not isinstance(raw, dict) or not raw or set(raw) - {"name", "cpus", "memory_mb", "disk_gb", "network", "autostart",
                                                         "iso", "iso_place"}:
        raise Refused("Ændringen er ikke gyldig.")
    with vm_locked(conf, vid):
        rec = vm_get(vid)
        new = dict(rec)
        if "name" in raw:
            new["name"] = plain_text(raw["name"], "Navnet", 40).strip() or rec["id"]
        for key in ("cpus", "memory_mb", "disk_gb"):
            if key in raw:
                new[key] = raw[key]
        if "network" in raw:
            if raw["network"] not in ("nat", "lan"):
                raise Refused("Vælg et netværk på listen.")
            new["network"] = raw["network"]
        if "autostart" in raw:
            if not isinstance(raw["autostart"], bool):
                raise Refused("Start-valget er ikke gyldigt.")
            new["autostart"] = raw["autostart"]
        if "iso" in raw:
            if "image" in VM_OS[rec["os"]]:
                raise Refused("Maskinen er lavet fra et færdigt billede og bruger ikke ISO-filer.")
            vm_media(conf, raw, new)
        hardware = any(new[k] != rec[k] for k in ("cpus", "memory_mb", "disk_gb", "network", "iso", "iso_place"))
        if not hardware:
            if not new["autostart"]:
                vm_note(vid)
            vm_save(conf, new)
            return {"note": "Gemt."}
        vm_ready(rec["os"])
        state = vm_state(rec)
        if not vm_is_off(state):
            raise Refused(VM_OFF)
        if any(new[k] != rec[k] for k in ("cpus", "memory_mb", "disk_gb")):
            vm_hardware(new)
        if new["network"] == "nat" and rec["network"] != "nat":
            vm_net_ensure()
        if new["disk_gb"] != rec["disk_gb"]:
            if new["disk_gb"] < rec["disk_gb"]:
                raise Refused("En disk kan ikke gøres mindre.")
            if state and vm_snapshot_names(rec):
                raise Refused("Slet øjebliksbillederne, før disken gøres større.")
            folder = vm_folder(conf, rec)
            vm_room_on_disk(conf, os.path.dirname(folder), (new["disk_gb"] - rec["disk_gb"]) * 2 ** 30)
            vm_qemu_img("resize", "-f", "qcow2", os.path.join(folder, "disk.qcow2"), f"{new['disk_gb']}G")
            vm_save(conf, {**rec, "disk_gb": new["disk_gb"]})  # the disk has grown whatever happens next
        vm_define(conf, new)
        vm_save(conf, new)
        return {"note": "Gemt. Ændringen gælder, næste gang maskinen starter."}


def vm_autostart_set(conf, vid, value):
    if value not in ("on", "off"):
        raise Refused("Start-valget er ikke gyldigt.")
    return vm_edit(conf, vid, {"autostart": value == "on"})


# ------------------------------------------------------------ remove, restore, purge

def vm_snapshot_names(rec):
    out = vm_virsh_ok("snapshot-list", vm_domain(rec["id"]), "--name", timeout=30, fallback="Øjebliksbillederne kan ikke læses")
    return [n for n in out.split() if VM_SNAPSHOT.fullmatch(n)]


def vm_snapshots(rec):
    rows = []
    for name in vm_snapshot_names(rec):
        code, out = vm_virsh("snapshot-dumpxml", vm_domain(rec["id"]), name, timeout=20)
        tree = None if code else vm_parse(out)
        if tree is None:
            continue
        stamp_ = tree.findtext("creationTime") or ""
        rows.append({"name": name, "label": clean(tree.findtext("description") or "", 80), "state": clean(tree.findtext("state"), 20),
                     "created": int(stamp_) if stamp_.isdigit() else None})
    return sorted(rows, key=lambda r: (r["created"] or 0, r["name"]))


def vm_remove(conf, vid, raw):
    delete = isinstance(raw, dict) and raw.get("delete_disk") is True
    with vm_locked(conf, vid):
        vm_ready()
        rec = vm_get(vid)
        state = vm_state(rec)
        if not vm_is_off(state):
            raise Refused(VM_OFF)
        try:
            folder = vm_folder(conf, rec)
        except Refused:
            if delete:
                raise  # the data cannot be deleted while the drive is away
            folder = None
        there = bool(folder) and os.path.isdir(folder) and not os.path.islink(folder)
        if there and not delete and state:
            saved = [vm_virsh_ok("snapshot-dumpxml", vm_domain(vid), n, "--security-info", timeout=20,
                                 fallback="Øjebliksbillederne kan ikke læses") for n in vm_snapshot_names(rec)]
            saved = [text[max(0, text.find("<")):] for text in saved]
            text = json.dumps(saved)
            atomic_write(os.path.join(folder, "snapshots.json"), text)
            atomic_write(vm_kept_mark(rec["uuid"]), hashlib.sha256(text.encode()).hexdigest() + "\n")
        if state:
            flags = ["--nvram"] if delete else ["--keep-nvram", "--keep-tpm"]
            vm_virsh_ok("undefine", vm_domain(vid), *flags, "--snapshots-metadata", fallback="Maskinen kunne ikke fjernes")
        if there and delete:
            shutil.rmtree(folder)
        elif there:
            vm_save(conf, rec)
            removed = vm_dir(os.path.join(os.path.dirname(os.path.dirname(folder)), "removed"))
            os.rename(folder, os.path.join(removed, f"{vid}-{stamp()}"))
        vm_forget(vid)
        if folder is None:
            return {"note": "Maskinen er fjernet fra listen. Dens filer ligger stadig på drevet."}
        return {"note": "Maskinen og dens disk er slettet." if delete else "Maskinen er fjernet. Disken er gemt og kan hentes tilbage."}


def vm_removed_folder(conf, raw):
    pid, name = (raw.get("place"), raw.get("folder")) if isinstance(raw, dict) else (None, None)
    if not isinstance(name, str) or not REMOVED.fullmatch(name):
        raise Refused("Den fjernede maskine findes ikke.")
    place = place_of(conf, pid if isinstance(pid, str) else "")
    folder = os.path.join(vm_root(place), "removed", name)
    if not os.path.isdir(folder) or os.path.islink(folder):
        raise Refused("Den fjernede maskine findes ikke.")
    return place, folder


def vm_kept_mark(uid):
    """Our own note, on the machine itself, of the snapshots that were put beside a removed machine's disk."""
    return os.path.join(state_dir("vm-removed"), uid)


def vm_check_kept(folder):
    """A drive can have been prepared on another computer. Nothing in the folder may lead to a file outside it, for the
    guest would then read that file: no links, and no disk that is built on top of, or keeps its data in, another file."""
    root, name = os.path.split(folder)
    try:
        fd = open_dir(os.path.dirname(root), os.path.basename(root), name)
    except OSError:
        raise Refused("Den fjernede maskine findes ikke.") from None
    try:
        for entry in os.listdir(fd):
            if not stat.S_ISREG(os.stat(entry, dir_fd=fd, follow_symlinks=False).st_mode):
                raise Refused("Den gemte maskines mappe rummer en genvej eller noget andet, der ikke er en fil. Den hentes ikke tilbage.")
        for disk in ("disk.qcow2", "nvram.qcow2"):
            try:
                with os.fdopen(os.open(disk, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as fh:
                    head = fh.read(80).ljust(80, b"\0")
            except FileNotFoundError:
                continue
            number_ = lambda start, size: int.from_bytes(head[start:start + size], "big")
            # qcow2: the magic, the version, where the name of a backing file is, and (from version 3) features: 4 = data elsewhere
            if head[:4] != b"QFI\xfb" or number_(4, 4) not in (2, 3):
                raise Refused("Den gemte maskines disk kan ikke læses.")
            if number_(8, 8) or number_(4, 4) == 3 and number_(72, 8) & 4:
                raise Refused("Den gemte maskines disk bygger på en anden fil. Den hentes ikke tilbage.")
    finally:
        os.close(fd)


def vm_restore(conf, raw):
    place, source = vm_removed_folder(conf, raw)
    vm_check_kept(source)
    rec = trusted_json(os.path.join(source, "vm.json"))
    if not vm_valid(rec):
        raise Refused("Den gemte maskines oplysninger kan ikke læses.")
    with vm_locked(conf, rec["id"]):
        vm_ready(rec["os"])
        states = vm_states()
        if states is None:
            raise Refused(VM_NO_LIBVIRT)
        if os.path.lexists(os.path.join(VM_SPECS, rec["id"] + ".json")) or vm_domain(rec["id"]) in states:
            raise Refused("Der er allerede en maskine med det navn. Fjern den først.")
        rec["place"] = place["id"]
        rec["autostart"] = False
        vm_needs_owners(place)
        vm_tree(place)
        try:
            if rec["iso"] and not os.path.isfile(vm_iso_path(conf, rec)):
                rec.update(iso="", iso_place="")
        except Refused:
            rec.update(iso="", iso_place="")
        target = vm_folder(conf, rec)
        if os.path.lexists(target):
            raise Refused("Der ligger allerede data for en maskine med det navn.")
        private_dir(VM_SPECS)
        vm_save(conf, rec)  # first, so a power cut leaves a machine that can be seen
        try:
            os.rename(source, target)
            if rec["network"] == "nat":
                vm_net_ensure()
            vm_define(conf, rec)
        except BaseException:
            if os.path.isdir(target) and not os.path.exists(source):
                os.rename(target, source)
            vm_forget(rec["id"])
            raise
        vm_save(conf, rec)
        warning = vm_restore_snapshots(rec, target)
    return {"note": "Maskinen er hentet tilbage." + warning}


def vm_restore_snapshots(rec, folder):
    path = os.path.join(folder, "snapshots.json")
    try:
        with open(path, encoding="utf-8") as fh:
            whole = fh.read()
            saved = json.loads(whole)
    except (OSError, ValueError):
        return ""
    # A snapshot holds a whole machine, with any file or device of the host in it. Only what we wrote ourselves is used.
    known = read_text(vm_kept_mark(rec["uuid"])).strip() == hashlib.sha256(whole.encode()).hexdigest()
    lost = bool(saved) and not known
    for text in saved if known and isinstance(saved, list) else []:
        temp = vm_temp_xml(str(text))
        try:
            lost = bool(vm_virsh("snapshot-create", vm_domain(rec["id"]), temp, "--redefine", timeout=60)[0]) or lost
        finally:
            os.unlink(temp)
    for done in (path, vm_kept_mark(rec["uuid"])):
        with contextlib.suppress(OSError):
            os.unlink(done)
    return " Et eller flere øjebliksbilleder kunne ikke hentes tilbage." if lost else ""


def vm_purge(conf, raw):
    _place, folder = vm_removed_folder(conf, raw)
    with Lock("_vm-removed", 5) as lock:
        if not lock.got:
            raise Refused(BUSY)
        uid = read_json(os.path.join(folder, "vm.json")).get("uuid")
        shutil.rmtree(folder)
    # its kept TPM state is of no use any more, unless a machine has the same uuid again
    if isinstance(uid, str) and VM_UUID.fullmatch(uid) and uid not in {r["uuid"] for r in vm_records()}:
        shutil.rmtree(os.path.join("/var/lib/libvirt/swtpm", uid), ignore_errors=True)
        with contextlib.suppress(OSError):
            os.unlink(vm_kept_mark(uid))
    return {"note": "Den fjernede maskine er slettet for altid."}


# ------------------------------------------------------------ snapshots

def vm_snapshot_job(conf, what, vid, name="", raw=None):
    if not APP_ID.fullmatch(vid):
        raise Refused(VM_GONE)
    vm_ready()
    rec = vm_get(vid)
    if not vm_defined(rec):
        raise Refused("Start maskinen én gang først.")
    folder = vm_folder(conf, rec)
    have = vm_snapshot_names(rec)
    spec = {"snapshot": name, "label": ""}
    if what == "vm-snapshot":
        if len(have) >= VM_SNAPSHOTS:
            raise Refused("Maskinen har for mange øjebliksbilleder. Slet et gammelt først.")
        label = raw.get("label", "") if isinstance(raw, dict) else ""
        spec = {"snapshot": f"kw-{stamp()}-{secrets.token_hex(2)}", "label": plain_text(label, "Beskrivelsen", 80).strip()}
        live = not vm_is_off(vm_state(rec))
        if live and not vm_modern():
            raise Refused(VM_COLD_ONLY)
        vm_room_on_disk(conf, os.path.dirname(folder), (rec["memory_mb"] * 2 ** 20 if live else 0) + 2 ** 30)
    elif name not in have:
        raise Refused("Øjebliksbilledet findes ikke.")
    return queue_job(conf, "vm-" + vid, what, spec)


def vm_job_record(job, spec):
    rec = vm_get(job.data["app"][3:])
    name = spec.get("snapshot") if isinstance(spec, dict) else None
    if not isinstance(name, str) or not VM_SNAPSHOT.fullmatch(name) or not vm_defined(rec):
        raise Refused("Øjebliksbilledet findes ikke.")
    return rec, name


def work_vm_snapshot(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    job.step("Tager øjebliksbillede. Maskinen står stille imens")
    label = [f"--description={spec['label']}"] if spec.get("label") else []
    vm_virsh_ok("snapshot-create-as", vm_domain(rec["id"]), name, *label, timeout=1800,
                fallback="Øjebliksbilledet kunne ikke tages")


def work_vm_snapshot_delete(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    job.step("Sletter øjebliksbilledet")
    vm_virsh_ok("snapshot-delete", vm_domain(rec["id"]), name, timeout=1800, fallback="Øjebliksbilledet kunne ikke slettes")


def work_vm_revert(conf, job, spec):
    rec, name = vm_job_record(job, spec)
    saved = next((s for s in vm_snapshots(rec) if s["name"] == name), None)
    if not saved:
        raise Refused("Øjebliksbilledet findes ikke.")
    wakes = saved["state"] in ("running", "paused") and vm_is_off(vm_state(rec))
    with budget_hold(conf, rec["memory_mb"]) if wakes else contextlib.nullcontext():
        if wakes and rec["network"] == "nat":
            vm_net_ensure()
        job.step("Går tilbage til øjebliksbilledet")
        vm_virsh_ok("snapshot-revert", vm_domain(rec["id"]), name, timeout=1800, fallback="Det lykkedes ikke at gå tilbage")
    vm_sync(conf, rec)


def vm_sync(conf, rec):
    """A snapshot brings its own settings back: the record follows them."""
    code, out = vm_virsh("dumpxml", vm_domain(rec["id"]), "--inactive", timeout=20)
    if code:
        return
    try:
        tree = vm_parse(out)
        memory = tree.find("memory")
        unit = {"KiB": 1024, "MiB": 1, "GiB": 1 / 1024}[memory.get("unit", "KiB")]
        rec["memory_mb"] = int(int(memory.text) / unit) or rec["memory_mb"]
        rec["cpus"] = int(tree.findtext("vcpu")) or rec["cpus"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return
    if "image" not in VM_OS[rec["os"]]:
        disc = next((d for d in tree.iter("disk") if d.find("target") is not None and d.find("target").get("dev") == "sda"), None)
        if disc is not None and disc.find("source") is None:
            rec.update(iso="", iso_place="")
    vm_save(conf, rec)


def recover_vm_revert(conf, job):
    rec = vm_read(str(job.get("app", ""))[3:])
    if rec:
        vm_sync(conf, rec)
    raise Refused("Se, om maskinen er som ventet, og prøv ellers igen.")


# ------------------------------------------------------------ reading

def vm_addresses(rec):
    code, out = vm_virsh("domifaddr", vm_domain(rec["id"]), "--source", "lease" if rec["network"] == "nat" else "agent", timeout=6)
    return [] if code else [a for a in re.findall(r"ipv4\s+([0-9.]+)/", out) if not a.startswith("127.")]


def vm_view(conf, rec, states, notes):
    """One machine for the page."""
    jobs = vm_jobs(rec["id"])
    row = {k: rec.get(k) for k in ("id", "name", "os", "place", "cpus", "memory_mb", "disk_gb", "network", "autostart",
                                   "iso", "iso_place", "user", "created")}
    row.update(os_name=VM_OS[rec["os"]]["name"], addresses=[], used_bytes=None, note=None, warning=None,
               job={k: jobs[0].get(k) for k in ("id", "what", "step")} if jobs else None)
    try:
        folder = vm_folder(conf, rec)
        info = os.stat(os.path.join(folder, "disk.qcow2"))
        row["used_bytes"] = info.st_blocks * 512
    except Refused as exc:
        row["warning"] = str(exc)
    except OSError:
        row["warning"] = "Maskinens disk findes ikke."
    words = {"running": "running", "paused": "paused", "in shutdown": "stopping", "shut off": "off", "crashed": "off",
             "pmsuspended": "suspended", "idle": "running"}
    if states is None:
        row["state"] = "unknown"
    else:
        row["state"] = words.get(states.get(vm_domain(rec["id"]), "shut off"), "unknown")
    if row["state"] == "running":
        row["addresses"] = vm_addresses(rec)
    if row["state"] == "paused" and "I/O error" in vm_virsh("domstate", vm_domain(rec["id"]), "--reason", timeout=6)[1]:
        row["warning"] = row["warning"] or VM_STUCK
    if row["state"] == "off" and rec["id"] in notes["pending"]:
        row["note"] = "waiting"
    if rec["id"] in notes["failed"] and row["state"] == "off":
        row["warning"] = row["warning"] or clean(notes["failed"][rec["id"]], 300)
    return row


def vm_removed(conf):
    rows = []
    for place in conf["places"]:
        folder = os.path.join(vm_root(place), "removed")
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            rec = trusted_json(os.path.join(path, "vm.json")) if REMOVED.fullmatch(name) else {}
            if vm_valid(rec):
                rows.append({"place": place["id"], "folder": name, "id": rec["id"], "name": rec["name"],
                             "bytes": tree_size(path)})
    return rows


def vm_problem():
    try:
        vm_ready()
    except Refused as exc:
        return str(exc)
    return None


def vm_list(conf):
    settle_all(conf, modules_only=True)
    problem = vm_problem()
    states = None if vm_missing() else vm_states()
    if not problem and states is None:
        problem = VM_NO_LIBVIRT
    notes = vm_notes()
    jobs = [{**{k: j.get(k) for k in ("id", "what", "state", "step", "error", "warning", "started", "finished")},
             "machine": str(j.get("app", ""))[3:]} for j in all_jobs() if str(j.get("what", "")).startswith("vm-")][:10]
    return {"installed": not vm_missing(), "problem": problem, "machines": [vm_view(conf, r, states, notes) for r in vm_records()],
            "removed": vm_removed(conf), "jobs": jobs}


def vm_isos(conf):
    used = {(r["iso_place"], r["iso"]) for r in vm_records() if r["iso"]}
    rows = []
    for place in conf["places"]:
        folder = os.path.join(vm_root(place), "iso")
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            if VM_ISO_NAME.fullmatch(name) and os.path.isfile(path) and not os.path.islink(path):
                rows.append({"place": place["id"], "name": name, "bytes": os.path.getsize(path), "used": (place["id"], name) in used})
    return rows


def vm_options(conf):
    places = []
    for place in conf["places"]:
        path = place["path"] if os.path.isdir(place["path"]) else os.path.dirname(place["path"])
        root = vm_root(place)
        try:
            free = vm_free_bytes(conf, root if os.path.isdir(root) else path)
        except OSError:
            free = 0
        places.append({"id": place["id"], "name": place["name"], "free_gb": max(0, free // 10 ** 9),
                       "machines": vm_fs(root) not in VM_NO_OWNERS})
    try:
        lan = {"ok": True, "dev": vm_lan_dev(), "why": None}
    except Refused as exc:
        lan = {"ok": False, "dev": None, "why": str(exc)}
    return {"installed": not vm_missing(), "problem": vm_problem(), "windows11_ok": not vm_missing(True), "host": vm_host(),
            "places": places, "bad_places": conf["bad_places"], "isos": vm_isos(conf), "lan": lan,
            "systems": [{"id": key, "name": kind["name"], "iso": "image" not in kind, "windows": bool(kind.get("windows")),
                         **{k: kind[k] for k in ("min_cpus", "min_mem", "min_disk")}} for key, kind in VM_OS.items()],
            "keyboards": list(VM_KEYBOARDS),
            "lan_note": "Direkte på netværket får maskinen sin egen adresse fra routeren, men Kiosk og maskinen kan ikke se "
                        "hinanden. Bruger routeren Kiosk som navneserver, kan maskinen ikke slå navne op.",
            "nat_note": "Bag Kiosk kan maskinen nå netværket og internettet, men andre enheder kan ikke nå ind til den.",
            "windows_note": "Windows ser ikke disken med det samme. Vælg Indlæs driver, og find mappen viostor\\w11\\amd64 på "
                            "det ekstra drev. Netkortets driver ligger i NetKVM\\w11\\amd64."}


def vm_detail(conf, vid):
    rec = vm_get(vid)
    states = None if vm_missing() else vm_states()
    snapshots = []
    if states is not None and vm_domain(vid) in states:
        try:
            snapshots = vm_snapshots(rec)
        except Refused:
            pass
    return {"machine": vm_view(conf, rec, states, vm_notes()), "snapshots": snapshots}


# ------------------------------------------------------------ ISO files

def vm_iso_upload(conf, pid, size, name, source=None):
    """Reads exactly `size` bytes; the file only gets its name when all of them arrived."""
    if not size.isdigit() or not 40_000 <= int(size) <= VM_ISO_MAX:
        raise Refused("Filen er for lille eller for stor til en ISO-fil.")
    size = int(size)
    if not VM_ISO_NAME.fullmatch(name):
        raise Refused("Navnet skal ende på .iso og må kun bruge bogstaver, tal, mellemrum og . _ - ( ) +")
    source = source or sys.stdin.buffer
    folder = os.path.join(vm_tree(place_of(conf, pid)), "iso")
    final = os.path.join(folder, name)
    for old in os.listdir(folder):  # what a power cut left behind
        path = os.path.join(folder, old)
        if old.startswith(".upload-") and time.time() - os.lstat(path).st_mtime > 3600:
            os.unlink(path)
    if os.path.lexists(final):
        raise Refused("Der ligger allerede en ISO-fil med det navn.")
    vm_room_on_disk(conf, folder, size)
    spare = vm_spare(conf, folder)
    temp = os.path.join(folder, f".upload-{secrets.token_hex(8)}.part")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), 0o644)
            left, since = size, 0
            while left:
                chunk = source.read(min(VM_CHUNK, left))
                if not chunk:
                    raise Refused(VM_CUT)
                out.write(chunk)
                left -= len(chunk)
                since += len(chunk)
                if since >= 64 * VM_CHUNK:
                    since = 0
                    if free_gb(folder) < spare:
                        raise Refused(VM_FULL)
            out.flush()
            os.fsync(out.fileno())
        with open(temp, "rb") as fh:
            fh.seek(32769)
            if fh.read(5) not in (b"CD001", b"BEA01"):
                raise Refused("Filen er ikke et ISO-drev.")
        if os.path.lexists(final):
            raise Refused("Der ligger allerede en ISO-fil med det navn.")
        os.rename(temp, final)
        dfd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp)
    return {"note": "ISO-filen er lagt op.", "iso": {"place": pid, "name": name, "bytes": size}}


def vm_iso_delete(conf, raw):
    pid, name = (raw.get("place"), raw.get("name")) if isinstance(raw, dict) else (None, None)
    if not isinstance(name, str) or not VM_ISO_NAME.fullmatch(name):
        raise Refused("ISO-filen findes ikke.")
    pid = place_of(conf, pid if isinstance(pid, str) else "")["id"]
    path = os.path.join(vm_root(place_of(conf, pid)), "iso", name)
    users = [r["id"] for r in vm_records() if (r["iso_place"], r["iso"]) == (pid, name)]
    if users:
        raise Refused(f"ISO-filen sidder i en maskine. Skub den ud først: {', '.join(users)}")
    if not os.path.isfile(path) or os.path.islink(path):
        raise Refused("ISO-filen findes ikke.")
    os.unlink(path)
    return {"note": "ISO-filen er slettet."}


# ------------------------------------------------------------ screen

def vm_running(vid):
    vm_ready()
    rec = vm_get(vid)
    if vm_state(rec) not in ("running", "paused"):
        raise Refused("Maskinen kører ikke, så der er ingen skærm at vise.")
    return rec


def vm_socket_path(rec):
    out = vm_virsh_ok("dumpxml", vm_domain(rec["id"]), timeout=20, fallback="Skærmen kan ikke findes")
    tree = vm_parse(out)
    for node in tree.iter("graphics") if tree is not None else []:
        listen = node.find("listen")
        path = node.get("socket") or (listen.get("socket") if listen is not None else None)
        if node.get("type") == "vnc" and path:
            return path
    raise Refused("Skærmen kan ikke findes. Sluk maskinen, og start den igen.")


def vm_console(conf, vid, fd_in=0, fd_out=1):
    """Raw bytes between the web server and the machine's VNC socket, until either side ends."""
    path = vm_socket_path(vm_running(vid))
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        try:
            if not stat.S_ISSOCK(os.stat(path).st_mode):
                raise OSError(errno.ENOTSOCK, "not a socket")
            sock.connect(path)
        except OSError:
            raise Refused("Der kunne ikke forbindes til maskinens skærm.") from None
        sys.stdout.flush()

        def send(data):
            while data:
                data = data[os.write(fd_out, data):]

        send(b'{"ok": true}\n')
        try:
            while True:
                ready = select.select([fd_in, sock], [], [])[0]
                if fd_in in ready:
                    data = os.read(fd_in, 65536)
                    if not data:
                        break
                    sock.sendall(data)
                if sock in ready:
                    data = sock.recv(65536)
                    if not data:
                        break
                    send(data)
        except OSError:
            pass  # one end went away
    finally:
        sock.close()


def vm_png(ppm, width=400):
    """A small PNG from the PPM picture qemu makes. None when it is not one."""
    head = re.match(rb"P6\s+(?:#[^\n]*\n\s*)*(\d{1,5})\s+(\d{1,5})\s+255\s", ppm[:200])
    if not head:
        return None
    wide, high = int(head[1]), int(head[2])
    pixels = memoryview(ppm)[head.end():]
    if not wide or not high or len(pixels) < wide * high * 3:
        return None
    step = max(1, -(-wide // width))
    out_w, out_h = len(range(0, wide, step)), len(range(0, high, step))
    rows = bytearray()
    for y in range(0, high, step):
        line = bytes(pixels[y * wide * 3:(y + 1) * wide * 3])
        small = bytearray(out_w * 3)
        for colour in range(3):
            small[colour::3] = line[colour::3 * step]
        rows += b"\0" + small
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b"")


def vm_shot(conf, vid):
    rec = vm_running(vid)
    with tempfile.TemporaryDirectory(dir=state_dir("tmp")) as folder:
        path = os.path.join(folder, "screen")
        vm_virsh_ok("screenshot", vm_domain(rec["id"]), path, timeout=20, fallback="Skærmbilledet kunne ikke tages")
        try:
            with open(path, "rb") as fh:
                data = fh.read(64 * 1024 * 1024)
        except OSError:
            data = b""
    png = data if data.startswith(b"\x89PNG") else vm_png(data)
    if not png:
        raise Refused("Skærmbilledet kunne ikke tages.")
    out = sys.stdout.buffer
    out.write(json.dumps({"ok": True, "name": rec["id"] + ".png", "size": len(png), "type": "image/png"}).encode() + b"\n")
    out.write(png)
    out.flush()


# ------------------------------------------------------------ reserve and boot

def vm_reserve_active(conf):
    """True while the reserve runs, takes over or is about to. Unsure counts as yes."""
    try:
        if run_active(reserve_record()):
            return True
        rows = reserve_rows(conf)
        if rows and main_down(conf) is True:
            return True
        items = containers() or []
        return any(item_state(item, items)[1] for item in rows)
    except Exception:  # noqa: BLE001
        print(traceback.format_exc(), file=sys.stderr)
        return True


def vm_schedule(seconds):
    run(["systemd-run", "--quiet", "--collect", f"--unit=kiosk-warden-vm-start-{secrets.token_hex(4)}",
         f"--on-active={seconds}", HELPER, "vms", "autostart"], timeout=20)


def vm_autostart(conf):
    """Starts the machines that wait (after a boot or a takeover), once the reserve is not in use."""
    with Lock("_vm-autostart", 0) as lock:
        if not lock.got:
            return {"started": []}
        pending = vm_notes()["pending"]
        if not pending:
            return {"started": []}
        if vm_reserve_active(conf):
            vm_schedule(VM_RETRY_SECONDS)
            return {"started": [], "waiting": True}
        started, later, failed = [], [], {}
        for vid in pending:
            rec = vm_read(vid)
            if not rec or not rec["autostart"]:
                continue
            try:
                with vm_locked(conf, vid):
                    vm_start(conf, rec)
                started.append(vid)
            except Refused as exc:
                failed[vid] = str(exc)
                later.append(vid)
        tries = vm_notes()["tries"] + 1
        if tries >= VM_RETRIES:
            later = []

        def change(notes):
            notes["pending"] = [i for i in notes["pending"] if i not in pending or i in later]
            notes["tries"] = tries
            for vid in started:
                notes["failed"].pop(vid, None)
            notes["failed"].update(failed)

        vm_notes_change(change)
        if later:
            vm_schedule(VM_RETRY_SECONDS)
    return {"started": started}


def vm_boot(conf):
    if not vm_records():
        return
    ids = [r["id"] for r in vm_records() if r["autostart"]]
    vm_notes_change(lambda notes: notes.update(pending=ids, failed={}, tries=0))
    if ids:
        vm_schedule(30)  # not now: libvirt may still be starting, and the takeover hooks must not wait


def vm_drive_back(conf, mountpoint):
    """A drive came late or was put in again: the machines on it that start by themselves get their turn, as after a boot."""
    paths = {p["id"]: p["path"] for p in conf["places"] if p["id"] != "system"}
    ids = [r["id"] for r in vm_records() if r["autostart"] and (paths.get(r["place"], "") + "/").startswith(mountpoint + "/")]
    states = vm_states(timeout=8) if ids else {}
    ids = [i for i in ids if states is None or vm_is_off(states.get(vm_domain(i), "shut off"))]
    if ids:
        vm_notes_change(lambda notes: notes.update(pending=sorted({*notes["pending"], *ids}), tries=0))
        vm_schedule(5)


def vm_drive_gone(conf, mountpoint):
    """The drive was taken out: a machine that runs from it can save nothing any more, and holds on to the dead drive."""
    # as written down: a place on a dead drive may be left out of conf["places"]
    paths = {str(p.get("id")): str(p.get("path")) for p in conf["raw"].get("places") or [] if isinstance(p, dict)}
    ids = [r["id"] for r in vm_records() if (paths.get(r["place"], "") + "/").startswith(mountpoint + "/")]
    states = (vm_states(timeout=8) or {}) if ids else {}
    ids = [i for i in ids if not vm_is_off(states.get(vm_domain(i), "shut off"))]
    for vid in ids:
        vm_virsh("destroy", vm_domain(vid), timeout=20)
    if ids:
        vm_notes_change(lambda notes: notes["failed"].update(dict.fromkeys(ids, VM_PULLED)))


def vm_pids(ids):
    """{id: pid} of our machines' qemu processes, read from /proc for when libvirt does not answer."""
    found = {}
    names = {f"guest={vm_domain(i)}": i for i in ids}
    for entry in os.listdir(VM_PROC):
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(VM_PROC, entry, "cmdline"), "rb") as fh:
                args = fh.read(65536).decode("utf-8", "replace").split("\0")
        except OSError:
            continue
        if os.path.basename(args[0]).startswith("qemu"):
            for flag, value in zip(args, args[1:]):
                if flag == "-name" and value.split(",")[0] in names:
                    found[names[value.split(",")[0]]] = int(entry)
    return found


def vm_take_over(conf, row):
    """Runs before budget_make_room, which closes machines when the standby lacks room. Here the machines that start by
    themselves are remembered, so they come back after the standby is handed back, also when libvirt does not answer."""
    records = {r["id"]: r for r in vm_records()}
    if not records:
        return
    states = vm_states(timeout=8)
    if states is None:
        on = set(vm_pids(records))
    else:
        on = {i for i in records if not vm_is_off(states.get(vm_domain(i), "shut off"))}
    back = [i for i in sorted(on) if records[i]["autostart"]]
    if back:
        def change(notes):
            notes["pending"] = sorted({*notes["pending"], *back})
            notes["tries"] = 0

        vm_notes_change(change)
        vm_schedule(VM_RETRY_SECONDS)


# ------------------------------------------------------------ commands

def vm_command(conf, args):
    verb = args[1] if len(args) > 1 else ""
    rest = args[2:]
    one = len(rest) == 1
    if verb == "list" and not rest:
        return vm_list(conf)
    if verb == "options" and not rest:
        return vm_options(conf)
    if verb == "get" and one:
        return vm_detail(conf, rest[0])
    if verb == "create" and not rest:
        return vm_create(conf, read_stdin())
    if verb in ("start", "stop", "kill", "restart") and one:
        return vm_power(conf, verb, rest[0])
    if verb == "eject" and one:
        return vm_eject(conf, rest[0])
    if verb == "edit" and one:
        return vm_edit(conf, rest[0], read_stdin())
    if verb == "remove" and one:
        return vm_remove(conf, rest[0], read_stdin())
    if verb == "restore" and not rest:
        return vm_restore(conf, read_stdin())
    if verb == "purge" and not rest:
        return vm_purge(conf, read_stdin())
    if verb == "autostart":
        if not rest:
            return vm_autostart(conf)
        if len(rest) == 2:
            return vm_autostart_set(conf, *rest)
    if verb == "snapshot" and one:
        return vm_snapshot_job(conf, "vm-snapshot", rest[0], raw=read_stdin())
    if verb in ("revert", "snapshot-delete") and len(rest) == 2:
        return vm_snapshot_job(conf, "vm-" + verb, *rest)
    if verb == "iso-delete" and not rest:
        return vm_iso_delete(conf, read_stdin())
    if verb == "iso-upload" and len(rest) == 3:
        return vm_iso_upload(conf, *rest)
    if verb == "console" and one:
        return vm_console(conf, rest[0])
    if verb == "shot" and one:
        return vm_shot(conf, rest[0])
    raise Refused("Ukendt handling")


HANDLERS["vms"] = vm_command
WORK.update({"vm-create": work_vm_create, "vm-snapshot": work_vm_snapshot, "vm-snapshot-delete": work_vm_snapshot_delete,
             "vm-revert": work_vm_revert})
RECOVER["vm-create"] = recover_vm_create
RECOVER["vm-revert"] = recover_vm_revert
DRIVE_BACK.append(vm_drive_back)
DRIVE_GONE.append(vm_drive_gone)
BEFORE_TAKEOVER.insert(0, vm_take_over)  # before budget_make_room closes anything
AT_BOOT.append(vm_boot)
