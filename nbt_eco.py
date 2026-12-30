"""nbt_eco.py - the app ecosystem: what each of our apps gives and needs (nbtapp.ini, docs/online-install.md part 2).

  nbtapp.ini (key=value, in the app folder, travels inside the package):
      title=Weather
      provides=weather
      requires=internet            capabilities, comma separated; "app:NetLink>=1.1" pins an app (and a version)
      optional=gps                 nice to have: only a hint
      before_remove=themes-qnx restore   a program of the app and one word, run before the app is removed: it takes back
                                   what the app changed outside its own folder; the app stays when it fails

  Capabilities come from apps (provides=) or from the environment (ENV: internet, car-wifi, esp32, gps). Environment
  capabilities cannot be installed, only present on the spot; the installer shows them as "needed on the spot".
  An app may also provide an environment capability: it is the broker that gives other apps access to it (NetLink
  provides=internet: it finds the stack that reaches the internet and publishes it). Then requires=internet means
  both "install the broker" and "needed on the spot", and removing the broker warns its dependents.

  At runtime a capability name is also its nbus address: the provider publishes /dev/shmem/nbte/<cap> and consumers
  read it with nbte.bus.use(cap) / nbus_use() (apps/sdk/nbte_bus.hpp), degrading when it is absent or stale.

  load(app_dir)                     -> meta dict or None (apps without nbtapp.ini: third-party, no checks)
  plan_install(name, cat, installed, env) -> what is missing for installing name
  themes(app_dir)                   -> the same themes as things to choose at an install over SSH: id, title, size
  looks(app_dir)                    -> the themes an app folder carries (Themes): title, sentence, preview picture
  dependents(name, cat, installed)  -> installed apps that need something only name provides
  describe(...)                     -> short Ukrainian text lines for the UI

Stdlib only; used by nbt_apps.merge (local web installer) and cloud/nbt_cloud.py (website).
"""
import os
import re

INI = "nbtapp.ini"
ENV = {"internet": "інтернет у блоці", "car-wifi": "Wi-Fi авто", "esp32": "ESP32", "gps": "позиція GPS"}
ENV_SOURCES = {"internet": "Deck/NetLink бачать інтернет"}          # how the env capability is detected (for hints)


def tr(text):
    """The wording hook: texts for people pass through it. The web installer puts its translator here (Ukrainian
    is the source language); on its own this module shows the source."""
    return text
_REQ_APP = re.compile(r"^app:([A-Za-z0-9][A-Za-z0-9_.-]{0,30})(?:>=([0-9][0-9A-Za-z.\-]*))?$")
_CAP = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def _list(v):
    return [x.strip() for x in (v or "").split(",") if x.strip()]


_MEDIA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,60}\.(png|jpg|jpeg|webp)$", re.I)
_THEME = re.compile(r"^[a-z0-9][a-z0-9-]{0,18}$")
_HOOK = re.compile(r"^[A-Za-z0-9_-]{1,32}( [a-z0-9-]{1,31})?$")
_PAGE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,57}\.html$")
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
FEATURES_MAX, FEATURE_LENGTH = 8, 240      # what fits the app's page on the site


def _site_texts(kv):
    """What the site shows about an app: features=One | Two (English), features_uk, features_ru, each falling back to
    the English list, and color=#RRGGBB,#RRGGBB (the two gradient stops of its icon and banner)."""
    def lines(key):
        return [x.strip()[:FEATURE_LENGTH] for x in kv.get(key, "").split("|") if x.strip()][:FEATURES_MAX]

    colors = _list(kv.get("color"))
    english = lines("features")
    return {"features": english, "features_uk": lines("features_uk") or english,
            "features_ru": lines("features_ru") or english,
            "color": colors if len(colors) == 2 and all(_COLOR.match(c) for c in colors) else []}


def parse(text):
    """nbtapp.ini text -> {"title", "summary", "summary_uk", "summary_ru" (site texts), "provides", "requires", "optional"};
    unknown keys ignored"""
    kv = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        kv[k.strip()] = v.strip()
    meta = {"title": kv.get("title", ""), "summary": kv.get("summary", ""), "summary_uk": kv.get("summary_uk", ""),
            "summary_ru": kv.get("summary_ru", ""),
            "development": kv.get("development", "").strip().lower() in ("1", "yes", "true", "on"),
            # headless=yes: no HMI plug-in (.manifest / binary), only files Deck or other apps use (Diag)
            "headless": kv.get("headless", "").strip().lower() in ("1", "yes", "true", "on"),
            # web=index.html: pages the Browser app shows, no HMI plug-in either (sdk/docs/web-apps.md)
            "web": kv.get("web", "") if _PAGE.match(kv.get("web", "")) else "",
            # theme=<id>: a package with one theme for the Themes app, made by `nbte theme pack`; no program in it
            "theme": kv.get("theme", "") if _THEME.match(kv.get("theme", "")) else "",
            "before_remove": kv.get("before_remove", "").split() if _HOOK.match(kv.get("before_remove", "")) else [],
            # audience=admin: offered only to site admins (Diag); everyone still sees it if it is on their car
            "admin_only": kv.get("audience", "").strip().lower() == "admin",
            # pictures for the site's app page, files in the package folder: icon=icon.png, screens=a.png,b.png
            "icon": kv.get("icon", "") if _MEDIA.match(kv.get("icon", "")) else "",
            "screens": [x for x in _list(kv.get("screens")) if _MEDIA.match(x)][:8], **_site_texts(kv)}
    for k in ("provides", "requires", "optional"):
        items = _list(kv.get(k))
        bad = [i for i in items if not (_CAP.match(i) or (k != "provides" and _REQ_APP.match(i)))]
        if bad:
            raise ValueError("nbtapp.ini %s: bad item(s) %s" % (k, ", ".join(bad)))
        meta[k] = items
    return meta


def _look(path):
    """title, about and preview of one flat theme file (python3 -m nbte.theme flat), or None when it has no title or
    names a preview that is not a plain picture name."""
    found = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                key, _tab, value = line.rstrip("\n").partition("\t")
                if key in ("title", "about", "preview"):
                    found.setdefault(key, value.strip())
    except (OSError, UnicodeDecodeError):
        return None
    if not found.get("title") or not _MEDIA.match(found.get("preview", "")):
        return None
    return {"title": found["title"], "about": found.get("about", ""), "preview": found["preview"]}


def looks(app_dir):
    """The themes in an app folder that have a picture to show, by file name. The list is read from the package itself,
    so the site and the installer always show what an install really brings."""
    try:
        names = sorted(n for n in os.listdir(app_dir) if n.endswith(".theme"))
    except OSError:
        return []
    found = [_look(os.path.join(app_dir, n)) for n in names]
    return [x for x in found if x and os.path.isfile(os.path.join(app_dir, x["preview"]))]


def themes(app_dir):
    """The themes of an app folder an install can leave out: id, title, about, preview and size of each. The files of a
    theme all begin with its id and two dashes; its variants belong to it. The words are those of the base, or of the
    first variant when the app ships only some of them (Themes: Contour ice)."""
    found = {}
    try:
        names = sorted(n for n in os.listdir(app_dir) if "--" in n)
    except OSError:
        return []
    for name in names:
        theme_id, _dashes, rest = name.partition("--")
        row = found.setdefault(theme_id, {"id": theme_id, "title": "", "about": "", "preview": "", "bytes": 0})
        row["bytes"] += os.path.getsize(os.path.join(app_dir, name))
        if rest == "base.theme" or (rest.endswith(".theme") and not row["title"]):
            row.update(_look(os.path.join(app_dir, name)) or {})
    return [row for row in found.values() if row["title"]]


def shipped_with(pack_dir, app_dir):
    """True when an app folder has every look of a theme package: nobody needs the package besides."""
    try:
        looks_of = [{n for n in os.listdir(d) if n.endswith(".theme")} for d in (pack_dir, app_dir)]
    except OSError:
        return False
    return bool(looks_of[0]) and looks_of[0] <= looks_of[1]


def theme_of(name):
    """The id of the theme a package file belongs to, "" for a file of the app itself."""
    return name.partition("--")[0] if "--" in name else ""


def load(app_dir):
    """Parsed nbtapp.ini of the app folder, or None when it has none."""
    p = os.path.join(app_dir, INI)
    try:
        with open(p, encoding="utf-8") as f:
            return parse(f.read())
    except FileNotFoundError:
        return None


def _vkey(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"[.\-]", v or "0")]


# SemVer 2.0 (https://semver.org): MAJOR.MINOR.PATCH[-pre.release][+build]. Our packages must use it (nbt_release.py
# checks); other people's version strings (e.g. '2026-11-25 d930e2e+ c') are compared as "equal or not".
SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
                       r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
                       r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")


def semver(v):
    """'1.4.0-beta.1' -> (1, 4, 0, ('beta', 1)); None when v is not SemVer. Build metadata (+...) is ignored."""
    m = SEMVER_RE.match((v or "").strip())
    if not m:
        return None
    pre = tuple(int(x) if x.isdigit() else x for x in m.group(4).split(".")) if m.group(4) else ()
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), pre


def is_prerelease(v):
    p = semver(v)
    return bool(p and p[3])


def vcmp(a, b):
    """-1 / 0 / 1 for two SemVer strings (a release is above its pre-releases: 1.4.0-beta.1 < 1.4.0);
    None when either is not SemVer, except that equal strings are always 0"""
    if (a or "").strip() == (b or "").strip():
        return 0
    pa, pb = semver(a), semver(b)
    if pa is None or pb is None:
        return None
    if pa[:3] != pb[:3]:
        return -1 if pa[:3] < pb[:3] else 1
    if pa[3] == pb[3]:                                   # differ only in +build metadata
        return 0
    if not pa[3] or not pb[3]:                           # exactly one has a pre-release part
        return 1 if not pa[3] else -1
    for x, y in zip(pa[3], pb[3]):                        # numeric < alphanumeric, numbers by value, text by ASCII
        if x == y:
            continue
        if isinstance(x, int) != isinstance(y, int):
            return -1 if isinstance(x, int) else 1
        return -1 if x < y else 1
    return (len(pa[3]) > len(pb[3])) - (len(pa[3]) < len(pb[3]))


def version_ok(have, need):
    """True when version `have` satisfies the minimum `need` (empty need: anything does)."""
    if not need:
        return True
    if not have:
        return False
    c = vcmp(have, need)
    if c is not None:
        return c >= 0
    try:
        return _vkey(have) >= _vkey(need)
    except TypeError:                                    # "1.a" vs "1.2": compare as text
        return have >= need


def providers(cap, cat):
    """catalog apps that provide cap -> sorted names"""
    return sorted(n for n, c in cat.items() if c.get("meta") and cap in c["meta"]["provides"])


def _installed_provides(cap, cat, installed, skip=None):
    for n, i in (installed or {}).items():
        if n == skip or i.get("gone"):
            continue
        m = (cat.get(n) or {}).get("meta")
        if m and cap in m["provides"]:
            return True
    return False


def _have_cap(cap, cat, installed, env, skip=None):
    if cap in ENV:
        return env.get(cap)                              # True / False / None (unknown)
    return _installed_provides(cap, cat, installed, skip)


def _broker_missing(cap, cat, installed, skip=None):
    """environment capability with a broker app in the catalog, but none of them installed -> those brokers"""
    brokers = providers(cap, cat) if cap in ENV else []
    return brokers if brokers and not _installed_provides(cap, cat, installed, skip) else []


def _need(item, cat, installed, env, skip=None):
    """-> (kind, detail, satisfied) for one requires/optional item"""
    m = _REQ_APP.match(item)
    if m:
        app, ver = m.group(1), m.group(2)
        i = (installed or {}).get(app)
        ok = bool(i and not i.get("gone") and app != skip and version_ok(i.get("version"), ver))
        return "app", (app, ver), ok
    if item in ENV:
        return "env", item, _have_cap(item, cat, installed, env, skip)
    return "cap", item, bool(_have_cap(item, cat, installed, env, skip))


def plan_install(name, cat, installed, env=None):
    """what installing `name` still needs:
    {"apps": [(capability_or_app, [apps that give it])],  -> install those first
     "env": [(capability, state)],                          -> needed on the spot (state True/False/None)
     "optional": [(item, [apps])],                          -> hint only
     "ok": bool}                                            -> nothing app-wise is missing"""
    env = env or {}
    meta = (cat.get(name) or {}).get("meta")
    out = {"apps": [], "env": [], "optional": [], "ok": True}
    if not meta:
        return out
    for item in meta["requires"]:
        kind, detail, sat = _need(item, cat, installed, env)
        if kind == "env":
            brokers = _broker_missing(item, cat, installed)
            if brokers:
                out["apps"].append((item, brokers))
            out["env"].append((detail, sat))
        elif not sat:
            out["apps"].append((item, [detail[0]] if kind == "app" else providers(detail, cat)))
    for item in meta["optional"]:
        kind, detail, sat = _need(item, cat, installed, env)
        if not sat and kind != "env":
            out["optional"].append((item, [detail[0]] if kind == "app" else providers(detail, cat)))
        elif kind == "env" and (_broker_missing(item, cat, installed) or not sat):
            out["optional"].append((item, _broker_missing(item, cat, installed)))
    out["ok"] = not out["apps"]
    return out


def dependents(name, cat, installed):
    """installed apps whose requires= would break if name is removed"""
    out = []
    for n, i in (installed or {}).items():
        if n == name or i.get("gone"):
            continue
        m = (cat.get(n) or {}).get("meta")
        if not m:
            continue
        for item in m["requires"]:
            kind, detail, sat_now = _need(item, cat, installed, {})
            if kind == "env":
                if providers(item, cat) and not _broker_missing(item, cat, installed) \
                        and _broker_missing(item, cat, installed, skip=name):
                    out.append(n)
                    break
                continue
            _, _, sat_after = _need(item, cat, installed, {}, skip=name)
            if sat_now and not sat_after:
                out.append(n)
                break
    return sorted(out)


def _label(item):
    m = _REQ_APP.match(item)
    if m:
        return m.group(1) + (" ≥ " + m.group(2) if m.group(2) else "")
    return tr(ENV.get(item, item))


def describe(name, cat, installed, env=None):
    """short lines for the apps table"""
    p = plan_install(name, cat, installed, env)
    lines = []
    for item, apps in p["apps"]:
        lines.append(tr("потрібно: %s%s") % (_label(item), tr(" (встановити %s)") % ", ".join(apps) if apps else ""))
    for cap, state in p["env"]:
        lines.append(tr("потрібно на місці: %s%s") % (_label(cap), {True: " ✓", False: tr(" — зараз немає"), None: ""}[state]))
    for item, apps in p["optional"]:
        lines.append(tr("краще з: %s%s") % (_label(item), " (%s)" % ", ".join(apps) if apps else ""))
    deps = dependents(name, cat, installed)
    if deps:
        lines.append(tr("від нього залежать: ") + ", ".join(deps))
    return lines


def env_from_info(features):
    """INFO 'feature X' lines (Deck >= 1.2.0) -> env dict; unknown capabilities stay None"""
    return {cap: (True if cap in features else None) for cap in ENV}
