"""Rules read all items and add findings (verdict + reason). One module = one rule.

To add a rule: make a module here with
    TITLE = "..."
    def apply(items, si, kb) -> None
and add its name to ORDER.
"""
import importlib

ORDER = ["protected", "leftovers", "duplicates", "overlap", "big", "notes"]


def load_all():
    return [importlib.import_module(f"{__name__}.{name}") for name in ORDER]
