from datetime import datetime, timedelta

from core.interval_aggregator import IntervalAggregator, Snapshot
from core.models import ActivityContext, PrivacyMode
from core.rules import RuleEngine


def _ctx(ts: datetime, app: str = "A", proc: str = "a.exe", title: str = "one") -> ActivityContext:
    return ActivityContext(
        timestamp=ts,
        process_name=proc,
        app_name=app,
        window_title=title,
    )


def test_interval_aggregation_on_context_change():
    agg = IntervalAggregator(RuleEngine([]))
    t0 = datetime.now().astimezone().replace(microsecond=0)
    t1 = t0 + timedelta(seconds=2)

    out1 = agg.process(Snapshot(_ctx(t0, app="A"), False, PrivacyMode.DOMAIN_ONLY))
    assert out1 == []

    out2 = agg.process(Snapshot(_ctx(t1, app="B", title="two"), False, PrivacyMode.DOMAIN_ONLY))
    assert len(out2) == 1
    assert out2[0].app_name == "A"
    assert out2[0].start_time == t0
    assert out2[0].end_time == t1


def test_interval_split_on_idle_change():
    agg = IntervalAggregator(RuleEngine([]))
    t0 = datetime.now().astimezone().replace(microsecond=0)
    t1 = t0 + timedelta(seconds=5)

    agg.process(Snapshot(_ctx(t0), False, PrivacyMode.DOMAIN_ONLY))
    out = agg.process(Snapshot(_ctx(t1), True, PrivacyMode.DOMAIN_ONLY))

    assert len(out) == 1
    assert out[0].is_idle is False


def test_interval_split_on_privacy_change():
    agg = IntervalAggregator(RuleEngine([]))
    t0 = datetime.now().astimezone().replace(microsecond=0)
    t1 = t0 + timedelta(seconds=5)

    agg.process(Snapshot(_ctx(t0), False, PrivacyMode.FULL))
    out = agg.process(Snapshot(_ctx(t1), False, PrivacyMode.HASHED))

    assert len(out) == 1


def test_interval_split_on_midnight():
    agg = IntervalAggregator(RuleEngine([]))
    t0 = datetime(2026, 1, 1, 23, 59, 58).astimezone()
    t1 = datetime(2026, 1, 2, 0, 0, 2).astimezone()

    agg.process(Snapshot(_ctx(t0), False, PrivacyMode.DOMAIN_ONLY))
    out = agg.process(Snapshot(_ctx(t1), False, PrivacyMode.DOMAIN_ONLY))

    assert len(out) == 1
