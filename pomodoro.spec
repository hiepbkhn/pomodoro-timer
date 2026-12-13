# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for Pomodoro Timer.

Build with ``build.ps1`` (which generates the Windows version resource) or:

    pyinstaller --noconfirm pomodoro.spec

Set ``POMODORO_ONEDIR=1`` in the environment for a folder build, which starts
faster and is easier to inspect while debugging.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
ONEDIR = os.environ.get("POMODORO_ONEDIR") == "1"
VERSION_FILE = Path(os.environ.get("POMODORO_VERSION_FILE", ROOT / "build" / "version_info.txt"))

EXCLUDES = [
    "tkinter",
    "unittest",
    "pydoc",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebEngineQuick",
    "PyQt6.Qt3DCore",
    "PyQt6.QtQuick",
    "PyQt6.QtQml",
    "PyQt6.QtMultimedia",
    "PyQt6.QtBluetooth",
    "PyQt6.QtPositioning",
    "PyQt6.QtSensors",
    "PyQt6.QtSerialPort",
    "PyQt6.QtTest",
    "PyQt6.QtSql",
    "pytest",
    "pytestqt",
]

analysis = Analysis(
    [str(ROOT / "src" / "pomodoro" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)

pyz = PYZ(analysis.pure)

common = {
    "name": "PomodoroTimer",
    "debug": False,
    "bootloader_ignore_signals": False,
    "strip": False,
    "upx": False,
    "upx_exclude": [],
    "console": False,
    "disable_windowed_traceback": False,
    "argv_emulation": False,
    "target_arch": None,
    "codesign_identity": None,
    "entitlements_file": None,
    "icon": str(ROOT / "assets" / "pomodoro.ico"),
}

version_argument = str(VERSION_FILE) if VERSION_FILE.exists() else None

if ONEDIR:
    exe = EXE(
        pyz,
        analysis.scripts,
        [],
        exclude_binaries=True,
        version=version_argument,
        **common,
    )
    COLLECT(
        exe,
        analysis.binaries,
        analysis.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="PomodoroTimer",
    )
else:
    exe = EXE(
        pyz,
        analysis.scripts,
        analysis.binaries,
        analysis.datas,
        [],
        runtime_tmpdir=None,
        version=version_argument,
        **common,
    )
