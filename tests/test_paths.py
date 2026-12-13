from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import pytest

from pomodoro import logging_setup, paths


def test_paths_resolve_under_data_dir(data_dir: Path) -> None:
    assert paths.settings_path() == data_dir / "settings.json"
    assert paths.state_path() == data_dir / "state.json"
    assert paths.stats_path() == data_dir / "stats.json"
    assert paths.log_dir() == data_dir / "logs"
    assert paths.chime_path() == data_dir / "sounds" / "chime.wav"


def test_directories_are_created(data_dir: Path) -> None:
    assert paths.log_dir().is_dir()
    assert paths.sound_dir().is_dir()


def test_reset_cache_uses_new_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path / "one"))
    paths.reset_cache()
    assert paths.data_dir() == tmp_path / "one"

    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path / "two"))
    paths.reset_cache()
    assert paths.data_dir() == tmp_path / "two"


def test_logging_writes_rotating_file(data_dir: Path) -> None:
    logger = logging_setup.install_logging()
    logger.info("hello from test")
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_file = paths.log_dir() / "app.log"
    assert log_file.exists()
    assert "hello from test" in log_file.read_text(encoding="utf-8")


def test_logging_is_configured_once(data_dir: Path) -> None:
    logging_setup.install_logging()
    first = list(logging.getLogger().handlers)
    logging_setup.install_logging()
    assert list(logging.getLogger().handlers) == first


def test_debug_level_env(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POMODORO_DEBUG", "1")
    logging_setup.install_logging()
    assert logging.getLogger().level == logging.DEBUG


def test_excepthook_logs_without_app(data_dir: Path) -> None:
    logging_setup.install_logging()
    logging_setup.install_excepthook()
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    for handler in logging.getLogger().handlers:
        handler.flush()
    text = (paths.log_dir() / "app.log").read_text(encoding="utf-8")
    assert "boom" in text


def test_override_is_respected(data_dir: Path) -> None:
    assert paths.data_dir() == data_dir
    assert os.path.isdir(data_dir)
