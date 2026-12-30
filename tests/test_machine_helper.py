"""The root helper behind the page "Server", run against a fake docker, systemctl and systemd-run in a temporary folder.

Every test tries one way to get out of the box the web page is in: names that look like flags, "..", symlinks in data
folders, NUL and line breaks in env, locked containers, a foreign container with the app's name, images on keep_images,
two jobs at once and a power cut in the middle of an update.
"""
import fcntl
import gzip
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "scripts" / "machine-root.py"
CATALOG = ROOT / "catalog" / "apps.json"
SECRET_WORDS = re.compile(r"PASS|TOKEN|SECRET|KEY", re.I)

FAKE_DOCKER = r'''
import fcntl, hashlib, json, os, sys, time
FAKE = os.environ["FAKE"]
args = sys.argv[1:]
with open(os.path.join(FAKE, "calls.jsonl"), "a") as fh:
    fh.write(json.dumps(["docker"] + args) + "\n")
lock = open(os.path.join(FAKE, "docker.lock"), "w")
fcntl.flock(lock, fcntl.LOCK_EX)
path = os.path.join(FAKE, "docker.json")
st = json.load(open(path)) if os.path.exists(path) else {}
for key, empty in (("containers", []), ("images", {}), ("networks", []), ("registry", {}), ("crash", [])):
    st.setdefault(key, empty)

def save():
    json.dump(st, open(path + ".tmp", "w")); os.replace(path + ".tmp", path)

def fail(msg, code=1):
    save(); print(msg, file=sys.stderr); sys.exit(code)

def find(ref):
    for c in st["containers"]:
        if c["Id"] == ref or c["Name"] == "/" + ref:
            return c
    return None

if os.path.exists(os.path.join(FAKE, "docker-dead")):
    print("Cannot connect to the Docker daemon", file=sys.stderr); sys.exit(1)

def kill(verb, name):
    if st.get("dead_on") == f"{verb}:{name}":  # Docker stops answering from here on
        st.pop("dead_on"); open(os.path.join(FAKE, "docker-dead"), "w").close()
        fail("Cannot connect to the Docker daemon")
    if st.get("kill_on") == f"{verb}:{name}":
        st.pop("kill_on"); save()
        os.kill(os.getppid(), 9); sys.exit(137)

def image(ref):
    for iid, img in st["images"].items():
        if ref == iid or ref in img["RepoTags"]:
            return iid, img
    return None, None

def busy_port(c):
    mine = {p for p in c["Ports"]}
    for o in st["containers"]:
        if o is not c and o["State"]["Running"] and mine & set(o["Ports"]):
            return True
    return False

cmd = args[0] if args else ""
if cmd == "ps":
    print("\n".join(c["Id"] for c in st["containers"]))
elif cmd == "inspect":
    ids = [a for a in args[1:] if not a.startswith("--") and a != "container"]
    if st.get("inspect_fail"):
        st["inspect_fail"] -= 1
        print("[]"); fail("Error: No such object")
    found = [find(i) for i in ids]
    print(json.dumps([f for f in found if f]))
    if not all(found):
        fail("Error: No such object")
elif cmd == "info":
    print(FAKE)
elif cmd == "image" and args[1] == "inspect":
    iid, img = image(args[2])
    if not iid:
        fail("Error: No such image")
    print(json.dumps([{"Id": iid, "RepoTags": img["RepoTags"], "Size": 1000}]))
elif cmd == "image" and args[1] == "rm":
    iid, img = image(args[2])
    if not iid:
        fail("No such image")
    if any(c["Image"] == iid for c in st["containers"]):
        fail("image is being used by a container")
    if args[2] == iid and len(img["RepoTags"]) > 1:
        fail("Error: conflict: unable to delete " + iid[7:19] + " (must be forced) - image is referenced in multiple repositories")
    del st["images"][iid]
elif cmd == "pull":
    ref = args[1]
    if ref in st.get("pull_fail", []):
        fail("Error response from daemon: pull failed")
    save(); lock.close()
    time.sleep(st.get("pull_delay", 0))
    lock = open(os.path.join(FAKE, "docker.lock"), "w"); fcntl.flock(lock, fcntl.LOCK_EX)
    st = json.load(open(path))
    iid = st["registry"].get(ref) or "sha256:" + hashlib.sha256(ref.encode()).hexdigest()
    for img in st["images"].values():
        if ref in img["RepoTags"]:
            img["RepoTags"].remove(ref)
    st["images"].setdefault(iid, {"RepoTags": []})["RepoTags"].append(ref)
    print("pulled " + ref)
elif cmd == "create":
    opts = {"--name", "--label", "--security-opt", "--log-driver", "--log-opt", "--restart", "--network", "--cap-drop",
            "--publish", "--mount", "--device", "--memory", "--user", "--env-file"}
    got, rest, i = [], [], 1
    while i < len(args):
        if args[i] in opts:
            got.append((args[i], args[i + 1])); i += 2
        elif args[i].startswith("-"):
            fail("unknown flag: " + args[i], 125)
        else:
            rest.append(args[i]); i += 1
    if len(rest) != 1:
        fail("expected one image", 125)
    name = dict(got)["--name"]
    kill("create", name)
    if find(name):
        fail("Conflict. The container name is already in use")
    iid, img = image(rest[0])
    if not iid:
        fail("No such image: " + rest[0])
    envfile = dict(got)["--env-file"]
    env = open(envfile).read().splitlines()
    labels = dict(v.split("=", 1) for k, v in got if k == "--label")
    ports = [f"{v.split(':')[0]}/{v.rsplit('/', 1)[1]}" for k, v in got if k == "--publish"]
    c = {"Id": hashlib.sha256((name + str(time.time()) + str(len(st["containers"]))).encode()).hexdigest(),
         "Name": "/" + name, "Image": iid, "Config": {"Image": rest[0], "Labels": labels, "Env": env},
         "State": {"Status": "created", "Running": False, "StartedAt": ""}, "RestartCount": 0, "Ports": ports,
         "HostConfig": {"PortBindings": {p.split("/")[0] + "/" + p.split("/")[1]: [{"HostPort": p.split("/")[0]}] for p in ports}},
         "Args": args, "EnvFileMode": oct(os.stat(envfile).st_mode & 0o777)}
    st["containers"].append(c)
    print(c["Id"])
elif cmd in ("start", "restart"):
    c = find(args[1])
    if not c:
        fail("No such container")
    kill("start", c["Name"][1:])
    if busy_port(c):
        fail("port is already allocated")
    crashed = c["Image"] in st["crash"]
    c["State"] = {"Status": "exited" if crashed else "running", "Running": not crashed, "StartedAt": "now"}
elif cmd == "stop":
    c = find(args[1])
    if not c:
        fail("No such container")
    c["State"] = {"Status": "exited", "Running": False, "StartedAt": ""}
elif cmd == "update":
    c = find(args[-1])
    if not c or args[1] != "--restart":
        fail("No such container")
    c["HostConfig"] = {**c.get("HostConfig", {}), "RestartPolicy": {"Name": args[2]}}
elif cmd == "rm":
    c = find(args[-1])
    if not c:
        fail("No such container")
    kill("rm", c["Name"][1:])
    if c["State"]["Running"] and "-f" not in args:
        fail("container is running")
    st["containers"].remove(c)
elif cmd == "rename":
    c = find(args[1])
    if not c or find(args[2]):
        fail("rename failed")
    kill("rename", args[2])
    c["Name"] = "/" + args[2]
elif cmd == "logs":
    print("log of " + args[-1])
elif cmd == "stats":
    for c in st["containers"]:
        if c["State"]["Running"]:
            print(json.dumps({"Name": c["Name"][1:], "CPUPerc": "1.0%", "MemUsage": "10MiB / 1GiB"}))
elif cmd == "network" and args[1] == "inspect":
    if args[2] not in st["networks"]:
        fail("network not found")
elif cmd == "network" and args[1] == "create":
    st["networks"].append(args[-1])
else:
    fail("fake docker: unsupported " + " ".join(args), 2)
save()
'''

FAKE_SYSTEMCTL = r'''
import json, os, signal, sys, time
FAKE = os.environ["FAKE"]
with open(os.path.join(FAKE, "calls.jsonl"), "a") as fh:
    fh.write(json.dumps(["systemctl"] + sys.argv[1:]) + "\n")
path = os.path.join(FAKE, "units.json")
units = json.load(open(path)) if os.path.exists(path) else {}
verb = sys.argv[1]
unit = next((a for a in sys.argv[2:] if not a.startswith("-")), "")
u = units.get(unit)

def save():
    json.dump(units, open(path + ".tmp", "w")); os.replace(path + ".tmp", path)

if verb == "show":
    # "Slow": so many looks before a stopping unit is really stopped.
    if u and u.get("ActiveState") == "deactivating" and "Slow" in u:
        u["Slow"] -= 1
        if u["Slow"] <= 0:
            u["ActiveState"] = "inactive"
        save()
    if u and u.get("Crashing") and u.get("ActiveState") == "active":  # Restart=always brings it back every time
        u["NRestarts"] += 1
        save()
    print("\n".join(f"{k}={v}" for k, v in (u or {"LoadState": "not-found", "ActiveState": "inactive"}).items()))
elif verb in ("start", "restart") and u:
    if u.get("Takes"):
        time.sleep(u["Takes"])
        units = json.load(open(path))  # others may have written meanwhile
        u = units[unit]
    if u.get("Fail"):
        print("Job for " + unit + " failed"); sys.exit(1)
    u["ActiveState"] = "failed" if u.get("Dies") else "inactive" if u.get("Type") == "oneshot" else "active"
    save()
elif verb == "stop":
    pid = os.path.join(FAKE, unit + ".pid")
    if os.path.exists(pid):
        try:
            os.killpg(int(open(pid).read()), signal.SIGTERM)
        except ProcessLookupError:
            pass
    if u:
        u["ActiveState"] = "deactivating" if "Slow" in u and u.get("ActiveState") == "active" else "inactive"
        save()
elif verb == "disable" and u:
    u["UnitFileState"] = "disabled"
    save()
'''

FAKE_SYSTEMD_RUN = r'''
import json, os, subprocess, sys
FAKE = os.environ["FAKE"]
with open(os.path.join(FAKE, "calls.jsonl"), "a") as fh:
    fh.write(json.dumps(["systemd-run"] + sys.argv[1:]) + "\n")
rest = sys.argv[1:]
while rest and rest[0].startswith("-"):
    rest = rest[1:]
delay = os.path.join(FAKE, "systemd-run-delay")
if os.path.exists(delay):
    import time
    time.sleep(float(open(delay).read()))
if os.path.exists(os.path.join(FAKE, "background")):  # like the real one: the answer comes before the work is done
    unit = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--unit="))
    child = subprocess.Popen(rest, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    open(os.path.join(FAKE, unit + ".service.pid"), "w").write(str(child.pid))
else:
    subprocess.run(rest, stdout=subprocess.DEVNULL)
'''

WRAPPER = r'''
import importlib.util, json, os, sys, types
cfg = json.load(open(os.environ.get("KW_PATHS") or sys.argv.pop(1)))
spec = importlib.util.spec_from_file_location("machine_root", cfg["src"])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
for key, value in cfg["patch"].items():
    setattr(m, key, value)
m.os.geteuid = lambda: 0
flags, real = cfg["mounts"], os.statvfs
m.os.statvfs = lambda path: types.SimpleNamespace(f_flag=flags[path]) if path in flags else real(path)
sys.exit(m.main())
'''


def load_module():
    spec = importlib.util.spec_from_file_location("machine_root_test", SRC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Machine(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.t = pathlib.Path(os.path.realpath(self._tmp.name))
        for sub in ("etc", "share", "srv", "state", "bin", "fake", "dev/serial/by-id", "outside"):
            (self.t / sub).mkdir(parents=True)
        os.chmod(self.t / "srv", 0o700)
        os.chmod(self.t / "state", 0o700)
        self.fake = self.t / "fake"
        for name, body in (("docker", FAKE_DOCKER), ("systemctl", FAKE_SYSTEMCTL), ("systemd-run", FAKE_SYSTEMD_RUN)):
            path = self.t / "bin" / name
            path.write_text(f"#!{sys.executable}\n{body}")
            path.chmod(0o755)
        self.paths = self.t / "paths.json"
        self.wrapper = self.t / "helper"
        self.wrapper.write_text(f"#!{sys.executable}\n" + WRAPPER.replace('os.environ.get("KW_PATHS") or sys.argv.pop(1)', repr(str(self.paths))))
        self.wrapper.chmod(0o755)
        self.data = self.t / "srv" / "kiosk-apps"
        self.patch = {"CONFIG": str(self.t / "etc" / "machine.json"), "APPS": str(self.t / "etc" / "apps"),
                      "CATALOG": str(self.t / "share" / "apps.json"), "DATA": str(self.data), "STATE": str(self.t / "state" / "kw"),
                      "STANDBY": str(self.t / "etc" / "none.json"), "DEV_ROOT": str(self.t), "RUNTIME": str(self.t / "run"), "BOOT_ID": str(self.t / "boot_id"), "ROOT_UID": os.getuid(),
                      "VERIFY_SECONDS": 0.2, "POLL": 0.02, "ANSWER_SECONDS": 0.5, "STOP_SECONDS": 3, "QUEUE_TIMEOUT": 60, "HELPER": str(self.wrapper),
                      "ENV": {"PATH": str(self.t / "bin"), "FAKE": str(self.fake), "LC_ALL": "C.UTF-8"}}
        self.write_paths()
        self.config({})
        # Catalog files owned by a service user (1883 for Mosquitto) are owned by the test user here; chown needs root.
        (self.t / "share" / "apps.json").write_text(re.sub(r'"owner": "[0-9:]+"', f'"owner": "{os.getuid()}:{os.getgid()}"',
                                                           CATALOG.read_text()))
        self.docker_state({})

    def tearDown(self):
        self._tmp.cleanup()

    # -- helpers
    def write_paths(self, mounts=None):
        """mounts: {folder: mount flags} for folders that should look like their own filesystem."""
        self.paths.write_text(json.dumps({"src": str(SRC), "patch": self.patch, "mounts": mounts or {}}))

    def config(self, data, mode=0o644):
        path = pathlib.Path(self.patch["CONFIG"])
        path.write_text(json.dumps({"min_free_gb": 0, **data}))
        path.chmod(mode)

    def docker_state(self, data=None, **changes):
        path = self.fake / "docker.json"
        state = data if data is not None else json.loads(path.read_text())
        state.update(changes)
        path.write_text(json.dumps(state))
        return state

    def state(self):
        return json.loads((self.fake / "docker.json").read_text())

    def calls(self):
        path = self.fake / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def run_helper(self, *args, stdin=None, env=None):
        clean = {k: v for k, v in os.environ.items() if not k.startswith("SUDO_")}
        done = subprocess.run([str(self.wrapper), *args], input=json.dumps(stdin) if isinstance(stdin, dict) else stdin,
                              capture_output=True, text=True, timeout=60, env={**clean, **(env or {})})
        lines = done.stdout.strip().splitlines()
        self.assertTrue(lines, done.stderr[-2000:])
        return json.loads(lines[-1])

    def ok(self, *args, stdin=None, env=None):
        reply = self.run_helper(*args, stdin=stdin, env=env)
        self.assertTrue(reply["ok"], reply)
        return reply

    def refused(self, *args, stdin=None, contains="", env=None):
        reply = self.run_helper(*args, stdin=stdin, env=env)
        self.assertFalse(reply["ok"], reply)
        self.assertIn(contains, reply["error"])
        return reply

    def job(self, reply):
        return json.loads((pathlib.Path(self.patch["STATE"]) / "jobs" / f"{reply['job']}.json").read_text())

    def container(self, name):
        return next((c for c in self.state()["containers"] if c["Name"] == "/" + name), None)

    def foreign(self, name, image="other:1", running=True):
        state = self.state()
        state.setdefault("containers", [])
        state.setdefault("images", {}).setdefault("sha256:" + name, {"RepoTags": [image]})
        state["containers"].append({"Id": "f" * 60 + name[:4].ljust(4, "x"), "Name": "/" + name, "Image": "sha256:" + name,
                                    "Config": {"Image": image, "Labels": {}}, "RestartCount": 0, "Ports": [],
                                    "State": {"Status": "running" if running else "exited", "Running": running}})
        self.docker_state(state)

    def install(self, spec, ok=True):
        reply = self.ok("app", "install", stdin=spec)
        job = self.job(reply)
        self.assertEqual(job["state"], "ok" if ok else "failed", job)
        return job

    def free_port(self):
        with socket.socket() as sock:
            sock.bind(("0.0.0.0", 0))
            return sock.getsockname()[1]

    def web(self, **extra):
        return {"id": "web", "name": "Web", "image": "nginx:1.27", "mode": "always", "network": "bridge",
                "ports": [{"host": self.free_port(), "container": 80, "proto": "tcp"}],
                "folders": [{"name": "html", "path": "/usr/share/nginx/html", "ro": False}],
                "env": {"GREETING": "hej", "API_TOKEN": "s3cret-value"}, "memory_mb": 128, **extra}


class InstallTest(Machine):
    def test_custom_app_gets_a_narrow_container(self):
        self.install(self.web())
        c = self.container("web")
        args = c["Args"]
        self.assertIn("no-new-privileges=true", args)
        self.assertEqual(args[args.index("--cap-drop") + 1], "NET_RAW")
        self.assertIn("kiosk-warden.app=web", args)
        self.assertIn("max-size=10m", args)
        self.assertIn("unless-stopped", args)
        self.assertEqual(args[args.index("--network") + 1], "kiosk-apps")
        mount = args[args.index("--mount") + 1]
        self.assertEqual(mount, f"type=bind,source={self.data}/web/html,target=/usr/share/nginx/html")
        joined = " ".join(args)
        for bad in ("--privileged", "--cap-add", "--pid", "docker.sock", "s3cret-value", "hej"):
            self.assertNotIn(bad, joined)
        self.assertIn("API_TOKEN=s3cret-value", c["Config"]["Env"])
        self.assertEqual(c["EnvFileMode"], "0o600")
        self.assertEqual(os.listdir(pathlib.Path(self.patch["STATE"]) / "tmp"), [])
        self.assertTrue(c["State"]["Running"])
        spec_file = pathlib.Path(self.patch["APPS"]) / "web.json"
        self.assertEqual(stat.S_IMODE(spec_file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.data / "web").stat().st_mode), 0o700)
        listed = self.ok("list")
        app = listed["apps"][0]
        self.assertEqual((app["id"], app["state"], app["running"]), ("web", "running", True))
        self.assertEqual(app["env"], {"GREETING": "hej", "API_TOKEN": None})
        self.assertNotIn("s3cret-value", json.dumps(listed))
        self.assertNotIn("s3cret-value", json.dumps(self.ok("app", "get", "web")))
        self.assertEqual(listed["version"], 11)

    def test_names_warden_uses_itself_are_not_for_new_apps(self):
        for app_id in ("files", "filer", "delt", "share", "store", "feature", "vm", "vms", "vm-ha", "disk-usb"):
            self.refused("app", "install", stdin=self.web(id=app_id), contains="Kiosk Warden selv")
        self.assertFalse(self.calls())
        self.install(self.web(id="vmware"))
        # One from before these names were taken is still edited as usual.
        module = load_module()
        module.APPS, module.CONFIG, module.STANDBY = self.patch["APPS"], self.patch["CONFIG"], self.patch["STANDBY"]
        module.ROOT_UID = os.getuid()
        spec = module.build_spec({"name": "Nyt navn"}, module.load_conf(), {}, old={**self.web(id="files"), "catalog": None})
        self.assertEqual(spec["id"], "files")

    def test_names_and_images_that_look_like_flags_are_refused(self):
        for app_id in ("-rf", "--privileged", "a", "Web", "../x", "x/y", "web_old", "x" * 40, "web;id"):
            self.refused("app", "install", stdin=self.web(id=app_id), contains="Navnet")
        for image in ("-v", "--privileged", "nginx", "nginx:1 --privileged", "nginx:1;id", "NGINX:1", "../x:1", "nginx:-1", ""):
            self.refused("app", "install", stdin=self.web(image=image), contains="Billedet")
        for args in (("docker", "start", "--help"), ("docker", "stop", "-t"), ("log", "docker", "--all"),
                     ("app", "start", "--x"), ("app", "restore", "web", "--x"), ("service", "start", "-x.service"),
                     ("docker", "kill", "web"), ("job", "../../etc/passwd")):
            self.refused(*args)
        flags = [a for call in self.calls() if call[0] == "docker" for a in call
                 if a in ("--help", "-t", "--all", "--x", "--privileged", "-rf", "-v")]
        self.assertEqual(flags, [])

    def test_fields_that_would_give_root_are_refused(self):
        for key, value in (("privileged", True), ("cap_add", ["SYS_ADMIN"]), ("host_mounts", [{"host": "/"}]), ("pid", "host"),
                           ("files", []), ("volumes", ["/:/host"]), ("command", ["sh"]), ("security_opt", ["seccomp=unconfined"])):
            self.refused("app", "install", stdin=self.web(**{key: value}), contains="ikke tilladt")
        self.refused("app", "install", stdin=self.web(network="container:other"), contains="netværk")
        self.refused("app", "install", stdin=self.web(user="root"), contains="Brugeren")
        self.refused("app", "install", stdin={"catalog": "mosquitto", "image": "evil/mosquitto:2"}, contains="kun skifte version")
        self.refused("app", "install", stdin="x" * 300_000, contains="for stor")
        self.refused("app", "install", stdin="{not json", contains="JSON")

    def test_dotdot_and_paths_outside_are_refused(self):
        for path in ("/data/../etc", "/proc/x", "/sys", "/dev/x", "/", "/a,source=/etc", "/a:/b", "relative", "/a/./b",
                     "/var/run/docker.sock", "/run/docker.sock"):
            self.refused("app", "install", stdin=self.web(folders=[{"name": "x", "path": path}]), contains="Stien")
        for name in ("..", ".x", "a/b", "A", ""):
            self.refused("app", "install", stdin=self.web(folders=[{"name": name, "path": "/x"}]), contains="mappenavn")
        self.refused("app", "install", stdin=self.web(folders=[{"name": "a", "path": "/x"}, {"name": "b", "path": "/x/y"}]),
                     contains="inden i hinanden")
        self.refused("app", "install", stdin=self.web(folders=[{"name": "a", "path": "/x", "host": "/etc"}]), contains="listen")
        link = self.t / "hostlink"
        link.symlink_to("/etc")
        self.config({"host_paths": [str(self.t / "outside"), str(link)]})
        self.refused("app", "install", stdin=self.web(folders=[{"name": "a", "path": "/x", "host": str(link)}]), contains="genvej")
        self.refused("app", "install", stdin=self.web(folders=[{"name": "a", "path": "/x", "host": str(self.t / "outside") + "/../etc"}]),
                     contains="Værtsmappen")
        self.install(self.web(folders=[{"name": "a", "path": "/x", "host": str(self.t / "outside"), "ro": False}]))
        mount = self.container("web")["Args"][self.container("web")["Args"].index("--mount") + 1]
        self.assertTrue(mount.endswith(",readonly"), mount)  # host folders are read-only unless root allowed writing
        for args in (("data", "delete", "../x"), ("data", "delete", "web-20260101-010101/../../x"), ("log", "job", "../x"),
                     ("app", "restore", "web", "../../x.tar.gz")):
            self.refused(*args)

    def test_env_with_nul_or_line_breaks_is_refused(self):
        for value in ("a\nEVIL=1", "a\x00b", "a\rb"):
            self.refused("app", "install", stdin=self.web(env={"X": value}), contains="linjeskift")
        for key in ("A=B", "1A", "A B", "-e", "", "A\nB"):
            self.refused("app", "install", stdin=self.web(env={key: "x"}), contains="indstilling")
        self.assertFalse(any(c[1:2] == ["create"] for c in self.calls()))

    def test_devices_outside_the_list_are_refused(self):
        for dev in ("/dev/sda", "/dev/mem", "/dev/serial/by-id/x:y", "/dev/serial/by-id/../../sda", "/dev/ttyS0", "/dev/dri/../sda"):
            self.refused("app", "install", stdin=self.web(devices=[dev]), contains="Enheden")
        self.refused("app", "install", stdin=self.web(devices=["/dev/ttyUSB0"]), contains="findes ikke")
        (self.t / "dev" / "ttyACM0").write_text("")
        (self.t / "dev" / "sda").write_text("")
        (self.t / "dev/serial/by-id/usb-disk").symlink_to("../../sda")
        self.refused("app", "install", stdin=self.web(devices=["/dev/serial/by-id/usb-disk"]), contains="seriel")
        (self.t / "dev/serial/by-id/usb-Zigbee_Stick-if00").symlink_to("../../ttyACM0")
        self.install(self.web(devices=["/dev/serial/by-id/usb-Zigbee_Stick-if00"]))
        args = self.container("web")["Args"]
        self.assertEqual(args[args.index("--device") + 1], "/dev/serial/by-id/usb-Zigbee_Stick-if00:/dev/serial/by-id/usb-Zigbee_Stick-if00")

    def test_busy_ports_are_refused(self):
        with socket.socket() as sock:
            sock.bind(("0.0.0.0", 0))
            sock.listen()
            port = sock.getsockname()[1]
            self.refused("app", "install", stdin=self.web(ports=[{"host": port, "container": 80}]), contains=f"Porten {port}")
            self.refused("app", "install", stdin=self.web(id="ha", network="host", ports=[], web_port=port), contains="Kun apps fra kataloget")
            self.config({"custom_host_network": True})
            self.refused("app", "install", stdin=self.web(id="ha", network="host", ports=[], web_port=port), contains=f"Porten {port}")
            self.config({})
        spec = self.web()
        self.install(spec)
        self.refused("app", "install", stdin=self.web(id="web2", ports=spec["ports"]), contains="bruges allerede af Web")
        self.refused("app", "install", stdin=self.web(id="web3", network="host"), contains="Kun apps fra kataloget")
        self.refused("app", "install", stdin={"catalog": "mosquitto", "id": "mq", "network": "host", "ports": []},
                     contains="Kun apps fra kataloget")

    def test_untrusted_catalog_or_config_is_ignored(self):
        os.chmod(self.patch["CATALOG"], 0o666)
        self.refused("app", "install", stdin={"catalog": "mosquitto"}, contains="kataloget")
        self.config({"host_paths": ["/etc"], "allow_custom": True}, mode=0o664)
        self.refused("app", "install", stdin=self.web(folders=[{"name": "a", "path": "/x", "host": "/etc"}]), contains="listen")

    def test_custom_apps_can_be_turned_off_by_root(self):
        self.config({"allow_custom": False})
        self.refused("app", "install", stdin=self.web(), contains="slået fra")
        self.install({"catalog": "mosquitto", "id": "mosquitto", "ports": [{"host": self.free_port(), "container": 1883}]})


class CatalogTest(Machine):
    def test_catalog_entries_are_valid_and_safe(self):
        m = load_module()
        m.CATALOG, m.ROOT_UID, m.DATA = str(CATALOG), os.stat(CATALOG).st_uid, str(self.data)
        catalog = m.load_catalog()
        self.assertEqual(set(catalog), {"homeassistant", "zigbee2mqtt", "mosquitto"})
        raw = {a["id"]: a for a in json.loads(CATALOG.read_text())["apps"]}
        conf = {"locked": {"aihub-reserve"}, "keep": ["aihub-reserve:*"], "allow_custom": True, "host_paths": [], "reserve": {}}
        for app_id, entry in catalog.items():
            self.assertTrue(entry["note"] and entry["description"], app_id)
            self.assertEqual(len(entry["host_mounts"]), len(raw[app_id].get("host_mounts", [])), app_id)
            self.assertEqual(len(entry["files"]), len(raw[app_id].get("files", [])), app_id)
            env = {k: "x" for k in entry["required_env"]}
            spec = m.build_spec({"catalog": app_id, "env": env}, conf, catalog)
            self.assertEqual(spec["catalog"], app_id)
        mosq = {f["name"]: f for f in catalog["mosquitto"]["files"]}
        self.assertIn("allow_anonymous false", mosq["mosquitto.conf"]["content"])
        self.assertIn("password_file /mosquitto/config/passwd", mosq["mosquitto.conf"]["content"])
        self.assertEqual((mosq["passwd"]["content"], mosq["passwd"]["mode"]), ("", 0o600))
        self.assertEqual(mosq["passwd"]["owner"], "1883:1883")  # Mosquitto runs as 1883 and must read it
        self.assertIn("mosquitto_passwd", catalog["mosquitto"]["note"])
        self.assertEqual(catalog["homeassistant"]["network"], "host")
        self.assertIn("GENERATE", catalog["zigbee2mqtt"]["files"][0]["content"])
        self.assertIn("ZIGBEE2MQTT_CONFIG_FRONTEND_AUTH_TOKEN", catalog["zigbee2mqtt"]["required_env"])
        text = CATALOG.read_text()
        self.assertIsNone(re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|@|https?://", text))  # no addresses or accounts
        self.assertFalse(any(v for a in raw.values() for k, v in a.get("env", {}).items() if SECRET_WORDS.search(k)))

    def test_catalog_install_writes_files_once_and_never_through_symlinks(self):
        target = self.t / "outside" / "secret"
        target.write_text("keep me")
        (self.data / "mosquitto" / "config").mkdir(parents=True)
        os.chmod(self.data, 0o700)
        (self.data / "mosquitto" / "config" / "passwd").symlink_to(target)
        port = self.free_port()
        self.install({"catalog": "mosquitto", "ports": [{"host": port, "container": 1883}]})
        self.assertEqual(target.read_text(), "keep me")
        conf = self.data / "mosquitto" / "config" / "mosquitto.conf"
        self.assertIn("allow_anonymous false", conf.read_text())
        args = self.container("mosquitto")["Args"]
        self.assertIn(f"{port}:1883/tcp", args)
        self.assertIn("eclipse-mosquitto:2", args)
        self.refused("app", "install", stdin={"catalog": "zigbee2mqtt"}, contains="skal udfyldes")

    def test_catalog_host_mounts_only_from_the_fixed_list(self):
        catalog = json.loads(pathlib.Path(self.patch["CATALOG"]).read_text())
        catalog["apps"][0]["host_mounts"] = [{"host": "/"}, {"host": "/var/run/docker.sock"}, {"host": "/run/dbus", "path": "/etc"}]
        pathlib.Path(self.patch["CATALOG"]).write_text(json.dumps(catalog))
        self.install({"catalog": catalog["apps"][0]["id"], "ports": [{"host": self.free_port(), "container": 1883}]})
        joined = " ".join(self.container(catalog["apps"][0]["id"])["Args"])
        self.assertNotIn("source=/,", joined)
        self.assertNotIn("docker.sock", joined)
        self.assertNotIn("target=/etc", joined)
        catalog["apps"][0]["host_mounts"] = [{"host": "/run/dbus"}]
        catalog["apps"][0]["id"] = "mq2"
        pathlib.Path(self.patch["CATALOG"]).write_text(json.dumps(catalog))
        self.install({"catalog": "mq2", "ports": [{"host": self.free_port(), "container": 1883}]})
        self.assertIn("type=bind,source=/run/dbus,target=/run/dbus,readonly", self.container("mq2")["Args"])


class SymlinkTest(Machine):
    def test_symlinked_app_folder_is_refused(self):
        os.makedirs(self.data, mode=0o700)
        (self.data / "web").symlink_to(self.t / "outside")
        job = self.install(self.web(), ok=False)
        self.assertIn("genvej", job["error"])
        self.assertEqual(os.listdir(self.t / "outside"), [])
        (self.data / "web").unlink()
        (self.data / "web").mkdir()
        (self.data / "web" / "html").symlink_to(self.t / "outside")
        job = self.install(self.web(), ok=False)
        self.assertIn("genvej", job["error"])
        self.assertIsNone(self.container("web"))

    def test_data_delete_never_follows_symlinks(self):
        self.install(self.web())
        keep = self.t / "outside" / "keep.txt"
        keep.write_text("x")
        (self.data / "web" / "html" / "link").symlink_to(self.t / "outside")
        removed = self.ok("app", "remove", "web")["removed"]
        self.assertIsNone(self.container("web"))
        self.assertEqual([r["name"] for r in self.ok("list")["removed"]], [removed])
        self.ok("data", "delete", removed)
        self.assertTrue(keep.exists())
        self.assertFalse((self.data / ".removed" / removed).exists())
        (self.data / ".removed" / "web-20260101-000000").symlink_to(self.t / "outside")
        self.refused("data", "delete", "web-20260101-000000")
        self.assertTrue(keep.exists())

    def test_backup_stores_links_and_restore_cannot_escape(self):
        self.install(self.web())
        secret = self.t / "outside" / "secret"
        secret.write_text("TOP-SECRET")
        (self.data / "web" / "html" / "index.html").write_text("hello")
        (self.data / "web" / "html" / "link").symlink_to(secret)
        job = self.job(self.ok("app", "backup", "web"))
        self.assertEqual(job["state"], "ok", job)
        backups = self.ok("app", "backups", "web")["backups"]
        self.assertEqual(len(backups), 1)
        archive = self.data / ".backup" / "web" / backups[0]["file"]
        self.assertNotIn(b"TOP-SECRET", gzip.decompress(archive.read_bytes()))
        self.assertTrue(self.container("web")["State"]["Running"])
        # A hand-made archive with every trick: parent paths, absolute paths, links out, setuid, devices.
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            def add(name, data=b"x", **kw):
                info = tarfile.TarInfo(name)
                for k, v in kw.items():
                    setattr(info, k, v)
                info.size = len(data) if info.type == tarfile.REGTYPE else 0
                tar.addfile(info, io.BytesIO(data) if info.type == tarfile.REGTYPE else None)
            add("web", type=tarfile.DIRTYPE, mode=0o755)
            add("web/html", type=tarfile.DIRTYPE, mode=0o755)
            add("web/html/ok.txt", b"fine")
            add("web/../../escape.txt")
            add(str(self.t / "outside" / "abs.txt"))
            add("web/html/out", type=tarfile.SYMTYPE, linkname="/etc")
            add("web/html/up", type=tarfile.SYMTYPE, linkname="../../../../outside")
            add("web/html/suid", b"#!/bin/sh\n", mode=0o4755)
            add("web/html/disk", type=tarfile.BLKTYPE, devmajor=8, devminor=0)
            add("other/file.txt")
        name = "20990101-000000.tar.gz"
        (self.data / ".backup" / "web" / name).write_bytes(buf.getvalue())
        job = self.job(self.ok("app", "restore", "web", name))
        self.assertEqual(job["state"], "ok", job)
        html = self.data / "web" / "html"
        self.assertEqual((html / "ok.txt").read_text(), "fine")
        for gone in ("out", "up", "disk"):
            self.assertFalse(os.path.lexists(html / gone), gone)
        self.assertFalse(stat.S_IMODE((html / "suid").stat().st_mode) & 0o6000)
        self.assertFalse((self.t / "escape.txt").exists() or (self.data / "escape.txt").exists())
        self.assertFalse((self.t / "outside" / "abs.txt").exists())
        self.assertFalse((self.data / "other").exists())
        log = self.ok("log", "job", job["id"])["log"]
        self.assertEqual(log.count("Ikke gendannet:"), 6)
        self.assertIn("web/html/out", log)
        self.assertIn("Det mangler: 6", next(j for j in self.ok("list")["jobs"] if j["id"] == job["id"])["warning"])
        self.assertEqual(len(self.ok("list")["removed"]), 1)  # the data before the restore is kept aside
        self.assertTrue(self.container("web")["State"]["Running"])


class LockedTest(Machine):
    def test_locked_containers_and_their_images_are_never_touched(self):
        self.config({"locked_containers": ["Vault"], "keep_images": ["mine/*:keep"]})
        self.foreign("aihub-reserve", "aihub-reserve:latest")
        self.foreign("AIHUB-RESERVE", "aihub-reserve:old", running=False)
        self.foreign("vault", "vault:1")
        for name in ("aihub-reserve", "AIHUB-RESERVE", "vault"):
            for verb in ("start", "stop", "restart", "autostart", "manual"):
                self.refused("docker", verb, name, contains="låst")
            self.refused("log", "docker", name)
        listed = {i["name"]: i for i in self.ok("list")["docker"]["items"]}
        self.assertTrue(all(listed[n]["locked"] for n in ("aihub-reserve", "AIHUB-RESERVE", "vault")))
        for app_id in ("aihub-reserve", "vault"):
            self.refused("app", "install", stdin=self.web(id=app_id), contains="låst")
        for image in ("aihub-reserve:latest", "docker.io/library/aihub-reserve:2", "mine/thing:keep"):
            self.refused("app", "install", stdin=self.web(image=image), contains="låst")
        # Even if their images were recorded as old app images, cleaning leaves them.
        state = self.state()
        state["images"]["sha256:keep"] = {"RepoTags": ["mine/thing:keep"]}
        state["images"]["sha256:old"] = {"RepoTags": ["oldapp:1"]}
        self.docker_state(state)
        pathlib.Path(self.patch["STATE"]).mkdir(mode=0o700, exist_ok=True)
        (pathlib.Path(self.patch["STATE"]) / "images.json").write_text(json.dumps({"images": {
            "sha256:aihub-reserve": "aihub-reserve:latest", "sha256:AIHUB-RESERVE": "aihub-reserve:old",
            "sha256:keep": "mine/thing:keep", "sha256:old": "oldapp:1"}}))
        self.assertEqual(self.ok("images", "clean")["removed"], ["oldapp:1"])
        self.assertEqual(set(self.state()["images"]), {"sha256:aihub-reserve", "sha256:AIHUB-RESERVE", "sha256:vault", "sha256:keep"})
        self.assertTrue(self.container("aihub-reserve")["State"]["Running"])
        self.assertFalse([c for c in self.calls() if c[0] == "docker" and c[1] in ("start", "stop", "restart", "update", "rm", "rename")])

    def test_foreign_container_with_the_apps_name_is_left_alone(self):
        self.foreign("web")
        self.refused("app", "install", stdin=self.web(), contains="anden container")
        self.foreign("db_old")
        self.refused("app", "install", stdin=self.web(id="db"), contains="anden container")
        self.install(self.web(id="site"))
        state = self.state()
        state["containers"] = [c for c in state["containers"] if c["Name"] != "/site"]
        self.docker_state(state)
        self.foreign("site")
        for verb in ("start", "stop", "restart"):
            self.refused("app", verb, "site", contains="tilhører ikke")
        job = self.job(self.ok("app", "update", "site"))
        self.assertEqual(job["state"], "failed")
        self.ok("app", "remove", "site")
        self.assertIsNotNone(self.container("site"))  # still there, untouched
        self.assertTrue(self.container("site")["State"]["Running"])
        self.assertIsNotNone(self.container("web"))


class JobTest(Machine):
    def test_two_installs_at_once_give_one_app(self):
        # The unit starts late, so the second request comes while the first job is queued and nobody holds the lock.
        (self.fake / "systemd-run-delay").write_text("1.5")
        spec = json.dumps(self.web())
        procs = [subprocess.Popen([str(self.wrapper), "app", "install"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                 for _ in range(2)]
        for proc in procs:
            proc.stdin.write(spec)
            proc.stdin.close()
        replies = [json.loads(p.stdout.read().strip().splitlines()[-1]) for p in procs]
        for proc in procs:
            proc.wait(timeout=60)
            proc.stdout.close()
        self.assertEqual(sorted(r["ok"] for r in replies), [False, True], replies)
        self.assertEqual(len([c for c in self.state()["containers"] if c["Name"] == "/web"]), 1)
        jid = next(r["job"] for r in replies if r["ok"])
        self.refused("job", jid, contains="allerede kørt")

    def test_second_job_waits_its_turn(self):
        self.install(self.web())
        self.docker_state(pull_delay=5.0, registry={"nginx:1.27": "sha256:new"})
        update = subprocess.Popen([str(self.wrapper), "app", "update", "web"], stdout=subprocess.PIPE, text=True)
        time.sleep(0.8)
        self.refused("app", "backup", "web", contains="i gang")
        self.refused("app", "stop", "web", contains="i gang")
        self.refused("app", "remove", "web", contains="i gang")
        reply = json.loads(update.communicate(timeout=60)[0].strip().splitlines()[-1])
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(self.container("web")["Image"], "sha256:new")

    def test_job_whose_unit_died_is_shown_as_failed(self):
        self.install(self.web())
        jobs = pathlib.Path(self.patch["STATE"]) / "jobs"
        (jobs / "20260101-000000-abcdef.json").write_text(json.dumps(
            {"id": "20260101-000000-abcdef", "app": "web", "what": "backup", "state": "running", "t": time.time()}))
        (jobs / "20260101-000001-abcdef.json").write_text(json.dumps(
            {"id": "20260101-000001-abcdef", "app": "web", "what": "backup", "state": "queued", "t": time.time() - 3600}))
        listed = {j["id"]: j for j in self.ok("list")["jobs"]}
        self.assertEqual(listed["20260101-000000-abcdef"]["state"], "failed")
        self.assertEqual(listed["20260101-000001-abcdef"]["state"], "failed")
        self.assertTrue(self.container("web")["State"]["Running"])

    def test_systemd_run_gets_the_installed_helper_and_nothing_else(self):
        reply = self.ok("app", "install", stdin=self.web())
        run = next(c for c in self.calls() if c[0] == "systemd-run")
        self.assertEqual(run[-3:], [str(self.wrapper), "job", reply["job"]])
        self.assertIn(f"--unit=kiosk-warden-job-{reply['job']}", run)
        self.assertNotIn("s3cret-value", json.dumps(self.calls()))


class UpdateTest(Machine):
    def setUp(self):
        super().setUp()
        self.install(self.web())
        self.old_image = self.container("web")["Image"]
        self.docker_state(registry={"nginx:1.27": "sha256:new"})

    def assert_old_is_back(self):
        c = self.container("web")
        self.assertEqual(c["Image"], self.old_image)
        self.assertTrue(c["State"]["Running"])
        self.assertIsNone(self.container("web_old"))

    def test_power_cut_before_the_new_container_exists(self):
        self.docker_state(kill_on="create:web")
        jid = self.ok("app", "update", "web")["job"]
        self.assertIsNotNone(self.container("web_old"))
        jobs = {j["id"]: j for j in self.ok("list")["jobs"]}
        self.assertEqual(jobs[jid]["state"], "failed")
        self.assertIn("afbrudt", jobs[jid]["error"])
        self.assert_old_is_back()

    def test_power_cut_while_the_new_one_starts(self):
        self.docker_state(kill_on="start:web")
        self.ok("app", "update", "web")
        self.ok("recover")
        self.assert_old_is_back()

    def test_power_cut_after_the_switch_keeps_the_new_version(self):
        self.docker_state(kill_on="rm:web_old")
        self.ok("app", "update", "web")
        self.ok("recover")
        c = self.container("web")
        self.assertEqual(c["Image"], "sha256:new")
        self.assertIsNone(self.container("web_old"))

    def test_new_version_that_stops_is_rolled_back(self):
        self.docker_state(crash=["sha256:new"])
        job = self.job(self.ok("app", "update", "web"))
        self.assertEqual(job["state"], "failed")
        self.assertIn("gamle version", job["error"])
        self.assert_old_is_back()

    def fail_halfway(self):
        """Docker goes away in the middle of an update, so not even the way back works."""
        self.docker_state(dead_on="create:web")
        job = self.job(self.ok("app", "update", "web"))
        self.assertEqual((job["state"], job["phase"]), ("failed", "swap"))
        self.assertIsNone(self.container("web"))

    def test_a_failed_way_back_is_finished_when_docker_answers(self):
        self.fail_halfway()
        self.assertFalse(self.ok("list")["docker"]["ok"])
        self.assertIsNotNone(self.container("web_old"))
        (self.fake / "docker-dead").unlink()
        self.ok("list")
        self.assert_old_is_back()
        self.assertEqual(self.job(self.ok("app", "update", "web"))["state"], "ok")

    def test_the_way_back_is_found_when_both_jobs_are_from_the_same_second(self):
        """An id is the second plus random letters. Here the install gets the letters that sort last, as it can by luck."""
        self.fail_halfway()
        jobs = pathlib.Path(self.patch["STATE"]) / "jobs"
        rows = sorted((json.loads(p.read_text()) for p in jobs.glob("*.json")), key=lambda r: r["t"])
        self.assertEqual([r["what"] for r in rows], ["install", "update"])
        for row, letters in zip(rows, ("ffffff", "000000")):
            (jobs / f"{row['id']}.json").unlink()
            row["id"] = "20261229-120000-" + letters
            (jobs / f"{row['id']}.json").write_text(json.dumps(row))
        (self.fake / "docker-dead").unlink()
        self.assertEqual([j["what"] for j in self.ok("list")["jobs"]], ["update", "install"])
        self.assert_old_is_back()

    def test_the_next_job_finishes_the_way_back_first(self):
        self.fail_halfway()
        (self.fake / "docker-dead").unlink()
        self.assertEqual(self.job(self.ok("app", "update", "web"))["state"], "ok")
        self.assertEqual(self.container("web")["Image"], "sha256:new")
        self.assertIsNone(self.container("web_old"))

    def test_an_old_failure_does_not_touch_an_app_that_works(self):
        self.docker_state(crash=["sha256:new"])
        self.job(self.ok("app", "update", "web"))
        jobs = pathlib.Path(self.patch["STATE"]) / "jobs"
        (jobs / "20200101-000000-abcdef.json").write_text(json.dumps(
            {"id": "20200101-000000-abcdef", "app": "web", "what": "update", "state": "failed", "phase": "swap", "was_running": True, "t": 1}))
        self.foreign("web_old", running=False)
        before = self.container("web")["Id"]
        self.ok("list")
        self.assertEqual(self.container("web")["Id"], before)
        self.assertIsNotNone(self.container("web_old"))

    def test_a_rename_that_fails_leaves_the_app_running(self):
        self.foreign("web_old", running=False)
        before = self.container("web")["Id"]
        job = self.job(self.ok("app", "update", "web"))
        self.assertEqual(job["state"], "failed", job)
        self.assertEqual((self.container("web")["Id"], self.container("web")["State"]["Running"]), (before, True))

    def test_stopped_app_stays_stopped(self):
        self.ok("app", "stop", "web")
        job = self.job(self.ok("app", "update", "web"))
        self.assertEqual(job["state"], "ok", job)
        c = self.container("web")
        self.assertEqual((c["Image"], c["State"]["Running"]), ("sha256:new", False))

    def test_edit_keeps_hidden_secrets_and_checks_new_ports(self):
        spec = self.ok("app", "get", "web")["app"]
        self.assertIsNone(spec["env"]["API_TOKEN"])
        spec["env"]["GREETING"] = "davs"
        spec["state"] = "running"
        job = self.job(self.ok("app", "edit", "web", stdin=spec))
        self.assertEqual(job["state"], "ok", job)
        env = self.container("web")["Config"]["Env"]
        self.assertIn("API_TOKEN=s3cret-value", env)
        self.assertIn("GREETING=davs", env)
        with socket.socket() as sock:
            sock.bind(("0.0.0.0", 0))
            sock.listen()
            spec["ports"] = [{"host": sock.getsockname()[1], "container": 80}]
            self.refused("app", "edit", "web", stdin=spec, contains="i brug")
        self.refused("app", "edit", "web", stdin={**spec, "id": "other"}, contains="ikke ændres")

    def test_no_space_means_no_download(self):
        self.config({"min_free_gb": 10_000_000})
        job = self.job(self.ok("app", "update", "web"))
        self.assertIn("ledig plads", job["error"])
        self.assertFalse([c for c in self.calls() if c[:2] == ["docker", "pull"] and c[2] == "nginx:1.27"][1:])
        job = self.job(self.ok("app", "backup", "web"))
        self.assertIn("plads", job["error"])
        self.assertTrue(self.container("web")["State"]["Running"])


class ExistingContainerTest(Machine):
    """Containers that were on the machine before Kiosk Warden: seen and run from the page, never made again."""

    def setUp(self):
        super().setUp()
        self.foreign("Cloud-Mount", "cloud:0.10")
        state = self.state()
        state["containers"][0].update(
            HostConfig={"RestartPolicy": {"Name": "unless-stopped"}, "PortBindings": {
                "1883/tcp": [{"HostIp": "", "HostPort": "1883"}], "8080/tcp": [{"HostIp": "", "HostPort": "8585"}],
                "9000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "1000"}], "53/udp": [{"HostIp": "", "HostPort": "53"}]}},
            Mounts=[{"Source": "/srv/cloud/config", "Destination": "/config", "RW": True}, {"Name": "vol", "Destination": "/x", "RW": False}])
        state["containers"][0]["Config"]["Env"] = ["API_TOKEN=very-hidden"]
        self.docker_state(state)

    def item(self):
        return self.ok("list")["docker"]["items"][0]

    def test_list_shows_its_setup_but_no_env(self):
        item = self.item()
        self.assertEqual((item["name"], item["app"], item["locked"], item["running"], item["autostart"]), ("Cloud-Mount", None, False, True, True))
        self.assertEqual(item["web_port"], 8585)  # not MQTT, not the port only the machine itself can reach
        self.assertEqual(item["ports"], [53, 1000, 1883, 8585])
        self.assertEqual(item["folders"], [{"host": "/srv/cloud/config", "path": "/config", "ro": False}, {"host": "vol", "path": "/x", "ro": True}])
        self.assertNotIn("very-hidden", json.dumps(self.ok("list")))

    def test_the_open_button_finds_the_web_page(self):
        def web(**ports):
            state = self.state()
            state["containers"][0]["HostConfig"]["PortBindings"] = {
                f"{inside[1:]}/tcp": [{"HostIp": ip, "HostPort": str(host)}] for inside, (ip, host) in ports.items()}
            self.docker_state(state)
            return self.item()["web_port"], self.item()["web_https"]
        self.assertEqual(web(p8000=("", 8000), p9443=("", 9443)), (9443, True))
        self.assertEqual(web(p443=("", 1443), p80=("", 1880)), (1880, False))
        self.assertEqual(web(p80=("::1", 80)), (None, False))
        self.assertEqual(web(p7000=("::", 7000)), (7000, False))

    def test_start_stop_and_autostart_keep_the_same_container(self):
        before = self.container("Cloud-Mount")
        for verb in ("stop", "start", "restart"):
            self.ok("docker", verb, "Cloud-Mount")
        self.ok("docker", "manual", "Cloud-Mount")
        self.assertFalse(self.item()["autostart"])
        self.ok("docker", "autostart", "Cloud-Mount")
        self.assertTrue(self.item()["autostart"])
        after = self.container("Cloud-Mount")
        self.assertEqual((before["Id"], before["Mounts"], before["Config"]), (after["Id"], after["Mounts"], after["Config"]))
        self.assertFalse([c for c in self.calls() if c[1] in ("create", "rm", "rename", "pull")])

    def test_autostart_is_not_a_way_around_an_apps_own_setting(self):
        self.install(self.web())
        self.refused("docker", "autostart", "web", contains="Redigér")
        self.refused("docker", "autostart", "missing", contains="findes ikke")


class HelperUpdateTest(Machine):
    """The helper replaces itself only with a newer one from the release, never with something the kiosk user chose."""
    SUDO = {"SUDO_USER": "kiosk"}

    def release(self, helper="HELPER_VERSION = 999\n", setup="exit 0\n", version="9.8.7"):
        root = self.t / "github" / version
        for sub in ("scripts", "catalog"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / "scripts" / "machine-root.py").write_text(helper)
        (root / "scripts" / "setup-machine.sh").write_text(setup)
        (root / "catalog" / "apps.json").write_text('{"apps": []}')
        self.patch["SOURCE"] = (self.t / "github").as_uri() + "/{}/"
        self.write_paths()

    def leftovers(self):
        return list((pathlib.Path(self.patch["STATE"]) / "tmp").iterdir())

    def test_a_newer_helper_is_set_up_for_the_same_user(self):
        self.release(setup=f'test -f "${{0%/*}}/machine-root.py" && test -f "${{0%/*}}/catalog/apps.json" && echo "$SUDO_USER" >"{self.t}/done"\n')
        self.assertEqual(self.ok("update", "9.8.7", env=self.SUDO)["version"], 999)
        self.assertEqual((self.t / "done").read_text(), "kiosk\n")
        self.assertEqual(self.leftovers(), [])

    def test_everything_else_is_refused_and_nothing_runs(self):
        run = f'echo x >"{self.t}/done"\n'
        self.release(setup=run)
        for bad in ("../9.8.7", "9.8.7/../x", "v9.8.7", "main", "", "--help", "9.8.7\n"):
            self.refused("update", bad, env=self.SUDO, contains="Ukendt version")
        self.refused("update", "9.8.7", contains="kiosk-brugeren")
        self.refused("update", "9.8.7", env={"SUDO_USER": "root"}, contains="kiosk-brugeren")
        self.refused("update", "1.1.1", env=self.SUDO, contains="kunne ikke hentes")
        current = re.search(r"^HELPER_VERSION = .*$", SRC.read_text(), re.M)[0]
        for helper, why in ((current + "\n", "allerede"), ("HELPER_VERSION = 1\n", "allerede"), ("nothing\n", "allerede"),
                            ("HELPER_VERSION = 999\ndef broken(:\n", "ikke hel"), ("HELPER_VERSION = 999\n#" + "x" * 1_000_001, "for stor")):
            self.release(helper=helper, setup=run)
            self.refused("update", "9.8.7", env=self.SUDO, contains=why)
        self.assertFalse((self.t / "done").exists())

    def test_a_failed_setup_is_reported(self):
        self.release(setup="echo det gik galt; exit 4\n")
        self.refused("update", "9.8.7", env=self.SUDO, contains="det gik galt")
        self.assertEqual(self.leftovers(), [])


class OtherTest(Machine):
    def test_backups_keep_three(self):
        self.install(self.web())
        folder = self.data / ".backup" / "web"
        folder.mkdir(parents=True)
        for name in ("20200101-000000.tar.gz", "20200102-000000.tar.gz", "20200103-000000.tar.gz"):
            (folder / name).write_bytes(b"")
        self.assertEqual(self.job(self.ok("app", "backup", "web"))["state"], "ok")
        self.assertEqual(len(self.ok("app", "backups", "web")["backups"]), 3)
        self.assertFalse((folder / "20200101-000000.tar.gz").exists())

    def test_services_only_from_roots_list(self):
        self.config({"services": [{"unit": "docker.service", "name": "Docker", "stop": False},
                                  {"unit": "cups.service", "name": "Printer", "stop": True}]})
        (self.fake / "units.json").write_text(json.dumps({"docker.service": {"LoadState": "loaded", "ActiveState": "active"},
                                                          "cups.service": {"LoadState": "loaded", "ActiveState": "active"}}))
        self.refused("service", "stop", "docker.service", contains="må ikke stoppes")
        self.refused("service", "restart", "ssh.service")
        self.ok("service", "restart", "docker.service")
        self.ok("service", "stop", "cups.service")
        self.assertEqual([c for c in self.calls() if c[0] == "systemctl" and c[1] != "show"],
                         [["systemctl", "restart", "docker.service"], ["systemctl", "stop", "cups.service"]])
        self.assertEqual(len(self.ok("list")["services"]), 2)

    def test_standby_apps_start_in_order_and_stop_in_reverse(self):
        for app_id, order in (("b-app", 20), ("a-app", 10)):
            self.install(self.web(id=app_id, mode="standby", order=order, ports=[], folders=[]))
        self.assertFalse(self.container("a-app")["State"]["Running"])
        self.assertEqual(self.container("a-app")["Args"][self.container("a-app")["Args"].index("--restart") + 1], "no")
        self.assertEqual(self.ok("apps", "standby", "start")["done"], ["a-app", "b-app"])
        self.assertEqual(self.ok("apps", "standby", "stop")["done"], ["b-app", "a-app"])

    def test_failed_backup_still_starts_the_app(self):
        self.install(self.web())
        locked = self.data / "web" / "html" / "private"
        locked.mkdir()
        (locked / "f").write_text("x")
        locked.chmod(0)
        try:
            job = self.job(self.ok("app", "backup", "web"))
        finally:
            locked.chmod(0o700)
        self.assertEqual(job["state"], "failed")
        self.assertTrue(self.container("web")["State"]["Running"])
        self.assertEqual([n for n in os.listdir(self.data / ".backup" / "web")], [])

    def test_read_only_commands(self):
        (self.t / "dev" / "ttyUSB0").write_text("")
        (self.t / "dev/serial/by-id/usb-Silicon_Labs_CP2102N-if00-port0").symlink_to("../../ttyUSB0")
        hw = self.ok("hardware")
        self.assertEqual(hw["usb"], [{"path": "/dev/serial/by-id/usb-Silicon_Labs_CP2102N-if00-port0", "target": "/dev/ttyUSB0",
                                      "name": "Silicon Labs CP2102N"}])
        self.assertTrue(hw["kernel"])
        self.assertEqual({a["catalog"] for a in self.ok("catalog")["apps"]}, {"homeassistant", "zigbee2mqtt", "mosquitto"})
        reply = self.ok("app", "install", stdin=self.web())
        self.assertIn("Henter programmet", self.ok("log", "job", reply["job"])["log"])
        self.assertEqual(self.ok("log", "docker", "web")["log"].strip(), "log of web")
        self.assertIn("web", self.ok("stats"))
        self.refused("log", "service", "ssh.service")

    def test_no_docker_is_reported_plainly(self):
        (self.t / "bin" / "docker").unlink()
        listed = self.ok("list")
        self.assertEqual(listed["docker"], {"installed": False, "ok": False, "items": []})
        self.refused("app", "install", stdin=self.web(), contains="ikke installeret")


class StandbyTest(Machine):
    """Standby apps and services: one order, a clear "main server is down" before any start, never by themselves."""

    def standby_setup(self, down_file=False, **units):
        conf = {"standby_services": [{"unit": "vm.service", "name": "VM", "order": 15},
                                     {"unit": "late.service", "order": 30}, {"unit": "--bad", "order": 1}, "junk"]}
        if down_file:
            conf["main_down_file"] = str(self.t / "down.json")
        self.config(conf)
        (self.fake / "units.json").write_text(json.dumps({u: {"LoadState": "loaded", "ActiveState": "inactive",
                                                              "UnitFileState": "disabled", **units.get(u.split(".")[0], {})}
                                                          for u in ("vm.service", "late.service")}))
        for app_id, order in (("b-app", 20), ("a-app", 10)):
            self.install(self.web(id=app_id, mode="standby", order=order, ports=[], folders=[]))

    def down(self, data, age=0):
        path = self.t / "down.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        os.utime(path, (time.time() - age, time.time() - age))

    def unit_calls(self):
        return [c[1:] for c in self.calls() if c[0] == "systemctl" and c[1] != "show"]

    def starts(self):
        """Every way the web page can start a standby app or service."""
        return [("app", "start", "a-app"), ("app", "restart", "a-app"), ("docker", "start", "a-app"),
                ("service", "start", "vm.service"), ("service", "restart", "vm.service"), ("apps", "standby", "start")]

    def test_services_and_apps_share_one_order(self):
        self.standby_setup(late={"Fail": True})
        reply = self.ok("apps", "standby", "start")
        self.assertEqual(reply["done"], ["a-app", "vm.service", "b-app"])
        self.assertEqual([f["id"] for f in reply["failed"]], ["late.service"])
        self.assertIn("failed", reply["failed"][0]["error"])
        self.assertTrue(self.container("b-app")["State"]["Running"])
        self.assertEqual(self.ok("apps", "standby", "stop")["done"], ["late.service", "b-app", "vm.service", "a-app"])
        self.assertEqual(self.unit_calls(), [["start", "vm.service"], ["start", "late.service"],
                                             ["stop", "--no-block", "late.service"], ["stop", "--no-block", "vm.service"]])
        listed = self.ok("list")
        self.assertEqual([(u["unit"], u["name"], u["order"]) for u in listed["standby_services"]],
                         [("vm.service", "VM", 15), ("late.service", "late.service", 30)])
        self.assertIsNone(listed["main_down"])
        self.ok("service", "start", "vm.service")
        self.ok("service", "stop", "vm.service")
        self.refused("service", "start", "other.service", contains="Ukendt")
        self.assertEqual(self.ok("log", "service", "vm.service")["log"], "")

    def test_start_needs_a_fresh_clear_down(self):
        self.standby_setup(down_file=True)
        self.install(self.web(id="plain", ports=[], folders=[]))
        self.ok("app", "stop", "plain")
        unclear = {"missing": None, "not json": "{oops", "not a bool": {"down": "yes"}, "no field": {"state": "down"},
                   "too old": ({"down": True}, 301), "from the future": ({"down": True}, -400)}
        for case, data in unclear.items():
            with self.subTest(case=case):
                (self.t / "down.json").unlink(missing_ok=True)
                if data is not None:
                    self.down(*(data if isinstance(data, tuple) else (data,)))
                for args in self.starts():
                    self.refused(*args, contains="ikke sikkert")
                self.assertIsNone(self.ok("list")["main_down"])
        self.down({"down": False})
        for args in self.starts():
            self.refused(*args, contains="kører")
        self.assertIs(self.ok("list")["main_down"], False)
        self.assertEqual(self.unit_calls(), [])
        self.assertFalse(any(self.container(a)["State"]["Running"] for a in ("a-app", "b-app")))
        # Stopping and apps that are not standby never need it.
        self.ok("app", "start", "plain")
        self.ok("service", "stop", "vm.service")
        self.ok("apps", "standby", "stop")
        # A symlink to a good file, or a fifo, is not trusted.
        good = self.t / "outside" / "down.json"
        good.write_text(json.dumps({"down": True}))
        (self.t / "down.json").unlink()
        (self.t / "down.json").symlink_to(good)
        self.refused("app", "start", "a-app", contains="ikke sikkert")
        (self.t / "down.json").unlink()
        os.mkfifo(self.t / "down.json")
        self.refused("app", "start", "a-app", contains="ikke sikkert")
        (self.t / "down.json").unlink()
        self.down({"down": True}, age=200)
        self.assertIs(self.ok("list")["main_down"], True)
        self.ok("service", "start", "vm.service")
        self.ok("app", "start", "a-app")
        self.assertEqual(self.ok("apps", "standby", "start")["done"], ["a-app", "vm.service", "b-app", "late.service"])

    def test_uanset_only_for_root_itself(self):
        self.standby_setup(down_file=True)
        for env in ({"SUDO_USER": "kiosk", "SUDO_UID": "1000"}, {"SUDO_UID": "1000"}, {"SUDO_USER": "kiosk"}):
            self.refused("apps", "standby", "start", "--uanset", env=env, contains="root direkte")
        self.refused("apps", "standby", "start", contains="ikke sikkert")
        for args in (("app", "start", "a-app", "--uanset"), ("apps", "standby", "stop", "--uanset"),
                     ("apps", "standby", "--uanset", "start"), ("service", "start", "vm.service", "--uanset")):
            self.refused(*args, contains="Ukendt")
        self.assertEqual(self.unit_calls(), [])
        self.assertEqual(self.ok("apps", "standby", "start", "--uanset")["done"], ["a-app", "vm.service", "b-app", "late.service"])

    def test_standby_never_starts_by_itself_after_a_reboot(self):
        self.standby_setup(vm={"UnitFileState": "enabled"}, late={"UnitFileState": "enabled-runtime"})
        self.assertEqual([u["enabled"] for u in self.ok("list")["standby_services"]], [True, True])
        self.ok("recover")
        self.assertEqual(self.unit_calls(), [["disable", "vm.service"], ["disable", "late.service"]])
        self.assertEqual([u["enabled"] for u in self.ok("list")["standby_services"]], [False, False])
        for app_id in ("a-app", "b-app"):
            args = self.container(app_id)["Args"]
            self.assertEqual(args[args.index("--restart") + 1], "no")
            self.assertFalse(self.container(app_id)["State"]["Running"])

    def test_boot_stops_standby_services_unless_the_main_server_is_down(self):
        self.standby_setup(down_file=True, vm={"UnitFileState": "enabled", "ActiveState": "active"})
        stops = [["stop", "--no-block", "vm.service"], ["stop", "--no-block", "late.service"]]
        self.down({"down": True})
        self.ok("recover", "--boot")
        self.assertEqual(self.unit_calls(), [["disable", "vm.service"]])
        self.down({"down": True}, age=301)
        self.ok("recover", "--boot")
        self.assertEqual(self.unit_calls()[1:], stops)
        # Not at boot, or asked for by the web page: a takeover may be going on, so nothing is stopped.
        self.ok("recover")
        self.refused("recover", "--boot", env={"SUDO_USER": "kiosk"}, contains="når maskinen starter")
        self.assertEqual(self.unit_calls()[1:], stops)
        setup = (ROOT / "scripts" / "setup-machine.sh").read_text()
        self.assertIn("RemainAfterExit=yes\nExecStart=$HELPER recover --boot\n", setup)

    def test_docker_is_not_restarted_under_a_running_reserve(self):
        self.standby_setup()
        self.config({"services": [{"unit": "docker.service", "name": "Docker", "stop": True}]})
        self.foreign("aihub-reserve")
        for verb in ("restart", "stop"):
            self.refused("service", verb, "docker.service", contains="låste container aihub-reserve")
        state = self.state()
        state["containers"][-1]["State"] = {"Status": "exited", "Running": False}
        self.docker_state(state)
        self.ok("app", "start", "a-app")
        for verb in ("restart", "stop"):
            self.refused("service", verb, "docker.service", contains="reserven a-app")
        self.assertEqual(self.unit_calls(), [])
        self.ok("app", "stop", "a-app")
        self.ok("service", "restart", "docker.service")


class ReviewTest(Machine):
    """One test per finding from the review on 26/12."""

    def standby_app(self, app_id="sb"):
        self.install(self.web(id=app_id, mode="standby", ports=[], folders=[]))

    def test_main_down_file_others_can_change_is_not_trusted(self):
        down = self.t / "down.json"
        down.write_text(json.dumps({"down": True}))
        self.config({"main_down_file": str(down)})
        self.standby_app()
        down.chmod(0o666)
        self.refused("app", "start", "sb", contains="ikke sikkert")
        self.assertIsNone(self.ok("list")["main_down"])
        down.chmod(0o644)
        self.ok("app", "start", "sb")

    def test_host_folders_exactly_as_listed_and_checked_before_every_start(self):
        share = self.t / "outside" / "share"
        (share / "sub").mkdir(parents=True)
        self.write_paths({str(share): os.ST_NOSUID | os.ST_NODEV})
        self.config({"host_paths": [{"path": str(share), "rw": True}]})
        nested = [{"name": "a", "path": "/a", "host": str(share)}, {"name": "b", "path": "/b", "host": str(share / "sub")}]
        self.refused("app", "install", stdin=self.web(id="nas", ports=[], folders=nested), contains="inden i den")
        self.config({"host_paths": [{"path": str(share), "rw": True}, str(share / "sub")]})
        self.refused("app", "install", stdin=self.web(id="nas", ports=[], folders=nested[:1]), contains="overlapper")
        self.config({"host_paths": [{"path": str(share), "rw": True}]})
        (self.t / "outside").chmod(0o777)
        self.refused("app", "install", stdin=self.web(id="nas", ports=[], folders=nested[:1]), contains="andre end root")
        (self.t / "outside").chmod(0o755)
        self.install(self.web(id="nas", ports=[], folders=nested[:1]))
        # Swapped for a symlink to / later (by anyone): no start, restart or boot may mount it.
        share.rename(self.t / "outside" / "real")
        share.symlink_to("/")
        self.refused("app", "restart", "nas", contains="genvej")
        self.refused("docker", "restart", "nas", contains="genvej")
        self.ok("recover")
        self.assertFalse(self.container("nas")["State"]["Running"])
        self.refused("app", "start", "nas", contains="genvej")

    def test_writable_host_folders_need_nosuid_and_nodev(self):
        share = self.t / "outside" / "share"
        share.mkdir()
        self.config({"host_paths": [{"path": str(share), "rw": True}]})
        spec = lambda app_id, ro: self.web(id=app_id, ports=[], folders=[{"name": "a", "path": "/a", "host": str(share), "ro": ro}])
        for flags in (0, os.ST_NOSUID, os.ST_NODEV):
            self.write_paths({str(share): flags})
            self.refused("app", "install", stdin=spec("nas", False), contains="nosuid og nodev")
        self.install(spec("reader", True))
        self.write_paths({str(share): os.ST_NOSUID | os.ST_NODEV})
        self.install(spec("nas", False))
        # Mounted differently later: not started again, and stopped when Docker started it at boot.
        self.write_paths({str(share): 0})
        self.refused("app", "restart", "nas", contains="nosuid og nodev")
        self.ok("recover")
        self.assertFalse(self.container("nas")["State"]["Running"])
        self.assertTrue(self.container("reader")["State"]["Running"])

    def test_recover_removes_only_half_written_backups(self):
        self.install(self.web())
        self.ok("app", "backup", "web")
        folder = self.data / ".backup" / "web"
        kept = {n.name for n in folder.iterdir()} | {".notes.tmp", "20261226-101010.tar.gz.tmp"}
        for name in kept | {".20261226-101010.tar.gz.tmp"}:
            (folder / name).touch()
        with open(pathlib.Path(self.patch["STATE"]) / "locks" / "web.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # what a running job holds
            self.ok("recover")
            self.assertTrue((folder / ".20261226-101010.tar.gz.tmp").exists())
        self.ok("recover")
        self.assertEqual({n.name for n in folder.iterdir()}, kept)

    def test_containers_cannot_make_device_files_or_file_capabilities(self):
        self.install(self.web())
        self.install({"catalog": "homeassistant"})
        for app_id in ("web", "homeassistant"):
            args = self.container(app_id)["Args"]
            dropped = [args[i + 1] for i, a in enumerate(args) if a == "--cap-drop"]
            self.assertTrue({"MKNOD", "SETFCAP"} <= set(dropped), (app_id, dropped))

    def test_boot_recovery_never_starts_a_standby_app(self):
        self.standby_app()
        self.ok("app", "start", "sb")
        state = self.state()
        for c in state["containers"]:
            if c["Name"] == "/sb":
                c["State"].update(Status="exited", Running=False)
        self.docker_state(state)
        jid = "20261226-101010-abcdef"
        (pathlib.Path(self.patch["STATE"]) / "jobs" / f"{jid}.json").write_text(json.dumps(
            {"id": jid, "app": "sb", "what": "backup", "state": "running", "t": time.time(), "was_running": True, "phase": None}))
        self.ok("recover")
        self.assertFalse(self.container("sb")["State"]["Running"])
        self.assertIn("stoppet", self.job({"job": jid})["error"])

    def test_locked_images_cannot_be_used_under_another_name(self):
        self.config({"locked_containers": ["vault"]})
        self.foreign("aihub-reserve", "aihub-reserve:latest")
        self.foreign("vault", "vault:1")
        for image in ("index.docker.io/library/aihub-reserve:latest", "index.docker.io/aihub-reserve:1",
                      "registry-1.docker.io/library/aihub-reserve:2", "INDEX.DOCKER.IO/aihub-reserve:1"):
            self.refused("app", "install", stdin=self.web(image=image), contains="")
        self.docker_state(registry={"evil/x:1": "sha256:aihub-reserve", "alias/v:1": "sha256:vault"})
        for image in ("evil/x:1", "alias/v:1"):
            job = self.install(self.web(image=image), ok=False)
            self.assertIn("låst", job["error"])
            self.assertIsNone(self.container("web"))

    def test_reserve_unit_cannot_be_started_or_restarted(self):
        self.config({"services": [{"unit": "aihub-reserve.service", "name": "Reserven", "stop": False}]})
        (self.fake / "units.json").write_text(json.dumps({"aihub-reserve.service": {"LoadState": "loaded"}}))
        for verb in ("start", "restart", "stop"):
            self.refused("service", verb, "aihub-reserve.service", contains="låst")
        self.assertEqual([c for c in self.calls() if c[0] == "systemctl" and c[1] != "show"], [])
        self.assertNotIn("aihub-reserve.service", (ROOT / "scripts" / "setup-machine.sh").read_text())

    def test_create_lock_not_taken_in_time_fails_and_leaves_nothing(self):
        import fcntl
        self.patch["CREATE_WAIT"] = 0.3
        self.write_paths()
        locks = pathlib.Path(self.patch["STATE"]) / "locks"
        locks.mkdir(parents=True, mode=0o700, exist_ok=True)
        with open(locks / "_create.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            job = self.install(self.web(), ok=False)
        self.assertIn("i gang", job["error"])
        self.assertIsNone(self.container("web"))
        self.assertFalse((self.data / "web").exists())

    def test_catalog_file_gets_its_owner(self):
        from unittest import mock
        m = load_module()
        m.CATALOG, m.ROOT_UID, m.DATA = str(CATALOG), os.stat(CATALOG).st_uid, str(self.data)
        entry = m.load_catalog()["mosquitto"]
        spec = {"id": "mosquitto", "user": "", "folders": [{"name": f["name"], "path": f["path"]} for f in entry["folders"]]}
        with mock.patch.object(m.os, "fchown") as chown:
            m.ensure_dirs(spec, entry)
        self.assertEqual([c.args[1:] for c in chown.call_args_list], [(1883, 1883)])
        self.assertEqual(stat.S_IMODE(os.stat(self.data / "mosquitto" / "config" / "passwd").st_mode), 0o600)

    def test_backup_says_what_it_does_not_hold(self):
        share = self.t / "outside" / "share"
        share.mkdir()
        self.write_paths({str(share): os.ST_NOSUID | os.ST_NODEV})
        self.config({"host_paths": [{"path": str(share), "rw": True}]})
        host = {"name": "data", "path": "/data", "host": str(share)}
        self.install(self.web(id="nas", ports=[], folders=[host]))
        before = len([c for c in self.calls() if c[:2] == ["docker", "stop"]])
        job = self.job(self.ok("app", "backup", "nas"))
        self.assertEqual(job["state"], "failed")
        self.assertIn(str(share), job["error"])
        self.assertEqual(len([c for c in self.calls() if c[:2] == ["docker", "stop"]]), before)  # not stopped for nothing
        self.assertEqual(self.ok("app", "backups", "nas")["backups"], [])
        self.install(self.web(id="mix", ports=[], folders=[host, {"name": "own", "path": "/own"}]))
        job = self.job(self.ok("app", "backup", "mix"))
        self.assertEqual(job["state"], "ok", job)
        self.assertIn(f"Ikke med i backuppen: {share}", self.ok("log", "job", job["id"])["log"])

    def test_restore_keeps_folder_modes(self):
        self.install(self.web())
        html = self.data / "web" / "html"
        (html / "css").mkdir(mode=0o755)
        (html / "css").chmod(0o755)
        (html / "index.html").write_text("old")
        (html / "index.html").chmod(0o666)
        (html / "shared").mkdir()
        (html / "shared").chmod(0o777)
        self.assertEqual(self.job(self.ok("app", "backup", "web"))["state"], "ok")
        (html / "index.html").write_text("new")
        name = self.ok("app", "backups", "web")["backups"][0]["file"]
        self.assertEqual(self.job(self.ok("app", "restore", "web", name))["state"], "ok")
        self.assertEqual((html / "index.html").read_text(), "old")
        self.assertEqual(stat.S_IMODE((html / "index.html").stat().st_mode), 0o664)  # the group may write, others not
        self.assertEqual(stat.S_IMODE((html / "shared").stat().st_mode), 0o775)
        self.assertIsNone(self.ok("list")["jobs"][0]["warning"])
        for folder in (html, html / "css"):
            self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o755, folder)

    def test_images_that_were_here_before_are_not_cleaned(self):
        self.docker_state(images={"sha256:alp": {"RepoTags": ["alpine:latest"]}}, registry={"alpine:latest": "sha256:alp"})
        self.install(self.web(image="alpine:latest"))
        self.ok("app", "remove", "web")
        self.assertEqual(self.ok("images", "clean")["removed"], [])
        self.assertIn("sha256:alp", self.state()["images"])

    def test_data_of_a_removed_app_can_be_put_back(self):
        self.install(self.web())
        (self.data / "web" / "html" / "file.txt").write_text("mine")
        removed = self.ok("app", "remove", "web")["removed"]
        self.refused("data", "restore", removed, "web", contains="Installér")
        self.install(self.web())
        self.refused("data", "restore", removed, "web", contains="Stop appen")
        self.ok("app", "stop", "web")
        self.refused("data", "restore", "web-20000101-000000", "web", contains="Ukendt")
        reply = self.ok("data", "restore", removed, "web")
        self.assertEqual((self.data / "web" / "html" / "file.txt").read_text(), "mine")
        self.assertEqual([r["name"] for r in self.ok("list")["removed"]], [reply["moved"]])
        # A folder that became a symlink is never put back.
        self.ok("app", "remove", "web")
        removed = self.ok("list")["removed"][0]["name"]
        self.install(self.web())
        self.ok("app", "stop", "web")
        trick = self.data / ".removed" / removed
        shutil.rmtree(trick / "html")
        (trick / "html").symlink_to(self.t / "outside")
        self.refused("data", "restore", removed, "web", contains="genvej")
        self.assertTrue((self.data / "web" / "html").is_dir() and not (self.data / "web" / "html").is_symlink())

    def test_install_that_crashes_right_away_fails(self):
        self.docker_state(registry={"crashy:1": "sha256:crashy"}, crash=["sha256:crashy"])
        job = self.install(self.web(image="crashy:1"), ok=False)
        self.assertIn("stoppede igen", job["error"])
        self.assertTrue(self.ok("app", "get", "web")["app"])  # kept, so its log can be read
        self.assertIsNotNone(self.container("web"))

    def test_failed_install_leaves_no_empty_folder(self):
        self.config({"min_free_gb": 10 ** 9})
        job = self.install(self.web(), ok=False)
        self.assertIn("ledig", job["error"])
        self.assertFalse((self.data / "web").exists())

    def test_backups_of_removed_apps_can_be_seen_and_deleted(self):
        self.install(self.web())
        self.assertEqual(self.job(self.ok("app", "backup", "web"))["state"], "ok")
        self.refused("data", "delete", "web-backup", contains="Ukendt")  # the app still exists
        removed = self.ok("app", "remove", "web")["removed"]
        rows = {r["name"]: r for r in self.ok("list")["removed"]}
        self.assertEqual(set(rows), {removed, "web-backup"})
        self.assertEqual((rows["web-backup"]["kind"], rows["web-backup"]["backups"]), ("backup", 1))
        for bad in ("-backup", "../web-backup", "web"):
            self.refused("data", "delete", bad, contains="Ukendt")
        self.ok("data", "delete", "web-backup")
        self.assertFalse((self.data / ".backup" / "web").exists())
        self.assertEqual([r["name"] for r in self.ok("list")["removed"]], [removed])

    def test_images_clean_reports_an_image_with_another_name(self):
        self.docker_state(images={"sha256:ng": {"RepoTags": ["nginx:alpine", "localhost:5000/t:1"]},
                                  "sha256:o1": {"RepoTags": []}, "sha256:o2": {"RepoTags": ["oldapp:1"]}})
        state = pathlib.Path(self.patch["STATE"])
        state.mkdir(mode=0o700, exist_ok=True)
        (state / "images.json").write_text(json.dumps({"images": {"sha256:ng": "nginx:alpine", "sha256:o1": "oldapp:1",
                                                                  "sha256:o2": "oldapp:1"}}))
        reply = self.ok("images", "clean")
        self.assertEqual(reply["removed"], ["oldapp:1"])
        self.assertEqual([f["image"] for f in reply["failed"]], ["nginx:alpine"])
        self.assertIn("multiple repositories", reply["failed"][0]["error"])
        self.assertEqual(set(self.state()["images"]), {"sha256:ng"})
        self.assertEqual(json.loads((state / "images.json").read_text())["images"], {"sha256:ng": "nginx:alpine"})


if __name__ == "__main__":
    unittest.main()
