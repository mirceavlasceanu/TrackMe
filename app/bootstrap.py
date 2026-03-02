from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from app.main_window import MainWindow
from core.rules import RuleEngine
from services.settings_service import SettingsService
from storage.database import Database
from storage.repository import Repository
from utils.logging_config import configure_logging
from utils.paths import db_path


def run() -> int:
    configure_logging()
    db = Database(db_path())
    db.migrate()
    repo = Repository(db)
    repo.ensure_default_rules()
    repo.recategorize_unknown_intervals(RuleEngine(repo.list_rules()))
    settings_service = SettingsService(repo)

    app = QApplication(sys.argv)
    window = MainWindow(repo, settings_service)
    window.show()
    return app.exec()
