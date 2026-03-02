from datetime import datetime, timedelta

from core.models import IntervalRecord
from core.rules import RuleEngine
from storage.database import Database
from storage.repository import Repository


def test_repo_insert_and_query(tmp_path):
    db = Database(tmp_path / "tracker.db")
    db.migrate()
    repo = Repository(db)

    now = datetime.now().astimezone().replace(microsecond=0)
    rec = IntervalRecord(
        start_time=now,
        end_time=now + timedelta(minutes=5),
        is_idle=False,
        app_name="Google Chrome",
        process_name="chrome.exe",
        exe_path="C:/chrome.exe",
        window_title="Docs",
        excel_workbook_path=None,
        browser_name="Google Chrome",
        url="https://docs.python.org",
        domain="docs.python.org",
        is_remote_desktop=False,
        rdp_confidence=0.0,
        category="Learning",
        category_source="rule:1",
    )
    repo.insert_intervals([rec])
    rows = repo.list_intervals_for_day(now.date())
    assert len(rows) == 1
    assert rows[0]["domain"] == "docs.python.org"


def test_migration_smoke(tmp_path):
    db = Database(tmp_path / "tracker.db")
    db.migrate()
    db.migrate()
    with db.connect() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "intervals" in tables
    assert "rules" in tables
    assert "settings" in tables


def test_daily_summary_has_activity_rollups(tmp_path):
    db = Database(tmp_path / "tracker.db")
    db.migrate()
    repo = Repository(db)
    now = datetime.now().astimezone().replace(microsecond=0)
    records = [
        IntervalRecord(
            start_time=now,
            end_time=now + timedelta(minutes=5),
            is_idle=False,
            app_name="Google Chrome",
            process_name="chrome.exe",
            exe_path="C:/chrome.exe",
            window_title="Docs",
            excel_workbook_path=None,
            browser_name="Google Chrome",
            url="https://docs.python.org",
            domain="docs.python.org",
            is_remote_desktop=False,
            rdp_confidence=0.0,
            category="Learning",
            category_source="rule:1",
        ),
        IntervalRecord(
            start_time=now + timedelta(minutes=15),
            end_time=now + timedelta(minutes=25),
            is_idle=False,
            app_name="Google Chrome",
            process_name="chrome.exe",
            exe_path="C:/chrome.exe",
            window_title="Docs",
            excel_workbook_path=None,
            browser_name="Google Chrome",
            url="https://docs.python.org",
            domain="docs.python.org",
            is_remote_desktop=False,
            rdp_confidence=0.0,
            category="Learning",
            category_source="rule:1",
        ),
    ]
    repo.insert_intervals(records)
    summary = repo.daily_summary(now.date())
    rollups = summary["activity_rollups"]
    assert len(rollups) == 1
    assert rollups[0]["app_name"] == "Google Chrome"
    assert len(rollups[0]["sessions"]) == 2


def test_recategorize_unknown_intervals(tmp_path):
    db = Database(tmp_path / "tracker.db")
    db.migrate()
    repo = Repository(db)
    repo.ensure_default_rules()
    now = datetime.now().astimezone().replace(microsecond=0)
    rec = IntervalRecord(
        start_time=now,
        end_time=now + timedelta(minutes=5),
        is_idle=False,
        app_name="Ms-Teams",
        process_name="ms-teams.exe",
        exe_path="C:/ms-teams.exe",
        window_title="Daily Standup - Microsoft Teams",
        excel_workbook_path=None,
        browser_name=None,
        url=None,
        domain=None,
        is_remote_desktop=False,
        rdp_confidence=0.0,
        category="Unknown",
        category_source="default",
    )
    repo.insert_intervals([rec])
    changed = repo.recategorize_unknown_intervals(RuleEngine(repo.list_rules()))
    assert changed >= 1
    rows = repo.list_intervals_for_day(now.date())
    assert rows[0]["category"] in {"Meetings", "Communication"}
