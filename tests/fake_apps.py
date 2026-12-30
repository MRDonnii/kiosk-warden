"""The built helper with the apps modules against a fake Docker, apt, systemctl, virsh and systemd-run in a temporary folder.

The fake keeps its state in a file, so a job can be run in a child that is killed halfway (a power cut) and the parent
still sees what Docker was left with. Compose files in the tests are JSON, which is also YAML; "config" mimics what
"docker compose config --format json" does to them: $ written as $$, ${NAME} filled in, env files read from the folder.
Nothing here touches the machine.
"""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import root_build  # noqa: E402

MODULES = ["60_feature.py", "61_budget.py", "62_store.py", "63_stack.py"]


class FakeHost:
    def __init__(self, folder):
        self.path = folder / "fake.json"
        self.folder = folder
        self.save({"containers": [], "images": {}, "registry": {}, "volumes": {}, "calls": [], "units": {}, "packages": [],
                   "crash": [], "pull_fail": [], "users": {}, "replies": {}, "queued": [], "restarts": {}})
        self.die_on = None  # a substring of a command: the process is gone when it comes (power cut)
        self.fail_on = {}   # substring -> (code, text)
        self.hook = {}      # substring -> function to call when the command comes

    def load(self):
        return json.loads(self.path.read_text())

    def save(self, state):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        os.replace(tmp, self.path)

    def set(self, **changes):
        state = self.load()
        state.update(changes)
        self.save(state)

    def calls(self, start=""):
        return [c for c in self.load()["calls"] if " ".join(c).startswith(start)]

    # -- the helper's run()
    def __call__(self, args, timeout=20, merge=True, log=None):
        args = [str(a) for a in args]
        state = self.load()
        state["calls"].append(args)
        self.save(state)
        line = " ".join(args)
        if self.die_on and self.die_on in line:
            os._exit(9)
        for text, work in list(self.hook.items()):
            if text in line:
                work(args)
        for text, reply in self.fail_on.items():
            if text in line:
                return reply
        state = self.load()
        code, out = self.answer(state, args)
        self.save(state)
        if log:
            log.write(out)
            log.flush()
        return code, out

    def answer(self, state, args):
        if args[0] == "docker":
            return self.docker(state, args[1:])
        if args[0] == "systemd-run":
            state["queued"].append(args[-1])
            return 0, ""
        if args[0] == "systemctl":
            return self.systemctl(state, args[1:])
        if args[0] == "dpkg-query":
            return (0, "installed") if args[-1] in state["packages"] else (1, "")
        if args[0] == "dpkg" and args[1] == "--compare-versions":
            number = lambda v: [int(n) for n in re.findall(r"[0-9]+", v)]
            return (0 if number(args[2]) < number(args[4]) else 1), ""
        for text, reply in state["replies"].items():
            if text in " ".join(args):
                return tuple(reply)
        return 0, ""

    def systemctl(self, state, args):
        verb, units = args[0], [a for a in args[1:] if not a.startswith("--")]
        if verb == "show":
            unit = state["units"].get(units[0], {})
            return 0, "".join(f"{k}={v}\n" for k, v in {"LoadState": "loaded" if units[0] in state["units"] else "not-found",
                                                         "ActiveState": "inactive", "UnitFileState": "", **unit}.items())
        for name in units:
            unit = state["units"].setdefault(name, {})
            if verb == "mask":
                unit["UnitFileState"] = "masked"
            elif verb == "unmask":
                unit["UnitFileState"] = "disabled"
            elif verb == "enable":
                unit.update(UnitFileState="enabled", ActiveState="active")
            elif verb in ("disable", "stop"):
                unit.update(ActiveState="inactive")
            elif verb == "start":
                unit.update(ActiveState="active")
        return 0, ""

    # -- docker
    def docker(self, state, args):
        if args[0] == "compose":
            return self.compose(state, args[1:])
        if args[0] == "ps":
            label = next((a.split("=", 1)[1] for a in args if a.startswith("label=")), None)
            ids = []
            for c in state["containers"]:
                if label:
                    key, _, value = label.partition("=")
                    if key not in c["Config"]["Labels"] or value and c["Config"]["Labels"][key] != value:
                        continue
                ids.append(c["Id"])
            return 0, "\n".join(ids)
        if args[0] == "inspect":
            found = [c for c in state["containers"] if c["Id"] in args]
            for c in found:  # a crashing program has restarted again every time somebody looks
                if c.get("Service") in state["crash"] and c["State"]["Running"]:
                    c["RestartCount"] += 1
            return 0, json.dumps(found)
        if args[0] == "info":
            return 0, str(self.folder)
        if args[0] == "version":
            return 0, "29.1.3"
        if args[:2] == ["image", "inspect"]:
            ref = args[-1]
            image = state["images"].get(ref)
            if not image:
                return 1, "No such image"
            if "--format" in args:
                return 0, state["users"].get(ref, "") + "\n"
            return 0, json.dumps([{"Id": image, "RepoTags": [ref], "Size": 1000}])
        if args[0] == "pull":
            ref = args[1]
            if ref in state["pull_fail"]:
                return 1, "manifest unknown"
            state["images"][ref] = state["registry"].get(ref, "sha256:" + hashlib.sha256(ref.encode()).hexdigest())
            return 0, ""
        if args[0] == "tag":
            state["images"][args[2]] = args[1]
            return 0, ""
        if args[:2] == ["volume", "ls"]:
            project = next(a for a in args if a.startswith("label=")).rsplit("=", 1)[1]
            return 0, "\n".join(n for n, v in state["volumes"].items() if v["project"] == project)
        if args[:2] == ["volume", "rm"]:
            state["volumes"].pop(args[2], None)
            return 0, ""
        if args[0] == "rm":
            state["containers"] = [c for c in state["containers"] if c["Id"] not in args]
            return 0, ""
        return 0, ""

    def compose(self, state, args):
        if args[0] == "version":
            return state["replies"].get("compose version", (0, "v2.40.3"))
        flags, rest = {}, list(args)
        while rest and rest[0].startswith("-"):
            flag = rest.pop(0)
            flags[flag] = rest.pop(0)
        verb = rest[0]
        project = flags["-p"]
        mine = [c for c in state["containers"] if c["Config"]["Labels"].get("com.docker.compose.project") == project]
        if verb == "down":
            state["containers"] = [c for c in state["containers"] if c not in mine]
            return 0, ""
        if verb == "stop":
            for c in mine:
                c["State"].update(Running=False, Status="exited", ExitCode=0)
            return 0, ""
        if verb == "logs":
            return 0, "web  | log line\n"
        if verb != "up":
            return 1, "unknown verb"
        doc = json.loads(pathlib.Path(flags["-f"]).read_text().replace("$$", "$"))
        start = "-d" in rest
        volumes = doc.get("volumes", {})
        for name, service in doc["services"].items():
            sources = [m["source"] for m in service.get("volumes", []) if m["type"] == "bind"]
            sources += [volumes[m["source"]]["driver_opts"]["device"] for m in service.get("volumes", []) if m["type"] == "volume"]
            for source in sources:
                if not os.path.isdir(source) and not source.startswith("/etc/"):
                    return 1, f"invalid mount config: bind source path does not exist: {source}"
            if service["image"] not in state["images"]:
                return 1, "No such image"
        for name, row in volumes.items():
            state["volumes"][f"{project}_{name}"] = {"project": project, "device": row["driver_opts"]["device"]}
        for name, service in doc["services"].items():
            cname = service.get("container_name") or f"{project}-{name}-1"
            state["containers"] = [c for c in state["containers"] if c["Name"] != "/" + cname]
            bindings = {}
            for port in service.get("ports", []):
                bindings.setdefault(f"{port['target']}/{port['protocol']}", []).append({"HostPort": port["published"]})
            state["containers"].append({
                "Id": hashlib.sha256((cname + str(len(state["calls"]))).encode()).hexdigest(), "Name": "/" + cname,
                "Service": name, "Image": state["images"][service["image"]], "RestartCount": 0,
                "Config": {"Image": service["image"], "Labels": {**service.get("labels", {}),
                           "com.docker.compose.project": project, "com.docker.compose.service": name}},
                "State": {"Running": start, "Status": "running" if start else "created", "ExitCode": 0},
                "HostConfig": {"PortBindings": bindings, "RestartPolicy": {"Name": service.get("restart", "")}}, "Mounts": []})
        return 0, ""


class FakeSubprocess:
    """Stands in for the subprocess module inside the helper: compose config, and apt with its output in the job's log."""
    PIPE, STDOUT, DEVNULL = subprocess.PIPE, subprocess.STDOUT, subprocess.DEVNULL
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, host):
        self.host = host
        self.configs = []  # (compose text, variables) of every "compose config"
        self.envs = []     # (command, environment) of the commands run with their own environment

    def run(self, args, **kwargs):
        if "config" in args and "compose" in args:
            return self.config(args)
        self.envs.append((list(args), kwargs.get("env") or {}))
        code, out = self.host(args)
        stream = kwargs.get("stdout")
        if stream not in (None, self.PIPE, self.DEVNULL):
            stream.write(out)
        return subprocess.CompletedProcess(args, code, out.encode(), b"")

    def config(self, args):
        folder = pathlib.Path(args[args.index("--project-directory") + 1])
        text = (folder / "compose.yaml").read_text()
        values = dict(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*)='(.*)'$", (folder / ".vars").read_text(), re.M))
        self.configs.append((text, values))

        def fail(message):
            return subprocess.CompletedProcess(args, 1, b"", message.encode())

        try:
            doc = json.loads(text)
        except ValueError:
            return fail("yaml: line 1: did not find expected node content")
        unset = []

        def fill(value):
            if isinstance(value, str):
                def one(match):
                    if match[0] == "$$":
                        return "$"
                    name = match[1] or match[3]
                    if name in values:
                        return values[name]
                    if match[2] is None:
                        unset.append(name)
                    return match[2] or ""
                return re.sub(r"\$\$|\$\{([A-Za-z_]\w*)(?::-([^}]*))?\}|\$([A-Za-z_]\w*)", one, value)
            if isinstance(value, list):
                return [fill(v) for v in value]
            if isinstance(value, dict):
                return {k: fill(v) for k, v in value.items()}
            return value

        doc = fill(doc)
        for service in (doc.get("services") or {}).values():
            for name in service.pop("env_file", []):
                path = folder / name
                if name.startswith("/") or not path.is_file():  # the sandbox shows no files of the machine
                    return fail(f"env file {name} not found: stat {name}: no such file or directory")
                rows = dict(re.findall(r"^([A-Za-z_]\w*)='(.*)'$", path.read_text(), re.M))
                service["environment"] = {**rows, **service.get("environment", {})}

        def escape(value):
            if isinstance(value, str):
                return value.replace("$", "$$")
            if isinstance(value, list):
                return [escape(v) for v in value]
            if isinstance(value, dict):
                return {k: escape(v) for k, v in value.items()}
            return value

        warnings = "".join(f'time="x" level=warning msg="The \\"{n}\\" variable is not set. Defaulting to a blank string."\n'
                           for n in unset)
        return subprocess.CompletedProcess(args, 0, json.dumps(escape(doc)).encode(), warnings.encode())


def compose(services, **top):
    return json.dumps({"services": services, **top})


def web(**extra):
    """One small service with a data folder and a port."""
    return {"image": "nginx:1.29", "ports": [{"target": 80, "published": "8200", "protocol": "tcp"}],
            "volumes": [{"type": "bind", "source": "./data", "target": "/data"}], **extra}


class AppsCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(os.path.realpath(tmp.name))
        for name in ("state", "srv", "etc", "fake", "dev/dri", "dev/net", "dev/serial/by-id", "cg", "proc"):
            (self.t / name).mkdir(parents=True, exist_ok=True)
        for name in ("srv", "state"):
            os.chmod(self.t / name, 0o700)
        (self.t / "big").mkdir(mode=0o755)
        os.chmod(self.t / "big", 0o755)
        (self.t / "dev/net/tun").touch()
        self.host = FakeHost(self.t / "fake")
        self.m = m = root_build.load(only=MODULES)
        self.data = self.t / "srv" / "kiosk-apps"
        self.big = self.t / "big"
        m.STATE, m.DATA, m.APPS = str(self.t / "state" / "kw"), str(self.data), str(self.t / "etc" / "apps")
        m.CONFIG, m.STANDBY = str(self.t / "etc" / "machine.json"), str(self.t / "etc" / "none.json")
        m.CATALOG = str(self.t / "etc" / "catalog.json")
        m.ROOT_UID, m.DEV_ROOT = os.getuid(), str(self.t)
        m.RESERVE_ROOT, m.RESERVE_OPEN = str(self.t / "reserve"), str(self.t / "reserve" / "kiosk")
        m.ZIGBEE_ROOT, m.DRIVES = str(self.t / "zigbee"), str(self.t / "drev")
        m.STORE = str(self.t / "store")
        m.STACK_SANDBOX = False
        m.VERIFY_SECONDS, m.POLL, m.QUEUE_TIMEOUT, m.CREATE_WAIT = 0.05, 0.01, 60, 1
        m.BUDGET_MEMINFO, m.BUDGET_PROC, m.BUDGET_CGROUP = str(self.t / "meminfo"), str(self.t / "proc"), str(self.t / "cg")
        m.FEATURE_NET_AUTOSTART = str(self.t / "etc" / "default.xml")
        m.run = self.host
        m.subprocess = self.sub = FakeSubprocess(self.host)
        self.busy = set()
        m.port_busy = lambda port, proto: port in self.busy
        m.timezone = lambda: "Europe/Copenhagen"
        self.filer_flags, statvfs = os.ST_NOSUID | os.ST_NODEV, os.statvfs  # how the "big" place's shared files are mounted
        fake = mock.patch.object(os, "statvfs", lambda path: types.SimpleNamespace(f_flag=self.filer_flags)
                                 if str(path).startswith(str(self.big / "filer")) else statvfs(path))
        fake.start()
        self.addCleanup(fake.stop)
        self.stdin = None
        m.read_stdin = lambda: self.stdin
        self.memory(32000, 24000)
        self.config()

    # -- helpers
    def memory(self, total_mb, available_mb):
        (self.t / "meminfo").write_text(f"MemTotal: {total_mb * 1024} kB\nMemFree: 1 kB\nMemAvailable: {available_mb * 1024} kB\n")

    def config(self, **data):
        path = pathlib.Path(self.m.CONFIG)
        data.setdefault("min_free_gb", 0)
        data.setdefault("places", [{"id": "big", "name": "Stort drev", "path": str(self.big), "min_free_gb": 0}])
        path.write_text(json.dumps(data))
        path.chmod(0o644)

    def cmd(self, *args, stdin=None):
        self.stdin = stdin
        return self.m.answer(list(args))

    def refused(self, *args, stdin=None):
        with self.assertRaises(self.m.Refused) as caught:
            self.cmd(*args, stdin=stdin)
        return str(caught.exception)

    def job(self, reply):
        """Runs the queued job and returns what was recorded about it."""
        self.m.run_job(self.m.load_conf(), reply["job"])
        return self.m.read_job(reply["job"])

    def cut(self, reply, on):
        """Runs the job in a child that dies when the command containing `on` comes, then recovers as after a boot."""
        child = os.fork()
        if not child:
            try:
                self.host.die_on = on
                self.m.run_job(self.m.load_conf(), reply["job"])
            finally:
                os._exit(0)
        status = os.waitpid(child, 0)[1]
        self.assertEqual(os.waitstatus_to_exitcode(status), 9, f"the job never reached {on!r}")
        self.m.settle_all(self.m.load_conf())
        return self.m.read_job(reply["job"])

    def install(self, sid="demo", services=None, expect="ok", **spec):
        spec = {"id": sid, "name": sid.title(), "compose": compose(services or {"web": web()}), **spec}
        job = self.job(self.cmd("stack", "install", stdin=spec))
        self.assertEqual(job["state"], expect, job.get("error"))
        return job

    def record(self, sid="demo"):
        return json.loads((self.t / "etc" / "stacks" / f"{sid}.json").read_text())

    def project(self, sid="demo"):
        return json.loads((self.t / "etc" / "stacks" / f"{sid}.compose.json").read_text())

    def containers(self, sid="demo"):
        return [c for c in self.host.load()["containers"] if c["Config"]["Labels"].get("kiosk-warden.stack") == sid]

    def running(self, sid="demo"):
        return sorted(c["Service"] for c in self.containers(sid) if c["State"]["Running"])

    def nothing_left(self, sid="demo"):
        self.assertEqual(self.containers(sid), [])
        self.assertFalse((self.t / "etc" / "stacks" / f"{sid}.json").exists())
        self.assertFalse((self.t / "etc" / "stacks" / f"{sid}.compose.json").exists())
        self.assertFalse((self.data / sid).exists())
        self.assertEqual([v for v in self.host.load()["volumes"].values() if v["project"] == f"kw-{sid}"], [])
