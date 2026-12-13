# Pomodoro Timer for Windows — Technical Specification

| Field | Value |
|---|---|
| Project | `pomodoro` |
| Document | Technical specification (v1.0) |
| Date | 2026-12-13 |
| Target OS | Windows 10 (1909+) and Windows 11, x64 |
| Language / GUI | Python 3.11+ / **PyQt6** (Qt 6.5+) |
| Primary interface | System tray (notification area) |
| Status | Approved for implementation |

---

## 1. Overview

A minimalist, always-available Pomodoro timer that lives in the Windows notification area (system tray). The application has **no persistent main window** in normal use: the tray icon itself displays progress and remaining time, and all interaction happens through the tray icon, its context menu, Windows toast notifications, and an optional small timer window.

The application is a single-process desktop program with no network access, no telemetry, and no installer requirement during development (runs from a virtualenv; packaged as a standalone `.exe` for distribution).

### 1.1 Design principles

1. **Zero-friction**: launch → running timer in under 1 second; no setup wizard, no login.
2. **Glancable**: remaining time and phase must be readable from the tray icon and tooltip alone.
3. **Unobtrusive**: no focus stealing, no modal dialogs during timer transitions.
4. **Deterministic timing**: countdown must not drift, even if the UI thread is briefly busy or the machine sleeps.
5. **Recoverable**: crash or accidental exit must not lose settings; in-flight timer state is restored on next launch.

---

## 2. Goals and Non-Goals

### 2.1 Goals (v1)

- Start/pause/resume/reset/skip a Pomodoro cycle from the tray.
- Configurable focus, short-break, and long-break durations.
- Automatic long break after *N* focus sessions.
- Visible countdown on the tray icon (progress ring + optional minutes text).
- Windows toast notification + audible chime on every phase transition.
- Settings and daily statistics persisted locally.
- Single instance enforcement; "start with Windows" toggle.
- Optional compact timer window (always-on-top) for users who want a visible clock.

### 2.2 Non-goals (v1)

- Task/project lists, tags, or labels on sessions.
- Cloud sync, accounts, or multi-device statistics.
- Mobile/web/CLI parity.
- Time-tracking integrations (Jira, Toggl, etc.).
- Themes/skins beyond light/dark system awareness.
- Localization beyond English (strings are externalized so this is cheap later).
- Analytics dashboards or charts.

---

## 3. Personas and Key User Stories

| ID | As a… | I want to… | So that… |
|---|---|---|---|
| US-1 | Knowledge worker | start a 25-minute focus block with two clicks | I can begin working immediately |
| US-2 | Knowledge worker | see remaining time without opening a window | I stay in flow |
| US-3 | Knowledge worker | be notified when focus ends, even with the window closed | I do not over-run or sit idle |
| US-4 | User | pause a session when interrupted | my break math stays honest |
| US-5 | User | choose 50/10 instead of 25/5 | the timer fits my workflow |
| US-6 | User | have the timer survive a reboot | I do not reconfigure daily |
| US-7 | User | see how many pomodoros I completed today | I can gauge my day |
| US-8 | Power user | launch it at login and never see it in the taskbar | it stays out of my way |

---

## 4. Functional Requirements

Requirements are numbered for traceability into tests. `MUST` = v1 blocker, `SHOULD` = v1 unless time-constrained, `MAY` = optional.

### 4.1 Timer engine

- **FR-1.1 (MUST)** The engine supports four phases: `FOCUS`, `SHORT_BREAK`, `LONG_BREAK`, `IDLE`.
- **FR-1.2 (MUST)** Supported lifecycle operations: `start`, `pause`, `resume`, `reset` (restart current phase), `skip` (end current phase immediately, apply transition rules), `stop` (return to `IDLE`).
- **FR-1.3 (MUST)** Default cycle: 25 min focus → 5 min short break, repeated; after every 4th completed focus session, a 15 min long break is used instead of the short break.
- **FR-1.4 (MUST)** Durations are user-configurable in whole minutes: focus 1–180, short break 1–60, long break 1–120, long-break interval 2–12.
- **FR-1.5 (MUST)** Timing MUST be computed from a monotonic clock (`time.monotonic()`), never by decrementing a counter per tick. The UI refresh timer (250 ms) only renders state; it does not define it.
- **FR-1.6 (MUST)** Pausing records accumulated elapsed time; resuming continues from exactly the remaining duration (no rounding loss greater than 1 s per pause/resume cycle).
- **FR-1.7 (MUST)** A phase transition fires exactly once. Transition callbacks are idempotent — re-entrant calls are ignored.
- **FR-1.8 (SHOULD)** If the wall clock jumps (sleep/hibernate/USB resume), the engine recomputes remaining time from the monotonic base. If the target time was passed while suspended, the timer completes once and does **not** cascade through multiple phases.
- **FR-1.9 (MUST)** `skip` on a focus phase counts as an *abandoned* session: it does not increment the pomodoro counter and does not trigger a long break.
- **FR-1.10 (MUST)** `reset` on a focus phase does not increment any counter.
- **FR-1.11 (MAY)** Keyboard-driven control from the tray menu with mnemonics (`&Start`, `&Skip`, …).

### 4.2 Tray integration

- **FR-2.1 (MUST)** A `QSystemTrayIcon` is created at startup and is the only required UI.
- **FR-2.2 (MUST)** The icon is drawn at runtime (no external asset required) as a circular progress ring: background ring at 25 % opacity, foreground arc proportional to `elapsed / duration`, phase-colored (focus = red/coral, short break = teal, long break = indigo, idle = grey).
- **FR-2.3 (SHOULD)** When the phase duration is ≥ 20 min and the icon is ≥ 24 px, the remaining minutes are drawn centered in the icon (e.g. `17`). Text is hidden below 20 px to stay legible.
- **FR-2.4 (MUST)** The icon is regenerated only when the rendered minute or progress bucket changes (at most 4 Hz) to avoid needless CPU wakeups.
- **FR-2.5 (MUST)** Tooltip format: `Pomodoro — Focus 17:42 remaining` / `Pomodoro — Paused (17:42)` / `Pomodoro — Idle`.
- **FR-2.6 (MUST)** Left-click toggles a small timer window (see §6.3); double-click does the same, and both are no-ops if the window is disabled in settings.
- **FR-2.7 (MUST)** Right-click opens the context menu described in §6.2.
- **FR-2.8 (MUST)** The app MUST NOT show a taskbar button (`Qt.WindowType.Tool` for aux windows) and MUST NOT appear in Alt+Tab unless the timer window is visible and the user enabled "Show in taskbar".
- **FR-2.9 (MUST)** The tray icon is restored (re-added) if Explorer restarts and `TaskbarCreated` is broadcast (handled via `QSystemTrayIcon` `isSystemTrayAvailable` polling fallback at 30 s when the icon becomes invisible).

### 4.3 Notifications and sound

- **FR-3.1 (MUST)** On every phase completion, show a Windows notification with title and body per §6.4.
- **FR-3.2 (MUST)** Notifications use `QSystemTrayIcon.showMessage()` (native toast/balloon). No third-party toast library is required for v1.
- **FR-3.3 (SHOULD)** If `showMessage` reports `SupportsMessages == False`, fall back to a custom frameless popup in the bottom-right corner that auto-dismisses after 8 s.
- **FR-3.4 (MUST)** An audible chime plays on phase completion unless muted. Default sound is a short (~700 ms) two-tone sine generated at first run into `%APPDATA%\PomodoroTimer\sounds\chime.wav` if it is missing, so no binary asset ships with the source. `winsound.PlaySound(..., SND_ASYNC)` is the default backend.
- **FR-3.5 (MUST)** A "Test notification" and "Test sound" action exist in Settings so users can verify audio/notification behavior.
- **FR-3.6 (MUST)** Notifications and sound are separately toggleable.
- **FR-3.7 (MAY)** Respect Windows "Do Not Disturb"/focus assist: if available via `winrt` it is optional; v1 relies on the OS suppressing toasts automatically.

### 4.4 Settings

- **FR-4.1 (MUST)** Settings dialog is reachable from the tray menu and is a normal (non-modal, resizable) dialog.
- **FR-4.2 (MUST)** All edits apply immediately on OK; Cancel discards them.
- **FR-4.3 (MUST)** Changing a duration while a phase of that type is *running* does not retroactively alter the current phase; it applies to the next occurrence. A hint is shown if the user edits the active phase type.
- **FR-4.4 (MUST)** Settings persist to `%APPDATA%\PomodoroTimer\settings.json` (UTF-8, 2-space indent, atomically written via temp file + `os.replace`).
- **FR-4.5 (MUST)** Invalid/corrupt settings files fall back to defaults and are backed up as `settings.json.bak` instead of being overwritten silently.
- **FR-4.6 (MUST)** Settings are validated on load and on save (clamped to allowed ranges; unknown keys ignored).

### 4.5 Persistence of runtime state and statistics

- **FR-5.1 (MUST)** A lightweight runtime snapshot is written to `%APPDATA%\PomodoroTimer\state.json` on every phase transition and on pause/resume (debounced ≥ 1 s).
- **FR-5.2 (SHOULD)** On launch, if a snapshot shows a running focus session whose target time is within the past 24 h, the app offers (non-modally, via a tray menu entry "Resume interrupted session (12:03 remaining)") to restore it; it never auto-resumes into a running timer.
- **FR-5.3 (MUST)** Completed focus sessions increment `stats.json`: `{ "date": "YYYY-MM-DD", "completed": n, "focusSeconds": s, "breakSeconds": s }`; a new date resets the counters and archives the previous day (keep last 30 days).
- **FR-5.4 (MUST)** Statistics are visible in the tray menu as `Today: 3 pomodoros · 1h 15m focused` (read-only in v1).

### 4.6 Application lifecycle

- **FR-6.1 (MUST)** Single instance: a second launch signals the running instance (named pipe `\\.\pipe\PomodoroTimer-<user>`) which surfaces its tray menu / timer window and then exits with code 0.
- **FR-6.2 (MUST)** `Exit` in the tray menu quits the app; if a phase is running the user is asked once whether to save the session state (default: yes, silently).
- **FR-6.3 (MUST)** No console window when launched via `pythonw.exe` / packaged `--noconsole`.
- **FR-6.4 (SHOULD)** "Start with Windows" writes/removes `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\PomodoroTimer`. Changes take effect next login; UI states this.
- **FR-6.5 (MUST)** Logs go to `%APPDATA%\PomodoroTimer\logs\app.log`, rotating at 1 MB, 3 files, `INFO` by default (`DEBUG` via `POMODORO_DEBUG=1`). No PII is logged.
- **FR-6.6 (MAY)** `--headless` flag runs without the timer window (tray only) — used for autostart.

---

## 5. Domain Model and State Machine

### 5.1 Entities

```python
class Phase(Enum):
    IDLE = "idle"
    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"

class Status(Enum):
    STOPPED = "stopped"   # not started or reset
    RUNNING = "running"
    PAUSED  = "paused"

@dataclass(frozen=True)
class Session:
    phase: Phase
    status: Status
    duration_s: int        # total for this phase
    remaining_s: float     # >= 0
    completed_focus: int   # focus sessions finished in the current cycle (0..interval-1)

@dataclass(frozen=True)
class Config:
    focus_min: int = 25
    short_break_min: int = 5
    long_break_min: int = 15
    long_break_interval: int = 4
    auto_start_breaks: bool = True     # break starts automatically after focus ends
    auto_start_focus: bool = False     # focus starts automatically after break ends
    sound_enabled: bool = True
    notifications_enabled: bool = True
    show_tray_minutes: bool = True
    timer_window_enabled: bool = True
    timer_window_always_on_top: bool = True
    show_in_taskbar: bool = False
    start_minimized: bool = False
    theme: str = "system"              # "system" | "light" | "dark"
    close_to_tray: bool = True
```

### 5.2 States and transitions

| Current | Event | Next | Side effects |
|---|---|---|---|
| IDLE/STOPPED (any phase) | `start` | phase RUNNING | `duration_s` from config, monotonic base set |
| RUNNING | `pause` | PAUSED | accumulate `elapsed_s`, stop refresh timer |
| PAUSED | `resume` | RUNNING | new monotonic base, resume refresh timer |
| RUNNING/PAUSED | `reset` | same phase, STOPPED | remaining = duration, no counters touched |
| RUNNING/PAUSED | `stop` | IDLE, STOPPED | counters untouched |
| RUNNING/PAUSED | `skip` | next phase STOPPED | if FOCUS: *abandoned*, counter unchanged; if BREAK: counter unchanged |
| RUNNING | duration reached | next phase (auto-start per config) | notify + chime; if FOCUS completed → `completed_focus += 1`, stats increment |
| LONG_BREAK completed | duration reached | FOCUS STOPPED | `completed_focus = 0` |
| any | `apply_config` during run | unchanged | takes effect next phase |

### 5.3 Transition rules (authoritative)

```
after FOCUS completes or is skipped:
    if completed and (completed_focus % interval == 0) and completed_focus > 0:
        next = LONG_BREAK
    else:
        next = SHORT_BREAK
after SHORT_BREAK completes:
    next = FOCUS
after LONG_BREAK completes:
    completed_focus = 0
    next = FOCUS
```

Auto-start matrix (applied to the *next* phase only):

| From → To | `auto_start_breaks=True` | `auto_start_breaks=False` |
|---|---|---|
| FOCUS → BREAK | next phase RUNNING | next phase STOPPED at full duration |

| From → To | `auto_start_focus=True` | `auto_start_focus=False` |
|---|---|---|
| BREAK → FOCUS | next phase RUNNING | next phase STOPPED at full duration |

When a phase auto-starts, a notification is still shown ("Break started — 5:00"). When it does not auto-start, the notification reads "Focus finished — start your break when ready".

### 5.4 Cycle counter semantics

`completed_focus` counts **completed** focus sessions since the last long break. It resets to `0` immediately after a long break ends, and also on app `reset` of the whole cycle (menu item "Reset cycle").

---

## 6. User Interface Specification

### 6.1 Tray icon

- 16×16 base (Qt scales to the system DPI-aware tray size; render at `dpi * 16` for crispness).
- Progress ring, 2 px stroke, 12 o'clock origin, clockwise growth.
- Phase colors: focus `#E4572E`, short break `#2A9D8F`, long break `#4361EE`, idle `#8D99AE`, paused ring drawn at 40 % opacity with a small pause glyph.
- Fill is by *elapsed* fraction so "less ring = less time left" is intuitive; toggled by `progress_style` in settings (`elapsed` default, `remaining` optional).

### 6.2 Context menu

```
┌───────────────────────────────────┐
│ Focus · 17:42 remaining           │  (disabled header, updates live)
├───────────────────────────────────┤
│ Start             (Ctrl+Space)    │
│ Pause                             │
│ Skip phase        (Ctrl+Right)    │
│ Reset phase                       │
│ Reset cycle                       │
├───────────────────────────────────┤
│ Show timer window (checked)       │
│ Settings…                         │
│ Today: 3 pomodoros · 1h 15m       │  (disabled)
├───────────────────────────────────┤
│ About                             │
│ Exit                              │
└───────────────────────────────────┘
```

- Exactly one of `Start`/`Pause`/`Resume` is visible at a time; the others are hidden, not disabled, to keep the menu short.
- `Skip phase` is hidden in `IDLE`.
- Menu is rebuilt on `aboutToShow` so labels and enablement are always current.
- Global shortcuts (`Ctrl+Alt+Space` = start/pause, `Ctrl+Alt+Right` = skip) are registered with `RegisterHotKey` via `QAbstractNativeEventFilter`; a collision with another app logs a warning and disables that hotkey (settings shows "unavailable").

### 6.3 Timer window (optional)

- 280×140 px frameless `Qt.WindowType.Tool` window, rounded corners, drop shadow, drag anywhere on the body.
- Contents: phase label ("FOCUS"), large monospace countdown `24:59`, thin progress bar, and two icon buttons (start/pause, skip).
- Position persists in settings; defaults to bottom-right of the primary screen's available geometry, 24 px margin.
- Closing (Esc or ✕) hides it; it does not stop the timer.
- Remembers "always on top" independently; on top uses `WindowStaysOnTopHint` and does not steal focus on show.
- When `show_in_taskbar` is false, uses `Tool`; otherwise `Window`.

### 6.4 Notification content

| Event | Title | Body |
|---|---|---|
| Focus complete | `Focus session complete` | `Take a 5-minute break.` (or `Take a 15-minute long break — 4 pomodoros done.`) |
| Break complete | `Break over` | `Ready for the next focus session? Start when you like.` |
| Auto-start | `Long break started` | `15:00 — step away from the screen.` |
| Tray restore | `Pomodoro timer` | `Running in the notification area. Right-click the icon for options.` |

Bodies are plain text ≤ 200 chars; no emoji, no markdown.

### 6.5 Settings dialog

Sections (single scrollable page, `QFormLayout` groups):

| Group | Control | Range / values | Default |
|---|---|---|---|
| Durations | Focus (min) | 1–180 | 25 |
| | Short break (min) | 1–60 | 5 |
| | Long break (min) | 1–120 | 15 |
| | Long break after | 2–12 sessions | 4 |
| Behaviour | Auto-start breaks | checkbox | on |
| | Auto-start focus | checkbox | off |
| | Reset cycle on long break | checkbox (fixed on in v1, shown disabled with tooltip) | on |
| Notifications | Enable notifications | checkbox | on |
| | Enable sound | checkbox | on |
| | Test notification / Test sound | buttons | — |
| Appearance | Show minutes in tray icon | checkbox | on |
| | Progress style | combo: elapsed / remaining | elapsed |
| | Theme | combo: system / light / dark | system |
| Window | Enable timer window | checkbox | on |
| | Always on top | checkbox | on |
| | Show in taskbar | checkbox | off |
| Startup | Start with Windows | checkbox | off |
| | Start minimized | checkbox | off |
| Footer | Open data folder / Reset all settings | buttons | — |

Validation: spin boxes are clamped on `editingFinished`; OK is disabled while any field is out of range.

---

## 7. Architecture

### 7.1 Layers

```
┌──────────────────────────────────────────────┐
│ presentation:  tray.py · timer_window.py     │
│                settings_dialog.py · about.py │
├──────────────────────────────────────────────┤
│ controller:    app.py (QApplication wiring,  │
│                signal/slot glue, single inst.)│
├──────────────────────────────────────────────┤
│ domain:        engine.py (QObject, pure       │
│                timing + transitions)          │
├──────────────────────────────────────────────┤
│ infra:         config.py · storage.py ·       │
│                notifications.py · sound.py ·  │
│                icon.py · paths.py · logging   │
└──────────────────────────────────────────────┘
```

**Hard rule:** `engine.py` imports neither widgets nor `QSystemTrayIcon`. It emits signals and can be unit-tested head-less. Presentation layers never compute time.

### 7.2 File layout

```
pomodoro/
├─ .commandcode/
│  └─ spec/spec.md                 # this document
├─ src/pomodoro/
│  ├─ __init__.py                  # __version__
│  ├─ __main__.py                  # python -m pomodoro
│  ├─ app.py                       # PomodoroApp: bootstrap, single instance, quit
│  ├─ engine.py                    # PomodoroEngine(QObject) + Session/Phase/Status
│  ├─ config.py                    # Config dataclass, validation, defaults
│  ├─ storage.py                   # atomic JSON read/write, backup-on-corrupt
│  ├─ stats.py                     # daily counters, 30-day archive
│  ├─ paths.py                     # %APPDATA% resolution, log/sound/data dirs
│  ├─ logging_setup.py             # rotating file handler
│  ├─ icon.py                      # QIcon painter (ring, minutes, pause glyph)
│  ├─ tray.py                      # TrayController: icon, menu, tooltip
│  ├─ timer_window.py              # optional frameless window
│  ├─ settings_dialog.py           # QDialog with form groups
│  ├─ notifications.py             # toast + fallback popup
│  ├─ sound.py                     # winsound backend, chime generation
│  └─ hotkeys.py                   # RegisterHotKey native event filter
├─ tests/
│  ├─ test_engine.py
│  ├─ test_config.py
│  ├─ test_storage.py
│  ├─ test_stats.py
│  └─ test_icon.py                 # smoke: renders QPixmap at 16/24/32
├─ assets/pomodoro.ico             # app + exe icon (16–256 multi-res)
├─ pyproject.toml                  # metadata, ruff/black/mypy/pytest config
├─ requirements.txt                # PyQt6>=6.5,<7
├─ requirements-dev.txt            # pytest, pytest-qt, ruff, mypy, pyinstaller
├─ pomodoro.spec                   # PyInstaller build spec
└─ README.md
```

### 7.3 Engine API (contract)

```python
class PomodoroEngine(QObject):
    # signals
    ticked = pyqtSignal(Session)                 # ~4 Hz while running
    phase_changed = pyqtSignal(Phase, Phase)     # (old, new) — emitted once per transition
    phase_completed = pyqtSignal(Session)        # emitted before phase_changed, only on natural expiry
    status_changed = pyqtSignal(Status)

    def __init__(self, config: Config, clock: Callable[[], float] = time.monotonic,
                 timer_factory: Callable[[], QTimer] | None = None,
                 parent: QObject | None = None) -> None: ...

    # lifecycle
    def start(self, phase: Phase = Phase.FOCUS) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def reset(self) -> None: ...
    def skip(self) -> None: ...
    def stop(self) -> None: ...
    def apply_config(self, config: Config) -> None: ...
    def restore(self, snapshot: dict) -> bool: ...

    # inspection (pure)
    def session(self) -> Session: ...
    def snapshot(self) -> dict: ...
```

- `clock` and `timer_factory` are injectable so tests advance time without `sleep()`.
- If the injected clock returns a value implying the phase expired, `phase_completed` fires once and the engine lands in the next phase's initial state.
- `apply_config` never mutates the running phase's `duration_s`; it updates the config used by the next `start`.

---

## 8. Persistence Specification

### 8.1 Locations

| Path | Purpose |
|---|---|
| `%APPDATA%\PomodoroTimer\settings.json` | user configuration |
| `%APPDATA%\PomodoroTimer\state.json` | last session snapshot |
| `%APPDATA%\PomodoroTimer\stats.json` | daily counters (30 days) |
| `%APPDATA%\PomodoroTimer\logs\app.log` (+ `.1`, `.2`) | diagnostics |
| `%APPDATA%\PomodoroTimer\sounds\chime.wav` | generated chime |

Override the base directory with `POMODORO_DATA_DIR` (used by tests and portable installs).

### 8.2 Settings schema (`settings.json`)

```json
{
  "version": 1,
  "focus_min": 25,
  "short_break_min": 5,
  "long_break_min": 15,
  "long_break_interval": 4,
  "auto_start_breaks": true,
  "auto_start_focus": false,
  "sound_enabled": true,
  "notifications_enabled": true,
  "show_tray_minutes": true,
  "progress_style": "elapsed",
  "theme": "system",
  "timer_window_enabled": true,
  "timer_window_always_on_top": true,
  "show_in_taskbar": false,
  "start_minimized": false,
  "window_pos": [1480, 820],
  "hotkeys_enabled": true
}
```

Loading rules: missing keys → defaults; out-of-range numeric → clamped; unknown keys → preserved in memory but dropped on save (schema is authoritative). `version` > supported → log warning, load defaults, keep `.bak`.

### 8.3 State schema (`state.json`)

```json
{
  "version": 1,
  "phase": "focus",
  "status": "running",
  "duration_s": 1500,
  "remaining_s": 402.5,
  "completed_focus": 2,
  "saved_at": "2026-12-13T14:22:09+01:00"
}
```

Restoration: if `status == "running"` and `saved_at` is older than `remaining_s`, the phase is treated as expired → present "Resume interrupted session" as a *completed* candidate only if within 24 h, else discard and start `IDLE`.

### 8.4 Stats schema (`stats.json`)

```json
{
  "version": 1,
  "current": { "date": "2026-12-13", "completed": 3, "focus_seconds": 4500, "break_seconds": 600 },
  "history": [ { "date": "2026-12-12", "completed": 7, "focus_seconds": 10500, "break_seconds": 2100 } ]
}
```

`history` is capped at 30 entries (FIFO). Writes are debounced 2 s and flushed on quit.

---

## 9. Windows Integration Details

| Concern | Approach |
|---|---|
| HiDPI | `QApplication` with Qt 6 default per-monitor DPI; use `Qt.AA_UseHighDpiPixmaps`; never hard-code pixel sizes for text. |
| Console | Ship with `pythonw.exe` in dev shortcuts; PyInstaller `--noconsole`. |
| Single instance | `QLocalServer` + `QLocalSocket` on `\\.\pipe\PomodoroTimer-<sid>`; fallback `QSharedMemory`; second instance exits 0. |
| Autostart | `HKCU\...\Run` value `PomodoroTimer` = `"<exe>" --headless`; validated on toggle. |
| Taskbar | `Qt.WindowType.Tool` for all windows unless "show in taskbar" is on. |
| Power events | `WM_POWERBROADCAST` / `WM_WTSSESSION_CHANGE` via native event filter → on resume, call `engine.recheck()` to settle time. |
| Shutdown | Handle `QApplication.aboutToQuit` + `WM_QUERYENDSESSION` (best effort) to flush state/stats. |
| Explorer restart | Poll `QSystemTrayIcon.isSystemTrayAvailable()` every 30 s; re-show icon if it dropped. |
| DPI change | Listen to `QWindow.screenChanged` / `QPaintDevice` DPI change on the timer window; re-render tray pixmap cache. |
| Sound | `winsound.PlaySound(path, SND_FILENAME \| SND_ASYNC \| SND_NODEFAULT)`; failures degrade to silent + single log line. |
| High contrast / dark mode | Sample `QGuiApplication.palette()`; `theme=system` follows `QStyleHints.colorScheme()`. |

---

## 10. Non-Functional Requirements

- **NFR-1 Performance**: idle CPU < 0.2 % of one core; RSS < 60 MB after 8 h; tray repaint ≤ 4 Hz; startup to visible icon < 800 ms on a 4-core SSD machine.
- **NFR-2 Reliability**: 8 h continuous run with no unhandled exception; settings/state writes are atomic (temp + `os.replace`).
- **NFR-3 Privacy**: no network calls; no telemetry; nothing leaves the machine.
- **NFR-4 Accessibility**: all controls reachable by keyboard; accessible names set on icon buttons; contrast of tray ring ≥ 3:1 against both light and dark taskbars.
- **NFR-5 Maintainability**: `ruff` and `mypy --strict` clean on `src/pomodoro`; no module > 400 lines; engine coverage ≥ 90 %.
- **NFR-6 Portability of code**: any `win32`/`winsound` import is isolated in `sound.py` / `hotkeys.py` behind an interface so tests can run on non-Windows CI (they skip those modules).
- **NFR-7 Footprint**: `requirements.txt` limited to PyQt6 (+ dev-only tooling).

---

## 11. Error Handling and Edge Cases

| Scenario | Required behaviour |
|---|---|
| Corrupt `settings.json` | copy to `settings.json.bak`, log warning, load defaults, continue. |
| Unwritable `%APPDATA%` | fall back to `<exe_dir>\data`, log warning, surface "Using portable data folder" in About. |
| Tray unavailable (e.g. RDP session, Explorer dead) | show a one-time message box "Notification area unavailable" and keep a hidden timer window usable; poll for recovery. |
| Notification API unsupported | fall back to custom popup (FR-3.3). |
| Hotkey already registered by another app | disable that hotkey, log, show "unavailable" in Settings; never crash. |
| System sleep during focus | on wake, expire the phase once if target passed; show notification; do not cascade. |
| Clock moved backwards | recompute from monotonic base; never produce negative remaining (clamp 0). |
| Two rapid `skip` clicks | second is a no-op while transition is in progress (guard flag). |
| Settings changed mid-phase | applies next phase; hint label shown in dialog. |
| User closes timer window | hides window; timer continues. |
| Long path / non-ASCII username | all paths built with `pathlib`; never `str.format` on registry paths. |
| Audio device change | chime may be silent next time; retried on next event, no error dialog. |

---

## 12. Testing Strategy

### 12.1 Unit tests (pytest, no display)

- `test_engine.py`: phase sequence 4×(focus→short) + long break; skip semantics; pause/resume drift (fake clock advanced 0.3 s steps, assert remaining error < 1 s); config change mid-run; idempotent completion; expiry during "suspend" (jump clock by 1 h) yields exactly one completion; `reset`/`stop` counter rules.
- `test_config.py`: clamping, unknown keys, version guard.
- `test_storage.py`: atomic write, corrupt-file backup, missing-file defaults, read-only directory fallback.
- `test_stats.py`: date rollover, 30-day cap, debounce/flush.

### 12.2 Widget smoke tests (`pytest-qt`, `offscreen` platform)

- Tray menu builds with correct visible actions per state.
- Icon renders at 16/24/32 with and without minutes; non-empty pixmap; no exception.
- Settings dialog round-trips Config; OK disabled on invalid input.
- Notification fallback popup appears when `supportsMessages` is mocked `False`.

### 12.3 Manual acceptance script (Windows 11)

1. Launch → icon appears, tooltip "Idle", no taskbar entry, no console.
2. Start → tooltip counts down; icon ring grows; ≤ 4 repaints/s (Task Manager CPU).
3. Wait for expiry (set focus = 1 min in Settings) → toast + chime + auto short break.
4. Pause → tooltip shows "Paused"; resume → resumes at the same second.
5. Skip twice quickly → single transition, no exception, no duplicate notifications.
6. Sleep the machine 3 min mid-focus → wake → exactly one completion notification.
7. Toggle "Start with Windows" → verify `HKCU\...\Run` value, log out/in → app starts minimized.
8. Kill Explorer → restart Explorer → icon returns within 30 s.
9. Launch a second instance → first surfaces, second exits 0.
10. Set long break interval to 2 → two focus completions → long break offered.
11. Close timer window → timer still running from tray.
12. Exit from tray → state/stats flushed; relaunch → settings retained, `Today:` counter correct.

---

## 13. Packaging and Distribution

- **Build**: `pyinstaller pomodoro.spec` producing `dist\PomodoroTimer.exe`.
  - `--onefile --noconsole --icon assets/pomodoro.ico --name PomodoroTimer`
  - `--version-file` with `FileDescription=Pomodoro Timer`, `ProductName=Pomodoro Timer`, version = `__version__`.
  - Excludes: `tkinter`, `PyQt6.QtWebEngine*`, `PyQt6.Qt3D*`, test packages.
- **Size target**: < 45 MB uncompressed, onefile.
- **Smoke test post-build**: launch exe on a clean VM, verify tray icon + notification + settings persist.
- **Versioning**: semver in `src/pomodoro/__init__.py`; About dialog displays version + Qt version + data folder path.
- **Signing**: not required for v1; document SmartScreen warning in README.
- **Dev workflow**: `python -m venv .venv` → `pip install -r requirements-dev.txt` → `python -m pomodoro`; `pytest -q`; `ruff check .`; `mypy src`.

---

## 14. Implementation Plan

| Milestone | Deliverables | Definition of done |
|---|---|---|
| **M1 — Skeleton (0.5 d)** | project scaffold, `paths.py`, `config.py`, `logging_setup.py`, `__main__.py`, tray with static icon | app launches, icon visible, Exit works |
| **M2 — Engine (1 d)** | `engine.py` + `test_engine.py` | all engine unit tests green, 90 % coverage |
| **M3 — Tray UX (1 d)** | live icon painter, dynamic menu, tooltip, hotkeys | manual acceptance steps 1–5 pass |
| **M4 — Notifications & sound (0.5 d)** | `notifications.py`, `sound.py`, chime generation, fallbacks | toasts + audio on expiry; test buttons work |
| **M5 — Settings & persistence (1 d)** | settings dialog, atomic storage, `state.json`, `stats.json` | acceptance steps 6–12 pass, corrupt-file recovery verified |
| **M6 — Timer window (0.75 d)** | frameless window, drag, position persistence | window shows countdown, hides without stopping |
| **M7 — Windows polish (0.75 d)** | single instance, autostart, sleep/recheck, Explorer restart, DPI | Windows integration items in §9 verified |
| **M8 — Packaging & docs (0.5 d)** | PyInstaller spec, icon, README | exe runs on clean VM; README covers install/use |

Estimated total: **~6 developer-days** for one experienced Qt developer.

---

## 15. Acceptance Criteria (v1 release gate)

The release is acceptable when **all** of the following hold on Windows 11 x64:

1. Fresh launch shows a tray icon within 1 s, with no taskbar button and no console.
2. A full workday's usage (8 h, ≥ 8 sessions) runs without an exception and idle CPU < 0.2 %.
3. Every phase transition produces exactly one notification and one chime (or none, when toggled off).
4. Pause/resume accuracy: 20 pause/resume cycles over 10 min leave ≤ 1 s of time error.
5. Sleep/wake mid-phase settles correctly with a single notification.
6. Settings, daily stats, and window position survive a reboot.
7. Corrupting `settings.json` by hand still results in a successful launch with defaults and a `.bak` file.
8. A second instance exits within 1 s and surfaces the first.
9. `pytest -q` is green; `mypy --strict` and `ruff check` report no errors.
10. The packaged `.exe` passes the 12-step manual acceptance script (§12.3) on a clean VM with no Python installed.

---

## 16. Open Questions / v2 Backlog

- Optional task list with per-task pomodoro counts (would change `state.json` schema → `version: 2` migration needed).
- Windows 11 focus-assist aware "do not notify" mode.
- Statistics export to CSV and a small weekly bar chart.
- `--portable` flag writing data next to the exe (partially covered by fallback).
- Auto-update via `winget` (requires packaging as a winget manifest).
- Multiple named timer profiles (e.g. "Deep work 50/10", "Admin 25/5").
