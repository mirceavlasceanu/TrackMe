from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time


@dataclass(frozen=True)
class TimeRange:
    start: time
    end: time


# weekday: Monday=0 ... Sunday=6
WorkingHoursConfig = dict[int, list[TimeRange]]


def is_within_working_hours(moment: datetime, cfg: WorkingHoursConfig) -> bool:
    ranges = cfg.get(moment.weekday(), [])
    now_t = moment.time()
    for item in ranges:
        if item.start <= now_t <= item.end:
            return True
    return False


def parse_working_hours(raw: dict) -> WorkingHoursConfig:
    out: WorkingHoursConfig = {}
    for k, windows in (raw or {}).items():
        day = int(k)
        parsed: list[TimeRange] = []
        for win in windows:
            start_h, start_m = map(int, win["start"].split(":"))
            end_h, end_m = map(int, win["end"].split(":"))
            parsed.append(TimeRange(start=time(start_h, start_m), end=time(end_h, end_m)))
        out[day] = parsed
    return out


def serialize_working_hours(cfg: WorkingHoursConfig) -> dict:
    out: dict[str, list[dict[str, str]]] = {}
    for day, windows in cfg.items():
        out[str(day)] = [{"start": w.start.strftime("%H:%M"), "end": w.end.strftime("%H:%M")} for w in windows]
    return out
