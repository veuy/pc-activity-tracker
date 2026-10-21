"""Generate packaging/icon.ico from the app icon design."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker.icon import make_icon_image  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]
out = Path(__file__).resolve().parent.parent / "packaging" / "icon.ico"
make_icon_image(256).save(out, format="ICO", sizes=[(s, s) for s in SIZES])
print("wrote", out)
