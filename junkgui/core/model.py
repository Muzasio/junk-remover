"""Data shared by scanners, rules, UI and the remover."""
from dataclasses import dataclass, field
from enum import IntEnum


class Verdict(IntEnum):
    """Higher number = stronger hint to remove. Order matters for the final verdict."""
    PROTECTED = 0   # system core, can't be picked
    KEEP = 1        # other packages need it, or your note says keep
    REVIEW = 2      # your choice, no hint
    BIG = 3         # big, remove if unused
    OVERLAP = 4     # many apps for the same job
    DUPLICATE = 5   # same app installed twice
    JUNK = 6        # safe to remove

    @property
    def label(self):
        return _LABELS[self][0]

    @property
    def meaning(self):
        return _LABELS[self][1]


_LABELS = {
    Verdict.PROTECTED: ("Protected", "System core. Never removed by this tool."),
    Verdict.KEEP: ("Keep", "Other installed packages need it, or your note says keep."),
    Verdict.REVIEW: ("Your choice", "Nothing wrong with it. Remove only if you don't use it."),
    Verdict.BIG: ("Big", "Takes a lot of space. Remove if you don't use it."),
    Verdict.OVERLAP: ("Same job", "You have several apps that do the same job."),
    Verdict.DUPLICATE: ("Installed twice", "The same app is installed two times."),
    Verdict.JUNK: ("Junk", "Safe to remove: nothing needs it."),
}


@dataclass
class Finding:
    verdict: Verdict
    text: str
    rule: str = ""      # which rule/scanner module said it (shown in the details)


@dataclass(frozen=True)
class Action:
    """What removing an item means. The remover turns this into a fixed command.
    kind: pacman | flatpak | cache
    target: package name, flatpak app id, or cache id
    scope: flatpak installation (system/user)
    origin: flatpak remote it came from (only used for the undo text)
    """
    kind: str
    target: str
    scope: str = ""
    origin: str = ""


@dataclass
class Item:
    key: str                 # unique, e.g. pacman:firefox, flatpak:user:md.obsidian.Obsidian, cache:pkgcache
    name: str                # what the user sees
    app_id: str              # package name or flatpak id (used by rules and knowledge)
    source: str              # pacman, AUR, Flatpak (system), Flatpak (user), Cache
    kind: str                # GUI app, Command-line tool, Library / data, Cache
    size: int = -1           # bytes, -1 = unknown
    summary: str = ""        # one line description
    details: dict = field(default_factory=dict)   # label -> text, shown in order
    findings: list = field(default_factory=list)
    action: Action = None
    group: str = ""          # job group title (Web browser, Terminal, ...)
    required_by: tuple = ()
    optional_for: tuple = ()
    twins: list = field(default_factory=list)   # keys of other copies of the same app

    def add(self, verdict, text, rule=""):
        self.findings.append(Finding(verdict, text, rule))

    @property
    def verdict(self):
        vs = [f.verdict for f in self.findings]
        if Verdict.PROTECTED in vs:
            return Verdict.PROTECTED
        if self.required_by or Verdict.KEEP in vs:
            return Verdict.KEEP
        return max(vs, default=Verdict.REVIEW)

    @property
    def removable(self):
        return self.action is not None and self.verdict not in (Verdict.PROTECTED, Verdict.KEEP)

    @property
    def reason(self):
        """Short reason for the table: the strongest finding."""
        v = self.verdict
        for f in sorted(self.findings, key=lambda f: -f.verdict):
            if f.verdict == v:
                return f.text
        if v == Verdict.KEEP:
            return "Needed by: " + ", ".join(self.required_by[:4]) + (" …" if len(self.required_by) > 4 else "")
        return v.meaning
