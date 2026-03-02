from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from utils.paths import logs_dir


def configure_logging() -> None:
    log_file = logs_dir() / "app.log"
    handler = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    handler.setFormatter(fmt)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    root.addHandler(handler)
