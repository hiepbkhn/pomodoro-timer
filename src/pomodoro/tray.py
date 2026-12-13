"""System tray controller: icon, tooltip, context menu, and recovery."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Session, Status
from pomodoro.formatting import format_clock, tray_minutes
from pomodoro.icon import IconCache

log = logging.getLogger(__name__)

TRAY_WATCHDOG_MS: Final[int] = 30_000
APP_TITLE: Final[str] = "Pomodoro"

#: Hints shown in the menu; the real bindings are global hotkeys (hotkeys.py).
HINT_TOGGLE: Final[str] = "Ctrl+Alt+Space"
HINT_SKIP: Final[str] = "Ctrl+Alt+Right"


@dataclass(frozen=True)
class TrayCallbacks:
    """Everything the tray needs from the rest of the application."""

    toggle_window: Callable[[], None]
    window_visible: Callable[[], bool]
    window_enabled: Callable[[], bool]
    open_settings: Callable[[], None]
    open_about: Callable[[], None]
    quit: Callable[[], None]
    today_summary: Callable[[], str]


class TrayController(QObject):
    """Owns the tray icon and its menu. Never computes time itself."""

    def __init__(
        self,
        engine: PomodoroEngine,
        config: Config,
        callbacks: TrayCallbacks,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._engine = engine
        self._config = config
        self._cb = callbacks
        self._icons = IconCache()
        self._last_tooltip = ""
        self._last_icon_key: tuple[object, ...] | None = None
        self._resume_apply: Callable[[], None] = lambda: None

        self.icon = QSystemTrayIcon(self)
        self._refresh(force=True)

        self.menu = QMenu()
        self._build_menu()
        self.icon.setContextMenu(self.menu)
        self.icon.setToolTip(self._tooltip(engine.session()))
        self.icon.activated.connect(self._on_activated)
        self.menu.aboutToShow.connect(self._sync_menu)

        engine.ticked.connect(self._on_ticked)
        engine.phase_changed.connect(self._on_phase_changed)
        engine.status_changed.connect(self._on_status_changed)

        self._watchdog = QTimer(self)
        self._watchdog.setInterval(TRAY_WATCHDOG_MS)
        self._watchdog.timeout.connect(self._ensure_visible)

    # -- public API --------------------------------------------------------

    def show(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("No system tray available on this desktop")
            return
        self.icon.show()
        self._watchdog.start()

    def set_config(self, config: Config) -> None:
        self._config = config
        self._icons.clear()
        self._refresh(force=True)

    def set_resume_offer(self, label: str | None, apply: Callable[[], None]) -> None:
        """Expose (or hide) the 'resume interrupted session' entry."""
        self._resume_apply = apply
        if label:
            self._resume_action.setText(label)
            self._resume_action.setVisible(True)
        else:
            self._resume_action.setVisible(False)

    def hide(self) -> None:
        self._watchdog.stop()
        self.icon.hide()

    # -- signal handlers ---------------------------------------------------

    def _on_ticked(self, session: Session) -> None:
        if self.menu.isVisible():
            self._sync_menu()
        self._refresh(session=session)

    def _on_phase_changed(self, _old: Phase, _new: Phase) -> None:
        self._refresh(force=True)
        self._sync_menu()

    def _on_status_changed(self, _status: Status) -> None:
        self._refresh(force=True)
        self._sync_menu()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._cb.toggle_window()

    # -- rendering ---------------------------------------------------------

    def _refresh(self, session: Session | None = None, force: bool = False) -> None:
        session = session or self._engine.session()
        tooltip = self._tooltip(session)
        if tooltip != self._last_tooltip:
            self.icon.setToolTip(tooltip)
            self._last_tooltip = tooltip

        show_minutes = self._config.show_tray_minutes and session.duration_s >= 20 * 60
        minutes = (
            tray_minutes(session.remaining_s)
            if show_minutes and session.phase is not Phase.IDLE
            else None
        )
        key: tuple[object, ...] = (
            session.phase,
            session.status,
            round(session.progress, 2),
            minutes,
            self._config.progress_style,
        )
        if force or key != self._last_icon_key:
            self.icon.setIcon(
                self._icons.icon_for(
                    session.phase,
                    session.status,
                    session.progress,
                    session.remaining_s,
                    session.duration_s,
                    show_minutes,
                    self._config.progress_style,
                )
            )
            self._last_icon_key = key

    def _tooltip(self, session: Session) -> str:
        if session.phase is Phase.IDLE:
            return f"{APP_TITLE} - Idle (ready)"
        clock = format_clock(session.remaining_s)
        if session.status is Status.PAUSED:
            return f"{APP_TITLE} - Paused ({clock}) - {session.phase.label}"
        if session.status is Status.STOPPED:
            return f"{APP_TITLE} - {session.phase.label} ready ({clock})"
        return f"{APP_TITLE} - {session.phase.label} {clock} remaining"

    # -- menu --------------------------------------------------------------

    def _build_menu(self) -> None:
        menu = self.menu

        self._header = QAction("Idle", menu)
        self._header.setEnabled(False)
        menu.addAction(self._header)
        menu.addSeparator()

        self._toggle_action = QAction("Start", menu)
        self._toggle_action.setShortcut(QKeySequence(HINT_TOGGLE))
        self._toggle_action.setShortcutVisibleInContextMenu(True)
        self._toggle_action.triggered.connect(lambda _checked=False: self._toggle())
        menu.addAction(self._toggle_action)

        self._skip_action = QAction("Skip phase", menu)
        self._skip_action.setShortcut(QKeySequence(HINT_SKIP))
        self._skip_action.triggered.connect(lambda: self._engine.skip())
        menu.addAction(self._skip_action)

        self._reset_action = QAction("Reset phase", menu)
        self._reset_action.triggered.connect(lambda: self._engine.reset())
        menu.addAction(self._reset_action)

        self._reset_cycle_action = QAction("Reset cycle", menu)
        self._reset_cycle_action.triggered.connect(lambda: self._engine.reset_cycle())
        menu.addAction(self._reset_cycle_action)

        self._resume_action = QAction("Resume interrupted session", menu)
        self._resume_action.setVisible(False)
        self._resume_action.triggered.connect(lambda: self._resume_apply())
        menu.addAction(self._resume_action)

        menu.addSeparator()

        self._window_action = QAction("Show timer window", menu)
        self._window_action.setCheckable(True)
        self._window_action.triggered.connect(lambda _checked: self._cb.toggle_window())
        menu.addAction(self._window_action)

        self._settings_action = QAction("Settings...", menu)
        self._settings_action.triggered.connect(lambda: self._cb.open_settings())
        menu.addAction(self._settings_action)

        menu.addSeparator()

        self._today_action = QAction("Today: no pomodoros yet", menu)
        self._today_action.setEnabled(False)
        menu.addAction(self._today_action)

        menu.addSeparator()

        self._about_action = QAction("About", menu)
        self._about_action.triggered.connect(lambda: self._cb.open_about())
        menu.addAction(self._about_action)

        self._exit_action = QAction("Exit", menu)
        self._exit_action.triggered.connect(lambda: self._cb.quit())
        menu.addAction(self._exit_action)

        self._sync_menu()

    def _toggle(self) -> None:
        """Start / pause / resume the engine depending on where it is."""
        session = self._engine.session()
        if session.status is Status.RUNNING:
            self._engine.pause()
        elif session.status is Status.PAUSED:
            self._engine.resume()
        elif session.phase is Phase.IDLE:
            self._engine.start(Phase.FOCUS)
        else:
            self._engine.start(session.phase)

    def _sync_menu(self) -> None:
        session = self._engine.session()
        phase = session.phase
        status = session.status

        if phase is Phase.IDLE:
            self._header.setText("Idle - ready")
            self._toggle_action.setText("Start")
        else:
            clock = format_clock(session.remaining_s)
            suffix = "remaining" if status is Status.RUNNING else "left"
            self._header.setText(f"{phase.label} - {clock} {suffix}")
            self._toggle_action.setText("Pause" if status is Status.RUNNING else "Resume")

        self._skip_action.setVisible(phase is not Phase.IDLE)
        self._reset_action.setVisible(phase is not Phase.IDLE)
        self._reset_cycle_action.setVisible(session.completed_focus > 0)
        self._window_action.setChecked(self._cb.window_visible())
        self._window_action.setEnabled(self._cb.window_enabled())
        self._today_action.setText(self._cb.today_summary())

    def refresh_menu(self) -> None:
        """Re-sync menu labels/enablement (used when the window is shown/hidden)."""
        self._sync_menu()

    def _ensure_visible(self) -> None:
        if not self.icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable():
            log.info("Re-showing tray icon (Explorer may have restarted)")
            self.icon.show()
