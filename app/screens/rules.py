from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.models import Rule
from core.rules import export_rules_any, import_rules_any, merge_rules

_FIELD_OPTIONS = ["app", "process", "domain", "workbook", "title", "url", "exe_path"]
_MATCH_OPTIONS = ["contains", "equals", "starts_with", "ends_with"]
_CATEGORY_OPTIONS = [
    "Focus Work",
    "Other Work",
    "Neutral",
    "Personal",
    "Distracting",
]


class RulesScreen(QWidget):
    rules_changed = Signal()

    def __init__(self):
        super().__init__()
        self._loading = False
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Enabled", "Priority", "Field", "Match", "Pattern", "Category"])
        self.table.setAlternatingRowColors(True)

        self.btn_add = QPushButton("Add")
        self.btn_delete = QPushButton("Delete Selected")
        self.btn_save = QPushButton("Save Rules")
        self.btn_import = QPushButton("Import Rules")
        self.btn_export = QPushButton("Export Rules")

        self.filter_field = QComboBox()
        self.filter_field.addItems(["All"] + _FIELD_OPTIONS)
        self.filter_category = QComboBox()
        self.filter_category.addItems(["All"] + _CATEGORY_OPTIONS)
        self.filter_text = QLineEdit()
        self.filter_text.setPlaceholderText("Filter pattern contains...")

        self.candidate_table = QTableWidget(0, 4)
        self.candidate_table.setHorizontalHeaderLabels(["Field", "Match", "Pattern", "Suggested Category"])
        self.btn_approve_selected = QPushButton("Approve Selected Candidates")
        self.btn_approve_all = QPushButton("Approve All Candidates")
        self.btn_dismiss_selected = QPushButton("Dismiss Selected Candidates")
        self.candidate_status = QLabel("Candidate queue: 0")

        actions = QHBoxLayout()
        actions.addWidget(self.btn_add)
        actions.addWidget(self.btn_delete)
        actions.addWidget(self.btn_save)
        actions.addWidget(self.btn_import)
        actions.addWidget(self.btn_export)
        actions.addStretch(1)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Field"))
        filters.addWidget(self.filter_field)
        filters.addWidget(QLabel("Category"))
        filters.addWidget(self.filter_category)
        filters.addWidget(self.filter_text)

        controls = QWidget()
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.addLayout(actions)
        controls_layout.addLayout(filters)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(controls)
        self.splitter.addWidget(self.table)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)

        root = QVBoxLayout(self)
        root.addWidget(self.splitter)

        self.btn_add.clicked.connect(self.add_row)
        self.filter_field.currentTextChanged.connect(self.apply_filters)
        self.filter_category.currentTextChanged.connect(self.apply_filters)
        self.filter_text.textChanged.connect(self.apply_filters)
        self.btn_dismiss_selected.clicked.connect(self.dismiss_selected_candidates)
        self.table.itemChanged.connect(self._on_table_item_changed)

    def set_rules(self, rules: list[Rule]) -> None:
        self._loading = True
        self.table.setRowCount(0)
        for rule in rules:
            self._append_rule(rule)
        self.apply_filters()
        self._loading = False

    def read_rules(self) -> list[Rule]:
        out: list[Rule] = []
        for r in range(self.table.rowCount()):
            enabled = self.table.item(r, 0).text().strip().lower() == "true"
            priority_item = self.table.item(r, 1)
            priority = int(priority_item.text())
            rid = priority_item.data(Qt.ItemDataRole.UserRole)
            field = self.table.item(r, 2).text()
            match_type = self.table.item(r, 3).text()
            pattern = self.table.item(r, 4).text()
            category = self._category_value(r)
            out.append(
                Rule(
                    id=int(rid) if rid is not None else None,
                    enabled=enabled,
                    priority=priority,
                    field=field,
                    pattern=pattern,
                    category=category,
                    match_type=match_type,
                )
            )
        return sorted(out, key=lambda x: x.priority)

    def add_row(self) -> None:
        self._append_rule(Rule(id=None, enabled=True, priority=self.table.rowCount(), field="app", pattern="", category="Neutral"))
        self.apply_filters()

    def delete_selected(self) -> list[int]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        deleted_ids: list[int] = []
        for r in rows:
            priority_item = self.table.item(r, 1)
            rid = priority_item.data(Qt.ItemDataRole.UserRole) if priority_item else None
            if rid is not None:
                deleted_ids.append(int(rid))
            self.table.removeRow(r)
        return deleted_ids

    def add_candidate(self, candidate: dict) -> None:
        key = (candidate.get("field"), candidate.get("match_type", "equals"), candidate.get("pattern"))
        for r in range(self.candidate_table.rowCount()):
            existing = (
                self.candidate_table.item(r, 0).text(),
                self.candidate_table.item(r, 1).text(),
                self.candidate_table.item(r, 2).text(),
            )
            if key == existing:
                return

        idx = self.candidate_table.rowCount()
        self.candidate_table.insertRow(idx)
        self.candidate_table.setItem(idx, 0, QTableWidgetItem(str(candidate.get("field", ""))))
        self.candidate_table.setItem(idx, 1, QTableWidgetItem(str(candidate.get("match_type", "equals"))))
        self.candidate_table.setItem(idx, 2, QTableWidgetItem(str(candidate.get("pattern", ""))))
        self.candidate_table.setItem(idx, 3, QTableWidgetItem(str(candidate.get("category", "Neutral"))))
        self._update_candidate_status()

    def take_selected_candidates(self) -> list[dict]:
        rows = sorted({i.row() for i in self.candidate_table.selectedIndexes()}, reverse=True)
        return self._take_candidate_rows(rows)

    def take_all_candidates(self) -> list[dict]:
        rows = list(reversed(range(self.candidate_table.rowCount())))
        return self._take_candidate_rows(rows)

    def dismiss_selected_candidates(self) -> None:
        rows = sorted({i.row() for i in self.candidate_table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.candidate_table.removeRow(row)
        self._update_candidate_status()

    def _take_candidate_rows(self, rows: list[int]) -> list[dict]:
        out: list[dict] = []
        for row in rows:
            out.append(
                {
                    "field": self.candidate_table.item(row, 0).text(),
                    "match_type": self.candidate_table.item(row, 1).text(),
                    "pattern": self.candidate_table.item(row, 2).text(),
                    "category": self.candidate_table.item(row, 3).text(),
                }
            )
            self.candidate_table.removeRow(row)
        self._update_candidate_status()
        return out

    def _append_rule(self, rule: Rule) -> None:
        idx = self.table.rowCount()
        self.table.insertRow(idx)
        values = [str(rule.enabled), str(rule.priority), rule.field, rule.match_type, rule.pattern]
        for col, val in enumerate(values):
            item = QTableWidgetItem(val)
            if col == 1 and rule.id is not None:
                item.setData(Qt.ItemDataRole.UserRole, int(rule.id))
            self.table.setItem(idx, col, item)
        combo = QComboBox()
        combo.addItems(_CATEGORY_OPTIONS)
        ci = combo.findText(rule.category)
        combo.setCurrentIndex(ci if ci >= 0 else combo.findText("Neutral"))
        combo.currentTextChanged.connect(self._on_category_changed)
        self.table.setCellWidget(idx, 5, combo)

    def apply_filters(self) -> None:
        field_filter = self.filter_field.currentText()
        category_filter = self.filter_category.currentText()
        pattern_filter = self.filter_text.text().strip().lower()

        for r in range(self.table.rowCount()):
            field = (self.table.item(r, 2).text() if self.table.item(r, 2) else "")
            category = self._category_value(r)
            pattern = (self.table.item(r, 4).text() if self.table.item(r, 4) else "")

            visible = True
            if field_filter != "All" and field != field_filter:
                visible = False
            if category_filter != "All" and category != category_filter:
                visible = False
            if pattern_filter and pattern_filter not in pattern.lower():
                visible = False
            self.table.setRowHidden(r, not visible)

    def bind_io(self, get_rules_cb, set_rules_cb) -> None:
        def do_export():
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Export Rules",
                "rules.json",
                "Rules Files (*.json *.csv);;JSON Files (*.json);;CSV Files (*.csv)",
            )
            if not path:
                return
            export_rules_any(Path(path), self.read_rules())

        def do_import():
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Import Rules",
                "",
                "Rules Files (*.json *.csv);;JSON Files (*.json);;CSV Files (*.csv)",
            )
            if not path:
                return
            try:
                imported = import_rules_any(Path(path))
                merged = merge_rules(get_rules_cb(), imported)
                set_rules_cb(merged)
            except Exception as exc:
                QMessageBox.warning(self, "Import failed", str(exc))

        self.btn_export.clicked.connect(do_export)
        self.btn_import.clicked.connect(do_import)

    def _update_candidate_status(self) -> None:
        self.candidate_status.setText(f"Candidate queue: {self.candidate_table.rowCount()}")

    def _category_value(self, row: int) -> str:
        widget = self.table.cellWidget(row, 5)
        if isinstance(widget, QComboBox):
            return widget.currentText()
        item = self.table.item(row, 5)
        return item.text() if item else "Neutral"

    def _on_table_item_changed(self, _item: QTableWidgetItem) -> None:
        self._emit_rules_changed()

    def _on_category_changed(self, _value: str) -> None:
        self._emit_rules_changed()

    def _emit_rules_changed(self) -> None:
        if self._loading:
            return
        self.rules_changed.emit()
