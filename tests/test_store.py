"""The app store: a fixed release checked by its SHA-256, hostile zip files, broken downloads and power cuts."""
import errno
import hashlib
import json
import os
import pathlib
import stat
import sys
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from fake_apps import AppsCase, compose, web  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
ICON = "https://cdn.jsdelivr.net/gh/IceWhaleTech/CasaOS-AppStore@main/Apps/{}/icon.svg"


def app(title, port=8200, arch=("amd64", "arm64"), icon=None, service=None, reserve="256M", **meta):
    service = service or web(ports=[{"target": 80, "published": str(port), "protocol": "tcp"}],
                             volumes=[{"type": "bind", "source": "/DATA/AppData/$AppID/data", "target": "/data"}],
                             deploy={"resources": {"reservations": {"memory": "268435456"}}})
    casaos = {"main": "web", "port_map": str(port), "title": {"en_US": title}, "tagline": {"en_us": title + " tagline"},
              "category": "Media", "version": "1.0", "icon": icon or ICON.format(title), "architectures": list(arch),
              "tips": {"before_install": {"en_us": "Log in as admin"}}, **meta}
    return compose({"web": service}, **{"x-casaos": casaos})


class StoreCase(AppsCase):
    def setUp(self):
        super().setUp()
        self.icons = {}
        self.fetched = []

        def fetch(url):
            self.fetched.append(url)
            return self.icons.get(url.split("/Apps/")[-1].split("/")[0], SVG)

        self.m.store_fetch_icon = fetch

    def zip(self, apps, extra=(), prefix="build/sysroot/var/lib/casaos/appstore/default.new/"):
        path = self.t / "release.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, text in apps.items():
                archive.writestr(f"{prefix}Apps/{name}/docker-compose.yml", text)
            for name, text in extra:
                archive.writestr(name, text)
        self.publish(path)

    def publish(self, path, digest=None):
        self.m.STORE_URL = path.as_uri()
        self.m.STORE_SHA256 = digest or hashlib.sha256(path.read_bytes()).hexdigest()

    def refresh(self, expect="ok"):
        job = self.job(self.cmd("store", "refresh"))
        self.assertEqual(job["state"], expect, job.get("error"))
        return job

    def apps(self):
        return {a["id"]: a for a in self.cmd("store", "list")["apps"]}

    def versions(self):
        return sorted(p.name for p in pathlib.Path(self.m.STORE).glob("v-*"))


class Refresh(StoreCase):
    def test_index_recipes_and_icons_readable_by_all(self):
        self.icons["Shot"] = PNG
        self.zip({"Jellyfin": app("Jellyfin", 8097), "Shot": app("Shot", 8201), "ArmOnly": app("Arm", arch=("arm64",)),
                  "Bad": app("Bad", 8202, service=web(privileged=True)), "Uptime_Kuma": app("Kuma", 3001)})
        self.refresh()
        apps = self.apps()
        self.assertEqual(sorted(apps), ["bad", "jellyfin", "shot", "uptime-kuma"])
        self.assertEqual((apps["jellyfin"]["level"], apps["bad"]["level"]), ("ok", "block"))
        self.assertIn("privileged", apps["bad"]["reasons"][0]["en"])
        self.assertEqual((apps["jellyfin"]["icon"], apps["shot"]["icon"], apps["jellyfin"]["wants_mb"]), ("jellyfin.svg", "shot.png", 256))
        current = pathlib.Path(self.m.STORE) / "current"
        self.assertTrue(current.is_symlink())
        for path, mode in ((current, 0o755), (current / "icons", 0o755), (current / "index.json", 0o644),
                           (current / "recipes" / "jellyfin.json", 0o644), (current / "icons" / "jellyfin.svg", 0o644)):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode, path)
        self.assertTrue(all("/CasaOS-AppStore/" + self.m.STORE_TAG + "/" in u for u in self.fetched), self.fetched)
        self.assertEqual(list((pathlib.Path(self.m.STATE) / "tmp").glob("store-*")), [])

    def test_a_wrong_checksum_keeps_the_old_store(self):
        self.zip({"Old": app("Old")})
        self.refresh()
        self.zip({"Evil": app("Evil")})
        self.m.STORE_SHA256 = "0" * 64
        job = self.refresh("failed")
        self.assertIn("kontrolsum", job["error"])
        self.assertEqual(sorted(self.apps()), ["old"])
        self.assertEqual(list((pathlib.Path(self.m.STATE) / "tmp").glob("store-*")), [])

    def test_no_network_a_damaged_file_and_a_huge_one(self):
        self.m.STORE_URL = (self.t / "missing.zip").as_uri()
        self.assertIn("internet", self.refresh("failed")["error"])
        path = self.t / "bad.zip"
        path.write_bytes(b"PK not a zip" * 100)
        self.publish(path)
        self.assertIn("beskadiget", self.refresh("failed")["error"])
        self.m.STORE_ZIP_BYTES = 10
        self.assertIn("større", self.refresh("failed")["error"])
        self.assertEqual(self.apps(), {})
        self.assertEqual(self.versions(), [])

    def test_hostile_names_in_the_zip_write_nothing_outside(self):
        long = "x" * 80
        self.zip({"Good": app("Good"), "Good.": app("Good twice", 8300), "Filer": app("F", 8400)}, extra=[
            ("../../escape", "x"), ("a/Apps/../../etc/docker-compose.yml", app("Trav")), ("Apps/.hidden/docker-compose.yml", app("H")),
            (f"Apps/{long}/docker-compose.yml", app("Long")), ("Apps/Big/docker-compose.yml", "x" * 300_000),
            ("Apps/Broken/docker-compose.yml", "{not yaml")])
        self.refresh()
        self.assertEqual(sorted(self.apps()), ["filer-2", "good", "good-2"])
        self.assertFalse((self.t / "escape").exists())
        self.assertEqual(sorted(p.name for p in pathlib.Path(self.m.STORE).iterdir()), ["current", *self.versions()])

    def test_a_store_where_almost_nothing_can_be_read_is_not_taken(self):
        self.zip({"Old": app("Old")})
        self.refresh()
        self.zip({"A": "{", "B": "{", "C": app("C")})
        self.refresh("failed")
        self.assertEqual(sorted(self.apps()), ["old"])

    def test_a_full_disk_keeps_the_old_store(self):
        self.zip({"Old": app("Old")})
        self.refresh()
        before = self.versions()
        self.zip({"New": app("New")})
        real = self.m.store_write

        def full(path, body):
            if path.endswith("index.json"):
                raise OSError(errno.ENOSPC, "No space left on device")
            real(path, body)

        self.m.store_write = full
        self.assertIn("fuld", self.refresh("failed")["error"])
        self.assertEqual(self.versions(), before)
        self.assertEqual(sorted(self.apps()), ["old"])

    def test_power_cut_during_a_refresh_keeps_the_old_store_and_the_next_one_cleans_up(self):
        self.zip({"Old": app("Old")})
        self.refresh()
        self.zip({"New": app("New")})
        reply = self.cmd("store", "refresh")
        child = os.fork()
        if not child:
            try:
                self.m.store_icons = lambda *args: os._exit(9)
                self.m.run_job(self.m.load_conf(), reply["job"])
            finally:
                os._exit(0)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]), 9)
        self.assertEqual(sorted(self.apps()), ["old"])
        self.assertEqual(len(self.versions()), 2)
        self.m.settle_all(self.m.load_conf())
        self.assertEqual(self.m.read_job(reply["job"])["state"], "failed")
        self.refresh()
        self.assertEqual((sorted(self.apps()), len(self.versions())), (["new"], 1))

    def test_without_compose_nothing_starts(self):
        self.host.set(replies={"compose version": [1, ""]})
        self.assertIn("Installér", self.refused("store", "refresh"))

    def test_a_store_somebody_else_could_write_is_not_used(self):
        self.zip({"Good": app("Good")})
        self.refresh()
        (pathlib.Path(self.m.STORE) / "current" / "recipes" / "good.json").chmod(0o666)
        self.assertIn("butikken", self.refused("store", "get", "good"))

    def test_unknown_and_hostile_ids(self):
        for args in (["store", "get", "nope"], ["store", "get", "../x"], ["store", "nope"], ["store", "get"]):
            with self.subTest(args=args):
                self.refused(*args)


class Icons(StoreCase):
    def test_only_known_hosts_and_real_pictures(self):
        url = self.m.store_icon_url
        for bad in ("http://cdn.jsdelivr.net/x.png", "https://evil.example/x.png", "file:///etc/passwd", "https://127.0.0.1/x",
                    "https://cdn.jsdelivr.net:81/x.png", "https://user@cdn.jsdelivr.net/x.png", "https://cdn.jsdelivr.net/x?y=1", "", None, 5):
            self.assertIsNone(url(bad), bad)
        self.assertEqual(url(ICON.format("A")),
                         f"https://raw.githubusercontent.com/IceWhaleTech/CasaOS-AppStore/{self.m.STORE_TAG}/Apps/A/icon.svg")
        self.assertEqual(url("https://icon.casaos.io/main/all/jenkins.png"), "https://icon.casaos.io/main/all/jenkins.png")
        kind = self.m.store_icon_kind
        self.assertEqual((kind(PNG), kind(SVG), kind(b"RIFF0000WEBPxxxx"), kind(b"\xef\xbb\xbf<?xml?><svg/>")), ("png", "svg", "webp", "svg"))
        for bad in (b"<html><script>alert(1)</script>", b"GIF89a", b"", b"<?xml?><html/>", b"\xff\xd8\xff"):
            self.assertIsNone(kind(bad), bad)

    def test_an_app_with_a_bad_icon_is_still_there(self):
        self.icons["Bad"] = b"<html>"
        self.zip({"Bad": app("Bad"), "Gone": app("Gone", 8201, icon="https://evil.example/i.png")})
        self.refresh()
        self.assertEqual([a["icon"] for a in self.apps().values()], ["", ""])


class FromTheStore(StoreCase):
    def test_get_install_and_update(self):
        self.zip({"Jellyfin": app("Jellyfin", 8097)})
        self.refresh()
        shown = self.cmd("store", "get", "jellyfin")
        self.assertEqual((shown["name"], shown["level"], shown["tips"], shown["web"]["port"], shown["id_error"]),
                         ("Jellyfin", "ok", "Log in as admin", 8097, ""))
        self.assertIn("x-casaos", shown["compose"])
        job = self.job(self.cmd("stack", "install", stdin={"store_id": "jellyfin", "env": [{"service": "web", "key": "MODE", "value": "a"}]}))
        self.assertEqual(job["state"], "ok", job["error"])
        record = self.record("jellyfin")
        self.assertEqual((record["name"], record["store_id"], record["version"]), ("Jellyfin", "jellyfin", "1.0"))
        self.assertTrue(record["icon"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(record["paths"], [str(self.data / "jellyfin" / "data")])
        self.assertTrue(self.cmd("store", "list")["apps"][0]["installed"])
        self.assertIn("allerede", self.cmd("store", "get", "jellyfin")["id_error"])
        self.assertFalse(self.cmd("stack", "list")["stacks"][0]["update"])

        changed = web(image="nginx:1.30", ports=[{"target": 80, "published": "9999", "protocol": "tcp"}],
                      volumes=[{"type": "bind", "source": "/DATA/AppData/$AppID/data", "target": "/data"}])
        self.zip({"Jellyfin": app("Jellyfin", 9999, service=changed, version="2.0")})
        self.refresh()
        self.assertTrue(self.cmd("stack", "list")["stacks"][0]["update"])
        job = self.job(self.cmd("stack", "update", "jellyfin"))
        self.assertEqual(job["state"], "ok", job["error"])
        service = self.project("jellyfin")["services"]["web"]
        self.assertEqual((service["image"], service["environment"]["MODE"]), ("nginx:1.30", "a"))
        self.assertEqual(self.record("jellyfin")["claims"], [[8097, "tcp"]])  # the port the user has stays
        self.assertEqual(self.record("jellyfin")["paths"], [str(self.data / "jellyfin" / "data")])
        self.assertFalse(self.cmd("stack", "list")["stacks"][0]["update"])

    def test_an_update_that_asks_for_more_needs_a_yes(self):
        self.zip({"App": app("App")})
        self.refresh()
        self.job(self.cmd("stack", "install", stdin={"store_id": "app"}))
        more = web(network_mode="host", ports=[])
        self.zip({"App": app("App", 8500, service=more)})
        self.refresh()
        job = self.job(self.cmd("stack", "update", "app"))
        self.assertEqual(job["state"], "failed")
        self.assertIn("siger ja", job["error"])
        self.assertNotIn("network_mode", self.project("app")["services"]["web"])
        job = self.job(self.cmd("stack", "update", "app", "--accept"))
        self.assertEqual(job["state"], "ok", job["error"])
        self.assertEqual(self.project("app")["services"]["web"]["network_mode"], "host")

    def test_a_store_app_stays_installed_when_the_store_is_gone(self):
        self.zip({"App": app("App")})
        self.refresh()
        self.job(self.cmd("stack", "install", stdin={"store_id": "app"}))
        os.unlink(pathlib.Path(self.m.STORE) / "current")
        self.cmd("stack", "stop", "app")
        self.cmd("stack", "start", "app")
        job = self.job(self.cmd("stack", "edit", "app", stdin={"env": {"MODE": "x"}}))
        self.assertEqual(job["state"], "ok", job["error"])
        job = self.job(self.cmd("stack", "update", "app"))
        self.assertEqual(job["state"], "failed")
        self.assertEqual(self.running("app"), ["web"])


class Hoist(StoreCase):
    TEXT = """name: demo
services:
  web:
    image: nginx
    x-casaos:
      ports:
        - container: "80"
          description:
            en_US: The page

      volumes:
        - container: /data
    restart: always
  db:
    image: redis
x-casaos:
  main: web
"""

    def test_the_descriptions_under_a_service_are_copied_to_the_top(self):
        out = self.m.store_hoist(self.TEXT)
        self.assertTrue(out.startswith(self.TEXT.rstrip("\n")))
        added = out[len(self.TEXT.rstrip("\n")):]
        self.assertIn('x-kw-svc-web:\n  ports:\n    - container: "80"', added)
        self.assertIn("    - container: /data", added)
        self.assertNotIn("restart", added)
        self.assertNotIn("x-kw-svc-db", added)

    def test_other_layouts_are_left_alone(self):
        for text in ("{}", "services: {web: {image: x, x-casaos: {}}}", "x: 1\n", "services:\n  web:\n    image: x\n"):
            self.assertEqual(self.m.store_hoist(text), text)


if __name__ == "__main__":
    unittest.main()
