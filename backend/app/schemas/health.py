"""Health check response schema."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Structured response returned by GET /health."""

    status: str
    app_name: str
    version: str
    environment: str
    database_backend: str
    database_connected: bool
