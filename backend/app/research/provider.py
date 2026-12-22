"""Pluggable business research search adapters — never fabricate URLs or citations."""
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import get_settings


@dataclass(frozen=True)
class ResearchHit:
    provider: str
    url: str
    title: str
    snippet: str
    published_date: str | None = None


class ResearchProvider(Protocol):
    provider_name: str

    def is_configured(self) -> bool: ...

    def search(self, query: str, *, max_results: int = 5) -> list[ResearchHit]: ...


class UnconfiguredResearchProvider:
    provider_name = "none"

    def is_configured(self) -> bool:
        return False

    def search(self, query: str, *, max_results: int = 5) -> list[ResearchHit]:  # noqa: ARG002
        return []


class TavilyResearchProvider:
    provider_name = "tavily"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def search(self, query: str, *, max_results: int = 5) -> list[ResearchHit]:
        with httpx.Client(timeout=20) as client:
            resp = client.post(
                "https://api.tavily.com/search",
                json={"api_key": self._api_key, "query": query, "max_results": max_results},
            )
            resp.raise_for_status()
            data = resp.json()
        return [
            ResearchHit(
                provider="tavily",
                url=str(item.get("url", "")),
                title=str(item.get("title", "Untitled"))[:500],
                snippet=str(item.get("content", ""))[:1000],
                published_date=item.get("published_date"),
            )
            for item in data.get("results", [])
            if item.get("url")
        ]


class BraveResearchProvider:
    provider_name = "brave"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def search(self, query: str, *, max_results: int = 5) -> list[ResearchHit]:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "count": max_results},
                headers={"X-Subscription-Token": self._api_key, "Accept": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()
        return [
            ResearchHit(
                provider="brave",
                url=str(item.get("url", "")),
                title=str(item.get("title", "Untitled"))[:500],
                snippet=str(item.get("description", ""))[:1000],
                published_date=item.get("age"),
            )
            for item in data.get("web", {}).get("results", [])
            if item.get("url")
        ]


def get_research_provider() -> ResearchProvider:
    settings = get_settings()
    if settings.research_provider == "tavily" and settings.tavily_api_key:
        return TavilyResearchProvider(settings.tavily_api_key)
    if settings.research_provider == "brave" and settings.brave_api_key:
        return BraveResearchProvider(settings.brave_api_key)
    return UnconfiguredResearchProvider()
