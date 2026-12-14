import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def create_window(app):
    """The main window, opened maximized (fullscreen with the title
    bar and window controls kept). The 1920x1080 size is the
    geometry it restores to when un-maximized, clamped to the
    screen so smaller displays still get a usable window."""
    window = MainWindow()
    app.setWindowIcon(window.windowIcon())
    area = app.primaryScreen().availableGeometry()
    window.resize(min(1920, area.width()), min(1080, area.height()))
    window.move(max(area.left(), area.left() + (area.width() - window.width()) // 2),
                max(area.top(), area.top() + (area.height() - window.height()) // 2))
    # Windows fills a new window white before Qt's first paint
    # lands, which shows as a pure-white flash. Show the window
    # invisible, let the first paint complete, then reveal it.
    # The timer is a safety net so the window can never be left
    # invisible if anything goes wrong in between.
    window.setWindowOpacity(0.0)
    window.showMaximized()
    app.processEvents()
    window.setWindowOpacity(1.0)
    QTimer.singleShot(250, lambda: window.setWindowOpacity(1.0))
    return window


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RoboDrop")
    window = create_window(app)
    window.start_update_check()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
