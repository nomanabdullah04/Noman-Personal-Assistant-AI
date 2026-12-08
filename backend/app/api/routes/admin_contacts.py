"""Authenticated owner endpoints for viewing contacts, messages, and managing memories."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import require_owner
from app.database.session import get_db
from app.schemas.admin import (
    ContactMemoryCreate,
    ContactMemoryOut,
    ContactMemoryUpdate,
    ContactOut,
    MessageOut,
)
from app.services.audit import record_audit_log
from app.services.contacts import ContactService
from app.services.memory import MemoryService, SensitiveMemoryError

router = APIRouter(prefix="/api/admin/contacts", tags=["Admin Contacts & Memory"])


def _get_contact_or_404(db: Session, contact_id: int) -> ContactOut:
    contact = ContactService.get_contact_by_id(db, contact_id)
    if contact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    return contact


@router.get(
    "",
    response_model=list[ContactOut],
    summary="List contacts",
    description="Owner-only endpoint to list or search contacts.",
)
def list_contacts(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[ContactOut]:
    """Return contacts matching optional search filter."""
    return ContactService.list_contacts(db, search=search, limit=limit, offset=offset)


@router.get(
    "/{contact_id}",
    response_model=ContactOut,
    summary="Get contact profile",
)
def get_contact(
    contact_id: int,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> ContactOut:
    """Return a single contact profile."""
    return _get_contact_or_404(db, contact_id)


@router.get(
    "/{contact_id}/messages",
    response_model=list[MessageOut],
    summary="List contact conversation messages",
    description="Returns stored messages strictly scoped to the selected contact.",
)
def list_contact_messages(
    contact_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[MessageOut]:
    """Return chronological messages for one contact only."""
    _get_contact_or_404(db, contact_id)
    return ContactService.list_contact_messages(db, contact_id=contact_id, limit=limit, offset=offset)


@router.get(
    "/{contact_id}/memories",
    response_model=list[ContactMemoryOut],
    summary="List contact memories",
)
def list_contact_memories(
    contact_id: int,
    db: Session = Depends(get_db),
    _owner_id: str = Depends(require_owner),
) -> list[ContactMemoryOut]:
    """Return all saved memories strictly scoped to contact_id."""
    _get_contact_or_404(db, contact_id)
    return MemoryService.list_memories(db, contact_id=contact_id)


@router.post(
    "/{contact_id}/memories",
    response_model=ContactMemoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create or upsert a contact memory",
)
def upsert_contact_memory(
    contact_id: int,
    payload: ContactMemoryCreate,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> ContactMemoryOut:
    """Create or update a non-sensitive memory for contact_id and record an audit log."""
    _get_contact_or_404(db, contact_id)
    try:
        memory = MemoryService.upsert_memory(
            db,
            contact_id=contact_id,
            memory_key=payload.memory_key,
            memory_value=payload.memory_value,
        )
    except SensitiveMemoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    record_audit_log(
        db,
        owner_id=owner_id,
        action="memory_upserted",
        target_type="contact_memory",
        target_id=memory.id,
        metadata={"contact_id": contact_id, "memory_key": memory.memory_key},
    )
    return memory


@router.put(
    "/{contact_id}/memories/{memory_id}",
    response_model=ContactMemoryOut,
    summary="Edit a contact memory",
)
def update_contact_memory(
    contact_id: int,
    memory_id: int,
    payload: ContactMemoryUpdate,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> ContactMemoryOut:
    """Edit a memory only if it belongs to contact_id, and record an audit log."""
    _get_contact_or_404(db, contact_id)
    try:
        updated = MemoryService.update_memory_scoped(
            db,
            contact_id=contact_id,
            memory_id=memory_id,
            memory_value=payload.memory_value,
        )
    except SensitiveMemoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")

    record_audit_log(
        db,
        owner_id=owner_id,
        action="memory_updated",
        target_type="contact_memory",
        target_id=updated.id,
        metadata={"contact_id": contact_id, "memory_key": updated.memory_key},
    )
    return updated


@router.delete(
    "/{contact_id}/memories/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a contact memory",
)
def delete_contact_memory(
    contact_id: int,
    memory_id: int,
    db: Session = Depends(get_db),
    owner_id: str = Depends(require_owner),
) -> Response:
    """Delete a memory only if it belongs to contact_id, and record an audit log."""
    _get_contact_or_404(db, contact_id)
    deleted = MemoryService.delete_memory_scoped(db, contact_id=contact_id, memory_id=memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")

    record_audit_log(
        db,
        owner_id=owner_id,
        action="memory_deleted",
        target_type="contact_memory",
        target_id=memory_id,
        metadata={"contact_id": contact_id},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
