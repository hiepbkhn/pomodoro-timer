# Pomodoro Timer

A minimalist Pomodoro timer that lives in the Windows notification area. There is
no persistent main window: the tray icon shows a live progress ring and the
remaining minutes, and everything else happens through the context menu,
notifications, and an optional small timer window.

![Timer window](docs/timer-window.png)

## Features

- Tray-first: progress ring, phase colours, optional minutes text, live tooltip.
- Focus / short break / long break cycle with automatic transitions.
- Native Windows notifications plus a generated chime (no bundled audio files).
- Optional 280x140 frameless timer window that can be dragged anywhere.
- Global hotkeys: `Ctrl+Alt+Space` to start/pause, `Ctrl+Alt+Right` to skip.
- Daily counters (pomodoros, focus time, break time) with 30 days of history.
- Survives sleep, session lock, and Explorer restarts.
- Single instance, optional start-with-Windows, settings in `%APPDATA%`.

## Install

1. Download `PomodoroTimer.exe` from the latest release.
2. Run it. The app appears in the notification area; there is no console window.

> **SmartScreen:** the executable is not code-signed, so Windows may show
> "Windows protected your PC". Choose **More info -> Run anyway**. You can verify
> the download against the SHA-256 checksum attached to the release.

The app starts minimized to the tray. Right-click the icon for all actions. To
stop it completely, choose **Exit**; closing the timer window only hides it.

## Run from source

Requires Python 3.11+ and Windows 10/11.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .
python -m pomodoro
```

Useful flags:

| Flag | Effect |
|---|---|
| `--headless` | Tray only, never open the timer window (used by autostart). |
| `--debug` | Verbose logging (`POMODORO_DEBUG=1`). |
| `--version` | Print the version and exit. |

## Usage

| Action | Where |
|---|---|
| Start / pause / resume | Left-click the tray icon, or the timer window button |
| Skip phase | Tray menu, timer window, or `Ctrl+Alt+Right` |
| Reset phase / reset cycle | Tray menu |
| Show or hide timer window | Tray menu, or **Show timer window** |
| Settings | Tray menu |
| Today's totals | Tray menu (disabled line) |
| Start / pause from anywhere | `Ctrl+Alt+Space` |
| Hide the timer window | `Esc` or its close button (timer keeps running) |
| Quit | Tray menu -> **Exit** |

If another copy is already running, launching the app again brings the existing
instance forward instead of starting a second timer.

## Settings

All options live on one scrollable page.

| Group | Setting | Range / values | Default |
|---|---|---|---|
| Durations | Focus | 1-180 min | 25 |
| | Short break | 1-60 min | 5 |
| | Long break | 1-120 min | 15 |
| | Long break after | 2-12 sessions | 4 |
| Behaviour | Auto-start breaks | on/off | on |
| | Auto-start focus | on/off | off |
| | Reset cycle on long break | fixed on in v1 | on |
| Notifications | Enable notifications | on/off | on |
| | Enable sound | on/off | on |
| | Test notification / Test sound | buttons | - |
| Appearance | Show minutes in tray icon | on/off | on |
| | Progress style | elapsed / remaining | elapsed |
| | Theme | system / light / dark | system |
| Window | Enable timer window | on/off | on |
| | Always on top | on/off | on |
| | Show in taskbar | on/off | off |
| Startup | Start with Windows | on/off | off |
| | Start minimized | on/off | off |
| Footer | Open data folder / Reset all settings | buttons | - |

Durations are clamped to their allowed range. Changing the duration of the phase
that is currently running applies from the next phase onwards; the dialog shows a
hint when that situation is edited.

## Data locations

Everything is stored under `%APPDATA%\PomodoroTimer`:

| Path | Purpose |
|---|---|
| `settings.json` | Configuration |
| `state.json` | Last session snapshot (for resume) |
| `stats.json` | Daily counters, 30-day history |
| `logs\app.log` | Diagnostics (`app.log.1`, `.2` rotated) |
| `sounds\chime.wav` | Generated chime |

Set `POMODORO_DATA_DIR` to override the base folder (portable installs, tests).
Corrupt JSON is backed up as `<name>.json.bak` before defaults are used.

The **Open data folder** button in Settings and **Open log folder** in About jump
straight there.

## Troubleshooting

**No notifications appear.** Windows Focus Assist may be suppressing them, and
notifications can also be disabled per app in *Settings -> System ->
Notifications*. Use **Test notification** in Settings to check. If the tray does
not support balloon messages, the app falls back to its own popup in the corner.

**No sound.** Check the **Enable sound** setting and the Windows volume mixer for
"Pomodoro Timer". The chime is synthesised to `sounds\chime.wav` on first use;
delete that file to regenerate it.

**A hotkey does nothing.** Another application already owns `Ctrl+Alt+Space` or
`Ctrl+Alt+Right`. The app logs the collision and keeps the other hotkey working;
choose a different shortcut in the other app, or use the tray menu.

**The tray icon is missing.** Windows 11 hides new tray icons in the overflow
area (the `^` chevron). Drag the icon onto the taskbar to pin it. If Explorer was
restarted, the icon reappears within 30 seconds.

**The timer window is off-screen.** The position is clamped to the visible
desktop on startup, so unplugging a monitor cannot strand it. Use **Show timer
window** to bring it back.

Logs live in `%APPDATA%\PomodoroTimer\logs\app.log`; include them when reporting
a problem.

## Building

```powershell
.\build.ps1 -Clean          # dist\PomodoroTimer.exe (onefile)
.\build.ps1 -Onedir         # dist\PomodoroTimer\ (faster to debug)
```

`build.ps1` reads `__version__`, writes the Windows version resource, and embeds
`assets\pomodoro.ico`. Regenerate the icon assets with:

```powershell
.\.venv\Scripts\python.exe tools\make_icon.py
```

Quality gates:

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe src
.\.venv\Scripts\python.exe -m pytest -q
```

## License

MIT. See [LICENSE](LICENSE).
