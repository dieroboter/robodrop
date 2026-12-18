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
    screen = app.primaryScreen()
    if screen is not None:
        area = screen.availableGeometry()
        # GetSystemMetrics is physical pixels; Qt geometry is
        # logical, so convert by the screen's scale factor.
        dpr = screen.devicePixelRatio() or 1.0
        raw_w, raw_h = _frame_size()
        frame_w, frame_h = round(raw_w / dpr), round(raw_h / dpr)
        window.resize(min(1920, area.width() - frame_w),
                      min(1080, area.height() - frame_h))
        window.move(
            max(area.left(),
                area.left() + (area.width() - window.width()
                               - frame_w) // 2),
            max(area.top(),
                area.top() + (area.height() - window.height()
                              - frame_h) // 2))
    else:
        window.resize(1920, 1080)
    # Windows fills a new window white before Qt's first paint
    # lands, which shows as a pure-white flash. Show the window
    # invisible, let the first paint complete, then reveal it.
    # The timer is a safety net so the window can never be left
    # invisible if anything goes wrong in between.
    window.setWindowOpacity(0.0)
    window.showMaximized()
    app.processEvents()
    window.setWindowOpacity(1.0)
    QTimer.singleShot(250, window,
                      lambda: window.setWindowOpacity(1.0))
    return window


def _frame_size() -> tuple[int, int]:
    """(width, height) the window frame adds around the client
    area, so the restore size can be clamped to fit the screen
    including its title bar and borders. Zero off Windows,
    where the window manager handles placement."""
    try:
        import ctypes
        metrics = ctypes.windll.user32.GetSystemMetrics
        border = metrics(32) + metrics(92)  # CXSIZEFRAME + CXPADDEDBORDER
        return 2 * border, metrics(4) + 2 * border  # + CYCAPTION
    except Exception:
        return 0, 0


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("RoboDrop")
    window = create_window(app)
    window.start_update_check()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
