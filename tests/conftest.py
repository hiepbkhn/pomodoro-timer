"""Shared pytest fixtures."""

from __future__ import annotations

import logging
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from pomodoro import logging_setup, paths


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Redirect all application data into a temporary directory."""
    monkeypatch.setenv(paths.DATA_DIR_ENV, str(tmp_path / "data"))
    paths.reset_cache()
    yield paths.data_dir()
    paths.reset_cache()


@pytest.fixture(autouse=True)
def _isolate_logging(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep logging/excepthook state from leaking between tests."""
    root = logging.getLogger()
    saved_handlers = list(root.handlers)
    saved_hook = sys.excepthook
    logging_setup._configured = False
    logging_setup._hook_installed = False
    logging_setup._dialog_shown = False
    # Never open a real (even non-modal) dialog during tests.
    monkeypatch.setattr(logging_setup, "_show_error_dialog", lambda exc: None)
    yield
    for handler in list(root.handlers):
        if handler not in saved_handlers:
            root.removeHandler(handler)
            handler.close()
    sys.excepthook = saved_hook
    logging_setup._configured = False
    logging_setup._hook_installed = False
