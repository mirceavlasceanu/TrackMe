from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QStatusBar,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
)

from app.screens.advanced import AdvancedScreen
from app.screens.dashboard import DashboardScreen
from app.screens.export import ExportScreen
from app.screens.focus import FocusScreen
from app.screens.insights import InsightsScreen
from app.screens.rules import RulesScreen
from app.screens.settings import SettingsScreen
from app.screens.setup_wizard import SetupWizard
from app.screens.timeline import TimelineScreen
from core.models import Rule
from core.rules import RuleEngine
from services.history_import_worker import BrowserHistoryImportWorker
from services.history_importer import BrowserHistoryImporter
from services.settings_service import SettingsService
from services.tracking_worker import TrackingWorker
from storage.repository import Repository
from utils.startup import apply_startup_setting, is_startup_enabled
from utils.version import APP_VERSION
from utils.paths import app_icon_ico_path, app_icon_png_path, tray_icon_ico_path

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, repo: Repository, settings_service: SettingsService):
        super().__init__()
        self.repo = repo
        self.settings_service = settings_service
        self.settings = settings_service.load()

        self.rule_engine = RuleEngine(self.repo.list_rules())
        self.worker: TrackingWorker | None = None
        self.history_worker: BrowserHistoryImportWorker | None = None
        self._setup_prompted_once = False
        self._quitting = False
        self._shutdown_prepared = False
        self.tray_icon: QSystemTrayIcon | None = None

        self.tabs = QTabWidget()
        self.statistics_tabs = QTabWidget()
        self.settings_tabs = QTabWidget()
        self.dashboard = DashboardScreen()
        self.timeline = TimelineScreen()
        self.insights = InsightsScreen()
        self.focus = FocusScreen()
        self.rules = RulesScreen()
        self.settings_ui = SettingsScreen()
        self.export_ui = ExportScreen()
        self.advanced = AdvancedScreen()
        self.history_importer = BrowserHistoryImporter(repo)

        self.statistics_tabs.addTab(self.timeline, "Timeline")
        self.statistics_tabs.addTab(self.insights, "Insights")
        self.statistics_tabs.addTab(self.focus, "Focus")

        self.settings_tabs.addTab(self.settings_ui, "General")
        self.settings_tabs.addTab(self.rules, "Rules & Categories")
        self.settings_tabs.addTab(self.export_ui, "Export")
        self.settings_tabs.addTab(self.advanced, "Advanced")

        self.tabs.addTab(self.dashboard, "Dashboard")
        self.tabs.addTab(self.statistics_tabs, "Statistics")
        self.tabs.addTab(self.settings_tabs, "Settings")

        self.setWindowTitle(f"TrackMe v{APP_VERSION}")
        self.setMinimumSize(1000, 700)
        self._app_icon = self._load_app_icon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)
        self.setCentralWidget(self.tabs)
        self.setStatusBar(QStatusBar())

        self._load_initial()
        self._wire_events()
        self._setup_tray()
        self._apply_theme()
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._prepare_shutdown)
        QTimer.singleShot(0, self.start_tracking)

    def _load_initial(self) -> None:
        self.settings["start_with_windows"] = is_startup_enabled()
        self.settings_ui.set_settings(self.settings)
        self.rules.set_rules(self.repo.list_rules())
        self.refresh_timeline()
        self.refresh_summary()

    def _wire_events(self) -> None:
        self.dashboard.start_button.clicked.connect(self.start_tracking)
        self.dashboard.stop_button.clicked.connect(self.stop_tracking)

        self.timeline.refresh_button.clicked.connect(self.refresh_timeline)
        self.timeline.filter_idle.toggled.connect(self.refresh_timeline)
        self.timeline.filter_rdp.toggled.connect(self.refresh_timeline)
        self.timeline.mode.currentTextChanged.connect(self.refresh_timeline)
        self.timeline.day_picker.dateChanged.connect(self.refresh_timeline)
        self.timeline.from_picker.dateChanged.connect(self.refresh_timeline)
        self.timeline.to_picker.dateChanged.connect(self.refresh_timeline)

        self.rules.btn_delete.clicked.connect(self.delete_selected_rules)
        self.rules.btn_save.clicked.connect(self.save_rules)
        self.rules.btn_approve_selected.clicked.connect(self.approve_selected_candidates)
        self.rules.btn_approve_all.clicked.connect(self.approve_all_candidates)
        self.rules.bind_io(lambda: self.rules.read_rules(), self._set_rules)

        self.settings_ui.save_button.clicked.connect(self.save_settings)
        self.settings_ui.run_setup_requested.connect(self.run_setup_wizard_from_settings)
        self.insights.refresh_requested.connect(self.refresh_insights)
        self.focus.refresh_requested.connect(self.refresh_focus)

        self.export_ui.csv_button.clicked.connect(self.export_csv)
        self.export_ui.json_button.clicked.connect(self.export_json)
        self.advanced.data.import_domains_button.clicked.connect(self.import_browser_domains)
        self.advanced.reset.delete_day_requested.connect(self.delete_day_entries)
        self.advanced.reset.delete_all_requested.connect(self.delete_all_entries)

    def _load_app_icon(self) -> QIcon:
        for p in [app_icon_ico_path(), app_icon_png_path()]:
            if p.exists():
                return QIcon(str(p))
        return QIcon()

    def _set_rules(self, rules: list[Rule]) -> None:
        self.rules.set_rules(rules)

    def start_tracking(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        self._ensure_setup_completed()
        if self.worker and self.worker.isRunning():
            return
        self.rule_engine.set_rules(self.repo.list_rules())
        self.worker = TrackingWorker(self.repo, self.settings, self.rule_engine)
        self.worker.activity_changed.connect(self.dashboard.update_activity)
        self.worker.summary_updated.connect(self._on_summary)
        self.worker.reminder.connect(self._on_reminder)
        self.worker.status.connect(self._on_status)
        self.worker.rule_candidate.connect(self.rules.add_candidate)
        self.dashboard.update_collector_status(self.worker.collector_status())
        self.worker.start()
        self.dashboard.set_running(True)

    def _ensure_setup_completed(self) -> None:
        if self._setup_prompted_once:
            return
        completed = bool(self.settings.get("first_run_setup_completed", False))
        if completed:
            return
        self._setup_prompted_once = True
        wizard = SetupWizard(self.settings)
        if wizard.exec():
            next_settings = wizard.result_settings()
            apply_startup_setting(bool(next_settings.get("start_with_windows", False)))
            self.settings_service.save(next_settings)
            self.settings = self.settings_service.load()
            self.settings["start_with_windows"] = is_startup_enabled()
            self.settings_ui.set_settings(self.settings)
            self._apply_theme()
            self.statusBar().showMessage("Setup completed.", 4000)
        else:
            self.statusBar().showMessage("Setup skipped. You can run it later from Settings.", 6000)

    def stop_tracking(self) -> None:
        if not self.worker:
            return
        self.worker.stop_tracking()
        self.worker.wait(4000)
        self.dashboard.set_running(False)
        self.refresh_summary()

    def save_settings(self) -> None:
        try:
            next_settings = self.settings_ui.read_settings()
            apply_startup_setting(bool(next_settings.get("start_with_windows", False)))
            self.settings_service.save(next_settings)
            self.settings = self.settings_service.load()
            self.settings["start_with_windows"] = is_startup_enabled()
            self.settings_ui.set_settings(self.settings)
            self._apply_theme()
            self.settings_ui.status.setText("Saved")
        except Exception as exc:
            self.settings_ui.status.setText("Failed")
            QMessageBox.warning(self, "Settings error", str(exc))

    def run_setup_wizard_from_settings(self) -> None:
        was_running = self.worker is not None and self.worker.isRunning()
        if was_running:
            self.stop_tracking()
        wizard = SetupWizard(self.settings)
        if wizard.exec():
            next_settings = wizard.result_settings()
            apply_startup_setting(bool(next_settings.get("start_with_windows", False)))
            self.settings_service.save(next_settings)
            self.settings = self.settings_service.load()
            self.settings["start_with_windows"] = is_startup_enabled()
            self.settings_ui.set_settings(self.settings)
            self._apply_theme()
            self.statusBar().showMessage("Setup updated.", 4000)
        if was_running:
            self.start_tracking()

    def delete_selected_rules(self) -> None:
        deleted_ids = self.rules.delete_selected()
        for rid in deleted_ids:
            self.repo.delete_rule(rid)
        self.save_rules()

    def save_rules(self) -> None:
        incoming = self.rules.read_rules()
        existing_ids = {r.id for r in self.repo.list_rules() if r.id is not None}
        kept_ids = set()

        for idx, rule in enumerate(incoming):
            rule.priority = idx
            rid = self.repo.upsert_rule(rule)
            kept_ids.add(rid)

        for rid in existing_ids - kept_ids:
            self.repo.delete_rule(rid)

        latest_rules = self.repo.list_rules()
        self.rules.set_rules(latest_rules)
        self.rule_engine.set_rules(latest_rules)
        changed = self.repo.recategorize_intervals(self.rule_engine, only_unknown=False)
        self.statusBar().showMessage(f"Rules saved. Updated {changed} historical intervals.", 5000)
        self.refresh_timeline()
        self.refresh_summary()

    def approve_selected_candidates(self) -> None:
        candidates = self.rules.take_selected_candidates()
        if not candidates:
            return
        self._persist_rule_candidates(candidates)

    def approve_all_candidates(self) -> None:
        candidates = self.rules.take_all_candidates()
        if not candidates:
            return
        self._persist_rule_candidates(candidates)

    def _persist_rule_candidates(self, candidates: list[dict]) -> None:
        existing = self.repo.list_rules()
        seen = {(r.field, r.match_type, (r.pattern or "").lower()) for r in existing}
        next_priority = max((r.priority for r in existing), default=-1) + 1
        added = 0
        for c in candidates:
            key = (c.get("field", ""), c.get("match_type", "equals"), (c.get("pattern", "") or "").lower())
            if key in seen:
                continue
            self.repo.upsert_rule(
                Rule(
                    id=None,
                    enabled=True,
                    priority=next_priority,
                    field=c["field"],
                    pattern=c["pattern"],
                    category=c.get("category", "Unknown"),
                    match_type=c.get("match_type", "equals"),
                )
            )
            seen.add(key)
            next_priority += 1
            added += 1

        latest_rules = self.repo.list_rules()
        self.rules.set_rules(latest_rules)
        self.rule_engine.set_rules(latest_rules)
        changed = self.repo.recategorize_intervals(self.rule_engine, only_unknown=True)
        self.statusBar().showMessage(
            f"Approved {added} candidate rules. Recategorized {changed} unknown intervals.",
            6000,
        )
        self.refresh_timeline()
        self.refresh_summary()

    def refresh_timeline(self) -> None:
        start, end, label = self.timeline.selected_range()
        summary = self.repo.summary_for_period(start, end, label=label)
        self.timeline.set_rows(summary["timeline"], self.settings.get("working_hours", {}))

    def refresh_summary(self) -> None:
        day = datetime.now().date()
        summary = self.repo.summary_for_period(day, day, label=day.isoformat())
        self.dashboard.update_summary(summary)
        self.insights.render(
            summary,
            self.settings.get("working_hours", {}),
            self.settings.get("focus_weights", {}),
        )
        self.refresh_focus()

    def refresh_insights(self) -> None:
        start, end, label = self.insights.selected_range()
        summary = self.repo.summary_for_period(start, end, label=label)
        self.insights.render(
            summary,
            self.settings.get("working_hours", {}),
            self.settings.get("focus_weights", {}),
        )

    def refresh_focus(self) -> None:
        start, end = self.focus.selected_range()
        rows = self.repo.list_intervals(start_day=start, end_day=end)
        self.focus.set_data(
            rows,
            self.settings.get("working_hours", {}),
            self.settings.get("focus_weights", {}),
        )

    def _on_summary(self, summary: dict) -> None:
        self.dashboard.update_summary(summary)

    def _on_reminder(self, text: str) -> None:
        self.statusBar().showMessage(text, 8000)

    def _on_status(self, s: str) -> None:
        self.statusBar().showMessage(f"Tracking {s}", 3000)
        self.dashboard.set_running(s == "running")

    def export_csv(self) -> None:
        day = self.export_ui.selected_date()
        default_name = f"trackme_{day.isoformat()}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", default_name, "CSV Files (*.csv)")
        if not path:
            return
        self.repo.export_day_csv(day, Path(path))
        self.export_ui.status.setText(f"CSV exported: {path}")

    def export_json(self) -> None:
        day = self.export_ui.selected_date()
        default_name = f"trackme_{day.isoformat()}.json"
        path, _ = QFileDialog.getSaveFileName(self, "Export JSON", default_name, "JSON Files (*.json)")
        if not path:
            return
        self.repo.export_day_json(day, Path(path))
        self.export_ui.status.setText(f"JSON exported: {path}")

    def delete_day_entries(self, day) -> None:
        reply = QMessageBox.warning(
            self,
            "Permanent Delete",
            f"Delete all entries for {day.isoformat()}?\nThis action is permanent.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        deleted = self.repo.delete_intervals_for_day(day)
        self.statusBar().showMessage(f"Deleted {deleted} entries for {day.isoformat()}.", 6000)
        self.refresh_timeline()
        self.refresh_summary()

    def delete_all_entries(self) -> None:
        reply = QMessageBox.warning(
            self,
            "Permanent Delete",
            "Delete ALL tracked entries?\nThis action is permanent and cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        deleted = self.repo.delete_all_intervals()
        self.statusBar().showMessage(f"Deleted {deleted} entries.", 6000)
        self.refresh_timeline()
        self.refresh_summary()

    def import_browser_domains(self) -> None:
        if self.history_worker and self.history_worker.isRunning():
            self.advanced.data.status.setText("Import already running...")
            return

        selected = self.advanced.data.selected_browsers()
        if not any(selected.values()):
            self.advanced.data.status.setText("Select at least one browser.")
            return

        self.advanced.data.set_busy(True)
        self.advanced.data.status.setText("Starting import...")
        self.history_worker = BrowserHistoryImportWorker(
            importer=self.history_importer,
            include_chrome=selected["chrome"],
            include_edge=selected["edge"],
            include_firefox=selected["firefox"],
        )
        self.history_worker.progress.connect(self._on_history_import_progress)
        self.history_worker.completed.connect(self._on_history_import_completed)
        self.history_worker.failed.connect(self._on_history_import_failed)
        self.history_worker.start()

    def _on_history_import_progress(self, message: str) -> None:
        self.advanced.data.status.setText(message)

    def _on_history_import_completed(self, result) -> None:
        latest_rules = self.repo.list_rules()
        self.rules.set_rules(latest_rules)
        self.rule_engine.set_rules(latest_rules)
        changed = self.repo.recategorize_intervals(self.rule_engine, only_unknown=True)
        self.advanced.data.status.setText(
            f"Domains {result.domains_discovered} | Added {result.rules_added} | "
            f"Updated {result.rules_updated} | Recategorized {changed}"
        )
        self.advanced.data.set_busy(False)
        self.statusBar().showMessage("Browser history import completed.", 5000)
        self.refresh_timeline()
        self.refresh_summary()

    def _on_history_import_failed(self, error: str) -> None:
        self.advanced.data.status.setText(f"Import failed: {error}")
        self.advanced.data.set_busy(False)

    def _apply_theme(self) -> None:
        mode = self.settings.get("theme_mode", "system")
        app = QApplication.instance()
        if app is None:
            return
        if mode == "dark":
            app.setStyleSheet(
                "QWidget { background: #1e1e1e; color: #eaeaea; } "
                "QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit, QTableWidget { background: #2a2a2a; color: #f2f2f2; border: 1px solid #3a3a3a; } "
                "QPushButton { background: #2f3b52; color: #ffffff; border: 1px solid #42506b; padding: 4px 8px; } "
                "QPushButton:hover { background: #3a4a67; } "
                "QTabBar::tab { background: #2a2a2a; padding: 6px 10px; } "
                "QTabBar::tab:selected { background: #3b3b3b; }"
            )
        elif mode == "light":
            app.setStyleSheet(
                "QWidget { background: #f7f7f7; color: #202124; } "
                "QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit, QTableWidget { background: #ffffff; color: #202124; border: 1px solid #d8d8d8; } "
                "QPushButton { background: #f0f3ff; color: #202124; border: 1px solid #c7d2ff; padding: 4px 8px; } "
                "QPushButton:hover { background: #e6ebff; }"
            )
        else:
            app.setStyleSheet("")

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(self)
        tray_icon = QIcon(str(tray_icon_ico_path())) if tray_icon_ico_path().exists() else QIcon()
        icon = tray_icon if not tray_icon.isNull() else (
            self._app_icon if not self._app_icon.isNull() else self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        )
        self.tray_icon.setIcon(icon)
        if self.windowIcon().isNull():
            self.setWindowIcon(icon)
        self.tray_icon.setToolTip("TrackMe")

        menu = QMenu(self)
        show_action = QAction("Open TrackMe", self)
        quit_action = QAction("Quit", self)
        show_action.triggered.connect(self._show_from_tray)
        quit_action.triggered.connect(self._quit_from_tray)
        menu.addAction(show_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(lambda reason: self._show_from_tray() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray_icon.show()

    def _show_from_tray(self) -> None:
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _quit_from_tray(self) -> None:
        self._quitting = True
        self.close()

    def _prepare_shutdown(self) -> None:
        if self._shutdown_prepared:
            return
        self._shutdown_prepared = True
        try:
            if self.worker and self.worker.isRunning():
                self.worker.stop_tracking()
                self.worker.wait(4000)
            if self.history_worker and self.history_worker.isRunning():
                self.history_worker.wait(4000)
            self.repo.save_daily_summary_cache(datetime.now().date())
        except Exception as exc:
            logger.exception("Shutdown prepare failed: %s", exc)

    def changeEvent(self, event):  # noqa: N802
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(0, self.hide)
            if self.tray_icon:
                self.tray_icon.showMessage("TrackMe", "Still running in background tray.", QSystemTrayIcon.MessageIcon.Information, 2000)
        super().changeEvent(event)

    def closeEvent(self, event):  # noqa: N802
        if not self._quitting and self.tray_icon is not None:
            self.hide()
            event.ignore()
            self.tray_icon.showMessage("TrackMe", "App is still running in background tray.", QSystemTrayIcon.MessageIcon.Information, 2000)
            return
        try:
            self.save_rules()
            self._prepare_shutdown()
            if self.tray_icon:
                self.tray_icon.hide()
        except Exception as exc:
            logger.exception("Close failure: %s", exc)
        super().closeEvent(event)

    def nativeEvent(self, eventType, message):  # noqa: N802
        if eventType == b"windows_generic_MSG":
            msg = message.__int__()
            import ctypes

            class MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_size_t),
                    ("lParam", ctypes.c_ssize_t),
                    ("time", ctypes.c_uint),
                    ("pt_x", ctypes.c_long),
                    ("pt_y", ctypes.c_long),
                ]

            m = MSG.from_address(msg)
            if m.message in (0x0011, 0x0016):  # WM_QUERYENDSESSION / WM_ENDSESSION
                self._prepare_shutdown()
        return super().nativeEvent(eventType, message)
