from __future__ import annotations

from datetime import date

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import QDateEdit, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ResetScreen(QWidget):
    delete_day_requested = Signal(object)
    delete_all_requested = Signal()

    def __init__(self):
        super().__init__()

        warning = QLabel("WARNING: Deleting tracked entries is permanent and cannot be undone.")
        warning.setStyleSheet("color: #d9534f; font-weight: 600;")

        self.day_picker = QDateEdit(QDate.currentDate())
        self.day_picker.setCalendarPopup(True)
        self.delete_day_btn = QPushButton("Delete Selected Day")
        self.delete_day_btn.setStyleSheet("color: white; background: #c0392b;")

        self.delete_all_btn = QPushButton("Delete ALL Entries")
        self.delete_all_btn.setStyleSheet("color: white; background: #8e0000; font-weight: 700;")

        row = QHBoxLayout()
        row.addWidget(QLabel("Day"))
        row.addWidget(self.day_picker)
        row.addWidget(self.delete_day_btn)
        row.addStretch(1)

        root = QVBoxLayout(self)
        root.addWidget(warning)
        root.addLayout(row)
        root.addWidget(self.delete_all_btn)
        root.addStretch(1)

        self.delete_day_btn.clicked.connect(self._on_delete_day)
        self.delete_all_btn.clicked.connect(self.delete_all_requested.emit)

    def _on_delete_day(self) -> None:
        d = self.day_picker.date()
        self.delete_day_requested.emit(date(d.year(), d.month(), d.day()))
