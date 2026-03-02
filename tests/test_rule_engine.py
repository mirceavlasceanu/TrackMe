from datetime import datetime

from core.models import ActivityContext, Rule
from core.rules import RuleEngine


def test_first_match_wins():
    rules = [
        Rule(id=1, enabled=True, priority=1, field="domain", pattern="youtube.com", category="Entertainment"),
        Rule(id=2, enabled=True, priority=2, field="domain", pattern="youtube.com", category="Learning"),
    ]
    engine = RuleEngine(rules)

    ctx = ActivityContext(
        timestamp=datetime.now().astimezone(),
        process_name="chrome.exe",
        app_name="Google Chrome",
        domain="youtube.com",
    )
    category, source = engine.categorize(ctx)
    assert category == "Entertainment"
    assert source == "rule:1"


def test_builtin_fallback_category_when_no_user_rule():
    engine = RuleEngine([])
    ctx = ActivityContext(
        timestamp=datetime.now().astimezone(),
        process_name="teams.exe",
        app_name="Microsoft Teams",
        domain=None,
    )
    category, source = engine.categorize(ctx)
    assert category == "Meetings"
    assert source.startswith("builtin:auto:")
