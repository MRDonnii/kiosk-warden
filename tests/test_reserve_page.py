"""The reserve page: what it says for each state (run in node with a stand-in for KW), and that
every sentence the root helper can answer with has English."""

import ast
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
sys.path.insert(0, str(ROOT / "tests"))
import fake_machine  # noqa: E402
import page_reserve  # noqa: E402
import ui_base  # noqa: E402

STAND_IN = r"""
var data=JSON.parse(require('fs').readFileSync(0,'utf8')),verdicts=[],subscriber;
var box={classList:{toggle:function(){}},querySelector:function(){return null}};
var document={getElementById:function(){return box}};
function node(tag,props){var kids=Array.prototype.slice.call(arguments,2);
  return {textContent:kids.map(function(k){return k&&k.textContent!==undefined?k.textContent:typeof k==='string'?k:''}).join('')}}
var t=function(s){for(var i=1;i<arguments.length;i++)s=s.split('{'+(i-1)+'}').join(String(arguments[i]));return s};
var el=node;
var KW={say:function(s){return s||''},icon:function(){return {textContent:''}},region:function(){},clock:function(){return 'kl'},
  toast:function(){},verdict:function(b,o){verdicts.push(o)},store:{on:function(fn){subscriber=fn},refresh:function(){}},
  dialog:function(){return {set:function(){},close:function(){},body:{},foot:{}}}};
function run(){
/*PAGE*/
}
var out=data.map(function(d){verdicts=[];run();d.forEach(function(step){subscriber(step)});
  var v=verdicts[verdicts.length-1];return {kind:v.kind,title:v.title,text:v.text,buttons:(v.actions||[]).map(function(a){return a.textContent})}});
process.stdout.write(JSON.stringify(out));
"""


def server_data(scene, **run):
    state = fake_machine.demo_state(scene)
    fake_machine.reserve_tick(state)
    server = state["list"]
    server["reserve"].update(run)
    return {"server": server, "error": "", "at": 1000}


def finished(what, clear="ok", state="ok"):
    steps = [{"id": "clear", "name": "Reserven er helt stoppet", "state": clear, "text": ""}]
    return {"what": what, "state": state, "started": 2_000_000_000, "finished": 2_000_000_000, "error": "Noget gik galt", "steps": steps}


@unittest.skipUnless(shutil.which("node"), "node not installed")
class VerdictTests(unittest.TestCase):
    def test_the_witness_adds_words_but_never_locks(self):
        silent, differ, agree = self.judge([server_data("dommertavs")], [server_data("dommeruenig")], [server_data("klar")])
        self.assertEqual((silent["kind"], silent["title"]), ("warn", "Reserven kræver opmærksomhed"))
        self.assertIn("svarer ikke", silent["text"])
        self.assertIn("nede", differ["text"])
        self.assertEqual((agree["kind"], agree["title"]), ("ok", "Reserven er klar"))
        down = server_data("nede")
        down["server"]["reserve"]["witness"] = server_data("dommeruenig")["server"]["reserve"]["witness"]
        down["server"]["reserve"]["ready"] = False
        verdict = self.judge([down])[0]
        self.assertEqual((verdict["title"], verdict["buttons"]), ("Hovedserveren er nede", ["Overtag…"]))
        self.assertIn("Reserven er klar", verdict["text"])

    def judge(self, *cases):
        script = STAND_IN.replace("/*PAGE*/", page_reserve.JS)
        done = subprocess.run(["node", "-e", script], input=json.dumps(cases), capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_one_sentence_for_every_state(self):
        scenes = ["klar", "ikkeklar", "nede", "ukendt", "overtager", "koerer", "fare", "tilbage", "ingenreserve"]
        got = self.judge(*[[server_data(s)] for s in scenes])
        self.assertEqual([v["title"] for v in got], [
            "Reserven er klar", "Reserven er ikke klar", "Hovedserveren er nede", "Vi ved ikke, om hovedserveren kører",
            "Reserven overtager", "Reserven kører", "Fare: stop reserven nu", "Reserven giver tilbage", "Reserven er ikke sat op"])
        buttons = {s: " ".join(v["buttons"]) for s, v in zip(scenes, got)}
        for scene in ("klar", "ikkeklar", "ukendt"):
            self.assertIn("Overtag er låst", buttons[scene], scene)  # a note, not a button
        self.assertIn("Overtag…", buttons["nede"])
        self.assertIn("Stop reserven", buttons["fare"])
        self.assertIn("Stop reserven", buttons["overtager"])

    def test_the_main_server_is_only_to_be_started_after_a_green_clear_step(self):
        green, red, never = self.judge(
            [server_data("nede", run=finished("giveback"))],
            [server_data("nede", run=finished("giveback", "failed", "failed"))],
            [server_data("nede", run=finished("giveback", "waiting"))])
        self.assertIn("Start hovedserveren nu", green["title"])
        for verdict in (red, never):
            self.assertNotIn("Start hovedserveren nu", verdict["title"] + verdict["text"])

    def test_an_old_picture_is_never_news(self):
        good = server_data("klar")
        dropped = {"server": good["server"], "error": "Kunne ikke få forbindelse", "at": 20000}
        away = {"server": {"ok": False, "error": "Maskinen svarede ikke i tide."}, "error": "", "at": 20000}
        for verdict in self.judge([good, dropped], [good, away]):
            self.assertEqual((verdict["kind"], verdict["title"]), ("unk", "Vi har mistet forbindelsen"))
            self.assertNotIn("Overtag…", verdict["buttons"])


class HelperTextTests(unittest.TestCase):
    FUNCTIONS = {"require_main_down", "guard_single", "item_problems", "guard_item", "start_item", "stop_item", "reserve_run",
                 "take_over", "hand_back", "reserve_start", "test_item", "test_start", "test_run", "reserve_status", "reserve_background"}

    def sentences(self):
        tree = ast.parse((ROOT / "scripts" / "machine-root.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in self.FUNCTIONS]
        nodes += [n.value for n in tree.body if isinstance(n, ast.Assign)
                  and any(getattr(t, "id", "") in ("RESERVE_BUSY", "MAIN_BACK", "BROKEN") for t in n.targets)]
        inside_fstring = {id(part) for n in nodes for j in ast.walk(n) if isinstance(j, ast.JoinedStr) for part in j.values}
        docs = {id(n.body[0].value) for n in nodes if isinstance(n, ast.FunctionDef) and isinstance(n.body[0], ast.Expr)}
        for top in nodes:
            for n in ast.walk(top):
                if isinstance(n, ast.JoinedStr):
                    text = "".join(v.value if isinstance(v, ast.Constant) else "{0}" for v in n.values)
                elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in inside_fstring | docs:
                    text = n.value
                else:
                    continue
                if " " in text.strip() and (text[0].isupper() or text.startswith("{0}")) and not text.startswith("standby"):
                    yield text + "{0}" if text.endswith(": ") else text

    def test_every_reserve_sentence_of_the_helper_has_english(self):
        plain = lambda text: re.sub(r"\{\d\}", "{}", text)
        known = {plain(key) for key in {**ui_base.EN, **page_reserve.EN}}
        found = list(self.sentences())
        self.assertGreater(len(found), 30)
        self.assertEqual(sorted({s for s in found if plain(s) not in known}), [])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_sentences_with_names_and_numbers_are_translated(self):
        say = ui_base.JS[ui_base.JS.index("var patterns=null;"):ui_base.JS.index("function add(node,kid)")]
        script = ("var KW={lang:'en'},BUILD={dict:" + json.dumps(page_reserve.EN) + "};"
                  "var t=function(s){return BUILD.dict[s]||s};" + say +
                  "process.stdout.write(JSON.stringify(JSON.parse(process.argv[1]).map(KW.say)))")
        sentences = ["2 af 3 kører. Zigbee startede, men stoppede igen. Se loggen.", "Kopien er 81 timer gammel.",
                     "Home Assistant startede, men svarer ikke efter 300 sekunder.", "noget docker selv skrev"]
        done = subprocess.run(["node", "-e", script, json.dumps(sentences)], capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(done.stdout or "null"), [
            "2 of 3 running. Zigbee started but stopped again. Read the log.", "The copy is 81 hours old.",
            "Home Assistant started but does not answer after 300 seconds.", "noget docker selv skrev"], done.stderr)


if __name__ == "__main__":
    unittest.main()
