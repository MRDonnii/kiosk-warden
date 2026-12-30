"""The arranged home screen: what is kept, what is refused, broken files and the fetching of shortcut pictures."""

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
import api_areas  # noqa: E402
import api_home  # noqa: E402
import ui_shell  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def shortcut(**more):
    return {"id": "abcd1234", "name": "Printer", "url": "http://192.168.1.40", "letter": "", "color": 1, "picture": "", **more}


class Base(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = temporary.name
        patch = mock.patch.object(api_home, "DIR", self.dir)
        patch.start()
        self.addCleanup(patch.stop)

    def save(self, layout, rev=None):
        return api_home.save({"rev": api_home.load()["rev"] if rev is None else rev, "layout": layout})[0]


class LayoutTest(Base):
    def test_nothing_saved_is_the_standard_screen_with_the_new_cards_off(self):
        now = api_home.load()
        self.assertEqual((now["rev"], now["broken"], now["layout"]["order"]), (0, False, []))
        cards = now["layout"]["cards"]
        self.assertEqual([name for name, on in cards.items() if on], ["screen", "reserve", "memory", "disk", "servers", "care"])
        # the last two only show once watching or care has been turned on (see page_home.JS)

    def test_saved_arrangement_comes_back(self):
        layout = {"order": ["f:fold0001", "app:plex", "s:abcd1234", "page:vms"], "hidden": ["app:x"],
                  "folders": [{"id": "fold0001", "name": "Medier", "items": ["app:jellyfin"]}],
                  "names": {"app:plex": "Film"}, "shortcuts": [shortcut()], "cards": {"load": True, "screen": False}}
        self.assertTrue(self.save(layout)["ok"])
        now = api_home.load()["layout"]
        for key in ("order", "hidden", "folders", "names", "shortcuts"):
            self.assertEqual(now[key], layout[key], key)
        self.assertEqual((now["cards"]["load"], now["cards"]["screen"], now["cards"]["disk"]), (True, False, True))
        self.assertEqual(os.stat(os.path.join(self.dir, api_home.FILE)).st_mode & 0o777, 0o600)

    def test_an_old_page_cannot_overwrite_a_newer_save(self):
        self.assertTrue(self.save({"order": ["app:a"]})["ok"])
        answer = self.save({"order": ["app:b"]}, rev=0)
        self.assertTrue(answer["stale"])
        self.assertEqual(answer["saved"]["layout"]["order"], ["app:a"])

    def test_only_plain_web_addresses(self):
        for good in ("http://192.168.1.40", "https://nas.home:5000/a?b=1#c", "http://[fd00::1]:80/", "HTTP://printer"):
            self.assertEqual(api_home.web_address(good), good)
        for bad in ("javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "//host/x", "http://", "http://a b",
                    "http://user:pw@host/", "http://host:99999", "http://ho\nst", "http:\\\\host", "ftp://host", "http://<x>", 5, None):
            self.assertIsNone(api_home.web_address(bad), bad)
        answer = self.save({"shortcuts": [shortcut(url="javascript:alert(1)")]})
        self.assertFalse(answer["ok"])
        self.assertEqual(api_home.load()["rev"], 0)

    def test_hostile_values_are_refused_or_dropped(self):
        for layout in ({"order": "x"}, {"order": ["../etc"]}, {"order": [1]}, {"names": {"app:a": "x" * 41}},
                       {"folders": [{"id": "../..", "items": []}]}, {"shortcuts": [1]}, {"cards": []},
                       {"order": ["app:a%d" % n for n in range(301)]}):
            self.assertFalse(self.save(layout)["ok"], layout)
        self.assertEqual(api_home.save({"rev": "0", "layout": {}})[1], 400)
        layout, _ = api_home.clean({"shortcuts": [shortcut(picture="../../x", color=99, letter="abcdefgh")]})
        self.assertEqual([layout["shortcuts"][0][k] for k in ("picture", "color", "letter")], ["", 0, ""])

    def test_an_icon_is_in_one_place_only(self):
        layout, _ = api_home.clean({"order": ["app:a", "app:b", "app:a"], "folders": [
            {"id": "fold0001", "name": "x", "items": ["app:a", "f:fold0002"]}, {"id": "fold0002", "name": "y", "items": ["app:a"]}]})
        self.assertEqual(layout["order"], ["app:b"])
        self.assertEqual([f["items"] for f in layout["folders"]], [["app:a"]])

    def test_a_broken_file_is_told_and_kept_and_never_stops_the_page(self):
        path = os.path.join(self.dir, api_home.FILE)
        for content in (b"{", b"\xff\xfe", b"[]", b'{"rev":1}', b"[" * 50000, b"x" * 200000,
                        json.dumps({"rev": 3, "layout": {"order": ["app:a", "nonsense"]}}).encode()):
            pathlib.Path(path).write_bytes(content)
            now = api_home.load()
            self.assertTrue(now["broken"], content[:20])
        self.assertEqual(now["layout"]["order"], ["app:a"])  # what could be read is still used
        self.assertTrue(self.save({"order": ["app:b"]})["ok"])
        self.assertTrue(os.path.exists(path + ".broken"))
        self.assertFalse(api_home.load()["broken"])

    def test_a_link_or_a_pipe_is_not_followed(self):
        secret = os.path.join(self.dir, "secret")
        pathlib.Path(secret).write_text(json.dumps({"rev": 1, "layout": {"order": ["app:secret"]}}))
        path = os.path.join(self.dir, api_home.FILE)
        os.symlink(secret, path)
        self.assertEqual((api_home.load()["layout"]["order"], api_home.load()["broken"]), ([], True))
        os.unlink(path)
        os.mkfifo(path)
        self.assertTrue(api_home.load()["broken"])

    def test_restore_default_is_newer_than_what_was(self):
        self.save({"order": ["app:a"], "shortcuts": [shortcut()]})
        old = api_home.load()["rev"]
        answer = api_home.reset({})[0]
        self.assertEqual(answer["saved"]["layout"], api_home.standard())
        self.assertGreater(answer["saved"]["rev"], old)


class PictureTest(Base):
    def fetch(self, replies, **more):
        with mock.patch.object(api_home, "_request", side_effect=replies) as request:
            answer = api_home.fetch_icon({"url": "http://192.168.1.40/logo.png", **more})[0]
        return answer, [call.args[0] for call in request.call_args_list]

    def test_a_picture_is_stored_and_read_back(self):
        answer, _ = self.fetch([(200, None, PNG)])
        self.assertTrue(answer["ok"])
        got = api_home.get_picture({"id": [answer["picture"]["id"]]})[0]
        self.assertEqual(got["picture"]["data"], answer["picture"]["data"])
        self.assertTrue(got["picture"]["data"].startswith("data:image/png;base64,"))

    def test_only_small_pictures(self):
        for body, why in ((b"<svg onload=x>", api_home.NOT_PICTURE), (b"<html>", api_home.NOT_PICTURE),
                          (PNG + b"0" * api_home.MAX_PICTURE, api_home.TOO_BIG)):
            self.assertEqual(self.fetch([(200, None, body)])[0]["error"], why)
        self.assertEqual(self.fetch([(404, None, b"")])[0]["error"], api_home.NOT_THERE)

    def test_moves_are_checked_like_the_first_address(self):
        answer, asked = self.fetch([(302, "/b.png", b""), (200, None, PNG)])
        self.assertTrue(answer["ok"])
        self.assertEqual(asked[1], "http://192.168.1.40/b.png")
        self.assertEqual(self.fetch([(302, "file:///etc/passwd", b"")])[0]["error"], api_home.BAD_URL)
        self.assertEqual(self.fetch([(302, "/x", b"")] * 4)[0]["error"], api_home.NOT_THERE)

    def test_the_pages_own_icon(self):
        answer, asked = self.fetch([(404, None, b""), (200, None, PNG)], site=True)
        self.assertTrue(answer["ok"])
        self.assertEqual(asked, ["http://192.168.1.40/apple-touch-icon.png", "http://192.168.1.40/favicon.ico"])

    def test_the_machine_itself_is_never_asked(self):
        for address in ("127.0.0.1", "0.0.0.0", "169.254.169.254", "::1", "::ffff:127.0.0.1", "224.0.0.1"):
            with mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (address, 80))]):
                with self.assertRaises(api_home.Bad, msg=address):
                    api_home._addresses("x", 80)
        with mock.patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("192.168.1.40", 80))]):
            self.assertEqual(str(api_home._addresses("x", 80)[0]), "192.168.1.40")

    def test_a_picture_name_is_never_a_path(self):
        for name in ("../kiosk.conf", "", "p-" + "0" * 19, "/etc/passwd"):
            self.assertEqual(api_home.get_picture({"id": [name]})[1], 400)


class PageTest(Base):
    def render(self):
        ctx = ui_shell.Context(mock.Mock(current_version=lambda: "0"), {}, "/")
        ctx.extra.update(pages=ui_shell.PAGES, square=ui_shell.square)
        return ui_shell.page_home.render(ctx)

    def test_the_addresses_are_answered(self):
        self.assertIn("/api/home/layout", api_areas.GET)
        self.assertIn(("home", "save"), api_areas.ACTIONS)

    def test_names_travel_in_a_value_and_cannot_break_out_of_it(self):
        self.save({"names": {"app:a": '"><script>x</script>'}})
        html = self.render()
        self.assertNotIn("<script>x", html)
        self.assertRegex(html, r'id="hmLayout" value="[^"]*&lt;script&gt;')

    def test_new_cards_are_hidden_until_chosen(self):
        html = self.render()
        for ident in ("hmLoad", "hmVms", "hmEvents"):
            self.assertRegex(html, r'id="%s" hidden' % ident)
        self.assertNotRegex(html, r'id="hmScreenBox" hidden')
        self.save({"cards": {"load": True, "screen": False}})
        html = self.render()
        self.assertNotRegex(html, r'id="hmLoad" hidden')
        self.assertRegex(html, r'id="hmScreenBox" hidden')


if __name__ == "__main__":
    unittest.main()
