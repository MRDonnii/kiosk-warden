"""The reserve page: what it says for each state (run in node with a stand-in for KW), and that
every sentence the root helper can answer with has English."""

import ast
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
sys.path.insert(0, str(ROOT / "tests"))
import fake_machine  # noqa: E402
import page_overview  # noqa: E402
import page_reserve  # noqa: E402
import ui_base  # noqa: E402
import ui_shell  # noqa: E402
import ui_status  # noqa: E402

RETURNING = ui_base.JS[ui_base.JS.index("KW.returning="):]
RETURNING = RETURNING[:RETURNING.index("\n};") + 4]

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
/*RETURNING*/
function run(){
/*PAGE*/
}
var out=data.map(function(d){verdicts=[];run();d.forEach(function(step){subscriber(step)});
  var v=verdicts[verdicts.length-1];return {kind:v.kind,title:v.title,text:v.text,buttons:(v.actions||[]).map(function(a){return a.textContent})}});
process.stdout.write(JSON.stringify(out));
""".replace("/*RETURNING*/", RETURNING)


# The sentence and the lamp (ui_status) with stand-ins, for the overview and the frame.
SENTENCE = ("var data=JSON.parse(require('fs').readFileSync(0,'utf8')),localStorage={getItem:function(){return null}};"
            "var t=function(s){for(var i=1;i<arguments.length;i++)s=s.split('{'+(i-1)+'}').join(String(arguments[i]));return s};"
            "var el=function(tag,props){return Array.prototype.slice.call(arguments,2)};"
            "var window={},KW=window.KW={t:t,el:el,say:function(s){return s||''},ago:String,clock:String,icon:String,shape:String};"
            + RETURNING + ui_status.JS)


def server_data(scene, **run):
    state = fake_machine.demo_state(scene)
    fake_machine.reserve_tick(state)
    server = state["list"]
    server["reserve"].update(run)
    return {"server": server, "error": "", "at": 1000}


def finished(what, clear="ok", state="ok"):
    steps = [{"id": "clear", "name": "Reserven er helt stoppet", "state": clear, "text": ""}]
    return {"what": what, "state": state, "started": 2_000_000_000, "finished": 2_000_000_000, "error": "Noget gik galt", "steps": steps}


def answers_again(seconds, **run):
    """The reserve runs, and the main server began to answer so long ago."""
    data = server_data("fare", **run)
    data["server"]["reserve"]["main"]["since"] = int(time.time() - seconds)
    return data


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

    def test_the_new_states(self):
        scenes = ["holdt", "genstartet", "syg", "ulaeselig"]
        held, dropped, sick, unread = self.judge(*[[server_data(s)] for s in scenes])
        self.assertEqual([v["title"] for v in (held, dropped, sick, unread)], [
            "Reserven bliver ved med at køre", "Reserven stoppede, da maskinen genstartede",
            "Hovedserveren svarer, men dens tjenester er døde", "Vi ved ikke, om reserven kører"])
        self.assertIn("Slip reserven…", held["buttons"])
        self.assertIn("Giv tilbage…", held["buttons"])
        self.assertEqual(dropped["buttons"], ["Overtag…"])
        self.assertIn("Sluk Hovedserver på knappen", sick["text"])
        self.assertEqual(sick["buttons"], ["Overtag er låst, til hovedserveren er slukket."])
        self.assertNotIn("Overtag…", unread["buttons"])
        danger = self.judge([server_data("fare")])[0]
        self.assertIn("Behold reserven…", danger["buttons"])
        self.assertIn("Behold reserven…", self.judge([server_data("koerer")])[0]["buttons"])

    def test_silent_but_not_surely_down_and_half_working(self):
        silent = server_data("ukendt")
        silent["server"]["reserve"]["main"]["alive"] = False
        half = server_data("koerer")
        half["server"]["reserve"]["items"][2].update(ready=False, problems=[{"level": "warn", "code": "service", "text": "HA kører, men ikke alt virker: x"}])
        empty = server_data("klar")
        empty["server"]["reserve"]["hold"] = {"at": 1, "by": "web"}
        silent, half, empty = self.judge([silent], [half], [empty])
        self.assertEqual((silent["kind"], silent["title"]), ("unk", "Hovedserveren svarer ikke lige nu"))
        self.assertIn("Overtag er låst", silent["buttons"][0])
        self.assertEqual((half["kind"], half["title"]), ("warn", "Reserven kører, men ikke alt virker"))
        self.assertIn("ikke alt virker: x", half["text"])
        self.assertEqual((empty["kind"], empty["title"]), ("bad", "Reserven er holdt, men intet kører her"))
        self.assertIn("Slip reserven…", empty["buttons"])
        self.assertIn("må starte sine egne igen", empty["text"])

    def test_a_main_server_on_its_way_back_is_not_a_danger_yet(self):
        soon, late, stuck = self.judge([answers_again(60)], [answers_again(1000)], [answers_again(60, run=finished("giveback", "failed", "failed"))])
        self.assertEqual((soon["kind"], soon["title"]), ("warn", "Hovedserveren er ved at komme tilbage"))
        self.assertEqual(soon["buttons"], ["Giv tilbage…", "Behold reserven…"])
        for verdict in (late, stuck):
            self.assertEqual((verdict["kind"], verdict["title"]), ("bad", "Fare: stop reserven nu"))

    def test_both_dialogs_say_that_changes_do_not_follow_back(self):
        page = page_reserve.JS + (";KW.shape=KW.steps=function(){return {textContent:''}};KW.dialog=function(o){return {set:function(part,nodes){"
                                  "if(part==='body')said.push(nodes.map(function(n){return n.textContent}).join(' '))},close:function(){},body:{}}};"
                                  "latest=facts(data[0][0]);ask('takeover');ask('giveback');")
        script = "var said=[];" + STAND_IN[:STAND_IN.index("var out=")].replace("/*PAGE*/", page) + "run();process.stdout.write(JSON.stringify(said))"
        done = subprocess.run(["node", "-e", script], input=json.dumps([[server_data("nede")]]), capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        take, back = json.loads(done.stdout)
        for text in (take, back):
            self.assertIn("Ændringer lavet på reserven følger ikke med tilbage", text)
        self.assertIn("går tabt", take)
        self.assertIn("skal laves igen på hovedserveren", back)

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


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewTests(unittest.TestCase):
    def node(self, script, data):
        done = subprocess.run(["node", "-e", script], input=json.dumps(data), capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_overview_tells_the_same(self):
        js = page_overview.JS
        part = js[js.index("var VERB="):js.index("function cable(")]
        script = SENTENCE + part + (
            "process.stdout.write(JSON.stringify(data.map(function(d){var f=facts(d);return [sentence(f)[0],sentence(f)[1],JSON.stringify(reserveBranch(f))]})))")
        scenes = {"holdt": ("warn", "Reserven er holdt", "Holdt i gang her"),
                  "genstartet": ("bad", "Reserven stoppede, da maskinen genstartede", "Stoppet af en genstart"),
                  "syg": ("bad", "Hovedserveren svarer, men dens tjenester er døde", ""),
                  "ulaeselig": ("unk", "Vi ved ikke, om reserven kører", "Ukendt, om den kører"),
                  "koerer": ("act", "Reserven har taget over", "Kører 3 ting"), "fare": ("bad", "Stop reserven nu", "samtidig")}
        got = self.node(script, [{**server_data(s), "overview": {"health": "ON", "screen": "on"}} for s in scenes])
        for (scene, (kind, title, branch)), row in zip(scenes.items(), got):
            self.assertEqual(row[:2], [kind, title], scene)
            self.assertIn(branch, row[2], scene)
        soon, late = self.node(script, [{**answers_again(s), "overview": {"health": "ON", "screen": "on"}} for s in (60, 1000)])
        self.assertEqual(soon[:2], ["warn", "Hovedserveren er ved at komme tilbage"])
        self.assertIn("på vej tilbage", soon[2])
        self.assertEqual(late[:2], ["bad", "Stop reserven nu"])

    def lamps(self, data):
        script = SENTENCE + ("process.stdout.write(JSON.stringify(data.map(function(d){var x=KW.status.lamp(d);"
                             "return [x.lamp,x.sentence[1],x.danger]})))")
        return self.node(script, data)

    def test_the_lamp_and_the_sentence_follow_the_same_rules(self):
        screen = {"overview": {"health": "ON", "screen": "on"}}
        empty = server_data("klar")
        empty["server"]["reserve"]["hold"] = {"at": 1, "by": "web"}
        fine = server_data("klar")
        fine["server"].update(jobs=[], services=[], user_services=[], apps=[])  # the demo has things that need a look
        unread = server_data("ulaeselig")
        unread["server"]["reserve"]["main"]["state"] = "unknown"
        scenes = {"warm": fine, "red": [server_data("nede"), server_data("fare"), server_data("genstartet"), empty],
                  "amber": [answers_again(60), server_data("syg"), server_data("ikkeklar"), server_data("holdt")],
                  "dim": [server_data("ukendt"), unread]}
        for colour, cases in scenes.items():
            for data, (got, title, _) in zip(cases if isinstance(cases, list) else [cases],
                                             self.lamps([{**d, **screen} for d in (cases if isinstance(cases, list) else [cases])])):
                self.assertEqual(got, colour, title)

    def test_an_old_server_part_is_said_when_nothing_else_is_wrong(self):
        fine, down = server_data("klar"), server_data("nede")
        for data in (fine, down):
            data["server"].update(jobs=[], services=[], user_services=[], apps=[], helper_old=True)
            data["overview"] = {"health": "ON", "screen": "on"}
        self.assertEqual([row[:2] for row in self.lamps([fine, down])],
                         [["amber", "Serverdelen venter på en opdatering"], ["red", "Hovedserveren svarer ikke"]])

    def test_the_danger_stays_when_the_machine_stops_answering(self):
        away = {"server": {"ok": False, "error": "Docker svarer ikke"}, "overview": {"health": "ON", "screen": "on"}}
        got = self.lamps([server_data("fare"), away, server_data("holdt"), away, server_data("klar")])
        self.assertEqual([danger for _, _, danger in got], [True, True, False, False, False])
        self.assertEqual(got[1][:2], ["red", "Stop reserven nu"])
        self.assertEqual([danger for _, _, danger in self.lamps([answers_again(60), answers_again(1000)])], [False, True])
        down = self.lamps([server_data("nede"), away])[1]
        self.assertEqual(down[:2], ["red", "Hovedserveren svarer ikke"])

    def test_the_frame_shows_the_bar_for_the_danger_only(self):
        js = ui_shell.JS
        part = js[js.index("var scene="):js.index("/* A window closes")]
        script = SENTENCE + (
            "var fn,bar={hidden:true},document={getElementById:function(i){return i==='kwDanger'?bar:null}},sessionStorage={getItem:function(){return null},setItem:function(){}},"
            "flag=function(){},store={on:function(f){fn=f}};") + part + (
            "process.stdout.write(JSON.stringify(data.map(function(d){fn(d);return bar.hidden})))")
        away = {"server": {"ok": False, "error": "Docker svarer ikke"}}
        self.assertEqual(self.node(script, [server_data("fare"), away, server_data("holdt"), away, server_data("klar")]), [False, False, True, True, True])

    def test_an_old_server_part_hides_hold(self):
        script = STAND_IN.replace("/*PAGE*/", page_reserve.JS)
        old = server_data("koerer")
        old["server"]["helper_old"] = True
        held = server_data("holdt")
        held["server"]["helper_old"] = True
        done = self.node(script, [[old], [held]])
        for verdict in done:
            self.assertNotIn("Behold reserven…", verdict["buttons"])
            self.assertNotIn("Slip reserven…", verdict["buttons"])
            self.assertIn("Giv tilbage…", verdict["buttons"])


class HelperTextTests(unittest.TestCase):
    FUNCTIONS = {"require_main_down", "guard_single", "item_problems", "guard_item", "start_item", "stop_item", "reserve_run",
                 "take_over", "hand_back", "reserve_start", "reserve_hold", "service_trouble", "test_item", "test_start", "test_run", "reserve_status", "reserve_background"}

    def sentences(self):
        tree = ast.parse((ROOT / "scripts" / "machine-root.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in self.FUNCTIONS]
        nodes += [n.value for n in tree.body if isinstance(n, ast.Assign)
                  and any(getattr(t, "id", "") in ("RESERVE_BUSY", "MAIN_BACK", "HELD", "BROKEN") for t in n.targets)]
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
