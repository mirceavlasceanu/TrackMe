from __future__ import annotations

import os
import sys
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


def resource_path(relative: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS"))
        return base / relative
    return Path(__file__).resolve().parents[1] / relative


def app_icon_png_path() -> Path:
    return resource_path("assets/trackme.png")


def app_icon_ico_path() -> Path:
    return resource_path("assets/trackme.ico")


def tray_icon_ico_path() -> Path:
    return resource_path("assets/trackme_tray.ico")
