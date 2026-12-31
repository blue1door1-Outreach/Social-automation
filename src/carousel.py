"""Instagram/Facebook carousel builder.

Each card is the same 1080x1350 editorial template the daily post uses, so the
carousel keeps the brand look. Cards are rendered in order: hook, beats, question.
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
) -> list[Path]:
    """Render ``cards`` as (headline, subline) pairs and return their paths."""
    cards = [(str(h).strip(), str(s).strip()) for h, s in cards if str(h).strip()]
    if not cards:
        raise ValueError("a carousel needs at least one card")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    place = brand.location_bn or brand.location.split(",")[0].strip()
    for index, (headline, subline) in enumerate(cards):
        path = out_dir / f"card-{index + 1:02d}.png"
        graphics.render(
            path,
            brand=brand,
            headline=headline,
            subline=subline,
            kicker=kicker,
            label=label if index == 0 else "",
            follow=follow,
            photo=photo if index == 0 else None,
            cta=cta,
            place=place,
        )
        paths.append(path)
    return paths
