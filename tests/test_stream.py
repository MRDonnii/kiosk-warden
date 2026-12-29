"""Upload, download and websocket through the real web server, with a fake root helper."""
import base64
import hashlib
import http.client
import importlib.util
import json
import os
import pathlib
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
SPEC = importlib.util.spec_from_file_location("warden_server_stream", ROOT / "webui" / "server.py")
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)
AREAS, STREAM, MACHINE = SERVER.api_areas, SERVER.stream, SERVER.machine

FAKE_HELPER = r'''
import json, os, sys, time
verb, rest = sys.argv[1], sys.argv[2:]
out, src = sys.stdout.buffer, sys.stdin.buffer
def line(**data):
    out.write((json.dumps(data) + "\n").encode()); out.flush()
if verb == "refuse":
    line(ok=False, error="Filen findes ikke.")
elif verb == "garbage":
    out.write(b"Traceback\n")
elif verb == "download":
    path, size = rest[0], rest[1]
    data = open(path, "rb").read()
    line(ok=True, name=rest[2], size=None if size == "none" else int(size), type=rest[3])
    out.write(data); out.flush()
    sys.exit(int(rest[4]))
elif verb == "upload":
    path, size = rest[0], int(rest[1])
    if os.path.basename(path) == "full":
        src.read(1024)
        line(ok=False, error="Disken er fuld.")
        sys.exit(3)
    got = 0
    with open(path + ".part", "wb") as fh:
        while got < size:
            chunk = src.read1(65536)
            if not chunk:
                break
            fh.write(chunk); got += len(chunk)
    if got == size:
        os.rename(path + ".part", path); line(ok=True, bytes=got)
    else:
        os.unlink(path + ".part"); line(ok=False, error="short")
elif verb == "echo":
    line(ok=True)
    out.write(b"RFB 003.008\n"); out.flush()
    while True:
        chunk = src.read1(65536)
        if not chunk or chunk == b"bye":
            break
        out.write(chunk); out.flush()
    open(rest[0], "w").write("closed")
'''


class Streams(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(tmp.name)
        helper = self.t / "helper.py"
        helper.write_text(FAKE_HELPER)
        for owner, name, value in ((SERVER, "KIOSK_DIR", str(self.t)), (SERVER, "CONF_PATH", str(self.t / "kiosk.conf")),
                                   (MACHINE, "HELPER", str(helper)), (MACHINE, "SUDO", [sys.executable]),
                                   (STREAM, "LINGER_SECONDS", 2)):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        conf = SERVER.read_conf()
        conf.update(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=SERVER.hash_password("test1234"), UI_LANGUAGE="da")
        SERVER.write_conf(conf)
        conf = SERVER.read_conf()
        token = SERVER.create_session(conf)
        self.cookie = f"{SERVER.SESSION_COOKIE}={token}"
        self.csrf = SERVER.csrf_token(token, conf)
        ask = lambda q, key: q.get(key, [""])[0]
        self.plans = {
            "DOWNLOADS": {"/api/kwtest/get": lambda q: ({"args": ["download", ask(q, "path"), ask(q, "size"), ask(q, "name"), ask(q, "type"), ask(q, "code") or "0"],
                                                         "inline": ask(q, "inline") == "1"}, 200),
                          "/api/kwtest/no": lambda q: ({"args": ["refuse"]}, 200),
                          "/api/kwtest/garbage": lambda q: ({"args": ["garbage"]}, 200),
                          "/api/kwtest/bad": lambda q: ({"ok": False, "error": "Ukendt."}, 400)},
            "UPLOADS": {"/api/kwtest/put": lambda q, size: ({"args": ["upload", str(self.t / ask(q, "to")), str(size)]}, 200)},
            "SOCKETS": {"/api/kwtest/ws": lambda q: ({"args": ["echo", str(self.t / "closed")]}, 200),
                        "/api/kwtest/ws-no": lambda q: ({"args": ["refuse"]}, 200)},
        }
        for table, rows in self.plans.items():
            patch = mock.patch.dict(getattr(AREAS, table), rows)
            patch.start()
            self.addCleanup(patch.stop)
        self.httpd = SERVER.ThreadingHTTPServer(("127.0.0.1", 0), SERVER.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.host = f"127.0.0.1:{self.httpd.server_address[1]}"

    def request(self, method, path, body=None, login=True, headers=None):
        conn = http.client.HTTPConnection(self.host, timeout=20)
        head = dict(headers or {})
        if login:
            head["Cookie"] = self.cookie
        try:
            conn.request(method, path, body=body, headers=head)
            reply = conn.getresponse()
            return reply.status, dict(reply.getheaders()), reply.read()
        finally:
            conn.close()

    def get(self, data=b"hello", size=None, name="a.txt", kind="text/html", **extra):
        (self.t / "file").write_bytes(data)
        query = {"path": str(self.t / "file"), "size": len(data) if size is None else size, "name": name, "type": kind, **extra}
        return self.request("GET", "/api/kwtest/get?" + urllib.parse.urlencode(query))

    def put(self, to, body, headers=None, login=True):
        return self.request("POST", f"/api/kwtest/put?to={to}", body, login, {"X-Warden-CSRF": self.csrf, **(headers or {})})


class DownloadTest(Streams):
    def test_a_file_is_always_an_attachment_that_cannot_run(self):
        data = os.urandom(3 * 1024 * 1024)
        status, head, body = self.get(data, name='../x/"><script>\r\nSet-Cookie: a.html', inline="1")
        self.assertEqual((status, body == data), (200, True))
        self.assertEqual((head["Content-Type"], head["X-Content-Type-Options"]), ("application/octet-stream", "nosniff"))
        self.assertTrue(head["Content-Disposition"].startswith("attachment; "))
        self.assertIn("sandbox", head["Content-Security-Policy"])
        self.assertNotIn("Set-Cookie", head)
        self.assertNotIn("<", head["Content-Disposition"])

    def test_only_pictures_are_shown_in_the_page(self):
        for kind, shown in (("image/png", True), ("image/svg+xml", False), ("text/html", False)):
            head = self.get(kind=kind, inline="1")[1]
            self.assertEqual(head["Content-Disposition"].startswith("inline"), shown, kind)

    def test_a_file_cut_short_is_an_error(self):
        with self.assertRaises((http.client.IncompleteRead, ConnectionError, http.client.RemoteDisconnected)):
            self.get(b"abc", size=10)
        with self.assertRaises((http.client.IncompleteRead, ConnectionError, http.client.RemoteDisconnected)):
            self.get(b"abc", size="none", code="3")
        self.assertEqual(self.get(b"abc", size="none")[2], b"abc")

    def test_refusals_and_login(self):
        status, _, body = self.request("GET", "/api/kwtest/no")
        self.assertEqual((status, json.loads(body)["error"]), (400, "Filen findes ikke."))
        self.assertEqual(self.request("GET", "/api/kwtest/garbage")[0], 502)
        self.assertEqual(self.request("GET", "/api/kwtest/bad")[0], 400)
        self.assertEqual(self.request("GET", "/api/kwtest/no", login=False)[0], 303)
        with mock.patch.object(MACHINE, "HELPER", str(self.t / "nope")):
            self.assertEqual(self.request("GET", "/api/kwtest/no")[0], 503)


class UploadTest(Streams):
    def test_a_big_file_arrives_whole(self):
        data = os.urandom(5 * 1024 * 1024)  # more than the ordinary POST limit
        status, _, body = self.put("up", data)
        self.assertEqual((status, json.loads(body)), (200, {"ok": True, "bytes": len(data)}))
        self.assertEqual(hashlib.sha256((self.t / "up").read_bytes()).digest(), hashlib.sha256(data).digest())

    def test_a_broken_connection_leaves_nothing(self):
        conn = socket.create_connection(("127.0.0.1", self.httpd.server_address[1]), timeout=10)
        conn.sendall(f"POST /api/kwtest/put?to=half HTTP/1.1\r\nHost: {self.host}\r\nCookie: {self.cookie}\r\n"
                     f"X-Warden-CSRF: {self.csrf}\r\nContent-Length: 100000\r\n\r\n".encode() + b"x" * 5000)
        self.wait(lambda: (self.t / "half.part").exists())
        conn.close()
        self.wait(lambda: not (self.t / "half.part").exists())
        self.assertFalse((self.t / "half").exists())

    def test_a_full_disk_is_told_to_the_browser(self):
        status, _, body = self.put("full", b"x" * (8 * 1024 * 1024))
        self.assertEqual((status, json.loads(body)), (200, {"ok": False, "error": "Disken er fuld."}))

    def test_login_token_and_size_are_checked_before_the_body(self):
        self.assertEqual(self.put("a", b"x", login=False)[0], 401)
        self.assertEqual(self.put("a", b"x", {"X-Warden-CSRF": "wrong"})[0], 403)
        self.assertEqual(self.put("a", b"x", {"X-Warden-CSRF": "\xe6\xf8"})[0], 403)
        for length, want in ((str(STREAM.MAX_UPLOAD + 1), 413), ("-1", 411), ("1e9", 411)):
            conn = http.client.HTTPConnection(self.host, timeout=10)
            conn.putrequest("POST", "/api/kwtest/put?to=a")
            for key, value in (("Cookie", self.cookie), ("X-Warden-CSRF", self.csrf), ("Content-Length", length)):
                conn.putheader(key, value)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, want, length)
            conn.close()
        self.assertEqual(list(self.t.glob("a*")), [])

    def wait(self, ready):
        deadline = time.monotonic() + 10
        while not ready():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)


class WebsocketTest(Streams):
    def open(self, path="/api/kwtest/ws", **change):
        key = base64.b64encode(os.urandom(16)).decode()
        headers = {"Host": self.host, "Upgrade": "websocket", "Connection": "keep-alive, Upgrade", "Sec-WebSocket-Key": key,
                   "Sec-WebSocket-Version": "13", "Sec-WebSocket-Protocol": "binary", "Origin": f"http://{self.host}", "Cookie": self.cookie}
        headers.update({k.replace("_", "-"): v for k, v in change.items()})
        conn = socket.create_connection(("127.0.0.1", self.httpd.server_address[1]), timeout=10)
        self.addCleanup(conn.close)
        conn.sendall((f"GET {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items() if v is not None) + "\r\n").encode())
        source = conn.makefile("rb")
        self.addCleanup(source.close)
        status = source.readline().split()
        head = {}
        for line in iter(source.readline, b"\r\n"):
            name, _, value = line.decode().partition(":")
            head[name.lower()] = value.strip()
        accept = base64.b64encode(hashlib.sha1((key + STREAM.GUID).encode()).digest()).decode()
        if status[1] == b"101":
            self.assertEqual((status[0], head["sec-websocket-accept"], head["sec-websocket-protocol"]), (b"HTTP/1.1", accept, "binary"))
        return int(status[1]), conn, source

    def send(self, conn, data, opcode=2, masked=True, first=0x80):
        mask = os.urandom(4)
        size = len(data)
        length = bytes([size]) if size < 126 else bytes([126]) + struct.pack(">H", size) if size < 65536 else bytes([127]) + struct.pack(">Q", size)
        if masked:
            length = bytes([length[0] | 0x80]) + length[1:] + mask
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        conn.sendall(bytes([first | opcode]) + length + data)

    def frame(self, source):
        first, size = source.read(2)
        if size == 126:
            size = struct.unpack(">H", source.read(2))[0]
        elif size == 127:
            size = struct.unpack(">Q", source.read(8))[0]
        return first & 0x0F, source.read(size)

    def closed(self):
        deadline = time.monotonic() + 10
        while not (self.t / "closed").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)

    def test_bytes_go_both_ways_and_the_helper_ends_with_the_viewer(self):
        status, conn, source = self.open()
        self.assertEqual(status, 101)
        self.assertEqual(self.frame(source), (2, b"RFB 003.008\n"))
        data = os.urandom(200_001)
        self.send(conn, data)
        got = b""
        while len(got) < len(data):
            got += self.frame(source)[1]
        self.assertEqual(got, data)
        self.send(conn, b"hi", opcode=9)
        self.assertEqual(self.frame(source), (10, b"hi"))
        self.send(conn, b"", opcode=8)
        self.closed()

    def test_a_viewer_that_goes_away_or_breaks_the_rules_ends_the_helper(self):
        for how in ("gone", "unmasked", "huge", "reserved bits"):
            status, conn, source = self.open()
            self.assertEqual(status, 101)
            self.frame(source)
            if how == "gone":
                source.close(), conn.close()
            elif how == "unmasked":
                self.send(conn, b"x", masked=False)
            elif how == "huge":
                conn.sendall(bytes([0x82, 0xFF]) + struct.pack(">Q", 1 << 62) + b"abcd")
            else:
                self.send(conn, b"x", first=0xF0)
            self.closed()
            (self.t / "closed").unlink()

    def test_the_helper_closing_closes_the_socket(self):
        _, conn, source = self.open()
        self.frame(source)
        self.send(conn, b"bye")
        self.assertEqual(self.frame(source), (8, struct.pack(">H", 1000)))

    def test_only_the_own_page_logged_in_may_open(self):
        for change, want in (({"Origin": "http://evil.example"}, 403), ({"Origin": None}, 403), ({"Origin": "null"}, 403),
                             ({"Origin": "http://["}, 403),
                             ({"Sec_Fetch_Site": "cross-site"}, 403), ({"Cookie": None}, 303), ({"Upgrade": None}, 400),
                             ({"Sec_WebSocket_Key": "short"}, 400), ({"Sec_WebSocket_Version": "8"}, 400)):
            self.assertEqual(self.open(**change)[0], want, change)
        self.assertEqual(self.open("/api/kwtest/ws-no")[0], 400)
        self.assertFalse((self.t / "closed").exists())


class NovncTest(Streams):
    def test_only_files_of_the_viewer_and_only_when_logged_in(self):
        (self.t / "novnc" / "core").mkdir(parents=True)
        (self.t / "novnc" / "core" / "rfb.js").write_text("export default 1")
        (self.t / "secret.js").write_text("secret")
        with mock.patch.object(STREAM, "NOVNC_ROOT", str(self.t / "novnc")):
            self.assertEqual(self.request("GET", "/novnc/core/rfb.js")[2], b"export default 1")
            for path in ("/novnc/../secret.js", "/novnc/%2e%2e/secret.js", "/novnc//etc/passwd", "/novnc/core", "/novnc/x.sh", "/novnc/"):
                self.assertEqual(self.request("GET", path)[0], 404, path)
            self.assertEqual(self.request("GET", "/novnc/core/rfb.js", login=False)[0], 303)


if __name__ == "__main__":
    unittest.main()
