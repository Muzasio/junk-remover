"""Small text helpers: clean untrusted text, parse and print sizes."""
import re

_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")

# 1000-based (flatpak, GLib) and 1024-based (pacman, du) units
_UNITS = {
    "B": 1, "BYTES": 1,
    "KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
    "KIB": 1024, "MIB": 1024**2, "GIB": 1024**3, "TIB": 1024**4,
    "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4,
}


def clean(s, limit=2000):
    """Remove control characters (terminal escapes etc.) from text read from the system."""
    if s is None:
        return ""
    return _CTRL.sub("", str(s))[:limit]


def parse_size(text):
    """'599.2 MB' / '447.82 MiB' / '4.1GiB' / '1.2G' -> bytes. Unknown -> -1."""
    m = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*([A-Za-z]*)\s*", text or "")
    if not m:
        return -1
    num = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "B").upper()
    if unit not in _UNITS:
        return -1
    return int(num * _UNITS[unit])


def human(n):
    """bytes -> '1.2 GiB'. -1 -> '?'."""
    if n is None or n < 0:
        return "?"
    x = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if x < 1024 or unit == "TiB":
            return f"{int(x)} {unit}" if unit == "B" else f"{x:.1f} {unit}"
        x /= 1024
    return "?"
