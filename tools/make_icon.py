"""Generate assets/pomodoro.ico (multi-resolution) and assets/icon.png.

Run with the project virtualenv:

    python tools/make_icon.py

The ICO embeds PNG payloads (supported since Windows Vista), so no image
library is needed beyond Qt itself.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QBuffer, QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)
FOCUS = QColor("#E4572E")
SHORT = QColor("#2A9D8F")


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        pad = size * 0.06
        circle = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(FOCUS)
        painter.drawEllipse(circle)

        stroke = max(1.5, size * 0.075)
        ring = circle.adjusted(stroke, stroke, -stroke, -stroke)
        track = QColor(255, 255, 255, 70)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(track, stroke))
        painter.drawEllipse(ring)

        pen = QPen(QColor("#FFFFFF"), stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawArc(ring, 90 * 16, int(-0.72 * 360 * 16))

        # Small stem/leaf accent so the glyph reads as a tomato at 16 px.
        stem_w = max(2.0, size * 0.09)
        painter.setPen(QPen(SHORT, stem_w, cap=Qt.PenCapStyle.RoundCap))
        painter.drawLine(
            QRectF(size * 0.5, size * 0.14, 0.0, size * 0.14).topLeft(),
            QRectF(size * 0.5, size * 0.26, 0.0, 0.0).topLeft(),
        )
    finally:
        painter.end()
    return image


def png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    data: QByteArray = buffer.data()
    buffer.close()
    return bytes(data)


def write_ico(images: list[tuple[int, bytes]], path: Path) -> None:
    header = struct.pack("<HHH", 0, 1, len(images))
    entries = b""
    payload = b""
    offset = 6 + 16 * len(images)
    for size, png in images:
        dimension = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        payload += png
    path.write_bytes(header + entries + payload)


def main() -> int:
    app = QGuiApplication([])  # noqa: F841 - required for font/text rendering
    ASSETS.mkdir(parents=True, exist_ok=True)

    images = [(size, png_bytes(draw(size))) for size in SIZES]
    write_ico(images, ASSETS / "pomodoro.ico")

    largest = draw(256)
    assert largest.save(str(ASSETS / "icon.png"), "PNG")
    print(f"wrote {ASSETS / 'pomodoro.ico'} ({len(SIZES)} sizes)")
    print(f"wrote {ASSETS / 'icon.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
