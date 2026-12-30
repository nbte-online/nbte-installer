#!/usr/bin/env python3
"""test_fetch.py - nbt_fetch against a local HTTP server that plays nbte.online (/v1/apps + packages)."""
import contextlib
import hashlib
import http.server
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import deck_client as dc  # noqa: E402
import nbt_apps  # noqa: E402
import nbt_fetch  # noqa: E402
import nbt_web  # noqa: E402


def make_app(root, name, version):
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, "res"), exist_ok=True)
    for rel, data in {name: b"\x7fELF " + version.encode(), name + ".manifest": b"<plugin/>",
                      "version.txt": version.encode() + b"\n", "nbtapp.ini": b"title=" + name.encode() + b"\n",
                      "res/" + name + ".xml": b"<app/>"}.items():
        with open(os.path.join(d, *rel.split("/")), "wb") as f:
            f.write(data)
    os.chmod(os.path.join(d, name), 0o755)
    return d


class Site:
    """apps: {name: blob}; index can be tampered with after start"""

    def __init__(self):
        self.blobs, self.index, self.hits = {}, [], []
        site = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                site.hits.append(self.path)
                if self.path == "/v1/apps":
                    body = json.dumps({"apps": site.index}).encode()
                else:
                    body = site.blobs.get(self.path)
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.httpd.server_address[1]

    def add(self, src_dir, name):
        _n, version, blob, count = dc.pack(src_dir, name=name)
        self.blobs["/v1/apps/%s/%s.pkg" % (name, version)] = blob
        self.index = [a for a in self.index if a["name"] != name]
        self.index.append({"name": name, "title": name, "version": version, "files": count,
                           "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)})
        return blob

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fetchtest.")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src, self.cache = os.path.join(self.tmp, "src"), os.path.join(self.tmp, "cache")
        self.site = Site()
        self.addCleanup(self.site.close)
        self.log = []

    def sync(self):
        return nbt_fetch.sync(self.cache, log=self.log.append, base=self.site.base)

    def test_downloads_unpacks_and_skips_what_is_current(self):
        for name, v in (("Deck", "1.2.0"), ("NetLink", "0.3.1")):
            self.site.add(make_app(self.src, name, v), name)
        self.assertEqual(sorted(self.sync()), ["Deck", "NetLink"])
        cat = nbt_apps.catalog(self.cache)
        self.assertEqual({n: cat[n]["version"] for n in cat}, {"Deck": "1.2.0", "NetLink": "0.3.1"})
        with open(os.path.join(self.cache, "Deck", "res", "Deck.xml"), "rb") as f:
            self.assertEqual(f.read(), b"<app/>")
        self.assertTrue(os.access(os.path.join(self.cache, "Deck", "Deck"), os.X_OK))
        self.assertEqual(self.sync(), [])                            # same versions: nothing downloaded
        make_app(self.src, "Deck", "1.3.0")
        self.site.add(os.path.join(self.src, "Deck"), "Deck")
        self.assertEqual(self.sync(), ["Deck"])
        self.assertEqual(nbt_apps.catalog(self.cache)["Deck"]["version"], "1.3.0")
        self.assertEqual(sorted(os.listdir(self.cache)), ["Deck", "NetLink"])     # no temp or .old folders left

    def test_a_package_that_does_not_match_the_list_is_refused_and_nothing_written(self):
        self.site.add(make_app(self.src, "Deck", "1.0.0"), "Deck")
        self.site.index[0]["sha256"] = "0" * 64
        with self.assertRaises(nbt_fetch.FetchError):
            self.sync()
        self.assertEqual(os.listdir(self.cache), [])

    def test_damaged_package_keeps_the_old_copy(self):
        self.site.add(make_app(self.src, "Deck", "1.0.0"), "Deck")
        self.sync()
        make_app(self.src, "Deck", "2.0.0")
        blob = bytearray(self.site.add(os.path.join(self.src, "Deck"), "Deck"))
        blob[-1] ^= 1                                                # last file's data no longer fits its sha256
        path = "/v1/apps/Deck/2.0.0.pkg"
        self.site.blobs[path] = bytes(blob)
        self.site.index[0]["sha256"] = hashlib.sha256(blob).hexdigest()
        with self.assertRaises(nbt_fetch.FetchError):
            self.sync()
        self.assertEqual(nbt_apps.catalog(self.cache)["Deck"]["version"], "1.0.0")
        self.assertEqual(os.listdir(self.cache), ["Deck"])

    def test_unpack_refuses_paths_out_of_the_folder(self):
        for rel in ("../evil", "/etc/x", "a/../../b", ".hidden", "a\\b"):
            data = b"x"
            rp = rel.encode()
            blob = (b"NDKPKG1\n" + b"Evil".ljust(32, b"\0") + b"1".ljust(16, b"\0") + struct.pack("<I", 1)
                    + struct.pack("<HHI", len(rp), 0, len(data)) + hashlib.sha256(data).digest() + rp + data)
            dest = os.path.join(self.tmp, "u")
            with self.assertRaises(nbt_fetch.FetchError, msg=rel):
                nbt_fetch.unpack(blob, dest)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil")))

    def test_one_app_that_fails_does_not_keep_the_others_away(self):
        """0.1.0 stopped at the first package it could not take, and every app after it was missing."""
        for name in ("Deck", "Telegram", "Weather"):
            self.site.add(make_app(self.src, name, "1.0.0"), name)
        self.site.index[1]["sha256"] = "0" * 64
        failed = []
        got = nbt_fetch.sync(self.cache, log=self.log.append, base=self.site.base, failed=failed)
        self.assertEqual((got, failed), (["Deck", "Weather"], ["Telegram"]))
        self.assertEqual(sorted(os.listdir(self.cache)), ["Deck", "Weather"])

    def test_an_app_newer_than_the_installer_is_listed(self):
        """HudTach was missing in 0.1.0: the names were fixed in the program (nbte-hudtach issue 1)."""
        self.site.add(make_app(self.src, "BrandNew", "1.0.0"), "BrandNew")
        self.sync()
        state = nbt_web.State(self.cache, os.path.join(self.cache, "my-themes"))
        self.assertNotIn("BrandNew", state.catalog)                  # a packages folder: third-party stays out
        state.remote = True
        state.read_catalog()
        self.assertEqual(state.catalog["BrandNew"]["version"], "1.0.0")

    def test_self_check_fails_when_an_app_does_not_come(self):
        """The release build stops on it."""
        for name in ("Deck", "Weather"):
            self.site.add(make_app(self.src, name, "1.0.0"), name)
        with mock.patch.object(nbt_fetch, "CLOUD", self.site.base), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(nbt_web.self_check(self.cache), 0)
            self.site.index[1].update(version="2.0.0")
            self.assertEqual(nbt_web.self_check(self.cache), 1)

    def test_offline_is_a_fetch_error(self):
        self.site.close()
        with self.assertRaises(nbt_fetch.FetchError):
            self.sync()
        self.site = Site()                                           # for the cleanup


if __name__ == "__main__":
    unittest.main()
