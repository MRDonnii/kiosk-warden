"""Optional packages (apt simulated first, nothing opens early) and the memory budget that keeps the standby's room."""
import json
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fake_apps import AppsCase  # noqa: E402


class FeatureCase(AppsCase):
    def setUp(self):
        super().setUp()
        self.order = []
        self.simulation = "Inst samba (2:4.23 Ubuntu [amd64])\nConf samba (2:4.23)\n"
        self.fails = False
        self.host.hook["apt-get"] = self.apt
        self.host.hook["dpkg "] = lambda args: self.order.append(" ".join(args))
        self.host.hook["systemctl mask"] = self.host.hook["systemctl unmask"] = self.host.hook["systemctl enable"] = \
            self.host.hook["systemctl disable"] = lambda args: self.order.append(" ".join(args))

    def apt(self, args):
        state = self.host.load()
        if "-s" in args:
            state["replies"]["apt-get -s"] = [0, self.simulation]
            state["replies"].pop("apt-get -o", None)
        elif "install" in args:
            self.order.append("install " + " ".join(args[args.index("--") + 1:]))
            if self.fails:
                state["replies"]["apt-get -o"] = [100, "E: something broke"]
            else:
                state["replies"].pop("apt-get -o", None)
                state["packages"] = sorted(set(state["packages"]) | set(args[args.index("--") + 1:]))
        self.host.save(state)

    def feature(self, fid, expect="ok"):
        job = self.job(self.cmd("feature", "install", fid))
        self.assertEqual(job["state"], expect, job.get("error"))
        return job

    def installed(self):
        return {f["id"]: f["installed"] for f in self.cmd("feature", "list")["features"]}

    def units(self):
        return self.host.load()["units"]

    def before(self, first, then):
        a = next(i for i, x in enumerate(self.order) if x.startswith(first))
        b = next(i for i, x in enumerate(self.order) if x.startswith(then))
        self.assertLess(a, b, self.order)


class Feature(FeatureCase):
    def test_list(self):
        self.assertEqual(self.installed(), {"compose": True, "shares": False, "vms": False})
        self.host.set(replies={"compose version": [1, "no"]})
        self.assertFalse(self.installed()["compose"])

    def test_sharing_is_installed_closed(self):
        self.feature("shares")
        self.before("systemctl mask", "install ")
        self.assertIn("samba-vfs-modules", next(x for x in self.order if x.startswith("install ")))
        for unit in ("smbd.service", "nmbd.service", "wsdd-server.service", "wsdd.service", "samba-ad-dc.service"):
            self.assertEqual(self.units()[unit]["UnitFileState"], "masked", unit)
        self.assertEqual(self.host.calls("systemctl enable") + self.host.calls("systemctl start"), [])
        self.assertTrue(self.installed()["shares"])
        self.assertIn("allerede", self.refused("feature", "install", "shares"))

    def test_a_service_that_already_runs_is_left_alone(self):
        self.host.set(units={"smbd.service": {"ActiveState": "active", "UnitFileState": "enabled"}})
        self.feature("shares")
        self.assertEqual(self.units()["smbd.service"]["UnitFileState"], "enabled")
        self.assertEqual(self.units()["nmbd.service"]["UnitFileState"], "masked")

    def test_libvirt_never_starts_its_own_network(self):
        link = pathlib.Path(self.m.FEATURE_NET_AUTOSTART)
        self.host.hook["apt-get"] = lambda args: (self.apt(args), "install" in args and "-s" not in args and link.write_text("x"))
        real = self.host.systemctl

        def systemctl(state, args):
            if args[0] in ("unmask", "enable"):
                self.assertFalse(link.exists(), "libvirt may start while its network would too")
            return real(state, args)

        self.host.systemctl = systemctl
        self.feature("vms")
        self.assertFalse(link.exists())
        self.assertEqual(self.units()["libvirtd.service"]["UnitFileState"], "enabled")
        self.assertTrue(self.host.calls("virsh -c qemu:///system net-autostart default --disable"))
        self.assertTrue(self.installed()["vms"])

    def test_a_libvirt_somebody_already_uses_keeps_its_network(self):
        link = pathlib.Path(self.m.FEATURE_NET_AUTOSTART)
        link.write_text("x")
        self.host.set(units={"libvirtd.service": {"ActiveState": "active", "UnitFileState": "enabled"}},
                      packages=["libvirt-daemon-system"])
        self.feature("vms")
        self.assertTrue(link.exists())
        self.assertEqual(self.host.calls("virsh"), [])

    def test_apt_runs_without_questions_or_restarts(self):
        self.feature("shares")
        envs = [env for args, env in self.sub.envs if args[0] in ("apt-get", "dpkg")]
        self.assertTrue(envs)
        for env in envs:
            self.assertEqual((env["DEBIAN_FRONTEND"], env["NEEDRESTART_SUSPEND"], env["NEEDRESTART_MODE"]), ("noninteractive", "1", "l"))
        for call in self.host.calls("apt-get -o"):
            if "install" in call:
                self.assertIn("--no-remove", call)

    def test_nothing_is_removed_downgraded_or_restarted(self):
        for simulation, word in (("Remv unbound [1.0]\n", "fjerne"), ("Inst libfoo [2.0] (1.0 Ubuntu)\n", "nedgradere"),
                                 ("Inst docker.io [29.1] (29.2 Ubuntu)\n", "docker.io"), ("Inst unbound:amd64 [1.0] (1.1 U)\n", "unbound"),
                                 ("Purg samba [1]\n", "fjerne")):
            with self.subTest(simulation=simulation):
                self.simulation = simulation
                self.assertIn(word, self.feature("shares", expect="failed")["error"])
                self.assertFalse([x for x in self.order if x.startswith("install ")])
                self.assertFalse(self.installed()["shares"])

    def test_a_failed_install_is_not_installed_and_can_be_tried_again(self):
        self.fails = True
        self.feature("shares", expect="failed")
        self.assertFalse(self.installed()["shares"])
        self.assertEqual(self.units()["smbd.service"]["UnitFileState"], "masked")
        self.fails = False
        self.feature("shares")
        self.assertTrue(self.installed()["shares"])

    def test_power_cut_in_the_middle_of_apt(self):
        reply = self.cmd("feature", "install", "vms")
        child = os.fork()
        if not child:
            try:
                self.host.hook["apt-get"] = lambda args: "install" in args and "-s" not in args and os._exit(9)
                self.m.run_job(self.m.load_conf(), reply["job"])
            finally:
                os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        self.m.settle_all(self.m.load_conf())
        self.assertEqual(self.units()["libvirtd.service"]["UnitFileState"], "masked")
        self.assertFalse(self.installed()["vms"])
        self.assertTrue(next(f for f in self.cmd("feature", "list")["features"] if f["id"] == "vms")["partial"])
        self.host.set(replies={"dpkg --audit": [0, "The following packages are only half configured"]})
        self.feature("vms")
        self.assertTrue(self.host.calls("dpkg --force-confdef --force-confold --configure -a"))
        self.assertEqual(self.units()["libvirtd.service"]["UnitFileState"], "enabled")
        self.assertTrue(self.installed()["vms"])

    def test_no_room_and_unknown_names(self):
        self.m.free_gb = lambda path: 0.1
        self.assertIn("plads", self.refused("feature", "install", "vms"))
        for args in (["feature", "install", "x"], ["feature", "install"], ["feature", "remove", "vms"], ["feature"]):
            with self.subTest(args=args):
                self.refused(*args)


class BudgetCase(AppsCase):
    def setUp(self):
        super().setUp()
        self.memory(32000, 20000)
        self.m.BUDGET_STOP_SECONDS = 0.2
        self.vms = {}
        self.stubborn = set()
        self.host.hook["virsh"] = self.virsh
        self.sync()

    def sync(self):
        state = self.host.load()
        state["replies"] = {k: v for k, v in state["replies"].items() if not k.startswith(("virsh", "qemu:///system"))}
        state["replies"]["qemu:///system list --name"] = [0, "\n".join(self.vms) + "\nother-vm\n"]
        for name, mb in self.vms.items():
            state["replies"][f"qemu:///system dominfo {name}"] = [0, f"Id: 1\nMax memory:     {mb * 1024} KiB\n"]
        self.host.save(state)

    def virsh(self, args):
        verb, name = args[3], args[-1]
        if verb == "destroy" or verb == "shutdown" and name not in self.stubborn:
            self.vms.pop(name, None)
            self.sync()

    def vm(self, name, mb, rss, pid):
        self.vms[name] = mb
        folder = self.t / "proc" / str(pid)
        folder.mkdir()
        (folder / "cmdline").write_text(f"qemu-system-x86_64\0-name\0guest={name},debug-threads=on\0")
        (folder / "status").write_text(f"Name: qemu\nVmRSS:\t{rss * 1024} kB\n")
        self.sync()

    def standby(self, running=True, held=4000):
        self.config(standby_services=[{"unit": "ha-reserve.service", "name": "Home Assistant", "order": 1}])
        self.host.set(units={"ha-reserve.service": {"LoadState": "loaded", "ActiveState": "active" if running else "inactive"}})
        real = self.host.systemctl

        def systemctl(state, args):
            if args[0] == "show" and "--property=MemoryCurrent" in args:
                return 0, f"MemoryCurrent={held * 1024 * 1024 if running else '[not set]'}\n"
            return real(state, args)

        self.host.systemctl = systemctl

    def shut(self):
        return [c[-1] for c in self.host.calls("virsh -c qemu:///system shutdown")]


class Budget(BudgetCase):
    def test_without_a_standby_nothing_is_set_aside(self):
        row = self.cmd("budget")
        self.assertEqual((row["total_mb"], row["reserve_mb"], row["system_mb"], row["free_mb"]), (32000, 0, 12000, 20000))

    def test_the_standbys_room_counts_whether_it_runs_or_not(self):
        self.standby(running=False)
        row = self.cmd("budget")
        self.assertEqual((row["reserve_mb"], row["free_mb"]), (12288, 32000 - 12000 - 12288))
        self.standby(running=True, held=4000)
        self.memory(32000, 16000)  # the standby now holds 4000 of what is used
        row = self.cmd("budget")
        self.assertEqual((row["system_mb"], row["free_mb"]), (12000, 32000 - 12000 - 12288))

    def test_the_number_in_machine_json_wins(self):
        self.config(reserve_memory_mb=2048)
        self.assertEqual(self.cmd("budget")["reserve_mb"], 2048)
        for bad in (-1, "x", True, 1.5):
            self.config(reserve_memory_mb=bad)
            self.assertEqual(self.cmd("budget")["reserve_mb"], 0)

    def test_apps_and_machines_are_counted(self):
        self.install()
        cid = self.containers()[0]["Id"]
        folder = self.t / "cg" / "system.slice" / f"docker-{cid}.scope"
        folder.mkdir(parents=True)
        (folder / "memory.current").write_text(str(600 * 1024 * 1024))
        (folder / "memory.stat").write_text(f"anon 1\ninactive_file {100 * 1024 * 1024}\n")
        self.vm("kw-a", 4096, 1000, 111)
        row = self.cmd("budget")
        self.assertEqual((row["apps_mb"], row["vms_mb"]), (500, 4096))
        self.assertEqual(row["system_mb"], 12000 - 500 - 1000)
        self.assertEqual(row["free_mb"], 32000 - (12000 - 1500) - 500 - 4096)

    def test_budget_check(self):
        self.standby(running=False)
        conf = self.m.load_conf()
        free = self.cmd("budget")["free_mb"]
        self.m.budget_check(conf, free)
        with self.assertRaises(self.m.Refused) as caught:
            self.m.budget_check(conf, free + 1)
        self.assertIn("Reservens plads", str(caught.exception))
        for bad in (0, -5, "8", None, 1.5):
            with self.assertRaises(self.m.Refused):
                self.m.budget_check(conf, bad)
        with self.m.budget_hold(conf, 100) as row:
            self.assertEqual(row["free_mb"], free)

    def test_unreadable_memory_starts_nothing(self):
        (self.t / "meminfo").write_text("")
        with self.assertRaises(self.m.Refused):
            self.m.budget_check(self.m.load_conf(), 1)


class MakeRoom(BudgetCase):
    def make_room(self):
        self.m.run_hooks(self.m.BEFORE_TAKEOVER, self.m.load_conf(), None)

    def test_it_is_hooked_in(self):
        self.assertIn(self.m.budget_make_room, self.m.BEFORE_TAKEOVER)

    def test_with_room_enough_no_machine_is_touched(self):
        self.standby(running=False)
        self.vm("kw-a", 4096, 4000, 1)
        self.make_room()
        self.assertEqual(self.shut(), [])

    def test_the_biggest_go_until_there_is_room(self):
        self.standby(running=False)
        self.memory(32000, 7000)
        self.vm("kw-a", 2048, 2000, 1)
        self.vm("kw-b", 8192, 7000, 2)
        self.vm("kw-c", 1024, 500, 3)
        self.make_room()
        self.assertEqual(self.shut(), ["kw-b"])
        self.assertEqual(self.host.calls("virsh -c qemu:///system destroy"), [])

    def test_one_that_does_not_stop_is_switched_off(self):
        self.standby(running=False)
        self.memory(32000, 1000)
        self.vm("kw-a", 8192, 8000, 1)
        self.vm("kw-b", 8192, 8000, 2)
        self.stubborn = {"kw-a"}
        self.make_room()
        self.assertEqual(sorted(self.shut()), ["kw-a", "kw-b"])
        self.assertEqual([c[-1] for c in self.host.calls("virsh -c qemu:///system destroy")], ["kw-a"])

    def test_only_our_own_machines(self):
        self.standby(running=False)
        self.memory(32000, 100)
        self.vm("kw-a", 100, 100, 1)
        self.make_room()
        self.assertEqual(self.shut(), ["kw-a"])
        self.assertFalse([c for c in self.host.calls("virsh") if "other-vm" in c])

    def test_without_a_standby_nothing_happens(self):
        self.memory(32000, 100)
        self.vm("kw-a", 8192, 8000, 1)
        self.make_room()
        self.assertEqual(self.shut(), [])

    def test_no_libvirt_and_a_broken_one_never_stop_a_takeover(self):
        self.standby(running=False)
        self.memory(32000, 100)
        self.host.fail_on["virsh"] = (127, "")
        self.make_room()
        self.m.budget_vms = lambda: 1 / 0
        self.make_room()  # run_hooks only logs it


if __name__ == "__main__":
    unittest.main()
