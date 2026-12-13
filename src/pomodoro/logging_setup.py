"""Logging configuration and a GUI-safe uncaught-exception hook."""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import types

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

from pomodoro import paths

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
_configured = False
_hook_installed = False
_dialog_shown = False
_error_box: QMessageBox | None = None


def install_logging() -> logging.Logger:
    """Configure the root logger once and return the application logger."""
    global _configured
    root = logging.getLogger()
    if not _configured:
        level = logging.DEBUG if os.environ.get("POMODORO_DEBUG") == "1" else logging.INFO
        root.setLevel(level)

        handler = logging.handlers.RotatingFileHandler(
            paths.log_dir() / "app.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter(_FORMAT))
        root.addHandler(handler)

        # Under pythonw.exe (or a windowed PyInstaller build) stderr is not available.
        if sys.stderr is not None and sys.stderr.isatty():
            stream = logging.StreamHandler(sys.stderr)
            stream.setFormatter(logging.Formatter(_FORMAT))
            root.addHandler(stream)

        _configured = True

    log = logging.getLogger("pomodoro")
    log.info("Pomodoro Timer starting (data=%s)", paths.data_dir())
    return log


def install_excepthook() -> None:
    """Log uncaught exceptions and explain once where to find details."""
    global _hook_installed
    if _hook_installed:
        return
    _hook_installed = True
    previous = sys.excepthook

    def hook(
        exc_type: type[BaseException],
        exc: BaseException,
        tb: types.TracebackType | None,
    ) -> None:
        global _dialog_shown
        logging.getLogger("pomodoro").exception("Unhandled exception", exc_info=(exc_type, exc, tb))
        if not _dialog_shown:
            _dialog_shown = True
            _show_error_dialog(exc)
        if exc_type is KeyboardInterrupt:
            previous(exc_type, exc, tb)

    sys.excepthook = hook


def _show_error_dialog(exc: BaseException) -> None:
    """Best-effort, non-blocking error dialog.

    ``QMessageBox.critical()`` would spin a nested event loop, which deadlocks
    any caller that is already inside one. ``open()`` keeps the app responsive
    and never blocks the reporting path.
    """
    global _error_box
    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox

        if QApplication.instance() is None:
            return
        box = QMessageBox(
            QMessageBox.Icon.Critical,
            "Pomodoro Timer",
            f"An unexpected error occurred:\n\n{exc}\n\nDetails were written to\n"
            f"{paths.log_dir() / 'app.log'}",
        )
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        _error_box = box
        box.open()
    except Exception:  # pragma: no cover - never fail while reporting failure
        logging.getLogger("pomodoro").debug("Could not show error dialog", exc_info=True)
