#!/usr/bin/env python3
"""tests/serve_demo.py with example machines for the page "Servere" (login admin / test1234). No network is touched."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "webui")]
os.environ.setdefault("FAKE_FILES_ROOT", tempfile.mkdtemp(prefix="warden-files-"))
import serve_demo
import servers

DOWN = {"192.168.1.40"}


def example(store):
    add = lambda name, host, checks, stats=None, page="": store.add(
        {"name": name, "host": host, "checks": checks, "stats": stats or {}, "page": page})
    add("NAS i kælderen", "192.168.1.20", [{"kind": "ping"}, {"kind": "web", "label": "Filer", "port": 80},
                                         {"kind": "port", "label": "Deling", "port": 445}], {"kind": "node"}, "http://192.168.1.20")
    add("Printer", "192.168.1.40", [{"kind": "ping"}])
    add("Mediecenteret med et meget langt navn", "media.local", [{"kind": "ping"}, {"kind": "web", "label": "Film", "port": 8096}],
        {"kind": "warden", "key": "k" * 32})


def look(store, row, check):
    if check["host"] in DOWN:
        return servers.result("down")
    if check.get("port") == 8096:
        return servers.result("trouble", "weberror", 40)
    return servers.result("up", ms=3.4 if check["kind"] == "ping" else 12)


def read_stats(store, row):
    values = servers.readings(23, 61, 93 if row["stats"]["kind"] == "node" else 40, 48 if row["stats"]["kind"] == "node" else None)
    store.stats[row["id"]] = {"at": store.clock(), "values": values, "fails": 0}


def install():
    servers.Store.look, servers.Store.read_stats = look, read_stats
    make = servers.store

    def store():
        made = make()
        if not getattr(made, "seeded", False):
            made.seeded = True
            if not os.path.exists(made.path) and not os.environ.get("FAKE_EMPTY"):
                example(made)
                seed(made)
        return made

    servers.store = store


def seed(store):
    """A day of history, so the strips have something to show."""
    real, start = store.clock, time.time()
    for step in range(47, -1, -1):
        store.clock = lambda: start - step * servers.SLOT
        for row in store.machines():
            for check in row["checks"]:
                answer = look(store, row, check)
                if step in (20, 21, 22) and row["host"] == "192.168.1.20":
                    answer = servers.result("down")
                store.record(servers.check_key(row["id"], check), answer)
                if step in (20, 21, 22) and row["host"] == "192.168.1.20":
                    store.record(servers.check_key(row["id"], check), answer)
    store.clock = real
    for row in store.machines():
        if row["stats"]["kind"] != "none":
            read_stats(store, row)
    store.save_history(force=True)


def with_standby():
    """The standby's own configuration, as the fake machine writes it, gets a main server and a witness."""
    import json
    import fake_machine
    real_dump = json.dump

    def dump(data, fh, **kwargs):
        if isinstance(data, dict) and "user_services" in data and "services" in data:
            data = {**data, "reserve": {"zigbee2mqtt": {"main_address": "192.168.1.10:8080"}, "homeassistant": {"main_address": "192.168.1.10:8123"}},
                    "reserve_witness": {"name": "Dommeren", "address": "192.168.1.12:8099"}}
        real_dump(data, fh, **kwargs)

    fake_machine.json.dump = dump


if __name__ == "__main__":
    install()
    with_standby()
    sys.exit(serve_demo.main() or 0)
