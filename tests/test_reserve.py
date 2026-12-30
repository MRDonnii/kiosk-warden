"""The reserve in the root helper: is it ready, take over, hand back and test, against the same fake machine as the other tests."""
import fcntl
import importlib.util
import http.server
import json
import os
import pathlib
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
sys.path.insert(0, str(ROOT / "tests"))
import fake_machine  # noqa: E402
import machine  # noqa: E402
import test_machine_helper as helper_tests  # noqa: E402

WEB = {"SUDO_USER": "kiosk", "SUDO_UID": "1000"}


class Reserve(helper_tests.Machine):
    """a-app (10), vm.service (15), b-app (20) and a main server that is down."""

    def setUp(self):
        super().setUp()
        self.reserve = {}
        self.units()
        self.write_config()
        self.main(True)
        for app_id, order in (("b-app", 20), ("a-app", 10)):
            self.install(self.web(id=app_id, name=app_id, mode="standby", order=order, ports=[], folders=[]))

    def write_config(self, **extra):
        self.config({"standby_services": [{"unit": "vm.service", "name": "VM", "order": 15}],
                     "main_down_file": str(self.t / "down.json"), "reserve": self.reserve, **extra})

    def rule(self, name, **fields):
        self.reserve[name] = fields
        self.write_config()

    def units(self, **vm):
        self.unit_state = {"vm.service": {"LoadState": "loaded", "ActiveState": "inactive", "Type": "simple", **vm},
                           "vm-test.service": {"LoadState": "loaded", "ActiveState": "inactive", "Type": "oneshot"},
                           "docker.service": {"LoadState": "loaded", "ActiveState": "active"}}
        self.put_units()

    def put_units(self):
        (self.fake / "units.json").write_text(json.dumps(self.unit_state))

    def set_unit(self, unit, **fields):
        self.unit_state = json.loads((self.fake / "units.json").read_text())
        self.unit_state[unit].update(fields)
        self.put_units()

    def unit(self, name):
        return json.loads((self.fake / "units.json").read_text())[name]["ActiveState"]

    def main(self, down, age=0, checked=None, **extra):
        path = self.t / "down.json"
        path.write_text(json.dumps({"main": "Main", "down": down, "alive": not down, "checked": int(time.time() if checked is None else checked), **extra}))
        os.utime(path, (time.time() - age, time.time() - age))

    def copy(self, name="copy.json", **fields):
        now = int(time.time())
        path = self.t / "outside" / name
        path.write_text(json.dumps({"v": 1, "state": "ok", "at": now, "ok_at": now, "text": "ok", **fields}))
        return str(path)

    def status(self):
        return self.ok("reserve", "status")

    def item(self, name):
        return next(i for i in self.status()["items"] if i["id"] == name)

    def codes(self, name):
        return {p["code"]: p["level"] for p in self.item(name)["problems"]}

    def steps(self):
        return {s["id"]: s["state"] for s in self.status()["run"]["steps"]}

    def running(self):
        return [n for n in ("a-app", "b-app") if self.container(n)["State"]["Running"]] + (["vm.service"] if self.unit("vm.service") == "active" else [])

    def listen(self):
        sock = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(sock.close)
        return sock, f"127.0.0.1:{sock.getsockname()[1]}"

    def closed(self):
        with socket.create_server(("127.0.0.1", 0)) as sock:
            return f"127.0.0.1:{sock.getsockname()[1]}"

    def background(self):
        (self.fake / "background").write_text("")

    def until(self, check, seconds=15):
        end = time.monotonic() + seconds
        while not check():
            self.assertLess(time.monotonic(), end, self.status())
            time.sleep(0.05)


class ReadyTest(Reserve):
    def test_without_the_new_key_everything_is_as_before(self):
        listed = self.ok("list")
        for key in ("version", "docker", "apps", "services", "standby", "user_services", "standby_services", "main_down", "jobs", "disk", "removed", "allow_custom"):
            self.assertIn(key, listed)
        self.assertEqual([(i["id"], i["kind"], i["ready"], i["copy"]) for i in listed["reserve"]["items"]],
                         [("a-app", "app", True, None), ("vm.service", "service", True, None), ("b-app", "app", True, None)])
        self.assertTrue(listed["reserve"]["ready"])
        self.assertEqual(self.codes("a-app"), {"not_tested": "note"})
        self.assertEqual({k: v for k, v in listed["reserve"].items()}, {k: v for k, v in self.status().items() if k != "ok"})

    def test_nothing_set_up(self):
        self.config({})
        for app in ("a-app", "b-app"):
            self.ok("app", "remove", app)
        got = self.status()
        self.assertEqual((got["configured"], got["ready"], got["items"], got["main"]["state"]), (False, None, [], "unset"))
        for verb in ("takeover", "giveback"):
            self.refused("reserve", verb, contains="ikke sat nogen reserve op")

    def test_main_server_has_four_states(self):
        now = time.time()
        cases = [("up", dict(down=False)), ("down", dict(down=True)), ("unknown", dict(down=True, checked=now - 400)),
                 ("unknown", dict(down=True, age=400)), ("unknown", dict(down=True, checked=now + 400)), ("unknown", dict(down="yes"))]
        for want, args in cases:
            with self.subTest(want=want, **args):
                self.main(**args)
                self.assertEqual(self.status()["main"]["state"], want)
        for want, args in (("unknown", dict(down=False, alive=False)), ("up", dict(down=False, alive=True)), ("up", dict(down=True, alive=True))):
            with self.subTest(want=want, **args):
                self.main(**args)
                self.assertEqual(self.status()["main"]["state"], want)
        self.main(False, alive=False)  # it does not answer, but the router may be the reason
        self.refused("reserve", "takeover", contains="kan være netværket")
        (self.t / "down.json").write_text('{"down": true, "checked": "now"}')
        self.assertEqual(self.status()["main"]["state"], "unknown")
        (self.t / "down.json").write_text('{"down": true}')  # no "checked": the time of the file decides
        self.assertEqual(self.status()["main"]["state"], "down")
        (self.t / "down.json").unlink()
        self.assertEqual(self.status()["main"]["state"], "unknown")
        self.write_config(main_down_file="")
        self.assertEqual(self.status()["main"]["state"], "unset")

    def test_age_of_the_copy(self):
        hour, now = 3600, time.time()
        self.main(False)
        for hours, want in ((1.9, {}), (2.1, {"copy_old": "warn"})):
            self.rule("a-app", copy_max_hours=2, copy_file=self.copy(ok_at=int(now - hours * hour)))
            self.assertEqual({k: v for k, v in self.codes("a-app").items() if k != "not_tested"}, want)
        self.assertFalse(self.status()["ready"])
        self.main(True, since=int(now - 10 * hour))  # it could not be renewed for ten hours, so it is not "too old"
        self.assertEqual(self.codes("a-app"), {"not_tested": "note"})
        self.rule("a-app", copy_max_hours=2, copy_file=self.copy(ok_at=int(now - 13 * hour)))
        self.assertIn("copy_old", self.codes("a-app"))
        self.rule("a-app", copy_file=self.copy(state="skipped"))
        self.assertEqual(self.codes("a-app"), {"not_tested": "note"})
        self.rule("a-app", copy_file=self.copy(state="failed", text="no\nroom\x1b[31m\ud800"))
        problem = next(p for p in self.item("a-app")["problems"] if p["code"] == "copy_failed")
        self.assertEqual((problem["level"], problem["text"]), ("warn", "Seneste kopi fejlede: no room [31m"))

    def test_a_copy_that_cannot_be_trusted_blocks_the_start(self):
        path = pathlib.Path(self.copy())
        self.rule("a-app", copy_file=str(path))
        secret = "TOPSECRET"
        good = json.loads(path.read_text())
        bodies = {"empty": "", "damaged": "{" + secret, "list": "[]", "state": json.dumps({**good, "state": secret}),
                  "bool": json.dumps({**good, "ok_at": True}), "future": json.dumps({**good, "at": time.time() + 4000}),
                  "nan": '{"state":"ok","at":NaN,"ok_at":1}', "big": json.dumps({**good, "x": "y" * 5000}), "deep": "[" * 4000}
        for case, body in bodies.items():
            with self.subTest(case=case):
                path.write_text(body)
                self.assertEqual(self.codes("a-app").get("copy_unreadable"), "block")
                self.assertNotIn(secret, json.dumps(self.status()))
                self.assertNotIn(secret, json.dumps(self.refused("app", "start", "a-app", contains="kan ikke læses")))
        path.unlink()
        self.assertIn("copy_unreadable", self.codes("a-app"))
        path.symlink_to(self.copy("real.json"))
        self.assertIn("copy_unreadable", self.codes("a-app"))
        path.unlink()
        os.mkfifo(path)
        self.assertIn("copy_unreadable", self.codes("a-app"))
        path.unlink()
        self.copy(ok_at=0)
        self.assertEqual(self.codes("a-app").get("no_copy"), "block")
        self.refused("app", "start", "a-app", contains="ingen brugbar kopi")

    def test_wrong_setup_is_shown_and_blocks(self):
        wrong = [{"main_address": "x"}, {"main_address": "h:99999"}, {"main_address": "-h:80"}, {"copy_max_hours": "2"}, {"copy_max_hours": 0}, {"ready_seconds": 0},
                 {"ready_seconds": True}, {"copy_file": "../x"}, {"path": "/a/../b"}, {"test_unit": "vm.service"}, {"test_unit": "a; reboot"},
                 {"test_unit": "kiosk-warden-machine-recover.service"}, {"command": "reboot"}, {"ready_address": "h:80"}]
        for fields in wrong:
            with self.subTest(fields=fields):
                self.rule("a-app", **fields)
                self.assertEqual(self.codes("a-app").get("config"), "block")
        self.refused("app", "start", "a-app", contains="ikke gyldig")
        self.reserve = {"ghost": {}, "ghost.service": {}, "a-app": "text"}
        self.write_config()
        self.assertEqual((self.codes("ghost"), self.codes("ghost.service")), ({"missing": "block", "not_tested": "note"},) * 2)
        self.assertIn("config", self.codes("a-app"))
        self.write_config(services=[{"unit": "docker.service"}], reserve={"vm.service": {"test_unit": "docker.service"}})
        self.assertIn("config", self.codes("vm.service"))

    def test_space_and_version(self):
        self.rule("vm.service", path=str(self.t))
        self.write_config(min_free_gb=1e9)
        self.assertEqual(self.codes("vm.service").get("space"), "warn")
        self.rule("vm.service", path=str(self.t / "gone"))
        self.assertEqual(self.codes("vm.service").get("missing"), "block")
        self.rule("a-app", copy_file=self.copy(image="nginx:1.28"))
        self.assertEqual(self.codes("a-app").get("version"), "warn")
        self.rule("a-app", copy_file=self.copy(image="nginx:1.27"))
        self.assertNotIn("version", self.codes("a-app"))

    def test_reserve_apps_stay_reserve_apps(self):
        self.rule("a-app")
        self.refused("app", "edit", "a-app", stdin={"mode": "always"}, contains="skal blive ved")
        self.ok("app", "edit", "a-app", stdin={"name": "New name"})
        self.ok("app", "edit", "b-app", stdin={"mode": "manual"})

    def test_the_settings_folder_stays_readable(self):
        os.chmod(self.t / "etc", 0o755)
        self.install(self.web(id="other", ports=[], folders=[]))
        self.assertEqual((self.t / "etc").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.t / "etc" / "apps").stat().st_mode & 0o777, 0o700)
        row = self.ok("list")["docker"]["items"][0]
        self.assertEqual((row["health"], row["restarts"]), (None, 0))


class WitnessTest(Reserve):
    """"reserve_witness": another small machine watches the main server. Its answer is only shown."""

    def witness(self, body=None, status=200, headers=(), slow=0, **fields):
        """A little web server that answers like a witness; returns the paths it was asked for."""
        asked = []
        reply = json.dumps({"v": 1, "main": "down", "since": int(time.time()) - 600, "checked": int(time.time()),
                            "network": True, "version": "1", **fields}).encode() if body is None else body

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                time.sleep(slow)
                try:
                    self.send_response(status)
                    for key, value in headers:
                        self.send_header(key, value)
                    self.end_headers()
                    self.wfile.write(reply)
                except OSError:
                    pass

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.point_at(f"127.0.0.1:{server.server_port}")
        return asked

    def point_at(self, address, name="Pi"):
        self.write_config(reserve_witness={"name": name, "address": address})
        (self.t / "state" / "kw" / "witness.json").unlink(missing_ok=True)

    def seen(self):
        return self.status()["witness"]

    def test_without_the_key_nothing_changes(self):
        status = self.status()
        self.assertIsNone(status["witness"])
        self.assertTrue(status["ready"])
        self.assertFalse((self.t / "state" / "kw" / "witness.json").exists())

    def test_agrees(self):
        self.witness()
        seen = self.seen()
        self.assertEqual(set(seen), {"name", "state", "main", "since", "checked", "text"})
        self.assertEqual((seen["state"], seen["main"], seen["name"]), ("ok", "down", "Pi"))
        self.assertIn("er nede", seen["text"])
        self.assertTrue(self.status()["ready"])
        self.main(False)
        self.witness(main="up")
        self.assertEqual(self.seen()["state"], "ok")

    def test_disagrees_both_ways_and_blocks_nothing(self):
        self.witness(main="up")
        status = self.status()
        self.assertEqual((status["witness"]["state"], status["witness"]["main"], status["ready"]), ("disagree", "up", False))
        self.ok("apps", "standby", "start")
        self.assertEqual(self.running(), ["a-app", "b-app", "vm.service"])
        self.ok("apps", "standby", "stop")
        self.assertEqual(self.running(), [])
        self.main(False)
        self.witness(main="down")
        self.assertEqual(self.seen()["state"], "disagree")

    def test_unsure(self):
        for fields, main, word in (({"main": "unknown"}, "unknown", "ved ikke"), ({"network": False}, "unknown", "routeren"),
                                   ({"checked": int(time.time()) - 90}, "unknown", "for nylig")):
            self.witness(**fields)
            seen = self.seen()
            self.assertEqual((seen["state"], seen["main"]), ("unsure", main), fields)
            self.assertIn(word, seen["text"])
        self.witness()
        self.main(True, age=900, checked=time.time() - 900)  # this machine does not know itself
        self.assertEqual((self.seen()["state"], self.seen()["main"]), ("unsure", "down"))

    def test_silent_and_poisoned_answers(self):
        self.point_at(self.closed())
        self.assertEqual(self.seen()["state"], "silent")
        now = int(time.time())
        good = {"v": 1, "main": "down", "checked": now, "network": True}
        bad = [b"", b"not json", b"[1]", b"[" * 4000, b" " * 4096 + json.dumps(good).encode(),
               *(json.dumps({**good, **wrong}).encode() for wrong in
                 ({"v": 2}, {"v": True}, {"main": "DOWN"}, {"main": None}, {"network": "true"}, {"checked": "now"},
                  {"checked": float("nan")}, {"checked": now + 3600}, {"checked": True}))]
        for body in bad:
            asked = self.witness(body=body)
            self.assertEqual(self.seen()["state"], "silent", body[:60])
            self.assertEqual(len(asked), 2, body[:60])  # one retry, no more
        for status, headers in ((500, ()), (302, [("Location", "/elsewhere")])):
            asked = self.witness(status=status, headers=headers)
            self.assertEqual(self.seen()["state"], "silent", status)
            self.assertEqual(asked, ["/", "/"])  # a redirect is not followed
        self.witness(since="<script>", extra="x" * 100)
        self.assertEqual((self.seen()["state"], self.seen()["since"]), ("ok", None))

    def test_a_slow_witness_does_not_make_the_status_slow(self):
        self.witness(slow=6)
        began = time.monotonic()
        self.assertEqual(self.seen()["state"], "silent")
        self.assertLess(time.monotonic() - began, 4.5)

    def test_the_answer_is_kept_for_a_few_seconds_and_no_proxy_is_used(self):
        asked = self.witness()
        with mock.patch.dict(os.environ, http_proxy="http://192.0.2.1:9", HTTP_PROXY="http://192.0.2.1:9"):
            self.assertEqual([self.seen()["state"] for _ in range(3)], ["ok"] * 3)
        self.assertEqual(len(asked), 1)

    def test_a_wrong_setup_is_shown_and_breaks_nothing(self):
        for row in ("pi", {}, {"name": "Pi"}, {"name": "Pi", "address": "192.0.2.12"}, {"name": "Pi", "address": "192.0.2.12:0"},
                    {"name": "Pi", "address": "192.0.2.12:70000"}, {"name": "Pi", "address": "http://192.0.2.12:80"},
                    {"name": "x" * 41, "address": "192.0.2.12:80"}, {"name": "a\nb", "address": "192.0.2.12:80"},
                    {"name": "Pi", "address": "192.0.2.12:80", "path": "/x"}):
            self.write_config(reserve_witness=row)
            status = self.status()
            self.assertEqual((status["witness"]["state"], status["ready"]), ("config", False), row)
            self.assertNotIn("\n", status["witness"]["name"])
            self.assertEqual(len(status["items"]), 3)
        self.ok("apps", "standby", "start")


class TakeoverTest(Reserve):
    def test_everything_starts_in_order_and_is_remembered(self):
        self.assertEqual(self.ok("reserve", "takeover", env=WEB)["started"], True)
        got = self.status()
        self.assertEqual([(s["id"], s["state"]) for s in got["run"]["steps"]], [("main", "ok"), ("a-app", "ok"), ("vm.service", "ok"), ("b-app", "ok")])
        self.assertEqual((got["run"]["state"], got["run"]["by"], got["run"]["error"]), ("ok", "web", None))
        self.assertEqual([(h["what"], h["state"]) for h in got["history"]], [("takeover", "ok")])
        self.assertEqual([i["test"]["source"] for i in got["items"]], ["takeover"] * 3)
        self.assertEqual(self.running(), ["a-app", "b-app", "vm.service"])
        run = next(c for c in self.calls() if c[0] == "systemd-run" and "reserve" in c)
        self.assertEqual(run[-4:], [str(self.wrapper), "reserve", "run", "takeover"])

    def test_one_failure_does_not_stop_the_others(self):
        self.units(Fail=True)
        reply = self.ok("apps", "standby", "start")
        self.assertEqual((reply["done"], [f["id"] for f in reply["failed"]], reply["skipped"]), (["a-app", "b-app"], ["vm.service"], []))
        self.assertEqual(self.steps(), {"main": "ok", "a-app": "ok", "vm.service": "failed", "b-app": "ok"})
        run = self.status()["run"]
        self.assertEqual(run["state"], "failed")
        self.assertIn("2 af 3 kører.", run["error"])
        # Again: what runs is left alone, only the failed one is tried.
        self.set_unit("vm.service", Fail=False)
        before = len([c for c in self.calls() if c[:2] == ["docker", "start"]])
        self.assertEqual(self.ok("apps", "standby", "start")["done"], ["a-app", "vm.service", "b-app"])
        self.assertEqual(len([c for c in self.calls() if c[:2] == ["docker", "start"]]), before)
        self.assertEqual(self.status()["run"]["state"], "ok")

    def test_started_is_not_the_same_as_working(self):
        self.units(Dies=True)
        self.docker_state(crash=[self.container("b-app")["Image"]])
        failed = {f["id"]: f["error"] for f in self.ok("apps", "standby", "start")["failed"]}
        self.assertIn("stoppede igen", failed["vm.service"])
        self.assertIn("stoppede igen", failed["b-app"])
        self.units()
        self.rule("vm.service", ready_address=self.closed(), ready_seconds=1)
        self.assertIn("svarer ikke efter 1 sekunder", next(f["error"] for f in self.ok("apps", "standby", "start")["failed"] if f["id"] == "vm.service"))
        self.units()
        self.rule("vm.service", ready_address=self.listen()[1])
        self.assertIn("vm.service", self.ok("apps", "standby", "start")["done"])

    def test_a_oneshot_service_is_done_when_it_has_run(self):
        self.units(Type="oneshot")
        self.assertIn("vm.service", self.ok("apps", "standby", "start")["done"])

    def test_never_two_at_once(self):
        sock, address = self.listen()
        self.rule("a-app", main_address=address)
        self.rule("vm.service", main_address=address)
        starts = [("app", "start", "a-app"), ("app", "restart", "a-app"), ("docker", "start", "a-app"), ("service", "start", "vm.service"),
                  ("service", "restart", "vm.service")]
        for args in starts:
            self.refused(*args, contains="Der må aldrig køre to")
        for flag in ([], ["--uanset"]):
            reply = self.ok("apps", "standby", "start", *flag)
            self.assertEqual((reply["done"], [f["id"] for f in reply["failed"]]), (["b-app"], ["a-app", "vm.service"]))
        sock.close()
        for args in starts:  # the restarts also show that a running one is not checked against itself
            self.ok(*args)
        self.listen()
        # Data that never came is no better with --uanset.
        self.ok("apps", "standby", "stop")
        self.rule("a-app", copy_file=self.copy(ok_at=0))
        self.assertEqual([f["id"] for f in self.ok("apps", "standby", "start", "--uanset")["failed"]], ["a-app"])

    def test_a_running_thing_is_not_checked_against_itself(self):
        self.ok("apps", "standby", "start")
        self.rule("a-app", main_address=self.listen()[1])
        self.ok("app", "restart", "a-app")
        self.assertEqual(self.ok("apps", "standby", "start")["failed"], [])

    def test_main_server_coming_back_stops_the_row(self):
        # No clear word, or a router that blinks, is not an answer from the main server: the row goes on.
        for down, extra in ((False, {}), (None, {}), (False, {"alive": False})):
            back = down is False and not extra
            with self.subTest(down=down, **extra):
                self.main(True)
                self.units(Takes=1.2)
                self.background()
                self.ok("reserve", "takeover")
                self.until(lambda: self.steps()["vm.service"] == "running")
                self.main(down, **extra)
                self.until(lambda: self.status()["run"]["state"] != "running")
                got = self.status()
                self.assertEqual(self.steps(), {"main": "ok", "a-app": "ok", "vm.service": "ok", "b-app": "waiting" if back else "ok"})
                if back:
                    self.assertIn("svarer igen", got["run"]["error"])
                    self.assertIn("2 af 3", got["run"]["error"])
                self.assertEqual(got["danger"], back)
                self.assertEqual(self.container("b-app")["State"]["Running"], not back)
                self.ok("apps", "standby", "stop")

    def test_refused_unless_the_main_server_is_down(self):
        for down, text in ((False, "kører"), ("x", "ikke sikkert")):
            self.main(down)
            self.refused("reserve", "takeover", contains=text)
        self.assertIsNone(self.status()["run"])
        self.refused("reserve", "takeover", "--uanset", contains="Ukendt")
        self.refused("reserve", "run", "takeover", env=WEB, contains="ikke bestilt")
        self.assertEqual(self.running(), [])

    def test_two_at_a_time_give_one(self):
        self.units(Takes=1)
        self.background()
        replies = []
        threads = [threading.Thread(target=lambda: replies.append(self.run_helper("reserve", "takeover"))) for _ in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(r["ok"] for r in replies), [False, False, True], replies)
        self.until(lambda: self.status()["run"]["state"] == "ok")
        self.assertEqual(len(self.status()["history"]), 1)
        self.ok("apps", "standby", "stop")
        self.ok("reserve", "takeover")
        self.refused("app", "start", "b-app", contains="allerede i gang")
        self.refused("reserve", "takeover", contains="allerede i gang")
        self.until(lambda: self.status()["run"]["state"] == "ok")

    def test_a_run_that_ends_while_the_status_is_read_is_not_called_interrupted(self):
        path = pathlib.Path(self.patch["STATE"]) / "reserve.json"
        self.ok("apps", "standby", "start")
        ended = path.read_text()
        data = json.loads(ended)
        data["run"].update(state="running", finished=None)
        path.write_text(json.dumps(data))
        spec = importlib.util.spec_from_file_location("machine_root", helper_tests.SRC)
        root = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(root)
        root.STATE = self.patch["STATE"]

        def ends_now(record):
            path.write_text(ended)
            return False

        with mock.patch.object(root, "run_active", ends_now), mock.patch.object(root, "reserve_rows", return_value=[]):
            got = root.reserve_status({"main_down_file": ""}, [])
        self.assertEqual(got["run"]["state"], "ok")

    def test_a_run_that_died_is_shown_and_can_be_repeated(self):
        path = pathlib.Path(self.patch["STATE"]) / "reserve.json"
        self.ok("apps", "standby", "start")
        data = json.loads(path.read_text())
        data["run"].update(state="running", finished=None)
        path.write_text(json.dumps(data))
        got = self.status()["run"]
        self.assertEqual(got["state"], "interrupted")
        self.assertIn("afbrudt", got["error"])
        calls = len(self.unit_actions())
        self.ok("recover", "--boot")
        self.assertEqual(len(self.unit_actions()), calls)
        self.ok("reserve", "takeover")
        self.assertEqual([h["state"] for h in self.status()["history"]], ["ok", "interrupted", "ok"])

    def unit_actions(self):
        return [c for c in self.calls() if c[0] == "systemctl" and c[1] in ("start", "restart")]

    def test_damaged_record_and_long_history(self):
        path = pathlib.Path(self.patch["STATE"]) / "reserve.json"
        for body in ("{", "[]", '{"run": 3, "history": {}, "tests": {"a-app": 1}, "testing": []}'):
            path.write_text(body)
            self.assertEqual((self.status()["run"], self.status()["history"]), (None, []))
        path.write_text(json.dumps({"history": [{"what": "takeover", "state": "ok"}] * 20}))
        self.ok("apps", "standby", "start")
        self.assertEqual(len(self.status()["history"]), 20)


    def test_a_service_that_keeps_crashing_does_not_work(self):
        self.units(NRestarts=0, Crashing=True)
        self.assertIn("stoppede igen", self.ok("apps", "standby", "start")["failed"][0]["error"])

    def test_no_single_start_while_it_is_being_tested(self):
        self.rule("vm.service", test_unit="vm-test.service")
        self.set_unit("vm-test.service", ActiveState="activating")
        self.refused("service", "start", "vm.service", contains="ved at blive prøvet")

    def test_reserve_key_that_makes_no_sense_is_shown(self):
        for reserve, name in (([], "reserve (machine.json)"), ({"B-App": {}}, "B-App")):
            self.write_config(reserve=reserve)
            self.assertEqual(self.codes(name).get("config"), "block")
            self.assertFalse(self.status()["ready"])


class GivebackTest(Reserve):
    def setUp(self):
        super().setUp()
        self.ok("apps", "standby", "start")

    def test_reverse_order_and_slow_shutdown(self):
        self.set_unit("vm.service", Slow=4)
        for down, last in ((True, "waiting"), ("x", "waiting"), (False, "ok")):
            self.main(down)
            self.assertEqual(self.status()["danger"], down is False and bool(self.running()))
            self.ok("reserve", "giveback", env=WEB)
            got = self.status()
            self.assertEqual([(s["id"], s["state"]) for s in got["run"]["steps"]],
                             [("b-app", "ok"), ("vm.service", "ok"), ("a-app", "ok"), ("clear", "ok"), ("main", last)])
            self.assertEqual((got["run"]["state"], self.running(), got["danger"]), ("ok", [], False))
            self.main(True)
            self.set_unit("vm.service", Slow=4)
            self.ok("apps", "standby", "start")
        self.main(False)
        self.assertTrue(self.status()["danger"])

    def test_what_does_not_stop_keeps_the_way_closed(self):
        self.set_unit("vm.service", Slow=10**6)
        reply = self.ok("apps", "standby", "stop")
        self.assertEqual((reply["done"], [f["id"] for f in reply["failed"]]), (["b-app", "a-app"], ["vm.service"]))
        self.assertIn("må ikke starte sin egen endnu", reply["failed"][0]["error"])
        self.assertEqual(self.steps(), {"b-app": "ok", "vm.service": "failed", "a-app": "ok", "clear": "failed", "main": "waiting"})
        self.assertEqual(self.status()["run"]["state"], "failed")
        # It is still on its way down, so it does not count as taken over again either.
        self.assertIn("lukke ned", self.ok("apps", "standby", "start")["failed"][0]["error"])

    def test_stopping_a_single_service_does_not_wait(self):
        self.set_unit("vm.service", Slow=10**6)
        began = time.monotonic()
        self.ok("service", "stop", "vm.service")
        self.assertLess(time.monotonic() - began, 2)

    def test_handback_in_the_middle_of_a_takeover(self):
        self.ok("apps", "standby", "stop")
        self.rule("vm.service", ready_address=self.closed(), ready_seconds=60)
        self.background()
        for stop in (("reserve", "giveback"), ("apps", "standby", "stop")):
            with self.subTest(stop=stop):
                self.ok("reserve", "takeover")
                self.until(lambda: self.unit("vm.service") == "active")
                self.ok(*stop)
                self.until(lambda: self.status()["run"]["state"] == "ok" and self.status()["run"]["what"] == "giveback")
                self.assertEqual(self.running(), [])
                self.assertEqual([h["state"] for h in self.status()["history"]][:2], ["ok", "interrupted"])

    def test_handback_stops_a_takeover_from_the_command_line(self):
        self.ok("apps", "standby", "stop")
        self.rule("vm.service", ready_address=self.closed(), ready_seconds=60)
        for stop in (("reserve", "giveback"), ("apps", "standby", "stop")):
            with self.subTest(stop=stop):
                start = threading.Thread(target=subprocess.run, args=([str(self.wrapper), "apps", "standby", "start"],), kwargs={"stdout": subprocess.DEVNULL})
                start.start()
                self.until(lambda: self.unit("vm.service") == "active")
                self.ok(*stop)
                start.join(10)
                self.assertEqual((self.running(), self.status()["run"]["what"]), ([], "giveback"))

    def test_a_takeover_that_begins_after_the_handback_does_nothing(self):
        self.ok("apps", "standby", "stop")
        (self.fake / "systemd-run-delay").write_text("2")  # the unit is asked for, but does not exist yet
        start = threading.Thread(target=self.run_helper, args=("reserve", "takeover"))
        start.start()
        self.until(lambda: any(c[0] == "systemd-run" and c[-1] == "takeover" for c in self.calls()))
        self.assertEqual(self.ok("apps", "standby", "stop")["failed"], [])
        start.join(15)
        self.assertEqual(self.running(), [])

    def test_a_single_start_and_a_handback_do_not_pass_each_other(self):
        self.ok("apps", "standby", "stop")
        self.units(Takes=8)
        before = self.calls().count(["systemctl", "start", "vm.service"])
        start = threading.Thread(target=self.run_helper, args=("service", "start", "vm.service"))
        start.start()
        self.until(lambda: self.calls().count(["systemctl", "start", "vm.service"]) > before)
        self.refused("apps", "standby", "stop", contains="allerede i gang")
        start.join(15)
        self.ok("apps", "standby", "stop")
        self.assertEqual(self.running(), [])

    def test_a_service_without_a_clear_answer_is_not_stopped(self):
        self.set_unit("vm.service", LoadState="not-found")  # its file is gone, but it still runs
        self.assertEqual(self.ok("apps", "standby", "stop")["failed"], [])
        self.assertEqual(self.unit("vm.service"), "inactive")
        self.set_unit("vm.service", LoadState="loaded", ActiveState="active")
        systemctl = self.t / "bin" / "systemctl"
        systemctl.write_text("#!/bin/sh\nexit 1\n")
        self.assertEqual([f["id"] for f in self.ok("apps", "standby", "stop")["failed"]], ["vm.service"])
        item = self.item("vm.service")
        self.assertEqual((item["running"], item["state"]), (None, "unknown"))
        self.assertFalse(self.status()["ready"])

    def test_an_app_in_the_middle_of_an_update_is_not_stopped(self):
        jobs = pathlib.Path(self.patch["STATE"]) / "jobs"
        jid = "20260101-000000-abcdef"
        (jobs / f"{jid}.json").write_text(json.dumps({"id": jid, "app": "b-app", "what": "update", "state": "running", "phase": "swap", "was_running": True}))
        state = json.loads((self.fake / "docker.json").read_text())
        next(c for c in state["containers"] if c["Name"] == "/b-app")["Name"] = "/b-app_old"
        self.docker_state(state)
        with open(jobs.parent / "locks" / "b-app.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual([f["id"] for f in self.ok("apps", "standby", "stop")["failed"]], ["b-app"])
        self.assertEqual(self.steps()["clear"], "failed")

    def test_damaged_machine_json_is_not_a_green_light(self):
        path = pathlib.Path(self.patch["CONFIG"])
        path.write_text(path.read_text() + ",")
        self.assertEqual([f["id"] for f in self.ok("apps", "standby", "stop")["failed"]], ["machine.json"])
        self.assertEqual(self.unit("vm.service"), "active")
        self.refused("app", "start", "a-app", contains="machine.json kan ikke læses")

    def test_a_record_that_cannot_be_written_does_not_keep_it_running(self):
        record = pathlib.Path(self.patch["STATE"]) / "reserve.json"
        for stop in (("apps", "standby", "stop"), ("reserve", "giveback")):
            record.unlink(missing_ok=True) if not record.is_dir() else record.rmdir()
            self.ok("apps", "standby", "start")
            record.unlink()
            record.mkdir()
            self.ok(*stop)
            self.assertEqual(self.running(), [])

    def test_docker_that_does_not_answer_is_not_a_green_light(self):
        docker = self.t / "bin" / "docker"
        docker.write_text("#!/bin/sh\nexit 1\n")
        reply = self.ok("apps", "standby", "stop")
        self.assertEqual({f["id"] for f in reply["failed"]}, {"a-app", "b-app"})
        got = self.status()
        self.assertEqual([(i["running"], i["state"]) for i in got["items"]], [(None, "unknown"), (False, "inactive"), (None, "unknown")])
        self.assertFalse(got["ready"])
        self.assertEqual(self.codes("a-app")["unreadable"], "block")
        listed = self.ok("list")  # the page still gets the rest
        self.assertEqual((listed["docker"]["ok"], {a["state"] for a in listed["apps"]}), (False, {"unknown"}))
        plain = lambda items: [{**i, "free_gb": None} for i in items]  # the room on this computer's own disk changes meanwhile
        self.assertEqual(plain(listed["reserve"]["items"]), plain(got["items"]))
        self.assertEqual(self.unit("vm.service"), "inactive")


    def test_a_failed_inspect_is_not_a_stopped_app(self):
        self.docker_state(inspect_fail=1)  # once: a container was removed in between
        self.assertIs(self.item("a-app")["running"], True)
        self.docker_state(inspect_fail=1000)
        reply = self.ok("apps", "standby", "stop")
        self.assertEqual({f["id"] for f in reply["failed"]}, {"a-app", "b-app"})
        self.docker_state(inspect_fail=0)
        self.assertEqual(self.running(), ["a-app", "b-app"])


class HoldTest(Reserve):
    def test_only_while_something_runs(self):
        self.refused("reserve", "hold", contains="kører intet")
        self.assertIsNone(self.status()["hold"])
        self.ok("reserve", "unhold")
        self.refused("reserve", "hold", "x", contains="Ukendt")

    def test_the_main_server_cannot_stop_a_held_reserve(self):
        self.ok("apps", "standby", "start")
        self.main(False)
        self.assertTrue(self.status()["danger"])
        self.ok("reserve", "hold", env=WEB)
        got = self.status()
        self.assertEqual((got["danger"], got["hold"]["by"]), (False, "web"))
        before = (pathlib.Path(self.patch["STATE"]) / "reserve.json").read_text()
        reply = self.run_helper("apps", "standby", "stop", env=WEB)
        self.assertEqual({k: v for k, v in reply.items() if k != "error"}, {"ok": False, "hold": True, "done": [], "failed": []})
        self.assertIn("holdes i gang", reply["error"])
        self.assertEqual(self.running(), ["a-app", "b-app", "vm.service"])
        self.assertEqual((pathlib.Path(self.patch["STATE"]) / "reserve.json").read_text(), before)
        self.ok("recover", "--boot")
        self.assertIsNotNone(self.status()["hold"])
        self.ok("reserve", "unhold", env=WEB)
        self.assertEqual(self.ok("apps", "standby", "stop")["failed"], [])
        self.assertEqual(self.running(), [])

    def test_a_hold_with_nothing_to_hold_lets_the_main_server_in(self):
        self.ok("apps", "standby", "start")
        self.ok("reserve", "hold")
        state = self.state()  # Kiosk restarts, and nothing starts by itself
        for c in state["containers"]:
            c["State"].update(Status="exited", Running=False)
        self.docker_state(state)
        self.set_unit("vm.service", ActiveState="inactive")
        self.assertEqual(self.running(), [])
        docker = self.t / "bin" / "docker"
        real = docker.read_text()
        docker.write_text("#!/bin/sh\nexit 1\n")  # not up yet: what cannot be read may be running
        self.assertTrue(self.run_helper("apps", "standby", "stop")["hold"])
        self.assertIsNotNone(self.status()["hold"])
        docker.write_text(real)
        reply = self.ok("apps", "standby", "stop")
        self.assertEqual((reply["failed"], reply.get("hold")), ([], None))
        self.assertIsNone(self.status()["hold"])

    def test_a_held_reserve_does_not_stop_a_takeover_that_is_going_on(self):
        self.units(Takes=1.2)
        self.background()
        self.ok("reserve", "takeover")
        self.until(lambda: self.steps()["vm.service"] == "running")
        self.ok("reserve", "hold")
        self.assertTrue(self.run_helper("apps", "standby", "stop")["hold"])
        self.until(lambda: self.status()["run"]["state"] != "running")
        self.assertEqual(self.status()["run"]["state"], "ok")

    def test_the_pages_handback_works_and_lets_go(self):
        self.ok("apps", "standby", "start")
        self.ok("reserve", "hold")
        self.set_unit("vm.service", Slow=100000)
        self.ok("reserve", "giveback")
        self.assertIsNotNone(self.status()["hold"])  # something still runs
        self.set_unit("vm.service", Slow=1)
        self.ok("reserve", "giveback")
        got = self.status()
        self.assertEqual((got["run"]["state"], got["hold"], got["active"]), ("ok", None, None))


class RestartTest(Reserve):
    def test_a_restart_of_the_active_reserve_is_remembered_but_nothing_starts(self):
        (self.t / "boot_id").write_text("one\n")
        self.assertIsNone(self.status()["active"])
        self.ok("apps", "standby", "start")
        self.assertIs(self.status()["active"]["restarted"], False)
        (self.t / "boot_id").write_text("two\n")
        (self.t / "down.json").unlink()
        for app in ("a-app", "b-app"):
            self.ok("app", "stop", app)
        self.ok("recover", "--boot")
        self.assertEqual(self.running(), [])
        self.assertIs(self.status()["active"]["restarted"], True)
        self.main(True)
        self.assertEqual(self.running(), [])
        self.ok("apps", "standby", "start")
        self.assertIs(self.status()["active"]["restarted"], False)
        self.ok("apps", "standby", "stop")
        self.assertIsNone(self.status()["active"])


class DeadServicesTest(Reserve):
    """The main server answers, but nothing on it does."""

    def test_dead_services_are_told_after_a_while_and_unlock_nothing(self):
        self.rule("a-app", main_address=self.closed())
        self.main(False)
        path = pathlib.Path(self.patch["STATE"]) / "main-services.json"
        self.assertIsNone(self.status()["main"]["dead_since"])
        kept = json.loads(path.read_text())
        began = int(time.time()) - 400
        path.write_text(json.dumps({**kept, "at": time.time() - 100, "since": began}))
        self.assertEqual(self.status()["main"]["dead_since"], began)
        self.assertEqual(self.ok("list")["reserve"]["main"]["state"], "up")
        self.refused("reserve", "takeover", contains="kører")
        path.write_text(json.dumps({**kept, "at": time.time() - 1000, "since": began}))  # nobody looked for too long
        self.assertIsNone(self.status()["main"]["dead_since"])
        path.write_text(json.dumps({**kept, "at": time.time() - 100, "since": began}))
        self.main(True)  # really down: the next time starts from the beginning
        self.assertIsNone(self.status()["main"]["dead_since"])
        self.assertFalse(path.exists())

    def test_one_answer_is_enough(self):
        _, open_ = self.listen()
        self.rule("a-app", main_address=self.closed())
        self.rule("b-app", main_address=open_)
        self.main(False)
        self.status()
        self.assertIsNone(json.loads((pathlib.Path(self.patch["STATE"]) / "main-services.json").read_text())["since"])


class ServiceStatusTest(Reserve):
    def tell(self, body):
        path = self.t / "run" / "vm" / "status.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            path.unlink()
        path.write_text(body if isinstance(body, str) else json.dumps({"v": 1, "mqtt": "ok", "db": "ok", "text": "", **body}))
        return path

    def test_a_step_that_only_half_works_is_yellow(self):
        self.tell({"mqtt": "failed", "text": "Ingen\x07 Zigbee."})
        self.assertNotIn("service", self.codes("vm.service"))  # it does not run, so this is old
        self.assertEqual(self.ok("apps", "standby", "start")["failed"], [])
        got = self.status()
        self.assertEqual(self.steps(), {"main": "ok", "a-app": "ok", "vm.service": "warn", "b-app": "ok"})
        self.assertEqual(got["run"]["state"], "ok")
        item = self.item("vm.service")
        self.assertEqual((item["ready"], item["test"]["ok"]), (False, False))
        self.assertEqual(item["problems"], [{"level": "warn", "code": "service", "text": "VM kører, men ikke alt virker: Ingen  Zigbee."}])

    def test_what_it_says_is_not_trusted(self):
        self.ok("apps", "standby", "start")
        self.assertEqual(self.codes("vm.service"), {})
        for fine in ({}, {"db": "skipped"}):
            self.tell(fine)
            self.assertEqual(self.codes("vm.service"), {}, fine)
        self.tell({"db": "failed"})
        self.assertIn("Databasen", self.item("vm.service")["problems"][0]["text"])
        path = None
        for bad in ("", "[]", "SECRET", {"v": 2}, {"v": True}, {"mqtt": "SECRET"}, {"mqtt": ["ok"]}, {"db": None}, {"text": "x" * 5000}):
            path = self.tell(bad)
            text = self.item("vm.service")["problems"][0]["text"]
            self.assertIn("kan ikke læses", text, bad)
            self.assertNotIn("SECRET", text)
        path.unlink()
        path.symlink_to(self.t / "down.json")
        self.assertIn("kan ikke læses", self.item("vm.service")["problems"][0]["text"])


class TestTest(Reserve):
    def setUp(self):
        super().setUp()
        self.rule("vm.service", test_unit="vm-test.service")

    def test_result_is_kept(self):
        self.main(False)  # a test never needs the main server to be down
        self.assertTrue(self.item("vm.service")["can_test"])
        self.ok("reserve", "test", "vm.service")
        self.assertEqual({k: self.item("vm.service")["test"][k] for k in ("ok", "source")}, {"ok": True, "source": "test"})
        self.assertEqual(self.codes("vm.service"), {})
        self.set_unit("vm-test.service", Fail=True)
        self.ok("reserve", "test", "vm.service")
        self.assertEqual(self.codes("vm.service"), {"test_failed": "warn"})
        self.assertIsNone(self.status()["testing"])
        self.ok("log", "service", "vm-test.service")

    def test_a_test_only_counts_for_the_same_program(self):
        program, tester = self.t / "outside" / "vm", self.t / "outside" / "vm-test"
        for path, unit in ((program, "vm.service"), (tester, "vm-test.service")):
            path.write_text("one")
            self.set_unit(unit, ExecStart=f"{{ path={path} ; argv[]={path} run ; ignore_errors=no }}")
        expired = lambda: self.item("vm.service")["test"]["expired"]
        for path in (program, tester):
            self.ok("reserve", "test", "vm.service")
            self.assertFalse(expired())
            path.write_text("two")
            self.assertTrue(expired())
            self.assertEqual([p["text"] for p in self.item("vm.service")["problems"]], ["Programmet er ændret siden sidste prøve."])
        record = pathlib.Path(self.patch["STATE"]) / "reserve.json"
        data = json.loads(record.read_text())
        data["tests"]["vm.service"].pop("programs")  # from before the checksum was kept
        record.write_text(json.dumps(data))
        self.assertTrue(expired())

    def test_refused(self):
        self.refused("reserve", "test", "a-app", contains="kan ikke prøves herfra")
        self.refused("reserve", "test", "vm-test.service", contains="kan ikke prøves herfra")
        self.refused("reserve", "test", "--x", contains="Ukendt")
        self.ok("service", "start", "vm.service")
        self.refused("reserve", "test", "vm.service", contains="når den er stoppet")
        self.ok("service", "stop", "vm.service")
        self.set_unit("vm-test.service", Type="simple")
        self.refused("reserve", "test", "vm.service", contains="oneshot")

    def test_a_takeover_does_not_wait_for_a_test(self):
        self.set_unit("vm-test.service", Takes=20)  # the takeover ends it long before that
        self.background()
        self.ok("reserve", "test", "vm.service")
        self.until(lambda: any(c[:3] == ["systemctl", "restart", "vm-test.service"] for c in self.calls()))
        self.assertEqual(self.status()["testing"], "vm.service")
        self.refused("reserve", "test", "vm.service", contains="allerede en prøve")
        self.set_unit("vm-test.service", ActiveState="activating")
        self.ok("reserve", "takeover")
        self.until(lambda: self.status()["run"]["state"] == "ok")
        self.assertIn(["systemctl", "stop", "vm-test.service"], self.calls())


class SensorTest(unittest.TestCase):
    """mqtt-stats.sh turns the helper's answer into one sensor, and silence into "unknown"."""

    def setUp(self):
        import test_mqtt_stats
        self.stats = test_mqtt_stats.MqttStatsTests()
        self.stats.setUp()
        self.addCleanup(self.stats.doCleanups)
        self.stats.conf.write_text(self.stats.conf.read_text() + 'KIOSK_ID="k1"\n')
        self.stats.stub("sudo", 'shift; exec "$@"')
        self.stats.stub("timeout", 'shift; exec "$@"')
        self.mark = self.stats.kiosk / "reserve_sensor"
        discovery = self.stats.kiosk / "mqtt-discovery.sh"
        discovery.write_text(f'#!/bin/sh\necho x >> "{self.stats.home}/discovery"\n')
        discovery.chmod(0o755)

    def sensor(self, reply):
        self.stats.stub("helper", f"cat <<'EOF'\n{reply}\nEOF")
        self.stats.pubs.unlink(missing_ok=True)
        (self.stats.home / "n").unlink(missing_ok=True)
        with mock.patch.dict(os.environ, MACHINE_HELPER=str(self.stats.bin / "helper")):
            _, lines = self.stats.run_stats()
        self.removed = "homeassistant/binary_sensor/k1/reserve/config " in lines
        return [json.loads(v) for v in self.stats.values(lines, "kiosk/test/reserve/status")]

    def test_states(self):
        def real(scene):
            state = fake_machine.demo_state(scene)
            fake_machine.reserve_tick(state)
            return json.dumps({"ok": True, **state["list"]["reserve"]})
        old = '{"ok": false, "error": "Ukendt handling"}'
        self.assertEqual(self.sensor(old), [])  # no reserve known here, so no sensor
        self.assertEqual(self.sensor(real("ingenreserve")), [])
        self.assertFalse(self.mark.exists() or (self.stats.home / "discovery").exists())
        self.assertEqual(self.sensor(real("klar")), [{"state": "OFF", "text": ""}])
        self.assertEqual((self.stats.home / "discovery").read_text(), "x\n")
        got = self.sensor(real("ikkeklar"))[0]
        self.assertEqual(got["state"], "ON")
        self.assertIn("Zigbee: Der er ingen brugbar kopi", got["text"])
        self.assertNotIn("Aldrig prøvet", got["text"])
        self.assertIn("Stop reserven nu", self.sensor(real("fare"))[0]["text"])
        self.assertEqual(self.sensor(real("dommertavs")), [{"state": "ON", "text": "Raspberry Pi svarer ikke, så den holder måske ikke øje."}])
        for silence in ("", "garbage", old):
            self.assertEqual(self.sensor(silence)[0]["state"], "None")
        self.assertEqual(self.sensor(real("ingenreserve")), [])
        self.assertTrue(self.removed)
        self.assertFalse(self.mark.exists())


class PageTest(unittest.TestCase):
    """What the web page may ask for, and that the fake answers like the real helper."""

    def test_only_fixed_words_reach_the_helper(self):
        with mock.patch.object(machine, "helper", return_value={"ok": True}) as called:
            ask = lambda **req: machine.api_action(json.dumps({"do": "reserve", **req}))[1]
            self.assertEqual([ask(verb="takeover"), ask(verb="giveback"), ask(verb="test", name="vm.service"), ask(verb="test", name="app-1"),
                              ask(verb="hold"), ask(verb="unhold")], [200] * 6)
            self.assertEqual([c.args[0] for c in called.call_args_list],
                             [["reserve", "takeover"], ["reserve", "giveback"], ["reserve", "test", "vm.service"], ["reserve", "test", "app-1"],
                              ["reserve", "hold"], ["reserve", "unhold"]])
            called.reset_mock()
            for bad in (dict(verb="run"), dict(verb="takeover --uanset"), dict(verb="test"), dict(verb="test", name="--x"), dict(verb="test", name="a b"), {}):
                self.assertEqual(ask(**bad), 400, bad)
            called.assert_not_called()
            self.assertEqual(machine.api_get("/api/server/reserve", {})[1], 200)
            called.assert_called_once_with(["reserve", "status"])


class FakeTest(Reserve):
    def shape(self, value):
        return {k: self.shape(v) for k, v in value.items()} if isinstance(value, dict) else None

    def test_the_fake_has_the_same_fields(self):
        self.rule("vm.service", copy_file=self.copy(image="nginx:1"), test_unit="vm-test.service")
        self.ok("apps", "standby", "start")
        real = self.status()
        state = fake_machine.demo_state("nede")
        fake_machine.reserve_action(["takeover"], state)
        fake_machine.reserve_tick(state, time.time() + 20)
        fake = state["list"]["reserve"]
        self.assertEqual(set(real) - {"ok"}, set(fake))
        self.assertEqual((set(real["main"]), set(real["run"]), set(real["run"]["steps"][0]), set(real["history"][0])),
                         (set(fake["main"]), set(fake["run"]), set(fake["run"]["steps"][0]), set(fake["history"][0])))
        self.assertEqual(set(real["items"][1]), set(fake["items"][2]))
        self.assertEqual(set(real["items"][1]["test"]), set(fake["items"][2]["test"]))
        self.assertEqual(set(real["items"][1]["copy"]), set(fake["items"][2]["copy"]))

    def test_every_scene_can_be_shown(self):
        for scene in fake_machine.SCENES:
            state = fake_machine.demo_state(scene)
            fake_machine.reserve_tick(state)
            json.dumps(state)
        self.assertEqual(state["list"]["version"], machine.HELPER_VERSION)


if __name__ == "__main__":
    unittest.main()
