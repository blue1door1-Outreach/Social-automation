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


_BANGLA = r"\u0980-\u09FF"


# Bangla vowel signs, nukta, candrabindu, anusvara, visarga and virama are not
# letters on their own; stripping them leaves the base letters of a word.
_BANGLA_MARKS = "\u0981\u0982\u0983\u09bc\u09be\u09bf\u09c0\u09c1\u09c2\u09c3\u09c4\u09c7\u09c8\u09cb\u09cc\u09cd"


def _base_letters(phrase: str) -> int:
    return sum(
        1 for ch in phrase if "\u0980" <= ch <= "\u09ff" and ch not in _BANGLA_MARKS
    )


def _contains(text: str, phrase: str) -> bool:
    """Match a word or phrase, allowing Bangla suffixes on longer words.

    A plain substring check is wrong for Bangla: ``মদ`` (alcohol) sits inside
    ``আরামদায়ক`` (comfortable), ``ছাড়`` (discount) inside ``ছাড়া`` (without)
    and ``সেল`` (sale) inside ``সেলাই`` (sewing). So a Bangla phrase must start
    at a word boundary. One- and two-letter words must also end at a word
    boundary; longer words may carry a suffix like ``লটারিতে`` or ``মাদকের``.
    """
    if re.fullmatch(r"[a-z0-9 ]+", phrase):
        return re.search(rf"\b{re.escape(phrase)}\b", text.lower()) is not None
    if re.search(rf"[{_BANGLA}]", phrase):
        left = rf"(?<![{_BANGLA}])"
        single_word = " " not in phrase
        right = rf"(?![{_BANGLA}])" if single_word and _base_letters(phrase) <= 2 else ""
        return re.search(f"{left}{re.escape(phrase)}{right}", text) is not None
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
