from __future__ import annotations

import json
import csv
from dataclasses import asdict
from pathlib import Path
from typing import Iterable, Optional

from core.categories import NEW_CATEGORIES, normalize_category
from core.models import ActivityContext, Rule

BUILTIN_CATEGORIES = list(NEW_CATEGORIES)


class RuleEngine:
    def __init__(self, rules: Iterable[Rule] | None = None):
        self.rules = sorted(list(rules or []), key=lambda r: r.priority)

    def set_rules(self, rules: Iterable[Rule]) -> None:
        self.rules = sorted(list(rules), key=lambda r: r.priority)

    def categorize(self, ctx: ActivityContext) -> tuple[str, str]:
        for rule in self.rules:
            if not rule.enabled:
                continue
            candidate = self._resolve_field(rule.field, ctx)
            if candidate is None:
                continue
            if self._match(rule.match_type, candidate, rule.pattern):
                return normalize_category(rule.category), f"rule:{rule.id if rule.id is not None else 'custom'}"
        if ctx.is_remote_desktop:
            return "Other Work", "builtin:rdp"
        builtin_category = self._categorize_builtin(ctx)
        if builtin_category is not None:
            return builtin_category
        return "Neutral", "default"

    def test_rule(self, rule: Rule, ctx: ActivityContext) -> bool:
        candidate = self._resolve_field(rule.field, ctx)
        if candidate is None:
            return False
        return self._match(rule.match_type, candidate, rule.pattern)

    @staticmethod
    def _resolve_field(field: str, ctx: ActivityContext) -> Optional[str]:
        mapping = {
            "app": ctx.app_name,
            "process": ctx.process_name,
            "domain": ctx.domain,
            "workbook": ctx.excel_workbook_path,
            "title": ctx.window_title,
            "url": ctx.url,
            "exe_path": ctx.exe_path,
        }
        return mapping.get(field)

    @staticmethod
    def _match(match_type: str, value: str, pattern: str) -> bool:
        lhs = (value or "").lower()
        rhs = (pattern or "").lower()
        if match_type == "equals":
            return lhs == rhs
        if match_type == "starts_with":
            return lhs.startswith(rhs)
        if match_type == "ends_with":
            return lhs.endswith(rhs)
        return rhs in lhs

    def _categorize_builtin(self, ctx: ActivityContext) -> tuple[str, str] | None:
        builtin_rules = _builtin_heuristic_rules()
        for idx, rule in enumerate(builtin_rules):
            candidate = self._resolve_field(rule.field, ctx)
            if candidate is None:
                continue
            if self._match(rule.match_type, candidate, rule.pattern):
                return rule.category, f"builtin:auto:{idx}"
        return None


def export_rules(path: Path, rules: Iterable[Rule]) -> None:
    data = [asdict(rule) for rule in rules]
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def import_rules(path: Path) -> list[Rule]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [Rule(**item) for item in payload]


def export_rules_csv(path: Path, rules: Iterable[Rule]) -> None:
    fieldnames = ["id", "enabled", "priority", "field", "match_type", "pattern", "category"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rules:
            writer.writerow(
                {
                    "id": "" if r.id is None else r.id,
                    "enabled": "true" if r.enabled else "false",
                    "priority": r.priority,
                    "field": r.field,
                    "match_type": r.match_type,
                    "pattern": r.pattern,
                    "category": r.category,
                }
            )


def import_rules_csv(path: Path) -> list[Rule]:
    out: list[Rule] = []
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rid_txt = (row.get("id") or "").strip()
            rid = int(rid_txt) if rid_txt else None
            enabled_txt = (row.get("enabled") or "true").strip().lower()
            enabled = enabled_txt in {"1", "true", "yes", "y"}
            priority_txt = (row.get("priority") or "0").strip()
            priority = int(priority_txt) if priority_txt else 0
            out.append(
                Rule(
                    id=rid,
                    enabled=enabled,
                    priority=priority,
                    field=(row.get("field") or "").strip(),
                    match_type=(row.get("match_type") or "contains").strip(),
                    pattern=(row.get("pattern") or "").strip(),
                    category=normalize_category((row.get("category") or "Neutral").strip()),
                )
            )
    return out


def merge_rules(existing: list[Rule], imported: list[Rule]) -> list[Rule]:
    # Match imported file rows to existing rules by deterministic key.
    merged = list(existing)
    index = {(r.field, r.match_type, r.pattern.lower()): i for i, r in enumerate(merged)}
    next_priority = max((r.priority for r in merged), default=-1) + 1
    for rule in imported:
        key = (rule.field, rule.match_type, rule.pattern.lower())
        if key in index:
            i = index[key]
            merged[i].enabled = rule.enabled
            merged[i].category = rule.category
        else:
            rule.priority = next_priority
            next_priority += 1
            merged.append(rule)
            index[key] = len(merged) - 1
    return sorted(merged, key=lambda r: r.priority)


def import_rules_any(path: Path) -> list[Rule]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return import_rules_csv(path)
    return import_rules(path)


def export_rules_any(path: Path, rules: Iterable[Rule]) -> None:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        export_rules_csv(path, rules)
        return
    export_rules(path, rules)


def suggested_default_rules() -> list[Rule]:
    # User-editable starter rules.
    return [
        Rule(id=None, enabled=True, priority=0, field="process", pattern="teams", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=1, field="process", pattern="zoom", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=2, field="process", pattern="outlook.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=3, field="domain", pattern="slack.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=4, field="process", pattern="slack", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=5, field="process", pattern="notepad.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=6, field="process", pattern="snippingtool.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=7, field="domain", pattern="web.whatsapp.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=8, field="domain", pattern="discord.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=9, field="domain", pattern="mail.google.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=10, field="domain", pattern="github.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=11, field="domain", pattern="jira", category="Focus Work"),
        Rule(id=None, enabled=True, priority=12, field="domain", pattern="atlassian.net", category="Focus Work"),
        Rule(id=None, enabled=True, priority=13, field="domain", pattern="notion.so", category="Focus Work"),
        Rule(id=None, enabled=True, priority=14, field="domain", pattern="figma.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=15, field="domain", pattern="docs.python.org", category="Focus Work"),
        Rule(id=None, enabled=True, priority=16, field="domain", pattern="stackoverflow.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=17, field="domain", pattern="youtube.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=18, field="domain", pattern="netflix.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=19, field="domain", pattern="spotify.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=20, field="domain", pattern="x.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=21, field="domain", pattern="facebook.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=22, field="domain", pattern="instagram.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=23, field="domain", pattern="linkedin.com", category="Distracting"),
    ]


def _builtin_heuristic_rules() -> list[Rule]:
    # Deterministic fallback when user rules do not match.
    return [
        Rule(id=None, enabled=True, priority=0, field="process", pattern="python", category="Focus Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=1, field="process", pattern="code.exe", category="Focus Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=2, field="process", pattern="pycharm64.exe", category="Focus Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=3, field="process", pattern="devenv.exe", category="Focus Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=4, field="process", pattern="excel.exe", category="Focus Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=5, field="process", pattern="winword.exe", category="Focus Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=6, field="process", pattern="outlook", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=7, field="process", pattern="slack", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=8, field="process", pattern="teams", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=9, field="app", pattern="teams", category="Other Work", match_type="contains"),
        Rule(id=None, enabled=True, priority=10, field="process", pattern="notepad.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=11, field="process", pattern="snippingtool.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=12, field="domain", pattern="meet.google.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=13, field="domain", pattern="zoom.us", category="Other Work"),
        Rule(id=None, enabled=True, priority=14, field="domain", pattern="web.whatsapp.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=15, field="domain", pattern="slack.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=16, field="domain", pattern="discord.com", category="Other Work"),
        Rule(id=None, enabled=True, priority=17, field="domain", pattern="chat.openai.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=18, field="domain", pattern="wikipedia.org", category="Focus Work"),
        Rule(id=None, enabled=True, priority=19, field="domain", pattern="stackoverflow.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=20, field="domain", pattern="youtube.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=21, field="domain", pattern="netflix.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=22, field="domain", pattern="spotify.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=23, field="domain", pattern="x.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=24, field="domain", pattern="facebook.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=25, field="domain", pattern="instagram.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=26, field="domain", pattern="linkedin.com", category="Distracting"),
        Rule(id=None, enabled=True, priority=27, field="domain", pattern="github.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=28, field="domain", pattern="atlassian.net", category="Focus Work"),
        Rule(id=None, enabled=True, priority=29, field="domain", pattern="notion.so", category="Focus Work"),
        Rule(id=None, enabled=True, priority=30, field="domain", pattern="figma.com", category="Focus Work"),
        Rule(id=None, enabled=True, priority=31, field="process", pattern="chrome.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=32, field="process", pattern="msedge.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=33, field="process", pattern="explorer.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=34, field="process", pattern="taskmgr.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=35, field="process", pattern="cmd.exe", category="Other Work", match_type="equals"),
        Rule(id=None, enabled=True, priority=36, field="process", pattern="powershell.exe", category="Other Work", match_type="equals"),
    ]
