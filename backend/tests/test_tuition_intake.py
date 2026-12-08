"""Tests for Phase 6: conversational tuition intake, incomplete tracking, summary, and pending submission."""

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.chat import get_ai_service
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app
from app.models.entities import ApprovedSchedule, TuitionRequest
from app.services.ai import AIProviderService, GroqProvider, OllamaProvider


def _unused_ai_service() -> AIProviderService:
    """AI service that should not need external calls during deterministic tuition intake."""
    return AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key="gsk_unused",
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(lambda _: httpx.Response(500)),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )


def _admin_settings() -> Settings:
    return Settings(
        admin_username="noman_owner",
        admin_password_hash=SecretStr(hash_password("StrongPass123!")),
        admin_jwt_secret=SecretStr("phase6-test-jwt-secret"),
        admin_token_expire_minutes=60,
    )


def test_incremental_incomplete_to_summary_to_pending_approval_flow(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Collects tuition details 1-2 questions at a time, summarizes, and submits as pending_approval."""
    app.dependency_overrides[get_ai_service] = _unused_ai_service
    number = "+8801799990001"

    r1 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": number,
            "contact_name": "Mrs. Rahman",
            "message": "I need a tutor for HSC Physics and Higher Math.",
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["intent"] == "tuition_inquiry"
    assert d1["tuition_status"] == "collecting"
    assert d1["greeting_sent"] is True
    assert set(d1["missing_fields"]) == {
        "student_name",
        "teaching_mode",
        "preferred_days",
        "preferred_time",
        "location",
    }
    # At most 2 questions asked in this turn (student_name & teaching_mode)
    assert "student's name" in d1["response"].lower()
    assert "online or offline" in d1["response"].lower()
    assert "days of the week" not in d1["response"].lower()

    r2 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": number,
            "message": "Student name: Ayaan, offline in Dhanmondi.",
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["greeting_sent"] is False
    assert d2["tuition_status"] == "collecting"
    assert d2["missing_fields"] == ["preferred_days", "preferred_time"]
    assert "days of the week" in d2["response"].lower()
    assert "time slot" in d2["response"].lower()

    r3 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": number,
            "message": "Sat, Mon, Wed at 5 PM, college: Dhaka College, notes: board exam focus",
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["tuition_status"] == "collecting"
    assert d3["missing_fields"] == []
    assert "summary" in d3["response"].lower()
    assert "Ayaan" in d3["response"]
    assert "Dhaka College" in d3["response"]
    assert "Dhanmondi" in d3["response"]
    assert "Nothing is confirmed until Vaiya approves" in d3["response"]

    r4 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": number,
            "message": "Yes, confirm",
        },
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["tuition_status"] == "pending_approval"
    assert "pending_approval" in d4["response"]
    assert "no schedule or tuition position is confirmed" in d4["response"].lower()

    # Verify DB state: 1 TuitionRequest in pending_approval, 0 ApprovedSchedule rows
    req = test_db_session.get(TuitionRequest, d4["tuition_request_id"])
    assert req is not None
    assert req.status == "pending_approval"
    assert req.student_name == "Ayaan"
    assert req.class_level == "HSC"
    assert req.institution == "Dhaka College"
    assert req.subjects == "Physics, Higher Math"
    assert req.teaching_mode == "offline"
    assert req.location == "Dhanmondi"
    assert req.preferred_days == "Sat, Mon, Wed"
    assert req.preferred_time == "5 PM"
    assert "board exam focus" in (req.notes or "")

    schedules = list(test_db_session.scalars(select(ApprovedSchedule)).all())
    assert schedules == []


def test_complete_online_tuition_request_skips_physical_location_and_allows_owner_inspection(
    client: TestClient,
) -> None:
    """Online tuition sets location=Online automatically and is inspectable by authenticated owner."""
    app.dependency_overrides[get_ai_service] = _unused_ai_service
    app.dependency_overrides[get_settings] = _admin_settings
    number = "+8801799990002"

    r1 = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": number,
            "message": (
                "Vaiya tuition lagbe. Student name: Nabil, Class 10, "
                "Subjects: Mathematics, online, Sun, Tue at 7 PM"
            ),
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["missing_fields"] == []
    assert d1["tuition_status"] == "collecting"
    assert "Online" in d1["response"]

    r2 = client.post(
        "/api/chat/test/",
        json={"whatsapp_number": number, "message": "confirm"},
    )
    assert r2.status_code == 200
    assert r2.json()["tuition_status"] == "pending_approval"
    req_id = r2.json()["tuition_request_id"]

    login = client.post(
        "/api/admin/auth/login",
        json={"username": "noman_owner", "password": "StrongPass123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    list_resp = client.get("/api/admin/tuition-requests?status=pending_approval", headers=headers)
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["id"] == req_id
    assert items[0]["location"] == "Online"
    assert items[0]["missing_fields"] == []

    # Unauthenticated access fails closed
    assert client.get("/api/admin/tuition-requests").status_code == 401
