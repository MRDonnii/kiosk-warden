"""Shared folders and users: the built helper with fake Samba and account programs, and the web part's shape checks."""
import ast
import errno
import json
import os
import pathlib
import stat
import sys
import tempfile
import textwrap
import types
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_shares  # noqa: E402
import root_build  # noqa: E402

FAKE = textwrap.dedent('''\
    #!%s
    import json, os, pathlib, sys
    T = pathlib.Path(%r)
    name, args = os.path.basename(sys.argv[0]), sys.argv[1:]
    load = lambda f, d: json.loads((T / f).read_text()) if (T / f).exists() else d
    save = lambda f, v: (T / f).write_text(json.dumps(v))
    fail = load("fail.json", [])
    stdin = sys.stdin.read() if name == "smbpasswd" and "-s" in args else ""
    with open(T / "calls.jsonl", "a") as log:
        log.write(json.dumps([name, *args]) + "\\n")
    if name in fail or " ".join([name, *args[:1]]) in fail:
        sys.exit(1)
    users, passdb, groups = load("accounts.json", {}), load("passdb.json", {}), load("groups.json", [])
    if name == "groupadd":
        save("groups.json", groups + [args[-1]])
    elif name == "useradd":
        users[args[-1]] = args[args.index("--comment") + 1]
        save("accounts.json", users)
    elif name == "userdel":
        users.pop(args[-1], None)
        save("accounts.json", users)
    elif name == "smbpasswd":
        account = args[-1]
        if "-a" in args:
            first, second = stdin.split("\\n")[:2]
            if first != second or account not in users:
                sys.exit(1)
            passdb[account] = {"password": first, "enabled": True}
        elif account not in passdb:
            sys.exit(1)
        else:
            passdb[account]["enabled"] = "-e" in args
        save("passdb.json", passdb)
    elif name == "pdbedit" and "-L" in args:
        print("\\n".join(f"{u}:2000:x" for u in passdb))
    elif name == "pdbedit":
        passdb.pop(args[-1], None)
        save("passdb.json", passdb)
    elif name == "testparm":
        text = pathlib.Path(args[-1]).read_text(errors="replace")
        if "unknown" in fail:
            print('Unknown parameter encountered: "x"')
        sys.exit(1 if "BOGUS" in text else 0)
    elif name == "systemctl" and args[0] == "is-active":
        sys.exit(0 if (T / "active").exists() else 3)
    elif name == "systemctl" and args[0] == "enable" and args[-1] == "smbd.service":
        (T / "active").touch()
    elif name == "ip":
        print('[{"prefsrc": "192.168.1.9"}]')
''')
PROGRAMS = ("smbd", "testparm", "smbpasswd", "pdbedit", "smbcontrol", "useradd", "userdel", "groupadd", "systemctl",
            "systemd-run", "ip")
SMB_CONF = "[global]\n   workgroup = HJEM\n   map to guest = bad user\n\n[printers]\n   path = /var/tmp\n\n[Gammel]\n   path = /tmp\n"
PASSWORD = "hemmelig kode æ1"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        t.chmod(0o755)
        for name in ("bin", "state", "samba", "data", "drev", "drev/usb", "apps", "reserve", "reserve/kiosk", "system"):
            (t / name).mkdir()
            (t / name).chmod(0o755)
        (t / "state").chmod(0o700)
        fake = t / "bin" / "fake"
        fake.write_text(FAKE % (sys.executable, str(t)))
        fake.chmod(0o755)
        for name in PROGRAMS:
            (t / "bin" / name).symlink_to(fake)
        (t / "samba" / "smb.conf").write_text(SMB_CONF)
        self.m = m = root_build.load(only=["65_shares.py"])
        m.STATE, m.APPS, m.DATA, m.ROOT_UID = str(t / "state"), str(t / "apps"), str(t / "system"), os.getuid()
        m.RESERVE_ROOT, m.RESERVE_OPEN = str(t / "reserve"), str(t / "reserve" / "kiosk")
        m.ZIGBEE_ROOT, m.DRIVES = str(t / "zigbee"), str(t / "drev")
        m.SHARE_STATE, m.SHARE_SMB_CONF = str(t / "shares.json"), str(t / "samba" / "smb.conf")
        m.SHARE_OWN_CONF, m.SHARE_MAP = str(t / "samba" / "kiosk-warden.conf"), str(t / "samba" / "kiosk-warden.users")
        m.ENV = {"PATH": str(t / "bin"), "LC_ALL": "C.UTF-8", "HOME": str(t)}
        m.grp = types.SimpleNamespace(getgrnam=self.group)
        m.pwd = types.SimpleNamespace(getpwnam=self.account)
        self.full = set()
        m.free_gb = lambda path: 0.0 if any(path.startswith(p) for p in self.full) else 500.0
        self.conf = {"places": [{"id": "system", "name": "Systemdisken", "path": str(t / "system"), "min_free_gb": 5.0},
                                {"id": "data", "name": "Data", "path": str(t / "data"), "min_free_gb": 20.0},
                                {"id": "usb", "name": "USB", "path": str(t / "drev" / "usb"), "min_free_gb": 1.0}],
                     "bad_places": []}

    def read(self, name, default):
        path = self.t / name
        return json.loads(path.read_text()) if path.exists() else default

    def group(self, name):
        if name not in self.read("groups.json", []):
            raise KeyError(name)
        return types.SimpleNamespace(gr_gid=os.getgid())

    def account(self, name):
        users = self.read("accounts.json", {})
        if name not in users:
            raise KeyError(name)
        return types.SimpleNamespace(pw_gecos=users[name])

    def calls(self, name=None):
        path = self.t / "calls.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [r for r in rows if name is None or r[0] == name]

    def fail_with(self, *names):
        (self.t / "fail.json").write_text(json.dumps(list(names)))

    def call(self, what, **raw):
        self.m.read_stdin = lambda: raw
        return self.m.share_command(self.conf, ["share", what])

    def refused(self, what, text="", **raw):
        with self.assertRaises(self.m.Refused) as caught:
            self.call(what, **raw)
        self.assertIn(text, str(caught.exception))
        return str(caught.exception)

    def user(self, *names):
        for name in names:
            self.call("user-add", name=name, password=PASSWORD)

    def add(self, name="Film", **raw):
        return self.call("add", **{"name": name, "place": "data", "write": ["anna"], **raw})

    def own(self):
        return (self.t / "samba" / "kiosk-warden.conf").read_text()

    def section(self, name):
        return self.m.share_sections(self.own()).get(name, "")

    def state(self):
        return self.read("shares.json", {})

    def shown(self, name="Film"):
        return next(s for s in self.call("status")["shares"] if s["name"] == name)

    def samba_files(self):
        return sorted(p.name for p in (self.t / "samba").iterdir())


class UserTest(Case):
    def test_add_makes_a_locked_down_account_and_the_password_stays_off_the_command_line(self):
        reply = self.call("user-add", name="anna", password=PASSWORD)
        self.assertEqual(reply["user"], {"name": "anna", "login": "anna"})
        useradd = self.calls("useradd")[0]
        for word in ("--no-create-home", "/usr/sbin/nologin", "/nonexistent", "kw-share", "--"):
            self.assertIn(word, useradd)
        self.assertEqual(useradd[-1], "kw-anna")
        self.assertNotIn("--password", useradd)
        self.assertNotIn(PASSWORD, (self.t / "calls.jsonl").read_text())
        self.assertNotIn(PASSWORD, (self.t / "shares.json").read_text())
        self.assertEqual(self.read("passdb.json", {})["kw-anna"]["password"], PASSWORD)
        self.assertEqual(stat.S_IMODE((self.t / "shares.json").stat().st_mode), 0o600)
        self.assertEqual((self.t / "samba" / "kiosk-warden.users").read_text(), "!kw-anna = anna\n")

    def test_the_short_login_is_not_taken_from_an_account_of_the_machine(self):
        (self.t / "accounts.json").write_text(json.dumps({"donnii": "Donnii"}))
        self.assertEqual(self.call("user-add", name="donnii", password=PASSWORD)["user"]["login"], "kw-donnii")
        self.assertEqual((self.t / "samba" / "kiosk-warden.users").read_text(), "")

    def test_an_own_username_map_in_smb_conf_is_left_alone(self):
        (self.t / "samba" / "smb.conf").write_text("[global]\n username map = /etc/samba/mine\n")
        self.assertEqual(self.call("user-add", name="anna", password=PASSWORD)["user"]["login"], "kw-anna")
        self.assertNotIn("username map", self.own())

    def test_hostile_names_and_passwords(self):
        for name in ("", "A", "1a", "a b", "../x", "-x", "a" * 29, "root", "share", "files", "kw-a", None, 5, ["a"], "a\n", "æ"):
            self.refused("user-add", name=name, password=PASSWORD)
        for password in ("", "kort", "a" * 128, "linje\nskift123", "nul\0nul123", "halv\ud800tegn", None, 12345678, ["x"] * 9):
            self.refused("user-add", "Adgangskoden", name="anna", password=password)
        self.assertEqual(self.calls("useradd"), [])
        self.assertFalse((self.t / "shares.json").exists())

    def test_an_account_made_by_someone_else_is_never_taken_over_or_removed(self):
        (self.t / "accounts.json").write_text(json.dumps({"kw-anna": "Anna Jensen"}))
        self.refused("user-add", "allerede en konto", name="anna", password=PASSWORD)
        self.m.share_delete_account("kw-anna")
        self.assertEqual(self.calls("userdel") + self.calls("smbpasswd") + self.calls("pdbedit"), [])

    def test_an_account_left_by_a_power_cut_is_used_again(self):
        (self.t / "accounts.json").write_text(json.dumps({"kw-anna": self.m.SHARE_MARK}))
        self.user("anna")
        self.assertEqual(self.calls("useradd"), [])
        self.assertIn("anna", self.state()["users"])

    def test_every_failure_takes_the_account_away_again(self):
        for broken in ("smbpasswd -s", "testparm"):
            self.fail_with(broken)
            self.refused("user-add", name="anna", password=PASSWORD)
            self.assertEqual(self.read("accounts.json", {}), {}, broken)
            self.assertEqual(self.read("passdb.json", {}), {}, broken)
            self.assertEqual(self.state().get("users", {}), {}, broken)

    def test_a_full_disk_leaves_nothing_behind(self):
        with mock.patch.object(self.m.os, "fsync", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            with self.assertRaises(OSError):
                self.call("user-add", name="anna", password=PASSWORD)
        self.assertEqual(self.read("accounts.json", {}), {})
        self.assertEqual([p.name for p in self.t.iterdir() if p.name.endswith(".tmp")], [])
        self.assertEqual(self.samba_files(), ["smb.conf"])

    def test_disable_enable_and_password(self):
        self.user("anna")
        self.add()
        self.call("user-enable", name="anna", enabled=False)
        self.assertFalse(self.read("passdb.json", {})["kw-anna"]["enabled"])
        self.assertIn(["smbcontrol", "smbd", "close-share", "Film"], self.calls("smbcontrol"))
        self.call("user-password", name="anna", password="en helt ny kode")
        self.assertEqual(self.read("passdb.json", {})["kw-anna"]["password"], "en helt ny kode")
        self.assertEqual(self.calls("smbpasswd")[-1][1], "-d")  # a new password does not switch a user on
        self.call("user-enable", name="anna", enabled=True)
        self.assertTrue(self.state()["users"]["anna"]["enabled"])
        self.refused("user-enable", name="anna", enabled="yes")
        self.refused("user-password", "Brugeren findes ikke", name="bo", password=PASSWORD)

    def test_removing_the_last_user_of_a_share_closes_it_instead_of_opening_it_to_everyone(self):
        self.user("anna", "bo")
        self.add("Film")
        self.add("Fælles", write=["anna", "bo"])
        reply = self.call("user-remove", name="anna")
        self.assertEqual(reply["no_access"], ["Film"])
        self.assertEqual(self.section("Film"), "")
        self.assertIn("valid users = kw-bo\n", self.section("Fælles") + "\n")
        self.assertEqual(self.read("accounts.json", {}), {"kw-bo": self.m.SHARE_MARK})
        self.assertNotIn("kw-anna", self.read("passdb.json", {}))
        self.assertEqual(self.shown()["state"], "empty")
        self.assertIn(["smbcontrol", "smbd", "close-share", "Film"], self.calls("smbcontrol"))

    def test_a_user_who_cannot_be_locked_out_stays_on_the_list(self):
        self.user("anna")
        self.fail_with("pdbedit -x")
        self.refused("user-remove", "kunne ikke fjerne", name="anna")
        self.assertIn("anna", self.state()["users"])


class ShareTest(Case):
    def setUp(self):
        super().setUp()
        self.user("anna", "bo")

    def test_add_writes_a_private_smb3_setup_and_keeps_samba_own_file(self):
        reply = self.add(read=["bo"])
        folder = self.t / "data" / "delt" / "Film"
        self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o2770)
        self.assertEqual(reply["addresses"]["mac_ip"], "smb://192.168.1.9/Film")
        self.assertTrue(reply["addresses"]["windows"].startswith("\\\\") and reply["addresses"]["windows"].endswith("\\Film"))
        text = self.own()
        for line in ("server min protocol = SMB3_00", "map to guest = Never", "hosts deny = ALL", "load printers = no",
                     "disable spoolss = yes", "usershare max shares = 0", "unix password sync = no"):
            self.assertIn(f"   {line}\n", text)
        self.assertNotIn("0.0.0.0/0 ", self.m.SHARE_PRIVATE)
        self.assertIn("[printers]\n   available = no", text)
        self.assertNotIn("[homes]", text)
        section = self.section("Film") + "\n"
        for line in (f"path = {folder}", "read only = yes", "guest ok = no", "valid users = kw-anna kw-bo",
                     "write list = kw-anna", "force group = kw-share", "vfs objects = fruit streams_xattr recycle",
                     "recycle:repository = Papirkurv"):
            self.assertIn(f"   {line}\n", section)
        main = (self.t / "samba" / "smb.conf").read_text()
        self.assertTrue(main.startswith(SMB_CONF.rstrip("\n")))
        self.assertEqual(main.count("include = "), 1)
        self.assertEqual((self.t / "samba" / "smb.conf.before-kiosk-warden").read_text(), SMB_CONF)
        self.add("Andet")
        self.assertEqual((self.t / "samba" / "smb.conf").read_text(), main)
        self.assertEqual(stat.S_IMODE((self.t / "samba" / "kiosk-warden.conf").stat().st_mode), 0o644)
        self.assertNotIn(".kiosk-warden-test.conf", self.samba_files())
        self.assertNotIn("kiosk-warden.conf.new", self.samba_files())

    def test_the_server_is_only_opened_after_the_setup_is_in_place(self):
        (self.t / "calls.jsonl").unlink()
        (self.t / "active").unlink()
        (self.t / "samba" / "kiosk-warden.conf").unlink()
        self.call("setup")
        names = [" ".join(c[:2]) for c in self.calls()]
        self.assertLess(names.index("testparm -s"), names.index("systemctl unmask"))
        self.assertIn(["systemctl", "enable", "--now", "smbd.service"], self.calls("systemctl"))
        self.assertIn(["systemctl", "unmask", "wsdd-server.service", "wsdd.service"], self.calls("systemctl"))
        self.assertIn(["systemctl", "disable", "--now", "nmbd.service"], self.calls("systemctl"))
        self.assertTrue(self.call("status")["ready"])

    def test_hostile_share_names_and_folders(self):
        for name in ("", " Film", "Film ", "a]\n[b", "a/b", "a\\b", "%U", "x$", "[global]", "global", "Homes", "print$",
                     "Prin ters", "a" * 41, None, 7):
            self.refused("add", name=name, place="data", write=["anna"])
        for folder in ("/etc", "../..", "delt/../../etc", "delt/.hidden", "delt", "andet", "delt//x", "delt/x/", "delt/%H",
                       "delt/a\nb", "delt/a\\", "delt/#x[", "/", "delt/" + "a" * 65, "delt/a/b/c/d/e/f", "delt/ x", 5, ["delt"]):
            self.refused("add", name="Ny", place="data", write=["anna"], folder=folder)
        self.refused("add", "systemdisken", name="Ny", place="system", write=["anna"])
        self.refused("add", "Vælg et sted", name="Ny", place="nope", write=["anna"])
        self.refused("add", "Vælg et sted", name="Ny", place=["data"], write=["anna"])
        for users in (["cy"], "anna", [["anna"]], [None], ["anna"] * 65):
            self.refused("add", "Listen over brugere", name="Ny", place="data", write=users)
        self.assertEqual(self.state()["shares"], {})
        self.assertEqual(list((self.t / "data").iterdir()), [])

    def test_a_link_on_the_way_is_never_followed(self):
        (self.t / "data" / "delt").symlink_to(self.t / "system")
        self.refused("add", "genvej", name="Film", place="data", write=["anna"])
        self.assertEqual(list((self.t / "system").iterdir()), [])

    def test_the_reserve_is_never_shared(self):
        (self.t / "reserve" / "data").mkdir()
        self.conf["places"].append({"id": "bad", "name": "Bad", "path": str(self.t / "reserve"), "min_free_gb": 0})
        self.refused("add", "reservens data", name="Film", place="bad", write=["anna"], folder="delt/x")

    def test_names_are_unique_like_samba_sees_them_and_folders_never_overlap(self):
        self.add("Min Film", folder="delt/film")
        self.refused("add", "allerede en delt mappe", name="minfilm", place="data", write=["anna"])
        self.refused("add", "allerede en delt mappe", name="gammel", place="data", write=["anna"])
        for folder in ("delt/film", "delt/film/under"):
            self.refused("add", "overlapper", name="Anden", place="data", write=["anna"], folder=folder)
        self.add("Filer", folder="filer")
        self.refused("add", "overlapper", name="Under", place="data", write=["anna"], folder="filer/x")

    def test_nobody_is_not_everybody(self):
        self.refused("add", "Vælg mindst én bruger", name="Film", place="data")
        self.add()
        self.refused("edit", "Vælg mindst én bruger", name="Film", write=[])

    def test_guest_access_needs_a_yes(self):
        self.refused("add", "Bekræft", name="Film", place="data", guest="read")
        self.refused("add", "Gæsteadgang", name="Film", place="data", guest="all", accept=True)
        self.add(write=["anna"], guest="read", accept=True)
        section = self.section("Film") + "\n"
        self.assertIn("guest ok = yes\n", section)
        self.assertNotIn("valid users", section)
        self.assertIn("read only = yes\n", section)
        self.assertIn("map to guest = Bad User", self.own())
        self.call("edit", name="Film", guest="write", read=["bo"], accept=True)
        self.assertIn("read only = no\n", self.section("Film") + "\n")
        self.assertIn("read list = kw-bo\n", self.section("Film") + "\n")
        self.call("edit", name="Film", guest="")
        self.assertIn("map to guest = Never", self.own())
        self.assertIn("valid users = kw-anna", self.section("Film"))

    def test_edit_keeps_what_it_is_not_told_and_cannot_move_the_folder(self):
        self.add(read=["bo"], recycle=False)
        self.call("edit", name="film", write=["bo"])
        row = self.state()["shares"]["film"]
        self.assertEqual((row["read"], row["write"], row["recycle"]), ([], ["bo"], False))
        self.refused("edit", "kan ikke ændres", name="Film", folder="delt/andet")
        self.refused("edit", "kan ikke ændres", name="Film", place="usb")
        self.refused("edit", "findes ikke", name="Nope")

    def test_time_machine(self):
        self.m.shutil.disk_usage = lambda path: types.SimpleNamespace(total=1000e9, free=500e9, used=500e9)
        self.addCleanup(setattr, self.m.shutil, "disk_usage", self.real_usage)
        self.m.share_xattr = lambda path: True
        base = dict(name="TM", place="data", write=["anna"], time_machine=True)
        for bad in ({"write": [], "read": ["anna"]}, {"guest": "read", "accept": True}, {}, {"tm_gb": 9}, {"tm_gb": "100"},
                    {"tm_gb": True}, {"tm_gb": 981}):
            self.refused("add", **{**base, **bad})
        self.call("add", **base, tm_gb=900)
        section = self.section("TM") + "\n"
        for line in ("fruit:time machine = yes", "fruit:time machine max size = 900G", "durable handles = yes",
                     "vfs objects = fruit streams_xattr"):
            self.assertIn(f"   {line}\n", section)
        self.assertNotIn("recycle", section)
        self.call("edit", name="TM", tm_gb=500)
        self.assertIn("max size = 500G", self.section("TM"))
        self.refused("edit", "større", name="TM", tm_gb=5000)

    real_usage = staticmethod(__import__("shutil").disk_usage)

    def test_the_check_for_extended_attributes_only_reads(self):
        for code, stores in ((errno.ENODATA, True), (errno.ENOTSUP, False)):
            with mock.patch.object(self.m.os, "getxattr", side_effect=OSError(code, "x")), \
                    mock.patch.object(self.m.os, "setxattr", side_effect=AssertionError("wrote")):
                self.assertIs(self.m.share_xattr("/x"), stores)

    def test_a_failing_drive_is_left_out(self):
        self.add()
        self.m.free_gb = mock.Mock(side_effect=OSError(errno.EIO, "I/O error"))
        self.call("watch")
        self.assertEqual((self.section("Film"), self.shown()["state"]), ("", "missing"))

    def test_a_disk_without_extended_attributes(self):
        self.m.share_xattr = lambda path: False
        self.refused("add", "ext4", name="TM", place="usb", write=["anna"], time_machine=True, tm_gb=20)
        self.assertEqual(list((self.t / "drev" / "usb").iterdir()), [])  # the folders made for it are gone again
        self.add(place="usb")
        section = self.section("Film") + "\n"
        self.assertIn("vfs objects = recycle\n", section)
        self.assertIn("ea support = no\n", section)

    def test_a_rejected_setup_changes_nothing(self):
        self.add("Andet")
        before, state, main = self.own(), self.state(), (self.t / "samba" / "smb.conf").read_text()
        for broken in ("testparm", "unknown"):
            self.fail_with(broken)
            self.refused("add", "Samba afviste", name="Film", place="data", write=["anna"])
            self.assertEqual((self.own(), self.state()), (before, state))
            self.assertEqual((self.t / "samba" / "smb.conf").read_text(), main)
            self.assertFalse((self.t / "data" / "delt" / "Film").exists())
            self.assertNotIn("kiosk-warden.conf.new", self.samba_files())

    def test_a_folder_that_was_there_is_kept_when_the_add_fails(self):
        (self.t / "data" / "delt" / "Film").mkdir(parents=True)
        self.fail_with("testparm")
        self.refused("add", name="Film", place="data", write=["anna"])
        self.assertTrue((self.t / "data" / "delt" / "Film").is_dir())

    def test_a_full_disk_while_writing_the_setup(self):
        real = self.m.share_write

        def full(path, data, mode):
            if path.endswith(".new"):
                raise OSError(errno.ENOSPC, "No space left on device")
            real(path, data, mode)

        before = self.own()
        self.m.share_write = full
        with self.assertRaises(OSError):
            self.add()
        self.assertEqual(self.own(), before)
        self.assertEqual(self.state()["shares"], {})

    def test_power_cut_before_the_include_line_is_repaired(self):
        self.add()
        (self.t / "samba" / "smb.conf").write_text(SMB_CONF)
        (self.t / "samba" / "kiosk-warden.conf.new").write_text("half a fi")
        self.call("watch")
        self.assertIn("include = " + self.m.SHARE_OWN_CONF, (self.t / "samba" / "smb.conf").read_text())
        self.assertNotIn("kiosk-warden.conf.new", self.samba_files())

    def test_a_damaged_list_is_never_read_as_nothing_shared(self):
        self.add()
        before = self.own()
        good = self.state()
        bad_row = json.loads(json.dumps(good))
        bad_row["shares"]["film"]["folder"] = "../../etc"
        injected = json.loads(json.dumps(good))
        injected["shares"]["film"]["read"] = ["x\n guest ok = yes"]
        for content in ("{", "[]", "{}", json.dumps(bad_row), json.dumps(injected)):
            (self.t / "shares.json").write_text(content)
            for what, name in (("add", "Ny"), ("remove", "Film"), ("user-add", "cy"), ("watch", "")):
                self.refused(what, "kan ikke læses", name=name, password=PASSWORD)
            self.assertIn("kan ikke læses", self.call("status")["broken"])
            self.assertEqual(self.own(), before)
            self.assertEqual((self.t / "shares.json").read_text(), content)

    def test_a_nearly_full_disk_makes_the_share_read_only_until_there_is_room(self):
        self.add()
        self.assertEqual(self.call("watch"), {"changed": False})
        reloads = len(self.calls("smbcontrol"))
        self.full.add(str(self.t / "data"))
        self.assertEqual(self.call("watch"), {"changed": True})
        section = self.section("Film") + "\n"
        self.assertIn("read only = yes\n", section)
        self.assertNotIn("write list", section)
        self.assertEqual(self.calls("smbcontrol")[reloads:], [["smbcontrol", "smbd", "close-share", "Film"]])
        self.assertEqual(self.shown()["state"], "full")
        self.full.clear()
        self.m.free_gb = lambda path: 20.5  # just above the limit of 20 is not yet enough to open again
        self.assertEqual(self.call("watch"), {"changed": False})
        self.m.free_gb = lambda path: 21.5
        self.assertEqual(self.call("watch"), {"changed": True})
        self.assertIn("write list = kw-anna", self.section("Film"))

    def test_a_missing_drive_or_a_swapped_folder_is_not_shared(self):
        self.add(place="usb")
        usb = self.conf["places"].pop()
        self.conf["bad_places"] = [{**usb, "error": "Drevet er ikke sat i"}]
        self.call("watch")
        self.assertEqual(self.section("Film"), "")
        self.assertEqual(self.shown()["state"], "nodrive")
        self.assertEqual(self.m.share_uses(self.conf, usb["path"]), ["Film"])
        self.assertEqual(self.m.share_folders(self.conf), [])
        self.refused("empty", "Sæt drevet i", name="Film")
        self.conf["places"].append(usb)
        self.conf["bad_places"] = []
        self.call("watch")
        self.assertTrue(self.section("Film"))
        folder = self.t / "drev" / "usb" / "delt" / "Film"
        folder.rmdir()
        self.call("watch")
        self.assertEqual((self.section("Film"), self.shown()["state"]), ("", "missing"))
        folder.symlink_to("/etc")
        self.call("watch")
        self.assertEqual((self.section("Film"), self.shown()["state"]), ("", "link"))

    def test_a_whole_drive_hides_wardens_folders_and_is_refused_when_they_are_there(self):
        (self.t / "drev" / "usb" / "vm").mkdir()
        self.refused("add", "hele drevet", name="Alt", place="usb", folder="/", write=["anna"])
        self.refused("add", "Warden", name="Alt", place="usb", folder="vm", write=["anna"])
        (self.t / "drev" / "usb" / "vm").rmdir()
        self.add("Alt", place="usb", folder="/")
        self.assertNotIn("veto files", self.section("Alt"))
        (self.t / "apps" / "jellyfin.json").write_text(json.dumps({"id": "jellyfin"}))
        (self.t / "drev" / "usb" / "jellyfin").mkdir()
        self.call("watch")
        self.assertIn("veto files = /jellyfin/", self.section("Alt"))

    def test_an_existing_folder_on_a_drive(self):
        folder = self.t / "drev" / "usb" / "Film (gamle)"
        folder.mkdir()
        (folder / "a.mkv").write_text("x")
        (folder / "a.mkv").chmod(0o600)
        reply = self.add(place="usb", folder="Film (gamle)")
        self.assertTrue(reply["needs_rights"])
        self.assertEqual(stat.S_IMODE((folder / "a.mkv").stat().st_mode), 0o600)  # nothing changes without being asked

    def test_a_drive_that_decides_the_permissions_itself(self):
        folder = self.t / "drev" / "usb" / "Film"
        folder.mkdir()
        real = os.fchmod

        def fchmod(fd, mode):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise PermissionError(errno.EPERM, "no")
            real(fd, mode)

        refuse = mock.patch.object(self.m.os, "fchmod", fchmod)
        for mode, readable in ((0o700, False), (0o755, True)):
            folder.chmod(mode)
            (self.t / "groups.json").write_text('["kw-share"]')
            other_group = lambda name: types.SimpleNamespace(gr_gid=os.getgid() + 12345)  # like ntfs mounted gid=0
            with refuse, mock.patch.object(self.m.grp, "getgrnam", other_group):
                if readable:
                    self.assertIn("kun delingsbrugerne læse", self.add(place="usb", folder="Film")["warning"])
                    self.assertFalse(self.shown()["writable"])
                else:
                    self.refused("add", "lukker delingsbrugerne ude", name="Film", place="usb", folder="Film", write=["anna"])

    def test_parents_must_let_the_users_through(self):
        (self.t / "data").chmod(0o700)
        self.add()
        self.assertEqual(stat.S_IMODE((self.t / "data").stat().st_mode), 0o701)
        (self.t / "data" / "filer").mkdir(mode=0o700)
        (self.t / "data" / "filer").chmod(0o700)
        self.refused("add", "lukket", name="Under", place="data", write=["anna"], folder="filer/x")
        self.assertFalse((self.t / "data" / "filer" / "x").exists())

    def test_remove_keeps_the_files(self):
        self.add()
        (self.t / "data" / "delt" / "Film" / "a").write_text("x")
        self.call("remove", name="Film")
        self.assertEqual(self.section("Film"), "")
        self.assertEqual((self.t / "data" / "delt" / "Film" / "a").read_text(), "x")

    def test_overview_and_get(self):
        self.add(read=["bo"])
        trash = self.t / "data" / "delt" / "Film" / "Papirkurv" / "sub"
        trash.mkdir(parents=True)
        (trash / "a").write_bytes(b"12345")
        reply = self.call("status")
        self.assertTrue(reply["installed"] and reply["running"])
        self.assertEqual(reply["users"][0], {"name": "anna", "account": "kw-anna", "login": "anna", "enabled": True,
                                             "password_set": True, "shares": ["Film"]})
        self.assertFalse(next(p for p in reply["places"] if p["id"] == "system")["usable"])
        self.assertEqual(self.call("get", name="film")["share"]["trash_bytes"], 5)
        self.assertEqual(self.m.share_folders(self.conf)[0]["path"], str(self.t / "data" / "delt" / "Film"))
        self.assertNotIn(PASSWORD, json.dumps(reply, ensure_ascii=False))

    def test_not_installed(self):
        (self.t / "bin" / "smbd").unlink()
        for what in ("add", "edit", "remove", "user-add", "user-remove", "user-password", "user-enable", "setup"):
            self.refused(what, "ikke installeret", name="Film", password=PASSWORD)
        self.assertEqual(self.call("watch"), {"changed": False})
        self.assertFalse(self.call("status")["installed"])
        self.m.share_at_boot(self.conf)
        self.assertEqual(self.calls("systemd-run"), [])

    def test_busy_and_nonsense(self):
        with self.m.Lock("share-conf", 0), mock.patch.object(self.m, "share_lock",
                                                            lambda wait=30, real=self.m.share_lock: real(0)):
            self.refused("add", "i gang med noget andet", name="Film", place="data", write=["anna"])
        for args in (["share"], ["share", "nope"], ["share", "add", "x"]):
            with self.assertRaises(self.m.Refused):
                self.m.share_command(self.conf, args)
        self.m.read_stdin = lambda: ["add"]
        with self.assertRaises(self.m.Refused):
            self.m.share_command(self.conf, ["share", "add"])

    def test_boot_applies_and_starts_the_watch(self):
        self.add()
        (self.t / "calls.jsonl").unlink()
        self.assertIn(self.m.share_at_boot, self.m.AT_BOOT)
        self.m.share_at_boot(self.conf)
        self.assertIn("--unit=kiosk-warden-share-watch", self.calls("systemd-run")[0])
        self.assertEqual(self.calls("systemd-run")[0][-2:], ["share", "watch"])


class AfterInstallTest(Case):
    def test_sharing_is_set_up_when_it_is_installed_and_only_then(self):
        (self.t / "active").unlink(missing_ok=True)
        for name in ("compose", "vms"):
            self.m.run_hooks(self.m.AFTER_FEATURE, self.conf, name)
        self.assertEqual(self.calls("systemctl"), [])
        self.m.run_hooks(self.m.AFTER_FEATURE, self.conf, "shares")
        self.assertIn(["systemctl", "enable", "--now", "smbd.service"], self.calls("systemctl"))
        self.assertTrue(self.call("status")["ready"])

    def test_a_whole_drive_mounted_for_the_group_can_be_written(self):
        (self.t / "drev" / "usb").chmod(0o775)  # what gid=kw-share and dmask=002 give
        self.user("anna")
        self.add(place="usb", folder="/")
        shown = self.shown_first()
        self.assertEqual((shown["state"], shown["writable"], shown["needs_rights"]), ("ok", True, False))

    def shown_first(self):
        return self.call("status")["shares"][0]


class JobTest(Case):
    def setUp(self):
        super().setUp()
        self.user("anna")
        self.add()
        self.folder = self.t / "data" / "delt" / "Film"
        self.outside = self.t / "outside"
        self.outside.mkdir(mode=0o700)
        (self.outside / "secret").write_text("x")
        (self.outside / "secret").chmod(0o600)

    def run_job(self, what, **raw):
        jid = self.call(what, **raw)["job"]
        return self.m.run_job(self.conf, jid)

    def mode(self, path):
        return stat.S_IMODE(path.lstat().st_mode)

    def test_rights_are_fixed_without_leaving_the_folder(self):
        (self.folder / "sub").mkdir(mode=0o700)
        (self.folder / "sub" / "a").write_text("x")
        (self.folder / "sub" / "a").chmod(0o600)
        (self.folder / "out").symlink_to(self.outside)
        (self.folder / "file-link").symlink_to(self.outside / "secret")
        os.link(self.outside / "secret", self.folder / "hard")
        (self.folder / "suid").write_text("x")
        (self.folder / "suid").chmod(0o4700)
        os.mkfifo(self.folder / "pipe", 0o600)
        self.assertEqual(self.run_job("rights", name="Film")["state"], "ok")
        self.assertEqual(self.mode(self.folder / "sub") & 0o2070, 0o2070)
        self.assertEqual(self.mode(self.folder / "sub" / "a"), 0o660)
        self.assertEqual(self.mode(self.outside / "secret"), 0o600)
        self.assertEqual(self.mode(self.outside), 0o700)
        self.assertEqual(self.mode(self.folder / "suid"), 0o4700)
        self.assertEqual(self.mode(self.folder / "pipe"), 0o600)

    def test_a_drive_that_refuses_says_so(self):
        (self.folder / "a").write_text("x")
        (self.folder / "a").chmod(0o600)
        jid = self.call("rights", name="Film")["job"]
        with mock.patch.object(self.m.os, "fchmod", side_effect=PermissionError(errno.EPERM, "no")):
            reply = self.m.run_job(self.conf, jid)
        self.assertEqual(reply["state"], "failed")
        self.assertIn("Drevet tillader ikke", reply["error"])

    def test_emptying_the_trash(self):
        trash = self.folder / "Papirkurv"
        (trash / "sub").mkdir(parents=True)
        (trash / "sub" / "a").write_text("x")
        (trash / "out").symlink_to(self.outside)
        (self.folder / "keep").write_text("x")
        self.assertEqual(self.run_job("empty", name="Film")["state"], "ok")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["keep"])
        self.assertTrue((self.outside / "secret").exists())
        trash.symlink_to(self.outside)
        self.assertEqual(self.run_job("empty", name="Film")["state"], "ok")
        self.assertTrue((self.outside / "secret").exists() and not trash.exists())
        self.assertEqual(self.run_job("empty", name="Film")["state"], "ok")  # no trash at all

    def test_a_job_checks_the_folder_again_and_one_job_at_a_time(self):
        jid = self.call("empty", name="Film")["job"]
        self.refused("rights", self.m.BUSY, name="Film")
        self.folder.rmdir()
        self.folder.symlink_to(self.outside)
        self.assertEqual(self.m.run_job(self.conf, jid)["state"], "failed")
        self.assertTrue((self.outside / "secret").exists())


class WebTest(unittest.TestCase):
    def setUp(self):
        self.seen = []
        patcher = mock.patch.object(api_shares.machine, "helper",
                                    lambda args, data=None, timeout=60: self.seen.append((args, data)) or {"ok": True})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_addresses_are_collected(self):
        self.assertNotIn("api_shares", api_areas.BROKEN)
        self.assertEqual(api_areas.get("/api/shares", {})[1], 200)
        self.assertEqual(api_areas.get("/api/shares/get", {"name": ["Film"]})[1], 200)
        self.assertEqual(api_areas.get("/api/shares/get", {})[1], 400)
        self.assertEqual(self.seen, [(["share", "status"], None), (["share", "get"], {"name": "Film"})])

    def test_actions_pass_secrets_and_names_on_standard_input_only(self):
        api_areas.action("share-user", "add", {"name": "anna", "password": "hemmelig kode"})
        api_areas.action("share", "add", {"name": "Film", "spec": {"place": "data", "name": "andet"}})
        api_areas.action("share-user", "disable", {"name": "anna"})
        self.assertEqual(self.seen, [(["share", "user-add"], {"name": "anna", "password": "hemmelig kode"}),
                                     (["share", "add"], {"place": "data", "name": "Film"}),
                                     (["share", "user-enable"], {"name": "anna", "enabled": False})])

    def test_shape(self):
        for do, verb, req in (("share", "add", {"name": "x"}), ("share", "add", {"name": "x", "spec": []}),
                              ("share", "remove", {}), ("share", "remove", {"name": "a" * 41}),
                              ("share", "remove", {"name": ["x"]}), ("share", "rights", {"name": "a\nb"}),
                              ("share-user", "add", {"name": "a"}), ("share-user", "add", {"name": "a", "password": "x" * 128}),
                              ("share-user", "password", {"name": "a", "password": 1})):
            self.assertEqual(api_areas.action(do, verb, req)[1], 400, (do, verb, req))
        self.assertEqual(self.seen, [])

    def test_every_text_of_the_helper_has_english(self):
        tree = ast.parse((ROOT / "rootsrc" / "65_shares.py").read_text(encoding="utf-8"))
        texts = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("Refused", "share_reply"):
                texts += [part.value for arg in node.args for part in ast.walk(arg)
                          if isinstance(part, ast.Constant) and isinstance(part.value, str)]
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "step":
                texts.append(node.args[0].value)
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "").startswith("SHARE_"):
                texts += [part.value for part in ast.walk(node.value) if isinstance(part, ast.Constant)
                          and isinstance(part.value, str) and " " in part.value and "å" in part.value + "å"
                          and part.value[0].isupper() and part.value.endswith((".", "?"))]
        self.assertGreater(len(texts), 50)
        texts = {t.rstrip(": ") if t.endswith(": ") else t.strip() for t in texts if " " in t.strip()}
        missing = sorted(texts - set(api_areas.EN) - {"Ukendt handling", "Beskrivelsen er ikke gyldig"})
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
