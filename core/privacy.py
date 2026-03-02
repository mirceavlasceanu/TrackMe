from __future__ import annotations

import hashlib
from typing import Optional

from core.models import PrivacyMode


def apply_privacy(mode: PrivacyMode, url: Optional[str], title: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if mode == PrivacyMode.FULL:
        return url, title
    if mode == PrivacyMode.DOMAIN_ONLY:
        return None, None if title is None else "[redacted]"
    if mode == PrivacyMode.HASHED:
        safe_url = _hash_value(url) if url else None
        safe_title = _hash_value(title) if title else None
        return safe_url, safe_title
    return url, title


def sanitize_text(mode: PrivacyMode, value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if mode == PrivacyMode.FULL:
        return value
    if mode == PrivacyMode.DOMAIN_ONLY:
        return None
    if mode == PrivacyMode.HASHED:
        return _hash_value(value)
    return value


def _hash_value(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="ignore")).hexdigest()
