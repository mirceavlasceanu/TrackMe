from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from core.working_hours import WorkingHoursConfig, is_within_working_hours


def work_overtime_stats(intervals: list[dict], working_cfg: WorkingHoursConfig) -> dict:
    working = 0.0
    overtime = 0.0
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: {"working": 0.0, "overtime": 0.0, "total": 0.0})

    for row in intervals:
        start = datetime.fromisoformat(row["start_time"])
        end = datetime.fromisoformat(row["end_time"])
        secs = max(0.0, (end - start).total_seconds())
        if row.get("is_idle"):
            continue
        category = row.get("category") or "Unknown"
        in_work = is_within_working_hours(start, working_cfg)
        if in_work:
            working += secs
            by_category[category]["working"] += secs
        else:
            overtime += secs
            by_category[category]["overtime"] += secs
        by_category[category]["total"] += secs

    total = working + overtime
    return {
        "working_seconds": working,
        "overtime_seconds": overtime,
        "working_ratio": (working / total) if total else 0.0,
        "overtime_ratio": (overtime / total) if total else 0.0,
        "category_work_overtime": by_category,
    }
