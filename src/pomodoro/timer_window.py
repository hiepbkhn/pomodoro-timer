"""Optional compact window showing the countdown, draggable anywhere."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QKeyEvent,
    QPainter,
    QPainterPath,
)
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Session, Status, toggle
from pomodoro.formatting import format_clock
from pomodoro.icon import media_icon, phase_color

log = logging.getLogger(__name__)

WINDOW_SIZE = QSize(280, 140)
WINDOW_MARGIN = 24
POSITION_SAVE_MS = 2_000
CORNER_RADIUS = 12.0
PROGRESS_HEIGHT = 3.0


class TimerWindow(QWidget):
    """Frameless, always-on-top countdown window."""

    visibility_changed = pyqtSignal(bool)  # type: ignore[call-arg]
    position_changed = pyqtSignal(object)  # type: ignore[call-arg]

    def __init__(
        self,
        engine: PomodoroEngine,
        config: Config,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._engine = engine
        self._config = config
        self._progress = 0.0
        self._drag_offset: QPoint | None = None
        self._accent = phase_color(engine.phase)

        self.setWindowTitle("Pomodoro Timer")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(WINDOW_SIZE)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._apply_window_flags()
        self._build_ui()
        self._refresh(engine.session())
        self._restore_position()

        engine.ticked.connect(self._refresh)
        engine.phase_changed.connect(lambda *_: self._refresh(self._engine.session()))
        engine.status_changed.connect(lambda *_: self._refresh(self._engine.session()))

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(POSITION_SAVE_MS)
        self._save_timer.timeout.connect(self._emit_position)

    # -- construction ------------------------------------------------------

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint
        if self._config.show_in_taskbar:
            flags |= Qt.WindowType.Window
        else:
            flags |= Qt.WindowType.Tool
        if self._config.timer_window_always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 10, 12, 14)
        outer.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(6)
        self._phase_label = QLabel("FOCUS", self)
        phase_font = self._phase_label.font()
        phase_font.setPixelSize(11)
        phase_font.setBold(True)
        phase_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        self._phase_label.setFont(phase_font)
        header.addWidget(self._phase_label)
        header.addStretch(1)

        self._close_button = QToolButton(self)
        self._close_button.setIcon(
            self._standard_icon(QStyle.StandardPixmap.SP_TitleBarCloseButton)
        )
        self._close_button.setAutoRaise(True)
        self._close_button.setIconSize(QSize(12, 12))
        self._close_button.setToolTip("Hide window (the timer keeps running)")
        self._close_button.setAccessibleName("Hide window")
        self._close_button.clicked.connect(self.hide)
        header.addWidget(self._close_button)
        outer.addLayout(header)

        self._time_label = QLabel("25:00", self)
        time_font = QFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        time_font.setPixelSize(42)
        time_font.setBold(True)
        self._time_label.setFont(time_font)
        self._time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._time_label.setAccessibleName("Time remaining")
        outer.addWidget(self._time_label, 1)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        controls.addStretch(1)
        self._toggle_button = self._tool_button("Start or pause", self._on_toggle)
        self._skip_button = self._tool_button("Skip phase", self._engine.skip)
        controls.addWidget(self._toggle_button)
        controls.addWidget(self._skip_button)
        controls.addStretch(1)
        outer.addLayout(controls)

    def _tool_button(self, tooltip: str, slot: Callable[[], None]) -> QToolButton:
        button = QToolButton(self)
        button.setAutoRaise(True)
        button.setIconSize(QSize(18, 18))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(lambda *_: slot())
        return button

    def _standard_icon(self, pixmap: QStyle.StandardPixmap):  # type: ignore[no-untyped-def]
        style = self.style()
        if style is None:  # pragma: no cover - only without a QApplication
            raise RuntimeError("No Qt style available")
        return style.standardIcon(pixmap)

    # -- rendering ---------------------------------------------------------

    def _refresh(self, session: Session) -> None:
        self._accent = phase_color(session.phase)
        self._progress = session.progress
        self._time_label.setText(format_clock(session.remaining_s))
        self._phase_label.setText(session.phase.label.upper())
        self._phase_label.setStyleSheet(f"color: {self._accent.name()};")

        running = session.status is Status.RUNNING
        control = self._accent if session.phase is not Phase.IDLE else QColor("#8D99AE")
        self._toggle_button.setIcon(media_icon("pause" if running else "play", control))
        self._skip_button.setIcon(media_icon("skip", control))
        self._toggle_button.setToolTip("Pause" if running else "Start")
        self._skip_button.setEnabled(session.phase is not Phase.IDLE)
        self.update()

    def _control_color(self) -> QColor:
        return self._accent

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRect(0, 0, self.width(), self.height())

        path = QPainterPath()
        path.addRoundedRect(
            0.0, 0.0, float(rect.width()), float(rect.height()), CORNER_RADIUS, CORNER_RADIUS
        )
        palette = self.palette()
        background = QColor(palette.window().color())
        background.setAlpha(245)
        painter.fillPath(path, background)
        painter.setPen(QColor(255, 255, 255, 26))
        painter.drawPath(path)

        track_y = self.height() - PROGRESS_HEIGHT - 6
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(128, 128, 128, 60))
        painter.drawRoundedRect(
            QRect(16, int(track_y), self.width() - 32, int(PROGRESS_HEIGHT)),
            PROGRESS_HEIGHT / 2,
            PROGRESS_HEIGHT / 2,
        )
        fill_width = int((self.width() - 32) * max(0.0, min(1.0, self._progress)))
        if fill_width > 0:
            painter.setBrush(self._accent)
            painter.drawRoundedRect(
                QRect(16, int(track_y), fill_width, int(PROGRESS_HEIGHT)),
                PROGRESS_HEIGHT / 2,
                PROGRESS_HEIGHT / 2,
            )

    # -- interaction -------------------------------------------------------

    def _on_toggle(self) -> None:
        toggle(self._engine)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() is Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            self._save_timer.start()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().showEvent(event)
        self._engine.recheck()
        self.visibility_changed.emit(True)

    def hideEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._save_timer.stop()
        self._emit_position()
        super().hideEvent(event)
        self.visibility_changed.emit(False)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        event.ignore()
        self.hide()

    def _emit_position(self) -> None:
        self.position_changed.emit(self.pos())

    # -- geometry ----------------------------------------------------------

    def _restore_position(self) -> None:
        wanted = self._config.window_pos
        if wanted is not None:
            candidate = QRect(QPoint(wanted[0], wanted[1]), WINDOW_SIZE)
            if self._on_some_screen(candidate):
                self.move(candidate.topLeft())
                return
        self.move(self._default_position())

    def _default_position(self) -> QPoint:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QPoint(WINDOW_MARGIN, WINDOW_MARGIN)
        area = screen.availableGeometry()
        return QPoint(
            area.right() - WINDOW_SIZE.width() - WINDOW_MARGIN,
            area.bottom() - WINDOW_SIZE.height() - WINDOW_MARGIN,
        )

    def _on_some_screen(self, rect: QRect) -> bool:
        return any(
            screen.availableGeometry().intersects(rect) for screen in QGuiApplication.screens()
        )

    def current_position(self) -> tuple[int, int]:
        return (self.pos().x(), self.pos().y())

    # -- configuration -----------------------------------------------------

    def set_config(self, config: Config) -> None:
        self._config = config
        was_visible = self.isVisible()
        self._apply_window_flags()
        if was_visible:
            self.show()
            self.raise_()
