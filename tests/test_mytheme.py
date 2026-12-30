"""Themes built on the installer's page: checked, kept on this computer and listed like our own packages."""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import http.server
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import nbt_apps  # noqa: E402
import nbt_mytheme  # noqa: E402
import nbt_web  # noqa: E402
from nbte import theme_editor  # noqa: E402


def theme_zip(name="Night Drive", **files):
    """The starter theme under another name; FILES replace or add files in it."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(theme_editor.starter_zip("4FA8FF", "38E1FF"))) as source, \
            zipfile.ZipFile(out, "w") as target:
        for path in source.namelist():
            data = source.read(path)
            if path.endswith("theme.json"):
                data = json.dumps(dict(json.loads(data), name=name)).encode()
            target.writestr(path, files.pop(os.path.basename(path).replace(".", "_"), data))
    return out.getvalue()


class KeepTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.scratch.name, "my-themes")

    def tearDown(self):
        self.scratch.cleanup()

    def test_a_theme_becomes_a_package_that_can_be_listed_opened_and_removed(self):
        data = theme_zip()
        app = nbt_mytheme.save(data, self.folder, {})
        self.assertEqual(app, "Theme_night_drive")
        own = nbt_mytheme.catalog(self.folder)
        self.assertTrue(own[app]["own"])
        row = nbt_mytheme.listing(own)[0]
        self.assertEqual((row["name"], row["title"]), (app, "Night Drive"))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, app, row["preview"])))
        self.assertEqual(nbt_mytheme.source(app, self.folder), data)
        nbt_mytheme.remove(app, self.folder)
        self.assertEqual(os.listdir(self.folder), [])

    def test_a_broken_theme_changes_nothing(self):
        app = nbt_mytheme.save(theme_zip(), self.folder, {})
        before = nbt_mytheme.source(app, self.folder)
        for bad in (b"not a zip", theme_zip(card_png=b"not a picture"), theme_zip(name="???")):
            with self.assertRaises(nbt_apps.AppError):
                nbt_mytheme.save(bad, self.folder, {})
        self.assertEqual(sorted(os.listdir(self.folder)), [app, app + ".zip"])
        self.assertEqual(nbt_mytheme.source(app, self.folder), before)

    def test_the_name_of_one_of_our_themes_is_refused(self):
        ours = {"Theme_night_drive": {"dir": self.scratch.name, "meta": {"theme": "night_drive"}}}
        with self.assertRaises(nbt_apps.AppError):
            nbt_mytheme.save(theme_zip(), self.folder, ours)

    def test_only_an_own_theme_can_be_opened_or_removed(self):
        nbt_mytheme.save(theme_zip(), self.folder, {})
        for name in ("..", "../my-themes", "", None):
            with self.assertRaises(ValueError):
                nbt_mytheme.remove(name, self.folder)


class PageTest(unittest.TestCase):
    """The same through the addresses the page calls."""

    def setUp(self):
        self.saved, self.scratch = nbt_web.S, tempfile.TemporaryDirectory()
        os.mkdir(os.path.join(self.scratch.name, "packages"))
        nbt_web.S = nbt_web.State(os.path.join(self.scratch.name, "packages"), os.path.join(self.scratch.name, "mine"))
        nbt_web.S.read_catalog()
        nbt_web.Handler.token = "key"
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), nbt_web.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        nbt_web.S = self.saved
        self.scratch.cleanup()

    def ask(self, path, body=None, token="key"):
        request = urllib.request.Request("http://127.0.0.1:%d%s" % (self.server.server_port, path), data=body,
                                         headers={"X-Token": token, "X-Lang": "en"})
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_the_page_builds_keeps_opens_and_deletes_a_theme(self):
        code, starter = self.ask("/api/theme-starter?accent=FF0000&second=00FF00")
        self.assertEqual((code, sorted(json.loads(starter))), (200, ["files", "roles", "theme"]))
        data = theme_zip()
        self.assertEqual(self.ask("/api/my-theme", data), (200, b'{"app": "Theme_night_drive"}'))
        state = json.loads(self.ask("/api/state?since=0")[1])
        self.assertEqual([row["title"] for row in state["my_themes"]], ["Night Drive"])
        self.assertIn("Theme_night_drive", [row["name"] for row in state["rows"]])
        self.assertEqual(self.ask("/api/my-theme?app=Theme_night_drive"), (200, data))
        self.assertEqual(self.ask("/api/my-theme/remove", b'{"name": "Theme_night_drive"}')[0], 200)
        self.assertEqual(json.loads(self.ask("/api/state?since=0")[1])["my_themes"], [])
        self.assertEqual(self.ask("/api/my-theme?app=Theme_night_drive")[0], 404)

    def test_a_refusal_says_why_in_the_language_of_the_page(self):
        code, answer = self.ask("/api/my-theme", b"nonsense")
        self.assertEqual(code, 400)
        self.assertIn("did not pass the check", json.loads(answer)["error"])
        code, answer = self.ask("/api/my-theme", bytes(nbt_mytheme.ZIP_MAX + 1))
        self.assertEqual(code, 413)
        self.assertIn("too large", json.loads(answer)["error"])

    def test_without_the_key_nothing_is_answered(self):
        for path, body in (("/api/theme-starter", None), ("/api/my-theme?app=x", None), ("/api/my-theme", theme_zip())):
            self.assertEqual(self.ask(path, body, token="other")[0], 403)


if __name__ == "__main__":
    unittest.main()
