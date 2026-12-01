"""Big apps: worth checking if you still use them."""
from ..core.model import Verdict
from ..core.text import human

TITLE = "Big items"


def apply(items, si, kb):
    for it in items:
        if it.kind != "Cache" and it.size >= kb.big_bytes:
            it.add(Verdict.BIG, f"Uses {human(it.size)}. Remove it if you don't use it.", "big")
