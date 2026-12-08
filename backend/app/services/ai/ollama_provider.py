"""Ollama local inference provider implementation using httpx."""

from typing import Any

import httpx

from app.services.ai.base import (
    AIProviderConnectionError,
    AIProviderError,
    AIProviderInvalidResponseError,
    AIProviderNotConfiguredError,
    AIProviderRateLimitError,
    AIProviderRequest,
    AIProviderResult,
    AIProviderTimeoutError,
    BaseAIProvider,
)


class OllamaProvider(BaseAIProvider):
    """Calls a local Ollama server's /api/chat endpoint."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        enabled: bool,
        default_model: str,
        base_url: str = "http://localhost:11434",
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self.default_model = default_model.strip()
        self._base_url = base_url.strip().rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    def is_configured(self) -> bool:
        """Ollama is usable only when explicitly enabled with URL and model."""
        return bool(self._enabled and self._base_url and self.default_model)

    async def generate(self, request: AIProviderRequest) -> AIProviderResult:
        """Send a non-streaming chat request to local Ollama."""
        if not self.is_configured():
            raise AIProviderNotConfiguredError("Ollama provider is not enabled or configured.")

        model = (request.model or self.default_model).strip()
        if not model:
            raise AIProviderNotConfiguredError("Ollama model name is not configured.")

        url = f"{self._base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderTimeoutError("Ollama request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderConnectionError("Could not connect to local Ollama server.") from exc

        if response.status_code == 429:
            raise AIProviderRateLimitError("Ollama rate limit exceeded.")
        if response.status_code >= 400:
            raise AIProviderError(f"Ollama API returned HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise AIProviderInvalidResponseError("Ollama returned invalid JSON.") from exc

        content = self._extract_content(data)
        return AIProviderResult(
            content=content,
            provider=self.provider_name,
            model=model,
        )

    @staticmethod
    def _extract_content(data: Any) -> str:
        """Extract assistant text from Ollama /api/chat JSON response."""
        if not isinstance(data, dict):
            raise AIProviderInvalidResponseError("Ollama response payload must be a JSON object.")
        message = data.get("message")
        if not isinstance(message, dict):
            raise AIProviderInvalidResponseError("Ollama response is missing message object.")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise AIProviderInvalidResponseError("Ollama returned empty message content.")
        return content.strip()
