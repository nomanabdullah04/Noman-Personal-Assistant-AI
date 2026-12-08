"""Official WhatsApp Business Platform / Cloud API webhook endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.routes.chat import get_ai_service
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.whatsapp import WhatsAppWebhookAck, WhatsAppWebhookPayload
from app.services.ai import AIProviderService
from app.services.whatsapp import (
    WhatsAppCloudClient,
    WhatsAppWebhookService,
    verify_webhook_challenge,
    verify_x_hub_signature_256,
)

router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp Cloud API"])


def get_whatsapp_client(settings: Settings = Depends(get_settings)) -> WhatsAppCloudClient:
    """Dependency constructing the official Graph API WhatsApp client from .env settings."""
    return WhatsAppCloudClient.from_settings(settings)


@router.get(
    "/webhook/",
    response_class=PlainTextResponse,
    summary="Verify WhatsApp webhook subscription",
    description="Handles Meta's hub.mode/hub.verify_token/hub.challenge verification handshake.",
)
def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> PlainTextResponse:
    """Validate Meta webhook verification request and return hub.challenge."""
    expected = (
        settings.whatsapp_verify_token.get_secret_value()
        if settings.whatsapp_verify_token
        else None
    )
    challenge = verify_webhook_challenge(
        mode=hub_mode,
        token=hub_verify_token,
        challenge=hub_challenge,
        expected_token=expected,
    )
    return PlainTextResponse(content=challenge, status_code=status.HTTP_200_OK)


@router.post(
    "/webhook/",
    response_model=WhatsAppWebhookAck,
    summary="Receive WhatsApp Cloud API webhook events",
    description="Verifies X-Hub-Signature-256, validates payload, deduplicates, runs AI agent, and sends replies.",
)
async def receive_whatsapp_webhook(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ai_service: AIProviderService = Depends(get_ai_service),
    whatsapp_client: WhatsAppCloudClient = Depends(get_whatsapp_client),
) -> WhatsAppWebhookAck:
    """Verify authenticity, parse webhook payload, process messages/statuses, and return ack."""
    raw_body = await request.body()

    must_verify_sig = settings.whatsapp_verify_signature or settings.app_env.strip().lower() == "production"
    if must_verify_sig:
        app_secret = (
            settings.whatsapp_app_secret.get_secret_value()
            if settings.whatsapp_app_secret
            else None
        )
        verify_x_hub_signature_256(
            raw_body=raw_body,
            signature_header=request.headers.get("X-Hub-Signature-256"),
            app_secret=app_secret,
        )

    try:
        payload = WhatsAppWebhookPayload.model_validate_json(raw_body)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid WhatsApp webhook payload.",
        ) from exc

    service = WhatsAppWebhookService(ai_service=ai_service, whatsapp_client=whatsapp_client)
    return await service.process_payload(db, payload=payload)
