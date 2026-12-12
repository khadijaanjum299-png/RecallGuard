"""Cross-interview memory provenance & contradiction analysis service (Groq + deterministic fallback)."""

from __future__ import annotations

import asyncio
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.models.schemas import (
    ContradictionFindingAI,
    DetailOccurrenceAI,
    MemoryDetailFindingAI,
    MemoryIntegrityAIOutput,
)
from app.services.ai.groq_client import AIUnavailableError, structured_chat_completion

MAX_COMBINED_PROMPT_CHARS = 7200
MAX_CHUNK_CHARS = 2800

COLOR_WORDS = ("red", "blue", "black", "white", "silver", "grey", "gray", "green", "yellow", "brown")

UNCERTAINTY_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (r"\bnot completely sure\b", "expressed partial uncertainty ('not completely sure')"),
    (r"\bnot sure\b|\bunsure\b", "expressed uncertainty ('not sure')"),
    (r"\bapproximately\b|\baround\b|\babout\b", "gave an approximate estimate"),
    (r"\bdo not remember\b|\bdon't remember\b|\bcannot recall\b|\bcouldn't recall\b", "reported inability to recall"),
    (r"\bdo not clearly remember\b|\bdon't clearly remember\b", "reported unclear recollection"),
    (r"\bcannot say for certain\b|\bcannot confirm\b|\bnot certain\b", "declined to confirm with certainty"),
    (r"\bmay have\b|\bmight have\b|\bcould have\b|\bmaybe\b", "used tentative modal phrasing"),
    (r"\bi think\b", "framed recall tentatively ('I think')"),
)

NEGATION_RE = re.compile(
    r"\b(do not|don't|did not|didn't|cannot|can't|couldn't|could not|never|no)\s+"
    r"(clearly\s+)?(remember|recall|confirm|see|notice|send|connect|copy|open|know)\b",
    re.IGNORECASE,
)

STOP_WORDS = {
    "about", "after", "again", "around", "because", "before", "being", "between",
    "cannot", "could", "clearly", "december", "document", "during", "every",
    "followup", "initial", "interview", "maybe", "memory", "morning", "nearly",
    "never", "nobody", "nothing", "noticed", "office", "outside", "please",
    "recollection", "remember", "recall", "reported", "second", "session",
    "shortly", "shown", "speaker", "statement", "still", "their", "there",
    "these", "thing", "think", "those", "through", "timeline", "today",
    "until", "walked", "where", "which", "while", "witness", "would", "yesterday",
}


class _SessionDigestAI(BaseModel):
    key_statements: List[str] = Field(default_factory=list)


MEMORY_SCHEMA_GUIDE = (
    '{"case_id":"str","witness_pseudonym":"str","summary":"str",'
    '"compared_interview_ids":["INT-1","INT-2"],'
    '"details":[{"finding_id":"DET-1","detail_name":"str","finding_category":"str",'
    '"evidence_reference":"str","first_appearance_interview_id":"str","first_speaker":"str",'
    '"timestamp":"MM:SS - MM:SS","transcript_quotation":"verbatim","explanation":"str",'
    '"contamination_indicator":false,"contamination_label":"str","confidence_note":"str",'
    '"limitations":"str","suggested_human_action":"str","occurrences":[{'
    '"interview_id":"str","session_number":1,"interview_date":"YYYY-MM-DD","timestamp":"MM:SS - MM:SS",'
    '"speaker_label":"str","transcript_quotation":"verbatim",'
    '"source_classification":"Independently recalled information|Interviewer-introduced information|'
    'Externally introduced information|Unclear origin|Contradictory information",'
    '"originated_from":"witness_response|interviewer_question|external_material|unclear",'
    '"wording_change_note":"str"}]}],'
    '"contradictions":[{"finding_id":"CON-1","topic":"str","statement_a_interview_id":"str",'
    '"statement_a_date":"str","statement_a_timestamp":"str","statement_a_quote":"verbatim",'
    '"statement_b_interview_id":"str","statement_b_date":"str","statement_b_timestamp":"str",'
    '"statement_b_quote":"verbatim","difference_explanation":"str","contextual_considerations":"str",'
    '"resolving_information_needed":"str","confidence_note":"str"}],'
    '"changes_detected":["str"],"new_recollections":["str"],"missing_details":["str"],'
    '"uncertainty_notes":["str"],"neutral_followup_questions":["str"],"limitations":"str"}'
)


def _fmt_ts(start: float, end: float) -> str:
    def _m(sec: float) -> str:
        s = max(0, int(round(sec)))
        return f"{s // 60:02d}:{s % 60:02d}"
    return f"{_m(start)} - {_m(end)}"


def _seg_text(seg: Dict[str, Any]) -> str:
    return str(seg.get("corrected_text") or seg.get("original_text") or "").strip()


def _is_interviewer(speaker: str, text: str) -> bool:
    low = speaker.lower()
    if any(k in low for k in ("interviewer", "investigator", "officer", "questioner")):
        return True
    return text.endswith("?") and "witness" not in low and "speaker a" not in low


def _extract_topic_terms(text: str) -> List[str]:
    """Extract meaningful domain nouns/concepts from a segment for deterministic cross-session matching."""
    terms: List[str] = []
    # Multi-word project/entity mentions (e.g. "Project Orion", "Project Shadow", "USB drive")
    for m in re.finditer(r"\b(Project\s+[A-Z][A-Za-z0-9_-]+|USB\s+(?:drive|device)|requirements\s+PDF|event\s+timeline|loading\s+bay|service\s+gate)\b", text, re.IGNORECASE):
        terms.append(m.group(0).strip())
    # Single meaningful keywords
    for tok in re.findall(r"\b[a-zA-Z]{3,}\b", text.lower()):
        if tok not in STOP_WORDS and tok not in COLOR_WORDS:
            if tok in {
                "usb", "drive", "device", "folder", "repository", "file", "files", "pdf",
                "laptop", "workstation", "email", "outside", "company", "vehicle", "car",
                "courier", "gate", "streetlamp", "person", "door", "copied", "copy",
                "sent", "sending", "opened", "arrived", "arriving", "left", "connected",
                "requirements", "timeline", "badge", "access", "password", "camera", "cctv",
            }:
                terms.append(tok)
    # Deduplicate preserving order
    seen = set()
    out = []
    for t in terms:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out


def _normalize_topic_label(term: str) -> str:
    low = term.lower()
    if low in ("usb", "usb drive", "usb device", "device", "connected"):
        return "Removable USB / device activity"
    if low in ("pdf", "requirements pdf", "file", "files", "copied", "copy"):
        return "File / document copying"
    if low in ("folder", "repository", "opened"):
        return "Project folder / repository access"
    if low in ("outside", "company", "sent", "sending", "email"):
        return "External transmission / disclosure"
    if low in ("arrived", "arriving", "left", "workstation"):
        return "Workstation arrival & departure"
    if low.startswith("project "):
        return f"Reference to {term}"
    return f"Detail: {term}"


def _format_sessions_compact(sessions: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for sess in sessions:
        ev_ref = sess.get("evidence_id") or sess["interview_id"]
        lines.append(
            f"=== Session {sess.get('session_number', 1)} | {sess['interview_id']} | "
            f"Date: {sess.get('interview_date', 'Unknown')} | Evidence: {ev_ref} ==="
        )
        for seg in sess.get("segments", []):
            txt = _seg_text(seg)
            if not txt:
                continue
            ts = _fmt_ts(float(seg.get("start_time", 0.0)), float(seg.get("end_time", 0.0)))
            spk = seg.get("speaker_label", "Speaker Unassigned")
            lines.append(f"[{ts}] {spk}: {txt}")
    return "\n".join(lines)


async def _distill_large_sessions(sessions: List[Dict[str, Any]]) -> str:
    """Safely chunk oversized transcripts into token-budgeted digests while keeping verbatim quotes."""
    distilled_blocks: List[str] = []
    for sess in sessions:
        header = (
            f"=== Session {sess.get('session_number', 1)} | {sess['interview_id']} | "
            f"Date: {sess.get('interview_date', 'Unknown')} ==="
        )
        segs = [s for s in sess.get("segments", []) if _seg_text(s)]
        chunks: List[List[Dict[str, Any]]] = []
        current_chunk: List[Dict[str, Any]] = []
        current_len = 0
        for seg in segs:
            line = f"[{_fmt_ts(float(seg.get('start_time', 0)), float(seg.get('end_time', 0)))}] {seg.get('speaker_label', 'Speaker')}: {_seg_text(seg)}"
            if current_chunk and current_len + len(line) > MAX_CHUNK_CHARS:
                chunks.append(current_chunk)
                current_chunk = [seg]
                current_len = len(line)
            else:
                current_chunk.append(seg)
                current_len += len(line)
        if current_chunk:
            chunks.append(current_chunk)

        if len(chunks) <= 1:
            distilled_blocks.append(_format_sessions_compact([sess]))
            continue

        sess_statements: List[str] = []
        for idx, ch in enumerate(chunks):
            ch_text = "\n".join(
                f"[{_fmt_ts(float(s.get('start_time', 0)), float(s.get('end_time', 0)))}] "
                f"{s.get('speaker_label', 'Speaker')}: {_seg_text(s)}"
                for s in ch
            )
            parsed, _ = await structured_chat_completion(
                system_prompt=(
                    "Extract key factual assertions, uncertainties, denials, and interviewer prompts "
                    "from this interview chunk. Keep short verbatim quotes and [MM:SS - MM:SS] Speaker prefixes."
                ),
                user_prompt=f"{header} (Part {idx + 1}/{len(chunks)})\n{ch_text}",
                response_schema=_SessionDigestAI,
                schema_guide='{"key_statements":["[MM:SS - MM:SS] Speaker: verbatim or concise factual quote"]}',
                max_completion_tokens=700,
            )
            sess_statements.extend(parsed.key_statements)
            if idx + 1 < len(chunks):
                await asyncio.sleep(0.35)
        distilled_blocks.append(f"{header}\n" + "\n".join(sess_statements))
    return "\n".join(distilled_blocks)


def _offline_memory_analysis(
    *,
    case_id: str,
    witness_pseudonym: str,
    sessions: List[Dict[str, Any]],
    fallback_reason: str,
    external_materials_note: str = "",
    preserve_order: bool = False,
) -> Dict[str, Any]:
    """
    Deterministic cross-session provenance analyzer tracking descriptors, actions, entities,
    recollection changes, new/missing details, uncertainty signals, and neutral follow-up questions.
    Strictly grounded in verbatim segment quotes; never invents dates, speakers, or motives.
    """
    ordered_sessions = (
        list(sessions)
        if preserve_order
        else sorted(
            sessions,
            key=lambda x: (x.get("session_number", 0), x.get("interview_date", ""), x.get("interview_id", "")),
        )
    )
    compared_ids = [s["interview_id"] for s in ordered_sessions]

    if len(ordered_sessions) < 2:
        return {
            "provider": "RecallGuard Deterministic Provenance Engine",
            "fallback_reason": fallback_reason,
            "is_fallback": True,
            "external_ai_used": False,
            "case_id": case_id,
            "witness_pseudonym": witness_pseudonym,
            "compared_interview_ids": compared_ids,
            "summary": "Insufficient evidence: At least two interview sessions are required to compare recall evolution.",
            "details": [],
            "contradictions": [],
            "changes_detected": [],
            "new_recollections": [],
            "missing_details": [],
            "uncertainty_notes": [],
            "neutral_followup_questions": [],
            "limitations": "Upload or select two distinct interview sessions for comparison.",
        }

    details: List[MemoryDetailFindingAI] = []
    contradictions: List[ContradictionFindingAI] = []
    changes_detected: List[str] = []
    new_recollections: List[str] = []
    missing_details: List[str] = []
    uncertainty_notes: List[str] = []
    neutral_followups: List[str] = []

    evidence_ref_all = ", ".join(sorted({s.get("evidence_id") or s["interview_id"] for s in ordered_sessions}))

    # 1. Track Vehicle / Object Colour Mentions & Uncertainty (preserves classic colour-contamination trace)
    colour_occurrences: List[DetailOccurrenceAI] = []
    colour_introduced_by_interviewer: Optional[str] = None
    witness_initially_unknown = False
    unknown_quote_info: Optional[Dict[str, Any]] = None
    later_colour_quote_info: Optional[Dict[str, Any]] = None

    for sess in ordered_sessions:
        for seg in sess.get("segments", []):
            text = _seg_text(seg)
            if not text:
                continue
            low = text.lower()
            speaker = str(seg.get("speaker_label") or "Speaker Unassigned")
            is_int = _is_interviewer(speaker, text)
            found_colours = [c for c in COLOR_WORDS if re.search(rf"\b{c}\b", low)]
            mentions_unknown_colour = (
                ("colour" in low or "color" in low)
                and any(u in low for u in ("couldn't", "could not", "unknown", "not sure", "unsure", "didn't see", "dark"))
            )
            ts = _fmt_ts(float(seg.get("start_time", 0)), float(seg.get("end_time", 0)))

            if mentions_unknown_colour and not is_int:
                if sess.get("session_number", 1) == ordered_sessions[0].get("session_number", 1):
                    witness_initially_unknown = True
                    unknown_quote_info = {
                        "interview_id": sess["interview_id"],
                        "date": sess.get("interview_date", ""),
                        "ts": ts,
                        "quote": text,
                    }
                colour_occurrences.append(
                    DetailOccurrenceAI(
                        interview_id=sess["interview_id"],
                        session_number=sess.get("session_number", 1),
                        interview_date=sess.get("interview_date", ""),
                        timestamp=ts,
                        speaker_label=speaker,
                        transcript_quotation=text,
                        source_classification="Independently recalled information",
                        originated_from="witness_response",
                        wording_change_note="Witness stated colour could not be confidently identified.",
                    )
                )
            elif found_colours:
                c_word = found_colours[0]
                if is_int and colour_introduced_by_interviewer is None:
                    colour_introduced_by_interviewer = c_word
                    classification = "Interviewer-introduced information"
                    orig = "interviewer_question"
                    note = f"Descriptor '{c_word}' introduced in interviewer prompt."
                elif not is_int and colour_introduced_by_interviewer == c_word:
                    classification = "Interviewer-introduced information"
                    orig = "witness_response"
                    note = f"Witness subsequently referenced '{c_word}' after earlier interviewer prompt."
                    later_colour_quote_info = {
                        "interview_id": sess["interview_id"],
                        "date": sess.get("interview_date", ""),
                        "ts": ts,
                        "quote": text,
                    }
                elif not is_int:
                    classification = "Independently recalled information"
                    orig = "witness_response"
                    note = f"Witness stated descriptor '{c_word}'."
                else:
                    classification = "Interviewer-introduced information"
                    orig = "interviewer_question"
                    note = f"Interviewer referenced '{c_word}'."

                colour_occurrences.append(
                    DetailOccurrenceAI(
                        interview_id=sess["interview_id"],
                        session_number=sess.get("session_number", 1),
                        interview_date=sess.get("interview_date", ""),
                        timestamp=ts,
                        speaker_label=speaker,
                        transcript_quotation=text,
                        source_classification=classification,  # type: ignore[arg-type]
                        originated_from=orig,  # type: ignore[arg-type]
                        wording_change_note=note,
                    )
                )

    if colour_occurrences:
        first = colour_occurrences[0]
        contaminated = bool(colour_introduced_by_interviewer and later_colour_quote_info)
        details.append(
            MemoryDetailFindingAI(
                finding_id=f"DET-{uuid.uuid4().hex[:6].upper()}",
                detail_name="Vehicle / object colour",
                finding_category=(
                    "Potential memory contamination indicator"
                    if contaminated
                    else "Tracked descriptive detail"
                ),
                evidence_reference=evidence_ref_all,
                first_appearance_interview_id=first.interview_id,
                first_speaker=first.speaker_label,
                timestamp=first.timestamp,
                transcript_quotation=first.transcript_quotation,
                explanation=(
                    f"Colour descriptor '{colour_introduced_by_interviewer}' was introduced by an interviewer "
                    "and appeared in a subsequent witness account after initial uncertainty. This indicates "
                    "potential post-interview information influence, not witness dishonesty or coaching."
                    if contaminated
                    else "Tracked colour references across recorded interview sessions."
                ),
                contamination_indicator=contaminated,
                contamination_label=(
                    "Potential memory contamination indicator"
                    if contaminated
                    else "No interviewer-introduced colour shift detected"
                ),
                confidence_note="Deterministic cross-session lexical provenance trace.",
                limitations="Automated keyword tracking cannot capture unspoken visual cues or unrecorded interactions.",
                suggested_human_action="Verify colour independently via CCTV, physical evidence, or neutral corroboration.",
                occurrences=colour_occurrences,
            )
        )

    if witness_initially_unknown and unknown_quote_info and later_colour_quote_info:
        contradictions.append(
            ContradictionFindingAI(
                finding_id=f"CON-{uuid.uuid4().hex[:6].upper()}",
                topic="Shift in vehicle colour certainty",
                statement_a_interview_id=unknown_quote_info["interview_id"],
                statement_a_date=unknown_quote_info["date"],
                statement_a_timestamp=unknown_quote_info["ts"],
                statement_a_quote=unknown_quote_info["quote"],
                statement_b_interview_id=later_colour_quote_info["interview_id"],
                statement_b_date=later_colour_quote_info["date"],
                statement_b_timestamp=later_colour_quote_info["ts"],
                statement_b_quote=later_colour_quote_info["quote"],
                difference_explanation="Initial statement expressed inability to identify colour; later statement asserted a specific colour.",
                contextual_considerations="An intervening interviewer prompt mentioned the same colour; post-event information can increase subjective recall certainty without deception.",
                resolving_information_needed="Independent CCTV, street lighting records, or physical vehicle inspection.",
                confidence_note="Textual shift verified across verbatim segments.",
            )
        )
        changes_detected.append("Vehicle colour changed from unknown in initial session to specific colour in later session.")

    # 2. Track Time Anchors (e.g., 9:10 PM, 21:15)
    time_occurrences: List[DetailOccurrenceAI] = []
    for sess in ordered_sessions:
        for seg in sess.get("segments", []):
            text = _seg_text(seg)
            if re.search(r"\b\d{1,2}:\d{2}\s*(?:am|pm)?\b", text, re.IGNORECASE):
                speaker = str(seg.get("speaker_label") or "Speaker Unassigned")
                is_int = _is_interviewer(speaker, text)
                time_occurrences.append(
                    DetailOccurrenceAI(
                        interview_id=sess["interview_id"],
                        session_number=sess.get("session_number", 1),
                        interview_date=sess.get("interview_date", ""),
                        timestamp=_fmt_ts(float(seg.get("start_time", 0)), float(seg.get("end_time", 0))),
                        speaker_label=speaker,
                        transcript_quotation=text,
                        source_classification=(
                            "Interviewer-introduced information" if is_int else "Independently recalled information"
                        ),
                        originated_from="interviewer_question" if is_int else "witness_response",
                        wording_change_note="Time reference observed in segment.",
                    )
                )

    if time_occurrences:
        first_t = time_occurrences[0]
        details.append(
            MemoryDetailFindingAI(
                finding_id=f"DET-{uuid.uuid4().hex[:6].upper()}",
                detail_name="Reported incident / observation time",
                finding_category="Consistent independent detail" if first_t.originated_from == "witness_response" else "Tracked time reference",
                evidence_reference=evidence_ref_all,
                first_appearance_interview_id=first_t.interview_id,
                first_speaker=first_t.speaker_label,
                timestamp=first_t.timestamp,
                transcript_quotation=first_t.transcript_quotation,
                explanation="Tracks chronological time estimates across sessions to distinguish consistent recall from drift.",
                contamination_indicator=False,
                contamination_label="Consistent recall trace",
                confidence_note="Verbatim timestamp match across segments.",
                limitations="Human time estimates are approximate and require objective clock corroboration.",
                suggested_human_action="Cross-reference reported time against CCTV or call/gate/endpoint logs.",
                occurrences=time_occurrences,
            )
        )

    # 3. General Cross-Session Topic, External Influence, Uncertainty, New & Missing Details
    topic_map: Dict[str, List[Dict[str, Any]]] = {}
    session_topics: Dict[str, set[str]] = {s["interview_id"]: set() for s in ordered_sessions}

    for sess_idx, sess in enumerate(ordered_sessions):
        iv_id = sess["interview_id"]
        for seg in sess.get("segments", []):
            text = _seg_text(seg)
            if not text:
                continue
            speaker = str(seg.get("speaker_label") or "Speaker Unassigned")
            ts = _fmt_ts(float(seg.get("start_time", 0)), float(seg.get("end_time", 0)))
            is_int = _is_interviewer(speaker, text)
            has_neg = bool(NEGATION_RE.search(text))
            has_uncertainty = any(re.search(pat, text, re.IGNORECASE) for pat, _ in UNCERTAINTY_PATTERNS)

            # Collect uncertainty notes
            for pat, desc in UNCERTAINTY_PATTERNS:
                if re.search(pat, text, re.IGNORECASE):
                    uncertainty_notes.append(
                        f"Session {sess.get('session_number', sess_idx + 1)} ({ts}): {speaker} {desc} — \"{text}\""
                    )
                    break

            terms = _extract_topic_terms(text)
            for term in terms:
                topic_label = _normalize_topic_label(term)
                session_topics[iv_id].add(topic_label)
                topic_map.setdefault(topic_label, []).append(
                    {
                        "sess_idx": sess_idx,
                        "interview_id": iv_id,
                        "session_number": sess.get("session_number", sess_idx + 1),
                        "interview_date": sess.get("interview_date", ""),
                        "timestamp": ts,
                        "speaker_label": speaker,
                        "text": text,
                        "is_interviewer": is_int,
                        "has_negation": has_neg,
                        "has_uncertainty": has_uncertainty,
                    }
                )

    initial_iv = ordered_sessions[0]
    followup_iv = ordered_sessions[-1]
    initial_topics = session_topics[initial_iv["interview_id"]]
    followup_topics = session_topics[followup_iv["interview_id"]]

    ext_note_present = bool(external_materials_note.strip())

    for topic_label, entries in topic_map.items():
        # Deduplicate entries from identical interview+quote
        uniq_entries: List[Dict[str, Any]] = []
        seen_eq = set()
        for e in entries:
            key = (e["interview_id"], e["text"])
            if key not in seen_eq:
                seen_eq.add(key)
                uniq_entries.append(e)

        first_e = uniq_entries[0]
        in_initial = topic_label in initial_topics
        in_followup = topic_label in followup_topics
        neg_entries = [e for e in uniq_entries if e["has_negation"] and not e["is_interviewer"]]
        pos_entries = [e for e in uniq_entries if not e["has_negation"] and not e["is_interviewer"]]
        ext_cue_in_text = any(
            any(cue in e["text"].lower() for cue in ("shown", "timeline", "log", "photo", "cctv", "told me", "media"))
            for e in uniq_entries
        )
        interviewer_first = first_e["is_interviewer"]

        occurrences: List[DetailOccurrenceAI] = []
        for idx_e, e in enumerate(uniq_entries):
            if e["is_interviewer"]:
                cls = "Interviewer-introduced information" if idx_e == 0 else "Unclear origin"
                orig = "interviewer_question"
                note = "Topic referenced in interviewer prompt."
            elif interviewer_first:
                cls = "Interviewer-introduced information"
                orig = "witness_response"
                note = "Witness addressed topic after prior interviewer prompt."
            elif ext_cue_in_text or (not in_initial and in_followup and ext_note_present):
                cls = "Externally introduced information"
                orig = "external_material"
                note = "Appeared after reference to external material/timeline."
            elif neg_entries and pos_entries and not e["has_negation"] and e["sess_idx"] > 0:
                cls = "Contradictory information"
                orig = "witness_response"
                note = "Shifted from earlier denial/non-recall to tentative or affirmative recall."
            else:
                cls = "Independently recalled information"
                orig = "witness_response"
                note = "Reported by witness."

            occurrences.append(
                DetailOccurrenceAI(
                    interview_id=e["interview_id"],
                    session_number=e["session_number"],
                    interview_date=e["interview_date"],
                    timestamp=e["timestamp"],
                    speaker_label=e["speaker_label"],
                    transcript_quotation=e["text"],
                    source_classification=cls,  # type: ignore[arg-type]
                    originated_from=orig,  # type: ignore[arg-type]
                    wording_change_note=note,
                )
            )

        contaminated = bool(interviewer_first and any(not e["is_interviewer"] for e in uniq_entries)) or bool(
            (ext_cue_in_text or ext_note_present) and (not in_initial or bool(neg_entries and pos_entries))
        )
        has_shift = bool(neg_entries and pos_entries)

        if not in_initial and in_followup:
            new_recollections.append(f"{topic_label}: introduced in follow-up — \"{uniq_entries[-1]['text']}\"")
            neutral_followups.append(
                f"Without referencing external records, please describe in your own words how you remember '{topic_label.lower()}'."
            )
        elif in_initial and not in_followup:
            missing_details.append(f"{topic_label}: mentioned in initial session (\"{first_e['text']}\") but omitted in follow-up.")
            neutral_followups.append(
                f"Earlier you mentioned {topic_label.lower()}; is there anything further you recall or wish to clarify about that?"
            )

        if has_shift:
            a = neg_entries[0]
            b = pos_entries[-1]
            if a["interview_id"] != b["interview_id"] or a["text"] != b["text"]:
                contradictions.append(
                    ContradictionFindingAI(
                        finding_id=f"CON-{uuid.uuid4().hex[:6].upper()}",
                        topic=topic_label,
                        statement_a_interview_id=a["interview_id"],
                        statement_a_date=a["interview_date"],
                        statement_a_timestamp=a["timestamp"],
                        statement_a_quote=a["text"],
                        statement_b_interview_id=b["interview_id"],
                        statement_b_date=b["interview_date"],
                        statement_b_timestamp=b["timestamp"],
                        statement_b_quote=b["text"],
                        difference_explanation=(
                            f"Earlier account expressed non-recall or uncertainty regarding {topic_label.lower()}, "
                            "whereas the subsequent account introduced a tentative or affirmative recollection."
                        ),
                        contextual_considerations=(
                            "Changes in certainty across sessions can reflect memory retrieval cues, post-event exposure "
                            "(e.g., timelines or documents shown), or partial recall—not intentional deception."
                        ),
                        resolving_information_needed="Corroborate independently via system/endpoint logs, CCTV, or physical records.",
                        confidence_note="Deterministic cross-session statement shift verified against verbatim quotes.",
                    )
                )
                changes_detected.append(
                    f"{topic_label}: shifted from non-recall/uncertainty in {a['interview_id']} to new recall in {b['interview_id']}."
                )
                neutral_followups.append(
                    f"What specific details do you independently remember about {topic_label.lower()}, separate from anything shown afterwards?"
                )

        # Avoid duplicating vehicle colour / time if already tracked above
        if len(details) < 10:
            details.append(
                MemoryDetailFindingAI(
                    finding_id=f"DET-{uuid.uuid4().hex[:6].upper()}",
                    detail_name=topic_label,
                    finding_category=(
                        "Potential memory contamination indicator"
                        if contaminated
                        else ("Cross-session recall shift" if has_shift else "Tracked factual detail")
                    ),
                    evidence_reference=evidence_ref_all,
                    first_appearance_interview_id=first_e["interview_id"],
                    first_speaker=first_e["speaker_label"],
                    timestamp=first_e["timestamp"],
                    transcript_quotation=first_e["text"],
                    explanation=(
                        f"'{topic_label}' appeared with external/interviewer context or shifted across sessions; review provenance carefully."
                        if (contaminated or has_shift)
                        else f"Tracked '{topic_label}' across the selected interview sessions."
                    ),
                    contamination_indicator=contaminated,
                    contamination_label=(
                        "Potential external/interviewer influence indicator"
                        if contaminated
                        else ("Shift across sessions" if has_shift else "Consistent / unflagged detail")
                    ),
                    confidence_note="Deterministic cross-session lexical comparison.",
                    limitations="Automated rule comparison relies on lexical cues and requires human forensic review.",
                    suggested_human_action=f"Verify '{topic_label.lower()}' against independent objective records.",
                    occurrences=occurrences,
                )
            )

    if not neutral_followups:
        neutral_followups.append(
            "In your own words, walk through the sequence of events chronologically and indicate which details you recall clearly versus those you are unsure about."
        )

    # Deduplicate lists concisely
    def _dedup(seq: List[str]) -> List[str]:
        seen_s = set()
        res = []
        for item in seq:
            if item not in seen_s:
                seen_s.add(item)
                res.append(item)
        return res[:10]

    return {
        "provider": "RecallGuard Deterministic Provenance Engine",
        "fallback_reason": fallback_reason,
        "is_fallback": True,
        "external_ai_used": False,
        "case_id": case_id,
        "witness_pseudonym": witness_pseudonym,
        "compared_interview_ids": compared_ids,
        "summary": (
            f"Compared {len(ordered_sessions)} selected interview session(s) ({', '.join(compared_ids)}) for {witness_pseudonym}. "
            f"Tracked {len(details)} detail provenance chain(s), {len(contradictions)} discrepancy/shift(s), "
            f"and {len(_dedup(uncertainty_notes))} uncertainty cue(s)."
        ),
        "details": [d.model_dump() for d in details],
        "contradictions": [c.model_dump() for c in contradictions],
        "changes_detected": _dedup(changes_detected),
        "new_recollections": _dedup(new_recollections),
        "missing_details": _dedup(missing_details),
        "uncertainty_notes": _dedup(uncertainty_notes),
        "neutral_followup_questions": _dedup(neutral_followups),
        "limitations": (
            "Processed using RecallGuard's offline deterministic provenance engine. "
            "Investigators can manually adjust any source classification."
        ),
    }


async def analyse_memory_integrity(
    *,
    case_id: str,
    witness_pseudonym: str,
    sessions: List[Dict[str, Any]],
    external_materials_note: str = "",
    preserve_order: bool = False,
) -> Dict[str, Any]:
    """Compare selected interviews for detail provenance, contamination indicators, and contradictions."""
    ordered_sessions = (
        list(sessions)
        if preserve_order
        else sorted(
            sessions,
            key=lambda x: (x.get("session_number", 0), x.get("interview_date", ""), x.get("interview_id", "")),
        )
    )
    compared_ids = [s["interview_id"] for s in ordered_sessions]

    if len(ordered_sessions) < 2:
        return {
            "provider": "Insufficient Evidence",
            "fallback_reason": "At least two distinct interview sessions are required for comparison.",
            "is_fallback": True,
            "external_ai_used": False,
            "case_id": case_id,
            "witness_pseudonym": witness_pseudonym,
            "compared_interview_ids": compared_ids,
            "summary": "Insufficient evidence: At least two interviews are required for cross-session memory integrity comparison.",
            "details": [],
            "contradictions": [],
            "changes_detected": [],
            "new_recollections": [],
            "missing_details": [],
            "uncertainty_notes": [],
            "neutral_followup_questions": [],
            "limitations": "Upload or select two distinct interview sessions for this witness pseudonym.",
        }

    compact_transcripts = _format_sessions_compact(ordered_sessions)
    system_prompt = (
        "Forensic cognitive psychology specialist in RecallGuard. Compare ONLY the supplied sessions "
        "chronologically. Track factual details (actions, devices, files, locations, colours, times, counts), "
        "first appearance, speaker, interview_id, timestamp, verbatim quote, and origin. "
        "Populate changes_detected, new_recollections, missing_details, uncertainty_notes, and "
        "neutral_followup_questions (non-leading TED/open questions). Never conclude witness dishonesty or coaching."
    )

    try:
        transcript_block = compact_transcripts
        if len(transcript_block) > MAX_COMBINED_PROMPT_CHARS:
            transcript_block = await _distill_large_sessions(ordered_sessions)

        user_prompt = (
            f"Case: {case_id} | Witness: {witness_pseudonym} | Sessions: {','.join(compared_ids)}\n"
            f"External Materials: {external_materials_note or 'None documented'}\n"
            f"{transcript_block}"
        )
        parsed, model_name = await structured_chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=MemoryIntegrityAIOutput,
            schema_guide=MEMORY_SCHEMA_GUIDE,
            max_completion_tokens=2200,
        )
        dumped = parsed.model_dump()
        if not dumped.get("compared_interview_ids"):
            dumped["compared_interview_ids"] = compared_ids
        return {
            "provider": f"GroqCloud ({model_name})",
            "fallback_reason": None,
            "is_fallback": False,
            "external_ai_used": True,
            **dumped,
        }
    except AIUnavailableError as exc:
        return _offline_memory_analysis(
            case_id=case_id,
            witness_pseudonym=witness_pseudonym,
            sessions=ordered_sessions,
            fallback_reason=exc.message,
            external_materials_note=external_materials_note,
            preserve_order=True,
        )
