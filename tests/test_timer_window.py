from __future__ import annotations

from collections.abc import Callable

import pytest
from PyQt6.QtCore import QPoint

from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Status
from pomodoro.timer_window import TimerWindow


class StubTicker:
    def __init__(self) -> None:
        self.callback: Callable[[], None] | None = None

    def start(self, callback: Callable[[], None]) -> None:
        self.callback = callback

    def stop(self) -> None:
        pass


@pytest.fixture()
def window(qapp):  # type: ignore[no-untyped-def]
    engine = PomodoroEngine(Config(), ticker=StubTicker())
    win = TimerWindow(engine, Config())
    yield win, engine
    win.hide()
    win.deleteLater()


def test_shows_phase_and_time(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    assert win._phase_label.text() == "IDLE"
    assert win._time_label.text() == "00:00"
    engine.start()
    assert win._phase_label.text() == "FOCUS"
    assert win._time_label.text() == "25:00"


def test_buttons_reflect_status(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    engine.start()
    assert win._toggle_button.toolTip() == "Pause"
    win._toggle_button.click()
    assert engine.status is Status.PAUSED
    assert win._toggle_button.toolTip() == "Start"
    win._toggle_button.click()
    assert engine.status is Status.RUNNING


def test_skip_button(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    engine.start()
    win._skip_button.click()
    assert engine.phase is Phase.SHORT_BREAK


def test_skip_disabled_when_idle(window) -> None:  # type: ignore[no-untyped-def]
    win, _ = window
    assert not win._skip_button.isEnabled()


def test_countdown_updates(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    engine.start()
    engine._elapsed_before_pause = 65.0
    engine.tick()
    assert win._time_label.text() == "23:55"


def test_progress_tracks_engine(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    engine.start()
    engine._elapsed_before_pause = 750.0
    engine.tick()
    assert win._progress == pytest.approx(0.5)


def test_hide_does_not_stop_the_timer(window) -> None:  # type: ignore[no-untyped-def]
    win, engine = window
    engine.start()
    win.show()
    win.hide()
    assert engine.status is Status.RUNNING
    assert not win.isVisible()


def test_escape_hides(window) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QKeyEvent

    win, engine = window
    engine.start()
    win.show()
    event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    win.keyPressEvent(event)
    assert not win.isVisible()
    assert engine.status is Status.RUNNING


def test_visibility_signal(window) -> None:  # type: ignore[no-untyped-def]
    win, _ = window
    seen: list[bool] = []
    win.visibility_changed.connect(seen.append)
    win.show()
    win.hide()
    assert seen == [True, False]


def test_default_position_is_on_screen(window) -> None:  # type: ignore[no-untyped-def]
    win, _ = window
    from PyQt6.QtGui import QGuiApplication

    area = QGuiApplication.primaryScreen().availableGeometry()
    assert win._on_some_screen(win.frameGeometry())
    assert area.contains(win.pos()) or area.intersects(win.frameGeometry())


def test_offscreen_position_is_clamped(qapp) -> None:  # type: ignore[no-untyped-def]
    engine = PomodoroEngine(Config(), ticker=StubTicker())
    win = TimerWindow(engine, Config(window_pos=(90_000, 90_000)))
    assert win._on_some_screen(win.frameGeometry())
    assert win.pos() != QPoint(90_000, 90_000)
    win.deleteLater()


def test_saved_position_is_restored(qapp) -> None:  # type: ignore[no-untyped-def]
    engine = PomodoroEngine(Config(), ticker=StubTicker())
    first = TimerWindow(engine, Config())
    position = first.pos()
    first.deleteLater()

    engine2 = PomodoroEngine(Config(), ticker=StubTicker())
    second = TimerWindow(engine2, Config(window_pos=(position.x(), position.y())))
    assert second.pos() == position
    second.deleteLater()


def test_position_signal_on_move(window) -> None:  # type: ignore[no-untyped-def]
    win, _ = window
    seen: list[object] = []
    win.position_changed.connect(seen.append)
    win.move(40, 60)
    win._emit_position()
    assert seen and seen[-1].x() == 40


def test_flags_follow_config(qapp) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtCore import Qt

    engine = PomodoroEngine(Config(), ticker=StubTicker())
    win = TimerWindow(engine, Config())
    assert win.windowFlags() & Qt.WindowType.Tool
    win.set_config(Config(show_in_taskbar=True, timer_window_always_on_top=False))
    flags = win.windowFlags()
    assert flags & Qt.WindowType.Window
    assert not flags & Qt.WindowType.WindowStaysOnTopHint
    win.deleteLater()
