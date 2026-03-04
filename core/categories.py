from __future__ import annotations

NEW_CATEGORIES = [
    "Focus Work",
    "Other Work",
    "Neutral",
    "Personal",
    "Distracting",
]

LEGACY_TO_NEW = {
    "Work": "Focus Work",
    "Learning": "Focus Work",
    "Communication": "Other Work",
    "Meetings": "Other Work",
    "Admin": "Other Work",
    "Utilities": "Other Work",
    "Remote Desktop": "Other Work",
    "Entertainment": "Distracting",
    "Social": "Distracting",
    "Unknown": "Neutral",
}


def normalize_category(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return "Neutral"
    if raw in NEW_CATEGORIES:
        return raw
    return LEGACY_TO_NEW.get(raw, raw)


def is_focus_category(value: str | None) -> bool:
    return normalize_category(value) in {"Focus Work", "Other Work"}


def is_bonus_focus_category(value: str | None) -> bool:
    return normalize_category(value) == "Focus Work"


def is_distracting_category(value: str | None) -> bool:
    return normalize_category(value) in {"Distracting", "Personal"}
