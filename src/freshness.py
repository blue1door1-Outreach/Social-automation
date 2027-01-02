"""Small freshness guard so a story or concept is never reused.

Samples and scheduled stories are checked against every story title already in
``state/story_history.json`` and every topic title already in
``state/ledger.jsonl``. The comparison normalises whitespace and case, and also
checks the new fallback ids against recorded ids/fallback ids.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


def normalize_title(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def load_used_story_keys(root: Path) -> tuple[set[str], set[str]]:
    """Return (used ids, used normalised titles) from history + ledger."""
    root = Path(root)
    used_ids: set[str] = set()
    used_titles: set[str] = set()

    history_path = root / "state" / "story_history.json"
    if history_path.exists():
        try:
            payload = json.loads(history_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        entries = payload.get("entries") if isinstance(payload, dict) else payload
        for entry in entries or []:
            if not isinstance(entry, Mapping):
                continue
            for key in ("id", "fallback_id"):
                value = str(entry.get(key) or "").strip()
                if value:
                    used_ids.add(value)
            title = normalize_title(entry.get("title"))
            if title:
                used_titles.add(title)

    ledger_path = root / "state" / "ledger.jsonl"
    if ledger_path.exists():
        for line in ledger_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, Mapping):
                continue
            topic = entry.get("topic")
            if isinstance(topic, Mapping):
                title = normalize_title(topic.get("title"))
            else:
                title = normalize_title(topic)
            if title:
                used_titles.add(title)
            idea_id = str(entry.get("idea_id") or "").strip()
            if idea_id:
                used_ids.add(idea_id)

    return used_ids, used_titles


def story_reuse_problems(
    stories: Iterable[Mapping[str, Any]],
    used_ids: Sequence[str] | set[str],
    used_titles: Sequence[str] | set[str],
) -> list[str]:
    ids = set(used_ids)
    titles = {normalize_title(title) for title in used_titles if normalize_title(title)}
    problems: list[str] = []
    for story in stories:
        story_id = str(story.get("id") or "").strip()
        title = normalize_title(story.get("title_bn") or story.get("title"))
        if story_id and story_id in ids:
            problems.append(f"story id already used: {story_id}")
        if title and title in titles:
            problems.append(f"story title already used: {title}")
    return problems
