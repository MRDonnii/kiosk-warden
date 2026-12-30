"""Virtual machines: the built helper (with the budget module) against a pretend libvirt, and the web module's checks."""
import hashlib
import io
import json
import os
import pathlib
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import uuid
import warnings
import xml.etree.ElementTree as ET
import zlib
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_vms  # noqa: E402
import machine  # noqa: E402
import root_build  # noqa: E402

# Point this at a folder with domain.rng and network.rng (libvirt's) to check the XML against them.
SCHEMAS = os.environ.get("KW_LIBVIRT_SCHEMAS", "/usr/share/libvirt/schemas")
XMLLINT = os.environ.get("KW_XMLLINT") or shutil.which("xmllint")
QCOW = b"QFI\xfb\0\0\0\3" + bytes(96)  # the header of a disk that stands alone
IMAGE = QCOW + b"cloud image " * 5000
KEY = "ssh-ed25519 " + "A" * 68 + " john@mac"


class FakeLibvirt:
    """virsh, qemu-img, ip, iptables, systemd-run and systemctl as far as the module uses them."""

    def __init__(self):
        self.domains, self.networks, self.calls, self.fail, self.timers, self.jobs = {}, {}, [], {}, [], []
        self.mute = False
        self.ignores_shutdown = set()
        self.forward = "-P FORWARD DROP\n-A FORWARD -j DOCKER-USER\n"
        self.rules = []
        self.route = "1.1.1.1 via 192.168.1.1 dev eth0 src 192.168.1.5 uid 0\n    cache\n"
        self.screen = b"P6\n800 600\n255\n" + bytes([10, 20, 30]) * (800 * 600)
        self.vnc = ""
        self.template = ""
        self.version = "12.0.0"

    def __call__(self, args, timeout=20, merge=True, log=None):
        self.calls.append(list(args))
        program = args[0]
        if args[1:] == ["--version"]:
            return 0, self.version + "\n"
        if program == "virsh":
            code, out = self.virsh(args[3:])
            # a warning on the same stream, before the answer, as real virsh can give
            return code, ("virsh: warning: something harmless\n" + out if merge and not code else out)
        if program == "qemu-img":
            return self.qemu_img(args[1:])
        if program == "ip":
            if args[1:4] == ["-4", "route", "get"]:
                return (0, self.route) if self.route else (2, "RTNETLINK answers: Network is unreachable")
            return 0, "default via 192.168.1.1 dev eth0\n192.168.1.0/24 dev eth0\n172.17.0.0/16 dev docker0\n"
        if program == "iptables":
            return self.iptables(args[3:])
        if program == "systemd-run":
            (self.timers if any(a.startswith("--on-active") for a in args) else self.jobs).append(args)
            return 0, ""
        return 0, ""

    def virsh(self, args):
        verb, rest = args[0], args[1:]
        if self.mute:
            return 124, "Svarede ikke i tide"
        if verb in self.fail:
            return 1, f"error: Failed to {verb}\nerror: {self.fail[verb]}\n"
        if verb.startswith("net-"):
            return self.net(verb, rest)
        if verb == "list":
            if "--name" in rest:
                return 0, "".join(f"{n}\n" for n, d in self.domains.items() if d["state"] != "shut off")
            rows = "".join(f" -    {n}   {d['state']}\n" for n, d in self.domains.items())
            return 0, " Id   Name   State\n----------------------\n" + rows
        if verb == "define":
            tree = ET.parse(rest[0]).getroot()
            name, uid = tree.findtext("name"), tree.findtext("uuid")
            old = self.domains.get(name)
            if old and old["uuid"] != uid:
                return 1, "error: domain already exists with another uuid"
            nvram = tree.find("os/nvram")
            if self.template:
                nvram.set("template", self.template)  # libvirt fills in the firmware it picked
            self.domains[name] = {"uuid": uid, "xml": ET.tostring(tree, encoding="unicode"),
                                  "state": old["state"] if old else "shut off", "snapshots": old["snapshots"] if old else {}}
            return 0, f"Domain '{name}' defined\n"
        if verb == "snapshot-create":
            text = pathlib.Path(rest[1]).read_text()
            self.domains[rest[0]]["snapshots"][ET.fromstring(text).findtext("name")] = text
            return 0, ""
        name = rest[0]
        domain = self.domains.get(name)
        if not domain:
            return 1, f"error: failed to get domain '{name}'\n"
        if verb == "domuuid":
            return 0, domain["uuid"] + "\n\n"
        if verb == "domstate":
            return 0, domain["state"] + (f" ({domain.get('why', 'booted')})" if "--reason" in rest else "") + "\n\n"
        if verb == "dominfo":
            memory = int(ET.fromstring(domain["xml"]).findtext("memory")) * 1024
            return 0, f"Name: {name}\nMax memory:     {memory} KiB\n"
        if verb == "dommemstat":
            return 0, "actual 4194304\nrss 1048576\n"
        if verb == "start":
            domain["state"] = "running"
        elif verb == "shutdown":
            if name not in self.ignores_shutdown:
                domain["state"] = "shut off"
        elif verb == "destroy":
            domain["state"] = "shut off"
        elif verb == "resume":
            domain["state"] = "running"
        elif verb == "undefine":
            del self.domains[name]
        elif verb == "domifaddr":
            return 0, " Name  MAC address  Protocol  Address\n vnet0  52:54:00:00:00:01  ipv4  192.168.193.20/24\n"
        elif verb == "dumpxml":
            text = domain["xml"]
            if self.vnc:
                text = text.replace('<listen type="socket" />', f'<listen type="socket" socket="{self.vnc}" />')
            return 0, text
        elif verb == "change-media":
            tree = ET.fromstring(domain["xml"])
            for disk in tree.iter("disk"):
                if disk.find("target").get("dev") == rest[1] and disk.find("source") is not None:
                    disk.remove(disk.find("source"))
            domain["xml"] = ET.tostring(tree, encoding="unicode")
        elif verb == "screenshot":
            pathlib.Path(rest[1]).write_bytes(self.screen)
        elif verb == "snapshot-create-as":
            label = next((a.split("=", 1)[1] for a in rest if a.startswith("--description=")), "")
            memory = ET.fromstring(domain["xml"]).findtext("memory")
            domain["snapshots"][rest[1]] = (
                f"<domainsnapshot><name>{rest[1]}</name><description>{label}</description><creationTime>1700000000</creationTime>"
                f"<state>{'running' if domain['state'] == 'running' else 'shutoff'}</state><m>{memory}</m></domainsnapshot>")
        elif verb == "snapshot-list":
            return 0, "".join(n + "\n" for n in domain["snapshots"]) + "\n"
        elif verb == "snapshot-dumpxml":
            return 0, domain["snapshots"][rest[1]]
        elif verb == "snapshot-delete":
            del domain["snapshots"][rest[1]]
        elif verb == "snapshot-revert":
            saved = ET.fromstring(domain["snapshots"][rest[1]])
            tree = ET.fromstring(domain["xml"])
            tree.find("memory").text = saved.findtext("m")
            domain["xml"] = ET.tostring(tree, encoding="unicode")
            domain["state"] = "running" if saved.findtext("state") == "running" else "shut off"
        return 0, ""

    def net(self, verb, rest):
        if verb == "net-define":
            tree = ET.parse(rest[0]).getroot()
            self.networks[tree.findtext("name")] = {"xml": pathlib.Path(rest[0]).read_text().replace(
                "</name>", "</name><uuid>11111111-1111-1111-1111-111111111111</uuid>", 1) if tree.find("uuid") is None
                else pathlib.Path(rest[0]).read_text(), "active": False}
            return 0, ""
        network = self.networks.get(rest[0])
        if not network:
            return 1, f"error: failed to get network '{rest[0]}'\nerror: Network not found\n"
        if verb == "net-info":
            return 0, f"Name: {rest[0]}\nActive:         {'yes' if network['active'] else 'no'}\n"
        if verb == "net-start":
            network["active"] = True
        if verb == "net-dumpxml":
            return 0, network["xml"].replace('"', "'")
        return 0, ""

    def qemu_img(self, args):
        if "qemu-img" in self.fail:
            pathlib.Path(args[-2] if args[0] in ("create", "resize") else args[-1]).write_bytes(b"half")
            return 1, f"qemu-img: {self.fail['qemu-img']}\n"
        if args[0] == "convert":
            data = pathlib.Path(args[-2]).read_bytes()
            pathlib.Path(args[-1]).write_bytes(QCOW + data if args[2] == "raw" else data)
        elif args[0] == "create":
            pathlib.Path(args[-2]).write_bytes(QCOW)
        return 0, ""

    def iptables(self, args):
        if args[0] == "-S":
            return (0, self.forward) if args[1] == "FORWARD" else (0, "-N DOCKER-USER\n")
        if args[0] == "-C":
            return (0 if args[1:] in self.rules else 1), ""
        if args[0] == "-I":
            self.rules.append(args[1:])
        return 0, ""


class Reply(io.BytesIO):
    def __init__(self, url, data, length=None):
        super().__init__(data)
        self.url = url
        self.headers = {"Content-Length": str(len(data) if length is None else length)}

    def geturl(self):
        return self.url


class Job:
    def step(self, text):
        pass

    say = step


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(os.path.realpath(tmp.name))
        self.t.chmod(0o755)
        for name in ("state", "data", "etc", "system-vm", "place", "proc", "sys", "reserve"):
            (self.t / name).mkdir()
            (self.t / name).chmod(0o755)
        (self.t / "state").chmod(0o700)
        (self.t / "sys" / "eth0").mkdir()
        self.m = m = root_build.load(only=["61_budget.py", "67_vms.py"])
        self.fake = FakeLibvirt()
        m.run = self.fake
        m.STATE, m.DATA, m.ROOT_UID = str(self.t / "state"), str(self.t / "data"), os.getuid()
        m.CONFIG, m.STANDBY, m.APPS = str(self.t / "etc/machine.json"), str(self.t / "etc/standby.json"), str(self.t / "etc/apps")
        m.RESERVE_ROOT, m.RESERVE_OPEN = str(self.t / "reserve"), str(self.t / "reserve/kiosk")
        m.ZIGBEE_ROOT, m.DRIVES = str(self.t / "zigbee"), str(self.t / "drev")
        m.VM_SPECS, m.VM_SYSTEM = str(self.t / "etc/vms"), str(self.t / "system-vm")
        m.VM_KVM, m.VM_MEMINFO, m.VM_PROC = str(self.t / "kvm"), str(self.t / "meminfo"), str(self.t / "proc")
        m.VM_SYSNET, m.VM_GUESTS = str(self.t / "sys"), str(self.t / "etc/libvirt-guests")
        m.BUDGET_MEMINFO, m.BUDGET_PROC, m.BUDGET_CGROUP = m.VM_MEMINFO, m.VM_PROC, str(self.t / "cgroup")
        m.VM_QEMU_USER = "no-such-user"
        m.POLL, m.BUDGET_STOP_SECONDS = 0.01, 0.2
        m.containers = lambda: []
        m.free_gb = lambda path: self.free
        m.vm_open = self.open_url
        m.shutil = mock.Mock(wraps=shutil)
        m.shutil.which = lambda name: None if name in self.missing else "/usr/bin/" + name
        m.shutil.rmtree, m.shutil.copyfile = shutil.rmtree, shutil.copyfile
        self.free, self.missing, self.urls, self.served = 500.0, set(), [], {}
        (self.t / "kvm").write_text("")
        (self.t / "OVMF_VARS.fd").write_bytes(b"firmware variables")
        self.fake.template = str(self.t / "OVMF_VARS.fd")
        (self.t / "etc/libvirt-guests").write_text("#ON_BOOT=start\n")
        self.memory(32000, 24000)
        self.config()
        for kind in m.VM_OS.values():
            if "image" in kind:
                name = kind["image"].rsplit("/", 1)[1]
                self.served[kind["image"]] = IMAGE
                self.served[kind["sums"]] = f"{hashlib.new(kind['hash'], IMAGE).hexdigest()} *{name}\n".encode()
        drivers = b"drivers" * 1000
        m.VM_DRIVERS.update(sha256=hashlib.sha256(drivers).hexdigest(), size=len(drivers))
        self.served[m.VM_DRIVERS["url"]] = drivers
        cpus = mock.patch.object(m.os, "cpu_count", lambda: 8)
        cpus.start()
        self.addCleanup(cpus.stop)

    def open_url(self, url, timeout=60):
        self.urls.append(url)
        data = self.served.get(url)
        if data is None:
            raise urllib.error.URLError("no network")
        return data if isinstance(data, Reply) else Reply(url, data)

    def memory(self, total, available):
        (self.t / "meminfo").write_text(f"MemTotal: {total * 1024} kB\nMemAvailable: {available * 1024} kB\n")

    def config(self, **data):
        data.setdefault("places", [{"id": "data", "name": "Data", "path": str(self.t / "place"), "min_free_gb": 20}])
        path = pathlib.Path(self.m.CONFIG)
        path.write_text(json.dumps(data))
        path.chmod(0o644)
        self.conf = self.m.load_conf()
        return self.conf

    def stdin(self, data):
        self.m.read_stdin = lambda: data

    def call(self, *args, data=None):
        self.stdin({} if data is None else data)
        return self.m.answer(["vms", *args])

    def spec(self, vid="web", **change):
        spec = {"id": vid, "name": "Min maskine", "os": "ubuntu-26.04", "place": "data", "cpus": 2, "memory_mb": 2048,
                "disk_gb": 20, "network": "nat", "autostart": False, "start": True, "user": "john", "password": "hemmelig-kode-1"}
        spec.update(change)
        return {k: v for k, v in spec.items() if v is not None}

    def create(self, vid="web", **change):
        jid = self.call("create", data=self.spec(vid, **change))["job"]
        return self.m.run_job(self.conf, jid)

    def iso(self, name="setup.iso", place="data"):
        root = self.m.vm_tree(self.m.place_of(self.conf, place))
        path = pathlib.Path(root) / "iso" / name
        path.write_bytes(b"\0" * 32769 + b"CD001" + b"\0" * 10000)
        return name

    def folder(self, vid="web"):
        return self.t / "place/vm/machines" / vid

    def domain(self, vid="web"):
        return self.fake.domains["kw-" + vid]

    def record(self, vid="web"):
        return json.loads((self.t / "etc/vms" / f"{vid}.json").read_text())

    def refused(self, part, *args, data=None):
        with self.assertRaises(self.m.Refused) as caught:
            self.call(*args, data=data)
        self.assertIn(part, str(caught.exception))


class CreateTest(Base):
    def test_a_ready_image_gives_a_running_machine(self):
        jid = self.call("create", data=self.spec(ssh_key=KEY))["job"]
        waiting = (self.t / "state/jobs" / f"{jid}.spec").read_text()
        self.assertNotIn("hemmelig-kode-1", waiting)
        self.assertIn("$6$", waiting)
        self.assertEqual(self.m.run_job(self.conf, jid)["state"], "ok")
        self.assertEqual(self.domain()["state"], "running")
        self.assertEqual(self.record()["user"], "john")
        self.assertNotIn("$6$", json.dumps(self.record()))
        folder = self.folder()
        self.assertEqual((folder / "disk.qcow2").read_bytes(), IMAGE)
        self.assertEqual(stat_mode(folder), 0o711)
        seed = (folder / "seed.iso").read_bytes()
        self.assertIn(b"#cloud-config", seed)
        self.assertNotIn(b"hemmelig-kode-1", seed)
        self.assertEqual(stat_mode(folder / "seed.iso"), 0o600)
        self.assertIn(["qemu-img", "resize", "-f", "qcow2", str(folder / "disk.qcow2"), "20G"], self.fake.calls)
        # libvirt 12 will not convert the raw template itself: the qcow2 file is there before the first start
        self.assertEqual((folder / "nvram.qcow2").read_bytes(), QCOW + b"firmware variables")
        nvram = ET.fromstring(self.domain()["xml"]).find("os/nvram")
        self.assertEqual((nvram.get("templateFormat"), nvram.get("format")), ("raw", "qcow2"))
        self.assertIn("ON_BOOT=ignore", (self.t / "etc/libvirt-guests").read_text())
        self.assertEqual((self.t / "etc/libvirt-guests.kw-orig").read_text(), "#ON_BOOT=start\n")
        log = (self.t / "state/jobs" / f"{jid}.log").read_text()
        self.assertNotIn("hemmelig", log)
        self.assertNotIn("$6$", log)
        self.assertFalse(list((self.t / "state/jobs").glob("*.spec")))

    def test_the_downloaded_image_is_checked_again_and_reused(self):
        self.create()
        self.call("kill", "web")
        self.urls.clear()
        self.create("two", start=False)
        self.assertNotIn(self.m.VM_OS["ubuntu-26.04"]["image"], self.urls)
        cached = self.t / "place/vm/images/ubuntu-26.04-server-cloudimg-amd64.img"
        cached.write_bytes(b"rotten")
        self.create("three", start=False)
        self.assertEqual(cached.read_bytes(), IMAGE)
        del self.served[self.m.VM_OS["ubuntu-26.04"]["sums"]]  # offline: the checked copy is still good
        self.assertEqual(self.create("four", start=False)["state"], "ok")

    def nothing_left(self, result, part):
        self.assertEqual(result["state"], "failed", result)
        self.assertIn(part, result["error"])
        self.assertFalse(self.folder().exists())
        self.assertNotIn("kw-web", self.fake.domains)
        self.assertFalse((self.t / "etc/vms/web.json").exists())
        self.assertEqual(list((self.t / "place/vm/images").glob("*.part")), [])

    def test_a_wrong_checksum_leaves_nothing(self):
        self.served[self.m.VM_OS["ubuntu-26.04"]["image"]] = b"tampered" * 100
        self.nothing_left(self.create(), "Kontrolsummen passer ikke")

    def test_a_download_cut_short_leaves_nothing(self):
        url = self.m.VM_OS["ubuntu-26.04"]["image"]
        self.served[url] = Reply(url, IMAGE[:100], length=len(IMAGE))
        self.nothing_left(self.create(), "afbrudt")

    def test_no_network_and_nothing_cached(self):
        del self.served[self.m.VM_OS["ubuntu-26.04"]["sums"]]
        self.nothing_left(self.create(), "kontrolsum kan ikke hentes")
        self.assertNotIn(self.m.VM_OS["ubuntu-26.04"]["image"], self.urls)

    def test_a_full_disk_leaves_nothing(self):
        self.fake.fail["qemu-img"] = "error while writing: No space left on device"
        self.nothing_left(self.create(), "No space left")

    def test_a_refused_definition_leaves_nothing(self):
        self.fake.fail["define"] = "unsupported configuration"
        self.nothing_left(self.create(), "unsupported configuration")

    def test_missing_firmware_leaves_nothing(self):
        self.fake.template = ""
        self.nothing_left(self.create(), "firmware")

    def test_a_start_that_fails_keeps_the_machine(self):
        self.fake.fail["start"] = "internal error: no KVM"
        result = self.create()
        self.assertEqual(result["state"], "ok")
        self.assertTrue((self.folder() / "disk.qcow2").exists())
        self.assertIn("no KVM", self.m.read_job(result["job"])["warning"])

    def test_power_cut_halfway_is_cleaned_up_later(self):
        jid = self.call("create", data=self.spec())["job"]
        undo, define = self.m.vm_undo, self.m.vm_define

        def cut(*args):
            raise KeyboardInterrupt

        self.m.vm_undo, self.m.vm_define = lambda conf, job: None, cut
        with self.assertRaises(KeyboardInterrupt):
            self.m.run_job(self.conf, jid)
        self.m.vm_undo, self.m.vm_define = undo, define
        self.assertTrue(self.folder().exists())
        self.assertEqual(self.m.read_job(jid)["state"], "running")
        (self.t / "place/vm/images/x.part").write_bytes(b"half")
        listing = self.call("list")
        self.assertEqual(listing["jobs"][0]["state"], "failed")
        self.assertFalse(self.folder().exists())
        self.assertFalse((self.t / "place/vm/images/x.part").exists())
        self.assertEqual(self.create()["state"], "ok")

    def test_clean_up_never_takes_what_the_job_did_not_make(self):
        self.create(start=False)
        self.m.recover_vm_create(self.conf, {"app": "vm-web", "uuid": str(uuid.uuid4()), "vm_place": "data", "phase": "files"})
        self.assertTrue((self.folder() / "disk.qcow2").exists())
        self.assertIn("kw-web", self.fake.domains)
        # and a finished machine whose job lost its last word is kept
        self.m.recover_vm_create(self.conf, {"app": "vm-web", "uuid": self.record()["uuid"], "vm_place": "data", "phase": "files"})
        self.assertTrue((self.folder() / "disk.qcow2").exists())

    def test_windows_11_gets_secure_boot_tpm_and_drivers(self):
        result = self.create("win", os="windows11", cpus=4, memory_mb=8192, disk_gb=80, iso=self.iso(), user=None, password=None)
        self.assertEqual(result["state"], "ok", result)
        tree = ET.fromstring(self.domain("win")["xml"])
        self.assertEqual(tree.find("devices/tpm/backend").get("version"), "2.0")
        self.assertEqual(tree.find("os/loader").get("secure"), "yes")
        self.assertEqual(tree.find("features/smm").get("state"), "on")
        self.assertEqual(tree.find("clock").get("offset"), "localtime")
        sources = [d.find("source").get("file") for d in tree.findall("devices/disk") if d.get("device") == "cdrom"]
        self.assertEqual([os.path.basename(s) for s in sources], ["setup.iso", self.m.VM_DRIVERS["file"]])

    def test_windows_11_needs_its_sizes_and_swtpm(self):
        iso = self.iso()
        base = {"os": "windows11", "cpus": 4, "memory_mb": 8192, "disk_gb": 80, "iso": iso}
        for change, part in (({"memory_mb": 2048}, "Hukommelse"), ({"disk_gb": 40}, "Disk"), ({"cpus": 1}, "processorkerner")):
            self.refused(part, "create", data=self.spec(**{**base, **change}))
        self.missing.add("swtpm")
        self.refused("ikke slået til", "create", data=self.spec(**base))

    def test_hostile_and_impossible_requests(self):
        bad = [{"id": "../etc"}, {"id": "a b"}, {"id": "-x"}, {"name": "a\nb"}, {"name": "x" * 41}, {"os": "../x"}, {"os": ["iso"]},
               {"place": "nowhere"}, {"place": "../.."}, {"cpus": True}, {"cpus": 99}, {"cpus": "2"}, {"memory_mb": 10 ** 9},
               {"memory_mb": 2.5}, {"disk_gb": -1}, {"disk_gb": 10 ** 6}, {"network": "bridge"}, {"autostart": "yes"},
               {"user": "root"}, {"user": "a;rm"}, {"user": 5}, {"password": "kort"}, {"password": "lang nok\nrunde"},
               {"password": None}, {"ssh_key": "ssh-ed25519 AAAA\nssh-rsa BBBB"}, {"ssh_key": "rm -rf /"},
               {"keyboard": "../dk"}, {"os": "iso", "iso": "../../etc/shadow.iso"}, {"os": "iso", "iso": "missing.iso"},
               {"os": "iso", "iso": None}]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(self.m.Refused):
                self.call("create", data=self.spec(**change))
        for data in (None, [], "x"):
            self.m.read_stdin = lambda: data
            with self.assertRaises(self.m.Refused):
                self.m.answer(["vms", "create"])
        self.assertEqual(self.fake.jobs, [])
        self.assertFalse((self.t / "etc/vms/web.json").exists())

    def test_what_is_typed_cannot_add_cloud_init_settings(self):
        self.create(password='a"\\\'} - runcmd: [reboot] #', start=False)
        text = (self.folder() / "seed.iso").read_bytes()
        start = text.index(b"#cloud-config\n") + 14
        data = json.JSONDecoder().raw_decode(text[start:].decode("utf-8", "replace"))[0]
        self.assertEqual(data["runcmd"], [["systemctl", "start", "qemu-guest-agent"]])
        self.assertFalse(data["users"][0]["lock_passwd"])
        self.assertTrue(data["ssh_pwauth"])

    def test_a_key_alone_means_no_password_login(self):
        self.create(password=None, ssh_key=KEY, start=False)
        text = (self.folder() / "seed.iso").read_bytes()
        data = json.JSONDecoder().raw_decode(text[text.index(b"#cloud-config\n") + 14:].decode("utf-8", "replace"))[0]
        self.assertEqual(data["users"][0]["ssh_authorized_keys"], [KEY])
        self.assertTrue(data["users"][0]["lock_passwd"])
        self.assertFalse(data["ssh_pwauth"])

    def test_disk_room_counts_what_other_machines_may_still_take(self):
        self.free = 100  # 20 GB of it are the place's own
        self.create(disk_gb=50, start=False)
        self.refused("ikke plads nok", "create", data=self.spec("two", disk_gb=40, start=False))
        self.assertEqual(self.create("three", disk_gb=20, start=False)["state"], "ok")

    def test_a_windows_formatted_drive_cannot_hold_a_machine(self):
        self.m.VM_MOUNTS = str(self.t / "mounts")
        (self.t / "mounts").write_text(f"/dev/a / ext4 rw 0 0\n/dev/b {self.t}/place exfat rw 0 0\n")
        self.refused("exfat", "create", data=self.spec())
        self.assertEqual({p["id"]: p["machines"] for p in self.call("options")["places"]}, {"system": True, "data": False})
        (self.t / "mounts").write_text("/dev/a / ext4 rw 0 0\n")
        self.assertEqual(self.create(start=False)["state"], "ok")

    def test_not_ready(self):
        self.missing.add("virsh")
        self.refused("ikke slået til", "create", data=self.spec())
        listing = self.call("list")
        self.assertFalse(listing["installed"])
        self.missing.clear()
        os.unlink(self.m.VM_KVM)
        self.refused("BIOS", "create", data=self.spec())
        (self.t / "kvm").write_text("")
        self.fake.mute = True
        self.refused("libvirt", "create", data=self.spec())

    def test_a_closed_folder_above_is_explained(self):
        (self.t / "closed").mkdir(mode=0o700)
        (self.t / "closed/p").mkdir(mode=0o755)
        self.config(places=[{"id": "data", "name": "D", "path": str(self.t / "closed/p")}])
        self.refused("chmod o+x", "create", data=self.spec())

    def test_a_foreign_domain_with_the_name_is_never_touched(self):
        self.fake.domains["kw-web"] = {"uuid": str(uuid.uuid4()), "state": "running", "xml": "<domain/>", "snapshots": {}}
        self.refused("ikke har lavet", "create", data=self.spec())
        del self.fake.domains["kw-web"]
        self.create()
        self.domain()["uuid"] = str(uuid.uuid4())
        self.fake.calls.clear()
        for verb in ("start", "stop", "kill", "restart", "remove"):
            self.refused("ikke har lavet", verb, "web")
        self.assertEqual({c[3] for c in self.fake.calls if c[0] == "virsh"} - {"domuuid", "list"}, set())
        self.assertTrue((self.folder() / "disk.qcow2").exists())


def stat_mode(path):
    return os.stat(path).st_mode & 0o777


class NetworkTest(Base):
    def test_our_nat_network_has_no_dns_server_and_points_at_the_hosts(self):
        self.create()
        net = ET.fromstring(self.fake.networks["kw-nat"]["xml"])
        self.assertEqual(net.find("dns").get("enable"), "no")
        self.assertEqual(net.find("ip").get("address"), "192.168.193.1")
        self.assertIn("dhcp-option=option:dns-server,192.168.1.5", self.fake.networks["kw-nat"]["xml"])
        self.assertTrue(self.fake.networks["kw-nat"]["active"])

    def test_only_our_bridge_is_let_past_dockers_drop(self):
        self.create()
        self.assertEqual(len(self.fake.rules), 3)
        for rule in self.fake.rules:
            self.assertEqual(rule[0], "DOCKER-USER")
            self.assertIn("virbr-kw", rule)
        self.call("kill", "web")
        self.call("start", "web")
        self.assertEqual(len(self.fake.rules), 3)

    def test_nothing_is_added_when_forwarding_is_open(self):
        self.fake.forward = "-P FORWARD ACCEPT\n"
        self.create()
        self.assertEqual(self.fake.rules, [])

    def test_a_stopped_network_keeps_its_address_and_follows_a_new_dns(self):
        self.create()
        self.call("kill", "web")
        self.fake.networks["kw-nat"]["active"] = False
        self.fake.route = "1.1.1.1 via 192.168.1.1 dev eth0 src 192.168.1.9 uid 0\n"
        self.call("start", "web")
        xml = self.fake.networks["kw-nat"]["xml"]
        self.assertIn("192.168.1.9", xml)
        self.assertIn("192.168.193.1", xml)
        self.assertIn("11111111-1111-1111-1111-111111111111", xml)

    def test_a_taken_range_is_skipped(self):
        real = self.fake.__call__
        self.m.run = lambda args, **kw: (0, "192.168.0.0/16 dev wg0\n") if args[:3] == ["ip", "-4", "route"] and len(args) == 3 \
            else real(args, **kw)
        self.assertEqual(self.m.vm_subnet(), "10.213.193")

    def test_directly_on_the_network(self):
        self.create(network="lan")
        nic = ET.fromstring(self.domain()["xml"]).find("devices/interface")
        self.assertEqual((nic.get("type"), nic.find("source").get("dev"), nic.find("source").get("mode")), ("direct", "eth0", "bridge"))
        self.assertNotIn("kw-nat", self.fake.networks)
        (self.t / "sys/eth0/wireless").mkdir()
        self.refused("wi-fi", "create", data=self.spec("two", network="lan"))
        self.fake.route = ""
        self.refused("netforbindelse", "create", data=self.spec("two", network="lan"))


class PowerTest(Base):
    def test_start_stop_kill_and_restart(self):
        self.create(start=False)
        self.assertIn("starter", self.call("start", "web")["note"])
        self.assertIn("allerede", self.call("start", "web")["note"])
        self.call("restart", "web")
        self.call("stop", "web")
        self.assertEqual(self.domain()["state"], "shut off")
        self.call("start", "web")
        self.domain()["state"] = "paused"
        self.refused("pause", "stop", "web")
        self.call("start", "web")
        self.call("kill", "web")
        self.assertIn("allerede", self.call("kill", "web")["note"])

    def test_the_reserves_memory_is_never_handed_out(self):
        self.create(start=False, memory_mb=8192)
        self.config(reserve_memory_mb=28000)
        self.refused("Reservens plads", "start", "web")
        self.assertEqual(self.domain()["state"], "shut off")
        self.refused("Reservens plads", "create", data=self.spec("two", memory_mb=8192))

    def test_a_missing_definition_is_made_again_and_a_missing_disk_is_told(self):
        self.create(start=False)
        self.fake.domains.clear()
        self.call("start", "web")
        self.assertEqual(self.domain()["state"], "running")
        self.call("kill", "web")
        (self.folder() / "disk.qcow2").unlink()
        self.refused("disk findes ikke", "start", "web")
        self.assertEqual(self.call("list")["machines"][0]["warning"], "Maskinens disk findes ikke.")

    def test_a_drive_that_is_gone(self):
        self.create(start=False)
        self.config(places=[{"id": "data", "name": "D", "path": str(self.t / "gone")}])
        row = self.call("list")["machines"][0]
        self.assertIn("Stedet kan ikke bruges", row["warning"])
        self.refused("Stedet kan ikke bruges", "start", "web")
        self.refused("Stedet kan ikke bruges", "remove", "web", data={"delete_disk": True})
        self.assertIn("ligger stadig", self.call("remove", "web")["note"])
        self.assertTrue((self.folder() / "disk.qcow2").exists())

    def test_nothing_happens_while_a_job_works_on_the_machine(self):
        self.create(start=False)
        self.call("snapshot", "web")
        for verb in ("start", "kill", "remove"):
            self.refused("i gang", verb, "web")

    def test_list_shows_state_and_address(self):
        self.create()
        row = self.call("list")["machines"][0]
        self.assertEqual((row["state"], row["addresses"], row["os_name"]), ("running", ["192.168.193.20"], "Ubuntu Server 26.04"))
        self.fake.mute = True
        listing = self.call("list")
        self.assertEqual(listing["machines"][0]["state"], "unknown")
        self.assertIn("libvirt", listing["problem"])

    def test_options_and_detail(self):
        self.create(start=False)
        options = self.call("options")
        self.assertEqual({p["id"] for p in options["places"]}, {"system", "data"})
        self.assertEqual(options["host"]["max_memory_mb"], 32000 - 2048)
        self.assertTrue(options["lan"]["ok"])
        self.assertEqual({s["id"] for s in options["systems"]}, {"ubuntu-26.04", "debian-13", "windows11", "windows", "iso"})
        detail = self.call("get", "web")
        self.assertEqual((detail["machine"]["id"], detail["snapshots"]), ("web", []))
        for vid in ("nope", "../x", "a;b"):
            self.refused("findes ikke", "get", vid)
        self.refused("Ukendt handling", "nonsense")


class EditTest(Base):
    def test_hardware_changes_need_the_machine_off(self):
        self.create()
        self.refused("Sluk maskinen", "edit", "web", data={"cpus": 4})
        self.call("edit", "web", data={"name": "Nyt navn", "autostart": True})
        self.call("kill", "web")
        self.call("edit", "web", data={"cpus": 4, "memory_mb": 4096, "disk_gb": 40})
        tree = ET.fromstring(self.domain()["xml"])
        self.assertEqual((tree.findtext("vcpu"), tree.findtext("memory"), tree.findtext("title")), ("4", "4096", "Nyt navn"))
        self.assertEqual(self.record()["disk_gb"], 40)
        self.refused("mindre", "edit", "web", data={"disk_gb": 30})
        for data in ({}, {"uuid": "x"}, {"cpus": 1000}, {"memory_mb": "a"}, {"iso": "a.iso"}, [1]):
            with self.subTest(data=data), self.assertRaises(self.m.Refused):
                self.call("edit", "web", data=data)

    def test_a_disk_with_snapshots_is_not_resized(self):
        self.create(start=False)
        self.m.run_job(self.conf, self.call("snapshot", "web")["job"])
        self.refused("øjebliksbillederne", "edit", "web", data={"disk_gb": 40})

    def test_eject_and_an_iso_that_disappeared(self):
        self.create(os="iso", iso=self.iso())
        self.call("eject", "web")
        self.assertEqual(self.record()["iso"], "")
        self.assertNotIn("setup.iso", self.domain()["xml"])
        self.call("kill", "web")
        self.call("edit", "web", data={"iso": "setup.iso"})
        (self.t / "place/vm/iso/setup.iso").unlink()
        self.refused("ISO-filen", "start", "web")


class SnapshotTest(Base):
    def test_take_go_back_and_delete(self):
        self.create()
        self.assertEqual(self.m.run_job(self.conf, self.call("snapshot", "web", data={"label": "--før; opdatering"})["job"])["state"], "ok")
        snap = self.call("get", "web")["snapshots"][0]
        self.assertEqual((snap["label"], snap["state"]), ("--før; opdatering", "running"))
        self.call("kill", "web")
        self.call("edit", "web", data={"memory_mb": 4096})
        self.assertEqual(self.m.run_job(self.conf, self.call("revert", "web", snap["name"])["job"])["state"], "ok")
        self.assertEqual(self.record()["memory_mb"], 2048)
        self.assertEqual(self.domain()["state"], "running")
        self.m.run_job(self.conf, self.call("snapshot-delete", "web", snap["name"])["job"])
        self.assertEqual(self.call("get", "web")["snapshots"], [])

    def test_going_back_to_a_running_picture_needs_memory(self):
        self.create()
        self.m.run_job(self.conf, self.call("snapshot", "web")["job"])
        self.call("kill", "web")
        self.config(reserve_memory_mb=31000)
        name = next(iter(self.domain()["snapshots"]))
        result = self.m.run_job(self.conf, self.call("revert", "web", name)["job"])
        self.assertEqual(result["state"], "failed")
        self.assertIn("Reservens plads", result["error"])
        self.assertEqual(self.domain()["state"], "shut off")

    def test_refusals(self):
        self.create(start=False)
        for args in (("revert", "web", "kw-20260101-000000-abcd"), ("revert", "web", "--all"), ("snapshot-delete", "web", "x")):
            self.refused("findes ikke", *args)
        self.refused("Beskrivelsen", "snapshot", "web", data={"label": "a\nb"})
        for number in range(10):
            self.domain()["snapshots"][f"kw-20260101-000000-{number:04x}"] = "<domainsnapshot/>"
        self.refused("for mange", "snapshot", "web")
        self.domain()["snapshots"].clear()
        self.free = 20.5
        self.refused("ikke plads", "snapshot", "web")


class RemoveTest(Base):
    def test_removed_with_the_disk_kept_and_brought_back(self):
        self.create()
        self.refused("Sluk maskinen", "remove", "web")
        self.m.run_job(self.conf, self.call("snapshot", "web")["job"])
        self.call("kill", "web")
        uid, snaps = self.record()["uuid"], set(self.domain()["snapshots"])
        self.assertIn("gemt", self.call("remove", "web")["note"])
        self.assertIn("--keep-tpm", next(c for c in self.fake.calls if c[3:4] == ["undefine"]))
        self.assertNotIn("kw-web", self.fake.domains)
        self.assertFalse(self.folder().exists())
        removed = self.call("list")["removed"][0]
        self.assertEqual((removed["id"], removed["place"]), ("web", "data"))
        self.call("restore", data={"place": "data", "folder": removed["folder"]})
        self.assertEqual(self.domain()["uuid"], uid)
        self.assertEqual(set(self.domain()["snapshots"]), snaps)
        self.assertTrue((self.folder() / "disk.qcow2").exists())

    def test_a_restore_that_fails_leaves_the_kept_disk_where_it_was(self):
        self.create(start=False)
        self.call("remove", "web")
        folder = self.call("list")["removed"][0]["folder"]
        self.fake.fail["define"] = "nope"
        self.refused("nope", "restore", data={"place": "data", "folder": folder})
        self.assertTrue((self.t / "place/vm/removed" / folder / "disk.qcow2").exists())
        self.assertFalse((self.t / "etc/vms/web.json").exists())

    def test_a_kept_machine_that_leads_to_other_files_is_not_brought_back(self):
        secret = self.t / "other.qcow2"
        secret.write_bytes(IMAGE)
        backed = QCOW[:8] + (104).to_bytes(8, "big") + (5).to_bytes(4, "big") + QCOW[20:] + b"/etc/"
        outside = QCOW[:72] + (4).to_bytes(8, "big") + QCOW[80:]
        link = lambda path: (path.unlink(), path.symlink_to(secret))
        for name, spoil in (("disk.qcow2", link), ("nvram.qcow2", link), ("seed.iso", link),
                            ("disk.qcow2", lambda path: path.write_bytes(backed)), ("nvram.qcow2", lambda path: path.write_bytes(backed)),
                            ("disk.qcow2", lambda path: path.write_bytes(outside)), ("disk.qcow2", lambda path: path.write_bytes(b"raw"))):
            with self.subTest(name=name):
                self.create(start=False)
                self.call("remove", "web")
                folder = self.call("list")["removed"][0]["folder"]
                kept = self.t / "place/vm/removed" / folder
                spoil(kept / name)
                self.refused("Den gemte maskines", "restore", data={"place": "data", "folder": folder})
                self.assertNotIn("kw-web", self.fake.domains)
                self.assertFalse((self.t / "etc/vms/web.json").exists())
                self.call("purge", data={"place": "data", "folder": folder})
                self.assertTrue(secret.exists())

    def test_snapshots_that_somebody_else_wrote_are_left_out(self):
        self.create()
        self.m.run_job(self.conf, self.call("snapshot", "web")["job"])
        self.call("kill", "web")
        self.call("remove", "web")
        folder = self.call("list")["removed"][0]["folder"]
        saved = self.t / "place/vm/removed" / folder / "snapshots.json"
        saved.write_text(json.dumps([t.replace("<m>", "<disk>/dev/sda</disk><m>") for t in json.loads(saved.read_text())]))
        note = self.call("restore", data={"place": "data", "folder": folder})["note"]
        self.assertIn("øjebliksbilleder kunne ikke hentes", note)
        self.assertEqual(self.domain()["snapshots"], {})

    def test_a_restore_never_overwrites_and_purge_is_for_good(self):
        self.create(start=False)
        self.call("remove", "web")
        folder = self.call("list")["removed"][0]["folder"]
        self.create(start=False)
        self.refused("allerede en maskine", "restore", data={"place": "data", "folder": folder})
        for data in ({"place": "data", "folder": "../machines/web"}, {"place": "x", "folder": folder}, {}, []):
            with self.assertRaises(self.m.Refused):
                self.call("purge", data=data)
        self.call("purge", data={"place": "data", "folder": folder})
        self.assertEqual(self.call("list")["removed"], [])
        self.assertTrue((self.folder() / "disk.qcow2").exists())

    def test_purge_keeps_the_tpm_state_of_a_machine_that_is_back(self):
        self.create(start=False)
        uid = self.record()["uuid"]
        self.call("remove", "web")
        folder = self.call("list")["removed"][0]["folder"]
        gone = []
        with mock.patch.object(self.m.shutil, "rmtree", lambda path, **kw: gone.append(str(path))):
            self.call("purge", data={"place": "data", "folder": folder})
        self.assertEqual([os.path.basename(p) for p in gone], [folder, uid])

    def test_removed_with_the_disk(self):
        self.create()
        self.call("kill", "web")
        self.call("remove", "web", data={"delete_disk": True})
        self.assertFalse(self.folder().exists())
        self.assertFalse((self.t / "etc/vms/web.json").exists())
        self.assertEqual(self.call("list")["removed"], [])


class ReserveTest(Base):
    def takeover(self):
        self.m.run_hooks(self.m.BEFORE_TAKEOVER, self.conf, None)

    def qemu(self, pid, vid):
        folder = self.t / "proc" / str(pid)
        folder.mkdir()
        (folder / "cmdline").write_bytes(f"/usr/bin/qemu-system-x86_64\0-name\0guest=kw-{vid},debug-threads=on\0".encode())

    def test_room_enough_leaves_the_machines_alone(self):
        self.create()
        self.config(reserve_memory_mb=12000)
        self.takeover()
        self.assertEqual(self.domain()["state"], "running")

    def test_no_room_closes_them_and_they_come_back_after_the_reserve(self):
        self.create(autostart=True)
        self.create("two")
        self.create("stubborn", autostart=True)
        self.fake.ignores_shutdown.add("kw-stubborn")
        self.config(reserve_memory_mb=20000)
        self.memory(32000, 8000)
        self.takeover()
        self.assertEqual({d["state"] for d in self.fake.domains.values()}, {"shut off"})
        self.assertIn(["virsh", "-c", "qemu:///system", "destroy", "kw-stubborn"], self.fake.calls)
        self.assertEqual(self.m.vm_notes()["pending"], ["stubborn", "web"])
        self.m.vm_reserve_active = lambda conf: True
        self.assertTrue(self.call("autostart")["waiting"])
        self.assertEqual(self.domain()["state"], "shut off")
        self.memory(32000, 30000)
        self.config(reserve_memory_mb=12000)
        self.m.vm_reserve_active = lambda conf: False
        self.assertEqual(self.call("autostart")["started"], ["stubborn", "web"])
        self.assertEqual(self.domain("two")["state"], "shut off")
        self.assertEqual(self.m.vm_notes()["pending"], [])

    def test_a_mute_libvirt_does_not_stop_the_reserve_from_getting_room(self):
        self.create(autostart=True)
        self.qemu(4242, "web")
        self.qemu(4243, "not-ours")
        (self.t / "proc/4244").mkdir()
        (self.t / "proc/4244/cmdline").write_bytes(b"/usr/bin/qemu-system-x86_64\0-name\0ha-reserve\0")
        self.memory(32000, 4000)
        self.config(reserve_memory_mb=12000)
        self.fake.mute = True
        killed = []

        def kill(pid, number):
            killed.append((pid, number))
            if number == signal.SIGKILL:
                shutil.rmtree(self.t / "proc" / str(pid))

        with mock.patch.object(self.m.os, "kill", kill):
            self.takeover()
        self.assertEqual(killed, [(4242, signal.SIGTERM), (4242, signal.SIGKILL)])

    def test_an_older_libvirt_gets_the_firmware_by_name_and_snapshots_only_a_machine_that_is_off(self):
        self.fake.version = "10.0.0"  # Ubuntu 24.04
        code, variables = self.t / "CODE.fd", self.t / "VARS.fd"
        code.write_bytes(b"code")
        variables.write_bytes(b"firmware variables")
        folder = self.t / "firmware"
        folder.mkdir()
        self.m.VM_FIRMWARE = str(folder)
        kind = lambda *features, **more: json.dumps({
            "interface-types": ["uefi"], "features": list(features), "targets": [{"architecture": "x86_64", "machines": ["pc-q35-*"]}],
            "mapping": {"device": "flash", "executable": {"filename": str(code) + more.get("end", ""), "format": "raw"},
                        "nvram-template": {"filename": str(variables), "format": "raw"}}})
        (folder / "40-enrolled.json").write_text(kind("enrolled-keys", "secure-boot"))
        (folder / "50-secure.json").write_text(kind("secure-boot"))
        (folder / "55-stateless.json").write_text('{"interface-types": ["uefi"], "features": [], "mapping": {"device": "memory"}}')
        with self.assertRaises(self.m.Refused):
            self.m.vm_firmware(False)
        (folder / "60-plain.json").write_text(kind("acpi-s3"))
        self.create()
        tree = ET.fromstring(self.domain()["xml"])
        self.assertIsNone(tree.find("os").get("firmware"))
        self.assertEqual(tree.findtext("os/loader"), str(code))
        self.assertNotIn("templateFormat", tree.find("os/nvram").attrib)
        made = pathlib.Path(tree.findtext("os/nvram"))
        self.assertEqual(made.read_bytes(), QCOW + b"firmware variables")
        with self.assertRaisesRegex(self.m.Refused, "slukket"):
            self.m.vm_snapshot_job(self.conf, "vm-snapshot", "web", raw={})
        self.assertEqual(self.m.vm_firmware(True)[0], str(code))

    def test_debian_sets_the_keyboard_of_its_text_screen_itself(self):
        rec = {"id": "web", "uuid": "11111111-1111-1111-1111-111111111111", "user": "john", "os": "debian-13"}
        for os_key, own in (("debian-13", True), ("ubuntu-26.04", False)):
            path = self.t / (os_key + ".iso")
            self.m.vm_seed(str(path), {**rec, "os": os_key}, {"ssh_key": KEY, "keyboard": "dk"})
            data = path.read_bytes()
            self.assertEqual((b"console-setup" in data, b'"keyboard"' in data), (own, not own))
            self.assertIn(b'XKBLAYOUT=\\"dk\\"' if own else b'"layout": "dk"', data)

    def test_a_machine_stopped_by_a_full_drive_says_so(self):
        self.create()
        self.domain()["state"] = "paused"
        self.assertIsNone(self.call("list")["machines"][0]["warning"])
        self.domain()["why"] = "I/O error"
        self.assertEqual(self.call("list")["machines"][0]["warning"], self.m.VM_STUCK)

    def test_a_drive_that_comes_back_starts_only_its_own_machines_that_start_by_themselves(self):
        self.create(autostart=True, start=False)
        self.create("two", start=False)
        place = next(p for p in self.conf["places"] if p["id"] == self.m.vm_read("web")["place"])
        self.m.vm_drive_back(self.conf, place["path"] + "-another")
        self.assertEqual((self.m.vm_notes()["pending"], self.fake.timers), ([], []))
        self.m.vm_drive_back(self.conf, place["path"])
        self.assertEqual(self.m.vm_notes()["pending"], ["web"])
        self.assertEqual(len(self.fake.timers), 1)

    def test_a_drive_that_is_taken_out_ends_only_the_machines_that_ran_from_it(self):
        self.create(autostart=True)
        self.create("two", start=False)
        place = next(p for p in self.conf["places"] if p["id"] == self.m.vm_read("web")["place"])
        self.m.vm_drive_gone(self.conf, place["path"] + "-another")
        self.assertEqual(self.domain()["state"], "running")
        self.conf["places"] = [p for p in self.conf["places"] if p is not place]  # a dead drive is no longer a place
        self.m.vm_drive_gone(self.conf, place["path"])
        self.assertEqual(self.domain()["state"], "shut off")
        self.assertEqual(self.m.vm_notes()["failed"], {"web": self.m.VM_PULLED})

    def test_after_a_boot_machines_wait_for_the_reserve(self):
        self.create(autostart=True, start=False)
        self.create("two", start=False)
        self.m.run_hooks(self.m.AT_BOOT, self.conf)
        self.assertEqual(self.domain()["state"], "shut off")  # never started from the boot hook itself
        self.assertEqual(len(self.fake.timers), 1)
        self.assertIn("autostart", self.fake.timers[0])
        self.assertEqual(self.call("list")["machines"][1]["note"], "waiting")
        with mock.patch.object(self.m, "reserve_rows", lambda conf: [{"id": "x"}]), \
                mock.patch.object(self.m, "item_state", lambda item, items=None: ("active", True)):
            self.assertTrue(self.call("autostart")["waiting"])
        with mock.patch.object(self.m, "reserve_rows", side_effect=RuntimeError("broken")):
            self.assertTrue(self.m.vm_reserve_active(self.conf))  # unsure means wait
        self.assertEqual(self.call("autostart")["started"], ["web"])
        self.assertEqual(self.domain("two")["state"], "shut off")

    def test_autostart_that_keeps_failing_gives_up_and_says_why(self):
        self.create(autostart=True, start=False)
        self.m.run_hooks(self.m.AT_BOOT, self.conf)
        self.fake.fail["start"] = "broken"
        for _ in range(self.m.VM_RETRIES):
            self.call("autostart")
        self.assertEqual(self.m.vm_notes()["pending"], [])
        self.assertIn("broken", self.call("list")["machines"][0]["warning"])
        self.assertEqual(len(self.fake.timers), self.m.VM_RETRIES)

    def test_stopping_by_hand_takes_it_off_the_waiting_list(self):
        self.create(autostart=True)
        self.m.run_hooks(self.m.AT_BOOT, self.conf)
        self.call("kill", "web")
        self.assertEqual(self.call("autostart")["started"], [])


class IsoTest(Base):
    def upload(self, data, name="d.iso", size=None, place="data"):
        return self.m.vm_iso_upload(self.conf, place, str(len(data) if size is None else size), name, io.BytesIO(data))

    def left(self):
        folder = self.t / "place/vm/iso"
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    GOOD = b"\0" * 32769 + b"CD001" + b"x" * 20000

    def test_a_whole_file_gets_its_name(self):
        self.assertEqual(self.upload(self.GOOD, "Win 11 (da).iso")["iso"]["bytes"], len(self.GOOD))
        self.assertEqual(self.left(), ["Win 11 (da).iso"])
        self.assertEqual(self.call("options")["isos"][0]["name"], "Win 11 (da).iso")
        with self.assertRaisesRegex(self.m.Refused, "allerede"):
            self.upload(self.GOOD, "Win 11 (da).iso")

    def test_nothing_half_and_nothing_else_is_kept(self):
        for data, name, size, part in ((self.GOOD[:100], "a.iso", len(self.GOOD), "afbrudt"),
                                       (b"QFI\xfb" + b"\0" * 60000, "a.iso", None, "ikke et ISO"),
                                       (self.GOOD, "../a.iso", None, "Navnet"), (self.GOOD, ".a.iso", None, "Navnet"),
                                       (self.GOOD, "a.img", None, "Navnet"), (self.GOOD, "a.iso", 10, "for lille"),
                                       (self.GOOD, "a.iso", 10 ** 12, "for stor")):
            with self.subTest(name=name, part=part), self.assertRaisesRegex(self.m.Refused, part):
                self.upload(data, name, size)
            self.assertEqual(self.left(), [])
        self.free = 20
        with self.assertRaisesRegex(self.m.Refused, "ikke plads"):
            self.upload(self.GOOD)

    def test_a_write_error_and_an_old_half_file(self):
        class Broken:
            def read(self, size):
                raise OSError(28, "No space left on device")

        with self.assertRaises(OSError):
            self.m.vm_iso_upload(self.conf, "data", "50000", "a.iso", Broken())
        self.assertEqual(self.left(), [])
        old = self.t / "place/vm/iso/.upload-dead.part"
        old.write_bytes(b"x")
        os.utime(old, (0, 0))
        self.upload(self.GOOD)
        self.assertEqual(self.left(), ["d.iso"])

    def test_delete_only_when_no_machine_uses_it(self):
        self.upload(self.GOOD)
        self.create(os="iso", iso="d.iso", start=False)
        self.refused("Skub den ud", "iso-delete", data={"place": "data", "name": "d.iso"})
        self.call("eject", "web")
        for data in ({"place": "data", "name": "../x.iso"}, {"place": "no", "name": "d.iso"}, {"place": "data", "name": "e.iso"}):
            with self.assertRaises(self.m.Refused):
                self.call("iso-delete", data=data)
        self.call("iso-delete", data={"place": "data", "name": "d.iso"})
        self.assertEqual(self.left(), [])


class ScreenTest(Base):
    def test_bytes_go_both_ways_and_it_ends_with_the_viewer(self):
        self.create()
        server = socket.socket(socket.AF_UNIX)
        self.addCleanup(server.close)
        path = str(self.t / "vnc.sock")
        server.bind(path)
        server.listen(1)
        self.fake.vnc = path
        to_helper, viewer_writes = os.pipe()
        viewer_reads, from_helper = os.pipe()
        thread = threading.Thread(target=self.m.vm_console, args=(self.conf, "web", to_helper, from_helper), daemon=True)
        thread.start()
        guest = server.accept()[0]
        self.addCleanup(guest.close)
        self.assertEqual(os.read(viewer_reads, 100), b'{"ok": true}\n')
        guest.sendall(b"RFB 003.008\n")
        self.assertEqual(os.read(viewer_reads, 100), b"RFB 003.008\n")
        os.write(viewer_writes, b"hello")
        self.assertEqual(guest.recv(100), b"hello")
        os.close(viewer_writes)  # the guest says nothing, the viewer is gone
        thread.join(5)
        self.assertFalse(thread.is_alive())
        for fd in (to_helper, viewer_reads, from_helper):
            os.close(fd)

    def test_no_screen_when_off_or_no_socket(self):
        self.create(start=False)
        for verb in ("console", "shot"):
            self.refused("kører ikke", verb, "web")
        self.call("start", "web")
        self.refused("Skærmen kan ikke findes", "console", "web")
        self.fake.vnc = str(self.t / "nothing.sock")
        self.refused("forbindes", "console", "web")

    def test_a_small_png_of_the_screen(self):
        self.create()
        out = io.BytesIO()
        with mock.patch.object(self.m.sys, "stdout", mock.Mock(buffer=out)):
            self.assertIsNone(self.call("shot", "web"))
        line, png = out.getvalue().split(b"\n", 1)
        header = json.loads(line)
        self.assertEqual((header["size"], header["type"]), (len(png), "image/png"))
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (400, 300))
        length = struct.unpack(">I", png[33:37])[0]
        rows = zlib.decompress(png[41:41 + length])
        self.assertEqual(rows[:7], b"\0\x0a\x14\x1e\x0a\x14\x1e")
        self.assertEqual(len(rows), 300 * (1 + 400 * 3))
        self.assertIsNone(self.m.vm_png(b"P6\n10 10\n255\nshort"))
        self.assertIsNone(self.m.vm_png(b"garbage"))


class PartsTest(Base):
    def test_password_hash_is_sha512_crypt(self):
        known = "$6$saltstring$svn8UoSVapNtMuq1ukKS4tPQd8iKwSMHWjl/O817G3uBnIFNjnQJuesI68u4OTLiBFdcbYEdFCoEOfaS35inz1"
        self.assertEqual(self.m.vm_password_hash("Hello world!", "saltstring"), known)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                import crypt
            except ImportError:
                return
        for password in ("x" * 8, "æøå kode med mellemrum", "a" * 128):
            hashed = self.m.vm_password_hash(password)
            self.assertEqual(crypt.crypt(password, hashed), hashed)

    def test_the_seed_drive_is_a_cidata_iso(self):
        path = str(self.t / "seed.iso")
        files = {"user-data": b"#cloud-config\n" + b"y" * 5000, "meta-data": b"{}"}
        self.m.vm_iso_write(path, "cidata", files)
        data = pathlib.Path(path).read_bytes()
        self.assertEqual((data[32769:32774], len(data) % 2048), (b"CD001", 0))
        self.assertEqual(struct.unpack("<I", data[32848:32852])[0] * 2048, len(data))
        if shutil.which("isoinfo"):
            for name, content in files.items():
                out = subprocess.run(["isoinfo", "-J", "-i", path, "-x", "/" + name], capture_output=True, check=True).stdout
                self.assertEqual(out, content)
        if shutil.which("blkid"):
            out = subprocess.run(["blkid", "-p", "-o", "export", path], capture_output=True, text=True, check=False).stdout
            self.assertIn("LABEL=cidata", out)

    def test_downloads_stay_on_https(self):
        handler = self.m.VmHttpsOnly()
        with self.assertRaises(self.m.Refused):
            handler.redirect_request(mock.Mock(), None, 302, "", {}, "http://example.org/x")
        url = "https://example.org/x"
        self.served[url] = Reply("http://evil/x", b"abc")
        with self.assertRaisesRegex(self.m.Refused, "usikker"):
            self.m.vm_fetch(url, str(self.t / "x.part"), Job(), "x", "sha256", 0)
        self.served[url] = Reply(url, b"abc", length=10 ** 12)
        with self.assertRaisesRegex(self.m.Refused, "uventet stor"):
            self.m.vm_fetch(url, str(self.t / "x.part"), Job(), "x", "sha256", 0)

    def test_real_addresses_and_pinned_drivers(self):
        fresh = root_build.load(only=["67_vms.py"])
        for kind in fresh.VM_OS.values():
            for url in (kind.get("image"), kind.get("sums")):
                self.assertTrue(url is None or url.startswith(("https://cloud-images.ubuntu.com/", "https://cloud.debian.org/")))
        self.assertTrue(fresh.VM_DRIVERS["url"].startswith("https://fedorapeople.org/"))
        self.assertRegex(fresh.VM_DRIVERS["sha256"], "^[0-9a-f]{64}$")

    @unittest.skipUnless(XMLLINT and os.path.isfile(os.path.join(SCHEMAS, "domain.rng")), "libvirt's schemas are not here")
    def test_the_xml_is_valid_for_libvirt(self):
        texts = []
        self.create()
        texts.append(("domain", self.domain()["xml"]))
        texts.append(("network", self.fake.networks["kw-nat"]["xml"]))
        self.create("win", os="windows11", cpus=4, memory_mb=8192, disk_gb=80, iso=self.iso())
        texts.append(("domain", self.domain("win")["xml"]))
        self.create("lin", os="iso", network="lan", iso="setup.iso")
        texts.append(("domain", self.domain("lin")["xml"]))
        for kind, text in texts:
            path = self.t / f"{kind}.xml"
            path.write_text(text)
            done = subprocess.run([XMLLINT, "--noout", "--relaxng", os.path.join(SCHEMAS, kind + ".rng"), str(path)],
                                  capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, done.stderr[:2000])


class WebTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def helper(args, data=None, timeout=60):
            self.calls.append((args, data))
            return {"ok": True}

        patch = mock.patch.object(machine, "helper", helper)
        patch.start()
        self.addCleanup(patch.stop)

    def action(self, verb, **req):
        return api_areas.action("vm", verb, {"do": "vm", "verb": verb, **req})

    def test_the_module_is_collected(self):
        self.assertNotIn("api_vms", api_areas.BROKEN)
        for table, path in ((api_areas.GET, "/api/vms"), (api_areas.GET, "/api/vms/get"), (api_areas.DOWNLOADS, "/api/vms/shot"),
                            (api_areas.UPLOADS, "/api/vms/iso"), (api_areas.SOCKETS, "/api/vms/console")):
            self.assertIn(path, table)

    def test_good_actions_reach_the_helper(self):
        spec = {"id": "web", "os": "debian-13", "cpus": 2, "password": "hemmelig-kode", "start": True}
        self.assertEqual(self.action("create", spec=spec)[1], 200)
        self.assertEqual(self.calls[-1], (["vms", "create"], spec))
        for verb in ("start", "stop", "kill", "restart", "eject"):
            self.action(verb, name="web")
            self.assertEqual(self.calls[-1][0], ["vms", verb, "web"])
        self.action("edit", name="web", spec={"cpus": 4})
        self.action("autostart", name="web", on=True)
        self.assertEqual(self.calls[-1][0], ["vms", "autostart", "web", "on"])
        self.action("remove", name="web")
        self.assertEqual(self.calls[-1], (["vms", "remove", "web"], {"delete_disk": False}))
        self.action("restore", place="data", folder="web-20260101-000000")
        self.action("purge", place="data", folder="web-20260101-000000")
        self.action("snapshot", name="web", label="før")
        self.action("revert", name="web", snapshot="kw-20260101-000000-abcd")
        self.assertEqual(self.calls[-1][0], ["vms", "revert", "web", "kw-20260101-000000-abcd"])
        self.action("snapshot-delete", name="web", snapshot="kw-20260101-000000-abcd")
        self.action("iso-delete", place="data", iso="d.iso")
        self.assertEqual(self.calls[-1], (["vms", "iso-delete"], {"place": "data", "name": "d.iso"}))

    def test_bad_shapes_never_reach_the_helper(self):
        for verb, req in (("create", {}), ("create", {"spec": {"id": "../x"}}), ("create", {"spec": {"id": "web", "xml": "<a/>"}}),
                          ("create", {"spec": {"id": "web", "cpus": [1]}}), ("start", {"name": "a;b"}), ("start", {"name": 5}),
                          ("edit", {"name": "web"}), ("edit", {"name": "web", "spec": {"uuid": "x"}}),
                          ("autostart", {"name": "web", "on": "yes"}), ("remove", {"name": "web", "delete_disk": "no"}),
                          ("restore", {"place": "data", "folder": "../.."}), ("revert", {"name": "web", "snapshot": "--all"}),
                          ("snapshot", {"name": "web", "label": "a\nb"}), ("iso-delete", {"place": "data", "iso": "../a.iso"}),
                          ("console", {"name": "../x"})):
            with self.subTest(verb=verb, req=req):
                payload, status = self.action(verb, **req)
                self.assertEqual((payload["ok"], status), (False, 400))
        self.assertEqual(self.calls, [])

    def test_the_screen_key_opens_once_for_one_machine(self):
        payload, _ = self.action("console", name="web")
        console = payload["console"]
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(console["path"]).query)
        self.assertEqual(api_vms.socket_console(query), ({"args": ["vms", "console", "web"]}, 200))
        self.assertEqual(api_vms.socket_console(query)[1], 403)
        self.assertNotIn(console["key"], json.dumps(self.calls))
        self.assertIn(urllib.parse.quote(console["path"], safe=""), console["viewer"])
        key = self.action("console", name="web")[0]["console"]["key"]
        self.assertEqual(api_vms.socket_console({"id": ["other"], "key": [key]})[1], 403)
        key = self.action("console", name="web")[0]["console"]["key"]
        with mock.patch.object(api_vms.time, "monotonic", lambda: 10 ** 9):
            self.assertEqual(api_vms.socket_console({"id": ["web"], "key": [key]})[1], 403)
        self.assertEqual(api_vms.socket_console({})[1], 403)
        for _ in range(200):
            self.action("console", name="web")
        self.assertLessEqual(len(api_vms._tickets), api_vms.MAX_TICKETS)

    def test_picture_and_upload_plans(self):
        self.assertEqual(api_vms.shot({"id": ["web"]}), ({"args": ["vms", "shot", "web"], "inline": True}, 200))
        self.assertEqual(api_vms.shot({"id": ["a/b"]})[1], 400)
        self.assertEqual(api_vms.iso_upload({"place": ["data"], "name": ["a b.iso"]}, 7),
                         ({"args": ["vms", "iso-upload", "data", "7", "a b.iso"]}, 200))
        for query in ({"place": ["data"], "name": ["../a.iso"]}, {"place": [".."], "name": ["a.iso"]}, {}):
            self.assertEqual(api_vms.iso_upload(query, 7)[1], 400)
        self.assertEqual(api_vms.get_one({"id": ["x y"]})[1], 400)


if __name__ == "__main__":
    unittest.main()
