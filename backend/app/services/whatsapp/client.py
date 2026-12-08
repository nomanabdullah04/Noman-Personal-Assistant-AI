"""Official WhatsApp Cloud API outgoing message client with transient retry handling."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WhatsAppSendResult:
    """Result of sending an outbound message via Meta WhatsApp Cloud API."""

    success: bool
    external_message_id: str | None = None
    error: str | None = None
    attempts: int = 1


class WhatsAppCloudClient:
    """Sends replies through Meta's official Graph API /{phone_number_id}/messages endpoint."""

    def __init__(
        self,
        *,
        access_token: str | None,
        phone_number_id: str | None,
        api_version: str = "v21.0",
        base_url: str = "https://graph.facebook.com",
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.25,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access_token = (access_token or "").strip()
        self._phone_number_id = (phone_number_id or "").strip()
        self._api_version = api_version.strip() or "v21.0"
        self._base_url = base_url.strip().rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._retry_delay_seconds = max(0.0, retry_delay_seconds)
        self._transport = transport

    @classmethod
    def from_settings(cls, settings: Settings) -> "WhatsAppCloudClient":
        """Build a WhatsAppCloudClient strictly from .env-backed Settings."""
        token = (
            settings.whatsapp_access_token.get_secret_value()
            if settings.whatsapp_access_token
            else None
        )
        return cls(
            access_token=token,
            phone_number_id=settings.whatsapp_phone_number_id,
            api_version=settings.whatsapp_api_version,
            base_url=settings.whatsapp_api_base_url,
            timeout_seconds=settings.whatsapp_send_timeout_seconds,
            max_retries=settings.whatsapp_send_max_retries,
        )

    def is_configured(self) -> bool:
        """Return True if access token and phone number ID are available."""
        return bool(self._access_token and self._phone_number_id)

    async def send_text_message(self, *, to: str, body: str) -> WhatsAppSendResult:
        """Send a free-form text reply inside the active 24h window with safe retries."""
        if not self.is_configured():
            return WhatsAppSendResult(
                success=False,
                error="WhatsApp Cloud API credentials are not configured.",
                attempts=0,
            )

        recipient = to.strip()
        text_body = body.strip()
        if not recipient or not text_body:
            return WhatsAppSendResult(
                success=False,
                error="Recipient and message body are required.",
                attempts=0,
            )

        url = f"{self._base_url}/{self._api_version}/{self._phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": text_body},
        }

        total_attempts = 1 + self._max_retries
        last_error = "Unknown WhatsApp Cloud API error."

        for attempt in range(1, total_attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = await client.post(url, headers=headers, json=payload)
            except httpx.TimeoutException:
                last_error = "WhatsApp Cloud API request timed out."
                logger.warning("WhatsApp send timeout on attempt %s/%s", attempt, total_attempts)
            except httpx.RequestError as exc:
                last_error = f"WhatsApp Cloud API connection error ({type(exc).__name__})."
                logger.warning("WhatsApp send network error on attempt %s/%s", attempt, total_attempts)
            else:
                if 200 <= response.status_code < 300:
                    wamid = self._extract_message_id(response)
                    return WhatsAppSendResult(
                        success=True,
                        external_message_id=wamid,
                        attempts=attempt,
                    )

                if response.status_code in {401, 403}:
                    return WhatsAppSendResult(
                        success=False,
                        error="WhatsApp Cloud API authentication failed.",
                        attempts=attempt,
                    )

                if 400 <= response.status_code < 500 and response.status_code != 429:
                    return WhatsAppSendResult(
                        success=False,
                        error=f"WhatsApp Cloud API rejected message (HTTP {response.status_code}).",
                        attempts=attempt,
                    )

                last_error = f"WhatsApp Cloud API transient error (HTTP {response.status_code})."
                logger.warning(
                    "WhatsApp transient HTTP %s on attempt %s/%s",
                    response.status_code,
                    attempt,
                    total_attempts,
                )

            if attempt < total_attempts and self._retry_delay_seconds > 0:
                await asyncio.sleep(self._retry_delay_seconds * attempt)

        return WhatsAppSendResult(
            success=False,
            error=last_error,
            attempts=total_attempts,
        )

    @staticmethod
    def _extract_message_id(response: httpx.Response) -> str | None:
        try:
            data = response.json()
        except ValueError:
            return None
        messages = data.get("messages") if isinstance(data, dict) else None
        if isinstance(messages, list) and messages and isinstance(messages[0], dict):
            msg_id = messages[0].get("id")
            return str(msg_id).strip() if msg_id else None
        return None
