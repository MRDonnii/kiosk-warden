import fcntl
import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SELF_UPDATE = ROOT / "scripts" / "self-update.sh"
RELEASE_FILES = ["scripts/self-update.sh", "scripts/mqtt-control.sh", "scripts/mqtt-stats.sh", "scripts/chrome-lifecycle.py",
                 "scripts/capability-probe.py", "scripts/input-guardian.sh", "scripts/profile-manager.py", "webui/server.py",
                 "systemd/kiosk-webui.service", "systemd/kiosk-capabilities.timer", "systemd/kiosk-x11-session.target", "icon.svg", "CHANGELOG.md"]


class SelfUpdate:
    """An installed 1.0.0 in a temp HOME and a local release repo tagged v9.9.9; systemd tools are stubs."""

    def __init__(self, new_webui_starts=True):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = pathlib.Path(self.tmp.name)
        self.kiosk = self.home / "kiosk"
        self.bin = self.home / "bin"
        (self.kiosk / "webui").mkdir(parents=True)
        self.bin.mkdir()
        self.calls = self.home / "calls.log"
        (self.kiosk / "version").write_text("1.0.0\n")
        (self.kiosk / "kiosk.conf").write_text("")
        (self.kiosk / "mqtt-stats.sh").write_text("old\n")
        (self.kiosk / "webui" / "server.py").write_text("old\n")
        repo = self.home / "release"
        for name in RELEASE_FILES:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text("new\n")
        (repo / "VERSION").write_text("9.9.9\n")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "r"], check=True)
        subprocess.run(git + ["tag", "v9.9.9"], check=True)
        self.repo = repo
        # The web page's InvocationID changes once the delayed restart (systemd-run) has run, unless it fails to start.
        restarted = f'[ -f "{self.home}/restarted" ] && echo new-id || echo old-id' if new_webui_starts else "echo old-id"
        self.stub("systemctl", f'echo "systemctl $*" >> "{self.calls}"\ncase "$*" in *InvocationID*) {restarted} ;; esac\nexit 0')
        self.stub("systemd-run", f'echo "systemd-run $*" >> "{self.calls}"; touch "{self.home}/restarted"')
        for name in ("sudo", "sleep"):
            self.stub(name, "exit 0")

    def stub(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)

    def run(self, *args):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", KIOSK_WARDEN_REPO=self.repo.as_uri(),
                   KIOSK_WARDEN_FORCE_TAG="v9.9.9", KIOSK_UPDATE_VERIFY_TIMEOUT="1")
        return subprocess.run(["bash", str(SELF_UPDATE), *(args or ("install",))], env=env, capture_output=True, text=True, timeout=60)

    def close(self):
        self.tmp.cleanup()


class SelfUpdateTests(unittest.TestCase):
    def make(self, **kw):
        u = SelfUpdate(**kw)
        self.addCleanup(u.close)
        return u

    def test_failed_install_restores_the_old_version(self):
        u = self.make()
        (u.kiosk / "webui" / "server.py.new").mkdir()  # replacing the web page fails half way
        r = u.run()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((u.kiosk / "version").read_text(), "1.0.0\n")
        self.assertEqual((u.kiosk / "mqtt-stats.sh").read_text(), "old\n")
        self.assertIn('"installed_version":"1.0.0"', u.run("check").stdout)

    def test_install_turns_on_the_keep_latest_timers(self):
        u = self.make()
        r = u.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        enable = [l for l in u.calls.read_text().splitlines() if "enable --now" in l]
        self.assertTrue(any("codex-keep-latest.timer" in l and "claude-code-keep-latest.timer" in l for l in enable), enable)

    def test_verification_waits_for_the_new_web_page(self):
        r = self.make().run()
        self.assertIn("UPDATED 9.9.9", r.stdout, r.stderr)
        r = self.make(new_webui_starts=False).run()
        self.assertIn("check=webui-restart", r.stderr)

    def test_a_second_update_at_the_same_time_is_refused(self):
        u = self.make()
        with open(u.kiosk / ".self-update.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            r = u.run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already running", r.stdout)
        self.assertEqual((u.kiosk / "version").read_text(), "1.0.0\n")


if __name__ == "__main__":
    unittest.main()
