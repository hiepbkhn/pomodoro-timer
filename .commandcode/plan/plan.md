# Pomodoro Timer for Windows — Implementation Plan

| Field | Value |
|---|---|
| Derived from | `.commandcode/spec/spec.md` (v1.0) |
| Document | Implementation plan (v1.0) |
| Date | 2026-12-13 |
| Target | Python 3.11+ / PyQt6 / Windows 10–11 x64 |
| Estimated effort | ~6 developer-days (single dev), 9 phases |
| Status | Ready to execute |

---

## 0. How to use this plan

1. Work phases **in order** — each phase produces a runnable app. Do not start a phase before its entry criteria are met.
2. Every task has an ID (`T-<phase>.<n>`), a list of files, implementation notes, and a **Verify** line. A task is done only when its Verify line passes.
3. Check boxes as you go; the checklist in §9 is the single source of progress truth.
4. Requirements IDs (`FR-x.y`, `NFR-x`) refer to the spec. Every implementation task names the requirements it satisfies.
5. Commit at the end of each task (see §10 for message convention). Never leave a phase half-committed.

### Definition of Done (per task)

- [ ] Code added/changed in the listed files only (or the deviation is noted in the commit body).
- [ ] `ruff check .` and `mypy src` clean for touched modules.
- [ ] Relevant tests added and `pytest -q` green.
- [ ] Verify line executed manually or automated.
- [ ] No new `# TODO` without a ticket-style note in §8 (Known gaps).

### Definition of Done (per phase)

- [ ] All tasks checked.
- [ ] Phase exit criteria met.
- [ ] App starts from a clean `%APPDATA%` (delete data dir, relaunch) without traceback.
- [ ] Manual smoke run ≥ 2 minutes with no console output errors.

---

## 1. Environment and project bootstrap

### T-0.1 — Verify toolchain

| | |
|---|---|
| Files | — |
| Requirements | — |

Notes:
- Confirm `python --version` ≥ 3.11 (dev box currently reports 3.12.10 — fine).
- Confirm a 64-bit interpreter: `python -c "import struct,sys;print(struct.calcsize('P')*8, sys.version)"`.
- Ensure `git` available if versioning is desired (repo is not initialised yet; initialise at T-0.2 only if the user wants git).

**Verify:** `python --version` prints ≥ 3.11 and 64-bit.

---

### T-0.2 — Create directory skeleton and packaging metadata

| | |
|---|---|
| Files | `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `README.md`, `.gitignore`, `src/pomodoro/__init__.py`, `src/pomodoro/__main__.py` (stub), `tests/__init__.py` |
| Requirements | §7.2 (file layout), NFR-5, NFR-7 |

Notes:
- `pyproject.toml`: `[project] name="pomodoro-timer"`, `requires-python=">=3.11"`, `dependencies=["PyQt6>=6.5,<7"]`; `[project.scripts] pomodoro = "pomodoro.__main__:main"`; `[tool.pytest.ini_options] testpaths=["tests"]`, `addopts="-q"`; `[tool.ruff] line-length=100`, `target-version="py311"`; `[tool.mypy] strict=true`, `files=["src"]`.
- Use a **src layout** so `mypy`/`pytest` see the installed package, not the cwd.
- `__init__.py` defines only `__version__ = "0.1.0"`.
- `__main__.py` stub:
  ```python
  from __future__ import annotations
  import sys


  def main(argv: list[str] | None = None) -> int:
      return 0


  if __name__ == "__main__":
      raise SystemExit(main(sys.argv[1:]))
  ```
- `.gitignore`: `.venv/`, `__pycache__/`, `*.egg-info/`, `build/`, `dist/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`.

**Verify:** `pip install -e .` succeeds; `python -m pomodoro` exits 0; `pytest -q` reports "no tests ran" without import errors.

---

### T-0.3 — Create and populate the virtual environment

| | |
|---|---|
| Files | `.venv/` (untracked) |
| Requirements | — |

Notes:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -r requirements-dev.txt
pip install -e .
```
- `requirements.txt`: `PyQt6>=6.5,<7`.
- `requirements-dev.txt`: `-r requirements.txt`, `pytest>=8`, `pytest-qt>=4.4`, `ruff>=0.6`, `mypy>=1.11`, `pyinstaller>=6.6`.
- Record the resolved Qt version in the README ("built/tested against PyQt6 x.y.z").

**Verify:** `python -c "from PyQt6.QtWidgets import QApplication; print('ok')"` prints `ok`.

---

### T-0.4 — Smoke-test that a tray icon is possible offscreen

| | |
|---|---|
| Files | scratch script (not committed) |
| Requirements | FR-2.1 |

Notes: run a 3-second script creating `QApplication`, `QSystemTrayIcon` with a solid pixmap, `show()`, then `QTimer.singleShot(3000, app.quit)`. Confirms the session can see the notification area and that `setQuitOnLastWindowClosed(False)` is needed (otherwise the app dies with no windows).

**Verify:** Icon visibly appears in the tray for 3 s, then disappears; process exits cleanly.

---

**Phase 0 exit criteria:** package imports, `python -m pomodoro` runs, tray icon is achievable on this machine.

---

## 2. Phase 1 — Infrastructure layer (paths, config, logging)

### T-1.1 — `paths.py`

| | |
|---|---|
| Files | `src/pomodoro/paths.py` |
| Requirements | FR-4.4, FR-5.1, FR-6.5, §8.1 |

Implementation notes:
- `data_dir()` resolves `POMODORO_DATA_DIR` if set (tests/portable), else `%APPDATA%\PomodoroTimer`.
- Create the directory lazily with `mkdir(parents=True, exist_ok=True)`; if creation raises `OSError`, fall back to `<exe_dir>/data` (frozen) or `<cwd>/data` (dev) and log a warning (spec §11 "unwritable %APPDATA%").
- Expose helpers: `settings_path()`, `state_path()`, `stats_path()`, `log_dir()`, `sound_dir()`, `chime_path()`.
- All paths are `pathlib.Path`; never build with string concat. Handle non-ASCII usernames by construction (no encoding assumptions).
- Cache the resolved dir in a module-level `_DATA_DIR` for the process lifetime, with a `reset_cache()` used by tests.

**Verify:** With `POMODORO_DATA_DIR` set to a temp dir, `settings_path().parent.exists()` is `True` and equals the temp dir.

---

### T-1.2 — `config.py` (dataclass + validation)

| | |
|---|---|
| Files | `src/pomodoro/config.py`, `tests/test_config.py` |
| Requirements | FR-4.2, FR-4.6, §5.1, §8.2 |

Implementation notes:
- Implement the `Config` frozen dataclass exactly as spec §5.1, plus `progress_style: str = "elapsed"`, `hotkeys_enabled: bool = True`, `window_pos: tuple[int,int] | None = None`, and `version: int = 1`.
- `RANGES: dict[str, tuple[int,int]]` for the five numeric fields; `clamp()` applies ranges field-by-field.
- `Config.from_dict(raw: Mapping[str, object]) -> Config`: start from defaults; for each known key, coerce type (bool must be `isinstance(x, bool)`, ints must reject `bool`, strings must be in an allowed literal set); clamp; ignore unknown keys; never raise.
- `Config.to_dict() -> dict[str, object]`: deterministic key order (schema order) so diffs are stable.
- `replace(**kwargs)` helper wrapping `dataclasses.replace` with validation so the settings dialog can pre-validate.
- Constants `ALLOWED_THEMES = {"system","light","dark"}`, `ALLOWED_PROGRESS = {"elapsed","remaining"}`.

**Verify:** `pytest tests/test_config.py -q` green; includes cases for `focus_min=0 → 1`, `focus_min="abc" → default`, `theme="neon" → "system"`, unknown key ignored, `to_dict()` round-trips.

---

### T-1.3 — `storage.py` (atomic JSON)

| | |
|---|---|
| Files | `src/pomodoro/storage.py`, `tests/test_storage.py` |
| Requirements | FR-4.4, FR-4.5, NFR-2, §11 |

Implementation notes:
- `read_json(path) -> dict | None`: missing file → `None`; `JSONDecodeError`/`UnicodeDecodeError`/`OSError` → back up to `<name>.bak` (overwrite previous `.bak`), log warning, return `None`.
- `write_json(path, data)`: serialize with `json.dumps(..., indent=2, ensure_ascii=False)`; write to `path.with_suffix(path.suffix + ".tmp")` in the **same directory**; `f.flush()` + `os.fsync(f.fileno())`; `os.replace(tmp, path)`. Wrap in `try/except OSError` → log error, return `False`.
- `FileStore` thin class bound to a path exposing `load(default)` / `save(obj)` so `settings.py`-level code (in `config.py`/`app.py`) stays terse.
- No locking needed (single process, single writer), but note it in a docstring.

**Verify:** `test_storage.py`: corrupt JSON → `.bak` exists and `load` yields default; save then read yields equal dict; simulated `OSError` (monkeypatched `os.replace`) is swallowed and logged.

---

### T-1.4 — `logging_setup.py`

| | |
|---|---|
| Files | `src/pomodoro/logging_setup.py` |
| Requirements | FR-6.5 |

Implementation notes:
- `RotatingFileHandler(log_dir()/"app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")`.
- Level `DEBUG` when `POMODORO_DEBUG=1`, else `INFO`.
- Format: `%(asctime)s %(levelname)-7s %(name)s: %(message)s`.
- Console handler only in dev (`sys.stderr is not None` — under `pythonw` it is `None`, which is exactly the guard needed).
- `install_excepthook(app)`: log uncaught exceptions, show a one-shot `QMessageBox.critical` with "Details are in app.log", then continue (do not crash-loop). Guard against recursive failures with a flag.

**Verify:** Launch with `POMODORO_DEBUG=1`, confirm `app.log` exists with the startup line; force an exception in a slot and see it logged, no traceback dialog loop.

---

**Phase 1 exit criteria:** Config round-trips through disk; corrupt file recovery works; logs written under `%APPDATA%\PomodoroTimer\logs`.

---

## 3. Phase 2 — Timer engine (pure domain, highest risk)

### T-2.1 — `engine.py` skeleton and data types

| | |
|---|---|
| Files | `src/pomodoro/engine.py` |
| Requirements | FR-1.1, §5.1, §7.3 |

Notes:
- `Phase`, `Status` enums with `str` values as in the spec.
- `Session` frozen dataclass with `phase, status, duration_s, remaining_s, completed_focus`.
- `PomodoroEngine(QObject)` with signals exactly as §7.3: `ticked`, `phase_changed(old,new)`, `phase_completed(Session)`, `status_changed(Status)`.
- Constructor takes `config`, `clock=time.monotonic`, `timer_factory=None` (defaults to `QTimer` with 250 ms interval). **Store no widget imports.**
- Internal state: `_phase`, `_status`, `_duration_s`, `_elapsed_before_pause_s`, `_base_clock`, `_completed_focus`, `_transition_guard` (bool).

**Verify:** `python -c "from pomodoro.engine import PomodoroEngine, Phase"` imports with no Qt widget imports (`grep -n "QtWidgets" src/pomodoro/engine.py` returns nothing).

---

### T-2.2 — Timing core: start/pause/resume/remaining

| | |
|---|---|
| Files | `src/pomodoro/engine.py`, `tests/test_engine.py` |
| Requirements | FR-1.2, FR-1.5, FR-1.6, FR-1.9, FR-1.10, NFR-2 |

Implementation notes:
```python
def _elapsed(self) -> float:
    if self._status is Status.RUNNING:
        return self._elapsed_before_pause_s + (self._clock() - self._base_clock)
    return self._elapsed_before_pause_s


def remaining_s(self) -> float:
    return max(0.0, self._duration_s - self._elapsed())
```
- `start(phase=FOCUS)`: set `_duration_s = self._duration_for(phase)`, `_elapsed_before_pause_s = 0`, `_base_clock = clock()`, status RUNNING, start the QTimer, emit `status_changed` + `ticked`.
- `pause()`: `_elapsed_before_pause_s = self._elapsed()` (capture *before* touching status), status → PAUSED, stop timer.
- `resume()`: `_base_clock = clock()`, status → RUNNING, start timer.
- `reset()`: `_elapsed_before_pause_s = 0`, keep phase/status semantics per spec table (spec §5.2 says reset → same phase, STOPPED). Stop timer.
- `_on_tick()`: emit `ticked(self.session())`; if `remaining_s() <= 0` → `_complete()`.
- Rounding: never compute remaining by subtraction in the UI; always call `remaining_s()`.

**Verify:** `test_engine.py::test_pause_resume_no_drift` — fake clock advanced in 0.3 s steps over 20 pause/resume cycles; assert total absolute error < 1 s (spec FR-1.6 / acceptance #4).

---

### T-2.3 — Transition rules and cycle counter

| | |
|---|---|
| Files | `src/pomodoro/engine.py`, `tests/test_engine.py` |
| Requirements | FR-1.3, FR-1.7, FR-1.9, §5.2, §5.3, §5.4 |

Implementation notes:
- `_complete()` guarded by `_transition_guard`; if already true, return immediately (FR-1.7).
- Emit `phase_completed(old_session)` **before** mutating state, but compute the next phase first so the payload is accurate. Then:
  1. If old phase was `FOCUS`: `_completed_focus += 1` (only here — never on skip/reset).
  2. Choose next per §5.3 pseudocode.
  3. If next is `FOCUS` and old was `LONG_BREAK`: `_completed_focus = 0` (reset before starting focus).
  4. Build next session at full duration; `auto_start` per §5.3 matrix (`auto_start_breaks` for focus→break, `auto_start_focus` for break→focus).
  5. Emit `phase_changed(old, new)`, `status_changed`.
- `skip()`: mirror `_complete()` selection logic but **do not** increment `_completed_focus`; the auto-start rule still applies (a skipped focus should still lead to a break). Document this decision in the docstring.
- `stop()` → `IDLE`, status STOPPED, timer stopped, counters untouched.
- `reset_cycle()` → `_completed_focus = 0`.

**Verify:** `test_engine.py` covers:
- 4× focus → 3 short breaks, then long break (`test_cycle_sequence`).
- `test_skip_does_not_count`.
- `test_reset_does_not_count`.
- `test_completion_is_idempotent` (call `_complete()` twice via two ticks past expiry → one `phase_completed` emission; use a signal recorder list).
- `test_auto_start_matrix` (4 cells of §5.3).

---

### T-2.4 — Suspend/wake recheck and config application

| | |
|---|---|
| Files | `src/pomodoro/engine.py`, `tests/test_engine.py` |
| Requirements | FR-1.8, FR-4.3, §11 (sleep row, clock-backwards row) |

Notes:
- `recheck()` public method: recompute `remaining_s()`; if `<= 0` → `_complete()` exactly once; else emit `ticked`. Called by the power-broadcast handler and on window show.
- Expiry while suspended must **not** cascade (test: jump clock +1 h when focus had 5 min left → one completion, lands in break at full duration, not in focus-again).
- Clock moved backwards → `remaining_s()` clamps to `duration` at most: `min(duration, max(0, ...))`.
- `apply_config(cfg)`: store new config; **do not** change `_duration_s` of the current phase; next `start()`/transition uses new values. Emit nothing.

**Verify:** `test_engine.py::test_suspend_expiry_single_completion`, `::test_apply_config_mid_run_preserves_current_phase`.

---

### T-2.5 — Snapshot / restore

| | |
|---|---|
| Files | `src/pomodoro/engine.py`, `tests/test_engine.py` |
| Requirements | FR-5.1, FR-5.2, §8.3 |

Notes:
- `snapshot() -> dict` matching §8.3 exactly, with `saved_at` as ISO-8601 local time and `remaining_s` rounded to 1 decimal.
- `restore(snapshot) -> bool`: validate keys/enums/ranges; if `status == "running"`, treat as **paused** on restore (never auto-run from disk) and return `True` if `remaining_s > 0` and `saved_at` within 24 h; else `False`.
- Restoration never emits `phase_completed`.

**Verify:** `test_engine.py::test_snapshot_roundtrip`, `::test_restore_stale_rejected`, `::test_restore_running_becomes_paused`.

---

**Phase 2 exit criteria:** `pytest tests/test_engine.py` green; `coverage report` shows `engine.py` ≥ 90 % (`pytest --cov=src/pomodoro --cov-report=term-missing tests/test_engine.py`; add `pytest-cov` to dev deps).

---

## 4. Phase 3 — Tray UX

### T-3.1 — `icon.py` painter

| | |
|---|---|
| Files | `src/pomodoro/icon.py`, `tests/test_icon.py` |
| Requirements | FR-2.2, FR-2.3, FR-2.4, §6.1, NFR-4 |

Notes:
- `render_icon(phase, status, progress, minutes: int | None, size_px: int) -> QPixmap` — pure function of its args so it is testable and cacheable.
- Use `QPainter` with `RenderHint.Antialiasing`; `painter.setPen(QPen(color, 2.0, cap=Qt.PenCapStyle.RoundCap))`; draw background ring at 25 % alpha, then `drawArc` from 90° × 16 (12 o'clock) for `progress * 360 * 16`.
- Minutes text: `QFont` pixel size `max(7, size*0.42)`, `Qt.AlignmentFlag.AlignCenter`, only when `minutes is not None`. Use a condensed/default font; do not load a custom font file.
- Paused: draw ring at 40 % opacity + two 2×5 px rounded bars in the center (pause glyph).
- Idle: full grey ring, no arc.
- Colors as constants: `COLOR_FOCUS`, `COLOR_SHORT`, `COLOR_LONG`, `COLOR_IDLE`, `COLOR_TEXT` (text color chosen for contrast against each phase color — compute once, hard-code the verified values).
- Cache key: `(phase, status, round(progress, 2), minutes, size)` in a small `dict`, capped at 32 entries.

**Verify:** `test_icon.py::test_renders_all_states` — for each (phase, status) × sizes 16/24/32 produce a non-null pixmap and no exception; `::test_cache_hits` — identical args return the same `QPixmap` object (`is`).

---

### T-3.2 — `tray.py` controller

| | |
|---|---|
| Files | `src/pomodoro/tray.py` |
| Requirements | FR-2.1, FR-2.5, FR-2.6, FR-2.7, FR-2.8, FR-2.9, §6.2 |

Notes:
- `TrayController(QObject)` owns `QSystemTrayIcon` + `QMenu`. Constructor takes the engine and a callback bundle (`on_show_window`, `on_settings`, `on_about`, `on_quit`).
- Connect `engine.ticked` → `_refresh()`; `engine.phase_changed/status_changed` → `_rebuild_menu()` + `_refresh(force=True)`.
- `_refresh(force=False)`: compute `remaining = engine.remaining_s()`; derive `minutes = ceil(remaining/60)` when `show_tray_minutes` and duration ≥ 20 min; compute `progress = elapsed/duration`; only call `setIcon()` when the cache key changes (FR-2.4). Tooltip per §6.2 formatting rules.
- Menu built in `aboutToShow` (never mutate a menu while it is open): clear, then add header action (disabled), separator, then exactly one of Start/Pause/Resume, then Skip (hidden when IDLE), Reset phase, Reset cycle, separator, checkable "Show timer window", Settings…, disabled "Today: …" line, separator, About, Exit.
- Header text: `Focus · 17:42 remaining` / `Paused · 17:42 remaining` / `Idle — ready`.
- `activated` signal: `Trigger` (left click) → toggle window; `Context` → let Qt show the menu (`setContextMenu`).
- Guard: if `not QSystemTrayIcon.isSystemTrayAvailable()` → log + call `on_tray_unavailable()` (Phase 7 handles the UX).
- Start a 30 s `QTimer` that re-`show()`s the icon if `isVisible()` becomes false (Explorer restart, FR-2.9).

**Verify:** Run app, start timer from menu → tooltip counts down, ring progresses, menu label flips Start→Pause; Task Manager shows idle CPU < 0.2 % (§10 NFR-1) with the app idle in tray.

---

### T-3.3 — `app.py` bootstrap wiring

| | |
|---|---|
| Files | `src/pomodoro/app.py`, `src/pomodoro/__main__.py` |
| Requirements | FR-2.1, FR-6.3, §7.1 |

Notes:
- `PomodoroApp` owns: `QApplication` (with `setQuitOnLastWindowClosed(False)`, `setApplicationName("Pomodoro Timer")`, `setOrganizationName("PomodoroTimer")`), config, storage, engine, tray controller.
- `main(argv)` in `__main__.py` parses `--headless` (§FR-6.6) and `--version`, builds `PomodoroApp`, returns `app.exec()`.
- Do **not** call `sys.exit()` inside slots; route quit through `on_quit` (Phase 7 adds confirmation + flush).
- Dev convenience: `--debug` sets `POMODORO_DEBUG` semantics before logging init.

**Verify:** `python -m pomodoro` shows tray icon, menu works, `Exit` terminates the process and leaves no stray `python.exe`.

---

**Phase 3 exit criteria:** Manual acceptance steps 1–2 and 5 (spec §12.3) pass.

---

## 5. Phase 4 — Notifications and sound

### T-4.1 — `sound.py`

| | |
|---|---|
| Files | `src/pomodoro/sound.py` |
| Requirements | FR-3.4, FR-3.6, NFR-6, §9 (sound row) |

Notes:
- Import `winsound` **inside** functions or behind `if sys.platform == "win32"` so non-Windows test collection works (NFR-6).
- `ensure_chime() -> Path | None`: generate a ~700 ms 44.1 kHz mono 16-bit PCM WAV at `chime_path()` if absent: two sine tones (880 Hz 300 ms, 1318.5 Hz 400 ms) with 15 ms linear fade in/out to avoid clicks. Write the WAV header manually (`struct`/`wave` module) — no external assets.
- `play_chime(enabled: bool) -> bool`: no-op `False` when disabled/missing; `winsound.PlaySound(str(path), SND_FILENAME|SND_ASYNC|SND_NODEFAULT)`; catch `RuntimeError`/`OSError` → log once (module-level `_warned` flag) → `False`.
- Do not block the UI thread (SND_ASYNC).

**Verify:** Click "Test sound" (temporary binding during dev): chime plays, file appears in `%APPDATA%\PomodoroTimer\sounds`; deleting the file regenerates it on next play.

---

### T-4.2 — `notifications.py`

| | |
|---|---|
| Files | `src/pomodoro/notifications.py` |
| Requirements | FR-3.1, FR-3.2, FR-3.3, §6.4 |

Notes:
- `Notifier(QObject)` wrapping the `QSystemTrayIcon`; `notify(title, body)` → `tray.showMessage(title, body, icon, 8000)` when `tray.supportsMessages()` else `_fallback_popup(title, body)`.
- Fallback popup: frameless `QWidget` with `Qt.WindowType.ToolTip`-like flags (`FramelessWindowHint | WindowStaysOnTopHint | Tool`), positioned bottom-right of `primaryScreen().availableGeometry()` minus 16 px margin, auto-close `QTimer` 8 s, click dismisses, opacity fade via `QPropertyAnimation` (150 ms in). Keep a reference to avoid GC (common Qt bug).
- Message templates live as module-level constants mirroring the §6.4 table so copy is testable.
- `build_message(event: Literal["focus_done","break_done","auto_start","tray_restore"], ctx) -> tuple[str,str]` pure function → unit-testable without widgets.

**Verify:** `pytest` test for `build_message` all four events; manual: mock `supportsMessages()` → fallback popup appears bottom-right and self-dismisses.

---

### T-4.3 — Wire transitions to notify + chime

| | |
|---|---|
| Files | `src/pomodoro/app.py` |
| Requirements | FR-3.1, FR-3.6, FR-3.7 |

Notes:
- Connect `engine.phase_completed` → `_on_phase_completed(old_session)`: choose event type from old phase + whether next auto-started (spec §5.3 wording), call `notifier.notify(...)` (only when `config.notifications_enabled`) and `sound.play_chime(config.sound_enabled)`.
- Notification must fire **after** the tray icon has updated (connect order: engine → tray first, then notifier) so the icon in the toast is current.
- Never notify on `skip` (only natural expiry emits `phase_completed`).

**Verify:** Set focus to 1 min in a temporary config, run, confirm exactly one toast + one chime; toggle sound off → silent, toast still appears.

---

**Phase 4 exit criteria:** Manual acceptance step 3 passes; notification copy matches §6.4 verbatim.

---

## 6. Phase 5 — Settings, persistence, statistics

### T-5.1 — `stats.py`

| | |
|---|---|
| Files | `src/pomodoro/stats.py`, `tests/test_stats.py` |
| Requirements | FR-5.3, FR-5.4, §8.4 |

Notes:
- `StatsStore` with in-memory `current` + `history`, backed by `stats.json` via `storage.FileStore`.
- `add_focus(seconds)` / `add_break(seconds)` call `_rollover_if_needed(today)` first (compare ISO date; on change push current into history, cap at 30 FIFO, reset counters).
- Debounced save: `QTimer(singleShot)` 2 s; `flush()` for quit.
- `summary_line() -> str` → `"Today: 3 pomodoros · 1h 15m focused"` (format minutes under an hour, e.g. `"45m focused"`; zero → `"No pomodoros yet today"`).
- Guard against clock going backwards (date < current) → log, do not roll over, do not corrupt.

**Verify:** `test_stats.py`: add 3 focus sessions → summary text; simulate date change via injected `today` provider → history length 1, current reset; 40 rollovers → history == 30; flush writes file.

---

### T-5.2 — Settings dialog

| | |
|---|---|
| Files | `src/pomodoro/settings_dialog.py` |
| Requirements | FR-4.1, FR-4.2, FR-4.3, FR-4.6, §6.5 |

Notes:
- `SettingsDialog(QDialog)`; layout per §6.5 table with `QGroupBox` + `QFormLayout`; no tabs (single scroll area) for v1.
- Spin boxes get `range`, `suffix=" min"`, `value`, and `setKeyboardTracking(False)` (avoid signal storms / half-typed values).
- Keep a `_draft: Config`; every widget `valueChanged` updates the draft and calls `_validate()` which enables/disables `OK`.
- "Test notification"/"Test sound" buttons call injected callbacks (they should use the *draft's* toggles, and temporarily enable even if off — with a hint label "(playback test ignores the toggle)").
- If the phase type whose duration is being changed is currently RUNNING/PAUSED, show an inline hint label: "Applies to the next focus session." (FR-4.3).
- Buttons: `OK | Cancel | Apply` — `Apply` saves without closing (keeps dialog open); `Cancel` reverts.
- `Start with Windows` checkbox delegates to `autostart.set_enabled()` (Phase 7); until then, disabled with tooltip "coming in the next phase".
- Footer: "Open data folder" (`os.startfile(data_dir())`), "Reset all settings" (confirm → defaults).
- Do not build the dialog at startup; construct on demand and `deleteLater()` on close (keeps RSS low).

**Verify:** Change focus to 30 → OK → tooltip/next session uses 30; Cancel after edits changes nothing; entering `0` is impossible (clamped); Apply keeps dialog open.

---

### T-5.3 — Persistence wiring in `app.py`

| | |
|---|---|
| Files | `src/pomodoro/app.py` |
| Requirements | FR-4.4, FR-4.5, FR-5.1, FR-5.2 |

Notes:
- Startup sequence: `install_logging()` → `Config.load()` (on failure log + defaults) → `engine = PomodoroEngine(config)` → `stats = StatsStore()` → `tray` → `notifier` → `state restore check` → `tray.show()` → `notifier.notify(tray_restore)`.
- Save settings on: dialog OK/Apply, window move (debounced 2 s, Phase 6), autostart toggle.
- Save `state.json` on: `phase_changed`, `status_changed`, and every 30 s while RUNNING (cheap; guards against hard kill).
- Interrupted-session offer: if `restore()` returns `True` but `remaining < saved duration` (i.e., it was mid-run), add a tray menu action "Resume interrupted session (12:03 remaining)" (Phase 3 menu gains this optional row dynamically).
- `apply_config(cfg)` on the engine after any save.

**Verify:** Start 25 min focus, kill process from Task Manager at 5 min, relaunch → tray shows "Resume interrupted session (20:00…)" and applying it restores the phase paused.

---

**Phase 5 exit criteria:** Manual acceptance steps 6, 10, 12 pass except the parts depending on Phase 6/7.

---

## 7. Phase 6 — Timer window

### T-6.1 — `timer_window.py`

| | |
|---|---|
| Files | `src/pomodoro/timer_window.py` |
| Requirements | FR-2.6, FR-2.8, §6.3 |

Notes:
- 280×140, `Qt.WindowType.Tool` (or `Window` when `show_in_taskbar`), `FramelessWindowHint`; `setAttribute(WA_TranslucentBackground)` + `paintEvent` drawing a rounded rect (radius 12) with `QPainterPath`, fill from palette, 1 px border at 10 % alpha.
- Content: phase label (uppercase, letter-spacing 1 px, 11 px, 60 % opacity), monospace countdown `mm:ss` at 42 px (`QFont` with `QFontDatabase.systemFont(FixedFont)`), 3 px progress bar drawn manually (not `QProgressBar` to keep styling exact), two flat `QToolButton`s (⏵/⏸ and ⏭) with `setToolTip` + `setAccessibleName`.
- Drag: `mousePressEvent` stores `globalPosition() - frameGeometry().topLeft()`; `mouseMoveEvent` moves the window. Dragging must not start when clicking buttons (child widgets consume the event naturally).
- `showEvent` → `engine.recheck()` (FR-1.8 safety). `Esc`/close → `hide()`; never quit.
- `always_on_top` toggling requires re-applying window flags at runtime: `setWindowFlag(WindowStaysOnTopHint, on)` + `show()` (documented Qt quirk); preserve position.
- `set_phase_colors()` from the same palette constants as `icon.py` (import them; do not duplicate hex values).
- No focus stealing on programmatic show: use `show()` then `raise_()` only when triggered by user; use `WA_ShowWithoutActivating` for auto-show on phase change if the user enabled "show window on transition" (v1: do not auto-show).

**Verify:** Window appears on left-click, countdown matches tray tooltip to the second, drag works, Esc hides, timer keeps running, always-on-top toggle works without killing the window.

---

### T-6.2 — Position persistence

| | |
|---|---|
| Files | `src/pomodoro/timer_window.py`, `src/pomodoro/app.py` |
| Requirements | §6.3 |

Notes:
- On first show: `window_pos` from config, else bottom-right minus 24 px of `primaryScreen().availableGeometry()`.
- Clamp restored position into the virtual desktop (`QGuiApplication.screens()` union) so a monitor unplug does not strand the window off-screen (important, easy to miss).
- Persist on `moveEvent` debounced 2 s.

**Verify:** Move window, restart app → same position. Set `window_pos` to `[99999, 99999]` by hand, restart → window appears on-screen.

---

**Phase 6 exit criteria:** Manual acceptance step 11 passes.

---

## 8. Phase 7 — Windows integration

### T-7.1 — Single instance

| | |
|---|---|
| Files | `src/pomodoro/single_instance.py`, `src/pomodoro/app.py` |
| Requirements | FR-6.1, §9 |

Notes:
- `SingleInstance(QObject)`: `QLocalServer` with name `PomodoroTimer-<sid>` (sid via `os.environ.get("USERNAME")` + `os.getpid()` of explorer is overkill — use the username, sanitized). On `newConnection`: read one line, emit `activate_requested`, respond `ok`, close.
- Startup: try `QLocalSocket.connectToServer(name)` with 200 ms timeout; if connected → send `"show"` → `return 0` (exit). Else `listen()` (remove stale pipe first if `listen` fails: `QLocalServer.removeServer(name)` then retry once).
- Fallback if `QLocalServer` unsupported: `QSharedMemory` probe.
- `activate_requested` → show timer window (`raise_` + `activateWindow`) and show a tray notification "Already running".

**Verify:** Launch twice; second process exits within ~0.3 s with code 0, first surfaces its window. Also verify stale-pipe recovery: kill the first process with Task Manager during dev, relaunch (if using `removeServer` fallback).

---

### T-7.2 — Autostart via HKCU Run

| | |
|---|---|
| Files | `src/pomodoro/autostart.py`, `src/pomodoro/settings_dialog.py` |
| Requirements | FR-6.4, §9 |

Notes:
- `set_enabled(bool) -> bool`, `is_enabled() -> bool` using `winreg` (import guarded by `sys.platform == "win32"`; return `False` on other platforms so tests can run).
- Key `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value name `PomodoroTimer`.
- Command: frozen → `f'"{sys.executable}" --headless'`; dev → `f'"{sys.executable}" -m pomodoro --headless'` (detect `getattr(sys, "frozen", False)`).
- Write with `REG_SZ`; delete on disable; tolerate `FileNotFoundError` when deleting a missing value.
- Settings dialog: after toggling, verify by re-reading; on failure show a warning label with the registry path and revert the checkbox.
- Startup mode: `--headless` sets `start_minimized`, which suppresses the "Running in the notification area" toast.

**Verify:** Toggle on → value exists in `reg query HKCU\...\Run`; toggle off → absent. Log out/in (or reboot) → app starts with tray icon only, no window.

---

### T-7.3 — Hotkeys

| | |
|---|---|
| Files | `src/pomodoro/hotkeys.py`, `src/pomodoro/app.py` |
| Requirements | §6.2 (global shortcuts) |

Notes:
- `HotkeyFilter(QAbstractNativeEventFilter)`: owns a `{id > callbacks}` map; `register()` → `RegisterHotKey(hwnd, id, MOD_CONTROL|MOD_ALT, vk)`; vk for Space `0x20`, Right `0x27`; unregister on shutdown (loop over ids + `UnregisterHotKey`).
- `nativeEventFilter`: compare `msg.message == WM_HOTKEY (0x0312)`, dispatch by `wParam`.
- Failure (`RegisterHotKey` returns 0) → log `GetLastError()`, expose `unavailable: set[str]`; Settings shows "unavailable" next to the hotkey row; no dialog.
- Requires a window handle: create an invisible 1×1 `QWidget` as the message receiver and pass `int(widget.winId())`.
- Guard import of `ctypes.wintypes` by platform; no-op shim on non-Windows.

**Verify:** `Ctrl+Alt+Space` starts/pauses while focus is in Notepad; `Ctrl+Alt+Right` skips. Register the same combo in another app first → our app logs a warning and Settings shows unavailable.

---

### T-7.4 — Power/session events and tray recovery

| | |
|---|---|
| Files | `src/pomodoro/power_events.py` (or extend `hotkeys.py` filter), `src/pomodoro/app.py` |
| Requirements | FR-1.8, FR-2.9, §9 (power row, Explorer restart row) |

Notes:
- Extend the native event filter to handle `WM_POWERBROADCAST (0x0218)` with `PBT_APMRESUMEAUTOMATIC (0x0012)` / `PBT_APMRESUMESUSPEND (0x0007)` → `engine.recheck()`.
- `WM_WTSSESSION_CHANGE (0x02B1)` → on `WTS_SESSION_UNLOCK` → `recheck()` + refresh tray icon.
- Register for session notifications via `WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_THIS_SESSION)`; unregister on quit (best effort, wrapped in try/except).
- Existing 30 s tray visibility poll from T-3.2 covers Explorer restart; add a log line when the icon is restored.
- `QApplication.aboutToQuit` → `stats.flush()`, `state.save()`, `sound.stop()` (no-op), `autostart` untouched.

**Verify:** Manual acceptance step 6 (sleep 3 min) and step 8 (kill Explorer, restart → icon returns ≤ 30 s).

---

### T-7.5 — Quit flow, tray-unavailable UX, About dialog

| | |
|---|---|
| Files | `src/pomodoro/app.py`, `src/pomodoro/about.py` |
| Requirements | FR-6.2, §11 (tray unavailable row) |

Notes:
- `on_quit()`: if `engine` is RUNNING/PAUSED → save state silently (no dialog, per FR-6.2 default) → `app.quit()`. Show a `QMessageBox` **only** on explicit "Exit" if the session is running and the user has enabled "Confirm exit" (not in v1 config; so: no dialog, just save).
- Tray unavailable at startup: keep a hidden `timer_window` usable + one-time `QMessageBox.warning` ("Notification area unavailable — the timer window is shown instead."), set `timer_window.show()`, continue polling for 5 min then give up with a log line.
- `AboutDialog`: app name, version from `__version__`, Qt version (`QT_VERSION_STR`), Python version, data folder path (selectable text), "Open logs" button, license line.

**Verify:** Exit while running → relaunch offers resume; kill Explorer before launch (rare) → warning appears and window is usable.

---

**Phase 7 exit criteria:** Manual acceptance steps 1–12 all pass on Windows 11.

---

## 9. Phase 8 — Packaging, docs, release

### T-8.1 — Icon asset

| | |
|---|---|
| Files | `assets/pomodoro.ico`, `assets/icon.png` (256 px source for docs) |
| Requirements | §13 |

Notes: Generate the multi-resolution `.ico` (16, 24, 32, 48, 64, 128, 256) with a one-off `tools/make_icon.py` using `QPainter` (same ring visual, 256 px canvas) + Pillow **dev-only** dependency, or hand-author a flat tomato glyph. Commit both script and output so the build is reproducible.

**Verify:** Windows shows a crisp icon in Explorer at small and large sizes; PyInstaller build embeds it.

---

### T-8.2 — PyInstaller spec

| | |
|---|---|
| Files | `pomodoro.spec`, `build.ps1` |
| Requirements | §13 |

Notes:
- `Analysis(['src/pomodoro/__main__.py'], pathex=['src'], excludes=['tkinter','PyQt6.QtWebEngineCore','PyQt6.QtWebEngineWidgets','PyQt6.Qt3DCore','PyQt6.QtQuick','PyQt6.QtQml','pytest'])`.
- `EXE(..., console=False, icon='assets/pomodoro.ico', name='PomodoroTimer', version=version_file)`; `version_file` generated by `build.ps1` from `__version__` (`FileDescription`, `ProductName`, `FileVersion`, `LegalCopyright`).
- Onefile for distribution; keep a `--onedir` variant flag in `build.ps1` for faster debugging.
- Post-build sanity: `dist\PomodoroTimer.exe --version` should print and exit 0 **without** a console flash (note: console apps print to nothing under `--noconsole`; instead write a `--version` result to `%TEMP%` during smoke test, or accept a silent exit code).

**Verify:** Build succeeds; exe < 45 MB; launching it on a machine with no Python installs shows the tray icon.

---

### T-8.3 — README

| | |
|---|---|
| Files | `README.md` |
| Requirements | §13 |

Notes: Sections — What it is (with screenshot), Install (exe + SmartScreen note), Run from source, Usage table (tray actions + hotkeys), Settings reference (the §6.5 table), Data locations, Troubleshooting (notifications silent, hotkey unavailable, tray hidden by Windows 11 overflow), Building, License.

**Verify:** A fresh reader can go from clone → running app using only the README.

---

### T-8.4 — Release gate

| | |
|---|---|
| Files | — |
| Requirements | §15 (all 10 criteria) |

Notes: Execute §12.3 manual script against `dist\PomodoroTimer.exe` on a clean VM; run `pytest -q`, `mypy src`, `ruff check .`; tag `v1.0.0`; attach exe + checksum to release.

**Verify:** All 10 spec acceptance criteria signed off in a short release note.

---

## 10. Dependency graph and sequencing

```
Phase 0 (bootstrap)
   └→ Phase 1 (paths/config/storage/logging)
        └→ Phase 2 (engine)  ← highest risk, do early
             ├→ Phase 3 (tray)  ──┐
             │    └→ Phase 4 (notify+sound)
             │         └→ Phase 5 (settings/stats/persistence)
             │              └→ Phase 6 (timer window)
             │                   └→ Phase 7 (Windows integration)
             └───────────────────────┘
                        └→ Phase 8 (packaging/release)
```

Parallelisable once Phase 2 lands: **icon.py+test (3.1)** and **sound/notifications (4.1–4.2)** touch disjoint files and can be built concurrently by two people.

### Critical path and buffers

| Risk | Impact | Mitigation | Buffer |
|---|---|---|---|
| Tray icon painting/DPI looks wrong on real taskbar | UX polish churn | Validate at 100 %/150 %/200 % scaling in Phase 3; keep sizes parametric | +0.25 d |
| Timing drift or sleep/wake cascade bugs | Wrong core behavior | Fake-clock unit tests written in Phase 2 before UI exists | +0.25 d |
| Hotkey registration collisions | Feature unavailable | Non-fatal by design; Settings surfaces state | +0.25 d |
| PyInstaller onefile slowness/AV false positives | Distribution polish | Offer onedir build; document SmartScreen | +0.5 d |
| Windows toast API differences (10 vs 11) | Notifications missing | Fallback popup covered in Phase 4 | +0.25 d |

---

## 11. Test plan mapping

| Spec § | Test file / step | Phase |
|---|---|---|
| FR-1.x engine semantics | `tests/test_engine.py` | 2 |
| FR-1.6 pause/resume accuracy | `test_pause_resume_no_drift` | 2 |
| FR-1.8 suspend/wake | `test_suspend_expiry_single_completion` | 2 |
| FR-2.2–2.4 icon rendering/cache | `tests/test_icon.py` | 3 |
| FR-2.5–2.7 menu/tooltip | manual steps 1–2, 11 | 3 |
| FR-3.x notification copy + fallback | `tests/test_notifications.py` (copy), manual 3 | 4 |
| FR-4.x settings validation/persistence | `tests/test_config.py`, `test_storage.py` | 1, 5 |
| FR-5.3–5.4 stats rollover | `tests/test_stats.py` | 5 |
| FR-6.1 single instance | manual step 9 | 7 |
| FR-6.4 autostart | manual step 7 | 7 |
| NFR-1 idle CPU/RSS | Task Manager + `psutil` spot check | 3, 7 |
| NFR-5 lint/types/coverage | CI command block | every phase |
| §15 release gate | §12.3 full script on clean VM | 8 |

### Per-phase command block

```powershell
ruff check .
mypy src
pytest -q
python -m pomodoro        # 2-minute smoke
```

---

## 12. Task checklist

### Phase 0 — Bootstrap
- [ ] T-0.1 Verify toolchain
- [ ] T-0.2 Directory skeleton + packaging metadata
- [ ] T-0.3 Virtualenv + dependencies
- [ ] T-0.4 Tray feasibility smoke test

### Phase 1 — Infrastructure
- [ ] T-1.1 `paths.py`
- [ ] T-1.2 `config.py` + tests
- [ ] T-1.3 `storage.py` + tests
- [ ] T-1.4 `logging_setup.py`

### Phase 2 — Engine
- [ ] T-2.1 Engine skeleton + data types
- [ ] T-2.2 Timing core + drift test
- [ ] T-2.3 Transitions + cycle counter + tests
- [ ] T-2.4 Recheck + config application + tests
- [ ] T-2.5 Snapshot/restore + tests
- [ ] Gate: `engine.py` coverage ≥ 90 %

### Phase 3 — Tray
- [ ] T-3.1 `icon.py` painter + tests
- [ ] T-3.2 `tray.py` controller
- [ ] T-3.3 `app.py` bootstrap
- [ ] Gate: manual steps 1–2

### Phase 4 — Notifications & sound
- [ ] T-4.1 `sound.py` + chime generation
- [ ] T-4.2 `notifications.py` + copy tests
- [ ] T-4.3 Wire transitions
- [ ] Gate: manual step 3

### Phase 5 — Settings & persistence
- [ ] T-5.1 `stats.py` + tests
- [ ] T-5.2 Settings dialog
- [ ] T-5.3 Persistence wiring + interrupted-session offer
- [ ] Gate: manual steps 6, 12

### Phase 6 — Timer window
- [ ] T-6.1 `timer_window.py`
- [ ] T-6.2 Position persistence + off-screen clamp
- [ ] Gate: manual step 11

### Phase 7 — Windows integration
- [ ] T-7.1 Single instance
- [ ] T-7.2 Autostart
- [ ] T-7.3 Hotkeys
- [ ] T-7.4 Power/session events + tray recovery
- [ ] T-7.5 Quit flow, tray-unavailable UX, About
- [ ] Gate: manual steps 1–12

### Phase 8 — Release
- [ ] T-8.1 Icon asset
- [ ] T-8.2 PyInstaller spec + build script
- [ ] T-8.3 README
- [ ] T-8.4 Release gate on clean VM

---

## 13. Commit convention

```
<phase><task>: <imperative summary>

feat(engine): compute countdown from monotonic clock
fix(tray): avoid rebuilding menu while open
test(storage): cover corrupt json backup
chore(build): add pyinstaller spec
```

Rules:
- One task per commit.
- Reference requirement IDs in the body, e.g. `Refs: FR-1.6, NFR-2`.
- Never commit `%APPDATA%` artifacts, `.venv`, `dist/`, or generated WAV files.
- Phase gate commits get the tag `phase/<n>-done` (lightweight) so a regression can be bisected by phase.

---

## 14. Known gaps / deferred (track here, do not silently add)

| Item | Why deferred | Revisit |
|---|---|---|
| Evaluate Windows "focus assist" state | Needs `winrt`-style API, not necessary for v1 | v1.1 |
| `QSystemTrayIcon` balloon vs WinRT toast on Win10 | Native toast gives richer controls; balloon is sufficient and dependency-free | v1.1 |
| `--portable` data-next-to-exe flag (beyond the automatic fallback) | Fallback covers the main failure case | v1.1 |
| Per-profile durations (Deep Work 50/10) | Schema migration to `version: 2` | v2 |
| CSV stats export | Nice-to-have | v2 |
| Auto-update via winget manifest | Distribution infrastructure | v2 |
| Localisation (`.ts`/`QTranslator`) | Strings are already externalised in `notifications.py`/`tray.py`; translation pass later | v2 |
