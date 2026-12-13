"""Autostart via ``HKCU\\...\\Run``.

The registry is accessed through a tiny backend protocol so the logic is
testable without touching the real registry.
"""

from __future__ import annotations

import logging
import sys
from typing import Final, Protocol

log = logging.getLogger(__name__)

RUN_KEY: Final[str] = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME: Final[str] = "PomodoroTimer"
IS_WINDOWS: Final[bool] = sys.platform == "win32"


class RegistryBackend(Protocol):
    def read(self, name: str) -> str | None: ...

    def write(self, name: str, value: str) -> None: ...

    def delete(self, name: str) -> None: ...


class WinRegistry:
    """Thin ``winreg`` wrapper (imported lazily so tests run anywhere)."""

    def __init__(self) -> None:
        import winreg

        self._reg = winreg

    def read(self, name: str) -> str | None:
        try:
            with self._reg.OpenKey(self._reg.HKEY_CURRENT_USER, RUN_KEY) as key:
                value, _kind = self._reg.QueryValueEx(key, name)
                return str(value)
        except FileNotFoundError:
            return None
        except OSError as exc:
            log.warning("Cannot read %s: %s", RUN_KEY, exc)
            return None

    def write(self, name: str, value: str) -> None:
        with self._reg.CreateKeyEx(
            self._reg.HKEY_CURRENT_USER, RUN_KEY, 0, self._reg.KEY_SET_VALUE
        ) as key:
            self._reg.SetValueEx(key, name, 0, self._reg.REG_SZ, value)

    def delete(self, name: str) -> None:
        try:
            with self._reg.OpenKey(
                self._reg.HKEY_CURRENT_USER, RUN_KEY, 0, self._reg.KEY_SET_VALUE
            ) as key:
                self._reg.DeleteValue(key, name)
        except FileNotFoundError:
            pass


def launch_command() -> str:
    """The command Windows should run at login."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --headless'
    return f'"{sys.executable}" -m pomodoro --headless'


def _backend() -> RegistryBackend | None:
    if not IS_WINDOWS:
        return None
    try:
        return WinRegistry()
    except ImportError:  # pragma: no cover - only on non-Windows
        return None


def is_supported() -> bool:
    return IS_WINDOWS


def is_enabled(backend: RegistryBackend | None = None) -> bool:
    back = backend or _backend()
    if back is None:
        return False
    try:
        return back.read(VALUE_NAME) is not None
    except OSError:
        return False


def set_enabled(enabled: bool, backend: RegistryBackend | None = None) -> bool:
    """Create or remove the startup value. Returns ``True`` on success."""
    back = backend or _backend()
    if back is None:
        return False
    try:
        if enabled:
            back.write(VALUE_NAME, launch_command())
        else:
            back.delete(VALUE_NAME)
        return True
    except OSError as exc:
        log.warning("Cannot update the startup entry: %s", exc)
        return False
