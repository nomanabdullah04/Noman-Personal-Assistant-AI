"""Pydantic schemas for admin overview, AI settings, WhatsApp status, and monitoring."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AdminSessionOut(BaseModel):
    """Current authenticated owner session info."""

    owner_id: str
    authenticated: bool = True


class AdminOverviewOut(BaseModel):
    """High-level dashboard metrics (no secrets)."""

    total_contacts: int
    total_messages: int
    pending_approvals_count: int
    awaiting_agreement_count: int
    approved_schedules_count: int
    active_collecting_count: int
    ai_primary_provider: str
    ai_fallback_provider: str
    whatsapp_configured: bool


class ProviderConfigOut(BaseModel):
    """Non-secret AI provider configuration entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    provider_name: str
    model_name: str
    enabled: bool
    priority: int
    settings_json: dict[str, Any] | None = None
    updated_at: datetime


class AISettingsOut(BaseModel):
    """Non-secret AI configuration summary and provider configs."""

    primary_provider: str
    fallback_provider: str
    request_timeout_seconds: float
    groq_configured: bool
    ollama_enabled: bool
    providers: list[ProviderConfigOut]


class AISettingsUpdateItem(BaseModel):
    """Editable non-secret provider configuration."""

    provider_name: str = Field(..., min_length=1, max_length=64)
    model_name: str = Field(..., min_length=1, max_length=120)
    enabled: bool = True
    priority: int = Field(default=1, ge=1, le=100)
    settings_json: dict[str, Any] | None = None


class AISettingsUpdateRequest(BaseModel):
    """Update non-secret provider/model selection and fallback priorities."""

    providers: list[AISettingsUpdateItem] = Field(..., min_length=1, max_length=10)


class WhatsAppSettingsStatusOut(BaseModel):
    """Non-secret WhatsApp Cloud API readiness status (never exposes tokens/secrets)."""

    api_version: str
    verify_signature: bool
    has_access_token: bool
    has_phone_number_id: bool
    has_verify_token: bool
    has_app_secret: bool
    send_timeout_seconds: float
    send_max_retries: int


class MonitoringSummaryOut(BaseModel):
    """Usage counts, delivery status breakdown, and recent error indicators."""

    messages_by_status: dict[str, int]
    total_tuition_requests: int
    requests_by_status: dict[str, int]
    failed_deliveries_count: int
    recent_audit_events_count: int
    ai_primary_provider: str
    ai_fallback_provider: str
