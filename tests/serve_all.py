#!/usr/bin/env python3
"""Every page and part of Warden with example data in one server (login admin / test1234). Nothing is sent or contacted.

    proeverum start <name> --in <repo> --env FAKE_FILES_ROOT=/an/empty/folder -- 'python3 -B tests/serve_all.py serve'

CARE_SCENE, FAKE_EVENTS, FAKE_NOTIFY=on|off and FAKE_LANG=da|en as in the files it is made of. FAKE_WATCH=1 turns watching on.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("FAKE_NOTIFY", "on")
import serve_demo  # noqa: E402
import serve_notify  # noqa: E402,F401 - puts itself in front of serve_demo
import serve_care  # noqa: E402

serve_demo.helper = serve_care.helper
import serve_events  # noqa: E402
import serve_servers  # noqa: E402

serve_demo.helper = serve_events.helper
serve_demo.ME = os.path.abspath(__file__)


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve_servers.install()
        serve_servers.with_standby()
        if os.environ.get("FAKE_WATCH"):
            import servers
            begin = servers.Store.start

            def start(store):
                store._change(lambda conf: conf.update(watch=True))
                begin(store)

            servers.Store.start = start
    sys.exit(serve_demo.main() or 0)
