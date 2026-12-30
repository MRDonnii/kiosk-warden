"""One DOM, one menu, one set of pages: a theme is only CSS variables.

Also: every theme is readable, and every Danish text on the new pages has English."""

import importlib.util
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEBUI = ROOT / "webui"
sys.path.insert(0, str(WEBUI))
SPEC = importlib.util.spec_from_file_location("warden_server_theme", WEBUI / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
SHELL = SERVER.ui_shell
THEME = SHELL.ui_theme

# Text pairs that must reach WCAG AA (4.5:1), and marks and large shapes (3:1).
TEXT_PAIRS = ([(ink, ground) for ink in ("ink", "ink2") for ground in ("bg", "panel", "sunk", "ok-soft", "warn-soft", "bad-soft")]
              + [(tone, ground) for tone in ("ok", "warn", "bad", "accent") for ground in ("bg", "panel")]
              + [("bad", "bad-soft"), ("on-accent", "accent"), ("on-accent", "bad"), ("ok", "sunk")])
SHAPE_PAIRS = [("alt", "panel"), ("accent", "sunk"), ("warn", "sunk")]
BLOCK = r'(?::root|\[data-tid="\w+"\]|\[data-theme="\w+"\]\[data-mode="\w+"\])\s*\{[^}]*\}'  # all ui_theme.CSS may hold


def contrast(first, second):
    def light(colour):
        colour = colour.lstrip("#")
        colour = "".join(c * 2 for c in colour) if len(colour) == 3 else colour
        parts = [int(colour[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        red, green, blue = [p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    high, low = sorted((light(first), light(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def over(glass, ground):
    """The colour of an "rgba(r,g,b,a)" card lying on a picture colour."""
    red, green, blue, alpha = [float(v) for v in glass[glass.index("(") + 1:-1].split(",")]
    under = [int(ground[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(top * alpha + low * (1 - alpha)):02x}" for top, low in zip((red, green, blue), under))


def theme_blocks():
    return re.findall(r'\[data-theme="(\w+)"\]\[data-mode="(\w+)"\]\s*\{([^}]*)\}', THEME.CSS)


class ThemeIsOnlyVariablesTests(unittest.TestCase):
    def test_only_ui_theme_knows_about_themes(self):
        pattern = re.compile(r"data-(theme|mode|skin|tid)(?![-\w])|dataset\.(theme|mode|skin|tid)\b|kw-skin|data-nav=")
        for path in sorted(WEBUI.glob("*.py")):
            if path.name != "ui_theme.py":
                found = [line.strip()[:90] for line in path.read_text(encoding="utf-8").splitlines() if pattern.search(line)]
                self.assertEqual(found, [], f"{path.name} selects on the theme")

    def test_theme_blocks_hold_only_custom_properties(self):
        blocks = theme_blocks()
        self.assertEqual(len(blocks), len(THEME.THEMES) * 2)
        self.assertEqual(re.sub(BLOCK, "", THEME.CSS).strip(), "")
        for block in re.findall(BLOCK, THEME.CSS):
            for declaration in filter(str.strip, block[block.index("{") + 1:-1].split(";")):
                self.assertTrue(declaration.strip().startswith("--"), f"{block[:40]}: {declaration}")

    def test_every_theme_defines_the_same_variables(self):
        for theme, mode, body in theme_blocks():
            names = [d.split(":")[0].strip()[2:] for d in body.split(";") if d.strip()]
            self.assertEqual(sorted(names), sorted(THEME.VARIABLES), f"{theme}/{mode}")

    def test_every_used_variable_is_defined(self):
        text = "".join(path.read_text(encoding="utf-8") for path in WEBUI.glob("*.py"))
        served = "".join(data.decode() for name, (_, data) in SHELL.STATIC_ASSETS.items() if name.endswith((".css", ".js")))
        defined = set(THEME.VARIABLES) | set(THEME.SCENE_VARIABLES) | set(THEME.CONSTANTS) | set(re.findall(r"--([a-z0-9-]+)\s*:", served + text))
        used = set(re.findall(r"var\(--([a-z0-9-]+)\)", served))
        self.assertEqual(sorted(used - defined), [])

    def test_every_time_of_day_is_readable(self):
        """Text stands on the sky itself (clock, date) and on the frosted cards over any part of the picture."""
        for name, _ in THEME.SCENES[1:]:
            scene = THEME.scene(name)
            self.assertEqual(len(scene), len(THEME.SCENE_VARIABLES), name)
            ink = scene["scene-ink"]
            for sky in ("sky1", "sky2"):
                ratio = contrast(ink, scene[sky])
                self.assertGreaterEqual(ratio, 4.5, f"{name}: text on {sky} is {ratio:.2f}")
            for ground in ("sky1", "sky2", "sky3", "back", "lit", "mid", "near", "deep", "lamp-amber", "lamp-red"):
                card = over(scene["glass"], scene.get(ground) or THEME.CONSTANTS[ground])
                ratio = contrast(ink, card)
                self.assertGreaterEqual(ratio, 4.5, f"{name}: text on a card over {ground} is {ratio:.2f}")
                for mark in ("glass-ok", "glass-warn", "glass-bad"):
                    ratio = contrast(scene[mark], card)
                    self.assertGreaterEqual(ratio, 3.0, f"{name}: {mark} on a card over {ground} is {ratio:.2f}")
        fixed = THEME.CONSTANTS
        for ink, ground in [("on-alarm", "alarm")] + [("tile-ink", f"tile{n}") for n in range(6)]:
            self.assertGreaterEqual(contrast(fixed[ink], fixed[ground]), 4.5, f"{ink} on {ground}")

    def test_contrast_is_at_least_aa(self):
        for theme, mode, body in theme_blocks():
            colours = dict((d.split(":")[0].strip()[2:], d.split(":", 1)[1].strip()) for d in body.split(";") if d.strip())
            for pairs, minimum in ((TEXT_PAIRS, 4.5), (SHAPE_PAIRS, 3.0)):
                for ink, ground in pairs:
                    ratio = contrast(colours[ink], colours[ground])
                    self.assertGreaterEqual(ratio, minimum, f"{theme}/{mode}: {ink} on {ground} is {ratio:.2f}")


class SamePageInEveryThemeTests(unittest.TestCase):
    """The server cannot even know the theme (it lives in the browser), and the theme
    script only sets attributes: so menu and content are the same in all of them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = SERVER.KIOSK_DIR
        SERVER.KIOSK_DIR = self.tmp.name
        self.addCleanup(setattr, SERVER, "KIOSK_DIR", old)
        self.conf = dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE="da", WEBUI_USERNAME="admin")

    def pages(self):
        for page in SHELL.PAGES:
            for path in (page["path"], *page["also"]):
                yield path, SERVER.render_page(path, self.conf)

    def test_theme_script_never_changes_content(self):
        for forbidden in ("innerHTML", "textContent", "appendChild", "createElement", "removeChild", ".remove(", "classList", ".style"):
            self.assertNotIn(forbidden, THEME.BOOT)

    def test_server_html_carries_no_theme(self):
        for path, html in self.pages():
            self.assertNotRegex(html, r"<html[^>]*data-", path)
            self.assertNotRegex(html, r"<body[^>]*data-(theme|mode|skin)", path)

    def test_every_page_has_the_same_menu(self):
        menus = set()
        for path, html in self.pages():
            start = html.index('<nav class="kw-nav')
            menu = html[start:html.index("</nav>", start)]
            menus.add(re.sub(r' aria-current="page"| hidden(?=>)', "", menu))
        self.assertEqual(len(menus), 1)
        menu = menus.pop()
        self.assertEqual(re.findall(r'class="kw-item" href="([^"]+)"', menu), [page["path"] for page in SHELL.DOCK])


class EnglishTests(unittest.TestCase):
    def scripts(self):
        yield "ui_base", SHELL.ui_base.JS, SHELL.ui_base.EN
        yield "ui_shell", SHELL.JS, SHELL.EN
        yield "ui_status", SHELL.ui_status.JS, SHELL.ui_status.EN
        for page in SHELL.PAGES:
            module = page["module"]
            yield module.__name__, module.JS, module.EN

    def test_every_js_text_has_english(self):
        english = SHELL.english()
        for name, code, _ in self.scripts():
            code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
            called = set(re.findall(r"\bt\('((?:[^'\\\n]|\\.)*)'", code))
            literals = set(re.findall(r"'((?:[^'\\\n]|\\.)*)'", code))
            danish = {text for text in literals if re.search("[æøåÆØÅ]", text)}
            self.assertEqual(sorted(text for text in called | danish if text not in english), [], name)

    def test_frame_and_overview_have_no_danish_left_in_english(self):
        conf = dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE="en", WEBUI_USERNAME="admin")
        for page in SHELL.PAGES:
            html = SERVER.localize_html(SERVER.render_page(page["path"], conf), "en")
            frame = html[html.index("<body"):html.index('<div class="kw-page">')] + html[html.index("</main>"):]
            if page["key"] in ("home", "overview"):
                frame = html[html.index("<body"):]
            visible = re.sub(r'<script.*?</script>|data-keywords="[^"]*"', "", frame, flags=re.S)
            self.assertEqual(re.findall(r"[^<>\"]*[æøåÆØÅ][^<>\"]*", visible), [], page["key"])


if __name__ == "__main__":
    unittest.main()
