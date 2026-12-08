"""Pydantic schemas for chat test endpoint."""

from pydantic import BaseModel, Field, field_validator


class ChatTestRequest(BaseModel):
    """Input payload for POST /api/chat/test/."""

    message: str = Field(..., min_length=1, max_length=4000, description="User test message")
    language: str | None = Field(
        default=None,
        max_length=32,
        description="Optional language hint (e.g., en, bn, banglish)",
    )
    whatsapp_number: str | None = Field(
        default=None,
        max_length=32,
        description="Optional WhatsApp number to test contact greeting & persistence",
    )
    contact_name: str | None = Field(
        default=None,
        max_length=120,
        description="Optional contact display name for personalized greeting",
    )
    provider: str | None = Field(
        default=None,
        max_length=32,
        description="Optional provider override (e.g., groq or ollama)",
    )
    model: str | None = Field(
        default=None,
        max_length=120,
        description="Optional model override for the selected provider",
    )

    @field_validator("message")
    @classmethod
    def validate_non_blank_message(cls, value: str) -> str:
        """Reject whitespace-only messages."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be blank")
        return stripped


class ChatTestResponse(BaseModel):
    """Safe response returned by POST /api/chat/test/ (never contains secrets)."""

    success: bool
    response: str
    provider: str
    model: str
    language: str | None = None
    greeting_sent: bool = False
    intent: str | None = None
    selected_service: str | None = None
    requires_owner_approval: bool = False
    safety_blocked: bool = False
    fallback_used: bool = False
    error: str | None = None
    tuition_request_id: int | None = None
    tuition_status: str | None = None
    missing_fields: list[str] | None = None
