from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional

from core.models import ActivityContext, IntervalRecord, PrivacyMode, TrackingState
from core.privacy import apply_privacy, sanitize_text
from core.rules import RuleEngine


@dataclass
class Snapshot:
    context: ActivityContext
    is_idle: bool
    privacy_mode: PrivacyMode


class IntervalAggregator:
    def __init__(self, rule_engine: RuleEngine):
        self.rule_engine = rule_engine
        self.state: Optional[TrackingState] = None

    def start(self, start_time: datetime) -> None:
        self.state = TrackingState(started_at=start_time)

    def stop(self, at: datetime) -> list[IntervalRecord]:
        if self.state is None:
            return []
        result = self._close_open_interval(at)
        self.state = None
        return result

    def process(self, snapshot: Snapshot) -> list[IntervalRecord]:
        if self.state is None:
            self.start(snapshot.context.timestamp)

        assert self.state is not None
        out: list[IntervalRecord] = []

        current_ctx = self.state.current_context
        if current_ctx is None:
            category, source = self.rule_engine.categorize(snapshot.context)
            self.state.current_context = snapshot.context
            self.state.current_interval_start = snapshot.context.timestamp
            self.state.is_idle = snapshot.is_idle
            self.state.privacy_mode = snapshot.privacy_mode
            self.state.current_category = category
            self.state.current_category_source = source
            return out

        if self._crossed_midnight(self.state.current_interval_start, snapshot.context.timestamp):
            midnight = datetime.combine(snapshot.context.timestamp.date(), time.min, snapshot.context.timestamp.tzinfo)
            out.extend(self._close_open_interval(midnight))
            self.state.current_interval_start = midnight

        should_split = (
            self._is_context_change(current_ctx, snapshot.context)
            or (self.state.is_idle != snapshot.is_idle)
            or (self.state.privacy_mode != snapshot.privacy_mode)
        )

        if should_split:
            out.extend(self._close_open_interval(snapshot.context.timestamp))
            category, source = self.rule_engine.categorize(snapshot.context)
            self.state.current_context = snapshot.context
            self.state.current_interval_start = snapshot.context.timestamp
            self.state.is_idle = snapshot.is_idle
            self.state.privacy_mode = snapshot.privacy_mode
            self.state.current_category = category
            self.state.current_category_source = source

        return out

    def _close_open_interval(self, end_time: datetime) -> list[IntervalRecord]:
        assert self.state is not None
        if self.state.current_context is None or self.state.current_interval_start is None:
            return []

        if end_time <= self.state.current_interval_start:
            return []

        ctx = self.state.current_context
        sanitized_url, sanitized_title = apply_privacy(self.state.privacy_mode, ctx.url, ctx.window_title)
        sanitized_teams_name = sanitize_text(self.state.privacy_mode, ctx.teams_context_name)
        interval = IntervalRecord(
            start_time=self.state.current_interval_start,
            end_time=end_time,
            is_idle=self.state.is_idle,
            app_name=ctx.app_name,
            process_name=ctx.process_name,
            exe_path=ctx.exe_path,
            window_title=sanitized_title,
            excel_workbook_path=ctx.excel_workbook_path,
            browser_name=ctx.browser_name,
            url=sanitized_url,
            domain=ctx.domain,
            teams_context_type=ctx.teams_context_type,
            teams_context_name=sanitized_teams_name,
            is_remote_desktop=ctx.is_remote_desktop,
            rdp_confidence=ctx.rdp_confidence,
            category=self.state.current_category,
            category_source=self.state.current_category_source,
        )
        return [interval]

    @staticmethod
    def _is_context_change(a: ActivityContext, b: ActivityContext) -> bool:
        return (
            a.process_name != b.process_name
            or a.window_title != b.window_title
            or a.excel_workbook_path != b.excel_workbook_path
            or a.domain != b.domain
            or a.url != b.url
            or a.teams_context_type != b.teams_context_type
            or a.teams_context_name != b.teams_context_name
            or a.is_remote_desktop != b.is_remote_desktop
        )

    @staticmethod
    def _crossed_midnight(start: Optional[datetime], current: datetime) -> bool:
        if start is None:
            return False
        return start.date() != current.date()
