from __future__ import annotations

import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from core.models import ActivityContext, Rule
from core.rules import RuleEngine
from storage.repository import Repository


@dataclass
class HistoryImportResult:
    domains_discovered: int
    rules_added: int
    rules_updated: int
    by_browser: dict[str, int]


class BrowserHistoryImporter:
    def __init__(self, repo: Repository):
        self.repo = repo

    def import_domains_to_rules(
        self,
        include_chrome: bool,
        include_edge: bool,
        include_firefox: bool,
        max_rows_per_db: int = 30000,
        progress_cb=None,
    ) -> HistoryImportResult:
        self._notify(progress_cb, "Scanning selected browser history...")
        by_browser: dict[str, int] = {"chrome": 0, "edge": 0, "firefox": 0}
        domains: set[str] = set()

        if include_chrome:
            self._notify(progress_cb, "Reading Chrome history...")
            chrome_domains = self._read_chromium_domains("chrome", max_rows_per_db)
            by_browser["chrome"] = len(chrome_domains)
            domains.update(chrome_domains)

        if include_edge:
            self._notify(progress_cb, "Reading Edge history...")
            edge_domains = self._read_chromium_domains("edge", max_rows_per_db)
            by_browser["edge"] = len(edge_domains)
            domains.update(edge_domains)

        if include_firefox:
            self._notify(progress_cb, "Reading Firefox history...")
            firefox_domains = self._read_firefox_domains(max_rows_per_db)
            by_browser["firefox"] = len(firefox_domains)
            domains.update(firefox_domains)

        self._notify(progress_cb, f"Classifying {len(domains)} discovered domains...")
        existing_rules = self.repo.list_rules()
        engine = RuleEngine(existing_rules)
        by_key = {(r.field, (r.pattern or "").lower()): r for r in existing_rules}
        next_priority = max((r.priority for r in existing_rules), default=-1) + 1

        rules_added = 0
        rules_updated = 0
        sorted_domains = sorted(domains)
        for idx, domain in enumerate(sorted_domains):
            if idx % 200 == 0 and idx > 0:
                self._notify(progress_cb, f"Processing domains... {idx}/{len(sorted_domains)}")
            key = ("domain", domain)
            category = self._auto_category(domain, engine)
            if key in by_key:
                rule = by_key[key]
                if rule.category == "Neutral" and category != "Neutral":
                    rule.category = category
                    self.repo.upsert_rule(rule)
                    rules_updated += 1
                continue

            rule = Rule(
                id=None,
                enabled=True,
                priority=next_priority,
                field="domain",
                pattern=domain,
                category=category,
                match_type="equals",
            )
            self.repo.upsert_rule(rule)
            next_priority += 1
            rules_added += 1

        self._notify(progress_cb, "Finalizing imported rules...")
        return HistoryImportResult(
            domains_discovered=len(domains),
            rules_added=rules_added,
            rules_updated=rules_updated,
            by_browser=by_browser,
        )

    @staticmethod
    def _notify(progress_cb, message: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(message)
        except Exception:
            return

    def _read_chromium_domains(self, browser: str, max_rows: int) -> set[str]:
        roots = {
            "chrome": Path.home() / "AppData" / "Local" / "Google" / "Chrome" / "User Data",
            "edge": Path.home() / "AppData" / "Local" / "Microsoft" / "Edge" / "User Data",
        }
        root = roots.get(browser)
        if root is None or not root.exists():
            return set()
        db_files = [root / "Default" / "History"] + sorted(root.glob("Profile */History"))
        domains: set[str] = set()
        for db_file in db_files:
            if not db_file.exists():
                continue
            rows = self._query_sqlite(
                db_file,
                "SELECT url FROM urls WHERE url LIKE 'http%' ORDER BY last_visit_time DESC LIMIT ?",
                (max_rows,),
            )
            for (url,) in rows:
                domain = _normalize_domain_from_url(url)
                if domain:
                    domains.add(domain)
        return domains

    def _read_firefox_domains(self, max_rows: int) -> set[str]:
        root = Path.home() / "AppData" / "Roaming" / "Mozilla" / "Firefox" / "Profiles"
        if not root.exists():
            return set()
        db_files = sorted(root.glob("*/places.sqlite"))
        domains: set[str] = set()
        for db_file in db_files:
            rows = self._query_sqlite(
                db_file,
                "SELECT url FROM moz_places WHERE url LIKE 'http%' ORDER BY last_visit_date DESC LIMIT ?",
                (max_rows,),
            )
            for (url,) in rows:
                domain = _normalize_domain_from_url(url)
                if domain:
                    domains.add(domain)
        return domains

    @staticmethod
    def _query_sqlite(db_path: Path, sql: str, params: tuple) -> list[tuple]:
        # Browsers keep DB files locked, so query a temporary copy.
        temp_dir = Path(tempfile.mkdtemp(prefix="trackme_hist_"))
        temp_db = temp_dir / db_path.name
        try:
            shutil.copy2(db_path, temp_db)
            conn = sqlite3.connect(str(temp_db))
            try:
                cur = conn.execute(sql, params)
                return cur.fetchall()
            finally:
                conn.close()
        except Exception:
            return []
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @staticmethod
    def _auto_category(domain: str, engine: RuleEngine) -> str:
        now = datetime.now().astimezone()
        ctx = ActivityContext(
            timestamp=now,
            process_name="chrome.exe",
            app_name="Google Chrome",
            domain=domain,
            url=f"https://{domain}",
        )
        category, _ = engine.categorize(ctx)
        if category != "Neutral":
            return category

        heuristics = {
            "whatsapp.com": "Other Work",
            "telegram.org": "Other Work",
            "messenger.com": "Other Work",
            "reddit.com": "Distracting",
            "twitter.com": "Distracting",
            "x.com": "Distracting",
            "tiktok.com": "Distracting",
            "primevideo.com": "Distracting",
            "udemy.com": "Focus Work",
            "coursera.org": "Focus Work",
            "pluralsight.com": "Focus Work",
            "learn.microsoft.com": "Focus Work",
            "docs.microsoft.com": "Focus Work",
            "drive.google.com": "Focus Work",
            "office.com": "Focus Work",
            "sharepoint.com": "Focus Work",
        }
        for suffix, mapped in heuristics.items():
            if domain == suffix or domain.endswith("." + suffix):
                return mapped
        return "Neutral"


def _normalize_domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        host = (urlsplit(url).hostname or "").strip().lower().rstrip(".")
    except Exception:
        return None
    if not host:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host or None
