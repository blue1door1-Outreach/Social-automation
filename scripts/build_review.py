"""Build one sample of every content pillar for review.

Outputs land in out/review/<slug>/:
  caption-facebook.txt, caption-instagram.txt, first-comment.txt, beats.txt,
  reel.mp4 (story / utility) or card-01.png... (product / proof), meta.json

Nothing is published. Run:  python scripts/build_review.py
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import date
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import carousel, halal, photo_fetch, pillars, reels, tts  # noqa: E402
from src.config import load_brand  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOG = logging.getLogger("review")
OUT = ROOT / "out" / "review"


def load_json(name: str):
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def fallback_background(path: Path) -> Path:
    width, height = 1080, 1920
    image = Image.new("RGB", (width, height))
    top = (89, 78, 56)
    bottom = (227, 202, 165)
    pixels = image.load()
    for y in range(height):
        t = y / (height - 1)
        colour = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(width):
            pixels[x, y] = colour
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="JPEG", quality=88)
    return path


def fetch_background(
    concept: str, dest: Path, session: requests.Session, day: date, *, allow_fallback: bool = True
) -> Path:
    context = load_json("context.json")
    photos = dict(context["photos"])
    if not allow_fallback:
        photos.pop("fallback_concepts", None)
    dest.mkdir(parents=True, exist_ok=True)
    photo = photo_fetch.fetch(
        concept, photos["queries"], dest, day, cfg=photos, session=session, timeout=20
    )
    if photo is not None:
        return photo.path
    LOG.warning("no stock photo for %s; using a brand gradient", concept)
    return fallback_background(dest / "fallback.jpg")


def write_item(item: pillars.ContentItem, plan, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for platform in ("facebook", "instagram"):
        tags = pillars.plan_hashtags(plan, item.pillar, platform)
        text = item.caption + ("\n\n" + " ".join(tags) if tags else "")
        (out_dir / f"caption-{platform}.txt").write_text(text.strip() + "\n", encoding="utf-8")
    (out_dir / "first-comment.txt").write_text(item.first_comment.strip() + "\n", encoding="utf-8")
    (out_dir / "beats.txt").write_text("\n".join(item.beats) + "\n", encoding="utf-8")


def build_reel_item(item: pillars.ContentItem, plan, out_dir: Path, session, day: date) -> dict:
    background = fetch_background(item.concept, out_dir / "media", session, day)
    voice = tts.synthesize(item.audio_text, out_dir / "voice.mp3")
    meta = reels.build_reel(
        out_dir / "reel.mp4",
        brand=BRAND,
        beats=list(item.beats),
        background=background,
        audio=voice,
        kicker=item.kicker_bn,
        footer_left=BRAND.name,
        footer_right="আপনার গল্পটা কমেন্টে লিখুন",
    )
    return {
        "reel": str(meta.path.relative_to(ROOT)),
        "width": meta.width,
        "height": meta.height,
        "duration": meta.duration,
        "bytes": meta.bytes,
        "audio": "voiceover only (no music)",
        "background": str(background.relative_to(ROOT)),
    }


def build_carousel_item(item: pillars.ContentItem, plan, out_dir: Path, session, day: date) -> dict:
    background = fetch_background(
        item.concept, out_dir / "media", session, day, allow_fallback=False
    )
    cards = [(beat, "") for beat in item.beats]
    if item.pillar == "product":
        cards.append((item.title_bn, pillars.order_cta(plan)))
    paths = carousel.build_carousel(
        out_dir,
        brand=BRAND,
        cards=cards,
        kicker=item.kicker_bn,
        label=item.label_bn,
        cta=pillars.order_cta(plan),
        follow="আরও গল্পের জন্য ফলো করুন।",
        photo=background,
    )
    return {
        "carousel": [str(path.relative_to(ROOT)) for path in paths],
        "cards": len(paths),
        "background": str(background.relative_to(ROOT)),
    }


def main() -> int:
    global BRAND
    BRAND = load_brand(ROOT / "config" / "brand.json")
    plan = load_json("content_plan.json")
    content = load_json("content.json")
    products = load_json("products.json")
    store_products = {p["id"]: p for p in load_json("store_products.json")["products"]}
    reviews = load_json("reviews.json")["reviews"]
    day = date(2026, 12, 31)
    session = requests.Session()
    session.headers.setdefault("User-Agent", "KhujeNaoAutomation/1.0")

    items: list[tuple[pillars.ContentItem, str]] = []

    story = next(i for i in load_json("story_fallbacks.json")["ideas"] if i["id"] == "fallback-tea-stall-chair")
    items.append(
        (
            pillars.story_item(
                day=day.isoformat(),
                title=story["title_bn"],
                hook=story["hook_bn"],
                story=story["story_bn"],
                question=story["question_bn"],
                plan=plan,
                topic_tags=story.get("hashtags") or (),
                concept=story.get("concept") or "comfort",
            ),
            "reel",
        )
    )

    note = next(i for i in content["ideas"] if i["id"] == "three-layer-rule")
    items.append((pillars.utility_item(note=note, plan=plan), "reel"))

    product = next(p for p in products["products"] if p["id"] == "sweater")
    items.append(
        (pillars.product_item(product=product, store_product=store_products["sweater"], plan=plan), "carousel")
    )

    items.append((pillars.proof_item(review=reviews[0], plan=plan), "carousel"))

    summary = []
    for item, kind in items:
        out_dir = OUT / item.slug
        write_item(item, plan, out_dir)
        problems = pillars.problems_for(item)
        media = (
            build_reel_item(item, plan, out_dir, session, day)
            if kind == "reel"
            else build_carousel_item(item, plan, out_dir, session, day)
        )
        meta = {
            "pillar": item.pillar,
            "kind": kind,
            "title": item.title_bn,
            "hashtags": {p: list(pillars.plan_hashtags(plan, item.pillar, p)) for p in ("facebook", "instagram")},
            "halal_problems": problems,
            "media": media,
        }
        (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary.append((item.slug, kind, problems, media))
        LOG.info("%s -> %s", item.slug, media)

    print("\n=== REVIEW SUMMARY ===")
    for slug, kind, problems, media in summary:
        print(f"{slug} [{kind}] halal={'OK' if not problems else problems}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
