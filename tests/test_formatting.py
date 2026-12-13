from __future__ import annotations

import pytest

from pomodoro.formatting import format_clock, format_duration, percent, tray_minutes


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "00:00"),
        (0.2, "00:01"),
        (1, "00:01"),
        (59.1, "01:00"),
        (60, "01:00"),
        (1499.7, "25:00"),
        (1500, "25:00"),
        (3599, "59:59"),
        (3600, "60:00"),
        (-5, "00:00"),
    ],
)
def test_format_clock(seconds: float, expected: str) -> None:
    assert format_clock(seconds) == expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "0m"), (59, "0m"), (60, "1m"), (4500, "1h 15m"), (7200, "2h 00m")],
)
def test_format_duration(seconds: float, expected: str) -> None:
    assert format_duration(seconds) == expected


def test_tray_minutes_rounds_up() -> None:
    assert tray_minutes(1500) == 25
    assert tray_minutes(1499) == 25
    assert tray_minutes(60) == 1
    assert tray_minutes(0.1) == 1
    assert tray_minutes(0) == 0


def test_percent() -> None:
    assert percent(0.456) == "46%"
    assert percent(-1) == "0%"
    assert percent(2) == "100%"
