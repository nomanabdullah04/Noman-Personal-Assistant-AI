"""End-to-end acceptance tests covering all 12 phases and SRS Section 12 criteria."""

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
from app.core.security import hash_password
from app.main import app
from app.models.entities import ApprovedSchedule, Contact, Message, TuitionRequest
from app.services.ai import AIProviderService, GroqProvider, OllamaProvider
from app.services.whatsapp import WhatsAppCloudClient

APP_SECRET = "e2e_app_secret_123"
VERIFY_TOKEN = "e2e_verify_token_123"
WA_TOKEN = "EAAG_e2e_secret_token"


def _e2e_settings() -> Settings:
    return Settings(
        admin_username="noman_vaiya",
        admin_password_hash=SecretStr(hash_password("E2EOwnerPass!1")),
        admin_jwt_secret=SecretStr("e2e-jwt-secret-key"),
        whatsapp_access_token=SecretStr(WA_TOKEN),
        whatsapp_phone_number_id="999888777",
        whatsapp_verify_token=SecretStr(VERIFY_TOKEN),
        whatsapp_app_secret=SecretStr(APP_SECRET),
        whatsapp_verify_signature=True,
    )


def _sign(raw: bytes) -> str:
    return "sha256=" + hmac.new(APP_SECRET.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def _e2e_ai_service() -> AIProviderService:
    def groq_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        user_text = body["messages"][1]["content"]
        if "binary search" in user_text.lower():
            reply = "Binary search runs in O(log n) time on sorted arrays."
        elif "python" in user_text.lower() or "traceback" in user_text.lower():
            reply = "Check the line number in your Python traceback and verify variable types."
        else:
            reply = "Happy to help! Let me know what question you have."
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    return AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key="gsk_e2e_mock",
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(groq_handler),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )


def test_full_end_to_end_academic_programming_tuition_whatsapp_and_owner_workflow(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Exercises academic/programming help, greeting, WhatsApp webhook, tuition approval, and dashboard."""
    app.dependency_overrides[get_settings] = _e2e_settings
    app.dependency_overrides[get_ai_service] = _e2e_ai_service

    outbound_messages: list[dict] = []

    def graph_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        outbound_messages.append(payload)
        return httpx.Response(200, json={"messages": [{"id": f"wamid.out.{len(outbound_messages)}"}]})

    app.dependency_overrides[get_whatsapp_client] = lambda: WhatsAppCloudClient(
        access_token=WA_TOKEN,
        phone_number_id="999888777",
        retry_delay_seconds=0.0,
        transport=httpx.MockTransport(graph_handler),
    )

    wa_academic = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "contacts": [{"wa_id": "8801811112222", "profile": {"name": "Tahmid"}}],
                            "messages": [
                                {
                                    "from": "8801811112222",
                                    "id": "wamid.in.e2e.1",
                                    "type": "text",
                                    "text": {"body": "Can you explain binary search time complexity?"},
                                }
                            ],
                        },
                    }
                ]
            }
        ],
    }
    raw1 = json.dumps(wa_academic).encode("utf-8")
    r1 = client.post(
        "/api/whatsapp/webhook/",
        content=raw1,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(raw1)},
    )
    assert r1.status_code == 200
    assert r1.json()["replies_sent"] == 1
    assert "Hey Tahmid, how are you doing today?" in outbound_messages[0]["text"]["body"]
    assert "O(log n)" in outbound_messages[0]["text"]["body"]

    wa_prog = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "contacts": [{"wa_id": "8801811112222", "profile": {"name": "Tahmid"}}],
                            "messages": [
                                {
                                    "from": "8801811112222",
                                    "id": "wamid.in.e2e.2",
                                    "type": "text",
                                    "text": {"body": "How do I fix a Python traceback error?"},
                                }
                            ],
                        },
                    }
                ]
            }
        ],
    }
    raw2 = json.dumps(wa_prog).encode("utf-8")
    r2 = client.post(
        "/api/whatsapp/webhook/",
        content=raw2,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": _sign(raw2)},
    )
    assert r2.status_code == 200
    assert "Hey Tahmid" not in outbound_messages[1]["text"]["body"]
    assert "Python traceback" in outbound_messages[1]["text"]["body"]

    r_intake = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "8801811112222",
            "message": (
                "Tuition lagbe: Student name: Tahmid, HSC, Subjects: Physics, "
                "online, Sat, Mon at 6 PM"
            ),
        },
    )
    assert r_intake.status_code == 200
    assert r_intake.json()["missing_fields"] == []
    assert r_intake.json()["tuition_status"] == "collecting"

    r_submit = client.post(
        "/api/chat/test/",
        json={"whatsapp_number": "8801811112222", "message": "confirm"},
    )
    assert r_submit.status_code == 200
    assert r_submit.json()["tuition_status"] == "pending_approval"
    req_id = r_submit.json()["tuition_request_id"]

    login = client.post(
        "/api/admin/auth/login",
        json={"username": "noman_vaiya", "password": "E2EOwnerPass!1"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    overview = client.get("/api/admin/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["total_contacts"] == 1
    assert overview.json()["pending_approvals_count"] == 1

    approve = client.post(
        f"/api/admin/tuition-requests/{req_id}/decision",
        headers=headers,
        json={"decision": "approve", "comments": "Approved by Vaiya."},
    )
    assert approve.status_code == 200
    assert approve.json()["tuition_request"]["status"] == "approved"
    assert approve.json()["approved_schedule"]["status"] == "confirmed"

    # Verify DB final integrity
    contact = test_db_session.scalar(select(Contact).where(Contact.whatsapp_number == "8801811112222"))
    assert contact is not None and contact.first_greeting_sent is True
    assert len(list(test_db_session.scalars(select(ApprovedSchedule)).all())) == 1
    assert len(list(test_db_session.scalars(select(Message)).all())) >= 4
    req = test_db_session.get(TuitionRequest, req_id)
    assert req is not None and req.status == "approved"
