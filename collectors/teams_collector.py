from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TeamsInfo:
    context_type: str | None
    context_name: str | None


class TeamsCollector:
    def collect(self, window_title: str) -> TeamsInfo:
        if not window_title:
            return TeamsInfo(context_type=None, context_name=None)

        normalized = window_title.strip()
        for suffix in ["| Microsoft Teams", "- Microsoft Teams", "| Teams", "- Teams"]:
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)].strip()
                break

        lower = normalized.lower()
        context_type = "chat"
        if any(word in lower for word in ["meeting", "standup", "sync", "call", "webinar"]):
            context_type = "meeting"
        elif any(word in lower for word in ["channel", "team"]):
            context_type = "channel"

        return TeamsInfo(context_type=context_type, context_name=normalized or None)
