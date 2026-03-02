from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse


BROWSER_HINTS = ("chrome", "edge", "msedge", "firefox", "browser")


def interval_seconds(row: dict) -> float:
    start = datetime.fromisoformat(row["start_time"])
    end = datetime.fromisoformat(row["end_time"])
    return max(0.0, (end - start).total_seconds())


def resolve_entity(row: dict) -> str:
    if _is_browser(row):
        return _browser_entity(row)
    if _is_slack(row):
        return _slack_entity(row)
    if _is_teams(row):
        return _teams_entity(row)
    if _is_excel(row):
        return _excel_entity(row)

    return row.get("window_title") or row.get("app_name") or "Unknown"


def _is_browser(row: dict) -> bool:
    process = (row.get("process_name") or "").lower()
    app = (row.get("app_name") or "").lower()
    return any(h in process for h in BROWSER_HINTS) or any(h in app for h in BROWSER_HINTS)


def _browser_entity(row: dict) -> str:
    domain = row.get("domain")
    if domain:
        return domain
    url = row.get("url")
    if url:
        parsed = urlparse(url if "://" in url else f"https://{url}")
        if parsed.netloc:
            return parsed.netloc.lower()
    return row.get("window_title") or row.get("app_name") or "Browser"


def _is_slack(row: dict) -> bool:
    process = (row.get("process_name") or "").lower()
    app = (row.get("app_name") or "").lower()
    return "slack" in process or "slack" in app


def _slack_entity(row: dict) -> str:
    title = (row.get("window_title") or "").strip()
    if not title:
        return "Unknown Slack Context"

    title = _strip_suffixes(title, [" - Slack", " | Slack", " - Slack |", " | Slack |"])
    prefixes = ["Direct message with ", "DM with ", "Conversation with ", "Huddle with "]
    for prefix in prefixes:
        if title.lower().startswith(prefix.lower()):
            title = title[len(prefix):].strip()
            break

    if title.lower() in {"slack", "home", "threads", "activity", "later", "canvas"}:
        return "Slack (Workspace)"
    return title


def _is_teams(row: dict) -> bool:
    process = (row.get("process_name") or "").lower()
    app = (row.get("app_name") or "").lower()
    return "teams" in process or "teams" in app


def _teams_entity(row: dict) -> str:
    if row.get("teams_context_name"):
        return row["teams_context_name"]
    title = (row.get("window_title") or "").strip()
    if not title:
        return "Unknown Teams Context"
    return _strip_suffixes(title, [" | Microsoft Teams", " - Microsoft Teams", " | Teams", " - Teams"])


def _is_excel(row: dict) -> bool:
    process = (row.get("process_name") or "").lower()
    app = (row.get("app_name") or "").lower()
    return "excel" in process or "excel" in app


def _excel_entity(row: dict) -> str:
    wb = row.get("excel_workbook_path")
    if wb:
        return wb
    return row.get("window_title") or "Excel"


def _strip_suffixes(text: str, suffixes: list[str]) -> str:
    out = text
    for suffix in suffixes:
        if out.endswith(suffix):
            out = out[: -len(suffix)].strip()
    return out
