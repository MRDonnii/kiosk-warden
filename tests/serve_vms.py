#!/usr/bin/env python3
"""Kiosk Warden with made-up virtual machines, for screenshots of the page "Maskiner" (login admin / test1234).

  proeverum start <name> --in <repo> --memory 3000 --om "..." --env NOVNC_DIR=<folder with noVNC> -- 'python3 -B tests/serve_vms.py serve'

NOVNC_DIR is the usr/share/novnc of the unpacked Debian or Ubuntu package novnc. The screens are a small VNC server of
this file's own, spoken over the same pipe the real helper relays, so the real noVNC draws them in the browser.

The scene is changed from the page's own console, so one server shows every state:
  KW.post('/api/server/action', {do: 'demo', verb: 'scene', name: 'empty'})
Scenes: normal empty nofeature installing installfail old silent novirt standby little jobs failed drive mute.
Other verbs: off (name: a machine is turned off from outside), cut (name: its screen line breaks), keys (what the screens were sent).
Only example data; nothing here is a real machine.
"""
import json
import os
import select
import struct
import sys
import time

import fake_machine
import root_build

HERE = os.path.dirname(os.path.abspath(__file__))
GB = 10**9
STEP_SECONDS = 2.5
HELPER = fake_machine.helper
INSTALL = ["Holder de nye tjenester lukket", "Henter pakkelisterne", "Undersøger, hvad der skal installeres", "Installerer pakkerne", "Gør klar"]
CREATE = ["Henter Ubuntu Server 26.04: 40 %", "Laver disken", "Skriver opstartsindstillinger", "Sætter maskinen op", "Starter maskinen"]
TOTAL_MB, SYSTEM_MB, APPS_MB, RESERVE_MB = 31744, 4506, 3174, 12288

# ------------------------------------------------------------ pictures of screens

# A 5x7 font, five columns per letter from ASCII 32.
FONT = bytes.fromhex(
    "0000000000 00005f0000 0007000700 147f147f14 242a7f2a12 2313086462 3649552250 0005030000 001c224100 0041221c00"
    "14083e0814 08083e0808 0050300000 0808080808 0060600000 2010080402 3e5149453e 00427f4000 4261514946 2141454b31"
    "1814127f10 2745454539 3c4a494930 0171090503 3649494936 064949291e 0036360000 0056360000 0814224100 1414141414"
    "0041221408 0201510906 324979413e 7e1111117e 7f49494936 3e41414122 7f4141221c 7f49494941 7f09090901 3e4149497a"
    "7f0808087f 00417f4100 2040413f01 7f08142241 7f40404040 7f020c027f 7f0408107f 3e4141413e 7f09090906 3e4151215e"
    "7f09192946 4649494931 01017f0101 3f4040403f 1f2040201f 3f4038403f 6314081463 0708700807 6151494543 007f414100"
    "0204081020 0041417f00 0402010204 4040404040 0001020400 2054545478 7f48444438 3844444420 384444487f 3854545418"
    "087e090102 0c5252523e 7f08040478 00447d4000 2040443d00 7f10284400 00417f4000 7c04180478 7c08040478 3844444438"
    "7c14141408 081414187c 7c08040408 4854545420 043f444020 3c4040207c 1c2040201c 3c4030403c 4428102844 0c5050503c"
    "4464544c44 0008364100 00007f0000 0041360800 1008081008")


class Picture:
    def __init__(self, wide, high, colour):
        self.wide, self.high = wide, high
        self.data = bytearray(bytes(colour) * (wide * high))

    def box(self, x, y, wide, high, colour):
        line = bytes(colour) * max(0, min(wide, self.wide - x))
        for row in range(y, min(y + high, self.high)):
            start = (row * self.wide + x) * 3
            self.data[start:start + len(line)] = line

    def text(self, x, y, words, colour, size=2):
        for char in words:
            index = ord(char) - 32
            if 0 <= index < 95:
                for column, bits in enumerate(FONT[index * 5:index * 5 + 5]):
                    for row in range(7):
                        if bits >> row & 1:
                            self.box(x + column * size, y + row * size, size, size, colour)
            x += 6 * size


def screen(vid, system, typed=""):
    if system.startswith("windows"):
        pic = Picture(1024, 640, (10, 90, 170))
        for dx, dy in ((0, 0), (58, 0), (0, 58), (58, 58)):
            pic.box(455 + dx, 200 + dy, 52, 52, (240, 248, 255))
        pic.text(424, 380, "Windows 11", (255, 255, 255), 3)
        pic.text(380, 430, typed or "Tryk Ctrl+Alt+Del", (220, 235, 255), 2)
        return pic
    pic = Picture(1024, 640, (44, 10, 34))
    name = "Ubuntu 26.04 LTS" if system.startswith("ubuntu") else "Debian GNU/Linux 13"
    lines = [f"{name} {vid} tty1", "", f"{vid} login: john", "Password:", "", "Last login: Tue Dec 29 21:14 on tty1",
             f"john@{vid}:~$ uptime", " 21:41:07 up 3 days,  2:11,  1 user,  load average: 0.08", f"john@{vid}:~$ {typed}"]
    for n, line in enumerate(lines):
        pic.text(24, 24 + n * 30, line, (226, 220, 224), 2)
    last = f"john@{vid}:~$ {typed}".split("\n")[-1]
    pic.box(24 + len(last) * 12, 24 + (len(lines) - 1 + typed.count("\n")) * 30, 12, 16, (226, 220, 224))
    return pic


# ------------------------------------------------------------ a small VNC server on the helper's pipe

def console(vid, system):
    out, buf = sys.stdout.buffer, bytearray()
    log = os.path.join(os.environ["HOME"], f"keys-{vid}.txt")
    cut = os.path.join(os.environ["HOME"], f"cut-{vid}")

    def send(data):
        out.write(data)
        out.flush()

    def need(size):
        while len(buf) < size:
            while not select.select([0], [], [], 0.3)[0]:
                if os.path.exists(cut):  # the line is cut on purpose
                    os.unlink(cut)
                    raise EOFError
            data = os.read(0, 65536)
            if not data:
                raise EOFError
            buf.extend(data)

    def take(size):
        need(size)
        data = bytes(buf[:size])
        del buf[:size]
        return data

    send(b'{"ok": true}\n')
    send(b"RFB 003.008\n")
    take(12)
    send(b"\x01\x01")
    take(1)
    send(struct.pack(">I", 0))
    take(1)
    typed, shifted, extended = "", False, False
    first = screen(vid, system)
    name = vid.encode()
    send(struct.pack(">HHBBBBHHHBBB3x", first.wide, first.high, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0) + struct.pack(">I", len(name)) + name)

    def update():
        pic = screen(vid, system, typed)
        rows = bytearray(pic.wide * pic.high * 4)
        for colour in range(3):  # noVNC asks for red first
            rows[colour::4] = pic.data[colour::3]
        rects = [struct.pack(">HHHHi", 0, 0, pic.wide, pic.high, 0) + bytes(rows)]
        if not extended:
            rects.append(struct.pack(">HHHHi", 0, 0, 0, 0, -258))  # QEMU's own key events, as a real machine has
        send(struct.pack(">BxH", 0, len(rects)) + b"".join(rects))

    def key(sym, code, down):
        nonlocal typed, shifted
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"{sym:x} {code} {int(down)}\n")
        if sym in (0xffe1, 0xffe2):
            shifted = down
        if not down:
            return False
        if sym == 0xff0d:
            typed += "\n"
        elif sym == 0xff08:
            typed = typed[:-1]
        elif sym < 0x100:
            typed += chr(sym)
        else:
            return False
        return True

    changed = False
    while True:
        kind = take(1)[0]
        if kind == 0:
            take(19)
        elif kind == 2:
            count = struct.unpack(">xH", take(3))[0]
            take(count * 4)
        elif kind == 3:
            incremental = take(9)[0]
            if not incremental or changed:
                update()
                extended, changed = True, False
        elif kind == 4:
            down, sym = struct.unpack(">BxxI", take(7))
            changed = key(sym, 0, bool(down)) or changed
        elif kind == 5:
            take(5)
        elif kind == 6:
            take(struct.unpack(">3xi", take(7))[0].__abs__())
        elif kind == 255:
            take(1)
            down, sym, code = struct.unpack(">HII", take(10))
            changed = key(sym, code, bool(down)) or changed
        elif kind == 248:
            flags_size = take(8)
            take(flags_size[-1])
        elif kind == 150:
            take(9)
        else:
            raise EOFError
        if changed and not buf and not select.select([0], [], [], 0.15)[0]:
            update()
            changed = False


# ------------------------------------------------------------ the machines

def machine(vid, name, system, state="off", **kw):
    names = {"ubuntu-26.04": "Ubuntu Server 26.04", "debian-13": "Debian 13", "windows11": "Windows 11", "windows": "Windows 10 eller Server",
             "iso": "Andet system fra ISO"}
    return {"id": vid, "name": name, "os": system, "os_name": names[system], "place": "data", "cpus": 2, "memory_mb": 4096, "disk_gb": 40,
            "network": "nat", "autostart": False, "iso": "", "iso_place": "", "user": "john", "created": "2026-12-29T21:00:00+0100",
            "addresses": ["192.168.193.20"] if state == "running" else [], "used_bytes": 9 * GB, "note": None, "warning": None, "job": None,
            "state": state, **kw}


def job(demo, what, vid, state="queued", step="Venter", **kw):
    row = {"id": f"20261229-21{len(demo['jobs']):04d}-abc123", "what": what, "state": state, "step": step, "error": None, "warning": None,
           "started": time.strftime("%Y-%m-%dT%H:%M:%S+0100"), "finished": None, "machine": vid, "t": time.time(), **kw}
    demo["jobs"].insert(0, row)
    return row


def scene_state(scene):
    demo = {"scene": scene, "installed": scene not in ("nofeature", "installing", "installfail"), "jobs": [], "removed": [], "snapshots": {},
            "machines": [machine("linux-lab", "Linux til forsøg", "ubuntu-26.04", "running", autostart=True),
                         machine("win11", "Windows 11", "windows11", cpus=4, memory_mb=8192, disk_gb=80, iso="Win11_24H2_Danish_x64.iso", iso_place="data")],
            "isos": [{"place": "data", "name": "Win11_24H2_Danish_x64.iso", "bytes": 6_400_000_000, "used": True},
                     {"place": "data", "name": "linuxmint-22-cinnamon.iso", "bytes": 2_900_000_000, "used": False}]}
    demo["snapshots"]["linux-lab"] = [
        {"name": "kw-20261220-101500-1a2b", "label": "frisk installation", "state": "off", "created": 1797758100},
        {"name": "kw-20261229-193000-3c4d", "label": "før opdatering", "state": "running", "created": 1798569000}]
    if scene == "empty":
        demo.update(machines=[], isos=[])
    if scene == "normal":
        demo["removed"] = [{"place": "data", "folder": "gammel-20261201-101500", "id": "gammel", "name": "Gammel testmaskine", "bytes": 12 * GB}]
    if not demo["installed"]:
        demo["machines"] = []
    if scene == "installfail":
        job(demo, "feature-install", "", "failed", "Installerer pakkerne", app="feature",
            error="Pakkerne kan ikke installeres: E: Unable to fetch some archives")
    if scene == "installing":
        job(demo, "feature-install", "", "queued", app="feature")
    if scene == "standby":
        demo["machines"] = [machine("linux-lab", "Linux til forsøg", "ubuntu-26.04", autostart=True, note="waiting"), demo["machines"][1],
                            machine("medie", "Medieserver", "debian-13", "running", memory_mb=2048)]
    if scene == "little":
        demo["machines"].append(machine("medie", "Medieserver", "debian-13", "running", memory_mb=10240))
    if scene == "jobs":
        job(demo, "vm-create", "ny-ubuntu", "running", CREATE[0], frozen=True)
        job(demo, "vm-snapshot", "linux-lab", "running", "Tager øjebliksbillede. Maskinen står stille imens", frozen=True)
    if scene == "failed":
        job(demo, "vm-create", "forsoeg", "failed", "Henter drivere til Windows",
            error="Filen kunne ikke hentes: Name or service not known")
        job(demo, "vm-revert", "linux-lab", "failed", "Går tilbage til øjebliksbilledet",
            error="Det lykkedes ikke at gå tilbage: internal error: unable to execute QEMU command")
    if scene == "drive":
        demo["machines"][1].update(place="usb", warning="Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen.", used_bytes=None)
        demo["machines"].append(machine("medie", "Medieserver med et meget langt navn til test", "debian-13", "paused", memory_mb=1024))
    if scene == "mute":
        for row in demo["machines"]:
            row.update(state="unknown", addresses=[])
    return demo


def tick(demo):
    now = time.time()
    for row in demo["jobs"]:
        if row["state"] not in ("queued", "running") or row.get("frozen"):
            continue
        steps = {"feature-install": INSTALL, "vm-create": CREATE}.get(row["what"], ["Går tilbage til øjebliksbilledet" if row["what"] == "vm-revert"
                                                                                 else "Tager øjebliksbillede. Maskinen står stille imens"])
        at = int((now - row["t"]) / STEP_SECONDS)
        if at < 1:
            continue
        if at <= len(steps):
            row.update(state="running", step=steps[at - 1])
            continue
        row.update(state="ok", step="Færdig", finished=time.strftime("%Y-%m-%dT%H:%M:%S+0100"))
        if row["what"] == "feature-install":
            demo["installed"] = True
        if row["what"] == "vm-create":
            spec = row["spec"]
            demo["machines"].append(machine(spec["id"], spec["name"], spec["os"], "running" if spec.get("start") else "off",
                                            **{k: spec[k] for k in ("cpus", "memory_mb", "disk_gb", "network", "place", "autostart")}))
        if row["what"] == "vm-snapshot":
            demo["snapshots"].setdefault(row["machine"], []).append(
                {"name": f"kw-20261229-214500-{len(demo['jobs']):04x}", "label": row["label"], "state": "running", "created": int(now)})
        if row["what"] == "vm-snapshot-delete":
            demo["snapshots"][row["machine"]] = [s for s in demo["snapshots"][row["machine"]] if s["name"] != row["snapshot"]]
    for vid, since in list(demo.get("asked", {}).items()):
        if now - since > 6:
            for row in demo["machines"]:
                if row["id"] == vid:
                    row.update(state="off", addresses=[])
            del demo["asked"][vid]


def budget(demo):
    vms = sum(m["memory_mb"] for m in demo["machines"] if m["state"] not in ("off", "unknown"))
    reserve = RESERVE_MB
    system = SYSTEM_MB + (3000 if demo["scene"] == "standby" else 0)
    apps = APPS_MB
    return {"ok": True, "total_mb": TOTAL_MB, "system_mb": system, "apps_mb": apps, "vms_mb": vms, "reserve_mb": reserve,
            "free_mb": max(0, TOTAL_MB - system - apps - vms - reserve)}


def options(demo):
    system = lambda sid, name, iso, win, cpu, mem, disk: {"id": sid, "name": name, "iso": iso, "windows": win, "min_cpus": cpu, "min_mem": mem, "min_disk": disk}
    bad = [{"id": "usb", "name": "USB-disken", "path": "/srv/drev/usb", "error": "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen."}] \
        if demo["scene"] == "drive" else []
    return {"ok": True, "installed": demo["installed"], "problem": PROBLEM if demo["scene"] == "novirt" else None, "windows11_ok": True,
            "host": {"cpus": 8, "memory_mb": TOTAL_MB, "max_memory_mb": TOTAL_MB - 2048},
            "places": [{"id": "system", "name": "Systemdisken", "free_gb": 67, "machines": True}, {"id": "data", "name": "Data", "free_gb": 773, "machines": True}],
            "bad_places": bad, "isos": demo["isos"], "lan": {"ok": True, "dev": "eth0", "why": None},
            "systems": [system("ubuntu-26.04", "Ubuntu Server 26.04", False, False, 1, 1024, 10), system("debian-13", "Debian 13", False, False, 1, 512, 10),
                        system("windows11", "Windows 11", True, True, 2, 4096, 64), system("windows", "Windows 10 eller Server", True, True, 1, 2048, 32),
                        system("iso", "Andet system fra ISO", True, False, 1, 512, 5)],
            "keyboards": ["dk", "us", "gb", "de", "se", "no", "fr", "es"],
            "lan_note": "Direkte på netværket får maskinen sin egen adresse fra routeren, men Kiosk og maskinen kan ikke se "
                        "hinanden. Bruger routeren Kiosk som navneserver, kan maskinen ikke slå navne op.",
            "nat_note": "Bag Kiosk kan maskinen nå netværket og internettet, men andre enheder kan ikke nå ind til den.",
            "windows_note": "Windows ser ikke disken med det samme. Vælg Indlæs driver, og find mappen viostor\\w11\\amd64 på "
                            "det ekstra drev. Netkortets driver ligger i NetKVM\\w11\\amd64."}


PROBLEM = "Processorens virtualisering er slået fra. Slå VT-x eller AMD-V til i maskinens BIOS."


def public(demo):
    return [{k: v for k, v in row.items() if k not in ("t", "spec", "app", "frozen", "label", "snapshot")} for row in demo["jobs"]
            if row["what"].startswith("vm-")][:10]


def vms(demo, args, spec):
    verb, rest = args[0], args[1:]
    if verb == "list":
        rows = [dict(m) for m in demo["machines"]]
        for row in rows:
            live = next((j for j in demo["jobs"] if j["machine"] == row["id"] and j["state"] in ("queued", "running")), None)
            row["job"] = live and {"id": live["id"], "what": live["what"], "step": live["step"]}
        return {"ok": True, "installed": demo["installed"], "problem": PROBLEM if demo["scene"] == "novirt" else None, "machines": rows,
                "removed": demo["removed"], "jobs": public(demo)}
    if verb == "options":
        return options(demo)
    found = next((m for m in demo["machines"] if rest and m["id"] == rest[0]), None)
    if verb == "get":
        return {"ok": True, "machine": found, "snapshots": demo["snapshots"].get(rest[0], [])}
    if verb == "create":
        job(demo, "vm-create", spec["id"], spec=spec)
        return {"ok": True, "job": demo["jobs"][0]["id"]}
    if verb in ("start", "restart"):
        if verb == "start" and found["memory_mb"] > budget(demo)["free_mb"]:
            return {"ok": False, "error": "Der er ikke hukommelse nok."}
        found.update(state="running", addresses=["192.168.193.21"], note=None)
        return {"ok": True, "note": "Maskinen starter." if verb == "start" else "Maskinen er bedt om at genstarte."}
    if verb == "stop":
        demo.setdefault("asked", {})[rest[0]] = time.time()
        return {"ok": True, "note": "Maskinen er bedt om at lukke ned. Svarer den ikke, så sluk den hårdt."}
    if verb == "kill":
        found.update(state="off", addresses=[])
        return {"ok": True, "note": "Maskinen er slukket."}
    if verb == "eject":
        found.update(iso="", iso_place="")
        return {"ok": True, "note": "ISO'en er skubbet ud."}
    if verb == "autostart":
        found["autostart"] = rest[1] == "on"
        return {"ok": True, "note": "Gemt."}
    if verb == "edit":
        found.update(spec)
        return {"ok": True, "note": "Gemt. Ændringen gælder, næste gang maskinen starter."}
    if verb == "remove":
        demo["machines"].remove(found)
        if spec.get("delete_disk"):
            return {"ok": True, "note": "Maskinen og dens disk er slettet."}
        demo["removed"].append({"place": found["place"], "folder": f"{found['id']}-20261229-214000", "id": found["id"], "name": found["name"], "bytes": 9 * GB,
                                "os": found["os"]})
        return {"ok": True, "note": "Maskinen er fjernet. Disken er gemt og kan hentes tilbage."}
    if verb in ("restore", "purge"):
        row = next(r for r in demo["removed"] if r["folder"] == spec["folder"])
        demo["removed"].remove(row)
        if verb == "restore":
            demo["machines"].append(machine(row["id"], row["name"], row.get("os", "debian-13")))
        return {"ok": True, "note": "Maskinen er hentet tilbage." if verb == "restore" else "Den fjernede maskine er slettet for altid."}
    if verb == "snapshot":
        return {"ok": True, "job": job(demo, "vm-snapshot", rest[0], label=spec["label"])["id"]}
    if verb in ("revert", "snapshot-delete"):
        return {"ok": True, "job": job(demo, "vm-" + verb, rest[0], snapshot=rest[1])["id"]}
    if verb == "iso-delete":
        demo["isos"] = [i for i in demo["isos"] if (i["place"], i["name"]) != (spec["place"], spec["name"])]
        return {"ok": True, "note": "ISO-filen er slettet."}
    return {"ok": False, "error": "Ukendt handling"}


def helper(args, state):
    """The helper's answers for this page; everything else is fake_machine's."""
    if args[:2] == ["demo", "scene"]:
        state["vms_demo"] = scene_state(args[2])
        state["reserve"] = state["list"]["reserve"] = None
        state["reserve"] = fake_machine.demo_reserve("koerer" if args[2] == "standby" else "klar", time.time())
        state["list"]["jobs"] = []
        state["list"]["version"] = 8 if args[2] == "old" else 10
        fake_machine.save(state)
        return {"ok": True}
    demo = state.get("vms_demo")
    if demo is None:
        demo = state["vms_demo"] = scene_state("normal")
        state["reserve"] = fake_machine.demo_reserve("klar", time.time())
    if args[:2] == ["demo", "off"]:
        for row in demo["machines"]:
            if row["id"] == args[2]:
                row.update(state="off", addresses=[])
        fake_machine.save(state)
        return {"ok": True}
    scene = demo["scene"]
    tick(demo)
    state["list"]["jobs"] = [{"id": j["id"], "app": "feature" if j["what"] == "feature-install" else "vm-" + j["machine"],
                              **{k: j.get(k) for k in ("what", "state", "step", "started", "finished", "error")}} for j in demo["jobs"]]
    mine = args[:1] in (["vms"], ["budget"], ["feature"])
    reply = None
    if mine and scene == "old":
        reply = {"ok": False, "error": "Ukendt handling"}
    elif scene == "old" and args[:1] == ["update"]:
        reply = {"ok": False, "error": "Ukendt handling"}
    elif args[:1] == ["vms"] and scene == "silent":
        reply = {"ok": False, "error": "Maskinen svarede ikke i tide. Prøv igen om lidt."}
    elif args == ["budget"]:
        reply = budget(demo)
    elif args == ["feature", "list"]:
        busy = next((j for j in demo["jobs"] if j["what"] == "feature-install" and j["state"] in ("queued", "running")), None)
        reply = {"ok": True, "features": [{"id": "vms", "name": "Virtuelle maskiner", "installed": demo["installed"], "partial": demo["scene"] == "installfail",
                                           "packages": [], "job": busy and busy["id"]}]}
    elif args == ["feature", "install", "vms"]:
        reply = {"ok": True, "job": job(demo, "feature-install", "")["id"]}
    elif args[:1] == ["vms"]:
        reply = vms(demo, args[1:], STDIN or {})
    fake_machine.save(state)
    return HELPER(args, state) if reply is None else reply


STDIN = None


def streams(args):
    """The three streaming commands: screen, small picture and ISO upload. They never take fake_machine's lock."""
    state = fake_machine.load()
    demo = state.get("vms_demo") or scene_state("normal")
    row = next((m for m in demo["machines"] if len(args) > 2 and m["id"] == args[2]), None)
    out = sys.stdout.buffer
    if args[1] in ("console", "shot"):
        if not row or row["state"] in ("off", "unknown"):
            out.write(json.dumps({"ok": False, "error": "Maskinen kører ikke, så der er ingen skærm at vise."}).encode() + b"\n")
            return 0
        if args[1] == "console":
            try:
                console(row["id"], row["os"])
            except (EOFError, OSError):
                pass
            return 0
        pic = screen(row["id"], row["os"])
        png = root_build.load(only=["67_vms.py"]).vm_png(b"P6\n%d %d\n255\n" % (pic.wide, pic.high) + bytes(pic.data), 1024)
        out.write(json.dumps({"ok": True, "name": "s.png", "size": len(png), "type": "image/png"}).encode() + b"\n" + png)
        return 0
    size, name, left = int(args[3]), args[4], int(args[3])
    while left:
        data = sys.stdin.buffer.read(min(left, 1 << 20))
        if not data:
            out.write(json.dumps({"ok": False, "error": "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."}).encode() + b"\n")
            return 0
        left -= len(data)
        time.sleep(0.1)
    state = fake_machine.load()
    demo = state.setdefault("vms_demo", demo)
    demo["isos"].append({"place": args[2], "name": name, "bytes": size, "used": False})
    fake_machine.save(state)
    out.write(json.dumps({"ok": True, "note": "ISO-filen er lagt op.", "iso": {"place": args[2], "name": name, "bytes": size}}).encode() + b"\n")
    return 0


def web():
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "webui"))
    import api_areas
    import machine as web_machine
    import stream

    if os.environ.get("NOVNC_DIR"):
        stream.NOVNC_ROOT = os.environ["NOVNC_DIR"]
    api_areas.ACTIONS[("demo", "scene")] = lambda req: (web_machine.helper(["demo", "scene", str(req.get("name"))]), 200)
    api_areas.ACTIONS[("demo", "off")] = lambda req: (web_machine.helper(["demo", "off", str(req.get("name"))]), 200)

    def keys(req):
        path = os.path.join(os.environ["HOME"], f"keys-{req.get('name')}.txt")
        return {"ok": True, "keys": open(path, encoding="utf-8").read() if os.path.exists(path) else ""}, 200

    def cut(req):
        open(os.path.join(os.environ["HOME"], f"cut-{req.get('name')}"), "w").close()
        return {"ok": True}, 200

    api_areas.ACTIONS[("demo", "keys")] = keys
    api_areas.ACTIONS[("demo", "cut")] = cut


if __name__ == "__main__":
    if sys.argv[1:2] == ["vms"] and sys.argv[2:3] and sys.argv[2] in ("console", "shot", "iso-upload"):
        sys.exit(streams(sys.argv[1:]))
    fake_machine.__file__ = os.path.abspath(__file__)  # so the server calls this file as its helper
    fake_machine.helper = helper
    original_log = fake_machine.log_call

    def log_call(kind, args, data):
        global STDIN
        STDIN = data
        original_log(kind, args, data)

    fake_machine.log_call = log_call
    if sys.argv[1:] == ["serve"]:
        web()
    sys.exit(fake_machine.main() or 0)
