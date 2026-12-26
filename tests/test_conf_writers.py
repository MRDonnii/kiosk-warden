"""kiosk.conf writers in scripts/: values must read back the same in bash and in the sed readers."""
import json
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTROL = (ROOT / "scripts" / "mqtt-control.sh").read_text(encoding="utf-8")
MANAGER = ROOT / "scripts" / "profile-manager.py"
SED_URL = r's/^KIOSK_URL="\(.*\)"$/\1/p'  # same reader as mqtt-stats.sh and mqtt-control.sh
SPECIAL = 'a"b$c`d\\e $(id)'


def set_conf_value():
    return re.search(r"^set_conf_value\(\) \{\n.*?^\}\n", CONTROL, re.S | re.M).group(0)


class ConfWriterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        (self.home / "kiosk").mkdir()
        self.conf = self.home / "kiosk" / "kiosk.conf"
        self.conf.write_text('KIOSK_URL="http://dash.test/"\nMQTT_PASS=""\n')
        self.env = dict(os.environ, HOME=str(self.home))

    def bash_value(self, key):
        result = subprocess.run(["bash", "-c", f'set -eu; source "$1"; printf "%s" "${key}"', "_", str(self.conf)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def sed_url(self):
        return subprocess.run(["sed", "-n", SED_URL, str(self.conf)], capture_output=True, text=True, timeout=10).stdout.rstrip("\n")

    def set_value(self, key, value):
        return subprocess.run(["bash", "-c", set_conf_value() + 'set_conf_value "$1" "$2"', "_", key, value],
                              env=self.env, capture_output=True, text=True, timeout=10)

    def test_set_conf_value_escapes_special_characters_for_bash(self):
        self.assertEqual(self.set_value("MQTT_PASS", SPECIAL).returncode, 0)
        self.assertEqual(self.bash_value("MQTT_PASS"), SPECIAL)

    def test_set_conf_value_refuses_a_url_sed_would_misread(self):
        before = self.conf.read_text()
        for bad in ('"', "$", "`", "\\"):
            result = self.set_value("KIOSK_URL", f"http://dash.test/{bad}x")
            self.assertNotEqual(result.returncode, 0, bad)
            self.assertIn("må ikke indeholde", result.stderr)
        self.assertEqual(self.conf.read_text(), before)

    def test_set_conf_value_url_reads_the_same_in_bash_and_sed(self):
        url = "http://dash.test/a?b=1&c=2#x"
        self.assertEqual(self.set_value("KIOSK_URL", url).returncode, 0)
        self.assertEqual((self.bash_value("KIOSK_URL"), self.sed_url()), (url, url))

    def test_set_conf_value_drops_line_breaks(self):
        self.set_value("MQTT_PASS", "x\nHA_TOKEN=stolen")
        self.assertNotIn("\nHA_TOKEN=", self.conf.read_text())

    def run_pm(self, *args):
        return subprocess.run(["python3", str(MANAGER), *args], env=self.env, capture_output=True, text=True, timeout=10)

    def test_profile_manager_refuses_special_characters_with_a_message(self):
        before = self.conf.read_text()
        for bad in ('"', "$", "`", "\\"):
            result = self.run_pm("add", "Bad", f"http://dash.test/{bad}x", "100")
            self.assertEqual(result.returncode, 2, bad)
            self.assertIn("må ikke indeholde", result.stderr)
            result = self.run_pm("set-active-url", f"http://dash.test/{bad}x")
            self.assertEqual(result.returncode, 2, bad)
            self.assertIn("må ikke indeholde", result.stderr)
        self.assertEqual(self.conf.read_text(), before)

    def test_profile_manager_url_reads_the_same_in_bash_and_sed(self):
        (self.home / "kiosk" / "chrome-lifecycle.py").write_text("#!/bin/sh\nexit 0\n")
        (self.home / "kiosk" / "chrome-lifecycle.py").chmod(0o755)
        (self.home / "kiosk" / "screen_state").write_text("OFF\n")
        url = "http://dash.test/a?b=1&c=2"
        (self.home / "kiosk" / "profiles.json").write_text(json.dumps({"profiles": [{"name": "Default", "url": url, "zoom": 100}]}))
        self.assertEqual(self.run_pm("switch", "Default").returncode, 0)
        self.assertEqual((self.bash_value("KIOSK_URL"), self.sed_url()), (url, url))


if __name__ == "__main__":
    unittest.main()
