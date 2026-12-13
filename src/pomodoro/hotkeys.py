"""Global hotkeys and Windows power/session notifications.

Everything platform specific lives behind module-level helpers so the rest of
the app (and the tests) never touch ``ctypes`` directly.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from collections.abc import Callable
from ctypes import wintypes
from typing import Final

from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, pyqtSignal
from PyQt6.QtWidgets import QWidget

log = logging.getLogger(__name__)

IS_WINDOWS: Final[bool] = sys.platform == "win32"

WM_HOTKEY: Final[int] = 0x0312
WM_POWERBROADCAST: Final[int] = 0x0218
WM_WTSSESSION_CHANGE: Final[int] = 0x02B1
PBT_APMRESUMEAUTOMATIC: Final[int] = 0x0012
PBT_APMRESUMESUSPEND: Final[int] = 0x0007
WTS_SESSION_UNLOCK: Final[int] = 0x0008
NOTIFY_FOR_THIS_SESSION: Final[int] = 0

MOD_ALT: Final[int] = 0x0001
MOD_CONTROL: Final[int] = 0x0002

VK_SPACE: Final[int] = 0x20
VK_RIGHT: Final[int] = 0x27

TOGGLE_ID: Final[int] = 1
SKIP_ID: Final[int] = 2

HOTKEY_SPECS: Final[dict[str, tuple[int, int, int]]] = {
    "toggle": (TOGGLE_ID, MOD_CONTROL | MOD_ALT, VK_SPACE),
    "skip": (SKIP_ID, MOD_CONTROL | MOD_ALT, VK_RIGHT),
}


def _user32() -> object:
    return ctypes.windll.user32


def _wtsapi32() -> object:
    return ctypes.windll.wtsapi32


def register_hotkey(hwnd: int, hotkey_id: int, modifiers: int, vk: int) -> bool:
    return bool(_user32().RegisterHotKey(hwnd, hotkey_id, modifiers, vk))  # type: ignore[attr-defined]


def unregister_hotkey(hwnd: int, hotkey_id: int) -> None:
    try:
        _user32().UnregisterHotKey(hwnd, hotkey_id)  # type: ignore[attr-defined]
    except OSError:  # pragma: no cover
        pass


def register_session_notifications(hwnd: int) -> None:
    try:
        _wtsapi32().WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION)  # type: ignore[attr-defined]
    except OSError:  # pragma: no cover
        log.debug("Session notifications unavailable", exc_info=True)


def unregister_session_notifications(hwnd: int) -> None:
    try:
        _wtsapi32().WTSUnRegisterSessionNotification(hwnd)  # type: ignore[attr-defined]
    except OSError:  # pragma: no cover
        pass


class HotkeyFilter(QObject, QAbstractNativeEventFilter):
    """Receives ``WM_HOTKEY`` and power broadcasts from the Qt event loop."""

    toggled = pyqtSignal()  # type: ignore[call-arg]
    skipped = pyqtSignal()  # type: ignore[call-arg]
    resumed = pyqtSignal()  # type: ignore[call-arg]

    def __init__(self, host: QWidget, parent: QObject | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._host = host
        self._hwnd: int | None = None
        self._installed = False
        self.unavailable: set[str] = set()
        self._callbacks: dict[int, Callable[[], None]] = {
            TOGGLE_ID: self.toggled.emit,
            SKIP_ID: self.skipped.emit,
        }

    def install(self, enabled: bool = True) -> set[str]:
        """Register the hotkeys. Returns the names that could not be bound."""
        if not IS_WINDOWS:
            return set(HOTKEY_SPECS)
        if not enabled:
            return set(HOTKEY_SPECS)
        if self._installed:
            return self.unavailable
        self._hwnd = int(self._host.winId())
        for name, (hotkey_id, modifiers, vk) in HOTKEY_SPECS.items():
            if register_hotkey(self._hwnd, hotkey_id, modifiers, vk):
                log.debug("registered hotkey %s", name)
            else:
                self.unavailable.add(name)
                log.warning("Hotkey %s is already taken; disabling it", name)
        register_session_notifications(self._hwnd)
        self._installed = True
        return self.unavailable

    def uninstall(self) -> None:
        if not self._installed or self._hwnd is None:
            return
        for hotkey_id in self._callbacks:
            unregister_hotkey(self._hwnd, hotkey_id)
        unregister_session_notifications(self._hwnd)
        self._installed = False

    def nativeEventFilter(self, event_type, message):  # type: ignore[no-untyped-def]
        if not IS_WINDOWS or not self._installed:
            return False, 0
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError):  # pragma: no cover
            return False, 0

        if msg.message == WM_HOTKEY:
            callback = self._callbacks.get(int(msg.wParam))
            if callback is not None:
                callback()
                return True, 0
        elif msg.message == WM_POWERBROADCAST and int(msg.wParam) in (
            PBT_APMRESUMEAUTOMATIC,
            PBT_APMRESUMESUSPEND,
        ):
            log.info("Resumed from sleep")
            self.resumed.emit()
        elif msg.message == WM_WTSSESSION_CHANGE and int(msg.wParam) == WTS_SESSION_UNLOCK:
            log.info("Session unlocked")
            self.resumed.emit()
        return False, 0
