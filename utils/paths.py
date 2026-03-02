from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "TrackMe"


def app_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    target = base / APP_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target


def db_path() -> Path:
    return app_data_dir() / "tracker.db"


def logs_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path
