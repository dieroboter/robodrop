"""Generate src/robodrop/icon.png and icon.ico (two gray boxes).

Drawn with PySide6 so the only dependency is the one the app already
needs. The .ico is a PNG-in-ICO container, which Windows accepts.
Run from the repo root:  python tools\\make_icon.py
"""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtCore import Qt


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - needed for QImage paint
    size = 256
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#808080"))
    painter.drawRect(16, 48, 104, 160)
    painter.drawRect(136, 48, 104, 160)
    painter.end()

    out_dir = os.path.join(os.path.dirname(__file__), "..", "src", "robodrop")
    png_path = os.path.normpath(os.path.join(out_dir, "icon.png"))
    ico_path = os.path.normpath(os.path.join(out_dir, "icon.ico"))
    if not image.save(png_path, "PNG"):
        print("failed to write", png_path)
        return 1

    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    png = bytes(buffer.data())
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32,
                        len(png), len(header) + 16)
    with open(ico_path, "wb") as f:
        f.write(header + entry + png)
    print("wrote", png_path)
    print("wrote", ico_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
