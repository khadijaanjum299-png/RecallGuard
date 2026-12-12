import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  AudioLines,
  CheckCircle2,
  FileAudio,
  Pause,
  Play,
  Save,
  Upload,
} from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  ProgressStages,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

export default function AudioIntelligencePage() {
  const { currentCaseId, currentCase, token, notify } = useApp();
  const [audioItems, setAudioItems] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [workspace, setWorkspace] = useState(null);
  const [audioUrl, setAudioUrl] = useState('');
  const [language, setLanguage] = useState('auto');
  const [segmentsDraft, setSegmentsDraft] = useState([]);
  const [reviewNotes, setReviewNotes] = useState('');
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [pipelineStage, setPipelineStage] = useState(-1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const audioRef = useRef(null);

  const loadAudioList = async () => {
    try {
      const params = currentCaseId ? { case_id: currentCaseId } : {};
      const { data } = await api.get('/evidence', { params });
      const items = (data.evidence || []).filter(
        (e) =>
          String(e.mime_type || '').startsWith('audio/') ||
          String(e.mime_type || '').startsWith('video/mp4') ||
          String(e.evidence_type || '').toLowerCase().includes('transcript')
      );
      setAudioItems(items);
      if (items.length > 0 && (!selectedId || !items.some((i) => i.evidence_id === selectedId))) {
        setSelectedId(items[0].evidence_id);
      } else if (items.length === 0) {
        setSelectedId('');
        setWorkspace(null);
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const loadWorkspace = async (evId) => {
    if (!evId) return;
    setLoading(true);
    setError('');
    try {
      const { data } = await api.get(`/audio/${evId}`);
      setWorkspace(data);
      setSegmentsDraft(data.segments || []);
      setReviewNotes(data.transcript?.review_notes || '');
      if (String(data.evidence?.mime_type || '').startsWith('audio/') || String(data.evidence?.mime_type || '').startsWith('video/mp4')) {
        const res = await fetch(`/api/evidence/${evId}/file`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) {
          const blob = await res.blob();
          setAudioUrl((old) => {
            if (old) URL.revokeObjectURL(old);
            return URL.createObjectURL(blob);
          });
        }
      } else {
        setAudioUrl('');
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAudioList();
  }, [currentCaseId]);

  useEffect(() => {
    if (selectedId) loadWorkspace(selectedId);
  }, [selectedId]);

  const handleQuickUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !currentCaseId) return;
    setError('');
    setSuccess('');
    setPipelineStage(0);
    try {
      const fd = new FormData();
      fd.append('case_id', currentCaseId);
      fd.append('file', file);
      setPipelineStage(1);
      const { data } = await api.post('/evidence/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      await loadAudioList();
      setSelectedId(data.evidence_id);
      setSuccess(`Audio evidence ${data.evidence_id} preserved with SHA-256.`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setPipelineStage(-1);
    }
  };

  const handleTranscribe = async () => {
    if (!selectedId) return;
    setError('');
    setSuccess('');
    setPipelineStage(3);
    try {
      const { data } = await api.post('/audio/transcribe', {
        evidence_id: selectedId,
        language,
      });
      setPipelineStage(5);
      await loadWorkspace(selectedId);
      if (data.transcript?.is_fallback) {
        notify('Whisper API unavailable; offline manual fallback prepared.', 'info');
      } else {
        setSuccess(`Transcription completed via ${data.transcript?.source}. Review against original audio.`);
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setPipelineStage(-1);
    }
  };

  const handleQualityAnalysis = async () => {
    if (!selectedId) return;
    setError('');
    try {
      await api.post(`/audio/${selectedId}/quality-analysis`);
      await loadWorkspace(selectedId);
      setSuccess('Technical audio quality & waveform analysis updated.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleSaveTranscript = async () => {
    if (!selectedId) return;
    setError('');
    try {
      await api.put(`/audio/${selectedId}/transcript`, {
        segments: segmentsDraft.map((s) => ({
          segment_id: s.segment_id,
          corrected_text: s.corrected_text,
          uncertain_words: s.uncertain_words || [],
          annotation: s.annotation || '',
          evidence_refs: s.evidence_refs || [],
          speaker_label: s.speaker_label,
        })),
        review_notes: reviewNotes,
        mark_human_reviewed: true,
      });
      await loadWorkspace(selectedId);
      setSuccess('Working copy transcript saved. Original AI transcription remains untouched.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const jumpToTime = (sec) => {
    if (audioRef.current) {
      audioRef.current.currentTime = sec;
      audioRef.current.play().catch(() => {});
      setIsPlaying(true);
    }
  };

  const togglePlay = () => {
    if (!audioRef.current) return;
    if (audioRef.current.paused) {
      audioRef.current.play().catch(() => {});
      setIsPlaying(true);
    } else {
      audioRef.current.pause();
      setIsPlaying(false);
    }
  };

  const waveform = workspace?.quality_analysis?.waveform || [];
  const duration = workspace?.quality_analysis?.duration_seconds || workspace?.transcript?.duration || 0;

  return (
    <div>
      <PageHeader
        title="Audio Intelligence & Transcript Workbench"
        description="Synchronized waveform inspection, Groq Whisper Large V3 transcription, non-destructive transcript editing, and technical signal observations."
        breadcrumb="Audio Intelligence"
        actions={
          currentCaseId ? (
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400">
              <Upload className="h-3.5 w-3.5" />
              <span>Upload Audio Recording</span>
              <input type="file" accept=".mp3,.wav,.m4a,.mp4" onChange={handleQuickUpload} className="hidden" />
            </label>
          ) : null
        }
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={[
          'Uploading evidence',
          'Validating audio',
          'Calculating hash',
          'Transcribing audio (Whisper)',
          'Processing segments',
          'Saving findings',
        ]}
        activeIndex={pipelineStage}
      />

      {/* Audio Selection & Controls */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
          >
            {audioItems.length === 0 ? (
              <option value="">No audio or transcript items in current case</option>
            ) : (
              audioItems.map((it) => (
                <option key={it.evidence_id} value={it.evidence_id}>
                  {it.evidence_id} — {it.original_filename}
                </option>
              ))
            )}
          </select>

          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            className="rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            title="Whisper transcription language"
          >
            <option value="auto">Auto-detect (English / Urdu / Punjabi / Mixed)</option>
            <option value="en">English (en)</option>
            <option value="ur">Urdu (ur)</option>
            <option value="pa">Punjabi (pa)</option>
          </select>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleTranscribe}
            disabled={!selectedId}
            className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
          >
            <AudioLines className="h-3.5 w-3.5" />
            <span>Transcribe with Groq Whisper</span>
          </button>
          <button
            onClick={handleQualityAnalysis}
            disabled={!selectedId}
            className="flex items-center gap-1.5 rounded-lg border border-purple-700/70 bg-[#191229] px-3.5 py-2 text-xs font-semibold text-[#F5F3FF] hover:border-amber-400/50 disabled:opacity-50"
          >
            <Activity className="h-3.5 w-3.5 text-amber-400" />
            <span>Waveform & Quality Analysis</span>
          </button>
        </div>
      </div>

      {loading ? (
        <LoadingState label="Loading audio intelligence workspace..." />
      ) : !workspace ? (
        <EmptyState
          icon={FileAudio}
          title="No Audio Recording Selected"
          description="Upload an MP3, WAV, M4A, or MP4 file above or select an evidence item from the active case."
        />
      ) : (
        <div className="space-y-5">
          {/* Audio Metadata + Player + Waveform */}
          <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-purple-900/50 pb-3 text-xs">
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-mono font-semibold text-amber-300">{workspace.evidence.evidence_id}</span>
                <span className="font-medium text-[#F5F3FF]">{workspace.evidence.original_filename}</span>
                <StatusBadge status={workspace.evidence.status} />
                {duration > 0 && <span className="font-mono text-purple-200/70">Duration: {duration}s</span>}
                <span className="font-mono text-purple-200/70">Size: {(workspace.evidence.file_size / 1024).toFixed(1)} KB</span>
              </div>
              <span className="font-mono text-[11px] text-purple-300/60">
                SHA-256: {workspace.evidence.sha256.slice(0, 24)}...
              </span>
            </div>

            {audioUrl ? (
              <div>
                <audio
                  ref={audioRef}
                  src={audioUrl}
                  controls
                  onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  className="mb-4 w-full"
                />
                {/* Interactive Waveform Visualizer */}
                {waveform.length > 0 && (
                  <div className="rounded-lg border border-purple-900/60 bg-[#07050C] p-3">
                    <div className="mb-2 flex items-center justify-between text-[11px] text-purple-200/70">
                      <button
                        type="button"
                        onClick={togglePlay}
                        className="flex items-center gap-1 text-amber-400 hover:underline"
                      >
                        {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                        <span>Position: {currentTime.toFixed(1)}s / {duration}s</span>
                      </button>
                      <span>Click any waveform bar to seek</span>
                    </div>
                    <div className="flex h-16 items-end gap-[2px]">
                      {waveform.map((pt, idx) => {
                        const active = pt.time <= currentTime;
                        const hPct = Math.max(8, Math.min(100, pt.peak * 100));
                        return (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => jumpToTime(pt.time)}
                            title={`${pt.time}s`}
                            style={{ height: `${hPct}%` }}
                            className={`flex-1 rounded-t-xs transition-colors ${
                              active ? 'bg-amber-400' : 'bg-purple-800/70 hover:bg-purple-500'
                            }`}
                          />
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-purple-200/70">
                Synthetic text evidence or non-streamable format selected. Audio waveform playback requires an uploaded MP3/WAV/M4A/MP4 recording.
              </p>
            )}
          </div>

          {/* Technical Audio Quality Observations */}
          {workspace.quality_analysis && (
            <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
              <h3 className="mb-2 text-sm font-semibold text-[#F5F3FF]">Technical Audio Signal Observations</h3>
              <p className="mb-3 text-xs text-amber-300/90">{workspace.quality_analysis.forensic_note}</p>
              <div className="mb-3 grid grid-cols-2 gap-2.5 md:grid-cols-6">
                {Object.entries(workspace.quality_analysis.metrics || {}).map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-purple-900/50 bg-[#191229]/70 p-2.5">
                    <div className="text-[10px] uppercase text-purple-300/70">{k.replace(/_/g, ' ')}</div>
                    <div className="mt-1 font-mono text-sm font-semibold text-amber-300">{String(v)}</div>
                  </div>
                ))}
              </div>
              <ul className="space-y-1 text-xs text-purple-100/90">
                {(workspace.quality_analysis.observations || []).map((obs, i) => (
                  <li key={i}>• {obs}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Transcript Warning + Side-by-Side Original AI vs Working Copy Editor */}
          {workspace.transcript && (
            <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
              <div className="mb-3 flex items-start gap-2.5 rounded-lg border border-purple-600/40 bg-[#191229] p-3 text-xs text-purple-100">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <div>
                  <div className="font-semibold text-amber-200">
                    Source: {workspace.transcript.source} | Language: {workspace.transcript.language}
                  </div>
                  <p className="mt-0.5 text-purple-200/80">{workspace.transcript.warning}</p>
                </div>
              </div>

              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs">
                  {workspace.transcript.human_reviewed ? (
                    <span className="flex items-center gap-1 text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" /> Human Verified Working Copy
                    </span>
                  ) : (
                    <span className="text-amber-300">Pending Human Verification</span>
                  )}
                </div>
                <button
                  onClick={handleSaveTranscript}
                  className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>Save Working Copy & Mark Reviewed</span>
                </button>
              </div>

              <div className="space-y-3">
                {segmentsDraft.map((seg, idx) => {
                  const isActive = currentTime >= seg.start_time && currentTime <= seg.end_time && isPlaying;
                  return (
                    <div
                      key={seg.segment_id}
                      className={`grid grid-cols-1 gap-3 rounded-lg border p-3 lg:grid-cols-12 ${
                        isActive ? 'border-amber-400 bg-purple-950/40' : 'border-purple-900/50 bg-[#191229]/50'
                      }`}
                    >
                      <div className="lg:col-span-2">
                        <button
                          type="button"
                          onClick={() => jumpToTime(seg.start_time)}
                          className="font-mono text-xs font-semibold text-amber-300 hover:underline"
                        >
                          [{seg.start_time.toFixed(1)}s - {seg.end_time.toFixed(1)}s]
                        </button>
                        <input
                          value={seg.speaker_label || ''}
                          onChange={(e) => {
                            const copy = [...segmentsDraft];
                            copy[idx] = { ...copy[idx], speaker_label: e.target.value };
                            setSegmentsDraft(copy);
                          }}
                          className="mt-1.5 w-full rounded border border-purple-800/70 bg-[#191229] px-2 py-1 text-[11px] text-[#F5F3FF]"
                          placeholder="Speaker label"
                        />
                      </div>

                      <div className="lg:col-span-5">
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-purple-300/60">
                          Original AI / Preserved Text (Read-Only)
                        </div>
                        <p className="rounded border border-purple-900/50 bg-[#07050C]/80 p-2 text-xs text-purple-200/75">
                          {seg.original_text}
                        </p>
                      </div>

                      <div className="lg:col-span-5">
                        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
                          Analyst Working Copy & Uncertain Words / Notes
                        </div>
                        <textarea
                          rows={2}
                          value={seg.corrected_text || ''}
                          onChange={(e) => {
                            const copy = [...segmentsDraft];
                            copy[idx] = { ...copy[idx], corrected_text: e.target.value };
                            setSegmentsDraft(copy);
                          }}
                          className="w-full rounded border border-purple-800/70 bg-[#191229] p-2 text-xs text-[#F5F3FF] focus:border-amber-400 focus:outline-none"
                        />
                        <div className="mt-1.5 grid grid-cols-2 gap-2">
                          <input
                            value={(seg.uncertain_words || []).join(', ')}
                            onChange={(e) => {
                              const copy = [...segmentsDraft];
                              copy[idx] = {
                                ...copy[idx],
                                uncertain_words: e.target.value.split(',').map((w) => w.trim()).filter(Boolean),
                              };
                              setSegmentsDraft(copy);
                            }}
                            placeholder="Uncertain words (comma-sep)"
                            className="rounded border border-purple-800/70 bg-[#191229] px-2 py-1 text-[11px] text-amber-200"
                          />
                          <input
                            value={seg.annotation || ''}
                            onChange={(e) => {
                              const copy = [...segmentsDraft];
                              copy[idx] = { ...copy[idx], annotation: e.target.value };
                              setSegmentsDraft(copy);
                            }}
                            placeholder="Analyst annotation / ref"
                            className="rounded border border-purple-800/70 bg-[#191229] px-2 py-1 text-[11px] text-purple-100"
                          />
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="mt-4">
                <label className="mb-1 block text-xs text-purple-200">Overall Transcript Review Notes</label>
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Document audio clarity, dialect/Urdu-Punjabi phrasing, or verification notes..."
                  className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
                />
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
