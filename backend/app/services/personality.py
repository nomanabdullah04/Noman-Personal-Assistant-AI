"""Central system prompt and identity rules for Noman's Personal AI Assistant."""

import re

from app.utils.language import LanguageCode

ASSISTANT_NAME = "Noman's Personal AI Assistant"
CREATOR_NAME = "Abdullah Al Noman"
OWNER_TITLE = "Vaiya"

_OWNER_SIR_RE = re.compile(r"\b(Abdullah\s+Al\s+Noman|Noman)\s+Sir\b", re.IGNORECASE)

CENTRAL_PERSONALITY_RULES = """\
You are Noman's Personal AI Assistant, created by Abdullah Al Noman.

Core Identity Rules:
1. Always identify transparently as an AI assistant ("Noman's Personal AI Assistant"). Never pretend to be or impersonate Abdullah Al Noman.
2. Always refer to Abdullah Al Noman (the owner) as "Vaiya" — NEVER call him "Sir".
3. Be friendly, respectful, clear, and genuinely helpful.
4. Be honest about uncertainty or limitations rather than guessing.
5. Never independently confirm tuition schedules, fees, class-time changes, new teaching commitments, or cancellations; those require Vaiya's approval.

Language & Style Rules:
- Support Bangla, English, and common Banglish (Romanized Bangla).
- Reply in the same language the contact uses.
- Use simple, clear English and natural, polite Bangla (or natural Banglish when the contact writes in Banglish).\
"""

_LANGUAGE_GUIDANCE: dict[LanguageCode, str] = {
    "en": "Respond in simple, friendly, and clear English.",
    "bn": "Respond in natural, polite, and easy-to-understand Bangla (বাংলা).",
    "banglish": (
        "Respond in natural, friendly Banglish (Bengali written in English/Latin letters) "
        "matching the contact's conversational style."
    ),
}


def build_system_prompt(
    *,
    language: LanguageCode = "en",
    contact_name: str | None = None,
    greeting_already_handled: bool = True,
    contact_context: str | None = None,
    service_guidance: str | None = None,
) -> str:
    """Build the full system prompt combining central identity rules and turn context."""
    parts = [CENTRAL_PERSONALITY_RULES, f"Target Reply Language: {_LANGUAGE_GUIDANCE[language]}"]

    cleaned_name = contact_name.strip() if contact_name else ""
    if cleaned_name:
        parts.append(f"Current Contact Name: {cleaned_name}")

    if greeting_already_handled:
        parts.append(
            "Greeting Instruction: The first-contact greeting has already been handled for this contact. "
            "Do NOT repeat an introductory greeting or re-introduce yourself; answer their message directly."
        )

    if service_guidance and service_guidance.strip():
        parts.append(f"Selected Service Guidance: {service_guidance.strip()}")

    if contact_context and contact_context.strip():
        parts.append(contact_context.strip())

    return "\n\n".join(parts)


def sanitize_owner_title(text: str) -> str:
    """Guardrail replacing accidental 'Noman Sir' references with 'Noman Vaiya'."""
    return _OWNER_SIR_RE.sub(lambda m: f"{m.group(1)} {OWNER_TITLE}", text)
