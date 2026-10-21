"""Native desktop window (pywebview) for the dashboard."""
from __future__ import annotations

from typing import Optional


class DashboardWindow:
    """Wraps a pywebview window with close-to-tray behaviour.

    Clicking X hides the window (the app keeps running in the tray); choosing
    ``Exit`` from the tray calls :meth:`quit`, which destroys the window and
    lets ``webview.start()`` return so the app can shut down cleanly.
    """

    def __init__(self, url: str, title: str = "PC Activity Tracker", close_to_tray: bool = True):
        self.url = url
        self.title = title
        self.close_to_tray = close_to_tray
        self._window = None
        self._quitting = False

    def create(self, hidden: bool = False) -> None:
        import webview

        self._window = webview.create_window(
            self.title,
            self.url,
            width=1100,
            height=720,
            min_size=(720, 480),
            hidden=hidden,
            background_color="#120a0d",
        )
        self._window.events.closing += self._on_closing

    def start(self) -> None:
        import webview

        # Blocks the calling thread until the window is destroyed.
        webview.start()

    def show(self) -> None:
        if self._window is None:
            return
        try:
            self._window.restore()
        except Exception:
            pass
        self._window.show()

    def quit(self) -> None:
        self._quitting = True
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    def _on_closing(self):
        if self._quitting or not self.close_to_tray:
            return True
        try:
            self._window.hide()
        except Exception:
            pass
        return False
