"""9:16 Instagram Story cards (1080x1920) for stories, tips and products.

Instagram Stories are shown full-screen, so the critical copy sits inside the
safe area (below the top progress bar and above the reply box). The three
templates cover the approved Instagram-only story formats:

* Story Story: a calm photo-first vertical card for the ad-free story pillar.
* Tip Story: one useful tip/trick with short numbered steps and a save cue.
* Product Story: the real product photo large on a blurred brand backdrop with
  the product name, a soft inbox CTA and the store link. No prices.
"""

from __future__ import annotations

import html as html_module
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import graphics
from .config import Brand
from .social_cards import _data_uri, _font_css, _screenshot

STORY_CANVAS = (1080, 1920)


class StoryCardError(RuntimeError):
    pass


def _esc(value: Any) -> str:
    return html_module.escape(str(value or ""))


def _story_topbar(brand: Brand) -> str:
    place = brand.location_bn or brand.location.split(",")[0].strip()
    return (
        '<div class="top"><div>' + _esc(brand.name.upper()) + "</div>"
        "<div>" + _esc(place.upper()) + "</div></div>"
    )


def render_story_photo(
    out_path: Path,
    *,
    brand: Brand,
    photo: Path | None,
    kicker: str,
    title: str,
    hook: str = "",
    question: str = "",
    footer: str = "",
    chrome: str | None = None,
) -> Path:
    """Vertical story-pillar card: full-bleed photo (or warm gradient) + story copy."""
    uri = _data_uri(photo) if photo and Path(photo).exists() else ""
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    ink = brand.color("ink", "#594E38")
    top = graphics._mix_hex(ink, "#6B5231", 0.34)
    background_extra = (
        f'<div class="bg" style="background-image:url(\'{uri}\')"></div>'
        if uri
        else '<div class="bg fallback"></div>'
    )
    question_html = (
        f'<div class="quote">{_esc(question)}</div>' if str(question).strip() else ""
    )
    hook_html = f'<div class="hook">{_esc(hook)}</div>' if str(hook).strip() else ""
    footer_html = (
        f'<div class="footer"><span>{_esc(brand.name)}</span><span>{_esc(footer)}</span></div>'
        if str(footer).strip()
        else ""
    )
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1920px;overflow:hidden;background:#150e06}}
.slide{{position:relative;width:1080px;height:1920px;overflow:hidden;font-family:'BNSans',sans-serif;color:{paper};
background:radial-gradient(circle at 85% 10%, #6a512f 0%, {top} 30%, #2b1d0d 62%, #150e06 100%)}}
.bg{{position:absolute;inset:-40px;background-size:cover;background-position:center;filter:brightness(.62) saturate(.95)}}
.bg.fallback{{background:radial-gradient(circle at 80% 12%, #755a35 0%, {top} 30%, #291b0c 66%, #140d06 100%);filter:none}}
.grad{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(12,8,4,.60) 0%,rgba(12,8,4,.12) 32%,rgba(12,8,4,.30) 60%,rgba(12,8,4,.90) 100%)}}
.top{{position:absolute;top:150px;left:72px;right:72px;display:flex;justify-content:space-between;align-items:center;font-size:23px;letter-spacing:6px;color:rgba(255,251,249,.94);text-shadow:0 2px 10px rgba(0,0,0,.5)}}
.main{{position:absolute;left:76px;right:76px;top:300px;bottom:430px;display:flex;flex-direction:column;justify-content:flex-end}}
.pill{{display:inline-block;align-self:flex-start;background:rgba(255,251,249,.94);color:{ink};font-size:29px;font-weight:700;padding:12px 30px;border-radius:999px;margin-bottom:30px;box-shadow:0 10px 30px rgba(0,0,0,.28)}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:92px;line-height:1.24;text-shadow:0 4px 22px rgba(0,0,0,.5)}}
.hook{{margin-top:30px;font-size:41px;line-height:1.58;color:rgba(255,247,235,.94);max-width:920px;text-shadow:0 2px 14px rgba(0,0,0,.5)}}
.quote{{margin-top:34px;padding:26px 30px;border-left:7px solid {sand};border-radius:0 24px 24px 0;background:rgba(16,10,4,.5);font-size:35px;line-height:1.55;color:rgba(255,247,235,.95);max-width:920px}}
.footer{{position:absolute;left:76px;right:76px;bottom:200px;display:flex;justify-content:space-between;align-items:center;padding-top:22px;border-top:2px solid rgba(255,251,249,.18);font-size:27px;color:rgba(255,247,235,.82);letter-spacing:1px}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  {background_extra}<div class="grad"></div>
  {_story_topbar(brand)}
  <div class="main">
    <div class="pill">{_esc(kicker)}</div>
    <h1>{_esc(title)}</h1>
    {hook_html}
    {question_html}
  </div>
  {footer_html}
</div>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome, size=STORY_CANVAS)


def render_tip_story(
    out_path: Path,
    *,
    brand: Brand,
    kicker: str,
    title: str,
    steps: Sequence[Mapping[str, Any]],
    save_text: str,
    footer: str = "",
    photo: Path | None = None,
    chrome: str | None = None,
) -> Path:
    """Vertical tip/trick card with numbered steps and a save cue."""
    ink = brand.color("ink", "#594E38")
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    top = graphics._mix_hex(ink, "#6B5231", 0.34)
    uri = _data_uri(photo) if photo and Path(photo).exists() else ""
    background_extra = (
        f'<div class="bg" style="background-image:url(\'{uri}\')"></div>'
        if uri
        else '<div class="bg fallback"></div>'
    )
    rows = []
    for index, step in enumerate(steps, start=1):
        step_title = _esc(step.get("title_bn") or step.get("title") or "")
        step_body = _esc(step.get("body_bn") or step.get("body") or "")
        rows.append(
            '<div class="step">'
            f'<div class="num">{index:02d}</div>'
            '<div class="copy">'
            f'<div class="stitle">{step_title}</div>'
            + (f'<div class="sbody">{step_body}</div>' if step_body else "")
            + "</div></div>"
        )
    steps_html = "".join(rows)
    save_html = (
        f'<div class="savepill">{_esc(save_text)}</div>' if str(save_text).strip() else ""
    )
    footer_html = f'<div class="footline">{_esc(footer)}</div>' if str(footer).strip() else ""
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1920px;overflow:hidden;background:#150e06}}
.slide{{position:relative;width:1080px;height:1920px;overflow:hidden;font-family:'BNSans',sans-serif;color:{paper};
background:radial-gradient(circle at 86% 10%, #6a512f 0%, {top} 30%, #2a1c0d 62%, #150e06 100%)}}
.bg{{position:absolute;inset:-50px;background-size:cover;background-position:center;filter:blur(22px) brightness(.38) saturate(.9);transform:scale(1.1)}}
.bg.fallback{{background:radial-gradient(circle at 82% 10%, #755a35 0%, {top} 30%, #291b0c 66%, #140d06 100%);filter:none;transform:none;inset:0}}
.grad{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(12,8,4,.50) 0%,rgba(12,8,4,.28) 45%,rgba(12,8,4,.86) 100%)}}
.top{{position:absolute;top:150px;left:72px;right:72px;display:flex;justify-content:space-between;align-items:center;font-size:23px;letter-spacing:6px;color:rgba(255,251,249,.94)}}
.main{{position:absolute;left:72px;right:72px;top:270px;bottom:390px;display:flex;flex-direction:column}}
.pill{{display:inline-block;align-self:flex-start;background:rgba(255,251,249,.94);color:{ink};font-size:29px;font-weight:700;padding:12px 30px;border-radius:999px;margin-bottom:28px}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:86px;line-height:1.24;margin-bottom:36px;text-shadow:0 4px 22px rgba(0,0,0,.4)}}
.steps{{display:flex;flex-direction:column;gap:24px}}
.step{{display:flex;gap:24px;align-items:flex-start;background:rgba(255,251,249,.10);border:2px solid rgba(255,251,249,.16);border-radius:30px;padding:24px 26px}}
.num{{flex:0 0 68px;height:68px;border-radius:999px;background:{sand};color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;font-size:32px;display:flex;align-items:center;justify-content:center}}
.copy{{flex:1}}
.stitle{{font-family:'BNSerif',serif;font-weight:700;font-size:41px;line-height:1.35;color:{paper}}}
.sbody{{margin-top:8px;font-size:31px;line-height:1.5;color:rgba(255,247,235,.86)}}
.bottom{{position:absolute;left:72px;right:72px;bottom:190px;display:flex;flex-direction:column;gap:18px}}
.savepill{{align-self:flex-start;background:{sand};color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;font-size:37px;padding:18px 38px;border-radius:999px;box-shadow:0 12px 30px rgba(0,0,0,.3)}}
.footline{{font-size:28px;color:rgba(255,247,235,.80);letter-spacing:1px}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  {background_extra}<div class="grad"></div>
  {_story_topbar(brand)}
  <div class="main">
    <div class="pill">{_esc(kicker)}</div>
    <h1>{_esc(title)}</h1>
    <div class="steps">{steps_html}</div>
  </div>
  <div class="bottom">
    {save_html}
    {footer_html}
  </div>
</div>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome, size=STORY_CANVAS)


def render_product_story(
    out_path: Path,
    *,
    brand: Brand,
    photo: Path,
    kicker: str,
    title: str,
    subline: str = "",
    cta: str = "অর্ডার করতে ইনবক্স করুন",
    footer: str = "বিস্তারিত: khujenao.com",
    badge: str = "",
    colours_label: str = "",
    chrome: str | None = None,
) -> Path:
    """Vertical product story: whole product photo on a blurred backdrop, no price."""
    uri = _data_uri(photo)
    ink = brand.color("ink", "#594E38")
    sand = brand.color("accent", "#E3CAA5")
    paper = brand.color("surface", "#FFFBF9")
    sub_html = f'<div class="sub">{_esc(subline)}</div>' if str(subline).strip() else ""
    badge_html = f'<div class="pill">{_esc(badge)}</div>' if str(badge).strip() else ""
    colours_html = (
        f'<div class="colours">{_esc(colours_label)}</div>' if str(colours_label).strip() else ""
    )
    cta_html = f'<div class="cta">{_esc(cta)}</div>' if str(cta).strip() else ""
    footer_html = f'<div class="footer">{_esc(footer)}</div>' if str(footer).strip() else ""
    css = f"""
{_font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:1080px;height:1920px;overflow:hidden;background:#140d06}}
.slide{{position:relative;width:1080px;height:1920px;overflow:hidden;color:{paper};font-family:'BNSans',sans-serif}}
.bg{{position:absolute;inset:-70px;background-image:url('{uri}');background-size:cover;background-position:center;filter:blur(40px) brightness(.42) saturate(.95);transform:scale(1.14)}}
.grad{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(14,9,4,.52) 0%,rgba(14,9,4,.05) 28%,rgba(14,9,4,.16) 56%,rgba(14,9,4,.90) 80%,rgba(14,9,4,.99) 100%)}}
.top{{position:absolute;top:150px;left:72px;right:72px;display:flex;justify-content:space-between;align-items:center;font-size:23px;letter-spacing:6px;color:rgba(255,251,249,.94);text-shadow:0 2px 10px rgba(0,0,0,.5)}}
.badge{{position:absolute;top:228px;left:72px}}
.pill{{display:inline-block;background:rgba(255,251,249,.94);color:{ink};font-size:29px;font-weight:700;padding:12px 30px;border-radius:999px;box-shadow:0 10px 28px rgba(0,0,0,.3)}}
.photo{{position:absolute;left:72px;right:72px;top:320px;height:840px;display:flex;align-items:center;justify-content:center}}
.photo img{{max-width:920px;max-height:840px;width:auto;height:auto;border-radius:42px;box-shadow:0 38px 90px rgba(0,0,0,.58);border:3px solid rgba(255,250,240,.24)}}
.bottom{{position:absolute;left:72px;right:72px;bottom:310px}}
.kicker{{font-size:31px;color:{sand};letter-spacing:1px;margin-bottom:10px;text-shadow:0 2px 10px rgba(0,0,0,.5)}}
h1{{font-family:'BNSerif',serif;font-weight:700;font-size:82px;line-height:1.22;text-shadow:0 4px 20px rgba(0,0,0,.5)}}
.sub{{margin-top:14px;font-size:35px;line-height:1.5;color:rgba(255,247,235,.92);max-width:920px;text-shadow:0 2px 10px rgba(0,0,0,.45)}}
.colours{{margin-top:18px;display:inline-block;background:rgba(18,12,4,.55);border:2px solid rgba(227,202,165,.4);color:{sand};font-size:29px;padding:10px 24px;border-radius:999px}}
.cta{{display:inline-block;margin-top:26px;background:{sand};color:#2A1C08;font-family:'BNSerif',serif;font-weight:700;font-size:39px;padding:18px 40px;border-radius:999px;box-shadow:0 12px 32px rgba(0,0,0,.3)}}
.footer{{position:absolute;left:72px;right:72px;bottom:190px;padding-top:22px;border-top:2px solid rgba(255,251,249,.18);font-size:28px;color:rgba(255,247,235,.82);letter-spacing:1px}}
"""
    html_text = f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><style>{css}</style></head><body>
<div class="slide">
  <div class="bg"></div><div class="grad"></div>
  {_story_topbar(brand)}
  <div class="badge">{badge_html}</div>
  <div class="photo"><img src="{uri}" alt=""></div>
  <div class="bottom">
    <div class="kicker">{_esc(kicker)}</div>
    <h1>{_esc(title)}</h1>
    {sub_html}
    {colours_html}
    {cta_html}
  </div>
  {footer_html}
</div>
</body></html>"""
    return _screenshot(html_text, out_path, chrome=chrome, size=STORY_CANVAS)
