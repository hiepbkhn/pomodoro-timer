"""Runtime-painted tray/window iconography.

The application ships no raster assets: the ring, the minutes text and the pause
glyph are all drawn with ``QPainter`` so they stay crisp at every DPI.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF

from pomodoro.engine import Phase, Status
from pomodoro.formatting import tray_minutes

COLOR_FOCUS = QColor("#E4572E")
COLOR_SHORT_BREAK = QColor("#2A9D8F")
COLOR_LONG_BREAK = QColor("#4361EE")
COLOR_IDLE = QColor("#8D99AE")
COLOR_TEXT = QColor("#1F2430")

#: Minimum icon size (px) before the minutes text is drawn at all.
MIN_SIZE_FOR_TEXT = 20
#: Phases shorter than this are too short to bother showing whole minutes.
MIN_DURATION_FOR_TEXT = 20 * 60
#: Pixmap variants embedded in each QIcon so Windows picks a crisp one per DPI.
ICON_SIZES = (16, 24, 32, 48)


def phase_color(phase: Phase) -> QColor:
    return {
        Phase.FOCUS: COLOR_FOCUS,
        Phase.SHORT_BREAK: COLOR_SHORT_BREAK,
        Phase.LONG_BREAK: COLOR_LONG_BREAK,
        Phase.IDLE: COLOR_IDLE,
    }[phase]


def render_pixmap(
    phase: Phase,
    status: Status,
    progress: float,
    minutes: int | None,
    size_px: int,
) -> QPixmap:
    """Paint one icon frame. ``progress`` is 0.0-1.0 of the phase elapsed."""
    size = max(8, int(size_px))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        stroke = max(1.5, size * 0.08)
        pad = stroke / 2 + max(1.0, size * 0.04)
        rect = QRectF(pad, pad, size - 2 * pad, size - 2 * pad)

        color = phase_color(phase)
        paused = status is Status.PAUSED
        ring_alpha = 110 if paused else 255

        base = QColor(color)
        base.setAlpha(ring_alpha // 4)
        painter.setPen(QPen(base, stroke))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)

        if phase is not Phase.IDLE and progress > 0:
            filled = QColor(color)
            filled.setAlpha(ring_alpha)
            pen = QPen(filled, stroke)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            span = int(-round(max(0.0, min(1.0, progress)) * 360 * 16))
            painter.drawArc(rect, 90 * 16, span)

        if paused:
            _draw_pause_glyph(painter, color, size)
        elif minutes is not None and size >= MIN_SIZE_FOR_TEXT:
            _draw_minutes(painter, color, size, minutes)
    finally:
        painter.end()
    return pixmap


def _draw_pause_glyph(painter: QPainter, color: QColor, size: int) -> None:
    bar_w = max(2.0, size * 0.13)
    bar_h = max(4.0, size * 0.34)
    gap = max(2.0, size * 0.10)
    top = (size - bar_h) / 2
    left = (size - (2 * bar_w + gap)) / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(QRectF(left, top, bar_w, bar_h), 1.0, 1.0)
    painter.drawRoundedRect(QRectF(left + bar_w + gap, top, bar_w, bar_h), 1.0, 1.0)


def _draw_minutes(painter: QPainter, color: QColor, size: int, minutes: int) -> None:
    font = QFont(painter.font())
    font.setPixelSize(max(7, int(size * 0.42)))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QPen(color))
    painter.drawText(
        QRectF(0, 0, size, size),
        Qt.AlignmentFlag.AlignCenter,
        str(minutes),
    )


class IconCache:
    """Caches rendered frames so the tray repaints at most a few times a second."""

    def __init__(self, max_entries: int = 32) -> None:
        self._cache: dict[tuple[object, ...], QIcon] = {}
        self._max = max_entries

    def icon_for(
        self,
        phase: Phase,
        status: Status,
        progress: float,
        remaining_s: float,
        duration_s: float,
        show_minutes: bool,
        style: str = "elapsed",
    ) -> QIcon:
        fraction = min(1.0, max(0.0, progress))
        shown = fraction if style != "remaining" else 1.0 - fraction
        minutes = None
        if show_minutes and duration_s >= MIN_DURATION_FOR_TEXT and phase is not Phase.IDLE:
            minutes = tray_minutes(remaining_s)

        key: tuple[object, ...] = (
            phase,
            status,
            round(shown, 2),
            minutes if status is not Status.PAUSED else None,
        )
        cached = self._cache.get(key)
        if cached is not None:
            return QIcon(cached)

        icon = QIcon()
        for size in ICON_SIZES:
            icon.addPixmap(
                render_pixmap(
                    phase,
                    status,
                    shown,
                    minutes if size >= MIN_SIZE_FOR_TEXT else None,
                    size,
                )
            )
        if len(self._cache) >= self._max:
            self._cache.clear()
        self._cache[key] = icon
        return QIcon(icon)

    def clear(self) -> None:
        self._cache.clear()


def media_icon(kind: str, color: QColor, size: int = 18) -> QIcon:
    """Draw a flat play / pause / skip glyph as a QIcon.

    Windows' native style returns an empty pixmap for some media standard
    icons, so these are painted explicitly.
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        unit = size / 18.0
        if kind == "pause":
            bar_w = 4.0 * unit
            bar_h = 12.0 * unit
            top = (size - bar_h) / 2
            left = (size - (2 * bar_w + 3 * unit)) / 2
            painter.drawRoundedRect(QRectF(left, top, bar_w, bar_h), unit, unit)
            painter.drawRoundedRect(QRectF(left + bar_w + 3 * unit, top, bar_w, bar_h), unit, unit)
        elif kind == "skip":
            bar_w = 3.0 * unit
            left = 3.0 * unit
            top = 3.0 * unit
            height = size - 6.0 * unit
            triangle = QPolygonF(
                [
                    QPointF(left, top),
                    QPointF(left + 8.0 * unit, size / 2),
                    QPointF(left, top + height),
                ]
            )
            painter.drawPolygon(triangle)
            painter.drawRoundedRect(QRectF(size - 5.0 * unit, top, bar_w, height), unit, unit)
        else:  # play
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(5.0 * unit, 3.0 * unit),
                        QPointF(size - 4.0 * unit, size / 2),
                        QPointF(5.0 * unit, size - 3.0 * unit),
                    ]
                )
            )
    finally:
        painter.end()
    return QIcon(pixmap)
