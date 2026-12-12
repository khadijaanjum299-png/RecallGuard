"""Evidence Vault routes: validated uploads, SHA-256 integrity checks, and chain of custody."""

from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.security import (
    compute_sha256_bytes,
    compute_sha256_file,
    require_permission,
    sanitize_filename,
)
from app.db.database import get_db
from app.models.schemas import CustodyEventRequest
from app.services.audit import append_chain_of_custody, record_audit_event, utc_now_iso
from app.services.storage import get_storage

router = APIRouter(prefix="/api/evidence", tags=["Evidence Vault"])

ALLOWED_EXTENSIONS = {
    ".mp3": ("audio/mpeg", "Audio Recording"),
    ".wav": ("audio/wav", "Audio Recording"),
    ".m4a": ("audio/mp4", "Audio Recording"),
    ".mp4": ("video/mp4", "Video / Audio Recording"),
    ".pdf": ("application/pdf", "Document (PDF)"),
    ".txt": ("text/plain", "Text Statement / Transcript"),
    ".csv": ("text/csv", "Structured Log (CSV)"),
    ".jpg": ("image/jpeg", "Photographic Evidence"),
    ".jpeg": ("image/jpeg", "Photographic Evidence"),
    ".png": ("image/png", "Photographic Evidence"),
}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_evidence(
    case_id: str = Form(...),
    evidence_type: Optional[str] = Form(default=None),
    collector_name: str = Form(default=""),
    collection_notes: str = Form(default=""),
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(require_permission("evidence:upload")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Validate, hash (SHA-256), and immutably preserve an uploaded digital evidence file."""
    case_doc = await db["cases"].find_one({"case_id": case_id})
    if not case_doc:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")

    safe_name = sanitize_filename(file.filename or "upload.bin")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS.keys()))}",
        )

    settings = get_settings()
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    expected_mime, default_type = ALLOWED_EXTENSIONS[ext]
    mime_type = file.content_type or mimetypes.guess_type(safe_name)[0] or expected_mime
    sha256_hex = compute_sha256_bytes(raw_bytes)
    evidence_id = f"EVD-{uuid.uuid4().hex[:8].upper()}"
    now = utc_now_iso()

    storage = get_storage()
    storage_key = storage.save_original_evidence(case_id, evidence_id, safe_name, raw_bytes)

    custody = []
    if collector_name.strip():
        custody.append(
            {
                "event_id": f"COC-{uuid.uuid4().hex[:8].upper()}",
                "event_type": "Evidence collected",
                "timestamp": now,
                "user_id": current_user["user_id"],
                "username": current_user["username"],
                "full_name": collector_name.strip(),
                "role": current_user["role"],
                "location": "Field / Source Acquisition",
                "notes": collection_notes.strip() or "Initial collection recorded at intake.",
            }
        )
    custody.append(
        {
            "event_id": f"COC-{uuid.uuid4().hex[:8].upper()}",
            "event_type": "Evidence uploaded",
            "timestamp": now,
            "user_id": current_user["user_id"],
            "username": current_user["username"],
            "full_name": current_user.get("full_name", current_user["username"]),
            "role": current_user["role"],
            "location": "RecallGuard Digital Evidence Vault",
            "notes": f"Original file preserved immutably; SHA-256: {sha256_hex}",
        }
    )

    doc = {
        "evidence_id": evidence_id,
        "case_id": case_id,
        "original_filename": safe_name,
        "mime_type": mime_type,
        "evidence_type": (evidence_type or "").strip() or default_type,
        "file_size": len(raw_bytes),
        "sha256": sha256_hex,
        "upload_timestamp": now,
        "uploaded_by": current_user["username"],
        "status": "Integrity Verified",
        "last_verified_at": now,
        "storage_location": storage_key,
        "is_demo": False,
        "chain_of_custody": custody,
    }
    await db["evidence"].insert_one(doc)
    await record_audit_event(
        db,
        action="evidence:upload",
        resource_type="evidence",
        resource_id=evidence_id,
        actor=current_user,
        case_id=case_id,
        details={"filename": safe_name, "sha256": sha256_hex, "size": len(raw_bytes)},
    )
    doc.pop("_id", None)
    return doc


@router.get("")
async def list_evidence(
    case_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """List preserved evidence records, optionally filtered by case_id."""
    filt = {"case_id": case_id} if case_id else {}
    items = await db["evidence"].find(filt, {"_id": 0}).sort("upload_timestamp", -1).to_list(length=500)
    return {"evidence": items, "total": len(items)}


@router.get("/{evidence_id}")
async def get_evidence_detail(
    evidence_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Inspect evidence metadata and automatically log evidence access."""
    doc = await db["evidence"].find_one({"evidence_id": evidence_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence item not found.")

    await record_audit_event(
        db,
        action="evidence:access_metadata",
        resource_type="evidence",
        resource_id=evidence_id,
        actor=current_user,
        case_id=doc["case_id"],
    )
    return doc


@router.get("/{evidence_id}/file")
async def stream_evidence_file(
    evidence_id: str,
    download: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> FileResponse:
    """Serve the preserved original evidence file for playback or authorized export."""
    doc = await db["evidence"].find_one({"evidence_id": evidence_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence item not found.")

    storage = get_storage()
    try:
        file_path = storage.resolve_path(doc["storage_location"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Stored original evidence file is missing on disk.")

    event_type = "Evidence exported" if download else "Evidence accessed"
    await append_chain_of_custody(
        db,
        evidence_id=evidence_id,
        case_id=doc["case_id"],
        event_type=event_type,
        actor=current_user,
        notes=f"File {'downloaded' if download else 'streamed'} via Evidence Vault.",
    )
    headers = (
        {"Content-Disposition": f'attachment; filename="{doc["original_filename"]}"'}
        if download
        else {}
    )
    return FileResponse(
        path=str(file_path),
        media_type=doc.get("mime_type", "application/octet-stream"),
        headers=headers,
    )


@router.post("/{evidence_id}/verify")
async def verify_evidence_integrity(
    evidence_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:verify")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Recalculate SHA-256 of the preserved original file and compare against the recorded digest."""
    doc = await db["evidence"].find_one({"evidence_id": evidence_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence item not found.")

    storage = get_storage()
    now = utc_now_iso()
    try:
        file_path = storage.resolve_path(doc["storage_location"])
    except Exception:
        file_path = Path("__missing__")

    if not file_path.is_file():
        await db["evidence"].update_one(
            {"evidence_id": evidence_id},
            {"$set": {"status": "Verification unavailable", "last_verified_at": now}},
        )
        await append_chain_of_custody(
            db,
            evidence_id=evidence_id,
            case_id=doc["case_id"],
            event_type="Evidence examined",
            actor=current_user,
            notes="SHA-256 verification unavailable: stored file missing.",
        )
        return {
            "evidence_id": evidence_id,
            "result": "Verification unavailable",
            "recorded_sha256": doc["sha256"],
            "computed_sha256": None,
            "verified_at": now,
            "explanation": "Stored original file could not be located on storage backend.",
        }

    computed = compute_sha256_file(file_path)
    matched = computed == doc["sha256"]
    result_label = "Integrity verified" if matched else "Integrity mismatch"

    await db["evidence"].update_one(
        {"evidence_id": evidence_id},
        {"$set": {"status": result_label, "last_verified_at": now}},
    )
    await append_chain_of_custody(
        db,
        evidence_id=evidence_id,
        case_id=doc["case_id"],
        event_type="Evidence examined",
        actor=current_user,
        notes=f"SHA-256 check result: {result_label} (computed={computed}).",
    )
    return {
        "evidence_id": evidence_id,
        "result": result_label,
        "recorded_sha256": doc["sha256"],
        "computed_sha256": computed,
        "verified_at": now,
        "explanation": (
            "Stored file bytes match the recorded SHA-256 digest. Note: a valid hash proves "
            "the file bytes have not changed since intake; it does not by itself prove original recording authenticity."
            if matched
            else "CRITICAL: Computed SHA-256 digest does NOT match the recorded intake hash. File bytes may have been altered or corrupted."
        ),
    }


@router.get("/{evidence_id}/chain-of-custody")
async def get_chain_of_custody(
    evidence_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Return full chronological chain-of-custody history for an evidence item."""
    doc = await db["evidence"].find_one({"evidence_id": evidence_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    return {
        "evidence_id": evidence_id,
        "case_id": doc["case_id"],
        "original_filename": doc["original_filename"],
        "sha256": doc["sha256"],
        "chain_of_custody": doc.get("chain_of_custody", []),
    }


@router.post("/{evidence_id}/chain-of-custody", status_code=status.HTTP_201_CREATED)
async def add_chain_of_custody_event(
    evidence_id: str,
    payload: CustodyEventRequest,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:upload")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Append a formal chain-of-custody entry (transfer, examination, export, etc.)."""
    doc = await db["evidence"].find_one({"evidence_id": evidence_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    entry = await append_chain_of_custody(
        db,
        evidence_id=evidence_id,
        case_id=doc["case_id"],
        event_type=payload.event_type,
        actor=current_user,
        notes=payload.notes,
        location=payload.location,
    )
    return entry
