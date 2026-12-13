"""Filesystem locations for user data.

All application data lives under ``%APPDATA%\\PomodoroTimer``. Tests and portable
installs can redirect it with the ``POMODORO_DATA_DIR`` environment variable.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from pomodoro import __version__

APP_DIR_NAME = "PomodoroTimer"
DATA_DIR_ENV = "POMODORO_DATA_DIR"

log = logging.getLogger(__name__)

_DATA_DIR: Path | None = None


def _fallback_dir() -> Path:
    """A writable location used when ``%APPDATA%`` is unavailable."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return Path.cwd() / "data"


def _ensure(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def data_dir() -> Path:
    """Return the application data directory, creating it if needed."""
    global _DATA_DIR
    if _DATA_DIR is not None:
        return _DATA_DIR

    override = os.environ.get(DATA_DIR_ENV)
    if override:
        candidate = Path(override).expanduser()
    else:
        appdata = os.environ.get("APPDATA")
        candidate = Path(appdata) / APP_DIR_NAME if appdata else _fallback_dir()

    try:
        resolved = _ensure(candidate)
    except OSError as exc:  # pragma: no cover - hard to provoke in tests
        resolved = _fallback_dir()
        log.warning("Cannot use %s (%s); falling back to %s", candidate, exc, resolved)
        resolved = _ensure(resolved)

    _DATA_DIR = resolved
    return resolved


def reset_cache() -> None:
    """Forget the cached data directory (used by tests)."""
    global _DATA_DIR
    _DATA_DIR = None


def settings_path() -> Path:
    return data_dir() / "settings.json"


def state_path() -> Path:
    return data_dir() / "state.json"


def stats_path() -> Path:
    return data_dir() / "stats.json"


def log_dir() -> Path:
    return _ensure(data_dir() / "logs")


def sound_dir() -> Path:
    return _ensure(data_dir() / "sounds")


def chime_path() -> Path:
    return sound_dir() / "chime.wav"


def data_folder_hint() -> str:
    """Human-readable description of the data folder for the About dialog."""
    return f"{data_dir()} (v{__version__})"
