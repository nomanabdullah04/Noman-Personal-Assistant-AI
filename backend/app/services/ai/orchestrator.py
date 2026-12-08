"""Provider orchestrator handling configurable routing, fallback, and safe errors."""

import logging
from dataclasses import dataclass

from app.core.config import Settings
from app.services.ai.base import (
    AIMessage,
    AIProviderError,
    AIProviderRequest,
    AIProviderResult,
    BaseAIProvider,
)
from app.services.ai.groq_provider import GroqProvider
from app.services.ai.ollama_provider import OllamaProvider
from app.services.personality import build_system_prompt, sanitize_owner_title
from app.utils.language import detect_language, normalize_language_hint

logger = logging.getLogger(__name__)

SAFE_UNAVAILABLE_MESSAGE = (
    "I'm temporarily unable to process your request because the AI service is unavailable right now. "
    "Please try again shortly."
)


@dataclass(frozen=True, slots=True)
class ChatCompletionOutcome:
    """Outcome returned by AIProviderService without exposing secrets."""

    success: bool
    response: str
    provider: str
    model: str
    fallback_used: bool = False
    error: str | None = None


class AIProviderService:
    """Coordinates primary and optional fallback AI providers."""

    def __init__(
        self,
        *,
        providers: dict[str, BaseAIProvider],
        primary_provider: str = "groq",
        fallback_provider: str = "",
    ) -> None:
        self._providers = providers
        self._primary_provider = primary_provider.strip().lower()
        self._fallback_provider = fallback_provider.strip().lower()

    @classmethod
    def from_settings(cls, settings: Settings) -> "AIProviderService":
        """Build provider instances using .env-backed Settings."""
        groq_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else None
        providers: dict[str, BaseAIProvider] = {
            "groq": GroqProvider(
                api_key=groq_key,
                default_model=settings.groq_model,
                base_url=settings.groq_base_url,
                timeout_seconds=settings.ai_request_timeout_seconds,
            ),
            "ollama": OllamaProvider(
                enabled=settings.ollama_enabled,
                default_model=settings.ollama_model,
                base_url=settings.ollama_base_url,
                timeout_seconds=settings.ai_request_timeout_seconds,
            ),
        }
        return cls(
            providers=providers,
            primary_provider=settings.ai_primary_provider,
            fallback_provider=settings.ai_fallback_provider,
        )

    async def generate_reply(
        self,
        *,
        message: str,
        language: str | None = None,
        provider_override: str | None = None,
        model_override: str | None = None,
        system_prompt_override: str | None = None,
    ) -> ChatCompletionOutcome:
        """Generate an AI reply using primary provider and optional configured fallback."""
        resolved_language = normalize_language_hint(language) or detect_language(message)
        system_prompt = system_prompt_override or build_system_prompt(
            language=resolved_language,
            greeting_already_handled=False,
        )
        messages = [
            AIMessage(role="system", content=system_prompt),
            AIMessage(role="user", content=message.strip()),
        ]

        selected_primary = (provider_override or self._primary_provider).strip().lower()
        primary = self._providers.get(selected_primary)
        errors: list[str] = []

        if primary is None:
            errors.append(f"Unknown primary provider '{selected_primary}'.")
        else:
            try:
                result = await primary.generate(
                    AIProviderRequest(messages=messages, model=model_override)
                )
                return self._to_success_outcome(result, fallback_used=False)
            except AIProviderError as exc:
                logger.warning("Primary AI provider '%s' failed: %s", selected_primary, exc)
                errors.append(str(exc))

        # Only use fallback when explicitly configured and distinct from primary,
        # and when the caller did not force a specific provider override.
        if (
            not provider_override
            and self._fallback_provider
            and self._fallback_provider != selected_primary
        ):
            fallback = self._providers.get(self._fallback_provider)
            if fallback is not None and fallback.is_configured():
                try:
                    # Do not reuse primary-specific model_override on a different fallback provider.
                    result = await fallback.generate(AIProviderRequest(messages=messages))
                    return self._to_success_outcome(result, fallback_used=True)
                except AIProviderError as exc:
                    logger.warning(
                        "Fallback AI provider '%s' failed: %s", self._fallback_provider, exc
                    )
                    errors.append(str(exc))

        return ChatCompletionOutcome(
            success=False,
            response=SAFE_UNAVAILABLE_MESSAGE,
            provider="unavailable",
            model="none",
            fallback_used=False,
            error=" ".join(errors) if errors else "No AI provider is configured.",
        )

    @staticmethod
    def _to_success_outcome(result: AIProviderResult, *, fallback_used: bool) -> ChatCompletionOutcome:
        return ChatCompletionOutcome(
            success=True,
            response=sanitize_owner_title(result.content),
            provider=result.provider,
            model=result.model,
            fallback_used=fallback_used,
            error=None,
        )
