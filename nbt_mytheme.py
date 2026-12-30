"""The themes a person makes on the page "Build your theme": checked, packed and kept on this computer, no internet.

    app = nbt_mytheme.save(zip_bytes, folder, catalog)     the zip of the page -> Theme_<name>, ready to install
    nbt_mytheme.catalog(folder)                            the same entries as nbt_apps.catalog, with "own": True
    nbt_mytheme.source(app, folder)                        the zip again, to go on with the theme
    nbt_mytheme.remove(app, folder)

Every theme is a package folder, the same as those of nbte.online, and beside it the zip the page made. The rules a
theme has to keep are those of the SDK (nbte.theme_editor), which checks the themes uploaded to nbte.online too.
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import nbt_apps  # noqa: E402
import nbt_eco  # noqa: E402
from nbte import theme_editor, theme_package, theme_share  # noqa: E402

FOLDER = os.path.join(os.path.expanduser("~"), "nbt-backup", "my-themes")
ZIP_MAX = 8 << 20                                           # as on nbte.online: what is made here can go there


def catalog(folder):
    """{package name: entry} of the person's own themes."""
    found = {name: entry for name, entry in nbt_apps.catalog(folder).items() if nbt_apps.is_theme(name, entry["meta"])}
    for entry in found.values():
        entry["own"] = True
    return found


def listing(own):
    """What the page shows about each of them; "changed" makes the browser load a new preview."""
    rows = []
    for name, entry in sorted(own.items()):
        looks = nbt_eco.looks(entry["dir"])
        rows.append({"name": name, "title": entry["title"], "version": entry["version"],
                     "preview": looks[0]["preview"] if looks else "", "changed": int(os.stat(entry["dir"]).st_mtime)})
    return rows


def _refuse_ours(package, theme_catalog):
    """The head unit knows a theme by its id: one of ours with the same id would hide the person's theme."""
    theme_id, app = theme_package.slug(package["name"]), theme_share.pack_name(package)
    for name, entry in theme_catalog.items():
        if entry.get("own") or not (name == "Themes" or nbt_apps.is_theme(name, entry.get("meta"))):
            continue
        if name == app or theme_id in [look["id"] for look in nbt_eco.themes(entry["dir"])]:
            return True
    return False


def _check_name(name, tr):
    """Refuses a name that gives no usable file name on the head unit."""
    problem = theme_editor.name_problem(name)
    if problem == "letters":
        raise nbt_apps.AppError(tr("У назві теми потрібна хоч одна латинська чи українська літера або цифра."))
    if problem == "long":
        raise nbt_apps.AppError(tr("Назва теми задовга: до %d знаків латиницею (ж, х, ц, ч, ш - це два знаки, "
                                   "щ - чотири).") % theme_editor.NAME_MAX)


def save(data, folder, theme_catalog, tr=str):
    """Checks the zip and puts its package into FOLDER, over an older one of the same name. Returns the package name;
    AppError says what is wrong, and then nothing in FOLDER has changed."""
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".new.", dir=folder) as work:
        unpacked, packed = os.path.join(work, "theme"), os.path.join(work, "package")
        os.mkdir(unpacked)
        os.mkdir(packed)
        try:
            package, root = theme_editor.checked(data, unpacked, lambda name: _check_name(name, tr))
            files = theme_share.pack_files(package, root)
        except ValueError as error:                                         # ThemeError is one too
            raise nbt_apps.AppError(tr("Тема не пройшла перевірку: %s") % str(error)[:600]) from error
        if _refuse_ours(package, theme_catalog):
            raise nbt_apps.AppError(tr("Тема з назвою «%s» вже є серед наших. Назви свою інакше.") % package["name"])
        for name, content in files.items():
            with open(os.path.join(packed, name), "wb") as handle:
                handle.write(content)
        kept = os.path.join(work, "source.zip")
        with open(kept, "wb") as handle:
            handle.write(data)
        app = theme_share.pack_name(package)
        target = os.path.join(folder, app)
        if os.path.isdir(target):
            os.rename(target, os.path.join(work, "before"))
        os.rename(packed, target)
        os.replace(kept, target + ".zip")
    return app


def _path(app, folder):
    """The folder of an own theme; ValueError for any other name."""
    if app not in catalog(folder):
        raise ValueError(app)
    return os.path.join(folder, app)


def source(app, folder):
    """The zip an own theme was made from."""
    with open(_path(app, folder) + ".zip", "rb") as handle:
        return handle.read()


def remove(app, folder):
    """Deletes an own theme from this computer; the car keeps what is installed."""
    path = _path(app, folder)
    shutil.rmtree(path)
    if os.path.exists(path + ".zip"):
        os.unlink(path + ".zip")
