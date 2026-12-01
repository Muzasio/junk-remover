"""Right side: everything about one item, as safe (escaped) HTML."""
from html import escape

from PySide6.QtWidgets import QTextBrowser

from ..core import remove
from ..core.model import Verdict
from ..core.text import human
from . import style


def _row(k, v):
    v = escape(str(v)).replace("\n", "<br>")
    return f"<tr><td style='padding:2px 10px 2px 0;opacity:.75;white-space:nowrap' valign='top'>{escape(k)}</td><td>{v}</td></tr>"


def render(it, preview=None, kb=None):
    """preview: None = not loaded, ('loading',), (list, '') or (None, error). kb: to flag protected dependencies."""
    if it is None:
        return "<p style='opacity:.6'>Pick a row to see everything about it.</p>"
    c = style.hexcolor(it.verdict)
    h = [f"<h2 style='margin:0'>{escape(it.name)}</h2>",
         f"<p style='margin:2px 0 8px 0;opacity:.8'>{escape(it.summary)}</p>",
         f"<p><span style='color:{c};font-weight:bold;font-size:110%'>● {escape(it.verdict.label)}</span>"
         f" &nbsp;<span style='opacity:.8'>{escape(it.verdict.meaning)}</span></p>"]

    h.append("<h3>Why</h3><ul style='margin-top:0'>")
    shown = False
    for f in sorted(it.findings, key=lambda f: -f.verdict):
        fc = style.hexcolor(f.verdict)
        src = f" <span style='opacity:.5'>({escape(f.rule)})</span>" if f.rule else ""
        h.append(f"<li><span style='color:{fc};font-weight:bold'>{escape(f.verdict.label)}:</span> "
                 f"{escape(f.text)}{src}</li>")
        shown = True
    if it.required_by:
        h.append(f"<li><span style='color:{style.hexcolor(Verdict.KEEP)};font-weight:bold'>Keep:</span> "
                 f"needed by {escape(', '.join(it.required_by))}. Removing it would break them.</li>")
        shown = True
    if not shown:
        h.append("<li>No problem found. Remove it only if you don't use it.</li>")
    h.append("</ul>")

    h.append("<h3>About</h3><table>")
    for k, v in it.details.items():
        if v is None:
            v = human(it.size)
        if v != "":
            h.append(_row(k, v))
    if it.group:
        h.append(_row("Job", it.group))
    h.append(_row("Type", it.kind))
    h.append(_row("Source", it.source))
    h.append("</table>")

    h.append("<h3>If you remove it</h3>")
    a = it.action
    if not it.removable:
        h.append("<p>This tool won't remove it: " + escape(it.verdict.meaning) + "</p>")
    elif a.kind == "pacman":
        if preview is None or preview == ("loading",):
            h.append("<p style='opacity:.7'>Checking what pacman would remove…</p>")
        elif preview[0] is None:
            h.append(f"<p style='color:{style.hexcolor(Verdict.JUNK)}'>pacman says no: {escape(preview[1])}</p>")
        elif kb is not None and any(kb.is_protected(n) for n, _ in preview[0]):
            prot = [n for n, _ in preview[0] if kb.is_protected(n)]
            h.append(f"<p style='color:{style.hexcolor(Verdict.JUNK)}'><b>Can't be removed here:</b> pacman would "
                     f"also remove protected system package(s): {escape(', '.join(prot))}.</p>")
        else:
            lst, total = preview[0], sum(s for _, s in preview[0] if s > 0)
            extra = [n for n, _ in lst if n != a.target]
            h.append(f"<p>Frees about <b>{human(total)}</b>. ")
            h.append(f"Also removes {len(extra)} helper package(s) nothing else needs:</p><p style='opacity:.85'>"
                     + escape(", ".join(extra)) + "</p>" if extra else "Nothing else is removed with it.</p>")
            undo = remove.pacman_undo([a.target], [a.target] if it.source == "AUR" else [])
            h.append("<p>Your settings in your home folder are kept. Undo: <code>" + escape(undo) + "</code></p>")
        h.append(f"<p style='opacity:.7'>Command: <code>pkexec pacman -Rns -- {escape(a.target)}</code></p>")
    elif a.kind == "flatpak":
        h.append(f"<p>Frees about <b>{human(it.size)}</b>. Your app data in <code>~/.var/app/"
                 f"{escape(it.app_id)}</code> is kept.</p>"
                 f"<p>Undo: <code>{escape(remove.flatpak_undo(a.scope, it.app_id, a.origin))}</code></p>"
                 f"<p style='opacity:.7'>Command: <code>flatpak uninstall --{escape(a.scope)} {escape(a.target)}</code></p>")
    else:
        h.append(f"<p>Frees up to <b>{human(it.size)}</b>.</p>")
    return "".join(h)


class Details(QTextBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.show_item(None)

    def show_item(self, it, preview=None, kb=None):
        self.setHtml(render(it, preview, kb))
