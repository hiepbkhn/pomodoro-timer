from __future__ import annotations

import pytest
from PyQt6.QtGui import QColor

from pomodoro.engine import Phase, Status
from pomodoro.icon import (
    COLOR_FOCUS,
    COLOR_LONG_BREAK,
    COLOR_SHORT_BREAK,
    ICON_SIZES,
    IconCache,
    phase_color,
    render_pixmap,
)

SIZES = (16, 24, 32, 48, 64)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("phase", list(Phase))
@pytest.mark.parametrize("status", list(Status))
def test_every_state_renders(qapp, phase: Phase, status: Status, size: int) -> None:
    pix = render_pixmap(phase, status, 0.4, 17, size)
    assert not pix.isNull()
    assert pix.width() == size and pix.height() == size


def test_rendered_icon_has_visible_pixels(qapp) -> None:
    pix = render_pixmap(Phase.FOCUS, Status.RUNNING, 0.5, 12, 32)
    image = pix.toImage()
    opaque = sum(
        1
        for x in range(image.width())
        for y in range(image.height())
        if QColor(image.pixel(x, y)).alpha() > 0
    )
    assert opaque > 50


def test_progress_changes_the_drawing(qapp) -> None:
    empty = render_pixmap(Phase.FOCUS, Status.RUNNING, 0.0, None, 32).toImage()
    full = render_pixmap(Phase.FOCUS, Status.RUNNING, 1.0, None, 32).toImage()
    assert empty != full


def test_paused_differs_from_running(qapp) -> None:
    running = render_pixmap(Phase.FOCUS, Status.RUNNING, 0.5, None, 32).toImage()
    paused = render_pixmap(Phase.FOCUS, Status.PAUSED, 0.5, None, 32).toImage()
    assert running != paused


def test_minutes_text_changes_the_drawing(qapp) -> None:
    without = render_pixmap(Phase.FOCUS, Status.RUNNING, 0.5, None, 32).toImage()
    with_text = render_pixmap(Phase.FOCUS, Status.RUNNING, 0.5, 17, 32).toImage()
    assert without != with_text


def test_phase_colors_are_distinct() -> None:
    assert len({COLOR_FOCUS.name(), COLOR_SHORT_BREAK.name(), COLOR_LONG_BREAK.name()}) == 3
    assert phase_color(Phase.FOCUS) is COLOR_FOCUS
    assert phase_color(Phase.SHORT_BREAK) is COLOR_SHORT_BREAK
    assert phase_color(Phase.LONG_BREAK) is COLOR_LONG_BREAK


def test_cache_hits_and_clear(qapp) -> None:
    cache = IconCache()
    args = (Phase.FOCUS, Status.RUNNING, 0.25, 1200.0, 1500.0, True, "elapsed")
    first = cache.icon_for(*args)  # type: ignore[arg-type]
    second = cache.icon_for(*args)  # type: ignore[arg-type]
    assert len(cache._cache) == 1
    assert first.cacheKey() == second.cacheKey()
    second = cache.icon_for(Phase.FOCUS, Status.RUNNING, 0.3, 1200.0, 1500.0, True, "elapsed")
    assert len(cache._cache) == 2
    cache.clear()
    assert len(cache._cache) == 0


def test_icon_includes_multiple_pixmap_sizes(qapp) -> None:
    cache = IconCache()
    icon = cache.icon_for(Phase.FOCUS, Status.RUNNING, 0.5, 900.0, 1500.0, True, "elapsed")
    sizes = sorted(s.width() for s in icon.availableSizes())
    assert sizes == sorted(ICON_SIZES)


def test_remaining_style_inverts_progress(qapp) -> None:
    cache = IconCache()
    elapsed = cache.icon_for(Phase.FOCUS, Status.RUNNING, 0.25, 1100.0, 1500.0, False, "elapsed")
    remaining = cache.icon_for(
        Phase.FOCUS, Status.RUNNING, 0.25, 1100.0, 1500.0, False, "remaining"
    )
    assert elapsed.cacheKey() != remaining.cacheKey()


def test_cache_stays_bounded(qapp) -> None:
    cache = IconCache(max_entries=4)
    for step in range(10):
        cache.icon_for(Phase.FOCUS, Status.RUNNING, step / 10, 100.0, 1500.0, False)
    assert len(cache._cache) <= 4
