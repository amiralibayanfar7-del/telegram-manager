"""Generate fallback PNG/ICO app icons if binary assets are missing (e.g. in CI)."""

import os
from PIL import Image, ImageDraw


def _ensure_icons() -> None:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets_dir = os.path.join(root, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    png_path = os.path.join(assets_dir, "icon.png")
    ico_path = os.path.join(assets_dir, "icon.ico")

    if os.path.exists(png_path) and os.path.exists(ico_path):
        return

    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Velvet indigo-violet rounded square background
    for y in range(size):
        ratio = y / (size - 1)
        r = int(76 + (124 - 76) * ratio)
        g = int(29 + (58 - 29) * ratio)
        b = int(149 + (237 - 149) * ratio)
        draw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle([16, 16, size - 16, size - 16], radius=112, fill=255)
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg.paste(img, (0, 0), mask)

    d = ImageDraw.Draw(bg)
    # Soft inner glow circle
    d.ellipse([96, 96, size - 96, size - 96], fill=(56, 189, 248, 45))
    # Cute paper-plane polygon
    d.polygon([(128, 260), (384, 152), (324, 368), (242, 304)], fill=(255, 255, 255, 245))
    d.polygon([(242, 304), (384, 152), (218, 286)], fill=(186, 230, 253, 255))
    d.polygon([(242, 304), (274, 356), (294, 326)], fill=(125, 211, 252, 255))

    if not os.path.exists(png_path):
        bg.save(png_path, format="PNG")
    if not os.path.exists(ico_path):
        bg.save(
            ico_path,
            format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
        )


if __name__ == "__main__":
    _ensure_icons()
