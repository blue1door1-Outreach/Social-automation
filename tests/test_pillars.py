from __future__ import annotations

import json
from pathlib import Path

from src import pillars

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def _plan():
    return _load("content_plan.json")


def test_story_item_has_caption_beats_and_no_halal_problems() -> None:
    story = _load("story_fallbacks.json")["ideas"][0]
    item = pillars.story_item(
        day="2026-12-31",
        title=story["title_bn"],
        hook=story["hook_bn"],
        story=story["story_bn"],
        question=story["question_bn"],
        plan=_plan(),
        topic_tags=story.get("hashtags") or (),
        concept="comfort",
    )
    assert item.pillar == "story"
    assert item.caption.startswith(story["title_bn"])
    assert story["question_bn"] in item.caption
    assert "Khuje Nao" in item.caption
    assert "https://www.khujenao.com" in item.caption
    assert 2 <= len(item.beats) <= 4
    assert item.first_comment == story["question_bn"]
    assert pillars.problems_for(item) == []


def test_utility_item_uses_the_note_library() -> None:
    note = next(i for i in _load("content.json")["ideas"] if i["id"] == "three-layer-rule")
    item = pillars.utility_item(note=note, plan=_plan())
    assert item.pillar == "utility"
    assert note["body_bn"] in item.caption
    assert "Khuje Nao" in item.caption
    assert item.caption.rstrip().endswith("https://www.khujenao.com")
    assert item.beats
    assert all(beat and not beat.endswith("…") for beat in item.beats)
    assert any("বেস স্তর" in beat for beat in item.beats)
    assert pillars.problems_for(item) == []


def test_product_item_is_store_friendly() -> None:
    product = next(p for p in _load("products.json")["products"] if p["id"] == "sweater")
    store = next(p for p in _load("store_products.json")["products"] if p["id"] == "sweater")
    item = pillars.product_item(product=product, store_product=store, plan=_plan())
    assert item.pillar == "product"
    assert "সোয়েটার" in item.caption
    assert "ইনবক্স" in item.caption
    assert item.title_bn == "সোয়েটার"
    assert pillars.problems_for(item) == []


def test_utility_carousel_item_lists_tips_and_has_no_halal_problems() -> None:
    carousel = _load("utility_carousels.json")["carousels"][0]
    item = pillars.utility_carousel_item(carousel=carousel, plan=_plan())
    assert item.pillar == "utility"
    assert item.slug == f"utility-{carousel['id']}"
    assert carousel["hook"].replace("\n", " ") in item.caption
    for tip in carousel["tips"]:
        assert tip["title"] in item.caption
    assert "সেভ করে রাখুন" in item.caption
    assert pillars.problems_for(item) == []


def test_content_plan_has_no_proof_pillar() -> None:
    plan = _plan()
    assert "proof" not in plan["pillars"]
    assert "proof" not in plan["formats"]
    assert "proof" not in plan["hashtags"]
    assert "proof" not in plan["weekly"].values()


def test_hashtags_are_deduped_and_capped() -> None:
    plan = _plan()
    tags = pillars.plan_hashtags(
        plan,
        "story",
        "instagram",
        ("#KhujeNao", "#BanglaStory", "#WinterStory", "#ExtraOne"),
    )
    assert len(tags) == len(set(tag.lower() for tag in tags))
    assert len(tags) <= 10
    assert "#KhujeNao" in tags
    assert "#ExtraOne" in tags
