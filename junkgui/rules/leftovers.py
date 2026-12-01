"""Packages nothing needs: orphans, and helpers that are only optional."""
from ..core.model import Verdict

TITLE = "Leftover packages"


def apply(items, si, kb):
    for it in items:
        if it.source not in ("pacman", "AUR"):
            continue
        p = si.pkgs.get(it.app_id)
        if it.app_id in si.orphans:
            it.add(Verdict.JUNK, "Orphan: installed as a helper, but nothing needs it any more.", "leftovers")
        elif it.app_id in si.optional_only and p and not p.explicit:
            it.add(Verdict.REVIEW, "Installed as a helper; now only an optional extra for: "
                   + ", ".join(it.optional_for), "leftovers")
        elif p and p.explicit and not p.required_by and it.kind == "Library / data":
            it.add(Verdict.REVIEW, "A library or data package you installed by hand; no app needs it.", "leftovers")
