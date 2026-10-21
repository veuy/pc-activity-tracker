"""Win32 helpers for foreground-window info and idle detection."""
from __future__ import annotations

from typing import Optional, Tuple

import psutil

try:
    import win32api
    import win32gui
    import win32process
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "pywin32 is required for Windows tracking. Install it with: pip install pywin32"
    ) from exc


def get_idle_seconds() -> float:
    """Seconds since the last keyboard/mouse input, system-wide."""
    last = win32api.GetLastInputInfo()
    if isinstance(last, (tuple, list)):
        last = last[0]
    now = win32api.GetTickCount()
    return max(0.0, (now - int(last)) / 1000.0)


def get_foreground_window_info() -> Optional[Tuple[str, str]]:
    """Return ``(app_name, window_title)`` for the foreground window, or None."""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None
    try:
        title = win32gui.GetWindowText(hwnd)
    except Exception:
        title = ""
    return _process_name_for_window(hwnd), title


def _process_name_for_window(hwnd: int) -> str:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
    except Exception:
        return "Unknown"
    if not pid:
        return "Unknown"
    try:
        return psutil.Process(pid).name() or "Unknown"
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return "Unknown"
