from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from core.categories import is_bonus_focus_category, is_distracting_category, normalize_category
from core.focus import bounded_weights, calculate_focus_score
from core.working_hours import WorkingHoursConfig, is_within_working_hours


def focus_metrics(rows: list[dict], working_cfg: WorkingHoursConfig, focus_weights: dict | None = None) -> dict:
    active_seconds = 0.0
    idle_seconds = 0.0
    context_switches = 0
    distracting_seconds = 0.0
    sustained_focus_blocks = 0
    work_learning_seconds = 0.0

    prev_sig = None
    for row in rows:
        start = datetime.fromisoformat(row["start_time"])
        end = datetime.fromisoformat(row["end_time"])
        secs = max(0.0, (end - start).total_seconds())

        if row.get("is_idle"):
            idle_seconds += secs
        else:
            active_seconds += secs

        cat = normalize_category(row.get("category"))
        if is_bonus_focus_category(cat) and not row.get("is_idle"):
            work_learning_seconds += secs

        if is_distracting_category(cat) and not row.get("is_idle") and is_within_working_hours(start, working_cfg):
            distracting_seconds += secs

        if not row.get("is_idle") and secs >= 1500:
            sustained_focus_blocks += 1

        sig = (
            row.get("process_name"),
            row.get("window_title"),
            row.get("domain"),
            row.get("excel_workbook_path"),
            bool(row.get("is_idle")),
        )
        if prev_sig is not None and sig != prev_sig:
            context_switches += 1
        prev_sig = sig

    weights = bounded_weights(focus_weights or {})
    breakdown = calculate_focus_score(
        active_seconds=active_seconds,
        idle_seconds=idle_seconds,
        context_switches=context_switches,
        distracting_seconds_in_working_hours=distracting_seconds,
        sustained_focus_blocks=sustained_focus_blocks,
        work_learning_seconds=work_learning_seconds,
        weights=weights,
    )

    return {
        "score": breakdown.score,
        "active_seconds": active_seconds,
        "idle_seconds": idle_seconds,
        "context_switches": context_switches,
        "focus_breakdown": breakdown,
    }


def focus_by_day(rows: list[dict], working_cfg: WorkingHoursConfig, focus_weights: dict | None = None) -> list[dict]:
    buckets = _bucketize(rows, "day")
    out = []
    for key in sorted(buckets.keys()):
        metrics = focus_metrics(buckets[key], working_cfg, focus_weights)
        out.append(
            {
                "name": key,
                "score": metrics["score"],
                "idle_penalty": metrics["focus_breakdown"].idle_penalty,
                "switching_penalty": metrics["focus_breakdown"].switching_penalty,
                "distraction_penalty": metrics["focus_breakdown"].distraction_penalty,
                "bonus_total": metrics["focus_breakdown"].focus_block_bonus + metrics["focus_breakdown"].work_learning_bonus,
            }
        )
    return out


def focus_by_hour(rows: list[dict], working_cfg: WorkingHoursConfig, focus_weights: dict | None = None) -> list[dict]:
    buckets = _bucketize(rows, "hour")
    out = []
    for key in sorted(buckets.keys()):
        metrics = focus_metrics(buckets[key], working_cfg, focus_weights)
        dt = datetime.strptime(key, "%Y-%m-%d %H:00")
        out.append(
            {
                "name": key,
                "hour_label": f"{dt.strftime('%H:%M')}-{(dt + timedelta(hours=1)).strftime('%H:%M')}",
                "score": metrics["score"],
                "idle_penalty": metrics["focus_breakdown"].idle_penalty,
                "switching_penalty": metrics["focus_breakdown"].switching_penalty,
                "distraction_penalty": metrics["focus_breakdown"].distraction_penalty,
                "bonus_total": metrics["focus_breakdown"].focus_block_bonus + metrics["focus_breakdown"].work_learning_bonus,
            }
        )
    return out


def _bucketize(rows: list[dict], mode: str) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        for part in _split_row(row, mode):
            start = datetime.fromisoformat(part["start_time"])
            if mode == "day":
                key = start.strftime("%Y-%m-%d")
            else:
                key = start.strftime("%Y-%m-%d %H:00")
            buckets[key].append(part)
    return buckets


def _split_row(row: dict, mode: str) -> list[dict]:
    start = datetime.fromisoformat(row["start_time"])
    end = datetime.fromisoformat(row["end_time"])
    if end <= start:
        return []

    out = []
    cur = start
    while cur < end:
        if mode == "day":
            nxt = (cur + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            nxt = (cur + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        cut = min(end, nxt)
        part = dict(row)
        part["start_time"] = cur.isoformat()
        part["end_time"] = cut.isoformat()
        out.append(part)
        cur = cut
    return out
