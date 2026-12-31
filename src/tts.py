"""Bangla voiceover for reels.

Primary: ``edge-tts`` (free, Microsoft neural voice ``bn-BD-PradeepNeural``, male).
Fallback: ``gTTS`` (free, no key). No music is ever generated here: the audio is
speech only, which keeps every reel halal.
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

DEFAULT_VOICE = "bn-BD-PradeepNeural"
DEFAULT_RATE = "-4%"


class TTSError(RuntimeError):
    pass


def _edge(text: str, voice: str, rate: str, out_path: Path) -> None:
    import edge_tts

    async def run() -> None:
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        await communicate.save(str(out_path))

    asyncio.run(run())


def _gtts(text: str, out_path: Path) -> None:
    from gtts import gTTS

    gTTS(text=text, lang="bn").save(str(out_path))


def synthesize(
    text: str,
    out_path: Path,
    *,
    voice: str = DEFAULT_VOICE,
    rate: str = DEFAULT_RATE,
) -> Path:
    text = " ".join(text.split())
    if not text:
        raise TTSError("cannot synthesize empty text")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    for name, call in (
        ("edge-tts", lambda: _edge(text, voice, rate, out_path)),
        ("gtts", lambda: _gtts(text, out_path)),
    ):
        try:
            call()
        except Exception as exc:  # noqa: BLE001 - any backend failure falls through
            errors.append(f"{name}: {exc}")
            continue
        if out_path.exists() and out_path.stat().st_size > 1000:
            return out_path
        errors.append(f"{name}: produced no audio")
    raise TTSError("; ".join(errors) or "no TTS backend available")


def duration_seconds(path: Path) -> float:
    if not shutil.which("ffprobe"):
        raise TTSError("ffprobe is not installed")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise TTSError(f"could not read duration of {path}: {result.stderr.strip()[:200]}") from exc
