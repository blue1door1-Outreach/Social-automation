"""Vertical 1080x1920 reel builder.

A reel is a sequence of Bangla text beats over one real, people-free background
photo, joined with soft crossfades and (optionally) a Bangla voiceover. No music
is ever added, so every reel passes the halal audio rule.

Rendering is done by headless Chrome (the only renderer with Bengali shaping),
then ffmpeg joins the frames and the voiceover.
"""

from __future__ import annotations

import base64
import hashlib
import html as html_module
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import graphics
from .config import Brand

CANVAS = (1080, 1920)
FPS = 30
MAX_BYTES = 100 * 1024 * 1024


class ReelError(RuntimeError):
    pass


@dataclass(frozen=True)
class ReelMeta:
    path: Path
    width: int
    height: int
    duration: float
    bytes: int
    sha256: str


_CSS = """
@font-face { font-family:'BNSerif'; src:url(__SERIF__) format('truetype'); font-weight:700; font-display:block; }
@font-face { font-family:'BNSans'; src:url(__SANS__) format('truetype'); font-weight:400; font-display:block; }
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:#1c1409}
.scene{position:relative;width:1080px;height:1920px;overflow:hidden;font-family:'BNSans',sans-serif;color:#FFFBF9}
.bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.scrim{position:absolute;inset:0;background:linear-gradient(to bottom, rgba(18,12,4,.62) 0%, rgba(18,12,4,.18) 30%, rgba(18,12,4,.32) 55%, rgba(18,12,4,.86) 82%, rgba(18,12,4,.95) 100%)}
.head{position:absolute;top:64px;left:72px;right:72px;display:flex;justify-content:space-between;align-items:baseline;font-size:24px;letter-spacing:6px;text-shadow:0 2px 12px rgba(0,0,0,.6)}
.kicker{position:absolute;left:72px;right:72px;top:1004px;font-size:27px;letter-spacing:3px;color:#E3CAA5;text-shadow:0 2px 10px rgba(0,0,0,.7)}
.text{position:absolute;left:72px;right:72px;top:1062px;font-family:'BNSerif',serif;font-weight:700;font-size:84px;line-height:1.5;text-shadow:0 3px 18px rgba(0,0,0,.6)}
.foot{position:absolute;left:72px;right:72px;bottom:72px;display:flex;justify-content:space-between;align-items:baseline;font-size:24px;opacity:.95}
.brand{font-family:'BNSerif',serif;font-size:36px}
"""

_FIT_JS = """
(function(){
  var box=document.querySelector('.text');
  var foot=document.querySelector('.foot');
  if(!box||!foot) return;
  var limit=foot.getBoundingClientRect().top-36;
  var size=parseFloat(getComputedStyle(box).fontSize);
  for(var i=0;i<80 && box.getBoundingClientRect().bottom>limit;i++){
    if(size<=44) break;
    size-=4;
    box.style.fontSize=size+'px';
  }
})();
"""


_LIGHT_SCRIM = (
    "background:linear-gradient(to bottom, rgba(18,12,4,.40) 0%, rgba(18,12,4,0) 16%, "
    "rgba(18,12,4,.05) 52%, rgba(18,12,4,.86) 78%, rgba(18,12,4,.95) 100%)"
)


def _build_html(
    *,
    brand: Brand,
    background: Path,
    headline: str,
    kicker: str,
    footer_left: str,
    footer_right: str,
    light_scrim: bool = False,
) -> str:
    css = (
        _CSS.replace("__SERIF__", graphics._font_data_uri("NotoSerifBengali-Bold.ttf"))
        .replace("__SANS__", graphics._font_data_uri("NotoSansBengali-Regular.ttf"))
    )
    encoded = base64.b64encode(Path(background).read_bytes()).decode("ascii")
    place = brand.location_bn or brand.location.split(",")[0].strip()
    scrim_style = f' style="{_LIGHT_SCRIM}"' if light_scrim else ""
    return f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="scene">
  <img class="bg" src="data:image/jpeg;base64,{encoded}" alt="">
  <div class="scrim"{scrim_style}></div>
  <div class="head"><div>{html_module.escape(brand.name.upper())}</div><div>{html_module.escape(place.upper())}</div></div>
  <div class="kicker">{html_module.escape(kicker)}</div>
  <div class="text">{html_module.escape(headline)}</div>
  <div class="foot"><div class="brand">{html_module.escape(footer_left or brand.name)}</div><div>{html_module.escape(footer_right)}</div></div>
  <script>{_FIT_JS}</script>
</div></body></html>"""


def render_frame(
    out_png: Path,
    *,
    brand: Brand,
    background: Path,
    headline: str,
    kicker: str = "",
    footer_left: str = "",
    footer_right: str = "",
    chrome: str | None = None,
    timeout: int = 90,
    light_scrim: bool = False,
) -> Path:
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    chrome = chrome or graphics.find_chrome()
    if not chrome:
        raise ReelError("Bengali text needs headless Chrome; install Chrome or set CHROME_PATH")
    page = out_png.parent / "_frame.html"
    page.write_text(
        _build_html(
            brand=brand,
            background=Path(background),
            headline=headline,
            kicker=kicker,
            footer_left=footer_left,
            footer_right=footer_right,
            light_scrim=light_scrim,
        ),
        encoding="utf-8",
    )
    shot = out_png.resolve()
    if shot.exists():
        shot.unlink()
    command = [
        chrome,
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=4000",
        f"--window-size={CANVAS[0]},{CANVAS[1]}",
        f"--screenshot={shot}",
        page.resolve().as_uri(),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ReelError(f"headless Chrome timed out after {timeout}s") from exc
    if not shot.exists() or shot.stat().st_size == 0:
        tail = (result.stderr or result.stdout or "").strip()[-400:]
        raise ReelError(f"headless Chrome produced no frame. {tail}")
    return shot


def _probe(path: Path) -> ReelMeta:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    try:
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        duration = float(data["format"]["duration"])
    except (ValueError, KeyError, IndexError) as exc:
        raise ReelError(f"could not probe {path}: {result.stderr.strip()[:200]}") from exc
    payload = Path(path).read_bytes()
    return ReelMeta(
        path=Path(path),
        width=int(stream["width"]),
        height=int(stream["height"]),
        duration=round(duration, 2),
        bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
    )


def build_reel(
    out_path: Path,
    *,
    brand: Brand,
    beats: list[str] | tuple[str, ...],
    background: Path | None = None,
    backgrounds: list[Path] | tuple[Path, ...] = (),
    audio: Path | None = None,
    seconds_per_beat: float = 3.2,
    transition: float = 0.45,
    kicker: str = "",
    footer_left: str = "",
    footer_right: str = "",
    chrome: str | None = None,
    light_scrim: bool = False,
) -> ReelMeta:
    """Render a reel from Bangla beats.

    ``background`` is used for every beat, or pass ``backgrounds`` to give each
    beat its own image (cycled if there are fewer images than beats). This is
    how product reels show several colour photos.
    """
    beats = [beat.strip() for beat in beats if beat and beat.strip()]
    if not beats:
        raise ReelError("a reel needs at least one beat")
    choices = [Path(item) for item in backgrounds] or ([Path(background)] if background else [])
    if not choices:
        raise ReelError("a reel needs a background image")
    for choice in choices:
        if not choice.exists():
            raise ReelError(f"background not found: {choice}")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ReelError("ffmpeg/ffprobe are required for reels")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chrome = chrome or graphics.find_chrome()
    if not chrome:
        raise ReelError("Bengali text needs headless Chrome; install Chrome or set CHROME_PATH")

    frames: list[Path] = []
    for index, beat in enumerate(beats):
        frames.append(
            render_frame(
                out_path.parent / f"_frame-{index + 1}.png",
                brand=brand,
                background=choices[index % len(choices)],
                headline=beat,
                kicker=kicker,
                footer_left=footer_left,
                footer_right=footer_right,
                chrome=chrome,
                light_scrim=light_scrim,
            )
        )

    audio_path = Path(audio) if audio else None
    if audio_path and not audio_path.exists():
        audio_path = None
    audio_duration = 0.0
    if audio_path:
        from .tts import duration_seconds

        audio_duration = duration_seconds(audio_path)

    count = len(beats)
    total = max(audio_duration + 0.7, count * seconds_per_beat)
    cross = min(transition, total / max(count * 2, 1))
    per_beat = (total + (count - 1) * cross) / count

    filters: list[str] = []
    for index in range(count):
        filters.append(
            f"[{index}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps={FPS},format=yuv420p,setsar=1[v{index}]"
        )
    previous = "v0"
    for index in range(1, count):
        chain = per_beat * index - (index - 1) * cross
        offset = chain - cross
        label = f"x{index}"
        filters.append(
            f"[{previous}][v{index}]xfade=transition=fade:duration={cross:.3f}:"
            f"offset={offset:.3f}[{label}]"
        )
        previous = label

    command = ["ffmpeg", "-y", "-loglevel", "error"]
    for frame in frames:
        command += ["-loop", "1", "-framerate", str(FPS), "-t", f"{per_beat:.3f}", "-i", str(frame)]
    if audio_path:
        command += ["-i", str(audio_path)]
    command += ["-filter_complex", ";".join(filters), "-map", f"[{previous}]"]
    if audio_path:
        command += ["-map", f"{count}:a", "-af", "apad", "-c:a", "aac", "-b:a", "128k"]
    command += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-t", f"{total:.3f}", "-movflags", "+faststart", str(out_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    if result.returncode != 0 or not out_path.exists():
        raise ReelError(f"ffmpeg failed: {result.stderr.strip()[-400:]}")
    meta = _probe(out_path)
    if meta.bytes > MAX_BYTES:
        raise ReelError(f"reel is {meta.bytes} bytes, above Buffer's 100 MB limit")
    return meta
