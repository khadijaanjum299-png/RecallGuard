import React, { useEffect, useState } from 'react';
import { Lock, Save, Settings as SettingsIcon } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from '../components/ForensicUI';

export default function SettingsPage() {
  const { user, fetchHealth } = useApp();
  const [settings, setSettings] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const [sRes, aRes] = await Promise.all([
        api.get('/settings'),
        api.get('/audit-logs', { params: { limit: 25 } }),
      ]);
      setSettings(sRes.data);
      setAuditLogs(aRes.data.audit_logs || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      const { data } = await api.put('/settings', {
        external_ai_enabled: settings.external_ai_enabled,
        groq_chat_model: settings.groq_chat_model,
        groq_stt_model: settings.groq_stt_model,
        require_human_review_for_reports: settings.require_human_review_for_reports,
        diarization_mode: settings.diarization_mode,
      });
      setSettings(data);
      await fetchHealth();
      setSuccess('System AI & privacy preferences updated.');
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  if (loading) return <LoadingState label="Loading security and AI configuration..." />;

  const isAdmin = user?.role === 'Administrator';

  return (
    <div>
      <PageHeader
        title="Laboratory Settings & Security Audit"
        description="Control external GroqCloud AI processing, model configuration, diarization mode, and inspect immutable audit logs. API secrets remain strictly backend-only."
        breadcrumb="Settings"
      />

      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      {settings && (
        <form onSubmit={handleSave} className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-purple-900/50 pb-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[#F5F3FF]">
              <SettingsIcon className="h-4 w-4 text-amber-400" />
              <span>AI Provider & Privacy Controls</span>
            </h2>
            <div className="flex gap-2">
              <StatusBadge
                status={settings.groq_api_configured ? 'Backend API Key Configured' : 'GROQ_API_KEY Not Set'}
                tone={settings.groq_api_configured ? 'green' : 'amber'}
              />
              <StatusBadge
                status={settings.hf_diarization_configured ? 'Pyannote Token Set' : 'Local Acoustic Diarization'}
                tone={settings.hf_diarization_configured ? 'green' : 'purple'}
              />
            </div>
          </div>

          <div className="mb-4 rounded-lg border border-purple-900/50 bg-[#07050C] p-3 text-xs text-purple-200/75">
            <div className="flex items-center gap-2 text-[#F5F3FF]">
              <Lock className="h-3.5 w-3.5 text-emerald-400" />
              <span>API keys are never stored in MongoDB or transmitted to the browser. Configure <code className="text-amber-300">GROQ_API_KEY</code> in <code className="text-amber-300">backend/.env</code>.</span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <label className="flex items-center justify-between rounded-lg border border-purple-900/50 bg-[#191229]/60 p-3 text-xs">
              <div>
                <div className="font-semibold text-[#F5F3FF]">Enable External GroqCloud AI Processing</div>
                <div className="text-[11px] text-purple-200/70">
                  Disable to keep all transcript & case processing strictly on local offline fallbacks.
                </div>
              </div>
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={settings.external_ai_enabled}
                onChange={(e) => setSettings({ ...settings, external_ai_enabled: e.target.checked })}
                className="h-4 w-4 accent-amber-400"
              />
            </label>

            <label className="flex items-center justify-between rounded-lg border border-purple-900/50 bg-[#191229]/60 p-3 text-xs">
              <div>
                <div className="font-semibold text-[#F5F3FF]">Require Human Review Notice on Reports</div>
                <div className="text-[11px] text-purple-200/70">Enforce human-review status tracking in PDF exports.</div>
              </div>
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={settings.require_human_review_for_reports}
                onChange={(e) => setSettings({ ...settings, require_human_review_for_reports: e.target.checked })}
                className="h-4 w-4 accent-amber-400"
              />
            </label>

            <div>
              <label className="mb-1 block text-xs text-purple-200">Groq Chat Reasoning Model</label>
              <input
                disabled={!isAdmin}
                value={settings.groq_chat_model}
                onChange={(e) => setSettings({ ...settings, groq_chat_model: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 font-mono text-xs text-[#F5F3FF] disabled:opacity-60"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-purple-200">Groq Speech-to-Text Model</label>
              <input
                disabled={!isAdmin}
                value={settings.groq_stt_model}
                onChange={(e) => setSettings({ ...settings, groq_stt_model: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 font-mono text-xs text-[#F5F3FF] disabled:opacity-60"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-purple-200">Speaker Diarization Mode</label>
              <select
                disabled={!isAdmin}
                value={settings.diarization_mode}
                onChange={(e) => setSettings({ ...settings, diarization_mode: e.target.value })}
                className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF] disabled:opacity-60"
              >
                <option value="auto">Auto (Pyannote if configured, else Acoustic VAD/MFCC)</option>
                <option value="energy_vad">Local Acoustic VAD + MFCC Clustering only</option>
                <option value="pyannote">Pyannote Pipeline only (requires HF_DIARIZATION_TOKEN)</option>
                <option value="disabled">Disabled (Speaker-unassigned transcripts)</option>
              </select>
            </div>

            <div className="flex items-end justify-end">
              {isAdmin ? (
                <button
                  type="submit"
                  className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400"
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>Save Preferences</span>
                </button>
              ) : (
                <span className="text-xs text-amber-300">
                  Sign in as <strong>Administrator</strong> to modify runtime AI & privacy settings.
                </span>
              )}
            </div>
          </div>
        </form>
      )}

      {/* Audit Log Viewer */}
      <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
        <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">System Security & Evidence Audit Logs</h3>
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-purple-900/50 text-purple-200/70">
              <tr>
                <th className="py-2 pr-3">Timestamp (UTC)</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Actor</th>
                <th className="py-2 pr-3">Resource</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-900/40">
              {auditLogs.map((log) => (
                <tr key={log.audit_id}>
                  <td className="py-2 pr-3 font-mono text-[11px] text-purple-300/60">{log.timestamp}</td>
                  <td className="py-2 pr-3 font-mono text-amber-300">{log.action}</td>
                  <td className="py-2 pr-3 text-purple-100">{log.actor_username} ({log.actor_role})</td>
                  <td className="py-2 pr-3 font-mono text-purple-200/75">{log.resource_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
