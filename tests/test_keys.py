"""The keys themselves: kept only as a hash, expiry, revoking, a broken file, the limits and the list."""
import json
import os
import pathlib
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "webui"))
import apikeys  # noqa: E402


class Store(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.now = folder.name, 1_000_000.0
        self.store = self.open()

    def open(self):
        return apikeys.Store(self.folder, clock=lambda: self.now)

    def read(self, name=apikeys.KEYS_FILE):
        return pathlib.Path(self.folder, name).read_text(encoding="utf-8")

    def test_only_a_hash_is_kept_and_only_for_the_owner(self):
        row, key = self.store.create("Claude", "read", 0)
        self.assertRegex(key, apikeys.KEY)
        self.assertNotIn(key, self.read())
        self.assertNotIn(key[3:], self.read())
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, apikeys.KEYS_FILE)).st_mode), 0o600)
        self.assertNotIn("hash", self.store.public()[0])
        self.assertEqual(self.store.public()[0]["tail"], key[-4:])
        self.assertEqual(self.open().check(key, "10.1.1.1")["id"], row["id"])

    def test_check_says_who_used_it_last(self):
        _, key = self.store.create("Claude", "run", 0)
        self.assertIsNone(self.store.public()[0]["used_at"])
        self.store.check(key, "10.1.1.1")
        self.assertEqual((self.store.public()[0]["used_at"], self.store.public()[0]["used_from"]), (1_000_000, "10.1.1.1"))
        self.now += 5
        self.store.check(key, "10.1.1.2")  # another address is written at once
        self.assertEqual(self.open().public()[0]["used_from"], "10.1.1.2")

    def test_wrong_keys_are_nobody(self):
        _, key = self.store.create("Claude", "read", 0)
        other = key[:-1] + ("A" if key[-1] != "A" else "B")
        for wrong in ("", None, "kw_", other, key + "x", key.upper(), " " + key, "kw_" + "é" * 43, 7):
            self.assertIsNone(self.store.check(wrong, "x"), wrong)

    def test_expiry_and_revoke_work_at_once(self):
        _, short = self.store.create("short", "read", 1)
        row, long = self.store.create("long", "read", 0)
        self.now += 86400
        self.assertIsNone(self.store.check(short, "x"))
        self.assertTrue(self.store.public()[0]["expired"])
        self.assertTrue(self.store.check(long, "x"))
        self.assertEqual(self.store.revoke(row["id"]), "long")
        self.assertIsNone(self.store.check(long, "x"))
        self.assertIsNone(self.open().check(long, "x"))
        self.assertIsNone(self.store.revoke(row["id"]))

    def test_what_cannot_be_made(self):
        self.store.create("Claude", "read", 0)
        for args, code in ((("", "read", 0), "name"), (("x" * 41, "read", 0), "name"), (("a\x00b", "read", 0), "name"),
                           (("claude", "read", 0), "taken"), (("a", "root", 0), "level"), (("a", "read", 2), "days"),
                           (("a", "read", -1), "days")):
            with self.assertRaises(apikeys.KeysError) as caught:
                self.store.create(*args)
            self.assertEqual(caught.exception.code, code, args)
        for n in range(apikeys.MAX_KEYS - 1):
            self.store.create(f"k{n}", "read", 0)
        with self.assertRaises(apikeys.KeysError):
            self.store.create("one more", "read", 0)

    def test_a_broken_file_lets_nobody_in_and_is_not_overwritten(self):
        _, key = self.store.create("Claude", "read", 0)
        path = pathlib.Path(self.folder, apikeys.KEYS_FILE)
        for text in ("{", '{"a":1}', '[{"id":"x"}]', json.dumps([{**json.loads(path.read_text())[0], "expires": "never"}])):
            path.write_text(text, encoding="utf-8")
            store = self.open()
            self.assertTrue(store.broken, text)
            self.assertIsNone(store.check(key, "x"))
            with self.assertRaises(apikeys.KeysError):
                store.create("new", "read", 0)
            self.assertEqual(path.read_text(encoding="utf-8"), text)
        store.revoke_all()
        self.assertFalse(self.open().broken)

    def test_levels(self):
        self.assertTrue(apikeys.allows("manage", "run"))
        self.assertTrue(apikeys.allows("run", "read"))
        self.assertFalse(apikeys.allows("read", "run"))
        self.assertFalse(apikeys.allows("run", "manage"))
        self.assertFalse(apikeys.allows("root", "read"))

    def test_the_list_merges_repeats_and_holds_no_key(self):
        for _ in range(3):
            self.store.note("Claude", "10.0.0.1", "read", "")
        self.store.note("Claude", "10.0.0.1", "app.restart", "demo")
        rows = self.open().audit()
        self.assertEqual([(r["what"], r["count"]) for r in rows], [("app.restart", 1), ("read", 3)])
        for n in range(apikeys.AUDIT_ROWS + 20):
            self.store.note("Claude", "10.0.0.1", "app.restart", f"a{n}")
        self.assertEqual(len(self.store.rows), apikeys.AUDIT_ROWS)

    def test_limits(self):
        clock = [0.0]
        window = apikeys.Window(2, 60, clock=lambda: clock[0])
        self.assertEqual((window.take("a"), window.take("a")), (0, 0))
        self.assertEqual(window.take("a"), 61)
        self.assertEqual(window.wait("a"), 61)
        self.assertEqual(window.take("b"), 0)
        clock[0] = 60
        self.assertEqual(window.take("a"), 0)
        for n in range(apikeys.MAX_ADDRESSES + 10):
            window.take(f"x{n}")
        self.assertLessEqual(len(window.times), apikeys.MAX_ADDRESSES)


if __name__ == "__main__":
    unittest.main()
