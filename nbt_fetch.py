"""nbt_fetch.py - our apps from nbte.online for an installer that has no packages folder next to it.

    sync(cache, log)    GET <cloud>/v1/apps (name, version, sha256, size of each of our apps), then for each app that
                        is missing or older in the cache: GET <cloud>/v1/apps/<Name>/<version>.pkg, check its size and
                        sha256 against the list, unpack it (every file checked against the sha256 the package carries)
                        into a temp folder and swap it in. The cache is then an ordinary catalog (nbt_apps.catalog).
    unpack(blob, dest)  a deck_client.pack blob (NDKPKG1) -> an app folder

Nothing is written to the car here: the installer installs from the cache the usual way (backup, write, read-back).
NBTE_CLOUD overrides the address (a local nbt_cloud.py for tests). Stdlib only.
"""
import hashlib
import json
import os
import shutil
import struct
import tempfile
import urllib.request

CLOUD = os.environ.get("NBTE_CLOUD") or "https://nbte.online"
CACHE = os.path.join(os.path.expanduser("~"), "nbt-backup", "packages")
MAX_PKG = 32 << 20                                           # what Deck takes, see NDK_MAX_PKG
TIMEOUT = 30


class FetchError(Exception):
    pass


def _get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "nbte-installer"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(limit + 1)
    except OSError as e:                                     # URLError and HTTPError are OSErrors
        raise FetchError("%s: %s" % (url, getattr(e, "reason", e))) from e
    if len(data) > limit:
        raise FetchError("%s: more than %d bytes" % (url, limit))
    return data


def index(base=None):
    """[{"name", "title", "version", "sha256", "bytes"}] of our apps on the cloud"""
    try:
        apps = json.loads(_get((base or CLOUD).rstrip("/") + "/v1/apps", 1 << 20))["apps"]
        return [a for a in apps if isinstance(a.get("name"), str) and isinstance(a.get("version"), str)]
    except (ValueError, KeyError, TypeError) as e:
        raise FetchError("the app list from %s is not readable: %s" % (base or CLOUD, e)) from e


def _safe(rel):
    parts = rel.split("/")
    return bool(rel) and not rel.startswith("/") and all(p not in ("", ".", "..") and not p.startswith(".")
                                                          for p in parts) and "\\" not in rel and "\0" not in rel


def unpack(blob, dest):
    """NDKPKG1 blob -> files under dest (created); returns (name, version). Raises FetchError on any damage."""
    if blob[:8] != b"NDKPKG1\n" or len(blob) < 60:
        raise FetchError("not an app package")
    name, version = blob[8:40].rstrip(b"\0").decode(), blob[40:56].rstrip(b"\0").decode()
    (count,), pos = struct.unpack_from("<I", blob, 56), 60
    if not 1 <= count <= 128:
        raise FetchError("package of %s: %d files" % (name, count))
    for _ in range(count):
        if pos + 40 > len(blob):
            raise FetchError("package of %s is cut short" % name)
        plen, mode, dlen = struct.unpack_from("<HHI", blob, pos)
        digest, pos = blob[pos + 8:pos + 40], pos + 40
        rel, data = blob[pos:pos + plen].decode("utf-8", "replace"), blob[pos + plen:pos + plen + dlen]
        pos += plen + dlen
        if len(data) != dlen or not _safe(rel):
            raise FetchError("package of %s: bad file %r" % (name, rel))
        if hashlib.sha256(data).digest() != digest:
            raise FetchError("package of %s: %s does not match its sha256" % (name, rel))
        path = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        os.chmod(path, 0o755 if mode & 1 else 0o644)
    if pos != len(blob):
        raise FetchError("package of %s has extra bytes" % name)
    return name, version


def _version_in(d):
    try:
        with open(os.path.join(d, "version.txt"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def _fetch_app(app, cache, base):
    """One app of the list: download, check against the list, unpack beside the old copy and swap it in."""
    name, version = app["name"], app["version"]
    dest = os.path.join(cache, name)
    blob = _get("%s/v1/apps/%s/%s.pkg" % (base, name, version), MAX_PKG)
    if len(blob) != app.get("bytes") or hashlib.sha256(blob).hexdigest() != app.get("sha256"):
        raise FetchError("%s %s: the download does not match the list (size or sha256)" % (name, version))
    tmp = tempfile.mkdtemp(prefix="." + name + "-", dir=cache)
    try:
        pname, pversion = unpack(blob, tmp)
        if pname != name or (pversion and pversion != version[:16]):
            raise FetchError("%s %s: the package says %s %s" % (name, version, pname, pversion))
        old = dest + ".old"
        shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(dest):
            os.rename(dest, old)
        os.rename(tmp, dest)
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def sync(cache=CACHE, log=print, base=None, failed=None):
    """Brings the cache up to the cloud's versions of our apps; returns the names it downloaded.

    One app that cannot be fetched does not keep the others away: its name goes into the list `failed` and the rest
    go on. FetchError only when the list itself cannot be read, or when nothing came and something failed."""
    base = (base or CLOUD).rstrip("/")
    os.makedirs(cache, exist_ok=True)
    got, errors = [], []
    for app in index(base):
        name, version = app["name"], app["version"]
        try:
            if not _safe(name) or "/" in name:
                raise FetchError("app name %r" % name)
            if _version_in(os.path.join(cache, name)) == version:
                continue
            log("  %s %s: %s" % (name, version, base))
            _fetch_app(app, cache, base)
        except FetchError as e:
            log("  ! %s" % e)
            errors.append(e)
            if failed is not None:
                failed.append(name)
            continue
        got.append(name)
    if errors and not got:
        raise errors[0]
    return got
