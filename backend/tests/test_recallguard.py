"""Comprehensive backend integration and error-resilience test suite for RecallGuard."""

from __future__ import annotations

import io
import json
import struct
import wave
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_runtime_prefs, get_settings
from app.db.database import _memory_db, db_state, init_db
from app.main import app
from app.models.schemas import InterviewAnalysisAIOutput
from app.services.ai.groq_client import AIUnavailableError, structured_chat_completion
from app.services.seed import seed_initial_data
from app.services.storage import get_storage


def _make_wav_bytes(duration_sec: float = 1.6, freq: float = 440.0, sr: int = 16000) -> bytes:
    """Generate a genuine minimal PCM WAV audio clip in memory for testing."""
    import math

    buf = io.BytesIO()
    n_frames = int(duration_sec * sr)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_frames):
            # Alternate speech-like bursts and short silence for VAD/diarization testing
            amp = 12000 if ((i // 4000) % 2 == 0) else 80
            val = int(amp * math.sin(2.0 * math.pi * (freq if (i // 8000) % 2 == 0 else freq * 1.4) * (i / sr)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a clean isolated TestClient using an explicit temporary storage root and fresh memory DB."""
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()

    # Reset storage singleton to tmp_path
    import app.services.storage as storage_mod
    storage_mod._storage_instance = storage_mod.LocalStorageBackend(root=tmp_path / "storage")

    _memory_db.clear()

    async def _setup():
        await init_db(force_memory=True)
        await seed_initial_data(db_state.db)

    import asyncio
    asyncio.run(_setup())

    # Reset runtime preferences
    prefs = get_runtime_prefs()
    prefs.external_ai_enabled = True
    prefs.diarization_mode = "auto"

    with TestClient(app) as tc:
        # Force clean memory db after lifespan init_db
        asyncio.run(_setup())
        yield tc

    get_settings.cache_clear()


def _login(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_authentication_rbac(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Unauthenticated request rejected
    unauth = client.get("/api/cases")
    assert unauth.status_code == 401

    # Invalid login rejected
    bad_login = client.post("/api/auth/login", json={"username": "investigator", "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid investigator login & registration
    inv_headers = _login(client, "investigator", "Investigator!2026")
    me = client.get("/api/auth/me", headers=inv_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "Investigator"

    # RBAC: Investigator cannot update Administrator settings
    forbidden = client.put(
        "/api/settings",
        json={"external_ai_enabled": False},
        headers=inv_headers,
    )
    assert forbidden.status_code == 403

    # RBAC: Legal Reviewer cannot upload evidence
    leg_headers = _login(client, "legal", "Legal!2026")
    ev_forbidden = client.post(
        "/api/evidence/upload",
        data={"case_id": "CASE-NONE"},
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=leg_headers,
    )
    assert ev_forbidden.status_code == 403

    # Register a new user
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "new_analyst",
            "password": "StrongPassword!1",
            "full_name": "Bilal Ahmed",
            "role": "Forensic Analyst",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["username"] == "new_analyst"


def test_case_evidence_sha256_mismatch_and_validation(client: TestClient):
    headers = _login(client, "investigator", "Investigator!2026")

    # Create case
    case_res = client.post(
        "/api/cases",
        json={
            "case_ref": "RG-TEST-100",
            "title": "Test Warehouse Incident",
            "category": "Robbery",
            "incident_description": "Fictional test scenario for SHA-256 verification.",
            "incident_date": "2026-12-01",
            "location": "Sector F-10 (Fictional)",
            "assigned_investigator": "Insp. Nadia Qureshi",
            "witness_pseudonyms": ["Witness-T1"],
        },
        headers=headers,
    )
    assert case_res.status_code == 201
    case_id = case_res.json()["case_id"]

    # Invalid file extension rejected
    bad_ext = client.post(
        "/api/evidence/upload",
        data={"case_id": case_id},
        files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400

    # Oversized file rejected (simulate > MAX_UPLOAD_SIZE_MB via settings)
    settings = get_settings()
    orig_max = settings.MAX_UPLOAD_SIZE_MB
    settings.MAX_UPLOAD_SIZE_MB = 1
    try:
        big = client.post(
            "/api/evidence/upload",
            data={"case_id": case_id},
            files={"file": ("big.wav", b"0" * (1024 * 1024 + 50), "audio/wav")},
            headers=headers,
        )
        assert big.status_code == 413
    finally:
        settings.MAX_UPLOAD_SIZE_MB = orig_max

    # Valid WAV upload
    wav_bytes = _make_wav_bytes()
    up = client.post(
        "/api/evidence/upload",
        data={"case_id": case_id, "collector_name": "Insp. Qureshi"},
        files={"file": ("interview_clip.wav", wav_bytes, "audio/wav")},
        headers=headers,
    )
    assert up.status_code == 201
    ev = up.json()
    ev_id = ev["evidence_id"]
    assert len(ev["sha256"]) == 64

    # Verify integrity -> matches
    ver1 = client.post(f"/api/evidence/{ev_id}/verify", headers=headers)
    assert ver1.status_code == 200
    assert ver1.json()["result"] == "Integrity verified"

    # Simulate tampering on disk -> Integrity mismatch
    storage = get_storage()
    stored_path = storage.resolve_path(ev["storage_location"])
    stored_path.write_bytes(wav_bytes + b"TAMPERED")
    ver2 = client.post(f"/api/evidence/{ev_id}/verify", headers=headers)
    assert ver2.status_code == 200
    assert ver2.json()["result"] == "Integrity mismatch"

    # Simulate missing file on disk -> Verification unavailable
    stored_path.unlink()
    ver3 = client.post(f"/api/evidence/{ev_id}/verify", headers=headers)
    assert ver3.status_code == 200
    assert ver3.json()["result"] == "Verification unavailable"

    # Chain of custody recorded all examinations
    coc = client.get(f"/api/evidence/{ev_id}/chain-of-custody", headers=headers)
    assert coc.status_code == 200
    assert len(coc.json()["chain_of_custody"]) >= 4


def test_audio_transcription_fallback_quality_diarization_and_comparison(client: TestClient):
    headers = _login(client, "analyst", "Analyst!2026")
    case_res = client.post(
        "/api/cases",
        json={
            "case_ref": "RG-AUD-01",
            "title": "Audio Test Case",
            "category": "Other",
            "incident_description": "Synthetic audio waveform & diarization check.",
            "incident_date": "2026-12-01",
            "location": "Lab Test",
            "assigned_investigator": "Zainab Raza",
        },
        headers=_login(client, "investigator", "Investigator!2026"),
    )
    case_id = case_res.json()["case_id"]

    wav_a = _make_wav_bytes(1.6, freq=380.0)
    wav_b = _make_wav_bytes(1.4, freq=520.0)
    up_a = client.post(
        "/api/evidence/upload",
        data={"case_id": case_id},
        files={"file": ("clip_a.wav", wav_a, "audio/wav")},
        headers=headers,
    ).json()
    up_b = client.post(
        "/api/evidence/upload",
        data={"case_id": case_id},
        files={"file": ("clip_b.wav", wav_b, "audio/wav")},
        headers=headers,
    ).json()

    # Missing GROQ_API_KEY -> graceful fallback without crashing
    trn = client.post("/api/audio/transcribe", json={"evidence_id": up_a["evidence_id"], "language": "ur"}, headers=headers)
    assert trn.status_code == 200
    assert trn.json()["transcript"]["is_fallback"] is True

    # Edit working copy without overwriting original_text
    seg_id = trn.json()["segments"][0]["segment_id"]
    orig_text = trn.json()["transcript"]["original_text"]
    edit = client.put(
        f"/api/audio/{up_a['evidence_id']}/transcript",
        json={
            "segments": [{"segment_id": seg_id, "corrected_text": "Witness observed a parked car.", "uncertain_words": ["parked"]}],
            "review_notes": "Checked manually.",
            "mark_human_reviewed": True,
        },
        headers=headers,
    )
    assert edit.status_code == 200
    assert edit.json()["transcript"]["human_reviewed"] is True
    assert edit.json()["transcript"]["original_text"] == orig_text

    # Quality analysis & waveform
    qa = client.post(f"/api/audio/{up_a['evidence_id']}/quality-analysis", headers=headers)
    assert qa.status_code == 200
    assert qa.json()["duration_seconds"] > 1.0
    assert len(qa.json()["waveform"]) > 5

    # Diarization
    dia = client.post(f"/api/audio/{up_a['evidence_id']}/diarize", headers=headers)
    assert dia.status_code == 200
    assert dia.json()["available"] is True

    # Two-recording comparison
    cmp_res = client.post(
        "/api/voice/compare",
        json={"case_id": case_id, "evidence_id_a": up_a["evidence_id"], "evidence_id_b": up_b["evidence_id"]},
        headers=headers,
    )
    assert cmp_res.status_code == 200
    assert "preliminary_analytical_notice" in cmp_res.json()


def test_demo_case_end_to_end_analysis_court_readiness_strategy_and_pdf(client: TestClient):
    headers = _login(client, "investigator", "Investigator!2026")

    # Load RG-2026-001 Demo Case
    demo = client.post("/api/demo/load-case", headers=headers)
    assert demo.status_code == 200
    case_id = demo.json()["case_id"]

    # Run Interview Analysis on Session 2
    ia = client.post("/api/interviews/INT-RG-001-S2/analyse", headers=headers)
    assert ia.status_code == 200
    categories = [q["finding_category"] for q in ia.json()["questions"]]
    assert any("Suggestive" in c or "Multiple" in c for c in categories)

    # Run Memory Integrity Analysis
    mem = client.post(
        "/api/memory/analyse",
        json={"case_id": case_id, "witness_pseudonym": "Witness-A (W-101)"},
        headers=headers,
    )
    assert mem.status_code == 200
    assert any(d["contamination_indicator"] is True for d in mem.json()["details"])

    # Run CourtReadiness Assessment
    cr = client.post(
        "/api/court-readiness/assess",
        json={
            "case_id": case_id,
            "interview_id": "INT-RG-001-S2",
            "collector_name": "Insp. Qureshi",
            "collection_date": "2026-11-15",
            "procedure_documented": True,
        },
        headers=headers,
    )
    assert cr.status_code == 201
    assert "does not determine legal admissibility" in cr.json()["disclaimer"].lower()

    # Check legal references seeded
    refs = client.get("/api/legal-references", headers=headers)
    assert refs.status_code == 200
    assert any("164" in r["article_or_section"] for r in refs.json()["legal_references"])

    # Run Investigation Strategy Recommender
    strat = client.post(
        "/api/investigation/recommend",
        json={
            "case_id": case_id,
            "known_facts": ["Three demo sessions recorded."],
            "evidence_gaps": ["Loading bay CCTV missing."],
        },
        headers=headers,
    )
    assert strat.status_code == 201
    assert len(strat.json()["recommendations"]) >= 1

    # Generate & Download PDF Report
    rpt = client.post(
        "/api/reports/generate",
        json={
            "case_id": case_id,
            "report_type": "Complete Case Forensic Report",
            "analyst_notes": "Verified demo workflow.",
        },
        headers=headers,
    )
    assert rpt.status_code == 201
    rpt_id = rpt.json()["report_id"]

    pdf = client.get(f"/api/reports/{rpt_id}/download", headers=headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-")


@pytest.mark.asyncio
async def test_groq_error_handling_quota_unavailable_and_invalid_json(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_mock_key")
    get_settings.cache_clear()
    get_runtime_prefs().external_ai_enabled = True

    # 1. Quota exceeded (HTTP 429)
    class MockResp429:
        status_code = 429
        text = "rate limit"

    class MockClient429:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, *a, **kw): return MockResp429()

    with patch("app.services.ai.groq_client.httpx.AsyncClient", MockClient429):
        with pytest.raises(AIUnavailableError) as exc_info:
            await structured_chat_completion(
                system_prompt="test",
                user_prompt="test",
                response_schema=InterviewAnalysisAIOutput,
            )
        assert exc_info.value.reason == "quota_exceeded"

    # 2. Groq API unavailable (ConnectError)
    class MockClientDown:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, *a, **kw): raise httpx.ConnectError("connection refused")

    with patch("app.services.ai.groq_client.httpx.AsyncClient", MockClientDown):
        with pytest.raises(AIUnavailableError) as exc_info:
            await structured_chat_completion(
                system_prompt="test",
                user_prompt="test",
                response_schema=InterviewAnalysisAIOutput,
            )
        assert exc_info.value.reason == "api_unavailable"

    # 3. Invalid AI JSON fails strict Pydantic validation
    class MockRespBadJSON:
        status_code = 200
        def json(self):
            return {"choices": [{"message": {"content": json.dumps({"bad": "schema"})}}]}

    class MockClientBadJSON:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, *a, **kw): return MockRespBadJSON()

    with patch("app.services.ai.groq_client.httpx.AsyncClient", MockClientBadJSON):
        with pytest.raises(AIUnavailableError) as exc_info:
            await structured_chat_completion(
                system_prompt="test",
                user_prompt="test",
                response_schema=InterviewAnalysisAIOutput,
            )
        assert exc_info.value.reason == "invalid_json"

    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_missing_mongodb_returns_503_when_fallback_disabled(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:29999")
    monkeypatch.setenv("ALLOW_IN_MEMORY_FALLBACK", "false")
    get_settings.cache_clear()

    state = await init_db(force_memory=False)
    assert state.mongodb_connected is False
    assert state.mode == "unavailable"

    with TestClient(app) as tc:
        # Force unavailable state after lifespan
        db_state.db = None
        db_state.mode = "unavailable"
        headers = {
            "Authorization": "Bearer "
            + __import__("app.core.security", fromlist=["create_access_token"]).create_access_token(
                {"sub": "U1", "username": "admin", "role": "Administrator"}
            )
        }
        res = tc.get("/api/cases", headers=headers)
        assert res.status_code == 503
        assert "Database unavailable" in res.json()["detail"]

    get_settings.cache_clear()


def test_memory_integrity_txt_upload_strict_two_interview_comparison_and_dynamic_identity(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    # Register a user without any "Insp." prefix and verify exact full_name + role retrieval
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "ahsan_inv",
            "password": "StrongPassword!1",
            "full_name": "Ahsan",
            "role": "Investigator",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Ahsan"
    assert me.json()["role"] == "Investigator"
    assert not me.json()["full_name"].startswith("Insp.")

    # Create Project Shadow case
    case_res = client.post(
        "/api/cases",
        json={
            "case_ref": "RG-SHADOW-01",
            "title": "Project Shadow File Access Review",
            "category": "Fraud",
            "incident_description": "Simulated review of Project Shadow repository access.",
            "incident_date": "2026-12-03",
            "location": "Workstation Bay B",
            "assigned_investigator": me.json()["full_name"],
            "witness_pseudonyms": ["Witness-Shadow"],
        },
        headers=headers,
    )
    assert case_res.status_code == 201
    case_id = case_res.json()["case_id"]

    initial_txt = (
        "STATEMENT ID: SHD-001\n"
        "SPEAKER: Witness-Shadow\n"
        "DATE: 2026-12-04\n"
        "I arrived at the office at approximately 9:00 AM.\n"
        "I opened the Project Shadow folder at around 9:30 AM.\n"
        "I do not remember connecting a USB device.\n"
        "I do not clearly remember copying any file.\n"
    ).encode("utf-8")

    followup_txt = (
        "STATEMENT ID: SHD-002\n"
        "SPEAKER: Witness-Shadow\n"
        "DATE: 2026-12-05\n"
        "After being shown the event timeline, I now remember that I may have connected a USB drive at approximately 10:00 AM.\n"
        "I think I copied the requirements PDF, but I am not completely sure.\n"
        "I do not remember sending the file to anyone outside the company.\n"
    ).encode("utf-8")

    # Upload Initial .txt
    up_init = client.post(
        "/api/interviews/upload-txt",
        data={
            "case_id": case_id,
            "witness_pseudonym": "Witness-Shadow",
            "session_role": "initial",
        },
        files={"file": ("project_shadow_initial.txt", initial_txt, "text/plain")},
        headers=headers,
    )
    assert up_init.status_code == 201, up_init.text
    iv_init_id = up_init.json()["interview"]["interview_id"]
    assert up_init.json()["interview"]["interviewer_label"] == "Ahsan"
    assert up_init.json()["segments_count"] == 4

    # Upload an unrelated witness interview in the SAME case to prove no cross-contamination
    up_other = client.post(
        "/api/interviews/upload-txt",
        data={
            "case_id": case_id,
            "witness_pseudonym": "Other-Witness-99",
            "session_role": "initial",
        },
        files={"file": ("other_witness.txt", b"Other-Witness-99: I saw a blue van outside.", "text/plain")},
        headers=headers,
    )
    assert up_other.status_code == 201

    # Single session for Other-Witness-99 must NOT fall back to unrelated case interviews
    single_mem = client.post(
        "/api/memory/analyse",
        json={"case_id": case_id, "witness_pseudonym": "Other-Witness-99"},
        headers=headers,
    )
    assert single_mem.status_code == 200
    assert "Insufficient evidence" in single_mem.json()["summary"]
    assert len(single_mem.json()["compared_interview_ids"]) == 1

    # Upload Follow-up .txt for Witness-Shadow
    up_follow = client.post(
        "/api/interviews/upload-txt",
        data={
            "case_id": case_id,
            "witness_pseudonym": "Witness-Shadow",
            "session_role": "followup",
        },
        files={"file": ("project_shadow_followup.txt", followup_txt, "text/plain")},
        headers=headers,
    )
    assert up_follow.status_code == 201, up_follow.text
    iv_follow_id = up_follow.json()["interview"]["interview_id"]

    # Reject selecting the same interview twice
    same_id_res = client.post(
        "/api/memory/analyse",
        json={
            "case_id": case_id,
            "witness_pseudonym": "Witness-Shadow",
            "interview_ids": [iv_init_id, iv_init_id],
        },
        headers=headers,
    )
    assert same_id_res.status_code == 400

    # Deterministic fallback comparison of ONLY the two selected Project Shadow interviews
    mem_fallback = client.post(
        "/api/memory/analyse",
        json={
            "case_id": case_id,
            "witness_pseudonym": "Witness-Shadow",
            "interview_ids": [iv_init_id, iv_follow_id],
            "external_materials_note": "Endpoint event timeline",
        },
        headers=headers,
    )
    assert mem_fallback.status_code == 200, mem_fallback.text
    fb = mem_fallback.json()
    assert fb["is_fallback"] is True
    assert fb["compared_interview_ids"] == [iv_init_id, iv_follow_id]
    assert len(fb["contradictions"]) >= 1
    assert len(fb["uncertainty_notes"]) >= 1
    assert len(fb["neutral_followup_questions"]) >= 1
    assert "http" not in fb["provider"].lower()

    # Preserve analyst classification override
    det_id = fb["details"][0]["finding_id"]
    ov = client.put(
        f"/api/memory/{case_id}/findings/correct",
        json={
            "finding_id": det_id,
            "occurrence_index": 0,
            "new_classification": "Unclear origin",
            "analyst_note": "Verified by investigator.",
        },
        headers=headers,
    )
    assert ov.status_code == 200
    assert ov.json()["details"][0]["occurrences"][0]["analyst_override_by"] == "ahsan_inv"

    # Test Groq AI success path with compact schema & mock response
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_mock_key")
    get_settings.cache_clear()
    get_runtime_prefs().external_ai_enabled = True

    ai_payload = {
        "case_id": case_id,
        "witness_pseudonym": "Witness-Shadow",
        "summary": "Groq compared the two Project Shadow sessions.",
        "compared_interview_ids": [iv_init_id, iv_follow_id],
        "details": [],
        "contradictions": [],
        "changes_detected": ["USB recollection shifted after timeline review."],
        "new_recollections": ["Tentative recall of copying requirements PDF."],
        "missing_details": ["9:30 AM folder opening not repeated in follow-up."],
        "uncertainty_notes": ["Witness stated 'I am not completely sure'."],
        "neutral_followup_questions": ["Without the timeline, what do you recall directly about the USB device?"],
        "limitations": "Text-only transcripts.",
    }

    class MockGroqOK:
        status_code = 200
        headers = {}
        text = "ok"
        def json(self):
            return {"choices": [{"message": {"content": json.dumps(ai_payload)}}]}

    class MockClientOK:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, *a, **kw):
            # Confirm compact schema (no verbose indent=2 schema dump)
            sys_msg = kw["json"]["messages"][0]["content"]
            assert len(sys_msg) < 2500
            return MockGroqOK()

    with patch("app.services.ai.groq_client.httpx.AsyncClient", MockClientOK):
        mem_ai = client.post(
            "/api/memory/analyse",
            json={
                "case_id": case_id,
                "witness_pseudonym": "Witness-Shadow",
                "interview_ids": [iv_init_id, iv_follow_id],
            },
            headers=headers,
        )
    assert mem_ai.status_code == 200
    assert mem_ai.json()["external_ai_used"] is True
    assert mem_ai.json()["is_fallback"] is False
    assert mem_ai.json()["compared_interview_ids"] == [iv_init_id, iv_follow_id]

    # Test Groq 413 TPM oversized error does NOT retry repeatedly and falls back cleanly
    call_counter = {"count": 0}

    class MockGroq413:
        status_code = 413
        headers = {}
        text = '{"error":{"message":"Request too large for model on TPM: Limit 8000, Requested 8450"}}'

    class MockClient413:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def post(self, *a, **kw):
            call_counter["count"] += 1
            return MockGroq413()

    with patch("app.services.ai.groq_client.httpx.AsyncClient", MockClient413):
        mem_413 = client.post(
            "/api/memory/analyse",
            json={
                "case_id": case_id,
                "witness_pseudonym": "Witness-Shadow",
                "interview_ids": [iv_init_id, iv_follow_id],
            },
            headers=headers,
        )
    assert call_counter["count"] == 1
    assert mem_413.status_code == 200
    assert mem_413.json()["is_fallback"] is True
    assert "token-per-minute" in mem_413.json()["fallback_reason"].lower()

    get_settings.cache_clear()
