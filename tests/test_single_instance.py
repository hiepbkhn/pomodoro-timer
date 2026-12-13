from __future__ import annotations

import os

from pomodoro import single_instance
from pomodoro.single_instance import SingleInstance


def test_server_name_is_per_user_and_safe(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("USERNAME", "Jane Doe/../x")
    name = single_instance.server_name()
    assert name.startswith("PomodoroTimer-")
    assert all(ch.isalnum() or ch in "_.-" for ch in name)
    assert "/" not in name


def test_second_instance_is_rejected(qtbot) -> None:  # type: ignore[no-untyped-def]
    name = "PomodoroTimer-test-second"
    first = SingleInstance(name)
    assert first.try_start()

    activated: list[int] = []
    first.activated.connect(lambda: activated.append(1))

    second = SingleInstance(name)
    assert second.try_start() is False
    qtbot.waitUntil(lambda: bool(activated), timeout=2000)

    second.close()
    first.close()


def test_close_releases_the_name(qtbot) -> None:  # type: ignore[no-untyped-def]
    name = "PomodoroTimer-test-release"
    first = SingleInstance(name)
    assert first.try_start()
    first.close()

    second = SingleInstance(name)
    assert second.try_start()
    second.close()


def test_stale_server_name_is_reclaimed(qtbot) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtNetwork import QLocalServer

    name = "PomodoroTimer-test-stale"
    QLocalServer.removeServer(name)
    stale = QLocalServer()
    assert stale.listen(name)
    stale.close()  # socket file likely still present on disk

    instance = SingleInstance(name)
    assert instance.try_start()
    instance.close()


def test_username_fallback(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("USERNAME", raising=False)
    monkeypatch.delenv("USER", raising=False)
    assert single_instance.server_name() == "PomodoroTimer-default"
    assert os.environ.get("USERNAME") is None
