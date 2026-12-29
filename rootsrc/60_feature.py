# Optional packages, installed only when asked: "feature list" and "feature install compose|shares|vms" (a job with apt).
# The shares services are left masked and disabled, so nothing is shared before the shares module has written its own safe
# setup: it unmasks and enables them itself. libvirt is started, but its default network (with its own DNS server) never is.
FEATURE_SETS = {
    "compose": {"name": "Apps (Docker Compose)", "packages": ("docker-compose-v2",), "optional": (), "masks": (), "space_gb": 0.5},
    "shares": {"name": "Netværksdeling (Samba)", "packages": ("samba", "wsdd"), "optional": ("samba-vfs-modules", "wsdd-server", "avahi-daemon"),
               "masks": ("smbd.service", "nmbd.service", "samba-ad-dc.service", "wsdd.service", "wsdd-server.service"),
               "space_gb": 0.5},
    "vms": {"name": "Virtuelle maskiner",
            "packages": ("qemu-system-x86", "qemu-utils", "libvirt-daemon-system", "libvirt-clients", "virtinst", "ovmf", "swtpm",
                         "swtpm-tools", "dnsmasq-base", "ipxe-qemu", "novnc", "genisoimage"), "optional": (),
            "masks": ("libvirtd.service", "libvirtd.socket", "libvirtd-ro.socket", "libvirtd-admin.socket",
                      "virtnetworkd.service", "virtnetworkd.socket"), "space_gb": 2.0},
}
# wsdd-server: where newer Ubuntus keep the service that makes the machine show up in Windows. avahi-daemon: the name
# <machine>.local for Macs; the desktop has it, a server install does not.
# Upgrading one of these would restart containers, DNS or the network while the house depends on them.
FEATURE_CRITICAL = ("docker.io", "docker-ce", "containerd", "containerd.io", "runc", "unbound", "network-manager", "systemd",
                    "netplan.io")
FEATURE_PACKAGE_ENV = {"DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l", "NEEDRESTART_SUSPEND": "1",
                       "APT_LISTCHANGES_FRONTEND": "none"}
FEATURE_APT = ("-o", "DPkg::Lock::Timeout=600", "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold")
FEATURE_NET_AUTOSTART = "/etc/libvirt/qemu/networks/autostart/default.xml"
FEATURE_SECONDS = 1800


def feature_installed(package):
    code, out = run(["dpkg-query", "-W", "-f=${db:Status-Status}", package], merge=False)
    return not code and out.strip() == "installed"


def feature_marker(fid):
    return os.path.join(STATE, f"feature-{fid}.masked")


def feature_ready(fid):
    """Installed and finished. A marker means an earlier install stopped halfway."""
    if os.path.lexists(feature_marker(fid)):
        return False
    if fid == "compose":
        return not docker("compose", "version", timeout=30, merge=False)[0]
    return all(feature_installed(p) for p in FEATURE_SETS[fid]["packages"])


def feature_list(conf):
    busy = next((j for j in (all_jobs() if os.path.isdir(os.path.join(STATE, "jobs")) else [])
                 if j.get("app") == "feature" and j.get("state") in ("queued", "running")), None)
    rows = [{"id": fid, "name": row["name"], "installed": feature_ready(fid), "partial": os.path.lexists(feature_marker(fid)),
             "packages": list(row["packages"]), "job": busy["id"] if busy and busy.get("feature") == fid else None}
            for fid, row in FEATURE_SETS.items()]
    return {"features": rows}


def feature_space(conf, fid):
    need = conf["min_free_gb"] + FEATURE_SETS[fid]["space_gb"]
    free = free_gb("/")
    if free < need:
        raise Refused(f"Der er ikke plads nok på systemdisken: {free:.1f} GB ledig, og der skal bruges {need:.1f} GB.")


def feature_exec(args, job, timeout=FEATURE_SECONDS, capture=False):
    """A package command with no questions and no service restarts. Its output goes to the job's log as it comes."""
    env = {**ENV, **FEATURE_PACKAGE_ENV}
    if not capture:
        job.log.flush()
    try:
        done = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture else job.log,
                              stderr=subprocess.STDOUT, timeout=timeout, check=False)
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""
    return done.returncode, done.stdout.decode("utf-8", "replace") if capture else ""


def feature_packages(row, job):
    """The required packages plus those of the optional ones this Ubuntu has."""
    found = [p for p in row["optional"] if not feature_exec(["apt-cache", "show", "--no-all-versions", p], job, 60, True)[0]]
    return [*row["packages"], *found]


def feature_simulate(packages, job):
    """What apt would do; refuses anything that removes, downgrades or restarts something the house needs."""
    code, out = feature_exec(["apt-get", "-s", *FEATURE_APT, "install", "--no-install-recommends", "--no-remove", "-y", "--",
                              *packages], job, 900, True)
    job.log.write(out[-20_000:])
    job.log.flush()
    for line in out.splitlines():
        word = line.split()
        if len(word) > 1 and word[0] in ("Remv", "Purg"):
            raise Refused(f"Installationen ville fjerne pakken {word[1]}. Intet er ændret.")
        found = re.match(r"Inst (\S+) \[([^\]]+)\] \((\S+)", line)
        if not found:
            continue
        name, old, new = found[1].split(":")[0], found[2], found[3]
        if not run(["dpkg", "--compare-versions", new, "lt", old])[0]:
            raise Refused(f"Installationen ville nedgradere pakken {name}. Intet er ændret.")
        if name in FEATURE_CRITICAL:
            raise Refused(f"Installationen ville også opdatere {name}, som huset bruger lige nu. "
                          "Kør systemopdateringerne først, og prøv igen.")
    if code:
        raise Refused("Pakkerne kan ikke installeres: " + last_line(out, "apt-get fejlede"))


def feature_mask(fid):
    """Before apt: masks the services that do not run yet, so a fresh package cannot start them. The marker is written first
    and remembers which ones, also across a power cut; it exists as long as the install is not finished."""
    if os.path.lexists(feature_marker(fid)):
        units = [u for u in read_text(feature_marker(fid)).split() if u in FEATURE_SETS[fid]["masks"]]
    else:
        units = []
        for unit in FEATURE_SETS[fid]["masks"]:
            show = unit_show(unit)
            if show.get("ActiveState") != "active" and show.get("UnitFileState") != "masked":
                units.append(unit)
        state_dir("tmp")
        atomic_write(feature_marker(fid), "".join(u + "\n" for u in units))
    if units:
        code, out = run(["systemctl", "mask", *units], timeout=60)
        if code:
            raise Refused("Tjenesterne kunne ikke holdes lukket under installationen: " + last_line(out, "systemctl fejlede"))


def feature_finish(fid):
    """After the packages are there: what may open, opens; the marker goes last."""
    units = read_text(feature_marker(fid)).split()
    units = [u for u in units if u in FEATURE_SETS[fid]["masks"]]
    if fid == "shares":
        for unit in units:
            run(["systemctl", "disable", "--now", unit], timeout=100)
    elif fid == "vms" and "libvirtd.service" in units:  # a libvirt somebody already runs is left as it is
        try:
            os.unlink(FEATURE_NET_AUTOSTART)  # before libvirt may start: its dnsmasq would take port 53 on an address
        except FileNotFoundError:
            pass
        if units:
            run(["systemctl", "unmask", *units], timeout=60)
        code, out = run(["systemctl", "enable", "--now", "libvirtd.service"], timeout=120)
        if code:
            raise Refused("libvirt kunne ikke startes: " + last_line(out, "systemctl fejlede"))
        run(["virsh", "-c", "qemu:///system", "net-destroy", "default"], timeout=30)
        run(["virsh", "-c", "qemu:///system", "net-autostart", "default", "--disable"], timeout=30)
    try:
        os.unlink(feature_marker(fid))
    except FileNotFoundError:
        pass


def feature_work_install(conf, job, spec):
    fid = job.data.get("feature")
    row = FEATURE_SETS.get(fid)
    if not row:
        raise Refused("Ukendt pakke")
    if feature_ready(fid):
        job.say("Allerede installeret")
        return
    feature_space(conf, fid)
    job.step("Holder de nye tjenester lukket")
    feature_mask(fid)
    code, out = feature_exec(["dpkg", "--audit"], job, 120, True)
    if out.strip():
        job.step("Færdiggør en afbrudt installation")
        code, _ = feature_exec(["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"], job)
        if code:
            raise Refused("En tidligere installation er ikke færdig, og den kunne ikke færdiggøres. Se jobbets log.")
    job.step("Henter pakkelisterne")
    if feature_exec(["apt-get", *FEATURE_APT, "update"], job, 900)[0]:
        job.say("Pakkelisterne kunne ikke hentes helt; fortsætter med dem, der er her")
    packages = feature_packages(row, job)
    if fid == "compose" and docker("version", "--format", "{{.Client.Version}}", merge=False)[0] == 127:
        packages.append("docker.io")
    job.step("Undersøger, hvad der skal installeres")
    feature_simulate(packages, job)
    job.step("Installerer pakkerne")
    code, _ = feature_exec(["apt-get", *FEATURE_APT, "install", "--no-install-recommends", "--no-remove", "-y", "--", *packages], job)
    if code:
        raise Refused("Installationen lykkedes ikke. Se jobbets log, og prøv igen.")
    missing = [p for p in row["packages"] if not feature_installed(p)]
    if missing:
        raise Refused(f"Pakken {missing[0]} blev ikke installeret. Se jobbets log.")
    job.step("Gør klar")
    feature_finish(fid)
    run_hooks(AFTER_FEATURE, conf, fid)  # the module sets its own things up; if that fails, the page still offers it


def feature_command(conf, args):
    if args == ["feature", "list"]:
        return feature_list(conf)
    if len(args) == 3 and args[1] == "install" and args[2] in FEATURE_SETS:
        if feature_ready(args[2]):
            raise Refused("Pakken er allerede installeret")
        feature_space(conf, args[2])
        private_dir(STATE)
        return queue_job(conf, "feature", "feature-install", feature=args[2])
    raise Refused("Ukendt handling")


HANDLERS["feature"] = feature_command
WORK["feature-install"] = feature_work_install
