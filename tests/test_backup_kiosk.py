import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class BackupKioskTests(unittest.TestCase):
    def test_backup_is_private(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = pathlib.Path(tmp.name)
        kiosk = home / "kiosk"
        (kiosk / "backups").mkdir(parents=True)
        (kiosk / "backups").chmod(0o755)
        (kiosk / "kiosk.conf").write_text('BASE_TOPIC="kiosk/test"\nMQTT_HOST="127.0.0.1"\nMQTT_PORT="1"\nMQTT_PASS="secret"\n')
        shutil.copy(ROOT / "scripts" / "mqtt-lib.sh", kiosk / "mqtt-lib.sh")
        bin_dir = home / "bin"
        bin_dir.mkdir()
        (bin_dir / "mosquitto_pub").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "mosquitto_pub").chmod(0o755)
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ['PATH']}")
        r = subprocess.run(["bash", "-c", f"umask 022; exec bash {ROOT / 'scripts' / 'backup-kiosk.sh'}"],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        archive = pathlib.Path(r.stdout.strip())
        self.assertEqual(stat.S_IMODE(archive.stat().st_mode) & 0o077, 0)
        self.assertEqual(stat.S_IMODE((kiosk / "backups").stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
