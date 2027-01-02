from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src import story_engine
from src.config import load_brand, load_catalog
from src.content import load_content
from src.main import _due_at_from_local
from src.validator import _bangla_words, errors, validate_draft
from src.writer import build_from_idea

ROOT = Path(__file__).resolve().parent.parent

WEEKDAYS = (
    "saturday",
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
)


def _topics():
    return story_engine.load_topics(ROOT / "config" / "story_topics.json")


def test_topics_cover_every_weekday_with_choices() -> None:
    topics = _topics()
    assert len(topics) >= 84
    per_weekday: dict[str, int] = {}
    for topic in topics:
        per_weekday[topic.weekday] = per_weekday.get(topic.weekday, 0) + 1
    for weekday in WEEKDAYS:
        assert per_weekday.get(weekday, 0) >= 12, weekday


def test_every_topic_has_a_unique_subtopic_within_its_weekday() -> None:
    seen: set[tuple[str, str]] = set()
    for topic in _topics():
        assert topic.subtopic, topic.id
        key = (topic.weekday, topic.subtopic)
        assert key not in seen, f"duplicate weekday+subtopic: {key}"
        seen.add(key)


def test_every_weekday_covers_all_four_seasons() -> None:
    topics = _topics()
    for weekday in WEEKDAYS:
        seasons = {season for topic in topics if topic.weekday == weekday for season in topic.seasons}
        for season in ("winter", "hemanta", "summer", "monsoon"):
            assert season in seasons, f"{weekday} has no {season} topic"


def test_topic_weather_tags_and_concepts_are_known() -> None:
    from src.idea import load_context

    cfg = load_context(ROOT / "config" / "context.json")
    concepts = set((cfg.get("photos") or {}).get("queries") or {})
    known_weather = {
        "fog", "mist", "morning", "rain", "wet", "damp", "storm", "sunny",
        "cloudy", "very-cold", "cold", "chilly", "cool", "mild", "warm", "humid",
    }
    known_seasons = set((cfg.get("seasons") or {}))
    for topic in _topics():
        for tag in topic.weather:
            assert tag in known_weather, f"{topic.id}: unknown weather tag {tag!r}"
        for season in topic.seasons:
            assert season in known_seasons, f"{topic.id}: unknown season {season!r}"
        assert topic.concept in concepts, f"{topic.id}: unknown concept {topic.concept!r}"


def test_topic_rotation_does_not_repeat_for_three_weeks() -> None:
    topics = _topics()
    history: list[dict[str, str]] = []
    day = date(2026, 11, 27)
    seen: list[str] = []
    for _ in range(21):
        topic = story_engine.choose_topic(
            topics, day, history=history, weather_tags=("fog", "cold"), season="winter"
        )
        seen.append(topic.id)
        history.append(
            {"date": day.isoformat(), "id": topic.id, "category": topic.category}
        )
        day += timedelta(days=1)
    assert len(set(seen)) == len(seen)


def test_a_full_cycle_uses_every_topic_once_and_keeps_the_weekday_theme() -> None:
    topics = _topics()
    history: list[dict[str, str]] = []
    day = date(2026, 11, 27)
    seen: list[str] = []
    for _ in range(len(topics)):
        topic = story_engine.choose_topic(
            topics, day, history=history, weather_tags=("fog", "cold"), season="winter"
        )
        assert topic.weekday == day.strftime("%A").lower(), topic.id
        seen.append(topic.id)
        history.append(
            {
                "date": day.isoformat(),
                "id": topic.id,
                "category": topic.category,
                "subtopic": topic.subtopic,
            }
        )
        day += timedelta(days=1)
    assert len(set(seen)) == len(seen) == len(topics)


def _fallback_ideas():
    content = load_content(ROOT / "config" / "content.json")
    return story_engine._fallback_ideas(
        content.ideas, ROOT / "config" / "story_fallbacks.json"
    )


def test_fallbacks_never_repeat_an_old_story() -> None:
    ideas = _fallback_ideas()
    assert len(ideas) == 6
    history: list[dict[str, str]] = []
    day = date(2026, 11, 27)
    picked: list[str] = []
    for _ in range(len(ideas)):
        idea = story_engine.choose_fallback(ideas, day, history)
        assert idea is not None
        picked.append(idea.id)
        history.append(
            {"date": day.isoformat(), "id": "story-topic", "fallback_id": idea.id, "title": idea.display_title}
        )
        day += timedelta(days=1)
    assert len(set(picked)) == len(picked) == len(ideas)
    assert story_engine.choose_fallback(ideas, day, history) is None


def test_fallbacks_exclude_a_title_recorded_without_fallback_id() -> None:
    ideas = _fallback_ideas()
    blocked = ideas[0]
    history = [
        {
            "date": "2026-12-01",
            "id": "some-topic",
            "title": blocked.display_title,
        }
    ]
    picked = story_engine.choose_fallback(ideas, date(2026, 12, 2), history)
    assert picked is not None and picked.id != blocked.id
    assert blocked.id not in {idea.id for idea in [picked]}


def test_fallbacks_prefer_the_matching_season() -> None:
    ideas = _fallback_ideas()
    winter = story_engine.choose_fallback(ideas, date(2026, 11, 27), [], "winter")
    assert winter is not None and "winter" in winter.seasons
    for season in ("hemanta", "summer", "monsoon"):
        idea = story_engine.choose_fallback(ideas, date(2026, 11, 27), [], season)
        assert idea is not None and idea.id in {item.id for item in ideas}


def test_story_hashtags_include_brand_and_avoid_old_winter_tags() -> None:
    brand = load_brand(ROOT / "config" / "brand.json")
    content = load_content(ROOT / "config" / "content.json")
    ideas = _fallback_ideas()
    draft = build_from_idea(ideas[0], brand, content, date(2026, 11, 27))
    lowered = {tag.lower() for tag in draft.hashtags}
    assert "#khujenao" in lowered
    assert not lowered & {"#winterstory", "#winterwear", "#wintermornings", "#winterstyle"}


def test_every_curated_fallback_validates_as_a_story() -> None:
    content = load_content(ROOT / "config" / "content.json")
    brand = load_brand(ROOT / "config" / "brand.json")
    catalog = load_catalog(ROOT / "config" / "products.json")
    ideas = story_engine._fallback_ideas(
        content.ideas, ROOT / "config" / "story_fallbacks.json"
    )
    assert len(ideas) >= 6
    for idea in ideas:
        draft = build_from_idea(idea, brand, content, date(2026, 11, 27))
        assert draft.format == "story", idea.id
        assert 180 <= len(_bangla_words(draft.caption)) <= 300, idea.id
        assert errors(validate_draft(draft, brand, catalog)) == [], idea.id


def test_offline_daily_story_uses_a_curated_fallback() -> None:
    content = load_content(ROOT / "config" / "content.json")
    brand = load_brand(ROOT / "config" / "brand.json")
    result = story_engine.build_daily_story(
        topics_path=ROOT / "config" / "story_topics.json",
        fallback_path=ROOT / "config" / "story_fallbacks.json",
        history_path=ROOT / "state" / "story_history.json",
        day=date(2026, 11, 30),
        brand=brand,
        content_stories=content.ideas,
        offline=True,
        api_key="",
    )
    assert result.source == "curated-story"
    assert result.idea.format == "story"
    assert result.idea.question_bn


def test_due_at_from_local_is_nine_am_dhaka(brand) -> None:
    when = _due_at_from_local(date(2030, 1, 15), "09:00", brand)
    assert when.endswith("T03:00:00Z")
    parsed = datetime.fromisoformat(when.replace("Z", "+00:00"))
    assert parsed.astimezone(timezone.utc).hour == 3
