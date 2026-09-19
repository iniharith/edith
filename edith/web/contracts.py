from dataclasses import dataclass, field
from typing import Protocol

@dataclass(frozen=True)
class WebSource:
    url: str
    title: str
    text: str = ""
    retrieved_at: str = ""
    authority: float = 0.0
    freshness: float = 0.0
    metadata: dict = field(default_factory=dict)

@dataclass(frozen=True)
class SearchResponse:
    query: str
    sources: tuple[WebSource, ...]
    warnings: tuple[str, ...] = ()

@dataclass(frozen=True)
class Citation:
    url: str
    title: str
    quote: str
    retrieved_at: str
    confidence: float
    source_rank: float

class WebSearchProvider(Protocol):
    def search(self, query: str, limit: int = 5) -> SearchResponse: ...
    def retrieve(self, url: str) -> WebSource: ...
