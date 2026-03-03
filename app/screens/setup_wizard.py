from __future__ import annotations

from copy import deepcopy

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.models import PrivacyMode
from services.settings_service import DEFAULT_SETTINGS, SETUP_VERSION


class SetupWizard(QDialog):
    def __init__(self, initial_settings: dict):
        super().__init__()
        self.setWindowTitle("TrackMe Setup")
        self.setMinimumWidth(700)
        self._settings = deepcopy(initial_settings)
        self._step = 0
        self._steps_total = 4

        self.progress = QLabel("")
        self.stack = QStackedWidget()
        self.btn_back = QPushButton("Back")
        self.btn_next = QPushButton("Next")
        self.btn_finish = QPushButton("Finish")
        self.btn_recommended = QPushButton("Use Recommended Defaults")

        self._build_step_privacy()
        self._build_step_working_hours()
        self._build_step_exclusions()
        self._build_step_finish()

        actions = QHBoxLayout()
        actions.addWidget(self.btn_recommended)
        actions.addStretch(1)
        actions.addWidget(self.btn_back)
        actions.addWidget(self.btn_next)
        actions.addWidget(self.btn_finish)

        root = QVBoxLayout(self)
        root.addWidget(self.progress)
        root.addWidget(self.stack, stretch=1)
        root.addLayout(actions)

        self.btn_back.clicked.connect(self._prev)
        self.btn_next.clicked.connect(self._next)
        self.btn_finish.clicked.connect(self._finish)
        self.btn_recommended.clicked.connect(self._apply_recommended)
        self._sync_ui_from_settings()
        self._refresh_nav()

    def result_settings(self) -> dict:
        out = deepcopy(self._settings)
        out["first_run_setup_completed"] = True
        out["setup_version"] = SETUP_VERSION
        return out

    def _build_step_privacy(self) -> None:
        page = QWidget()
        layout = QFormLayout(page)
        self.privacy_mode = QComboBox()
        self.privacy_mode.addItem("Full details", PrivacyMode.FULL.value)
        self.privacy_mode.addItem("Domain only (Recommended)", PrivacyMode.DOMAIN_ONLY.value)
        self.privacy_mode.addItem("Hashed/anonymized", PrivacyMode.HASHED.value)
        self.theme_mode = QComboBox()
        self.theme_mode.addItem("System (Recommended)", "system")
        self.theme_mode.addItem("Light", "light")
        self.theme_mode.addItem("Dark", "dark")
        self.capture_title = QCheckBox("Capture active window title")
        self.capture_sheet = QCheckBox("Capture Excel sheet name")
        self.preview = QLabel("")
        self.preview.setWordWrap(True)

        layout.addRow("Privacy mode", self.privacy_mode)
        layout.addRow("Theme", self.theme_mode)
        layout.addRow("", self.capture_title)
        layout.addRow("", self.capture_sheet)
        layout.addRow("Preview", self.preview)

        self.privacy_mode.currentIndexChanged.connect(self._update_privacy_preview)
        self.stack.addWidget(page)

    def _build_step_working_hours(self) -> None:
        page = QWidget()
        root = QVBoxLayout(page)
        root.addWidget(QLabel("Choose your normal working days and hours."))

        grid = QGridLayout()
        self.day_checks = {
            0: QCheckBox("Mon"),
            1: QCheckBox("Tue"),
            2: QCheckBox("Wed"),
            3: QCheckBox("Thu"),
            4: QCheckBox("Fri"),
            5: QCheckBox("Sat"),
            6: QCheckBox("Sun"),
        }
        for idx, cb in self.day_checks.items():
            grid.addWidget(cb, idx // 4, idx % 4)
        root.addLayout(grid)

        form = QFormLayout()
        self.range1_start = QTimeEdit(QTime(9, 0))
        self.range1_end = QTimeEdit(QTime(12, 0))
        self.use_second = QCheckBox("Use second range")
        self.range2_start = QTimeEdit(QTime(13, 0))
        self.range2_end = QTimeEdit(QTime(18, 0))
        form.addRow("Range 1 start", self.range1_start)
        form.addRow("Range 1 end", self.range1_end)
        form.addRow("", self.use_second)
        form.addRow("Range 2 start", self.range2_start)
        form.addRow("Range 2 end", self.range2_end)
        root.addLayout(form)

        self.working_preview = QLabel("")
        self.working_preview.setWordWrap(True)
        root.addWidget(self.working_preview)
        root.addStretch(1)

        for cb in self.day_checks.values():
            cb.toggled.connect(self._update_working_preview)
        for w in [self.range1_start, self.range1_end, self.range2_start, self.range2_end, self.use_second]:
            if hasattr(w, "timeChanged"):
                w.timeChanged.connect(self._update_working_preview)
            if hasattr(w, "toggled"):
                w.toggled.connect(self._update_working_preview)
        self.stack.addWidget(page)

    def _build_step_exclusions(self) -> None:
        page = QWidget()
        form = QFormLayout(page)
        self.excluded_apps = QPlainTextEdit()
        self.excluded_domains = QPlainTextEdit()
        self.excluded_workbooks = QPlainTextEdit()
        self.excluded_apps.setPlaceholderText("One app/process per line, e.g. chrome.exe")
        self.excluded_domains.setPlaceholderText("One domain per line, e.g. youtube.com")
        self.excluded_workbooks.setPlaceholderText("One workbook path prefix per line")
        form.addRow(QLabel("Optional: add exclusions to ignore personal/private activity."))
        form.addRow("Excluded apps", self.excluded_apps)
        form.addRow("Excluded domains", self.excluded_domains)
        form.addRow("Excluded workbook paths", self.excluded_workbooks)
        self.stack.addWidget(page)

    def _build_step_finish(self) -> None:
        page = QWidget()
        form = QFormLayout(page)
        self.start_with_windows = QCheckBox("Launch TrackMe when I sign in to Windows")
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        form.addRow("", self.start_with_windows)
        form.addRow("Summary", self.summary)
        form.addRow(QLabel("You can edit everything later from Settings -> General or Settings -> Advanced."))
        self.stack.addWidget(page)

    def _refresh_nav(self) -> None:
        self.progress.setText(f"Setup step {self._step + 1}/{self._steps_total}")
        self.stack.setCurrentIndex(self._step)
        self.btn_back.setEnabled(self._step > 0)
        self.btn_next.setVisible(self._step < self._steps_total - 1)
        self.btn_finish.setVisible(self._step == self._steps_total - 1)
        if self._step == self._steps_total - 1:
            self._update_summary()

    def _prev(self) -> None:
        self._collect_current_step()
        self._step = max(0, self._step - 1)
        self._refresh_nav()

    def _next(self) -> None:
        if not self._validate_step():
            return
        self._collect_current_step()
        self._step = min(self._steps_total - 1, self._step + 1)
        self._refresh_nav()

    def _finish(self) -> None:
        if not self._validate_step():
            return
        self._collect_current_step()
        self.accept()

    def _apply_recommended(self) -> None:
        self._settings = deepcopy(DEFAULT_SETTINGS)
        self._settings["privacy_mode"] = PrivacyMode.DOMAIN_ONLY.value
        self._settings["theme_mode"] = "system"
        self._settings["capture_window_title"] = True
        self._settings["capture_excel_sheet"] = False
        self._settings["start_with_windows"] = False
        self._sync_ui_from_settings()

    def _sync_ui_from_settings(self) -> None:
        mode = self._settings.get("privacy_mode", PrivacyMode.DOMAIN_ONLY.value)
        self.privacy_mode.setCurrentIndex(max(0, self.privacy_mode.findData(mode)))
        theme = self._settings.get("theme_mode", "system")
        self.theme_mode.setCurrentIndex(max(0, self.theme_mode.findData(theme)))
        self.capture_title.setChecked(bool(self._settings.get("capture_window_title", True)))
        self.capture_sheet.setChecked(bool(self._settings.get("capture_excel_sheet", False)))

        for cb in self.day_checks.values():
            cb.setChecked(False)
        wh = self._settings.get("working_hours", {}) or {}
        for k in wh.keys():
            day = int(k)
            if day in self.day_checks:
                self.day_checks[day].setChecked(True)
        first = []
        for d in range(7):
            arr = wh.get(str(d), [])
            if arr:
                first = arr
                break
        if first:
            self.range1_start.setTime(_parse_time(first[0].get("start", "09:00")))
            self.range1_end.setTime(_parse_time(first[0].get("end", "12:00")))
            if len(first) > 1:
                self.use_second.setChecked(True)
                self.range2_start.setTime(_parse_time(first[1].get("start", "13:00")))
                self.range2_end.setTime(_parse_time(first[1].get("end", "18:00")))
            else:
                self.use_second.setChecked(False)

        self.excluded_apps.setPlainText("\n".join(self._settings.get("excluded_apps", [])))
        self.excluded_domains.setPlainText("\n".join(self._settings.get("excluded_domains", [])))
        self.excluded_workbooks.setPlainText("\n".join(self._settings.get("excluded_workbook_paths", [])))
        self.start_with_windows.setChecked(bool(self._settings.get("start_with_windows", False)))
        self._update_privacy_preview()
        self._update_working_preview()
        self._update_summary()

    def _collect_current_step(self) -> None:
        self._settings["privacy_mode"] = self.privacy_mode.currentData()
        self._settings["theme_mode"] = self.theme_mode.currentData()
        self._settings["capture_window_title"] = self.capture_title.isChecked()
        self._settings["capture_excel_sheet"] = self.capture_sheet.isChecked()
        self._settings["working_hours"] = self._build_working_hours()
        self._settings["excluded_apps"] = _lines(self.excluded_apps.toPlainText())
        self._settings["excluded_domains"] = _lines(self.excluded_domains.toPlainText())
        self._settings["excluded_workbook_paths"] = _lines(self.excluded_workbooks.toPlainText())
        self._settings["start_with_windows"] = self.start_with_windows.isChecked()

    def _validate_step(self) -> bool:
        if self._step == 1:
            if not any(cb.isChecked() for cb in self.day_checks.values()):
                QMessageBox.warning(self, "Setup", "Select at least one working day.")
                return False
            if self.range1_start.time() >= self.range1_end.time():
                QMessageBox.warning(self, "Setup", "Range 1 start must be before end.")
                return False
            if self.use_second.isChecked() and self.range2_start.time() >= self.range2_end.time():
                QMessageBox.warning(self, "Setup", "Range 2 start must be before end.")
                return False
        return True

    def _build_working_hours(self) -> dict:
        ranges = [{"start": self.range1_start.time().toString("HH:mm"), "end": self.range1_end.time().toString("HH:mm")}]
        if self.use_second.isChecked():
            ranges.append({"start": self.range2_start.time().toString("HH:mm"), "end": self.range2_end.time().toString("HH:mm")})
        return {str(d): list(ranges) for d, cb in self.day_checks.items() if cb.isChecked()}

    def _update_privacy_preview(self) -> None:
        mode = self.privacy_mode.currentData() or PrivacyMode.DOMAIN_ONLY.value
        if mode == PrivacyMode.FULL.value:
            text = "Stores full URL/title/context locally."
        elif mode == PrivacyMode.HASHED.value:
            text = "Stores only irreversible hashes for text fields."
        else:
            text = "Stores domain only and redacts title/context text."
        self.preview.setText(text)

    def _update_working_preview(self) -> None:
        days = [name for i, name in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) if self.day_checks[i].isChecked()]
        if not days:
            self.working_preview.setText("No days selected.")
            return
        window = f"{self.range1_start.time().toString('HH:mm')}-{self.range1_end.time().toString('HH:mm')}"
        if self.use_second.isChecked():
            window += f", {self.range2_start.time().toString('HH:mm')}-{self.range2_end.time().toString('HH:mm')}"
        self.working_preview.setText(f"Working time preview: {', '.join(days)} | {window}")

    def _update_summary(self) -> None:
        exclusions = len(_lines(self.excluded_apps.toPlainText())) + len(_lines(self.excluded_domains.toPlainText()))
        self.summary.setText(
            f"Privacy: {self.privacy_mode.currentText()} | Theme: {self.theme_mode.currentText()} | "
            f"Excluded entries: {exclusions} | Start with Windows: {'Yes' if self.start_with_windows.isChecked() else 'No'}"
        )


def _lines(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if x.strip()]


def _parse_time(value: str) -> QTime:
    t = QTime.fromString(value, "HH:mm")
    if not t.isValid():
        return QTime(9, 0)
    return t
