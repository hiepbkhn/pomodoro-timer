"""Phase-transition notifications: native toasts with a graceful fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Final

from PyQt6.QtCore import QObject, QPropertyAnimation, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtWidgets import QLabel, QSystemTrayIcon, QVBoxLayout, QWidget

from pomodoro.config import Config
from pomodoro.engine import Phase, Session
from pomodoro.formatting import format_clock

log = logging.getLogger(__name__)

TOAST_TIMEOUT_MS: Final[int] = 8_000
SIGNATURE: Final[str] = "Pomodoro timer"
_open_popups: list[QWidget] = []


class Event(Enum):
    FOCUS_DONE = "focus_done"
    BREAK_DONE = "break_done"
    LONG_BREAK_STARTED = "long_break_started"
    TRAY_RESTORE = "tray_restore"


def build_message(
    event: Event,
    *,
    config: Config | None = None,
    completed_focus: int = 0,
    next_session: Session | None = None,
) -> tuple[str, str]:
    """Return ``(title, body)``. Pure function so the copy is unit-testable."""
    cfg = config or Config()

    if event is Event.FOCUS_DONE:
        break_minutes = (
            cfg.long_break_min
            if completed_focus > 0 and completed_focus % cfg.long_break_interval == 0
            else cfg.short_break_min
        )
        long = break_minutes == cfg.long_break_min and break_minutes != cfg.short_break_min
        if next_session is not None and next_session.status.value == "running":
            started = format_clock(next_session.duration_s)
            label = next_session.phase.label
            return ("Focus session complete", f"{label} started - {started}.")
        if long:
            return (
                "Focus session complete",
                f"Take a {break_minutes}-minute long break - "
                f"{completed_focus} pomodoros done.",
            )
        return ("Focus session complete", f"Take a {break_minutes}-minute break.")

    if event is Event.BREAK_DONE:
        if next_session is not None and next_session.status.value == "running":
            return (
                "Break over",
                f"Focus started - {format_clock(next_session.duration_s)}. Let's go.",
            )
        return ("Break over", "Ready for the next focus session? Start when you like.")

    if event is Event.LONG_BREAK_STARTED:
        minutes = cfg.long_break_min
        return ("Long break started", f"{minutes}:00 - step away from the screen.")

    if event is Event.TRAY_RESTORE:
        return (SIGNATURE, "Running in the notification area. Right-click the icon for options.")

    return (SIGNATURE, "")


class Notifier(QObject):
    """Sends native toast notifications, falling back to an in-app popup."""

    def __init__(
        self,
        tray: QSystemTrayIcon | None,
        parent: QObject | None = None,
        popup_factory: Callable[[str, str], QWidget] | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._tray = tray
        self._popup_factory = popup_factory or (lambda title, body: ToastPopup(title, body))
        self._last_message: tuple[str, str] | None = None

    def notify(self, title: str, body: str) -> None:
        self._last_message = (title, body)
        if self._native(title, body):
            return
        log.debug("Falling back to popup notification: %s", title)
        self._show_popup(title, body)

    def _native(self, title: str, body: str) -> bool:
        tray = self._tray
        if tray is None or not tray.supportsMessages():
            return False
        if not tray.isVisible():
            return False
        tray.showMessage(
            title,
            body,
            QSystemTrayIcon.MessageIcon.Information,
            TOAST_TIMEOUT_MS,
        )
        return True

    def _show_popup(self, title: str, body: str) -> None:
        popup = self._popup_factory(title, body)
        _open_popups.append(popup)
        popup.show()


def _discard(popup: QWidget) -> None:
    try:
        _open_popups.remove(popup)
    except ValueError:
        pass


@dataclass(frozen=True)
class _ToastStyle:
    radius: float = 10.0
    margin: int = 18
    width: int = 320


class ToastPopup(QWidget):
    """Frameless bottom-right fallback used when toasts are unavailable."""

    def __init__(self, title: str, body: str, timeout_ms: int = TOAST_TIMEOUT_MS) -> None:
        super().__init__(None)  # type: ignore[arg-type]
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(SIGNATURE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        heading = QLabel(title, self)
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        message = QLabel(body, self)
        message.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(message)

        self.setFixedWidth(_ToastStyle.width)
        self.adjustSize()
        self._place()

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(150)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self.setWindowOpacity(0.0)

        QTimer.singleShot(timeout_ms, self.close)

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        margin = _ToastStyle.margin
        self.move(area.right() - self.width() - margin, area.bottom() - self.height() - margin)

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().showEvent(event)
        self._fade.start()

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(
            0.0,
            0.0,
            float(self.width()),
            float(self.height()),
            _ToastStyle.radius,
            _ToastStyle.radius,
        )
        painter.fillPath(path, QColor(32, 36, 48, 240))
        painter.setPen(QColor(255, 255, 255, 30))
        painter.drawPath(path)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.close()

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        _discard(self)
        super().closeEvent(event)


def transition_event(ended: Phase, next_session: Session) -> Event | None:
    """Map an ended phase plus the resulting session onto a notification event."""
    if ended is Phase.FOCUS:
        if next_session.phase is Phase.LONG_BREAK and next_session.status.value == "running":
            return Event.LONG_BREAK_STARTED
        return Event.FOCUS_DONE
    if ended in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
        return Event.BREAK_DONE
    return None
