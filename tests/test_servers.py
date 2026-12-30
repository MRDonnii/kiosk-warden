"""The page "Servere": what may be contacted, what is concluded, and what is never shown. No network."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
import api_servers  # noqa: E402
import machine  # noqa: E402
import servers  # noqa: E402


def lookup(*addresses):
    return lambda *args, **kwargs: [(2, 1, 6, "", (address, 0)) for address in addresses]


class Sock:
    """A connection that says what it is told to, and remembers what was asked."""

    def __init__(self, *pieces):
        self.pieces, self.sent = list(pieces), b""

    def sendall(self, data):
        self.sent += data

    def recv(self, _size):
        return self.pieces.pop(0) if self.pieces else b""

    def settimeout(self, _value):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def machine_request(**extra):
    return {"name": "NAS", "host": "192.168.1.20", "checks": [{"kind": "ping"}, {"kind": "port", "port": "445", "label": "Deling"}], **extra}


class AddressTests(unittest.TestCase):
    def test_only_home_addresses(self):
        for good in ("192.168.1.20", "10.1.2.3", "172.16.0.9", "fd00::5", "::ffff:192.168.1.4"):
            self.assertTrue(servers.private(good), good)
        for bad in ("8.8.8.8", "127.0.0.1", "0.0.0.0", "169.254.169.254", "172.32.0.1", "::1", "fe80::1", "::ffff:8.8.8.8", "name"):
            self.assertFalse(servers.private(bad), bad)

    def test_a_name_with_any_public_address_is_not_used(self):
        self.assertEqual(servers.resolve("nas.local", lookup("192.168.1.5")), ("192.168.1.5", None))
        self.assertEqual(servers.resolve("evil.example", lookup("192.168.1.5", "8.8.8.8")), (None, "public"))
        self.assertEqual(servers.resolve("evil.example", lookup("127.0.0.1")), (None, "public"))
        self.assertEqual(servers.resolve("8.8.8.8", lookup()), (None, "public"))

        def gone(*_args, **_kwargs):
            raise OSError
        self.assertEqual(servers.resolve("nas.local", gone), (None, "noname"))

    def test_the_connection_goes_to_the_looked_up_address_and_the_name_is_looked_up_once(self):
        store = servers.Store(tempfile.mkdtemp())
        check = {"kind": "web", "host": "nas.local", "port": 80, "path": "/", "https": False}
        sock = Sock(b"HTTP/1.1 302 Found\r\nLocation: http://8.8.8.8/\r\n\r\n")
        with mock.patch.object(servers, "resolve", return_value=("192.168.1.5", None)) as resolved, \
                mock.patch("socket.create_connection", return_value=sock) as connect:
            answer = store.look({"id": "m1"}, check)
        self.assertEqual(answer["state"], "up")
        resolved.assert_called_once_with("nas.local")
        connect.assert_called_once_with(("192.168.1.5", 80), servers.CONNECT)  # the redirect is not followed
        self.assertIn(b"Host: nas.local:80\r\n", sock.sent)

    def test_a_refused_name_is_never_contacted(self):
        store = servers.Store(tempfile.mkdtemp())
        with mock.patch.object(servers, "resolve", return_value=(None, "public")), mock.patch("socket.create_connection") as connect:
            answer = store.look({"id": "m1"}, {"kind": "port", "host": "x.example", "port": 80})
        self.assertEqual((answer["state"], answer["why"]), ("unknown", "public"))
        connect.assert_not_called()


class InputTests(unittest.TestCase):
    def test_a_good_machine(self):
        row = servers.good_machine(machine_request(page="http://192.168.1.20/"))
        self.assertEqual(row["checks"][1], {"kind": "port", "label": "Deling", "port": 445})
        self.assertEqual(row["stats"], {"kind": "none"})

    def test_hostile_values(self):
        web = lambda **extra: machine_request(checks=[{"kind": "web", "port": 80, **extra}])
        for bad in (machine_request(name=""), machine_request(name="a\nb"), machine_request(host="8.8.8.8"), machine_request(host="127.0.0.1"),
                    machine_request(host="2130706433"), machine_request(host="nas;rm -rf"), machine_request(host="-nas"),
                    machine_request(host="a@b"), machine_request(checks=[]), machine_request(checks=[{"kind": "exec"}]),
                    machine_request(checks=[{"kind": "ping"}] * 9), machine_request(checks=[{"kind": "port", "port": 0}]),
                    machine_request(checks=[{"kind": "port", "port": True}]), web(path="/a b"), web(path="/a\r\nX: 1"), web(path="http://x"),
                    machine_request(page="javascript:alert(1)"), machine_request(page="http://user:pw@192.168.1.2/"),
                    machine_request(page="http://8.8.8.8/"), machine_request(stats={"kind": "warden"}),
                    machine_request(stats={"kind": "warden", "key": "x\r\ny" * 8})):
            with self.assertRaises(servers.Bad, msg=repr(bad)):
                servers.good_machine(bad)

    def test_a_saved_key_never_follows_to_another_address(self):
        old = servers.good_machine(machine_request(stats={"kind": "warden", "key": "k" * 32}))
        same = servers.good_machine(machine_request(stats={"kind": "warden"}), old)
        self.assertEqual(same["stats"]["key"], "k" * 32)
        for change in ({"host": "192.168.1.21"}, {"stats": {"kind": "warden", "port": 81}}):
            with self.assertRaises(servers.Bad):
                servers.good_machine(machine_request(**{"stats": {"kind": "warden"}, **change}), old)


class ReadingTests(unittest.TestCase):
    TEXT = """# HELP x
node_cpu_seconds_total{cpu="0",mode="idle"} 100
node_cpu_seconds_total{cpu="0",mode="user"} 100
node_memory_MemTotal_bytes 1000
node_memory_MemAvailable_bytes 250
node_filesystem_size_bytes{device="a",fstype="ext4",mountpoint="/"} 100
node_filesystem_avail_bytes{device="a",fstype="ext4",mountpoint="/"} 40
node_filesystem_size_bytes{device="t",fstype="tmpfs",mountpoint="/run"} 500
node_filesystem_avail_bytes{device="t",fstype="tmpfs",mountpoint="/run"} 1
node_hwmon_temp_celsius{chip="}",sensor="temp1"} 41.5
node_hwmon_temp_celsius{chip="y",sensor="temp2"} NaN
"""

    def test_node_exporter(self):
        values, counters = servers.parse_metrics(self.TEXT)
        self.assertEqual(values, {"cpu": None, "ram": 75.0, "disk": 60.0, "temp": 41.5})  # one reading says nothing about the processor
        later = self.TEXT.replace('mode="user"} 100', 'mode="user"} 175').replace('mode="idle"} 100', 'mode="idle"} 125')
        self.assertEqual(servers.parse_metrics(later, counters)[0]["cpu"], 75.0)

    def test_garbage_is_unknown(self):
        self.assertEqual(servers.parse_metrics("<html>secret</html>"), (servers.readings(), None))
        self.assertEqual(servers.readings("12", True, 101, float("nan")), servers.readings())

    def test_only_a_200_body_and_never_too_much(self):
        for reply, wanted in ((b"HTTP/1.0 200 OK\r\n\r\nabc", b"abc"), (b"HTTP/1.0 302 Found\r\n\r\nabc", None),
                              (b"HTTP/1.0 200 OK\r\n\r\n" + b"x" * 200, None)):
            with mock.patch("socket.create_connection", return_value=Sock(reply)):
                self.assertEqual(servers.fetch("192.168.1.2", 80, "nas", "/metrics", 100), wanted)

    def test_web_states(self):
        for reply, state in ((b"HTTP/1.1 401 No\r\n", "up"), (b"HTTP/1.1 503 No\r\n", "trouble"), (b"SSH-2.0\r\n", "trouble"), (b"", "trouble")):
            with mock.patch("socket.create_connection", return_value=Sock(reply)):
                self.assertEqual(servers.probe_web("192.168.1.2", 80, "nas")["state"], state, reply)
        with mock.patch("socket.create_connection", side_effect=ConnectionRefusedError):
            self.assertEqual(servers.probe_web("192.168.1.2", 80, "nas")["state"], "down")

    def test_ping_without_a_shell(self):
        done = mock.Mock(returncode=0, stdout=b"64 bytes: time=0.52 ms")
        with mock.patch("subprocess.run", return_value=done) as run:
            self.assertEqual(servers.probe_ping("192.168.1.2"), {"state": "up", "why": None, "ms": 0.5})
        self.assertEqual(run.call_args.args[0][-1], "192.168.1.2")
        self.assertNotIn("shell", run.call_args.kwargs)
        with mock.patch("subprocess.run", side_effect=OSError):
            self.assertEqual(servers.probe_ping("192.168.1.2")["state"], "unknown")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now, self.active, self.answer = 1_800_000_000.0, False, "up"
        config = os.path.join(self.tmp.name, "machine.json")
        with open(config, "w", encoding="utf-8") as fh:
            json.dump({"reserve": {"app": {"main_address": "192.168.1.10:8080"}},
                       "reserve_witness": {"name": "Dommer", "address": "192.168.1.12:8099"}}, fh)
        patch = mock.patch.object(machine, "CONFIG", config)
        patch.start()
        self.addCleanup(patch.stop)
        self.store = servers.Store(self.tmp.name, clock=lambda: self.now, standby=lambda: self.active)

    def round(self):
        with mock.patch.object(servers, "probe_ping", lambda a: servers.result(self.answer, ms=1)), \
                mock.patch.object(servers, "probe_port", lambda a, p: servers.result(self.answer, ms=2)), \
                mock.patch.object(servers, "probe_web", lambda *a: servers.result(self.answer, ms=3)):
            for _name, function in self.store.due(everything=True):
                function()

    def states(self):
        return {r["id"]: r["state"] for r in self.store.view()["machines"]}

    def test_the_standby_machines_appear_and_nothing_is_watched_by_itself(self):
        view = self.store.view()
        self.assertFalse(view["watching"])
        self.assertEqual([r["id"] for r in view["machines"]], ["main", "witness"])
        self.assertEqual(set(self.states().values()), {"unknown"})
        self.store.start()
        self.assertIsNone(self.store.thread)

    def test_down_only_after_two_silences_and_since_when(self):
        self.round()
        since = self.now
        self.assertEqual(self.states()["witness"], "up")
        self.answer, self.now = "down", self.now + 60
        self.round()
        self.assertEqual(self.states()["witness"], "up")
        self.now += 60
        self.round()
        row = self.store.view()["machines"][1]
        self.assertEqual((row["state"], row["since"]), ("down", self.now))
        self.assertGreater(self.now, since)
        self.assertEqual(row["strip"][-1], "d")
        self.assertEqual(self.store.summary()["names_down"], ["Hovedserveren", "Dommer"])

    def test_an_old_answer_is_unknown(self):
        self.round()
        self.now += servers.STALE + 1
        self.assertEqual(set(self.states().values()), {"unknown"})

    def test_the_main_server_is_unknown_while_the_standby_runs(self):
        self.active = True
        self.round()
        self.assertEqual(self.states(), {"main": "unknown", "witness": "up"})

    def test_back_off_and_bounded_history(self):
        self.assertEqual([self.store.wait_for(n) for n in (0, 1, 2, 3, 9, 1000)], [60, 60, 120, 240, 300, 300])
        for _ in range(200):
            self.now += servers.SLOT
            self.round()
        self.assertTrue(all(len(r["slots"]) <= servers.SLOTS for r in self.store.records.values()))

    def test_add_edit_remove_and_the_key_is_never_shown(self):
        mid = self.store.add(machine_request(stats={"kind": "warden", "key": "s3cret" * 6}))
        self.assertNotIn("s3cret", json.dumps(self.store.view()))
        self.assertEqual(os.stat(self.store.path).st_mode & 0o777, 0o600)
        self.round()
        self.store.edit(machine_request(id=mid, name="Andet", stats={"kind": "none"}))
        self.assertEqual(self.store.view()["machines"][-1]["name"], "Andet")
        self.store.remove(mid)
        self.assertEqual(len(self.store.view()["machines"]), 2)
        self.assertFalse([k for k in self.store.records if k.startswith(mid)])

    def test_a_damaged_list_is_not_written_over(self):
        with open(self.store.path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertTrue(self.store.view()["broken"])
        with self.assertRaises(servers.Bad):
            self.store.add(machine_request())
        with open(self.store.path, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "{not json")

    def test_sharing_is_off_until_turned_on_and_needs_the_key(self):
        self.assertIsNone(self.store.peer("a" * 32))
        key = self.store.share(True)
        with open(self.store.path, encoding="utf-8") as fh:
            self.assertNotIn(key, fh.read())
        with mock.patch.object(servers, "store", return_value=self.store):
            answer, status = api_servers.peer("192.168.1.7", key)
            self.assertEqual((status, set(answer)), (200, {"ok", "v", "cpu", "ram", "disk", "temp"}))
            self.assertEqual(api_servers.peer("8.8.8.8", key)[1], 404)
            self.assertEqual(api_servers.peer("192.168.1.7", "b" * 32)[1], 404)
            self.assertEqual(api_servers.peer("192.168.1.7", None)[1], 404)
        self.store.share(False)
        self.assertIsNone(self.store.peer(key))

    def test_actions_refuse_in_words(self):
        with mock.patch.object(servers, "store", return_value=self.store):
            answer, status = api_servers.ACTIONS[("servers", "watch")]({"on": "yes"})
            self.assertEqual((status, answer["ok"]), (400, False))
            answer, status = api_servers.ACTIONS[("servers", "add")](machine_request(host="8.8.8.8"))
            self.assertEqual(answer["error"], servers.NOT_HOME)
            self.assertIn(servers.NOT_HOME, api_servers.EN)


if __name__ == "__main__":
    unittest.main()
