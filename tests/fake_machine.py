#!/usr/bin/env python3
"""A stand-in for the root helper (kiosk-warden-machine), systemctl --user and journalctl --user, for tests and demos.

  fake_machine.py ARGS...                 answers like the helper; state in $FAKE_MACHINE_STATE (JSON), calls logged to $FAKE_MACHINE_CALLS
  fake_machine.py systemctl-user ARGS...  answers like systemctl --user
  fake_machine.py journal ARGS...         answers like journalctl --user
  fake_machine.py serve                   runs Kiosk Warden on 127.0.0.1:$PORT with this fake (login admin / test1234), for screenshots

Only example data; nothing here is a real machine.
"""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def demo_state():
    now = time.time()
    app = lambda **kw: {"catalog": None, "mode": "always", "order": 10, "network": "bridge", "ports": [], "folders": [], "env": {}, "devices": [],
                        "state": "running", "status": "Up 3 hours", **kw}
    apps = [
        app(id="mosquitto", name="Mosquitto (MQTT)", image="eclipse-mosquitto:2", catalog="mosquitto", order=1,
            ports=[{"host": 1883, "container": 1883, "proto": "tcp"}], folders=[{"name": "data", "path": "/mosquitto/data", "ro": False}], size=18_000_000),
        app(id="zigbee2mqtt", name="Zigbee2MQTT", image="koenkk/zigbee2mqtt:2.1", catalog="zigbee2mqtt", order=2, web_port=8080,
            devices=["/dev/serial/by-id/usb-Example_Zigbee_Stick_0001-if00-port0"], env={"TZ": "Europe/Copenhagen", "ZIGBEE2MQTT_CONFIG_MQTT_PASSWORD": None}),
        app(id="node-red", name="Node-RED", image="nodered/node-red:4.0", catalog="node-red", web_port=1880, mode="manual", state="exited", status="Exited (0) 2 hours ago"),
        app(id="homeassistant", name="Home Assistant", image="ghcr.io/home-assistant/home-assistant:2026.12", catalog="homeassistant", mode="standby",
            network="host", web_port=8123, state="created", status="Created"),
        app(id="uptime", name="Uptime Kuma", image="louislam/uptime-kuma:1", web_port=3001, state="exited", status="Exited (1) 5 minutes ago"),
    ]
    items = [{"name": a["id"], "image": a["image"], "state": a["state"], "status": a["status"], "ports": [], "locked": False, "app": a["id"]} for a in apps]
    items.append({"name": "aihub-reserve", "image": "aihub-reserve:latest", "state": "running", "status": "Up 2 days", "ports": [8561], "locked": True, "app": None, "running": True, "autostart": False})
    items.append({"name": "whoami", "image": "traefik/whoami:latest", "state": "exited", "ports": [], "locked": False, "app": None, "exit_code": 0, "autostart": False})
    items.append({"name": "Cloud-Mount", "image": "cloud-mount:0.10", "state": "running", "running": True, "started": "2026-12-25T21:14:00Z", "ports": [8585], "web_port": 8585,
                  "locked": False, "app": None, "autostart": True, "folders": [{"host": "/srv/cloud-mount/config", "path": "/config", "ro": False},
                                                                                {"host": "/mnt/cloud", "path": "/mnt/cloud", "ro": True}]})
    return {
        "list": {
            "ok": True, "version": 7, "allow_custom": True, "main_down": False,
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
            "disks": [{"name": "NVMe SSD", "mount": "/", "total": 240e9, "free": 151.4e9}, {"name": "USB-disk", "mount": "/srv/kiosk-apps/.backup", "total": 1e12, "free": 0.71e12}],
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


def load():
    path = os.environ.get("FAKE_MACHINE_STATE", "")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return demo_state()


def save(state):
    path = os.environ.get("FAKE_MACHINE_STATE", "")
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(state, fh)


def log_call(kind, args, data):
    path = os.environ.get("FAKE_MACHINE_CALLS", "")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": kind, "args": args, "stdin": data}) + "\n")


def helper(args, state):
    key = " ".join(args)
    if key in state.get("refuse", {}):
        return {"ok": False, "error": state["refuse"][key]}
    if args == ["list"]:
        return state["list"]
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
    if os.environ.get("FAKE_MACHINE_MISSING"):
        machine.HELPER = os.path.join(home, "missing")
    conf = server.read_conf()
    conf.update(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=server.hash_password("test1234"), UI_LANGUAGE=os.environ.get("FAKE_LANG", "da"))
    server.write_conf(conf)
    server.trigger_update_check = lambda: None
    httpd = server.ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8080"))), server.Handler)
    httpd.serve_forever()


def main():
    args = sys.argv[1:]
    if args == ["serve"]:
        return serve()
    state = load()
    data = sys.stdin.read() if not sys.stdin.isatty() else ""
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
