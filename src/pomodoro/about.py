"""About dialog with version and data-folder diagnostics."""

from __future__ import annotations

import os
import platform

from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pomodoro import __version__, paths


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About Pomodoro Timer")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        title = QLabel(f"<b>Pomodoro Timer</b> {__version__}", self)
        layout.addWidget(title)

        details = QLabel(
            f"PyQt6 {PYQT_VERSION_STR} - Qt {QT_VERSION_STR}<br>"
            f"Python {platform.python_version()} - Windows<br><br>"
            f"Data folder:<br><code>{paths.data_dir()}</code>",
            self,
        )
        details.setTextFormat(Qt.TextFormat.RichText)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.setWordWrap(True)
        layout.addWidget(details)

        row = QVBoxLayout()
        open_logs = QPushButton("Open log folder", self)
        open_logs.clicked.connect(self._open_logs)
        row.addWidget(open_logs)
        layout.addLayout(row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _open_logs(self) -> None:
        try:
            os.startfile(str(paths.log_dir()))
        except OSError:
            pass
