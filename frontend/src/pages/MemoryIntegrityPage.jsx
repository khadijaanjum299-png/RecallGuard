import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FilePlus2,
  GitBranch,
  HelpCircle,
  MessageSquarePlus,
  MinusCircle,
  Play,
  RefreshCw,
  Scale,
  Upload,
} from 'lucide-react';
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

const PROVENANCE_OPTIONS = [
  'Independently recalled information',
  'Interviewer-introduced information',
  'Externally introduced information',
  'Unclear origin',
  'Contradictory information',
];

export default function MemoryIntegrityPage() {
  const { currentCaseId, currentCase, notify } = useApp();
  const [witness, setWitness] = useState('Witness-A');
  const [extNote, setExtNote] = useState('');
  const [interviews, setInterviews] = useState([]);
  const [initialInterviewId, setInitialInterviewId] = useState('');
  const [followupInterviewId, setFollowupInterviewId] = useState('');
  const [uploadingRole, setUploadingRole] = useState('');
  const [timelineData, setTimelineData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadData = async () => {
    if (!currentCaseId) {
      setTimelineData(null);
      setInterviews([]);
      setInitialInterviewId('');
      setFollowupInterviewId('');
      return;
    }
    setLoading(true);
    try {
      const [tlRes, ivRes] = await Promise.all([
        api.get(`/memory/${currentCaseId}/timeline`),
        api.get('/interviews', { params: { case_id: currentCaseId } }),
      ]);
      const analysis = tlRes.data.analysis || null;
      const ivList = ivRes.data.interviews || [];
      setTimelineData(analysis);
      setInterviews(ivList);

      if (currentCase?.witness_pseudonyms?.length) {
        setWitness(currentCase.witness_pseudonyms[0]);
      } else if (analysis?.witness_pseudonym) {
        setWitness(analysis.witness_pseudonym);
      }

      const compared = analysis?.compared_interview_ids || [];
      if (compared.length === 2 && compared.every((id) => ivList.some((iv) => iv.interview_id === id))) {
        setInitialInterviewId(compared[0]);
        setFollowupInterviewId(compared[1]);
      } else if (ivList.length >= 2) {
        setInitialInterviewId((prev) => (prev && ivList.some((i) => i.interview_id === prev) ? prev : ivList[0].interview_id));
        setFollowupInterviewId((prev) =>
          prev && ivList.some((i) => i.interview_id === prev) && prev !== ivList[0].interview_id
            ? prev
            : ivList[1].interview_id
        );
      } else if (ivList.length === 1) {
        setInitialInterviewId(ivList[0].interview_id);
        setFollowupInterviewId('');
      } else {
        setInitialInterviewId('');
        setFollowupInterviewId('');
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [currentCaseId]);

  useEffect(() => {
    if (currentCase?.witness_pseudonyms?.length) {
      setWitness(currentCase.witness_pseudonyms[0]);
    }
  }, [currentCase?.case_id]);

  const handleUploadTxt = async (sessionRole, e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !currentCaseId) return;

    const cleanWitness = witness.trim() || 'Witness-A';
    setError('');
    setSuccess('');
    setUploadingRole(sessionRole);
    try {
      const fd = new FormData();
      fd.append('case_id', currentCaseId);
      fd.append('witness_pseudonym', cleanWitness);
      fd.append('session_role', sessionRole);
      fd.append('file', file);

      const { data } = await api.post('/interviews/upload-txt', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      const savedIv = data.interview;
      const ivRes = await api.get('/interviews', { params: { case_id: currentCaseId } });
      setInterviews(ivRes.data.interviews || []);

      if (sessionRole === 'initial') {
        setInitialInterviewId(savedIv.interview_id);
        setSuccess(`Initial Interview saved (${savedIv.interview_id} — ${file.name}, ${data.segments_count} segments) under ${cleanWitness}.`);
      } else {
        setFollowupInterviewId(savedIv.interview_id);
        setSuccess(`Follow-up Interview saved (${savedIv.interview_id} — ${file.name}, ${data.segments_count} segments) under ${cleanWitness}.`);
      }
      notify(`Saved ${sessionRole === 'initial' ? 'Initial' : 'Follow-up'} transcript (${savedIv.interview_id})`, 'success');
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to upload .txt interview transcript.'));
    } finally {
      setUploadingRole('');
    }
  };

  const handleAnalyseMemory = async () => {
    if (!currentCaseId) return;
    if (!initialInterviewId || !followupInterviewId) {
      setError('Upload or select both an Initial Interview and a Follow-up Interview before running comparison.');
      return;
    }
    if (initialInterviewId === followupInterviewId) {
      setError('Initial Interview and Follow-up Interview must be two distinct sessions.');
      return;
    }

    setError('');
    setSuccess('');
    setStage(0);
    try {
      setStage(1);
      const { data } = await api.post('/memory/analyse', {
        case_id: currentCaseId,
        witness_pseudonym: witness.trim() || 'Witness-A',
        interview_ids: [initialInterviewId, followupInterviewId],
        external_materials_note: extNote,
      });
      setTimelineData(data);
      setStage(2);
      setSuccess(
        data.is_fallback
          ? `Comparison complete for ${initialInterviewId} & ${followupInterviewId} (Deterministic Fallback).`
          : `Comparison complete for ${initialInterviewId} & ${followupInterviewId} (${data.provider}).`
      );
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setStage(-1);
    }
  };

  const handleOverride = async (findingId, occurrenceIndex, newClassification) => {
    try {
      const { data } = await api.put(`/memory/${currentCaseId}/findings/correct`, {
        finding_id: findingId,
        occurrence_index: occurrenceIndex,
        new_classification: newClassification,
        analyst_note: 'Manual provenance classification applied by investigator.',
      });
      setTimelineData(data);
      setSuccess('Source classification updated by analyst.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const selectedInitial = interviews.find((i) => i.interview_id === initialInterviewId);
  const selectedFollowup = interviews.find((i) => i.interview_id === followupInterviewId);
  const canCompare =
    Boolean(currentCaseId) &&
    Boolean(initialInterviewId) &&
    Boolean(followupInterviewId) &&
    initialInterviewId !== followupInterviewId &&
    stage < 0;

  return (
    <div>
      <PageHeader
        title="Memory Integrity & Cross-Interview Provenance"
        description="Upload or select an Initial and Follow-up interview for the same witness pseudonym to trace recollection changes, provenance, uncertainty, and neutral follow-up prompts."
        breadcrumb="Memory Integrity"
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={['Validating selected interview pair', 'Tracing detail provenance & shifts', 'Saving verified findings']}
        activeIndex={stage}
      />

      {/* Shared Witness Pseudonym & External Materials */}
      <div className="mb-4 grid grid-cols-1 gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E] p-4 md:grid-cols-3">
        <div>
          <label className="mb-1 block text-[11px] font-medium text-purple-200/80">
            Witness Pseudonym (applied to uploads & comparison)
          </label>
          <input
            value={witness}
            onChange={(e) => setWitness(e.target.value)}
            placeholder="e.g. Witness-A"
            className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
          />
        </div>
        <div className="md:col-span-2">
          <label className="mb-1 block text-[11px] font-medium text-purple-200/80">
            External Materials Shown to Witness (optional)
          </label>
          <input
            value={extNote}
            onChange={(e) => setExtNote(e.target.value)}
            placeholder="e.g. Event timeline, photo array, CCTV still, media report (leave blank if none)"
            className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
          />
        </div>
      </div>

      {/* Dual Initial & Follow-up Interview Upload / Selection Panel */}
      <div className="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Initial Interview Card */}
        <div className="rounded-xl border border-purple-800/60 bg-[#120D1E] p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-amber-400">Session A</span>
              <h3 className="text-sm font-semibold text-[#F5F3FF]">Initial Interview (.txt)</h3>
            </div>
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-amber-400/50 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25">
              <Upload className="h-3.5 w-3.5" />
              <span>{uploadingRole === 'initial' ? 'Uploading...' : 'Upload Initial .txt'}</span>
              <input
                type="file"
                accept=".txt"
                disabled={!currentCaseId || Boolean(uploadingRole)}
                onChange={(e) => handleUploadTxt('initial', e)}
                className="hidden"
              />
            </label>
          </div>

          <label className="mb-1 block text-[11px] text-purple-200/70">Select Saved Initial Interview</label>
          <select
            value={initialInterviewId}
            onChange={(e) => setInitialInterviewId(e.target.value)}
            aria-label="Initial interview selector"
            className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
          >
            <option value="">-- Choose Initial Interview --</option>
            {interviews.map((iv) => (
              <option key={iv.interview_id} value={iv.interview_id}>
                {iv.interview_id} — S{iv.session_number}: {iv.title} ({iv.witness_pseudonym})
              </option>
            ))}
          </select>

          {selectedInitial && (
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-purple-900/50 bg-[#0D0916] px-3 py-2 text-[11px] text-purple-200/80">
              <span>
                <strong className="font-mono text-amber-300">{selectedInitial.interview_id}</strong> • {selectedInitial.interview_date}
              </span>
              <StatusBadge status={selectedInitial.witness_pseudonym} tone="purple" />
            </div>
          )}
        </div>

        {/* Follow-up Interview Card */}
        <div className="rounded-xl border border-purple-800/60 bg-[#120D1E] p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-[10px] font-semibold uppercase tracking-wider text-purple-300">Session B</span>
              <h3 className="text-sm font-semibold text-[#F5F3FF]">Follow-up Interview (.txt)</h3>
            </div>
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-purple-500/50 bg-purple-600/20 px-3 py-1.5 text-xs font-semibold text-purple-100 hover:bg-purple-600/35">
              <Upload className="h-3.5 w-3.5" />
              <span>{uploadingRole === 'followup' ? 'Uploading...' : 'Upload Follow-up .txt'}</span>
              <input
                type="file"
                accept=".txt"
                disabled={!currentCaseId || Boolean(uploadingRole)}
                onChange={(e) => handleUploadTxt('followup', e)}
                className="hidden"
              />
            </label>
          </div>

          <label className="mb-1 block text-[11px] text-purple-200/70">Select Saved Follow-up Interview</label>
          <select
            value={followupInterviewId}
            onChange={(e) => setFollowupInterviewId(e.target.value)}
            aria-label="Follow-up interview selector"
            className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
          >
            <option value="">-- Choose Follow-up Interview --</option>
            {interviews.map((iv) => (
              <option key={iv.interview_id} value={iv.interview_id}>
                {iv.interview_id} — S{iv.session_number}: {iv.title} ({iv.witness_pseudonym})
              </option>
            ))}
          </select>

          {selectedFollowup && (
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-purple-900/50 bg-[#0D0916] px-3 py-2 text-[11px] text-purple-200/80">
              <span>
                <strong className="font-mono text-amber-300">{selectedFollowup.interview_id}</strong> • {selectedFollowup.interview_date}
              </span>
              <StatusBadge status={selectedFollowup.witness_pseudonym} tone="purple" />
            </div>
          )}
        </div>
      </div>

      {/* Run Exact Two-Interview Comparison Action Bar */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E] px-4 py-3">
        <div className="text-xs text-purple-200/80">
          {initialInterviewId && followupInterviewId ? (
            initialInterviewId === followupInterviewId ? (
              <span className="text-rose-300">Select two different interview sessions to compare.</span>
            ) : (
              <span>
                Ready to compare <strong className="font-mono text-amber-300">{initialInterviewId}</strong> vs{' '}
                <strong className="font-mono text-purple-300">{followupInterviewId}</strong> (only these two sessions will be analysed).
              </span>
            )
          ) : (
            <span>Upload or select both an Initial Interview and a Follow-up Interview above.</span>
          )}
        </div>
        <button
          onClick={handleAnalyseMemory}
          disabled={!canCompare}
          className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] transition hover:bg-amber-400 disabled:opacity-45"
        >
          <Play className="h-3.5 w-3.5" />
          <span>Compare Selected Interviews</span>
        </button>
      </div>

      {loading ? (
        <LoadingState label="Loading cross-interview provenance timeline..." />
      ) : !timelineData ? (
        <EmptyState
          icon={GitBranch}
          title="No Cross-Interview Memory Analysis Yet"
          description="Upload an Initial Interview .txt and a Follow-up Interview .txt above (or select two saved interviews), then click Compare Selected Interviews."
        />
      ) : (
        <div className="space-y-5">
          {/* Engine Status & Summary Banner */}
          <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
            <EngineStatusNotice
              provider={timelineData.provider}
              isFallback={timelineData.is_fallback}
              fallbackReason={timelineData.fallback_reason}
            />
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#F5F3FF]">
                Provenance Summary — {timelineData.witness_pseudonym}
              </h3>
              {(timelineData.compared_interview_ids || []).length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="text-purple-300/70">Compared:</span>
                  {timelineData.compared_interview_ids.map((id) => (
                    <span key={id} className="rounded border border-purple-700/60 bg-[#191229] px-2 py-0.5 font-mono text-amber-300">
                      {id}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <p className="text-xs leading-relaxed text-purple-100/90">{timelineData.summary}</p>
            <p className="mt-2 text-[11px] text-purple-300/60">
              Note: RecallGuard NEVER concludes that a witness lied or was coached. Post-event information effects can occur naturally without bad faith.
            </p>
          </div>

          {/* Structured Cross-Interview Comparison Matrix */}
          {((timelineData.changes_detected || []).length > 0 ||
            (timelineData.new_recollections || []).length > 0 ||
            (timelineData.missing_details || []).length > 0 ||
            (timelineData.uncertainty_notes || []).length > 0 ||
            (timelineData.neutral_followup_questions || []).length > 0) && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl border border-amber-400/30 bg-[#120D1E] p-4 text-xs">
                <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-amber-300">
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Changes Detected ({(timelineData.changes_detected || []).length})</span>
                </h4>
                {(timelineData.changes_detected || []).length === 0 ? (
                  <p className="text-purple-300/60">No major statement changes flagged.</p>
                ) : (
                  <ul className="space-y-1.5 text-purple-100/90">
                    {timelineData.changes_detected.map((item, i) => <li key={i}>• {item}</li>)}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-purple-500/35 bg-[#120D1E] p-4 text-xs">
                <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-purple-300">
                  <FilePlus2 className="h-3.5 w-3.5" />
                  <span>New Recollections ({(timelineData.new_recollections || []).length})</span>
                </h4>
                {(timelineData.new_recollections || []).length === 0 ? (
                  <p className="text-purple-300/60">No new follow-up-only recollections identified.</p>
                ) : (
                  <ul className="space-y-1.5 text-purple-100/90">
                    {timelineData.new_recollections.map((item, i) => <li key={i}>• {item}</li>)}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-purple-800/60 bg-[#120D1E] p-4 text-xs">
                <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-rose-300">
                  <MinusCircle className="h-3.5 w-3.5" />
                  <span>Missing / Omitted Details ({(timelineData.missing_details || []).length})</span>
                </h4>
                {(timelineData.missing_details || []).length === 0 ? (
                  <p className="text-purple-300/60">No omitted initial details flagged.</p>
                ) : (
                  <ul className="space-y-1.5 text-purple-100/90">
                    {timelineData.missing_details.map((item, i) => <li key={i}>• {item}</li>)}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-amber-400/25 bg-[#120D1E] p-4 text-xs md:col-span-1">
                <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-amber-200">
                  <HelpCircle className="h-3.5 w-3.5 text-amber-400" />
                  <span>Uncertainty Signals ({(timelineData.uncertainty_notes || []).length})</span>
                </h4>
                {(timelineData.uncertainty_notes || []).length === 0 ? (
                  <p className="text-purple-300/60">No explicit hedging or uncertainty phrases detected.</p>
                ) : (
                  <ul className="space-y-1.5 text-purple-100/90">
                    {timelineData.uncertainty_notes.map((item, i) => <li key={i}>• {item}</li>)}
                  </ul>
                )}
              </div>

              <div className="rounded-xl border border-emerald-500/30 bg-[#120D1E] p-4 text-xs md:col-span-2">
                <h4 className="mb-2 flex items-center gap-1.5 font-semibold text-emerald-300">
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                  <span>Suggested Neutral Follow-up Questions (Non-Leading / PEACE-Aligned)</span>
                </h4>
                {(timelineData.neutral_followup_questions || []).length === 0 ? (
                  <p className="text-purple-300/60">No follow-up prompts generated.</p>
                ) : (
                  <ul className="space-y-1.5 text-emerald-100/90">
                    {timelineData.neutral_followup_questions.map((q, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                        <span>"{q}"</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}

          {/* Detail Evolution Timelines */}
          <div className="space-y-4">
            <h3 className="text-sm font-semibold text-[#F5F3FF]">
              Detail Evolution Timelines ({(timelineData.details || []).length})
            </h3>
            {(timelineData.details || []).map((detail) => (
              <div
                key={detail.finding_id}
                className={`rounded-xl border p-5 ${
                  detail.contamination_indicator
                    ? 'border-rose-500/45 bg-[#120D1E]'
                    : 'border-purple-900/50 bg-[#120D1E]'
                }`}
              >
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-purple-900/50 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h4 className="text-sm font-semibold text-[#F5F3FF]">{detail.detail_name}</h4>
                      <StatusBadge
                        status={detail.contamination_label}
                        tone={detail.contamination_indicator ? 'red' : 'green'}
                      />
                    </div>
                    <div className="mt-1 text-xs text-purple-200/75">
                      First appearance: <span className="font-mono text-amber-300">{detail.first_appearance_interview_id}</span> by{' '}
                      <strong className="text-[#F5F3FF]">{detail.first_speaker}</strong> @ {detail.timestamp}
                    </div>
                  </div>
                  <span className="font-mono text-[11px] text-purple-300/60">{detail.evidence_reference}</span>
                </div>

                <p className="mb-4 text-xs text-purple-100/90">{detail.explanation}</p>

                {/* Step-by-Step Visual Evolution Timeline */}
                <div className="relative space-y-3 border-l-2 border-amber-400/50 pl-4">
                  {(detail.occurrences || []).map((occ, idx) => (
                    <div key={idx} className="rounded-lg border border-purple-900/60 bg-[#191229]/70 p-3 text-xs">
                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded border border-amber-400/30 bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-300">
                            Interview {occ.session_number}
                          </span>
                          <span className="text-purple-200/70">{occ.interview_date}</span>
                          <span className="font-mono text-purple-300/60">{occ.timestamp}</span>
                          <span className="font-medium text-[#F5F3FF]">{occ.speaker_label}</span>
                        </div>
                        <select
                          value={occ.source_classification}
                          onChange={(e) => handleOverride(detail.finding_id, idx, e.target.value)}
                          title="Manually adjust provenance classification"
                          className="rounded border border-purple-700/70 bg-[#0D0916] px-2 py-1 text-[11px] text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
                        >
                          {PROVENANCE_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>{opt}</option>
                          ))}
                        </select>
                      </div>
                      <blockquote className="italic text-[#F5F3FF]">"{occ.transcript_quotation}"</blockquote>
                      {occ.wording_change_note && (
                        <div className="mt-1 text-[11px] text-purple-200/70">{occ.wording_change_note}</div>
                      )}
                    </div>
                  ))}
                </div>

                <div className="mt-3 text-[11px] text-emerald-300/90">
                  Suggested Human Action: {detail.suggested_human_action}
                </div>
              </div>
            ))}
          </div>

          {/* Contradiction / Inconsistency Detection */}
          {(timelineData.contradictions || []).length > 0 && (
            <div className="rounded-xl border border-amber-400/35 bg-[#120D1E] p-5">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-amber-200">
                <AlertTriangle className="h-4 w-4 text-amber-400" />
                <span>Inconsistencies & Statement Discrepancies ({timelineData.contradictions.length})</span>
              </h3>
              <div className="space-y-3">
                {timelineData.contradictions.map((c) => (
                  <div key={c.finding_id} className="rounded-lg border border-purple-900/60 bg-[#191229]/70 p-4 text-xs">
                    <div className="mb-2 flex items-center gap-2 font-semibold text-[#F5F3FF]">
                      <Scale className="h-3.5 w-3.5 text-amber-400" />
                      <span>{c.topic}</span>
                    </div>
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div className="rounded border border-purple-900/60 bg-[#07050C] p-2.5">
                        <div className="mb-1 font-mono text-[11px] text-purple-300">
                          {c.statement_a_interview_id} ({c.statement_a_date} @ {c.statement_a_timestamp})
                        </div>
                        <p className="italic text-[#F5F3FF]">"{c.statement_a_quote}"</p>
                      </div>
                      <div className="rounded border border-amber-400/30 bg-[#07050C] p-2.5">
                        <div className="mb-1 font-mono text-[11px] text-amber-300">
                          {c.statement_b_interview_id} ({c.statement_b_date} @ {c.statement_b_timestamp})
                        </div>
                        <p className="italic text-[#F5F3FF]">"{c.statement_b_quote}"</p>
                      </div>
                    </div>
                    <p className="mt-2.5 text-purple-100/90"><strong>Difference:</strong> {c.difference_explanation}</p>
                    <p className="mt-1 text-purple-200/75"><strong>Context & Memory Factors:</strong> {c.contextual_considerations}</p>
                    <p className="mt-1 text-emerald-300/90"><strong>Resolving Evidence Needed:</strong> {c.resolving_information_needed}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
