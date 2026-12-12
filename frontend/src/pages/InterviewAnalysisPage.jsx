import React, { useEffect, useState } from 'react';
import { MessageSquareQuote, Play, Plus, ShieldCheck } from 'lucide-react';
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

export default function InterviewAnalysisPage() {
  const { currentCaseId, currentCase, user } = useApp();
  const [interviews, setInterviews] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [analysis, setAnalysis] = useState(null);
  const [segments, setSegments] = useState([]);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [showNew, setShowNew] = useState(false);
  const [newIv, setNewIv] = useState({
    title: '',
    session_number: 1,
    interview_date: new Date().toISOString().slice(0, 10),
    interviewer_label: 'Interviewer-01',
    witness_pseudonym: 'Witness-A',
    raw_lines: 'Interviewer-01: Please describe what you observed.\nWitness-A: I saw a vehicle parked near the gate around 9:10 PM.',
  });

  useEffect(() => {
    if (user) {
      setNewIv((prev) => ({
        ...prev,
        interviewer_label: user.full_name?.trim() || user.username || prev.interviewer_label,
      }));
    }
  }, [user]);

  const loadInterviews = async () => {
    if (!currentCaseId) {
      setInterviews([]);
      setSelectedId('');
      return;
    }
    try {
      const { data } = await api.get('/interviews', { params: { case_id: currentCaseId } });
      const list = data.interviews || [];
      setInterviews(list);
      if (list.length > 0 && (!selectedId || !list.some((i) => i.interview_id === selectedId))) {
        setSelectedId(list[0].interview_id);
      } else if (list.length === 0) {
        setSelectedId('');
        setAnalysis(null);
        setSegments([]);
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const loadInterviewDetail = async (ivId) => {
    if (!ivId) return;
    setLoading(true);
    try {
      const [detRes, anRes] = await Promise.all([
        api.get(`/interviews/${ivId}`),
        api.get(`/interviews/${ivId}/analysis`),
      ]);
      setSegments(detRes.data.segments || []);
      setAnalysis(anRes.data.analysis || null);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInterviews();
  }, [currentCaseId]);

  useEffect(() => {
    if (selectedId) loadInterviewDetail(selectedId);
  }, [selectedId]);

  const handleAnalyse = async () => {
    if (!selectedId) return;
    setError('');
    setSuccess('');
    setStage(0);
    try {
      setStage(1);
      const { data } = await api.post(`/interviews/${selectedId}/analyse`);
      setAnalysis(data);
      setSuccess(`Interview analysis complete (${data.provider}).`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setStage(-1);
    }
  };

  const handleCreateInterview = async (e) => {
    e.preventDefault();
    if (!currentCaseId) return;
    setError('');
    const manual_segments = newIv.raw_lines
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line, idx) => {
        const colon = line.indexOf(':');
        const speaker_label = colon > 0 ? line.slice(0, colon).trim() : 'Speaker Unassigned';
        const text = colon > 0 ? line.slice(colon + 1).trim() : line;
        return { speaker_label, text, start_time: idx * 12, end_time: (idx + 1) * 12 };
      });
    try {
      const { data } = await api.post('/interviews', {
        case_id: currentCaseId,
        title: newIv.title,
        session_number: Number(newIv.session_number),
        interview_date: newIv.interview_date,
        interviewer_label: newIv.interviewer_label,
        witness_pseudonym: newIv.witness_pseudonym,
        manual_segments,
      });
      setShowNew(false);
      await loadInterviews();
      setSelectedId(data.interview_id);
      setSuccess(`Interview ${data.interview_id} added.`);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        title="Interview Questioning & Technique Analysis"
        description="Classify interviewer questions (open, closed, leading, suggestive, compound, assumptive) and evaluate PEACE, Cognitive Interview, TED, and 5W+H alignment."
        breadcrumb="Interview Analysis"
        actions={
          currentCaseId ? (
            <button
              onClick={() => setShowNew((v) => !v)}
              className="flex items-center gap-1.5 rounded-lg border border-purple-700/70 bg-[#191229] px-3.5 py-2 text-xs font-semibold text-[#F5F3FF] hover:border-amber-400/50"
            >
              <Plus className="h-3.5 w-3.5 text-amber-400" />
              <span>Add Manual Interview Transcript</span>
            </button>
          ) : null
        }
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={['Loading transcript segments', 'Running forensic questioning analysis', 'Validating findings & saving']}
        activeIndex={stage}
      />

      {showNew && (
        <form onSubmit={handleCreateInterview} className="mb-5 rounded-xl border border-amber-400/35 bg-[#120D1E] p-5">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Add Interview Session</h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <input
              required
              value={newIv.title}
              onChange={(e) => setNewIv({ ...newIv, title: e.target.value })}
              placeholder="Session title"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] md:col-span-2"
            />
            <input
              type="number"
              min={1}
              value={newIv.session_number}
              onChange={(e) => setNewIv({ ...newIv, session_number: e.target.value })}
              placeholder="Session #"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
            <input
              type="date"
              value={newIv.interview_date}
              onChange={(e) => setNewIv({ ...newIv, interview_date: e.target.value })}
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
            <input
              value={newIv.interviewer_label}
              onChange={(e) => setNewIv({ ...newIv, interviewer_label: e.target.value })}
              placeholder="Interviewer name"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
            <input
              value={newIv.witness_pseudonym}
              onChange={(e) => setNewIv({ ...newIv, witness_pseudonym: e.target.value })}
              placeholder="Witness-A"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
          </div>
          <textarea
            rows={4}
            value={newIv.raw_lines}
            onChange={(e) => setNewIv({ ...newIv, raw_lines: e.target.value })}
            placeholder="Format each line as Speaker: Utterance"
            className="mt-3 w-full rounded-lg border border-purple-800/70 bg-[#191229] p-3 font-mono text-xs text-[#F5F3FF]"
          />
          <div className="mt-3 flex justify-end gap-2">
            <button type="button" onClick={() => setShowNew(false)} className="rounded border border-purple-800/70 px-3 py-1.5 text-xs text-purple-200">
              Cancel
            </button>
            <button type="submit" className="rounded bg-amber-500 px-4 py-1.5 text-xs font-semibold text-[#07050C] hover:bg-amber-400">
              Save Interview
            </button>
          </div>
        </form>
      )}

      {/* Session Picker + Analyse Button */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="min-w-[260px] rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
        >
          {interviews.length === 0 ? (
            <option value="">No interviews in active case</option>
          ) : (
            interviews.map((iv) => (
              <option key={iv.interview_id} value={iv.interview_id}>
                Session {iv.session_number}: {iv.title} ({iv.interview_date})
              </option>
            ))
          )}
        </select>

        <button
          onClick={handleAnalyse}
          disabled={!selectedId || stage >= 0}
          className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          <span>Run Interview Question Analysis</span>
        </button>
      </div>

      {loading ? (
        <LoadingState label="Loading interview transcript and findings..." />
      ) : !selectedId ? (
        <EmptyState
          icon={MessageSquareQuote}
          title="No Interview Selected"
          description="Transcribe an audio recording, add a manual transcript above, or load the RG-2026-001 demo case."
        />
      ) : (
        <div className="space-y-5">
          {/* Forensic Guardrail Notice */}
          <div className="flex items-start gap-2.5 rounded-xl border border-purple-500/35 bg-purple-950/25 p-3.5 text-xs text-purple-100">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Forensic Principle:</strong> A question classified as leading or suggestive indicates a potential questioning vulnerability for human review — it does NOT automatically render the interview invalid or prove the witness unreliable.
            </span>
          </div>

          {analysis ? (
            <>
              <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
                <EngineStatusNotice
                  provider={analysis.provider}
                  isFallback={analysis.is_fallback}
                  fallbackReason={analysis.fallback_reason}
                />
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-[#F5F3FF]">Analysis Summary</h3>
                  <div className="flex gap-2">
                    {analysis.human_review_required && <StatusBadge status="Human Review Required" tone="amber" />}
                  </div>
                </div>
                <p className="text-xs leading-relaxed text-purple-100/90">{analysis.summary}</p>
                <p className="mt-2 text-[11px] text-purple-300/60">Limitations: {analysis.overall_limitations}</p>
              </div>

              {/* Classified Questions */}
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-[#F5F3FF]">
                  Question-by-Question Classification ({(analysis.questions || []).length})
                </h3>
                {(analysis.questions || []).map((q) => (
                  <div key={q.finding_id} className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <StatusBadge status={q.finding_category} />
                        <span className="font-mono text-xs text-amber-300">{q.timestamp}</span>
                        <span className="text-xs font-medium text-purple-200">{q.speaker_label}</span>
                      </div>
                      <span className="font-mono text-[11px] text-purple-300/60">{q.evidence_reference}</span>
                    </div>
                    <blockquote className="mb-2.5 rounded-lg border-l-2 border-amber-400 bg-[#07050C] px-3 py-2 text-xs italic text-[#F5F3FF]">
                      "{q.transcript_quotation}"
                    </blockquote>
                    <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
                      <div>
                        <div className="font-semibold text-purple-300/80">Classification Rationale</div>
                        <p className="mt-0.5 text-purple-100/90">{q.explanation}</p>
                      </div>
                      <div>
                        <div className="font-semibold text-amber-300/90">Possible Impact on Recall</div>
                        <p className="mt-0.5 text-purple-100/90">{q.possible_recall_impact}</p>
                      </div>
                      <div>
                        <div className="font-semibold text-emerald-300/90">Suggested Neutral Alternative</div>
                        <p className="mt-0.5 text-emerald-200/90">"{q.suggested_neutral_alternative}"</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Interview Frameworks (PEACE, Cognitive, TED, 5W+H) */}
              {(analysis.frameworks || []).length > 0 && (
                <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
                  <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">
                    Investigative Interviewing Framework Evaluation
                  </h3>
                  {analysis.frameworks.map((fw, idx) => (
                    <div key={idx} className="space-y-3 text-xs">
                      <div className="font-semibold text-amber-300">{fw.framework_name}</div>
                      <p className="text-purple-200/75">{fw.appropriateness_explanation}</p>
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
                        <div className="rounded-lg border border-emerald-500/25 bg-emerald-950/15 p-3">
                          <div className="mb-1 font-semibold text-emerald-300">Techniques Identified</div>
                          {(fw.techniques_identified || []).map((t, i) => <div key={i}>• {t}</div>)}
                        </div>
                        <div className="rounded-lg border border-amber-400/25 bg-amber-950/15 p-3">
                          <div className="mb-1 font-semibold text-amber-300">Appearing Missing</div>
                          {(fw.techniques_missing || []).map((t, i) => <div key={i}>• {t}</div>)}
                        </div>
                        <div className="rounded-lg border border-rose-500/25 bg-rose-950/15 p-3">
                          <div className="mb-1 font-semibold text-rose-300">Potential Concerns</div>
                          {(fw.potential_concerns || []).map((t, i) => <div key={i}>• {t}</div>)}
                        </div>
                        <div className="rounded-lg border border-purple-500/30 bg-purple-950/20 p-3">
                          <div className="mb-1 font-semibold text-purple-300">Recommendations</div>
                          {(fw.improvement_recommendations || []).map((t, i) => <div key={i}>• {t}</div>)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-6 text-center text-xs text-purple-200/75">
              {segments.length} transcript segment(s) loaded. Click <strong>Run Interview Question Analysis</strong> above to classify questions.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
