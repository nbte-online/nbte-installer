#!/usr/bin/env python3
"""test_web_emulator.py - nbt_web.py --emulator: the installer aimed at the emulator's host forwards, over HTTP.

    python3 installer/tests/test_web_emulator.py -v
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.request

INST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_tcp_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class EmulatorTargetTest(unittest.TestCase):
    def state_of(self, *flags, lang="uk"):
        port = free_tcp_port()
        with tempfile.TemporaryDirectory() as scratch:
            web = subprocess.Popen([sys.executable, os.path.join(INST, "nbt_web.py"), "--no-browser", "--port",
                                    str(port), "--catalog", scratch, "--deck-config",
                                    os.path.join(scratch, "devices.json"), *flags],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                token = re.search(r"#(\S+)", web.stdout.readline()).group(1)
                request = urllib.request.Request("http://127.0.0.1:%d/api/state" % port, headers={"X-Token": token, "X-Lang": lang})
                with urllib.request.urlopen(request, timeout=5) as reply:
                    return json.load(reply)
            finally:
                web.kill()
                web.wait()
                web.stdout.close()

    def test_emulator_flag_aims_ssh_and_deck_at_the_host_forwards(self):
        state = self.state_of("--emulator")
        self.assertEqual((state["ssh"]["host"], state["ssh"]["port"]), ("127.0.0.1", 2222))
        self.assertEqual((state["target"]["mode"], state["target"]["host"], state["target"]["port"]),
                         ("custom", "127.0.0.1", 50020))

    def test_emulator_marks_the_steps_it_cannot_do(self):
        state = self.state_of("--emulator")
        self.assertTrue(state["emulator"])
        steps = {step["id"]: step for step in state["steps"]}
        self.assertEqual(list(steps), ["enet", "ssh", "base", "reboot", "laptop_wifi", "pair", "apps"])
        for step_id in ("enet", "laptop_wifi"):
            self.assertTrue(steps[step_id]["unavailable"], step_id)
        for step_id in ("ssh", "base", "reboot", "pair", "apps"):
            self.assertIsNone(steps[step_id]["unavailable"], step_id)
        self.assertIn("емулятор", " ".join(steps["reboot"]["todo"]))

    def test_the_page_language_words_the_steps(self):
        todo = {lang: " ".join(step["todo"][0] for step in self.state_of("--emulator", lang=lang)["steps"]
                               if step["id"] == "reboot") for lang in ("en", "uk", "ru")}
        self.assertIn("no volume knob", todo["en"])
        self.assertIn("Ручки гучності", todo["uk"])
        self.assertIn("Ручки громкости", todo["ru"])

    def test_a_car_stays_the_default(self):
        state = self.state_of()
        self.assertFalse(state["emulator"])
        self.assertEqual([step["id"] for step in state["steps"] if step["unavailable"]], [])
        self.assertIn("ручку гучності", " ".join(step["todo"][0] for step in state["steps"] if step["id"] == "reboot"))
        self.assertEqual(state["ssh"]["port"], 22)
        self.assertNotEqual(state["ssh"]["host"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
