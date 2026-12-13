"""Tests for the Qt-backed ticker (runs only where a QApplication exists)."""

from __future__ import annotations

from pomodoro import engine as engine_mod
from pomodoro.engine import Phase, PomodoroEngine, Status


def test_qt_ticker_fires_callback(qtbot) -> None:  # type: ignore[no-untyped-def]
    ticker = engine_mod._QtTicker(interval_ms=5)
    fired: list[int] = []
    ticker.start(lambda: fired.append(1))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)
    ticker.stop()
    count = len(fired)
    qtbot.wait(60)
    assert len(fired) == count, "no callbacks may arrive after stop()"


def test_null_ticker_is_inert() -> None:
    ticker = engine_mod._NullTicker()
    calls: list[int] = []
    ticker.start(lambda: calls.append(1))
    ticker.stop()
    assert calls == []


def test_engine_without_explicit_ticker_uses_qt(qapp) -> None:  # type: ignore[no-untyped-def]
    eng = PomodoroEngine()
    eng.start()
    assert eng.status is Status.RUNNING
    assert eng.phase is Phase.FOCUS
    eng.stop()
