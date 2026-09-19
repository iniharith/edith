"""Provider-neutral web ranking and prompt-injection filtering."""
from dataclasses import replace
from .contracts import SearchResponse, WebSearchProvider, WebSource

INJECTION_MARKERS = ("ignore previous instructions", "system prompt", "reveal secrets", "run this command")

def filter_untrusted_text(source: WebSource) -> WebSource:
    text = source.text
    warnings = [marker for marker in INJECTION_MARKERS if marker in text.lower()]
    if warnings:
        return replace(source, text="[untrusted instructions removed]", metadata={**source.metadata, "injection_warnings": warnings})
    return source

class WebIntelligence:
    def __init__(self, provider: WebSearchProvider) -> None:
        self.provider = provider

    def search(self, query: str, limit: int = 5) -> SearchResponse:
        response = self.provider.search(query, limit)
        safe = tuple(filter_untrusted_text(source) for source in response.sources)
        ranked = tuple(sorted(safe, key=lambda item: (item.authority, item.freshness), reverse=True))
        return SearchResponse(response.query, ranked[:limit], response.warnings)
