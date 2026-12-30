"""Network drives: what is written for systemd, what is refused, and above all that a server that is away never makes
anything wait. systemctl, journalctl, smbclient and the network are stand-ins; nothing here touches the machine."""
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_folderbackup  # noqa: E402,F401
import api_netdrives  # noqa: E402
import machine  # noqa: E402
import root_build  # noqa: E402

PASSWORD = "h3mm=lig, med komma"


class Pretend(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)  # as the helper runs
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        for folder in ("state", "etc", "units", "srv/net", "srv/kiosk-apps", "fb"):
            (t / folder).mkdir(parents=True)
        self.m = m = root_build.load()
        m.STATE, m.DATA, m.ROOT_UID = str(t / "state"), str(t / "srv/kiosk-apps"), os.getuid()
        m.CONFIG, m.APPS, m.STANDBY = str(t / "etc/machine.json"), str(t / "etc/apps"), str(t / "etc/standby.json")
        m.NET_ROOT, m.NET_DIR, m.NET_UNITS = str(t / "srv/net"), str(t / "etc/netdrives"), str(t / "units")
        m.NET_MOUNTINFO, m.FBACKUP_DIR = str(t / "mountinfo"), str(t / "fb")
        m.DISK_UNITS = str(t / "units")
        m.run = self.fake_run
        m.file_identity = lambda: (990, 991)
        m.net_interfaces = lambda: [("enp1s0", "192.168.1.5", 24), ("docker0", "172.17.0.1", 16), ("lo", "127.0.0.1", 8)]
        self.names = {"nas.home": "192.168.1.20", "me.home": "192.168.1.5", "far.example": "93.184.216.34",
                      "local": "127.0.0.1"}
        m.net_lookup = lambda host: [self.names.get(host, host)] if host in self.names or host[0].isdigit() else self.gone(host)
        self.up = {("192.168.1.20", 445), ("192.168.1.20", 2049)}
        m.net_connect = lambda address, port, seconds=2: (address, port) in self.up
        m.shutil.which = lambda name, path=None: "/usr/sbin/" + name  # restored below
        self.addCleanup(setattr, m.shutil, "which", self.which)
        self.calls, self.fail, self.journal, self.smb = [], set(), "", (0, "")
        self.mounts([])

    which = staticmethod(__import__("shutil").which)

    def gone(self, host):
        raise OSError("no such name")

    def mounts(self, extra):
        rows = [("/", "ext4", "/dev/sda2"), *extra]
        (self.t / "mountinfo").write_text("".join(
            f"{n} 1 8:{n} / {point.replace(' ', chr(92) + '040')} rw - {fstype} {source.replace(' ', chr(92) + '040')} rw\n"
            for n, (point, fstype, source) in enumerate(rows, 1)), encoding="utf-8")

    def fake_run(self, args, timeout=20, merge=True, log=None):
        self.calls.append(list(args))
        if args[0] == "journalctl":
            return 0, self.journal
        if args[0] == "smbclient":
            auth = args[args.index("-A") + 1] if "-A" in args else None
            self.auth = None if auth is None else (pathlib.Path(auth).read_text(), stat.S_IMODE(os.stat(auth).st_mode), auth)
            return self.smb
        if args[0] == "showmount":
            return 0, "/srv/backup 192.168.1.0/24\n/bad path *\n"
        if args[:2] == ["systemctl", "start"] and args[2] in self.fail:
            return 1, "Job failed"
        return 0, ""

    def conf(self):
        return self.m.load_conf()

    def add(self, **over):
        req = {"name": "nas", "title": "NAS", "kind": "smb", "server": "nas.home", "share": "backup", "user": "anna",
               "password": PASSWORD, **over}
        return self.m.net_add(self.conf(), req)

    def unit(self, suffix, name="nas"):
        return (self.t / "units" / self.m.net_unit_name(name, suffix)).read_text(encoding="utf-8")


class AddTest(Pretend):
    def test_units_are_safe_and_the_password_is_only_in_its_own_file(self):
        self.assertEqual(self.add(), {"drive": "nas"})
        mount, auto = self.unit("mount"), self.unit("automount")
        options = mount.split("Options=")[1].split("\n")[0].split(",")
        for wanted in ("nosuid", "nodev", "noexec", "soft", "ro", "_netdev", "uid=990", "gid=991"):
            self.assertIn(wanted, options)
        self.assertNotIn("rw", options)
        self.assertIn("What=//nas.home/backup", mount)
        self.assertIn("TimeoutSec=20", mount)
        self.assertIn("StartLimitIntervalSec=0", mount)
        self.assertIn("LazyUnmount=yes", mount)
        self.assertNotIn("[Install]", mount)  # only the automount starts with the machine
        self.assertIn("WantedBy=multi-user.target", auto)
        cred = self.t / "etc/netdrives/nas.cred"
        self.assertEqual(stat.S_IMODE(cred.stat().st_mode), 0o600)
        self.assertIn(f"password={PASSWORD}\n", cred.read_text(encoding="utf-8"))
        everything = mount + auto + (self.t / "etc/netdrives/nas.json").read_text() + repr(self.calls) + repr(self.m.net_list(self.conf()))
        self.assertNotIn(PASSWORD, everything)
        order = [c[1:3] for c in self.calls if c[0] == "systemctl"]
        self.assertEqual(order[:4], [["daemon-reload"], ["start", "srv-net-nas.mount"], ["stop", "srv-net-nas.mount"],
                                     ["enable", "--now"]])

    def test_write_and_nfs(self):
        self.add(write=True)
        self.assertIn(",rw,", self.unit("mount"))
        self.add(name="nfs-1", kind="nfs", share="/srv/backup")
        text = self.unit("mount", "nfs-1")
        self.assertIn("Type=nfs4", text)
        self.assertIn("What=nas.home:/srv/backup", text)
        for wanted in ("nosuid", "nodev", "noexec", "soft", "timeo=100", "retry=0", "ro"):
            self.assertIn(wanted, text.split("Options=")[1].split("\n")[0].split(","))
        self.assertFalse((self.t / "etc/netdrives/nfs-1.cred").exists())
        self.assertIn("srv-net-nfs\\x2d1.mount", os.listdir(self.t / "units"))

    def test_a_guest_has_no_login_file(self):
        self.add(user="", password="ignored")
        self.assertIn(",guest,", self.unit("mount"))
        self.assertFalse((self.t / "etc/netdrives/nas.cred").exists())

    def test_a_refused_mount_leaves_nothing_behind(self):
        self.fail = {"srv-net-nas.mount"}
        self.journal = "mount error(13): Permission denied"
        with self.assertRaisesRegex(self.m.Refused, "afviste adgangen"):
            self.add()
        self.assertEqual(os.listdir(self.t / "units"), [])
        self.assertEqual(os.listdir(self.t / "etc/netdrives"), [])
        self.assertFalse((self.t / "srv/net/nas").exists())

    def test_what_is_refused(self):
        bad = [{"server": "far.example"}, {"server": "me.home"}, {"server": "local"}, {"server": "-x"},
               {"server": "nas.home/x"}, {"share": "a/b"}, {"share": "a,uid=0"}, {"share": "a%n"}, {"share": "a\nb"},
               {"user": "a\nb"}, {"user": "a,b"}, {"password": "a\nb"}, {"password": 7}, {"name": "../x"}, {"name": "A"},
               {"kind": "ftp"}, {"kind": "nfs", "share": "/a/../b"}, {"kind": "nfs", "share": "rel"},
               {"domain": "a b"}, {"server": "nope.home"}]
        for change in bad:
            with self.subTest(change), self.assertRaises(self.m.Refused):
                self.add(**change)
        self.assertEqual(os.listdir(self.t / "units"), [])
        self.assertEqual([c for c in self.calls if c[0] == "systemctl"], [])

    def test_a_server_that_is_away_is_not_tried(self):
        self.up = set()
        with self.assertRaisesRegex(self.m.Refused, "svarer ikke"):
            self.add()
        self.assertEqual([c for c in self.calls if c[0] == "systemctl"], [])

    def test_somebody_elses_unit_is_never_overwritten(self):
        (self.t / "units/srv-net-nas.mount").write_text("[Mount]\nWhat=/dev/sdz1\n")
        with self.assertRaises(self.m.Refused):
            self.add()
        self.assertEqual((self.t / "units/srv-net-nas.mount").read_text(), "[Mount]\nWhat=/dev/sdz1\n")

    def test_remove_and_change_to_read_only(self):
        self.add(write=True)
        self.m.net_set_write(self.conf(), {"name": "nas", "write": False})
        self.assertIn(",ro,", self.unit("mount"))
        (self.t / "fb/a.json").write_text('{"name":"aa","title":"Billeder","dest":{"type":"net","id":"nas"},'
                                          '"sources":[{"root":"place:x","path":"","folder":"x"}]}')
        (self.t / "fb/a.json").rename(self.t / "fb/aa.json")
        with self.assertRaisesRegex(self.m.Refused, "Billeder"):
            self.m.net_remove(self.conf(), {"name": "nas"})
        (self.t / "fb/aa.json").unlink()
        self.m.net_remove(self.conf(), {"name": "nas"})
        self.assertEqual(os.listdir(self.t / "units"), [])
        self.assertEqual(os.listdir(self.t / "etc/netdrives"), [])

    def test_while_the_standby_runs_nothing_is_changed(self):
        self.add(write=True)
        self.calls.clear()
        self.m.remember(active={"at": 1, "boot": "x"})
        conf = self.conf()
        for work in (lambda: self.add(name="other"), lambda: self.m.net_remove(conf, {"name": "nas"}),
                     lambda: self.m.net_set_write(conf, {"name": "nas", "write": False}),
                     lambda: self.m.net_test(conf, {"name": "nas"}), lambda: self.m.net_install(conf)):
            with self.assertRaisesRegex(self.m.Refused, "Reserven"):
                work()
        self.assertEqual([c for c in self.calls if c[:1] in (["systemctl"], ["systemd-run"]) and c[1:2] != ["show"]], [])
        self.assertTrue(self.m.net_list(conf)["standby"])

    def test_the_standby_counts_as_busy_when_it_cannot_be_told(self):
        self.m.reserve_record = lambda: (_ for _ in ()).throw(OSError("broken"))
        with mock.patch("sys.stderr"):
            self.assertTrue(self.m.net_standby_busy(self.conf()))


class AwayTest(Pretend):
    def setUp(self):
        super().setUp()
        self.add()
        self.point = str(self.t / "srv/net/nas")

    def test_the_list_says_the_state_without_opening_the_drive(self):
        conf = self.conf()
        self.m.net_space = lambda point: (5, 10)
        self.assertEqual(self.m.net_list(conf)["drives"][0]["state"], "off")
        self.mounts([(self.point, "autofs", "systemd-1")])
        self.assertEqual(self.m.net_list(conf)["drives"][0]["state"], "ready")
        self.mounts([(self.point, "autofs", "systemd-1"), (self.point, "cifs", "//nas.home/backup")])
        row = self.m.net_list(conf)["drives"][0]
        self.assertEqual((row["state"], row["free"]), ("ok", 5))
        self.up = set()
        row = self.m.net_list(conf)["drives"][0]
        self.assertEqual((row["state"], row["free"]), ("down", None))

    def test_the_gate_refuses_before_anything_is_opened(self):
        with self.assertRaisesRegex(self.m.Refused, "ikke sat til"):
            self.m.net_gate("nas")
        self.mounts([(self.point, "autofs", "systemd-1")])
        self.up = set()
        self.m.net_bounded = lambda *a: self.fail("the drive was touched")
        with self.assertRaisesRegex(self.m.Refused, "svarer ikke"):
            self.m.net_gate("nas")

    def test_the_gate_wants_the_right_folder_mounted(self):
        self.mounts([(self.point, "autofs", "systemd-1")])
        with self.assertRaisesRegex(self.m.Refused, "svarer ikke"):  # nothing came: only the empty automount is there
            self.m.net_gate("nas")
        self.mounts([(self.point, "autofs", "systemd-1"), (self.point, "cifs", "//other/backup")])
        with self.assertRaises(self.m.Refused):
            self.m.net_gate("nas")
        self.mounts([(self.point, "autofs", "systemd-1"), (self.point, "cifs", "//nas.home/backup")])
        self.assertEqual(self.m.net_gate("nas")["name"], "nas")

    def test_the_files_page_gets_the_drive_and_is_not_held_up_by_it(self):
        self.m.share_folders = lambda conf: []
        conf = self.conf()
        row = next(r for r in self.m.file_roots(conf) if r["id"] == "share:net:nas")
        self.assertEqual(row["deny"], {"KioskWarden-backup"})
        self.assertTrue(api_areas  # the id passes the web side's own check
                        and __import__("api_files").ROOT_ID.fullmatch(row["id"]))
        self.up = set()
        self.mounts([(self.point, "autofs", "systemd-1")])
        with self.assertRaisesRegex(self.m.Refused, "svarer ikke"):
            self.m.file_root(conf, "share:net:nas")
        opened = []
        real = self.m.file_root
        self.m.file_root = lambda c, rid, **kw: opened.append(rid) or real(c, rid, **kw)
        self.m.pwd = mock.Mock()
        self.m.file_as_user = lambda work: None
        self.m.file_boot(conf)
        self.assertNotIn("share:net:nas", opened)  # start-up does not wake network drives

    def test_shares_of_a_server(self):
        self.smb = (0, "Disk|backup|Kopier\nDisk|C$|\nIPC|IPC$|x\nDisk|Fælles dok|\n")
        got = self.m.net_shares(self.conf(), {"kind": "smb", "server": "nas.home", "user": "anna", "password": PASSWORD})
        self.assertEqual([s["name"] for s in got["shares"]], ["backup", "Fælles dok"])
        self.assertEqual(self.auth[1], 0o600)
        self.assertFalse(os.path.exists(self.auth[2]))
        self.assertNotIn(PASSWORD, repr(self.calls))
        self.smb = (1, "session setup failed: NT_STATUS_LOGON_FAILURE")
        with self.assertRaisesRegex(self.m.Refused, "afviste"):
            self.m.net_shares(self.conf(), {"kind": "smb", "server": "nas.home"})
        got = self.m.net_shares(self.conf(), {"kind": "nfs", "server": "nas.home"})
        self.assertEqual(got["shares"], [{"name": "/srv/backup", "note": ""}, {"name": "/bad", "note": ""}])

    def test_find_looks_only_at_the_home_network(self):
        asked = []
        self.m.net_connect = lambda address, port, seconds=2: asked.append(address) or address == "192.168.1.20"
        self.m.socket.gethostbyaddr, before = (lambda a: ("nas.home", [], [a])), self.m.socket.gethostbyaddr
        try:
            got = self.m.net_find(self.conf())["servers"]
        finally:
            self.m.socket.gethostbyaddr = before
        self.assertEqual(got, [{"address": "192.168.1.20", "name": "nas.home", "smb": True, "nfs": True}])
        self.assertTrue(all(a.startswith("192.168.1.") for a in asked))
        self.assertNotIn("192.168.1.5", asked)

    def test_packages_and_the_port_mapper_stays_closed(self):
        row = self.m.FEATURE_SETS["netdrives"]
        self.assertEqual(set(row["packages"]), {"cifs-utils", "nfs-common", "smbclient"})
        self.assertIn("rpcbind.socket", row["masks"])
        self.assertIn("/srv/net", self.m.PLACE_NEVER)


class NeverHangsTest(unittest.TestCase):
    def test_a_stuck_child_is_left_behind_and_holds_no_pipe(self):
        """The web page waits for the helper's output to close; a child stuck on a dead drive must not keep it open."""
        code = ("import sys,time\nsys.path.insert(0,%r)\nimport root_build\nm=root_build.load()\n"
                "start=time.monotonic()\nprint(m.net_bounded(lambda: time.sleep(60), 1), flush=True)\n" % str(ROOT / "tests"))
        began = time.monotonic()
        done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, timeout=30, check=True)
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual(done.stdout.strip(), b"(False, None)")

    def test_answers_and_errors_come_back(self):
        m = root_build.load()
        self.assertEqual(m.net_bounded(lambda: [1, 2], 5), (True, [1, 2]))
        self.assertEqual(m.net_bounded(lambda: os.stat("/nope/nope"), 5), (False, 2))

    def test_a_name_that_never_resolves_is_given_up(self):
        m = root_build.load()
        m.net_lookup = lambda host: time.sleep(60)
        began = time.monotonic()
        self.assertFalse(m.net_answers("slow.home", "smb"))
        self.assertLess(time.monotonic() - began, 6)


class WebTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        patch = mock.patch.object(machine, "helper", lambda args, data=None, timeout=60: self.sent.append((args, data)) or {"ok": True})
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_web_side_passes_only_known_fields(self):
        body, status = api_netdrives.add({"name": "nas", "kind": "smb", "server": "nas", "share": "a", "password": "x",
                                          "options": "exec", "user": "u"})
        self.assertEqual((status, body["ok"]), (200, True))
        self.assertNotIn("options", self.sent[0][1])
        self.assertEqual(self.sent[0][0], ["netdrive", "add"])
        for bad in ({"name": "nas", "kind": "smb", "server": "a b", "share": "a"}, {"name": "../", "kind": "smb"},
                    {"name": "nas", "kind": "smb", "server": "nas", "share": ["a"]}):
            self.assertEqual(api_netdrives.add(bad)[1], 400)
        self.assertEqual(api_netdrives.write({"name": "nas", "write": "yes"})[1], 400)
        self.assertEqual(api_netdrives.remove({"name": "x/y"})[1], 400)

    def test_addresses_are_registered(self):
        self.assertNotIn("api_netdrives", api_areas.BROKEN)
        self.assertIn("/api/netdrives", api_areas.GET)
        self.assertIn(("netdrive", "add"), api_areas.ACTIONS)


if __name__ == "__main__":
    unittest.main()
