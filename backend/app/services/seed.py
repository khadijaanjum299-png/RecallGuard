"""Seed default forensic laboratory users, legal reference baseline, and RG-2026-001 demo case."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List

from app.core.security import compute_sha256_bytes, hash_password
from app.services.audit import record_audit_event, utc_now_iso
from app.services.storage import get_storage


DEMO_CASE_ID = "CASE-RG-2026-001"
DEMO_CASE_REF = "RG-2026-001"


DEFAULT_USERS = [
    {
        "user_id": "USR-LAB-ADMIN",
        "username": "admin",
        "password": "RecallGuard!2026",
        "full_name": "Dr. Tariq Mahmood (Lab Director)",
        "role": "Administrator",
        "badge_id": "RGF-DIR-001",
        "lab_unit": "National Digital Evidence & Testimony Lab (Fictional)",
    },
    {
        "user_id": "USR-LAB-INV01",
        "username": "investigator",
        "password": "Investigator!2026",
        "full_name": "Insp. Nadia Qureshi",
        "role": "Investigator",
        "badge_id": "RGF-INV-014",
        "lab_unit": "Violent & Property Crime Unit (Fictional)",
    },
    {
        "user_id": "USR-LAB-ANA01",
        "username": "analyst",
        "password": "Analyst!2026",
        "full_name": "Zainab Raza, MSc Digital Forensics",
        "role": "Forensic Analyst",
        "badge_id": "RGF-ANA-007",
        "lab_unit": "Audio & Cognitive Evidence Section (Fictional)",
    },
    {
        "user_id": "USR-LAB-LEG01",
        "username": "legal",
        "password": "Legal!2026",
        "full_name": "Adv. Salman Farooq",
        "role": "Legal Reviewer",
        "badge_id": "RGF-LEG-003",
        "lab_unit": "Evidentiary Compliance & Prosecution Liaison (Fictional)",
    },
]


DEFAULT_LEGAL_REFERENCES = [
    {
        "ref_id": "LEG-PK-QSO-164",
        "source_title": "Qanun-e-Shahadat Order, 1984 (Pakistan)",
        "article_or_section": "Article 164 — Production of evidence that has become available because of modern devices, etc.",
        "category": "Electronic evidence",
        "explanation": (
            "Permits courts to allow production of evidence made available through modern devices or techniques "
            "(such as audio/video recordings), subject to authentication, reliability, and chain-of-custody scrutiny."
        ),
        "source_url": "https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-apaUY2FqaJw%3D-sg-jjjjjjjjjjjjj",
        "verification_status": "Verified source",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-QSO-59",
        "source_title": "Qanun-e-Shahadat Order, 1984 (Pakistan)",
        "article_or_section": "Article 59 — Opinions of experts",
        "category": "Expert forensic evidence",
        "explanation": (
            "Makes opinions of specially skilled persons relevant when the court must form an opinion upon "
            "points of science, technical analysis, or forensic examination. AI outputs are NOT expert opinions."
        ),
        "source_url": "https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-apaUY2FqaJw%3D-sg-jjjjjjjjjjjjj",
        "verification_status": "Verified source",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-QSO-161",
        "source_title": "Qanun-e-Shahadat Order, 1984 (Pakistan)",
        "article_or_section": "Article 161 — Judge's power to put questions or order production",
        "category": "Court testimony",
        "explanation": (
            "Governs judicial questioning and verification during testimony in court, distinct from "
            "investigative interviews conducted prior to trial."
        ),
        "source_url": "https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-apaUY2FqaJw%3D-sg-jjjjjjjjjjjjj",
        "verification_status": "Verified source",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-CRPC-161",
        "source_title": "Code of Criminal Procedure, 1898 (Pakistan)",
        "article_or_section": "Section 161 — Examination of witnesses by police",
        "category": "Police investigation statements",
        "explanation": (
            "Authorizes police officers to examine persons acquainted with facts of a case. "
            "Section 161 statements are investigative records and are NOT substantive trial testimony."
        ),
        "source_url": "https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-bpaUY2FqaQ%3D%3D-sg-jjjjjjjjjjjjj",
        "verification_status": "Verified source",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-CRPC-164",
        "source_title": "Code of Criminal Procedure, 1898 (Pakistan)",
        "article_or_section": "Section 164 — Power to record statements and confessions",
        "category": "Recorded interviews",
        "explanation": (
            "Establishes formal judicial safeguards when a Magistrate records statements or confessions "
            "during investigation, which carry distinct procedural requirements from informal police interviews."
        ),
        "source_url": "https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-bpaUY2FqaQ%3D%3D-sg-jjjjjjjjjjjjj",
        "verification_status": "Verified source",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-CASELAW-REVIEW",
        "source_title": "Appellate Jurisprudence on Audio/Video & Modern Device Authentication (Pakistan)",
        "article_or_section": "Judicial Standards for Modern Device Recordings (Requires Case-Specific Citation Verification)",
        "category": "Electronic evidence",
        "explanation": (
            "Superior courts in Pakistan emphasize unbroken chain of custody, original device/source availability, "
            "absence of tampering, and independent corroboration for audio/video evidence. Verify exact current "
            "citations (e.g., PLD / SCMR) with qualified legal counsel before court submission."
        ),
        "source_url": "",
        "verification_status": "Requires legal review",
        "last_verified_date": "2026-12-01",
    },
    {
        "ref_id": "LEG-PK-POLICE-SOP-REVIEW",
        "source_title": "Provincial Police Rules & Witness Interviewing SOPs (Pakistan)",
        "article_or_section": "Investigative Interview Documentation & Recording Guidance",
        "category": "Witness statements",
        "explanation": (
            "Provincial Police Rules (e.g., Police Rules 1934 & provincial amendments) govern case diary (Zimni) "
            "entries and witness examination procedures. Applicable provincial standing orders require human legal review."
        ),
        "source_url": "",
        "verification_status": "Requires legal review",
        "last_verified_date": "2026-12-01",
    },
]


async def seed_initial_data(db: Any) -> None:
    """Ensure baseline laboratory users and legal references exist without duplicating records."""
    now = utc_now_iso()
    for user in DEFAULT_USERS:
        existing = await db["users"].find_one({"username": user["username"]})
        if not existing:
            await db["users"].insert_one(
                {
                    "user_id": user["user_id"],
                    "username": user["username"],
                    "password_hash": hash_password(user["password"]),
                    "full_name": user["full_name"],
                    "role": user["role"],
                    "badge_id": user["badge_id"],
                    "lab_unit": user["lab_unit"],
                    "created_at": now,
                }
            )

    for ref in DEFAULT_LEGAL_REFERENCES:
        existing_ref = await db["legal_references"].find_one({"ref_id": ref["ref_id"]})
        if not existing_ref:
            await db["legal_references"].insert_one({**ref, "created_at": now})


async def load_demonstration_case(db: Any, actor: Dict[str, Any]) -> Dict[str, Any]:
    """Populate Case RG-2026-001 — The Riverside Robbery with clearly labelled DEMO DATA."""
    existing = await db["cases"].find_one({"case_id": DEMO_CASE_ID})
    if existing:
        return {"already_loaded": True, "case_id": DEMO_CASE_ID, "case_ref": DEMO_CASE_REF}

    now = utc_now_iso()
    storage = get_storage()

    # 1. Insert fictional demo case
    demo_case = {
        "case_id": DEMO_CASE_ID,
        "case_ref": DEMO_CASE_REF,
        "title": "The Riverside Robbery (DEMO DATA — FICTIONAL SCENARIO)",
        "category": "Robbery",
        "incident_description": (
            "DEMO DATA — FICTIONAL SCENARIO: On the evening of 2026-11-12 at approximately 21:15, "
            "a commercial courier vehicle was intercepted near Riverside Commercial Annex (Sector G-9). "
            "Witness W-101 reported observing a parked passenger vehicle near the rear service gate shortly "
            "before the incident. Three fictional interview transcripts demonstrate RecallGuard's memory "
            "provenance tracking and suggestive questioning detection."
        ),
        "incident_date": "2026-11-12",
        "location": "Riverside Commercial Annex, Sector G-9 (Fictional)",
        "status": "Active Investigation",
        "assigned_investigator": "Insp. Nadia Qureshi (RGF-INV-014)",
        "suspected_offences": ["Robbery", "Criminal Intimidation (Fictional Scenario)"],
        "witness_pseudonyms": ["Witness-A (W-101)"],
        "investigation_notes": (
            "DEMO DATA — FICTIONAL SCENARIO. Synthetic transcripts provided strictly for forensic "
            "workflow demonstration. Not a real police case or genuine audio recording."
        ),
        "is_demo": True,
        "demo_label": "DEMO DATA — FICTIONAL SCENARIO",
        "created_at": now,
        "updated_at": now,
        "created_by": actor.get("username", "system"),
        "history": [
            {
                "timestamp": now,
                "action": "Demo case initialized",
                "user": actor.get("username", "system"),
            }
        ],
    }
    await db["cases"].insert_one(demo_case)

    # 2. Synthetic transcript evidence files (TXT) stored as preserved demo evidence
    sessions = [
        {
            "interview_id": "INT-RG-001-S1",
            "evidence_id": "EVD-RG-001-T1",
            "filename": "DEMO_Interview_1_Transcript_W101.txt",
            "session_number": 1,
            "title": "Session 1 — Initial Field Account (DEMO DATA)",
            "interview_date": "2026-11-13",
            "interviewer_label": "Interviewer-01",
            "segments": [
                {
                    "segment_id": "SEG-S1-01",
                    "start_time": 0.0,
                    "end_time": 11.5,
                    "speaker_label": "Interviewer-01",
                    "text": "Please tell me in your own words what you saw near Riverside Commercial Annex last night.",
                },
                {
                    "segment_id": "SEG-S1-02",
                    "start_time": 12.0,
                    "end_time": 28.4,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "Around 9:10 PM I walked past the rear service gate. I saw a vehicle parked with its headlights off near the loading bay.",
                },
                {
                    "segment_id": "SEG-S1-03",
                    "start_time": 29.0,
                    "end_time": 36.2,
                    "speaker_label": "Interviewer-01",
                    "text": "Can you describe the vehicle you saw, including its colour or model?",
                },
                {
                    "segment_id": "SEG-S1-04",
                    "start_time": 37.0,
                    "end_time": 52.8,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "I saw a vehicle, but I couldn't identify its colour because the streetlamp near the gate was flickering and it was quite dark.",
                },
            ],
        },
        {
            "interview_id": "INT-RG-001-S2",
            "evidence_id": "EVD-RG-001-T2",
            "filename": "DEMO_Interview_2_Transcript_W101.txt",
            "session_number": 2,
            "title": "Session 2 — Follow-Up Questioning (DEMO DATA)",
            "interview_date": "2026-11-15",
            "interviewer_label": "Interviewer-02",
            "segments": [
                {
                    "segment_id": "SEG-S2-01",
                    "start_time": 0.0,
                    "end_time": 9.8,
                    "speaker_label": "Interviewer-02",
                    "text": "Thank you for coming back. Thinking again about the parked car near the loading bay, could it have been red?",
                },
                {
                    "segment_id": "SEG-S2-02",
                    "start_time": 10.5,
                    "end_time": 21.0,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "I am not completely sure, maybe it looked dark or something like that in the dim light.",
                },
                {
                    "segment_id": "SEG-S2-03",
                    "start_time": 21.8,
                    "end_time": 32.5,
                    "speaker_label": "Interviewer-02",
                    "text": "Were there two men standing beside the red car or did they stay inside?",
                },
                {
                    "segment_id": "SEG-S2-04",
                    "start_time": 33.2,
                    "end_time": 44.0,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "I only noticed one person standing near the driver door around 9:10 PM.",
                },
            ],
        },
        {
            "interview_id": "INT-RG-001-S3",
            "evidence_id": "EVD-RG-001-T3",
            "filename": "DEMO_Interview_3_Transcript_W101.txt",
            "session_number": 3,
            "title": "Session 3 — Formal Statement Review (DEMO DATA)",
            "interview_date": "2026-11-19",
            "interviewer_label": "Interviewer-01",
            "segments": [
                {
                    "segment_id": "SEG-S3-01",
                    "start_time": 0.0,
                    "end_time": 10.2,
                    "speaker_label": "Interviewer-01",
                    "text": "Please walk us through the vehicle and timeline once more for the formal record.",
                },
                {
                    "segment_id": "SEG-S3-02",
                    "start_time": 10.8,
                    "end_time": 27.0,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "Around 9:10 PM near the Riverside Annex service gate, I remember it was red — a red car was parked by the loading bay.",
                },
                {
                    "segment_id": "SEG-S3-03",
                    "start_time": 27.6,
                    "end_time": 38.0,
                    "speaker_label": "Witness-A (W-101)",
                    "text": "One person stood beside the driver side before the courier van arrived.",
                },
            ],
        },
    ]

    for sess in sessions:
        raw_lines = [
            f"DEMO DATA — FICTIONAL SCENARIO ({DEMO_CASE_REF})",
            f"Interview: {sess['title']} | Date: {sess['interview_date']}",
            "",
        ]
        for seg in sess["segments"]:
            raw_lines.append(
                f"[{seg['start_time']:.1f}s - {seg['end_time']:.1f}s] {seg['speaker_label']}: {seg['text']}"
            )
        content_bytes = "\n".join(raw_lines).encode("utf-8")
        sha256 = compute_sha256_bytes(content_bytes)
        storage_key = storage.save_original_evidence(
            DEMO_CASE_ID, sess["evidence_id"], sess["filename"], content_bytes
        )

        ev_doc = {
            "evidence_id": sess["evidence_id"],
            "case_id": DEMO_CASE_ID,
            "original_filename": sess["filename"],
            "mime_type": "text/plain",
            "evidence_type": "Synthetic Demo Transcript",
            "file_size": len(content_bytes),
            "sha256": sha256,
            "upload_timestamp": now,
            "uploaded_by": actor.get("username", "system"),
            "status": "Integrity Verified (Demo)",
            "storage_location": storage_key,
            "is_demo": True,
            "demo_label": "DEMO DATA — FICTIONAL SCENARIO",
            "chain_of_custody": [
                {
                    "event_id": f"COC-{uuid.uuid4().hex[:8].upper()}",
                    "event_type": "Evidence uploaded",
                    "timestamp": now,
                    "user_id": actor.get("user_id", "system"),
                    "username": actor.get("username", "system"),
                    "full_name": actor.get("full_name", "System Demo Loader"),
                    "role": actor.get("role", "System"),
                    "location": "RecallGuard Demo Seeder",
                    "notes": "DEMO DATA — FICTIONAL SCENARIO synthetic transcript seeded.",
                }
            ],
        }
        await db["evidence"].insert_one(ev_doc)

        transcript_id = f"TRN-{sess['interview_id']}"
        interview_doc = {
            "interview_id": sess["interview_id"],
            "case_id": DEMO_CASE_ID,
            "evidence_id": sess["evidence_id"],
            "transcript_id": transcript_id,
            "title": sess["title"],
            "session_number": sess["session_number"],
            "interview_date": sess["interview_date"],
            "location": "Riverside Annex Field Office (Fictional)",
            "interviewer_label": sess["interviewer_label"],
            "witness_pseudonym": "Witness-A (W-101)",
            "interview_type": "Witness Interview",
            "procedure_notes": "DEMO DATA — FICTIONAL SCENARIO",
            "is_demo": True,
            "created_at": now,
        }
        await db["interviews"].insert_one(interview_doc)

        full_text = "\n".join(f"{s['speaker_label']}: {s['text']}" for s in sess["segments"])
        transcript_doc = {
            "transcript_id": transcript_id,
            "interview_id": sess["interview_id"],
            "evidence_id": sess["evidence_id"],
            "case_id": DEMO_CASE_ID,
            "source": "DEMO DATA — FICTIONAL SCENARIO (Synthetic Transcript)",
            "language": "en",
            "original_text": full_text,
            "working_text": full_text,
            "human_reviewed": False,
            "review_notes": "Synthetic demonstration transcript. Not a genuine audio transcription.",
            "is_demo": True,
            "created_at": now,
            "updated_at": now,
        }
        await db["transcripts"].insert_one(transcript_doc)

        for idx, seg in enumerate(sess["segments"]):
            await db["transcript_segments"].insert_one(
                {
                    "segment_id": seg["segment_id"],
                    "transcript_id": transcript_id,
                    "interview_id": sess["interview_id"],
                    "case_id": DEMO_CASE_ID,
                    "index": idx,
                    "start_time": seg["start_time"],
                    "end_time": seg["end_time"],
                    "speaker_label": seg["speaker_label"],
                    "original_text": seg["text"],
                    "corrected_text": seg["text"],
                    "uncertain_words": [],
                    "annotation": "",
                    "evidence_refs": [sess["evidence_id"]],
                    "is_demo": True,
                }
            )

    # 3. Pre-populate sample Interview Analysis for Session 2 (showing suggestive/compound questions)
    await db["interview_analyses"].insert_one(
        {
            "analysis_id": "IA-DEMO-RG001-S2",
            "interview_id": "INT-RG-001-S2",
            "case_id": DEMO_CASE_ID,
            "provider": "Deterministic Forensic Rule Engine (Demo Baseline)",
            "is_fallback": True,
            "is_demo": True,
            "created_at": now,
            "summary": (
                "DEMO DATA — FICTIONAL SCENARIO: Session 2 contains suggestive and assumptive phrasing "
                "introducing the vehicle colour ('red') and suspect count ('two men'). This observation "
                "does not invalidate the entire interview or imply witness dishonesty."
            ),
            "questions": [
                {
                    "finding_id": "Q-DEMO-01",
                    "finding_category": "Suggestive question",
                    "evidence_reference": "EVD-RG-001-T2 / SEG-S2-01",
                    "transcript_quotation": "Thinking again about the parked car near the loading bay, could it have been red?",
                    "timestamp": "00:00 - 00:09",
                    "speaker_label": "Interviewer-02",
                    "explanation": "Introduces a specific vehicle colour ('red') that the witness previously stated they could not identify.",
                    "possible_recall_impact": "May introduce post-event information into subsequent recall attempts.",
                    "suggested_neutral_alternative": "Can you describe any visual details you recall about the parked vehicle?",
                    "confidence_note": "High structural alignment with suggestive questioning criteria (not a determination of truth).",
                    "limitations": "Text-only synthetic transcript; vocal emphasis and non-verbal cues are not present.",
                    "suggested_human_action": "Review alongside Session 1 response before relying on colour detail.",
                },
                {
                    "finding_id": "Q-DEMO-02",
                    "finding_category": "Multiple or compound question",
                    "evidence_reference": "EVD-RG-001-T2 / SEG-S2-03",
                    "transcript_quotation": "Were there two men standing beside the red car or did they stay inside?",
                    "timestamp": "00:21 - 00:32",
                    "speaker_label": "Interviewer-02",
                    "explanation": "Combines an embedded assumption ('red car', 'two men') with a forced-choice clause.",
                    "possible_recall_impact": "Witness may answer one clause while inadvertently leaving embedded assumptions unchallenged.",
                    "suggested_neutral_alternative": "Did you notice anyone near the vehicle? If so, how many people did you see and where were they?",
                    "confidence_note": "High structural alignment with compound/assumptive questioning criteria.",
                    "limitations": "Requires human review of full conversational context.",
                    "suggested_human_action": "Flag for open-ended clarification if needed.",
                },
            ],
            "frameworks": [
                {
                    "framework_name": "PEACE Framework & TED Questioning",
                    "techniques_identified": ["Initial rapport framing"],
                    "techniques_missing": ["Open-ended TED prompts (Tell, Explain, Describe)", "Free recall before probing"],
                    "potential_concerns": ["Early introduction of uncorroborated vehicle colour ('red')"],
                    "improvement_recommendations": ["Use neutral open prompts before introducing specific descriptors."],
                    "appropriateness_explanation": "PEACE prioritizes non-leading free recall to minimize memory contamination.",
                }
            ],
            "overall_limitations": "DEMO DATA — FICTIONAL SCENARIO. AI/rule observations require qualified human review.",
            "human_review_required": True,
        }
    )

    # 4. Pre-populate Memory Integrity finding for Vehicle Colour
    await db["memory_findings"].insert_one(
        {
            "analysis_id": "MEM-DEMO-RG001",
            "case_id": DEMO_CASE_ID,
            "witness_pseudonym": "Witness-A (W-101)",
            "provider": "RecallGuard Forensic Memory Provenance Baseline (Demo)",
            "is_fallback": True,
            "is_demo": True,
            "created_at": now,
            "summary": (
                "DEMO DATA — FICTIONAL SCENARIO: Comparison across Sessions 1, 2, and 3 shows that vehicle colour "
                "was initially unknown in Session 1, introduced as 'red' by Interviewer-02 in Session 2, and "
                "subsequently recalled as 'red' by Witness-A in Session 3."
            ),
            "details": [
                {
                    "finding_id": "DET-DEMO-COLOUR",
                    "detail_name": "Vehicle colour",
                    "finding_category": "Potential memory contamination indicator",
                    "evidence_reference": "EVD-RG-001-T1, EVD-RG-001-T2, EVD-RG-001-T3",
                    "first_appearance_interview_id": "INT-RG-001-S1",
                    "first_speaker": "Witness-A (W-101)",
                    "timestamp": "00:37 - 00:52 (Session 1)",
                    "transcript_quotation": "I saw a vehicle, but I couldn't identify its colour because the streetlamp near the gate was flickering and it was quite dark.",
                    "explanation": (
                        "Colour was initially reported as unknown in Session 1. 'Red' was introduced by Interviewer-02 "
                        "in Session 2 ('could it have been red?'). In Session 3, Witness-A stated 'I remember it was red'. "
                        "This sequence indicates potential post-interview information influence."
                    ),
                    "contamination_indicator": True,
                    "contamination_label": "Potential memory contamination indicator",
                    "confidence_note": "Observed lexical and provenance sequence across three recorded sessions; does NOT establish witness dishonesty or coaching.",
                    "limitations": "Cannot determine internal cognitive state or unrecorded discussions outside transcripts.",
                    "suggested_human_action": "Corroborate vehicle colour independently via CCTV, toll/gate logs, or physical evidence.",
                    "occurrences": [
                        {
                            "interview_id": "INT-RG-001-S1",
                            "session_number": 1,
                            "interview_date": "2026-11-13",
                            "timestamp": "00:37 - 00:52",
                            "speaker_label": "Witness-A (W-101)",
                            "transcript_quotation": "I saw a vehicle, but I couldn't identify its colour because the streetlamp near the gate was flickering and it was quite dark.",
                            "source_classification": "Independently recalled information",
                            "originated_from": "witness_response",
                            "wording_change_note": "Initial account: colour explicitly unknown due to poor lighting.",
                        },
                        {
                            "interview_id": "INT-RG-001-S2",
                            "session_number": 2,
                            "interview_date": "2026-11-15",
                            "timestamp": "00:00 - 00:09",
                            "speaker_label": "Interviewer-02",
                            "transcript_quotation": "Thinking again about the parked car near the loading bay, could it have been red?",
                            "source_classification": "Interviewer-introduced information",
                            "originated_from": "interviewer_question",
                            "wording_change_note": "Specific colour 'red' introduced in interviewer prompt; witness expressed uncertainty.",
                        },
                        {
                            "interview_id": "INT-RG-001-S3",
                            "session_number": 3,
                            "interview_date": "2026-11-19",
                            "timestamp": "00:10 - 00:27",
                            "speaker_label": "Witness-A (W-101)",
                            "transcript_quotation": "Around 9:10 PM near the Riverside Annex service gate, I remember it was red — a red car was parked by the loading bay.",
                            "source_classification": "Interviewer-introduced information",
                            "originated_from": "witness_response",
                            "wording_change_note": "Witness adopts 'red' descriptor following Session 2 prompt.",
                        },
                    ],
                },
                {
                    "finding_id": "DET-DEMO-TIME",
                    "detail_name": "Approximate observation time (~21:10)",
                    "finding_category": "Consistent independent detail",
                    "evidence_reference": "EVD-RG-001-T1, EVD-RG-001-T2, EVD-RG-001-T3",
                    "first_appearance_interview_id": "INT-RG-001-S1",
                    "first_speaker": "Witness-A (W-101)",
                    "timestamp": "00:12 - 00:28 (Session 1)",
                    "transcript_quotation": "Around 9:10 PM I walked past the rear service gate.",
                    "explanation": "Timeframe (~9:10 PM) was independently introduced by Witness-A in Session 1 and remained consistent in Sessions 2 and 3.",
                    "contamination_indicator": False,
                    "contamination_label": "Consistent independent recall",
                    "confidence_note": "Consistent across all three sessions.",
                    "limitations": "Self-reported time estimate should be cross-checked with device or CCTV timestamps.",
                    "suggested_human_action": "Verify 21:10 timeframe against Riverside Annex gate logs.",
                    "occurrences": [
                        {
                            "interview_id": "INT-RG-001-S1",
                            "session_number": 1,
                            "interview_date": "2026-11-13",
                            "timestamp": "00:12 - 00:28",
                            "speaker_label": "Witness-A (W-101)",
                            "transcript_quotation": "Around 9:10 PM I walked past the rear service gate.",
                            "source_classification": "Independently recalled information",
                            "originated_from": "witness_response",
                            "wording_change_note": "First independent mention.",
                        },
                        {
                            "interview_id": "INT-RG-001-S2",
                            "session_number": 2,
                            "interview_date": "2026-11-15",
                            "timestamp": "00:33 - 00:44",
                            "speaker_label": "Witness-A (W-101)",
                            "transcript_quotation": "I only noticed one person standing near the driver door around 9:10 PM.",
                            "source_classification": "Independently recalled information",
                            "originated_from": "witness_response",
                            "wording_change_note": "Maintained consistently.",
                        },
                        {
                            "interview_id": "INT-RG-001-S3",
                            "session_number": 3,
                            "interview_date": "2026-11-19",
                            "timestamp": "00:10 - 00:27",
                            "speaker_label": "Witness-A (W-101)",
                            "transcript_quotation": "Around 9:10 PM near the Riverside Annex service gate, I remember it was red — a red car was parked by the loading bay.",
                            "source_classification": "Independently recalled information",
                            "originated_from": "witness_response",
                            "wording_change_note": "Time anchor unchanged.",
                        },
                    ],
                },
            ],
            "contradictions": [
                {
                    "finding_id": "CON-DEMO-01",
                    "topic": "Vehicle colour certainty",
                    "statement_a_interview_id": "INT-RG-001-S1",
                    "statement_a_date": "2026-11-13",
                    "statement_a_timestamp": "00:37 - 00:52",
                    "statement_a_quote": "I saw a vehicle, but I couldn't identify its colour because the streetlamp near the gate was flickering and it was quite dark.",
                    "statement_b_interview_id": "INT-RG-001-S3",
                    "statement_b_date": "2026-11-19",
                    "statement_b_timestamp": "00:10 - 00:27",
                    "statement_b_quote": "Around 9:10 PM near the Riverside Annex service gate, I remember it was red — a red car was parked by the loading bay.",
                    "difference_explanation": "Witness initially stated colour could not be identified due to poor lighting, then later asserted the vehicle was red.",
                    "contextual_considerations": "Interviewer-02 introduced 'red' as a suggestion in Session 2. Post-event suggestion can alter subjective recall certainty without deliberate deception.",
                    "resolving_information_needed": "Independent CCTV footage, gate security logs, or physical paint/vehicle evidence.",
                    "confidence_note": "Documented textual shift; does not imply witness untruthfulness.",
                }
            ],
            "limitations": "DEMO DATA — FICTIONAL SCENARIO. Synthetic demonstration records.",
        }
    )

    # 5. Sample CourtReadiness documentation check
    await db["court_readiness_assessments"].insert_one(
        {
            "assessment_id": "CR-DEMO-RG001",
            "case_id": DEMO_CASE_ID,
            "interview_id": "INT-RG-001-S2",
            "evidence_id": "EVD-RG-001-T2",
            "is_demo": True,
            "created_at": now,
            "documentation_completion_pct": 58,
            "completion_explanation": (
                "58% reflects documentation items marked Verified out of applicable checklist items. "
                "This is NOT a probability of court admissibility."
            ),
            "checks": [
                {"category": "A. Evidence integrity", "item": "Original file preserved & SHA-256 recorded", "status": "Verified", "notes": "Synthetic demo transcript preserved with SHA-256."},
                {"category": "A. Evidence integrity", "item": "Original audio recording available", "status": "Missing", "notes": "DEMO DATA uses synthetic text transcripts; no genuine audio recording attached."},
                {"category": "B. Chain of custody", "item": "Upload & access timestamps logged", "status": "Verified", "notes": "Chain-of-custody entries recorded."},
                {"category": "C. Recording provenance", "item": "Recording device & operator metadata", "status": "Missing", "notes": "Requires physical device & operator documentation for real recordings."},
                {"category": "D. Transcript verification", "item": "Human review against original audio", "status": "Requires human review", "notes": "Synthetic transcript pending reviewer sign-off."},
                {"category": "E. Interview procedure", "item": "Suggestive questions flagged", "status": "Requires human review", "notes": "Session 2 contains suggestive colour prompt requiring legal context review."},
                {"category": "F. Legal review", "item": "Qanun-e-Shahadat Art. 164 & CrPC s.161 review", "status": "Requires human review", "notes": "Awaiting Legal Reviewer sign-off."},
            ],
            "checks_completed": 2,
            "checks_pending": 3,
            "missing_documentation": [
                "Original audio recording & recording device metadata",
                "Independent CCTV / physical corroboration for vehicle colour",
            ],
            "potential_integrity_concerns": [
                "Suggestive question in Session 2 may affect weight given to vehicle colour testimony."
            ],
            "interview_procedure_observations": [
                "Session 1 used open-ended prompting effectively; Session 2 shifted to suggestive/compound phrasing."
            ],
            "legal_references_requiring_review": ["LEG-PK-QSO-164", "LEG-PK-CRPC-161", "LEG-PK-CASELAW-REVIEW"],
            "recommended_next_steps": [
                "Obtain original Riverside Annex CCTV footage covering 20:45-21:30.",
                "Have Legal Reviewer assess distinction between investigative statement (CrPC s.161) and trial evidence.",
            ],
            "disclaimer": (
                "This assessment is an investigative and documentation-support tool. It does not determine "
                "legal admissibility, authenticity, reliability or evidentiary weight. Final decisions rest "
                "with qualified legal professionals and the competent court."
            ),
        }
    )

    # 6. Sample Investigation Strategy recommendation
    await db["investigation_recommendations"].insert_one(
        {
            "strategy_id": "STR-DEMO-RG001",
            "case_id": DEMO_CASE_ID,
            "provider": "RecallGuard Forensic Strategy Baseline (Demo)",
            "is_fallback": True,
            "is_demo": True,
            "created_at": now,
            "summary": "DEMO DATA — FICTIONAL SCENARIO: Prioritize independent corroboration of vehicle and timeline rather than relying on post-suggestion colour recall.",
            "recommended_interview_method": "PEACE Framework with Cognitive Interview Free-Recall",
            "interview_method_rationale": "Preserves uncontaminated witness memory and separates independent recall from interviewer cues.",
            "distinction_summary": {
                "Confirmed case facts": ["Three synthetic demo interview transcripts exist in Evidence Vault with SHA-256 hashes."],
                "User-provided allegations": ["Robbery of courier vehicle near Riverside Commercial Annex at ~21:15 (fictional scenario)."],
                "AI-generated hypotheses": ["Vehicle colour recall in Session 3 may reflect post-event information from Session 2."],
                "Missing information": ["CCTV footage from loading bay", "Streetlamp maintenance/lighting logs", "Courier vehicle GPS/telematics"],
                "Suggested investigative leads": ["Canvass adjacent businesses for dashcam/CCTV recordings between 20:45 and 21:30."],
            },
            "recommendations": [
                {
                    "finding_id": "REC-DEMO-01",
                    "title": "CCTV Preservation & Time-Sync Verification at Riverside Annex",
                    "relevance": "Provides objective visual record independent of witness colour recall uncertainty.",
                    "supporting_case_facts": ["Witness placed vehicle near loading bay around 21:10 under flickering streetlamp."],
                    "evidence_gap_addressed": "Unverified vehicle make, model, and colour.",
                    "suggested_method": "Preserve native NVR/DVR export with SHA-256 hash and document clock offset.",
                    "required_resources": ["Digital Forensic Examiner", "Write-blocker / hash utility", "Preservation request"],
                    "priority": "High",
                    "potential_limitations": "Low-light IR cameras may render colour in monochrome (greyscale).",
                    "legal_procedural_considerations": "Maintain chain of custody and original source metadata per Qanun-e-Shahadat Art. 164.",
                    "epistemic_category": "Suggested investigative leads",
                },
                {
                    "finding_id": "REC-DEMO-02",
                    "title": "Independent Witness Canvass (Non-Leading Protocol)",
                    "relevance": "Corroborates timeline and person count without repeating Session 2 colour suggestion.",
                    "supporting_case_facts": ["Witness-A mentioned one person near driver door at ~21:10."],
                    "evidence_gap_addressed": "Single-witness observation under poor lighting.",
                    "suggested_method": "Structured PEACE/TED interviews with security guards or nearby shop staff.",
                    "required_resources": ["Trained Interviewer", "Audio recorder with device provenance log"],
                    "priority": "Medium",
                    "potential_limitations": "Memory decay increases with elapsed days since 2026-11-12.",
                    "legal_procedural_considerations": "Record under CrPC s.161 procedures without coercive or leading prompts.",
                    "epistemic_category": "Suggested investigative leads",
                },
            ],
            "limitations": "DEMO DATA — FICTIONAL SCENARIO. Final investigative decisions remain with the lead investigator.",
        }
    )

    await record_audit_event(
        db,
        action="demo:load_case",
        resource_type="case",
        resource_id=DEMO_CASE_ID,
        actor=actor,
        case_id=DEMO_CASE_ID,
        details={"case_ref": DEMO_CASE_REF, "is_demo": True},
    )
    return {"already_loaded": False, "case_id": DEMO_CASE_ID, "case_ref": DEMO_CASE_REF}
