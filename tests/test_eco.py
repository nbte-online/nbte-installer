"""test_eco.py - nbtapp.ini parsing and dependency rules (nbt_eco), plus the real manifests in packages/."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import nbt_apps  # noqa: E402
import nbt_eco  # noqa: E402

REPO = os.path.normpath(os.path.join(HERE, "..", ".."))


def meta(provides="", requires="", optional=""):
    return nbt_eco.parse("provides=%s\nrequires=%s\noptional=%s\n" % (provides, requires, optional))


CAT = {
    "NetLink": {"title": "", "dir": "", "version": "1.1.0", "meta": meta("internet,wifi-info")},
    "Weather": {"title": "", "dir": "", "version": "0.1.0", "meta": meta("weather", "internet", "gps")},
    "Dash": {"title": "", "dir": "", "version": "1.0", "meta": meta("dash", "app:NetLink>=1.1,wifi-info", "esp32")},
    "Plain": {"title": "", "dir": "", "version": "1", "meta": None},
}

IN_MONOREPO = unittest.skipUnless(os.path.isdir(os.path.join(REPO, "apps")),
                                  "the apps are in the monorepo, not in nbte-installer")


class EcoTest(unittest.TestCase):
    def test_parse(self):
        m = nbt_eco.parse("# c\ntitle=X\nprovides= a , b\nrequires=app:NetLink>=1.1, internet\nfoo=bar\n")
        self.assertEqual(m["provides"], ["a", "b"])
        self.assertEqual(m["requires"], ["app:NetLink>=1.1", "internet"])
        self.assertEqual(m["optional"], [])
        with self.assertRaises(ValueError):
            nbt_eco.parse("provides=app:X\n")
        with self.assertRaises(ValueError):
            nbt_eco.parse("requires=Bad Cap\n")

    def test_web_page_name(self):
        self.assertEqual(nbt_eco.parse("web=index.html\n")["web"], "index.html")
        for bad in ("", "../x.html", "a/b.html", "index.js", ".html"):
            self.assertEqual(nbt_eco.parse("web=%s\n" % bad)["web"], "", bad)

    def test_site_texts(self):
        m = nbt_eco.parse("features=One | Two||\nfeatures_uk=Раз\ncolor=#112233,#AABBCC\n")
        self.assertEqual([m["features"], m["features_uk"], m["features_ru"]],
                         [["One", "Two"], ["Раз"], ["One", "Two"]])
        self.assertEqual(m["color"], ["#112233", "#AABBCC"])
        for bad in ("red,blue", "#112233", "#112233,#445566,#778899", "#112233,url(x)"):
            self.assertEqual(nbt_eco.parse("color=%s\n" % bad)["color"], [], bad)
        long = nbt_eco.parse("features=" + "|".join(["x" * 999] * 20))["features"]
        self.assertEqual((len(long), len(long[0])), (nbt_eco.FEATURES_MAX, nbt_eco.FEATURE_LENGTH))

    def test_version(self):
        self.assertTrue(nbt_eco.version_ok("1.10.0", "1.9"))
        self.assertFalse(nbt_eco.version_ok("1.0.9", "1.1"))
        self.assertFalse(nbt_eco.version_ok(None, "1"))
        self.assertTrue(nbt_eco.version_ok(None, None))

    def test_install_needs_app(self):
        p = nbt_eco.plan_install("Dash", CAT, {})
        self.assertFalse(p["ok"])
        self.assertEqual(p["apps"], [("app:NetLink>=1.1", ["NetLink"]), ("wifi-info", ["NetLink"])])
        self.assertEqual(p["optional"], [("esp32", [])])
        old = {"NetLink": {"version": "1.0.0"}}
        self.assertEqual(nbt_eco.plan_install("Dash", CAT, old)["apps"], [("app:NetLink>=1.1", ["NetLink"])])
        self.assertTrue(nbt_eco.plan_install("Dash", CAT, {"NetLink": {"version": "1.1.0"}})["ok"])
        self.assertFalse(nbt_eco.plan_install("Dash", CAT, {"NetLink": {"version": "1.1.0", "gone": True}})["ok"])

    def test_env_is_not_blocking(self):
        cat = dict(CAT, Gps={"title": "", "dir": "", "version": "1", "meta": meta("track", "gps")})
        p = nbt_eco.plan_install("Gps", cat, {}, {"gps": None})                       # no app brokers gps
        self.assertTrue(p["ok"])
        self.assertEqual(p["env"], [("gps", None)])

    def test_env_with_broker_installs_broker(self):
        p = nbt_eco.plan_install("Weather", CAT, {}, {"internet": None})
        self.assertFalse(p["ok"])
        self.assertEqual(p["apps"], [("internet", ["NetLink"])])                      # access comes from NetLink
        self.assertEqual(p["env"], [("internet", None)])                              # and a link on the spot
        p = nbt_eco.plan_install("Weather", CAT, {"NetLink": {"version": "1.1.0"}}, nbt_eco.env_from_info({"internet"}))
        self.assertTrue(p["ok"])
        self.assertEqual(p["env"], [("internet", True)])
        self.assertEqual(nbt_eco.dependents("NetLink", CAT, {"NetLink": {}, "Weather": {}}), ["Weather"])
        self.assertEqual(nbt_eco.dependents("NetLink", CAT, {"NetLink": {}}), [])

    def test_optional_env_hints_broker(self):
        cat = dict(CAT, Deck={"title": "", "dir": "", "version": "1", "meta": meta("installer", "", "internet")})
        p = nbt_eco.plan_install("Deck", cat, {}, {"internet": True})
        self.assertTrue(p["ok"])
        self.assertEqual(p["optional"], [("internet", ["NetLink"])])
        self.assertEqual(nbt_eco.plan_install("Deck", cat, {"NetLink": {}}, {"internet": True})["optional"], [])
        self.assertTrue(any("інтернет" in t for t in nbt_eco.describe("Weather", CAT, {})))

    def test_no_manifest_no_checks(self):
        self.assertEqual(nbt_eco.plan_install("Plain", CAT, {}), {"apps": [], "env": [], "optional": [], "ok": True})
        self.assertEqual(nbt_eco.describe("Plain", CAT, {}), [])

    def test_dependents(self):
        inst = {"NetLink": {"version": "1.1.0"}, "Dash": {"version": "1.0"}, "Weather": {"version": "0.1.0"}}
        self.assertEqual(nbt_eco.dependents("NetLink", CAT, inst), ["Dash", "Weather"])          # Weather: requires=internet, brokered by NetLink
        self.assertEqual(nbt_eco.dependents("Weather", CAT, inst), [])
        self.assertIn("від нього залежать: Dash, Weather", nbt_eco.describe("NetLink", CAT, inst))

    def test_merge_rows_carry_needs(self):
        rows = {r["name"]: r for r in nbt_apps.merge(CAT, {"NetLink": {"version": "1.1.0", "backups": 0, "gone": False}},
                                                     show_all=True)}
        self.assertTrue(rows["Dash"]["deps_ok"])
        self.assertFalse(rows["Plain"]["needs"])
        self.assertTrue(any("ESP32" in t for t in rows["Dash"]["needs"]))
        self.assertEqual(nbt_apps.parse_features("deck 1.2.0\nfeature internet\napp X 1 backups=0\n"), {"internet"})

    def test_catalog_reads_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "Deck")
            os.makedirs(d)
            for f, txt in (("Deck", "bin"), ("Deck.manifest", "<plugin/>"), ("nbtapp.ini", "title=App Installer\n"
                                                                                       "provides=installer\n")):
                with open(os.path.join(d, f), "w") as fh:
                    fh.write(txt)
            c = nbt_apps.catalog(t)
            self.assertEqual(c["Deck"]["title"], "App Installer")
            self.assertEqual(c["Deck"]["meta"]["provides"], ["installer"])

    @IN_MONOREPO
    def test_repo_manifests_parse(self):
        for app in ("Deck", "NetLink", "Weather", "RCDash", "RCBridge", "HeroSwap"):
            m = nbt_eco.load(os.path.join(REPO, "apps", nbt_apps.app_folder(app), "res"))
            self.assertIsNotNone(m, app)
            self.assertTrue(m["provides"], app)

    @IN_MONOREPO
    def test_the_head_unit_reads_its_keys_before_the_site_texts(self):
        """on the unit only the first 2047 bytes of nbtapp.ini are read (deck.c app_ini, nbte_apps.hpp)"""
        root = os.path.join(REPO, "apps")
        for app in sorted(os.listdir(root)):
            path = os.path.join(root, app, "res", "nbtapp.ini")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as source:
                text = source.read()
            own = text.split("\nfeatures=")[0]
            self.assertLess(len(own.encode()), 2047, app)
            rest = [line.split("=")[0] for line in text[len(own):].split("\n") if "=" in line]
            self.assertEqual([key for key in rest if not key.startswith("features")], [], app)

    def test_looks_are_the_themes_with_a_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            files = {"a--base.theme": "title\tA\nabout\tFirst.\npreview\ta.png\n", "a.png": "x",
                     "b--base.theme": "title\tB\npreview\tmissing.png\n",
                     "c--base.theme": "title\tC\npreview\t../a.png\n", "d--base.theme": "preview\ta.png\n"}
            for name, text in files.items():
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    f.write(text)
            self.assertEqual(nbt_eco.looks(folder), [{"title": "A", "about": "First.", "preview": "a.png"}])
        self.assertEqual(nbt_eco.looks(folder), [])

    def test_themes_are_listed_with_the_size_of_all_their_files(self):
        with tempfile.TemporaryDirectory() as folder:
            files = {"a--base.theme": "title\tA\nabout\tFirst.\npreview\ta.png\n", "a.png": "x", "a--red.theme": "xx",
                     "a--pictures.tar": "xyz", "b--pictures.tar": "no base", "Themes": "app"}
            for name, text in files.items():
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    f.write(text)
            (row,) = nbt_eco.themes(folder)
        self.assertEqual((row["id"], row["title"], row["about"]), ("a", "A", "First."))
        self.assertEqual(row["bytes"], len(files["a--base.theme"]) + 5)
        self.assertEqual([nbt_eco.theme_of(name) for name in ("a--red.theme", "Themes")], ["a", ""])

    @IN_MONOREPO
    def test_the_themes_app_shows_every_theme_it_ships(self):
        folder = os.path.join(REPO, "packages", "Themes")
        shipped = [n for n in os.listdir(folder) if n.endswith(".theme")]
        self.assertEqual(len(nbt_eco.looks(folder)), len(shipped))
        self.assertGreater(len(shipped), 0)

    @IN_MONOREPO
    def test_weather_needs_internet(self):
        self.assertEqual(nbt_eco.load(os.path.join(REPO, "apps", "weather", "res"))["requires"], ["internet"])


if __name__ == "__main__":
    unittest.main()
