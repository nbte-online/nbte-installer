"""nbt_foundry.py: the pinned keys, the order of installs and the checks before a package is sent to the car."""
import hashlib
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import nbt_foundry  # noqa: E402

INFO = "deck 1.6.41\ncan nbtf"
META = b"app=clock\nversion=1.0.1\ncompat=nbt_6.5_armv7\n"
DATA = b"NBTMGR2\n" + struct.pack(">I", len(META)) + b"\0" * 12 + META + b"payload"


def package(app, kind="app", data=DATA):
    """A catalog entry whose release is `data`."""
    return {"id": "nbtfoundry." + app, "title": app, "index": "nbtfoundry",
            "nbtf": {"app": app, "kind": kind, "open": True},
            "stable": {"version": "1.0.1", "url": "https://x/" + app, "size": len(data), "compat": "",
                       "sha256": hashlib.sha256(data).hexdigest()}, "prerelease": None}


class FoundryTest(unittest.TestCase):
    """No network: the download is handed in."""

    def test_both_public_keys_ship_and_match_their_pins(self):
        for which in nbt_foundry.KEYS:
            self.assertTrue(nbt_foundry.key(which).startswith(b"-----BEGIN PUBLIC KEY-----"))

    def test_manager_goes_first_only_when_the_car_has_none(self):
        clock, manager = package("clock"), package("manager", "manager")
        listed = [clock, manager]
        self.assertEqual(nbt_foundry.plan(clock, listed, INFO), [manager, clock])
        self.assertEqual(nbt_foundry.plan(clock, listed, INFO + "\nnbtf manager"), [clock])
        self.assertEqual(nbt_foundry.plan(manager, listed, INFO), [manager])
        with self.assertRaises(nbt_foundry.FoundryError):
            nbt_foundry.plan(clock, listed, "deck 1.3.0")

    def test_installed_versions_come_from_info(self):
        self.assertEqual(nbt_foundry.installed(INFO + "\nnbtf manager\nnbtf app clock 1.0.1"),
                         {"nbtfoundry.manager": "", "nbtfoundry.clock": "1.0.1"})

    def test_a_changed_or_foreign_file_is_refused(self):
        clock = package("clock")
        app, version, blob = nbt_foundry.build(clock, get=lambda _url: DATA)
        self.assertEqual((app, version, blob[:8]), ("clock", "1.0.1", b"NDKNBT1\n"))
        self.assertTrue(blob.endswith(DATA))
        with self.assertRaises(nbt_foundry.FoundryError):
            nbt_foundry.build(clock, get=lambda _url: DATA[:-1] + b"X")
        with self.assertRaises(nbt_foundry.FoundryError):
            nbt_foundry.build(package("radio"), get=lambda _url: DATA)


if __name__ == "__main__":
    unittest.main()
