#!/usr/bin/env python3
"""Kiosk Warden: one long-lived MQTT connection for a shell service.

The shell services (mqtt-stats, health-check, mqtt-control) used to start a new
``mosquitto_pub`` for every message, about 3,000 new broker connections an hour.
``mqtt_persistent_start`` in mqtt-lib.sh starts this helper once per service and
``mqtt_pub`` writes one record per line to its stdin:

    <topic> TAB <retain 0|1> TAB <payload with \\ \\n \\r \\t escaped>

The helper keeps a single MQTT 3.1.1 connection (QoS 0, the same as
mosquitto_pub's default) open with keepalive pings and reconnects when needed.
If the broker cannot be reached it falls back to ``mosquitto_pub`` for that
message, so nothing is published differently from before. It only exits when
stdin is closed, i.e. when the service stops.

Claude AI, 2026-12-02.
"""
import os
import select
import socket
import struct
import subprocess
import sys
import time

HOST = os.environ.get("MQTT_HOST", "")
PORT = int(os.environ.get("MQTT_PORT") or 1883)
USER = os.environ.get("MQTT_USER", "")
PASSWORD = os.environ.get("MQTT_PASS", "")
TAG = os.environ.get("MQTT_CLIENT_TAG", "pub")
# Last Will: the broker publishes "offline" (retained) here when the connection dies without a goodbye.
WILL_TOPIC = os.environ.get("MQTT_WILL_TOPIC", "")
KEEPALIVE = 60
RETRY_MIN = 5
RETRY_MAX = 60


def log(message):
    print(f"mqtt-publisher[{TAG}]: {message}", file=sys.stderr, flush=True)


def unescape(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            nxt = text[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_record(line):
    parts = line.split("\t", 2)
    if len(parts) != 3 or not parts[0]:
        return None
    return parts[0], parts[1] == "1", unescape(parts[2])


def remaining_length(n):
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


def mqtt_string(value):
    data = value.encode("utf-8")
    return struct.pack("!H", len(data)) + data


def connect_packet(client_id):
    flags = 0x02  # clean session
    payload = mqtt_string(client_id)
    if WILL_TOPIC:
        flags |= 0x04 | 0x20  # will flag, will retain (QoS 0)
        payload += mqtt_string(WILL_TOPIC) + mqtt_string("offline")
    if USER:
        flags |= 0x80
        payload += mqtt_string(USER)
        if PASSWORD:
            flags |= 0x40
            payload += mqtt_string(PASSWORD)
    variable = mqtt_string("MQTT") + bytes([4, flags]) + struct.pack("!H", KEEPALIVE)
    body = variable + payload
    return b"\x10" + remaining_length(len(body)) + body


def publish_packet(topic, payload, retain):
    body = mqtt_string(topic) + payload.encode("utf-8")
    return bytes([0x30 | (0x01 if retain else 0)]) + remaining_length(len(body)) + body


class Connection:
    def __init__(self):
        self.sock = None
        self.last_sent = 0.0
        self.next_retry = 0.0
        self.retry_delay = RETRY_MIN
        # Latest retained payload per topic that could not be sent; sent once the broker is back.
        self.pending = {}

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def connect(self):
        now = time.monotonic()
        if self.sock is not None:
            return True
        if not HOST or now < self.next_retry:
            return False
        try:
            sock = socket.create_connection((HOST, PORT), timeout=10)
            sock.sendall(connect_packet(f"kiosk-warden-{TAG}-{os.getpid()}"))
            ack = b""
            while len(ack) < 4:
                chunk = sock.recv(4 - len(ack))
                if not chunk:
                    raise OSError("connection closed before CONNACK")
                ack += chunk
            if ack[0] != 0x20 or ack[3] != 0:
                raise OSError(f"broker refused connection (code {ack[3]})")
            sock.settimeout(10)
            self.sock = sock
            self.last_sent = time.monotonic()
            self.retry_delay = RETRY_MIN
            return True
        except OSError as err:
            log(f"connect to broker failed: {err}")
            self.close()
            self.next_retry = now + self.retry_delay
            self.retry_delay = min(self.retry_delay * 2, RETRY_MAX)
            return False

    def send(self, packet):
        if not self.connect():
            return False
        try:
            self.sock.sendall(packet)
            self.last_sent = time.monotonic()
            return True
        except OSError as err:
            log(f"send failed, reconnecting: {err}")
            self.close()
            return False

    def drain(self):
        """Read and discard what the broker sends (PINGRESP); notice a closed socket."""
        if self.sock is None:
            return
        try:
            data = self.sock.recv(4096)
        except OSError:
            data = b""
        if not data:
            self.close()

    def ping_if_due(self):
        if self.sock is not None and time.monotonic() - self.last_sent >= KEEPALIVE / 2:
            self.send(b"\xc0\x00")

    def disconnect(self):
        if self.sock is not None:
            try:
                self.sock.sendall(b"\xe0\x00")
            except OSError:
                pass
        self.close()


def fallback_publish(topic, payload, retain):
    args = ["mosquitto_pub", "-h", HOST, "-p", str(PORT), "-t", topic, "-m", payload]
    if retain:
        args.append("-r")
    if USER:
        args += ["-u", USER]
    if PASSWORD:
        args += ["-P", PASSWORD]
    try:
        subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def flush(conn):
    while conn.pending and conn.sock is not None:
        topic, payload = next(iter(conn.pending.items()))
        if not conn.send(publish_packet(topic, payload, True)):
            return
        del conn.pending[topic]


def publish(conn, record):
    topic, retain, payload = record
    if retain:
        conn.pending.pop(topic, None)
    packet = publish_packet(topic, payload, retain)
    was_open = conn.sock is not None
    # While waiting to retry, an unreachable broker would cost up to 50 s per message and block the writing service.
    attempt = was_open or time.monotonic() >= conn.next_retry
    if conn.send(packet):
        flush(conn)
        return
    if was_open:
        # One immediate reconnect attempt (a broker restart closes the socket).
        conn.next_retry = 0.0
        if conn.send(packet):
            flush(conn)
            return
    if attempt:
        fallback_publish(topic, payload, retain)
    if retain:
        conn.pending[topic] = payload


def main():
    conn = Connection()
    stdin_fd = sys.stdin.fileno()
    buffer = b""
    while True:
        watch = [stdin_fd] + ([conn.sock] if conn.sock is not None else [])
        try:
            readable, _, _ = select.select(watch, [], [], KEEPALIVE / 4)
        except (OSError, ValueError):
            conn.close()
            continue
        if conn.sock is not None and conn.sock in readable:
            conn.drain()
        if stdin_fd in readable:
            chunk = os.read(stdin_fd, 65536)
            if not chunk:
                break
            buffer += chunk
            *lines, buffer = buffer.split(b"\n")
            for raw in lines:
                record = parse_record(raw.decode("utf-8", "replace"))
                if record is not None:
                    try:
                        publish(conn, record)
                    except Exception as err:  # never die while the service is writing
                        log(f"publish error: {err}")
        if conn.pending and conn.sock is None and conn.connect():
            flush(conn)
        conn.ping_if_due()
    if buffer.strip():
        record = parse_record(buffer.decode("utf-8", "replace"))
        if record is not None:
            publish(conn, record)
    conn.disconnect()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
