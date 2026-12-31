"""Publish a ContentItem to Buffer (Facebook + Instagram).

Per-platform schedule times come from ``config/content_plan.json`` (FB 09:00,
IG 20:30 by default). Reels are uploaded to Buffer's media service first;
carousels pass several image URLs; a card passes one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .buffer_client import BufferClient, BufferError, BufferUncertain
from .config import Brand
from .pillars import ContentItem, plan_hashtags

CHANNEL_ENV = {"facebook": "BUFFER_CHANNEL_FB", "instagram": "BUFFER_CHANNEL_IG"}
TARGETS = ("facebook", "instagram")


class PublishError(RuntimeError):
    pass


@dataclass(frozen=True)
class PublishResult:
    platform: str
    status: str
    post_id: str = ""
    due_at: str = ""
    detail: str = ""


def due_at(day: date, hhmm: str, brand: Brand) -> str:
    """Return the next ``hhmm`` Dhaka time on/after ``day`` as a UTC ISO stamp."""
    try:
        hour, minute = (int(part) for part in str(hhmm).split(":", 1))
    except (ValueError, TypeError) as exc:
        raise PublishError(f"due time must be HH:MM, got {hhmm!r}") from exc
    local = datetime.combine(day, time(hour, minute), tzinfo=brand.tz)
    now = datetime.now(brand.tz)
    if local <= now:
        local += timedelta(days=1)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def caption_for(item: ContentItem, plan: Mapping[str, Any], platform: str) -> str:
    tags = plan_hashtags(plan, item.pillar, platform)
    return item.caption + ("\n\n" + " ".join(tags) if tags else "")


def publish_item(
    client: BufferClient,
    item: ContentItem,
    plan: Mapping[str, Any],
    env: Mapping[str, str],
    *,
    brand: Brand,
    day: date,
    kind: str,
    image_urls: Sequence[str] = (),
    video_path: Path | None = None,
) -> list[PublishResult]:
    platforms = plan.get("platforms") or {}
    results: list[PublishResult] = []

    video_asset_id = ""
    if kind == "reel":
        if video_path is None:
            raise PublishError("reel publishing needs a video path")
        asset = client.upload_asset(Path(video_path), str(env.get("BUFFER_ORGANIZATION_ID", "")))
        video_asset_id = str(asset.get("id") or "")
        if not video_asset_id:
            raise PublishError("Buffer returned no asset id for the reel")
    elif not image_urls:
        raise PublishError(f"{kind} publishing needs at least one image URL")

    for platform in TARGETS:
        channel_id = (env.get(CHANNEL_ENV[platform]) or "").strip()
        if not channel_id:
            results.append(
                PublishResult(platform, "skipped", detail=f"{CHANNEL_ENV[platform]} is not set")
            )
            continue
        due_local = str((platforms.get(platform) or {}).get("due_local") or "09:00")
        due = due_at(day, due_local, brand)
        text = caption_for(item, plan, platform)
        try:
            if kind == "reel":
                payload = client.create_update(
                    channel_id,
                    text,
                    due_at=due,
                    service=platform,
                    video_asset_id=video_asset_id,
                    post_type="reel",
                    first_comment=item.first_comment,
                    thumbnail_offset=0,
                )
            elif kind == "carousel":
                payload = client.create_update(
                    channel_id,
                    text,
                    due_at=due,
                    service=platform,
                    image_urls=list(image_urls),
                    post_type="post",
                    first_comment=item.first_comment,
                )
            else:
                payload = client.create_update(
                    channel_id,
                    text,
                    image_url=image_urls[0],
                    due_at=due,
                    service=platform,
                    post_type="post",
                    first_comment=item.first_comment,
                )
        except BufferUncertain as exc:
            results.append(PublishResult(platform, "unknown", detail=str(exc)))
            continue
        except BufferError as exc:
            results.append(PublishResult(platform, "failed", detail=str(exc)))
            continue
        results.append(
            PublishResult(
                platform,
                "queued",
                post_id=str(payload.get("id") or ""),
                due_at=str(payload.get("due_at") or due),
            )
        )
    return results
