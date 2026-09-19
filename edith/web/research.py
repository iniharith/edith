"""Web-first research orchestration over a provider-neutral search adapter."""
from dataclasses import dataclass
from .contracts import Citation, WebSearchProvider
from .intelligence import WebIntelligence

@dataclass(frozen=True)
class ResearchResult:
    query: str
    citations: tuple[Citation, ...]
    warnings: tuple[str, ...] = ()
    sufficient_evidence: bool = False

class WebResearcher:
    def __init__(self, provider: WebSearchProvider, minimum_sources: int = 2) -> None:
        self.intelligence = WebIntelligence(provider)
        self.minimum_sources = minimum_sources

    def queries_for(self, goal: str) -> tuple[str, ...]:
        cleaned = " ".join(goal.split())
        return (cleaned, f"{cleaned} official source")

    def research(self, goal: str) -> ResearchResult:
        query = self.queries_for(goal)[0]
        response = self.intelligence.search(query, limit=max(self.minimum_sources, 5))
        citations = tuple(Citation(source.url, source.title, source.text[:500], source.retrieved_at,
                                   max(0.0, min(1.0, (source.authority + source.freshness) / 2)),
                                   source.authority + source.freshness) for source in response.sources)
        warnings = list(response.warnings)
        if len(citations) < self.minimum_sources:
            warnings.append("insufficient independent sources")
        return ResearchResult(query, citations, tuple(warnings), len(citations) >= self.minimum_sources)
