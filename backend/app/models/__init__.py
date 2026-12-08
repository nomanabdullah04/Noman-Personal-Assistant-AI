"""ORM model exports so Alembic and application code share one Base."""

from app.database.session import Base
from app.models.entities import (
    Approval,
    ApprovedSchedule,
    AuditLog,
    Contact,
    ContactMemory,
    Conversation,
    DocumentChunk,
    KnowledgeDocument,
    Message,
    ProviderConfig,
    TuitionRequest,
)

__all__ = [
    "Approval",
    "ApprovedSchedule",
    "AuditLog",
    "Base",
    "Contact",
    "ContactMemory",
    "Conversation",
    "DocumentChunk",
    "KnowledgeDocument",
    "Message",
    "ProviderConfig",
    "TuitionRequest",
]
