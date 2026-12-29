"""The web part of Apps: hostile requests never reach the helper, and every message has English."""
import ast
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
sys.path.insert(0, str(ROOT / "tests"))
import api_apps  # noqa: E402
import api_areas  # noqa: E402
import root_build  # noqa: E402
import server  # noqa: E402

DANISH = re.compile(r"[æøåÆØÅ]|\b(ikke|og|til|kan|den|der|med|eller|findes|allerede|skal|kunne|blev|af|på)\b", re.I)


class Web(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def helper(args, data=None, timeout=60):
            self.calls.append((args, data))
            return {"ok": True}

        patcher = mock.patch.object(api_apps.machine, "helper", helper)
        patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, path, **query):
        return api_areas.get(path, {k: [v] for k, v in query.items()})

    def act(self, do, verb, **req):
        return api_areas.action(do, verb, {"do": do, "verb": verb, **req})

    def test_the_area_is_collected(self):
        self.assertNotIn("api_apps", api_areas.BROKEN)
        self.assertIn("/api/apps", api_areas.GET)

    def test_reads(self):
        for path, query, args in (("/api/apps", {}, ["stack", "apps"]), ("/api/apps/stack", {"id": "demo"}, ["stack", "get", "demo"]),
                                  ("/api/apps/log", {"id": "demo", "service": "web"}, ["stack", "log", "demo", "web"]),
                                  ("/api/apps/backups", {"id": "demo"}, ["stack", "backups", "demo"]),
                                  ("/api/apps/removed", {}, ["stack", "removed"]), ("/api/apps/store", {}, ["store", "list"]),
                                  ("/api/apps/store/app", {"id": "jellyfin"}, ["store", "get", "jellyfin"]),
                                  ("/api/apps/features", {}, ["feature", "list"]), ("/api/apps/budget", {}, ["budget"])):
            with self.subTest(path=path):
                self.calls.clear()
                self.assertEqual(self.get(path, **query)[1], 200)
                self.assertEqual(self.calls[0][0], args)

    def test_actions(self):
        spec = {"id": "demo", "compose": "x"}
        for req, args, data in (
                (("stack", "check", {"spec": spec}), ["stack", "check"], spec),
                (("stack", "install", {"spec": spec}), ["stack", "install"], spec),
                (("stack", "edit", {"name": "demo", "spec": {}}), ["stack", "edit", "demo"], {}),
                (("stack", "start", {"name": "demo"}), ["stack", "start", "demo"], None),
                (("stack", "stop", {"name": "demo"}), ["stack", "stop", "demo"], None),
                (("stack", "restart", {"name": "demo"}), ["stack", "restart", "demo"], None),
                (("stack", "remove", {"name": "demo"}), ["stack", "remove", "demo"], None),
                (("stack", "backup", {"name": "demo"}), ["stack", "backup", "demo"], None),
                (("stack", "update", {"name": "demo"}), ["stack", "update", "demo"], None),
                (("stack", "update", {"name": "demo", "accept": True}), ["stack", "update", "demo", "--accept"], None),
                (("stack", "update", {"name": "demo", "accept": "yes"}), ["stack", "update", "demo"], None),
                (("stack", "restore", {"name": "demo", "file": "20260101-000000.tar.gz"}),
                 ["stack", "restore", "demo", "20260101-000000.tar.gz"], None),
                (("stack", "purge", {"name": "demo-20260101-000000", "place": "system"}),
                 ["stack", "purge", "system", "demo-20260101-000000"], None),
                (("stack", "recover-data", {"name": "demo", "file": "demo-20260101-000000"}),
                 ["stack", "recover", "demo", "demo-20260101-000000"], None),
                (("store", "refresh", {}), ["store", "refresh"], None),
                (("feature", "install", {"name": "compose"}), ["feature", "install", "compose"], None)):
            with self.subTest(req=req):
                self.calls.clear()
                self.assertEqual(self.act(req[0], req[1], **req[2])[1], 200)
                self.assertEqual(self.calls, [(args, data)])

    def test_hostile_requests_never_reach_the_helper(self):
        for path, query in (("/api/apps/stack", {"id": "../x"}), ("/api/apps/stack", {}), ("/api/apps/log", {"id": "demo", "service": "-f"}),
                            ("/api/apps/log", {"id": "-x"}), ("/api/apps/store/app", {"id": "a" * 40}),
                            ("/api/apps/backups", {"id": "demo\n"}), ("/api/apps/store/icons", {"ids": "../../etc/passwd"}),
                            ("/api/apps/store/icons", {"ids": ",".join(["ab"] * 100)})):
            with self.subTest(path=path, query=query):
                self.assertEqual(self.get(path, **query)[1], 400)
        for do, verb, req in (("stack", "start", {"name": "../x"}), ("stack", "start", {"name": "--all"}), ("stack", "remove", {}),
                              ("stack", "install", {"spec": "x"}), ("stack", "install", {}), ("stack", "check", {"spec": []}),
                              ("stack", "edit", {"name": "demo"}), ("stack", "update", {"name": ["demo"]}),
                              ("stack", "restore", {"name": "demo", "file": "../../x"}), ("stack", "purge", {"name": "..", "place": "system"}),
                              ("stack", "purge", {"name": "demo-20260101-000000", "place": "/"}),
                              ("stack", "recover-data", {"name": "demo", "file": "demo-backup"}),
                              ("feature", "install", {"name": "everything"}), ("feature", "install", {"name": "--force"})):
            with self.subTest(do=do, verb=verb, req=req):
                self.assertEqual(self.act(do, verb, **req)[1], 400)
        self.assertIsNone(self.act("stack", "prune"))
        self.assertEqual(self.calls, [])

    def test_icons_are_read_from_the_store_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = pathlib.Path(tmp)
            (store / "current" / "icons").mkdir(parents=True)
            (store / "secret").write_text("secret")
            (store / "current" / "icons" / "good.png").write_bytes(b"\x89PNG")
            (store / "current" / "icons" / "linked.png").symlink_to(store / "secret")
            (store / "current" / "icons" / "huge.png").write_bytes(b"x" * (api_apps.ICON_BYTES + 1))
            rows = [{"id": "good", "icon": "good.png"}, {"id": "linked", "icon": "linked.png"}, {"id": "huge", "icon": "huge.png"},
                    {"id": "out", "icon": "../../secret"}, {"id": "none", "icon": ""}]
            (store / "current" / "index.json").write_text(json.dumps({"apps": rows}))
            with mock.patch.object(api_apps, "STORE_DIR", tmp):
                reply, status = self.get("/api/apps/store/icons", ids="good,linked,huge,out,none,missing")
            self.assertEqual((status, reply["icons"]), (200, {"good": "data:image/png;base64,iVBORw=="}))
            for broken in ("", "[]", '{"apps": 1}', '{"apps": [1]}', "{"):
                (store / "current" / "index.json").write_text(broken)
                with mock.patch.object(api_apps, "STORE_DIR", tmp):
                    self.assertEqual(self.get("/api/apps/store/icons", ids="good")[0]["icons"], {})


def samples():
    """Every Danish message the four helper modules can give, with a 7 for each value put into it."""
    def text(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(text(v) if isinstance(v, ast.Constant) else "7" for v in node.values)
        if isinstance(node, ast.BinOp):
            left, right = text(node.left), text(node.right)
            return None if left is None and right is None else (left or "7") + (right or "7")
        if isinstance(node, ast.IfExp):
            return text(node.body)
        return None

    found = []
    for name in ("60_feature.py", "61_budget.py", "62_store.py", "63_stack.py"):
        for node in ast.walk(ast.parse((ROOT / "rootsrc" / name).read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id == "Refused" and node.args:
                found.append(text(node.args[0]))
            elif node.func.id == "stack_ask" and len(node.args) == 5:
                found.append(text(node.args[3]))
    return [f for f in found if f and f != "7"]


class English(unittest.TestCase):
    def test_every_message_is_translated(self):
        messages = samples()
        self.assertGreater(len(messages), 100)
        for message in messages:
            english = server.localize_html(message, "en")
            with self.subTest(message=message):
                self.assertIsNone(DANISH.search(english), english)

    def test_fallback_messages_are_translated(self):
        m = root_build.load(only=["63_stack.py"])
        for message in (m.STACK_NO_COMPOSE, "Docker kunne ikke udføre det", "Appen kunne ikke startes",
                        "Compose-filen kan ikke læses: ukendt fejl", "Pakkerne kan ikke installeres: apt-get fejlede"):
            with self.subTest(message=message):
                english = server.localize_html(message, "en")
                self.assertIsNone(DANISH.search(english), english)

    def test_who_has_a_port_is_translated(self):
        m = root_build.load(only=["63_stack.py"])
        for port, who in m.STACK_RESERVED_PORTS.items():
            message = f"Porten {port} bruges allerede af {who}. Vælg en anden port."
            english = server.localize_html(message, "en")
            with self.subTest(port=port):
                self.assertIsNone(DANISH.search(english), english)
                self.assertNotRegex(english, "husets|netv|reserven|fjern|krypteret")

    def test_why_an_app_is_refused_is_translated(self):
        m = root_build.load(only=["63_stack.py"])
        for key, (danish, _) in m.STACK_KEY_TEXT.items():
            english = server.localize_html(f"web {danish}.", "en")
            with self.subTest(key=key):
                self.assertIsNone(DANISH.search(english), english)


if __name__ == "__main__":
    unittest.main()
