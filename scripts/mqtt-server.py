#!/usr/bin/env python3
"""Kiosk Warden: tells Home Assistant about the server part (apps, virtual machines, drives, the standby, backups).

Its own service (kiosk-mqtt-server.service) with its own connection, so nothing the other MQTT services publish changes.
Off until it is turned on under Settings. It publishes when something changes and repeats everything now and then; on a
new connection and when Home Assistant starts, it sends everything again. Turned off, it takes its entities away and ends.
Buttons exist only with the control switch on, and the root helper has the last word on what may be controlled.
"""
import importlib.util
import json
import os
import queue
import re
import select
import signal
import socket
import struct
import sys
import threading
import time

HOME_DIR = os.path.expanduser("~/kiosk")
HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.join(HERE, "webui"), os.path.join(HERE, "..", "webui")):
    if os.path.isdir(folder):
        sys.path.insert(0, folder)
import hass_model as model  # noqa: E402
import machine  # noqa: E402

_spec = importlib.util.spec_from_file_location("mqtt_publisher", os.path.join(HERE, "mqtt-publisher.py"))
packets = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(packets)

FAST, SLOW, HEARTBEAT, KEEPALIVE = 60, 600, 900, 60
HA_STATUS = "homeassistant/status"
CHANGED_CODE = 75  # systemd starts the new program after an update


def log(message):
    print(f"mqtt-server: {message}", file=sys.stderr, flush=True)


def read_conf():
    """kiosk.conf as the web page reads it."""
    conf = {}
    try:
        with open(os.path.join(HOME_DIR, "kiosk.conf"), encoding="utf-8") as fh:
            for line in fh:
                key, found, value = line.strip().partition("=")
                if not found or key.startswith("#"):
                    continue
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] == '"':
                    value = re.sub(r'\\([\\$`"])', r"\1", value[1:-1])
                elif len(value) >= 2 and value[0] == value[-1] == "'":
                    value = value[1:-1]
                conf[key.strip()] = value
    except OSError:
        pass
    return conf


class Client:
    """MQTT 3.1.1, QoS 0, with a last will, subscriptions and nothing else. Used by one thread."""

    def __init__(self, conf, will):
        self.host, self.port = conf.get("MQTT_HOST", ""), int(conf.get("MQTT_PORT") or 1883)
        self.user, self.password = conf.get("MQTT_USER", ""), conf.get("MQTT_PASS", "")
        self.will, self.sock, self.buffer, self.sent = will, None, b"", 0.0

    def connect(self, subscriptions):
        packets.WILL_TOPIC, packets.USER, packets.PASSWORD = self.will, self.user, self.password
        try:
            sock = socket.create_connection((self.host, self.port), timeout=10)
            sock.sendall(packets.connect_packet(f"kiosk-warden-server-{os.getpid()}"))
            ack = b""
            while len(ack) < 4:
                chunk = sock.recv(4 - len(ack))
                if not chunk:
                    raise OSError("connection closed before CONNACK")
                ack += chunk
            if ack[0] != 0x20 or ack[3] != 0:
                raise OSError(f"broker refused connection (code {ack[3]})")
            self.sock, self.buffer = sock, b""
            body = struct.pack("!H", 1) + b"".join(packets.mqtt_string(t) + b"\0" for t in subscriptions)
            return self._send(b"\x82" + packets.remaining_length(len(body)) + body)
        except OSError as err:
            log(f"connect to broker failed: {err}")
            self.close()
            return False

    def _send(self, packet):
        if self.sock is None:
            return False
        try:
            self.sock.sendall(packet)
            self.sent = time.monotonic()
            return True
        except OSError as err:
            log(f"send failed: {err}")
            self.close()
            return False

    def publish(self, topic, payload, retain=True):
        return self._send(packets.publish_packet(topic, payload, retain))

    def poll(self, seconds):
        """[(topic, payload, was retained)] that arrived within seconds."""
        if self.sock is None:
            time.sleep(seconds)
            return []
        if time.monotonic() - self.sent >= KEEPALIVE / 2:
            self._send(b"\xc0\x00")
        try:
            if not self.sock or not select.select([self.sock], [], [], seconds)[0]:
                return []
            chunk = self.sock.recv(65536)
        except (OSError, ValueError):
            chunk = b""
        if not chunk:
            self.close()
            return []
        self.buffer += chunk
        found = []
        while True:
            packet = self._take()
            if packet is None:
                return found
            head, body = packet
            if head >> 4 == 3 and len(body) >= 2:
                length = struct.unpack("!H", body[:2])[0]
                skip = 2 if head & 0x06 else 0
                found.append((body[2:2 + length].decode("utf-8", "replace"),
                              body[2 + length + skip:].decode("utf-8", "replace"), bool(head & 1)))

    def _take(self):
        length, shift = 0, 0
        for at in range(1, 5):
            if len(self.buffer) <= at:
                return None
            length |= (self.buffer[at] & 0x7F) << shift
            if not self.buffer[at] & 0x80:
                break
            shift += 7
        else:
            self.close()  # not MQTT
            self.buffer = b""
            return None
        if length > 1_000_000:
            self.close()
            self.buffer = b""
            return None
        end = at + 1 + length
        if len(self.buffer) < end:
            return None
        head, body = self.buffer[0], self.buffer[at + 1:end]
        self.buffer = self.buffer[end:]
        return head, body

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None


class Publisher:
    def __init__(self, conf, chosen, client, folder=HOME_DIR, clock=time.monotonic):
        self.conf, self.chosen, self.client, self.clock = conf, chosen, client, clock
        self.topics = model.topics(conf)
        self.known_path = os.path.join(folder, model.KNOWN_FILE)
        self.status_path = os.path.join(folder, model.STATUS_FILE)
        # discovery topic -> {"section", "states": [topics]}: what the broker holds of ours, also from earlier runs
        self.known = model.read_json(self.known_path)
        self.data = {"state": None, "drives": None, "reserve": None, "action": None}
        self.sent = {}  # topic -> payload as the broker last got it
        self.entities = []
        self.beat = clock()

    def forget_sent(self):
        self.sent = {}

    def _put(self, topic, payload):
        if self.sent.get(topic) != payload and self.client.publish(topic, payload):
            self.sent[topic] = payload

    def remove(self, topic):
        row = self.known.get(topic) or {}
        done = [self.client.publish(t, "") for t in [topic, *row.get("states", [])]]
        if all(done):
            for t in [topic, *row.get("states", [])]:
                self.sent.pop(t, None)
            self.known.pop(topic, None)
        return all(done)

    def controllable(self):
        """{payload of a button} that may be pressed right now."""
        state = self.data["state"] or {}
        if not self.chosen["control"] or state.get("reserve_busy") is not False:
            return set()
        return {e["config"]["payload_press"] for e in self.entities if "payload_press" in e["config"]}

    def publish(self):
        if self.clock() - self.beat >= HEARTBEAT:
            self.beat = self.clock()
            self.forget_sent()
        entities, read = model.build(self.conf, self.chosen, self.data)
        current = {e["topic"] for e in entities}
        for topic, row in list(self.known.items()):
            section = row.get("section")
            off = not self.chosen.get(section, True) or section == "action" and not self.chosen["control"]
            button = topic.startswith("homeassistant/button/")
            if topic in current:
                continue
            if off or section in read or button and not self.chosen["control"]:
                self.remove(topic)  # gone, or not wanted any more
            elif not button:
                for state_topic in row.get("states", []):
                    if state_topic.endswith("/state"):
                        self._put(state_topic, model.UNKNOWN)  # cannot be read: unknown, not gone
        self.entities = entities
        busy = (self.data["state"] or {}).get("reserve_busy")
        self._put(self.topics["control"], "online" if self.chosen["control"] and busy is False else "offline")
        for entity in entities:
            self.known[entity["topic"]] = {"section": entity["section"], "states": list(entity["states"])}
            self._put(entity["topic"], json.dumps(entity["config"], ensure_ascii=False, sort_keys=True))
            for topic, payload in entity["states"].items():
                self._put(topic, payload)
        self._put(self.topics["availability"], "online")
        model.write_json(self.known_path, self.known)

    def remove_all(self):
        results = [self.remove(topic) for topic in list(self.known)]
        for topic in (self.topics["availability"], self.topics["control"]):
            results.append(self.client.publish(topic, ""))
        model.write_json(self.known_path, self.known)
        return all(results)

    def status(self, error=""):
        state = self.data["state"] or {}
        model.write_json(self.status_path, {
            "at": int(time.time()), "connected": self.client.sock is not None, "error": error,
            "reserve_busy": state.get("reserve_busy"),
            "entities": [{"entity_id": e["entity_id"], "name": e["name"], "section": e["section"]} for e in self.entities
                         if "payload_press" not in e["config"]],
            "buttons": sum("payload_press" in e["config"] for e in self.entities)})


class Collector(threading.Thread):
    """Asks the root helper, apart from the MQTT thread, so a slow answer never loses the connection."""

    def __init__(self, chosen, helper=None):
        super().__init__(daemon=True)
        self.chosen, self.helper = chosen, helper or machine.helper
        self.out, self.wake = queue.Queue(), threading.Event()
        self.next_slow = 0.0

    def ask(self, args, timeout):
        reply = self.helper(args, timeout=timeout)
        return (reply, "") if reply.get("ok") else (None, str(reply.get("error") or "Maskinen svarede ikke."))

    def once(self):
        result = {}
        result["state"], error = self.ask(["hass", "state"], 90)
        if time.monotonic() >= self.next_slow:
            self.next_slow = time.monotonic() + SLOW
            if self.chosen["drives"]:
                result["drives"], _ = self.ask(["hass", "drives"], 120)
            if self.chosen["standby"]:
                result["reserve"], _ = self.ask(["reserve", "status"], 90)
        self.out.put((result, error))

    def run(self):
        while True:
            self.wake.clear()
            try:
                self.once()
            except Exception as err:  # never stop asking
                log(f"reading failed: {type(err).__name__}: {err}")
            self.wake.wait(FAST)


class Commands(threading.Thread):
    """One button press at a time; the same one again while it waits or runs is dropped."""

    def __init__(self, lang, helper=None):
        super().__init__(daemon=True)
        self.lang, self.helper = lang, helper or machine.helper
        self.todo, self.done, self.waiting = queue.Queue(maxsize=8), queue.Queue(), set()

    def press(self, payload, allowed):
        if payload not in allowed or payload in self.waiting:
            return False
        try:
            self.todo.put_nowait(payload)
        except queue.Full:
            return False
        self.waiting.add(payload)
        return True

    def one(self, payload):
        kind, sid, verb = payload.split(":")
        reply = self.helper(["hass", "do", kind, verb, sid], timeout=240)
        text = f"{sid}: {model.word(verb, self.lang)}"
        if not reply.get("ok"):
            text += " - " + str(reply.get("error") or "")
        self.waiting.discard(payload)
        self.done.put(text[:250])

    def run(self):
        while True:
            payload = self.todo.get()
            try:
                self.one(payload)
            except Exception as err:
                log(f"command failed: {type(err).__name__}: {err}")
                self.waiting.discard(payload)


def clean_up(client, publisher):
    """Turned off: take the entities away. False when the broker could not be told."""
    if not publisher.known:
        return True
    if not client.host:
        return False
    return client.connect([]) and publisher.remove_all()


def main():
    conf = read_conf()
    chosen = model.settings(model.read_json(os.path.join(HOME_DIR, model.SETTINGS_FILE)))
    client = Client(conf, model.topics(conf)["availability"])
    publisher = Publisher(conf, chosen, client)
    if not chosen["enabled"]:
        if clean_up(client, publisher):
            publisher.entities = []
            client.close()
            publisher.status()
            return 0
        return 1  # systemd tries again until the entities are gone

    def stop(*_args):
        client.publish(publisher.topics["availability"], "offline")
        client._send(b"\xe0\x00")
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    collector, commands = Collector(chosen), Commands(conf.get("UI_LANGUAGE", "en"))
    collector.start()
    commands.start()
    changed = os.path.getmtime(os.path.abspath(__file__))
    retry, delay, told, have, error, dirty = 0.0, 5, 0.0, False, "", False
    while True:
        if client.sock is None and client.host and time.monotonic() >= retry:
            if client.connect([publisher.topics["command"], HA_STATUS]):
                delay, dirty = 5, True
                publisher.forget_sent()
            else:
                retry, delay = time.monotonic() + delay, min(delay * 2, 60)
        for topic, payload, retained in client.poll(1):
            if topic == HA_STATUS and payload == "online":
                publisher.forget_sent()
                dirty = True
            # a retained command is an old one that must never be carried out again
            elif topic == publisher.topics["command"] and not retained:
                commands.press(payload, publisher.controllable())
        while not commands.done.empty():
            publisher.data["action"] = commands.done.get()
            collector.wake.set()
            dirty = True
        while not collector.out.empty():
            result, error = collector.out.get()
            publisher.data.update(result)
            have, dirty = True, True
        now = time.monotonic()
        if have and client.sock is not None and (dirty or now - publisher.beat >= HEARTBEAT):
            publisher.publish()
            dirty = False
        if now - told >= 30:
            told = now
            publisher.status(error if client.host else "MQTT er ikke sat op.")
            try:
                if os.path.getmtime(os.path.abspath(__file__)) != changed:
                    return CHANGED_CODE
            except OSError:
                pass


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
