"""Compose 1080x1920 reel canvases from real product photos.

Product photos are usually square and shot on their own background, so they do
not fill a vertical reel. This module places them, whole and sharp, on a dark
brand-toned canvas with a soft shadow and rounded corners. The reel template
then draws the Bangla beats in the lower half.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFilter

from . import graphics
from .config import Brand

CANVAS = (1080, 1920)


class ProductMediaError(RuntimeError):
    pass


def _rounded(image: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, image.width - 1, image.height - 1), radius=radius, fill=255
    )
    out = image.convert("RGBA")
    out.putalpha(mask)
    return out


def _fit(image: Image.Image, box: int) -> Image.Image:
    image = image.convert("RGB")
    scale = min(box / image.width, box / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.LANCZOS)


def _layout(count: int) -> list[tuple[int, int, int]]:
    """Return (box, x, y) for 1, 2 or 3 photos in the top part of the reel."""
    if count <= 1:
        box = 840
        return [(box, (CANVAS[0] - box) // 2, 122)]
    if count == 2:
        box = 480
        gap = 32
        start = (CANVAS[0] - (box * 2 + gap)) // 2
        return [(box, start, 226), (box, start + box + gap, 226)]
    box = 300
    gap = 24
    start = (CANVAS[0] - (box * 3 + gap * 2)) // 2
    return [(box, start + i * (box + gap), 316) for i in range(3)]


def compose_product_canvas(
    out_path: Path,
    images: Sequence[Path],
    *,
    brand: Brand,
) -> Path:
    """Place 1-3 product photos on a dark vertical canvas and save a JPEG."""
    photos = [Path(item) for item in images if Path(item).exists()][:3]
    if not photos:
        raise ProductMediaError("compose_product_canvas needs at least one existing image")

    width, height = CANVAS
    ink = graphics._rgb(brand.color("ink", "#594E38"))
    top = tuple(max(0, round(channel * 0.58)) for channel in ink)
    bottom = tuple(max(0, round(channel * 0.20)) for channel in ink)
    canvas = Image.new("RGB", CANVAS, bottom)
    draw = ImageDraw.Draw(canvas)
    for y in range(height):
        t = y / (height - 1)
        colour = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=colour)

    canvas = canvas.convert("RGBA")
    for photo, (box, x, y) in zip(photos, _layout(len(photos))):
        with Image.open(photo) as opened:
            fitted = _fit(opened, box)
        rounded = _rounded(fitted, 34)
        px = x + (box - rounded.width) // 2
        py = y + (box - rounded.height) // 2

        shadow_mask = Image.new("L", CANVAS, 0)
        shadow_mask.paste(rounded.split()[3], (px, py + 16))
        shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(20))
        shadow = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
        shadow.putalpha(shadow_mask.point(lambda value: int(value * 0.55)))
        canvas = Image.alpha_composite(canvas, shadow)
        canvas.alpha_composite(rounded, (px, py))

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="JPEG", quality=92, optimize=True)
    return out_path
