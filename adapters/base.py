from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SearchResult:
    item_id: str
    title: str
    url: str
    author: str
    published_time: str
    duration: str
    summary: str
    thumbnail_url: str
    sort_timestamp: float


class SiteAdapterError(Exception):
    pass


class SiteAdapter(ABC):
    key: str = ""
    display_name: str = ""
    default_entry_url: str = ""
    description: str = ""

    @abstractmethod
    def search(
        self,
        query: str,
        entry_url: str | None = None,
        proxy_url: str | None = None,
        max_results: int = 100,
        timeout: int = 15,
    ) -> list[SearchResult]:
        raise NotImplementedError

