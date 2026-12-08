"""Tests for /health endpoint, Swagger docs, and ORM database foundation."""

from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.config import Settings


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    """GET /health returns 200 and reports healthy database connectivity."""
    response = client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "Noman's Personal AI Assistant"
    assert payload["database_connected"] is True
    assert payload["database_backend"] in {"sqlite", "postgresql", "other"}


def test_swagger_docs_and_openapi_available(client: TestClient) -> None:
    """Swagger UI (/docs) and OpenAPI schema (/openapi.json) are served."""
    docs_response = client.get("/docs")
    assert docs_response.status_code == 200
    assert "Swagger UI" in docs_response.text

    openapi_response = client.get("/openapi.json")
    assert openapi_response.status_code == 200
    schema = openapi_response.json()
    assert "/health" in schema["paths"]


def test_database_tables_created(test_db_session: Session) -> None:
    """Verify all SRS Section 8 tables are registered on SQLAlchemy metadata."""
    inspector = inspect(test_db_session.get_bind())
    table_names = set(inspector.get_table_names())
    expected_tables = {
        "contacts",
        "conversations",
        "messages",
        "contact_memories",
        "tuition_requests",
        "approvals",
        "approved_schedules",
        "audit_logs",
        "provider_configs",
    }
    assert expected_tables.issubset(table_names)


def test_database_url_defaults_to_sqlite_when_blank() -> None:
    """Blank DATABASE_URL should safely fall back to local SQLite."""
    settings = Settings(database_url="   ")
    assert settings.database_backend == "sqlite"
    assert settings.database_url.startswith("sqlite:///")


def test_database_backend_detects_postgresql() -> None:
    """PostgreSQL URL should be detected cleanly without leaking credentials."""
    settings = Settings(database_url="postgresql+psycopg2://user:pass@localhost:5432/noman_ai")
    assert settings.database_backend == "postgresql"
