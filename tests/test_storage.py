from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pytest

from pomodoro import storage


def test_missing_file_returns_none(tmp_path: Path) -> None:
    assert storage.read_json(tmp_path / "nope.json") is None


def test_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    data = {"a": 1, "b": [1, 2], "c": "héllo"}
    assert storage.write_json(path, data)
    assert storage.read_json(path) == data


def test_write_is_pretty_and_utf8(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    storage.write_json(path, {"name": "héllo"})
    text = path.read_text(encoding="utf-8")
    assert "\n  " in text
    assert "héllo" in text
    assert text.endswith("\n")


def test_corrupt_file_is_backed_up(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert storage.read_json(path) is None
    backup = storage.backup_path(path)
    assert backup.exists()
    assert backup.read_text(encoding="utf-8") == "{not json"
    assert path.exists(), "the original must not be deleted"
    assert "Cannot read" in caplog.text


def test_non_object_json_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert storage.read_json(path) is None
    assert storage.backup_path(path).exists()


def test_write_failure_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "x.json"

    def boom(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with caplog.at_level(logging.ERROR):
        assert storage.write_json(path, {"a": 1}) is False
    assert not path.exists()
    assert "disk full" in caplog.text


def test_no_temp_file_left_behind(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    storage.write_json(path, {"a": 1})
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_file_store_default_and_save(tmp_path: Path) -> None:
    store = storage.FileStore(tmp_path / "doc.json", default={"k": 1})
    assert store.load() == {"k": 1}
    assert store.save({"k": 2})
    assert store.load() == {"k": 2}
    # The default dict must not be shared/mutated by callers.
    assert store.load() is not store.load()


def test_file_store_creates_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "nested" / "doc.json"
    assert storage.write_json(path, {"ok": json.loads("true")})
    assert path.exists()
