"""Automatic care of apps: the night's copies, what is kept, new versions, the update that is taken back, the standby
coming first and a power cut in the middle. Against the built helper and a fake Docker; nothing touches the machine."""
import datetime
import hashlib
import json
import os
import pathlib
import sys
import tarfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import fake_apps  # noqa: E402
from fake_apps import AppsCase, compose, web  # noqa: E402

NEW = "sha256:" + "a" * 64


def digest_of(ref):
    return "sha256:" + hashlib.sha256(ref.encode()).hexdigest()


class CareCase(AppsCase):
    def setUp(self):
        with mock.patch.object(fake_apps, "MODULES", [*fake_apps.MODULES, "71_care.py"]):
            super().setUp()
        m = self.m
        (self.t / "units").mkdir()
        m.CARE_UNITS = str(self.t / "units")
        m.CARE_NICE, m.CARE_WATCH_SECONDS, m.CARE_OTHER_WAIT = 0, 3600, 0.05
        self.asked, self.registry_error = [], None
        answer = self.host.answer

        def inspect(state, args):
            if args[:3] == ["docker", "image", "inspect"] and "{{json .RepoDigests}}" in args:
                return 0, json.dumps([f"repo@{args[-1]}"])
            return answer(state, args)

        self.host.answer = inspect
        self.host.fail_on["is-active"] = (0, "active")

        def registry(ref):
            self.asked.append(ref)
            if self.registry_error:
                raise self.registry_error
            name = ref[:-len(":latest")] if ref.endswith(":latest") else ref
            state = self.host.load()["registry"]
            return state.get(name, state.get(ref, digest_of(name)))

        m.care_registry_digest = registry

    # -- helpers
    def turn_on(self, sid="demo", backup=True, update="off"):
        self.cmd("care", "app", sid, stdin={"backup": backup, "update": update})

    def night(self, on=None, expect="ok"):
        reply = self.cmd("care", "run")
        job = self.job(reply)
        self.assertEqual(job["state"], expect, job.get("error"))
        return job

    def status(self, sid="demo"):
        return next(a for a in self.cmd("care", "status")["apps"] if a["id"] == sid)

    def copies(self, sid="demo", place=None):
        folder = (place or self.big) / ".care-backup" / sid
        return sorted(n for n in os.listdir(folder) if n.endswith(".tar.gz")) if folder.is_dir() else []

    def local(self, sid="demo"):
        folder = self.big / ".stack-backup" / sid
        return sorted(os.listdir(folder)) if folder.is_dir() else []

    def results(self):
        return [(r["kind"], r["app"], r["ok"]) for r in self.m.care_results()]

    def app(self, sid="demo", **spec):
        self.install(sid, place="big", **spec)
        (self.big / sid / "data").mkdir(parents=True, exist_ok=True)
        (self.big / sid / "data" / "note.txt").write_text("hello")

    def image_of(self, sid="demo"):
        return self.containers(sid)[0]["Image"]

    def newer(self, sid="demo"):
        ref = self.project(sid)["services"]["web"]["image"]
        self.host.set(registry={ref: NEW})


class Choosing(CareCase):
    def test_everything_is_off_until_it_is_turned_on(self):
        self.app()
        status = self.cmd("care", "status")
        self.assertFalse(status["enabled"])
        self.assertEqual((status["apps"][0]["backup"], status["apps"][0]["update"]), (False, "off"))
        self.assertEqual(self.cmd("care", "tick"), {})
        self.assertEqual(os.listdir(self.t / "units"), [])
        self.assertIn("Slå først", self.refused("care", "run"))
        self.assertEqual(self.asked, [])

    def test_turning_on_makes_the_timer_and_turning_off_removes_it(self):
        self.app()
        self.turn_on()
        self.assertEqual(sorted(os.listdir(self.t / "units")), ["kiosk-warden-care.service", "kiosk-warden-care.timer"])
        self.assertTrue(self.host.calls("systemctl enable --now kiosk-warden-care.timer"))
        self.assertEqual(self.cmd("care", "tick"), {}, "the first run is the coming night, not at once")
        self.turn_on(backup=False)
        self.assertEqual(os.listdir(self.t / "units"), [])
        self.assertFalse(self.cmd("care", "status")["enabled"])

    def test_hostile_input_is_refused(self):
        self.app()
        for body in (None, [], {"backup": 1, "update": "off"}, {"backup": True, "update": "now"}, {"update": "off"}):
            self.assertIn("gyldige", self.refused("care", "app", "demo", stdin=body))
        self.refused("care", "app", "../x", stdin={"backup": True, "update": "off"})
        self.refused("care", "app", "nothere", stdin={"backup": True, "update": "off"})
        for body in ({"place": "/etc"}, {"place": "nope"}, {"daily": 0}, {"daily": True}, {"hour": 24}, {"weekly": "4"},
                     {"proof": "yes"}, {"second": "big", "place": "big"}):
            self.refused("care", "set", stdin=body)
        self.refused("care", "restore", "demo", "../../etc/passwd", "big")
        self.refused("care", "restore", "demo", "20260101-000000.tar.gz", "big")

    def test_a_removed_apps_choice_does_not_wait_for_a_namesake(self):
        self.app()
        self.turn_on(update="auto")
        self.cmd("stack", "remove", "demo")
        self.cmd("care", "tick")
        self.assertEqual(self.m.care_settings()["apps"], {})
        self.assertEqual(os.listdir(self.t / "units"), [])

    def test_standby_apps_and_locked_containers_are_never_cared_for(self):
        self.app()
        self.app("other", services={"web": web(ports=[])})
        self.config(reserve={"demo": {}}, locked_containers=["other"])
        self.assertEqual([a["eligible"] for a in self.cmd("care", "status")["apps"]], [False, False])
        self.assertIn("reserve", self.refused("care", "app", "demo", stdin={"backup": True, "update": "off"}))
        self.assertIn("låst", self.refused("care", "app", "other", stdin={"backup": True, "update": "auto"}))


class Copies(CareCase):
    def test_a_night_takes_a_copy_keeps_the_apps_own_list_and_reports(self):
        self.app()
        for n in range(3):  # three copies made by hand
            self.job(self.cmd("stack", "backup", "demo"))
        by_hand = self.local()
        self.turn_on()
        self.night()
        self.assertEqual(self.local(), by_hand, "no copy made by hand is pushed out")
        self.assertEqual(len(self.copies()), 1)
        self.assertEqual(self.running(), ["web"])
        folder = self.big / ".care-backup" / "demo"
        name = self.copies()[0]
        self.assertEqual((folder / (name + ".sha256")).read_text().strip(),
                         hashlib.sha256((folder / name).read_bytes()).hexdigest())
        self.assertEqual(os.stat(folder).st_mode & 0o077, 0)
        status = self.status()
        self.assertEqual((status["last_good"]["file"], status["last_good"]["there"]), (name, True))
        self.assertTrue(status["last_result"]["ok"])
        self.assertIn(("backup", "demo", True), self.results())
        self.assertEqual(self.cmd("care", "status")["nights"][0]["results"][0]["app"], "demo")

    def test_a_chosen_place_and_a_second_copy_on_the_same_drive_is_said(self):
        self.app()
        self.turn_on()
        self.cmd("care", "set", stdin={"place": "system", "second": "big"})
        self.night()
        self.assertEqual(len(self.copies(place=self.data)), 1)
        self.assertIn(("backup", "demo", False), self.results())
        self.assertIn("samme drev", self.status()["last_result"]["text"])
        self.assertEqual(self.status()["last_good"]["place"], "system")

    def test_another_drive_gets_a_copy_that_is_read_back(self):
        self.app()
        self.turn_on()
        with mock.patch.object(os, "link", side_effect=OSError(18, "cross-device")):
            self.night()
        self.assertEqual(len(self.copies()), 1)
        source = self.t / "src"
        source.write_bytes(b"x" * 100)
        target = self.t / "to"
        target.mkdir()
        with mock.patch.object(os, "link", side_effect=OSError(18, "x")):
            with self.assertRaises(self.m.Refused):
                self.m.care_put(str(source), str(target), "a.tar.gz", "0" * 64)
        self.assertEqual(os.listdir(target), [], "no half file is left")

    def test_too_little_room_is_said_and_nothing_is_stopped(self):
        self.app()
        self.turn_on()
        self.config(places=[{"id": "big", "name": "Stort drev", "path": str(self.big), "min_free_gb": 1e6}])
        self.night()
        self.assertEqual(self.copies(), [])
        self.assertFalse(self.host.calls("docker compose -p kw-demo --project-directory") and
                         any("stop" in c for c in self.host.calls("docker compose")))
        self.assertIn("plads", self.status()["last_result"]["text"])

    def test_daily_and_weekly_copies_are_kept(self):
        start = datetime.date(2026, 1, 1)
        names = [(start + datetime.timedelta(days=d)).strftime("%Y%m%d-030000.tar.gz") for d in range(100)]
        names.append(names[-1].replace("030000", "150000"))
        kept = self.m.care_keep(names, 7, 4)
        newest_day = names[-1][:8]
        self.assertIn(newest_day + "-150000.tar.gz", kept)
        self.assertNotIn(newest_day + "-030000.tar.gz", kept)
        self.assertTrue(7 <= len(kept) <= 11)
        self.assertEqual(len(self.m.care_keep(names, 7, 0)), 7)

    def test_a_missing_copy_is_not_called_good(self):
        self.app()
        self.turn_on()
        self.night()
        os.unlink(self.big / ".care-backup" / "demo" / self.copies()[0])
        self.assertFalse(self.status()["last_good"]["there"])

    def test_restore_from_a_nights_copy(self):
        self.app()
        self.turn_on()
        self.night()
        (self.big / "demo" / "data" / "note.txt").write_text("broken")
        rows = self.cmd("care", "backups", "demo")["backups"]
        job = self.job(self.cmd("care", "restore", "demo", rows[0]["file"], rows[0]["place"]))
        self.assertEqual(job["state"], "ok", job.get("error"))
        self.assertEqual((self.big / "demo" / "data" / "note.txt").read_text(), "hello")
        self.assertEqual(self.running(), ["web"])

    def test_a_changed_copy_is_not_restored(self):
        self.app()
        self.turn_on()
        self.night()
        with open(self.big / ".care-backup" / "demo" / self.copies()[0], "ab") as fh:
            fh.write(b"x")
        rows = self.cmd("care", "backups", "demo")["backups"]
        job = self.job(self.cmd("care", "restore", "demo", rows[0]["file"], rows[0]["place"]))
        self.assertEqual(job["state"], "failed")
        self.assertIn("beskadiget", job["error"])

    def test_the_monthly_read_test(self):
        self.app()
        self.turn_on()
        self.cmd("care", "set", stdin={"proof": True})
        self.night()
        self.assertTrue(self.status()["proof"]["ok"])
        self.assertIn(("proof", "demo", True), self.results())
        path = self.big / ".care-backup" / "demo" / self.copies()[0]
        path.write_bytes(path.read_bytes()[:-20])
        with self.assertRaises(self.m.Refused):
            self.m.care_read(str(path), lambda: False)

    def test_a_removed_apps_copies_can_be_deleted(self):
        self.app()
        self.turn_on()
        self.night()
        self.assertIn("findes stadig", self.refused("care", "forget", "demo"))
        self.cmd("stack", "remove", "demo")
        self.assertEqual(self.cmd("care", "status")["orphans"][0]["id"], "demo")
        self.cmd("care", "forget", "demo")
        self.assertFalse((self.big / ".care-backup" / "demo").exists())
        self.assertFalse(self.cmd("care", "status")["enabled"])


class Versions(CareCase):
    def test_new_version_is_seen_without_downloading(self):
        self.app()
        self.turn_on(backup=False, update="tell")
        self.night()
        self.assertFalse(self.status()["available"])
        pulls = len(self.host.calls("docker pull"))
        self.newer()
        self.job(self.cmd("care", "check"))
        self.assertFalse(self.status()["available"], "asked again only after a while")
        with mock.patch.object(self.m.time, "time", return_value=time.time() + 700):
            self.job(self.cmd("care", "check"))
        self.assertTrue(self.status()["available"])
        self.assertEqual(len(self.host.calls("docker pull")), pulls)
        self.night()
        self.night()
        self.assertEqual(self.results().count(("new-version", "demo", True)), 1, "said once")

    def test_what_cannot_be_seen_is_unknown(self):
        self.app()
        self.turn_on(backup=False, update="tell")
        self.registry_error = self.m.Refused("nope")
        self.night()
        self.assertIsNone(self.status()["available"])

    def test_the_registry_saying_stop_is_obeyed(self):
        self.app()
        self.app("other", services={"web": web(ports=[], image="other/image:1")})
        self.turn_on(backup=False, update="tell")
        self.turn_on("other", backup=False, update="tell")
        self.registry_error = self.m.CareLimit("stop")
        self.night()
        self.assertEqual(len(self.asked), 1)

    def test_an_update_at_night_takes_a_copy_first(self):
        self.app()
        old = self.image_of()
        self.turn_on(backup=False, update="auto")
        self.newer()
        self.night()
        self.assertEqual(self.image_of(), NEW)
        self.assertNotEqual(old, NEW)
        self.assertEqual(len(self.copies()), 1)
        self.assertEqual([r for r in self.results() if r[0] in ("backup", "update")],
                         [("backup", "demo", True), ("update", "demo", True)])
        self.assertFalse(self.status()["available"])

    def test_a_new_version_that_does_not_keep_running_is_taken_back_and_not_tried_again(self):
        self.app()
        old = self.image_of()
        self.turn_on(backup=False, update="auto")
        self.newer()

        def crash(args):
            if "up" in args:
                new = self.host.load()["images"].get(self.project()["services"]["web"]["image"]) == NEW
                self.host.set(crash=["web"] if new else [])

        self.host.hook["compose"] = crash
        job = self.night()
        self.assertIn("warning", job)
        self.assertEqual(self.image_of(), old)
        self.assertEqual(self.running(), ["web"])
        self.assertIn(("update", "demo", False), self.results())
        self.assertFalse(self.m.care_state()["pending"])
        pulls = len(self.host.calls("docker pull"))
        self.night()
        self.assertEqual(len(self.host.calls("docker pull")), pulls, "the same broken version is left alone")

    def test_no_copy_means_no_update(self):
        self.app()
        old = self.image_of()
        self.turn_on(backup=False, update="auto")
        self.newer()
        self.config(places=[{"id": "big", "name": "Stort drev", "path": str(self.big), "min_free_gb": 1e6}])
        self.night()
        self.assertEqual(self.image_of(), old)

    def test_a_stopped_app_is_not_updated(self):
        self.app()
        self.turn_on(backup=False, update="auto")
        self.cmd("stack", "stop", "demo")
        self.newer()
        self.night()
        self.assertEqual(self.running(), [])
        self.assertIn(("update", "demo", False), self.results())


class StandbyFirst(CareCase):
    def reserve_active(self):
        path = pathlib.Path(self.m.STATE) / "reserve.json"
        path.write_text(json.dumps({"active": {"at": int(time.time())}}))

    def old_night(self):
        self.m.care_change(lambda d: d.update(last_night="2000-01-01"))

    def test_nothing_starts_while_the_standby_has_taken_over(self):
        self.app()
        self.turn_on()
        self.old_night()
        self.reserve_active()
        self.assertEqual(self.cmd("care", "tick"), {})
        self.assertIn("taget over", self.refused("care", "run"))
        self.assertIn("taget over", self.cmd("care", "status")["blocked"])
        self.assertEqual(self.copies(), [])

    def test_the_ai_standby_and_an_unknown_answer_stop_it_too(self):
        self.app()
        self.turn_on()
        self.m.standby = lambda path=None: {"ok": True, "mode": "active"}
        self.assertIn("taget over", self.refused("care", "run"))
        self.m.standby = lambda path=None: {"ok": False}
        self.assertIn("vides ikke", self.refused("care", "run"))
        self.m.standby = lambda path=None: {"ok": True, "mode": "standby"}
        self.night()

    def test_a_takeover_while_packing_stops_the_night_and_puts_the_app_back(self):
        self.app()
        self.turn_on()
        self.old_night()
        add = tarfile.TarFile.add

        def slow(tar, *args, **kwargs):
            self.m.care_stop(self.m.load_conf(), None)  # what BEFORE_TAKEOVER calls
            time.sleep(3)
            return add(tar, *args, **kwargs)

        with mock.patch.object(tarfile.TarFile, "add", slow):
            job = self.job(self.cmd("care", "tick"))
        self.assertEqual(job["state"], "ok", job.get("error"))
        self.assertEqual(self.running(), ["web"])
        self.assertEqual(self.local(), [])
        self.assertEqual(self.copies(), [])
        self.assertIn(("night", "", False), self.results())
        self.assertEqual(self.m.care_state()["last_night"], "2000-01-01", "the night is not done")
        self.assertIn(self.m.care_stop, self.m.BEFORE_TAKEOVER)

    def test_one_job_at_a_time(self):
        self.app()
        self.turn_on()
        self.old_night()
        self.cmd("stack", "backup", "demo")  # queued, not run
        self.assertEqual(self.cmd("care", "tick"), {})


class Nights(CareCase):
    def test_a_missed_night_is_caught_up_once(self):
        self.app()
        self.turn_on()
        self.m.care_change(lambda d: d.update(last_night="2000-01-01"))
        reply = self.cmd("care", "tick")
        self.assertIn("job", reply)
        self.assertEqual(self.job(reply)["state"], "ok")
        self.assertEqual(len(self.copies()), 1)
        self.assertEqual(self.cmd("care", "tick"), {})

    def test_when_the_night_is_due(self):
        at = datetime.datetime(2026, 5, 4, 2, 0).timestamp()
        self.assertEqual(self.m.care_due(3, at)[1], "2026-05-03")
        self.assertEqual(self.m.care_due(3, at + 3600)[1], "2026-05-04")

    def power_cut(self, when):
        """Runs the queued night in a child that dies at the first compose command `when` says yes to."""
        reply = self.cmd("care", "run")

        def die(args):
            if when(args):
                os._exit(9)

        self.host.hook["compose"] = die
        child = os.fork()
        if not child:
            try:
                self.m.run_job(self.m.load_conf(), reply["job"])
            finally:
                os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        self.host.hook.clear()
        self.m.settle_all(self.m.load_conf())
        return self.m.read_job(reply["job"])

    def test_power_cut_while_the_app_is_stopped_for_its_copy(self):
        self.app()
        self.job(self.cmd("stack", "backup", "demo"))
        by_hand = self.local()
        self.turn_on()
        job = self.power_cut(lambda args: "up" in args)
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.running(), ["web"])
        self.assertEqual([n for n in self.local() if n.startswith(".care")], [])
        self.assertTrue(set(by_hand) <= set(self.local()))
        self.assertFalse(self.m.care_state()["pending"])

    def test_power_cut_in_the_middle_of_an_update(self):
        self.app()
        old = self.image_of()
        self.turn_on(backup=False, update="auto")
        self.newer()

        def new_version_starts(args):
            return "up" in args and self.host.load()["images"].get(self.project()["services"]["web"]["image"]) == NEW \
                and not self.containers()

        self.power_cut(new_version_starts)
        self.assertEqual(self.image_of(), old)
        self.assertEqual(self.running(), ["web"])
        self.assertFalse(self.m.care_state()["pending"])

    def test_power_cut_while_a_nights_copy_is_restored(self):
        self.app()
        self.turn_on()
        self.night()
        (self.big / "demo" / "data" / "note.txt").write_text("newer")
        row = self.cmd("care", "backups", "demo")["backups"][0]
        reply = self.cmd("care", "restore", "demo", row["file"], row["place"])
        job = self.cut(reply, "up -d")
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.running(), ["web"])
        self.assertIn((self.big / "demo" / "data" / "note.txt").read_text(), ("hello", "newer"))

    def test_a_clean_up_that_cannot_be_done_yet_does_not_hold_up_the_rest(self):
        self.app()
        self.turn_on()
        self.m.care_change(lambda d: d["pending"].update({"demo": {"kind": "stack", "action": "backup", "job": {}}}))
        self.m.containers = lambda: None
        self.m.care_recover_pending(self.m.load_conf())
        self.assertIn("demo", self.m.care_state()["pending"])


class SingleApps(CareCase):
    def test_a_single_program_is_copied_with_its_own_backup(self):
        m = self.m
        spec = {"id": "solo", "name": "Solo", "image": "solo/image:1", "mode": "manual", "network": "bridge", "ports": [],
                "folders": [{"name": "config", "path": "/config"}], "env": {}, "devices": []}
        os.makedirs(m.APPS, mode=0o700, exist_ok=True)
        m.write_spec(spec)
        (self.data / "solo" / "config").mkdir(parents=True)
        (self.data / "solo" / "config" / "a").write_text("1")
        self.turn_on("solo")
        self.night()
        self.assertEqual(len(self.copies("solo", self.data)), 1)
        self.assertEqual(self.status("solo")["last_good"]["place"], "system")
        self.assertEqual([n for n in os.listdir(self.data / ".backup" / "solo")], [])


if __name__ == "__main__":
    unittest.main()
