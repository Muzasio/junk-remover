"""Last check before removing: exactly what will run and what goes."""
from html import escape

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTextBrowser, QVBoxLayout

from ..core.model import Verdict
from ..core.text import human
from . import style


class ConfirmDialog(QDialog):
    def __init__(self, plan, items, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Remove these?")
        self.resize(720, 560)
        lay = QVBoxLayout(self)
        flat_bytes = sum(i.size for i in items if i.action and i.action.kind != "pacman" and i.size > 0)
        total = plan.pacman_bytes + flat_bytes
        head = QLabel(f"<h3>Remove {len(items)} item(s), about {human(total)}</h3>")
        lay.addWidget(head)

        h = []
        if plan.problems:
            h.append(f"<p style='color:{style.hexcolor(Verdict.JUNK)}'><b>Skipped:</b></p><ul>")
            h += [f"<li>{escape(p)}</li>" for p in plan.problems]
            h.append("</ul>")
        if plan.pacman_preview:
            h.append(f"<p><b>pacman removes {len(plan.pacman_preview)} package(s) ({human(plan.pacman_bytes)}):</b></p><p>")
            h.append(", ".join(f"{escape(n)} <span style='opacity:.6'>({human(s)})</span>" for n, s in plan.pacman_preview))
            h.append("</p>")
        h.append("<p><b>Steps, in order:</b></p><ol>")
        for c in plan.commands:
            h.append(f"<li>{escape(c.label)}{' 🔒' if c.root else ''}<br><code style='opacity:.7'>"
                     f"{escape(' '.join(c.argv))}</code></li>")
        h.append("</ol>")
        if plan.password_prompts:
            h.append(f"<p>🔒 The system asks for your password {plan.password_prompts} time(s).</p>")
        h.append("<p style='opacity:.8'>Every step is saved in the history with an undo command.</p>")
        view = QTextBrowser()
        view.setHtml("".join(h))
        lay.addWidget(view)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.go = bb.addButton("Remove", QDialogButtonBox.ButtonRole.AcceptRole)
        self.go.setEnabled(bool(plan.commands))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setDefault(True)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
