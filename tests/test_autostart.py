from __future__ import annotations

import sys

import pytest

from pomodoro import autostart


class FakeRegistry:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.fail = False

    def read(self, name: str) -> str | None:
        return self.values.get(name)

    def write(self, name: str, value: str) -> None:
        if self.fail:
            raise OSError("access denied")
        self.values[name] = value

    def delete(self, name: str) -> None:
        if self.fail:
            raise OSError("access denied")
        self.values.pop(name, None)


def test_disabled_by_default() -> None:
    assert autostart.is_enabled(FakeRegistry()) is False


def test_enable_writes_run_value() -> None:
    reg = FakeRegistry()
    assert autostart.set_enabled(True, reg) is True
    assert autostart.is_enabled(reg) is True
    assert "--headless" in reg.values[autostart.VALUE_NAME]


def test_disable_removes_value() -> None:
    reg = FakeRegistry()
    autostart.set_enabled(True, reg)
    assert autostart.set_enabled(False, reg) is True
    assert autostart.is_enabled(reg) is False


def test_disable_is_idempotent() -> None:
    reg = FakeRegistry()
    assert autostart.set_enabled(False, reg) is True


def test_failure_is_reported() -> None:
    reg = FakeRegistry()
    reg.fail = True
    assert autostart.set_enabled(True, reg) is False


def test_launch_command_quotes_the_executable() -> None:
    command = autostart.launch_command()
    assert command.startswith('"')
    assert "-m pomodoro --headless" in command


def test_frozen_build_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    command = autostart.launch_command()
    assert "--headless" in command
    assert "-m pomodoro" not in command


def test_non_windows_has_no_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(autostart, "IS_WINDOWS", False)
    assert autostart._backend() is None
    assert autostart.is_enabled() is False
    assert autostart.set_enabled(True) is False
    assert autostart.is_supported() is False


def test_registry_path_is_hkcu_run() -> None:
    assert autostart.RUN_KEY.startswith("Software\\Microsoft\\Windows\\CurrentVersion\\Run")
    assert autostart.VALUE_NAME == "PomodoroTimer"
