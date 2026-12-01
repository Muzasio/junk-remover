"""System core packages are never removable."""
from ..core.model import Verdict

TITLE = "Protected system packages"


def apply(items, si, kb):
    for it in items:
        if it.source in ("pacman", "AUR") and kb.is_protected(it.app_id):
            it.add(Verdict.PROTECTED, "System core package: your PC needs it to boot or work.", "protected")
