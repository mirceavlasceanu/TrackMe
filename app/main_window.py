from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QStatusBar,
    QStyle,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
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
from core.categories import is_distracting_category, is_focus_category, normalize_category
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
        self._last_trend_refresh_ts = 0.0
        self._cached_trend: dict = {}
        self._saving_rules = False

        self.dashboard = DashboardScreen()
        self.timeline = TimelineScreen()
        self.insights = InsightsScreen()
        self.focus = FocusScreen()
        self.rules = RulesScreen()
        self.settings_ui = SettingsScreen()
        self.export_ui = ExportScreen()
        self.advanced = AdvancedScreen()
        self.history_importer = BrowserHistoryImporter(repo)

        self.setWindowTitle(f"TrackMe v{APP_VERSION}")
        self.setMinimumSize(1200, 760)
        self._app_icon = self._load_app_icon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)
        self._build_shell()
        self.setStatusBar(QStatusBar())
        self._rules_autosave_timer = QTimer(self)
        self._rules_autosave_timer.setSingleShot(True)
        self._rules_autosave_timer.setInterval(900)
        self._rules_autosave_timer.timeout.connect(self._autosave_rules)

        self._load_initial()
        self._wire_events()
        self._setup_tray()
        self._apply_theme()
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._prepare_shutdown)
        QTimer.singleShot(0, self.start_tracking)

    def _build_shell(self) -> None:
        self.nav_list = QListWidget()
        self.nav_list.setObjectName("SideNav")
        self.nav_list.setFixedWidth(210)
        self.page_stack = QStackedWidget()

        self.header_title = QLabel("TrackMe")
        self.header_title.setObjectName("HeaderTitle")
        self.header_subtitle = QLabel("Smart activity tracking and review")
        self.header_subtitle.setObjectName("HeaderSubtitle")
        self.header_status = QLabel("Stopped")
        self.header_status.setObjectName("StatusChip")
        self.quick_start_button = QToolButton()
        self.quick_start_button.setText("Start")
        self.quick_stop_button = QToolButton()
        self.quick_stop_button.setText("Stop")
        self.quick_refresh_button = QToolButton()
        self.quick_refresh_button.setText("Refresh")

        self._pages: list[tuple[str, QWidget]] = [
            ("Dashboard", self.dashboard),
            ("Timeline", self.timeline),
            ("Insights", self.insights),
            ("Focus", self.focus),
            ("Rules", self.rules),
            ("Settings", self.settings_ui),
            ("Export", self.export_ui),
            ("Advanced", self.advanced),
        ]
        self._wrapped_to_page: dict[QWidget, QWidget] = {}
        for name, widget in self._pages:
            self.nav_list.addItem(QListWidgetItem(name))
            wrapped = self._make_scrollable_page(widget)
            self._wrapped_to_page[wrapped] = widget
            self.page_stack.addWidget(wrapped)
        self.nav_list.setCurrentRow(0)

        header_text = QVBoxLayout()
        header_text.addWidget(self.header_title)
        header_text.addWidget(self.header_subtitle)
        header_text.setSpacing(0)

        header_actions = QHBoxLayout()
        header_actions.addWidget(self.quick_start_button)
        header_actions.addWidget(self.quick_stop_button)
        header_actions.addWidget(self.quick_refresh_button)
        header_actions.addWidget(self.header_status)
        header_actions.setSpacing(8)

        header = QHBoxLayout()
        header.addLayout(header_text, 1)
        header.addLayout(header_actions)

        content = QHBoxLayout()
        content.addWidget(self.nav_list)
        content.addWidget(self.page_stack, 1)
        content.setSpacing(12)

        wrapper = QWidget()
        root = QVBoxLayout(wrapper)
        root.addLayout(header)
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)
        root.addWidget(divider)
        root.addLayout(content, 1)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)
        self.setCentralWidget(wrapper)

    def _make_scrollable_page(self, page: QWidget) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        return scroll

    def _load_initial(self) -> None:
        self.settings["start_with_windows"] = is_startup_enabled()
        self.settings_ui.set_settings(self.settings)
        self.rules.set_rules(self.repo.list_rules())
        self.dashboard.set_candidates(self.repo.get_rule_candidate_queue())
        self.refresh_timeline()
        self.refresh_summary()

    def _wire_events(self) -> None:
        self.nav_list.currentRowChanged.connect(self.page_stack.setCurrentIndex)
        self.quick_start_button.clicked.connect(self.start_tracking)
        self.quick_stop_button.clicked.connect(self.stop_tracking)
        self.quick_refresh_button.clicked.connect(self._refresh_current_page)

        self.dashboard.start_button.clicked.connect(self.start_tracking)
        self.dashboard.stop_button.clicked.connect(self.stop_tracking)
        self.dashboard.approve_selected_button.clicked.connect(self.approve_selected_candidates)
        self.dashboard.approve_all_button.clicked.connect(self.approve_all_candidates)
        self.dashboard.dismiss_selected_button.clicked.connect(self.dismiss_selected_candidates)

        self.timeline.refresh_button.clicked.connect(self.refresh_timeline)
        self.timeline.filter_idle.toggled.connect(self.refresh_timeline)
        self.timeline.filter_rdp.toggled.connect(self.refresh_timeline)
        self.timeline.mode.currentTextChanged.connect(self.refresh_timeline)
        self.timeline.day_picker.dateChanged.connect(self.refresh_timeline)
        self.timeline.from_picker.dateChanged.connect(self.refresh_timeline)
        self.timeline.to_picker.dateChanged.connect(self.refresh_timeline)
        self.timeline.override_requested.connect(self._apply_timeline_override)
        self.timeline.add_rule_requested.connect(self._add_rule_from_timeline)
        self.timeline.ignore_app_requested.connect(self._ignore_app_from_timeline)

        self.rules.btn_delete.clicked.connect(self.delete_selected_rules)
        self.rules.btn_save.clicked.connect(self.save_rules)
        self.rules.btn_approve_selected.clicked.connect(self.approve_selected_candidates)
        self.rules.btn_approve_all.clicked.connect(self.approve_all_candidates)
        self.rules.bind_io(lambda: self.rules.read_rules(), self._set_rules)
        self.rules.rules_changed.connect(self._schedule_rules_autosave)

        self.settings_ui.save_button.clicked.connect(self.save_settings)
        self.settings_ui.run_setup_requested.connect(self.run_setup_wizard_from_settings)
        self.insights.refresh_requested.connect(self.refresh_insights)
        self.focus.refresh_requested.connect(self.refresh_focus)

        self.export_ui.csv_button.clicked.connect(self.export_csv)
        self.export_ui.json_button.clicked.connect(self.export_json)
        self.advanced.data.import_domains_button.clicked.connect(self.import_browser_domains)
        self.advanced.reset.delete_day_requested.connect(self.delete_day_entries)
        self.advanced.reset.delete_all_requested.connect(self.delete_all_entries)
        self.dashboard.set_running(False)
        self.quick_stop_button.setEnabled(False)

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
        self.worker.rule_candidate.connect(self._on_rule_candidate)
        self.dashboard.update_collector_status(self.worker.collector_status())
        self.worker.start()
        self.dashboard.set_running(True)
        self.quick_start_button.setEnabled(False)
        self.quick_stop_button.setEnabled(True)
        self._set_header_status("Running", is_running=True)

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
        self.quick_start_button.setEnabled(True)
        self.quick_stop_button.setEnabled(False)
        self._set_header_status("Stopped", is_running=False)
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

    def save_rules(self, silent: bool = False) -> None:
        if self._saving_rules:
            return
        self._saving_rules = True
        try:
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
            if not silent:
                self.statusBar().showMessage(f"Rules saved. Updated {changed} historical intervals.", 5000)
            self.refresh_timeline()
            self.refresh_summary()
        finally:
            self._saving_rules = False

    def approve_selected_candidates(self) -> None:
        candidates = self.dashboard.take_selected_candidates()
        if not candidates:
            candidates = self.rules.take_selected_candidates()
        if not candidates:
            return
        self._persist_rule_candidates(candidates)
        self.repo.save_rule_candidate_queue(self.dashboard.get_candidates())

    def approve_all_candidates(self) -> None:
        candidates = self.dashboard.take_all_candidates()
        if not candidates:
            candidates = self.rules.take_all_candidates()
        if not candidates:
            return
        self._persist_rule_candidates(candidates)
        self.repo.save_rule_candidate_queue(self.dashboard.get_candidates())

    def dismiss_selected_candidates(self) -> None:
        self.dashboard.dismiss_selected_candidates()
        self.repo.save_rule_candidate_queue(self.dashboard.get_candidates())

    def _on_rule_candidate(self, candidate: dict) -> None:
        # Keep queue deduplicated and persistent across days/restarts.
        inserted = self.dashboard.add_candidate(candidate)
        if not inserted:
            return
        self.repo.save_rule_candidate_queue(self.dashboard.get_candidates())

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
                    category=c.get("category", "Neutral"),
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
        self._update_dashboard_productivity(summary, force_trend_refresh=True)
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
        self._update_dashboard_productivity(summary, force_trend_refresh=False)

    def _on_reminder(self, text: str) -> None:
        self.statusBar().showMessage(text, 8000)

    def _on_status(self, s: str) -> None:
        self.statusBar().showMessage(f"Tracking {s}", 3000)
        self.dashboard.set_running(s == "running")
        running = s == "running"
        self.quick_start_button.setEnabled(not running)
        self.quick_stop_button.setEnabled(running)
        self._set_header_status("Running" if running else "Stopped", is_running=running)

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
        # Safe baseline: prefer native rendering for readability.
        app.setStyleSheet("")
        if mode == "dark":
            app.setStyle("Fusion")
            palette = QPalette()
            palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
            palette.setColor(QPalette.ColorRole.WindowText, QColor(255, 255, 255))
            palette.setColor(QPalette.ColorRole.Base, QColor(35, 35, 35))
            palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
            palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 255))
            palette.setColor(QPalette.ColorRole.ToolTipText, QColor(255, 255, 255))
            palette.setColor(QPalette.ColorRole.Text, QColor(255, 255, 255))
            palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
            palette.setColor(QPalette.ColorRole.ButtonText, QColor(255, 255, 255))
            palette.setColor(QPalette.ColorRole.BrightText, QColor(255, 0, 0))
            palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor(0, 0, 0))
            app.setPalette(palette)
            self.insights.apply_theme("dark")
            return

        # system/light -> native platform palette for maximum legibility
        app.setPalette(app.style().standardPalette())
        self.insights.apply_theme("light")

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(self)
        tray_icon = self._load_tray_icon()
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

    def _load_tray_icon(self) -> QIcon:
        candidates = [tray_icon_ico_path(), app_icon_png_path(), app_icon_ico_path()]
        for path in candidates:
            if not path.exists():
                continue
            src = QPixmap(str(path))
            if src.isNull():
                continue
            side = 64
            target_side = 52
            canvas = QPixmap(side, side)
            canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas)
            scaled = src.scaled(
                target_side,
                target_side,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (side - scaled.width()) // 2
            y = (side - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
            painter.end()
            return QIcon(canvas)
        return QIcon()

    def _update_dashboard_productivity(self, summary: dict, force_trend_refresh: bool) -> None:
        breakdown = self._productivity_breakdown(summary)
        goals = {
            "focus_goal_minutes": int(self.settings.get("goal_focus_minutes_per_day", 240)),
            "max_distracting_minutes": int(self.settings.get("goal_max_distracting_minutes", 45)),
        }
        trend = self._productivity_trend(force_refresh=force_trend_refresh)
        self.dashboard.update_productivity(breakdown, goals, trend)

    def _productivity_breakdown(self, summary: dict) -> dict:
        blue = 0.0
        gray = 0.0
        red = 0.0
        for item in summary.get("category_breakdown", []):
            cat = normalize_category(item.get("name"))
            secs = float(item.get("seconds", 0.0))
            if is_focus_category(cat):
                blue += secs
            elif is_distracting_category(cat):
                red += secs
            else:
                gray += secs
        return {"blue_seconds": blue, "gray_seconds": gray, "red_seconds": red}

    def _productivity_trend(self, force_refresh: bool = False) -> dict:
        now = time.time()
        if not force_refresh and self._cached_trend and (now - self._last_trend_refresh_ts) < 60:
            return self._cached_trend

        today = datetime.now().date()
        scores: list[float] = []
        for offset in range(6, -1, -1):
            day = today.fromordinal(today.toordinal() - offset)
            summary = self.repo.summary_for_period(day, day, label=day.isoformat())
            br = self._productivity_breakdown(summary)
            blue = br["blue_seconds"]
            red = br["red_seconds"]
            gray = br["gray_seconds"]
            denom = max(1.0, blue + red + gray)
            score = ((blue - red) / denom) * 100.0
            scores.append(score)

        direction = "flat"
        if scores[-1] - scores[0] > 5:
            direction = "up"
        elif scores[0] - scores[-1] > 5:
            direction = "down"
        trend = {"scores": scores, "direction": direction, "avg_score": (sum(scores) / len(scores)) if scores else 0.0}
        self._cached_trend = trend
        self._last_trend_refresh_ts = now
        return trend

    def _apply_timeline_override(self, app_name: str, category: str) -> None:
        category = normalize_category(category)
        rules = self.repo.list_rules()
        app_key = app_name.strip().lower()
        target = None
        for rule in rules:
            if rule.field == "app" and rule.match_type == "equals" and (rule.pattern or "").strip().lower() == app_key:
                target = rule
                break

        if target is None:
            top_priority = min((r.priority for r in rules), default=0) - 1
            self.repo.upsert_rule(
                Rule(
                    id=None,
                    enabled=True,
                    priority=top_priority,
                    field="app",
                    pattern=app_name.strip(),
                    category=category,
                    match_type="equals",
                )
            )
            verb = "Added"
        else:
            target.enabled = True
            target.category = category
            self.repo.upsert_rule(target)
            verb = "Updated"

        latest_rules = self.repo.list_rules()
        self.rules.set_rules(latest_rules)
        self.rule_engine.set_rules(latest_rules)
        changed = self.repo.recategorize_intervals(self.rule_engine, only_unknown=False)
        self.statusBar().showMessage(f"{verb} app override for '{app_name}' as {category}. Recategorized {changed} intervals.", 7000)
        self.refresh_timeline()
        self.refresh_summary()

    def _add_rule_from_timeline(self, app_name: str, category: str) -> None:
        rules = self.repo.list_rules()
        key = app_name.strip().lower()
        exists = any(
            r.field == "app" and r.match_type == "equals" and (r.pattern or "").strip().lower() == key
            for r in rules
        )
        if exists:
            self._apply_timeline_override(app_name, category)
            return
        next_priority = max((r.priority for r in rules), default=-1) + 1
        self.repo.upsert_rule(
            Rule(
                id=None,
                enabled=True,
                priority=next_priority,
                field="app",
                pattern=app_name.strip(),
                category=normalize_category(category),
                match_type="equals",
            )
        )
        latest_rules = self.repo.list_rules()
        self.rules.set_rules(latest_rules)
        self.rule_engine.set_rules(latest_rules)
        self.statusBar().showMessage(f"Rule created for app '{app_name}'.", 5000)

    def _ignore_app_from_timeline(self, app_name: str) -> None:
        excluded = {x.strip().lower() for x in self.settings.get("excluded_apps", []) if x.strip()}
        key = app_name.strip().lower()
        if not key:
            return
        excluded.add(key)
        next_settings = dict(self.settings)
        next_settings["excluded_apps"] = sorted(excluded)
        self.settings_service.save(next_settings)
        self.settings = self.settings_service.load()
        self.settings["start_with_windows"] = is_startup_enabled()
        self.settings_ui.set_settings(self.settings)
        if self.worker and self.worker.isRunning():
            self.stop_tracking()
            self.start_tracking()
        self.statusBar().showMessage(f"App '{app_name}' added to exclusions.", 6000)

    def _refresh_current_page(self) -> None:
        current_wrapped = self.page_stack.currentWidget()
        current = self._wrapped_to_page.get(current_wrapped, current_wrapped)
        if current is self.dashboard:
            self.refresh_summary()
        elif current is self.timeline:
            self.refresh_timeline()
        elif current is self.insights:
            self.refresh_insights()
        elif current is self.focus:
            self.refresh_focus()
        else:
            self.refresh_summary()
        self.statusBar().showMessage("Refreshed.", 2000)

    def _set_header_status(self, text: str, is_running: bool) -> None:
        self.header_status.setText(text)
        self.header_status.setProperty("running", is_running)
        self.header_status.style().unpolish(self.header_status)
        self.header_status.style().polish(self.header_status)

    def _schedule_rules_autosave(self) -> None:
        self._rules_autosave_timer.start()

    def _autosave_rules(self) -> None:
        self.save_rules(silent=True)
        self.statusBar().showMessage("Rules auto-saved.", 2000)
