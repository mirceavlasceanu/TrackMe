from core.focus import calculate_focus_score


def test_focus_score_bounds_and_breakdown():
    out = calculate_focus_score(
        active_seconds=6 * 3600,
        idle_seconds=3600,
        context_switches=120,
        distracting_seconds_in_working_hours=1800,
        sustained_focus_blocks=2,
        work_learning_seconds=5 * 3600,
    )
    assert 0 <= out.score <= 100
    assert out.idle_penalty > 0
    assert out.work_learning_bonus > 0
