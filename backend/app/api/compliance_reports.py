"""CourtReadiness, Pakistan Legal References, Investigation Strategy, PDF Reports, Settings & Audit Logs."""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.core.config import get_runtime_prefs, get_settings
from app.core.security import require_permission
from app.db.database import get_db
from app.models.schemas import (
    CourtReadinessAssessRequest,
    InvestigationStrategyRequest,
    LegalReferenceCreate,
    ReportGenerateRequest,
    SettingsUpdateRequest,
)
from app.services.ai.groq_client import is_external_ai_ready
from app.services.ai.strategy_service import generate_investigation_strategy
from app.services.audit import append_chain_of_custody, record_audit_event, utc_now_iso
from app.services.court_readiness_service import evaluate_court_readiness
from app.services.pdf_report_service import build_forensic_pdf
from app.services.storage import get_storage

router = APIRouter(tags=["Compliance, Strategy, Reports & Settings"])


# -------------------- CourtReadiness & Legal References --------------------

@router.post("/api/court-readiness/assess", status_code=status.HTTP_201_CREATED)
async def create_court_readiness_assessment(
    payload: CourtReadinessAssessRequest,
    current_user: Dict[str, Any] = Depends(require_permission("legal:assess")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a CourtReadiness documentation compliance checklist assessment."""
    try:
        assessment = await evaluate_court_readiness(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    await record_audit_event(
        db,
        action="court_readiness:assess",
        resource_type="court_readiness",
        resource_id=assessment["assessment_id"],
        actor=current_user,
        case_id=payload.case_id,
    )
    assessment.pop("_id", None)
    return assessment


@router.get("/api/court-readiness/case/{case_id}")
async def list_case_assessments(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("legal:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    docs = (
        await db["court_readiness_assessments"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .to_list(length=50)
    )
    return {"assessments": docs}


@router.get("/api/court-readiness/{assessment_id}")
async def get_court_readiness_assessment(
    assessment_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("legal:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    doc = await db["court_readiness_assessments"].find_one({"assessment_id": assessment_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="CourtReadiness assessment not found.")
    return doc


@router.get("/api/legal-references")
async def list_legal_references(
    current_user: Dict[str, Any] = Depends(require_permission("legal:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    refs = await db["legal_references"].find({}, {"_id": 0}).to_list(length=100)
    return {"legal_references": refs}


@router.post("/api/legal-references", status_code=status.HTTP_201_CREATED)
async def add_legal_reference(
    payload: LegalReferenceCreate,
    current_user: Dict[str, Any] = Depends(require_permission("legal:manage")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Allow Administrators or Legal Reviewers to add verified legal references."""
    ref_id = f"LEG-{uuid.uuid4().hex[:8].upper()}"
    doc = {
        "ref_id": ref_id,
        **payload.model_dump(),
        "created_at": utc_now_iso(),
        "added_by": current_user["username"],
    }
    await db["legal_references"].insert_one(doc)
    await record_audit_event(
        db,
        action="legal_ref:add",
        resource_type="legal_reference",
        resource_id=ref_id,
        actor=current_user,
    )
    doc.pop("_id", None)
    return doc


# -------------------- Investigation Strategy --------------------

@router.post("/api/investigation/recommend", status_code=status.HTTP_201_CREATED)
async def recommend_investigation_strategy(
    payload: InvestigationStrategyRequest,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    case_doc = await db["cases"].find_one({"case_id": payload.case_id}, {"_id": 0})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found.")

    result = await generate_investigation_strategy(req=payload, case_doc=case_doc)
    now = utc_now_iso()
    doc = {
        "strategy_id": f"STR-{uuid.uuid4().hex[:8].upper()}",
        "case_id": payload.case_id,
        "is_demo": case_doc.get("is_demo", False),
        "created_at": now,
        "created_by": current_user["username"],
        **result,
    }
    await db["investigation_recommendations"].insert_one(doc)
    await record_audit_event(
        db,
        action="investigation:recommend",
        resource_type="investigation_strategy",
        resource_id=doc["strategy_id"],
        actor=current_user,
        case_id=payload.case_id,
        details={"provider": result["provider"], "is_fallback": result["is_fallback"]},
    )
    doc.pop("_id", None)
    return doc


@router.get("/api/investigation/{case_id}/recommendations")
async def get_case_recommendations(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    docs = (
        await db["investigation_recommendations"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .to_list(length=30)
    )
    return {"case_id": case_id, "recommendations": docs}


# -------------------- Reports --------------------

@router.post("/api/reports/generate", status_code=status.HTTP_201_CREATED)
async def generate_report(
    payload: ReportGenerateRequest,
    current_user: Dict[str, Any] = Depends(require_permission("reports:generate")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Compile case evidence, AI analyses, and human review notes into a downloadable PDF forensic report."""
    case_doc = await db["cases"].find_one({"case_id": payload.case_id}, {"_id": 0})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found.")

    evidence_list = await db["evidence"].find({"case_id": payload.case_id}, {"_id": 0}).to_list(length=200)
    interviews = await db["interviews"].find({"case_id": payload.case_id}, {"_id": 0}).sort("session_number", 1).to_list(length=100)
    ia_filter = {"interview_id": payload.interview_id} if payload.interview_id else {"case_id": payload.case_id}
    interview_analyses = await db["interview_analyses"].find(ia_filter, {"_id": 0}).sort("created_at", -1).to_list(length=20)
    memory_findings = await db["memory_findings"].find({"case_id": payload.case_id}, {"_id": 0}).sort("created_at", -1).to_list(length=10)
    speaker_records = await db["speaker_segments"].find({"case_id": payload.case_id}, {"_id": 0}).sort("created_at", -1).to_list(length=20)
    cr_filter = {"assessment_id": payload.assessment_id} if payload.assessment_id else {"case_id": payload.case_id}
    court_assessments = await db["court_readiness_assessments"].find(cr_filter, {"_id": 0}).sort("created_at", -1).to_list(length=10)
    strategies = await db["investigation_recommendations"].find({"case_id": payload.case_id}, {"_id": 0}).sort("created_at", -1).to_list(length=10)

    now = utc_now_iso()
    report_id = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    report_doc = {
        "report_id": report_id,
        "case_id": payload.case_id,
        "case_ref": case_doc.get("case_ref", ""),
        "report_type": payload.report_type,
        "generated_by": f"{current_user.get('full_name', current_user['username'])} ({current_user['role']})",
        "analyst_notes": payload.analyst_notes.strip(),
        "human_review_status": payload.human_review_status,
        "is_demo": case_doc.get("is_demo", False),
        "created_at": now,
    }

    pdf_bytes = build_forensic_pdf(
        report_doc=report_doc,
        case_doc=case_doc,
        evidence_list=evidence_list,
        interviews=interviews,
        interview_analyses=interview_analyses,
        memory_findings=memory_findings,
        speaker_records=speaker_records,
        court_assessments=court_assessments,
        strategies=strategies,
    )
    storage = get_storage()
    filename = f"{report_id}_{payload.report_type.replace(' ', '_')}.pdf"
    storage_key = storage.save_derived("reports", filename, pdf_bytes)
    report_doc["storage_location"] = storage_key
    report_doc["file_size"] = len(pdf_bytes)

    await db["reports"].insert_one(report_doc)
    for ev in evidence_list[:10]:
        await append_chain_of_custody(
            db,
            evidence_id=ev["evidence_id"],
            case_id=payload.case_id,
            event_type="Report generated",
            actor=current_user,
            notes=f"Included in {payload.report_type} ({report_id}).",
        )
    await record_audit_event(
        db,
        action="report:generate",
        resource_type="report",
        resource_id=report_id,
        actor=current_user,
        case_id=payload.case_id,
        details={"report_type": payload.report_type},
    )
    report_doc.pop("_id", None)
    return report_doc


@router.get("/api/reports")
async def list_reports(
    case_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(require_permission("reports:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    filt = {"case_id": case_id} if case_id else {}
    reports = await db["reports"].find(filt, {"_id": 0}).sort("created_at", -1).to_list(length=100)
    return {"reports": reports}


@router.get("/api/reports/{report_id}/download")
async def download_report_pdf(
    report_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("reports:read")),
    db: Any = Depends(get_db),
) -> Response:
    rpt = await db["reports"].find_one({"report_id": report_id}, {"_id": 0})
    if not rpt:
        raise HTTPException(status_code=404, detail="Report not found.")

    storage = get_storage()
    path = storage.resolve_path(rpt["storage_location"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF file missing on storage.")

    await record_audit_event(
        db,
        action="report:download",
        resource_type="report",
        resource_id=report_id,
        actor=current_user,
        case_id=rpt["case_id"],
    )
    return Response(
        content=path.read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
    )


# -------------------- Settings & Audit Logs --------------------

@router.get("/api/settings")
async def get_system_settings(
    current_user: Dict[str, Any] = Depends(require_permission("settings:read")),
) -> Dict[str, Any]:
    """Return non-secret AI, upload, and diarization configuration status."""
    settings = get_settings()
    prefs = get_runtime_prefs()
    ai_ready, ai_msg = is_external_ai_ready()
    return {
        "external_ai_enabled": prefs.external_ai_enabled,
        "groq_api_configured": bool(settings.GROQ_API_KEY.strip()),
        "groq_ready": ai_ready,
        "groq_status_message": ai_msg,
        "groq_base_url": settings.GROQ_BASE_URL,
        "groq_chat_model": prefs.groq_chat_model,
        "groq_stt_model": prefs.groq_stt_model,
        "require_human_review_for_reports": prefs.require_human_review_for_reports,
        "diarization_mode": prefs.diarization_mode,
        "hf_diarization_configured": bool(settings.HF_DIARIZATION_TOKEN.strip()),
        "max_upload_size_mb": settings.MAX_UPLOAD_SIZE_MB,
        "app_env": settings.APP_ENV,
    }


@router.put("/api/settings")
async def update_system_settings(
    payload: SettingsUpdateRequest,
    current_user: Dict[str, Any] = Depends(require_permission("settings:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Update runtime AI toggle and model preferences (Administrators only)."""
    prefs = get_runtime_prefs()
    if payload.external_ai_enabled is not None:
        prefs.external_ai_enabled = payload.external_ai_enabled
    if payload.groq_chat_model:
        prefs.groq_chat_model = payload.groq_chat_model.strip()
    if payload.groq_stt_model:
        prefs.groq_stt_model = payload.groq_stt_model.strip()
    if payload.require_human_review_for_reports is not None:
        prefs.require_human_review_for_reports = payload.require_human_review_for_reports
    if payload.diarization_mode is not None:
        prefs.diarization_mode = payload.diarization_mode

    await record_audit_event(
        db,
        action="settings:update",
        resource_type="settings",
        resource_id="runtime",
        actor=current_user,
        details=payload.model_dump(exclude_none=True),
    )
    return await get_system_settings(current_user=current_user)


@router.get("/api/audit-logs")
async def list_audit_logs(
    case_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    filt = {"case_id": case_id} if case_id else {}
    logs = await db["audit_logs"].find(filt, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(length=limit)
    return {"audit_logs": logs}
