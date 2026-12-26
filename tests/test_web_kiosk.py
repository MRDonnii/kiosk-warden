"""Direct screen control (/api/kiosk) and the live picture (/api/screen.jpg)."""

import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
SPEC = importlib.util.spec_from_file_location("warden_server_kiosk", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)

SCRIPT = """#!/bin/sh
# do_action
here=$(dirname "$0")
if [ "$1" = state ]; then echo '{"screen":"off","brightness":50}'; exit 0; fi
echo "$2 $3" >>"$here/calls"
[ "$2" = volume ] && { echo "Maskinen har ingen lydudgang." >&2; exit 1; }
exit 0
"""


class KioskApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        self.addCleanup(setattr, SERVER, "KIOSK_DIR", SERVER.KIOSK_DIR)
        SERVER.KIOSK_DIR = self.tmp.name
        SERVER._kiosk_state.update(at=0.0, value=None, dir=None)

    def script(self, text=SCRIPT):
        path = self.dir / "mqtt-control.sh"
        path.write_text(text)
        path.chmod(0o755)

    def test_only_the_fixed_verbs_and_values(self):
        for good in ({"do": "screen_on"}, {"do": "brightness", "value": 0}, {"do": "volume", "value": 100},
                     {"do": "zoom", "value": 90}, {"do": "theme", "value": "Light"}, {"do": "url", "value": "https://example.test/a?b=1"}):
            self.assertIsNotNone(SERVER.kiosk_arguments(good), good)
        for bad in (None, [], {"do": "rm"}, {"do": "screen_on", "value": 1}, {"do": "brightness", "value": 101},
                    {"do": "brightness", "value": "5"}, {"do": "brightness", "value": True}, {"do": "zoom", "value": 91},
                    {"do": "url", "value": "file:///etc/passwd"}, {"do": "url", "value": "http://a$(x)"}, {"do": "window_mode", "value": "x"}):
            self.assertIsNone(SERVER.kiosk_arguments(bad), bad)

    def test_state_and_actions_go_through_the_script(self):
        self.script()
        self.assertEqual(SERVER.kiosk_state(), {"ok": True, "state": {"screen": "off", "brightness": 50}})
        self.assertEqual(SERVER.kiosk_do({"do": "brightness", "value": 40})[0]["ok"], True)
        self.assertEqual(SERVER.kiosk_do({"do": "volume", "value": 10})[0], {"ok": False, "error": "Maskinen har ingen lydudgang."})
        self.assertEqual((self.dir / "calls").read_text(), "brightness 40\nvolume 10\n")
        self.assertEqual(SERVER.kiosk_do({"do": "nope"})[1], 400)

    def test_a_script_without_do_is_never_started(self):
        self.script('#!/bin/sh\ntouch "$(dirname "$0")/started"\n')
        self.assertFalse(SERVER.kiosk_state()["ok"])
        self.assertFalse(SERVER.kiosk_do({"do": "screen_on"})[0]["ok"])
        self.assertFalse((self.dir / "started").exists())

    def test_looking_at_a_dark_screen_takes_no_picture(self):
        (self.dir / "screen_state").write_text("OFF\n")
        for name in ("_shot_from_chrome", "_shot_from_display"):
            self.addCleanup(setattr, SERVER, name, getattr(SERVER, name))
            setattr(SERVER, name, lambda: self.fail("no picture while the screen is off"))
        self.assertEqual(SERVER.grab_screen(), (None, "Skærmen er slukket."))

    def test_the_screen_page_gets_the_stored_profiles_without_rewriting_them(self):
        stored = json.dumps({"profiles": [{"name": "Fotos", "url": "http://photos.local"}], "automation": {"enabled": True}})
        (self.dir / "profiles.json").write_text(stored)
        answer = SERVER.ui_shell.page_screen.data(SERVER.SV)
        self.assertEqual(answer["profiles"], [{"name": "Fotos", "url": "http://photos.local", "zoom": 100}])
        self.assertEqual((answer["active"], answer["automation"]), ("Fotos", {"enabled": True}))
        self.assertEqual((self.dir / "profiles.json").read_text(), stored)
        self.assertEqual((answer["diagnostics"], answer["backup"], answer["selftest"]), (None, None, {}))

    def test_a_failed_action_is_never_reported_as_done(self):
        replies = []
        handler = SERVER.Handler.__new__(SERVER.Handler)
        handler._done = lambda render, *args, **texts: replies.append(texts)
        handler._outcome(["false"], 5, "godt", "skidt")
        handler._outcome([str(self.dir / "missing")], 5, "godt", "skidt")
        handler._outcome(["true"], 5, "godt", "skidt")
        self.assertEqual(replies, [{"error": "skidt"}, {"error": "skidt"}, {"message": "godt"}])


if __name__ == "__main__":
    unittest.main()
