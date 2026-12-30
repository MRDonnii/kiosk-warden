"""The frame of Warden 3: home screen, dock and windows. What a page function needs stays reachable."""

import importlib.util
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEBUI = ROOT / "webui"
sys.path.insert(0, str(WEBUI))
SPEC = importlib.util.spec_from_file_location("warden_server_shell", WEBUI / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
SHELL = SERVER.ui_shell


class ShellTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = SERVER.KIOSK_DIR
        SERVER.KIOSK_DIR = self.tmp.name
        self.addCleanup(setattr, SERVER, "KIOSK_DIR", old)
        self.conf = dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE="da", WEBUI_USERNAME="admin")

    def page(self, path):
        return SERVER.render_page(path, self.conf)

    def test_home_is_not_a_window_and_every_other_page_is(self):
        home = self.page("/")
        self.assertNotIn('class="kw-win', home)
        for ident in ("hmClock", "hmDate", "hmStatus", "hmApps", "hmMemory", "hmDisk"):
            self.assertIn(f'id="{ident}"', home)
        for page in SHELL.PAGES:
            if page["key"] != "home":
                html = self.page(page["path"])
                self.assertIn('class="kw-win', html, page["key"])
                self.assertIn('class="iconbtn kw-close" href="/"', html, page["key"])
                self.assertIn('id="kwNav"', html, page["key"])

    def test_home_claims_nothing_before_the_machine_has_answered(self):
        home = self.page("/")
        self.assertIn('class="kw-scene lamp-dim"', home)
        self.assertIn('<span class="st unk"', home)
        self.assertRegex(home, r'id="hmMemory" hidden')
        self.assertNotRegex(home, r"\d+ (GB|TB)")

    def test_apps_and_overview_stay_reachable(self):
        home = self.page("/")
        self.assertIn('href="/store"', home)
        self.assertIn('href="/overview"', home)

    def test_the_readme_and_the_changelog_belong_to_this_version(self):
        text = lambda name: (ROOT / name).read_text(encoding="utf-8")
        newest = re.search(r"^## v(\S+) ", text("CHANGELOG.md"), re.M)[1]
        self.assertEqual(text("VERSION").strip(), newest)
        table = set(re.findall(r"^\| \*\*(.+?)\*\* \|", text("README.md"), re.M))
        self.assertEqual(table, {SHELL.EN[page["label"]] for page in SHELL.PAGES})

    def test_every_dock_icon_is_served(self):
        for page in SHELL.PAGES:
            address = SHELL.square(page["square"]).split("?")[0] if page["key"] != "home" else None
            if address:
                self.assertIn(address, SHELL.STATIC_ASSETS, page["key"])

    def test_escape_leaves_dialogs_alone(self):
        self.assertIn("dialog[open],[data-open],.sk-full", SHELL.JS)

    def test_new_page_modules_register_by_existing(self):
        """A module file is all it takes; one that is broken is left out and the rest keeps working."""
        with tempfile.TemporaryDirectory() as extra:
            pathlib.Path(extra, "page_kwtest.py").write_text(
                'CSS = JS = ""\nEN = {}\ndef render(ctx):\n    return "<p>test</p>"\n')
            pathlib.Path(extra, "page_kwtest_broken.py").write_text("raise RuntimeError('broken')\n")
            code = textwrap.dedent(f"""
                import sys
                sys.path[:0] = [{str(WEBUI)!r}, {extra!r}]
                import ui_shell
                found = [ui_shell._optional(name) for name in ("page_kwtest", "page_kwtest_broken", "page_kwtest_missing")]
                print([module is not None for module in found], sorted(ui_shell.BROKEN))
            """)
            done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), "[True, False, False] ['page_kwtest_broken']")

    def test_every_registered_page_that_has_a_file_is_there(self):
        keys = [page["key"] for page in SHELL.PAGES]
        for key, _path, _label, _icon, module, _words, _extra in SHELL._REGISTRY:
            if isinstance(module, str) and (WEBUI / f"{module}.py").exists():
                self.assertIn(key, keys)
        self.assertEqual(SHELL.BROKEN, {})
        self.assertIn("store", [page["key"] for page in SHELL.DOCK])
        self.assertNotIn("apps", keys)  # the old page is part of the store now

    def test_scene_is_drawn_once_and_holds_no_text(self):
        scene = SHELL.ui_scene.SCENE
        self.assertIsNone(re.search(r"<text|<script", scene))
        self.assertEqual(self.page("/").count('id="kwScene"'), 1)


if __name__ == "__main__":
    unittest.main()
