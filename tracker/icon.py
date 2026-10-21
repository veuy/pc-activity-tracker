"""App icon rendering (shared by the tray icon and the packaged .ico)."""
from __future__ import annotations

from PIL import Image, ImageDraw


def make_icon_image(size: int = 64):
    """Return a square RGBA image of the app icon (rounded square + 3 bars)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(1, size // 10)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=max(1, size // 4),
        fill=(164, 19, 60, 255),
    )

    def bar(x1f, x2f, y1f, y2f):
        draw.rounded_rectangle(
            [int(size * x1f), int(size * y1f), int(size * x2f), int(size * y2f)],
            radius=max(1, size // 20),
            fill=(255, 255, 255, 255),
        )

    bar(0.25, 0.375, 0.53125, 0.75)   # left bar
    bar(0.4375, 0.5625, 0.375, 0.75)  # middle bar
    bar(0.625, 0.75, 0.21875, 0.75)   # right bar
    return img
