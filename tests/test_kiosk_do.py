"""mqtt-control.sh "do" and "state": direct kiosk control without MQTT. All machine commands are stubs."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class KioskDoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.kiosk = self.home / "kiosk"
        self.bin = self.home / "bin"
        self.kiosk.mkdir()
        self.bin.mkdir()
        self.log = self.home / "calls.log"
        self.conf()
        for name in ("mqtt-control.sh", "mqtt-lib.sh", "profile-manager.py"):
            shutil.copy(ROOT / "scripts" / name, self.kiosk / name)
        (self.kiosk / "profile-manager.py").chmod(0o755)
        for name in ("xdotool", "wmctrl", "gsettings", "pactl", "systemctl", "systemd-run", "onboard", "pkill",
                     "setxkbmap", "xkbcomp", "xset", "xrandr", "powerprofilesctl", "mosquitto_pub"):
            self.stub(self.bin / name, self.logged(name))
        self.stub(self.bin / "pgrep", "exit 1")
        self.stub(self.kiosk / "warden-state.sh", self.logged("warden") +
                  f'\ncase "$1" in on) echo ON ;; off) echo OFF ;; esac > "{self.kiosk}/screen_state"')
        self.stub(self.kiosk / "chrome-lifecycle.py", self.logged("chrome"))
        self.stub(self.kiosk / "hardware-control.py", self.logged("hw") +
                  '\ncase "$1" in *-set) echo "$2" ;; brightness-get) echo 70 ;; microphone-get) echo 55 ;; esac')
        self.caps(brightness=True, output=True, microphone=True)

    def conf(self, mqtt='MQTT_HOST="127.0.0.1"\nMQTT_PORT=1\n'):
        (self.kiosk / "kiosk.conf").write_text(f'{mqtt}BASE_TOPIC="kiosk/test"\nKIOSK_URL="http://old.test/"\n')

    def caps(self, brightness, output, microphone, backend="sysfs"):
        (self.kiosk / "capabilities.json").write_text(json.dumps({
            "display": {"brightness": brightness, "brightness_backend": backend},
            "audio": {"output": output, "microphone": microphone}}))

    def stub(self, path, body):
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def logged(self, name):
        return f'echo "{name} $*" >> "{self.log}"'

    def run_script(self, *args):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", DISPLAY=":0")
        return subprocess.run(["bash", str(self.kiosk / "mqtt-control.sh"), *args], env=env,
                              capture_output=True, text=True, timeout=20)

    def calls(self, prefix=""):
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [line for line in lines if line.startswith(prefix)]

    def published(self, topic, value):
        for _ in range(100):
            if any(f"-t kiosk/test/{topic} -m {value} " in line + " " for line in self.calls("mosquitto_pub")):
                return True
            time.sleep(0.02)
        return False

    def read(self, name):
        return (self.kiosk / name).read_text().strip()

    def ok(self, *args):
        r = self.run_script("do", *args)
        self.assertEqual((r.returncode, r.stderr), (0, ""), args)

    def error(self, *args):
        r = self.run_script("do", *args)
        self.assertEqual(r.returncode, 1, args)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)
        return r.stderr.strip()

    def test_screen(self):
        self.ok("screen_off")
        self.assertEqual(self.read("screen_state"), "OFF")
        self.assertTrue(self.published("state/screen", "OFF"))
        self.ok("screen_on")
        self.assertTrue(self.published("state/screen", "ON"))

    def test_failed_screen_on_reports_the_real_state(self):
        (self.kiosk / "screen_state").write_text("OFF\n")
        self.stub(self.kiosk / "warden-state.sh", "echo boom >&2; exit 1")
        self.assertEqual(self.error("screen_on"), "Skærmen kunne ikke tændes.")
        self.assertTrue(self.published("state/screen", "OFF"))

    def test_levels(self):
        self.ok("brightness", "40")
        self.ok("volume", "30%")
        self.ok("microphone", "0")
        self.assertEqual(self.calls("hw"), ["hw brightness-set 40", "hw microphone-set 0"])
        self.assertIn("pactl set-sink-volume @DEFAULT_SINK@ 30%", self.calls("pactl"))
        self.assertEqual(self.read("volume"), "30")
        for topic, value in (("brightness", "40"), ("volume", "30"), ("microphone", "0")):
            self.assertTrue(self.published("state/" + topic, value), topic)

    def test_keyboard_zoom_theme_window(self):
        self.ok("keyboard_on")
        self.assertEqual(self.read("keyboard_state"), "ON")
        self.ok("keyboard_off")
        self.assertEqual(self.read("keyboard_state"), "OFF")
        self.ok("zoom", "110")
        self.assertEqual(self.read("page_zoom"), "110%")
        self.assertEqual(self.calls("xdotool key"), ["xdotool key ctrl+0", "xdotool key ctrl+plus"])
        self.ok("theme", "Light")
        self.assertEqual(self.read("theme"), "Light")
        self.ok("window_mode", "Windowed")
        self.assertEqual(self.read("window_mode"), "Windowed")
        self.assertIn("systemctl --user restart --no-block kiosk-chrome.service", self.calls())
        self.assertTrue(self.published("state/window_mode", "Windowed"))

    def test_url_switches_to_a_profile_only(self):
        (self.kiosk / "profiles.json").write_text(json.dumps({"profiles": [
            {"name": "Old", "url": "http://old.test/", "zoom": 100}, {"name": "New", "url": "http://new.test/", "zoom": 100}]}))
        self.ok("url", "http://new.test/")
        self.assertEqual(self.read("active_profile"), "New")
        self.assertTrue(self.published("state/url", "http://new.test/"))
        self.assertEqual(self.error("url", "http://other.test/"), "Adressen hører ikke til nogen kioskprofil.")

    def test_reload(self):
        self.ok("reload")
        self.ok("hard_reload")
        self.assertEqual(self.calls("chrome"), ["chrome reload", "chrome hard-reload"])
        self.stub(self.kiosk / "chrome-lifecycle.py", "exit 1")
        self.ok("reload")
        self.assertIn("xdotool key F5", self.calls())

    def test_only_screen_on_wakes_a_sleeping_screen(self):
        (self.kiosk / "screen_state").write_text("OFF\n")
        self.stub(self.kiosk / "chrome-lifecycle.py", "exit 1")
        self.error("reload")
        self.error("hard_reload")
        self.error("zoom", "125")
        self.run_script("state")
        self.assertEqual(self.calls("xdotool") + self.calls("xset") + self.calls("warden"), [])

    def test_invalid_values_do_nothing(self):
        marker = self.home / "pwned"
        for args in ([], ["explode"], ["screen_on", "1"], ["brightness"], ["brightness", "101"], ["volume", "-1"],
                     ["volume", "a[$(touch %s)]" % marker], ["microphone", "1.5"], ["zoom", "80"], ["url", "file:///etc"],
                     ["url", "http://x/$(touch %s)" % marker], ["url", "http://a b/"], ["window_mode", "x"],
                     ["theme", "Dark;reboot"], ["volume", "1", "2"]):
            self.error(*args)
        self.assertEqual(self.calls(), [])
        self.assertFalse(marker.exists())
        self.assertEqual(self.run_script("bogus").returncode, 1)

    def test_action_failures(self):
        self.stub(self.bin / "pactl", "exit 1")
        self.stub(self.kiosk / "hardware-control.py", "exit 1")
        self.stub(self.bin / "gsettings", "exit 1")
        for args in (("volume", "10"), ("brightness", "10"), ("microphone", "10"), ("theme", "Dark")):
            self.error(*args)
        self.assertFalse((self.kiosk / "volume").exists())
        self.caps(brightness=True, output=False, microphone=True)
        self.assertEqual(self.error("volume", "10"), "Maskinen har ingen lydudgang.")

    def test_broker_gone_or_never_set_up(self):
        self.stub(self.bin / "mosquitto_pub", "sleep 30")
        for mqtt in ('MQTT_HOST="192.0.2.1"\nMQTT_PORT=1883\n', ""):
            self.conf(mqtt)
            start = time.monotonic()
            self.ok("screen_off")
            self.ok("volume", "20")
            self.assertLess(time.monotonic() - start, 2)

    def test_state(self):
        r = self.run_script("state")
        self.assertEqual(json.loads(r.stdout), {
            "screen": "unknown", "brightness": 70, "volume": None, "microphone": 55, "keyboard": False, "zoom": 100,
            "url": "http://old.test/", "window_mode": "Kiosk", "theme": "Dark", "profile": None}, r.stderr)
        for name, value in (("screen_state", "OFF"), ("volume", "35"), ("keyboard_state", "ON"), ("page_zoom", "125%"),
                            ("window_mode", "Windowed"), ("theme", "Auto"), ("active_profile", "Stue 1")):
            (self.kiosk / name).write_text(value + "\n")
        self.caps(brightness=False, output=True, microphone=False)
        state = json.loads(self.run_script("state").stdout)
        self.assertEqual(state, {
            "screen": "off", "brightness": None, "volume": 35, "microphone": None, "keyboard": True, "zoom": 125,
            "url": "http://old.test/", "window_mode": "Windowed", "theme": "Auto", "profile": "Stue 1"})
        self.assertEqual(self.calls("mosquitto_pub"), [])

    def test_ddc_brightness_comes_from_the_cache(self):
        self.caps(brightness=True, output=False, microphone=False, backend="ddc")
        (self.kiosk / "screen_state").write_text("OFF\n")
        (self.kiosk / "brightness").write_text("45\n")
        self.assertEqual(json.loads(self.run_script("state").stdout)["brightness"], 45)
        self.assertEqual(self.calls("hw"), [])

    def test_listener_mode_is_unchanged(self):
        self.stub(self.bin / "mosquitto_sub", 'case "$*" in *"/test/command"*) echo screen_off; exec sleep 3 ;; esac; exec sleep 3')
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", DISPLAY=":0")
        p = subprocess.Popen(["bash", str(self.kiosk / "mqtt-control.sh")], env=env, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(self.published("state/url", "http://old.test/"))
            self.assertTrue(self.published("state/screen", "OFF"))
            self.assertIsNone(p.poll())
        finally:
            os.killpg(p.pid, 9)
            p.wait()


if __name__ == "__main__":
    unittest.main()
