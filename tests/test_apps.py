"""tests for nbt_apps.py (installer logic) and a hidden-window smoke test of nbt_installer.py.
python3 -m unittest discover -s tests   (the GUI test is skipped where Tk is missing)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import nbt_apps  # noqa: E402

INFO = """deck 1.0.0
app OtherApp 2026-11-25 d930e2e+ c backups=0
app HeroSwap - backups=0
app Deck 1.0.0 backups=1
app RCDash 1.0.0 backups=2
gone RCBridge backups=1
"""


def rd(path, mode="r"):
    with open(path, mode) as fh:
        return fh.read()


def make_app(root, name, version=None, title="Nice App", exe=True):
    d = os.path.join(root, name)
    os.makedirs(d)
    for f, data in ((name, b"\x7fELF" + name.encode()), (name + ".manifest", b"<plugin/>"),
                    (name + ".xml", ('<pluginApps><pluginApp applicationType="X" text="%s">' % title).encode()),
                    (name.lower() + "-qnx", b"\x7fELF daemon")):
        with open(os.path.join(d, f), "wb") as fh:
            fh.write(data)
    if exe:
        os.chmod(os.path.join(d, name), 0o755)
    if version:
        with open(os.path.join(d, "version.txt"), "w") as fh:
            fh.write(version + "\n")
    return d


class _Chan:
    def __init__(self, rc):
        self.rc = rc

    def recv_exit_status(self):
        return self.rc

    def shutdown_write(self):
        pass


class _Out:
    def __init__(self, data, rc):
        self.data, self.channel = data, _Chan(rc)

    def read(self, _size=-1):
        data, self.data = self.data, b""
        return data


class _In:
    def __init__(self, owner):
        self.owner, self.buf, self.channel = owner, b"", self

    def write(self, b):
        self.buf += b

    def shutdown_write(self):
        self.owner.feed(self.buf)


class FakeShellSSH:
    """paramiko.SSHClient stand-in: runs each command with /bin/sh on this machine (lazily, so stdin can be fed)."""

    def __init__(self, corrupt=None):
        self.corrupt = corrupt
        self.log = []

    def exec_command(self, cmd, timeout=None):
        self.log.append(cmd)
        holder = {}

        def run(data=b""):
            if self.corrupt and cmd.startswith("cat > ") and self.corrupt in cmd:
                data = data[:-1]                            # a silently short write
            p = subprocess.run(["/bin/sh", "-c", cmd], input=data, capture_output=True)
            holder.update(out=p.stdout, err=p.stderr, rc=p.returncode)

        class Lazy(_Out):
            def __init__(s, key):
                s.key = key
                s.channel = s

            def read(s, _size=-1):
                if "rc" not in holder:
                    run()
                data, holder[s.key] = holder[s.key], b""
                return data

            def recv_exit_status(s):
                if "rc" not in holder:
                    run()
                return holder["rc"]

        class Stdin(_In):
            def feed(s, b):
                run(b)

        stdin = Stdin(None)
        stdin.owner = stdin
        return stdin, Lazy("out"), Lazy("err")

    def close(self):
        pass


class CatalogTest(unittest.TestCase):
    def test_catalog_reads_versions_titles_and_skips_others(self):
        with tempfile.TemporaryDirectory() as t:
            make_app(t, "RCDash", "1.1.0", "RaceChrono Display")
            make_app(t, "HeroSwap", None, "Hero Image")
            make_app(t, "OtherApp", "2026", "Someone Else")     # third-party: not in OURS
            os.makedirs(os.path.join(t, "Deck"))                  # no manifest: skipped
            cat = nbt_apps.catalog(t)
            self.assertEqual(sorted(cat), ["HeroSwap", "RCDash"])
            self.assertEqual(cat["RCDash"]["version"], "1.1.0")
            self.assertEqual(cat["RCDash"]["title"], "RaceChrono Display")
            self.assertEqual(cat["HeroSwap"]["version"], "dev")
            self.assertIn("OtherApp", nbt_apps.catalog(t, names=None))

    def test_theme_packages_come_after_the_apps(self):
        with tempfile.TemporaryDirectory() as root:
            for name, text in (("Theme_gold", "title=Gold\ntheme=gold\nheadless=yes\n"),
                               ("Theme_fake", "title=No theme\nheadless=yes\n"),
                               ("UiLab", "title=UI Lab\nheadless=yes\n")):
                os.makedirs(os.path.join(root, name))
                with open(os.path.join(root, name, "nbtapp.ini"), "w", encoding="utf-8") as f:
                    f.write(text)
                with open(os.path.join(root, name, "version.txt"), "w", encoding="utf-8") as f:
                    f.write("1.0.0\n")
            cat = nbt_apps.catalog(root)
        self.assertEqual(sorted(cat), ["Theme_gold", "UiLab"])
        rows = nbt_apps.merge(cat, {"Theme_of_a_user": {"version": "1.0", "backups": 0, "gone": False}})
        self.assertEqual([(r["name"], r["theme"]) for r in rows], [("UiLab", False), ("Theme_gold", True)])

    def test_catalog_takes_a_web_app_with_its_page(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("Dial", "Empty"):
                os.makedirs(os.path.join(root, name))
                with open(os.path.join(root, name, "nbtapp.ini"), "w") as fh:
                    fh.write("title=%s\nweb=index.html\n" % name)
            with open(os.path.join(root, "Dial", "index.html"), "w") as fh:
                fh.write("<p>")
            self.assertEqual(list(nbt_apps.catalog(root, names=("Dial", "Empty"))), ["Dial"])

    def test_parse_info_versions_with_spaces(self):
        deck, apps = nbt_apps.parse_info(INFO)
        self.assertEqual(deck, "1.0.0")
        self.assertEqual(apps["OtherApp"]["version"], "2026-11-25 d930e2e+ c")
        self.assertIsNone(apps["HeroSwap"]["version"])
        self.assertEqual(apps["RCDash"], {"version": "1.0.0", "backups": 2, "gone": False})
        self.assertEqual(apps["RCBridge"], {"version": None, "backups": 1, "gone": True})

    def test_merge_states_and_buttons(self):
        cat = {"RCDash": {"dir": "x", "version": "1.1.0", "title": "RC"},
               "Deck": {"dir": "y", "version": "1.0.0", "title": "AI"},
               "RCBridge": {"dir": "z", "version": "dev", "title": "OBD"}}
        _, inst = nbt_apps.parse_info(INFO)
        rows = {r["name"]: r for r in nbt_apps.merge(cat, inst)}
        self.assertEqual(rows["RCDash"]["state"], nbt_apps.UPDATE)
        self.assertEqual(rows["Deck"]["state"], nbt_apps.UP_TO_DATE)
        self.assertFalse(rows["Deck"]["can_remove"])
        self.assertEqual(rows["RCBridge"]["state"], nbt_apps.REMOVED)
        self.assertTrue(rows["RCBridge"]["can_rollback"] and rows["RCBridge"]["can_install"])
        self.assertFalse(rows["RCBridge"]["can_remove"])
        self.assertEqual(rows["RCBridge"]["car"], "")
        _, inst2 = nbt_apps.parse_info("deck 1.0.0\napp HeroSwap - backups=0\n")
        cat2 = {"HeroSwap": {"dir": "h", "version": "dev", "title": "H"}, "RCDash": cat["RCDash"]}
        rows2 = {r["name"]: r for r in nbt_apps.merge(cat2, inst2)}
        self.assertEqual(rows2["HeroSwap"]["state"], nbt_apps.INSTALLED)
        self.assertEqual(rows2["RCDash"]["state"], nbt_apps.NOT_INSTALLED)
        self.assertEqual(rows["HeroSwap"]["state"], nbt_apps.CAR_ONLY)
        self.assertTrue(rows["RCDash"]["can_rollback"])
        self.assertNotIn("OtherApp", rows)
        self.assertIn("OtherApp", {r["name"] for r in nbt_apps.merge(cat, inst, show_all=True)})
        self.assertTrue(all(r["state"] == nbt_apps.UNKNOWN for r in nbt_apps.merge(cat, None)))

    def test_development_app_is_shown_but_not_installable(self):
        cat = {"PlayNav": {"dir": "p", "version": "dev", "title": "CarPlay Hints",
                           "meta": {"provides": ["carplay-hints"], "requires": [], "optional": [],
                                    "development": True}}}
        _, inst = nbt_apps.parse_info("deck 1.0.0\n")            # connected, PlayNav not on the car
        row = {r["name"]: r for r in nbt_apps.merge(cat, inst)}["PlayNav"]
        self.assertEqual(row["state"], nbt_apps.IN_DEVELOPMENT)
        self.assertFalse(row["can_install"])
        # before a connection it still reads as in development, not the plain "?"
        row_none = {r["name"]: r for r in nbt_apps.merge(cat, None)}["PlayNav"]
        self.assertEqual(row_none["state"], nbt_apps.IN_DEVELOPMENT)
        self.assertFalse(row_none["can_install"])


class SshBootstrapTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.car = os.path.join(self.t.name, "car", "Plugins")
        self.src = os.path.join(self.t.name, "pkgs")
        self.bk = os.path.join(self.t.name, "backups")
        self.lines = []
        self.app = make_app(self.src, "Deck", "1.0.0", "App Installer")

    def tearDown(self):
        self.t.cleanup()

    def boot(self, client):
        s = nbt_apps.SshBootstrap("hu", "root", "pw", log=self.lines.append, plugins_dir=self.car)
        s.client = client
        return s

    def test_install_update_backup_remove(self):
        s = self.boot(FakeShellSSH())
        s.install("Deck", self.app, self.bk)
        dest = os.path.join(self.car, "Deck")
        self.assertEqual(sorted(os.listdir(dest)), sorted(os.listdir(self.app)))
        self.assertTrue(os.access(os.path.join(dest, "Deck"), os.X_OK))
        self.assertTrue(os.access(os.path.join(dest, "deck-qnx"), os.X_OK))
        self.assertFalse(os.path.exists(self.bk))                     # nothing to back up the first time
        with open(os.path.join(self.app, "version.txt"), "w") as fh:
            fh.write("1.0.1\n")
        s.install("Deck", self.app, self.bk)                          # update: old copy backed up first
        (b,) = os.listdir(self.bk)
        man = json.loads(rd(os.path.join(self.bk, b, "manifest.json")))
        self.assertEqual(len(man["files"]), 5)
        self.assertEqual(rd(os.path.join(self.bk, b, "version.txt")), "1.0.0\n")
        self.assertEqual(rd(os.path.join(dest, "version.txt")), "1.0.1\n")
        s.remove("Deck", self.bk)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(len(os.listdir(self.bk)), 2)                 # update backup + removal backup, never merged
        self.assertTrue(any(os.path.exists(os.path.join(self.bk, d, "deck-qnx")) for d in os.listdir(self.bk)))

    def test_an_app_takes_its_changes_back_before_it_is_removed(self):
        s, dest = self.boot(FakeShellSSH()), os.path.join(self.car, "Deck")
        with open(os.path.join(self.app, "nbtapp.ini"), "w") as fh:
            fh.write("title=Test\nbefore_remove=undo-qnx restore\n")
        for code in (1, 0):
            with open(os.path.join(self.app, "undo-qnx"), "w") as fh:
                fh.write("#!/bin/sh\n[ \"$1\" = restore ] || exit 0\necho no copy >&2\nexit %d\n" % code)
            s.install("Deck", self.app, self.bk)
            if code:
                with self.assertRaisesRegex(nbt_apps.AppError, "not removed: no copy"):
                    s.remove("Deck", self.bk)
                self.assertTrue(os.path.exists(os.path.join(dest, "version.txt")))
            else:
                s.remove("Deck", self.bk)
        self.assertFalse(os.path.exists(dest))

    def test_only_the_chosen_themes_go_to_the_car(self):
        for name in ("a--base.theme", "a--preview.png", "b--base.theme", "b--pictures.tar"):
            with open(os.path.join(self.app, name), "w") as fh:
                fh.write(name)
        dest = os.path.join(self.car, "Deck")
        s = self.boot(FakeShellSSH())
        s.install("Deck", self.app, self.bk, ["a"])
        self.assertEqual([n for n in sorted(os.listdir(dest)) if "--" in n], ["a--base.theme", "a--preview.png"])
        self.assertIn("deck-qnx", os.listdir(dest))
        s.install("Deck", self.app, self.bk, ["b"])
        self.assertEqual([n for n in sorted(os.listdir(dest)) if "--" in n], ["b--base.theme", "b--pictures.tar"])
        (copy,) = os.listdir(self.bk)
        self.assertIn("a--base.theme", os.listdir(os.path.join(self.bk, copy)))

    def test_a_theme_the_new_version_does_not_bring_stays_on_the_car(self):
        """It is not in the list the owner ticks, so nobody asked to remove it; it may be the one in use."""
        dest = os.path.join(self.car, "Deck")
        s = self.boot(FakeShellSSH())
        for name in ("old--base.theme", "old--pictures.tar", "a--base.theme"):
            with open(os.path.join(self.app, name), "w") as fh:
                fh.write(name)
        s.install("Deck", self.app, self.bk, ["old", "a"])
        for name in ("old--base.theme", "old--pictures.tar"):
            os.remove(os.path.join(self.app, name))
        with open(os.path.join(self.app, "b--ice.theme"), "w") as fh:
            fh.write("title\tB ice\n")
        s.install("Deck", self.app, self.bk, ["b"])
        self.assertEqual([n for n in sorted(os.listdir(dest)) if "--" in n],
                         ["b--ice.theme", "old--base.theme", "old--pictures.tar"])

    def test_a_theme_package_the_themes_app_covers_is_offered_only_where_it_is_installed(self):
        cat = tempfile.mkdtemp(dir=self.src)
        for app, theme, files in (("Themes", "", ("gold--base.theme", "amber--ice.theme")),
                                  ("Theme_gold", "gold", ("gold--base.theme",)),
                                  ("Theme_amber", "amber", ("amber--base.theme", "amber--ice.theme"))):
            folder = os.path.join(cat, app)
            os.mkdir(folder)
            for name in files:
                with open(os.path.join(folder, name), "w") as fh:
                    fh.write("title\t%s\npreview\ta.png\n" % name.split(".")[0])
            with open(os.path.join(folder, "nbtapp.ini"), "w") as fh:
                fh.write("title=%s\n%s" % (app, "theme=%s\nheadless=yes\n" % theme if theme else "headless=yes\n"))
            with open(os.path.join(folder, "version.txt"), "w") as fh:
                fh.write("1.0\n")
        found = nbt_apps.catalog(cat, None)
        self.assertEqual(nbt_apps.built_in_themes(found), {"Theme_gold"})
        car = {"Themes": {"version": "1.0", "backups": 0, "gone": False}}
        self.assertEqual({r["name"] for r in nbt_apps.merge(found, car)}, {"Themes", "Theme_amber"})
        car["Theme_gold"] = dict(car["Themes"])
        self.assertEqual({r["name"] for r in nbt_apps.merge(found, car)}, {"Themes", "Theme_amber", "Theme_gold"})
        words = {row["id"]: row["title"] for row in nbt_apps.nbt_eco.themes(os.path.join(cat, "Themes"))}
        self.assertEqual(words["amber"], "amber--ice")           # no base there: the words of the variant

    def test_a_package_with_one_theme_needs_no_program(self):
        source = os.path.join(self.src, "Theme_amber")
        os.makedirs(source)
        for name, text in (("nbtapp.ini", "title=Amber\ntheme=amber\nheadless=yes\n"), ("version.txt", "1.0\n")):
            with open(os.path.join(source, name), "w") as fh:
                fh.write(text)
        s = self.boot(FakeShellSSH())
        with self.assertRaises(nbt_apps.AppError):
            s.install("Theme_amber", source, self.bk)                 # says it is a theme, brings none
        with open(os.path.join(source, "amber--base.theme"), "w") as fh:
            fh.write("title\tAmber\n")
        s.install("Theme_amber", source, self.bk)
        self.assertIn("amber--base.theme", os.listdir(os.path.join(self.car, "Theme_amber")))
        self.assertEqual(nbt_apps.catalog(self.src, None)["Theme_amber"]["meta"]["theme"], "amber")

    def test_helper_daemons_stopped_before_update(self):
        with open(os.path.join(self.app, "weatherd"), "wb") as fh:          # a helper not named *-qnx
            fh.write(b"\x7fELF helper")
        s = self.boot(FakeShellSSH())
        s.install("Deck", self.app, self.bk)
        client = FakeShellSSH()
        s.client = client
        s.install("Deck", self.app, self.bk)
        slays = [c for c in client.log if "slay" in c]
        self.assertTrue(any("slay -f 'weatherd'" in c for c in slays), slays)
        self.assertFalse(any("slay -f 'Deck'" in c or "manifest" in c or "version" in c for c in slays), slays)
        self.assertTrue(any(c.endswith("deck-qnx' stop; true") for c in client.log))

    def test_short_write_is_caught_and_nothing_replaced(self):
        s = self.boot(FakeShellSSH())
        s.install("Deck", self.app, self.bk)
        before = rd(os.path.join(self.car, "Deck", "Deck"), "rb")
        with open(os.path.join(self.app, "Deck"), "wb") as fh:
            fh.write(b"\x7fELF new build")
        bad = self.boot(FakeShellSSH(corrupt="/.Deck.part"))
        with self.assertRaises(nbt_apps.AppError):
            bad.install("Deck", self.app, self.bk)
        self.assertEqual(rd(os.path.join(self.car, "Deck", "Deck"), "rb"), before)
        self.assertFalse([n for n in os.listdir(os.path.join(self.car, "Deck")) if n.endswith(".part")])

    def test_bad_names_refused(self):
        s = self.boot(FakeShellSSH())
        with self.assertRaises(nbt_apps.AppError):
            s.install("../etc", self.app, self.bk)
        with self.assertRaises(nbt_apps.AppError):
            s.remove("Nope", self.bk)


if __name__ == "__main__":
    unittest.main()
