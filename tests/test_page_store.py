"""The page "Butik" (webui/page_store.py) and what changed around it: the move from /apps, the Danish app texts, the size
limit for a pasted compose file, the job words and the home screen's icon menu."""
import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
SPEC = importlib.util.spec_from_file_location("warden_server_store", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
MACHINE = SERVER.machine
SHELL = SERVER.ui_shell
import api_apps  # noqa: E402
import page_apps  # noqa: E402
import page_home  # noqa: E402
import page_store  # noqa: E402
import ui_base  # noqa: E402


class PageTest(unittest.TestCase):
    def test_the_store_is_the_only_page_for_apps(self):
        self.assertIs(SHELL.page_for("/store")["module"], page_store)
        self.assertIsNone(SHELL.page_for("/apps"))
        self.assertFalse(hasattr(page_apps, "render"))  # page_apps is a part of the store's script, not a page

    def test_the_library_is_inside_the_page_script(self):
        self.assertIn(page_apps.JS, page_store.JS)
        for name in ("appVerb", "containerVerb", "serviceVerb", "openContainer", "openBackups", "openEdit", "openForm", "fromCatalog"):
            self.assertIn(f"function {name}(", page_apps.JS)
            self.assertGreater(page_store.JS.count(name + "("), 1, f"{name} is never used")

    def test_no_text_from_the_machine_or_the_store_becomes_html(self):
        for code in (page_store.JS, page_home.JS):
            for risky in ("innerHTML", "insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function"):
                self.assertNotIn(risky, code)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_scripts_parse(self):
        for module in (page_store, page_home):
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8") as fh:
                fh.write("(function(){var KW=window.KW,t=KW.t,el=KW.el;\n" + module.JS + "\n})();")
                fh.flush()
                done = subprocess.run(["node", "--check", fh.name], capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, module.__name__ + ": " + done.stderr[:600])


class DanishTest(unittest.TestCase):
    def test_at_least_forty_apps_have_danish_words(self):
        self.assertGreaterEqual(len(page_store.DANISH), 40)
        for sid, texts in page_store.DANISH.items():
            self.assertRegex(sid, r"^[a-z0-9][a-z0-9-]{0,30}$")
            self.assertEqual(len(texts), 2, sid)
            self.assertTrue(all(isinstance(text, str) and text for text in texts), sid)
            self.assertLessEqual(len(texts[0]), 60, f"{sid}: the card has two short lines")

    def test_every_recommended_app_has_its_words_in_both_languages(self):
        for sid, (danish, english) in page_store.HERO.items():
            self.assertIn(sid, page_store.DANISH)
            self.assertEqual((len(danish), len(english)), (2, 2), sid)
            self.assertNotRegex(" ".join(english), "[æøåÆØÅ]", sid)

    def test_the_apps_the_machine_sets_up_itself_have_english(self):
        catalog = json.loads((ROOT / "catalog" / "apps.json").read_text(encoding="utf-8"))
        rows = catalog["apps"] if isinstance(catalog, dict) else catalog
        for row in rows:
            self.assertIn(row["description"], page_store.EN, row["id"])

    def test_every_word_in_the_script_has_english(self):
        known = {**ui_base.EN, **page_store.EN}
        literals = set(re.findall(r"'((?:[^'\\\n]|\\.)*)'", page_store.JS))
        words = {s for s in literals if re.search(r"[æøåÆØÅ]", s) and " " in s and not s.startswith(("/", "["))}
        words |= set(re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", page_store.JS))
        self.assertEqual(sorted(words - set(known)), [])
        # the home screen also borrows words other parts own; the server puts every page's words together
        words = set(re.findall(r"\bt\('((?:[^'\\]|\\.)*)'", page_home.JS))
        everyones = set(ui_base.EN).union(sys.modules["ui_status"].EN, *(getattr(page["module"], "EN", {}) for page in SHELL.PAGES if page["module"]))
        self.assertEqual(sorted(words - everyones), [])


class SizeTest(unittest.TestCase):
    def action(self, do, verb, size, key="compose"):
        return MACHINE.api_action(json.dumps({"do": do, "verb": verb, "name": "x", "spec": {key: "a" * size}}))

    def test_only_an_app_of_several_containers_may_send_more(self):
        for do, verb in (("app", "install"), ("stack", "remove"), ("docker", "start"), ("store", "refresh")):
            self.assertEqual(self.action(do, verb, MACHINE.MAX_SPEC)[1], 413, (do, verb))
        self.assertEqual(MACHINE.api_action("x" * (MACHINE.MAX_COMPOSE_SPEC + 1))[1], 413)

    def test_a_compose_file_may_be_400_kb_and_no_more(self):
        saved = MACHINE.helper
        self.addCleanup(setattr, MACHINE, "helper", saved)
        sent = []
        MACHINE.helper = lambda args, *rest, **kw: sent.append(args) or {"ok": True}
        for verb in ("check", "install", "edit"):
            spec = {"id": "my-app", "name": "My app", "compose": "a" * api_apps.COMPOSE_BYTES}
            self.assertEqual(MACHINE.api_action(json.dumps({"do": "stack", "verb": verb, "name": "my-app", "spec": spec}))[1], 200, verb)
            spec["compose"] += "a"
            reply, status = MACHINE.api_action(json.dumps({"do": "stack", "verb": verb, "name": "my-app", "spec": spec}))
            self.assertEqual((status, reply["ok"]), (413, False), verb)
            self.assertIn(reply["error"], api_apps.EN)
        self.assertEqual(len(sent), 3)


class WordsTest(unittest.TestCase):
    KINDS = ("stack-install", "stack-edit", "stack-update", "stack-backup", "stack-restore", "store-refresh", "feature-install")

    def test_every_new_job_kind_has_its_three_names_in_both_languages(self):
        for table in ("JOB_DOING", "JOB_FAILED", "JOB_TITLE"):
            body = re.search(r"var %s=\{(.*?)\};" % table, ui_base.JS, re.S).group(1)
            found = dict(re.findall(r"'?([a-z-]+)'?:'([^']*)'", body))
            for kind in self.KINDS:
                self.assertIn(kind, found, table)
                self.assertIn(found[kind], ui_base.EN, f"{table} {kind}")

    def test_a_nested_job_error_is_english_all_the_way_through(self):
        for text in ("Appen bliver ved med at genstarte. Se appens log. Intet er installeret.",
                     "Tjenesten database kører ikke. Se appens log. Intet er installeret.",
                     "Disken er fuld. Intet er installeret."):
            self.assertNotRegex(SERVER.localize_html(text, "en"), r"[æøå]|Intet|appens")


if __name__ == "__main__":
    unittest.main()
