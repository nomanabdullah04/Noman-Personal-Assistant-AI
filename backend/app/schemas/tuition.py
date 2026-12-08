"""Pydantic schemas for tuition requests, approvals, schedules, and audit logs."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApprovalOut(BaseModel):
    """Serialized owner approval/rejection/alternate-time decision record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tuition_request_id: int
    owner_id: str
    decision: str
    comments: str | None
    created_at: datetime


class ApprovedScheduleOut(BaseModel):
    """Serialized confirmed or cancelled tuition schedule."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tuition_request_id: int
    contact_id: int
    schedule_details: str
    status: str
    approved_at: datetime


class TuitionRequestOut(BaseModel):
    """Serialized tuition inquiry with computed missing fields and decision history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int
    student_name: str | None
    class_level: str | None
    institution: str | None
    subjects: str | None
    preferred_days: str | None
    preferred_time: str | None
    proposed_days: str | None = None
    proposed_time: str | None = None
    location: str | None
    teaching_mode: str | None
    notes: str | None
    status: str
    missing_fields: list[str]
    approvals: list[ApprovalOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OwnerDecisionRequest(BaseModel):
    """Authenticated owner decision payload for a TuitionRequest."""

    decision: Literal["approve", "reject", "request_more_information", "propose_alternate_time"]
    comments: str | None = Field(default=None, max_length=1000)
    proposed_days: str | None = Field(default=None, max_length=120)
    proposed_time: str | None = Field(default=None, max_length=120)


class OwnerDecisionResponse(BaseModel):
    """Result returned after an authenticated owner decision is recorded."""

    tuition_request: TuitionRequestOut
    approval: ApprovalOut
    approved_schedule: ApprovedScheduleOut | None = None
    contact_message: str


class ScheduleCancelRequest(BaseModel):
    """Payload for owner-authenticated cancellation of an ApprovedSchedule."""

    reason: str | None = Field(default=None, max_length=500)


class AuditLogOut(BaseModel):
    """Serialized audit trail entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: str
    action: str
    target_type: str
    target_id: str
    timestamp: datetime
    metadata_json: dict[str, Any] | None = None
