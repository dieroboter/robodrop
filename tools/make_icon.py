"""Generate src/robodrop/icon.png and icon.ico from the app icon.

The drawing lives in robodrop.main_window._drawn_icon so the window
icon, the portable launcher, and the installer all use the same
image. The .ico is a PNG-in-ICO container, which Windows accepts.
Run from the repo root:  python tools\\make_icon.py
"""
import os
import struct
import sys

# Forced, not setdefault: a preset "windows" platform
# on a HiDPI screen would scale the pixmaps by DPR.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from robodrop.main_window import _drawn_icon


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - needed for painting
    image = _drawn_icon().pixmap(256, 256).toImage()

    out_dir = os.path.join(os.path.dirname(__file__), "..", "src", "robodrop")
    png_path = os.path.normpath(os.path.join(out_dir, "icon.png"))
    ico_path = os.path.normpath(os.path.join(out_dir, "icon.ico"))
    if not image.save(png_path, "PNG"):
        print("failed to write", png_path)
        return 1

    # A full size set, each drawn at its own size. A lone 256px
    # entry makes Windows downscale it for the Start menu and
    # search, which looks pixelated.
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    pngs = []
    for size in sizes:
        img = _drawn_icon(size).pixmap(size, size).toImage()
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        img.save(buffer, "PNG")
        pngs.append(bytes(buffer.data()))
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries = b""
    for size, png in zip(sizes, pngs):
        entries += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
            len(png), offset)
        offset += len(png)
    with open(ico_path, "wb") as f:
        f.write(header + entries + b"".join(pngs))
    print("wrote", png_path)
    print("wrote", ico_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
