from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSplitter,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QGridLayout,
    QVBoxLayout,
    QWidget,
)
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
        self.kpi_active = QLabel("00:00:00")
        self.kpi_idle = QLabel("00:00:00")
        self.kpi_switch = QLabel("0")
        self.productivity_title = QLabel("Productivity Pulse")
        self.productivity_help = QLabel(
            "Focus Work = Focus Work + Other Work | Neutral = Neutral/Uncategorized | Distraction = Personal + Distracting"
        )
        self.productivity_help.setWordWrap(True)
        self.productivity_split = QLabel("Focus Work 0% | Neutral 0% | Distraction 0%")
        self.blue_bar = QProgressBar()
        self.gray_bar = QProgressBar()
        self.red_bar = QProgressBar()
        self.goal_focus = QLabel("Daily focus goal: 0/0 min")
        self.goal_distracting = QLabel("Distracting limit: 0/0 min")
        self.trend_label = QLabel("7-day trend: -")
        self.candidate_title = QLabel("Rule Candidate Queue")
        self.candidate_table = QTableWidget(0, 4)
        self.candidate_table.setHorizontalHeaderLabels(["Field", "Match", "Pattern", "Suggested Category"])
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.setMinimumHeight(260)
        self.candidate_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.approve_selected_button = QPushButton("Approve Selected Candidates")
        self.approve_all_button = QPushButton("Approve All Candidates")
        self.dismiss_selected_button = QPushButton("Dismiss Selected Candidates")
        self.candidate_status = QLabel("Candidate queue: 0")

        top = QHBoxLayout()
        top.addWidget(self.start_button)
        top.addWidget(self.stop_button)
        top.addStretch(1)

        section_live = QGroupBox("Live Activity")
        live_layout = QVBoxLayout(section_live)
        live_layout.addLayout(top)
        kpi_row = QGridLayout()
        kpi_row.addWidget(self._kpi_card("Active Time", self.kpi_active), 0, 0)
        kpi_row.addWidget(self._kpi_card("Idle Time", self.kpi_idle), 0, 1)
        kpi_row.addWidget(self._kpi_card("Switches", self.kpi_switch), 0, 2)
        live_layout.addLayout(kpi_row)
        live_layout.addWidget(self.current_activity)
        live_layout.addWidget(self.today_summary)
        live_layout.addWidget(self.focus_score)
        live_layout.addWidget(self.collector_status)

        candidate_actions = QGridLayout()
        candidate_actions.addWidget(self.approve_selected_button, 0, 0)
        candidate_actions.addWidget(self.approve_all_button, 0, 1)
        candidate_actions.addWidget(self.dismiss_selected_button, 1, 0, 1, 2)
        candidate_actions.setHorizontalSpacing(8)
        candidate_actions.setVerticalSpacing(6)

        section_productivity = QGroupBox("Productivity")
        productivity_layout = QVBoxLayout(section_productivity)
        productivity_layout.addWidget(self.productivity_title)
        productivity_layout.addWidget(self.productivity_help)
        productivity_layout.addWidget(self.productivity_split)
        productivity_layout.addWidget(self.blue_bar)
        productivity_layout.addWidget(self.gray_bar)
        productivity_layout.addWidget(self.red_bar)
        productivity_layout.addWidget(self.goal_focus)
        productivity_layout.addWidget(self.goal_distracting)
        productivity_layout.addWidget(self.trend_label)

        section_queue = QGroupBox("Rule Candidate Queue")
        queue_layout = QVBoxLayout(section_queue)
        queue_layout.addWidget(self.candidate_table)
        queue_layout.addLayout(candidate_actions)
        queue_layout.addWidget(self.candidate_status)

        self.section_splitter = QSplitter(Qt.Orientation.Vertical)
        self.section_splitter.addWidget(section_live)
        self.section_splitter.addWidget(section_productivity)
        self.section_splitter.addWidget(section_queue)
        self.section_splitter.setStretchFactor(0, 1)
        self.section_splitter.setStretchFactor(1, 1)
        self.section_splitter.setStretchFactor(2, 2)

        self._content = QWidget()
        content_root = QVBoxLayout(self._content)
        content_root.setSpacing(10)
        content_root.addWidget(self.section_splitter, 1)
        content_root.addStretch(1)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(self._content)

        root = QVBoxLayout(self)
        root.addWidget(self._scroll)
        self.blue_bar.setFormat("Focus Work")
        self.gray_bar.setFormat("Neutral")
        self.red_bar.setFormat("Distraction")
        self._style_productivity_bars()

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
        self.kpi_active.setText(active)
        self.kpi_idle.setText(idle)
        self.kpi_switch.setText(str(summary.get("context_switches", 0)))
        self.today_summary.setText(
            f"Today: active {active} | idle {idle} | switches {summary['context_switches']}"
        )
        self.focus_score.setText(f"Focus score: {summary.get('focus_score', 0):.1f}")

    def update_productivity(self, breakdown: dict, goals: dict, trend: dict) -> None:
        blue = max(0.0, float(breakdown.get("blue_seconds", 0.0)))
        gray = max(0.0, float(breakdown.get("gray_seconds", 0.0)))
        red = max(0.0, float(breakdown.get("red_seconds", 0.0)))
        total = max(1.0, blue + gray + red)
        self.productivity_split.setText(
            "Focus Work {:.0f}% | Neutral {:.0f}% | Distraction {:.0f}%".format(
                (blue / total) * 100.0,
                (gray / total) * 100.0,
                (red / total) * 100.0,
            )
        )
        self._set_bar_values(blue, gray, red, total)

        focus_goal_min = max(1, int(goals.get("focus_goal_minutes", 240)))
        distracting_goal_min = max(1, int(goals.get("max_distracting_minutes", 45)))
        focus_min = int(blue // 60)
        red_min = int(red // 60)
        self.goal_focus.setText(f"Daily focus goal: {focus_min}/{focus_goal_min} min")
        self.goal_distracting.setText(f"Distracting limit: {red_min}/{distracting_goal_min} min")

        direction = trend.get("direction", "flat")
        scores = trend.get("scores", [])
        spark = self._spark(scores)
        avg = float(trend.get("avg_score", 0.0))
        trend_word = "Improving" if direction == "up" else ("Declining" if direction == "down" else "Flat")
        self.trend_label.setText(f"7-day trend: {trend_word} | avg {avg:.1f} | {spark}")

    def update_collector_status(self, status: dict) -> None:
        excel = "COM" if status.get("excel_com") else "Title fallback"
        browser = "UIA" if status.get("uia_url_provider") else "Title-only"
        teams = "ON" if status.get("teams_context") else "OFF"
        mode = "Simulation" if status.get("simulation_mode") else "Live"
        self.collector_status.setText(f"Collectors: Browser {browser} | Excel {excel} | Teams {teams} | Mode {mode}")

    def set_candidates(self, candidates: list[dict]) -> None:
        self.candidate_table.setRowCount(0)
        for candidate in candidates:
            self.add_candidate(candidate)
        self._update_candidate_status()

    def add_candidate(self, candidate: dict) -> bool:
        key = (
            str(candidate.get("field", "")),
            str(candidate.get("match_type", "equals")),
            str(candidate.get("pattern", "")).lower(),
        )
        for r in range(self.candidate_table.rowCount()):
            existing = (
                self.candidate_table.item(r, 0).text(),
                self.candidate_table.item(r, 1).text(),
                self.candidate_table.item(r, 2).text().lower(),
            )
            if key == existing:
                return False

        idx = self.candidate_table.rowCount()
        self.candidate_table.insertRow(idx)
        self.candidate_table.setItem(idx, 0, QTableWidgetItem(str(candidate.get("field", ""))))
        self.candidate_table.setItem(idx, 1, QTableWidgetItem(str(candidate.get("match_type", "equals"))))
        self.candidate_table.setItem(idx, 2, QTableWidgetItem(str(candidate.get("pattern", ""))))
        self._set_category_combo(idx, str(candidate.get("category", "Neutral")))
        self._update_candidate_status()
        return True

    def get_candidates(self) -> list[dict]:
        out: list[dict] = []
        for row in range(self.candidate_table.rowCount()):
            out.append(
                {
                    "field": self.candidate_table.item(row, 0).text(),
                    "match_type": self.candidate_table.item(row, 1).text(),
                    "pattern": self.candidate_table.item(row, 2).text(),
                    "category": self._candidate_value(row, 3),
                }
            )
        return out

    def take_selected_candidates(self) -> list[dict]:
        rows = sorted({i.row() for i in self.candidate_table.selectedIndexes()}, reverse=True)
        return self._take_rows(rows)

    def take_all_candidates(self) -> list[dict]:
        rows = list(reversed(range(self.candidate_table.rowCount())))
        return self._take_rows(rows)

    def dismiss_selected_candidates(self) -> None:
        rows = sorted({i.row() for i in self.candidate_table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.candidate_table.removeRow(row)
        self._update_candidate_status()

    def _take_rows(self, rows: list[int]) -> list[dict]:
        out: list[dict] = []
        for row in rows:
            out.append(
                {
                    "field": self.candidate_table.item(row, 0).text(),
                    "match_type": self.candidate_table.item(row, 1).text(),
                    "pattern": self.candidate_table.item(row, 2).text(),
                    "category": self._candidate_value(row, 3),
                }
            )
            self.candidate_table.removeRow(row)
        self._update_candidate_status()
        return out

    def _update_candidate_status(self) -> None:
        self.candidate_status.setText(f"Candidate queue: {self.candidate_table.rowCount()}")

    def _set_bar_values(self, blue: float, gray: float, red: float, total: float) -> None:
        total_i = int(max(1.0, total))
        self.blue_bar.setRange(0, total_i)
        self.gray_bar.setRange(0, total_i)
        self.red_bar.setRange(0, total_i)
        self.blue_bar.setValue(int(blue))
        self.gray_bar.setValue(int(gray))
        self.red_bar.setValue(int(red))

    def _style_productivity_bars(self) -> None:
        for bar, color in [
            (self.blue_bar, "#2878d8"),
            (self.gray_bar, "#8b9299"),
            (self.red_bar, "#d14b4b"),
        ]:
            bar.setTextVisible(True)
            bar.setMinimumHeight(18)
            bar.setStyleSheet(
                "QProgressBar { border-radius: 5px; } "
                f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
            )

    def _spark(self, values: list[float]) -> str:
        if not values:
            return "-"
        chars = "._-^"
        lo = min(values)
        hi = max(values)
        span = hi - lo
        if span <= 1e-9:
            return "." * min(len(values), 14)
        out = []
        for v in values[-14:]:
            idx = int(((v - lo) / span) * (len(chars) - 1))
            out.append(chars[max(0, min(len(chars) - 1, idx))])
        return "".join(out)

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

    def _set_category_combo(self, row: int, selected: str) -> None:
        combo = QComboBox()
        options = ["Focus Work", "Other Work", "Neutral", "Personal", "Distracting"]
        combo.addItems(options)
        idx = combo.findText(selected)
        combo.setCurrentIndex(idx if idx >= 0 else combo.findText("Neutral"))
        combo.setEnabled(False)
        self.candidate_table.setCellWidget(row, 3, combo)

    def _candidate_value(self, row: int, col: int) -> str:
        widget = self.candidate_table.cellWidget(row, col)
        if isinstance(widget, QComboBox):
            return widget.currentText()
        item = self.candidate_table.item(row, col)
        return item.text() if item else ""

    def _kpi_card(self, title: str, value_widget: QLabel) -> QWidget:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        value_widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value_widget.setObjectName("KpiValue")
        layout.addWidget(value_widget)
        return box
