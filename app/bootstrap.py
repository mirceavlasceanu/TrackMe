from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.main_window import MainWindow
from core.rules import RuleEngine
from services.settings_service import SettingsService
from storage.database import Database
from storage.repository import Repository
from utils.logging_config import configure_logging
from utils.paths import app_icon_ico_path, app_icon_png_path, db_path
from utils.single_instance import SingleInstanceGuard


def run() -> int:
    configure_logging()
    single = SingleInstanceGuard("TrackMe.SingleInstance")
    if single.is_secondary:
        return 0
    db = Database(db_path())
    db.migrate()
    repo = Repository(db)
    repo.normalize_legacy_categories()
    repo.ensure_default_rules()
    repo.recategorize_unknown_intervals(RuleEngine(repo.list_rules()))
    settings_service = SettingsService(repo)

    app = QApplication(sys.argv)
    for p in [app_icon_ico_path(), app_icon_png_path()]:
        if p.exists():
            app.setWindowIcon(QIcon(str(p)))
            break
    window = MainWindow(repo, settings_service)
    single.show_requested.connect(window._show_from_tray)
    # keep guard alive for app lifetime
    window._single_instance_guard = single
    window.show()
    return app.exec()
