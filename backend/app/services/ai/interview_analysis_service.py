"""Interview questioning & forensic framework analysis service (Groq + deterministic fallback)."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List

from app.models.schemas import (
    ClassifiedQuestionAI,
    FrameworkAssessmentAI,
    InterviewAnalysisAIOutput,
)
from app.services.ai.groq_client import AIUnavailableError, structured_chat_completion


def _fmt_ts(start: float, end: float) -> str:
    def _m(sec: float) -> str:
        s = max(0, int(round(sec)))
        return f"{s // 60:02d}:{s % 60:02d}"
    return f"{_m(start)} - {_m(end)}"


def _is_interviewer_or_question(seg: Dict[str, Any]) -> bool:
    speaker = str(seg.get("speaker_label", "")).lower()
    text = str(seg.get("corrected_text") or seg.get("original_text") or "").strip()
    if "interviewer" in speaker or "officer" in speaker or "investigator" in speaker:
        return "?" in text or len(text.split()) >= 3
    return text.endswith("?")


def _offline_classify_question(
    text: str,
    prior_questions: List[str],
    witness_prior_text: str,
) -> tuple[str, str, str, str]:
    """Deterministic linguistic classification for fallback mode (never fabricated)."""
    lower = text.lower().strip()
    words = lower.split()

    # Check repeated question
    norm = re.sub(r"[^a-z0-9\s]", "", lower)
    if any(norm == re.sub(r"[^a-z0-9\s]", "", pq.lower()) for pq in prior_questions):
        return (
            "Repeated question",
            "Substantively repeats a question already asked earlier in this interview.",
            "Repeated questioning can signal dissatisfaction with the prior answer and nudge the interviewee to alter or guess details.",
            "Acknowledge the previous response and ask an open clarification prompt only if a specific gap remains.",
        )

    # Multiple or compound question
    if lower.count("?") > 1 or (" or did " in lower) or (" and did " in lower and len(words) > 10):
        return (
            "Multiple or compound question",
            "Combines two or more distinct queries or forced alternatives inside a single turn.",
            "The interviewee may answer only one part while leaving embedded premises unaddressed.",
            "Split into single, focused open-ended questions asked one at a time.",
        )

    # Suggestive cues (introducing specific colours, numbers, items not in witness prior text)
    suggestive_patterns = [
        r"\bcould it have been\b",
        r"\bwasn't it\b",
        r"\bisn't it\b",
        r"\bdidn't you\b",
        r"\byou saw (a|the)\b",
        r"\bwearing a (red|blue|black|white|green|yellow)\b",
    ]
    if any(re.search(pat, lower) for pat in suggestive_patterns):
        return (
            "Suggestive question",
            "Introduces specific descriptive details or nudges toward an expected answer.",
            "May introduce post-event information that contaminates subsequent recall.",
            "Ask a neutral free-recall prompt without naming unverified attributes (e.g., 'Can you describe what you observed?').",
        )

    # Leading / Assumptive cues
    if re.search(r"^(was|were|did|had|is|are)\s+(the|he|she|they|it)\b", lower) and any(
        tok in lower for tok in ("red", "blue", "black", "white", "gun", "knife", "two", "three", "fast", "running")
    ):
        return (
            "Leading question",
            "Frames a closed yes/no check containing a specific uncorroborated attribute.",
            "Can constrain recall to confirming or denying an interviewer-supplied hypothesis.",
            "Use an open TED prompt: 'Tell me everything you remember about that person/object.'",
        )

    if re.search(r"\bwhen (he|she|they) (ran|left|took|hit|stole)\b", lower) or re.search(r"\bhow fast\b", lower):
        return (
            "Assumptive question",
            "Presupposes an unestablished action or condition inside the question stem.",
            "Presuppositions can lead interviewees to accept embedded premises without noticing.",
            "First ask whether the event occurred before asking about manner or attributes.",
        )

    # Open-ended / TED / 5W+H
    if re.search(r"^(tell|explain|describe|please tell|walk us through|what happened|how did)\b", lower) or (
        re.search(r"\b(describe|in your own words|everything you)\b", lower)
    ):
        return (
            "Open-ended question",
            "Invites an unrestricted narrative response without supplying descriptive answers.",
            "Supports uncontaminated free recall consistent with PEACE and Cognitive Interview principles.",
            "No change needed; allow uninterrupted witness response followed by neutral follow-ups.",
        )

    # Clarification / Follow-up
    if re.search(r"\b(clarify|you mentioned|what did you mean|earlier you said|regarding)\b", lower):
        return (
            "Clarification question",
            "References the interviewee's own prior statement to clarify meaning or precision.",
            "Generally low contamination risk when phrased neutrally using the witness's exact words.",
            "Maintain neutral framing anchored to the witness's own terminology.",
        )

    if lower.startswith(("when ", "where ", "who ", "what ", "which ", "how ")) and len(words) <= 14:
        return (
            "Follow-up question",
            "Targets a specific factual dimension (5W+H) to expand on an earlier account.",
            "Effective after free recall, provided it does not presuppose unmentioned facts.",
            "Pair with open prompts ('Tell me more about...') if fuller context is needed.",
        )

    if lower.startswith(("did ", "was ", "were ", "is ", "are ", "do ", "have ", "can you confirm")):
        return (
            "Closed question",
            "Restricts the response toward a yes/no or narrow confirmation.",
            "Overuse of closed questions early in an interview can limit recall breadth.",
            "Consider rephrasing with 'Tell, Explain, or Describe' before using closed checks.",
        )

    return (
        "Follow-up question",
        "Probes an aspect of the interviewee's account.",
        "Impact depends on whether the phrasing introduces new information.",
        "Ensure follow-up questions remain open and grounded in prior witness statements.",
    )


def _offline_interview_analysis(
    *,
    interview_doc: Dict[str, Any],
    segments: List[Dict[str, Any]],
    fallback_reason: str,
) -> Dict[str, Any]:
    """Build an honest deterministic forensic analysis from actual transcript segments."""
    evidence_id = interview_doc.get("evidence_id") or interview_doc["interview_id"]
    questions: List[ClassifiedQuestionAI] = []
    prior_questions: List[str] = []
    witness_accum = []
    open_count = 0
    risk_count = 0
    has_ted = False
    has_5wh = False

    for seg in segments:
        text = str(seg.get("corrected_text") or seg.get("original_text") or "").strip()
        if not text:
            continue
        speaker = str(seg.get("speaker_label") or "Speaker Unassigned")
        if _is_interviewer_or_question(seg):
            cat, expl, impact, alt = _offline_classify_question(
                text, prior_questions, " ".join(witness_accum)
            )
            prior_questions.append(text)
            if cat == "Open-ended question":
                open_count += 1
            if cat in ("Leading question", "Suggestive question", "Multiple or compound question", "Assumptive question"):
                risk_count += 1
            low = text.lower()
            if any(k in low for k in ("tell", "explain", "describe", "own words")):
                has_ted = True
            if any(k in low for k in ("who ", "what ", "when ", "where ", "why ", "how ")):
                has_5wh = True

            questions.append(
                ClassifiedQuestionAI(
                    finding_id=f"Q-{uuid.uuid4().hex[:6].upper()}",
                    finding_category=cat,  # type: ignore[arg-type]
                    evidence_reference=f"{evidence_id} / {seg.get('segment_id', 'SEG')}",
                    transcript_quotation=text,
                    timestamp=_fmt_ts(float(seg.get("start_time", 0.0)), float(seg.get("end_time", 0.0))),
                    speaker_label=speaker,
                    explanation=expl,
                    possible_recall_impact=impact,
                    suggested_neutral_alternative=alt,
                    confidence_note="Deterministic rule classification (offline fallback). Not a determination of witness credibility.",
                    limitations="Rule-based lexical inspection does not capture intonation, pauses, or external case context.",
                    suggested_human_action="Review flagged prompt alongside the original recording.",
                )
            )
        else:
            witness_accum.append(text)

    if not questions:
        return {
            "provider": f"Offline Deterministic Forensic Rule Engine (Fallback: {fallback_reason})",
            "is_fallback": True,
            "external_ai_used": False,
            "summary": "Insufficient evidence: No identifiable interviewer questions were found in the supplied transcript segments.",
            "questions": [],
            "frameworks": [],
            "overall_limitations": (
                "No questions could be classified from the available segments. "
                "Verify speaker labels or transcript text before re-running analysis."
            ),
            "human_review_required": True,
        }

    identified = []
    missing = []
    concerns = []
    recs = []
    if open_count > 0 or has_ted:
        identified.append("Open-ended witness questioning / TED prompts (Tell, Explain, Describe)")
    else:
        missing.append("Open-ended TED prompts (Tell, Explain, Describe)")
        recs.append("Begin questioning with uninterrupted free-recall prompts before narrow probing.")
    if has_5wh:
        identified.append("5W+H structured probing (Who, What, When, Where, Why, How)")
    else:
        missing.append("Structured 5W+H follow-up coverage")
    if risk_count > 0:
        concerns.append(
            f"{risk_count} question(s) exhibited leading, suggestive, compound, or assumptive phrasing. "
            "This does NOT mean the interview is invalid or the witness is unreliable."
        )
        recs.append("Separate details elicited after suggestive prompts from independently recalled details.")

    frameworks = [
        FrameworkAssessmentAI(
            framework_name="PEACE & Cognitive Interview Principles",
            techniques_identified=identified or ["Basic chronological questioning"],
            techniques_missing=missing or ["No major structural gaps flagged by heuristic check"],
            potential_concerns=concerns or ["No high-risk suggestive phrasing detected by heuristic check"],
            improvement_recommendations=recs or ["Maintain non-leading open prompts throughout follow-up sessions."],
            appropriateness_explanation=(
                "PEACE and Cognitive Interview guidelines prioritize free recall and neutral TED/5W+H prompts "
                "to preserve uncontaminated witness memory. Automated checks cannot certify formal compliance."
            ),
        )
    ]

    return {
        "provider": f"Offline Deterministic Forensic Rule Engine (Fallback: {fallback_reason})",
        "is_fallback": True,
        "external_ai_used": False,
        "summary": (
            f"Classified {len(questions)} question(s) across {len(segments)} transcript segment(s). "
            f"Identified {open_count} open-ended prompt(s) and {risk_count} potentially leading/suggestive/compound prompt(s). "
            "Flagged questions do not automatically invalidate the interview."
        ),
        "questions": [q.model_dump() for q in questions],
        "frameworks": [f.model_dump() for f in frameworks],
        "overall_limitations": (
            f"Generated via offline deterministic rule engine ({fallback_reason}). "
            "Does not claim formal procedural certification; human forensic review is required."
        ),
        "human_review_required": True,
    }


INTERVIEW_SCHEMA_GUIDE = (
    '{"summary":"str","questions":[{"finding_id":"Q-1","finding_category":"Open-ended question|'
    'Closed question|Leading question|Suggestive question|Multiple or compound question|'
    'Repeated question|Assumptive question|Clarification question|Follow-up question",'
    '"evidence_reference":"str","transcript_quotation":"verbatim","timestamp":"MM:SS - MM:SS",'
    '"speaker_label":"str","explanation":"str","possible_recall_impact":"str",'
    '"suggested_neutral_alternative":"str","confidence_note":"str","limitations":"str",'
    '"suggested_human_action":"str"}],"frameworks":[{"framework_name":"str",'
    '"techniques_identified":["str"],"techniques_missing":["str"],"potential_concerns":["str"],'
    '"improvement_recommendations":["str"],"appropriateness_explanation":"str"}],'
    '"overall_limitations":"str","human_review_required":true}'
)


async def analyse_interview_transcript(
    *,
    interview_doc: Dict[str, Any],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run Groq structured interview question analysis, falling back transparently if unavailable."""
    if not segments:
        return {
            "provider": "Insufficient Evidence",
            "fallback_reason": "No transcript segments associated with this interview.",
            "is_fallback": True,
            "external_ai_used": False,
            "summary": "Insufficient evidence: No transcript segments are associated with this interview.",
            "questions": [],
            "frameworks": [],
            "overall_limitations": "Upload or enter transcript segments before running Interview Analysis.",
            "human_review_required": True,
        }

    evidence_id = interview_doc.get("evidence_id") or interview_doc["interview_id"]
    compact_lines = [
        f"[{s.get('segment_id') or f'SEG-{i+1}'} | {_fmt_ts(float(s.get('start_time', 0.0)), float(s.get('end_time', 0.0)))}] "
        f"{s.get('speaker_label', 'Speaker Unassigned')}: {s.get('corrected_text') or s.get('original_text') or ''}"
        for i, s in enumerate(segments)
        if (s.get("corrected_text") or s.get("original_text") or "").strip()
    ]
    compact_block = "\n".join(compact_lines)
    # Trim safely if an exceptionally long transcript exceeds single-call budget
    if len(compact_block) > 7500:
        # Prioritize question turns + surrounding context lines while keeping original DB transcript intact
        kept: List[str] = []
        total_len = 0
        for idx, line in enumerate(compact_lines):
            if "?" in line or "interviewer" in line.lower() or total_len < 5500:
                if total_len + len(line) > 7500:
                    break
                kept.append(line)
                total_len += len(line) + 1
        compact_block = "\n".join(kept)

    system_prompt = (
        "You are a forensic investigative interviewing analyst assisting RecallGuard. "
        "Analyse ONLY the provided transcript segments. Classify every interviewer question into one of: "
        "'Open-ended question', 'Closed question', 'Leading question', 'Suggestive question', "
        "'Multiple or compound question', 'Repeated question', 'Assumptive question', "
        "'Clarification question', 'Follow-up question'. "
        "Preserve exact verbatim quotations and exact timestamps from the input. "
        "Evaluate against PEACE framework, Cognitive Interview principles, TED questions, and 5W+H questioning. "
        "Explicitly note that a leading or suggestive question does NOT automatically invalidate an interview "
        "or prove witness dishonesty, and do NOT claim formal certification."
    )
    user_prompt = (
        f"Interview: {interview_doc['interview_id']} | Ref: {evidence_id} | Date: {interview_doc.get('interview_date', 'Unknown')}\n"
        f"Segments:\n{compact_block}"
    )

    try:
        parsed, model_name = await structured_chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=InterviewAnalysisAIOutput,
            schema_guide=INTERVIEW_SCHEMA_GUIDE,
            max_completion_tokens=2000,
        )
        return {
            "provider": f"GroqCloud ({model_name})",
            "fallback_reason": None,
            "is_fallback": False,
            "external_ai_used": True,
            **parsed.model_dump(),
        }
    except AIUnavailableError as exc:
        offline = _offline_interview_analysis(
            interview_doc=interview_doc,
            segments=segments,
            fallback_reason=exc.message,
        )
        offline["provider"] = "Offline Deterministic Forensic Rule Engine"
        offline["fallback_reason"] = exc.message
        return offline
