"""What could go wrong with the care of apps when things around it fail: a drive that breaks every night, one without
rights, a takeover while the clean-up waits, a list that grows for ever."""
import json
import os
import pathlib
import sys
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_care import CareCase  # noqa: E402


class WhenThingsFail(CareCase):
    def test_a_place_that_fails_every_night_does_not_fill_the_apps_own_drive(self):
        self.app()
        self.job(self.cmd("stack", "backup", "demo"))
        by_hand = self.local()
        self.turn_on()

        def broken(*_args, **_kwargs):
            raise self.m.Refused("Backuppen kunne ikke skrives (OSError)")

        self.m.care_put = broken
        for _ in range(3):
            self.night()
        self.assertEqual(self.local(), by_hand)
        self.assertEqual(self.running(), ["web"])
        self.assertEqual({r for r in self.results() if r[0] == "backup"}, {("backup", "demo", False)})

    def test_a_drive_without_rights_can_hold_the_copies(self):
        self.app()
        self.turn_on()
        real = os.fchmod

        def exfat(fd, mode):
            if ".care-backup" in os.readlink(f"/proc/self/fd/{fd}"):
                raise PermissionError(1, "Operation not permitted")
            return real(fd, mode)

        with mock.patch.object(self.m.os, "fchmod", exfat):
            self.night()
        self.assertEqual(len(self.copies()), 1)

    def test_the_clean_up_waits_for_a_takeover(self):
        self.app()
        self.turn_on()
        self.cmd("stack", "stop", "demo")
        self.m.care_change(lambda d: d["pending"].update({"demo": {"kind": "stack", "action": "backup", "job": {
            "id": "20260101-000000-abcdef", "phase": "backup", "stack_place": str(self.big), "was_running": True}}}))
        (pathlib.Path(self.m.STATE) / "reserve.json").write_text(json.dumps(
            {"run": {"what": "takeover", "state": "queued", "started": int(time.time()), "steps": []}}))
        with mock.patch.object(self.m, "queued", lambda row: bool(row)):
            self.m.care_recover_pending(self.m.load_conf())
        self.assertEqual(self.running(), [])
        self.assertIn("demo", self.m.care_state()["pending"])
        (pathlib.Path(self.m.STATE) / "reserve.json").unlink()
        self.m.care_recover_pending(self.m.load_conf())
        self.assertNotIn("demo", self.m.care_state()["pending"])

    def test_what_is_remembered_about_images_is_bounded(self):
        rows = {f"image{n}:1": {"digest": None, "tried": n, "next": n} for n in range(500)}
        self.m.care_change(lambda d: d.update(digests=rows))
        self.m.care_digest("fresh/image:1", [])
        kept = self.m.care_state()["digests"]
        self.assertEqual(len(kept), self.m.CARE_DIGESTS)
        self.assertIn("fresh/image:1", kept)


del CareCase  # its own tests run in test_care

if __name__ == "__main__":
    unittest.main()
