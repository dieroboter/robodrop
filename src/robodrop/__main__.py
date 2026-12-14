import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RoboDrop")
    window = MainWindow()
    app.setWindowIcon(window.windowIcon())
    window.resize(1280, 900)
    area = app.primaryScreen().availableGeometry()
    window.resize(min(1280, area.width()), min(900, area.height()))
    window.move(max(area.left(), area.left() + (area.width() - window.width()) // 2),
                max(area.top(), area.top() + (area.height() - window.height()) // 2))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
