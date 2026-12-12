"""Case-specific forensic investigation strategy recommender (Groq + deterministic fallback)."""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List

from app.models.schemas import (
    InvestigationStrategyAIOutput,
    InvestigationStrategyRequest,
    StrategyRecommendationAI,
)
from app.services.ai.groq_client import AIUnavailableError, structured_chat_completion


CATEGORY_BLUEPRINTS: Dict[str, List[Dict[str, Any]]] = {
    "Robbery": [
        {
            "title": "CCTV & DVR/NVR Native Preservation",
            "relevance": "Secures objective visual timeline of approach, vehicle characteristics, and departure.",
            "gap": "Reliance on uncorroborated human recall under stress or low light.",
            "method": "Acquire native proprietary video exports with SHA-256 verification and clock-offset documentation.",
            "resources": ["Digital Forensic Examiner", "Hash/Write-block toolkit", "Preservation notice"],
            "priority": "High",
            "limitations": "IR night cameras may not preserve true paint colour; retention windows may be short.",
            "legal": "Preserve original container and metadata per Qanun-e-Shahadat Order Art. 164.",
        },
        {
            "title": "Non-Leading Witness Interview Sequencing (PEACE)",
            "relevance": "Prevents cross-witness and interviewer memory contamination.",
            "gap": "Missing independent accounts or potential contamination from suggestive follow-up.",
            "method": "Conduct separate free-recall interviews using TED prompts before any structured clarification.",
            "resources": ["Trained Interviewer", "Calibrated audio recorder", "Quiet interview space"],
            "priority": "High",
            "limitations": "Elapsed time since incident degrades peripheral recall accuracy.",
            "legal": "Record statement provenance distinctly under CrPC Section 161 / recording SOPs.",
        },
        {
            "title": "Vehicle & Physical Trace Corroboration",
            "relevance": "Independently tests vehicle descriptions rather than relying solely on testimony.",
            "gap": "Unconfirmed vehicle make, colour, or registration details.",
            "method": "Cross-check toll/ANPR logs, parking records, and physical scene traces.",
            "resources": ["Field Crime Scene Unit", "Traffic/ANPR liaison"],
            "priority": "Medium",
            "limitations": "ANPR coverage gaps on secondary roads.",
            "legal": "Document chain of custody for every physical or digital derivative.",
        },
    ],
    "Missing person": [
        {
            "title": "Last-Known-Location & Digital Timeline Reconstruction",
            "relevance": "Establishes verified chronological anchors around disappearance.",
            "gap": "Unverified last-seen time and movement trajectory.",
            "method": "Lawfully obtain carrier/device logs with proper authorization and correlate with transit CCTV.",
            "resources": ["Digital Forensics Analyst", "Legal authorization / court order"],
            "priority": "High",
            "limitations": "Requires lawful judicial or statutory process before accessing carrier data.",
            "legal": "Do not conduct unauthorized surveillance or unlawful database lookups.",
        },
        {
            "title": "Cognitive Interview Planning for Last-Contact Witnesses",
            "relevance": "Context-reinstatement aids recall of clothing, companions, and mood.",
            "gap": "Fragmentary early accounts from family or bystanders.",
            "method": "Apply Cognitive Interview context reinstatement without suggestive hypotheses.",
            "resources": ["Investigator trained in Cognitive Interviewing", "Audio recording kit"],
            "priority": "High",
            "limitations": "High emotional distress can affect chronological precision.",
            "legal": "Maintain clear separation between witness statements and investigative hypotheses.",
        },
    ],
    "Fraud": [
        {
            "title": "Original Financial & Transaction Record Preservation",
            "relevance": "Establishes verifiable audit trail of transfers, invoices, and communications.",
            "gap": "Screenshots or summaries lacking native bank/server provenance.",
            "method": "Preserve bank statements, email headers (.eml/.msg), and accounting logs with SHA-256 hashes.",
            "resources": ["Financial/Cyber Forensic Analyst", "Bank liaison via lawful request"],
            "priority": "High",
            "limitations": "Cross-border payment gateways may require formal mutual legal assistance.",
            "legal": "Authenticate electronic records under Qanun-e-Shahadat Order Art. 164.",
        },
        {
            "title": "Document & Interview Sequencing Strategy",
            "relevance": "Presents documentary anchors systematically without coaching witness memory.",
            "gap": "Unclarified discrepancies across multiple written representations.",
            "method": "Interview peripheral witnesses before primary subjects using neutral document-walkthrough prompts.",
            "resources": ["Lead Investigator", "Forensic Accountant"],
            "priority": "Medium",
            "limitations": "Complex commercial records require pre-interview indexing.",
            "legal": "Respect right against self-incrimination and statutory recording rules.",
        },
    ],
}


def _offline_strategy(
    *,
    req: InvestigationStrategyRequest,
    case_doc: Dict[str, Any],
    fallback_reason: str,
) -> Dict[str, Any]:
    category = req.case_type or case_doc.get("category", "Other")
    blueprints = CATEGORY_BLUEPRINTS.get(category, CATEGORY_BLUEPRINTS["Robbery"])

    known_facts = req.known_facts or [
        f"Case reference {case_doc.get('case_ref', req.case_id)} recorded under category '{category}'.",
        f"Available evidence count supplied: {len(req.available_evidence)}.",
    ]
    allegations = req.user_allegations or (
        [req.incident_description or case_doc.get("incident_description", "Incident reported by complainant/investigator.")]
    )
    missing_info = req.evidence_gaps or ["Independent physical/digital corroboration pending verification."]

    recs: List[StrategyRecommendationAI] = []
    for bp in blueprints:
        recs.append(
            StrategyRecommendationAI(
                finding_id=f"STR-{uuid.uuid4().hex[:6].upper()}",
                title=bp["title"],
                relevance=bp["relevance"],
                supporting_case_facts=known_facts[:3],
                evidence_gap_addressed=req.evidence_gaps[0] if req.evidence_gaps else bp["gap"],
                suggested_method=bp["method"],
                required_resources=bp["resources"],
                priority=bp["priority"],
                potential_limitations=bp["limitations"],
                legal_procedural_considerations=bp["legal"],
                epistemic_category="Suggested investigative leads",
            )
        )

    method_name = (
        "Cognitive Interview & PEACE Free-Recall"
        if req.interviewee_role.lower() in ("witness", "victim", "bystander")
        else "PEACE Structured Clarification Interview"
    )

    return {
        "provider": f"Offline Forensic Strategy Baseline (Fallback: {fallback_reason})",
        "is_fallback": True,
        "external_ai_used": False,
        "summary": (
            f"Generated {len(recs)} lawful investigative recommendations for '{category}' case. "
            "AI hypotheses and leads are strictly separated from confirmed case facts."
        ),
        "recommended_interview_method": method_name,
        "interview_method_rationale": (
            f"For interviewee role '{req.interviewee_role}', {method_name} maximizes uncontaminated "
            "free recall while avoiding suggestive or coercive questioning. Final choice rests with the investigator."
        ),
        "distinction_summary": {
            "Confirmed case facts": known_facts,
            "User-provided allegations": allegations,
            "AI-generated hypotheses": [
                "Corroborating digital/physical records may resolve subjective testimony uncertainties."
            ],
            "Missing information": missing_info,
            "Suggested investigative leads": [r.title for r in recs],
        },
        "recommendations": [r.model_dump() for r in recs],
        "limitations": (
            f"Generated via offline forensic strategy engine ({fallback_reason}). "
            "Recommendations are advisory only; operational and legal decisions remain with the lead investigator."
        ),
    }


STRATEGY_SCHEMA_GUIDE = (
    '{"summary":"str","recommended_interview_method":"str","interview_method_rationale":"str",'
    '"distinction_summary":{"Confirmed case facts":["str"],"User-provided allegations":["str"],'
    '"AI-generated hypotheses":["str"],"Missing information":["str"],"Suggested investigative leads":["str"]},'
    '"recommendations":[{"finding_id":"STR-1","title":"str","relevance":"str",'
    '"supporting_case_facts":["str"],"evidence_gap_addressed":"str","suggested_method":"str",'
    '"required_resources":["str"],"priority":"High|Medium|Low","potential_limitations":"str",'
    '"legal_procedural_considerations":"str","epistemic_category":"Confirmed case facts|'
    'User-provided allegations|AI-generated hypotheses|Missing information|Suggested investigative leads"}],'
    '"limitations":"str"}'
)


async def generate_investigation_strategy(
    *,
    req: InvestigationStrategyRequest,
    case_doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Generate structured, lawful investigation strategy using Groq or transparent fallback."""
    system_prompt = (
        "You are a senior digital forensics and investigative methodology advisor in RecallGuard. "
        "Analyse ONLY the supplied case facts, allegations, available evidence, and gaps. "
        "Strictly distinguish: Confirmed case facts, User-provided allegations, AI-generated hypotheses, "
        "Missing information, and Suggested investigative leads. "
        "Recommend an appropriate interviewing framework (PEACE, Cognitive Interview, Open-ended witness "
        "questioning, TED questions, or Structured clarification). "
        "NEVER recommend coercive interrogation, forced confessions, illegal surveillance, unauthorized "
        "database access, or evidence manipulation. Never present hypotheses as established facts."
    )
    user_prompt = json.dumps(
        {
            "case_id": req.case_id,
            "case_type": req.case_type or case_doc.get("category"),
            "incident_description": req.incident_description or case_doc.get("incident_description"),
            "available_evidence": req.available_evidence,
            "known_facts": req.known_facts,
            "user_allegations": req.user_allegations,
            "witness_statements": req.witness_statements,
            "evidence_gaps": req.evidence_gaps,
            "investigation_progress": req.investigation_progress,
            "interviewee_role": req.interviewee_role,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )

    try:
        parsed, model_name = await structured_chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=InvestigationStrategyAIOutput,
            schema_guide=STRATEGY_SCHEMA_GUIDE,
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
        offline = _offline_strategy(req=req, case_doc=case_doc, fallback_reason=exc.message)
        offline["provider"] = "Offline Forensic Strategy Baseline"
        offline["fallback_reason"] = exc.message
        return offline
