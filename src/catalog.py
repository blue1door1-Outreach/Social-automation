"""Curated catalogue of real khujenao.com products.

``config/catalog.json`` lists only colour photos with no people, faces or hands,
because the halal media rule forbids people in anything we publish. Product
photos are downloaded and converted to JPEG (the store serves WebP) so headless
Chrome can embed them in cards.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, Mapping

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "config" / "catalog.json"
USER_AGENT = "KhujeNaoAutomation/1.0 (+https://www.khujenao.com)"


class CatalogError(RuntimeError):
    pass


def load(path: Path | None = None) -> dict[str, Any]:
    raw = Path(path or DEFAULT_PATH).read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise CatalogError(f"catalog is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or not data.get("products"):
        raise CatalogError("catalog has no products")
    return data


def products(path: Path | None = None) -> list[dict[str, Any]]:
    return list(load(path)["products"])


def product(product_id: str, path: Path | None = None) -> dict[str, Any]:
    for item in products(path):
        if item.get("id") == product_id:
            return item
    raise CatalogError(f"product {product_id!r} is not in the catalog")


def colour_images(product: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """Return (slug, label_bn, image_url) for each people-free colour photo."""
    out: list[tuple[str, str, str]] = []
    for index, colour in enumerate(product.get("colours") or ()):
        url = str(colour.get("image") or "").strip()
        if not url:
            continue
        out.append(
            (
                str(colour.get("slug") or f"colour-{index + 1}"),
                str(colour.get("label_bn") or "").strip(),
                url,
            )
        )
    return out


def fetch_image(
    url: str,
    dest: Path,
    *,
    session: requests.Session | None = None,
    timeout: int = 30,
) -> Path:
    """Download a product image and save it as JPEG at ``dest`` (cached)."""
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    http = session or requests.Session()
    http.headers.setdefault("User-Agent", USER_AGENT)
    try:
        response = http.get(url, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise CatalogError(f"could not download {url}: {exc}") from exc
    try:
        with Image.open(io.BytesIO(response.content)) as opened:
            image = opened.convert("RGB")
    except OSError as exc:
        raise CatalogError(f"not an image: {url} ({exc})") from exc
    dest.parent.mkdir(parents=True, exist_ok=True)
    image.save(dest, format="JPEG", quality=92, optimize=True)
    return dest
