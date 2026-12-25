#!/usr/bin/env python3
"""nbt_netfind.py - find an NBT Evo head unit from this computer: plain ENET cable or an ENET adapter with a
network of its own (modBM WIFI ENET and similar).

Read-only. It only does what any diagnostic tool does first:
  1. on every IPv4 interface, broadcast the HSFZ "vehicle identification" request (UDP 6811, control 0x0011);
     the car's gateway (ZGW) answers with DIAGADR / MAC / VIN;
  2. try TCP 22 on the head unit's fixed addresses (169.254.199.119 OMAP, 169.254.199.99 Jacinto) and read the
     SSH banner (the HU runs OpenSSH 5.2). Nothing is logged in, nothing is sent to an ECU.

Why the adapter case needs help: the head unit keeps its fixed link-local address 169.254.199.119 even when the
gateway answers through the adapter's own network (modBM: 192.168.16.x). The computer then needs a second address
169.254.10.10/16 on the interface that leads to the adapter. This tool detects that situation, first looks for the
head unit inside the adapter's own subnet (some adapters, e.g. MHD Wi-Fi, give it an address there), and otherwise
prints the exact command - or, with --fix, adds the address itself after one OS admin prompt and --unfix removes it.

  python3 nbt_netfind.py                 report, exit 0 = HU SSH found, 2 = adapter needs the 169.254 alias,
                                         3 = HU up but SSH closed (port 22 refused),
                                         4 = port 22 accepts and drops without an SSH greeting, 1 = nothing
  python3 nbt_netfind.py --json          the same as JSON (for the installer GUI / iPhone helper)
  python3 nbt_netfind.py --print-host    only the HU address on stdout (empty if none) - for scripts
  python3 nbt_netfind.py --gateway IP    also ask this address directly (unicast), e.g. when broadcast is filtered
  python3 nbt_netfind.py --fix           adapter case: add the alias itself (one admin prompt), search again
  python3 nbt_netfind.py --unfix         take the alias away again (Windows: adapter back to DHCP)
"""
import argparse
import ipaddress
import json
import platform
import re
import select
import socket
import struct
import subprocess
import sys
import time

HSFZ_IDENT = 0x0011
IDENT_PORT = 6811
HU_HOSTS = ("169.254.199.119", "169.254.199.99")
DIAG_PORT = 6801                     # HSFZ diagnostics (TCP): open on both HU CPUs whenever the unit is up
ALIAS_IP, ALIAS_MASK = "169.254.10.10", "255.255.0.0"
LINK_LOCAL = ipaddress.ip_network("169.254.0.0/16")
_IDENT_RE = re.compile(rb"DIAGADR(\d+)BMWMAC([0-9A-Fa-f]{12})BMWVIN([A-HJ-NPR-Z0-9]{17})")


# ---- interfaces ------------------------------------------------------------------------------------------------
def parse_ifconfig(text):
    """[{name, ip, prefix, broadcast}] from BSD/macOS or Linux `ifconfig` output (aliases included)."""
    out, name = [], None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.:-]+?):?\s+(?:flags=|Link encap)", line)
        if m and not line[0].isspace():
            name = m.group(1)
            continue
        m = re.search(r"\binet (?:addr:)?(\d+\.\d+\.\d+\.\d+)", line)
        if not m or not name:
            continue
        ip = m.group(1)
        prefix = 24
        mm = re.search(r"netmask (0x[0-9a-fA-F]{8})", line)
        if mm:
            prefix = bin(int(mm.group(1), 16)).count("1")
        else:
            mm = re.search(r"(?:netmask|Mask:)\s*(\d+\.\d+\.\d+\.\d+)", line)
            if mm:
                prefix = ipaddress.ip_network("0.0.0.0/" + mm.group(1)).prefixlen
        bm = re.search(r"(?:broadcast|Bcast:)\s*(\d+\.\d+\.\d+\.\d+)", line)
        out.append(_iface(name, ip, prefix, bm.group(1) if bm else None))
    return out


def parse_powershell(text):
    """Lines 'alias|ip|prefix' from Get-NetIPAddress (Windows)."""
    out = []
    for line in text.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 3 and re.match(r"\d+\.\d+\.\d+\.\d+$", parts[1]) and parts[2].isdigit():
            out.append(_iface(parts[0], parts[1], int(parts[2]), None))
    return out


def _iface(name, ip, prefix, broadcast):
    net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
    return {"name": name, "ip": ip, "prefix": prefix,
            "broadcast": broadcast or str(net.broadcast_address),
            "link_local": ipaddress.ip_address(ip) in LINK_LOCAL}


def local_interfaces():
    """IPv4 interfaces of this computer, loopback left out."""
    try:
        if platform.system() == "Windows":
            ps = ("Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object "
                  "{ $_.InterfaceAlias + '|' + $_.IPAddress + '|' + $_.PrefixLength }")
            text = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                                  text=True, timeout=10).stdout
            found = parse_powershell(text)
        else:
            cmd = ["ifconfig"] if subprocess.run(["sh", "-c", "command -v ifconfig"], capture_output=True).returncode == 0 \
                else ["ip", "-4", "addr"]
            text = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
            found = parse_ifconfig(text) if cmd[0] == "ifconfig" else parse_ip_addr(text)
    except (OSError, subprocess.SubprocessError):
        found = []
    return [i for i in found if not i["ip"].startswith("127.")]


def parse_ip_addr(text):
    """Linux `ip -4 addr` output."""
    out, name = [], None
    for line in text.splitlines():
        m = re.match(r"^\d+:\s+([^:@]+)", line)
        if m:
            name = m.group(1)
            continue
        m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/(\d+)(?: brd (\d+\.\d+\.\d+\.\d+))?", line)
        if m and name:
            out.append(_iface(name, m.group(1), int(m.group(2)), m.group(3)))
    return out


# ---- HSFZ vehicle identification -------------------------------------------------------------------------------
def ident_request():
    return struct.pack(">IH", 0, HSFZ_IDENT)


def parse_ident(data):
    """{'diagadr', 'mac', 'vin'} from a gateway's identification answer, or None."""
    if len(data) < 6 or len(data) > 512:
        return None
    length, control = struct.unpack(">IH", data[:6])
    if control != HSFZ_IDENT or length != len(data) - 6:
        return None
    m = _IDENT_RE.search(data[6:])
    if not m:
        return None
    return {"diagadr": m.group(1).decode(), "mac": m.group(2).decode().upper(), "vin": m.group(3).decode()}


def mask_vin(vin):
    return vin[:3] + "*" * (len(vin) - 7) + vin[-4:] if vin and len(vin) == 17 else vin


def which_iface(ip, ifaces):
    """The local interface whose subnet contains ip (None if none)."""
    addr = ipaddress.ip_address(ip)
    for i in ifaces:
        if addr in ipaddress.ip_network(f"{i['ip']}/{i['prefix']}", strict=False):
            return i
    return None


def search_gateways(ifaces, extra_targets=(), port=IDENT_PORT, timeout=1.5):
    """Broadcast the identification request on every interface (plus unicast to extra_targets) and collect the
    answers: [{ip, diagadr, mac, vin, iface, local_ip, kind}] - kind 'enet' (169.254.x.x) or 'adapter'."""
    socks = []
    req = ident_request()
    for i in ifaces:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind((i["ip"], 0))
            for dst in {i["broadcast"], "255.255.255.255"}:
                try:
                    s.sendto(req, (dst, port))
                except OSError:
                    pass
            socks.append(s)
        except OSError:
            continue
    if extra_targets:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        for t in extra_targets:
            try:
                s.sendto(req, (t, port))
            except OSError:
                pass
        socks.append(s)
    found, seen = [], set()
    end = time.monotonic() + timeout
    while socks and time.monotonic() < end:
        ready, _, _ = select.select(socks, [], [], max(0.0, end - time.monotonic()))
        for s in ready:
            try:
                data, (src, _) = s.recvfrom(1024)
            except OSError:
                continue
            info = parse_ident(data)
            if not info or src in seen:
                continue
            seen.add(src)
            local = which_iface(src, ifaces)
            info.update(ip=src, iface=local["name"] if local else None, local_ip=local["ip"] if local else None,
                        kind="enet" if ipaddress.ip_address(src) in LINK_LOCAL else "adapter")
            found.append(info)
    for s in socks:
        s.close()
    return found


# ---- head unit SSH ---------------------------------------------------------------------------------------------
def ssh_banner(host, port=22, timeout=2.5):
    """The SSH server's banner line ('SSH-2.0-OpenSSH_5.2'), or None if nothing answers."""
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout)
            data = b""
            while b"\n" not in data and len(data) < 256:
                chunk = s.recv(256)
                if not chunk:
                    break
                data += chunk
    except OSError:
        return None
    line = data.split(b"\n", 1)[0].strip().decode("ascii", "replace")
    return line if line.startswith("SSH-") else None


def probe_tcp(host, port, timeout=2.0, read_banner=None):
    """One TCP connect: {'host','port','state','ms','banner'}; state 'open' | 'refused' (the host is up, nothing
    listens: for port 22 that means sshd is not running) | 'closed' (only when reading the banner: the connection was
    accepted and then closed or reset before any greeting, e.g. inetd accepts but its sshd fails to start)
    | 'timeout' (no answer: filtered, wrong route or host down)
    | 'unreachable' (no route / no address on that network). banner: the SSH banner line when read_banner (default:
    port == 22) and the server sent one, else None."""
    t0 = time.monotonic()
    rep = {"host": host, "port": port, "state": "timeout", "ms": 0, "banner": None}
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            rep["state"] = "open"
            if read_banner if read_banner is not None else port == 22:
                s.settimeout(timeout)
                try:
                    data = s.recv(256)
                    if not data:
                        rep["state"] = "closed"          # accepted, then closed with no greeting
                    line = data.split(b"\n", 1)[0].strip().decode("ascii", "replace")
                    rep["banner"] = line if line.startswith("SSH-") else None
                except ConnectionResetError:
                    rep["state"] = "closed"
                except OSError:
                    pass
    except ConnectionRefusedError:
        rep["state"] = "refused"
    except socket.timeout:
        rep["state"] = "timeout"
    except OSError:
        rep["state"] = "unreachable"
    rep["ms"] = int((time.monotonic() - t0) * 1000)
    return rep


def probe_hosts(hosts, ssh_port=22, diag_port=DIAG_PORT, timeout=2.0):
    """probe_tcp for every host on the SSH port and the diagnostics port, in parallel."""
    import concurrent.futures
    jobs = [(h, p) for h in hosts for p in (ssh_port, diag_port)]
    with concurrent.futures.ThreadPoolExecutor(len(jobs) or 1) as ex:
        return list(ex.map(lambda hp: probe_tcp(hp[0], hp[1], timeout, read_banner=hp[1] == ssh_port), jobs))


def scan_subnet(local_ip, prefix, port=22, skip=(), workers=48, timeout=0.8):
    """Some ENET adapters (MHD Wi-Fi and similar) give the head unit an address in their own network: try port 22 on
    every host of the adapter's subnet (only for /24 or smaller) and return [(ip, banner)] of SSH servers found."""
    import concurrent.futures
    net = ipaddress.ip_network(f"{local_ip}/{prefix}", strict=False)
    if net.prefixlen < 24:
        return []
    hosts = [str(h) for h in net.hosts() if str(h) != local_ip and str(h) not in skip]
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda h: (h, ssh_banner(h, port, timeout)), hosts))
    hits = [(h, b) for h, b in res if b]
    # the head unit runs OpenSSH 5.x (QNX 2009); an adapter or laptop with a modern sshd goes last
    return sorted(hits, key=lambda hb: 0 if "OpenSSH_5." in hb[1] else 1)


def alias_command(iface, system=None):
    system = system or platform.system()
    if system == "Darwin":
        return f"sudo ifconfig {iface} alias {ALIAS_IP} netmask {ALIAS_MASK}"
    if system == "Windows":
        return f'netsh interface ipv4 add address "{iface}" {ALIAS_IP} {ALIAS_MASK}'
    return f"sudo ip addr add {ALIAS_IP}/16 dev {iface}"


def alias_undo_command(iface, system=None):
    system = system or platform.system()
    if system == "Darwin":
        return f"sudo ifconfig {iface} -alias {ALIAS_IP}"
    if system == "Windows":
        return f'netsh interface ipv4 delete address "{iface}" {ALIAS_IP}'
    return f"sudo ip addr del {ALIAS_IP}/16 dev {iface}"


# ---- automatic alias (one admin prompt, undone afterwards) ------------------------------------------------------
# A manual alternative to the Control Panel steps. On Windows a DHCP adapter cannot carry a second address, so the
# adapter is switched to static (keeping the address the adapter gave it) plus 169.254.10.10/16, and switched back to
# DHCP on undo. The state is kept in STATE_PATH so a crashed run is undone at the next start.
import os  # noqa: E402

STATE_PATH = os.path.join(os.path.expanduser("~"), "nbt-backup", "adapter-alias.json")


def _ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def alias_script(iface, current_ip=None, prefix=24, system=None, undo=False):
    """The privileged commands that add (or remove) the 169.254.10.10/16 alias on iface, as one shell/PowerShell
    script string. current_ip/prefix: the adapter-network address to keep (Windows needs it, DHCP is switched off)."""
    system = system or platform.system()
    if system == "Darwin":
        return (f"/sbin/ifconfig {iface} -alias {ALIAS_IP}" if undo
                else f"/sbin/ifconfig {iface} alias {ALIAS_IP} netmask {ALIAS_MASK}")
    if system == "Windows":
        i = _ps_quote(iface)
        if undo:
            return (f"Remove-NetIPAddress -InterfaceAlias {i} -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; "
                    f"Set-NetIPInterface -InterfaceAlias {i} -Dhcp Enabled; "
                    f"Set-DnsClientServerAddress -InterfaceAlias {i} -ResetServerAddresses")
        if not current_ip:
            raise ValueError("Windows needs the adapter's current address to keep it")
        return (f"Set-NetIPInterface -InterfaceAlias {i} -Dhcp Disabled; "
                f"New-NetIPAddress -InterfaceAlias {i} -IPAddress {current_ip} -PrefixLength {prefix} | Out-Null; "
                f"New-NetIPAddress -InterfaceAlias {i} -IPAddress {ALIAS_IP} -PrefixLength 16 | Out-Null")
    return (f"ip addr del {ALIAS_IP}/16 dev {iface}" if undo else f"ip addr add {ALIAS_IP}/16 dev {iface}")


def run_privileged(script, system=None):
    """Run script with one OS admin prompt (macOS password dialog, Windows UAC, Linux pkexec). Returns True on success."""
    system = system or platform.system()
    if system == "Darwin":
        esc = script.replace("\\", "\\\\").replace('"', '\\"')
        cmd = ["osascript", "-e", f'do shell script "{esc}" with administrator privileges']
    elif system == "Windows":
        inner = script.replace("'", "''")
        cmd = ["powershell", "-NoProfile", "-Command",
               f"$p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden "
               f"-ArgumentList '-NoProfile','-Command','{inner}'; exit $p.ExitCode"]
    else:
        cmd = ["pkexec", "sh", "-c", script]
    try:
        return subprocess.run(cmd, timeout=120).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def add_alias(iface, current_ip=None, prefix=24, system=None, runner=run_privileged):
    system = system or platform.system()
    if not runner(alias_script(iface, current_ip, prefix, system), system):
        return False
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump({"iface": iface, "ip": current_ip, "prefix": prefix, "system": system, "added": time.time()}, f)
    return True


def remove_alias(system=None, runner=run_privileged):
    """Undo what add_alias did (from STATE_PATH). True if nothing was pending or the undo worked."""
    try:
        with open(STATE_PATH) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return True
    if not runner(alias_script(st["iface"], st.get("ip"), st.get("prefix", 24), system or st.get("system"), undo=True),
                  system or st.get("system")):
        return False
    os.remove(STATE_PATH)
    return True


def pending_alias():
    """The interface that still carries the address add_alias gave it, or None."""
    try:
        with open(STATE_PATH) as f:
            return json.load(f)["iface"]
    except (OSError, ValueError, KeyError):
        return None


def manual_commands(iface, current_ip, prefix=24, system=None):
    """[{system, add, remove}] to type by hand: this computer's system first, with the real interface name; the other
    one with a placeholder. macOS: a terminal; Windows: PowerShell as administrator."""
    system = system or platform.system()
    rows = []
    for name in sorted({"Darwin", "Windows", system}, key=lambda n: (n != system, n)):
        target = iface if name == system else "<adapter>"
        if name == "Windows":
            add, remove = (alias_script(target, current_ip, prefix, name, undo=undo) for undo in (False, True))
        else:
            add, remove = alias_command(target, name), alias_undo_command(target, name)
        rows.append({"system": name, "add": add, "remove": remove})
    return rows


def adapter_iface(rep):
    """(iface, current_ip, prefix) of the interface that leads to the adapter, from a find() report."""
    for g in rep["gateways"]:
        if g["kind"] == "adapter" and g["iface"]:
            return g["iface"], g["local_ip"], next((i["prefix"] for i in rep["interfaces"] if i["ip"] == g["local_ip"]), 24)
    return None


def find(hosts=None, port=22, extra_targets=(), ident_port=IDENT_PORT, timeout=1.5, ifaces=None, system=None,
         scan=True, diag_port=DIAG_PORT):
    """Whole search. Returns a report dict:
       status   'ok' (HU SSH answers) | 'adapter-head' (gateway behind an adapter, HU unreachable - add the alias)
                | 'ssh-dropped' (port 22 accepts, then closes with no SSH greeting)
                | 'ssh-closed' (the HU answers - diag port open or ENET gateway found - but refuses port 22:
                  sshd is not running, SSH is not open (any more) on this unit)
                | 'gateway-only' (gateway found, the HU does not answer at all) | 'not-found'
       probes                 [{host, port, state open|refused|closed|timeout|unreachable, ms, banner}] for 22 and 6801
       host, port, banner     the HU that answered (if any)
       gateways               identification answers (VIN masked in 'vin_masked')
       interfaces             this computer's IPv4 interfaces
       advice                 human-readable next steps"""
    ifaces = local_interfaces() if ifaces is None else ifaces
    gws = search_gateways(ifaces, extra_targets, ident_port, timeout)
    for g in gws:
        g["vin_masked"] = mask_vin(g.get("vin"))
    hosts = list(hosts or HU_HOSTS)
    probes = probe_hosts(hosts, port, diag_port, timeout=max(timeout, 2.0))
    rep = {"status": "not-found", "host": None, "port": port, "banner": None, "gateways": gws,
           "interfaces": ifaces, "advice": [], "probes": probes}
    _first_ssh_host(rep, hosts, probes, port)
    state = {(x["host"], x["port"]): x["state"] for x in probes}
    if rep["status"] != "ok" and _ssh_refused(rep, hosts, state, port, diag_port, gws):
        return rep
    adapters = [g for g in gws if g["kind"] == "adapter"]
    if rep["status"] == "ok":
        if adapters and not any(g["kind"] == "enet" for g in gws):
            rep["advice"].append(f"Head unit reached through the ENET adapter ({adapters[0]['ip']}). The apps keep the "
                                 "gateway address already on the unit; do not copy the adapter's address to the car.")
        return rep
    if adapters:
        if not (scan and _scan_adapter_networks(rep, adapters, ifaces, port)):
            _adapter_advice(rep, adapters[0], ifaces, port, system)
        return rep
    _nothing_answered(rep, hosts, state, port, gws, ifaces)
    return rep


def _first_ssh_host(rep, hosts, probes, port):
    """Marks the report 'ok' with the first host whose SSH port gives a greeting."""
    for h in hosts:
        pr = next((x for x in probes if x["host"] == h and x["port"] == port), None)
        b = pr["banner"] if pr and pr["state"] == "open" else None
        if pr and pr["state"] == "open" and not b:
            b = ssh_banner(h, port)              # slow banner: give it one more, longer read
        if b:
            rep.update(status="ok", host=h, banner=b)
            return


def _ssh_refused(rep, hosts, state, port, diag_port, gws):
    """'ssh-dropped' or 'ssh-closed' with advice when the unit is there but SSH is not; True when it set one."""
    alive = [h for h in hosts if state.get((h, diag_port)) == "open"]
    refused = [h for h in hosts if state.get((h, port)) == "refused"]
    enet_gw = any(g["kind"] == "enet" for g in gws)
    dropped = [h for h in hosts if state.get((h, port)) == "closed"]
    if dropped:
        rep["status"] = "ssh-dropped"
        rep["host"] = dropped[0]
        rep["advice"].append(
            f"{dropped[0]} accepts the connection on port {port} but closes it at once, without an SSH greeting: "
            "something listens there, but no working SSH server is behind it (typically sshd started on demand by "
            "inetd fails to start, or the unit is still booting). Wait until iDrive has fully started, or restart "
            "iDrive (hold the volume knob ~30 s), then search again. If it stays like this, SSH was not opened "
            "completely - open it again with your unlock tool (this installer does not do that).")
        return True
    if refused and (alive or enet_gw):
        rep["status"] = "ssh-closed"
        rep["host"] = refused[0]
        up = (", ".join(alive) + ": diagnostics port " + str(diag_port) + " open" if alive
              else "the car gateway answers on ENET")
        rep["advice"].append(
            f"The head unit is up ({up}) "
            f"but refuses port {port} on {', '.join(refused)}: no SSH server is running there. SSH is not open on "
            "this unit right now - the unlock may not have survived a restart, or the unlock tool opened it only "
            "for its own session. Open SSH again with your unlock tool (this installer does not do that), wait "
            "until iDrive has fully started, then search again.")
        rep["advice"].append("Note: an app that says 'car found' may only have heard the gateway (UDP 6811); that "
                             "does not mean SSH is open.")
        return True
    return False


def _scan_adapter_networks(rep, adapters, ifaces, port):
    """Looks for SSH inside each adapter's own network; True (report set to 'ok') when one answers."""
    for g in adapters:
        if not g["local_ip"]:
            continue
        prefix = next((i["prefix"] for i in ifaces if i["ip"] == g["local_ip"]), 24)
        hits = scan_subnet(g["local_ip"], prefix, port, skip=(g["ip"],))
        if hits:
            rep.update(status="ok", host=hits[0][0], banner=hits[0][1], via="adapter-subnet")
            others = f" Other SSH servers there: {', '.join(h for h, _ in hits[1:])}" if len(hits) > 1 else ""
            rep["advice"].append(f"Head unit SSH found in the adapter's own network at {hits[0][0]} - no extra "
                                 "address needed." + others)
            return True
    return False


def _adapter_advice(rep, g, ifaces, port, system):
    """'adapter-head': the gateway answered through an adapter, the head unit did not; tells how to reach it."""
    ifname = g["iface"] or "<adapter interface>"
    has_ll = any(i["link_local"] and i["name"] == g["iface"] for i in ifaces)
    rep["status"] = "adapter-head"
    if has_ll:
        rep["advice"].append(f"The gateway answered through an ENET adapter's network ({g['ip']} on {ifname}) and "
                             f"{ifname} already has a 169.254.x.x address, but the head unit does not answer on "
                             f"port {port}. The adapter may not pass the head unit through; try a plain ENET cable "
                             "or check that SSH is open on the head unit.")
        return
    rep["advice"].append(f"The gateway answered through an ENET adapter with a network of its own ({g['ip']} on "
                         f"{ifname}). The head unit keeps its fixed address {HU_HOSTS[0]}: give {ifname} a "
                         f"second address {ALIAS_IP}/16, then search again:")
    rep["advice"].append("  " + alias_command(ifname, system))
    rep["advice"].append("  (remove it later: " + alias_undo_command(ifname, system) + ")")


def _nothing_answered(rep, hosts, state, port, gws, ifaces):
    """'gateway-only' or 'not-found' advice: what to check on the cable and this computer."""
    if gws:
        rep["status"] = "gateway-only"
        how = ", ".join(f"{h}:{port} {state.get((h, port))}" for h in hosts)
        rep["advice"].append(f"The car's gateway answers ({gws[0]['ip']}), but the head unit does not ({how}). "
                             "'timeout' means no answer at all: check that this computer's address on the cable is "
                             "169.254.x.x/16, that no firewall/VPN drops it, and that iDrive has finished starting.")
    elif not any(i["link_local"] for i in ifaces):
        rep["advice"].append("No 169.254.x.x address on this computer: plug the ENET cable into OBD, switch the ignition "
                             "on and set the cable's network adapter to obtain an address automatically.")
    else:
        rep["advice"].append("No car answered: ENET cable in the OBD port, ignition on, iDrive running?")

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", action="append", help="head unit address to try (repeatable; default the fixed ones)")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--gateway", action="append", default=[], help="also ask this gateway address directly")
    p.add_argument("--ident-port", type=int, default=IDENT_PORT)
    p.add_argument("--diag-port", type=int, default=DIAG_PORT)
    p.add_argument("--timeout", type=float, default=1.5)
    p.add_argument("--json", action="store_true")
    p.add_argument("--print-host", action="store_true")
    p.add_argument("--fix", action="store_true", help="adapter case: add the 169.254.10.10 alias (one admin prompt) and search again")
    p.add_argument("--unfix", action="store_true", help="remove the alias added by --fix (Windows: back to DHCP)")
    a = p.parse_args(argv)
    if a.unfix:
        ok = remove_alias()
        print("alias removed" if ok else "could not remove the alias - see " + STATE_PATH)
        return 0 if ok else 1
    rep = find(a.host, a.port, a.gateway, a.ident_port, a.timeout, diag_port=a.diag_port)
    if a.fix and rep["status"] == "adapter-head" and adapter_iface(rep):
        iface, ip, prefix = adapter_iface(rep)
        print(f"adding {ALIAS_IP}/16 on {iface} (the OS asks for the admin password once)...", file=sys.stderr)
        if add_alias(iface, ip, prefix):
            time.sleep(2)
            rep = find(a.host, a.port, a.gateway, a.ident_port, a.timeout, diag_port=a.diag_port)
            rep["advice"].append("Alias added; remove it when done: python3 nbt_netfind.py --unfix")
    if a.print_host:
        print(rep["host"] if rep["status"] == "ok" else "")
    elif a.json:
        safe = dict(rep, gateways=[{k: v for k, v in g.items() if k != "vin"} for g in rep["gateways"]])
        print(json.dumps(safe, indent=2))
    else:
        for i in rep["interfaces"]:
            print(f"  interface {i['name']:<10} {i['ip']}/{i['prefix']}" + ("  (link-local)" if i["link_local"] else ""))
        for g in rep["gateways"]:
            print(f"  gateway   {g['ip']:<16} {g['kind']:<8} via {g['iface'] or '?'}  DIAGADR{g['diagadr']}  "
                  f"VIN {g['vin_masked']}")
        for x in rep.get("probes", []):
            print(f"  tcp       {x['host']}:{x['port']:<5} {x['state']:<11} {x['ms']:>5} ms  {x['banner'] or ''}")
        if rep["host"] and rep["status"] == "ok":
            print(f"  head unit {rep['host']}:{rep['port']}  {rep['banner']}")
        print("status:", rep["status"])
        for line in rep["advice"]:
            print(line)
    return {"ok": 0, "adapter-head": 2, "ssh-closed": 3, "ssh-dropped": 4}.get(rep["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
