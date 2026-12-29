"""The files area: the helper's work on real folders in a temporary place, and the whole way through the web server."""
import errno
import fcntl
import http.client
import importlib.util
import io
import json
import os
import pathlib
import signal
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import zipfile
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_files  # noqa: E402
import root_build  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 40


def settings(t):
    """What must point into the temporary folder t."""
    return {"STATE": str(t / "state"), "DATA": str(t / "data"), "APPS": str(t / "etc" / "apps"), "ROOT_UID": os.getuid(),
            "CONFIG": str(t / "etc" / "machine.json"), "STANDBY": str(t / "etc" / "standby.json"),
            "RESERVE_ROOT": str(t / "reserve"), "RESERVE_OPEN": str(t / "reserve" / "kiosk"),
            "ZIGBEE_ROOT": str(t / "zigbee"), "DRIVES": str(t / "drev")}


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = pathlib.Path(os.path.realpath(tmp.name))
        for name in ("state", "data", "etc", "place", "outside"):
            (self.t / name).mkdir(mode=0o755 if name == "place" else 0o700)
        umask = os.umask(0o022)
        self.addCleanup(os.umask, umask)
        self.m = m = root_build.load(only=["66_files.py"])
        for name, value in settings(self.t).items():
            setattr(m, name, value)
        self.ran = []
        m.run = lambda args, timeout=20, merge=True, log=None: self.ran.append(args) or (0, "")
        m.containers = lambda: None
        m.file_identity = lambda: (os.getuid(), os.getgid())
        self.shares = []
        m.share_folders = lambda conf: list(self.shares)
        m.share_uses = lambda conf, path: [s["name"] for s in self.shares if m.path_inside(s["path"], path)]
        config = pathlib.Path(m.CONFIG)
        config.write_text(json.dumps({"min_free_gb": 0, "places": [
            {"id": "data", "name": "Data", "path": str(self.t / "place"), "min_free_gb": 0}]}))
        config.chmod(0o644)
        self.conf = m.load_conf()
        self.root = "place:data"
        self.filer = self.t / "place" / "filer"
        self.do("list")  # makes filer/

    def do(self, verb, root=None, **spec):
        self.m.read_stdin = lambda: {"root": root or self.root, **spec}
        return self.m.answer(["files", verb])

    def refused(self, verb, **spec):
        with self.assertRaises(self.m.Refused) as caught:
            self.do(verb, **spec)
        return str(caught.exception)

    def put(self, path, data=b"x"):
        full = self.filer / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(data)
        return full

    def tree(self, base=None):
        base = base or self.filer
        return sorted(str(p.relative_to(base)) + ("/" if p.is_dir() and not p.is_symlink() else "")
                      for p in base.rglob("*") if p.relative_to(base).parts[0] != ".kw-upload")

    def names(self, **spec):
        return [e["name"] for e in self.do("list", **spec)["folder"]["entries"]]

    def job(self, reply):
        self.m.read_stdin = None
        result = self.m.run_job(self.conf, reply["job"])
        return result, self.m.read_job(reply["job"])

    def stream(self, args, data=b""):
        """Runs a stream command with files as standard input and output; (its return value, the bytes written)."""
        (self.t / "in").write_bytes(data)
        with open(self.t / "in", "rb") as source, open(self.t / "out", "wb") as sink:
            self.m.FILE_STDIN, self.m.FILE_STDOUT = source.fileno(), sink.fileno()
            value = self.m.answer(["files", *args])
        return value, (self.t / "out").read_bytes()

    def upload(self, name, data, folder="", mode="keep", size=None, root=None):
        size = len(data) if size is None else size
        return self.stream(["upload", root or self.root, folder, name, str(size), mode], data)[0]["file"]

    def leftovers(self):
        return [p for p in (self.t / "place").rglob("*") if p.name.startswith((".kw-upload-", ".kw-part-"))]


class Roots(Files):
    def test_filer_is_made_with_the_shared_group_and_listed_with_space(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.filer).st_mode), 0o2770)
        rows = {r["id"]: r for r in self.m.answer(["files", "roots"])["roots"]}
        self.assertEqual(sorted(rows), ["place:data", "place:system"])
        self.assertTrue(rows["place:data"]["writable"] and rows["place:data"]["total_gb"] > 0)
        self.assertTrue((self.t / "data" / "filer").is_dir())

    def test_only_shares_below_a_place_that_are_not_the_reserves_or_the_backups(self):
        for folder in ("place/delt/Film", "data/.backup", "outside", "reserve/x"):
            (self.t / folder).mkdir(parents=True, exist_ok=True)
        self.shares = [{"name": n, "path": str(self.t / p), "folder": "x"} for n, p in
                       (("Film", "place/delt/Film"), ("Gemt", "data/.backup"), ("Ude", "outside"), ("Res", "reserve/x"),
                        ("Alt", "data"))]
        ids = [r["id"] for r in self.m.answer(["files", "roots"])["roots"]]
        self.assertEqual([i for i in ids if i.startswith("share:")], ["share:Film"])
        for rid in ("share:Ude", "share:Alt", "place:nope", "share:../../etc", "x"):
            self.assertIn("ikke delt", self.refused("list", root=rid))

    def test_a_broken_share_list_leaves_the_places(self):
        def broken(conf):
            raise self.m.Refused("ødelagt")
        self.m.share_folders = broken
        self.assertEqual(len(self.m.answer(["files", "roots"])["roots"]), 2)

    def test_an_app_or_a_link_in_the_way_of_filer_is_never_taken_over(self):
        self.filer.rmdir()
        self.filer.symlink_to(self.t / "outside")
        self.assertIn("tilhører noget andet", self.refused("list"))
        self.assertEqual(os.listdir(self.t / "outside"), [])
        os.makedirs(self.m.APPS)
        spec = pathlib.Path(self.m.spec_path("filer"))
        spec.write_text(json.dumps({"id": "filer"}))
        spec.chmod(0o600)
        self.assertIn("tilhører noget andet", self.refused("list", root="place:system"))

    def test_a_share_of_a_whole_drive_hides_wardens_own_folders(self):
        drive = self.t / "place" / "delt" / "hele"
        (drive / "vm").mkdir(parents=True)
        (drive / "vm" / "disk.qcow2").write_text("x")
        (drive / "Film").mkdir()
        self.m.share_warden_folders = lambda: {"vm", "jellyfin"}
        self.shares = [{"name": "Hele", "path": str(drive), "folder": "/"}]
        self.assertEqual(self.names(root="share:Hele"), ["Film"])
        self.do("list", root="share:Hele")
        for spec in ({"path": "vm"}, {"path": "vm/disk.qcow2"}):
            self.assertIn("ikke gyldig", self.refused("list", root="share:Hele", **spec))
        self.assertIn("ikke gyldig", self.refused("delete", root="share:Hele", paths=["vm"]))
        self.assertIn("kan ikke bruges", self.refused("mkdir", root="share:Hele", path="", name="jellyfin"))
        self.assertEqual(self.do("search", root="share:Hele", path="", q="disk")["search"]["hits"], [])


class WithTheSharesModule(unittest.TestCase):
    """The real share list of 65_shares.py, so a change there that breaks the files area is seen."""

    def test_shares_are_roots_protected_and_use_the_same_trash(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = pathlib.Path(os.path.realpath(tmp.name))
        for name in ("state", "data", "etc", "place"):
            (t / name).mkdir(mode=0o755 if name == "place" else 0o700)
        m = root_build.load(only=["65_shares.py", "66_files.py"])
        for name, value in settings(t).items():
            setattr(m, name, value)
        m.SHARE_STATE = str(t / "etc" / "shares.json")
        (t / "etc" / "machine.json").write_text(json.dumps({"places": [
            {"id": "data", "name": "Data", "path": str(t / "place"), "min_free_gb": 0}]}))
        (t / "etc" / "machine.json").chmod(0o644)
        row = {"name": "Film og serier", "place": "data", "folder": "delt/Film", "read": ["far"], "write": [],
               "guest": "", "time_machine": False, "tm_gb": 0, "recycle": True}
        pathlib.Path(m.SHARE_STATE).write_text(json.dumps(
            {"v": 1, "users": {"far": {"enabled": True}}, "shares": {m.share_key(row["name"]): row}}))
        os.chmod(m.SHARE_STATE, 0o600)
        (t / "place" / "delt" / "Film").mkdir(parents=True)
        conf = m.load_conf()
        found = m.file_share_roots(conf)
        self.assertEqual([(r["id"], r["path"]) for r in found], [("Film og serier", str(t / "place" / "delt" / "Film"))])
        self.assertIn("share:Film og serier", [r["id"] for r in m.file_roots(conf)])
        place = next(r for r in m.file_roots(conf) if r["id"] == "place:data")
        row_ = {**place, "path": str(t / "place")}
        with self.assertRaisesRegex(m.Refused, "delt"):
            m.file_guard(conf, row_, [["delt"]])
        self.assertEqual(m.FILE_TRASH, m.SHARE_TRASH)
        self.assertEqual(m.FILE_GROUP, m.SHARE_GROUP)


class Hostile(Files):
    def test_paths_that_leave_the_root_or_reach_our_own_folders(self):
        (self.t / "outside" / "secret").write_text("s")
        (self.filer / "out").symlink_to(self.t / "outside")
        (self.filer / "up").symlink_to("..")
        for path in ("..", "a/../..", "../data", "/etc/../..", "a//b", "a/./b", "x\0y", "\ud800", "\udcff", ".kw-upload",
                     "Papirkurv", "Papirkurv/a", "a" * 300, "a/" * 1500, 7, ["a"], {"a": 1}):
            with self.subTest(path=path):
                self.assertRaises(self.m.Refused, self.do, "list", path=path)
                self.assertRaises(self.m.Refused, self.do, "delete", paths=[path])
        for path in ("out", "up", "out/x", "up/place"):
            with self.subTest(path=path):
                self.assertRaises(self.m.Refused, self.do, "list", path=path)
        self.assertRaises(self.m.Refused, self.do, "mkdir", path="out", name="x")
        self.assertRaises(self.m.Refused, self.do, "delete", paths=["out/secret"])
        self.assertRaises(self.m.Refused, self.do, "purge", paths=["out/secret"])
        self.assertRaises(self.m.Refused, self.do, "copy", paths=["out/secret"], to="")
        with self.assertRaises(self.m.Refused):
            self.upload("x", b"1", folder="out")
        self.assertEqual(os.listdir(self.t / "outside"), ["secret"])

    def test_names_that_cannot_be_given(self):
        for name in ("", ".", "..", "a/b", "a\nb", "a\x7f", "\ud800", ".kw-x", "Papirkurv", "æ" * 200, None, 3):
            with self.subTest(name=name):
                self.assertRaises(self.m.Refused, self.do, "mkdir", path="", name=name)
                self.assertRaises(self.m.Refused, self.upload, name, b"1")
        self.assertEqual(self.tree(), [])

    def test_bad_requests(self):
        for spec in ({"paths": []}, {"paths": "a"}, {"paths": ["a"] * 600}, {}):
            self.assertRaises(self.m.Refused, self.do, "delete", **spec)
        self.m.read_stdin = lambda: ["x"]
        self.assertRaises(self.m.Refused, self.m.answer, ["files", "list"])
        for args in (["files"], ["files", "rm"], ["files", "upload", self.root], ["files", "job", "../../x"]):
            self.assertRaises(self.m.Refused, self.m.answer, args)

    def test_nothing_is_touched_as_root_or_as_someone_else(self):
        for identity in ((0, 0), (os.getuid() + 1, os.getgid())):
            self.m.file_identity = lambda: identity
            self.assertIn("Brugeren til filer", self.refused("mkdir", path="", name="x"))
        self.assertEqual(self.tree(), [])

    def test_root_is_given_up_for_good_groups_first(self):
        m = root_build.load(only=["66_files.py"])
        calls, now = [], [0]

        def become(name):
            def call(value):
                calls.append((name, value))
                if name == "setuid":
                    now[0] = value
            return call

        with mock.patch.object(m.os, "geteuid", lambda: now[0]), mock.patch.object(m.os, "umask"), \
                mock.patch.object(m.os, "setgroups", become("setgroups")), \
                mock.patch.object(m.os, "setgid", become("setgid")), mock.patch.object(m.os, "setuid", become("setuid")):
            m.file_drop((991, 990))
            self.assertEqual(calls, [("setgroups", [990]), ("setgid", 990), ("setuid", 991)])
            now[0] = 0
            with mock.patch.object(m.os, "setuid", side_effect=OSError("no")):
                self.assertRaises(m.Refused, m.file_drop, (991, 990))

    def test_the_user_is_made_once_and_is_never_root(self):
        m = root_build.load(only=["66_files.py"])
        made = []
        m.run = lambda args, **kw: made.append(args[0]) or (0, "")

        def missing(name):
            raise KeyError(name)

        with mock.patch.object(m.grp, "getgrnam", missing), mock.patch.object(m.pwd, "getpwnam", missing):
            self.assertRaises(m.Refused, m.file_identity)
        self.assertEqual(made, ["groupadd"])  # no user without a group
        row = mock.Mock(gr_gid=990, pw_uid=0)
        with mock.patch.object(m.grp, "getgrnam", return_value=row), mock.patch.object(m.pwd, "getpwnam", return_value=row):
            self.assertRaises(m.Refused, m.file_identity)


class Changes(Files):
    def test_list_shows_folders_first_and_marks_what_it_should(self):
        self.put("b.txt", b"12345")
        self.put("A.png", PNG)
        (self.filer / "Zz").mkdir()
        (self.filer / "link").symlink_to("/etc/passwd")
        os.mkfifo(self.filer / "pipe")
        open(os.fsencode(self.filer) + b"/bad\xff", "w").close()
        (self.filer / "Papirkurv").mkdir()
        rows = {e["name"]: e for e in self.do("list")["folder"]["entries"]}
        self.assertEqual(list(rows)[0], "Zz")
        self.assertEqual(sorted(rows), ["A.png", "Zz", "b.txt", "bad?", "link", "pipe"])
        self.assertEqual((rows["b.txt"]["size"], rows["A.png"]["image"], rows["link"]["link"], rows["pipe"]["other"],
                          rows["bad?"]["unusable"]), (5, True, True, True, True))
        json.dumps(rows, ensure_ascii=False).encode("utf-8")
        self.m.FILE_LIST_MAX = 2
        folder = self.do("list")["folder"]
        self.assertEqual((len(folder["entries"]), folder["total"], folder["truncated"]), (2, 6, True))

    def test_mkdir_and_rename_never_replace(self):
        self.do("mkdir", path="", name="Ferie 2026")
        self.assertIn("findes allerede", self.refused("mkdir", path="", name="Ferie 2026"))
        self.put("a.txt", b"a")
        self.put("b.txt", b"b")
        (self.filer / "tom").mkdir()
        for old, new in (("a.txt", "b.txt"), ("Ferie 2026", "tom"), ("a.txt", "tom")):
            self.assertIn("findes allerede", self.refused("rename", path=old, name=new))
        self.do("rename", path="a.txt", name="c.txt")
        self.do("rename", path="Ferie 2026", name="Ferie")
        self.do("rename", path="c.txt", name="c.txt")
        self.assertEqual(self.tree(), ["Ferie/", "b.txt", "c.txt", "tom/"])
        self.assertIn("findes ikke", self.refused("rename", path="væk", name="x"))
        self.assertEqual(self.tree(), ["Ferie/", "b.txt", "c.txt", "tom/"])

    def test_delete_goes_to_the_trash_and_comes_back(self):
        self.put("m/a.txt", b"first")
        self.do("delete", paths=["m/a.txt"])
        self.put("m/a.txt", b"second")
        self.do("delete", paths=["m"])
        self.assertEqual(self.tree(), ["Papirkurv/", "Papirkurv/m/", "Papirkurv/m/a (2).txt", "Papirkurv/m/a.txt"])
        self.assertEqual(self.names(), [])
        trash = self.do("list", path="m", trash=True)["folder"]["entries"]
        self.assertEqual([e["name"] for e in trash], ["a (2).txt", "a.txt"])
        self.assertIn("deleted", trash[0])
        self.do("restore", paths=["m/a.txt"])
        self.put("m/x", b"")
        self.do("restore", paths=["m"])  # merged into the folder that is there again
        self.assertEqual(self.tree(), ["Papirkurv/", "m/", "m/a (2).txt", "m/a.txt", "m/x"])
        self.assertEqual((self.filer / "m" / "a.txt").read_bytes(), b"first")

    def test_delete_when_a_file_has_the_folders_name_in_the_trash(self):
        self.put("a", b"file")
        self.do("delete", paths=["a"])
        self.put("a/b", b"inside")
        self.do("delete", paths=["a/b"])
        self.assertEqual(self.tree(), ["Papirkurv/", "Papirkurv/a", "Papirkurv/a (2)/", "Papirkurv/a (2)/b", "a/"])

    def test_several_at_once_says_how_far_it_got(self):
        self.put("a")
        self.assertIn("nåede igennem før fejlen: 1.", self.refused("delete", paths=["a", "nothing"]))
        self.assertEqual(self.tree(), ["Papirkurv/", "Papirkurv/a"])

    def test_shared_folders_cannot_be_moved_or_deleted_from_outside(self):
        (self.filer / "a" / "Delt").mkdir(parents=True)
        self.shares = [{"name": "Delt", "path": str(self.filer / "a" / "Delt"), "folder": "filer/a/Delt"}]
        for verb, spec in (("delete", {"paths": ["a"]}), ("delete", {"paths": ["a/Delt"]}), ("purge", {"paths": ["a"]}),
                           ("rename", {"path": "a", "name": "b"}), ("move", {"paths": ["a"], "to": "c"})):
            (self.filer / "c").mkdir(exist_ok=True)
            self.assertIn("delt", self.refused(verb, **spec))
        entry = next(e for e in self.do("list")["folder"]["entries"] if e["name"] == "a")
        self.assertTrue(entry["shared"])
        self.m.share_folders = lambda conf: []  # not on the network now, still in the list of shares
        self.assertIn("delt", self.refused("delete", paths=["a"]))
        self.m.share_folders = lambda conf: list(self.shares)
        self.put("a/Delt/inside")
        self.do("delete", root="share:Delt", paths=["inside"])
        self.assertTrue((self.filer / "a" / "Delt" / "Papirkurv" / "inside").exists())

    def test_restore_when_a_file_has_taken_the_folders_name(self):
        self.put("m/a")
        self.do("delete", paths=["m/a"])
        os.rmdir(self.filer / "m")
        self.put("m", b"now a file")
        self.assertIn("findes allerede", self.refused("restore", paths=["m/a"]))
        self.assertTrue((self.filer / "Papirkurv" / "m" / "a").exists())

    def test_a_folder_the_files_user_may_not_write_in(self):
        if os.getuid() == 0:
            self.skipTest("root may write anywhere")
        self.put("ro/a", b"1")
        os.chmod(self.filer / "ro", 0o555)
        self.addCleanup(os.chmod, self.filer / "ro", 0o755)
        self.assertIn("Ingen adgang", self.refused("delete", paths=["ro/a"]))
        self.assertIn("Ingen adgang", self.refused("move", paths=["ro/a"], to=""))
        self.assertIn("Ingen adgang", self.refused("mkdir", path="ro", name="x"))
        with self.assertRaisesRegex(self.m.Refused, "Ingen adgang"):
            self.upload("b", b"1", folder="ro")
        self.assertEqual((self.t / "in").read_bytes(), b"1")
        self.assertFalse(self.do("list", path="ro")["folder"]["writable"])

    def test_move_on_one_drive_is_done_at_once_and_never_replaces(self):
        self.put("a/1", b"1")
        self.put("2", b"2")
        self.put("b/2", b"old")
        self.assertIn("findes allerede", self.refused("move", paths=["a", "2"], to="b"))
        self.assertEqual(self.tree(), ["2", "a/", "a/1", "b/", "b/2"])
        self.assertIn("ind i sig selv", self.refused("move", paths=["a"], to="a"))
        self.assertIn("allerede i den mappe", self.refused("move", paths=["2"], to=""))
        self.assertEqual(self.do("move", paths=["a", "a/1"], to="b"), {"moved": 1})
        self.assertEqual(self.tree(), ["2", "b/", "b/2", "b/a/", "b/a/1"])
        self.assertEqual(self.do("move", paths=["b/a"], to="", to_root="place:system"), {"moved": 1})
        self.assertEqual((self.t / "data" / "filer" / "a" / "1").read_bytes(), b"1")

    def test_into_itself_through_another_root(self):
        (self.filer / "a" / "Delt").mkdir(parents=True)
        self.shares = [{"name": "Delt", "path": str(self.filer / "a" / "Delt"), "folder": "x"}]
        self.assertIn("ind i sig selv", self.refused("copy", paths=["a"], to_root="share:Delt", to=""))

    def test_search(self):
        self.put("Ferie/Sommer/Strand.jpg")
        self.put("noter/strandtur.txt")
        self.put("strand")
        self.do("delete", paths=["strand"])
        (self.filer / "loop").symlink_to(".")
        found = self.do("search", path="", q="STRAND")["search"]
        self.assertEqual([h["path"] for h in found["hits"]], ["Ferie/Sommer/Strand.jpg", "noter/strandtur.txt"])
        self.assertEqual(len(self.do("search", path="Ferie", q="strand")["search"]["hits"]), 1)
        self.m.FILE_SEARCH_HITS = 1
        self.assertTrue(self.do("search", path="", q="strand")["search"]["truncated"])
        self.assertRaises(self.m.Refused, self.do, "search", path="", q=" ")


class Jobs(Files):
    def test_copy_keeps_content_times_and_links_and_numbers_the_name(self):
        data = os.urandom(3 * 1024 * 1024 + 5)
        source = self.put("m/stor.bin", data)
        os.utime(source, (1_600_000_000, 1_600_000_000))
        (self.filer / "m" / "tom").mkdir()
        (self.filer / "m" / "link").symlink_to("/etc/passwd")
        result, job = self.job(self.do("copy", paths=["m"], to=""))
        self.assertEqual((result["state"], job["label"], job["done"]), ("ok", "m", len(data)))
        copy = self.filer / "m (2)"
        self.assertEqual((copy / "stor.bin").read_bytes(), data)
        self.assertEqual(int((copy / "stor.bin").stat().st_mtime), 1_600_000_000)
        self.assertEqual(os.readlink(copy / "link"), "/etc/passwd")
        self.assertTrue((copy / "tom").is_dir() and source.exists())
        self.assertEqual(self.leftovers(), [])

    def test_disk_full_halfway_leaves_no_half_file_and_keeps_the_source(self):
        self.put("m/a", os.urandom(10))
        self.put("m/b", os.urandom(10))
        (self.filer / "til").mkdir()
        real, calls = self.m.file_copy_data, []

        def full(*args):
            if calls:
                raise OSError(errno.ENOSPC, "full")
            calls.append(1)
            real(*args)

        self.m.file_copy_data = full
        for what in ("file-copy", "file-move"):
            calls.clear()
            queued = self.m.file_queue(self.conf, what, self.root, [["m"]], self.root, ["til"])
            result, job = self.job(queued)
            self.assertEqual(result["state"], "failed")
            self.assertIn("Disken er fuld", job["error"])
            self.assertEqual(self.tree(), ["m/", "m/a", "m/b", "til/"])

    def test_no_room_for_the_reserve_is_refused_before_anything_is_written(self):
        self.put("a", b"123")
        (self.filer / "til").mkdir()
        self.conf["places"][1]["min_free_gb"] = 1e7
        self.m.load_conf = lambda: self.conf
        result, job = self.job(self.do("copy", paths=["a"], to="til"))
        self.assertIn("ikke plads nok", job["error"])
        self.assertEqual(self.tree(), ["a", "til/"])
        with self.assertRaisesRegex(self.m.Refused, "ikke plads nok"):
            self.upload("x", b"123")

    def test_a_killed_copy_is_cleared_away(self):
        self.put("a", b"123")
        (self.filer / "til").mkdir()
        self.m.file_keep = lambda *args: os.kill(os.getpid(), signal.SIGKILL)
        result, job = self.job(self.do("copy", paths=["a"], to="til"))
        self.assertEqual(result["state"], "failed")
        self.assertIn("afbrudt", job["error"])
        self.assertEqual(self.tree(), ["a", "til/"])

    def test_power_cut_halfway(self):
        self.put("a/x", b"123")
        (self.filer / "til").mkdir()
        for what, text in (("file-copy", "Kopieringen blev afbrudt"), ("file-move", "Intet er tabt")):
            jid = self.m.file_queue(self.conf, what, self.root, [["a"]], self.root, ["til"])["job"]
            job = self.m.read_job(jid)
            job.update(state="running")
            self.m.save_job(job)
            self.put(f"til/.kw-part-{jid}/x", b"1")
            self.assertEqual(self.names(path="til"), [])
            row = self.m.answer(["files", "job", jid])["job"]
            self.assertEqual(row["state"], "failed")
            self.assertIn(text, row["error"])
            self.assertEqual(self.tree(), ["a/", "a/x", "til/"])

    def test_move_between_drives_removes_only_what_arrived(self):
        self.put("a/x", b"123")
        (self.filer / "til").mkdir()
        self.m.file_check_transfer = lambda *args: False  # as if it was another drive
        result, job = self.job(self.do("move", paths=["a"], to="til"))
        self.assertEqual((result["state"], job.get("note")), ("ok", None))
        self.assertEqual(self.tree(), ["til/", "til/a/", "til/a/x"])

    def test_a_file_that_changes_or_appears_during_a_move_stays(self):
        self.put("a/x", b"123")
        self.put("a/y", b"456")
        (self.filer / "til").mkdir()
        real = self.m.file_copy_data

        def busy(sfd, sname, dfd, dname, state):
            real(sfd, sname, dfd, dname, state)
            if sname == "x":
                self.put("a/x", b"changed by somebody")
                self.put("a/late", b"new")

        self.m.file_copy_data = busy
        result, job = self.job(self.m.file_queue(self.conf, "file-move", self.root, [["a"]], self.root, ["til"]))
        self.assertEqual(result["state"], "ok")
        self.assertIn("blev også liggende", job["note"])
        self.assertEqual((self.filer / "a" / "x").read_bytes(), b"changed by somebody")
        self.assertTrue((self.filer / "a" / "late").exists())
        self.assertFalse((self.filer / "a" / "y").exists())
        self.assertEqual((self.filer / "til" / "a" / "y").read_bytes(), b"456")

    def test_an_orphaned_half_copy_is_cleared_when_the_folder_is_opened(self):
        self.put("a", b"1")
        jid = self.do("copy", paths=["a"], to="")["job"]
        self.put(f".kw-part-{jid}/x")
        self.put(".kw-part-20200101-000000-abcdef/x")
        self.m.FILE_SWEEP_AGE = 0
        self.do("list")
        self.assertEqual([p.name for p in self.leftovers()], [f".kw-part-{jid}"])

    def test_purge_and_empty_are_jobs(self):
        self.put("a/b/c")
        self.put("d")
        (self.filer / "a" / "link").symlink_to(self.t / "outside")
        (self.t / "outside" / "keep").write_text("k")
        self.do("delete", paths=["a", "d"])
        self.assertEqual(self.job(self.do("purge", paths=["d"], trash=True))[0]["state"], "ok")
        self.assertEqual(self.job(self.do("empty"))[0]["state"], "ok")
        self.assertEqual(self.tree(), ["Papirkurv/"])
        self.assertEqual(os.listdir(self.t / "outside"), ["keep"])
        self.put("e/f")
        self.assertEqual(self.job(self.do("purge", paths=["e"]))[0]["state"], "ok")
        self.assertEqual(self.tree(), ["Papirkurv/"])
        self.assertRaises(self.m.Refused, self.do, "purge", paths=["gone"])

    def test_deleting_stops_at_another_drive(self):
        self.put("a/b/c")
        fd = os.open(self.filer, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        with self.assertRaisesRegex(self.m.Refused, "andet drev"):
            self.m.file_remove(fd, "a", dev=-1)
        self.assertTrue((self.filer / "a" / "b" / "c").exists())

    def test_one_job_at_a_time_and_cancel(self):
        self.put("a", b"1")
        jid = self.do("copy", paths=["a"], to="")["job"]
        self.assertRaises(self.m.Refused, self.do, "copy", paths=["a"], to="")
        self.assertEqual(self.m.answer(["files", "jobs"])["jobs"][0]["id"], jid)
        self.assertEqual(self.m.answer(["files", "cancel", jid]), {"cancelled": True})
        self.assertIn(["systemctl", "stop", f"kiosk-warden-job-{jid}.service"], self.ran)
        self.assertEqual(self.m.read_job(jid)["error"], "Afbrudt.")
        for other in (jid, "20260101-000000-000000"):
            self.assertRaises(self.m.Refused, self.m.answer, ["files", "cancel", other])

    def test_the_drive_is_gone_when_the_job_runs(self):
        self.put("a", b"1")
        reply = self.do("copy", paths=["a"], to="")
        os.rename(self.t / "place", self.t / "unplugged")
        self.conf = self.m.load_conf()
        result, _job = self.job(reply)
        self.assertEqual(result["state"], "failed")


class Uploads(Files):
    def test_a_whole_file_gets_its_name_and_never_replaces(self):
        data = os.urandom(2 * 1024 * 1024 + 3)
        self.assertEqual(self.upload("Æbler.bin", data), {"name": "Æbler.bin", "size": len(data)})
        self.assertEqual((self.filer / "Æbler.bin").read_bytes(), data)
        self.assertEqual(stat.S_IMODE((self.filer / "Æbler.bin").stat().st_mode), 0o660)
        self.assertEqual(self.upload("Æbler.bin", b"2")["name"], "Æbler (2).bin")
        self.assertEqual(self.upload("tom", b"")["size"], 0)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.names(), ["tom", "Æbler (2).bin", "Æbler.bin"])

    def test_replace_keeps_the_old_one_in_the_trash(self):
        self.put("a.txt", b"old")
        self.assertEqual(self.upload("a.txt", b"new", mode="replace")["name"], "a.txt")
        self.assertEqual(((self.filer / "a.txt").read_bytes(), (self.filer / "Papirkurv" / "a.txt").read_bytes()),
                         (b"new", b"old"))
        (self.filer / "dir").mkdir()
        self.assertRaises(self.m.Refused, self.upload, "dir", b"x", mode="replace")

    def test_a_drive_without_hard_links(self):
        self.put("a", b"old")
        with mock.patch.object(self.m.os, "link", side_effect=OSError(errno.EPERM, "no links")):
            self.assertEqual(self.upload("a", b"new")["name"], "a (2)")
        self.assertEqual(((self.filer / "a").read_bytes(), (self.filer / "a (2)").read_bytes()), (b"old", b"new"))
        self.assertEqual(self.leftovers(), [])

    def test_a_cut_connection_a_full_disk_and_a_failed_flush_leave_nothing(self):
        self.put("a", b"old")
        with self.assertRaisesRegex(self.m.Refused, "afbrudt"):
            self.upload("a", b"12", size=10, mode="replace")
        for name, error in (("file_write", errno.ENOSPC), ("file_link_new", errno.EIO)):
            real = getattr(self.m, name)
            setattr(self.m, name, mock.Mock(side_effect=OSError(error, "x")))
            with self.assertRaises(self.m.Refused):
                self.upload("b", b"123")
            setattr(self.m, name, real)
        self.assertEqual((self.tree(), (self.filer / "a").read_bytes(), self.leftovers()), (["a"], b"old", []))

    def test_sizes(self):
        for size in ("-1", "x", "1e3", "9" * 30, str(self.m.FILE_MAX_UPLOAD + 1)):
            with self.subTest(size=size):
                self.assertRaises(self.m.Refused, self.upload, "a", b"", size=size)

    def test_half_uploads_from_a_power_cut_are_swept_but_not_one_in_progress(self):
        self.upload("first", b"1")
        staging = self.filer / ".kw-upload"
        dead, live, young = (staging / f".kw-upload-{n}" for n in ("dead", "live", "young"))
        for part in (dead, live, young, self.filer / ".kw-upload-here"):
            part.write_bytes(b"x")
            if part != young:
                os.utime(part, (1, 1))
        with open(live, "rb") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.do("list")
        self.assertEqual(sorted(p.name for p in staging.iterdir()), [".kw-upload-live", ".kw-upload-young"])
        self.assertFalse((self.filer / ".kw-upload-here").exists())
        with mock.patch.object(self.m.pwd, "getpwnam", return_value=None):
            self.m.run_hooks(self.m.AT_BOOT, self.conf)
        self.assertEqual([p.name for p in staging.iterdir()], [".kw-upload-young"])


class Downloads(Files):
    def get(self, path, area="", thumb=""):
        _value, out = self.stream(["download", self.root, path, area, thumb])
        line, _, data = out.partition(b"\n")
        return json.loads(line), data

    def test_a_file_with_its_size_and_real_type(self):
        self.put("m/billede.png", PNG)
        self.put("ond.png", b"<html><script>alert(1)</script>")
        head, data = self.get("m/billede.png", thumb="thumb")
        self.assertEqual((head, data), ({"ok": True, "name": "billede.png", "size": len(PNG), "type": "image/png"}, PNG))
        self.assertEqual(self.get("ond.png")[0]["type"], "application/octet-stream")
        self.assertRaises(self.m.Refused, self.get, "ond.png", thumb="thumb")
        self.do("delete", paths=["ond.png"])
        self.assertTrue(self.get("ond.png", area="trash")[1].startswith(b"<html>"))

    def test_links_pipes_folders_and_nothing_are_refused_before_a_byte(self):
        (self.filer / "link").symlink_to("/etc/passwd")
        os.mkfifo(self.filer / "pipe")
        (self.filer / "dir").mkdir()
        for path in ("link", "pipe", "dir", "gone", "", "../x"):
            with self.subTest(path=path):
                self.assertRaises(self.m.Refused, self.get, path)
                self.assertEqual((self.t / "out").read_bytes(), b"")

    def test_a_read_error_halfway_ends_with_a_failure_and_no_extra_line(self):
        self.put("a", b"12345678")

        def fail(fd, size):
            raise OSError(errno.EIO, "bad sector")

        with mock.patch.object(self.m.os, "read", fail), self.assertRaises(SystemExit) as caught:
            self.get("a")
        self.assertEqual((caught.exception.code, (self.t / "out").read_bytes().count(b"\n")), (3, 1))

    def test_zip_of_folders_without_links_and_parts(self):
        self.put("m/a.txt", b"a" * 1000)
        self.put("m/sub/b.txt", b"b")
        self.put("m/.kw-part-x/c", b"c")
        (self.filer / "m" / "tom").mkdir()
        (self.filer / "m" / "link").symlink_to("/etc/passwd")
        os.utime(self.filer / "m" / "a.txt", (1, 1))
        self.put("løs", b"l")
        _value, out = self.stream(["zip", self.root, "", "", "m", "løs"])
        line, _, data = out.partition(b"\n")
        self.assertEqual((json.loads(line)["name"], json.loads(line)["size"]), ("filer.zip", None))
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(sorted(archive.namelist()), ["løs", "m/a.txt", "m/sub/b.txt", "m/tom/"])
            self.assertEqual(archive.read("m/a.txt"), b"a" * 1000)
        for names in (["gone"], ["m/sub"], [".."], ["Papirkurv"], []):
            self.assertRaises(self.m.Refused, self.stream, ["zip", self.root, "", "", *names])
        with mock.patch.object(self.m, "file_zip_add", side_effect=OSError("x")), self.assertRaises(SystemExit):
            self.stream(["zip", self.root, "", "", "m"])


class WebShapes(unittest.TestCase):
    def test_what_the_browser_sends_is_checked_before_the_helper(self):
        with mock.patch.object(api_files.machine, "helper", return_value={"ok": True}) as helper:
            for req in ({}, {"root": "x"}, {"root": "place:a/../b", "paths": ["a"]}, {"root": "place:data", "paths": "a"},
                        {"root": "place:data", "paths": [1]}, {"root": "place:data", "paths": ["a\0"]},
                        {"root": "place:data", "paths": ["\ud800"]}, {"root": "place:data", "paths": ["a"] * 501},
                        {"root": ["place:data"]}, {"root": "place:data", "name": "", "path": "a"}):
                for key, action in api_files.ACTIONS.items():
                    if key == ("files", "empty") and req.get("root") == "place:data":
                        continue
                    self.assertEqual(action(req)[1], 400, (key, req))
            for get in (api_files.get_list, api_files.get_search, api_files.get_job, api_files.download,
                        api_files.download_zip):
                for query in ({}, {"root": ["nope"]}, {"root": ["place:data"], "path": ["\0"], "q": ["a"], "name": ["b"]}):
                    self.assertEqual(get(query)[1], 400, (get, query))
            helper.assert_not_called()

    def test_download_plans_fit_the_stream(self):
        query = {"root": ["share:Fælles mappe"], "path": ["a/ø.png"], "thumb": ["1"]}
        self.assertEqual(api_files.download(query), ({"args": ["files", "download", "share:Fælles mappe", "a/ø.png", "",
                                                             "thumb"], "inline": True}, 200))
        self.assertEqual(api_files.upload({"root": ["place:data"], "name": ["a"], "replace": ["1"]}, 5)[0]["args"],
                         ["files", "upload", "place:data", "", "a", "5", "replace"])

    def test_every_message_of_the_helper_has_english(self):
        m = root_build.load(only=["66_files.py"])
        for name, value in vars(m).items():
            if name.startswith("FILE_") and isinstance(value, str) and " " in value and name != "FILE_GROUP":
                self.assertIn(value, api_files.EN, name)


WRAPPER = """import importlib.util, json, os, sys
spec = importlib.util.spec_from_file_location("built", {built!r})
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
for name, value in {settings!r}.items():
    setattr(m, name, value)
m.run = lambda *a, **k: (0, "")
m.containers = lambda: None
m.file_identity = lambda: (os.getuid(), os.getgid())
m.share_folders = lambda conf: []
m.share_uses = lambda conf, path: []
try:
    reply = m.answer(sys.argv[1:])
    if reply is not None:
        print(json.dumps({{"ok": True, **reply}}, ensure_ascii=False))
except m.Refused as exc:
    print(json.dumps({{"ok": False, "error": str(exc)}}, ensure_ascii=False))
    sys.exit(3)
"""


class ThroughTheWebServer(unittest.TestCase):
    """Real web server, real stream code and the real helper code, only without sudo and root."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("warden_server_files", ROOT / "webui" / "server.py")
        self.server = server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(server)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        for name in ("state", "data", "etc", "place"):
            (t / name).mkdir(mode=0o755 if name == "place" else 0o700)
        (t / "etc" / "machine.json").write_text(json.dumps({"min_free_gb": 0, "places": [
            {"id": "data", "name": "Data", "path": str(t / "place"), "min_free_gb": 0}]}))
        (t / "etc" / "machine.json").chmod(0o644)
        helper = t / "helper.py"
        helper.write_text(WRAPPER.format(built=root_build.build(only=["66_files.py"]), settings=settings(t)))
        for owner, name, value in ((server, "KIOSK_DIR", str(t)), (server, "CONF_PATH", str(t / "kiosk.conf")),
                                   (server.machine, "HELPER", str(helper)), (server.machine, "SUDO", [sys.executable])):
            patch = mock.patch.object(owner, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        conf = server.read_conf()
        conf.update(WEBUI_USERNAME="admin", WEBUI_PASSWORD_HASH=server.hash_password("test1234"), UI_LANGUAGE="en")
        server.write_conf(conf)
        conf = server.read_conf()
        token = server.create_session(conf)
        self.cookie = f"{server.SESSION_COOKIE}={token}"
        self.csrf = server.csrf_token(token, conf)
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def request(self, method, address, body=None, /, **query):
        conn = http.client.HTTPConnection(*self.httpd.server_address, timeout=30)
        try:
            url = address + ("?" + urllib.parse.urlencode(query, doseq=True) if query else "")
            conn.request(method, url, body=body, headers={"Cookie": self.cookie, "X-Warden-CSRF": self.csrf})
            reply = conn.getresponse()
            return reply.status, dict(reply.getheaders()), reply.read()
        finally:
            conn.close()

    def test_upload_list_download_zip_delete(self):
        root = "place:data"
        status, _head, body = self.request("GET", "/api/files/roots")
        self.assertEqual(status, 200, body)
        data = os.urandom(5 * 1024 * 1024 + 7)
        status, _head, body = self.request("POST", "/api/files/upload", data, root=root, path="", name="Ferie ø.bin")
        self.assertEqual(json.loads(body), {"ok": True, "file": {"name": "Ferie ø.bin", "size": len(data)}})
        status, _head, body = self.request("GET", "/api/files/list", root=root)
        self.assertEqual([e["name"] for e in json.loads(body)["folder"]["entries"]], ["Ferie ø.bin"])
        status, head, body = self.request("GET", "/api/files/download", root=root, path="Ferie ø.bin")
        self.assertEqual((status, body == data, head["Content-Disposition"].split(";")[0]), (200, True, "attachment"))
        self.assertIn("sandbox", head["Content-Security-Policy"])
        status, head, body = self.request("GET", "/api/files/zip", root=root, name=["Ferie ø.bin"])
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertEqual(archive.read("Ferie ø.bin"), data)
        action = json.dumps({"do": "files", "verb": "delete", "root": root, "paths": ["Ferie ø.bin"]})
        status, _head, body = self.request("POST", "/api/server/action", action)
        self.assertEqual(json.loads(body), {"ok": True, "deleted": 1})
        status, _head, body = self.request("GET", "/api/files/download", root=root, path="Ferie ø.bin")
        self.assertEqual((status, json.loads(body)["error"]),
                         (400, "The file or folder no longer exists. Reload the list."))


if __name__ == "__main__":
    unittest.main()
