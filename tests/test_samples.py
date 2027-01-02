from __future__ import annotations

import json
from pathlib import Path

from src import catalog, freshness, halal, pillars

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    return json.loads((ROOT / "config" / name).read_text(encoding="utf-8"))


def _plan():
    return _load("content_plan.json")


def test_review_stories_are_all_fresh_against_published_history() -> None:
    stories = _load("story_fallbacks.json")["ideas"]
    used_ids, used_titles = freshness.load_used_story_keys(ROOT)
    assert len(stories) == 6
    assert len({story["id"] for story in stories}) == 6
    assert freshness.story_reuse_problems(stories, used_ids, used_titles) == []


def test_new_utility_tips_cover_reels_and_ig_stories_and_pass_halal() -> None:
    plan = _plan()
    tips = _load("utility_tips.json")["tips"]
    assert sum(1 for tip in tips if tip["format"] == "reel") == 2
    assert sum(1 for tip in tips if tip["format"] == "ig_story") == 2
    for tip in tips:
        item = pillars.utility_tip_item(tip=tip, plan=plan)
        assert item.pillar == "utility"
        assert pillars.problems_for(item) == []
        assert plan["store"]["url"] in item.caption
        assert plan["store"]["url"] in item.first_comment
        assert "#KhujeNao" in pillars.item_hashtags(item, plan, "facebook")
        assert "সেভ করে রাখুন" in item.caption
        assert len(item.beats) >= 4
        assert item.meta["steps"]
        blob = "\n".join(
            [item.caption, item.first_comment, *item.beats, *tip.get("hashtags", [])]
        )
        assert halal.text_problems(blob) == []


def test_new_utility_carousels_pass_halal_and_point_to_store() -> None:
    plan = _plan()
    carousels = {item["id"]: item for item in _load("utility_carousels.json")["carousels"]}
    for carousel_id in ("sweater-storage-five", "gift-five-questions"):
        carousel = carousels[carousel_id]
        item = pillars.utility_carousel_item(carousel=carousel, plan=plan)
        assert item.pillar == "utility"
        assert len(carousel["tips"]) == 5
        assert pillars.problems_for(item) == []
        assert plan["store"]["url"] in item.caption
        assert plan["store"]["url"] in item.first_comment
        assert "সেভ করে রাখুন" in item.caption
        assert "বন্ধুকে পাঠান" in item.caption


def test_product_reel_hooks_are_specific_to_the_product_and_hide_prices() -> None:
    plan = _plan()
    for product_id in ("stylish-cotton-varsity-jacket", "5-pieces-comforter-set"):
        product = catalog.product(product_id)
        scenes = pillars.product_reel_scenes(product, plan)
        assert scenes[0]["caption"] == product["reel_hook_bn"]
        assert scenes[0]["audio"] == product["reel_audio_bn"]
        assert scenes[-1]["style"] == "cta"
        blob = "\n".join(
            text
            for scene in scenes
            for text in (scene["caption"], scene["audio"], scene["kicker"], scene["badge"])
        )
        assert "৳" not in blob
        assert halal.text_problems(blob) == []


def test_story_content_plan_keeps_instagram_formats_limited() -> None:
    plan = _plan()
    assert "proof" not in plan["pillars"]
    assert plan["store"]["show_prices"] is False
    # Instagram gets only story, reel and carousel; no single-image feed post.
    formats = plan.get("formats") or {}
    for pillar, values in formats.items():
        if "instagram" in values:
            assert values["instagram"] in {"story", "reel", "carousel"}, pillar
