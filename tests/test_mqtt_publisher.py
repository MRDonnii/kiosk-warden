"""mqtt_pub sends all messages of a service over one MQTT connection (Claude AI, 2026-12-02)."""
import importlib.util
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_exact(conn, n):
    data = b""
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise EOFError
        data += chunk
    return data


def read_packet(conn):
    header = read_exact(conn, 1)[0]
    multiplier, length = 1, 0
    while True:
        byte = read_exact(conn, 1)[0]
        length += (byte & 0x7F) * multiplier
        multiplier *= 128
        if not byte & 0x80:
            break
    return header, read_exact(conn, length)


class FakeBroker:
    def __init__(self):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen()
        self.port = self.server.getsockname()[1]
        self.connections = 0
        self.connects = []
        self.messages = []
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        try:
            while True:
                header, body = read_packet(conn)
                kind = header >> 4
                if kind == 1:
                    self.connects.append(body)
                    conn.sendall(b"\x20\x02\x00\x00")
                elif kind == 3:
                    (tlen,) = struct.unpack("!H", body[:2])
                    topic = body[2:2 + tlen].decode()
                    self.messages.append((topic, body[2 + tlen:].decode(), bool(header & 1)))
                elif kind == 12:
                    conn.sendall(b"\xd0\x00")
                elif kind == 14:
                    return
        except (EOFError, OSError):
            return
        finally:
            conn.close()

    def close(self):
        self.server.close()


class MqttPublisherTest(unittest.TestCase):
    def test_many_messages_one_connection(self):
        broker = FakeBroker()
        self.addCleanup(broker.close)
        with tempfile.TemporaryDirectory() as home:
            kiosk = Path(home, "kiosk")
            kiosk.mkdir()
            kiosk.joinpath("kiosk.conf").write_text(
                f'MQTT_HOST="127.0.0.1"\nMQTT_PORT="{broker.port}"\nMQTT_USER="kiosk"\nMQTT_PASS="secret"\n'
            )
            shutil.copy(ROOT / "scripts" / "mqtt-publisher.py", kiosk / "mqtt-publisher.py")
            script = f"""
set -euo pipefail
source "{ROOT}/scripts/mqtt-lib.sh"
mqtt_persistent_start test
for i in 1 2 3 4 5; do mqtt_pub "kiosk/stats/n" "$i"; done
mqtt_pub "kiosk/state/screen" "ON" -r
mqtt_pub "kiosk/diagnostic/capabilities" $'{{"a": "b\\\\c"}}\\nline2\\ttab æøå'
( mqtt_pub "kiosk/sub/shell" "from subshell" -r )
exec {{MQTT_PUB_FD}}>&-
wait "$MQTT_PUB_PID"
"""
            subprocess.run(["bash", "-c", script], env={"HOME": home, "PATH": "/usr/bin:/bin"}, check=True, timeout=20)
        for _ in range(40):
            if len(broker.messages) >= 8:
                break
            time.sleep(0.05)
        self.assertEqual(broker.connections, 1)
        self.assertIn(b"kiosk", broker.connects[0])
        self.assertEqual(
            broker.messages,
            [("kiosk/stats/n", str(i), False) for i in range(1, 6)]
            + [
                ("kiosk/state/screen", "ON", True),
                ("kiosk/diagnostic/capabilities", '{"a": "b\\c"}\nline2\ttab æøå', False),
                ("kiosk/sub/shell", "from subshell", True),
            ],
        )


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def load_publisher(**env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        spec = importlib.util.spec_from_file_location("mqtt_publisher_under_test", ROOT / "scripts" / "mqtt-publisher.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return mod


class BrokerDownTest(unittest.TestCase):
    def test_unreachable_broker_does_not_cost_a_fallback_per_message(self):
        mod = load_publisher(MQTT_HOST="127.0.0.1", MQTT_PORT=str(closed_port()))
        fallbacks = []
        mod.fallback_publish = lambda *a: fallbacks.append(a)
        mod.log = lambda m: None
        conn = mod.Connection()
        for i in range(20):
            mod.publish(conn, ("kiosk/state/screen", True, str(i)))
            mod.publish(conn, ("kiosk/stats/n", False, str(i)))
        self.assertLessEqual(len(fallbacks), 1)
        self.assertEqual(conn.pending, {"kiosk/state/screen": "19"})

    def test_retained_state_is_sent_when_the_broker_is_back(self):
        mod = load_publisher(MQTT_HOST="127.0.0.1", MQTT_PORT=str(closed_port()))
        mod.fallback_publish = lambda *a: None
        mod.log = lambda m: None
        conn = mod.Connection()
        mod.publish(conn, ("kiosk/state/screen", True, "OFF"))
        mod.publish(conn, ("kiosk/state/url", True, "http://a.test/"))
        mod.publish(conn, ("kiosk/state/screen", True, "ON"))
        broker = FakeBroker()
        self.addCleanup(broker.close)
        mod.PORT = broker.port
        conn.next_retry = 0.0
        mod.publish(conn, ("kiosk/state/url", True, "http://b.test/"))
        conn.disconnect()
        for _ in range(40):
            if len(broker.messages) >= 2:
                break
            time.sleep(0.05)
        self.assertEqual(sorted(broker.messages), [("kiosk/state/screen", "ON", True), ("kiosk/state/url", "http://b.test/", True)])
        self.assertEqual(conn.pending, {})

    def test_last_will_marks_the_kiosk_offline(self):
        mod = load_publisher(MQTT_WILL_TOPIC="kiosk/online/status")
        packet = mod.connect_packet("id")
        self.assertIn(b"kiosk/online/status", packet)
        self.assertIn(b"offline", packet)
        flags = packet[packet.index(b"MQTT") + 5]
        self.assertEqual(flags & 0x24, 0x24)  # will + will retain
        self.assertNotIn(b"offline", load_publisher(MQTT_WILL_TOPIC="").connect_packet("id"))


if __name__ == "__main__":
    unittest.main()
