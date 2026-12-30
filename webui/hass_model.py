"""What Home Assistant gets about the server: the settings, the entities and the example card.

Pure functions, shared by the publisher (scripts/mqtt-server.py) and the page. Nothing here talks to anything. The ids and
topics all carry "srv"/"server", so they never meet the ones mqtt-discovery.sh makes.
"""
import hashlib
import json
import os
import re
import tempfile
import time


SETTINGS_FILE = "mqtt-server.json"  # in ~/kiosk
STATUS_FILE = "mqtt-server-status.json"
KNOWN_FILE = "mqtt-server-known.json"
UNIT = "kiosk-mqtt-server.service"
SECTIONS = ("apps", "vms", "drives", "standby", "backup")
DEFAULTS = {"enabled": False, "apps": True, "vms": True, "drives": True, "standby": True, "backup": True, "control": False}
UNKNOWN = "None"  # Home Assistant shows such a sensor as unknown
VERBS = ("start", "stop", "restart")
ID = re.compile(r"[a-z0-9][a-z0-9-]{1,30}")

WORDS = {  # key: (Danish, English)
    "running": ("Kører", "Running"), "stopped": ("Stoppet", "Stopped"), "off": ("Slukket", "Off"),
    "partial": ("Kører kun delvist", "Partly running"), "restarting": ("Genstarter", "Restarting"),
    "exited": ("Stoppet", "Stopped"), "created": ("Stoppet", "Stopped"), "dead": ("Stoppet", "Stopped"),
    "paused": ("På pause", "Paused"), "stopping": ("Lukker ned", "Shutting down"), "missing": ("Mangler", "Missing"),
    "h_ok": ("God", "Good"), "h_warn": ("Hold øje", "Watch it"), "h_fail": ("Fejl", "Failing"),
    "h_sleeping": ("Sover", "Asleep"), "ready": ("Klar", "Ready"), "not_ready": ("Ikke klar", "Not ready"),
    "active": ("Har overtaget", "Has taken over"),
    "update": ("opdatering", "update"), "start": ("start", "start"), "stop": ("stop", "stop"), "restart": ("genstart", "restart"),
    "health": ("helbred", "health"), "temp": ("temperatur", "temperature"), "free": ("ledig plads", "free space"),
    "used": ("brugt", "used"), "standby": ("Reserven", "Standby"), "copy": ("Reservens kopi", "Standby copy"),
    "backup": ("Seneste app-backup", "Latest app backup"), "action": ("Seneste handling", "Latest action"),
}


def word(key, lang):
    pair = WORDS.get(key)
    return pair[0 if lang == "da" else 1] if pair else key


def settings(raw):
    """Only the known switches, and only real booleans."""
    raw = raw if isinstance(raw, dict) else {}
    return {key: raw[key] if isinstance(raw.get(key), bool) else value for key, value in DEFAULTS.items()}


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            found = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return {}
    return found if isinstance(found, dict) else {}


def write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".mqtt-server.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def ha_slug(text):
    """As Home Assistant makes an entity id from a name (close enough for plain names)."""
    text = str(text).lower().replace("æ", "ae").replace("ø", "o").replace("å", "a")
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def slug(text):
    """Safe in a topic and an entity id; two different names never become the same one."""
    plain = re.sub(r"[^a-z0-9_]+", "_", str(text).lower()).strip("_")[:40]
    if re.fullmatch(r"[a-z0-9-]+", str(text)) and len(str(text)) <= 40:
        return plain
    return f"{plain}_{hashlib.sha1(str(text).encode()).hexdigest()[:6]}".lstrip("_")


def broker(conf):
    kiosk = re.sub(r"[^A-Za-z0-9_-]", "_", conf.get("KIOSK_ID") or "kiosk")
    base = conf.get("BASE_TOPIC") or f"home/kiosk/{kiosk}"
    return kiosk, base


def topics(conf):
    _, base = broker(conf)
    return {"availability": f"{base}/server/availability", "control": f"{base}/server/control",
            "command": f"{base}/server/command", "action": f"{base}/server/action"}


class Builder:
    def __init__(self, conf):
        self.kiosk, self.base = broker(conf)
        self.lang = conf.get("UI_LANGUAGE", "en")
        self.topics = topics(conf)
        name = conf.get("KIOSK_NAME") or "Kiosk"
        self.device = {"identifiers": [f"{self.kiosk}_server"], "name": f"{name} server", "manufacturer": "Kiosk Warden",
                       "via_device": conf.get("KIOSK_ID") or "kiosk"}
        self.entities = []

    def add(self, section, component, obj, name, state=None, attrs=None, control=False, **extra):
        uniq = f"{self.kiosk}_srv_{obj}"
        available = [{"topic": self.topics["availability"]}]
        if control:
            available.append({"topic": self.topics["control"]})
        config = {"name": name, "unique_id": uniq, "default_entity_id": f"{component}.{ha_slug(self.kiosk)}_srv_{obj}",
                  "availability": available, "availability_mode": "all", "device": self.device, **extra}
        entity = {"topic": f"homeassistant/{component}/{self.kiosk}/srv_{obj}/config", "section": section, "name": name,
                  "entity_id": config["default_entity_id"], "config": config, "states": {}}
        if component != "button":
            config["state_topic"] = f"{self.base}/server/{obj}/state"
            entity["states"][config["state_topic"]] = UNKNOWN if state is None else str(state)
        if attrs is not None:
            config["json_attributes_topic"] = f"{self.base}/server/{obj}/attrs"
            entity["states"][config["json_attributes_topic"]] = json.dumps(attrs, ensure_ascii=False, sort_keys=True)
        self.entities.append(entity)

    def buttons(self, section, prefix, kind, row):
        for verb, ico in (("start", "mdi:play"), ("stop", "mdi:stop"), ("restart", "mdi:restart")):
            self.add(section, "button", f"{prefix}_{verb}", f'{row["name"]} {word(verb, self.lang)}', control=True,
                     command_topic=self.topics["command"], payload_press=f'{kind}:{row["id"]}:{verb}', icon=ico)


def timestamp(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(seconds)) if isinstance(seconds, (int, float)) and seconds > 0 else None


def build(conf, chosen, data):
    """data: {"state": "hass state" reply, "drives": ..., "reserve": "reserve status" reply, "action": text}; a part that
    could not be read is None. Returns (entities, the sections that could be read)."""
    b = Builder(conf)
    lang, read = b.lang, set()
    state = data.get("state") or {}
    control = chosen["control"]
    apps = state.get("apps")
    if apps is not None:
        read.add("apps")
    if chosen["apps"]:
        for row in apps or []:
            key = slug(row["id"])
            seen = None if row["state"] == "unknown" else word(row["state"], lang)
            b.add("apps", "sensor", f"app_{key}", row["name"], seen, icon="mdi:application-outline")
            if row["update"] is not None:
                b.add("apps", "binary_sensor", f"app_{key}_update", f'{row["name"]} {word("update", lang)}',
                      "ON" if row["update"] else "OFF", device_class="update", payload_on="ON", payload_off="OFF")
            if control and row["control"] and ID.fullmatch(row["id"]):
                b.buttons("apps", f"app_{key}", "app", row)
    vms = state.get("vms")
    if vms is not None:
        read.add("vms")
    if chosen["vms"]:
        for row in vms or []:
            key = slug(row["id"])
            seen = None if row["state"] == "unknown" else word(row["state"], lang)
            b.add("vms", "sensor", f"vm_{key}", row["name"], seen, icon="mdi:monitor-multiple")
            if control and row["control"]:
                b.buttons("vms", f"vm_{key}", "vm", row)
    drives = data.get("drives")
    if drives is not None:
        read.add("drives")
    if chosen["drives"]:
        for disk in (drives or {}).get("disks", []):
            key = "disk_" + hashlib.sha1(disk["id"].encode()).hexdigest()[:10]
            health = None if disk["health"] == "unknown" else word("h_" + disk["health"], lang)
            b.add("drives", "sensor", f"{key}_health", f'{disk["name"]} {word("health", lang)}', health, icon="mdi:harddisk")
            b.add("drives", "sensor", f"{key}_temp", f'{disk["name"]} {word("temp", lang)}', disk["temperature"],
                  device_class="temperature", unit_of_measurement="°C", state_class="measurement")
        for place in (drives or {}).get("places", []):
            key, total, free = f'place_{slug(place["id"])}', place["total"], place["free"]
            b.add("drives", "sensor", f"{key}_free", f'{place["name"]} {word("free", lang)}',
                  None if free is None else int(free // 10 ** 9), unit_of_measurement="GB", device_class="data_size",
                  state_class="measurement")
            b.add("drives", "sensor", f"{key}_used", f'{place["name"]} {word("used", lang)}',
                  None if not total or free is None else round(100 * (total - free) / total),
                  unit_of_measurement="%", state_class="measurement", icon="mdi:chart-donut")
    reserve = data.get("reserve")
    if reserve is not None:
        read.add("standby")
    # no standby on this machine: no entities. Unreadable: the ones already there turn unknown.
    if chosen["standby"] and reserve and reserve.get("configured"):
        items = reserve.get("items") or []
        ready = reserve.get("ready")
        key = "active" if reserve.get("active") or any(i.get("running") for i in items) else \
            None if ready is None else "ready" if ready else "not_ready"
        problems = [f'{i["name"]}: {p["text"]}' for i in items for p in i.get("problems", []) if p.get("level") != "note"]
        b.add("standby", "sensor", "standby", word("standby", lang), None if key is None else word(key, lang),
              {"problems": problems[:20]}, icon="mdi:shield-check")
        copies = [i["copy"]["ok_at"] for i in items if i.get("copy")]
        # the oldest of the copies is the one that decides; none, or one that never succeeded, is unknown
        oldest = min(copies) if copies and min(copies) > 0 else None
        b.add("standby", "sensor", "standby_copy", word("copy", lang), timestamp(oldest), device_class="timestamp")
    backup = state.get("backup")
    if backup is not None:
        read.add("backup")
    if chosen["backup"] and backup is not None:
        b.add("backup", "sensor", "backup", word("backup", lang), timestamp(backup["at"]), device_class="timestamp")
    if control:
        read.add("action")
        b.add("action", "sensor", "action", word("action", lang), data.get("action"), icon="mdi:history")
    return b.entities, read


def card(conf, entities):
    """A dashboard card in YAML. Text is written as JSON strings, which YAML reads as they are."""
    lang = conf.get("UI_LANGUAGE", "en")
    name = ha_slug(conf.get("KIOSK_NAME") or "Kiosk")
    groups = [("Server", ("standby", "backup", "action")), ("Apps", ("apps",)),
              ("Virtuelle maskiner" if lang == "da" else "Virtual machines", ("vms",)),
              ("Drev" if lang == "da" else "Drives", ("drives",))]
    machine = "Maskinen" if lang == "da" else "The machine"
    note = ("# Kiosk Warden laver disse tre selv. Har du omdøbt enheden, så ret navnene." if lang == "da" else
            "# Kiosk Warden makes these three itself. If you renamed the device, change the names.")
    out = ["type: vertical-stack", "cards:", "  - type: entities", f"    title: {json.dumps(machine, ensure_ascii=False)}",
           f"    {note}", "    entities:"]
    out += [f"      - sensor.{name}_{kind}" for kind in ("processor_usage", "memory_usage", "processor_temperature")]
    for title, sections in groups:
        rows = [e for e in entities if e.get("section") in sections]
        if not rows:
            continue
        out += ["  - type: entities", f"    title: {json.dumps(title, ensure_ascii=False)}", "    entities:"]
        for e in rows:
            out += [f'      - entity: {e["entity_id"]}', f'        name: {json.dumps(e["name"], ensure_ascii=False)}']
    return "\n".join(out) + "\n"
