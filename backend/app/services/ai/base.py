"""Common interface, data models, and exceptions for AI providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


class AIProviderError(Exception):
    """Base exception for safe, secret-free AI provider failures."""


class AIProviderNotConfiguredError(AIProviderError):
    """Raised when a provider lacks required configuration or is disabled."""


class AIProviderTimeoutError(AIProviderError):
    """Raised when a provider request exceeds the configured timeout."""


class AIProviderRateLimitError(AIProviderError):
    """Raised when a provider rejects a request due to rate or quota limits."""


class AIProviderConnectionError(AIProviderError):
    """Raised when the backend cannot connect to the provider endpoint."""


class AIProviderInvalidResponseError(AIProviderError):
    """Raised when a provider returns malformed JSON or missing content."""


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Single chat message passed to an AI provider."""

    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True, slots=True)
class AIProviderRequest:
    """Normalized inference request accepted by every AI provider."""

    messages: list[AIMessage]
    model: str | None = None
    temperature: float = 0.4
    max_tokens: int = 1024


@dataclass(frozen=True, slots=True)
class AIProviderResult:
    """Normalized inference result returned by an AI provider."""

    content: str
    provider: str
    model: str
    fallback_used: bool = False


class BaseAIProvider(ABC):
    """Abstract contract that all hosted and local AI providers implement."""

    provider_name: str
    default_model: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if this provider is enabled and has required settings."""

    @abstractmethod
    async def generate(self, request: AIProviderRequest) -> AIProviderResult:
        """Generate a completion for the given normalized request."""
