"""Application bootstrap: wires storage, engine, and presentation together."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Final

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon, QWidget

from pomodoro import __version__, autostart, paths
from pomodoro.about import AboutDialog
from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Session, Status, toggle
from pomodoro.formatting import format_clock
from pomodoro.hotkeys import HotkeyFilter
from pomodoro.icon import render_pixmap
from pomodoro.logging_setup import install_excepthook, install_logging
from pomodoro.notifications import Event, Notifier, build_message, transition_event
from pomodoro.settings_dialog import SettingsDialog
from pomodoro.single_instance import SingleInstance
from pomodoro.sound import play_chime
from pomodoro.stats import StatsStore
from pomodoro.storage import FileStore
from pomodoro.timer_window import TimerWindow
from pomodoro.tray import TrayCallbacks, TrayController

log = logging.getLogger(__name__)

STATE_FLUSH_MS: Final[int] = 30_000


class AppController(QObject):
    """Owns the long-lived objects and the quit flow."""

    def __init__(
        self,
        app: QApplication,
        headless: bool = False,
        single: SingleInstance | None = None,
    ) -> None:
        super().__init__()
        self._app = app
        self._headless = headless
        self._single = single

        self._settings_store = FileStore(paths.settings_path(), Config().to_dict())
        self._state_store = FileStore(paths.state_path())
        self._config = Config.from_dict(self._settings_store.load())
        self._engine = PomodoroEngine(self._config, parent=self)
        self._stats = StatsStore(parent=self)
        self._window: TimerWindow | None = None

        self._tray = TrayController(self._engine, self._config, self._callbacks(), parent=self)
        self._notifier = Notifier(self._tray.icon, parent=self)

        self._state_timer = QTimer(self)
        self._state_timer.setInterval(STATE_FLUSH_MS)
        self._state_timer.timeout.connect(self._save_state)

        self._engine.phase_changed.connect(lambda *_: self._save_state())
        self._engine.status_changed.connect(lambda *_: self._save_state())
        self._engine.phase_completed.connect(self._on_phase_completed)

        self._hotkey_host = QWidget()
        self._hotkey_host.setWindowTitle("Pomodoro Timer")
        self._hotkeys = HotkeyFilter(self._hotkey_host, parent=self)
        self._hotkeys.toggled.connect(lambda: toggle(self._engine))
        self._hotkeys.skipped.connect(lambda: self._engine.skip())
        self._hotkeys.resumed.connect(self._engine.recheck)
        if single is not None:
            single.activated.connect(self._on_second_instance)

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        self._offer_restore()
        self._tray.show()
        self._state_timer.start()
        self._hotkeys.install(self._config.hotkeys_enabled)
        if self._hotkeys.unavailable:
            log.info("unavailable hotkeys: %s", sorted(self._hotkeys.unavailable))
        self._app.installNativeEventFilter(self._hotkeys)

        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("Notification area unavailable; falling back to the window")
            self.show_window(force=True)
            QMessageBox.warning(
                None,
                "Pomodoro Timer",
                "The notification area is unavailable.\n\n"
                "The timer window is shown instead. Right-click it for options.",
            )

        if not (self._headless or self._config.start_minimized):
            title, body = build_message(Event.TRAY_RESTORE)
            self._notifier.notify(title, body)
        log.info("started (headless=%s, config=%s)", self._headless, self._config)

    def request_quit(self) -> None:
        self._save_state()
        self._save_window_position()
        self._save_settings()
        self._stats.flush()
        self._hotkeys.uninstall()
        self._app.removeNativeEventFilter(self._hotkeys)
        if self._single is not None:
            self._single.close()
        self._tray.hide()
        self._app.quit()

    # -- persistence -------------------------------------------------------

    def _save_settings(self) -> None:
        self._settings_store.save(self._config.to_dict())

    def _save_state(self) -> None:
        if self._engine.phase is Phase.IDLE:
            return
        self._state_store.save(self._engine.snapshot())

    def _offer_restore(self) -> None:
        data = self._state_store.load()
        if not data:
            return
        if not self._engine.restore(data):
            return
        if self._engine.status is Status.PAUSED and self._engine.remaining_s() > 0:
            label = f"Resume interrupted session ({format_clock(self._engine.remaining_s())})"
            self._tray.set_resume_offer(label, self._engine.resume)

    # -- callbacks ---------------------------------------------------------

    def _callbacks(self) -> TrayCallbacks:
        return TrayCallbacks(
            toggle_window=self.toggle_window,
            window_visible=self.window_visible,
            window_enabled=lambda: self._config.timer_window_enabled and not self._headless,
            open_settings=self.open_settings,
            open_about=self.open_about,
            quit=self.request_quit,
            today_summary=self.today_summary,
        )

    # -- timer window ------------------------------------------------------

    def _ensure_window(self) -> TimerWindow:
        if self._window is None:
            self._window = TimerWindow(self._engine, self._config)
            self._window.visibility_changed.connect(self._on_window_visibility)
            self._window.position_changed.connect(self._on_window_moved)
        return self._window

    def toggle_window(self) -> None:
        if self._headless or not self._config.timer_window_enabled:
            return
        window = self._ensure_window()
        if window.isVisible():
            window.hide()
        else:
            window.show()
            window.raise_()
            window.activateWindow()

    def show_window(self, force: bool = False) -> None:
        if self._headless or not (self._config.timer_window_enabled or force):
            return
        window = self._ensure_window()
        window.show()
        window.raise_()

    def window_visible(self) -> bool:
        return self._window is not None and self._window.isVisible()

    def _on_second_instance(self) -> None:
        log.info("Second instance launched; surfacing")
        if self._config.timer_window_enabled and not self._headless:
            self.show_window()
        else:
            self._notifier.notify(
                "Pomodoro timer", "Already running in the notification area."
            )

    def _on_window_visibility(self, _visible: bool) -> None:
        self._tray.refresh_menu()

    def _on_window_moved(self, position: object) -> None:
        point = position
        if hasattr(point, "x"):
            self._config = self._config.replace_validated(
                window_pos=(int(point.x()), int(point.y()))  # type: ignore[attr-defined]
            )
            self._save_settings()

    def _save_window_position(self) -> None:
        if self._window is not None and self._window.isVisible():
            self._on_window_moved(self._window.pos())

    def _sync_window(self, previous: Config) -> None:
        if not self._config.timer_window_enabled:
            if self._window is not None:
                self._window.hide()
            return
        if self._window is None:
            return
        if (
            self._config.show_in_taskbar != previous.show_in_taskbar
            or self._config.timer_window_always_on_top != previous.timer_window_always_on_top
        ):
            self._window.set_config(self._config)
        self._tray.refresh_menu()

    def open_settings(self) -> None:
        supported = autostart.is_supported()
        dialog = SettingsDialog(
            self._config,
            on_apply=self.apply_config,
            test_notification=self.test_notification,
            test_sound=self.test_sound,
            current_phase=self._engine.phase,
            autostart_get=autostart.is_enabled if supported else None,
            autostart_set=lambda value: autostart.set_enabled(value),
        )
        dialog.exec()
        dialog.deleteLater()

    def open_about(self) -> None:
        AboutDialog().exec()

    def today_summary(self) -> str:
        return self._stats.summary_line()

    # -- configuration -----------------------------------------------------

    def apply_config(self, config: Config) -> None:
        previous = self._config
        self._config = config
        self._engine.apply_config(config)
        self._tray.set_config(config)
        self._save_settings()
        self._sync_window(previous)

    # -- notifications -----------------------------------------------------

    def _on_phase_completed(self, ended: Session) -> None:
        """Notify + chime + count, after the tray has redrawn the new phase."""
        if ended.phase is Phase.FOCUS:
            self._stats.add_focus(ended.duration_s)
        elif ended.phase in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            self._stats.add_break(ended.duration_s)

        current = self._engine.session()
        event = transition_event(ended.phase, current)
        if event is not None and self._config.notifications_enabled:
            title, body = build_message(
                event,
                config=self._config,
                completed_focus=self._engine.completed_focus,
                next_session=current,
            )
            self._notifier.notify(title, body)

        play_chime(self._config.sound_enabled)

    def test_notification(self) -> None:
        title, body = build_message(Event.TRAY_RESTORE)
        self._notifier.notify(title, body)

    def test_sound(self) -> None:
        play_chime(True)

    # -- engine glue -------------------------------------------------------

    def on_session_changed(self, session: Session) -> None:
        self._save_state()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pomodoro", description="Tray Pomodoro timer")
    parser.add_argument("--headless", action="store_true", help="tray only, no timer window")
    parser.add_argument("--debug", action="store_true", help="enable verbose logging")
    parser.add_argument("--version", action="version", version=f"pomodoro {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.debug:
        os.environ["POMODORO_DEBUG"] = "1"

    install_logging()
    install_excepthook()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Pomodoro Timer")
    app.setOrganizationName("PomodoroTimer")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(render_pixmap(Phase.FOCUS, Status.RUNNING, 0.35, 25, 64)))

    single = SingleInstance()
    if not single.try_start():
        log.info("exiting: another instance owns the timer")
        return 0

    controller = AppController(app, headless=args.headless, single=single)
    controller.start()
    return app.exec()
