"""Configuration, defaults, and filesystem path resolution."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "PC Activity Tracker"

DEFAULTS = {
    "poll_interval_seconds": 1.0,
    "idle_threshold_seconds": 300,
    "min_session_seconds": 5,
    "heartbeat_interval_seconds": 30,
    "count_audio_as_active": True,
    "host": "127.0.0.1",
    "port": 8765,
    "accent_color": "#a4133c",
    "theme": "dark",
    "launch_dashboard_on_start": True,
    "ignore_apps": [],
}

# System processes that are never counted as real activity.
SYSTEM_APPS = {
    "lockapp.exe",
    "logonui.exe",
    "screensaver.scr",
}


def data_dir() -> Path:
    """Per-user data directory (%APPDATA%\\PC Activity Tracker)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "activity.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def load_settings() -> dict:
    settings = dict(DEFAULTS)
    path = settings_path()
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(user, dict):
                settings.update(user)
        except (OSError, json.JSONDecodeError):
            pass
    return settings


def save_settings(settings: dict) -> None:
    settings_path().write_text(
        json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def dashboard_dir() -> Path:
    """Directory containing the dashboard assets (works when frozen too)."""
    if hasattr(sys, "_MEIPASS"):  # PyInstaller one-file bundle
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "dashboard"
