#!/usr/bin/env python3
"""Made-up network drives and folder copies on top of the demo of all pages, for screenshots (login admin / test1234).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_netdrives.py serve'

The scene is changed from the page's own console:
  KW.post('/api/server/action', {do: 'netdemo', verb: 'scene', name: 'empty'})
Scenes: normal empty nofeature standby notarget trouble. Only example data; nothing here is a real machine.
"""
import os
import sys
import time

import serve_demo
import fake_machine

ME = os.path.abspath(__file__)
NOW = int(time.time())
BASE_HELPER = serve_demo.helper


def drive(name, title, kind="smb", server="nas.home", share="backup", state="ok", write=True, used=()):
    address = f"//{server}/{share}" if kind == "smb" else f"{server}:{share}"
    return {"name": name, "title": title, "kind": kind, "server": server, "share": share, "user": "kiosk", "write": write,
            "ready": True, "state": state, "address": address, "free": 1_240_000_000_000 if state == "ok" else None,
            "total": 4_000_000_000_000 if state == "ok" else None, "used_by": list(used)}


def versions(count, files=12408):
    return [{"version": time.strftime("%Y-%m-%d_0200", time.localtime(NOW - n * 86400)), "files": files - n * 3,
             "bytes": 58_000_000_000, "complete": n != 3} for n in range(count)]


def copy(name, title, folders, dest_name, **more):
    return {"name": name, "title": title, "folders": folders, "dest": {"type": "place", "id": "usb"}, "dest_name": dest_name,
            "enabled": True, "hour": 2, "keep": 14, "months": 6, "job": None, "ok_at": NOW - 9 * 3600, "error": "", "error_at": None,
            "waiting": None, "links": True, "free": 500_000_000_000, "hold": "", "skipped": 0, "cannot": 0,
            "verify": {"at": NOW - 6 * 86400, "version": "2026-12-24_0200", "files": 12390, "bad": 0, "names": []},
            "versions": versions(9), **more}


def scene(name):
    drives = [drive("nas", "NAS i skabet", used=["Familiens billeder"]),
              drive("kontor", "Kontorets pc", server="192.168.1.40", share="Fælles dokumenter", state="down", write=False),
              drive("linux", "Gammel server", kind="nfs", server="192.168.1.41", share="/srv/arkiv", state="ready", write=False)]
    copies = [copy("billeder", "Familiens billeder", ["Familie / Billeder", "Data / scanninger"], "NAS i skabet"),
              copy("papirer", "Papirer", ["Kontor"], "USB-disken", enabled=False, links=False, ok_at=None, versions=[],
                   verify=None)]
    targets = [{"type": "place", "id": "usb", "name": "USB-disken"}, {"type": "net", "id": "nas", "name": "NAS i skabet"}]
    reply = {"drives": drives, "installed": True, "install_job": None, "standby": False}
    lists = {"copies": copies, "targets": targets, "standby": False, "ready": True}
    if name == "empty":
        reply["drives"], lists["copies"] = [], []
    if name == "nofeature":
        reply.update(drives=[], installed=False)
        lists["copies"] = []
    if name == "notarget":
        reply["drives"], lists["copies"], lists["targets"] = [], [], []
    if name == "standby":
        reply["standby"] = lists["standby"] = True
    if name == "trouble":
        copies[0].update(error="Forbindelsen til drevet blev afbrudt. Kopien fortsætter, hvor den slap, næste gang.",
                         hold="Der er kun 40 filer mod 12408 sidst. Intet gammelt slettes, før du har set efter og trykket på, "
                              "at det er i orden.", cannot=2, verify={"at": NOW - 86400, "files": 12390, "bad": 3, "names": []})
        copies[1].update(dest_name="", job={"id": "20261230-020000-abc123", "what": "fbackup-run"})
    return {"net": reply, "copies": lists}


def entry(name, folder=True, size=None, **more):
    return {"name": name, "dir": folder, "size": size, "mtime": NOW - 86400, **more}


def helper(args, state):
    if args[:1] == ["netdemo"]:
        state["net_demo"] = scene(args[1])
        fake_machine.save(state)
        return {"ok": True}
    demo = state.get("net_demo") or scene("normal")
    if args[:1] == ["netdrive"]:
        verb = args[1]
        if verb == "list":
            return {"ok": True, **demo["net"]}
        if verb == "find":
            return {"ok": True, "servers": [{"address": "192.168.1.20", "name": "nas.home", "smb": True, "nfs": True},
                                            {"address": "192.168.1.40", "name": "", "smb": True, "nfs": False}]}
        if verb == "shares":
            return {"ok": True, "listed": True, "shares": [{"name": "backup", "note": "Kopier"}, {"name": "Fælles dokumenter", "note": ""}]}
        return {"ok": True, "free": 1_240_000_000_000, "job": "20261230-120000-abc123", "drive": "nas"}
    if args[:1] == ["copies"]:
        verb = args[1]
        if verb == "list":
            return {"ok": True, **demo["copies"]}
        if verb == "browse":
            data = serve_demo.data or {}
            path = data.get("path", "")
            if not path:
                return {"ok": True, "total": 2, "files": 12408,
                        "entries": [entry("Billeder", label="Familie / Billeder"), entry("scanninger", label="Data / scanninger")]}
            return {"ok": True, "total": 4, "files": 12408,
                    "entries": [entry("2025"), entry("2026"), entry("sommerferie ved vandet med hele familien.jpg", False, 4_200_000),
                                entry("noter.txt", False, 1200)]}
        return {"ok": True, "job": "20261230-120000-abc123", "copy": "ny", "links": True}
    return BASE_HELPER(args, state)


def web():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ME)), "webui"))
    import api_areas
    import machine
    api_areas.ACTIONS[("netdemo", "scene")] = lambda req: (machine.helper(["netdemo", str(req.get("name"))]), 200)


def main():
    serve_demo.ME = ME  # the server calls this file as its helper
    serve_demo.helper = helper
    if sys.argv[1:] == ["serve"]:
        web()
    return serve_demo.main()


if __name__ == "__main__":
    sys.exit(main() or 0)
