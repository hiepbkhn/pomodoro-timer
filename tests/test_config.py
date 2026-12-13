from __future__ import annotations

import dataclasses

import pytest

from pomodoro.config import ALLOWED_PROGRESS_STYLES, ALLOWED_THEMES, Config


def test_defaults_match_spec() -> None:
    cfg = Config()
    assert cfg.focus_min == 25
    assert cfg.short_break_min == 5
    assert cfg.long_break_min == 15
    assert cfg.long_break_interval == 4
    assert cfg.auto_start_breaks is True
    assert cfg.auto_start_focus is False
    assert cfg.progress_style == "elapsed"
    assert cfg.theme == "system"


def test_duration_properties() -> None:
    cfg = Config(focus_min=30, short_break_min=7, long_break_min=20)
    assert cfg.focus_seconds == 1800
    assert cfg.short_break_seconds == 420
    assert cfg.long_break_seconds == 1200


@pytest.mark.parametrize(
    ("field", "raw", "expected"),
    [
        ("focus_min", 0, 1),
        ("focus_min", 9999, 180),
        ("short_break_min", 0, 1),
        ("long_break_min", -5, 1),
        ("long_break_interval", 1, 2),
        ("long_break_interval", 99, 12),
    ],
)
def test_numeric_values_are_clamped(field: str, raw: int, expected: int) -> None:
    cfg = Config.from_dict({field: raw})
    assert getattr(cfg, field) == expected


@pytest.mark.parametrize("bad", ["abc", None, 3.7, True])
def test_non_integer_falls_back_to_default(bad: object) -> None:
    cfg = Config.from_dict({"focus_min": bad})
    assert cfg.focus_min == 25


def test_bool_fields_require_real_booleans() -> None:
    cfg = Config.from_dict({"auto_start_breaks": "no", "sound_enabled": 0})
    assert cfg.auto_start_breaks is True
    assert cfg.sound_enabled is True


def test_unknown_strings_fall_back() -> None:
    cfg = Config.from_dict({"theme": "neon", "progress_style": "spiral"})
    assert cfg.theme in ALLOWED_THEMES and cfg.theme == "system"
    assert cfg.progress_style in ALLOWED_PROGRESS_STYLES
    assert cfg.progress_style == "elapsed"


def test_unknown_keys_are_ignored() -> None:
    cfg = Config.from_dict({"nonsense": 1, "focus_min": 30})
    assert cfg.focus_min == 30
    assert "nonsense" not in cfg.to_dict()


def test_window_pos_parsing() -> None:
    assert Config.from_dict({"window_pos": [10, 20]}).window_pos == (10, 20)
    assert Config.from_dict({"window_pos": [10]}).window_pos is None
    assert Config.from_dict({"window_pos": "x"}).window_pos is None
    assert Config.from_dict({"window_pos": [1.5, 2]}).window_pos is None
    assert Config.from_dict({"window_pos": None}).window_pos is None


def test_roundtrip() -> None:
    cfg = Config(
        focus_min=50,
        short_break_min=10,
        long_break_min=25,
        long_break_interval=3,
        auto_start_focus=True,
        theme="dark",
        window_pos=(-100, 40),
    )
    assert Config.from_dict(cfg.to_dict()) == cfg


def test_to_dict_key_order_is_stable() -> None:
    keys = list(Config().to_dict())
    assert keys[0] == "version"
    assert keys.index("focus_min") < keys.index("short_break_min")
    assert keys.index("theme") < keys.index("timer_window_enabled")


def test_clamp_and_is_valid() -> None:
    bad = Config(focus_min=1000)
    assert not bad.is_valid()
    good = bad.clamp()
    assert good.is_valid()
    assert good.focus_min == 180


def test_replace_validated_normalises() -> None:
    cfg = Config().replace_validated(focus_min=500, theme="nope")
    assert cfg.focus_min == 180
    assert cfg.theme == "system"


def test_config_is_immutable() -> None:
    cfg = Config()
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.focus_min = 10  # type: ignore[misc]
