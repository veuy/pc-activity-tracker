# PC Activity Tracker

A lightweight Windows app that tracks which apps you use and for how long, while ignoring time you're away from the PC.

## Features

- Tracks the foreground app and how long you use it
- Idle detection (default 5 min) — pauses when you step away
- Everything stored locally — no cloud, no account
- Clean dark/maroon dashboard in its own window (no browser)
- Lives in the system tray — closing the window keeps it running
- Optional "Start with Windows" — toggle in the dashboard or tray menu

## How to use it

1. Double-click `dist\PC-Activity-Tracker.exe`.
2. The dashboard opens in its own window.
3. Click **X** to hide it to the tray — it keeps tracking.
4. Right-click the tray icon to **Open Dashboard**, **Pause / Resume**, or **Exit**.

> First run may show a Windows "SmartScreen" warning — click **More info → Run anyway**.

Your data is stored in `%APPDATA%\PC Activity Tracker\` as a SQLite database plus a `settings.json`.

### Settings (`settings.json`)

| Setting | Default | What it does |
| --- | --- | --- |
| `idle_threshold_seconds` | `300` | Idle time before tracking pauses |
| `min_session_seconds` | `5` | Ignore sessions shorter than this |
| `port` | `8765` | Dashboard port |
| `ignore_apps` | `[]` | Apps to never count, e.g. `["Code.exe"]` |
| `launch_dashboard_on_start` | `true` | Open the dashboard on launch |

## Run from source

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m tracker.main
```

Other commands:

```powershell
.venv\Scripts\python.exe -m tracker.main --no-tray        # window only (no tray icon)
.venv\Scripts\python.exe -m tracker.main --report today   # today's summary
.venv\Scripts\python.exe -m tracker.main --export csv > activity.csv
.venv\Scripts\python.exe -m pytest                        # run the tests
```

## Build the .exe

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m PyInstaller packaging\tracker.spec
```

This creates `dist\PC-Activity-Tracker.exe` (~21 MB, no Python needed).

For a real installer with a Start Menu shortcut and auto-start, use `packaging\installer.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php).

## Development

Install the dev tools (tests, lint, type check, dependency audit):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the checks:

```powershell
.venv\Scripts\python.exe -m ruff check .    # lint
.venv\Scripts\python.exe -m mypy tracker    # type check
.venv\Scripts\python.exe -m pytest          # tests
.venv\Scripts\python.exe -m pip_audit       # dependency vulnerability scan
```

These run automatically on every push and pull request via GitHub Actions (`.github/workflows/ci.yml`). Pushing a `v*` tag builds the exe and attaches it to a GitHub Release (`.github/workflows/release.yml`).

## Tech stack

Python 3, `pywin32`, `psutil`, `pystray`, `pywebview`, SQLite — no heavy frameworks.


