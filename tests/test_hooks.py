"""The foundation for the area modules: the helper's hooks and places, the build into one file and the web's collector."""
import contextlib
import errno
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import machine  # noqa: E402
import root_build  # noqa: E402
from root_build import build_root  # noqa: E402


class Helper(unittest.TestCase):
    """The built helper without any area module, with its folders in a temporary place."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(os.path.realpath(tmp.name))
        for name in ("state", "data", "etc"):
            (self.t / name).mkdir(mode=0o700)
        self.m = m = root_build.load(only=[])
        m.STATE, m.DATA, m.ROOT_UID = str(self.t / "state"), str(self.t / "data"), os.getuid()
        m.CONFIG, m.STANDBY = str(self.t / "etc" / "machine.json"), str(self.t / "etc" / "standby.json")
        m.RESERVE_ROOT, m.RESERVE_OPEN = str(self.t / "reserve"), str(self.t / "reserve" / "kiosk")
        m.ZIGBEE_ROOT, m.DRIVES = str(self.t / "zigbee"), str(self.t / "drev")
        m.run = lambda args, timeout=20, merge=True, log=None: (0, "")
        m.containers = lambda: None  # no docker on the machine

    def config(self, **data):
        path = pathlib.Path(self.m.CONFIG)
        path.write_text(json.dumps(data))
        path.chmod(0o644)
        return self.m.load_conf()

    def dead_job(self, app, what, number):
        jid = f"20260101-000000-{number:06x}"
        self.m.save_job({"id": jid, "app": app, "what": what, "state": "running", "t": 0, "phase": None})
        return jid


class HandlerTest(Helper):
    def test_first_word_goes_to_the_module_and_the_built_in_commands_stay(self):
        self.m.HANDLERS["kwtest"] = lambda conf, args: {"args": args}
        self.m.HANDLERS["catalog"] = lambda conf, args: {"taken": True}
        self.assertEqual(self.m.answer(["kwtest", "a"]), {"args": ["kwtest", "a"]})
        self.assertNotIn("taken", self.m.answer(["catalog"]))
        for args in (["nope"], []):
            with self.assertRaises(self.m.Refused):
                self.m.answer(args)

    def test_a_stream_that_answered_itself_gets_no_extra_line(self):
        self.m.HANDLERS["kwtest"] = lambda conf, args: None
        out = io.StringIO()
        with mock.patch.object(self.m.os, "geteuid", lambda: 0), mock.patch.object(self.m.os, "umask"), \
                mock.patch.object(self.m.sys, "argv", ["helper", "kwtest"]), contextlib.redirect_stdout(out):
            self.assertEqual(self.m.main(), 0)
        self.assertEqual(out.getvalue(), "")


class RecoverTest(Helper):
    def test_a_modules_dead_job_is_cleaned_up_by_its_hook_without_docker(self):
        seen = []
        self.m.RECOVER["kwtest-a"] = lambda conf, job: seen.append(job["app"])

        def broken(conf, job):
            raise OSError(errno.ENOSPC, "full")

        self.m.RECOVER["kwtest-b"] = broken
        good, bad = self.dead_job("vm-abc", "kwtest-a", 1), self.dead_job("disk-ata.X_1", "kwtest-b", 2)
        app = self.dead_job("someapp", "update", 3)
        with contextlib.redirect_stderr(io.StringIO()):
            self.m.recover_all(self.config())
        self.assertEqual(seen, ["vm-abc"])
        self.assertEqual(self.m.read_job(good)["state"], "failed")
        self.assertIn("Oprydning", self.m.read_job(bad)["error"])
        self.assertEqual(self.m.read_job(app)["state"], "running")  # app jobs still wait for docker

    def test_a_modules_job_without_a_hook_never_touches_containers(self):
        self.m.containers = lambda: self.fail("looked at the containers")
        jid = self.dead_job("jellyfin", "kwtest-none", 4)
        self.m.settle_app(self.config(), "jellyfin", False)
        self.assertEqual(self.m.read_job(jid)["state"], "failed")

    def test_the_app_jobs_are_the_ones_the_helper_runs(self):
        self.assertEqual(set(self.m.APP_JOBS), set(root_build.load(only=[]).WORK))

    def test_a_dead_job_with_a_hook_never_reaches_the_app_clean_up(self):
        self.m.RECOVER["kwtest"] = lambda conf, job: None
        self.m.containers = lambda: self.fail("looked at the containers")
        self.dead_job("store", "kwtest", 1)
        self.m.settle_app(self.config(), "store", False)


class JobNameTest(Helper):
    def test_lock_names(self):
        for name in ("jellyfin", "share", "store", "feature", "vm-" + "a" * 31, "disk-ata-WDC_WD40.1:0", "disk-sdb"):
            self.assertTrue(self.m.JOB_APP.fullmatch(name), name)
        for name in ("", "a", "_reserve", "disk-../x", "disk-.x", "a/b", "disk-a/b", "disk-" + "a" * 101, "share\n"):
            self.assertFalse(self.m.JOB_APP.fullmatch(name), name)

    def test_a_modules_job_is_queued_and_run(self):
        done = []
        self.m.WORK["kwtest"] = lambda conf, job, spec: done.append(spec)
        conf = self.config()
        for bad in ("../x", "_reserve", "disk-a/b"):
            with self.assertRaises(self.m.Refused):
                self.m.queue_job(conf, bad, "kwtest")
        jid = self.m.queue_job(conf, "disk-ata.X_1", "kwtest", {"a": 1})["job"]
        self.assertEqual(self.m.run_job(conf, jid)["state"], "ok")
        self.assertEqual(done, [{"a": 1}])


class BeforeTakeoverTest(Helper):
    def test_a_failing_or_hanging_hook_never_stops_a_takeover(self):
        seen, stuck = [], threading.Event()
        self.addCleanup(stuck.set)

        def broken(conf, run):
            raise RuntimeError("boom")

        self.m.HOOK_SECONDS = 0.2
        self.m.BEFORE_TAKEOVER += [broken, lambda conf, run: stuck.wait(30), lambda conf, run: sys.exit(1),
                                   lambda conf, run: seen.append(type(run).__name__)]
        began = time.monotonic()
        with contextlib.redirect_stderr(io.StringIO()):
            reply = self.m.reserve_run(self.config(), "takeover")
        self.assertEqual((reply["failed"], seen), ([], ["Run"]))
        self.assertLess(time.monotonic() - began, 5)

    def test_all_hooks_together_get_one_waiting_time(self):
        stuck, started = threading.Event(), []
        self.addCleanup(stuck.set)
        self.m.HOOK_SECONDS = 0.5
        self.m.BEFORE_TAKEOVER += [lambda conf, run, number=number: (started.append(number), stuck.wait(30))
                                   for number in range(6)]
        began = time.monotonic()
        self.m.reserve_run(self.config(), "takeover")
        self.assertLess(time.monotonic() - began, 2.5)  # one each would be 3 s and more
        self.assertEqual(sorted(started), list(range(6)))  # every one still gets its start

    def test_other_hooks_keep_their_own_time(self):
        done = []
        self.m.HOOK_SECONDS = 0.4
        hooks = [lambda number=number: (time.sleep(0.25), done.append(number)) for number in range(3)]
        self.m.run_hooks(hooks)
        self.assertEqual(done, [0, 1, 2])

    def test_not_called_when_the_takeover_is_refused(self):
        seen = []
        self.m.BEFORE_TAKEOVER.append(lambda conf, run: seen.append(1))
        with self.assertRaises(self.m.Refused):
            self.m.reserve_run(self.config(main_down_file=str(self.t / "no-signal")), "takeover")
        self.assertEqual(seen, [])


class AtBootTest(Helper):
    def test_only_at_boot_and_also_when_the_recovery_fails(self):
        seen = []

        def broken(conf):
            raise KeyError("x")

        self.m.AT_BOOT += [broken, lambda conf: seen.append(1)]
        conf_free = mock.patch.object(self.m, "through_sudo", lambda: False)
        with conf_free, contextlib.redirect_stderr(io.StringIO()):
            self.m.answer(["recover"])
            self.assertEqual(seen, [])
            self.m.answer(["recover", "--boot"])
            with mock.patch.object(self.m, "clean_backup_tmp", side_effect=OSError("disk")), self.assertRaises(OSError):
                self.m.answer(["recover", "--boot"])
        self.assertEqual(seen, [1, 1])


class PlacesTest(Helper):
    def folder(self, *parts, mode=0o755):
        path = self.t.joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        path.chmod(mode)
        return str(path)

    def places(self, *rows, **extra):
        conf = self.config(places=list(rows), **extra)
        return [p["id"] for p in conf["places"]], {p["id"]: p["error"] for p in conf["bad_places"]}

    def test_good_places_come_after_the_system_disk(self):
        data = self.folder("reserve", "kiosk")
        conf = self.config(places=[{"id": "data", "name": " Data ", "path": data, "min_free_gb": 120}], min_free_gb=7)
        self.assertEqual(conf["places"], [{"id": "system", "name": "Systemdisken", "path": self.m.DATA, "min_free_gb": 7.0},
                                          {"id": "data", "name": "Data", "path": data, "min_free_gb": 120.0}])
        self.assertEqual(self.m.place_of(conf, "data")["path"], data)
        with self.assertRaises(self.m.Refused):
            self.m.place_of(conf, "other")
        self.assertEqual([p["id"] for p in self.config()["places"]], ["system"])

    def test_what_can_never_be_a_place(self):
        self.folder("reserve", "ha"), self.folder("zigbee"), self.folder("ok", "inner"), self.folder("drev", "usb")
        os.symlink(self.t / "ok", self.t / "link")
        rows = {"reserve": str(self.t / "reserve"), "ha": str(self.t / "reserve" / "ha"), "parent": str(self.t),
                "zigbee": str(self.t / "zigbee"), "etc": "/etc/kiosk", "root": "/", "relative": "x/y", "dots": str(self.t / "ok" / ".." / "ok"),
                "link": str(self.t / "link"), "gone": str(self.t / "gone"), "open": self.folder("open", mode=0o777),
                "usb": str(self.t / "drev" / "usb"), "drives": str(self.t / "drev"), "data": self.m.DATA}
        good, bad = self.places(*[{"id": k, "name": k, "path": v} for k, v in rows.items()])
        self.assertEqual(good, ["system"])
        self.assertEqual(set(bad), set(rows))
        self.assertIn("monteret", bad["usb"])

    def test_a_mounted_drive_and_no_overlap(self):
        usb, ok = self.folder("drev", "usb"), self.folder("ok", "inner")
        with mock.patch.object(self.m.os.path, "ismount", lambda p: p == usb):
            good, bad = self.places({"id": "usb", "name": "USB", "path": usb}, {"id": "in", "name": "In", "path": ok},
                                    {"id": "out", "name": "Out", "path": str(self.t / "ok")},
                                    {"id": "in", "name": "Twice", "path": self.folder("third")})
        self.assertEqual(good, ["system", "usb", "in"])
        self.assertEqual(set(bad), {"out", "in"})

    def test_hostile_rows_never_raise(self):
        path = self.folder("fine")
        rows = [None, 7, "x", [], {}, {"id": "system", "name": "x", "path": path}, {"id": ["a"], "name": "x", "path": path},
                {"id": "aa", "name": 5, "path": path}, {"id": "bb", "name": "x\n", "path": path},
                {"id": "cc", "name": "x", "path": path, "min_free_gb": "120GB"},
                {"id": "dd", "name": "x", "path": path, "min_free_gb": float("inf")},
                {"id": "ee", "name": "x", "path": "/a\0b"}, {"id": "ff", "name": "x", "path": "/" + "a" * 5000},
                {"id": "gg", "name": "x", "path": {"a": 1}}]
        for places in (rows, "x", 5, {"a": 1}):
            conf = self.config(places=places)
            self.assertEqual([p["id"] for p in conf["places"]], ["system"])
            self.assertTrue(conf["bad_places"])

    def test_the_reserves_folders_are_protected(self):
        m = root_build.load(only=[])
        for path in ("/", "/srv", "/srv/reserve", "/srv/reserve/ha", "/srv/reserve/kioskx", "/srv/reserve/kiosk/../ha", "//srv/reserve",
                     "/srv/zigbee-reserve", "/srv/zigbee-reserve/data", "srv", "", None):
            self.assertTrue(m.protected_path(path), path)
        for path in ("/srv/reserve/kiosk", "/srv/reserve/kiosk/apps", "/srv/kiosk-apps", "/srv/drev/usb", "/mnt/disk"):
            self.assertFalse(m.protected_path(path), path)


class SurroundingsTest(unittest.TestCase):
    def test_the_boot_unit_comes_after_but_needs_neither_vms_nor_shares(self):
        setup = (ROOT / "scripts" / "setup-machine.sh").read_text(encoding="utf-8")
        unit = setup[setup.index("[Unit]"):setup.index("[Service]")]
        after = next(line for line in unit.splitlines() if line.startswith("After="))
        self.assertEqual(sorted(after[6:].split()), ["docker.service", "libvirtd.service", "smbd.service"])
        self.assertNotIn("Requires=", unit)
        for line in unit.splitlines():
            if line.startswith(("Wants=", "BindsTo=")):
                self.assertNotRegex(line, "libvirtd|smbd")

    def test_a_release_checks_the_built_helper(self):
        check = (ROOT / "scripts" / "check-release.sh").read_text(encoding="utf-8")
        self.assertIn('python3 "$ROOT/tools/build_root.py" --check\n', check)

    def test_the_modules_jobs_have_titles_in_both_languages(self):
        import ui_base
        for table in ("JOB_DOING", "JOB_FAILED", "JOB_TITLE"):
            text = re.search(rf"^var {table}=\{{(.*?)\}};$", ui_base.JS, re.M | re.S)[1]
            rows = dict(re.findall(r"'?([a-z-]+)'?:'([^']*)'", text))
            for what in ("disk-format", "disk-smart", "file-copy", "file-move", "file-delete", "share-rights", "share-empty"):
                self.assertIn(what, rows, f"{table} {what}")
                self.assertIn(rows[what], ui_base.EN, f"{table} {what}")


class BuildTest(unittest.TestCase):
    CORE = "import os\nX = 1\n\n\ndef main():\n    pass\n"

    def helper(self):
        return (ROOT / "scripts" / "machine-root.py").read_text(encoding="utf-8")

    def test_the_committed_helper_is_the_build_output(self):
        core = build_root.core_of(self.helper())
        built = build_root.build(core, build_root.modules(ROOT / "rootsrc"))
        self.assertTrue(built == self.helper(), "run python3 tools/build_root.py")
        self.assertEqual(build_root.build(build_root.core_of(built), build_root.modules(ROOT / "rootsrc")), built)

    def test_the_built_helper_passes_the_checks_of_an_installed_2_1_0(self):
        source = pathlib.Path(root_build.build()).read_bytes()
        self.assertLess(len(source), 1_000_000)
        self.assertTrue(re.search(r"^HELPER_VERSION = ([0-9]{1,6})$", source.decode("utf-8", "replace"), re.M))
        compile(source, "machine-root.py", "exec")

    def test_a_module_cannot_replace_a_name_or_import(self):
        for text in ("X = 2\n", "def main():\n    pass\n", "os = 1\n", "for X in ():\n    pass\n", "import re\n",
                     "def f():\n    import re\n", "def broken(:\n"):
            with self.assertRaises(build_root.BuildError, msg=text):
                build_root.build(self.CORE, [("60_a.py", text)])
        with self.assertRaises(build_root.BuildError):
            build_root.build(self.CORE, [("60_a.py", "Y = 1\n"), ("61_b.py", "def Y():\n    pass\n")])
        with self.assertRaises(build_root.BuildError):
            build_root.build(self.CORE, [("60_a.py", "Y = '" + "a" * 1_000_000 + "'\n")])
        with self.assertRaises(build_root.BuildError):
            build_root.core_of(self.CORE + build_root.BEGIN)

    def test_a_full_disk_leaves_the_old_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "scripts").mkdir(), (root / "rootsrc").mkdir()
            (root / "scripts" / "machine-root.py").write_text(self.CORE)
            (root / "rootsrc" / "60_a.py").write_text("Y = 1\n")
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(build_root.main(["--check"], root), 1)
                with mock.patch.object(build_root.os, "fsync", side_effect=OSError(errno.ENOSPC, "full")):
                    self.assertEqual(build_root.main([], root), 1)
                self.assertEqual((root / "scripts" / "machine-root.py").read_text(), self.CORE)
                self.assertEqual(os.listdir(root / "scripts"), ["machine-root.py"])
                self.assertEqual((build_root.main([], root), build_root.main(["--check"], root)), (0, 0))
                (root / "rootsrc" / "extra.py").write_text("")
                self.assertEqual(build_root.main([], root), 1)


class AreasTest(unittest.TestCase):
    TABLES = ("GET", "ACTIONS", "DOWNLOADS", "UPLOADS", "SOCKETS", "EN", "BROKEN")

    def setUp(self):
        saved = {name: dict(getattr(api_areas, name)) for name in self.TABLES}
        self.addCleanup(lambda: [(getattr(api_areas, n).clear(), getattr(api_areas, n).update(v)) for n, v in saved.items()])

    def area(self, name, **tables):
        sys.modules[name] = module = types.ModuleType(name)
        module.__dict__.update(tables)
        self.addCleanup(sys.modules.pop, name, None)

    def test_the_areas_that_are_there_load(self):
        api_areas.load()
        self.assertEqual(api_areas.BROKEN, {})

    def test_missing_and_broken_areas_are_left_out(self):
        self.area("kw_bad", GET={"/api/server/x": lambda q: ({}, 200)})
        self.area("kw_half", GET={"/api/half/x": lambda q: ({}, 200)}, ACTIONS={"x": None})
        with contextlib.redirect_stderr(io.StringIO()):
            api_areas.load(("kw_not_there", "kw_bad", "kw_half"))
        self.assertEqual(set(api_areas.BROKEN), {"kw_bad", "kw_half"})
        self.assertNotIn("/api/half/x", api_areas.GET)

    def test_machine_calls_the_areas_and_a_mistake_stays_there(self):
        self.area("kw_good", GET={"/api/kwtest/x": lambda q: ({"q": q}, 200), "/api/kwtest/boom": lambda q: 1 / 0},
                  ACTIONS={("kwtest", "go"): lambda req: ({"ok": True, "got": req["name"]}, 200), ("app", "kwtest"): lambda req: ({"ok": True}, 200),
                           ("images", "clean"): lambda req: ({"taken": True}, 200)})
        api_areas.load(("kw_good",))
        api_areas.load(("kw_good",))
        self.assertEqual(api_areas.BROKEN, {})
        self.area("kw_second", GET={"/api/kwtest/x": lambda q: ({}, 200)})
        with contextlib.redirect_stderr(io.StringIO()):
            api_areas.load(("kw_second",))
        self.assertIn("kw_second", api_areas.BROKEN)
        self.assertEqual(machine.api_get("/api/kwtest/x", {"a": ["1"]}), ({"q": {"a": ["1"]}}, 200))
        self.assertEqual(machine.api_get("/api/kwtest/none", {})[1], 404)
        with contextlib.redirect_stderr(io.StringIO()):
            payload, status = machine.api_get("/api/kwtest/boom", {})
        self.assertEqual((payload["ok"], status), (False, 500))
        act = lambda do, verb: machine.api_action(json.dumps({"do": do, "verb": verb, "name": "n"}))
        self.assertEqual(act("kwtest", "go"), ({"ok": True, "got": "n"}, 200))
        self.assertEqual(act("app", "kwtest"), ({"ok": True}, 200))
        self.assertEqual(act("kwtest", "none")[1], 400)
        with mock.patch.object(machine, "helper", lambda *a, **k: {"ok": True}):
            self.assertEqual(act("images", "clean"), ({"ok": True}, 200))


if __name__ == "__main__":
    unittest.main()
