from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ExcelInfo:
    workbook_name: Optional[str]
    workbook_path: Optional[str]
    sheet_name: Optional[str]


class ExcelCollector:
    def __init__(self) -> None:
        self._com = None
        try:
            import win32com.client  # type: ignore

            self._com = win32com.client
        except Exception:
            self._com = None

    def collect(self, window_title: str) -> ExcelInfo:
        if self._com is not None:
            info = self._collect_via_com()
            if info is not None:
                return info
        return self._collect_from_title(window_title)

    def _collect_via_com(self) -> Optional[ExcelInfo]:
        try:
            app = self._com.GetActiveObject("Excel.Application")
            wb = app.ActiveWorkbook
            ws = app.ActiveSheet
            if wb is None:
                return None
            return ExcelInfo(
                workbook_name=getattr(wb, "Name", None),
                workbook_path=getattr(wb, "FullName", None),
                sheet_name=getattr(ws, "Name", None) if ws else None,
            )
        except Exception:
            return None

    @staticmethod
    def _collect_from_title(title: str) -> ExcelInfo:
        workbook = None
        if title and "- Excel" in title:
            workbook = title.split("- Excel", 1)[0].strip()
        return ExcelInfo(workbook_name=workbook, workbook_path=workbook, sheet_name=None)
