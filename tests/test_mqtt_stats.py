import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class MqttStatsTests(unittest.TestCase):
    """mqtt-stats.sh with stub tools; no publisher, so every message goes through a logging mosquitto_pub stub."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.kiosk = self.home / "kiosk"
        self.bin = self.home / "bin"
        self.kiosk.mkdir()
        self.bin.mkdir()
        self.pubs = self.home / "pubs.log"
        self.conf = self.kiosk / "kiosk.conf"
        self.conf.write_text('BASE_TOPIC="kiosk/test"\nSTATS_INTERVAL="1"\nMQTT_HOST="127.0.0.1"\nMQTT_PORT="1"\nKIOSK_URL="http://old.test/"\n')
        shutil.copy(ROOT / "scripts" / "mqtt-lib.sh", self.kiosk / "mqtt-lib.sh")
        self.stub("mosquitto_pub", f'while [ $# -gt 0 ]; do case "$1" in -t) t="$2"; shift ;; -m) m="$2"; shift ;; esac; shift; done; printf "%s %s\\n" "$t" "$m" >> "{self.pubs}"')
        self.stub("sensors", 'echo "No sensors found!" >&2; exit 1')
        self.stub("hostname", "echo 192.0.2.10")
        self.stub("uptime", "echo 'up 1 hour'")
        self.stub("pgrep", "exit 1")
        # Round 2 switches the profile; round 3 ends the run.
        self.stub("sleep", f'''n=$(( $(cat "{self.home}/n" 2>/dev/null || echo 0) + 1 )); echo $n > "{self.home}/n"
[ $n -eq 2 ] && sed -i 's|^KIOSK_URL=.*|KIOSK_URL="http://new.test/"|' "{self.conf}" && echo New > "{self.kiosk}/active_profile"
[ $n -ge 3 ] && exit 1
exit 0''')

    def stub(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)

    def run_stats(self):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}")
        r = subprocess.run(["bash", str(ROOT / "scripts" / "mqtt-stats.sh")], env=env, capture_output=True, text=True, timeout=60)
        lines = self.pubs.read_text().splitlines() if self.pubs.exists() else []
        return r, lines

    def values(self, lines, topic):
        return [l.split(" ", 1)[1] for l in lines if l.split(" ", 1)[0] == topic]

    def test_runs_without_temperature_sensors(self):
        r, lines = self.run_stats()
        self.assertEqual(len(self.values(lines, "kiosk/test/stats/cpu_temperature")), 2, r.stderr)
        self.assertEqual(self.values(lines, "kiosk/test/stats/cpu_temperature"), ["0", "0"])

    def test_url_and_profile_follow_a_profile_switch(self):
        r, lines = self.run_stats()
        self.assertEqual(self.values(lines, "kiosk/test/state/url"), ["http://old.test/", "http://new.test/"], r.stderr)
        self.assertEqual(self.values(lines, "kiosk/test/state/kiosk_profile"), ["New"])

    def test_offline_mode_publishes_offline(self):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}")
        subprocess.run(["bash", str(ROOT / "scripts" / "mqtt-stats.sh"), "offline"], env=env, capture_output=True, timeout=30)
        self.assertEqual(self.pubs.read_text().splitlines(), ["kiosk/test/online/status offline"])


if __name__ == "__main__":
    unittest.main()
