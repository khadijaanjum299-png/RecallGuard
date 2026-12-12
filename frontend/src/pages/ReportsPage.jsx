import React, { useEffect, useState } from 'react';
import { Download, FileText, Plus } from 'lucide-react';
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

const REPORT_TYPES = [
  'Complete Case Forensic Report',
  'Interview Analysis Report',
  'Memory Integrity Report',
  'Voice Intelligence Report',
  'CourtReadiness Assessment',
  'Investigation Strategy Report',
];

export default function ReportsPage() {
  const { currentCaseId, currentCase, notify } = useApp();
  const [reports, setReports] = useState([]);
  const [reportType, setReportType] = useState('Complete Case Forensic Report');
  const [humanStatus, setHumanStatus] = useState('Pending Human Review');
  const [analystNotes, setAnalystNotes] = useState('');
  const [loading, setLoading] = useState(true);
  const [stage, setStage] = useState(-1);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadReports = async () => {
    setLoading(true);
    try {
      const params = currentCaseId ? { case_id: currentCaseId } : {};
      const { data } = await api.get('/reports', { params });
      setReports(data.reports || []);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReports();
  }, [currentCaseId]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!currentCaseId) return;
    setError('');
    setSuccess('');
    setStage(0);
    try {
      setStage(1);
      const { data } = await api.post('/reports/generate', {
        case_id: currentCaseId,
        report_type: reportType,
        analyst_notes: analystNotes,
        human_review_status: humanStatus,
      });
      setReports((prev) => [data, ...prev]);
      setSuccess(`Generated ${data.report_type} (${data.report_id}).`);
      notify(`PDF report ${data.report_id} ready for download.`, 'success');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setStage(-1);
    }
  };

  const handleDownload = async (rpt) => {
    try {
      const res = await api.get(`/reports/${rpt.report_id}/download`, { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${rpt.report_id}_${rpt.report_type.replace(/\s+/g, '_')}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        title="Forensic PDF Report Generator"
        description="Compile verifiable PDF reports separating original evidence hashes, AI-generated analysis, human-verified observations, and legal disclaimers."
        breadcrumb="Reports"
      />

      {currentCase?.is_demo && <DemoBanner />}
      <ErrorBanner message={error} onDismiss={() => setError('')} />
      <SuccessBanner message={success} onDismiss={() => setSuccess('')} />

      <ProgressStages
        stages={['Aggregating case & SHA-256 records', 'Rendering ReportLab forensic PDF', 'Updating chain of custody']}
        activeIndex={stage}
      />

      <form onSubmit={handleGenerate} className="mb-6 rounded-xl border border-purple-900/50 bg-[#120D1E] p-5">
        <h2 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Generate New PDF Forensic Report</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs text-purple-200">Report Type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            >
              {REPORT_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Human Review Status</label>
            <select
              value={humanStatus}
              onChange={(e) => setHumanStatus(e.target.value)}
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            >
              <option value="Pending Human Review">Pending Human Review</option>
              <option value="Reviewed by Analyst">Reviewed by Analyst</option>
              <option value="Legal Review Complete">Legal Review Complete</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-purple-200">Analyst Notes & Corrections</label>
            <input
              value={analystNotes}
              onChange={(e) => setAnalystNotes(e.target.value)}
              placeholder="Document review limitations or human annotations..."
              className="w-full rounded-lg border border-purple-800/70 bg-[#191229] px-3 py-2 text-xs text-[#F5F3FF]"
            />
          </div>
        </div>
        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={!currentCaseId || stage >= 0}
            className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400 disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Generate PDF Report</span>
          </button>
        </div>
      </form>

      {loading ? (
        <LoadingState label="Loading generated reports..." />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No PDF Reports Generated Yet"
          description="Select a report type above and click Generate PDF Report for the active investigation case."
        />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-purple-900/50 bg-[#120D1E]">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-purple-900/50 bg-[#0D0916] text-purple-200/70">
              <tr>
                <th className="px-4 py-3 font-medium">Report ID</th>
                <th className="px-4 py-3 font-medium">Type & Case</th>
                <th className="px-4 py-3 font-medium">Generated By</th>
                <th className="px-4 py-3 font-medium">Review Status</th>
                <th className="px-4 py-3 text-right font-medium">PDF</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-purple-900/40">
              {reports.map((rpt) => (
                <tr key={rpt.report_id} className="hover:bg-purple-900/20">
                  <td className="px-4 py-3 font-mono text-amber-300">{rpt.report_id}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2 font-medium text-[#F5F3FF]">
                      <span>{rpt.report_type}</span>
                      {rpt.is_demo && <StatusBadge status="DEMO" tone="amber" />}
                    </div>
                    <div className="text-[11px] text-purple-300/60">{rpt.case_ref || rpt.case_id} • {rpt.created_at}</div>
                  </td>
                  <td className="px-4 py-3 text-purple-100">{rpt.generated_by}</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={rpt.human_review_status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => handleDownload(rpt)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-400/45 bg-purple-700/25 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-purple-700/40"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>Download PDF</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
