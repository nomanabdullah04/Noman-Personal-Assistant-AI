"""Fail-closed webhook token and X-Hub-Signature-256 verification helpers."""

import hashlib
import hmac

from fastapi import HTTPException, status


def verify_webhook_challenge(
    *,
    mode: str | None,
    token: str | None,
    challenge: str | None,
    expected_token: str | None,
) -> str:
    """Verify Meta webhook subscription handshake and return hub.challenge."""
    configured = (expected_token or "").strip()
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook verification token is not configured.",
        )

    if mode != "subscribe" or not token or not challenge:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid webhook verification parameters.",
        )

    if not hmac.compare_digest(token, configured):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook verification token mismatch.",
        )

    return challenge


def verify_x_hub_signature_256(
    *,
    raw_body: bytes,
    signature_header: str | None,
    app_secret: str | None,
) -> None:
    """Verify Meta X-Hub-Signature-256 HMAC-SHA256 signature over raw request bytes."""
    secret = (app_secret or "").strip()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="WhatsApp App Secret is not configured.",
        )

    if not signature_header or not signature_header.startswith("sha256="):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or malformed X-Hub-Signature-256 header.",
        )

    provided_hex = signature_header[len("sha256="):].strip().lower()
    expected_hex = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(provided_hex, expected_hex):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Hub-Signature-256 signature.",
        )
