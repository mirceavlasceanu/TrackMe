from __future__ import annotations

import re
from dataclasses import dataclass


REMOTEAPP_PATTERNS = [
    re.compile(r"remoteapp", re.IGNORECASE),
    re.compile(r"remote desktop", re.IGNORECASE),
    re.compile(r"rdp", re.IGNORECASE),
]


@dataclass(frozen=True)
class RemoteDesktopDetection:
    is_remote_desktop: bool
    confidence: float


class RemoteDesktopDetector:
    def detect(self, process_name: str, window_title: str) -> RemoteDesktopDetection:
        proc = (process_name or "").lower()
        title = window_title or ""
        if proc == "mstsc.exe":
            return RemoteDesktopDetection(True, 0.99)
        for pattern in REMOTEAPP_PATTERNS:
            if pattern.search(title):
                return RemoteDesktopDetection(True, 0.70)
        return RemoteDesktopDetection(False, 0.0)
