"""Application bootstrap: wires storage, engine, and presentation together."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Final

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox

from pomodoro import __version__, paths
from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Session, Status
from pomodoro.formatting import format_clock
from pomodoro.icon import render_pixmap
from pomodoro.logging_setup import install_excepthook, install_logging
from pomodoro.storage import FileStore
from pomodoro.tray import TrayCallbacks, TrayController

log = logging.getLogger(__name__)

STATE_FLUSH_MS: Final[int] = 30_000


class AppController(QObject):
    """Owns the long-lived objects and the quit flow."""

    def __init__(self, app: QApplication, headless: bool = False) -> None:
        super().__init__()
        self._app = app
        self._headless = headless

        self._settings_store = FileStore(paths.settings_path(), Config().to_dict())
        self._state_store = FileStore(paths.state_path())
        self._config = Config.from_dict(self._settings_store.load())
        self._engine = PomodoroEngine(self._config, parent=self)

        self._tray = TrayController(self._engine, self._config, self._callbacks(), parent=self)

        self._state_timer = QTimer(self)
        self._state_timer.setInterval(STATE_FLUSH_MS)
        self._state_timer.timeout.connect(self._save_state)

        self._engine.phase_changed.connect(lambda *_: self._save_state())
        self._engine.status_changed.connect(lambda *_: self._save_state())

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        self._offer_restore()
        self._tray.show()
        self._state_timer.start()
        log.info("started (headless=%s, config=%s)", self._headless, self._config)

    def request_quit(self) -> None:
        self._save_state()
        self._save_settings()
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
            open_settings=self.open_settings,
            open_about=self.open_about,
            quit=self.request_quit,
            today_summary=self.today_summary,
        )

    def toggle_window(self) -> None:
        log.debug("toggle_window requested")

    def window_visible(self) -> bool:
        return False

    def open_settings(self) -> None:
        log.debug("open_settings requested")

    def open_about(self) -> None:
        QMessageBox.about(
            None,
            "About Pomodoro Timer",
            f"<b>Pomodoro Timer</b> {__version__}<br>"
            f"Data folder: <code>{paths.data_dir()}</code>",
        )

    def today_summary(self) -> str:
        return "Today: no pomodoros yet"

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

    controller = AppController(app, headless=args.headless)
    controller.start()
    return app.exec()
