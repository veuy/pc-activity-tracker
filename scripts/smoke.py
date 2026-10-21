"""Quick live smoke test: print foreground app + idle state a few times."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import storage, windows

print("idle_seconds:", round(windows.get_idle_seconds(), 2))
print("initializing db...")
storage.init_db()

for i in range(6):
    info = windows.get_foreground_window_info()
    print(f"[{i}] idle={windows.get_idle_seconds():.1f}s  foreground={info}")
    time.sleep(1)
