from __future__ import annotations


class UIAutomationUrlProvider:
    """Best-effort URL provider using Windows UI Automation."""

    def __init__(self):
        self._uia = None
        try:
            import uiautomation as auto  # type: ignore

            self._uia = auto
        except Exception:
            self._uia = None

    def get_url(self, process_name: str, hwnd: int | None, window_title: str) -> str | None:
        if self._uia is None or hwnd is None:
            return None
        try:
            win = self._uia.ControlFromHandle(hwnd)
            if win is None:
                return None
            edits = win.GetChildren()
            for child in edits:
                if getattr(child, "ControlTypeName", "") == "EditControl":
                    value = child.GetValuePattern().Value
                    if value and "." in value:
                        return value
        except Exception:
            return None
        return None
