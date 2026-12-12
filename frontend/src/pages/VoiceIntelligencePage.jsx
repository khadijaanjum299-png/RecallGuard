import React, { useEffect, useState } from 'react';
import { GitCompare, ShieldAlert, Users, Waves } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

const SPEAKER_COLORS = {
  'Speaker 1': 'bg-purple-500/20 border-purple-500/50 text-purple-200',
  'Speaker 2': 'bg-amber-500/20 border-amber-400/50 text-amber-200',
  'Speaker 3': 'bg-emerald-500/20 border-emerald-500/50 text-emerald-200',
  'Speaker Uncertain': 'bg-rose-500/20 border-rose-500/50 text-rose-200',
};

export default function VoiceIntelligencePage() {
  const { currentCaseId, currentCase } = useApp();
  const [audioEvidence, setAudioEvidence] = useState([]);
  const [diarizations, setDiarizations] = useState([]);
  const [selectedAudioId, setSelectedAudioId] = useState('');
  const [compareA, setCompareA] = useState('');
  const [compareB, setCompareB] = useState('');
  const [comparison, setComparison] = useState(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadVoiceData = async () => {
    if (!currentCaseId) return;
    setLoading(true);
    try {
      const { data } = await api.get(`/voice/${currentCaseId}/segments`);
      const audios = data.audio_evidence || [];
      setAudioEvidence(audios);
      setDiarizations(data.diarizations || []);
      if (audios.length > 0) {
        setSelectedAudioId((old) => old || audios[0].evidence_id);
        setCompareA((old) => old || audios[0].evidence_id);
        setCompareB((old) => old || (audios[1]?.evidence_id || audios[0].evidence_id));
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadVoiceData();
    setComparison(null);
  }, [currentCaseId]);

  const handleDiarize = async () => {
    if (!selectedAudioId) return;
    setRunning(true);
    setError('');
    setSuccess('');
    try {
      const { data } = await api.post(`/audio/${selectedAudioId}/diarize`);
      setSuccess(`Speaker diarization complete (${data.method}).`);
      await loadVoiceData();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  const handleCompare = async () => {
    if (!compareA || !compareB) return;
    setRunning(true);
    setError('');
    try {
      const { data } = await api.post('/voice/compare', {
        case_id: currentCaseId,
        evidence_id_a: compareA,
        evidence_id_b: compareB,
      });
      setComparison(data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Voice Intelligence & Speaker Diarization"
        description="Separate speaker turns acoustically, visualize speaker timelines, and run preliminary technical comparisons between recordings."
        breadcrumb="Voice Intelligence"
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      {/* Mandatory Voice Identity Limitation Banner */}
      <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-400/40 bg-amber-950/25 p-3.5 text-xs text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <div>
          <strong>Voice Identity & Biometric Safeguards:</strong> RecallGuard CANNOT identify an unknown individual by voice, retrieve NADRA/CNIC/address/family records, or infer deception, honesty, personality, or ethnicity from voice. All acoustic comparisons are preliminary technical support only.
        </div>
      </div>

      {/* Diarization Controls */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
        <div className="flex items-center gap-3">
          <Users className="h-4 w-4 text-amber-400" />
          <select
            value={selectedAudioId}
            onChange={(e) => setSelectedAudioId(e.target.value)}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          >
            {audioEvidence.length === 0 ? (
              <option value="">No audio recordings in current case</option>
            ) : (
              audioEvidence.map((a) => (
                <option key={a.evidence_id} value={a.evidence_id}>
                  {a.evidence_id} — {a.original_filename}
                </option>
              ))
            )}
          </select>
        </div>

        <button
          onClick={handleDiarize}
          disabled={!selectedAudioId || running}
          className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
        >
          {running ? 'Running Diarization...' : 'Run Speaker Diarization'}
        </button>
      </div>

      {loading ? (
        <LoadingState label="Loading speaker segments..." />
      ) : diarizations.length === 0 && audioEvidence.length === 0 ? (
        <EmptyState
          icon={Waves}
          title="No Audio Recordings Available"
          description="Upload an MP3, WAV, M4A, or MP4 interview recording in the Evidence Vault or Audio Intelligence module."
        />
      ) : (
        <div className="space-y-5">
          {diarizations.map((d) => (
            <div key={d.diarization_id} className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-purple-900/50 pb-2.5">
                <div>
                  <span className="font-mono text-xs text-amber-300">{d.evidence_id}</span>
                  <span className="ml-2 text-xs font-semibold text-[#F5F3FF]">{d.method}</span>
                </div>
                <StatusBadge status={`${(d.segments || []).length} segments`} />
              </div>

              <p className="mb-3 text-[11px] text-purple-200/70">{d.disclaimer}</p>

              {/* Speaker Timeline Bar */}
              {(d.segments || []).length > 0 && (
                <div className="mb-4 flex flex-wrap gap-1.5 rounded-lg border border-purple-900/50 bg-[#07050C] p-3">
                  {d.segments.map((seg) => (
                    <div
                      key={seg.segment_id}
                      style={{ minWidth: `${Math.max(70, Math.min(220, seg.duration * 25))}px` }}
                      className={`rounded border px-2 py-1 text-[11px] ${
                        SPEAKER_COLORS[seg.speaker_label] || 'border-purple-800 bg-[#191229] text-purple-100'
                      }`}
                    >
                      <div className="font-semibold">{seg.speaker_label}</div>
                      <div className="font-mono text-[10px] opacity-80">
                        {seg.start_time}s–{seg.end_time}s ({seg.duration}s)
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="max-h-64 space-y-2 overflow-y-auto">
                {(d.segments || []).map((seg) => (
                  <div key={seg.segment_id} className="flex items-start justify-between gap-3 rounded-lg border border-purple-900/50 bg-[#191229]/60 px-3 py-2 text-xs">
                    <div>
                      <span className="font-semibold text-amber-300">{seg.speaker_label}</span>
                      {seg.uncertain && <span className="ml-2 text-[10px] text-amber-400">(Uncertain separation)</span>}
                      {seg.transcript_excerpt && <p className="mt-0.5 text-purple-100">{seg.transcript_excerpt}</p>}
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-purple-300/60">
                      {seg.start_time}s - {seg.end_time}s
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}

          {/* Two-Recording Preliminary Comparison */}
          {audioEvidence.length >= 1 && (
            <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-[#F5F3FF]">
                <GitCompare className="h-4 w-4 text-amber-400" />
                <span>Preliminary Technical Audio Comparison</span>
              </h3>
              <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-3">
                <select
                  value={compareA}
                  onChange={(e) => setCompareA(e.target.value)}
                  className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
                >
                  {audioEvidence.map((a) => (
                    <option key={a.evidence_id} value={a.evidence_id}>Recording A: {a.original_filename}</option>
                  ))}
                </select>
                <select
                  value={compareB}
                  onChange={(e) => setCompareB(e.target.value)}
                  className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
                >
                  {audioEvidence.map((a) => (
                    <option key={a.evidence_id} value={a.evidence_id}>Recording B: {a.original_filename}</option>
                  ))}
                </select>
                <button
                  onClick={handleCompare}
                  disabled={running || !compareA || !compareB}
                  className="rounded-lg border border-amber-400/50 bg-purple-700/30 px-4 py-2 text-xs font-semibold text-amber-200 hover:bg-purple-700/45"
                >
                  Compare Technical Characteristics
                </button>
              </div>

              {comparison && (
                <div className="rounded-lg border border-purple-900/50 bg-[#07050C] p-4 text-xs">
                  <p className="mb-3 font-medium text-amber-300">{comparison.preliminary_analytical_notice}</p>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                    <div>
                      <div className="font-semibold text-purple-300">Recording A</div>
                      <div className="text-[#F5F3FF]">{comparison.recording_a.filename}</div>
                      <div className="text-purple-200/70">Duration: {comparison.recording_a.duration_seconds}s</div>
                      <div className="text-purple-200/70">Noise floor: {comparison.recording_a.metrics?.noise_floor_dbfs} dBFS</div>
                    </div>
                    <div>
                      <div className="font-semibold text-amber-300">Recording B</div>
                      <div className="text-[#F5F3FF]">{comparison.recording_b.filename}</div>
                      <div className="text-purple-200/70">Duration: {comparison.recording_b.duration_seconds}s</div>
                      <div className="text-purple-200/70">Noise floor: {comparison.recording_b.metrics?.noise_floor_dbfs} dBFS</div>
                    </div>
                    <div>
                      <div className="font-semibold text-[#F5F3FF]">Technical Comparison</div>
                      <div className="text-purple-100">Duration Δ: {comparison.technical_comparison.duration_difference_sec}s</div>
                      <div className="text-purple-100">Noise Floor Δ: {comparison.technical_comparison.noise_floor_difference_db} dB</div>
                      <div className="text-purple-100">MFCC Cosine Similarity: {comparison.technical_comparison.mfcc_spectral_similarity ?? 'N/A'}</div>
                      <div className="mt-1 text-purple-200/70">{comparison.technical_comparison.recording_conditions_note}</div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
