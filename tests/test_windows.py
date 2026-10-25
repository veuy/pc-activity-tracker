import pytest

try:
    from tracker import windows

    HAS_PYWIN32 = True
except ImportError:
    HAS_PYWIN32 = False


@pytest.mark.skipif(not HAS_PYWIN32, reason="pywin32 not available")
def test_idle_seconds():
    assert windows.get_idle_seconds() >= 0.0


@pytest.mark.skipif(not HAS_PYWIN32, reason="pywin32 not available")
def test_foreground_info():
    info = windows.get_foreground_window_info()
    if info is not None:
        app, title = info
        assert isinstance(app, str)
        assert isinstance(title, str)


@pytest.mark.skipif(not HAS_PYWIN32, reason="pywin32 not available")
def test_active_audio_apps():
    assert isinstance(windows.get_active_audio_apps(), set)
