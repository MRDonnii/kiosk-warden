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


def part(code, start, end):
    begin = code.index(start)
    return code[begin:code.index(end, begin)]


def in_node(script):
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise AssertionError(done.stderr[:800])
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class OldServerPartTest(unittest.TestCase):
    """Kiosk Warden is updated, and nobody has pressed the button for the server part yet: it refuses the new commands."""
    ROWS = [{"id": "a", "name": "Anna", "on": True, "state": ["ok", "Kører"]}, {"id": "b", "name": "Bo", "on": False, "state": ["bad", "Fejl"]}]

    def said(self, old, rows, apps="null", what="sentence(rows)"):
        js = page_store.JS
        script = ("var t=function(s){for(var i=1;i<arguments.length;i++)s=s.split('{'+(i-1)+'}').join(String(arguments[i]));return s},"
                  "el=function(tag,props){return props.href||tag},button=function(s){return s},retry=function(){return 'igen'},go=function(){},"
                  "composeMissing=function(){return true},"
                  "S={d:{ok:true,docker:{installed:true,ok:true}},err:'',apps:%s,appsErr:'x',appsOld:false,storeErr:''},rows=%s,answers={};"
                  "function load(key,url,done){done(null,{message:'Ukendt handling',raw:%s})}"
                  % (apps, json.dumps(rows), json.dumps("Ukendt handling" if old else "Tiden er gået")))
        script += part(js, "function loadApps(){", "function loadFeatures(){") + part(js, "function trouble(){", "/* the first visit")
        script += part(js, "function moreButton(){", "function diskNote(){")
        return in_node(script + f"loadStore();if({json.dumps(apps == 'null')})loadApps();process.stdout.write(JSON.stringify({what}))")

    def test_my_apps_still_says_what_runs_and_points_to_the_update(self):
        fine, bad = self.said(True, self.ROWS[:1]), self.said(True, self.ROWS)
        self.assertEqual((fine["kind"], fine["title"], fine["actions"]), ("ok", "1 app kører", ["/updates"]))
        self.assertEqual((bad["kind"], bad["title"], bad["actions"]), ("bad", "Bo kræver opmærksomhed", ["/updates"]))
        for said in (fine, bad):
            self.assertIn("Serverdelen venter på en opdatering", said["text"])

    def test_the_store_points_to_the_update(self):
        said = self.said(True, [], what="waitsForUpdate()")
        self.assertEqual((said["title"], said["actions"]), ("Serverdelen venter på en opdatering", ["/updates"]))
        for name in ("shop", "own"):
            self.assertIn("var why=trouble()||waitsForUpdate()", part(page_store.JS, f"function {name}(){{", "\n}\n"), name)

    def test_another_error_is_still_an_error(self):
        said = self.said(False, self.ROWS)
        self.assertEqual((said["kind"], said["title"]), ("unk", "Vi ved ikke, hvad der kører"))
        self.assertIsNone(self.said(False, [], what="waitsForUpdate()"))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class HomeTest(unittest.TestCase):
    def test_an_https_app_opens_as_https_from_its_icon(self):
        script = ("var location={protocol:'http:',hostname:'kiosk'};" + part(page_home.JS, "function address(", "/* The one list")
                  + "process.stdout.write(JSON.stringify([address({port:9443,path:'/',scheme:'https'}),address({port:81,path:'/a',scheme:'http'}),"
                    "address(82),address(9443,true,'/x'),address({port:0}),address({port:83,scheme:'javascript'})]))")
        self.assertEqual(in_node(script), ["https://kiosk:9443/", "http://kiosk:81/a", "http://kiosk:82/", "https://kiosk:9443/x", None,
                                           "http://kiosk:83/"])

    def test_the_status_line_always_leads_to_the_overview(self):
        self.assertIn('class="hm-status" id="hmStatus" href="/overview"', SERVER.render_page("/", dict(SERVER.DEFAULTS, UI_LANGUAGE="da")))
        script = ("var a={href:'/overview',setAttribute:function(k,v){this[k]=v},classList:{toggle:function(){}}},$=function(){return a},"
                  "KW={region:function(){}};" + part(page_home.JS, "function status(state){", "/* ---------- the apps")
                  + "status({kind:'warn',lamp:'amber',sentence:['warn','x','y',[{getAttribute:function(){return '/reserve'}}]]});"
                    "process.stdout.write(JSON.stringify(a.href))")
        self.assertEqual(in_node(script), "/overview")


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
