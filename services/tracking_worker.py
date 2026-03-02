from __future__ import annotations

import logging
import time
from datetime import datetime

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
from core.models import ActivityContext, PrivacyMode, Rule
from core.rules import RuleEngine
from core.simulation import SimulationContextGenerator
from core.working_hours import is_within_working_hours, parse_working_hours
from services.url_providers.title_provider import TitleHeuristicUrlProvider
from services.url_providers.uia_provider import UIAutomationUrlProvider
from storage.repository import Repository

logger = logging.getLogger(__name__)


class TrackingWorker(QThread):
    activity_changed = Signal(dict)
    summary_updated = Signal(dict)
    reminder = Signal(str)
    status = Signal(str)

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
        self.browser = BrowserCollector([UIAutomationUrlProvider(), TitleHeuristicUrlProvider()])
        self.sim = SimulationContextGenerator()
        self.aggregator = IntervalAggregator(rule_engine)
        self._last_summary_emit = 0.0
        self._summary_emit_interval_seconds = 10.0
        existing_rules = self.repo.list_rules()
        self._known_rule_candidates = {
            (r.field, (r.pattern or "").lower()) for r in existing_rules if r.field in {"process", "domain"}
        }
        self._next_rule_priority = max((r.priority for r in existing_rules), default=-1) + 1

    def stop_tracking(self) -> None:
        self._running = False

    def run(self) -> None:
        self._running = True
        poll = self.settings["poll_interval_seconds"]
        self.status.emit("running")
        self.aggregator.start(datetime.now().astimezone())

        while self._running:
            try:
                snapshot = self._build_snapshot()
                new_intervals = self.aggregator.process(snapshot)
                self.repo.insert_intervals(new_intervals)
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
        self.status.emit("stopped")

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
            # Lock screen should not be counted as productive app usage.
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

    def _is_excluded(self, ctx: ActivityContext) -> bool:
        if ctx.process_name.lower() in [a.lower() for a in self.settings.get("excluded_apps", [])]:
            return True
        if (ctx.domain or "").lower() in [d.lower() for d in self.settings.get("excluded_domains", [])]:
            return True
        wb = (ctx.excel_workbook_path or "").lower()
        return any(wb.startswith(p.lower()) for p in self.settings.get("excluded_workbook_paths", []))

    def _emit_live(self, snapshot: Snapshot) -> None:
        category, _ = self.rule_engine.categorize(snapshot.context)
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
        if category in {"Entertainment", "Social"} and is_within_working_hours(snapshot.context.timestamp, work_cfg):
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

        inserted_any = False
        for field, pattern in candidates:
            key = (field, pattern)
            if key in self._known_rule_candidates:
                continue
            rule = Rule(
                id=None,
                enabled=True,
                priority=self._next_rule_priority,
                field=field,
                pattern=pattern,
                category=category if category != "Unknown" else "Unknown",
                match_type="equals",
            )
            self.repo.upsert_rule(rule)
            self._known_rule_candidates.add(key)
            self._next_rule_priority += 1
            inserted_any = True
        if inserted_any:
            self.rule_engine.set_rules(self.repo.list_rules())

    def _emit_summary(self) -> None:
        day = datetime.now().date()
        summary = self.repo.daily_summary(day)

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
            if row["category"] in {"Work", "Learning"}:
                work_learning += secs
            if row["category"] in {"Entertainment", "Social"} and is_within_working_hours(start, working_cfg):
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
