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

    @unittest.skipUnless(os.path.isdir(os.path.join(REPO, "apps")), "the apps are in the monorepo, not in nbte-installer")
    def test_repo_manifests_parse(self):
        for app in ("Deck", "NetLink", "Weather", "RCDash", "RCBridge", "HeroSwap"):
            m = nbt_eco.load(os.path.join(REPO, "apps", nbt_apps.app_folder(app), "res"))
            self.assertIsNotNone(m, app)
            self.assertTrue(m["provides"], app)
        self.assertEqual(nbt_eco.load(os.path.join(REPO, "apps", "weather", "res"))["requires"], ["internet"])


if __name__ == "__main__":
    unittest.main()
