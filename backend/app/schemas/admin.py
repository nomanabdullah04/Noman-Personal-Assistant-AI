"""Pydantic schemas for authenticated owner admin endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AdminLoginRequest(BaseModel):
    """Owner credentials submitted to obtain a Bearer token."""

    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=256)


class AdminTokenResponse(BaseModel):
    """Bearer token response returned on successful owner login."""

    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class ContactOut(BaseModel):
    """Serialized contact profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    whatsapp_number: str
    name: str | None
    first_greeting_sent: bool
    language_preference: str | None
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    """Serialized message belonging to a contact conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender: str
    message_text: str
    timestamp: datetime
    status: str
    external_message_id: str | None


class ContactMemoryCreate(BaseModel):
    """Payload to create or update a contact memory by key."""

    memory_key: str = Field(..., min_length=1, max_length=120)
    memory_value: str = Field(..., min_length=1, max_length=1000)


class ContactMemoryUpdate(BaseModel):
    """Payload to update an existing contact memory's value."""

    memory_value: str = Field(..., min_length=1, max_length=1000)


class ContactMemoryOut(BaseModel):
    """Serialized contact-specific memory."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    memory_key: str
    memory_value: str
    created_at: datetime
    updated_at: datetime
