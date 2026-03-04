from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSplitter, QVBoxLayout, QWidget

from app.screens.data import DataScreen
from app.screens.reset import ResetScreen


class AdvancedScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.data = DataScreen()
        self.reset = ResetScreen()

        data_wrap = QWidget()
        data_layout = QVBoxLayout(data_wrap)
        data_layout.setContentsMargins(0, 0, 0, 0)
        data_layout.addWidget(QLabel("Data Import"))
        data_layout.addWidget(self.data)

        reset_wrap = QWidget()
        reset_layout = QVBoxLayout(reset_wrap)
        reset_layout.setContentsMargins(0, 0, 0, 0)
        reset_layout.addWidget(QLabel("Danger Zone"))
        reset_layout.addWidget(self.reset)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(data_wrap)
        self.splitter.addWidget(reset_wrap)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)

        root = QVBoxLayout(self)
        root.addWidget(self.splitter)
