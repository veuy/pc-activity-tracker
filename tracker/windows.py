"""Win32 helpers for foreground-window info, idle detection, and audio activity."""
from __future__ import annotations

import logging
from typing import Optional, Tuple

import psutil

log = logging.getLogger(__name__)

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


_audio_com_initialized = False
_audio_import_warned = False


def get_active_audio_apps() -> set:
    """Return the lowercased process names currently producing audio."""
    global _audio_com_initialized, _audio_import_warned
    apps: set = set()
    try:
        import comtypes
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
    except ImportError:
        if not _audio_import_warned:
            _audio_import_warned = True
            log.warning("audio tracking unavailable: pycaw/comtypes not installed")
        return apps

    if not _audio_com_initialized:
        try:
            comtypes.CoInitialize()
            _audio_com_initialized = True
        except Exception:
            pass

    try:
        sessions = AudioUtilities.GetAllSessions()
    except Exception:
        log.exception("failed to enumerate audio sessions")
        return apps

    for session in sessions:
        try:
            proc = session.Process
            if proc is None:
                continue
            meter = session._ctl.QueryInterface(IAudioMeterInformation)
            if meter.GetPeakValue() > 0.001:
                name = proc.name()
                if name:
                    apps.add(name.lower())
        except Exception:
            continue
    return apps


class WindowsPlatform:
    """Thin interface over the Win32 probes, injectable for unit tests."""

    def get_idle_seconds(self) -> float:
        return get_idle_seconds()

    def get_foreground_window_info(self):
        return get_foreground_window_info()

    def get_active_audio_apps(self) -> set:
        return get_active_audio_apps()
