from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.time_breakdown import work_overtime_stats
from core.working_hours import parse_working_hours
from utils.time_format import format_hms


class TimelineScreen(QWidget):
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

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["App", "Category", "Active", "Idle", "RDP", "Sessions", "Working %", "Overtime %"]
        )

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
        controls.addWidget(self.refresh_button)
        controls.addStretch(1)

        root = QVBoxLayout(self)
        root.addLayout(controls)
        root.addWidget(self.table)

        self.mode.currentTextChanged.connect(self._on_mode_changed)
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
                from core.working_hours import is_within_working_hours

                if is_within_working_hours(start, working_cfg):
                    item["working_seconds"] += secs
                else:
                    item["overtime_seconds"] += secs

        ranked = sorted(totals.items(), key=lambda x: x[1]["active_seconds"] + x[1]["idle_seconds"], reverse=True)
        for app, data in ranked:
            idx = self.table.rowCount()
            self.table.insertRow(idx)
            dominant_category = max(data["category_seconds"].items(), key=lambda x: x[1])[0] if data["category_seconds"] else "Unknown"

            non_idle_total = max(1e-9, data["working_seconds"] + data["overtime_seconds"])
            work_pct = (data["working_seconds"] / non_idle_total) * 100.0
            overtime_pct = (data["overtime_seconds"] / non_idle_total) * 100.0

            self.table.setItem(idx, 0, QTableWidgetItem(app))
            self.table.setItem(idx, 1, QTableWidgetItem(dominant_category))
            self.table.setItem(idx, 2, QTableWidgetItem(format_hms(data["active_seconds"])))
            self.table.setItem(idx, 3, QTableWidgetItem(format_hms(data["idle_seconds"])))
            self.table.setItem(idx, 4, QTableWidgetItem("Yes" if data["rdp"] else "No"))
            self.table.setItem(idx, 5, QTableWidgetItem(str(data["sessions"])))
            self.table.setItem(idx, 6, QTableWidgetItem(f"{work_pct:.1f}%"))
            self.table.setItem(idx, 7, QTableWidgetItem(f"{overtime_pct:.1f}%"))

    def _on_mode_changed(self, mode: str) -> None:
        is_single = mode == "Single day"
        is_range = mode == "Date interval"
        self.day_picker.setEnabled(is_single)
        self.from_picker.setEnabled(is_range)
        self.to_picker.setEnabled(is_range)



def _qdate_to_date(value: QDate) -> date:
    return date(value.year(), value.month(), value.day())


def _interval_seconds(start_iso: str, end_iso: str) -> float:
    start = datetime.fromisoformat(start_iso)
    end = datetime.fromisoformat(end_iso)
    return max(0.0, (end - start).total_seconds())
