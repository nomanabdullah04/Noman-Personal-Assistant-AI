"""Tests for admin dashboard overview, non-secret settings, monitoring, and session routes."""

import json

from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.main import app


def _admin_settings() -> Settings:
    return Settings(
        admin_username="noman_owner",
        admin_password_hash=SecretStr(hash_password("OwnerDashPass1!")),
        admin_jwt_secret=SecretStr("phase9-admin-jwt-secret"),
        groq_api_key=SecretStr("gsk_secret_must_never_leak"),
        whatsapp_access_token=SecretStr("EAAG_secret_must_never_leak"),
        whatsapp_verify_token=SecretStr("verify_secret_must_never_leak"),
        whatsapp_app_secret=SecretStr("app_secret_must_never_leak"),
        whatsapp_phone_number_id="1234567890",
    )


def _headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/admin/auth/login",
        json={"username": "noman_owner", "password": "OwnerDashPass1!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_admin_system_routes_require_auth() -> None:
    """All dashboard overview/settings/monitoring endpoints fail closed with 401 when unauthenticated."""
    # Note: rely on fresh client via test function if needed; here direct TestClient checks auth gate
    with TestClient(app) as c:
        for path in (
            "/api/admin/auth/me",
            "/api/admin/overview",
            "/api/admin/ai-settings",
            "/api/admin/whatsapp-settings",
            "/api/admin/monitoring",
        ):
            assert c.get(path).status_code == 401


def test_admin_system_endpoints_return_metrics_and_never_expose_secrets(client: TestClient) -> None:
    """Authenticated owner receives overview, settings, and monitoring with zero secrets exposed."""
    app.dependency_overrides[get_settings] = _admin_settings
    headers = _headers(client)

    me_resp = client.get("/api/admin/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["owner_id"] == "noman_owner"

    overview = client.get("/api/admin/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["whatsapp_configured"] is True

    ai_get = client.get("/api/admin/ai-settings", headers=headers)
    assert ai_get.status_code == 200
    assert ai_get.json()["groq_configured"] is True
    assert "gsk_secret_must_never_leak" not in json.dumps(ai_get.json())

    ai_put = client.put(
        "/api/admin/ai-settings",
        headers=headers,
        json={
            "providers": [
                {
                    "provider_name": "groq",
                    "model_name": "openai/gpt-oss-20b",
                    "enabled": True,
                    "priority": 1,
                    "settings_json": {"role": "primary"},
                },
                {
                    "provider_name": "ollama",
                    "model_name": "llama3.2",
                    "enabled": True,
                    "priority": 2,
                    "settings_json": {"role": "fallback"},
                },
            ]
        },
    )
    assert ai_put.status_code == 200
    assert ai_put.json()["providers"][0]["model_name"] == "openai/gpt-oss-20b"

    wa_resp = client.get("/api/admin/whatsapp-settings", headers=headers)
    assert wa_resp.status_code == 200
    wa_data = wa_resp.json()
    assert wa_data["has_access_token"] is True
    assert wa_data["has_app_secret"] is True
    serialized_wa = json.dumps(wa_data)
    assert "EAAG_secret_must_never_leak" not in serialized_wa
    assert "verify_secret_must_never_leak" not in serialized_wa
    assert "app_secret_must_never_leak" not in serialized_wa

    mon_resp = client.get("/api/admin/monitoring", headers=headers)
    assert mon_resp.status_code == 200
    assert "messages_by_status" in mon_resp.json()
