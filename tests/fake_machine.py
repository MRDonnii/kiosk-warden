#!/usr/bin/env python3
"""A stand-in for the root helper (kiosk-warden-machine), systemctl --user and journalctl --user, for tests and demos.

  fake_machine.py ARGS...                 answers like the helper; state in $FAKE_MACHINE_STATE (JSON), calls logged to $FAKE_MACHINE_CALLS
  fake_machine.py systemctl-user ARGS...  answers like systemctl --user
  fake_machine.py journal ARGS...         answers like journalctl --user
  fake_machine.py serve                   runs Kiosk Warden on 127.0.0.1:$PORT with this fake (login admin / test1234), for screenshots

FAKE_SCENE picks what the reserve looks like (default klar):
  klar          ready, main server up             ikkeklar      not ready: no copy, an old copy, a failed test
  nede          main server down, ready           ukendt        no fresh word about the main server
  valgfri       no main_down_file is set          overtager     taking over, step by step for about 15 s, then koerer
  fejl          like nede, but Zigbee fails       koerer        the reserve runs, main server down
  fare          both run at the same time         tilbage       handing back for about 15 s, then the main server is up
  ingenreserve  nothing set up as reserve         ingendocker   Docker is not installed
  ingenhjaelper the root helper is not set up
  dommertavs    like klar, the witness does not answer
  dommeruenig   like klar, the witness says the main server is down
  holdt         like fare, but the user has told the reserve to stay
  genstartet    like nede, but this machine restarted while it was the reserve
  syg           like klar, but none of the main server's services answer
  ulaeselig     like koerer, but it cannot be read what runs
klar and nede have a witness that agrees; the other scenes have none.
Take over, hand back and test can be pressed and change the state; the clock starts when the page first asks.

Only example data; nothing here is a real machine.
"""
import fcntl
import importlib.util
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


SCENES = ("klar", "ikkeklar", "nede", "ukendt", "valgfri", "overtager", "fejl", "koerer", "fare", "tilbage", "ingenreserve", "ingendocker", "ingenhjaelper",
          "dommertavs", "dommeruenig", "holdt", "genstartet", "syg", "ulaeselig")
_ROOT_HELPER = None
RUN_SECONDS = 15
TEST_SECONDS = 5
MAIN = {"up": False, "down": True, "unknown": None, "unset": None}


def demo_reserve(scene, now):
    """What `reserve status` is made from; see SERVER.md 3.3 for the fields of the answer."""
    ago = lambda hours: int(now - hours * 3600)
    item = lambda iid, kind, name, order, **kw: {
        "id": iid, "kind": kind, "name": name, "order": order, "running": None if scene == "ulaeselig" else scene in ("koerer", "fare", "tilbage", "holdt"), "ready": True,
        "copy": {"state": "ok", "at": ago(0.1), "ok_at": ago(0.1), "text": "ok", "image": None}, "free_gb": 394.0, "can_test": False,
        "test": {"ok": True, "at": ago(24 * 9), "seconds": 45, "source": "takeover", "expired": False}, "problems": [], **kw}
    items = [item("mqtt-reserve", "app", "MQTT", 10), item("zigbee-reserve", "app", "Zigbee", 20),
             item("ha-reserve.service", "service", "Home Assistant", 30, can_test=True,
                  copy={"state": "ok", "at": ago(7), "ok_at": ago(9), "text": "ok: 63.5 GB", "image": None},
                  test={"ok": True, "at": ago(24 * 2), "seconds": 103, "source": "test", "expired": False})]
    if scene == "ikkeklar":
        items[0].update(ready=True, test=None, problems=[{"level": "note", "code": "not_tested", "text": "Aldrig prøvet."}])
        items[1].update(ready=False, test=None, copy={"state": "failed", "at": ago(0.2), "ok_at": 0, "text": "Hovedserveren gav ingen adgang", "image": None},
                        problems=[{"level": "block", "code": "no_copy", "text": "Der er ingen brugbar kopi af Zigbee endnu."},
                                  {"level": "note", "code": "not_tested", "text": "Aldrig prøvet."}])
        items[2].update(ready=False, free_gb=3.1, copy={"state": "failed", "at": ago(7), "ok_at": ago(81), "text": "Hentningen stoppede", "image": None},
                        test={"ok": False, "at": ago(24 * 2), "seconds": 600, "source": "test", "expired": False},
                        problems=[{"level": "warn", "code": "copy_old", "text": "Kopien er 81 timer gammel."},
                                  {"level": "warn", "code": "copy_failed", "text": "Seneste kopi fejlede: Hentningen stoppede"},
                                  {"level": "warn", "code": "space", "text": "Der er kun 3 GB ledig plads."},
                                  {"level": "warn", "code": "test_failed", "text": "Seneste prøve fejlede."}])
    if scene == "ulaeselig":
        for i in items:
            i.update(ready=False, problems=[{"level": "block", "code": "unreadable", "text": f"Det kan ikke læses, om {i['name']} kører."}])
    main = {"nede": "down", "overtager": "down", "fejl": "down", "koerer": "down", "tilbage": "down", "genstartet": "down", "ulaeselig": "down", "ukendt": "unknown", "valgfri": "unset"}.get(scene, "up")
    past = lambda what, hours, state="ok", error=None: {"what": what, "state": state, "by": "web", "started": ago(hours), "finished": ago(hours) + 140, "error": error}
    witness = {"klar": "agree", "nede": "agree", "dommertavs": "silent", "dommeruenig": "differ"}.get(scene)
    return {"scene": scene, "witness": witness, "main": main, "main_since": ago(0.2 if main == "down" else 24 * 5), "items": [] if scene == "ingenreserve" else items,
            "hold": {"at": ago(1), "by": "web"} if scene == "holdt" else None, "active": {"at": ago(5), "restarted": True} if scene == "genstartet" else None,
            "dead_since": ago(0.5) if scene == "syg" else None,
            "run": None, "testing": None, "history": [] if scene == "ingenreserve" else
            [past("giveback", 24 * 9 - 1), past("takeover", 24 * 9), past("takeover", 24 * 30, "failed", "2 af 3 kører. Zigbee startede, men stoppede igen. Se loggen.")]}


def reserve_begin(res, what, now):
    items = res["items"] if what == "takeover" else res["items"][::-1]
    names = [(i["id"], i["name"]) for i in items]
    names = [("main", "Hovedserveren er nede"), *names] if what == "takeover" else [*names, ("clear", "Reserven er helt stoppet"), ("main", "Hovedserveren svarer")]
    res["run"] = {"what": what, "state": "running", "by": "web", "started": int(now), "finished": None, "error": None,
                  "unit": f"kiosk-warden-reserve-{what}", "t0": now, "steps": [{"id": i, "name": n, "state": "waiting", "text": ""} for i, n in names]}


def reserve_tick(state, now=None):
    """Moves a run or a test on by the clock and keeps the rest of the state in step with it."""
    now = now or time.time()
    res = state["reserve"]
    if res["scene"] in ("overtager", "tilbage") and not res.get("begun"):
        res["begun"] = True
        reserve_begin(res, "takeover" if res["scene"] == "overtager" else "giveback", now)
    run, by_id = res["run"], {i["id"]: i for i in res["items"]}
    if run and run["state"] == "running":
        work = [s for s in run["steps"] if s["id"] in by_id]
        done = int((now - run["t0"]) / (RUN_SECONDS / max(1, len(work))))
        take = run["what"] == "takeover"
        for step in run["steps"]:
            if step["id"] == "main" and take:
                step["state"] = "ok"
        for n, step in enumerate(work):
            failed = take and res["scene"] == "fejl" and step["id"] == "zigbee-reserve"
            if n < done:
                step.update(state="failed" if failed else "ok", text="Zigbee startede, men stoppede igen. Se loggen." if failed else "Kører" if take else "Stoppet")
                by_id[step["id"]]["running"] = take and not failed
            elif n == done:
                step.update(state="running", text="Venter på, at den virker" if take else "Lukker pænt ned")
        if done >= len(work):
            up = sum(i["running"] for i in res["items"])
            bad = [s["text"] for s in work if s["state"] == "failed"]
            if take:
                res["active"] = {"at": int(now), "restarted": False}
            run.update(state="failed" if bad else "ok", finished=int(now), error=f"{up} af {len(work)} kører. {bad[0]}" if bad else None)
            if not take:
                if res["scene"] == "tilbage":
                    res["main"] = "up"
                    res["main_since"] = int(now)
                res.update(hold=None, active=None)
                run["steps"][-2]["state"] = "ok"
                run["steps"][-1].update(state="ok" if res["main"] == "up" else "waiting", text="" if res["main"] == "up" else "Hovedserveren må startes nu")
            res["history"].insert(0, {k: run[k] for k in ("what", "state", "by", "started", "finished", "error")})
    if res["testing"] and now - res["testing_t0"] >= TEST_SECONDS:
        item = by_id[res["testing"]]
        item["test"] = {"ok": True, "at": int(now), "seconds": TEST_SECONDS, "source": "test", "expired": False}
        item["problems"] = [p for p in item["problems"] if p["code"] not in ("test_failed", "not_tested")]
        item["ready"] = all(p["level"] == "note" for p in item["problems"])
        res["testing"] = None
    for app in state["list"]["apps"]:
        if app["id"] in by_id:
            app.update(running=by_id[app["id"]]["running"], state="running" if by_id[app["id"]]["running"] else "created")
    state["list"]["standby_services"] = [{"unit": i["id"], "name": i["name"], "order": i["order"], "enabled": False, "active": "active" if i["running"] else "inactive",
                                          "sub": "running" if i["running"] else "dead"} for i in res["items"] if i["kind"] == "service"]
    state["list"]["main_down"] = MAIN[res["main"]]
    state["list"]["reserve"] = reserve_status(res, now)


def witness_view(mode, main, now):
    """The real helper's judgement of a made-up answer, so the words cannot drift apart."""
    global _ROOT_HELPER
    if _ROOT_HELPER is None:
        spec = importlib.util.spec_from_file_location("kw_root_helper", os.path.join(os.path.dirname(HERE), "scripts", "machine-root.py"))
        _ROOT_HELPER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ROOT_HELPER)
    said = main if mode == "agree" else "down"
    reply = None if mode == "silent" else {"main": said, "network": True, "checked": int(now - 12), "since": int(now - 900)}
    return _ROOT_HELPER.witness_view({"name": "Raspberry Pi"}, reply, main)


def reserve_status(res, now):
    items = [{**i, "state": "unknown" if i["running"] is None else ("active" if i["kind"] == "service" else "running") if i["running"] else "inactive" if i["kind"] == "service" else "created"} for i in res["items"]]
    witness = witness_view(res["witness"], res["main"], now) if res.get("witness") else None
    ready = all(i["ready"] for i in items) and (not witness or witness["state"] == "ok")
    return {"configured": bool(items), "ready": ready if items else None, "witness": witness,
            "hold": res["hold"], "active": res["active"],
            "danger": res["main"] == "up" and not res["hold"] and any(i["running"] for i in items),
            "main": {"state": res["main"], "alive": {"up": True, "down": False}.get(res["main"]), "dead_since": res["dead_since"], "name": "" if res["main"] == "unset" else "Hovedserver",
                     "since": res["main_since"] if res["main"] in ("up", "down") else None,
                     "checked": None if res["main"] == "unset" else int(now - (1900 if res["main"] == "unknown" else 20))},
            "items": items, "run": {k: v for k, v in res["run"].items() if k != "t0"} if res["run"] else None,
            "testing": res["testing"], "history": res["history"][:20]}


def reserve_action(args, state):
    res, now = state["reserve"], time.time()
    busy = res["run"] and res["run"]["state"] == "running"
    no = lambda text: {"ok": False, "error": text}
    if not res["items"]:
        return no("Der er ikke sat nogen reserve op.")
    if args == ["takeover"]:
        if busy:
            return no("Reserven er allerede i gang med noget. Vent til det er færdigt.")
        if res["main"] == "up":
            return no("Hovedserveren kører, så reserven må ikke startes")
        if res["main"] == "unknown":
            return no("Det er ikke sikkert, at hovedserveren er nede (ingen ny besked), så reserven må ikke startes")
        res["testing"] = None
        reserve_begin(res, "takeover", now)
    elif args == ["giveback"]:
        if busy and res["run"]["what"] == "giveback":
            return no("Reserven er allerede i gang med noget. Vent til det er færdigt.")
        reserve_begin(res, "giveback", now)
    elif args in (["hold"], ["unhold"]):
        if args == ["hold"] and not any(i["running"] for i in res["items"]):
            return no("Der kører intet fra reserven, så der er ikke noget at beholde.")
        res["hold"] = {"at": int(now), "by": "web"} if args == ["hold"] else None
    elif args[:1] == ["test"] and len(args) == 2:
        item = next((i for i in res["items"] if i["id"] == args[1]), None)
        if not item or not item["can_test"]:
            return no(f"{item['name'] if item else args[1]} kan ikke prøves herfra.")
        if item["running"] or busy:
            return no(f"{item['name']} kører. Den kan først prøves, når den er stoppet.")
        if res["testing"]:
            return no("Der er allerede en prøve i gang.")
        res.update(testing=args[1], testing_t0=now)
    else:
        return no("Ukendt handling")
    reserve_tick(state, now)
    return {"ok": True, "started": True}


def demo_state(scene=None):
    now = time.time()
    scene = scene or os.environ.get("FAKE_SCENE") or "klar"
    if scene not in SCENES:
        raise SystemExit(f"FAKE_SCENE: {' | '.join(SCENES)}")
    app = lambda **kw: {"catalog": None, "mode": "always", "order": 10, "network": "bridge", "ports": [], "folders": [], "env": {}, "devices": [],
                        "state": "running", "status": "Up 3 hours", **kw}
    apps = [
        app(id="mosquitto", name="Mosquitto (MQTT)", image="eclipse-mosquitto:2", catalog="mosquitto", order=1,
            ports=[{"host": 1883, "container": 1883, "proto": "tcp"}], folders=[{"name": "data", "path": "/mosquitto/data", "ro": False}], size=18_000_000),
        app(id="zigbee2mqtt", name="Zigbee2MQTT", image="koenkk/zigbee2mqtt:2.1", catalog="zigbee2mqtt", order=2, web_port=8080,
            devices=["/dev/serial/by-id/usb-Example_Zigbee_Stick_0001-if00-port0"], env={"TZ": "Europe/Copenhagen", "ZIGBEE2MQTT_CONFIG_MQTT_PASSWORD": None}),
        app(id="node-red", name="Node-RED", image="nodered/node-red:4.0", catalog="node-red", web_port=1880, mode="manual", state="exited", status="Exited (0) 2 hours ago"),
        app(id="homeassistant", name="Home Assistant", image="ghcr.io/home-assistant/home-assistant:2026.12", catalog="homeassistant", mode="manual",
            network="host", web_port=8123, state="created", status="Created"),
        app(id="uptime", name="Uptime Kuma", image="louislam/uptime-kuma:1", web_port=3001, state="exited", status="Exited (1) 5 minutes ago"),
    ]
    reserve = demo_reserve(scene, now)
    image = {"mqtt-reserve": "eclipse-mosquitto:2", "zigbee-reserve": "koenkk/zigbee2mqtt:2.1"}
    apps += [app(id=i["id"], name=f"{i['name']} (reserve)", image=image[i["id"]], mode="standby", order=i["order"], state="created", status="created", running=False)
             for i in reserve["items"] if i["kind"] == "app"]
    items = [{"name": a["id"], "image": a["image"], "state": a["state"], "status": a["status"], "ports": [], "locked": False, "app": a["id"],
              "health": {"zigbee2mqtt": "healthy", "uptime": "unhealthy"}.get(a["id"]), "restarts": 3 if a["id"] == "uptime" else 0} for a in apps]
    items.append({"name": "aihub-reserve", "image": "aihub-reserve:latest", "state": "running", "status": "Up 2 days", "ports": [8561], "locked": True, "app": None, "running": True, "autostart": False})
    items.append({"name": "whoami", "image": "traefik/whoami:latest", "state": "exited", "ports": [], "locked": False, "app": None, "exit_code": 0, "autostart": False})
    items.append({"name": "Cloud-Mount", "image": "cloud-mount:0.10", "state": "running", "running": True, "started": "2026-12-25T21:14:00Z", "ports": [8585], "web_port": 8585,
                  "locked": False, "app": None, "autostart": True, "folders": [{"host": "/srv/cloud-mount/config", "path": "/config", "ro": False},
                                                                                {"host": "/mnt/cloud", "path": "/mnt/cloud", "ro": True}]})
    state = {
        "reserve": reserve,
        "list": {
            "ok": True, "version": 12, "allow_custom": True, "main_down": False,
            "docker": {"installed": True, "ok": True, "items": items},
            "apps": apps,
            "services": [
                {"unit": "docker.service", "name": "Docker", "stop": False, "active": "active", "sub": "running"},
                {"unit": "aihub-reserve.service", "name": "Reserve til hovedserveren", "stop": False, "active": "active", "sub": "running"},
                {"unit": "tailscaled.service", "name": "Tailscale", "stop": False, "active": "active", "sub": "running"},
                {"unit": "adfilter.service", "name": "DNS-filter", "stop": False, "active": "active", "sub": "running"},
                {"unit": "cups.service", "name": "Printer (CUPS)", "stop": True, "active": "inactive", "sub": "dead"},
            ],
            "standby": {"ok": True, "mode": "standby", "step": "Holder øje med hovedserveren", "ready": True, "online": True, "last_ok": now - 40, "error": None},
            "jobs": [
                {"id": "j-update-z2m", "app": "zigbee2mqtt", "what": "update", "state": "running", "step": "Henter den nye udgave (64 %)", "started": now - 20},
                {"id": "j-backup-mq", "app": "mosquitto", "what": "backup", "state": "ok", "step": "Færdig", "started": now - 3600, "finished": now - 3590},
                {"id": "j-update-uk", "app": "uptime", "what": "update", "state": "failed", "step": "Starter den nye udgave",
                 "error": "Den nye udgave stoppede efter 4 sekunder. Den gamle udgave er sat i gang igen.", "started": now - 600, "finished": now - 560},
            ],
            "disk": {"total": 240, "free": 151.4, "min_free": 5},
            "removed": [{"name": "grafana-20261201-1200", "app": "grafana", "time": now - 86400 * 20, "size": 412_000_000}],
        },
        "stats": {"mosquitto": {"cpu": "0.31%", "memory": "6.2MiB"}, "zigbee2mqtt": {"cpu": "2.40%", "memory": "148.5MiB"},
                  "aihub-reserve": {"cpu": "0.10%", "memory": "80MiB"}, "Cloud-Mount": {"cpu": "0.80%", "memory": "61.3MiB"}},
        "hardware": {
            "os": "Ubuntu 26.04 LTS", "kernel": "7.0.0-15-generic",
            "disks": [{"name": "nvme0n1", "type": "disk", "size": 256_060_514_304, "model": "Example NVMe 256GB", "tran": "nvme", "mountpoint": None,
                       "children": [{"name": "nvme0n1p1", "type": "part", "size": 1_127_219_200, "mountpoint": "/boot/efi"},
                                    {"name": "nvme0n1p2", "type": "part", "size": 254_931_000_000, "mountpoint": "/"}]},
                      {"name": "sda", "type": "disk", "size": 1_000_204_886_016, "model": "Example USB disk", "tran": "usb", "mountpoint": None,
                       "children": [{"name": "sda1", "type": "part", "size": 1_000_200_000_000, "mountpoint": "/srv/kiosk-apps/.backup"}]},
                      {"name": "loop0", "type": "loop", "size": 58_363_904, "mountpoint": "/snap/core/1"}],
            "usb_devices": ["Linux Foundation 2.0 root hub", "Example Touchscreen", "Example Zigbee Stick"],
            "usb": [{"path": "/dev/serial/by-id/usb-Example_Zigbee_Stick_0001-if00-port0", "name": "Zigbee-stick (eksempel)"},
                    {"path": "/dev/serial/by-id/usb-Example_Z-Wave_0002-if00", "name": "Z-Wave-stick (eksempel)"}],
            "ports": [{"port": 22, "proto": "tcp", "process": "sshd"}, {"port": 1883, "proto": "tcp", "process": "mosquitto"},
                      {"port": 8080, "proto": "tcp", "process": "zigbee2mqtt"}, {"port": 8443, "proto": "tcp", "process": "kiosk-webui"}],
        },
        "catalog": {"apps": [
            {"id": "mosquitto", "name": "Mosquitto (MQTT)", "description": "Postkasse for beskeder mellem smarthus-enheder.", "image": "eclipse-mosquitto:2",
             "ports": [{"host": 1883, "container": 1883, "proto": "tcp"}], "folders": [{"name": "data", "path": "/mosquitto/data"}]},
            {"id": "zigbee2mqtt", "name": "Zigbee2MQTT", "description": "Styrer Zigbee-pærer og -følere via en USB-stick.", "image": "koenkk/zigbee2mqtt:2.1",
             "web_port": 8080, "ports": [{"host": 8080, "container": 8080, "proto": "tcp"}], "folders": [{"name": "data", "path": "/app/data"}],
             "env": {"TZ": "Europe/Copenhagen"}},
            {"id": "homeassistant", "name": "Home Assistant", "description": "Smarthus-centralen. Kan stå klar som reserve.", "image": "ghcr.io/home-assistant/home-assistant:2026.12",
             "network": "host", "mode": "standby", "web_port": 8123, "folders": [{"name": "config", "path": "/config"}]},
            {"id": "node-red", "name": "Node-RED", "description": "Byg automatiseringer ved at trække klodser sammen.", "image": "nodered/node-red:4.0",
             "web_port": 1880, "ports": [{"host": 1880, "container": 1880, "proto": "tcp"}], "folders": [{"name": "data", "path": "/data"}]},
        ]},
        "app": {"zigbee2mqtt": {"id": "zigbee2mqtt", "name": "Zigbee2MQTT", "image": "koenkk/zigbee2mqtt:2.1", "catalog": "zigbee2mqtt", "mode": "always",
                                "network": "bridge", "ports": [{"host": 8080, "container": 8080, "proto": "tcp"}], "folders": [{"name": "data", "path": "/app/data", "ro": False}],
                                "env": {"TZ": "Europe/Copenhagen", "ZIGBEE2MQTT_CONFIG_MQTT_PASSWORD": None},
                                "devices": ["/dev/serial/by-id/usb-Example_Zigbee_Stick_0001-if00-port0"], "web_port": 8080}},
        "backups": [{"file": "20261225-0300.tar.gz", "size": 2_400_000}, {"file": "20261224-0300.tar.gz", "size": 2_350_000}],
        "log": "2026-12-26 09:12:01 Starting\n2026-12-26 09:12:02 Connected to MQTT\n<script>alert(1)</script> stays text\n",
        "user_units": {"kiosk-chrome.service": "active", "kiosk-webui.service": "active", "kiosk-health.service": "failed"},
        "refuse": {},
    }
    if scene == "ingenreserve":
        state["list"]["standby"] = None
    if scene == "ingendocker":
        state["list"].update(docker={"installed": False, "ok": False, "items": []}, apps=[], jobs=[], removed=[])
        reserve["items"] = [i for i in reserve["items"] if i["kind"] == "service"]
    return state


def load():
    path = os.environ.get("FAKE_MACHINE_STATE", "")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return demo_state()


def save(state):
    path = os.environ.get("FAKE_MACHINE_STATE", "")
    if path:
        with open(f"{path}.{os.getpid()}", "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        os.replace(f"{path}.{os.getpid()}", path)


def log_call(kind, args, data):
    path = os.environ.get("FAKE_MACHINE_CALLS", "")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": kind, "args": args, "stdin": data}) + "\n")


def helper(args, state):
    key = " ".join(args)
    if key in state.get("refuse", {}):
        return {"ok": False, "error": state["refuse"][key]}
    if args[:1] == ["reserve"] and args != ["reserve", "status"]:
        reply = reserve_action(args[1:], state)
        save(state)
        return reply
    if args in (["list"], ["reserve", "status"]):
        reserve_tick(state)
        save(state)
        return state["list"] if args == ["list"] else {"ok": True, **state["list"]["reserve"]}
    if args in (["stats"], ["hardware"], ["catalog"]):
        return {"ok": True, **state[args[0]]}
    if args[:2] == ["app", "get"]:
        found = state["app"].get(args[2])
        return {"ok": True, "app": found} if found else {"ok": False, "error": "Appen findes ikke"}
    if args[:2] == ["app", "backups"]:
        return {"ok": True, "backups": state["backups"]}
    if args[:1] == ["update"]:
        state["list"]["version"] = demo_state()["list"]["version"]
        save(state)
        return {"ok": True}
    if args[:1] == ["log"]:
        return {"ok": True, "log": state["log"]}
    if args[:1] == ["app"] and args[1] in ("install", "edit", "update", "backup", "restore"):
        return {"ok": True, "job": "j-" + args[1]}
    if args[:1] == ["app"] and args[1] in ("start", "stop", "restart"):
        for item in state["list"]["apps"]:
            if item["id"] == args[2]:
                item["state"] = "exited" if args[1] == "stop" else "running"
        for item in state["reserve"]["items"]:
            if item["id"] == args[2]:
                item["running"] = args[1] != "stop"
        save(state)
    if args[:1] == ["service"]:
        for item in state["reserve"]["items"]:
            if item["id"] == args[2]:
                item["running"] = args[1] != "stop"
        save(state)
    return {"ok": True}


def systemctl(args, state):
    units = state["user_units"]
    if args[:1] == ["show"]:
        names = [a for a in args[1:] if not a.startswith("--")]
        return "\n\n".join(f"LoadState=loaded\nActiveState={units.get(n, 'inactive')}\nSubState=running" for n in names) + "\n"
    return ""


def serve():
    home = tempfile.mkdtemp(prefix="warden-fake-")
    os.environ["HOME"] = home
    os.makedirs(os.path.join(home, "kiosk"))
    state = os.path.join(home, "machine-state.json")
    os.environ["FAKE_MACHINE_STATE"] = state
    with open(state, "w", encoding="utf-8") as fh:
        json.dump(demo_state(), fh)
    with open(os.path.join(home, "machine.json"), "w", encoding="utf-8") as fh:
        json.dump({"user_services": [{"unit": "kiosk-chrome.service", "name": "Browseren på skærmen"},
                                     {"unit": "kiosk-webui.service", "name": "Kiosk Warden (denne side)", "stop": True},
                                     {"unit": "kiosk-health.service", "name": "Sundhedstjek", "stop": True}],
                   "services": [{"unit": "adfilter.service", "web_port": 80}]}, fh)
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "webui"))
    import machine
    import server
    me = [sys.executable, os.path.abspath(__file__)]
    machine.HELPER, machine.SUDO, machine.CONFIG = os.path.abspath(__file__), [sys.executable], os.path.join(home, "machine.json")
    machine.SYSTEMCTL_USER, machine.JOURNALCTL_USER = me + ["systemctl-user"], me + ["journal"]
    if os.environ.get("FAKE_MACHINE_MISSING") or os.environ.get("FAKE_SCENE") == "ingenhjaelper":
        machine.HELPER = os.path.join(home, "missing")
    conf = server.read_conf()
    conf.update(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=server.hash_password("test1234"), UI_LANGUAGE=os.environ.get("FAKE_LANG", "da"))
    server.write_conf(conf)
    server.trigger_update_check = lambda: None
    server.run_bg = lambda *args: log_call("run_bg", list(args), None)  # never restart or power off the real machine
    import fake_kiosk
    fake_kiosk.install(home, server)
    httpd = server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8080"))), server.Handler)
    httpd.serve_forever()


def main():
    args = sys.argv[1:]
    if args == ["serve"]:
        return serve()
    data = sys.stdin.read() if not sys.stdin.isatty() else ""
    path = os.environ.get("FAKE_MACHINE_STATE", "")
    guard = open(path + ".lock", "w") if path else None  # a poll must not write back what a click just changed
    if guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
    state = load()
    if args[:1] == ["systemctl-user"]:
        log_call("systemctl", args[1:], None)
        sys.stdout.write(systemctl(args[1:], state))
        return 0
    if args[:1] == ["journal"]:
        log_call("journal", args[1:], None)
        sys.stdout.write("Dec 26 09:00:00 kiosk started\n")
        return 0
    log_call("helper", args, json.loads(data) if data.strip() else None)
    print("noise before the answer")
    print(json.dumps(helper(args, state)))
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
