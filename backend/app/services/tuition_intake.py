"""Conversational tuition inquiry intake, missing-field tracking, summary, and submission."""

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Contact, TuitionRequest
from app.services.notifications import OwnerNotificationService
from app.utils.language import LanguageCode

SUMMARY_MARKER_EN = "Please review your tuition request summary"
SUMMARY_MARKER_BN = "অনুগ্রহ করে আপনার টিউশন অনুরোধের সারাংশটি দেখে নিন"
SUMMARY_MARKER_BANGLISH = "Doya kore apnar tuition request summary-ta dekhe nin"
SUMMARY_MARKERS = (SUMMARY_MARKER_EN, SUMMARY_MARKER_BN, SUMMARY_MARKER_BANGLISH)

_CONFIRM_WORD = (
    r"(?:yes|yep|yeah|ok|okay|sure|confirm|confirmed|submit|send|proceed|"
    r"thik\s+ache|ha|hae|ji|pathan|submit\s+korun|confirm\s+korun|"
    r"হ্যাঁ|জি|ঠিক\s+আছে|সাবমিট\s+করুন|পাঠিয়ে\s+দিন|পাঠান)"
)
_CONFIRM_SUBMISSION_RE = re.compile(
    rf"^\s*{_CONFIRM_WORD}(?:[,\s]+{_CONFIRM_WORD})?[!.,\s]*$",
    re.IGNORECASE,
)

_PROMISE_OR_CONFIRM_RE = re.compile(
    r"\b(?:position\s+is\s+(?:yours|confirmed)|tuition\s+is\s+confirmed|schedule\s+is\s+confirmed|"
    r"slot\s+is\s+booked|guaranteed)\b",
    re.IGNORECASE,
)

_QUESTION_LABELS: dict[LanguageCode, dict[str, str]] = {
    "en": {
        "student_name": "What is the student's name?",
        "class_level": "Which class or academic level is the student in (e.g., Class 8, SSC, HSC, BSc)?",
        "subjects": "Which subject(s) do they need help with?",
        "teaching_mode": "Would you prefer online or offline (in-person) classes?",
        "preferred_days": "Which days of the week work best?",
        "preferred_time": "What preferred time slot works best?",
        "location": "What is the location/area (for offline tuition)?",
    },
    "bn": {
        "student_name": "শিক্ষার্থীর নাম কী?",
        "class_level": "শিক্ষার্থী কোন শ্রেণি বা লেভেলে পড়ে (যেমন: ক্লাস ৮, এসএসসি, এইচএসসি, বিএসসি)?",
        "subjects": "কোন কোন বিষয়ে সাহায্য প্রয়োজন?",
        "teaching_mode": "অনলাইন নাকি অফলাইন (সরাসরি) ক্লাস করতে চান?",
        "preferred_days": "সপ্তাহের কোন কোন দিন আপনার জন্য সুবিধাজনক?",
        "preferred_time": "কোন সময়ে ক্লাস করলে সুবিধা হয়?",
        "location": "অফলাইন টিউশনের জন্য এলাকা বা ঠিকানা কোথায়?",
    },
    "banglish": {
        "student_name": "Student-er nam ki?",
        "class_level": "Student kon class ba academic level-e pore (jemon Class 8, SSC, HSC, BSc)?",
        "subjects": "Kon kon subject-e help lagbe?",
        "teaching_mode": "Online naki offline (in-person) class chan?",
        "preferred_days": "Soptaher kon kon din subidha hobe?",
        "preferred_time": "Kon time slot-e class korle subidha hoy?",
        "location": "Offline tuition-er jonno location/area kothay?",
    },
}

_REQUIRED_ORDER = (
    "student_name",
    "class_level",
    "subjects",
    "teaching_mode",
    "preferred_days",
    "preferred_time",
    "location",
)


@dataclass(frozen=True, slots=True)
class TuitionIntakeOutcome:
    """Result of handling a tuition intake turn."""

    tuition_request: TuitionRequest
    missing_fields: list[str]
    reply_text: str
    submitted_for_approval: bool


class TuitionIntakeService:
    """Collects tuition details incrementally without ever confirming schedules or commitments."""

    @staticmethod
    def is_submission_confirmation(message: str) -> bool:
        """Return True if the message explicitly confirms submitting the summarized request."""
        return bool(_CONFIRM_SUBMISSION_RE.match(message or ""))

    @staticmethod
    def get_active_collecting_request(db: Session, *, contact_id: int) -> TuitionRequest | None:
        """Return an open tuition request currently in collecting or needs_more_information status."""
        stmt = (
            select(TuitionRequest)
            .where(
                TuitionRequest.contact_id == contact_id,
                TuitionRequest.status.in_(("collecting", "needs_more_information")),
            )
            .order_by(TuitionRequest.updated_at.desc(), TuitionRequest.id.desc())
        )
        return db.scalar(stmt)

    @staticmethod
    def get_or_create_collecting_request(db: Session, *, contact_id: int) -> TuitionRequest:
        """Fetch an active collecting request or create a new incomplete one."""
        existing = TuitionIntakeService.get_active_collecting_request(db, contact_id=contact_id)
        if existing is not None:
            return existing

        req = TuitionRequest(contact_id=contact_id, status="collecting")
        db.add(req)
        db.commit()
        db.refresh(req)
        return req

    @staticmethod
    def get_missing_fields(req: TuitionRequest) -> list[str]:
        """Track missing required fields in conversational collection order."""
        missing: list[str] = []
        mode = (req.teaching_mode or "").strip().lower()

        for field_name in _REQUIRED_ORDER:
            value = getattr(req, field_name)
            if field_name == "location" and mode == "online":
                continue
            if not value or not str(value).strip():
                missing.append(field_name)
        return missing

    @staticmethod
    def apply_extracted_fields(
        db: Session,
        *,
        req: TuitionRequest,
        message: str,
        last_assistant_message: str | None = None,
    ) -> TuitionRequest:
        """Extract tuition details from a contact message and update the incomplete/complete request."""
        extracted = TuitionIntakeService.extract_fields(
            message=message,
            missing_fields=TuitionIntakeService.get_missing_fields(req),
            last_assistant_message=last_assistant_message,
        )

        changed = False
        for field_name, val in extracted.items():
            if val and not getattr(req, field_name):
                setattr(req, field_name, val)
                changed = True
            elif val and field_name in {"notes", "subjects", "preferred_days", "preferred_time", "location"}:
                # Allow updating if explicitly provided with a label in later turns
                if f"{field_name}:" in message.lower():
                    setattr(req, field_name, val)
                    changed = True

        # If teaching_mode is online and location is empty, record Online automatically
        if (req.teaching_mode or "").lower() == "online" and not req.location:
            req.location = "Online"
            changed = True

        if changed:
            db.add(req)
            db.commit()
            db.refresh(req)
        return req

    @staticmethod
    def process_intake_turn(
        db: Session,
        *,
        contact: Contact,
        message: str,
        language: LanguageCode,
        last_assistant_message: str | None = None,
    ) -> TuitionIntakeOutcome:
        """Advance tuition intake: collect 1-2 fields, summarize when complete, or submit to pending_approval."""
        req = TuitionIntakeService.get_or_create_collecting_request(db, contact_id=contact.id)

        already_summarized = bool(
            last_assistant_message and any(marker in last_assistant_message for marker in SUMMARY_MARKERS)
        )
        missing_before = TuitionIntakeService.get_missing_fields(req)

        # If summary was shown and contact confirms submission, transition to pending_approval
        if already_summarized and not missing_before and _CONFIRM_SUBMISSION_RE.match(message):
            req.status = "pending_approval"
            db.add(req)
            db.commit()
            db.refresh(req)
            OwnerNotificationService.notify_pending_request(
                db,
                req=req,
                reason="tuition_inquiry_submitted",
            )
            return TuitionIntakeOutcome(
                tuition_request=req,
                missing_fields=[],
                reply_text=TuitionIntakeService.build_submitted_reply(req=req, language=language),
                submitted_for_approval=True,
            )

        req = TuitionIntakeService.apply_extracted_fields(
            db,
            req=req,
            message=message,
            last_assistant_message=last_assistant_message,
        )
        missing_after = TuitionIntakeService.get_missing_fields(req)

        if missing_after:
            reply_text = TuitionIntakeService.build_followup_questions(
                missing_fields=missing_after,
                language=language,
            )
            return TuitionIntakeOutcome(
                tuition_request=req,
                missing_fields=missing_after,
                reply_text=reply_text,
                submitted_for_approval=False,
            )

        # All required fields present -> summarize before submitting
        reply_text = TuitionIntakeService.build_summary_prompt(req=req, language=language)
        return TuitionIntakeOutcome(
            tuition_request=req,
            missing_fields=[],
            reply_text=reply_text,
            submitted_for_approval=False,
        )

    @staticmethod
    def build_followup_questions(*, missing_fields: list[str], language: LanguageCode) -> str:
        """Ask one or two missing questions at a time in the contact's language."""
        next_two = missing_fields[:2]
        questions = [_QUESTION_LABELS[language][f] for f in next_two]
        joined = "\n".join(f"- {q}" for q in questions)

        if language == "bn":
            return (
                "আমি আপনার টিউশনের তথ্যগুলো নোট করছি। অনুগ্রহ করে নিচের তথ্যগুলো দিন:\n"
                f"{joined}\n\n"
                "(দ্রষ্টব্য: এটি এখনো কনফার্ম নয়—তথ্য সংগ্রহের পর ভাইয়ার অনুমোদনের জন্য পাঠানো হবে।)"
            )
        if language == "banglish":
            return (
                "Ami apnar tuition-er info note korchi. Doya kore ei info-gulo din:\n"
                f"{joined}\n\n"
                "(Note: Ekhono kichu confirm noy—sob info collect korar por Vaiya-r approval-er jonno pathano hobe.)"
            )
        return (
            "I'm noting down your tuition inquiry. Could you please share:\n"
            f"{joined}\n\n"
            "(Note: Nothing is confirmed yet—once details are collected, it will be sent to Vaiya for review and approval.)"
        )

    @staticmethod
    def build_summary_prompt(*, req: TuitionRequest, language: LanguageCode) -> str:
        """Summarize all collected fields and ask the contact to confirm submission (not booking)."""
        inst = req.institution or "Not provided"
        notes = req.notes or "None"
        summary_lines = (
            f"- Student Name: {req.student_name}\n"
            f"- Class / Level: {req.class_level}\n"
            f"- Institution: {inst}\n"
            f"- Subjects: {req.subjects}\n"
            f"- Teaching Mode: {req.teaching_mode}\n"
            f"- Preferred Days: {req.preferred_days}\n"
            f"- Preferred Time: {req.preferred_time}\n"
            f"- Location: {req.location}\n"
            f"- Notes: {notes}"
        )

        if language == "bn":
            return (
                f"{SUMMARY_MARKER_BN}:\n\n{summary_lines}\n\n"
                "সব তথ্য ঠিক থাকলে অনুগ্রহ করে \"হ্যাঁ\" বা \"সাবমিট\" লিখুন, তাহলে আমি এটি ভাইয়ার অনুমোদনের জন্য "
                "পেন্ডিং রিকোয়েস্ট হিসেবে পাঠিয়ে দেব। (ভাইয়ার অনুমোদন ছাড়া কোনো শিডিউল কনফার্ম হবে না।)"
            )
        if language == "banglish":
            return (
                f"{SUMMARY_MARKER_BANGLISH}:\n\n{summary_lines}\n\n"
                "Sob thik thakle doya kore \"confirm\" ba \"yes\" likhun, tahole ami eta Vaiya-r "
                "approval-er jonno pending request hisebe pathiye dibo. (Vaiya-r approval chara kichu confirm hobe na.)"
            )
        return (
            f"{SUMMARY_MARKER_EN} before I submit it:\n\n{summary_lines}\n\n"
            "If everything looks right, please reply \"confirm\" or \"yes\" to submit this as a pending "
            "request for Vaiya's review (or tell me anything you'd like to update, including institution or notes). "
            "Nothing is confirmed until Vaiya approves."
        )

    @staticmethod
    def build_submitted_reply(*, req: TuitionRequest, language: LanguageCode) -> str:
        """Acknowledge submission to pending_approval without promising or confirming a schedule."""
        if language == "bn":
            return (
                f"ধন্যবাদ! আপনার টিউশন অনুরোধ (#{req.id}) ভাইয়ার রিভিউয়ের জন্য পেন্ডিং (pending_approval) "
                "হিসেবে জমা হয়েছে। এটি এখনো কনফার্ম হয়নি—ভাইয়া দেখে আপনার সাথে চূড়ান্ত সিদ্ধান্ত জানাবেন।"
            )
        if language == "banglish":
            return (
                f"Dhonnobad! Apnar tuition request (#{req.id}) Vaiya-r review-er jonno pending_approval "
                "hisebe submit hoyeche. Eta ekhono confirm hoyni—Vaiya dekhe final decision janaben."
            )
        return (
            f"Thank you! Your tuition inquiry (#{req.id}) has been submitted as pending_approval "
            "for Vaiya's review. Please note that no schedule or tuition position is confirmed until Vaiya approves it."
        )

    @staticmethod
    def extract_fields(
        *,
        message: str,
        missing_fields: list[str],
        last_assistant_message: str | None = None,
    ) -> dict[str, str]:
        """Deterministically parse tuition fields from labeled or natural conversational text."""
        text = (message or "").strip()
        if not text:
            return {}

        extracted: dict[str, str] = {}

        label_patterns = {
            "student_name": r"(?:student\s*name|student|name)\s*[:=-]\s*([^\n,;]+)",
            "class_level": r"(?:class|level|grade|academic\s*level)\s*[:=-]\s*([^\n,;]+)",
            "institution": r"(?:institution|school|college|university)\s*[:=-]\s*([^\n,;]+)",
            "subjects": r"(?:subjects?|topics?)\s*[:=-]\s*([^\n;]+)",
            "preferred_days": r"(?:preferred\s*days?|days?)\s*[:=-]\s*([^\n;]+)",
            "preferred_time": r"(?:preferred\s*time|time|slot)\s*[:=-]\s*([^\n,;]+)",
            "location": r"(?:location|area|address)\s*[:=-]\s*([^\n,;]+)",
            "teaching_mode": r"(?:mode|teaching\s*mode|online\s*/\s*offline)\s*[:=-]\s*([^\n,;]+)",
            "notes": r"(?:notes?|additional\s*notes?)\s*[:=-]\s*([^\n]+)",
        }
        for field_name, pattern in label_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                extracted[field_name] = match.group(1).strip()

        if "teaching_mode" not in extracted:
            if re.search(r"\bonline\b", text, re.IGNORECASE):
                extracted["teaching_mode"] = "online"
            elif re.search(r"\b(?:offline|in[\s-]?person|home\s+tutor|onsite|physical)\b", text, re.IGNORECASE):
                extracted["teaching_mode"] = "offline"

        if "class_level" not in extracted:
            cls_match = re.search(
                r"\b(class\s+\d{1,2}|grade\s+\d{1,2}|ssc|hsc|o[\s-]?level|a[\s-]?level|bsc(?:\s+in\s+[a-z]+)?)\b",
                text,
                re.IGNORECASE,
            )
            if cls_match:
                extracted["class_level"] = cls_match.group(1).strip()

        if "institution" not in extracted:
            inst_match = re.search(
                r"\b(?:from|at|studies?\s+at|school\s+is|college\s+is)\s+"
                r"([A-Za-z0-9\s]{3,50}?(?:School|College|University|Madrasah|Academy))\b",
                text,
                re.IGNORECASE,
            )
            if inst_match:
                extracted["institution"] = inst_match.group(1).strip()

        if "subjects" not in extracted:
            found_subjects = re.findall(
                r"\b(Physics|Chemistry|Mathematics|Higher\s+Math|Math|Biology|ICT|English|"
                r"Bangla|Python|C\+\+|Java|Programming|Data\s+Structures|Algorithms|Calculus|"
                r"Machine\s+Learning|Statistics|Science|Accounting)\b",
                text,
                re.IGNORECASE,
            )
            if found_subjects:
                # Preserve order and deduplicate case-insensitively
                seen: set[str] = set()
                unique_subjects: list[str] = []
                for subj in found_subjects:
                    norm = subj.strip().lower()
                    if norm not in seen:
                        seen.add(norm)
                        unique_subjects.append(subj.strip())
                extracted["subjects"] = ", ".join(unique_subjects)

        if "preferred_days" not in extracted:
            days_match = re.findall(
                r"\b(Saturday|Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Sat|Sun|Mon|Tue|Wed|Thu|Fri|"
                r"weekends|weekdays|daily)\b",
                text,
                re.IGNORECASE,
            )
            if days_match:
                seen_days: set[str] = set()
                ordered_days: list[str] = []
                for d in days_match:
                    norm = d.strip().lower()
                    if norm not in seen_days:
                        seen_days.add(norm)
                        ordered_days.append(d.strip())
                extracted["preferred_days"] = ", ".join(ordered_days)

        if "preferred_time" not in extracted:
            time_match = re.search(
                r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm)|morning|afternoon|evening|night)\b",
                text,
                re.IGNORECASE,
            )
            if time_match:
                extracted["preferred_time"] = time_match.group(1).strip()

        if "location" not in extracted:
            loc_match = re.search(
                r"\b(?:in|at|from)\s+(Dhanmondi|Mirpur|Uttara|Banani|Gulshan|Mohammadpur|Bashundhara|"
                r"Motijheel|Farmgate|Badda|Khilgaon|Rampura|Chattogram|Sylhet|Dhaka)\b",
                text,
                re.IGNORECASE,
            )
            if loc_match:
                extracted["location"] = loc_match.group(1).strip()

        if "student_name" not in extracted:
            name_match = re.search(
                r"\b(?:student(?:'s)?\s+name\s+is|my\s+(?:son|daughter|brother|sister)(?:'s\s+name\s+is|\s+is)|for\s+student)\s+"
                r"([A-Za-z\u0980-\u09FF]{2,30}(?:\s+[A-Za-z\u0980-\u09FF]{2,30})?)",
                text,
                re.IGNORECASE,
            )
            if name_match:
                extracted["student_name"] = name_match.group(1).strip()

        if not extracted and len(text) <= 80 and missing_fields and last_assistant_message:
            next_expected = missing_fields[0]
            expected_question_markers = (
                _QUESTION_LABELS["en"].get(next_expected, ""),
                _QUESTION_LABELS["bn"].get(next_expected, ""),
                _QUESTION_LABELS["banglish"].get(next_expected, ""),
            )
            if any(marker and marker in last_assistant_message for marker in expected_question_markers):
                extracted[next_expected] = text

        return extracted

    @staticmethod
    def record_pending_change_request(
        db: Session,
        *,
        contact: Contact,
        message: str,
        change_type: str,
    ) -> TuitionRequest:
        """Store a schedule-change or cancellation inquiry as pending_approval and notify Vaiya."""
        extracted = TuitionIntakeService.extract_fields(
            message=message,
            missing_fields=[],
            last_assistant_message=None,
        )
        req = TuitionRequest(
            contact_id=contact.id,
            student_name=extracted.get("student_name") or contact.name,
            preferred_days=extracted.get("preferred_days"),
            preferred_time=extracted.get("preferred_time"),
            notes=f"[{change_type}] {message.strip()}",
            status="pending_approval",
        )
        db.add(req)
        db.commit()
        db.refresh(req)
        OwnerNotificationService.notify_pending_request(db, req=req, reason=change_type)
        return req
