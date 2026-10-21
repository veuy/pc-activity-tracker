import winreg

from tracker import autostart

TEST_KEY = r"Software\PC Activity Tracker Test"
FAKE_EXE = r"C:\fake\PC-Activity-Tracker.exe"


def _cleanup():
    autostart.disable()
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_KEY)
    except OSError:
        pass


def test_autostart_roundtrip(monkeypatch):
    monkeypatch.setattr(autostart, "_RUN_KEY", TEST_KEY)
    monkeypatch.setattr(autostart, "_exe_path", lambda: FAKE_EXE)
    _cleanup()
    try:
        assert autostart.is_enabled() is False
        assert autostart.enable() is True
        assert autostart.is_enabled() is True
        autostart.disable()
        assert autostart.is_enabled() is False
    finally:
        _cleanup()


def test_not_frozen_has_no_autostart(monkeypatch):
    monkeypatch.setattr(autostart, "_exe_path", lambda: None)
    assert autostart.enable() is False
    assert autostart.is_enabled() is False
