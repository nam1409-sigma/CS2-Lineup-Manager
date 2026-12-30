# CS2 Lineup Manager

A lightweight, offline-first desktop application for **Counter-Strike 2** players to manually create, organize, browse, and share custom grenade lineups with step-by-step screenshots and interactive radar map pins.

Built with **Python**, **PySide6**, and **PyInstaller**, with no background GSI service or external servers required.

## Features

- **Offline-First Lineup Management:** Create, edit, filter, and search lineups by map, side (`T` / `CT`), utility (`smoke`, `flash`, `molotov`, `he`), or keyword.
- **Multi-Image Step-by-Step Viewer:** Attach multiple images per lineup (for example, *Stand Position*, *Aim Point*, or *Bounce / Pop*), including file picking and `Ctrl+V` clipboard pasting, with backward compatibility for legacy single-image JSON records.
- **Interactive Radar Map Picker & Pin View:** Click on radar maps (`assets/*.webp`) when creating/editing a lineup to set normalized pin coordinates (`0.0–1.0`), and browse/select lineups directly from pins on the radar.
- **Colored Utility Markers:** Distinct colored circle markers per utility type for quick readability on dark radar views.
- **Community Sharing (`.zip` Bundles):** Export one or multiple lineups—along with metadata, attached images, and `map_pin` coordinates—into a portable `.zip` archive, and import shared bundles without overwriting existing records.
- **Portable Data Layout:** User data is stored in `data/` outside the executable so lineups and images persist across rebuilds and copies.

## Project Structure

```text
CS2 lineup/
├── main.py              # Application entry point
├── config.py            # Path resolution (dev vs. frozen) and constants
├── requirements.txt     # Python dependencies
├── assets/              # Radar map images (*.webp) and optional icon.ico
├── storage/             # Lineup persistence and .zip export/import logic
├── ui/                  # Main window, lineup editor, and radar map widgets
└── data/                # User lineups and images (kept beside the .exe)
```

## Quick Start (Development)

```powershell
git clone https://github.com/nam1409-sigma/CS2-Lineup-Manager.git
cd CS2-Lineup-Manager
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

## Building a Portable Executable

Keep `data/` outside the executable when distributing or updating builds.

### Directory build (`--onedir`, recommended)

```powershell
python -m PyInstaller --clean --noconfirm --onedir --windowed --name "CS2LineupManager" --icon "assets\icon.ico" --add-data "assets;assets" --collect-all PySide6 main.py
```

### Single-file build (`--onefile`)

```powershell
python -m PyInstaller --clean --noconfirm --onefile --windowed --name "CS2LineupManager" --icon "assets\icon.ico" --add-data "assets;assets" --collect-all PySide6 main.py
```

After building:

1. Copy `dist\CS2LineupManager\` (or `dist\CS2LineupManager.exe`) to your target folder.
2. Place the `data/` folder right next to the executable (or let the app initialize a fresh `data/` directory on first launch).
3. Avoid placing the portable build inside UAC-protected paths like `C:\Program Files\`.

## Sharing Lineups with Friends

- **Export:** Select a lineup (or batch of lineups) and export to a `.zip` file containing `manifest.json`, metadata, `map_pin` coordinates, and referenced images.
- **Import:** Use **Import** and select a `.zip` bundle; conflicting IDs/filenames are safely renamed so existing lineups are preserved.

## Credits & Acknowledgements

- **Radar Maps & Callouts:** Map radar images in `assets/` are based on the CS2 callout maps shared in [this r/GlobalOffensive post](https://www.reddit.com/r/GlobalOffensive/comments/15rox1n/cs2_callouts_for_every_defuse_map_in_the_game/) (created by **leftOver** / **u/leftover_high**). All rights to the original map artwork and game assets belong to Valve and the respective creator.
