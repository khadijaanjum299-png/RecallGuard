import React, { useEffect, useState } from 'react';
import { CheckCircle2, Download, FileCheck2, FolderLock, History, ShieldAlert, Upload } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  EmptyState,
  ErrorBanner,
  ForensicTooltip,
  LoadingState,
  PageHeader,
  ProgressStages,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

const ALLOWED_EXT_TEXT = 'MP3, WAV, M4A, MP4, PDF, TXT, CSV, JPG, PNG (max 25 MB)';

export default function EvidenceVaultPage() {
  const { currentCaseId, currentCase, notify, user } = useApp();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);
  const [verifyResult, setVerifyResult] = useState(null);
  const [custodyModal, setCustodyModal] = useState(null);
  const [custodyForm, setCustodyForm] = useState({ event_type: 'Evidence transferred', location: 'Forensic Lab Vault', notes: '' });
  const [file, setFile] = useState(null);
  const [collectorName, setCollectorName] = useState('');
  const [collectionNotes, setCollectionNotes] = useState('');
  const [uploadingStage, setUploadingStage] = useState(-1);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    if (user && !collectorName) {
      setCollectorName(user.full_name?.trim() || user.username || '');
    }
  }, [user]);

  const loadEvidence = async () => {
    setLoading(true);
    try {
      const params = currentCaseId ? { case_id: currentCaseId } : {};
      const { data } = await api.get('/evidence', { params });
      setItems(data.evidence || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadEvidence();
    setVerifyResult(null);
    setSelected(null);
  }, [currentCaseId]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!currentCaseId) {
      setError('Select or create an active case before uploading evidence.');
      return;
    }
    if (!file) {
      setError('Choose a file to preserve in the Evidence Vault.');
      return;
    }
    setError('');
    setSuccess('');
    setUploadingStage(0);
    const fd = new FormData();
    fd.append('case_id', currentCaseId);
    fd.append('collector_name', collectorName);
    fd.append('collection_notes', collectionNotes);
    fd.append('file', file);

    try {
      setUploadingStage(1);
      const { data } = await api.post('/evidence/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setUploadingStage(3);
      setSuccess(`Preserved ${data.original_filename} (${data.evidence_id}) with SHA-256 ${data.sha256.slice(0, 16)}...`);
      notify(`Evidence ${data.evidence_id} preserved with SHA-256`, 'success');
      setFile(null);
      setCollectorName(user?.full_name?.trim() || user?.username || '');
      setCollectionNotes('');
      await loadEvidence();
    } catch (err) {
      setError(extractErrorMessage(err, 'Evidence upload failed.'));
    } finally {
      setUploadingStage(-1);
    }
  };

  const handleVerify = async (evidenceId) => {
    setError('');
    try {
      const { data } = await api.post(`/evidence/${evidenceId}/verify`);
      setVerifyResult(data);
      await loadEvidence();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleOpenCustody = async (ev) => {
    try {
      const { data } = await api.get(`/evidence/${ev.evidence_id}/chain-of-custody`);
      setCustodyModal(data);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleAddCustody = async (e) => {
    e.preventDefault();
    if (!custodyModal) return;
    try {
      await api.post(`/evidence/${custodyModal.evidence_id}/chain-of-custody`, custodyForm);
      const { data } = await api.get(`/evidence/${custodyModal.evidence_id}/chain-of-custody`);
      setCustodyModal(data);
      setCustodyForm({ ...custodyForm, notes: '' });
      notify('Chain-of-custody event recorded.', 'success');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleDownload = async (ev) => {
    try {
      const res = await api.get(`/evidence/${ev.evidence_id}/file?download=true`, { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = ev.original_filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        title="Evidence Vault & Chain of Custody"
        description="Immutable original file preservation, cryptographic SHA-256 integrity verification, and auditable custody tracking."
        breadcrumb="Evidence Vault"
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={['Uploading evidence', 'Validating file & size', 'Calculating SHA-256 hash', 'Saving custody record']}
        activeIndex={uploadingStage}
      />

      {/* Upload Form */}
      <form
        onSubmit={handleUpload}
        className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5"
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[#F5F3FF]">
            <Upload className="h-4 w-4 text-amber-400" />
            <span>Preserve New Digital Evidence</span>
            <ForensicTooltip text="Original uploaded bytes are hashed with SHA-256 and stored read-only separately from derived transcripts or audio conversions." />
          </h2>
          <span className="text-[11px] text-purple-300/70">Allowed: {ALLOWED_EXT_TEXT}</span>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div className="md:col-span-2">
            <label className="mb-1 block text-xs text-purple-200">Evidence File *</label>
            <input
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-1.5 text-xs text-[#F5F3FF] file:mr-3 file:rounded file:border-0 file:bg-amber-500 file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-[#07050C]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Collector Name / ID</label>
            <input
              value={collectorName}
              onChange={(e) => setCollectorName(e.target.value)}
              placeholder="Collector full name"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Collection Notes</label>
            <input
              value={collectionNotes}
              onChange={(e) => setCollectionNotes(e.target.value)}
              placeholder="Device / seizure context"
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
          </div>
        </div>
        <div className="mt-3 flex items-center justify-between">
          <span className="text-[11px] text-purple-300/70">
            Target Case: <strong className="text-[#F5F3FF]">{currentCase ? `${currentCase.case_ref} — ${currentCase.title}` : 'None selected'}</strong>
          </span>
          <button
            type="submit"
            disabled={uploadingStage >= 0}
            className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-60"
          >
            Upload & Compute SHA-256
          </button>
        </div>
      </form>

      {/* Verification Output Banner */}
      {verifyResult && (
        <div
          className={`mb-5 rounded-xl border p-4 text-xs ${
            verifyResult.result === 'Integrity verified'
              ? 'border-emerald-500/40 bg-emerald-950/25 text-emerald-200'
              : 'border-rose-500/40 bg-rose-950/30 text-rose-200'
          }`}
        >
          <div className="mb-1 flex items-center gap-2 font-semibold">
            {verifyResult.result === 'Integrity verified' ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            ) : (
              <ShieldAlert className="h-4 w-4 text-rose-400" />
            )}
            <span>
              {verifyResult.evidence_id}: {verifyResult.result}
            </span>
          </div>
          <p className="text-purple-100">{verifyResult.explanation}</p>
          <div className="mt-2 font-mono text-[11px] text-purple-200/75">
            Recorded: {verifyResult.recorded_sha256} <br />
            Computed: {verifyResult.computed_sha256 || 'Unavailable'}
          </div>
        </div>
      )}

      {/* Evidence Table */}
      {loading ? (
        <LoadingState label="Loading preserved evidence records..." />
      ) : items.length === 0 ? (
        <EmptyState
          icon={FolderLock}
          title="No Evidence in Vault"
          description="Upload audio recordings, documents, or images above to generate SHA-256 hashes and chain-of-custody records."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-purple-900/50 bg-[#120D1E]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-purple-900/50 bg-[#0D0916] text-purple-200/70">
              <tr>
                <th className="px-4 py-3 font-medium">Evidence ID</th>
                <th className="px-4 py-3 font-medium">Filename & Type</th>
                <th className="px-4 py-3 font-medium">SHA-256 Digest</th>
                <th className="px-4 py-3 font-medium">Size / Uploaded</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 text-right font-medium">Forensic Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-900/40">
              {items.map((ev) => (
                <tr key={ev.evidence_id} className="hover:bg-purple-900/20">
                  <td className="px-4 py-3 font-mono text-amber-300">{ev.evidence_id}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2 font-medium text-[#F5F3FF]">
                      <span>{ev.original_filename}</span>
                      {ev.is_demo && <StatusBadge status="DEMO" tone="amber" />}
                    </div>
                    <div className="text-[11px] text-purple-300/60">{ev.evidence_type} ({ev.mime_type})</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-[11px] text-purple-200/75" title={ev.sha256}>
                    {ev.sha256.slice(0, 18)}...
                  </td>
                  <td className="px-4 py-3 text-purple-100">
                    <div>{(ev.file_size / 1024).toFixed(1)} KB</div>
                    <div className="text-[10px] text-purple-300/60">by {ev.uploaded_by}</div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={ev.status} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1.5">
                      <button
                        onClick={() => handleVerify(ev.evidence_id)}
                        className="flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                      >
                        <FileCheck2 className="h-3 w-3" />
                        <span>Verify Evidence Integrity</span>
                      </button>
                      <button
                        onClick={() => handleOpenCustody(ev)}
                        className="flex items-center gap-1 rounded border border-purple-800/70 px-2 py-1 text-[11px] text-purple-200 hover:border-amber-400/50"
                      >
                        <History className="h-3 w-3" />
                        <span>Custody ({(ev.chain_of_custody || []).length})</span>
                      </button>
                      <button
                        onClick={() => handleDownload(ev)}
                        className="rounded border border-purple-800/70 p-1 text-purple-200 hover:border-amber-400/50"
                        title="Export Original Evidence"
                      >
                        <Download className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Chain of Custody Drawer */}
      {custodyModal && (
        <div className="mt-6 rounded-xl border border-purple-700/60 bg-[#120D1E] p-5">
          <div className="mb-3 flex items-center justify-between border-b border-purple-900/50 pb-2.5">
            <div>
              <h3 className="text-sm font-semibold text-[#F5F3FF]">
                Chain of Custody — {custodyModal.original_filename} ({custodyModal.evidence_id})
              </h3>
              <p className="font-mono text-[11px] text-purple-300/70">SHA-256: {custodyModal.sha256}</p>
            </div>
            <button onClick={() => setCustodyModal(null)} className="text-xs text-purple-300/70 hover:text-white">
              Close
            </button>
          </div>

          <div className="mb-4 space-y-2">
            {(custodyModal.chain_of_custody || []).map((c) => (
              <div key={c.event_id} className="flex flex-wrap items-center justify-between rounded-lg border border-purple-900/50 bg-[#191229]/70 px-3 py-2 text-xs">
                <div>
                  <span className="font-semibold text-amber-300">{c.event_type}</span>{' '}
                  <span className="text-[#F5F3FF]">• {c.full_name} ({c.role})</span>
                  <div className="text-[11px] text-purple-200/70">{c.location} — {c.notes}</div>
                </div>
                <span className="font-mono text-[11px] text-purple-300/60">{c.timestamp}</span>
              </div>
            ))}
          </div>

          <form onSubmit={handleAddCustody} className="grid grid-cols-1 gap-2 border-t border-purple-900/50 pt-3 md:grid-cols-4">
            <select
              value={custodyForm.event_type}
              onChange={(e) => setCustodyForm({ ...custodyForm, event_type: e.target.value })}
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-2.5 py-1.5 text-xs text-[#F5F3FF]"
            >
              <option value="Evidence collected">Evidence collected</option>
              <option value="Evidence transferred">Evidence transferred</option>
              <option value="Evidence examined">Evidence examined</option>
              <option value="Evidence accessed">Evidence accessed</option>
              <option value="Evidence exported">Evidence exported</option>
            </select>
            <input
              value={custodyForm.location}
              onChange={(e) => setCustodyForm({ ...custodyForm, location: e.target.value })}
              placeholder="Storage / lab location"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-2.5 py-1.5 text-xs text-[#F5F3FF]"
            />
            <input
              value={custodyForm.notes}
              onChange={(e) => setCustodyForm({ ...custodyForm, notes: e.target.value })}
              placeholder="Custody transfer / examination notes"
              className="rounded-lg border border-purple-800/70 bg-[#191229] px-2.5 py-1.5 text-xs text-[#F5F3FF]"
            />
            <button type="submit" className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-[#07050C] hover:bg-amber-400">
              Append Custody Event
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
