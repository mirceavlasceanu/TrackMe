from __future__ import annotations

import random
from datetime import datetime

from core.models import ActivityContext


class SimulationContextGenerator:
    def __init__(self, seed: int = 7):
        self.rand = random.Random(seed)
        self.samples = [
            ("code.exe", "VS Code", "C:/Tools/Code/code.exe", "trackme - Visual Studio Code", None, None, None),
            ("chrome.exe", "Google Chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe", "OpenAI ChatGPT", None, "https://chat.openai.com", "chat.openai.com"),
            ("EXCEL.EXE", "Microsoft Excel", "C:/Program Files/Microsoft Office/root/Office16/EXCEL.EXE", "Budget.xlsx - Excel", "C:/Users/Public/Documents/Budget.xlsx", None, None),
            ("Teams.exe", "Microsoft Teams", "C:/Users/me/AppData/Local/Microsoft/Teams/current/Teams.exe", "Daily Standup | Microsoft Teams", None, None, None),
            ("mstsc.exe", "Remote Desktop", "C:/Windows/System32/mstsc.exe", "Remote Desktop Connection", None, None, None),
        ]

    def next_context(self) -> ActivityContext:
        process, app, exe, title, workbook, url, domain = self.rand.choice(self.samples)
        rdp = process.lower() == "mstsc.exe"
        return ActivityContext(
            timestamp=datetime.now().astimezone(),
            process_name=process,
            app_name=app,
            exe_path=exe,
            window_title=title,
            excel_workbook_path=workbook,
            browser_name=app if "chrome" in process.lower() else None,
            url=url,
            domain=domain,
            is_remote_desktop=rdp,
            rdp_confidence=0.95 if rdp else 0.0,
        )
