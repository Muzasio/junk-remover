# junk-remover

**See every app and junk file on your Linux PC, why it is there, and remove what you pick: safely.**

## What is junk-remover?

Linux slowly fills up with old package files, build caches, logs, crash dumps and Trash.
junk-remover finds them, shows how much space they use, and cleans them only when you say so.
It can also remove a list of default packages you never use (for a fresh install).

It comes in two parts:

| Part | What it is |
|---|---|
| `junk-remover-gui` | Window app. Lists every installed app (pacman, AUR, Flatpak) and cache, gives each one a verdict and the reason, and removes what you tick |
| `junk-remover` | Bash command line. Cleans caches, orphans and a package list; dry run by default |

### GUI verdicts

| Verdict | Meaning |
|---|---|
| Junk | Safe to remove: nothing needs it (orphans, old caches) |
| Installed twice | Same app from pacman and Flatpak, or Flatpak for system and user |
| Same job | Several apps that do one job (browsers, terminals, players...) |
| Big | Over 1 GB; remove if you don't use it |
| Your choice | Nothing wrong; remove only if unused |
| Keep | Other packages need it (can't be ticked) |
| Protected | System core (can't be ticked) |

| Target | What it cleans | Needs sudo |
|---|---|---|
| `pkgcache` | pacman cache: keeps 2 versions per package, drops removed packages | yes |
| `orphans` | packages nothing needs any more (asks first) | yes |
| `removelist` | packages from `lists/arch-remove.list` (asks first) | yes |
| `aur` | paru / yay build cache | no |
| `journal` | systemd journal older than 2 weeks | yes |
| `coredumps` | crash dumps | yes |
| `thumbnails` | image thumbnail cache | no |
| `trash` | desktop Trash (asks first) | no |
| `flatpak` | unused Flatpak runtimes | no |

## Features

- **Full picture**: every app you installed, AUR builds, Flatpaks (system and user), leftover helpers and caches.
- **Reason for every item**: description, size, install date, what needs it, what it needs, menu entries, commands.
- **Removal preview**: shows every package pacman would also remove, and its size, before you confirm.
- **Easy remove**: tick items (or "Pick suggested junk"), check the list, confirm, type your password once per step.
- **Undo history**: every removal is saved in `~/.local/state/junk-remover/history.log` with the reinstall command.
- **Modular**: one file per scanner (`junkgui/scanners/`) and per rule (`junkgui/rules/`); app groups and your own notes in `junkgui/data/knowledge.toml`.
- **No root helper**: system steps run as `pkexec <system program>` with fixed arguments; every name is checked again before running.
- **Dry run by default**: shows sizes and changes nothing until you add `--apply`.
- **Fixed folder allowlist**: it can only empty the folders listed in the code; never a path you type.
- **Symlink safe**: never follows links, stays on one filesystem.
- **Least privilege**: runs as your user; `sudo` only for the exact system commands.
- **Package list with checks**: name validation, protected core packages, and "needed by" check.
- **Fast and light**: plain Bash + coreutils + pacman tools; a full dry run takes under a second.
- **Ready for more distros**: each distro is one file in `distros/`.

## How it works

```mermaid
flowchart LR
    G[junk-remover-gui] --> S[Scanners<br/>pacman, Flatpak, caches]
    S --> R[Rules<br/>leftovers, twice, same job, big, notes]
    R --> T[Table + reasons]
    T --> P[Ticked items]
    P --> V[Preview + confirm]
    V --> X[pkexec / flatpak / find]
    X --> H[History + rescan]
```

```mermaid
flowchart LR
    A[junk-remover] --> B{Safety checks}
    B --> C[Detect distro]
    C --> D[distros/arch.sh]
    D --> E[Measure each target]
    E --> F{--apply?}
    F -- no --> G[Show sizes]
    F -- yes --> H[Ask when needed]
    H --> I[Clean]
```

## Quick start

**Requirements:** Arch Linux or CachyOS, Bash 5, `pacman-contrib` (for `paccache`).
For the GUI also: Python 3.11+, PySide6, polkit (`pkexec`).

```bash
sudo pacman -S --needed pacman-contrib pyside6 polkit
git clone <repo-url> junk-remover
cd junk-remover
```

GUI:

```bash
./junk-remover-gui
```

Command line:

```bash
./junk-remover            # dry run: see what can be cleaned
./junk-remover --apply    # clean
```

Optional: start it with a double-click (app menu and Desktop icon).

```bash
for f in ~/.local/share/applications/junk-remover.desktop "$(xdg-user-dir DESKTOP)/junk-remover.desktop"; do
cat > "$f" <<EOT
[Desktop Entry]
Type=Application
Name=Junk Remover
Comment=See installed apps and junk, why they are there, and remove what you pick
Exec="$PWD/junk-remover-gui"
Path=$PWD
Icon=$PWD/junkgui/data/junk-remover.svg
Terminal=false
Categories=System;
StartupWMClass=junk-remover
EOT
chmod 700 "$f"
done
```

On KDE, the first double-click on the Desktop icon may ask to trust it: pick **Continue** (or right-click → Properties → Permissions → "Is executable").

Optional: run it from anywhere.

```bash
mkdir -p ~/.local/bin
ln -s "$PWD/junk-remover" ~/.local/bin/junk-remover
```

**Remove:** delete the link, the menu entry, the history and the folder.

```bash
rm -f ~/.local/bin/junk-remover ~/.local/share/applications/junk-remover.desktop "$(xdg-user-dir DESKTOP)/junk-remover.desktop"
rm -rf ~/.local/state/junk-remover
rm -r junk-remover
```

## Usage

```bash
./junk-remover --list                       # show targets
./junk-remover --only pkgcache,aur          # only these
./junk-remover --apply --skip trash         # clean all but Trash
./junk-remover --apply --keep 1 --journal 7days
```

## Package removal list

Edit `lists/arch-remove.list`. One package per line, reason after `#`:

```
gpsd        # GPS daemon, not needed on a desktop PC
```

If another package needs a listed package, it is kept and the tool tells you which one.
Add that package to the list too to remove both.

## Settings

GUI: edit `junkgui/data/knowledge.toml` (File → Edit knowledge file). It is read on every scan.

| Section | Meaning |
|---|---|
| `[settings] big_bytes` | size that counts as Big (default 1 GB) |
| `[group.<id>]` | apps that do the same job, and how many is normal |
| `[same_app]` | Flatpak id = pacman names of the same program |
| `[note."name"]` | your own verdict (`junk`, `review`, `big`, `keep`) and reason for one app; `keep` blocks removal |
| `[protected]` | your extra packages that can never be ticked (`*` matches any text) |
| `lists/protected.list` | system packages never removed, by the GUI and the command line; also blocks removing an app that would take one of them with it |

Command line:

| Option | Default | Meaning |
|---|---|---|
| `-a`, `--apply` | off | really clean |
| `-y`, `--yes` | off | answer yes to all questions |
| `-o`, `--only` | all | comma list of targets |
| `-s`, `--skip` | none | comma list of targets to skip |
| `-k`, `--keep` | 2 | package versions kept in pacman cache (0-9) |
| `-j`, `--journal` | 2weeks | journal age kept (`7days`, `1month`, ...) |
| `--no-color` | off | plain output (also `NO_COLOR=1`) |

## Known limits

- Only Arch-based distros for now.
- No "last used" date: most Linux disks are mounted `noatime`, so the system does not record it.
- The "Same job" groups only know the apps listed in `knowledge.toml`.
- Flatpak picks the exact unused runtimes itself when cleaning; the GUI size is an estimate.
- A symlinked `$HOME` is refused on purpose.
- Command line: size of journal and Flatpak cleanup is not counted in the total. The GUI journal size is an estimate (logs older than 14 days).
- `pacman -Qdtq` does not catch orphans that depend on each other in a loop.

## Troubleshooting

| Problem | Fix |
|---|---|
| `paccache missing` | `sudo pacman -S pacman-contrib` |
| `pacman is running (db.lck exists)` | wait for the update to end; if none runs, remove `/var/lib/pacman/db.lck` |
| `another junk-remover is running` | wait for the other run to end |
| `no terminal to ask; skipped` | run it in a terminal, or add `--yes` |
| `kept X: needed by Y` | add `Y` to the list too, or leave `X` |
| GUI: `No module named 'PySide6'` | `sudo pacman -S pyside6` |
| GUI: "cancelled or not allowed" | the password window was closed; try again |
| GUI: "pacman says no: breaks dependency" | another package needs it; remove that one too, or keep both |
| GUI: "pacman is busy" | wait for the running update to end |
| GUI: "Knowledge file" warning | a typo in `knowledge.toml`; the message names the line; the last good settings are used |
| Double-click does nothing | run `./junk-remover-gui` in a terminal to see the error |

## Status

- **Tested:** CachyOS (KDE Plasma, Wayland): dry run on the real system; `--apply` for user targets
  and all safety checks in a sandbox HOME.
- **Tested (GUI):** full scan on the real system (read-only), removal preview, cache removal in a sandbox HOME,
  20 unit tests (parsers, rules, refused bad names, broken settings file, symlinked history folder),
  remove → rescan flow and close-while-scanning in an offscreen window, launcher started from another folder.
- **Not tested yet:** `--apply` for system targets on a fresh install; GUI package removal with pkexec; other Arch-based distros.

## License

MIT
