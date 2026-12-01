"""The same app installed twice: Flatpak + pacman, or Flatpak in both system and user."""
from collections import defaultdict

from ..core.model import Verdict

TITLE = "Installed twice"


def _pacman_names(flat_id, kb, pac):
    """Known pairs from knowledge.toml; else guess from the id's last part (io.mpv.Mpv -> mpv),
    but only if that pacman package is a GUI app (avoids e.g. Flatpak Boxes vs the CLI tool 'boxes')."""
    if flat_id in kb.same_app:
        return kb.same_app[flat_id]
    guess = flat_id.rsplit(".", 1)[-1].lower()
    p = pac.get(guess)
    return (guess,) if p is not None and p.kind == "GUI app" else ()


def apply(items, si, kb):
    pac = {it.app_id: it for it in items if it.source in ("pacman", "AUR")}
    flats = defaultdict(list)
    for it in items:
        if it.source.startswith("Flatpak"):
            flats[it.app_id].append(it)

    for fid, copies in flats.items():
        # system + user copy of the same Flatpak
        if len({c.source for c in copies}) > 1:
            for c in copies:
                c.twins.extend(o.key for o in copies if o is not c)
            for c in copies:
                if c.source == "Flatpak (user)":
                    c.add(Verdict.DUPLICATE, "Also installed for all users (system). Remove this user copy.",
                          "duplicates")
                else:
                    c.add(Verdict.REVIEW, "Also installed only for you (user). Keep this system copy.", "duplicates")
        # Flatpak + pacman
        for name in _pacman_names(fid, kb, pac):
            p = pac.get(name)
            if not p:
                continue
            for c in copies:
                c.twins.append(p.key)
                p.twins.append(c.key)
                c.add(Verdict.DUPLICATE,
                      f"Also installed with pacman ({name}). The pacman one is smaller and shares system "
                      "libraries; remove this Flatpak.", "duplicates")
            p.add(Verdict.REVIEW, f"Also installed as Flatpak ({fid}). Keep this one, remove the Flatpak.",
                  "duplicates")
            break
