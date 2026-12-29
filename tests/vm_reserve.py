#!/usr/bin/env python3
"""The root helper on a real Linux with systemd and Docker: install v7, update to the working tree like a real update,
set up a reserve and try it. NEVER on a real server: it is meant for a throw-away test machine.

    python3 tests/vm_reserve.py ["Ubuntu 24.04"]        (from the hub; needs the "testmaskine" command)

What was on the machine before is saved first and put back at the end. It reboots the test machine once. About 12 minutes.
It is not named test_*.py on purpose, so the unit tests never pick it up.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

OLD_COMMIT = "06c7986"  # v1.33.0, helper 7
NEW_VERSION = "1.34.0"
WORK = "/var/tmp/vmres"  # survives the reboot
HELPER = "/usr/local/sbin/kiosk-warden-machine"
CONF = "/etc/kiosk-warden/machine.json"
MAIN = "/run/kiosk-main-down.json"
HOME = "/home/kiosk"
SAVED = ["/etc/kiosk-warden", HELPER, "/etc/sudoers.d/kiosk-warden-machine", "/usr/local/share/kiosk-warden",
         "/var/lib/kiosk-warden", "/srv/kiosk-apps", "/etc/systemd/system/kiosk-warden-machine-recover.service", HOME]
UNITS = ["sbslow.service", "vmres-test.service"]
APPS = ["mosquitto", "web", "web2"]


# ------------------------------------------------------------------ on the host

def host(vm):
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def vm_do(command, seconds=600, check=True):
        done = subprocess.run(["testmaskine", "exec", vm, command, str(seconds)], text=True, capture_output=True,
                              timeout=seconds + 600)
        print(done.stdout + done.stderr, end="", flush=True)
        if check and done.returncode:
            raise SystemExit(f"Fejlede på testmaskinen: {command}")
        return done.returncode

    def phase(name, seconds=600, check=True):
        return vm_do(f"sudo python3 {WORK}/vm_reserve.py --inside {name}", seconds, check)

    with tempfile.TemporaryDirectory() as tmp:
        pack = os.path.join(tmp, "vmres.tar")
        with tarfile.open(pack, "w") as tar:
            def add(name, data):
                info = tarfile.TarInfo(name)
                info.size, info.mode = len(data), 0o644
                tar.addfile(info, io.BytesIO(data))

            def read(path):
                with open(os.path.join(repo, path), "rb") as fh:
                    return fh.read()

            for path in ("scripts/machine-root.py", "scripts/setup-machine.sh", "catalog/apps.json"):
                flat = path if path.startswith("catalog") else path.split("/")[1]
                add(f"old/{flat}", subprocess.check_output(["git", "-C", repo, "show", f"{OLD_COMMIT}:{path}"]))
                add(f"release/v{NEW_VERSION}/{path}", read(path))
            for name in os.listdir(os.path.join(repo, "webui")):
                if name.endswith(".py"):
                    add(f"webui/{name}", read(f"webui/{name}"))
            add("vm_reserve.py", read("tests/vm_reserve.py"))
        subprocess.run(["testmaskine", "put", vm, pack, "/tmp/vmres.tar"], check=True)
    vm_do(f"sudo mkdir -p {WORK} && sudo tar -C {WORK} -xf /tmp/vmres.tar && rm /tmp/vmres.tar")
    phase("save")
    try:
        phase("run", 1800, check=False)
        boot_id = lambda: subprocess.run(["testmaskine", "exec", vm, "cat /proc/sys/kernel/random/boot_id", "20"], text=True,
                                         capture_output=True, timeout=600).stdout.strip().splitlines()[-1:]
        before = boot_id()
        vm_do("sudo systemd-run --quiet --on-active=2 systemctl reboot", 60)
        for _ in range(60):
            time.sleep(10)
            now = boot_id()
            if now and now != before and len(now[0]) == 36:
                break
        else:
            raise SystemExit("Testmaskinen kom ikke op igen")
        phase("boot", check=False)
    finally:
        phase("restore")


# ------------------------------------------------------------------ inside the test machine, as root

def sh(*args, data=None, env=None, timeout=600):
    return subprocess.run(args, input=data, text=True, capture_output=True, env=env, timeout=timeout)


ROOT_ENV = {k: v for k, v in os.environ.items() if not k.startswith("SUDO_")}


def reply(done):
    for line in reversed(done.stdout.splitlines()):
        try:
            found = json.loads(line)
        except ValueError:
            continue
        if isinstance(found, dict):
            return found
    return {"ok": False, "error": (done.stderr or done.stdout).strip()[-300:], "code": done.returncode}


def web(*args, data=None):
    """As the web page does it: the kiosk user through sudo."""
    return reply(sh("runuser", "-u", "kiosk", "--", "sudo", "-n", HELPER, *args, data=json.dumps(data) if data else None))


def root(*args):
    return reply(sh(HELPER, *args, env=ROOT_ENV))


def check(name, good, got=""):
    results = os.path.join(WORK, "results.json")
    with open(results, encoding="utf-8") as fh:
        rows = json.load(fh)
    rows.append([name, bool(good), "" if good else str(got)[:600]])
    write(results, json.dumps(rows))
    print(("ok   " if good else "FEJL ") + name + ("" if good else f"  -> {str(got)[:400]}"), flush=True)
    return good


def write(path, text, mode=0o644, owner=None):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, mode)
    if owner:
        shutil.chown(path, owner, owner)


def setmain(state):
    if state == "unknown":
        write(MAIN, json.dumps({"down": True, "checked": int(time.time()) - 900, "main": "Hovedserver"}))
    else:
        write(MAIN, json.dumps({"down": state == "down", "checked": int(time.time()), "since": int(time.time()) - 100, "main": "Hovedserver"}))


def copy_status(name, age=60, state="ok", usable=True):
    now = int(time.time())
    write(f"{HOME}/st-{name}.json", json.dumps({"v": 1, "state": state, "at": now, "ok_at": now - age if usable else 0, "text": "proeve"}),
          owner="kiosk")


def slow(start=1, stop=2, die=""):
    write(f"{WORK}/slow.cfg", f"START={start}\nSTOP={stop}\nDIE={die}\n")


def status():
    return web("reserve", "status")


def item(state, name):
    return next(i for i in state.get("items", []) if i["id"] == name)


def codes(state, name):
    return [p["code"] for p in item(state, name)["problems"]]


def steps(state):
    return {s["id"]: s["state"] for s in (state.get("run") or {}).get("steps", [])}


def wait(until, seconds=240):
    end = time.monotonic() + seconds
    while True:
        state = status()
        if until(state) or time.monotonic() > end:
            return state
        time.sleep(2)


def finished():
    return wait(lambda s: (s.get("run") or {}).get("state") not in (None, "running"))


def running():
    out = sh("docker", "ps", "--format", "{{.Names}}").stdout.split()
    if sh("systemctl", "is-active", "sbslow.service").stdout.strip() in ("active", "activating", "deactivating"):
        out.append("sbslow.service")
    return set(out)


ALL = {"mosquitto", "web2", "sbslow.service", "web"}


def takeover():
    started = web("reserve", "takeover")
    return finished() if started.get("ok") else {"run": {"state": "refused", "error": started.get("error")}}


def giveback():
    started = web("reserve", "giveback")
    return finished() if started.get("ok") else {"run": {"state": "refused", "error": started.get("error")}}


def mode_of(path):
    return oct(os.stat(path).st_mode & 0o777)


def job(jid):
    for _ in range(300):
        found = next((j for j in web("list").get("jobs", []) if j["id"] == jid), None)
        if found and found["state"] not in ("queued", "running"):
            return found
        time.sleep(2)
    return {"state": "timeout"}


def save():
    before = os.path.join(WORK, "before.tar")
    if os.path.exists(before):
        raise SystemExit(f"{before} findes allerede fra en afbrudt kørsel: kør --inside restore først")
    found = [p for p in SAVED if os.path.lexists(p)]
    with tarfile.open(before + ".tmp", "w") as tar:
        for path in found:
            tar.add(path)
    info = {"paths": found, "images": sh("docker", "images", "-q", "--no-trunc").stdout.split(),
            "networks": sh("docker", "network", "ls", "--format", "{{.Name}}").stdout.split(),
            "recover": sh("systemctl", "is-enabled", "kiosk-warden-machine-recover.service").stdout.strip() == "enabled",
            "main": os.path.exists(MAIN)}
    write(os.path.join(WORK, "before.json"), json.dumps(info))
    os.rename(before + ".tmp", before)
    write(os.path.join(WORK, "results.json"), "[]")
    os.sync()  # the backup must survive if the test machine dies


def restore():
    with open(os.path.join(WORK, "results.json"), encoding="utf-8") as fh:
        rows = json.load(fh)
    failed = [f"{name} -> {got}" for name, good, got in rows if not good]
    print(f"\n{len(rows) - len(failed)} af {len(rows)} bestod" + (". Fejlede:\n" + "\n".join(failed) if failed else ""))
    with open(os.path.join(WORK, "before.json"), encoding="utf-8") as fh:
        info = json.load(fh)
    sh("systemctl", "stop", "vmres-main.service", "vmres-main2.service")
    for unit in UNITS:
        sh("systemctl", "disable", "--now", unit)
        if os.path.exists(f"/etc/systemd/system/{unit}"):
            os.unlink(f"/etc/systemd/system/{unit}")
    if os.path.exists("/usr/local/sbin/vmres-slow"):
        os.unlink("/usr/local/sbin/vmres-slow")
    sh("docker", "rm", "-f", *APPS)
    if "kiosk-apps" not in info["networks"]:
        sh("docker", "network", "rm", "kiosk-apps")
    for image in set(sh("docker", "images", "-q", "--no-trunc").stdout.split()) - set(info["images"]):
        sh("docker", "rmi", "-f", image)
    sh("systemctl", "disable", "kiosk-warden-machine-recover.service")
    for path in SAVED:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.unlink(path)
    with tarfile.open(os.path.join(WORK, "before.tar")) as tar:
        tar.extractall("/", filter="fully_trusted")  # our own backup of this machine
    sh("systemctl", "daemon-reload")
    if info["recover"]:
        sh("systemctl", "enable", "kiosk-warden-machine-recover.service")
    if not info["main"] and os.path.exists(MAIN):
        os.unlink(MAIN)
    shutil.rmtree(WORK)
    print("Testmaskinen er sat tilbage.")


def run():
    # ---- start from nothing, install v7
    for path in SAVED[:-1]:
        if os.path.isdir(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.unlink(path)
    sh("docker", "rm", "-f", *APPS)
    os.makedirs(f"{HOME}/kiosk", exist_ok=True)
    shutil.copytree(f"{WORK}/webui", f"{HOME}/kiosk/webui", dirs_exist_ok=True)
    sh("chown", "-R", "kiosk:kiosk", HOME)
    done = sh("bash", f"{WORK}/old/setup-machine.sh", env={**ROOT_ENV, "SUDO_USER": "kiosk"})
    check("v7: opsætningen kører", done.returncode == 0, done.stderr)
    check("v7: hjælperen er version 7", web("list").get("version") == 7, web("list"))
    for spec in ({"catalog": "mosquitto", "mode": "standby"},
                 {"id": "web", "image": "nginx:alpine", "ports": [{"host": 8088, "container": 80}]},
                 {"id": "web2", "image": "nginx:alpine", "mode": "standby", "order": 20, "ports": [{"host": 8089, "container": 80}]}):
        made = web("app", "install", data=spec)
        state = job(made["job"]) if made.get("ok") else made
        check(f"v7: installer {spec.get('id') or spec['catalog']}", state.get("state") == "ok", state)
    print("     /etc/kiosk-warden efter app-installation på v7:", mode_of("/etc/kiosk-warden"))

    def snapshot():
        with open(CONF, encoding="utf-8") as fh:
            conf = fh.read()
        return {"apps": {a: web("app", "get", a).get("app", {}).get("image") for a in APPS}, "conf": conf,
                "containers": sh("docker", "ps", "-a", "--no-trunc", "--format", "{{.Names}} {{.ID}} {{.State}}").stdout,
                "data": sh("find", "/srv/kiosk-apps", "-printf", "%p %m %u\\n").stdout}

    # ---- update the way a real one happens: the page sees an old helper and lets it fetch the new release
    before = snapshot()
    with open(HELPER, encoding="utf-8") as fh:
        source = fh.read()
    write(HELPER, source.replace("https://raw.githubusercontent.com/MRDonnii/kiosk-warden/refs/tags/v{}/",
                                 f"file://{WORK}/release/v{{}}/"), 0o755)  # only the address of the release differs
    write(f"{HOME}/kiosk/version", NEW_VERSION + "\n", owner="kiosk")
    page = ("import sys,time,json; sys.path.insert(0,'/home/kiosk/kiosk/webui'); import machine\n"
            "for i in range(60):\n"
            "    r=machine.overview()\n"
            "    if r.get('ok') or r.get('reason'): break\n"
            "    time.sleep(2)\n"
            "print(json.dumps(r))")
    seen = reply(sh("runuser", "-u", "kiosk", "--", "python3", "-B", "-c", page))
    check("opdatering: siden får hjælperen til at hente v10 selv", seen.get("ok") and seen.get("version") == 10, seen)
    after = snapshot()
    for key, name in (("apps", "apps"), ("conf", "machine.json"), ("containers", "containere"), ("data", "data")):
        check(f"opdatering: {name} er uændret", before[key] == after[key], (before[key], after[key]))
    check("opdatering: /etc/kiosk-warden er 0755", mode_of("/etc/kiosk-warden") == "0o755", mode_of("/etc/kiosk-warden"))
    made = web("app", "install", data={"id": "web3", "image": "nginx:alpine", "mode": "manual"})
    check("v8: installer en app", made.get("ok") and job(made["job"])["state"] == "ok", made)
    check("v8: /etc/kiosk-warden er stadig 0755 efter app-installation", mode_of("/etc/kiosk-warden") == "0o755", mode_of("/etc/kiosk-warden"))
    web("app", "remove", "web3")

    # ---- the reserve
    write("/usr/local/sbin/vmres-slow", f"""#!/bin/bash
. {WORK}/slow.cfg
P=
trap '. {WORK}/slow.cfg; sleep $STOP; [[ $P ]] && kill $P; exit 0' TERM
if [[ $DIE ]]; then sleep 4; exit 1; fi
sleep $START & wait $!
python3 -m http.server 18123 --bind 127.0.0.1 --directory /usr/share/doc/bash >/dev/null 2>&1 & P=$!
wait $P
""", 0o755)
    slow()
    write("/etc/systemd/system/sbslow.service", "[Unit]\nDescription=slow\n[Service]\nExecStart=/usr/local/sbin/vmres-slow\n"
          "KillMode=mixed\nTimeoutStopSec=200\n[Install]\nWantedBy=multi-user.target\n")
    write("/etc/systemd/system/vmres-test.service", f"[Service]\nType=oneshot\nUser=kiosk\nExecStart=/usr/bin/test ! -e {WORK}/testfail\n")
    sh("systemctl", "daemon-reload")
    with open(CONF, encoding="utf-8") as fh:
        conf = json.load(fh)
    conf.update(main_down_file=MAIN, standby_services=[{"unit": "sbslow.service", "name": "Langsom", "order": 15}], reserve={
        "mosquitto": {"copy_file": f"{HOME}/st-mosquitto.json", "copy_max_hours": 2, "main_address": "127.0.0.1:18883", "ready_seconds": 8},
        "web2": {"copy_file": f"{HOME}/st-web2.json", "copy_max_hours": 2, "ready_seconds": 5},
        "sbslow.service": {"copy_file": f"{HOME}/st-sbslow.json", "main_address": "127.0.0.1:18884", "ready_address": "127.0.0.1:18123",
                           "ready_seconds": 60, "test_unit": "vmres-test.service", "path": "/srv"}})
    write(CONF, json.dumps(conf, indent=2))
    names = ("mosquitto", "sbslow.service", "web2")
    for name in ("mosquitto", "web2", "sbslow"):
        copy_status(name)

    # status in the four states of the main server
    for state in ("down", "up", "unknown"):
        setmain(state)
        now = status()
        check(f"status {state}: alle tre klar, ingen fare", now.get("main", {}).get("state") == state and now.get("ready") is True
              and now.get("danger") is False and [i["id"] for i in now["items"]] == list(names), now)
        if state != "down":
            refused = web("reserve", "takeover")
            direct = web("apps", "standby", "start")
            check(f"{state}: overtagelse afvises", not refused["ok"] and not direct["ok"] and running() == {"web"}, (refused, direct, running()))
    write(CONF, json.dumps({**conf, "main_down_file": ""}))
    now = status()
    check("status unset", now["main"]["state"] == "unset" and now["danger"] is False, now.get("main"))
    write(CONF, json.dumps(conf))
    setmain("down")

    # no, unusable and old copy
    os.unlink(f"{HOME}/st-mosquitto.json")
    copy_status("web2", usable=False)
    copy_status("sbslow", age=40 * 3600)
    now = status()
    check("kopi mangler / ubrugelig / gammel vises", "copy_unreadable" in codes(now, "mosquitto") and "no_copy" in codes(now, "web2")
          and "copy_old" in codes(now, "sbslow.service") and now["ready"] is False, [i["problems"] for i in now["items"]])
    now = takeover()
    check("uden kopi startes tingen ikke, en gammel kopi må", steps(now) == {"main": "ok", "mosquitto": "failed",
          "sbslow.service": "ok", "web2": "failed"} and running() == {"web", "sbslow.service"}, (now["run"], running()))
    now = giveback()
    check("giv tilbage efter delvis overtagelse", now["run"]["state"] == "ok" and running() == {"web"}, (now["run"], running()))
    for name in ("mosquitto", "web2", "sbslow"):
        copy_status(name)

    # take over, main server returns afterwards, give back with a slow stop
    now = takeover()
    check("overtag: alle tre kører", now["run"]["state"] == "ok" and running() == ALL, (now["run"], running()))
    check("overtag igen: kørende ting er grønne med det samme", takeover()["run"]["state"] == "ok", status()["run"])
    setmain("up")
    now = status()
    check("hovedserver tilbage mens reserven kører = fare", now["danger"] is True, now)
    setmain("down")
    slow(stop=120)
    sh("systemctl", "restart", "sbslow.service")  # so it reads the new stop time in its trap
    time.sleep(3)
    setmain("up")
    began = time.monotonic()
    web("reserve", "giveback")
    time.sleep(105)
    now = status()
    check("langsomt stop: stadig i gang efter 105 s", now["run"]["state"] == "running" and item(now, "sbslow.service")["running"], now["run"])
    now = finished()
    seconds = time.monotonic() - began
    check("giv tilbage med 120 s stop lykkes", now["run"]["state"] == "ok" and seconds >= 118 and running() == {"web"}
          and steps(now).get("clear") == "ok" and steps(now).get("main") == "ok" and now["danger"] is False, (seconds, now["run"], running()))

    # main server comes back in the middle
    setmain("down")
    slow(start=20)
    web("reserve", "takeover")
    wait(lambda s: steps(s).get("sbslow.service") == "running", 60)
    time.sleep(3)
    setmain("up")
    now = finished()
    check("hovedserver vender tilbage midt i: resten startes ikke", now["run"]["state"] == "failed" and steps(now).get("web2") == "waiting"
          and "web2" not in running() and "Hovedserveren svarer igen" in now["run"]["error"] and now["danger"], (now["run"], running()))
    slow()
    now = giveback()
    check("giv tilbage derefter", now["run"]["state"] == "ok" and running() == {"web"}, (now["run"], running()))

    # things that die after the start
    setmain("down")
    slow(die="1")
    write("/srv/kiosk-apps/mosquitto/config/vmres.keep", "")
    broken = "/srv/kiosk-apps/mosquitto/config/mosquitto.conf"
    with open(broken, encoding="utf-8") as fh:
        good = fh.read()
    write(broken, "this_is_not_a_setting 1\n")
    now = takeover()
    errors = {s["id"]: s["text"] for s in now["run"].get("steps", [])}
    check("app og tjeneste der dør efter start er fejl, resten starter", now["run"]["state"] == "failed" and steps(now) ==
          {"main": "ok", "mosquitto": "failed", "sbslow.service": "failed", "web2": "ok"} and "stoppede igen" in errors["mosquitto"]
          and "stoppede igen" in errors["sbslow.service"] and now["run"]["error"].startswith("1 af 3"), now["run"])
    write(broken, good)
    os.unlink("/srv/kiosk-apps/mosquitto/config/vmres.keep")
    slow()
    giveback()
    check("alt stoppet efter døde ting", running() == {"web"}, running())

    # the main server's own copy still answers
    for unit, port in (("vmres-main", 18883), ("vmres-main2", 18884)):
        sh("systemd-run", "--quiet", "--collect", f"--unit={unit}", "python3", "-m", "http.server", str(port), "--bind", "127.0.0.1")
    time.sleep(2)
    now = takeover()
    check("main_address svarer: startes ikke", steps(now) == {"main": "ok", "mosquitto": "failed", "sbslow.service": "failed", "web2": "ok"}
          and running() == {"web", "web2"}, (now["run"], running()))
    forced = root("apps", "standby", "start", "--uanset")
    single = web("app", "start", "mosquitto")
    service = web("service", "start", "sbslow.service")
    check("main_address: heller ikke med --uanset, app start eller service start", [f["id"] for f in forced.get("failed", [])] ==
          ["mosquitto", "sbslow.service"] and not single["ok"] and not service["ok"] and running() == {"web", "web2"}, (forced, single, service))
    sh("systemctl", "stop", "vmres-main.service", "vmres-main2.service")
    giveback()

    # give back in the middle of a takeover
    slow(start=45)
    web("reserve", "takeover")
    wait(lambda s: steps(s).get("sbslow.service") == "running", 60)
    time.sleep(3)
    again = web("reserve", "takeover")
    check("to overtagelser samtidig: den anden afvises", not again["ok"], again)
    now = giveback()
    time.sleep(5)
    check("giv tilbage midt i overtagelse", now["run"]["what"] == "giveback" and now["run"]["state"] == "ok" and running() == {"web"}
          and sh("systemctl", "is-active", "kiosk-warden-reserve-takeover.service").stdout.strip() != "active",
          (now["run"], running()))
    slow()

    # test
    started = web("reserve", "test", "sbslow.service")
    now = wait(lambda s: not s.get("testing") and (item(s, "sbslow.service")["test"] or {}).get("source") == "test", 60)
    test = item(now, "sbslow.service")["test"] or {}
    check("prøv: lykket prøve gemmes", started.get("ok") and test.get("ok") and test.get("source") == "test", (started, test))
    write(f"{WORK}/testfail", "")
    web("reserve", "test", "sbslow.service")
    now = wait(lambda s: not s.get("testing") and not (item(s, "sbslow.service")["test"] or {"ok": True})["ok"], 60)
    check("prøv: fejlet prøve vises", "test_failed" in codes(now, "sbslow.service"), item(now, "sbslow.service"))
    os.unlink(f"{WORK}/testfail")
    log = web("log", "service", "vmres-test.service")
    check("prøv: log kan læses", log.get("ok"), log)
    check("prøv: ting uden test_unit afvises", not web("reserve", "test", "mosquitto")["ok"])

    # the command line's way
    started = web("apps", "standby", "start")
    check("apps standby start", started.get("done") == list(names) and running() == ALL, started)
    check("prøv: afvises mens tingen kører", not web("reserve", "test", "sbslow.service")["ok"])
    stopped = web("apps", "standby", "stop")
    check("apps standby stop", stopped.get("done") == list(names)[::-1] and running() == {"web"}, stopped)

    # the sudo rule
    def kiosk(*args):
        return sh("runuser", "-u", "kiosk", "--", *args)

    rules = kiosk("sudo", "-n", "-l").stdout
    check("sudo: kun den ene regel", rules.split("may run the following commands")[-1].split("\n", 1)[1].split() ==
          ["(root)", "NOPASSWD:", HELPER], rules)
    for args in (["id"], ["/usr/bin/python3", HELPER, "list"], ["bash", "-c", "id"], ["-u", "nobody", HELPER, "list"],
                 ["PYTHONPATH=/tmp", HELPER, "list"], ["-E", HELPER, "list"], ["docker", "ps"], ["systemctl", "start", "sbslow.service"]):
        done = kiosk("sudo", "-n", *args)
        check(f"sudo afviser: {' '.join(args)}", done.returncode != 0 and '"ok": true' not in done.stdout, done.stdout)
    setmain("up")
    for args in (["recover", "--boot"], ["apps", "standby", "start", "--uanset"], ["reserve", "run", "takeover"],
                 ["apps", "standby", "start"], ["app", "start", "mosquitto"], ["service", "start", "sbslow.service"],
                 ["service", "enable", "sbslow.service"], ["reserve", "run", "test", "mosquitto"], ["update", "0.0.1"]):
        got = web(*args)
        check(f"hjælperen afviser: {' '.join(args)}", got.get("ok") is False and running() == {"web"}, got)
    for path in (CONF, HELPER, "/etc/sudoers.d/kiosk-warden-machine", "/etc/kiosk-warden", "/usr/local/share/kiosk-warden/apps.json"):
        check(f"kiosk-brugeren kan ikke skrive i {path}", kiosk("test", "-w", path).returncode != 0)

    # reboot in the middle of a takeover, with two things already running and the service enabled by somebody
    setmain("down")
    sh("systemctl", "enable", "sbslow.service")
    started = web("apps", "standby", "start")
    check("før genstart: alt kører", running() == ALL, (started, running()))
    web("service", "stop", "sbslow.service")
    time.sleep(8)
    slow(start=600)
    web("reserve", "takeover")
    wait(lambda s: steps(s).get("sbslow.service") == "running", 60)
    time.sleep(2)
    check("før genstart: midt i overtagelse", status()["run"]["state"] == "running" and running() >= {"mosquitto", "sbslow.service"},
          (status()["run"], running()))


def boot():
    for _ in range(60):
        if sh("systemctl", "is-active", "kiosk-warden-machine-recover.service").stdout.strip() in ("active", "failed") and \
                "web" in running():
            break
        time.sleep(2)
    time.sleep(10)
    check("efter genstart: oprydningen kørte", sh("systemctl", "is-active", "kiosk-warden-machine-recover.service").stdout.strip() == "active")
    check("efter genstart: kun den almindelige app kører", running() == {"web"}, running())
    check("efter genstart: reservetjenesten er slået fra", sh("systemctl", "is-enabled", "sbslow.service").stdout.strip() == "disabled")
    now = status()
    check("efter genstart: hovedserver ukendt, kørslen står som afbrudt", now["main"]["state"] == "unknown" and
          now["run"]["state"] == "interrupted" and now["danger"] is False, now)
    check("efter genstart: /etc/kiosk-warden er 0755", mode_of("/etc/kiosk-warden") == "0o755")
    slow()
    setmain("down")
    now = takeover()
    check("efter genstart: overtag virker igen", now["run"]["state"] == "ok" and running() == ALL, (now["run"], running()))
    giveback()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        {"save": save, "run": run, "boot": boot, "restore": restore}[sys.argv[2]]()
    else:
        host(sys.argv[1] if len(sys.argv) > 1 else "Ubuntu 24.04")
