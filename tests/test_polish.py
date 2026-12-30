#!/usr/bin/env python3
"""Small things from walking through every page: packed static files and English names of the machine's services."""
import gzip
import io
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webui"))
import server  # noqa: E402
import ui_shell  # noqa: E402


def fetch(path, accept=None):
    """(headers, body) as _serve_static sends them."""
    handler = server.Handler.__new__(server.Handler)
    handler.headers = {"Accept-Encoding": accept} if accept else {}
    sent = {}
    handler.send_response = lambda status: None
    handler.send_header = lambda name, value: sent.__setitem__(name, value)
    handler.end_headers = lambda: None
    handler._security_headers = lambda: None
    handler.wfile = io.BytesIO()
    handler._serve_static(path)
    return sent, handler.wfile.getvalue()


class PackedFiles(unittest.TestCase):
    def test_scripts_and_styles_are_packed_when_the_browser_can_take_it(self):
        for path in ("/static/app.js", "/static/app.css", "/static/page-home.js"):
            plain = ui_shell.STATIC_ASSETS[path][1]
            headers, body = fetch(path, "gzip, deflate, br")
            self.assertEqual(headers["Content-Encoding"], "gzip", path)
            self.assertEqual(headers["Vary"], "Accept-Encoding")
            self.assertEqual(int(headers["Content-Length"]), len(body))
            self.assertEqual(gzip.decompress(body), plain)

    def test_plain_without_the_header_and_pictures_and_font_are_left_alone(self):
        headers, body = fetch("/static/app.js")
        self.assertNotIn("Content-Encoding", headers)
        self.assertEqual(body, ui_shell.STATIC_ASSETS["/static/app.js"][1])
        headers, _ = fetch("/static/schibsted.woff2", "gzip")
        self.assertNotIn("Content-Encoding", headers)


class ServiceNames(unittest.TestCase):
    def test_every_service_name_from_setup_has_english(self):
        script = (ROOT / "scripts" / "setup-machine.sh").read_text(encoding="utf-8")
        names = re.findall(r'\("[\w.@-]+\.service", "([^"]+)", (?:True|False)\)', script)
        self.assertGreater(len(names), 8)
        words = ui_shell.english()
        danish = [name for name in names if re.search("[æøå]|Sundhed|Styring|Vagt|reserven", name)]
        self.assertTrue(danish)
        self.assertEqual([name for name in danish if name not in words], [])


if __name__ == "__main__":
    unittest.main()
