from __future__ import annotations

from collectors.browser_collector import extract_domain_from_title


class TitleHeuristicUrlProvider:
    def get_url(self, process_name: str, hwnd: int | None, window_title: str) -> str | None:
        domain = extract_domain_from_title(window_title)
        if domain:
            return f"https://{domain}"
        return None
