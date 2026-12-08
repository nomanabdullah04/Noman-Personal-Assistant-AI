"""Contact, conversation, and message persistence services with strict contact scoping."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.entities import Contact, Conversation, Message, utc_now


class ContactScopeError(ValueError):
    """Raised when an operation attempts to access or write across contact boundaries."""


class ContactService:
    """Manages Contact, Conversation, and Message rows scoped per contact."""

    @staticmethod
    def get_contact_by_id(db: Session, contact_id: int) -> Contact | None:
        """Fetch a contact by primary key."""
        return db.get(Contact, contact_id)

    @staticmethod
    def get_contact_by_number(db: Session, whatsapp_number: str) -> Contact | None:
        """Fetch a contact by normalized WhatsApp number."""
        return db.scalar(select(Contact).where(Contact.whatsapp_number == whatsapp_number.strip()))

    @staticmethod
    def list_contacts(
        db: Session,
        *,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Contact]:
        """List contacts with optional search by name or WhatsApp number."""
        stmt = select(Contact).order_by(Contact.updated_at.desc(), Contact.id.desc())
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(Contact.name.ilike(pattern), Contact.whatsapp_number.ilike(pattern))
            )
        stmt = stmt.offset(max(0, offset)).limit(min(max(1, limit), 200))
        return list(db.scalars(stmt).all())

    @staticmethod
    def get_or_create_conversation(db: Session, *, contact_id: int) -> Conversation:
        """Return the active conversation thread for a contact, creating one if needed."""
        stmt = (
            select(Conversation)
            .where(Conversation.contact_id == contact_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        )
        conversation = db.scalar(stmt)
        if conversation is not None:
            return conversation

        conversation = Conversation(contact_id=contact_id)
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation

    @staticmethod
    def record_message(
        db: Session,
        *,
        contact_id: int,
        conversation_id: int,
        sender: str,
        message_text: str,
        status: str = "received",
        external_message_id: str | None = None,
    ) -> tuple[Message, bool]:
        """Persist a message after verifying conversation ownership and deduplicating external ID."""
        conversation = db.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.contact_id == contact_id,
            )
        )
        if conversation is None:
            raise ContactScopeError("Conversation does not belong to the specified contact.")

        cleaned_ext_id = (
            external_message_id.strip()
            if external_message_id and external_message_id.strip()
            else None
        )
        if cleaned_ext_id is not None:
            existing = db.scalar(
                select(Message).where(Message.external_message_id == cleaned_ext_id)
            )
            if existing is not None:
                return existing, False

        msg = Message(
            conversation_id=conversation.id,
            sender=sender.strip(),
            message_text=message_text,
            status=status.strip(),
            external_message_id=cleaned_ext_id,
        )
        conversation.updated_at = utc_now()
        db.add(msg)
        db.add(conversation)
        db.commit()
        db.refresh(msg)
        return msg, True

    @staticmethod
    def get_recent_messages(
        db: Session,
        *,
        contact_id: int,
        limit: int = 10,
        exclude_message_id: int | None = None,
    ) -> list[Message]:
        """Fetch recent messages strictly belonging to contact_id in chronological order."""
        stmt = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.contact_id == contact_id)
        )
        if exclude_message_id is not None:
            stmt = stmt.where(Message.id != exclude_message_id)

        stmt = stmt.order_by(Message.timestamp.desc(), Message.id.desc()).limit(max(1, limit))
        rows = list(db.scalars(stmt).all())
        rows.reverse()
        return rows

    @staticmethod
    def list_contact_messages(
        db: Session,
        *,
        contact_id: int,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Message]:
        """List stored conversation history strictly scoped to contact_id."""
        stmt = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.contact_id == contact_id)
            .order_by(Message.timestamp.asc(), Message.id.asc())
            .offset(max(0, offset))
            .limit(min(max(1, limit), 500))
        )
        return list(db.scalars(stmt).all())
