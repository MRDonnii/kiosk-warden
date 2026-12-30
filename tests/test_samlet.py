"""Warden 3.1 as one: the care of apps, the list of events, the page Servere and the refused sign-ins reach the phone, the
home screen and the sentence about the house, and none of it can be used against the machine. No network, no real machine."""
import http.server
import ipaddress
import json
import os
import pathlib
import pwd
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_care  # noqa: E402
import api_home  # noqa: E402
import api_servers  # noqa: E402
import events  # noqa: E402
import machine  # noqa: E402
import servers  # noqa: E402
import settings_notify  # noqa: E402
import ui_shell  # noqa: E402
import test_notify  # noqa: E402


class PhoneCase(test_notify.Base):
    """The real look, with everything but the parts under test turned off."""

    def setUp(self):
        super().setUp()
        self.m.CARE_UNITS = str(self.t / "units")
        self.kiosk = self.t / "home/kiosk"
        who = pwd.struct_passwd(("kioskuser", "x", os.getuid(), os.getgid(), "", str(self.t / "home"), "/bin/sh"))
        patch = mock.patch.object(self.m.pwd, "getpwnam", lambda name: who)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ["SUDO_USER"] = "kioskuser"
        self.addCleanup(os.environ.pop, "SUDO_USER", None)
        only = {"servers", "care", "power", "login", "jobs"}
        self.turn_on(quiet={"on": False}, kinds={k: k in only for k in self.m.NOTIFY_KINDS})
        self.answers["systemctl list-units"] = (0, "")

    def tick(self, minutes=1, times=1):
        for _ in range(times):
            self.now += minutes * 60
            self.m.notify_check(self.conf())

    def kind(self, name):
        return next(k for k in self.m.notify_status(self.conf())["kinds"] if k["id"] == name)

    def titles(self):
        return [title.split(": ", 1)[1] for title, _, _ in self.sent]


class CareToPhone(PhoneCase):
    def care(self, *results, last_night=None, apps=None):
        self.m.care_save({**self.m.care_settings(), "apps": apps or {"demo": {"backup": True, "update": "auto"}}})
        today = self.m.care_due(3)[1]
        self.m.care_change(lambda d: d.update(last_night=last_night or today))
        self.m.atomic_write(self.m.care_path("results.json"), json.dumps({"results": list(results)}))

    def row(self, kind, ok, text="x", ago=0):
        return {"kind": kind, "app": "demo", "ok": ok, "text": text, "at": int(self.now) - ago}

    def test_nothing_cared_for_is_said_and_is_not_fine(self):
        self.tick()
        self.assertEqual(self.kind("care")["state"], "none")

    def test_a_backup_that_failed_is_told_once_and_again_when_it_works(self):
        self.care(self.row("backup", True, ago=90000), self.row("backup", False, "Ingen backup: Disken er fuld"))
        self.tick(times=3)
        self.assertEqual(self.titles(), ["Der kom ingen ny backup af demo"])
        self.assertIn("Disken er fuld", self.sent[0][1])
        self.assertEqual(self.kind("care")["state"], "bad")
        self.care(self.row("backup", True))
        self.tick(times=5)
        self.assertEqual(self.titles()[1:], ["OK: Backuppen af demo lykkes igen"])

    def test_an_app_no_longer_cared_for_is_not_called_good(self):
        self.care(self.row("backup", False))
        self.tick(times=2)
        self.care(self.row("backup", False), apps={"other": {"backup": True, "update": "off"}})
        self.tick(times=6)
        self.assertEqual(len(self.sent), 1)

    def test_updates_and_new_versions_are_told_once(self):
        self.now += 60
        self.care(self.row("update", True), self.row("new-version", True))
        self.tick(times=4)
        text = " ".join(t + b for t, b, _ in self.sent)
        self.assertEqual((len(self.sent), text.count("er opdateret"), text.count("Ny udgave klar")), (1, 1, 0))
        self.care(self.row("new-version", True))
        self.tick(times=4)
        self.assertEqual(self.titles()[1:], ["Ny udgave klar: demo"])

    def test_an_update_that_failed_is_not_repeated_every_night(self):
        for _ in range(3):
            self.care(self.row("update", False, "Den nye udgave virkede ikke sidst og prøves ikke igen."))
            self.tick(minutes=60, times=24)
        self.assertEqual(self.titles(), ["demo blev ikke opdateret"])

    def test_nights_that_stop_coming_are_noticed(self):
        self.care(self.row("backup", True), last_night="2020-01-01")
        self.tick(minutes=5, times=16)
        self.assertEqual(self.titles(), ["Den automatiske pleje har ikke kørt i over to døgn"])


class ServersToPhone(PhoneCase):
    def saw(self, *machines, at=None, watching=True):
        (self.kiosk / "servers-status.json").write_text(json.dumps(
            {"watching": watching, "at": int(self.now + 60 if at is None else at), "machines": list(machines)}))

    def nas(self, state):
        return {"id": "m0000000a", "name": "NAS", "state": state, "since": int(self.now)}

    def test_a_machine_that_stops_answering_and_comes_back(self):
        for _ in range(3):
            self.saw(self.nas("down"))
            self.tick()
        self.assertEqual(self.titles(), ["NAS svarer ikke"])
        self.assertFalse(self.sent[0][2], "it can wait until the morning")
        for _ in range(4):
            self.saw(self.nas("up"))
            self.tick()
        self.assertEqual(self.titles()[1:], ["OK: NAS svarer igen"])

    def test_an_old_file_or_no_watching_is_never_good_news(self):
        for _ in range(3):
            self.saw(self.nas("down"))
            self.tick()
        self.tick(times=60)  # the web part stands still
        self.assertEqual((len(self.sent), self.kind("servers")["state"]), (1, "bad"))
        self.saw(watching=False)
        self.tick(times=5)
        self.assertEqual((len(self.sent), self.kind("servers")["state"]), (1, "none"))

    def test_what_the_web_user_writes_there_is_only_ever_text(self):
        secret = self.t / "secret"
        secret.write_text(json.dumps({"watching": True, "at": int(self.now), "machines": [self.nas("down")]}))
        path = self.kiosk / "servers-status.json"
        for bad in ("[]", "{", "[" * 90000, json.dumps({"watching": True, "at": "x", "machines": 3}),
                    json.dumps({"watching": True, "at": int(self.now) + 60, "machines": [
                        {"id": "../x", "name": "a", "state": "down"}, None, {"id": ["m"], "state": "down"},
                        {"id": "m0000000a", "name": "a\n\x1b[31m" + "b" * 500, "state": "down", "since": "nan"}]})):
            path.write_text(bad)
            self.tick()
        for title, text, _ in self.sent:
            self.assertTrue(title.isprintable() and len(title) < 200, title)
        self.sent.clear()
        path.unlink()
        path.symlink_to(secret)
        self.assertIsNone(self.m.notify_user_file("kioskuser", "servers-status.json"))
        path.unlink()
        os.mkfifo(path)
        self.assertIsNone(self.m.notify_user_file("kioskuser", "servers-status.json"), "a pipe must not hang the check")


class EventsToPhone(PhoneCase):
    def boot(self, ident, ending):
        (self.t / "etc/boot_id").write_text(ident)
        return mock.patch.object(self.m, "events_boots", lambda newest=12: [{"boot": ident, "start": 1, "ended": 1, "ending": ending}])

    def test_a_power_cut_is_told_once_and_a_restart_is_not(self):
        with self.boot("a" * 32, "unplanned"):
            self.tick(times=2)  # the first look only learns which start this is
        self.assertEqual(self.sent, [])
        with self.boot("b" * 32, "reboot"):
            self.tick(times=2)
        self.assertEqual(self.sent, [])
        with self.boot("c" * 32, "unplanned"):
            self.tick(times=3)
        self.assertEqual(self.titles(), ["Maskinen har været uden strøm"])

    def test_a_power_cut_while_the_kind_was_off_is_not_dug_up_later(self):
        with self.boot("a" * 32, "reboot"):
            self.tick()
        self.set(kinds={"power": False})
        with self.boot("b" * 32, "unplanned"):
            self.tick(times=2)
            self.set(kinds={"power": True})
            self.tick(times=2)
        self.assertEqual(self.sent, [])

    def test_a_long_attack_on_the_sign_in_is_one_message(self):
        for n in range(200):
            at = int(self.now) + 60
            (self.kiosk / "timeline.jsonl").write_text(json.dumps(
                {"id": f"login:{n}", "t": at, "area": "login", "level": "warn", "code": "login_blocked", "a": ["192.168.1.66" if n % 2 else "=outside"]}) + "\nbroken\n")
            self.tick()
        self.assertEqual(self.titles(), ["Mange forkerte forsøg på at logge ind"])

    def test_a_made_up_address_is_left_out(self):
        (self.kiosk / "timeline.jsonl").write_text(json.dumps({"t": int(self.now) + 30, "code": "login_blocked", "a": ["<b>x</b>"]}))
        self.tick(times=2)
        self.assertEqual(self.sent, [])

    def test_a_job_is_named_in_plain_words(self):
        jobs = self.m.state_dir("jobs")
        for n, (app, what) in enumerate((("disk-kw:care", "care-night"), ("demo", "stack-backup"), ("vm-ubuntu", "vm-create"))):
            jid = f"20300310-12000{n}-abcdef"
            pathlib.Path(jobs, jid + ".json").write_text(json.dumps({"id": jid, "app": app, "what": what, "state": "failed",
                                                                     "t": self.now + 5, "error": "Disken er fuld"}))
        self.tick(times=2)
        text = " ".join(body for _, body, _ in self.sent)
        for wanted in ("Den automatiske pleje: Disken", "Backuppen af demo: Disken", "Opgaven med maskinen ubuntu: Disken"):
            self.assertIn(wanted, text)
        self.assertNotIn("disk-kw", text)

    def test_one_slow_part_does_not_stop_the_rest(self):
        self.m.NOTIFY_LOOK_SECONDS = 0
        state = self.m.notify_load(self.m.notify_config())
        seen = self.m.notify_look(self.conf(), self.m.notify_config(), state, None)
        self.assertFalse(seen.known("care.x"))
        self.assertNotIn("main", seen.unknown, "the main server and the standby are always looked at")


class Words(unittest.TestCase):
    def test_the_page_has_words_for_every_kind_the_helper_knows(self):
        source = (ROOT / "rootsrc/70_notify.py").read_text()
        names = __import__("re").search(r"NOTIFY_KINDS = (\{.*?\})", source, 16)[1]
        for kind in eval(names, {}):  # noqa: S307 - our own source
            self.assertRegex(settings_notify.JS, rf"(?m)^  {kind}:\['")

    def test_the_dock_is_not_crowded_and_nothing_is_there_twice(self):
        self.assertLessEqual(len(ui_shell.DOCK), 8)
        paths = [p["path"] for p in ui_shell.PAGES]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertIn("/servers", paths)
        self.assertEqual(api_areas.BROKEN, {})


class Reasons(unittest.TestCase):
    def test_a_reason_with_a_name_and_numbers_is_english_in_the_list_of_events(self):
        reason = "Der er for lidt plads på Data: 3.1 GB ledig. Der skal være mindst 5 GB."
        with mock.patch.object(events, "TRANSLATE", api_areas.EN):
            self.assertEqual(events.word(reason, 1), "There is too little room on Data: 3.1 GB free. There must be at least 5 GB.")
            self.assertEqual(events.word("Vaultwarden", 1), "Vaultwarden")
            self.assertEqual(events.word(reason, 0), reason)


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for owner, name in ((events, "KIOSK_DIR"), (servers, "DIR")):
            patch = mock.patch.object(owner, name, self.dir)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(machine, "CONFIG", os.path.join(self.dir, "machine.json"))
        patch.start()
        self.addCleanup(patch.stop)
        events._cache.update(at=0, dir=None)


class WebSide(Folder):
    def nas(self):
        store = servers.store()
        mid = store._change(lambda conf: conf["machines"].append(
            {"id": "m0000000a", **servers.good_machine({"name": "NAS", "host": "192.168.1.20", "checks": [{"kind": "ping"}]})}))
        return store, store.machines()[0]

    def record(self, store, row, state):
        for _ in range(2):
            store.record(servers.check_key(row["id"], row["checks"][0]), servers.result(state))

    def test_the_status_for_the_phone_is_only_there_while_watching(self):
        store, row = self.nas()
        self.record(store, row, "down")
        self.assertEqual(store.status()["machines"], [])
        store._change(lambda conf: conf.update(watch=True))
        store.tell()
        with open(os.path.join(self.dir, "servers-status.json")) as fh:
            told = json.load(fh)
        self.assertEqual([(m["name"], m["state"]) for m in told["machines"]], [("NAS", "down")])
        self.assertEqual(os.stat(os.path.join(self.dir, "servers-status.json")).st_mode & 0o777, 0o600)
        with mock.patch.object(servers.threading.Thread, "start"):
            store.watch(False)
        with open(os.path.join(self.dir, "servers-status.json")) as fh:
            self.assertFalse(json.load(fh)["watching"])

    def test_a_machine_that_goes_and_comes_is_on_the_list_of_events(self):
        store, row = self.nas()
        store._change(lambda conf: conf.update(watch=True))
        self.record(store, row, "up")
        with mock.patch.object(machine, "helper", lambda *a, **k: {"ok": True, "missing": []}):
            events.collect(force=True)
            self.assertEqual(events.stored(), [], "answering since we began to look is no news")
            clock = store.clock
            store.clock = lambda: clock() + 60
            self.record(store, row, "down")
            events.collect(force=True)
            events.collect(force=True)
            store.clock = lambda: clock() + 120
            self.record(store, row, "up")
            events.collect(force=True)
        self.assertEqual([events.text_of(r) for r in events.stored()], ["NAS holdt op med at svare", "NAS svarer igen"])

    def test_not_knowing_whether_the_standby_runs_is_not_an_answer(self):
        for said, why in ((None, "standby_unknown"), (True, "standby")):
            store = servers.Store(self.dir, standby=lambda: said)
            seen = store.look({"auto": "main"}, {"kind": "ping", "host": "192.168.1.10"})
            self.assertEqual((seen["state"], seen["why"]), ("unknown", why))

    def test_care_on_the_list_of_events(self):
        rows = events.from_care({"care": [
            {"kind": "backup", "app": "demo", "name": "Demo", "ok": False, "text": "Disken er fuld", "at": 1_900_000_000},
            {"kind": "update", "app": "demo", "name": "Demo", "ok": True, "text": "", "at": 1_900_000_001},
            {"kind": "backup", "app": "demo", "ok": True, "at": 1_900_000_002}, {"kind": "x", "at": "y"}, None]})
        self.assertEqual([events.text_of(r) for r in rows], ["Den automatiske backup af Demo lykkedes ikke: Disken er fuld",
                                                             "Demo blev opdateret om natten, efter en backup"])
        self.assertTrue(all(events.valid(r) for r in rows))
        night = events.from_jobs({"jobs": [{"id": "1", "app": "disk-kw:care", "what": "care-night", "state": "failed", "t": 1_900_000_000}]})
        self.assertNotIn("kw:", events.text_of(night[0]))

    def test_the_card_does_not_ask_the_machine_again_and_again(self):
        asked = []
        with mock.patch.object(machine, "helper", lambda *a, **k: asked.append(a) or {"ok": True, "missing": []}):
            for _ in range(5):
                self.assertTrue(events.latest()["ok"])
        self.assertEqual(len(asked), 1)
        events._cache.update(at=0)
        with mock.patch.object(machine, "helper", lambda *a, **k: {"ok": False}):
            self.assertTrue(events.latest()["missing"], "what cannot be read is said")

    def test_the_home_screen_hears_from_both_and_a_broken_one_is_unknown(self):
        store, row = self.nas()
        store._change(lambda conf: conf.update(watch=True))
        self.record(store, row, "down")
        with mock.patch.object(api_care, "_brief", {"at": time.monotonic(), "data": {"enabled": True, "wrong": ["Demo"]}, "asking": False}):
            said = api_areas.attention()
        self.assertEqual((said["servers"]["own_down"], said["care"]["wrong"]), (["NAS"], ["Demo"]))
        with mock.patch.object(api_servers, "get_brief", side_effect=RuntimeError), mock.patch("traceback.print_exc"):
            self.assertIsNone(api_areas.attention()["servers"])


class Attack(unittest.TestCase):
    def test_a_server_that_sends_a_letter_at_a_time_does_not_hold_the_picture_for_ever(self):
        done = threading.Event()

        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                try:
                    self.wfile.write(b"HTTP/1.0 200 OK\r\nX: ")
                    while not done.wait(0.1):
                        self.wfile.write(b"a")
                except OSError:
                    pass

            def log_message(self, *_):
                pass

        web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        self.addCleanup(done.set)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        began = time.monotonic()
        with mock.patch.object(api_home, "_addresses", lambda host, port: [ipaddress.ip_address("127.0.0.1")]), \
                mock.patch.object(api_home, "FETCH_SECONDS", 1), self.assertRaises(api_home.Bad):
            api_home.fetch_picture(f"http://device.example:{web.server_port}/x.png")
        self.assertLess(time.monotonic() - began, 4)

    def test_the_error_lines_leave_the_helper_without_passwords(self):
        import root_build
        m = root_build.load()
        said = ['login failed password="hemmelig kode', "token=abc123def456 x", "Authorization: Bearer abcdefgh12345", "at https://user:pw@nas.local/x",
                "{'api_key': 'xyz987'}", "disk full"]
        m.run = lambda *a, **k: (0, "\n".join(json.dumps({"__REALTIME_TIMESTAMP": "1900000000000000", "SYSLOG_IDENTIFIER": "x", "MESSAGE": s}) for s in said))
        text = "\n".join(m.events_errors()["lines"])
        for secret in ("hemmelig", "abc123def456", "abcdefgh12345", "user:pw", "xyz987"):
            self.assertNotIn(secret, text)
        self.assertIn("disk full", text)


del test_notify, PhoneCase
if __name__ == "__main__":
    unittest.main()
