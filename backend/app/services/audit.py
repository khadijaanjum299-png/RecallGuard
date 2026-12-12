"""Audit logging and chain-of-custody recording service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def record_audit_event(
    db: Any,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    actor: Dict[str, Any],
    case_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Append an immutable forensic audit entry to audit_logs."""
    entry = {
        "audit_id": f"AUD-{uuid.uuid4().hex[:10].upper()}",
        "timestamp": utc_now_iso(),
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "case_id": case_id,
        "actor_user_id": actor.get("user_id", "system"),
        "actor_username": actor.get("username", "system"),
        "actor_role": actor.get("role", "System"),
        "details": details or {},
    }
    await db["audit_logs"].insert_one(entry)
    return entry


async def append_chain_of_custody(
    db: Any,
    *,
    evidence_id: str,
    case_id: str,
    event_type: str,
    actor: Dict[str, Any],
    notes: str = "",
    location: str = "Digital Evidence Vault",
) -> Dict[str, Any]:
    """Append a chain-of-custody event to an evidence record and log to audit_logs."""
    custody_entry = {
        "event_id": f"COC-{uuid.uuid4().hex[:10].upper()}",
        "event_type": event_type,
        "timestamp": utc_now_iso(),
        "user_id": actor.get("user_id", "system"),
        "username": actor.get("username", "system"),
        "full_name": actor.get("full_name", actor.get("username", "system")),
        "role": actor.get("role", "System"),
        "location": location,
        "notes": notes,
    }
    await db["evidence"].update_one(
        {"evidence_id": evidence_id},
        {"$push": {"chain_of_custody": custody_entry}},
    )
    await record_audit_event(
        db,
        action=f"chain_of_custody:{event_type}",
        resource_type="evidence",
        resource_id=evidence_id,
        actor=actor,
        case_id=case_id,
        details={"event_type": event_type, "notes": notes, "location": location},
    )
    return custody_entry
