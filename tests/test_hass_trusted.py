"""Tests for Home Assistant trusted_networks management in Kiosk Warden."""
import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))

import hass_trusted as ht  # noqa: E402


SAMPLE_YAML = """# Top comment
homeassistant:
  packages: !include_dir_named packages
  customize: !include customize.yaml

  # Keep this comment
  auth_providers:
  - type: trusted_networks
    trusted_networks:
    - 192.0.2.10
    trusted_users:
      192.0.2.10: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    allow_bypass_login: true
  - type: homeassistant

frontend:
  themes: !include_dir_merge_named themes/mysmarthome
"""


class HassTrustedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        (self.base / "configuration.yaml").write_text(SAMPLE_YAML, encoding="utf-8")
        (self.base / ".storage").mkdir()
        (self.base / ".storage" / "auth").write_text(json.dumps({
            "data": {
                "users": [
                    {"id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "name": "Kiosk", "is_active": True, "system_generated": False},
                    {"id": "sys123", "name": "Supervisor", "is_active": True, "system_generated": True},
                    {"id": "old999", "name": "Old", "is_active": False, "system_generated": False},
                ]
            }
        }), encoding="utf-8")

    def test_read_existing_trusted_and_users(self):
        res = ht.read_trusted(str(self.base))
        self.assertTrue(res["ok"])
        self.assertTrue(res["available"])
        self.assertTrue(res["allow_bypass_login"])
        self.assertEqual(res["entries"], [{"address": "192.0.2.10", "user_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}])
        self.assertEqual(res["users"], [{"id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "name": "Kiosk"}])

    def test_add_device_preserves_comments_and_includes(self):
        res = ht.save_trusted([
            {"address": "192.0.2.10", "user_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
            {"address": "192.0.2.20", "user_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
        ], True, str(self.base))
        self.assertTrue(res["ok"], res)
        text = (self.base / "configuration.yaml").read_text(encoding="utf-8")
        self.assertIn("# Top comment", text)
        self.assertIn("# Keep this comment", text)
        self.assertIn("packages: !include_dir_named packages", text)
        self.assertIn("themes: !include_dir_merge_named themes/mysmarthome", text)
        self.assertIn("- type: homeassistant", text)
        self.assertTrue((self.base / "configuration.yaml.bak-kiosk-warden").is_file())
        after = ht.read_trusted(str(self.base))
        self.assertEqual([e["address"] for e in after["entries"]], ["192.0.2.10", "192.0.2.20"])

    def test_rejects_wildcard_and_invalid_ip(self):
        self.assertFalse(ht.save_trusted([{"address": "0.0.0.0/0", "user_id": ""}], True, str(self.base))["ok"])
        self.assertFalse(ht.save_trusted([{"address": "not-an-ip", "user_id": ""}], True, str(self.base))["ok"])

    def test_empty_list_keeps_homeassistant_provider(self):
        res = ht.save_trusted([], False, str(self.base))
        self.assertTrue(res["ok"])
        text = (self.base / "configuration.yaml").read_text(encoding="utf-8")
        self.assertNotIn("trusted_networks", text)
        self.assertIn("- type: homeassistant", text)


if __name__ == "__main__":
    unittest.main()
