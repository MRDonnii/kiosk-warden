#!/usr/bin/python3 -I
"""Kiosk Warden "Maskinen", root part. helper-version: 1

setup-machine.sh installs this file as /usr/local/sbin/kiosk-warden-machine (owned by root) and lets the kiosk user run it
without a password. It is deliberately narrow, because the web UI must never become a way to run anything as root:

  list                                 containers, services and the optional AI CLI Hub standby, as JSON
  stats                                CPU and memory per container, as JSON
  docker  start|stop|restart NAME      a container that already exists and is not locked
  service start|stop|restart UNIT      only units named in /etc/kiosk-warden/machine.json (stop only with "stop": true)
  log docker|service NAME              the last lines of the log
  standby overtag|tilbage              asks the standby service to switch; it decides itself whether it can

Nothing can be created, removed or changed, no command goes through a shell, and the list of services belongs to root.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

CONFIG = "/etc/kiosk-warden/machine.json"
STANDBY = "/etc/aihub-reserve.json"
ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": "/root"}
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,120}\.service")
VERBS = ("start", "stop", "restart")
LOG_LINES = 200
LOG_BYTES = 200_000


class Refused(Exception):
    """The answer the web UI shows."""


def run(args, timeout=20):
    try:
        done = subprocess.run(args, env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, check=False)
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, "Svarede ikke i tide"
    return done.returncode, done.stdout.decode("utf-8", "replace")


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def configured(conf, key):
    """[(unit, name, may be stopped)] in the order of the file; anything malformed is left out."""
    rows = conf.get(key)
    if not isinstance(rows, list):
        return []
    return [(r["unit"], str(r.get("name") or r["unit"]), r.get("stop") is True)
            for r in rows if isinstance(r, dict) and isinstance(r.get("unit"), str) and UNIT.fullmatch(r["unit"])]


def locked(conf):
    rows = conf.get("locked_containers")
    return {str(name) for name in rows} if isinstance(rows, list) else set()


def containers(conf):
    code, out = run(["docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    if code == 127:
        return {"installed": False, "ok": False, "items": []}
    if code:
        return {"installed": True, "ok": False, "items": []}
    keep, items = locked(conf), []
    for line in out.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        name = str(row.get("Names", "")).split(",")[0]
        ports = sorted({int(p) for p in re.findall(r":(\d+)->", str(row.get("Ports", "")))})
        items.append({"name": name, "image": row.get("Image", ""), "state": row.get("State", ""), "status": row.get("Status", ""),
                      "ports": ports, "locked": name in keep})
    return {"installed": True, "ok": True, "items": sorted(items, key=lambda i: i["name"].lower())}


def services(conf):
    items = []
    for unit, name, stop in configured(conf, "services"):
        _, out = run(["systemctl", "show", unit, "--property=LoadState,ActiveState,SubState"])
        show = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        if show.get("LoadState") == "loaded":
            items.append({"unit": unit, "name": name, "stop": stop, "active": show.get("ActiveState", ""), "sub": show.get("SubState", "")})
    return items


def standby(path=None):
    """The AI CLI Hub standby, if this machine has one. Its token never leaves this process."""
    conf = read_json(STANDBY)
    if not conf.get("token"):
        return None
    url = f"http://127.0.0.1:{int(conf.get('port') or 8561)}/{path or 'state'}"
    ask = urllib.request.Request(url, method="POST" if path else "GET", data=b"" if path else None,
                                 headers={"Authorization": f"Bearer {conf['token']}"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(ask, timeout=8) as reply:
            data = json.load(reply)
    except (OSError, ValueError):
        return {"ok": False}
    return {"ok": True, **{k: data.get(k) for k in ("mode", "step", "name", "main", "last_ok", "ready", "pending", "error", "online")}}


def docker_action(conf, verb, name):
    if verb not in VERBS or not CONTAINER.fullmatch(name):
        raise Refused("Ukendt handling")
    found = {i["name"]: i for i in containers(conf)["items"]}
    if name not in found:
        raise Refused("Containeren findes ikke")
    if found[name]["locked"]:
        raise Refused("Containeren er låst, fordi en anden tjeneste styrer den")
    code, out = run(["docker", verb, name], timeout=170)
    if code:
        raise Refused((out.strip().splitlines() or ["Docker kunne ikke udføre det"])[-1][:300])


def service_action(conf, verb, unit):
    rule = {u: stop for u, _, stop in configured(conf, "services")}
    if verb not in VERBS or unit not in rule:
        raise Refused("Ukendt handling")
    if verb == "stop" and not rule[unit]:
        raise Refused("Tjenesten må ikke stoppes herfra")
    code, out = run(["systemctl", verb, unit], timeout=100)
    if code:
        raise Refused((out.strip().splitlines() or ["Tjenesten kunne ikke udføre det"])[-1][:300])


def log(conf, kind, name):
    if kind == "docker" and CONTAINER.fullmatch(name) and name in {i["name"] for i in containers(conf)["items"]}:
        out = run(["docker", "logs", "--tail", str(LOG_LINES), name])[1]
    elif kind == "service" and name in {u for u, _, _ in configured(conf, "services")}:
        out = run(["journalctl", "-u", name, "-n", str(LOG_LINES), "--no-pager", "-o", "short-iso"])[1]
    else:
        raise Refused("Loggen findes ikke")
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out)[-LOG_BYTES:]


def stats():
    code, out = run(["docker", "stats", "--no-stream", "--format", "{{json .}}"])
    rows = {}
    for line in out.splitlines() if not code else []:
        try:
            row = json.loads(line)
            rows[row["Name"]] = {"cpu": row.get("CPUPerc", ""), "memory": str(row.get("MemUsage", "")).split(" / ")[0]}
        except (ValueError, KeyError):
            continue
    return rows


def answer(args):
    conf = read_json(CONFIG)
    if args == ["list"]:
        return {"version": 1, "docker": containers(conf), "services": services(conf), "standby": standby(),
                "user_services": [{"unit": u, "name": n, "stop": s} for u, n, s in configured(conf, "user_services")]}
    if args == ["stats"]:
        return stats()
    if len(args) == 3 and args[0] == "docker":
        docker_action(conf, args[1], args[2])
        return {}
    if len(args) == 3 and args[0] == "service":
        service_action(conf, args[1], args[2])
        return {}
    if len(args) == 3 and args[0] == "log":
        return {"log": log(conf, args[1], args[2])}
    if len(args) == 2 and args[0] == "standby" and args[1] in ("overtag", "tilbage"):
        reply = standby(args[1])
        if not reply or not reply["ok"]:
            raise Refused("Reserven svarer ikke")
        return {}
    raise Refused("Ukendt handling")


def main():
    if os.geteuid() != 0:
        print("must run as root", file=sys.stderr)
        return 1
    try:
        print(json.dumps({"ok": True, **answer(sys.argv[1:])}))
        return 0
    except Refused as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 3


if __name__ == "__main__":
    sys.exit(main())
