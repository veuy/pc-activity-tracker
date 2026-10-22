"""Single-instance guard using a named Windows mutex."""
from __future__ import annotations

import ctypes
import logging

log = logging.getLogger(__name__)

_MUTEX_NAME = "PC-Activity-Tracker-Single-Instance"
_ERROR_ALREADY_EXISTS = 183

# Keep the mutex handle alive for the lifetime of the process.
_handle = None

try:
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _CreateMutexW = _kernel32.CreateMutexW
    _CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _CreateMutexW.restype = wintypes.HANDLE
    _AVAILABLE = True
except (AttributeError, OSError):  # non-Windows platform
    _AVAILABLE = False


def acquire() -> bool:
    """Return True if this process is the only instance, else False."""
    global _handle
    if not _AVAILABLE:
        return True
    _handle = _CreateMutexW(None, False, _MUTEX_NAME)
    if not _handle:
        return True  # couldn't create the mutex; don't block startup
    return ctypes.get_last_error() != _ERROR_ALREADY_EXISTS
