from __future__ import annotations

import wave
from pathlib import Path

import pytest

from pomodoro import sound


def test_chime_file_is_a_valid_wav(tmp_path: Path) -> None:
    target = tmp_path / "chime.wav"
    result = sound.build_chime_file(target)
    assert result == target
    with wave.open(str(target), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() == 44_100
        assert handle.getnframes() > 44_100 * 0.5  # over half a second


def test_chime_generation_is_idempotent(tmp_path: Path) -> None:
    target = tmp_path / "chime.wav"
    sound.build_chime_file(target)
    first = target.stat().st_mtime_ns
    sound.build_chime_file(target)
    assert target.stat().st_mtime_ns == first


def test_chime_regenerates_a_truncated_file(tmp_path: Path) -> None:
    target = tmp_path / "chime.wav"
    target.write_bytes(b"RIFF")
    sound.build_chime_file(target)
    assert target.stat().st_size > 44


def test_play_disabled_is_a_noop(tmp_path: Path) -> None:
    assert sound.play_chime(False) is False


@pytest.mark.skipif(not sound.IS_WINDOWS, reason="needs winsound")
def test_play_calls_winsound_asynchronously(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import winsound

    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        winsound, "PlaySound", lambda path, flags: calls.append((path, flags))
    )
    monkeypatch.setattr(sound.paths, "chime_path", lambda: tmp_path / "chime.wav")
    monkeypatch.setattr(sound, "_warned", False)

    assert sound.play_chime(True) is True
    assert len(calls) == 1
    path, flags = calls[0]
    assert path.endswith("chime.wav")
    assert flags & winsound.SND_ASYNC
    assert flags & winsound.SND_NODEFAULT


@pytest.mark.skipif(not sound.IS_WINDOWS, reason="needs winsound")
def test_play_failure_is_swallowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import winsound

    def boom(path: str, flags: int) -> None:
        raise RuntimeError("no audio device")

    monkeypatch.setattr(winsound, "PlaySound", boom)
    monkeypatch.setattr(sound.paths, "chime_path", lambda: tmp_path / "chime.wav")
    monkeypatch.setattr(sound, "_warned", False)
    assert sound.play_chime(True) is False


def test_non_windows_is_silent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sound, "IS_WINDOWS", False)
    monkeypatch.setattr(sound.paths, "chime_path", lambda: tmp_path / "chime.wav")
    assert sound.play_chime(True) is False
