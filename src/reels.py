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
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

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


# --------------------------------------------------------------------------- #
# Standard social reel: motion B-roll + animated lower-third captions
# --------------------------------------------------------------------------- #

_CAPTION_CSS = """
@font-face { font-family:'BNSerif'; src:url(__SERIF__) format('truetype'); font-weight:700; font-display:block; }
@font-face { font-family:'BNSans'; src:url(__SANS__) format('truetype'); font-weight:400; font-display:block; }
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent}
.chip{position:absolute;left:60px;top:150px;padding:9px 18px;border-radius:999px;background:rgba(18,12,4,.42);
      color:#FFFBF9;font-family:'BNSans',sans-serif;font-size:21px;letter-spacing:5px}
.stack{position:absolute;left:60px;right:60px;bottom:330px;display:flex;flex-direction:column;align-items:center;gap:16px}
.kicker{font-family:'BNSans',sans-serif;font-size:27px;letter-spacing:2px;color:#F7DFB2;
        background:rgba(18,12,4,.64);padding:8px 22px;border-radius:999px}
.badge{display:inline-flex;align-items:center;justify-content:center;min-width:64px;height:64px;padding:0 22px;
       border-radius:22px;background:#EBC686;color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;
       font-size:38px;line-height:1;box-shadow:0 10px 28px rgba(0,0,0,.3)}
.cap{font-family:'BNSerif',serif;font-weight:700;font-size:62px;line-height:1.38;text-align:center;color:#FFFBF6;
     background:rgba(18,12,4,.68);padding:20px 34px;border-radius:26px;box-shadow:0 16px 44px rgba(0,0,0,.35);
     max-width:960px}
.cap.hook{font-size:72px}
.cap.cta{background:#EBC686;color:#2A1C08}
.hl{color:#FFD98A}
.cap.cta .hl{color:#5A3706}
"""

_CAPTION_FIT_JS = """
(function(){
  var stack=document.querySelector('.stack');
  var cap=stack && stack.querySelector('.cap');
  if(!stack||!cap) return;
  var maxh=parseFloat(stack.getAttribute('data-maxh')||'520');
  for(var i=0;i<80 && stack.getBoundingClientRect().height>maxh;i++){
    var fs=parseFloat(getComputedStyle(cap).fontSize);
    if(fs<=38) break;
    cap.style.fontSize=(fs-2)+'px';
    cap.style.lineHeight='1.34';
  }
})();
"""


def _markup(text: str) -> str:
    escaped = html_module.escape(text.strip())
    escaped = re.sub(r"\*\*(.+?)\*\*", r'<span class="hl">\1</span>', escaped)
    return escaped.replace("\n", "<br>")


def render_caption_overlay(
    out_png: Path,
    *,
    brand: Brand,
    caption: str,
    kicker: str = "",
    badge: str = "",
    style: str = "caption",
    max_height: int = 520,
    chrome: str | None = None,
    timeout: int = 90,
) -> Path:
    """Render a transparent 1080x1920 text overlay for one reel scene."""
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    chrome = chrome or graphics.find_chrome()
    if not chrome:
        raise ReelError("Bengali text needs headless Chrome; install Chrome or set CHROME_PATH")
    css = (
        _CAPTION_CSS.replace("__SERIF__", graphics._font_data_uri("NotoSerifBengali-Bold.ttf"))
        .replace("__SANS__", graphics._font_data_uri("NotoSansBengali-Regular.ttf"))
    )
    style_class = f"cap {style}" if style in {"hook", "cta"} else "cap"
    kicker_html = f'<div class="kicker">{html_module.escape(kicker)}</div>' if kicker.strip() else ""
    badge_html = f'<div class="badge">{html_module.escape(badge)}</div>' if badge.strip() else ""
    page = out_png.parent / "_caption.html"
    page.write_text(
        f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="chip">{html_module.escape(brand.name.upper())}</div>
<div class="stack" data-maxh="{int(max_height)}">
  {kicker_html}{badge_html}
  <div class="{style_class}">{_markup(caption)}</div>
</div>
<script>{_CAPTION_FIT_JS}</script>
</body></html>""",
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
        "--default-background-color=00000000",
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
        raise ReelError(f"headless Chrome produced no caption. {tail}")
    return shot


@dataclass(frozen=True)
class MotionScene:
    background: Path
    caption: str
    audio: Path | None = None
    kicker: str = ""
    badge: str = ""
    style: str = "caption"
    motion: str = "auto"
    zoom: float = 0.12
    seconds: float = 2.8
    lead: float = 0.16
    tail: float = 0.42
    max_height: int = 520


def _coerce_scene(item: MotionScene | Mapping[str, Any]) -> MotionScene:
    if isinstance(item, MotionScene):
        return item
    return MotionScene(
        background=Path(item["background"]),
        caption=str(item["caption"]),
        audio=Path(item["audio"]) if item.get("audio") else None,
        kicker=str(item.get("kicker") or ""),
        badge=str(item.get("badge") or ""),
        style=str(item.get("style") or "caption"),
        motion=str(item.get("motion") or "auto"),
        zoom=float(item.get("zoom", 0.12)),
        seconds=float(item.get("seconds", 2.8)),
        lead=float(item.get("lead", 0.16)),
        tail=float(item.get("tail", 0.42)),
        max_height=int(item.get("max_height", 520)),
    )


def _motion_filter(motion: str, frames: int, zoom_amount: float) -> tuple[str, str, str]:
    frames = max(frames, 2)
    amount = max(0.01, min(zoom_amount, 0.25))
    if motion == "in":
        return (
            f"1+{amount:.4f}*on/{frames}",
            "iw/2-(iw/zoom/2)",
            "ih/2-(ih/zoom/2)",
        )
    if motion == "out":
        return (
            f"{1 + amount:.4f}-{amount:.4f}*on/{frames}",
            "iw/2-(iw/zoom/2)",
            "ih/2-(ih/zoom/2)",
        )
    if motion == "left":
        return (
            f"{1 + amount:.4f}",
            f"(iw-iw/zoom)*on/{frames}",
            "ih/2-(ih/zoom/2)",
        )
    if motion == "right":
        return (
            f"{1 + amount:.4f}",
            f"(iw-iw/zoom)*(1-on/{frames})",
            "ih/2-(ih/zoom/2)",
        )
    return _motion_filter("in", frames, amount)


def _motion_for(index: int, requested: str) -> str:
    if requested != "auto":
        return requested
    return ("in", "out", "left", "right")[index % 4]


def build_social_reel(
    out_path: Path,
    *,
    brand: Brand,
    scenes: Sequence[MotionScene | Mapping[str, Any]],
    work_dir: Path,
    crossfade: float = 0.22,
    chrome: str | None = None,
) -> ReelMeta:
    """Render a standard full-screen reel from moving scenes.

    Every scene gets continuous camera motion (Ken Burns zoom or pan) so the
    reel never looks like a frozen slide. Captions are separate transparent
    PNGs that fade in over the footage, with the first hook visible from frame
    one. A Bangla voiceover can be attached per scene; scene timing follows the
    voiceover so captions stay in sync. No music is ever added.
    """
    if not scenes:
        raise ReelError("a reel needs at least one scene")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ReelError("ffmpeg/ffprobe are required for reels")
    chrome = chrome or graphics.find_chrome()
    if not chrome:
        raise ReelError("Bengali text needs headless Chrome; install Chrome or set CHROME_PATH")
    from .tts import duration_seconds

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    prepared: list[dict[str, Any]] = []
    for index, raw in enumerate(scenes):
        scene = _coerce_scene(raw)
        if not scene.background.exists():
            raise ReelError(f"background not found: {scene.background}")
        voice_seconds = 0.0
        if scene.audio is not None:
            if not scene.audio.exists():
                raise ReelError(f"voiceover segment not found: {scene.audio}")
            voice_seconds = duration_seconds(scene.audio)
        duration = max(scene.seconds, voice_seconds + scene.lead + scene.tail)
        overlay = render_caption_overlay(
            work_dir / f"caption-{index + 1:02d}.png",
            brand=brand,
            caption=scene.caption,
            kicker=scene.kicker,
            badge=scene.badge,
            style=scene.style,
            max_height=scene.max_height,
            chrome=chrome,
        )
        prepared.append(
            {
                "scene": scene,
                "duration": round(duration, 3),
                "frames": max(2, int(round(duration * FPS))),
                "overlay": overlay,
            }
        )

    cross = min(crossfade, min(item["duration"] for item in prepared) * 0.25)
    starts: list[float] = []
    cursor = 0.0
    for index, item in enumerate(prepared):
        start = 0.0 if index == 0 else cursor - cross
        starts.append(start)
        cursor = start + item["duration"]
    total = round(cursor, 3)

    inputs: list[str] = []
    filters: list[str] = []
    for index, item in enumerate(prepared):
        scene: MotionScene = item["scene"]
        duration = item["duration"]
        frames = item["frames"]
        bg_index = 2 * index
        inputs += ["-i", str(scene.background)]
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i", str(item["overlay"])]
        motion = _motion_for(index, scene.motion)
        z_expr, x_expr, y_expr = _motion_filter(motion, frames, scene.zoom)
        fade_in = 0.01 if scene.style == "hook" else 0.22
        fade_out_start = max(0.0, duration - 0.28)
        filters.append(
            f"[{bg_index}:v]scale=2160:3840:force_original_aspect_ratio=increase,"
            f"crop=2160:3840,zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':"
            f"d={frames}:s=1080x1920:fps={FPS},format=yuv420p,"
            f"settb=AVTB,setpts=PTS-STARTPTS[bg{index}]"
        )
        filters.append(
            f"[{bg_index + 1}:v]format=rgba,fps={FPS},"
            f"fade=t=in:st=0:d={fade_in:.2f}:alpha=1,"
            f"fade=t=out:st={fade_out_start:.3f}:d=0.28:alpha=1[ov{index}]"
        )
        filters.append(
            f"[bg{index}][ov{index}]overlay=0:0:format=auto,format=yuv420p,"
            f"fps={FPS},settb=AVTB,setpts=PTS-STARTPTS[s{index}]"
        )

    previous = "s0"
    for index in range(1, len(prepared)):
        offset = starts[index]
        label = f"x{index}"
        filters.append(
            f"[{previous}][s{index}]xfade=transition=fade:duration={cross:.3f}:"
            f"offset={offset:.3f}[{label}]"
        )
        previous = label

    audio_inputs: list[tuple[int, int]] = []
    for index, item in enumerate(prepared):
        scene = item["scene"]
        if scene.audio is None:
            continue
        stream_index = 2 * len(prepared) + len(audio_inputs)
        inputs += ["-i", str(scene.audio)]
        delay_ms = int(round((starts[index] + scene.lead) * 1000))
        filters.append(
            f"[{stream_index}:a]aresample=44100,adelay={delay_ms}:all=1[a{index}]"
        )
        audio_inputs.append((index, stream_index))

    if audio_inputs:
        labels = "".join(f"[a{index}]" for index, _ in audio_inputs)
        if len(audio_inputs) == 1:
            filters.append(f"{labels}anull[aout]")
        else:
            filters.append(
                f"{labels}amix=inputs={len(audio_inputs)}:normalize=0:duration=longest,apad[aout]"
            )

    command = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters)]
    command += ["-map", f"[{previous}]"]
    if audio_inputs:
        command += ["-map", "[aout]", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]
    command += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-t", f"{total:.3f}", "-movflags", "+faststart", str(out_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if result.returncode != 0 or not out_path.exists():
        raise ReelError(f"ffmpeg failed: {result.stderr.strip()[-600:]}")
    meta = _probe(out_path)
    if meta.bytes > MAX_BYTES:
        raise ReelError(f"reel is {meta.bytes} bytes, above Buffer's 100 MB limit")
    return meta
