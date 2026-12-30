"""Apps made of containers: what is allowed, what is rewritten, install, change, update, backup, removal and power cuts."""
import errno
import io
import json
import os
import pathlib
import shutil
import stat
import sys
import tarfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fake_apps import AppsCase, compose, web  # noqa: E402


def bind(source, target, **extra):
    return {"type": "bind", "source": source, "target": target, **extra}


class Whitelist(AppsCase):
    def asks(self, service=None, sid="demo", **top):
        services = {"web": web(**(service or {}))}
        reply = self.cmd("stack", "check", stdin={"id": sid, "compose": compose(services, **top)})
        return reply, {a["level"] for a in reply["asks"]}, " | ".join(a["text"] for a in reply["asks"] if a["level"] == "block")

    def assert_blocked(self, service=None, **top):
        reply, levels, text = self.asks(service, **top)
        self.assertEqual(reply["level"], "block", f"{service} {top} was allowed")
        message = self.refused("stack", "install",
                               stdin={"id": "demo", "compose": compose({"web": web(**(service or {}))}, **top), "accept": True})
        self.assertTrue(message)
        self.assertEqual(self.host.load()["queued"], [])
        return text

    def test_a_plain_app_is_ok(self):
        reply, _, _ = self.asks()
        self.assertEqual(reply["level"], "ok", reply["asks"])

    def test_every_way_out_of_the_box_is_blocked(self):
        ways = [
            {"privileged": True}, {"pid": "host"}, {"ipc": "host"}, {"userns_mode": "host"}, {"uts": "host"}, {"cgroup": "host"},
            {"cgroup_parent": "x"}, {"runtime": "nvidia"}, {"device_cgroup_rules": ["c 1:1 rwm"]}, {"volumes_from": ["other"]},
            {"use_api_socket": True}, {"post_start": [{"command": "x", "privileged": True}]}, {"pre_stop": [{"command": "x"}]},
            {"provider": {"type": "x"}}, {"build": {"context": "."}}, {"gpus": [{"count": -1}]}, {"label_file": ["x"]},
            {"external_links": ["aihub-reserve"]}, {"storage_opt": {"size": "1G"}}, {"isolation": "x"},
            {"credential_spec": {"file": "x"}}, {"brand_new_feature": 1}, {"platform": "linux/arm64"},
            {"security_opt": ["seccomp:unconfined"]}, {"security_opt": ["apparmor=unconfined"]},
            {"security_opt": ["no-new-privileges:false"]}, {"cap_add": ["SYS_ADMIN"]}, {"cap_add": ["ALL"]},
            {"cap_add": ["CAP_SYS_MODULE"]}, {"cap_add": ["sys_ptrace"]}, {"cap_add": ["DAC_READ_SEARCH"]},
            {"group_add": ["docker"]}, {"group_add": ["0"]}, {"group_add": ["disk"]}, {"sysctls": {"kernel.shmmax": "1"}},
            {"network_mode": "container:aihub-reserve"}, {"network_mode": "service:nope"},
            {"devices": [{"source": "/dev/sda", "target": "/dev/sda"}]}, {"devices": [{"source": "/dev/mem", "target": "/dev/mem"}]},
            {"devices": [{"source": "/dev/bus/usb", "target": "/dev/bus/usb"}]},
            {"devices": [{"source": "/dev/kvm", "target": "/dev/kvm"}]},
            {"devices": [{"source": "/dev/dri", "target": "/etc/passwd"}]},
            {"devices": [{"source": "/dev/dri/../sda", "target": "/dev/x"}]},
            {"image": "aihub-reserve:latest"}, {"image": "-v"}, {"image": "x y"},
            {"secrets": [{"source": "s"}]}, {"configs": [{"source": "missing", "target": "/x"}]},
            {"links": ["outside"]}, {"ports": [{"target": 80, "published": "80", "protocol": "sctp"}]},
            {"ulimits": {"rtprio": 99}}, {"extra_hosts": ["a b"]}, {"user": "a b"}, {"depends_on": {"ghost": {"condition": "service_started"}}},
        ]
        for way in ways:
            with self.subTest(way=way):
                self.assert_blocked(way)

    def test_every_path_outside_the_app_is_blocked(self):
        reserve = self.m.RESERVE_ROOT
        for source in ("/", "/etc", "/etc/shadow", "/var/lib/docker", "/proc", "/sys", "/root", "/home/x/.ssh", "~/x", "..", "../up",
                       "a/../../x", "/DATA/../etc", "/DATA/AppData/../../etc", "/DATAx", "/var/run/docker.sock",
                       "/run/docker.sock", "/var/run", "/run/dbus", "/run/containerd/containerd.sock", "/lib/modules",
                       "/mnt", "/media", "/srv", "/srv/reserve", reserve, reserve + "/data", self.m.ZIGBEE_ROOT, str(self.data),
                       str(self.big), str(self.data / "other" / "x"), str(self.data / "filer") + "/../x", str(self.t / "etc"),
                       "/etc/localtime/..", "/dev", "/dev/sda1"):
            with self.subTest(source=source):
                self.assert_blocked({"volumes": [bind(source, "/x")]})

    def test_volumes_and_networks_that_reach_out_are_blocked(self):
        volume = [{"type": "volume", "source": "v", "target": "/x"}]
        for definition in ({"external": True}, {"driver": "nfs"}, {"driver_opts": {"type": "none", "o": "bind", "device": "/"}},
                           {"driver": "local", "driver_opts": {"device": "/etc"}}):
            with self.subTest(definition=definition):
                self.assert_blocked({"volumes": volume}, volumes={"v": definition})
        self.assert_blocked({"volumes": volume})  # a volume the file does not declare
        for net in ({"external": True}, {"driver": "host"}, {"driver": "macvlan"}, {"driver": "ipvlan"}, {"driver": "overlay"}):
            with self.subTest(net=net):
                self.assert_blocked({"networks": {"n": None}}, networks={"n": net})
        self.assert_blocked({}, secrets={"s": {"file": "/etc/shadow"}})
        self.assert_blocked({}, configs={"c": {"file": "/etc/shadow"}})
        self.assert_blocked({}, configs={"c": {"environment": "HOME"}})

    def test_a_target_that_is_not_a_folder_in_the_container_is_blocked(self):
        for target in ("/", "x", "/a:ro", "/a/../b", "/a\nb"):
            with self.subTest(target=target):
                self.assert_blocked({"volumes": [bind("./data", target)]})

    def test_net_admin_on_the_machines_network_is_blocked_also_through_a_sidecar(self):
        self.assert_blocked({"network_mode": "host", "cap_add": ["NET_ADMIN"], "ports": []})
        services = {"a": {"image": "a:1", "network_mode": "host"}, "b": {"image": "b:1", "network_mode": "service:a", "cap_add": ["NET_ADMIN"]}}
        reply = self.cmd("stack", "check", stdin={"id": "demo", "compose": compose(services)})
        self.assertEqual(reply["level"], "block")

    def test_what_needs_a_yes(self):
        ways = [{"network_mode": "host", "ports": []}, {"cap_add": ["NET_ADMIN"]}, {"cap_add": ["NET_RAW"]},
                {"devices": [{"source": "/dev/dri", "target": "/dev/dri"}]}, {"sysctls": {"net.ipv4.ip_forward": "1"}},
                {"volumes": [bind("/dev/net/tun", "/dev/net/tun")]}]
        for way in ways:
            with self.subTest(way=way):
                reply, levels, _ = self.asks(way)
                self.assertEqual(reply["level"], "warn", reply["asks"])
                self.assertIn("siger ja", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web(**way)})}))
        self.assertEqual(self.host.load()["queued"], [])

    def test_a_device_that_is_not_there_is_left_out(self):
        self.install(services={"web": web(devices=[{"source": "/dev/vcsm", "target": "/dev/vcsm"}])})
        self.assertNotIn("devices", self.project()["services"]["web"])

    def test_a_serial_device_of_the_standby_is_not_given_away(self):
        (self.t / "dev/ttyUSB0").touch()
        pathlib.Path(self.m.APPS).mkdir(parents=True)
        spec = {"id": "zigbee", "name": "Zigbee", "mode": "standby", "devices": ["/dev/ttyUSB0"], "ports": [], "folders": []}
        path = pathlib.Path(self.m.APPS) / "zigbee.json"
        path.write_text(json.dumps(spec))
        path.chmod(0o600)
        self.assertIn("reserven", self.assert_blocked({"devices": [{"source": "/dev/ttyUSB0", "target": "/dev/ttyUSB0"}]}))

    def test_what_docker_gets_is_written_here_not_copied(self):
        self.install(services={"web": web(labels={"com.centurylinklabs.watchtower.enable": "true", "kiosk-warden.app": "aihub-reserve"},
                                          logging={"driver": "syslog"}, container_name="nginx", oom_score_adj=-1000,
                                          oom_kill_disable=True, pull_policy="always", dns=["1.2.3.4"],
                                          environment={"PASSWORD": "pa$$word ${x}"}, command=["sh", "-c", "echo $$HOME"],
                                          **{"x-casaos": {"envs": []}})})
        service = self.project()["services"]["web"]
        self.assertEqual(service["security_opt"], ["no-new-privileges:true"])
        self.assertEqual(service["labels"], {"kiosk-warden.stack": "demo"})
        self.assertEqual(service["logging"], {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}})
        self.assertEqual(service["oom_score_adj"], 500)
        self.assertEqual(service["container_name"], "demo")
        self.assertEqual(service["mem_limit"], "2048m")
        self.assertEqual(service["cap_drop"], ["MKNOD", "SETFCAP"])
        self.assertEqual(service["networks"]["default"], {"aliases": ["nginx"]})
        self.assertEqual(service["command"], ["sh", "-c", "echo $$HOME"])  # written back so compose keeps it literal
        self.assertEqual(service["environment"]["PASSWORD"], "pa$$word ")  # ${x} was filled in (empty) when the file was read
        for key in ("oom_kill_disable", "pull_policy", "dns", "x-casaos", "privileged"):
            self.assertNotIn(key, service)
        for call in self.host.calls("docker compose -p kw-demo"):
            self.assertIn("--env-file", call)

    def test_casaos_paths_named_and_relative_folders_go_under_the_app(self):
        services = {"web": web(volumes=[bind("/DATA/AppData/demo/config", "/config"), bind("/DATA/Media", "/media"),
                                        bind("./logs", "/logs"), bind("/DATA", "/all", read_only=True),
                                        {"type": "volume", "source": "db", "target": "/db"}, {"type": "volume", "target": "/anon"},
                                        bind("/opt/vc/lib", "/opt/vc/lib"), {"type": "tmpfs", "target": "/tmp"},
                                        bind("/etc/localtime", "/etc/localtime")])}
        self.install(compose=compose(services, volumes={"db": {}}))
        base = str(self.data / "demo")
        mounts = {m["target"]: m for m in self.project()["services"]["web"]["volumes"]}
        volumes = self.project()["volumes"]
        self.assertEqual(mounts["/config"]["source"], f"{base}/config")
        self.assertEqual(mounts["/media"]["source"], f"{base}/Media")
        self.assertEqual(mounts["/logs"]["source"], f"{base}/logs")
        self.assertEqual(mounts["/all"]["source"], f"{base}/DATA")
        self.assertEqual(volumes[mounts["/db"]["source"]]["driver_opts"], {"type": "none", "o": "bind", "device": f"{base}/db"})
        anon = volumes[mounts["/anon"]["source"]]["driver_opts"]["device"]
        self.assertTrue(anon.startswith(f"{base}/anon-web-anon"))
        self.assertNotIn("/opt/vc/lib", mounts)
        self.assertEqual(mounts["/config"]["bind"], {"create_host_path": False})
        if os.path.exists("/etc/localtime"):
            self.assertTrue(mounts["/etc/localtime"]["read_only"])
        for row in self.project()["services"]["web"]["volumes"]:
            if row["type"] == "bind" and not row["source"].startswith("/etc/"):
                self.assertTrue(row["source"].startswith(base + "/"), row)

    def test_a_folder_inside_a_writable_one_is_moved_out_of_it(self):
        services = {"web": web(volumes=[bind("./data", "/data"), bind("./data/plugins", "/plugins"),
                                        bind("./Data/Certs", "/certs", read_only=True)])}
        self.install(services=services)
        mounts = {m["target"]: m["source"] for m in self.project()["services"]["web"]["volumes"]}
        for target in ("/plugins", "/certs"):  # also where only upper and lower case differ: an NTFS drive sees one folder
            self.assertTrue(mounts[target].startswith(str(self.data / "demo" / "_inner") + "/"), mounts)
        self.assertNotEqual(mounts["/plugins"], mounts["/certs"])

    def test_the_folder_for_moved_ones_is_reserved(self):
        reply, _, text = self.asks({"volumes": [bind("./_inner", "/x")]})
        self.assertIn("_inner", text)

    def test_a_folder_of_the_users_files_is_allowed_and_must_exist(self):
        folders = {"/data": {"place": "big", "folder": "filer/Film"}}
        spec = {"id": "demo", "compose": compose({"web": web()}), "folders": folders}
        self.assertIn("findes ikke", self.refused("stack", "install", stdin=spec))
        (self.big / "filer" / "Film").mkdir(parents=True)
        reply = self.cmd("stack", "check", stdin=spec)
        self.assertEqual(reply["level"], "warn")
        self.install(folders=folders, accept=True)
        self.assertEqual(self.project()["services"]["web"]["volumes"][0]["source"], str(self.big / "filer" / "Film"))
        for folder in ("filer/../x", "x", "filer/a/../../..", "/etc", "", None, "apps"):
            with self.subTest(folder=folder):
                bad = {"id": "other", "compose": compose({"web": web(ports=[])}), "folders": {"/data": {"place": "big", "folder": folder}},
                       "accept": True}
                self.assertIn("filer", self.refused("stack", "install", stdin=bad))

    def test_an_app_only_writes_in_the_users_files_where_its_programs_cannot_become_root(self):
        (self.big / "filer" / "Film").mkdir(parents=True)
        spec = {"id": "demo", "compose": compose({"web": web()}), "accept": True,
                "folders": {"/data": {"place": "big", "folder": "filer/Film"}}}
        for flags in (0, os.ST_NOSUID, os.ST_NODEV):
            self.filer_flags = flags
            reply = self.cmd("stack", "check", stdin=spec)
            self.assertEqual(reply["level"], "block", flags)
            self.assertIn("nosuid og nodev", " ".join(a["text"] for a in reply["asks"]))
            self.assertIn("nosuid og nodev", self.refused("stack", "install", stdin=spec))
        written = str(self.big / "filer" / "Film")
        self.install("reader", {"web": web(ports=[], volumes=[{"type": "bind", "source": written, "target": "/data", "read_only": True}])},
                     accept=True)
        inside = {"id": "inside", "compose": compose({"web": web(ports=[])}), "folders": {"/data": {"place": "system", "folder": "filer/a"}}}
        (self.data / "filer" / "a").mkdir(parents=True)  # nobody but root gets into the system disk's place
        self.assertEqual(self.cmd("stack", "check", stdin=inside)["level"], "warn")
        self.filer_flags = os.ST_NOSUID | os.ST_NODEV
        self.install(folders=spec["folders"], accept=True)
        self.filer_flags = 0  # the mount was changed later: no start of any kind
        for verb in ("start", "restart"):
            self.assertIn("nosuid og nodev", self.refused("stack", verb, "demo"))
        self.m.stack_at_boot(self.m.load_conf())
        self.assertEqual((self.running(), self.running("reader")), ([], ["web"]))

    def swapped_on_stop(self, words):
        """The old container swaps a folder it can write in for a link to the machine's own files, while it stops."""
        victim, inner = self.t / "hostroot", self.data / "demo" / "data" / "x"
        victim.mkdir()

        def swap(_args):
            if inner.is_dir() and not inner.is_symlink():
                inner.rmdir()
                inner.symlink_to(victim)

        self.host.hook[words] = swap
        return inner

    def test_an_edit_cannot_follow_a_link_the_old_version_makes_while_it_stops(self):
        self.install()
        before = self.project()
        inner = self.swapped_on_stop(" down ")
        services = {"web": web(volumes=[{"type": "bind", "source": "./data/x", "target": "/host"}])}
        job = self.job(self.cmd("stack", "edit", "demo", stdin={"compose": compose(services), "accept": True}))
        self.assertTrue(inner.is_symlink())
        self.assertEqual(job["state"], "failed")
        self.assertIn("genvej", job["error"])
        self.assertEqual((self.project(), self.running()), (before, ["web"]))

    def test_a_restart_checks_the_folders_after_the_stop(self):
        self.install()
        (self.data / "demo" / "data" / "x").mkdir()
        inner, path = self.swapped_on_stop(" stop "), self.t / "etc" / "stacks" / "demo.json"
        path.write_text(json.dumps({**self.record(), "paths": [str(inner)]}))
        self.assertIn("genvej", self.refused("stack", "restart", "demo"))
        self.assertEqual(self.running(), [])

    def test_a_link_in_the_users_files_is_refused(self):
        (self.big / "filer").mkdir()
        (self.big / "filer" / "Film").symlink_to("/etc")
        spec = {"id": "demo", "compose": compose({"web": web()}), "folders": {"/data": {"place": "big", "folder": "filer/Film"}},
                "accept": True}
        self.assertIn("genvej", self.refused("stack", "install", stdin=spec))

    def test_two_apps_never_get_folders_inside_each_other(self):
        (self.big / "filer" / "a" / "b").mkdir(parents=True)
        self.install(folders={"/data": {"place": "big", "folder": "filer/a"}}, accept=True)
        spec = {"id": "other", "compose": compose({"web": web(ports=[])}), "folders": {"/data": {"place": "big", "folder": "filer/a/b"}},
                "accept": True}
        self.assertIn("Mappen", self.refused("stack", "install", stdin=spec))

    def test_hostile_requests(self):
        good = compose({"web": web()})
        bad = [None, [], "x", {}, {"id": "demo"}, {"id": "demo", "compose": ""}, {"id": "demo", "compose": "{not yaml"},
               {"id": "demo", "compose": good, "extra": 1}, {"id": "-v", "compose": good}, {"id": "../x", "compose": good},
               {"id": "demo", "compose": "x" * 500_000}, {"id": "demo", "compose": good + "\0"},
               {"id": "demo", "compose": compose({"-x": web()})}, {"id": "demo", "compose": compose({})},
               {"id": "demo", "compose": compose({f"s{i}": web(ports=[]) for i in range(30)})},
               {"id": "demo", "compose": good, "vars": {"DOCKER_HOST": "x"}}, {"id": "demo", "compose": good, "vars": {"PATH": "x"}},
               {"id": "demo", "compose": good, "vars": {"A": "x'\ny"}}, {"id": "demo", "compose": good, "vars": {"LD_PRELOAD": "x"}},
               {"id": "demo", "compose": good, "ports": [{"service": "web", "container": 80, "host": 70000}]},
               {"id": "demo", "compose": good, "ports": "x"}, {"id": "demo", "compose": good, "env": "x"},
               {"id": "demo", "compose": good, "env": [{"service": "web", "key": "a=b", "value": "1"}]},
               {"id": "demo", "compose": good, "env": [{"service": "web", "key": "A", "value": "1\0"}]},
               {"id": "demo", "compose": good, "place": "nope"}, {"id": "demo", "compose": good, "memory_mb": "lots"},
               {"id": "demo", "compose": good, "name": "a\nb"}, {"id": "demo", "store_id": "../../etc"}]
        for spec in bad:
            with self.subTest(spec=str(spec)[:80]):
                self.refused("stack", "install", stdin=spec)
        self.assertEqual(self.host.load()["queued"], [])
        for args in (["stack"], ["stack", "nope"], ["stack", "start", "../x"], ["stack", "get", "demo"], ["stack", "log", "demo"]):
            with self.subTest(args=args):
                self.refused(*args)

    def test_env_files_hold_only_what_was_typed(self):
        services = {"web": web(env_file=["app.env", "./conf/more.env"])}
        spec = {"id": "demo", "compose": compose(services), "vars": {"API_KEY": "k1"}}
        self.job(self.cmd("stack", "install", stdin=spec))
        self.assertEqual(self.project()["services"]["web"]["environment"]["API_KEY"], "k1")
        for name in ("/etc/passwd", "../../x"):
            with self.subTest(name=name):
                bad = {"id": "other", "compose": compose({"web": web(ports=[], env_file=[name])})}
                self.assertIn("env_file", self.refused("stack", "install", stdin=bad))
        self.assertEqual(list((pathlib.Path(self.m.STATE) / "tmp").glob("compose-*")), [])  # nothing is left behind

    def test_the_sandbox_shows_nothing_of_the_machine_and_keeps_values_out_of_the_command(self):
        self.m.STACK_SANDBOX = True
        prefix, inside = self.m.stack_sandbox("/var/lib/kiosk-warden/tmp/compose-x")
        self.assertEqual((prefix[0], inside), ("systemd-run", "/tmp/kw"))
        for wanted in ("--property=DynamicUser=yes", "--property=PrivateNetwork=yes", "--pipe", "--wait",
                       "--property=BindReadOnlyPaths=/var/lib/kiosk-warden/tmp/compose-x:/tmp/kw"):
            self.assertIn(wanted, prefix)
        hidden = next(a for a in prefix if "TemporaryFileSystem=" in a)
        for folder in ("/etc", "/var", "/srv", "/boot", "/run", "/mnt"):
            self.assertIn(folder, hidden.split("=", 2)[2].split())
        self.assertFalse(any("setenv" in a and "HOME" not in a for a in prefix))


class Ports(AppsCase):
    def test_the_houses_ports_are_never_given_out(self):
        for port in (22, 53, 80, 1883, 8080, 8099, 8123, 445):
            with self.subTest(port=port):
                spec = {"id": "demo", "compose": compose({"web": web()}),
                        "ports": [{"service": "web", "container": 80, "host": port}]}
                self.assertIn(f"Porten {port}", self.refused("stack", "install", stdin=spec))

    def test_a_port_in_use_is_refused_and_another_is_suggested(self):
        self.busy = {8200}
        reply = self.cmd("stack", "check", stdin={"id": "demo", "compose": compose({"web": web()})})
        self.assertEqual((reply["ports"][0]["free"], reply["ports"][0]["suggested"]), (False, 8201))
        self.assertIn("8200", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))
        self.install(ports=[{"service": "web", "container": 80, "host": 8201}])
        self.assertEqual(self.record()["claims"], [[8201, "tcp"]])

    def test_a_stopped_app_keeps_its_ports(self):
        self.install()
        self.cmd("stack", "stop", "demo")
        self.assertIn("Demo", self.refused("stack", "install", stdin={"id": "other", "compose": compose({"web": web()})}))

    def test_the_same_port_twice_in_one_app_is_refused(self):
        services = {"a": web(), "b": web()}
        self.assertIn("to gange", self.refused("stack", "install", stdin={"id": "demo", "compose": compose(services)}))

    def test_a_host_network_app_on_a_reserved_port_is_refused(self):
        spec = {"id": "demo", "compose": compose({"web": web(network_mode="host", ports=[])}, **{"x-casaos": {"port_map": "8123"}}),
                "accept": True}
        self.assertIn("8123", self.refused("stack", "install", stdin=spec))


class Install(AppsCase):
    def test_install_starts_the_app_and_keeps_secrets_to_root(self):
        spec = {"env": [{"service": "web", "key": "DB_PASSWORD", "value": "hunter22"}]}
        self.install(**spec)
        self.assertEqual(self.running(), ["web"])
        for name in ("demo.json", "demo.compose.json"):
            self.assertEqual(stat.S_IMODE((self.t / "etc" / "stacks" / name).stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.t / "etc" / "stacks").stat().st_mode), 0o700)
        self.assertNotIn("hunter22", json.dumps(self.host.load()["calls"]))
        self.assertNotIn("hunter22", json.dumps(self.cmd("stack", "get", "demo")))
        self.assertNotIn("hunter22", json.dumps(self.cmd("stack", "list")))
        self.assertIsNone(self.cmd("stack", "check", stdin={"id": "demo"})["env"][0]["value"])
        self.assertEqual(list((pathlib.Path(self.m.STATE) / "jobs").glob("*.spec")), [])
        row = self.cmd("stack", "list")["stacks"][0]
        self.assertEqual((row["state"], row["kind"], row["web"]["port"], row["update"]), ("running", "stack", 8200, False))

    def test_the_chosen_place_is_used(self):
        self.install(place="big")
        self.assertTrue((self.big / "demo" / "data").is_dir())
        self.assertFalse((self.data / "demo").exists())
        self.assertEqual(stat.S_IMODE((self.big / "demo").stat().st_mode), 0o700)

    def test_a_drive_that_is_not_there_is_refused(self):
        self.config(places=[{"id": "usb", "name": "USB", "path": str(self.t / "drev" / "usb")}])
        spec = {"id": "demo", "compose": compose({"web": web()}), "place": "usb"}
        self.assertIn("Drevet", self.refused("stack", "install", stdin=spec))

    def test_too_little_room_is_refused(self):
        self.config(places=[{"id": "big", "name": "Stort", "path": str(self.big), "min_free_gb": 10 ** 6}])
        spec = {"id": "demo", "compose": compose({"web": web()}), "place": "big"}
        self.assertIn("plads", self.refused("stack", "install", stdin=spec))

    def test_names_that_are_taken(self):
        for sid in ("filer", "vm", "store", "feature", "share", "aihub-reserve", "vm-x", "disk-x", "kw-x"):
            with self.subTest(sid=sid):
                self.refused("stack", "install", stdin={"id": sid, "compose": compose({"web": web()})})
        (self.big / "demo").mkdir()
        self.assertIn("data", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))
        (self.big / "demo").rmdir()
        self.host.set(containers=[{"Id": "1", "Name": "/demo", "Config": {"Labels": {}}, "State": {}, "HostConfig": {}}])
        self.assertIn("container", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))
        self.host.set(containers=[])
        self.config(reserve={"demo": {}})
        self.assertIn("reserveret", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))

    def test_one_job_at_a_time(self):
        self.cmd("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})})
        self.assertIn("i gang", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))

    def test_own_apps_can_be_switched_off(self):
        self.config(allow_custom=False)
        self.assertIn("slået fra", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))

    def test_without_compose(self):
        self.m.subprocess.config = lambda args: (_ for _ in ()).throw(FileNotFoundError())
        self.assertIn("Installér", self.refused("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}))

    def test_a_program_that_keeps_crashing_leaves_nothing_behind(self):
        self.host.set(crash=["web"])
        job = self.install(expect="failed")
        self.assertIn("Intet er installeret", job["error"])
        self.nothing_left()

    def test_a_failed_download_leaves_nothing_behind(self):
        self.host.set(pull_fail=["nginx:1.29"])
        self.install(expect="failed")
        self.nothing_left()

    def test_a_full_disk_leaves_nothing_behind(self):
        real = self.m.atomic_write

        def full(path, text, mode=0o600):
            if path.endswith("demo.compose.json"):
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(path, text, mode)

        self.m.atomic_write = full
        job = self.install(expect="failed")
        self.assertIn("Disken er fuld", job["error"])
        self.nothing_left()

    def test_data_written_by_a_failed_install_is_kept_aside(self):
        def write(args):
            if "-d" in args:
                (self.data / "demo" / "data" / "file").write_text("x")

        self.host.hook["compose -p kw-demo"] = write
        self.host.set(crash=["web"])
        self.install(expect="failed")
        kept = list((self.data / ".stack-removed").iterdir())
        self.assertEqual([p.name[:5] for p in kept], ["demo-"])
        self.assertEqual((kept[0] / "data" / "file").read_text(), "x")
        self.nothing_left()

    def test_power_cut_during_the_download(self):
        job = self.cut(self.cmd("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}), "docker pull")
        self.assertEqual(job["state"], "failed")
        self.nothing_left()

    def test_power_cut_while_starting(self):
        self.cut(self.cmd("stack", "install", stdin={"id": "demo", "compose": compose({"web": web()})}), "up -d")
        self.nothing_left()

    def test_empty_folders_get_the_owner_the_program_runs_as(self):
        self.host.set(users={"nginx:1.29": "node"})
        self.install()
        self.assertEqual(stat.S_IMODE((self.data / "demo" / "data").stat().st_mode), 0o777)
        self.assertEqual(stat.S_IMODE((self.data / "demo").stat().st_mode), 0o700)  # nobody else on the machine gets in

    def test_a_root_program_keeps_root_folders(self):
        self.install()
        self.assertEqual(stat.S_IMODE((self.data / "demo" / "data").stat().st_mode), 0o755)

    def test_one_list_for_the_page(self):
        self.install()
        pathlib.Path(self.m.APPS).mkdir(parents=True, exist_ok=True)
        path = pathlib.Path(self.m.APPS) / "old.json"
        path.write_text(json.dumps({"id": "old", "name": "Old app", "ports": [], "folders": [], "web_port": 8300, "web_path": "/x"}))
        path.chmod(0o600)
        state = self.host.load()
        state["containers"].append({"Id": "r", "Name": "/aihub-reserve", "Config": {"Labels": {}}, "State": {"Running": True, "Status": "running"},
                                    "HostConfig": {}})
        self.host.save(state)
        rows = {r["id"]: r for r in self.cmd("stack", "apps")["apps"]}
        self.assertEqual({k: v["kind"] for k, v in rows.items()}, {"demo": "stack", "old": "app", "aihub-reserve": "other"})
        self.assertTrue(rows["aihub-reserve"]["locked"])
        self.assertEqual(rows["old"]["web"], {"port": 8300, "path": "/x", "scheme": "http"})
        for row in rows.values():
            self.assertLessEqual({"id", "name", "icon", "kind", "state", "web", "update", "locked", "place"}, set(row))
        self.host.fail_on["docker ps"] = (1, "Cannot connect")
        rows = self.cmd("stack", "apps")
        self.assertFalse(rows["docker"])
        self.assertEqual({r["id"] for r in rows["apps"]}, {"demo", "old"})


class Lifecycle(AppsCase):
    def test_stop_start_restart_and_log(self):
        self.install()
        self.cmd("stack", "stop", "demo")
        self.assertEqual(self.running(), [])
        self.assertEqual(self.cmd("stack", "list")["stacks"][0]["state"], "stopped")
        self.cmd("stack", "start", "demo")
        self.assertEqual(self.running(), ["web"])
        self.cmd("stack", "restart", "demo")
        self.assertEqual(self.running(), ["web"])
        self.assertIn("log line", self.cmd("stack", "log", "demo")["log"])
        self.assertIn("log line", self.cmd("stack", "log", "demo", "web")["log"])
        self.refused("stack", "log", "demo", "--follow")

    def test_start_refuses_a_folder_that_became_a_link(self):
        self.install()
        self.cmd("stack", "stop", "demo")
        (self.data / "demo" / "data").rmdir()
        (self.data / "demo" / "data").symlink_to("/etc")
        self.assertIn("genvej", self.refused("stack", "start", "demo"))
        self.assertEqual(self.running(), [])

    def test_start_refuses_a_missing_folder_and_a_missing_device(self):
        self.install(services={"web": web(devices=[{"source": "/dev/dri", "target": "/dev/dri"}])}, accept=True)
        self.cmd("stack", "stop", "demo")
        os.rmdir(self.t / "dev/dri")
        self.assertIn("/dev/dri", self.refused("stack", "start", "demo"))
        (self.t / "dev/dri").mkdir()
        shutil.rmtree(self.data / "demo" / "data")
        self.assertIn("mangler", self.refused("stack", "start", "demo"))

    def test_a_tampered_record_cannot_point_outside_the_app(self):
        self.install()
        path = self.t / "etc" / "stacks" / "demo.json"
        record = json.loads(path.read_text())
        record["paths"] = ["/etc"]
        path.write_text(json.dumps(record))
        self.assertIn("ikke, hvor de skal være", self.refused("stack", "start", "demo"))

    def test_a_record_somebody_else_could_write_is_not_used(self):
        self.install()
        (self.t / "etc" / "stacks" / "demo.json").chmod(0o666)
        self.refused("stack", "start", "demo")

    def test_at_boot_an_app_with_a_changed_folder_is_stopped(self):
        self.install()
        shutil.rmtree(self.data / "demo" / "data")
        (self.data / "demo" / "data").symlink_to("/etc")
        self.m.run_hooks(self.m.AT_BOOT, self.m.load_conf())
        self.assertEqual(self.running(), [])

    def test_remove_keeps_the_data_and_it_can_come_back(self):
        self.install(place="big")
        (self.big / "demo" / "data" / "file").write_text("mine")
        moved = self.cmd("stack", "remove", "demo")["moved"]
        self.assertEqual(self.containers(), [])
        self.assertEqual((self.big / ".stack-removed" / moved / "data" / "file").read_text(), "mine")
        rows = self.cmd("stack", "removed")["removed"]
        self.assertEqual([(r["name"], r["place"], r["kind"]) for r in rows], [(moved, "big", "data")])
        self.install(place="big")
        self.assertIn("Stop", self.refused("stack", "recover", "demo", moved))
        self.cmd("stack", "stop", "demo")
        self.cmd("stack", "recover", "demo", moved)
        self.assertEqual((self.big / "demo" / "data" / "file").read_text(), "mine")

    def test_purge_only_deletes_what_was_removed(self):
        self.install()
        (self.data / "demo" / "data" / "file").write_text("x")
        moved = self.cmd("stack", "remove", "demo")["moved"]
        for name in ("..", ".", "demo", "../srv", "filer", "x" * 80 + "-20260101-000000", "demo-20000101-000000"):
            with self.subTest(name=name):
                self.refused("stack", "purge", "system", name)
        self.refused("stack", "purge", "nope", moved)
        outside = self.t / "outside"
        outside.mkdir()
        (outside / "keep").write_text("k")
        (self.data / ".stack-removed" / "evil-20260101-000000").symlink_to(outside)
        self.refused("stack", "purge", "system", "evil-20260101-000000")
        self.assertTrue((outside / "keep").exists())
        self.cmd("stack", "purge", "system", moved)
        self.assertFalse((self.data / ".stack-removed" / moved).exists())

    def test_remove_with_the_drive_gone_keeps_the_data_on_it(self):
        self.install(place="big")
        self.config(places=[])
        reply = self.cmd("stack", "remove", "demo")
        self.assertTrue(reply["data_left"])
        self.assertTrue((self.big / "demo").is_dir())


class Change(AppsCase):
    def edit(self, expect="ok", **spec):
        job = self.job(self.cmd("stack", "edit", "demo", stdin=spec))
        self.assertEqual(job["state"], expect, job.get("error"))
        return job

    def test_edit_changes_settings_and_keeps_what_was_not_sent(self):
        self.install(env=[{"service": "web", "key": "API_TOKEN", "value": "first"}])
        self.edit(env=[{"service": "web", "key": "API_TOKEN", "value": None}, {"service": "web", "key": "MODE", "value": "b"}],
                  ports=[{"service": "web", "container": 80, "host": 8300}])
        env = self.project()["services"]["web"]["environment"]
        self.assertEqual((env["API_TOKEN"], env["MODE"]), ("first", "b"))
        self.assertEqual(self.record()["claims"], [[8300, "tcp"]])
        self.assertEqual(self.running(), ["web"])
        self.assertFalse((self.t / "etc" / "stacks" / "demo.old.json").exists())

    def test_edit_cannot_move_the_app_or_change_where_it_came_from(self):
        self.install()
        for spec in ({"id": "x"}, {"place": "big"}, {"store_id": "nginx"}, {"compose": compose({"web": web(privileged=True)})},
                     {"ports": [{"service": "web", "container": 80, "host": 8123}]}):
            with self.subTest(spec=str(spec)[:60]):
                self.refused("stack", "edit", "demo", stdin=spec)
        self.assertEqual(self.running(), ["web"])

    def test_an_edit_that_does_not_run_is_taken_back(self):
        self.install()
        before = self.project()
        self.host.set(crash=["sidecar"])
        job = self.edit(expect="failed", compose=compose({"web": web(), "sidecar": {"image": "redis:8"}}))
        self.assertIn("gamle version kører videre", job["error"])
        self.assertEqual(self.project(), before)
        self.assertEqual(self.running(), ["web"])
        self.assertFalse((self.t / "etc" / "stacks" / "demo.old.compose.json").exists())

    def test_a_stopped_app_stays_stopped(self):
        self.install()
        self.cmd("stack", "stop", "demo")
        self.edit(env={"MODE": "c"})
        self.assertEqual(self.running(), [])
        self.assertEqual(len(self.containers()), 1)

    def test_power_cut_in_the_middle_of_a_change(self):
        self.install()
        before = self.project()
        changed = compose({"web": web(environment={"NEW": "1"})})
        job = self.cut(self.cmd("stack", "edit", "demo", stdin={"compose": changed}), "up -d")
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.project(), before)
        self.assertEqual(self.running(), ["web"])
        self.assertFalse((self.t / "etc" / "stacks" / "demo.old.json").exists())

    def test_power_cut_while_downloading_an_update(self):
        self.install()
        self.host.set(registry={"nginx:1.29": "sha256:new"})
        old = self.host.load()["images"]["nginx:1.29"]
        self.cut(self.cmd("stack", "update", "demo"), "docker image inspect --format")
        self.assertEqual(self.host.load()["images"]["nginx:1.29"], old)
        self.assertEqual(self.running(), ["web"])

    def test_update_takes_the_new_image_and_rolls_back_a_broken_one(self):
        self.install()
        old = self.host.load()["images"]["nginx:1.29"]
        self.host.set(registry={"nginx:1.29": "sha256:new"})
        job = self.job(self.cmd("stack", "update", "demo"))
        self.assertEqual(job["state"], "ok", job["error"])
        self.assertEqual(self.containers()[0]["Image"], "sha256:new")
        self.host.set(registry={"nginx:1.29": "sha256:broken"})

        def break_it(args):
            state = self.host.load()
            state["crash"] = ["web"] if state["images"]["nginx:1.29"] == "sha256:broken" else []
            self.host.save(state)

        self.host.hook["up -d"] = break_it
        job = self.job(self.cmd("stack", "update", "demo"))
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.host.load()["images"]["nginx:1.29"], "sha256:new")
        self.assertEqual(self.containers()[0]["Image"], "sha256:new")
        self.assertEqual(self.running(), ["web"])
        self.assertNotEqual(old, "sha256:new")


class Backup(AppsCase):
    def backup(self):
        job = self.job(self.cmd("stack", "backup", "demo"))
        self.assertEqual(job["state"], "ok", job["error"])
        return self.cmd("stack", "backups", "demo")["backups"][0]["file"]

    def test_backup_and_restore(self):
        self.install(place="big")
        data = self.big / "demo" / "data" / "file"
        data.write_text("old")
        name = self.backup()
        self.assertEqual(self.running(), ["web"])
        data.write_text("new")
        job = self.job(self.cmd("stack", "restore", "demo", name))
        self.assertEqual(job["state"], "ok", job["error"])
        self.assertEqual(data.read_text(), "old")
        self.assertEqual(self.running(), ["web"])
        kept = next((self.big / ".stack-removed").iterdir())
        self.assertEqual((kept / "data" / "file").read_text(), "new")

    def test_the_backups_are_kept_apart_from_the_single_apps(self):
        self.install()
        self.backup()
        self.assertTrue((self.data / ".stack-backup" / "demo").is_dir())
        self.assertEqual(self.m.orphan_backups(), [])

    def test_only_three_are_kept(self):
        self.install()
        folder = self.data / ".stack-backup" / "demo"
        self.backup()
        for day in (1, 2, 3, 4):
            (folder / f"2000010{day}-000000.tar.gz").write_bytes(b"x")
        self.backup()
        self.assertEqual(len(self.cmd("stack", "backups", "demo")["backups"]), 3)

    def test_a_damaged_backup_changes_nothing(self):
        self.install()
        data = self.data / "demo" / "data" / "file"
        data.write_text("keep")
        name = self.backup()
        path = self.data / ".stack-backup" / "demo" / name
        path.write_bytes(path.read_bytes()[:40])
        job = self.job(self.cmd("stack", "restore", "demo", name))
        self.assertEqual(job["state"], "failed")
        self.assertIn("beskadiget", job["error"])
        self.assertEqual(data.read_text(), "keep")
        self.assertEqual(self.running(), ["web"])
        self.assertEqual(list(self.data.glob(".restore-*")), [])

    def test_a_hostile_backup_cannot_write_outside(self):
        self.install()
        name = self.backup()
        path = self.data / ".stack-backup" / "demo" / name
        with tarfile.open(path, "w:gz") as tar:
            for member in ("demo/data/ok", "demo/../../escape", "/etc/escape", "other/x"):
                info = tarfile.TarInfo(member)
                info.size = 1
                tar.addfile(info, io.BytesIO(b"x"))
        job = self.job(self.cmd("stack", "restore", "demo", name))
        self.assertEqual(job["state"], "ok", job["error"])
        self.assertFalse((self.t / "srv" / "escape").exists())
        self.assertFalse((self.data / "escape").exists())
        self.assertFalse((self.data / "other").exists())

    def test_names_of_backups_are_checked(self):
        self.install()
        for name in ("../x", "x.tar.gz", "20000101-000000.tar.gz", "-rf"):
            with self.subTest(name=name):
                self.refused("stack", "restore", "demo", name)

    def test_no_room_for_a_backup(self):
        self.install()
        conf = self.m.load_conf()
        self.m.free_gb = lambda path: conf["min_free_gb"] - 1
        job = self.job(self.cmd("stack", "backup", "demo"))
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.running(), ["web"])

    def test_disk_full_while_packing(self):
        self.install()

        def full(*args, **kwargs):
            raise OSError(errno.ENOSPC, "No space left on device")

        real, self.m.tarfile.TarFile.add = self.m.tarfile.TarFile.add, full
        try:
            job = self.job(self.cmd("stack", "backup", "demo"))
        finally:
            self.m.tarfile.TarFile.add = real
        self.assertIn("fuld", job["error"])
        self.assertEqual(self.running(), ["web"])
        self.assertEqual(self.cmd("stack", "backups", "demo")["backups"], [])
        self.assertEqual(list((self.data / ".stack-backup" / "demo").iterdir()), [])

    def test_power_cut_during_a_backup(self):
        self.install()
        reply = self.cmd("stack", "backup", "demo")
        self.cut(reply, "compose -p kw-demo --project-directory " + str(self.t / "etc" / "stacks") + " --env-file /dev/null -f "
                 + str(self.t / "etc" / "stacks" / "demo.compose.json") + " up")
        self.assertEqual(self.running(), ["web"])
        self.assertEqual([p for p in (self.data / ".stack-backup" / "demo").iterdir() if p.name.endswith(".tmp")], [])

    def test_power_cut_during_a_restore(self):
        self.install()
        data = self.data / "demo" / "data" / "file"
        data.write_text("old")
        name = self.backup()
        data.write_text("new")
        self.cut(self.cmd("stack", "restore", "demo", name), "stop --timeout")
        self.assertEqual(data.read_text(), "new")
        self.assertEqual(list(self.data.glob(".restore-*")), [])
        self.assertEqual(self.running(), ["web"])

    def test_power_cut_between_the_two_renames_of_a_restore(self):
        self.install()
        data = self.data / "demo" / "data" / "file"
        data.write_text("old")
        name = self.backup()
        data.write_text("new")
        reply = self.cmd("stack", "restore", "demo", name)
        child = os.fork()
        if not child:
            try:
                real = os.rename

                def rename(source, target, *args, **kwargs):
                    if ".restore-" in str(source):  # the old data is aside, the restored one not in place yet
                        os._exit(9)
                    return real(source, target, *args, **kwargs)

                self.m.os.rename = rename
                self.m.run_job(self.m.load_conf(), reply["job"])
            finally:
                os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        self.m.settle_all(self.m.load_conf())
        self.assertEqual(data.read_text(), "new")
        self.assertEqual(list(self.data.glob(".restore-*")), [])
        self.assertEqual(self.running(), ["web"])


REAL = os.environ.get("KW_COMPOSE_BIN")


@unittest.skipUnless(REAL, "set KW_COMPOSE_BIN to a docker compose binary to check against the real parser")
class RealCompose(AppsCase):
    """The same path with the real "compose config": YAML, variables, env files, and what we write is read back unchanged."""

    def setUp(self):
        super().setUp()
        shim = self.t / "shim"
        shim.mkdir()
        (shim / "docker").write_text(f"#!{sys.executable}\nimport os, sys\nos.execv({REAL!r}, [{REAL!r}] + sys.argv[2:])\n")
        (shim / "docker").chmod(0o755)
        import subprocess
        self.m.subprocess = subprocess
        self.m.ENV = {"PATH": f"{shim}:/usr/bin:/bin", "HOME": str(self.t), "LC_ALL": "C.UTF-8"}

    def read_back(self, project):
        import subprocess
        done = subprocess.run([REAL, "-p", "kw-demo", "-f", "-", "config", "--format", "json"], cwd=self.t, capture_output=True,
                              input=json.dumps(self.m.stack_escape(project)).encode(), env={"PATH": "/usr/bin:/bin", "HOME": str(self.t)})
        self.assertEqual(done.returncode, 0, done.stderr)
        return self.m.stack_unescape(json.loads(done.stdout))

    def test_yaml_with_variables_env_file_named_volumes_and_dollars(self):
        text = """
services:
  app:
    container_name: paper_app
    image: example/app:${VERSION:-1}
    env_file: docker-compose.env
    environment:
      LITERAL: "pa$$word"
    command: sh -c 'echo $$HOME'
    ports: ["8000:8000"]
    volumes: ["data:/data", "${UPLOADS}:/up", "./consume:/consume"]
  db:
    image: postgres:18
    environment: {POSTGRES_PASSWORD: "${DB_PASSWORD}"}
    volumes: ["pg:/var/lib/postgresql"]
volumes: {data: {}, pg: {}}
"""
        vars_ = {"UPLOADS": "./library", "DB_PASSWORD": "a$b", "PAPERLESS_URL": "http://x"}
        reply = self.cmd("stack", "check", stdin={"id": "demo", "compose": text, "vars": vars_})
        self.assertEqual(reply["level"], "ok", reply["asks"])
        self.install(compose=text, vars=vars_)
        project = self.project()
        back = self.read_back(self.m.stack_unescape(project))
        app = back["services"]["app"]
        self.assertEqual(app["environment"]["LITERAL"], "pa$word")
        self.assertEqual(app["environment"]["PAPERLESS_URL"], "http://x")
        self.assertEqual(app["command"], ["sh", "-c", "echo $HOME"])
        self.assertEqual(back["services"]["db"]["environment"]["POSTGRES_PASSWORD"], "a$b")
        self.assertEqual(app["networks"]["default"]["aliases"], ["paper_app"])
        self.assertEqual(back["volumes"]["data"]["driver_opts"]["device"], str(self.data / "demo" / "data"))
        self.assertEqual({v["target"] for v in app["volumes"]}, {"/data", "/up", "/consume"})

    def test_missing_variables_are_named(self):
        text = "services: {a: {image: n, volumes: ['${UPLOADS}:/up']}}"
        self.assertIn("UPLOADS", self.refused("stack", "check", stdin={"id": "demo", "compose": text}))

    def test_reaching_into_other_files_is_refused(self):
        for text in ("include: [other.yml]\nservices: {a: {image: n}}", "services: {a: {image: n, extends: {file: /nope, service: a}}}",
                     "services: {a: {image: n, env_file: [/nope/x.env]}}", "services: {a: {image: n, privileged: true}}",
                     "services: {a: {image: n, use_api_socket: true}}"):
            with self.subTest(text=text):
                self.refused("stack", "install", stdin={"id": "demo", "compose": text, "accept": True})



if __name__ == "__main__":
    unittest.main()
