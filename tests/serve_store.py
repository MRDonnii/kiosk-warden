#!/usr/bin/env python3
"""Kiosk Warden with a made-up app store and apps, for screenshots of the page "Butik" (login admin / test1234).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_store.py serve'

The scene is changed from the page's own console, so one server shows every state:
  KW.post('/api/server/action', {do: 'demo', verb: 'scene', name: 'first'})
Scenes: normal first nostore nodocker old waiting installfail empty (English: --env FAKE_LANG=en). The answers have the shape of the real
helper's (rootsrc/6x). STORE_DATA=<json list of {dir,title,tagline,category,version}> and STORE_ICONS=<folder of
<id>.png|svg|webp> fill the store with the real release; without them a short built-in list is used. Nothing here is a real
machine.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time

import fake_machine

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = fake_machine.helper
STEP_SECONDS = float(os.environ.get("STEP_SECONDS", "3"))

SHORT = [  # folder, title, tagline, category, version: a few rows as the real index has them
    ("Immich", "Immich", "Self-hosted media management solution", "Media", "1.138.0"),
    ("Jellyfin", "Jellyfin", "The personal Media System", "Media", "12.4"),
    ("Nextcloud", "Nextcloud", "Content collaboration platform", "Productivity", "31.0"),
    ("Vaultwarden", "Vaultwarden", "A self-hosted Bitwarden server", "Productivity", "1.34"),
    ("Plex", "Plex", "Stream Movies & TV Shows", "Media", "1.42"),
    ("HomeAssistant", "Home Assistant", "Open source home automation that puts local control and privacy first.", "Home", "2026.12"),
    ("Syncthing", "Syncthing", "Open decentralized file synchronization", "Productivity", "2.0"),
    ("AdGuardHome", "AdGuard Home", "Network-wide ad and tracker blocking", "Networking", "0.107"),
    ("UptimeKuma", "Uptime Kuma", "A fancy monitoring tool", "Networking", "2.0"),
    ("Navidrome", "Navidrome", "Music Collection and Streaming Server", "Media", "0.58"),
    ("Audiobookshelf", "Audiobookshelf", "Audiobookshelf is a self-hosted audiobook and podcast server.", "Media", "2.30"),
    ("Grafana", "Grafana", "Grafana is a complete observability stack", "Developer", "12.1"),
    ("Portainer", "Portainer", "Lightweight Docker management UI", "Developer", "2.33"),
    ("Ollama", "Ollama", "Get up and running with large language models locally", "AI", "0.12"),
    ("Monica", "Monica", "Personal relationship manager", "Social", "4.1"),
    ("ActualBudget", "Actual Budget", "Privacy-first finance app with envelope budgeting.", "Finance", "25.9"),
]
BLOCKED = {"adguardhome": ("Porten 53 bruges allerede af husets DNS, og den kan ikke vælges om for denne app.",
                           "Port 53 is already used by the house DNS, and it cannot be changed for this app."),
           "pihole": ("Porten 53 bruges allerede af husets DNS, og den kan ikke vælges om for denne app.",
                      "Port 53 is already used by the house DNS, and it cannot be changed for this app."),
           "portainer": ("Appen vil styre Docker eller maskinens tjenester (docker.sock). Det svarer til fuld adgang.",
                         "The app wants to control Docker or the machine's services (docker.sock). That equals full access."),
           "glances": ("glances vil se maskinens egne programmer (pid).", "glances wants to see the machine's own programs (pid).")}
WARNED = {"homeassistant": [("homeassistant bruger maskinens eget netværk og kan se og bruge alt på det.",
                             "homeassistant uses the machine's own network and can see and use everything on it.")],
          "plex": [("plex får direkte adgang til enheden /dev/dri.", "plex gets direct access to the device /dev/dri.")],
          "frigate": [("frigate får direkte adgang til enheden /dev/dri.", "frigate gets direct access to the device /dev/dri.")]}
INSTALL = ["Kontrollerer", "Henter programmet", "Starter appen", "Holder øje med, at appen bliver ved med at køre"]
FEATURE = ["Holder de nye tjenester lukket", "Henter pakkelisterne", "Installerer pakkerne", "Gør klar"]
REFRESH = ["Henter butikken", "Gennemgår apps (40 af 183)", "Gennemgår apps (120 af 183)", "Henter ikoner"]
PLACES = [{"id": "system", "name": "Systemdisken", "path": "/srv/kiosk-apps"}, {"id": "data", "name": "Data", "path": "/srv/reserve/kiosk/apps"}]
COMPOSE = """name: {sid}
services:
  {sid}:
    image: example/{sid}:{version}
    restart: unless-stopped
    ports:
      - "8097:80"
    volumes:
      - /DATA/AppData/{sid}/config:/config
x-casaos:
  main: {sid}
  title:
    en_us: {name}
"""


def slug(folder):
    return re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-")[:28]


def icon_name(sid):
    path = icon_files().get(sid)
    return os.path.basename(path) if path else f"{sid}.svg"


def rows_of_store():
    path = os.environ.get("STORE_DATA")
    if path:
        with open(path, encoding="utf-8") as fh:
            found = [(a["dir"], a["title"], a["tagline"], a["category"], str(a.get("version") or "1.0")) for a in json.load(fh)]
    else:
        found = SHORT
    rows = []
    for folder, title, tagline, category, version in found:
        sid = slug(folder)
        level = "block" if sid in BLOCKED else "warn" if sid in WARNED else "ok"
        reasons = [{"text": t, "en": e} for t, e in (([BLOCKED[sid]] if sid in BLOCKED else []) + WARNED.get(sid, []))]
        rows.append({"id": sid, "name": title, "tagline": str(tagline)[:200], "category": category, "version": version,
                     "level": level, "reasons": reasons, "wants_mb": 128, "web_port": 8097, "icon": icon_name(sid)})
    return sorted(rows, key=lambda r: r["name"].lower())


def icon_files():
    folder = os.environ.get("STORE_ICONS")
    if not folder or not os.path.isdir(folder):
        return {}
    return {os.path.splitext(n)[0]: os.path.join(folder, n) for n in os.listdir(folder)}


def store_folder(root):
    """What api_apps reads the icons from: current/index.json and current/icons/."""
    icons = os.path.join(root, "current", "icons")
    os.makedirs(icons)
    real = icon_files()
    rows = []
    for row in rows_of_store():
        source = real.get(row["id"])
        if source:
            name = os.path.basename(source)
            shutil.copy(source, os.path.join(icons, name))
        else:
            name = f"{row['id']}.svg"
            hue = sum(map(ord, row["id"])) * 47 % 360
            with open(os.path.join(icons, name), "w", encoding="utf-8") as fh:
                fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect x="6" y="6" width="52" height="52" rx="14" '
                         f'fill="hsl({hue},55%,45%)"/><circle cx="32" cy="32" r="12" fill="#fff"/></svg>')
        rows.append({"id": row["id"], "icon": name})
    with open(os.path.join(root, "current", "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"apps": rows}, fh)
    return {row["id"]: row["icon"] for row in rows}


def data_uri(sid):
    """The picture an installed app keeps with it."""
    import base64
    path = icon_files().get(sid)
    if not path:
        return ""
    kind = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}[path.rsplit(".", 1)[1]]
    with open(path, "rb") as fh:
        return f"data:{kind};base64,{base64.b64encode(fh.read()).decode()}"


def stack(sid, name, state="running", port=8097, update=False, place="system", store=True, shared=()):
    return {"id": sid, "name": name, "state": state, "port": port, "update": update, "place": place,
            "store_id": sid if store else None, "version": "1.0", "shared": list(shared), "backups": []}


def scene_state(scene):
    now = time.time()
    demo = {"scene": scene, "compose": True, "fetched": True, "jobs": [], "stacks": [], "removed": [], "seq": 0}
    if scene in ("first", "nodocker"):
        demo.update(compose=False, fetched=False)
    elif scene == "nostore":
        demo["fetched"] = False
    elif scene != "empty":
        demo["stacks"] = [stack("jellyfin", "Jellyfin", "running", 8096, update=True, place="data", shared=["/srv/reserve/kiosk/filer/film"]),
                          stack("vaultwarden", "Vaultwarden", "stopped", 8222),
                          stack("uptimekuma", "Uptime Kuma", "partial", 3002),
                          stack("paperless", "Paperless", "running", 8010, store=False)]
        demo["stacks"][0]["backups"] = [{"file": "20261227-041500.tar.gz", "size": 182_000_000, "time": int(now - 2 * 86400)},
                                        {"file": "20261220-041500.tar.gz", "size": 179_000_000, "time": int(now - 9 * 86400)}]
        demo["removed"] = [{"name": "nextcloud-20261210-101500", "app": "nextcloud", "kind": "data", "place": "data", "time": int(now - 19 * 86400)},
                           {"name": "kavita-backup", "app": "kavita", "kind": "backup", "place": "system", "time": int(now - 30 * 86400), "size": 41_000_000, "backups": 2}]
    return demo


def new_job(demo, app, what, **extra):
    demo["seq"] += 1
    job = {"id": f"20261229-120000-{demo['seq']:06x}", "app": app, "what": what, "t0": time.time(), "state": "running", **extra}
    demo["jobs"].insert(0, job)
    return {"ok": True, "job": job["id"]}


def tick(demo):
    """Jobs move on by the clock; a finished one does what it was for."""
    for job in demo["jobs"]:
        if job["state"] != "running":
            continue
        steps = {"feature-install": FEATURE, "store-refresh": REFRESH}.get(job["what"], INSTALL if job["what"] == "stack-install" else ["Kontrollerer", "Pakker data"])
        at = int((time.time() - job["t0"]) / STEP_SECONDS)
        if demo["scene"] == "installfail" and job["what"] == "stack-install" and at >= 2:
            job.update(state="failed", step="Starter appen", error="Appen bliver ved med at genstarte. Se appens log.. Intet er installeret.")
            demo["stacks"] = [s for s in demo["stacks"] if s["id"] != job["app"]]
            continue
        if at < len(steps):
            job["step"] = steps[at]
            continue
        job.update(state="ok", step="Færdig")
        if job["what"] == "feature-install":
            demo["compose"] = True
        elif job["what"] == "store-refresh":
            demo["fetched"] = True
        elif job["what"] == "stack-install":
            for row in demo["stacks"]:
                if row["id"] == job["app"]:
                    row["state"] = "running"
        elif job["what"] == "stack-update":
            for row in demo["stacks"]:
                if row["id"] == job["app"]:
                    row["update"] = False


def job_rows(demo):
    return [{"id": j["id"], "app": j["app"], "what": j["what"], "state": j["state"], "step": j.get("step", "Venter"), "started": j["t0"],
             "finished": None if j["state"] == "running" else j["t0"] + 9, "error": j.get("error"), "warning": None} for j in demo["jobs"]]


def apps_list(demo, state):
    rows = []
    for s in demo["stacks"]:
        job = next((j["id"] for j in demo["jobs"] if j["app"] == s["id"] and j["state"] == "running"), None)
        rows.append({"id": s["id"], "name": s["name"], "icon": data_uri(s["id"]), "kind": "stack", "state": s["state"],
                     "running": s["state"] in ("running", "partial", "restarting"), "web": {"port": s["port"], "path": "/", "scheme": "http"},
                     "update": s["update"], "locked": False, "place": s["place"], "store_id": s["store_id"], "version": s["version"], "job": job})
    listed = state["list"]
    if demo["scene"] != "empty":
        for spec in listed["apps"]:
            rows.append({"id": spec["id"], "name": spec["name"], "icon": "", "kind": "app", "state": spec["state"], "running": spec["state"] == "running",
                         "web": {"port": spec["web_port"], "path": "/", "scheme": "http"} if spec.get("web_port") else None, "update": False,
                         "locked": False, "place": "system", "job": None})
        for c in listed["docker"]["items"]:
            if not c.get("app"):
                rows.append({"id": c["name"], "name": c["name"], "icon": "", "kind": "other", "state": c["state"], "running": c["state"] == "running",
                             "web": {"port": c["web_port"], "path": "/", "scheme": "http"} if c.get("web_port") else None,
                             "update": False, "locked": c["locked"], "place": "system", "job": None})
    return {"ok": True, "apps": sorted(rows, key=lambda r: r["name"].lower()), "docker": demo["scene"] != "nodocker"}


def describe(demo, spec):
    old = next((s for s in demo["stacks"] if s["id"] == spec.get("id")), None)
    sid = spec.get("store_id") or (old and old["store_id"]) or spec.get("id") or "app"
    row = next((r for r in rows_of_store() if r["id"] == sid), None)
    name = old["name"] if old else row["name"] if row else spec.get("name") or sid
    place = next((p for p in PLACES if p["id"] == (spec.get("place") or (old or {}).get("place") or "system")), PLACES[0])
    app_id = spec.get("id") or sid
    base = f"{place['path']}/{app_id}"
    asks = [{"level": "block", "key": f"block:{sid}", "text": t, "en": e} for t, e in ([BLOCKED[sid]] if sid in BLOCKED else [])]
    asks += [{"level": "warn", "key": f"warn:{sid}", "text": t, "en": e} for t, e in WARNED.get(sid, [])]
    missing, env = [], [{"service": sid, "key": "TZ", "value": "Europe/Copenhagen", "secret": False, "help": "Timezone", "same_as": None}]
    folders = [{"service": sid, "target": "/config", "path": f"{base}/config", "shared": False, "read_only": False, "help": "Configuration."}]
    services = [{"name": sid, "image": f"example/{sid}:{(row or {}).get('version', 'latest')}", "memory_mb": 2048}]
    ports = [{"service": sid, "container": 80, "proto": "tcp", "host": old["port"] if old else 8097, "default": 8097, "free": True,
              "used_by": "", "suggested": None, "help": "WebUI HTTP Port"}]
    if sid == "immich":
        folders = [{"service": "immich-server", "target": "/usr/src/app/upload", "path": f"{base}/upload", "shared": False, "read_only": False, "help": "Photos and videos."},
                   {"service": "database", "target": "/var/lib/postgresql/data", "path": f"{base}/pgdata", "shared": False, "read_only": False, "help": "Database."}]
        services = [{"name": n, "image": i, "memory_mb": 2048} for n, i in (("immich-server", "ghcr.io/immich-app/immich-server:v1.138.0"),
                    ("database", "tensorchord/pgvecto-rs:pg14"), ("redis", "redis:7.4"))]
        env = [{"service": "immich-server", "key": "DB_PASSWORD", "value": "postgres", "secret": True, "help": "Database password.", "same_as": None},
               {"service": "database", "key": "POSTGRES_PASSWORD", "value": "postgres", "secret": True, "help": "Database password.", "same_as": "immich-server.DB_PASSWORD"},
               {"service": "immich-server", "key": "DB_USERNAME", "value": "postgres", "secret": False, "help": "", "same_as": None},
               {"service": "immich-server", "key": "DB_URL", "value": "postgres://postgres:postgres@database:5432/immich", "secret": False, "help": "", "same_as": None}]
        ports = [{"service": "immich-server", "container": 2283, "proto": "tcp", "host": old["port"] if old else 2283, "default": 2283,
                  "free": bool(old), "used_by": "" if old else "Uptime Kuma", "suggested": None if old else 2284, "help": "Web UI"}]
    elif sid == "cloudflared":
        env = [{"service": sid, "key": "TUNNEL_TOKEN", "value": "", "secret": True, "help": "The token from Cloudflare.", "same_as": None}]
        ports, folders = [], []
    elif sid == "nextcloud":
        missing = ["NEXTCLOUD_ADMIN_PASSWORD", "NEXTCLOUD_DOMAIN"]
        env.append({"service": sid, "key": "MYSQL_PASSWORD", "value": "casaos", "secret": True, "help": "", "same_as": None})
    elif sid == "jellyfin":
        folders.append({"service": sid, "target": "/Media", "path": "/srv/reserve/kiosk/filer/film", "shared": True, "read_only": True, "help": "Films."})
        asks.append({"level": "ok", "key": "shared:film", "text": "Appen får adgang til dine filer i /srv/reserve/kiosk/filer/film (kun læse).",
                     "en": "The app gets access to your files in /srv/reserve/kiosk/filer/film (read only)."})
    elif sid == "homeassistant":
        ports = []
    if old and env:
        env = [{**r, "value": None if r["secret"] else r["value"], "same_as": None} for r in env]
    web = {"port": ports[0]["host"], "path": "/", "scheme": "http"} if ports else None
    if ports:
        web["port"] = ports[0]["default"]
    level = "block" if any(a["level"] == "block" for a in asks) else "warn" if any(a["level"] == "warn" for a in asks) else "ok"
    compose = spec.get("compose") or COMPOSE.format(sid=sid, name=name, version=(row or {}).get("version", "latest"))
    return {"ok": True, "id": app_id, "id_error": "", "name": name, "level": level, "asks": asks, "ports": ports, "folders": folders, "env": env,
            "services": services, "memory_mb": 2048, "web": web, "place": place["id"], "missing_vars": missing,
            "tips": "Default account: admin\nDefault password: casaos\nOpen the web page and finish the setup." if sid in ("nextcloud", "immich") else "",
            "compose": compose, "places": [{"id": p["id"], "name": p["name"]} for p in PLACES], "store_id": spec.get("store_id") or (old or {}).get("store_id")}


def stack_command(args, data, demo, state):
    verb = args[1]
    if verb == "apps":
        return apps_list(demo, state)
    if verb == "removed":
        return {"ok": True, "removed": demo["removed"]}
    if verb == "check":
        if "compose" in data and "services:" not in data["compose"]:
            return {"ok": False, "error": "Compose-filen har ingen tjenester"}
        if "privileged" in data.get("compose", ""):
            found = describe(demo, data)
            found.update(level="block", asks=[{"level": "block", "key": "key:web:privileged", "text": "web kræver fuld adgang til maskinen (privileged).",
                                               "en": "web needs full access to the machine (privileged)."}])
            return found
        return describe(demo, data)
    if verb == "install":
        demo["stacks"].append(stack(data["id"], data["name"], "missing", 8097, place=data.get("place", "system"), store=bool(data.get("store_id"))))
        demo["stacks"][-1]["store_id"] = data.get("store_id")
        return new_job(demo, data["id"], "stack-install")
    sid = args[2] if len(args) > 2 else ""
    row = next((s for s in demo["stacks"] if s["id"] == sid), None)
    if verb == "purge":
        demo["removed"] = [r for r in demo["removed"] if r["name"] != args[3]]
        if args[3].endswith("-backup") and not args[3].startswith("jellyfin"):
            return {"ok": False, "error": "Ukendt mappe"}
        return {"ok": True}
    if not row:
        return {"ok": False, "error": "Appen findes ikke"}
    if verb == "get":
        return {"ok": True, "id": sid, "name": row["name"], "store_id": row["store_id"], "version": row["version"], "place": row["place"],
                "web": {"port": row["port"], "path": "/", "scheme": "http"}, "shared": [{"path": p, "place": "data", "ro": True} for p in row["shared"]],
                "compose": COMPOSE.format(sid=sid, name=row["name"], version="latest"), "env": [], "vars": [], "state": row["state"], "containers": []}
    if verb == "log":
        return {"ok": True, "log": f"{sid}  | [12:00:01] Starting {row['name']}\n{sid}  | [12:00:03] Listening on :80\n" * 8}
    if verb == "backups":
        return {"ok": True, "backups": row["backups"]}
    if verb in ("start", "stop", "restart"):
        row["state"] = "stopped" if verb == "stop" else "running"
        return {"ok": True}
    if verb == "remove":
        demo["stacks"].remove(row)
        moved = f"{sid}-20261229-120000"
        demo["removed"].insert(0, {"name": moved, "app": sid, "kind": "data", "place": row["place"], "time": int(time.time())})
        return {"ok": True, "moved": moved, "data_left": False}
    if verb in ("backup", "restore", "update", "edit"):
        return new_job(demo, sid, f"stack-{verb}")
    return {"ok": False, "error": "Ukendt handling"}


def helper(args, state, data=None):
    if "demo_store" not in state:
        state["demo_store"] = scene_state(os.environ.get("STORE_SCENE", "normal"))
    demo = state["demo_store"]
    tick(demo)
    reply = None
    if args[:2] == ["demo", "scene"]:
        state.clear()
        state.update(fake_machine.demo_state())
        state["demo_store"] = scene_state(args[2])
        reply = {"ok": True}
    elif demo["scene"] == "waiting" and args[0] in ("store", "feature", "stack", "budget"):  # Warden is updated, the server part not yet
        reply = {"ok": False, "error": "Ukendt handling"}
    elif args == ["store", "list"]:
        busy = next((j["id"] for j in demo["jobs"] if j["app"] == "store" and j["state"] == "running"), None)
        installed = {s["store_id"] for s in demo["stacks"]}
        reply = {"ok": True, "fetched": demo["fetched"], "release": "v2.0.29" if demo["fetched"] else "", "wanted": "v2.0.29",
                 "refreshed": int(time.time() - 3600) if demo["fetched"] else None, "job": busy,
                 "apps": [{**r, "installed": r["id"] in installed} for r in rows_of_store()] if demo["fetched"] else []}
    elif args == ["store", "refresh"]:
        reply = new_job(demo, "store", "store-refresh")
    elif args[:2] == ["store", "get"]:
        reply = describe(demo, {"store_id": args[2]})
        reply["compose"] = COMPOSE.format(sid=args[2], name=reply["name"], version="latest")
    elif args == ["feature", "list"]:
        busy = next((j["id"] for j in demo["jobs"] if j["app"] == "feature" and j["state"] == "running"), None)
        reply = {"ok": True, "features": [{"id": "compose", "name": "Apps (Docker Compose)", "installed": demo["compose"], "partial": False,
                                           "packages": ["docker-compose-v2"], "job": busy}]}
    elif args[:2] == ["feature", "install"]:
        reply = new_job(demo, "feature", "feature-install")
    elif args == ["budget"]:
        reply = {"ok": True, "total_mb": 32000, "system_mb": 6100, "apps_mb": 3400, "vms_mb": 0, "reserve_mb": 12288, "free_mb": 10212}
    elif args[:1] == ["stack"]:
        reply = stack_command(args, data if data is not None else DATA, demo, state)
    elif args == ["list"]:
        reply = HELPER(args, state)
        listed = json.loads(json.dumps(reply))
        listed["jobs"] = job_rows(demo) + ([] if demo["scene"] != "normal" else listed["jobs"][2:])
        # what docker really holds: the containers of apps made of several are there too, without the single apps' label
        for s in demo["stacks"]:
            listed["docker"]["items"].append({"name": f"kw-{s['id']}-{s['id']}-1", "image": f"example/{s['id']}", "state": "running" if s["state"] != "stopped" else "exited",
                                              "ports": [s["port"]], "locked": False, "app": None, "autostart": True})
        if demo["scene"] == "old":  # machine.py sees an old helper by its version number
            listed["version"] = 0
        if demo["scene"] == "waiting":
            listed["version"] = 9
        if demo["scene"] == "nodocker":
            listed["docker"] = {"installed": False, "ok": False, "items": []}
        if demo["scene"] == "empty":
            listed.update(apps=[], removed=[], services=[], user_services=[])
            listed["docker"]["items"] = []
        return listed
    elif args == ["stats"]:
        reply = HELPER(args, state)
        for s in demo["stacks"]:
            if s["state"] != "stopped":
                reply["stats"] = reply.get("stats", {})
                reply.setdefault("stats", {})[f"kw-{s['id']}-{s['id']}-1"] = {"cpu": "1.20%", "memory": "412MiB"}
    elif args[:2] == ["log", "job"]:
        reply = {"ok": True, "log": "12:00:00 Kontrollerer\n12:00:02 Henter programmet\n12:00:09 Starter appen\n"}
    fake_machine.save(state)
    return HELPER(args, state) if reply is None else reply


DATA = None


def web():
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "webui"))
    import api_apps
    import api_areas
    import machine
    root = tempfile.mkdtemp(prefix="warden-store-")
    store_folder(root)
    api_apps.STORE_DIR = root

    def change(req):
        return machine.helper(["demo", "scene", str(req.get("name"))]), 200

    api_areas.ACTIONS[("demo", "scene")] = change


if __name__ == "__main__":
    fake_machine.__file__ = os.path.abspath(__file__)  # so the server calls this file as its helper
    fake_machine.helper = helper
    original_log = fake_machine.log_call

    def log_call(kind, args, data):
        global DATA
        DATA = data
        original_log(kind, args, data)

    fake_machine.log_call = log_call
    if sys.argv[1:] == ["serve"]:
        web()
    sys.exit(fake_machine.main() or 0)
