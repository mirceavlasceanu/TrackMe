from __future__ import annotations

from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.models import PrivacyMode
from utils.version import APP_VERSION

_PRIVACY_OPTIONS = [
    ("Full details", PrivacyMode.FULL.value),
    ("Domain only (safer)", PrivacyMode.DOMAIN_ONLY.value),
    ("Hashed/anonymized", PrivacyMode.HASHED.value),
]

_THEME_OPTIONS = [
    ("System", "system"),
    ("Light", "light"),
    ("Dark", "dark"),
]


class SettingsScreen(QWidget):
    run_setup_requested = Signal()

    def __init__(self):
        super().__init__()

        self.poll_input = QSpinBox()
        self.poll_input.setRange(1, 10)
        self.poll_input.setSuffix(" s")
        self.idle_input = QSpinBox()
        self.idle_input.setRange(30, 3600)
        self.idle_input.setSuffix(" s")
        self.away_input = QSpinBox()
        self.away_input.setRange(60, 7200)
        self.away_input.setSuffix(" s")

        self.privacy_combo = QComboBox()
        for label, value in _PRIVACY_OPTIONS:
            self.privacy_combo.addItem(label, value)
        self.privacy_preview = QLabel("")
        self.privacy_preview.setWordWrap(True)
        self.theme_combo = QComboBox()
        for label, value in _THEME_OPTIONS:
            self.theme_combo.addItem(label, value)

        self.capture_title = QCheckBox("Capture window title")
        self.capture_sheet = QCheckBox("Capture Excel sheet name")
        self.simulation_mode = QCheckBox("Simulation mode")
        self.start_with_windows = QCheckBox("Start app with Windows")
        self.auto_add_rules = QCheckBox("Auto-add new process/domain rules")
        self.version_label = QLabel(APP_VERSION)

        self.excluded_apps = QPlainTextEdit()
        self.excluded_apps.setPlaceholderText("One app/process per line, e.g. chrome.exe")
        self.excluded_domains = QPlainTextEdit()
        self.excluded_domains.setPlaceholderText("One domain per line, e.g. youtube.com")
        self.excluded_workbooks = QPlainTextEdit()
        self.excluded_workbooks.setPlaceholderText("One workbook path prefix per line")

        self.workday_checks = {
            0: QCheckBox("Mon"),
            1: QCheckBox("Tue"),
            2: QCheckBox("Wed"),
            3: QCheckBox("Thu"),
            4: QCheckBox("Fri"),
            5: QCheckBox("Sat"),
            6: QCheckBox("Sun"),
        }
        self.range1_start = QTimeEdit(QTime(9, 0))
        self.range1_end = QTimeEdit(QTime(12, 0))
        self.use_second_range = QCheckBox("Use second range")
        self.range2_start = QTimeEdit(QTime(13, 0))
        self.range2_end = QTimeEdit(QTime(18, 0))

        self.w_idle = _weight_spin()
        self.w_switch = _weight_spin()
        self.w_distract = _weight_spin()
        self.w_focus = _weight_spin()
        self.w_work = _weight_spin()
        self.goal_focus_minutes = QSpinBox()
        self.goal_focus_minutes.setRange(30, 1000)
        self.goal_focus_minutes.setSuffix(" min")
        self.goal_distracting_minutes = QSpinBox()
        self.goal_distracting_minutes.setRange(5, 600)
        self.goal_distracting_minutes.setSuffix(" min")
        self._apply_tooltips()

        self.save_button = QPushButton("Save Settings")
        self.recommended_button = QPushButton("Use Recommended")
        self.run_setup_button = QPushButton("Run Setup Wizard Again")
        self.status = QLabel("-")
        self.show_advanced = QCheckBox("Show advanced options")
        self.show_advanced.setChecked(False)

        self._content = QWidget()
        self._content.setMaximumWidth(980)
        content_layout = QVBoxLayout(self._content)
        self.tracking_group = self._build_tracking_group()
        self.working_group = self._build_working_hours_group()
        self.focus_group = self._build_focus_group()
        self.exclusions_group = self._build_exclusions_group()
        top_groups = QWidget()
        top_layout = QVBoxLayout(top_groups)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.addWidget(self.tracking_group)
        top_layout.addWidget(self.working_group)

        bottom_groups = QWidget()
        bottom_layout = QVBoxLayout(bottom_groups)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.addWidget(self.show_advanced)
        bottom_layout.addWidget(self.focus_group)
        bottom_layout.addWidget(self.exclusions_group)

        self.splitter = QSplitter()
        self.splitter.setOrientation(Qt.Orientation.Vertical)
        self.splitter.addWidget(top_groups)
        self.splitter.addWidget(bottom_groups)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        content_layout.addWidget(self.splitter)

        actions = QHBoxLayout()
        actions.addWidget(self.save_button)
        actions.addWidget(self.recommended_button)
        actions.addWidget(self.run_setup_button)
        actions.addWidget(self.status)
        actions.addStretch(1)
        content_layout.addLayout(actions)
        content_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self._content)

        root = QVBoxLayout(self)
        root.addWidget(scroll)

        self._apply_responsive_sizes()
        self.privacy_combo.currentIndexChanged.connect(self._update_privacy_preview)
        self.show_advanced.toggled.connect(self._toggle_advanced_groups)
        self.run_setup_button.clicked.connect(self.run_setup_requested.emit)
        self.recommended_button.clicked.connect(self.apply_recommended)
        self._update_privacy_preview()
        self._toggle_advanced_groups(False)

    def _build_tracking_group(self) -> QWidget:
        group = QGroupBox("Tracking")
        form = QFormLayout(group)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("How often to check activity", self.poll_input)
        form.addRow("Mark me idle after", self.idle_input)
        form.addRow("Mark me away after", self.away_input)
        form.addRow("Privacy mode", self.privacy_combo)
        form.addRow("Privacy preview", self.privacy_preview)
        form.addRow("Theme mode", self.theme_combo)
        form.addRow("App version", self.version_label)
        form.addRow("", self.capture_title)
        form.addRow("", self.capture_sheet)
        form.addRow("", self.simulation_mode)
        form.addRow("", self.start_with_windows)
        form.addRow("", self.auto_add_rules)
        return group

    def _build_working_hours_group(self) -> QWidget:
        group = QGroupBox("Working Hours")
        layout = QGridLayout(group)

        day_row = QHBoxLayout()
        for day in self.workday_checks.values():
            day_row.addWidget(day)
        day_row.addStretch(1)

        layout.addWidget(QLabel("Apply to weekdays:"), 0, 0)
        layout.addLayout(day_row, 0, 1, 1, 3)

        layout.addWidget(QLabel("Range 1 start (HH:mm)"), 1, 0)
        layout.addWidget(self.range1_start, 1, 1)
        layout.addWidget(QLabel("Range 1 end (HH:mm)"), 1, 2)
        layout.addWidget(self.range1_end, 1, 3)

        layout.addWidget(self.use_second_range, 2, 0, 1, 2)
        layout.addWidget(QLabel("Range 2 start (HH:mm)"), 3, 0)
        layout.addWidget(self.range2_start, 3, 1)
        layout.addWidget(QLabel("Range 2 end (HH:mm)"), 3, 2)
        layout.addWidget(self.range2_end, 3, 3)
        return group

    def _build_focus_group(self) -> QWidget:
        group = QGroupBox("Focus Score Weights")
        form = QFormLayout(group)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Max idle penalty (points)", self.w_idle)
        form.addRow("Max switching penalty (points)", self.w_switch)
        form.addRow("Max distraction penalty (points)", self.w_distract)
        form.addRow("Max focus-block bonus (points)", self.w_focus)
        form.addRow("Max work/learning bonus (points)", self.w_work)
        form.addRow("Goal focus time/day", self.goal_focus_minutes)
        form.addRow("Goal max distracting/day", self.goal_distracting_minutes)
        return group

    def _build_exclusions_group(self) -> QWidget:
        group = QGroupBox("Exclusions")
        form = QFormLayout(group)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow("Excluded apps/processes", self.excluded_apps)
        form.addRow("Excluded domains", self.excluded_domains)
        form.addRow("Excluded workbook paths", self.excluded_workbooks)
        return group

    def set_settings(self, s: dict) -> None:
        self.poll_input.setValue(int(s.get("poll_interval_seconds", 2)))
        self.idle_input.setValue(int(s.get("idle_threshold_seconds", 120)))
        self.away_input.setValue(int(s.get("away_threshold_seconds", 600)))

        mode = s.get("privacy_mode", PrivacyMode.DOMAIN_ONLY.value)
        idx = max(0, self.privacy_combo.findData(mode))
        self.privacy_combo.setCurrentIndex(idx)
        self._update_privacy_preview()
        theme_mode = s.get("theme_mode", "system")
        theme_idx = max(0, self.theme_combo.findData(theme_mode))
        self.theme_combo.setCurrentIndex(theme_idx)

        self.capture_title.setChecked(bool(s.get("capture_window_title", True)))
        self.capture_sheet.setChecked(bool(s.get("capture_excel_sheet", False)))
        self.simulation_mode.setChecked(bool(s.get("simulation_mode", False)))
        self.start_with_windows.setChecked(bool(s.get("start_with_windows", False)))
        self.auto_add_rules.setChecked(bool(s.get("auto_add_rule_candidates", True)))

        self.excluded_apps.setPlainText("\n".join(s.get("excluded_apps", [])))
        self.excluded_domains.setPlainText("\n".join(s.get("excluded_domains", [])))
        self.excluded_workbooks.setPlainText("\n".join(s.get("excluded_workbook_paths", [])))

        for d in self.workday_checks.values():
            d.setChecked(False)
        working = s.get("working_hours", {}) or {}
        for k in working.keys():
            day = int(k)
            if day in self.workday_checks:
                self.workday_checks[day].setChecked(True)

        first_day_ranges = []
        for day in [0, 1, 2, 3, 4, 5, 6]:
            arr = working.get(str(day), [])
            if arr:
                first_day_ranges = arr
                break
        if first_day_ranges:
            self.range1_start.setTime(_parse_time(first_day_ranges[0].get("start", "09:00")))
            self.range1_end.setTime(_parse_time(first_day_ranges[0].get("end", "12:00")))
            if len(first_day_ranges) > 1:
                self.use_second_range.setChecked(True)
                self.range2_start.setTime(_parse_time(first_day_ranges[1].get("start", "13:00")))
                self.range2_end.setTime(_parse_time(first_day_ranges[1].get("end", "18:00")))
            else:
                self.use_second_range.setChecked(False)

        fw = s.get("focus_weights", {}) or {}
        self.w_idle.setValue(float(fw.get("idle_penalty_max", 30)))
        self.w_switch.setValue(float(fw.get("switching_penalty_max", 20)))
        self.w_distract.setValue(float(fw.get("distraction_penalty_max", 20)))
        self.w_focus.setValue(float(fw.get("focus_block_bonus_max", 15)))
        self.w_work.setValue(float(fw.get("work_learning_bonus_max", 15)))
        self.goal_focus_minutes.setValue(int(s.get("goal_focus_minutes_per_day", 240)))
        self.goal_distracting_minutes.setValue(int(s.get("goal_max_distracting_minutes", 45)))

    def read_settings(self) -> dict:
        selected_days = [day for day, cb in self.workday_checks.items() if cb.isChecked()]
        ranges = [
            {
                "start": self.range1_start.time().toString("HH:mm"),
                "end": self.range1_end.time().toString("HH:mm"),
            }
        ]
        if self.use_second_range.isChecked():
            ranges.append(
                {
                    "start": self.range2_start.time().toString("HH:mm"),
                    "end": self.range2_end.time().toString("HH:mm"),
                }
            )

        working_hours = {str(day): list(ranges) for day in selected_days}

        return {
            "poll_interval_seconds": int(self.poll_input.value()),
            "idle_threshold_seconds": int(self.idle_input.value()),
            "away_threshold_seconds": int(self.away_input.value()),
            "privacy_mode": self.privacy_combo.currentData(),
            "theme_mode": self.theme_combo.currentData(),
            "capture_window_title": self.capture_title.isChecked(),
            "capture_excel_sheet": self.capture_sheet.isChecked(),
            "simulation_mode": self.simulation_mode.isChecked(),
            "start_with_windows": self.start_with_windows.isChecked(),
            "auto_add_rule_candidates": self.auto_add_rules.isChecked(),
            "excluded_apps": _lines(self.excluded_apps.toPlainText()),
            "excluded_domains": _lines(self.excluded_domains.toPlainText()),
            "excluded_workbook_paths": _lines(self.excluded_workbooks.toPlainText()),
            "working_hours": working_hours,
            "focus_weights": {
                "idle_penalty_max": float(self.w_idle.value()),
                "switching_penalty_max": float(self.w_switch.value()),
                "distraction_penalty_max": float(self.w_distract.value()),
                "focus_block_bonus_max": float(self.w_focus.value()),
                "work_learning_bonus_max": float(self.w_work.value()),
            },
            "goal_focus_minutes_per_day": int(self.goal_focus_minutes.value()),
            "goal_max_distracting_minutes": int(self.goal_distracting_minutes.value()),
        }

    def _apply_tooltips(self) -> None:
        self.poll_input.setToolTip("How often the tracker checks the active window. Lower values are more precise.")
        self.idle_input.setToolTip("User is marked Idle after this many seconds without keyboard/mouse input.")
        self.away_input.setToolTip("User is marked Away after this many seconds without keyboard/mouse input.")
        self.privacy_combo.setToolTip("Controls how much page/title detail is saved to local DB.")
        self.theme_combo.setToolTip("Choose application appearance: follow OS, force light, or force dark.")
        self.capture_title.setToolTip("When enabled, stores active window title (subject to privacy mode).")
        self.capture_sheet.setToolTip("When enabled, stores active Excel sheet name when available.")
        self.simulation_mode.setToolTip("Generates synthetic events for testing without real Windows API capture.")
        self.start_with_windows.setToolTip("If enabled, TrackMe launches automatically when you sign in to Windows.")
        self.auto_add_rules.setToolTip("Automatically creates new process/domain rules when unseen entities are tracked.")
        self.excluded_apps.setToolTip("One app/process per line. Matching events are ignored.")
        self.excluded_domains.setToolTip("One domain per line. Matching browser events are ignored.")
        self.excluded_workbooks.setToolTip("One workbook path prefix per line. Matching Excel events are ignored.")
        self.range1_start.setToolTip("Primary working-hours start time.")
        self.range1_end.setToolTip("Primary working-hours end time.")
        self.use_second_range.setToolTip("Enable a second working-hours interval, e.g. after lunch.")
        self.range2_start.setToolTip("Secondary working-hours start time.")
        self.range2_end.setToolTip("Secondary working-hours end time.")
        self.w_idle.setToolTip("Maximum focus-score penalty contribution from idle ratio.")
        self.w_switch.setToolTip("Maximum focus-score penalty contribution from context switching.")
        self.w_distract.setToolTip("Maximum focus-score penalty contribution from distraction during working hours.")
        self.w_focus.setToolTip("Maximum focus-score bonus from sustained focus blocks.")
        self.w_work.setToolTip("Maximum focus-score bonus from Work/Learning ratio.")
        self.goal_focus_minutes.setToolTip("Target minutes per day in Focus Work/Other Work (Blue bucket).")
        self.goal_distracting_minutes.setToolTip("Target maximum minutes per day in Distracting/Personal (Red bucket).")

    def _apply_responsive_sizes(self) -> None:
        for widget in [
            self.poll_input,
            self.idle_input,
            self.away_input,
            self.w_idle,
            self.w_switch,
            self.w_distract,
            self.w_focus,
            self.w_work,
            self.goal_focus_minutes,
            self.goal_distracting_minutes,
        ]:
            widget.setMaximumWidth(220)
            widget.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
        for widget in [self.privacy_combo, self.theme_combo, self.range1_start, self.range1_end, self.range2_start, self.range2_end]:
            widget.setMaximumWidth(280)
        for widget in [self.excluded_apps, self.excluded_domains, self.excluded_workbooks]:
            widget.setMaximumHeight(56)
        self.run_setup_button.setMaximumWidth(220)

    def _update_privacy_preview(self) -> None:
        mode = self.privacy_combo.currentData() or PrivacyMode.DOMAIN_ONLY.value
        self.privacy_preview.setText(_privacy_preview_text(str(mode)))

    def _toggle_advanced_groups(self, show: bool) -> None:
        self.focus_group.setVisible(show)
        self.exclusions_group.setVisible(show)

    def apply_recommended(self) -> None:
        self.poll_input.setValue(2)
        self.idle_input.setValue(120)
        self.away_input.setValue(600)
        self.privacy_combo.setCurrentIndex(max(0, self.privacy_combo.findData(PrivacyMode.DOMAIN_ONLY.value)))
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData("system")))
        self.capture_title.setChecked(True)
        self.capture_sheet.setChecked(False)
        self.auto_add_rules.setChecked(True)
        self.goal_focus_minutes.setValue(240)
        self.goal_distracting_minutes.setValue(45)
        self.status.setText("Recommended values applied. Save to persist.")


def _weight_spin() -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(0.0, 50.0)
    s.setDecimals(1)
    s.setSingleStep(1.0)
    s.setSuffix(" pts")
    return s


def _lines(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if x.strip()]


def _parse_time(value: str) -> QTime:
    t = QTime.fromString(value, "HH:mm")
    if not t.isValid():
        return QTime(9, 0)
    return t


def _privacy_preview_text(mode: str) -> str:
    if mode == PrivacyMode.FULL.value:
        return "Stores full URL/title/context locally. Example: https://docs.python.org | Sprint Planning - Teams."
    if mode == PrivacyMode.HASHED.value:
        return "Stores SHA-256 hashes of URL/title/context text. Original text is not persisted."
    return "Stores domain only and redacts title/context text. Example: docs.python.org | [redacted]."
