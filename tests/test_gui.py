import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (QApplication, QMessageBox,
                               QSizePolicy)

from robodrop.main_window import LogView, MainWindow

app = QApplication.instance() or QApplication([])


def wait_until(predicate, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


class DefaultsTests(unittest.TestCase):
    def test_defaults(self):
        window = MainWindow()
        self.assertTrue(window.make_new_folder.isChecked())
        self.assertEqual(window.make_new_folder.text(), "Make new folder?")
        self.assertFalse(window.move_checkbox.isChecked())
        self.assertTrue(window.start_button.isEnabled())
        self.assertFalse(window.cancel_button.isEnabled())
        window.close()

    def test_preview_shows_final_destination(self):
        window = MainWindow()
        window.source_box.set_path(r"C:\Users\samue\Music\Music")
        window.destination_box.set_path(r"D:\copy")
        self.assertEqual(window.preview_label.text(),
                         r"Will copy to:  D:\copy\Music")
        window.move_checkbox.setChecked(True)
        self.assertEqual(window.preview_label.text(),
                         r"Will move to:  D:\copy\Music")
        window.make_new_folder.setChecked(False)
        self.assertEqual(window.preview_label.text(),
                         r"Will move to:  D:\copy")
        window.close()


class PasteAndDropTests(unittest.TestCase):
    def test_paste_quoted_path(self):
        window = MainWindow()
        QApplication.clipboard().setText(r'"C:\Users\samue\Music\Music"')
        window.source_box.path_edit.setFocus()
        event = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_V,
                          Qt.ControlModifier)
        QApplication.sendEvent(window.source_box.path_edit, event)
        self.assertEqual(window.source_box.path(),
                         r"C:\Users\samue\Music\Music")
        # The field itself shows the unquoted path.
        self.assertEqual(window.source_box.path_edit.text(),
                         r"C:\Users\samue\Music\Music")
        window.close()

    def test_paste_folder_from_explorer(self):
        with tempfile.TemporaryDirectory() as tmp:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(tmp)])
            QApplication.clipboard().setMimeData(mime)
            window = MainWindow()
            self.assertTrue(window.destination_box.paste_from_clipboard())
            self.assertEqual(window.destination_box.path(),
                             os.path.normpath(tmp))
            window.close()

    def test_drop_folder_and_reject_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            file_path = os.path.join(tmp, "file.txt")
            with open(file_path, "w") as f:
                f.write("x")
            window = MainWindow()
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(tmp)])
            self.assertTrue(window.source_box.handle_drop_mime(mime))
            self.assertEqual(window.source_box.path(),
                             os.path.normpath(tmp))
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(file_path)])
            self.assertFalse(window.source_box.handle_drop_mime(mime))
            window.close()


class LogScrollTests(unittest.TestCase):
    def test_auto_scroll_pauses_when_scrolled_up(self):
        log = LogView()
        log.resize(400, 200)
        log.show()
        for i in range(100):
            log.append_line(f"line {i}")
        app.processEvents()
        bar = log.verticalScrollBar()
        self.assertEqual(bar.value(), bar.maximum())
        bar.setValue(0)
        app.processEvents()
        log.append_line("while reading")
        app.processEvents()
        self.assertEqual(bar.value(), 0)
        bar.setValue(bar.maximum())
        app.processEvents()
        log.append_line("following again")
        app.processEvents()
        self.assertEqual(bar.value(), bar.maximum())
        # Clearing while scrolled to the very top must reset
        # follow for the next transfer.
        bar.setValue(0)
        app.processEvents()
        log.clear()
        self.assertTrue(log._follow)
        log.close()


FAKE_ROBOCOPY = """
import sys, time
print("\\\\t    New File  \\\\t\\\\t  123\\\\tsong.flac", flush=True)
print("  50.0%", flush=True)
if "--sleep" in sys.argv:
    time.sleep(30)
print("done printing", flush=True)
sys.exit(1)
"""


class RunTests(unittest.TestCase):
    def _window_with_fake(self, tmp, extra_args=()):
        script = os.path.join(tmp, "fake_robocopy.py")
        with open(script, "w") as f:
            f.write(FAKE_ROBOCOPY)
        window = MainWindow()
        window.robocopy_program = sys.executable
        window.robocopy_args_prefix = [script, *extra_args]
        return window

    def test_run_completes_and_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "Music")
            destination = os.path.join(tmp, "copy")
            os.makedirs(source)
            os.makedirs(destination)
            window = self._window_with_fake(tmp)
            window.source_box.set_path(source)
            window.destination_box.set_path(destination)
            window._start()
            self.assertTrue(wait_until(
                lambda: window._process is None
                and window.start_button.isEnabled()))
            log_text = window.log.toPlainText()
            self.assertIn("song.flac", log_text)
            self.assertNotIn("50.0%", log_text)
            self.assertIn("Done", window.status_label.text())
            window.close()

    def test_prompt_only_when_make_new_folder_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "Music")
            destination = os.path.join(tmp, "copy")
            os.makedirs(source)
            os.makedirs(os.path.join(destination, "Music"))
            window = self._window_with_fake(tmp)
            window.source_box.set_path(source)
            window.destination_box.set_path(destination)

            asked = []
            original = QMessageBox.question
            QMessageBox.question = staticmethod(
                lambda *a, **k: asked.append(a) or QMessageBox.No)
            try:
                # Make new folder checked and D:\copy\Music exists: ask.
                window._start()
                self.assertEqual(len(asked), 1)
                self.assertIsNone(window._process)
                # Unchecked: never ask, even though destination exists.
                window.make_new_folder.setChecked(False)
                window._start()
                self.assertEqual(len(asked), 1)
                self.assertTrue(wait_until(
                    lambda: window._process is None
                    and window.start_button.isEnabled()))
            finally:
                QMessageBox.question = original
            window.close()

    def test_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "Music")
            destination = os.path.join(tmp, "copy")
            os.makedirs(source)
            os.makedirs(destination)
            window = self._window_with_fake(tmp, extra_args=("--sleep",))
            window.source_box.set_path(source)
            window.destination_box.set_path(destination)
            window._start()
            self.assertTrue(wait_until(
                lambda: "song.flac" in window.log.toPlainText()))
            window._cancel()
            self.assertTrue(wait_until(
                lambda: window._process is None
                and window.start_button.isEnabled()))
            self.assertEqual(window.status_label.text(), "Cancelled.")
            window.close()


class LaunchTests(unittest.TestCase):
    def test_opens_maximized(self):
        from robodrop.__main__ import create_window
        window = create_window(app)
        app.processEvents()
        self.assertTrue(window.windowState() & Qt.WindowMaximized)
        # The anti-white-flash reveal must leave the window visible.
        self.assertEqual(window.windowOpacity(), 1.0)
        window.close()


class LabelTests(unittest.TestCase):
    def test_labels_equal_size_same_font_centered(self):
        window = MainWindow()
        window.resize(1280, 697)
        window.show()
        app.processEvents()
        source = window.source_box
        destination = window.destination_box
        self.assertEqual(source.width(), destination.width())
        self.assertEqual(
            source.label.sizePolicy().horizontalPolicy(),
            QSizePolicy.Ignored)
        self.assertEqual(
            destination.label.sizePolicy().horizontalPolicy(),
            QSizePolicy.Ignored)
        self.assertEqual(source.label.font().pixelSize(),
                         destination.label.font().pixelSize())
        self.assertEqual(source.label.font().family(),
                         window.font().family())
        self.assertEqual(destination.label.font().family(),
                         window.font().family())
        for box in (source, destination):
            label_center = box.label.geometry().center()
            box_center = box.rect().center()
            self.assertLessEqual(abs(label_center.x() - box_center.x()), 2)
            self.assertLessEqual(abs(label_center.y() - box_center.y()), 6)
        window.close()


class UpdateLabelTests(unittest.TestCase):
    def test_newer_version_shows_link(self):
        window = MainWindow()
        self.assertEqual(window.update_label.text(), "")
        window._on_update_checked(
            ("99.0.0", "https://example.invalid/releases"))
        self.assertIn("Update available: RoboDrop 99.0.0",
                      window.update_label.text())
        window.close()

    def test_same_or_older_shows_nothing(self):
        from robodrop import __version__
        window = MainWindow()
        window._on_update_checked((__version__, "https://example.invalid"))
        window._on_update_checked(("0.0.1", "https://example.invalid"))
        window._on_update_checked(None)
        self.assertEqual(window.update_label.text(), "")
        window.close()


class LogStyleTests(unittest.TestCase):
    def test_log_has_uniform_border_no_bottom_underline(self):
        from robodrop.main_window import LogView
        log = LogView()
        self.assertIn("border: 3px solid", log.styleSheet())
        log.close()


class PreviewSpacingTests(unittest.TestCase):
    def test_preview_close_to_checkboxes(self):
        window = MainWindow()
        window.resize(1280, 697)
        window.show()
        app.processEvents()
        gap = (window.make_new_folder.geometry().top()
               - window.preview_label.geometry().bottom())
        self.assertLessEqual(gap, 8)
        # Checkboxes aligned with the Start button: same height,
        # same vertical center.
        self.assertEqual(window.make_new_folder.height(),
                         window.start_button.height())
        self.assertEqual(window.move_checkbox.height(),
                         window.start_button.height())
        self.assertLessEqual(
            abs(window.make_new_folder.geometry().center().y()
                - window.start_button.geometry().center().y()), 1)
        self.assertLessEqual(
            abs(window.move_checkbox.geometry().center().y()
                - window.start_button.geometry().center().y()), 1)
        # Ready aligned with Cancel the same way.
        self.assertEqual(window.status_label.height(),
                         window.cancel_button.height())
        self.assertLessEqual(
            abs(window.status_label.geometry().center().y()
                - window.cancel_button.geometry().center().y()), 1)
        # Visible left edges flush with the Source box: the
        # checkbox indicator inset and the status/log pixel
        # are pulled back out.
        left = window.source_box.geometry().x()
        self.assertEqual(window.preview_label.geometry().x(), left)
        self.assertEqual(window.make_new_folder.geometry().x(),
                         left - 4)
        self.assertEqual(window.status_label.geometry().x(),
                         left - 1)
        self.assertEqual(window.log.geometry().x(), left - 1)
        # Visible right edges flush the same way: Destination
        # box and log end together, Start and Cancel run 1px
        # wider so their inset borders land on the same line.
        def right(widget):
            return widget.geometry().x() + widget.geometry().width()
        self.assertEqual(right(window.log),
                         right(window.destination_box))
        self.assertEqual(right(window.start_button),
                         right(window.destination_box) + 1)
        self.assertEqual(right(window.cancel_button),
                         right(window.destination_box) + 1)
        window.close()


class BrowseButtonTests(unittest.TestCase):
    def test_browse_button_sets_path_and_keeps_row_length(self):
        from unittest.mock import patch
        import robodrop.main_window as mw
        window = MainWindow()
        window.resize(1280, 697)
        window.show()
        app.processEvents()
        for box in (window.source_box, window.destination_box):
            self.assertEqual(box.browse_button.text(), "...")
            # Field + button together span the same length the
            # field alone used to: box width minus the 40px
            # margins and 3px frame border on each side.
            self.assertEqual(
                box.path_edit.width() + box.browse_button.width(),
                box.width() - 86)
            self.assertEqual(box.browse_button.height(),
                             box.path_edit.height())
            self.assertIn("QPushButton:hover",
                          box.browse_button.styleSheet())
        with patch.object(mw.QFileDialog, "getExistingDirectory",
                          return_value="/tmp") as dialog:
            window.source_box.browse_button.click()
        dialog.assert_called_once()
        self.assertEqual(window.source_box.path_edit.text(),
                         os.path.normpath("/tmp"))
        window.close()


class GeminiReportRegressionTests(unittest.TestCase):
    def test_close_yes_after_transfer_finished(self):
        # Robocopy finishes while the close dialog is open:
        # _finished() sets _process to None, then Yes must not
        # call kill() on it.
        from PySide6.QtGui import QCloseEvent
        window = MainWindow()
        window._process = object()

        def finish_then_yes(*_a, **_k):
            window._process = None
            return QMessageBox.Yes

        original = QMessageBox.question
        QMessageBox.question = staticmethod(finish_then_yes)
        try:
            window.closeEvent(QCloseEvent())
        finally:
            QMessageBox.question = original
        window.close()

    def test_destination_existing_as_file_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "Music")
            os.makedirs(source)
            destination = os.path.join(tmp, "notes.txt")
            with open(destination, "w") as f:
                f.write("x")
            window = MainWindow()
            window.source_box.set_path(source)
            window.destination_box.set_path(destination)
            warned = []
            original = QMessageBox.warning
            QMessageBox.warning = staticmethod(
                lambda *a, **k: warned.append(a))
            try:
                window._start()
            finally:
                QMessageBox.warning = original
            self.assertEqual(len(warned), 1)
            self.assertIsNone(window._process)
            window.close()

    def test_context_paste_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(tmp)])
            QApplication.clipboard().setMimeData(mime)
            window = MainWindow()
            window.destination_box._context_paste()
            self.assertEqual(window.destination_box.path(),
                             os.path.normpath(tmp))
            window.close()

    def test_log_capped(self):
        self.assertEqual(LogView().maximumBlockCount(), 20000)

    def test_context_menu_paste_enabled_for_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(tmp)])
            QApplication.clipboard().setMimeData(mime)
            window = MainWindow()
            menu = window.destination_box._build_path_context_menu()
            paste = [a for a in menu.actions()
                     if a.objectName() == "edit-paste"]
            self.assertEqual(len(paste), 1)
            self.assertTrue(paste[0].isEnabled())
            # Enabled is not enough: the action must be
            # reconnected to the folder-aware paste handler.
            paste[0].trigger()
            self.assertEqual(window.destination_box.path(), tmp)
            window.close()

    def test_long_path_normalizes_forward_slashes(self):
        from robodrop.main_window import _long_path
        self.assertEqual(_long_path("C:/very/long/path"),
                         r"\\?\C:\very\long\path")
        self.assertEqual(_long_path("//server/share/folder"),
                         r"\\?\UNC\server\share\folder")

    def test_drag_move_ignores_plain_text(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QDragMoveEvent
        window = MainWindow()
        mime = QMimeData()
        mime.setText("hello")
        event = QDragMoveEvent(QPoint(10, 10), Qt.CopyAction, mime,
                               Qt.LeftButton, Qt.NoModifier)
        window.source_box.dragMoveEvent(event)
        self.assertFalse(event.isAccepted())
        window.close()

    def test_preview_root_source_make_new_folder(self):
        window = MainWindow()
        window.source_box.set_path("D:\\")
        window.destination_box.set_path(r"E:\Backup")
        self.assertIn("uncheck", window.preview_label.text())
        window.make_new_folder.setChecked(False)
        self.assertEqual(window.preview_label.text(),
                         r"Will copy to:  E:\Backup")
        window.close()

    def test_output_encoding_is_str(self):
        from robodrop.main_window import _output_encoding
        self.assertIsInstance(_output_encoding(), str)


if __name__ == "__main__":
    unittest.main()
