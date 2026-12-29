"""The page "Maskiner": every text has English, nothing is written as HTML, only actions and addresses the server
knows are used, and the example server for screenshots answers like the helper."""
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEBUI = ROOT / "webui"
sys.path.insert(0, str(WEBUI))
SPEC = importlib.util.spec_from_file_location("warden_server_vms", WEBUI / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
import api_apps  # noqa: E402
import api_vms  # noqa: E402
import page_vms  # noqa: E402

CODE = re.sub(r"/\*.*?\*/", "", page_vms.JS, flags=re.S)


def literals(code=CODE):
    return re.findall(r"'((?:[^'\\\n]|\\.)*)'", code)


class MachinesPageTests(unittest.TestCase):
    def conf(self, language):
        return dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE=language, WEBUI_USERNAME="admin")

    def test_page_is_registered_and_served(self):
        self.assertIs(SERVER.ui_shell.page_for("/vms")["module"], page_vms)
        html = SERVER.render_page("/vms", self.conf("da"))
        for ident in ("vmTop", "vmCards", "vmNew", "vmMem", "vmRemoved"):
            self.assertIn(f'id="{ident}"', html)

    def test_every_text_has_english(self):
        english = SERVER.ui_shell.english()
        called = re.findall(r"\bt\('((?:[^'\\\n]|\\.)*)'", CODE)
        danish = [text for text in literals() if re.search("[æøåÆØÅ]", text)]
        self.assertEqual(sorted({text for text in called + danish if text not in english}), [])
        # texts that reach t() through a table or a list
        tables = re.findall(r"var (?:ENDED|STATES|KEYBOARDS|TILES|INSTALL_STEPS)=([\[{].*?[\]}]);", CODE, re.S)
        self.assertEqual(len(tables), 5)
        for table in tables:
            for text in literals(table):
                if " " in text or text[:1].isupper():
                    self.assertIn(text, english)
        for _, label, words in page_vms.SEARCH:
            self.assertIn(label, english)
            self.assertIn(words, english)

    def test_html_has_no_danish_left_in_english(self):
        html = SERVER.localize_html(SERVER.render_page("/vms", self.conf("en")), "en")
        body = html[html.index('<div class="kw-page">'):html.index("</main>")]
        self.assertEqual(re.findall(r"[^<>\"]*[æøåÆØÅ][^<>\"]*", body), [])

    def test_never_writes_html(self):
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(forbidden, page_vms.JS)

    def test_every_action_it_posts_is_known(self):
        verbs = set(re.findall(r"\bvm\('([a-z-]+)'", CODE)) | {"revert", "snapshot-delete"}  # the two go through start()
        known = {verb for do, verb in api_vms.ACTIONS if do == "vm"}
        self.assertEqual(sorted(verbs - known), [])
        self.assertEqual(sorted(known - verbs - set(re.findall(r"start\('([a-z-]+)'", CODE))), [], "an action with no button")
        self.assertIn("'do':'feature',verb:'install',name:'vms'", CODE)
        self.assertIn(("feature", "install"), api_apps.ACTIONS)

    def test_every_address_it_reads_exists(self):
        addresses = {a.split("?")[0] for a in literals() if a.startswith("/api/") and a != "/api/server/action"}
        known = set(api_vms.GET) | set(api_vms.DOWNLOADS) | set(api_vms.UPLOADS) | set(api_apps.GET)
        self.assertEqual(sorted(addresses - known), [])

    def test_the_screen_uses_the_one_time_key_and_the_systems_novnc(self):
        self.assertIn("vm('console',{name:s.id})", CODE)
        self.assertIn("r.console.path", CODE)
        self.assertIn("import('/novnc/core/rfb.js')", CODE)
        for part in ("sendCtrlAltDel", "requestFullscreen", "Prøv igen", "Tastatur", "Indsæt tekst"):
            self.assertIn(part, CODE)

    def test_the_keyboard_tables_cover_what_a_password_can_hold(self):
        """Every letter, digit and sign of a plain keyboard can be typed into a Danish and an American machine."""
        tables = re.findall(r"layout\((US|DK),(DIGITS|LETTERS|\[[^\]]*\]),(.*?)\);(?:map|\n)", CODE)
        self.assertGreaterEqual(len(tables), 4)
        for name in ("US", "DK"):
            said = "".join(a or b for layout, _, rest in tables if layout == name
                           for a, b in re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", rest))
            said = said.replace("\\\\", "\\").replace("\\'", "'") + "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ "
            dead = "`^~" if name == "DK" else ""  # these three are in DEAD
            missing = [chr(c) for c in range(32, 127) if chr(c) not in said + dead]
            self.assertEqual(missing, [], name)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_keys_that_are_pressed_for_a_sign(self):
        """The physical key, shift and AltGr for signs that sit somewhere else on a Danish keyboard."""
        start, end = page_vms.JS.index("var US={},DK={};"), page_vms.JS.index("function keysym(")
        script = page_vms.JS[start:end] + "console.log(JSON.stringify([US,DK,DEAD]))"
        us, dk, dead = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
        shift, altgr = (lambda code: [code, 1, 0]), (lambda code: [code, 0, 1])
        self.assertEqual([us["@"], us["/"], us["|"], us['"']], [shift("Digit2"), ["Slash", 0, 0], shift("Backslash"), shift("Quote")])
        self.assertEqual([dk["@"], dk["/"], dk["|"], dk['"']], [altgr("Digit2"), shift("Digit7"), altgr("Equal"), shift("Digit2")])
        self.assertEqual([dk["\\"], dk["<"], dk["-"], dk["_"], dk["{"]], [altgr("IntlBackslash"), ["IntlBackslash", 0, 0], ["Slash", 0, 0],
                                                                           shift("Slash"), altgr("Digit7")])
        self.assertEqual([dk["æ"], dk["ø"], dk["å"]], [["Semicolon", 0, 0], ["Quote", 0, 0], ["BracketLeft", 0, 0]])
        self.assertEqual(sorted(dead), sorted("´`¨^~"))

    def test_jobs_have_titles(self):
        for kind in ("vm-create", "vm-snapshot", "vm-snapshot-delete", "vm-revert"):
            for table in ("JOB_DOING", "JOB_FAILED", "JOB_TITLE"):
                body = SERVER.ui_shell.ui_base.JS.split(f"var {table}=", 1)[1].split("};", 1)[0]
                self.assertIn(f"'{kind}':", body, table)


class ExampleServerTests(unittest.TestCase):
    """tests/serve_vms.py stands in for the helper; it must speak like it."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "tests"))
        import serve_vms
        cls.fake = serve_vms

    def test_scenes_answer_and_hold_the_fields_the_page_reads(self):
        for scene in ("normal", "empty", "nofeature", "installing", "installfail", "standby", "little", "jobs", "failed", "drive", "mute"):
            demo = self.fake.scene_state(scene)
            self.fake.tick(demo)
            listed = self.fake.vms(demo, ["list"], {})
            json.dumps(listed)
            for row in listed["machines"]:
                for key in ("id", "name", "os", "place", "cpus", "memory_mb", "disk_gb", "network", "autostart", "iso",
                            "iso_place", "addresses", "note", "warning", "job", "state"):
                    self.assertIn(key, row, scene)
            self.assertGreaterEqual(self.fake.budget(demo)["free_mb"], 0)
            self.assertIn("isos", self.fake.options(demo))

    def test_create_job_ends_with_a_machine(self):
        demo = self.fake.scene_state("empty")
        spec = {"id": "web", "name": "Web", "os": "debian-13", "cpus": 2, "memory_mb": 1024, "disk_gb": 20, "network": "nat",
                "place": "data", "autostart": False, "start": True}
        self.assertTrue(self.fake.vms(demo, ["create"], spec)["ok"])
        demo["jobs"][0]["t"] -= 100
        self.fake.tick(demo)
        self.assertEqual([(m["id"], m["state"]) for m in demo["machines"]], [("web", "running")])


if __name__ == "__main__":
    unittest.main()
