from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class DataScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.chrome_check = QCheckBox("Chrome")
        self.edge_check = QCheckBox("Edge")
        self.firefox_check = QCheckBox("Firefox")
        self.chrome_check.setChecked(True)
        self.edge_check.setChecked(True)
        self.firefox_check.setChecked(True)

        self.import_domains_button = QPushButton("Populate Rules from Browser History")
        self.status = QLabel("-")

        group = QGroupBox("Rules Data Import")
        box = QVBoxLayout(group)
        box.addWidget(QLabel("Read visited domains from selected browsers and add/update domain rules."))
        browsers = QHBoxLayout()
        browsers.addWidget(self.chrome_check)
        browsers.addWidget(self.edge_check)
        browsers.addWidget(self.firefox_check)
        browsers.addStretch(1)
        box.addLayout(browsers)
        box.addWidget(self.import_domains_button)
        box.addWidget(self.status)

        root = QVBoxLayout(self)
        root.addWidget(group)
        root.addStretch(1)

    def selected_browsers(self) -> dict[str, bool]:
        return {
            "chrome": self.chrome_check.isChecked(),
            "edge": self.edge_check.isChecked(),
            "firefox": self.firefox_check.isChecked(),
        }

    def set_busy(self, busy: bool) -> None:
        self.import_domains_button.setEnabled(not busy)
        self.chrome_check.setEnabled(not busy)
        self.edge_check.setEnabled(not busy)
        self.firefox_check.setEnabled(not busy)
