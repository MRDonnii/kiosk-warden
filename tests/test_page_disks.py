"""The page "Drev": every text has English, nothing is written as HTML, every state is handled and no action is
offered that the server does not know."""
import importlib.util
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEBUI = ROOT / "webui"
sys.path.insert(0, str(WEBUI))
SPEC = importlib.util.spec_from_file_location("warden_server_disks", WEBUI / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
import api_disks  # noqa: E402
import api_folderbackup  # noqa: E402
import api_netdrives  # noqa: E402
import api_shares  # noqa: E402
import page_disks  # noqa: E402

CODE = re.sub(r"/\*.*?\*/", "", page_disks.JS, flags=re.S)


def literals():
    return re.findall(r"'((?:[^'\\\n]|\\.)*)'", CODE)


class DisksPageTests(unittest.TestCase):
    def conf(self, language):
        return dict(SERVER.DEFAULTS, KIOSK_NAME="Test", KIOSK_ID="test", UI_LANGUAGE=language, WEBUI_USERNAME="admin")

    def test_page_is_registered_and_served(self):
        self.assertIs(SERVER.ui_shell.page_for("/disks")["module"], page_disks)
        html = SERVER.render_page("/disks", self.conf("da"))
        for ident in ("dkTop", "dkPlaces", "dkNew", "dkOther", "dkShares", "dkPeople", "delt", "personer"):
            self.assertIn(f'id="{ident}"', html)

    def test_every_text_has_english(self):
        english = SERVER.ui_shell.english()
        called = re.findall(r"\bt\('((?:[^'\\\n]|\\.)*)'", CODE)
        danish = [text for text in literals() if re.search("[æøåÆØÅ]", text)]
        self.assertEqual(sorted({text for text in called + danish if text not in english}), [])
        # texts that reach t() through a table or a list
        for table in re.findall(r"(?:var (?:ENDED|HEALTH|FORMAT_STEPS|INSTALL_STEPS)=|var names=)([\[{].*?[\]}]);", CODE, re.S):
            for text in re.findall(r"'((?:[^'\\]|\\.)*)'", table):
                if " " in text or text[:1].isupper():
                    self.assertIn(text, english)
        for _, label, words in page_disks.SEARCH:
            self.assertIn(label, english)
            self.assertIn(words, english)

    def test_html_has_no_danish_left_in_english(self):
        html = SERVER.localize_html(SERVER.render_page("/disks", self.conf("en")), "en")
        body = html[html.index('<div class="kw-page">'):html.index("</main>")]
        self.assertEqual(re.findall(r"[^<>\"]*[æøåÆØÅ][^<>\"]*", body), [])

    def test_never_writes_html(self):
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(forbidden, page_disks.JS)

    def test_every_action_it_posts_is_known(self):
        known = set(api_disks.ACTIONS) | set(api_shares.ACTIONS) | {("feature", "install")}
        known |= set(api_netdrives.ACTIONS) | set(api_folderbackup.ACTIONS)
        posted = set()
        for do, verb in re.findall(r"do:'([a-z-]+)',verb:([^,}]+)", CODE):
            posted |= {(do, name) for name in re.findall(r"'([a-z-]+)'", verb)}
        self.assertEqual(posted - known, set())
        for do, verb in (("disks", "adopt"), ("disks", "release"), ("disks", "format"), ("share", "setup"), ("share", "add"),
                         ("share", "edit"), ("share", "remove"), ("share", "rights"), ("share", "empty"),
                         ("share-user", "add"), ("share-user", "password"), ("share-user", "remove"),
                         ("share-user", "enable"), ("share-user", "disable"), ("feature", "install")):
            self.assertIn((do, verb), posted)

    def test_every_address_it_reads_is_known(self):
        known = set(api_disks.GET) | set(api_shares.GET) | {"/api/apps/features"}
        # network drives and folder copies are put into this page; the folder picker reads the files page's addresses
        known |= set(api_netdrives.GET) | set(api_folderbackup.GET) | {"/api/files/roots", "/api/files/list"}
        read = {url.split("?")[0] for url in re.findall(r"(?:once|KW\.get)\('(/api/[^']+)'", CODE)}
        self.assertEqual(read - known, set())

    def test_states_are_handled(self):
        for text in ("Henter drevene…", "Henter delte mapper…", "Serverdelen er for gammel til drevene",
                     "Serverdelen opdaterer sig selv…", "Drevene kan ikke læses lige nu", "Det viste er fra kl. {0}.",
                     "Deling er ikke installeret endnu", "Installerer deling", "Installationen mislykkedes",
                     "Deling er installeret, men ikke slået til", "Delingen kører ikke", "Ingen mapper er delt endnu",
                     "Der er intet sted at dele fra endnu", "Ingen personer endnu", "Klargøringen af disken mislykkedes",
                     "Drevet {0} er ikke sat i", "Retter rettigheder", "Tømmer papirkurven"):
            self.assertIn(text, literals(), text)
        for word in ("missing", "Ukendt handling", "reason==='old'", "updating", "broken", "bad_places", "format_reason",
                     "needs_rights", "password_set"):
            self.assertIn(word, CODE, word)

    def test_erasing_needs_the_serial_number_typed(self):
        erase = CODE[CODE.index("function erase(disk)"):CODE.index("function release(")]
        self.assertIn("serial.input.value.trim()===disk.serial", erase)
        self.assertIn("serial:serial.input.value.trim()", erase)  # what was typed, never the listed number
        for shown in ("disk.model", "disk.size", "disk.serial", "disk.parts"):
            self.assertIn(shown, erase)

    def test_colours_come_from_the_variables(self):
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b(?![\w-])", page_disks.CSS), [])


if __name__ == "__main__":
    unittest.main()
