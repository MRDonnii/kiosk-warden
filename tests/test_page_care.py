"""The web part of automatic care: the shape of what the browser sends, and the pieces the store page takes in."""
import pathlib
import re
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_care  # noqa: E402
import page_care  # noqa: E402
import page_store  # noqa: E402


class Api(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(api_care.machine, "helper", return_value={"ok": True})
        self.helper = patch.start()
        self.addCleanup(patch.stop)

    def test_the_area_is_taken_in(self):
        self.assertNotIn("api_care", api_areas.BROKEN)
        self.assertIn(("care", "app"), api_areas.ACTIONS)
        self.assertIn("/api/care/status", api_areas.GET)

    def test_only_well_shaped_requests_reach_the_helper(self):
        bad = [(api_care.app, {"name": "../x", "backup": True, "update": "off"}),
               (api_care.app, {"name": "demo", "backup": "yes", "update": "off"}),
               (api_care.app, {"name": "demo", "backup": True, "update": "always"}),
               (api_care.settings, {"place": "/etc"}), (api_care.settings, {"daily": True}),
               (api_care.settings, {"proof": 1}),
               (api_care.restore, {"name": "demo", "file": "../../x", "place": "data"}),
               (api_care.restore, {"name": "demo", "file": "20260101-000000.tar.gz", "place": ["data"]}),
               (api_care.forget, {"name": "-x"})]
        for func, req in bad:
            self.assertEqual(func(req)[1], 400, req)
        self.assertEqual(api_care.backups({"id": ["--all"]})[1], 400)
        self.helper.assert_not_called()

    def test_what_is_sent_on(self):
        api_care.app({"name": "demo", "backup": True, "update": "auto", "extra": "x"})
        self.helper.assert_called_with(["care", "app", "demo"], {"backup": True, "update": "auto"}, timeout=90)
        api_care.settings({"place": "", "second": "usb", "daily": 7, "do": "care"})
        self.helper.assert_called_with(["care", "set"], {"place": "", "second": "usb", "daily": 7}, timeout=60)
        api_care.restore({"name": "demo", "file": "20260101-000000.tar.gz", "place": "data"})
        self.helper.assert_called_with(["care", "restore", "demo", "20260101-000000.tar.gz", "data"], timeout=60)


class Page(unittest.TestCase):
    def test_the_store_page_takes_the_section_in(self):
        self.assertIn('id="apCare"', page_store.render(None))
        self.assertIn(page_care.JS, page_store.JS)
        self.assertIn("Automatisk pleje", page_store.EN)

    def test_every_sentence_of_the_helper_has_english(self):
        source = (ROOT / "rootsrc" / "71_care.py").read_text(encoding="utf-8")
        english = {**api_areas.EN, **page_store.EN}  # everything the store page can translate with
        said = re.findall(r'(?:Refused|CareLimit|CareStop)\("([^"{]+)"\)', source)
        said += re.findall(r'"((?:Sprunget|Ikke |Den |Der |Backuppen|Appen|Reserven|Det )[^"{]*)"', source)
        missing = sorted({s for s in said if re.search("[a-zæøå] ", s) and s not in english
                          and not any(k.startswith(s) for k in english)})
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
