from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from services.history_importer import BrowserHistoryImporter, HistoryImportResult


class BrowserHistoryImportWorker(QThread):
    progress = Signal(str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        importer: BrowserHistoryImporter,
        include_chrome: bool,
        include_edge: bool,
        include_firefox: bool,
    ):
        super().__init__()
        self.importer = importer
        self.include_chrome = include_chrome
        self.include_edge = include_edge
        self.include_firefox = include_firefox

    def run(self) -> None:
        try:
            result: HistoryImportResult = self.importer.import_domains_to_rules(
                include_chrome=self.include_chrome,
                include_edge=self.include_edge,
                include_firefox=self.include_firefox,
                progress_cb=self.progress.emit,
            )
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
