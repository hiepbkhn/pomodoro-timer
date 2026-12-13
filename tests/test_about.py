from __future__ import annotations

from PyQt6.QtWidgets import QLabel

from pomodoro import __version__, paths
from pomodoro.about import AboutDialog


def test_about_shows_version_and_data_folder(qapp, data_dir) -> None:  # type: ignore[no-untyped-def]
    dialog = AboutDialog()
    texts = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert __version__ in texts
    assert str(paths.data_dir()) in texts
    assert "PyQt6" in texts


def test_about_opens_the_log_folder(qapp, data_dir, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    opened: list[str] = []
    monkeypatch.setattr("os.startfile", lambda path: opened.append(path))
    dialog = AboutDialog()
    dialog._open_logs()
    assert opened == [str(paths.log_dir())]
