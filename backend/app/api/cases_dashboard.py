"""Dashboard statistics, demo seeder endpoint, and Case Management routes."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import require_permission
from app.db.database import get_db
from app.models.schemas import CaseCreate, CaseUpdate
from app.services.audit import record_audit_event, utc_now_iso
from app.services.seed import load_demonstration_case

router = APIRouter(tags=["Dashboard & Cases"])


@router.get("/api/dashboard/stats")
async def get_dashboard_stats(
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Return real database counts and distributions for the forensic dashboard."""
    cases = await db["cases"].find({}, {"_id": 0}).to_list(length=500)
    evidence = await db["evidence"].find({}, {"_id": 0}).to_list(length=1000)
    interviews = await db["interviews"].find({}, {"_id": 0}).to_list(length=1000)
    interview_analyses = await db["interview_analyses"].find({}, {"_id": 0}).to_list(length=500)
    memory_findings = await db["memory_findings"].find({}, {"_id": 0}).to_list(length=500)
    assessments = await db["court_readiness_assessments"].find({}, {"_id": 0}).to_list(length=500)
    reports = await db["reports"].find({}, {"_id": 0}).to_list(length=500)

    active_cases = sum(1 for c in cases if c.get("status") in ("Open", "Active Investigation"))
    pending_reviews = sum(1 for c in cases if c.get("status") == "Pending Review") + sum(
        1 for a in assessments if a.get("checks_pending", 0) > 0
    )
    audio_recordings = sum(
        1
        for e in evidence
        if str(e.get("mime_type", "")).startswith(("audio/", "video/mp4"))
        or str(e.get("evidence_type", "")).lower().startswith("audio")
    )

    # Distributions for Recharts
    status_counts: Dict[str, int] = {}
    for c in cases:
        st = c.get("status", "Unknown")
        status_counts[st] = status_counts.get(st, 0) + 1

    evidence_types: Dict[str, int] = {}
    verification_counts = {"Verified": 0, "Mismatch": 0, "Pending/Demo": 0}
    for e in evidence:
        et = e.get("evidence_type", "Other")
        evidence_types[et] = evidence_types.get(et, 0) + 1
        st = str(e.get("status", ""))
        if "Mismatch" in st:
            verification_counts["Mismatch"] += 1
        elif "Verified" in st:
            verification_counts["Verified"] += 1
        else:
            verification_counts["Pending/Demo"] += 1

    return {
        "is_empty": len(cases) == 0,
        "counts": {
            "total_cases": len(cases),
            "active_investigations": active_cases,
            "total_evidence_files": len(evidence),
            "interview_recordings": audio_recordings,
            "total_interviews": len(interviews),
            "completed_analyses": len(interview_analyses) + len(memory_findings),
            "pending_forensic_reviews": pending_reviews,
            "court_readiness_assessments": len(assessments),
            "generated_reports": len(reports),
        },
        "investigation_status_chart": [
            {"name": k, "count": v} for k, v in status_counts.items()
        ],
        "evidence_type_distribution": [
            {"name": k, "count": v} for k, v in evidence_types.items()
        ],
        "evidence_verification_status": verification_counts,
        "has_demo_data": any(c.get("is_demo") for c in cases),
    }


@router.get("/api/dashboard/recent-activity")
async def get_recent_activity(
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Return recent investigations, evidence uploads, AI findings, audit timeline, and pending actions."""
    recent_cases = await db["cases"].find({}, {"_id": 0}).sort("updated_at", -1).limit(5).to_list(length=5)
    recent_evidence = await db["evidence"].find({}, {"_id": 0}).sort("upload_timestamp", -1).limit(5).to_list(length=5)
    recent_ia = await db["interview_analyses"].find({}, {"_id": 0}).sort("created_at", -1).limit(4).to_list(length=4)
    recent_mem = await db["memory_findings"].find({}, {"_id": 0}).sort("created_at", -1).limit(4).to_list(length=4)
    recent_audit = await db["audit_logs"].find({}, {"_id": 0}).sort("timestamp", -1).limit(12).to_list(length=12)

    recent_findings: List[Dict[str, Any]] = []
    for ia in recent_ia:
        recent_findings.append(
            {
                "id": ia.get("analysis_id"),
                "module": "Interview Analysis",
                "case_id": ia.get("case_id"),
                "summary": ia.get("summary"),
                "created_at": ia.get("created_at"),
                "is_demo": ia.get("is_demo", False),
                "is_fallback": ia.get("is_fallback", False),
            }
        )
    for mf in recent_mem:
        recent_findings.append(
            {
                "id": mf.get("analysis_id"),
                "module": "Memory Integrity",
                "case_id": mf.get("case_id"),
                "summary": mf.get("summary"),
                "created_at": mf.get("created_at"),
                "is_demo": mf.get("is_demo", False),
                "is_fallback": mf.get("is_fallback", False),
            }
        )
    recent_findings.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)

    # Pending analyst actions derived from real records
    pending_actions: List[Dict[str, str]] = []
    unreviewed_transcripts = await db["transcripts"].find({"human_reviewed": False}, {"_id": 0}).limit(5).to_list(length=5)
    for tr in unreviewed_transcripts:
        pending_actions.append(
            {
                "action": f"Verify transcript {tr['transcript_id']} against original evidence",
                "case_id": tr.get("case_id", ""),
                "priority": "High",
                "route": "/audio",
            }
        )
    unverified_ev = await db["evidence"].find({"status": "Pending Verification"}, {"_id": 0}).limit(5).to_list(length=5)
    for ev in unverified_ev:
        pending_actions.append(
            {
                "action": f"Run SHA-256 verification on {ev['original_filename']}",
                "case_id": ev.get("case_id", ""),
                "priority": "Medium",
                "route": "/evidence",
            }
        )

    return {
        "recent_investigations": recent_cases,
        "recently_uploaded_evidence": recent_evidence,
        "recent_ai_findings": recent_findings[:6],
        "activity_timeline": recent_audit,
        "pending_analyst_actions": pending_actions,
    }


@router.post("/api/demo/load-case")
async def trigger_demo_case(
    current_user: Dict[str, Any] = Depends(require_permission("cases:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Load the fictional RG-2026-001 Riverside Robbery demonstration case."""
    result = await load_demonstration_case(db, current_user)
    return {
        **result,
        "message": (
            "Demonstration case RG-2026-001 is already loaded."
            if result["already_loaded"]
            else "DEMO DATA — FICTIONAL SCENARIO (RG-2026-001) loaded successfully."
        ),
    }


@router.get("/api/cases")
async def list_cases(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """List investigation cases with optional search and status filter."""
    filt: Dict[str, Any] = {}
    if status_filter and status_filter != "All":
        filt["status"] = status_filter
    if q:
        filt["$or"] = [
            {"case_ref": {"$regex": q, "$options": "i"}},
            {"title": {"$regex": q, "$options": "i"}},
            {"location": {"$regex": q, "$options": "i"}},
            {"assigned_investigator": {"$regex": q, "$options": "i"}},
        ]
    cases = await db["cases"].find(filt, {"_id": 0}).sort("updated_at", -1).to_list(length=200)
    return {"cases": cases, "total": len(cases)}


@router.post("/api/cases", status_code=status.HTTP_201_CREATED)
async def create_case(
    payload: CaseCreate,
    current_user: Dict[str, Any] = Depends(require_permission("cases:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Create a new investigation case."""
    dup = await db["cases"].find_one({"case_ref": payload.case_ref.strip()})
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case reference '{payload.case_ref}' already exists.",
        )

    now = utc_now_iso()
    case_id = f"CASE-{uuid.uuid4().hex[:8].upper()}"
    doc = {
        "case_id": case_id,
        "case_ref": payload.case_ref.strip(),
        "title": payload.title.strip(),
        "category": payload.category,
        "incident_description": payload.incident_description.strip(),
        "incident_date": payload.incident_date.strip(),
        "location": payload.location.strip(),
        "status": payload.status,
        "assigned_investigator": payload.assigned_investigator.strip(),
        "suspected_offences": payload.suspected_offences,
        "witness_pseudonyms": payload.witness_pseudonyms,
        "investigation_notes": payload.investigation_notes.strip(),
        "is_demo": False,
        "created_at": now,
        "updated_at": now,
        "created_by": current_user["username"],
        "history": [
            {
                "timestamp": now,
                "action": "Case created",
                "user": current_user["username"],
            }
        ],
    }
    await db["cases"].insert_one(doc)
    await record_audit_event(
        db,
        action="case:create",
        resource_type="case",
        resource_id=case_id,
        actor=current_user,
        case_id=case_id,
        details={"case_ref": doc["case_ref"]},
    )
    doc.pop("_id", None)
    return doc


@router.get("/api/cases/{case_id}")
async def get_case_detail(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Fetch a single case with associated evidence, interviews, and reports."""
    case_doc = await db["cases"].find_one({"case_id": case_id}, {"_id": 0})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found.")

    evidence = await db["evidence"].find({"case_id": case_id}, {"_id": 0}).to_list(length=200)
    interviews = await db["interviews"].find({"case_id": case_id}, {"_id": 0}).sort("session_number", 1).to_list(length=100)
    reports = await db["reports"].find({"case_id": case_id}, {"_id": 0}).sort("created_at", -1).to_list(length=50)
    return {
        "case": case_doc,
        "evidence": evidence,
        "interviews": interviews,
        "reports": reports,
    }


@router.put("/api/cases/{case_id}")
async def update_case(
    case_id: str,
    payload: CaseUpdate,
    current_user: Dict[str, Any] = Depends(require_permission("cases:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Update editable fields of an investigation case and append case history."""
    existing = await db["cases"].find_one({"case_id": case_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Case not found.")

    updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if not updates:
        existing.pop("_id", None)
        return existing

    now = utc_now_iso()
    updates["updated_at"] = now
    await db["cases"].update_one(
        {"case_id": case_id},
        {
            "$set": updates,
            "$push": {
                "history": {
                    "timestamp": now,
                    "action": f"Updated fields: {', '.join(updates.keys())}",
                    "user": current_user["username"],
                }
            },
        },
    )
    await record_audit_event(
        db,
        action="case:update",
        resource_type="case",
        resource_id=case_id,
        actor=current_user,
        case_id=case_id,
        details={"updated_fields": list(updates.keys())},
    )
    updated = await db["cases"].find_one({"case_id": case_id}, {"_id": 0})
    return updated


@router.delete("/api/cases/{case_id}")
async def archive_or_delete_case(
    case_id: str,
    permanent: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(require_permission("cases:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Archive a case by default, or permanently delete if Administrator requests permanent=true."""
    existing = await db["cases"].find_one({"case_id": case_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Case not found.")

    now = utc_now_iso()
    if permanent:
        if current_user.get("role") != "Administrator":
            raise HTTPException(
                status_code=403,
                detail="Only Administrators may permanently delete case records; use archive instead.",
            )
        await db["cases"].delete_one({"case_id": case_id})
        await record_audit_event(
            db,
            action="case:delete_permanent",
            resource_type="case",
            resource_id=case_id,
            actor=current_user,
            case_id=case_id,
        )
        return {"status": "deleted", "case_id": case_id}

    await db["cases"].update_one(
        {"case_id": case_id},
        {
            "$set": {"status": "Archived", "updated_at": now},
            "$push": {
                "history": {
                    "timestamp": now,
                    "action": "Case archived",
                    "user": current_user["username"],
                }
            },
        },
    )
    await record_audit_event(
        db,
        action="case:archive",
        resource_type="case",
        resource_id=case_id,
        actor=current_user,
        case_id=case_id,
    )
    return {"status": "archived", "case_id": case_id}
