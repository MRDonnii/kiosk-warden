import json
import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SELF_TEST = ROOT / "scripts" / "kiosk-self-test.sh"


class SelfTestTests(unittest.TestCase):
    def test_uses_the_settings_from_kiosk_conf(self):
        # A small screen and a DDC backend, as on a Raspberry Pi; the environment has none of the settings (MQTT start).
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        kiosk = pathlib.Path(tmp.name)
        bin_dir = kiosk / "bin"
        bin_dir.mkdir()
        (kiosk / "kiosk.conf").write_text('KIOSK_MIN_WIDTH="640"\nKIOSK_MIN_HEIGHT="400"\nKIOSK_SCREEN_BACKEND="ddc"\n')
        (kiosk / "screen-backend.sh").write_text(
            (ROOT / "scripts" / "screen-backend.sh").read_text()
            + '\nscreen_geometry() { echo \'{"width":800,"height":480,"refresh_hz":60}\'; }\nscreen_power_state() { echo On; }\n'
        )
        for name, body in (("warden-state.sh", "exit 0"), ("chrome-lifecycle.py", "exit 0"), ("port-check.sh", "echo '[]'")):
            p = kiosk / name
            p.write_text("#!/bin/sh\n" + body + "\n")
            p.chmod(0o755)
        (bin_dir / "sleep").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "sleep").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("KIOSK_")}
        env.update(KIOSK_DIR=str(kiosk), PATH=f"{bin_dir}:{os.environ['PATH']}")
        r = subprocess.run(["bash", str(SELF_TEST)], env=env, capture_output=True, text=True)
        result = json.loads((kiosk / "self_test.json").read_text())
        failed = [c["name"] for c in result["checks"] if not c["ok"]]
        self.assertEqual(failed, [], r.stdout + r.stderr)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
