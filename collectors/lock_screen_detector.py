from __future__ import annotations

from utils.win32 import get_input_desktop_name


class LockScreenDetector:
    def is_locked(self) -> bool:
        name = (get_input_desktop_name() or "").strip().lower()
        if not name:
            return False
        return name != "default"
