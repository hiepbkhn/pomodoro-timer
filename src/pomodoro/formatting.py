"""Human-readable time formatting shared by the tray, window, and notifications."""

from __future__ import annotations

import math


def format_clock(seconds: float) -> str:
    """Render ``seconds`` as ``MM:SS``, rounding up so 0.2 s still shows ``00:01``."""
    total = max(0, math.ceil(seconds))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def format_duration(seconds: float) -> str:
    """Render a duration as ``1h 15m`` / ``45m`` / ``0m``."""
    minutes = int(max(0, seconds)) // 60
    hours, mins = divmod(minutes, 60)
    if hours:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m"


def tray_minutes(remaining_s: float) -> int:
    """Whole minutes to draw inside the tray icon (rounds up)."""
    return max(0, math.ceil(remaining_s / 60))


def percent(progress: float) -> str:
    return f"{max(0.0, min(1.0, progress)) * 100:.0f}%"
