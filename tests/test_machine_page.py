import http.client
import importlib.util
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
FAKE = ROOT / "tests" / "fake_machine.py"
sys.path.insert(0, str(ROOT / "webui"))
sys.path.insert(0, str(ROOT / "tests"))
SPEC = importlib.util.spec_from_file_location("warden_server_machine", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
MACHINE = SERVER.machine
import fake_machine  # noqa: E402


class FakeMachine(unittest.TestCase):
    """Points machine.py at tests/fake_machine.py instead of sudo and the real helper."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.state_path, self.calls_path = root / "state.json", root / "calls.jsonl"
        self.state = fake_machine.demo_state()
        self.write_state()
        (root / "machine.json").write_text(json.dumps({"user_services": [
            {"unit": "kiosk-chrome.service", "name": "Browser"}, {"unit": "kiosk-webui.service", "name": "Warden", "stop": True},
            {"unit": "kiosk-health.service", "name": "Health", "stop": True}, {"unit": "bad unit", "name": "x"}]}))
        self._saved = {k: getattr(MACHINE, k) for k in ("HELPER", "SUDO", "CONFIG", "SYSTEMCTL_USER", "JOURNALCTL_USER")}
        self._env = {k: os.environ.get(k) for k in ("FAKE_MACHINE_STATE", "FAKE_MACHINE_CALLS")}
        os.environ["FAKE_MACHINE_STATE"], os.environ["FAKE_MACHINE_CALLS"] = str(self.state_path), str(self.calls_path)
        me = [sys.executable, str(FAKE)]
        MACHINE.HELPER, MACHINE.SUDO, MACHINE.CONFIG = str(FAKE), [sys.executable], str(root / "machine.json")
        MACHINE.SYSTEMCTL_USER, MACHINE.JOURNALCTL_USER = me + ["systemctl-user"], me + ["journal"]

    def tearDown(self):
        for key, value in self._saved.items():
            setattr(MACHINE, key, value)
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def write_state(self):
        self.state_path.write_text(json.dumps(self.state))

    def calls(self, kind="helper"):
        if not self.calls_path.exists():
            return []
        rows = [json.loads(line) for line in self.calls_path.read_text().splitlines()]
        return [r for r in rows if r["kind"] == kind]

    def action(self, **body):
        return MACHINE.api_action(json.dumps(body))


class HelperAndOverviewTest(FakeMachine):
    def test_services_get_the_web_port_root_gave_them(self):
        pathlib.Path(MACHINE.CONFIG).write_text(json.dumps({
            "services": [{"unit": "tailscaled.service", "web_port": 81}, {"unit": "cups.service", "web_port": "80/evil"}, "x"],
            "user_services": [{"unit": "kiosk-chrome.service", "web_port": True}, {"unit": "kiosk-webui.service", "web_port": 8080}]}))
        reply = MACHINE.overview()
        found = {s["unit"]: s["web_port"] for s in reply["services"] + reply["user_services"]}
        self.assertEqual({u: p for u, p in found.items() if p}, {"tailscaled.service": 81, "kiosk-webui.service": 8080})
        self.assertIn("cups.service", found)

    def test_missing_helper_shows_the_setup_command(self):
        MACHINE.HELPER = str(pathlib.Path(self.tmp.name) / "nope")
        reply = MACHINE.overview()
        self.assertEqual((reply["ok"], reply["reason"], reply["setup"]), (False, "missing", "sudo ~/kiosk/setup-machine.sh"))
        self.assertIn("kiosk-chrome.service", [s["unit"] for s in reply["user_services"]])  # those need no root helper

    def old_helper(self, version=MACHINE.OLDEST_HELPER, **refuse):
        self.state["list"]["version"] = version
        self.state["refuse"] = refuse
        self.write_state()
        (pathlib.Path(self.tmp.name) / "version").write_text("1.2.3\n")
        self.addCleanup(setattr, MACHINE, "VERSION_FILE", MACHINE.VERSION_FILE)
        MACHINE.VERSION_FILE = str(pathlib.Path(self.tmp.name) / "version")

    def updates(self):
        return [c["args"] for c in self.calls() if c["args"][0] == "update"]

    def test_old_helper_keeps_working_and_is_never_updated_by_itself(self):
        self.old_helper()
        reply = MACHINE.overview()
        self.assertEqual((reply["ok"], reply["helper_old"]), (True, True))
        self.assertTrue(reply["apps"])
        self.assertTrue(MACHINE.api_get("/api/server/reserve", {})[0]["ok"])
        self.assertEqual(self.updates(), [])
        self.old_helper(version=MACHINE.HELPER_VERSION)
        self.assertFalse(MACHINE.overview()["helper_old"])

    def test_a_helper_from_before_the_reserve_asks_for_the_setup_command(self):
        self.old_helper(version=MACHINE.OLDEST_HELPER - 1)
        reply = MACHINE.overview()
        self.assertEqual((reply["ok"], reply["reason"], reply["setup"]), (False, "old", MACHINE.SETUP_COMMAND))
        self.assertEqual(self.updates(), [])

    def test_the_click_updates_the_helper_to_the_installed_version(self):
        self.old_helper()
        self.assertTrue(MACHINE.update_helper()["ok"])
        self.assertEqual(self.updates(), [["update", "1.2.3"]])
        self.assertFalse(MACHINE.overview()["helper_old"])

    def test_a_failed_or_impossible_helper_update_says_so(self):
        self.old_helper(**{"update 1.2.3": "Den nye serverdel kunne ikke hentes"})
        self.assertEqual(MACHINE.update_helper()["error"], "Den nye serverdel kunne ikke hentes")
        self.old_helper(**{"update 1.2.3": "Ukendt handling"})
        self.assertIn(MACHINE.SETUP_COMMAND, MACHINE.update_helper()["error"])
        for content in (b"1.\x003", b"\xff\xfe"):
            pathlib.Path(MACHINE.VERSION_FILE).write_bytes(content)
            self.assertFalse(MACHINE.update_helper()["ok"])
        self.assertEqual(len(self.updates()), 2)

    def test_waiting_is_read_from_the_installed_helper(self):
        helper = pathlib.Path(self.tmp.name) / "helper"
        MACHINE.HELPER = str(helper)
        self.assertFalse(MACHINE.helper_waiting())  # not set up
        for version, waiting in ((MACHINE.HELPER_VERSION - 1, True), (MACHINE.HELPER_VERSION, False)):
            helper.write_text(f"#!/usr/bin/python3\nHELPER_VERSION = {version}\n")
            self.assertEqual(MACHINE.helper_waiting(), waiting)

    def test_overview_adds_user_services_and_disk_in_bytes(self):
        reply = MACHINE.overview()
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["disk"]["total"], 240e9)
        self.assertEqual(reply["disk"]["min_free"], 5e9)
        units = {r["unit"]: r for r in reply["user_services"]}
        self.assertEqual(set(units), {"kiosk-chrome.service", "kiosk-webui.service", "kiosk-health.service"})
        self.assertEqual(units["kiosk-health.service"]["active"], "failed")
        self.assertFalse(units["kiosk-webui.service"]["stop"], "the web UI itself can never be stopped")
        self.assertEqual(self.calls()[0]["args"], ["list"])

    def test_helper_refusal_and_garbage_become_plain_errors(self):
        self.state["refuse"] = {"list": "Docker svarer ikke"}
        self.write_state()
        reply = MACHINE.overview()
        self.assertEqual((reply["ok"], reply["error"]), (False, "Docker svarer ikke"))
        MACHINE.HELPER = "/bin/echo"
        MACHINE.SUDO = []
        self.assertFalse(MACHINE.helper(["list"])["ok"])


class ActionTest(FakeMachine):
    def test_install_sends_the_description_on_stdin(self):
        spec = {"id": "mosquitto", "name": "Mosquitto", "catalog": "mosquitto", "ports": [{"host": 1883, "container": 1883, "proto": "tcp"}]}
        reply, status = self.action(do="app", verb="install", spec=spec)
        self.assertEqual((status, reply), (200, {"ok": True, "job": "j-install"}))
        self.assertEqual(self.calls()[-1], {"kind": "helper", "args": ["app", "install"], "stdin": spec})

    def test_edit_restore_and_simple_verbs_reach_the_helper(self):
        self.action(do="app", verb="edit", name="zigbee2mqtt", spec={"id": "zigbee2mqtt", "env": {"PW": None}})
        self.action(do="app", verb="restore", name="mosquitto", file="20261225-0300.tar.gz")
        self.action(do="docker", verb="restart", name="whoami")
        self.action(do="docker", verb="autostart", name="whoami")
        self.action(do="docker", verb="manual", name="whoami")
        self.action(do="service", verb="restart", name="docker.service")
        self.action(do="standby", verb="overtag")
        self.action(do="data", verb="delete", name="grafana-20261201-1200")
        self.action(do="data", verb="restore", name="grafana-20261201-1200", app="grafana")
        self.action(do="images", verb="clean")
        self.assertEqual([c["args"] for c in self.calls()], [
            ["app", "edit", "zigbee2mqtt"], ["app", "restore", "mosquitto", "20261225-0300.tar.gz"], ["docker", "restart", "whoami"],
            ["docker", "autostart", "whoami"], ["docker", "manual", "whoami"],
            ["service", "restart", "docker.service"], ["standby", "overtag"], ["data", "delete", "grafana-20261201-1200"],
            ["data", "restore", "grafana-20261201-1200", "grafana"], ["images", "clean"]])
        self.assertEqual(self.calls()[0]["stdin"], {"id": "zigbee2mqtt", "env": {"PW": None}})

    def test_bad_input_never_reaches_the_helper(self):
        bad = [dict(do="docker", verb="rm", name="whoami"), dict(do="docker", verb="stop", name="--privileged"),
               dict(do="app", verb="install"), dict(do="app", verb="install", spec=[1]), dict(do="app", verb="start", name="Bad_Id"),
               dict(do="app", verb="restore", name="mosquitto", file="../../etc/shadow"), dict(do="app", verb="exec", name="mosquitto"),
               dict(do="service", verb="stop", name="sshd"), dict(do="standby", verb="kill"), dict(do="shell", verb="run"),
               dict(do="data", verb="restore", name="grafana-20261201-1200"), dict(do="data", verb="restore", name="x", app="--x")]
        for body in bad:
            reply, status = self.action(**body)
            self.assertFalse(reply["ok"], body)
            self.assertGreaterEqual(status, 400, body)
        self.assertEqual(MACHINE.api_action("not json")[1], 400)
        self.assertEqual(MACHINE.api_action("x" * (MACHINE.MAX_SPEC + 1))[1], 413)
        self.assertEqual(self.calls(), [])

    def test_user_services_only_from_the_list_and_never_stop_the_web_ui(self):
        self.assertTrue(self.action(do="user_service", verb="restart", name="kiosk-chrome.service")[0]["ok"])
        self.assertEqual(self.action(do="user_service", verb="stop", name="kiosk-webui.service")[0]["ok"], False)
        self.assertEqual(self.action(do="user_service", verb="stop", name="kiosk-chrome.service")[0]["ok"], False)
        self.assertEqual(self.action(do="user_service", verb="start", name="ssh.service")[0]["ok"], False)
        self.assertTrue(self.action(do="user_service", verb="stop", name="kiosk-health.service")[0]["ok"])
        self.assertTrue(self.action(do="user_service", verb="restart", name="kiosk-webui.service")[0]["ok"])
        self.assertEqual([c["args"] for c in self.calls("systemctl")], [
            ["restart", "kiosk-chrome.service"], ["stop", "kiosk-health.service"], ["restart", "--no-block", "kiosk-webui.service"]])

    def test_get_endpoints(self):
        self.assertEqual(MACHINE.api_get("/api/server/app", {"id": ["zigbee2mqtt"]})[0]["app"]["env"]["ZIGBEE2MQTT_CONFIG_MQTT_PASSWORD"], None)
        self.assertEqual(MACHINE.api_get("/api/server/app", {"id": ["../x"]})[1], 400)
        self.assertEqual(MACHINE.api_get("/api/server/log", {"kind": ["docker"], "name": ["-f"]})[1], 400)
        self.assertEqual(MACHINE.api_get("/api/server/log", {"kind": ["user_service"], "name": ["ssh.service"]})[0]["ok"], False)
        self.assertIn("kiosk started", MACHINE.api_get("/api/server/log", {"kind": ["user_service"], "name": ["kiosk-chrome.service"]})[0]["log"])
        self.assertEqual(MACHINE.api_get("/api/server/backups", {"id": ["mosquitto"]})[0]["backups"][0]["file"], "20261225-0300.tar.gz")
        self.assertEqual(MACHINE.api_get("/api/server/nope", {})[1], 404)
        self.assertEqual([c["args"] for c in self.calls()], [["app", "get", "zigbee2mqtt"], ["app", "backups", "mosquitto"]])


class WebTest(FakeMachine):
    """The hooks in server.py: menu, page, login, CSRF and the JSON routes."""

    def setUp(self):
        super().setUp()
        root = pathlib.Path(self.tmp.name) / "kiosk"
        root.mkdir()
        self._paths = (SERVER.KIOSK_DIR, SERVER.CONF_PATH)
        SERVER.KIOSK_DIR, SERVER.CONF_PATH = str(root), str(root / "kiosk.conf")
        self.conf = SERVER.read_conf()
        self.conf.update(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=SERVER.hash_password("test1234"), UI_LANGUAGE="da")
        SERVER.write_conf(self.conf)
        self.conf = SERVER.read_conf()
        self.token = SERVER.create_session(self.conf)
        self.httpd = SERVER.ThreadingHTTPServer(("127.0.0.1", 0), SERVER.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        SERVER.KIOSK_DIR, SERVER.CONF_PATH = self._paths
        super().tearDown()

    def request(self, method, path, body=None, headers=None, login=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
        head = dict(headers or {})
        if login:
            head["Cookie"] = f"{SERVER.SESSION_COOKIE}={self.token}"
        conn.request(method, path, body=body, headers=head)
        reply = conn.getresponse()
        data = reply.read().decode()
        conn.close()
        return reply.status, data

    def test_page_menu_and_json(self):
        for path, mark in (("/store", 'id="apRows"'), ("/reserve", 'id="rsVerdict"'), ("/machine", 'id="srv-services"')):
            status, page = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(mark, page)
            self.assertIn(f'href="{path}"', page)
        for old in ("/apps", "/server"):  # the old addresses lead to "Mine apps" in the store
            conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=20)
            conn.request("GET", old, headers={"Cookie": f"{SERVER.SESSION_COOKIE}={self.token}"})
            reply = conn.getresponse()
            self.assertEqual((reply.status, reply.getheader("Location")), (303, "/store?tab=mine"), old)
            conn.close()
        status, data = self.request("GET", "/api/server")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["apps"][0]["id"], "mosquitto")

    def test_updates_page_says_the_helper_waits_and_updates_it_on_a_click(self):
        saved = MACHINE.helper_waiting, MACHINE.update_helper, SERVER.check_latest_version
        self.addCleanup(lambda: (setattr(MACHINE, "helper_waiting", saved[0]), setattr(MACHINE, "update_helper", saved[1]),
                                 setattr(SERVER, "check_latest_version", saved[2])))
        SERVER.check_latest_version = lambda: {}
        clicks = []
        MACHINE.helper_waiting = lambda: True
        MACHINE.update_helper = lambda: clicks.append(1) or {"ok": True}
        page = self.request("GET", "/updates")[1]
        self.assertIn("Serverdelen venter på en opdatering", page)
        self.assertIn('action="/helper-update"', page)
        self.assertIn("The server part is waiting for an update", SERVER.localize_html(page, "en"))
        head = {"Content-Type": "application/x-www-form-urlencoded", "X-Warden-Json": "1"}
        self.assertEqual(self.request("POST", "/helper-update", "", head)[0], 403)  # no CSRF token
        self.assertEqual(clicks, [])
        head["X-Warden-CSRF"] = SERVER.csrf_token(self.token, self.conf)
        reply = json.loads(self.request("POST", "/helper-update", "", head)[1])
        self.assertEqual((reply["ok"], clicks), (True, [1]))
        MACHINE.helper_waiting = lambda: False
        self.assertNotIn('action="/helper-update"', self.request("GET", "/updates")[1])

    def test_hold_and_unhold_reach_the_helper(self):
        for verb in ("hold", "unhold"):
            MACHINE.api_action(json.dumps({"do": "reserve", "verb": verb}))
            self.assertIn(["reserve", verb], [c["args"] for c in self.calls()])

    def test_login_and_csrf_are_required(self):
        self.assertNotEqual(self.request("GET", "/api/server", login=False)[0], 200)
        body = json.dumps({"do": "images", "verb": "clean"})
        self.assertEqual(self.request("POST", "/api/server/action", body, {"Content-Type": "application/json"})[0], 403)
        self.assertEqual(self.calls(), [])
        csrf = SERVER.csrf_token(self.token, self.conf)
        status, data = self.request("POST", "/api/server/action", body, {"Content-Type": "application/json", "X-Warden-CSRF": csrf})
        self.assertEqual((status, json.loads(data)), (200, {"ok": True}))
        self.assertEqual(self.calls()[-1]["args"], ["images", "clean"])

    def test_english_page(self):
        self.conf["UI_LANGUAGE"] = "en"
        SERVER.write_conf(self.conf)
        page = self.request("GET", "/store?tab=mine")[1]
        self.assertIn("Fetching apps…", page)
        self.assertIn('<html lang="en">', page)
        self.assertIn("Restart machine", self.request("GET", "/machine")[1])


class AssetsTest(unittest.TestCase):
    def test_nav_has_the_server_pages(self):
        paths = [page["path"] for page in SERVER.ui_shell.PAGES]
        for path in ("/store", "/reserve", "/machine"):
            self.assertIn(path, paths)
        self.assertNotIn("/apps", paths)

    def test_machine_text_is_never_html(self):
        for path, (_, body) in SERVER.STATIC_ASSETS.items():
            if not path.endswith(".js"):
                continue
            code = body.decode()
            for line in re.findall(r".*innerHTML.*", code):
                # Only the fixed icon shapes and the server-made (escaped) charts are HTML.
                self.assertRegex(line, r"BUILD\.icons\[name\]|^\s*unsync\(\); body\.innerHTML = text;", f"{path}: {line.strip()[:120]}")
            self.assertEqual(re.findall(r"insertAdjacentHTML\('\w+', (?!'<svg [^']*'\))", code), [], path)  # fixed shapes only
            for risky in ("outerHTML=", "outerHTML =", "document.write", "eval(", "new Function"):
                self.assertNotIn(risky, code, path)


class AppsPageTest(unittest.TestCase):
    """The apps live on the page "Butik" now; page_apps is the part of its script that handles single apps."""

    JS = SERVER.ui_shell.page_for("/store")["module"].JS
    EN = SERVER.ui_shell.page_for("/store")["module"].EN

    def test_machine_text_is_never_html(self):
        for risky in ("innerHTML", "insertAdjacentHTML", "outerHTML=", "outerHTML =", "document.write", "eval(", "new Function"):
            self.assertNotIn(risky, self.JS)

    def test_every_word_the_page_can_show_has_english(self):
        # also the words that reach t() through a variable: state words, filter names and modes
        literals = set(re.findall(r"'((?:[^'\\\n]|\\.)*)'", self.JS))
        words = {s for s in literals if re.search(r"[æøåÆØÅ]", s) and " " in s and not s.startswith(("/", "["))}
        words |= set(re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", self.JS))
        words |= set(re.findall(r"\['(?:ok|warn|bad|off|unk|act)','([^']+)'\]", self.JS))
        words |= set(re.findall(r"\['(?:all|run|stop|reserve|always|manual|standby)','([^']+)'", self.JS))
        known = {**SERVER.ui_shell.ui_base.EN, **self.EN}
        self.assertEqual(sorted(words - set(known)), [])


if __name__ == "__main__":
    unittest.main()
