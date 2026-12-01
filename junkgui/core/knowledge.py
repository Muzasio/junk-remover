"""Load data/knowledge.toml: job groups, same-app map, notes, protected list, thresholds.

The file is user-editable, so every value is type-checked. A broken file raises
KnowledgeError with a clear message (the GUI shows it and keeps the last good one).
"""
import fnmatch
import os
import re
import tomllib
from dataclasses import dataclass, field

DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "knowledge.toml")
# Shared with the CLI (distros/arch.sh).
PROTECTED_LIST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "lists", "protected.list")
# package name, where * matches any text (no ? or [ ]: the CLI uses the same text as a shell pattern)
PATTERN_RE = re.compile(r"^[a-z0-9@_+*][a-z0-9@._+*-]{0,127}$")
MAX_BYTES = 1_000_000
VERDICTS = ("junk", "review", "big", "keep")

# Always protected, even if the file is emptied or broken (defense in depth).
CORE_PROTECTED = ("base", "filesystem", "glibc", "bash", "coreutils", "pacman", "sudo", "systemd",
                  "systemd-libs", "util-linux", "shadow", "pam", "linux", "linux-*", "mkinitcpio",
                  "grub", "limine", "efibootmgr", "polkit", "dbus", "archlinux-keyring", "cachyos-keyring")


class KnowledgeError(ValueError):
    pass


@dataclass
class Group:
    id: str
    title: str
    normal: int
    note: str
    members: tuple


@dataclass
class Knowledge:
    groups: list = field(default_factory=list)
    same_app: dict = field(default_factory=dict)      # flatpak id -> (pacman names)
    notes: dict = field(default_factory=dict)         # app id -> {verdict, why}
    protected: tuple = CORE_PROTECTED                 # names; * matches any text
    protected_loaded: bool = False                    # lists/protected.list read OK (else no package removal)
    big_bytes: int = 1_000_000_000

    def group_of(self, app_id):
        low = app_id.lower()
        for g in self.groups:
            if low in g.members:
                return g
        return None

    def is_protected(self, name):
        return any(fnmatch.fnmatchcase(name, p) for p in self.protected)


def _str_list(v, where):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise KnowledgeError(f"{where}: must be a list of text")
    return v


def _table(d, key):
    v = d.get(key, {})
    if not isinstance(v, dict):
        raise KnowledgeError(f"[{key}] must be a table")
    return v


def read_protected_list(path=PROTECTED_LIST):
    """Names from lists/protected.list. Missing, too big or a bad line -> KnowledgeError (fail closed)."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise KnowledgeError(f"{path}: file too big")
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise KnowledgeError(f"can't read {path}: {getattr(e, 'strerror', None) or e}") from e
    names = []
    for n, line in enumerate(text.splitlines(), 1):
        name = line.split("#", 1)[0].strip()
        if not name:
            continue
        if not PATTERN_RE.match(name):
            raise KnowledgeError(f"{os.path.basename(path)} line {n}: not a package name: {name[:40]!r}")
        names.append(name)
    if not names:
        raise KnowledgeError(f"{os.path.basename(path)}: no names in the file")
    return names


def load(path=DATA, protected_path=PROTECTED_LIST):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise KnowledgeError(f"{path}: file too big")
        with open(path, "rb") as f:
            d = tomllib.load(f)
    except OSError as e:
        raise KnowledgeError(f"can't read {path}: {e.strerror}") from e
    except tomllib.TOMLDecodeError as e:
        raise KnowledgeError(f"{os.path.basename(path)}: {e}") from e

    k = Knowledge()
    for gid, g in _table(d, "group").items():
        if not isinstance(g, dict) or not isinstance(g.get("title"), str):
            raise KnowledgeError(f"[group.{gid}]: needs title = \"...\"")
        normal = g.get("normal", 1)
        if not isinstance(normal, int) or not 1 <= normal <= 20:
            raise KnowledgeError(f"[group.{gid}] normal: a number 1-20")
        note = g.get("note", "")
        if not isinstance(note, str):
            raise KnowledgeError(f"[group.{gid}] note: must be text")
        members = _str_list(g.get("members", []), f"[group.{gid}] members")
        k.groups.append(Group(gid, g["title"], normal, note, tuple(m.lower() for m in members)))
    k.same_app = {a: tuple(_str_list(b, f"[same_app] {a}")) for a, b in _table(d, "same_app").items()}
    for app, n in _table(d, "note").items():
        if not isinstance(n, dict) or n.get("verdict", "review") not in VERDICTS or \
                not isinstance(n.get("why", ""), str):
            raise KnowledgeError(f"[note.\"{app}\"]: verdict = one of {', '.join(VERDICTS)}; why = \"text\"")
        k.notes[app] = {"verdict": n.get("verdict", "review"), "why": n.get("why", "")}
    extra = _str_list(_table(d, "protected").get("packages", []), "[protected] packages")
    for x in extra:
        if not PATTERN_RE.match(x):
            raise KnowledgeError(f"[protected] packages: not a package name: {x[:40]!r}")
    k.protected = tuple(dict.fromkeys(CORE_PROTECTED + tuple(read_protected_list(protected_path)) + tuple(extra)))
    k.protected_loaded = True
    big = _table(d, "settings").get("big_bytes", k.big_bytes)
    if not isinstance(big, int) or big < 1_000_000:
        raise KnowledgeError("[settings] big_bytes: a number of bytes, at least 1000000")
    k.big_bytes = big
    return k
