"""Atomic JSON persistence with corrupt-file recovery."""

from __future__ import annotations

import json
import logging
import os
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


def backup_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".bak")


def read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object, returning ``None`` if missing or unusable.

    A corrupt file is preserved as ``<name>.bak`` instead of being silently lost.
    """
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        log.warning("Cannot read %s (%s); keeping a backup and using defaults", path, exc)
        try:
            shutil.copy2(path, backup_path(path))
        except OSError:
            log.warning("Could not back up %s", path)
        return None

    if not isinstance(data, dict):
        log.warning("%s did not contain a JSON object; ignoring", path)
        try:
            shutil.copy2(path, backup_path(path))
        except OSError:
            pass
        return None
    return data


def write_json(path: Path, data: Mapping[str, Any]) -> bool:
    """Write ``data`` atomically (temp file in the same directory + ``os.replace``)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        return True
    except OSError as exc:
        log.error("Cannot write %s: %s", path, exc)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


class FileStore:
    """A JSON document bound to one path, with a default value."""

    def __init__(self, path: Path, default: dict[str, Any] | None = None) -> None:
        self.path = path
        self._default: dict[str, Any] = dict(default or {})

    def load(self) -> dict[str, Any]:
        data = read_json(self.path)
        if data is None:
            return dict(self._default)
        return data

    def save(self, data: Mapping[str, Any]) -> bool:
        return write_json(self.path, data)
