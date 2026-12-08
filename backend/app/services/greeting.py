"""First-contact greeting templates and persistent flag management."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Contact
from app.utils.language import LanguageCode

_LEADING_SALAM_RE = re.compile(
    r"^\s*(?:assalamu\s+alaikum|আসসালামু\s+আলাইকুম)[!.,\s]*",
    re.IGNORECASE,
)


def build_first_greeting(language: LanguageCode, contact_name: str | None = None) -> str:
    """Return the one-time personalized or general first-contact greeting."""
    cleaned_name = contact_name.strip() if contact_name else ""

    if language == "bn":
        if cleaned_name:
            return (
                f"আসসালামু আলাইকুম!\n"
                f"হ্যালো {cleaned_name}, আজ কেমন আছেন? আমি Noman's Personal AI Assistant, "
                f"যাকে তৈরি করেছেন Abdullah Al Noman। আজ আপনাকে কীভাবে সাহায্য করতে পারি?"
            )
        return (
            "আসসালামু আলাইকুম!\n"
            "হ্যালো, আজ কেমন আছেন? আমি Noman's Personal AI Assistant, "
            "যাকে তৈরি করেছেন Abdullah Al Noman। আজ আপনাকে কীভাবে সাহায্য করতে পারি?"
        )

    if language == "banglish":
        if cleaned_name:
            return (
                f"Assalamu Alaikum!\n"
                f"Hey {cleaned_name}, aj kemon achen? Ami Noman's Personal AI Assistant, "
                f"toiri korechen Abdullah Al Noman. Aj apnake kivabe sahajjo korte pari?"
            )
        return (
            "Assalamu Alaikum!\n"
            "Hey, aj kemon achen? Ami Noman's Personal AI Assistant, "
            "toiri korechen Abdullah Al Noman. Aj apnake kivabe sahajjo korte pari?"
        )

    if cleaned_name:
        return (
            f"Assalamu Alaikum!\n"
            f"Hey {cleaned_name}, how are you doing today? I'm Noman's Personal AI Assistant, "
            f"created by Abdullah Al Noman. How can I help you today?"
        )
    return (
        "Assalamu Alaikum!\n"
        "Hey there, how are you doing today? I'm Noman's Personal AI Assistant, "
        "created by Abdullah Al Noman. How can I help you today?"
    )


def strip_duplicate_salam(text: str) -> str:
    """Remove a redundant leading greeting when the system already prepended one."""
    return _LEADING_SALAM_RE.sub("", text, count=1).strip()


class GreetingService:
    """Manages contact lookup and one-time first-contact greeting persistence."""

    @staticmethod
    def get_or_create_contact(
        db: Session,
        *,
        whatsapp_number: str,
        name: str | None = None,
    ) -> Contact:
        """Fetch an existing contact by WhatsApp number or create a new one."""
        normalized_number = whatsapp_number.strip()
        cleaned_name = name.strip() if name and name.strip() else None

        stmt = select(Contact).where(Contact.whatsapp_number == normalized_number)
        contact = db.scalar(stmt)

        if contact is None:
            contact = Contact(
                whatsapp_number=normalized_number,
                name=cleaned_name,
                first_greeting_sent=False,
            )
            db.add(contact)
            db.commit()
            db.refresh(contact)
            return contact

        if cleaned_name and not contact.name:
            contact.name = cleaned_name
            db.commit()
            db.refresh(contact)

        return contact

    @staticmethod
    def mark_greeting_sent(
        db: Session,
        contact: Contact,
        *,
        language: LanguageCode,
    ) -> Contact:
        """Persist first_greeting_sent=True and detected language preference."""
        contact.first_greeting_sent = True
        contact.language_preference = language
        db.add(contact)
        db.commit()
        db.refresh(contact)
        return contact

    @staticmethod
    def update_language_preference(
        db: Session,
        contact: Contact,
        *,
        language: LanguageCode,
    ) -> Contact:
        """Update stored language preference for a returning contact if changed."""
        if contact.language_preference != language:
            contact.language_preference = language
            db.add(contact)
            db.commit()
            db.refresh(contact)
        return contact
