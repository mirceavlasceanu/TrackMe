from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from app.screens.data import DataScreen
from app.screens.reset import ResetScreen


class AdvancedScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.data = DataScreen()
        self.reset = ResetScreen()

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Data Import"))
        root.addWidget(self.data)
        root.addWidget(QLabel("Danger Zone"))
        root.addWidget(self.reset)
        root.addStretch(1)
