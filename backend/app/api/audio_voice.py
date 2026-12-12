"""Audio Intelligence (Whisper STT, transcript editor, quality analysis) and Voice Intelligence routes."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import require_permission
from app.db.database import get_db
from app.models.schemas import (
    TranscribeRequest,
    TranscriptUpdateRequest,
    VoiceCompareRequest,
)
from app.services.ai.transcription_service import run_transcription_pipeline
from app.services.audio_processing import (
    compare_two_recordings,
    extract_waveform_and_quality,
    run_speaker_diarization,
)
from app.services.audit import append_chain_of_custody, record_audit_event, utc_now_iso

router = APIRouter(tags=["Audio & Voice Intelligence"])


@router.post("/api/audio/transcribe")
async def transcribe_audio(
    payload: TranscribeRequest,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """
    Transcribe preserved audio evidence via Groq Whisper Large V3 (or offline fallback).
    Preserves original AI transcription separately from analyst working copy.
    """
    ev = await db["evidence"].find_one({"evidence_id": payload.evidence_id}, {"_id": 0})
    if not ev:
        raise HTTPException(status_code=404, detail="Audio evidence not found.")

    try:
        stt = await run_transcription_pipeline(
            evidence_doc=ev,
            language=payload.language,
            prompt=payload.prompt,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    now = utc_now_iso()
    transcript_id = f"TRN-{uuid.uuid4().hex[:8].upper()}"

    interview_id = payload.interview_id
    if not interview_id:
        existing_iv = await db["interviews"].find_one({"evidence_id": ev["evidence_id"]}, {"_id": 0})
        if existing_iv:
            interview_id = existing_iv["interview_id"]
        else:
            interview_id = f"INT-{uuid.uuid4().hex[:8].upper()}"
            count_iv = await db["interviews"].count_documents({"case_id": ev["case_id"]})
            await db["interviews"].insert_one(
                {
                    "interview_id": interview_id,
                    "case_id": ev["case_id"],
                    "evidence_id": ev["evidence_id"],
                    "transcript_id": transcript_id,
                    "title": f"Audio Interview — {ev['original_filename']}",
                    "session_number": count_iv + 1,
                    "interview_date": now[:10],
                    "location": "Recorded Audio Intake",
                    "interviewer_label": "Interviewer-01",
                    "witness_pseudonym": "Witness-A",
                    "interview_type": "Recorded Witness Interview",
                    "procedure_notes": "",
                    "is_demo": False,
                    "created_at": now,
                }
            )
    else:
        await db["interviews"].update_one(
            {"interview_id": interview_id},
            {"$set": {"transcript_id": transcript_id, "evidence_id": ev["evidence_id"]}},
        )

    transcript_doc = {
        "transcript_id": transcript_id,
        "interview_id": interview_id,
        "evidence_id": ev["evidence_id"],
        "case_id": ev["case_id"],
        "source": stt["provider"],
        "is_fallback": stt["is_fallback"],
        "fallback_reason": stt.get("fallback_reason"),
        "external_ai_used": stt["external_ai_used"],
        "language": stt["language"],
        "duration": stt.get("duration"),
        "word_timestamps_available": stt.get("word_timestamps_available", False),
        "original_text": stt["original_text"],
        "working_text": stt["original_text"],
        "warning": stt["warning"],
        "human_reviewed": False,
        "review_notes": "",
        "is_demo": False,
        "created_at": now,
        "updated_at": now,
    }
    await db["transcripts"].insert_one(transcript_doc)

    # Remove older segments only for a newly generated transcript_id (always unique)
    saved_segments: List[Dict[str, Any]] = []
    for seg in stt["segments"]:
        seg_doc = {
            **seg,
            "transcript_id": transcript_id,
            "interview_id": interview_id,
            "case_id": ev["case_id"],
            "is_demo": False,
        }
        await db["transcript_segments"].insert_one(seg_doc)
        seg_doc.pop("_id", None)
        saved_segments.append(seg_doc)

    await append_chain_of_custody(
        db,
        evidence_id=ev["evidence_id"],
        case_id=ev["case_id"],
        event_type="Evidence examined",
        actor=current_user,
        notes=f"Transcription executed ({stt['provider']}). Transcript ID: {transcript_id}",
    )
    transcript_doc.pop("_id", None)
    return {
        "transcript": transcript_doc,
        "segments": saved_segments,
        "interview_id": interview_id,
    }


@router.get("/api/audio/{audio_id}")
async def get_audio_workspace(
    audio_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Fetch audio evidence metadata, latest transcript + segments, waveform/quality, and speaker segments."""
    ev = await db["evidence"].find_one({"evidence_id": audio_id}, {"_id": 0})
    if not ev:
        raise HTTPException(status_code=404, detail="Audio evidence record not found.")

    transcripts = (
        await db["transcripts"]
        .find({"evidence_id": audio_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    transcript = transcripts[0] if transcripts else None
    segments: List[Dict[str, Any]] = []
    if transcript:
        segments = (
            await db["transcript_segments"]
            .find({"transcript_id": transcript["transcript_id"]}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )

    speaker_docs = (
        await db["speaker_segments"]
        .find({"evidence_id": audio_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    quality_doc = await db["audio_quality"].find_one({"evidence_id": audio_id}, {"_id": 0})

    return {
        "evidence": ev,
        "transcript": transcript,
        "segments": segments,
        "quality_analysis": quality_doc,
        "diarization": speaker_docs[0] if speaker_docs else None,
    }


@router.put("/api/audio/{audio_id}/transcript")
async def update_working_transcript(
    audio_id: str,
    payload: TranscriptUpdateRequest,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:edit")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Update working-copy transcript segments without ever modifying original_text."""
    transcripts = (
        await db["transcripts"]
        .find({"evidence_id": audio_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    if not transcripts:
        raise HTTPException(status_code=404, detail="No transcript found for this evidence item.")
    transcript = transcripts[0]
    transcript_id = transcript["transcript_id"]

    for edit in payload.segments:
        upd: Dict[str, Any] = {
            "corrected_text": edit.corrected_text,
            "uncertain_words": edit.uncertain_words,
            "annotation": edit.annotation,
            "evidence_refs": edit.evidence_refs,
        }
        if edit.speaker_label is not None:
            upd["speaker_label"] = edit.speaker_label
        await db["transcript_segments"].update_one(
            {"transcript_id": transcript_id, "segment_id": edit.segment_id},
            {"$set": upd},
        )

    all_segs = (
        await db["transcript_segments"]
        .find({"transcript_id": transcript_id}, {"_id": 0})
        .sort("index", 1)
        .to_list(length=1000)
    )
    working_text = "\n".join(
        f"{s.get('speaker_label', 'Speaker Unassigned')}: {s.get('corrected_text') or s.get('original_text', '')}"
        for s in all_segs
    )
    now = utc_now_iso()
    await db["transcripts"].update_one(
        {"transcript_id": transcript_id},
        {
            "$set": {
                "working_text": working_text,
                "review_notes": payload.review_notes,
                "human_reviewed": payload.mark_human_reviewed,
                "reviewed_by": current_user["username"],
                "updated_at": now,
            }
        },
    )
    await record_audit_event(
        db,
        action="transcript:edit_working_copy",
        resource_type="transcript",
        resource_id=transcript_id,
        actor=current_user,
        case_id=transcript["case_id"],
        details={"human_reviewed": payload.mark_human_reviewed, "segments_edited": len(payload.segments)},
    )
    updated_tr = await db["transcripts"].find_one({"transcript_id": transcript_id}, {"_id": 0})
    return {"transcript": updated_tr, "segments": all_segs}


@router.post("/api/audio/{audio_id}/quality-analysis")
async def analyze_audio_quality(
    audio_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Run waveform extraction and technical audio signal quality analysis."""
    ev = await db["evidence"].find_one({"evidence_id": audio_id}, {"_id": 0})
    if not ev:
        raise HTTPException(status_code=404, detail="Audio evidence not found.")

    try:
        result = extract_waveform_and_quality(ev)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Audio decoding failed: {exc}") from exc

    now = utc_now_iso()
    record = {**result, "case_id": ev["case_id"], "analyzed_at": now, "analyzed_by": current_user["username"]}
    await db["audio_quality"].update_one(
        {"evidence_id": audio_id},
        {"$set": record},
        upsert=True,
    )
    await append_chain_of_custody(
        db,
        evidence_id=audio_id,
        case_id=ev["case_id"],
        event_type="Evidence examined",
        actor=current_user,
        notes="Technical audio quality & waveform analysis executed.",
    )
    return record


@router.post("/api/audio/{audio_id}/diarize")
async def diarize_audio(
    audio_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Execute genuine speaker diarization (Pyannote if configured, else local acoustic VAD/MFCC clustering)."""
    ev = await db["evidence"].find_one({"evidence_id": audio_id}, {"_id": 0})
    if not ev:
        raise HTTPException(status_code=404, detail="Audio evidence not found.")

    transcripts = (
        await db["transcripts"]
        .find({"evidence_id": audio_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(1)
        .to_list(length=1)
    )
    t_segs: List[Dict[str, Any]] = []
    if transcripts:
        t_segs = (
            await db["transcript_segments"]
            .find({"transcript_id": transcripts[0]["transcript_id"]}, {"_id": 0})
            .sort("index", 1)
            .to_list(length=1000)
        )

    try:
        diar = run_speaker_diarization(ev, t_segs)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    now = utc_now_iso()
    doc = {
        "diarization_id": f"DIA-{uuid.uuid4().hex[:8].upper()}",
        "case_id": ev["case_id"],
        "created_at": now,
        "created_by": current_user["username"],
        **diar,
    }
    await db["speaker_segments"].insert_one(doc)
    await append_chain_of_custody(
        db,
        evidence_id=audio_id,
        case_id=ev["case_id"],
        event_type="Evidence examined",
        actor=current_user,
        notes=f"Speaker diarization run ({diar.get('method')}).",
    )
    doc.pop("_id", None)
    return doc


@router.get("/api/voice/{case_id}/segments")
async def get_case_voice_segments(
    case_id: str,
    current_user: Dict[str, Any] = Depends(require_permission("evidence:read")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """List speaker diarization runs and audio evidence items for a case."""
    diarizations = (
        await db["speaker_segments"]
        .find({"case_id": case_id}, {"_id": 0})
        .sort("created_at", -1)
        .to_list(length=100)
    )
    audio_items = await db["evidence"].find({"case_id": case_id}, {"_id": 0}).to_list(length=200)
    audio_only = [
        e for e in audio_items
        if str(e.get("mime_type", "")).startswith(("audio/", "video/mp4"))
        or str(e.get("evidence_type", "")).lower().startswith("audio")
    ]
    return {"case_id": case_id, "diarizations": diarizations, "audio_evidence": audio_only}


@router.post("/api/voice/compare")
async def compare_voice_recordings(
    payload: VoiceCompareRequest,
    current_user: Dict[str, Any] = Depends(require_permission("analysis:run")),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    """Compare two audio recordings for preliminary technical and acoustic characteristics."""
    ev_a = await db["evidence"].find_one({"evidence_id": payload.evidence_id_a}, {"_id": 0})
    ev_b = await db["evidence"].find_one({"evidence_id": payload.evidence_id_b}, {"_id": 0})
    if not ev_a or not ev_b:
        raise HTTPException(status_code=404, detail="Both audio evidence items must exist.")

    try:
        comparison = compare_two_recordings(ev_a, ev_b)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Audio comparison failed: {exc}") from exc

    await record_audit_event(
        db,
        action="voice:compare",
        resource_type="evidence",
        resource_id=f"{payload.evidence_id_a},{payload.evidence_id_b}",
        actor=current_user,
        case_id=payload.case_id,
    )
    return comparison
