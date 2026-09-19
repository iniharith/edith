"""Generic JSON HTTP search provider; opt-in and provider-schema configurable."""
from datetime import datetime, timezone
import json
import os
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
from html.parser import HTMLParser
from .contracts import SearchResponse, WebSource

class HttpSearchProvider:
    def __init__(self, endpoint: str | None = None, timeout: int = 10, api_key_env: str = "EDITH_SEARCH_API_KEY") -> None:
        self.endpoint = endpoint or os.getenv("EDITH_SEARCH_ENDPOINT", "")
        self.timeout = timeout
        self.api_key = os.getenv(api_key_env, "")

    def search(self, query: str, limit: int = 5) -> SearchResponse:
        if not self.endpoint:
            return SearchResponse(query, (), ("search endpoint is not configured",))
        url = f"{self.endpoint}?q={quote_plus(query)}&limit={limit}"
        headers = {"Accept": "application/json", "User-Agent": "EDITH/0.1"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            with urlopen(Request(url, headers=headers), timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            sources = tuple(WebSource(str(item["url"]), str(item.get("title", item["url"])), str(item.get("text", "")),
                             datetime.now(timezone.utc).isoformat(), float(item.get("authority", 0.0)), float(item.get("freshness", 0.0)))
                            for item in payload.get("results", [])[:limit])
            return SearchResponse(query, sources, tuple(payload.get("warnings", ())))
        except Exception as exc:
            return SearchResponse(query, (), (f"search provider failed: {type(exc).__name__}",))

    def retrieve(self, url: str) -> WebSource:
        try:
            with urlopen(Request(url, headers={"User-Agent": "EDITH/0.1"}), timeout=self.timeout) as response:
                raw = response.read().decode("utf-8", errors="replace")
            parser = _TextParser()
            parser.feed(raw)
            return WebSource(url, url, " ".join(parser.parts), datetime.now(timezone.utc).isoformat())
        except Exception as exc:
            return WebSource(url, url, "", datetime.now(timezone.utc).isoformat(), metadata={"error": type(exc).__name__})

class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if text:
            self.parts.append(text)
