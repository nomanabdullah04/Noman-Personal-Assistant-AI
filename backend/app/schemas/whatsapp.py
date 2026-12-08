"""Pydantic schemas for official Meta WhatsApp Cloud API webhooks."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WhatsAppProfile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None


class WhatsAppContactInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    wa_id: str
    profile: WhatsAppProfile | None = None


class WhatsAppTextBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    body: str


class WhatsAppIncomingMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, max_length=128)
    from_number: str = Field(..., alias="from", min_length=3, max_length=32)
    timestamp: str | None = None
    type: str = "text"
    text: WhatsAppTextBody | None = None


class WhatsAppStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., min_length=1, max_length=128)
    status: Literal["sent", "delivered", "read", "failed", "deleted", "warning"]
    timestamp: str | None = None
    recipient_id: str | None = None


class WhatsAppChangeValue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    messaging_product: str | None = None
    contacts: list[WhatsAppContactInfo] = Field(default_factory=list)
    messages: list[WhatsAppIncomingMessage] = Field(default_factory=list)
    statuses: list[WhatsAppStatusUpdate] = Field(default_factory=list)


class WhatsAppChange(BaseModel):
    model_config = ConfigDict(extra="ignore")

    field: str = "messages"
    value: WhatsAppChangeValue


class WhatsAppEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    changes: list[WhatsAppChange] = Field(default_factory=list)


class WhatsAppWebhookPayload(BaseModel):
    """Top-level webhook event envelope sent by Meta Cloud API."""

    model_config = ConfigDict(extra="ignore")

    object: Literal["whatsapp_business_account"]
    entry: list[WhatsAppEntry] = Field(default_factory=list)


class WhatsAppWebhookAck(BaseModel):
    """Safe processing summary returned to webhook caller (no secrets)."""

    status: str = "ok"
    messages_processed: int = 0
    duplicates_skipped: int = 0
    statuses_updated: int = 0
    replies_sent: int = 0
    replies_failed: int = 0
