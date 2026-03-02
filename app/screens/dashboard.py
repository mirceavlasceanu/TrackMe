from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from utils.time_format import format_hms


class DashboardScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.start_button = QPushButton("Start Tracking")
        self.stop_button = QPushButton("Stop Tracking")
        self.stop_button.setEnabled(False)

        self.current_activity = QLabel("Current: -")
        self.today_summary = QLabel("Today: active 00:00:00 | idle 00:00:00")
        self.focus_score = QLabel("Focus score: 0")

        top = QHBoxLayout()
        top.addWidget(self.start_button)
        top.addWidget(self.stop_button)

        root = QVBoxLayout(self)
        root.addLayout(top)
        root.addWidget(self.current_activity)
        root.addWidget(self.today_summary)
        root.addWidget(self.focus_score)
        root.addStretch(1)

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
        self.today_summary.setText(f"Today: active {active} | idle {idle} | switches {summary['context_switches']}")
        self.focus_score.setText(f"Focus score: {summary.get('focus_score', 0):.1f}")
