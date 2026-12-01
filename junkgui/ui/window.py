"""Main window: summary cards, side filters, table, details, log."""
import os

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QDockWidget, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QTableView, QVBoxLayout, QWidget)

from .. import VERSION
from ..core import knowledge, remove
from ..core.model import Verdict
from ..core.text import human
from . import style
from .confirm import ConfirmDialog
from .details import Details
from .table import C_CHECK, C_GROUP, C_KIND, C_NAME, C_SIZE, C_SOURCE, C_VERDICT, C_WHY, ItemFilter, ItemModel, side_entries
from .workers import PlanWorker, PreviewWorker, RemoveWorker, ScanWorker

BUSY = (ScanWorker, PlanWorker, RemoveWorker)     # while one runs: no scan, no new removal


class Card(QPushButton):
    """Clickable summary box: a number, a size and a label."""

    def __init__(self, verdict, title, parent=None):
        super().__init__(parent)
        self.verdict, self.title = verdict, title
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(58)
        self.set(0, 0)

    def set(self, n, size):
        self.setText(f"{n}  ·  {human(size)}\n{self.title}")
        c = style.hexcolor(self.verdict)
        self.setStyleSheet(f"QPushButton{{text-align:left;padding:6px 12px;border-left:4px solid {c};font-weight:bold}}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Junk Remover {VERSION}")
        self.resize(1380, 820)
        self.kb = None
        self.items, self.si = [], None
        self.previews = {}          # key -> preview result
        self.workers = set()

        self.model = ItemModel(self)
        self.proxy = ItemFilter(self)
        self.proxy.setSourceModel(self.model)

        # --- top: summary cards + search ---
        self.cards = [Card(Verdict.JUNK, "Safe junk"), Card(Verdict.DUPLICATE, "Installed twice"),
                      Card(Verdict.OVERLAP, "Same job (pick one)"), Card(Verdict.BIG, "Big, check if used")]
        top = QHBoxLayout()
        for c in self.cards:
            c.clicked.connect(lambda _=False, v=c.verdict: self.select_side(v.label))
            top.addWidget(c, 1)
        self.search = QLineEdit(placeholderText="Search name, id, reason…  (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.proxy.set_text)

        # --- left: filters ---
        self.side = QListWidget()
        self.side.setMaximumWidth(230)
        self.side_tests = {}
        for label, test in side_entries():
            li = QListWidgetItem("" if label is None else label)
            if label is None:
                li.setFlags(Qt.ItemFlag.NoItemFlags)
                li.setSizeHint(QSize(0, 8))
            else:
                li.setData(Qt.ItemDataRole.UserRole, label)
                self.side_tests[label] = test
            self.side.addItem(li)
        self.side.currentItemChanged.connect(self.on_side)

        # --- middle: table ---
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hh.setSectionResizeMode(C_WHY, QHeaderView.ResizeMode.Stretch)
        for col, w in ((C_CHECK, 28), (C_NAME, 180), (C_VERDICT, 105), (C_SIZE, 80), (C_SOURCE, 115), (C_GROUP, 110)):
            self.table.setColumnWidth(col, w)
        self.table.setColumnHidden(C_KIND, True)     # Type: in the side list and the details
        self.table.sortByColumn(C_VERDICT, Qt.SortOrder.DescendingOrder)
        self.table.selectionModel().currentRowChanged.connect(self.on_row)

        # --- right: details ---
        self.details = Details()
        self.details.setMinimumWidth(340)

        # --- bottom bar ---
        self.btn_suggest = QPushButton("Pick suggested junk")
        self.btn_suggest.setToolTip("Picks every item marked Junk or Installed twice. Review before removing.")
        self.btn_suggest.clicked.connect(self.pick_suggested)
        self.btn_clear = QPushButton("Clear picks")
        self.btn_clear.clicked.connect(lambda: (self.model.set_checked(list(self.model.checked), False),
                                                self.update_bar()))
        self.btn_remove = QPushButton("Remove picked")
        self.btn_remove.setStyleSheet(f"QPushButton:enabled{{color:{style.hexcolor(Verdict.JUNK)};font-weight:bold}}")
        self.btn_remove.clicked.connect(self.remove_picked)
        self.btn_scan = QPushButton("Scan again")
        self.btn_scan.clicked.connect(self.scan)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        bottom = QHBoxLayout()
        for w in (self.btn_scan, self.btn_suggest, self.btn_clear):
            bottom.addWidget(w)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.btn_remove)

        split = QSplitter()
        split.addWidget(self.side)
        split.addWidget(self.table)
        split.addWidget(self.details)
        split.setStretchFactor(1, 3)
        split.setStretchFactor(2, 1)
        split.setSizes([190, 900, 380])

        central = QWidget()
        v = QVBoxLayout(central)
        v.addLayout(top)
        v.addWidget(self.search)
        v.addWidget(split, 1)
        v.addLayout(bottom)
        self.setCentralWidget(central)

        # --- log dock ---
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(5000)
        self.dock = QDockWidget("Log", self)
        self.dock.setWidget(self.log)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dock)
        self.dock.hide()

        self.model.dataChanged.connect(lambda *a: self.update_bar())
        self.proxy.layoutChanged.connect(self.update_bar)
        self.proxy.rowsInserted.connect(self.update_bar)
        self.proxy.rowsRemoved.connect(self.update_bar)
        self.proxy.modelReset.connect(self.update_bar)
        self._menus()
        self.select_side("Suggested to remove")
        self.update_bar()

    # ---------- menus ----------
    def _menus(self):
        m = self.menuBar().addMenu("&File")
        for text, key, fn in (("Scan again", QKeySequence.StandardKey.Refresh, self.scan),
                              ("Find", QKeySequence.StandardKey.Find, self.search.setFocus),
                              ("Open history (what was removed + undo)", None, self.open_history),
                              ("Edit knowledge file (groups, notes)", None, self.open_knowledge),
                              ("Show log", None, self.dock.show),
                              ("Quit", QKeySequence.StandardKey.Quit, self.close)):
            a = QAction(text, self)
            if key:
                a.setShortcut(key)
            a.triggered.connect(fn)
            m.addAction(a)
        h = self.menuBar().addMenu("&Help")
        a = QAction("What the verdicts mean", self)
        a.triggered.connect(self.show_help)
        h.addAction(a)

    def show_help(self):
        rows = "".join(f"<tr><td style='color:{style.hexcolor(v)};font-weight:bold;padding-right:12px'>{v.label}</td>"
                       f"<td>{v.meaning}</td></tr>" for v in sorted(Verdict, key=lambda v: -v))
        QMessageBox.information(self, "Verdicts", f"<table>{rows}</table><p>Nothing is removed until you pick items "
                                "and press <b>Remove picked</b>, then confirm.</p>")

    def open_history(self):
        path = remove.history_file()
        if not os.path.isfile(path) or os.path.islink(path):
            QMessageBox.information(self, "History", "Nothing removed yet.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.information(self, "History", f"Open this file in a text editor:\n{path}")

    def open_knowledge(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(knowledge.DATA)):
            QMessageBox.information(self, "Knowledge file", f"Open this file in a text editor:\n{knowledge.DATA}")

    # ---------- scan ----------
    def scan(self):
        if any(isinstance(w, BUSY) for w in self.workers):
            return
        try:
            self.kb = knowledge.load()
        except knowledge.KnowledgeError as e:
            if self.kb is None:
                self.kb = knowledge.Knowledge()     # built-in protected list only
            QMessageBox.warning(self, "Knowledge file", f"{e}\n\nUsing the last good settings.")
        self.previews.clear()
        self.btn_scan.setEnabled(False)
        self.btn_remove.setEnabled(False)
        self.status.setText("Scanning…")
        w = ScanWorker(self.kb, self)
        w.progress.connect(self.status.setText)
        w.done.connect(self.on_scanned)
        self._start(w)

    def on_scanned(self, items, si):
        self.items, self.si = items, si
        self.model.set_items(items)
        for c in self.cards:
            sel = [i for i in items if i.verdict == c.verdict]
            c.set(len(sel), sum(i.size for i in sel if i.size > 0))
        for i in range(self.side.count()):
            li = self.side.item(i)
            label = li.data(Qt.ItemDataRole.UserRole)
            if label:
                n = sum(1 for it in items if self.side_tests[label](it))
                li.setText(f"{label}  ({n})")
        self.btn_scan.setEnabled(True)
        for e in si.errors:
            self.log.appendPlainText("! " + e)
        if si.errors:
            self.dock.show()
        self.update_bar()
        self.on_row(self.table.currentIndex())

    # ---------- filters / rows ----------
    def select_side(self, label):
        for i in range(self.side.count()):
            if self.side.item(i).data(Qt.ItemDataRole.UserRole) == label:
                self.side.setCurrentRow(i)
                return

    def on_side(self, cur, _prev):
        if cur is None:
            return
        label = cur.data(Qt.ItemDataRole.UserRole)
        if label in self.side_tests:
            self.proxy.set_test(self.side_tests[label])

    def current_item(self, idx=None):
        idx = idx if idx is not None else self.table.currentIndex()
        if not idx.isValid():
            return None
        return self.model.items[self.proxy.mapToSource(idx).row()]

    def on_row(self, idx, _prev=None):
        it = self.current_item(idx)
        if it is None:
            self.details.show_item(None)
            return
        pv = self.previews.get(it.key)
        if it.removable and it.action.kind == "pacman" and pv is None:
            self.previews[it.key] = ("loading",)
            w = PreviewWorker(it.key, it.app_id, self)
            w.done.connect(self.on_preview)
            self._start(w)
            pv = ("loading",)
        self.details.show_item(it, pv, self.kb)

    def on_preview(self, key, prev, err):
        self.previews[key] = (prev, err)
        it = self.current_item()
        if it is not None and it.key == key:
            self.details.show_item(it, self.previews[key], self.kb)

    # ---------- picking / removing ----------
    def pick_suggested(self):
        keys = [i.key for i in self.items if i.removable and i.verdict in (Verdict.JUNK, Verdict.DUPLICATE)]
        self.model.set_checked(keys)
        self.update_bar()

    def update_bar(self):
        picked = self.model.picked()
        size = sum(i.size for i in picked if i.size > 0)
        busy = any(isinstance(w, BUSY) for w in self.workers)
        self.btn_remove.setText(f"Remove picked ({len(picked)} · {human(size)})")
        self.btn_remove.setEnabled(bool(picked) and not busy)
        if not busy and self.items:
            self.status.setText(f"{len(self.items)} items · {self.proxy.rowCount()} shown")

    def remove_picked(self):
        picked = self.model.picked()
        if not picked or any(isinstance(w, BUSY) for w in self.workers):
            return
        self.status.setText("Checking what will be removed…")
        self.btn_remove.setEnabled(False)
        self.btn_scan.setEnabled(False)
        w = PlanWorker(picked, self.kb, remove.build_plan, self)   # pacman preview can take seconds: not on the UI thread
        w.done.connect(self.on_planned)
        self._start(w)

    def on_planned(self, plan, picked):
        self.btn_scan.setEnabled(True)
        dlg = ConfirmDialog(plan, picked, self)
        if dlg.exec() != ConfirmDialog.DialogCode.Accepted:
            self.update_bar()
            return
        self.dock.show()
        self.log.appendPlainText(f"=== Removing {len(picked)} item(s) ===")
        self.btn_remove.setEnabled(False)
        self.btn_scan.setEnabled(False)
        w = RemoveWorker(plan, self)
        w.line.connect(self.log.appendPlainText)
        w.done.connect(self.on_removed)
        self._start(w)

    def on_removed(self, results):
        ok = sum(1 for _, c in results if c == 0)
        self.log.appendPlainText(f"=== {ok} of {len(results)} step(s) worked. Scanning again… ===")
        self.model.checked.clear()
        QMessageBox.information(self, "Removal", f"{ok} of {len(results)} step(s) worked.\n"
                                "Details are in the Log. The history keeps undo commands.")

    def _start(self, w):
        self.workers.add(w)
        w.finished.connect(lambda: self._ended(w))
        w.start()

    def _ended(self, w):
        self.workers.discard(w)
        w.deleteLater()
        self.update_bar()
        if isinstance(w, RemoveWorker):
            self.scan()           # only now: the remove thread is no longer counted as busy

    def closeEvent(self, e):
        if any(isinstance(w, RemoveWorker) for w in self.workers):
            QMessageBox.warning(self, "Busy", "Removal is still running. Wait for it to end.")
            e.ignore()
            return
        if self.workers:
            self.status.setText("Waiting for the scan to end…")
        for w in list(self.workers):
            w.wait()          # bounded: every read-only command has a timeout
        e.accept()
