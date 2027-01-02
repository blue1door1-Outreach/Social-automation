from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from src import catalog, pillars

ROOT = Path(__file__).resolve().parent.parent


def _plan() -> dict:
    return json.loads((ROOT / "config" / "content_plan.json").read_text(encoding="utf-8"))


def test_catalog_lists_real_store_products() -> None:
    data = catalog.load()
    assert data["store_url"] == "https://www.khujenao.com"
    products = data["products"]
    assert len(products) >= 4
    for product in products:
        assert product["id"]
        assert product["name_bn"]
        assert product["url"].startswith("https://www.khujenao.com/products/")
        assert isinstance(product["price_bdt"], int) and product["price_bdt"] > 0
        colours = catalog.colour_images(product)
        assert len(colours) >= 1
        for slug, label_bn, url in colours:
            assert slug and label_bn
            assert url.startswith("https://img.khujenao.com/")


def test_every_catalog_product_post_hides_prices_and_passes_halal() -> None:
    plan = _plan()
    for product in catalog.load()["products"]:
        item = pillars.catalog_product_item(product=product, plan=plan)
        assert "৳" not in item.caption, product["id"]
        assert "দাম:" not in item.caption, product["id"]
        assert "ডেলিভারি" not in item.caption, product["id"]
        assert product["url"] in item.caption, product["id"]
        assert product["url"] in item.first_comment, product["id"]
        assert "ইনবক্স করুন" in item.caption, product["id"]
        assert plan["store"]["url"] in item.caption, product["id"]
        assert pillars.problems_for(item) == [], product["id"]
        tags = pillars.item_hashtags(item, plan, "facebook")
        assert "#KhujeNao" in tags
        assert len(tags) <= 10
        assert len(item.extra_tags) >= 1, product["id"]


def test_catalog_product_item_hides_prices_and_carries_product_link() -> None:
    plan = _plan()
    assert plan["store"]["show_prices"] is False
    product = catalog.product("stylish-cotton-varsity-jacket")
    item = pillars.catalog_product_item(product=product, plan=plan)
    assert item.pillar == "product"
    assert item.title_bn == "ভার্সিটি জ্যাকেট"
    assert "৳" not in item.caption
    assert "দাম:" not in item.caption
    assert "ডেলিভারি" not in item.caption
    assert product["url"] in item.caption
    assert "ইনবক্স করুন" in item.caption
    assert product["url"] in item.first_comment
    assert "ইনবক্স করুন" in item.first_comment
    assert plan["store"]["url"] in item.caption
    assert item.beats
    assert pillars.problems_for(item) == []


def test_catalog_product_item_prices_can_still_be_enabled_explicitly() -> None:
    plan = _plan()
    plan["store"]["show_prices"] = True
    product = catalog.product("trendy-stylish-ladies-hoodie")
    item = pillars.catalog_product_item(product=product, plan=plan)
    assert "৳৮০০" in item.caption
    assert "ইনবক্স করুন" in item.caption
    assert pillars.problems_for(item) == []


def test_product_reel_scenes_cover_hook_colours_and_inbox_cta() -> None:
    plan = _plan()
    product = catalog.product("trendy-stylish-ladies-hoodie")
    scenes = pillars.product_reel_scenes(product, plan)
    colours = catalog.colour_images(product)
    assert scenes[0]["style"] == "hook"
    colour_scenes = [scene for scene in scenes if "রঙ:" in scene["caption"]]
    assert len(colour_scenes) == len(colours)
    for scene, (_slug, label, _url) in zip(colour_scenes, colours):
        assert label in scene["caption"]
        assert scene["kicker"] == product["name_bn"]
    assert not any("৳" in scene["caption"] for scene in scenes)
    assert not any("দাম" in scene["caption"] for scene in scenes)
    assert scenes[-1]["style"] == "cta"
    assert scenes[-1]["kicker"] == "khujenao.com"
    assert "ইনবক্স" in scenes[-1]["caption"]
    assert all(scene["audio"] for scene in scenes)
    assert all(scene["motion"] for scene in scenes)
    blob = "\n".join(
        text
        for scene in scenes
        for text in (scene["caption"], scene["audio"], scene["kicker"], scene["badge"])
    )
    assert pillars.halal.text_problems(blob) == []


def test_bangla_number() -> None:
    assert pillars.bangla_number(750) == "৭৫০"
    assert pillars.bangla_number(80) == "৮০"


class _FakeResponse:
    def __init__(self, content: bytes, status: int = 200):
        self.content = content
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeSession:
    def __init__(self, content: bytes):
        self.content = content
        self.headers: dict[str, str] = {}
        self.calls: list[str] = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        return _FakeResponse(self.content)


def test_fetch_image_converts_webp_to_jpeg_and_caches(tmp_path) -> None:
    buffer = io.BytesIO()
    raw = (bytes(range(256)) * ((200 * 200 * 3) // 256 + 1))[: 200 * 200 * 3]
    Image.frombytes("RGB", (200, 200), raw).save(buffer, format="WEBP", quality=90)
    session = _FakeSession(buffer.getvalue())
    dest = tmp_path / "photo.jpg"
    result = catalog.fetch_image("https://img.example/a.webp", dest, session=session)
    assert result == dest
    assert Image.open(dest).format == "JPEG"
    again = catalog.fetch_image("https://img.example/a.webp", dest, session=session)
    assert again == dest
    assert len(session.calls) == 1


def test_fetch_image_rejects_non_image(tmp_path) -> None:
    session = _FakeSession(b"<html>not an image</html>")
    with pytest.raises(catalog.CatalogError):
        catalog.fetch_image("https://img.example/x.webp", tmp_path / "x.jpg", session=session)
