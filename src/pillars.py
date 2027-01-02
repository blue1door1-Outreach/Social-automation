"""Content pillars: story, utility, product.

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
    extra_tags: tuple[str, ...] = ()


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


def item_hashtags(item: ContentItem, plan: Mapping[str, Any], platform: str) -> tuple[str, ...]:
    """Plan hashtags for a platform plus any product/topic-specific tags."""
    return plan_hashtags(plan, item.pillar, platform, item.extra_tags)


def store_line(plan: Mapping[str, Any]) -> str:
    """Brand sign-off with the store link, kept short and ad-free."""
    store = plan.get("store") or {}
    line = str(store.get("brand_line_bn") or "").strip()
    url = str(store.get("url") or "").strip()
    if line and url and url not in line:
        return f"{line}\n{url}"
    return line or url


def order_cta(plan: Mapping[str, Any]) -> str:
    return str((plan.get("store") or {}).get("order_cta_bn") or "অর্ডার করতে ইনবক্স করুন").strip()


def store_url(plan: Mapping[str, Any]) -> str:
    return str((plan.get("store") or {}).get("url") or "https://www.khujenao.com").strip().rstrip("/")


def pillar_labels(plan: Mapping[str, Any], pillar: str) -> tuple[str, str]:
    spec = (plan.get("pillars") or {}).get(pillar) or {}
    return str(spec.get("kicker_bn") or "").strip(), str(spec.get("label_bn") or "").strip()


# --------------------------------------------------------------------------- #
# Story
# --------------------------------------------------------------------------- #


def story_beats(title: str, story: str, question: str) -> tuple[str, ...]:
    """Complete sentences for reel scenes, never cut off with an ellipsis."""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", story.strip()) if part.strip()]
    beats = [" ".join(title.split())]
    if paragraphs:
        first = _first_sentence(paragraphs[0])
        if first:
            beats.append(first)
        if len(paragraphs) > 2:
            middle = _first_sentence(paragraphs[len(paragraphs) // 2])
            if middle:
                beats.append(middle)
    if question.strip():
        beats.append(" ".join(question.split()))
    return tuple(dict.fromkeys(beat for beat in beats if beat))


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
    slug: str | None = None,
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
        slug=slug or f"story-{day}",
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
    body_sentences = _sentences(body)
    beats = tuple(
        dict.fromkeys(
            beat
            for beat in (
                " ".join(hook.split()) if hook else "",
                *(sentence for sentence in body_sentences[:2]),
                " ".join(tip.split()) if tip else "",
                " ".join(question.split()) if question else "",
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


def utility_carousel_item(*, carousel: Mapping[str, Any], plan: Mapping[str, Any]) -> ContentItem:
    """Build the caption/comment item for a standard tip carousel."""
    kicker, label = pillar_labels(plan, "utility")
    carousel_id = str(carousel.get("id") or "tips")
    hook = " ".join(str(carousel.get("hook") or carousel.get("kicker") or "শীতের টিপস").split())
    intro = str(carousel.get("intro") or "").strip()
    tips = list(carousel.get("tips") or ())
    titles = [str(tip.get("title") or "").strip() for tip in tips if str(tip.get("title") or "").strip()]
    question = str(
        carousel.get("question") or "শীতে আপনার জন্য কোন জিনিসটা সবচেয়ে বেশি কাজে লাগে?"
    ).strip()
    numbered = "\n".join(
        f"{bangla_number(index)}. {title}" for index, title in enumerate(titles, start=1)
    )
    share = "দরকার হলে বন্ধুকে পাঠান।"
    caption = "\n\n".join(
        part
        for part in (
            hook,
            intro,
            numbered,
            "সেভ করে রাখুন, পরে কাজে লাগবে।",
            share,
            question,
            store_line(plan),
        )
        if part and part.strip()
    )
    beats = tuple(dict.fromkeys(beat for beat in (hook, *titles) if beat))
    label_category = str(carousel.get("kicker") or label).strip()
    first_comment = (
        f"{question}\n\n{label_category} নিয়ে আরও দেখুন: {store_url(plan)}"
        if question
        else f"আরও দেখুন: {store_url(plan)}"
    )
    extra_tags = tuple(str(tag) for tag in (carousel.get("hashtags") or ()) if str(tag).strip())
    return ContentItem(
        pillar="utility",
        slug=f"utility-{carousel_id}",
        title_bn=_clip(hook, 60),
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "utility", "facebook", extra_tags),
        first_comment=first_comment,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=kicker,
        label_bn=label,
        concept=str(carousel.get("concept") or "wardrobe"),
        meta={"carousel_id": carousel_id},
        extra_tags=extra_tags,
    )


def utility_tip_item(*, tip: Mapping[str, Any], plan: Mapping[str, Any]) -> ContentItem:
    """Build a value-first utility reel or 9:16 Instagram Story item.

    ``steps`` are short practical tips. Reels use their titles as voiceover
    scenes; Instagram Stories show the title + body on the vertical card.
    """
    kicker, label = pillar_labels(plan, "utility")
    tip_id = str(tip.get("id") or "tip")
    hook = " ".join(str(tip.get("hook_bn") or "").split())
    intro = str(tip.get("intro_bn") or "").strip()
    steps = list(tip.get("steps") or ())
    titles = [
        " ".join(str(step.get("title_bn") if isinstance(step, Mapping) else step).split())
        for step in steps
    ]
    titles = [title for title in titles if title]
    question = " ".join(str(tip.get("question_bn") or "").split())
    save = " ".join(str(tip.get("save_bn") or "সেভ করে রাখুন, পরে কাজে লাগবে।").split())
    share = " ".join(str(tip.get("share_bn") or "").split())
    numbered = "\n".join(
        f"{bangla_number(index)}. {title}" for index, title in enumerate(titles, start=1)
    )
    caption = "\n\n".join(
        part
        for part in (
            hook,
            intro,
            numbered,
            save,
            share,
            question,
            store_line(plan),
        )
        if part and part.strip()
    )
    kind = str(tip.get("format") or "reel").strip().lower()
    if kind == "reel":
        beats = tuple(dict.fromkeys(beat for beat in (hook, *titles, save) if beat))
    else:
        beats = tuple(dict.fromkeys(beat for beat in (hook, *titles) if beat))
    category = " ".join(str(tip.get("category_bn") or "").strip().split())
    first_comment = (
        f"{question}\n\n{category} দেখুন: {store_url(plan)}"
        if question and category
        else question or f"আরও দেখুন: {store_url(plan)}"
    )
    extra_tags = tuple(str(tag) for tag in (tip.get("hashtags") or ()) if str(tag).strip())
    return ContentItem(
        pillar="utility",
        slug=f"utility-{tip_id}",
        title_bn=_clip(hook, 60),
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "utility", "facebook", extra_tags),
        first_comment=first_comment,
        beats=beats,
        audio_text=" ".join(beats),
        kicker_bn=str(tip.get("kicker_bn") or kicker).strip(),
        label_bn=label,
        concept=str(tip.get("concept") or "comfort"),
        meta={
            "tip_id": tip_id,
            "format": kind,
            "hook_bn": hook,
            "intro_bn": intro,
            "steps": [dict(step) if isinstance(step, Mapping) else {"title_bn": str(step)} for step in steps],
            "question_bn": question,
            "save_bn": save,
            "category_bn": category,
            "hashtags": list(extra_tags),
        },
        extra_tags=extra_tags,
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

    Prices and delivery charges stay off the post by default. The caption gives
    the product page link for details and a soft inbox CTA for ordering. Prices
    are only written when ``store.show_prices`` is explicitly turned on and the
    numbers are real, so the caption never makes an unverified claim.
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
    collection = str(product.get("collection_bn") or "শীতের গরম কাপড়").strip()
    kicker = str(product.get("kicker_bn") or kicker).strip()
    question = str(
        product.get("question_bn") or "আপনার জন্য কোন রঙটা সবচেয়ে ভালো লাগবে?"
    ).strip()
    colour_line = ("রঙ: " + ", ".join(labels)) if labels else ""
    price_line = f"দাম: ৳{bangla_number(price)}" if (show_price and price is not None) else ""
    delivery = delivery_line(plan) if show_price else ""
    facts = "\n".join(part for part in (colour_line, price_line, delivery) if part)
    order_line = (
        f"{cta}\nবিস্তারিত দেখুন: {url}" if url else cta
    )
    caption = "\n\n".join(
        part
        for part in (
            f"{collection} — {name}" if name else "",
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
    extra_tags = tuple(str(tag) for tag in (product.get("hashtags") or ()) if str(tag).strip())
    return ContentItem(
        pillar="product",
        slug=f"product-{product.get('id') or 'item'}",
        title_bn=name,
        caption=caption.strip(),
        hashtags=plan_hashtags(plan, "product", "facebook", extra_tags),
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
        extra_tags=extra_tags,
    )


def product_reel_scenes(
    product: Mapping[str, Any],
    plan: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return short, punchy reel scenes for one real catalogue product.

    The sequence follows what product reels usually do: a benefit hook, one
    scene per available colour, the price (when prices are enabled), and a
    clear inbox call to action. ``colour`` is the index into the product's
    people-free colour list, so the renderer knows which photo goes with each
    scene.
    """
    kicker, _ = pillar_labels(plan, "product")
    name = str(product.get("name_bn") or product.get("name_en") or "").strip()
    line = str(product.get("line_bn") or "").strip()
    colours = catalog.colour_images(product)
    labels = [label for _, label, _ in colours if label]
    store = plan.get("store") or {}
    show_price = bool(store.get("show_prices", False))
    price = product.get("price_bdt")
    cta = order_cta(plan)
    motions = ("in", "out", "left", "right")
    last_colour = max(len(labels) - 1, 0)
    hook_bn = str(product.get("reel_hook_bn") or "").strip()
    hook_audio = str(product.get("reel_audio_bn") or "").strip()
    hook_caption = hook_bn or (f"শীতের আরামদায়ক\n**{name}**" if name else "শীতের আরামদায়ক")

    scenes: list[dict[str, Any]] = [
        {
            "caption": hook_caption,
            "kicker": kicker,
            "badge": "",
            "style": "hook",
            "audio": hook_audio or f"শীতের আরামদায়ক {name}।",
            "motion": "in",
            "colour": 0,
        }
    ]
    for index, label in enumerate(labels):
        scenes.append(
            {
                "caption": f"রঙ: **{label}**",
                "kicker": name,
                "badge": f"{bangla_number(index + 1)}/{bangla_number(len(labels))}",
                "style": "caption",
                "audio": f"{label} রঙে পাওয়া যাচ্ছে।",
                "motion": motions[(index + 1) % len(motions)],
                "colour": index,
            }
        )
    if show_price and price is not None:
        scenes.append(
            {
                "caption": f"দাম মাত্র\n**৳{bangla_number(price)}**",
                "kicker": name,
                "badge": "",
                "style": "caption",
                "audio": f"দাম মাত্র {bangla_number(price)} টাকা।",
                "motion": "out",
                "colour": last_colour,
            }
        )
    scenes.append(
        {
            "caption": "অর্ডার করতে\n**ইনবক্স করুন**",
            "kicker": "khujenao.com",
            "badge": "",
            "style": "cta",
            "audio": cta if cta.endswith(("।", "!", "?")) else f"{cta}।",
            "motion": "in",
            "colour": last_colour,
        }
    )
    return scenes


def problems_for(item: ContentItem, cfg: halal.HalalConfig | None = None) -> list[str]:
    """Halal problems in the caption, hashtags, comment and beats."""
    cfg = cfg or halal.load()
    stack = [item.title_bn, item.caption, item.first_comment, *item.beats]
    stack.append(" ".join(item.hashtags))
    if item.extra_tags:
        stack.append(" ".join(item.extra_tags))
    blob = "\n".join(stack)
    return halal.text_problems(blob, cfg)
