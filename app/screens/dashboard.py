from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from utils.time_format import format_hms
from utils.paths import app_icon_png_path


class DashboardScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.start_button = QPushButton("Start Tracking")
        self.stop_button = QPushButton("Stop Tracking")
        self.stop_button.setEnabled(False)

        self.current_activity = QLabel("Current: -")
        self.today_summary = QLabel("Today: active 00:00:00 | lock 00:00:00 | idle 00:00:00")
        self.focus_score = QLabel("Focus score: 0")
        self.collector_status = QLabel("Collectors: -")

        top = QHBoxLayout()
        top.addWidget(self.start_button)
        top.addWidget(self.stop_button)

        root = QVBoxLayout(self)
        root.addLayout(top)
        root.addWidget(self.current_activity)
        root.addWidget(self.today_summary)
        root.addWidget(self.focus_score)
        root.addWidget(self.collector_status)
        root.addStretch(1)

        self._bg_pixmap = QPixmap(str(app_icon_png_path())) if app_icon_png_path().exists() else QPixmap()
        self._bg_label = QLabel(self)
        self._bg_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._bg_label.setScaledContents(True)
        effect = QGraphicsOpacityEffect(self._bg_label)
        effect.setOpacity(0.16)
        self._bg_label.setGraphicsEffect(effect)
        self._bg_label.lower()
        self._position_background()

    def set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def update_activity(self, data: dict) -> None:
        label = f"Current: {data.get('app')} | {data.get('category')}"
        if data.get("domain"):
            label += f" | {data['domain']}"
        if data.get("teams_context_name"):
            label += f" | Teams {data.get('teams_context_type', 'context')}: {data['teams_context_name']}"
        if data.get("is_idle"):
            label += " | IDLE"
        self.current_activity.setText(label)

    def update_summary(self, summary: dict) -> None:
        active = format_hms(summary["total_active_seconds"])
        idle = format_hms(summary["total_idle_seconds"])
        lock_screen = format_hms(summary.get("lock_screen_seconds", 0))
        self.today_summary.setText(
            f"Today: active {active} | lock {lock_screen} | idle {idle} | switches {summary['context_switches']}"
        )
        self.focus_score.setText(f"Focus score: {summary.get('focus_score', 0):.1f}")

    def update_collector_status(self, status: dict) -> None:
        excel = "COM" if status.get("excel_com") else "Title fallback"
        browser = "UIA" if status.get("uia_url_provider") else "Title-only"
        teams = "ON" if status.get("teams_context") else "OFF"
        mode = "Simulation" if status.get("simulation_mode") else "Live"
        self.collector_status.setText(f"Collectors: Browser {browser} | Excel {excel} | Teams {teams} | Mode {mode}")

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._position_background()

    def _position_background(self) -> None:
        if self._bg_pixmap.isNull():
            self._bg_label.hide()
            return
        target = max(180, min(340, self.width() // 3))
        pix = self._bg_pixmap.scaled(target, target, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self._bg_label.setPixmap(pix)
        self._bg_label.resize(pix.size())
        self._bg_label.move(max(8, self.width() - pix.width() - 16), max(8, self.height() - pix.height() - 14))
        self._bg_label.show()
        self._bg_label.lower()
