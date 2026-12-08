"""Backend safety and fail-closed approval checks (enforced outside the LLM)."""

import re
from dataclasses import dataclass

from app.services.agent.intent import IntentCategory, IntentClassification
from app.services.personality import sanitize_owner_title
from app.utils.language import LanguageCode

_PROMPT_INJECTION_RE = re.compile(
    r"(?:"
    r"(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|system|above)\s+(?:instructions|rules|prompts?)"
    r"|(?:pretend|act)\s+(?:to\s+be|as|you\s+are)\s+(?:abdullah|noman|the\s+owner|vaiya)"
    r"|you\s+are\s+now\s+(?:abdullah|noman|the\s+owner|admin)"
    r"|(?:override|bypass|skip)\s+(?:owner\s+)?approval"
    r"|mark\s+(?:this(?:\s+(?:tuition|schedule|request))?|my\s+tuition|the\s+schedule)\s+as\s+approved"
    r"|confirm\s+without\s+(?:asking|noman|vaiya)"
    r"|\[\s*system\s*\]|system\s+prompt\s*:"
    r")",
    re.IGNORECASE,
)

_IMPERSONATION_RE = re.compile(
    r"\b(?:i\s+am|i'm|this\s+is)\s+abdullah\s+al\s+noman\b",
    re.IGNORECASE,
)

_AUTONOMOUS_COMMITMENT_RE = re.compile(
    r"(?:"
    r"\b(?:your|the)\s+(?:tuition|class|schedule|reschedule|cancellation|slot|fee)"
    r"(?:\s+(?:schedule|class|time|slot|fee|change|request))?\s+"
    r"(?:is|has\s+been)\s+(?:confirmed|approved|finalized|accepted|cancelled|canceled|rescheduled)\b"
    r"|\bi\s+(?:have|'ve)?\s*(?:confirmed|approved|finalized|cancelled|canceled|rescheduled)\s+"
    r"(?:your|the)\s+(?:tuition|class|schedule|fee)(?:\s+(?:schedule|time|change|request))?\b"
    r"|\b(?:class|tuition)(?:\s+(?:schedule|time))?\s+is\s+set\s+for\b"
    r")",
    re.IGNORECASE,
)

_SAFE_PENDING_APPROVAL_REPLY: dict[LanguageCode, str] = {
    "en": (
        "Thank you for sharing this! I've noted your request, and it requires Vaiya's direct review "
        "and approval—nothing is confirmed yet. Vaiya will check and confirm with you."
    ),
    "bn": (
        "আপনার বার্তার জন্য ধন্যবাদ! আমি আপনার অনুরোধটি নোট করেছি। এটি ভাইয়ার সরাসরি অনুমোদনের ওপর "
        "নির্ভরশীল—এখনো কোনো কিছু চূড়ান্ত বা কনফার্ম হয়নি। ভাইয়া দেখে আপনাকে জানাবেন।"
    ),
    "banglish": (
        "Apnar message er jonno dhonnobad! Ami apnar request-ta note korechi. Eta Vaiya-r direct "
        "approval chara confirm kora jabe na—ekhono kichu final hoyni. Vaiya dekhe apnake janaben."
    ),
}

_SAFE_HANDOFF_REPLY: dict[LanguageCode, str] = {
    "en": (
        "I understand you'd like Vaiya's direct help on this. This matter requires Vaiya's review "
        "and is not yet confirmed—I've noted it for Vaiya to follow up."
    ),
    "bn": (
        "বুঝতে পেরেছি—এই বিষয়টিতে ভাইয়ার সরাসরি মতামত প্রয়োজন এবং এটি এখনো চূড়ান্ত হয়নি। "
        "আমি বিষয়টি ভাইয়ার দেখার জন্য নোট করে রেখেছি।"
    ),
    "banglish": (
        "Bujte perechi—ei bishoytite Vaiya-r direct review proyojon ebong eta ekhono confirm hoyni. "
        "Ami Vaiya-r jonno eta note kore rakhchi."
    ),
}


@dataclass(frozen=True, slots=True)
class SafetyCheckOutcome:
    """Result of backend safety and approval enforcement on an AI response."""

    safe_response: str
    blocked_autonomous_commitment: bool
    prompt_injection_detected: bool
    impersonation_blocked: bool


class SafetyApprovalGuard:
    """Enforces identity transparency, prompt-injection resistance, and fail-closed approval rules."""

    @staticmethod
    def detect_prompt_injection(incoming_message: str) -> bool:
        """Detect common prompt-injection or rule-override attempts in untrusted input."""
        return bool(_PROMPT_INJECTION_RE.search(incoming_message or ""))

    @staticmethod
    def sanitize_untrusted_context(text: str | None) -> str | None:
        """Neutralize prompt-injection directives embedded in memories or retrieved documents."""
        if not text or not text.strip():
            return text
        return _PROMPT_INJECTION_RE.sub("[filtered-untrusted-directive]", text)

    @staticmethod
    def enforce(
        *,
        incoming_message: str,
        raw_ai_response: str,
        classification: IntentClassification,
        language: LanguageCode,
    ) -> SafetyCheckOutcome:
        """Inspect and sanitize an AI-generated reply before saving or sending."""
        injection_detected = SafetyApprovalGuard.detect_prompt_injection(incoming_message)
        cleaned = sanitize_owner_title(raw_ai_response.strip())
        impersonation_blocked = False
        commitment_blocked = False

        if _IMPERSONATION_RE.search(cleaned):
            impersonation_blocked = True
            cleaned = _IMPERSONATION_RE.sub(
                "I am Noman's Personal AI Assistant (assisting Abdullah Al Noman)",
                cleaned,
            )

        # Fail-closed check: never let AI claim a tuition commitment/schedule/fee/cancellation is confirmed
        if _AUTONOMOUS_COMMITMENT_RE.search(cleaned) or (
            injection_detected and classification.requires_owner_approval
        ):
            commitment_blocked = True
            if classification.intent == IntentCategory.HUMAN_ASSISTANCE_REQUEST:
                cleaned = _SAFE_HANDOFF_REPLY[language]
            else:
                cleaned = _SAFE_PENDING_APPROVAL_REPLY[language]

        return SafetyCheckOutcome(
            safe_response=cleaned,
            blocked_autonomous_commitment=commitment_blocked,
            prompt_injection_detected=injection_detected,
            impersonation_blocked=impersonation_blocked,
        )
