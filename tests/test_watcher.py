"""Unit tests for the foreground/audio tracking state machine."""
from tracker import config, state, storage, watcher


class FakePlatform:
    def __init__(self):
        self.idle = 0.0
        self.fg = None
        self.audio = set()

    def get_idle_seconds(self):
        return self.idle

    def get_foreground_window_info(self):
        return self.fg

    def get_active_audio_apps(self):
        return self.audio


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def advance(self, secs):
        self.t += secs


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
    platform = FakePlatform()
    clock = Clock()
    w = watcher.Watcher(settings, state.AppState(), platform=platform, clock=clock)
    return w, platform, clock


def test_tracks_foreground_and_audio_separately(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch)

    # Game in front + Spotify in the background -> two concurrent sessions.
    p.fg = ("game.exe", "Game")
    p.audio = {"spotify.exe"}
    w._tick()
    assert sorted(w._sessions) == ["audio:spotify.exe", "fg"]

    # Both stop (audio gone + idle) -> sessions close.
    p.audio = set()
    p.idle = 400.0
    w._tick()
    assert w._sessions == {}

    # A foreground app playing its own audio survives idle and isn't double-counted.
    p.fg = ("chrome.exe", "YouTube")
    p.audio = {"chrome.exe"}
    w._tick()
    w._tick()
    assert "fg" in w._sessions
    assert "audio:chrome.exe" not in w._sessions


def test_idle_closes_foreground_retroactively(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch)

    p.fg = ("code.exe", "editor")
    clock.t = 100.0
    w._tick()
    assert "fg" in w._sessions

    # Under the idle threshold the session stays open.
    p.idle = 100.0
    clock.t = 150.0
    w._tick()
    assert "fg" in w._sessions

    # At/over the threshold with no self-audio it closes at the last input time.
    p.idle = 300.0
    clock.t = 500.0
    w._tick()
    assert w._sessions == {}

    rows = storage.get_sessions()
    assert len(rows) == 1
    assert rows[0]["ended_at"] == 200.0  # 500 - 300


def test_pause_closes_all_and_resume(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch)

    p.fg = ("code.exe", "editor")
    p.audio = {"spotify.exe"}
    w._tick()
    assert len(w._sessions) == 2

    w.pause()
    w._tick()
    assert w._sessions == {}
    assert w.state.paused is True

    w.resume()
    w._tick()
    assert w.state.paused is False
    assert len(w._sessions) == 2


def test_ignored_app_skipped(tmp_path, monkeypatch):
    # System apps (lockapp.exe) are never tracked.
    w, p, clock = _make_watcher(tmp_path, monkeypatch)
    p.fg = ("lockapp.exe", "Lock screen")
    w._tick()
    assert w._sessions == {}

    # User-ignored apps are skipped too.
    w2, p2, _ = _make_watcher(tmp_path, monkeypatch, ignore_apps=["games.exe"])
    p2.fg = ("games.exe", "Game")
    w2._tick()
    assert w2._sessions == {}


def test_min_session_dropped(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch, min_session_seconds=5)

    p.fg = ("code.exe", "editor")
    w._tick()
    clock.advance(2.0)  # only 2s, below the 5s minimum

    p.fg = ("other.exe", "other")
    w._tick()

    apps = {r["app_name"] for r in storage.get_sessions()}
    assert "code.exe" not in apps


def test_idle_does_not_reopen_sessions(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch)

    p.fg = ("code.exe", "editor")
    w._tick()
    assert "fg" in w._sessions

    # Once idle, the session closes and must not reopen on later idle ticks.
    p.idle = 400.0
    clock.t = 500.0
    w._tick()
    assert w._sessions == {}

    for _ in range(5):
        clock.advance(1.0)
        w._tick()

    assert w._sessions == {}
    assert len(storage.get_sessions()) == 1


def test_mixed_case_foreground_with_audio_single_session(tmp_path, monkeypatch):
    w, p, clock = _make_watcher(tmp_path, monkeypatch)

    # psutil returns on-disk case; pycaw lowercases. They must be treated equal.
    p.fg = ("Spotify.exe", "Spotify")
    p.audio = {"spotify.exe"}
    p.idle = 400.0  # away, but the app is playing its own audio

    w._tick()
    w._tick()

    assert "fg" in w._sessions
    assert "audio:spotify.exe" not in w._sessions