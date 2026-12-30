#!/usr/bin/env python3
"""test_web_adapter.py - the cable step of the web installer when the unit sits behind an ENET adapter with a network
of its own (status 'adapter-head' of nbt_netfind): what chk_enet answers and the card the page shows.

    python3 installer/tests/test_web_adapter.py -v
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

INST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, INST)
import nbt_netfind  # noqa: E402
import nbt_web  # noqa: E402

VIN = "WBA00000000003456"


def report(status, host=None):
    """A find() report of a unit behind a modBM-like adapter on en7."""
    return {"status": status, "host": host, "port": 22, "banner": "SSH-2.0-OpenSSH_5.2" if host else None,
            "gateways": [{"ip": "192.168.16.1", "kind": "adapter", "iface": "en7", "local_ip": "192.168.16.20",
                          "diagadr": "10", "vin": VIN, "vin_masked": "WBA**********3456"}],
            "interfaces": [{"name": "en7", "ip": "192.168.16.20", "prefix": 24}], "probes": [], "advice": ["advice"]}


class AdapterCardTest(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        state = nbt_web.State(self.scratch.name, os.path.join(self.scratch.name, "my-themes"))
        self.prompts = []
        self.granted = True
        for target, name, value in (
                (nbt_web, "S", state), (nbt_web.time, "sleep", lambda _s: None),
                (nbt_netfind, "STATE_PATH", os.path.join(self.scratch.name, "alias.json")),
                (nbt_netfind, "local_interfaces", lambda: []),
                (nbt_netfind.add_alias, "__defaults__", (None, 24, "Darwin", self.prompt)),
                (nbt_netfind.remove_alias, "__defaults__", ("Darwin", self.prompt)),
                (nbt_netfind.platform, "system", lambda: "Darwin")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def prompt(self, script, _system):
        """Stands in for the administrator prompt of the OS."""
        self.prompts.append(script)
        return self.granted

    def check(self, rep, action="check"):
        with mock.patch.object(nbt_netfind, "find", lambda **_k: rep):
            nbt_web.job_step("enet", action, {})
        step = nbt_web.steps_view()[0]
        return step["check"], step["card"]

    def test_the_unit_behind_an_adapter_gives_a_card_with_commands(self):
        check, card = self.check(report("adapter-head"))
        self.assertIs(check["ok"], False)
        self.assertIn("169.254.10.10", check["detail"])
        self.assertEqual(card["button"][0], "alias")
        self.assertIn("en7", card["title"])
        mac, windows = card["commands"]
        self.assertEqual((mac["system"], windows["system"]), ("Darwin", "Windows"))
        self.assertEqual(mac["add"], "sudo ifconfig en7 alias 169.254.10.10 netmask 255.255.0.0")
        self.assertEqual(mac["remove"], "sudo ifconfig en7 -alias 169.254.10.10")
        self.assertIn("-IPAddress 192.168.16.20 -PrefixLength 24", windows["add"])      # the adapter stays reachable
        self.assertIn("-IPAddress 169.254.10.10 -PrefixLength 16", windows["add"])
        self.assertIn("-Dhcp Enabled", windows["remove"])
        self.assertTrue(any("192.168.16.20" in line and "255.255.255.0" in line for line in card["guide"]))
        self.assertNotIn(VIN, str(check) + str(card))

    def test_on_windows_its_command_comes_first_with_the_real_name(self):
        rows = nbt_netfind.manual_commands("Ethernet 2", "192.168.16.20", 24, "Windows")
        self.assertEqual([row["system"] for row in rows], ["Windows", "Darwin"])
        self.assertIn("'Ethernet 2'", rows[0]["add"])
        self.assertIn("<adapter>", rows[1]["add"])

    def test_the_button_adds_the_address_and_then_offers_to_remove_it(self):
        self.check(report("adapter-head"))
        check, card = self.check(report("ok", "169.254.199.119"), "alias")
        self.assertIs(check["ok"], True)
        self.assertEqual((card["button"][0], len(self.prompts)), ("unalias", 1))
        _check, card = self.check(report("ok", "169.254.199.119"), "unalias")
        self.assertIsNone(card)
        self.assertIn("-alias", self.prompts[1])

    def test_a_refused_prompt_is_an_error_and_keeps_the_card(self):
        self.check(report("adapter-head"))
        self.granted = False
        with self.assertRaises(ValueError):
            self.check(report("adapter-head"), "alias")
        self.assertEqual(nbt_web.steps_view()[0]["card"]["button"][0], "alias")

    def test_no_card_on_a_plain_cable_or_in_the_emulator(self):
        self.assertIsNone(self.check(report("ok", "169.254.199.119"))[1])
        self.check(report("adapter-head"))
        nbt_web.S.emulator = True
        self.assertIsNone(nbt_web.steps_view()[0]["card"])


if __name__ == "__main__":
    unittest.main()
