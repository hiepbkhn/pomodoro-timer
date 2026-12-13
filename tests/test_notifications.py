from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QSystemTrayIcon, QWidget

from pomodoro import notifications
from pomodoro.config import Config
from pomodoro.engine import Phase, Session, Status
from pomodoro.notifications import Event, Notifier, build_message, transition_event


def session(phase: Phase, status: Status = Status.RUNNING, duration: float = 300.0) -> Session:
    return Session(
        phase=phase, status=status, duration_s=duration, remaining_s=duration, completed_focus=0
    )


def test_focus_done_short_break() -> None:
    cfg = Config(short_break_min=5, long_break_min=15)
    title, body = build_message(Event.FOCUS_DONE, config=cfg, completed_focus=1)
    assert title == "Focus session complete"
    assert body == "Take a 5-minute break."


def test_focus_done_long_break() -> None:
    cfg = Config(short_break_min=5, long_break_min=15, long_break_interval=4)
    title, body = build_message(Event.FOCUS_DONE, config=cfg, completed_focus=4)
    assert title == "Focus session complete"
    assert "15-minute long break" in body
    assert "4 pomodoros done" in body


def test_focus_done_when_break_auto_started() -> None:
    cfg = Config()
    nxt = session(Phase.SHORT_BREAK, duration=300)
    title, body = build_message(Event.FOCUS_DONE, config=cfg, completed_focus=1, next_session=nxt)
    assert title == "Focus session complete"
    assert body == "Short break started - 05:00."


def test_break_done_when_focus_auto_started() -> None:
    nxt = session(Phase.FOCUS, duration=1500)
    title, body = build_message(Event.BREAK_DONE, next_session=nxt)
    assert title == "Break over"
    assert "Focus started - 25:00" in body


def test_break_done_waiting_for_user() -> None:
    nxt = session(Phase.FOCUS, status=Status.STOPPED, duration=1500)
    title, body = build_message(Event.BREAK_DONE, next_session=nxt)
    assert title == "Break over"
    assert "Start when you like" in body


def test_long_break_started_copy() -> None:
    title, body = build_message(Event.LONG_BREAK_STARTED, config=Config(long_break_min=15))
    assert title == "Long break started"
    assert body == "15:00 - step away from the screen."


def test_tray_restore_copy() -> None:
    title, body = build_message(Event.TRAY_RESTORE)
    assert title == "Pomodoro timer"
    assert "notification area" in body


@pytest.mark.parametrize(
    ("ended", "next_phase", "auto", "expected"),
    [
        (Phase.FOCUS, Phase.SHORT_BREAK, False, Event.FOCUS_DONE),
        (Phase.FOCUS, Phase.LONG_BREAK, False, Event.FOCUS_DONE),
        (Phase.FOCUS, Phase.LONG_BREAK, True, Event.LONG_BREAK_STARTED),
        (Phase.SHORT_BREAK, Phase.FOCUS, False, Event.BREAK_DONE),
        (Phase.LONG_BREAK, Phase.FOCUS, True, Event.BREAK_DONE),
        (Phase.IDLE, Phase.FOCUS, False, None),
    ],
)
def test_transition_event(
    ended: Phase, next_phase: Phase, auto: bool, expected: Event | None
) -> None:
    nxt = session(next_phase, Status.RUNNING if auto else Status.STOPPED)
    assert transition_event(ended, nxt) is expected


class FakeTray:
    def __init__(self, supports: bool = True, visible: bool = True) -> None:
        self.supports = supports
        self.visible = visible
        self.sent: list[tuple[str, str, QSystemTrayIcon.MessageIcon, int]] = []

    def supportsMessages(self) -> bool:
        return self.supports

    def isVisible(self) -> bool:
        return self.visible

    def showMessage(self, title, body, icon, timeout) -> None:
        self.sent.append((title, body, icon, timeout))


class FakePopup(QWidget):
    def __init__(self, title: str, body: str) -> None:
        super().__init__()
        self.title = title
        self.body = body
        self.was_shown = False

    def show(self) -> None:  # type: ignore[override]
        self.was_shown = True


def test_native_notification_is_preferred(qapp) -> None:  # type: ignore[no-untyped-def]
    tray = FakeTray()
    notifier = Notifier(tray)  # type: ignore[arg-type]
    notifier.notify("Title", "Body")
    assert tray.sent and tray.sent[0][0] == "Title"
    assert tray.sent[0][3] == notifications.TOAST_TIMEOUT_MS


def test_popup_fallback_when_supported(qapp) -> None:  # type: ignore[no-untyped-def]
    tray = FakeTray(supports=False)
    popups: list[FakePopup] = []

    def factory(title: str, body: str) -> QWidget:
        popup = FakePopup(title, body)
        popups.append(popup)
        return popup

    notifier = Notifier(tray, popup_factory=factory)  # type: ignore[arg-type]
    notifier.notify("Title", "Body")
    assert tray.sent == []
    assert popups[0].was_shown
    assert popups[0].title == "Title"
    notifications._open_popups.clear()


def test_popup_fallback_when_tray_hidden(qapp) -> None:  # type: ignore[no-untyped-def]
    tray = FakeTray(visible=False)
    popups: list[FakePopup] = []

    def factory(title: str, body: str) -> QWidget:
        popup = FakePopup(title, body)
        popups.append(popup)
        return popup

    notifier = Notifier(tray, popup_factory=factory)  # type: ignore[arg-type]
    notifier.notify("T", "B")
    assert len(popups) == 1
    notifications._open_popups.clear()


def test_notifier_without_tray_uses_popup(qapp) -> None:  # type: ignore[no-untyped-def]
    popups: list[FakePopup] = []

    def factory(title: str, body: str) -> QWidget:
        popup = FakePopup(title, body)
        popups.append(popup)
        return popup

    Notifier(None, popup_factory=factory).notify("T", "B")
    assert len(popups) == 1
    notifications._open_popups.clear()


def test_real_toast_popup_positions_itself(qapp) -> None:  # type: ignore[no-untyped-def]
    popup = notifications.ToastPopup("Title", "Body", timeout_ms=50)
    assert popup.width() == notifications._ToastStyle.width
    assert popup.height() > 0
    popup.close()
