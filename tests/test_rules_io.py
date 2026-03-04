from core.models import Rule
from core.rules import export_rules_any, import_rules_any, merge_rules


def test_merge_rules_matches_by_field_match_pattern():
    existing = [
        Rule(id=1, enabled=True, priority=0, field="domain", match_type="equals", pattern="example.com", category="Neutral"),
        Rule(id=2, enabled=True, priority=1, field="process", match_type="equals", pattern="chrome.exe", category="Other Work"),
    ]
    imported = [
        Rule(id=None, enabled=True, priority=10, field="domain", match_type="equals", pattern="example.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=11, field="domain", match_type="equals", pattern="news.ycombinator.com", category="Focus Work"),
    ]

    merged = merge_rules(existing, imported)
    by_key = {(r.field, r.match_type, r.pattern): r for r in merged}
    assert by_key[("domain", "equals", "example.com")].category == "Focus Work"
    assert ("domain", "equals", "news.ycombinator.com") in by_key
    assert len(merged) == 3


def test_export_import_rules_csv_roundtrip(tmp_path):
    rules = [
        Rule(id=3, enabled=True, priority=0, field="domain", match_type="equals", pattern="example.com", category="Focus Work"),
        Rule(id=4, enabled=False, priority=1, field="process", match_type="contains", pattern="teams", category="Other Work"),
    ]
    path = tmp_path / "rules.csv"
    export_rules_any(path, rules)
    loaded = import_rules_any(path)
    assert len(loaded) == 2
    assert loaded[0].field == "domain"
    assert loaded[1].enabled is False
