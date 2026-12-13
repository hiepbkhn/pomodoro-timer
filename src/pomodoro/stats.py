"""Daily Pomodoro statistics with a 30-day rolling history."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from typing import Any

from PyQt6.QtCore import QCoreApplication, QObject, QTimer

from pomodoro import paths
from pomodoro.formatting import format_duration
from pomodoro.storage import FileStore

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
HISTORY_LIMIT = 30
AUTOSAVE_MS = 2_000


class StatsStore(QObject):
    """Counts completed sessions per day and keeps the last 30 days."""

    def __init__(
        self,
        path: Any = None,
        today: Callable[[], date] = date.today,
        autosave_ms: int = AUTOSAVE_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._store = FileStore(path or paths.stats_path())
        self._today = today
        self._current: dict[str, Any] = self._blank(self._today())
        self._history: list[dict[str, Any]] = []
        self._load()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(autosave_ms)
        self._timer.timeout.connect(self.flush)

    # -- reading -----------------------------------------------------------

    @property
    def completed(self) -> int:
        self._rollover()
        return int(self._current["completed"])

    @property
    def focus_seconds(self) -> int:
        self._rollover()
        return int(self._current["focus_seconds"])

    def summary_line(self) -> str:
        """One-line menu summary, e.g. ``Today: 3 pomodoros · 1h 15m focused``."""
        completed = self.completed
        if completed <= 0:
            return "Today: no pomodoros yet"
        noun = "pomodoro" if completed == 1 else "pomodoros"
        return f"Today: {completed} {noun} · {format_duration(self.focus_seconds)} focused"

    def history(self) -> list[dict[str, Any]]:
        self._rollover()
        return list(self._history)

    # -- writing -----------------------------------------------------------

    def add_focus(self, seconds: float) -> None:
        self._rollover()
        self._current["completed"] = int(self._current["completed"]) + 1
        self._current["focus_seconds"] = int(self._current["focus_seconds"]) + int(seconds)
        self._schedule()

    def add_break(self, seconds: float) -> None:
        self._rollover()
        self._current["break_seconds"] = int(self._current["break_seconds"]) + int(seconds)
        self._schedule()

    def flush(self) -> bool:
        """Write now. Returns ``False`` when the file could not be written."""
        return self._store.save(self._to_dict())

    # -- internals ---------------------------------------------------------

    def _blank(self, day: date) -> dict[str, Any]:
        return {
            "date": day.isoformat(),
            "completed": 0,
            "focus_seconds": 0,
            "break_seconds": 0,
        }

    def _rollover(self) -> None:
        today = self._today()
        current_day = str(self._current["date"])
        if today.isoformat() == current_day:
            return
        if today.isoformat() < current_day:
            log.warning("Clock moved backwards (%s < %s); not rolling over", today, current_day)
            return
        self._history.append(dict(self._current))
        if len(self._history) > HISTORY_LIMIT:
            del self._history[: len(self._history) - HISTORY_LIMIT]
        self._current = self._blank(today)
        self._schedule()

    def _schedule(self) -> None:
        if QCoreApplication.instance() is not None:
            self._timer.start()

    def _to_dict(self) -> dict[str, Any]:
        return {"version": SCHEMA_VERSION, "current": dict(self._current), "history": self._history}

    def _load(self) -> None:
        raw = self._store.load()
        current = raw.get("current")
        if not isinstance(current, dict) or not isinstance(current.get("date"), str):
            return
        try:
            self._current = {
                "date": str(current["date"]),
                "completed": max(0, int(current.get("completed", 0))),
                "focus_seconds": max(0, int(current.get("focus_seconds", 0))),
                "break_seconds": max(0, int(current.get("break_seconds", 0))),
            }
        except (TypeError, ValueError):
            log.warning("Ignoring malformed stats counters")
            self._current = self._blank(self._today())
            return

        history = raw.get("history")
        if isinstance(history, list):
            cleaned = [entry for entry in history if isinstance(entry, dict)]
            self._history = cleaned[-HISTORY_LIMIT:]
        self._rollover()
