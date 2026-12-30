"""The server in Home Assistant: the helper's "hass" part, the entities, the publisher and the settings. Only stand-ins."""
import importlib.util
import json
import os
import pathlib
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_hass  # noqa: E402
import hass_model as model  # noqa: E402
import root_build  # noqa: E402

_spec = importlib.util.spec_from_file_location("mqtt_server", ROOT / "scripts" / "mqtt-server.py")
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)

CONF = {"KIOSK_ID": "hall", "KIOSK_NAME": "Hall", "UI_LANGUAGE": "da", "MQTT_HOST": "127.0.0.1"}


def app(sid, state="running", update=None, control=True, kind="stack"):
    return {"id": sid, "name": sid.title(), "kind": kind, "state": state, "update": update, "control": control, "why": ""}


def data(apps=None, vms=None, busy=False, drives=None, reserve=None, backup=None):
    return {"state": {"apps": apps, "vms": vms, "backup": backup, "reserve_busy": busy}, "drives": drives,
            "reserve": reserve, "action": None}


def chosen(**kw):
    return model.settings({"enabled": True, **kw})


class Helper(unittest.TestCase):
    def setUp(self):
        self.m = m = root_build.load()
        self.conf = {"broken": False, "reserve": {"ha": {}}, "locked": {"locked"}}
        self.done = []
        records = [{"id": s, "name": s, "store_id": "x" if s == "web" else "", "sha": "1", "services": ["a"]}
                   for s in ("web", "locked", "holds")]
        specs = [{"id": "plain", "name": "Plain"}, {"id": "spare", "name": "Spare", "mode": "standby"}, {"id": "ha", "name": "HA"}]
        box = lambda name, **kw: {"name": name, "app": "", "state": "running", "running": True, "stack": "", "service": "a", **kw}
        self.items = [box("kw-web-a", stack="web"), box("locked", stack="holds"), box("plain", app="plain"), box("foreign")]
        m.containers = lambda: self.items
        m.stack_containers = lambda sid=None: [c for c in self.items if c["stack"] and sid in (None, c["stack"])]
        m.stack_all, m.all_specs = lambda: records, lambda: specs
        m.read_spec = lambda sid: next((s for s in specs if s["id"] == sid), None)
        m.store_versions = lambda: {"x": "2"}
        m.stack_backups = lambda record: [{"time": 100}] if record["id"] == "web" else []
        m.backups = lambda sid: []
        m.vm_records, m.vm_missing = lambda: [{"id": "box", "name": "Box"}], lambda full=False: False
        m.vm_states = lambda timeout=15: {m.vm_domain("box"): "running"}
        self.busy = False
        m.vm_reserve_active = lambda conf: self.busy
        m.settle_all = mock.Mock(side_effect=AssertionError("reading must not clean up"))
        for name in ("stack_simple", "app_simple", "vm_power"):
            setattr(m, name, lambda conf, verb, sid, _n=name: self.done.append((_n, verb, sid)))

    def test_state_only_reads_and_says_what_may_be_controlled(self):
        reply = self.m.hass_command(self.conf, ["hass", "state"])
        rows = {r["id"]: r for r in reply["apps"]}
        self.assertEqual({k for k, r in rows.items() if r["control"]}, {"web", "plain"})
        self.assertIs(rows["web"]["update"], True)
        self.assertIsNone(rows["plain"]["update"])
        self.assertFalse(rows["foreign"]["control"])
        self.assertEqual((reply["vms"][0]["state"], reply["backup"], reply["reserve_busy"]), ("running", {"at": 100}, False))

    def test_docker_silent_is_unknown_not_empty(self):
        def silent():
            raise self.m.Refused("Docker svarer ikke")
        self.m.containers = silent
        reply = self.m.hass_state(self.conf)
        self.assertIsNone(reply["apps"])
        self.assertEqual(len(reply["vms"]), 1)

    def test_control_reaches_only_what_may_be_controlled(self):
        for kind, sid in (("app", "web"), ("app", "plain"), ("vm", "box")):
            self.m.hass_command(self.conf, ["hass", "do", kind, "restart", sid])
        self.assertEqual(self.done, [("stack_simple", "restart", "web"), ("app_simple", "restart", "plain"), ("vm_power", "restart", "box")])
        self.done.clear()
        for args in (["app", "stop", "spare"], ["app", "start", "ha"], ["app", "stop", "locked"], ["app", "stop", "holds"],
                     ["app", "stop", "foreign"], ["vm", "stop", "nothere"], ["vm", "kill", "box"], ["app", "remove", "web"],
                     ["docker", "stop", "web"], ["app", "stop", "../web"]):
            with self.assertRaises(self.m.Refused, msg=args):
                self.m.hass_command(self.conf, ["hass", "do", *args])
        self.busy = True
        for args in (["app", "stop", "web"], ["vm", "start", "box"]):
            with self.assertRaises(self.m.Refused):
                self.m.hass_command(self.conf, ["hass", "do", *args])
        self.assertEqual(self.done, [])
        with self.assertRaises(self.m.Refused):
            self.m.hass_command(self.conf, ["hass", "do", "app", "stop"])

    def test_refusals_have_english(self):
        for text in (self.m.HASS_STANDBY, self.m.HASS_LOCKED, self.m.HASS_BUSY, self.m.HASS_UNKNOWN):
            self.assertIn(text, api_areas.EN)


class Entities(unittest.TestCase):
    def build(self, what, **kw):
        entities, read = model.build(CONF, chosen(**kw), what)
        return {e["topic"].split("/")[1] + "/" + e["topic"].split("/")[3]: e for e in entities}, read

    def test_only_sensors_until_control_is_switched_on(self):
        found, _ = self.build(data(apps=[app("web", update=True)], vms=[app("box", "off")]))
        self.assertFalse([k for k in found if k.startswith("button")])
        self.assertIn("binary_sensor/srv_app_web_update", found)
        found, _ = self.build(data(apps=[app("web"), app("no", control=False)]), control=True)
        self.assertEqual(sorted(k for k in found if k.startswith("button")),
                         [f"button/srv_app_web_{v}" for v in ("restart", "start", "stop")])
        self.assertEqual(len(found["button/srv_app_web_stop"]["config"]["availability"]), 2)

    def test_ids_never_meet_the_old_ones(self):
        found, _ = self.build(data(apps=[app("web")], backup={"at": None}))
        old = (ROOT / "scripts" / "mqtt-discovery.sh").read_text()
        self.assertNotIn("srv_", old)
        for entity in found.values():
            self.assertTrue(entity["config"]["unique_id"].startswith("hall_srv_"))
            for topic in entity["states"]:
                self.assertTrue(topic.startswith("home/kiosk/hall/server/"))
        self.assertNotEqual(model.slug("My.App"), model.slug("my_app"))

    def test_unknown_is_unknown(self):
        found, read = self.build(data(apps=[app("web", "unknown")], backup={"at": None}, drives={
            "disks": [{"id": "ata-1", "name": "D", "health": "unknown", "temperature": None}],
            "places": [{"id": "usb", "name": "USB", "total": None, "free": None}]}))
        self.assertNotIn("vms", read)
        values = {k: next(iter(e["states"].values())) for k, e in found.items()}
        self.assertEqual(set(values.values()), {"None"})

    def test_standby(self):
        item = {"name": "HA", "running": False, "copy": {"ok_at": 1000}, "problems": [{"level": "warn", "text": "gammel"}]}
        found, _ = self.build(data(reserve={"configured": True, "ready": False, "items": [item]}))
        values = list(found["sensor/srv_standby"]["states"].values())
        self.assertEqual(values[0], "Ikke klar")
        self.assertIn("HA: gammel", values[1])
        self.assertEqual(list(found["sensor/srv_standby_copy"]["states"].values()), ["1970-01-01T00:16:40+00:00"])
        found, read = self.build(data(reserve={"configured": False, "items": []}))
        self.assertEqual((found, "standby" in read), ({}, True))

    def test_the_card_names_the_entities(self):
        entities, _ = model.build(CONF, chosen(), data(apps=[app("web")]))
        text = model.card(CONF, entities)
        self.assertIn("- entity: sensor.hall_srv_app_web", text)
        self.assertIn('name: "Web"', text)
        self.assertIn("sensor.hall_memory_usage", text)

    def test_settings_take_only_booleans(self):
        self.assertEqual(model.settings({"control": "yes", "enabled": 1, "x": True}), model.DEFAULTS)
        self.assertFalse(model.DEFAULTS["enabled"] or model.DEFAULTS["control"])


class Recorder:
    def __init__(self):
        self.sock, self.sent = object(), []

    def publish(self, topic, payload, retain=True):
        self.sent.append((topic, payload))
        return True


class Publishing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder, self.now = tmp.name, [0.0]

    def publisher(self, **kw):
        self.client = Recorder()
        return server.Publisher(CONF, chosen(**kw), self.client, self.folder, lambda: self.now[0])

    def topic(self, p, end):
        return [payload for topic, payload in self.client.sent if topic.endswith(end)]

    def test_only_changes_and_a_heartbeat(self):
        p = self.publisher()
        p.data = data(apps=[app("web")])
        p.publish()
        first = len(self.client.sent)
        p.publish()
        self.assertEqual(len(self.client.sent), first)
        p.data = data(apps=[app("web", "stopped")])
        p.publish()
        self.assertEqual(self.client.sent[first:], [("home/kiosk/hall/server/app_web/state", "Stoppet")])
        self.now[0] = server.HEARTBEAT
        p.publish()
        self.assertGreaterEqual(len(self.client.sent), first * 2)

    def test_a_gone_app_is_removed_also_after_a_restart(self):
        p = self.publisher()
        p.data = data(apps=[app("web"), app("old")])
        p.publish()
        p = self.publisher()
        p.data = data()  # the apps cannot be read: they stay, as unknown
        p.publish()
        self.assertEqual(self.topic(p, "app_old/state"), ["None"])
        self.assertNotIn("", [payload for _, payload in self.client.sent if payload == ""])
        p.data = data(apps=[app("web")])
        p.publish()
        self.assertIn(("homeassistant/sensor/hall/srv_app_old/config", ""), self.client.sent)
        self.assertNotIn(("homeassistant/sensor/hall/srv_app_web/config", ""), self.client.sent)

    def test_buttons_go_away_with_control_and_work_only_when_allowed(self):
        p = self.publisher(control=True)
        p.data = data(apps=[app("web")])
        p.publish()
        self.assertIn("app:web:stop", p.controllable())
        self.assertEqual(self.topic(p, "server/control"), ["online"])
        p.data = data(apps=[app("web")], busy=True)
        p.publish()
        self.assertEqual(p.controllable(), set())
        self.assertEqual(self.topic(p, "server/control"), ["online", "offline"])
        p = self.publisher()
        p.data = data()
        p.publish()
        self.assertIn(("homeassistant/button/hall/srv_app_web_stop/config", ""), self.client.sent)

    def test_turned_off_takes_everything_away(self):
        p = self.publisher()
        p.data = data(apps=[app("web")])
        p.publish()
        p = self.publisher(enabled=False)
        self.assertTrue(p.remove_all())
        self.assertIn(("homeassistant/sensor/hall/srv_app_web/config", ""), self.client.sent)
        self.assertEqual(model.read_json(p.known_path), {})

    def test_commands(self):
        calls = []
        c = server.Commands("da", lambda args, timeout: calls.append(args) or {"ok": False, "error": "Nej"})
        allowed = {"app:web:stop"}
        self.assertFalse(c.press("app:web:start", allowed))
        self.assertTrue(c.press("app:web:stop", allowed))
        self.assertFalse(c.press("app:web:stop", allowed))
        c.one(c.todo.get())
        self.assertEqual((calls, c.done.get()), ([["hass", "do", "app", "stop", "web"]], "web: stop - Nej"))


class Broker:
    def __init__(self):
        from test_mqtt_publisher import read_packet
        self.read = read_packet
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen()
        self.port = self.server.getsockname()[1]
        self.conns, self.messages = [], []
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            self.conns.append(conn)
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        try:
            while True:
                head, body = self.read(conn)
                if head == 0x10:
                    conn.sendall(b"\x20\x02\x00\x00")
                elif head >> 4 == 3:
                    n = struct.unpack("!H", body[:2])[0]
                    self.messages.append((body[2:2 + n].decode(), body[2 + n:].decode()))
        except (OSError, EOFError):
            pass

    def send(self, topic, payload, retained=False):
        body = struct.pack("!H", len(topic)) + topic.encode() + payload.encode()
        self.conns[-1].sendall(bytes([0x30 | retained, len(body)]) + body)

    def wait(self, test, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if test():
                return True
            time.sleep(0.05)
        return False


HELPER = """import json, sys
open(sys.argv[0] + ".log", "a").write(" ".join(sys.argv[1:]) + "\\n")
app = {"id": "web", "name": "Web", "kind": "stack", "state": "running", "update": None, "control": True, "why": ""}
reply = {"apps": [app], "vms": [], "backup": {"at": None}, "reserve_busy": False} if sys.argv[1:] == ["hass", "state"] else {}
print(json.dumps({"ok": True, **reply}))
"""


class Service(unittest.TestCase):
    def test_the_whole_program_against_a_broker_that_restarts(self):
        broker = Broker()
        self.addCleanup(broker.server.close)
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            (home / "kiosk").mkdir()
            (home / "kiosk/kiosk.conf").write_text(f'KIOSK_ID="hall"\nMQTT_HOST="127.0.0.1"\nMQTT_PORT="{broker.port}"\n')
            model.write_json(home / "kiosk/mqtt-server.json", chosen(control=True, drives=False, standby=False))
            helper = home / "helper.py"
            helper.write_text(HELPER)
            run = ("import runpy,sys; sys.path.insert(0,%r); import machine; machine.HELPER=%r; machine.SUDO=[sys.executable];"
                   "sys.exit(runpy.run_path(%r)['main']())" % (str(ROOT / "webui"), str(helper), str(ROOT / "scripts/mqtt-server.py")))
            proc = subprocess.Popen([sys.executable, "-B", "-c", run], env={**os.environ, "HOME": tmp}, stderr=subprocess.DEVNULL)
            self.addCleanup(proc.wait)
            self.addCleanup(proc.kill)
            configs = lambda: [t for t, p in broker.messages if t.endswith("srv_app_web/config") and p]
            self.assertTrue(broker.wait(configs))
            log = lambda: (home / "helper.py.log").read_text()
            broker.send("home/kiosk/hall/server/command", "app:web:stop", retained=True)
            broker.send("home/kiosk/hall/server/command", "app:web:restart")
            self.assertTrue(broker.wait(lambda: "hass do app restart web" in log()))
            self.assertNotIn("hass do app stop", log())
            broker.messages.clear()
            broker.conns[-1].shutdown(socket.SHUT_RDWR)
            self.assertTrue(broker.wait(configs), "nothing was sent again after the broker came back")
            broker.messages.clear()
            broker.send("homeassistant/status", "online")
            self.assertTrue(broker.wait(configs))


class Settings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.patch(api_hass, "folder", lambda: tmp.name)
        self.calls = []
        self.patch(api_hass, "apply", lambda wanted: self.calls.append(wanted["enabled"]) or True)

    def patch(self, *args):
        p = mock.patch.object(*args)
        p.start()
        self.addCleanup(p.stop)

    def test_save(self):
        self.assertEqual(api_hass.save({"settings": {"apps": False}})[0], {"ok": True})
        self.assertEqual(self.calls, [])  # off stays off: no service is touched
        api_hass.save({"settings": {"enabled": True}})
        api_hass.save({"settings": {"enabled": False}})
        self.assertEqual(self.calls, [True, False])
        self.assertFalse(api_hass.chosen()["apps"])
        for bad in (None, {"enabled": "true"}, {"other": True}):
            self.assertEqual(api_hass.save({"settings": bad})[1], 400)
        self.assertFalse(api_hass.status()["alive"])


if __name__ == "__main__":
    unittest.main()
