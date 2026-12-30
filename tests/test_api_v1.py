"""/api/v1 and the settings page's addresses, over real HTTP against a pretend machine."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fake_keys  # noqa: E402
from fake_keys import apiweb, server  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.web = fake_keys.Web(self)
        self.machine = self.web.machine

    def get(self, path, level="read", key=None):
        return self.web.request("GET", path, key or self.web.key(level))

    def post(self, path, level="manage", key=None):
        return self.web.request("POST", path, key or self.web.key(level))


class Keys(Base):
    def test_no_key_wrong_key_and_cookie_only(self):
        cookie, csrf = self.web.login()
        for headers in ({}, {"Cookie": cookie, "X-Warden-CSRF": csrf}, {"Authorization": "Basic abc"},
                        {"Authorization": "Bearer kw_" + "a" * 43}):
            for path in ("/api/v1", "/api/v1/status", "/mcp"):
                status, answer_headers, body = self.web.request("POST" if path == "/mcp" else "GET", path, headers=headers)
                self.assertEqual(status, 401, (path, headers))
                self.assertIn("Bearer", answer_headers["WWW-Authenticate"])
                self.assertNotIn("Set-Cookie", answer_headers)
        self.assertEqual(self.machine.calls, [])

    def test_key_in_the_address_is_not_a_key(self):
        key = self.web.key()
        for path in (f"/api/v1/status?key={key}", f"/api/v1/status?access_token={key}"):
            self.assertEqual(self.web.request("GET", path)[0], 401)

    def test_origin(self):
        key, host = self.web.key(), f"127.0.0.1:{self.web.port}"
        for origin, expected in ((f"http://{host}", 200), ("http://evil.example", 403), ("null", 403),
                                 ("http://127.0.0.1:1", 403), ("ftp://" + host, 403)):
            status = self.web.request("GET", "/api/v1", key, headers={"Origin": origin})[0]
            self.assertEqual(status, expected, origin)
        # a web site that points its own name at this machine
        self.assertFalse(apiweb.origin_ok("http://evil.example:8080", "evil.example:8080"))
        for name in ("kiosk", "kiosk.home", "kiosk.local", "192.168.1.5", "[::1]"):
            self.assertTrue(apiweb.origin_ok(f"http://{name}:8080", f"{name}:8080"), name)

    def test_too_many_wrong_keys_make_the_address_wait(self):
        key = self.web.key()
        for _ in range(20):
            self.assertEqual(self.web.request("GET", "/api/v1", "kw_" + "b" * 43)[0], 401)
        status, headers, _ = self.web.request("GET", "/api/v1", key)
        self.assertEqual(status, 429)
        self.assertGreater(int(headers["Retry-After"]), 0)
        denied = [r for r in self.web.keys.audit() if r["what"] == "denied"]
        self.assertEqual([(r["result"], r["count"]) for r in denied], [("bad_key", 20)])

    def test_rate_limits_per_key(self):
        key = self.web.key("manage")
        for _ in range(10):
            self.assertEqual(self.post("/api/v1/apps/demo/restart", key=key)[0], 200)
        self.assertEqual(self.post("/api/v1/apps/demo/restart", key=key)[0], 429)
        self.assertEqual(len(self.machine.changes()), 10)
        for _ in range(200):
            status = self.get("/api/v1", key=key)[0]
            if status == 429:
                break
        self.assertEqual(status, 429)
        self.assertEqual(self.get("/api/v1")[0], 200)  # another key is not held back

    def test_revoked_expired_and_no_password(self):
        row, key = self.web.keys.create("x", "read", 0)
        self.assertEqual(self.get("/api/v1", key=key)[0], 200)
        self.web.keys.revoke(row["id"])
        self.assertEqual(self.get("/api/v1", key=key)[0], 401)
        key = self.web.key()
        self.web.conf["WEBUI_PASSWORD_HASH"] = ""
        self.assertEqual(self.get("/api/v1", key=key)[0], 401)

    def test_too_large_and_oauth_and_other_methods(self):
        key = self.web.key("manage")
        status = self.web.request("POST", "/api/v1/apps/demo/restart", key, headers={"Content-Length": "999999"})[0]
        self.assertEqual(status, 413)
        self.assertEqual(self.web.request("GET", "/.well-known/oauth-protected-resource")[0], 404)
        self.assertEqual(self.web.request("DELETE", "/mcp", key)[0], 405)
        self.assertEqual(self.web.request("GET", "/mcp", key)[0], 405)
        self.assertEqual(self.web.request("PUT", "/api/v1/apps/demo/restart", key)[0], 501)
        self.assertEqual(self.machine.changes(), [])


class Reading(Base):
    def test_every_documented_read(self):
        key = self.web.key()
        for path in ("", "/status", "/apps", "/apps/demo", "/apps/demo/log", "/machines", "/drives", "/standby", "/events",
                     "/jobs", "/problems"):
            status, _, body = self.get("/api/v1" + path, key=key)
            self.assertEqual((status, body["ok"]), (200, True), path)
        self.assertEqual(self.machine.changes(), [])

    def test_unknown_addresses(self):
        for path in ("/api/v1/users", "/api/v1/apps/demo/delete", "/api/v1/apps/nope", "/api/v1/apps/demo/log/x", "/api/v1/apps/../x"):
            self.assertEqual(self.get(path)[0], 404, path)
        for path in ("/api/v1/apps/demo/remove", "/api/v1/apps/demo/purge", "/api/v1/apps/demo/restore",
                     "/api/v1/machines/lab/kill", "/api/v1/machines/lab/remove", "/api/v1/machines/lab/backup",
                     "/api/v1/standby/takeover", "/api/v1/standby/giveback", "/api/v1/drives/sda/format", "/api/v1/users/add",
                     "/api/v1/screen/off"):
            self.assertEqual(self.post(path)[0], 404, path)
        self.assertEqual(self.machine.changes(), [])

    def test_logs_are_marked_and_secrets_struck_out(self):
        body = self.get("/api/v1/apps/demo/log")[2]
        self.assertTrue(body["untrusted"])
        for secret in ("hunter2", "abc123def", "abcdefghijklmnop", "s3cretpw", "\x1b", "\x07"):
            self.assertNotIn(secret, body["log"])
        self.assertIn("password=***", body["log"])
        self.assertEqual(len(self.get("/api/v1/apps/demo/log?lines=2")[2]["log"].splitlines()), 2)
        self.get("/api/v1/apps/single/log")
        self.assertIn(["log", "docker", "single"], self.machine.calls)

    def test_no_serial_numbers(self):
        self.assertNotIn("SECRET-SERIAL", json.dumps(self.get("/api/v1/drives")[2]))

    def test_unknown_is_not_fine(self):
        self.machine.fail = {"disks list": "Kan ikke", "reserve status": "Kan ikke", "list": "Kan ikke"}
        body = self.get("/api/v1/problems")[2]
        self.assertEqual(len(body["unread"]), 3)
        status = self.get("/api/v1/status")[2]
        self.assertFalse(status["keys_may_change_things"])
        self.assertIsNone(status["standby"])
        self.assertIsNone(status["disk"])
        self.assertEqual(self.get("/api/v1/drives")[0], 503)

    def test_the_standby_is_taken_from_the_overview_when_it_is_there(self):
        self.machine.listing["reserve"] = {k: v for k, v in self.machine.reserve.items() if k != "ok"}
        self.assertEqual(self.get("/api/v1/problems")[0], 200)
        self.assertNotIn(["reserve", "status"], self.machine.calls)

    def test_a_key_typed_as_a_name_is_not_written_down(self):
        key = self.web.key("run")
        self.post(f"/api/v1/apps/{key}/restart", key=key)
        for file in self.web.folder.iterdir():
            self.assertNotIn(key[3:], file.read_text(encoding="utf-8"))

    def test_problems(self):
        self.machine.apps.append(fake_keys.row("crash", state="restarting"))
        self.machine.disks["disks"][0]["health"]["state"] = "fail"
        self.machine.reserve["main"]["state"] = "down"
        texts = " ".join(p["text"] for p in self.get("/api/v1/problems")[2]["problems"])
        for expected in ("Crash", "Disk", "Hovedserveren er nede"):
            self.assertIn(expected, texts)
        self.assertNotIn("mqtt-reserve", texts)  # the standby's own apps are meant to be stopped


class Changing(Base):
    def test_rights(self):
        for level, allowed in (("read", ()), ("run", ("start", "stop", "restart")),
                               ("manage", ("start", "stop", "restart", "update", "backup"))):
            key = self.web.key(level)
            for verb in ("start", "stop", "restart", "update", "backup"):
                status = self.post(f"/api/v1/apps/demo/{verb}", key=key)[0]
                self.assertEqual(status, 200 if verb in allowed else 403, (level, verb))
            self.assertEqual(self.post("/api/v1/machines/lab/start", key=key)[0], 200 if allowed else 403)

    def test_the_right_command(self):
        for path, args in (("/api/v1/apps/demo/restart", ["stack", "restart", "demo"]),
                           ("/api/v1/apps/single/start", ["app", "start", "single"]),
                           ("/api/v1/apps/single/backup", ["app", "backup", "single"]),
                           ("/api/v1/apps/demo/update", ["stack", "update", "demo"]),
                           ("/api/v1/machines/lab/stop", ["vms", "stop", "lab"])):
            self.machine.calls.clear()
            self.assertEqual(self.post(path)[0], 200)
            self.assertEqual(self.machine.changes(), [args])

    def test_the_standbys_locked_foreign_and_busy_apps_are_left_alone(self):
        for ident, status in (("mqtt-reserve", 403), ("locked-one", 403), ("foreign", 403), ("busy-one", 409),
                              ("nope", 404), ("..", 404), ("A B", 404)):
            got = self.post(f"/api/v1/apps/{ident}/restart".replace(" ", "%20"))[0]
            self.assertEqual(got, status, ident)
        self.assertEqual(self.machine.changes(), [])

    def test_while_the_standby_is_busy_only_reading(self):
        quiet = dict(self.machine.reserve)
        item = quiet["items"][0]
        for change in ({"run": {"state": "running", "what": "takeover"}}, {"run": {"state": "running", "what": "giveback"}},
                       {"testing": "ha-reserve.service"}, {"active": {"at": 1}}, {"items": [{**item, "running": True}]},
                       {"items": [{**item, "running": None}]}, {"ok": False, "error": "x"}):
            self.machine.reserve = {**quiet, **change}
            key = self.web.key(name=str(len(self.web.keys.keys)), level="manage")
            for path in ("/api/v1/apps/demo/stop", "/api/v1/apps/demo/backup", "/api/v1/machines/lab/start"):
                status, _, body = self.post(path, key=key)
                self.assertEqual((status, body["code"]), (409, "standby"), change)
            if change.get("ok") is not False:
                self.assertEqual(self.get("/api/v1/apps", key=key)[0], 200)
        self.assertEqual(self.machine.changes(), [])

    def test_no_standby_set_up_and_the_helpers_refusal(self):
        self.machine.reserve = {"ok": True, "configured": False, "items": [], "run": None}
        self.assertEqual(self.post("/api/v1/apps/demo/stop")[0], 200)
        self.machine.fail = {"stack start demo": "Der er ikke plads i hukommelsen"}
        status, _, body = self.post("/api/v1/apps/demo/start")
        self.assertEqual((status, body["code"], body["error"]), (409, "refused", "Der er ikke plads i hukommelsen"))

    def test_the_list_says_who_did_what_and_never_the_key(self):
        key = self.web.key("run", name="Claude")
        self.post("/api/v1/apps/demo/restart", key=key)
        self.post("/api/v1/apps/demo/backup", key=key)
        rows = self.web.keys.audit()
        self.assertEqual([(r["who"], r["what"], r["target"], r["result"]) for r in rows[:2]],
                         [("Claude", "app.backup", "demo", "not_allowed"), ("Claude", "app.restart", "demo", "ok")])
        for file in self.web.folder.iterdir():
            self.assertNotIn(key[3:], file.read_text(encoding="utf-8"))


class SettingsRoutes(Base):
    def test_make_list_revoke(self):
        cookie, csrf = self.web.login()
        status, _, body = self.web.form("/keys/create", cookie, csrf, name="Claude", level="run", days="30",
                                        current_password=fake_keys.PASSWORD)
        self.assertEqual((status, body["ok"]), (200, True))
        key = body["made"]["key"]
        self.assertEqual(self.get("/api/v1", key=key)[0], 200)
        status, _, listing = self.web.request("GET", "/api/keys", headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertNotIn(key, json.dumps(listing))
        self.assertNotIn("hash", json.dumps(listing["keys"]))
        ident = listing["keys"][0]["id"]
        self.assertTrue(self.web.form("/keys/revoke", cookie, csrf, id=ident)[2]["ok"])
        self.assertEqual(self.get("/api/v1", key=key)[0], 401)
        self.assertFalse(self.web.form("/keys/revoke", cookie, csrf, id=ident)[2]["ok"])
        self.web.key()
        self.assertTrue(self.web.form("/keys/revoke-all", cookie, csrf)[2]["ok"])
        self.assertEqual(self.web.keys.keys, [])

    def test_needs_password_login_and_token(self):
        cookie, csrf = self.web.login()
        fields = {"name": "x", "level": "read", "days": "0"}
        body = self.web.form("/keys/create", cookie, csrf, current_password="wrong", **fields)[2]
        self.assertEqual((body["ok"], body["field"]), (False, "current_password"))
        self.assertEqual(self.web.form("/keys/create", cookie, "bad", current_password=fake_keys.PASSWORD, **fields)[0], 403)
        self.assertEqual(self.web.form("/keys/create", "x=y", csrf, current_password=fake_keys.PASSWORD, **fields)[0], 303)
        self.assertEqual(self.web.request("GET", "/api/keys")[0], 303)
        # a key is no login
        key = self.web.key("manage")
        for path in ("/api/keys", "/api/server", "/settings", "/api/apps"):
            self.assertEqual(self.web.request("GET", path, key)[0], 303, path)
        self.assertEqual(self.web.request("POST", "/api/server/action", key, body="{}")[0], 303)
        self.assertEqual(len(self.web.keys.keys), 1)

    def test_bad_values(self):
        cookie, csrf = self.web.login()
        for fields, where in (({"name": "", "level": "read", "days": "0"}, "name"), ({"name": "a", "level": "x", "days": "0"}, "level"),
                              ({"name": "a", "level": "read", "days": "2"}, "days"), ({"name": "a", "level": "read", "days": "-1"}, "days")):
            body = self.web.form("/keys/create", cookie, csrf, current_password=fake_keys.PASSWORD, **fields)[2]
            self.assertEqual((body["ok"], body["field"]), (False, where), fields)

    def test_the_page(self):
        html = server.render_page("/settings", self.web.conf)
        for ident in ('id="noegler"', 'id="kyList"', 'id="kyForm"', 'href="/settings#noegler"'):
            self.assertIn(ident, html)
        english = server.localize_html(html, "en")
        section = english[english.index('id="noegler"'):english.index('<nav class="kw-nav')]
        self.assertNotRegex(section, "[æøåÆØÅ]")


class English(unittest.TestCase):
    def test_answers_are_english_when_the_language_is(self):
        web = fake_keys.Web(self, language="en")
        web.machine.reserve["items"][0]["running"] = True
        key = web.key("run")
        body = web.request("POST", "/api/v1/apps/demo/stop", key)[2]
        self.assertIn("standby is running", body["error"])
        self.assertIn("standby", web.request("GET", "/api/v1/status", key)[2]["why_not"])


if __name__ == "__main__":
    unittest.main()
