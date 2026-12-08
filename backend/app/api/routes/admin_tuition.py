"""Authenticated owner endpoints for tuition review, approvals, schedules, and audit logs."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import require_owner
from app.database.session import get_db
from app.models.entities import ApprovedSchedule, AuditLog, TuitionRequest
from app.schemas.tuition import (
    ApprovalOut,
    ApprovedScheduleOut,
    AuditLogOut,
    OwnerDecisionRequest,
    OwnerDecisionResponse,
    ScheduleCancelRequest,
    TuitionRequestOut,
)
from app.services.tuition_approval import (
    InvalidStateTransitionError,
    OwnerAuthorizationError,
    TuitionApprovalService,
)
from app.services.tuition_intake import TuitionIntakeService

router = APIRouter(prefix="/api/admin", tags=["Admin Tuition & Approvals"])


def _to_out(req: TuitionRequest) -> TuitionRequestOut:
    return TuitionRequestOut(
        id=req.id,
        contact_id=req.contact_id,
        student_name=req.student_name,
        class_level=req.class_level,
        institution=req.institution,
        subjects=req.subjects,
        preferred_days=req.preferred_days,
        preferred_time=req.preferred_time,
        proposed_days=req.proposed_days,
        proposed_time=req.proposed_time,
        location=req.location,
        teaching_mode=req.teaching_mode,
        notes=req.notes,
        status=req.status,
        missing_fields=TuitionIntakeService.get_missing_fields(req),
        approvals=[ApprovalOut.model_validate(a) for a in req.approvals],
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


@router.get(
    "/tuition-requests",
    response_model=list[TuitionRequestOut],
    summary="List tuition requests",
)
def list_tuition_requests(
    status_filter: str | None = Query(default=None, alias="status", max_length=40),
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[TuitionRequestOut]:
    """Return tuition requests optionally filtered by status."""
    stmt = (
        select(TuitionRequest)
        .options(selectinload(TuitionRequest.approvals))
        .order_by(TuitionRequest.updated_at.desc(), TuitionRequest.id.desc())
    )
    if status_filter and status_filter.strip():
        stmt = stmt.where(TuitionRequest.status == status_filter.strip())
    rows = list(db.scalars(stmt).all())
    return [_to_out(row) for row in rows]


@router.get(
    "/tuition-requests/{request_id}",
    response_model=TuitionRequestOut,
    summary="Get a single tuition request",
)
def get_tuition_request(
    request_id: int,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> TuitionRequestOut:
    """Return one tuition request with its missing fields and approval history."""
    stmt = (
        select(TuitionRequest)
        .options(selectinload(TuitionRequest.approvals))
        .where(TuitionRequest.id == request_id)
    )
    req = db.scalar(stmt)
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tuition request not found.")
    return _to_out(req)


@router.post(
    "/tuition-requests/{request_id}/decision",
    response_model=OwnerDecisionResponse,
    summary="Submit owner decision on a tuition request",
    description=(
        "Authenticated owner action to approve, reject, request_more_information, or "
        "propose_alternate_time. Fails closed on invalid auth or invalid state."
    ),
)
def submit_owner_decision(
    request_id: int,
    payload: OwnerDecisionRequest,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> OwnerDecisionResponse:
    """Record an authenticated owner decision and update state machine safely."""
    try:
        outcome = TuitionApprovalService.apply_owner_decision(
            db,
            request_id=request_id,
            owner_id=owner_id,
            decision=payload.decision,
            comments=payload.comments,
            proposed_days=payload.proposed_days,
            proposed_time=payload.proposed_time,
        )
    except OwnerAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if outcome is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tuition request not found.")

    db.refresh(outcome.tuition_request)
    return OwnerDecisionResponse(
        tuition_request=_to_out(outcome.tuition_request),
        approval=ApprovalOut.model_validate(outcome.approval),
        approved_schedule=(
            ApprovedScheduleOut.model_validate(outcome.approved_schedule)
            if outcome.approved_schedule is not None
            else None
        ),
        contact_message=outcome.contact_message,
    )


@router.get(
    "/schedules",
    response_model=list[ApprovedScheduleOut],
    summary="List approved schedules",
)
def list_approved_schedules(
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[ApprovedScheduleOut]:
    """Return confirmed or cancelled schedules."""
    stmt = select(ApprovedSchedule).order_by(ApprovedSchedule.approved_at.desc(), ApprovedSchedule.id.desc())
    if status_filter and status_filter.strip():
        stmt = stmt.where(ApprovedSchedule.status == status_filter.strip())
    return list(db.scalars(stmt).all())


@router.post(
    "/schedules/{schedule_id}/cancel",
    response_model=ApprovedScheduleOut,
    summary="Cancel an approved schedule",
)
def cancel_schedule(
    schedule_id: int,
    payload: ScheduleCancelRequest,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> ApprovedScheduleOut:
    """Cancel a confirmed schedule (authenticated owner only)."""
    try:
        schedule = TuitionApprovalService.cancel_approved_schedule(
            db,
            schedule_id=schedule_id,
            owner_id=owner_id,
            reason=payload.reason,
        )
    except OwnerAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if schedule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found.")
    return schedule


@router.get(
    "/audit-logs",
    response_model=list[AuditLogOut],
    summary="List audit logs",
)
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[AuditLogOut]:
    """Return recent audit log entries recording who made each decision and when."""
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc(), AuditLog.id.desc()).limit(limit)
    return list(db.scalars(stmt).all())
