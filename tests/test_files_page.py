"""The page "Filer": every text has English, nothing is written as HTML, every state is handled and nothing is
asked of the server that it does not know."""
import ast
import importlib.util
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEBUI = ROOT / "webui"
sys.path.insert(0, str(WEBUI))
SPEC = importlib.util.spec_from_file_location("warden_server_files_page", WEBUI / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
import api_files  # noqa: E402
import page_files  # noqa: E402

CODE = re.sub(r"/\*.*?\*/", "", page_files.JS, flags=re.S)
STRING = r"'((?:[^'\\\n]|\\.)*)'"


def literals(code):
    return [text.replace("\\'", "'") for text in re.findall(STRING, code)]


def function(name):
    """The source of one top-level function in the page's script."""
    found = re.search(rf"^function {name}\(.*?(?=^(?:function|var) |\Z)", CODE, re.S | re.M)
    assert found, name
    return found.group(0)


class FilesPageTests(unittest.TestCase):
    def conf(self, language):
        return dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE=language, WEBUI_USERNAME="admin")

    def test_page_is_registered_and_starts_in_a_loading_state(self):
        self.assertIs(SERVER.ui_shell.page_for("/files")["module"], page_files)
        html = SERVER.render_page("/files", self.conf("da"))
        self.assertIn('id="fi"', html)
        self.assertIn("Henter filerne…", html)
        english = SERVER.localize_html(SERVER.render_page("/files", self.conf("en")), "en")
        self.assertIn("Fetching the files…", english)

    def test_every_text_has_english(self):
        english = SERVER.ui_shell.english()
        called = re.findall(r"\bt\(" + STRING, CODE)
        danish = [text for text in literals(CODE) if re.search("[æøåÆØÅ]", text)]
        self.assertEqual(sorted({text for text in called + danish if text not in english}), [])
        # texts that reach t() through a table
        for name in ("JOB_DOING", "JOB_FAILED", "JOB_DONE", "SHORT"):
            table = re.search(rf"var {name}=(\{{.*?\}});", CODE, re.S)
            self.assertIsNotNone(table, name)
            for text in re.findall(r":" + STRING, table.group(1)):
                self.assertIn(text, english)
        for _, label, words in page_files.SEARCH:
            self.assertIn(label, english)
            self.assertIn(words, english)

    def test_texts_of_the_helper_about_shares_have_english(self):
        source = (ROOT / "rootsrc" / "65_shares.py").read_text(encoding="utf-8")
        why = ast.literal_eval(re.search(r"^SHARE_WHY = (\{.*?^\})", source, re.S | re.M).group(1))
        english = SERVER.ui_shell.english()
        self.assertEqual([text for text in why.values() if text and text not in english], [])

    def test_no_word_is_translated_two_ways(self):
        others = {}
        for path in sorted(WEBUI.glob("*.py")):
            module = sys.modules.get(path.stem)
            if module is not None and module is not page_files:
                others.update(getattr(module, "EN", {}))
        self.assertEqual({key: (value, others[key]) for key, value in page_files.EN.items()
                          if others.get(key, value) != value}, {})

    def test_nothing_is_written_as_html(self):
        for word in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                     "DOMParser", "createContextualFragment", "srcdoc"):
            self.assertNotIn(word, page_files.JS)

    def test_only_verbs_and_addresses_the_server_knows(self):
        verbs = set(re.findall(r"verb:'([a-z]+)'", CODE))
        verbs |= set(re.findall(r"transfer\('([a-z]+)'", CODE))  # move and copy travel as a variable
        self.assertEqual(sorted(verbs), sorted(verb for area, verb in api_files.ACTIONS if area == "files"))
        known = set(api_files.GET) | set(api_files.DOWNLOADS) | set(api_files.UPLOADS)
        used = {text.split("?")[0] for text in literals(CODE) if text.startswith("/api/files/")}
        self.assertEqual(sorted(used - known), [])
        self.assertEqual(sorted(known - used), [])
        self.assertEqual(sorted({text.split("?")[0] for text in literals(CODE) if text.startswith("/api/")} - known),
                         ["/api/disks/list", "/api/server/action", "/api/shares"])

    def test_missing_trash_is_recognised_by_the_helpers_own_words(self):
        words = literals(re.search(r"var NO_TRASH=\[(.*?)\];", CODE, re.S).group(1))
        self.assertEqual(len(words), 2)
        helper = (ROOT / "rootsrc" / "66_files.py").read_text(encoding="utf-8")
        for text in words:
            self.assertIn(text, api_files.EN)
            self.assertIn(text, helper)

    def test_every_state_is_handled(self):
        fatal = function("showFatal")
        self.assertIn("setupCommand()", fatal)                  # not installed
        self.assertIn("sudo ~/kiosk/setup-machine.sh", function("setupCommand"))
        self.assertIn("/helper-update", fatal)                  # too old
        self.assertIn("retryButton", fatal)                     # not answering
        content = function("drawContent")
        for text in ("fi-skel", "Mappen er tom", "Papirkurven er tom", "Intet fundet", "Mappen kan ikke vises",
                     "Mappen kan ikke åbnes", "Søgningen lykkedes ikke", "goneOf"):
            self.assertIn(text, content)
        banners = function("drawBanners")
        for text in ("stale", "folder.writable", "time_machine", "jobStrip", "jobFail", "Vis log"):
            self.assertIn(text, banners)
        self.assertIn("beforeunload", CODE)
        self.assertIn("webkitGetAsEntry", CODE)

    def test_every_button_has_a_name(self):
        for button in re.findall(r"el\('button',\{[^{}]*class:'iconbtn[^{}]*?onclick", CODE):
            self.assertIn("aria-label", button)


if __name__ == "__main__":
    unittest.main()
