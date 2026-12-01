"""Scanners turn SystemInfo into Items. One module = one source.

To add a scanner: make a module here with
    TITLE = "..."
    def scan(si, kb) -> list[Item]
and add its name to ORDER.
"""
import importlib

ORDER = ["pacman", "flatpak", "caches"]


def load_all():
    return [importlib.import_module(f"{__name__}.{name}") for name in ORDER]
