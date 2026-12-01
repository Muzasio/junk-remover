# junk-remover

**See every app and junk file on your Arch Linux PC, why it is there, and safely remove what you pick.**

![Status](https://img.shields.io/badge/status-working-brightgreen)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Platform](https://img.shields.io/badge/platform-Arch%20Linux-1793d1)
![PySide6](https://img.shields.io/badge/GUI-PySide6-41cd52)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)

![junk-remover window](docs/images/screenshot.png)

## What is junk-remover?

Over time, Linux fills up with old package files, build caches, logs, crash dumps, apps installed twice, and apps you forgot about.
junk-remover finds them, explains why each one is there and how much space it uses, and removes only what you pick.

| Part | What it is |
|---|---|
| `junk-remover-gui` | Desktop app: lists every installed app (pacman, AUR, Flatpak) and cache, gives each a verdict with the reason, and removes what you tick |
| `junk-remover` | Command line: cleans caches, orphan packages and a list of packages you don't want; dry run by default |

| Verdict | Meaning |
|---|---|
| Junk | Nothing needs it (orphans, old caches) |
| Installed twice | Same app from pacman and Flatpak |
| Same job | Several apps doing one job (browsers, players, ...) |
| Big | Over 1 GB |
| Keep / Protected | Needed by other packages or by the system; can't be ticked |

## Features

- **Reason for every item**: size, install date, what needs it, what it needs.
- **Removal preview**: shows everything pacman would remove along with it, before you confirm.
- **Protected system packages**: core packages, and apps that would pull them out, are never removed.
- **Undo history**: every removal is logged with the command to reinstall it.
- **Dry run by default**: the command line changes nothing until you add `--apply`.
- **Least privilege**: runs as your user; only the exact system commands ask for your password (`pkexec` / `sudo`).
- **Safe file handling**: cleans only a fixed list of cache folders, never follows symlinks.

## How it works

```mermaid
flowchart LR
    A[Scan apps and caches] --> B[Verdict + reason]
    B --> C[You tick items]
    C --> D[Preview + confirm]
    D --> E[Remove]
    E --> F[History + rescan]
```

## Quick start

**Requirements:** Arch Linux or an Arch-based distro (e.g. CachyOS), Bash 5, Python 3.11+.

```bash
sudo pacman -S --needed pacman-contrib pyside6 polkit
git clone https://github.com/Muzasio/junk-remover.git
cd junk-remover
```

Run the app:

```bash
./junk-remover-gui
```

Or the command line:

```bash
./junk-remover            # dry run: see what can be cleaned
./junk-remover --apply    # clean
```

**Remove:**

```bash
rm -rf ~/.local/state/junk-remover   # removal history
rm -r junk-remover                   # the program folder
```

## Usage

| Command | What it does |
|---|---|
| `./junk-remover --list` | show all cleaning targets |
| `./junk-remover --only pkgcache,aur` | check only these targets |
| `./junk-remover --apply --skip trash` | clean everything except Trash |
| `./junk-remover --apply --keep 1` | keep 1 version of each package in the cache |

Packages you never want can go in `lists/arch-remove.list`, one per line.

## Settings

| Setting | Where | Default |
|---|---|---|
| Size that counts as Big | `junkgui/data/knowledge.toml` → `big_bytes` | 1 GB |
| Your own notes / packages to keep | `junkgui/data/knowledge.toml` | empty |
| Packages never removed | `lists/protected.list` | system core |
| Package versions kept in cache | `--keep` | 2 |
| Journal age kept | `--journal` | 2 weeks |

## Known limits

- Arch-based distros only.
- No "last used" date: most Linux disks don't record it.
- "Same job" groups only know the apps listed in `knowledge.toml`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `paccache missing` | `sudo pacman -S pacman-contrib` |
| `No module named 'PySide6'` | `sudo pacman -S pyside6` |
| "pacman is busy" | wait for the running update to end |
| "breaks dependency" | another package needs it; remove both or keep both |

## Status

- **Tested:** CachyOS (KDE Plasma, Wayland): full scan, removal with password prompt, command-line dry run.
- **Not tested yet:** other Arch-based distros.

## License

GPL-3.0. See [LICENSE](LICENSE).
