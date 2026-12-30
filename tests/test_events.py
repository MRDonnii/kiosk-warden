"""What happened: the helper's reading (with a pretend journal), the web side's list, and the help report. No machine is touched."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_events  # noqa: E402
import events  # noqa: E402
import page_events  # noqa: E402
import page_overview  # noqa: E402
import root_build  # noqa: E402

NOW = 1_800_000_000


def line(t, message, who="systemd", pid="1", **extra):
    return json.dumps({"__REALTIME_TIMESTAMP": str(t * 1_000_000), "MESSAGE": message, "SYSLOG_IDENTIFIER": who,
                       "_PID": pid, **extra})


class Helper(unittest.TestCase):
    def setUp(self):
        self.h = root_build.load(only=["70_events.py"])
        self.ran = []
        self.journal = {}
        self.h.run = self.pretend

    def pretend(self, args, timeout=20, merge=True, log=None):
        self.ran.append(args)
        if args[:2] == ["journalctl", "--list-boots"]:
            return 0, json.dumps([{"index": i - 2, "boot_id": c * 32, "first_entry": (NOW + i * 1000) * 1_000_000,
                                   "last_entry": (NOW + i * 1000 + 500) * 1_000_000} for i, c in enumerate("abc")])
        if "-b" in args:
            return 0, self.journal.get(args[args.index("-b") + 1][0], "")
        return 0, self.journal.get("other", "")

    def test_planned_and_unplanned_endings(self):
        self.journal["a"] = "not json\n" + line(NOW, "Reached target reboot.target - System Reboot.")
        self.journal["b"] = line(NOW + 1400, "Started something.")
        boots = self.h.events_boots()
        self.assertEqual([(b["ending"], b["ended"]) for b in boots], [("unknown", None), ("reboot", NOW + 500), ("unplanned", NOW + 1500)])

    def test_endings(self):
        rows = lambda *a, **k: [json.loads(line(NOW, *a, **k))]
        self.assertEqual(self.h.events_ending(rows("System is powering down.", who="systemd-logind", pid="700")), "off")
        self.assertEqual(self.h.events_ending(rows("Journal stopped", who="systemd-journald", pid="300")), "clean")
        # a user's own manager shutting down, or a program saying it, is not the machine shutting down
        self.assertEqual(self.h.events_ending(rows("Reached target shutdown.target", pid="1234")), "unplanned")
        self.assertEqual(self.h.events_ending(rows("System is rebooting.", who="someapp")), "unplanned")
        self.assertEqual(self.h.events_ending(None), "unknown")
        self.assertEqual(self.h.events_ending([]), "unknown")

    def test_units_and_drives(self):
        self.journal["other"] = "\n".join([
            line(NOW, "x", UNIT="smbd.service", MESSAGE_ID=self.h.EVENTS_FAILED),
            line(NOW, "x", USER_UNIT="kiosk-chrome.service", MESSAGE_ID=self.h.EVENTS_RESTART),
            line(NOW, "x", UNIT="kiosk-warden-job-1.service", MESSAGE_ID=self.h.EVENTS_FAILED),
            line(NOW, "Unmounted srv-drev-usb.mount - x", UNIT="srv-drev-usb\\x2ddata.mount")])
        self.assertEqual([(u["unit"], u["what"]) for u in self.h.events_units()],
                         [("smbd.service", "failed"), ("kiosk-chrome.service", "restarted")])
        self.assertEqual([(d["drive"], d["what"]) for d in self.h.events_drives()], [("usb-data", "out")])

    def test_an_unreadable_source_is_named_and_nothing_is_changed(self):
        self.h.run = lambda args, **kw: (self.ran.append(args), (1, ""))[1]
        self.h.STATE = tempfile.mkdtemp()
        reply = self.h.events_command({"places": [], "bad_places": [], "main_down_file": "", "raw": {}, "reserve": {}}, ["events", "list"])
        self.assertIn("boots", reply["missing"])
        self.assertIn("units", reply["missing"])
        self.assertNotIn("boots", reply)
        self.assertEqual(os.listdir(self.h.STATE), [])
        self.assertTrue(all(a[0] in ("journalctl", "docker") for a in self.ran))
        for args in self.ran:
            self.assertFalse({"start", "stop", "restart", "rm", "run"} & set(args[:2]), args)

    def test_only_the_three_commands(self):
        for bad in (["events"], ["events", "clear"], ["events", "list", "x"]):
            with self.assertRaises(self.h.Refused):
                self.h.events_command({}, bad)
        self.assertIs(self.h.HANDLERS["events"], self.h.events_command)


class Web(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.addCleanup(setattr, events, "KIOSK_DIR", events.KIOSK_DIR)
        events.KIOSK_DIR = self.dir
        events._cache.update(at=0, dir=None)
        events._login_seen.clear()
        events._watch_at = 0
        self.reply = {"ok": True, "missing": []}
        self.calls = []
        patch = mock.patch.object(events.machine, "helper", self.helper)
        patch.start()
        self.addCleanup(patch.stop)

    def helper(self, args, data=None, timeout=60):
        self.calls.append(args)
        return self.reply

    def write(self, name, text):
        pathlib.Path(self.dir, name).write_text(text, encoding="utf-8")

    def codes(self, found):
        return [events.stored()[i]["code"] for i in range(len(events.stored()))] if found is None else [e["da"] for e in found]

    def test_power_cut_and_what_followed_belong_together(self):
        self.reply.update(boots=[{"boot": "c" * 32, "start": NOW - 1000, "ended": NOW - 2000, "ending": "unplanned"}],
                          units=[{"t": NOW - 900, "unit": "kiosk-chrome.service", "what": "restarted"}],
                          drives=[{"t": NOW - 950, "drive": "usb", "what": "in"}])
        with mock.patch.object(events.time, "time", lambda: NOW):
            out = events.listing(force=True)
        cut = out["events"][-1]
        self.assertEqual((cut["level"], cut["ended"]), ("bad", NOW - 2000))
        self.assertIn("strømsvigt", cut["da"])
        self.assertEqual({e["group"] for e in out["events"]}, {cut["id"]})
        self.assertIn("hænger sandsynligvis sammen", out["groups"][cut["id"]][0])
        self.assertIn("kiosk-chrome", out["events"][0]["en"])

    def test_collecting_again_adds_nothing_and_keeps_what_was_known(self):
        self.reply.update(boots=[{"boot": "c" * 32, "start": NOW, "ended": NOW - 9, "ending": "reboot"}])
        events.collect(NOW, force=True)
        self.reply.update(boots=[{"boot": "c" * 32, "start": NOW, "ended": None, "ending": "unknown"}])
        rows = events.collect(NOW + 60, force=True)["events"]
        self.assertEqual([r["code"] for r in rows], ["restart"])

    def test_a_shutdown_is_not_a_pulled_drive(self):
        self.reply.update(boots=[{"boot": "c" * 32, "start": NOW, "ended": NOW - 100, "ending": "reboot"}],
                          drives=[{"t": NOW - 110, "drive": "usb", "what": "out"}])
        self.assertEqual([r["code"] for r in events.collect(NOW, force=True)["events"]], ["restart"])

    def test_unknown_is_never_shown_as_fine(self):
        self.reply = {"ok": False, "error": "Ukendt handling"}
        out = events.collect(NOW, force=True)
        self.assertEqual((out["missing"], out["busy"]), (["helper"], None))

    def test_broken_lines_and_wrong_records_cost_only_themselves(self):
        good = events.event("a", NOW, "apps", "ok", "installed", "X")
        self.write("timeline.jsonl", "{half\n[1]\n" + json.dumps({**good, "id": "b", "a": []}) + "\n" +
                   json.dumps({**good, "id": "c", "code": "nope"}) + "\n" + json.dumps(good) + "\n{\"id\":")
        self.assertEqual([r["id"] for r in events.stored()], ["a"])
        self.write("events.jsonl", "junk\n" + json.dumps({"t": NOW, "kind": "recovery", "step": "reload"}) + "\n")
        rows = events.collect(NOW, force=True)["events"]
        self.assertEqual({r["code"] for r in rows}, {"installed", "screen_fixed"})

    def test_the_store_is_bounded_and_private(self):
        found = [events.event(f"i{n}", NOW - n, "apps", "ok", "installed", "x" * 999) for n in range(events.MAX_EVENTS + 40)]
        found.append(events.event("old", NOW - events.RETENTION - 1, "apps", "ok", "installed", "x"))
        rows = events.merge(found, now=NOW)
        self.assertEqual(len(rows), events.MAX_EVENTS)
        self.assertEqual(rows[0]["id"], "i0")
        self.assertLessEqual(len(rows[0]["a"][0]), 120)
        self.assertEqual(os.stat(events.path_of("timeline.jsonl")).st_mode & 0o777, 0o600)

    def test_full_drive_is_one_event_per_stretch(self):
        self.reply.update(places=[{"id": "data", "name": "Data", "state": "full"}])
        events.collect(NOW, force=True)
        self.assertEqual([r["t"] for r in events.collect(NOW + 9000, force=True)["events"]], [NOW])
        self.reply.update(places=[{"id": "data", "name": "Data", "state": "ok"}])
        events.collect(NOW + 9100, force=True)
        self.reply.update(places=[{"id": "data", "name": "Data", "state": "full"}])
        self.assertEqual(len(events.collect(NOW + 9200, force=True)["events"]), 2)

    def test_jobs_standby_main_and_updates(self):
        self.reply.update(
            jobs=[{"id": "1", "name": "Kuma", "what": "update", "state": "failed", "t": NOW, "error": "Den nye version stoppede igen"},
                  {"id": "2", "name": "R", "what": "stack-install", "state": "ok", "finished": "2027-01-15T08:00:00+0000"}],
            standby={"history": [{"what": "takeover", "state": "ok", "started": NOW, "finished": NOW + 5}],
                     "tests": [], "hold": None, "busy": True},
            main={"state": "down", "name": "", "since": NOW - 30},
            system={"state": "failed", "finished": "2027-01-15T07:00:00+0000"},
            containers=[{"name": "kuma", "restarts": 3, "started": "2027-01-15T08:00:00.123456789Z", "running": False}])
        self.write("update_status.json", json.dumps({"result": "complete", "updated_at": "2027-01-15T08:00:00+00:00",
                                                     "message": "Kiosk Warden 9.8.7 er installeret og genstartet."}))
        out = events.collect(NOW + 100, force=True)
        texts = " | ".join(events.text_of(r) for r in out["events"])
        for part in ("Opdateringen mislykkedes for Kuma", "R blev installeret", "Reserven tog over", "Hovedserveren holdt op",
                     "genstartet sig selv 3 gange", "9.8.7",
                     "styresystemet mislykkedes"):
            self.assertIn(part, texts)
        self.assertIs(out["busy"], True)
        events.TRANSLATE = api_areas.EN
        self.assertIn("The main server stopped", " ".join(events.text_of(r, 1) for r in out["events"]))

    def test_sign_ins_only_home_addresses_and_bounded(self):
        for n in range(30):
            events.note_blocked("8.8.8.8", self.dir, NOW + n)
            events.note_blocked("9.9.9.9", self.dir, NOW + n)
            events.note_blocked("192.168.1.23", self.dir, NOW + n)
        rows = events.stored()
        self.assertEqual(sorted(r["a"][0] for r in rows), ["192.168.1.23", "=outside"])
        self.assertNotIn("8.8.8.8", pathlib.Path(events.path_of("timeline.jsonl")).read_text())
        events.note_blocked(None, self.dir, NOW)  # never raises

    def test_the_server_notes_a_blocked_sign_in(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("warden_server_events", ROOT / "webui" / "server.py")
        server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(server)
        server.KIOSK_DIR = self.dir
        results = [server.login_blocked("192.168.1.44") for _ in range(7)]
        self.assertEqual(results, [False] * 5 + [True] * 2)
        self.assertEqual([r["code"] for r in events.stored()], ["login_blocked"])

    def test_watching_is_off_until_asked_for(self):
        self.assertFalse(events.tick(NOW))
        self.assertEqual(self.calls, [])
        self.assertEqual(api_events.watch({"name": "maybe"})[1], 400)
        self.assertEqual(api_events.watch({"name": "on"})[1], 200)
        with mock.patch.object(events.threading, "Thread") as thread:
            self.assertTrue(events.tick(NOW))
            self.assertFalse(events.tick(NOW + 10))
        self.assertEqual(thread.call_count, 1)
        events.look()
        self.assertEqual(self.calls, [["events", "main"]])

    def test_report_has_no_secrets_and_waits_while_the_standby_works(self):
        self.write("kiosk.conf", 'MQTT_PASS="hunter2horse"\nHA_TOKEN=abcdefgh\n')
        secret_lines = ["password=topsecret1", 'x {"api_key": "K-123456"}', "Authorization: Bearer abc.def.ghi12345",
                        "from 8.8.4.4 and 2a00:1450:4010::5 to 192.168.1.9", "http://me:pw99@host/a?access=zzz",
                        "mail a.b@example.org mac aa:bb:cc:dd:ee:ff", "used hunter2horse and abcdefgh", "/home/someone/x", "A" * 20 + "1" * 20]

        def helper(args, data=None, timeout=60):
            return {"ok": True, "lines": secret_lines} if args[1] == "errors" else \
                {"ok": True, "missing": [], "standby": {"history": [], "tests": [], "hold": None, "busy": True}}

        with mock.patch.object(events.machine, "helper", helper), mock.patch.object(events.subprocess, "run") as run:
            text = events.report(0, NOW)
        run.assert_not_called()
        self.assertIn("Reserven kører", text)
        for gone in ("topsecret1", "K-123456", "ghi12345", "8.8.4.4", "2a00:1450", "pw99", "zzz", "example.org", "aa:bb",
                     "hunter2horse", "abcdefgh", "someone", "A" * 20 + "1"):
            self.assertNotIn(gone, text)
        self.assertIn("192.168.1.9", text)
        self.assertRegex(text, r"\d\d:\d\d")

    def test_report_reads_the_diagnostics_package_and_removes_it(self):
        self.write("create-diagnostics.sh", '#!/bin/sh\nmkdir -p "$KIOSK_DIR/diagnostics"\ncd "$KIOSK_DIR"\n'
                   'python3 -c \'import zipfile;z=zipfile.ZipFile("diagnostics/b.zip","w");'
                   'z.writestr("journal.txt","fine\\nsomething failed token=qqqqqq\\n");z.writestr("chrome.json","http://secret")\'\n'
                   'echo "$KIOSK_DIR/diagnostics/b.zip"\n')
        os.chmod(events.path_of("create-diagnostics.sh"), 0o700)
        self.reply = {"ok": True, "missing": []}
        text = events.report(1, NOW)
        self.assertIn("something failed", text)
        self.assertIn("HELP ME", text)
        for gone in ("qqqqqq", "http://secret", "fine\n"):
            self.assertNotIn(gone, text)
        self.assertEqual(os.listdir(events.path_of("diagnostics")), [])

    def test_answers_keep_names_out_of_the_translator(self):
        payload, status = api_events.get_list({})
        self.assertEqual(status, 200)
        self.assertFalse(any(isinstance(v, str) for v in payload.values()))
        self.assertIsInstance(api_events.report({"name": "en"})[0]["report"]["text"], str)
        self.assertEqual(api_areas.GET["/api/events/list"], api_events.get_list)


class Page(unittest.TestCase):
    def test_every_text_has_english_and_the_tab_is_on_overview(self):
        for code, (da, en) in events.TEXT.items():
            self.assertTrue(da and en, code)
            self.assertEqual(da.count("{"), en.count("{"), code)
        html = page_overview.render(None)
        self.assertIn('aria-controls="haendelser"', html)
        self.assertIn('id="evReport"', html)
        self.assertIn(page_events.SEARCH[0], page_overview.SEARCH)
        self.assertNotIn("innerHTML", page_events.JS)


if __name__ == "__main__":
    unittest.main()
