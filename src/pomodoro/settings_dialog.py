"""Settings dialog: every option from the specification in one page."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pomodoro import paths
from pomodoro.config import ALLOWED_PROGRESS_STYLES, ALLOWED_THEMES, RANGES, Config
from pomodoro.engine import Phase

log = logging.getLogger(__name__)


class SettingsDialog(QDialog):
    """Edits a :class:`Config`. ``on_apply`` receives a validated config."""

    def __init__(
        self,
        config: Config,
        parent: QWidget | None = None,
        on_apply: Callable[[Config], None] | None = None,
        test_notification: Callable[[], None] | None = None,
        test_sound: Callable[[], None] | None = None,
        current_phase: Phase | None = None,
        autostart_get: Callable[[], bool] | None = None,
        autostart_set: Callable[[bool], bool] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pomodoro Timer - Settings")
        self.setMinimumWidth(430)
        self._on_apply = on_apply or (lambda _cfg: None)
        self._test_notification = test_notification
        self._test_sound = test_sound
        self._current_phase = current_phase
        self._autostart_get = autostart_get
        self._autostart_set = autostart_set
        self._draft = config
        self._initial = config
        self._suppress = False

        outer = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body = QWidget(scroll)
        self._form = QVBoxLayout(body)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        self._build_duration_group()
        self._build_behaviour_group()
        self._build_notification_group()
        self._build_appearance_group()
        self._build_window_group()
        self._build_startup_group()
        self._build_footer()
        self._form.addStretch(1)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Apply,
            parent=self,
        )
        self._buttons.accepted.connect(self._accept)
        self._buttons.rejected.connect(self.reject)
        apply_button = self._buttons.button(QDialogButtonBox.StandardButton.Apply)
        if apply_button is not None:
            apply_button.clicked.connect(self._apply_clicked)
        outer.addWidget(self._buttons)

        self.set_values(config)

    # -- construction ------------------------------------------------------

    def _spin(self, name: str, suffix: str) -> QSpinBox:
        low, high = RANGES[name]
        spin = QSpinBox(self)
        spin.setRange(low, high)
        spin.setSuffix(suffix)
        spin.setKeyboardTracking(False)
        spin.valueChanged.connect(self._on_changed)
        setattr(self, f"_spin_{name}", spin)
        return spin

    def _build_duration_group(self) -> None:
        box = QGroupBox("Durations", self)
        form = QFormLayout(box)
        form.addRow("Focus", self._spin("focus_min", " min"))
        form.addRow("Short break", self._spin("short_break_min", " min"))
        form.addRow("Long break", self._spin("long_break_min", " min"))
        form.addRow("Long break after", self._spin("long_break_interval", " sessions"))

        self._hint = QLabel(
            "Changes to the phase that is currently running apply to the next one.", box
        )
        self._hint.setWordWrap(True)
        self._hint.setStyleSheet("color: #8a6d3b;")
        self._hint.setVisible(False)
        form.addRow(self._hint)
        self._form.addWidget(box)

    def _checkbox(self, attr: str, label: str, parent: QWidget) -> QCheckBox:
        box = QCheckBox(label, parent)
        box.toggled.connect(self._on_changed)
        setattr(self, f"_check_{attr}", box)
        return box

    def _build_behaviour_group(self) -> None:
        box = QGroupBox("Behaviour", self)
        layout = QVBoxLayout(box)
        layout.addWidget(self._checkbox("auto_start_breaks", "Start breaks automatically", box))
        layout.addWidget(self._checkbox("auto_start_focus", "Start focus automatically", box))
        reset = QCheckBox("Reset the cycle after a long break", box)
        reset.setChecked(True)
        reset.setEnabled(False)
        reset.setToolTip("Always on in this version.")
        layout.addWidget(reset)
        self._form.addWidget(box)

    def _build_notification_group(self) -> None:
        box = QGroupBox("Notifications", self)
        layout = QVBoxLayout(box)
        layout.addWidget(
            self._checkbox("notifications_enabled", "Show a notification when a phase ends", box)
        )
        layout.addWidget(self._checkbox("sound_enabled", "Play a chime when a phase ends", box))
        row = QHBoxLayout()
        self._test_toast = QPushButton("Test notification", box)
        self._test_toast.setEnabled(self._test_notification is not None)
        if self._test_notification is not None:
            toast_cb = self._test_notification
            self._test_toast.clicked.connect(lambda: toast_cb())
        self._test_chime = QPushButton("Test sound", box)
        self._test_chime.setEnabled(self._test_sound is not None)
        if self._test_sound is not None:
            sound_cb = self._test_sound
            self._test_chime.clicked.connect(lambda: sound_cb())
        row.addWidget(self._test_toast)
        row.addWidget(self._test_chime)
        row.addStretch(1)
        layout.addLayout(row)
        self._form.addWidget(box)

    def _build_appearance_group(self) -> None:
        box = QGroupBox("Appearance", self)
        form = QFormLayout(box)
        form.addRow(self._checkbox("show_tray_minutes", "Show minutes in the tray icon", box))

        self._combo_style = QComboBox(box)
        for style in sorted(ALLOWED_PROGRESS_STYLES):
            self._combo_style.addItem(style.capitalize(), style)
        self._combo_style.currentIndexChanged.connect(self._on_changed)
        form.addRow("Ring shows", self._combo_style)

        self._combo_theme = QComboBox(box)
        for theme in sorted(ALLOWED_THEMES):
            self._combo_theme.addItem(theme.capitalize(), theme)
        self._combo_theme.currentIndexChanged.connect(self._on_changed)
        form.addRow("Theme", self._combo_theme)
        self._form.addWidget(box)

    def _build_window_group(self) -> None:
        box = QGroupBox("Timer window", self)
        layout = QVBoxLayout(box)
        layout.addWidget(self._checkbox("timer_window_enabled", "Enable the timer window", box))
        layout.addWidget(
            self._checkbox("timer_window_always_on_top", "Keep the window on top", box)
        )
        layout.addWidget(self._checkbox("show_in_taskbar", "Show the window in the taskbar", box))
        self._form.addWidget(box)

    def _build_startup_group(self) -> None:
        box = QGroupBox("Startup", self)
        layout = QVBoxLayout(box)
        self._check_autostart = QCheckBox("Start with Windows", box)
        supported = self._autostart_get is not None
        self._check_autostart.setEnabled(supported)
        if not supported:
            self._check_autostart.setToolTip("Not available in this build.")
        layout.addWidget(self._check_autostart)
        layout.addWidget(self._checkbox("start_minimized", "Start minimized", box))
        self._form.addWidget(box)

    def _build_footer(self) -> None:
        row = QHBoxLayout()
        open_button = QPushButton("Open data folder", self)
        open_button.clicked.connect(self._open_data_folder)
        reset_button = QPushButton("Reset all settings", self)
        reset_button.clicked.connect(self._reset_defaults)
        row.addWidget(open_button)
        row.addWidget(reset_button)
        row.addStretch(1)
        self._form.addLayout(row)

    # -- state -------------------------------------------------------------

    def set_values(self, config: Config) -> None:
        self._suppress = True
        self._draft = config
        self._initial = config
        for name in RANGES:
            getattr(self, f"_spin_{name}").setValue(getattr(config, name))
        for attr in (
            "auto_start_breaks",
            "auto_start_focus",
            "notifications_enabled",
            "sound_enabled",
            "show_tray_minutes",
            "timer_window_enabled",
            "timer_window_always_on_top",
            "show_in_taskbar",
            "start_minimized",
        ):
            getattr(self, f"_check_{attr}").setChecked(getattr(config, attr))
        _select(self._combo_style, config.progress_style)
        _select(self._combo_theme, config.theme)
        if self._autostart_get is not None:
            self._check_autostart.setChecked(bool(self._autostart_get()))
        self._suppress = False
        self._refresh_hint()

    def values(self) -> Config:
        raw = self._draft.to_dict()
        for name in RANGES:
            raw[name] = getattr(self, f"_spin_{name}").value()
        for attr in (
            "auto_start_breaks",
            "auto_start_focus",
            "notifications_enabled",
            "sound_enabled",
            "show_tray_minutes",
            "timer_window_enabled",
            "timer_window_always_on_top",
            "show_in_taskbar",
            "start_minimized",
        ):
            raw[attr] = getattr(self, f"_check_{attr}").isChecked()
        raw["progress_style"] = self._combo_style.currentData()
        raw["theme"] = self._combo_theme.currentData()
        return Config.from_dict(raw)

    def _on_changed(self) -> None:
        if self._suppress:
            return
        self._draft = self.values()
        self._refresh_hint()

    def _refresh_hint(self) -> None:
        """Hint only when the edited duration belongs to the running phase."""
        phase = self._current_phase
        if phase in (None, Phase.IDLE):
            self._hint.setVisible(False)
            return
        mapping = {
            "focus_min": Phase.FOCUS,
            "short_break_min": Phase.SHORT_BREAK,
            "long_break_min": Phase.LONG_BREAK,
            "long_break_interval": Phase.FOCUS,
        }
        draft = self.values()
        edited_active = any(
            getattr(draft, name) != getattr(self._initial, name) and phase is wanted
            for name, wanted in mapping.items()
        )
        self._hint.setVisible(edited_active)

    # -- actions -----------------------------------------------------------

    def _apply(self) -> None:
        config = self.values()
        if self._autostart_set is not None:
            desired = self._check_autostart.isChecked()
            current = self._autostart_get() if self._autostart_get else desired
            if desired != current and not self._autostart_set(desired):
                QMessageBox.warning(
                    self,
                    "Start with Windows",
                    "The startup entry could not be updated. Check permissions for\n"
                    "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run.",
                )
                self._check_autostart.setChecked(current)
                return
        self._draft = config
        self._on_apply(config)

    def _apply_clicked(self) -> None:
        self._apply()

    def _accept(self) -> None:
        self._apply()
        self.accept()

    def _open_data_folder(self) -> None:
        folder = str(paths.data_dir())
        try:
            os.startfile(folder)
        except OSError:
            log.warning("Could not open %s", folder)

    def _reset_defaults(self) -> None:
        if (
            QMessageBox.question(
                self,
                "Reset settings",
                "Restore every option to its default value?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.set_values(Config())


def _select(combo: QComboBox, value: str) -> None:
    index = combo.findData(value)
    if index >= 0:
        combo.setCurrentIndex(index)
    combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
