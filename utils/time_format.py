from __future__ import annotations


def format_hms(seconds: float | int | None) -> str:
    total = int(max(0, round(float(seconds or 0))))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}"
