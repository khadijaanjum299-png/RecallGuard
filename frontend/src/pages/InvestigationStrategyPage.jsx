import React, { useEffect, useState } from 'react';
import { Compass, Play, ShieldCheck } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  EmptyState,
  EngineStatusNotice,
  ErrorBanner,
  LoadingState,
  PageHeader,
  ProgressStages,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

export default function InvestigationStrategyPage() {
  const { currentCaseId, currentCase } = useApp();
  const [strategies, setStrategies] = useState([]);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [form, setForm] = useState({
    known_facts: '',
    user_allegations: '',
    available_evidence: '',
    witness_statements: '',
    evidence_gaps: '',
    investigation_progress: 'Initial witness accounts collected; physical/digital corroboration pending.',
    interviewee_role: 'Witness',
  });

  const loadStrategies = async () => {
    if (!currentCaseId) {
      setStrategies([]);
      return;
    }
    setLoading(true);
    try {
      const { data } = await api.get(`/investigation/${currentCaseId}/recommendations`);
      setStrategies(data.recommendations || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStrategies();
  }, [currentCaseId]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!currentCaseId) return;
    setError('');
    setSuccess('');
    setStage(0);
    const splitLines = (txt) => txt.split('\n').map((s) => s.trim()).filter(Boolean);
    try {
      setStage(1);
      const { data } = await api.post('/investigation/recommend', {
        case_id: currentCaseId,
        case_type: currentCase?.category,
        incident_description: currentCase?.incident_description,
        known_facts: splitLines(form.known_facts),
        user_allegations: splitLines(form.user_allegations),
        available_evidence: splitLines(form.available_evidence),
        witness_statements: splitLines(form.witness_statements),
        evidence_gaps: splitLines(form.evidence_gaps),
        investigation_progress: form.investigation_progress,
        interviewee_role: form.interviewee_role,
      });
      setStrategies((prev) => [data, ...prev]);
      setSuccess(`Investigation strategy generated (${data.provider}).`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setStage(-1);
    }
  };

  const latest = strategies[0] || null;

  return (
    <div>
      <PageHeader
        title="Investigation Strategy Recommender"
        description="Lawful, evidence-gap-driven investigative recommendations separating confirmed facts, allegations, hypotheses, and leads."
        breadcrumb="Investigation Strategy"
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={['Reviewing case facts & gaps', 'Generating lawful strategy', 'Saving recommendations']}
        activeIndex={stage}
      />

      <form onSubmit={handleGenerate} className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#F5F3FF]">Case Facts, Evidence Gaps & Interview Planning</h2>
          <span className="text-[11px] text-purple-300/70">One item per line</span>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-purple-200">Confirmed Case Facts</label>
            <textarea
              rows={2}
              value={form.known_facts}
              onChange={(e) => setForm({ ...form, known_facts: e.target.value })}
              placeholder="e.g. Courier route log shows stop at 21:14"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] p-2.5 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">User-Provided Allegations</label>
            <textarea
              rows={2}
              value={form.user_allegations}
              onChange={(e) => setForm({ ...form, user_allegations: e.target.value })}
              placeholder="e.g. Complainant reported suspicious vehicle near loading bay"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] p-2.5 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Available Evidence</label>
            <textarea
              rows={2}
              value={form.available_evidence}
              onChange={(e) => setForm({ ...form, available_evidence: e.target.value })}
              placeholder="e.g. Witness W-101 interview transcripts"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] p-2.5 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Identified Evidence Gaps</label>
            <textarea
              rows={2}
              value={form.evidence_gaps}
              onChange={(e) => setForm({ ...form, evidence_gaps: e.target.value })}
              placeholder="e.g. Loading bay CCTV not yet acquired; vehicle colour uncorroborated"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] p-2.5 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Investigation Progress</label>
            <input
              value={form.investigation_progress}
              onChange={(e) => setForm({ ...form, investigation_progress: e.target.value })}
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Planned Interviewee Role</label>
            <select
              value={form.interviewee_role}
              onChange={(e) => setForm({ ...form, interviewee_role: e.target.value })}
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            >
              <option value="Witness">Witness</option>
              <option value="Complainant / Victim">Complainant / Victim</option>
              <option value="First Responder / Guard">First Responder / Guard</option>
              <option value="Person of Interest (Non-Coercive Clarification)">Person of Interest (Non-Coercive Clarification)</option>
            </select>
          </div>
        </div>
        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={!currentCaseId || stage >= 0}
            className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>Generate Investigation Strategy</span>
          </button>
        </div>
      </form>

      {loading ? (
        <LoadingState label="Loading investigation recommendations..." />
      ) : !latest ? (
        <EmptyState
          icon={Compass}
          title="No Strategy Recommendations Yet"
          description="Submit case facts and evidence gaps above to generate structured, lawful investigative leads."
        />
      ) : (
        <div className="space-y-5">
          {/* Epistemic Distinction Matrix */}
          <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
            <EngineStatusNotice
              provider={latest.provider}
              isFallback={latest.is_fallback}
              fallbackReason={latest.fallback_reason}
            />
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#F5F3FF]">Epistemic Separation & Recommended Interview Method</h3>
            </div>
            <p className="mb-3 text-xs text-purple-100/90">{latest.summary}</p>
            <div className="mb-4 rounded-lg border border-amber-400/35 bg-purple-950/35 p-3 text-xs">
              <div className="font-semibold text-amber-300">
                Recommended Interviewing Approach: {latest.recommended_interview_method}
              </div>
              <p className="mt-1 text-purple-100/90">{latest.interview_method_rationale}</p>
            </div>
            <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-5">
              {Object.entries(latest.distinction_summary || {}).map(([bucket, items]) => (
                <div key={bucket} className="rounded-lg border border-purple-900/50 bg-[#191229]/70 p-3">
                  <div className="mb-1.5 font-semibold text-amber-300">{bucket}</div>
                  {(items || []).map((item, i) => (
                    <div key={i} className="mb-1 text-[11px] text-purple-100/90">• {item}</div>
                  ))}
                </div>
              ))}
            </div>
          </div>

          {/* Recommendations List */}
          <div className="space-y-3">
            {(latest.recommendations || []).map((rec) => (
              <div key={rec.finding_id} className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4 text-xs">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-[#F5F3FF]">{rec.title}</span>
                    <StatusBadge
                      status={`Priority: ${rec.priority}`}
                      tone={rec.priority === 'High' ? 'amber' : 'purple'}
                    />
                    <StatusBadge status={rec.epistemic_category} />
                  </div>
                  <span className="font-mono text-[11px] text-purple-300/60">{rec.finding_id}</span>
                </div>
                <p className="mb-2 text-purple-100/90">{rec.relevance}</p>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <span className="font-semibold text-purple-300/80">Suggested Method:</span>
                    <p className="mt-0.5 text-[#F5F3FF]">{rec.suggested_method}</p>
                    <div className="mt-1 text-[11px] text-purple-200/70">
                      Gap Addressed: {rec.evidence_gap_addressed}
                    </div>
                  </div>
                  <div>
                    <span className="font-semibold text-purple-300/80">Required Resources:</span>
                    <div className="mt-0.5 text-purple-100/90">{(rec.required_resources || []).join(', ')}</div>
                    <div className="mt-1 text-[11px] text-amber-300/90">Limitations: {rec.potential_limitations}</div>
                  </div>
                  <div>
                    <span className="font-semibold text-emerald-300/90">Legal & Procedural Considerations:</span>
                    <p className="mt-0.5 text-purple-100/90">{rec.legal_procedural_considerations}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center gap-2 text-[11px] text-purple-300/60">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <span>{latest.limitations}</span>
          </div>
        </div>
      )}
    </div>
  );
}
