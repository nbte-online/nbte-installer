#!/usr/bin/env python3
"""test_web.py - nbt_web.py (the web installer backend) end to end over its HTTP API: the real App Installer daemon
(apps/deck/build/deck-host) in temp dirs, the iDrive screen emulated through its state files (as test_deck.py does).

    python3 installer/tests/test_web.py -v        (after apps/deck/build.sh)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
INST = os.path.dirname(HERE)
# these tests drive the real App Installer daemon (Deck): apps/deck of the monorepo, or a checkout of nbte-deck
# named by NBTE_DECK; without one the module is skipped (the installer itself does not need Deck's sources)
DECK = os.environ.get("NBTE_DECK") or os.path.join(INST, "..", "apps", "deck")
if not os.path.isfile(os.path.join(DECK, "tests", "test_deck.py")):
    raise unittest.SkipTest("no Deck sources: set NBTE_DECK to a checkout of nbte-deck")
sys.path.insert(0, os.path.join(DECK, "tests"))
from test_deck import DAEMON, Screen, free_udp_port  # noqa: E402


def free_tcp_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class WebTest(unittest.TestCase):
    SERVER = os.path.join(INST, "nbt_web.py")            # the lab runs these tests with its own server

    def server_env(self):
        return dict(os.environ)

    def setUp(self):
        if not os.path.exists(DAEMON):
            self.skipTest("build apps/deck first")
        self.tmp = tempfile.mkdtemp(prefix="webtest.")
        self.state, self.plugins, self.cat = (os.path.join(self.tmp, n) for n in ("state", "plugins", "catalog"))
        os.makedirs(self.plugins)
        self.port = free_udp_port()
        self.daemon = subprocess.Popen([DAEMON, "serve", "--state", self.state, "--data", os.path.join(self.tmp, "data"),
                                        "--plugins", self.plugins, "--port", str(self.port)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.screen = Screen(self.state)
        end = time.time() + 5
        while not self.screen.text() and time.time() < end:
            time.sleep(0.05)
        self.make_app("1.0")
        self.http = free_tcp_port()
        self.web = subprocess.Popen([sys.executable, self.SERVER, "--no-browser",
                                     "--port", str(self.http), "--catalog", self.cat,
                                     "--deck-config", os.path.join(self.tmp, "devices.json"),
                                     "--my-themes", os.path.join(self.tmp, "my-themes")],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=self.server_env())
        line = self.web.stdout.readline()
        m = re.search(r"#(\S+)", line)
        self.assertTrue(m, line)
        self.token = m.group(1)

    def tearDown(self):
        for p in (self.web, self.daemon):
            p.terminate()
            p.wait(5)
        self.web.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers ----
    def make_app(self, version):
        d = os.path.join(self.cat, "RCDash")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "RCDash"), "wb") as f:
            f.write(b"\x7fELF fake RCDash " + version.encode())
        os.chmod(os.path.join(d, "RCDash"), 0o755)
        with open(os.path.join(d, "RCDash.manifest"), "w") as f:
            f.write("name=RCDash\n")
        with open(os.path.join(d, "version.txt"), "w") as f:
            f.write(version + "\n")

    def call(self, path, body=None, token=None, host="127.0.0.1"):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.http, path),
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Token": self.token if token is None else token, "Host": host,
                                              "Content-Type": "application/json", "X-Lang": "uk"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def state_(self):
        return self.call("/api/state?since=0")[1]

    def wait_idle(self, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            s = self.state_()
            if not s["busy"]:
                return s
            time.sleep(0.2)
        self.fail("job did not finish: %s" % self.state_()["log"][-10:])

    def job(self, path, body=None, approve=True):
        t = res = None
        if approve is not None:
            t, res = self.screen.decide_later(approve)
        st, j = self.call(path, body or {})
        self.assertEqual(st, 200, j)
        s = self.wait_idle()
        if t:
            t.join(5)
            self.assertNotIn("error", res)
        return s

    def test_only_the_preview_of_a_theme_is_served(self):
        folder = os.path.join(self.cat, "RCDash")
        look = b"title\tIce\npreview\tice.png\n"
        for name, data in (("ice--base.theme", look), ("ice.png", b"{}"), ("b.png", b"{}")):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
        self.assertEqual(self.state_()["rows"][0]["looks"],
                         [{"id": "ice", "title": "Ice", "about": "", "preview": "ice.png", "bytes": 26}])
        self.assertEqual(self.call("/look/RCDash/ice.png")[0], 200)
        for other in ("b.png", "RCDash", "../RCDash/ice.png", ""):
            self.assertEqual(self.call("/look/RCDash/" + other)[0], 404, other)

    def version_on_car(self):
        p = os.path.join(self.plugins, "RCDash", "version.txt")
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return f.read().strip()

    # ---- tests ----
    def test_guards(self):
        self.assertEqual(self.call("/api/state", token="nope")[0], 403)
        self.assertEqual(self.call("/api/state", host="evil.example")[0], 403)
        self.assertEqual(self.call("/api/paths", {}, token="")[0], 403)
        self.assertEqual(self.call("/api/app", {"action": "install", "name": "../etc"})[0], 400)
        self.assertEqual(self.call("/api/app", {"action": "format", "name": "RCDash"})[0], 400)
        with urllib.request.urlopen("http://127.0.0.1:%d/" % self.http) as r:     # page itself needs no token
            self.assertIn(b"NBT App Installer", r.read())

    def test_pair_install_update_rollback_remove(self):
        self.assertEqual(self.call("/api/target", {"mode": "custom", "host": "127.0.0.1", "port": self.port})[0], 200)
        s = self.state_()
        self.assertFalse(s["paired"])
        self.assertEqual([r["name"] for r in s["rows"]], ["RCDash"])

        self.screen.cmd("pair")
        time.sleep(0.4)
        seen = {}
        t, res = self.screen.decide_later(True, lambda text: seen.setdefault("screen", text))
        self.assertEqual(self.call("/api/pair", {"name": "web-test"})[0], 200)
        # the code is on the page while the job waits for Approve
        s = self.wait_idle()
        t.join(5)
        self.assertTrue(s["paired"], s["log"][-10:])
        self.assertEqual(s["paired"]["name"], "web-test")
        code = [l for l in s["log"] if l.startswith("Код сполучення")][0].split()[2]
        self.assertIn(code, seen["screen"].replace(" ", ""))
        self.assertTrue(s["deck"])                                  # pair refreshes the app list

        # a second job while one runs is refused
        t2, _ = self.screen.decide_later(True)
        self.assertEqual(self.call("/api/app", {"action": "install", "name": "RCDash"})[0], 200)
        self.assertEqual(self.call("/api/refresh", {})[0], 409)
        self.wait_idle()
        t2.join(5)
        self.assertEqual(self.version_on_car(), "1.0")
        s = self.state_()
        self.assertEqual(s["banner"]["kind"], "reboot")
        self.assertEqual(s["rows"][0]["state"], "up to date")

        self.make_app("2.0")
        self.call("/api/rescan", {})
        self.assertEqual(self.state_()["rows"][0]["state"], "update")
        self.job("/api/app", {"action": "install", "name": "RCDash"})
        self.assertEqual(self.version_on_car(), "2.0")

        self.job("/api/app", {"action": "rollback", "name": "RCDash"})
        self.assertEqual(self.version_on_car(), "1.0")

        s = self.job("/api/app", {"action": "remove", "name": "RCDash"})
        self.assertIsNone(self.version_on_car())
        self.assertIn(s["rows"][0]["state"], ("removed (backup)", "not installed"))

        # denied on the iDrive -> error banner, nothing written
        s = self.job("/api/app", {"action": "install", "name": "RCDash"}, approve=False)
        self.assertEqual(s["banner"]["kind"], "error")
        self.assertIsNone(self.version_on_car())


if __name__ == "__main__":
    unittest.main()
