"""Integration tests for the app wiring (no real tray or audio)."""

from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QApplication

from pomodoro import app as app_mod
from pomodoro.app import AppController
from pomodoro.config import Config
from pomodoro.engine import Phase, Session, Status


@pytest.fixture()
def controller(qapp, data_dir, monkeypatch):  # type: ignore[no-untyped-def]
    chimes: list[bool] = []
    monkeypatch.setattr(app_mod, "play_chime", lambda enabled: chimes.append(enabled))
    app = QApplication.instance()
    assert app is not None
    ctl = AppController(app, headless=True)
    ctl._chimes = chimes  # type: ignore[attr-defined]
    notified: list[tuple[str, str]] = []
    monkeypatch.setattr(ctl._notifier, "notify", lambda t, b: notified.append((t, b)))
    ctl._notified = notified  # type: ignore[attr-defined]
    return ctl


def ended_focus() -> Session:
    return Session(Phase.FOCUS, Status.RUNNING, 1500, 0.0, 1)


def test_startup_uses_defaults(controller: AppController) -> None:
    assert controller._config == Config()


def test_phase_completion_notifies_and_chimes(controller: AppController) -> None:
    controller._engine.start()
    controller._on_phase_completed(ended_focus())
    assert len(controller._notified) == 1  # type: ignore[attr-defined]
    assert controller._chimes == [True]  # type: ignore[attr-defined]


def test_notifications_can_be_disabled(controller: AppController) -> None:
    controller._config = Config(notifications_enabled=False)
    controller._engine.apply_config(controller._config)
    controller._engine.start()
    controller._on_phase_completed(ended_focus())
    assert controller._notified == []  # type: ignore[attr-defined]
    assert controller._chimes == [True]  # type: ignore[attr-defined]


def test_sound_can_be_disabled(controller: AppController) -> None:
    controller._config = Config(sound_enabled=False)
    controller._engine.apply_config(controller._config)
    controller._engine.start()
    controller._on_phase_completed(ended_focus())
    assert controller._chimes == [False]  # type: ignore[attr-defined]


def test_settings_and_state_round_trip(controller: AppController, data_dir) -> None:  # type: ignore[no-untyped-def]
    controller._config = Config(focus_min=42)
    controller._engine.apply_config(controller._config)
    controller._engine.start()
    controller._save_state()
    controller._save_settings()

    reloaded = AppController(QApplication.instance(), headless=True)  # type: ignore[arg-type]
    reloaded._offer_restore()
    assert reloaded._config.focus_min == 42
    assert reloaded._engine.phase is Phase.FOCUS
    assert reloaded._engine.status is Status.PAUSED
    assert reloaded._engine.session().remaining_s > 0


def test_quit_saves_state(controller: AppController, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    controller._engine.start()
    quit_calls: list[int] = []
    monkeypatch.setattr(controller._app, "quit", lambda: quit_calls.append(1))
    controller.request_quit()
    assert quit_calls == [1]
    from pomodoro import paths

    assert paths.state_path().exists()


def test_focus_completion_counts_a_pomodoro(controller: AppController) -> None:
    controller._engine.start()
    controller._on_phase_completed(ended_focus())
    assert controller._stats.completed == 1
    assert "1 pomodoro" in controller.today_summary()


def test_break_completion_tracks_break_time(controller: AppController) -> None:
    controller._engine.start(Phase.SHORT_BREAK)
    ended = Session(Phase.SHORT_BREAK, Status.RUNNING, 300, 0.0, 0)
    controller._on_phase_completed(ended)
    assert controller._stats.completed == 0
    assert controller._stats.flush()


def test_apply_config_persists_and_reaches_tray(controller: AppController) -> None:
    controller.apply_config(Config(focus_min=33, theme="dark"))
    assert controller._engine.config.focus_min == 33
    assert controller._tray._config.focus_min == 33
    from pomodoro import paths
    from pomodoro.config import Config as C
    from pomodoro.storage import FileStore

    stored = C.from_dict(FileStore(paths.settings_path()).load())
    assert stored.focus_min == 33


def test_toggle_window_respects_config(controller: AppController) -> None:
    controller._headless = False
    controller._config = Config(timer_window_enabled=False)
    controller.toggle_window()
    assert not controller.window_visible()


def test_toggle_window_creates_and_hides(controller: AppController) -> None:
    controller._headless = False
    assert not controller.window_visible()
    controller.toggle_window()
    assert controller.window_visible()
    assert controller._window is not None
    controller.toggle_window()
    assert not controller.window_visible()


def test_second_instance_surfaces_the_window(controller: AppController) -> None:
    controller._headless = False
    controller._on_second_instance()
    assert controller.window_visible()


def test_headless_never_shows_the_window(controller: AppController) -> None:
    controller._headless = False
    controller._on_second_instance()
    controller._window.hide()
    controller._headless = True
    controller.show_window()
    assert not controller.window_visible()


def test_window_position_is_persisted(controller: AppController) -> None:
    controller._headless = False
    from pomodoro import paths
    from pomodoro.storage import FileStore

    controller.show_window()
    assert controller._window is not None
    controller._window.move(123, 45)
    controller._on_window_moved(controller._window.pos())
    stored = FileStore(paths.settings_path()).load()
    assert stored["window_pos"] == [123, 45]
