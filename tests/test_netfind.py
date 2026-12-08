"""Tests for nbt_netfind: parsers, classification and an end-to-end search against local fake gateway / fake sshd.
Run: python3 -m unittest discover -s installer/tests -v"""
import os
import socket
import struct
import sys
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nbt_netfind as nf  # noqa: E402

VIN = b"WBA4D11090G123456"
IDENT_ANSWER = b"DIAGADR10BMWMAC0011223344AABMWVIN" + VIN

MAC_IFCONFIG = """lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384
\tinet 127.0.0.1 netmask 0xff000000
en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 192.168.1.23 netmask 0xffffff00 broadcast 192.168.1.255
en7: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500
\tinet 192.168.16.20 netmask 0xffffff00 broadcast 192.168.16.255
\tinet 169.254.10.10 netmask 0xffff0000 broadcast 169.254.255.255
"""
LINUX_IP = """2: eth1: <BROADCAST,MULTICAST,UP> mtu 1500
    inet 169.254.3.7/16 brd 169.254.255.255 scope link eth1
"""
WIN_PS = "Ethernet 2|192.168.16.20|24\nWi-Fi|10.0.0.5|24\nLoopback Pseudo-Interface 1|127.0.0.1|8\n"


def ident_frame(payload=IDENT_ANSWER):
    return struct.pack(">IH", len(payload), 0x0011) + payload


class Parsers(unittest.TestCase):
    def test_ifconfig_mac_with_alias(self):
        got = nf.parse_ifconfig(MAC_IFCONFIG)
        en7 = [i for i in got if i["name"] == "en7"]
        self.assertEqual([i["ip"] for i in en7], ["192.168.16.20", "169.254.10.10"])
        self.assertEqual(en7[1]["prefix"], 16)
        self.assertTrue(en7[1]["link_local"])
        self.assertEqual(en7[0]["broadcast"], "192.168.16.255")

    def test_ip_addr_linux(self):
        got = nf.parse_ip_addr(LINUX_IP)
        self.assertEqual(got[0]["name"], "eth1")
        self.assertEqual(got[0]["prefix"], 16)

    def test_powershell(self):
        got = nf.parse_powershell(WIN_PS)
        self.assertEqual(got[0]["name"], "Ethernet 2")
        self.assertEqual(got[0]["broadcast"], "192.168.16.255")

    def test_parse_ident(self):
        info = nf.parse_ident(ident_frame())
        self.assertEqual(info, {"diagadr": "10", "mac": "0011223344AA", "vin": VIN.decode()})
        self.assertIsNone(nf.parse_ident(b"\x00\x00\x00\x00\x00\x01"))
        self.assertIsNone(nf.parse_ident(ident_frame()[:-3]))          # length field does not match

    def test_mask_and_iface(self):
        self.assertEqual(nf.mask_vin(VIN.decode()), "WBA**********3456")
        ifaces = nf.parse_ifconfig(MAC_IFCONFIG)
        self.assertEqual(nf.which_iface("192.168.16.1", ifaces)["name"], "en7")
        self.assertEqual(nf.which_iface("169.254.199.119", ifaces)["ip"], "169.254.10.10")

    def test_alias_commands(self):
        self.assertEqual(nf.alias_command("en7", "Darwin"), "sudo ifconfig en7 alias 169.254.10.10 netmask 255.255.0.0")
        self.assertIn('"Ethernet 2" 169.254.10.10 255.255.0.0', nf.alias_command("Ethernet 2", "Windows"))


class AliasAndScan(unittest.TestCase):
    def test_scripts(self):
        self.assertEqual(nf.alias_script("en7", system="Darwin"), "/sbin/ifconfig en7 alias 169.254.10.10 netmask 255.255.0.0")
        self.assertEqual(nf.alias_script("en7", system="Darwin", undo=True), "/sbin/ifconfig en7 -alias 169.254.10.10")
        w = nf.alias_script("Ethernet 2", "192.168.16.20", 24, "Windows")
        self.assertIn("-Dhcp Disabled", w)
        self.assertIn("-IPAddress 192.168.16.20 -PrefixLength 24", w)
        self.assertIn("-IPAddress 169.254.10.10 -PrefixLength 16", w)
        self.assertIn("-Dhcp Enabled", nf.alias_script("Ethernet 2", system="Windows", undo=True))
        with self.assertRaises(ValueError):
            nf.alias_script("Ethernet 2", None, 24, "Windows")

    def test_add_then_remove_keeps_state(self):
        import tempfile
        calls = []
        runner = lambda script, system: calls.append(script) or True  # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            old, nf.STATE_PATH = nf.STATE_PATH, os.path.join(d, "x", "alias.json")
            try:
                self.assertTrue(nf.add_alias("Ethernet 2", "192.168.16.20", 24, "Windows", runner))
                self.assertTrue(os.path.exists(nf.STATE_PATH))
                self.assertTrue(nf.remove_alias(runner=runner))
                self.assertFalse(os.path.exists(nf.STATE_PATH))
                self.assertTrue(nf.remove_alias(runner=lambda *a: False))   # nothing pending -> fine
            finally:
                nf.STATE_PATH = old
        self.assertIn("-Dhcp Disabled", calls[0])
        self.assertIn("-Dhcp Enabled", calls[1])

    def test_failed_prompt_leaves_no_state(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            old, nf.STATE_PATH = nf.STATE_PATH, os.path.join(d, "alias.json")
            try:
                self.assertFalse(nf.add_alias("en7", system="Darwin", runner=lambda *a: False))
                self.assertFalse(os.path.exists(nf.STATE_PATH))
            finally:
                nf.STATE_PATH = old

    def test_scan_subnet(self):
        old = nf.ssh_banner
        nf.ssh_banner = lambda h, port=22, timeout=1: "SSH-2.0-OpenSSH_5.2" if h == "192.168.16.42" else None
        try:
            self.assertEqual(nf.scan_subnet("192.168.16.20", 24, skip=("192.168.16.1",)),
                             [("192.168.16.42", "SSH-2.0-OpenSSH_5.2")])
            self.assertEqual(nf.scan_subnet("10.0.0.5", 16), [])           # too big to scan
        finally:
            nf.ssh_banner = old

    def test_find_uses_subnet_hit(self):
        old_s, old_g = nf.scan_subnet, nf.search_gateways
        nf.search_gateways = lambda *a, **k: [{"ip": "192.168.16.1", "kind": "adapter", "iface": "en7",
                                              "local_ip": "192.168.16.20", "diagadr": "10", "mac": "", "vin": VIN.decode()}]
        nf.scan_subnet = lambda ip, prefix, port, skip=(): [("192.168.16.42", "SSH-2.0-OpenSSH_5.2")]
        try:
            rep = nf.find(hosts=["127.0.0.1"], port=free_port(), diag_port=free_port(), ifaces=[
                {"name": "en7", "ip": "192.168.16.20", "prefix": 24, "broadcast": "192.168.16.255", "link_local": False}])
        finally:
            nf.scan_subnet, nf.search_gateways = old_s, old_g
        self.assertEqual((rep["status"], rep["host"], rep.get("via")), ("ok", "192.168.16.42", "adapter-subnet"))


    def test_gateway_without_head_unit_is_gateway_only(self):
        old_g, old_p = nf.search_gateways, nf.probe_hosts
        nf.search_gateways = lambda *a, **k: [{"ip": "169.254.10.10", "kind": "enet", "iface": "en7",
                                              "local_ip": "169.254.3.4", "diagadr": "10", "mac": "", "vin": None}]
        nf.probe_hosts = lambda hosts, port, diag, timeout=2.0: [
            {"host": h, "port": p, "state": "timeout", "ms": None, "banner": None} for h in hosts for p in (port, diag)]
        try:
            rep = nf.find(hosts=["169.254.199.119"], ifaces=[])
        finally:
            nf.search_gateways, nf.probe_hosts = old_g, old_p
        self.assertEqual(rep["status"], "gateway-only")
        self.assertIn("169.254.199.119:22 timeout", rep["advice"][0])

class FakeGateway:
    """UDP identification responder on 127.0.0.1 (like bimmulator tools/fake-zgw.py serve_ident)."""
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                data, peer = self.sock.recvfrom(256)
            except OSError:
                return
            if data == nf.ident_request():
                self.sock.sendto(ident_frame(), peer)


class FakeSshd:
    def __init__(self, banner=b"SSH-2.0-OpenSSH_5.2\r\n"):
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.banner = banner
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            c.sendall(self.banner)
            c.close()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class EndToEnd(unittest.TestCase):
    """127.0.0.1 is not 169.254.x.x, so a gateway there plays the 'behind an adapter' case."""
    ADAPTER_IF = [{"name": "en7", "ip": "127.0.0.1", "prefix": 8, "broadcast": "127.255.255.255", "link_local": False}]

    def setUp(self):
        self.gw = FakeGateway()

    def test_adapter_without_ssh_asks_for_alias(self):
        rep = nf.find(hosts=["127.0.0.1"], port=free_port(), extra_targets=["127.0.0.1"], ident_port=self.gw.port,
                      timeout=0.5, ifaces=[], system="Darwin", diag_port=free_port())
        self.assertEqual(rep["status"], "adapter-head")
        self.assertEqual(rep["gateways"][0]["vin_masked"], "WBA**********3456")
        self.assertTrue(any("ifconfig" in a and "169.254.10.10" in a for a in rep["advice"]), rep["advice"])

    def test_adapter_with_ssh_is_ok(self):
        sshd = FakeSshd()
        rep = nf.find(hosts=["127.0.0.1"], port=sshd.port, extra_targets=["127.0.0.1"], ident_port=self.gw.port,
                      timeout=0.5, ifaces=self.ADAPTER_IF)
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(rep["banner"], "SSH-2.0-OpenSSH_5.2")
        self.assertEqual(rep["gateways"][0]["iface"], "en7")
        self.assertTrue(rep["advice"])               # reminder not to push the adapter's gateway address to the car

    def test_nothing(self):
        rep = nf.find(hosts=["127.0.0.1"], port=free_port(), ident_port=free_port(), timeout=0.3, ifaces=[],
                      diag_port=free_port())     # not 6801: the emulator's fake-zgw may listen there locally
        self.assertEqual(rep["status"], "not-found")

    def test_hu_up_but_ssh_refused_is_ssh_closed(self):
        diag = FakeSshd(banner=b"")                   # something listens on the diag port, nothing on 22
        rep = nf.find(hosts=["127.0.0.1"], port=free_port(), ident_port=free_port(), timeout=0.3, ifaces=[],
                      diag_port=diag.port)
        self.assertEqual(rep["status"], "ssh-closed")
        states = {x["port"]: x["state"] for x in rep["probes"]}
        self.assertEqual(states[diag.port], "open")
        self.assertIn("refused", states.values())
        self.assertIn("unlock tool", rep["advice"][0])

    def test_accept_then_close_is_ssh_dropped(self):
        sshd = FakeSshd(banner=b"")                   # inetd-style: accepts, then closes with no greeting
        self.assertEqual(nf.probe_tcp("127.0.0.1", sshd.port, 1.0, read_banner=True)["state"], "closed")
        rep = nf.find(hosts=["127.0.0.1"], port=sshd.port, ident_port=free_port(), timeout=0.3, ifaces=[],
                      diag_port=free_port())
        self.assertEqual(rep["status"], "ssh-dropped")
        self.assertIn("without an SSH greeting", rep["advice"][0])

    def test_print_host_empty_unless_ok(self):
        import contextlib
        import io
        diag = FakeSshd(banner=b"")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = nf.main(["--host", "127.0.0.1", "--port", str(free_port()), "--ident-port", str(free_port()),
                            "--timeout", "0.3", "--diag-port", str(diag.port), "--print-host"])
        self.assertEqual(code, 3)
        self.assertEqual(out.getvalue().strip(), "")

    def test_probe_states(self):
        sshd = FakeSshd()
        ok = nf.probe_tcp("127.0.0.1", sshd.port, 1.0, read_banner=True)
        self.assertEqual((ok["state"], ok["banner"]), ("open", "SSH-2.0-OpenSSH_5.2"))
        self.assertEqual(nf.probe_tcp("127.0.0.1", free_port(), 1.0)["state"], "refused")

    def test_not_ssh_banner(self):
        sshd = FakeSshd(banner=b"HTTP/1.0 400\r\n")
        self.assertIsNone(nf.ssh_banner("127.0.0.1", sshd.port))


if __name__ == "__main__":
    unittest.main()
