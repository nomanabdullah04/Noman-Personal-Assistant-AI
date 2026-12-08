"""Owner authentication endpoint (fail-closed when credentials are not configured)."""

import hmac

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import Settings, get_settings
from app.core.security import create_owner_access_token, require_owner, verify_password
from app.schemas.admin import AdminLoginRequest, AdminTokenResponse
from app.schemas.admin_system import AdminSessionOut

router = APIRouter(prefix="/api/admin/auth", tags=["Admin Auth"])


@router.post(
    "/login",
    response_model=AdminTokenResponse,
    summary="Owner login",
    description="Authenticates the owner against .env credentials and returns a signed Bearer token.",
)
def owner_login(
    payload: AdminLoginRequest,
    settings: Settings = Depends(get_settings),
) -> AdminTokenResponse:
    """Verify owner credentials and issue a signed access token."""
    configured_user = (settings.admin_username or "").strip()
    configured_hash = (
        settings.admin_password_hash.get_secret_value() if settings.admin_password_hash else ""
    )
    jwt_secret = settings.admin_jwt_secret.get_secret_value() if settings.admin_jwt_secret else ""

    # Fail closed if owner auth settings are incomplete
    if not configured_user or not configured_hash or not jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner authentication is not configured.",
        )

    username_ok = hmac.compare_digest(payload.username.strip(), configured_user)
    password_ok = verify_password(payload.password, configured_hash)
    if not (username_ok and password_ok):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid owner username or password.",
        )

    token = create_owner_access_token(
        owner_id=configured_user,
        jwt_secret=jwt_secret,
        expires_minutes=settings.admin_token_expire_minutes,
    )
    return AdminTokenResponse(
        access_token=token,
        expires_in_minutes=settings.admin_token_expire_minutes,
    )


@router.get(
    "/me",
    response_model=AdminSessionOut,
    summary="Verify current owner session",
)
def get_current_owner_session(owner_id: str = Depends(require_owner)) -> AdminSessionOut:
    """Confirm the caller's Bearer token is valid and return owner identity."""
    return AdminSessionOut(owner_id=owner_id, authenticated=True)
