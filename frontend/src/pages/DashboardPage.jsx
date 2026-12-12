import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  AudioLines,
  Briefcase,
  CheckCircle2,
  Clock,
  FileText,
  FolderLock,
  Plus,
  Scale,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import api, { extractErrorMessage } from '../api/client';
import { useApp } from '../context/AppContext';
import {
  DemoBanner,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
} from '../components/ForensicUI';

const CHART_COLORS = ['#D4AF37', '#8B5CF6', '#A855F7', '#F59E0B', '#C084FC'];

export default function DashboardPage() {
  const { loadDemoCase, currentCase, user } = useApp();
  const [stats, setStats] = useState(null);
  const [activity, setActivity] = useState(null);
  const [loading, setLoading] = useState(true);
  const [demoLoading, setDemoLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchAll = async () => {
    setLoading(true);
    setError('');
    try {
      const [sRes, aRes] = await Promise.all([
        api.get('/dashboard/stats'),
        api.get('/dashboard/recent-activity'),
      ]);
      setStats(sRes.data);
      setActivity(aRes.data);
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to load dashboard metrics.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, []);

  const handleLoadDemo = async () => {
    setDemoLoading(true);
    setError('');
    try {
      await loadDemoCase();
      await fetchAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setDemoLoading(false);
    }
  };

  if (loading) return <LoadingState label="Loading live forensic metrics from database..." />;

  const counts = stats?.counts || {};
  const metricCards = [
    { label: 'Total Cases', value: counts.total_cases ?? 0, icon: Briefcase, color: 'text-amber-400' },
    { label: 'Active Investigations', value: counts.active_investigations ?? 0, icon: Activity, color: 'text-purple-400' },
    { label: 'Total Evidence Files', value: counts.total_evidence_files ?? 0, icon: FolderLock, color: 'text-emerald-400' },
    { label: 'Interview Recordings', value: counts.interview_recordings ?? 0, icon: AudioLines, color: 'text-amber-300' },
    { label: 'Completed Analyses', value: counts.completed_analyses ?? 0, icon: CheckCircle2, color: 'text-emerald-300' },
    { label: 'Pending Forensic Reviews', value: counts.pending_forensic_reviews ?? 0, icon: Clock, color: 'text-amber-400' },
    { label: 'CourtReadiness Checks', value: counts.court_readiness_assessments ?? 0, icon: Scale, color: 'text-purple-300' },
    { label: 'Generated Reports', value: counts.generated_reports ?? 0, icon: FileText, color: 'text-violet-300' },
  ];

  const activeUserLabel = user?.full_name?.trim() || user?.username;

  return (
    <div>
      <PageHeader
        title="Forensic Intelligence Dashboard"
        description={
          activeUserLabel
            ? `Active session: ${activeUserLabel}${user?.role ? ` (${user.role})` : ''} — Live overview of cases, preserved evidence, AI analyses, and pending reviews.`
            : 'Live database overview of investigation cases, preserved evidence, AI analyses, and pending human reviews.'
        }
        breadcrumb="Dashboard"
        actions={
          <>
            <button
              onClick={handleLoadDemo}
              disabled={demoLoading}
              className="flex items-center gap-1.5 rounded-lg border border-amber-400/45 bg-amber-500/10 px-3.5 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 disabled:opacity-60"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{demoLoading ? 'Loading Demo...' : 'Load Demonstration Case'}</span>
            </button>
            <Link
              to="/cases"
              className="flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>New Investigation Case</span>
            </Link>
          </>
        }
      />

      <ErrorBanner message={error} onDismiss={() => setError('')} />

      {currentCase?.is_demo && <DemoBanner />}

      {/* Empty Database Onboarding State */}
      {stats?.is_empty ? (
        <div className="mb-6 rounded-xl border border-amber-400/35 bg-[#120D1E] p-8 text-center">
          <ShieldCheck className="mx-auto mb-3 h-10 w-10 text-amber-400" />
          <h2 className="text-lg font-semibold text-[#F5F3FF]">Welcome to RecallGuard Forensic Workspace</h2>
          <p className="mx-auto mt-2 max-w-xl text-sm text-purple-200/75">
            The database currently contains zero investigation cases. Create a new case or load the fictional{' '}
            <strong className="text-amber-200">Case RG-2026-001 — The Riverside Robbery</strong> demonstration
            scenario to explore memory provenance tracking, interview questioning analysis, and PDF reporting.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <button
              onClick={handleLoadDemo}
              disabled={demoLoading}
              className="rounded-lg bg-amber-500 px-4 py-2 text-xs font-semibold text-[#07050C] hover:bg-amber-400"
            >
              {demoLoading ? 'Populating Demo Case...' : 'Load Demonstration Case (RG-2026-001)'}
            </button>
            <Link
              to="/cases"
              className="rounded-lg border border-purple-700 bg-[#191229] px-4 py-2 text-xs font-semibold text-[#F5F3FF] hover:bg-purple-900/40"
            >
              Create New Case Manually
            </Link>
          </div>
        </div>
      ) : null}

      {/* 8 Live KPI Cards */}
      <div className="mb-6 grid grid-cols-2 gap-3.5 md:grid-cols-4">
        {metricCards.map(({ label, value, icon: Icon, color }) => (
          <div
            key={label}
            className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4 transition-colors hover:border-amber-400/40"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-purple-200/75">{label}</span>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="mt-2 font-mono text-2xl font-bold text-[#F5F3FF]">{value}</div>
          </div>
        ))}
      </div>

      {/* Charts + Evidence Integrity Row */}
      <div className="mb-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Investigation Status Distribution</h3>
          {stats?.investigation_status_chart?.length ? (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stats.investigation_status_chart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#2A1E44" />
                  <XAxis dataKey="name" tick={{ fill: '#C4B5FD', fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: '#C4B5FD', fontSize: 11 }} />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: '#120D1E', borderColor: '#5B21B6', color: '#F5F3FF', fontSize: 12 }}
                  />
                  <Bar dataKey="count" fill="#A855F7" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="py-12 text-center text-xs text-purple-300/60">No case data yet.</p>
          )}
        </div>

        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Evidence Type Distribution</h3>
          {stats?.evidence_type_distribution?.length ? (
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={stats.evidence_type_distribution}
                    dataKey="count"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={42}
                    outerRadius={70}
                    paddingAngle={3}
                  >
                    {stats.evidence_type_distribution.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: '#120D1E', borderColor: '#5B21B6', color: '#F5F3FF', fontSize: 12 }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="py-12 text-center text-xs text-purple-300/60">No evidence uploaded yet.</p>
          )}
        </div>

        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Evidence Verification Status</h3>
          <div className="space-y-3 pt-2">
            <div className="flex items-center justify-between rounded-lg border border-emerald-500/25 bg-emerald-500/5 px-3 py-2.5 text-xs">
              <span className="text-emerald-300">SHA-256 Verified</span>
              <span className="font-mono text-sm font-bold text-emerald-300">
                {stats?.evidence_verification_status?.Verified ?? 0}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-amber-400/25 bg-amber-500/5 px-3 py-2.5 text-xs">
              <span className="text-amber-300">Pending / Demo</span>
              <span className="font-mono text-sm font-bold text-amber-300">
                {stats?.evidence_verification_status?.['Pending/Demo'] ?? 0}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-rose-500/25 bg-rose-500/5 px-3 py-2.5 text-xs">
              <span className="text-rose-300">Integrity Mismatch</span>
              <span className="font-mono text-sm font-bold text-rose-300">
                {stats?.evidence_verification_status?.Mismatch ?? 0}
              </span>
            </div>
          </div>
          <p className="mt-3 text-[11px] text-purple-300/60">
            Hash verification confirms file bytes match intake records; it does not verify original recording authenticity.
          </p>
        </div>
      </div>

      {/* Bottom Operational Panels */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Recent Investigations */}
        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#F5F3FF]">Recent Investigations</h3>
            <Link to="/cases" className="text-xs text-amber-400 hover:underline">
              View All
            </Link>
          </div>
          <div className="space-y-2.5">
            {(activity?.recent_investigations || []).length === 0 ? (
              <p className="text-xs text-purple-300/60">No investigations created yet.</p>
            ) : (
              activity.recent_investigations.map((c) => (
                <div
                  key={c.case_id}
                  className="flex items-center justify-between rounded-lg border border-purple-900/50 bg-[#191229]/60 px-3 py-2.5"
                >
                  <div>
                    <div className="flex items-center gap-2 text-xs font-semibold text-[#F5F3FF]">
                      <span className="font-mono text-amber-300">{c.case_ref}</span>
                      <span>{c.title}</span>
                      {c.is_demo && <StatusBadge status="DEMO DATA" tone="amber" />}
                    </div>
                    <div className="mt-0.5 text-[11px] text-purple-200/70">
                      {c.category} • {c.assigned_investigator}
                    </div>
                  </div>
                  <StatusBadge status={c.status} />
                </div>
              ))
            )}
          </div>
        </div>

        {/* Pending Analyst Actions */}
        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Pending Analyst Actions</h3>
          <div className="space-y-2">
            {(activity?.pending_analyst_actions || []).length === 0 ? (
              <p className="text-xs text-purple-300/60">No pending transcript or integrity review items.</p>
            ) : (
              activity.pending_analyst_actions.map((act, idx) => (
                <Link
                  key={idx}
                  to={act.route}
                  className="flex items-center justify-between rounded-lg border border-purple-900/50 bg-[#191229]/60 px-3 py-2 text-xs hover:border-amber-400/50"
                >
                  <span className="flex items-center gap-2 text-[#F5F3FF]">
                    <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
                    {act.action}
                  </span>
                  <StatusBadge status={act.priority} tone={act.priority === 'High' ? 'amber' : 'purple'} />
                </Link>
              ))
            )}
          </div>
        </div>

        {/* Recent AI Findings */}
        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Recent AI Findings</h3>
          <div className="space-y-2.5">
            {(activity?.recent_ai_findings || []).length === 0 ? (
              <p className="text-xs text-purple-300/60">Run Interview or Memory Integrity analysis to view findings here.</p>
            ) : (
              activity.recent_ai_findings.map((f) => (
                <div key={f.id} className="rounded-lg border border-purple-900/50 bg-[#191229]/60 p-3 text-xs">
                  <div className="mb-1 flex items-center justify-between">
                    <span className="font-semibold text-amber-300">{f.module}</span>
                    <div className="flex gap-1.5">
                      {f.is_fallback && <StatusBadge status="Deterministic Fallback" tone="purple" />}
                      {f.is_demo && <StatusBadge status="DEMO" tone="amber" />}
                    </div>
                  </div>
                  <p className="text-purple-100/90">{f.summary}</p>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Analysis & Audit Activity Timeline */}
        <div className="rounded-xl border border-purple-900/50 bg-[#120D1E] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#F5F3FF]">Forensic Audit & Activity Timeline</h3>
          <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
            {(activity?.activity_timeline || []).length === 0 ? (
              <p className="text-xs text-purple-300/60">No audit events logged yet.</p>
            ) : (
              activity.activity_timeline.map((log) => (
                <div
                  key={log.audit_id}
                  className="flex items-center justify-between border-b border-purple-900/40 pb-1.5 text-xs"
                >
                  <div>
                    <span className="font-mono text-amber-300">{log.action}</span>{' '}
                    <span className="text-purple-100">on {log.resource_id}</span>
                    <div className="text-[10px] text-purple-300/60">
                      by {log.actor_username} ({log.actor_role})
                    </div>
                  </div>
                  <span className="font-mono text-[10px] text-purple-300/60">
                    {String(log.timestamp).slice(11, 19)} UTC
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
