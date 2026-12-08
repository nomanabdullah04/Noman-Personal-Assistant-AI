"""Mocked unit and API tests for AI providers, fallback logic, and POST /api/chat/test/."""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes.chat import get_ai_service
from app.main import app
from app.services.ai import (
    AIMessage,
    AIProviderConnectionError,
    AIProviderError,
    AIProviderInvalidResponseError,
    AIProviderRateLimitError,
    AIProviderRequest,
    AIProviderService,
    AIProviderTimeoutError,
    GroqProvider,
    OllamaProvider,
)
from app.services.ai.orchestrator import SAFE_UNAVAILABLE_MESSAGE


def _sample_request(model: str | None = None) -> AIProviderRequest:
    return AIProviderRequest(
        messages=[
            AIMessage(role="system", content="You are a helpful assistant."),
            AIMessage(role="user", content="What is Big-O notation?"),
        ],
        model=model,
    )


def test_groq_provider_success() -> None:
    """GroqProvider parses a valid chat completion response without leaking the API key."""
    captured_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("Authorization", ""))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "Big-O measures upper-bound growth."}}
                ]
            },
        )

    provider = GroqProvider(
        api_key="gsk_test_secret_123",
        default_model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(handler),
    )

    result = asyncio.run(provider.generate(_sample_request()))
    assert captured_auth == ["Bearer gsk_test_secret_123"]
    assert result.provider == "groq"
    assert result.model == "openai/gpt-oss-120b"
    assert "Big-O" in result.content
    assert "gsk_test_secret_123" not in result.content


def test_groq_provider_handles_rate_limit_timeout_connection_and_invalid_json() -> None:
    """GroqProvider maps HTTP 429, timeouts, network errors, and malformed JSON cleanly."""

    def rate_limit_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    def bad_json_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    def empty_choices_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    def auth_error_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    secret_key = "gsk_never_expose_me"

    with pytest.raises(AIProviderRateLimitError):
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(rate_limit_handler),
            ).generate(_sample_request())
        )

    with pytest.raises(AIProviderTimeoutError):
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(timeout_handler),
            ).generate(_sample_request())
        )

    with pytest.raises(AIProviderConnectionError):
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(connect_handler),
            ).generate(_sample_request())
        )

    with pytest.raises(AIProviderInvalidResponseError):
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(bad_json_handler),
            ).generate(_sample_request())
        )

    with pytest.raises(AIProviderInvalidResponseError):
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(empty_choices_handler),
            ).generate(_sample_request())
        )

    with pytest.raises(AIProviderError) as exc_info:
        asyncio.run(
            GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(auth_error_handler),
            ).generate(_sample_request())
        )
    assert secret_key not in str(exc_info.value)


def test_ollama_provider_success_and_failures() -> None:
    """OllamaProvider parses /api/chat responses and maps failures safely."""

    def ok_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "Hello from Ollama!"}})

    def bad_payload_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": ""}})

    ok_provider = OllamaProvider(
        enabled=True,
        default_model="llama3.2",
        transport=httpx.MockTransport(ok_handler),
    )
    result = asyncio.run(ok_provider.generate(_sample_request()))
    assert result.provider == "ollama"
    assert result.model == "llama3.2"
    assert result.content == "Hello from Ollama!"

    bad_provider = OllamaProvider(
        enabled=True,
        default_model="llama3.2",
        transport=httpx.MockTransport(bad_payload_handler),
    )
    with pytest.raises(AIProviderInvalidResponseError):
        asyncio.run(bad_provider.generate(_sample_request()))


def test_orchestrator_uses_ollama_fallback_only_when_configured() -> None:
    """Fallback runs only when configured and enabled; otherwise returns a safe error."""
    ollama_calls = 0

    def failing_groq(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate_limit"})

    def working_ollama(_: httpx.Request) -> httpx.Response:
        nonlocal ollama_calls
        ollama_calls += 1
        return httpx.Response(200, json={"message": {"content": "Local fallback reply"}})

    groq = GroqProvider(
        api_key="gsk_secret",
        default_model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(failing_groq),
    )

    # Case 1: Fallback NOT configured -> Ollama must NOT be called.
    ollama_disabled = OllamaProvider(
        enabled=False,
        default_model="llama3.2",
        transport=httpx.MockTransport(working_ollama),
    )
    service_no_fallback = AIProviderService(
        providers={"groq": groq, "ollama": ollama_disabled},
        primary_provider="groq",
        fallback_provider="",
    )
    outcome_no_fb = asyncio.run(service_no_fallback.generate_reply(message="Hi", language="en"))
    assert ollama_calls == 0
    assert outcome_no_fb.success is False
    assert outcome_no_fb.provider == "unavailable"
    assert outcome_no_fb.response == SAFE_UNAVAILABLE_MESSAGE
    assert "gsk_secret" not in (outcome_no_fb.error or "")

    # Case 2: Fallback configured & enabled -> Ollama handles the request.
    ollama_enabled = OllamaProvider(
        enabled=True,
        default_model="llama3.2",
        transport=httpx.MockTransport(working_ollama),
    )
    service_with_fallback = AIProviderService(
        providers={"groq": groq, "ollama": ollama_enabled},
        primary_provider="groq",
        fallback_provider="ollama",
    )
    outcome_fb = asyncio.run(service_with_fallback.generate_reply(message="Hi", language="bn"))
    assert ollama_calls == 1
    assert outcome_fb.success is True
    assert outcome_fb.fallback_used is True
    assert outcome_fb.provider == "ollama"
    assert outcome_fb.model == "llama3.2"
    assert outcome_fb.response == "Local fallback reply"


def test_chat_test_endpoint_success_fallback_and_safe_failure(client: TestClient) -> None:
    """POST /api/chat/test/ returns provider/model metadata without secrets."""
    secret_key = "gsk_super_secret_token"

    def ok_groq(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert "Bangla" in body["messages"][0]["content"]
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Assalamu Alaikum! Ami sahajjo korte pari."}}]},
        )

    service_ok = AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(ok_groq),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )
    app.dependency_overrides[get_ai_service] = lambda: service_ok

    response = client.post(
        "/api/chat/test/",
        json={"message": "Hello, can you help in Bangla?", "language": "bn"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["provider"] == "groq"
    assert data["model"] == "openai/gpt-oss-120b"
    assert data["fallback_used"] is False
    assert "Assalamu Alaikum" in data["response"]
    assert secret_key not in json.dumps(data)

    # Validation check: blank message rejected
    bad_response = client.post("/api/chat/test/", json={"message": "   "})
    assert bad_response.status_code == 422

    # All providers fail -> friendly 503 safe response, no secret leaked
    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down", request=request)

    service_fail = AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key=secret_key,
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(fail_handler),
            ),
            "ollama": OllamaProvider(
                enabled=True,
                default_model="llama3.2",
                transport=httpx.MockTransport(fail_handler),
            ),
        },
        primary_provider="groq",
        fallback_provider="ollama",
    )
    app.dependency_overrides[get_ai_service] = lambda: service_fail

    fail_response = client.post("/api/chat/test/", json={"message": "Test failure"})
    assert fail_response.status_code == 503
    fail_data = fail_response.json()
    assert fail_data["success"] is False
    assert fail_data["provider"] == "unavailable"
    assert fail_data["response"] == SAFE_UNAVAILABLE_MESSAGE
    assert secret_key not in json.dumps(fail_data)
