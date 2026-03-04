from __future__ import annotations

from copy import deepcopy

from core.models import PrivacyMode
from storage.repository import Repository

SETUP_VERSION = 1


DEFAULT_SETTINGS = {
    "poll_interval_seconds": 2,
    "idle_threshold_seconds": 120,
    "away_threshold_seconds": 600,
    "privacy_mode": PrivacyMode.DOMAIN_ONLY.value,
    "capture_window_title": True,
    "capture_excel_sheet": False,
    "simulation_mode": False,
    "working_hours": {
        "0": [{"start": "09:00", "end": "12:00"}, {"start": "13:00", "end": "18:00"}],
        "1": [{"start": "09:00", "end": "12:00"}, {"start": "13:00", "end": "18:00"}],
        "2": [{"start": "09:00", "end": "12:00"}, {"start": "13:00", "end": "18:00"}],
        "3": [{"start": "09:00", "end": "12:00"}, {"start": "13:00", "end": "18:00"}],
        "4": [{"start": "09:00", "end": "12:00"}, {"start": "13:00", "end": "18:00"}],
    },
    "focus_weights": {
        "idle_penalty_max": 30,
        "switching_penalty_max": 20,
        "distraction_penalty_max": 20,
        "focus_block_bonus_max": 15,
        "work_learning_bonus_max": 15,
    },
    "excluded_apps": [],
    "excluded_domains": [],
    "excluded_workbook_paths": [],
    "theme_mode": "system",
    "start_with_windows": False,
    "auto_add_rule_candidates": True,
    "goal_focus_minutes_per_day": 240,
    "goal_max_distracting_minutes": 45,
    "first_run_setup_completed": False,
    "setup_version": 0,
}


class SettingsService:
    def __init__(self, repo: Repository):
        self.repo = repo

    def load(self) -> dict:
        merged = deepcopy(DEFAULT_SETTINGS)
        persisted = self.repo.list_settings()
        for key, value in persisted.items():
            merged[key] = value

        merged["poll_interval_seconds"] = max(1, min(10, int(merged["poll_interval_seconds"])))
        merged["idle_threshold_seconds"] = max(30, int(merged["idle_threshold_seconds"]))
        merged["away_threshold_seconds"] = max(60, int(merged["away_threshold_seconds"]))
        if merged["privacy_mode"] not in [m.value for m in PrivacyMode]:
            merged["privacy_mode"] = PrivacyMode.DOMAIN_ONLY.value
        if merged.get("theme_mode") not in {"system", "light", "dark"}:
            merged["theme_mode"] = "system"
        merged["goal_focus_minutes_per_day"] = max(30, int(merged.get("goal_focus_minutes_per_day", 240)))
        merged["goal_max_distracting_minutes"] = max(5, int(merged.get("goal_max_distracting_minutes", 45)))
        return merged

    def save(self, settings: dict) -> None:
        for key, value in settings.items():
            self.repo.save_setting(key, value)
