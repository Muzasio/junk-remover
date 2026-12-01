"""Turn picked items into fixed, validated commands; preview them; run them; keep a history.

Security:
- every name is checked with a strict pattern; nothing the user types becomes a command
- root only through `pkexec <system program>` (password asked by the system), never a
  root helper script in this (user-owned) folder
- folders are emptied only if they are in the fixed allowlist (core/paths.py)
- protected packages are refused again here, even if the UI let one through
"""
import datetime
import os
import re
from dataclasses import dataclass, field

from . import paths
from .run import run, stream, which
from .text import clean

PKG_RE = re.compile(r"^[a-z0-9@_+][a-z0-9@._+-]{0,127}$")
FLAT_RE = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+){2,}(//[A-Za-z0-9._-]+)?$")
REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
CACHE_IDS = ("pkgcache", "aur-paru", "aur-yay", "thumbnails", "journal", "coredumps", "trash", "flatpak-unused")


@dataclass
class Command:
    label: str
    argv: list
    root: bool = False          # runs through pkexec
    reinstall: str = ""         # how to undo, for the history
    expect: tuple = ()          # pacman step: sorted names you confirmed; checked again right before it runs


@dataclass
class Plan:
    commands: list = field(default_factory=list)
    problems: list = field(default_factory=list)   # shown to the user, block nothing else
    pacman_preview: list = field(default_factory=list)   # (name, size) pacman will remove
    pacman_bytes: int = 0

    @property
    def password_prompts(self):
        return sum(1 for c in self.commands if c.root)


def pacman_busy():
    return os.path.exists("/var/lib/pacman/db.lck")


def pacman_preview(names):
    """What `pacman -Rns` would remove (-n only skips .pacsave files, same package list): [(name, bytes)], or (None, error text)."""
    r = run(["pacman", "-Rs", "-p", "--print-format", "%n %s", "--", *names], timeout=60)
    if not r.ok:
        msg = (r.out + r.err).strip().splitlines()
        return None, clean(" / ".join(m for m in msg if "breaks dependency" in m or "error" in m)[:600]
                           or " / ".join(msg[:3]), 600)
    out = []
    for line in r.out.splitlines():
        n, _, s = line.partition(" ")
        if PKG_RE.match(n):
            out.append((n, int(s) if s.isdigit() else -1))
    return out, ""


def _root(prog, *args):
    """pkexec argv with the program's absolute system path (what polkit shows and checks), or None."""
    exe = which(prog)      # checked: root-owned file in a system folder
    return ["pkexec", os.path.realpath(exe), *args] if exe else None


def _root_cmd(label, prog, *args):
    argv = _root(prog, *args)
    return [Command(label, argv, True)] if argv else []


def _cache_command(cid):
    from ..scanners.caches import JOURNAL_KEEP, KEEP_VERSIONS
    if cid == "pkgcache":
        return (_root_cmd("Clean old package files", "paccache", f"-qrk{KEEP_VERSIONS}")
                + _root_cmd("Clean files of removed packages", "paccache", "-qruk0"))
    if cid in ("aur-paru", "aur-yay", "thumbnails"):
        d = paths.user_dirs()[cid]
        if not paths.is_plain_dir(d):
            return []
        return [Command(f"Empty {d}", ["find", d, "-xdev", "-mindepth", "1", "-delete"])]
    if cid == "journal":
        return _root_cmd(f"Remove logs older than {JOURNAL_KEEP}", "journalctl", "-q", f"--vacuum-time={JOURNAL_KEEP}")
    if cid == "coredumps":
        return _root_cmd("Remove crash dumps", "find", paths.COREDUMP_DIR, "-xdev", "-mindepth", "1", "-delete")
    if cid == "trash":
        if which("ktrash6"):
            return [Command("Empty the Trash", ["ktrash6", "--empty"])]
        if which("gio"):
            return [Command("Empty the Trash", ["gio", "trash", "--empty"])]
        return []
    if cid == "flatpak-unused":
        return [Command("Remove unused Flatpak runtimes (user)", ["flatpak", "uninstall", "--user", "--unused", "-y",
                                                                  "--noninteractive"]),
                Command("Remove unused Flatpak runtimes (system)", ["flatpak", "uninstall", "--system", "--unused",
                                                                    "-y", "--noninteractive"])]
    return []


def flatpak_undo(scope, app_id, origin):
    """Reinstall command; origin is untrusted text from flatpak, so only a plain remote name is used."""
    remote = origin if REMOTE_RE.match(origin or "") else "flathub"
    return f"flatpak install --{scope} {remote} {app_id}"


def pacman_undo(pkgs, aur):
    repo = [p for p in pkgs if p not in aur]
    parts = []
    if repo:
        parts.append("sudo pacman -S --needed " + " ".join(repo))
    if aur:
        parts.append("paru -S " + " ".join(aur) + " (AUR)")
    return " ; ".join(parts)


def build_plan(items, kb):
    plan = Plan()
    pkgs, aur, flats = [], [], {"system": {}, "user": {}}    # flats: scope -> {ref: origin}
    for it in items:
        a = it.action
        if a is None or not it.removable:
            plan.problems.append(f"{it.name}: can't be removed ({it.verdict.label}).")
            continue
        if a.kind == "pacman":
            if not PKG_RE.match(a.target) or kb.is_protected(a.target):
                plan.problems.append(f"{a.target}: refused (protected or bad name).")
                continue
            if a.target not in pkgs:
                pkgs.append(a.target)
                if it.source == "AUR":
                    aur.append(a.target)
        elif a.kind == "flatpak":
            if not FLAT_RE.match(a.target) or a.scope not in flats:
                plan.problems.append(f"{a.target}: refused (bad Flatpak id).")
                continue
            flats[a.scope].setdefault(a.target, a.origin)
        elif a.kind == "cache" and a.target in CACHE_IDS:
            cmds = _cache_command(a.target)
            if not cmds:
                plan.problems.append(f"{it.name}: folder missing or not safe, or no tool to clean it.")
            plan.commands.extend(cmds)
        else:
            plan.problems.append(f"{it.name}: unknown action.")

    if pkgs and not kb.protected_loaded:
        plan.problems.append("Packages skipped: the protected list (lists/protected.list) could not be read.")
    elif pkgs:
        argv = _root("pacman", "-Rns", "--noconfirm", "--", *pkgs)
        if argv is None:
            plan.problems.append("Packages skipped: pacman or pkexec not found.")
        elif pacman_busy():
            plan.problems.append("pacman is busy (an update is running). Packages skipped; try again later.")
        else:
            prev, err = pacman_preview(pkgs)
            prot = [n for n, _ in prev or () if kb.is_protected(n)]
            if prev is None:
                plan.problems.append("pacman refuses: " + err)
            elif prot:   # -s also removes dependencies: never let it take a protected one
                plan.problems.append("Packages skipped: pacman would also remove protected system package(s): "
                                     + ", ".join(prot))
            else:
                plan.pacman_preview = prev
                plan.pacman_bytes = sum(s for _, s in prev if s > 0)
                plan.commands.insert(0, Command(
                    f"Remove {len(prev)} package(s) with pacman", argv, True,
                    reinstall=pacman_undo(pkgs, aur), expect=tuple(sorted(n for n, _ in prev))))
    for scope, ids in flats.items():
        if ids:
            plan.commands.append(Command(
                f"Remove {len(ids)} Flatpak app(s) ({scope})",
                ["flatpak", "uninstall", f"--{scope}", "-y", "--noninteractive", "--", *ids],
                reinstall=" ; ".join(flatpak_undo(scope, i.split("//")[0], o) for i, o in ids.items())))
    return plan


def history_file():
    """Path of the history log (not created here)."""
    base = os.environ.get("XDG_STATE_HOME", "")
    if not base.startswith("/"):
        base = os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "junk-remover", "history.log")


def _history_dir():
    """Create the history folder (700) and refuse a symlink or a folder owned by someone else."""
    d = os.path.dirname(history_file())
    os.makedirs(d, mode=0o700, exist_ok=True)
    st = os.lstat(d)
    if os.path.islink(d) or st.st_uid != os.getuid():
        raise OSError(f"unsafe history folder: {d}")
    if st.st_mode & 0o077:
        os.chmod(d, 0o700)
    return d


def write_history(lines):
    _history_dir()
    path = history_file()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")


def _history(on_line, line):
    try:
        write_history([line])
    except OSError as e:          # e.g. disk full: removal goes on, the user is told
        on_line(f"   (history not saved: {e})")


def _pacman_changed(c):
    """Ask pacman again right before removing: same package list as you confirmed? Returns an error text or ""."""
    names = c.argv[c.argv.index("--") + 1:]
    prev, err = pacman_preview(names)
    if prev is None:
        return "pacman refuses now: " + err
    now = tuple(sorted(n for n, _ in prev))
    if now != c.expect:
        diff = sorted(set(now) ^ set(c.expect))
        return "what pacman would remove changed since you confirmed (" + ", ".join(diff[:10]) + "). Scan again."
    return ""


def execute(plan, on_line):
    """Run the plan in order. Returns [(Command, exit code)]. Writes the history.
    A START line is written before each step, so a crash or kill mid-step still leaves a record."""
    results = []
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for c in plan.commands:
        on_line(f"▶ {c.label}" + ("  (the system asks for your password)" if c.root else ""))
        why_not = _pacman_changed(c) if c.expect else ""
        if why_not:
            code = 1
            on_line("   skipped: " + clean(why_not, 600))
        else:
            _history(on_line, f"{stamp}  START  {c.label}  |  {' '.join(c.argv)}")
            try:
                code = stream(c.argv, lambda line: on_line("   " + clean(line, 1000)))
            except (FileNotFoundError, ValueError, OSError) as e:
                code = 127
                on_line(f"   error: {e}")
            if c.root and code in (126, 127):
                on_line("   cancelled or not allowed (password dialog closed?)")
        on_line(f"   {'✓ ok' if code == 0 else f'✗ failed (exit {code})'}")
        results.append((c, code))
        _history(on_line, f"{stamp}  {'OK  ' if code == 0 else 'FAIL'}  {c.label}  |  {' '.join(c.argv)}"
                 + (f"  |  undo: {c.reinstall}" if c.reinstall and code == 0 else ""))
    return results
