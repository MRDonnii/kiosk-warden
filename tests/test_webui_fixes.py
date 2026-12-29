"""Web UI fixes: login redirect, login limits, password change, kiosk.conf, translations, HA client and charts."""
import http.client
import importlib.util
import os
import pathlib
import subprocess
import sys
import socket
import tempfile
import threading
import time
import unittest
import urllib.parse


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
SPEC = importlib.util.spec_from_file_location("warden_server_fixes", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
import charts  # noqa: E402
import ha_client  # noqa: E402

PASSWORD = "long-test-password"


class FilesMixin:
    def use_temp_kiosk(self, **conf_values):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.files = pathlib.Path(tmp.name)
        saved = (SERVER.CONF_PATH, SERVER.KIOSK_DIR, SERVER.SSO, SERVER.run, SERVER.UPDATE_CHANNEL_PATH)
        self.addCleanup(lambda: setattr_many(saved))
        SERVER.KIOSK_DIR = str(self.files)
        SERVER.CONF_PATH = str(self.files / "kiosk.conf")
        SERVER.UPDATE_CHANNEL_PATH = str(self.files / "update_channel")
        SERVER.SSO = None
        self.commands = []
        SERVER.run = lambda *args, **kwargs: self.commands.append(args) or (0, "")
        conf = dict(SERVER.DEFAULTS)
        conf.update(conf_values)
        SERVER.write_conf(conf)
        return conf


def setattr_many(saved):
    SERVER.CONF_PATH, SERVER.KIOSK_DIR, SERVER.SSO, SERVER.run, SERVER.UPDATE_CHANNEL_PATH = saved


class HttpTests(FilesMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_kiosk(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=SERVER.hash_password(PASSWORD), UI_LANGUAGE="da",
                            HA_URL="http://127.0.0.1:9", HA_TOKEN="saved-token", MQTT_HOST="127.0.0.1", MQTT_PASS="saved-pass")
        SERVER._login_failures.clear()
        self.addCleanup(SERVER._login_failures.clear)
        self.httpd = SERVER.ThreadingHTTPServer(("127.0.0.1", 0), SERVER.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def call(self, method, path, form=None, raw=None, cookie=""):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            headers = {"Cookie": cookie} if cookie else {}
            data = raw
            if form is not None:
                data = urllib.parse.urlencode(form).encode()
            if data is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            conn.request(method, path, body=data, headers=headers)
            reply = conn.getresponse()
            return reply.status, reply.read().decode("utf-8", "replace"), reply
        finally:
            conn.close()

    def session(self):
        conf = SERVER.read_conf()
        token = SERVER.create_session(conf)
        return f"{SERVER.SESSION_COOKIE}={token}", SERVER.csrf_token(token, conf)

    def post(self, path, form):
        cookie, csrf = self.session()
        return self.call("POST", path, form=dict(form, csrf_token=csrf), cookie=cookie)

    def test_a_connection_that_stops_sending_is_closed(self):
        self.assertEqual(SERVER.Handler.timeout, 30)
        self.addCleanup(setattr, SERVER.Handler, "timeout", 30)
        SERVER.Handler.timeout = 0.3
        for partial in (b"GET / HT", b"POST /login HTTP/1.1\r\nContent-Length: 100\r\n\r\nabc"):
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as conn:
                conn.sendall(partial)
                self.assertEqual(conn.recv(100), b"", partial)

    # Open redirect and header injection through ?next=
    def test_login_next_with_a_backslash_stays_on_this_host(self):
        status, _, reply = self.call("POST", "/login", form={"username": "admin", "password": PASSWORD, "next": "/\\evil.example/"})
        self.assertEqual(status, 303)
        self.assertEqual(reply.getheader("Location"), "/")
        _, page, _ = self.call("GET", "/login?next=/%5Cevil.example/")
        self.assertIn('name="next" value="/"', page)

    def test_login_next_with_a_line_break_adds_no_header(self):
        status, _, reply = self.call("POST", "/login", form={"username": "admin", "password": PASSWORD, "next": "/\r\nX-Injected: ja"})
        self.assertEqual(status, 303)
        self.assertIsNone(reply.getheader("X-Injected"))
        self.assertEqual(reply.getheader("Location"), "/")

    def test_login_next_keeps_a_normal_local_path(self):
        _, _, reply = self.call("POST", "/login", form={"username": "admin", "password": PASSWORD, "next": "/control?tab=1"})
        self.assertEqual(reply.getheader("Location"), "/control?tab=1")

    # Login limit and odd input
    def test_parallel_wrong_logins_get_no_more_password_checks_than_the_limit(self):
        checks = []
        real = SERVER.verify_password

        def slow(password, stored):
            checks.append(1)
            time.sleep(0.2)
            return real(password, stored)

        SERVER.verify_password = slow
        self.addCleanup(setattr, SERVER, "verify_password", real)
        threads = [threading.Thread(target=self.call, args=("POST", "/login"), kwargs={"form": {"username": "admin", "password": "wrong"}}) for _ in range(20)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertLessEqual(len(checks), 5)

    def test_username_with_letters_outside_ascii_gets_a_normal_answer(self):
        status, page, _ = self.call("POST", "/login", form={"username": "Søren", "password": "wrong"})
        self.assertEqual(status, 401)
        self.assertIn("Forkert brugernavn eller adgangskode.", page)

    def test_body_that_is_not_utf8_gets_a_normal_answer(self):
        status, _, _ = self.call("POST", "/login", raw=b"username=\xff&password=x")
        self.assertEqual(status, 401)

    # Password change
    def test_password_change_needs_the_current_password(self):
        before = SERVER.read_conf()["WEBUI_PASSWORD_HASH"]
        status, page, _ = self.post("/change-password", {"username": "admin", "password": "new-password-1", "password2": "new-password-1"})
        self.assertEqual(status, 200)
        self.assertIn("Den nuværende adgangskode er forkert.", page)
        self.assertEqual(SERVER.read_conf()["WEBUI_PASSWORD_HASH"], before)
        status, _, _ = self.post("/change-password", {"username": "admin", "current_password": PASSWORD, "password": "new-password-1", "password2": "new-password-1"})
        self.assertEqual(status, 303)
        self.assertTrue(SERVER.verify_password("new-password-1", SERVER.read_conf()["WEBUI_PASSWORD_HASH"]))

    def test_bad_new_username_gets_its_own_message(self):
        _, page, _ = self.post("/change-password", {"username": "Sø ren", "current_password": PASSWORD, "password": "new-password-1", "password2": "new-password-1"})
        self.assertIn("Brugernavn skal være 3–40 tegn", page)
        self.assertNotIn("Adgangskoden skal være mindst 8 tegn", page)

    # Saved secrets and new addresses
    def test_new_ha_address_drops_the_saved_token(self):
        sent = []
        real = ha_client.test_connection
        ha_client.test_connection = lambda url, token: sent.append((url, token)) or (False, "nej")
        self.addCleanup(setattr, ha_client, "test_connection", real)
        self.post("/save-ha", {"HA_URL": "http://127.0.0.2:9"})
        self.assertEqual(SERVER.read_conf()["HA_TOKEN"], "")
        self.assertNotIn(("http://127.0.0.2:9", "saved-token"), sent)

    def test_same_ha_address_keeps_the_saved_token(self):
        real = ha_client.test_connection
        ha_client.test_connection = lambda url, token: (True, "ok")
        self.addCleanup(setattr, ha_client, "test_connection", real)
        self.post("/save-ha", {"HA_URL": "http://127.0.0.1:9"})
        self.assertEqual(SERVER.read_conf()["HA_TOKEN"], "saved-token")

    def test_ha_address_without_http_is_refused(self):
        status, page, _ = self.post("/save-ha", {"HA_URL": "ha.local"})
        self.assertEqual(status, 200)
        self.assertIn("skal starte med http://", page)
        self.assertEqual(SERVER.read_conf()["HA_URL"], "http://127.0.0.1:9")

    def test_password_and_token_help_says_they_are_cleared_on_a_new_address(self):
        page = SERVER.render_mqtt(SERVER.read_conf())
        self.assertEqual(page.count("tømmes, hvis adressen ændres"), 2)
        self.assertEqual(SERVER.localize_html(page, "en").count("cleared when the address changes"), 2)

    def test_profile_add_uses_the_profile_manager_url_rule(self):
        spec = importlib.util.spec_from_file_location("profile_manager", ROOT / "scripts" / "profile-manager.py")
        manager = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        self.assertEqual(SERVER.PROFILE_URL_RE, manager.URL_RE)
        log = self.files / "calls.log"
        fake = self.files / "profile-manager.py"
        fake.write_text(f'#!/bin/sh\n[ "$1" = add ] && echo "$3" >> "{log}"\n[ "$1" = list ] && echo \'{{"profiles":[]}}\'\nexit 0\n')
        fake.chmod(0o755)
        for url in ("http://dash.test/$(id)", "http://dash.test/`id`"):
            _, page, _ = self.post("/profile-add", {"name": "Bad", "url": url, "zoom": "100"})
            self.assertIn("Ugyldig profil, URL eller zoom.", page)
        self.assertFalse(log.exists())
        self.post("/profile-add", {"name": "Good", "url": "http://dash.test/a?b=1", "zoom": "100"})
        self.assertEqual(log.read_text(), "http://dash.test/a?b=1\n")

    def test_new_mqtt_broker_drops_the_saved_password(self):
        self.post("/save-mqtt", {"MQTT_HOST": "127.0.0.2", "MQTT_PORT": "1883", "STATS_INTERVAL": "10"})
        self.assertEqual(SERVER.read_conf()["MQTT_PASS"], "")

    def test_same_mqtt_broker_keeps_the_saved_password(self):
        self.post("/save-mqtt", {"MQTT_HOST": "127.0.0.1", "MQTT_PORT": "1883", "STATS_INTERVAL": "10"})
        self.assertEqual(SERVER.read_conf()["MQTT_PASS"], "saved-pass")

    # Restarts
    def settings_form(self, **changes):
        conf = SERVER.read_conf()
        keys = ["KIOSK_NAME", "KIOSK_ID", "BASE_TOPIC", "MQTT_HOST", "MQTT_USER", "MQTT_PORT", "STATS_INTERVAL", "KIOSK_VNC_PORT",
                "KIOSK_NOVNC_PORT", "KIOSK_SCREEN_BACKEND", "KIOSK_BRIGHTNESS_MIN", "KIOSK_BRIGHTNESS_MAX", "UI_LANGUAGE", "WEBUI_AUTO_LOGOUT", "KIOSK_TOUCH_WAKE"]
        form = {key: conf[key] for key in keys}
        form["KIOSK_WEBUI_PORT"] = str(SERVER.BIND_PORT)
        form.update(changes)
        return form

    def test_changing_only_the_language_restarts_nothing(self):
        status, _, _ = self.post("/save", self.settings_form(UI_LANGUAGE="en"))
        self.assertEqual(status, 303)
        self.assertEqual(SERVER.read_conf()["UI_LANGUAGE"], "en")
        self.assertEqual(self.commands, [])

    def test_changing_the_kiosk_name_still_restarts_the_services(self):
        self.post("/save", self.settings_form(KIOSK_NAME="Anden skærm"))
        self.assertTrue(any("kiosk-chrome.service" in args for args in self.commands))


class ConfFileTests(FilesMixin, unittest.TestCase):
    def setUp(self):
        self.use_temp_kiosk()

    def test_special_characters_survive_bash_and_python(self):
        conf = SERVER.read_conf()
        values = {"MQTT_PASS": "ab$cd`echo x`$(echo y)\\", "KIOSK_NAME": 'Skærm 24" stue', "MQTT_USER": "o'neil"}
        conf.update(values)
        SERVER.write_conf(conf)
        result = subprocess.run(["bash", "-c", 'set -euo pipefail; source "$1"; printf "%s\\0" "$MQTT_PASS" "$KIOSK_NAME" "$MQTT_USER" "$HA_URL"', "_", SERVER.CONF_PATH],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split("\0")[:4], [values["MQTT_PASS"], values["KIOSK_NAME"], values["MQTT_USER"], ""])
        read = SERVER.read_conf()
        self.assertEqual({key: read[key] for key in values}, values)

    def test_values_sed_reads_raw_are_refused_with_a_message(self):
        before = pathlib.Path(SERVER.CONF_PATH).read_text()
        for key in SERVER.RAW_CONF_KEYS:
            for bad in ('"', "$", "`", "\\"):
                conf = SERVER.read_conf()
                conf[key] = f"http://dash.test/{bad}x"
                with self.assertRaisesRegex(ValueError, "må ikke indeholde"):
                    SERVER.write_conf(conf)
        self.assertEqual(pathlib.Path(SERVER.CONF_PATH).read_text(), before)

    def test_kiosk_url_reads_the_same_in_bash_and_sed(self):
        conf = SERVER.read_conf()
        conf["KIOSK_URL"] = url = "http://dash.test/a?b=1&c=2"
        SERVER.write_conf(conf)
        bash = subprocess.run(["bash", "-c", 'source "$1"; printf "%s" "$KIOSK_URL"', "_", SERVER.CONF_PATH], capture_output=True, text=True, timeout=10).stdout
        sed = subprocess.run(["sed", "-n", r's/^KIOSK_URL="\(.*\)"$/\1/p', SERVER.CONF_PATH], capture_output=True, text=True, timeout=10).stdout
        self.assertEqual((bash, sed), (url, url + "\n"))

    def test_a_line_break_cannot_add_a_key(self):
        conf = SERVER.read_conf()
        conf["KIOSK_NAME"] = "Skærm\nHA_TOKEN=stolen"
        SERVER.write_conf(conf)
        self.assertEqual(SERVER.read_conf()["HA_TOKEN"], "")
        self.assertEqual(len(pathlib.Path(SERVER.CONF_PATH).read_text().splitlines()), len(SERVER.CONF_ORDER))

    def test_plain_values_keep_the_old_format(self):
        self.assertIn('KIOSK_URL="http://homeassistant.local:8123"\n', pathlib.Path(SERVER.CONF_PATH).read_text())

    def test_keys_the_web_ui_does_not_know_are_kept(self):
        with open(SERVER.CONF_PATH, "a", encoding="utf-8") as handle:
            handle.write("KIOSK_DISPLAY_RECOVERY=false\nKIOSK_BACKUP_EXCLUDE='secrets.txt other.txt'\n")
        conf = SERVER.read_conf()
        conf["KIOSK_NAME"] = "Ny"
        SERVER.write_conf(conf)
        read = SERVER.read_conf()
        self.assertEqual(read["KIOSK_DISPLAY_RECOVERY"], "false")
        self.assertEqual(read["KIOSK_BACKUP_EXCLUDE"], "secrets.txt other.txt")

    def test_parallel_saves_do_not_fail(self):
        errors = []

        def save(number):
            for _ in range(40):
                try:
                    conf = SERVER.read_conf()
                    conf["KIOSK_NAME"] = f"Skærm {number}"
                    SERVER.write_conf(conf)
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

        threads = [threading.Thread(target=save, args=(n,)) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(os.listdir(SERVER.KIOSK_DIR)), ["kiosk.conf"])


class UpdatesPageTests(FilesMixin, unittest.TestCase):
    def test_page_never_waits_for_github(self):
        self.use_temp_kiosk(UI_LANGUAGE="da")
        calls = []
        real = SERVER.check_latest_version
        SERVER.check_latest_version = lambda: calls.append(1) or {}
        self.addCleanup(setattr, SERVER, "check_latest_version", real)
        saved = dict(SERVER._update_cache)
        self.addCleanup(SERVER._update_cache.update, saved)
        SERVER._update_cache.update(latest=None, error="ingen forbindelse")
        page = SERVER.render_updates(SERVER.read_conf())
        self.assertEqual(calls, [])
        self.assertIn("Kunne ikke tjekke for opdateringer: ingen forbindelse", page)


class SettingsPageTests(FilesMixin, unittest.TestCase):
    def test_every_form_error_points_at_a_field(self):
        self.use_temp_kiosk(UI_LANGUAGE="da")
        field = SERVER.page_settings.error_field
        base = {"KIOSK_ID": ["a"], "BASE_TOPIC": ["a/b"], "KIOSK_WEBUI_PORT": [str(SERVER.BIND_PORT)]}
        for name, value in [("KIOSK_ID", "A b"), ("BASE_TOPIC", "a//b"), ("KIOSK_WEBUI_PORT", "1"), ("KIOSK_VNC_PORT", "1"),
                            ("KIOSK_NOVNC_PORT", "1"), ("KIOSK_SCREEN_BACKEND", "x"), ("KIOSK_BRIGHTNESS_MIN", "0")]:
            self.assertEqual(field(SERVER.validate_settings(dict(base, **{name: [value]}))), name)

    def test_unknown_latest_version_is_not_called_up_to_date(self):
        self.use_temp_kiosk(UI_LANGUAGE="da")
        saved = dict(SERVER._update_cache)
        self.addCleanup(SERVER._update_cache.update, saved)
        SERVER._update_cache.update(latest=None, error=None)
        page = SERVER.render_updates(SERVER.read_conf())
        self.assertIn("Det vides ikke, om der er nyt", page)
        self.assertNotIn("Opdateret</span>", page)

    def test_offline_page_keeps_both_languages(self):
        page = SERVER.localize_html(SERVER.render_offline(), "en")
        for text in ("Dashboardet svarer ikke", "Kiosk Warden kører stadig. Dashboardet vises igen af sig selv, når det svarer. "
                     "Se efter netværket. Se efter serveren bag dashboardet.", "The dashboard is not answering"):
            self.assertIn(text, page)

    def test_login_keeps_the_typed_username_after_an_error(self):
        self.use_temp_kiosk(UI_LANGUAGE="da")
        page = SERVER.render_login(SERVER.read_conf(), "/", "Forkert", "anna", False)
        self.assertIn('name="username" value="anna"', page)
        self.assertNotIn('value="true" checked', page)


class TranslationTests(unittest.TestCase):
    def test_user_data_is_not_translated(self):
        html = ('<input type="hidden" name="name" value="Tilbud"><input name="KIOSK_NAME" value="Fredes Klarup">'
                '<a href="/x/Fravalg">x</a><textarea name="schedule">07:00=Skærm 2</textarea><b>Tilbud</b>')
        out = SERVER.localize_html(html, "en")
        for kept in ('value="Tilbud"', 'value="Fredes Klarup"', 'href="/x/Fravalg"', ">07:00=Skærm 2</textarea>", "<b>Tilbud</b>"):
            self.assertIn(kept, out)

    def test_fixed_texts_are_still_translated(self):
        out = SERVER.localize_html('<span>Til</span><span>Klar</span><input placeholder="Søg efter sider og indstillinger…">', "en")
        self.assertEqual(out, '<span>On</span><span>Ready</span><input placeholder="Search pages and settings…">')

    def test_messages_are_translated(self):
        for danish, english in [("Kioskprofil gemt.", "Kiosk profile saved."),
                                ("Automatisk profilskift er gemt.", "Automatic profile switching has been saved."),
                                ("Opdateringskanal sat til Beta.", "Update channel set to Beta."),
                                ("Profilen Test er fjernet.", "The profile Test has been removed."),
                                ("Skiftet til profilen Test.", "Switched to the profile Test."),
                                ("Ugyldig profil, URL eller zoom.", "Invalid profile, URL or zoom."),
                                ("Login fra Kontrolrum", "Sign-in from Kontrolrum")]:
            self.assertEqual(SERVER.localize_html(danish, "en"), english)


class HaClientTests(unittest.TestCase):
    def test_bad_address_or_token_gives_an_answer_instead_of_a_crash(self):
        for url, token in [("ha.local", "x"), ("http://127.0.0.1:80a", "x"), ("http://127.0.0.1:9", "tok…")]:
            ok, message = ha_client.test_connection(url, token)
            self.assertFalse(ok)
            self.assertIn("Kunne ikke forbinde", message)
            self.assertEqual(ha_client.list_entities(url, token, domain="sensor"), [])


class ChartTimeTests(unittest.TestCase):
    def setUp(self):
        saved = os.environ.get("TZ")
        self.addCleanup(self.restore, saved)
        os.environ["TZ"] = "Etc/GMT-1"  # UTC+1 all year
        time.tzset()

    def restore(self, saved):
        if saved is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = saved
        time.tzset()

    def test_24_hour_ticks_follow_the_local_clock(self):
        t0 = 1_767_225_600 + 1234  # a little after midnight UTC
        labels = [label for _, label in charts.x_ticks(t0, t0 + 86400, "24t")]
        self.assertTrue(labels)
        self.assertTrue(all(int(label[:2]) % 4 == 0 for label in labels), labels)

    def test_7_day_table_rows_start_on_the_local_clock(self):
        t0 = 1_767_225_600
        buckets = [{"t": t0 + n * 3600, "cpu": (10, 10, 10)} for n in range(30)]
        html = charts.table_view(buckets, [("cpu", "CPU", "%", 0)], "7d")
        hours = [int(h) for h in __import__("re").findall(r"(\d\d):00</th>", html)]
        self.assertTrue(hours)
        self.assertTrue(all(h % 6 == 0 for h in hours), hours)


if __name__ == "__main__":
    unittest.main()
