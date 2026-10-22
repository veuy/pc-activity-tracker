"""Foreground-application watcher with idle detection."""
from __future__ import annotations

import logging
import threading
import time

from . import config, state, storage, windows

log = logging.getLogger(__name__)


class Watcher(threading.Thread):
    def __init__(self, settings: dict, app_state: state.AppState):
        super().__init__(daemon=True)
        self.settings = settings
        self.state = app_state
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._current_session_id = None
        self._current_app = None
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
        self._stop.set()

    def run(self) -> None:
        self.state.tracking = True
        self.state.started_at = time.time()
        interval = self.settings.get("poll_interval_seconds", 1.0)
        log.info("watcher started (interval=%.1fs)", interval)
        while not self._stop.is_set():
            try:
                self._tick()
                self._maybe_heartbeat(time.time())
            except Exception:
                # Never let a transient Win32/DB error kill the loop.
                log.exception("watcher tick failed")
            self._stop.wait(interval)
        self._close_session(time.time())
        self.state.tracking = False
        self.state.paused = False
        log.info("watcher stopped")

    def _tick(self) -> None:
        if self._pause.is_set():
            self.state.paused = True
            self._close_session(time.time())
            return
        self.state.paused = False

        idle = windows.get_idle_seconds()
        info = windows.get_foreground_window_info()
        now = time.time()

        if idle >= self.settings.get("idle_threshold_seconds", 300):
            # The user went idle `idle` seconds ago; end the session then.
            self._close_session(now - idle)
            return

        if info is None:
            self._close_session(now)
            return

        app, title = info
        if self._is_ignored(app):
            self._close_session(now)
            return

        if app != self._current_app:
            self._close_session(now)
            self._current_session_id = storage.start_session(app, title, started_at=now)
            self._current_app = app
            self._last_heartbeat = now
            log.info("session started: %s", app)

    def _is_ignored(self, app: str) -> bool:
        return (app or "").strip().lower() in self._ignore

    def _close_session(self, ended_at: float) -> None:
        if self._current_session_id is None:
            return
        result = storage.end_session(self._current_session_id, ended_at=ended_at)
        min_secs = self.settings.get("min_session_seconds", 5)
        if result and result["duration_seconds"] < min_secs:
            storage.delete_session(self._current_session_id)
            log.debug(
                "session %s dropped (too short: %.1fs)",
                self._current_session_id,
                result["duration_seconds"],
            )
        elif result:
            log.info("session %s ended (%.1fs)", self._current_session_id, result["duration_seconds"])
        self._current_session_id = None
        self._current_app = None

    def _maybe_heartbeat(self, now: float) -> None:
        if self._current_session_id is None:
            return
        if now - self._last_heartbeat >= self._heartbeat_interval:
            storage.heartbeat(self._current_session_id, now)
            self._last_heartbeat = now
