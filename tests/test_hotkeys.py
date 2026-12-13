from __future__ import annotations

import pytest

from pomodoro import hotkeys
from pomodoro.hotkeys import HOTKEY_SPECS, HotkeyFilter


@pytest.fixture()
def filter_(qapp, monkeypatch):  # type: ignore[no-untyped-def]
    from PyQt6.QtWidgets import QWidget

    registered: list[tuple[int, int, int, int]] = []
    unregistered: list[tuple[int, int]] = []
    sessions: list[int] = []

    monkeypatch.setattr(hotkeys, "IS_WINDOWS", True)
    monkeypatch.setattr(
        hotkeys,
        "register_hotkey",
        lambda hwnd, hid, mods, vk: registered.append((hwnd, hid, mods, vk)) or True,
    )
    monkeypatch.setattr(
        hotkeys, "unregister_hotkey", lambda hwnd, hid: unregistered.append((hwnd, hid))
    )
    monkeypatch.setattr(
        hotkeys, "register_session_notifications", lambda hwnd: sessions.append(hwnd)
    )
    monkeypatch.setattr(hotkeys, "unregister_session_notifications", lambda hwnd: None)

    host = QWidget()
    f = HotkeyFilter(host)
    return f, host, registered, unregistered, sessions


def test_install_registers_both_hotkeys(filter_) -> None:  # type: ignore[no-untyped-def]
    f, host, registered, _, sessions = filter_
    unavailable = f.install(True)
    assert unavailable == set()
    assert len(registered) == 2
    ids = {entry[1] for entry in registered}
    assert ids == {hotkeys.TOGGLE_ID, hotkeys.SKIP_ID}
    assert sessions == [int(host.winId())]


def test_install_respects_disabled_setting(filter_) -> None:  # type: ignore[no-untyped-def]
    f, _, registered, _, _ = filter_
    assert f.install(False) == set(HOTKEY_SPECS)
    assert registered == []


def test_failed_registration_is_reported(monkeypatch, qapp) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtWidgets import QWidget

    monkeypatch.setattr(hotkeys, "IS_WINDOWS", True)
    monkeypatch.setattr(hotkeys, "register_hotkey", lambda *a: False)
    monkeypatch.setattr(hotkeys, "register_session_notifications", lambda hwnd: None)
    f = HotkeyFilter(QWidget())
    assert f.install(True) == set(HOTKEY_SPECS)


def test_uninstall_releases_everything(filter_) -> None:  # type: ignore[no-untyped-def]
    f, _, _, unregistered, _ = filter_
    f.install(True)
    f.uninstall()
    assert {entry[1] for entry in unregistered} == {hotkeys.TOGGLE_ID, hotkeys.SKIP_ID}


def test_install_is_idempotent(filter_) -> None:  # type: ignore[no-untyped-def]
    f, _, registered, _, _ = filter_
    f.install(True)
    f.install(True)
    assert len(registered) == 2


def test_non_windows_install_is_unavailable(monkeypatch, qapp) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtWidgets import QWidget

    monkeypatch.setattr(hotkeys, "IS_WINDOWS", False)
    f = HotkeyFilter(QWidget())
    assert f.install(True) == set(HOTKEY_SPECS)


def test_virtual_keys_match_the_documented_shortcuts() -> None:
    assert HOTKEY_SPECS["toggle"][1] == hotkeys.MOD_CONTROL | hotkeys.MOD_ALT
    assert HOTKEY_SPECS["toggle"][2] == 0x20  # space
    assert HOTKEY_SPECS["skip"][2] == 0x27  # right arrow
