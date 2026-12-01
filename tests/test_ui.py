"""GUI flow tests (offscreen, fake data, nothing on the system changes). Skipped if PySide6 is missing."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:          # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "PySide6 missing")
class RemoveFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_planning_does_not_freeze_the_window(self):
        from junkgui.core import knowledge, remove
        from junkgui.core.model import Action, Item, Verdict
        from junkgui.ui import window as win

        w = win.MainWindow()
        w.kb = knowledge.load()
        it = Item(key="pacman:oldapp", name="oldapp", app_id="oldapp", source="pacman", kind="GUI app",
                  action=Action("pacman", "oldapp"))
        it.add(Verdict.JUNK, "test")
        w.items = [it]
        w.model.set_items([it])
        w.model.set_checked([it.key])

        def slow_plan(items, kb):
            time.sleep(1.0)            # pacman preview on a slow disk
            return remove.Plan()
        shown = []
        with mock.patch.object(win.remove, "build_plan", slow_plan), \
                mock.patch.object(win.ConfirmDialog, "exec", lambda self: shown.append(1) or 0):
            t = time.monotonic()
            w.remove_picked()
            took = time.monotonic() - t
            self.assertFalse(w.btn_remove.isEnabled())       # busy while planning: no double click
            end = time.monotonic() + 5
            while not shown and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(0.02)
            for th in list(w.workers):
                th.wait()
            self.app.processEvents()
        self.assertLess(took, 0.3, "remove_picked blocked the window")
        self.assertEqual(shown, [1])
        w.close()


if __name__ == "__main__":
    unittest.main()
