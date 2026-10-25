"""Unit tests for the foreground/audio tracking state machine."""
from tracker import config, state, storage, watcher, windows


def _make_watcher(tmp_path, monkeypatch, **overrides):
    monkeypatch.setattr(config, "db_path", lambda: tmp_path / "t.db")
    storage.init_db()
    settings = {
        "poll_interval_seconds": 1.0,
        "idle_threshold_seconds": 300,
        "min_session_seconds": 5,
        "heartbeat_interval_seconds": 30,
        "count_audio_as_active": True,
    }
    settings.update(overrides)
    return watcher.Watcher(settings, state.AppState())


def test_tracks_foreground_and_audio_separately(tmp_path, monkeypatch):
    w = _make_watcher(tmp_path, monkeypatch)

    env = {"idle": 0.0, "fg": ("game.exe", "Game"), "audio": set()}
    monkeypatch.setattr(windows, "get_idle_seconds", lambda: env["idle"])
    monkeypatch.setattr(windows, "get_foreground_window_info", lambda: env["fg"])
    monkeypatch.setattr(windows, "get_active_audio_apps", lambda: env["audio"])

    # Game in front + Spotify in the background -> two concurrent sessions.
    env["fg"] = ("game.exe", "Game")
    env["audio"] = {"spotify.exe"}
    w._tick()
    assert sorted(w._sessions) == ["audio:spotify.exe", "fg"]

    # Both stop (audio gone + idle) -> sessions close.
    env["audio"] = set()
    env["idle"] = 400.0
    w._tick()
    assert w._sessions == {}

    # A foreground app playing its own audio survives idle and isn't double-counted.
    env["fg"] = ("chrome.exe", "YouTube")
    env["audio"] = {"chrome.exe"}
    w._tick()
    w._tick()
    assert "fg" in w._sessions
    assert "audio:chrome.exe" not in w._sessions