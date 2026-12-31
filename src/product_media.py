"""Compose 1080x1920 reel canvases from real product photos.

Product photos are usually square and shot on their own background, so they do
not fill a vertical reel. This module places them, whole and sharp, on a dark
brand-toned canvas with a soft shadow and rounded corners. The reel template
then draws the Bangla beats in the lower half.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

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


def _cover(image: Image.Image, width: int, height: int) -> Image.Image:
    image = image.convert("RGB")
    scale = max(width / image.width, height / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    resized = image.resize(size, Image.LANCZOS)
    left = (resized.width - width) // 2
    top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def compose_product_scene(
    out_path: Path,
    image: Path,
    *,
    brand: Brand,
    box: tuple[int, int] = (960, 1040),
    top: int = 160,
) -> Path:
    """Build a full-screen 1080x1920 product reel scene.

    The square store photo fills the frame as a blurred, darkened backdrop while
    the sharp garment sits whole and large in the middle. That keeps the product
    un-cropped and gives the vertical reel real depth, the way a standard product
    reel looks, instead of a small photo floating on a flat gradient.
    """
    with Image.open(Path(image)) as opened:
        source = opened.convert("RGB")

    width, height = CANVAS
    backdrop = _cover(source, width, height).filter(ImageFilter.GaussianBlur(42))
    backdrop = ImageEnhance.Brightness(backdrop).enhance(0.42)
    backdrop = ImageEnhance.Color(backdrop).enhance(0.85)
    canvas = backdrop.convert("RGBA")

    # Soft dark floor so the lower-third caption stays readable on any photo.
    shade = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    shade_draw = ImageDraw.Draw(shade)
    for y in range(980, height):
        t = (y - 980) / max(height - 980 - 1, 1)
        alpha = int(210 * (t**1.25))
        shade_draw.line([(0, y), (width, y)], fill=(16, 10, 4, alpha))
    canvas = Image.alpha_composite(canvas, shade)

    box_w, box_h = box
    scale = min(box_w / source.width, box_h / source.height)
    size = (max(1, round(source.width * scale)), max(1, round(source.height * scale)))
    fitted = source.resize(size, Image.LANCZOS)
    rounded = _rounded(fitted, 40)
    px = (width - rounded.width) // 2
    py = top + (box_h - rounded.height) // 2

    shadow_mask = Image.new("L", CANVAS, 0)
    shadow_mask.paste(rounded.split()[3], (px, py + 22))
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(28))
    shadow = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    shadow.putalpha(shadow_mask.point(lambda value: int(value * 0.6)))
    canvas = Image.alpha_composite(canvas, shadow)

    border = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    border_draw = ImageDraw.Draw(border)
    border_draw.rounded_rectangle(
        (px - 3, py - 3, px + rounded.width + 3, py + rounded.height + 3),
        radius=42,
        outline=(255, 248, 236, 80),
        width=3,
    )
    canvas.alpha_composite(rounded, (px, py))
    canvas = Image.alpha_composite(canvas, border)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="JPEG", quality=92, optimize=True)
    return out_path
