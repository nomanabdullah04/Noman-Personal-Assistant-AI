"""Tests for central personality prompt, language detection, and one-time greeting persistence."""

import json

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.chat import get_ai_service
from app.main import app
from app.models.entities import Contact
from app.services.ai import AIProviderService, GroqProvider, OllamaProvider
from app.services.personality import CENTRAL_PERSONALITY_RULES, build_system_prompt, sanitize_owner_title
from app.utils.language import detect_language


def _mock_ai_service(reply_by_lang: dict[str, str] | None = None, *, fail: bool = False) -> AIProviderService:
    """Create a deterministic mocked AIProviderService for Phase 3 tests."""
    replies = reply_by_lang or {
        "en": "I can definitely help you with Python recursion!",
        "bn": "অবশ্যই, আমি আপনাকে পাইথন এবং সিএসই বিষয়ে সাহায্য করতে পারি।",
        "banglish": "Oboshshoi! Ami apnake Data Structures bujhte sahajjo korte pari.",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if fail:
            raise httpx.ConnectError("mocked outage", request=request)
        body = json.loads(request.content.decode("utf-8"))
        system_msg = body["messages"][0]["content"]
        assert "Noman's Personal AI Assistant" in system_msg
        assert "Vaiya" in system_msg

        if "Target Reply Language: Respond in natural, polite" in system_msg:
            content = replies["bn"]
        elif "Target Reply Language: Respond in natural, friendly Banglish" in system_msg:
            content = replies["banglish"]
        else:
            content = replies["en"]

        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return AIProviderService(
        providers={
            "groq": GroqProvider(
                api_key="gsk_mock_phase3",
                default_model="openai/gpt-oss-120b",
                transport=httpx.MockTransport(handler),
            ),
            "ollama": OllamaProvider(enabled=False, default_model="llama3.2"),
        },
        primary_provider="groq",
        fallback_provider="",
    )


def test_central_system_prompt_and_owner_title_rules() -> None:
    """Central prompt enforces identity, Vaiya (never Sir), transparency, and languages."""
    assert "Noman's Personal AI Assistant" in CENTRAL_PERSONALITY_RULES
    assert "Abdullah Al Noman" in CENTRAL_PERSONALITY_RULES
    assert "Vaiya" in CENTRAL_PERSONALITY_RULES
    assert "Sir" in CENTRAL_PERSONALITY_RULES
    assert "Never pretend to be" in CENTRAL_PERSONALITY_RULES

    prompt = build_system_prompt(language="bn", contact_name="Tanha", greeting_already_handled=True)
    assert "Target Reply Language:" in prompt
    assert "Current Contact Name: Tanha" in prompt
    assert "Do NOT repeat an introductory greeting" in prompt

    assert sanitize_owner_title("Please ask Noman Sir first.") == "Please ask Noman Vaiya first."
    assert sanitize_owner_title("Sir Isaac Newton discovered gravity.") == "Sir Isaac Newton discovered gravity."


def test_language_detection_for_english_bangla_and_banglish() -> None:
    """Language detector distinguishes English, Bangla script, and Banglish."""
    assert detect_language("Can you explain binary search in Python?") == "en"
    assert detect_language("ভাইয়া, আমার সিএসই অ্যাসাইনমেন্টে একটু সাহায্য লাগবে।") == "bn"
    assert detect_language("Vaiya, ami ekhon Python shikhte chai, help korben?") == "banglish"


def test_new_english_contact_receives_personalized_greeting_once(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """New English contact receives personalized greeting once and persists flag."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service()

    response = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000001",
            "contact_name": "Rafi",
            "message": "Hi, can you explain recursion?",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["language"] == "en"
    assert data["greeting_sent"] is True
    assert "Assalamu Alaikum!" in data["response"]
    assert "Hey Rafi, how are you doing today?" in data["response"]
    assert "Noman's Personal AI Assistant" in data["response"]
    assert "Python recursion" in data["response"]

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000001")
    )
    assert contact is not None
    assert contact.first_greeting_sent is True
    assert contact.language_preference == "en"


def test_new_bangla_contact_receives_personalized_bangla_greeting(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """New Bangla contact receives natural personalized Bangla greeting."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service()

    response = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000002",
            "contact_name": "তানহা",
            "message": "আসসালামু আলাইকুম, পাইথন নিয়ে কিছু প্রশ্ন ছিল।",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["language"] == "bn"
    assert data["greeting_sent"] is True
    assert "আসসালামু আলাইকুম!" in data["response"]
    assert "হ্যালো তানহা" in data["response"]
    assert "Abdullah Al Noman" in data["response"]

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000002")
    )
    assert contact is not None
    assert contact.first_greeting_sent is True
    assert contact.language_preference == "bn"


def test_new_banglish_contact_receives_personalized_banglish_greeting(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """New Banglish contact receives personalized Banglish greeting."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service()

    response = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000003",
            "contact_name": "Sakib",
            "message": "Assalamu Alaikum vaiya, ami Data Structures porbo.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["language"] == "banglish"
    assert data["greeting_sent"] is True
    assert "Hey Sakib, aj kemon achen?" in data["response"]
    assert "Data Structures" in data["response"]

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000003")
    )
    assert contact is not None
    assert contact.first_greeting_sent is True
    assert contact.language_preference == "banglish"


def test_new_unnamed_contact_receives_general_greeting(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """New contact without a name gets general greeting without placeholder artifacts."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service()

    response = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000004",
            "contact_name": "   ",
            "message": "Hello, I have a question about machine learning.",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["greeting_sent"] is True
    assert "Hey there, how are you doing today?" in data["response"]
    assert "[Name]" not in data["response"]

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000004")
    )
    assert contact is not None
    assert contact.name is None
    assert contact.first_greeting_sent is True


def test_returning_contact_does_not_receive_greeting_again(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Returning contact skips the first-contact greeting on subsequent messages."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service()

    first_resp = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000005",
            "contact_name": "Nadia",
            "message": "Hi, nice to meet you!",
        },
    )
    assert first_resp.status_code == 200
    assert first_resp.json()["greeting_sent"] is True
    assert "Hey Nadia, how are you doing today?" in first_resp.json()["response"]

    second_resp = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000005",
            "message": "Can you explain time complexity now?",
        },
    )
    assert second_resp.status_code == 200
    second_data = second_resp.json()
    assert second_data["greeting_sent"] is False
    assert "Hey Nadia, how are you doing today?" not in second_data["response"]
    assert "I'm Noman's Personal AI Assistant" not in second_data["response"]
    assert "Python recursion" in second_data["response"]

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000005")
    )
    assert contact is not None
    assert contact.first_greeting_sent is True


def test_failed_provider_does_not_mark_greeting_sent(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """If AI inference fails, first_greeting_sent stays False so contact is greeted later."""
    app.dependency_overrides[get_ai_service] = lambda: _mock_ai_service(fail=True)

    resp = client.post(
        "/api/chat/test/",
        json={
            "whatsapp_number": "+8801700000006",
            "contact_name": "Tariq",
            "message": "Hello!",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["greeting_sent"] is False

    contact = test_db_session.scalar(
        select(Contact).where(Contact.whatsapp_number == "+8801700000006")
    )
    assert contact is not None
    assert contact.first_greeting_sent is False
