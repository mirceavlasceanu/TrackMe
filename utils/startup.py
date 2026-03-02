from __future__ import annotations

import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "TrackMe"


def apply_startup_setting(enabled: bool) -> None:
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE)
    try:
        if enabled:
            python_exe = Path(sys.executable)
            repo_root = Path(__file__).resolve().parents[1]
            main_py = repo_root / "main.py"
            cmd = f'"{python_exe}" "{main_py}"'
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    finally:
        key.Close()


def is_startup_enabled() -> bool:
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ)
    except FileNotFoundError:
        return False
    try:
        value, _ = winreg.QueryValueEx(key, RUN_NAME)
        return bool(value)
    except FileNotFoundError:
        return False
    finally:
        key.Close()
