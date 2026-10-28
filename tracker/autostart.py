"""Register/unregister the app to start automatically at Windows login.

Uses the per-user registry Run key (no admin rights required). The registry
is the single source of truth for the "Start with Windows" toggle.
"""
from __future__ import annotations

import logging
import sys
from typing import Optional

log = logging.getLogger(__name__)

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "PC Activity Tracker"


def is_frozen() -> bool:
    """True when running as a packaged .exe (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def _exe_path() -> Optional[str]:
    """Return the running executable path, or None when running from source."""
    if is_frozen():
        return sys.executable
    return None


def _quoted(value: str) -> str:
    return f'"{value}"'


def is_enabled() -> bool:
    """True if the Run key exists and points at the current executable."""
    import winreg

    path = _exe_path()
    if path is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, _VALUE_NAME)
        return value == _quoted(path)
    except OSError:
        return False


def enable() -> bool:
    """Register the current executable to start at login. Returns success."""
    import winreg

    path = _exe_path()
    if path is None:
        log.warning("autostart.enable() ignored: not running as a packaged exe")
        return False
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY)
    try:
        winreg.SetValueEx(key, _VALUE_NAME, 0, winreg.REG_SZ, _quoted(path))
    finally:
        winreg.CloseKey(key)
    log.info("autostart enabled at %s", path)
    return True


def disable() -> None:
    """Remove the auto-start registration, if any."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, _VALUE_NAME)
                log.info("autostart disabled")
            except OSError:
                pass
    except OSError:
        pass


def repair() -> None:
    """Update a stale auto-start entry (e.g. exe was moved) to the current path."""
    import winreg

    path = _exe_path()
    if path is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, _VALUE_NAME)
    except OSError:
        return  # no existing entry; nothing to repair
    enable()
    log.info("autostart entry repaired to %s", path)
