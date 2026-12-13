from __future__ import annotations

from collections.abc import Callable

import pytest

from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Status
from pomodoro.tray import TrayCallbacks, TrayController


class StubTicker:
    def __init__(self) -> None:
        self.callback: Callable[[], None] | None = None

    def start(self, callback: Callable[[], None]) -> None:
        self.callback = callback

    def stop(self) -> None:
        pass


class Calls:
    def __init__(self) -> None:
        self.toggled = 0
        self.window_visible = False
        self.settings = 0
        self.about = 0
        self.quits = 0
        self.summary = "Today: no pomodoros yet"

    def callbacks(self) -> TrayCallbacks:
        return TrayCallbacks(
            toggle_window=self._toggle,
            window_enabled=lambda: True,
            window_visible=lambda: self.window_visible,
            open_settings=self._settings,
            open_about=self._about,
            quit=self._quit,
            today_summary=lambda: self.summary,
        )

    def _toggle(self) -> None:
        self.toggled += 1

    def _settings(self) -> None:
        self.settings += 1

    def _about(self) -> None:
        self.about += 1

    def _quit(self) -> None:
        self.quits += 1


@pytest.fixture()
def tray(qapp) -> tuple[TrayController, PomodoroEngine, Calls]:  # type: ignore[no-untyped-def]
    engine = PomodoroEngine(Config(), ticker=StubTicker())
    calls = Calls()
    controller = TrayController(engine, Config(), calls.callbacks())
    return controller, engine, calls


def test_menu_starts_idle(tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, _ = tray
    assert controller._header.text() == "Idle - ready"
    assert controller._toggle_action.text() == "Start"
    assert not controller._skip_action.isVisible()
    assert not controller._reset_action.isVisible()


def test_menu_reflects_running_focus(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    engine.start()
    assert controller._header.text() == "Focus - 25:00 remaining"
    assert controller._toggle_action.text() == "Pause"
    assert controller._skip_action.isVisible()
    assert controller._reset_action.isVisible()


def test_toggle_action_pauses_then_resumes(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    engine.start()
    controller._toggle_action.trigger()
    assert engine.status is Status.PAUSED
    assert controller._toggle_action.text() == "Resume"
    assert "Paused" in controller.icon.toolTip()
    controller._toggle_action.trigger()
    assert engine.status is Status.RUNNING


def test_toggle_action_starts_from_idle(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    controller._toggle_action.trigger()
    assert engine.phase is Phase.FOCUS
    assert engine.status is Status.RUNNING


def test_skip_hidden_when_idle(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    engine.start()
    engine.skip()
    engine.stop()
    assert not controller._skip_action.isVisible()


def test_reset_cycle_hidden_until_a_session_completes(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    assert not controller._reset_cycle_action.isVisible()
    engine.reset_cycle()
    engine._completed_focus = 2
    engine.tick()
    controller._sync_menu()
    assert controller._reset_cycle_action.isVisible()


def test_tooltips(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    assert "Idle" in controller.icon.toolTip()
    engine.start()
    assert controller.icon.toolTip() == "Pomodoro - Focus 25:00 remaining"
    engine.pause()
    assert controller.icon.toolTip() == "Pomodoro - Paused (25:00) - Focus"


def test_show_window_checkbox_uses_callback_state(tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, calls = tray
    controller._sync_menu()
    assert not controller._window_action.isChecked()
    calls.window_visible = True
    controller._sync_menu()
    assert controller._window_action.isChecked()
    controller._window_action.trigger()
    assert calls.toggled == 1


def test_today_summary_is_shown(tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, calls = tray
    calls.summary = "Today: 3 pomodoros - 1h 15m"
    controller._sync_menu()
    assert controller._today_action.text() == "Today: 3 pomodoros - 1h 15m"


def test_resume_offer_can_be_shown_and_used(tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, _ = tray
    applied: list[int] = []
    controller.set_resume_offer("Resume interrupted session (12:00)", lambda: applied.append(1))
    assert controller._resume_action.isVisible()
    assert "12:00" in controller._resume_action.text()
    controller._resume_action.trigger()
    assert applied == [1]
    controller.set_resume_offer(None, lambda: None)
    assert not controller._resume_action.isVisible()


def test_left_click_toggles_window(tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, calls = tray
    controller._on_activated(controller.icon.ActivationReason.Trigger)
    assert calls.toggled == 1


def test_set_config_refreshes_icon(tray) -> None:  # type: ignore[no-untyped-def]
    controller, engine, _ = tray
    engine.start()
    before = controller.icon.icon().cacheKey()
    controller.set_config(Config(progress_style="remaining"))
    assert controller.icon.icon().cacheKey() != before


def test_watchdog_reshows_hidden_icon(monkeypatch, tray) -> None:  # type: ignore[no-untyped-def]
    controller, _, _ = tray
    shown: list[bool] = []
    monkeypatch.setattr(controller.icon, "isVisible", lambda: False)
    monkeypatch.setattr(controller.icon, "show", lambda: shown.append(True))
    monkeypatch.setattr(controller.icon, "isSystemTrayAvailable", lambda: True, raising=False)
    monkeypatch.setattr(
        "pomodoro.tray.QSystemTrayIcon.isSystemTrayAvailable", staticmethod(lambda: True)
    )
    controller._ensure_visible()
    assert shown == [True]
