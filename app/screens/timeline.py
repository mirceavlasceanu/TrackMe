from __future__ import annotations

from datetime import date, datetime, time, timedelta

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.working_hours import WorkingHoursConfig, parse_working_hours
from utils.time_format import format_hms


class TimelineScreen(QWidget):
    override_requested = Signal(str, str)
    add_rule_requested = Signal(str, str)
    ignore_app_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.mode = QComboBox()
        self.mode.addItems(["Single day", "Date interval", "All"])

        self.day_picker = QDateEdit()
        self.day_picker.setDate(QDate.currentDate())
        self.day_picker.setCalendarPopup(True)

        self.from_picker = QDateEdit()
        self.from_picker.setDate(QDate.currentDate().addDays(-7))
        self.from_picker.setCalendarPopup(True)

        self.to_picker = QDateEdit()
        self.to_picker.setDate(QDate.currentDate())
        self.to_picker.setCalendarPopup(True)

        self.filter_idle = QCheckBox("Show Idle")
        self.filter_idle.setChecked(True)
        self.filter_rdp = QCheckBox("Show RDP")
        self.filter_rdp.setChecked(True)
        self.refresh_button = QPushButton("Refresh")
        self.quick_range = QComboBox()
        self.quick_range.addItems(["Custom Range", "Today", "Last 7 days", "This month"])

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["App", "Category", "Active", "Idle", "RDP", "Sessions", "Working %", "Overtime %"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Mode"))
        controls.addWidget(self.mode)
        controls.addWidget(QLabel("Day"))
        controls.addWidget(self.day_picker)
        controls.addWidget(QLabel("From"))
        controls.addWidget(self.from_picker)
        controls.addWidget(QLabel("To"))
        controls.addWidget(self.to_picker)
        controls.addWidget(self.filter_idle)
        controls.addWidget(self.filter_rdp)
        controls.addWidget(self.quick_range)
        controls.addWidget(self.refresh_button)
        controls.addStretch(1)

        controls_widget = QWidget()
        controls_layout = QVBoxLayout(controls_widget)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.addLayout(controls)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(controls_widget)
        self.splitter.addWidget(self.table)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)

        root = QVBoxLayout(self)
        root.addWidget(self.splitter)

        self.mode.currentTextChanged.connect(self._on_mode_changed)
        self.quick_range.currentTextChanged.connect(self._apply_quick_range)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self._on_mode_changed(self.mode.currentText())

    def selected_range(self) -> tuple[date | None, date | None, str]:
        mode = self.mode.currentText()
        if mode == "All":
            return None, None, "All"
        if mode == "Date interval":
            start = _qdate_to_date(self.from_picker.date())
            end = _qdate_to_date(self.to_picker.date())
            if end < start:
                start, end = end, start
            return start, end, f"{start.isoformat()} -> {end.isoformat()}"
        day = _qdate_to_date(self.day_picker.date())
        return day, day, day.isoformat()

    def set_rows(self, rows: list[dict], working_hours_raw: dict) -> None:
        self._set_app_totals(rows, working_hours_raw)

    def _set_app_totals(self, rows: list[dict], working_hours_raw: dict) -> None:
        totals: dict[str, dict] = {}
        self.table.setRowCount(0)
        show_idle = self.filter_idle.isChecked()
        show_rdp = self.filter_rdp.isChecked()

        working_cfg = parse_working_hours(working_hours_raw)
        for row in rows:
            if not show_idle and row.get("is_idle"):
                continue
            if not show_rdp and row.get("is_remote_desktop"):
                continue

            app = row.get("app_name") or "Unknown"
            item = totals.setdefault(
                app,
                {
                    "active_seconds": 0.0,
                    "idle_seconds": 0.0,
                    "sessions": 0,
                    "rdp": False,
                    "category_seconds": {},
                    "working_seconds": 0.0,
                    "overtime_seconds": 0.0,
                },
            )

            secs = _interval_seconds(row["start_time"], row["end_time"])
            if row.get("is_idle"):
                item["idle_seconds"] += secs
            else:
                item["active_seconds"] += secs
            item["sessions"] += 1
            item["rdp"] = item["rdp"] or bool(row.get("is_remote_desktop"))

            category = row.get("category") or "Unknown"
            item["category_seconds"][category] = item["category_seconds"].get(category, 0.0) + secs

            if not row.get("is_idle"):
                start = datetime.fromisoformat(row["start_time"])
                end = datetime.fromisoformat(row["end_time"])
                working_secs, overtime_secs = _split_work_overtime(start, end, working_cfg)
                item["working_seconds"] += working_secs
                item["overtime_seconds"] += overtime_secs

        ranked = sorted(totals.items(), key=lambda x: x[1]["active_seconds"] + x[1]["idle_seconds"], reverse=True)
        for app, data in ranked:
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            dominant_category = max(data["category_seconds"].items(), key=lambda x: x[1])[0] if data["category_seconds"] else "Unknown"

            non_idle_total = data["working_seconds"] + data["overtime_seconds"]
            if non_idle_total > 0:
                work_text = f"{(data['working_seconds'] / non_idle_total) * 100.0:.1f}%"
                overtime_text = f"{(data['overtime_seconds'] / non_idle_total) * 100.0:.1f}%"
            else:
                work_text = "-"
                overtime_text = "-"

            self.table.setItem(idx, 0, QTableWidgetItem(app))
            self.table.setItem(idx, 1, QTableWidgetItem(dominant_category))
            self.table.setItem(idx, 2, QTableWidgetItem(format_hms(data["active_seconds"])))
            self.table.setItem(idx, 3, QTableWidgetItem(format_hms(data["idle_seconds"])))
            self.table.setItem(idx, 4, QTableWidgetItem("Yes" if data["rdp"] else "No"))
            self.table.setItem(idx, 5, QTableWidgetItem(str(data["sessions"])))
            self.table.setItem(idx, 6, QTableWidgetItem(work_text))
            self.table.setItem(idx, 7, QTableWidgetItem(overtime_text))

    def _on_mode_changed(self, mode: str) -> None:
        is_single = mode == "Single day"
        is_range = mode == "Date interval"
        self.day_picker.setEnabled(is_single)
        self.from_picker.setEnabled(is_range)
        self.to_picker.setEnabled(is_range)

    def _apply_quick_range(self, name: str) -> None:
        today = _qdate_to_date(QDate.currentDate())
        if name == "Today":
            self.mode.setCurrentText("Single day")
            self.day_picker.setDate(QDate(today.year, today.month, today.day))
        elif name == "Last 7 days":
            start = date.fromordinal(today.toordinal() - 6)
            self.mode.setCurrentText("Date interval")
            self.from_picker.setDate(QDate(start.year, start.month, start.day))
            self.to_picker.setDate(QDate(today.year, today.month, today.day))
        elif name == "This month":
            start = date(today.year, today.month, 1)
            self.mode.setCurrentText("Date interval")
            self.from_picker.setDate(QDate(start.year, start.month, start.day))
            self.to_picker.setDate(QDate(today.year, today.month, today.day))

    def _show_context_menu(self, pos) -> None:
        app_name = self._selected_app_name()
        if not app_name:
            return
        menu = QMenu(self.table)
        a_override = menu.addAction("Set category (selected)")
        a_rule = menu.addAction("Create rule from app")
        a_ignore = menu.addAction("Ignore app")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        selected_category = self._selected_category_name() or "Neutral"
        if chosen == a_override:
            self.override_requested.emit(app_name, selected_category)
        elif chosen == a_rule:
            self.add_rule_requested.emit(app_name, selected_category)
        elif chosen == a_ignore:
            self.ignore_app_requested.emit(app_name)

    def _selected_app_name(self) -> str:
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return ""
        row = indexes[0].row()
        app_item = self.table.item(row, 0)
        if not app_item:
            return ""
        return app_item.text().strip()

    def _selected_category_name(self) -> str:
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return ""
        row = indexes[0].row()
        cat_item = self.table.item(row, 1)
        if not cat_item:
            return ""
        return cat_item.text().strip()



def _qdate_to_date(value: QDate) -> date:
    return date(value.year(), value.month(), value.day())


def _interval_seconds(start_iso: str, end_iso: str) -> float:
    start = datetime.fromisoformat(start_iso)
    end = datetime.fromisoformat(end_iso)
    return max(0.0, (end - start).total_seconds())


def _split_work_overtime(start: datetime, end: datetime, cfg: WorkingHoursConfig) -> tuple[float, float]:
    total = max(0.0, (end - start).total_seconds())
    if total <= 0:
        return 0.0, 0.0
    if not cfg:
        return 0.0, total

    working = 0.0
    cursor = start
    while cursor < end:
        day_start = datetime.combine(cursor.date(), time.min).replace(tzinfo=cursor.tzinfo)
        next_day = day_start + timedelta(days=1)
        segment_end = min(end, next_day)
        day_windows = cfg.get(cursor.weekday(), [])
        for window in day_windows:
            win_start = datetime.combine(cursor.date(), window.start).replace(tzinfo=cursor.tzinfo)
            win_end = datetime.combine(cursor.date(), window.end).replace(tzinfo=cursor.tzinfo)
            overlap_start = max(cursor, win_start)
            overlap_end = min(segment_end, win_end)
            if overlap_end > overlap_start:
                working += (overlap_end - overlap_start).total_seconds()
        cursor = segment_end
    working = min(total, max(0.0, working))
    return working, max(0.0, total - working)
