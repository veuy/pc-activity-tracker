"""Foreground-application watcher with idle detection."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

from . import config, state, storage, windows

log = logging.getLogger(__name__)


class Watcher(threading.Thread):
    def __init__(
        self,
        settings: dict,
        app_state: state.AppState,
        platform=None,
        clock=None,
    ):
        super().__init__(daemon=True)
        self.settings = settings
        self.state = app_state
        self._platform = platform if platform is not None else windows.WindowsPlatform()
        self._clock = clock if clock is not None else time.time
        self._stop_event = threading.Event()
        self._pause = threading.Event()
        self._sessions: dict[str, dict[str, Any]] = {}  # key -> {"id": int, "app": str}
        self._foreground_app = None
        self._heartbeat_interval = settings.get("heartbeat_interval_seconds", 30)
        self._last_heartbeat = 0.0
        ignore = {a.strip().lower() for a in (settings.get("ignore_apps") or []) if a.strip()}
        ignore |= {a.lower() for a in config.SYSTEM_APPS}
        self._ignore = ignore

    def pause(self) -> None:
        self._pause.set()
        log.info("tracking paused (manual)")

    def resume(self) -> None:
        self._pause.clear()
        log.info("tracking resumed (manual)")

    def toggle_pause(self) -> bool:
        """Toggle manual pause; returns True if now paused."""
        if self._pause.is_set():
            self.resume()
            return False
        self.pause()
        return True

    @property
    def is_paused(self) -> bool:
        return self._pause.is_set()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        self.state.tracking = True
        self.state.started_at = self._clock()
        interval = self.settings.get("poll_interval_seconds", 1.0)
        log.info("watcher started (interval=%.1fs)", interval)
        while not self._stop_event.is_set():
            try:
                self._tick()
                self._maybe_heartbeat(self._clock())
            except Exception:
                # Never let a transient Win32/DB error kill the loop.
                log.exception("watcher tick failed")
            self._stop_event.wait(interval)
        self._close_all(self._clock())
        self.state.tracking = False
        self.state.paused = False
        log.info("watcher stopped")

    def _tick(self) -> None:
        if self._pause.is_set():
            self.state.paused = True
            self._close_all(self._clock())
            return
        self.state.paused = False

        now = self._clock()
        idle = self._platform.get_idle_seconds()
        info = self._platform.get_foreground_window_info()

        audio_apps: set = set()
        if self.settings.get("count_audio_as_active", True):
            audio_apps = {a.lower() for a in self._platform.get_active_audio_apps()}

        foreground_app = info[0] if info is not None else None
        foreground_title = info[1] if info is not None else ""

        idle_threshold = self.settings.get("idle_threshold_seconds", 300)

        if foreground_app is None or self._is_ignored(foreground_app):
            self._close_foreground(now)
        elif idle >= idle_threshold and foreground_app.lower() not in audio_apps:
            # Away with no self-audio: end at the last input time and do not
            # reopen until input resumes.
            self._close_foreground(now - idle)
        elif foreground_app != self._foreground_app:
            self._close_foreground(now)
            self._start_session("fg", foreground_app, foreground_title, now)
            self._foreground_app = foreground_app

        self._sync_audio(audio_apps, now)

    def _is_ignored(self, app: str) -> bool:
        return (app or "").strip().lower() in self._ignore

    def _sync_audio(self, audio_apps: set, now: float) -> None:
        foreground = (self._foreground_app or "").lower()
        # Close audio sessions whose app stopped playing or became foreground.
        for key in list(self._sessions):
            if key.startswith("audio:"):
                app = key[len("audio:"):]
                if app not in audio_apps or app == foreground:
                    self._close_session(key, now)
        # Open a session for each background app that is playing audio.
        for app in audio_apps:
            if self._is_ignored(app) or app == foreground:
                continue
            key = f"audio:{app}"
            if key not in self._sessions:
                self._start_session(key, app, "", now)

    def _start_session(self, key: str, app: str, title: str, started_at: float) -> None:
        kind = "audio" if key.startswith("audio:") else "foreground"
        sid = storage.start_session(app, title, started_at=started_at, kind=kind)
        self._sessions[key] = {"id": sid, "app": app}
        log.info("session started: %s", app)

    def _close_session(self, key: str, ended_at: float) -> None:
        entry = self._sessions.pop(key, None)
        if entry is None:
            return
        result = storage.end_session(entry["id"], ended_at=ended_at)
        min_secs = self.settings.get("min_session_seconds", 5)
        if result and result["duration_seconds"] < min_secs:
            storage.delete_session(entry["id"])
            log.debug(
                "session %s dropped (too short: %.1fs)",
                entry["id"],
                result["duration_seconds"],
            )
        elif result:
            log.info("session %s ended (%.1fs)", entry["id"], result["duration_seconds"])

    def _close_foreground(self, ended_at: float) -> None:
        self._close_session("fg", ended_at)
        self._foreground_app = None

    def _close_all(self, ended_at: float) -> None:
        for key in list(self._sessions):
            self._close_session(key, ended_at)
        self._foreground_app = None

    def _maybe_heartbeat(self, now: float) -> None:
        if not self._sessions:
            return
        if now - self._last_heartbeat >= self._heartbeat_interval:
            for entry in self._sessions.values():
                storage.heartbeat(entry["id"], now)
            self._last_heartbeat = now
