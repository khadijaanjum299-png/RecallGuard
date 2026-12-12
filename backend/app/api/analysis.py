"""Interview Analysis and Cross-Interview Memory Integrity routes."""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.core.config import get_settings
from app.core.security import compute_sha256_bytes, require_permission, sanitize_filename
from app.db.database import get_db
from app.models.schemas import (
    InterviewCreate,
    MemoryAnalyseRequest,
    MemoryClassificationCorrection,
)
from app.services.ai.interview_analysis_service import analyse_interview_transcript
from app.services.ai.memory_integrity_service import analyse_memory_integrity
from app.services.audit import record_audit_event, utc_now_iso
from app.services.storage import get_storage

router = APIRouter(tags=["Interview & Memory Integrity"])


_TS_PREFIX_RE = re.compile(
    r"^\[(\d+(?:\.\d+)?)s?\s*[-–]\s*(\d+(?:\.\d+)?)s?\]\s*(.+)$",
    re.IGNORECASE,
)
_HEADER_KEY_RE = re.compile(
    r"^(STATEMENT\s+ID|RECORDING\s+ID|CASE\s+ID|SPEAKER|INTERVIEW\s+DATE|DATE|TYPE|ROLE|WITNESS|TITLE)\s*:\s*(.+)$",
    re.IGNORECASE,
)
_BOILERPLATE_RE = re.compile(
    r"^(SIMULATED\s+DEMO\s+DATA|DEMO\s+DATA|END\s+OF\s+(?:STATEMENT|INTERVIEW|TRANSCRIPT))\b",
    re.IGNORECASE,
)


def _parse_txt_transcript(raw_text: str, default_speaker: str) -> tuple[List[Dict[str, Any]], Dict[str, str]]:
    """Parse uploaded .txt interview or recollection text into structured transcript segments."""
    meta: Dict[str, str] = {}
    segments: List[Dict[str, Any]] = []
    active_speaker = default_speaker.strip() or "Witness"

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _BOILERPLATE_RE.match(line):
            continue
        hdr = _HEADER_KEY_RE.match(line)
        if hdr:
            key = hdr.group(1).upper().replace("  ", " ")
            val = hdr.group(2).strip()
            meta[key] = val
            if key == "SPEAKER" and val:
                active_speaker = val
            continue

        start_t = float(len(segments) * 10.0)
        end_t = float((len(segments) + 1) * 10.0)
        body = line

        ts_match = _TS_PREFIX_RE.match(line)
        if ts_match:
            try:
                start_t = float(ts_match.group(1))
                end_t = float(ts_match.group(2))
            except ValueError:
                pass
            body = ts_match.group(3).strip()

        colon_idx = body.find(":")
        if 0 < colon_idx <= 40:
            prefix = body[:colon_idx].strip()
            rest = body[colon_idx + 1:].strip()
            if rest and not re.match(r"^\d{1,2}$", prefix):
                speaker_label = prefix
                text_val = rest
            else:
                speaker_label = active_speaker
                text_val = body
        else:
            speaker_label = active_speaker
            text_val = body

        if text_val:
            segments.append(
                {
                    "speaker_label": speaker_label,
                    "text": text_val,
                    "start_time": start_t,
                    "end_time": end_t,
                }
            )

    if not segments and raw_text.strip():
        segments.append(
            {
                "speaker_label": active_speaker,
                "text": raw_text.strip(),
                "start_time": 0.0,
                "end_time": 10.0,
            }
        )
    return segments, meta


@router.post("/api/interviews/upload-txt", status_code=status.HTTP_201_CREATED)
async def upload_interview_txt(
    case_id: str = Form(...),
    witness_pseudonym: str = Form(default="Witness-A"),
    session_role: str = Form(default="initial"),
    title: str = Form(default=""),
    session_number: Optional[int] = Form(default=None),
    interview_date: str = Form(default=""),
    interviewer_label: str = Form(default=""),
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(require_permission("evidence:upload")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Upload a .txt interview transcript, preserve it in Evidence Vault, and save a structured interview session."""
    case_doc = await db["cases"].find_one({"case_id": case_id})
    if not case_doc:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")

    safe_name = sanitize_filename(file.filename or "interview.txt")
    ext = Path(safe_name).suffix.lower()
    if ext != ".txt":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .txt transcript files are supported for interview text upload.",
        )

    settings = get_settings()
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded transcript file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )

    try:
        raw_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("latin-1", errors="replace")

    clean_witness = witness_pseudonym.strip() or "Witness-A"
    parsed_segments, parsed_meta = _parse_txt_transcript(raw_text, default_speaker=clean_witness)

    now = utc_now_iso()
    evidence_id = f"EVD-{uuid.uuid4().hex[:8].upper()}"
    interview_id = f"INT-{uuid.uuid4().hex[:8].upper()}"
    transcript_id = f"TRN-{uuid.uuid4().hex[:8].upper()}"
    sha256_hex = compute_sha256_bytes(raw_bytes)

    storage = get_storage()
    storage_key = storage.save_original_evidence(case_id, evidence_id, safe_name, raw_bytes)

    actor_name = current_user.get("full_name") or current_user["username"]
    role_clean = session_role.strip().lower()
    if session_number is None:
        existing_count = await db["interviews"].count_documents({"case_id": case_id})
        resolved_session_num = existing_count + 1
    else:
        resolved_session_num = max(1, session_number)

    resolved_type = (
        "Follow-up Witness Interview"
        if role_clean in ("followup", "follow-up", "follow_up")
        else "Initial Witness Interview"
    )
    resolved_title = title.strip() or (
        f"{'Follow-up' if role_clean in ('followup', 'follow-up', 'follow_up') else 'Initial'} Interview — {safe_name}"
    )
    resolved_date = interview_date.strip() or parsed_meta.get("INTERVIEW DATE") or parsed_meta.get("DATE") or now[:10]
    resolved_interviewer = interviewer_label.strip() or actor_name

    ev_doc = {
        "evidence_id": evidence_id,
        "case_id": case_id,
        "original_filename": safe_name,
        "mime_type": "text/plain",
        "evidence_type": "Text Statement / Transcript",
        "file_size": len(raw_bytes),
        "sha256": sha256_hex,
        "upload_timestamp": now,
        "uploaded_by": current_user["username"],
        "status": "Integrity Verified",
        "last_verified_at": now,
        "storage_location": storage_key,
        "is_demo": False,
        "chain_of_custody": [
            {
                "event_id": f"COC-{uuid.uuid4().hex[:8].upper()}",
                "event_type": "Evidence uploaded",
                "timestamp": now,
                "user_id": current_user["user_id"],
                "username": current_user["username"],
                "full_name": actor_name,
                "role": current_user["role"],
                "location": "RecallGuard Memory Integrity Intake",
                "notes": f"Original .txt interview preserved immutably; SHA-256: {sha256_hex}",
            }
        ],
    }
    await db["evidence"].insert_one(ev_doc)

    await db["transcripts"].insert_one(
        {
            "transcript_id": transcript_id,
            "interview_id": interview_id,
            "evidence_id": evidence_id,
            "case_id": case_id,
            "source": f"Uploaded TXT Transcript ({safe_name})",
            "is_fallback": False,
            "external_ai_used": False,
            "language": "en",
            "original_text": raw_text,
            "working_text": "\n".join(f"{s['speaker_label']}: {s['text']}" for s in parsed_segments),
            "human_reviewed": True,
            "review_notes": f"Uploaded via Memory Integrity ({resolved_type}).",
            "is_demo": False,
            "created_at": now,
            "updated_at": now,
        }
    )

    for idx, seg in enumerate(parsed_segments):
        await db["transcript_segments"].insert_one(
            {
                "segment_id": f"SEG-{uuid.uuid4().hex[:8].upper()}",
                "transcript_id": transcript_id,
                "interview_id": interview_id,
                "case_id": case_id,
                "index": idx,
                "start_time": float(seg["start_time"]),
                "end_time": float(seg["end_time"]),
                "speaker_label": seg["speaker_label"],
                "original_text": seg["text"],
                "corrected_text": seg["text"],
                "uncertain_words": [],
                "annotation": "",
                "evidence_refs": [evidence_id],
                "is_demo": False,
            }
        )

    interview_doc = {
        "interview_id": interview_id,
        "case_id": case_id,
        "evidence_id": evidence_id,
        "transcript_id": transcript_id,
        "title": resolved_title,
        "session_number": resolved_session_num,
        "session_role": "followup" if role_clean in ("followup", "follow-up", "follow_up") else "initial",
        "interview_date": resolved_date,
        "location": "Transcript Upload Intake",
        "interviewer_label": resolved_interviewer,
        "witness_pseudonym": clean_witness,
        "interview_type": resolved_type,
        "procedure_notes": f"Preserved from {safe_name} (SHA-256: {sha256_hex[:16]}...)",
        "is_demo": False,
        "created_at": now,
        "created_by": current_user["username"],
    }
    await db["interviews"].insert_one(interview_doc)

    await record_audit_event(
        db,
        action="interview:upload_txt",
        resource_type="interview",
        resource_id=interview_id,
        actor=current_user,
        case_id=case_id,
        details={"evidence_id": evidence_id, "filename": safe_name, "segments": len(parsed_segments)},
    )
    interview_doc.pop("_id", None)
    return {
        "interview": interview_doc,
        "evidence_id": evidence_id,
        "transcript_id": transcript_id,
        "segments_count": len(parsed_segments),
    }


@router.get("/api/interviews")
async def list_interviews(
    case_id: Optional[str] = Query(default=None),
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    filt = {"case_id": case_id} if case_id else {}
    items = (
        await db["interviews"]
        .find(filt, {"_id": 0})
        .sort([("case_id", 1), ("session_number", 1)])
        .to_list(length=300)
    )
    return {"interviews": items, "total": len(items)}


@router.post("/api/interviews", status_code=status.HTTP_201_CREATED)
async def create_interview(
    payload: InterviewCreate,
    current_user: Dict[str, Any] = Depends(require_permission("cases:write")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Create an interview session linked to a case and optional evidence/transcript or manual segments."""
    case_doc = await db["cases"].find_one({"case_id": payload.case_id})
    if not case_doc:
        raise HTTPException(status_code=404, detail=f"Case '{payload.case_id}' not found.")

    now = utc_now_iso()
    interview_id = f"INT-{uuid.uuid4().hex[:8].upper()}"
    transcript_id = payload.transcript_id

    if not transcript_id and payload.manual_segments:
        transcript_id = f"TRN-{uuid.uuid4().hex[:8].upper()}"
        full_text = "\n".join(
            f"{s.get('speaker_label', 'Speaker Unassigned')}: {s.get('text', '')}"
            for s in payload.manual_segments
        )
        await db["transcripts"].insert_one(
            {
                "transcript_id": transcript_id,
                "interview_id": interview_id,
                "evidence_id": payload.evidence_id,
                "case_id": payload.case_id,
                "source": "Manual Analyst Transcript Entry",
                "is_fallback": False,
                "external_ai_used": False,
                "language": "en",
                "original_text": full_text,
                "working_text": full_text,
                "human_reviewed": True,
                "review_notes": "Entered manually by investigator/analyst.",
                "is_demo": False,
                "created_at": now,
                "updated_at": now,
            }
        )
        for idx, s in enumerate(payload.manual_segments):
            await db["transcript_segments"].insert_one(
                {
                    "segment_id": f"SEG-{uuid.uuid4().hex[:8].upper()}",
                    "transcript_id": transcript_id,
                    "interview_id": interview_id,
                    "case_id": payload.case_id,
                    "index": idx,
                    "start_time": float(s.get("start_time", idx * 10.0)),
                    "end_time": float(s.get("end_time", (idx + 1) * 10.0)),
                    "speaker_label": s.get("speaker_label", "Speaker Unassigned"),
                    "original_text": s.get("text", ""),
                    "corrected_text": s.get("text", ""),
                    "uncertain_words": [],
                    "annotation": "",
                    "evidence_refs": [payload.evidence_id] if payload.evidence_id else [],
                    "is_demo": False,
                }
            )
    elif not transcript_id and payload.evidence_id:
        tr = await db["transcripts"].find_one({"evidence_id": payload.evidence_id})
        if tr:
            transcript_id = tr["transcript_id"]

    doc = {
        "interview_id": interview_id,
        "case_id": payload.case_id,
        "evidence_id": payload.evidence_id,
        "transcript_id": transcript_id,
        "title": payload.title.strip(),
        "session_number": payload.session_number,
        "interview_date": payload.interview_date,
        "location": payload.location,
        "interviewer_label": payload.interviewer_label,
        "witness_pseudonym": payload.witness_pseudonym,
        "interview_type": payload.interview_type,
        "procedure_notes": payload.procedure_notes,
        "is_demo": False,
        "created_at": now,
        "created_by": current_user["username"],
    }
    await db["interviews"].insert_one(doc)
    await record_audit_event(
        db,
        action="interview:create",
        resource_type="interview",
        resource_id=interview_id,
        actor=current_user,
        case_id=payload.case_id,
    )
    doc.pop("_id", None)
    return doc


@router.get("/api/interviews/{interview_id}")
async def get_interview_detail(
    interview_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    iv = await db["interviews"].find_one({"interview_id": interview_id}, {"_id": 0})
    if not iv:
        raise HTTPException(status_code=404, detail="Interview not found.")

    segments: List[Dict[str, Any]] = []
    if iv.get("transcript_id"):
        segments = (
            await db["transcript_segments"]
            .find({"transcript_id": iv["transcript_id"]}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )
    else:
        segments = (
            await db["transcript_segments"]
            .find({"interview_id": interview_id}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )
    return {"interview": iv, "segments": segments}


@router.post("/api/interviews/{interview_id}/analyse")
async def run_interview_analysis(
    interview_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Classify interviewer questions and evaluate PEACE/Cognitive/TED/5W+H alignment."""
    iv = await db["interviews"].find_one({"interview_id": interview_id}, {"_id": 0})
    if not iv:
        raise HTTPException(status_code=404, detail="Interview not found.")

    segments: List[Dict[str, Any]] = []
    if iv.get("transcript_id"):
        segments = (
            await db["transcript_segments"]
            .find({"transcript_id": iv["transcript_id"]}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )
    if not segments:
        segments = (
            await db["transcript_segments"]
            .find({"interview_id": interview_id}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )

    result = await analyse_interview_transcript(interview_doc=iv, segments=segments)
    now = utc_now_iso()
    analysis_doc = {
        "analysis_id": f"IA-{uuid.uuid4().hex[:8].upper()}",
        "interview_id": interview_id,
        "case_id": iv["case_id"],
        "is_demo": iv.get("is_demo", False),
        "created_at": now,
        "created_by": current_user["username"],
        **result,
    }
    await db["interview_analyses"].insert_one(analysis_doc)
    await record_audit_event(
        db,
        action="interview:analyse",
        resource_type="interview_analysis",
        resource_id=analysis_doc["analysis_id"],
        actor=current_user,
        case_id=iv["case_id"],
        details={"provider": result["provider"], "is_fallback": result["is_fallback"]},
    )
    analysis_doc.pop("_id", None)
    return analysis_doc


@router.get("/api/interviews/{interview_id}/analysis")
async def get_interview_analysis(
    interview_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    docs = (
        await db["interview_analyses"]
        .find({"interview_id": interview_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    return {"analysis": docs[0] if docs else None}


@router.post("/api/memory/analyse")
async def run_memory_analysis(
    payload: MemoryAnalyseRequest,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Compare selected interviews for a witness pseudonym to trace detail provenance and contradictions."""
    case_doc = await db["cases"].find_one({"case_id": payload.case_id}, {"_id": 0})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found.")

    if payload.interview_ids is not None:
        # Deduplicate while preserving caller's selected order
        requested_ids: List[str] = []
        for iv_id in payload.interview_ids:
            cleaned = str(iv_id or "").strip()
            if cleaned and cleaned not in requested_ids:
                requested_ids.append(cleaned)

        if len(requested_ids) != 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please select exactly two distinct interview sessions (Initial and Follow-up) to compare.",
            )

        found_docs = (
            await db["interviews"]
            .find({"case_id": payload.case_id, "interview_id": {"$in": requested_ids}}, {"_id": 0})
            .to_list(length=10)
        )
        by_id = {d["interview_id"]: d for d in found_docs}
        missing_ids = [iv_id for iv_id in requested_ids if iv_id not in by_id]
        if missing_ids:
            raise HTTPException(
                status_code=404,
                detail=f"Selected interview(s) not found in case '{payload.case_id}': {', '.join(missing_ids)}",
            )
        # Ensure strictly ONLY those two interviews are compared, in selected order
        interviews = [by_id[iv_id] for iv_id in requested_ids]
    else:
        # Strict witness pseudonym filter — never pull unrelated witness/case interviews
        filt: Dict[str, Any] = {"case_id": payload.case_id}
        if payload.witness_pseudonym.strip():
            filt["witness_pseudonym"] = payload.witness_pseudonym.strip()
        interviews = (
            await db["interviews"]
            .find(filt, {"_id": 0})
            .sort("session_number", 1)
            .to_list(length=100)
        )

    sessions_with_segments: List[Dict[str, Any]] = []
    for iv in interviews:
        segs: List[Dict[str, Any]] = []
        if iv.get("transcript_id"):
            segs = (
                await db["transcript_segments"]
                .find({"transcript_id": iv["transcript_id"]}, {"_id": 0})
                .sort("index", 1)
                .to_list(length=1000)
            )
        if not segs:
            segs = (
                await db["transcript_segments"]
                .find({"interview_id": iv["interview_id"]}, {"_id": 0})
                .sort("index", 1)
                .to_list(length=1000)
            )
        sessions_with_segments.append({**iv, "segments": segs})

    result = await analyse_memory_integrity(
        case_id=payload.case_id,
        witness_pseudonym=payload.witness_pseudonym,
        sessions=sessions_with_segments,
        external_materials_note=payload.external_materials_note,
        preserve_order=bool(payload.interview_ids is not None),
    )
    now = utc_now_iso()
    finding_doc = {
        "analysis_id": f"MEM-{uuid.uuid4().hex[:8].upper()}",
        "is_demo": case_doc.get("is_demo", False),
        "created_at": now,
        "created_by": current_user["username"],
        **result,
    }
    await db["memory_findings"].insert_one(finding_doc)
    await record_audit_event(
        db,
        action="memory:analyse",
        resource_type="memory_finding",
        resource_id=finding_doc["analysis_id"],
        actor=current_user,
        case_id=payload.case_id,
        details={"sessions_compared": len(sessions_with_segments), "provider": result["provider"]},
    )
    finding_doc.pop("_id", None)
    return finding_doc


@router.get("/api/memory/{case_id}/timeline")
async def get_memory_timeline(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Return latest detail evolution timelines for a case."""
    docs = (
        await db["memory_findings"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    latest = docs[0] if docs else None
    return {
        "case_id": case_id,
        "analysis": latest,
        "details": latest.get("details", []) if latest else [],
    }


@router.get("/api/memory/{case_id}/findings")
async def get_memory_findings(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("cases:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    docs = (
        await db["memory_findings"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .to_list(length=20)
    )
    return {"case_id": case_id, "findings": docs}


@router.put("/api/memory/{case_id}/findings/correct")
async def correct_memory_classification(
    case_id: str,
    payload: MemoryClassificationCorrection,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:edit")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Allow an investigator/analyst to manually override a detail occurrence source classification."""
    docs = (
        await db["memory_findings"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    if not docs:
        raise HTTPException(status_code=404, detail="No memory integrity findings found for this case.")
    latest = docs[0]
    updated = False
    for detail in latest.get("details", []):
        if detail.get("finding_id") == payload.finding_id:
            occs = detail.get("occurrences", [])
            if 0 <= payload.occurrence_index < len(occs):
                occs[payload.occurrence_index]["source_classification"] = payload.new_classification
                occs[payload.occurrence_index]["analyst_override_by"] = current_user["username"]
                if payload.analyst_note:
                    occs[payload.occurrence_index]["wording_change_note"] = payload.analyst_note
                updated = True
                break
    if not updated:
        raise HTTPException(status_code=404, detail="Matching detail finding or occurrence index not found.")

    await db["memory_findings"].update_one(
        {"analysis_id": latest["analysis_id"]},
        {"$set": {"details": latest["details"]}},
    )
    await record_audit_event(
        db,
        action="memory:manual_override",
        resource_type="memory_finding",
        resource_id=latest["analysis_id"],
        actor=current_user,
        case_id=case_id,
        details=payload.model_dump(),
    )
    return latest
