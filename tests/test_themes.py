"""All separate themes over SSH in one go (nbt_themes), against a folder of this computer in place of the unit."""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import nbt_apps  # noqa: E402
import nbt_themes  # noqa: E402
from test_apps import FakeShellSSH, make_app  # noqa: E402


class AllThemesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.packages, self.car, self.backups = (os.path.join(self.tmp.name, n) for n in ("packages", "car", "backups"))
        make_app(self.packages, "Themes", "0.3.4", "Themes")
        for theme in ("aurora", "gold", "sunset"):
            self.make_theme(self.packages, theme, "1.0.1")
        self.catalog = nbt_apps.catalog(self.packages)

    def make_theme(self, root, theme, version):
        folder = os.path.join(root, "Theme_" + theme)
        os.makedirs(folder)
        files = {"nbtapp.ini": "title=%s\ntheme=%s\nheadless=yes\nrequires=app:Themes>=0.3.4\n" % (theme, theme),
                 theme + "--base.theme": "look " + version, "version.txt": version + "\n"}
        for name, text in files.items():
            with open(os.path.join(folder, name), "w") as handle:
                handle.write(text)

    def session(self, client=None):
        session = nbt_apps.SshBootstrap("hu", "root", "pw", log=lambda _line: None, plugins_dir=self.car)
        session.client = client or FakeShellSSH()
        return session

    def install(self, session=None, **more):
        return nbt_themes.install_missing(session or self.session(), self.catalog, self.backups, **more)

    def test_installs_missing_and_older_themes_only(self):
        make_app(self.car, "Themes", "0.3.4")
        self.make_theme(self.car, "gold", "1.0.0")
        self.make_theme(self.car, "sunset", "1.0.1")
        steps = []
        self.assertEqual(self.install(progress=lambda *step: steps.append(step)), ["Theme_aurora", "Theme_gold"])
        self.assertEqual(steps, [(0, 2), (1, 2), (2, 2)])
        with open(os.path.join(self.car, "Theme_gold", "gold--base.theme")) as handle:
            self.assertEqual(handle.read(), "look 1.0.1")
        self.assertTrue(any(name.startswith("Theme_gold") for name in os.listdir(self.backups)))
        self.assertEqual(self.install(), [])

    def test_writes_nothing_without_a_fitting_themes_app(self):
        os.makedirs(self.car)
        with self.assertRaises(nbt_apps.AppError):
            self.install()
        make_app(self.car, "Themes", "0.3.3")
        with self.assertRaises(nbt_apps.AppError):
            self.install()
        self.assertEqual(os.listdir(self.car), ["Themes"])

    def test_writes_nothing_without_room(self):
        make_app(self.car, "Themes", "0.3.4")
        with mock.patch("nbt_engine.free_bytes", return_value=1 << 20), self.assertRaises(nbt_apps.AppError):
            self.install()
        self.assertEqual(os.listdir(self.car), ["Themes"])

    def test_a_broken_run_goes_on_from_the_theme_it_stopped_at(self):
        make_app(self.car, "Themes", "0.3.4")
        with self.assertRaises(nbt_apps.AppError):
            self.install(self.session(FakeShellSSH(corrupt="gold--base")))
        self.assertEqual(self.install(), ["Theme_gold", "Theme_sunset"])


if __name__ == "__main__":
    unittest.main()
