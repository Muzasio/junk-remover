"""Caches and leftovers: package cache, AUR builds, thumbnails, logs, crash dumps, Trash, unused Flatpak runtimes."""
import re

from ..core import paths
from ..core.model import Action, Item, Verdict
from ..core.run import run, which
from ..core.text import human, parse_size

TITLE = "Caches and leftovers"
KEEP_VERSIONS = 2
JOURNAL_KEEP_DAYS = 14
JOURNAL_KEEP = f"{JOURNAL_KEEP_DAYS}days"      # journalctl --vacuum-time value


def _cache(cid, name, size, summary, details, verdict, why):
    it = Item(key=f"cache:{cid}", name=name, app_id=cid, source="Cache", kind="Cache", size=size,
              summary=summary, details=details, action=Action("cache", cid))
    it.add(verdict, why, "caches")
    return it


def _paccache_bytes():
    total, lines = 0, []
    for args in (f"-dk{KEEP_VERSIONS}", "-duk0"):
        r = run(["paccache", args], timeout=120)
        if not r.ok:
            lines.append("could not check: " + (r.err.strip().splitlines() or ["paccache failed"])[-1][:200])
            continue
        last = (r.out.strip().splitlines() or [""])[-1]
        m = re.search(r"saved: ([0-9.]+ ?[KMGT]?i?B)", last)
        b = parse_size(m.group(1)) if m else 0
        total += max(b, 0)
        lines.append(last.strip("=> ").strip() or "nothing to remove")
    return total, lines


def _unused_runtimes(si):
    """Base runtimes (Platform/Sdk) that no installed app uses. Flatpak decides the final list itself."""
    used = set()
    for f in si.flats:
        if f.runtime:
            rid, _, rest = f.runtime.partition("/")
            used.add((rid, rest.split("/")[-1]))
    unused = []
    for ref, inst, size in si.runtimes:
        parts = ref.split("/")
        if len(parts) != 3:
            continue
        rid, _, branch = parts
        if rid.endswith((".Platform", ".Sdk")) and (rid, branch) not in used and \
                (rid.replace(".Sdk", ".Platform"), branch) not in used:
            unused.append((ref, inst, size))
    return unused


def scan(si, kb):
    items = []
    if si.has_pacman and which("paccache"):
        b, lines = _paccache_bytes()
        all_b = paths.dir_bytes(paths.PKG_CACHE)
        items.append(_cache("pkgcache", "Pacman package cache", b,
            f"Old downloaded package files (keeps the last {KEEP_VERSIONS} versions)",
            {"Folder": paths.PKG_CACHE, "Whole folder": human(all_b),
             "Can free": None, f"Old versions (keep {KEEP_VERSIONS})": lines[0],
             "Removed packages": lines[1],
             "Why it exists": "pacman keeps every package it downloads, so you can go back to an old version.",
             "What is kept": f"The newest {KEEP_VERSIONS} versions of every installed package."},
            Verdict.JUNK if b > 0 else Verdict.REVIEW,
            "Old package files: safe, you keep the newest versions for rollback."))
    for cid, label in (("aur-paru", "paru build cache"), ("aur-yay", "yay build cache")):
        d = paths.user_dirs()[cid]
        if paths.is_plain_dir(d):
            items.append(_cache(cid, label.capitalize(), paths.dir_bytes(d), "Leftover AUR source and build files",
                {"Folder": d, "Size": None, "Why it exists": "AUR helpers keep sources to rebuild faster.",
                 "After removing": "The next AUR update downloads the source again."},
                Verdict.JUNK, "Leftover AUR build files; rebuilt on the next update."))
    d = paths.user_dirs()["thumbnails"]
    if paths.is_plain_dir(d):
        items.append(_cache("thumbnails", "Image thumbnails", paths.dir_bytes(d), "Small preview pictures of your files",
            {"Folder": d, "Size": None, "After removing": "Previews are made again when you open a folder."},
            Verdict.JUNK, "Preview pictures; made again when needed."))
    if which("journalctl"):
        r = run(["journalctl", "--disk-usage"], timeout=30)
        m = re.search(r"take up ([0-9.]+ ?[KMGT]?i?B?)", r.out)
        all_b = parse_size(m.group(1)) if m else -1
        old_b = paths.old_journal_bytes(JOURNAL_KEEP_DAYS)      # size = what removing frees, not all logs
        items.append(_cache("journal", "System logs (journal)", old_b,
            f"Logs older than {JOURNAL_KEEP_DAYS} days are removed",
            {"Folder": paths.JOURNAL_DIR, "Can free (about)": None, "All logs": human(all_b),
             "Why it exists": "Logs help find the cause of crashes and errors.",
             "What is kept": f"The last {JOURNAL_KEEP_DAYS} days of logs."},
            Verdict.REVIEW, f"Logs help find errors. Size shown is what removing logs older than "
                            f"{JOURNAL_KEEP_DAYS} days frees."))
    if paths.is_plain_dir(paths.COREDUMP_DIR):
        items.append(_cache("coredumps", "Crash dumps", paths.dir_bytes(paths.COREDUMP_DIR),
            "Memory dumps saved when a program crashed",
            {"Folder": paths.COREDUMP_DIR, "Size": None,
             "Why it exists": "Developers use them to debug crashes. Most people never open them."},
            Verdict.JUNK, "Old crash dumps; only useful for debugging."))
    trash = f"{paths.data_dir()}/Trash"
    if paths.is_plain_dir(trash):
        items.append(_cache("trash", "Trash", paths.dir_bytes(trash), "Files you deleted to the Trash",
            {"Folder": trash, "Size": None, "Warning": "Emptying the Trash deletes the files for good. No undo."},
            Verdict.REVIEW, "Your deleted files. Check them first: no undo."))
    if si.has_flatpak:
        un = _unused_runtimes(si)
        size = sum(s for _, _, s in un if s > 0)
        items.append(_cache("flatpak-unused", "Unused Flatpak runtimes", size,
            "Shared libraries no Flatpak app uses any more",
            {"Runtimes installed": str(len(si.runtimes)),
             "Unused base runtimes": "\n".join(f"{r} ({i}, {human(s)})" for r, i, s in un) or "None found",
             "Note": "Flatpak finds the exact list itself (also unused extensions) when you remove.",
             "Command": "flatpak uninstall --unused"},
            Verdict.JUNK if un else Verdict.REVIEW,
            f"{len(un)} runtime(s) left over from removed or updated apps." if un else
            "No unused base runtimes found; Flatpak may still find small extensions."))
    return items
