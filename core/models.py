from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class PrivacyMode(str, Enum):
    FULL = "full_url"
    DOMAIN_ONLY = "domain_only"
    HASHED = "hashed"


@dataclass(frozen=True)
class ActivityContext:
    timestamp: datetime
    process_name: str
    app_name: str
    exe_path: Optional[str] = None
    window_title: Optional[str] = None
    excel_workbook_path: Optional[str] = None
    excel_sheet_name: Optional[str] = None
    browser_name: Optional[str] = None
    url: Optional[str] = None
    domain: Optional[str] = None
    teams_context_type: Optional[str] = None
    teams_context_name: Optional[str] = None
    is_remote_desktop: bool = False
    rdp_confidence: float = 0.0


@dataclass(frozen=True)
class IntervalRecord:
    start_time: datetime
    end_time: datetime
    is_idle: bool
    app_name: str
    process_name: str
    exe_path: Optional[str]
    window_title: Optional[str]
    excel_workbook_path: Optional[str]
    browser_name: Optional[str]
    url: Optional[str]
    domain: Optional[str]
    is_remote_desktop: bool
    rdp_confidence: float
    category: str
    category_source: str
    teams_context_type: Optional[str] = None
    teams_context_name: Optional[str] = None


@dataclass
class Rule:
    id: Optional[int]
    enabled: bool
    priority: int
    field: str
    pattern: str
    category: str
    match_type: str = "contains"


@dataclass
class TrackingState:
    started_at: datetime
    current_context: Optional[ActivityContext] = None
    current_interval_start: Optional[datetime] = None
    is_idle: bool = False
    privacy_mode: PrivacyMode = PrivacyMode.DOMAIN_ONLY
    current_category: str = "Unknown"
    current_category_source: str = "default"


@dataclass
class FocusBreakdown:
    base: float = 100.0
    idle_penalty: float = 0.0
    switching_penalty: float = 0.0
    distraction_penalty: float = 0.0
    focus_block_bonus: float = 0.0
    work_learning_bonus: float = 0.0
    score: float = 100.0
    notes: list[str] = field(default_factory=list)
