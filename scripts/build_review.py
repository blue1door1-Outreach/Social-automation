"""Build fresh review samples using real khujenao.com products.

Nothing is published. Outputs land in out/review/<slug>/:
  caption-facebook.txt, caption-instagram.txt, first-comment.txt, beats.txt,
  story-text.txt (for graphic samples), meta.json and one of:
  reel.mp4, card-01.png..., story-card.png (4:5 Facebook card),
  story.png (9:16 Instagram Story).

The sample matrix has 2 fresh samples of every post type:
  Story   : Facebook story card, Reel, Instagram Story
  Utility : Reel, Carousel, Instagram Story
  Product : Reel, Carousel, Instagram Story

* Every story and concept is new: checked against state/story_history.json and
  state/ledger.jsonl before anything is rendered.
* Instagram only gets the three approved formats: Story (9:16), Reel (video)
  and Carousel. No single-image Instagram feed post is built.
* Every sample is built for growth: a hook, a save/share/comment reason, a soft
  store path and, on product posts, the real product link + inbox CTA.
* Halal rules stay in force: no music, no people in visuals, no promo pressure,
  no prices or delivery charges.

A README.md and a local index.html show every sample in one place.
Run:  python scripts/build_review.py
"""

from __future__ import annotations

import html
import json
import logging
import shutil
import sys
import time
from datetime import date
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import (  # noqa: E402
    catalog,
    freshness,
    graphics,
    halal,
    pillars,
    photo_fetch,
    product_media,
    reels,
    social_cards,
    story_cards,
    tts,
)
from src.config import load_brand  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOG = logging.getLogger("review")
OUT = ROOT / "out" / "review"
CACHE_STOCK = ROOT / "out" / "cache" / "stock"
CACHE_PRODUCTS = ROOT / "out" / "cache" / "products"
BRAND = None

FORMAT_NAMES = {
    "reel": "standard-motion-reel",
    "carousel": "standard-4x5-carousel",
    "story-card": "facebook-story-card-4x5",
    "ig-story": "instagram-story-9x16",
}

KIND_LABELS = {
    "story-card": "Facebook Story Card",
    "ig-story": "Instagram Story 9:16",
    "reel": "Video Reel",
    "carousel": "Carousel",
}


def load_json(name: str):
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def rel(path: Path) -> str:
    return str(Path(path).relative_to(ROOT))


def fallback_background(path: Path, variant: int = 0) -> Path:
    width, height = 1080, 1920
    palettes = (
        ((89, 78, 56), (227, 202, 165)),
        ((74, 60, 44), (198, 174, 136)),
        ((102, 84, 60), (238, 218, 188)),
        ((60, 52, 42), (184, 166, 140)),
    )
    top, bottom = palettes[variant % len(palettes)]
    image = Image.new("RGB", (width, height))
    draw = Image.new("RGB", (width, height))
    pixels = draw.load()
    for y in range(height):
        t = y / (height - 1)
        colour = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(width):
            pixels[x, y] = colour
    image.paste(draw)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="JPEG", quality=88)
    return path


def credit_for(concept: str, key: str) -> dict:
    credits_file = CACHE_STOCK / concept / "credits.json"
    if credits_file.exists():
        info = json.loads(credits_file.read_text(encoding="utf-8")).get(key)
        if isinstance(info, dict):
            return dict(info)
    return {}


def copy_cached_stock(concept: str, key: str, dest_dir: Path) -> tuple[Path, dict]:
    cached = CACHE_STOCK / concept / key / "photo.jpg"
    if not cached.exists():
        raise FileNotFoundError(f"missing cached stock photo {cached}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    local = dest_dir / f"{concept}-{key}.jpg"
    shutil.copyfile(cached, local)
    info = credit_for(concept, key)
    info["file"] = rel(local)
    return local, info


def fetch_backgrounds(
    concept: str, count: int, dest_dir: Path, session: requests.Session, day: date
) -> tuple[list[Path], list[dict]]:
    """Copy (or fetch once and cache) several people-free stock reel photos."""
    context = load_json("context.json")
    photos = dict(context["photos"])
    cache = CACHE_STOCK / concept
    cache.mkdir(parents=True, exist_ok=True)
    credits_file = cache / "credits.json"
    credits_map: dict[str, dict] = {}
    if credits_file.exists():
        credits_map = json.loads(credits_file.read_text(encoding="utf-8"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    credits: list[dict] = []
    used: list[str] = []
    for slot in range(count):
        key = f"bg-{slot + 1:02d}"
        cached = cache / key / "photo.jpg"
        slot_day = date.fromordinal(day.toordinal() + slot)
        if not cached.exists():
            photo = photo_fetch.fetch(
                concept,
                photos["queries"],
                cache / key,
                slot_day,
                used=used,
                cfg=photos,
                session=session,
                timeout=25,
            )
            if photo is not None:
                used.append(photo.photo_id)
                credits_map[key] = {
                    "file": f"out/cache/stock/{concept}/{key}/photo.jpg",
                    "credit": photo.credit,
                    "license": photo.license,
                    "source": photo.source,
                    "photo_id": photo.photo_id,
                }
                credits_file.write_text(
                    json.dumps(credits_map, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                time.sleep(0.8)
        if not cached.exists():
            LOG.warning("no stock photo for %s slot %d", concept, slot + 1)
            continue
        local = dest_dir / f"{key}.jpg"
        shutil.copyfile(cached, local)
        paths.append(local)
        info = credits_map.get(key)
        if info:
            item = dict(info)
            item["file"] = rel(local)
            credits.append(item)
    if not paths:
        fallback = fallback_background(dest_dir / "fallback-01.jpg")
        return [fallback], []
    return paths, credits


def write_item(item: pillars.ContentItem, plan, out_dir: Path, on_frame: list[str] | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for platform in ("facebook", "instagram"):
        tags = pillars.item_hashtags(item, plan, platform)
        text = item.caption + ("\n\n" + " ".join(tags) if tags else "")
        (out_dir / f"caption-{platform}.txt").write_text(text.strip() + "\n", encoding="utf-8")
    (out_dir / "first-comment.txt").write_text(item.first_comment.strip() + "\n", encoding="utf-8")
    (out_dir / "beats.txt").write_text("\n".join(item.beats) + "\n", encoding="utf-8")
    if on_frame:
        (out_dir / "story-text.txt").write_text("\n".join(on_frame) + "\n", encoding="utf-8")


def extra_halal_problems(texts) -> list[str]:
    cfg = halal.load()
    blob = "\n".join(str(text) for text in texts if str(text).strip())
    return halal.text_problems(blob, cfg)


def build_scene_reel(
    item: pillars.ContentItem, backgrounds: list[Path], out_dir: Path
) -> tuple[dict, list[str]]:
    """Build a motion reel from one background per beat plus voiceover."""
    beats = list(item.beats)
    scenes: list[dict] = []
    captions: list[str] = []
    for index, beat in enumerate(beats):
        audio = tts.synthesize(beat, out_dir / "audio" / f"voice-{index + 1:02d}.mp3")
        captions.append(beat)
        scenes.append(
            {
                "background": backgrounds[index % len(backgrounds)],
                "caption": beat,
                "audio": audio,
                "kicker": item.kicker_bn if index == 0 else "",
                "style": "hook" if index == 0 else "caption",
                "motion": "auto",
                "zoom": 0.10,
                "seconds": 2.8,
                "max_height": 460,
            }
        )
    meta = reels.build_social_reel(
        out_dir / "reel.mp4",
        brand=BRAND,
        scenes=scenes,
        work_dir=out_dir / "work",
    )
    media = {
        "reel": rel(meta.path),
        "width": meta.width,
        "height": meta.height,
        "duration": meta.duration,
        "bytes": meta.bytes,
        "audio": "Bangla voiceover only (no music)",
        "scenes": len(scenes),
        "backgrounds": [rel(path) for path in backgrounds],
    }
    return media, captions


def build_stock_reel(
    item: pillars.ContentItem,
    out_dir: Path,
    session: requests.Session,
    day: date,
    *,
    stock_concept: str | None = None,
) -> tuple[dict, list[str]]:
    beats = list(item.beats)
    backgrounds, credits = fetch_backgrounds(
        stock_concept or item.concept, min(len(beats), 3), out_dir / "media", session, day
    )
    media, captions = build_scene_reel(item, backgrounds, out_dir)
    media["stock_credits"] = credits
    return media, captions


def _product_images(product, out_dir: Path, session) -> list[Path]:
    """Fetch store photos once into a cache and copy them into the sample."""
    cache = CACHE_PRODUCTS
    cache.mkdir(parents=True, exist_ok=True)
    (out_dir / "media").mkdir(parents=True, exist_ok=True)
    images: list[Path] = []
    for slug, _label, url in catalog.colour_images(product):
        name = f"{product['id']}-{slug}.jpg"
        cached = cache / name
        cached = catalog.fetch_image(url, cached, session=session)
        local = out_dir / "media" / name
        if not local.exists():
            shutil.copyfile(cached, local)
        images.append(local)
    return images


def product_main_photo(product, out_dir: Path, session) -> Path:
    """Copy only the first cached colour photo for a single-photo sample."""
    cache = CACHE_PRODUCTS
    cache.mkdir(parents=True, exist_ok=True)
    (out_dir / "media").mkdir(parents=True, exist_ok=True)
    slug, _label, url = catalog.colour_images(product)[0]
    name = f"{product['id']}-{slug}.jpg"
    cached = catalog.fetch_image(url, cache / name, session=session)
    local = out_dir / "media" / name
    if not local.exists():
        shutil.copyfile(cached, local)
    return local


def build_layered_reel(
    item: pillars.ContentItem,
    product_ids: list[str],
    out_dir: Path,
    session,
) -> tuple[dict, list[str]]:
    """Utility/story reel illustrated with real store flat-lays of each idea."""
    photo_for: dict[str, Path] = {}
    scene_for: dict[str, Path] = {}
    for product_id in dict.fromkeys(product_ids):
        product = catalog.product(product_id)
        images = _product_images(product, out_dir, session)
        photo_for[product_id] = images[0]
        scene_for[product_id] = product_media.compose_product_scene(
            out_dir / "media" / f"scene-{product_id}.jpg", images[0], brand=BRAND
        )
    backgrounds = [scene_for[pid] for pid in product_ids]
    media, captions = build_scene_reel(item, backgrounds, out_dir)
    media["product_photos"] = [rel(photo_for[pid]) for pid in dict.fromkeys(product_ids)]
    return media, captions


def build_product_carousel(
    product, plan, out_dir: Path, session
) -> tuple[dict, list[str]]:
    images = _product_images(product, out_dir, session)
    colours = catalog.colour_images(product)
    labels = [label for _, label, _ in colours if label]
    _kicker, label_bn = pillars.pillar_labels(plan, "product")
    paths = social_cards.build_product_carousel(
        out_dir,
        brand=BRAND,
        product=product,
        images=images,
        labels=labels,
        plan=plan,
        kicker=str(product.get("kicker_bn") or label_bn or "শীতের কালেকশন"),
    )
    texts = [str(product.get("name_bn") or ""), str(product.get("line_bn") or ""), *labels]
    return (
        {
            "carousel": [rel(path) for path in paths],
            "cards": len(paths),
            "photos": [rel(path) for path in images],
        },
        texts,
    )


def build_tip_carousel(spec, out_dir: Path) -> tuple[dict, list[str]]:
    paths = social_cards.build_tip_carousel(out_dir, brand=BRAND, spec=spec)
    texts = [str(spec.get("hook") or ""), str(spec.get("intro") or "")]
    for tip in spec.get("tips") or ():
        texts += [str(tip.get("title") or ""), str(tip.get("body") or "")]
    texts += [str(line) for line in spec.get("cta_lines") or ()]
    return (
        {
            "carousel": [rel(path) for path in paths],
            "cards": len(paths),
        },
        texts,
    )


def build_product_reel(product, plan, out_dir: Path, session) -> tuple[dict, list[str]]:
    images = _product_images(product, out_dir, session)
    canvases: dict[int, Path] = {}
    for index, image in enumerate(images):
        canvases[index] = product_media.compose_product_scene(
            out_dir / "media" / f"scene-colour-{index + 1:02d}.jpg", image, brand=BRAND
        )
    specs = pillars.product_reel_scenes(product, plan)
    scenes: list[dict] = []
    texts: list[str] = []
    for index, spec in enumerate(specs):
        audio = tts.synthesize(spec["audio"], out_dir / "audio" / f"voice-{index + 1:02d}.mp3")
        colour = int(spec.get("colour") or 0)
        texts += [str(spec["caption"]), str(spec["audio"])]
        scenes.append(
            {
                "background": canvases.get(colour, canvases[0]),
                "caption": spec["caption"],
                "audio": audio,
                "kicker": spec["kicker"],
                "badge": spec["badge"],
                "style": spec["style"],
                "motion": spec["motion"],
                "zoom": 0.045,
                "seconds": 2.6,
                "max_height": 380,
            }
        )
    meta = reels.build_social_reel(
        out_dir / "reel.mp4",
        brand=BRAND,
        scenes=scenes,
        work_dir=out_dir / "work",
    )
    media = {
        "reel": rel(meta.path),
        "width": meta.width,
        "height": meta.height,
        "duration": meta.duration,
        "bytes": meta.bytes,
        "audio": "Bangla voiceover only (no music)",
        "scenes": len(scenes),
        "photos": [rel(path) for path in images],
        "canvases": [rel(path) for path in canvases.values()],
    }
    return media, texts


# --------------------------------------------------------------------------- #
# New Facebook story card + 9:16 Instagram Story builders
# --------------------------------------------------------------------------- #


def build_story_card(
    item: pillars.ContentItem,
    story: dict,
    out_dir: Path,
    *,
    photo: Path | None = None,
    photo_fit: str = "cover",
) -> tuple[dict, list[str]]:
    content_cfg = load_json("content.json")
    follow = str(content_cfg.get("follow_story_bn") or "আরও গল্পের জন্য ফলো করুন।")
    cta = "আপনার গল্পটা কমেন্টে লিখুন"
    note = str(story.get("note_bn") or "").strip()
    meta = graphics.render(
        out_dir / "story-card.png",
        brand=BRAND,
        headline=item.title_bn,
        subline=note,
        kicker=item.kicker_bn,
        follow=follow,
        photo=photo,
        cta=cta,
        place=BRAND.location_bn or "ঢাকা",
        photo_fit=photo_fit,
    )
    texts = [item.title_bn, note, item.kicker_bn, follow, cta, BRAND.name]
    media = {
        "story_card": rel(meta.path),
        "width": meta.width,
        "height": meta.height,
        "bytes": meta.bytes,
        "photo": rel(photo) if photo else None,
        "on_frame": [item.kicker_bn, item.title_bn, note, cta],
    }
    return media, texts


def build_ig_story_story(
    item: pillars.ContentItem,
    story: dict,
    out_dir: Path,
    *,
    photo: Path | None = None,
) -> tuple[dict, list[str]]:
    footer = "khujenao.com"
    path = story_cards.render_story_photo(
        out_dir / "story.png",
        brand=BRAND,
        photo=photo,
        kicker=item.kicker_bn,
        title=item.title_bn,
        hook=str(story.get("hook_bn") or ""),
        question=str(story.get("question_bn") or ""),
        footer=footer,
    )
    on_frame = [
        item.kicker_bn,
        item.title_bn,
        str(story.get("hook_bn") or ""),
        str(story.get("question_bn") or ""),
        f"{BRAND.name} • {footer}",
    ]
    texts = [*on_frame]
    media = {
        "story": rel(path),
        "width": story_cards.STORY_CANVAS[0],
        "height": story_cards.STORY_CANVAS[1],
        "photo": rel(photo) if photo else None,
        "on_frame": [line for line in on_frame if line.strip()],
    }
    return media, texts


def build_ig_story_utility(
    item: pillars.ContentItem,
    out_dir: Path,
    *,
    photo: Path | None = None,
) -> tuple[dict, list[str]]:
    meta = item.meta
    steps = list(meta.get("steps") or [])
    category = str(meta.get("category_bn") or "").strip()
    footer = f"{category} • khujenao.com" if category else "khujenao.com"
    path = story_cards.render_tip_story(
        out_dir / "story.png",
        brand=BRAND,
        kicker=item.kicker_bn,
        title=str(meta.get("hook_bn") or item.title_bn),
        steps=steps,
        save_text=str(meta.get("save_bn") or "সেভ করে রাখুন"),
        footer=footer,
        photo=photo,
    )
    on_frame = [item.kicker_bn, str(meta.get("hook_bn") or "")]
    texts = [item.kicker_bn, str(meta.get("hook_bn") or ""), str(meta.get("save_bn") or ""), footer]
    for step in steps:
        title = str(step.get("title_bn") or "")
        body = str(step.get("body_bn") or "")
        texts += [title, body]
        on_frame.append(f"{title} — {body}" if body else title)
    on_frame += [str(meta.get("save_bn") or ""), footer]
    media = {
        "story": rel(path),
        "width": story_cards.STORY_CANVAS[0],
        "height": story_cards.STORY_CANVAS[1],
        "photo": rel(photo) if photo else None,
        "on_frame": [line for line in on_frame if line.strip()],
    }
    return media, texts


def build_ig_story_product(
    product,
    plan,
    out_dir: Path,
    session,
) -> tuple[pillars.ContentItem, dict, list[str]]:
    images = _product_images(product, out_dir, session)
    labels = [label for _, label, _ in catalog.colour_images(product) if label]
    item = pillars.catalog_product_item(product=product, plan=plan)
    kicker = str(product.get("kicker_bn") or item.label_bn or "").strip()
    title = str(product.get("name_bn") or "")
    subline = str(product.get("line_bn") or "")
    badge = str(product.get("collection_bn") or item.label_bn or "").strip()
    cta = pillars.order_cta(plan)
    footer = "বিস্তারিত: khujenao.com"
    colours_label = (
        f"{pillars.bangla_number(len(labels))} রঙে পাওয়া যাচ্ছে" if len(labels) > 1 else ""
    )
    path = story_cards.render_product_story(
        out_dir / "story.png",
        brand=BRAND,
        photo=images[0],
        kicker=kicker,
        title=title,
        subline=subline,
        cta=cta,
        footer=footer,
        badge=badge,
        colours_label=colours_label,
    )
    on_frame = [kicker, title, subline, badge, colours_label, cta, footer]
    texts = [kicker, title, subline, badge, colours_label, cta, footer, *labels]
    media = {
        "story": rel(path),
        "width": story_cards.STORY_CANVAS[0],
        "height": story_cards.STORY_CANVAS[1],
        "photos": [rel(path) for path in images],
        "on_frame": [line for line in on_frame if line.strip()],
    }
    return item, media, texts


# --------------------------------------------------------------------------- #
# Review README + local gallery
# --------------------------------------------------------------------------- #


def write_readme(rows: list[dict]) -> None:
    lines = [
        "# Khuje Nao — fresh content samples (v2 upgrade)",
        "",
        "Nothing here is published. These samples replace the old set: no old story,",
        "story idea or tip concept is reused. Every story below was checked against",
        "`state/story_history.json` and `state/ledger.jsonl`.",
        "",
        "Matrix (2 samples of every type):",
        "- Story: Facebook Story Card (4:5), Reel, Instagram Story (9:16)",
        "- Utility (tips/tricks): Reel, Carousel (4:5), Instagram Story (9:16)",
        "- Product: Reel, Carousel (4:5), Instagram Story (9:16)",
        "",
        "Instagram uses only Story, Reel and Carousel. Every sample is built for",
        "growth: a clear hook, a save/share/comment reason, a soft store path, and",
        "product posts carry the real product link + inbox CTA with no prices.",
        "",
        "In Windows Explorer `reel.mp4` may appear as `reel` because file",
        "extensions are hidden.",
        "",
        "Open `out/review/index.html` in a browser to see every sample, video,",
        "carousel, story card and caption in one place.",
        "",
    ]
    for row in rows:
        item: pillars.ContentItem = row["item"]
        out_dir: Path = row["out_dir"]
        lines += [
            f"## {row['slug']}  ({row['kind']}, {item.pillar})",
            "",
            f"- halal: {'OK' if not row['problems'] else '; '.join(row['problems'])}",
            f"- files: {out_dir}",
            "",
        ]
        on_frame_file = out_dir / "story-text.txt"
        if on_frame_file.exists():
            lines += [
                "**On-frame story text**",
                "",
                "```",
                on_frame_file.read_text(encoding="utf-8").strip(),
                "```",
                "",
            ]
        lines += [
            "**Facebook caption**",
            "",
            "```",
            (out_dir / "caption-facebook.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
            "**Instagram caption**",
            "",
            "```",
            (out_dir / "caption-instagram.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
            "**First comment**",
            "",
            "```",
            (out_dir / "first-comment.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
        ]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_gallery(rows: list[dict], freshness_info: dict | None = None) -> None:
    """Write a local index.html so every sample can be reviewed in one place."""
    esc = html.escape
    cards: list[str] = []
    for row in rows:
        item: pillars.ContentItem = row["item"]
        slug = row["slug"]
        out_dir: Path = row["out_dir"]
        kind = row["kind"]
        pillar = item.pillar
        problems = row["problems"]
        meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
        halal_text = "হালাল চেক: OK" if not problems else "সমস্যা: " + "; ".join(problems)
        if kind == "reel":
            media_html = (
                f'<video controls preload="metadata" playsinline src="{esc(slug)}/reel.mp4"></video>'
            )
        elif kind == "carousel":
            cards_html = "".join(
                f'<a href="{esc(slug)}/{esc(card.name)}" target="_blank">'
                f'<img loading="lazy" src="{esc(slug)}/{esc(card.name)}" alt="{esc(slug)} {esc(card.name)}"></a>'
                for card in sorted(out_dir.glob("card-*.png"))
            )
            media_html = f'<div class="cards">{cards_html}</div>'
        elif kind == "story-card":
            media_html = (
                f'<a href="{esc(slug)}/story-card.png" target="_blank">'
                f'<img class="storycard" loading="lazy" src="{esc(slug)}/story-card.png" alt="{esc(slug)} story card"></a>'
            )
        else:
            media_html = (
                f'<a href="{esc(slug)}/story.png" target="_blank">'
                f'<img class="igstory" loading="lazy" src="{esc(slug)}/story.png" alt="{esc(slug)} instagram story"></a>'
            )
        fb = (out_dir / "caption-facebook.txt").read_text(encoding="utf-8").strip()
        ig = (out_dir / "caption-instagram.txt").read_text(encoding="utf-8").strip()
        comment = (out_dir / "first-comment.txt").read_text(encoding="utf-8").strip()
        beats = (out_dir / "beats.txt").read_text(encoding="utf-8").strip()
        on_frame_file = out_dir / "story-text.txt"
        on_frame = on_frame_file.read_text(encoding="utf-8").strip() if on_frame_file.exists() else ""
        on_frame_html = (
            f'<details open><summary>On-frame story text</summary><pre>{esc(on_frame)}</pre></details>'
            if on_frame
            else ""
        )
        cards.append(
            f"""
<article class="sample" data-pillar="{esc(pillar)}" data-kind="{esc(kind)}">
  <div class="sample-head">
    <div>
      <span class="pillar {esc(pillar)}">{esc(pillar)}</span>
      <span class="kind">{esc(KIND_LABELS.get(kind, kind))}</span>
      <span class="halal">{esc(halal_text)}</span>
    </div>
    <h2>{esc(item.title_bn)}</h2>
    <code>{esc(slug)}</code>
  </div>
  <div class="media">{media_html}</div>
  {on_frame_html}
  <details open>
    <summary>Facebook caption</summary>
    <pre>{esc(fb)}</pre>
  </details>
  <details>
    <summary>Instagram caption</summary>
    <pre>{esc(ig)}</pre>
  </details>
  <details>
    <summary>First comment</summary>
    <pre>{esc(comment)}</pre>
  </details>
  <details>
    <summary>Reel/carousel beats</summary>
    <pre>{esc(beats)}</pre>
  </details>
</article>"""
        )

    pillar_counts = {
        name: sum(1 for row in rows if row["item"].pillar == name)
        for name in ("story", "utility", "product")
    }
    kind_counts = {
        name: sum(1 for row in rows if row["kind"] == name)
        for name in ("reel", "carousel", "story-card", "ig-story")
    }
    fresh_line = ""
    if freshness_info:
        fresh_line = (
            f'<span class="stat">নতুন কনসেপ্ট যাচাই: {freshness_info.get("checked", 0)} টি স্টোরি, '
            f'পুরোনো মিল: {freshness_info.get("reused", 0)}</span>'
        )
    page = f"""<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Khuje Nao — Content Review v2</title>
<style>
  :root {{ --bg:#f6f2ea; --card:#fffdf9; --ink:#2c251b; --muted:#6f6454; --line:#e2d7c5; --accent:#594e38; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:28px 20px 60px; background:var(--bg); color:var(--ink);
    font-family:"Noto Sans Bengali","SolaimanLipi","Hind Siliguri","Segoe UI",sans-serif; }}
  header {{ max-width:1180px; margin:0 auto 24px; }}
  h1 {{ margin:0 0 8px; font-size:28px; }}
  .lede {{ color:var(--muted); max-width:980px; line-height:1.7; margin:0 0 14px; }}
  .stats {{ display:flex; gap:10px; flex-wrap:wrap; }}
  .stat {{ background:var(--card); border:1px solid var(--line); border-radius:999px; padding:6px 14px; font-size:14px; }}
  .filters {{ margin:18px 0 0; display:flex; gap:8px; flex-wrap:wrap; }}
  .filters button {{ border:1px solid var(--line); background:var(--card); color:var(--ink);
    border-radius:999px; padding:8px 16px; cursor:pointer; font:inherit; }}
  .filters button.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  main {{ max-width:1180px; margin:0 auto; display:grid; gap:22px; }}
  .sample {{ background:var(--card); border:1px solid var(--line); border-radius:16px; padding:18px; }}
  .sample[hidden] {{ display:none; }}
  .sample-head {{ display:flex; flex-direction:column; gap:6px; margin-bottom:14px; }}
  .sample-head h2 {{ margin:0; font-size:22px; }}
  .sample-head code {{ color:var(--muted); font-size:13px; }}
  .pillar,.kind,.halal {{ display:inline-block; font-size:12px; padding:3px 10px; border-radius:999px;
    border:1px solid var(--line); margin-right:6px; }}
  .pillar.story {{ background:#efe7d8; }}
  .pillar.utility {{ background:#e4ece6; }}
  .pillar.product {{ background:#f3e3d7; }}
  .halal {{ background:#e3f0e3; color:#235c2b; }}
  .media {{ margin-bottom:14px; }}
  video {{ width:100%; max-width:360px; max-height:640px; background:#000; border-radius:12px; display:block; }}
  img.storycard {{ width:100%; max-width:430px; border-radius:12px; border:1px solid var(--line); display:block; }}
  img.igstory {{ height:640px; width:auto; max-width:100%; border-radius:16px; border:1px solid var(--line); display:block; box-shadow:0 8px 24px rgba(44,37,27,.12); }}
  .cards {{ display:flex; gap:10px; overflow-x:auto; padding-bottom:8px; }}
  .cards img {{ height:360px; width:auto; border-radius:10px; border:1px solid var(--line); display:block; }}
  details {{ border-top:1px solid var(--line); padding:8px 0; }}
  summary {{ cursor:pointer; font-weight:600; }}
  pre {{ white-space:pre-wrap; word-break:break-word; margin:8px 0 4px;
    background:#faf6ef; border:1px solid var(--line); border-radius:10px; padding:12px;
    font-family:"Noto Sans Bengali","SolaimanLipi","Segoe UI",sans-serif; font-size:14px; line-height:1.7; }}
  .note {{ max-width:1180px; margin:22px auto 0; color:var(--muted); font-size:14px; line-height:1.7; }}
</style>
</head>
<body>
<header>
  <h1>Khuje Nao — Content Review v2</h1>
  <p class="lede">
    সব নমুনা লোকালি তৈরি; কিছুই পাবলিশ হয়নি। পুরোনো কোনো গল্প বা কনসেপ্ট ব্যবহার করা হয়নি।
    প্রতিটি পিলারে (Story, Utility, Product) ৩টি ফরম্যাটে ২টি করে নমুনা আছে:
    Facebook Story Card, Reel, Instagram Story, Carousel। Instagram-এর জন্য শুধু
    Story (9:16), Reel ও Carousel রাখা হয়েছে। প্রতিটি নমুনার শুরুতে hook, সাথে
    save/share/comment করার কারণ, সফট স্টোর লিংক এবং প্রোডাক্ট পোস্টে প্রোডাক্ট লিংক +
    ইনবক্স CTA আছে; দাম কোথাও নেই।
  </p>
  <div class="stats">
    <span class="stat">মোট: {len(rows)}</span>
    <span class="stat">Story: {pillar_counts['story']}</span>
    <span class="stat">Utility: {pillar_counts['utility']}</span>
    <span class="stat">Product: {pillar_counts['product']}</span>
    <span class="stat">Reel: {kind_counts['reel']}</span>
    <span class="stat">Carousel: {kind_counts['carousel']}</span>
    <span class="stat">FB Story Card: {kind_counts['story-card']}</span>
    <span class="stat">IG Story: {kind_counts['ig-story']}</span>
    {fresh_line}
  </div>
  <div class="filters">
    <button class="active" data-filter="all">সব</button>
    <button data-filter="story">Story</button>
    <button data-filter="utility">Utility</button>
    <button data-filter="product">Product</button>
    <button data-filter="reel">Reel</button>
    <button data-filter="carousel">Carousel</button>
    <button data-filter="story-card">FB Story Card</button>
    <button data-filter="ig-story">IG Story</button>
  </div>
</header>
<main>
{''.join(cards)}
</main>
<p class="note">
  ফাইলগুলো আছে: <code>out\\review\\&lt;slug&gt;\\</code> — প্রতিটিতে caption-facebook.txt,
  caption-instagram.txt, first-comment.txt, beats.txt, meta.json এবং reel.mp4 / card-*.png /
  story-card.png / story.png। IG Story ও Story Card-এর текст আছে story-text.txt-এ।
  পুরো ক্যাপশন এক ফাইলে: <code>out\\review\\README.md</code>।
</p>
<script>
  const buttons = document.querySelectorAll('.filters button');
  const samples = document.querySelectorAll('.sample');
  buttons.forEach((btn) => {{
    btn.addEventListener('click', () => {{
      buttons.forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      const f = btn.dataset.filter;
      samples.forEach((s) => {{
        s.hidden = !(f === 'all' || s.dataset.pillar === f || s.dataset.kind === f);
      }});
    }});
  }});
</script>
</body>
</html>
"""
    (OUT / "index.html").write_text(page, encoding="utf-8")


def main() -> int:
    global BRAND
    BRAND = load_brand(ROOT / "config" / "brand.json")
    plan = load_json("content_plan.json")
    catalog_data = catalog.load()
    by_id = {product["id"]: product for product in catalog_data["products"]}
    day = date(2027, 1, 2)
    session = requests.Session()
    session.headers.setdefault("User-Agent", "KhujeNaoAutomation/1.0")

    stories = {story["id"]: story for story in load_json("story_fallbacks.json")["ideas"]}
    used_ids, used_titles = freshness.load_used_story_keys(ROOT)
    reuse = freshness.story_reuse_problems(stories.values(), used_ids, used_titles)
    if reuse:
        raise SystemExit("Freshness check failed: " + "; ".join(reuse))
    fresh_info = {
        "checked": len(stories),
        "reused": len(reuse),
        "story_ids": sorted(stories),
        "checked_against": ["state/story_history.json", "state/ledger.jsonl"],
    }

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "freshness.json").write_text(
        json.dumps(fresh_info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    rows: list[dict] = []

    def record(
        item: pillars.ContentItem,
        kind: str,
        source: str,
        media: dict,
        extra_texts=(),
    ) -> None:
        out_dir = OUT / item.slug
        on_frame = media.get("on_frame")
        write_item(item, plan, out_dir, on_frame=on_frame if isinstance(on_frame, list) else None)
        problems = list(
            dict.fromkeys([*pillars.problems_for(item), *extra_halal_problems(extra_texts)])
        )
        meta = {
            "pillar": item.pillar,
            "kind": kind,
            "source": source,
            "format": FORMAT_NAMES.get(kind, kind),
            "title": item.title_bn,
            "hashtags": {
                platform: list(pillars.item_hashtags(item, plan, platform))
                for platform in ("facebook", "instagram")
            },
            "halal_problems": problems,
            "media": media,
        }
        (out_dir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        rows.append(
            {
                "slug": item.slug,
                "kind": kind,
                "item": item,
                "problems": problems,
                "out_dir": out_dir,
            }
        )
        LOG.info("%s -> %s", item.slug, kind)

    def story_item(story_id: str, suffix: str) -> pillars.ContentItem:
        story = stories[story_id]
        return pillars.story_item(
            day=day.isoformat(),
            title=story["title_bn"],
            hook=story["hook_bn"],
            story=story["story_bn"],
            question=story["question_bn"],
            plan=plan,
            topic_tags=story.get("hashtags") or (),
            concept=story.get("concept") or "comfort",
            slug=f"story-{story_id}-{suffix}",
        )

    # ------------------------------------------------------------------ #
    # 1. STORY pillar: 2 Facebook story cards, 2 reels, 2 IG Stories
    # ------------------------------------------------------------------ #
    story = story_item("home-first-winter-blanket", "card")
    card_dir = OUT / story.slug
    card_photo = product_main_photo(by_id["5-pieces-comforter-set"], card_dir, session)
    media, texts = build_story_card(
        story, stories["home-first-winter-blanket"], card_dir, photo=card_photo, photo_fit="contain"
    )
    record(story, "story-card", "catalog", media, [*texts, stories["home-first-winter-blanket"]["hook_bn"], stories["home-first-winter-blanket"]["question_bn"]])

    story = story_item("winter-dawn-walk", "card")
    card_dir = OUT / story.slug
    card_photo, card_credit = copy_cached_stock("winter_walk", "bg-01", card_dir / "media")
    media, texts = build_story_card(
        story, stories["winter-dawn-walk"], card_dir, photo=card_photo, photo_fit="cover"
    )
    media["stock_credits"] = [card_credit]
    record(story, "story-card", "stock", media, [*texts, stories["winter-dawn-walk"]["hook_bn"], stories["winter-dawn-walk"]["question_bn"]])

    story = story_item("village-jaggery-winter", "reel")
    media, _texts = build_stock_reel(
        story, OUT / story.slug, session, day, stock_concept="winter_village"
    )
    record(story, "reel", "stock", media)

    story = story_item("dida-knit-hat", "reel")
    knit_products = [
        "stylish-high-neck-sweatshirt",
        "stylish-crew-neck-sweatshirt",
        "stylish-high-neck-sweatshirt",
        "stylish-crew-neck-sweatshirt",
    ]
    media, _texts = build_layered_reel(
        story, knit_products[: len(story.beats)], OUT / story.slug, session
    )
    record(story, "reel", "catalog", media)

    story = story_item("winter-peas-market", "ig-story")
    ig_dir = OUT / story.slug
    ig_photo, ig_credit = copy_cached_stock("winter_village", "bg-02", ig_dir / "media")
    media, texts = build_ig_story_story(story, stories["winter-peas-market"], ig_dir, photo=ig_photo)
    media["stock_credits"] = [ig_credit]
    record(story, "ig-story", "stock", media, texts)

    story = story_item("winter-train-window", "ig-story")
    ig_dir = OUT / story.slug
    ig_photo, ig_credit = copy_cached_stock("winter_walk", "bg-02", ig_dir / "media")
    media, texts = build_ig_story_story(story, stories["winter-train-window"], ig_dir, photo=ig_photo)
    media["stock_credits"] = [ig_credit]
    record(story, "ig-story", "stock", media, texts)

    # ------------------------------------------------------------------ #
    # 2. UTILITY pillar: 2 reels, 2 carousels, 2 IG Stories
    # ------------------------------------------------------------------ #
    tips = {tip["id"]: tip for tip in load_json("utility_tips.json")["tips"]}

    tip = tips["knit-care-four"]
    item = pillars.utility_tip_item(tip=tip, plan=plan)
    knit_care_products = [
        "stylish-crew-neck-sweatshirt",
        "stylish-high-neck-sweatshirt",
        "stylish-cotton-varsity-jacket",
        "stylish-crew-neck-sweatshirt",
        "stylish-high-neck-sweatshirt",
        "stylish-crew-neck-sweatshirt",
    ]
    media, _texts = build_layered_reel(
        item, knit_care_products[: len(item.beats)], OUT / item.slug, session
    )
    record(item, "reel", "catalog", media)

    tip = tips["one-jacket-three-looks"]
    item = pillars.utility_tip_item(tip=tip, plan=plan)
    jacket_look_products = [
        "stylish-cotton-varsity-jacket",
        "indian-cotton-panjabi",
        "stylish-high-neck-sweatshirt",
        "stylish-crew-neck-sweatshirt",
        "stylish-cotton-varsity-jacket",
        "stylish-high-neck-sweatshirt",
    ]
    media, _texts = build_layered_reel(
        item, jacket_look_products[: len(item.beats)], OUT / item.slug, session
    )
    record(item, "reel", "catalog", media)

    carousels = {c["id"]: c for c in load_json("utility_carousels.json")["carousels"]}
    for carousel_id in ("sweater-storage-five", "gift-five-questions"):
        spec = carousels[carousel_id]
        item = pillars.utility_carousel_item(carousel=spec, plan=plan)
        media, texts = build_tip_carousel(spec, OUT / item.slug)
        record(item, "carousel", "tips", media, texts)

    tip = tips["hand-foot-care-three"]
    item = pillars.utility_tip_item(tip=tip, plan=plan)
    media, texts = build_ig_story_utility(item, OUT / item.slug)
    record(item, "ig-story", "tips", media, texts)

    tip = tips["comforter-wash-three"]
    item = pillars.utility_tip_item(tip=tip, plan=plan)
    ig_dir = OUT / item.slug
    ig_photo = product_main_photo(by_id["5-pieces-comforter-set"], ig_dir, session)
    media, texts = build_ig_story_utility(item, ig_dir, photo=ig_photo)
    record(item, "ig-story", "catalog", media, texts)

    # ------------------------------------------------------------------ #
    # 3. PRODUCT pillar: 2 reels, 2 carousels, 2 IG Stories
    # ------------------------------------------------------------------ #
    for product_id in ("stylish-cotton-varsity-jacket", "5-pieces-comforter-set"):
        product = by_id[product_id]
        item = pillars.catalog_product_item(product=product, plan=plan)
        media, texts = build_product_reel(product, plan, OUT / item.slug, session)
        record(item, "reel", "catalog", media, texts)

    for product_id in ("grameen-check-tote-bag", "indian-cotton-panjabi"):
        product = by_id[product_id]
        item = pillars.catalog_product_item(product=product, plan=plan)
        media, texts = build_product_carousel(product, plan, OUT / item.slug, session)
        record(item, "carousel", "catalog", media, texts)

    for product_id in ("saree-gift-combo", "stylish-trendy-kids-hoodie-set-2"):
        product = by_id[product_id]
        item, media, texts = build_ig_story_product(product, plan, OUT / f"product-{product_id}", session)
        record(item, "ig-story", "catalog", media, texts)

    for extra in OUT.rglob("_*.html"):
        extra.unlink()

    write_readme(rows)
    write_gallery(rows, fresh_info)

    print("\n=== REVIEW SUMMARY ===")
    for row in rows:
        item = row["item"]
        status = "OK" if not row["problems"] else "; ".join(row["problems"])
        print(f"{row['slug']} [{row['kind']}, {item.pillar}] halal={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
