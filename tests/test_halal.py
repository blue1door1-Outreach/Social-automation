from __future__ import annotations

from src import halal


def test_halal_config_loads() -> None:
    cfg = halal.load()
    assert cfg.allow_music is False
    assert cfg.voice.startswith("bn-BD-")
    assert "গান" in cfg.text_banned
    assert "woman" in cfg.visual_banned
    assert "sweater" in cfg.visual_preferred


def test_clean_text_passes() -> None:
    text = "শীতের সকালে চায়ের কাপ হাতে জানালার পাশে বসে থাকা। আপনার গল্পটা কমেন্টে লিখুন।"
    assert halal.text_problems(text) == []


def test_banned_wording_is_caught() -> None:
    assert halal.text_problems("আজ সন্ধ্যায় একটা গান শোনা হবে") != []
    assert halal.text_problems("লটারিতে ভাগ্য পরীক্ষা করুন") != []
    assert halal.text_problems("১০০% গ্যারান্টি") != []
    assert halal.text_problems("আজ মদ খাওয়া হবে") != []
    assert halal.text_problems("ঈদের ছাড় চলছে") != []


def test_bangla_words_inside_clean_words_are_not_flagged() -> None:
    # আরামদায়ক contains মদ, ছাড়া contains ছাড়, সেলাই contains সেল.
    clean = "শীতে আরামদায়ক হুডি, সেলাই আর ছাড়া ছাড়া রং।"
    assert halal.text_problems(clean) == []


def test_visual_keywords_are_checked() -> None:
    assert halal.media_problems(["folded sweater on a wooden table"]) == []
    assert halal.media_problems(["woman wearing a scarf"]) != []
    assert halal.media_problems(["beer glass on a bar counter"]) != []
    assert halal.media_problems(["children playing in snow"]) != []


def test_music_is_not_allowed() -> None:
    assert halal.audio_problems(has_music=False) == []
    assert halal.audio_problems(has_music=True) != []
