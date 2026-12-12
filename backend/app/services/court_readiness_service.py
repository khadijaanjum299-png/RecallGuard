"""CourtReadiness — Digital Evidence & Interview Compliance Documentation Assessment Service."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from app.models.schemas import CourtReadinessAssessRequest
from app.services.audit import utc_now_iso
from app.services.storage import get_storage

PERMANENT_DISCLAIMER = (
    "This assessment is an investigative and documentation-support tool. It does not determine "
    "legal admissibility, authenticity, reliability or evidentiary weight. Final decisions rest "
    "with qualified legal professionals and the competent court."
)


async def evaluate_court_readiness(
    db: Any,
    req: CourtReadinessAssessRequest,
    actor: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evaluate documentation completeness across categories A-F.
    Never predicts admissibility or issues legal rulings.
    """
    case_doc = await db["cases"].find_one({"case_id": req.case_id})
    if not case_doc:
        raise ValueError(f"Case '{req.case_id}' not found.")

    evidence_doc: Optional[Dict[str, Any]] = None
    if req.evidence_id:
        evidence_doc = await db["evidence"].find_one({"evidence_id": req.evidence_id})
    elif req.interview_id:
        iv = await db["interviews"].find_one({"interview_id": req.interview_id})
        if iv and iv.get("evidence_id"):
            evidence_doc = await db["evidence"].find_one({"evidence_id": iv["evidence_id"]})
    else:
        evidence_doc = await db["evidence"].find_one({"case_id": req.case_id})

    interview_doc: Optional[Dict[str, Any]] = None
    if req.interview_id:
        interview_doc = await db["interviews"].find_one({"interview_id": req.interview_id})
    else:
        interview_doc = await db["interviews"].find_one({"case_id": req.case_id})

    transcript_doc: Optional[Dict[str, Any]] = None
    if interview_doc and interview_doc.get("transcript_id"):
        transcript_doc = await db["transcripts"].find_one({"transcript_id": interview_doc["transcript_id"]})
    elif evidence_doc:
        transcript_doc = await db["transcripts"].find_one({"evidence_id": evidence_doc["evidence_id"]})

    interview_analysis = None
    if interview_doc:
        interview_analysis = await db["interview_analyses"].find_one({"interview_id": interview_doc["interview_id"]})

    storage = get_storage()
    file_exists = bool(evidence_doc and storage.exists(evidence_doc.get("storage_location", "")))
    is_audio = bool(
        evidence_doc
        and any(
            evidence_doc.get("mime_type", "").startswith(p)
            for p in ("audio/", "video/mp4")
        )
    )
    custody = (evidence_doc or {}).get("chain_of_custody", [])
    legal_refs = await db["legal_references"].find().to_list(length=50)

    checks: List[Dict[str, str]] = []

    def add_check(category: str, item: str, status: str, notes: str) -> None:
        checks.append({"category": category, "item": item, "status": status, "notes": notes})

    # A. Evidence integrity
    add_check(
        "A. Evidence integrity",
        "Original recording available",
        "Verified" if (file_exists and is_audio) else ("Requires human review" if file_exists else "Missing"),
        (
            f"Preserved audio file found ({evidence_doc['original_filename']})."
            if (file_exists and is_audio)
            else ("File preserved but is non-audio / synthetic text." if file_exists else "No original audio recording uploaded.")
        ),
    )
    add_check(
        "A. Evidence integrity",
        "SHA-256 hash recorded & filename/ID documented",
        "Verified" if (evidence_doc and evidence_doc.get("sha256") and evidence_doc.get("evidence_id")) else "Missing",
        (
            f"Evidence ID {evidence_doc['evidence_id']} | SHA-256: {evidence_doc['sha256'][:16]}..."
            if evidence_doc and evidence_doc.get("sha256")
            else "No evidence record linked."
        ),
    )
    add_check(
        "A. Evidence integrity",
        "Hash verification status",
        "Verified"
        if (evidence_doc and "Verified" in str(evidence_doc.get("status", "")))
        else ("Not verified" if evidence_doc else "Missing"),
        f"Current status: {evidence_doc.get('status', 'N/A') if evidence_doc else 'No evidence'} (valid hash proves bytes unchanged, not source authenticity).",
    )

    # B. Chain of custody
    add_check(
        "B. Chain of custody",
        "Collector information & collection date",
        "Verified" if (req.collector_name.strip() and req.collection_date.strip()) else "Missing",
        (
            f"Collector: {req.collector_name} | Date: {req.collection_date}"
            if (req.collector_name.strip() and req.collection_date.strip())
            else "Collector name or collection date not documented."
        ),
    )
    add_check(
        "B. Chain of custody",
        "Transfer, storage, access & examination history",
        "Verified" if len(custody) >= 1 else "Missing",
        f"{len(custody)} chain-of-custody event(s) logged in Evidence Vault." if custody else "No chain-of-custody entries found.",
    )

    # C. Recording provenance
    prov_fields = [req.recording_device.strip(), req.recording_operator.strip(), req.recording_circumstances.strip(), req.recording_source.strip()]
    filled_prov = sum(1 for f in prov_fields if f)
    add_check(
        "C. Recording provenance",
        "Device, operator, circumstances & source metadata",
        "Verified" if filled_prov == 4 else ("Requires human review" if filled_prov >= 2 else "Missing"),
        f"{filled_prov}/4 provenance fields supplied (device, operator, circumstances, source).",
    )

    # D. Transcript verification
    add_check(
        "D. Transcript verification",
        "Timestamped transcript linked to recording",
        "Verified" if transcript_doc else "Missing",
        f"Transcript {transcript_doc['transcript_id']} linked." if transcript_doc else "No transcript available.",
    )
    add_check(
        "D. Transcript verification",
        "Human review & correction check",
        "Verified"
        if (transcript_doc and transcript_doc.get("human_reviewed"))
        else ("Requires human review" if transcript_doc else "Missing"),
        "Human analyst verified transcript." if (transcript_doc and transcript_doc.get("human_reviewed")) else "AI/raw transcript requires human verification against original recording.",
    )

    # E. Interview procedure
    add_check(
        "E. Interview procedure",
        "Interview type, interviewer, date & location",
        "Verified"
        if (interview_doc and interview_doc.get("interviewer_label") and interview_doc.get("interview_date"))
        else "Missing",
        (
            f"{interview_doc.get('interview_type')} by {interview_doc.get('interviewer_label')} on {interview_doc.get('interview_date')}"
            if interview_doc
            else "No interview metadata linked."
        ),
    )
    add_check(
        "E. Interview procedure",
        "Procedural documentation & question review",
        "Verified"
        if (req.procedure_documented and interview_analysis)
        else ("Requires human review" if (req.procedure_documented or interview_analysis) else "Missing"),
        "Question analysis completed; review any flagged suggestive prompts." if interview_analysis else "Run Interview Analysis and attach procedural notes.",
    )

    # F. Legal review
    add_check(
        "F. Legal review",
        "Human legal review against Qanun-e-Shahadat & CrPC",
        "Verified" if req.legal_reviewed_by.strip() else "Requires human review",
        (
            f"Reviewed by: {req.legal_reviewed_by}. {req.legal_review_notes}".strip()
            if req.legal_reviewed_by.strip()
            else "Requires qualified Legal Reviewer sign-off."
        ),
    )

    applicable = [c for c in checks if c["status"] != "Not applicable"]
    verified_count = sum(1 for c in applicable if c["status"] == "Verified")
    pending_count = sum(1 for c in applicable if c["status"] in ("Requires human review", "Not verified"))
    missing_items = [f"{c['category']}: {c['item']}" for c in applicable if c["status"] == "Missing"]
    completion_pct = round((verified_count / max(1, len(applicable))) * 100)

    concerns: List[str] = []
    if evidence_doc and "Mismatch" in str(evidence_doc.get("status", "")):
        concerns.append("CRITICAL: Stored evidence hash mismatch detected — investigate file integrity immediately.")
    if not file_exists or not is_audio:
        concerns.append("Original audio recording is missing or non-audio; authentication under Qanun-e-Shahadat Art. 164 requires original source media.")
    if interview_analysis:
        risky = [
            q for q in interview_analysis.get("questions", [])
            if q.get("finding_category") in ("Suggestive question", "Leading question", "Assumptive question")
        ]
        if risky:
            concerns.append(
                f"{len(risky)} suggestive/leading/assumptive prompt(s) flagged in Interview Analysis; human legal review should assess potential impact on evidentiary weight."
            )

    proc_obs: List[str] = []
    if interview_analysis and interview_analysis.get("summary"):
        proc_obs.append(interview_analysis["summary"])
    else:
        proc_obs.append("Interview questioning analysis has not yet been executed for this session.")

    next_steps: List[str] = []
    if missing_items:
        next_steps.append(f"Supply missing documentation ({len(missing_items)} item(s)): " + "; ".join(missing_items[:3]))
    if transcript_doc and not transcript_doc.get("human_reviewed"):
        next_steps.append("Complete human verification of the working transcript against original audio.")
    if not req.legal_reviewed_by.strip():
        next_steps.append("Route package to a Legal Reviewer for Qanun-e-Shahadat Order Art. 164 and CrPC review.")
    if not next_steps:
        next_steps.append("Documentation checklist complete; submit package to Legal Reviewer for final court preparation.")

    refs_review = [r["ref_id"] for r in legal_refs if r.get("verification_status") == "Requires legal review"]

    assessment = {
        "assessment_id": f"CR-{uuid.uuid4().hex[:8].upper()}",
        "case_id": req.case_id,
        "interview_id": req.interview_id,
        "evidence_id": evidence_doc["evidence_id"] if evidence_doc else req.evidence_id,
        "assessed_by": actor.get("username", "system"),
        "created_at": utc_now_iso(),
        "documentation_completion_pct": completion_pct,
        "completion_explanation": (
            f"{completion_pct}% ({verified_count}/{len(applicable)} documentation checks marked Verified). "
            "This percentage measures documentation checklist completeness ONLY — it is NOT a probability of court admissibility."
        ),
        "checks": checks,
        "checks_completed": verified_count,
        "checks_pending": pending_count,
        "missing_documentation": missing_items,
        "potential_integrity_concerns": concerns,
        "interview_procedure_observations": proc_obs,
        "legal_references_requiring_review": refs_review,
        "recommended_next_steps": next_steps,
        "disclaimer": PERMANENT_DISCLAIMER,
    }
    await db["court_readiness_assessments"].insert_one(assessment)
    return assessment
