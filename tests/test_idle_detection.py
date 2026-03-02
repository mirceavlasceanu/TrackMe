from collectors.idle_detector import IdleDetector


def test_idle_detector_thresholds(monkeypatch):
    monkeypatch.setattr("collectors.idle_detector.get_idle_seconds", lambda: 121.0)
    d = IdleDetector(idle_threshold_seconds=120, away_threshold_seconds=600)
    state = d.get_state()
    assert state.is_idle is True
    assert state.is_away is False


def test_idle_detector_away(monkeypatch):
    monkeypatch.setattr("collectors.idle_detector.get_idle_seconds", lambda: 900.0)
    d = IdleDetector(idle_threshold_seconds=120, away_threshold_seconds=600)
    state = d.get_state()
    assert state.is_idle is True
    assert state.is_away is True
