"""Quick smoke test: open a real pywebview window, then auto-close it."""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import webview

window = webview.create_window(
    "PC Activity Tracker", html="<h1>Native window works</h1>", width=640, height=400
)
print("window created:", window is not None)


def auto_close():
    time.sleep(3)
    print("destroying window...")
    window.destroy()


threading.Thread(target=auto_close, daemon=True).start()
webview.start()
print("webview.start() returned cleanly")
