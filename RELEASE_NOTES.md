# Release notes - v1.0.0

## Artifact

| | |
|---|---|
| File | `dist\PomodoroTimer.exe` |
| Size | 34.5 MB (onefile, target < 45 MB) |
| SHA-256 | `119C1F152A2CA04D0CA32E72870615DE6164C71CCB90E5CCF0BFFC212C56C489` |
| Version resource | `FileDescription=Pomodoro Timer - tray focus timer`, `ProductName=Pomodoro Timer`, `FileVersion=1.0.0` |

Rebuild with `.\build.ps1 -Clean` (onefile) or `.\build.ps1 -Onedir` (folder).

## Automated gates

| Gate | Result |
|---|---|
| `pytest -q` | 295 passed |
| `mypy src` (strict) | no issues in 20 source files |
| `ruff check .` | clean |
| Packaged `--version` | exit code 0, no console flash |
| Packaged launch (`--headless`) | tray icon created, clean log, process stays alive |
| Packaged second launch | exits 0 immediately, first instance stays alive and logs the hand-off |
| ICO | loads at 16/24/32/48/64/128/256 px |
| Engine coverage | > 90 % (phase gate) |

## Acceptance criteria (§15)

| # | Criterion | Status |
|---|---|---|
| 1 | Tray icon < 1 s, no taskbar entry, no console | Verified via log timing and `console=False`; visual check pending |
| 2 | 8 h soak, idle CPU < 0.2 % | Not run (needs a long-running session) |
| 3 | Exactly one notification + chime per transition | Covered by unit tests; audio playback is manual |
| 4 | Pause/resume drift <= 1 s over 20 cycles | Covered by fake-clock drift tests |
| 5 | Sleep/wake settles with one notification | `recheck()` covered by tests; real sleep is manual |
| 6 | Settings, stats, window position survive reboot | Covered by persistence tests; reboot is manual |
| 7 | Corrupt `settings.json` -> defaults + `.bak` | Covered by `test_storage.py` |
| 8 | Second instance exits within 1 s and surfaces the first | Verified against the packaged exe |
| 9 | `pytest`, `mypy --strict`, `ruff check` clean | Verified |
| 10 | 12-step manual script on a clean VM | **Pending** - requires a Windows 11 VM with no Python |

## Still to do before publishing the release

1. Run section 12.3 of the specification against `dist\PomodoroTimer.exe` on a
   clean Windows 11 VM (steps 1-12, covering notifications, sleep, Explorer
   restart, autostart, and the timer window).
2. Run the 8-hour soak and record idle CPU / RSS from Task Manager (criteria 2).
3. Sign off criteria 1, 5, 6, and 10 in this file.
4. Create the `v1.0.0` tag and attach the exe plus the SHA-256 above.

Phase tags (`phase/0-done` .. `phase/8-done`) are present so regressions can be
bisected per phase.
