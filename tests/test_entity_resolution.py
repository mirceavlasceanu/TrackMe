from core.entity_resolution import resolve_entity


def test_browser_entity_uses_domain():
    row = {
        "process_name": "chrome.exe",
        "app_name": "Google Chrome",
        "domain": "github.com",
        "window_title": "GitHub",
    }
    assert resolve_entity(row) == "github.com"


def test_slack_entity_extracts_person():
    row = {
        "process_name": "slack.exe",
        "app_name": "Slack",
        "window_title": "Direct message with Alice - Slack",
    }
    assert resolve_entity(row) == "Alice"


def test_teams_entity_prefers_context_name():
    row = {
        "process_name": "ms-teams.exe",
        "app_name": "Ms-Teams",
        "teams_context_name": "Daily Standup",
        "window_title": "ignored",
    }
    assert resolve_entity(row) == "Daily Standup"
