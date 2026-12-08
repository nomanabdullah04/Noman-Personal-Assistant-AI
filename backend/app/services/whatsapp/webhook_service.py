"""Processes verified WhatsApp Cloud API webhook events (messages and delivery statuses)."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Message
from app.schemas.whatsapp import WhatsAppWebhookAck, WhatsAppWebhookPayload
from app.services.ai import AIProviderService
from app.services.chat_service import AssistantChatService
from app.services.contacts import ContactService
from app.services.greeting import GreetingService
from app.services.whatsapp.client import WhatsAppCloudClient

logger = logging.getLogger(__name__)

_STATUS_RANK: dict[str, int] = {
    "queued": 0,
    "received": 0,
    "sent": 1,
    "delivered": 2,
    "read": 3,
}

_UNSUPPORTED_MEDIA_REPLY = (
    "Thank you for reaching out! Right now I only support text messages—please type your "
    "question or tuition details as text and I'll be happy to help."
)


class WhatsAppWebhookService:
    """Handles deduplication, incoming message orchestration, reply sending, and status tracking."""

    def __init__(
        self,
        *,
        ai_service: AIProviderService,
        whatsapp_client: WhatsAppCloudClient,
    ) -> None:
        self._chat_service = AssistantChatService(ai_service)
        self._whatsapp_client = whatsapp_client

    async def process_payload(
        self,
        db: Session,
        *,
        payload: WhatsAppWebhookPayload,
    ) -> WhatsAppWebhookAck:
        """Process all changes in a validated Meta webhook payload."""
        messages_processed = 0
        duplicates_skipped = 0
        statuses_updated = 0
        replies_sent = 0
        replies_failed = 0

        for entry in payload.entry:
            for change in entry.changes:
                if change.field != "messages":
                    continue

                value = change.value
                contact_names = {
                    c.wa_id.strip(): c.profile.name.strip()
                    for c in value.contacts
                    if c.wa_id and c.profile and c.profile.name and c.profile.name.strip()
                }

                for status_event in value.statuses:
                    if self._apply_status_update(
                        db,
                        external_message_id=status_event.id,
                        new_status=status_event.status,
                    ):
                        statuses_updated += 1

                for incoming in value.messages:
                    existing = db.scalar(
                        select(Message).where(Message.external_message_id == incoming.id)
                    )
                    if existing is not None:
                        duplicates_skipped += 1
                        continue

                    sender_number = incoming.from_number.strip()
                    sender_name = contact_names.get(sender_number)

                    if incoming.type == "text" and incoming.text and incoming.text.body.strip():
                        result = await self._chat_service.handle_contact_message(
                            db,
                            whatsapp_number=sender_number,
                            message=incoming.text.body,
                            contact_name=sender_name,
                            external_message_id=incoming.id,
                        )
                        messages_processed += 1
                        reply_text = result.response
                        assistant_msg_id = result.assistant_message_id
                    else:
                        contact = GreetingService.get_or_create_contact(
                            db,
                            whatsapp_number=sender_number,
                            name=sender_name,
                        )
                        conversation = ContactService.get_or_create_conversation(
                            db, contact_id=contact.id
                        )
                        ContactService.record_message(
                            db,
                            contact_id=contact.id,
                            conversation_id=conversation.id,
                            sender="contact",
                            message_text=f"[{incoming.type} message]",
                            status="received",
                            external_message_id=incoming.id,
                        )
                        saved_reply, _ = ContactService.record_message(
                            db,
                            contact_id=contact.id,
                            conversation_id=conversation.id,
                            sender="assistant",
                            message_text=_UNSUPPORTED_MEDIA_REPLY,
                            status="queued",
                        )
                        messages_processed += 1
                        reply_text = _UNSUPPORTED_MEDIA_REPLY
                        assistant_msg_id = saved_reply.id

                    send_result = await self._whatsapp_client.send_text_message(
                        to=sender_number,
                        body=reply_text,
                    )
                    if assistant_msg_id is not None:
                        self._update_outgoing_message_delivery(
                            db,
                            message_id=assistant_msg_id,
                            external_message_id=send_result.external_message_id,
                            sent_ok=send_result.success,
                        )

                    if send_result.success:
                        replies_sent += 1
                    else:
                        replies_failed += 1
                        logger.warning(
                            "Failed to deliver WhatsApp reply after %s attempt(s): %s",
                            send_result.attempts,
                            send_result.error,
                        )

        return WhatsAppWebhookAck(
            status="ok",
            messages_processed=messages_processed,
            duplicates_skipped=duplicates_skipped,
            statuses_updated=statuses_updated,
            replies_sent=replies_sent,
            replies_failed=replies_failed,
        )

    @staticmethod
    def _apply_status_update(
        db: Session,
        *,
        external_message_id: str,
        new_status: str,
    ) -> bool:
        """Update delivery status on an outgoing message without regressing progress."""
        msg = db.scalar(select(Message).where(Message.external_message_id == external_message_id))
        if msg is None:
            return False

        current_rank = _STATUS_RANK.get(msg.status, -1)
        new_rank = _STATUS_RANK.get(new_status, -1)

        if new_status in {"failed", "deleted", "warning"} or new_rank >= current_rank:
            msg.status = new_status
            db.add(msg)
            db.commit()
            return True
        return False

    @staticmethod
    def _update_outgoing_message_delivery(
        db: Session,
        *,
        message_id: int,
        external_message_id: str | None,
        sent_ok: bool,
    ) -> None:
        """Persist outbound Graph API message ID and delivery status."""
        msg = db.get(Message, message_id)
        if msg is None:
            return
        msg.status = "sent" if sent_ok else "failed"
        if external_message_id:
            msg.external_message_id = external_message_id
        db.add(msg)
        db.commit()
