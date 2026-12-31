"""Halal content guard.

Every caption, card, reel and audio track is checked against ``config/halal.json``
before it can be scheduled. The rules are deliberately conservative:

* no music, no beats, no instruments (voiceover + natural ambience only);
* no people in any visual (no faces, no models, no women);
* no haram imagery or wording (alcohol, gambling, dating, riba/loans, violence,
  politics, religious controversy);
* no false promises ("100% guaranteed", fake discounts, stock urgency).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class HalalConfig:
    text_banned: tuple[str, ...]
    visual_banned: tuple[str, ...]
    visual_preferred: tuple[str, ...]
    voice: str
    fallback_voice: str
    rate: str
    allow_music: bool
    default_ambience: str


def load(path: Path | None = None) -> HalalConfig:
    raw = Path(path or ROOT / "config" / "halal.json").read_text(encoding="utf-8")
    data = json.loads(raw)
    audio = data.get("audio") or {}
    return HalalConfig(
        text_banned=tuple(str(x).strip() for x in data.get("text_banned") or () if str(x).strip()),
        visual_banned=tuple(
            str(x).strip().lower() for x in data.get("visual_banned_keywords") or () if str(x).strip()
        ),
        visual_preferred=tuple(
            str(x).strip().lower() for x in data.get("visual_preferred_keywords") or () if str(x).strip()
        ),
        voice=str(audio.get("voice") or "bn-BD-PradeepNeural"),
        fallback_voice=str(audio.get("fallback_voice") or "bn-BD-NabanitaNeural"),
        rate=str(audio.get("rate") or "-4%"),
        allow_music=bool(audio.get("allow_music", False)),
        default_ambience=str(audio.get("default_ambience") or "silence"),
    )


def _contains(text: str, phrase: str) -> bool:
    if re.fullmatch(r"[a-z0-9 ]+", phrase):
        return re.search(rf"\b{re.escape(phrase)}\b", text.lower()) is not None
    return phrase in text


def text_problems(text: str, cfg: HalalConfig | None = None) -> list[str]:
    cfg = cfg or load()
    problems: list[str] = []
    for phrase in cfg.text_banned:
        if phrase and _contains(text, phrase):
            problems.append(f"halal: banned wording {phrase!r}")
    return problems


def media_problems(keywords: Iterable[str], cfg: HalalConfig | None = None) -> list[str]:
    """Reject a stock photo/video whose tags or title mention anything banned."""
    cfg = cfg or load()
    problems: list[str] = []
    for keyword in keywords:
        lowered = str(keyword).lower()
        for bad in cfg.visual_banned:
            if re.search(rf"\b{re.escape(bad)}\b", lowered):
                problems.append(f"halal: banned visual keyword {bad!r} in {lowered!r}")
                break
    return problems


def audio_problems(*, has_music: bool, cfg: HalalConfig | None = None) -> list[str]:
    cfg = cfg or load()
    if has_music and not cfg.allow_music:
        return ["halal: music is not allowed (voiceover and natural ambience only)"]
    return []
