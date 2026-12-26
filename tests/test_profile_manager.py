import json
import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
MANAGER = ROOT / "scripts" / "profile-manager.py"


class ProfileManagerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.kiosk = self.home / "kiosk"
        self.bin = self.home / "bin"
        self.kiosk.mkdir()
        self.bin.mkdir()
        self.calls = self.home / "calls.log"
        self.conf = self.kiosk / "kiosk.conf"
        self.conf.write_text('KIOSK_URL="http://dash.test/"\n')
        (self.kiosk / "active_profile").write_text("Default\n")
        self.profiles([{"name": "Default", "url": "http://dash.test/", "zoom": 100}])
        self.stub(self.kiosk / "chrome-lifecycle.py", "exit 0")
        self.stub(self.bin / "wmctrl", f'echo "wmctrl $*" >> "{self.calls}"; [ "$1" = -lx ] && echo "0x01 0 google-chrome.Google-chrome host Dash"; exit 0')
        self.stub(self.bin / "xdotool", f'echo "xdotool $*" >> "{self.calls}"')

    def stub(self, path, body):
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def profiles(self, items):
        (self.kiosk / "profiles.json").write_text(json.dumps({"profiles": items}))

    def run_pm(self, *args):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}")
        return subprocess.run(["python3", str(MANAGER), *args], env=env, capture_output=True, text=True)

    def keys(self):
        return [l.split()[-1] for l in self.calls.read_text().splitlines() if l.startswith("xdotool")] if self.calls.exists() else []

    def test_url_with_shell_expansion_is_refused(self):
        for url in ("http://dash.test/x$(touch${IFS}pwned)", "http://dash.test/`id`"):
            r = self.run_pm("set-active-url", url)
            self.assertNotEqual(r.returncode, 0, url)
            self.assertEqual(self.conf.read_text(), 'KIOSK_URL="http://dash.test/"\n')
            self.assertNotEqual(self.run_pm("add", "Bad", url, "100").returncode, 0, url)

    def test_switch_refuses_an_old_profile_with_a_shell_url(self):
        self.profiles([{"name": "Default", "url": "http://dash.test/", "zoom": 100},
                       {"name": "Old", "url": "http://dash.test/$(id)", "zoom": 100}])
        self.assertNotEqual(self.run_pm("switch", "Old").returncode, 0)
        self.assertEqual(self.conf.read_text(), 'KIOSK_URL="http://dash.test/"\n')

    def test_switch_applies_the_profile_zoom(self):
        self.profiles([{"name": "Default", "url": "http://dash.test/", "zoom": 100},
                       {"name": "Big", "url": "http://big.test/", "zoom": 150}])
        r = self.run_pm("switch", "Big")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.keys(), ["ctrl+0"] + ["ctrl+plus"] * 4)
        self.assertEqual(self.conf.read_text(), 'KIOSK_URL="http://big.test/"\n')

    def test_switch_leaves_a_screen_that_is_off_alone(self):
        (self.kiosk / "screen_state").write_text("OFF\n")
        self.profiles([{"name": "Default", "url": "http://dash.test/", "zoom": 150}])
        self.assertEqual(self.run_pm("switch", "Default").returncode, 0)
        self.assertEqual(self.keys(), [])


if __name__ == "__main__":
    unittest.main()
