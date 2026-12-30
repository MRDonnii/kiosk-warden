"""/mcp as both kinds of MCP client use it (2026-07-28 without a handshake, 2025-11-25 with one)."""
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fake_keys  # noqa: E402
import apimcp  # noqa: E402

META = "io.modelcontextprotocol/"


class Mcp(unittest.TestCase):
    def setUp(self):
        self.web = fake_keys.Web(self)
        self.machine = self.web.machine

    def send(self, message, key=None, headers=None, raw=None):
        key = key or self.web.key("manage", name=f"k{len(self.web.keys.keys)}")
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **(headers or {})}
        status, _, body = self.web.request("POST", "/mcp", key, raw if raw is not None else json.dumps(message), headers)
        return status, body

    def rpc(self, method, params=None, key=None):
        return self.send({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, key)

    def modern(self, method, params=None, key=None, headers=None, version="2026-07-28"):
        params = {**(params or {}), "_meta": {META + "protocolVersion": version, META + "clientCapabilities": {}}}
        head = {"MCP-Protocol-Version": version, "Mcp-Method": method}
        if method == "tools/call":
            head["Mcp-Name"] = params.get("name", "")
        head.update(headers or {})
        head = {k: v for k, v in head.items() if v is not None}
        return self.send({"jsonrpc": "2.0", "id": "a", "method": method, "params": params}, key, head)

    def call(self, name, args=None, level="manage"):
        status, body = self.rpc("tools/call", {"name": name, "arguments": args or {}}, self.web.key(level, name=f"c{len(self.web.keys.keys)}"))
        self.assertEqual(status, 200)
        return body

    def test_handshake(self):
        for wanted, got in (("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18"), ("2024-01-01", "2025-11-25")):
            status, body = self.rpc("initialize", {"protocolVersion": wanted, "capabilities": {}})
            self.assertEqual((status, body["result"]["protocolVersion"]), (200, got))
            self.assertIn("tools", body["result"]["capabilities"])
        self.assertEqual(self.send({"jsonrpc": "2.0", "method": "notifications/initialized"}), (202, b""))
        self.assertEqual(self.rpc("ping")[1]["result"], {})
        self.assertEqual(self.rpc("resources/list")[1]["error"]["code"], -32601)

    def test_tools_follow_the_key_and_none_destroys(self):
        expected = {"read": {"overview", "find_problems", "list_apps", "list_machines", "list_jobs", "read_app_log"}}
        expected["run"] = expected["read"] | {"restart_app"}
        expected["manage"] = expected["run"] | {"backup_app"}
        for level, names in expected.items():
            tools = self.rpc("tools/list", key=self.web.key(level, name=level))[1]["result"]["tools"]
            self.assertEqual({t["name"] for t in tools}, names)
            for tool in tools:
                self.assertFalse(tool["annotations"]["destructiveHint"])
                self.assertFalse(tool["inputSchema"]["additionalProperties"])
        for name in apimcp.TOOLS:
            self.assertNotRegex(name, "delete|remove|format|purge|user|takeover|giveback|screen|power|restore")

    def test_every_tool_answers(self):
        for name in apimcp.TOOLS:
            args = {"app": "demo"} if "app" in apimcp.TOOLS[name][4] else {}
            result = self.call(name, args)["result"]
            self.assertFalse(result["isError"], (name, result))
            self.assertTrue(result["content"][0]["text"])
        self.assertEqual(self.machine.changes(), [["stack", "restart", "demo"], ["stack", "backup", "demo"]])

    def test_overview_is_plain_words_and_says_what_is_unknown(self):
        text = self.call("overview", level="read")["result"]["content"][0]["text"]
        for expected in ("Apps: 4 af 5 kører", "Maskiner: 0 af 1", "50 GB ledig", "Hovedserveren: svarer", "kun læse"):
            self.assertIn(expected, text)
        self.machine.fail = {"stack apps": "nej", "reserve status": "nej", "list": "nej", "disks list": "nej"}
        text = self.call("overview")["result"]["content"][0]["text"]
        for expected in ("Apps: ukendt", "Reserven: ukendt", "Ledig plads: ukendt", "Kunne ikke læses"):
            self.assertIn(expected, text)
        self.assertNotRegex(text, "klar|alt er")

    def test_a_log_is_fenced_as_untrusted(self):
        text = self.call("read_app_log", {"app": "demo"})["result"]["content"][0]["text"]
        self.assertIn("UNTRUSTED", text)
        mark = re.search(r"--- begin ([0-9a-f]{12})\n", text)[1]
        self.assertTrue(text.endswith(f"\n--- end {mark}"))
        self.assertNotEqual(mark, "deadbeef")
        self.assertNotIn("hunter2", text)

    def test_refusals(self):
        for name, args, level in (("restart_app", {"app": "demo"}, "read"), ("backup_app", {"app": "demo"}, "run"),
                                  ("delete_app", {"app": "demo"}, "manage"), ("restart_app", {}, "run"),
                                  ("restart_app", {"app": 5}, "run"), ("restart_app", {"app": "demo", "force": True}, "run")):
            self.assertEqual(self.call(name, args, level)["error"]["code"], -32602, (name, args, level))
        for args in ({"app": "mqtt-reserve"}, {"app": "locked-one"}, {"app": "nope"}):
            self.assertTrue(self.call("restart_app", args)["result"]["isError"], args)
        self.machine.reserve["run"] = {"state": "running", "what": "takeover"}
        self.assertTrue(self.call("restart_app", {"app": "demo"})["result"]["isError"])
        self.assertFalse(self.call("list_apps")["result"]["isError"])
        self.assertEqual(self.machine.changes(), [])

    def test_changes_are_limited(self):
        key = self.web.key("run", name="often")
        results = [self.rpc("tools/call", {"name": "restart_app", "arguments": {"app": "demo"}}, key)[1]["result"] for _ in range(12)]
        self.assertEqual([r["isError"] for r in results], [False] * 10 + [True] * 2)
        self.assertEqual(len(self.machine.changes()), 10)
        self.assertIn(("restart_app", "rate_limited"), [(r["what"], r["result"]) for r in self.web.keys.audit()])

    def test_2026_07_28(self):
        status, body = self.modern("server/discover")
        self.assertEqual((status, body["result"]["resultType"]), (200, "complete"))
        self.assertIn("2026-07-28", body["result"]["supportedVersions"])
        status, body = self.modern("tools/list")
        self.assertEqual((body["result"]["cacheScope"], body["result"]["resultType"]), ("private", "complete"))
        status, body = self.modern("tools/call", {"name": "list_apps"})
        self.assertEqual((status, body["result"]["isError"], body["id"]), (200, False, "a"))
        status, body = self.modern("tools/call", {"name": "list_apps"}, headers={"Mcp-Name": "=?base64?bGlzdF9hcHBz?="})
        self.assertEqual(status, 200)
        for headers in ({"Mcp-Method": None}, {"Mcp-Method": "tools/list"}, {"Mcp-Name": "overview"}, {"Mcp-Name": None},
                        {"MCP-Protocol-Version": "2025-11-25"}, {"MCP-Protocol-Version": None}):
            status, body = self.modern("tools/call", {"name": "list_apps"}, headers=headers)
            self.assertEqual((status, body["error"]["code"]), (400, -32020), headers)
        status, body = self.modern("tools/list", version="2099-01-01")
        self.assertEqual((status, body["error"]["code"]), (400, -32022))
        self.assertIn("2026-07-28", body["error"]["data"]["supported"])
        status, body = self.modern("prompts/list")
        self.assertEqual((status, body["error"]["code"]), (404, -32601))
        status, body = self.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {
            "_meta": {META + "protocolVersion": "2026-07-28"}}}, headers={"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/list"})
        self.assertEqual((status, body["error"]["code"]), (400, -32602))

    def test_garbage(self):
        for raw, code in (("{", -32700), ("\xff", -32700), ("[]", -32600), ("[{}]", -32600), ('"x"', -32600),
                          ('{"jsonrpc":"1.0","id":1,"method":"ping"}', -32600), ('{"jsonrpc":"2.0","id":null,"method":"ping"}', -32600),
                          ('{"jsonrpc":"2.0","id":1,"method":"ping","params":[]}', -32602), ("[" * 30000, -32700)):
            status, body = self.send(None, raw=raw)
            self.assertEqual((status, body["error"]["code"]), (400, code), raw[:40])
        self.assertEqual(self.send(None, raw="{}", headers={"Content-Type": "text/plain"})[0], 415)
        status, body = self.send({"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"MCP-Protocol-Version": "1999-01-01"})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
