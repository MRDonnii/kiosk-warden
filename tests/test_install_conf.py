import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class InstallConfTests(unittest.TestCase):
    """install.sh must refuse values that would break kiosk.conf before it installs anything."""

    def run_install(self, **values):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = pathlib.Path(tmp.name)
        bin_dir = home / "bin"
        bin_dir.mkdir()
        calls = home / "calls.log"
        for name in ("sudo", "apt-get"):
            p = bin_dir / name
            p.write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\nexit 1\n')
            p.chmod(0o755)
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ['PATH']}", CONFIGURE_NOW="no",
                   KIOSK_WEBUI_PORT="18080", **values)
        r = subprocess.run(["bash", str(ROOT / "install.sh")], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60, start_new_session=True)
        return r, calls.read_text() if calls.exists() else ""

    def test_refuses_unsafe_values_before_installing(self):
        for var, value in (("MQTT_PASS", 'ab"cd'), ("MQTT_PASS", "pa$$w0rd"), ("MQTT_PASS", "x`id`y"),
                           ("KIOSK_NAME", "Kiosk\\1"), ("KIOSK_URL", "http://ha.test/$(id)")):
            r, calls = self.run_install(**{var: value})
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(var, r.stderr, value)
            self.assertNotIn("apt-get", calls, value)

    def test_ordinary_values_pass_the_check(self):
        r, calls = self.run_install(MQTT_PASS="Ab9xY%q!&", KIOSK_NAME="Kiosk 1")
        self.assertIn("apt-get", calls, r.stderr)  # got past the check (the stub sudo stops it there)


if __name__ == "__main__":
    unittest.main()
