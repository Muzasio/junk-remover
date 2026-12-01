"""The only folders the GUI may empty, and their sizes. Same rules as the CLI (lib/common.sh)."""
import os
import time

COREDUMP_DIR = "/var/lib/systemd/coredump"
JOURNAL_DIR = "/var/log/journal"
PKG_CACHE = "/var/cache/pacman/pkg"


def _xdg(var, default):
    v = os.environ.get(var, "")
    return v if v.startswith("/") else os.path.join(os.path.expanduser("~"), default)


def cache_dir():
    return _xdg("XDG_CACHE_HOME", ".cache")


def data_dir():
    return _xdg("XDG_DATA_HOME", ".local/share")


def user_dirs():
    """cache id -> folder whose CONTENTS may be deleted (as the user)."""
    c = cache_dir()
    return {
        "aur-paru": os.path.join(c, "paru"),
        "aur-yay": os.path.join(c, "yay"),
        "thumbnails": os.path.join(c, "thumbnails"),
    }


def is_plain_dir(p):
    """Absolute, no symlink anywhere in the path, is a folder."""
    return os.path.isabs(p) and p == os.path.normpath(p) == os.path.realpath(p) and os.path.isdir(p)


def dir_bytes(p):
    """Disk use of a folder: same filesystem, never follows links. 0 if missing/unreadable parts skipped."""
    if not is_plain_dir(p):
        return 0
    total, dev = 0, os.lstat(p).st_dev
    for root, dirs, files in os.walk(p, followlinks=False, onerror=lambda e: None):
        keep = []
        for d in dirs:
            try:
                st = os.lstat(os.path.join(root, d))
                if st.st_dev == dev:
                    keep.append(d)
            except OSError:
                pass
        dirs[:] = keep
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_blocks * 512
            except OSError:
                pass
    return total


def old_journal_bytes(days, root=JOURNAL_DIR):
    """About what `journalctl --vacuum-time=<days>days` frees: archived journal files (name has '@')
    not written for more than `days` days. The active files are never removed by vacuum."""
    if not is_plain_dir(root):
        return -1
    cutoff = time.time() - days * 86400
    total, dev = 0, os.lstat(root).st_dev
    for top, dirs, files in os.walk(root, followlinks=False, onerror=lambda e: None):
        dirs[:] = [d for d in dirs if _same_dev(os.path.join(top, d), dev)]
        for f in files:
            if "@" not in f or not f.endswith((".journal", ".journal~")):
                continue
            try:
                st = os.lstat(os.path.join(top, f))
            except OSError:
                continue
            if st.st_mtime < cutoff:
                total += st.st_blocks * 512
    return total


def _same_dev(p, dev):
    try:
        return os.lstat(p).st_dev == dev
    except OSError:
        return False
