from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from src import pillars, publisher

ROOT = Path(__file__).resolve().parent.parent


def _plan():
    return json.loads((ROOT / "config" / "content_plan.json").read_text(encoding="utf-8"))


def _item() -> pillars.ContentItem:
    review = json.loads((ROOT / "config" / "reviews.json").read_text(encoding="utf-8"))["reviews"][0]
    return pillars.proof_item(review=review, plan=_plan())


class FakeClient:
    def __init__(self) -> None:
        self.uploads: list[str] = []
        self.calls: list[dict] = []

    def upload_asset(self, path, organization_id):
        self.uploads.append(str(path))
        return {"id": "asset_1", "status": "ready"}

    def create_update(self, channel_id, text, **kwargs):
        self.calls.append({"channel_id": channel_id, "text": text, **kwargs})
        return {"id": f"post_{channel_id}", "due_at": kwargs.get("due_at")}


class FakeBrand:
    timezone = "Asia/Dhaka"

    @property
    def tz(self):
        from zoneinfo import ZoneInfo

        return ZoneInfo("Asia/Dhaka")


def test_publish_carousel_to_both_platforms_with_per_platform_times() -> None:
    client = FakeClient()
    env = {
        "BUFFER_ORGANIZATION_ID": "org_1",
        "BUFFER_CHANNEL_FB": "fb_1",
        "BUFFER_CHANNEL_IG": "ig_1",
    }
    results = publisher.publish_item(
        client,  # type: ignore[arg-type]
        _item(),
        _plan(),
        env,
        brand=FakeBrand(),  # type: ignore[arg-type]
        day=date(2030, 1, 15),
        kind="carousel",
        image_urls=["https://example.com/1.png", "https://example.com/2.png"],
    )
    assert [r.platform for r in results] == ["facebook", "instagram"]
    assert all(r.status == "queued" for r in results)
    assert len(client.calls) == 2
    fb, ig = client.calls
    assert fb["image_urls"] == ["https://example.com/1.png", "https://example.com/2.png"]
    assert fb["due_at"].endswith("03:00:00.000Z")
    assert ig["due_at"].endswith("14:30:00.000Z")
    assert "#KhujeNao" in fb["text"]
    assert fb["first_comment"]


def test_publish_reel_uploads_once_and_uses_reel_type() -> None:
    client = FakeClient()
    env = {
        "BUFFER_ORGANIZATION_ID": "org_1",
        "BUFFER_CHANNEL_FB": "fb_1",
        "BUFFER_CHANNEL_IG": "ig_1",
    }
    results = publisher.publish_item(
        client,  # type: ignore[arg-type]
        _item(),
        _plan(),
        env,
        brand=FakeBrand(),  # type: ignore[arg-type]
        day=date(2030, 1, 15),
        kind="reel",
        video_path=ROOT / "out" / "review" / "dummy.mp4",
    )
    assert [r.status for r in results] == ["queued", "queued"]
    assert client.uploads == [str(ROOT / "out" / "review" / "dummy.mp4")]
    assert all(call["post_type"] == "reel" for call in client.calls)
    assert all(call["video_asset_id"] == "asset_1" for call in client.calls)
