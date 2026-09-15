from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx


class ModelError(RuntimeError):
    pass


class LocalModelClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "ollama",
        timeout: float = 180.0,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        json_mode: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("Model temperature must be between 0 and 2")
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.json_mode = json_mode

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, trust_env=False) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ModelError(f"Local model request failed: {exc}") from exc
        try:
            content = str(data["choices"][0]["message"]["content"])
            if len(content) > 200_000:
                raise ModelError("Local model response exceeded the 200 KB limit")
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("Local model returned an invalid response") from exc

    async def health(self) -> bool:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                response = await client.get(f"{self.base_url}/models", headers=headers)
            return response.is_success
        except httpx.HTTPError:
            return False
