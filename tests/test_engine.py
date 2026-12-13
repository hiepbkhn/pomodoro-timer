from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest

from pomodoro.config import Config
from pomodoro.engine import Phase, PomodoroEngine, Session, Status


class FakeClock:
    def __init__(self, start: float = 10_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class RecordingTicker:
    def __init__(self) -> None:
        self.callback: Callable[[], None] | None = None
        self.active = False
        self.starts = 0
        self.stops = 0

    def start(self, callback: Callable[[], None]) -> None:
        self.callback = callback
        self.active = True
        self.starts += 1

    def stop(self) -> None:
        self.active = False
        self.stops += 1

    def fire(self) -> None:
        if self.callback is not None and self.active:
            self.callback()


class Recorder:
    """Collects signal emissions in order."""

    def __init__(self, engine: PomodoroEngine) -> None:
        self.ticked: list[Session] = []
        self.completed: list[Session] = []
        self.phase_changes: list[tuple[Phase, Phase]] = []
        self.statuses: list[Status] = []
        engine.ticked.connect(self.ticked.append)
        engine.phase_completed.connect(self.completed.append)
        engine.phase_changed.connect(lambda old, new: self.phase_changes.append((old, new)))
        engine.status_changed.connect(self.statuses.append)


def make_engine(**cfg: Any) -> tuple[PomodoroEngine, FakeClock, RecordingTicker, Recorder]:
    clock = FakeClock()
    ticker = RecordingTicker()
    engine = PomodoroEngine(Config(**cfg), clock=clock, ticker=ticker)
    return engine, clock, ticker, Recorder(engine)


def finish_phase(engine: PomodoroEngine, clock: FakeClock) -> None:
    """Run the current phase to completion (starting it if it is stopped)."""
    if engine.status is not Status.RUNNING:
        engine.start(engine.phase)
    clock.advance(engine.session().remaining_s + 0.1)
    engine.tick()


# -- basics ----------------------------------------------------------------


def test_initial_state_is_idle() -> None:
    engine, _, ticker, _ = make_engine()
    session = engine.session()
    assert session.phase is Phase.IDLE
    assert session.status is Status.STOPPED
    assert session.remaining_s == 0
    assert ticker.starts == 0


def test_start_focus_uses_configured_duration() -> None:
    engine, _, ticker, rec = make_engine(focus_min=25)
    engine.start()
    session = engine.session()
    assert session.phase is Phase.FOCUS
    assert session.status is Status.RUNNING
    assert session.duration_s == 1500
    assert session.remaining_s == 1500
    assert ticker.active
    assert rec.phase_changes[-1] == (Phase.IDLE, Phase.FOCUS)


def test_countdown_follows_the_clock() -> None:
    engine, clock, _, rec = make_engine()
    engine.start()
    clock.advance(60)
    engine.tick()
    assert engine.session().remaining_s == pytest.approx(1440)
    assert rec.ticked[-1].remaining_s == pytest.approx(1440)


def test_pause_resume_has_no_drift() -> None:
    engine, clock, ticker, _ = make_engine(focus_min=10)
    engine.start()
    total_paused = 0.0
    for _ in range(20):
        clock.advance(3.0)
        engine.pause()
        paused_at = engine.remaining_s()
        clock.advance(7.5)  # time spent paused must not count
        total_paused += 7.5
        assert engine.remaining_s() == pytest.approx(paused_at)
        engine.resume()

    expected_elapsed = 20 * 3.0
    assert engine.elapsed_s() == pytest.approx(expected_elapsed, abs=0.01)
    assert engine.remaining_s() == pytest.approx(600 - expected_elapsed, abs=0.01)
    assert ticker.active


def test_remaining_never_negative() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(10_000)
    assert engine.remaining_s() == 0.0
    assert engine.session().progress == 1.0


def test_pause_ignored_when_not_running() -> None:
    engine, _, _, rec = make_engine()
    before = len(rec.statuses)
    engine.pause()
    assert len(rec.statuses) == before
    assert engine.status is Status.STOPPED


def test_resume_ignored_when_not_paused() -> None:
    engine, _, _, _ = make_engine()
    engine.resume()
    assert engine.status is Status.STOPPED


# -- transitions -----------------------------------------------------------


def test_fourth_focus_leads_to_a_long_break() -> None:
    engine, clock, _, rec = make_engine(
        auto_start_breaks=False, auto_start_focus=False, long_break_interval=4
    )
    engine.start(Phase.FOCUS)
    expected = [Phase.SHORT_BREAK, Phase.SHORT_BREAK, Phase.SHORT_BREAK, Phase.LONG_BREAK]
    for want in expected:
        finish_phase(engine, clock)
        assert engine.phase is want
        assert engine.status is Status.STOPPED
        assert engine.completed_focus == len(rec.completed)
        engine.start(Phase.FOCUS)

    assert [s.phase for s in rec.completed] == [Phase.FOCUS] * 4
    assert engine.completed_focus == 4


def test_long_break_completion_resets_the_cycle() -> None:
    engine, clock, _, _ = make_engine(
        auto_start_breaks=False, auto_start_focus=False, long_break_interval=2
    )
    engine.start(Phase.FOCUS)
    finish_phase(engine, clock)
    assert engine.phase is Phase.SHORT_BREAK
    finish_phase(engine, clock)  # short break finishes -> focus
    assert engine.phase is Phase.FOCUS
    engine.start(Phase.FOCUS)
    finish_phase(engine, clock)
    assert engine.phase is Phase.LONG_BREAK
    assert engine.completed_focus == 2

    finish_phase(engine, clock)
    assert engine.phase is Phase.FOCUS
    assert engine.completed_focus == 0


def test_skip_does_not_count_a_focus_session() -> None:
    engine, clock, _, rec = make_engine(auto_start_breaks=False)
    engine.start(Phase.FOCUS)
    finish_phase(engine, clock)
    assert engine.completed_focus == 1

    engine.start(Phase.FOCUS)
    engine.skip()
    assert engine.phase is Phase.SHORT_BREAK
    assert engine.completed_focus == 1
    assert len(rec.completed) == 1


def test_skip_on_idle_is_a_noop() -> None:
    engine, _, _, rec = make_engine()
    engine.skip()
    assert engine.phase is Phase.IDLE
    assert rec.phase_changes == []


def test_skip_long_break_closes_the_cycle() -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=False, long_break_interval=2)
    engine.start(Phase.FOCUS)
    finish_phase(engine, clock)
    assert engine.phase is Phase.SHORT_BREAK
    engine.start(Phase.FOCUS)
    finish_phase(engine, clock)
    assert engine.phase is Phase.LONG_BREAK
    assert engine.completed_focus == 2

    engine.skip()
    assert engine.phase is Phase.FOCUS
    assert engine.completed_focus == 0


def test_reset_does_not_count_and_restores_full_duration() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(100)
    engine.reset()
    assert engine.completed_focus == 0
    assert engine.status is Status.STOPPED
    assert engine.session().remaining_s == 1500


def test_stop_returns_to_idle() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    engine.stop()
    assert engine.phase is Phase.IDLE
    assert engine.status is Status.STOPPED


def test_reset_cycle_zeroes_the_counter() -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=False)
    engine.start()
    finish_phase(engine, clock)
    assert engine.completed_focus == 1
    engine.reset_cycle()
    assert engine.completed_focus == 0


def test_completion_fires_exactly_once() -> None:
    engine, clock, _, rec = make_engine()
    engine.start()
    clock.advance(1500.5)
    engine.tick()
    engine.tick()
    engine.tick()
    assert len(rec.completed) == 1
    assert rec.completed[0].phase is Phase.FOCUS
    assert rec.completed[0].remaining_s == 0.0


def test_side_effects_of_transition_apply_before_phase_completed() -> None:
    engine, clock, _, _ = make_engine()
    seen: list[tuple[Phase, Status]] = []
    engine.phase_completed.connect(
        lambda _s: seen.append((engine.session().phase, engine.session().status))
    )
    engine.start()
    finish_phase(engine, clock)
    # Listeners see the *new* phase, so notification copy can inspect it.
    assert seen == [(Phase.SHORT_BREAK, Status.RUNNING)]


@pytest.mark.parametrize(
    ("auto_breaks", "auto_focus", "expected_status"),
    [
        (True, True, Status.RUNNING),
        (True, False, Status.RUNNING),
        (False, True, Status.STOPPED),
        (False, False, Status.STOPPED),
    ],
)
def test_auto_start_matrix_after_focus(
    auto_breaks: bool, auto_focus: bool, expected_status: Status
) -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=auto_breaks, auto_start_focus=auto_focus)
    engine.start()
    finish_phase(engine, clock)
    assert engine.status is expected_status


@pytest.mark.parametrize(
    ("auto_breaks", "auto_focus", "expected_status"),
    [
        (True, True, Status.RUNNING),
        (False, True, Status.RUNNING),
        (True, False, Status.STOPPED),
        (False, False, Status.STOPPED),
    ],
)
def test_auto_start_matrix_after_break(
    auto_breaks: bool, auto_focus: bool, expected_status: Status
) -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=auto_breaks, auto_start_focus=auto_focus)
    engine.start(Phase.SHORT_BREAK)
    finish_phase(engine, clock)
    assert engine.phase is Phase.FOCUS
    assert engine.status is expected_status


# -- sleep / clock jumps ---------------------------------------------------


def test_expiry_during_suspend_completes_once() -> None:
    engine, clock, _, rec = make_engine()
    engine.start()
    clock.advance(1200)  # 20 of 25 minutes elapsed
    clock.advance(3600)  # laptop slept for an hour
    engine.recheck()
    assert len(rec.completed) == 1
    assert engine.phase is Phase.SHORT_BREAK
    assert engine.status is Status.RUNNING  # auto-started break
    assert engine.session().remaining_s == 300  # no cascade through phases

    engine.recheck()
    assert len(rec.completed) == 1


def test_clock_moving_backwards_is_tolerated() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(60)
    clock.now -= 120
    assert engine.remaining_s() == engine.session().duration_s


# -- configuration ---------------------------------------------------------


def test_apply_config_does_not_change_the_running_phase() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(60)
    engine.apply_config(Config(focus_min=50))
    assert engine.session().duration_s == 1500
    assert engine.session().remaining_s == pytest.approx(1440)

    engine.reset()
    assert engine.session().duration_s == 3000


def test_apply_config_updates_a_stopped_phase() -> None:
    engine, _, _, _ = make_engine(auto_start_breaks=False)
    engine.start()
    engine.skip()  # short break, stopped
    assert engine.session().duration_s == 300
    engine.apply_config(Config(short_break_min=10))
    assert engine.session().duration_s == 600


# -- snapshot / restore ----------------------------------------------------


def test_snapshot_roundtrip_through_a_new_engine() -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=False)
    engine.start()
    clock.advance(400)
    snap = engine.snapshot()

    other, _, _, _ = make_engine()
    assert other.restore(snap)
    assert other.phase is Phase.FOCUS
    assert other.status is Status.PAUSED
    assert other.session().remaining_s == pytest.approx(1100, abs=0.5)


def test_snapshot_fields() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(12.34)
    snap = engine.snapshot()
    assert snap["version"] == 1
    assert snap["phase"] == "focus"
    assert snap["status"] == "running"
    assert snap["duration_s"] == 1500
    assert snap["remaining_s"] == pytest.approx(1487.7, abs=0.1)
    assert isinstance(snap["saved_at"], str)


def test_restore_stale_snapshot_is_rejected() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(10)
    snap = engine.snapshot()
    stale = (datetime.now().astimezone() - timedelta(hours=30)).isoformat()
    snap["saved_at"] = stale
    other, _, _, _ = make_engine()
    assert other.restore(snap) is False
    assert other.phase is Phase.IDLE


@pytest.mark.parametrize(
    "mutate",
    [
        {"phase": "nonsense"},
        {"phase": "idle"},
        {"duration_s": 0},
        {"remaining_s": 0},
        {"remaining_s": -5},
        {"saved_at": "not a date"},
        {"duration_s": "abc"},
    ],
)
def test_restore_rejects_bad_payloads(mutate: dict[str, object]) -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    snap = engine.snapshot()
    snap.update(mutate)
    other, _, _, _ = make_engine()
    assert other.restore(snap) is False


def test_restore_missing_key_is_rejected() -> None:
    engine, _, _, _ = make_engine()
    assert engine.restore({"phase": "focus"}) is False


def test_restore_running_snapshot_never_auto_runs() -> None:
    engine, clock, ticker, _ = make_engine()
    engine.start()
    clock.advance(30)
    snap = engine.snapshot()
    other, _, other_ticker, _ = make_engine()
    assert other.restore(snap)
    assert other.status is Status.PAUSED
    assert not other_ticker.active
    assert ticker.starts == 1


def test_restore_then_resume_works() -> None:
    engine, clock, _, _ = make_engine()
    engine.start()
    clock.advance(45)
    snap = engine.snapshot()
    other, other_clock, ticker, _ = make_engine()
    assert other.restore(snap)
    other.resume()
    assert other.status is Status.RUNNING
    assert ticker.active
    other_clock.advance(15)
    assert other.session().remaining_s == pytest.approx(1440, abs=0.5)


# -- small helpers ---------------------------------------------------------


def test_phase_helpers() -> None:
    assert Phase.FOCUS.label == "Focus"
    assert Phase.SHORT_BREAK.label == "Short break"
    assert Phase.LONG_BREAK.is_break
    assert Phase.SHORT_BREAK.is_break
    assert not Phase.FOCUS.is_break
    assert Phase.coerce("focus") is Phase.FOCUS
    assert Phase.coerce(Phase.LONG_BREAK) is Phase.LONG_BREAK
    assert Phase.coerce("nope") is None
    assert Phase.coerce(3) is None


def test_status_helpers() -> None:
    assert Status.coerce("paused") is Status.PAUSED
    assert Status.coerce(Status.RUNNING) is Status.RUNNING
    assert Status.coerce("nope") is None
    assert Status.coerce(3) is None


def test_session_helpers() -> None:
    live = Session(Phase.FOCUS, Status.RUNNING, 1500, 900, 2)
    assert live.elapsed_s == 600
    assert live.progress == pytest.approx(0.4)
    assert live.is_active

    idle = Session(Phase.IDLE, Status.STOPPED, 0, 0, 0)
    assert idle.progress == 0.0
    assert not idle.is_active
    assert not Session(Phase.FOCUS, Status.PAUSED, 0, 0, 0).progress


def test_config_property_and_completed_focus() -> None:
    cfg = Config(focus_min=12)
    engine = PomodoroEngine(cfg, clock=FakeClock(), ticker=RecordingTicker())
    assert engine.config is cfg
    assert engine.completed_focus == 0


def test_start_idle_stops() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    engine.start(Phase.IDLE)
    assert engine.phase is Phase.IDLE


def test_reset_on_idle_is_a_noop() -> None:
    engine, _, _, rec = make_engine()
    before = len(rec.statuses)
    engine.reset()
    assert engine.phase is Phase.IDLE
    assert len(rec.statuses) == before


def test_tick_while_paused_does_nothing() -> None:
    engine, _, _, rec = make_engine()
    engine.start()
    engine.pause()
    count = len(rec.ticked)
    engine.tick()
    assert len(rec.ticked) == count


def test_recheck_while_paused_only_refreshes() -> None:
    engine, _, _, rec = make_engine()
    engine.start()
    engine.pause()
    count = len(rec.ticked)
    engine.recheck()
    assert len(rec.ticked) == count + 1
    assert rec.completed == []


def test_restore_accepts_a_stopped_snapshot() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    snap = engine.snapshot()
    snap["status"] = "stopped"
    other, _, _, _ = make_engine()
    assert other.restore(snap)
    assert other.status is Status.STOPPED


def test_restore_handles_naive_timestamps() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    snap = engine.snapshot()
    snap["saved_at"] = datetime.now().isoformat(timespec="seconds")
    other, _, _, _ = make_engine()
    assert other.restore(snap)


def test_restore_rejects_non_string_timestamp() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    snap = engine.snapshot()
    snap["saved_at"] = 12345
    assert engine.restore(snap) is False


def test_reset_after_completion_uses_current_phase() -> None:
    engine, clock, _, _ = make_engine(auto_start_breaks=False)
    engine.start()
    finish_phase(engine, clock)
    engine.reset()
    assert engine.phase is Phase.SHORT_BREAK
    assert engine.session().remaining_s == 300


def test_session_after_stop_is_empty() -> None:
    engine, _, _, _ = make_engine()
    engine.start()
    engine.stop()
    assert engine.session().duration_s == 0
    assert engine.session().remaining_s == 0
