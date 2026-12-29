#!/usr/bin/env python3
"""Kiosk Warden with made-up drives, shares and people, for screenshots of the page "Drev" (login admin / test1234).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_disks.py serve'

The scene is changed from the page's own console, so one server shows every state:
  KW.post('/api/server/action', {do: 'demo', verb: 'scene', name: 'blank'})
Scenes: normal drive blank unsupported half nodrive failing noshares notready empty nofeature installfail formatfail
old nosudo silent slow broken. Only example data; nothing here is a real machine.
"""
import os
import sys
import time
import types

import fake_machine

HERE = os.path.dirname(os.path.abspath(__file__))
GB = 10**9
INSTALL = ["Holder de nye tjenester lukket", "Henter pakkelisterne", "Undersøger, hvad der skal installeres", "Installerer pakkerne", "Gør klar"]
FORMAT = ["Tjekker disken igen", "Sletter disken", "Laver filsystemet (det kan tage nogle minutter)", "Tager drevet i brug"]
STEP_SECONDS = 3.0
HELPER = fake_machine.helper


def health(state="ok", temperature=31, notes=()):
    return {"state": state, "temperature": temperature, "hours": 1234, "notes": list(notes)}


def part(kname, size, fstype="ext4", places=(), drive="", adoptable=False, reason="", label="", uuid="11112222-3333"):
    return {"kname": kname, "size": size, "fstype": fstype, "label": label, "uuid": uuid, "mounts": [], "drive": drive,
            "places": list(places), "adoptable": adoptable, "adopt_reason": reason}


def disk(kname, model, size, parts, serial, transport="sata", protected="", formattable=False, format_reason="", ident="", **kw):
    return {"id": ident or f"ata-{model.replace(' ', '_')}_{serial}", "kname": kname, "model": model, "serial": serial, "size": size,
            "transport": transport, "removable": transport == "usb", "health": health(), "protected": bool(protected),
            "reason": protected, "formattable": formattable, "format_reason": format_reason or protected, "job": "", "parts": parts, **kw}


def place(pid, name, path, total, used, kind="folder", drive="", parts=()):
    return {"id": pid, "name": name, "path": path, "min_free_gb": 5.0, "kind": kind, "drive": drive, "total": total,
            "free": total - used, "partial": False,
            "parts": [{"what": k, "bytes": v} for k, v in parts] + [{"what": "free", "bytes": total - used}]}


def usb(adoptable=True, fstype="ntfs", reason=""):
    return disk("sdb", "Elements 25A2", 2000 * GB, [part("sdb1", 2000 * GB, fstype, adoptable=adoptable, reason=reason,
                                                         label="USB DATA", uuid="1A2B3C4D5E6F7788")],
                "575832314139334A", "usb", formattable=True, ident="usb-Elements_25A2_575832314139334A")


def share(name, read=(), write=(), guest="", tm=0, state="ok", folder="", pid="data", pname="Data", rights=False, why=""):
    addresses = {"mac": f"smb://kiosk.local/{name}", "windows": f"\\\\KIOSK\\{name}",
                 "mac_ip": f"smb://192.168.1.9/{name}", "windows_ip": f"\\\\192.168.1.9\\{name}"}
    return {"name": name, "place": pid, "folder": folder or f"delt/{name}", "read": list(read), "write": list(write), "guest": guest,
            "time_machine": bool(tm), "tm_gb": tm, "recycle": not tm, "path": f"/srv/reserve/kiosk/delt/{name}", "place_name": pname,
            "state": state, "why": why, "needs_rights": rights, "writable": state == "ok", **addresses}


def user(name, shares=(), enabled=True, password=True):
    return {"name": name, "account": "kw-" + name, "login": name, "enabled": enabled, "password_set": password, "shares": list(shares)}


def scene_state(scene):
    system = disk("nvme0n1", "Samsung SSD 980", 256 * GB, [part("nvme0n1p2", 254 * GB, places=["system"])], "S64DNF0R700001",
                  "nvme", "Systemdisken: maskinen kører fra den")
    data = disk("sda", "Kingston SA400S37", 1000 * GB, [part("sda1", 1000 * GB, places=["data"])], "50026B7784A1B2C3",
                protected="Rummer reservens data")
    disks = [system, data, usb()]
    places = [place("system", "Systemdisken", "/srv/kiosk-apps", 222 * GB, 155 * GB, "system", parts=[("other", 155 * GB)]),
              place("data", "Data", "/srv/reserve/kiosk", 938 * GB, 172 * GB, parts=[("other", 118 * GB), ("apps", 14 * GB),
                                                                                     ("vms", 33 * GB), ("folders", 7 * GB)])]
    drives, bad = [], []
    shares = [share("Familie", write=["anna", "bo"]), share("Film", write=["anna"], guest="read"),
              share("TimeMachine", write=["bo"], tm=400)]
    users = [user("anna", ["Familie", "Film"]), user("bo", ["Familie", "TimeMachine"])]
    film = disk("sdc", "Expansion Desk", 4000 * GB, [part("sdc1", 4000 * GB, drive="film", places=["film"], label="FILM")],
                "NAAB12345678", "usb", ident="usb-Expansion_Desk_NAAB12345678")
    film_place = place("film", "Film-disken", "/srv/drev/film", 3936 * GB, 3510 * GB, "drive", "film",
                       parts=[("folders", 2900 * GB), ("apps", 540 * GB), ("trash", 12 * GB)])
    if scene in ("drive", "failing", "broken"):
        disks, drives = [system, data, film], [{"name": "film", "uuid": "1111", "connected": True, "mounted": True, "place": True}]
        places.append(film_place)
        shares[1] = share("Film", write=["anna"], guest="read", folder="Film", pid="film", pname="Film-disken", rights=True)
    if scene == "failing":
        film["health"] = health("fail", 58, ["Disken melder selv fejl. Tag en kopi af dine filer nu.", "Disken er meget varm"])
        data["health"] = health("warn", 40, ["Disken har haft læsefejl"])
    if scene == "broken":
        disks.append(disk("sdd", "WD Red", 8000 * GB, [part("sdd1", 8000 * GB, "linux_raid_member", reason="Er en del af et RAID")],
                          "WD-WX12345", format_reason="Er en del af et RAID"))
    if scene == "blank":
        disks = [system, data, disk("sdb", "Crucial MX500", 500 * GB, [], "BLANK123456", formattable=True,
                                    ident="ata-Crucial_MX500_BLANK123456")]
    if scene == "unsupported":
        disks = [system, data, usb(False, "hfsplus", "Filsystemet kan ikke bruges her. Kopiér filerne væk, og formatér disken.")]
    if scene == "half":
        disks, drives = [system, data], [{"name": "usb", "uuid": "1A2B3C4D5E6F7788", "connected": True, "mounted": True, "place": False}]
    if scene == "nodrive":
        disks, drives = [system, data], [{"name": "film", "uuid": "1111", "connected": False, "mounted": False, "place": False}]
        bad = [{"id": "film", "name": "Film-disken", "path": "/srv/drev/film",
                "error": "Drevet er ikke sat i eller ikke monteret. Sæt det i, og prøv igen."}]
        shares[1] = share("Film", write=["anna"], state="nodrive", pid="film", pname="film", why="Stedet kan ikke bruges. Er drevet sat i?")
    installed = scene not in ("noshares", "nofeature", "installfail")
    if scene == "empty":
        shares, users, disks = [], [], [system, data]
    if not installed:
        shares, users = [], []
    return {"scene": scene, "disks": {"disks": disks, "drives": drives, "places": places, "bad_places": bad},
            "shares": shares, "users": users, "installed": installed, "ready": installed and scene != "notready", "jobs": []}


def tick(demo):
    """Moves the jobs on by the clock and lets their results happen."""
    now = time.time()
    for job in demo["jobs"]:
        if job["state"] not in ("queued", "running"):
            continue
        names = {"feature-install": INSTALL, "disk-format": FORMAT}.get(job["what"], ["Retter rettigheder"])
        at = int((now - job["started"]) / STEP_SECONDS)
        fail = (demo["scene"] == "installfail" and job["what"] == "feature-install" and at >= 3) or (
            demo["scene"] == "formatfail" and job["what"] == "disk-format" and at >= 2)
        if fail:
            job.update(state="failed", finished=now, step=names[3 if job["what"] == "feature-install" else 2],
                       error="Installationen lykkedes ikke. Se jobbets log, og prøv igen." if job["what"] == "feature-install"
                       else "Der kunne ikke skrives på disken. Tjek disken og kablet.")
        elif at >= len(names):
            job.update(state="ok", finished=now, step="Færdig")
            if job["what"] == "feature-install":
                demo["installed"] = True
            if job["what"] == "disk-format":
                finish_format(demo, job)
            if job["what"] == "share-rights":
                for row in demo["shares"]:
                    row["needs_rights"] = False
        else:
            job.update(state="running", step=names[at])


def finish_format(demo, job):
    new = job["spec"]
    for row in demo["disks"]["disks"]:
        if row["id"] == new["disk"]:
            row.update(job="", parts=[part(row["kname"] + "1", row["size"], drive=new["name"], places=[new["name"]])], formattable=False)
            adopt_place(demo, new, row["size"])


def adopt_place(demo, spec, size):
    demo["disks"]["places"].append(place(spec["name"], spec.get("title") or spec["name"], "/srv/drev/" + spec["name"], size, size // 60,
                                         "drive", spec["name"], parts=[("other", size // 60)]))
    demo["disks"]["drives"] = [d for d in demo["disks"]["drives"] if d["name"] != spec["name"]]
    demo["disks"]["drives"].append({"name": spec["name"], "uuid": "x", "connected": True, "mounted": True, "place": True})


def new_job(demo, app, what, **extra):
    job = {"id": f"20261229-12{len(demo['jobs']):04d}-abc123", "app": app, "what": what, "state": "queued", "step": "",
           "started": time.time(), **extra}
    demo["jobs"].insert(0, job)
    return job


def disks_command(demo, args, spec):
    view = demo["disks"]
    if args == ["list"]:
        return {"ok": True, **view}
    if args == ["adopt"]:
        if spec["name"] in [p["id"] for p in view["places"]]:
            return {"ok": False, "error": "Der er allerede et sted med det navn"}
        size = 2000 * GB
        for row in view["disks"]:
            for one in row["parts"]:
                if one["uuid"] == spec["uuid"]:
                    one.update(adoptable=False, drive=spec["name"], places=[spec["name"]])
                    row["formattable"], size = False, one["size"]
        adopt_place(demo, spec, size)
        return {"ok": True, "place": {"id": spec["name"], "name": spec["title"]}, "chowned": False}
    if args == ["release"]:
        if spec["name"] == "film" and any(s["place"] == "film" and s["state"] == "ok" for s in demo["shares"]):
            return {"ok": False, "error": "Drevet bruges stadig og kan ikke frigives. Fjern det først fra: appen Plex"}
        for key in ("places", "bad_places"):
            view[key] = [p for p in view[key] if p["id"] != spec["name"]]
        view["drives"] = [d for d in view["drives"] if d["name"] != spec["name"]]
        for row in view["disks"]:
            for one in row["parts"]:
                if one["drive"] == spec["name"]:
                    one.update(drive="", places=[], adoptable=True)
                    row["formattable"] = True
        return {"ok": True}
    if args == ["format"]:
        row = next(d for d in view["disks"] if d["id"] == spec["disk"])
        if row["serial"] != spec["serial"]:
            return {"ok": False, "error": "Serienummeret passer ikke. Skriv hele serienummeret, som det står på listen."}
        job = new_job(demo, "disk-" + row["id"], "disk-format", spec=spec)
        row.update(job=job["id"], formattable=False, parts=[])
        return {"ok": True, "job": job["id"]}
    return {"ok": False, "error": "Ukendt handling"}


def share_command(demo, args, spec):
    verb = args[0]
    server = {"mac": "smb://kiosk.local", "windows": "\\\\KIOSK", "mac_ip": "smb://192.168.1.9", "windows_ip": "\\\\192.168.1.9"}
    if verb == "status":
        places = [{"id": p["id"], "name": p["name"], "path": p["path"], "free_gb": p["free"] / GB, "min_free_gb": p["min_free_gb"],
                   "drive": p["kind"] == "drive", "usable": p["id"] != "system",
                   "why": "Delte mapper kan ikke ligge på systemdisken. Brug datadisken eller et drev." if p["id"] == "system" else ""}
                  for p in demo["disks"]["places"]]
        return {"ok": True, "installed": demo["installed"], "running": demo["ready"], "ready": demo["ready"],
                "broken": "Indstillingerne for delte mapper kan ikke læses. Ret eller slet /etc/kiosk-warden/shares.json."
                if demo["scene"] == "broken" else "",
                "server": server, "trash": "Papirkurv", "places": places, "users": demo["users"], "shares": demo["shares"]}
    found = next((s for s in demo["shares"] if s["name"] == spec.get("name")), None)
    person = next((u for u in demo["users"] if u["name"] == spec.get("name")), None)
    if verb == "get":
        return {"ok": True, "share": {**found, "trash_bytes": 12_400_000}}
    if verb == "setup":
        demo["ready"] = True
    elif verb == "add":
        if found:
            return {"ok": False, "error": "Der er allerede en delt mappe med det navn."}
        if not (spec["read"] or spec["write"] or spec["guest"]):
            return {"ok": False, "error": "Vælg mindst én bruger, eller tillad gæster."}
        demo["shares"].append(share(spec["name"], spec["read"], spec["write"], spec["guest"], spec["tm_gb"],
                                    folder=spec.get("folder", ""), pid=spec["place"]))
    elif verb == "edit":
        found.update({k: v for k, v in spec.items() if k in ("read", "write", "guest", "time_machine", "tm_gb", "recycle")})
    elif verb == "remove":
        demo["shares"].remove(found)
    elif verb in ("rights", "empty"):
        return {"ok": True, "job": new_job(demo, "share", "share-" + verb)["id"]}
    elif verb == "user-add":
        if person:
            return {"ok": False, "error": "Der er allerede en bruger med det navn."}
        demo["users"].append(user(spec["name"]))
    elif verb == "user-enable":
        person["enabled"] = spec["enabled"]
    elif verb == "user-remove":
        demo["users"].remove(person)
        for row in demo["shares"]:
            for key in ("read", "write"):
                row[key] = [u for u in row[key] if u != spec["name"]]
        return {"ok": True, "no_access": [s["name"] for s in demo["shares"] if not (s["read"] or s["write"] or s["guest"])]}
    return {"ok": True}


def helper(args, state):
    """The helper's answers for this page; everything else is fake_machine's."""
    data = DATA
    if args[:2] == ["demo", "scene"]:
        state["disks_demo"] = scene_state(args[2])
        state["list"]["jobs"] = []
        state["list"]["version"] = 8 if args[2] == "old" else 10
        fake_machine.save(state)
        return {"ok": True}
    demo = state.setdefault("disks_demo", scene_state(os.environ.get("DISKS_SCENE") or "normal"))
    scene = demo["scene"]
    tick(demo)
    state["list"]["jobs"] = [{k: j.get(k) for k in ("id", "app", "what", "state", "step", "started", "finished", "error")}
                             for j in demo["jobs"]]
    reply = None
    mine = args[:1] in (["disks"], ["share"], ["feature"])
    if mine and scene == "old":
        reply = {"ok": False, "error": "Ukendt handling"}
    elif scene == "old" and args[:1] == ["update"]:
        reply = {"ok": False, "error": "Ukendt handling"}
    elif mine and scene == "nosudo":
        reply = {"ok": False, "error": "Serverdelen har ikke lov til at køre endnu.", "missing": True}
    elif mine and scene == "silent":
        reply = {"ok": False, "error": "Maskinen svarede ikke i tide. Prøv igen om lidt."}
    elif args[:1] == ["disks"]:
        if scene == "slow":
            time.sleep(30)
        reply = disks_command(demo, args[1:], data)
    elif args[:1] == ["share"]:
        reply = share_command(demo, args[1:], data or {})
    elif args == ["feature", "list"]:
        busy = next((j for j in demo["jobs"] if j["what"] == "feature-install" and j["state"] in ("queued", "running")), None)
        reply = {"ok": True, "features": [{"id": "shares", "name": "Netværksdeling (Samba)", "installed": demo["installed"],
                                           "partial": False, "packages": [], "job": busy and busy["id"]}]}
    elif args == ["feature", "install", "shares"]:
        reply = {"ok": True, "job": new_job(demo, "feature", "feature-install")["id"]}
    fake_machine.save(state)
    return HELPER(args, state) if reply is None else reply


DATA = None


def web():
    """The area pages' own feature addresses come with another part; until it is here they are stood in for."""
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "webui"))
    try:
        import api_apps  # noqa: F401
    except ModuleNotFoundError:
        import machine
        module = types.ModuleType("api_apps")
        module.GET = {"/api/apps/features": lambda _query: (machine.helper(["feature", "list"]), 200)}
        module.ACTIONS = {("feature", "install"): lambda req: (machine.helper(["feature", "install", str(req.get("name"))]), 200)}
        sys.modules["api_apps"] = module
    import api_areas
    import machine

    def change(req):
        return machine.helper(["demo", "scene", str(req.get("name"))]), 200

    def features(query):
        demo = machine.helper(["demo", "what"])
        if demo.get("scene") == "nofeature":
            return {"ok": False, "error": "Ukendt adresse."}, 404
        return real(query)

    api_areas.ACTIONS[("demo", "scene")] = change
    real = api_areas.GET["/api/apps/features"]
    api_areas.GET["/api/apps/features"] = features


if __name__ == "__main__":
    fake_machine.__file__ = os.path.abspath(__file__)  # so the server calls this file as its helper

    def answer(args, state):
        if args == ["demo", "what"]:
            return {"ok": True, "scene": state.get("disks_demo", {}).get("scene")}
        return helper(args, state)

    fake_machine.helper = answer
    original_log = fake_machine.log_call

    def log_call(kind, args, data):
        global DATA
        DATA = data
        original_log(kind, args, data)

    fake_machine.log_call = log_call
    if sys.argv[1:] == ["serve"]:
        web()
    sys.exit(fake_machine.main() or 0)
