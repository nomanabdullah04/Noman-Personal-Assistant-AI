"""Owner notification service when tuition or schedule requests await Vaiya's review."""

import logging

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import TuitionRequest
from app.services.audit import record_audit_log

logger = logging.getLogger(__name__)


class OwnerNotificationService:
    """Notifies Vaiya via configured webhook/channel and logs notification events safely."""

    @staticmethod
    def notify_pending_request(
        db: Session,
        *,
        req: TuitionRequest,
        reason: str = "pending_approval",
        transport: httpx.BaseTransport | None = None,
    ) -> str:
        """Record an owner notification event and dispatch webhook if configured."""
        settings = get_settings()
        channel = "audit_log"
        webhook_url = (settings.owner_notification_webhook_url or "").strip()

        if webhook_url:
            channel = "webhook"
            payload = {
                "event": "tuition_pending_review",
                "tuition_request_id": req.id,
                "contact_id": req.contact_id,
                "student_name": req.student_name,
                "status": req.status,
                "reason": reason,
            }
            try:
                with httpx.Client(timeout=5.0, transport=transport) as client:
                    client.post(webhook_url, json=payload)
            except httpx.HTTPError as exc:
                logger.warning("Owner webhook notification failed for request %s: %s", req.id, type(exc).__name__)
                channel = "webhook_failed_logged"
        elif (settings.owner_whatsapp_number or "").strip():
            channel = "whatsapp_queued"

        record_audit_log(
            db,
            owner_id="system",
            action="owner_notified_pending_request",
            target_type="tuition_request",
            target_id=req.id,
            metadata={"reason": reason, "channel": channel, "status": req.status},
        )
        return channel
