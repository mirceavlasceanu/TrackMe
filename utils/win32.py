from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
UOI_NAME = 2


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


def get_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    tick_now = kernel32.GetTickCount()
    return max(0.0, (tick_now - lii.dwTime) / 1000.0)


def get_foreground_window() -> Optional[int]:
    hwnd = user32.GetForegroundWindow()
    return int(hwnd) if hwnd else None


def get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def get_window_thread_process_id(hwnd: int) -> Optional[int]:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == 0:
        return None
    return int(pid.value)


def get_input_desktop_name() -> Optional[str]:
    # When locked, active desktop is typically not "Default" (often "Winlogon").
    hdesk = user32.OpenInputDesktop(0, False, 0x0001)
    if not hdesk:
        return None
    try:
        needed = wintypes.DWORD()
        user32.GetUserObjectInformationW(hdesk, UOI_NAME, None, 0, ctypes.byref(needed))
        if needed.value <= 2:
            return None
        buf = ctypes.create_unicode_buffer(needed.value // 2)
        if not user32.GetUserObjectInformationW(hdesk, UOI_NAME, buf, needed.value, ctypes.byref(needed)):
            return None
        return buf.value
    finally:
        user32.CloseDesktop(hdesk)
