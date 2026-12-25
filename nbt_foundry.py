"""nbt_foundry.py - NBTFoundry apps for a car, used by the App Installer page and by the nbte.online site.

    packages(base)          the site's list of these apps: versions, author's release url, size, sha256, our words
    plan(pkg, all, text)    what to send, in order: NBT Manager first when Deck's INFO text says the car has none
    build(pkg, pre)         (app, version, NDKNBT1 bytes): the author's release downloaded, checked, never changed
    installed(text)         {package id: version} from Deck's INFO text

Their launcher in the car verifies the signature with a public key pinned here (nbtf-keys/*.pem, sha256 below), so a
list that names another key or a changed file is refused. We host none of the files. Needs Deck >= 1.4.0 ("can nbtf").
"""
import hashlib
import json
import os
import re
import struct
import urllib.request

import deck_client as dc
import nbt_fetch

INDEX = "nbtfoundry"
MANAGER = "manager"
KEY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nbtf-keys")
KEYS = {"manager": ("manager-public.pem", "64ad1009eff77104042914ced93451f1da9889264e1365302a267f7bffd84a02"),
        "apps": ("apps-public.pem", "a1604fd496d04934a6682af986989d63cce849cf0f85f67ffe6e81efebc095cb")}
MANAGER_FORMATS = (b"NBTRLS1\n", b"NBTRLS2\n", b"NBTRLS3\n")   # NBTRLS4 (zstd) is not supported by Deck
APP_FORMATS = (b"NBTMGR1\n", b"NBTMGR2\n")
MAX_FILE = dc.MAX_PKG - 4096
UA = {"User-Agent": "nbte.online-catalog"}


class FoundryError(Exception):
    """A package of the NBTFoundry index cannot be read or trusted."""


def key(which):
    """The pinned public key of the named kind; FoundryError when the file on disk changed."""
    name, sha = KEYS[which]
    with open(os.path.join(KEY_DIR, name), "rb") as f:
        k = f.read()
    if hashlib.sha256(k).hexdigest() != sha:
        raise FoundryError("NBTFoundry %s key changed on disk" % which)
    return k


def https_url(u):
    """The url itself when it is a sane https address, else None."""
    return u if isinstance(u, str) and u.startswith("https://") and len(u) < 400 else None


def fetch(url, limit=MAX_FILE):
    """Download an https url, at most limit bytes; FoundryError for other schemes or bigger files."""
    if not https_url(url):
        raise FoundryError("not an https url")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise FoundryError("file too big")
    return data


def packages(base=None):
    """The installable NBTFoundry packages of the site's catalog; nbt_fetch.FetchError when it cannot be read."""
    url = (base or nbt_fetch.CLOUD).rstrip("/") + "/api/catalog"
    try:
        listed = json.loads(nbt_fetch._get(url, 4 << 20))["community"]
        return [p for p in listed if p.get("index") == INDEX and (p.get("nbtf") or {}).get("open")]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise nbt_fetch.FetchError("%s is not readable: %s" % (url, e)) from e


def installed(text):
    """Deck's INFO lines about NBTFoundry -> {package id: version} ("nbtfoundry.manager": "" when installed)"""
    out = {}
    for line in text.splitlines():
        w = line.split()
        if w[:2] == ["nbtf", "manager"]:
            out["%s.%s" % (INDEX, MANAGER)] = ""
        elif w[:2] == ["nbtf", "app"] and len(w) >= 3:
            out["%s.%s" % (INDEX, w[2])] = w[3] if len(w) > 3 else ""
    return out


def plan(pkg, listed, text):
    """The packages to send for pkg, in order; FoundryError when Deck is too old or NBT Manager is not listed."""
    if "can nbtf" not in text.splitlines():
        raise FoundryError("Deck < 1.4.0")
    manager = "%s.%s" % (INDEX, MANAGER)
    if pkg["nbtf"]["kind"] == MANAGER or manager in installed(text):
        return [pkg]
    first = next((p for p in listed if p.get("id") == manager), None)
    if not first:
        raise FoundryError("NBT Manager is not in the list")
    return [first, pkg]


def build(pkg, pre=False, get=None):
    """(app id, version, NDKNBT1 bytes) of one package of the list; FoundryError when it may not be sent"""
    n = pkg.get("nbtf") or {}
    if pkg.get("index") != INDEX or not n.get("open"):
        raise FoundryError("%s: not an installable NBTFoundry app" % pkg.get("id"))
    rel = (pkg.get("prerelease") if pre else None) or pkg.get("stable") or pkg.get("prerelease")
    data = (get or fetch)(rel["url"])
    if len(data) != rel["size"] or hashlib.sha256(data).hexdigest() != rel["sha256"]:
        raise FoundryError("%s %s: the download does not match the catalog" % (n["app"], rel["version"]))
    manager = n["kind"] == MANAGER
    if data[:8] not in (MANAGER_FORMATS if manager else APP_FORMATS):
        raise FoundryError("%s %s: format %r is not supported" % (n["app"], rel["version"], data[:7]))
    compat = rel.get("compat") or ""
    if not manager:                                          # the signed header names the app and its compat
        hl = struct.unpack(">I", data[8:12])[0]
        meta = dict(l.split("=", 1) for l in data[24:24 + hl].decode("latin1").splitlines() if "=" in l)
        if meta.get("app") != n["app"] or meta.get("version") != rel["version"]:
            raise FoundryError("%s: the package is for %s %s" % (n["app"], meta.get("app"), meta.get("version")))
        compat = meta.get("compat") or compat
    if not re.match(r"^[\w.-]{1,31}$", compat):
        raise FoundryError("%s: no compat" % n["app"])
    blob = dc.pack_nbtf(dc.NBTF_MANAGER if manager else dc.NBTF_APP, n["app"], rel["version"], compat,
                        key("manager" if manager else "apps"), data)
    return n["app"], rel["version"], blob
