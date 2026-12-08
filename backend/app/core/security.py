"""Fail-closed owner authentication using PBKDF2-SHA256 and HS256 bearer tokens."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings

_PBKDF2_ITERATIONS = 200_000
_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class OwnerPrincipal:
    """Authenticated owner principal with verified role."""

    owner_id: str
    role: str


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def hash_password(plain_password: str, *, iterations: int = _PBKDF2_ITERATIONS) -> str:
    """Create a salted PBKDF2-SHA256 password hash suitable for ADMIN_PASSWORD_HASH."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored pbkdf2_sha256 hash in constant time."""
    if not plain_password or not stored_hash:
        return False
    parts = stored_hash.strip().split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_hash = bytes.fromhex(parts[3])
    except ValueError:
        return False
    if iterations < 10_000:
        return False

    actual_hash = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual_hash, expected_hash)


def create_owner_access_token(
    *,
    owner_id: str,
    jwt_secret: str,
    expires_minutes: int = 480,
    role: str = "owner",
) -> str:
    """Issue a signed HS256 JWT token for an authenticated principal."""
    if not owner_id.strip() or not jwt_secret.strip():
        raise ValueError("owner_id and jwt_secret are required")

    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": owner_id.strip(),
        "role": role,
        "iat": now,
        "exp": now + max(1, expires_minutes) * 60,
        "jti": secrets.token_hex(8),
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def verify_owner_access_token(
    *,
    token: str,
    jwt_secret: str,
    allowed_roles: frozenset[str] = frozenset({"owner"}),
) -> OwnerPrincipal:
    """Validate an HS256 JWT token and return verified OwnerPrincipal, raising ValueError on failure."""
    if not token or not jwt_secret or not jwt_secret.strip():
        raise ValueError("Missing token or signing secret")

    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed token")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
        header: dict[str, Any] = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload: dict[str, Any] = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid token encoding") from exc

    if not hmac.compare_digest(actual_sig, expected_sig):
        raise ValueError("Invalid token signature")
    if header.get("alg") != "HS256":
        raise ValueError("Unsupported token algorithm")

    role = payload.get("role")
    if not isinstance(role, str) or role not in allowed_roles:
        raise ValueError("Unauthorized role")

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise ValueError("Token expired")

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("Missing token subject")
    return OwnerPrincipal(owner_id=subject.strip(), role=role)


def require_owner(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> str:
    """FastAPI dependency enforcing fail-closed owner role authentication."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jwt_secret = settings.admin_jwt_secret.get_secret_value() if settings.admin_jwt_secret else ""
    configured_user = (settings.admin_username or "").strip()
    if not jwt_secret or not configured_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner authentication could not be verified.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        principal = verify_owner_access_token(
            token=credentials.credentials,
            jwt_secret=jwt_secret,
            allowed_roles=frozenset({"owner"}),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired owner credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not hmac.compare_digest(principal.owner_id, configured_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner identity does not match configured administrator.",
        )

    return principal.owner_id
