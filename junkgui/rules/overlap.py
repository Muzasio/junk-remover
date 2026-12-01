"""Many apps that do the same job (from the job groups in knowledge.toml)."""
from collections import defaultdict

from ..core.model import Verdict

TITLE = "Same job"


def apply(items, si, kb):
    by_group = defaultdict(list)
    for it in items:
        g = kb.group_of(it.app_id)
        if g:
            it.group = g.title
            by_group[g.id].append((g, it))
    for members in by_group.values():
        g = members[0][0]
        # the same app installed twice counts once
        apps, seen = {}, set()
        for _, it in members:
            if it.key in seen:
                continue
            seen.update(it.twins)
            apps[it.key] = it
        if len(apps) <= g.normal:
            continue
        names = ", ".join(sorted(it.name for it in apps.values()))
        text = f"You have {len(apps)} apps for '{g.title}' ({names}). {g.note}".strip()
        for _, it in members:
            it.add(Verdict.OVERLAP, text, "overlap")
