from __future__ import annotations


def modern_stylesheet(mode: str) -> str:
    dark = mode == "dark"
    if dark:
        bg = "#0f1319"
        panel = "#161b23"
        panel_alt = "#1b2230"
        text = "#ffffff"
        muted = "#ffffff"
        border = "#2b3444"
        accent = "#3f89ff"
        danger = "#d55a5a"
    else:
        bg = "#f3f5f9"
        panel = "#ffffff"
        panel_alt = "#f8faff"
        text = "#132033"
        muted = "#61738d"
        border = "#d8e0eb"
        accent = "#2e79ee"
        danger = "#d04f4f"

    return f"""
QWidget {{
    background: {bg};
    color: {text};
    font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
    font-size: 12px;
}}
QMainWindow, QScrollArea {{
    background: {bg};
}}
QWidget:disabled {{
    color: {text};
}}
QGroupBox {{
    background: {panel};
    border: 1px solid {border};
    border-radius: 12px;
    margin-top: 14px;
    padding: 10px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}
QFrame {{
    color: {border};
}}
QLabel {{
    background: transparent;
}}
QLabel#HeaderTitle {{
    font-size: 22px;
    font-weight: 700;
}}
QLabel#HeaderSubtitle {{
    color: {muted};
    font-size: 12px;
}}
QLabel#KpiValue {{
    color: {text};
}}
QLabel#StatusChip {{
    background: {panel_alt};
    border: 1px solid {border};
    border-radius: 10px;
    padding: 5px 10px;
    font-weight: 600;
    min-width: 72px;
}}
QLabel#StatusChip[running="true"] {{
    border-color: {accent};
    color: {text};
}}
QPushButton, QToolButton {{
    background: {panel_alt};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 600;
}}
QPushButton:hover, QToolButton:hover {{
    border-color: {accent};
}}
QPushButton:pressed, QToolButton:pressed {{
    background: {accent};
    color: white;
}}
QPushButton:disabled, QToolButton:disabled {{
    color: {muted};
}}
QListWidget#SideNav {{
    background: {panel};
    border: 1px solid {border};
    border-radius: 12px;
    padding: 6px;
    outline: none;
}}
QListWidget#SideNav::item {{
    border-radius: 8px;
    padding: 8px 10px;
    margin: 2px;
}}
QListWidget#SideNav::item:selected {{
    background: {accent};
    color: white;
    font-weight: 700;
}}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit, QTableWidget {{
    background: {panel};
    color: {text};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 4px 6px;
    selection-background-color: {accent};
}}
QTableWidget {{
    gridline-color: {border};
    alternate-background-color: {panel_alt};
}}
QTableWidget::item {{
    color: {text};
}}
QAbstractItemView {{
    background: {panel};
    color: {text};
    selection-background-color: {accent};
}}
QAbstractItemView::item {{
    color: {text};
}}
QComboBox QAbstractItemView {{
    background: {panel};
    color: {text};
    border: 1px solid {border};
}}
QComboBox {{
    color: {text};
}}
QComboBox:editable {{
    color: {text};
}}
QComboBox::item {{
    color: {text};
}}
QLineEdit::placeholder, QTextEdit::placeholder, QPlainTextEdit::placeholder {{
    color: {text};
}}
QTableWidget QComboBox {{
    background: {panel_alt};
    color: {text};
    border: 1px solid {border};
}}
QListWidget, QListView, QTreeView {{
    color: {text};
}}
QListWidget::item, QListView::item, QTreeView::item {{
    color: {text};
}}
QHeaderView::section {{
    background: {panel_alt};
    color: {text};
    border: none;
    border-bottom: 1px solid {border};
    padding: 6px;
    font-weight: 700;
}}
QCheckBox, QRadioButton {{
    color: {text};
    spacing: 6px;
}}
QCalendarWidget QWidget {{
    background: {panel};
    color: {text};
}}
QCalendarWidget QAbstractItemView:enabled {{
    color: {text};
    background: {panel};
    selection-background-color: {accent};
}}
QProgressBar {{
    background: {panel};
    border: 1px solid {border};
    border-radius: 6px;
    text-align: center;
    color: {text};
    font-weight: 700;
}}
QMenu {{
    background: {panel};
    color: {text};
    border: 1px solid {border};
}}
QMenu::item:selected {{
    background: {accent};
    color: white;
}}
QStatusBar {{
    color: {text};
}}
QToolTip {{
    color: {text};
    background: {panel};
    border: 1px solid {border};
}}
"""
