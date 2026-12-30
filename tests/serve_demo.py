#!/usr/bin/env python3
"""All pages with example data in one server (login admin / test1234)."""
import json, os, sys, pathlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fake_machine
import serve_disks as D
import serve_store as S
import serve_files as F
import serve_vms as V
BASE = fake_machine.helper
ME = os.path.abspath(__file__)
data = None

def machines(state):
    demo = state.get("vms_demo")
    if demo is None:
        demo = state["vms_demo"] = V.scene_state("normal")
    V.tick(demo)
    return demo

def helper(args, state):
    if args[:1] == ["vms"] or args == ["feature", "install", "vms"]:
        demo = machines(state)
        reply = V.vms(demo, args[1:], data or {}) if args[0] == "vms" else {"ok": True, "job": V.job(demo, "feature-install", "")["id"]}
        fake_machine.save(state)
        return reply
    if args[:1] == ["budget"]:
        return V.budget(machines(state))
    reply = others(args, state)
    demo = machines(state)
    if isinstance(reply.get("jobs"), list):
        mine = [{"id": j["id"], "app": "feature" if j["what"] == "feature-install" else "vm-" + j["machine"],
                 **{k: j.get(k) for k in ("what", "state", "step", "started", "finished", "error")}} for j in demo["jobs"]]
        reply = {**reply, "jobs": mine + reply["jobs"]}
    if args == ["feature", "list"] and reply.get("features"):
        reply["features"] = [f for f in reply["features"] if f.get("id") != "vms"] + [
            {"id": "vms", "name": "Virtuelle maskiner", "installed": True, "partial": False, "packages": [], "job": None}]
    fake_machine.save(state)
    return reply

def others(args, state):
    if args == ["demo", "scene"] or args[:1] == ["demo"]:
        return {"ok": False, "error": "Ukendt handling"}
    if args[:1] in (["disks"], ["share"]) or args == ["feature", "install", "shares"]:
        D.DATA = data
        return D.helper(args, state)
    S.DATA = data
    try:
        reply = S.helper(args, state, data)
    except TypeError:
        reply = S.helper(args, state)
    if args == ["feature", "list"] and reply.get("features"):
        reply["features"] = [f for f in reply["features"] if f.get("id") != "shares"] + D.helper(args, state)["features"]
    return reply

def main():
    global data
    args = sys.argv[1:]
    fake_machine.__file__ = ME
    F.__file__ = ME  # its background jobs start this file
    if args == ["serve"]:
        F.example()
        import root_build
        os.environ["FAKE_FILES_HELPER"] = root_build.build()
        S.web()
        V.web()
        import api_areas
        for name in ("scene", "off", "keys", "cut"):
            api_areas.ACTIONS.pop(("demo", name), None)
        return fake_machine.serve()
    if args[:1] == ["vms"] and args[1:2] and args[1] in ("console", "shot", "iso-upload"):
        return V.streams(args)
    if args[:1] in (["files"], ["job"]):
        return F.files_command(args)
    fake_machine.helper = helper
    log = fake_machine.log_call
    def log_call(kind, a, d):
        global data
        data = d
        log(kind, a, d)
    fake_machine.log_call = log_call
    return fake_machine.main()

if __name__ == "__main__":
    sys.exit(main() or 0)
