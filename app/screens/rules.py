from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.models import ActivityContext, Rule
from core.rules import RuleEngine, export_rules_any, import_rules_any, merge_rules

_FIELD_OPTIONS = ["app", "process", "domain", "workbook", "title", "url", "exe_path"]
_MATCH_OPTIONS = ["contains", "equals", "starts_with", "ends_with"]
_CATEGORY_OPTIONS = [
    "Work",
    "Communication",
    "Learning",
    "Meetings",
    "Admin",
    "Entertainment",
    "Social",
    "Utilities",
    "Remote Desktop",
    "Unknown",
]


class RulesScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Enabled", "Priority", "Field", "Match", "Pattern", "Category"])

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

        self.test_input = QLineEdit()
        self.test_input.setPlaceholderText("Rule test value")
        self.test_field = QComboBox()
        self.test_field.addItems(_FIELD_OPTIONS)
        self.btn_test = QPushButton("Test Rules")
        self.test_out = QLabel("-")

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

        candidate_actions = QHBoxLayout()
        candidate_actions.addWidget(self.btn_approve_selected)
        candidate_actions.addWidget(self.btn_approve_all)
        candidate_actions.addWidget(self.btn_dismiss_selected)
        candidate_actions.addStretch(1)

        test = QHBoxLayout()
        test.addWidget(self.test_field)
        test.addWidget(self.test_input)
        test.addWidget(self.btn_test)

        root = QVBoxLayout(self)
        root.addLayout(actions)
        root.addLayout(filters)
        root.addWidget(self.table)
        root.addWidget(QLabel("Rule Candidate Queue"))
        root.addWidget(self.candidate_table)
        root.addLayout(candidate_actions)
        root.addWidget(self.candidate_status)
        root.addLayout(test)
        root.addWidget(self.test_out)

        self.btn_add.clicked.connect(self.add_row)
        self.filter_field.currentTextChanged.connect(self.apply_filters)
        self.filter_category.currentTextChanged.connect(self.apply_filters)
        self.filter_text.textChanged.connect(self.apply_filters)
        self.btn_dismiss_selected.clicked.connect(self.dismiss_selected_candidates)

    def set_rules(self, rules: list[Rule]) -> None:
        self.table.setRowCount(0)
        for rule in rules:
            self._append_rule(rule)
        self.apply_filters()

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
            category = self.table.item(r, 5).text()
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
        self._append_rule(Rule(id=None, enabled=True, priority=self.table.rowCount(), field="app", pattern="", category="Unknown"))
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
        self.candidate_table.setItem(idx, 3, QTableWidgetItem(str(candidate.get("category", "Unknown"))))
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
        values = [str(rule.enabled), str(rule.priority), rule.field, rule.match_type, rule.pattern, rule.category]
        for col, val in enumerate(values):
            item = QTableWidgetItem(val)
            if col == 1 and rule.id is not None:
                item.setData(Qt.ItemDataRole.UserRole, int(rule.id))
            self.table.setItem(idx, col, item)

    def apply_filters(self) -> None:
        field_filter = self.filter_field.currentText()
        category_filter = self.filter_category.currentText()
        pattern_filter = self.filter_text.text().strip().lower()

        for r in range(self.table.rowCount()):
            field = (self.table.item(r, 2).text() if self.table.item(r, 2) else "")
            category = (self.table.item(r, 5).text() if self.table.item(r, 5) else "")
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

        def run_test():
            field = self.test_field.currentText()
            value = self.test_input.text()
            now = __import__("datetime").datetime.now().astimezone()
            ctx = ActivityContext(
                timestamp=now,
                process_name=value if field == "process" else "",
                app_name=value if field == "app" else "",
                exe_path=value if field == "exe_path" else None,
                window_title=value if field == "title" else None,
                excel_workbook_path=value if field == "workbook" else None,
                url=value if field == "url" else None,
                domain=value if field == "domain" else None,
            )
            engine = RuleEngine(get_rules_cb())
            cat, src = engine.categorize(ctx)
            self.test_out.setText(f"Matched category: {cat} ({src})")

        self.btn_test.clicked.connect(run_test)

    def _update_candidate_status(self) -> None:
        self.candidate_status.setText(f"Candidate queue: {self.candidate_table.rowCount()}")
