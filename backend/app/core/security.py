"""Security utilities: password hashing, JWT tokens, RBAC, hashing, and filename sanitization."""

import hashlib
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

VALID_ROLES = [
    "Administrator",
    "Investigator",
    "Forensic Analyst",
    "Legal Reviewer",
]

ROLE_PERMISSIONS: Dict[str, set[str]] = {
    "Administrator": {
        "cases:read", "cases:write", "cases:delete",
        "evidence:read", "evidence:upload", "evidence:verify",
        "analysis:run", "analysis:edit",
        "legal:read", "legal:assess", "legal:manage",
        "reports:generate", "reports:read",
        "settings:read", "settings:write",
        "users:manage", "audit:read",
    },
    "Investigator": {
        "cases:read", "cases:write",
        "evidence:read", "evidence:upload", "evidence:verify",
        "analysis:run", "analysis:edit",
        "legal:read", "legal:assess",
        "reports:generate", "reports:read",
        "settings:read",
    },
    "Forensic Analyst": {
        "cases:read",
        "evidence:read", "evidence:upload", "evidence:verify",
        "analysis:run", "analysis:edit",
        "legal:read", "legal:assess",
        "reports:generate", "reports:read",
        "settings:read",
    },
    "Legal Reviewer": {
        "cases:read",
        "evidence:read", "evidence:verify",
        "legal:read", "legal:assess", "legal:manage",
        "reports:generate", "reports:read",
        "settings:read",
    },
}

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False


def create_access_token(data: Dict[str, Any], expires_minutes: Optional[int] = None) -> str:
    """Create a signed JWT token."""
    settings = get_settings()
    expire_delta = timedelta(
        minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    now = datetime.now(timezone.utc)
    payload = {
        **data,
        "iat": now,
        "exp": now + expire_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT token."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal and unsafe characters from uploaded filenames."""
    base = Path(filename or "evidence_file").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "evidence_file"


def compute_sha256_bytes(data: bytes) -> str:
    """Compute hex SHA-256 digest for in-memory bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute hex SHA-256 digest by streaming a file from disk."""
    digest = hashlib.sha256()
    with open(file_path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Dict[str, Any]:
    """FastAPI dependency returning the authenticated user payload from JWT."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication claims.",
        )
    return {
        "user_id": user_id,
        "username": payload.get("username", ""),
        "full_name": payload.get("full_name", ""),
        "role": payload.get("role", "Investigator"),
        "badge_id": payload.get("badge_id", ""),
        "lab_unit": payload.get("lab_unit", ""),
    }


def require_permission(permission: str):
    """Dependency factory enforcing RBAC permission checks."""

    async def _check(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        role = user.get("role", "")
        perms = ROLE_PERMISSIONS.get(role, set())
        if permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' lacks required permission '{permission}'.",
            )
        return user

    return _check


def require_roles(allowed_roles: Iterable[str]):
    """Dependency factory enforcing explicit role membership."""
    allowed = set(allowed_roles)

    async def _check(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user.get("role") not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to roles: {', '.join(sorted(allowed))}.",
            )
        return user

    return _check
