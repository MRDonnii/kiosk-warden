import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "claude-code-update.sh"


class ClaudeCodeUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.log = self.dir / "mqtt.log"
        (self.dir / "mqtt-lib.sh").write_text(
            'KIOSK_ID=test_kiosk\nBASE_TOPIC=home/kiosk/test_kiosk\n'
            f'mqtt_pub() {{ printf "%s\\t%s\\n" "$1" "$2" >> "{self.log}"; }}\n')
        self.version = self.dir / "version"
        self.version.write_text("2.1.280")
        self.claude = self.dir / "claude"
        self.claude.write_text(
            "#!/usr/bin/env bash\n"
            f'if [[ "$1" == --version ]]; then echo "$(cat {self.version}) (Claude Code)"; exit 0; fi\n'
            f'if [[ "$1" == update ]]; then [[ -f {self.dir}/fail ]] && {{ echo "network down"; exit 1; }}; echo 2.1.322 > {self.version}; echo updated; exit 0; fi\n'
            "exit 2\n")
        self.claude.chmod(0o755)
        self.tags = self.dir / "tags.json"
        self.tags.write_text(json.dumps({"latest": "2.1.322", "stable": "2.1.300"}))
        home = self.dir / "home"
        (home / ".claude").mkdir(parents=True)
        self.settings = home / ".claude" / "settings.json"
        self.env = dict(os.environ, HOME=str(home), KIOSK_DIR=str(self.dir), CLAUDE_BIN=str(self.claude),
                        CLAUDE_DIST_TAGS_FILE=str(self.tags), KIOSK_WARDEN_RUN_DIR=str(self.dir / "run"))

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, check=True):
        return subprocess.run(["bash", str(SCRIPT), *args], env=self.env, capture_output=True, text=True, check=check)

    def topics(self):
        out = {}
        for line in self.log.read_text().splitlines():
            topic, payload = line.split("\t", 1)
            out[topic] = payload
        return out

    def test_check_uses_the_channel_from_settings(self):
        state = json.loads(self.run_script("check").stdout)
        self.assertEqual((state["installed"], state["latest"], state["channel"]), ("2.1.280", "2.1.322", "latest"))
        self.settings.write_text(json.dumps({"autoUpdatesChannel": "stable"}))
        state = json.loads(self.run_script("check").stdout)
        self.assertEqual((state["latest"], state["channel"]), ("2.1.300", "stable"))

    def test_publish_makes_an_update_entity_with_install(self):
        self.run_script("publish")
        t = self.topics()
        config = json.loads(t["homeassistant/update/test_kiosk/claude_code/config"])
        self.assertEqual(config["command_topic"], "home/kiosk/test_kiosk/claude_code/install")
        state = json.loads(t["home/kiosk/test_kiosk/claude_code/state"])
        self.assertEqual((state["installed_version"], state["latest_version"], state["in_progress"]), ("2.1.280", "2.1.322", False))
        self.assertLessEqual(len(state["release_summary"]), 255)

    def test_install_updates_and_reports_the_new_version(self):
        self.run_script("install")
        state = json.loads(self.topics()["home/kiosk/test_kiosk/claude_code/state"])
        self.assertEqual(state["installed_version"], "2.1.322")
        self.assertEqual(json.loads((self.dir / "claude-code-update.last").read_text())["state"], "done")

    def test_a_failed_install_is_shown(self):
        (self.dir / "fail").write_text("")
        self.assertNotEqual(self.run_script("install", check=False).returncode, 0)
        state = json.loads(self.topics()["home/kiosk/test_kiosk/claude_code/state"])
        self.assertTrue(state["release_summary"].startswith("Sidste opdatering fejlede: network down"))

    def versions_setup(self, current="2.1.322"):
        """Layout like the native install: bin/claude -> versions/<version>."""
        vdir = self.dir / "versions"
        vdir.mkdir()
        for v in ("2.1.300", "2.1.310", "2.1.322"):
            shutil.copy(self.claude, vdir / v)
        link = self.dir / "bin" / "claude"
        link.parent.mkdir()
        link.symlink_to(vdir / current)
        self.env.update(CLAUDE_BIN=str(link), CLAUDE_VERSIONS_DIR=str(vdir))
        self.version.write_text(current)
        return vdir

    def left(self, vdir):
        return sorted(p.name for p in vdir.iterdir())

    def test_keep_latest_when_current_prunes_to_current_only(self):
        vdir = self.versions_setup()
        self.run_script("keep-latest")
        self.assertEqual(self.left(vdir), ["2.1.322"])

    def test_keep_latest_keeps_a_version_a_process_runs(self):
        vdir = self.versions_setup()
        busy = vdir / "2.1.310"
        shutil.copy(shutil.which("bash"), busy)
        proc = subprocess.Popen([str(busy), "-c", "sleep 60; :"])
        try:
            self.run_script("keep-latest")
        finally:
            proc.kill()
            proc.wait()
        self.assertEqual(self.left(vdir), ["2.1.310", "2.1.322"])

    def test_keep_latest_installs_a_newer_version_first(self):
        vdir = self.versions_setup(current="2.1.310")
        self.tags.write_text(json.dumps({"latest": "2.1.322"}))
        # the stub "update" only bumps the version file, so move the launcher like the real one does
        self.claude.write_text(self.claude.read_text().replace(
            "echo updated;", f"ln -sfn {vdir}/2.1.322 {self.dir}/bin/claude; echo updated;"))
        shutil.copy(self.claude, vdir / "2.1.310")
        self.run_script("keep-latest")
        self.assertEqual(self.left(vdir), ["2.1.322"])

    def rc_setup(self, hour):
        vdir = self.versions_setup()
        old = vdir / "2.1.310"
        shutil.copy(shutil.which("bash"), old)
        cg = self.dir / "cg" / "unit"
        cg.mkdir(parents=True)
        proc = subprocess.Popen([str(old), "-c", "sleep 60; :"])
        (cg / "cgroup.procs").write_text(f"{proc.pid}\n")
        calls = self.dir / "systemctl.log"
        stub = self.dir / "systemctl"
        stub.write_text(
            "#!/usr/bin/env bash\n"
            f'echo "$*" >> {calls}\n'
            'case "$2" in list-units) echo "claude-rc@x-jtnet.service loaded active running";; '
            'show) echo /unit;; esac\n')
        stub.chmod(0o755)
        self.env.update(CLAUDE_SYSTEMCTL=str(stub), CLAUDE_CGROUP_ROOT=str(self.dir / "cg"), CLAUDE_HOUR=hour)
        return proc, calls

    def test_old_rc_service_is_restarted_only_at_night(self):
        proc, calls = self.rc_setup("04")
        try:
            self.run_script("keep-latest")
        finally:
            proc.kill()
            proc.wait()
        self.assertIn("--user restart claude-rc@x-jtnet.service", calls.read_text())

    def test_old_rc_service_is_left_alone_in_the_daytime(self):
        proc, calls = self.rc_setup("14")
        try:
            self.run_script("keep-latest")
        finally:
            proc.kill()
            proc.wait()
        self.assertFalse(calls.exists())

    def test_without_claude_the_entity_is_removed(self):
        self.env["CLAUDE_BIN"] = str(self.dir / "missing")
        self.run_script("publish")
        self.assertEqual(self.topics()["homeassistant/update/test_kiosk/claude_code/config"], "")


if __name__ == "__main__":
    unittest.main()
