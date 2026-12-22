"""RoboDrop main window: two drop boxes, checkboxes, log, Start/Cancel."""
import codecs
import html
import ctypes
import locale
import os
import re
import subprocess
import threading
from datetime import date

from PySide6.QtCore import (QEvent, QPoint, QProcess, QSettings,
                            Qt, Slot)
from PySide6.QtGui import (QColor, QFont, QIcon, QKeySequence,
                           QPainter, QPalette, QPen, QPixmap,
                           QPolygon)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout,
    QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
    QSizePolicy, QVBoxLayout,
    QWidget,
)

from . import __version__, core

BOX_STYLE = "QFrame#dropBox { background: #808080; border: 3px solid transparent; }"
BOX_DRAG_STYLE = "QFrame#dropBox { background: #909090; border: 3px solid #222222; }"
PATH_STYLE = ("QLineEdit { background: #b8b8b8; color: #000000; "
              "border: none; padding: 6px 10px; }")


def _drawn_icon(size=256):
    """The app icon, drawn in code: a yellow folder moving right,
    with motion lines behind it and a blue arrow under it.
    Drawn at the requested size (coordinates are for 256) so
    small icon sizes stay crisp instead of being downscaled."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 256, size / 256)
    painter.setPen(QPen(QColor("#d1d5db"), 2))
    painter.setBrush(QColor("#f3f4f6"))
    painter.drawRoundedRect(4, 4, 248, 248, 48, 48)

    painter.setPen(Qt.NoPen)
    # Motion lines
    painter.setBrush(QColor("#93c5fd"))
    for x, y, w in ((29, 95, 60), (19, 128, 75), (29, 161, 60)):
        painter.drawRoundedRect(x, y, w, 15, 7, 7)

    # Folder: darker tab behind the yellow body
    painter.setBrush(QColor("#f59e0b"))
    painter.drawRoundedRect(98, 75, 63, 38, 9, 9)
    painter.drawRect(98, 95, 63, 25)
    painter.setBrush(QColor("#fbbf24"))
    painter.drawRoundedRect(98, 100, 132, 87, 12, 12)
    painter.drawPolygon(QPolygon([
        QPoint(98, 187), QPoint(109, 117), QPoint(230, 117),
        QPoint(219, 187)]))

    # Blue arrow under the folder
    painter.setBrush(QColor("#2563eb"))
    painter.drawRoundedRect(119, 201, 68, 22, 11, 11)
    painter.drawPolygon(QPolygon([
        QPoint(168, 182), QPoint(210, 212), QPoint(168, 242)]))
    painter.end()
    return QIcon(pixmap)


def _long_path(path):
    """Long-path prefixed form, so existence checks work past
    the 260-character limit robocopy itself does not have."""
    # QUrl.toLocalFile() gives forward slashes ("C:/...",
    # "//server/..."); under the \\?\ prefix Win32 does no
    # slash conversion, so normalize to backslashes first.
    path = core.normalize_path(path)
    if path.startswith("//"):
        path = "\\\\" + path[2:].replace("/", "\\")
    if path[:4] in ("\\\\?\\", "\\\\.\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    if len(path) >= 3 and path[1] == ":" and path[2] in "\\/":
        return "\\\\?\\" + path
    return path


def _is_dir(path):
    return os.path.isdir(path) or os.path.isdir(_long_path(path))


def _is_file(path):
    return os.path.isfile(path) or os.path.isfile(_long_path(path))


def _exists(path):
    return os.path.exists(path) or os.path.exists(_long_path(path))


def _output_encoding():
    """Encoding robocopy writes redirected stdout in.

    On Windows that is the OEM codepage (cp437/cp850/...), not
    the ANSI codepage locale.getpreferredencoding() returns;
    decoding with ANSI garbles non-ASCII file names in the log.
    """
    candidates = []
    if os.name == "nt":
        try:
            cp = ctypes.windll.kernel32.GetOEMCP()
            if cp:
                candidates.append(f"cp{cp}")
        except Exception:
            pass
    candidates.append(locale.getpreferredencoding(False))
    candidates.append("utf-8")
    for encoding in candidates:
        if not encoding:
            continue
        try:
            codecs.lookup(encoding)
            return encoding
        except LookupError:
            continue
    return "utf-8"


def _folder_from_mime(mime):
    """The single local folder in drag/paste data, or None."""
    if not mime.hasUrls():
        return None
    urls = [u for u in mime.urls() if u.isLocalFile()]
    if len(urls) != 1:
        return None
    path = core.normalize_path(urls[0].toLocalFile())
    return path if _is_dir(path) else None


class DropBox(QFrame):
    """A big gray box: drop a folder, paste, or type a path."""

    def __init__(self, title, on_change, parent=None):
        super().__init__(parent)
        self.setObjectName("dropBox")
        self.setStyleSheet(BOX_STYLE)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._on_change = on_change

        self.label = QLabel(title, self)
        self.label.setAlignment(Qt.AlignCenter)
        # The label must never demand width from the layout: at the
        # scaled font size, "Destination" is wider than "Source",
        # and on Windows that made the Destination box wider than
        # the Source box, which then scaled its label up further.
        self.label.setSizePolicy(QSizePolicy.Ignored,
                                 QSizePolicy.Preferred)
        self.label.setMinimumWidth(0)
        self.label.setStyleSheet("color: #000000; background: transparent;")

        self._title = title
        self.path_edit = QLineEdit(self)
        self.path_edit.setPlaceholderText("Drop or paste a folder path")
        self.path_edit.setStyleSheet(PATH_STYLE)
        self.path_edit.setAcceptDrops(True)
        self.path_edit.textChanged.connect(lambda _t: self._on_change())
        self.path_edit.setContextMenuPolicy(Qt.CustomContextMenu)
        self.path_edit.customContextMenuRequested.connect(
            self._path_context_menu)

        self.browse_button = QPushButton("...", self)
        self.browse_button.setStyleSheet(
            "QPushButton { background: #b8b8b8; color: #000000; "
            "border: none; border-left: 1px solid #808080; "
            "padding: 6px 0; }"
            "QPushButton:hover { background: #a3a3a3; }"
            "QPushButton:pressed { background: #8f8f8f; }")
        self.browse_button.setFixedWidth(44)
        self.browse_button.setFixedHeight(
            self.path_edit.sizeHint().height())
        self.browse_button.setAcceptDrops(True)
        self.browse_button.clicked.connect(self._browse)

        # The label is centered in the whole box, with the path
        # field and its browse button overlaid along the bottom
        # edge. The button takes its width out of the field, so
        # the row keeps the length the field alone used to have.
        path_row = QHBoxLayout()
        path_row.setContentsMargins(0, 0, 0, 0)
        path_row.setSpacing(0)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_button)
        layout = QGridLayout(self)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(0)
        layout.addWidget(self.label, 0, 0)
        layout.addLayout(path_row, 0, 0, Qt.AlignBottom)
        self.path_edit.raise_()
        self.browse_button.raise_()
        self.setMinimumHeight(300)

        for widget in (self.label, self.path_edit,
                       self.browse_button):
            widget.installEventFilter(self)

    def _browse(self):
        start = self.path()
        if not start or not _is_dir(start):
            start = ""
        folder = QFileDialog.getExistingDirectory(
            self, f"Select {self._title} folder", start)
        if folder:
            self.set_path(folder)

    def path(self):
        normalized = core.normalize_path(self.path_edit.text())
        windows_absolute = bool(
            re.match(r"^[A-Za-z]:[\\/]|^\\\\", normalized))
        if normalized and not windows_absolute:
            # Typed relative and root-relative ("\Backup") paths
            # resolve against the working directory, which is
            # what robocopy would do. os.path.isabs() alone is
            # not the test: on Windows it calls "\Backup"
            # absolute even though it has no drive letter.
            normalized = core.normalize_path(os.path.abspath(normalized))
        return normalized

    def set_path(self, path):
        self.path_edit.setText(core.normalize_path(path))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Both labels use the same font as the rest of the window,
        # at the same size, scaled with the box. The divisor fits
        # the longer word, "Destination", so neither label overflows.
        size = max(28, min(110, self.width() // 9))
        font = QFont(self.font())
        font.setPixelSize(size)
        self.label.setFont(font)

    def _set_drag_highlight(self, on):
        self.setStyleSheet(BOX_DRAG_STYLE if on else BOX_STYLE)

    def handle_drop_mime(self, mime):
        folder = _folder_from_mime(mime)
        if folder is None:
            return False
        self.set_path(folder)
        return True

    def _context_paste(self):
        if not self.paste_from_clipboard():
            self.path_edit.paste()

    def _build_path_context_menu(self):
        menu = self.path_edit.createStandardContextMenu()
        menu.setAttribute(Qt.WA_DeleteOnClose)
        mime = QApplication.clipboard().mimeData()
        # Qt enables Paste from clipboard text alone; a folder
        # copied in Explorer has file URLs and no text, so
        # enable it ourselves when a folder is on the clipboard.
        can_paste = mime is not None and (
            _folder_from_mime(mime) is not None
            or bool(mime.text()))
        # Match Paste without its label, the one part that
        # could ever be translated. Qt sets no shortcut on
        # the standard menu actions; it appends the shortcut
        # text after a tab in the label and names the action
        # "edit-paste", so match on those.
        paste_keys = QKeySequence.keyBindings(QKeySequence.Paste)
        paste_text = QKeySequence(QKeySequence.Paste).toString(
            QKeySequence.NativeText)
        paste_suffix = f"\t{paste_text}" if paste_text else None
        for action in menu.actions():
            is_paste = (
                action.objectName() == "edit-paste"
                or any(sc in paste_keys
                       for sc in action.shortcuts())
                or (paste_suffix is not None
                    and action.text().endswith(paste_suffix)))
            if is_paste:
                action.setEnabled(can_paste)
                action.triggered.disconnect()
                action.triggered.connect(self._context_paste)
                break
        return menu

    def _path_context_menu(self, pos):
        menu = self._build_path_context_menu()
        menu.exec(self.path_edit.mapToGlobal(pos))

    def paste_from_clipboard(self):
        mime = QApplication.clipboard().mimeData()
        if mime is None:
            return False
        if self.handle_drop_mime(mime):
            return True
        if mime.hasText():
            text = core.clean_pasted_path(mime.text())
            if text:
                self.set_path(text)
                return True
        return False

    def dragEnterEvent(self, event):
        if _folder_from_mime(event.mimeData()) is not None:
            self._set_drag_highlight(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_highlight(False)
        super().dragLeaveEvent(event)

    def dragMoveEvent(self, event):
        if _folder_from_mime(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        self._set_drag_highlight(False)
        if self.handle_drop_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            if self.paste_from_clipboard():
                event.accept()
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        # Clicking the box puts the cursor in the path field, ready
        # for a paste.
        self.path_edit.setFocus()
        super().mousePressEvent(event)

    def eventFilter(self, watched, event):
        if watched is self.label and event.type() == QEvent.MouseButtonPress:
            self.path_edit.setFocus()
            return True
        if event.type() == QEvent.DragEnter:
            self.dragEnterEvent(event)
            return True
        if event.type() == QEvent.DragMove:
            self.dragMoveEvent(event)
            return True
        if event.type() == QEvent.DragLeave:
            self._set_drag_highlight(False)
            return True
        if event.type() == QEvent.Drop:
            self.dropEvent(event)
            return True
        if (watched is self.path_edit and event.type() == QEvent.KeyPress
                and event.matches(QKeySequence.Paste)):
            # Paste a folder copied in Explorer, or a quoted path.
            if self.paste_from_clipboard():
                return True
        return super().eventFilter(watched, event)


class LogView(QPlainTextEdit):
    """Read-only log that auto-scrolls, pausing when scrolled up."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        # Cap the log so a copy of hundreds of thousands of
        # files does not keep every line in memory.
        self.setMaximumBlockCount(20000)
        self.setPlaceholderText("Files being copied will appear here.")
        # Qt's Windows 11 style draws a text box with a strong
        # bottom underline, which shows as a white line under the
        # log in dark mode. A plain uniform border instead.
        border = self.palette().color(QPalette.Mid).name()
        self.setStyleSheet(
            f"QPlainTextEdit {{ border: 3px solid {border}; }}")
        self._follow = True
        self._appending = False
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

    def _on_scroll(self, value):
        if self._appending:
            # Scrollbar movement caused by appending (including
            # the 20,000-line cap evicting old blocks) is not
            # the user scrolling to the bottom.
            return
        bar = self.verticalScrollBar()
        self._follow = value >= bar.maximum() - 4

    def clear(self):
        # Reset follow explicitly: clearing when scrolled to
        # the very top emits no valueChanged (the value was
        # already 0), so _on_scroll would never re-enable it
        # and the next transfer would not auto-scroll.
        self._appending = True
        try:
            super().clear()
        finally:
            self._appending = False
        self._follow = True

    def append_line(self, line):
        follow = self._follow
        self._appending = True
        try:
            self.appendPlainText(line)
        finally:
            self._appending = False
        if follow:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())
            self._follow = True


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"RoboDrop {__version__}")
        self.setWindowIcon(_drawn_icon())
        self.setMinimumSize(900, 640)

        # Injectable for tests; the real run uses robocopy.exe.
        self.robocopy_program = "robocopy.exe"
        self.robocopy_args_prefix = []

        self._process = None
        self._cancelled = False
        self._move_running = False
        self._output_buffer = b""

        self.source_box = DropBox("Source", self._refresh_preview)
        self.destination_box = DropBox("Destination", self._refresh_preview)

        self.preview_label = QLabel("")
        # A long path here must not widen the window.
        self.preview_label.setSizePolicy(QSizePolicy.Ignored,
                                         QSizePolicy.Preferred)
        self.make_new_folder = QCheckBox("Make new folder?")
        self.make_new_folder.setChecked(True)
        self.move_checkbox = QCheckBox("Move?")
        self.make_new_folder.toggled.connect(lambda _c: self._refresh_preview())
        self.move_checkbox.toggled.connect(lambda _c: self._refresh_preview())

        # Filled with a link only when the startup update check
        # finds a newer version; empty otherwise.
        self.update_label = QLabel("")
        self.update_label.setOpenExternalLinks(True)
        self._update_thread = None
        self._update_checker = None

        self.start_button = QPushButton("Start")
        self.start_button.setMinimumWidth(220)
        self.start_button.clicked.connect(self._start)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel)

        self.status_label = QLabel("Ready")
        self.status_label.setSizePolicy(QSizePolicy.Ignored,
                                        QSizePolicy.Preferred)
        self.log = LogView()

        boxes = QHBoxLayout()
        boxes.setContentsMargins(4, 0, 1, 0)
        boxes.addWidget(self.source_box, 1)
        boxes.addWidget(self.destination_box, 1)

        # The checkboxes share the Start button's height and
        # vertical center, so the row reads as one line.
        row_height = self.start_button.sizeHint().height()
        self.make_new_folder.setFixedHeight(row_height)
        self.move_checkbox.setFixedHeight(row_height)
        controls = QHBoxLayout()
        controls.addWidget(self.make_new_folder, 0, Qt.AlignVCenter)
        controls.addWidget(self.move_checkbox, 0, Qt.AlignVCenter)
        controls.addStretch(1)
        controls.addWidget(self.update_label, 0, Qt.AlignVCenter)
        controls.addWidget(self.start_button, 0, Qt.AlignVCenter)

        # Same treatment as the checkbox row: the status text
        # shares the Cancel button's height and vertical center.
        self.status_label.setFixedHeight(
            self.cancel_button.sizeHint().height())
        self.status_label.setAlignment(
            Qt.AlignLeft | Qt.AlignVCenter)
        status_row = QHBoxLayout()
        status_row.setContentsMargins(3, 0, 0, 0)
        status_row.addWidget(self.status_label, 1, Qt.AlignVCenter)
        status_row.addWidget(self.cancel_button, 0, Qt.AlignVCenter)

        layout = QVBoxLayout()
        # Left margin is 20, not 24: the checkbox row sits at
        # 20 so its indicator (inset 4 inside the widget) lands
        # flush with the Source box edge at 24. The other rows
        # carry the difference as their own left margin.
        # Right margin is 23 for the mirror reason: the Start
        # and Cancel button borders sit a pixel inside their
        # widgets, so those rows run 1px wider and their
        # visible edges land flush with the Destination box
        # and log edges, which carry a 1px right margin.
        layout.setContentsMargins(20, 24, 23, 24)
        layout.setSpacing(16)
        layout.addLayout(boxes, 3)
        # The preview line belongs with the checkboxes under it,
        # so the gap between them is tighter than the rest.
        preview_controls = QVBoxLayout()
        preview_controls.setContentsMargins(0, 0, 0, 0)
        preview_controls.setSpacing(2)
        preview_row = QHBoxLayout()
        preview_row.setContentsMargins(4, 0, 1, 0)
        preview_row.addWidget(self.preview_label)
        preview_controls.addLayout(preview_row)
        preview_controls.addLayout(controls)
        layout.addLayout(preview_controls)
        layout.addLayout(status_row)
        log_row = QHBoxLayout()
        log_row.setContentsMargins(3, 0, 1, 0)
        log_row.addWidget(self.log)
        layout.addLayout(log_row, 2)

        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self._refresh_preview()

    # -- update check ------------------------------------------------
    def start_update_check(self) -> None:
        """Ask GitHub for the latest release, in the background, at
        most once a day. Called by the app entry point, not the
        constructor, so tests that build the window directly never
        trigger a network call. Notify only: nothing is downloaded
        or installed."""
        if self._update_thread is not None:
            return
        from .update_check import UpdateChecker, already_checked_today
        settings = QSettings("RoboDrop", "RoboDrop")
        self._update_check_date = date.today().isoformat()
        if already_checked_today(settings, self._update_check_date):
            return
        # A daemon thread, not a QThread child of the window:
        # closing during the fetch must not destroy a running
        # QThread (Qt aborts) or wait out the network timeout.
        # The result lands in a @Slot on the window, so Qt
        # queues it to the GUI thread and drops it if the
        # window is gone when it emits.
        checker = UpdateChecker()
        self._update_checker = checker
        checker.finished.connect(self._handle_update_result)
        self._update_thread = threading.Thread(
            target=checker.run, daemon=True)
        self._update_thread.start()

    @Slot(object)
    def _handle_update_result(self, result) -> None:
        from .update_check import mark_checked_today
        # Only a completed check counts for today; offline
        # or timed out means the next launch retries.
        if result:
            mark_checked_today(QSettings("RoboDrop", "RoboDrop"),
                               self._update_check_date)
        self._on_update_checked(result)
        if self._update_checker is not None:
            self._update_checker.deleteLater()
            self._update_checker = None

    def _on_update_checked(self, result) -> None:
        if not result:
            return
        from .update_check import is_newer
        version, url = result
        if is_newer(version, __version__):
            self.update_label.setText(
                f'<a href="{html.escape(url, quote=True)}">'
                f'Update available: RoboDrop '
                f'{html.escape(version)}</a>')

    # -- preview -----------------------------------------------------
    def _final_destination(self):
        return core.final_destination(
            self.source_box.path(), self.destination_box.path(),
            self.make_new_folder.isChecked())

    def _refresh_preview(self):
        source = self.source_box.path()
        destination = self.destination_box.path()
        verb = "move" if self.move_checkbox.isChecked() else "copy"
        if (source and destination and self.make_new_folder.isChecked()
                and not core.folder_name(source)):
            self.preview_label.setText(
                "Will " + verb + " to:  (uncheck \"Make new folder?\" - "
                "the source is a drive or network share root)")
        elif source and destination:
            self.preview_label.setText(
                f"Will {verb} to:  {self._final_destination()}")
        else:
            self.preview_label.setText(f"Will {verb} to:")

    # -- running -----------------------------------------------------
    def _set_running_ui(self, running):
        for widget in (self.source_box, self.destination_box,
                       self.make_new_folder, self.move_checkbox,
                       self.start_button):
            widget.setEnabled(not running)
        self.cancel_button.setEnabled(running)

    def _start(self):
        source = self.source_box.path()
        destination = self.destination_box.path()
        make_new = self.make_new_folder.isChecked()
        move = self.move_checkbox.isChecked()

        final, error = core.validate(source, destination, make_new)
        if error:
            QMessageBox.warning(self, "RoboDrop", error)
            return
        if not _is_dir(source):
            QMessageBox.warning(
                self, "RoboDrop",
                f"The source folder does not exist:\n{source}")
            return
        # Lexical validation cannot see through a symlink or
        # directory junction: a destination that resolves
        # inside the source must be blocked too. realpath
        # resolves the existing parent chain even when the
        # final folder does not exist yet.
        if core.is_same_or_inside(
                os.path.realpath(_long_path(final)),
                os.path.realpath(_long_path(source))):
            QMessageBox.warning(
                self, "RoboDrop",
                "The destination is the source folder or inside "
                f"it:\n{final}")
            return
        if _is_file(destination) or _is_file(final):
            bad = destination if _is_file(destination) else final
            QMessageBox.warning(
                self, "RoboDrop",
                f"The destination already exists as a file:\n{bad}")
            return
        drive = os.path.splitdrive(destination)[0]
        if (not _is_dir(destination) and drive
                and not _is_dir(drive + os.sep)):
            QMessageBox.warning(
                self, "RoboDrop",
                f"The destination drive does not exist:\n{drive}")
            return
        if core.should_prompt(make_new, _exists(final)):
            answer = QMessageBox.question(
                self, "RoboDrop",
                f"This folder already exists:\n{final}\n\n"
                f"{'Move' if move else 'Copy'} into it anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return

        command = core.build_command(source, final, move)
        self.log.clear()
        # list2cmdline quotes the way Windows does, trailing
        # backslashes doubled, so the logged command can be
        # copied into a terminal as-is.
        self.log.append_line(subprocess.list2cmdline(command))
        self.status_label.setText("Moving..." if move else "Copying...")
        self._cancelled = False
        self._move_running = move
        self._output_buffer = b""
        self._set_running_ui(True)

        process = QProcess(self)
        process.setProcessChannelMode(QProcess.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_output)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._process_error)
        self._process = process
        process.start(self.robocopy_program,
                      self.robocopy_args_prefix + command[1:])
        if not process.waitForStarted(5000):
            # False can mean timeout, not just failure: a slow
            # starting robocopy must not run untracked.
            process.readyReadStandardOutput.disconnect(self._read_output)
            process.finished.disconnect(self._finished)
            process.errorOccurred.disconnect(self._process_error)
            if process.state() != QProcess.NotRunning:
                process.kill()
                process.waitForFinished(1000)
            process.deleteLater()
            self._set_running_ui(False)
            self._process = None
            self.status_label.setText("Failed to start robocopy.")
            QMessageBox.critical(
                self, "RoboDrop",
                "Could not start robocopy.exe. It is part of Windows, "
                "so this should not happen on a normal install.")

    def _read_output(self):
        if self._process is None:
            return
        self._output_buffer += bytes(self._process.readAllStandardOutput())
        self._drain_output(final=False)

    def _drain_output(self, final):
        parts = re.split(rb"\r\n|\r|\n", self._output_buffer)
        if final:
            lines, self._output_buffer = parts, b""
        else:
            lines, self._output_buffer = parts[:-1], parts[-1]
        encoding = _output_encoding()
        for raw in lines:
            line = core.clean_log_line(raw.decode(encoding, errors="replace"))
            if line is None:
                continue
            self.log.append_line(line)
            stripped = line.strip()
            if stripped and not stripped.startswith(("Source", "Dest",
                    "Files", "Dirs", "Bytes", "Times", "Ended",
                    "Started", "Options")):
                self.status_label.setText(stripped[:140])

    def _finished(self, exit_code, exit_status):
        process = self._process
        try:
            if process is not None:
                self._output_buffer += bytes(
                    process.readAllStandardOutput())
            self._drain_output(final=True)
        finally:
            # Whatever the drain does, the UI must not wedge.
            self._set_running_ui(False)
            self._process = None
            if process is not None:
                process.deleteLater()
        if self._cancelled:
            self.status_label.setText("Cancelled.")
            self.log.append_line("Cancelled.")
            return
        if exit_status == QProcess.CrashExit:
            self.status_label.setText(
                "Failed. Robocopy crashed - see the log.")
            return
        _success, message = core.exit_status(exit_code, self._move_running)
        self.status_label.setText(message)

    def _process_error(self, error):
        # FailedToStart is reported in _start; a crash while running
        # still emits finished, which resets the UI.
        if error == QProcess.FailedToStart:
            return
        if self._process is not None and not self._cancelled:
            self.status_label.setText("Robocopy ran into a problem.")

    def _cancel(self):
        if self._process is not None:
            self._cancelled = True
            self.status_label.setText("Cancelling...")
            self.cancel_button.setEnabled(False)
            self._process.kill()

    def closeEvent(self, event):
        if self._process is not None:
            answer = QMessageBox.question(
                self, "RoboDrop",
                "A transfer is still running. Cancel it and close?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            # The transfer may have finished on its own while
            # the dialog was open; _finished() sets _process
            # to None, and there is nothing left to kill.
            if self._process is not None:
                self._cancelled = True
                self._process.kill()
                self._process.waitForFinished(3000)
        super().closeEvent(event)
