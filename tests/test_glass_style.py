import importlib.util
import pathlib
import re
import sys
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
SPEC = importlib.util.spec_from_file_location("warden_server_glass", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
GLASS = SERVER.ui_glass


def _rules(css):
    """Every (selector) of a stylesheet, comments, at-rules and keyframes left out."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r'url\("[^"]*"\)', "url()", css)
    css = re.sub(r"@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    css = re.sub(r"@media[^{]+\{", "", css)
    return [selector.strip() for selector in re.findall(r"([^{}]+)\{[^{}]*\}", css)]


class GlassStyleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        (root / "version").write_text("1.29.0\n")
        (root / "health_state").write_text("ON\n")
        self._saved = (SERVER.KIOSK_DIR, SERVER.VERSION_PATH, dict(SERVER._update_cache))
        SERVER.KIOSK_DIR = str(root)
        SERVER.VERSION_PATH = str(root / "version")
        SERVER._update_cache["latest"] = None

    def tearDown(self):
        SERVER.KIOSK_DIR, SERVER.VERSION_PATH, cache = self._saved
        SERVER._update_cache.clear()
        SERVER._update_cache.update(cache)
        self.tmp.cleanup()

    def menu(self, active="/settings"):
        html = SERVER.render_nav(active, {"KIOSK_NAME": "Test", "WEBUI_USERNAME": "admin"})
        return html[html.index('<aside class="gl '):html.index("</aside>")]

    def test_every_rule_is_bound_to_the_glass_style(self):
        for selector in _rules(GLASS.GLASS_CSS):
            if selector == ".gl":  # hidden until the style is chosen
                continue
            depth, part, parts = 0, "", []
            for char in selector:
                depth += char == "("
                depth -= char == ")"
                if char == "," and not depth:
                    parts.append(part)
                    part = ""
                else:
                    part += char
            for one in parts + [part]:
                self.assertTrue(one.strip().startswith(':root[data-skin="glass"]'), one)
        self.assertIn(".gl { display: none; }", GLASS.GLASS_CSS)

    def test_the_classic_stylesheet_is_served_first_and_unchanged(self):
        served = SERVER.STATIC_ASSETS["/static/app.css"][1].decode()
        self.assertTrue(served.startswith(SERVER.ui_assets.APP_CSS))
        self.assertNotIn("glass", SERVER.ui_assets.APP_CSS)
        self.assertIn("kwGlass", SERVER.STATIC_ASSETS["/static/app.js"][1].decode())

    def test_command_stays_the_default_and_glass_uses_its_own_side_menu(self):
        head = SERVER.PAGE_HEAD.format(title_suffix="")
        self.assertIn("g('kw-skin','command')", head)
        self.assertIn("s==='glass'?'side':g('kw-nav','side')", head)

    def test_the_style_can_be_chosen_everywhere(self):
        for html in (SERVER._look_menu_items(), SERVER.render_look_panel(), SERVER.render_look_panel_compact()):
            self.assertIn('data-look="skin" data-value="glass"', html)
        self.assertIn(">Glass</button>", SERVER.localize_html(SERVER.render_look_panel(), "en"))

    def test_the_menu_shows_the_same_entries_with_closed_groups(self):
        menu = self.menu()
        self.assertEqual(re.findall(r'<a class="gl-item" href="([^"]+)"', menu), [item[0] for item in SERVER._nav_items()])
        self.assertEqual(len(re.findall(r'class="gl-group" data-group="[^"]+" data-closed', menu)), len(SERVER.NAV_GROUPS))
        self.assertIn('aria-expanded="false" aria-controls="glassGroup0" data-active', menu)
        self.assertEqual(menu.count('aria-current="page"'), 1)

    def test_the_update_count_and_status(self):
        self.assertNotIn("gl-badge", self.menu())
        self.assertIn('data-tone="ok"', self.menu())
        SERVER._update_cache["latest"] = {"latest_version": "1.30.0"}
        menu = self.menu()
        self.assertEqual(menu.count('<span class="gl-badge">1</span>'), 2)
        self.assertIn('href="/updates" data-tone="info"', menu)
        english = SERVER.localize_html(menu, "en")
        for text in ("Fetch new data", "Unsaved changes are kept", "Search…", "Update ready", "Updates, 1 new update"):
            self.assertIn(text, english)

    def test_the_quick_button_only_reloads(self):
        self.assertNotIn("<form", self.menu())
        self.assertIn("location.reload()", GLASS.GLASS_JS)
        for js in (GLASS.GLASS_JS, GLASS.GLASS_BOOT):
            self.assertNotIn("fetch(", js)


if __name__ == "__main__":
    unittest.main()
