from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse
import re


BROWSER_PROCESSES = {
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
}


@dataclass(frozen=True)
class BrowserInfo:
    browser_name: str
    url: str | None
    domain: str | None


class BrowserCollector:
    def __init__(self, providers: list):
        self.providers = providers

    def is_browser(self, process_name: str) -> bool:
        return process_name.lower() in BROWSER_PROCESSES

    def collect(self, process_name: str, window_title: str, hwnd: int | None = None) -> BrowserInfo:
        browser_name = BROWSER_PROCESSES.get(process_name.lower(), process_name)
        for provider in self.providers:
            try:
                url = provider.get_url(process_name=process_name, hwnd=hwnd, window_title=window_title)
                if url:
                    return BrowserInfo(browser_name=browser_name, url=url, domain=extract_domain(url))
            except Exception:
                continue
        heuristic_domain = extract_domain_from_title(window_title)
        return BrowserInfo(browser_name=browser_name, url=None, domain=heuristic_domain)


def extract_domain(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url if "://" in url else f"https://{url}")
    netloc = parsed.netloc.lower() if parsed.netloc else None
    return _normalize_domain(netloc)


def extract_domain_from_title(title: str) -> str | None:
    if not title:
        return None
    # naive fallback: token with a dot and no spaces.
    for token in title.replace("|", " ").replace("-", " ").split():
        cleaned = token.strip("[](){}<>,;:'\" ")
        if "@" in cleaned:
            continue
        if "." in cleaned and " " not in cleaned and len(cleaned) > 3:
            domain = _normalize_domain(cleaned.lower())
            if domain:
                return domain
    return None


def _normalize_domain(value: str | None) -> str | None:
    if not value:
        return None
    host = value.strip().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if "@" in host:
        return None
    if ":" in host:
        host = host.split(":", 1)[0]
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        return None
    if "." not in host:
        return None
    suffix = host.rsplit(".", 1)[-1]
    if len(suffix) < 2:
        return None
    return host
