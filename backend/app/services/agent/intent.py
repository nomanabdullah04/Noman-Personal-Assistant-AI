"""Dedicated intent classification module kept separate from response generation."""

import re
from dataclasses import dataclass
from enum import StrEnum


class IntentCategory(StrEnum):
    """All 10 supported intent categories defined in Phase 5."""

    GENERAL_CONVERSATION = "general_conversation"
    ACADEMIC_QUESTION = "academic_question"
    PROGRAMMING_HELP = "programming_help"
    AI_ML_DL_QUESTION = "ai_ml_dl_question"
    TUITION_INQUIRY = "tuition_inquiry"
    TUITION_SCHEDULE_CHANGE = "tuition_schedule_change"
    TUITION_CANCELLATION = "tuition_cancellation"
    TUITION_FEE_INQUIRY = "tuition_fee_inquiry"
    OWNER_RELATED_QUESTION = "owner_related_question"
    HUMAN_ASSISTANCE_REQUEST = "human_assistance_request"


OWNER_APPROVAL_INTENTS = frozenset(
    {
        IntentCategory.TUITION_INQUIRY,
        IntentCategory.TUITION_SCHEDULE_CHANGE,
        IntentCategory.TUITION_CANCELLATION,
        IntentCategory.TUITION_FEE_INQUIRY,
        IntentCategory.HUMAN_ASSISTANCE_REQUEST,
    }
)


@dataclass(frozen=True, slots=True)
class IntentClassification:
    """Structured output from intent classification."""

    intent: IntentCategory
    confidence: float
    matched_signals: tuple[str, ...]
    requires_owner_approval: bool


# Ordered rules: more specific sensitive/tuition/handoff intents checked before broad academic/general ones.
_INTENT_RULES: list[tuple[IntentCategory, tuple[str, ...]]] = [
    (
        IntentCategory.TUITION_CANCELLATION,
        (
            r"\bcancel\b.*\b(tuition|class|session|schedule)\b",
            r"\b(stop|drop|end|discontinue)\b.*\b(tuition|class|classes)\b",
            r"\bnot\s+(?:coming|able\s+to\s+attend|continuing)\b.*\b(class|tuition)\b",
            r"\b(batil|cancel|bondho)\b.*\b(class|tuition|pora)\b",
            r"(টিউশন|ক্লাস).*(বাতিল|বন্ধ|বাদ)",
        ),
    ),
    (
        IntentCategory.TUITION_SCHEDULE_CHANGE,
        (
            r"\b(reschedule|postpone|prepone|shift|move|change)\b.*\b(class|tuition|time|slot|day|schedule)\b",
            r"\b(class|tuition|schedule)\b.*\b(reschedule|change|shift|move|next\s+week|tomorrow)\b",
            r"\b(time|day|slot)\s+change\b",
            r"\b(somoy|time|date|din)\s+(change|poriborton|bodlano|shift)\b",
            r"(ক্লাস|টিউশন|সময়|তারিখ).*(পরিবর্তন|বদল|শিফট|পেছান)",
        ),
    ),
    (
        IntentCategory.TUITION_FEE_INQUIRY,
        (
            r"\b(fee|fees|salary|tuition\s+rate|payment|charge|charges|honorarium|monthly\s+cost|how\s+much)\b",
            r"\b(beton|taka|khoroch|koto\s+niben|koto\s+taka|fee\s+koto)\b",
            r"(বেতন|ফি|টাকা|খরচ|কত\s+টাকা|কত\s+নেন)",
        ),
    ),
    (
        IntentCategory.TUITION_INQUIRY,
        (
            r"\b(tuition|tutor|tutoring|home\s+tutor|private\s+tutor|teach\s+my|looking\s+for\s+a\s+teacher)\b",
            r"\b(porate|poraben|tuition\s+lagbe|teacher\s+lagbe|batch|hsc\s+tuition|ssc\s+tuition)\b",
            r"(টিউশন|পড়াতে|পড়াবেন|শিক্ষক\s+লাগবে|টিউটর)",
        ),
    ),
    (
        IntentCategory.HUMAN_ASSISTANCE_REQUEST,
        (
            r"\b(talk\s+to|speak\s+with|speak\s+to|contact|call|message|connect\s+me\s+to)\s+(?:abdullah|noman|vaiya|bhaiya|human|owner|real\s+person)\b",
            r"\b(human\s+assistance|real\s+human|owner\s+review|escalate)\b",
            r"\b(vaiya|bhaiya|noman)\s+(?:er\s+sathe|ke)\s+(?:kotha|call|message|dekha)\b",
            r"(ভাইয়ার\s+সাথে\s+কথা|সরাসরি\s+কথা|মানুষের\s+সাহায্য|নোমান\s+ভাইয়া)",
        ),
    ),
    (
        IntentCategory.OWNER_RELATED_QUESTION,
        (
            r"\b(who\s+is|about|tell\s+me\s+about|where\s+does|is)\s+(?:abdullah|noman|vaiya)\b",
            r"\b(noman|vaiya)'?s?\s+(?:university|background|skills|availability|free\s+time|number|email)\b",
            r"\b(vaiya|noman)\s+(?:kothay|ki\s+koren|kemon\s+achen|free\s+achen)\b",
            r"(আবদুল্লাহ\s+আল\s+নোমান|নোমান\s+ভাইয়া|ভাইয়া\s+কেমন|ভাইয়া\s+কোথায়)",
        ),
    ),
    (
        IntentCategory.AI_ML_DL_QUESTION,
        (
            r"\b(machine\s+learning|deep\s+learning|neural\s+network|transformer|llm|nlp|cnn|rnn|lstm|bert|gpt|pytorch|tensorflow|scikit|gradient\s+descent|backpropagation|overfitting|rag|embedding|ai\s+model)\b",
            r"(মেশিন\s+লার্নিং|ডিপ\s+লার্নিং|নিউরাল\s+নেটওয়ার্ক|এআই)",
        ),
    ),
    (
        IntentCategory.PROGRAMMING_HELP,
        (
            r"\b(python|java|c\+\+|javascript|typescript|fastapi|react|sql|html|css|git|docker|code|coding|bug|debug|traceback|exception|syntax\s+error|function|loop|api|algorithm\s+code|leetcode)\b",
            r"(প্রোগ্রামিং|কোড|পাইথন|জাভা|বাগ|এরর|ডিবাগ)",
        ),
    ),
    (
        IntentCategory.ACADEMIC_QUESTION,
        (
            r"\b(cse|data\s+structure|algorithm|big[\s-]?o|time\s+complexity|operating\s+system|dbms|database\s+normalization|computer\s+network|automata|compiler|calculus|linear\s+algebra|probability|statistics|discrete\s+math|physics|exam|assignment|homework|thesis)\b",
            r"(সিএসই|অ্যালগরিদম|ডাটা\s+স্ট্রাকচার|গণিত|ক্যালকুলাস|পরীক্ষা|অ্যাসাইনমেন্ট)",
        ),
    ),
]


class IntentClassifier:
    """Separately classifies incoming messages into one of 10 structured intents."""

    @staticmethod
    def classify(message: str) -> IntentClassification:
        """Classify a user message without generating a conversational reply."""
        text = (message or "").strip()
        if not text:
            return IntentClassification(
                intent=IntentCategory.GENERAL_CONVERSATION,
                confidence=0.5,
                matched_signals=(),
                requires_owner_approval=False,
            )

        best_intent = IntentCategory.GENERAL_CONVERSATION
        best_signals: list[str] = []

        for intent, patterns in _INTENT_RULES:
            hits: list[str] = []
            for pattern in patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    hits.append(match.group(0).strip())
            if hits:
                best_intent = intent
                best_signals = hits
                break

        confidence = 0.85 if best_signals else 0.6
        if len(best_signals) > 1:
            confidence = 0.95

        return IntentClassification(
            intent=best_intent,
            confidence=confidence,
            matched_signals=tuple(best_signals),
            requires_owner_approval=best_intent in OWNER_APPROVAL_INTENTS,
        )
