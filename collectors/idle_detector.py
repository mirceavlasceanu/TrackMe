from __future__ import annotations

from dataclasses import dataclass

from utils.win32 import get_idle_seconds


@dataclass(frozen=True)
class IdleState:
    idle_seconds: float
    is_idle: bool
    is_away: bool


class IdleDetector:
    def __init__(self, idle_threshold_seconds: int = 120, away_threshold_seconds: int = 600):
        self.idle_threshold_seconds = idle_threshold_seconds
        self.away_threshold_seconds = away_threshold_seconds

    def get_state(self) -> IdleState:
        secs = get_idle_seconds()
        return IdleState(
            idle_seconds=secs,
            is_idle=secs >= self.idle_threshold_seconds,
            is_away=secs >= self.away_threshold_seconds,
        )
