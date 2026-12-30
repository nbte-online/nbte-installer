#!/usr/bin/env python3
"""nbt_web.py - the App Installer as a local web app: this program is the backend (SSH and UDP, everything a browser
cannot do), the page in the browser is only the screen. A desktop installer, but the UI is a web page on
http://127.0.0.1:8790.

    python3 installer/nbt_web.py [--port 8790] [--no-browser]
    python3 installer/nbt_web.py --emulator     the same installer aimed at the running emulator instead of a car
                                                     (SSH 127.0.0.1:2222, Deck UDP 127.0.0.1:50020; tools/emu.py up)

The steps: find the unit on the ENET cable -> SSH login -> install App Installer + NetLink -> restart iDrive ->
this computer on the car Wi-Fi -> pair with App Installer -> install, update, remove and roll back apps.
  SSH  over ENET (OBD cable, 169.254.199.119, or an adapter net: nbt_netfind) or over the car Wi-Fi
       (172.16.224.1) - direct install/uninstall with backup -> write .part -> read-back sha256 -> rename
  Deck (our App Installer on the car, UDP 50020): over the car Wi-Fi or ENET; every change waits for Approve

Only 127.0.0.1 is served; every API call needs the random token from the URL this program opens (another web site
in the same browser cannot drive it). Stdlib only; paramiko for SSH (lazy).
"""
import argparse
import http.server
import ipaddress
import json
import os
import platform
import secrets
import socket
import ssl
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deck_client as dc  # noqa: E402
import nbt_apps  # noqa: E402
import nbt_eco  # noqa: E402
import nbt_engine  # noqa: E402
import nbt_fetch  # noqa: E402
import nbt_foundry  # noqa: E402
import nbt_mytheme  # noqa: E402
import nbt_netfind  # noqa: E402
import nbt_themes  # noqa: E402
import nbt_web_texts  # noqa: E402
from nbte import theme_editor  # noqa: E402   (nbt_mytheme knows where the SDK is)

WEB = os.path.join(HERE, "web")
EMULATOR_HOST, EMULATOR_SSH_PORT = "127.0.0.1", 2222        # host forwards of tools/emu.py
WIFI_HOST = dc.DEFAULT_HOST                  # head unit on its own AP (uap0)
ENET_HOST = nbt_netfind.HU_HOSTS[0]
DEFAULT_USER, DEFAULT_PASS = "root", "ts&SK412"   # widely published NBT Evo defaults; editable on the page
BACKUP_ROOT = os.path.join(os.path.expanduser("~"), "nbt-backup", "car-plugins")
STATIC = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/ndk.js": "ndk.js",
          "/style.css": "style.css", "/theme_file.js": "theme_file.js", "/theme_editor.js": "theme_editor.js",
          "/adapter-windows.svg": "adapter-windows.svg"}
CTYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css",
          ".svg": "image/svg+xml"}


class State:
    """everything the page shows; one job (network work) at a time in a worker thread"""

    def __init__(self, catalog_dir, my_themes=nbt_mytheme.FOLDER):
        self.lock = threading.Lock()
        self.my_themes, self.own = my_themes, {}     # the themes the person made on the page
        self.catalog_dir = catalog_dir
        self.remote = False                          # True: the catalog is the cache of our apps from nbte.online
        self.catalog = {}
        self.read_catalog()
        self.log, self.progress, self.code, self.banner = [], None, None, None
        self.job, self.installed, self.deck_version = None, None, None
        self.env = {}
        self.foundry, self.info = [], ""             # the NBTFoundry apps of the site's list; Deck's INFO text
        self.checks = {}
        self.adapter = None                          # (interface, its address, prefix) while the unit hides behind one
        self.emulator = False
        self.lang = "en"                     # the page says its language with every request (X-Lang)
        self.target = {"mode": "wifi", "host": WIFI_HOST, "port": dc.PORT}
        self.ssh = {"host": ENET_HOST, "user": DEFAULT_USER, "password": DEFAULT_PASS, "port": 22}

    def read_catalog(self):
        """The app folders again. The cache holds only what nbte.online lists, so all of it is shown: an app that is
        newer than this program must not be missing here. The person's own themes stand beside them."""
        self.own = nbt_mytheme.catalog(self.my_themes)
        self.catalog = {**self.own, **nbt_apps.catalog(self.catalog_dir, **({"names": None} if self.remote else {}))}

    # ---- output ----
    def say(self, *a, **_k):
        """Appends text to the shared log (keeps the last 2000 lines); the engine and Deck client log through it."""
        text = " ".join(str(x) for x in a).rstrip("\n")
        with self.lock:
            for line in text.split("\n"):
                self.log.append(line)
            del self.log[:-2000]

    def snapshot(self, since):
        """Everything the page needs in one dict: log lines after `since`, app rows, steps, job and banner."""
        steps = steps_view()
        with self.lock:
            n = len(self.log)
            since = since if 0 <= since <= n else max(0, n - 300)
            rows = nbt_apps.merge(self.catalog, self.installed, env=self.env)
            for r in rows:
                r["via_ssh"] = r["name"] in self.catalog
                r["looks"] = nbt_eco.themes(self.catalog[r["name"]]["dir"]) if r["via_ssh"] and not r["theme"] else []
            return {"busy": self.job, "log": self.log[since:], "log_next": n, "progress": self.progress,
                    "code": self.code, "banner": self.banner, "rows": rows, "deck": self.deck_version,
                    "target": self.target, "paired": self.paired(), "ssh": {k: v for k, v in self.ssh.items()
                                                                          if k != "password"},
                    "foundry": foundry_rows(self.foundry, self.info, self.lang),
                    "base": list(BASE_APPS), "catalog_dir": self.catalog_dir,
                    "catalog_from": nbt_fetch.CLOUD if self.remote else None, "steps": steps,
                    "my_themes": nbt_mytheme.listing(self.own), "emulator": self.emulator}

    # ---- the head unit we talk to through Deck ----
    def deck_args(self, **kw):
        """Arguments for the Deck client from the current target (host, port), plus kw."""
        t = self.target
        a = SimpleNamespace(host=t["host"], port=int(t["port"]), serial=None)
        a.__dict__.update(kw)
        return a

    def paired(self):
        a = self.deck_args()
        d = dc.load_devices().get("%s:%d" % (a.host, a.port))
        return d and {"name": d.get("name"), "when": d.get("paired")}

    def run(self, title, fn):
        """Starts fn as the one background job titled `title`; raises BusyError when a job is already running."""
        with self.lock:
            if self.job:
                raise BusyError(self.job)
            self.job, self.progress, self.code, self.banner = title, None, None, None
        self.say("== " + title)

        def work():
            """Body of the job thread: runs fn, logs its result or its error, stores the exit code."""
            try:
                res = fn()
                if isinstance(res, str) and res:
                    self.say(res)
            except ERRORS as e:
                self.say(T("ПОМИЛКА: %s") % e)
                with self.lock:
                    self.banner = {"kind": "error", "text": "%s: %s" % (title, e)}
            except Exception as e:  # noqa: BLE001 - shown on the page instead of a dead thread
                self.say(T("ПОМИЛКА (баг у програмі, збережи лог): %r\n%s") % (e, traceback.format_exc()))
                with self.lock:
                    self.banner = {"kind": "error", "text": "%s: %r" % (title, e)}
            finally:
                with self.lock:
                    self.job, self.code = None, None
        threading.Thread(target=work, daemon=True).start()


class BusyError(Exception):
    """A job was asked for while another one is still running."""
    pass


S = None                                     # the State, set in main()
ERRORS = (dc.DeckError, nbt_apps.AppError, nbt_fetch.FetchError, OSError, ValueError)   # expected failures: shown as a banner, not a bug
LANGS = ("en", "uk", "ru")
ACTION_UA = {"install": "встановлення", "remove": "видалення", "rollback": "відкат"}


def T(text, *args):
    """The text in the language of the page. Ukrainian is the source: a text is its own key in nbt_web_texts.TEXTS,
    and a text without a translation is shown as it is. A text is worded when it is produced, so lines already in
    the log keep the language they were written in."""
    found = nbt_web_texts.TEXTS.get(S.lang if S else "en", {}).get(text, text)
    return found % args if args else found


def worded(item):
    """A text of the module-level tables (STEPS, EMULATOR_*): a string, or (string, value, ...) to fill in."""
    return T(*item) if isinstance(item, tuple) else T(item)


# ---- jobs ------------------------------------------------------------------------------------------------------------
def deck_probe(transport):
    """is an App Installer listening? a HELLO from an unknown client is answered with 'not paired'"""
    link = dc.Link(transport, os.urandom(8))
    st, _body = link.request(dc.HELLO, tries=2)
    name = dc.STATUS_NAMES.get(st, str(st))
    return {"not paired": T("ще не сполучено"), "ok": T("сполучено")}.get(name, name)


def ssh_login(host, port=22):
    """Logs in over SSH with the saved credentials and returns the kernel line and plugin count."""
    s = nbt_apps.SshBootstrap(host, S.ssh["user"], S.ssh["password"], port, log=lambda _t: None)
    s.connect()
    try:
        _rc, out, _ = s.run("uname -sr; ls %s 2>/dev/null | wc -l" % nbt_apps.PLUGINS_DIR)
        return " / ".join(x.strip() for x in out.strip().splitlines())
    finally:
        s.close()


# ---- preparation over SSH (ENET) ----------------------------------------------------------------------------
BASE_APPS = ("Deck", "NetLink")                # App Installer + Internet app: everything else goes on in step 3
def fetch_apps():
    """our apps from nbte.online into the cache (nbt_fetch), then the catalog is read again"""
    failed = []
    got = nbt_fetch.sync(S.catalog_dir, log=S.say, failed=failed)
    with S.lock:
        S.read_catalog()
    if failed:
        S.say(T("(не завантажилось: %s)") % ", ".join(failed))
    return T("Застосунки з %s: %s") % (nbt_fetch.CLOUD, ", ".join(got) if got else T("усе вже є"))


def use_bundled_certificates():
    """A packaged Python looks for certificate authorities where they were on the build machine. When there are none
    on this computer, https goes by the list of certifi, which the packaged program carries."""
    paths = ssl.get_default_verify_paths()
    if paths.cafile or paths.capath or ssl.create_default_context().cert_store_stats()["x509_ca"]:
        return
    try:
        import certifi
    except ImportError:
        return
    os.environ["SSL_CERT_FILE"] = certifi.where()


def self_check(cache):
    """--self-check: fetches every app of nbte.online and opens the files the program carries; no car, no page.
    The release build runs it, so a program that cannot show all the apps is not published. Returns the exit code."""
    for name in STATIC.values():
        if not os.path.isfile(os.path.join(WEB, name)):
            print("missing: web/" + name)
            return 1
    for which in nbt_foundry.KEYS:
        nbt_foundry.key(which)
    with tempfile.TemporaryDirectory() as folder:
        nbt_mytheme.save(theme_editor.starter_zip(), folder, {})       # an own theme needs no internet
    failed = []
    try:
        nbt_fetch.sync(cache, failed=failed)
        listed = nbt_fetch.index()
    except nbt_fetch.FetchError as e:
        print("not fetched: %s" % e)
        return 1
    state = State(cache, cache + "-no-own-themes")
    state.remote = True
    state.read_catalog()
    missing = [a["name"] for a in listed if a["name"] not in state.catalog]
    print("%d apps listed; failed: %s; missing: %s" % (len(state.catalog), failed or "none", missing or "none"))
    return 1 if failed or missing or not state.catalog else 0


def job_setup():
    """step 1: App Installer (Deck) + Internet app (NetLink) over SSH, each with backup and sha256 read-back"""
    missing = [a for a in BASE_APPS if a not in S.catalog]
    if missing and S.remote:                         # not downloaded yet (offline at start?): try once more now
        fetch_apps()
        missing = [a for a in BASE_APPS if a not in S.catalog]
    if missing:
        raise nbt_apps.AppError(T("немає в %s: %s (зібрати застосунки)") % (S.catalog_dir, ", ".join(missing)))
    s = nbt_apps.SshBootstrap(S.ssh["host"], S.ssh["user"], S.ssh["password"], int(S.ssh["port"]), log=S.say)
    s.connect()
    try:
        for a in BASE_APPS:
            S.say("-- %s" % a)
            s.install(a, S.catalog[a]["dir"], BACKUP_ROOT)
    finally:
        s.close()
    return done(T("Підготовку зроблено: %s встановлено через SSH.") % " + ".join(BASE_APPS), refresh=False)


def foundry_rows(listed, info, lang):
    """The «community» table: each app in the page's language, the version offered and the one on the car."""
    on_car = nbt_foundry.installed(info)
    rows = []
    for p in listed:
        offered = p.get("stable") or p["prerelease"]
        rows.append({"id": p["id"], "title": p.get("title") or p["id"], "author": p.get("author") or "",
                     "about": p.get("about" if lang == "en" else "about_" + lang) or p.get("about") or "",
                     "license": p.get("license") or "", "version": offered["version"],
                     "prerelease": offered is not p.get("stable"), "car": on_car.get(p["id"])})
    return rows


def read_foundry():
    """The NBTFoundry list from the site, once per run; without internet the table just stays empty."""
    if S.foundry or "can nbtf" not in S.info.splitlines():
        return
    try:
        listed = nbt_foundry.packages()
    except nbt_fetch.FetchError as e:
        S.say(T("(застосунки спільноти недоступні: %s)") % e)
        return
    with S.lock:
        S.foundry = listed


def job_foundry(pid):
    """One NBTFoundry app (NBT Manager before it when the car has none): the author's release through Deck."""
    pkg = next((p for p in S.foundry if p["id"] == pid), None)
    if not pkg:
        raise nbt_apps.AppError(T("%s немає в списку спільноти") % pid)
    job_refresh()
    try:
        for p in nbt_foundry.plan(pkg, S.foundry, S.info):
            S.say("-- %s: %s" % (p["title"], (p.get("stable") or p["prerelease"])["url"]))
            app, version, blob = nbt_foundry.build(p)
            with tempfile.TemporaryDirectory(prefix="nbtf-") as folder:
                a = S.deck_args(src=os.path.join(folder, app + ".ndk"), name=app, version=version)
                with open(a.src, "wb") as f:
                    f.write(blob)
                dc.cmd_install(a)
    except (nbt_foundry.FoundryError, OSError) as e:
        raise nbt_apps.AppError("%s: %s" % (pkg["title"], e)) from e
    return done(T("%s встановлено.") % pkg["title"])


def job_refresh():
    """Asks Deck for its version and installed apps and stores them in the state."""
    st, body = dc.session(S.deck_args()).call(dc.INFO)
    if st != dc.OK:
        raise dc.DeckError(dc.STATUS_NAMES.get(st, st))
    text = body.decode("ascii", "replace")
    deck, apps = nbt_apps.parse_info(text)
    with S.lock:
        S.deck_version, S.installed = deck, apps
        S.env = nbt_eco.env_from_info(nbt_apps.parse_features(text))
        S.info = text
    read_foundry()
    return T("App Installer %s на авто, застосунків: %d") % (deck, len(apps))


def done(text, refresh=True, restart=True):
    """Ends a job that changed the unit: shows the reboot banner (a theme's own package needs none), refreshes the list."""
    with S.lock:
        S.banner = {"kind": "ok", "text": text}
        if restart:
            S.banner = {"kind": "reboot", "text":
                        text + T(" Щоб зміни підхопились, перезапусти iDrive: утримуй ручку гучності ~30 с.")}
    if refresh:
        try:
            job_refresh()
        except (dc.DeckError, nbt_apps.AppError) as e:
            S.say(T("(не вдалося оновити список: %s)") % e)


def check_deps(action, name):
    """nbtapp.ini: refuse installing an app whose required apps are missing; warn before removing a dependency"""
    if S.installed is None:
        return
    if action == "install":
        p = nbt_eco.plan_install(name, S.catalog, S.installed, S.env)
        if not p["ok"]:
            need = "; ".join("%s (%s)" % (item, ", ".join(apps) or T("немає в каталозі")) for item, apps in p["apps"])
            raise nbt_apps.AppError(T("%s потребує: %s - спершу встанови це") % (name, need))
        for cap, state in p["env"]:
            if state is not True:
                S.say(T("Увага: %s працює лише коли є %s") % (name, T(nbt_eco.ENV.get(cap, cap))))
    elif action == "remove":
        deps = nbt_eco.dependents(name, S.catalog, S.installed)
        if deps:
            S.say(T("Увага: від %s залежать %s - вони перестануть працювати") % (name, ", ".join(deps)))


def job_app(action, name, via, themes=None):
    """Installs, removes or rolls back one app, over SSH or through Deck; backup and dependencies first. `themes`:
    the chosen themes of the Themes app, over SSH only (Deck installs a package whole)."""
    check_deps(action, name)
    if via == "ssh":
        # Browser shows nothing without its engine: both go in one press, and a failed download leaves the unit alone
        engine = nbt_engine.fetch(log=S.say, progress=dc.progress) if (action, name) == ("install", "Browser") else None
        s = nbt_apps.SshBootstrap(S.ssh["host"], S.ssh["user"], S.ssh["password"], int(S.ssh["port"]), log=S.say)
        s.connect()
        try:
            if action == "install":
                c = S.catalog.get(name) or {}
                if not c:
                    raise nbt_apps.AppError(T("%s немає в %s") % (name, S.catalog_dir))
                if nbt_apps.is_theme(name, c.get("meta")):
                    nbt_themes.require_app(s, [name], S.catalog, T)
                if engine:
                    nbt_engine.check_space(s)
                s.install(name, c["dir"], BACKUP_ROOT, themes)
                if engine:
                    nbt_engine.install(s, engine, BACKUP_ROOT, progress=dc.progress)
            elif action == "remove":
                s.remove(name, BACKUP_ROOT)
            else:
                raise nbt_apps.AppError(T("через SSH можна лише встановити або видалити (відкат = встановити папку з бекапу)"))
        finally:
            s.close()
        return done(T("%s: %s через SSH готово.") % (name, T(ACTION_UA[action])), refresh=False,
                    restart=not name.startswith("Theme_"))
    a = S.deck_args()
    if action == "install":
        c = S.catalog.get(name)
        if not c:
            raise dc.DeckError(T("%s немає в %s") % (name, S.catalog_dir))
        a.src, a.name, a.version = c["dir"], name, None
        dc.cmd_install(a)
    elif action in ("remove", "rollback"):
        a.app = name
        dc.cmd_remove_or_rollback(a, dc.REMOVE if action == "remove" else dc.ROLLBACK,
                                  T("Видалення") if action == "remove" else T("Відкат"))
    else:
        raise dc.DeckError(T("невідома дія %s") % action)
    return done(T("%s: %s готово.") % (name, T(ACTION_UA[action])), restart=not name.startswith("Theme_"))


def job_themes():
    """All our separate themes the unit lacks or has in an older version, over one SSH session (nbt_themes). The
    person's own ones are installed one by one, from their page."""
    ours = {name: entry for name, entry in S.catalog.items() if not entry.get("own")}
    session = nbt_apps.SshBootstrap(S.ssh["host"], S.ssh["user"], S.ssh["password"], int(S.ssh["port"]), log=S.say)
    session.connect()
    try:
        names = nbt_themes.install_missing(session, ours, BACKUP_ROOT, dc.progress, T)
    finally:
        session.close()
    with S.lock:
        for name in names if S.installed is not None else ():
            row = S.installed.setdefault(name, {"backups": 0})
            row.update(version=S.catalog[name]["version"], gone=False)
    if not names:
        return done(T("Усі теми вже на авто."), refresh=False, restart=False)
    return done(T("Теми встановлено: %d. Відкрий Themes на iDrive і вибери.") % len(names), refresh=False,
                restart=False)


def job_engine():
    """The engine of the Browser app: from its author's release here, then over SSH to the unit (nbt_engine)."""
    path = nbt_engine.fetch(log=S.say, progress=dc.progress)
    s = nbt_apps.SshBootstrap(S.ssh["host"], S.ssh["user"], S.ssh["password"], int(S.ssh["port"]), log=S.say)
    s.connect()
    try:
        nbt_engine.install(s, path, BACKUP_ROOT, progress=dc.progress)
    finally:
        s.close()
    return done(T("Рушій браузера %s встановлено.") % nbt_engine.ENGINE["file"], refresh=False)


# ---- the step-by-step flow (the page shows one step at a time) -------------------------------------------------------
# Each step: what the person does by hand, buttons (actions), and a check that says honestly whether the step worked.
# ok=True passed, ok=False not yet, ok=None not built yet (the step can be skipped, it is never shown as passed).
def _ssh(cmd, timeout=30):
    s = nbt_apps.SshBootstrap(S.ssh["host"], S.ssh["user"], S.ssh["password"], int(S.ssh["port"]), log=lambda _t: None)
    s.connect()
    try:
        return s.run(cmd.replace("{plugins}", s.plugins_dir), timeout=timeout)[1]
    finally:
        s.close()


def chk_enet():
    """Step check: is the head unit reachable over the ENET cable; remembers its address."""
    rep = nbt_netfind.find(ifaces=nbt_netfind.local_interfaces())
    with S.lock:
        S.adapter = nbt_netfind.adapter_iface(rep) if rep["status"] == "adapter-head" else None
    if rep["status"] == "ok":
        with S.lock:
            S.ssh["host"] = rep["host"]
        return True, T("блок знайдено: %s %s") % (rep["host"], rep["banner"])
    gw = ", ".join("%s %s" % (g["kind"], g["ip"]) for g in rep["gateways"])
    tcp = "; ".join("%s:%d %s" % (x["host"], x["port"], x["state"]) for x in rep.get("probes", []))
    for line in rep["advice"]:
        S.say("  " + line)
    head = {"ssh-closed": T("блок живий, але SSH закритий (порт 22 refused)"),
            "ssh-dropped": T("порт 22 приймає і одразу рве з'єднання (sshd не стартує)"),
            "gateway-only": T("шлюз авто є, блок не відповідає"),
            "adapter-head": T("шлюз за адаптером, потрібна друга адреса 169.254.10.10"),
            "not-found": T("авто не відповідає")}.get(rep["status"], rep["status"])
    return False, "%s%s [%s]" % (head, (T(" (шлюз: %s)") % gw) if gw else "", tcp)


def job_alias():
    """Gives the adapter's interface its second address (one administrator prompt of the OS)."""
    if not S.adapter:
        raise ValueError(T("адаптер не знайдено: спершу «Перевірити»"))
    if not nbt_netfind.add_alias(*S.adapter):
        raise ValueError(T("адресу не додано: система не дала прав адміністратора"))
    time.sleep(2)                            # the interface needs a moment before the search sees the new address


def job_unalias():
    """Takes the second address away again."""
    if not nbt_netfind.remove_alias():
        raise ValueError(T("адресу не прибрано: система не дала прав адміністратора"))


def windows_guide(address, mask):
    """The same by hand in the Windows adapter settings (the picture is web/adapter-windows.svg)."""
    return [
        T("Win+R → ncpa.cpl → Enter. Адаптер → правою кнопкою → «Властивості»."),
        T("«IP версії 4 (TCP/IPv4)» → «Властивості». Обери «Використовувати таку IP-адресу»."),
        T("Впиши адресу, яку комп'ютер уже має: %s, маска %s. Без цього зв'язок з адаптером зникне.") % (address, mask),
        T("«Додатково» → «IP-адреси» → «Додати»: %s, маска %s. Закрий усі вікна через OK.")
        % (nbt_netfind.ALIAS_IP, nbt_netfind.ALIAS_MASK),
        T("Після роботи: «Властивості» TCP/IPv4 → «Отримати IP-адресу автоматично»."),
    ]


def adapter_card():
    """The card under the cable step: the unit sits behind an adapter with a network of its own, so this computer
    needs a second address. Buttons that do it, the commands to do it by hand, the Windows dialogs. None: not needed."""
    pending = nbt_netfind.pending_alias()
    if pending:
        return {"title": T("Друга адреса %s додана на %s") % (nbt_netfind.ALIAS_IP, pending),
                "text": T("Коли закінчиш роботу з блоком, прибери її."), "button": ["unalias", T("Прибрати адресу")]}
    if not S.adapter:
        return None
    iface, address, prefix = S.adapter
    mask = str(ipaddress.ip_network("0.0.0.0/%d" % prefix).netmask)
    return {"title": T("Блок за адаптером (%s, %s)") % (iface, address),
            "text": T("Адаптер має власну мережу, а блок сидить на 169.254.199.x. Комп'ютеру потрібна друга адреса "
                      "%s: інсталер додасть її сам (система спитає пароль адміністратора) або введи команду.")
            % nbt_netfind.ALIAS_IP,
            "button": ["alias", T("Додати адресу")],
            "commands": nbt_netfind.manual_commands(iface, address, prefix),
            "guide": windows_guide(address, mask), "picture": "/adapter-windows.svg", "system": platform.system()}


def chk_ssh():
    return True, "%s: %s" % (S.ssh["host"], ssh_login(S.ssh["host"], int(S.ssh["port"])))


def chk_base():
    """Step check: are the base apps installed on the unit."""
    out = _ssh("ls {plugins}")
    have = [a for a in BASE_APPS if a in out.split()]
    miss = [a for a in BASE_APPS if a not in have]
    return (not miss), (T("на блоці є: %s") % ", ".join(have)) + (T("; немає: %s") % ", ".join(miss) if miss else "")


def chk_reboot():
    # deck-qnx starts only when the App Installer screen is opened once (My Vehicle -> App Installer); NetLink autostarts
    """Step check: after the reboot, do Deck and NetLink run on the unit."""
    out = _ssh("pidin -F '%N' 2>/dev/null | grep -c deck-qnx; pidin -F '%N' 2>/dev/null | grep -c netlink-qnx; "
               "cat /dev/shmem/netlink/screen.txt 2>/dev/null")   # QNX ksh has no head: trim here
    lines = out.strip().splitlines()
    num = lambda i: int(lines[i]) if len(lines) > i and lines[i].strip().isdigit() else 0   # noqa: E731
    deck, net = num(0), num(1)
    screen = " | ".join(l.strip() for l in lines[2:5] if l.strip())
    parts = [T("App Installer працює") if deck else
             T("App Installer не запущений: відкрий на iDrive My Vehicle → App Installer і перевір ще раз"),
             ("NetLink: " + screen) if net and screen else T("NetLink працює") if net else
             T("NetLink не запущений (iDrive перезапущено?)")]
    return bool(deck and net), "; ".join(parts)


def chk_laptop_wifi():
    """Step check: does the laptop reach the unit over the car Wi-Fi (SSH banner and Deck)."""
    b = nbt_netfind.ssh_banner(WIFI_HOST)
    try:
        deck = deck_probe(dc.Udp(WIFI_HOST, dc.PORT))
    except (dc.DeckError, OSError) as e:
        deck = None
        why = T("не відповідає") if isinstance(e, dc.DeckError) else str(e)
    if deck:
        with S.lock:
            S.target.update(mode="wifi", host=WIFI_HOST, port=dc.PORT)
        return True, T("App Installer на %s відповідає (%s); SSH по Wi-Fi: %s") % (WIFI_HOST, deck, T("є") if b else T("немає"))
    return False, T("App Installer на %s:%d %s; SSH по Wi-Fi: %s. Ноутбук у Wi-Fi авто?") % (
        WIFI_HOST, dc.PORT, why, T("є") if b else T("немає"))


def chk_pair():
    """Step check: is the laptop paired with Deck; refreshes the app list."""
    p = S.paired()
    if not p:
        return False, T("з %s:%s ще не сполучено") % (S.target["host"], S.target["port"])
    job_refresh()
    return True, T("сполучено як «%s»; App Installer %s, застосунків %d") % (p["name"], S.deck_version,
                                                                       len(S.installed or {}))


def chk_apps():
    """Step check: the app list from Deck, or why only SSH is left."""
    if not S.paired():
        return None, T("App Installer не сполучено — застосунки тільки через SSH")
    job_refresh()
    return True, T("App Installer %s, застосунків на блоці %d") % (S.deck_version, len(S.installed or {}))


STEPS = [
    {"id": "enet", "title": "Кабель до блоку", "check": chk_enet, "todo": [
        "Запалювання ввімкнене, двигун працює або на АКБ зарядний. ENET-кабель: OBD авто → ноутбук.",
        "Адаптер кабелю: «Використовувати DHCP» (адреса 169.254.x.x сама). Зачекай ~30 с.",
        "«Перевірити»: інсталер сам знайде блок на кабелі."]},
    {"id": "ssh", "title": "Вхід по SSH", "check": chk_ssh, "form": "ssh", "todo": [
        "SSH на блоці має бути відкритий (це робить власник авто, інсталер його не відкриває).",
        "Логін і пароль за замовчуванням уже вписані; якщо міняв — впиши свої.",
        "«Перевірити»: інсталер зайде на блок і прочитає версію QNX."]},
    {"id": "base", "title": "Встановити App Installer + NetLink", "check": chk_base,
     "actions": [["setup", "Встановити"]], "todo": [
        "Через SSH ставимо два застосунки: App Installer (далі ним ставимо решту без кабелю) і NetLink (інтернет, погода, назва й пароль Wi-Fi авто).",
        "Кожен файл: бекап старого → запис → перевірка sha256. Бекап у ~/nbt-backup/car-plugins."]},
    {"id": "reboot", "title": "Перезапуск iDrive", "check": chk_reboot, "todo": [
        "Утримуй ручку гучності ~30 с, поки екран не згасне і не завантажиться знову. Живлення не знімай.",
        "Коли з'явиться головне меню — відкрий My Vehicle → App Installer (так він запускається), потім «Перевірити».",
        "NetLink стартує сам; його екран: ConnectedDrive → NetLink. Кабель лишається."]},
    {"id": "laptop_wifi", "title": "Ноутбук → Wi-Fi авто", "check": chk_laptop_wifi, "todo": [
        "Назва і пароль Wi-Fi авто: на iDrive ConnectedDrive → NetLink, рядок «Car Wi-Fi».",
        "Підключи ноутбук до цього Wi-Fi. ENET-кабель можна лишити.",
        ("«Перевірити»: App Installer має відповісти на %s:%d.", WIFI_HOST, dc.PORT)]},
    {"id": "pair", "title": "Сполучити з App Installer", "check": chk_pair, "actions": [["pair", "Сполучити"]], "todo": [
        "На iDrive: ConnectedDrive → App Installer → Pair new device.",
        "Тут «Сполучити»: на сторінці і на екрані авто з'явиться 6 цифр. Однакові — Approve колесом.",
        "Після цього застосунки ставляться по Wi-Fi, кожна зміна з Approve на iDrive."]},
    {"id": "apps", "title": "Застосунки", "check": chk_apps, "form": "apps", "todo": [
        "Ставимо застосунки: через App Installer (по Wi-Fi, з Approve) або напряму по SSH (з бекапом).",
        "Після встановлення — перезапуск iDrive (ручка гучності ~30 с)."]},
]
STEP_BY_ID = {st["id"]: st for st in STEPS}

# The emulator has no radio and no cable: these steps cannot be done against it (id -> why).
NO_RADIO = ("в емуляторі немає Wi-Fi: App Installer відповідає на %s:%d (проброс портів)", EMULATOR_HOST, dc.PORT)
EMULATOR_UNAVAILABLE = {
    "enet": ("в емуляторі кабелю немає: SSH іде на %s:%d (проброс портів)", EMULATOR_HOST, EMULATOR_SSH_PORT),
    "laptop_wifi": NO_RADIO,
}
# Steps that work against the emulator, but are done differently there (id -> its instructions).
EMULATOR_TODO = {
    "reboot": [
        "Ручки гучності в емуляторі немає. Встановлене лежить у /var (RAM-диск) і живе до перезапуску емулятора.",
        "Щоб набір застосунків пережив перезапуск: вкладка «Інсталятор» → «Зберегти встановлений набір», потім tools/emu.py restart.",
        "На екрані емулятора відкрий My Vehicle → App Installer (так він запускається), потім «Перевірити»."],
    "pair": [
        "На екрані емулятора: ConnectedDrive → App Installer → Pair new device.",
        "Тут «Сполучити»: на сторінці і на екрані емулятора з'явиться 6 цифр. Однакові — Approve колесом.",
        ("Після цього застосунки ставляться через App Installer на %s:%d, кожна зміна з Approve.", EMULATOR_HOST, dc.PORT)],
}


def pair_name(b):
    return (str(b.get("name") or socket.gethostname().split(".")[0]) or "computer")[:24]


# the buttons of the steps (action -> fn(body)); a check follows every one
ACTIONS = {
    "setup": lambda _b: job_setup(),
    "alias": lambda _b: job_alias(),
    "unalias": lambda _b: job_unalias(),
    "pair": lambda b: dc.cmd_pair(S.deck_args(name=pair_name(b))),
}
BEFORE_STEP = []                             # fn(body) before every step action and check


def unavailable(step_id):
    """Why the step cannot be done against the current target (in the language of the page), or None."""
    why = EMULATOR_UNAVAILABLE.get(step_id) if S.emulator else None
    return worded(why) if why else None


def job_step(step_id, action, body):
    """Runs one action of one step, then its check, and stores the result for the page."""
    st = STEP_BY_ID[step_id]
    if unavailable(step_id):
        return T("%s: не працює в емуляторі — %s") % (T(st["title"]), unavailable(step_id))
    for fn in BEFORE_STEP:
        fn(body)
    if action in ACTIONS:
        ACTIONS[action](body)
    elif action not in (None, "check"):
        raise ValueError(T("дія %s") % action)
    try:
        ok, detail = st["check"]()
    except ERRORS as e:
        ok, detail = False, str(e)[:300]
    with S.lock:
        S.checks[step_id] = {"ok": ok, "detail": detail, "when": time.strftime("%H:%M:%S")}
    return "%s: %s — %s" % (T(st["title"]), {True: T("ГОТОВО"), False: T("ще ні"), None: T("не зроблено")}[ok], detail)


def steps_view():
    """The steps as the page shows them, translated, with the last check of each."""
    todo = EMULATOR_TODO if S.emulator else {}
    return [{"id": st["id"], "title": T(st["title"]), "todo": [worded(t) for t in todo.get(st["id"], st["todo"])],
             "actions": [[action, T(label)] for action, label in st.get("actions", [])], "form": st.get("form"), "optional": st.get("optional", False),
             "card": adapter_card() if st["id"] == "enet" and not S.emulator else None,
             "check": S.checks.get(st["id"]), "unavailable": unavailable(st["id"])}
            for st in STEPS]


# ---- HTTP ------------------------------------------------------------------------------------------------------------
class Handler(http.server.BaseHTTPRequestHandler):
    """HTTP side of the local web installer: static files, state snapshot and the job/setting routes."""
    token = None
    server_version = "nbt_web"

    def log_message(self, *_a):
        pass

    def _local(self):
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost")                 # DNS rebinding: refuse other host names

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _lang(self):
        """the page names its language with every request; the answer and the job it starts are worded in it"""
        lang = self.headers.get("X-Lang")
        if lang in LANGS:
            S.lang = lang

    def _authed(self):
        return self._local() and secrets.compare_digest(self.headers.get("X-Token", ""), self.token)

    def do_GET(self):
        """Static files and the state snapshot; only for requests from this machine."""
        self._lang()
        if not self._local():
            return self._send(403, {"error": T("заборонено")})
        path = self.path.split("?", 1)[0]
        if path in STATIC:
            f = os.path.join(WEB, STATIC[path])                    # an absolute path (the lab's page) wins
            try:
                with open(f, "rb") as fh:
                    return self._send(200, fh.read(), CTYPES.get(os.path.splitext(f)[1], "application/octet-stream"))
            except OSError:
                return self._send(404, {"error": "missing " + STATIC[path]})
        if path.startswith("/look/"):
            return self._send_look(path)
        if path == "/api/state":
            if not self._authed():
                return self._send(403, {"error": T("невірний ключ: відкрий адресу, яку надрукував nbt_web.py")})
            return self._send(200, S.snapshot(int(self._query().get("since", "-1") or -1)))
        if path in ("/api/theme-starter", "/api/my-theme"):
            return self._send_theme(path, self._query())
        return self._send(404, {"error": T("не знайдено")})

    def _query(self):
        """The values after "?" of the address."""
        return dict(pair.split("=", 1) for pair in self.path.partition("?")[2].split("&") if "=" in pair)

    def _send_theme(self, path, q):
        """What the theme page begins with: the starter theme in two colours, or the zip of an own theme."""
        if not self._authed():
            return self._send(403, {"error": T("невірний ключ: відкрий адресу, яку надрукував nbt_web.py")})
        if path == "/api/theme-starter":
            return self._send(200, theme_editor.parts(q.get("accent"), q.get("second")))
        try:
            return self._send(200, nbt_mytheme.source(q.get("app"), S.my_themes), "application/zip")
        except (OSError, ValueError):
            return self._send(404, {"error": T("не знайдено")})

    def _save_theme(self):
        """The zip of the theme page: checked, packed and put among the packages. Answers with the package name."""
        size = int(self.headers.get("Content-Length") or 0)
        if size > nbt_mytheme.ZIP_MAX:
            for _part in range(0, min(size, 64 << 20), 1 << 20):       # a browser reads the answer only after sending
                self.rfile.read(min(1 << 20, size - _part))
            return self._send(413, {"error": T("Тема завелика: %d МБ, а можна до %d МБ.") % (
                size >> 20, nbt_mytheme.ZIP_MAX >> 20)})
        data = self.rfile.read(size)
        try:
            return self._send(200, {"app": keep_theme(data)})
        except BusyError as error:
            return self._send(409, {"error": T("зайнято: %s") % error})
        except (nbt_apps.AppError, OSError) as error:
            return self._send(400, {"error": str(error)})

    def _send_look(self, path):
        """/look/<App>/<picture>: the preview of a theme in the catalog; no other file of a package is served."""
        name, _slash, picture = path[len("/look/"):].partition("/")
        folder = (S.catalog.get(name) or {}).get("dir")
        if folder and picture in [x["preview"] for x in nbt_eco.looks(folder)]:
            with open(os.path.join(folder, picture), "rb") as f:
                return self._send(200, f.read(), "image/png")
        return self._send(404, {"error": T("не знайдено")})

    def do_POST(self):
        """Settings and jobs; needs the key printed at start-up."""
        self._lang()
        if not self._authed():
            return self._send(403, {"error": T("невірний ключ: відкрий адресу, яку надрукував nbt_web.py")})
        if self.path == "/api/my-theme":
            return self._save_theme()
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n <= 65536 else {}
        except ValueError:
            return self._send(400, {"error": "bad json"})
        try:
            self._send(200, self.route(self.path, body) or {"ok": True})
        except BusyError as e:
            self._send(409, {"error": T("зайнято: %s") % e})
        except (KeyError, ValueError, TypeError) as e:
            self._send(400, {"error": T("невірний запит: %s") % e})

    def route(self, path, b):
        """Settings change state and answer at once; everything else starts a job (KeyError: unknown path)."""
        if path in SETTINGS:
            SETTINGS[path](b)
            return None
        return JOBS[path](b)


TARGET_MODES = ("wifi", "enet", "custom")


def set_target(b):
    """Where App Installer (Deck) is reached: car Wi-Fi, ENET or a custom address."""
    mode = b["mode"]
    if mode not in TARGET_MODES:
        raise ValueError(mode)
    host = {"wifi": WIFI_HOST, "enet": ENET_HOST}.get(mode) or str(b.get("host") or WIFI_HOST)
    with S.lock:
        S.target.update(mode=mode, host=host, port=int(b.get("port") or dc.PORT))
        S.installed = S.deck_version = None


def set_ssh(b):
    """SSH host, user, password and port for the steps that go over SSH."""
    with S.lock:
        for k in ("host", "user", "password"):
            if k in b:
                S.ssh[k] = str(b[k])
        if "port" in b:
            S.ssh["port"] = int(b["port"])


def clear_banner(_b):
    with S.lock:
        S.banner = None


def rescan_catalog(_b):
    with S.lock:
        S.read_catalog()


def not_busy():
    """Own themes stay as they are while a job runs: it may be sending one of them to the car."""
    if S.job:
        raise BusyError(S.job)


def keep_theme(data):
    """Saves the zip of the theme page as a package of this computer; returns its name."""
    not_busy()
    app = nbt_mytheme.save(data, S.my_themes, S.catalog, T)
    rescan_catalog(None)
    return app


def remove_my_theme(b):
    """Deletes an own theme from this computer, not from the car."""
    not_busy()
    nbt_mytheme.remove(b["name"], S.my_themes)
    rescan_catalog(None)


def start_step(b):
    """One step of the setup wizard: 'check' or one of its actions."""
    sid, action = b["id"], b.get("action") or "check"
    if sid not in STEP_BY_ID:
        raise ValueError(sid)
    return S.run("%s%s" % (T(STEP_BY_ID[sid]["title"]), "" if action == "check" else ": " + action),
                 lambda: job_step(sid, action, b))


def start_pair(b):
    """Pairs this computer with App Installer, then reads what is installed."""
    name = pair_name(b)
    return S.run(T("Сполучення з %s") % S.target["host"], lambda: (dc.cmd_pair(S.deck_args(name=name)),
                                                              job_refresh())[1])


def start_app(b):
    """Install, remove or roll back one app, over Deck or SSH."""
    action, name, via = b["action"], b["name"], b.get("via", "deck")
    if action not in ("install", "remove", "rollback") or via not in ("deck", "ssh") \
            or not nbt_apps.NAME_RE.match(name):
        raise ValueError("action/name/via")
    themes = b.get("themes") if via == "ssh" else None
    if themes is not None and not (isinstance(themes, list) and all(isinstance(x, str) for x in themes)):
        raise ValueError("themes")
    return S.run("%s %s (%s)" % (T(ACTION_UA[action]).capitalize(), name, via),
                 lambda: job_app(action, name, via, themes))


SETTINGS = {"/api/target": set_target, "/api/ssh": set_ssh, "/api/clear": clear_banner, "/api/rescan": rescan_catalog,
            "/api/my-theme/remove": remove_my_theme}

JOBS = {
    "/api/fetch": lambda _b: S.run(T("Застосунки з %s") % nbt_fetch.CLOUD, fetch_apps),
    "/api/step": start_step,
    "/api/setup": lambda _b: S.run(T("Підготовка: %s через SSH на %s") % (" + ".join(BASE_APPS), S.ssh["host"]),
                                   job_setup),
    "/api/refresh": lambda _b: S.run(T("Читаю встановлені застосунки (%s)") % S.target["host"], job_refresh),
    "/api/pair": start_pair,
    "/api/unpair": lambda _b: S.run(T("Забути %s") % S.target["host"], lambda: dc.cmd_unpair(S.deck_args())),
    "/api/app": start_app,
    "/api/foundry": lambda b: S.run(T("Застосунок спільноти %s") % b["id"], lambda: job_foundry(b["id"])),
    "/api/engine": lambda _b: S.run(T("Рушій браузера через SSH на %s") % S.ssh["host"], job_engine),
    "/api/themes": lambda _b: S.run(T("Усі теми через SSH на %s") % S.ssh["host"], job_themes),
    "/api/ssh/test": lambda _b: S.run(T("SSH-вхід %s") % S.ssh["host"],
                                      lambda: ssh_login(S.ssh["host"], int(S.ssh["port"]))),
}

def install_hooks(state):
    """Points the Deck client, eco and flasher logs and progress at the web state."""
    dc.say = state.say
    nbt_eco.tr = T

    def progress(d, t):
        with state.lock:
            state.progress = [d, t]
    dc.progress = progress

    def show_code(code):
        with state.lock:
            state.code = code
        state.say(T("Код сполучення %s: тисни Approve на iDrive, тільки якщо там той самий код") % code)
    dc.show_code = show_code


def aim_at_emulator(state):
    """SSH and Deck go to the host forwards of the running emulator instead of a car."""
    state.emulator = True
    state.ssh.update(host=EMULATOR_HOST, port=EMULATOR_SSH_PORT)
    state.target.update(mode="custom", host=EMULATOR_HOST, port=dc.PORT)


def main(argv=None):
    global S
    for st in (sys.stdout, sys.stderr):              # a Windows console without UTF-8 must not stop the program
        try:
            st.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--catalog", help="folder with app folders (default: packages next to the program / repo, "
                                      "else our apps downloaded from nbte.online into ~/nbt-backup/packages)")
    ap.add_argument("--emulator", action="store_true", help="aim at the running emulator instead of a car")
    ap.add_argument("--self-check", action="store_true",
                    help="download the apps from nbte.online, check that all of them are listed, and exit")
    ap.add_argument("--deck-config", help="paired head units file (default ~/.config/nbtdeck/devices.json)")
    ap.add_argument("--my-themes", default=nbt_mytheme.FOLDER,
                    help="folder of the themes built on the page (default ~/nbt-backup/my-themes)")
    a = ap.parse_args(argv)
    use_bundled_certificates()
    if a.self_check:
        return self_check(a.catalog or nbt_fetch.CACHE)
    if a.deck_config:
        dc.CONFIG = a.deck_config
    catalog = a.catalog or nbt_apps.find_catalog(HERE)
    S = State(catalog or nbt_fetch.CACHE, a.my_themes)
    S.remote = not catalog                           # no packages here: our apps come from nbte.online
    S.read_catalog()
    if a.emulator:
        aim_at_emulator(S)
    install_hooks(S)
    Handler.token = secrets.token_urlsafe(18)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = "http://127.0.0.1:%d/#%s" % (a.port, Handler.token)
    print(T("NBT App Installer (web): %s\n(не закривай це вікно; Ctrl+C зупиняє)") % url, flush=True)
    if S.remote:
        S.run(T("Застосунки з %s") % nbt_fetch.CLOUD, fetch_apps)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
