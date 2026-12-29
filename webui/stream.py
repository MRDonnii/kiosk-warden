"""Upload, download and websocket for the area modules: browser <-> root helper <-> file or socket, never held in memory.

A function in DOWNLOADS, UPLOADS or SOCKETS (see api_areas.py) answers (plan, 200) with plan = {"args": [...]}, the helper
command to run; with any other status the plan is sent as the JSON answer. The helper side is a HANDLERS entry that writes
to standard output itself and returns None. A refusal before anything is written is a plain "raise Refused(...)".

  download  one line {"ok":true,"name":"a.txt","size":123,"type":"image/png"} and then the bytes. "size" may be null; then
            the helper must end with exit code 0, or the browser is told the download failed. Always an attachment,
            except with plan "inline": True for a png, jpeg, gif or webp (thumbnails, screenshots).
  upload    POST with the file as the raw body and X-Warden-CSRF. The helper gets the bytes on standard input and returns
            a dict. It must read exactly `size` bytes (put size in args) and keep nothing under the real name unless it got
            them all: a broken connection simply ends its input.
  socket    websocket, same origin and logged in. One line {"ok":true}, then bytes both ways. End of input means close.
            The handler must end then, also while the other side is silent.

Arguments end up in the sudo log: never put a password or a lasting secret in them.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import select
import socket
import struct
import subprocess
import threading
import time
import urllib.parse

import api_areas
import machine


MAX_UPLOAD = 50 * 1000 ** 3
HEADER_SECONDS = 60
STALL_SECONDS = 300  # a transfer that does not move for this long is given up
RESULT_SECONDS = 900  # the helper puts a big file safely on the disk after the last byte
LINGER_SECONDS = 15
SEND_SECONDS = 60
PING_SECONDS = 30
SLOT_SECONDS = 15
MAX_LINE = 16 * 1024
MAX_FRAME = 4 * 1024 * 1024
CHUNK = 64 * 1024
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
IMAGES = ("image/png", "image/jpeg", "image/gif", "image/webp")
DOWNLOADS = threading.BoundedSemaphore(8)
UPLOADS = threading.BoundedSemaphore(3)
SOCKETS = threading.BoundedSemaphore(6)

NOVNC_ROOT = "/usr/share/novnc"
NOVNC_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
               ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".gif": "image/gif",
               ".jpg": "image/jpeg", ".ico": "image/x-icon", ".woff": "font/woff", ".woff2": "font/woff2",
               ".ttf": "font/ttf", ".oga": "audio/ogg", ".mp3": "audio/mpeg"}
NOVNC_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}")

BUSY = "Der er for mange overførsler i gang. Vent lidt, og prøv igen."
NO_HELPER = "Serverdelen er ikke sat op endnu."
BAD_REPLY = "Maskinen gav et svar, siden ikke forstår."
TOO_BIG = "Filen er større end 50 GB. Del den op, eller kopiér den over netværksdelingen."
NO_LENGTH = "Filens størrelse mangler. Prøv en anden browser."
CUT_SHORT = "Overførslen blev afbrudt, før hele filen var modtaget. Prøv igen."
LOG_IN = "Log ind igen, og prøv så en gang til."
FOREIGN = "Forbindelsen kommer ikke fra Wardens egen side. Åbn siden fra Warden, og prøv igen."
NOT_UPGRADE = "Adressen kræver en websocket-forbindelse."
EN = {
    BUSY: "Too many transfers are running. Wait a moment and try again.",
    NO_HELPER: "The server part is not set up yet.",
    BAD_REPLY: "The machine gave an answer the page does not understand.",
    TOO_BIG: "The file is larger than 50 GB. Split it, or copy it over the network share.",
    NO_LENGTH: "The size of the file is missing. Try another browser.",
    CUT_SHORT: "The transfer was interrupted before the whole file had arrived. Try again.",
    LOG_IN: "Log in again, then try once more.",
    FOREIGN: "The connection does not come from Warden's own page. Open the page from Warden and try again.",
    NOT_UPGRADE: "This address needs a websocket connection.",
}


def _fail(error):
    return {"ok": False, "error": error}


def _plan(payload, status):
    """The helper arguments of a plan, or None when it is not one."""
    args = payload.get("args") if status == 200 else None
    if isinstance(args, list) and args and all(isinstance(a, str) and "\0" not in a and len(a) < 4096 for a in args):
        return args
    return None


def _start(args, stdin):
    if not os.path.exists(machine.HELPER):
        return None
    try:
        return subprocess.Popen([*machine.SUDO, machine.HELPER, *args], bufsize=0, stdin=stdin, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return None


def _finish(proc, wait=10):
    """Closes the pipes and collects the helper; its exit code, or None when it had to be stopped."""
    for pipe in (proc.stdin, proc.stdout):
        if pipe:
            try:
                pipe.close()
            except OSError:
                pass
    try:
        return proc.wait(wait)
    except subprocess.TimeoutExpired:
        pass
    for stop in (proc.terminate, proc.kill):
        try:
            stop()
            proc.wait(5)
            return None
        except (OSError, subprocess.TimeoutExpired):
            pass
    threading.Thread(target=proc.wait, daemon=True).start()
    return None


def _read(proc, seconds):
    """What the helper wrote next; b"" at the end, None when nothing came in time."""
    fd = proc.stdout.fileno()
    if not select.select([fd], [], [], seconds)[0]:
        return None
    return os.read(fd, CHUNK)


def _reply(line):
    try:
        reply = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return reply if isinstance(reply, dict) and isinstance(reply.get("ok"), bool) else None


def _header(proc):
    """(the helper's first line as a dict or None, the bytes that came after it)."""
    data, deadline = b"", time.monotonic() + HEADER_SECONDS
    while b"\n" not in data and len(data) <= MAX_LINE:
        chunk = _read(proc, max(0, deadline - time.monotonic()))
        if not chunk:
            break
        data += chunk
    line, found, rest = data.partition(b"\n")
    return _reply(line) if found and len(line) <= MAX_LINE else None, rest


def _refusal(header):
    return (_fail(str(header.get("error") or BAD_REPLY)[:500]), 400) if header else (_fail(BAD_REPLY), 502)


def _abort(handler):
    """Ends the connection so the browser sees a failure and never takes a part of a file for the whole."""
    handler.close_connection = True
    try:
        handler.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        handler.connection.close()
    except OSError:
        pass


def refuse(handler, payload, status):
    """A JSON answer to a request whose body has not been read: send it, then take in a little more before closing, so the
    browser gets the answer instead of a broken connection."""
    handler.close_connection = True
    try:
        handler._send_json(payload, status)
        handler.wfile.flush()
        handler.connection.shutdown(socket.SHUT_WR)
        deadline = time.monotonic() + LINGER_SECONDS
        handler.connection.settimeout(2)
        while time.monotonic() < deadline and handler.rfile.read1(CHUNK):
            pass
    except OSError:
        pass


def disposition(name, inline):
    """Content-Disposition for any file name: no path, no control characters, nothing that ends the header."""
    name = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable()).strip().lstrip(".")[:200] or "fil"
    plain = "".join(c if 32 <= ord(c) < 127 and c not in '"\\;%<>' else "_" for c in name)
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{plain}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"


def download(handler, path, query):
    plan, status = api_areas.call(api_areas.DOWNLOADS[path], query)
    args = _plan(plan, status)
    if args is None:
        return handler._send_json(plan if status != 200 else _fail(api_areas.FAILED), status if status != 200 else 500)
    if not DOWNLOADS.acquire(timeout=SLOT_SECONDS):
        return handler._send_json(_fail(BUSY), 503)
    try:
        proc = _start(args, subprocess.DEVNULL)
        if proc is None:
            return handler._send_json(_fail(NO_HELPER), 503)
        sent = False
        try:
            header, rest = _header(proc)
            if not header or not header["ok"]:
                return handler._send_json(*_refusal(header))
            sent = True
            _send_file(handler, proc, header, rest, bool(plan.get("inline")))
        except OSError:
            if sent:
                _abort(handler)
        finally:
            _finish(proc)
    finally:
        DOWNLOADS.release()


def _send_file(handler, proc, header, chunk, inline):
    size = header.get("size")
    size = size if type(size) is int and size >= 0 else None
    inline = inline and header.get("type") in IMAGES
    handler.close_connection = True
    handler.connection.settimeout(STALL_SECONDS)
    handler.send_response(200)
    handler.send_header("Content-Type", header["type"] if inline else "application/octet-stream")
    handler.send_header("Content-Disposition", disposition(header.get("name"), inline))
    handler.send_header("Cache-Control", "private, no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "SAMEORIGIN")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
    if size is not None:
        handler.send_header("Content-Length", str(size))
    handler.end_headers()
    left = size
    while left is None or left > 0:
        if not chunk:
            chunk = _read(proc, STALL_SECONDS)
            if not chunk:
                break
        if left is not None:
            chunk = chunk[:left]
            left -= len(chunk)
        handler.wfile.write(chunk)
        chunk = b""
    complete = left == 0 if size is not None else chunk == b"" and _finish(proc) == 0
    if not complete:
        _abort(handler)


def upload(handler, path, query):
    """server.py has already checked the login and the CSRF token; the body is still unread."""
    length = handler.headers.get("Content-Length", "")
    if handler.headers.get("Transfer-Encoding") or not (length.isascii() and length.isdigit() and len(length) < 16):
        return refuse(handler, _fail(NO_LENGTH), 411)
    size = int(length)
    if size > MAX_UPLOAD:
        return refuse(handler, _fail(TOO_BIG), 413)
    plan, status = api_areas.call(api_areas.UPLOADS[path], query, size)
    args = _plan(plan, status)
    if args is None:
        return refuse(handler, plan if status != 200 else _fail(api_areas.FAILED), status if status != 200 else 500)
    if not UPLOADS.acquire(timeout=1):
        return refuse(handler, _fail(BUSY), 503)
    try:
        proc = _start(args, subprocess.PIPE)
        if proc is None:
            return refuse(handler, _fail(NO_HELPER), 503)
        try:
            left, gone = _feed(handler, proc, size)
            reply = _result(proc)
        finally:
            _finish(proc)
    finally:
        UPLOADS.release()
    handler.close_connection = True
    if gone:  # nobody to tell; the helper saw the input end early
        return None
    if left:
        return refuse(handler, reply if reply and not reply["ok"] else _fail(CUT_SHORT), 200)
    return handler._send_json(reply or _fail(BAD_REPLY), 200 if reply else 502)


def _feed(handler, proc, left):
    """Body -> helper. (bytes not passed on, True when the browser went away)."""
    handler.connection.settimeout(STALL_SECONDS)
    while left:
        try:
            chunk = handler.rfile.read1(min(CHUNK, left))
        except OSError:
            chunk = b""
        if not chunk:
            _close_input(proc)
            return left, True
        view = memoryview(chunk)
        try:
            while view:
                view = view[proc.stdin.write(view):]
        except OSError:  # the helper gave up, e.g. the disk is full; its answer says why
            break
        left -= len(chunk)
    _close_input(proc)
    return left, False


def _close_input(proc):
    try:
        proc.stdin.close()
    except OSError:
        pass


def _result(proc):
    """The helper's last JSON line."""
    data, deadline = b"", time.monotonic() + RESULT_SECONDS
    while True:
        chunk = _read(proc, max(0, deadline - time.monotonic()))
        if not chunk:
            break
        data = (data + chunk)[-MAX_LINE:]
    for line in reversed(data.splitlines()):
        reply = _reply(line)
        if reply:
            return reply
    return None


def same_origin(headers):
    """Browsers always say where a websocket comes from. Only the page's own address may open one."""
    try:
        origin = urllib.parse.urlsplit(headers.get("Origin") or "")
    except ValueError:
        return False
    return origin.scheme in ("http", "https") and origin.netloc.lower() == (headers.get("Host") or "").lower() != "" \
        and (headers.get("Sec-Fetch-Site") or "same-origin") == "same-origin"


def _upgrade_key(handler):
    """The Sec-WebSocket-Key of a proper upgrade request, else None."""
    headers = handler.headers
    key = headers.get("Sec-WebSocket-Key") or ""
    try:
        good = len(base64.b64decode(key.encode("ascii"), validate=True)) == 16
    except (UnicodeEncodeError, binascii.Error, ValueError):
        good = False
    words = lambda name: [w.strip().lower() for w in (headers.get(name) or "").split(",")]
    if good and handler.request_version == "HTTP/1.1" and "websocket" in words("Upgrade") and \
            "upgrade" in words("Connection") and headers.get("Sec-WebSocket-Version") == "13":
        return key
    return None


def websocket(handler, path, query, still_valid):
    """server.py has checked the login. still_valid() is asked now and then, so logging out also closes the socket."""
    key = _upgrade_key(handler)
    if key is None:
        return handler._send_json(_fail(NOT_UPGRADE), 400)
    if not same_origin(handler.headers):
        return handler._send_json(_fail(FOREIGN), 403)
    plan, status = api_areas.call(api_areas.SOCKETS[path], query)
    args = _plan(plan, status)
    if args is None:
        return handler._send_json(plan if status != 200 else _fail(api_areas.FAILED), status if status != 200 else 500)
    if not SOCKETS.acquire(timeout=1):
        return handler._send_json(_fail(BUSY), 503)
    try:
        proc = _start(args, subprocess.PIPE)
        if proc is None:
            return handler._send_json(_fail(NO_HELPER), 503)
        try:
            header, rest = _header(proc)
            if not header or not header["ok"]:
                return handler._send_json(*_refusal(header))
            _relay(handler, proc, key, rest, still_valid)
        except OSError:
            handler.close_connection = True
        finally:
            _finish(proc, 5)
    finally:
        SOCKETS.release()


def _frame(opcode, data):
    size = len(data)
    head = bytes([0x80 | opcode])
    if size < 126:
        head += bytes([size])
    elif size < 65536:
        head += bytes([126]) + struct.pack(">H", size)
    else:
        head += bytes([127]) + struct.pack(">Q", size)
    return head + data


def _unmask(data, mask, offset):
    size = len(data)
    turned = mask[offset % 4:] + mask[:offset % 4]
    key = (turned * (size // 4 + 1))[:size]
    return (int.from_bytes(data, "big") ^ int.from_bytes(key, "big")).to_bytes(size, "big")


def _exact(source, size):
    data = source.read(size)
    if len(data) != size:
        raise EOFError
    return data


def _from_browser(source, sink, send):
    """Frames from the browser -> helper, until it closes, goes away or breaks the protocol."""
    while True:
        first, second = _exact(source, 2)
        opcode, size = first & 0x0F, second & 0x7F
        if first & 0x70 or not second & 0x80:  # no extensions were agreed, and a browser always masks
            return
        if opcode >= 8 and (size > 125 or not first & 0x80):
            return
        if size == 126:
            size = struct.unpack(">H", _exact(source, 2))[0]
        elif size == 127:
            size = struct.unpack(">Q", _exact(source, 8))[0]
        if size > MAX_FRAME:
            return
        mask = _exact(source, 4)
        if opcode in (0, 1, 2):
            done = 0
            while done < size:
                view = memoryview(_unmask(_exact(source, min(CHUNK, size - done)), mask, done))
                done += len(view)
                while view:
                    view = view[sink.write(view):]
        elif opcode == 9:
            send(_frame(10, _unmask(_exact(source, size), mask, 0)))
        elif opcode == 10:
            _exact(source, size)
        else:
            return


def _relay(handler, proc, key, rest, still_valid):
    conn = handler.connection
    conn.settimeout(None)
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", SEND_SECONDS, 0))  # a viewer that stops reading
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode("ascii")).digest()).decode("ascii")
    offered = [p.strip() for p in (handler.headers.get("Sec-WebSocket-Protocol") or "").split(",")]
    handler.close_connection = True
    handler.wfile.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                         f"Sec-WebSocket-Accept: {accept}\r\n" +
                         ("Sec-WebSocket-Protocol: binary\r\n" if "binary" in offered else "") + "\r\n").encode("ascii"))
    lock, over = threading.Lock(), threading.Event()

    def send(data):
        with lock:
            handler.wfile.write(data)

    def reader():
        try:
            _from_browser(handler.rfile, proc.stdin, send)
        except (OSError, EOFError, ValueError):
            pass
        finally:
            over.set()

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    checked = time.monotonic()
    try:
        if rest:
            send(_frame(2, rest))
        while not over.is_set():
            chunk = _read(proc, 0.5)
            if chunk == b"":
                break
            if chunk:
                send(_frame(2, chunk))
            if time.monotonic() - checked >= PING_SECONDS:
                checked = time.monotonic()
                if not still_valid():
                    break
                send(_frame(9, b""))
        send(_frame(8, struct.pack(">H", 1000)))
    except OSError:
        pass
    finally:
        try:
            conn.shutdown(socket.SHUT_RDWR)  # wakes the reader
        except OSError:
            pass
        thread.join(2)
        if thread.is_alive():  # it is stuck writing to a helper that no longer reads
            try:
                proc.terminate()
            except OSError:
                pass
            thread.join(5)


def novnc(handler, path):
    """The system's noVNC page under Warden's own address and login, for the console of a virtual machine:
    /novnc/vnc.html?autoconnect=true&resize=scale&path=<urlencoded /api/...?...>"""
    parts = path.removeprefix("/novnc/").split("/")
    kind = NOVNC_TYPES.get(os.path.splitext(parts[-1])[1].lower())
    if kind and all(NOVNC_PART.fullmatch(p) for p in parts):
        try:
            with open(os.path.join(NOVNC_ROOT, *parts), "rb") as fh:
                data = fh.read(5 * 1024 * 1024 + 1)
        except OSError:
            data = None
        if data is not None and len(data) <= 5 * 1024 * 1024:
            return handler._send_bytes(data, kind, "private, max-age=3600")
    handler.send_response(404)
    handler.end_headers()
