"""Authenticated owner endpoints for dashboard overview, AI/WhatsApp settings, and monitoring."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import require_owner
from app.database.session import get_db
from app.models.entities import (
    ApprovedSchedule,
    AuditLog,
    Contact,
    Message,
    ProviderConfig,
    TuitionRequest,
)
from app.schemas.admin_system import (
    AdminOverviewOut,
    AISettingsOut,
    AISettingsUpdateRequest,
    MonitoringSummaryOut,
    ProviderConfigOut,
    WhatsAppSettingsStatusOut,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/api/admin", tags=["Admin Dashboard"])


def _ensure_default_provider_configs(db: Session, settings: Settings) -> list[ProviderConfig]:
    """Seed non-secret ProviderConfig rows from .env defaults if table is empty."""
    existing = list(
        db.scalars(select(ProviderConfig).order_by(ProviderConfig.priority.asc(), ProviderConfig.id.asc())).all()
    )
    if existing:
        return existing

    defaults = [
        ProviderConfig(
            provider_name="groq",
            model_name=settings.groq_model,
            enabled=settings.ai_primary_provider == "groq" or settings.ai_fallback_provider == "groq",
            priority=1 if settings.ai_primary_provider == "groq" else 2,
            settings_json={"role": "primary" if settings.ai_primary_provider == "groq" else "fallback"},
        ),
        ProviderConfig(
            provider_name="ollama",
            model_name=settings.ollama_model,
            enabled=settings.ollama_enabled,
            priority=1 if settings.ai_primary_provider == "ollama" else 2,
            settings_json={
                "role": "primary" if settings.ai_primary_provider == "ollama" else "fallback",
                "base_url": settings.ollama_base_url,
            },
        ),
    ]
    db.add_all(defaults)
    db.commit()
    for row in defaults:
        db.refresh(row)
    return defaults


@router.get("/overview", response_model=AdminOverviewOut, summary="Dashboard overview metrics")
def get_dashboard_overview(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _owner_id: str = Depends(require_owner),
) -> AdminOverviewOut:
    """Return aggregate counts and non-secret system readiness indicators."""
    total_contacts = db.scalar(select(func.count(Contact.id))) or 0
    total_messages = db.scalar(select(func.count(Message.id))) or 0
    pending_approvals = (
        db.scalar(
            select(func.count(TuitionRequest.id)).where(TuitionRequest.status == "pending_approval")
        )
        or 0
    )
    awaiting_agreement = (
        db.scalar(
            select(func.count(TuitionRequest.id)).where(
                TuitionRequest.status == "awaiting_contact_agreement"
            )
        )
        or 0
    )
    collecting_count = (
        db.scalar(
            select(func.count(TuitionRequest.id)).where(TuitionRequest.status == "collecting")
        )
        or 0
    )
    approved_schedules = (
        db.scalar(
            select(func.count(ApprovedSchedule.id)).where(ApprovedSchedule.status == "confirmed")
        )
        or 0
    )

    wa_configured = bool(
        settings.whatsapp_access_token
        and settings.whatsapp_phone_number_id
        and settings.whatsapp_verify_token
    )

    return AdminOverviewOut(
        total_contacts=total_contacts,
        total_messages=total_messages,
        pending_approvals_count=pending_approvals,
        awaiting_agreement_count=awaiting_agreement,
        approved_schedules_count=approved_schedules,
        active_collecting_count=collecting_count,
        ai_primary_provider=settings.ai_primary_provider,
        ai_fallback_provider=settings.ai_fallback_provider or "none",
        whatsapp_configured=wa_configured,
    )


@router.get("/ai-settings", response_model=AISettingsOut, summary="View non-secret AI settings")
def get_ai_settings(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _owner_id: str = Depends(require_owner),
) -> AISettingsOut:
    """Return provider/model configuration without ever exposing API keys."""
    configs = _ensure_default_provider_configs(db, settings)
    return AISettingsOut(
        primary_provider=settings.ai_primary_provider,
        fallback_provider=settings.ai_fallback_provider or "none",
        request_timeout_seconds=settings.ai_request_timeout_seconds,
        groq_configured=bool(settings.groq_api_key),
        ollama_enabled=settings.ollama_enabled,
        providers=[ProviderConfigOut.model_validate(c) for c in configs],
    )


@router.put("/ai-settings", response_model=AISettingsOut, summary="Update non-secret AI settings")
def update_ai_settings(
    payload: AISettingsUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    owner_id: str = Depends(require_owner),
) -> AISettingsOut:
    """Update non-secret provider/model/priority settings and write an AuditLog."""
    _ensure_default_provider_configs(db, settings)

    for item in payload.providers:
        name = item.provider_name.strip().lower()
        existing = db.scalar(select(ProviderConfig).where(ProviderConfig.provider_name == name))
        if existing is None:
            existing = ProviderConfig(
                provider_name=name,
                model_name=item.model_name.strip(),
                enabled=item.enabled,
                priority=item.priority,
                settings_json=item.settings_json,
            )
            db.add(existing)
        else:
            existing.model_name = item.model_name.strip()
            existing.enabled = item.enabled
            existing.priority = item.priority
            if item.settings_json is not None:
                existing.settings_json = item.settings_json
            db.add(existing)

    db.commit()
    record_audit_log(
        db,
        owner_id=owner_id,
        action="ai_settings_updated",
        target_type="provider_config",
        target_id=",".join(p.provider_name for p in payload.providers),
        metadata={"providers": [p.model_dump() for p in payload.providers]},
    )

    configs = list(
        db.scalars(select(ProviderConfig).order_by(ProviderConfig.priority.asc(), ProviderConfig.id.asc())).all()
    )
    return AISettingsOut(
        primary_provider=settings.ai_primary_provider,
        fallback_provider=settings.ai_fallback_provider or "none",
        request_timeout_seconds=settings.ai_request_timeout_seconds,
        groq_configured=bool(settings.groq_api_key),
        ollama_enabled=settings.ollama_enabled,
        providers=[ProviderConfigOut.model_validate(c) for c in configs],
    )


@router.get(
    "/whatsapp-settings",
    response_model=WhatsAppSettingsStatusOut,
    summary="View non-secret WhatsApp Cloud API readiness",
)
def get_whatsapp_settings_status(
    settings: Settings = Depends(get_settings),
    _owner_id: str = Depends(require_owner),
) -> WhatsAppSettingsStatusOut:
    """Return boolean readiness flags for WhatsApp Cloud API without returning secrets."""
    return WhatsAppSettingsStatusOut(
        api_version=settings.whatsapp_api_version,
        verify_signature=settings.whatsapp_verify_signature,
        has_access_token=bool(settings.whatsapp_access_token),
        has_phone_number_id=bool(settings.whatsapp_phone_number_id),
        has_verify_token=bool(settings.whatsapp_verify_token),
        has_app_secret=bool(settings.whatsapp_app_secret),
        send_timeout_seconds=settings.whatsapp_send_timeout_seconds,
        send_max_retries=settings.whatsapp_send_max_retries,
    )


@router.get("/monitoring", response_model=MonitoringSummaryOut, summary="Usage and error monitoring")
def get_monitoring_summary(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _owner_id: str = Depends(require_owner),
) -> MonitoringSummaryOut:
    """Return message delivery counts, tuition request status counts, and error counts."""
    msg_rows = db.execute(select(Message.status, func.count(Message.id)).group_by(Message.status)).all()
    messages_by_status = {status_name: count for status_name, count in msg_rows}

    req_rows = db.execute(
        select(TuitionRequest.status, func.count(TuitionRequest.id)).group_by(TuitionRequest.status)
    ).all()
    requests_by_status = {status_name: count for status_name, count in req_rows}

    total_tuition = sum(requests_by_status.values())
    failed_deliveries = messages_by_status.get("failed", 0)
    audit_count = db.scalar(select(func.count(AuditLog.id))) or 0

    return MonitoringSummaryOut(
        messages_by_status=messages_by_status,
        total_tuition_requests=total_tuition,
        requests_by_status=requests_by_status,
        failed_deliveries_count=failed_deliveries,
        recent_audit_events_count=audit_count,
        ai_primary_provider=settings.ai_primary_provider,
        ai_fallback_provider=settings.ai_fallback_provider or "none",
    )
