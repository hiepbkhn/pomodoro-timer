"""User configuration: defaults, validation, and (de)serialisation."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

ALLOWED_THEMES: Final[frozenset[str]] = frozenset({"system", "light", "dark"})
ALLOWED_PROGRESS_STYLES: Final[frozenset[str]] = frozenset({"elapsed", "remaining"})

#: Inclusive (min, max) bounds for the numeric options, in minutes / sessions.
RANGES: Final[dict[str, tuple[int, int]]] = {
    "focus_min": (1, 180),
    "short_break_min": (1, 60),
    "long_break_min": (1, 120),
    "long_break_interval": (2, 12),
}

SCHEMA_VERSION: Final[int] = 1


@dataclass(frozen=True)
class Config:
    """Immutable snapshot of everything the user can configure."""

    focus_min: int = 25
    short_break_min: int = 5
    long_break_min: int = 15
    long_break_interval: int = 4
    auto_start_breaks: bool = True
    auto_start_focus: bool = False
    sound_enabled: bool = True
    notifications_enabled: bool = True
    show_tray_minutes: bool = True
    progress_style: str = "elapsed"
    theme: str = "system"
    timer_window_enabled: bool = True
    timer_window_always_on_top: bool = True
    show_in_taskbar: bool = False
    start_minimized: bool = False
    hotkeys_enabled: bool = True
    window_pos: tuple[int, int] | None = None
    version: int = field(default=SCHEMA_VERSION)

    # -- durations ---------------------------------------------------------

    @property
    def focus_seconds(self) -> int:
        return self.focus_min * 60

    @property
    def short_break_seconds(self) -> int:
        return self.short_break_min * 60

    @property
    def long_break_seconds(self) -> int:
        return self.long_break_min * 60

    def duration_for(self, phase: object) -> int:
        """Seconds configured for a phase (accepts a ``Phase`` or its string value)."""
        key = str(getattr(phase, "value", phase))
        return {
            "focus": self.focus_seconds,
            "short_break": self.short_break_seconds,
            "long_break": self.long_break_seconds,
        }.get(key, 0)

    # -- validation --------------------------------------------------------

    def clamp(self) -> Config:
        """Return a copy with numeric options forced into their legal ranges."""
        changes: dict[str, int] = {}
        for name, (low, high) in RANGES.items():
            value = getattr(self, name)
            changes[name] = max(low, min(high, value))
        return dataclasses.replace(self, **changes)  # type: ignore[arg-type]

    def is_valid(self) -> bool:
        return self == self.clamp()

    def replace_validated(self, **changes: Any) -> Config:
        """``dataclasses.replace`` that also clamps / normalises the result."""
        raw = dataclasses.asdict(self)
        raw.update(changes)
        return Config.from_dict(raw)

    # -- serialisation -----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        pos = list(self.window_pos) if self.window_pos else None
        return {
            "version": self.version,
            "focus_min": self.focus_min,
            "short_break_min": self.short_break_min,
            "long_break_min": self.long_break_min,
            "long_break_interval": self.long_break_interval,
            "auto_start_breaks": self.auto_start_breaks,
            "auto_start_focus": self.auto_start_focus,
            "sound_enabled": self.sound_enabled,
            "notifications_enabled": self.notifications_enabled,
            "show_tray_minutes": self.show_tray_minutes,
            "progress_style": self.progress_style,
            "theme": self.theme,
            "timer_window_enabled": self.timer_window_enabled,
            "timer_window_always_on_top": self.timer_window_always_on_top,
            "show_in_taskbar": self.show_in_taskbar,
            "start_minimized": self.start_minimized,
            "hotkeys_enabled": self.hotkeys_enabled,
            "window_pos": pos,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Config:
        """Build a :class:`Config` from untrusted JSON. Never raises."""
        defaults = cls()
        values: dict[str, Any] = {}

        for name, (low, high) in RANGES.items():
            value = raw.get(name, getattr(defaults, name))
            if isinstance(value, bool) or not isinstance(value, int):
                value = getattr(defaults, name)
            values[name] = max(low, min(high, value))

        for name in (
            "auto_start_breaks",
            "auto_start_focus",
            "sound_enabled",
            "notifications_enabled",
            "show_tray_minutes",
            "timer_window_enabled",
            "timer_window_always_on_top",
            "show_in_taskbar",
            "start_minimized",
            "hotkeys_enabled",
        ):
            value = raw.get(name, getattr(defaults, name))
            values[name] = value if isinstance(value, bool) else getattr(defaults, name)

        style = raw.get("progress_style", defaults.progress_style)
        values["progress_style"] = style if style in ALLOWED_PROGRESS_STYLES else "elapsed"

        theme = raw.get("theme", defaults.theme)
        values["theme"] = theme if theme in ALLOWED_THEMES else "system"

        values["window_pos"] = _coerce_pos(raw.get("window_pos"))

        version = raw.get("version", SCHEMA_VERSION)
        if isinstance(version, bool) or not isinstance(version, int):
            version = SCHEMA_VERSION
        values["version"] = version

        return cls(**values)


def _coerce_pos(value: Any) -> tuple[int, int] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    x, y = value
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if not isinstance(x, int) or not isinstance(y, int):
        return None
    return (x, y)
