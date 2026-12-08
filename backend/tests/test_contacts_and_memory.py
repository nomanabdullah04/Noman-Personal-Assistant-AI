"""Tests for contact management, short-term context, memory isolation, and owner controls."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.chat import get_ai_service
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app
from app.models.entities import AuditLog, Contact, ContactMemory
from app.services.ai import AIProviderService, GroqProvider, OllamaProvider
from app.services.contacts import ContactScopeError, ContactService
from app.services.memory import MemoryService, SensitiveMemoryError


def _admin_settings() -> Settings:
    return Settings(
        admin_username="noman_owner",
        admin_password_hash=SecretStr(hash_password("StrongPass123!")),
        admin_jwt_secret=SecretStr("test-jwt-secret-for-phase4-only"),
        admin_token_expire_minutes=60,
    )


def _owner_headers(client: TestClient) -> dict[str, str]:
    login_resp = client.post(
        "/api/admin/auth/login",
        json={"username": "noman_owner", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_contact_memory_and_conversation_isolation_between_contacts(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Contact A's messages and memories must never leak into Contact B's context or queries."""
    captured_prompts_by_number: dict[str, list[str]] = {"A": [], "B": []}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        system_msg = body["messages"][0]["content"]
        user_msg = body["messages"][1]["content"]
        if "FROM_A" in user_msg:
            captured_prompts_by_number["A"].append(system_msg)
        else:
            captured_prompts_by_number["B"].append(system_msg)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Noted, happy to help!"}}]})

    ai_service = AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key="gsk_phase4_mock",
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(handler),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )
    app.dependency_overrides[get_ai_service] = lambda: ai_service

    resp_a1 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801711111111",
            "contact_name": "Arif",
            "message": "FROM_A: I study HSC and I am interested in Machine Learning.",
        },
    )
    assert resp_a1.status_code == 200

    resp_b1 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801722222222",
            "contact_name": "Borna",
            "message": "FROM_B: I am learning Calculus.",
        },
    )
    assert resp_b1.status_code == 200

    resp_a2 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801711111111",
            "message": "FROM_A: Can you suggest next topics?",
        },
    )
    assert resp_a2.status_code == 200

    resp_b2 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801722222222",
            "message": "FROM_B: What should I practice next?",
        },
    )
    assert resp_b2.status_code == 200

    prompt_a2 = captured_prompts_by_number["A"][1]
    prompt_b2 = captured_prompts_by_number["B"][1]

    assert "Machine Learning" in prompt_a2
    assert "FROM_A: I study HSC" in prompt_a2
    assert "Calculus" not in prompt_a2
    assert "FROM_B:" not in prompt_a2
    assert "Borna" not in prompt_a2

    assert "Calculus" in prompt_b2
    assert "FROM_B: I am learning Calculus." in prompt_b2
    assert "Machine Learning" not in prompt_b2
    assert "FROM_A:" not in prompt_b2
    assert "Arif" not in prompt_b2

    contact_a = ContactService.get_contact_by_number(test_db_session, "+8801711111111")
    contact_b = ContactService.get_contact_by_number(test_db_session, "+8801722222222")
    assert contact_a is not None and contact_b is not None

    memories_b = MemoryService.list_memories(test_db_session, contact_id=contact_b.id)
    assert memories_b
    b_mem_id = memories_b[0].id

    assert MemoryService.get_memory_scoped(test_db_session, contact_id=contact_a.id, memory_id=b_mem_id) is None
    assert (
        MemoryService.update_memory_scoped(
            test_db_session, contact_id=contact_a.id, memory_id=b_mem_id, memory_value="hacked"
        )
        is None
    )
    assert MemoryService.delete_memory_scoped(test_db_session, contact_id=contact_a.id, memory_id=b_mem_id) is False


def test_sensitive_information_is_never_stored_in_contact_memory(test_db_session: Session) -> None:
    """Passwords, OTPs, card numbers, NIDs, and tokens are blocked from memory storage."""
    contact = Contact(whatsapp_number="+8801733333333", name="Kamal")
    test_db_session.add(contact)
    test_db_session.commit()
    test_db_session.refresh(contact)

    with pytest.raises(SensitiveMemoryError):
        MemoryService.upsert_memory(
            test_db_session, contact_id=contact.id, memory_key="password", memory_value="123456"
        )

    with pytest.raises(SensitiveMemoryError):
        MemoryService.upsert_memory(
            test_db_session,
            contact_id=contact.id,
            memory_key="note",
            memory_value="4532 1234 5678 9012",
        )

    with pytest.raises(SensitiveMemoryError):
        MemoryService.upsert_memory(
            test_db_session,
            contact_id=contact.id,
            memory_key="note",
            memory_value="my otp is 998877",
        )

    # Automatic extraction also ignores messages containing sensitive strings
    extracted = MemoryService.extract_and_store_safe_facts(
        test_db_session,
        contact=contact,
        message="My name is Kamal and my password is secret123, studying Python",
    )
    assert extracted == []
    assert MemoryService.list_memories(test_db_session, contact_id=contact.id) == []


def test_message_deduplication_and_conversation_ownership_check(test_db_session: Session) -> None:
    """Duplicate external_message_id is ignored and cross-contact conversation writes fail."""
    c1 = Contact(whatsapp_number="+8801744444444", name="One")
    c2 = Contact(whatsapp_number="+8801755555555", name="Two")
    test_db_session.add_all([c1, c2])
    test_db_session.commit()
    test_db_session.refresh(c1)
    test_db_session.refresh(c2)

    conv1 = ContactService.get_or_create_conversation(test_db_session, contact_id=c1.id)
    msg1, created1 = ContactService.record_message(
        test_db_session,
        contact_id=c1.id,
        conversation_id=conv1.id,
        sender="contact",
        message_text="First webhook delivery",
        external_message_id="wamid.abc123",
    )
    msg2, created2 = ContactService.record_message(
        test_db_session,
        contact_id=c1.id,
        conversation_id=conv1.id,
        sender="contact",
        message_text="Duplicate webhook delivery",
        external_message_id="wamid.abc123",
    )
    assert created1 is True
    assert created2 is False
    assert msg1.id == msg2.id

    with pytest.raises(ContactScopeError):
        ContactService.record_message(
            test_db_session,
            contact_id=c2.id,
            conversation_id=conv1.id,
            sender="contact",
            message_text="Cross-contact write attempt",
        )


def test_admin_endpoints_require_auth_and_fail_closed(client: TestClient) -> None:
    """Admin routes fail closed (401) without valid credentials or when auth is unconfigured."""
    # Unconfigured auth -> login fails closed
    app.dependency_overrides[get_settings] = lambda: Settings(
        admin_username=None, admin_password_hash=None, admin_jwt_secret=None
    )
    assert client.post("/api/admin/auth/login", json={"username": "a", "password": "b"}).status_code == 401
    assert client.get("/api/admin/contacts").status_code == 401

    # Configured auth -> bad token rejected, bad password rejected
    app.dependency_overrides[get_settings] = _admin_settings
    assert (
        client.post(
            "/api/admin/auth/login", json={"username": "noman_owner", "password": "wrong"}
        ).status_code
        == 401
    )
    assert (
        client.get("/api/admin/contacts", headers={"Authorization": "Bearer tampered.token.here"}).status_code
        == 401
    )


def test_owner_can_view_edit_delete_memories_with_audit_logs_and_scoping(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Authenticated owner can inspect/edit/delete scoped memories and every change is audited."""
    app.dependency_overrides[get_settings] = _admin_settings
    headers = _owner_headers(client)

    contact_a = Contact(whatsapp_number="+8801766666666", name="Sadia")
    contact_b = Contact(whatsapp_number="+8801777777777", name="Tariq")
    test_db_session.add_all([contact_a, contact_b])
    test_db_session.commit()
    test_db_session.refresh(contact_a)
    test_db_session.refresh(contact_b)

    conv_a = ContactService.get_or_create_conversation(test_db_session, contact_id=contact_a.id)
    ContactService.record_message(
        test_db_session,
        contact_id=contact_a.id,
        conversation_id=conv_a.id,
        sender="contact",
        message_text="Hello Vaiya's assistant",
    )

    list_resp = client.get("/api/admin/contacts?search=Sadia", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["id"] == contact_a.id

    msg_resp = client.get(f"/api/admin/contacts/{contact_a.id}/messages", headers=headers)
    assert msg_resp.status_code == 200
    assert len(msg_resp.json()) == 1
    assert msg_resp.json()[0]["message_text"] == "Hello Vaiya's assistant"

    create_resp = client.post(
        f"/api/admin/contacts/{contact_a.id}/memories",
        headers=headers,
        json={"memory_key": "favorite_subject", "memory_value": "Algorithms"},
    )
    assert create_resp.status_code == 201
    mem_id = create_resp.json()["id"]

    sens_resp = client.post(
        f"/api/admin/contacts/{contact_a.id}/memories",
        headers=headers,
        json={"memory_key": "nid_number", "memory_value": "1999123456789"},
    )
    assert sens_resp.status_code == 400

    # Cross-contact edit/delete via Contact B's URL with Contact A's memory_id must return 404
    cross_edit = client.put(
        f"/api/admin/contacts/{contact_b.id}/memories/{mem_id}",
        headers=headers,
        json={"memory_value": "Tampered"},
    )
    assert cross_edit.status_code == 404

    cross_delete = client.delete(
        f"/api/admin/contacts/{contact_b.id}/memories/{mem_id}",
        headers=headers,
    )
    assert cross_delete.status_code == 404

    edit_resp = client.put(
        f"/api/admin/contacts/{contact_a.id}/memories/{mem_id}",
        headers=headers,
        json={"memory_value": "Graph Algorithms"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["memory_value"] == "Graph Algorithms"

    del_resp = client.delete(
        f"/api/admin/contacts/{contact_a.id}/memories/{mem_id}",
        headers=headers,
    )
    assert del_resp.status_code == 204

    # Confirm Contact A has 0 memories left and audit logs recorded all 3 actions
    mem_list = client.get(f"/api/admin/contacts/{contact_a.id}/memories", headers=headers)
    assert mem_list.status_code == 200
    assert mem_list.json() == []

    audits = list(test_db_session.scalars(select(AuditLog).order_by(AuditLog.id.asc())).all())
    assert [a.action for a in audits] == ["memory_upserted", "memory_updated", "memory_deleted"]
    assert all(a.owner_id == "noman_owner" for a in audits)
