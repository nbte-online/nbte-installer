# nbte-installer

App Installer for BMW NBT Evo (ID5/ID6): a local web page that takes you from the ENET cable to installed apps.

Українською: [README.uk.md](README.uk.md)

## Status (2026-12-20)

- Emulator: a full run on a clean head-unit image (SSH, backup, install, pairing, install / remove / rollback
  through App Installer with sha256 read-back).
- Not yet on the car: installing over the car's own Wi-Fi (the laptop in the car Wi-Fi).

## Download

| System | File |
|---|---|
| Windows | [nbte-installer-windows.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-windows.zip) |
| macOS, Apple silicon | [nbte-installer-macos-arm64.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-macos-arm64.zip) |
| macOS, Intel | [nbte-installer-macos-x64.zip](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-macos-x64.zip) |
| Linux x64 | [nbte-installer-linux-x64.tar.gz](https://github.com/nbte-online/nbte-installer/releases/latest/download/nbte-installer-linux-x64.tar.gz) |

Unpack and run `nbte-installer`; it opens the page in the browser. Keep its window open while you work.
macOS: the file is not signed, so the first time right-click it -> Open. Checksums: `SHA256SUMS.txt` in the release.

## Run from source

```sh
python3 -m pip install -r requirements.txt     # paramiko, certifi
python3 nbt_web.py                             # opens http://127.0.0.1:8790 in the browser
```

The installer downloads the apps from nbte.online into `~/nbt-backup/packages` and checks the sha256 of every file.
It shows every app the site lists, also one that is newer than the installer. The list is read at the start;
**Update the list from nbte.online** on the Apps page reads it again. An app that fails to download is named in the log
and the others still come.
A `packages/` folder next to `nbt_web.py` or `--catalog DIR` takes priority.

## The steps on the page

1. **Cable to the unit**: ignition on, ENET cable from the OBD port to the laptop, DHCP on the adapter.
   Behind an adapter with a network of its own (modBM WIFI ENET and similar) the page shows a card: one button adds the
   second address 169.254.10.10 and takes it away again, or copy the macOS / Windows command, or follow the Windows steps.
2. **SSH login**: SSH must already be open on the unit (that is the owner's job, see below).
3. **Install App Installer + NetLink** over SSH.
4. **Restart iDrive**: hold the volume knob ~30 s.
5. **Laptop on the car Wi-Fi**: its name and password are on iDrive, ConnectedDrive → NetLink.
6. **Pair with App Installer**: the same 6 digits on the page and on the car screen, Approve with the controller.
7. **Apps**: install, update, remove and roll back, over Wi-Fi (every change waits for Approve) or over SSH.
   The Browser row also has **SSH: browser engine**: it downloads the engine from its author's release and installs it.
   Before Themes is installed over SSH the page asks which themes to put on the unit; the rest take no space there.
   **SSH: install all themes** in the "More themes" row adds every separate theme the unit does not have yet.
   Below is **Community apps (NBTFoundry)**: apps by other people, not tested by us, downloaded from their release
   (needs App Installer 1.4.0 or newer; NBT Manager goes on first).

**Build your own theme** (the last entry of the menu, `nbt_mytheme.py`): two colours are enough for a whole theme,
pictures are optional and cut to size by the program. The page shows a preview, keeps your themes on this computer,
installs one over SSH or through App Installer, or saves it as a file for nbte.online. The unit needs Themes 0.3.4 or newer.

Every write over SSH: backup of the old file (`~/nbt-backup`) → write → sha256 read-back → rename.

Part of [nbte.online](https://nbte.online). Opening SSH on the unit is the owner's job: nothing here bypasses BMW
signatures or makes or patches FSC codes. Test without a car: [nbte-emulator](https://github.com/nbte-online/nbte-emulator).

## Licence

PolyForm Noncommercial 1.0.0 (see LICENSE.md): free for personal, hobby, research and other noncommercial use.
Commercial use needs a separate licence: dev@nbte.online.

## Contact

Questions, ideas, bug reports: info@nbte.online. Install the apps on your car: [nbte.online](https://nbte.online).
