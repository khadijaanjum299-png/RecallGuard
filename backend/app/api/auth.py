"""Authentication and user profile routes."""

from __future__ import annotations

import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.database import get_db
from app.models.schemas import LoginRequest, RegisterRequest, TokenResponse, UserProfile
from app.services.audit import record_audit_event, utc_now_iso

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_user_profile(doc: Dict[str, Any]) -> UserProfile:
    return UserProfile(
        user_id=doc["user_id"],
        username=doc["username"],
        full_name=doc["full_name"],
        role=doc["role"],
        badge_id=doc.get("badge_id", ""),
        lab_unit=doc.get("lab_unit", ""),
        created_at=doc.get("created_at"),
    )


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: Any = Depends(get_db)) -> TokenResponse:
    """Authenticate an investigator, analyst, legal reviewer, or administrator."""
    user = await db["users"].find_one({"username": payload.username.strip().lower()})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    token = create_access_token(
        {
            "sub": user["user_id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "badge_id": user.get("badge_id", ""),
            "lab_unit": user.get("lab_unit", ""),
        }
    )
    await record_audit_event(
        db,
        action="auth:login",
        resource_type="user",
        resource_id=user["user_id"],
        actor={
            "user_id": user["user_id"],
            "username": user["username"],
            "role": user["role"],
        },
        details={"badge_id": user.get("badge_id", "")},
    )
    return TokenResponse(access_token=token, user=_to_user_profile(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: Any = Depends(get_db)) -> TokenResponse:
    """Register a new forensic laboratory user account."""
    username = payload.username.strip().lower()
    existing = await db["users"].find_one({"username": username})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already registered.",
        )

    user_id = f"USR-{uuid.uuid4().hex[:8].upper()}"
    user_doc = {
        "user_id": user_id,
        "username": username,
        "password_hash": hash_password(payload.password),
        "full_name": payload.full_name.strip(),
        "role": payload.role,
        "badge_id": payload.badge_id.strip() or f"LAB-{uuid.uuid4().hex[:4].upper()}",
        "lab_unit": payload.lab_unit.strip(),
        "created_at": utc_now_iso(),
    }
    await db["users"].insert_one(user_doc)

    token = create_access_token(
        {
            "sub": user_doc["user_id"],
            "username": user_doc["username"],
            "full_name": user_doc["full_name"],
            "role": user_doc["role"],
            "badge_id": user_doc["badge_id"],
            "lab_unit": user_doc["lab_unit"],
        }
    )
    await record_audit_event(
        db,
        action="auth:register",
        resource_type="user",
        resource_id=user_id,
        actor={"user_id": user_id, "username": username, "role": payload.role},
    )
    return TokenResponse(access_token=token, user=_to_user_profile(user_doc))


@router.get("/me", response_model=UserProfile)
async def get_me(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> UserProfile:
    """Return the authenticated user's laboratory profile."""
    user = await db["users"].find_one({"user_id": current_user["user_id"]})
    if not user:
        return UserProfile(**current_user)
    return _to_user_profile(user)
