"""Disks: the parsing, every refusal, taking into use, letting go and formatting, against a pretend machine.

lsblk, findmnt, smartctl, systemctl, udevadm, wipefs and mkfs are stand-ins; /dev, /sys, /proc and /etc/fstab are files in a
temporary folder, and the "disk" that gets formatted is a sparse file. Nothing here touches the machine.
"""
import ast
import contextlib
import errno
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import uuid
import zlib
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_disks  # noqa: E402
import ui_base  # noqa: E402
import root_build  # noqa: E402

GB = 1_000_000_000
EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
NTFS_UUID = "1A2B3C4D5E6F7788"
ROOT_FS = "0a0a0a0a-1111-2222-3333-444444444444"
RESERVE_FS = "5e5e5e5e-1111-2222-3333-444444444444"


def node(name, kind="part", size=100 * GB, fstype=None, fsuuid=None, mounts=(None,), children=None, **extra):
    row = {"name": name, "kname": name, "type": kind, "size": size, "model": None, "serial": None, "tran": None, "rm": False,
           "ro": False, "hotplug": False, "fstype": fstype, "label": None, "uuid": fsuuid, "parttype": None,
           "partlabel": None, "partuuid": None, "mountpoints": list(mounts), "maj:min": None, **extra}
    if children:
        row["children"] = children
    return row


def disk(name, serial, model, children=None, size=64 * GB, tran="sata", **extra):
    return node(name, "disk", size, children=children, serial=serial, model=model, tran=tran, **extra)


class Pretend(unittest.TestCase):
    """The real layout of the machine plus one disk of every awkward kind."""

    def setUp(self):
        old = os.umask(0o077)  # as the helper runs
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = pathlib.Path(os.path.realpath(tmp.name))
        for folder in ("root/proc", "root/etc", "root/dev/disk/by-id", "root/dev/disk/by-partuuid", "root/dev/disk/by-uuid",
                       "root/sys/class/block", "units", "samba", "libvirt", "etc/apps", "srv/reserve/kiosk",
                       "srv/kiosk-apps", "state"):
            (t / folder).mkdir(parents=True)
        for folder in ("srv", "srv/reserve", "srv/reserve/kiosk", "srv/kiosk-apps", "state", "etc"):
            (t / folder).chmod(0o755)
        t.chmod(0o755)
        self.m = m = root_build.load(only=["64_disks.py"])
        m.STATE, m.DATA, m.ROOT_UID = str(t / "state"), str(t / "srv/kiosk-apps"), os.getuid()
        m.CONFIG, m.APPS, m.STANDBY = str(t / "etc/machine.json"), str(t / "etc/apps"), str(t / "etc/standby.json")
        m.RESERVE_ROOT, m.RESERVE_OPEN = str(t / "srv/reserve"), str(t / "srv/reserve/kiosk")
        m.ZIGBEE_ROOT, m.DRIVES = str(t / "srv/zigbee-reserve"), str(t / "srv/drev")
        m.DEV_ROOT, m.DISK_UNITS = str(t / "root"), str(t / "units")
        m.DISK_SAMBA, m.DISK_LIBVIRT = str(t / "samba"), str(t / "libvirt")
        m.POLL, m.DISK_WAIT = 0.01, 0.2
        m.run = self.fake_run
        m.disk_same_device = lambda fd, top: True  # the pretend disks are files, not block devices
        m.grp = types.SimpleNamespace(getgrnam=self.group)
        m.DRIVE_MOUNTS = str(t / "mounts")
        m.disk_smart_missing = lambda: False  # HealthToolTest is about the machines where it is not there

        self.calls, self.faults, self.smart, self.signatures = [], {}, {}, {}
        self.docker = (127, "")
        self.mounts = {}  # target -> kname
        self.disks = self.layout()
        self.mount("/", "nvme0n1p2")
        self.mount("/boot/efi", "nvme0n1p1")
        self.mount(m.RESERVE_ROOT, "sda1")
        self.write("root/proc/swaps", "Filename Type Size Used Priority\n/swap.img file 8388604 0 -2\n")
        self.write("root/etc/fstab", f"# boot\nUUID={ROOT_FS} / ext4 defaults 0 1\nUUID={RESERVE_FS} {m.RESERVE_ROOT} ext4 "
                                     "nofail 0 2\n/swap.img none swap sw 0 0\n")
        self.build_dev()
        self.config({"places": [{"id": "data", "name": "Data", "path": m.RESERVE_OPEN, "min_free_gb": 0}], "services": []})
        patcher = mock.patch.object(os.path, "ismount", lambda path: str(path) in self.mounts)
        patcher.start()
        self.addCleanup(patcher.stop)

    # -- the pretend machine
    def group(self, name):
        if name != "kw-share" or not self.ran("groupadd"):
            raise KeyError(name)
        return types.SimpleNamespace(gr_gid=os.getgid())

    def layout(self):
        return [
            node("loop0", "loop", fstype="squashfs", mounts=["/snap/x"]),
            node("zram0", "disk", mounts=["[SWAP]"]),
            node("sr0", "rom"),
            disk("nvme0n1", "S5GXNX0T123456", "Samsung SSD 980 500GB", size=500 * GB, tran="nvme", children=[
                node("nvme0n1p1", fstype="vfat", fsuuid="AB12-CD34", parttype=EFI),
                node("nvme0n1p2", fstype="ext4", fsuuid=ROOT_FS)]),
            disk("sda", "WD-WXA1A23456", "WDC WD10EZEX", size=1000 * GB, children=[
                node("sda1", fstype="ext4", fsuuid=RESERVE_FS, label="reserve")]),
            disk("sdb", "0123456789AB", "Elements 25A2", size=64 * GB, tran="usb", rm=True, hotplug=True, children=[
                node("sdb1", fstype="ntfs", fsuuid=NTFS_UUID, label="USB DATA")]),
            disk("sdc", "LVMSERIAL1", "ST2000", children=[node("sdc1", fstype="LVM2_member", fsuuid="1f1f1f1f-0000", children=[
                node("dm-0", "lvm", fstype="ext4", fsuuid="7777aaaa-0000")])]),
            disk("sdd", "RAIDSERIAL1", "ST2000", fstype="linux_raid_member", fsuuid="9999bbbb-0000", children=[
                node("md0", "raid1", fstype="ext4", fsuuid="8888cccc-0000")]),
            disk("sde", "ZFSSERIAL01", "ST4000", children=[node("sde1", fstype="zfs_member", fsuuid="1234567890"),
                                                           node("sde9")]),
            disk("sdf", "LUKSSERIAL1", "CT500", children=[node("sdf1", fstype="crypto_LUKS", fsuuid="6666dddd-0000")]),
            disk("sdg", "BLANK123456", "Crucial MX500", size=64 * GB),
        ]

    def nodes(self, rows=None):
        for row in self.disks if rows is None else rows:
            yield row
            yield from self.nodes(row.get("children") or [])

    def find(self, kname):
        return next(n for n in self.nodes() if n["kname"] == kname)

    def build_dev(self):
        root = self.t / "root"
        for number_, row in enumerate(self.nodes()):
            row["maj:min"] = row["maj:min"] or f"8:{number_}"
            (root / "dev" / row["kname"]).touch()
        for row in self.disks:
            block = root / "sys/class/block" / row["kname"]
            (block / "holders").mkdir(parents=True, exist_ok=True)
            (block / "queue").mkdir(exist_ok=True)
            (block / "queue/logical_block_size").write_text("512\n")
            if row["type"] == "disk" and row["serial"]:
                prefix = "nvme" if row["kname"].startswith("nvme") else "usb" if row["tran"] == "usb" else "ata"
                for name in (f"{prefix}-{row['model'].replace(' ', '_')}_{row['serial']}", f"wwn-0x{row['serial']}"):
                    self.link(root / "dev/disk/by-id" / name, row["kname"])
        os.truncate(root / "dev/sdg", 64 * GB)
        os.truncate(root / "dev/sdb", 64 * GB)

    def link(self, path, kname):
        with contextlib.suppress(FileExistsError):
            path.symlink_to(f"../../{kname}")

    def byid(self, kname):
        folder = self.t / "root/dev/disk/by-id"
        return sorted(p.name for p in folder.iterdir() if os.readlink(p).endswith("/" + kname) and not p.name.startswith("wwn"))[0]

    def write(self, rel, text):
        path = self.t / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def config(self, data):
        path = self.write("etc/machine.json", json.dumps(data))
        path.chmod(0o644)
        return self.m.load_conf()

    def saved(self):
        return json.loads((self.t / "etc/machine.json").read_text())

    def mount(self, target, kname):
        self.mounts[target] = kname

    def findmnt_rows(self):
        rows = []
        for target, kname in self.mounts.items():
            found = next((n for n in self.nodes() if n["kname"] == kname), None)
            rows.append({"target": target, "source": f"/dev/{kname}", "fstype": found and found["fstype"], "options": "rw",
                         "maj:min": found and found["maj:min"], "uuid": found and found["uuid"]})
        return rows

    def fake_run(self, args, timeout=20, merge=True, log=None):
        self.calls.append(list(args))
        tool = args[0]
        for key in (tool, " ".join(args[:2])):
            if key in self.faults:
                return self.faults[key]
        if tool == "lsblk":
            return 0, json.dumps({"blockdevices": self.disks})
        if tool == "findmnt":
            return 0, json.dumps({"filesystems": self.findmnt_rows()})
        if tool == "smartctl":
            answer = self.smart.get(args[-1][5:], {"smart_status": {"passed": True}, "temperature": {"current": 31},
                                                   "power_on_time": {"hours": 1234}})
            answer = answer(args) if callable(answer) else answer
            return answer if isinstance(answer, tuple) else (0, json.dumps(answer))
        if tool == "docker":
            if self.docker[0]:
                return self.docker
            return (0, "abc\n") if args[1] == "ps" else (0, self.docker[1])
        if tool == "wipefs":
            if args[1] == "-V":
                return 0, "wipefs from util-linux"
            kname = args[-1][5:]
            found = next((n for n in self.nodes() if n["kname"] == kname), {})
            kinds = self.signatures.get(kname, [found["fstype"]] if found.get("fstype") else [])
            return 0, json.dumps({"signatures": [{"device": kname, "type": k} for k in kinds]}) if kinds else ""
        if tool == "systemctl":
            return self.fake_systemctl(args)
        if tool == "umount":
            self.mounts.pop(args[-1], None)
        if tool == "udevadm":
            self.fake_udev()
        if tool == "mkfs.ext4" and args[1] != "-V":
            part = next(n for n in self.nodes() if n["kname"] == os.path.basename(os.path.realpath(self.t / "root" / args[-1][1:])))
            part.update(fstype="ext4", uuid=args[args.index("-U") + 1], label=args[args.index("-L") + 1])
        return 0, ""

    def fake_systemctl(self, args):
        verb, unit = args[1], args[-1]
        path = self.t / "units" / unit
        if verb == "start" and path.exists():
            values = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
            wanted = values["What"].rsplit("/", 1)[1]
            found = next((n for n in self.nodes() if n["uuid"] == wanted), None)
            if not found:
                return 1, "A dependency job for the mount failed."
            self.mount(values["Where"], found["kname"])
            if values["Type"] in ("ntfs3", "exfat"):  # the mount options decide the rights of the whole drive
                os.chmod(values["Where"], 0o775)
                with open(self.t / "mounts", "a") as fh:
                    fh.write(f"/dev/{found['kname']} {values['Where']} {values['Type']} rw 0 0\n")
        if verb == "stop" and path.exists() and path.suffix == ".mount":
            where = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)["Where"]
            self.mounts.pop(where, None)
            if os.path.isdir(where):
                os.chmod(where, 0o755)
        return 0, ""

    def fake_udev(self):
        """Like the real one: reads the new table from the disk and makes the partition appear."""
        for row in self.disks:
            path = self.t / "root/dev" / row["kname"]
            if row["type"] != "disk" or not path.stat().st_size:
                continue
            with open(path, "rb") as fh:
                fh.seek(512)
                if fh.read(8) != b"EFI PART":
                    continue
                fh.seek(1024)
                entry = fh.read(128)
            part_guid = str(uuid.UUID(bytes_le=entry[16:32]))
            if any(c.get("partuuid") == part_guid for c in row.get("children") or []):
                continue
            name = row["kname"] + "1"
            row["children"] = [node(name, partuuid=part_guid)]
            row["children"][0]["maj:min"] = "8:200"
            row["fstype"] = None
            (self.t / "root/dev" / name).touch()
            (self.t / "root/sys/class/block" / row["kname"] / name).mkdir(exist_ok=True)
            self.link(self.t / "root/dev/disk/by-partuuid" / part_guid, name)

    def ran(self, *start):
        return [c for c in self.calls if c[:len(start)] == list(start)]

    def refused(self, func, *args):
        with self.assertRaises(self.m.Refused) as caught:
            func(*args)
        return str(caught.exception)

    def listing(self):
        return self.m.disk_list(self.m.load_conf())

    def row(self, kname, listing=None):
        return next(d for d in (listing or self.listing())["disks"] if d["kname"] == kname)


class ListTest(Pretend):
    def test_the_real_layout(self):
        out = self.listing()
        self.assertEqual([d["kname"] for d in out["disks"]], ["nvme0n1", "sda", "sdb", "sdc", "sdd", "sde", "sdf", "sdg"])
        by = {d["kname"]: d for d in out["disks"]}
        self.assertEqual((by["nvme0n1"]["protected"], by["nvme0n1"]["reason"]), (True, self.m.DISK_R_SYSTEM))
        self.assertEqual((by["sda"]["protected"], by["sda"]["reason"]), (True, self.m.DISK_R_RESERVE))
        for kname in ("nvme0n1", "sda"):
            self.assertFalse(by[kname]["formattable"])
            self.assertFalse(any(p["adoptable"] for p in by[kname]["parts"]))
        self.assertEqual(by["sda"]["parts"][0]["places"], ["data"])
        usb = by["sdb"]
        self.assertEqual((usb["removable"], usb["protected"], usb["formattable"]), (True, False, True))
        self.assertTrue(usb["id"].startswith("usb-"))
        self.assertEqual([(p["fstype"], p["label"], p["adoptable"]) for p in usb["parts"]], [("ntfs", "USB DATA", True)])
        self.assertEqual({k: by[k]["format_reason"] for k in ("sdc", "sdd", "sde", "sdf", "sdg")},
                         {"sdc": self.m.DISK_R_LVM, "sdd": self.m.DISK_R_RAID, "sde": self.m.DISK_R_ZFS,
                          "sdf": self.m.DISK_R_LUKS, "sdg": ""})
        for kname in ("sdc", "sdd", "sde", "sdf"):
            self.assertFalse(any(p["adoptable"] for p in by[kname]["parts"]), kname)
        self.assertEqual(by["sdg"]["parts"], [])
        self.assertEqual(by["sdg"]["serial"], "BLANK123456")
        self.assertEqual(by["sdg"]["health"], {"state": "ok", "temperature": 31, "hours": 1234, "notes": []})
        json.dumps(out)

    def test_the_usual_ways_an_installer_lays_out_the_system_disk(self):
        nvme = self.find("nvme0n1")
        other = self.find("sdg")
        keep = json.dumps(nvme["children"])
        layouts = {
            "lvm": [node("nvme0n1p3", fstype="LVM2_member", fsuuid="pv", children=[
                node("dm-1", "lvm", fstype="ext4", fsuuid=ROOT_FS)])],
            "luks": [node("nvme0n1p3", fstype="crypto_LUKS", fsuuid="c", children=[
                node("dm-2", "crypt", fstype="LVM2_member", children=[node("dm-3", "lvm", fstype="ext4", fsuuid=ROOT_FS)])])],
            "btrfs": [node("nvme0n1p2", fstype="btrfs", fsuuid=ROOT_FS)],
        }
        for name, children in layouts.items():
            nvme["children"] = children
            self.build_dev()
            deepest = list(self.nodes(children))[-1]["kname"]
            self.mounts = {"/": deepest, self.m.RESERVE_ROOT: "sda1"}
            self.assertEqual(self.row("nvme0n1")["reason"], self.m.DISK_R_SYSTEM, name)
            self.assertTrue(self.row("sdg")["formattable"], name)
        nvme["children"] = json.loads(keep)
        # a mirrored system disk: the same array shows under both disks
        array = node("md1", "raid1", fstype="ext4", fsuuid=ROOT_FS)
        nvme.update(children=[node("nvme0n1p2", fstype="linux_raid_member", fsuuid="arr", children=[array])])
        other.update(fstype="linux_raid_member", uuid="arr", children=[dict(array)])
        self.build_dev()
        other["children"][0]["maj:min"] = nvme["children"][0]["children"][0]["maj:min"]
        self.mounts = {"/": "md1"}
        self.assertEqual([self.row(k)["reason"] for k in ("nvme0n1", "sdg")], [self.m.DISK_R_SYSTEM] * 2)

    def test_slow_disks_do_not_hang_the_page(self):
        self.m.DISK_HEALTH_SECONDS = -1
        self.assertEqual(self.row("sdg")["health"]["notes"], ["Disken svarede ikke i tide"])
        self.assertFalse(self.ran("smartctl"))

    def test_places_and_what_fills_them(self):
        data = self.t / "srv/reserve/kiosk"
        self.write("etc/stacks/jellyfin.json", json.dumps({"id": "jellyfin", "name": "Jellyfin"}))
        for rel, size in (("filer/a.bin", 300_000), ("jellyfin/b.bin", 200_000), ("vm/disk.img", 100_000)):
            path = self.write(f"srv/reserve/kiosk/{rel}", "")
            path.write_bytes(b"x" * size)
        os.link(data / "filer/a.bin", data / "filer/again.bin")
        (data / "filer/out").symlink_to("/usr")
        rows = {r["id"]: r for r in self.listing()["places"]}
        self.assertEqual((rows["data"]["kind"], rows["system"]["kind"], rows["data"]["partial"]), ("folder", "system", False))
        parts = {p["what"]: p["bytes"] for p in rows["data"]["parts"]}
        self.assertTrue(300_000 <= parts["files"] < 400_000, parts)
        self.assertTrue(200_000 <= parts["apps"] < 250_000, parts)
        self.assertIn("vms", parts)
        self.assertIn("free", parts)
        self.assertEqual(rows["data"]["free"], parts["free"])

    def test_the_system_disks_machines_count_under_the_system_place(self):
        # their folder lies beside the apps folder, so it is not found by looking through the place
        (self.t / "srv/kiosk-apps").mkdir(parents=True, exist_ok=True)
        self.write("srv/kiosk-vm/web/disk.qcow2", "").write_bytes(b"x" * 300_000)
        self.m.DISK_VM_SYSTEM = str(self.t / "srv/kiosk-vm")
        rows = {r["id"]: r for r in self.listing()["places"]}
        parts = {p["what"]: p["bytes"] for p in rows["system"]["parts"]}
        self.assertTrue(300_000 <= parts["vms"] < 400_000, parts)
        data = {p["what"]: p["bytes"] for p in rows["data"]["parts"]}
        self.assertNotIn("vms", data)

    def test_the_machine_folder_is_the_one_the_machines_use(self):
        both = root_build.load(only=["64_disks.py", "67_vms.py"])
        self.assertEqual(both.DISK_VM_SYSTEM, both.VM_SYSTEM)

    def test_counting_stops_at_its_time_limit(self):
        self.write("srv/reserve/kiosk/filer/a", "x")
        self.m.DISK_SIZE_SECONDS = -1
        self.assertTrue(all(r["partial"] for r in self.listing()["places"] if r["id"] == "data"))

    def test_places_that_cannot_be_used_are_reported(self):
        self.config({"places": [{"id": "usb", "name": "USB", "path": self.m.DRIVES + "/usb"}]})
        self.assertEqual(self.listing()["bad_places"][0]["id"], "usb")

    def test_health(self):
        ata = lambda number_, value: {"id": number_, "raw": {"value": value}}
        cases = [({"smart_status": {"passed": False}}, "fail"),
                 ({"smart_status": {"passed": True}, "smartctl": {"exit_status": 8}}, "fail"),
                 ({"smart_status": {"passed": True}, "ata_smart_attributes": {"table": [ata(5, 12)]}}, "warn"),
                 ({"smart_status": {"passed": True}, "ata_smart_attributes": {"table": [ata(197, 0), ata(9, 9000)]}}, "ok"),
                 ({"smart_status": {"passed": True}, "temperature": {"current": 71}}, "warn"),
                 ({"smart_status": {"passed": True}, "nvme_smart_health_information_log": {"percentage_used": 97}}, "warn"),
                 ({"smart_status": {"passed": True}, "nvme_smart_health_information_log": {
                     "available_spare": 3, "available_spare_threshold": 10, "media_errors": 2, "critical_warning": 1}}, "warn"),
                 ((2, json.dumps({"smartctl": {"exit_status": 2, "messages": [
                     {"string": "Device is in STANDBY mode, exit(2)"}]}})), "sleeping"),
                 ((127, ""), "unknown"), ((124, "Svarede ikke i tide"), "unknown"), ((1, "garbage {"), "unknown"),
                 ((0, "[1, 2]"), "unknown"), ({"smartctl": "x", "smart_status": "y", "temperature": 4}, "unknown"),
                 ({"ata_smart_attributes": {"table": "no"}, "smartctl": {"messages": 5}}, "unknown")]
        for answer, state in cases:
            self.smart["sdg"] = answer
            found = self.m.disk_health("sdg")
            self.assertEqual(found["state"], state, answer)
            self.assertEqual(bool(found["notes"]), state not in ("ok", "sleeping"), answer)
        self.assertTrue(all("-n" in c for c in self.ran("smartctl")))  # a sleeping disk is left asleep

    def test_usb_box_that_needs_to_be_told(self):
        self.smart["sdb"] = lambda args: {"smart_status": {"passed": True}} if "sat" in args else (1, '{"smartctl": {}}')
        self.assertEqual(self.m.disk_health("sdb")["state"], "ok")

    def test_hostile_texts_from_a_disk(self):
        self.find("sdb1").update(label="bad\x1b[31m\nname" + "x" * 500, uuid="../../etc")
        self.find("sdb").update(model="<img src=x>\x00", serial="s\n1234567")
        row = self.row("sdb")
        self.assertNotIn("\n", row["parts"][0]["label"] + row["serial"] + row["model"])
        self.assertLessEqual(len(row["parts"][0]["label"]), 80)
        self.assertEqual((row["parts"][0]["adoptable"], row["parts"][0]["adopt_reason"]), (False, self.m.DISK_R_FSTYPE))

    def test_old_lsblk_writes_strings(self):
        self.find("sdg").update(ro="1", size=str(64 * GB), rm="0")
        row = self.row("sdg")
        self.assertEqual((row["format_reason"], row["size"], row["removable"]), (self.m.DISK_R_RO, 64 * GB, False))

    def test_empty_card_reader_and_boot_areas_are_left_out(self):
        self.disks += [disk("sdh", "X1234567", "Reader", size=0), disk("mmcblk0boot0", "Y1234567", "eMMC")]
        names = [d["kname"] for d in self.listing()["disks"]]
        self.assertNotIn("sdh", names)
        self.assertNotIn("mmcblk0boot0", names)

    def test_nothing_is_guessed_when_the_machine_cannot_be_read(self):
        for key, answer in (("lsblk", (127, "")), ("lsblk", (1, "boom")), ("lsblk", (0, "not json")),
                            ("findmnt", (0, "[]")), ("findmnt", (124, ""))):
            self.faults = {key: answer}
            self.refused(self.listing)
        self.faults = {}
        (self.t / "root/etc/fstab").unlink()
        (self.t / "root/etc/fstab").mkdir()  # cannot be read
        self.assertIn("fstab", self.refused(self.listing))

    def test_a_format_that_runs_shows_and_is_not_disturbed(self):
        self.m.save_job({"id": "20261229-120000-aaaaaa", "app": "disk-x", "what": "disk-format", "state": "running",
                         "kname": "sdg"})
        row = self.row("sdg")
        self.assertEqual((row["job"], row["format_reason"]), ("20261229-120000-aaaaaa", self.m.DISK_R_JOB))
        self.assertFalse([c for c in self.ran("smartctl") if c[-1] == "/dev/sdg"])

    def test_the_command(self):
        self.assertIn("disks", self.m.answer(["disks", "list"]))
        self.refused(self.m.answer, ["disks", "nuke"])
        self.refused(self.m.answer, ["disks", "list", "x"])
        self.m.read_stdin = lambda: ["not", "a", "dict"]
        self.refused(self.m.answer, ["disks", "format"])


class FormatRefusalTest(Pretend):
    def req(self, kname="sdg", **changes):
        row = self.find(kname)
        return {"disk": self.byid(kname), "serial": row["serial"], "name": "backup", "title": "Backup", **changes}

    def no(self, kname="sdg", **changes):
        why = self.refused(self.m.disk_format, self.m.load_conf(), self.req(kname, **changes))
        self.assertFalse(self.ran("systemd-run"))
        self.assertFalse([c for c in self.ran("mkfs.ext4") if c[1] != "-V"])
        return why

    def test_a_blank_disk_is_queued(self):
        out = self.m.disk_format(self.m.load_conf(), self.req())
        job = self.m.read_job(out["job"])
        self.assertEqual((job["what"], job["kname"], job["drive"]), ("disk-format", "sdg", "backup"))
        self.assertTrue(job["app"].startswith("disk-ata-"))
        self.assertTrue(self.m.JOB_APP.fullmatch(job["app"]))
        self.assertIn("lige nu", self.refused(self.m.disk_format, self.m.load_conf(), self.req(name="other")))

    def test_a_job_that_died_does_not_block_the_disk(self):
        jid = self.m.disk_format(self.m.load_conf(), self.req())["job"]
        self.m.save_job({**self.m.read_job(jid), "t": 0})  # queued long ago and never started
        self.m.disk_format(self.m.load_conf(), self.req())
        self.assertEqual(self.m.read_job(jid)["state"], "failed")
        self.assertIn("ikke slettet", self.m.read_job(jid)["error"])

    def test_two_disks_may_not_get_the_same_name(self):
        self.m.disk_format(self.m.load_conf(), self.req())
        self.assertIn("formatering", self.refused(self.m.disk_format, self.m.load_conf(), self.req("sdb")))

    def test_the_protected_and_the_layered_disks(self):
        for kname, why in (("nvme0n1", self.m.DISK_R_SYSTEM), ("sda", self.m.DISK_R_RESERVE), ("sdc", self.m.DISK_R_LVM),
                           ("sdd", self.m.DISK_R_RAID), ("sde", self.m.DISK_R_ZFS), ("sdf", self.m.DISK_R_LUKS)):
            self.assertEqual(self.no(kname), why, kname)

    def test_holders_open_luks_and_swap(self):
        self.write("root/sys/class/block/sdg/holders/dm-3", "")
        self.assertEqual(self.no(), self.m.DISK_R_LAYER)
        shutil.rmtree(self.t / "root/sys/class/block/sdg/holders")
        self.find("sdg")["children"] = [node("dm-9", "crypt")]
        self.assertEqual(self.no(), self.m.DISK_R_LAYER)
        for part in (node("sdg1", fstype="swap"), node("sdg1", mounts=["[SWAP]"])):
            self.find("sdg")["children"] = [part]
            self.build_dev()
            self.assertEqual(self.no(), self.m.DISK_R_SWAP)
        del self.find("sdg")["children"]
        self.write("root/proc/swaps", "Filename Type Size Used Priority\n/dev/sdg partition 1 0 -2\n")
        self.assertEqual(self.no(), self.m.DISK_R_SWAP)

    def test_mounted(self):
        self.mount("/mnt/something", "sdg")
        self.assertEqual(self.no(), self.m.DISK_R_MOUNTED)
        self.mounts.pop("/mnt/something")
        self.find("sdb1")["mountpoints"] = ["/media/kiosk/USB DATA"]  # only lsblk sees it
        self.assertEqual(self.no("sdb"), self.m.DISK_R_MOUNTED)

    def test_system_folders_and_data_on_another_disk_protect_it(self):
        for target in ("/var", "/var/lib/docker", "/home", "/boot", "/usr"):
            self.mounts = {"/": "nvme0n1p2", target: "sdg"}
            self.assertEqual(self.no(), self.m.DISK_R_SYSTEM, target)
        self.mounts = {"/": "nvme0n1p2", self.m.DATA: "sdg"}
        self.assertEqual(self.no(), self.m.DISK_R_SYSTEM)

    def test_the_zigbee_reserve_and_a_configured_reserve_folder(self):
        self.mount(self.m.ZIGBEE_ROOT, "sdg")
        self.assertEqual(self.no(), self.m.DISK_R_RESERVE)
        self.mounts.pop(self.m.ZIGBEE_ROOT)
        elsewhere = str(self.t / "mnt/big")
        self.mount(elsewhere, "sdg")
        self.config({"reserve": {"homeassistant.service": {"path": elsewhere + "/ha"}}})
        self.assertEqual(self.no(), self.m.DISK_R_RESERVE)

    def test_reserve_disk_that_is_not_mounted_today(self):
        self.mounts.pop(self.m.RESERVE_ROOT)
        self.assertEqual(self.no("sda"), self.m.DISK_R_RESERVE)  # fstab still says whose it is
        (self.t / "root/etc/fstab").write_text(f"UUID={ROOT_FS} / ext4 defaults 0 1\n")
        self.write("units/srv-reserve.mount", f"[Mount]\nWhat=/dev/disk/by-label/reserve\nWhere={self.m.RESERVE_ROOT}\n")
        self.assertEqual(self.no("sda"), self.m.DISK_R_RESERVE)

    def test_every_way_fstab_can_name_a_disk(self):
        self.find("sdg")["children"] = [node("sdg1", fstype="ext4", fsuuid="abcd-1234", label="old", partuuid="pp-11",
                                             partlabel="stuff")]
        self.build_dev()
        by = self.byid("sdg")
        for source in ("UUID=abcd-1234", 'UUID="ABCD-1234"', "LABEL=old", "PARTUUID=pp-11", "PARTLABEL=stuff", "/dev/sdg1",
                       "/dev/sdg", f"/dev/disk/by-id/{by}", f"ID={by}", "/dev/disk/by-uuid/abcd-1234"):
            (self.t / "root/etc/fstab").write_text(f"{source} /mnt/old ext4 noauto 0 0\n")
            self.assertEqual(self.no(), self.m.DISK_R_FSTAB, source)

    def test_in_use_by_a_program_or_a_virtual_machine(self):
        fd = self.t / "root/proc/999999/fd"
        fd.mkdir(parents=True)
        (fd / "3").symlink_to("/dev/sdg")
        self.write("root/proc/999999/comm", "qemu-system-x86\n")
        self.assertEqual(self.no(), self.m.DISK_R_OPEN)
        self.write("root/proc/999999/comm", "smartctl\n")  # the list page looking at it does not count
        self.m.disk_format(self.m.load_conf(), self.req())

    def test_a_shut_down_virtual_machine_owns_its_disk(self):
        self.write("libvirt/win.xml", f"<disk><source dev='/dev/disk/by-id/{self.byid('sdg')}'/></disk>")
        self.assertEqual(self.no(), self.m.DISK_R_VM)

    def test_identity(self):
        self.assertIn("Serienummeret", self.no(serial="BLANK12345"))
        self.assertIn("Serienummeret", self.no(serial=None))
        self.assertIn("Serienummeret", self.no(serial=["BLANK123456"]))
        for wanted in ("../../sdg", "/dev/sdg", "--help", "sdg", None, 7, "ata-nothing", "a" * 200):
            self.assertIn("disk", self.no(disk=wanted).lower(), wanted)
        row = self.find("sdg")
        for serial in ("", "000000000000", "123"):
            row["serial"] = serial
            self.assertEqual(self.no(serial=serial), self.m.DISK_R_SERIAL, serial)
        row["serial"] = self.find("sdc")["serial"]
        self.assertEqual(self.no(), self.m.DISK_R_SERIAL)

    def test_small_write_protected_and_without_a_stable_name(self):
        self.find("sdg")["size"] = 500_000_000
        self.assertEqual(self.no(), self.m.DISK_R_SMALL)
        self.find("sdg").update(size=64 * GB, ro=True)
        self.assertEqual(self.no(), self.m.DISK_R_RO)

    def test_no_system_disk_found_means_no_writing_at_all(self):
        self.mounts.pop("/")
        (self.t / "root/etc/fstab").write_text("")
        self.assertEqual(self.no(), self.m.DISK_R_NOROOT)
        self.assertEqual(self.no("nvme0n1"), self.m.DISK_R_NOROOT)

    def test_a_file_system_across_two_disks(self):
        self.find("sdg").update(fstype="btrfs", uuid="bbbb-2222")
        self.disks.append(disk("sdh", "SECOND12345", "Two", fstype="btrfs", uuid="bbbb-2222"))
        self.build_dev()
        self.assertEqual(self.no(), self.m.DISK_R_DOUBLE)
        self.mount("/mnt/pool", "sdh")  # mounted through the other disk
        self.assertEqual(self.no(), self.m.DISK_R_MOUNTED)

    def test_names_and_places(self):
        for name in ("system", "a", "UPPER", "has space", "../x", "x" * 40, None, "data"):
            why = self.no(name=name)
            self.assertTrue("Navnet" in why or "sted" in why, (name, why))
        self.assertIn("frie plads", self.no(min_free_gb=-1))
        self.assertIn("frie plads", self.no(min_free_gb=True))
        self.assertIn("Navnet på stedet", self.no(title="a\nb"))
        (self.t / "srv/drev/backup").mkdir(parents=True)
        self.write("srv/drev/backup/keep.txt", "x")
        self.assertIn("allerede filer", self.no())

    def test_a_config_that_cannot_be_rewritten_stops_it_before_anything(self):
        (self.t / "etc/machine.json").write_text("{broken")
        self.assertIn("machine.json", self.no())
        self.config({"places": "nope"})
        self.assertIn("liste", self.no())
        self.config({})
        (self.t / "etc/machine.json").chmod(0o666)
        (self.t / "etc/machine.json").write_text('{"places": []}')
        self.assertIn("machine.json", self.no())

    def test_missing_tools(self):
        self.faults = {"mkfs.ext4 -V": (127, "")}
        self.assertIn("mkfs.ext4", self.no())


class FormatJobTest(Pretend):
    MARK = b"OLDDATA!"

    def setUp(self):
        super().setUp()
        with open(self.t / "root/dev/sdg", "r+b") as fh:
            for offset in (0, 1024 * 1024 + 1024, 64 * GB - 4096):
                fh.seek(offset)
                fh.write(self.MARK)

    def queue(self, **changes):
        req = {"disk": self.byid("sdg"), "serial": "BLANK123456", "name": "backup-2", "title": "Backup", "min_free_gb": 7,
               **changes}
        return self.m.disk_format(self.m.load_conf(), req)["job"]

    def run_job(self, jid):
        self.m.run_job(self.m.load_conf(), jid)
        return self.m.read_job(jid)

    def untouched(self):
        with open(self.t / "root/dev/sdg", "rb") as fh:
            for offset in (0, 1024 * 1024 + 1024, 64 * GB - 4096):
                fh.seek(offset)
                if fh.read(8) != self.MARK:
                    return False
        return not [c for c in self.ran("mkfs.ext4") if c[1] != "-V"]

    def test_a_format_queues_the_health_tool_too(self):
        self.m.disk_smart_missing = lambda: True
        with mock.patch.object(self.m.shutil, "which", lambda name, path=None: "/usr/bin/" + name):
            self.assertEqual(self.run_job(self.queue())["state"], "ok")
        self.assertEqual([j["state"] for j in self.m.all_jobs() if j["what"] == "disk-smart"], ["queued"])

    def test_the_whole_way(self):
        job = self.run_job(self.queue())
        self.assertEqual((job["state"], job["error"], job["phase"]), ("ok", None, "adopted"))
        path = self.t / "root/dev/sdg"
        with open(path, "rb") as fh:
            for offset in (0, 1024 * 1024 + 1024, 64 * GB - 4096):
                fh.seek(offset)
                self.assertNotEqual(fh.read(8), self.MARK)
        mkfs = [c for c in self.ran("mkfs.ext4") if c[1] != "-V"][0]
        self.assertTrue(mkfs[-1].startswith("/dev/disk/by-partuuid/"))
        self.assertEqual(mkfs[-2], "--")
        place = self.saved()["places"][1]
        self.assertEqual(place, {"id": "backup-2", "name": "Backup", "path": self.m.DRIVES + "/backup-2", "min_free_gb": 7})
        self.assertEqual(self.saved()["services"], [])  # the rest of the file is kept
        unit = (self.t / "units/srv-drev-backup\\x2d2.mount").read_text()
        self.assertIn(f"What=/dev/disk/by-uuid/{mkfs[mkfs.index('-U') + 1]}\n", unit)
        self.assertIn("Type=ext4\nOptions=nofail,nosuid,nodev\n", unit)
        self.assertEqual(os.stat(self.m.DRIVES + "/backup-2").st_mode & 0o777, 0o755)
        self.assertIn("backup-2", [p["id"] for p in self.m.load_conf()["places"]])
        out = self.listing()
        self.assertEqual(self.row("sdg", out)["format_reason"], self.m.DISK_R_DRIVE)
        self.assertEqual(out["drives"], [{"name": "backup-2", "uuid": mkfs[mkfs.index("-U") + 1], "connected": True,
                                          "mounted": True, "place": True}])

    @unittest.skipUnless(shutil.which("partx", path="/usr/sbin:/usr/bin:/sbin:/bin")
                         and shutil.which("blkid", path="/usr/sbin:/usr/bin:/sbin:/bin"), "needs partx and blkid")
    def test_the_table_is_one_that_linux_itself_reads(self):
        image = self.t / "image"
        image.touch()
        os.truncate(image, 3 * GB)
        disk_guid, part_guid = uuid.uuid4(), uuid.uuid4()
        fd = os.open(image, os.O_RDWR)
        try:
            self.m.disk_write_table(fd, 3 * GB, 512, disk_guid, part_guid)
        finally:
            os.close(fd)
        env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
        probe = subprocess.run(["blkid", "-p", "-o", "export", str(image)], env=env, capture_output=True, text=True, check=True)
        self.assertIn("PTTYPE=gpt", probe.stdout)
        self.assertIn(str(disk_guid), probe.stdout)
        parts = subprocess.run(["partx", "--show", "--noheadings", "-o", "START,END,UUID,TYPE", str(image)], env=env,
                               capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(parts, ["2048", parts[1], str(part_guid), self.m.DISK_LINUX_TYPE])
        self.assertEqual((int(parts[1]) + 1) % 2048, 0)
        self.assertLessEqual(int(parts[1]), 3 * GB // 512 - 34)

    def test_table_checksums_also_with_4k_sectors(self):
        for sector in (512, 4096):
            writes, start, length = self.m.disk_gpt(8 * GB, sector, uuid.uuid4(), uuid.uuid4())
            data = dict(writes)
            entries = data[2 * sector]
            last = 8 * GB // sector - 1
            for offset in (sector, last * sector):
                head = bytearray(data[offset][:92])
                crc = struct.unpack_from("<I", head, 16)[0]
                struct.pack_into("<I", head, 16, 0)
                self.assertEqual(crc, zlib.crc32(bytes(head)), (sector, offset))
                self.assertEqual(struct.unpack_from("<I", head, 88)[0], zlib.crc32(entries))
            self.assertEqual(data[0][510:512], b"\x55\xaa")
            self.assertEqual((start, start % (1024 * 1024), length % (1024 * 1024)), (1024 * 1024, 0, 0))
            self.assertLess(start + length, 8 * GB - len(entries))

    def change_after_claim(self, change):
        real = self.m.disk_claim

        def claim(kname):
            fd = real(kname)
            change()
            return fd

        self.m.disk_claim = claim

    def test_a_disk_that_changes_between_check_and_write(self):
        def mounted():
            self.mount("/mnt/x", "sdg")

        def serial():
            self.find("sdg")["serial"] = "ANOTHER9999"

        def size():
            self.find("sdg")["size"] = 32 * GB

        def fstab():
            (self.t / "root/etc/fstab").write_text("/dev/sdg /mnt/x ext4 defaults 0 0\n")

        def raid():
            self.signatures["sdg"] = ["linux_raid_member"]  # only the bytes on the disk say so

        def unreadable():
            self.faults = {"wipefs --json": (1, "wipefs: error")}

        def renamed():
            for path in (self.t / "root/dev/disk/by-id").iterdir():
                if os.readlink(path).endswith("/sdg"):
                    path.unlink()

        def replaced():
            self.m.disk_same_device = lambda fd, top: False

        original, fstab_text = json.dumps(self.disks), (self.t / "root/etc/fstab").read_text()
        claim = self.m.disk_claim
        for change in (mounted, serial, size, fstab, raid, unreadable, renamed, replaced):
            self.disks, self.faults, self.signatures = json.loads(original), {}, {}
            self.mounts.pop("/mnt/x", None)
            (self.t / "root/etc/fstab").write_text(fstab_text)
            self.build_dev()
            jid = self.queue(name=f"d-{change.__name__}")
            self.change_after_claim(change)
            job = self.run_job(jid)
            self.m.disk_claim, self.m.disk_same_device = claim, lambda fd, top: True
            self.assertEqual(job["state"], "failed", change.__name__)
            self.assertNotEqual(job["phase"], "wiping", change.__name__)
            self.assertNotIn("delvist slettet", job["error"])
            self.assertTrue(self.untouched(), change.__name__)

    def test_a_block_device_check_that_is_not_pretended(self):
        fd = os.open(self.t / "root/dev/sdg", os.O_RDONLY)
        self.addCleanup(os.close, fd)
        self.assertFalse(root_build.load(only=["64_disks.py"]).disk_same_device(fd, {"majmin": "8:96"}))

    def test_the_kernel_says_the_disk_is_busy(self):
        jid = self.queue()
        real = os.open

        def busy(path, flags, *args, **kwargs):
            if flags & os.O_EXCL and str(path).endswith("/dev/sdg"):
                raise OSError(errno.EBUSY, "busy")
            return real(path, flags, *args, **kwargs)

        with mock.patch.object(os, "open", busy):
            job = self.run_job(jid)
        self.assertIn("i brug", job["error"])
        self.assertTrue(self.untouched())

    def test_the_disk_fails_while_writing(self):
        jid = self.queue()
        with mock.patch.object(os, "pwrite", side_effect=OSError(errno.EIO, "I/O error")):
            job = self.run_job(jid)
        self.assertEqual((job["state"], job["phase"]), ("failed", "wiping"))
        self.assertIn("delvist slettet", job["error"])
        self.assertEqual(self.saved()["places"][1:], [])

    def test_the_new_partition_never_shows_up(self):
        self.fake_udev = lambda: None
        job = self.run_job(self.queue())
        self.assertIn("ikke den nye partition", job["error"])
        self.assertIn("delvist slettet", job["error"])

    def test_no_file_system(self):
        self.faults = {"mkfs.ext4 -q": (1, "mkfs.ext4: No space left on device")}
        job = self.run_job(self.queue())
        self.assertIn("No space left", job["error"])
        self.assertIn("delvist slettet", job["error"])
        self.assertFalse(list((self.t / "units").iterdir()))

    def test_formatted_but_the_settings_cannot_be_saved(self):
        jid = self.queue()
        real = self.m.atomic_write

        def full(path, text, mode=0o600):
            if path == self.m.CONFIG:
                raise OSError(errno.ENOSPC, "No space left")
            real(path, text, mode)

        self.m.atomic_write = full
        job = self.run_job(jid)
        self.assertEqual((job["state"], job["phase"]), ("failed", "formatted"))
        self.assertIn("formateret, men", job["error"])
        self.assertNotIn("delvist", job["error"])
        self.assertFalse(list((self.t / "units").iterdir()))
        self.assertNotIn(self.m.DRIVES + "/backup-2", self.mounts)
        self.assertEqual(len(self.saved()["places"]), 1)

    def cut_off(self, phase, **more):
        jid = "20261229-120000-abcdef"
        self.m.save_job({"id": jid, "app": "disk-x", "what": "disk-format", "state": "running", "t": 0, "phase": phase,
                         "drive": "backup", "kname": "sdg", **more})
        self.m.settle_all(self.m.load_conf(), modules_only=True)
        return self.m.read_job(jid)

    def test_power_cut_at_every_step(self):
        self.assertIn("ikke slettet", self.cut_off(None)["error"])
        self.assertIn("delvist slettet", self.cut_off("wiping")["error"])
        self.assertEqual(self.cut_off("adopted")["state"], "ok")
        gone = self.cut_off("formatted", uuid="dead-beef")
        self.assertEqual(gone["state"], "failed")
        self.assertIn("Tag i brug", gone["error"])
        self.find("sdg").update(fstype="ext4", uuid="feed-face")
        done = self.cut_off("formatted", uuid="feed-face", title="Backup", min_free_gb=3)
        self.assertEqual((done["state"], done["error"]), ("ok", None))
        self.assertEqual(self.saved()["places"][1]["id"], "backup")


class AdoptTest(Pretend):
    def adopt(self, **changes):
        req = {"uuid": NTFS_UUID, "name": "usb", "title": "USB-disken", "min_free_gb": 2, **changes}
        return self.m.disk_adopt(self.m.load_conf(), req)

    def nothing_left(self):
        self.assertFalse(list((self.t / "units").iterdir()))
        self.assertFalse((self.t / "srv/drev/usb").exists())
        self.assertEqual(len(self.saved()["places"]), 1)

    def test_a_usb_disk_with_files_keeps_them(self):
        out = self.adopt()
        self.assertEqual(out["place"], {"id": "usb", "name": "USB-disken", "path": self.m.DRIVES + "/usb", "min_free_gb": 2})
        self.assertFalse(out["chowned"])
        self.assertFalse(self.ran("mkfs.ext4") + self.ran("wipefs"))
        unit = (self.t / "units/srv-drev-usb.mount").read_text()
        self.assertIn(f"What=/dev/disk/by-uuid/{NTFS_UUID}\nWhere={self.m.DRIVES}/usb\nType=ntfs3\n", unit)
        self.assertIn(f"Options=nofail,nosuid,nodev,uid=0,gid={os.getgid()},dmask=002,fmask=113,windows_names\n", unit)
        self.assertIn(f"WantedBy=dev-disk-by\\x2duuid-{NTFS_UUID}.device", unit)
        self.assertIn("DefaultDependencies=no", unit)  # start-up never waits for it
        self.assertIn(f"BindsTo=dev-disk-by\\x2duuid-{NTFS_UUID}.device\n", unit)  # pulled out: unmounted
        self.assertLess(self.calls.index(["chattr", "+i", "--", self.m.DRIVES + "/usb"]),
                        self.calls.index(["systemctl", "start", "srv-drev-usb.mount"]))
        self.assertEqual((self.t / "units/srv-drev-usb.mount").stat().st_mode & 0o777, 0o644)
        self.assertEqual((self.t / "etc/machine.json").stat().st_mode & 0o777, 0o644)
        self.assertEqual([c[1] for c in self.ran("systemctl")], ["daemon-reload", "enable", "start"])
        self.assertIn("allerede", self.refused(self.adopt))
        self.assertIn("allerede", self.refused(lambda: self.adopt(name="again")))

    def test_the_top_folder_of_a_foreign_ext4_is_made_safe(self):
        self.find("sdb1")["fstype"] = "ext4"
        folder = self.t / "srv/drev/usb"
        start = self.fake_systemctl

        def mounted_open_to_all(args):
            out = start(args)
            if args[1] == "start":
                folder.chmod(0o777)
                (folder / "theirs.txt").write_text("keep me")
            return out

        self.fake_systemctl = mounted_open_to_all
        self.assertTrue(self.adopt()["chowned"])
        self.assertEqual(folder.stat().st_mode & 0o777, 0o755)
        self.assertEqual((folder / "theirs.txt").read_text(), "keep me")

    def test_what_may_not_be_taken(self):
        for kname, why in (("nvme0n1p2", self.m.DISK_R_SYSTEM), ("sda1", self.m.DISK_R_RESERVE), ("dm-0", self.m.DISK_R_LVM),
                           ("sdc1", self.m.DISK_R_LVM), ("md0", self.m.DISK_R_RAID), ("sdf1", self.m.DISK_R_LUKS)):
            got = self.refused(lambda: self.adopt(uuid=self.find(kname)["uuid"]))
            self.assertIn(got, (why, self.m.DISK_R_LAYER), kname)
        self.nothing_left()

    def test_reasons_for_the_usb_disk(self):
        part = self.find("sdb1")
        for change, why in (({"fstype": "vfat"}, self.m.DISK_R_FSTYPE), ({"fstype": None}, self.m.DISK_R_NOFS),
                            ({"parttype": EFI}, self.m.DISK_R_BOOTPART), ({"ro": True}, self.m.DISK_R_RO),
                            ({"mountpoints": ["/mnt/x"]}, self.m.DISK_R_MOUNTED)):
            keep = dict(part)
            part.update(change)
            self.assertEqual(self.refused(self.adopt), why, change)
            part.clear()
            part.update(keep)
        self.write("root/etc/fstab", f"UUID={NTFS_UUID} /mnt/usb ntfs3 noauto 0 0\n")
        self.assertEqual(self.refused(self.adopt), self.m.DISK_R_FSTAB)
        self.nothing_left()

    def test_a_cloned_disk_cannot_pretend_to_be_another(self):
        self.find("sdb1")["uuid"] = RESERVE_FS
        self.assertIn("samme UUID", self.refused(lambda: self.adopt(uuid=RESERVE_FS)))
        self.nothing_left()

    def test_bad_input(self):
        for changes in ({"uuid": "x\nWhat=/dev/sda"}, {"uuid": "../.."}, {"uuid": None}, {"name": "../etc"},
                        {"name": "system"}, {"name": None}, {"title": "a\x00b"}, {"title": "x" * 41},
                        {"min_free_gb": "5"}, {"uuid": "ffff-ffff"}):
            self.refused(lambda: self.adopt(**changes))
        self.nothing_left()

    def test_the_desktop_mounted_it_first(self):
        self.mount("/media/kiosk/USB DATA", "sdb1")
        self.adopt()
        self.assertEqual(self.ran("umount"), [["umount", "--", "/media/kiosk/USB DATA"]])

    def test_and_something_is_using_it_there(self):
        self.mount("/media/kiosk/USB DATA", "sdb1")
        self.faults = {"umount": (32, "target is busy")}
        self.assertIn("i brug", self.refused(self.adopt))
        self.nothing_left()

    def test_every_failure_leaves_nothing_behind(self):
        for fail, text in (({"systemctl daemon-reload": (1, "no")}, "no"), ({"systemctl enable": (127, "")}, "systemctl"),
                           ({"systemctl start": (1, "wrong fs type")}, "wrong fs type"), ({"systemctl start": (124, "slow")}, "slow")):
            self.faults = fail
            self.assertIn(text, self.refused(self.adopt))
            self.nothing_left()

    def test_a_drive_that_will_not_let_go_keeps_its_unit(self):
        real, start = self.m.atomic_write, self.fake_systemctl

        def full(path, text, mode=0o600):
            if path == self.m.CONFIG:
                raise OSError(errno.ENOSPC, "full")
            real(path, text, mode)

        self.m.atomic_write = full
        self.fake_systemctl = lambda args: (1, "busy") if args[1] == "stop" else start(args)
        self.assertIn("fuld", self.refused(self.adopt))
        self.assertTrue((self.t / "units/srv-drev-usb.mount").exists())
        self.assertFalse(self.listing()["drives"][0]["place"])

    def test_said_started_but_not_mounted(self):
        self.fake_systemctl = lambda args: (0, "")
        self.assertIn("ikke monteret", self.refused(self.adopt))
        self.nothing_left()

    def test_full_system_disk(self):
        real = self.m.atomic_write
        for target in ("units", "etc"):
            def full(path, text, mode=0o600, target=target):
                if f"/{target}/" in path:
                    pathlib.Path(os.path.dirname(path), f".{os.path.basename(path)}.{os.getpid()}.tmp").write_text("half")
                    raise OSError(errno.ENOSPC, "No space left on device")
                real(path, text, mode)

            self.m.atomic_write = full
            self.assertIn("fuld", self.refused(self.adopt))
            self.nothing_left()
            self.assertFalse(list((self.t / "etc").glob(".*tmp")))

    def test_something_else_already_mounted_there_is_left_alone(self):
        (self.t / "srv/drev/usb").mkdir(parents=True)
        self.mount(self.m.DRIVES + "/usb", "sdg")
        self.assertIn("allerede monteret", self.refused(self.adopt))
        self.assertIn(self.m.DRIVES + "/usb", self.mounts)
        self.assertFalse(self.ran("systemctl"))

    def test_a_try_cut_off_halfway_can_be_finished(self):
        conf = self.m.load_conf()
        self.m.disk_mountpoint("usb")
        self.write("units/srv-drev-usb.mount", self.m.disk_unit_text("usb", NTFS_UUID, "ntfs3"))
        self.mount(self.m.DRIVES + "/usb", "sdb1")
        out = self.listing()
        self.assertEqual(out["drives"], [{"name": "usb", "uuid": NTFS_UUID, "connected": True, "mounted": True, "place": False}])
        self.assertTrue(self.row("sdb", out)["parts"][0]["adoptable"])
        self.assertEqual(self.m.disk_format_reason(conf, self.m.disk_snapshot(conf), {}, "sdb"), self.m.DISK_R_DRIVE)
        self.calls.clear()
        self.adopt()
        self.assertEqual(self.saved()["places"][1]["id"], "usb")
        self.assertFalse(self.ran("chattr", "+i"))  # that would have hit the mounted drive itself

    def test_finished_under_another_name(self):
        self.write("units/srv-drev-usb.mount", self.m.disk_unit_text("usb", NTFS_UUID, "ntfs3"))
        self.adopt(name="photos")
        self.assertEqual(sorted(p.name for p in (self.t / "units").glob("*.mount")), ["srv-drev-photos.mount"])

    def test_a_unit_that_is_not_ours_is_never_replaced(self):
        self.write("units/srv-drev-usb.mount", "[Mount]\nWhat=server:/x\nWhere=/srv/drev/usb\n")
        self.assertIn("andet drev", self.refused(self.adopt))
        self.assertIn("server:/x", (self.t / "units/srv-drev-usb.mount").read_text())


class SharingGroupTest(Pretend):
    """NTFS and exFAT have no rights per folder, so the whole drive is mounted for the group kw-share."""

    def adopt(self, **changes):
        req = {"uuid": NTFS_UUID, "name": "usb", "title": "USB-disken", "min_free_gb": 2, **changes}
        return self.m.disk_adopt(self.m.load_conf(), req)

    def options(self):
        unit = (self.t / "units/srv-drev-usb.mount").read_text()
        return next(line for line in unit.splitlines() if line.startswith("Options="))

    def test_the_group_is_made_first_and_the_drive_is_a_place(self):
        for kind, extra in (("ntfs", ",windows_names"), ("exfat", "")):
            self.find("sdb1")["fstype"] = kind
            self.calls.clear()
            self.adopt()
            self.assertEqual(self.options(), f"Options=nofail,nosuid,nodev,uid=0,gid={os.getgid()},dmask=002,fmask=113{extra}")
            self.assertLess(self.calls.index(["groupadd", "--system", "--", "kw-share"]),
                            self.calls.index(["systemctl", "start", "srv-drev-usb.mount"]))
            conf = self.m.load_conf()
            self.assertEqual(([p["id"] for p in conf["places"]], conf["bad_places"]), (["system", "data", "usb"], []))
            self.m.disk_release(conf, {"name": "usb"})

    def test_ext4_needs_neither_group_nor_options(self):
        self.find("sdb1")["fstype"] = "ext4"
        self.adopt()
        self.assertEqual(self.options(), "Options=nofail,nosuid,nodev")
        self.assertFalse(self.ran("groupadd"))

    def test_without_the_group_nothing_is_touched(self):
        self.faults["groupadd"] = (1, "groupadd: cannot lock /etc/group")
        self.m.grp = types.SimpleNamespace(getgrnam=mock.Mock(side_effect=KeyError("kw-share")))
        self.find("sdb1")["mountpoints"] = ["/media/john/USB DATA"]
        self.mount("/media/john/USB DATA", "sdb1")
        self.assertIn("Gruppen", self.refused(self.adopt))
        self.assertFalse(self.ran("umount"))
        self.assertFalse(list((self.t / "units").iterdir()))

    def test_only_that_group_on_such_a_drive_may_write(self):
        self.adopt()
        drive = self.m.DRIVES + "/usb"
        inside = drive + "/Film"
        os.mkdir(inside)
        os.chmod(inside, 0o775)
        self.assertIsNone(self.m.place_error(drive, []))
        self.assertIsNone(self.m.place_error(inside, []))
        self.assertTrue(self.m.root_only_path(inside))
        os.chmod(drive, 0o777)  # anybody at all
        self.assertIn("andre end root", self.m.place_error(drive, []))
        self.assertFalse(self.m.root_only_path(inside))
        os.chmod(drive, 0o775)
        other = types.SimpleNamespace(gr_gid=os.getgid() + 1)
        with mock.patch.object(self.m.grp, "getgrnam", lambda name: other):
            self.assertIn("andre end root", self.m.place_error(drive, []))
        (self.t / "mounts").write_text(f"/dev/sdb1 {drive} ext4 rw 0 0\n")  # a whole drive that is shared
        self.assertIsNone(self.m.place_error(drive, []))
        self.assertTrue(self.m.root_only_path(inside))
        (self.t / "mounts").write_text("/dev/sda1 / ext4 rw 0 0\n")  # the drive is not there: a folder on the system disk
        self.assertIn("andre end root", self.m.place_error(drive, []))
        self.assertFalse(self.m.root_only_path(inside))

    def test_shared_and_own_folders_are_not_counted_as_apps(self):
        place = self.t / "srv/kiosk-apps"
        for name in ("delt", "filer", "vm", "plex"):
            (place / name).mkdir(exist_ok=True)
            (place / name / "a.bin").write_bytes(b"x" * 8192)
        self.write("etc/apps/plex.json", json.dumps({"id": "plex", "name": "Plex"}))
        (place / "Ferie").mkdir()
        (place / "Ferie/a.bin").write_bytes(b"x" * 8192)
        sizes, complete = self.m.disk_measure(str(place), self.m.time.monotonic() + 30)
        self.assertTrue(complete)
        self.assertEqual(sorted(sizes), ["apps", "files", "folders", "vms"])
        self.assertGreater(sizes["files"], sizes["apps"])


class HealthToolTest(Pretend):
    """smartmontools is fetched only after a click that takes a drive into use or formats one, in a job of its own."""

    def setUp(self):
        super().setUp()
        self.missing = True
        self.m.disk_smart_missing = lambda: self.missing
        which = mock.patch.object(self.m.shutil, "which", lambda name, path=None: "/usr/bin/" + name)
        which.start()
        self.addCleanup(which.stop)

    def jobs(self):
        return [j for j in self.m.all_jobs() if j["what"] == "disk-smart"]

    def adopt(self):
        return self.m.disk_adopt(self.m.load_conf(), {"uuid": NTFS_UUID, "name": "usb", "title": "USB"})

    def run_job(self):
        jid = self.m.queue_job(self.m.load_conf(), "disk-smart", "disk-smart")["job"]
        self.m.run_job(self.m.load_conf(), jid)
        return self.m.read_job(jid)

    def apt(self):
        return [c[c.index("DPkg::Lock::Timeout=300") + 1:] for c in self.calls if "apt-get" in c]

    def test_taking_a_drive_into_use_queues_it(self):
        self.adopt()
        self.assertEqual([(j["app"], j["state"]) for j in self.jobs()], [("disk-smart", "queued")])
        self.assertTrue(self.ran("systemd-run"))
        self.assertFalse(self.apt())  # the job installs, not the click itself
        self.assertEqual(self.m.disk_busy(), {})  # and it keeps no disk busy

    def test_not_when_it_is_there_and_a_job_that_cannot_start_fails_nothing(self):
        self.missing = False
        self.adopt()
        self.assertEqual(self.jobs(), [])
        self.m.disk_release(self.m.load_conf(), {"name": "usb"})
        self.missing = True
        self.faults["systemd-run"] = (1, "no")
        self.assertEqual(self.adopt()["place"]["id"], "usb")
        self.assertEqual([j["state"] for j in self.jobs()], ["failed"])

    def test_looking_at_the_page_installs_nothing(self):
        self.listing()
        self.assertEqual(self.jobs(), [])
        self.assertFalse(self.apt())

    def test_the_job(self):
        def fake(args, timeout=20, merge=True, log=None):
            done = self.fake_run(args, timeout, merge, log)
            if args[-1] == "smartmontools" and "-y" in args:
                self.missing = False
            return done

        self.m.run = fake
        job = self.run_job()
        self.assertEqual((job["state"], job["error"]), ("ok", None))
        install = ["install", "--no-install-recommends", "--no-remove", "smartmontools"]
        self.assertEqual(self.apt(), [["-s", *install], ["-y", *install]])
        self.assertTrue(all(c[:3] == ["env", "DEBIAN_FRONTEND=noninteractive", "NEEDRESTART_SUSPEND=1"]
                            for c in self.calls if "apt-get" in c))
        self.assertTrue(self.ran("systemctl", "disable", "--now", "smartmontools.service"))

    def test_nothing_is_removed_for_it(self):
        self.faults["env"] = (0, "Remv mail-server [1.0]\nInst smartmontools (7.4)\n")
        job = self.run_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("fjerne andre programmer", job["error"])
        self.assertFalse([c for c in self.apt() if "-y" in c])

    def test_apt_that_fails_says_why(self):
        self.faults["env"] = (100, "E: Unable to locate package smartmontools")
        job = self.run_job()
        self.assertEqual(job["state"], "failed")
        self.assertIn("Unable to locate", job["error"])
        self.assertIn(["update"], self.apt())  # the package lists were fetched before giving up

    def test_a_job_a_power_cut_stopped(self):
        jid = self.m.queue_job(self.m.load_conf(), "disk-smart", "disk-smart")["job"]
        job = self.m.read_job(jid)
        job["state"] = "running"
        self.m.save_job(job)
        self.m.settle_app(self.m.load_conf(), "disk-smart", False)
        job = self.m.read_job(jid)
        self.assertEqual(job["state"], "failed")
        self.assertNotIn("rullet tilbage", job["error"])
        self.assertIn("næste gang", job["error"])


class ReleaseTest(Pretend):
    def setUp(self):
        super().setUp()
        self.m.disk_adopt(self.m.load_conf(), {"uuid": NTFS_UUID, "name": "usb", "title": "USB"})
        self.path = self.m.DRIVES + "/usb"
        self.calls.clear()

    def release(self, name="usb"):
        return self.m.disk_release(self.m.load_conf(), {"name": name})

    def still_there(self):
        self.assertEqual(self.saved()["places"][-1]["id"], "usb")
        self.assertIn(self.path, self.mounts)
        self.assertTrue((self.t / "units/srv-drev-usb.mount").exists())

    def test_released(self):
        self.assertEqual(self.release(), {})
        self.assertEqual([p["id"] for p in self.saved()["places"]], ["data"])
        self.assertNotIn(self.path, self.mounts)
        self.assertFalse(list((self.t / "units").iterdir()))
        self.assertFalse(os.path.exists(self.path))
        self.assertTrue(self.ran("chattr", "-i"))
        self.assertFalse(self.ran("mkfs.ext4"))
        self.assertIn("findes ikke", self.refused(self.release))

    def test_what_starts_the_apps_again_goes_with_the_last_drive(self):
        back = self.t / "units/kiosk-warden-drive@.service"
        self.assertIn("disks back %i\n", back.read_text())
        unit = next((self.t / "units").glob("*.mount")).read_text()
        self.assertIn("Wants=kiosk-warden-drive@usb.service\n", unit)
        self.assertRegex(unit, r"Before=.*docker\.service libvirt-guests\.service kiosk-warden-drive@usb\.service\n")
        seen = []
        self.m.DRIVE_BACK[:] = [lambda conf, path: 1 / 0, lambda conf, path: seen.append(path)]
        with mock.patch("sys.stderr"):
            self.m.disk_command(self.m.load_conf(), ["disks", "back", "usb"])
        self.assertEqual(seen, [self.path])
        for name in ("../usb", "-x", "", "system", "findes-ikke"):
            with self.assertRaises(self.m.Refused):
                self.m.disk_command(self.m.load_conf(), ["disks", "back", name])
        self.release()
        self.assertFalse(back.exists())

    def test_a_drive_that_is_taken_out_is_let_go(self):
        gone = self.t / "units/kiosk-warden-drive-gone-usb.service"
        text = gone.read_text()
        self.assertRegex(text, r"BindsTo=(dev-disk-by\\x2duuid-\S+\.device)\nAfter=\1\n")
        self.assertIn("disks gone usb\n", text)
        self.assertIn("kiosk-warden-drive-gone-usb.service", next((self.t / "units").glob("*.mount")).read_text())
        info, block = self.t / "mountinfo", self.t / "block"
        info.write_text(f"30 1 8:17 / {self.path} rw,nosuid shared:1 - ext4 /dev/sdb1 rw\n")
        (block / "sdb1").mkdir(parents=True)
        self.m.DISK_MOUNTINFO, self.m.DISK_BLOCK = str(info), str(block)
        seen = []
        self.m.DRIVE_GONE[:] = [lambda conf, path: 1 / 0, lambda conf, path: seen.append(path)]
        go = lambda: self.m.disk_command(self.m.load_conf(), ["disks", "gone", "usb"])
        go()  # a shutdown or a release: the disk is there, and nothing is touched
        self.assertEqual((seen, self.ran("umount", "--lazy")), ([], self.ran("no-such")))
        (block / "sdb1").rmdir()
        with mock.patch("sys.stderr"):
            go()
        self.assertEqual(seen, [self.path])
        self.assertTrue(self.ran("umount", "--lazy"))
        self.release()
        self.assertFalse(gone.exists())

    def test_still_used(self):
        cases = [("etc/apps/plex.json", json.dumps({"id": "plex", "name": "Plex", "folders": [{"host": self.path + "/film"}]}),
                  "Plex"),
                 ("samba/kiosk-warden.conf", f"[film]\n   path = {self.path}/film\n", "kiosk-warden.conf"),
                 ("libvirt/kw-win.xml", f"<source file='{self.path}/vm/win.qcow2'/>", "kw-win.xml"),
                 ("state/stacks/jellyfin.json", json.dumps({"place": "usb", "name": "Jellyfin"}), "appen Jellyfin"),
                 ("state/shares.json", json.dumps({"shares": {"film": {"name": "Film", "place": "usb"}, "x": {"name": "Andet", "place": "data"}}}),
                  "den delte mappe Film")]
        for rel, text, name in cases:
            path = self.write(rel, text)
            self.assertIn(name, self.refused(self.release), rel)
            self.still_there()
            path.unlink()
        self.docker = (0, json.dumps([{"Name": "/tv", "Mounts": [{"Source": self.path + "/tv", "Destination": "/tv"}]}]))
        self.assertIn("containeren tv", self.refused(self.release))
        self.still_there()
        self.docker = (1, "Cannot connect to the Docker daemon")
        self.assertIn("Docker svarer ikke", self.refused(self.release))
        self.still_there()

    def test_a_similar_name_is_not_use(self):
        self.write("samba/kiosk-warden.conf", f"path = {self.path}2/film\n")
        self.release()

    def test_busy(self):
        self.faults = {"systemctl stop": (1, "target is busy")}
        self.assertIn("i brug", self.refused(self.release))
        self.still_there()

    def test_full_system_disk_releases_nothing(self):
        with mock.patch.object(self.m, "atomic_write", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertIn("fuld", self.refused(self.release))
        self.assertIn(["systemctl", "start", "--no-block", "srv-drev-usb.mount"], self.calls)
        self.assertEqual(self.saved()["places"][-1]["id"], "usb")

    def test_pulled_out_first(self):
        self.disks = [d for d in self.disks if d["kname"] != "sdb"]
        self.mounts.pop(self.path)
        out = self.listing()
        self.assertEqual(out["drives"][0]["connected"], False)
        self.assertEqual(out["bad_places"][0]["id"], "usb")
        self.release()
        self.assertEqual([p["id"] for p in self.saved()["places"]], ["data"])

    def test_what_is_not_ours_stays(self):
        self.refused(self.release, "data")
        self.refused(self.release, "system")
        self.refused(self.release, "../x")
        self.config({"places": [{"id": "hand", "name": "Hand", "path": self.m.DRIVES + "/hand"}]})
        self.mount(self.m.DRIVES + "/hand", "sdg")
        self.assertIn("i hånden", self.refused(self.release, "hand"))
        self.mounts.pop(self.m.DRIVES + "/hand")
        self.release("hand")  # only a row that leads nowhere
        self.assertEqual(self.saved()["places"], [])


class WebTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        patcher = mock.patch.object(api_disks.machine, "helper",
                                    lambda args, data=None, timeout=60: self.sent.append((args, data)) or {"ok": True})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_shapes(self):
        self.assertEqual(api_disks.get_list({})[1], 200)
        self.assertEqual(api_disks.adopt({"uuid": NTFS_UUID, "name": "usb", "do": "disks"})[1], 200)
        self.assertEqual(self.sent[-1], (["disks", "adopt"], {"name": "usb", "title": "usb", "min_free_gb": 5,
                                                              "uuid": NTFS_UUID}))
        self.assertEqual(api_disks.release({"name": "usb"})[1], 200)
        self.assertEqual(api_disks.format_disk({"name": "usb", "disk": "ata-X_1", "serial": " AB12 "})[1], 200)
        self.assertEqual(self.sent[-1][1]["serial"], "AB12")
        self.assertEqual(self.sent[-1][0], ["disks", "format"])  # the serial is never an argument

    def test_refused_before_the_helper(self):
        bad = [(api_disks.adopt, {"name": "usb"}), (api_disks.adopt, {"name": "usb", "uuid": "a b"}),
               (api_disks.adopt, {"name": ["usb"], "uuid": NTFS_UUID}), (api_disks.release, {"name": "../x"}),
               (api_disks.release, {}), (api_disks.format_disk, {"name": "usb", "disk": "ata-X", "serial": ""}),
               (api_disks.format_disk, {"name": "usb", "disk": "/dev/sda", "serial": "1"}),
               (api_disks.format_disk, {"name": "usb", "disk": "ata-X", "serial": "1", "min_free_gb": "1"}),
               (api_disks.format_disk, {"name": "usb", "disk": "ata-X", "serial": "1", "title": "x\ny"})]
        for func, req in bad:
            payload, status = func(req)
            self.assertEqual((status, payload["ok"]), (400, False), req)
        self.assertFalse(self.sent)

    def test_collected_with_the_others(self):
        self.assertNotIn("api_disks", api_areas.BROKEN)
        self.assertIs(api_areas.GET["/api/disks/list"], api_disks.get_list)
        for verb in ("adopt", "release", "format"):
            self.assertIn(("disks", verb), api_areas.ACTIONS)

    def test_every_text_has_english(self):
        """Each Danish text of the helper module is covered, whole or (with names filled in) piece by piece. Texts of the
        jobs, which other pages list too, are in the shared dictionary."""
        tree = ast.parse((ROOT / "rootsrc/64_disks.py").read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.Module)) and n.body
                and isinstance(n.body[0], ast.Expr)}
        missing = []
        for found in ast.walk(tree):
            if not isinstance(found, ast.Constant) or not isinstance(found.value, str) or id(found) in docs:
                continue
            text = found.value
            if len(text.split()) < 2 or not (text.strip()[:1].isupper() or any(c in text for c in "æøå")) \
                    or text.startswith(("#", "[", "\n", "Options=", "Kiosk", "Description")):
                continue
            rest = text
            for key in sorted({**ui_base.EN, **api_areas.EN, **api_disks.EN}, key=len, reverse=True):
                rest = rest.replace(key, "")
            if any(len(word) > 2 for word in rest.replace("{", " ").split() if word.strip(" .,:()")):
                missing.append((text, rest))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
