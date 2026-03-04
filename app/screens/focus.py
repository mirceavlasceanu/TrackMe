from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.focus_insights import focus_by_day, focus_by_hour
from core.working_hours import parse_working_hours


class FocusScreen(QWidget):
    refresh_requested = Signal()

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []
        self.working_hours_raw: dict = {}
        self.focus_weights: dict = {}
        self.selected_day: str | None = None

        self.mode = QComboBox()
        self.mode.addItems(["Single day", "Date interval", "Last 30 days", "Last 90 days"])
        self.day_picker = QDateEdit(QDate.currentDate())
        self.day_picker.setCalendarPopup(True)
        self.from_picker = QDateEdit(QDate.currentDate().addDays(-7))
        self.from_picker.setCalendarPopup(True)
        self.to_picker = QDateEdit(QDate.currentDate())
        self.to_picker.setCalendarPopup(True)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Highest score first", "Lowest score first"])
        self.refresh_button = QPushButton("Refresh")

        self.day_table = QTableWidget(0, 6)
        self.day_table.setHorizontalHeaderLabels(["Day", "Score", "Idle Pen", "Switch Pen", "Distract Pen", "Bonus"])
        self.day_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.day_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.hour_label = QLabel("Select a day to view hourly focus")
        self.hour_table = QTableWidget(0, 6)
        self.hour_table.setHorizontalHeaderLabels(["Hour", "Score", "Idle Pen", "Switch Pen", "Distract Pen", "Bonus"])
        self.hour_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.hour_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        range_row = QHBoxLayout()
        range_row.addWidget(QLabel("Range"))
        range_row.addWidget(self.mode)
        range_row.addWidget(QLabel("Day"))
        range_row.addWidget(self.day_picker)
        range_row.addWidget(QLabel("From"))
        range_row.addWidget(self.from_picker)
        range_row.addWidget(QLabel("To"))
        range_row.addWidget(self.to_picker)
        range_row.addStretch(1)

        top = QHBoxLayout()
        top.addWidget(QLabel("Sort"))
        top.addWidget(self.sort_combo)
        top.addWidget(self.refresh_button)
        top.addStretch(1)

        split_left = QWidget()
        left = QVBoxLayout()
        left.addWidget(QLabel("Focus by Day"))
        left.addWidget(self.day_table)
        split_left.setLayout(left)

        split_right = QWidget()
        right = QVBoxLayout()
        right.addWidget(self.hour_label)
        right.addWidget(self.hour_table)
        split_right.setLayout(right)

        self.splitter = QSplitter()
        self.splitter.addWidget(split_left)
        self.splitter.addWidget(split_right)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)

        root = QVBoxLayout(self)
        root.addLayout(range_row)
        root.addLayout(top)
        root.addWidget(self.splitter, stretch=1)

        self.sort_combo.currentTextChanged.connect(self._render_days)
        self.mode.currentTextChanged.connect(self._on_mode_changed)
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.day_table.itemSelectionChanged.connect(self._on_day_selected)
        self._on_mode_changed(self.mode.currentText())

    def selected_range(self) -> tuple[date, date]:
        mode = self.mode.currentText()
        if mode == "Single day":
            d = self.day_picker.date()
            day = date(d.year(), d.month(), d.day())
            return day, day
        if mode == "Date interval":
            start = _qdate_to_date(self.from_picker.date())
            end = _qdate_to_date(self.to_picker.date())
            if end < start:
                start, end = end, start
            return start, end

        end = _qdate_to_date(QDate.currentDate())
        days = 30 if mode == "Last 30 days" else 90
        start = date.fromordinal(end.toordinal() - (days - 1))
        return start, end

    def set_data(self, rows: list[dict], working_hours_raw: dict, focus_weights: dict) -> None:
        self.rows = rows
        self.working_hours_raw = working_hours_raw or {}
        self.focus_weights = focus_weights or {}
        prev = self.selected_day
        self._render_days()
        if prev and self._select_day(prev):
            self.selected_day = prev
            self._render_hours_for_day(prev)

    def _render_days(self) -> None:
        self.day_table.setRowCount(0)
        cfg = parse_working_hours(self.working_hours_raw)
        by_day = focus_by_day(self.rows, cfg, self.focus_weights)
        descending = self.sort_combo.currentText() == "Highest score first"
        by_day = sorted(by_day, key=lambda x: x["score"], reverse=descending)

        for item in by_day:
            idx = self.day_table.rowCount()
            self.day_table.insertRow(idx)
            self.day_table.setItem(idx, 0, QTableWidgetItem(item["name"]))
            self.day_table.setItem(idx, 1, QTableWidgetItem(f"{item['score']:.1f}"))
            self.day_table.setItem(idx, 2, QTableWidgetItem(f"{item['idle_penalty']:.1f}"))
            self.day_table.setItem(idx, 3, QTableWidgetItem(f"{item['switching_penalty']:.1f}"))
            self.day_table.setItem(idx, 4, QTableWidgetItem(f"{item['distraction_penalty']:.1f}"))
            self.day_table.setItem(idx, 5, QTableWidgetItem(f"{item['bonus_total']:.1f}"))

        self.hour_table.setRowCount(0)
        self.hour_label.setText("Select a day to view hourly focus")

    def _on_day_selected(self) -> None:
        indexes = self.day_table.selectionModel().selectedRows()
        if not indexes:
            return
        day_value = self.day_table.item(indexes[0].row(), 0).text()
        self.selected_day = day_value
        self._render_hours_for_day(day_value)

    def _render_hours_for_day(self, day_value: str) -> None:
        self.hour_label.setText(f"Focus by Hour: {day_value}")

        cfg = parse_working_hours(self.working_hours_raw)
        hourly = focus_by_hour(self.rows, cfg, self.focus_weights)
        hourly = [h for h in hourly if h["name"].startswith(day_value)]

        self.hour_table.setRowCount(0)
        for item in hourly:
            idx = self.hour_table.rowCount()
            self.hour_table.insertRow(idx)
            hour_label = item.get("hour_label") or (item["name"].split(" ", 1)[1] if " " in item["name"] else item["name"])
            self.hour_table.setItem(idx, 0, QTableWidgetItem(hour_label))
            self.hour_table.setItem(idx, 1, QTableWidgetItem(f"{item['score']:.1f}"))
            self.hour_table.setItem(idx, 2, QTableWidgetItem(f"{item['idle_penalty']:.1f}"))
            self.hour_table.setItem(idx, 3, QTableWidgetItem(f"{item['switching_penalty']:.1f}"))
            self.hour_table.setItem(idx, 4, QTableWidgetItem(f"{item['distraction_penalty']:.1f}"))
            self.hour_table.setItem(idx, 5, QTableWidgetItem(f"{item['bonus_total']:.1f}"))

    def _select_day(self, day_value: str) -> bool:
        for r in range(self.day_table.rowCount()):
            item = self.day_table.item(r, 0)
            if item and item.text() == day_value:
                self.day_table.selectRow(r)
                return True
        return False

    def _on_mode_changed(self, mode: str) -> None:
        is_single = mode == "Single day"
        is_range = mode == "Date interval"
        self.day_picker.setEnabled(is_single)
        self.from_picker.setEnabled(is_range)
        self.to_picker.setEnabled(is_range)


def _qdate_to_date(value: QDate) -> date:
    return date(value.year(), value.month(), value.day())
