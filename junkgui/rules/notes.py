"""Your own verdicts from [note."name"] in knowledge.toml."""
from ..core.model import Verdict

TITLE = "Your notes"
_MAP = {"junk": Verdict.JUNK, "review": Verdict.REVIEW, "big": Verdict.BIG, "keep": Verdict.KEEP}


def apply(items, si, kb):
    for it in items:
        n = kb.notes.get(it.app_id)
        if n:
            it.add(_MAP[n["verdict"]], n["why"] or "Your note in knowledge.toml.", "notes")
