"""Build review samples using real khujenao.com products.

Nothing is published. Outputs land in out/review/<slug>/:
  caption-facebook.txt, caption-instagram.txt, first-comment.txt, beats.txt,
  reel.mp4 (story / utility / product reel) or card-01.png... (carousels),
  media/ (the photos used), meta.json

A README.md in out/review/ lists every sample and its caption.
Run:  python scripts/build_review.py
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

from src import carousel, catalog, pillars, photo_fetch, product_media, reels, tts  # noqa: E402
from src.config import load_brand  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOG = logging.getLogger("review")
OUT = ROOT / "out" / "review"
BRAND = None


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


def build_stock_reel(item: pillars.ContentItem, plan, out_dir: Path, session, day: date) -> dict:
    background = fetch_background(item.concept, out_dir / "media", session, day)
    voice = tts.synthesize(item.audio_text, out_dir / "voice.mp3")
    footer = "আপনার গল্পটা কমেন্টে লিখুন" if item.pillar == "story" else "কমেন্টে জানান"
    meta = reels.build_reel(
        out_dir / "reel.mp4",
        brand=BRAND,
        beats=list(item.beats),
        background=background,
        audio=voice,
        kicker=item.kicker_bn,
        footer_left=BRAND.name,
        footer_right=footer,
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


def _product_images(product, out_dir: Path, session) -> list[Path]:
    images: list[Path] = []
    for slug, _label, url in catalog.colour_images(product):
        images.append(
            catalog.fetch_image(
                url, out_dir / "media" / f"{product['id']}-{slug}.jpg", session=session
            )
        )
    return images


def build_product_carousel(product, item: pillars.ContentItem, plan, out_dir: Path, session) -> dict:
    images = _product_images(product, out_dir, session)
    specs = pillars.product_carousel_cards(product, item, plan)
    cards = [(headline, subline) for headline, subline, _ in specs]
    photos = [
        images[index] if (index is not None and index < len(images)) else None
        for _, _, index in specs
    ]
    paths = carousel.build_carousel(
        out_dir,
        brand=BRAND,
        cards=cards,
        photos=photos,
        photo_fit="contain",
        kicker=item.kicker_bn,
        label=item.label_bn,
        cta="ইনবক্স করুন",
        follow="khujenao.com",
    )
    return {
        "carousel": [str(path.relative_to(ROOT)) for path in paths],
        "cards": len(paths),
        "photos": [str(path.relative_to(ROOT)) for path in images],
    }


def build_product_reel(product, item: pillars.ContentItem, plan, out_dir: Path, session) -> dict:
    images = _product_images(product, out_dir, session)
    singles: dict[int, Path] = {}
    pairs: dict[tuple[int, int], Path] = {}

    def single(index: int) -> Path:
        if index not in singles:
            singles[index] = product_media.compose_product_canvas(
                out_dir / "media" / f"canvas-{index + 1}.jpg", [images[index]], brand=BRAND
            )
        return singles[index]

    def pair(first: int, second: int) -> Path:
        key = (first, second)
        if key not in pairs:
            pairs[key] = product_media.compose_product_canvas(
                out_dir / "media" / f"canvas-pair-{first + 1}-{second + 1}.jpg",
                [images[first], images[second]],
                brand=BRAND,
            )
        return pairs[key]

    last = len(images) - 1

    def background_for(beat_index: int) -> Path:
        # name -> first colour; story line -> first two colours; colour list ->
        # the remaining colours; call to action -> last colour; question -> last pair.
        if beat_index == 0:
            return single(0)
        if beat_index == 1:
            return pair(0, 1) if len(images) >= 2 else single(0)
        if beat_index == 2:
            if len(images) >= 4:
                return pair(2, 3)
            if len(images) == 3:
                return single(2)
            return pair(0, 1) if len(images) == 2 else single(0)
        if beat_index == 3:
            return single(last)
        if len(images) >= 2:
            return pair(last - 1, last)
        return single(0)

    beats = list(item.beats)
    canvases = [background_for(index) for index in range(len(beats))]
    voice = tts.synthesize(item.audio_text, out_dir / "voice.mp3")
    meta = reels.build_reel(
        out_dir / "reel.mp4",
        brand=BRAND,
        beats=beats,
        backgrounds=canvases,
        audio=voice,
        kicker=item.kicker_bn,
        footer_left=BRAND.name,
        footer_right="ইনবক্স করুন",
        light_scrim=True,
    )
    return {
        "reel": str(meta.path.relative_to(ROOT)),
        "width": meta.width,
        "height": meta.height,
        "duration": meta.duration,
        "bytes": meta.bytes,
        "audio": "voiceover only (no music)",
        "photos": [str(path.relative_to(ROOT)) for path in images],
        "canvases": [str(path.relative_to(ROOT)) for path in dict.fromkeys(canvases)],
    }


def build_proof_cards(item: pillars.ContentItem, plan, out_dir: Path) -> dict:
    quote = item.beats[0] if item.beats else item.title_bn
    attribution = item.beats[1] if len(item.beats) > 1 else ""
    cards = [
        (quote, attribution),
        ("কাস্টমারদের কথা", "আপনার অভিজ্ঞতাও কমেন্টে লিখুন।"),
        (pillars.order_cta(plan), "khujenao.com"),
    ]
    paths = carousel.build_carousel(
        out_dir,
        brand=BRAND,
        cards=cards,
        kicker=item.kicker_bn,
        label=item.label_bn,
        cta="ইনবক্স করুন",
        follow="কাস্টমার রিভিউ — নমুনা",
    )
    return {"carousel": [str(path.relative_to(ROOT)) for path in paths], "cards": len(paths)}


def write_readme(rows: list[dict]) -> None:
    lines = [
        "# Khuje Nao — review samples",
        "",
        "Nothing here is published. Each folder holds the captions, the first comment,",
        "the beats and the rendered media (reel.mp4 or card-01.png...).",
        "",
    ]
    for row in rows:
        item: pillars.ContentItem = row["item"]
        lines += [
            f"## {row['slug']}  ({row['kind']}, {item.pillar})",
            "",
            f"- halal: {'OK' if not row['problems'] else '; '.join(row['problems'])}",
            f"- files: {row['out_dir']}",
            "",
            "**Facebook caption**",
            "",
            "```",
            (row["out_dir"] / "caption-facebook.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
            "**Instagram caption**",
            "",
            "```",
            (row["out_dir"] / "caption-instagram.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
            "**First comment**",
            "",
            "```",
            (row["out_dir"] / "first-comment.txt").read_text(encoding="utf-8").strip(),
            "```",
            "",
        ]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    global BRAND
    BRAND = load_brand(ROOT / "config" / "brand.json")
    plan = load_json("content_plan.json")
    content = load_json("content.json")
    reviews = load_json("reviews.json")["reviews"]
    catalog_data = catalog.load()
    by_id = {product["id"]: product for product in catalog_data["products"]}
    day = date(2026, 12, 31)
    session = requests.Session()
    session.headers.setdefault("User-Agent", "KhujeNaoAutomation/1.0")

    jobs: list[tuple[pillars.ContentItem, str, str]] = []

    story = next(
        i for i in load_json("story_fallbacks.json")["ideas"] if i["id"] == "fallback-tea-stall-chair"
    )
    jobs.append(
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
            "stock",
        )
    )

    note = next(i for i in content["ideas"] if i["id"] == "three-layer-rule")
    jobs.append((pillars.utility_item(note=note, plan=plan), "reel", "stock"))

    for product_id in ("stylish-cotton-varsity-jacket", "stylish-trendy-kids-hoodie-set-2"):
        product = by_id[product_id]
        jobs.append(
            (
                pillars.catalog_product_item(product=product, plan=plan),
                "carousel",
                "catalog",
            )
        )

    reel_product = by_id["trendy-stylish-ladies-hoodie"]
    jobs.append(
        (
            pillars.catalog_product_item(product=reel_product, plan=plan),
            "reel",
            "catalog",
        )
    )

    jobs.append((pillars.proof_item(review=reviews[0], plan=plan), "carousel", "proof"))

    rows: list[dict] = []
    for item, kind, source in jobs:
        out_dir = OUT / item.slug
        write_item(item, plan, out_dir)
        problems = pillars.problems_for(item)
        if kind == "reel" and source == "stock":
            media = build_stock_reel(item, plan, out_dir, session, day)
        elif kind == "reel" and source == "catalog":
            media = build_product_reel(by_id[item.meta["product_id"]], item, plan, out_dir, session)
        elif kind == "carousel" and source == "catalog":
            media = build_product_carousel(
                by_id[item.meta["product_id"]], item, plan, out_dir, session
            )
        else:
            media = build_proof_cards(item, plan, out_dir)
        meta = {
            "pillar": item.pillar,
            "kind": kind,
            "source": source,
            "title": item.title_bn,
            "hashtags": {
                platform: list(pillars.plan_hashtags(plan, item.pillar, platform))
                for platform in ("facebook", "instagram")
            },
            "halal_problems": problems,
            "media": media,
        }
        (out_dir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        rows.append(
            {"slug": item.slug, "kind": kind, "item": item, "problems": problems, "out_dir": out_dir}
        )
        LOG.info("%s -> %s", item.slug, media)

    write_readme(rows)

    print("\n=== REVIEW SUMMARY ===")
    for row in rows:
        item = row["item"]
        status = "OK" if not row["problems"] else "; ".join(row["problems"])
        print(f"{row['slug']} [{row['kind']}, {item.pillar}] halal={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
