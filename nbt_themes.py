"""All our separate themes in one go over SSH: the Theme_* packages that the unit lacks or has in an older version.

    session = nbt_apps.SshBootstrap(host, user, password); session.connect()
    names = nbt_themes.install_missing(session, catalog, backup_root, progress=lambda done, total: None)

Versions are read from the unit itself, so it works before the computer is paired with App Installer. Every package
goes through SshBootstrap.install (backup, write, sha256 read-back). A run that breaks off is simply started again:
version.txt is the last file of a package, so a half-written theme still counts as missing.
"""
import os

import nbt_apps
import nbt_eco
import nbt_engine

SPARE_BYTES = 8 << 20                                       # kept free on the partition for the unit's own data


def installed_version(session, app):
    """The version of a plugin folder on the unit, None when the folder has no version.txt."""
    path = "%s/%s/version.txt" % (session.plugins_dir, app)
    return session.read(path).decode("utf-8", "replace").strip() if session.exists(path) else None


def package_bytes(folder):
    """Size of the files of one package folder on this computer."""
    paths = (os.path.join(folder, name) for name in os.listdir(folder))
    return sum(os.path.getsize(path) for path in paths if os.path.isfile(path))


def missing(session, catalog):
    """Names of the theme packages of the catalog that the unit does not have in this version or a newer one."""
    names = sorted(name for name, entry in catalog.items() if nbt_apps.is_theme(name, entry.get("meta")))
    return [name for name in names
            if not nbt_eco.version_ok(installed_version(session, name), catalog[name]["version"])]


def require_app(session, names, catalog, tr=str):
    """AppError when the Themes app on the unit is absent or too old for these theme packages."""
    version = installed_version(session, "Themes")
    on_unit = {} if version is None else {"Themes": {"version": version, "backups": 0}}
    if not all(nbt_eco.plan_install(name, catalog, on_unit, None)["ok"] for name in names):
        raise nbt_apps.AppError(tr("Спершу встанови або онови застосунок Themes: ці теми працюють у ньому"))


def install_missing(session, catalog, backup_root, progress=None, tr=str):
    """Installs what missing() lists and returns those names. Nothing is written when the Themes app on the unit is
    absent or too old for them, or when the partition has no room for all of them."""
    names = missing(session, catalog)
    if not names:
        return names
    require_app(session, names, catalog, tr)
    need = sum(package_bytes(catalog[name]["dir"]) for name in names) + SPARE_BYTES
    free = nbt_engine.free_bytes(session, session.plugins_dir)
    if free < need:
        raise nbt_apps.AppError(tr("Мало місця на блоці: треба %d МБ, вільно %d МБ") % (need >> 20, free >> 20))
    for index, name in enumerate(names):
        if progress:
            progress(index, len(names))
        session.install(name, catalog[name]["dir"], backup_root)
    if progress:
        progress(len(names), len(names))
    return names
