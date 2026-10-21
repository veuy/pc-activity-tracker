"""Shared runtime state used by the watcher, tray icon, and dashboard server."""


class AppState:
    def __init__(self):
        self.tracking = False
        self.paused = False
        self.started_at = None


state = AppState()
