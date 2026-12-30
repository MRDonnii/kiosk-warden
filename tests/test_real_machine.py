"""One test for every mistake found by running Warden on a real Ubuntu, with the words and answers seen there."""
import ast
import io
import json
import os
import pathlib
import re
import shutil
import sys
import tarfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import root_build  # noqa: E402
import test_feature_budget  # noqa: E402
import test_shares  # noqa: E402
from fake_apps import AppsCase, compose, web  # noqa: E402

TAKEN = ("Error response from daemon: failed to set up container networking: driver failed programming external connectivity on "
         "endpoint demo (4f1c): failed to bind host port 0.0.0.0:8200/tcp: address already in use")


class Docker(AppsCase):
    def test_a_taken_port_is_said_in_plain_words(self):
        for text in (TAKEN, "Bind for 0.0.0.0:8200 failed: port is already allocated",
                     "listen tcp4 0.0.0.0:8200: bind: address already in use",
                     "failed to bind host port for [::]:8200:172.18.0.2:80/tcp: address already in use"):
            with self.subTest(text=text):
                self.assertIn("Porten 8200 bruges", self.m.docker_says(text, "x"))
        self.assertEqual(self.m.docker_says("a\nno such image", "x"), "no such image")

    def test_a_start_that_fails_does_not_leave_half_an_app_running(self):
        self.install(services={"web": web(), "db": {"image": "postgres:17"}})
        self.cmd("stack", "stop", "demo")
        self.assertEqual(self.running(), [])

        def half(_args):  # compose has started the database when the page's port turns out to be taken
            state = self.host.load()
            for c in state["containers"]:
                if c["Service"] == "db":
                    c["State"].update(Running=True, Status="running")
            self.host.save(state)

        self.host.hook[" up "] = half
        self.host.fail_on[" up "] = (1, TAKEN)
        self.assertIn("Porten 8200 bruges", self.refused("stack", "start", "demo"))
        self.assertEqual(self.running(), [])

    def test_a_failed_start_of_a_running_app_does_not_stop_it(self):
        self.install()
        self.host.fail_on[" up "] = (1, TAKEN)
        self.refused("stack", "start", "demo")
        self.assertEqual(self.running(), ["web"])

    def test_rollback_goes_to_the_image_the_app_ran_on(self):
        self.install()
        ran = self.containers()[0]["Image"]
        state = self.host.load()  # another app, or somebody by hand, fetched a newer one under the same name
        state["images"]["nginx:1.29"] = "sha256:" + "b" * 64
        state["registry"]["nginx:1.29"] = "sha256:" + "c" * 64
        state["crash"] = ["web"]
        self.host.save(state)

        def calm(args):  # only the new version crashes
            if self.host.load()["images"]["nginx:1.29"] == ran:
                self.host.set(crash=[])

        self.host.hook[" up "] = calm
        job = self.job(self.cmd("stack", "update", "demo"))
        self.assertEqual(job["state"], "failed", job)
        self.assertEqual((self.containers()[0]["Image"], self.running()), (ran, ["web"]))
        self.assertNotIn("..", job["error"])

    def test_an_id_used_by_a_stack_is_refused_by_the_old_install(self):
        self.install()
        spec = {"id": "demo", "name": "Demo", "image": "nginx:1.29", "ports": [], "folders": [], "env": [], "devices": []}
        with self.assertRaises(self.m.Refused) as caught:
            self.m.build_spec(spec, self.m.load_conf(), {})
        self.assertIn("allerede en app", str(caught.exception))

    def test_passwords_in_addresses_are_not_shown(self):
        self.assertTrue(self.m.stack_secret("DATABASE_URL", "postgres://app:hemmelig@db:5432/app"))
        self.assertTrue(self.m.stack_secret("QUEUE", "redis://:hemmelig@redis"))
        self.assertFalse(self.m.stack_secret("SITE", "http://192.168.1.4:8080/a"))
        self.assertFalse(self.m.stack_secret("PORT", 80))
        self.install(env=[{"service": "web", "key": "DATABASE_URL", "value": "postgres://app:hemmelig@db/app"},
                          {"service": "web", "key": "TZ", "value": "UTC"}])
        self.assertNotIn("hemmelig", json.dumps(self.cmd("stack", "get", "demo")))

    def test_the_sandbox_hides_the_home_folders(self):
        """DynamicUser means ProtectHome=read-only, and that wins over a TemporaryFileSystem on /home."""
        self.m.STACK_SANDBOX = True
        prefix, _ = self.m.stack_sandbox("/x")
        self.assertIn("--property=ProtectHome=tmpfs", prefix)
        hidden = next(a for a in prefix if "TemporaryFileSystem=" in a).split("=", 2)[2].split()
        self.assertNotIn("/home", hidden)  # systemd refuses to start with both


class DriveBack(AppsCase):
    """A drive that is pulled out or comes late: Docker gives the app up for good, or it goes on with the dead drive."""

    def setUp(self):
        super().setUp()
        self.m.STACK_PROC = str(self.t / "proc")
        (self.t / "proc/self").mkdir()
        (self.t / "proc/self/mountinfo").write_text(f"90 1 8:81 / {self.big} rw - ext4 /dev/sdf1 rw\n")
        self.install(place="big")
        self.starts = len(self.host.calls("docker compose")) and len(self.ups())

    def ups(self):
        return [c for c in self.host.calls("docker compose") if "up" in c]

    def sees(self, device):
        """The running container, and the device its folder is on."""
        state = self.host.load()
        for c in state["containers"]:
            c["State"]["Pid"] = 77
        self.host.save(state)
        (self.t / "proc/77").mkdir(exist_ok=True)
        (self.t / "proc/77/mountinfo").write_text(f"5 1 0:9 / / rw\n9 5 {device} /demo/data /data rw - ext4 /dev/x rw\n")

    def dies(self):
        state = self.host.load()
        for c in state["containers"]:
            c["State"].update(Running=False, Status="exited", ExitCode=139)
        self.host.save(state)

    def back(self):
        self.m.stack_wake(self.m.load_conf(), str(self.big))
        return len(self.ups()) - self.starts

    def test_an_app_docker_gave_up_is_started(self):
        self.dies()
        self.assertEqual((self.back(), self.running()), (1, ["web"]))

    def test_an_app_stopped_by_hand_stays_stopped(self):
        self.cmd("stack", "stop", "demo")
        self.assertEqual((self.back(), self.running()), (0, []))
        self.cmd("stack", "start", "demo")
        self.dies()
        self.back()
        self.assertEqual(self.running(), ["web"])

    def test_an_app_that_went_on_with_the_dead_drive_is_restarted(self):
        self.sees("8:65")
        self.assertEqual((self.back(), self.running()), (1, ["web"]))
        self.assertTrue(any("stop" in c for c in self.host.calls("docker compose")))

    def test_an_app_that_has_the_right_drive_is_left_alone(self):
        self.sees("8:81")
        self.assertEqual((self.back(), self.running()), (0, ["web"]))

    def test_apps_elsewhere_and_apps_with_a_job_are_left_alone(self):
        self.dies()
        self.m.stack_wake(self.m.load_conf(), str(self.t / "other"))
        self.cmd("stack", "backup", "demo")
        self.assertEqual((self.back(), self.running()), (0, []))

    def test_at_boot_an_app_that_was_stopped_for_a_missing_drive_comes_back(self):
        os.rename(self.big / "demo", self.big / "gone")
        self.m.stack_at_boot(self.m.load_conf())
        self.assertEqual((self.running(), self.host.calls("systemd-run")), ([], self.host.calls("systemd-run")[:1]))
        os.rename(self.big / "gone", self.big / "demo")
        self.m.stack_at_boot(self.m.load_conf())
        self.assertEqual(self.host.calls("systemd-run")[-1][-2:], ["stack", "wake"])
        self.cmd("stack", "wake")
        self.assertEqual(self.running(), ["web"])

    def test_a_helper_that_has_finished_is_not_run_again(self):
        self.install("two", services={"web": web(ports=[]), "init": {"image": "busybox:1", "restart": "no"}}, place="big")
        state = self.host.load()
        for c in state["containers"]:
            if c["Service"] == "init":
                c["State"].update(Running=False, Status="exited")
        self.host.save(state)
        before = len(self.ups())
        self.back()
        self.assertEqual(len(self.ups()), before)


class Restore(AppsCase):
    def test_what_is_left_out_is_told(self):
        self.install()
        reply = self.cmd("stack", "backup", "demo")
        self.job(reply)
        name = self.cmd("stack", "backups", "demo")["backups"][0]["file"]
        path = self.data / ".stack-backup" / "demo" / name
        with tarfile.open(path) as tar:
            members = [(m, tar.extractfile(m).read() if m.isfile() else None) for m in tar.getmembers()]
        with tarfile.open(path, "w:gz") as tar:
            for info, data in members:
                tar.addfile(info, io.BytesIO(data) if data is not None else None)
            device = tarfile.TarInfo("demo/data/mem")
            device.type, device.devmajor, device.devminor = tarfile.CHRTYPE, 1, 1
            tar.addfile(device)
        job = self.job(self.cmd("stack", "restore", "demo", name))
        self.assertEqual(job["state"], "ok", job)
        self.assertIn("Ikke alt blev gendannet", job["warning"])
        self.assertFalse(os.path.lexists(self.data / "demo/data/mem"))
        self.assertEqual(self.running(), ["web"])

    def test_any_failure_while_unpacking_takes_the_half_away(self):
        self.install()
        self.job(self.cmd("stack", "backup", "demo"))
        name = self.cmd("stack", "backups", "demo")["backups"][0]["file"]
        for fault in (TypeError("x"), OSError(5, "x"), EOFError()):
            with self.subTest(fault=fault), mock.patch.object(tarfile.TarFile, "extractall", side_effect=fault):
                job = self.job(self.cmd("stack", "restore", "demo", name))
                self.assertEqual(job["state"], "failed")
                self.assertEqual(list(self.data.glob(".restore-*")), [])
                self.assertEqual(self.running(), ["web"])


class Input(unittest.TestCase):
    def test_thousands_of_brackets_are_refused_like_any_other_nonsense(self):
        m = root_build.load(only=[])
        for text in (b"[" * 200_000, b'{"a":' * 60_000, b"\xff\xfe{", b"[1,"):
            with self.subTest(text=text[:8]), mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(text))):
                self.assertRaises(m.Refused, m.read_stdin)


class FullDisk(AppsCase):
    def test_a_file_that_cannot_be_written_leaves_the_old_one_and_nothing_else(self):
        path = self.t / "etc" / "x.json"
        self.m.atomic_write(str(path), "old")
        with mock.patch.object(self.m.os, "fsync", side_effect=OSError(28, "No space left on device")):
            self.assertRaises(OSError, self.m.atomic_write, str(path), "new")
        self.assertEqual((path.read_text(), [p.name for p in path.parent.glob(".x.json*")]), ("old", []))


class Jobs(AppsCase):
    def test_what_an_interrupted_job_says_is_true(self):
        says = self.m.interrupted
        self.assertIn("rullet tilbage", says({"what": "stack-update", "phase": "swap"}))
        self.assertIn("rullet tilbage", says({"what": "update", "phase": "pull"}))
        for what in ("feature", "store", "share-rights", None):
            self.assertIn("Start det igen", says({"what": what}))
            self.assertNotIn("rullet tilbage", says({"what": what}))
        self.assertIn("er gennemført", says({"what": "stack-update", "phase": "committed"}))

    def test_leftovers_of_killed_jobs_are_cleared_and_the_rest_is_kept(self):
        tmp = pathlib.Path(self.m.STATE) / "tmp"
        tmp.mkdir(parents=True)
        now = time.time()
        for name, age in (("store-old", 90000), ("store-new", 60), ("x.env", 4000), ("y.env", 60), ("z.zip", 90000), ("w.zip", 4000)):
            path = tmp / name
            if "." in name:
                path.write_text("x")
            else:
                (path / "sub").mkdir(parents=True)
            os.utime(path, (now - age, now - age))
        (tmp / "link").symlink_to(self.t / "etc")
        with mock.patch.object(self.m, "read_text", lambda path, *a: "1000000.0 1\n" if path == "/proc/uptime" else ""):
            self.m.clean_tmp()
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["link", "store-new", "w.zip", "y.env"])
        with mock.patch.object(self.m, "read_text", lambda path, *a: "0.0 1\n"):  # just started: nothing can be in use
            self.m.clean_tmp()
        self.assertEqual(list(tmp.iterdir()), [])
        self.assertTrue((self.t / "etc").is_dir())  # the link went, not what it pointed at


class Feature(test_feature_budget.FeatureCase):
    def test_what_follows_an_installed_package_runs_once_and_only_after_success(self):
        seen = []
        self.m.AFTER_FEATURE[:] = [lambda conf, fid: seen.append((fid, "places" in conf))]
        self.fails = True
        self.feature("shares", "failed")
        self.assertEqual(seen, [])
        self.fails = False
        self.feature("shares")
        self.assertEqual(seen, [("shares", True)])

    def test_a_follow_up_that_fails_does_not_undo_the_install(self):
        self.m.AFTER_FEATURE[:] = [lambda conf, fid: 1 / 0]
        with mock.patch("sys.stderr", io.StringIO()):
            self.feature("shares")
        self.assertTrue(self.installed()["shares"])


class Takeover(test_feature_budget.BudgetCase):
    """A libvirt that hangs must not cost the standby its time or its memory."""

    def setUp(self):
        super().setUp()
        self.standby(running=False)
        self.memory(32000, 1000)
        self.vm("kw-a", 8192, 8000, 4000001)  # higher than any real process number
        self.vm("kw-b", 8192, 8000, 4000002)
        self.signals = []
        patcher = mock.patch.object(self.m.os, "kill", self.kill)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.obeys = True

    def kill(self, pid, sign):
        self.signals.append((pid, sign.name))
        if self.obeys or sign.name == "SIGKILL":
            shutil.rmtree(self.t / "proc" / str(pid))

    def room(self):
        start = time.monotonic()
        with mock.patch("sys.stderr"):
            self.m.budget_make_room(self.m.load_conf(), None)
        return time.monotonic() - start

    def test_when_nothing_answers_the_processes_are_ended_at_once(self):
        self.host.fail_on["virsh"] = (124, "Svarede ikke i tide")
        self.assertLess(self.room(), 2)
        self.assertEqual(sorted(self.signals), [(4000001, "SIGTERM"), (4000002, "SIGTERM")])
        self.assertEqual(len(self.host.calls("virsh")), 2)  # the list and one shutdown, not one wait for every machine

    def test_when_it_stops_answering_halfway(self):
        self.stubborn = {"kw-a", "kw-b"}
        real = self.host.hook["virsh"]

        def virsh(args):
            real(args)
            if args[3] == "shutdown":
                self.host.fail_on["list --name"] = self.host.fail_on["destroy"] = (124, "")

        self.host.hook["virsh"] = virsh
        self.assertLess(self.room(), 2)
        self.assertEqual({p for p, _ in self.signals}, {4000001, 4000002})

    def test_only_our_own_machines_are_ended(self):
        folder = self.t / "proc/4000003"
        folder.mkdir()
        (folder / "cmdline").write_text("qemu-system-x86_64\0-name\0guest=ha-reserve,debug-threads=on\0")
        self.host.fail_on["virsh"] = (124, "")
        self.room()
        self.assertNotIn(4000003, [p for p, _ in self.signals])

    def test_memory_of_machines_is_counted_without_libvirt(self):
        self.host.fail_on["virsh"] = (1, "")
        self.assertEqual(self.cmd("budget")["vms_mb"], 16000)


class English(unittest.TestCase):
    def test_every_refusal_of_the_helper_comes_out_in_english(self):
        """The web part sends them through the same words the page is translated with; half a sentence is no translation."""
        import server
        danish = re.compile(r"\b(er|ikke|kan|kunne|skal|bruges|findes|allerede|mappe[nr]?|drevet|disken|og|af|på|til|som|blev|med|"
                            r"en|den|det|igen|være|har|fra|må|eller|ved|under|efter)\b|[æøå]", re.I)
        left = {}
        tree = ast.parse((ROOT / "scripts" / "machine-root.py").read_text())
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or getattr(call.func, "id", "") != "Refused":
                continue
            for part in (p for arg in call.args for p in ast.walk(arg) if isinstance(p, ast.JoinedStr) or isinstance(p, ast.Constant)):
                values = part.values if isinstance(part, ast.JoinedStr) else [part]
                text = "".join(v.value if isinstance(v, ast.Constant) else "QQ" for v in values if not isinstance(v, ast.Constant)
                               or isinstance(v.value, str))
                shown = server.localize_html(text, "en")
                words = [w for w in danish.findall(shown.replace("(chmod o+x)", "")) if w.lower() not in ("under", "")]
                if words or re.search("[æøå]", shown):
                    left[text] = shown
        self.assertEqual(left, {})


class Shares(test_shares.Case):
    """wsdd: the package's own unit has another name on Ubuntu 24.04, and by default it listens on every Docker network."""

    def cards(self, **cards):
        net = self.t / "net"
        for name, parts in cards.items():
            (net / name).mkdir(parents=True)
            for part in parts:
                (net / name / part).mkdir()
        self.m.SHARE_NET, self.m.SHARE_UNITS = str(net), str(self.t / "units")

    def test_only_cards_with_the_machines_own_address(self):
        self.cards(enp0s3=["device"], docker0=["bridge", "lower_veth1"], veth1=["master"], lo=[], wlan0=["device"])
        self.assertEqual(self.m.share_cards(), ["enp0s3", "wlan0"])

    def test_a_card_in_a_bridge_is_reached_through_the_bridge(self):
        self.cards(eno1=["device", "master"], eno2=["device", "master"], bond0=["bonding", "lower_eno1", "lower_eno2", "master"],
                   br0=["bridge", "lower_bond0", "lower_vnet0"], vnet0=["master"], virbr0=["bridge"])
        self.assertEqual(self.m.share_cards(), ["br0"])

    def test_discovery_uses_the_unit_that_is_there(self):
        self.cards(enp0s3=["device"], docker0=["bridge"])
        self.m.unit_show = lambda unit: {"LoadState": "loaded" if unit == "wsdd-server.service" else "not-found"}
        self.m.share_discovery()
        text = (self.t / "units/wsdd-server.service.d/kiosk-warden.conf").read_text()
        self.assertIn("-i enp0s3\n", text)
        self.assertNotIn("docker0", text)
        self.assertIn("ExecStart=\nExecStart=", text)
        self.assertIn(["systemctl", "restart", "wsdd-server.service"], self.calls("systemctl"))
        self.m.share_discovery()  # nothing new: only started, so nobody's connection is broken
        self.assertEqual(self.calls("systemctl")[-1], ["systemctl", "start", "wsdd-server.service"])

    def test_rights_do_not_come_from_the_machines_login_rules(self):
        """Ubuntu's PAM sets a umask that made shared files unreadable for the other users."""
        self.user("anna")
        self.add()
        self.assertIn("obey pam restrictions = no\n", self.section("global") or self.own())
        self.assertIn("restrict anonymous = 2\n", self.own())

    def test_samba_starts_anew_when_the_time_machine_folders_change(self):
        """It announces them only when it starts; without that no Mac ever saw the folder."""
        (self.t / "active").touch()
        self.user("anna")

        def told(work):
            before = len(self.calls("systemctl"))
            work()
            return [c[1] for c in self.calls("systemctl")[before:] if c[1] in ("restart", "reload-or-restart") and c[-1] == "smbd.service"]

        self.assertEqual(told(lambda: self.add("Film")), ["reload-or-restart"])
        self.assertEqual(told(lambda: self.add("Backup", time_machine=True, tm_gb=100)), ["restart"])
        self.assertEqual(told(lambda: self.add("Mere")), ["reload-or-restart"])
        self.assertEqual(told(lambda: self.call("remove", name="Backup")), ["restart"])

    def test_a_whole_drive_keeps_working_when_it_is_shared(self):
        drive = self.t / "drev/usb"
        (self.t / "mounts").write_text(f"/dev/sdb1 {drive} ext4 rw 0 0\n")
        self.m.DRIVE_MOUNTS = str(self.t / "mounts")
        (self.t / "groups.json").write_text('["kw-share"]')
        os.chmod(drive, 0o775)
        with mock.patch.object(os.path, "ismount", lambda path: path == str(drive)):
            self.assertIsNone(self.m.place_error(str(drive), []))
            os.chmod(drive, 0o777)
            self.assertIn("andre end root", self.m.place_error(str(drive), []))

    def test_apps_of_both_kinds_are_never_shared(self):
        stacks = self.t / "stacks"
        stacks.mkdir()
        for name in ("postgres.json", "postgres.compose.json", "postgres.env"):
            (stacks / name).write_text("{}")
        self.assertIn("postgres", self.m.app_ids())
        self.assertIn("postgres", self.m.share_warden_folders())
        self.assertIn(".stack-backup", self.m.share_warden_folders())


if __name__ == "__main__":
    unittest.main()
