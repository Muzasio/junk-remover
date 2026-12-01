"""Pacman / AUR packages: the ones you installed, plus leftovers nothing needs."""
import os

from ..core.model import Action, Item

TITLE = "Pacman and AUR packages"


def _kind(p):
    if p.desktop:
        return "GUI app"
    if p.bins:
        return "Command-line tool"
    return "Library / data"


def _display_name(p):
    """Menu name if it clearly belongs to the package, else the package name."""
    for path, d in p.desktop:
        stem = os.path.basename(path)[:-len(".desktop")].lower()
        if stem == p.name or stem.endswith("." + p.name) or p.name.startswith(stem + "-"):
            return d["Name"] or p.name
    if len(p.desktop) == 1:
        return p.desktop[0][1]["Name"] or p.name
    return p.name


def scan(si, kb):
    items = []
    for p in si.pkgs.values():
        # Show what you installed, and helpers that nothing (or only optionally) needs.
        if not (p.explicit or p.name in si.orphans or p.name in si.optional_only):
            continue
        name = _display_name(p)
        d = {
            "Package": p.name,
            "Version": p.version,
            "Description": p.desc,
            "Website": p.url,
            "Installed from": "AUR (built on this PC)" if p.foreign else "Official repos",
            "Install reason": "You installed it" if p.explicit else "Installed as a helper for another package",
            "Installed on": p.install_date,
            "Size on disk": None,   # filled by UI from item.size
            "Needed by": ", ".join(p.required_by) or "Nothing",
            "Optional for": ", ".join(p.optional_for) or "Nothing",
            "Depends on": ", ".join(p.depends) or "Nothing",
            "Menu entries": "; ".join(f'{x["Name"]}: {x["Comment"]}'.rstrip(": ") for _, x in p.desktop) or "None",
            "Commands": ", ".join(b.rsplit("/", 1)[-1] for b in p.bins[:15]) + (" …" if len(p.bins) > 15 else "")
                        if p.bins else "None",
            "Packager": p.packager,
            "License": p.licenses,
        }
        if p.groups and p.groups != "None":
            d["Part of group"] = p.groups
        items.append(Item(
            key=f"pacman:{p.name}", name=name, app_id=p.name,
            source="AUR" if p.foreign else "pacman", kind=_kind(p), size=p.size,
            summary=p.desc, details=d, action=Action("pacman", p.name),
            required_by=p.required_by, optional_for=p.optional_for,
        ))
    return items
