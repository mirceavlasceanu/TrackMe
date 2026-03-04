from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from core.categories import LEGACY_TO_NEW, normalize_category
from core.models import ActivityContext, IntervalRecord, Rule
from core.rules import RuleEngine, suggested_default_rules
from storage.database import Database


class Repository:
    def __init__(self, db: Database):
        self.db = db

    def insert_intervals(self, items: list[IntervalRecord]) -> None:
        if not items:
            return
        with self.db.connect() as conn:
            conn.executemany(
                """
                INSERT INTO intervals(
                    start_time,end_time,is_idle,app_name,process_name,exe_path,window_title,
                    excel_workbook_path,browser_name,url,domain,teams_context_type,teams_context_name,is_remote_desktop,rdp_confidence,
                    category,category_source
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (
                        i.start_time.isoformat(),
                        i.end_time.isoformat(),
                        1 if i.is_idle else 0,
                        i.app_name,
                        i.process_name,
                        i.exe_path,
                        i.window_title,
                        i.excel_workbook_path,
                        i.browser_name,
                        i.url,
                        i.domain,
                        i.teams_context_type,
                        i.teams_context_name,
                        1 if i.is_remote_desktop else 0,
                        i.rdp_confidence,
                        i.category,
                        i.category_source,
                    )
                    for i in items
                ],
            )

    def list_intervals(self, start_day: date | None = None, end_day: date | None = None) -> list[dict]:
        with self.db.connect() as conn:
            if start_day is None or end_day is None:
                rows = conn.execute("SELECT * FROM intervals ORDER BY start_time").fetchall()
                return [dict(r) for r in rows]
            start = datetime.combine(start_day, datetime.min.time()).astimezone().isoformat()
            end = datetime.combine(end_day + timedelta(days=1), datetime.min.time()).astimezone().isoformat()
            rows = conn.execute(
                "SELECT * FROM intervals WHERE end_time > ? AND start_time < ? ORDER BY start_time",
                (start, end),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_intervals_for_day(self, day: date) -> list[dict]:
        return self.list_intervals(day, day)

    def daily_summary(self, day: date) -> dict:
        return self.summary_for_period(day, day, label=day.isoformat())

    def summary_for_period(self, start_day: date | None, end_day: date | None, label: str = "All") -> dict:
        intervals = self.list_intervals(start_day, end_day)
        total_active = 0.0
        total_idle = 0.0
        top_apps: defaultdict[str, float] = defaultdict(float)
        top_domains: defaultdict[str, float] = defaultdict(float)
        workbooks: defaultdict[str, float] = defaultdict(float)
        categories: defaultdict[str, float] = defaultdict(float)
        rdp_seconds = 0.0
        lock_screen_seconds = 0.0
        switches = 0
        prev_sig = None

        for row in intervals:
            start = datetime.fromisoformat(row["start_time"])
            end = datetime.fromisoformat(row["end_time"])
            secs = max(0.0, (end - start).total_seconds())
            if row["is_idle"]:
                total_idle += secs
            else:
                total_active += secs
            top_apps[row["app_name"]] += secs
            if row.get("domain"):
                top_domains[row["domain"]] += secs
            if row.get("excel_workbook_path"):
                workbooks[row["excel_workbook_path"]] += secs
            categories[normalize_category(row["category"])] += secs
            if row["is_remote_desktop"]:
                rdp_seconds += secs
            if _is_lock_row(row):
                lock_screen_seconds += secs

            sig = (
                row["process_name"],
                row.get("window_title"),
                row.get("domain"),
                row.get("excel_workbook_path"),
                row["is_idle"],
            )
            if prev_sig is not None and sig != prev_sig:
                switches += 1
            prev_sig = sig

        return {
            "day": label,
            "start_day": start_day.isoformat() if start_day else None,
            "end_day": end_day.isoformat() if end_day else None,
            "total_active_seconds": total_active,
            "total_idle_seconds": total_idle,
            "top_apps": _top_n(top_apps),
            "top_domains": _top_n(top_domains),
            "excel_breakdown": _top_n(workbooks),
            "category_breakdown": _top_n(categories),
            "remote_desktop_seconds": rdp_seconds,
            "lock_screen_seconds": lock_screen_seconds,
            "context_switches": switches,
            "timeline": intervals,
            "activity_rollups": self._build_activity_rollups(intervals),
            "teams_breakdown": self._build_teams_breakdown(intervals),
        }

    def save_setting(self, key: str, value) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)),
            )

    def get_setting(self, key: str, default=None):
        with self.db.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(row["value"])

    def list_settings(self) -> dict:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows}

    def get_rule_candidate_queue(self) -> list[dict]:
        raw = self.get_setting("rule_candidate_queue", default=[])
        if not isinstance(raw, list):
            return []
        out: list[dict] = []
        seen: set[tuple[str, str, str]] = set()
        for item in raw:
            if not isinstance(item, dict):
                continue
            field = str(item.get("field", "")).strip()
            match_type = str(item.get("match_type", "equals")).strip() or "equals"
            pattern = str(item.get("pattern", "")).strip()
            category = normalize_category(str(item.get("category", "Neutral")).strip() or "Neutral")
            if not field or not pattern:
                continue
            key = (field, match_type, pattern.lower())
            if key in seen:
                continue
            seen.add(key)
            out.append({"field": field, "match_type": match_type, "pattern": pattern, "category": category})
        return out

    def save_rule_candidate_queue(self, items: list[dict]) -> None:
        # Persist deduplicated queue so candidates survive restarts and day changes.
        dedup: list[dict] = []
        seen: set[tuple[str, str, str]] = set()
        for item in items:
            field = str(item.get("field", "")).strip()
            match_type = str(item.get("match_type", "equals")).strip() or "equals"
            pattern = str(item.get("pattern", "")).strip()
            category = normalize_category(str(item.get("category", "Neutral")).strip() or "Neutral")
            if not field or not pattern:
                continue
            key = (field, match_type, pattern.lower())
            if key in seen:
                continue
            seen.add(key)
            dedup.append({"field": field, "match_type": match_type, "pattern": pattern, "category": category})
        self.save_setting("rule_candidate_queue", dedup)

    def upsert_rule(self, rule: Rule) -> int:
        with self.db.connect() as conn:
            if rule.id is None:
                cur = conn.execute(
                    "INSERT INTO rules(enabled,priority,field,pattern,category,match_type) VALUES(?,?,?,?,?,?)",
                    (1 if rule.enabled else 0, rule.priority, rule.field, rule.pattern, rule.category, rule.match_type),
                )
                return int(cur.lastrowid)
            conn.execute(
                """
                UPDATE rules
                SET enabled=?, priority=?, field=?, pattern=?, category=?, match_type=?
                WHERE id=?
                """,
                (1 if rule.enabled else 0, rule.priority, rule.field, rule.pattern, rule.category, rule.match_type, rule.id),
            )
            return rule.id

    def delete_rule(self, rule_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))

    def delete_intervals_for_day(self, day: date) -> int:
        start = datetime.combine(day, datetime.min.time()).astimezone().isoformat()
        end = datetime.combine(day + timedelta(days=1), datetime.min.time()).astimezone().isoformat()
        with self.db.connect() as conn:
            cur = conn.execute(
                "DELETE FROM intervals WHERE end_time > ? AND start_time < ?",
                (start, end),
            )
            return int(cur.rowcount or 0)

    def delete_all_intervals(self) -> int:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM intervals")
            return int(cur.rowcount or 0)

    def list_rules(self) -> list[Rule]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM rules ORDER BY priority ASC, id ASC").fetchall()
        return [
            Rule(
                id=r["id"],
                enabled=bool(r["enabled"]),
                priority=r["priority"],
                field=r["field"],
                pattern=r["pattern"],
                category=r["category"],
                match_type=r["match_type"],
            )
            for r in rows
        ]

    def ensure_default_rules(self) -> None:
        existing = self.list_rules()
        existing_keys = {(r.field, r.match_type, r.pattern.lower(), r.category) for r in existing}
        next_priority = (max((r.priority for r in existing), default=-1) + 1)

        for rule in suggested_default_rules():
            key = (rule.field, rule.match_type, rule.pattern.lower(), rule.category)
            if key in existing_keys:
                continue
            rule.priority = next_priority
            self.upsert_rule(rule)
            next_priority += 1

    def normalize_legacy_categories(self) -> int:
        with self.db.connect() as conn:
            updated = 0
            for old, new in LEGACY_TO_NEW.items():
                cur = conn.execute("UPDATE intervals SET category=? WHERE category=?", (new, old))
                updated += int(cur.rowcount or 0)
                cur2 = conn.execute("UPDATE rules SET category=? WHERE category=?", (new, old))
                updated += int(cur2.rowcount or 0)
        return updated

    def recategorize_unknown_intervals(self, engine: RuleEngine) -> int:
        return self.recategorize_intervals(engine, only_unknown=True)

    def recategorize_intervals(self, engine: RuleEngine, only_unknown: bool = False) -> int:
        with self.db.connect() as conn:
            where_clause = "WHERE category IS NULL OR category = '' OR category = 'Unknown'" if only_unknown else ""
            rows = conn.execute(
                f"""
                SELECT id,start_time,process_name,app_name,exe_path,window_title,excel_workbook_path,domain,url,
                       teams_context_type,teams_context_name,is_remote_desktop,rdp_confidence,category,category_source
                FROM intervals
                {where_clause}
                """
            ).fetchall()
            updated = 0
            for row in rows:
                ctx = ActivityContext(
                    timestamp=datetime.fromisoformat(row["start_time"]),
                    process_name=row["process_name"] or "",
                    app_name=row["app_name"] or "",
                    exe_path=row["exe_path"],
                    window_title=row["window_title"],
                    excel_workbook_path=row["excel_workbook_path"],
                    domain=row["domain"],
                    url=row["url"],
                    teams_context_type=row["teams_context_type"],
                    teams_context_name=row["teams_context_name"],
                    is_remote_desktop=bool(row["is_remote_desktop"]),
                    rdp_confidence=float(row["rdp_confidence"] or 0.0),
                )
                category, source = engine.categorize(ctx)
                prev_category = row["category"] or "Unknown"
                prev_source = row["category_source"] or "default"
                if category != prev_category or source != prev_source:
                    conn.execute(
                        "UPDATE intervals SET category=?, category_source=? WHERE id=?",
                        (category, source, row["id"]),
                    )
                    updated += 1
        return updated

    @staticmethod
    def _build_activity_rollups(intervals: list[dict]) -> list[dict]:
        grouped: dict[tuple, dict] = {}
        for row in intervals:
            start = datetime.fromisoformat(row["start_time"])
            end = datetime.fromisoformat(row["end_time"])
            secs = max(0.0, (end - start).total_seconds())
            key = (
                row["app_name"],
                row["process_name"],
                row["category"],
                bool(row["is_idle"]),
                bool(row["is_remote_desktop"]),
                row.get("domain") or "",
                row.get("excel_workbook_path") or "",
                row.get("teams_context_type") or "",
                row.get("teams_context_name") or "",
                row.get("window_title") or "",
            )
            item = grouped.get(key)
            if item is None:
                item = {
                    "app_name": row["app_name"],
                    "process_name": row["process_name"],
                    "category": row["category"],
                    "is_idle": bool(row["is_idle"]),
                    "is_remote_desktop": bool(row["is_remote_desktop"]),
                    "domain": row.get("domain"),
                    "excel_workbook_path": row.get("excel_workbook_path"),
                    "teams_context_type": row.get("teams_context_type"),
                    "teams_context_name": row.get("teams_context_name"),
                    "window_title": row.get("window_title"),
                    "total_seconds": 0.0,
                    "sessions": [],
                }
                grouped[key] = item
            item["total_seconds"] += secs
            item["sessions"].append({"start_time": row["start_time"], "end_time": row["end_time"], "seconds": secs})

        return sorted(grouped.values(), key=lambda x: x["total_seconds"], reverse=True)

    @staticmethod
    def _build_teams_breakdown(intervals: list[dict]) -> list[dict]:
        totals: defaultdict[str, float] = defaultdict(float)
        for row in intervals:
            if row.get("is_idle"):
                continue
            process = (row.get("process_name") or "").lower()
            app = (row.get("app_name") or "").lower()
            category = (row.get("category") or "").lower()
            is_teams = ("teams" in process) or ("teams" in app) or (category == "meetings")
            if not is_teams:
                continue
            start = datetime.fromisoformat(row["start_time"])
            end = datetime.fromisoformat(row["end_time"])
            secs = max(0.0, (end - start).total_seconds())
            label = row.get("teams_context_name") or row.get("window_title") or "Unknown Teams Context"
            totals[label] += secs
        return [{"name": k, "seconds": v} for k, v in sorted(totals.items(), key=lambda x: x[1], reverse=True)]

    def export_day_csv(self, day: date, path: Path) -> None:
        import csv

        rows = self.list_intervals_for_day(day)
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    def export_day_json(self, day: date, path: Path) -> None:
        payload = {
            "summary": self.daily_summary(day),
            "intervals": self.list_intervals_for_day(day),
        }
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def save_daily_summary_cache(self, day: date) -> None:
        payload = self.daily_summary(day)
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_summary_cache(summary_date, payload, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(summary_date) DO UPDATE
                SET payload=excluded.payload, updated_at=excluded.updated_at
                """,
                (
                    day.isoformat(),
                    json.dumps(payload),
                    datetime.now().astimezone().isoformat(),
                ),
            )


def _top_n(source: defaultdict[str, float], n: int = 10) -> list[dict]:
    return [{"name": k, "seconds": v} for k, v in sorted(source.items(), key=lambda x: x[1], reverse=True)[:n]]


def _is_lock_row(row: dict) -> bool:
    app = (row.get("app_name") or "").strip().lower()
    process = (row.get("process_name") or "").strip().lower()
    title = (row.get("window_title") or "").strip().lower()
    if process == "lockscreen":
        return True
    if app in {"lock screen", "locked"}:
        return True
    if "lock" in app and "screen" in app:
        return True
    return title == "locked"
