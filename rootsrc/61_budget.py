# Memory: what the standby needs is never handed out. "budget" answers in MB; budget_check(conf, mb) is what a virtual
# machine passes before it starts; before a takeover our own virtual machines are shut down if the standby lacks room.
BUDGET_MEMINFO = "/proc/meminfo"
BUDGET_PROC = "/proc"
BUDGET_CGROUP = "/sys/fs/cgroup"
BUDGET_RESERVE_MB = 12288
BUDGET_MARGIN_MB = 512
BUDGET_STOP_SECONDS = 60
BUDGET_VM_PREFIX = "kw-"


def budget_meminfo():
    """(total, available) in MB, or None."""
    found = dict(re.findall(r"^(MemTotal|MemAvailable):\s+([0-9]+) kB", read_text(BUDGET_MEMINFO), re.M))
    if len(found) != 2:
        return None
    return int(found["MemTotal"]) // 1024, int(found["MemAvailable"]) // 1024


def budget_container_mb(cid):
    """What a running container really holds (without file cache it can give back), from its cgroup."""
    for folder in (f"system.slice/docker-{cid}.scope", f"docker/{cid}"):
        base = os.path.join(BUDGET_CGROUP, folder)
        current = read_text(os.path.join(base, "memory.current")).strip()
        if current.isdigit():
            found = re.search(r"^inactive_file ([0-9]+)$", read_text(os.path.join(base, "memory.stat")), re.M)
            return max(0, int(current) - (int(found[1]) if found else 0)) // (1024 * 1024)
    return 0


def budget_virsh(*args, timeout=10):
    return run(["virsh", "-c", "qemu:///system", *args], timeout=timeout, merge=False)


def budget_vm_rss():
    """{name: resident MB} of the qemu processes of our own machines."""
    out = {}
    try:
        names = os.listdir(BUDGET_PROC)
    except OSError:
        return out
    for pid in names:
        if not pid.isdigit():
            continue
        cmdline = read_text(os.path.join(BUDGET_PROC, pid, "cmdline"))
        found = re.search(r"(?:^|\0)guest=(kw-[A-Za-z0-9_.-]{1,60})[,\0]", cmdline)
        if found:
            rss = re.search(r"^VmRSS:\s+([0-9]+) kB", read_text(os.path.join(BUDGET_PROC, pid, "status")), re.M)
            out[found[1]] = out.get(found[1], 0) + (int(rss[1]) // 1024 if rss else 0)
    return out


def budget_vms():
    """Our running (or paused) virtual machines: [{name, mb (allocated), rss}]."""
    code, out = budget_virsh("list", "--name")
    if code:
        return []
    rss, rows = budget_vm_rss(), []
    for name in out.split():
        if not name.startswith(BUDGET_VM_PREFIX) or not re.fullmatch(r"[A-Za-z0-9_.-]{4,63}", name):
            continue
        _, info = budget_virsh("dominfo", name)
        found = re.search(r"^Max memory:\s+([0-9]+) KiB", info, re.M)
        used = rss.get(name, 0)
        rows.append({"name": name, "mb": int(found[1]) // 1024 if found else used, "rss": used})
    return rows


def budget_reserve(conf, items):
    """(MB set aside for the standby, MB it holds right now, ids of the standby's apps)."""
    try:
        rows = reserve_rows(conf)
    except Exception:  # a broken standby list must not take the budget down
        print(traceback.format_exc(), file=sys.stderr)
        rows = []
    wanted = conf["raw"].get("reserve_memory_mb")
    if not (isinstance(wanted, int) and not isinstance(wanted, bool) and 0 <= wanted < 10_000_000):
        wanted = BUDGET_RESERVE_MB if rows or conf["broken"] else 0
    apps = {row["id"] for row in rows if row["kind"] == "app"}
    used = 0
    for row in rows:
        if row.get("unknown"):
            continue
        if row["kind"] == "service":
            _, out = run(["systemctl", "show", row["id"], "--property=MemoryCurrent"], timeout=10)
            found = re.search(r"^MemoryCurrent=([0-9]{1,15})$", out, re.M)
            used += int(found[1]) // (1024 * 1024) if found else 0
    used += sum(budget_container_mb(c["id"]) for c in items if c["running"] and c["name"] in apps)
    return wanted, used, apps


def budget(conf):
    """{total_mb, system_mb, apps_mb, vms_mb, reserve_mb, free_mb}. The standby's share counts whether it runs or not."""
    memory = budget_meminfo()
    if not memory:
        raise Refused("Hukommelsen kan ikke aflæses")
    total, available = memory
    try:
        items = containers() or []
    except Refused:
        items = []
    reserve, held, reserve_apps = budget_reserve(conf, items)
    apps = sum(budget_container_mb(c["id"]) for c in items if c["running"] and c["name"] not in reserve_apps)
    vms = budget_vms()
    used = total - available
    system = max(0, used - apps - held - sum(v["rss"] for v in vms))
    allocated = sum(v["mb"] for v in vms)
    # A standby bigger than its share keeps what it holds; the free figure must not promise that memory to others.
    free = max(0, total - system - apps - allocated - max(reserve, held))
    return {"total_mb": total, "system_mb": system, "apps_mb": apps, "vms_mb": allocated, "reserve_mb": reserve, "free_mb": free}


def budget_check(conf, mb):
    """Refuses to hand out memory the standby needs."""
    whole_number(mb, 1, 10_000_000, "Hukommelsen (MB)")
    row = budget(conf)
    if mb > row["free_mb"]:
        kept = f" Reservens plads ({row['reserve_mb']} MB) bliver ikke brugt." if row["reserve_mb"] else ""
        raise Refused(f"Der er ikke hukommelse nok: der skal bruges {mb} MB, men kun {row['free_mb']} MB er fri.{kept} "
                      "Luk en anden maskine eller app, eller vælg mindre hukommelse.")
    return row


@contextlib.contextmanager
def budget_hold(conf, mb):
    """budget_check, and no other start is checked until the block ends (two machines cannot take the same room)."""
    with Lock("_budget", 60) as lock:
        if not lock.got:
            raise Refused(BUSY)
        yield budget_check(conf, mb)


def budget_make_room(conf, run_):
    """Before a takeover: when the standby lacks room, our own machines are shut down, politely first. Never anything else."""
    until = time.monotonic() + BUDGET_STOP_SECONDS
    try:
        items = containers() or []
    except Refused:
        items = []
    reserve, held, _ = budget_reserve(conf, items)
    if reserve <= 0:
        return
    vms = budget_vms()
    if not vms:
        return
    memory = budget_meminfo()
    need = reserve - held + BUDGET_MARGIN_MB
    if memory and memory[1] >= need:
        return
    chosen, gain = [], memory[1] if memory else None
    for vm in sorted(vms, key=lambda v: (-(v["rss"] or v["mb"]), v["name"])):
        chosen.append(vm["name"])
        if gain is not None:  # unknown memory: the standby goes first, so all of them
            gain += vm["rss"] or vm["mb"]
            if gain >= need:
                break
    print(f"kiosk-warden: shutting down {', '.join(chosen)} to make room for the standby", file=sys.stderr)
    for name in chosen:
        budget_virsh("shutdown", name, timeout=5)
    left = list(chosen)
    while left and time.monotonic() < until:
        code, out = budget_virsh("list", "--name", timeout=5)
        if not code:
            left = [name for name in left if name in out.split()]
        if left:
            time.sleep(POLL)
    for name in left:
        budget_virsh("destroy", name, timeout=8)


def budget_command(conf, args):
    if args != ["budget"]:
        raise Refused("Ukendt handling")
    return budget(conf)


HANDLERS["budget"] = budget_command
BEFORE_TAKEOVER.append(budget_make_room)
