"""Folder copies against real folders in a temporary directory: versions, links, resuming, retention, reading back and
restoring, and every case where nothing may be written or deleted. The mounts are a pretend list; nothing else is faked in
the copy engine."""
import errno
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_folderbackup  # noqa: E402
import machine  # noqa: E402
import root_build  # noqa: E402


class Job:
    def __init__(self):
        self.data, self.lines = {"id": "20261230-020000-abc123"}, []

    def say(self, text):
        self.lines.append(text)

    step = say

    def save(self, **changes):
        self.data.update(changes)


class Pretend(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        for folder in ("state", "etc", "units", "fb", "netdrives", "srv/kiosk-apps", "srv/disk2/data/filer", "srv/drev/usb"):
            (t / folder).mkdir(parents=True)
        self.m = m = root_build.load()
        m.STATE, m.DATA, m.ROOT_UID = str(t / "state"), str(t / "srv/kiosk-apps"), os.getuid()
        m.CONFIG, m.APPS, m.STANDBY = str(t / "etc/machine.json"), str(t / "etc/apps"), str(t / "etc/standby.json")
        m.FBACKUP_DIR, m.FBACKUP_UNITS, m.NET_DIR = str(t / "fb"), str(t / "units"), str(t / "netdrives")
        m.NET_MOUNTINFO, m.NET_ROOT = str(t / "mountinfo"), str(t / "srv/net")
        m.DRIVES = str(t / "srv/drev")
        m.share_folders = lambda conf: []
        m.run = self.fake_run
        m.fbackup_quiet = lambda jid: None
        m.fbackup_other_disk = lambda fd: True  # the pretend drives are folders on one disk
        m.shutil.which = lambda name, path=None: "/usr/bin/" + name
        self.addCleanup(setattr, m.shutil, "which", self.which)
        self.calls = []
        self.data, self.usb = t / "srv/disk2/data", t / "srv/drev/usb"
        self.src = self.data / "filer"
        self.mounted("disk2", "usb")
        self.write("billeder/a.txt", "en")
        self.write("billeder/2026/b.txt", "to")
        self.write("c.txt", "tre")

    which = staticmethod(shutil.which)

    def fake_run(self, args, timeout=20, merge=True, log=None):
        self.calls.append(list(args))
        return 0, ""

    def mounted(self, *names):
        points = {"disk2": self.t / "srv/disk2", "usb": self.usb}
        rows = [("/", "ext4")] + [(str(points[n]), "ext4") for n in names]
        (self.t / "mountinfo").write_text("".join(f"{i} 1 8:{i} / {p} rw - {f} /dev/sd{i} rw\n" for i, (p, f) in enumerate(rows, 1)))

    def conf(self):
        conf = self.m.load_conf()
        conf["places"] = [{"id": "system", "name": "Systemdisken", "path": self.m.DATA, "min_free_gb": 0},
                          {"id": "data", "name": "Data", "path": str(self.data), "min_free_gb": 0},
                          {"id": "usb", "name": "USB", "path": str(self.usb), "min_free_gb": 0}]
        return conf

    def write(self, rel, text, when=None):
        path = self.src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if when:
            os.utime(path, (when, when))
        return path

    def add(self, **over):
        req = {"name": "billeder", "title": "Billeder", "dest": {"type": "place", "id": "usb"},
               "sources": [{"root": "place:data", "path": ""}], **over}
        return self.m.fbackup_add(self.conf(), req)

    def base(self, name="billeder"):
        return self.usb / "KioskWarden-backup" / name

    def versions(self):
        folder = self.base() / "versions"
        return sorted((p for p in folder.iterdir() if p.is_dir()), key=lambda p: self.m.fbackup_order(p.name)) if folder.exists() else []

    def copy(self):
        self.m.work_fbackup_run(self.conf(), Job(), {"name": "billeder"})
        return self.versions()[-1]

    def state(self):
        return self.m.fbackup_state("billeder")

    def files(self, version):
        top = version / "Data"
        return {str(p.relative_to(top)): p.read_text() for p in top.rglob("*") if p.is_file() and not p.is_symlink()}


class CopyTest(Pretend):
    def test_first_and_second_version(self):
        os.symlink("/etc/passwd", self.src / "genvej")
        self.assertEqual(self.add(), {"copy": "billeder", "links": True})
        first = self.copy()
        self.assertEqual(self.files(first), {"billeder/a.txt": "en", "billeder/2026/b.txt": "to", "c.txt": "tre"})
        self.assertTrue((first / "Data/genvej").is_symlink())  # copied as a link, never followed
        self.assertEqual(os.readlink(first / "Data/genvej"), "/etc/passwd")
        self.write("c.txt", "tre, rettet", time.time() + 100)
        (self.src / "billeder/a.txt").unlink()
        second = self.copy()
        self.assertEqual(self.files(second), {"billeder/2026/b.txt": "to", "c.txt": "tre, rettet"})
        self.assertEqual(self.files(first)["c.txt"], "tre")  # the old version is untouched
        self.assertEqual(self.files(first)["billeder/a.txt"], "en")
        self.assertEqual((first / "Data/billeder/2026/b.txt").stat().st_ino, (second / "Data/billeder/2026/b.txt").stat().st_ino)
        state = self.state()
        self.assertTrue(state["ok"])
        self.assertEqual(state["error"], "")
        self.assertEqual([v["files"] for v in state["versions"]], [2, 3])
        self.assertIn(["sync", "-f", "--"], [c[:3] for c in self.calls])

    def test_without_links_every_version_is_whole_and_said(self):
        with mock.patch.object(os, "link", side_effect=OSError(errno.EPERM, "no links")):
            self.assertFalse(self.add()["links"])
            first, second = self.copy(), self.copy()
        self.assertNotEqual((first / "Data/c.txt").stat().st_ino, (second / "Data/c.txt").stat().st_ino)
        self.assertEqual(self.files(second)["c.txt"], "tre")
        self.assertFalse(self.state()["links"])

    def test_carries_on_after_a_power_cut(self):
        self.add()
        part = self.base() / ".partial/Data"
        (part / "billeder").mkdir(parents=True)
        shutil.copy2(self.src / "billeder/a.txt", part / "billeder/a.txt")
        kept = (part / "billeder/a.txt").stat().st_ino
        (part / "billeder/.kw-tmp-dead").write_text("half")
        (part / "gone.txt").write_text("not in the source any more")
        (part / "c.txt").write_text("t")  # cut in the middle of an older try
        version = self.copy()
        self.assertEqual(self.files(version), {"billeder/a.txt": "en", "billeder/2026/b.txt": "to", "c.txt": "tre"})
        self.assertEqual((version / "Data/billeder/a.txt").stat().st_ino, kept)
        self.assertFalse((self.base() / ".partial").exists())

    def test_nothing_is_written_when_the_drive_is_away(self):
        self.add()
        shutil.rmtree(self.usb / "KioskWarden-backup")  # what is at the mount point now is the empty folder under it
        self.mounted("disk2")
        with self.assertRaisesRegex(self.m.Refused, "ikke sat i"):
            self.copy()
        self.assertEqual(os.listdir(self.usb), [])
        self.assertIn("ikke sat i", self.state()["error"])
        self.mounted("disk2", "usb")
        with self.assertRaisesRegex(self.m.Refused, "rigtige drev"):  # another drive in the same place
            self.copy()
        self.assertEqual(os.listdir(self.usb), [])

    def test_another_copys_folder_is_not_taken(self):
        self.add()
        (self.base() / ".kw-backup.json").write_text('{"id":"somebody else"}')
        with self.assertRaisesRegex(self.m.Refused, "rigtige drev"):
            self.copy()
        self.assertEqual(self.versions(), [])

    def test_a_source_that_is_away_or_empty_makes_no_version(self):
        self.add()
        first = self.copy()
        self.mounted("usb")  # the drive with the folders is gone; an empty folder may be left in its place
        with self.assertRaisesRegex(self.m.Refused, "En af mapperne"):
            self.copy()
        self.mounted("disk2", "usb")
        for name in os.listdir(self.src):
            path = self.src / name
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        with self.assertRaisesRegex(self.m.Refused, "tomme"):
            self.copy()
        self.assertEqual(self.versions(), [first])
        self.assertEqual(self.files(first)["c.txt"], "tre")

    def test_no_room_means_no_copy_and_nothing_deleted(self):
        self.add()
        first = self.copy()
        self.write("big", "x" * 5000)
        with mock.patch.object(os, "fstatvfs", return_value=mock.Mock(f_bavail=1, f_frsize=100)):
            with self.assertRaisesRegex(self.m.Refused, "ikke plads"):
                self.copy()
        self.assertEqual(self.versions(), [first])

    def test_a_drive_that_fills_up_or_goes_away_in_the_middle(self):
        self.add()
        first = self.copy()
        self.write("new.txt", "ny")
        for number_, words in ((errno.ENOSPC, "plads"), (errno.EHOSTDOWN, "afbrudt")):
            with mock.patch.object(self.m, "fbackup_data", side_effect=OSError(number_, "x")):
                with self.assertRaisesRegex(self.m.Refused, words):
                    self.copy()
            self.assertEqual(self.versions(), [first])
        self.assertEqual(self.files(self.copy())["new.txt"], "ny")

    def test_a_file_that_cannot_be_read_keeps_the_old_versions(self):
        self.add(keep=1, months=0)
        first = self.copy()
        self.write("bad.txt", "x")
        real = self.m.fbackup_data

        def read(run_, source, target):
            raise OSError(errno.EIO, "read error")

        with mock.patch.object(self.m, "fbackup_data", read):
            with self.assertRaisesRegex(self.m.Refused, "kunne ikke læses"):
                self.copy()
        self.assertEqual(len(self.versions()), 2)
        self.assertTrue(first.exists())
        self.assertFalse(self.state()["versions"][0]["complete"])
        self.assertIs(self.m.fbackup_data, real)

    def test_the_standby_stops_a_running_copy(self):
        self.add()
        busy = iter([False])
        self.m.FBACKUP_CHECK_SECONDS = 0
        self.m.net_standby_busy = lambda conf: next(busy, True)
        with self.assertRaisesRegex(self.m.Refused, "Reserven går forud"):
            self.copy()
        self.assertEqual(self.versions(), [])

    def test_names_that_differ_only_in_capitals_on_a_drive_without(self):
        self.add()
        self.write("C.TXT", "stor")
        real = self.m.fbackup_abilities
        self.m.fbackup_abilities = lambda fd: {**real(fd), "cases": False}
        self.copy()
        self.assertEqual(self.state()["cannot"], 1)


class KeepTest(Pretend):
    def rows(self, *names, bad=()):
        return [{"version": n, "complete": n not in bad} for n in sorted(names, reverse=True)]

    def test_newest_and_one_a_month(self):
        rows = self.rows("2026-01-30_0200", "2026-02-01_0200", "2026-02-28_0200", "2026-03-01_0200", "2026-03-02_0200",
                         "2026-03-03_0200", bad=("2026-03-03_0200",))
        self.assertEqual(self.m.fbackup_keep(rows, 1, 2), {"2026-03-02_0200", "2026-02-28_0200"})
        self.assertEqual(self.m.fbackup_keep(rows, 1, 0), {"2026-03-02_0200"})
        self.assertEqual(self.m.fbackup_keep(self.rows("2026-03-02_0200"), 0, 0), {"2026-03-02_0200"})

    def test_old_versions_go_after_a_new_one_and_the_data_stays(self):
        self.add(keep=2, months=0)
        for _ in range(4):
            self.copy()
        self.assertEqual(len(self.versions()), 2)
        self.assertEqual(self.files(self.versions()[-1])["c.txt"], "tre")
        self.assertEqual(sorted(os.listdir(self.base() / "versions")),
                         sorted([v.name for v in self.versions()] + [v.name + ".json" for v in self.versions()]))

    def test_many_fewer_files_holds_everything_until_somebody_has_looked(self):
        for n in range(20):
            self.write(f"many/{n}", str(n))
        self.add(keep=1, months=0)
        self.copy()
        shutil.rmtree(self.src / "many")
        shutil.rmtree(self.src / "billeder")
        self.copy()
        self.copy()
        self.assertEqual(len(self.versions()), 3)
        self.assertIn("Der er kun 1 filer mod 23", self.state()["hold"])
        self.m.fbackup_edit(self.conf(), {"name": "billeder", "release": True})
        self.copy()
        self.assertEqual(len(self.versions()), 1)

    def test_reading_back_finds_damage_and_then_nothing_old_is_deleted(self):
        self.add(keep=1, months=0)
        version = self.copy()
        self.m.work_fbackup_verify(self.conf(), Job(), {"name": "billeder"})
        self.assertEqual((self.state()["verify"]["files"], self.state()["verify"]["bad"]), (3, 0))
        damaged = version / "Data/c.txt"
        when = damaged.stat()
        damaged.write_text("tr3")
        os.utime(damaged, ns=(when.st_atime_ns, when.st_mtime_ns))
        with self.assertRaisesRegex(self.m.Refused, "ikke læses rigtigt"):
            self.m.work_fbackup_verify(self.conf(), Job(), {"name": "billeder"})
        self.assertEqual(self.state()["bad"], ["Data/c.txt"])
        later = self.copy()  # the damaged file is read from the original again, not linked
        self.assertEqual(self.files(later)["c.txt"], "tre")
        self.assertEqual(len(self.versions()), 2)


class RestoreTest(Pretend):
    def setUp(self):
        super().setUp()
        self.add()
        self.version = self.copy().name

    def restore(self, path):
        job = Job()
        self.m.work_fbackup_restore(self.conf(), job, {"name": "billeder", "version": self.version, "path": path})
        return job.data["restored"]["name"]

    def test_a_file_comes_back_beside_the_current_one(self):
        self.write("c.txt", "ødelagt", time.time() + 100)
        name = self.restore("Data/c.txt")
        self.assertRegex(name, r"^c \(gendannet \d{4}-\d\d-\d\d\)\.txt$")
        self.assertEqual((self.src / name).read_text(), "tre")
        self.assertEqual((self.src / "c.txt").read_text(), "ødelagt")
        again = self.restore("Data/c.txt")
        self.assertNotEqual(again, name)
        self.assertFalse([n for n in os.listdir(self.src) if n.startswith(".kw-")])

    def test_a_deleted_folder_comes_back(self):
        shutil.rmtree(self.src / "billeder")
        name = self.restore("Data/billeder/2026")
        self.assertEqual((self.src / "billeder" / name / "b.txt").read_text(), "to")
        whole = self.restore("Data")
        self.assertEqual((self.src / whole / "c.txt").read_text(), "tre")

    def test_a_link_in_the_folder_is_never_followed_when_restoring(self):
        outside = self.t / "outside"
        outside.mkdir()
        shutil.rmtree(self.src / "billeder")
        os.symlink(outside, self.src / "billeder")
        with self.assertRaises(self.m.Refused):
            self.restore("Data/billeder/a.txt")
        self.assertEqual(os.listdir(outside), [])

    def test_browsing_and_what_is_refused(self):
        got = self.m.fbackup_browse(self.conf(), {"name": "billeder", "version": self.version, "path": ""})
        self.assertEqual([(e["name"], e["dir"], e["label"]) for e in got["entries"]], [("Data", True, "Data")])
        got = self.m.fbackup_browse(self.conf(), {"name": "billeder", "version": self.version, "path": "Data"})
        self.assertEqual([e["name"] for e in got["entries"]], ["billeder", "c.txt"])
        for path in ("../..", "Data/../..", "Data/.kw-x", "/etc/passwd", "Data//c.txt"):
            with self.subTest(path), self.assertRaises(self.m.Refused):
                self.m.fbackup_browse(self.conf(), {"name": "billeder", "version": self.version, "path": path})
        with self.assertRaises(self.m.Refused):
            self.m.fbackup_browse(self.conf(), {"name": "billeder", "version": "../../..", "path": ""})


class ChoosingTest(Pretend):
    def test_what_is_refused(self):
        self.write("billeder/x", "x")
        bad = [{"dest": {"type": "place", "id": "system"}}, {"dest": {"type": "place", "id": "data"}},
               {"dest": {"type": "place", "id": "nope"}}, {"dest": {"type": "net", "id": "nope"}}, {"sources": []},
               {"sources": [{"root": "place:nope", "path": ""}]}, {"sources": [{"root": "place:data", "path": "../.."}]},
               {"sources": [{"root": "place:data", "path": "nope"}]},
               {"sources": [{"root": "place:data", "path": ""}, {"root": "place:data", "path": "billeder"}]},
               {"name": "../x"}, {"title": "a\nb"}, {"keep": 0, "name": None}, {"hour": 24}, {"enabled": "yes"}]
        for change in bad:
            with self.subTest(change), self.assertRaises(self.m.Refused):
                self.add(**change)
        self.assertEqual(os.listdir(self.t / "fb"), [])

    def test_the_timer_is_there_only_while_something_runs_by_itself(self):
        self.add()
        self.assertEqual(os.listdir(self.t / "units"), [])  # off until switched on
        self.assertFalse(self.m.fbackup_record("billeder")["enabled"])
        self.m.fbackup_edit(self.conf(), {"name": "billeder", "enabled": True})
        self.assertEqual(sorted(os.listdir(self.t / "units")), ["kiosk-warden-copies.service", "kiosk-warden-copies.timer"])
        self.assertIn("copies tick", (self.t / "units/kiosk-warden-copies.service").read_text())
        self.assertIn("Persistent=true", (self.t / "units/kiosk-warden-copies.timer").read_text())
        self.m.fbackup_edit(self.conf(), {"name": "billeder", "enabled": False})
        self.assertEqual(os.listdir(self.t / "units"), [])

    def test_forgetting_a_copy_leaves_the_files(self):
        self.add()
        version = self.copy()
        self.m.fbackup_delete(self.conf(), {"name": "billeder"})
        self.assertEqual(os.listdir(self.t / "fb"), [])
        self.assertTrue((version / "Data/c.txt").exists())

    def test_the_list_never_opens_a_drive(self):
        self.add()
        self.copy()
        self.mounted("disk2")
        with mock.patch.object(self.m, "open_dir", side_effect=AssertionError("opened")):
            got = self.m.fbackup_list(self.conf())
        self.assertEqual(got["copies"][0]["versions"][0]["files"], 3)
        self.assertEqual(got["copies"][0]["dest_name"], "")


class JobTest(Pretend):
    def test_queued_and_run_like_the_helper_does_it(self):
        self.add()
        got = self.m.fbackup_start(self.conf(), {"name": "billeder"}, "fbackup-run")
        unit = [c for c in self.calls if c[0] == "systemd-run"][-1]
        self.assertEqual(unit[-2:], ["job", got["job"]])
        with self.assertRaisesRegex(self.m.Refused, "i gang"):
            self.m.fbackup_start(self.conf(), {"name": "billeder"}, "fbackup-run")
        self.m.run_job(self.conf(), got["job"])
        done = self.m.read_job(got["job"])
        self.assertEqual((done["state"], done["error"]), ("ok", None))
        self.assertEqual(len(self.versions()), 1)

    def test_a_pulled_drive_stops_the_copy_that_uses_it(self):
        self.add()
        got = self.m.fbackup_start(self.conf(), {"name": "billeder"}, "fbackup-run")
        self.m.fbackup_drive_gone(self.conf(), "/srv/drev/other")
        self.assertNotIn("stop", [c[1] for c in self.calls if c[0] == "systemctl"])
        self.m.fbackup_drive_gone(self.conf(), str(self.usb))
        self.assertIn(["systemctl", "stop", "--no-block", f"kiosk-warden-job-{got['job']}.service"], self.calls)


class NightTest(Pretend):
    def setUp(self):
        super().setUp()
        self.add(enabled=True)
        self.m.fbackup_queue = lambda conf, name, what, spec=None: self.calls.append(["queued", what, name])

    def age(self, days):
        rec = self.m.fbackup_record("billeder")
        rec["created"] = rec["since"] = int(time.time() - days * 86400)
        self.m.fbackup_save(rec)

    def queued(self):
        return [c[1] for c in self.calls if c[0] == "queued"]

    def test_not_before_the_coming_night(self):
        self.m.fbackup_tick(self.conf())
        self.assertEqual(self.queued(), [])

    def test_a_missed_night_is_made_up_and_tried_at_most_three_times(self):
        self.age(3)
        for _ in range(5):
            self.m.fbackup_tick(self.conf())
        self.assertEqual(self.queued(), ["fbackup-run"] * 3)
        self.calls.clear()
        self.m.fbackup_note("billeder", ok=int(time.time()), tries=0)
        self.m.fbackup_tick(self.conf())
        self.assertEqual(self.queued(), [])

    def test_read_back_once_a_month(self):
        self.age(40)
        self.m.fbackup_note("billeder", ok=int(time.time()))
        self.m.fbackup_tick(self.conf())
        self.m.fbackup_tick(self.conf())
        self.assertEqual(self.queued(), ["fbackup-verify"])

    def test_the_standby_goes_first(self):
        self.age(3)
        self.m.remember(active={"at": 1, "boot": "x"})
        self.m.fbackup_tick(self.conf())
        self.assertEqual(self.queued(), [])
        self.assertTrue(self.state()["waiting"])
        self.assertNotIn("tries", self.state())
        for work in (lambda: self.add(name="two"), lambda: self.m.fbackup_start(self.conf(), {"name": "billeder"}, "fbackup-run"),
                     lambda: self.m.fbackup_delete(self.conf(), {"name": "billeder"}),
                     lambda: self.m.work_fbackup_run(self.conf(), Job(), {"name": "billeder"})):
            with self.assertRaisesRegex(self.m.Refused, "Reserven"):
                work()

    def test_a_takeover_stops_our_jobs_and_a_cut_job_is_carried_on(self):
        job = {"id": "20261230-020000-abc123", "app": "disk-bk:billeder", "what": "fbackup-run", "state": "running",
               "copy": "billeder", "t": time.time()}
        self.m.save_job(job)
        self.assertIn(self.m.fbackup_before_takeover, self.m.BEFORE_TAKEOVER)
        self.m.fbackup_before_takeover(self.conf(), None)
        self.assertIn(["systemctl", "stop", "--no-block", "kiosk-warden-job-20261230-020000-abc123.service"], self.calls)
        self.age(3)
        self.m.fbackup_tick(self.conf())  # nobody holds its lock: it is dead, and the copy starts again
        self.assertEqual(self.m.read_job(job["id"])["state"], "failed")
        self.assertIn("fortsætter", self.m.read_job(job["id"])["error"])
        self.assertEqual(self.queued(), ["fbackup-run"])


class WebTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        patch = mock.patch.object(machine, "helper", lambda args, data=None, timeout=60: self.sent.append((args, data)) or {"ok": True})
        patch.start()
        self.addCleanup(patch.stop)

    def test_shapes(self):
        good = {"name": "aa", "title": "A", "dest": {"type": "place", "id": "usb", "x": 1},
                "sources": [{"root": "share:Familie", "path": "a"}], "enabled": False, "mount": "/"}
        self.assertEqual(api_folderbackup.add(good)[1], 200)
        self.assertEqual(self.sent[0][1], {"name": "aa", "title": "A", "dest": {"type": "place", "id": "usb"},
                                           "sources": [{"root": "share:Familie", "path": "a"}], "enabled": False})
        for change in ({"sources": "x"}, {"sources": [{"root": "/etc"}]}, {"dest": {"type": "x", "id": "a"}}, {"keep": -1}):
            self.assertEqual(api_folderbackup.add({**good, **change})[1], 400, change)
        self.assertEqual(api_folderbackup.restore({"name": "aa", "version": "x", "path": "a"})[1], 400)
        self.assertEqual(api_folderbackup.restore({"name": "aa", "version": "2026-12-30_0200", "path": ""})[1], 400)
        self.assertEqual(api_folderbackup.edit({"name": "aa"})[1], 400)
        self.assertEqual(api_folderbackup.get_browse({"name": ["aa"], "version": ["2026-12-30_0200"], "path": ["a"]})[1], 200)

    def test_addresses_are_registered_and_the_page_holds_both_parts(self):
        self.assertNotIn("api_folderbackup", api_areas.BROKEN)
        self.assertIn(("copies", "restore"), api_areas.ACTIONS)
        import page_disks
        html = page_disks.render(type("Ctx", (), {"extra": {}})())
        self.assertIn('id="netdrev"', html)
        self.assertIn('id="kopier"', html)


if __name__ == "__main__":
    unittest.main()
