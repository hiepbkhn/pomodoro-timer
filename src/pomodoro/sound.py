"""Audible chime: generated on first use, played asynchronously on Windows."""

from __future__ import annotations

import array
import logging
import math
import os
import sys
import wave
from pathlib import Path
from typing import Final

from pomodoro import paths

log = logging.getLogger(__name__)

SAMPLE_RATE: Final[int] = 44_100
AMPLITUDE: Final[float] = 0.32
FADE_S: Final[float] = 0.015
TONES: Final[tuple[tuple[float, int], ...]] = ((880.0, 300), (1318.5, 420))
IS_WINDOWS: Final[bool] = sys.platform == "win32"

_warned = False


def build_chime_file(path: Path | None = None) -> Path:
    """Synthesise the default two-tone chime as a 16-bit mono WAV."""
    destination = path or paths.chime_path()
    if destination.exists() and destination.stat().st_size > 44:
        return destination

    samples = array.array("h")
    fade = int(SAMPLE_RATE * FADE_S)
    for frequency, duration_ms in TONES:
        count = int(SAMPLE_RATE * duration_ms / 1000)
        for index in range(count):
            envelope = 1.0
            if index < fade:
                envelope = index / fade
            elif index > count - fade:
                envelope = max(0.0, (count - index) / fade)
            value = AMPLITUDE * envelope * math.sin(2 * math.pi * frequency * index / SAMPLE_RATE)
            samples.append(int(32_767 * value))

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(samples.tobytes())
    os.replace(tmp, destination)
    log.debug("generated chime at %s", destination)
    return destination


def play_chime(enabled: bool = True) -> bool:
    """Play the chime if enabled. Returns ``True`` when a sound was started."""
    global _warned
    if not enabled:
        return False
    try:
        path = build_chime_file()
    except OSError as exc:
        if not _warned:
            _warned = True
            log.warning("Cannot prepare chime: %s", exc)
        return False

    if not IS_WINDOWS:
        return False

    try:
        import winsound

        winsound.PlaySound(
            str(path),
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
        )
        return True
    except (RuntimeError, OSError) as exc:
        if not _warned:
            _warned = True
            log.warning("Cannot play chime (audio device?): %s", exc)
        return False
