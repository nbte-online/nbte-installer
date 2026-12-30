"""tests for nbt_engine.py: download from a local release, write to a "unit" that is a folder (FakeShellSSH)."""
import hashlib
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import nbt_apps  # noqa: E402
import nbt_engine  # noqa: E402
import nbt_web  # noqa: E402
from test_apps import FakeShellSSH  # noqa: E402

DATA = b"\x7fELF engine " * 50000
SHA = hashlib.sha256(DATA).hexdigest()
ENGINE = {"tag": "v1", "file": "wkscreen-" + SHA[:8], "bytes": len(DATA), "sha256": SHA}


class EngineTest(unittest.TestCase):
    """fetch() and install() against folders of this machine."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.release = self.root / "release" / "v1" / ENGINE["file"]
        self.release.parent.mkdir(parents=True)
        self.release.write_bytes(DATA)
        self.unit, self.backups = self.root / "unit", self.root / "backups"
        (self.root / "Plugins" / "Browser").mkdir(parents=True)
        self.lines = []

    def fetch(self):
        return nbt_engine.fetch(str(self.root / "cache"), self.lines.append, engine=ENGINE,
                                base=(self.root / "release").as_uri())

    def install(self, client=None, engine=ENGINE):
        ssh = nbt_apps.SshBootstrap("hu", "root", "pw", log=self.lines.append, plugins_dir=str(self.root / "Plugins"))
        ssh.client = client or FakeShellSSH()
        nbt_engine.install(ssh, self.fetch(), str(self.backups), engine=engine, folder=str(self.unit))
        return ssh.client

    def test_a_good_download_is_cached_and_a_damaged_one_is_refused(self):
        path = self.fetch()
        self.assertEqual(pathlib.Path(path).read_bytes(), DATA)
        self.release.unlink()
        self.assertEqual(self.fetch(), path)                  # from the cache
        self.release.write_bytes(DATA[:-1] + b"X")
        pathlib.Path(path).write_bytes(b"damaged")
        with self.assertRaisesRegex(nbt_apps.AppError, "does not match"):
            self.fetch()
        self.assertEqual([n for n in os.listdir(self.root / "cache") if n.endswith(".part")], [])

    def test_install_writes_the_engine_and_keeps_the_owner_lines(self):
        self.unit.mkdir()
        (self.unit / "engine.conf").write_text("exe=wkscreen-old\nurl=https://example.org/?a=b\nview=0 0 1280 480\n")
        (self.unit / "wkscreen-old").write_bytes(b"old")
        self.install()
        new = self.unit / ENGINE["file"]
        self.assertEqual(new.read_bytes(), DATA)
        self.assertTrue(os.access(new, os.X_OK))
        self.assertEqual((self.unit / "engine.conf").read_text(),
                         "exe=%s\nkind=screen\nurl=https://example.org/?a=b\nview=0 0 1280 480\n" % ENGINE["file"])
        self.assertTrue((self.unit / "wkscreen-old").exists())     # the way back
        (saved,) = self.backups.iterdir()
        self.assertIn("exe=wkscreen-old", (saved / "engine.conf").read_text())
        again = self.install()                                # nothing to do the second time
        self.assertFalse([c for c in again.log if c.startswith("cat > ")])

    def test_first_install_makes_the_folder_and_a_complete_conf(self):
        self.install()
        self.assertEqual((self.unit / "engine.conf").read_text(),
                         "exe=%s\nkind=screen\nview=0 0 1440 540\n" % ENGINE["file"])

    def test_a_short_write_leaves_the_old_engine_in_place(self):
        self.unit.mkdir()
        (self.unit / "engine.conf").write_text("exe=wkscreen-old\n")
        with self.assertRaisesRegex(nbt_apps.AppError, "nothing was replaced"):
            self.install(FakeShellSSH(corrupt=ENGINE["file"]))
        self.assertEqual(os.listdir(self.unit), ["engine.conf"])
        self.assertEqual((self.unit / "engine.conf").read_text(), "exe=wkscreen-old\n")

    def test_no_space_and_no_browser_are_refused_before_any_write(self):
        self.addCleanup(setattr, nbt_engine, "KEEP_FREE", nbt_engine.KEEP_FREE)
        nbt_engine.KEEP_FREE = 1 << 60
        client = FakeShellSSH()
        with self.assertRaisesRegex(nbt_apps.AppError, "not enough space"):
            self.install(client)
        (self.root / "Plugins" / "Browser").rmdir()
        with self.assertRaisesRegex(nbt_apps.AppError, "install the app first"):
            self.install(client)
        self.assertFalse([c for c in client.log if c.startswith("cat > ")])

    def test_space_is_asked_before_the_app_is_written(self):
        self.addCleanup(setattr, nbt_engine, "KEEP_FREE", nbt_engine.KEEP_FREE)
        nbt_engine.KEEP_FREE = 1 << 60
        ssh = nbt_apps.SshBootstrap("hu", "root", "pw", log=self.lines.append)
        ssh.client = FakeShellSSH()
        with self.assertRaisesRegex(nbt_apps.AppError, "not enough space"):
            nbt_engine.check_space(ssh, ENGINE, str(self.unit))       # the folder is not there yet
        self.unit.mkdir()
        (self.unit / ENGINE["file"]).write_bytes(DATA)
        nbt_engine.check_space(ssh, ENGINE, str(self.unit))           # the engine is there: no room needed

    def test_browser_over_ssh_brings_its_engine(self):
        steps = []

        class Unit:
            def __init__(self, *_a, **_k):
                pass

            def connect(self):
                steps.append("connect")

            def install(self, name, *_a):
                steps.append(name)

            def close(self):
                steps.append("close")

        def fetch(**_k):
            steps.append("fetch")
            return "engine"
        catalog = {n: {"dir": "/x", "version": "1"} for n in ("Browser", "Weather")}
        state = mock.Mock(catalog=catalog, ssh={"host": "hu", "user": "root", "password": "", "port": 22})
        with mock.patch.object(nbt_apps, "SshBootstrap", Unit), mock.patch.object(nbt_web, "S", state), \
                mock.patch.object(nbt_web, "check_deps"), mock.patch.object(nbt_web, "done"), \
                mock.patch.object(nbt_engine, "fetch", fetch), \
                mock.patch.object(nbt_engine, "check_space", lambda *_a: steps.append("space")), \
                mock.patch.object(nbt_engine, "install", lambda *_a, **_k: steps.append("engine")):
            nbt_web.job_app("install", "Browser", "ssh")
            self.assertEqual(steps, ["fetch", "connect", "space", "Browser", "engine", "close"])
            steps.clear()
            nbt_web.job_app("install", "Weather", "ssh")
            self.assertEqual(steps, ["connect", "Weather", "close"])
            steps.clear()
            with mock.patch.object(nbt_engine, "fetch", side_effect=nbt_apps.AppError("offline")), \
                    self.assertRaisesRegex(nbt_apps.AppError, "offline"):
                nbt_web.job_app("install", "Browser", "ssh")
            self.assertEqual(steps, [])                       # no download: the unit is not touched

    def test_free_space_of_a_qnx_df(self):
        class Unit:
            def run(self, _cmd):
                return 0, "/dev/hd0t179            4194304   1048576   3145728      25%  /var/\n", ""
        self.assertEqual(nbt_engine.free_bytes(Unit(), "/var/opt"), 3145728 * 1024)


if __name__ == "__main__":
    unittest.main()
