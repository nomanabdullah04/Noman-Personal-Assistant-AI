"""Fail-closed owner approval and schedule state machine."""

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Approval, ApprovedSchedule, Contact, TuitionRequest
from app.services.audit import record_audit_log
from app.services.notifications import OwnerNotificationService
from app.utils.language import LanguageCode

ALLOWED_OWNER_DECISIONS = frozenset(
    {"approve", "reject", "request_more_information", "propose_alternate_time"}
)
_NON_OWNER_ACTORS = frozenset({"", "ai", "assistant", "system", "contact", "anonymous", "bot"})

_AGREE_RE = re.compile(
    r"^\s*(?:yes|yep|yeah|ok|okay|sure|agree|agreed|accepted|fine|works|confirm|"
    r"thik\s+ache|ha|hae|ji|raji|সন্মত|রাজি|হ্যাঁ|ঠিক\s+আছে|চলবে)[!.,\s]*$",
    re.IGNORECASE,
)
_DECLINE_RE = re.compile(
    r"^\s*(?:no|nope|nah|decline|declined|reject|can't|cannot|not\s+possible|"
    r"na|parbo\s+na|hobe\s+na|না|সম্ভব\s+না|পারব\s+না)[!.,\s]*$",
    re.IGNORECASE,
)


class OwnerAuthorizationError(PermissionError):
    """Raised whenever owner identity or authorization cannot be confirmed (fail closed)."""


class InvalidStateTransitionError(ValueError):
    """Raised when a requested transition is invalid for the current TuitionRequest state."""


@dataclass(frozen=True, slots=True)
class OwnerDecisionOutcome:
    """Result of an authenticated owner decision on a tuition request."""

    tuition_request: TuitionRequest
    approval: Approval
    approved_schedule: ApprovedSchedule | None
    contact_message: str


@dataclass(frozen=True, slots=True)
class AlternateTimeAgreementOutcome:
    """Result of a contact responding to an owner-proposed alternate schedule."""

    tuition_request: TuitionRequest
    approved_schedule: ApprovedSchedule | None
    agreed: bool | None
    reply_text: str


def _assert_verified_owner(owner_id: str | None) -> str:
    cleaned = (owner_id or "").strip()
    if cleaned.lower() in _NON_OWNER_ACTORS:
        raise OwnerAuthorizationError("Verified authenticated owner identity is required.")
    return cleaned


def _format_schedule_details(req: TuitionRequest) -> str:
    days = req.preferred_days or "TBD"
    time_slot = req.preferred_time or "TBD"
    mode = req.teaching_mode or "TBD"
    location = req.location or "TBD"
    subjects = req.subjects or "General"
    student = req.student_name or "Student"
    return f"{student} | {subjects} | {days} at {time_slot} | {mode} ({location})"


class TuitionApprovalService:
    """Backend-enforced state machine for tuition approvals, alternate times, and schedules."""

    @staticmethod
    def apply_owner_decision(
        db: Session,
        *,
        request_id: int,
        owner_id: str,
        decision: str,
        comments: str | None = None,
        proposed_days: str | None = None,
        proposed_time: str | None = None,
    ) -> OwnerDecisionOutcome | None:
        """Apply an authenticated owner's decision to a TuitionRequest (fail-closed)."""
        verified_owner = _assert_verified_owner(owner_id)
        normalized_decision = (decision or "").strip().lower()
        if normalized_decision not in ALLOWED_OWNER_DECISIONS:
            raise InvalidStateTransitionError(f"Unsupported owner decision '{decision}'.")

        req = db.get(TuitionRequest, request_id)
        if req is None:
            return None

        cleaned_comments = comments.strip() if comments and comments.strip() else None
        cleaned_days = proposed_days.strip() if proposed_days and proposed_days.strip() else None
        cleaned_time = proposed_time.strip() if proposed_time and proposed_time.strip() else None

        if normalized_decision == "approve":
            if req.status != "pending_approval":
                raise InvalidStateTransitionError(
                    f"Cannot approve request in '{req.status}' state; expected 'pending_approval'."
                )
            req.status = "approved"
            schedule = ApprovedSchedule(
                tuition_request_id=req.id,
                contact_id=req.contact_id,
                schedule_details=_format_schedule_details(req),
                status="confirmed",
            )
            db.add(schedule)
            audit_action = "tuition_approved"
            contact_message = (
                f"Good news! Vaiya has approved your tuition request (#{req.id}): "
                f"{schedule.schedule_details}."
            )

        elif normalized_decision == "reject":
            if req.status not in {
                "collecting",
                "pending_approval",
                "needs_more_information",
                "awaiting_contact_agreement",
            }:
                raise InvalidStateTransitionError(f"Cannot reject request in '{req.status}' state.")
            req.status = "rejected"
            schedule = None
            audit_action = "tuition_rejected"
            contact_message = (
                f"Update on your tuition request (#{req.id}): Vaiya is unable to take this slot right now."
                + (f" Note: {cleaned_comments}" if cleaned_comments else "")
            )

        elif normalized_decision == "request_more_information":
            if req.status not in {"pending_approval", "awaiting_contact_agreement"}:
                raise InvalidStateTransitionError(
                    f"Cannot request more information in '{req.status}' state."
                )
            req.status = "needs_more_information"
            schedule = None
            audit_action = "tuition_more_info_requested"
            contact_message = (
                f"Vaiya reviewed your tuition request (#{req.id}) and needs a bit more information"
                + (f": {cleaned_comments}" if cleaned_comments else ".")
                + " (Still unconfirmed until Vaiya approves.)"
            )

        else:  # propose_alternate_time
            if req.status != "pending_approval":
                raise InvalidStateTransitionError(
                    f"Cannot propose alternate time in '{req.status}' state; expected 'pending_approval'."
                )
            if not cleaned_days and not cleaned_time:
                raise InvalidStateTransitionError(
                    "At least one of proposed_days or proposed_time is required when proposing an alternate time."
                )
            req.proposed_days = cleaned_days or req.preferred_days
            req.proposed_time = cleaned_time or req.preferred_time
            req.status = "awaiting_contact_agreement"
            schedule = None
            audit_action = "tuition_alternate_time_proposed"
            contact_message = (
                f"Vaiya reviewed your tuition request (#{req.id}) and proposed an alternate schedule: "
                f"{req.proposed_days} at {req.proposed_time}. "
                "Please reply 'yes' to agree or 'no' to decline (not confirmed until you agree)."
            )

        approval = Approval(
            tuition_request_id=req.id,
            owner_id=verified_owner,
            decision=normalized_decision,
            comments=cleaned_comments,
        )
        db.add(req)
        db.add(approval)
        db.commit()
        db.refresh(req)
        db.refresh(approval)
        if schedule is not None:
            db.refresh(schedule)

        record_audit_log(
            db,
            owner_id=verified_owner,
            action=audit_action,
            target_type="tuition_request",
            target_id=req.id,
            metadata={
                "decision": normalized_decision,
                "new_status": req.status,
                "approval_id": approval.id,
                "schedule_id": schedule.id if schedule else None,
            },
        )
        return OwnerDecisionOutcome(
            tuition_request=req,
            approval=approval,
            approved_schedule=schedule,
            contact_message=contact_message,
        )

    @staticmethod
    def get_awaiting_agreement_request(db: Session, *, contact_id: int) -> TuitionRequest | None:
        """Return the latest request awaiting student agreement on an alternate time."""
        stmt = (
            select(TuitionRequest)
            .where(
                TuitionRequest.contact_id == contact_id,
                TuitionRequest.status == "awaiting_contact_agreement",
            )
            .order_by(TuitionRequest.updated_at.desc(), TuitionRequest.id.desc())
        )
        return db.scalar(stmt)

    @staticmethod
    def handle_contact_alternate_time_response(
        db: Session,
        *,
        contact: Contact,
        message: str,
        language: LanguageCode,
    ) -> AlternateTimeAgreementOutcome | None:
        """Process a student's agreement or decline for an owner-proposed alternate time."""
        req = TuitionApprovalService.get_awaiting_agreement_request(db, contact_id=contact.id)
        if req is None:
            return None

        text = (message or "").strip()
        if _AGREE_RE.match(text):
            # Fail-closed check: verify an authentic owner alternate-time Approval row exists in DB
            owner_approval = db.scalar(
                select(Approval)
                .where(
                    Approval.tuition_request_id == req.id,
                    Approval.decision == "propose_alternate_time",
                )
                .order_by(Approval.created_at.desc(), Approval.id.desc())
            )
            if owner_approval is None or owner_approval.owner_id.strip().lower() in _NON_OWNER_ACTORS:
                raise OwnerAuthorizationError(
                    "Cannot confirm alternate time without a verified owner proposal record."
                )

            req.preferred_days = req.proposed_days or req.preferred_days
            req.preferred_time = req.proposed_time or req.preferred_time
            req.status = "approved"
            schedule = ApprovedSchedule(
                tuition_request_id=req.id,
                contact_id=req.contact_id,
                schedule_details=_format_schedule_details(req),
                status="confirmed",
            )
            db.add(req)
            db.add(schedule)
            db.commit()
            db.refresh(req)
            db.refresh(schedule)

            record_audit_log(
                db,
                owner_id=owner_approval.owner_id,
                action="schedule_confirmed_after_contact_agreement",
                target_type="approved_schedule",
                target_id=schedule.id,
                metadata={
                    "tuition_request_id": req.id,
                    "contact_id": contact.id,
                    "approval_id": owner_approval.id,
                },
            )

            if language == "bn":
                reply = (
                    f"ধন্যবাদ! আপনার সম্মতি ও ভাইয়ার অনুমোদন অনুযায়ী শিডিউলটি (#{req.id}) কনফার্ম হয়েছে: "
                    f"{schedule.schedule_details}।"
                )
            elif language == "banglish":
                reply = (
                    f"Dhonnobad! Apnar agreement ebong Vaiya-r approval onujayi schedule-ti (#{req.id}) "
                    f"confirm hoyeche: {schedule.schedule_details}."
                )
            else:
                reply = (
                    f"Thank you! With your agreement and Vaiya's approval, your schedule (#{req.id}) is now confirmed: "
                    f"{schedule.schedule_details}."
                )
            return AlternateTimeAgreementOutcome(
                tuition_request=req,
                approved_schedule=schedule,
                agreed=True,
                reply_text=reply,
            )

        if _DECLINE_RE.match(text):
            req.status = "pending_approval"
            db.add(req)
            db.commit()
            db.refresh(req)
            OwnerNotificationService.notify_pending_request(
                db,
                req=req,
                reason="contact_declined_alternate_time",
            )
            if language == "bn":
                reply = (
                    f"ঠিক আছে, কোনো সমস্যা নেই। প্রস্তাবিত সময়টি কনফার্ম করা হয়নি—আমি ভাইয়াকে জানিয়ে দিয়েছি "
                    f"যেন তিনি আপনার অনুরোধটি (#{req.id}) আবার পর্যালোচনা করেন।"
                )
            elif language == "banglish":
                reply = (
                    f"Thik ache, kono somossa nei. Proposed time-ta confirm kora hoyni—ami Vaiya-ke "
                    f"janiye diyechi jeno request (#{req.id}) abar review koren."
                )
            else:
                reply = (
                    f"No problem! The alternate time was not confirmed, and I've notified Vaiya to review "
                    f"your request (#{req.id}) again."
                )
            return AlternateTimeAgreementOutcome(
                tuition_request=req,
                approved_schedule=None,
                agreed=False,
                reply_text=reply,
            )

        proposed = f"{req.proposed_days or req.preferred_days} at {req.proposed_time or req.preferred_time}"
        if language == "bn":
            reply = (
                f"ভাইয়া বিকল্প সময় হিসেবে {proposed} প্রস্তাব করেছেন। অনুগ্রহ করে জানাবেন আপনি কি এতে রাজি "
                "(হ্যাঁ/না)?"
            )
        elif language == "banglish":
            reply = (
                f"Vaiya alternate time hisebe {proposed} propose korechen. Doya kore janaben apni ki "
                "raji achen (yes/no)?"
            )
        else:
            reply = (
                f"Vaiya proposed an alternate schedule ({proposed}), which is not yet confirmed. "
                "Could you please reply 'yes' to agree or 'no' to decline?"
            )
        return AlternateTimeAgreementOutcome(
            tuition_request=req,
            approved_schedule=None,
            agreed=None,
            reply_text=reply,
        )

    @staticmethod
    def cancel_approved_schedule(
        db: Session,
        *,
        schedule_id: int,
        owner_id: str,
        reason: str | None = None,
    ) -> ApprovedSchedule | None:
        """Cancel a confirmed schedule (authenticated owner action only)."""
        verified_owner = _assert_verified_owner(owner_id)
        schedule = db.get(ApprovedSchedule, schedule_id)
        if schedule is None:
            return None

        if schedule.status == "cancelled":
            raise InvalidStateTransitionError("Schedule is already cancelled.")

        schedule.status = "cancelled"
        req = db.get(TuitionRequest, schedule.tuition_request_id)
        if req is not None:
            req.status = "cancelled"
            db.add(req)

        approval = Approval(
            tuition_request_id=schedule.tuition_request_id,
            owner_id=verified_owner,
            decision="cancel_schedule",
            comments=reason.strip() if reason and reason.strip() else None,
        )
        db.add(schedule)
        db.add(approval)
        db.commit()
        db.refresh(schedule)

        record_audit_log(
            db,
            owner_id=verified_owner,
            action="schedule_cancelled",
            target_type="approved_schedule",
            target_id=schedule.id,
            metadata={"tuition_request_id": schedule.tuition_request_id, "reason": reason},
        )
        return schedule
