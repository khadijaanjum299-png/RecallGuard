"""Pydantic schemas for RecallGuard API requests, responses, and AI structured outputs."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# -------------------- Auth & Users --------------------

UserRole = Literal["Administrator", "Investigator", "Forensic Analyst", "Legal Reviewer"]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: UserRole = "Investigator"
    badge_id: str = Field(default="LAB-EXT-01", max_length=40)
    lab_unit: str = Field(default="Digital Forensics & Testimony Unit", max_length=120)


class UserProfile(BaseModel):
    user_id: str
    username: str
    full_name: str
    role: UserRole
    badge_id: str
    lab_unit: str
    created_at: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfile


# -------------------- Cases --------------------

CaseCategory = Literal[
    "Robbery",
    "Missing person",
    "Assault",
    "Fraud",
    "Homicide",
    "Kidnapping",
    "Other",
]

CaseStatus = Literal["Open", "Active Investigation", "Pending Review", "Court Ready", "Archived"]


class CaseCreate(BaseModel):
    case_ref: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=200)
    category: CaseCategory = "Other"
    incident_description: str = Field(..., min_length=5, max_length=5000)
    incident_date: str = Field(..., min_length=4, max_length=64)
    location: str = Field(..., min_length=2, max_length=200)
    status: CaseStatus = "Active Investigation"
    assigned_investigator: str = Field(..., min_length=2, max_length=120)
    suspected_offences: List[str] = Field(default_factory=list)
    witness_pseudonyms: List[str] = Field(default_factory=list)
    investigation_notes: str = ""


class CaseUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    category: Optional[CaseCategory] = None
    incident_description: Optional[str] = None
    incident_date: Optional[str] = None
    location: Optional[str] = None
    status: Optional[CaseStatus] = None
    assigned_investigator: Optional[str] = None
    suspected_offences: Optional[List[str]] = None
    witness_pseudonyms: Optional[List[str]] = None
    investigation_notes: Optional[str] = None


# -------------------- Evidence --------------------

CustodyEventType = Literal[
    "Evidence collected",
    "Evidence uploaded",
    "Evidence accessed",
    "Evidence exported",
    "Evidence transferred",
    "Evidence examined",
    "Report generated",
]


class CustodyEventRequest(BaseModel):
    event_type: CustodyEventType
    location: str = Field(default="Digital Evidence Vault", max_length=200)
    notes: str = Field(default="", max_length=1000)


# -------------------- Audio & Transcripts --------------------

class TranscribeRequest(BaseModel):
    evidence_id: str
    interview_id: Optional[str] = None
    language: Optional[str] = Field(
        default="auto",
        description="ISO-639-1 code e.g. 'en', 'ur', 'pa', or 'auto' for Whisper detection.",
    )
    prompt: Optional[str] = Field(
        default=None,
        description="Optional transcription context hint (not a speaker script).",
    )


class TranscriptSegmentEdit(BaseModel):
    segment_id: str
    corrected_text: str
    uncertain_words: List[str] = Field(default_factory=list)
    annotation: str = ""
    evidence_refs: List[str] = Field(default_factory=list)
    speaker_label: Optional[str] = None


class TranscriptUpdateRequest(BaseModel):
    segments: List[TranscriptSegmentEdit]
    review_notes: str = ""
    mark_human_reviewed: bool = True


# -------------------- Interviews & Analysis --------------------

class InterviewCreate(BaseModel):
    case_id: str
    title: str = Field(..., min_length=2, max_length=200)
    session_number: int = Field(default=1, ge=1)
    interview_date: str
    location: str = "Interview Room A"
    interviewer_label: str = "Interviewer-01"
    witness_pseudonym: str = "Witness-A"
    interview_type: str = "Witness Interview"
    procedure_notes: str = ""
    evidence_id: Optional[str] = None
    transcript_id: Optional[str] = None
    manual_segments: Optional[List[Dict[str, Any]]] = None


QuestionCategory = Literal[
    "Open-ended question",
    "Closed question",
    "Leading question",
    "Suggestive question",
    "Multiple or compound question",
    "Repeated question",
    "Assumptive question",
    "Clarification question",
    "Follow-up question",
]


class ClassifiedQuestionAI(BaseModel):
    finding_id: str
    finding_category: QuestionCategory
    evidence_reference: str
    transcript_quotation: str
    timestamp: str
    speaker_label: str
    explanation: str
    possible_recall_impact: str
    suggested_neutral_alternative: str
    confidence_note: str
    limitations: str
    suggested_human_action: str


class FrameworkAssessmentAI(BaseModel):
    framework_name: str
    techniques_identified: List[str]
    techniques_missing: List[str]
    potential_concerns: List[str]
    improvement_recommendations: List[str]
    appropriateness_explanation: str


class InterviewAnalysisAIOutput(BaseModel):
    summary: str
    questions: List[ClassifiedQuestionAI]
    frameworks: List[FrameworkAssessmentAI]
    overall_limitations: str
    human_review_required: bool = True


# -------------------- Memory Integrity --------------------

ProvenanceClass = Literal[
    "Independently recalled information",
    "Interviewer-introduced information",
    "Externally introduced information",
    "Unclear origin",
    "Contradictory information",
]


class DetailOccurrenceAI(BaseModel):
    interview_id: str
    session_number: int
    interview_date: str
    timestamp: str
    speaker_label: str
    transcript_quotation: str
    source_classification: ProvenanceClass
    originated_from: Literal["witness_response", "interviewer_question", "external_material", "unclear"]
    wording_change_note: str = ""


class MemoryDetailFindingAI(BaseModel):
    finding_id: str
    detail_name: str
    finding_category: str
    evidence_reference: str
    first_appearance_interview_id: str
    first_speaker: str
    timestamp: str
    transcript_quotation: str
    explanation: str
    contamination_indicator: bool
    contamination_label: str
    confidence_note: str
    limitations: str
    suggested_human_action: str
    occurrences: List[DetailOccurrenceAI]


class ContradictionFindingAI(BaseModel):
    finding_id: str
    topic: str
    statement_a_interview_id: str
    statement_a_date: str
    statement_a_timestamp: str
    statement_a_quote: str
    statement_b_interview_id: str
    statement_b_date: str
    statement_b_timestamp: str
    statement_b_quote: str
    difference_explanation: str
    contextual_considerations: str
    resolving_information_needed: str
    confidence_note: str


class MemoryIntegrityAIOutput(BaseModel):
    case_id: str
    witness_pseudonym: str
    summary: str
    details: List[MemoryDetailFindingAI]
    contradictions: List[ContradictionFindingAI]
    limitations: str
    compared_interview_ids: List[str] = Field(default_factory=list)
    changes_detected: List[str] = Field(default_factory=list)
    new_recollections: List[str] = Field(default_factory=list)
    missing_details: List[str] = Field(default_factory=list)
    uncertainty_notes: List[str] = Field(default_factory=list)
    neutral_followup_questions: List[str] = Field(default_factory=list)


class MemoryAnalyseRequest(BaseModel):
    case_id: str
    witness_pseudonym: str = "Witness-A"
    interview_ids: Optional[List[str]] = None
    external_materials_note: str = ""


class MemoryClassificationCorrection(BaseModel):
    finding_id: str
    occurrence_index: int = Field(..., ge=0)
    new_classification: ProvenanceClass
    analyst_note: str = ""


# -------------------- Voice Intelligence --------------------

class VoiceCompareRequest(BaseModel):
    case_id: str
    evidence_id_a: str
    evidence_id_b: str


# -------------------- CourtReadiness --------------------

CheckStatus = Literal[
    "Verified",
    "Not verified",
    "Missing",
    "Requires human review",
    "Not applicable",
]


class CourtReadinessAssessRequest(BaseModel):
    case_id: str
    interview_id: Optional[str] = None
    evidence_id: Optional[str] = None
    collector_name: str = ""
    collection_date: str = ""
    recording_device: str = ""
    recording_operator: str = ""
    recording_circumstances: str = ""
    recording_source: str = ""
    procedure_documented: bool = False
    legal_reviewed_by: str = ""
    legal_review_notes: str = ""


class LegalReferenceCreate(BaseModel):
    source_title: str
    article_or_section: str
    category: Literal[
        "Witness statements",
        "Police investigation statements",
        "Recorded interviews",
        "Court testimony",
        "Electronic evidence",
        "Expert forensic evidence",
    ]
    explanation: str
    source_url: str = ""
    verification_status: Literal["Verified source", "Requires legal review"] = "Verified source"
    last_verified_date: str


# -------------------- Investigation Strategy --------------------

class InvestigationStrategyRequest(BaseModel):
    case_id: str
    case_type: Optional[str] = None
    incident_description: Optional[str] = None
    available_evidence: List[str] = Field(default_factory=list)
    known_facts: List[str] = Field(default_factory=list)
    user_allegations: List[str] = Field(default_factory=list)
    witness_statements: List[str] = Field(default_factory=list)
    evidence_gaps: List[str] = Field(default_factory=list)
    investigation_progress: str = ""
    interviewee_role: str = "Witness"


class StrategyRecommendationAI(BaseModel):
    finding_id: str
    title: str
    relevance: str
    supporting_case_facts: List[str]
    evidence_gap_addressed: str
    suggested_method: str
    required_resources: List[str]
    priority: Literal["High", "Medium", "Low"]
    potential_limitations: str
    legal_procedural_considerations: str
    epistemic_category: Literal[
        "Confirmed case facts",
        "User-provided allegations",
        "AI-generated hypotheses",
        "Missing information",
        "Suggested investigative leads",
    ]


class InvestigationStrategyAIOutput(BaseModel):
    summary: str
    recommended_interview_method: str
    interview_method_rationale: str
    distinction_summary: Dict[str, List[str]]
    recommendations: List[StrategyRecommendationAI]
    limitations: str


# -------------------- Reports & Settings --------------------

ReportType = Literal[
    "Interview Analysis Report",
    "Memory Integrity Report",
    "Voice Intelligence Report",
    "CourtReadiness Assessment",
    "Investigation Strategy Report",
    "Complete Case Forensic Report",
]


class ReportGenerateRequest(BaseModel):
    case_id: str
    report_type: ReportType
    interview_id: Optional[str] = None
    assessment_id: Optional[str] = None
    analyst_notes: str = ""
    human_review_status: Literal["Pending Human Review", "Reviewed by Analyst", "Legal Review Complete"] = "Pending Human Review"


class SettingsUpdateRequest(BaseModel):
    external_ai_enabled: Optional[bool] = None
    groq_chat_model: Optional[str] = None
    groq_stt_model: Optional[str] = None
    require_human_review_for_reports: Optional[bool] = None
    diarization_mode: Optional[Literal["auto", "pyannote", "energy_vad", "disabled"]] = None
