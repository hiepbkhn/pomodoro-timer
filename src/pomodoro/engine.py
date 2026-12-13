"""The timer engine: phase state machine driven by a monotonic clock.

The engine deliberately knows nothing about widgets. It emits signals, and the
remaining time is always derived from a monotonic base rather than by
decrementing a counter, so pauses and UI hiccups cannot make it drift.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, Protocol, runtime_checkable

from PyQt6.QtCore import QCoreApplication, QObject, QTimer, pyqtSignal

from pomodoro.config import Config

log = logging.getLogger(__name__)

TICK_INTERVAL_MS: Final[int] = 250
RESTORE_MAX_AGE: Final[timedelta] = timedelta(hours=24)
SNAPSHOT_VERSION: Final[int] = 1


class Phase(Enum):
    IDLE = "idle"
    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"

    @property
    def is_break(self) -> bool:
        return self in (Phase.SHORT_BREAK, Phase.LONG_BREAK)

    @property
    def label(self) -> str:
        return {
            Phase.IDLE: "Idle",
            Phase.FOCUS: "Focus",
            Phase.SHORT_BREAK: "Short break",
            Phase.LONG_BREAK: "Long break",
        }[self]

    @classmethod
    def coerce(cls, value: object) -> Phase | None:
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                return None
        return None


class Status(Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"

    @classmethod
    def coerce(cls, value: object) -> Status | None:
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                return None
        return None


@dataclass(frozen=True)
class Session:
    """An immutable view of the engine at one instant."""

    phase: Phase
    status: Status
    duration_s: float
    remaining_s: float
    completed_focus: int

    @property
    def elapsed_s(self) -> float:
        return max(0.0, self.duration_s - self.remaining_s)

    @property
    def progress(self) -> float:
        """Completed fraction of the current phase, 0.0-1.0."""
        if self.duration_s <= 0:
            return 0.0
        return min(1.0, max(0.0, self.elapsed_s / self.duration_s))

    @property
    def is_active(self) -> bool:
        return self.status is not Status.STOPPED and self.phase is not Phase.IDLE


@runtime_checkable
class Ticker(Protocol):
    """Minimal timer abstraction so tests can drive the engine by hand."""

    def start(self, callback: Callable[[], None]) -> None: ...

    def stop(self) -> None: ...


class _QtTicker:
    """A ``QTimer`` that calls back on the Qt event loop."""

    def __init__(self, parent: QObject | None = None, interval_ms: int = TICK_INTERVAL_MS) -> None:
        self._callback: Callable[[], None] | None = None
        self._timer = QTimer(parent)
        self._timer.setInterval(interval_ms)
        self._timer.setTimerType(  # avoid drift caused by coalescing
            self._timer.timerType().CoarseTimer
        )
        self._timer.timeout.connect(self._fire)

    def _fire(self) -> None:
        if self._callback is not None:
            self._callback()

    def start(self, callback: Callable[[], None]) -> None:
        self._callback = callback
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()


class _NullTicker:
    """Used when no Qt application exists (e.g. pure domain tests)."""

    def start(self, callback: Callable[[], None]) -> None:
        self._callback = callback

    def stop(self) -> None:
        pass


class PomodoroEngine(QObject):
    """Phase state machine with drift-free countdown."""

    ticked = pyqtSignal(Session)  # type: ignore[call-arg]
    phase_changed = pyqtSignal(Phase, Phase)  # type: ignore[call-arg]
    phase_completed = pyqtSignal(Session)  # type: ignore[call-arg]
    status_changed = pyqtSignal(Status)  # type: ignore[call-arg]

    def __init__(
        self,
        config: Config | None = None,
        clock: Callable[[], float] = time.monotonic,
        ticker: Ticker | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._config = config or Config()
        self._clock = clock
        if ticker is not None:
            self._ticker: Ticker = ticker
        elif QCoreApplication.instance() is None:
            self._ticker = _NullTicker()
        else:
            self._ticker = _QtTicker(self)

        self._phase: Phase = Phase.IDLE
        self._status: Status = Status.STOPPED
        self._duration_s: float = 0.0
        self._elapsed_before_pause: float = 0.0
        self._base_clock: float = 0.0
        self._completed_focus: int = 0
        self._in_transition: bool = False

    # -- inspection --------------------------------------------------------

    @property
    def config(self) -> Config:
        return self._config

    @property
    def phase(self) -> Phase:
        return self._phase

    @property
    def status(self) -> Status:
        return self._status

    @property
    def completed_focus(self) -> int:
        return self._completed_focus

    def elapsed_s(self) -> float:
        if self._status is Status.RUNNING:
            return self._elapsed_before_pause + max(0.0, self._clock() - self._base_clock)
        return self._elapsed_before_pause

    def remaining_s(self) -> float:
        return max(0.0, min(self._duration_s, self._duration_s - self.elapsed_s()))

    def session(self) -> Session:
        return Session(
            phase=self._phase,
            status=self._status,
            duration_s=self._duration_s,
            remaining_s=self.remaining_s(),
            completed_focus=self._completed_focus,
        )

    # -- lifecycle ---------------------------------------------------------

    def start(self, phase: Phase = Phase.FOCUS) -> None:
        """Begin ``phase`` from the top. No-op for ``Phase.IDLE``."""
        if phase is Phase.IDLE:
            self.stop()
            return
        self._begin(phase, running=True)

    def pause(self) -> None:
        if self._status is not Status.RUNNING:
            return
        self._elapsed_before_pause = self.elapsed_s()
        self._status = Status.PAUSED
        self._ticker.stop()
        log.debug("paused at %.1fs elapsed", self._elapsed_before_pause)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())

    def resume(self) -> None:
        if self._status is not Status.PAUSED:
            return
        self._base_clock = self._clock()
        self._status = Status.RUNNING
        self._ticker.start(self.tick)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())

    def reset(self) -> None:
        """Restart the current phase from full duration (counters untouched)."""
        if self._phase is Phase.IDLE:
            return
        self._elapsed_before_pause = 0.0
        self._duration_s = float(self._config.duration_for(self._phase))
        self._ticker.stop()
        self._status = Status.STOPPED
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())

    def stop(self) -> None:
        """Return to IDLE without touching the cycle counter."""
        was_idle = self._phase is Phase.IDLE and self._status is Status.STOPPED
        self._ticker.stop()
        self._phase = Phase.IDLE
        self._status = Status.STOPPED
        self._duration_s = 0.0
        self._elapsed_before_pause = 0.0
        if not was_idle:
            self.phase_changed.emit(Phase.IDLE, Phase.IDLE)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())

    def reset_cycle(self) -> None:
        """Forget completed focus sessions (menu: Reset cycle)."""
        self._completed_focus = 0
        self.ticked.emit(self.session())

    def skip(self) -> None:
        """End the current phase early. Skipped focus sessions are not counted."""
        if self._phase is Phase.IDLE:
            return
        old = self._phase
        self._advance(old, counted=False)

    # -- driving -----------------------------------------------------------

    def tick(self) -> None:
        """Advance one UI frame. Called by the ticker; safe to call by hand."""
        if self._status is not Status.RUNNING:
            return
        self.ticked.emit(self.session())
        if self.remaining_s() <= 0.0:
            self._complete()

    def recheck(self) -> None:
        """Recompute after sleep/hibernate or a clock jump."""
        if self._status is not Status.RUNNING:
            self.ticked.emit(self.session())
            return
        if self.remaining_s() <= 0.0:
            self._complete()
        else:
            self.ticked.emit(self.session())

    # -- configuration -----------------------------------------------------

    def apply_config(self, config: Config) -> None:
        """Adopt new settings. The running phase keeps its duration (FR-4.3)."""
        self._config = config
        if self._phase is not Phase.IDLE and self._status is Status.STOPPED:
            # Nothing is in flight, so a pending phase adopts the new duration.
            self._duration_s = float(config.duration_for(self._phase))
            self._elapsed_before_pause = 0.0
            self.ticked.emit(self.session())

    # -- snapshot / restore ------------------------------------------------

    def snapshot(self) -> dict[str, object]:
        return {
            "version": SNAPSHOT_VERSION,
            "phase": self._phase.value,
            "status": self._status.value,
            "duration_s": int(self._duration_s),
            "remaining_s": round(self.remaining_s(), 1),
            "completed_focus": self._completed_focus,
            "saved_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

    def restore(self, data: dict[str, object]) -> bool:
        """Adopt a snapshot. Never auto-runs: a running snapshot restores paused."""
        phase = Phase.coerce(data.get("phase"))
        status = Status.coerce(data.get("status"))
        if phase is None or phase is Phase.IDLE or status is None:
            return False

        duration = _as_int(data.get("duration_s"))
        remaining = _as_float(data.get("remaining_s"))
        completed = _as_int(data.get("completed_focus", 0))
        if duration is None or remaining is None or completed is None:
            return False

        if duration <= 0 or remaining <= 0:
            return False

        saved_at = _parse_when(data.get("saved_at"))
        if saved_at is None:
            return False
        if datetime.now().astimezone() - saved_at > RESTORE_MAX_AGE:
            return False

        self._ticker.stop()
        self._phase = phase
        self._duration_s = float(duration)
        self._elapsed_before_pause = max(0.0, min(float(duration), duration - remaining))
        self._completed_focus = max(0, completed)
        self._status = Status.PAUSED if status is Status.RUNNING else Status.STOPPED
        self.phase_changed.emit(Phase.IDLE, phase)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())
        log.info("restored %s with %.0fs remaining", phase.value, self.remaining_s())
        return True

    # -- internals ---------------------------------------------------------

    def _begin(self, phase: Phase, running: bool) -> None:
        old = self._phase
        self._phase = phase
        self._duration_s = float(self._config.duration_for(phase))
        self._elapsed_before_pause = 0.0
        self._base_clock = self._clock()
        self._status = Status.RUNNING if running else Status.STOPPED
        if running:
            self._ticker.start(self.tick)
        else:
            self._ticker.stop()
        if old is not phase:
            self.phase_changed.emit(old, phase)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())

    def _complete(self) -> None:
        """Finish the current phase exactly once."""
        if self._in_transition:
            return
        self._in_transition = True
        try:
            old = self._phase
            ended = Session(
                phase=old,
                status=Status.RUNNING,
                duration_s=self._duration_s,
                remaining_s=0.0,
                completed_focus=self._completed_focus,
            )
            self._advance(old, counted=True, ended=ended)
        finally:
            self._in_transition = False

    def _advance(self, old: Phase, *, counted: bool, ended: Session | None = None) -> None:
        """Move to the phase that follows ``old`` and apply auto-start rules."""
        if counted:
            if old is Phase.FOCUS:
                self._completed_focus += 1
            elif old is Phase.LONG_BREAK:
                self._completed_focus = 0
        if old is Phase.LONG_BREAK and not counted:
            # Skipping a long break still closes the cycle, otherwise the very
            # next focus session would immediately trigger another one.
            self._completed_focus = 0

        next_phase = self._next_phase(old)
        auto_start = (
            self._config.auto_start_breaks if old is Phase.FOCUS else self._config.auto_start_focus
        )

        self._ticker.stop()
        self._phase = next_phase
        self._duration_s = float(self._config.duration_for(next_phase))
        self._elapsed_before_pause = 0.0
        self._base_clock = self._clock()
        self._status = Status.RUNNING if auto_start else Status.STOPPED
        if auto_start:
            self._ticker.start(self.tick)

        if ended is not None:
            self.phase_completed.emit(ended)
        self.phase_changed.emit(old, next_phase)
        self.status_changed.emit(self._status)
        self.ticked.emit(self.session())
        log.info(
            "%s -> %s (%s, %s)",
            old.value,
            next_phase.value,
            self._status.value,
            "counted" if counted else "skipped",
        )

    def _next_phase(self, old: Phase) -> Phase:
        if old is Phase.FOCUS:
            interval = max(1, self._config.long_break_interval)
            if self._completed_focus > 0 and self._completed_focus % interval == 0:
                return Phase.LONG_BREAK
            return Phase.SHORT_BREAK
        if old in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            return Phase.FOCUS
        return Phase.FOCUS


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_when(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


def toggle(engine: PomodoroEngine) -> None:
    """Start, pause, or resume depending on the current state.

    Shared by the tray menu action and the timer window button so both behave
    identically.
    """
    session = engine.session()
    if session.status is Status.RUNNING:
        engine.pause()
    elif session.status is Status.PAUSED:
        engine.resume()
    elif session.phase is Phase.IDLE:
        engine.start(Phase.FOCUS)
    else:
        engine.start(session.phase)
