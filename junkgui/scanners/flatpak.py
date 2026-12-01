"""Flatpak apps (system and user installs)."""
from ..core.model import Action, Item

TITLE = "Flatpak apps"


def scan(si, kb):
    items = []
    for f in si.flats:
        inst = f.installation or "system"
        items.append(Item(
            key=f"flatpak:{inst}:{f.app_id}:{f.branch}", name=f.name or f.app_id, app_id=f.app_id,
            source=f"Flatpak ({inst})", kind="GUI app", size=f.size, summary=f.desc,
            details={
                "App ID": f.app_id,
                "Version": f.version or "?",
                "Description": f.desc,
                "Installed for": "All users (system)" if inst == "system" else "Only you (user)",
                "From": f.origin,
                "Branch": f.branch,
                "Runtime": f.runtime,
                "Size on disk": None,
                "Your data": f"~/.var/app/{f.app_id} (kept when the app is removed)",
            },
            action=Action("flatpak", f"{f.app_id}//{f.branch}" if f.branch else f.app_id, inst, f.origin),
        ))
    return items
