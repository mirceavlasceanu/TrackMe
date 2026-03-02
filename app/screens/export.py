from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDateEdit, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ExportScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.date_picker = QDateEdit()
        self.date_picker.setDate(QDate.currentDate())
        self.date_picker.setCalendarPopup(True)
        self.csv_button = QPushButton("Export CSV")
        self.json_button = QPushButton("Export JSON")
        self.status = QLabel("-")

        row = QHBoxLayout()
        row.addWidget(self.date_picker)
        row.addWidget(self.csv_button)
        row.addWidget(self.json_button)
        row.addStretch(1)

        root = QVBoxLayout(self)
        root.addLayout(row)
        root.addWidget(self.status)
        root.addStretch(1)

    def selected_date(self) -> date:
        d = self.date_picker.date()
        return date(d.year(), d.month(), d.day())
