from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from PySide6.QtCore import QThread, Signal

from collectors.active_window_collector import ActiveWindowCollector
from collectors.browser_collector import BrowserCollector
from collectors.excel_collector import ExcelCollector
from collectors.idle_detector import IdleDetector
from collectors.lock_screen_detector import LockScreenDetector
from collectors.rdp_detector import RemoteDesktopDetector
from collectors.teams_collector import TeamsCollector
from core.focus import bounded_weights, calculate_focus_score
from core.interval_aggregator import IntervalAggregator, Snapshot
from core.models import ActivityContext, IntervalRecord, PrivacyMode
from core.categories import is_bonus_focus_category, is_distracting_category, normalize_category
from core.rules import RuleEngine
from core.simulation import SimulationContextGenerator
from core.working_hours import is_within_working_hours, parse_working_hours
from services.url_providers.title_provider import TitleHeuristicUrlProvider
from services.url_providers.uia_provider import UIAutomationUrlProvider
from storage.repository import Repository

logger = logging.getLogger(__name__)


@dataclass
class _LiveDaySummary:
    total_active_seconds: float = 0.0
    total_idle_seconds: float = 0.0
    remote_desktop_seconds: float = 0.0
    lock_screen_seconds: float = 0.0
    top_apps: defaultdict[str, float] = field(default_factory=lambda: defaultdict(float))
    top_domains: defaultdict[str, float] = field(default_factory=lambda: defaultdict(float))
    excel_breakdown: defaultdict[str, float] = field(default_factory=lambda: defaultdict(float))
    category_breakdown: defaultdict[str, float] = field(default_factory=lambda: defaultdict(float))
    context_switches: int = 0
    _prev_sig: tuple | None = None
    timeline: list[dict] = field(default_factory=list)

    def add_interval(self, row: dict) -> None:
        start = datetime.fromisoformat(row["start_time"])
        end = datetime.fromisoformat(row["end_time"])
        secs = max(0.0, (end - start).total_seconds())
        if secs <= 0:
            return

        if row["is_idle"]:
            self.total_idle_seconds += secs
        else:
            self.total_active_seconds += secs
        self.top_apps[row["app_name"]] += secs
        if row.get("domain"):
            self.top_domains[row["domain"]] += secs
        if row.get("excel_workbook_path"):
            self.excel_breakdown[row["excel_workbook_path"]] += secs
        self.category_breakdown[row["category"]] += secs
        if row["is_remote_desktop"]:
            self.remote_desktop_seconds += secs
        if _is_lock_row(row):
            self.lock_screen_seconds += secs

        sig = (
            row.get("process_name"),
            row.get("window_title"),
            row.get("domain"),
            row.get("excel_workbook_path"),
            bool(row.get("is_idle")),
        )
        if self._prev_sig is not None and sig != self._prev_sig:
            self.context_switches += 1
        self._prev_sig = sig
        self.timeline.append(row)

    def to_summary(self, day: date) -> dict:
        return {
            "day": day.isoformat(),
            "start_day": day.isoformat(),
            "end_day": day.isoformat(),
            "total_active_seconds": self.total_active_seconds,
            "total_idle_seconds": self.total_idle_seconds,
            "top_apps": _top_n(self.top_apps),
            "top_domains": _top_n(self.top_domains),
            "excel_breakdown": _top_n(self.excel_breakdown),
            "category_breakdown": _top_n(self.category_breakdown),
            "remote_desktop_seconds": self.remote_desktop_seconds,
            "lock_screen_seconds": self.lock_screen_seconds,
            "context_switches": self.context_switches,
            "timeline": list(self.timeline),
            "activity_rollups": [],
            "teams_breakdown": [],
        }


class TrackingWorker(QThread):
    activity_changed = Signal(dict)
    summary_updated = Signal(dict)
    reminder = Signal(str)
    status = Signal(str)
    rule_candidate = Signal(dict)

    def __init__(self, repo: Repository, settings: dict, rule_engine: RuleEngine):
        super().__init__()
        self.repo = repo
        self.settings = settings
        self.rule_engine = rule_engine
        self._running = False

        self.active_window = ActiveWindowCollector()
        self.idle = IdleDetector(
            idle_threshold_seconds=settings["idle_threshold_seconds"],
            away_threshold_seconds=settings["away_threshold_seconds"],
        )
        self.excel = ExcelCollector()
        self.lock_screen = LockScreenDetector()
        self.rdp = RemoteDesktopDetector()
        self.teams = TeamsCollector()
        self._uia_provider = UIAutomationUrlProvider()
        self._title_provider = TitleHeuristicUrlProvider()
        self.browser = BrowserCollector([self._uia_provider, self._title_provider])
        self.sim = SimulationContextGenerator()
        self.aggregator = IntervalAggregator(rule_engine)
        self._last_summary_emit = 0.0
        self._summary_emit_interval_seconds = 10.0
        existing_rules = self.repo.list_rules()
        self._known_rule_candidates = {
            (r.field, (r.pattern or "").lower()) for r in existing_rules if r.field in {"process", "domain"}
        }
        self._pending_rule_candidates: set[tuple[str, str]] = set()
        self._live_day = datetime.now().date()
        self._live_summary = _LiveDaySummary()
        self._refresh_exclusion_sets()

    def collector_status(self) -> dict:
        return {
            "excel_com": self.excel._com is not None,
            "uia_url_provider": getattr(self._uia_provider, "_uia", None) is not None,
            "title_url_fallback": True,
            "teams_context": True,
            "simulation_mode": bool(self.settings.get("simulation_mode")),
        }

    def stop_tracking(self) -> None:
        self._running = False

    def run(self) -> None:
        self._running = True
        poll = self.settings["poll_interval_seconds"]
        self.status.emit("running")
        self.aggregator.start(datetime.now().astimezone())
        self._seed_live_summary(self._live_day)

        while self._running:
            try:
                current_day = datetime.now().date()
                if current_day != self._live_day:
                    self._live_day = current_day
                    self._seed_live_summary(current_day)

                snapshot = self._build_snapshot()
                new_intervals = self.aggregator.process(snapshot)
                self.repo.insert_intervals(new_intervals)
                self._ingest_intervals(new_intervals)
                self._emit_live(snapshot)
                now_ts = time.time()
                if now_ts - self._last_summary_emit >= self._summary_emit_interval_seconds:
                    self._emit_summary()
                    self._last_summary_emit = now_ts
            except Exception as exc:
                logger.exception("Tracker loop failed: %s", exc)
            time.sleep(poll)

        tail = self.aggregator.stop(datetime.now().astimezone())
        self.repo.insert_intervals(tail)
        self._ingest_intervals(tail)
        self.status.emit("stopped")

    def _seed_live_summary(self, day: date) -> None:
        self._live_summary = _LiveDaySummary()
        for row in self.repo.list_intervals_for_day(day):
            self._live_summary.add_interval(row)

    def _ingest_intervals(self, intervals: list[IntervalRecord]) -> None:
        for interval in intervals:
            if interval.start_time.date() != self._live_day:
                continue
            self._live_summary.add_interval(_interval_to_row(interval))

    def _build_snapshot(self) -> Snapshot:
        now = datetime.now().astimezone()
        idle_state = self.idle.get_state()
        privacy_mode = PrivacyMode(self.settings["privacy_mode"])

        if self.settings.get("simulation_mode"):
            ctx = self.sim.next_context()
            return Snapshot(context=ctx, is_idle=idle_state.is_idle, privacy_mode=privacy_mode)

        if self.lock_screen.is_locked():
            ctx = ActivityContext(
                timestamp=now,
                process_name="lockscreen",
                app_name="Lock Screen",
                window_title="Locked",
            )
            return Snapshot(context=ctx, is_idle=True, privacy_mode=privacy_mode)

        win = self.active_window.collect()
        if win is None:
            ctx = ActivityContext(
                timestamp=now,
                process_name="unknown",
                app_name="Unknown",
                window_title=None,
            )
            return Snapshot(context=ctx, is_idle=idle_state.is_idle, privacy_mode=privacy_mode)

        window_title = win.window_title if self.settings.get("capture_window_title", True) else None
        excel_path = None
        excel_sheet = None
        browser_name = None
        url = None
        domain = None
        teams_context_type = None
        teams_context_name = None

        if win.process_name.lower() == "excel.exe":
            x = self.excel.collect(win.window_title)
            excel_path = x.workbook_path
            excel_sheet = x.sheet_name if self.settings.get("capture_excel_sheet") else None

        if "teams" in win.process_name.lower() or "teams" in win.app_name.lower():
            t = self.teams.collect(win.window_title)
            teams_context_type = t.context_type
            teams_context_name = t.context_name

        if self.browser.is_browser(win.process_name):
            b = self.browser.collect(win.process_name, win.window_title, win.hwnd)
            browser_name = b.browser_name
            url = b.url
            domain = b.domain

        rdp = self.rdp.detect(win.process_name, win.window_title)

        ctx = ActivityContext(
            timestamp=now,
            process_name=win.process_name,
            app_name=win.app_name,
            exe_path=win.exe_path,
            window_title=window_title,
            excel_workbook_path=excel_path,
            excel_sheet_name=excel_sheet,
            browser_name=browser_name,
            url=url,
            domain=domain,
            teams_context_type=teams_context_type,
            teams_context_name=teams_context_name,
            is_remote_desktop=rdp.is_remote_desktop,
            rdp_confidence=rdp.confidence,
        )

        if self._is_excluded(ctx):
            ctx = ActivityContext(
                timestamp=ctx.timestamp,
                process_name="excluded",
                app_name="Excluded",
                window_title="Excluded",
            )

        return Snapshot(context=ctx, is_idle=idle_state.is_idle, privacy_mode=privacy_mode)

    def _refresh_exclusion_sets(self) -> None:
        self._excluded_apps = {a.strip().lower() for a in self.settings.get("excluded_apps", []) if a.strip()}
        self._excluded_domains = {d.strip().lower() for d in self.settings.get("excluded_domains", []) if d.strip()}
        self._excluded_workbook_prefixes = [
            p.strip().lower() for p in self.settings.get("excluded_workbook_paths", []) if p.strip()
        ]

    def _is_excluded(self, ctx: ActivityContext) -> bool:
        if ctx.process_name.lower() in self._excluded_apps:
            return True
        if (ctx.domain or "").lower() in self._excluded_domains:
            return True
        wb = (ctx.excel_workbook_path or "").lower()
        return any(wb.startswith(p) for p in self._excluded_workbook_prefixes)

    def _emit_live(self, snapshot: Snapshot) -> None:
        category, _ = self.rule_engine.categorize(snapshot.context)
        category = normalize_category(category)
        if self.settings.get("auto_add_rule_candidates", True):
            self._auto_add_rule_candidates(snapshot.context, category)
        payload = {
            "is_idle": snapshot.is_idle,
            "app": snapshot.context.app_name,
            "title": snapshot.context.window_title,
            "domain": snapshot.context.domain,
            "workbook": snapshot.context.excel_workbook_path,
            "category": category,
            "is_remote_desktop": snapshot.context.is_remote_desktop,
            "teams_context_name": snapshot.context.teams_context_name,
            "teams_context_type": snapshot.context.teams_context_type,
        }
        self.activity_changed.emit(payload)

        work_cfg = parse_working_hours(self.settings.get("working_hours", {}))
        if is_distracting_category(category) and is_within_working_hours(snapshot.context.timestamp, work_cfg):
            self.reminder.emit(f"Reminder: {category} opened during configured working hours.")

    def _auto_add_rule_candidates(self, ctx: ActivityContext, category: str) -> None:
        if ctx.process_name.lower() in {"unknown", "excluded", "lockscreen"}:
            return
        candidates: list[tuple[str, str]] = []
        proc = (ctx.process_name or "").strip().lower()
        dom = (ctx.domain or "").strip().lower()
        if proc:
            candidates.append(("process", proc))
        if dom and "@" not in dom:
            candidates.append(("domain", dom))

        for field, pattern in candidates:
            key = (field, pattern)
            if key in self._known_rule_candidates or key in self._pending_rule_candidates:
                continue
            self._pending_rule_candidates.add(key)
            self.rule_candidate.emit(
                {
                    "field": field,
                    "pattern": pattern,
                    "category": category if category != "Neutral" else "Neutral",
                    "match_type": "equals",
                }
            )

    def _emit_summary(self) -> None:
        day = self._live_day
        summary = self._live_summary.to_summary(day)

        focus_blocks = 0
        for row in summary["timeline"]:
            if row["is_idle"]:
                continue
            start = datetime.fromisoformat(row["start_time"])
            end = datetime.fromisoformat(row["end_time"])
            if (end - start).total_seconds() >= 1500:
                focus_blocks += 1

        work_learning = 0.0
        distract = 0.0
        working_cfg = parse_working_hours(self.settings.get("working_hours", {}))
        for row in summary["timeline"]:
            start = datetime.fromisoformat(row["start_time"])
            end = datetime.fromisoformat(row["end_time"])
            secs = max(0.0, (end - start).total_seconds())
            if is_bonus_focus_category(row["category"]):
                work_learning += secs
            if is_distracting_category(row["category"]) and is_within_working_hours(start, working_cfg):
                distract += secs

        weights = bounded_weights(self.settings.get("focus_weights", {}))
        breakdown = calculate_focus_score(
            active_seconds=summary["total_active_seconds"],
            idle_seconds=summary["total_idle_seconds"],
            context_switches=summary["context_switches"],
            distracting_seconds_in_working_hours=distract,
            sustained_focus_blocks=focus_blocks,
            work_learning_seconds=work_learning,
            weights=weights,
        )

        summary["focus_score"] = breakdown.score
        summary["focus_breakdown"] = {
            "base": breakdown.base,
            "idle_penalty": breakdown.idle_penalty,
            "switching_penalty": breakdown.switching_penalty,
            "distraction_penalty": breakdown.distraction_penalty,
            "focus_block_bonus": breakdown.focus_block_bonus,
            "work_learning_bonus": breakdown.work_learning_bonus,
            "notes": breakdown.notes,
        }
        self.summary_updated.emit(summary)


def _interval_to_row(i: IntervalRecord) -> dict:
    return {
        "start_time": i.start_time.isoformat(),
        "end_time": i.end_time.isoformat(),
        "is_idle": 1 if i.is_idle else 0,
        "app_name": i.app_name,
        "process_name": i.process_name,
        "exe_path": i.exe_path,
        "window_title": i.window_title,
        "excel_workbook_path": i.excel_workbook_path,
        "browser_name": i.browser_name,
        "url": i.url,
        "domain": i.domain,
        "teams_context_type": i.teams_context_type,
        "teams_context_name": i.teams_context_name,
        "is_remote_desktop": 1 if i.is_remote_desktop else 0,
        "rdp_confidence": i.rdp_confidence,
        "category": i.category,
        "category_source": i.category_source,
    }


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
