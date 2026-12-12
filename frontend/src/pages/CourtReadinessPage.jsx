import React, { useEffect, useState } from 'react';
import { BookOpen, CheckSquare, ExternalLink, Plus, Scale, ShieldAlert } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

const PERMANENT_DISCLAIMER =
  'This assessment is an investigative and documentation-support tool. It does not determine legal admissibility, authenticity, reliability or evidentiary weight. Final decisions rest with qualified legal professionals and the competent court.';

export default function CourtReadinessPage() {
  const { currentCaseId, currentCase, user } = useApp();
  const [assessments, setAssessments] = useState([]);
  const [legalRefs, setLegalRefs] = useState([]);
  const [interviews, setInterviews] = useState([]);
  const [evidence, setEvidence] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [form, setForm] = useState({
    interview_id: '',
    evidence_id: '',
    collector_name: '',
    collection_date: new Date().toISOString().slice(0, 10),
    recording_device: '',
    recording_operator: '',
    recording_circumstances: '',
    recording_source: '',
    procedure_documented: false,
    legal_reviewed_by: '',
    legal_review_notes: '',
  });
  const [showAddRef, setShowAddRef] = useState(false);
  const [newRef, setNewRef] = useState({
    source_title: '',
    article_or_section: '',
    category: 'Electronic evidence',
    explanation: '',
    source_url: '',
    verification_status: 'Verified source',
    last_verified_date: new Date().toISOString().slice(0, 10),
  });

  const loadAll = async () => {
    setLoading(true);
    try {
      const [refsRes] = await Promise.all([api.get('/legal-references')]);
      setLegalRefs(refsRes.data.legal_references || []);

      if (currentCaseId) {
        const [asRes, ivRes, evRes] = await Promise.all([
          api.get(`/court-readiness/case/${currentCaseId}`),
          api.get('/interviews', { params: { case_id: currentCaseId } }),
          api.get('/evidence', { params: { case_id: currentCaseId } }),
        ]);
        setAssessments(asRes.data.assessments || []);
        setInterviews(ivRes.data.interviews || []);
        setEvidence(evRes.data.evidence || []);
      } else {
        setAssessments([]);
        setInterviews([]);
        setEvidence([]);
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [currentCaseId]);

  const handleAssess = async (e) => {
    e.preventDefault();
    if (!currentCaseId) return;
    setError('');
    setSuccess('');
    try {
      const { data } = await api.post('/court-readiness/assess', {
        case_id: currentCaseId,
        ...form,
        interview_id: form.interview_id || null,
        evidence_id: form.evidence_id || null,
      });
      setAssessments((prev) => [data, ...prev]);
      setSuccess(`CourtReadiness assessment ${data.assessment_id} generated.`);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleAddLegalRef = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const { data } = await api.post('/legal-references', newRef);
      setLegalRefs((prev) => [...prev, data]);
      setShowAddRef(false);
      setSuccess('Legal reference added to configurable registry.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const latest = assessments[0] || null;
  const canManageRefs = user?.role === 'Administrator' || user?.role === 'Legal Reviewer';

  return (
    <div>
      <PageHeader
        title="CourtReadiness — Digital Evidence & Interview Compliance"
        description="Verify supporting forensic documentation, provenance records, and legal review requirements prior to legal submission."
        breadcrumb="CourtReadiness"
      />

      {/* Permanent Mandatory Disclaimer */}
      <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-400/40 bg-amber-950/25 p-3.5 text-xs text-amber-100">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <span>{PERMANENT_DISCLAIMER}</span>
      </div>

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      {/* Documentation Input Form */}
      <form onSubmit={handleAssess} className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#F5F3FF]">
          <CheckSquare className="h-4 w-4 text-amber-400" />
          <span>Run Documentation Compliance Checklist</span>
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <select
            value={form.evidence_id}
            onChange={(e) => setForm({ ...form, evidence_id: e.target.value })}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          >
            <option value="">Auto-select case evidence</option>
            {evidence.map((ev) => (
              <option key={ev.evidence_id} value={ev.evidence_id}>{ev.evidence_id} — {ev.original_filename}</option>
            ))}
          </select>
          <select
            value={form.interview_id}
            onChange={(e) => setForm({ ...form, interview_id: e.target.value })}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          >
            <option value="">Auto-select case interview</option>
            {interviews.map((iv) => (
              <option key={iv.interview_id} value={iv.interview_id}>S{iv.session_number}: {iv.title}</option>
            ))}
          </select>
          <input
            value={form.collector_name}
            onChange={(e) => setForm({ ...form, collector_name: e.target.value })}
            placeholder="Collector name / badge"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            type="date"
            value={form.collection_date}
            onChange={(e) => setForm({ ...form, collection_date: e.target.value })}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.recording_device}
            onChange={(e) => setForm({ ...form, recording_device: e.target.value })}
            placeholder="Recording device (model/serial)"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.recording_operator}
            onChange={(e) => setForm({ ...form, recording_operator: e.target.value })}
            placeholder="Recording operator"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.recording_circumstances}
            onChange={(e) => setForm({ ...form, recording_circumstances: e.target.value })}
            placeholder="Recording circumstances / room"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.recording_source}
            onChange={(e) => setForm({ ...form, recording_source: e.target.value })}
            placeholder="Original source / custody origin"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.legal_reviewed_by}
            onChange={(e) => setForm({ ...form, legal_reviewed_by: e.target.value })}
            placeholder="Legal reviewer sign-off (if reviewed)"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          />
          <input
            value={form.legal_review_notes}
            onChange={(e) => setForm({ ...form, legal_review_notes: e.target.value })}
            placeholder="Legal review notes"
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] md:col-span-2"
          />
          <label className="flex items-center gap-2 text-xs text-purple-200">
            <input
              type="checkbox"
              checked={form.procedure_documented}
              onChange={(e) => setForm({ ...form, procedure_documented: e.target.checked })}
              className="rounded border-purple-700 accent-amber-400"
            />
            <span>Interview procedure documented</span>
          </label>
        </div>
        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={!currentCaseId}
            className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
          >
            Generate Documentation Assessment
          </button>
        </div>
      </form>

      {loading ? (
        <LoadingState label="Loading CourtReadiness assessments..." />
      ) : latest ? (
        <div className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-purple-900/50 pb-3">
            <div>
              <div className="flex items-center gap-2">
                <Scale className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-[#F5F3FF]">
                  Latest Assessment: <span className="font-mono text-amber-300">{latest.assessment_id}</span>
                </h3>
              </div>
              <p className="mt-1 text-xs text-purple-200/75">{latest.completion_explanation}</p>
            </div>
            <div className="text-right">
              <div className="font-mono text-2xl font-bold text-amber-300">{latest.documentation_completion_pct}%</div>
              <div className="text-[10px] uppercase tracking-wider text-purple-300/70">Documentation Checklist</div>
            </div>
          </div>

          <div className="mb-4 space-y-2">
            {(latest.checks || []).map((chk, idx) => (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-purple-900/50 bg-[#191229]/60 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-semibold text-amber-300">{chk.category}</span> —{' '}
                  <span className="text-[#F5F3FF]">{chk.item}</span>
                  <div className="text-[11px] text-purple-200/70">{chk.notes}</div>
                </div>
                <StatusBadge status={chk.status} />
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
            <div className="rounded-lg border border-rose-500/25 bg-rose-950/15 p-3">
              <div className="mb-1 font-semibold text-rose-300">Missing Documentation & Integrity Concerns</div>
              {(latest.missing_documentation || []).map((m, i) => <div key={i}>• Missing: {m}</div>)}
              {(latest.potential_integrity_concerns || []).map((c, i) => <div key={i} className="mt-1 text-amber-200">• {c}</div>)}
            </div>
            <div className="rounded-lg border border-purple-500/30 bg-purple-950/20 p-3">
              <div className="mb-1 font-semibold text-amber-300">Recommended Next Steps</div>
              {(latest.recommended_next_steps || []).map((s, i) => <div key={i}>• {s}</div>)}
            </div>
          </div>
        </div>
      ) : null}

      {/* Pakistan Legal Framework Reference Section */}
      <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-purple-900/50 pb-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-[#F5F3FF]">
              <BookOpen className="h-4 w-4 text-amber-400" />
              <span>Pakistan Legal Framework Reference Registry (Configurable)</span>
            </h3>
            <p className="mt-0.5 text-xs text-purple-200/70">
              Distinguishes witness statements, CrPC s.161 police statements, s.164 recorded statements, court testimony, electronic evidence (Qanun-e-Shahadat Art. 164), and expert forensic evidence (Art. 59).
            </p>
          </div>
          {canManageRefs && (
            <button
              onClick={() => setShowAddRef((v) => !v)}
              className="flex items-center gap-1 rounded-lg border border-purple-700/70 px-3 py-1.5 text-xs text-purple-100 hover:border-amber-400/50"
            >
              <Plus className="h-3.5 w-3.5 text-amber-400" />
              <span>Add Legal Reference</span>
            </button>
          )}
        </div>

        {showAddRef && (
          <form onSubmit={handleAddLegalRef} className="mb-4 grid grid-cols-1 gap-2 rounded-lg border border-purple-800/70 bg-[#191229]/70 p-3 text-xs md:grid-cols-3">
            <input required placeholder="Source Title" value={newRef.source_title} onChange={(e) => setNewRef({ ...newRef, source_title: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF]" />
            <input required placeholder="Article / Section" value={newRef.article_or_section} onChange={(e) => setNewRef({ ...newRef, article_or_section: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF]" />
            <select value={newRef.category} onChange={(e) => setNewRef({ ...newRef, category: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF]">
              <option>Electronic evidence</option>
              <option>Witness statements</option>
              <option>Police investigation statements</option>
              <option>Recorded interviews</option>
              <option>Court testimony</option>
              <option>Expert forensic evidence</option>
            </select>
            <input placeholder="Verified Source URL" value={newRef.source_url} onChange={(e) => setNewRef({ ...newRef, source_url: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF]" />
            <select value={newRef.verification_status} onChange={(e) => setNewRef({ ...newRef, verification_status: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF]">
              <option value="Verified source">Verified source</option>
              <option value="Requires legal review">Requires legal review</option>
            </select>
            <input required placeholder="Short explanation" value={newRef.explanation} onChange={(e) => setNewRef({ ...newRef, explanation: e.target.value })} className="rounded border border-purple-800/70 bg-[#0D0916] px-2.5 py-1.5 text-[#F5F3FF] md:col-span-2" />
            <button type="submit" className="rounded bg-amber-500 px-3 py-1.5 font-semibold text-[#07050C] hover:bg-amber-400">Save Reference</button>
          </form>
        )}

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {legalRefs.map((ref) => (
            <div key={ref.ref_id} className="rounded-lg border border-purple-900/50 bg-[#191229]/55 p-3.5 text-xs">
              <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                <StatusBadge status={ref.category} tone="purple" />
                <StatusBadge
                  status={ref.verification_status}
                  tone={ref.verification_status === 'Verified source' ? 'green' : 'amber'}
                />
              </div>
              <div className="font-semibold text-[#F5F3FF]">{ref.source_title}</div>
              <div className="text-[11px] font-medium text-amber-300">{ref.article_or_section}</div>
              <p className="mt-1.5 text-purple-200/75">{ref.explanation}</p>
              <div className="mt-2 flex items-center justify-between text-[10px] text-purple-300/60">
                <span>Last verified: {ref.last_verified_date}</span>
                {ref.source_url && (
                  <a href={ref.source_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-amber-400 hover:underline">
                    <span>Source</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
