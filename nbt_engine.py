"""nbt_engine.py - puts the engine of our Browser app on the head unit over SSH.

    fetch(cache, log)              pinned engine release from its author's repository into a cache on this computer
                                   (size and sha256 checked against ENGINE); a good copy in the cache is used as it is
    install(ssh, path, backups)    ssh: a connected nbt_apps.SshBootstrap. Browser present -> free space -> .part ->
                                   read back sha256 -> rename -> engine.conf the same way (its old text backed up here)

The engine (QtWebKit, about 61 MB) is a separate program with its own licences: we do not host it, the Browser package
does not carry it. Every engine has its own file name (wkscreen-<sha>), so the running or the previous one is never
overwritten: QNX caches executables, and the old file is the way back. Stdlib only.
"""
import hashlib
import os
import re
import time
import urllib.request

from nbt_apps import AppError, _q

RELEASES = "https://github.com/nbte-online/nbte-browser-engine/releases/download"
ENGINE = {"tag": "v0.2.0-alpha.3", "file": "wkscreen-3e81b74f", "bytes": 63807460,
          "sha256": "3e81b74fc74be0290b935ee513d09168b090b9c4112d3f9fe399e45a89bb5142"}
ENGINE_DIR = "/var/opt/browser-wk"                            # engine_dir in the Browser's browser.conf
CACHE = os.path.join(os.path.expanduser("~"), "nbt-backup", "engine")
KEEP_FREE = 32 << 20                                          # left free on the unit's /var after the write
CHUNK = 256 << 10


def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(cache=CACHE, log=print, progress=None, engine=None, base=RELEASES):
    """Downloads the pinned engine unless a good copy is in the cache; returns its path. AppError on any mismatch."""
    e = engine or ENGINE
    dest, part = os.path.join(cache, e["file"]), os.path.join(cache, e["file"] + ".part")
    if os.path.isfile(dest) and _file_sha256(dest) == e["sha256"]:
        return dest
    os.makedirs(cache, exist_ok=True)
    url = "%s/%s/%s" % (base, e["tag"], e["file"])
    log("  %s (%d MB)" % (url, e["bytes"] >> 20))
    digest, got = hashlib.sha256(), 0
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "nbte-installer"})
        with urllib.request.urlopen(req, timeout=30) as r, open(part, "wb") as f:
            for block in iter(lambda: r.read(CHUNK), b""):
                got += len(block)
                if got > e["bytes"]:
                    break
                f.write(block)
                digest.update(block)
                if progress:
                    progress(got, e["bytes"])
        if got != e["bytes"] or digest.hexdigest() != e["sha256"]:
            raise AppError("%s: the download does not match the release (size or sha256)" % e["file"])
        os.replace(part, dest)
    except OSError as err:                                    # URLError and HTTPError are OSErrors
        raise AppError("%s: %s" % (url, getattr(err, "reason", err))) from err
    finally:
        if os.path.exists(part):
            os.unlink(part)
    return dest


def free_bytes(ssh, path):
    """Free space of the partition that holds path (df -k: the number in front of the first percentage)."""
    _rc, out, _err = ssh.run("df -k %s" % _q(path))
    m = re.search(r"(\d+)\s+\d+%", out)
    if not m:
        raise AppError("cannot read the free space of %s: %s" % (path, out.strip()[:120]))
    return int(m.group(1)) * 1024


def _remote_sha256(ssh, path, total=0, progress=None):
    _in, out, _err = ssh.client.exec_command("cat %s" % _q(path), timeout=120)
    digest, got = hashlib.sha256(), 0
    for block in iter(lambda: out.read(CHUNK), b""):
        digest.update(block)
        got += len(block)
        if progress:
            progress(got, max(total, got))
    return digest.hexdigest() if out.channel.recv_exit_status() == 0 else None


def _write_verified(ssh, chunks, sha256, dest, mode, total=0, progress=None):
    """chunks -> .part next to dest, read back, renamed only when the sha256 is right."""
    folder, name = dest.rsplit("/", 1)
    part = "%s/.%s.part" % (folder, name)
    stdin, stdout, _err = ssh.client.exec_command("cat > %s" % _q(part), timeout=120)
    sent = 0
    try:
        for block in chunks:
            stdin.write(block)
            sent += len(block)
            if progress:
                progress(sent, max(total, sent))
        stdin.channel.shutdown_write()
        rc = stdout.channel.recv_exit_status()
    except OSError as e:                                      # the unit closed the pipe, for example a full disk
        ssh.run("rm -f %s" % _q(part))
        raise AppError("%s: write failed after %d bytes (%s)" % (name, sent, e)) from e
    if rc or _remote_sha256(ssh, part, total, progress) != sha256:
        ssh.run("rm -f %s" % _q(part))
        raise AppError("%s: write/verify failed, nothing was replaced" % name)
    rc, _out, err = ssh.run("chmod %s %s && mv -f %s %s" % (mode, _q(part), _q(part), _q(dest)))
    if rc:
        raise AppError("mv %s: %s" % (name, err.strip()))


def conf_text(old, exe):
    """engine.conf for this engine: exe= and kind=screen are set, the view gets a default, other lines stay."""
    lines = [x for x in old.splitlines() if x.strip() and x.split("=", 1)[0].strip() not in ("exe", "kind")]
    if not any(x.startswith("view=") for x in lines):
        lines.append("view=0 0 1440 540")                     # only used when LayerManager cannot tell the area
    return "\n".join(["exe=" + exe, "kind=screen"] + lines) + "\n"


def _backup_conf(ssh, conf, backups):
    """engine.conf of the unit into the backups on this computer; returns its text ('' when there is none)."""
    if not ssh.exists(conf):
        return ""
    data = ssh.read(conf)
    folder = os.path.join(backups, "Browser-engine-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "engine.conf"), "wb") as f:
        f.write(data)
    ssh.log("backup of engine.conf: %s" % folder)
    return data.decode("utf-8", "replace")


def _need_space(ssh, folder, size):
    free = free_bytes(ssh, folder)
    if free < size + KEEP_FREE:
        old = [n for n in ssh.listdir(folder) if n.startswith("wkscreen-")]
        raise AppError("not enough space on the unit: %d MB free, %d MB needed%s" % (
            free >> 20, (size + KEEP_FREE) >> 20,
            "; engines already in %s: %s" % (folder, ", ".join(old)) if old else ""))


def check_space(ssh, engine=None, folder=ENGINE_DIR):
    """AppError when the engine is not on the unit yet and has no room there: asked before the app is written."""
    e = engine or ENGINE
    if not ssh.exists("%s/%s" % (folder, e["file"])):
        _need_space(ssh, folder if ssh.exists(folder) else folder.rsplit("/", 1)[0], e["bytes"])


def install(ssh, path, backups, progress=None, engine=None, folder=ENGINE_DIR):
    """The engine file at path (from fetch) -> folder on the unit, then engine.conf points the Browser at it."""
    e = engine or ENGINE
    if _file_sha256(path) != e["sha256"]:
        raise AppError("%s is not the pinned engine (sha256)" % path)
    if not ssh.exists("%s/Browser" % ssh.plugins_dir):
        raise AppError("Browser is not on the unit: install the app first")
    rc, _out, err = ssh.run("mkdir -p %s" % _q(folder))
    if rc:
        raise AppError("mkdir %s: %s" % (folder, err.strip()))
    dest, conf = "%s/%s" % (folder, e["file"]), folder + "/engine.conf"
    if ssh.exists(dest) and _remote_sha256(ssh, dest, e["bytes"], progress) == e["sha256"]:
        ssh.log("  %s is already on the unit, sha256 verified" % e["file"])
        ssh.run("chmod 755 %s" % _q(dest))
    else:
        _need_space(ssh, folder, e["bytes"])
        with open(path, "rb") as f:
            _write_verified(ssh, iter(lambda: f.read(CHUNK), b""), e["sha256"], dest, "755", e["bytes"], progress)
        ssh.log("  %s %d bytes  verified (sha256 %s)" % (e["file"], e["bytes"], e["sha256"][:12]))
    old = _backup_conf(ssh, conf, backups)
    new = conf_text(old, e["file"]).encode()
    if new != old.encode():
        _write_verified(ssh, [new], hashlib.sha256(new).hexdigest(), conf, "644")
    ssh.run("for s in /bin/sync /usr/bin/sync /proc/boot/sync; do test -x $s && $s && break; done; true")
    ssh.log("engine.conf: exe=%s" % e["file"])
