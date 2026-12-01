"""Start the GUI."""
import os
import sys


def main():
    if os.geteuid() == 0:
        print("Run as your normal user. The system asks for your password only when needed.", file=sys.stderr)
        return 1
    try:
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
    except ImportError:
        msg = "PySide6 is missing. Install it with:  sudo pacman -S pyside6"
        print(msg, file=sys.stderr)
        from .core.run import run
        run(["kdialog", "--title", "Junk Remover", "--error", msg], timeout=600)   # visible on double-click
        return 1

    from .ui.window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName("junk-remover")
    app.setDesktopFileName("junk-remover")      # Wayland: matches junk-remover.desktop (taskbar icon)
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(__file__), "data", "junk-remover.svg")))
    w = MainWindow()
    w.show()
    w.scan()
    return app.exec()
