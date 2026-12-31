"""Instagram/Facebook carousel builder.

Each card is the same 1080x1350 editorial template the daily post uses, so the
carousel keeps the brand look. Cards are rendered in order: hook, beats, question.

A card can have its own photo (``photos``), which is how product carousels show
several real colour photos of the same item. With ``photo_fit="contain"`` the
whole product stays visible on a soft mat instead of being cropped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from . import graphics
from .config import Brand


def build_carousel(
    out_dir: Path,
    *,
    brand: Brand,
    cards: Sequence[tuple[str, str]],
    kicker: str = "",
    label: str = "",
    cta: str = "",
    follow: str = "",
    photo: Path | None = None,
    photos: Sequence[Path | None] | None = None,
    photo_fit: str = "cover",
) -> list[Path]:
    """Render ``cards`` as (headline, subline) pairs and return their paths.

    ``photo`` is used on the first card only (the classic editorial look).
    Pass ``photos`` to give every card its own image; ``None`` in that list
    means "this card has no photo".
    """
    cards = [(str(h).strip(), str(s).strip()) for h, s in cards if str(h).strip()]
    if not cards:
        raise ValueError("a carousel needs at least one card")
    if photos is not None and len(photos) != len(cards):
        raise ValueError("photos must have one entry per card")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    place = brand.location_bn or brand.location.split(",")[0].strip()
    for index, (headline, subline) in enumerate(cards):
        card_photo = (
            photos[index]
            if photos is not None
            else (photo if index == 0 else None)
        )
        path = out_dir / f"card-{index + 1:02d}.png"
        graphics.render(
            path,
            brand=brand,
            headline=headline,
            subline=subline,
            kicker=kicker,
            label=label if index == 0 else "",
            follow=follow,
            photo=card_photo,
            cta=cta,
            place=place,
            photo_fit=photo_fit,
        )
        paths.append(path)
    return paths
