"""Colors that work in light and dark themes (follows the KDE color scheme)."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from ..core.model import Verdict

_COLORS = {   # (light theme, dark theme)
    Verdict.PROTECTED: ("#6b7280", "#9ca3af"),
    Verdict.KEEP: ("#15803d", "#4ade80"),
    Verdict.REVIEW: ("#1d4ed8", "#93c5fd"),
    Verdict.BIG: ("#a16207", "#fcd34d"),
    Verdict.OVERLAP: ("#7c3aed", "#c4b5fd"),
    Verdict.DUPLICATE: ("#c2410c", "#fdba74"),
    Verdict.JUNK: ("#b91c1c", "#fca5a5"),
}


def dark():
    return QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def color(v):
    return QColor(_COLORS[v][1 if dark() else 0])


def hexcolor(v):
    return _COLORS[v][1 if dark() else 0]
