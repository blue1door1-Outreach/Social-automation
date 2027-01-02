"""Standard 4:5 social carousels (1080x1350) built for Facebook and Instagram.

Instagram and Facebook carousels perform best when the first slide is a clear
hook, every slide carries one idea, the product is large and easy to see, and
the last slide tells people what to do next. These templates follow that
structure:

* **Product carousel** - the cover shows the real product photo large with name
  and a swipe cue; each colour gets its own full slide; the last slide is the
  inbox order card with the store link. Photos sit on a blurred version of
  themselves so the product stays whole and sharp instead of being cropped.
* **Tip carousel** - a bold typographic cover, one numbered tip per slide with a
  short line of body copy, and a save/share call to action at the end.

Everything is rendered through headless Chrome so Bangla shapes correctly.
"""

from __future__ import annotations

import base64
import html as html_module
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image

from . import graphics
from .config import Brand

CANVAS = (1080, 1350)


class CardError(RuntimeError):
    pass


def _font_css() -> str:
    serif = graphics._font_data_uri("NotoSerifBengali-Bold.ttf")
    sans = graphics._font_data_uri("NotoSansBengali-Regular.ttf")
    return (
        "@font-face{font-family:'BNSerif';src:url(" + serif + ") format('truetype');"
        "font-weight:700;font-display:block;}"
        "@font-face{font-family:'BNSans';src:url(" + sans + ") format('truetype');"
        "font-weight:400;font-display:block;}"
    )


def _data_uri(path: Path) -> str:
    suffix = Path(path).suffix.lower()
    mime = "image/png" if suffix == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")


def _screenshot(
    html_text: str,
    out_path: Path,
    *,
    chrome: str | None,
    timeout: int = 90,
    size: tuple[int, int] = CANVAS,
) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    chrome = chrome or graphics.find_chrome()
    if not chrome:
        raise CardError("headless Chrome is required for Bangla cards")
    page = out_path.parent / f"_{out_path.stem}.html"
    page.write_text(html_text, encoding="utf-8")
    shot = out_path.resolve()
    if shot.exists():
        shot.unlink()
    width, height = int(size[0]), int(size[1])
    command = [
        chrome,
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=4000",
        f"--window-size={width},{height}",
        f"--screenshot={shot}",
        page.resolve().as_uri(),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise CardError(f"headless Chrome timed out after {timeout}s") from exc
    if not shot.exists() or shot.stat().st_size == 0:
        tail = (result.stderr or result.stdout or "").strip()[-400:]
        raise CardError(f"headless Chrome produced no card. {tail}")
    with Image.open(shot) as image:
        if image.size != (width, height):
            image.convert("RGB").resize((width, height), Image.LANCZOS).save(
                shot, format="PNG", optimize=True
            )
    return shot


def _fit_photo_js() -> str:
    return """
(function(){
  var bottom=document.querySelector('.bottom');
  var photo=document.querySelector('.photo');
  if(!bottom||!photo) return;
  var limit=photo.getBoundingClientRect().bottom+18;
  var available=1350-64-limit;
  var h1=bottom.querySelector('h1');
  var sub=bottom.querySelector('.sub');
  if(!h1) return;
  for(var i=0;i<70;i++){
    var h=bottom.getBoundingClientRect().height;
    if(bottom.getBoundingClientRect().top>=limit) break;
    var hs=parseFloat(getComputedStyle(h1).fontSize);
    if(hs>54){h1.style.fontSize=(hs-2)+'px';continue;}
    if(sub){
      var ss=parseFloat(getComputedStyle(sub).fontSize);
      if(ss>26){sub.style.fontSize=(ss-1)+'px';continue;}
    }
    break;
  }
})();
"""


def _fit_body_js() -> str:
    return """
(function(){
  var body=document.querySelector('.content');
  var foot=document.querySelector('.foot');
  var h1=document.querySelector('.content h1');
  var p=document.querySelector('.content .body');
  if(!body||!foot||!h1) return;
  var limit=foot.getBoundingClientRect().top-26;
  for(var i=0;i<80;i++){
    if(body.getBoundingClientRect().bottom<=limit) break;
    var hs=parseFloat(getComputedStyle(h1).fontSize);
    if(hs>46){h1.style.fontSize=(hs-2)+'px';continue;}
    if(p){
      var ps=parseFloat(getComputedStyle(p).fontSize);
      if(ps>28){p.style.fontSize=(ps-1)+'px';p.style.lineHeight='1.5';continue;}
    }
    break;
  }
})();
"""


def _topbar(brand: Brand) -> str:
    place = brand.location_bn or brand.location.split(",")[0].strip()
    return (
        '<div class="top"><div>' + html_module.escape(brand.name.upper()) + "</div>"
        "<div>" + html_module.escape(place.upper()) + "</div></div>"
    )


# --------------------------------------------------------------------------- #
# Product slides
# --------------------------------------------------------------------------- #


def render_photo_slide(
    out_path: Path,
    *,
    brand: Brand,
    photo: Path,
    kicker: str,
    title: str,
    subline: str = "",
    badge: str = "",
    price: str = "",
    swipe: str = "",
    chrome: str | None = None,
) -> Path:
    """A full-bleed product slide: blurred photo backdrop + sharp whole product."""
    uri = _data_uri(photo)
    ink = brand.color("ink", "#594E38")
    sand = brand.color("accent", "#E3CAA5")
    badge_html = f'<div class="pill">{html_module.escape(badge)}</div>' if badge.strip() else ""
    sub_html = f'<div class="sub">{html_module.escape(subline)}</div>' if subline.strip() else ""
    price_html = f'<div class="price">{html_module.escape(price)}</div>' if price.strip() else ""
    swipe_html = f'<div class="swipe">{html_module.escape(swipe)}</div>' if swipe.strip() else ""
    row_html = (
        f'<div class="row">{price_html}{swipe_html}</div>'
        if (price_html or swipe_html)
        else ""
    )
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1350px;overflow:hidden;background:#140d06}}
.slide{{position:relative;width:1080px;height:1350px;overflow:hidden;color:#FFFBF9;font-family:'BNSans',sans-serif}}
.bg{{position:absolute;inset:-70px;background-image:url('{uri}');background-size:cover;background-position:center;filter:blur(36px) brightness(.46) saturate(.95);transform:scale(1.14)}}
.grad{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(14,9,4,.48) 0%,rgba(14,9,4,0) 26%,rgba(14,9,4,.10) 58%,rgba(14,9,4,.86) 86%,rgba(14,9,4,.98) 100%)}}
.top{{position:absolute;top:44px;left:64px;right:64px;display:flex;justify-content:space-between;align-items:center;font-size:22px;letter-spacing:6px;text-shadow:0 2px 10px rgba(0,0,0,.55)}}
.badge{{position:absolute;top:108px;left:64px}}
.pill{{display:inline-block;background:rgba(255,251,249,.94);color:{ink};font-size:28px;font-weight:700;padding:11px 28px;border-radius:999px;box-shadow:0 8px 26px rgba(0,0,0,.28)}}
.photo{{position:absolute;left:90px;right:90px;top:150px;height:780px;display:flex;align-items:center;justify-content:center}}
.photo img{{max-width:880px;max-height:780px;width:auto;height:auto;border-radius:38px;box-shadow:0 34px 84px rgba(0,0,0,.58);border:3px solid rgba(255,250,240,.24)}}
.bottom{{position:absolute;left:64px;right:64px;bottom:64px}}
.kicker{{font-size:29px;color:{sand};margin-bottom:8px;letter-spacing:1px;text-shadow:0 2px 10px rgba(0,0,0,.5)}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:76px;line-height:1.22;text-shadow:0 3px 18px rgba(0,0,0,.5)}}
.sub{{margin-top:12px;font-size:31px;line-height:1.46;color:rgba(255,247,235,.9);max-width:900px;text-shadow:0 2px 10px rgba(0,0,0,.45)}}
.row{{display:flex;align-items:center;gap:18px;margin-top:20px}}
.price{{background:{sand};color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;font-size:46px;line-height:1;padding:13px 28px;border-radius:18px;box-shadow:0 10px 28px rgba(0,0,0,.3)}}
.swipe{{margin-left:auto;font-size:24px;color:rgba(255,247,235,.9);background:rgba(18,12,4,.5);padding:10px 22px;border-radius:999px}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  <div class="bg"></div><div class="grad"></div>
  {_topbar(brand)}
  <div class="badge">{badge_html}</div>
  <div class="photo"><img src="{uri}" alt=""></div>
  <div class="bottom">
    <div class="kicker">{html_module.escape(kicker)}</div>
    <h1>{html_module.escape(title)}</h1>
    {sub_html}
    {row_html}
  </div>
</div>
<script>{_fit_photo_js()}</script>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome)


def render_cta_slide(
    out_path: Path,
    *,
    brand: Brand,
    kicker: str,
    title: str,
    lines: Sequence[str] = (),
    footer: str = "",
    chrome: str | None = None,
) -> Path:
    """Dark closing card: one clear action, delivery/link facts, brand footer."""
    ink = graphics._rgb(brand.color("ink", "#594E38"))
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    top = graphics._mix_hex(brand.color("ink", "#594E38"), "#6B5231", 0.34)
    lines_html = "".join(
        f'<div class="line">{html_module.escape(line)}</div>' for line in lines if str(line).strip()
    )
    footer_html = f'<div class="footer">{html_module.escape(footer)}</div>' if footer.strip() else ""
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1350px;overflow:hidden;background:#160f07}}
.slide{{position:relative;width:1080px;height:1350px;overflow:hidden;font-family:'BNSans',sans-serif;color:{paper};
background:radial-gradient(circle at 86% 12%, #6a512f 0%, {top} 28%, #2a1d0d 58%, #150e06 100%)}}
.ring{{position:absolute;border-radius:50%;border:2px solid rgba(227,202,165,.20)}}
.r1{{width:660px;height:660px;right:-220px;top:-220px}}
.r2{{width:420px;height:420px;right:-90px;top:-70px;border-color:rgba(227,202,165,.13)}}
.glow{{position:absolute;width:520px;height:520px;left:-240px;bottom:-180px;border-radius:50%;background:radial-gradient(circle,rgba(227,202,165,.22),rgba(227,202,165,0) 70%)}}
.top{{position:absolute;top:44px;left:64px;right:64px;display:flex;justify-content:space-between;align-items:center;font-size:22px;letter-spacing:6px;color:rgba(255,251,249,.92)}}
.inner{{position:absolute;left:64px;right:64px;top:180px;bottom:100px;display:flex;flex-direction:column;justify-content:center}}
.kicker{{font-size:30px;letter-spacing:2px;color:{sand};margin-bottom:20px}}
.bar{{width:92px;height:8px;border-radius:999px;background:{sand};margin-bottom:28px}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:104px;line-height:1.2;text-shadow:0 4px 24px rgba(0,0,0,.35)}}
.lines{{margin-top:32px;display:flex;flex-direction:column;gap:12px}}
.line{{font-size:35px;line-height:1.5;color:rgba(255,247,235,.9)}}
.line:first-child{{color:{sand};font-weight:400}}
.footer{{position:absolute;left:64px;right:64px;bottom:64px;padding-top:22px;border-top:2px solid rgba(255,251,249,.16);display:flex;justify-content:space-between;align-items:center;font-size:25px;color:rgba(255,247,235,.78)}}
.fitwrap{{display:flex;flex-direction:column}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  <div class="ring r1"></div><div class="ring r2"></div><div class="glow"></div>
  {_topbar(brand)}
  <div class="inner"><div class="fitwrap">
    <div class="kicker">{html_module.escape(kicker)}</div>
    <div class="bar"></div>
    <h1>{html_module.escape(title)}</h1>
    <div class="lines">{lines_html}</div>
  </div></div>
  <div class="footer"><div>{html_module.escape(brand.name)}</div><div>{footer_html}</div></div>
</div>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome)


# --------------------------------------------------------------------------- #
# Tip carousel slides
# --------------------------------------------------------------------------- #


def render_tip_cover(
    out_path: Path,
    *,
    brand: Brand,
    kicker: str,
    title: str,
    subline: str = "",
    badge: str = "",
    swipe: str = "সোয়াইপ করুন →",
    count_label: str = "",
    watermark_label: str = "৫",
    chrome: str | None = None,
) -> Path:
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    ink = brand.color("ink", "#594E38")
    top = graphics._mix_hex(ink, "#6B5231", 0.34)
    badge_html = f'<div class="pill">{html_module.escape(badge)}</div>' if badge.strip() else ""
    sub_html = f'<div class="sub">{html_module.escape(subline)}</div>' if subline.strip() else ""
    count_html = f'<div class="count">{html_module.escape(count_label)}</div>' if count_label.strip() else ""
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1350px;overflow:hidden;background:#150e06}}
.slide{{position:relative;width:1080px;height:1350px;overflow:hidden;font-family:'BNSans',sans-serif;color:{paper};
background:radial-gradient(circle at 88% 8%, #6a512f 0%, {top} 30%, #2b1d0d 60%, #150e06 100%)}}
.watermark{{position:absolute;right:-36px;top:120px;font-family:'BNSerif',serif;font-weight:700;font-size:520px;line-height:1;color:rgba(227,202,165,.10);letter-spacing:-10px}}
.ring{{position:absolute;width:560px;height:560px;border-radius:50%;border:2px solid rgba(227,202,165,.18);right:-190px;bottom:-190px}}
.top{{position:absolute;top:44px;left:64px;right:64px;display:flex;justify-content:space-between;align-items:center;font-size:22px;letter-spacing:6px}}
.inner{{position:absolute;left:64px;right:64px;top:150px;bottom:120px;display:flex;flex-direction:column;justify-content:center}}
.badge{{margin-bottom:24px}}
.pill{{display:inline-block;background:rgba(255,251,249,.94);color:{ink};font-size:28px;font-weight:700;padding:11px 28px;border-radius:999px}}
.kicker{{font-size:30px;letter-spacing:2px;color:{sand};margin-bottom:16px}}
.bar{{width:96px;height:8px;border-radius:999px;background:{sand};margin-bottom:30px}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:98px;line-height:1.24;text-shadow:0 4px 24px rgba(0,0,0,.35);white-space:pre-line}}
.sub{{margin-top:28px;font-size:36px;line-height:1.55;color:rgba(255,247,235,.88);max-width:840px}}
.swipe{{position:absolute;left:64px;bottom:64px;display:inline-flex;align-items:center;gap:12px;background:{sand};color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;font-size:32px;padding:16px 34px;border-radius:999px}}
.count{{position:absolute;right:64px;bottom:72px;font-size:28px;letter-spacing:2px;color:rgba(255,247,235,.72)}}
.fitwrap{{display:flex;flex-direction:column}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  <div class="watermark">{html_module.escape(watermark_label)}</div><div class="ring"></div>
  {_topbar(brand)}
  <div class="inner"><div class="fitwrap">
    <div class="badge">{badge_html}</div>
    <div class="kicker">{html_module.escape(kicker)}</div>
    <div class="bar"></div>
    <h1>{html_module.escape(title)}</h1>
    {sub_html}
  </div></div>
  <div class="swipe">{html_module.escape(swipe)}</div>
  {count_html}
</div>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome)


def render_tip_slide(
    out_path: Path,
    *,
    brand: Brand,
    index_label: str,
    total_label: str,
    kicker: str,
    title: str,
    body: str,
    footer_left: str = "",
    footer_right: str = "সেভ করে রাখুন",
    tone: str = "paper",
    chrome: str | None = None,
) -> Path:
    ink = brand.color("ink", "#594E38")
    muted = brand.color("muted", "#7E7363")
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    sage = brand.color("secondary", "#ADB7B3")
    if tone == "sand":
        bg = graphics._mix_hex(sand, paper, 0.66)
        accent = graphics._mix_hex(sand, "#B07A2E", 0.30)
    elif tone == "sage":
        bg = graphics._mix_hex(sage, paper, 0.70)
        accent = graphics._mix_hex(sage, "#4F6B5D", 0.45)
    else:
        bg = paper
        accent = sand
    rule = graphics._mix_hex(sage, bg, 0.45)
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1350px;overflow:hidden;background:{bg}}}
.slide{{position:relative;width:1080px;height:1350px;overflow:hidden;background:{bg};color:{ink};font-family:'BNSans',sans-serif}}
.big{{position:absolute;right:-18px;top:36px;font-family:'BNSerif',serif;font-weight:700;font-size:390px;line-height:1;color:{accent};opacity:.34;letter-spacing:-8px}}
.circle{{position:absolute;width:340px;height:340px;border-radius:50%;left:-120px;bottom:120px;background:radial-gradient(circle,{accent}22,{accent}00 70%)}}
.top{{position:absolute;top:44px;left:64px;right:64px;display:flex;justify-content:space-between;align-items:center;font-size:22px;letter-spacing:6px;color:{muted}}}
.content{{position:absolute;left:64px;right:64px;top:250px;bottom:170px;display:flex;flex-direction:column;justify-content:center}}
.kicker{{font-size:28px;letter-spacing:2px;color:{muted};margin-bottom:18px}}
.bar{{width:72px;height:8px;border-radius:999px;background:{accent};margin-bottom:26px}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:78px;line-height:1.28;color:{ink};max-width:860px}}
.body{{margin-top:26px;font-size:39px;line-height:1.56;color:{muted};max-width:880px}}
.foot{{position:absolute;left:64px;right:64px;bottom:56px}}
.footrule{{height:2px;background:{rule};margin-bottom:20px}}
.footrow{{display:flex;justify-content:space-between;align-items:baseline;font-size:25px;color:{muted}}}
.footbrand{{font-family:'BNSerif',serif;font-weight:700;font-size:31px;color:{ink}}}
.step{{display:inline-flex;align-items:center;gap:14px}}
.stepnum{{display:inline-flex;align-items:center;justify-content:center;min-width:54px;height:54px;padding:0 14px;border-radius:999px;background:{ink};color:{bg};font-family:'BNSerif',serif;font-weight:700;font-size:28px}}
.steptotal{{font-size:24px;color:{muted};letter-spacing:1px}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  <div class="big">{html_module.escape(index_label)}</div><div class="circle"></div>
  <div class="top"><div>{html_module.escape(brand.name.upper())}</div><div class="step"><span class="stepnum">{html_module.escape(index_label)}</span><span class="steptotal">/ {html_module.escape(total_label)}</span></div></div>
  <div class="content">
    <div class="kicker">{html_module.escape(kicker)}</div>
    <div class="bar"></div>
    <h1>{html_module.escape(title)}</h1>
    <div class="body">{html_module.escape(body)}</div>
  </div>
  <div class="foot">
    <div class="footrule"></div>
    <div class="footrow"><div class="footbrand">{html_module.escape(footer_left or brand.name)}</div><div>{html_module.escape(footer_right)}</div></div>
  </div>
</div>
<script>{_fit_body_js()}</script>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome)


# --------------------------------------------------------------------------- #
# High-level builders
# --------------------------------------------------------------------------- #


def _price_label(price: Any, show: bool) -> str:
    if not show or price is None:
        return ""
    digits = str(price).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))
    return f"৳{digits}"


def _delivery(inside: Any, outside: Any) -> str:
    digits = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    parts: list[str] = []
    if inside is not None:
        parts.append(f"ঢাকার ভিতরে ডেলিভারি {str(inside).translate(digits)}৳")
    if outside is not None:
        parts.append(f"ঢাকার বাইরে {str(outside).translate(digits)}৳")
    return " • ".join(parts)


def build_product_carousel(
    out_dir: Path,
    *,
    brand: Brand,
    product: Mapping[str, Any],
    images: Sequence[Path],
    labels: Sequence[str],
    plan: Mapping[str, Any],
    kicker: str = "শীতের কালেকশন",
    chrome: str | None = None,
) -> list[Path]:
    """Standard product carousel: cover -> one slide per colour -> order card."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not images or not labels or len(images) != len(labels):
        raise CardError("product carousel needs one image and label per colour")
    store = plan.get("store") or {}
    show = bool(store.get("show_prices", False))
    price = _price_label(product.get("price_bdt"), show)
    title = str(product.get("name_bn") or product.get("name_en") or "").strip()
    line = str(product.get("line_bn") or "").strip()
    delivery = _delivery(
        store.get("delivery_inside_dhaka_bdt"), store.get("delivery_outside_dhaka_bdt")
    )
    paths: list[Path] = []
    digits = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    total_label = f"{len(labels):02d}".translate(digits)
    single = len(labels) == 1

    # Cover
    paths.append(
        render_photo_slide(
            out_dir / "card-01.png",
            brand=brand,
            photo=images[0],
            badge=kicker,
            kicker="",
            title=title,
            subline=line,
            price=price,
            swipe=(
                "সোয়াইপ করুন →"
                if single
                else f"সব {len(labels):02d}".translate(digits) + " রঙ দেখুন →"
            ),
            chrome=chrome,
        )
    )

    # One colour per slide (for a single-colour product, one detail slide)
    for offset, (image, label) in enumerate(zip(images, labels), start=2):
        sub_bits = [f"{title}"]
        if price:
            sub_bits.append(price)
        paths.append(
            render_photo_slide(
                out_dir / f"card-{offset:02d}.png",
                brand=brand,
                photo=image,
                badge=(
                    "প্রোডাক্ট"
                    if single
                    else f"রঙ {offset - 1:02d}".translate(digits) + f"/{total_label}"
                ),
                kicker=title,
                title=str(label),
                subline=" • ".join(sub_bits),
                swipe="সোয়াইপ করুন →",
                chrome=chrome,
            )
        )

    # Closing order card. Prices and delivery charges stay hidden by default;
    # the post points to the product link and the inbox instead.
    lines: list[str] = []
    if show:
        lines.extend(part for part in (delivery, f"দাম {price}" if price else "") if part)
    lines.append("প্রোডাক্ট লিংক প্রথম কমেন্টে দেওয়া আছে")
    lines.append("বিস্তারিত দেখুন: khujenao.com")
    paths.append(
        render_cta_slide(
            out_dir / f"card-{len(paths) + 1:02d}.png",
            brand=brand,
            kicker="অর্ডার করতে",
            title="ইনবক্স করুন",
            lines=[line for line in lines if line.strip()],
            footer="khujenao.com",
            chrome=chrome,
        )
    )
    return paths


def build_tip_carousel(
    out_dir: Path,
    *,
    brand: Brand,
    spec: Mapping[str, Any],
    chrome: str | None = None,
) -> list[Path]:
    """Standard tip carousel: cover -> numbered tips -> save/share card."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tips = list(spec.get("tips") or ())
    if not tips:
        raise CardError("a tip carousel needs at least one tip")
    total = int(spec.get("total") or len(tips))
    digits = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    paths: list[Path] = []
    paths.append(
        render_tip_cover(
            out_dir / "card-01.png",
            brand=brand,
            kicker=str(spec.get("kicker") or "শীতের টিপস"),
            title=str(spec.get("hook") or ""),
            subline=str(spec.get("intro") or ""),
            badge=str(spec.get("badge") or ""),
            swipe=str(spec.get("swipe") or "সোয়াইপ করুন →"),
            count_label=str(total).translate(digits) + " টি টিপস",
            watermark_label=str(total).translate(digits),
            chrome=chrome,
        )
    )
    tones = ("paper", "sand", "sage")
    for position, tip in enumerate(tips, start=1):
        label = f"{position:02d}".translate(digits)
        paths.append(
            render_tip_slide(
                out_dir / f"card-{position + 1:02d}.png",
                brand=brand,
                index_label=label,
                total_label=str(total).translate(digits),
                kicker=str(tip.get("kicker") or spec.get("kicker") or "শীতের টিপস"),
                title=str(tip.get("title") or ""),
                body=str(tip.get("body") or ""),
                footer_left=brand.name,
                footer_right=str(tip.get("footer") or "সেভ করে রাখুন"),
                tone=tones[(position - 1) % len(tones)],
                chrome=chrome,
            )
        )
    paths.append(
        render_cta_slide(
            out_dir / f"card-{len(paths) + 1:02d}.png",
            brand=brand,
            kicker=str(spec.get("cta_kicker") or "শীতের টিপস"),
            title=str(spec.get("cta_title") or "সেভ করে রাখুন"),
            lines=list(spec.get("cta_lines") or ("পরে কাজে লাগবে", "বন্ধুকে পাঠান")),
            footer=str(spec.get("cta_footer") or "ইনবক্স করুন"),
            chrome=chrome,
        )
    )
    return paths
