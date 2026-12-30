import fcntl
import json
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

    def __init__(self, new_webui_starts=True, release=None, answers=("yes", "yes"), reserve=None):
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
            (repo / name).write_text("# new\n" if name.endswith(".py") else "new\n")
        for name, text in (release or {}).items():
            (repo / name).write_text(text)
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
        # The web page answers (yes) or not (no), before and after its restart.
        before, after = answers
        self.stub("curl", f'echo "curl $*" >> "{self.calls}"; if [ -f "{self.home}/restarted" ]; then a={after}; else a={before}; fi; [ $a = yes ]')
        self.helper = self.home / "machine-helper"
        if reserve is not None:
            self.helper.write_text("")
        (self.home / "reserve.json").write_text(json.dumps(reserve))
        self.stub("sudo", f'echo "sudo $*" >> "{self.calls}"\ncase "$*" in *"reserve status") cat "{self.home}/reserve.json" ;; esac\nexit 0')
        self.stub("sleep", "exit 0")

    def stub(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/sh\n" + body + "\n")
        p.chmod(0o755)

    def run(self, *args):
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:{os.environ['PATH']}", KIOSK_WARDEN_REPO=self.repo.as_uri(),
                   KIOSK_WARDEN_FORCE_TAG="v9.9.9", KIOSK_UPDATE_VERIFY_TIMEOUT="1", MACHINE_HELPER=str(self.helper))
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

    def assert_still_old(self, u):
        self.assertEqual((u.kiosk / "version").read_text(), "1.0.0\n")
        self.assertEqual((u.kiosk / "webui" / "server.py").read_text(), "old\n")
        self.assertEqual(json.loads((u.kiosk / "update_status.json").read_text())["result"], "failed")

    def test_a_release_that_cannot_be_loaded_is_never_copied(self):
        for release in ({"webui/server.py": "def broken(:\n"}, {"webui/server.py": "import not_there\n"},
                        {"scripts/profile-manager.py": "def broken(:\n"}):
            u = self.make(release=release)
            r = u.run()
            self.assertNotEqual(r.returncode, 0, release)
            self.assertIn("Python check", r.stdout)
            self.assert_still_old(u)
            self.assertFalse(u.calls.exists() and "restart" in u.calls.read_text())

    def test_the_real_web_page_passes_the_load_check(self):
        release = {f"webui/{p.name}": p.read_text() for p in (ROOT / "webui").glob("*.py")}
        u = SelfUpdate()
        self.addCleanup(u.close)
        for name, text in release.items():
            (u.repo / name).write_text(text)
        git = ["git", "-C", str(u.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "real"], check=True)
        subprocess.run(git + ["tag", "-f", "v9.9.9"], check=True, capture_output=True)
        r = u.run()
        self.assertIn("UPDATED 9.9.9", r.stdout, r.stderr)

    def test_a_web_page_that_stops_answering_is_rolled_back(self):
        u = self.make(answers=("yes", "no"))
        r = u.run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ERROR Den nye udgave svarede ikke. Den tidligere version er sat tilbage.", r.stdout, r.stderr)
        self.assert_still_old(u)
        calls = u.calls.read_text()
        self.assertEqual(calls.count("systemd-run "), 2)  # restarted again with the old files
        self.assertIn("reset-failed kiosk-webui.service", calls)
        self.assertIn("http://127.0.0.1:8080/offline", calls)

    def test_no_rollback_when_the_page_did_not_answer_before_either(self):
        u = self.make(answers=("no", "no"))
        r = u.run()
        self.assertIn("UPDATED 9.9.9", r.stdout, r.stderr)
        self.assertEqual((u.kiosk / "version").read_text(), "9.9.9\n")

    def test_no_update_while_the_reserve_may_be_needed(self):
        calm = {"ok": True, "main": {"state": "up"}, "items": [{"running": False}], "run": None}
        for change in ({"main": {"state": "down"}}, {"items": [{"running": False}, {"running": True}]}, {"run": {"state": "running"}}):
            u = self.make(reserve={**calm, **change})
            r = u.run()
            self.assertNotEqual(r.returncode, 0, change)
            self.assertIn("ERROR Ikke opdateret", r.stdout)
            self.assert_still_old(u)
        for reserve in (calm, {"ok": False, "error": "Ukendt handling"}, {**calm, "main": {"state": "unknown"}}):
            r = self.make(reserve=reserve).run()
            self.assertIn("UPDATED 9.9.9", r.stdout, str(reserve) + r.stderr)

    def test_install_updates_the_server_helper_automatically(self):
        calm = {"ok": True, "main": {"state": "up"}, "items": [{"running": False}], "run": None}
        u = self.make(reserve=calm)
        r = u.run()
        self.assertIn("UPDATED 9.9.9", r.stdout, r.stderr)
        calls = u.calls.read_text()
        self.assertIn(f"sudo -n {u.helper} update 9.9.9", calls)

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
