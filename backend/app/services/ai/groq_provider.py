"""Groq hosted inference provider implementation using httpx."""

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


class GroqProvider(BaseAIProvider):
    """Calls Groq's OpenAI-compatible chat completions endpoint."""

    provider_name = "groq"

    def __init__(
        self,
        *,
        api_key: str | None,
        default_model: str,
        base_url: str = "https://api.groq.com/openai/v1",
        timeout_seconds: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self.default_model = default_model.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = transport

    def is_configured(self) -> bool:
        """Groq requires a non-empty API key and model name from .env."""
        return bool(self._api_key and self.default_model)

    async def generate(self, request: AIProviderRequest) -> AIProviderResult:
        """Send a chat completion request to Groq and parse the reply safely."""
        if not self.is_configured():
            raise AIProviderNotConfiguredError("Groq provider is not configured.")

        model = (request.model or self.default_model).strip()
        if not model:
            raise AIProviderNotConfiguredError("Groq model name is not configured.")

        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AIProviderTimeoutError("Groq request timed out.") from exc
        except httpx.RequestError as exc:
            raise AIProviderConnectionError("Could not connect to Groq API.") from exc

        if response.status_code == 429:
            raise AIProviderRateLimitError("Groq rate limit exceeded.")
        if response.status_code in {401, 403}:
            raise AIProviderError("Groq authentication failed. Check GROQ_API_KEY in .env.")
        if response.status_code >= 400:
            raise AIProviderError(f"Groq API returned HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise AIProviderInvalidResponseError("Groq returned invalid JSON.") from exc

        content = self._extract_content(data)
        return AIProviderResult(
            content=content,
            provider=self.provider_name,
            model=model,
        )

    @staticmethod
    def _extract_content(data: Any) -> str:
        """Extract assistant text from Groq chat completion JSON."""
        if not isinstance(data, dict):
            raise AIProviderInvalidResponseError("Groq response payload must be a JSON object.")
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AIProviderInvalidResponseError("Groq response is missing choices.")
        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise AIProviderInvalidResponseError("Groq choice entry is invalid.")
        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise AIProviderInvalidResponseError("Groq response is missing message object.")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise AIProviderInvalidResponseError("Groq returned empty message content.")
        return content.strip()
