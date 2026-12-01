"""Run every scanner, then every rule. Used by the GUI and by tests."""
from .. import rules, scanners
from . import knowledge, sysinfo


def scan_all(progress=lambda msg: None, si=None, kb=None):
    kb = kb if kb is not None else knowledge.load()
    si = si or sysinfo.collect(progress)
    items = []
    for m in scanners.load_all():
        progress(f"Scanning: {m.TITLE}…")
        try:
            items.extend(m.scan(si, kb))
        except Exception as e:     # one broken scanner must not stop the rest
            si.errors.append(f"{m.TITLE}: {type(e).__name__}: {e}")
    for r in rules.load_all():
        try:
            r.apply(items, si, kb)
        except Exception as e:
            si.errors.append(f"rule {r.TITLE}: {type(e).__name__}: {e}")
    return items, si
