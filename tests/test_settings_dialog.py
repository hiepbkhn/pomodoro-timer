from __future__ import annotations

import pytest

from pomodoro.config import Config
from pomodoro.engine import Phase
from pomodoro.settings_dialog import SettingsDialog


@pytest.fixture()
def make_dialog(qapp):  # type: ignore[no-untyped-def]
    def factory(config: Config | None = None, **kwargs) -> SettingsDialog:  # type: ignore[no-untyped-def]
        return SettingsDialog(config or Config(), **kwargs)

    return factory


def test_defaults_are_shown(make_dialog) -> None:  # type: ignore[no-untyped-def]
    dialog = make_dialog()
    assert dialog.values() == Config()


def test_round_trips_every_field(make_dialog) -> None:  # type: ignore[no-untyped-def]
    cfg = Config(
        focus_min=50,
        short_break_min=10,
        long_break_min=25,
        long_break_interval=3,
        auto_start_breaks=False,
        auto_start_focus=True,
        sound_enabled=False,
        notifications_enabled=False,
        show_tray_minutes=False,
        progress_style="remaining",
        theme="dark",
        timer_window_enabled=False,
        timer_window_always_on_top=False,
        show_in_taskbar=True,
        start_minimized=True,
    )
    dialog = make_dialog(cfg)
    assert dialog.values() == cfg


def test_spin_boxes_are_bounded(make_dialog) -> None:  # type: ignore[no-untyped-def]
    dialog = make_dialog()
    spin = dialog._spin_focus_min
    assert spin.minimum() == 1
    assert spin.maximum() == 180
    spin.setValue(1000)
    assert dialog.values().focus_min == 180


def test_ok_applies_once(make_dialog) -> None:  # type: ignore[no-untyped-def]
    applied: list[Config] = []
    dialog = make_dialog(on_apply=applied.append)
    dialog._spin_focus_min.setValue(40)
    dialog._accept()
    assert len(applied) == 1
    assert applied[0].focus_min == 40
    assert dialog.result() == int(dialog.DialogCode.Accepted)


def test_cancel_does_not_apply(make_dialog) -> None:  # type: ignore[no-untyped-def]
    applied: list[Config] = []
    dialog = make_dialog(on_apply=applied.append)
    dialog._spin_focus_min.setValue(40)
    dialog.reject()
    assert applied == []


def test_apply_keeps_dialog_open(make_dialog) -> None:  # type: ignore[no-untyped-def]
    applied: list[Config] = []
    dialog = make_dialog(on_apply=applied.append)
    dialog._spin_short_break_min.setValue(12)
    dialog._apply_clicked()
    assert applied and applied[0].short_break_min == 12
    assert dialog.isVisible() is False  # never shown, but certainly not accepted
    assert dialog.result() == 0


def test_hint_only_for_the_active_phase(make_dialog) -> None:  # type: ignore[no-untyped-def]
    dialog = make_dialog(current_phase=Phase.FOCUS)
    assert dialog._hint.isHidden()
    dialog._spin_focus_min.setValue(30)
    assert not dialog._hint.isHidden()
    dialog._spin_short_break_min.setValue(6)
    assert not dialog._hint.isHidden()
    dialog2 = make_dialog(current_phase=Phase.SHORT_BREAK)
    dialog2._spin_focus_min.setValue(30)
    assert dialog2._hint.isHidden()
    dialog2._spin_short_break_min.setValue(6)
    assert not dialog2._hint.isHidden()


def test_hint_hidden_when_idle(make_dialog) -> None:  # type: ignore[no-untyped-def]
    dialog = make_dialog(current_phase=Phase.IDLE)
    dialog._spin_focus_min.setValue(30)
    assert dialog._hint.isHidden()


def test_reset_defaults_rewrites_widgets(make_dialog, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtWidgets import QMessageBox

    dialog = make_dialog(Config(focus_min=50))
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    dialog._reset_defaults()
    assert dialog.values() == Config()


def test_test_buttons_are_wired(make_dialog) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []
    dialog = make_dialog(
        test_notification=lambda: calls.append("toast"),
        test_sound=lambda: calls.append("sound"),
    )
    dialog._test_toast.click()
    dialog._test_chime.click()
    assert calls == ["toast", "sound"]


def test_test_buttons_disabled_without_callbacks(make_dialog) -> None:  # type: ignore[no-untyped-def]
    dialog = make_dialog()
    assert not dialog._test_toast.isEnabled()
    assert not dialog._test_chime.isEnabled()


def test_autostart_checkbox_reflects_state(make_dialog) -> None:  # type: ignore[no-untyped-def]
    state = {"enabled": True}
    dialog = make_dialog(
        autostart_get=lambda: state["enabled"],
        autostart_set=lambda value: state.update(enabled=value) or True,
    )
    assert dialog._check_autostart.isChecked()
    dialog._check_autostart.setChecked(False)
    dialog._apply_clicked()
    assert state["enabled"] is False


def test_autostart_failure_reverts_the_checkbox(make_dialog, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Ok)
    applied: list[Config] = []
    dialog = make_dialog(
        on_apply=applied.append,
        autostart_get=lambda: False,
        autostart_set=lambda value: False,
    )
    dialog._check_autostart.setChecked(True)
    dialog._apply_clicked()
    assert not dialog._check_autostart.isChecked()
    assert applied == []
