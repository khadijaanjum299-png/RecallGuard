import React, { useEffect, useState } from 'react';
import { Archive, Briefcase, Edit3, Eye, Plus, Sparkles } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  ConfirmModal,
  DemoBanner,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

const CATEGORIES = ['Robbery', 'Missing person', 'Assault', 'Fraud', 'Homicide', 'Kidnapping', 'Other'];
const STATUSES = ['Open', 'Active Investigation', 'Pending Review', 'Court Ready', 'Archived'];

const BLANK_FORM = {
  case_ref: '',
  title: '',
  category: 'Robbery',
  incident_description: '',
  incident_date: new Date().toISOString().slice(0, 10),
  location: '',
  status: 'Active Investigation',
  assigned_investigator: '',
  suspected_offences: '',
  witness_pseudonyms: 'Witness-A',
  investigation_notes: '',
};

export default function CasesPage() {
  const { refreshCases, selectCase, globalSearch, notify, loadDemoCase, user } = useApp();
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(BLANK_FORM);
  const [detail, setDetail] = useState(null);
  const [archiveTarget, setArchiveTarget] = useState(null);

  const loadCases = async () => {
    setLoading(true);
    try {
      const params = {};
      if (globalSearch) params.q = globalSearch;
      if (statusFilter !== 'All') params.status = statusFilter;
      const { data } = await api.get('/cases', { params });
      setCases(data.cases || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCases();
  }, [globalSearch, statusFilter]);

  const openCreate = () => {
    setEditingId(null);
    setForm({
      ...BLANK_FORM,
      assigned_investigator: user?.full_name?.trim() || user?.username || '',
    });
    setShowForm(true);
  };

  const openEdit = (c) => {
    setEditingId(c.case_id);
    setForm({
      case_ref: c.case_ref,
      title: c.title,
      category: c.category,
      incident_description: c.incident_description,
      incident_date: c.incident_date,
      location: c.location,
      status: c.status,
      assigned_investigator: c.assigned_investigator,
      suspected_offences: (c.suspected_offences || []).join(', '),
      witness_pseudonyms: (c.witness_pseudonyms || []).join(', '),
      investigation_notes: c.investigation_notes || '',
    });
    setShowForm(true);
  };

  const inspectCase = async (caseId) => {
    try {
      const { data } = await api.get(`/cases/${caseId}`);
      setDetail(data);
      selectCase(caseId);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    const payload = {
      ...form,
      suspected_offences: form.suspected_offences.split(',').map((s) => s.trim()).filter(Boolean),
      witness_pseudonyms: form.witness_pseudonyms.split(',').map((s) => s.trim()).filter(Boolean),
    };
    try {
      if (editingId) {
        await api.put(`/cases/${editingId}`, payload);
        setSuccess('Case updated and history entry recorded.');
      } else {
        const { data } = await api.post('/cases', payload);
        selectCase(data.case_id);
        setSuccess(`Case ${data.case_ref} created.`);
      }
      setShowForm(false);
      await loadCases();
      await refreshCases();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const confirmArchive = async () => {
    if (!archiveTarget) return;
    try {
      await api.delete(`/cases/${archiveTarget.case_id}`);
      notify(`Case ${archiveTarget.case_ref} archived.`, 'success');
      setArchiveTarget(null);
      await loadCases();
      await refreshCases();
    } catch (err) {
      setError(extractErrorMessage(err));
      setArchiveTarget(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Case Management"
        description="Create, edit, inspect, and archive investigation cases with pseudonymous witness identifiers and full audit history."
        breadcrumb="Case Management"
        actions={
          <>
            <button
              onClick={async () => {
                await loadDemoCase();
                await loadCases();
              }}
              className="flex items-center gap-1.5 rounded-lg border border-amber-400/45 bg-amber-500/10 px-3 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Load Demo Case</span>
            </button>
            <button
              onClick={openCreate}
              className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Create Case</span>
            </button>
          </>
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      {/* Filter Bar */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {['All', ...STATUSES].map((st) => (
          <button
            key={st}
            onClick={() => setStatusFilter(st)}
            className={`rounded-lg border px-3 py-1 text-xs font-medium transition ${
              statusFilter === st
                ? 'border-amber-400/50 bg-purple-700/30 text-amber-200'
                : 'border-purple-900/50 bg-[#120D1E] text-purple-200/70 hover:text-[#F5F3FF]'
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      {/* Create / Edit Modal Panel */}
      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="mb-6 rounded-xl border border-amber-400/35 bg-[#120D1E] p-5 shadow-xl"
        >
          <div className="mb-4 flex items-center justify-between border-b border-purple-900/50 pb-2.5">
            <h2 className="text-sm font-semibold text-[#F5F3FF]">
              {editingId ? 'Edit Investigation Case' : 'Register New Investigation Case'}
            </h2>
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="text-xs text-purple-300/70 hover:text-white"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs text-purple-200">Case Reference *</label>
              <input
                required
                disabled={Boolean(editingId)}
                value={form.case_ref}
                onChange={(e) => setForm({ ...form, case_ref: e.target.value })}
                placeholder="e.g. RG-2026-002"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] disabled:opacity-60"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Case Title *</label>
              <input
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="e.g. Canal Road Commercial Theft"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Category</label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              >
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>{cat}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Incident Date *</label>
              <input
                type="date"
                required
                value={form.incident_date}
                onChange={(e) => setForm({ ...form, incident_date: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Location *</label>
              <input
                required
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                placeholder="District / Sector (Fictional)"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Assigned Investigator *</label>
              <input
                required
                value={form.assigned_investigator}
                onChange={(e) => setForm({ ...form, assigned_investigator: e.target.value })}
                placeholder="Enter assigned investigator name"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Status</label>
              <select
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              >
                {STATUSES.map((st) => (
                  <option key={st} value={st}>{st}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Suspected Offences (comma-separated)</label>
              <input
                value={form.suspected_offences}
                onChange={(e) => setForm({ ...form, suspected_offences: e.target.value })}
                placeholder="Robbery, Fraud"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Witness Pseudonyms (never real PII)</label>
              <input
                value={form.witness_pseudonyms}
                onChange={(e) => setForm({ ...form, witness_pseudonyms: e.target.value })}
                placeholder="Witness-A, Witness-B"
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-purple-200">Incident Description *</label>
              <textarea
                required
                rows={3}
                value={form.incident_description}
                onChange={(e) => setForm({ ...form, incident_description: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-purple-200">Investigation Notes</label>
              <textarea
                rows={3}
                value={form.investigation_notes}
                onChange={(e) => setForm({ ...form, investigation_notes: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
              />
            </div>
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg border border-purple-800/70 px-3.5 py-1.5 text-xs text-purple-200"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-lg bg-amber-500 px-4 py-1.5 text-xs font-semibold text-[#07050C] hover:bg-amber-400"
            >
              {editingId ? 'Save Changes' : 'Create Case'}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <LoadingState label="Loading case registry..." />
      ) : cases.length === 0 ? (
        <EmptyState
          icon={Briefcase}
          title="No Investigation Cases Found"
          description="Create a new fictional case or click Load Demo Case to inspect RG-2026-001."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-purple-900/50 bg-[#120D1E]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-purple-900/50 bg-[#0D0916] text-purple-200/70">
              <tr>
                <th className="px-4 py-3 font-medium">Reference</th>
                <th className="px-4 py-3 font-medium">Title & Location</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium">Investigator</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-900/40">
              {cases.map((c) => (
                <tr key={c.case_id} className="hover:bg-purple-900/20">
                  <td className="px-4 py-3 font-mono text-amber-300">{c.case_ref}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2 font-medium text-[#F5F3FF]">
                      <span>{c.title}</span>
                      {c.is_demo && <StatusBadge status="DEMO" tone="amber" />}
                    </div>
                    <div className="text-[11px] text-purple-300/60">
                      {c.incident_date} • {c.location}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-purple-100">{c.category}</td>
                  <td className="px-4 py-3 text-purple-100">{c.assigned_investigator}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-2">
                      <button
                        onClick={() => inspectCase(c.case_id)}
                        className="rounded border border-purple-800/70 p-1.5 text-purple-200 hover:border-amber-400/50 hover:text-amber-300"
                        title="Inspect Case Details & History"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => openEdit(c)}
                        className="rounded border border-purple-800/70 p-1.5 text-purple-200 hover:border-amber-400/50 hover:text-amber-300"
                        title="Edit Case"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      {c.status !== 'Archived' && (
                        <button
                          onClick={() => setArchiveTarget(c)}
                          className="rounded border border-purple-800/70 p-1.5 text-purple-200 hover:border-amber-400/50 hover:text-amber-300"
                          title="Archive Case"
                        >
                          <Archive className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Case Inspection Drawer */}
      {detail && (
        <div className="mt-6 rounded-xl border border-purple-700/60 bg-[#120D1E] p-5">
          {detail.case.is_demo && <DemoBanner />}
          <div className="mb-4 flex items-start justify-between border-b border-purple-900/50 pb-3">
            <div>
              <span className="font-mono text-xs text-amber-300">{detail.case.case_ref} ({detail.case.case_id})</span>
              <h3 className="text-base font-semibold text-[#F5F3FF]">{detail.case.title}</h3>
            </div>
            <button onClick={() => setDetail(null)} className="text-xs text-purple-300/70 hover:text-white">
              Close Panel
            </button>
          </div>
          <p className="mb-4 text-xs leading-relaxed text-purple-100/90">{detail.case.incident_description}</p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-purple-900/50 bg-[#191229]/70 p-3">
              <div className="mb-2 text-xs font-semibold text-amber-300">
                Associated Evidence ({detail.evidence.length})
              </div>
              {detail.evidence.map((e) => (
                <div key={e.evidence_id} className="mb-1.5 text-[11px] text-purple-100">
                  <span className="font-mono text-purple-300/70">{e.evidence_id}</span> — {e.original_filename}
                </div>
              ))}
            </div>
            <div className="rounded-lg border border-purple-900/50 bg-[#191229]/70 p-3">
              <div className="mb-2 text-xs font-semibold text-amber-300">
                Recorded Interviews ({detail.interviews.length})
              </div>
              {detail.interviews.map((iv) => (
                <div key={iv.interview_id} className="mb-1.5 text-[11px] text-purple-100">
                  S{iv.session_number}: {iv.title} ({iv.interview_date})
                </div>
              ))}
            </div>
            <div className="rounded-lg border border-purple-900/50 bg-[#191229]/70 p-3">
              <div className="mb-2 text-xs font-semibold text-amber-300">Case History</div>
              {(detail.case.history || []).map((h, i) => (
                <div key={i} className="mb-1.5 text-[11px] text-purple-200/70">
                  <span className="text-[#F5F3FF]">{h.action}</span> by {h.user} ({String(h.timestamp).slice(0, 16)})
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(archiveTarget)}
        title="Archive Investigation Case?"
        message={`Case ${archiveTarget?.case_ref} will be marked Archived. Preserved evidence and audit logs remain intact.`}
        confirmLabel="Archive Case"
        onConfirm={confirmArchive}
        onCancel={() => setArchiveTarget(null)}
      />
    </div>
  );
}
