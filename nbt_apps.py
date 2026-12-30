"""nbt_apps.py - the logic behind nbt_installer.py (no Tk here, so it is unit-tested on its own).

  catalog(dir)          our app folders ready to install (packages/<App>/ with <App>.manifest)
  parse_info(text)      the head unit's INFO answer (deck_client) -> deck version, installed apps
  merge(catalog, info)  one row per app: what is here, what is on the car, what the buttons may do
  SshBootstrap          one-time install of the App Installer itself (or any app) over SSH, for a head unit that does
                        not run Deck yet: backup -> write .part -> read-back sha256 -> rename, same as the engine's
                        invariant. /var/opt/hmi/data/ID5/Plugins is on the writable /var partition: no remount.
Python 3.9+ (macOS system Python has the Tk), stdlib only; paramiko only for SshBootstrap (imported lazily).
"""
import hashlib
import json
import os
import re
import time

import nbt_eco

PLUGINS_DIR = "/var/opt/hmi/data/ID5/Plugins"
def app_folder(app):
    """The source folder of one of our apps under apps/: the car name in lower case, "Apps" is apps-menu."""
    return "apps-menu" if app == "Apps" else app.lower()


OURS = ("Apps", "Deck", "RCDash", "HeroSwap", "RCBridge", "NetLink", "Weather", "UiLab", "PlayNav", "HudTach", "Diag", "Browser", "Telegram", "EngineMon", "Themes")     # built in this repo; the rest of packages is third-party
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,30}$")
THEME_PREFIX = "Theme_"                 # a theme of its own: files for the Themes app, no program


class AppError(Exception):
    pass


def is_theme(name, meta):
    """A theme package: built in this repo too, but kept out of OURS because a new theme is no new app."""
    return name.startswith(THEME_PREFIX) and bool((meta or {}).get("theme"))


def built_in_themes(cat):
    """The theme packages of a catalog() whose looks the Themes app next to them brings itself: they stay in the
    catalog for the cars that have them, a list offers them to nobody else."""
    app = cat.get("Themes")
    return {n for n, c in cat.items() if app and is_theme(n, c.get("meta")) and c.get("dir")
            and nbt_eco.shipped_with(c["dir"], app["dir"])}


# ---- catalog ---------------------------------------------------------------------------------------------------
def _title(app_dir, name):
    xml = os.path.join(app_dir, name + ".xml")
    try:
        with open(xml, encoding="utf-8", errors="replace") as f:
            m = re.search(r'<pluginApp\b[^>]*\btext="([^"]*)"', f.read())
        return m.group(1) if m else name
    except OSError:
        return name


def catalog(root, names=OURS, admin=False):
    """{name: {"dir", "version", "title"}} for app folders under root that have <App>.manifest and <App> binary, or
    nbtapp.ini headless=yes or web=<page>. Theme packages come along with OURS. audience=admin apps (Diag) only with
    admin=True."""
    out = {}
    if not root or not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        maybe_theme = names is OURS and name.startswith(THEME_PREFIX)
        if names is not None and name not in names and not maybe_theme:
            continue
        if not NAME_RE.match(name) or not os.path.isdir(d):
            continue
        try:
            meta = nbt_eco.load(d)
        except ValueError:
            meta = None                                        # broken nbtapp.ini: treat as an app without one
        if maybe_theme and not is_theme(name, meta):
            continue
        plugin = os.path.isfile(os.path.join(d, name + ".manifest")) and os.path.isfile(os.path.join(d, name))
        page = (meta or {}).get("web")
        if not plugin and not (meta or {}).get("headless") and not (page and os.path.isfile(os.path.join(d, page))):
            continue
        if (meta or {}).get("admin_only") and not admin:
            continue
        vf = os.path.join(d, "version.txt")
        try:
            with open(vf) as f:
                version = f.read().strip() or "dev"
        except OSError:
            version = "dev"
        title = (meta or {}).get("title") or _title(d, name)
        out[name] = {"dir": d, "version": version, "title": title, "meta": meta}
    return out


def restart_note(app):
    """The end of the log line: the Themes app sees a theme's own package at once, the rest needs a restart."""
    return "Open Themes on iDrive." if app.startswith("Theme_") else "Restart iDrive: hold the volume knob ~30 s."


def _runs_without_program(src_dir, names):
    """Whether nbtapp.ini says that this package needs no plug-in: a theme, a web app, files for other apps."""
    try:
        meta = nbt_eco.load(src_dir) or {}
    except ValueError:
        return False
    if meta.get("theme"):
        return meta["theme"] + "--base.theme" in names
    return bool(meta.get("headless")) or meta.get("web") in names


def find_catalog(here):
    """the packages folder: next to the program (packaged build) or in the monorepo (../packages)"""
    for c in (os.path.join(here, "packages"), os.path.join(here, "..", "packages")):
        if os.path.isdir(c):
            return os.path.normpath(c)
    return None


# ---- INFO ------------------------------------------------------------------------------------------------------
def parse_info(text):
    """'deck 1.0.0\\napp NAME VERSION... backups=N\\ngone NAME backups=N\\n' -> (deck_version,
    {name: {"version", "backups", "gone"}}). VERSION may contain spaces (e.g. '2026-11-25 d930e2e+ c');
    '-' = no version.txt. gone = removed from the car, backups kept (Roll back brings it back; Deck >= 1.1.0)."""
    deck, apps = None, {}
    for line in text.splitlines():
        w = line.split()
        if len(w) >= 2 and w[0] == "deck":
            deck = w[1]
        elif len(w) >= 3 and w[0] == "app" and w[-1].startswith("backups="):
            ver = " ".join(w[2:-1]) or "-"
            try:
                backups = int(w[-1].split("=", 1)[1])
            except ValueError:
                backups = 0
            apps[w[1]] = {"version": None if ver == "-" else ver, "backups": backups, "gone": False}
        elif len(w) == 3 and w[0] == "gone" and w[2].startswith("backups=") and w[1] not in apps:
            try:
                backups = int(w[2].split("=", 1)[1])
            except ValueError:
                backups = 0
            apps[w[1]] = {"version": None, "backups": backups, "gone": True}
    return deck, apps


# ---- rows ------------------------------------------------------------------------------------------------------
NOT_INSTALLED, UP_TO_DATE, UPDATE, CAR_ONLY, UNKNOWN = "not installed", "up to date", "update", "on car only", "?"
INSTALLED, REMOVED = "installed", "removed (backup)"
IN_DEVELOPMENT = "in development"                            # nbtapp.ini development=yes: not offered for install
NEWER = "newer on car"                                       # the car has a later SemVer than the catalog: no update offered


def parse_features(text):
    """INFO 'feature NAME' lines (Deck >= 1.2.0: e.g. 'feature internet' while the website is reachable)"""
    return {w[1] for w in (line.split() for line in text.splitlines()) if len(w) == 2 and w[0] == "feature"}


def merge(cat, installed, show_all=False, env=None):
    """rows sorted: ours first, themes last. installed=None means not connected yet. env: capabilities seen on the spot
    (nbt_eco.env_from_info). Each row carries "needs": dependency lines from nbtapp.ini (nbt_eco.describe)."""
    rows = []
    names = set(cat) - (built_in_themes(cat) - set(installed or {}))
    if installed is not None:
        names |= set(installed) if show_all else set(n for n in installed if n in OURS)
    themes = {n for n in cat if is_theme(n, cat[n].get("meta"))}
    for n in sorted(names, key=lambda x: (x in themes, x not in OURS, x.lower())):
        c = cat.get(n)
        i = installed.get(n) if installed is not None else None
        gone = bool(i and i.get("gone"))
        dev = bool(c and (c.get("meta") or {}).get("development"))
        if installed is None:
            state = IN_DEVELOPMENT if dev else UNKNOWN
        elif i is None:
            state = IN_DEVELOPMENT if dev else NOT_INSTALLED
        elif gone:
            state = REMOVED
        elif c is None:
            state = CAR_ONLY
        elif (i["version"] or "-") == c["version"]:
            state = UP_TO_DATE
        elif i["version"] is None and c["version"] == "dev":
            state = INSTALLED                                  # neither side has a version: cannot compare
        else:
            state = NEWER if nbt_eco.vcmp(i["version"], c["version"]) == 1 else UPDATE
        rows.append({
            "name": n,
            "theme": n in themes,
            "title": c["title"] if c else "",
            "local": c["version"] if c else "",
            "car": ("" if i is None or gone else (i["version"] or "(no version)")),
            "backups": 0 if i is None else i["backups"],
            "state": state,
            "can_install": c is not None and not dev,
            "can_remove": i is not None and not gone and n != "Deck",       # the installer does not remove itself over itself
            "can_rollback": i is not None and i["backups"] > 0,
            "needs": nbt_eco.describe(n, cat, installed or {}, env),
            "deps_ok": nbt_eco.plan_install(n, cat, installed or {}, env)["ok"],
        })
    return rows


# ---- SSH bootstrap ---------------------------------------------------------------------------------------------
def _q(path):
    if "'" in path:
        raise AppError("bad path %r" % path)
    return "'%s'" % path


class SshBootstrap:
    """install / remove a plugin folder over SSH (root on the head unit). Every overwritten or removed file is copied
    to backup_root/<App>-<time>/ here first, with manifest.json (sha256 per file)."""

    def __init__(self, host, user, password, port=22, log=print, plugins_dir=PLUGINS_DIR):
        self.host, self.user, self.password, self.port = host, user, password, port
        self.log, self.plugins_dir = log, plugins_dir
        self.client = None

    def connect(self):
        try:
            import paramiko
        except ImportError:
            raise AppError("SSH needs paramiko: python3 -m pip install paramiko")
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            c.connect(self.host, port=self.port, username=self.user, password=self.password, timeout=8,
                      banner_timeout=15, auth_timeout=15, look_for_keys=False, allow_agent=False)
        except Exception as e:  # noqa: BLE001 - paramiko raises many types; all mean "no SSH"
            if "no acceptable host key" in str(e):
                # the head unit's OpenSSH 5.2 signs only with ssh-rsa (SHA-1); paramiko 5 removed it
                raise AppError("SSH to %s:%d: the head unit offers only an ssh-rsa host key, and paramiko %s no longer "
                               "accepts it. Fix: pip install -r installer/requirements.txt (paramiko<5)"
                               % (self.host, self.port, paramiko.__version__))
            raise AppError("no SSH to %s:%d (%s). ENET cable / adapter, ignition on, SSH opened on the head unit, "
                           "password?" % (self.host, self.port, e))
        self.client = c
        rc, out, _ = self.run("uname -a")
        self.log("SSH %s@%s: %s" % (self.user, self.host, out.strip() or "rc=%d" % rc))

    def close(self):
        if self.client:
            self.client.close()
            self.client = None

    def run(self, cmd, data=None, timeout=60):
        stdin, stdout, stderr = self.client.exec_command(cmd, timeout=timeout)
        if data is not None:
            stdin.write(data)
            stdin.channel.shutdown_write()
        out = stdout.read()
        err = stderr.read()
        return stdout.channel.recv_exit_status(), out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    def read(self, path):
        stdin, stdout, _ = self.client.exec_command("cat %s" % _q(path), timeout=60)
        data = stdout.read()
        if stdout.channel.recv_exit_status() != 0:
            raise AppError("cannot read %s" % path)
        return data

    def listdir(self, path):
        rc, out, _ = self.run("ls %s 2>/dev/null" % _q(path))
        return [] if rc else [n for n in out.split() if n not in (".", "..") and not n.endswith(".part")]

    def exists(self, path):
        return self.run("test -e %s" % _q(path))[0] == 0

    def _stop_daemons(self, app, dest, names):
        """Stop the app's helper processes before their files are replaced, so the new build is what runs next.
        <name>-qnx tools know "stop"; other extension-less executables (e.g. Weather's weatherd) are slain by name.
        The plugin library itself (= the app name) lives inside HmiMain3D and is never touched here."""
        for n in names:
            path = _q(dest + "/" + n)
            if n.endswith("-qnx"):
                self.run("test -x %s && %s stop; true" % (path, path))
            elif n != app and "." not in n:
                self.run("test -x %s && slay -f %s 2>/dev/null; true" % (path, _q(n)))

    def backup(self, app, backup_root):
        dest = "%s/%s" % (self.plugins_dir, app)
        files = self.listdir(dest)
        if not files:
            return None
        base = os.path.join(backup_root, "%s-%s" % (app, time.strftime("%Y%m%d-%H%M%S")))
        os.makedirs(backup_root, exist_ok=True)
        bdir, n = base, 1
        while True:                                   # never reuse a folder: two backups in one second stay apart
            try:
                os.mkdir(bdir)
                break
            except FileExistsError:
                n += 1
                bdir = "%s-%d" % (base, n)
        entries = []
        for f in files:
            data = self.read(dest + "/" + f)
            with open(os.path.join(bdir, f), "wb") as fh:
                fh.write(data)
            entries.append({"remote": dest + "/" + f, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        with open(os.path.join(bdir, "manifest.json"), "w") as fh:
            json.dump({"created": time.strftime("%Y-%m-%d %H:%M:%S"), "host": self.host, "app": app,
                       "files": entries}, fh, indent=1)
        self.log("backup of %s on the car (%d files): %s" % (app, len(entries), bdir))
        return bdir

    def install(self, app, src_dir, backup_root, themes=None):
        """Writes the app folder, every file read back and compared. `themes`: the ids of the themes the owner wants;
        files of the other ones are not sent, and the ones already on the car go once the new files are in place. A
        theme this version does not bring any more is not in the owner's list: the car keeps it."""
        if not NAME_RE.match(app):
            raise AppError("bad app name %r" % app)
        names = sorted(n for n in os.listdir(src_dir) if os.path.isfile(os.path.join(src_dir, n))
                       and NAME_RE.match(n))
        if app not in names and not _runs_without_program(src_dir, names):
            raise AppError("%s has no %s binary" % (src_dir, app))
        offered = {nbt_eco.theme_of(n) for n in names}
        if themes is not None:
            names = [n for n in names if not nbt_eco.theme_of(n) or nbt_eco.theme_of(n) in themes]
        dest = "%s/%s" % (self.plugins_dir, app)
        self._stop_daemons(app, dest, names)
        self.backup(app, backup_root)
        rc, _, err = self.run("mkdir -p %s" % _q(dest))
        if rc:
            raise AppError("mkdir %s: %s" % (dest, err.strip()))
        for n in names:
            with open(os.path.join(src_dir, n), "rb") as fh:
                data = fh.read()
            part = "%s/.%s.part" % (dest, n)
            rc, _, err = self.run("cat > %s" % _q(part), data=data)
            back = self.read(part) if rc == 0 else b""
            if rc or hashlib.sha256(back).digest() != hashlib.sha256(data).digest():
                self.run("rm -f %s" % _q(part))
                raise AppError("%s: write/verify failed (sent %d bytes, read back %d) %s"
                               % (n, len(data), len(back), err.strip()))
            rc, _, err = self.run("mv -f %s %s" % (_q(part), _q(dest + "/" + n)))
            if rc:
                raise AppError("mv %s: %s" % (n, err.strip()))
            if os.access(os.path.join(src_dir, n), os.X_OK) or n == app or n.endswith("-qnx"):
                self.run("chmod 755 %s" % _q(dest + "/" + n))
            self.log("  %-16s %7d bytes  verified (sha256 %s)" % (n, len(data), hashlib.sha256(data).hexdigest()[:12]))
        if themes is not None:
            self._drop_themes(dest, offered - set(themes))
        self.run("for s in /bin/sync /usr/bin/sync /proc/boot/sync; do test -x $s && $s && break; done; true")
        self.log("%s installed in %s. %s" % (app, dest, restart_note(app)))

    def _drop_themes(self, dest, unwanted):
        """Removes the files of the themes the owner did not choose; install() has just backed the folder up."""
        for n in self.listdir(dest):
            if NAME_RE.match(n) and nbt_eco.theme_of(n) and nbt_eco.theme_of(n) in unwanted:
                self.run("rm -f %s" % _q(dest + "/" + n))
                self.log("  %-16s removed (theme not chosen)" % n)

    def _before_remove(self, app, dest):
        """nbtapp.ini before_remove=<program> [word]: the app takes back what it changed outside its own folder (Themes:
        the stock menu files). After the folder is gone nothing could do that, so a failure stops the removal."""
        ini = "%s/%s" % (dest, nbt_eco.INI)
        text = self.read(ini).decode("utf-8", "replace") if self.exists(ini) else ""
        command = nbt_eco.parse(text)["before_remove"]
        if not command:
            return
        self.log("%s takes its changes back..." % app)
        program = [_q("%s/%s" % (dest, command[0]))] + [_q(word) for word in command[1:]]
        rc, out, err = self.run(" ".join(program), timeout=180)
        if rc:
            raise AppError("%s could not undo its changes, not removed: %s" % (app, (err or out).strip()[-200:]))

    def remove(self, app, backup_root):
        if not NAME_RE.match(app):
            raise AppError("bad app name %r" % app)
        dest = "%s/%s" % (self.plugins_dir, app)
        if not self.exists(dest):
            raise AppError("%s is not installed (%s)" % (app, dest))
        self._before_remove(app, dest)
        self._stop_daemons(app, dest, self.listdir(dest))
        if not self.backup(app, backup_root):
            self.log("(%s is empty, nothing to back up)" % dest)
        self.run("rm -rf %s" % _q(dest))
        if self.exists(dest):
            raise AppError("%s is still there" % dest)
        self.log("%s removed. %s" % (app, restart_note(app)))
