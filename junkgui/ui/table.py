"""The item table: model (data) + proxy (filter and sort)."""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PySide6.QtGui import QFont

from ..core.model import Verdict
from ..core.text import human
from . import style

COLS = ["", "Name", "Verdict", "Why", "Source", "Type", "Job", "Size"]
C_CHECK, C_NAME, C_VERDICT, C_WHY, C_SOURCE, C_KIND, C_GROUP, C_SIZE = range(len(COLS))
SORT_ROLE = Qt.ItemDataRole.UserRole + 1


class ItemModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.checked = set()          # keys
        self._bold = QFont()
        self._bold.setBold(True)

    def set_items(self, items):
        self.beginResetModel()
        self.items = items
        keys = {i.key for i in items if i.removable}
        self.checked &= keys          # keep picks across rescans
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, s, o, role=Qt.ItemDataRole.DisplayRole):
        if o == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLS[s]
        return None

    def flags(self, idx):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if idx.column() == C_CHECK and self.items[idx.row()].removable:
            f |= Qt.ItemFlag.ItemIsUserCheckable
        return f

    def data(self, idx, role=Qt.ItemDataRole.DisplayRole):
        it = self.items[idx.row()]
        c = idx.column()
        if role == Qt.ItemDataRole.CheckStateRole and c == C_CHECK:
            if not it.removable:
                return None
            return Qt.CheckState.Checked if it.key in self.checked else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DisplayRole:
            return {
                C_NAME: it.name, C_VERDICT: it.verdict.label, C_WHY: it.reason, C_SOURCE: it.source,
                C_KIND: it.kind, C_GROUP: it.group, C_SIZE: human(it.size),
            }.get(c)
        if role == SORT_ROLE:
            return {
                C_CHECK: int(it.key in self.checked), C_VERDICT: int(it.verdict), C_SIZE: it.size,
            }.get(c, (self.data(idx) or "").lower())
        if role == Qt.ItemDataRole.ForegroundRole and c == C_VERDICT:
            return style.color(it.verdict)
        if role == Qt.ItemDataRole.FontRole and c == C_VERDICT:
            return self._bold
        if role == Qt.ItemDataRole.ToolTipRole and c in (C_WHY, C_VERDICT):
            return "\n".join(f"• {f.text}" for f in it.findings) or it.verdict.meaning
        if role == Qt.ItemDataRole.TextAlignmentRole and c == C_SIZE:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def setData(self, idx, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and idx.column() == C_CHECK:
            it = self.items[idx.row()]
            if not it.removable:
                return False
            if Qt.CheckState(value) == Qt.CheckState.Checked:
                self.checked.add(it.key)
            else:
                self.checked.discard(it.key)
            self.dataChanged.emit(idx, idx)
            return True
        return False

    def set_checked(self, keys, on=True):
        for k in keys:
            (self.checked.add if on else self.checked.discard)(k)
        if self.items:
            self.dataChanged.emit(self.index(0, C_CHECK), self.index(len(self.items) - 1, C_CHECK))

    def picked(self):
        return [i for i in self.items if i.key in self.checked]


class ItemFilter(QSortFilterProxyModel):
    """Filter by a test function (from the side list) and by search text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.test = lambda it: True
        self.text = ""
        self.setSortRole(SORT_ROLE)

    def set_test(self, fn):
        self.test = fn
        self.invalidateFilter()

    def set_text(self, t):
        self.text = t.strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        it = self.sourceModel().items[row]
        if not self.test(it):
            return False
        if self.text:
            hay = " ".join((it.name, it.app_id, it.summary, it.group, it.source, it.reason)).lower()
            return all(w in hay for w in self.text.split())
        return True


# Side list entries: (label, test)
def side_entries(kb_groups=()):
    S = lambda *vs: (lambda it: it.verdict in vs)
    out = [
        ("Suggested to remove", S(Verdict.JUNK, Verdict.DUPLICATE)),
        ("Everything", lambda it: True),
        (None, None),
    ]
    for v in sorted(Verdict, key=lambda v: -v):
        out.append((v.label, S(v)))
    out += [
        (None, None),
        ("GUI apps", lambda it: it.kind == "GUI app"),
        ("Command-line tools", lambda it: it.kind == "Command-line tool"),
        ("Libraries / data", lambda it: it.kind == "Library / data"),
        ("Caches", lambda it: it.kind == "Cache"),
        (None, None),
        ("Official repos (pacman)", lambda it: it.source == "pacman"),
        ("AUR", lambda it: it.source == "AUR"),
        ("Flatpak", lambda it: it.source.startswith("Flatpak")),
    ]
    return out
