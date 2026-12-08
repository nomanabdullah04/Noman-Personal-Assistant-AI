"""Mocked tests for Phase 8: official WhatsApp Cloud API webhook, retries, dedup, and status."""

import asyncio
import hashlib
import hmac
import json

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.chat import get_ai_service
from app.api.routes.whatsapp import get_whatsapp_client
from app.core.config import Settings, get_settings
from app.main import app
from app.models.entities import Message
from app.services.ai import AIProviderService, GroqProvider, OllamaProvider
from app.services.whatsapp import WhatsAppCloudClient

APP_SECRET = "meta_test_app_secret_123"
VERIFY_TOKEN = "meta_verify_token_xyz"
WA_ACCESS_TOKEN = "EAAG_super_secret_whatsapp_token"


def _wa_settings() -> Settings:
    return Settings(
        whatsapp_verify_token=SecretStr(VERIFY_TOKEN),
        whatsapp_app_secret=SecretStr(APP_SECRET),
        whatsapp_access_token=SecretStr(WA_ACCESS_TOKEN),
        whatsapp_phone_number_id="123456789012345",
        whatsapp_verify_signature=True,
    )


def _sign_body(raw_body: bytes, secret: str = APP_SECRET) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _mock_ai_service() -> AIProviderService:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Recursion solves problems via smaller subproblems."}}]},
        )

    return AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key="gsk_phase8_mock",
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(handler),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )


def _sample_incoming_payload(*, wamid: str = "wamid.in.001", text: str = "Explain recursion") -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA_1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "contacts": [{"wa_id": "8801712345678", "profile": {"name": "Rafi"}}],
                            "messages": [
                                {
                                    "from": "8801712345678",
                                    "id": wamid,
                                    "timestamp": "1765160000",
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def test_webhook_verification_handshake_and_fail_closed(client: TestClient) -> None:
    """GET /api/whatsapp/webhook/ returns hub.challenge only when mode and verify token match."""
    app.dependency_overrides[get_settings] = _wa_settings

    ok = client.get(
        "/api/whatsapp/webhook/",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "challenge_98765",
        },
    )
    assert ok.status_code == 200
    assert ok.text == "challenge_98765"

    bad_token = client.get(
        "/api/whatsapp/webhook/",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "challenge_98765",
        },
    )
    assert bad_token.status_code == 403

    bad_mode = client.get(
        "/api/whatsapp/webhook/",
        params={
            "hub.mode": "unsubscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "challenge_98765",
        },
    )
    assert bad_mode.status_code == 403

    # Unconfigured verify token fails closed
    app.dependency_overrides[get_settings] = lambda: Settings(whatsapp_verify_token=None)
    unconfigured = client.get(
        "/api/whatsapp/webhook/",
        params={"hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "abc"},
    )
    assert unconfigured.status_code == 403


def test_webhook_rejects_invalid_or_missing_signature(client: TestClient) -> None:
    """POST /api/whatsapp/webhook/ enforces X-Hub-Signature-256 over raw body bytes."""
    app.dependency_overrides[get_settings] = _wa_settings
    raw = json.dumps(_sample_incoming_payload()).encode("utf-8")

    missing = client.post("/api/whatsapp/webhook/", content=raw, headers={"Content-Type": "application/json"})
    assert missing.status_code == 403

    tampered = client.post(
        "/api/whatsapp/webhook/",
        content=raw,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert tampered.status_code == 403

    # Valid signature with invalid JSON fails validation cleanly with 422
    bad_json = b'{"object": "unknown"}'
    invalid_payload = client.post(
        "/api/whatsapp/webhook/",
        content=bad_json,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign_body(bad_json)},
    )
    assert invalid_payload.status_code == 422


def test_incoming_webhook_deduplication_reply_and_delivery_status(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Processes incoming message once, skips duplicate webhook, and updates delivery statuses."""
    app.dependency_overrides[get_settings] = _wa_settings
    app.dependency_overrides[get_ai_service] = _mock_ai_service

    sent_payloads: list[dict] = []

    def graph_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == f"Bearer {WA_ACCESS_TOKEN}"
        sent_payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"messages": [{"id": "wamid.out.101"}]})

    wa_client = WhatsAppCloudClient(
        access_token=WA_ACCESS_TOKEN,
        phone_number_id="123456789012345",
        retry_delay_seconds=0.0,
        transport=httpx.MockTransport(graph_handler),
    )
    app.dependency_overrides[get_whatsapp_client] = lambda: wa_client

    raw = json.dumps(_sample_incoming_payload(wamid="wamid.in.555")).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": _sign_body(raw)}

    resp1 = client.post("/api/whatsapp/webhook/", content=raw, headers=headers)
    assert resp1.status_code == 200
    ack1 = resp1.json()
    assert ack1["messages_processed"] == 1
    assert ack1["duplicates_skipped"] == 0
    assert ack1["replies_sent"] == 1
    assert len(sent_payloads) == 1
    assert sent_payloads[0]["to"] == "8801712345678"
    assert "Hey Rafi, how are you doing today?" in sent_payloads[0]["text"]["body"]

    resp2 = client.post("/api/whatsapp/webhook/", content=raw, headers=headers)
    assert resp2.status_code == 200
    ack2 = resp2.json()
    assert ack2["messages_processed"] == 0
    assert ack2["duplicates_skipped"] == 1
    assert ack2["replies_sent"] == 0
    assert len(sent_payloads) == 1

    for next_status in ("delivered", "read", "sent"):
        status_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "statuses": [{"id": "wamid.out.101", "status": next_status}]
                            },
                        }
                    ]
                }
            ],
        }
        s_raw = json.dumps(status_payload).encode("utf-8")
        s_resp = client.post(
            "/api/whatsapp/webhook/",
            content=s_raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign_body(s_raw)},
        )
        assert s_resp.status_code == 200

    outgoing = test_db_session.scalar(
        select(Message).where(Message.external_message_id == "wamid.out.101")
    )
    assert outgoing is not None
    assert outgoing.status == "read"  # Out-of-order 'sent' did not downgrade 'read'


def test_whatsapp_client_retries_transient_errors_and_never_leaks_token() -> None:
    """WhatsAppCloudClient retries HTTP 500/429/timeouts and stops immediately on permanent 400."""
    attempts = 0

    def transient_then_ok(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503, json={"error": "temporary"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.out.retry_ok"}]})

    retry_client = WhatsAppCloudClient(
        access_token=WA_ACCESS_TOKEN,
        phone_number_id="123456789012345",
        max_retries=2,
        retry_delay_seconds=0.0,
        transport=httpx.MockTransport(transient_then_ok),
    )
    res = asyncio.run(retry_client.send_text_message(to="8801712345678", body="Hello"))
    assert res.success is True
    assert res.attempts == 3
    assert res.external_message_id == "wamid.out.retry_ok"

    # Permanent 400 error should not retry and must not leak access token
    bad_attempts = 0

    def permanent_400(_: httpx.Request) -> httpx.Response:
        nonlocal bad_attempts
        bad_attempts += 1
        return httpx.Response(400, json={"error": {"code": 131047, "message": "outside 24h window"}})

    no_retry_client = WhatsAppCloudClient(
        access_token=WA_ACCESS_TOKEN,
        phone_number_id="123456789012345",
        max_retries=2,
        retry_delay_seconds=0.0,
        transport=httpx.MockTransport(permanent_400),
    )
    fail_res = asyncio.run(no_retry_client.send_text_message(to="8801712345678", body="Hello"))
    assert fail_res.success is False
    assert bad_attempts == 1
    assert WA_ACCESS_TOKEN not in (fail_res.error or "")
