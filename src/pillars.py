"""Content pillars: story, utility, product, proof.

Each builder returns a :class:`ContentItem` with everything a platform needs:
the caption (without hashtags), the platform hashtags, a first comment, and the
short beats used for reels and carousels. Every item is checked by
:mod:`src.halal` before it can leave the preview stage.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import catalog, halal

ROOT = Path(__file__).resolve().parent.parent


def bangla_number(value: int | str) -> str:
    """Write 750 as ৭৫০ for Bangla captions and cards."""
    return str(value).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def delivery_line(plan: Mapping[str, Any]) -> str:
    store = plan.get("store") or {}
    inside = store.get("delivery_inside_dhaka_bdt")
    outside = store.get("delivery_outside_dhaka_bdt")
    parts: list[str] = []
    if inside is not None:
        parts.append(f"ঢাকার ভিতরে ডেলিভারি {bangla_number(inside)}৳")
    if outside is not None:
        parts.append(f"ঢাকার বাইরে {bangla_number(outside)}৳")
    return ", ".join(parts)


@dataclass(frozen=True)
class ContentItem:
    pillar: str
    slug: str
    title_bn: str
    caption: str
    hashtags: tuple[str, ...]
    first_comment: str
    beats: tuple[str, ...]
    audio_text: str
    kicker_bn: str
    label_bn: str
    concept: str
    background: Path | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def _clip(text: str, limit: int = 92) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip("।,;:") + "…"


def _first_sentence(text: str) -> str:
    parts = re.split(r"(?<=[।.!?])\s+", text.strip())
    return parts[0] if parts else text.strip()


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[।.!?])\s+", text.strip()) if part.strip()]


def _dedupe(tags: Sequence[str], limit: int = 10) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for tag in tags:
        tag = str(tag).strip()
        if not tag or tag.lower() in seen:
            continue
        seen.add(tag.lower())
        out.append(tag)
        if len(out) >= limit:
            break
    return tuple(out)


def plan_hashtags(plan: Mapping[str, Any], pillar: str, platform: str, extra: Sequence[str] = ()) -> tuple[str, ...]:
    groups = (plan.get("hashtags") or {}).get(pillar) or {}
    base = list(groups.get(platform) or ())
    return _dedupe([*base, *extra])


def store_line(plan: Mapping[str, Any]) -> str:
    return str((plan.get("store") or {}).get("brand_line_bn") or "").strip()


def order_cta(plan: Mapping[str, Any]) -> str:
    return str((plan.get("store") or {}).get("order_cta_bn") or "অর্ডার করতে ইনবক্স করুন").strip()


def pillar_labels(plan: Mapping[str, Any], pillar: str) -> tuple[str, str]:
    spec = (plan.get("pillars") or {}).get(pillar) or {}
    return str(spec.get("kicker_bn") or "").strip(), str(spec.get("label_bn") or "").strip()


# --------------------------------------------------------------------------- #
# Story
# --------------------------------------------------------------------------- #


def story_beats(title: str, story: str, question: str) -> tuple[str, ...]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", story.strip()) if part.strip()]
    beats = [_clip(title, 64)]
    if paragraphs:
        beats.append(_clip(_first_sentence(paragraphs[0]), 68))
        if len(paragraphs) > 2:
            beats.append(_clip(_first_sentence(paragraphs[len(paragraphs) // 2]), 68))
    if question:
        beats.append(_clip(question, 68))
    return tuple(dict.fromkeys(beats))


def story_item(
    *,
    day: str,
    title: str,
    hook: str,
    story: str,
    question: str,
    plan: Mapping[str, Any],
    topic_tags: Sequence[str] = (),
    concept: str = "comfort",
) -> ContentItem:
    kicker, label = pillar_labels(plan, "story")
    caption = "\n\n".join(
        part
        for part in (title, hook, story, question, store_line(plan))
        if part and part.strip()
    )
    beats = story_beats(title, story, question)
    return ContentItem(
        pillar="story",
        slug=f"story-{day}",
        title_bn=title,
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "story", "facebook", topic_tags),
        first_comment=question.strip(),
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept=concept,
    )


# --------------------------------------------------------------------------- #
# Utility
# --------------------------------------------------------------------------- #

_UTILITY_QUESTIONS = (
    "আপনার ঘরে শীতের জন্য কোন প্রস্তুতিটা সবচেয়ে কাজে লাগে?",
    "আপনার শীতের সকালে কোন জিনিসটা সবচেয়ে আরাম দেয়?",
    "এই টিপসটা আপনার কাজে লাগলে কমেন্টে জানান।",
    "আপনার নিজের কোনো শীতের টিপস আছে?",
)


def utility_item(*, note: Mapping[str, Any], plan: Mapping[str, Any]) -> ContentItem:
    kicker, label = pillar_labels(plan, "utility")
    note_id = str(note.get("id") or "utility")
    hook = str(note.get("hook_bn") or note.get("title_bn") or note.get("title") or "").strip()
    body = str(note.get("body_bn") or note.get("body") or "").strip()
    tip = str(note.get("note_bn") or note.get("note") or "").strip()
    index = int(hashlib.sha256(note_id.encode("utf-8")).hexdigest()[:8], 16) % len(_UTILITY_QUESTIONS)
    question = _UTILITY_QUESTIONS[index]
    caption = "\n\n".join(
        part for part in (hook, body, tip, question, store_line(plan)) if part and part.strip()
    )
    beats = tuple(
        dict.fromkeys(
            beat
            for beat in (
                _clip(hook, 62),
                _clip(body, 70),
                _clip(tip, 62),
                _clip(question, 62),
            )
            if beat
        )
    )
    return ContentItem(
        pillar="utility",
        slug=f"utility-{note_id}",
        title_bn=_clip(hook, 60),
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "utility", "facebook"),
        first_comment=question,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept=str(note.get("concept") or "comfort"),
        meta={"note_id": note_id},
    )


# --------------------------------------------------------------------------- #
# Product
# --------------------------------------------------------------------------- #


def product_item(
    *,
    product: Mapping[str, Any],
    store_product: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> ContentItem:
    kicker, label = pillar_labels(plan, "product")
    name_bn = str(store_product.get("name_bn") or product.get("name") or "").strip()
    line_bn = str(store_product.get("line_bn") or "").strip()
    cta = order_cta(plan)
    question = "শীতে আপনার জন্য কোনটা সবচেয়ে দরকারি?"
    caption = "\n\n".join(
        part
        for part in (
            f"নতুন এসেছে — {name_bn}" if name_bn else "",
            line_bn,
            cta,
            question,
            store_line(plan),
        )
        if part and part.strip()
    )
    beats = tuple(
        dict.fromkeys(
            beat
            for beat in (
                _clip(name_bn, 52),
                _clip(line_bn, 66),
                _clip(cta, 48),
                _clip(question, 56),
            )
            if beat
        )
    )
    return ContentItem(
        pillar="product",
        slug=f"product-{product.get('id') or 'item'}",
        title_bn=name_bn,
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "product", "facebook"),
        first_comment=question,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept=str(store_product.get("concept") or product.get("category") or "knit"),
        meta={"product_id": product.get("id"), "name_bn": name_bn},
    )


# --------------------------------------------------------------------------- #
# Product (real khujenao.com catalogue)
# --------------------------------------------------------------------------- #


def catalog_product_item(
    *,
    product: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> ContentItem:
    """Build a product post from a ``config/catalog.json`` entry.

    Prices and delivery charges are only written when ``store.show_prices`` is
    on and the numbers are real, so the caption never makes an unverified claim.
    """
    kicker, label = pillar_labels(plan, "product")
    name = str(product.get("name_bn") or product.get("name_en") or "").strip()
    line = str(product.get("line_bn") or "").strip()
    url = str(product.get("url") or "").strip()
    colours = catalog.colour_images(product)
    labels = [colour_label for _, colour_label, _ in colours if colour_label]
    show_price = bool((plan.get("store") or {}).get("show_prices", False))
    price = product.get("price_bdt")
    cta = order_cta(plan)
    question = "শীতে আপনার জন্য কোন রঙটা সবচেয়ে ভালো লাগবে?"
    colour_line = ("রঙ: " + ", ".join(labels)) if labels else ""
    price_line = f"দাম: ৳{bangla_number(price)}" if (show_price and price is not None) else ""
    delivery = delivery_line(plan)
    facts = "\n".join(part for part in (colour_line, price_line, delivery) if part)
    order_line = f"{cta}, অথবা ওয়েবসাইটে অর্ডার করুন: {url}" if url else cta
    caption = "\n\n".join(
        part
        for part in (
            f"শীতের গরম কাপড় — {name}" if name else "",
            line,
            facts,
            order_line,
            question,
            store_line(plan),
        )
        if part and part.strip()
    )
    beats = tuple(
        dict.fromkeys(
            beat
            for beat in (
                _clip(name, 40),
                _clip(line, 62),
                _clip(colour_line, 64),
                _clip(cta, 40),
                _clip(question, 54),
            )
            if beat
        )
    )
    first_comment = (
        f"প্রোডাক্ট লিংক: {url}\nসাইজ ও অর্ডার নিয়ে জানতে ইনবক্স করুন।" if url else cta
    )
    return ContentItem(
        pillar="product",
        slug=f"product-{product.get('id') or 'item'}",
        title_bn=name,
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "product", "facebook"),
        first_comment=first_comment,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept=str(product.get("concept") or "hoodie"),
        meta={
            "product_id": product.get("id"),
            "name_bn": name,
            "url": url,
            "price_bdt": price,
            "colours": labels,
            "images": [image for _, _, image in colours],
        },
    )


def product_carousel_cards(
    product: Mapping[str, Any],
    item: ContentItem,
    plan: Mapping[str, Any],
) -> list[tuple[str, str, int | None]]:
    """Return (headline, subline, colour_index) for a product carousel.

    ``colour_index`` is the position in the product's people-free colour list,
    or ``None`` for a text-only card (the call to action).
    """
    labels = [colour_label for _, colour_label, _ in catalog.colour_images(product) if colour_label]
    show_price = bool((plan.get("store") or {}).get("show_prices", False))
    price = product.get("price_bdt")
    delivery = delivery_line(plan)
    material = str(product.get("material_bn") or "").strip()
    detail_bits: list[str] = []
    if show_price and price is not None:
        detail_bits.append(f"দাম ৳{bangla_number(price)}")
    if delivery:
        detail_bits.append(delivery)
    detail_sub = ("। ".join(detail_bits) + "।") if detail_bits else ""
    if len(labels) > 2:
        detail_photo: int | None = 2
    elif len(labels) == 2:
        detail_photo = 1
    else:
        detail_photo = 0

    cards: list[tuple[str, str, int | None]] = [
        (item.title_bn, str(product.get("line_bn") or "").strip(), 0)
    ]
    if len(labels) > 1:
        cards.append(("রঙ বেছে নিন", " · ".join(labels), 1))
    cards.append((material or "শীতের আরাম", detail_sub, detail_photo))
    cards.append((order_cta(plan), "প্রোডাক্ট লিংক প্রথম কমেন্টে দেওয়া আছে।", None))
    return cards


# --------------------------------------------------------------------------- #
# Proof (customer review)
# --------------------------------------------------------------------------- #


def proof_item(*, review: Mapping[str, Any], plan: Mapping[str, Any]) -> ContentItem:
    kicker, label = pillar_labels(plan, "proof")
    text = str(review.get("text_bn") or "").strip()
    name = str(review.get("name_bn") or "").strip()
    place = str(review.get("place_bn") or "").strip()
    cta = order_cta(plan)
    question = "আপনার অভিজ্ঞতাও কমেন্টে লিখুন।"
    attribution = "— " + ", ".join(part for part in (name, place) if part) if (name or place) else ""
    caption = "\n\n".join(
        part
        for part in (
            "কাস্টমারদের কথা",
            f"“{text}”" if text else "",
            attribution,
            cta,
            question,
            store_line(plan),
        )
        if part and part.strip()
    )
    beats = tuple(
        dict.fromkeys(
            beat
            for beat in (
                _clip(_first_sentence(text), 70),
                _clip(attribution, 52),
                _clip(cta, 48),
                _clip(question, 56),
            )
            if beat
        )
    )
    return ContentItem(
        pillar="proof",
        slug=f"proof-{review.get('id') or 'review'}",
        title_bn="কাস্টমারদের কথা",
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "proof", "facebook"),
        first_comment=question,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept="comfort",
        meta={"review_id": review.get("id"), "sample": bool(review.get("sample"))},
    )


def problems_for(item: ContentItem, cfg: halal.HalalConfig | None = None) -> list[str]:
    """Halal problems in the caption, hashtags, comment and beats."""
    cfg = cfg or halal.load()
    blob = "\n".join([item.title_bn, item.caption, item.first_comment, *item.beats, " ".join(item.hashtags)])
    return halal.text_problems(blob, cfg)
