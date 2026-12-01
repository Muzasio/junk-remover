"""Background threads so the window never freezes. Each one always emits done, even on errors."""
from PySide6.QtCore import QThread, Signal

from ..core import remove
from ..core.scan import scan_all
from ..core.sysinfo import SystemInfo


class ScanWorker(QThread):
    progress = Signal(str)
    done = Signal(object, object)      # items, sysinfo

    def __init__(self, kb, parent=None):
        super().__init__(parent)
        self.kb = kb

    def run(self):
        try:
            items, si = scan_all(self.progress.emit, kb=self.kb)
        except Exception as e:         # last guard: show the error, never kill the window
            items, si = [], SystemInfo(errors=[f"scan failed: {type(e).__name__}: {e}"])
        self.done.emit(items, si)


class PreviewWorker(QThread):
    """What pacman would remove together with one package."""
    done = Signal(str, object, str)    # key, list or None, error

    def __init__(self, key, name, parent=None):
        super().__init__(parent)
        self.key, self.name = key, name

    def run(self):
        prev, err = remove.pacman_preview([self.name])
        self.done.emit(self.key, prev, err)


class PlanWorker(QThread):
    """Build the removal plan (runs the pacman preview) off the UI thread."""
    done = Signal(object, object)      # plan, picked items

    def __init__(self, picked, kb, build, parent=None):
        super().__init__(parent)
        self.picked, self.kb, self.build = picked, kb, build

    def run(self):
        try:
            plan = self.build(self.picked, self.kb)
        except Exception as e:         # last guard: show the error in the dialog, never kill the window
            plan = remove.Plan(problems=[f"could not check the removal: {type(e).__name__}: {e}"])
        self.done.emit(plan, self.picked)


class RemoveWorker(QThread):
    line = Signal(str)
    done = Signal(object)

    def __init__(self, plan, parent=None):
        super().__init__(parent)
        self.plan = plan

    def run(self):
        try:
            results = remove.execute(self.plan, self.line.emit)
        except Exception as e:         # last guard: report, so the window rescans and unlocks
            self.line.emit(f"! removal stopped: {type(e).__name__}: {e}")
            results = []
        self.done.emit(results)
