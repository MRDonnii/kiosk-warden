"""Phone messages: what is kept, what is told and when, and how it is sent, against a pretend machine.

No network: sending is replaced, and the only real connections are to a tiny web server on 127.0.0.1. systemctl and
everything else the helper runs is a stand-in. Nothing here touches the machine.
"""
import contextlib
import http.server
import io
import json
import os
import pathlib
import pwd
import socket
import stat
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
import api_notify  # noqa: E402
import machine  # noqa: E402
import root_build  # noqa: E402

USER_KEY = "u" * 26 + "k3Qz"
APP_KEY = "a" * 30
TOPIC = "kiosk-secret-topic-9x8y"
NTFY_TOKEN = "tk_" + "s" * 29


class Base(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)  # as the helper runs
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        for folder in ("state", "run", "units", "etc", "sys", "root/dev/disk/by-id", "root/dev/disk/by-uuid", "drives", "home/kiosk"):
            (t / folder).mkdir(parents=True)
        self.m = m = root_build.load()
        m.STATE, m.RUNTIME, m.ROOT_UID = str(t / "state"), str(t / "run"), os.getuid()
        m.DATA, m.APPS, m.CONFIG = str(t / "data"), str(t / "etc/apps"), str(t / "etc/machine.json")
        m.STANDBY, m.BOOT_ID = str(t / "etc/standby.json"), str(t / "etc/boot_id")
        m.NOTIFY_UNITS, m.NOTIFY_MOUNTS, m.NOTIFY_SYS_BLOCK = str(t / "units"), str(t / "mounts"), str(t / "sys")
        m.DISK_UNITS, m.DRIVES, m.DEV_ROOT = str(t / "units"), str(t / "drives"), str(t / "root")
        m.VM_SPECS = str(t / "etc/vms")
        (t / "etc/boot_id").write_text("one")
        self.now = time.mktime((2030, 3, 10, 12, 0, 0, 0, 0, -1))
        m.notify_clock = lambda: self.now
        self.calls, self.sent, self.answers, self.fail = [], [], {}, None
        m.run = self.fake_run
        self.real_send = m.notify_send
        m.notify_send = self.fake_send

    def fake_run(self, args, timeout=20, merge=True, log=None):
        self.calls.append(list(args))
        for key, reply in self.answers.items():
            if " ".join(args).startswith(key):
                return reply
        if args[:2] == ["systemctl", "show"]:
            return 0, "ActiveState=active\nLoadState=loaded\n"
        if args[0] == "docker":
            return 127, ""
        return 0, ""

    def fake_send(self, cfg, title, text, high=False):
        if self.fail:
            raise self.m.NotifyUnsent(self.fail)
        self.sent.append((title, text, high))

    def conf(self, **raw):
        (self.t / "etc/machine.json").write_text(json.dumps(raw))
        os.chmod(self.t / "etc/machine.json", 0o600)
        return self.m.load_conf()

    def set(self, **spec):
        return self.m.notify_set(self.conf(), spec)

    def turn_on(self, **spec):
        return self.set(service="pushover", pushover={"user": USER_KEY, "token": APP_KEY}, enabled=True, **spec)


class SettingsTests(Base):
    def test_keys_are_root_only_and_never_come_back(self):
        reply = self.turn_on()
        self.set(ntfy={"address": TOPIC, "token": NTFY_TOKEN})
        for text in (json.dumps(reply), json.dumps(self.m.notify_status(self.conf()))):
            for secret in (USER_KEY, APP_KEY, TOPIC, NTFY_TOKEN):
                self.assertNotIn(secret, text)
        self.assertEqual(reply["pushover"], {"set": True, "tail": "k3Qz"})
        self.assertEqual(self.m.notify_status(self.conf())["ntfy"],
                         {"set": True, "server": "ntfy.sh", "tail": "9x8y", "token": True})
        path = self.t / "state/notify/config.json"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertNotIn(USER_KEY, json.dumps(self.calls))  # never an argument to any program

    def test_bad_input_is_refused_and_nothing_is_kept(self):
        for spec in ({"nope": 1}, {"pushover": {"user": "short", "token": APP_KEY}}, {"pushover": {"user": USER_KEY}},
                     {"pushover": "x"}, {"service": "sms"}, {"enabled": "yes"}, {"kinds": {"other": True}},
                     {"kinds": {"main": 1}}, {"quiet": {"from": "25:00"}}, {"quiet": {"on": "x"}}, {"forget": "all"},
                     {"enabled": True}, {"service": "ntfy", "enabled": True}, {"ntfy": {"address": "a b"}},
                     {"ntfy": {"address": "topic", "token": "bad token\n"}}, []):
            with self.assertRaises(self.m.Refused, msg=spec):
                self.m.notify_set(self.conf(), spec)
        self.assertFalse((self.t / "state/notify/config.json").exists())

    def test_ntfy_addresses(self):
        good = {"mytopic": ("ntfy.sh", 443), "https://ntfy.sh/mytopic": ("ntfy.sh", 443),
                "ntfy.example.org/mytopic": ("ntfy.example.org", 443), "https://192.168.1.20:8443/mytopic": ("192.168.1.20", 8443)}
        for text, (host, port) in good.items():
            self.assertEqual(self.m.notify_address(text), {"host": host, "port": port, "topic": "mytopic"}, text)
        for text in ("http://ntfy.sh/x", "ftp://ntfy.sh/x", "https://localhost/x", "https://127.0.0.1/x", "https://[::1]/x",
                     "https://169.254.169.254/x", "https://0.0.0.0/x", "https://user:pw@ntfy.sh/x", "https://ntfy.sh/a/b",
                     "https://ntfy.sh/x?y=1", "https://ntfy.sh/", "https://ntfy.sh:99999/x", "https://ex ample/x"):
            with self.assertRaises(self.m.Refused, msg=text):
                self.m.notify_address(text)

    def test_a_token_never_moves_to_another_server(self):
        self.set(service="ntfy", ntfy={"address": "https://one.example.org/t1", "token": NTFY_TOKEN})
        self.set(ntfy={"address": "https://one.example.org/t2", "token": ""})
        self.assertEqual(self.m.notify_config()["ntfy"]["token"], NTFY_TOKEN)
        self.set(ntfy={"address": "https://two.example.org/t2", "token": ""})
        self.assertEqual(self.m.notify_config()["ntfy"]["token"], "")

    def test_off_until_turned_on_and_the_timer_only_then(self):
        units = self.t / "units"
        self.assertEqual(self.m.notify_check(self.conf()), {"checked": False})
        self.set(service="pushover", pushover={"user": USER_KEY, "token": APP_KEY})
        self.assertEqual(list(units.iterdir()), [])
        self.assertNotIn(["systemctl", "daemon-reload"], self.calls)
        self.set(enabled=True)
        self.assertEqual(sorted(p.name for p in units.iterdir()), ["kiosk-warden-notify.service", "kiosk-warden-notify.timer"])
        self.assertIn(["systemctl", "enable", "--now", "kiosk-warden-notify.timer"], self.calls)
        self.assertIn("notify check", (units / "kiosk-warden-notify.service").read_text())
        self.set(enabled=False)
        self.assertEqual(list(units.iterdir()), [])
        self.assertEqual(self.sent, [])

    def test_the_timer_is_not_installed_while_the_standby_runs(self):
        conf = self.conf(standby_services=[{"unit": "a.service", "name": "A"}])
        with self.assertRaises(self.m.Refused):
            self.m.notify_set(conf, {"service": "pushover", "pushover": {"user": USER_KEY, "token": APP_KEY}, "enabled": True})
        self.assertEqual(list((self.t / "units").iterdir()), [])

    def test_a_timer_that_cannot_start_leaves_it_off(self):
        self.answers["systemctl enable"] = (1, "no")
        with self.assertRaises(self.m.Refused):
            self.turn_on()
        self.assertEqual(list((self.t / "units").iterdir()), [])
        self.assertFalse(self.m.notify_config()["enabled"])

    def test_forgetting_the_keys_turns_it_off(self):
        self.turn_on()
        reply = self.set(forget="pushover")
        self.assertFalse(reply["enabled"])
        self.assertFalse(reply["pushover"]["set"])
        self.assertNotIn(USER_KEY, (self.t / "state/notify/config.json").read_text())


    def test_the_helper_answers_the_commands(self):
        self.conf()
        self.assertEqual(self.m.answer(["notify", "check"]), {"checked": False})
        self.assertFalse(self.m.answer(["notify", "status"])["enabled"])
        self.m.read_stdin = lambda: {"quiet": {"on": False}}
        self.assertFalse(self.m.answer(["notify", "set"])["quiet"]["on"])
        with self.assertRaises(self.m.Refused):
            self.m.answer(["notify", "other"])

    def test_never_looked_counts_as_not_watching_after_a_while(self):
        self.turn_on()
        self.assertFalse(self.m.notify_status(self.conf())["stale"])
        self.now += 700
        self.assertTrue(self.m.notify_status(self.conf())["stale"])


class EngineTests(Base):
    def setUp(self):
        super().setUp()
        self.turn_on(quiet={"on": False})
        self.wrong = {}
        self.unknown = set()
        self.m.notify_look = self.look

    def look(self, conf, cfg, state, kiosk):
        seen = self.m.NotifySeen()
        for key, (kind, grace) in self.wrong.items():
            seen.add(key, kind, "app_down", key, grace=grace)
        seen.unknown |= self.unknown
        return seen

    def tick(self, minutes=1, times=1):
        for _ in range(times):
            self.now += minutes * 60
            self.m.notify_check(self.conf())

    def test_told_once_and_told_again_when_good(self):
        self.wrong = {"apps.app.x": ("apps", 300)}
        self.tick(times=5)
        self.assertEqual(self.sent, [])  # not yet five minutes
        self.tick(times=30)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("apps.app.x kører ikke", self.sent[0][0])
        self.wrong = {}
        self.tick(times=2)
        self.assertEqual(len(self.sent), 1)  # good for two minutes first
        self.tick(times=10)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("OK: apps.app.x kører igen", self.sent[1][0])

    def test_unknown_is_never_good_again(self):
        self.wrong = {"apps.app.x": ("apps", 0)}
        self.tick()
        self.wrong, self.unknown = {}, {"apps"}
        self.tick(times=30)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.m.notify_status(self.conf())["kinds"][4]["state"], "bad")

    def test_still_wrong_is_reminded_rarely(self):
        self.wrong = {"disks.d": ("disks", 0)}
        for _ in range(8 * 24):
            self.tick(minutes=60)  # each look comes long after the one before, the problem stays
        titles = [t for t, _, _ in self.sent]
        self.assertEqual(len(titles), 3, titles)  # at once, after a day, three days later
        self.assertIn("Stadig:", titles[1])

    def test_what_comes_and_goes_waits_longer(self):
        for _ in range(6):
            self.wrong = {"screen.page": ("screen", 0)}
            self.tick(times=2)
            self.wrong = {}
            self.tick(times=4)
        self.assertLessEqual(len(self.sent), 4)

    def test_many_at_once_become_one_summary(self):
        self.wrong = {f"apps.app.a{i}": ("apps", 0) for i in range(5)}
        self.wrong["disks.d"] = ("disks", 0)
        self.tick()
        self.assertEqual(len(self.sent), 1)
        title, text, high = self.sent[0]
        self.assertIn("6 beskeder", title)
        self.assertEqual(len(text.splitlines()), 6)
        self.assertTrue(text.splitlines()[0].startswith("• disks.d"))
        self.assertTrue(high)

    def test_a_very_long_summary_says_how_many_more(self):
        self.wrong = {f"apps.app.{'n' * 80}{i:02}": ("apps", 0) for i in range(30)}
        self.tick()
        self.assertLessEqual(len(self.sent[0][1]), 1000)
        self.assertIn("mere. Se Kiosk Warden.", self.sent[0][1])

    def test_nothing_is_lost_without_internet(self):
        self.fail = "dns"
        self.wrong = {"apps.app.x": ("apps", 0)}
        self.tick(times=3)
        self.wrong = {}
        self.tick(times=60)
        self.assertEqual(self.sent, [])
        status = self.m.notify_status(self.conf())
        self.assertEqual(status["waiting"], 2)
        self.assertEqual(status["error"]["text"], self.m.NOTIFY_SEND["dns"])
        self.fail = None
        self.tick(times=6)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("apps.app.x kører ikke", self.sent[0][1])
        self.assertIn("kører igen", self.sent[0][1])

    def test_a_failing_service_is_not_hammered(self):
        tries = []
        def send(*_):
            tries.append(self.now)
            raise self.m.NotifyUnsent("connect")
        self.m.notify_send = send
        self.wrong = {"disks.d": ("disks", 0)}
        self.tick(times=60)
        self.assertLess(len(tries), 20)

    def test_quiet_hours_hold_back_only_what_can_wait(self):
        self.set(quiet={"on": True, "from": "22:00", "to": "07:00"})
        self.now = time.mktime((2030, 3, 10, 23, 0, 0, 0, 0, -1))
        self.wrong = {"apps.app.x": ("apps", 0), "disks.d": ("disks", 0)}
        self.tick()
        self.assertEqual([t for t, _, _ in self.sent], ["Kiosk Warden: disks.d kører ikke"])
        self.now = time.mktime((2030, 3, 11, 7, 1, 0, 0, 0, -1))
        self.tick()
        self.assertEqual(len(self.sent), 2)
        self.assertIn("apps.app.x", self.sent[1][0])
        self.assertIn("(kl. 23:01)", self.sent[1][1])

    def test_came_and_went_in_the_quiet_hours_says_nothing(self):
        self.set(quiet={"on": True, "from": "22:00", "to": "07:00"})
        self.now = time.mktime((2030, 3, 10, 23, 0, 0, 0, 0, -1))
        self.wrong = {"apps.app.x": ("apps", 0)}
        self.tick()
        self.wrong = {}
        self.tick(times=5)
        self.now = time.mktime((2030, 3, 11, 8, 0, 0, 0, 0, -1))
        self.tick(times=3)
        self.assertEqual(self.sent, [])

    def test_a_kind_turned_off_is_silent_and_forgotten(self):
        self.set(kinds={"apps": False})
        self.wrong = {"apps.app.x": ("apps", 0)}
        self.tick(times=3)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.m.notify_status(self.conf())["kinds"][4]["state"], None)
        self.set(kinds={"apps": True})
        self.tick()
        self.assertEqual(len(self.sent), 1)

    def test_turned_off_and_on_again_sends_nothing_old(self):
        self.fail = "dns"
        self.wrong = {"apps.app.x": ("apps", 0)}
        self.tick()
        self.set(enabled=False)
        self.fail, self.wrong = None, {}
        self.now += 60
        self.set(enabled=True)
        self.tick(times=5)
        self.assertEqual(self.sent, [])

    def test_a_restart_does_not_make_the_waiting_time_pass(self):
        self.wrong = {"apps.app.x": ("apps", 300)}
        self.tick()
        (self.t / "etc/boot_id").write_text("two")
        self.now += 3600
        self.tick()
        self.assertEqual(self.sent, [])

    def test_a_full_system_disk_is_still_told_once(self):
        real = self.m.atomic_write
        def full(path, text, mode=0o600):
            if path.startswith(str(self.t / "state")) and path.endswith("state.json"):
                raise OSError(28, "No space left")
            real(path, text, mode)
        self.m.atomic_write = full
        self.wrong = {"full./": ("full", 0)}
        self.tick(times=20)
        self.assertEqual(len(self.sent), 1)
        self.assertTrue((self.t / "run/kiosk-warden-notify-state.json").exists())


class LookTests(Base):
    """What the helper sees."""

    def see(self, part, *args):
        seen = self.m.NotifySeen()
        getattr(self.m, "notify_see_" + part)(*[seen if a is SEEN else a for a in args])
        return seen

    def fake_reserve(self, main="up", items=(), **extra):
        status = {"main": {"state": main, "since": None, "dead_since": None}, "witness": None, "items": list(items),
                  "run": None, "danger": False, "active": None, **extra}
        self.m.reserve_status = lambda conf, items=None: status
        return self.see("standby", self.conf(), SEEN)

    def item(self, running=False, problems=(), **extra):
        return {"id": "ha", "name": "Home Assistant", "running": running, "problems": list(problems), "copy": None, **extra}

    def test_main_server(self):
        self.assertIn("main.down", self.fake_reserve("down").found)
        up = self.fake_reserve("up")
        self.assertEqual(up.found, {})
        self.assertTrue(up.known("main.down"))
        unknown = self.fake_reserve("unknown")
        self.assertFalse(unknown.known("main.down"))
        self.assertIn("main.unknown", unknown.found)
        unset = self.fake_reserve("unset")
        self.assertFalse(unset.known("main.down"))
        self.assertIn("main", unset.none)

    def test_standby_not_ready_and_copy_too_old(self):
        old = self.item(problems=[{"level": "warn", "code": "copy_old", "text": ""}, {"level": "note", "code": "not_tested", "text": ""}],
                        copy={"ok_at": self.now - 50 * 3600})
        found = self.fake_reserve(items=[old]).found["ready.item.ha"]
        self.assertEqual(found["title"][0], "Reserven er ikke klar: Home Assistant")
        self.assertEqual(found["text"], ["Kopien er for gammel (50 timer).", "The copy is too old (50 hours)."])
        self.assertEqual(self.fake_reserve(items=[self.item()]).found, {})

    def test_standby_running_taken_over_and_failed(self):
        seen = self.fake_reserve("down", [self.item(True)])
        self.assertIn("standby.runs", seen.found)
        self.assertFalse(seen.known("ready.item.ha"))
        self.assertIn("standby.danger", self.fake_reserve("up", [self.item(True)], danger=True).found)
        self.assertIn("standby.stalled", self.fake_reserve("down", [self.item()], active={"at": 1}).found)
        row = {"what": "takeover", "state": "failed", "started": self.now - 60, "error": "nej"}
        self.assertIn(f"standby.failed.{int(self.now - 60)}", self.fake_reserve(run=row).found)
        self.assertFalse(self.fake_reserve(items=[self.item(None)]).known("standby.runs"))

    def test_during_a_takeover_only_the_main_server_and_the_reserve_are_read(self):
        self.m.reserve_record = lambda: {"run": {"state": "running"}}
        self.m.run_active = lambda record: True
        self.m.reserve_status = lambda conf, items=None: {"main": {"state": "down", "since": None, "dead_since": None},
                                                          "witness": None, "items": [], "run": None, "danger": False, "active": None}
        for name in ("apps", "disks", "full", "drives", "screen", "jobs"):
            setattr(self.m, "notify_see_" + name, mock.Mock(side_effect=AssertionError(name)))
        cfg = self.m.notify_config()
        seen = self.m.notify_look(self.conf(), cfg, self.m.notify_load(cfg), None)
        self.assertIn("main.down", seen.found)
        self.assertFalse(seen.known("disks"))

    def test_looking_never_changes_anything(self):
        (self.t / "sys/sda").mkdir()
        (self.t / "sys/sda/size").write_text("100")
        (self.t / "mounts").write_text("/dev/sda1 / ext4 rw 0 0\n")
        self.turn_on()
        self.calls.clear()
        self.m.notify_check(self.conf(standby_services=[{"unit": "a.service", "name": "A"}], services=[{"unit": "b.service"}]))
        for args in self.calls:
            line = " ".join(args)
            self.assertFalse(any(word in line.split() for word in ("start", "stop", "restart", "enable", "disable", "rm", "up",
                                                                    "kill", "mount", "umount", "reboot")), line)

    def test_apps_that_should_run(self):
        specs = [{"id": "crashed", "name": "Crashed"}, {"id": "stopped", "name": "Stopped"}, {"id": "fine", "name": "Fine"},
                 {"id": "manual", "name": "M", "mode": "manual"}, {"id": "gone", "name": "Gone"}]
        self.m.all_specs = lambda: specs
        def box(name, running, code, state="exited"):
            return {"name": name, "app": name, "running": running, "exit_code": code, "state": "running" if running else state,
                    "health": None}
        self.m.containers = lambda: [box("crashed", False, 1), box("stopped", False, 137), box("fine", True, 0), box("manual", False, 1)]
        self.m.stack_all = lambda: [{"id": "stk", "name": "Stack", "services": ["a"]}, {"id": "off", "name": "Off", "services": ["a"]}]
        self.m.stack_file = lambda sid, ext=".json": str(self.t / "etc" / (sid + ext))
        (self.t / "etc/off.off").write_text("")
        self.m.stack_containers = lambda sid=None: []
        self.answers["systemctl show bad.service"] = (0, "ActiveState=failed\n")
        seen = self.see("apps", self.conf(services=[{"unit": "bad.service", "name": "Bad"}]), SEEN)
        self.assertEqual(sorted(seen.found), ["apps.app.crashed", "apps.app.gone", "apps.app.stk", "apps.unit.bad.service"])

    def test_docker_that_does_not_answer_is_not_fine(self):
        self.m.all_specs = lambda: [{"id": "a", "name": "A"}]
        self.m.containers = mock.Mock(side_effect=self.m.Refused("x"))
        seen = self.see("apps", self.conf(), SEEN)
        self.assertIn("apps.docker", seen.found)
        self.assertFalse(seen.known("apps.app.a"))

    def test_disk_health(self):
        for name in ("sda", "sdb"):
            (self.t / "sys" / name).mkdir()
            (self.t / "sys" / name / "size").write_text("100")
        health = {"sda": {"state": "fail", "notes": ["Disken melder selv fejl. Tag en kopi af dine filer nu."]},
                  "sdb": {"state": "unknown", "notes": []}}
        self.m.disk_health = lambda kname: health[kname]
        state = {"smart": {}, "smart_at": 0, "problems": {}}
        seen = self.see("disks", SEEN, state)
        self.assertEqual(list(seen.found), ["disks.sda"])
        self.assertFalse(seen.known("disks.sdb"))
        health["sda"] = {"state": "sleeping", "notes": []}
        self.now += 4000
        self.assertIn("disks.sda", self.see("disks", SEEN, state).found)  # asleep: what it said last stands
        health["sda"] = {"state": "ok", "notes": []}
        self.now += 4000
        self.assertEqual(self.see("disks", SEEN, state).found, {})

    def test_nearly_full(self):
        (self.t / "mounts").write_text("/dev/sda1 / ext4 rw 0 0\n/dev/sda1 /again ext4 rw 0 0\ntmpfs /run tmpfs rw 0 0\n"
                                       "/dev/loop0 /snap/x squashfs ro 0 0\n/dev/sdb1 /mnt/a\\040b ext4 rw 0 0\n")
        self.assertEqual([p for p, _ in self.m.notify_mounts()], ["/", "/mnt/a b"])
        use = {"/": (97, 3), "/mnt/a b": (10, 90)}
        usage = lambda p: types.SimpleNamespace(used=use[p][0] * 10 ** 9, free=use[p][1] * 10 ** 9, total=10 ** 11)
        with mock.patch.object(self.m.shutil, "disk_usage", usage):
            seen = self.see("full", self.conf(), SEEN, {"problems": {}})
        self.assertEqual(list(seen.found), ["full./"])
        self.assertEqual(seen.found["full./"]["title"][0], "Næsten fuld: Systemdisken")

    def test_a_drive_in_use_that_disappeared(self):
        self.m.disk_units = lambda: ({"data": "abcd-1234", "spare": "ffff-0000"}, [])
        conf = self.conf()
        conf["raw"] = {"places": [{"id": "data", "name": "Data", "path": str(self.t / "drives/data")}]}
        seen = self.see("drives", conf, SEEN)
        self.assertEqual(list(seen.found), ["drive.data"])  # the other drive is not in use

    def test_screen_page(self):
        class Page(http.server.BaseHTTPRequestHandler):
            code = 200

            def do_GET(self):
                self.send_response(Page.code)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/lovelace?x=1"
        self.assertEqual(self.see("screen", SEEN, {"KIOSK_URL": url}).found, {})
        Page.code = 401
        self.assertTrue(self.m.notify_page_answers(url))
        Page.code = 502
        self.assertIn("screen.page", self.see("screen", SEEN, {"KIOSK_URL": url}).found)
        server.shutdown()
        server.server_close()
        self.assertFalse(self.m.notify_page_answers(url))
        for bad in ("file:///etc/passwd", "about:blank", "", "http://exa mple/", "http://h/\r\nX: y"):
            self.assertIsNone(self.m.notify_page_answers(bad), bad)
        self.assertFalse(self.see("screen", SEEN, None).known("screen"))

    def test_the_kiosk_conf_is_read_without_following_links(self):
        home = self.t / "home"
        me = types.SimpleNamespace(pw_dir=str(home), pw_uid=os.getuid())
        self.m.pwd = types.SimpleNamespace(getpwnam=lambda name: me)
        conf = home / "kiosk/kiosk.conf"
        conf.write_text('KIOSK_NAME="Kitchen"\nKIOSK_URL="http://192.168.1.5:8123"\nMQTT_PASS="secret"\nUI_LANGUAGE=en\n')
        self.assertEqual(self.m.notify_kiosk_conf("kiosk"),
                         {"KIOSK_NAME": "Kitchen", "KIOSK_URL": "http://192.168.1.5:8123", "UI_LANGUAGE": "en"})
        conf.rename(home / "elsewhere")
        conf.symlink_to(home / "elsewhere")
        self.assertIsNone(self.m.notify_kiosk_conf("kiosk"))
        conf.unlink()
        os.mkfifo(conf)
        self.assertIsNone(self.m.notify_kiosk_conf("kiosk"))
        conf.unlink()
        conf.write_text("KIOSK_URL=x\n")
        me.pw_uid += 1
        self.assertIsNone(self.m.notify_kiosk_conf("kiosk"))
        self.assertIsNone(self.m.notify_kiosk_conf(""))

    def test_failed_jobs_once_and_only_new_ones(self):
        os.makedirs(self.t / "state/jobs", mode=0o700)
        os.chmod(self.t / "state", 0o700)
        def job(jid, t, state="failed"):
            (self.t / "state/jobs" / (jid + ".json")).write_text(json.dumps(
                {"id": jid, "app": "a", "what": "backup", "state": state, "t": t, "error": "Der er ikke plads"}))
        job("20300101-000000-aaaaaa", self.now - 7200)
        job("20300101-000000-bbbbbb", self.now)
        job("20300101-000000-cccccc", self.now, "ok")
        self.answers["systemctl list-units"] = (0, "● nightly.service loaded failed failed Nightly\n"
                                                   "kiosk-warden-job-x.service loaded failed failed y\n")
        state = {"seen_jobs": [], "epoch": (self.now - 3600) * 1000}
        seen = self.see("jobs", self.conf(), SEEN, state)
        self.assertEqual(len(seen.events), 1)
        self.assertEqual(list(seen.found), ["jobs.unit.nightly.service"])
        self.assertEqual(self.see("jobs", self.conf(), SEEN, state).events, [])


class SendTests(Base):
    def setUp(self):
        super().setUp()
        self.m.notify_send = self.real_send
        self.posts, self.reply = [], (200, b'{"status":1}')
        def post(*args):
            self.posts.append(args)
            return self.reply
        self.m.notify_post = post

    def pushover(self):
        return {"service": "pushover", "pushover": {"user": USER_KEY, "token": APP_KEY}}

    def why(self, cfg):
        with self.assertRaises(self.m.NotifyUnsent) as caught:
            self.m.notify_send(cfg, "t", "x")
        return caught.exception.code

    def test_pushover_goes_to_its_fixed_host(self):
        self.m.notify_send(self.pushover(), "Title æ", "Text", True)
        host, port, path, body, _ = self.posts[0]
        self.assertEqual((host, port, path), ("api.pushover.net", 443, "/1/messages.json"))
        self.assertIn(b"priority=1", body)

    def test_pushover_answers_in_plain_words(self):
        for reply, code in (((400, b'{"status":0,"errors":["application token is invalid"]}'), "pushover_token"),
                            ((400, b'{"status":0,"errors":["user identifier is not a valid user"]}'), "pushover_user"),
                            ((429, b""), "pushover_limit"), ((400, b"nonsense"), "pushover_refused"),
                            ((500, b"[]"), "status"), ((200, b'{"status":0}'), "status")):
            self.reply = reply
            self.assertEqual(self.why(self.pushover()), code, reply)

    def test_ntfy(self):
        cfg = {"service": "ntfy", "ntfy": {"host": "ntfy.sh", "port": 443, "topic": TOPIC, "token": NTFY_TOKEN}}
        self.m.notify_send(cfg, "Prøve æ", "Tekst")
        host, _, path, body, headers = self.posts[0]
        self.assertEqual((host, path), ("ntfy.sh", "/"))
        self.assertEqual(json.loads(body)["title"], "Prøve æ")
        self.assertEqual(headers["Authorization"], "Bearer " + NTFY_TOKEN)
        for status, code in ((403, "ntfy_auth"), (429, "ntfy_limit"), (302, "status")):
            self.reply = (status, b"")
            self.assertEqual(self.why(cfg), code)

    def resolve(self, addresses):
        found = [(2, 1, 6, "", (a, 443)) for a in addresses]
        return mock.patch.object(self.m.socket, "getaddrinfo", lambda *a, **k: found)

    def test_never_to_this_machine(self):
        for address in ("127.0.0.1", "::1", "169.254.1.1", "0.0.0.0", "::ffff:127.0.0.1"):
            with self.resolve([address]), self.assertRaises(self.m.NotifyUnsent) as caught:
                self.m.notify_addresses("evil.example.org")
            self.assertEqual(caught.exception.code, "address", address)
        with self.resolve(["192.168.1.20"]):
            self.assertEqual(self.m.notify_addresses("ntfy.example.org"), ["192.168.1.20"])

    def test_dns_fallback_only_for_public_names(self):
        asked = []
        self.m.notify_doh = lambda host: asked.append(host) or ["93.184.216.34"]
        with mock.patch.object(self.m.socket, "getaddrinfo", side_effect=socket.gaierror(-3, "x")):
            self.assertEqual(self.m.notify_addresses("api.pushover.net"), ["93.184.216.34"])
            for name in ("ntfy", "ntfy.local", "ntfy.home", "ntfy.home.arpa"):
                with self.assertRaises(self.m.NotifyUnsent):
                    self.m.notify_addresses(name)
        self.assertEqual(asked, ["api.pushover.net"])

    def test_the_certificate_is_checked(self):
        context = self.m.NotifyConnection("api.pushover.net", 443, "192.0.2.1").notify_context
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, self.m.ssl.CERT_REQUIRED)

    def test_the_test_message_says_what_happened(self):
        os.makedirs(self.t / "state/notify", mode=0o700)
        os.chmod(self.t / "state", 0o700)
        path = self.t / "state/notify/config.json"
        path.write_text(json.dumps(self.pushover()))
        os.chmod(path, 0o600)
        sent = self.m.notify_test()
        self.assertEqual((sent["sent"], sent["text"]), (True, self.m.NOTIFY_SENT["pushover"]))
        with self.assertRaises(self.m.Refused):  # not twice in a row
            self.m.notify_test()
        self.now += 60
        self.reply = (400, b'{"status":0,"errors":["application token is invalid"]}')
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            failed = self.m.notify_test()
        self.assertEqual((failed["sent"], failed["text"]), (False, self.m.NOTIFY_SEND["pushover_token"]))
        self.assertNotIn(APP_KEY, errors.getvalue() + json.dumps(failed))


class WebTests(unittest.TestCase):
    def test_only_known_settings_reach_the_helper(self):
        calls = []
        with mock.patch.object(machine, "helper", lambda args, data=None, timeout=0: calls.append((args, data)) or {"ok": True}):
            for spec in (None, {}, {"x": 1}, {"enabled": 1}, {"pushover": {"user": ["a"]}}, {"ntfy": {"address": "a" * 400}}):
                self.assertEqual(api_notify.save({"spec": spec})[1], 400, spec)
            self.assertEqual(calls, [])
            self.assertEqual(api_areas.action("notify", "set", {"spec": {"enabled": True}})[1], 200)
            api_areas.action("notify", "test", {})
            api_areas.get("/api/notify/status", {})
        self.assertEqual([c[0] for c in calls], [["notify", "set"], ["notify", "test"], ["notify", "status"]])
        self.assertEqual(calls[0][1], {"enabled": True})

    def test_every_refusal_and_reason_has_english(self):
        m = root_build.load()
        texts = [getattr(m, n) for n in dir(m) if n.startswith("NOTIFY_E_")] + list(m.NOTIFY_SEND.values()) + list(m.NOTIFY_SENT.values())
        self.assertEqual([t for t in texts if t not in api_notify.EN], [])
        for words in m.NOTIFY_WORDS.values():
            self.assertEqual(len(words), 6)

    def test_the_part_is_on_the_settings_page(self):
        import page_settings
        import ui_shell
        import settings_notify
        ctx = ui_shell.Context(types.SimpleNamespace(SSO=None, BIND_PORT=8080, esc=str), {}, "/settings")
        html = page_settings.render(ctx)
        self.assertIn('data-panel="besked"', html)
        self.assertIn("/settings#besked", html)
        self.assertIn(settings_notify.JS, page_settings.JS)
        english = ui_shell.english()
        clashes = {k for k, v in settings_notify.EN.items() if english.get(k) != v}
        self.assertEqual(clashes, set())


SEEN = object()

if __name__ == "__main__":
    unittest.main()
