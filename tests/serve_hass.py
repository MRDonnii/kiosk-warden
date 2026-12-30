#!/usr/bin/env python3
"""The demo server with a made-up publisher for the page "Home Assistant" (login admin / test1234).

  proeverum start <name> --om "..." -- 'python3 -B tests/serve_hass.py serve'
"""
import os
import sys
import time

import serve_demo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "webui"))


def status():
    import api_hass
    import hass_model as model
    conf = {"KIOSK_ID": "kiosk", "KIOSK_NAME": "Kiosk", "UI_LANGUAGE": os.environ.get("FAKE_LANG", "da")}
    app = {"id": "jellyfin", "name": "Jellyfin", "kind": "stack", "state": "running", "update": True, "control": True, "why": ""}
    entities, _ = model.build(conf, api_hass.chosen(), {"state": {"apps": [app], "vms": [], "backup": {"at": 1}}})
    return {"alive": True, "connected": True, "error": "",
            "entities": [{"entity_id": e["entity_id"], "name": e["name"], "section": e["section"]} for e in entities]}


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        import api_hass
        api_hass.status = status
        api_hass.apply = lambda wanted: True
        serve_demo.ME = os.path.abspath(serve_demo.__file__)
    sys.exit(serve_demo.main() or 0)
