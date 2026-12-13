from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from pomodoro.stats import HISTORY_LIMIT, StatsStore


class Day:
    """Controllable 'today' provider."""

    def __init__(self, day: date | None = None) -> None:
        self.value = day or date(2026, 12, 13)

    def __call__(self) -> date:
        return self.value

    def next_day(self) -> None:
        self.value += timedelta(days=1)


@pytest.fixture()
def store(tmp_path: Path) -> tuple[StatsStore, Day, Path]:
    day = Day()
    path = tmp_path / "stats.json"
    return StatsStore(path=path, today=day, autosave_ms=100), day, path


def test_starts_empty(store) -> None:  # type: ignore[no-untyped-def]
    stats, _, _ = store
    assert stats.completed == 0
    assert stats.summary_line() == "Today: no pomodoros yet"


def test_add_focus_counts_and_accumulates(store) -> None:  # type: ignore[no-untyped-def]
    stats, _, _ = store
    stats.add_focus(1500)
    stats.add_focus(1500)
    stats.add_focus(900)
    assert stats.completed == 3
    assert stats.focus_seconds == 3900
    assert stats.summary_line() == "Today: 3 pomodoros · 1h 05m focused"


def test_single_pomodoro_reads_naturally(store) -> None:  # type: ignore[no-untyped-def]
    stats, _, _ = store
    stats.add_focus(60)
    assert stats.summary_line() == "Today: 1 pomodoro · 1m focused"


def test_breaks_are_tracked_separately(store) -> None:  # type: ignore[no-untyped-def]
    stats, _, path = store
    stats.add_break(300)
    stats.flush()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["current"]["break_seconds"] == 300
    assert data["current"]["completed"] == 0


def test_rollover_archives_yesterday(store) -> None:  # type: ignore[no-untyped-def]
    stats, day, _path = store
    stats.add_focus(1500)
    stats.add_focus(1500)
    stats.flush()

    day.next_day()
    assert stats.completed == 0
    history = stats.history()
    assert len(history) == 1
    assert history[0]["date"] == "2026-12-13"
    assert history[0]["completed"] == 2


def test_history_is_capped(store) -> None:  # type: ignore[no-untyped-def]
    stats, day, _ = store
    for _ in range(HISTORY_LIMIT + 5):
        stats.add_focus(60)
        day.next_day()
    assert len(stats.history()) == HISTORY_LIMIT
    assert stats.history()[-1]["date"] == "2027-01-16"


def test_clock_moving_backwards_is_ignored(store) -> None:  # type: ignore[no-untyped-def]
    stats, day, _ = store
    stats.add_focus(60)
    day.value -= timedelta(days=1)
    assert stats.completed == 1
    assert stats.history() == []


def test_persists_and_reloads(tmp_path: Path) -> None:
    path = tmp_path / "stats.json"
    day = Day()
    first = StatsStore(path=path, today=day)
    first.add_focus(1500)
    first.add_break(300)
    assert first.flush()

    second = StatsStore(path=path, today=day)
    assert second.completed == 1
    assert second.focus_seconds == 1500


def test_corrupt_file_falls_back_to_empty(tmp_path: Path) -> None:
    path = tmp_path / "stats.json"
    path.write_text("not json", encoding="utf-8")
    stats = StatsStore(path=path, today=Day())
    assert stats.completed == 0
    assert (tmp_path / "stats.json.bak").exists()


def test_malformed_counters_are_ignored(tmp_path: Path) -> None:
    path = tmp_path / "stats.json"
    path.write_text(
        json.dumps({"current": {"date": "2026-12-13", "completed": "many"}}), encoding="utf-8"
    )
    stats = StatsStore(path=path, today=Day())
    assert stats.completed == 0


def test_malformed_history_entries_are_dropped(tmp_path: Path) -> None:
    path = tmp_path / "stats.json"
    path.write_text(
        json.dumps(
            {
                "current": {"date": "2026-12-13", "completed": 1},
                "history": [{"date": "2026-12-12"}, "junk", 5],
            }
        ),
        encoding="utf-8",
    )
    stats = StatsStore(path=path, today=Day())
    assert len(stats.history()) == 1
