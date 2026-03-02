from __future__ import annotations

from dataclasses import dataclass

from core.models import FocusBreakdown


@dataclass(frozen=True)
class FocusWeights:
    idle_penalty_max: float = 30.0
    switching_penalty_max: float = 20.0
    distraction_penalty_max: float = 20.0
    focus_block_bonus_max: float = 15.0
    work_learning_bonus_max: float = 15.0


def bounded_weights(raw: dict) -> FocusWeights:
    def cap(name: str, lo: float, hi: float, default: float) -> float:
        try:
            value = float(raw.get(name, default))
        except (TypeError, ValueError):
            value = default
        return max(lo, min(hi, value))

    return FocusWeights(
        idle_penalty_max=cap("idle_penalty_max", 0.0, 50.0, 30.0),
        switching_penalty_max=cap("switching_penalty_max", 0.0, 40.0, 20.0),
        distraction_penalty_max=cap("distraction_penalty_max", 0.0, 40.0, 20.0),
        focus_block_bonus_max=cap("focus_block_bonus_max", 0.0, 30.0, 15.0),
        work_learning_bonus_max=cap("work_learning_bonus_max", 0.0, 30.0, 15.0),
    )


def calculate_focus_score(
    active_seconds: float,
    idle_seconds: float,
    context_switches: int,
    distracting_seconds_in_working_hours: float,
    sustained_focus_blocks: int,
    work_learning_seconds: float,
    weights: FocusWeights | None = None,
) -> FocusBreakdown:
    weights = weights or FocusWeights()
    total = max(1.0, active_seconds + idle_seconds)
    productive_active = max(1.0, active_seconds)

    idle_ratio = idle_seconds / total
    switching_rate_per_hour = context_switches / max(1.0, active_seconds / 3600.0)
    distraction_ratio = distracting_seconds_in_working_hours / productive_active
    work_learning_ratio = work_learning_seconds / productive_active

    out = FocusBreakdown()
    out.idle_penalty = weights.idle_penalty_max * min(1.0, idle_ratio / 0.4)
    out.switching_penalty = weights.switching_penalty_max * min(1.0, switching_rate_per_hour / 60.0)
    out.distraction_penalty = weights.distraction_penalty_max * min(1.0, distraction_ratio / 0.3)
    out.focus_block_bonus = weights.focus_block_bonus_max * min(1.0, sustained_focus_blocks / 4.0)
    out.work_learning_bonus = weights.work_learning_bonus_max * min(1.0, work_learning_ratio / 0.8)

    out.score = out.base - out.idle_penalty - out.switching_penalty - out.distraction_penalty
    out.score += out.focus_block_bonus + out.work_learning_bonus
    out.score = max(0.0, min(100.0, out.score))
    out.notes = [
        f"Idle ratio: {idle_ratio:.1%}",
        f"Switches/hour: {switching_rate_per_hour:.1f}",
        f"Distraction ratio (working hours): {distraction_ratio:.1%}",
        f"Work+Learning ratio: {work_learning_ratio:.1%}",
        f"Sustained focus blocks: {sustained_focus_blocks}",
    ]
    return out
