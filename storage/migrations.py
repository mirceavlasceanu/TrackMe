from __future__ import annotations

MIGRATIONS: list[tuple[str, str]] = [
    (
        "0001_initial",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS intervals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            is_idle INTEGER NOT NULL,
            app_name TEXT NOT NULL,
            process_name TEXT NOT NULL,
            exe_path TEXT,
            window_title TEXT,
            excel_workbook_path TEXT,
            browser_name TEXT,
            url TEXT,
            domain TEXT,
            is_remote_desktop INTEGER NOT NULL,
            rdp_confidence REAL NOT NULL,
            category TEXT NOT NULL,
            category_source TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enabled INTEGER NOT NULL,
            priority INTEGER NOT NULL,
            field TEXT NOT NULL,
            pattern TEXT NOT NULL,
            category TEXT NOT NULL,
            match_type TEXT NOT NULL DEFAULT 'contains'
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS daily_summary_cache (
            summary_date TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_intervals_start ON intervals(start_time);
        CREATE INDEX IF NOT EXISTS idx_intervals_domain ON intervals(domain);
        CREATE INDEX IF NOT EXISTS idx_intervals_category ON intervals(category);
        """,
    ),
    (
        "0002_teams_context",
        """
        ALTER TABLE intervals ADD COLUMN teams_context_type TEXT;
        ALTER TABLE intervals ADD COLUMN teams_context_name TEXT;
        """,
    ),
    (
        "0003_interval_indexes",
        """
        CREATE INDEX IF NOT EXISTS idx_intervals_end ON intervals(end_time);
        CREATE INDEX IF NOT EXISTS idx_intervals_start_end ON intervals(start_time, end_time);
        CREATE INDEX IF NOT EXISTS idx_intervals_day_filters ON intervals(is_idle, is_remote_desktop, category);
        """,
    ),
]
