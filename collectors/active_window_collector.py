from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import psutil

from utils.win32 import get_foreground_window, get_window_thread_process_id, get_window_title


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    process_name: str
    app_name: str
    exe_path: Optional[str]
    window_title: str


class ActiveWindowCollector:
    def collect(self) -> Optional[WindowInfo]:
        hwnd = get_foreground_window()
        if hwnd is None:
            return None

        pid = get_window_thread_process_id(hwnd)
        if pid is None:
            return None

        try:
            proc = psutil.Process(pid)
            process_name = proc.name()
            exe_path = proc.exe() if proc else None
            app_name = self._friendly_name(process_name)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            process_name = "unknown"
            exe_path = None
            app_name = "Unknown"

        title = get_window_title(hwnd)
        return WindowInfo(
            hwnd=hwnd,
            process_name=process_name,
            app_name=app_name,
            exe_path=exe_path,
            window_title=title,
        )

    @staticmethod
    def _friendly_name(process_name: str) -> str:
        lower = process_name.lower()
        lookup = {
            "chrome.exe": "Google Chrome",
            "msedge.exe": "Microsoft Edge",
            "excel.exe": "Microsoft Excel",
            "teams.exe": "Microsoft Teams",
            "outlook.exe": "Microsoft Outlook",
            "mstsc.exe": "Remote Desktop",
        }
        return lookup.get(lower, process_name.rsplit(".", 1)[0].title())
