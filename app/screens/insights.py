from __future__ import annotations

from collections import defaultdict
from datetime import date

from PySide6.QtCharts import QBarCategoryAxis, QBarSeries, QBarSet, QChart, QChartView, QValueAxis
from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.entity_resolution import interval_seconds, resolve_entity
from core.time_breakdown import work_overtime_stats
from core.working_hours import parse_working_hours
from utils.time_format import format_hms


class InsightsScreen(QWidget):
    refresh_requested = Signal()

    def __init__(self):
        super().__init__()
        self.summary: dict = {}
        self.working_hours_raw: dict = {}
        self.focus_weights: dict = {}
        self.current_view = "categories"
        self.selected_main_name: str | None = None
        self.last_metric_kind = "duration"

        self.mode = QComboBox()
        self.mode.addItems(["Single day", "Date interval", "All"])
        self.day_picker = QDateEdit(QDate.currentDate())
        self.day_picker.setCalendarPopup(True)
        self.from_picker = QDateEdit(QDate.currentDate().addDays(-7))
        self.from_picker.setCalendarPopup(True)
        self.to_picker = QDateEdit(QDate.currentDate())
        self.to_picker.setCalendarPopup(True)
        self.refresh_button = QPushButton("Refresh")
        self.chart_unit = QComboBox()
        self.chart_unit.addItems(["Hours", "Minutes"])

        self.range_label = QLabel("Range: -")
        self.focus_label = QLabel("Focus: -")

        self.chart = _build_bar_chart("Insights")

        self.btn_categories = QPushButton("Categories")
        self.btn_apps = QPushButton("Apps")
        self.btn_working = QPushButton("Working Hours")
        self.btn_overtime = QPushButton("Overtime")
        self.btn_contexts = QPushButton("Top Contexts")

        self.main_table = QTableWidget(0, 2)
        self.main_table.setHorizontalHeaderLabels(["Name", "Duration"])
        self.main_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.main_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.drilldown_title = QLabel("Details")
        self.drilldown_table = QTableWidget(0, 2)
        self.drilldown_table.setHorizontalHeaderLabels(["Context", "Duration"])
        self.drilldown_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        top_row_1 = QHBoxLayout()
        top_row_1.addWidget(QLabel("Range"))
        top_row_1.addWidget(self.mode)
        top_row_1.addWidget(QLabel("Day"))
        top_row_1.addWidget(self.day_picker)
        top_row_1.addWidget(QLabel("From"))
        top_row_1.addWidget(self.from_picker)
        top_row_1.addWidget(QLabel("To"))
        top_row_1.addWidget(self.to_picker)
        top_row_1.addStretch(1)

        top_row_2 = QHBoxLayout()
        top_row_2.addWidget(QLabel("Chart unit"))
        top_row_2.addWidget(self.chart_unit)
        top_row_2.addWidget(self.refresh_button)
        top_row_2.addStretch(1)
        controls_area = QWidget()
        controls_layout = QVBoxLayout(controls_area)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.addLayout(top_row_1)
        controls_layout.addLayout(top_row_2)
        controls_layout.addWidget(self.range_label)
        controls_layout.addWidget(self.focus_label)

        chart_area = QWidget()
        chart_layout = QVBoxLayout(chart_area)
        chart_layout.setContentsMargins(0, 0, 0, 0)
        chart_layout.addWidget(self.chart["view"], stretch=2)

        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_categories)
        buttons.addWidget(self.btn_apps)
        buttons.addWidget(self.btn_working)
        buttons.addWidget(self.btn_overtime)
        buttons.addWidget(self.btn_contexts)
        buttons.addStretch(1)
        chart_layout.addLayout(buttons)

        main_area = QWidget()
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.main_table, stretch=1)

        drilldown_area = QWidget()
        drilldown_layout = QVBoxLayout(drilldown_area)
        drilldown_layout.setContentsMargins(0, 0, 0, 0)
        drilldown_layout.addWidget(self.drilldown_title)
        drilldown_layout.addWidget(self.drilldown_table, stretch=1)

        self.tables_splitter = QSplitter(Qt.Orientation.Vertical)
        self.tables_splitter.addWidget(main_area)
        self.tables_splitter.addWidget(drilldown_area)
        self.tables_splitter.setStretchFactor(0, 1)
        self.tables_splitter.setStretchFactor(1, 1)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(controls_area)
        self.splitter.addWidget(chart_area)
        self.splitter.addWidget(self.tables_splitter)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 2)

        self._content = QWidget()
        content_root = QVBoxLayout(self._content)
        content_root.setContentsMargins(0, 0, 0, 0)
        content_root.addWidget(self.splitter, stretch=1)
        self._content.setMinimumHeight(900)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setWidget(self._content)

        root = QVBoxLayout(self)
        root.addWidget(self._scroll)

        self.mode.currentTextChanged.connect(self._on_mode_changed)
        self.chart_unit.currentTextChanged.connect(self._on_chart_unit_changed)
        self.refresh_button.clicked.connect(self.refresh_requested.emit)
        self.btn_categories.clicked.connect(self.show_categories)
        self.btn_apps.clicked.connect(self.show_apps)
        self.btn_working.clicked.connect(self.show_working_hours)
        self.btn_overtime.clicked.connect(self.show_overtime)
        self.btn_contexts.clicked.connect(self.show_contexts)
        self.main_table.itemSelectionChanged.connect(self._on_main_selection)

        self._on_mode_changed(self.mode.currentText())

    def apply_theme(self, mode: str) -> None:
        chart: QChart = self.chart["chart"]
        dark = mode == "dark"
        chart.setTheme(QChart.ChartTheme.ChartThemeDark if dark else QChart.ChartTheme.ChartThemeLight)
        title_brush = QColor("#ffffff" if dark else "#132033")
        chart.setTitleBrush(title_brush)
        for axis in chart.axes():
            axis.setLabelsColor(title_brush)
            if hasattr(axis, "setTitleBrush"):
                axis.setTitleBrush(title_brush)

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

    def render(self, summary: dict, working_hours_raw: dict, focus_weights: dict | None = None) -> None:
        prev_selected = self.selected_main_name
        self.summary = summary
        self.working_hours_raw = working_hours_raw or {}
        self.focus_weights = focus_weights or {}
        self.range_label.setText(f"Range: {summary.get('day', '-')}")

        fb = summary.get("focus_breakdown")
        if fb:
            self.focus_label.setText(
                "Focus {:.1f} | Idle {:.1f} | Switching {:.1f} | Distraction {:.1f}".format(
                    summary.get("focus_score", 0.0),
                    fb.get("idle_penalty", 0.0),
                    fb.get("switching_penalty", 0.0),
                    fb.get("distraction_penalty", 0.0),
                )
            )
        else:
            self.focus_label.setText("Focus: -")

        self._render_current_view()
        if prev_selected and self._select_main_row(prev_selected):
            self.selected_main_name = prev_selected
            self._refresh_drilldown_for_name(prev_selected)

    def show_categories(self) -> None:
        self.current_view = "categories"
        rows = [{"name": x["name"], "seconds": x["seconds"]} for x in self.summary.get("category_breakdown", [])]
        self._set_main("Category statistics", rows, metric_kind="duration")

    def show_apps(self) -> None:
        self.current_view = "apps"
        rows = [{"name": x["name"], "seconds": x["seconds"]} for x in self.summary.get("top_apps", [])]
        self._set_main("App statistics", rows, metric_kind="duration")

    def show_working_hours(self) -> None:
        self.current_view = "working"
        cfg = parse_working_hours(self.working_hours_raw)
        stats = work_overtime_stats(self.summary.get("timeline", []), cfg)
        rows = [{"name": k, "seconds": v["working"]} for k, v in stats["category_work_overtime"].items()]
        rows = sorted(rows, key=lambda x: x["seconds"], reverse=True)
        self._set_main("Working hours by category", rows, metric_kind="duration")

    def show_overtime(self) -> None:
        self.current_view = "overtime"
        cfg = parse_working_hours(self.working_hours_raw)
        stats = work_overtime_stats(self.summary.get("timeline", []), cfg)
        rows = [{"name": k, "seconds": v["overtime"]} for k, v in stats["category_work_overtime"].items()]
        rows = sorted(rows, key=lambda x: x["seconds"], reverse=True)
        self._set_main("Overtime by category", rows, metric_kind="duration")

    def show_contexts(self) -> None:
        self.current_view = "contexts"
        rows = _rows_by_entity([r for r in self.summary.get("timeline", []) if not r.get("is_idle")])
        self._set_main("Top contexts", rows, metric_kind="duration")

    def _render_current_view(self) -> None:
        if self.current_view == "apps":
            self.show_apps()
            return
        if self.current_view == "working":
            self.show_working_hours()
            return
        if self.current_view == "overtime":
            self.show_overtime()
            return
        if self.current_view == "contexts":
            self.show_contexts()
            return
        self.show_categories()

    def _set_main(self, title: str, rows: list[dict], metric_kind: str = "duration") -> None:
        self.drilldown_title.setText("Details")
        self.main_table.setRowCount(0)
        self.last_metric_kind = metric_kind
        if metric_kind == "score":
            self.main_table.setHorizontalHeaderLabels(["Name", "Score"])
            rows = [r for r in rows if r.get("score", 0) >= 0]
        else:
            self.main_table.setHorizontalHeaderLabels(["Name", "Duration"])
            rows = [r for r in rows if r.get("seconds", 0) > 0]
        for r in rows:
            idx = self.main_table.rowCount()
            self.main_table.insertRow(idx)
            self.main_table.setItem(idx, 0, QTableWidgetItem(r["name"]))
            if metric_kind == "score":
                self.main_table.setItem(idx, 1, QTableWidgetItem(f"{r['score']:.1f}"))
            else:
                self.main_table.setItem(idx, 1, QTableWidgetItem(format_hms(r["seconds"])))

        if metric_kind == "score":
            chart_rows = [{"name": r["name"], "score": r["score"]} for r in rows[:12]]
        else:
            chart_rows = [{"name": r["name"], "seconds": r["seconds"]} for r in rows[:12]]
        _render_bar_chart(self.chart, title, chart_rows, self.chart_unit.currentText(), metric_kind)

        self.drilldown_table.setRowCount(0)
        if title == "Top contexts":
            for item in rows[:60]:
                idx = self.drilldown_table.rowCount()
                self.drilldown_table.insertRow(idx)
                self.drilldown_table.setItem(idx, 0, QTableWidgetItem(item["name"]))
                self.drilldown_table.setItem(idx, 1, QTableWidgetItem(format_hms(item["seconds"])))

    def _on_main_selection(self) -> None:
        indexes = self.main_table.selectionModel().selectedRows()
        if not indexes:
            return
        selected_name = self.main_table.item(indexes[0].row(), 0).text()
        self.selected_main_name = selected_name
        self._refresh_drilldown_for_name(selected_name)

    def _refresh_drilldown_for_name(self, selected_name: str) -> None:
        if self.last_metric_kind == "score":
            self._set_drilldown("Details", [])
            return

        timeline = [r for r in self.summary.get("timeline", []) if not r.get("is_idle")]
        by_category = [r for r in timeline if (r.get("category") or "") == selected_name]
        if by_category:
            rows = _rows_by_entity(by_category)
            self._set_drilldown(f"{selected_name} details", rows)
            return

        by_app = [r for r in timeline if (r.get("app_name") or "") == selected_name]
        if by_app:
            rows = _rows_by_entity(by_app)
            self._set_drilldown(f"{selected_name} details", rows)
            return

        self._set_drilldown("Details", [])

    def _select_main_row(self, name: str) -> bool:
        for r in range(self.main_table.rowCount()):
            item = self.main_table.item(r, 0)
            if item and item.text() == name:
                self.main_table.selectRow(r)
                return True
        return False

    def _set_drilldown(self, title: str, rows: list[dict]) -> None:
        self.drilldown_title.setText(title)
        self.drilldown_table.setRowCount(0)
        for item in rows[:80]:
            idx = self.drilldown_table.rowCount()
            self.drilldown_table.insertRow(idx)
            self.drilldown_table.setItem(idx, 0, QTableWidgetItem(item["name"]))
            self.drilldown_table.setItem(idx, 1, QTableWidgetItem(format_hms(item["seconds"])))

    def _on_mode_changed(self, mode: str) -> None:
        is_single = mode == "Single day"
        is_range = mode == "Date interval"
        self.day_picker.setEnabled(is_single)
        self.from_picker.setEnabled(is_range)
        self.to_picker.setEnabled(is_range)

    def _on_chart_unit_changed(self, _: str) -> None:
        # Re-render current view and keep selected drilldown if possible.
        selected = self.selected_main_name
        self._render_current_view()
        if selected and self._select_main_row(selected):
            self.selected_main_name = selected
            self._refresh_drilldown_for_name(selected)



def _build_bar_chart(title: str) -> dict:
    chart = QChart()
    chart.setTitle(title)
    view = QChartView(chart)
    view.setRenderHint(QPainter.Antialiasing)
    return {"chart": chart, "view": view}


def _render_bar_chart(holder: dict, title: str, rows: list[dict], unit: str, metric_kind: str) -> None:
    chart: QChart = holder["chart"]
    chart.setTitle(title)
    chart.removeAllSeries()
    # Prevent duplicated axis labels/ticks on repeated refreshes.
    for axis in list(chart.axes()):
        chart.removeAxis(axis)
    if not rows:
        return

    names = [r["name"] for r in rows]
    if metric_kind == "score":
        values = [max(0.0, min(100.0, float(r["score"]))) for r in rows]
        axis_title = "Focus score"
    else:
        if unit == "Minutes":
            values = [max(0.0, float(r["seconds"]) / 60.0) for r in rows]
            axis_title = "Minutes"
        else:
            values = [max(0.0, float(r["seconds"]) / 3600.0) for r in rows]
            axis_title = "Hours"

    bar_set = QBarSet(axis_title)
    for v in values:
        bar_set.append(v)

    series = QBarSeries()
    series.append(bar_set)
    chart.addSeries(series)

    axis_x = QBarCategoryAxis()
    axis_x.append(names)
    chart.addAxis(axis_x, Qt.AlignmentFlag.AlignBottom)
    series.attachAxis(axis_x)

    axis_y = QValueAxis()
    if metric_kind == "score":
        axis_y.setRange(0.0, 100.0)
    else:
        axis_y.setRange(0.0, max(values) * 1.15 if values else 10.0)
    axis_y.setLabelFormat("%.0f")
    axis_y.setTitleText(axis_title)
    chart.addAxis(axis_y, Qt.AlignmentFlag.AlignLeft)
    series.attachAxis(axis_y)

    chart.legend().setVisible(False)


def _rows_by_entity(rows: list[dict]) -> list[dict]:
    totals: defaultdict[str, float] = defaultdict(float)
    for row in rows:
        totals[resolve_entity(row)] += interval_seconds(row)
    return [{"name": k, "seconds": v} for k, v in sorted(totals.items(), key=lambda x: x[1], reverse=True)]


def _qdate_to_date(value: QDate) -> date:
    return date(value.year(), value.month(), value.day())
