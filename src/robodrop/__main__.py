import sys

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
    window.showMaximized()
    return window


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RoboDrop")
    create_window(app)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
