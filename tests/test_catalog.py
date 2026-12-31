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
        assert len(colours) >= 2
        for slug, label_bn, url in colours:
            assert slug and label_bn
            assert url.startswith("https://img.khujenao.com/")


def test_catalog_product_item_carries_price_delivery_and_link() -> None:
    product = catalog.product("stylish-cotton-varsity-jacket")
    item = pillars.catalog_product_item(product=product, plan=_plan())
    assert item.pillar == "product"
    assert item.title_bn == "ভার্সিটি জ্যাকেট"
    assert "৳৭৫০" in item.caption
    assert "ঢাকার ভিতরে ডেলিভারি ৮০৳" in item.caption
    assert product["url"] in item.caption
    assert "ইনবক্স করুন" in item.caption
    assert product["url"] in item.first_comment
    assert item.beats
    assert pillars.problems_for(item) == []


def test_catalog_product_item_can_hide_prices() -> None:
    plan = _plan()
    plan["store"]["show_prices"] = False
    product = catalog.product("trendy-stylish-ladies-hoodie")
    item = pillars.catalog_product_item(product=product, plan=plan)
    assert "৳৮০০" not in item.caption
    assert "ইনবক্স করুন" in item.caption
    assert pillars.problems_for(item) == []


def test_product_carousel_cards_end_with_a_text_only_cta() -> None:
    plan = _plan()
    product = catalog.product("stylish-cotton-varsity-jacket")
    item = pillars.catalog_product_item(product=product, plan=plan)
    cards = pillars.product_carousel_cards(product, item, plan)
    assert len(cards) == 4
    assert cards[0][0] == "ভার্সিটি জ্যাকেট"
    assert cards[0][2] == 0
    assert cards[1][0] == "রঙ বেছে নিন"
    assert "মেরুন" in cards[1][1]
    assert cards[-1][2] is None
    assert "ইনবক্স" in cards[-1][0]
    assert all(headline.strip() for headline, _, _ in cards)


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
